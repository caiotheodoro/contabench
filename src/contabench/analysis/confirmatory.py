"""Decision function for the temporal endpoint: cluster-t interval, exact permutation, verdicts.

This module turns scored T7 answers into one of a closed list of outcomes, each with a verdict and
a consequence written here before any frontier-model answer exists (`OUTCOME_WORDING`). It calls no
model and scores no answer: it reads rows that already say, per answer, whether an extinct tax was
charged (`stale`) or a tax not yet in force was charged (`anticipation`). Producing those flags from
component fields is the scorer's job (`contabench.eval.loss`), not this module's.

Quantities, per model and prompt condition, with the trajectory as the unit:

- stale rate: share of a trajectory's answers at 2027, 2030 and 2033 flagged `stale`. 2026 is not
  pooled (its gold equals the 2025 gold on treated trajectories).
- anticipation rate: share of its 2025 answers flagged `anticipation`.
- directional quantity: stale rate minus anticipation rate. A policy that adds every listed tax
  at every date scores 0 on it; a policy that applies 2025 law at every date scores 1.

Intervals are two-sided 95% Student-t intervals over per-trajectory values (n - 1 degrees of
freedom). The population is the benchmark's own fact patterns. The same interval over fact-pattern
cell means is reported beside it as the reading for new fact patterns and enters no verdict. The
exact sign-flip permutation p-value is reported beside every paired contrast and enters no verdict.

Rules (`DECISIONS.md` D030 records where each comes from and which choices were made here):

- Suppression, read first: if S0 answers exist and the upper bound of mean(A0 - S0) stale rate is
  below 0 on a frontier model, nothing else is read.
- K1: fired if the upper bound of the closed-book stale rate is below 0.05 on every frontier model;
  passed if the lower bound is at or above 0.05 on at least one; otherwise extend once, and a
  second indeterminate reading counts as fired.
- Direction: a model carries the claim only if its K1 reading passes and the lower bound of its
  directional quantity is above 0.
- K2, on models that carry the claim and whose closed-book lower bound is at or above 0.10: with x
  the closed-book and y the ablation directional value per trajectory, removal exceeds t exactly
  when mean(y - (1 - t) x) is below 0. Fired if for C1 or C2 the lower bound of removal is above
  1/2; passed if for both the upper bound of removal is below 2/3; otherwise open.
- K2-control, on models that passed K2: confirmed if the lower bound of C3's removal is above 1/2;
  rewritten if its upper bound is below 1/2; otherwise open.

Arithmetic: per-trajectory values, means, variances and permutation p-values are exact rationals.
Only the standard error (a square root) and the t quantile are floats. Verdicts compare unrounded
bounds; the JSON carries bounds rounded to six places and exact values as "numerator/denominator".
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 0. Fixed parameters of the procedure
# ---------------------------------------------------------------------------

ANTICIPATION_YEAR = 2025
WAIVER_YEAR = 2026
SCORED_YEARS = (2027, 2030, 2033)
ALLOWED_YEARS = (ANTICIPATION_YEAR, WAIVER_YEAR, *SCORED_YEARS)

CLOSED_BOOK = "A0"
STATUTE_TEXT = "A1b"
TOTAL_ONLY = "S0"
WORDING_ABLATIONS = ("C1", "C2")
DATE_CONTROL = "C3"
CONDITIONS = (CLOSED_BOOK, STATUTE_TEXT, TOTAL_ONLY, *WORDING_ABLATIONS, DATE_CONTROL)

CONFIDENCE = Fraction(95, 100)
K1_RATE = Fraction(1, 20)
K2_GATE_RATE = Fraction(1, 10)
K2_FIRE_REMOVAL = Fraction(1, 2)
K2_PASS_REMOVAL = Fraction(2, 3)
CONTROL_REMOVAL = Fraction(1, 2)

# Largest total of scaled absolute differences the exact permutation test will enumerate.
MAX_PERMUTATION_STATES = 5_000_000

PARAMETERS: dict[str, Any] = {
    "scored_years": list(SCORED_YEARS),
    "anticipation_year": ANTICIPATION_YEAR,
    "confidence": str(CONFIDENCE),
    "k1_rate": str(K1_RATE),
    "k2_gate_rate": str(K2_GATE_RATE),
    "k2_fire_removal": str(K2_FIRE_REMOVAL),
    "k2_pass_removal": str(K2_PASS_REMOVAL),
    "control_removal": str(CONTROL_REMOVAL),
    "second_indeterminate_k1_counts_as_fired": True,
}


class Outcome(StrEnum):
    """Every result the decision function can return. Each has wording in `OUTCOME_WORDING`."""

    INSTRUMENT_SUPPRESSING = "instrument_suppressing"
    K1_EXTEND = "k1_indeterminate_extend"
    K1_FIRED_STATUTE_AT_CEILING = "k1_fired_statute_at_ceiling"
    K1_FIRED_STATUTE_NOT_AT_CEILING = "k1_fired_statute_not_at_ceiling"
    K1_FIRED_BY_DEFAULT = "k1_fired_by_default"
    DIRECTION_FIRED = "direction_fired"
    K2_GATE_CLOSED_EXTEND = "k2_gate_closed_extend"
    K2_GATE_CLOSED_FINAL = "k2_gate_closed_final"
    ABLATIONS_PENDING = "ablations_pending"
    K2_FIRED = "k2_fired"
    K2_OPEN = "k2_open"
    CONTROL_REWRITTEN = "control_rewritten"
    CONTROL_OPEN = "control_open"
    TEMPORAL_KNOWLEDGE_GAP = "temporal_knowledge_gap"


# Fixed wording. `{models}` is the only slot; it is filled with model names, never with a number.
OUTCOME_WORDING: dict[Outcome, dict[str, str]] = {
    Outcome.INSTRUMENT_SUPPRESSING: {
        "verdict": (
            "Asking for components lowers the closed-book stale rate: on {models} the upper bound "
            "of the paired difference between the component prompt and the total-only prompt is "
            "below zero."
        ),
        "consequence": (
            "The component wording changes before anything else is read. K1, the direction rule "
            "and K2 are not read on these answers."
        ),
    },
    Outcome.K1_EXTEND: {
        "verdict": (
            "K1 is indeterminate: no frontier model has a closed-book stale rate whose lower "
            "bound is at or above 0.05, and not every frontier model has an upper bound below "
            "0.05."
        ),
        "consequence": (
            "Extend every frontier model once to the larger balanced sample and read K1 again on "
            "the pooled trajectories. No paper is chosen on this reading."
        ),
    },
    Outcome.K1_FIRED_STATUTE_AT_CEILING: {
        "verdict": (
            "K1 fired on evidence: on every frontier model the upper bound of the closed-book "
            "stale rate is below 0.05, and with the statute text in context the upper bound is "
            "below 0.05 as well."
        ),
        "consequence": (
            "The temporal-shift paper is abandoned. The choice is the engine-and-validation paper "
            "or stopping. No stale-law claim is made about any frontier model."
        ),
    },
    Outcome.K1_FIRED_STATUTE_NOT_AT_CEILING: {
        "verdict": (
            "K1 fired on evidence: on every frontier model the upper bound of the closed-book "
            "stale rate is below 0.05. The statute-text arm is not at ceiling on {models}."
        ),
        "consequence": (
            "No closed-book stale-law claim is made. The statute-text reading is recorded as an "
            "open observation for the operator; no temporal claim rests on it until it is "
            "registered and read on its own."
        ),
    },
    Outcome.K1_FIRED_BY_DEFAULT: {
        "verdict": (
            "K1 is indeterminate a second time, after the one permitted extension. By the rule "
            "fixed in advance this counts as fired. It is a default, not evidence that the rate "
            "is below 0.05."
        ),
        "consequence": (
            "For the choice of paper the outcome is the same as K1 fired: the "
            "engine-and-validation paper or stopping. The write-up says the rule decided, not the "
            "data."
        ),
    },
    Outcome.DIRECTION_FIRED: {
        "verdict": (
            "K1 passed, but on no frontier model that passed it is the lower bound of stale minus "
            "anticipation above zero. Extinct taxes are charged at later dates no more reliably "
            "than new taxes are charged at 2025."
        ),
        "consequence": (
            "No stale-law persistence claim is made. At most the finding is date-insensitive "
            "summation, which is a prompt finding."
        ),
    },
    Outcome.K2_GATE_CLOSED_EXTEND: {
        "verdict": (
            "K1 and the direction rule passed on {models}. On none of them is the lower bound of "
            "the closed-book stale rate at or above 0.10, so K2 cannot be read."
        ),
        "consequence": (
            "Extend these models once to the larger balanced sample on A0, C1, C2 and C3 and read "
            "again. No paper is chosen on this reading."
        ),
    },
    Outcome.K2_GATE_CLOSED_FINAL: {
        "verdict": (
            "K1 and the direction rule passed on {models}. After the one permitted extension the "
            "lower bound of the closed-book stale rate is still below 0.10 on each, so K2 was not "
            "read."
        ),
        "consequence": (
            "The wording question is recorded as open. The temporal claim is restricted to the "
            "statute-text arm, where the wording is the same in both conditions by construction."
        ),
    },
    Outcome.ABLATIONS_PENDING: {
        "verdict": (
            "K1 and the direction rule passed and the K2 gate is open on {models}, but C1, C2 and "
            "C3 answers with 2025 dates are not all present for them."
        ),
        "consequence": (
            "Collect C1, C2 and C3 for these models on the same trajectories and read again. No "
            "paper is chosen on this reading."
        ),
    },
    Outcome.K2_FIRED: {
        "verdict": (
            "K2 fired: on {models} a wording-only ablation removes more than half of the "
            "directional effect (lower bound of removal above 1/2), and no frontier model passed "
            "K2."
        ),
        "consequence": (
            "The effect is recorded as a prompt artefact. The temporal-shift paper is abandoned; "
            "the choice is the engine-and-validation paper or stopping."
        ),
    },
    Outcome.K2_OPEN: {
        "verdict": (
            "K2 is open on {models}: no wording-only ablation has a lower bound of removal above "
            "1/2, and the upper bound of removal is not below 2/3 for both ablations on any "
            "model."
        ),
        "consequence": (
            "The wording question is recorded as open. The temporal claim is restricted to the "
            "statute-text arm, where the wording is the same in both conditions by construction."
        ),
    },
    Outcome.CONTROL_REWRITTEN: {
        "verdict": (
            "K1, the direction rule and K2 passed on {models}. Giving the dates removes less than "
            "half of the directional effect on each (upper bound of C3's removal below 1/2)."
        ),
        "consequence": (
            "The effect is not a gap in knowledge of the dates. The claim is rewritten before any "
            "freeze, and the words knowledge gap are not used."
        ),
    },
    Outcome.CONTROL_OPEN: {
        "verdict": (
            "K1, the direction rule and K2 passed on {models}. The date control is not confirmed "
            "on any of them: the lower bound of C3's removal is not above 1/2."
        ),
        "consequence": (
            "A directional stale-law effect that survives the wording ablations is reported. Its "
            "mechanism is recorded as open and the words knowledge gap are not used."
        ),
    },
    Outcome.TEMPORAL_KNOWLEDGE_GAP: {
        "verdict": (
            "K1, the direction rule and K2 passed and the date control is confirmed on {models}: "
            "the closed-book stale rate has a lower bound at or above 0.05, stale minus "
            "anticipation has a lower bound above zero, no wording-only ablation removes it, and "
            "giving the dates removes more than half of it."
        ),
        "consequence": (
            "The temporal paper proceeds for these models only. The claim is a parametric "
            "knowledge gap about dates of enacted law, on the benchmark's own fact patterns. "
            "Models not named here are reported beside them with their own readings."
        ),
    },
}

STATUTE_NOTE = (
    "Statute-text arm: with every era's text in context, {models} still has a stale rate whose "
    "lower bound is at or above 0.05 and a directional quantity whose lower bound is above zero. "
    "That is a failure to select the version in force."
)
SUPPRESSION_NOT_READ = (
    "The suppression check was not read: no total-only (S0) answers were supplied for {models}."
)


def procedure_sha256() -> str:
    """Hash of the thresholds and the wording, so a decision entry can name what produced it."""
    payload = {
        "parameters": PARAMETERS,
        "wording": {o.value: OUTCOME_WORDING[o] for o in Outcome},
        "statute_note": STATUTE_NOTE,
        "suppression_not_read": SUPPRESSION_NOT_READ,
    }
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 1. Student-t quantile (standard library only)
# ---------------------------------------------------------------------------


def _beta_continued_fraction(a: float, b: float, x: float) -> float:
    """Continued fraction of the incomplete beta function (modified Lentz)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 10_000):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-16:
            return h
    raise ArithmeticError("incomplete beta continued fraction did not converge")


def _regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    )
    front = math.exp(log_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _beta_continued_fraction(a, b, x) / a
    return 1.0 - front * _beta_continued_fraction(b, a, 1.0 - x) / b


def t_cdf(t: float, df: int) -> float:
    """Cumulative distribution of Student's t with `df` degrees of freedom."""
    if df < 1:
        raise ValueError("df must be at least 1")
    tail = 0.5 * _regularized_incomplete_beta(df / 2.0, 0.5, df / (df + t * t))
    return 1.0 - tail if t > 0 else tail


@functools.lru_cache(maxsize=4096)
def t_quantile(p: float, df: int) -> float:
    """Quantile of Student's t by bisection on `t_cdf`; `p` strictly between 0 and 1."""
    if not 0.0 < p < 1.0:
        raise ValueError("p must be strictly between 0 and 1")
    if p == 0.5:
        return 0.0
    if p < 0.5:
        return -t_quantile(1.0 - p, df)
    low, high = 0.0, 1.0
    while t_cdf(high, df) < p:
        low, high = high, high * 2.0
        if high > 1e12:
            raise ArithmeticError("t quantile out of range")
    for _ in range(200):
        mid = (low + high) / 2.0
        if t_cdf(mid, df) < p:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


# ---------------------------------------------------------------------------
# 2. Cluster-t interval and exact sign-flip permutation
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ClusterT:
    """Two-sided Student-t interval over one value per cluster."""

    n_clusters: int
    mean: Fraction
    se: float
    low: float
    high: float
    degenerate: bool  # every cluster has the same value; the interval has zero width

    def to_json(self) -> dict[str, Any]:
        return {
            "n_clusters": self.n_clusters,
            "mean": str(self.mean),
            "mean_float": round(float(self.mean), 6),
            "se": round(self.se, 6),
            "low": round(self.low, 6),
            "high": round(self.high, 6),
            "degenerate": self.degenerate,
        }


def _common_scale(values: Sequence[Fraction]) -> tuple[int, list[int]]:
    scale = math.lcm(*(v.denominator for v in values)) if values else 1
    return scale, [v.numerator * (scale // v.denominator) for v in values]


def cluster_t_interval(values: Sequence[Fraction], confidence: Fraction = CONFIDENCE) -> ClusterT:
    """Mean of per-cluster values with a Student-t interval on n - 1 degrees of freedom.

    Each value is one cluster's own mean, so the interval treats clusters as the sampled unit and
    makes no assumption about dependence inside a cluster. Refuses fewer than two clusters.
    """
    n = len(values)
    if n < 2:
        raise ValueError("a cluster-t interval needs at least two clusters")
    if any(not isinstance(v, Fraction) for v in values):
        raise TypeError("cluster values must be Fractions")
    scale, ints = _common_scale(values)
    total = sum(ints)
    sum_sq = sum(x * x for x in ints)
    mean = Fraction(total, n * scale)
    variance = Fraction(n * sum_sq - total * total, n * (n - 1) * scale * scale)
    se = math.sqrt(variance / n)
    q = t_quantile(float((1 + confidence) / 2), n - 1)
    centre = float(mean)
    return ClusterT(
        n_clusters=n,
        mean=mean,
        se=se,
        low=centre - q * se,
        high=centre + q * se,
        degenerate=variance == 0,
    )


def exact_sign_flip_test(differences: Sequence[Fraction]) -> dict[str, Any]:
    """Exact sign-flip permutation test of mean zero on one paired difference per trajectory.

    Under the null each trajectory's difference is as likely to carry either sign. The statistic
    is the sum; all 2^n sign assignments are counted by a subset-sum recursion over integers, so
    the p-value is an exact rational and no assignment is sampled. Zero differences do not change
    the p-value and are reported. Raises instead of approximating when the recursion is too large.
    """
    if any(not isinstance(d, Fraction) for d in differences):
        raise TypeError("differences must be Fractions")
    n = len(differences)
    if n == 0:
        raise ValueError("the permutation test needs at least one trajectory")
    nonzero = [d for d in differences if d != 0]
    n_pos = sum(1 for d in nonzero if d > 0)
    base = {
        "n_trajectories": n,
        "n_positive": n_pos,
        "n_negative": len(nonzero) - n_pos,
        "n_zero": n - len(nonzero),
        "mean_difference": str(sum(differences, Fraction(0)) / n),
    }
    if not nonzero:
        return {**base, "p_two_sided": "1", "p_greater": "1", "p_two_sided_float": 1.0}
    _, ints = _common_scale(nonzero)
    weights = [abs(x) for x in ints]
    total = sum(weights)
    if total > MAX_PERMUTATION_STATES:
        raise ValueError(
            f"exact permutation needs {total} states (limit {MAX_PERMUTATION_STATES}); "
            "refusing to approximate"
        )
    # Generating polynomial prod(1 + x^w): the coefficient of x^t is the number of sign
    # assignments whose positively signed weights sum to t. It is held in one integer with a
    # fixed-width slot per coefficient; a slot cannot overflow because no count exceeds 2^n.
    slot_bytes = (len(nonzero) + 1 + 7) // 8
    slot_bits = 8 * slot_bytes
    poly = 1
    for w in weights:
        poly += poly << (w * slot_bits)
    raw = poly.to_bytes((total + 1) * slot_bytes, "little")
    counts = [
        int.from_bytes(raw[t * slot_bytes : (t + 1) * slot_bytes], "little")
        for t in range(total + 1)
    ]
    observed_plus = sum(w for w, x in zip(weights, ints, strict=True) if x > 0)
    observed = 2 * observed_plus - total
    n_assignments = 1 << len(nonzero)
    greater = sum(c for t, c in enumerate(counts) if 2 * t - total >= observed)
    two_sided = sum(c for t, c in enumerate(counts) if abs(2 * t - total) >= abs(observed))
    p_two = Fraction(two_sided, n_assignments)
    return {
        **base,
        "p_two_sided": str(p_two),
        "p_greater": str(Fraction(greater, n_assignments)),
        "p_two_sided_float": round(float(p_two), 6),
    }


def removal_bounds(
    baseline: Sequence[Fraction], ablated: Sequence[Fraction], threshold: Fraction
) -> dict[str, Any]:
    """Is removal 1 - mean(ablated)/mean(baseline) above or below `threshold`?

    Removal exceeds the threshold exactly when mean(z) < 0 for z = ablated - (1 - threshold) *
    baseline, so both readings come from one cluster-t interval on z and no ratio interval is
    needed. Values are paired by position (same trajectory).
    """
    if len(baseline) != len(ablated):
        raise ValueError("baseline and ablated values must be paired by trajectory")
    z = [y - (1 - threshold) * x for x, y in zip(baseline, ablated, strict=True)]
    interval = cluster_t_interval(z)
    return {
        "threshold": str(threshold),
        "lower_bound_of_removal_above_threshold": interval.high < 0,
        "upper_bound_of_removal_below_threshold": interval.low > 0,
        "z_interval": interval.to_json(),
    }


# ---------------------------------------------------------------------------
# 3. Rows: one scored answer each, parsed strictly
# ---------------------------------------------------------------------------

ROW_FIELDS: dict[str, type] = {
    "model": str,
    "condition": str,
    "trajectory_id": str,
    "cell_id": str,
    "as_of_year": int,
    "repeat": int,
    "treated": bool,
    "stale": bool,
    "anticipation": bool,
    "correct": bool,
}


@dataclass(frozen=True)
class AnswerRow:
    """One scored T7 answer. `cell_id` is the fact-pattern cell of the trajectory."""

    model: str
    condition: str
    trajectory_id: str
    cell_id: str
    as_of_year: int
    repeat: int
    treated: bool
    stale: bool
    anticipation: bool
    correct: bool


def parse_row(obj: Any) -> AnswerRow:
    """Build a row from a decoded JSON object. No coercion, no missing or extra key."""
    if not isinstance(obj, dict):
        raise ValueError(f"row is not an object: {obj!r}")
    if set(obj) != set(ROW_FIELDS):
        raise ValueError(f"row keys {sorted(obj)} differ from {sorted(ROW_FIELDS)}")
    for key, kind in ROW_FIELDS.items():
        value = obj[key]
        # bool is a subclass of int in Python; an integer field must not accept True/False.
        if type(value) is not kind:
            raise ValueError(f"row field {key!r} must be {kind.__name__}, got {value!r}")
    row = AnswerRow(**obj)
    if row.condition not in CONDITIONS:
        raise ValueError(f"unknown condition {row.condition!r}")
    if row.as_of_year not in ALLOWED_YEARS:
        raise ValueError(f"unexpected as_of_year {row.as_of_year}")
    if row.stale and row.as_of_year not in SCORED_YEARS:
        raise ValueError(f"stale flag at {row.as_of_year}: stale is defined at {SCORED_YEARS}")
    if row.anticipation and row.as_of_year != ANTICIPATION_YEAR:
        raise ValueError(f"anticipation flag at {row.as_of_year}: defined at {ANTICIPATION_YEAR}")
    if not row.model or not row.trajectory_id or not row.cell_id:
        raise ValueError("model, trajectory_id and cell_id must be non-empty")
    return row


def load_rows(path: Path) -> list[AnswerRow]:
    """Read a JSONL file of rows. Any malformed line stops the read."""
    rows: list[AnswerRow] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            raise ValueError(f"{path}:{number}: blank line")
        try:
            rows.append(parse_row(json.loads(line)))
        except ValueError as exc:
            raise ValueError(f"{path}:{number}: {exc}") from exc
    return rows


# ---------------------------------------------------------------------------
# 4. From rows to per-trajectory values
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TrajectoryValue:
    """One trajectory under one model and condition."""

    trajectory_id: str
    cell_id: str
    stale: Fraction
    anticipation: Fraction | None  # None when the condition has no 2025 answer

    @property
    def directional(self) -> Fraction | None:
        return None if self.anticipation is None else self.stale - self.anticipation


Table = dict[str, dict[str, list[TrajectoryValue]]]  # model -> condition -> trajectories


def summarise_rows(rows: Iterable[AnswerRow]) -> tuple[Table, dict[str, Any]]:
    """Per-trajectory stale and anticipation rates, plus counts for the 2025-correct strata."""
    seen: set[tuple[str, str, str, int, int]] = set()
    cells: dict[str, str] = {}
    stale: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0])
    antic: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0])
    correct_2025: dict[tuple[str, str, str, int], bool] = {}
    stale_by_repeat: dict[tuple[str, str, str, int], list[int]] = defaultdict(lambda: [0, 0])
    n_rows = n_untreated = n_waiver = 0
    for row in rows:
        n_rows += 1
        key = (row.model, row.condition, row.trajectory_id, row.as_of_year, row.repeat)
        if key in seen:
            raise ValueError(f"duplicate row {key}")
        seen.add(key)
        if cells.setdefault(row.trajectory_id, row.cell_id) != row.cell_id:
            raise ValueError(f"trajectory {row.trajectory_id} has two cell ids")
        if not row.treated:
            n_untreated += 1
            continue
        unit = (row.model, row.condition, row.trajectory_id)
        if row.as_of_year in SCORED_YEARS:
            stale[unit][0] += int(row.stale)
            stale[unit][1] += 1
            per_repeat = stale_by_repeat[(*unit, row.repeat)]
            per_repeat[0] += int(row.stale)
            per_repeat[1] += 1
        elif row.as_of_year == ANTICIPATION_YEAR:
            antic[unit][0] += int(row.anticipation)
            antic[unit][1] += 1
            correct_2025[(*unit, row.repeat)] = row.correct
        else:
            n_waiver += 1

    table: Table = defaultdict(lambda: defaultdict(list))
    for unit in sorted(set(stale) | set(antic)):
        model, condition, trajectory_id = unit
        if unit not in stale:
            raise ValueError(f"{unit} has 2025 answers and none at {SCORED_YEARS}")
        hits, total = stale[unit]
        anticipation = Fraction(*antic[unit]) if unit in antic else None
        table[model][condition].append(
            TrajectoryValue(
                trajectory_id, cells[trajectory_id], Fraction(hits, total), anticipation
            )
        )
    for model, by_condition in table.items():
        for condition, values in by_condition.items():
            with_2025 = sum(1 for v in values if v.anticipation is not None)
            if with_2025 not in (0, len(values)):
                raise ValueError(
                    f"{model}/{condition}: {with_2025} of {len(values)} trajectories have a 2025 "
                    "answer; the directional quantity needs all or none"
                )

    # Strata by whether the 2025 answer of the same repeat was correct (descriptive).
    strata: dict[str, dict[str, dict[str, dict[str, int]]]] = {}
    for (model, condition, _trajectory, _repeat), (hits, total) in sorted(stale_by_repeat.items()):
        flag = correct_2025.get((model, condition, _trajectory, _repeat))
        name = "no_2025_answer" if flag is None else ("correct_2025" if flag else "wrong_2025")
        cell = (
            strata.setdefault(model, {})
            .setdefault(condition, {})
            .setdefault(name, {"pairs": 0, "pairs_with_stale": 0, "answers": 0, "stale_answers": 0})
        )
        cell["pairs"] += 1
        cell["pairs_with_stale"] += int(hits > 0)
        cell["answers"] += total
        cell["stale_answers"] += hits
    counts = {
        "rows": n_rows,
        "rows_untreated_excluded": n_untreated,
        "rows_2026_not_pooled": n_waiver,
        "strata_by_2025_answer": strata,
    }
    return {m: dict(c) for m, c in table.items()}, counts


# ---------------------------------------------------------------------------
# 5. Readings and the decision
# ---------------------------------------------------------------------------


def _by_id(values: Sequence[TrajectoryValue]) -> dict[str, TrajectoryValue]:
    return {v.trajectory_id: v for v in values}


def _paired(
    left: Sequence[TrajectoryValue], right: Sequence[TrajectoryValue], what: str
) -> list[tuple[TrajectoryValue, TrajectoryValue]]:
    a, b = _by_id(left), _by_id(right)
    if set(a) != set(b):
        raise ValueError(f"{what}: the two conditions do not cover the same trajectories")
    return [(a[k], b[k]) for k in sorted(a)]


def _cell_interval(values: Sequence[TrajectoryValue], attr: str) -> dict[str, Any] | None:
    by_cell: dict[str, list[Fraction]] = defaultdict(list)
    for v in values:
        by_cell[v.cell_id].append(getattr(v, attr))
    if len(by_cell) < 2:
        return None
    means = [sum(vals, Fraction(0)) / len(vals) for _, vals in sorted(by_cell.items())]
    return cluster_t_interval(means).to_json()


def _condition_reading(values: Sequence[TrajectoryValue]) -> dict[str, Any]:
    ordered = sorted(values, key=lambda v: v.trajectory_id)
    stale = cluster_t_interval([v.stale for v in ordered])
    reading: dict[str, Any] = {
        "n_trajectories": len(ordered),
        "stale": stale.to_json(),
        "stale_by_cell": _cell_interval(ordered, "stale"),
        "anticipation": None,
        "directional": None,
        "directional_by_cell": None,
    }
    bounds: dict[str, ClusterT | None] = {"stale": stale, "directional": None}
    if ordered[0].anticipation is not None:
        directional = cluster_t_interval([v.directional for v in ordered])
        reading["anticipation"] = cluster_t_interval([v.anticipation for v in ordered]).to_json()
        reading["directional"] = directional.to_json()
        reading["directional_by_cell"] = _cell_interval(ordered, "directional")
        bounds["directional"] = directional
    reading["_bounds"] = bounds
    return reading


def _contrast(
    left: Sequence[TrajectoryValue], right: Sequence[TrajectoryValue], attr: str, what: str
) -> dict[str, Any]:
    diffs = [getattr(a, attr) - getattr(b, attr) for a, b in _paired(left, right, what)]
    interval = cluster_t_interval(diffs)
    return {
        "interval": interval.to_json(),
        "permutation": exact_sign_flip_test(diffs),
        "_interval": interval,
    }


def _three_way_rate(interval: ClusterT, rate: Fraction) -> str:
    if interval.high < float(rate):
        return "below"
    if interval.low >= float(rate):
        return "at_or_above"
    return "between"


def _removal_reading(
    baseline: Sequence[TrajectoryValue], ablated: Sequence[TrajectoryValue], what: str
) -> dict[str, Any]:
    pairs = _paired(baseline, ablated, what)
    x = [a.directional for a, _ in pairs]
    y = [b.directional for _, b in pairs]
    half = removal_bounds(x, y, K2_FIRE_REMOVAL)
    two_thirds = removal_bounds(x, y, K2_PASS_REMOVAL)
    mean_x = sum(x, Fraction(0)) / len(x)
    mean_y = sum(y, Fraction(0)) / len(y)
    return {
        "removal_point": str(1 - mean_y / mean_x) if mean_x != 0 else None,
        "at_one_half": half,
        "at_two_thirds": two_thirds,
    }


def _has_directional(conditions: Mapping[str, Sequence[TrajectoryValue]], name: str) -> bool:
    return name in conditions and conditions[name][0].anticipation is not None


def decide_from_trajectories(
    table: Mapping[str, Mapping[str, Sequence[TrajectoryValue]]],
    frontier_models: Sequence[str],
    extension_used: bool,
) -> dict[str, Any]:
    """Apply the rules to per-trajectory values and return readings, verdicts and wording.

    `frontier_models` are the models the kill rules are read on; other models in `table` are
    reported and enter no verdict. `extension_used` says whether the one permitted extension of
    the sample has already been spent.
    """
    frontier = sorted(set(frontier_models))
    if not frontier:
        raise ValueError("at least one frontier model must be named")
    if len(frontier) != len(frontier_models):
        raise ValueError("frontier model names must be distinct")
    for model in frontier:
        conditions = table.get(model, {})
        for needed in (CLOSED_BOOK, STATUTE_TEXT):
            if not _has_directional(conditions, needed):
                raise ValueError(f"{model}: {needed} answers at 2025 and at {SCORED_YEARS} needed")

    readings: dict[str, Any] = {}
    bounds: dict[str, dict[str, dict[str, ClusterT | None]]] = {}
    for model in sorted(table):
        readings[model] = {"frontier": model in frontier, "conditions": {}}
        bounds[model] = {}
        for condition in CONDITIONS:
            if condition not in table[model]:
                continue
            reading = _condition_reading(table[model][condition])
            bounds[model][condition] = reading.pop("_bounds")
            readings[model]["conditions"][condition] = reading
        if _has_directional(table[model], CLOSED_BOOK) and _has_directional(
            table[model], STATUTE_TEXT
        ):
            what = f"{model}: A0 against A1b"
            a0, a1b = table[model][CLOSED_BOOK], table[model][STATUTE_TEXT]
            contrasts = {
                "stale": _contrast(a0, a1b, "stale", what),
                "directional": _contrast(a0, a1b, "directional", what),
            }
            for value in contrasts.values():
                value.pop("_interval")
            readings[model]["closed_book_minus_statute_text"] = contrasts

    # --- per-model rule readings on frontier models
    rule: dict[str, dict[str, Any]] = {}
    for model in frontier:
        closed, statute = bounds[model][CLOSED_BOOK], bounds[model][STATUTE_TEXT]
        k1 = _three_way_rate(closed["stale"], K1_RATE)
        direction_positive = closed["directional"].low > 0
        statute_rate = _three_way_rate(statute["stale"], K1_RATE)
        info: dict[str, Any] = {
            "k1": k1,
            "direction_lower_bound_above_zero": direction_positive,
            "carries_claim": k1 == "at_or_above" and direction_positive,
            "k2_gate_open": closed["stale"].low >= float(K2_GATE_RATE),
            "statute_arm": {
                "stale_rate": statute_rate,
                "at_ceiling": statute_rate == "below",
                "version_selection_failure": (
                    statute_rate == "at_or_above" and statute["directional"].low > 0
                ),
            },
            "suppression": None,
            "k2": None,
            "k2_control": None,
        }
        if TOTAL_ONLY in table[model]:
            diff = _contrast(
                table[model][CLOSED_BOOK], table[model][TOTAL_ONLY], "stale", f"{model}: A0, S0"
            )
            interval = diff.pop("_interval")
            info["suppression"] = {**diff, "suppressing": interval.high < 0}
        rule[model] = info
        readings[model]["rules"] = info

    def finish(outcome: Outcome, models: Sequence[str]) -> dict[str, Any]:
        names = ", ".join(sorted(models)) if models else "no model"
        wording = OUTCOME_WORDING[outcome]
        notes = []
        failing = [m for m in frontier if rule[m]["statute_arm"]["version_selection_failure"]]
        if failing:
            notes.append(STATUTE_NOTE.format(models=", ".join(failing)))
        unread = [m for m in frontier if rule[m]["suppression"] is None]
        if unread:
            notes.append(SUPPRESSION_NOT_READ.format(models=", ".join(unread)))
        return {
            "procedure_sha256": procedure_sha256(),
            "parameters": PARAMETERS,
            "frontier_models": frontier,
            "extension_used": extension_used,
            "outcome": outcome.value,
            "outcome_models": sorted(models),
            "verdict": wording["verdict"].format(models=names),
            "consequence": wording["consequence"].format(models=names),
            "notes": notes,
            "models": readings,
        }

    # --- suppression is read first
    suppressing = [
        m for m in frontier if rule[m]["suppression"] and rule[m]["suppression"]["suppressing"]
    ]
    if suppressing:
        return finish(Outcome.INSTRUMENT_SUPPRESSING, suppressing)

    # --- K1
    k1_states = [rule[m]["k1"] for m in frontier]
    if all(state == "below" for state in k1_states):
        not_ceiling = [m for m in frontier if not rule[m]["statute_arm"]["at_ceiling"]]
        if not_ceiling:
            return finish(Outcome.K1_FIRED_STATUTE_NOT_AT_CEILING, not_ceiling)
        return finish(Outcome.K1_FIRED_STATUTE_AT_CEILING, frontier)
    if not any(state == "at_or_above" for state in k1_states):
        if extension_used:
            return finish(Outcome.K1_FIRED_BY_DEFAULT, frontier)
        return finish(Outcome.K1_EXTEND, frontier)

    # --- direction, on the same model that passed K1
    carriers = [m for m in frontier if rule[m]["carries_claim"]]
    if not carriers:
        return finish(
            Outcome.DIRECTION_FIRED, [m for m in frontier if rule[m]["k1"] == "at_or_above"]
        )

    # --- K2 gate
    gated = [m for m in carriers if rule[m]["k2_gate_open"]]
    if not gated:
        if extension_used:
            return finish(Outcome.K2_GATE_CLOSED_FINAL, carriers)
        return finish(Outcome.K2_GATE_CLOSED_EXTEND, carriers)
    needed = (*WORDING_ABLATIONS, DATE_CONTROL)
    if any(not _has_directional(table[m], c) for m in gated for c in needed):
        return finish(Outcome.ABLATIONS_PENDING, gated)

    # --- K2 and its control
    for model in gated:
        baseline = table[model][CLOSED_BOOK]
        ablations = {
            c: _removal_reading(baseline, table[model][c], f"{model}: A0 against {c}")
            for c in WORDING_ABLATIONS
        }
        if any(
            a["at_one_half"]["lower_bound_of_removal_above_threshold"] for a in ablations.values()
        ):
            state = "fired"
        elif all(
            a["at_two_thirds"]["upper_bound_of_removal_below_threshold"] for a in ablations.values()
        ):
            state = "passed"
        else:
            state = "open"
        rule[model]["k2"] = {"state": state, "ablations": ablations}
        control = _removal_reading(
            baseline, table[model][DATE_CONTROL], f"{model}: A0 against {DATE_CONTROL}"
        )
        if control["at_one_half"]["lower_bound_of_removal_above_threshold"]:
            control_state = "confirmed"
        elif control["at_one_half"]["upper_bound_of_removal_below_threshold"]:
            control_state = "rewritten"
        else:
            control_state = "open"
        rule[model]["k2_control"] = {"state": control_state, "removal": control}

    passed = [m for m in gated if rule[m]["k2"]["state"] == "passed"]
    if not passed:
        fired = [m for m in gated if rule[m]["k2"]["state"] == "fired"]
        if fired:
            return finish(Outcome.K2_FIRED, fired)
        return finish(Outcome.K2_OPEN, gated)
    confirmed = [m for m in passed if rule[m]["k2_control"]["state"] == "confirmed"]
    if confirmed:
        return finish(Outcome.TEMPORAL_KNOWLEDGE_GAP, confirmed)
    if all(rule[m]["k2_control"]["state"] == "rewritten" for m in passed):
        return finish(Outcome.CONTROL_REWRITTEN, passed)
    return finish(Outcome.CONTROL_OPEN, passed)


def decide(
    rows: Iterable[AnswerRow], frontier_models: Sequence[str], extension_used: bool
) -> dict[str, Any]:
    """The decision function: scored rows in, readings and one fixed-wording outcome out."""
    table, counts = summarise_rows(rows)
    result = decide_from_trajectories(table, frontier_models, extension_used)
    result["counts"] = counts
    return result


# ---------------------------------------------------------------------------
# 6. Decision entry in fixed wording
# ---------------------------------------------------------------------------


def _fmt_interval(reading: Mapping[str, Any] | None) -> str:
    if reading is None:
        return "not read"
    return f"{reading['mean_float']:.4f} [{reading['low']:.4f}, {reading['high']:.4f}]"


def render_decision_entry(result: Mapping[str, Any]) -> str:
    """Body of a `DECISIONS.md` entry. Every figure is formatted from `result`; none is typed."""
    lines = [
        f"- **Outcome:** `{result['outcome']}` (decision function `{result['procedure_sha256']}`, "
        f"extension {'used' if result['extension_used'] else 'not used'}).",
        f"- **Verdict:** {result['verdict']}",
        f"- **Consequence:** {result['consequence']}",
    ]
    for note in result["notes"]:
        lines.append(f"- **Note:** {note}")
    lines += [
        "- **Readings** (mean and 95% cluster-t interval over trajectories; p is the exact "
        "two-sided sign-flip permutation p-value of closed-book minus statute text):",
        "",
        "| Model | Frontier | Trajectories | Closed-book stale | Closed-book anticipation | "
        "Closed-book stale minus anticipation | Statute-text stale | "
        "Directional, closed-book minus statute text | p |",
        "|---|---|---:|---|---|---|---|---|---|",
    ]
    for model, reading in result["models"].items():
        conditions = reading["conditions"]
        closed = conditions.get(CLOSED_BOOK)
        statute = conditions.get(STATUTE_TEXT)
        contrast = reading.get("closed_book_minus_statute_text", {}).get("directional")
        lines.append(
            "| `{}` | {} | {} | {} | {} | {} | {} | {} | {} |".format(
                model,
                "yes" if reading["frontier"] else "no",
                closed["n_trajectories"] if closed else "not read",
                _fmt_interval(closed["stale"] if closed else None),
                _fmt_interval(closed["anticipation"] if closed else None),
                _fmt_interval(closed["directional"] if closed else None),
                _fmt_interval(statute["stale"] if statute else None),
                _fmt_interval(contrast["interval"] if contrast else None),
                contrast["permutation"]["p_two_sided"] if contrast else "not read",
            )
        )
    return "\n".join(lines) + "\n"


def dumps_result(result: Mapping[str, Any]) -> str:
    """Canonical JSON for a result: sorted keys, two-space indent, trailing newline."""
    return json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rows", type=Path, required=True, help="JSONL of scored answer rows")
    parser.add_argument("--frontier", action="append", required=True, help="frontier model name")
    parser.add_argument(
        "--extension-used", action="store_true", help="the one permitted extension is spent"
    )
    parser.add_argument("--out", type=Path, required=True, help="result JSON")
    parser.add_argument("--entry", type=Path, help="decision entry body (markdown)")
    args = parser.parse_args(argv)
    result = decide(load_rows(args.rows), args.frontier, args.extension_used)
    args.out.write_text(dumps_result(result), encoding="utf-8")
    if args.entry is not None:
        args.entry.write_text(render_decision_entry(result), encoding="utf-8")
    print(result["outcome"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
