"""Selective prediction, abstention floors, confidence parsing and loss-profile sign analysis.

Reads parsed answers and gold; calls no model. Amounts are `Decimal`, means are `Fraction`, and a
float appears only in the Student-t arithmetic borrowed from `contabench.analysis.confirmatory`.

This module is the one definition of the selective-prediction figures (DECISIONS.md D068).
`contabench.eval.loss.score_predictions` calls it for its `nev`, `selective` and `calibration`
blocks, and `contabench.calibration.calibrator.fit_val_cal_policy` reads the same rows. The
definitions (D050), which the scorer's deleted functions did not follow:

- the loss an abstaining answer would have had is not known (the parser drops the amount when
  `abstain` is true), so the never-abstain reference and the NEV are given as a low and a high
  value instead of pricing the abstention as a zero declaration;
- a missing confidence is not replaced by 0.5: such an answer is ranked last, and a threshold
  policy escalates it;
- risk-coverage averages over tied confidences, so the area does not depend on item order;
- NEV above zero is tested against both trivial policies at once, with the cluster as the unit;
- under- and over-payment are kept apart, which makes every profile's loss a linear function of
  two totals and gives the asymmetry at which two arms swap rank;
- T7 stale-law persistence is counted with abstentions set apart from wrong answers.

`FIGURE_STATUS` says, for every figure this module writes, whether a registered endpoint reads
it. `data/manifests/selective_figures.json` lists them with the artifacts that carry them.
"""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

from contabench.analysis.confirmatory import cluster_t_interval, t_cdf
from contabench.eval.loss import ACCURACY_TOLERANCE_BRL, calibration_metrics, positive_base_brl
from contabench.harness import strict_json
from contabench.harness.api_runner import parse_strict_json_prediction, strict_confidence
from contabench.schema import FiscalCostProfile, ModelPrediction, TaskInstance, TemporalTrajectory
from contabench.t7_design import era_held_window

ZERO = Decimal("0.00")
BPS = 10_000

# ---------------------------------------------------------------------------
# 1. What happened to the confidence field of one raw answer
# ---------------------------------------------------------------------------

CONFIDENCE_STATUSES: tuple[str, ...] = (
    "reported",  # a JSON number in [0, 1]
    "absent",  # no `confidence` key; the answer is kept, with no confidence
    "null",  # `confidence` is null; same treatment
    "not_a_number",  # string, boolean, list, object: the answer is unparseable
    "non_finite",  # NaN or an infinity: unparseable
    "out_of_range",  # a number outside [0, 1]: unparseable
    "answer_unparseable",  # the answer fails for a reason other than its confidence
)
CONFIDENCE_FAILURES: tuple[str, ...] = ("not_a_number", "non_finite", "out_of_range")
_FENCE = re.compile(r"```(?:json)?\s*(\{.*\})\s*```", flags=re.DOTALL)


def _parses(raw_text: str) -> bool:
    return parse_strict_json_prediction(raw_text, "probe", "probe", "probe").parsed_ok


def _loaded_object(raw_text: str) -> dict[str, Any] | None:
    """The JSON object of an answer the parser accepts, or would accept without its confidence."""
    text = raw_text.strip()
    fenced = _FENCE.fullmatch(text)
    try:
        # A repeated key is refused here as the parser refuses it (D077): dropping one of the
        # two values and asking the parser again would call the answer's own failure a
        # confidence failure. NaN and the infinities are read, so that `non_finite` can be told.
        obj = strict_json.loads(fenced.group(1) if fenced else text, allow_constants=True)
    except (ValueError, RecursionError):  # JSONDecodeError is a ValueError
        return None
    if not isinstance(obj, dict):
        return None
    if _parses(raw_text):
        return obj
    without = {k: v for k, v in obj.items() if k != "confidence"}
    return obj if "confidence" in obj and _parses(json.dumps(without)) else None


def confidence_status(raw_text: str) -> str:
    """One of `CONFIDENCE_STATUSES` for a raw answer.

    A confidence failure is reported only when the confidence is the sole reason the answer is
    unparseable: the same object without the key parses. Otherwise `answer_unparseable`.
    """
    obj = _loaded_object(raw_text)
    if obj is None:
        return "answer_unparseable"
    if "confidence" not in obj:
        return "absent"
    value = obj["confidence"]
    if value is None:
        return "null"
    try:
        strict_confidence(value)
    except ValueError:
        if isinstance(value, bool) or not isinstance(value, int | float):
            return "not_a_number"
        if isinstance(value, float) and not math.isfinite(value):
            return "non_finite"
        return "out_of_range"
    return "reported"


def confidence_census(raw_texts: Sequence[str]) -> dict[str, int]:
    """Count of raw answers per confidence status, every status present."""
    counts = dict.fromkeys(CONFIDENCE_STATUSES, 0)
    for text in raw_texts:
        counts[confidence_status(text)] += 1
    return counts


# ---------------------------------------------------------------------------
# 2. One row per item: what was answered, by how much it is off, in which direction
# ---------------------------------------------------------------------------

ANSWERED = "answered"
SELF_ABSTAINED = "self_abstained"
UNPARSEABLE = "unparseable"


@dataclass(frozen=True)
class SelectiveRow:
    """One scored item.

    `signed_error_brl` is answer minus gold: negative is tax underpaid. An unparseable answer and
    a parsed answer without an amount are a zero declaration (`fiscal_loss_brl`), so their error
    is minus the gold. A self-abstention has no amount and its error is None.
    """

    task_id: str
    cluster_id: str
    family: str
    value_brl: Decimal
    truth_brl: Decimal
    state: str
    signed_error_brl: Decimal | None
    confidence: float | None

    @property
    def correct(self) -> bool:
        """Same rule as `score_predictions`: parsed, answered, within the accuracy tolerance."""
        return (
            self.state == ANSWERED
            and self.signed_error_brl is not None
            and abs(self.signed_error_brl) <= ACCURACY_TOLERANCE_BRL
        )


def build_rows(
    items: Sequence[TaskInstance], predictions: Sequence[ModelPrediction]
) -> list[SelectiveRow]:
    """Rows in item order. Every item needs exactly one prediction.

    An item whose transaction value is zero or negative raises `ValueError` (DECISIONS.md
    D103): the per-value readings below would otherwise count its loss as nothing.
    """
    by_id: dict[str, ModelPrediction] = {}
    for pred in predictions:
        if pred.task_id in by_id:
            raise ValueError(f"two predictions for {pred.task_id}")
        by_id[pred.task_id] = pred
    rows: list[SelectiveRow] = []
    for it in items:
        pred = by_id.get(it.task_id)
        if pred is None:
            raise ValueError(f"no prediction for {it.task_id}")
        truth = Decimal(str(it.ground_truth["primary_tax_brl"]))
        if pred.abstained:
            state, error = SELF_ABSTAINED, None
        elif not pred.parsed_ok or pred.predicted_tax_brl is None:
            # No usable amount: a zero declaration, as `fiscal_loss_brl` prices it.
            state, error = UNPARSEABLE, -truth
        else:
            state, error = ANSWERED, pred.predicted_tax_brl - truth
        rows.append(
            SelectiveRow(
                task_id=it.task_id,
                cluster_id=it.cluster_id,
                family=it.family,
                value_brl=positive_base_brl(it.transaction_value_brl, it.task_id),
                truth_brl=truth,
                state=state,
                signed_error_brl=error,
                confidence=pred.confidence if state == ANSWERED else None,
            )
        )
    return rows


def answered_loss_brl(row: SelectiveRow, profile: FiscalCostProfile) -> Decimal | None:
    """Loss if the row's answer is filed. None for a self-abstention: there is no answer."""
    error = row.signed_error_brl
    if error is None:
        return None
    if error < 0:
        return profile.c_under * (-error) + profile.c_fixed
    if error > 0:
        return profile.c_over * error
    return ZERO


def zero_declaration_loss_brl(row: SelectiveRow, profile: FiscalCostProfile) -> Decimal:
    """Loss of declaring no tax on the row: the high end of the never-abstain reference on a
    self-abstention, and the loss of an unparseable answer."""
    if row.truth_brl > 0:
        return profile.c_under * row.truth_brl + profile.c_fixed
    return ZERO


# ---------------------------------------------------------------------------
# 3. Escalation policies and the NEV, with what is not identified kept as a range
# ---------------------------------------------------------------------------

Policy = Callable[[SelectiveRow], bool]  # True: send the row to the reviewer


def never_escalate(row: SelectiveRow) -> bool:
    return False


def always_escalate(row: SelectiveRow) -> bool:
    return True


def confidence_threshold(threshold: float) -> Policy:
    """Escalate below the threshold. An answer with no confidence is escalated."""

    def policy(row: SelectiveRow) -> bool:
        return row.confidence is None or row.confidence < threshold

    return policy


def chow_policy(should_escalate: Callable[[float, Decimal], bool]) -> Policy:
    """Wrap `CalibratedChowPolicy.should_escalate`. No confidence means escalate."""

    def policy(row: SelectiveRow) -> bool:
        return row.confidence is None or should_escalate(row.confidence, row.value_brl)

    return policy


def hindsight_policy(profile: FiscalCostProfile, cpa_cost_brl: Decimal) -> Policy:
    """Escalate exactly the answers that cost more than review. Uses gold: an upper bound on
    what any confidence can achieve, never a policy a model could run."""

    def policy(row: SelectiveRow) -> bool:
        loss = answered_loss_brl(row, profile)
        return loss is not None and loss > cpa_cost_brl

    return policy


def _mean(total: Decimal | Fraction | int, n: int) -> Fraction:
    return Fraction(total) / n if n else Fraction(0)


def fmt(value: Fraction | Decimal | None, places: int = 4) -> str | None:
    """Fixed-point text of an exact value, rounded half-even. Text, so no float is stored."""
    if value is None:
        return None
    frac = Fraction(value)
    with localcontext() as ctx:
        ctx.prec = 60
        dec = Decimal(frac.numerator) / Decimal(frac.denominator)
        out = dec.quantize(Decimal(1).scaleb(-places))
    return format(abs(out) if out == 0 else out, "f")


def _one_sided(values: Sequence[Fraction]) -> dict[str, Any]:
    """Cluster-t reading of mean > 0 on one value per cluster."""
    interval = cluster_t_interval(values)
    if interval.degenerate:
        p = 0.0 if interval.mean > 0 else 1.0
    else:
        p = 1.0 - t_cdf(float(interval.mean) / interval.se, interval.n_clusters - 1)
    return {**interval.to_json(), "p_one_sided": round(p, 6)}


def cluster_values(rows: Sequence[SelectiveRow], per_row: Sequence[Decimal]) -> list[Fraction]:
    """Cluster totals scaled by clusters over items, so their mean is the item mean."""
    totals: dict[str, Decimal] = defaultdict(Decimal)
    for row, value in zip(rows, per_row, strict=True):
        totals[row.cluster_id] += value
    scale = Fraction(len(totals), len(rows))
    return [Fraction(totals[c]) * scale for c in sorted(totals)]


def evaluate_policy(
    rows: Sequence[SelectiveRow],
    policy: Policy,
    profile: FiscalCostProfile,
    cpa_cost_brl: Decimal,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Expected loss of an escalation policy and its NEV against the two trivial policies.

    A self-abstention is always reviewed, whatever the policy says. Its loss under never-abstain
    is unknown, so that reference has a low value (the dropped answer was right: 0) and a high
    value (a zero declaration), and NEV inherits the range.

    `nev_positive` is an intersection-union test: NEV is above zero only if the policy beats
    never-abstain (low reference) and always-abstain, so the p-value is the larger of the two
    one-sided cluster-t p-values. It is None with fewer than two clusters.
    """
    n = len(rows)
    if n == 0:
        raise ValueError("no rows")
    policy_loss: list[Decimal] = []
    never_low: list[Decimal] = []
    never_high: list[Decimal] = []
    escalated = self_abstained = 0
    for row in rows:
        answered = answered_loss_brl(row, profile)
        if answered is None:
            self_abstained += 1
            policy_loss.append(cpa_cost_brl)
            never_low.append(ZERO)
            never_high.append(zero_declaration_loss_brl(row, profile))
            continue
        never_low.append(answered)
        never_high.append(answered)
        if policy(row):
            escalated += 1
            policy_loss.append(cpa_cost_brl)
        else:
            policy_loss.append(answered)

    el_policy = _mean(sum(policy_loss, ZERO), n)
    el_never_low = _mean(sum(never_low, ZERO), n)
    el_never_high = _mean(sum(never_high, ZERO), n)
    el_always = Fraction(cpa_cost_brl)
    nev_low = min(el_never_low, el_always) - el_policy
    nev_high = min(el_never_high, el_always) - el_policy

    test: dict[str, Any] | None = None
    if len({row.cluster_id for row in rows}) >= 2:
        vs_never = _one_sided(
            cluster_values(rows, [a - b for a, b in zip(never_low, policy_loss, strict=True)])
        )
        vs_always = _one_sided(cluster_values(rows, [cpa_cost_brl - b for b in policy_loss]))
        p = max(vs_never["p_one_sided"], vs_always["p_one_sided"])
        test = {
            "vs_never_abstain": vs_never,
            "vs_always_abstain": vs_always,
            "p_intersection_union": p,
            "alpha": alpha,
            "nev_above_zero": bool(p < alpha),
        }
    return {
        "n_items": n,
        "n_reviewed": escalated + self_abstained,
        "n_escalated_by_policy": escalated,
        "n_self_abstained": self_abstained,
        "review_rate": fmt(Fraction(escalated + self_abstained, n)),
        "el_policy_brl": fmt(el_policy),
        "el_never_abstain_low_brl": fmt(el_never_low),
        "el_never_abstain_high_brl": fmt(el_never_high),
        "el_always_abstain_brl": fmt(el_always),
        "nev_low_brl": fmt(nev_low),
        "nev_high_brl": fmt(nev_high),
        "nev_identified": self_abstained == 0,
        "nev_positive": test,
        "exact": {
            "el_policy": el_policy,
            "el_never_low": el_never_low,
            "el_never_high": el_never_high,
            "nev_low": nev_low,
            "nev_high": nev_high,
        },
    }


def public(result: Mapping[str, Any]) -> dict[str, Any]:
    """Drop the `exact` Fractions before a result is written as JSON."""
    return {k: v for k, v in result.items() if k != "exact"}


AS_ANSWERED = "as_answered"


def as_answered_nev(
    rows: Sequence[SelectiveRow], profile: FiscalCostProfile, cpa_cost_brl: Decimal
) -> dict[str, Any] | None:
    """The `nev` block of `score_predictions`: the answers as given, no policy added.

    The only reviews are the model's own abstentions. With none, the policy is never-abstain
    and NEV is zero or minus the amount by which review is cheaper; it cannot be above zero.
    None when there is no row.
    """
    if not rows:
        return None
    return {
        "policy": AS_ANSWERED,
        **public(evaluate_policy(rows, never_escalate, profile, cpa_cost_brl)),
    }


# ---------------------------------------------------------------------------
# 3b. H4, as PRE-REGISTRATION.md words it after D068
# ---------------------------------------------------------------------------

H4_ALPHA = 0.01
H4_ZERO_SHOT = AS_ANSWERED
H4_RECALIBRATED = "chow_val_cal"


def h4_model_reading(
    rows: Sequence[SelectiveRow],
    chow_should_escalate: Callable[[float, Decimal], bool],
    profile: FiscalCostProfile,
    cpa_cost_brl: Decimal,
) -> dict[str, Any]:
    """Both halves of H4 for one model on one answer set.

    Zero-shot: the answers as given; the model's own `abstain` is the only escalation and no
    threshold is applied to its confidence. It counts as "NEV not above zero" when even the
    high end of the range is at or below zero, as "NEV above zero" when the low end is above
    zero, and as `not_identified` in between.

    Recalibrated: the Chow policy fitted on `val_cal`, applied to the same answers. The p-value
    is the intersection-union one of `evaluate_policy` (never-abstain at its low reference), to
    be Holm-adjusted across models by `h4_reading`.
    """
    zero = evaluate_policy(rows, never_escalate, profile, cpa_cost_brl)
    chow = evaluate_policy(rows, chow_policy(chow_should_escalate), profile, cpa_cost_brl)
    if zero["exact"]["nev_high"] <= 0:
        zero_class = "not_above_zero"
    elif zero["exact"]["nev_low"] > 0:
        zero_class = "above_zero"
    else:
        zero_class = "not_identified"
    test = chow["nev_positive"]
    return {
        "zero_shot": {"policy": H4_ZERO_SHOT, "class": zero_class, **public(zero)},
        "recalibrated": {"policy": H4_RECALIBRATED, **public(chow)},
        "recalibrated_p": None if test is None else test["p_intersection_union"],
    }


def h4_reading(per_model: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """H4 over the tested models, from one `h4_model_reading` each.

    First half: more than half of the models are `not_above_zero` zero-shot; a model whose
    range straddles zero is in the denominator and not in the count. Second half: every model's
    recalibrated NEV is above zero at Holm-adjusted p below `H4_ALPHA`, and the low end of its
    range is above zero. A model with no p-value (fewer than two clusters) fails the second
    half. H4 is supported when both halves hold.
    """
    from contabench.eval.loss import holm_bonferroni

    names = sorted(per_model)
    if not names:
        raise ValueError("no model")
    raw = [per_model[m]["recalibrated_p"] for m in names]
    adjusted = holm_bonferroni([1.0 if p is None else p for p in raw])
    models: dict[str, Any] = {}
    n_not_above = 0
    all_recalibrated = True
    for name, p_raw, p_adj in zip(names, raw, adjusted, strict=True):
        reading = per_model[name]
        nev_low = Decimal(reading["recalibrated"]["nev_low_brl"])
        ok = p_raw is not None and p_adj < H4_ALPHA and nev_low > 0
        n_not_above += reading["zero_shot"]["class"] == "not_above_zero"
        all_recalibrated = all_recalibrated and ok
        models[name] = {
            "zero_shot_class": reading["zero_shot"]["class"],
            "recalibrated_p": p_raw,
            "recalibrated_p_holm": None if p_raw is None else p_adj,
            "recalibrated_nev_above_zero": ok,
        }
    first = 2 * n_not_above > len(names)
    return {
        "alpha": H4_ALPHA,
        "n_models": len(names),
        "n_zero_shot_not_above_zero": n_not_above,
        "zero_shot_half_holds": first,
        "recalibrated_half_holds": all_recalibrated,
        "h4_supported": first and all_recalibrated,
        "models": models,
    }


# ---------------------------------------------------------------------------
# 4. Risk-coverage with ties averaged
# ---------------------------------------------------------------------------


def risk_coverage(
    rows: Sequence[SelectiveRow], profile: FiscalCostProfile, in_bps: bool = True
) -> dict[str, Any]:
    """Area under the risk-coverage curve over the rows that carry an answer.

    Answers are kept from the most confident down. Answers with the same confidence enter in
    every order with equal weight (the expected curve under a random tie-break), and answers with
    no confidence come last as one tie. So the area is a function of the set of rows, not of
    their order, and a constant confidence gives exactly the mean loss (`random_aurc`).
    Self-abstentions carry no answer and are left out; `n_excluded_self_abstained` counts them.
    """
    losses: list[tuple[float, Fraction]] = []
    excluded = 0
    for row in rows:
        loss = answered_loss_brl(row, profile)
        if loss is None:
            excluded += 1
            continue
        unit = Fraction(loss)
        if in_bps:
            unit = unit * BPS / Fraction(row.value_brl) if row.value_brl > 0 else Fraction(0)
        # Missing confidence sorts below every reported one.
        losses.append((row.confidence if row.confidence is not None else -1.0, unit))
    n = len(losses)
    out: dict[str, Any] = {
        "n_answers": n,
        "n_excluded_self_abstained": excluded,
        "n_without_confidence": sum(1 for conf, _ in losses if conf < 0),
        "unit": "bps" if in_bps else "brl",
        "aurc": None,
        "oracle_aurc": None,
        "random_aurc": None,
        "e_aurc": None,
        "exact": {"aurc": None, "oracle_aurc": None, "random_aurc": None},
    }
    if n == 0:
        return out
    groups: dict[float, list[Fraction]] = defaultdict(list)
    for conf, unit in losses:
        groups[conf].append(unit)
    area = cum = Fraction(0)
    k = 0
    for conf in sorted(groups, reverse=True):
        group = groups[conf]
        step = sum(group, Fraction(0)) / len(group)
        for j in range(1, len(group) + 1):
            area += (cum + j * step) / (k + j)
        cum += step * len(group)
        k += len(group)
    oracle_cum = oracle_area = Fraction(0)
    for idx, unit in enumerate(sorted(u for _, u in losses), start=1):
        oracle_cum += unit
        oracle_area += oracle_cum / idx
    aurc, oracle, random_aurc = area / n, oracle_area / n, cum / n
    out.update(
        aurc=fmt(aurc),
        oracle_aurc=fmt(oracle),
        random_aurc=fmt(random_aurc),
        e_aurc=fmt(aurc - oracle),
        exact={"aurc": aurc, "oracle_aurc": oracle, "random_aurc": random_aurc},
    )
    return out


def calibration_of_reported(rows: Sequence[SelectiveRow]) -> dict[str, Any]:
    """Calibration over answers that state a confidence; the rest are counted, not imputed."""
    used = [row for row in rows if row.state == ANSWERED and row.confidence is not None]
    return {
        "n_items": len(rows),
        "n_with_confidence": len(used),
        "n_answered_without_confidence": sum(
            1 for row in rows if row.state == ANSWERED and row.confidence is None
        ),
        "n_unparseable": sum(1 for row in rows if row.state == UNPARSEABLE),
        "n_self_abstained": sum(1 for row in rows if row.state == SELF_ABSTAINED),
        "metrics": calibration_metrics(
            [float(row.confidence or 0.0) for row in used], [row.correct for row in used]
        )
        if used
        else None,
    }


# ---------------------------------------------------------------------------
# 5. Sign of the error and the asymmetry of the profiles
# ---------------------------------------------------------------------------


def sign_decomposition(rows: Sequence[SelectiveRow]) -> dict[str, Any]:
    """Under- and over-payment kept apart, in BRL and relative to the transaction value.

    For any profile with no fixed charge, the summed loss of the answers is
    `c_under * under_brl + c_over * over_brl`, and the summed loss over value is
    `c_under * under_over_value + c_over * over_over_value` (`profile_loss_from_signs`).
    """
    n_under = n_over = n_exact = n_abst = n_unparseable = n_unparseable_free = 0
    under_brl = over_brl = ZERO
    under_rel = over_rel = abst_inv_value = Fraction(0)
    for row in rows:
        if row.state == UNPARSEABLE:
            n_unparseable += 1
            n_unparseable_free += int(row.truth_brl == 0)
        error = row.signed_error_brl
        value = Fraction(row.value_brl)
        if error is None:
            n_abst += 1
            if value > 0:
                abst_inv_value += 1 / value
        elif error < 0:
            n_under += 1
            under_brl += -error
            if value > 0:
                under_rel += Fraction(-error) / value
        elif error > 0:
            n_over += 1
            over_brl += error
            if value > 0:
                over_rel += Fraction(error) / value
        else:
            n_exact += 1
    return {
        "n_items": len(rows),
        "n_under": n_under,
        "n_over": n_over,
        "n_exact": n_exact,
        "n_self_abstained": n_abst,
        "n_unparseable": n_unparseable,
        "n_unparseable_on_zero_gold": n_unparseable_free,
        "under_brl": str(under_brl),
        "over_brl": str(over_brl),
        "exact": {
            "under_brl": under_brl,
            "over_brl": over_brl,
            "under_over_value": under_rel,
            "over_over_value": over_rel,
            "abstained_inverse_value": abst_inv_value,
        },
    }


def profile_loss_from_signs(
    signs: Mapping[str, Any], profile: FiscalCostProfile, cpa_cost_brl: Decimal
) -> dict[str, Fraction]:
    """Mean loss in BRL and EFL in bps, rebuilt from the two totals and the abstention count."""
    if profile.c_fixed != 0:
        raise ValueError("the linear form holds only for profiles without a fixed charge")
    exact = signs["exact"]
    n = signs["n_items"]
    total_brl = (
        profile.c_under * exact["under_brl"]
        + profile.c_over * exact["over_brl"]
        + cpa_cost_brl * signs["n_self_abstained"]
    )
    total_rel = (
        Fraction(profile.c_under) * exact["under_over_value"]
        + Fraction(profile.c_over) * exact["over_over_value"]
        + Fraction(cpa_cost_brl) * exact["abstained_inverse_value"]
    )
    return {"mean_brl": _mean(total_brl, n), "efl_bps": total_rel * BPS / n if n else Fraction(0)}


def critical_gamma(signs_a: Mapping[str, Any], signs_b: Mapping[str, Any]) -> dict[str, Any]:
    """The asymmetry `c_under / c_over` at which arms A and B have equal EFL.

    Without abstentions EFL is proportional to `gamma * U + O` (U, O: under- and over-payment
    over value), so the order of two arms depends on gamma alone and can change at most once, at
    `(O_b - O_a) / (U_a - U_b)`. Reported only when that value is positive; with an abstention in
    either arm the order also depends on the review fee and no single value exists.
    """
    if signs_a["n_items"] != signs_b["n_items"]:
        raise ValueError("arms must cover the same items")
    if signs_a["n_self_abstained"] or signs_b["n_self_abstained"]:
        return {"gamma": None, "reason": "an arm abstains; the order also depends on the fee"}
    du = signs_a["exact"]["under_over_value"] - signs_b["exact"]["under_over_value"]
    do = signs_b["exact"]["over_over_value"] - signs_a["exact"]["over_over_value"]
    if du == 0:
        return {"gamma": None, "reason": "equal underpayment; one order at every gamma"}
    gamma = do / du
    if gamma <= 0:
        return {"gamma": None, "reason": "one arm is at least as good at every gamma"}
    return {
        "gamma": fmt(gamma, 6),
        "gamma_exact": str(gamma),
        "a_better_below": bool(du > 0),
        "reason": "A underpays more and overpays less than B"
        if du > 0
        else "A underpays less and overpays more than B",
    }


def kendall_tau_b(xs: Sequence[Fraction | float], ys: Sequence[Fraction | float]) -> float | None:
    """Kendall's tau-b; None when either side is constant."""
    if len(xs) != len(ys):
        raise ValueError("unequal lengths")
    conc = disc = tie_x = tie_y = 0
    for i in range(len(xs)):
        for j in range(i + 1, len(xs)):
            dx = (xs[i] > xs[j]) - (xs[i] < xs[j])
            dy = (ys[i] > ys[j]) - (ys[i] < ys[j])
            if dx == 0 and dy == 0:
                continue
            if dx == 0:
                tie_x += 1
            elif dy == 0:
                tie_y += 1
            elif dx == dy:
                conc += 1
            else:
                disc += 1
    denom = math.sqrt((conc + disc + tie_x) * (conc + disc + tie_y))
    return round((conc - disc) / denom, 6) if denom else None


# ---------------------------------------------------------------------------
# 6. T7: stale-law persistence with abstentions set apart
# ---------------------------------------------------------------------------


def slp_under_abstention(
    trajectories: Sequence[TemporalTrajectory],
    predictions_by_task_id: Mapping[str, ModelPrediction],
    tol_brl: Decimal = ACCURACY_TOLERANCE_BRL,
) -> dict[str, Any]:
    """Total-level stale-law persistence (SLP) and its mirror (RFL) on treated trajectories.

    Same events as `decompose_temporal_errors`: SLP is a wrong answer dated 2026 or later that
    equals the 2025 gold; RFL is a wrong 2025 answer that equals the 2033 gold. What is added:

    - `shifted`: the dated answers on which the event is possible at all (gold differs from the
      2025 gold, or from the 2033 gold for RFL). The `*_legacy` rates divide by every answer
      and are the registered `slp_rate` and `rfl_rate` of `decompose_temporal_errors`.
    - shifted answers split into answered, abstained, unparseable and missing.
      `decompose_temporal_errors` leaves abstentions in the SLP denominator and counts them in
      `sef_count`.
    - `slp_rate_low` and `slp_rate_high` over the shifted answers: every abstained, unparseable or
      missing answer counted as not stale and as stale.
    - `slp_minus_rfl` over answered shifted answers: positive when old law persists more than
      new law is anticipated, negative the other way.
    """
    keys = ("n", "shifted", "answered", "abstained", "unparseable", "missing")
    post = dict.fromkeys(keys, 0)
    pre = dict.fromkeys(keys, 0)
    slp = rfl = sef_answered = 0
    for traj in trajectories:
        if traj.is_null_flip_control or era_held_window(traj) is not None:
            continue
        by_year = {it.as_of.year: it for it in traj.items}
        gold_2025 = Decimal(str(by_year[2025].ground_truth["primary_tax_brl"]))
        gold_2033 = Decimal(str(by_year[2033].ground_truth["primary_tax_brl"]))
        for it in traj.items:
            truth = Decimal(str(it.ground_truth["primary_tax_brl"]))
            is_post = it.as_of.year >= 2026
            anchor = gold_2025 if is_post else gold_2033
            bucket = post if is_post else pre
            bucket["n"] += 1
            if abs(truth - anchor) <= tol_brl:
                continue
            bucket["shifted"] += 1
            pred = predictions_by_task_id.get(it.task_id)
            if pred is None:
                bucket["missing"] += 1
            elif pred.abstained:
                bucket["abstained"] += 1
            elif not pred.parsed_ok or pred.predicted_tax_brl is None:
                bucket["unparseable"] += 1
            else:
                bucket["answered"] += 1
                amount = pred.predicted_tax_brl
                if abs(amount - truth) <= tol_brl:
                    continue
                if abs(amount - anchor) <= tol_brl:
                    slp += int(is_post)
                    rfl += int(not is_post)
                elif is_post:
                    sef_answered += 1

    def rate(count: int, n: int) -> str | None:
        return fmt(Fraction(count, n)) if n else None

    unknown_post = post["abstained"] + post["unparseable"] + post["missing"]
    slp_answered = Fraction(slp, post["answered"]) if post["answered"] else None
    rfl_answered = Fraction(rfl, pre["answered"]) if pre["answered"] else None
    return {
        "post_2025": post,
        "at_2025": pre,
        "slp_count": slp,
        "rfl_count": rfl,
        "sef_count_answered_shifted": sef_answered,
        "slp_rate_legacy": rate(slp, post["n"]),
        "rfl_rate_legacy": rate(rfl, pre["n"]),
        "slp_rate_answered": fmt(slp_answered),
        "rfl_rate_answered": fmt(rfl_answered),
        "slp_rate_low": rate(slp, post["shifted"]),
        "slp_rate_high": rate(slp + unknown_post, post["shifted"]),
        "slp_minus_rfl": fmt(slp_answered - rfl_answered)
        if slp_answered is not None and rfl_answered is not None
        else None,
    }


# ---------------------------------------------------------------------------
# 7. One report over every profile and review fee
# ---------------------------------------------------------------------------

THRESHOLD_GRID: tuple[float, ...] = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95)


def selective_report(
    items: Sequence[TaskInstance],
    predictions: Sequence[ModelPrediction],
    profiles: Mapping[str, FiscalCostProfile],
    cpa_costs_brl: Sequence[Decimal],
    trajectories: Sequence[TemporalTrajectory] = (),
    extra_policies: Mapping[str, Policy] | None = None,
) -> dict[str, Any]:
    """Every reading of this module on one answer set, JSON-ready.

    Policies: `never_abstain`, `always_abstain`, one confidence threshold per `THRESHOLD_GRID`
    value, `hindsight` (uses gold; a bound, not an arm) and any `extra_policies`, such as a Chow
    policy fitted on `val_cal`. The thresholds are a grid, not a selection: a threshold picked
    for its NEV on the answers it is scored on is not a result.
    """
    rows = build_rows(items, predictions)
    raw = [pred.raw_text for pred in predictions if pred.raw_text]
    signs = sign_decomposition(rows)
    by_profile: dict[str, Any] = {}
    for name, profile in profiles.items():
        linear = profile.c_fixed == 0
        costs: dict[str, Any] = {}
        for cost in cpa_costs_brl:
            policies: dict[str, Policy] = {
                "never_abstain": never_escalate,
                "always_abstain": always_escalate,
                **{f"confidence_below_{t}": confidence_threshold(t) for t in THRESHOLD_GRID},
                "hindsight": hindsight_policy(profile, cost),
                **(extra_policies or {}),
            }
            from_signs = profile_loss_from_signs(signs, profile, cost) if linear else None
            costs[str(cost)] = {
                "as_answered_mean_brl": fmt(from_signs["mean_brl"]) if from_signs else None,
                "as_answered_efl_bps": fmt(from_signs["efl_bps"]) if from_signs else None,
                "policies": {
                    key: public(evaluate_policy(rows, policy, profile, cost))
                    for key, policy in policies.items()
                },
            }
        by_profile[name] = {
            "c_under": str(profile.c_under),
            "c_over": str(profile.c_over),
            "risk_coverage_bps": public(risk_coverage(rows, profile)),
            "by_cpa_cost_brl": costs,
        }
    return {
        "n_items": len(rows),
        "confidence_census": confidence_census(raw) if raw else None,
        "n_raw_texts": len(raw),
        "signs": public(signs),
        "calibration": calibration_of_reported(rows),
        "profiles": by_profile,
        "t7_slp": slp_under_abstention(trajectories, {p.task_id: p for p in predictions})
        if trajectories
        else None,
    }
