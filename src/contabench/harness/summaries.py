"""Builders for every committed result artifact, shared by the CLI and by `contabench replay`.

The CLI commands write what these functions return; replay calls the same functions on the
committed raw rows and compares bytes. Keeping one code path is the point: a summary that
replay reproduces was produced by the scorer in this tree, not by a copy of it.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from contabench.eval import t1_real
from contabench.eval.loss import (
    ACCURACY_TOLERANCE_BRL,
    FISCAL_PROFILES,
    _norm_field,
    decompose_temporal_errors,
    null_control_flip_metrics,
    score_predictions,
)
from contabench.frozen import FROZEN_SPLIT, FrozenAccess, FrozenSplitAccessError
from contabench.generators.item_subsets import (
    PILOT_SUBSET_ID,
    POPULATION_N_PER_FAMILY,
    SubsetError,
    select_subset,
)
from contabench.generators.suite import SPLIT_SEEDS, TARGET_FIELDS, generate_full_split
from contabench.harness.api_runner import run_api_arm
from contabench.harness.arm_checks import arm_accounting
from contabench.harness.floors import run_floor_arm
from contabench.harness.number_only import (
    BLIND_KEY,
    CONTROL_OF,
    NUMBER_ARMS,
    PUBLIC_SPLITS,
    read_header,
    run_number_arm,
)
from contabench.harness.tool_loop import ChatFn
from contabench.schema import ModelPrediction, TaskInstance, TemporalTrajectory

FLOOR_ARMS: tuple[str, ...] = (
    "oracle_engine",
    "stale_law",
    "schema_only",
    "flag_everything",
    "always_abstain",
    "zero_tax_floor",
)
# The number-only floor (ISSUES.md issue 26): each public split answered from the other one.
NUMBER_ONLY_DIRECTIONS: tuple[tuple[str, str], ...] = (("val_cal", "dev"), ("dev", "val_cal"))
NUMBER_ONLY_BLIND_DRAWS = 20
# `eval-llm` generates the split at this size before taking the first k items per family.
# Summaries do not record it; every committed run used the default.
DEFAULT_N_PER_FAMILY = 100


class MissingApiKey(RuntimeError):
    """An answer is not cached and no provider key is configured."""


def render_json(payload: Any) -> str:
    """The exact text every result artifact is written as."""
    return json.dumps(payload, indent=2) + "\n"


def safe_model_name(model_id: str) -> str:
    return model_id.replace("/", "_").replace(":", "_")


def llm_cache_path(
    out_dir: Path,
    model_id: str,
    arm: str,
    split: str,
    seed: int,
    prompt_variant: int,
    limit: int,
    item_subset: str | None = None,
) -> Path:
    tag = f"_k{limit}" if limit > 0 else ""
    if item_subset is not None:
        tag += f"_sub-{item_subset}"
    return (
        out_dir / f"{safe_model_name(model_id)}_{arm}_{split}_s{seed}_p{prompt_variant}{tag}.jsonl"
    )


def t1_real_cache_path(
    out_dir: Path, model_id: str, split: str, seed: int, n_per_stratum: int
) -> Path:
    return out_dir / f"{safe_model_name(model_id)}_{split}_s{seed}_n{n_per_stratum}.jsonl"


def summary_path_for(cache_path: Path) -> Path:
    return cache_path.with_name(cache_path.stem + "_summary.json")


def pilot_subset(
    items: Sequence[TaskInstance],
    trajectories: Sequence[TemporalTrajectory],
    limit_per_family: int,
) -> tuple[list[TaskInstance], list[TemporalTrajectory]]:
    """First k items per family and first k T7 trajectories; 0 keeps everything."""
    if limit_per_family <= 0:
        return list(items), list(trajectories)
    trajectories = list(trajectories[:limit_per_family])
    keep_traj = {it.task_id for tr in trajectories for it in tr.items}
    seen: dict[str, int] = {}
    subset = []
    for it in items:
        if it.family == "T7_temporal_trajectories":
            if it.task_id in keep_traj:
                subset.append(it)
            continue
        seen[it.family] = seen.get(it.family, 0) + 1
        if seen[it.family] <= limit_per_family:
            subset.append(it)
    return subset, trajectories


def run_item_subset(
    split: str,
    limit_per_family: int,
    n_per_family: int,
    item_subset: str | None,
    frozen_access: FrozenAccess | None = None,
) -> tuple[list[TaskInstance], list[TemporalTrajectory]]:
    """Items a model-arm run answers.

    Without `item_subset` this is the pilot rule: the first `limit_per_family` units per family.
    With it, the run answers one registered replicate of `generators.item_subsets` (D052), drawn
    from the population of 100 per family. `first10` is refused under that name because
    `limit_per_family=10` already writes that run, and one run must not have two file names.
    """
    if item_subset is None:
        items, trajectories = generate_full_split(
            split=split, n_per_family=n_per_family, frozen_access=frozen_access
        )
        return pilot_subset(items, trajectories, limit_per_family)
    if split not in ("dev", "val_cal"):
        raise SubsetError(f"no item subset is defined on {split!r}")
    if item_subset == PILOT_SUBSET_ID:
        raise SubsetError(f"{PILOT_SUBSET_ID} is the run --limit-per-family 10 writes; use that")
    if limit_per_family != 0:
        raise SubsetError("--item-subset and --limit-per-family cannot be combined")
    if n_per_family != POPULATION_N_PER_FAMILY:
        raise SubsetError(f"item subsets are drawn from {POPULATION_N_PER_FAMILY} per family")
    items, trajectories = generate_full_split(split=split, n_per_family=n_per_family)
    subset = select_subset(items, trajectories, split, item_subset)
    return list(subset.items), list(subset.trajectories)


def baseline_results(split: str, seed: int | None, n_per_family: int) -> dict[str, Any]:
    """Floor arms and the oracle ceiling on one split (`results/dev_baselines.json`)."""
    items, trajectories = generate_full_split(split=split, seed=seed, n_per_family=n_per_family)
    results: dict[str, Any] = {
        "split": split,
        "seed": SPLIT_SEEDS[split] if seed is None else seed,
        "n_items": len(items),
        "n_trajectories": len(trajectories),
        "arms": {},
    }
    for arm in FLOOR_ARMS:
        preds = run_floor_arm(arm, items)
        pred_map = {p.task_id: p for p in preds}
        profiles_out = {
            pname: score_predictions(
                items,
                preds,
                profile_name=pname,
                cpa_cost_brl=Decimal("150.00"),
                n_bootstrap=500,
            )
            for pname in ("audit_strict", "self_correction", "symmetric_l1")
        }
        temporal = decompose_temporal_errors(trajectories, pred_map)
        results["arms"][arm] = {
            "profiles": profiles_out,
            "temporal_t7": temporal,
            "null_controls_t7": null_control_flip_metrics(trajectories, pred_map),
        }
    return results


def _family_counts(
    items: Sequence[TaskInstance], preds: Sequence[ModelPrediction]
) -> dict[str, dict[str, Any]]:
    """Per family, how many answers the scorer counts right: the amount and each target field.

    Integer counts under the scorer's own rules (`ACCURACY_TOLERANCE_BRL`, `_norm_field`).
    """
    pred_map = {p.task_id: p for p in preds}
    out: dict[str, dict[str, Any]] = {}
    for it in items:
        pred = pred_map[it.task_id]
        wanted = TARGET_FIELDS.get(it.family, ())
        row = out.setdefault(
            it.family,
            {
                "n_items": 0,
                "n_abstained": 0,
                "amount_hits": 0,
                "field_hits": {field: 0 for field in wanted},
                "all_fields_hits": 0 if wanted else None,
            },
        )
        row["n_items"] += 1
        if pred.abstained or not pred.parsed_ok:
            row["n_abstained"] += int(pred.abstained)
            continue
        truth = Decimal(str(it.ground_truth["primary_tax_brl"]))
        row["amount_hits"] += int(
            pred.predicted_tax_brl is not None
            and abs(pred.predicted_tax_brl - truth) <= ACCURACY_TOLERANCE_BRL
        )
        right = [
            _norm_field(pred.predicted_fields.get(f)) == _norm_field(it.ground_truth.get(f))
            for f in wanted
        ]
        for field, hit in zip(wanted, right, strict=True):
            row["field_hits"][field] += int(hit)
        if wanted:
            row["all_fields_hits"] += int(all(right))
    return dict(sorted(out.items()))


def _number_direction(target: str, reference: str, n_per_family: int) -> dict[str, Any]:
    items, trajectories = generate_full_split(split=target, n_per_family=n_per_family)
    ref_items, _ = generate_full_split(split=reference, n_per_family=n_per_family)
    arms: dict[str, Any] = {}
    for arm in NUMBER_ARMS:
        preds = run_number_arm(arm, items, ref_items)
        pred_map = {p.task_id: p for p in preds}
        arms[arm] = {
            "n_copied": sum(not p.abstained for p in preds),
            "n_abstained_no_reference_item": sum(p.abstained for p in preds),
            "profiles": {
                pname: score_predictions(
                    items,
                    preds,
                    profile_name=pname,
                    cpa_cost_brl=Decimal("150.00"),
                    n_bootstrap=500,
                )
                for pname in ("audit_strict", "self_correction", "symmetric_l1")
            },
            "temporal_t7": decompose_temporal_errors(trajectories, pred_map),
            "null_controls_t7": null_control_flip_metrics(trajectories, pred_map),
            "by_family": _family_counts(items, preds),
        }
    # Each control over several keyed draws, as counts and mean loss: draw 0 is scored above.
    over_draws: dict[str, Any] = {}
    for control in CONTROL_OF.values():
        counts, means = [], []
        for d in range(NUMBER_ONLY_BLIND_DRAWS):
            preds = run_number_arm(control, items, ref_items, draw=d)
            counts.append(_family_counts(items, preds))
            means.append(
                score_predictions(
                    items, preds, "audit_strict", cpa_cost_brl=Decimal("150.00"), n_bootstrap=1
                )["efl_bps"]["mean"]
            )
        families: dict[str, Any] = {}
        for family in counts[0]:
            series = {"amount_hits": [c[family]["amount_hits"] for c in counts]}
            for field in counts[0][family]["field_hits"]:
                series[field] = [c[family]["field_hits"][field] for c in counts]
            if counts[0][family]["all_fields_hits"] is not None:
                series["all_fields_hits"] = [c[family]["all_fields_hits"] for c in counts]
            families[family] = {
                name: {"min": min(v), "max": max(v), "sum": sum(v)} for name, v in series.items()
            }
        over_draws[control] = {
            "efl_bps_audit_strict_mean": {"min": min(means), "max": max(means)},
            "families": families,
        }
    # The other floors on the same items, scored the same way, to read the two arms beside.
    floors: dict[str, Any] = {}
    for arm in FLOOR_ARMS:
        strict = score_predictions(
            items,
            run_floor_arm(arm, items),
            profile_name="audit_strict",
            cpa_cost_brl=Decimal("150.00"),
            n_bootstrap=500,
        )
        floors[arm] = {
            key: strict[key]
            for key in ("exact_accuracy", "fields_accuracy", "citation_dag_f1", "efl_bps")
        }
    return {
        "target_split": target,
        "reference_split": reference,
        "seeds": {target: SPLIT_SEEDS[target], reference: SPLIT_SEEDS[reference]},
        "n_items": len(items),
        "n_trajectories": len(trajectories),
        "n_reference_items": len(ref_items),
        "n_target_prompts_printing_the_number": sum(
            f"_{read_header(it).number:04d}" in f"_{it.task_id.removeprefix(it.split)}"
            for it in items
        ),
        "arms": arms,
        "controls_over_draws": {"n_draws": NUMBER_ONLY_BLIND_DRAWS, "arms": over_draws},
        "other_floors_audit_strict": floors,
    }


def number_only_floor_results(n_per_family: int = DEFAULT_N_PER_FAMILY) -> dict[str, Any]:
    """The number-only floor and its control on `dev` and `val_cal`, each from the other.

    `results/number_only_floor.json`. Generates the two public splits and never `test_frozen`;
    calls no model.
    """
    for target, reference in NUMBER_ONLY_DIRECTIONS:
        if target not in PUBLIC_SPLITS or reference not in PUBLIC_SPLITS:
            raise ValueError("the number-only floor is built on dev and val_cal only")
    return {
        "schema_version": 1,
        "what_this_is": (
            "number_only copies, for each target item, the gold of the reference-split item of "
            "the same family and printed number (and date, where a number holds several "
            "items). It reads the first prompt line and the family and no fact. "
            "number_only_scaled gives the same fields and, as amount, the reference item's "
            "tax-to-value ratio times the target's transaction value, so it reads that one "
            "fact. number_blind_copy and number_blind_scaled are the controls: the same "
            "answers with the reference number drawn by a keyed hash. No model was called."
        ),
        "n_per_family": n_per_family,
        "blind_key": BLIND_KEY,
        "control_of": dict(CONTROL_OF),
        "cpa_cost_brl": "150.00",
        "not_measured": {
            FROZEN_SPLIT: "never generated here; the generator code is the same for every "
            "split, so the channel exists there by construction and its size is not measured",
            "models": "no model was tested for using the number",
        },
        "directions": [
            _number_direction(target, reference, n_per_family)
            for target, reference in NUMBER_ONLY_DIRECTIONS
        ],
    }


def measurement_card(raw: dict[str, Any], source_artifact: str) -> dict[str, Any]:
    """MEASUREMENT_CARD.json from a baseline results payload (zero transcribed numbers)."""
    summary_arms = {}
    for arm, data in raw["arms"].items():
        strict = data["profiles"]["audit_strict"]
        t7 = data["temporal_t7"]
        summary_arms[arm] = {
            "exact_accuracy": strict["exact_accuracy"],
            "citation_dag_f1": strict["citation_dag_f1"],
            "efl_bps_audit_strict": strict["efl_bps"]["mean"],
            "efl_bps_ci_low": strict["efl_bps"]["ci_low"],
            "efl_bps_ci_high": strict["efl_bps"]["ci_high"],
            "deff": strict["efl_bps"]["deff"],
            "t7_slp_rate": t7["slp_rate"],
            "t7_ffo_rate": t7["ffo_rate"],
            "t7_era_held_null": {
                key: data["null_controls_t7"]["era_held_all"][key]
                for key in ("n_trajectories", "flipped", "flip_rate", "item_accuracy")
            },
            # Selective prediction under `audit_strict`, as `analysis.selective` defines it
            # (DECISIONS.md D068). Text, as the source writes it; null where nothing is ranked.
            "selective": {
                "policy": strict["nev"]["policy"],
                "cpa_cost_brl": strict["nev"]["el_always_abstain_brl"],
                "n_self_abstained": strict["nev"]["n_self_abstained"],
                "nev_low_brl": strict["nev"]["nev_low_brl"],
                "nev_high_brl": strict["nev"]["nev_high_brl"],
                "nev_identified": strict["nev"]["nev_identified"],
                "n_answers_ranked": strict["selective"]["n_answers"],
                "aurc_bps": strict["selective"]["aurc"],
                "e_aurc_bps": strict["selective"]["e_aurc"],
            },
        }
    return {
        "schema_version": "1.0.0",
        "source_artifact": source_artifact,
        "split": raw["split"],
        "seed": raw["seed"],
        "n_items": raw["n_items"],
        "n_trajectories": raw["n_trajectories"],
        "profiles_defined": list(FISCAL_PROFILES.keys()),
        "arms": summary_arms,
        "status": "DEV_BASELINES_VERIFIED",
    }


def arm_run_items(split: str, limit_per_family: int, n_per_family: int) -> list[TaskInstance]:
    """The items one model-arm run answers, as `llm_run_summary` draws them."""
    items, trajectories = generate_full_split(split=split, n_per_family=n_per_family)
    return pilot_subset(items, trajectories, limit_per_family)[0]


def llm_run_summary(
    *,
    arm: str,
    model_id: str,
    split: str,
    seed: int,
    prompt_variant: int,
    limit_per_family: int,
    max_tokens: int,
    cache_path: Path,
    n_per_family: int = DEFAULT_N_PER_FAMILY,
    workers: int = 1,
    completion_fn: Callable[[str], str] | None = None,
    chat_fn: ChatFn | None = None,
    item_subset: str | None = None,
    frozen_access: FrozenAccess | None = None,
) -> dict[str, Any]:
    """Answer (from cache where the prompt hash matches) and score one model-arm run.

    A run on `test_frozen` needs `frozen_access` for the purpose `confirmatory_run`
    (DECISIONS.md D058); without it the split is refused before any item exists.

    Arm 2 is scripted through `chat_fn`, every other arm through `completion_fn`; the one that
    does not apply to the arm is ignored, so a caller that refuses all calls can pass both.
    Arm 1a, Arm 2 and Arm 3 summaries carry an `arm_accounting` block; the summaries of Arm 0
    and Arm 1b have the keys they always had.
    """
    conversational = arm == "arm2_code_tool"
    if split == FROZEN_SPLIT and (
        frozen_access is None or frozen_access.purpose != "confirmatory_run"
    ):
        raise FrozenSplitAccessError(
            f"a run on {FROZEN_SPLIT} needs an access authorized for 'confirmatory_run'"
        )
    items, trajectories = run_item_subset(
        split, limit_per_family, n_per_family, item_subset, frozen_access
    )
    preds = run_api_arm(
        items=items,
        arm=arm,
        model_id=model_id,
        cache_path=cache_path,
        seed=seed,
        prompt_variant=prompt_variant,
        workers=workers,
        max_tokens=max_tokens,
        completion_fn=None if conversational else completion_fn,
        chat_fn=chat_fn if conversational else None,
    )
    usage_path = cache_path.with_suffix(".usage.jsonl")
    usage = (
        [json.loads(ln) for ln in usage_path.read_text("utf-8").splitlines() if ln.strip()]
        if usage_path.exists()
        else []
    )
    # Closed-book and retrieval arms never see the internal rule ids, so citation F1 is null there.
    cites = arm not in ("arm0_parametric", "arm1a_rag")
    current = {p.prompt_sha256 for p in preds}
    accounting = arm_accounting(arm, cache_path, current)
    # The key is written only for a run on a registered subset, so a run made under the pilot
    # rule keeps the summary bytes it always had.
    subset_meta = {} if item_subset is None else {"item_subset": item_subset}
    return {
        **({} if accounting is None else {"arm_accounting": accounting}),
        **subset_meta,
        "n_items": len(items),
        "n_unparseable": sum(1 for p in preds if not p.parsed_ok),
        # Cost covers every call logged in the usage sidecar, including answers later replaced;
        # the truncation count covers only the calls behind the answers scored here.
        "n_usage_rows": len(usage),
        "n_truncated_by_token_budget": sum(
            1
            for u in usage
            if u["finish_reason"] == "length"
            and u.get("prompt_sha256") in current
            and not u.get("aborted")
        ),
        "list_cost_usd": round(sum(u["list_cost_usd"] or 0 for u in usage), 4),
        "max_tokens": max_tokens,
        "limit_per_family": limit_per_family,
        "model_id": model_id,
        "arm": arm,
        "split": split,
        "seed": seed,
        "prompt_variant": prompt_variant,
        "audit_strict": score_predictions(
            items, preds, "audit_strict", n_bootstrap=1000, score_citations=cites
        ),
        "self_correction": score_predictions(
            items, preds, "self_correction", n_bootstrap=1000, score_citations=cites
        ),
        "symmetric_l1": score_predictions(
            items, preds, "symmetric_l1", n_bootstrap=1000, score_citations=cites
        ),
        "temporal_t7": decompose_temporal_errors(trajectories, {p.task_id: p for p in preds}),
        "null_controls_t7": null_control_flip_metrics(trajectories, {p.task_id: p for p in preds}),
    }


def t1_real_summary(
    *,
    model_id: str,
    split: str,
    seed: int,
    n_per_stratum: int,
    cache_path: Path,
    completion_fn: Callable[[str, str], tuple[str, dict[str, Any]]],
    workers: int = 1,
) -> dict[str, Any]:
    """Answer (from cache where the prompt hash matches) and score one T1-Real run."""
    items = t1_real.sample_items(split, n_per_stratum, seed=seed)
    answers = t1_real.run(items, cache_path, completion_fn, workers=workers)
    return {
        "model_id": model_id,
        "split": split,
        "seed": seed,
        "n_per_stratum": n_per_stratum,
        "min_ruling_year": t1_real.MIN_YEAR,
        "n_truncated_by_token_budget": sum(a["finish_reason"] == "length" for a in answers),
        "list_cost_usd": round(sum(a["list_cost_usd"] or 0 for a in answers), 4),
        "strata": t1_real.score(items, answers),
    }
