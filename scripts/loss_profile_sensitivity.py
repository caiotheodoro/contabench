"""What each open loss-profile choice moves, on answers that need no model (DECISIONS.md D127).

`docs/LOSS_PROFILES.md` (D110) lists six choices the operator has not made (`ISSUES.md` issue
31). This script decides none of them. It reads every level of every choice from
`data/manifests/loss_profile_derivation.json`, prices the same answers under each, and says
which orders, tau values and selective-prediction figures move, with the exact coefficient at
which each order changes.

Offline: calls no model, builds no `test_frozen` item, reads no withdrawn row, changes no
profile. The answers are of three kinds, none of them a model's: the six floor arms
(`harness.floors`), the four number-only arms (`harness.number_only`), and the scripted
answerers of `scripts/h4_sensitivity.py`, which carry a planted confidence. Splits: `dev`
(seed 42) and `val_cal` (seed 137).

The arithmetic rests on one identity (`analysis.selective.sign_decomposition`): with no fixed
charge, an arm's EFL in basis points is `c_under * U + c_over * O + fee * A`, where U and O are
its under- and over-payment over transaction value and A its abstentions over value. U, O and A
do not depend on a profile, so every figure here is exact rational arithmetic on three numbers
per arm, and the coefficient at which two arms swap is a ratio of differences.

`build` writes `data/manifests/loss_profile_sensitivity.json` and
`docs/LOSS_PROFILE_DECISION_PACKET.md`; `check` compares both byte for byte
(`tests/test_loss_profile_sensitivity.py`).
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import importlib.util
import itertools
import json
import sys
from collections.abc import Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contabench.analysis import selective  # noqa: E402
from contabench.calibration.calibrator import fit_val_cal_policy  # noqa: E402
from contabench.eval.loss import FISCAL_PROFILES, cluster_bootstrap_mean  # noqa: E402
from contabench.generators.suite import generate_full_split  # noqa: E402
from contabench.harness.floors import run_floor_arm  # noqa: E402
from contabench.harness.number_only import NUMBER_ARMS, run_number_arm  # noqa: E402
from contabench.schema import FiscalCostProfile, ModelPrediction, TaskInstance  # noqa: E402

DERIVATION = ROOT / "data" / "manifests" / "loss_profile_derivation.json"
MANIFEST = ROOT / "data" / "manifests" / "loss_profile_sensitivity.json"
DOC = ROOT / "docs" / "LOSS_PROFILE_DECISION_PACKET.md"
DEV_BASELINES = ROOT / "results" / "dev_baselines.json"
NUMBER_FLOOR = ROOT / "results" / "number_only_floor.json"

SPLITS: tuple[tuple[str, int], ...] = (("dev", 42), ("val_cal", 137))
FLOOR_ARMS: tuple[str, ...] = (
    "oracle_engine",
    "stale_law",
    "schema_only",
    "flag_everything",
    "always_abstain",
    "zero_tax_floor",
)
ARMS: tuple[str, ...] = (*FLOOR_ARMS, *NUMBER_ARMS)
PRIMARY_FEE = Decimal("150.00")  # CONTRACTS.md section 4: the primary review fee
T7 = "T7_temporal_trajectories"
BOOTSTRAP_RESAMPLES = 1000  # the default of score_predictions
BOOTSTRAP_SEED = 11
PROFILE_ORDER = (
    "audit_strict",
    "audit_strict_selic",
    "self_correction",
    "risk_adjusted",
    "symmetric_l1",
)
ONE = Decimal("1")
BPS = selective.BPS


def render(obj: Any) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def q(value: Fraction | Decimal | int, places: int = 4) -> str:
    """Half-up decimal string of an exact value (`analysis.selective.fmt`)."""
    text = selective.fmt(Fraction(value), places)
    assert text is not None
    return text


def short(value: Decimal) -> str:
    text = f"{value:f}"
    if "." in text:
        text = text.rstrip("0")
        text = text + "00" if text.endswith(".") else text
        whole, _, frac = text.partition(".")
        text = f"{whole}.{frac.ljust(2, '0')}"
    return text


def frac(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def _h4_script():
    spec = importlib.util.spec_from_file_location(
        "_lps_h4_sensitivity", ROOT / "scripts" / "h4_sensitivity.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# --- the six choices and their levels, read from the derivation manifest -----------------------

CHOICES: tuple[str, ...] = (
    "risk_adjusted_c_under",
    "selic_interest",
    "self_correction_charge",
    "c_over_friction",
    "principal",
    "h5_lists_risk_adjusted",
)
REGISTERED: dict[str, str] = {
    "risk_adjusted_c_under": "registered",
    "selic_interest": "registered",
    "self_correction_charge": "late_fine_only",
    "c_over_friction": "registered",
    "principal": "counted",
    "h5_lists_risk_adjusted": "left_out",
}
QUESTIONS: dict[str, str] = {
    "risk_adjusted_c_under": "`risk_adjusted` `c_under`: the registered value or the product its citation names",
    "selic_interest": "The interest inside `audit_strict_selic`: the registered round figure or a window of the archived series",
    "self_correction_charge": "What `self_correction` charges on an underpayment: the late-payment fine, the interest, or both",
    "c_over_friction": "The `c_over` of `self_correction` and `risk_adjusted`: the unsourced friction or the case in which the refund is never used",
    "principal": "Whether the tax itself is counted inside `c_under`",
    "h5_lists_risk_adjusted": "Whether H5 lists the asymmetry of `risk_adjusted`",
}


def load_levels(derivation: Mapping[str, Any]) -> dict[str, Any]:
    """Every figure a level uses, with the place of the derivation manifest it is read from."""
    selic = derivation["selic_24_months"]
    years = selic["windows"]["by_year_of_payment_last_three"]
    risk = derivation["risk_adjusted"]
    facts = derivation["facts"]
    interest = {
        "registered": (selic["registered_interest"], "/selic_24_months/registered_interest"),
        "latest_window": (
            selic["latest_window"]["interest"],
            "/selic_24_months/latest_window/interest",
        ),
        "last_three_years_min": (
            min(years.values(), key=lambda row: Decimal(row["min"]))["min"],
            "/selic_24_months/windows/by_year_of_payment_last_three (lowest min)",
        ),
        "last_three_years_max": (
            max(years.values(), key=lambda row: Decimal(row["max"]))["max"],
            "/selic_24_months/windows/by_year_of_payment_last_three (highest max)",
        ),
        "series_min": (
            selic["windows"]["min"]["interest"],
            "/selic_24_months/windows/min/interest",
        ),
        "series_max": (
            selic["windows"]["max"]["interest"],
            "/selic_24_months/windows/max/interest",
        ),
    }
    horizons = {
        f"{months}m": (value, f"/selic_24_months/paid_in_last_complete_month_by_horizon/{months}")
        for months, value in selic["paid_in_last_complete_month_by_horizon"].items()
    }
    return {
        "fine": Decimal(facts["ex_officio_fine"]["value"]),
        "late_fine_ceiling": Decimal(facts["late_fine_ceiling"]["value"]),
        "audit_probability": Decimal(risk["audit_probability_in_citation"]),
        "interest": {k: (Decimal(v), where) for k, (v, where) in interest.items()},
        "horizon_interest": {k: (Decimal(v), where) for k, (v, where) in horizons.items()},
        "c_over_never_used": FISCAL_PROFILES["audit_strict"].c_over,
    }


def choice_levels(levels: Mapping[str, Any]) -> dict[str, list[str]]:
    horizons = list(levels["horizon_interest"])
    return {
        "risk_adjusted_c_under": ["registered", "product"],
        "selic_interest": list(levels["interest"]),
        "self_correction_charge": [
            "late_fine_only",
            *(f"interest_only_{h}" for h in horizons),
            *(f"fine_and_interest_{h}" for h in horizons),
        ],
        "c_over_friction": ["registered", "right_never_used"],
        "principal": ["counted", "not_counted"],
        "h5_lists_risk_adjusted": ["left_out", "listed"],
    }


def coefficients(
    scenario: Mapping[str, str], levels: Mapping[str, Any]
) -> dict[str, tuple[Decimal, Decimal]]:
    """`(c_under, c_over)` of each profile under one level of each choice.

    The registered scenario gives `FISCAL_PROFILES` exactly (a test holds it). `symmetric_l1`
    is a definition and no choice touches it. `risk_adjusted` at its registered value states
    no principal term, so `principal` leaves it as it is; as a product it loses the principal
    inside the product.
    """
    counted = scenario["principal"] == "counted"
    tax = ONE if counted else Decimal("0")
    fine, ceiling = levels["fine"], levels["late_fine_ceiling"]
    interest = levels["interest"][scenario["selic_interest"]][0]
    friction = (
        FISCAL_PROFILES["self_correction"].c_over
        if scenario["c_over_friction"] == "registered"
        else levels["c_over_never_used"]
    )
    charge = scenario["self_correction_charge"]
    if charge == "late_fine_only":
        self_under = tax + ceiling
    else:
        kind, _, horizon = charge.rpartition("_")
        late = levels["horizon_interest"][horizon][0]
        self_under = tax + late + (ceiling if kind == "fine_and_interest" else Decimal("0"))
    if scenario["risk_adjusted_c_under"] == "registered":
        risk_under = FISCAL_PROFILES["risk_adjusted"].c_under
    else:
        risk_under = levels["audit_probability"] * (tax + fine + interest)
    return {
        "audit_strict": (tax + fine, FISCAL_PROFILES["audit_strict"].c_over),
        "audit_strict_selic": (tax + fine + interest, FISCAL_PROFILES["audit_strict_selic"].c_over),
        "self_correction": (self_under, friction),
        "risk_adjusted": (risk_under, friction),
        "symmetric_l1": (
            FISCAL_PROFILES["symmetric_l1"].c_under,
            FISCAL_PROFILES["symmetric_l1"].c_over,
        ),
    }


def all_scenarios(levels: Mapping[str, Any]) -> list[dict[str, str]]:
    by_choice = choice_levels(levels)
    return [
        dict(zip(CHOICES, combo, strict=True))
        for combo in itertools.product(*(by_choice[c] for c in CHOICES))
    ]


def one_at_a_time(levels: Mapping[str, Any]) -> list[tuple[str, str, dict[str, str]]]:
    """(choice, level, scenario) with every other choice at its registered level."""
    out = []
    for choice, names in choice_levels(levels).items():
        for name in names:
            if name != REGISTERED[choice]:
                out.append((choice, name, {**REGISTERED, choice: name}))
    return out


def profile_of(name: str, coef: tuple[Decimal, Decimal]) -> FiscalCostProfile:
    return FiscalCostProfile(name=name, citation="sensitivity", c_under=coef[0], c_over=coef[1])


def coef_block(coef: tuple[Decimal, Decimal]) -> dict[str, Any]:
    c_under, c_over = Fraction(coef[0]), Fraction(coef[1])
    return {
        "c_under": short(coef[0]),
        "c_over": short(coef[1]),
        "gamma": q(c_under / c_over),
        "gamma_exact": frac(c_under / c_over),
        "newsvendor_quantile": q(c_under / (c_under + c_over)),
    }


# --- arms: three exact numbers each -------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class Arm:
    name: str
    n: int
    accuracy: Fraction
    under: Fraction  # sum over items of underpayment / value
    over: Fraction
    abstained: Fraction  # sum over abstained items of 1 / value
    n_under: int
    n_over: int
    n_abstained: int
    rows: tuple[selective.SelectiveRow, ...]

    def efl(self, coef: tuple[Decimal, Decimal], fee: Decimal = PRIMARY_FEE) -> Fraction:
        total = (
            Fraction(coef[0]) * self.under
            + Fraction(coef[1]) * self.over
            + Fraction(fee) * self.abstained
        )
        return total * BPS / self.n


def arm_of(name: str, rows: Sequence[selective.SelectiveRow]) -> Arm:
    signs = selective.sign_decomposition(rows)
    exact = signs["exact"]
    return Arm(
        name=name,
        n=len(rows),
        accuracy=Fraction(sum(row.correct for row in rows), len(rows)),
        under=exact["under_over_value"],
        over=exact["over_over_value"],
        abstained=exact["abstained_inverse_value"],
        n_under=signs["n_under"],
        n_over=signs["n_over"],
        n_abstained=signs["n_self_abstained"],
        rows=tuple(rows),
    )


def build_arms(items: Sequence[TaskInstance], reference: Sequence[TaskInstance]) -> dict[str, Arm]:
    preds: dict[str, list[ModelPrediction]] = {a: run_floor_arm(a, items) for a in FLOOR_ARMS}
    preds.update({a: run_number_arm(a, items, reference) for a in NUMBER_ARMS})
    return {a: arm_of(a, selective.build_rows(items, preds[a])) for a in ARMS}


def subset(arm: Arm, family: str) -> Arm:
    return arm_of(arm.name, [row for row in arm.rows if row.family == family])


def arm_block(arm: Arm) -> dict[str, Any]:
    return {
        "n_items": arm.n,
        "exact_accuracy": q(arm.accuracy),
        "n_under": arm.n_under,
        "n_over": arm.n_over,
        "n_self_abstained": arm.n_abstained,
        "under_bps_per_unit_c_under": q(arm.under * BPS / arm.n),
        "over_bps_per_unit_c_over": q(arm.over * BPS / arm.n),
        "abstained_bps_per_brl_of_fee": q(arm.abstained * BPS / arm.n, 6),
    }


def order(arms: Mapping[str, Arm], coef: tuple[Decimal, Decimal], fee: Decimal) -> list[str]:
    """Arms from the lowest EFL up; equal EFL keeps the order of `ARMS`."""
    return sorted(arms, key=lambda a: (arms[a].efl(coef, fee), ARMS.index(a)))


def sign(value: Fraction) -> int:
    return (value > 0) - (value < 0)


def reversed_pairs(
    arms: Mapping[str, Arm],
    coef_a: tuple[Decimal, Decimal],
    coef_b: tuple[Decimal, Decimal],
    fee: Decimal = PRIMARY_FEE,
) -> list[list[str]]:
    """Pairs strictly ordered one way under A and strictly the other way under B."""
    out = []
    for x, y in itertools.combinations(list(arms), 2):
        before = sign(arms[x].efl(coef_a, fee) - arms[y].efl(coef_a, fee))
        after = sign(arms[x].efl(coef_b, fee) - arms[y].efl(coef_b, fee))
        if before * after < 0:
            out.append([x, y])
    return out


def tau(arms: Mapping[str, Arm], coef: tuple[Decimal, Decimal], fee: Decimal) -> float | None:
    """Kendall's tau-b between exact accuracy and EFL, as H5 words it: minus one is agreement."""
    names = list(arms)
    return selective.kendall_tau_b(
        [arms[a].accuracy for a in names], [arms[a].efl(coef, fee) for a in names]
    )


# --- where an order changes ---------------------------------------------------------------------


def gamma_crossings(arms: Mapping[str, Arm]) -> list[dict[str, Any]]:
    """Asymmetries at which two answering arms swap, lowest first (`critical_gamma`)."""
    out = []
    answering = [a for a in arms if arms[a].n_abstained == 0]
    for x, y in itertools.combinations(answering, 2):
        du = arms[x].under - arms[y].under
        do = arms[y].over - arms[x].over
        if du == 0 or do / du <= 0:
            continue
        gamma = do / du
        out.append(
            {
                "gamma": q(gamma, 6),
                "gamma_exact": frac(gamma),
                "lower_efl_below": x if du > 0 else y,
                "lower_efl_above": y if du > 0 else x,
                "_exact": gamma,
            }
        )
    return sorted(out, key=lambda row: (row["_exact"], row["lower_efl_below"]))


def gamma_cells(arms: Mapping[str, Arm], crossings: Sequence[Mapping[str, Any]]) -> list[dict]:
    """Intervals of the asymmetry on which the order of the answering arms is one order."""
    answering = {a: arms[a] for a in arms if arms[a].n_abstained == 0}
    points = sorted({row["_exact"] for row in crossings})
    edges = [Fraction(0), *points]
    cells = []
    for idx, low in enumerate(edges):
        high = edges[idx + 1] if idx + 1 < len(edges) else None
        inside = (low + high) / 2 if high is not None else low + 1
        ranked = sorted(
            answering,
            key=lambda a: (
                inside * answering[a].under + answering[a].over,
                ARMS.index(a),
            ),
        )
        cells.append(
            {
                "gamma_above": q(low, 6),
                "gamma_below": None if high is None else q(high, 6),
                "order": ranked,
                "_low": low,
                "_high": high,
            }
        )
    return cells


def cell_index(cells: Sequence[Mapping[str, Any]], gamma: Fraction) -> int | None:
    """Index of the open cell holding `gamma`; None when it sits on a crossing."""
    for idx, cell in enumerate(cells):
        if gamma > cell["_low"] and (cell["_high"] is None or gamma < cell["_high"]):
            return idx
    return None


def axis_crossings(
    arms: Mapping[str, Arm], coef: tuple[Decimal, Decimal], axis: str, fee: Decimal = PRIMARY_FEE
) -> dict[str, Any]:
    """The nearest values of one coefficient, the other and the fee held, at which a pair swaps.

    EFL is linear in the coefficient, so each pair swaps at most once along the axis. Returned:
    the closest swap below the held value and the closest above, as exact fractions, with the
    pair. Between them the order of all the arms is the order at the held value.
    """
    held = Fraction(coef[0] if axis == "c_under" else coef[1])
    below: tuple[Fraction, list[str]] | None = None
    above: tuple[Fraction, list[str]] | None = None
    for x, y in itertools.combinations(list(arms), 2):
        a, b = arms[x], arms[y]
        d_under, d_over = a.under - b.under, a.over - b.over
        d_fee = Fraction(fee) * (a.abstained - b.abstained)
        if axis == "c_under":
            slope, rest = d_under, Fraction(coef[1]) * d_over + d_fee
        else:
            slope, rest = d_over, Fraction(coef[0]) * d_under + d_fee
        if slope == 0:
            continue
        at = -rest / slope
        if at <= 0 or at == held:
            continue
        if at < held and (below is None or at > below[0]):
            below = (at, [x, y])
        if at > held and (above is None or at < above[0]):
            above = (at, [x, y])

    def block(found: tuple[Fraction, list[str]] | None) -> dict[str, Any] | None:
        if found is None:
            return None
        return {"value": q(found[0], 6), "value_exact": frac(found[0]), "pair": found[1]}

    return {"held": q(held), "nearest_swap_below": block(below), "nearest_swap_above": block(above)}


# --- H5: tau along a ladder of asymmetries -------------------------------------------------------

H5_LISTED: tuple[str, ...] = (
    "symmetric_l1",
    "audit_strict",
    "audit_strict_selic",
    "self_correction",
)


def ladder(coefs: Mapping[str, tuple[Decimal, Decimal]], lists_risk_adjusted: bool) -> list[str]:
    """The profiles H5 reads, by asymmetry; equal asymmetries keep the order of the table."""
    names = [*H5_LISTED, *(["risk_adjusted"] if lists_risk_adjusted else [])]
    return sorted(
        names,
        key=lambda n: (Fraction(coefs[n][0]) / Fraction(coefs[n][1]), PROFILE_ORDER.index(n)),
    )


def monotone(values: Sequence[float | None]) -> dict[str, bool | None]:
    """Whether a tau sequence falls along the ladder, read both ways.

    H5 says tau between accuracy and EFL "decreases". Accuracy is better when high and EFL when
    low, so as written tau is minus one when the two orders agree, and a falling tau is growing
    agreement. `agreement_falls` reads the sentence the way its title does: the two orders
    drift apart, which is tau as written rising. Each is given weakly; `strictly` adds that no
    two neighbouring rungs are equal.
    """
    if any(v is None for v in values):
        return {"as_written_tau_falls": None, "agreement_falls": None, "strictly": None}
    steps = [b - a for a, b in itertools.pairwise(values)]  # type: ignore[operator]
    return {
        "as_written_tau_falls": all(s <= 0 for s in steps),
        "agreement_falls": all(s >= 0 for s in steps),
        "strictly": all(s != 0 for s in steps),
    }


def h5_taus(
    arms: Mapping[str, Arm],
    coefs: Mapping[str, tuple[Decimal, Decimal]],
    listed: bool,
    cache: dict[tuple[Decimal, Decimal], float | None],
) -> dict[str, bool | None]:
    """`monotone` of the ladder's tau values alone; `cache` holds tau by coefficient pair."""
    taus = []
    for name in ladder(coefs, listed):
        if coefs[name] not in cache:
            cache[coefs[name]] = tau(arms, coefs[name], PRIMARY_FEE)
        taus.append(cache[coefs[name]])
    return monotone(taus)


def h5_reading(
    arms: Mapping[str, Arm], coefs: Mapping[str, tuple[Decimal, Decimal]], listed: bool
) -> dict[str, Any]:
    rungs = ladder(coefs, listed)
    taus = [tau(arms, coefs[name], PRIMARY_FEE) for name in rungs]
    swaps = set()
    for a, b in itertools.combinations(rungs, 2):
        swaps.update(tuple(pair) for pair in reversed_pairs(arms, coefs[a], coefs[b]))
    return {
        "ladder": rungs,
        "gammas": [q(Fraction(coefs[n][0]) / Fraction(coefs[n][1])) for n in rungs],
        "tau_accuracy_efl": taus,
        **monotone(taus),
        "n_pairs_reversed_between_rungs": len(swaps),
        "pairs_reversed_between_rungs": sorted(list(pair) for pair in swaps),
    }


def paired_interval(
    arms: Mapping[str, Arm],
    x: str,
    y: str,
    coef: tuple[Decimal, Decimal],
    cache: dict[tuple[str, str, Decimal, Decimal], dict[str, Any]],
) -> dict[str, Any]:
    """EFL of x minus EFL of y per item in bps, with the scorer's cluster bootstrap (seed 11)."""
    key = (x, y, *coef)
    if key not in cache:
        cache[key] = _paired_interval(arms, x, y, coef)
    return cache[key]


def _paired_interval(
    arms: Mapping[str, Arm], x: str, y: str, coef: tuple[Decimal, Decimal]
) -> dict[str, Any]:
    profile = profile_of("paired", coef)
    values, clusters = [], []
    for rx, ry in zip(arms[x].rows, arms[y].rows, strict=True):
        assert rx.task_id == ry.task_id
        lx = selective.answered_loss_brl(rx, profile)
        ly = selective.answered_loss_brl(ry, profile)
        lx = PRIMARY_FEE if lx is None else lx
        ly = PRIMARY_FEE if ly is None else ly
        values.append(float((lx - ly) / rx.value_brl * BPS))
        clusters.append(rx.cluster_id)
    stats = cluster_bootstrap_mean(
        values, clusters, n_resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED
    )
    return {
        "mean_bps": stats["mean"],
        "ci_low": stats["ci_low"],
        "ci_high": stats["ci_high"],
        "interval_excludes_zero": bool(stats["ci_low"] > 0 or stats["ci_high"] < 0),
    }


def h5_intervals(
    arms: Mapping[str, Arm], coefs: Mapping[str, tuple[Decimal, Decimal]], listed: bool
) -> list[dict[str, Any]]:
    """Every pair that swaps between two rungs, with the paired interval at each of the two.

    `both_exclude_zero_with_opposite_signs` is one way to read H5's "statistically significant
    pairwise rank reversal (95% cluster-bootstrap CI excluding 0)"; the draft does not say which
    difference the interval is of.
    """
    rungs = ladder(coefs, listed)
    out = []
    cache: dict[tuple[str, str, Decimal, Decimal], dict[str, Any]] = {}
    for a, b in itertools.combinations(rungs, 2):
        for x, y in reversed_pairs(arms, coefs[a], coefs[b]):
            at_a = paired_interval(arms, x, y, coefs[a], cache)
            at_b = paired_interval(arms, x, y, coefs[b], cache)
            out.append(
                {
                    "pair": [x, y],
                    "rungs": [a, b],
                    "difference_at_first_rung": at_a,
                    "difference_at_second_rung": at_b,
                    "both_exclude_zero_with_opposite_signs": bool(
                        at_a["interval_excludes_zero"]
                        and at_b["interval_excludes_zero"]
                        and at_a["mean_bps"] * at_b["mean_bps"] < 0
                    ),
                }
            )
    return out


# --- selective prediction on scripted answers ---------------------------------------------------


def chow_for(
    val_items: Sequence[TaskInstance],
    val_preds: Sequence[ModelPrediction],
    profile: FiscalCostProfile,
    fee: Decimal = PRIMARY_FEE,
    fitted: Any = None,
    val_rows: Sequence[selective.SelectiveRow] | None = None,
):
    """The Chow policy of `calibration.calibrator` for a profile that is not in the table.

    The temperature does not depend on a profile, so it is the registered fit's. The severity
    is the fit's own expression (mean loss over value of the wrong answers that state a
    confidence) under the given coefficients. A test holds this equal to
    `fit_val_cal_policy` for every profile of the table.
    """
    fitted = fitted or fit_val_cal_policy(val_items, val_preds, "audit_strict", fee)
    ratios = []
    for row in val_rows or selective.build_rows(val_items, val_preds):
        if row.state != selective.ANSWERED or row.confidence is None or row.correct:
            continue
        loss = selective.answered_loss_brl(row, profile)
        assert loss is not None
        ratios.append(float(loss / row.value_brl))
    severity = round(sum(ratios) / len(ratios), 6) if ratios else 0.0
    return dataclasses.replace(fitted, error_loss_ratio=severity, profile_name=profile.name)


def selective_cell(
    rows: Sequence[selective.SelectiveRow],
    policy_fit: Any,
    profile: FiscalCostProfile,
) -> dict[str, Any]:
    curve = selective.risk_coverage(rows, profile)
    as_answered = selective.evaluate_policy(rows, selective.never_escalate, profile, PRIMARY_FEE)
    chow = selective.evaluate_policy(
        rows, selective.chow_policy(policy_fit.should_escalate), profile, PRIMARY_FEE
    )
    test = chow["nev_positive"]
    return {
        "aurc_bps": curve["aurc"],
        "oracle_aurc_bps": curve["oracle_aurc"],
        "random_aurc_bps": curve["random_aurc"],
        "e_aurc_bps": curve["e_aurc"],
        "as_answered_nev_low_brl": as_answered["nev_low_brl"],
        "as_answered_nev_high_brl": as_answered["nev_high_brl"],
        "chow_severity": policy_fit.error_loss_ratio,
        "chow_review_rate": chow["review_rate"],
        "chow_nev_low_brl": chow["nev_low_brl"],
        "chow_nev_above_zero_at_0.05": None if test is None else test["nev_above_zero"],
    }


def build_selective(
    dev: Sequence[TaskInstance],
    val: Sequence[TaskInstance],
    variants: Sequence[Mapping[str, Any]],
    levels: Mapping[str, Any],
) -> dict[str, Any]:
    h4 = _h4_script()
    registered = coefficients(REGISTERED, levels)
    without = coefficients({**REGISTERED, "principal": "not_counted"}, levels)
    cells: dict[str, Any] = {}
    h4_out: dict[str, Any] = {}
    for name, scenario in h4.SCENARIOS.items():
        per_answerer: dict[str, Any] = {}
        readings: dict[str, dict[str, Any]] = {"counted": {}, "not_counted": {}}
        for answerer in scenario.answerers:
            dev_preds = h4.scripted_predictions(answerer, dev, name, "dev")
            val_preds = h4.scripted_predictions(answerer, val, name, "val_cal")
            rows = selective.build_rows(dev, dev_preds)
            val_rows = selective.build_rows(val, val_preds)
            fitted = fit_val_cal_policy(val, val_preds, "audit_strict", PRIMARY_FEE)
            by_variant = {}
            for variant in variants:
                profile = profile_of(variant["profile"], variant["_coef"])
                fit = chow_for(val, val_preds, profile, fitted=fitted, val_rows=val_rows)
                by_variant[variant["id"]] = selective_cell(rows, fit, profile)
            per_answerer[answerer.name] = by_variant
            for label, coefs in (("counted", registered), ("not_counted", without)):
                profile = profile_of("audit_strict", coefs["audit_strict"])
                fit = chow_for(val, val_preds, profile, fitted=fitted, val_rows=val_rows)
                readings[label][answerer.name] = selective.h4_model_reading(
                    rows, fit.should_escalate, profile, PRIMARY_FEE
                )
        cells[name] = per_answerer
        h4_out[name] = {}
        for label, per_model in readings.items():
            reading = selective.h4_reading(per_model)
            h4_out[name][label] = {
                key: reading[key]
                for key in (
                    "n_models",
                    "n_zero_shot_not_above_zero",
                    "zero_shot_half_holds",
                    "recalibrated_half_holds",
                    "h4_supported",
                )
            }
        h4_out[name]["verdict_differs"] = (
            h4_out[name]["counted"]["h4_supported"] != h4_out[name]["not_counted"]["h4_supported"]
        )
    summary = []
    base = {v["profile"]: v["id"] for v in variants if v["is_registered"]}
    for variant in variants:
        if variant["is_registered"]:
            continue
        ref = base[variant["profile"]]
        flips = 0
        n = 0
        review_changes: list[Fraction] = []
        e_aurc_ratio: list[Fraction] = []
        for per_answerer in cells.values():
            for by_variant in per_answerer.values():
                new, old = by_variant[variant["id"]], by_variant[ref]
                n += 1
                flips += new["chow_nev_above_zero_at_0.05"] != old["chow_nev_above_zero_at_0.05"]
                review_changes.append(
                    Fraction(new["chow_review_rate"]) - Fraction(old["chow_review_rate"])
                )
                if Fraction(old["e_aurc_bps"]) > 0:
                    e_aurc_ratio.append(Fraction(new["e_aurc_bps"]) / Fraction(old["e_aurc_bps"]))
        summary.append(
            {
                "variant": variant["id"],
                "compared_with": ref,
                "n_answer_sets": n,
                "n_chow_nev_verdicts_changed": flips,
                "chow_review_rate_change_min": q(min(review_changes)),
                "chow_review_rate_change_max": q(max(review_changes)),
                "e_aurc_ratio_min": q(min(e_aurc_ratio)) if e_aurc_ratio else None,
                "e_aurc_ratio_max": q(max(e_aurc_ratio)) if e_aurc_ratio else None,
            }
        )
    return {
        "what": (
            "Scripted answers of scripts/h4_sensitivity.py to dev items (fit on val_cal), "
            "priced under the registered profiles and under each single-choice variant, at "
            "the primary fee. The error rate, direction and confidence of an answerer are "
            "planted. Nothing here is a result about a model."
        ),
        "fee_brl": str(PRIMARY_FEE),
        "scenarios": {name: s.planted for name, s in h4.SCENARIOS.items()},
        "summary_by_variant": summary,
        "h4_under_the_principal_choice": h4_out,
        "cells": cells,
    }


# --- committed results the arms are held to ----------------------------------------------------


def committed_ties(arms_by_split: Mapping[str, Mapping[str, Arm]]) -> dict[str, Any]:
    """The floor and number-only figures of `results/` recomputed from the three numbers.

    The committed mean is a float mean of per-item floats rounded to four places and this one
    is exact, so they may differ in the last place; more than that stops the build.
    """
    tolerance = Fraction(2, 10_000)
    checked = 0
    worst = Fraction(0)

    def hold(arm: Arm, block: Mapping[str, Any], where: str) -> None:
        nonlocal checked, worst
        profile = FISCAL_PROFILES[block["profile"]]
        gap = abs(
            arm.efl((profile.c_under, profile.c_over)) - Fraction(str(block["efl_bps"]["mean"]))
        )
        gap_acc = abs(arm.accuracy - Fraction(str(block["exact_accuracy"])))
        if gap > tolerance or gap_acc > Fraction(1, 10_000):
            raise SystemExit(f"{where}: the committed figure is not the one recomputed here")
        checked += 1
        worst = max(worst, gap)

    baselines = json.loads(DEV_BASELINES.read_text(encoding="utf-8"))
    for name, row in baselines["arms"].items():
        for block in row["profiles"].values():
            hold(arms_by_split[baselines["split"]][name], block, f"{DEV_BASELINES.name} {name}")
    number = json.loads(NUMBER_FLOOR.read_text(encoding="utf-8"))
    for direction in number["directions"]:
        for name, row in direction["arms"].items():
            for block in row["profiles"].values():
                hold(
                    arms_by_split[direction["target_split"]][name],
                    block,
                    f"{NUMBER_FLOOR.name} {direction['target_split']} {name}",
                )
    return {
        "files": [
            DEV_BASELINES.relative_to(ROOT).as_posix(),
            NUMBER_FLOOR.relative_to(ROOT).as_posix(),
        ],
        "n_figures_compared": checked,
        "largest_efl_gap_bps": q(worst, 6),
        "tolerance_bps": q(tolerance, 4),
    }


# --- build -------------------------------------------------------------------------------------


def variant_list(levels: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The registered profiles and every profile a single choice moves, one row per value."""
    registered = coefficients(REGISTERED, levels)
    out: list[dict[str, Any]] = [
        {
            "id": name,
            "profile": name,
            "choice": None,
            "level": None,
            "is_registered": True,
            **coef_block(registered[name]),
            "_coef": registered[name],
        }
        for name in PROFILE_ORDER
    ]
    for choice, level, scenario in one_at_a_time(levels):
        coefs = coefficients(scenario, levels)
        for name in PROFILE_ORDER:
            if coefs[name] != registered[name]:
                out.append(
                    {
                        "id": f"{name}@{choice}={level}",
                        "profile": name,
                        "choice": choice,
                        "level": level,
                        "is_registered": False,
                        **coef_block(coefs[name]),
                        "_coef": coefs[name],
                    }
                )
    return out


def strip(obj: Any) -> Any:
    """Drop the exact working values (keys that start with an underscore) before writing."""
    if isinstance(obj, dict):
        return {k: strip(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [strip(v) for v in obj]
    return obj


def variant_reading(
    arms: Mapping[str, Arm], variant: Mapping[str, Any], registered: tuple[Decimal, Decimal]
) -> dict[str, Any]:
    coef = variant["_coef"]
    ratios = [
        arms[a].efl(coef) / arms[a].efl(registered)
        for a in arms
        if arms[a].efl(registered) > 0 and arms[a].n_abstained == 0
    ]
    abstainer = next(a for a in arms if arms[a].n_abstained == arms[a].n)
    return {
        "efl_bps": {a: q(arms[a].efl(coef)) for a in arms},
        "order": order(arms, coef, PRIMARY_FEE),
        "tau_accuracy_efl": tau(arms, coef, PRIMARY_FEE),
        "pairs_reversed_against_registered": reversed_pairs(arms, registered, coef),
        "efl_ratio_to_registered_min": q(min(ratios)),
        "efl_ratio_to_registered_max": q(max(ratios)),
        "fee_brl_at_which_review_of_everything_ties": {
            a: q(arms[a].efl(coef, Decimal("0")) * arms[a].n / BPS / arms[abstainer].abstained, 2)
            for a in arms
            if a != abstainer and arms[a].efl(coef, Decimal("0")) > 0
        },
    }


def build() -> dict[str, Any]:
    derivation_bytes = DERIVATION.read_bytes()
    derivation = json.loads(derivation_bytes)
    levels = load_levels(derivation)
    registered = coefficients(REGISTERED, levels)
    for name, profile in FISCAL_PROFILES.items():
        if registered[name] != (profile.c_under, profile.c_over) or profile.c_fixed != 0:
            raise SystemExit(f"{name}: the registered levels do not give the profile of loss.py")
    items = {name: generate_full_split(name, seed=seed)[0] for name, seed in SPLITS}
    arms_by_split = {
        "dev": build_arms(items["dev"], items["val_cal"]),
        "val_cal": build_arms(items["val_cal"], items["dev"]),
    }
    ties = committed_ties(arms_by_split)
    variants = variant_list(levels)
    scenarios = all_scenarios(levels)

    splits_out: dict[str, Any] = {}
    for split, arms in arms_by_split.items():
        crossings = gamma_crossings(arms)
        cells = gamma_cells(arms, crossings)
        t7_arms = {a: subset(arms[a], T7) for a in arms}
        t7_crossings = gamma_crossings(t7_arms)
        by_variant = {}
        for variant in variants:
            reading = variant_reading(arms, variant, registered[variant["profile"]])
            gamma = Fraction(variant["_coef"][0]) / Fraction(variant["_coef"][1])
            reading["gamma_cell"] = cell_index(cells, gamma)
            by_variant[variant["id"]] = reading
        thresholds = {
            name: {
                axis: axis_crossings(arms, registered[name], axis) for axis in ("c_under", "c_over")
            }
            for name in PROFILE_ORDER
        }
        by_choice = []
        for choice, level, scenario in one_at_a_time(levels):
            coefs = coefficients(scenario, levels)
            listed = scenario["h5_lists_risk_adjusted"] == "listed"
            moved = [n for n in PROFILE_ORDER if coefs[n] != registered[n]]
            by_choice.append(
                {
                    "choice": choice,
                    "level": level,
                    "profiles_moved": moved,
                    "pairs_reversed": {
                        n: reversed_pairs(arms, registered[n], coefs[n]) for n in moved
                    },
                    "h5": h5_reading(arms, coefs, listed),
                }
            )
        joint = {"n_scenarios": len(scenarios), "as_written_tau_falls": 0, "agreement_falls": 0}
        marginal: dict[str, dict[str, dict[str, int]]] = {
            c: {
                lv: {"n": 0, "as_written_tau_falls": 0, "agreement_falls": 0}
                for lv in choice_levels(levels)[c]
            }
            for c in CHOICES
        }
        tau_cache: dict[tuple[Decimal, Decimal], float | None] = {}
        for scenario in scenarios:
            coefs = coefficients(scenario, levels)
            reading = h5_taus(
                arms, coefs, scenario["h5_lists_risk_adjusted"] == "listed", tau_cache
            )
            for key in ("as_written_tau_falls", "agreement_falls"):
                joint[key] += bool(reading[key])
                for c in CHOICES:
                    marginal[c][scenario[c]][key] += bool(reading[key])
            for c in CHOICES:
                marginal[c][scenario[c]]["n"] += 1
        joint["by_choice_level"] = marginal
        primary_without = coefficients({**REGISTERED, "principal": "not_counted"}, levels)[
            "audit_strict"
        ]
        splits_out[split] = {
            "arms": {a: arm_block(arms[a]) for a in arms},
            "gamma_crossings_of_answering_arms": crossings,
            "gamma_cells_of_answering_arms": cells,
            "nearest_swaps_along_one_coefficient": thresholds,
            "by_variant": by_variant,
            "by_choice_one_at_a_time": by_choice,
            "h5_registered": {
                "left_out": h5_reading(arms, registered, False),
                "listed": h5_reading(arms, registered, True),
                "reversed_pairs_with_intervals": h5_intervals(arms, registered, True),
            },
            "h5_over_all_scenarios": joint,
            "primary_endpoint_family": {
                "family": T7,
                "arms": {a: arm_block(t7_arms[a]) for a in arms},
                "gamma_crossings_of_answering_arms": t7_crossings,
                "counted": {
                    **coef_block(registered["audit_strict"]),
                    "efl_bps": {a: q(t7_arms[a].efl(registered["audit_strict"])) for a in arms},
                    "order": order(t7_arms, registered["audit_strict"], PRIMARY_FEE),
                },
                "not_counted": {
                    **coef_block(primary_without),
                    "efl_bps": {a: q(t7_arms[a].efl(primary_without)) for a in arms},
                    "order": order(t7_arms, primary_without, PRIMARY_FEE),
                },
                "pairs_reversed": reversed_pairs(
                    t7_arms, registered["audit_strict"], primary_without
                ),
            },
        }

    by_choice_levels = choice_levels(levels)
    choices_out = {}
    for choice in CHOICES:
        rows = []
        for level in by_choice_levels[choice]:
            coefs = coefficients({**REGISTERED, choice: level}, levels)
            source = None
            if choice == "selic_interest":
                source = levels["interest"][level][1]
            elif choice == "self_correction_charge" and level != "late_fine_only":
                source = levels["horizon_interest"][level.rpartition("_")[2]][1]
            elif choice == "risk_adjusted_c_under" and level == "product":
                source = (
                    "/risk_adjusted/audit_probability_in_citation, /facts/ex_officio_fine/value"
                )
            rows.append(
                {
                    "level": level,
                    "is_registered": level == REGISTERED[choice],
                    "read_from_derivation_manifest": source,
                    "profiles": {
                        n: coef_block(coefs[n]) for n in PROFILE_ORDER if coefs[n] != registered[n]
                    },
                }
            )
        choices_out[choice] = {"question": QUESTIONS[choice], "levels": rows}

    return strip(
        {
            "what": (
                "The six open loss-profile choices of docs/LOSS_PROFILES.md (ISSUES.md issue "
                "31) priced on answers that need no model: six floor arms, four number-only "
                "arms and the scripted answerers of scripts/h4_sensitivity.py, on dev and "
                "val_cal. Written by scripts/loss_profile_sensitivity.py build (DECISIONS.md "
                "D127). It decides no choice and changes no profile. No figure here is about "
                "a model, and none is on test_frozen."
            ),
            "calls_no_model": True,
            "builds_no_test_frozen_item": True,
            "changes_no_profile": True,
            "decides": [],
            "reads": {
                "derivation_manifest": DERIVATION.relative_to(ROOT).as_posix(),
                "derivation_manifest_sha256": hashlib.sha256(derivation_bytes).hexdigest(),
                "committed_results_held": ties,
            },
            "splits": {name: {"seed": seed, "n_items": len(items[name])} for name, seed in SPLITS},
            "fee_brl": str(PRIMARY_FEE),
            "linear_form": (
                "EFL_bps = c_under * under_bps_per_unit_c_under + c_over * "
                "over_bps_per_unit_c_over + fee * abstained_bps_per_brl_of_fee, exactly, for "
                "a profile with no fixed charge"
            ),
            "choices": choices_out,
            "registered_scenario": REGISTERED,
            "n_joint_scenarios": len(scenarios),
            "variants": variants,
            "by_split": splits_out,
            "selective_on_scripted_answers": build_selective(
                items["dev"], items["val_cal"], variants, levels
            ),
            "not_measured": [
                "any model: the pilot is withdrawn (D043) and no model was called",
                "test_frozen: not built",
                "a profile with a fixed charge: every registered c_fixed is zero",
                "which level of any choice is right: that needs a period, a probability or a "
                "reading of the statute that only the operator or a professional can supply",
            ],
        }
    )


# --- document ----------------------------------------------------------------------------------

MOVES: dict[str, str] = {
    "risk_adjusted_c_under": "`FISCAL_PROFILES['risk_adjusted']` and its citation string; the row of `CONTRACTS.md` §4; `tests/test_wave3_residual_audit.py`, which pins the asymmetry and the quantile.",
    "selic_interest": "`FISCAL_PROFILES['audit_strict_selic']`; the row of §4; the asymmetry H5 lists for it in `PRE-REGISTRATION.md`; `risk_adjusted` too if that becomes a product.",
    "self_correction_charge": "`FISCAL_PROFILES['self_correction']` and its citation string; the row of §4; the asymmetry H5 lists; the `self_correction` figures of `results/dev_baselines.json` and `results/number_only_floor.json`.",
    "c_over_friction": "`c_over` of `self_correction` and `risk_adjusted`; both rows of §4; the asymmetry H5 lists for `self_correction`; the `self_correction` figures of the two result files.",
    "principal": "Every profile but `symmetric_l1`; the primary endpoint's asymmetry in `PRE-REGISTRATION.md` (H4, H5 and the primary endpoint name it); every committed `audit_strict` figure, the README floor table and `MEASUREMENT_CARD.json` with them.",
    "h5_lists_risk_adjusted": "The set of asymmetries in H5 of `PRE-REGISTRATION.md`. No code and no committed figure.",
}
AFTER_A_CHANGE = (
    "`make manifests`, `scripts/recollection.py amend`, `make recollection-plan`, "
    "`make loss-profile-derivation`, `make loss-profile-sensitivity`, and `make baselines` with "
    "`make number-only-floor` when a profile the result files carry moved"
)


def _pairs(pairs: Sequence[Sequence[str]]) -> str:
    return "; ".join(f"`{a}` / `{b}`" for a, b in pairs) if pairs else "none"


def _swap(block: Mapping[str, Any] | None) -> str:
    if block is None:
        return "none"
    return f"`{block['value']}` (`{block['pair'][0]}` / `{block['pair'][1]}`)"


def _flag(value: bool | None) -> str:
    return "n/a" if value is None else ("yes" if value else "no")


def document(m: Mapping[str, Any]) -> str:
    splits = m["by_split"]
    names = list(splits)
    variants = {v["id"]: v for v in m["variants"]}
    sel = m["selective_on_scripted_answers"]
    sel_summary = {row["variant"]: row for row in sel["summary_by_variant"]}
    held = m["reads"]["committed_results_held"]
    out: list[str] = []
    w = out.append
    w("# Loss profiles: what each open choice moves\n")
    w(
        "Generated by `scripts/loss_profile_sensitivity.py build` from "
        "`data/manifests/loss_profile_sensitivity.json`; do not edit by hand. "
        "`tests/test_loss_profile_sensitivity.py` fails when it is stale. It is the packet for "
        "the six choices `docs/LOSS_PROFILES.md` leaves to the operator (`ISSUES.md` issue 31, "
        "`DECISIONS.md` D127).\n"
    )
    w(
        "**It decides nothing and changes no profile.** Every level of every choice is read from "
        "`data/manifests/loss_profile_derivation.json`; none is proposed here. The answers "
        "priced are six floor arms, four number-only arms and scripted answerers with a planted "
        "confidence, on `dev` and `val_cal`. No figure is about a model (the pilot is withdrawn, "
        "D043) and none is on `test_frozen`. An order of floor arms that a choice reverses shows "
        "that the choice can reverse an order, not that it will reverse one between models.\n"
    )
    w("## How every figure is computed\n")
    w(
        f"{m['linear_form']}. The three numbers of an arm do not depend on a profile, so a "
        "choice moves an EFL only through its two coefficients, and two arms swap at a "
        "coefficient that is a ratio of differences. The arithmetic is exact; figures are "
        f"rounded for print. Held to the committed results: {held['n_figures_compared']} figures "
        f"of {', '.join(f'`{f}`' for f in held['files'])} are recomputed from the three numbers, "
        f"the largest gap {held['largest_efl_gap_bps']} bps (the committed means are float "
        f"means). The fee is R$ {m['fee_brl']} unless a line says otherwise.\n"
    )
    for split in names:
        w(
            f"### Arms on `{split}` ({m['splits'][split]['n_items']} items, seed {m['splits'][split]['seed']})\n"
        )
        w(
            "| Arm | Exact accuracy | Under (bps per unit of `c_under`) | Over (bps per unit of `c_over`) | Abstained (bps per R$ of fee) | Registered order under `audit_strict` |"
        )
        w("|---|---:|---:|---:|---:|---:|")
        ranked = splits[split]["by_variant"]["audit_strict"]["order"]
        for arm, row in splits[split]["arms"].items():
            w(
                f"| `{arm}` | {row['exact_accuracy']} | {row['under_bps_per_unit_c_under']} | "
                f"{row['over_bps_per_unit_c_over']} | {row['abstained_bps_per_brl_of_fee']} | "
                f"{ranked.index(arm) + 1} |"
            )
        w("")
    w("## Where an order changes\n")
    w(
        "Between arms that answer every item the order depends on the asymmetry alone and "
        "changes only at the values below. `always_abstain` is different: its place depends on "
        "`c_under`, `c_over` and the fee separately, so two profiles with one asymmetry can "
        "place it differently.\n"
    )
    for split in names:
        w(f"### `{split}`\n")
        w("| Asymmetry | Lower EFL below it | Lower EFL above it |")
        w("|---:|---|---|")
        for row in splits[split]["gamma_crossings_of_answering_arms"]:
            w(f"| {row['gamma']} | `{row['lower_efl_below']}` | `{row['lower_efl_above']}` |")
        w("")
        w(
            "The order of all ten arms under a registered profile holds while one coefficient stays inside the interval and the other, and the fee, are held:\n"
        )
        w(
            "| Profile | `c_under` | nearest swap below | nearest swap above | `c_over` | nearest swap below | nearest swap above |"
        )
        w("|---|---:|---|---|---:|---|---|")
        for name, axes in splits[split]["nearest_swaps_along_one_coefficient"].items():
            cu, co = axes["c_under"], axes["c_over"]
            w(
                f"| `{name}` | {variants[name]['c_under']} | {_swap(cu['nearest_swap_below'])} | "
                f"{_swap(cu['nearest_swap_above'])} | {variants[name]['c_over']} | "
                f"{_swap(co['nearest_swap_below'])} | {_swap(co['nearest_swap_above'])} |"
            )
        w("")
    w("## The six choices, one at a time\n")
    w(
        "Each table holds every other choice at its registered level. `Pairs reversed` are "
        "pairs of the ten arms strictly ordered one way under the registered profile and the "
        "other way under the level. `EFL ratio` is the level's EFL over the registered one, "
        "lowest and highest over the answering arms with a loss. The last three columns are of "
        f"the scripted answers ({sel_summary[next(iter(sel_summary))]['n_answer_sets']} answer "
        'sets): how many verdicts of "the Chow policy\'s NEV is above zero" change, the change '
        "of its review rate, and the excess area under the risk-coverage curve over the "
        "registered one.\n"
    )
    by_choice = {s: {} for s in names}
    for split in names:
        for row in splits[split]["by_choice_one_at_a_time"]:
            by_choice[split][(row["choice"], row["level"])] = row
    for idx, (choice, block) in enumerate(m["choices"].items(), start=1):
        w(f"### {idx}. {block['question']}\n")
        if choice == "h5_lists_risk_adjusted":
            w("No coefficient moves. See H5 below.\n")
        else:
            w(
                "| Level | Profile | `c_under` | `c_over` | Asymmetry | Quantile | "
                + " | ".join(f"Pairs reversed, `{s}`" for s in names)
                + " | EFL ratio, `dev` | Chow verdicts changed | Review rate change | Excess-area ratio |"
            )
            w("|---|---|---:|---:|---:|---:|" + "---|" * len(names) + "---|---:|---|---|")
            for level in block["levels"]:
                if level["is_registered"]:
                    continue
                for profile, coef in level["profiles"].items():
                    vid = f"{profile}@{choice}={level['level']}"
                    reading = splits["dev"]["by_variant"][vid]
                    s = sel_summary[vid]
                    reversed_cells = " | ".join(
                        _pairs(by_choice[sp][(choice, level["level"])]["pairs_reversed"][profile])
                        for sp in names
                    )
                    w(
                        f"| `{level['level']}` | `{profile}` | {coef['c_under']} | {coef['c_over']} | "
                        f"{coef['gamma']} | {coef['newsvendor_quantile']} | {reversed_cells} | "
                        f"{reading['efl_ratio_to_registered_min']} to {reading['efl_ratio_to_registered_max']} | "
                        f"{s['n_chow_nev_verdicts_changed']} | {s['chow_review_rate_change_min']} to "
                        f"{s['chow_review_rate_change_max']} | {s['e_aurc_ratio_min']} to {s['e_aurc_ratio_max']} |"
                    )
            w("")
        w(f"- **A change moves:** {MOVES[choice]}")
        if choice == "selic_interest":
            w(
                "- **Not known from this:** which window an item's date calls for; the series ends before most item dates."
            )
        elif choice == "self_correction_charge":
            w(
                "- **Not known from this:** how late a self-correction is. The horizons are the ones the derivation manifest tabulates; nothing in the tree names one. Whether the archived wording of CTN art. 138 applies to an item's date is not established."
            )
        elif choice == "c_over_friction":
            w(
                "- **Not known from this:** any sourced figure between the two levels. The swap values in the table of the section above say which figures would keep the registered order."
            )
        elif choice == "principal":
            w(
                "- **Not known from this:** which reading a tax professional would call the cost of an error. `risk_adjusted` at its registered value states no principal term and `symmetric_l1` is a definition, so neither moves."
            )
        elif choice == "risk_adjusted_c_under":
            w("- **Not known from this:** the audit probability, which cites nothing.")
        w("")
    w("## H5 on these arms\n")
    w(
        "H5 reads Kendall's tau between exact accuracy and EFL along the listed asymmetries and "
        'says it "decreases monotonically". Three things in that sentence are not fixed by the '
        "draft, and this packet fixes none of them. (a) The sign: accuracy is better high and "
        "EFL better low, so tau as written is minus one when the two orders agree, and a tau "
        "that falls is agreement that grows; the title of H5 says the opposite. Both readings "
        "are given. (b) An arm that abstains: its EFL depends on the fee and on the size of "
        "`c_over`, not on the asymmetry alone, so a ladder ordered by asymmetry is not one "
        'ladder for it. (c) Which difference the interval of a "significant pairwise rank '
        'reversal" is of.\n'
    )
    w(
        "| Split | `risk_adjusted` | Ladder (asymmetry) | tau as written | tau falls as written | Agreement falls | Pairs reversed between rungs |"
    )
    w("|---|---|---|---|---|---|---:|")
    for split in names:
        for key in ("left_out", "listed"):
            h = splits[split]["h5_registered"][key]
            rungs = ", ".join(f"`{n}` ({g})" for n, g in zip(h["ladder"], h["gammas"], strict=True))
            taus = ", ".join("n/a" if t is None else f"{t:.4f}" for t in h["tau_accuracy_efl"])
            w(
                f"| `{split}` | {key.replace('_', ' ')} | {rungs} | {taus} | "
                f"{_flag(h['as_written_tau_falls'])} | {_flag(h['agreement_falls'])} | "
                f"{h['n_pairs_reversed_between_rungs']} |"
            )
    w("")
    for split in names:
        rows = splits[split]["h5_registered"]["reversed_pairs_with_intervals"]
        strong = [r for r in rows if r["both_exclude_zero_with_opposite_signs"]]
        with_abstainer = sum("always_abstain" in r["pair"] for r in strong)
        w(
            f"- `{split}`: {len(rows)} reversals of a pair between two of the five registered "
            f"profiles; in {len(strong)} the paired difference has a 95% cluster-bootstrap "
            f"interval (seed {BOOTSTRAP_SEED}, {BOOTSTRAP_RESAMPLES} resamples) that excludes "
            f"zero at both profiles with opposite signs, {with_abstainer} of them with "
            "`always_abstain` in the pair."
        )
    w("")
    w(f"Over all {m['n_joint_scenarios']} combinations of the levels above:\n")
    w(
        "| Split | Combinations in which tau falls as written | Combinations in which agreement falls |"
    )
    w("|---|---:|---:|")
    for split in names:
        j = splits[split]["h5_over_all_scenarios"]
        w(f"| `{split}` | {j['as_written_tau_falls']} | {j['agreement_falls']} |")
    w("")
    w("By level of each choice, combinations in which agreement falls, of those with the level:\n")
    w("| Choice | Level | " + " | ".join(f"`{s}`" for s in names) + " |")
    w("|---|---|" + "---:|" * len(names))
    first = splits[names[0]]["h5_over_all_scenarios"]["by_choice_level"]
    for choice, by_level in first.items():
        for level in by_level:
            cells = []
            for split in names:
                row = splits[split]["h5_over_all_scenarios"]["by_choice_level"][choice][level]
                cells.append(f"{row['agreement_falls']} of {row['n']}")
            w(f"| `{choice}` | `{level}` | " + " | ".join(cells) + " |")
    w("")
    w("## The primary endpoint's family and H4 under choice 5\n")
    w(
        "The primary endpoint is a paired difference of `audit_strict` EFL on T7 between two "
        "model arms. Neither arm exists here; the table gives the order of the ten arms on the "
        "T7 items of each split with the tax counted and not counted.\n"
    )
    w("| Split | Reading | `c_under` | Asymmetry | Order, lowest EFL first | Pairs reversed |")
    w("|---|---|---:|---:|---|---|")
    for split in names:
        p = splits[split]["primary_endpoint_family"]
        for key in ("counted", "not_counted"):
            ranked = ", ".join(f"`{a}`" for a in p[key]["order"])
            rev = _pairs(p["pairs_reversed"]) if key == "not_counted" else ""
            w(
                f"| `{split}` | {key.replace('_', ' ')} | {p[key]['c_under']} | {p[key]['gamma']} | {ranked} | {rev} |"
            )
    w("")
    w(
        "H4 as the draft words it, on the scripted scenarios, under the two readings (`h4_reading`; the levels of the four H4 choices of issue 18 are the draft's):\n"
    )
    w("| Scenario | H4 supported, tax counted | H4 supported, tax not counted | Verdict differs |")
    w("|---|---|---|---|")
    for name, row in sel["h4_under_the_principal_choice"].items():
        w(
            f"| `{name}` | {_flag(row['counted']['h4_supported'])} | "
            f"{_flag(row['not_counted']['h4_supported'])} | {_flag(row['verdict_differs'])} |"
        )
    w("")
    w("## What the operator writes\n")
    w(
        "Nothing here is a recommendation. For each choice the dated `DECISIONS.md` entry that "
        "closes issue 31 says the level kept or taken, its source (a statute excerpt, a dated "
        "window of the series, or the word convention), and what would reverse it. A choice "
        "that changes a value of `src/contabench/eval/loss.py` moves the engine fingerprint; "
        f"after it: {AFTER_A_CHANGE}. A choice that changes an asymmetry named in "
        "`PRE-REGISTRATION.md` is an edit of the draft and comes before the tag. No gold hash "
        "moves under any of them.\n"
    )
    w("| # | Choice | Registered level | Other levels priced here |")
    w("|---:|---|---|---|")
    for idx, (choice, block) in enumerate(m["choices"].items(), start=1):
        others = ", ".join(f"`{lv['level']}`" for lv in block["levels"] if not lv["is_registered"])
        w(f"| {idx} | `{choice}` | `{m['registered_scenario'][choice]}` | {others} |")
    w("")
    w(
        "Three further questions this packet met and does not settle: the sign H5 means, how H5 treats an arm that abstains, and which interval makes a reversal significant. They are wording of the draft, and an answer is an edit of it before the tag.\n"
    )
    w("## Not measured\n")
    for line in m["not_measured"]:
        w(f"- {line}.")
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("command", choices=("build", "check"))
    args = parser.parse_args()
    manifest = build()
    wanted = {MANIFEST: render(manifest), DOC: document(manifest)}
    if args.command == "build":
        for path, text in wanted.items():
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)}")
        return
    stale = [
        path.relative_to(ROOT).as_posix()
        for path, text in wanted.items()
        if not path.exists() or path.read_text(encoding="utf-8") != text
    ]
    if stale:
        raise SystemExit("stale: " + ", ".join(stale) + " (make loss-profile-sensitivity)")
    print("loss-profile-sensitivity: the manifest and the packet are what the tree gives")


if __name__ == "__main__":
    main()
