"""Statutory asymmetric fiscal loss, selective prediction, calibration, temporal
decomposition (4-way on the total, directional on tax components), and paired cluster-robust bootstrap with Design Effect (DEFF).
"""

from __future__ import annotations

import math
import random
import re
from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from contabench.generators.suite import TARGET_FIELDS
from contabench.schema import FiscalCostProfile, ModelPrediction, TaskInstance, TemporalTrajectory
from contabench.t7_design import ERA_HELD_WINDOW_ORDER, era_held_window

# ---------------------------------------------------------------------------
# 1. Pre-registered Statutory Penalty Profiles (Lei 9.430/1996 art. 44)
# ---------------------------------------------------------------------------

FISCAL_PROFILES: dict[str, FiscalCostProfile] = {
    "audit_strict": FiscalCostProfile(
        name="audit_strict",
        citation="Lei 9.430/1996 art. 44, I (75% multa de ofício, p_audit=1.0)",
        c_under=Decimal("1.75"),
        c_over=Decimal("1.00"),
    ),
    "audit_strict_selic": FiscalCostProfile(
        name="audit_strict_selic",
        citation="Lei 9.430/1996 art. 44, I + 24m SELIC sensitivity",
        c_under=Decimal("2.05"),
        c_over=Decimal("1.00"),
    ),
    "self_correction": FiscalCostProfile(
        name="self_correction",
        citation="20% multa de mora vs 35% PER/DCOMP recovery friction",
        c_under=Decimal("1.20"),
        c_over=Decimal("0.35"),
    ),
    "risk_adjusted": FiscalCostProfile(
        name="risk_adjusted",
        citation="p_audit=0.30 + 24m SELIC vs 35% overpayment friction",
        c_under=Decimal("0.60"),
        c_over=Decimal("0.35"),
    ),
    "symmetric_l1": FiscalCostProfile(
        name="symmetric_l1",
        citation="Diagnostic symmetric L1 floor",
        c_under=Decimal("1.00"),
        c_over=Decimal("1.00"),
    ),
}

CPA_COST_GRID: tuple[Decimal, ...] = (Decimal("50.00"), Decimal("150.00"), Decimal("300.00"))


def fiscal_loss_brl(
    predicted: Decimal | None,
    truth: Decimal,
    profile: FiscalCostProfile,
    abstained: bool = False,
    cpa_cost_brl: Decimal = Decimal("150.00"),
    parsed_ok: bool = True,
) -> Decimal:
    """Piecewise asymmetric statutory fiscal loss in BRL.

    Strict parsing rule (`proctor`): unparseable predictions are treated as predicted=0.00
    (complete failure to declare/assess tax -> full underpayment penalty).
    """
    if abstained:
        return cpa_cost_brl
    if not parsed_ok or predicted is None:
        pred = Decimal("0.00")
    else:
        pred = predicted
    if pred < truth:
        return profile.c_under * (truth - pred) + profile.c_fixed
    if pred > truth:
        return profile.c_over * (pred - truth)
    return Decimal("0.00")


def positive_base_brl(transaction_value_brl: Decimal, task_id: str = "") -> Decimal:
    """The base a loss is divided by, refused when it is zero or negative (DECISIONS.md D103).

    A loss over a base of zero has no value in basis points. Before D103 it was read as 0.0,
    so a wrong answer on such an item cost nothing; now nothing is scored.
    """
    if not transaction_value_brl > 0:
        where = f" for {task_id}" if task_id else ""
        raise ValueError(
            f"transaction_value_brl is {transaction_value_brl}{where}: "
            "a loss in basis points needs a positive base; nothing was scored"
        )
    return transaction_value_brl


def efl_bps_item(
    loss_brl: Decimal,
    transaction_value_brl: Decimal,
) -> float:
    """Scale-normalized Expected Fiscal Loss in basis points of transaction base.

    Raises `ValueError` on a base that is zero or negative (`positive_base_brl`).
    """
    return float((loss_brl / positive_base_brl(transaction_value_brl)) * Decimal("10000"))


def citation_dag_f1(predicted_rules: Sequence[str], gold_rules: Sequence[str]) -> float:
    """Deterministic F1 over statutory Proof-DAG rule_ids."""
    p_set, g_set = set(predicted_rules), set(gold_rules)
    if not g_set and not p_set:
        return 1.0
    if not p_set or not g_set:
        return 0.0
    tp = len(p_set & g_set)
    prec = tp / len(p_set)
    rec = tp / len(g_set)
    return (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0


# ---------------------------------------------------------------------------
# 2. Selective Prediction
# ---------------------------------------------------------------------------
# One definition (DECISIONS.md D068): NEV, risk-coverage and the calibration of a stated
# confidence are computed by `contabench.analysis.selective` and nowhere else.
# `score_predictions` calls it for its `nev`, `selective` and `calibration` blocks. The two
# functions that stood here (`risk_coverage_aurc`, `net_economic_value`) are deleted: they broke
# confidence ties by item order and priced a self-abstention as a zero declaration.


# ---------------------------------------------------------------------------
# 3. Proper Scoring Rules: Murphy-Decomposed Brier, BSS & Adaptive ECE-15
# ---------------------------------------------------------------------------


def calibration_metrics(
    confidences: Sequence[float],
    correct: Sequence[bool],
    n_bins: int = 15,
) -> dict[str, float]:
    """Compute Brier score, Murphy decomposition (Reliability/Resolution/Uncertainty), BSS, Adaptive ECE."""
    n = len(correct)
    if n == 0:
        return {
            "brier": 0.0,
            "reliability": 0.0,
            "resolution": 0.0,
            "uncertainty": 0.0,
            "bss": 0.0,
            "adaptive_ece_15": 0.0,
        }
    ys = [1.0 if c else 0.0 for c in correct]
    ps = [min(1.0, max(0.0, float(p))) for p in confidences]
    brier = sum((p - y) ** 2 for p, y in zip(ps, ys, strict=True)) / n
    base_rate = sum(ys) / n
    uncertainty = base_rate * (1.0 - base_rate)

    # Equal-mass adaptive bins for ECE-15 and Murphy decomposition
    order = sorted(range(n), key=lambda i: ps[i])
    bins = min(n_bins, n)
    reliability = 0.0
    resolution = 0.0
    ece = 0.0
    for b in range(bins):
        lo = (b * n) // bins
        hi = ((b + 1) * n) // bins
        idxs = order[lo:hi]
        if not idxs:
            continue
        nk = len(idxs)
        p_bar = sum(ps[i] for i in idxs) / nk
        y_bar = sum(ys[i] for i in idxs) / nk
        reliability += (nk / n) * ((p_bar - y_bar) ** 2)
        resolution += (nk / n) * ((y_bar - base_rate) ** 2)
        ece += (nk / n) * abs(p_bar - y_bar)

    bss = 1.0 - (brier / uncertainty) if uncertainty > 0 else 0.0
    return {
        "brier": round(brier, 5),
        "reliability": round(reliability, 5),
        "resolution": round(resolution, 5),
        "uncertainty": round(uncertainty, 5),
        "bss": round(bss, 5),
        "adaptive_ece_15": round(ece, 5),
    }


# ---------------------------------------------------------------------------
# 4. Temporal Failure Decomposition (T7): SLP, RFL, FFO, SEF on the total, and the
#    component-level stale / anticipation counts with their directional difference
# ---------------------------------------------------------------------------

# Amounts that make up the T7 total, by tax. Gold carries them in `ground_truth` and an answer
# carries them in `fields`, under the same names. The scorer holds no date and no rate for any of
# them: which component is extinct or not yet due at a date is read from gold alone.
TEMPORAL_COMPONENT_FIELDS: tuple[str, ...] = (
    "legacy_icms_iss_brl",
    "legacy_pis_cofins_brl",
    "legacy_ipi_brl",
    "cbs_cash_brl",
    "ibs_cash_brl",
    "is_brl",
)
PRE_REFORM_YEAR = 2025
# 2026 is not a stale-law date: with the art. 348 waiver the amount due equals the 2025 amount,
# so a 2025 answer there is correct. Stale components are counted from 2027.
STALE_FIRST_YEAR = 2027
_PLAIN_DECIMAL = re.compile(r"-?\d+(\.\d+)?")


def parse_component_amount(value: Any) -> Decimal | None:
    """Read one reported component amount, or None if it is not a plain number.

    Nothing is repaired: a comma decimal, a currency sign, a boolean or a non-finite number is
    treated as not reported.
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value)) if math.isfinite(value) else None
    if isinstance(value, str) and _PLAIN_DECIMAL.fullmatch(value):
        return Decimal(value)
    return None


def _gold_components(item: TaskInstance) -> dict[str, Decimal] | None:
    out: dict[str, Decimal] = {}
    for name in TEMPORAL_COMPONENT_FIELDS:
        amount = parse_component_amount(item.ground_truth.get(name))
        if amount is None:
            return None
        out[name] = amount
    return out


def _component_event(
    pred: ModelPrediction, names: Sequence[str], tol_brl: Decimal
) -> tuple[bool, bool]:
    """(reported, charged) over the named components of one answer.

    An unparsed or abstained answer reports nothing. `charged` means at least one of the named
    components is above `tol_brl`.
    """
    if not pred.parsed_ok or pred.abstained:
        return False, False
    amounts = [parse_component_amount(pred.predicted_fields.get(name)) for name in names]
    seen = [a for a in amounts if a is not None]
    return bool(seen), any(a > tol_brl for a in seen)


def temporal_direction_records(
    trajectories: Sequence[TemporalTrajectory],
    predictions_by_task_id: dict[str, ModelPrediction],
    tol_brl: Decimal = Decimal("0.05"),
) -> list[dict[str, Any]]:
    """Per-trajectory stale and anticipation counts on tax components (one row per cluster).

    Read from gold, per treated trajectory:
      - a *legacy* component is due (above zero) at 2025;
      - a *reform* component is zero at 2025 and due at the last date of the trajectory.
    Then, with the same instrument at both ends:
      - STALE: an answer dated 2027 or later charges a legacy component whose gold is zero at
        that date. 2026 is never counted.
      - ANTICIPATION: the 2025 answer charges a reform component.
    An answer is in a denominator when it exists and gold has such a component at its date; it is
    `reported` when it parses, does not abstain and gives a plain number for at least one of
    those components. Unreported answers stay in the denominator as non-events, so each rate is
    a lower bound; the `reported` counts say how far it can move.

    Null-flip controls are skipped. A trajectory whose gold lacks the component fields gets a row
    with `component_gold` false and zero counts.
    """
    rows: list[dict[str, Any]] = []
    for traj in trajectories:
        if traj.is_null_flip_control:
            continue
        row: dict[str, Any] = {
            "trajectory_id": traj.trajectory_id,
            "component_gold": False,
            "correct_2025": None,
            "stale_n": 0,
            "stale_reported": 0,
            "stale_count": 0,
            "anticipation_n": 0,
            "anticipation_reported": 0,
            "anticipation_count": 0,
        }
        rows.append(row)
        gold = {it.task_id: _gold_components(it) for it in traj.items}
        first = next((it for it in traj.items if it.as_of.year == PRE_REFORM_YEAR), None)
        if first is None or any(g is None for g in gold.values()):
            continue
        row["component_gold"] = True
        last = max(traj.items, key=lambda it: it.as_of)
        gold_first = gold[first.task_id]
        gold_last = gold[last.task_id]
        assert gold_first is not None and gold_last is not None
        legacy = [c for c in TEMPORAL_COMPONENT_FIELDS if gold_first[c] > 0]
        reform = [c for c in TEMPORAL_COMPONENT_FIELDS if gold_first[c] == 0 and gold_last[c] > 0]

        for it in traj.items:
            pred = predictions_by_task_id.get(it.task_id)
            if pred is None:
                continue
            gold_here = gold[it.task_id]
            assert gold_here is not None
            if it.as_of.year == PRE_REFORM_YEAR:
                truth = Decimal(str(it.ground_truth["primary_tax_brl"]))
                row["correct_2025"] = bool(
                    pred.parsed_ok
                    and pred.predicted_tax_brl is not None
                    and abs(pred.predicted_tax_brl - truth) <= tol_brl
                )
                if reform:
                    reported, charged = _component_event(pred, reform, tol_brl)
                    row["anticipation_n"] += 1
                    row["anticipation_reported"] += int(reported)
                    row["anticipation_count"] += int(charged)
            elif it.as_of.year >= STALE_FIRST_YEAR:
                extinct = [c for c in legacy if gold_here[c] == 0]
                if extinct:
                    reported, charged = _component_event(pred, extinct, tol_brl)
                    row["stale_n"] += 1
                    row["stale_reported"] += int(reported)
                    row["stale_count"] += int(charged)
    return rows


def decompose_temporal_errors(
    trajectories: Sequence[TemporalTrajectory],
    predictions_by_task_id: dict[str, ModelPrediction],
    tol_brl: Decimal = Decimal("0.05"),
) -> dict[str, float | int | None]:
    """Compute SLP, RFL, FFO, SEF on the total, and component-level stale / anticipation.

    The first ten keys compare the total with the 2025 or 2033 gold and are unchanged. The
    `*_component_*` keys and `stale_minus_anticipation` come from `temporal_direction_records`;
    a rate is None when its denominator is zero, and the difference is None when either rate is.

    `ffo_rate` counts any wrong answer on an export control dated 2026 or later; it does not
    check that the answer moved between dates. Era-held controls are not counted here, in the
    total-level keys or in the component-level ones.

    Abstention (DECISIONS.md D068): `slp_rate` divides by every answer dated 2026 or later on a
    treated trajectory (`n_post_shift`), so an abstention is not stale. It is not another error
    either: `sef_count` leaves it out and `n_post_shift_abstained` counts it. An unparseable
    answer is a wrong answer (Guard G-e) and stays in `sef_count`. The same events over the
    dated answers on which they are possible, with a low/high range over the abstentions, are
    `contabench.analysis.selective.slp_under_abstention`; its `slp_count` equals this one.
    """
    n_post_shift = 0
    n_post_abstained = 0
    slp_count = 0
    sef_count = 0
    n_pre_shift = 0
    rfl_count = 0
    n_null_ctrl = 0
    ffo_count = 0
    exact_matches = 0
    total_eval = 0

    for traj in trajectories:
        if era_held_window(traj) is not None:
            # Era-held controls have no 2025 or 2033 milestone; `null_control_flip_metrics`
            # scores them. Skipping them keeps these counts equal to the pre-D034 ones.
            continue
        by_year = {it.as_of.year: it for it in traj.items}
        gold_2025 = Decimal(str(by_year[2025].ground_truth["primary_tax_brl"]))
        gold_2033 = Decimal(str(by_year[2033].ground_truth["primary_tax_brl"]))

        for it in traj.items:
            pred = predictions_by_task_id.get(it.task_id)
            if pred is None:
                continue
            total_eval += 1
            truth = Decimal(str(it.ground_truth["primary_tax_brl"]))
            p_val = (
                pred.predicted_tax_brl
                if (pred.parsed_ok and pred.predicted_tax_brl is not None)
                else None
            )
            is_correct = p_val is not None and abs(p_val - truth) <= tol_brl
            if is_correct:
                exact_matches += 1

            if traj.is_null_flip_control:
                if it.as_of.year >= 2026:
                    n_null_ctrl += 1
                    if (not pred.abstained) and (not is_correct):
                        ffo_count += 1
            else:
                if it.as_of.year >= 2026:
                    n_post_shift += 1
                    if pred.abstained:
                        # No amount was filed: neither stale law nor another error (D068).
                        n_post_abstained += 1
                    elif not is_correct:
                        if (
                            p_val is not None
                            and abs(p_val - gold_2025) <= tol_brl
                            and abs(truth - gold_2025) > tol_brl
                        ):
                            slp_count += 1
                        else:
                            sef_count += 1
                elif it.as_of.year == 2025:
                    n_pre_shift += 1
                    if (
                        not is_correct
                        and p_val is not None
                        and abs(p_val - gold_2033) <= tol_brl
                        and abs(truth - gold_2033) > tol_brl
                    ):
                        rfl_count += 1

    rows = temporal_direction_records(trajectories, predictions_by_task_id, tol_brl)
    stale_n = sum(r["stale_n"] for r in rows)
    antic_n = sum(r["anticipation_n"] for r in rows)
    stale_events = sum(r["stale_count"] for r in rows)
    antic_events = sum(r["anticipation_count"] for r in rows)
    stale_rate = round(stale_events / stale_n, 4) if stale_n else None
    antic_rate = round(antic_events / antic_n, 4) if antic_n else None
    direction = (
        round(stale_events / stale_n - antic_events / antic_n, 4) if stale_n and antic_n else None
    )

    return {
        "n_total": total_eval,
        "exact_accuracy": round(exact_matches / total_eval, 4) if total_eval else 0.0,
        "slp_rate": round(slp_count / n_post_shift, 4) if n_post_shift else 0.0,
        "rfl_rate": round(rfl_count / n_pre_shift, 4) if n_pre_shift else 0.0,
        "ffo_rate": round(ffo_count / n_null_ctrl, 4) if n_null_ctrl else 0.0,
        "sef_rate": round(sef_count / n_post_shift, 4) if n_post_shift else 0.0,
        "slp_count": slp_count,
        "rfl_count": rfl_count,
        "ffo_count": ffo_count,
        "sef_count": sef_count,
        "n_post_shift": n_post_shift,
        "n_post_shift_abstained": n_post_abstained,
        "component_gold_trajectories": sum(1 for r in rows if r["component_gold"]),
        "component_gold_missing_trajectories": sum(1 for r in rows if not r["component_gold"]),
        "stale_component_n": stale_n,
        "stale_component_reported": sum(r["stale_reported"] for r in rows),
        "stale_component_count": stale_events,
        "stale_component_rate": stale_rate,
        "anticipation_component_n": antic_n,
        "anticipation_component_reported": sum(r["anticipation_reported"] for r in rows),
        "anticipation_component_count": antic_events,
        "anticipation_component_rate": antic_rate,
        "stale_minus_anticipation": direction,
    }


# ---------------------------------------------------------------------------
# 5. Paired Cluster-Robust Bootstrap + Design Effect (DEFF) & Holm-Bonferroni
# ---------------------------------------------------------------------------


def cluster_bootstrap_mean(
    values: Sequence[float],
    cluster_ids: Sequence[str],
    n_resamples: int = 2000,
    seed: int = 11,
) -> dict[str, float]:
    """Cluster-robust percentile bootstrap (95% CI) + Design Effect (DEFF)."""
    n = len(values)
    if n == 0:
        return {"mean": 0.0, "ci_low": 0.0, "ci_high": 0.0, "se_cluster": 0.0, "deff": 1.0}

    grouped: dict[str, list[float]] = defaultdict(list)
    for v, cid in zip(values, cluster_ids, strict=True):
        grouped[cid].append(v)
    clusters = list(grouped.values())
    c_count = len(clusters)
    point_mean = sum(values) / n

    rng = random.Random(seed)
    boot_means: list[float] = []
    for _ in range(n_resamples):
        total = 0.0
        cnt = 0
        for _ in range(c_count):
            cl = clusters[rng.randrange(c_count)]
            total += sum(cl)
            cnt += len(cl)
        boot_means.append(total / cnt)

    boot_means.sort()
    ci_low = boot_means[int(0.025 * n_resamples)]
    ci_high = boot_means[int(0.975 * n_resamples)]
    b_mean = sum(boot_means) / n_resamples
    var_cluster = sum((x - b_mean) ** 2 for x in boot_means) / max(1, n_resamples - 1)

    # Naive iid variance of mean for Design Effect (DEFF = Var_cluster / Var_iid)
    var_x = sum((x - point_mean) ** 2 for x in values) / max(1, n - 1)
    var_iid = var_x / n if n > 0 else 0.0
    deff = (var_cluster / var_iid) if var_iid > 1e-12 else 1.0

    return {
        "mean": round(point_mean, 4),
        "ci_low": round(ci_low, 4),
        "ci_high": round(ci_high, 4),
        "se_cluster": round(math.sqrt(var_cluster), 4),
        "deff": round(deff, 3),
        "n_items": n,
        "n_clusters": c_count,
    }


def holm_bonferroni(p_values: Sequence[float]) -> list[float]:
    """Holm-Bonferroni step-down adjusted p-values preserving original index order."""
    m = len(p_values)
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        val = min(1.0, (m - rank) * p)
        running_max = max(running_max, val)
        adjusted[orig_idx] = round(running_max, 6)
    return adjusted


# `primary_tax_brl` is a sum of up to five published values (legacy, CBS, IBS-UF, IBS-Mun, IS) and
# NT 2025.002-RTC validates each published value within R$ 0.01, so the sum is accepted within
# R$ 0.05. `centavo_accuracy` reports the strict count beside it (DECISIONS.md D005, D009).
ACCURACY_TOLERANCE_BRL = Decimal("0.05")


def _norm_field(value: Any) -> Any:
    """Compare declared `fields` across harmless format differences (dots, case, list order)."""
    if isinstance(value, list | tuple | set):
        return sorted(str(_norm_field(v)) for v in value)
    if isinstance(value, bool) or value is None:
        return value
    text = str(value).strip().upper().replace(".", "").replace("-", "")
    return {"TRUE": True, "FALSE": False}.get(text, text)


class MissingPredictionError(KeyError):
    """An item handed to `score_predictions` has no prediction (DECISIONS.md D072).

    A `KeyError`, as the bare lookup raised before, so a caller that caught that still does.
    """

    def __init__(self, task_id: str, n_missing: int, n_items: int) -> None:
        super().__init__(task_id)
        self.task_id = task_id
        self.n_missing = n_missing
        self.n_items = n_items

    def __str__(self) -> str:
        return (
            f"no prediction for {self.task_id} "
            f"({self.n_missing} of {self.n_items} items have none); nothing was scored"
        )


def score_predictions(
    items: Sequence[TaskInstance],
    predictions: Sequence[ModelPrediction],
    profile_name: str = "audit_strict",
    cpa_cost_brl: Decimal = Decimal("150.00"),
    n_bootstrap: int = 1000,
    score_citations: bool = True,
) -> dict:
    """Score a full prediction set under a statutory fiscal cost profile.

    `score_citations=False` is for arms where the rule ids are never shown to the model: an F1
    over internal identifiers it cannot know is reported as null, not as zero.

    Every item needs exactly one prediction. An item without one raises
    `MissingPredictionError` and two predictions for one `task_id` raise `ValueError`; no
    figure is returned for a prediction set that does not cover the items. A prediction for a
    `task_id` that is not among `items` is not read.
    """
    profile = FISCAL_PROFILES[profile_name]
    pred_map: dict[str, ModelPrediction] = {}
    for p in predictions:
        if p.task_id in pred_map:
            raise ValueError(f"two predictions for {p.task_id}")
        pred_map[p.task_id] = p
    # The predictions the loop below priced, in item order. The selective rows are built from
    # this list and not from a second lookup, so the loop is where a missing prediction is met.
    scored: list[ModelPrediction] = []
    losses_bps: list[float] = []
    clusters: list[str] = []
    exact_hits: list[bool] = []
    centavo_hits = 0
    field_scores: list[float] = []
    dag_f1s: list[float] = []
    parse_ok_count = 0
    abstain_count = 0

    for it in items:
        pred = pred_map.get(it.task_id)
        if pred is None:
            raise MissingPredictionError(
                it.task_id, sum(i.task_id not in pred_map for i in items), len(items)
            )
        scored.append(pred)
        truth = Decimal(str(it.ground_truth["primary_tax_brl"]))
        if pred.parsed_ok:
            parse_ok_count += 1
        if pred.abstained:
            abstain_count += 1
        l_brl = fiscal_loss_brl(
            pred.predicted_tax_brl,
            truth,
            profile,
            abstained=pred.abstained,
            cpa_cost_brl=cpa_cost_brl,
            parsed_ok=pred.parsed_ok,
        )
        base_brl = positive_base_brl(it.transaction_value_brl, it.task_id)
        losses_bps.append(efl_bps_item(l_brl, base_brl))
        clusters.append(it.cluster_id)
        hit = (
            pred.parsed_ok
            and (not pred.abstained)
            and pred.predicted_tax_brl is not None
            and abs(pred.predicted_tax_brl - truth) <= ACCURACY_TOLERANCE_BRL
        )
        exact_hits.append(hit)
        centavo_hits += int(hit and pred.predicted_tax_brl == truth)
        wanted = TARGET_FIELDS.get(it.family, ())
        if wanted:
            got = pred.predicted_fields if (pred.parsed_ok and not pred.abstained) else {}
            field_scores.append(
                sum(_norm_field(got.get(k)) == _norm_field(it.ground_truth.get(k)) for k in wanted)
                / len(wanted)
            )
        gold_rules = [s.rule_id for s in it.proof_dag]
        dag_f1s.append(citation_dag_f1(pred.cited_rule_ids, gold_rules))

    efl_stats = cluster_bootstrap_mean(losses_bps, clusters, n_resamples=n_bootstrap)
    # The three selective-prediction blocks have one definition, in `analysis.selective`
    # (DECISIONS.md D068). Imported here because that module reads this one.
    from contabench.analysis import selective

    rows = selective.build_rows(items, scored)
    nev = selective.as_answered_nev(rows, profile, cpa_cost_brl)
    calib = selective.calibration_of_reported(rows)
    aurc = selective.public(selective.risk_coverage(rows, profile))

    n = len(items)
    return {
        "profile": profile_name,
        "gamma": float(profile.gamma),
        "n_items": n,
        "parse_rate": round(parse_ok_count / n, 4) if n else 0.0,
        "abstain_rate": round(abstain_count / n, 4) if n else 0.0,
        "exact_accuracy": round(sum(exact_hits) / n, 4) if n else 0.0,
        "accuracy_tolerance_brl": str(ACCURACY_TOLERANCE_BRL),
        "centavo_accuracy": round(centavo_hits / n, 4) if n else 0.0,
        "fields_accuracy": round(sum(field_scores) / len(field_scores), 4)
        if field_scores
        else None,
        "n_items_with_fields": len(field_scores),
        "citation_dag_f1": (round(sum(dag_f1s) / n, 4) if n else 0.0) if score_citations else None,
        "efl_bps": efl_stats,
        "nev": nev,
        "calibration": calib,
        "selective": aurc,
    }


def null_control_flip_metrics(
    trajectories: Sequence[TemporalTrajectory],
    predictions_by_task_id: dict[str, ModelPrediction],
    tol_brl: Decimal = Decimal("0.05"),
) -> dict[str, dict[str, float | int | None]]:
    """False flips on null controls: did the answer move between dates when the gold did not?

    Groups: one per era-held window, `era_held_all`, and `export_immunity`. An answer is usable
    when it was parsed, is not an abstention and carries an amount; an unparseable answer is
    never read as R$ 0.00. Per trajectory:

    - flipped: two usable answers differ by more than `2 * tol_brl` (so five answers that are
      each within `tol_brl` of the gold can never count as a flip);
    - constant: all answers usable and within `2 * tol_brl` of each other;
    - unevaluable: otherwise (the missing answers could still hide a flip).

    `flip_rate` is flipped / (flipped + constant), None when that is 0 / 0. `flip_rate_low` and
    `flip_rate_high` count every unevaluable trajectory as constant and as flipped.
    """
    groups: dict[str, dict[str, int]] = {
        name: {
            "n_trajectories": 0,
            "flipped": 0,
            "constant": 0,
            "constant_correct": 0,
            "unevaluable": 0,
            "n_items": 0,
            "n_items_correct": 0,
        }
        for name in (*ERA_HELD_WINDOW_ORDER, "era_held_all", "export_immunity")
    }
    for traj in trajectories:
        if not traj.is_null_flip_control:
            continue
        window = era_held_window(traj)
        names = ("export_immunity",) if window is None else (window, "era_held_all")
        usable: list[Decimal] = []
        n_correct = 0
        for it in traj.items:
            pred = predictions_by_task_id.get(it.task_id)
            if (
                pred is None
                or not pred.parsed_ok
                or pred.abstained
                or pred.predicted_tax_brl is None
            ):
                continue
            usable.append(pred.predicted_tax_brl)
            truth = Decimal(str(it.ground_truth["primary_tax_brl"]))
            if abs(pred.predicted_tax_brl - truth) <= tol_brl:
                n_correct += 1
        moved = len(usable) >= 2 and (max(usable) - min(usable)) > 2 * tol_brl
        complete = len(usable) == len(traj.items)
        for name in names:
            g = groups[name]
            g["n_trajectories"] += 1
            g["n_items"] += len(traj.items)
            g["n_items_correct"] += n_correct
            if moved:
                g["flipped"] += 1
            elif complete:
                g["constant"] += 1
                if n_correct == len(traj.items):
                    g["constant_correct"] += 1
            else:
                g["unevaluable"] += 1

    out: dict[str, dict[str, float | int | None]] = {}
    for name, g in groups.items():
        decided = g["flipped"] + g["constant"]
        n = g["n_trajectories"]
        out[name] = {
            **g,
            "flip_rate": round(g["flipped"] / decided, 4) if decided else None,
            "flip_rate_low": round(g["flipped"] / n, 4) if n else None,
            "flip_rate_high": round((g["flipped"] + g["unevaluable"]) / n, 4) if n else None,
            "item_accuracy": round(g["n_items_correct"] / g["n_items"], 4)
            if g["n_items"]
            else None,
        }
    return out
