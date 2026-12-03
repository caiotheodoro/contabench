"""The loss-profile decision evidence of D127, read further (DECISIONS.md D139).

`scripts/loss_profile_sensitivity.py` (D127) prices the six open choices of `ISSUES.md` issue
31 one at a time. This script keeps its arms, its levels and its arithmetic and asks five
things that packet leaves out. It decides none of the choices, proposes no level, and changes
no profile.

1. Interactions. Whether the pairs a combination of levels reverses are the pairs its levels
   reverse one at a time, for every profile and every combination the levels allow.
2. The fee and the arm that abstains. Where `always_abstain` stands under each fee of the
   contract's grid, and what the scripted answerers' Chow verdicts and H4 do under every
   coefficient pair the levels can give together and under each fee.
3. H5 as a sentence. Every reading of the draft's wording this script could name (the sign of
   tau, weak or strict, which arms, which fee, which ladder, which interval), with what each
   reads on these arms.
4. The bootstrap. Whether the intervals D127 reports for the reversals between registered
   profiles keep their side of zero under other seeds, other numbers of resamples, and
   resampling items instead of clusters.
5. Adoption and rollback. For every level, the lines of `src/contabench/eval/loss.py`,
   `CONTRACTS.md` and `PRE-REGISTRATION.md` it would change, the committed figures it would
   move with their recomputed values, which fingerprints follow, and the commands after it.

Offline: calls no model, builds no `test_frozen` item, reads no withdrawn row. The answers are
the floor arms, the number-only arms and the scripted answerers of D127; nothing here is about
a model.

`build` writes `data/manifests/loss_profile_decision_deepening.json` and
`docs/LOSS_PROFILE_DECISION_DEEPENING.md`; `check` compares both byte for byte
(`tests/test_loss_profile_decision_deepening.py`).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import itertools
import json
import random
import re
import sys
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contabench.analysis import selective  # noqa: E402
from contabench.audit import provenance  # noqa: E402
from contabench.calibration.calibrator import fit_val_cal_policy  # noqa: E402
from contabench.eval.loss import CPA_COST_GRID, FISCAL_PROFILES  # noqa: E402
from contabench.generators.suite import generate_full_split  # noqa: E402
from contabench.validators.rfb_diff_fuzz import ENGINE_FILES  # noqa: E402


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


sens = _load("loss_profile_sensitivity")

MANIFEST = ROOT / "data" / "manifests" / "loss_profile_decision_deepening.json"
DOC = ROOT / "docs" / "LOSS_PROFILE_DECISION_DEEPENING.md"
LOSS_PY = ROOT / "src" / "contabench" / "eval" / "loss.py"
CONTRACTS = ROOT / "CONTRACTS.md"
PREREG = ROOT / "PRE-REGISTRATION.md"
CARD = ROOT / "MEASUREMENT_CARD.json"

PRIMARY_FEE = sens.PRIMARY_FEE
FEES: tuple[Decimal, ...] = CPA_COST_GRID
ABSTAINER = "always_abstain"
ARM_SETS: dict[str, tuple[str, ...]] = {
    "all_ten": sens.ARMS,
    "floor_six": sens.FLOOR_ARMS,
    "all_but_the_abstainer": tuple(a for a in sens.ARMS if a != ABSTAINER),
    "floor_but_the_abstainer": tuple(a for a in sens.FLOOR_ARMS if a != ABSTAINER),
}
# The scorer's seed first; the others are the next integers and nothing else chose them.
SEEDS: tuple[int, ...] = tuple(range(sens.BOOTSTRAP_SEED, sens.BOOTSTRAP_SEED + 8))
RESAMPLE_COUNTS: tuple[int, ...] = (sens.BOOTSTRAP_RESAMPLES, 2000, 5000)
JOINT_SHARE = Fraction(95, 100)
SIGNIFICANCE_READINGS: dict[str, str] = {
    "both_rungs_exclude_zero": (
        "the paired difference has an interval that excludes zero at each of two rungs, with "
        "opposite signs (the reading of D127)"
    ),
    "adjacent_rungs_exclude_zero": "the same, between neighbouring rungs of the ladder only",
    "change_excludes_zero": (
        "the change of the paired difference between two rungs has an interval that excludes "
        "zero, and the two point differences have opposite signs"
    ),
    "reversal_in_95_of_100_resamples": (
        "in at least 95 of 100 resamples the pair is ordered at each of the two rungs as it "
        "is in the sample"
    ),
}

q, frac, short = sens.q, sens.frac, sens.short


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def gamma_of(coef: tuple[Decimal, Decimal]) -> Fraction:
    return Fraction(coef[0]) / Fraction(coef[1])


def two_places(value: Fraction, places: str = "0.01") -> str:
    scaled = Decimal(value.numerator) / Decimal(value.denominator)
    return str(scaled.quantize(Decimal(places), rounding=ROUND_HALF_UP))


def pair_key(pair: Sequence[str]) -> str:
    return f"{pair[0]} / {pair[1]}"


# --- 1. interactions ----------------------------------------------------------------------------


def choices_moving(levels: Mapping[str, Any]) -> dict[str, list[str]]:
    """For each profile, the choices with a level that moves one of its two coefficients.

    Found by trying every level against every combination of the others, not listed by hand.
    """
    registered = sens.coefficients(sens.REGISTERED, levels)
    by_choice = sens.choice_levels(levels)
    out: dict[str, list[str]] = {name: [] for name in sens.PROFILE_ORDER}
    scenarios = sens.all_scenarios(levels)
    seen: dict[str, dict[tuple, set]] = {name: {} for name in sens.PROFILE_ORDER}
    for scenario in scenarios:
        coefs = sens.coefficients(scenario, levels)
        for name in sens.PROFILE_ORDER:
            for choice in sens.CHOICES:
                rest = tuple(scenario[c] for c in sens.CHOICES if c != choice)
                seen[name].setdefault((choice, rest), set()).add(coefs[name])
    for name in sens.PROFILE_ORDER:
        for choice in sens.CHOICES:
            if any(len(v) > 1 for (c, _), v in seen[name].items() if c == choice):
                out[name].append(choice)
    assert all(by_choice[c] for c in sens.CHOICES) and registered
    return out


def interactions(arms: Mapping[str, Any], levels: Mapping[str, Any]) -> dict[str, Any]:
    registered = sens.coefficients(sens.REGISTERED, levels)
    by_choice = sens.choice_levels(levels)
    moving = choices_moving(levels)
    out: dict[str, Any] = {}
    for name in sens.PROFILE_ORDER:
        base = registered[name]
        base_order = sens.order(arms, base, PRIMARY_FEE)
        active = moving[name]
        rows = []
        distinct: dict[tuple[Decimal, Decimal], list[list[str]]] = {}
        orders = set()
        pair_counts: dict[str, int] = {}
        for combo in itertools.product(*(by_choice[c] for c in active)):
            scenario = {**sens.REGISTERED, **dict(zip(active, combo, strict=True))}
            coef = sens.coefficients(scenario, levels)[name]
            changed = [c for c in active if scenario[c] != sens.REGISTERED[c]]
            joint = {tuple(p) for p in sens.reversed_pairs(arms, base, coef)}
            if coef not in distinct:
                distinct[coef] = sorted(list(p) for p in joint)
                orders.add(tuple(sens.order(arms, coef, PRIMARY_FEE)))
                for p in joint:
                    pair_counts[pair_key(p)] = pair_counts.get(pair_key(p), 0) + 1
            if len(changed) < 2:
                continue
            singles: set[tuple[str, ...]] = set()
            for c in changed:
                one = sens.coefficients({**sens.REGISTERED, c: scenario[c]}, levels)[name]
                singles |= {tuple(p) for p in sens.reversed_pairs(arms, base, one)}
            rows.append(
                {
                    "levels": {c: scenario[c] for c in changed},
                    **sens.coef_block(coef),
                    "n_pairs_reversed": len(joint),
                    "reversed_only_together": sorted(list(p) for p in joint - singles),
                    "reversed_alone_and_not_together": sorted(list(p) for p in singles - joint),
                }
            )
        additive = [
            r
            for r in rows
            if not r["reversed_only_together"] and not r["reversed_alone_and_not_together"]
        ]
        out[name] = {
            "choices_that_move_it": active,
            "n_coefficient_pairs": len(distinct),
            "n_coefficient_pairs_with_the_registered_order": sum(
                1 for coef in distinct if sens.order(arms, coef, PRIMARY_FEE) == base_order
            ),
            "n_orders_of_the_ten_arms": len(orders),
            "gamma_min": q(min(gamma_of(c) for c in distinct)),
            "gamma_max": q(max(gamma_of(c) for c in distinct)),
            "pairs_reversed_in_some_combination": dict(sorted(pair_counts.items())),
            "n_combinations_of_two_or_more_choices": len(rows),
            "n_in_which_the_reversals_are_the_union_of_the_single_ones": len(additive),
            "n_with_a_pair_reversed_only_together": sum(
                1 for r in rows if r["reversed_only_together"]
            ),
            "n_with_a_pair_reversed_alone_and_not_together": sum(
                1 for r in rows if r["reversed_alone_and_not_together"]
            ),
            "combinations_that_are_not_the_union": [r for r in rows if r not in additive],
            "_distinct": list(distinct),
        }
    return out


# --- 2. the fee, the arm that abstains, and the scripted answerers -------------------------------


def fee_block(arms: Mapping[str, Any], levels: Mapping[str, Any], inter: Mapping[str, Any]) -> dict:
    registered = sens.coefficients(sens.REGISTERED, levels)
    others = [a for a in arms if a != ABSTAINER]
    out: dict[str, Any] = {}
    for name in sens.PROFILE_ORDER:
        coef = registered[name]
        ties = {
            a: arms[a].efl(coef, Decimal("0")) * arms[a].n / sens.BPS / arms[ABSTAINER].abstained
            for a in others
        }
        ranks = {str(fee): sens.order(arms, coef, fee).index(ABSTAINER) + 1 for fee in FEES}
        swaps = {}
        for low, high in itertools.pairwise(FEES):
            swaps[f"{low} to {high}"] = sens_reversed_by_fee(arms, coef, low, high)
        all_ranks = [
            sens.order(arms, c, fee).index(ABSTAINER) + 1
            for c in inter[name]["_distinct"]
            for fee in FEES
        ]
        out[name] = {
            "rank_of_the_abstainer_by_fee": ranks,
            "pairs_reversed_between_fees": swaps,
            "fee_brl_at_which_it_ties_each_arm": {a: q(v, 2) for a, v in ties.items() if v > 0},
            "arms_it_ties_inside_the_grid": sorted(
                a for a, v in ties.items() if Fraction(FEES[0]) < v < Fraction(FEES[-1])
            ),
            "rank_over_every_coefficient_pair_and_fee": {
                "lowest": min(all_ranks),
                "highest": max(all_ranks),
            },
        }
    return out


def sens_reversed_by_fee(
    arms: Mapping[str, Any], coef: tuple[Decimal, Decimal], fee_a: Decimal, fee_b: Decimal
) -> list[list[str]]:
    out = []
    for x, y in itertools.combinations(list(arms), 2):
        before = sens.sign(arms[x].efl(coef, fee_a) - arms[y].efl(coef, fee_a))
        after = sens.sign(arms[x].efl(coef, fee_b) - arms[y].efl(coef, fee_b))
        if before * after < 0:
            out.append([x, y])
    return out


def _cell(rows: Sequence[Any], fit: Any, profile: Any, fee: Decimal) -> dict[str, Any]:
    plain = selective.evaluate_policy(rows, selective.never_escalate, profile, fee)
    chow = selective.evaluate_policy(rows, selective.chow_policy(fit.should_escalate), profile, fee)
    test = chow["nev_positive"]
    return {
        "el_as_answered": plain["exact"]["el_policy"],
        "el_chow": chow["exact"]["el_policy"],
        "verdict": None if test is None else test["nev_above_zero"],
        "review_rate": Fraction(chow["review_rate"]),
    }


def _order_flips(cells_a: Mapping[str, Mapping], cells_b: Mapping[str, Mapping], key: str) -> int:
    n = 0
    for x, y in itertools.combinations(list(cells_a), 2):
        before = sens.sign(cells_a[x][key] - cells_a[y][key])
        after = sens.sign(cells_b[x][key] - cells_b[y][key])
        n += before * after < 0
    return n


def scripted(
    dev: Sequence[Any], val: Sequence[Any], levels: Mapping[str, Any], distinct: Mapping[str, list]
) -> dict[str, Any]:
    """Chow verdicts and the order of the scripted answerers under every reachable pair."""
    h4 = sens._h4_script()
    registered = sens.coefficients(sens.REGISTERED, levels)
    without = sens.coefficients({**sens.REGISTERED, "principal": "not_counted"}, levels)
    per_profile: dict[str, dict[tuple, dict[str, int]]] = {
        name: {
            coef: {"verdicts": 0, "chow_order": 0, "as_answered_order": 0, "policy_order": 0}
            for coef in distinct[name]
        }
        for name in sens.PROFILE_ORDER
    }
    by_fee: dict[str, dict[str, int]] = {
        name: {str(fee): 0 for fee in FEES if fee != PRIMARY_FEE} for name in sens.PROFILE_ORDER
    }
    h4_out: dict[str, Any] = {}
    n_sets = n_pairs = 0
    for sname, scenario in h4.SCENARIOS.items():
        prepared = {}
        for answerer in scenario.answerers:
            dev_preds = h4.scripted_predictions(answerer, dev, sname, "dev")
            val_preds = h4.scripted_predictions(answerer, val, sname, "val_cal")
            prepared[answerer.name] = {
                "rows": selective.build_rows(dev, dev_preds),
                "val_rows": selective.build_rows(val, val_preds),
                "val_preds": val_preds,
                "fits": {
                    fee: fit_val_cal_policy(val, val_preds, "audit_strict", fee) for fee in FEES
                },
            }
        n_sets += len(prepared)
        n_pairs += len(prepared) * (len(prepared) - 1) // 2

        def cells(profile: Any, fee: Decimal, prepared=prepared) -> dict[str, dict[str, Any]]:
            out = {}
            for aname, p in prepared.items():
                fit = sens.chow_for(
                    val, p["val_preds"], profile, fee, fitted=p["fits"][fee], val_rows=p["val_rows"]
                )
                out[aname] = _cell(p["rows"], fit, profile, fee)
            return out

        for name in sens.PROFILE_ORDER:
            base = cells(sens.profile_of(name, registered[name]), PRIMARY_FEE)
            for coef in distinct[name]:
                here = (
                    base
                    if coef == registered[name]
                    else cells(sens.profile_of(name, coef), PRIMARY_FEE)
                )
                row = per_profile[name][coef]
                row["verdicts"] += sum(here[a]["verdict"] != base[a]["verdict"] for a in base)
                row["chow_order"] += _order_flips(base, here, "el_chow")
                row["as_answered_order"] += _order_flips(base, here, "el_as_answered")
                for x, y in itertools.combinations(list(here), 2):
                    plain = sens.sign(here[x]["el_as_answered"] - here[y]["el_as_answered"])
                    chow = sens.sign(here[x]["el_chow"] - here[y]["el_chow"])
                    row["policy_order"] += plain * chow < 0
            for fee in FEES:
                if fee == PRIMARY_FEE:
                    continue
                other = cells(sens.profile_of(name, registered[name]), fee)
                by_fee[name][str(fee)] += sum(
                    other[a]["verdict"] != base[a]["verdict"] for a in base
                )
        h4_out[sname] = {}
        for label, coefs in (("counted", registered), ("not_counted", without)):
            profile = sens.profile_of("audit_strict", coefs["audit_strict"])
            for fee in FEES:
                per_model = {}
                for aname, p in prepared.items():
                    fit = sens.chow_for(
                        val,
                        p["val_preds"],
                        profile,
                        fee,
                        fitted=p["fits"][fee],
                        val_rows=p["val_rows"],
                    )
                    per_model[aname] = selective.h4_model_reading(
                        p["rows"], fit.should_escalate, profile, fee
                    )
                h4_out[sname][f"{label}@{fee}"] = selective.h4_reading(per_model)["h4_supported"]
    profiles_out = {}
    for name in sens.PROFILE_ORDER:
        rows = per_profile[name]
        others = {c: r for c, r in rows.items() if c != registered[name]}
        at_registered = rows[registered[name]]
        profiles_out[name] = {
            "n_coefficient_pairs_besides_the_registered": len(others),
            "n_with_a_chow_verdict_changed": sum(1 for r in others.values() if r["verdicts"]),
            "most_chow_verdicts_changed_by_one_pair": max(
                (r["verdicts"] for r in others.values()), default=0
            ),
            "n_with_two_answerers_swapped_under_chow": sum(
                1 for r in others.values() if r["chow_order"]
            ),
            "n_with_two_answerers_swapped_as_answered": sum(
                1 for r in others.values() if r["as_answered_order"]
            ),
            "answerer_pairs_the_chow_policy_reorders_at_the_registered_pair": at_registered[
                "policy_order"
            ],
            "answerer_pairs_the_chow_policy_reorders_lowest": min(
                r["policy_order"] for r in rows.values()
            ),
            "answerer_pairs_the_chow_policy_reorders_highest": max(
                r["policy_order"] for r in rows.values()
            ),
            "chow_verdicts_changed_by_the_fee_alone": by_fee[name],
            "pairs_that_change_a_verdict": [
                {**sens.coef_block(c), "n_verdicts_changed": r["verdicts"]}
                for c, r in others.items()
                if r["verdicts"]
            ],
        }
    readings = [f"{label}@{fee}" for label in ("counted", "not_counted") for fee in FEES]
    return {
        "what": (
            "The scripted answerers of scripts/h4_sensitivity.py, answering dev and fitted on "
            "val_cal, under every coefficient pair the levels can give a profile together "
            "(primary fee) and under the registered pair at each fee of the grid. Their error "
            "rate, direction and confidence are planted. Nothing here is a result about a model."
        ),
        "n_scenarios": len(h4.SCENARIOS),
        "n_answer_sets": n_sets,
        "n_answerer_pairs_within_a_scenario": n_pairs,
        "by_profile": profiles_out,
        "h4_supported_by_reading_and_fee": h4_out,
        "h4_readings": readings,
        "h4_scenarios_whose_verdict_depends_on_the_fee": sorted(
            s
            for s, row in h4_out.items()
            if any(
                len({row[f"{label}@{fee}"] for fee in FEES}) > 1
                for label in ("counted", "not_counted")
            )
        ),
        "h4_scenarios_whose_verdict_depends_on_the_principal": sorted(
            s
            for s, row in h4_out.items()
            if any(row[f"counted@{fee}"] != row[f"not_counted@{fee}"] for fee in FEES)
        ),
    }


# --- the bootstrap, as the scorer draws it -------------------------------------------------------


class Boot:
    """`eval.loss.cluster_bootstrap_mean` with the draws kept, so two series share them.

    The clusters are taken in the order the items first name them and each resample draws as
    many clusters as there are, with `random.Random(seed).randrange`, exactly as the scorer
    does; a test holds the interval equal to the scorer's. `by_item` makes every item its own
    cluster.
    """

    def __init__(self, cluster_ids: Sequence[str], seed: int, n_resamples: int, by_item: bool):
        ids = [str(i) for i in range(len(cluster_ids))] if by_item else list(cluster_ids)
        index: dict[str, int] = {}
        self.member = [index.setdefault(cid, len(index)) for cid in ids]
        self.n_clusters = len(index)
        sizes = [0] * self.n_clusters
        for m in self.member:
            sizes[m] += 1
        rng = random.Random(seed)
        self.draws = [
            [rng.randrange(self.n_clusters) for _ in range(self.n_clusters)]
            for _ in range(n_resamples)
        ]
        self.counts = [sum(sizes[i] for i in draw) for draw in self.draws]
        self.n_resamples = n_resamples

    def means(self, values: Sequence[float]) -> list[float]:
        grouped: list[list[float]] = [[] for _ in range(self.n_clusters)]
        for v, m in zip(values, self.member, strict=True):
            grouped[m].append(v)
        sums = [sum(g) for g in grouped]
        out = []
        for draw, cnt in zip(self.draws, self.counts, strict=True):
            total = 0.0
            for i in draw:
                total += sums[i]
            out.append(total / cnt)
        return out

    def interval(self, values: Sequence[float], means: Sequence[float] | None = None) -> dict:
        ordered = sorted(self.means(values) if means is None else means)
        low = round(ordered[int(0.025 * self.n_resamples)], 4)
        high = round(ordered[int(0.975 * self.n_resamples)], 4)
        return {
            "mean_bps": round(sum(values) / len(values), 4),
            "ci_low": low,
            "ci_high": high,
            "interval_excludes_zero": bool(low > 0 or high < 0),
        }


def paired_values(
    arms: Mapping[str, Any], x: str, y: str, coef: tuple[Decimal, Decimal], fee: Decimal
) -> list[float]:
    """EFL of x minus EFL of y per item in bps; the expression of D127's `_paired_interval`."""
    profile = sens.profile_of("paired", coef)
    values = []
    for rx, ry in zip(arms[x].rows, arms[y].rows, strict=True):
        assert rx.task_id == ry.task_id
        lx = selective.answered_loss_brl(rx, profile)
        ly = selective.answered_loss_brl(ry, profile)
        lx = fee if lx is None else lx
        ly = fee if ly is None else ly
        values.append(float((lx - ly) / rx.value_brl * sens.BPS))
    return values


class Pairs:
    """Paired series of one split, cached by pair, coefficient pair and fee."""

    def __init__(self, arms: Mapping[str, Any]):
        self.arms = arms
        self.clusters = [row.cluster_id for row in next(iter(arms.values())).rows]
        self._values: dict[tuple, list[float]] = {}

    def values(self, x: str, y: str, coef: tuple[Decimal, Decimal], fee: Decimal) -> list[float]:
        abstains = self.arms[x].n_abstained or self.arms[y].n_abstained
        key = (x, y, coef, fee if abstains else None)
        if key not in self._values:
            self._values[key] = paired_values(self.arms, x, y, coef, fee)
        return self._values[key]


def reversal_reading(
    pairs: Pairs,
    boot: Boot,
    x: str,
    y: str,
    coef_a: tuple[Decimal, Decimal],
    coef_b: tuple[Decimal, Decimal],
    fee: Decimal,
    cache: dict[tuple, Any],
) -> dict[str, Any]:
    """One reversal of a pair between two coefficient pairs, under three interval readings."""

    def at(coef: tuple[Decimal, Decimal]) -> tuple[list[float], list[float], dict[str, Any]]:
        values = pairs.values(x, y, coef, fee)
        key = (id(values),)
        if key not in cache:
            means = boot.means(values)
            cache[key] = (values, means, boot.interval(values, means))
        return cache[key]

    va, ma, ia = at(coef_a)
    vb, mb, ib = at(coef_b)
    change = boot.interval([b - a for a, b in zip(va, vb, strict=True)])
    sa, sb = (
        (ia["mean_bps"] > 0) - (ia["mean_bps"] < 0),
        (ib["mean_bps"] > 0) - (ib["mean_bps"] < 0),
    )
    together = sum(
        1
        for a, b in zip(ma, mb, strict=True)
        if ((a > 0) - (a < 0)) == sa and ((b > 0) - (b < 0)) == sb
    )
    share = Fraction(together, boot.n_resamples)
    opposite = ia["mean_bps"] * ib["mean_bps"] < 0
    return {
        "difference_at_first": ia,
        "difference_at_second": ib,
        "change_between_them": change,
        "share_of_resamples_with_both_orders": q(share),
        "both_exclude_zero": bool(
            ia["interval_excludes_zero"] and ib["interval_excludes_zero"] and opposite
        ),
        "change_excludes_zero": bool(change["interval_excludes_zero"] and opposite),
        "reversal_in_95_of_100_resamples": bool(share >= JOINT_SHARE and opposite),
    }


# --- 3. H5 as a sentence -------------------------------------------------------------------------


def h5_readings(
    arms: Mapping[str, Any], levels: Mapping[str, Any], pairs: Pairs, boot: Boot
) -> dict[str, Any]:
    registered = sens.coefficients(sens.REGISTERED, levels)
    cache: dict[tuple, Any] = {}
    ladders = []
    rows = []
    for set_name, members in ARM_SETS.items():
        subset = {a: arms[a] for a in members}
        fees = FEES if ABSTAINER in members else (PRIMARY_FEE,)
        for listed in (False, True):
            rungs = sens.ladder(registered, listed)
            for fee in fees:
                taus = [sens.tau(subset, registered[n], fee) for n in rungs]
                mono = sens.monotone(taus)
                reversals = []
                for i, j in itertools.combinations(range(len(rungs)), 2):
                    a, b = rungs[i], rungs[j]
                    for x, y in sens.reversed_pairs(subset, registered[a], registered[b], fee):
                        reading = reversal_reading(
                            pairs, boot, x, y, registered[a], registered[b], fee, cache
                        )
                        reversals.append(
                            {"pair": [x, y], "rungs": [a, b], "adjacent": j == i + 1, **reading}
                        )
                counts = {
                    "both_rungs_exclude_zero": sum(r["both_exclude_zero"] for r in reversals),
                    "adjacent_rungs_exclude_zero": sum(
                        r["both_exclude_zero"] and r["adjacent"] for r in reversals
                    ),
                    "change_excludes_zero": sum(r["change_excludes_zero"] for r in reversals),
                    "reversal_in_95_of_100_resamples": sum(
                        r["reversal_in_95_of_100_resamples"] for r in reversals
                    ),
                }
                with_abstainer = {
                    key: sum(bool(flag(r)) and ABSTAINER in r["pair"] for r in reversals)
                    for key, flag in (
                        ("both_rungs_exclude_zero", lambda r: r["both_exclude_zero"]),
                        (
                            "adjacent_rungs_exclude_zero",
                            lambda r: r["both_exclude_zero"] and r["adjacent"],
                        ),
                        ("change_excludes_zero", lambda r: r["change_excludes_zero"]),
                        (
                            "reversal_in_95_of_100_resamples",
                            lambda r: r["reversal_in_95_of_100_resamples"],
                        ),
                    )
                }
                ladders.append(
                    {
                        "arms": set_name,
                        "risk_adjusted": "listed" if listed else "left_out",
                        "fee_brl": str(fee) if ABSTAINER in members else None,
                        "ladder": rungs,
                        "tau_accuracy_efl": taus,
                        **mono,
                        "n_reversals_between_rungs": len(reversals),
                        "n_significant_by_reading": counts,
                        "n_significant_with_the_abstainer_in_the_pair": with_abstainer,
                        "_reversals": reversals,
                    }
                )
                for sign in ("as_written", "agreement"):
                    for strict in (False, True):
                        key = "as_written_tau_falls" if sign == "as_written" else "agreement_falls"
                        holds = bool(mono[key]) and (bool(mono["strictly"]) or not strict)
                        for reading in SIGNIFICANCE_READINGS:
                            rows.append(
                                {
                                    "sign": sign,
                                    "monotone": "strictly" if strict else "weakly",
                                    "arms": set_name,
                                    "risk_adjusted": "listed" if listed else "left_out",
                                    "fee_brl": str(fee) if ABSTAINER in members else None,
                                    "interval": reading,
                                    "monotone_holds": holds,
                                    "has_a_significant_reversal": counts[reading] > 0,
                                    "h5_reads_supported": holds and counts[reading] > 0,
                                }
                            )
    dims = ("sign", "monotone", "arms", "risk_adjusted", "fee_brl", "interval")
    marginal: dict[str, dict[str, dict[str, int]]] = {}
    for dim in dims:
        marginal[dim] = {}
        for row in rows:
            cell = marginal[dim].setdefault(
                str(row[dim]),
                {"n": 0, "monotone_holds": 0, "has_a_significant_reversal": 0, "supported": 0},
            )
            cell["n"] += 1
            cell["monotone_holds"] += row["monotone_holds"]
            cell["has_a_significant_reversal"] += row["has_a_significant_reversal"]
            cell["supported"] += row["h5_reads_supported"]
    return {
        "n_readings": len(rows),
        "n_monotone_holds": sum(r["monotone_holds"] for r in rows),
        "n_with_a_significant_reversal": sum(r["has_a_significant_reversal"] for r in rows),
        "n_supported": sum(r["h5_reads_supported"] for r in rows),
        "by_dimension": marginal,
        "ladders": ladders,
        "readings": rows,
    }


def h5_over_scenarios(arms: Mapping[str, Any], levels: Mapping[str, Any]) -> dict[str, Any]:
    """The monotone half of H5 over every combination of levels, by sign, arms and fee."""
    scenarios = sens.all_scenarios(levels)
    cache: dict[tuple, float | None] = {}
    out = []
    for set_name, members in ARM_SETS.items():
        subset = {a: arms[a] for a in members}
        fees = FEES if ABSTAINER in members else (PRIMARY_FEE,)
        for fee in fees:
            counts = {
                "as_written_tau_falls": 0,
                "agreement_falls": 0,
                "as_written_tau_falls_strictly": 0,
                "agreement_falls_strictly": 0,
                "neither": 0,
            }
            for scenario in scenarios:
                coefs = sens.coefficients(scenario, levels)
                taus = []
                for name in sens.ladder(coefs, scenario["h5_lists_risk_adjusted"] == "listed"):
                    key = (set_name, fee, coefs[name])
                    if key not in cache:
                        cache[key] = sens.tau(subset, coefs[name], fee)
                    taus.append(cache[key])
                mono = sens.monotone(taus)
                for key in ("as_written_tau_falls", "agreement_falls"):
                    counts[key] += bool(mono[key])
                    counts[f"{key}_strictly"] += bool(mono[key]) and bool(mono["strictly"])
                counts["neither"] += (
                    not mono["as_written_tau_falls"] and not mono["agreement_falls"]
                )
            out.append(
                {
                    "arms": set_name,
                    "fee_brl": str(fee) if ABSTAINER in members else None,
                    "n_scenarios": len(scenarios),
                    **counts,
                }
            )
    return {"n_scenarios": len(scenarios), "rows": out}


# --- 4. the bootstrap ----------------------------------------------------------------------------


def bootstrap_dependence(
    arms: Mapping[str, Any], levels: Mapping[str, Any], pairs: Pairs
) -> dict[str, Any]:
    """D127's reversals between registered profiles, under other draws.

    The list is the one of `h5_intervals(arms, registered, True)`: all ten arms, the five
    profiles, the primary fee. Only the draws change.
    """
    registered = sens.coefficients(sens.REGISTERED, levels)
    rungs = sens.ladder(registered, True)
    reversals = [
        (x, y, a, b)
        for a, b in itertools.combinations(rungs, 2)
        for x, y in sens.reversed_pairs(arms, registered[a], registered[b])
    ]
    settings: list[tuple[str, Boot]] = []
    for seed in SEEDS:
        settings.append(
            (
                f"seed {seed}, {sens.BOOTSTRAP_RESAMPLES} resamples, clusters",
                Boot(pairs.clusters, seed, sens.BOOTSTRAP_RESAMPLES, False),
            )
        )
    for n in RESAMPLE_COUNTS[1:]:
        settings.append(
            (
                f"seed {sens.BOOTSTRAP_SEED}, {n} resamples, clusters",
                Boot(pairs.clusters, sens.BOOTSTRAP_SEED, n, False),
            )
        )
    settings.append(
        (
            f"seed {sens.BOOTSTRAP_SEED}, {sens.BOOTSTRAP_RESAMPLES} resamples, items",
            Boot(pairs.clusters, sens.BOOTSTRAP_SEED, sens.BOOTSTRAP_RESAMPLES, True),
        )
    )
    table: dict[str, list[dict[str, Any]]] = {}
    for label, boot in settings:
        cache: dict[tuple, Any] = {}
        table[label] = [
            reversal_reading(pairs, boot, x, y, registered[a], registered[b], PRIMARY_FEE, cache)
            for x, y, a, b in reversals
        ]
    base_label = settings[0][0]
    cluster_labels = [label for label, _ in settings[:-1]]
    item_label = settings[-1][0]
    by_setting = {
        label: {
            key: sum(r[key] for r in rows)
            for key in (
                "both_exclude_zero",
                "change_excludes_zero",
                "reversal_in_95_of_100_resamples",
            )
        }
        for label, rows in table.items()
    }
    unstable = []
    per_reversal = []
    for idx, (x, y, a, b) in enumerate(reversals):
        flags = {label: table[label][idx]["both_exclude_zero"] for label in table}
        cluster_flags = [flags[label] for label in cluster_labels]
        base = table[base_label][idx]
        nearer = []
        for label in cluster_labels:
            for side in ("difference_at_first", "difference_at_second"):
                block = table[label][idx][side]
                nearer.append(block["ci_low"] if block["mean_bps"] > 0 else -block["ci_high"])
        row = {
            "pair": [x, y],
            "rungs": [a, b],
            "both_exclude_zero_at_the_scorer_seed": base["both_exclude_zero"],
            "n_cluster_settings_in_which_both_exclude_zero": sum(cluster_flags),
            "n_cluster_settings": len(cluster_flags),
            "both_exclude_zero_resampling_items": flags[item_label],
            "nearer_bound_from_zero_bps_lowest": min(nearer),
            "nearer_bound_from_zero_bps_highest": max(nearer),
        }
        per_reversal.append(row)
        if len(set(cluster_flags)) > 1 or flags[item_label] != base["both_exclude_zero"]:
            unstable.append(row)
    n_cl = Boot(pairs.clusters, 0, 0, False).n_clusters
    return {
        "n_items": len(pairs.clusters),
        "n_clusters": n_cl,
        "n_reversals": len(reversals),
        "settings": [label for label, _ in settings],
        "n_significant_by_setting": by_setting,
        "at_least_one_in_every_setting": {
            key: all(by_setting[label][key] > 0 for label in by_setting)
            for key in (
                "both_exclude_zero",
                "change_excludes_zero",
                "reversal_in_95_of_100_resamples",
            )
        },
        "n_reversals_whose_reading_depends_on_the_draws": sum(
            1
            for r in per_reversal
            if 0 < r["n_cluster_settings_in_which_both_exclude_zero"] < r["n_cluster_settings"]
        ),
        "n_reversals_read_differently_resampling_items": sum(
            1
            for r in per_reversal
            if r["both_exclude_zero_resampling_items"] != r["both_exclude_zero_at_the_scorer_seed"]
        ),
        "reversals_whose_reading_moves": unstable,
        "reversals": per_reversal,
    }


# --- 5. adoption and rollback --------------------------------------------------------------------

ADOPTION_COMMANDS: tuple[tuple[str, str], ...] = (
    ("make manifests", "the engine fingerprint of gold_hashes.json and the replay receipt"),
    ("scripts/recollection.py amend", "the fingerprint the recollection rows carry"),
    ("make recollection-plan", "the plan that reads those rows"),
    ("make loss-profile-derivation", "the registered column of docs/LOSS_PROFILES.md"),
    ("make loss-profile-sensitivity", "the registered column of the packet of D127"),
    ("make loss-profile-deepening", "this manifest and its document"),
    (
        "make baselines",
        "results/dev_baselines.json and MEASUREMENT_CARD.json, when a profile they carry moved",
    ),
    (
        "make number-only-floor",
        "results/number_only_floor.json and its README block, when a profile it carries moved",
    ),
    ("make statute-mutants-freshness", "the report of mutants is of a tree with the old file"),
    ("make paper-infra", "generated paper files that read a moved artifact"),
)


def profile_lines() -> dict[str, dict[str, Any]]:
    """Where `eval/loss.py` types each profile's two coefficients and its citation."""
    lines = LOSS_PY.read_text(encoding="utf-8").splitlines()
    out: dict[str, dict[str, Any]] = {}
    current = None
    for number, line in enumerate(lines, start=1):
        opened = re.match(r'\s*"(\w+)": FiscalCostProfile\($', line)
        if opened:
            current = opened.group(1)
            out[current] = {}
            continue
        if current is None:
            continue
        field = re.match(r'\s*(citation|c_under|c_over)=(?:Decimal\()?"([^"]*)"\)?,$', line)
        if field:
            out[current][field.group(1)] = {"line": number, "value": field.group(2)}
        if line.strip() == "),":
            current = None
    for name, profile in FISCAL_PROFILES.items():
        found = out.get(name, {})
        if (
            set(found) != {"citation", "c_under", "c_over"}
            or Decimal(found["c_under"]["value"]) != profile.c_under
            or Decimal(found["c_over"]["value"]) != profile.c_over
            or found["citation"]["value"] != profile.citation
        ):
            raise SystemExit(f"{name}: the lines of eval/loss.py were not read as the profile")
    return out


def contract_rows() -> dict[str, dict[str, Any]]:
    out = {}
    for number, line in enumerate(CONTRACTS.read_text(encoding="utf-8").splitlines(), start=1):
        found = re.match(r"\| `(\w+)`[^|]*\|((?: `[\d.]+` \|){5})$", line)
        if found and found.group(1) in FISCAL_PROFILES:
            cells = re.findall(r"`([\d.]+)`", found.group(2))
            out[found.group(1)] = {
                "line": number,
                "c_under": cells[0],
                "c_over": cells[1],
                "gamma": cells[3],
                "newsvendor_quantile": cells[4],
            }
    if set(out) != set(FISCAL_PROFILES):
        raise SystemExit("the table of CONTRACTS.md section 4 was not read")
    return out


def contract_row_for(coef: tuple[Decimal, Decimal]) -> dict[str, str]:
    cu, co = Fraction(coef[0]), Fraction(coef[1])
    return {
        "c_under": short(coef[0]),
        "c_over": short(coef[1]),
        "gamma": two_places(cu / co),
        "newsvendor_quantile": two_places(cu / (cu + co), "0.0001"),
    }


def prereg_lines() -> dict[str, Any]:
    lines = PREREG.read_text(encoding="utf-8").splitlines()
    h5 = [(n, line) for n, line in enumerate(lines, start=1) if line.startswith("- **H5 ")]
    if len(h5) != 1:
        raise SystemExit("PRE-REGISTRATION.md: H5 was not found once")
    number, text = h5[0]
    listed = re.search(r"\\\{([\d., ]+)\\\}", text)
    if listed is None:
        raise SystemExit("PRE-REGISTRATION.md: the asymmetries of H5 were not read")
    naming: dict[str, list[int]] = {}
    for name in FISCAL_PROFILES:
        naming[name] = [n for n, line in enumerate(lines, start=1) if f"`{name}`" in line]
    gamma_lines = [
        {"line": n, "gamma": found.group(1)}
        for n, line in enumerate(lines, start=1)
        for found in re.finditer(r"\\gamma = ([\d.]+)", line)
    ]
    return {
        "h5_line": number,
        "h5_asymmetries": [v.strip() for v in listed.group(1).split(",")],
        "lines_naming_a_profile": naming,
        "lines_stating_an_asymmetry": gamma_lines,
    }


def committed_figures(
    arms_by_split: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Every EFL mean the result files and the card carry, with the place it is read from."""
    out = []
    baselines = json.loads(sens.DEV_BASELINES.read_text(encoding="utf-8"))
    for arm, row in baselines["arms"].items():
        for block in row["profiles"].values():
            out.append(
                {
                    "file": rel(sens.DEV_BASELINES),
                    "split": baselines["split"],
                    "arm": arm,
                    "profile": block["profile"],
                    "committed": block["efl_bps"]["mean"],
                }
            )
    number = json.loads(sens.NUMBER_FLOOR.read_text(encoding="utf-8"))
    for direction in number["directions"]:
        for arm, row in direction["arms"].items():
            for block in row["profiles"].values():
                out.append(
                    {
                        "file": rel(sens.NUMBER_FLOOR),
                        "split": direction["target_split"],
                        "arm": arm,
                        "profile": block["profile"],
                        "committed": block["efl_bps"]["mean"],
                    }
                )
    card = json.loads(CARD.read_text(encoding="utf-8"))
    for arm, row in card["arms"].items():
        if "efl_bps_audit_strict" in row:
            out.append(
                {
                    "file": rel(CARD),
                    "split": card["split"],
                    "arm": arm,
                    "profile": "audit_strict",
                    "committed": row["efl_bps_audit_strict"],
                }
            )
    for row in out:
        profile = FISCAL_PROFILES[row["profile"]]
        exact = arms_by_split[row["split"]][row["arm"]].efl((profile.c_under, profile.c_over))
        if abs(exact - Fraction(str(row["committed"]))) > Fraction(2, 10_000):
            raise SystemExit(f"{row['file']} {row['arm']}: not the figure recomputed here")
    return out


SCAN: tuple[tuple[str, str], ...] = (
    (".", "*.md"),
    (".", "*.json"),
    ("docs", "*.md"),
    ("data/manifests", "*.json"),
    ("data/paper", "*.json"),
    ("data/claims", "*.json"),
    ("data/closure", "*.json"),
    ("results", "*.json"),
    ("paper", "*.tex"),
    ("paper/generated", "*.tex"),
    ("src/contabench", "**/*.py"),
    ("scripts", "*.py"),
    ("tests", "*.py"),
)


def files_naming() -> dict[str, dict[str, list[str]]]:
    """Files of the listed places that name each profile, by kind. Not a list of what changes."""
    texts = {}
    for folder, pattern in SCAN:
        base = ROOT / folder
        if not base.is_dir():
            continue
        for path in sorted(base.glob(pattern)):
            if path.is_file():
                texts[rel(path)] = path.read_text(encoding="utf-8", errors="replace")
    out: dict[str, dict[str, list[str]]] = {}
    for name in FISCAL_PROFILES:
        kinds: dict[str, list[str]] = {"tests": [], "source": [], "scripts": [], "other": []}
        for path, text in texts.items():
            if name not in text:
                continue
            if path.startswith("tests/"):
                kinds["tests"].append(path)
            elif path.startswith("src/"):
                kinds["source"].append(path)
            elif path.startswith("scripts/"):
                kinds["scripts"].append(path)
            else:
                kinds["other"].append(path)
        out[name] = kinds
    return out


def fingerprints() -> dict[str, Any]:
    loss_rel = rel(LOSS_PY)
    importing = []
    for folder in ("generators", "rules"):
        for path in sorted((ROOT / "src" / "contabench" / folder).glob("*.py")):
            text = path.read_text(encoding="utf-8")
            if re.search(
                r"^\s*(from|import)\s+contabench\.eval(\.loss)?\b", text, re.M
            ) or re.search(r"^\s*from\s+\.\.eval\b", text, re.M):
                importing.append(rel(path))
    return {
        "file": loss_rel,
        "in_the_gold_engine_fingerprint": loss_rel in provenance.fingerprint_files(ROOT),
        "in_the_rfb_receipt_fingerprint": any(loss_rel.endswith("/" + f) for f in ENGINE_FILES),
        "rfb_receipt_files": list(ENGINE_FILES),
        "generator_or_rule_files_importing_the_loss_module": importing,
        "says": (
            "A changed value of eval/loss.py moves the engine fingerprint that "
            "data/manifests/gold_hashes.json and the replay receipt carry. It is not one of "
            "the files the RFB receipt hashes. No generator or rule file imports the loss "
            "module when the list above is empty, so no item and no gold hash is built from a "
            "profile; that is read from the imports and was not measured by a regeneration."
        ),
    }


def adoption(
    arms_by_split: Mapping[str, Mapping[str, Any]], levels: Mapping[str, Any]
) -> dict[str, Any]:
    registered = sens.coefficients(sens.REGISTERED, levels)
    typed = profile_lines()
    rows_now = contract_rows()
    prereg = prereg_lines()
    figures = committed_figures(arms_by_split)
    for name in FISCAL_PROFILES:
        made = contract_row_for(registered[name])
        now = {k: v for k, v in rows_now[name].items() if k != "line"}
        if made != now:
            raise SystemExit(f"{name}: the row of CONTRACTS.md is not the row computed here")
    listed_now = sorted(two_places(gamma_of(registered[n])) for n in sens.H5_LISTED)
    if listed_now != sorted(prereg["h5_asymmetries"]):
        raise SystemExit("H5 does not list the asymmetries of the four profiles")
    by_choice = sens.choice_levels(levels)
    out_levels = []
    for choice in sens.CHOICES:
        for level in by_choice[choice]:
            if level == sens.REGISTERED[choice]:
                continue
            scenario = {**sens.REGISTERED, choice: level}
            coefs = sens.coefficients(scenario, levels)
            moved = [n for n in sens.PROFILE_ORDER if coefs[n] != registered[n]]
            profiles = {}
            for name in moved:
                was, now = registered[name], coefs[name]
                edits = []
                for field, idx in (("c_under", 0), ("c_over", 1)):
                    if was[idx] != now[idx]:
                        edits.append(
                            {
                                "file": rel(LOSS_PY),
                                "line": typed[name][field]["line"],
                                "field": field,
                                "from": typed[name][field]["value"],
                                "to": short(now[idx]),
                                "to_is_exact_at_two_places": Decimal(short(now[idx]))
                                == Decimal(two_places(Fraction(now[idx]))),
                            }
                        )
                new_row = contract_row_for(now)
                old_row = {k: v for k, v in rows_now[name].items() if k != "line"}
                profiles[name] = {
                    "typed_values": edits,
                    "citation": {
                        "file": rel(LOSS_PY),
                        "line": typed[name]["citation"]["line"],
                        "text": typed[name]["citation"]["value"],
                        "says": "the citation is prose; whether it still describes the value is read by a person",
                    },
                    "contract_row": {
                        "file": rel(CONTRACTS),
                        "line": rows_now[name]["line"],
                        "cells_that_change": {
                            k: {"from": old_row[k], "to": new_row[k]}
                            for k in old_row
                            if old_row[k] != new_row[k]
                        },
                    },
                    "asymmetry_keeps_its_side_of_one": (gamma_of(was) > 1) == (gamma_of(now) > 1),
                    "pre_registration_lines_naming_it": prereg["lines_naming_a_profile"][name],
                    "pre_registration_lines_stating_its_asymmetry": [
                        row["line"]
                        for row in prereg["lines_stating_an_asymmetry"]
                        if row["gamma"] == two_places(gamma_of(was))
                        and two_places(gamma_of(now)) != row["gamma"]
                        and row["line"] in prereg["lines_naming_a_profile"][name]
                    ],
                }
            listed_scenario = scenario["h5_lists_risk_adjusted"] == "listed"
            names = [*sens.H5_LISTED, *(["risk_adjusted"] if listed_scenario else [])]
            h5_after = sorted((two_places(gamma_of(coefs[n])) for n in names), key=Decimal)
            h5_before = sorted(prereg["h5_asymmetries"], key=Decimal)
            moved_figures = []
            for row in figures:
                if row["profile"] not in moved:
                    continue
                arm = arms_by_split[row["split"]][row["arm"]]
                moved_figures.append(
                    {
                        **row,
                        "recomputed_registered": q(arm.efl(registered[row["profile"]])),
                        "under_the_level": q(arm.efl(coefs[row["profile"]])),
                    }
                )
            moved_figures = [
                r for r in moved_figures if r["recomputed_registered"] != r["under_the_level"]
            ]
            by_file: dict[str, int] = {}
            for r in moved_figures:
                by_file[r["file"]] = by_file.get(r["file"], 0) + 1
            order_changes = {
                split: {
                    name: len(sens.reversed_pairs(arms, registered[name], coefs[name]))
                    for name in moved
                }
                for split, arms in arms_by_split.items()
            }
            touches_code = bool(moved)
            out_levels.append(
                {
                    "choice": choice,
                    "level": level,
                    "profiles_moved": moved,
                    "profiles": profiles,
                    "h5_asymmetries": {
                        "file": rel(PREREG),
                        "line": prereg["h5_line"],
                        "as_drafted": h5_before,
                        "under_the_level": h5_after,
                        "changes": h5_before != h5_after,
                        "two_listed_asymmetries_print_alike": len(set(h5_after)) < len(h5_after),
                    },
                    "primary_endpoint_moves": "audit_strict" in moved,
                    "committed_efl_means_that_move": {
                        "n": len(moved_figures),
                        "by_file": dict(sorted(by_file.items())),
                        "figures": moved_figures,
                        "not_recomputed_here": (
                            "the intervals, the design effect and the NEV and selective blocks "
                            "of the same result blocks; make baselines and make "
                            "number-only-floor write them"
                        ),
                    },
                    "pairs_of_arms_reversed_under_the_moved_profile": order_changes,
                    "engine_fingerprint_moves": touches_code,
                    "rfb_receipt_invalidated": False,
                    "gold_hash_moves": False,
                    "commands_after_it": [c for c, _ in ADOPTION_COMMANDS] if touches_code else [],
                }
            )
    return {
        "what": (
            "For every level other than the registered one: the typed values, the row of the "
            "contract and the lines of the draft it would change, the committed EFL means it "
            "would move with the value recomputed from the three numbers of the arm, and what "
            "follows. Nothing here was applied; no file named below was edited."
        ),
        "typed_profiles": typed,
        "contract_rows": rows_now,
        "pre_registration": prereg,
        "fingerprints": fingerprints(),
        "files_naming_each_profile": files_naming(),
        "n_committed_efl_means_read": len(figures),
        "commands": [{"command": c, "rebuilds": w} for c, w in ADOPTION_COMMANDS],
        "levels": out_levels,
        "rollback": {
            "before_the_tag": (
                "revert the commit that changed the typed values, the contract row and the "
                "draft, run the same commands, and add a dated entry; every figure is a "
                "function of the tree, so the registered figures return byte for byte, and "
                "the check targets of the derivation, the packet and this manifest say so"
            ),
            "after_the_tag": (
                "the draft is frozen text and is not edited (AGENTS.md rule 2); a different "
                "level can only be reported beside the registered one as exploratory"
            ),
            "after_a_model_run": (
                "a raw answer row does not depend on a profile, so replay prices committed "
                "rows again under the changed table; a comparison chosen after seeing those "
                "prices is post hoc and the entry has to say so"
            ),
            "not_established_here": (
                "that no cached answer or recollection row depends on a profile was not "
                "measured: the pilot is withdrawn and no answer row is in the tree to replay"
            ),
        },
    }


# --- build -------------------------------------------------------------------------------------


def strip(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: strip(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [strip(v) for v in obj]
    if isinstance(obj, Fraction):
        return frac(obj)
    return obj


def build() -> dict[str, Any]:
    derivation = json.loads(sens.DERIVATION.read_text(encoding="utf-8"))
    levels = sens.load_levels(derivation)
    registered = sens.coefficients(sens.REGISTERED, levels)
    for name, profile in FISCAL_PROFILES.items():
        if registered[name] != (profile.c_under, profile.c_over) or profile.c_fixed != 0:
            raise SystemExit(f"{name}: the registered levels do not give the profile of loss.py")
    if PRIMARY_FEE not in FEES:
        raise SystemExit("the primary fee is not on the grid of eval/loss.py")
    items = {name: generate_full_split(name, seed=seed)[0] for name, seed in sens.SPLITS}
    arms_by_split = {
        "dev": sens.build_arms(items["dev"], items["val_cal"]),
        "val_cal": sens.build_arms(items["val_cal"], items["dev"]),
    }
    splits_out: dict[str, Any] = {}
    distinct: dict[str, list] = {}
    for split, arms in arms_by_split.items():
        pairs = Pairs(arms)
        boot = Boot(pairs.clusters, sens.BOOTSTRAP_SEED, sens.BOOTSTRAP_RESAMPLES, False)
        inter = interactions(arms, levels)
        distinct = {name: inter[name]["_distinct"] for name in sens.PROFILE_ORDER}
        splits_out[split] = {
            "interactions": inter,
            "fee_and_the_abstainer": fee_block(arms, levels, inter),
            "h5_readings_at_the_registered_profiles": h5_readings(arms, levels, pairs, boot),
            "h5_monotone_over_every_combination": h5_over_scenarios(arms, levels),
            "bootstrap": bootstrap_dependence(arms, levels, pairs),
        }
    return strip(
        {
            "what": (
                "The decision evidence of D127 for the six open loss-profile choices (ISSUES.md "
                "issue 31), read further on the same answers: interactions between choices, "
                "the fee and the arm that abstains, every reading of H5's sentence named "
                "here, the dependence of the intervals on the draws, and what adopting or "
                "rolling back each level would change. Written by "
                "scripts/loss_profile_decision_deepening.py build (DECISIONS.md D139). It "
                "decides no choice, recommends no level and changes no profile. No figure is "
                "about a model and none is on test_frozen."
            ),
            "calls_no_model": True,
            "builds_no_test_frozen_item": True,
            "changes_no_profile": True,
            "decides": [],
            "recommends": [],
            "reads": {
                "derivation_manifest": rel(sens.DERIVATION),
                "derivation_manifest_sha256": sha256(sens.DERIVATION),
                "arms_levels_and_arithmetic_of": "scripts/loss_profile_sensitivity.py",
                "loss_module_sha256": sha256(LOSS_PY),
                "contracts_sha256": sha256(CONTRACTS),
                "pre_registration_sha256": sha256(PREREG),
            },
            "splits": {
                name: {"seed": seed, "n_items": len(items[name])} for name, seed in sens.SPLITS
            },
            "fees_brl": [str(f) for f in FEES],
            "primary_fee_brl": str(PRIMARY_FEE),
            "arm_sets": {k: list(v) for k, v in ARM_SETS.items()},
            "significance_readings": SIGNIFICANCE_READINGS,
            "bootstrap_settings": {
                "seeds": list(SEEDS),
                "resample_counts": list(RESAMPLE_COUNTS),
                "scorer_seed": sens.BOOTSTRAP_SEED,
                "scorer_resamples_in_d127": sens.BOOTSTRAP_RESAMPLES,
                "share_threshold": str(JOINT_SHARE),
            },
            "by_split": splits_out,
            "scripted_answerers": scripted(items["dev"], items["val_cal"], levels, distinct),
            "adoption": adoption(arms_by_split, levels),
            "not_measured": [
                "any model: the pilot is withdrawn (D043) and no model was called",
                "test_frozen: not built",
                "a level the derivation manifest does not hold: none is proposed here",
                "a reading of H5 not named here: the list is this script's and is not "
                "claimed complete",
                "a bootstrap other than the scorer's percentile interval over clusters, "
                "besides the one that resamples items",
                "an adoption: no level was applied, so the consequences are computed, not "
                "observed, except the figures recomputed from the arms",
            ],
        }
    )


def render(obj: Any) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False) + "\n"


# --- document ----------------------------------------------------------------------------------


def _yes(value: Any) -> str:
    return "n/a" if value is None else ("yes" if value else "no")


def _pairs(pairs: Sequence[Sequence[str]]) -> str:
    return "; ".join(f"`{a}` / `{b}`" for a, b in pairs) if pairs else "none"


def _levels(levels: Mapping[str, str]) -> str:
    return ", ".join(f"`{c}` = `{v}`" for c, v in levels.items())


def document(m: Mapping[str, Any]) -> str:
    splits = m["by_split"]
    names = list(splits)
    boot = m["bootstrap_settings"]
    sc = m["scripted_answerers"]
    ad = m["adoption"]
    out: list[str] = []
    w = out.append
    w("# Loss profiles: the decision evidence read further\n")
    w(
        "Generated by `scripts/loss_profile_decision_deepening.py build` from "
        "`data/manifests/loss_profile_decision_deepening.json`; do not edit by hand. "
        "`tests/test_loss_profile_decision_deepening.py` fails when it is stale. It goes with "
        "`docs/LOSS_PROFILE_DECISION_PACKET.md` (D127) and uses its arms, its levels and its "
        "arithmetic (`ISSUES.md` issue 31, `DECISIONS.md` D139).\n"
    )
    w(
        "**It decides nothing, recommends no level and changes no profile.** The answers are "
        "six floor arms, four number-only arms and scripted answerers with a planted "
        "confidence, on `dev` and `val_cal`. No figure is about a model (the pilot is "
        "withdrawn, D043) and none is on `test_frozen`. What a choice does to floor arms shows "
        "what it can do, not what it will do between models.\n"
    )

    w("## 1. Choices taken together\n")
    w(
        "D127 moves one choice at a time. Here every combination of levels that moves a "
        "profile is priced, at the primary fee. A coefficient pair is one `(c_under, c_over)`; "
        "the count of orders is of all ten arms. For a combination of two or more choices, "
        "the pairs of arms it reverses against the registered order are compared with the "
        "pairs its levels reverse one at a time.\n"
    )
    for split in names:
        w(f"### `{split}`\n")
        w(
            "| Profile | Choices that move it | Coefficient pairs | With the registered order "
            "| Orders | Asymmetry, lowest to highest | Combinations of two or more | Reversals "
            "are the union of the single ones | A pair reversed only together | A pair "
            "reversed alone and not together |"
        )
        w("|---|---|---:|---:|---:|---|---:|---:|---:|---:|")
        for name, row in splits[split]["interactions"].items():
            w(
                f"| `{name}` | "
                f"{', '.join(f'`{c}`' for c in row['choices_that_move_it']) or 'none'} | "
                f"{row['n_coefficient_pairs']} | "
                f"{row['n_coefficient_pairs_with_the_registered_order']} | "
                f"{row['n_orders_of_the_ten_arms']} | {row['gamma_min']} to {row['gamma_max']} | "
                f"{row['n_combinations_of_two_or_more_choices']} | "
                f"{row['n_in_which_the_reversals_are_the_union_of_the_single_ones']} | "
                f"{row['n_with_a_pair_reversed_only_together']} | "
                f"{row['n_with_a_pair_reversed_alone_and_not_together']} |"
            )
        w("")
        w("Combinations in which a pair is reversed only by the levels together:\n")
        w("| Profile | Levels | `c_under` | `c_over` | Asymmetry | Reversed only together |")
        w("|---|---|---:|---:|---:|---|")
        for name, row in splits[split]["interactions"].items():
            for combo in row["combinations_that_are_not_the_union"]:
                if combo["reversed_only_together"]:
                    w(
                        f"| `{name}` | {_levels(combo['levels'])} | {combo['c_under']} | "
                        f"{combo['c_over']} | {combo['gamma']} | "
                        f"{_pairs(combo['reversed_only_together'])} |"
                    )
        w("")
    w(
        "A pair reversed alone and not together is a pair one level reverses and a second "
        "level puts back; the manifest lists each. Read with this: a level that reverses "
        "nothing alone (the packet of D127, choices 1 and 2) can still reverse a pair once "
        "another choice is taken with it, so the six choices are not six separate "
        "questions for an order of arms.\n"
    )

    w("## 2. The fee and the arm that abstains\n")
    w(
        f"The contract's grid of review fees is R$ {', R$ '.join(m['fees_brl'])}; the primary "
        f"fee is R$ {m['primary_fee_brl']}. Only `always_abstain` pays it among these arms. "
        "Its place among the ten arms, lowest EFL first, under each registered profile:\n"
    )
    for split in names:
        w(f"### `{split}`\n")
        w(
            "| Profile | "
            + " | ".join(f"Place at R$ {f}" for f in m["fees_brl"])
            + " | Arms it swaps with inside the grid | Its place over every coefficient pair "
            "and fee |"
        )
        w("|---|" + "---:|" * len(m["fees_brl"]) + "---|---|")
        for name, row in splits[split]["fee_and_the_abstainer"].items():
            span = row["rank_over_every_coefficient_pair_and_fee"]
            w(
                f"| `{name}` | "
                + " | ".join(str(row["rank_of_the_abstainer_by_fee"][f]) for f in m["fees_brl"])
                + f" | {', '.join(f'`{a}`' for a in row['arms_it_ties_inside_the_grid']) or 'none'}"
                f" | {span['lowest']} to {span['highest']} |"
            )
        w("")
    w(
        "So an order that includes an abstaining arm is an order at one fee. H5 names no fee; "
        "H4 names the primary one.\n"
    )
    w("### Scripted answerers under every coefficient pair\n")
    w(
        f"{sc['what']} {sc['n_scenarios']} scenarios, {sc['n_answer_sets']} answer sets, "
        f"{sc['n_answerer_pairs_within_a_scenario']} pairs of answerers inside a scenario. A "
        "Chow verdict is whether the fitted policy's NEV is above zero at 0.05. Two answerers "
        "are swapped when their expected loss is ordered one way under the registered pair "
        "and the other way under the pair in question. The policy reorders two answerers when "
        "their order as answered is not their order under the policy.\n"
    )
    w(
        "| Profile | Coefficient pairs besides the registered | With a Chow verdict changed | "
        "Most verdicts changed by one pair | With two answerers swapped under Chow | With two "
        "swapped as answered | Answerer pairs the policy reorders: registered (lowest to "
        "highest over pairs) | "
        + " | ".join(
            f"Verdicts changed at R$ {f} alone" for f in m["fees_brl"] if f != m["primary_fee_brl"]
        )
        + " |"
    )
    w("|---|---:|---:|---:|---:|---:|---|" + "---:|" * (len(m["fees_brl"]) - 1))
    for name, row in sc["by_profile"].items():
        w(
            f"| `{name}` | {row['n_coefficient_pairs_besides_the_registered']} | "
            f"{row['n_with_a_chow_verdict_changed']} | "
            f"{row['most_chow_verdicts_changed_by_one_pair']} | "
            f"{row['n_with_two_answerers_swapped_under_chow']} | "
            f"{row['n_with_two_answerers_swapped_as_answered']} | "
            f"{row['answerer_pairs_the_chow_policy_reorders_at_the_registered_pair']} "
            f"({row['answerer_pairs_the_chow_policy_reorders_lowest']} to "
            f"{row['answerer_pairs_the_chow_policy_reorders_highest']}) | "
            + " | ".join(
                str(row["chow_verdicts_changed_by_the_fee_alone"][f])
                for f in m["fees_brl"]
                if f != m["primary_fee_brl"]
            )
            + " |"
        )
    w("")
    changing = [
        f"`{name}` at `c_under` {p['c_under']}, `c_over` {p['c_over']} ({p['n_verdicts_changed']})"
        for name, row in sc["by_profile"].items()
        for p in row["pairs_that_change_a_verdict"]
    ]
    w(
        "Coefficient pairs that change a Chow verdict, with the number changed: "
        + ("; ".join(changing) if changing else "none")
        + ".\n"
    )
    w(
        "H4 as the draft words it, on the scripted scenarios, with the tax counted or not "
        "inside `c_under` of `audit_strict`, at each fee:\n"
    )
    w("| Scenario | " + " | ".join(r.replace("@", " at R$ ") for r in sc["h4_readings"]) + " |")
    w("|---|" + "---|" * len(sc["h4_readings"]))
    for scenario, row in sc["h4_supported_by_reading_and_fee"].items():
        w(f"| `{scenario}` | " + " | ".join(_yes(row[r]) for r in sc["h4_readings"]) + " |")
    w("")
    w(
        f"Scenarios whose H4 verdict depends on the fee: "
        f"{', '.join(f'`{s}`' for s in sc['h4_scenarios_whose_verdict_depends_on_the_fee']) or 'none'}. "
        f"On the principal reading: "
        f"{', '.join(f'`{s}`' for s in sc['h4_scenarios_whose_verdict_depends_on_the_principal']) or 'none'}. "
        "H4 fixes the fee at the primary one, so the other two columns of each reading are "
        "what a different fee would have read, not readings H4 allows.\n"
    )

    w("## 3. H5 as a sentence\n")
    w(
        "H5 of the draft says Kendall's tau between exact accuracy and EFL \"decreases "
        'monotonically" along the listed asymmetries, "producing at least one statistically '
        'significant pairwise rank reversal (95% cluster-bootstrap CI excluding 0)". The '
        "sentence leaves six things open, and each is given every value this script could "
        "name. None is chosen.\n"
    )
    w("| What the sentence leaves open | Values read here |")
    w("|---|---|")
    w(
        "| `sign` | `as_written`: tau itself falls (tau is minus one when accuracy and EFL "
        "agree, so this is agreement growing); `agreement`: the two orders drift apart, which "
        "is what the title of H5 says |"
    )
    w("| `monotone` | `weakly`: two neighbouring rungs may be equal; `strictly`: none is |")
    w(
        "| `arms` | "
        + "; ".join(f"`{k}` ({len(v)} arms)" for k, v in m["arm_sets"].items())
        + ". The draft does not say whether a floor is an arm of H5 |"
    )
    w("| `risk_adjusted` | `left_out` as drafted, or `listed` (choice 6) |")
    w(
        "| `fee_brl` | each fee of the grid, where the set of arms holds the abstainer; H5 "
        "names none |"
    )
    w(
        "| `interval` | "
        + "; ".join(f"`{k}`: {v}" for k, v in m["significance_readings"].items())
        + " |"
    )
    w("")
    w(
        f"Intervals: the scorer's percentile bootstrap over clusters, seed "
        f"{boot['scorer_seed']}, {boot['scorer_resamples_in_d127']} resamples. H5 is read as "
        "supported when the monotone half holds and at least one reversal is significant.\n"
    )
    w("| Split | Readings | Monotone half holds | A significant reversal | Both |")
    w("|---|---:|---:|---:|---:|")
    for split in names:
        h5 = splits[split]["h5_readings_at_the_registered_profiles"]
        w(
            f"| `{split}` | {h5['n_readings']} | {h5['n_monotone_holds']} | "
            f"{h5['n_with_a_significant_reversal']} | {h5['n_supported']} |"
        )
    w("")
    w("By value of each open thing, readings with the value in which H5 reads supported:\n")
    w("| Open thing | Value | " + " | ".join(f"`{s}`" for s in names) + " |")
    w("|---|---|" + "---:|" * len(names))
    first = splits[names[0]]["h5_readings_at_the_registered_profiles"]["by_dimension"]
    for dim, values in first.items():
        for value in values:
            cells = []
            for split in names:
                cell = splits[split]["h5_readings_at_the_registered_profiles"]["by_dimension"][dim][
                    value
                ]
                cells.append(f"{cell['supported']} of {cell['n']}")
            shown = "the set has no abstainer" if value == "None" else value
            w(f"| `{dim}` | `{shown}` | " + " | ".join(cells) + " |")
    w("")
    w("The tau values and the reversals behind those counts, at the registered profiles:\n")
    for split in names:
        w(f"### `{split}`\n")
        w(
            "| Arms | `risk_adjusted` | Fee | tau along the ladder | tau falls | Agreement "
            "falls | Strictly | Reversals | "
            + " | ".join(f"`{k}`" for k in m["significance_readings"])
            + " |"
        )
        w("|---|---|---:|---|---|---|---|---:|" + "---|" * len(m["significance_readings"]))
        for row in splits[split]["h5_readings_at_the_registered_profiles"]["ladders"]:
            sig = row["n_significant_by_reading"]
            abst = row["n_significant_with_the_abstainer_in_the_pair"]
            w(
                f"| `{row['arms']}` | {row['risk_adjusted']} | {row['fee_brl'] or 'none'} | "
                f"{', '.join('n/a' if t is None else f'{t:.4f}' for t in row['tau_accuracy_efl'])} | "
                f"{_yes(row['as_written_tau_falls'])} | {_yes(row['agreement_falls'])} | "
                f"{_yes(row['strictly'])} | {row['n_reversals_between_rungs']} | "
                + " | ".join(
                    f"{sig[k]} ({abst[k]} with the abstainer)" for k in m["significance_readings"]
                )
                + " |"
            )
        w("")
    w(
        "Over every combination of the levels of the six choices, the monotone half alone, "
        "by set of arms and fee:\n"
    )
    w(
        "| Split | Arms | Fee | Combinations | tau falls | of them strictly | Agreement falls | "
        "of them strictly | Neither |"
    )
    w("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for split in names:
        for row in splits[split]["h5_monotone_over_every_combination"]["rows"]:
            w(
                f"| `{split}` | `{row['arms']}` | {row['fee_brl'] or 'none'} | "
                f"{row['n_scenarios']} | {row['as_written_tau_falls']} | "
                f"{row['as_written_tau_falls_strictly']} | {row['agreement_falls']} | "
                f"{row['agreement_falls_strictly']} | {row['neither']} |"
            )
    w("")
    w(
        "A combination can be counted under both signs when every tau of its ladder is equal. "
        "What an entry before the tag has to say for H5 to have one reading: the sign, weak "
        "or strict, the arms, the fee for an arm that abstains, the ladder, and the interval. "
        "This document says which of them change the reading on floor arms and settles none.\n"
    )

    w("## 4. The bootstrap behind a significant reversal\n")
    w(
        "The reversals are the ones the packet of D127 lists: a pair of the ten arms ordered "
        "one way under one registered profile and the other way under another, at the primary "
        "fee. D127 reads each with one seed. Here the same list is read with seeds "
        f"{boot['seeds'][0]} to {boot['seeds'][-1]} at {boot['resample_counts'][0]} resamples, "
        f"with {', '.join(str(n) for n in boot['resample_counts'][1:])} resamples at seed "
        f"{boot['scorer_seed']}, and once resampling items instead of clusters. The draws are "
        "the scorer's (`cluster_bootstrap_mean`); a test holds the interval equal to the "
        "scorer's.\n"
    )
    for split in names:
        b = splits[split]["bootstrap"]
        w(
            f"### `{split}` ({b['n_items']} items in {b['n_clusters']} clusters, {b['n_reversals']} reversals)\n"
        )
        w(
            "| Draws | Both intervals exclude zero | The change excludes zero | Both orders in "
            "95 of 100 resamples |"
        )
        w("|---|---:|---:|---:|")
        for label in b["settings"]:
            row = b["n_significant_by_setting"][label]
            w(
                f"| {label} | {row['both_exclude_zero']} | {row['change_excludes_zero']} | "
                f"{row['reversal_in_95_of_100_resamples']} |"
            )
        w("")
        every = b["at_least_one_in_every_setting"]
        w(
            f"At least one significant reversal under every setting: both intervals "
            f"{_yes(every['both_exclude_zero'])}, the change {_yes(every['change_excludes_zero'])}, "
            f"the share {_yes(every['reversal_in_95_of_100_resamples'])}. Reversals whose "
            f"reading by both intervals differs between two cluster settings: "
            f"{b['n_reversals_whose_reading_depends_on_the_draws']} of {b['n_reversals']}. "
            f"Read differently when items are resampled: "
            f"{b['n_reversals_read_differently_resampling_items']} of {b['n_reversals']}.\n"
        )
        moving = [
            r
            for r in b["reversals_whose_reading_moves"]
            if 0 < r["n_cluster_settings_in_which_both_exclude_zero"] < r["n_cluster_settings"]
        ]
        if moving:
            w(
                "| Pair | Profiles | Cluster settings in which both exclude zero | Nearer bound from zero, bps, lowest to highest |"
            )
            w("|---|---|---:|---|")
            for r in moving:
                w(
                    f"| `{r['pair'][0]}` / `{r['pair'][1]}` | `{r['rungs'][0]}`, "
                    f"`{r['rungs'][1]}` | {r['n_cluster_settings_in_which_both_exclude_zero']} "
                    f"of {r['n_cluster_settings']} | {r['nearer_bound_from_zero_bps_lowest']} "
                    f"to {r['nearer_bound_from_zero_bps_highest']} |"
                )
            w("")
    w(
        "The two intervals of a reversal are drawn from the same resamples, so they are not "
        "two independent tests; the third column counts resamples in which both orders hold "
        "together and is the only one of the three that reads that dependence. No count is "
        'adjusted for the number of pairs and rungs read: "at least one" among this many '
        "comparisons is not a test at the 5% level, and the draft does not say how many "
        "comparisons there are. Where the second column equals the number of reversals in "
        "every row, the reading by the change separates no reversal from another on these "
        "arms.\n"
    )

    w("## 5. Adopting a level, and taking it back\n")
    w(ad["what"] + "\n")
    fp = ad["fingerprints"]
    w(
        f"`{fp['file']}` is in the engine fingerprint of the gold manifest: "
        f"{_yes(fp['in_the_gold_engine_fingerprint'])}. In the files the RFB receipt hashes "
        f"({', '.join(f'`{f}`' for f in fp['rfb_receipt_files'])}): "
        f"{_yes(fp['in_the_rfb_receipt_fingerprint'])}. Generator or rule files that import "
        f"the loss module: "
        f"{', '.join(f'`{f}`' for f in fp['generator_or_rule_files_importing_the_loss_module']) or 'none'}. "
        f"{fp['says']}\n"
    )
    w(
        "| Choice | Level | Typed values of `src/contabench/eval/loss.py` (line: from, to) | "
        "Rows of `CONTRACTS.md` §4 (line) | Asymmetries of H5 (line "
        f"{ad['pre_registration']['h5_line']} of the draft) | Primary endpoint moves | "
        "Committed EFL means that move | Pairs of arms reversed, "
        + ", ".join(f"`{s}`" for s in names)
        + " |"
    )
    w("|---|---|---|---|---|---|---|---|")
    for row in ad["levels"]:
        typed = "; ".join(
            f"{e['line']}: `{e['field']}` {e['from']} to {e['to']}"
            for p in row["profiles"].values()
            for e in p["typed_values"]
        )
        contract = ", ".join(
            f"`{name}` ({p['contract_row']['line']})" for name, p in row["profiles"].items()
        )
        h5 = row["h5_asymmetries"]
        h5_text = "{" + ", ".join(h5["under_the_level"]) + "}" if h5["changes"] else "unchanged"
        figs = row["committed_efl_means_that_move"]
        fig_text = (
            ", ".join(f"{n} in `{f}`" for f, n in figs["by_file"].items()) if figs["n"] else "none"
        )
        rev = row["pairs_of_arms_reversed_under_the_moved_profile"]
        rev_text = ", ".join(str(sum(rev[s].values())) for s in names)
        w(
            f"| `{row['choice']}` | `{row['level']}` | {typed or 'none'} | {contract or 'none'} "
            f"| {h5_text} | {_yes(row['primary_endpoint_moves'])} | {fig_text} | {rev_text} |"
        )
    w("")
    w(
        "A typed value with more than two places (the manifest marks it) does not fit the "
        "two places `CONTRACTS.md` §4 prints, so adopting it also means saying how the row is "
        "rounded. The lines of the draft that state the asymmetry of `audit_strict` are "
        + ", ".join(str(r["line"]) for r in ad["pre_registration"]["lines_stating_an_asymmetry"])
        + "; the level that does not count the tax changes them as well as H5. Each moved "
        "figure is in the manifest with the committed value and the value under the level; "
        "the intervals, the design effect and the selective blocks of the same result blocks "
        "are not recomputed here.\n"
    )
    w(
        "Files of the tree that name each profile (the tests among them are the ones to read before a value moves; the list is of names, not of what changes):\n"
    )
    w("| Profile | Tests | Source | Scripts | Other |")
    w("|---|---:|---:|---:|---:|")
    for name, kinds in ad["files_naming_each_profile"].items():
        w(
            f"| `{name}` | {len(kinds['tests'])} | {len(kinds['source'])} | "
            f"{len(kinds['scripts'])} | {len(kinds['other'])} |"
        )
    w("")
    w("After a level that changes a typed value, in this order:\n")
    for n, row in enumerate(ad["commands"], start=1):
        w(f"{n}. `{row['command']}`: {row['rebuilds']}.")
    w("")
    w(
        "No RFB live comparison is owed for a change of `eval/loss.py` alone. The entry that "
        "adopts a level is the operator's: it names the level, its source and what would "
        "reverse it, and the gate `issue-31-loss-profiles` is signed by the operator, not "
        "by a script.\n"
    )
    w("Taking a level back:\n")
    rb = ad["rollback"]
    w(f"- **Before the tag:** {rb['before_the_tag']}.")
    w(f"- **After the tag:** {rb['after_the_tag']}.")
    w(f"- **After a model run:** {rb['after_a_model_run']}.")
    w(f"- **Not established here:** {rb['not_established_here']}.")
    w("")
    w("## Not measured\n")
    for line in m["not_measured"]:
        w(f"- {line}.")
    w("")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("command", choices=("build", "check"))
    args = parser.parse_args()
    manifest = build()
    wanted = {MANIFEST: render(manifest), DOC: document(manifest)}
    if args.command == "build":
        for path, text in wanted.items():
            path.write_text(text, encoding="utf-8")
            print(f"wrote {rel(path)}")
        return
    stale = [
        rel(path)
        for path, text in wanted.items()
        if not path.exists() or path.read_text(encoding="utf-8") != text
    ]
    if stale:
        raise SystemExit("stale: " + ", ".join(stale) + " (make loss-profile-deepening)")
    print("loss-profile-deepening: the manifest and the document are what the tree gives")


if __name__ == "__main__":
    main()
