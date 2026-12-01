"""Statutory asymmetric fiscal loss, selective prediction, calibration, 4-way temporal
decomposition, and paired cluster-robust bootstrap with Design Effect (DEFF).
"""

from __future__ import annotations

import math
import random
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


def efl_bps_item(
    loss_brl: Decimal,
    transaction_value_brl: Decimal,
) -> float:
    """Scale-normalized Expected Fiscal Loss in basis points of transaction base."""
    if transaction_value_brl <= 0:
        return 0.0
    return float((loss_brl / transaction_value_brl) * Decimal("10000"))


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
# 2. Selective Prediction: Value-Aware Chow Rule, AURC / E-AURC, NEV
# ---------------------------------------------------------------------------


def risk_coverage_aurc(
    losses: Sequence[float],
    risk_scores: Sequence[float],
) -> dict[str, float]:
    """Compute AURC and Excess AURC (E-AURC) over risk-coverage curve.

    `risk_scores`: higher score = higher predicted risk (escalated first).
    """
    n = len(losses)
    if n == 0:
        return {"aurc": 0.0, "oracle_aurc": 0.0, "e_aurc": 0.0}

    def _aurc_order(order: list[int]) -> float:
        cum = 0.0
        total_risk = 0.0
        for k, idx in enumerate(order, start=1):
            cum += losses[idx]
            total_risk += cum / k
        return total_risk / n

    pred_order = sorted(range(n), key=lambda i: risk_scores[i])  # lowest risk retained first
    oracle_order = sorted(range(n), key=lambda i: losses[i])
    aurc = _aurc_order(pred_order)
    oracle = _aurc_order(oracle_order)
    return {
        "aurc": round(aurc, 4),
        "oracle_aurc": round(oracle, 4),
        "e_aurc": round(max(0.0, aurc - oracle), 4),
    }


def net_economic_value(
    policy_losses_brl: Sequence[float],
    never_abstain_losses_brl: Sequence[float],
    cpa_cost_brl: float = 150.0,
) -> dict[str, float]:
    """Compute Net Economic Value (NEV) relative to min(never_abstain, always_abstain)."""
    n = len(policy_losses_brl)
    if n == 0:
        return {"policy_mean_brl": 0.0, "floor_mean_brl": 0.0, "nev_brl": 0.0}
    pol_mean = sum(policy_losses_brl) / n
    never_mean = sum(never_abstain_losses_brl) / n
    always_mean = cpa_cost_brl
    floor_mean = min(never_mean, always_mean)
    return {
        "policy_mean_brl": round(pol_mean, 4),
        "never_abstain_mean_brl": round(never_mean, 4),
        "always_abstain_mean_brl": round(always_mean, 4),
        "floor_mean_brl": round(floor_mean, 4),
        "nev_brl": round(floor_mean - pol_mean, 4),
    }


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
# 4. 4-Way Temporal Failure Decomposition (T7: SLP, RFL, FFO, SEF)
# ---------------------------------------------------------------------------


def decompose_temporal_errors(
    trajectories: Sequence[TemporalTrajectory],
    predictions_by_task_id: dict[str, ModelPrediction],
    tol_brl: Decimal = Decimal("0.05"),
) -> dict[str, float | int]:
    """Compute SLP, RFL, FFO, and SEF across milestone trajectories and export controls.

    `ffo_rate` counts any wrong answer on an export control dated 2026 or later; it does not
    check that the answer moved between dates. Era-held controls are not counted here.
    """
    n_post_shift = 0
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
            # scores them. Skipping them keeps these counts equal to the pre-D026 ones.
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
                    if not is_correct:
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
    """
    profile = FISCAL_PROFILES[profile_name]
    pred_map = {p.task_id: p for p in predictions}
    losses_bps: list[float] = []
    losses_brl: list[float] = []
    never_abs_brl: list[float] = []
    clusters: list[str] = []
    exact_hits: list[bool] = []
    centavo_hits = 0
    field_scores: list[float] = []
    dag_f1s: list[float] = []
    confs: list[float] = []
    parse_ok_count = 0
    abstain_count = 0

    for it in items:
        pred = pred_map[it.task_id]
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
        l_never = fiscal_loss_brl(
            pred.predicted_tax_brl,
            truth,
            profile,
            abstained=False,
            cpa_cost_brl=cpa_cost_brl,
            parsed_ok=pred.parsed_ok,
        )
        losses_brl.append(float(l_brl))
        never_abs_brl.append(float(l_never))
        losses_bps.append(efl_bps_item(l_brl, it.transaction_value_brl))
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
        confs.append(pred.confidence if pred.confidence is not None else 0.5)

    efl_stats = cluster_bootstrap_mean(losses_bps, clusters, n_resamples=n_bootstrap)
    nev = net_economic_value(losses_brl, never_abs_brl, cpa_cost_brl=float(cpa_cost_brl))
    calib = calibration_metrics(confs, exact_hits)
    risk_scores = [1.0 - c for c in confs]
    aurc = risk_coverage_aurc(losses_bps, risk_scores)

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
