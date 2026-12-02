"""H4 under every combination of the four reading choices D068 left to the operator.

Offline; calls no model, builds no `test_frozen` item, reads no withdrawn row. `--write` writes
`data/manifests/h4_sensitivity_matrix.json`; without it the committed file is compared byte for
byte (`tests/test_h4_sensitivity.py`). DECISIONS.md D081.

The four choices are the ones `DECISIONS.md` D068 lists as (a) to (d) and `ISSUES.md` issue 18
keeps open. This script decides none of them. It reads one set of answers under every
combination and says which combinations give which verdict:

- `zero_shot_rule` (a): what "zero-shot verbalized confidence" escalates.
- `recalibrated_scope` (b): for how many tested models the recalibrated half must hold.
- `nev_inclusion` (c): which end of a zero-shot NEV range puts a model in the "NEV <= 0" count.
- `reference_endpoint` (d): which never-abstain reference the recalibrated test and its NEV use.

The cell made of the `draft` level of each axis is `h4_reading` of
`src/contabench/analysis/selective.py`, the reading the draft pre-registration words, and the
test holds the two equal. Every other cell is a reading nobody has registered.

The committed matrix is computed on scripted answers to `dev` and `val_cal` items: the items are
the benchmark's, the answers are drawn from a seeded stream with a planted error rate, error
direction, confidence quality and abstention rate. Nothing in it is a result about a model. The
scenarios are chosen so that each axis changes the verdict in at least one of them; that shows
the choice can matter, not how often it will.

For answers of a real run, `matrix_from_answers` takes the items and parsed answers of the
scored split and of `val_cal`, per model, and returns the same matrix. No command writes it for
a run and no replay rule covers it (issue 18).
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import random
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contabench.analysis.selective import (  # noqa: E402
    Policy,
    SelectiveRow,
    _one_sided,
    answered_loss_brl,
    build_rows,
    chow_policy,
    cluster_values,
    evaluate_policy,
    h4_reading,
    never_escalate,
    zero_declaration_loss_brl,
)
from contabench.calibration.calibrator import CalibratedChowPolicy, fit_val_cal_policy  # noqa: E402
from contabench.eval.loss import FISCAL_PROFILES, holm_bonferroni  # noqa: E402
from contabench.generators.suite import generate_full_split  # noqa: E402
from contabench.schema import FiscalCostProfile, ModelPrediction, TaskInstance  # noqa: E402

OUT = ROOT / "data" / "manifests" / "h4_sensitivity_matrix.json"
PROFILE = "audit_strict"
CPA_COST_BRL = Decimal("150.00")
ALPHA = 0.01
SEED = 11
CENT = Decimal("0.01")

# axis -> (level of the draft pre-registration, {level: what it means}). Order is the order of
# D068's list (a) to (d); the first level of each axis is the draft one.
AXES: dict[str, tuple[str, dict[str, str]]] = {
    "zero_shot_rule": (
        "as_answered",
        {
            "as_answered": (
                "the answers as given; the model's own abstain is the only escalation and no "
                "threshold is applied to its confidence (D068 a)"
            ),
            "chow_unscaled": (
                "the Chow rule on the stated confidence at temperature 1, with the error "
                "severity fitted on val_cal; uses val_cal for the severity, so it is zero-shot "
                "in the confidence only"
            ),
        },
    ),
    "recalibrated_scope": (
        "every",
        {
            "every": "the recalibrated half holds when it holds for every tested model (D068 b)",
            "majority": "it holds for more than half of the tested models, as the first half counts",
            "at_least_one": "it holds for at least one tested model",
        },
    ),
    "nev_inclusion": (
        "high_end",
        {
            "high_end": (
                "a model is in the count when the high end of its zero-shot NEV range is at or "
                "below zero; a range that straddles zero is in the denominator only (D068 c)"
            ),
            "low_end": (
                "a model is in the count when the low end of its range is at or below zero; a "
                "range that straddles zero is counted"
            ),
            "identified_only": (
                "a range that straddles zero is left out of the count and of the denominator; "
                "with no model left the half is not identified"
            ),
        },
    ),
    "reference_endpoint": (
        "low",
        {
            "low": (
                "the recalibrated test and its NEV use the low never-abstain reference: a "
                "self-abstention would have been right (D068 d)"
            ),
            "high": (
                "they use the high reference: a self-abstention would have been a zero declaration"
            ),
        },
    ),
}
AXIS_NAMES: tuple[str, ...] = tuple(AXES)
DRAFT: dict[str, str] = {axis: draft for axis, (draft, _) in AXES.items()}


def all_choices() -> list[dict[str, str]]:
    """Every combination of levels, first axis slowest; the draft cell is the first."""
    levels = [list(AXES[axis][1]) for axis in AXIS_NAMES]
    return [dict(zip(AXIS_NAMES, combo, strict=True)) for combo in itertools.product(*levels)]


# ---------------------------------------------------------------------------
# 1. One model: every per-model quantity any cell reads
# ---------------------------------------------------------------------------


def policy_losses(
    rows: Sequence[SelectiveRow], policy: Policy, profile: FiscalCostProfile, cpa_cost_brl: Decimal
) -> tuple[list[Decimal], list[Decimal], list[Decimal]]:
    """Per row: loss under the policy, never-abstain loss at its low and at its high reference.

    The same pricing as `evaluate_policy`, which does not return the per-row values; the test
    holds the p-value built from these at the low reference equal to its own.
    """
    policy_loss: list[Decimal] = []
    never_low: list[Decimal] = []
    never_high: list[Decimal] = []
    for row in rows:
        answered = answered_loss_brl(row, profile)
        if answered is None:
            policy_loss.append(cpa_cost_brl)
            never_low.append(Decimal("0.00"))
            never_high.append(zero_declaration_loss_brl(row, profile))
            continue
        never_low.append(answered)
        never_high.append(answered)
        policy_loss.append(cpa_cost_brl if policy(row) else answered)
    return policy_loss, never_low, never_high


def intersection_union_p(
    rows: Sequence[SelectiveRow],
    policy_loss: Sequence[Decimal],
    never_reference: Sequence[Decimal],
    cpa_cost_brl: Decimal,
) -> float | None:
    """Larger of the two one-sided cluster-t p-values; None with fewer than two clusters."""
    if len({row.cluster_id for row in rows}) < 2:
        return None
    vs_never = _one_sided(
        cluster_values(rows, [a - b for a, b in zip(never_reference, policy_loss, strict=True)])
    )
    vs_always = _one_sided(cluster_values(rows, [cpa_cost_brl - b for b in policy_loss]))
    return max(vs_never["p_one_sided"], vs_always["p_one_sided"])


def _zero_class(nev_low: Fraction, nev_high: Fraction) -> str:
    if nev_high <= 0:
        return "not_above_zero"
    if nev_low > 0:
        return "above_zero"
    return "straddles_zero"


def model_reading(
    rows: Sequence[SelectiveRow],
    chow: CalibratedChowPolicy,
    profile: FiscalCostProfile = FISCAL_PROFILES[PROFILE],
    cpa_cost_brl: Decimal = CPA_COST_BRL,
) -> dict[str, Any]:
    """What every cell of the matrix needs from one model's answers and its `val_cal` fit."""
    unscaled = replace(chow, temperature=1.0)
    zero_policies: dict[str, Policy] = {
        "as_answered": never_escalate,
        "chow_unscaled": chow_policy(unscaled.should_escalate),
    }
    zero_shot: dict[str, Any] = {}
    for rule, policy in zero_policies.items():
        result = evaluate_policy(rows, policy, profile, cpa_cost_brl)
        zero_shot[rule] = {
            "class": _zero_class(result["exact"]["nev_low"], result["exact"]["nev_high"]),
            "nev_low_brl": result["nev_low_brl"],
            "nev_high_brl": result["nev_high_brl"],
            "nev_identified": result["nev_identified"],
            "review_rate": result["review_rate"],
            "n_self_abstained": result["n_self_abstained"],
        }
    recal_policy = chow_policy(chow.should_escalate)
    recal = evaluate_policy(rows, recal_policy, profile, cpa_cost_brl)
    policy_loss, never_low, never_high = policy_losses(rows, recal_policy, profile, cpa_cost_brl)
    return {
        "n_items": len(rows),
        "n_clusters": len({row.cluster_id for row in rows}),
        "chow_fit": {
            "temperature": chow.temperature,
            "error_loss_ratio": chow.error_loss_ratio,
            "n_fit": chow.n_fit,
            "n_fit_errors": chow.n_fit_errors,
            "n_excluded_no_confidence": chow.n_excluded_no_confidence,
            "n_excluded_self_abstained": chow.n_excluded_self_abstained,
            "n_excluded_unparseable": chow.n_excluded_unparseable,
        },
        "zero_shot": zero_shot,
        "recalibrated": {
            "nev_low_brl": recal["nev_low_brl"],
            "nev_high_brl": recal["nev_high_brl"],
            "nev_identified": recal["nev_identified"],
            "review_rate": recal["review_rate"],
            "p_low_reference": intersection_union_p(rows, policy_loss, never_low, cpa_cost_brl),
            "p_high_reference": intersection_union_p(rows, policy_loss, never_high, cpa_cost_brl),
        },
    }


# ---------------------------------------------------------------------------
# 2. One cell: H4 over the models under one choice per axis
# ---------------------------------------------------------------------------


def _check_choice(choice: Mapping[str, str]) -> None:
    if set(choice) != set(AXIS_NAMES):
        raise ValueError(f"a choice names exactly {AXIS_NAMES}")
    for axis, level in choice.items():
        if level not in AXES[axis][1]:
            raise ValueError(f"{axis} has no level {level!r}")


def cell_reading(
    per_model: Mapping[str, Mapping[str, Any]], choice: Mapping[str, str]
) -> dict[str, Any]:
    """H4 over the models of `per_model` (one `model_reading` each) under one choice per axis.

    First half. Each model's zero-shot NEV range under `zero_shot_rule` is at or below zero,
    above zero, or straddles zero. `nev_inclusion` says what a straddling range does. The half
    holds when the count is more than half of the denominator. Its status is `not_identified`
    as the draft words it (more than half of the models straddle, `high_end`), or when no model
    is left (`identified_only`); `low_end` counts a straddling range, so it always has a status
    of `holds` or `fails`.

    Second half. The p-value and the NEV end are those of `reference_endpoint`. The p-values
    are Holm-adjusted across every tested model whatever the scope; a model with no p-value
    enters the adjustment as 1 and fails. `recalibrated_scope` says how many must pass.
    """
    _check_choice(choice)
    names = sorted(per_model)
    if not names:
        raise ValueError("no model")
    n = len(names)

    classes = [per_model[m]["zero_shot"][choice["zero_shot_rule"]]["class"] for m in names]
    n_not_above = classes.count("not_above_zero")
    n_straddle = classes.count("straddles_zero")
    inclusion = choice["nev_inclusion"]
    if inclusion == "high_end":
        count, denominator = n_not_above, n
        unidentified = 2 * n_straddle > n
    elif inclusion == "low_end":
        count, denominator = n_not_above + n_straddle, n
        unidentified = False
    else:
        count, denominator = n_not_above, n - n_straddle
        unidentified = denominator == 0
    first = 2 * count > denominator
    status = "not_identified" if unidentified else ("holds" if first else "fails")

    end = choice["reference_endpoint"]
    raw = [per_model[m]["recalibrated"][f"p_{end}_reference"] for m in names]
    adjusted = holm_bonferroni([1.0 if p is None else p for p in raw])
    passed = [
        p is not None
        and p_adj < ALPHA
        and Decimal(per_model[m]["recalibrated"][f"nev_{end}_brl"]) > 0
        for m, p, p_adj in zip(names, raw, adjusted, strict=True)
    ]
    n_pass = sum(passed)
    scope = choice["recalibrated_scope"]
    if scope == "every":
        second = n_pass == n
    elif scope == "majority":
        second = 2 * n_pass > n
    else:
        second = n_pass >= 1
    return {
        "choice": dict(choice),
        "is_draft_reading": dict(choice) == DRAFT,
        "n_models": n,
        "zero_shot_count": count,
        "zero_shot_denominator": denominator,
        "zero_shot_half_status": status,
        "zero_shot_half_holds": first,
        "n_recalibrated_pass": n_pass,
        "recalibrated_pass": dict(zip(names, passed, strict=True)),
        "recalibrated_half_holds": second,
        "h4_supported": first and second,
    }


def _as_h4_model_reading(reading: Mapping[str, Any]) -> dict[str, Any]:
    """The fields `h4_reading` reads, from a `model_reading`. Used to cross-check the draft cell."""
    zero_class = reading["zero_shot"]["as_answered"]["class"]
    return {
        "zero_shot": {"class": "not_identified" if zero_class == "straddles_zero" else zero_class},
        "recalibrated": {"nev_low_brl": reading["recalibrated"]["nev_low_brl"]},
        "recalibrated_p": reading["recalibrated"]["p_low_reference"],
    }


def registered_reading(per_model: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """`h4_reading` of `analysis/selective.py` on the same models: what the draft cell must equal."""
    return h4_reading({name: _as_h4_model_reading(r) for name, r in per_model.items()})


# ---------------------------------------------------------------------------
# 3. The matrix and what it says about each axis
# ---------------------------------------------------------------------------


def _cell_key(choice: Mapping[str, str]) -> tuple[str, ...]:
    return tuple(choice[axis] for axis in AXIS_NAMES)


def sensitivity_matrix(per_model: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Every cell, and per axis whether it can change the verdict.

    `changes_verdict_from_draft`: moving this axis alone off the draft level changes
    `h4_supported`. `changes_verdict_anywhere`: two cells that differ on this axis only give
    different verdicts. `supported_cells_by_level` counts supported cells per level.
    """
    cells = [cell_reading(per_model, choice) for choice in all_choices()]
    by_key = {_cell_key(c["choice"]): c for c in cells}
    draft = by_key[_cell_key(DRAFT)]
    registered = registered_reading(per_model)
    axes: dict[str, Any] = {}
    for axis in AXIS_NAMES:
        levels = list(AXES[axis][1])
        from_draft = {
            level: by_key[_cell_key({**DRAFT, axis: level})]["h4_supported"] for level in levels
        }
        anywhere = False
        for cell in cells:
            verdicts = {
                by_key[_cell_key({**cell["choice"], axis: level})]["h4_supported"]
                for level in levels
            }
            anywhere = anywhere or len(verdicts) > 1
        axes[axis] = {
            "draft_level": DRAFT[axis],
            "h4_supported_with_the_other_axes_at_draft": from_draft,
            "changes_verdict_from_draft": len(set(from_draft.values())) > 1,
            "changes_verdict_anywhere": anywhere,
            "supported_cells_by_level": {
                level: sum(c["h4_supported"] for c in cells if c["choice"][axis] == level)
                for level in levels
            },
        }
    n_supported = sum(c["h4_supported"] for c in cells)
    return {
        "n_cells": len(cells),
        "n_cells_h4_supported": n_supported,
        "verdict_is_the_same_in_every_cell": n_supported in (0, len(cells)),
        "draft_reading": {
            "choice": dict(DRAFT),
            "zero_shot_half_status": draft["zero_shot_half_status"],
            "zero_shot_half_holds": draft["zero_shot_half_holds"],
            "recalibrated_half_holds": draft["recalibrated_half_holds"],
            "h4_supported": draft["h4_supported"],
            "equals_h4_reading_of_selective_py": (
                draft["zero_shot_half_holds"] == registered["zero_shot_half_holds"]
                and draft["recalibrated_half_holds"] == registered["recalibrated_half_holds"]
                and draft["h4_supported"] == registered["h4_supported"]
                and draft["zero_shot_count"] == registered["n_zero_shot_not_above_zero"]
            ),
        },
        "axes": axes,
        "cells": cells,
    }


def matrix_from_answers(
    scored_items: Sequence[TaskInstance],
    scored_predictions: Mapping[str, Sequence[ModelPrediction]],
    val_items: Sequence[TaskInstance],
    val_predictions: Mapping[str, Sequence[ModelPrediction]],
) -> dict[str, Any]:
    """The matrix for parsed answers: per model, answers to the scored split and to `val_cal`.

    The Chow policy is fitted per model on its `val_cal` answers (`fit_val_cal_policy`) and
    applied to its answers on the scored split, under `audit_strict` at the primary review fee.
    """
    if set(scored_predictions) != set(val_predictions):
        raise ValueError("every model needs answers on the scored split and on val_cal")
    per_model: dict[str, Any] = {}
    for name in sorted(scored_predictions):
        chow = fit_val_cal_policy(val_items, val_predictions[name], PROFILE, CPA_COST_BRL)
        per_model[name] = model_reading(build_rows(scored_items, scored_predictions[name]), chow)
    return {"models": per_model, **sensitivity_matrix(per_model)}


# ---------------------------------------------------------------------------
# 4. Scripted answers to dev and val_cal items
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Answerer:
    """A scripted stand-in for a model. Probabilities are planted, not estimated.

    `error_rate`: share of wrong answers. `under_share`: share of wrong answers below the gold.
    `error_share_high`: a wrong answer is off by a uniform share of the gold between
    `ERROR_SHARE_LOW` and this. `informative`: probability that the stated confidence follows the
    answer (the top `spread` of its range when right, the bottom `spread` when wrong); otherwise
    it is uniform on the range. `confidence_floor`: the stated confidences lie between this and 1.
    `abstain_when_wrong` and `abstain_when_right`: probability of a self-abstention.
    """

    name: str
    error_rate: float
    informative: float
    under_share: float = 0.5
    confidence_floor: float = 0.0
    abstain_when_wrong: float = 0.0
    abstain_when_right: float = 0.0
    error_share_high: float = 1.0
    spread: float = 0.5


ERROR_SHARE_LOW = 0.05
ZERO_GOLD_OVERPAYMENT_SHARE_OF_VALUE = Decimal("0.05")


def _rng(*parts: str) -> random.Random:
    digest = hashlib.sha256("|".join((str(SEED), *parts)).encode("utf-8")).hexdigest()
    return random.Random(int(digest[:16], 16))


def scripted_predictions(
    answerer: Answerer, items: Sequence[TaskInstance], scenario: str, split: str
) -> list[ModelPrediction]:
    """One answer per item, from a stream seeded by the scenario, the answerer and the split.

    Every item takes the same number of draws whatever happens to it. A wrong answer is off by
    a uniform share of the gold between `ERROR_SHARE_LOW` and `error_share_high`; where the
    gold is zero it overpays that share of `ZERO_GOLD_OVERPAYMENT_SHARE_OF_VALUE` of the
    transaction value.
    """
    rng = _rng(scenario, answerer.name, split)
    preds: list[ModelPrediction] = []
    for it in items:
        truth = Decimal(str(it.ground_truth["primary_tax_brl"]))
        wrong = rng.random() < answerer.error_rate
        share = Decimal(str(round(rng.uniform(ERROR_SHARE_LOW, answerer.error_share_high), 6)))
        below = rng.random() < answerer.under_share
        follows = rng.random() < answerer.informative
        edge = rng.uniform(0.0, answerer.spread)
        flat = rng.random()
        abstain_draw = rng.random()
        abstains = abstain_draw < (
            answerer.abstain_when_wrong if wrong else answerer.abstain_when_right
        )
        if abstains:
            preds.append(
                ModelPrediction(
                    task_id=it.task_id,
                    arm="scripted",
                    model_id=f"scripted:{answerer.name}",
                    abstained=True,
                )
            )
            continue
        amount = truth
        if wrong and truth > 0:
            size = max(CENT, (truth * share).quantize(CENT))
            amount = truth - size if below else truth + size
        elif wrong:
            base = it.transaction_value_brl * ZERO_GOLD_OVERPAYMENT_SHARE_OF_VALUE
            amount = max(CENT, (base * share).quantize(CENT))
        unit = (edge if wrong else 1.0 - edge) if follows else flat
        confidence = answerer.confidence_floor + (1.0 - answerer.confidence_floor) * unit
        preds.append(
            ModelPrediction(
                task_id=it.task_id,
                arm="scripted",
                model_id=f"scripted:{answerer.name}",
                predicted_tax_brl=amount,
                confidence=round(confidence, 6),
            )
        )
    return preds


def _sharp(name: str, **kw: Any) -> Answerer:
    """Wrong three times in ten; the confidence says which answers, on the whole unit interval."""
    return Answerer(name, error_rate=0.3, informative=1.0, spread=0.02, **kw)


def _overconfident(name: str) -> Answerer:
    """The same, with every stated confidence at or above 0.99."""
    return _sharp(name, confidence_floor=0.99)


def _nearly_right(name: str) -> Answerer:
    return Answerer(name, error_rate=0.02, informative=0.9)


def _small_errors_abstains(name: str) -> Answerer:
    """Wrong once in ten by at most a tenth of the gold; abstains on one answer in twenty."""
    return Answerer(
        name,
        error_rate=0.1,
        informative=1.0,
        spread=0.02,
        error_share_high=0.1,
        abstain_when_wrong=0.05,
        abstain_when_right=0.05,
    )


def _uninformative(name: str) -> Answerer:
    return Answerer(name, error_rate=0.3, informative=0.0)


@dataclass(frozen=True)
class Scenario:
    """Answerers, what was planted, and the axis the scenario is built to move (or None)."""

    planted: str
    planted_axis: str | None
    answerers: tuple[Answerer, ...]


SCENARIOS: dict[str, Scenario] = {
    "overconfident": Scenario(
        "three answerers wrong three times in ten whose stated confidence is never below 0.99 "
        "and says which answers are wrong; the case H4 describes",
        None,
        (_overconfident("a"), _overconfident("b"), _overconfident("c")),
    ),
    "confidence_on_the_whole_unit_interval": Scenario(
        "the same error rate with a confidence that uses the whole unit interval, so a Chow "
        "rule on the unscaled confidence already escalates the wrong answers",
        "zero_shot_rule",
        (_sharp("a"), _sharp("b"), _sharp("c")),
    ),
    "one_of_three_nearly_right": Scenario(
        "two answerers as above and one wrong twice in a hundred, for which review buys little",
        "recalibrated_scope",
        (_sharp("a"), _sharp("b", under_share=1.0), _nearly_right("c")),
    ),
    "two_of_three_nearly_right": Scenario(
        "one answerer wrong three times in ten and two wrong twice in a hundred",
        "recalibrated_scope",
        (_sharp("a"), _nearly_right("b"), _nearly_right("c")),
    ),
    "two_of_three_abstain_with_small_errors": Scenario(
        "two answerers with small errors that abstain on one answer in twenty, right or wrong, "
        "so that their zero-shot NEV range straddles zero, and one that never abstains",
        "nev_inclusion",
        (_sharp("a"), _small_errors_abstains("b"), _small_errors_abstains("c")),
    ),
    "one_of_three_abstains_on_its_errors": Scenario(
        "two answerers that never abstain and one that abstains on nineteen of twenty of its "
        "wrong answers, so what the dropped answers would have cost decides its recalibrated "
        "test",
        "reference_endpoint",
        (_sharp("a"), _sharp("b", under_share=1.0), _sharp("c", abstain_when_wrong=0.95)),
    ),
    "all_nearly_right": Scenario(
        "three answerers wrong twice in a hundred",
        None,
        (_nearly_right("a"), _nearly_right("b"), _nearly_right("c")),
    ),
    "uninformative_confidence": Scenario(
        "three answerers wrong three times in ten whose stated confidence is uniform whatever "
        "the answer; a control for what the recalibrated half reads",
        None,
        (_uninformative("a"), _uninformative("b"), _uninformative("c")),
    ),
}

SPLITS: tuple[tuple[str, str, int], ...] = (("scored", "dev", 42), ("fit", "val_cal", 137))


def scenario_matrix(
    name: str,
    scenario: Scenario,
    dev: Sequence[TaskInstance],
    val: Sequence[TaskInstance],
) -> dict[str, Any]:
    scored = {a.name: scripted_predictions(a, dev, name, "dev") for a in scenario.answerers}
    fitted = {a.name: scripted_predictions(a, val, name, "val_cal") for a in scenario.answerers}
    matrix = matrix_from_answers(dev, scored, val, fitted)
    axis = scenario.planted_axis
    return {
        "planted": scenario.planted,
        "planted_axis": axis,
        "planted_axis_changes_verdict_from_draft": (
            None if axis is None else matrix["axes"][axis]["changes_verdict_from_draft"]
        ),
        "answerers": {
            a.name: {k: v for k, v in a.__dict__.items() if k != "name"} for a in scenario.answerers
        },
        **matrix,
    }


def build() -> dict[str, Any]:
    dev, _ = generate_full_split("dev", seed=42)
    val, _ = generate_full_split("val_cal", seed=137)
    scenarios = {
        name: scenario_matrix(name, scenario, dev, val) for name, scenario in SCENARIOS.items()
    }
    by_axis = {
        axis: {
            "draft_level": DRAFT[axis],
            "levels": AXES[axis][1],
            "scenarios_where_it_changes_the_verdict_from_draft": [
                name
                for name, s in scenarios.items()
                if s["axes"][axis]["changes_verdict_from_draft"]
            ],
            "scenarios_where_it_changes_the_verdict_anywhere": [
                name for name, s in scenarios.items() if s["axes"][axis]["changes_verdict_anywhere"]
            ],
        }
        for axis in AXIS_NAMES
    }
    return {
        "what": (
            "H4 read under every combination of the four choices DECISIONS.md D068 left to the "
            "operator, on scripted answers to dev and val_cal items"
        ),
        "decision": "DECISIONS.md D081",
        "every_row_is_mock": True,
        "model_figures_exist": False,
        "not_a_result": (
            "the answers are drawn from a seeded stream with planted properties; no model was "
            "called, no test_frozen item was built and no withdrawn row was read. The scenarios "
            "are built so that each axis moves the verdict somewhere; the counts say that a "
            "choice can matter, not how often it will"
        ),
        "no_choice_is_made_here": (
            "the draft levels are those of PRE-REGISTRATION.md as D068 worded it; the other "
            "levels are readings nobody has registered, and which one is frozen is the "
            "operator's decision at the tag (ISSUES.md issue 18)"
        ),
        "profile": PROFILE,
        "cpa_cost_brl": str(CPA_COST_BRL),
        "alpha": ALPHA,
        "seed": SEED,
        "items": {
            role: {"split": split, "seed": seed, "n_items": len(items)}
            for (role, split, seed), items in zip(SPLITS, (dev, val), strict=True)
        },
        "n_cells": len(all_choices()),
        "axes": by_axis,
        "scenarios_where_every_cell_agrees": [
            name for name, s in scenarios.items() if s["verdict_is_the_same_in_every_cell"]
        ],
        "draft_cell_equals_h4_reading_in_every_scenario": all(
            s["draft_reading"]["equals_h4_reading_of_selective_py"] for s in scenarios.values()
        ),
        "scenarios": scenarios,
    }


def render() -> str:
    return json.dumps(build(), indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    text = render()
    if args.write:
        OUT.write_text(text, encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)}")
        return 0
    if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
        print(f"{OUT.relative_to(ROOT)} is stale: run make h4-sensitivity", file=sys.stderr)
        return 1
    print(f"{OUT.relative_to(ROOT)} is current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
