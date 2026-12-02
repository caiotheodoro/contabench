"""Planted-effect checks of the selective-prediction readings: known truths in, shares out.

No model data and no benchmark item enters. Each cell simulates answers with a planted error
rate, error direction, confidence quality and abstention rate, and reads them through
`contabench.analysis.selective`. The output is a design calculation about the procedure, not a
result about any model (DECISIONS.md D044).

Simulation model: the cluster is the unit. Each of `N_CLUSTERS` clusters has `ITEMS_PER_CLUSTER`
items and its own error propensity, drawn from a Beta distribution with the planted mean and an
intraclass correlation of `ICC`. An item has a transaction value, log-uniform between
`VALUE_LOW_BRL` and `VALUE_HIGH_BRL`, and a gold tax of `TAX_RATE` of it. A wrong answer is off by
a uniform share of the gold between `ERROR_SHARE_LOW` and `ERROR_SHARE_HIGH`, below the gold with
the planted probability and above it otherwise. The stated confidence is, with the planted
probability `informative`, drawn above one half for a right answer and below it for a wrong one;
otherwise it is uniform on [0, 1] whatever the answer. With the planted probabilities the
confidence is left out, or the answer is a self-abstention. Every cell has its own random stream,
seeded from the cell's name, so one cell can be recomputed alone and gives the same bytes.

    python -m contabench.analysis.selective_planted --out data/manifests/selective_planted_effects.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
from collections.abc import Callable, Sequence
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from contabench.analysis.planted import cell_rng, draw, propensity
from contabench.analysis.selective import (
    ANSWERED,
    SELF_ABSTAINED,
    Policy,
    SelectiveRow,
    always_escalate,
    confidence_threshold,
    evaluate_policy,
    hindsight_policy,
    never_escalate,
    risk_coverage,
    sign_decomposition,
)
from contabench.eval.loss import FISCAL_PROFILES
from contabench.schema import FiscalCostProfile

SEED = 11
REPS = 1000
ICC = 0.3
N_CLUSTERS = 72
ITEMS_PER_CLUSTER = 5
TAX_RATE = Decimal("0.10")
VALUE_LOW_BRL = 1_000
VALUE_HIGH_BRL = 1_000_000
ERROR_SHARE_LOW = 0.05
ERROR_SHARE_HIGH = 1.0
THRESHOLD = 0.5
PROFILE = "audit_strict"
CPA_COST_BRL = Decimal("150.00")
CENT = Decimal("0.01")


def simulate_rows(
    rng: random.Random,
    error_rate: float,
    under_share: float,
    informative: float,
    missing_confidence: float = 0.0,
    self_abstain: float = 0.0,
) -> list[SelectiveRow]:
    rows: list[SelectiveRow] = []
    log_low, log_high = math.log(VALUE_LOW_BRL), math.log(VALUE_HIGH_BRL)
    for c in range(N_CLUSTERS):
        p_err = propensity(rng, error_rate)
        for i in range(ITEMS_PER_CLUSTER):
            value = Decimal(str(round(math.exp(rng.uniform(log_low, log_high)), 2))).quantize(CENT)
            truth = (value * TAX_RATE).quantize(CENT)
            wrong = draw(rng, 1, p_err) == 1
            share = rng.uniform(ERROR_SHARE_LOW, ERROR_SHARE_HIGH)
            below = rng.random() < under_share
            follows = rng.random() < informative
            half = rng.uniform(0.0, 0.5)
            flat = rng.random()
            drop_conf = rng.random() < missing_confidence
            abstains = rng.random() < self_abstain
            error = Decimal("0.00")
            if wrong:
                size = max(CENT, (truth * Decimal(str(round(share, 6)))).quantize(CENT))
                error = -size if below else size
            confidence = (half if wrong else 0.5 + half) if follows else flat
            rows.append(
                SelectiveRow(
                    task_id=f"C{c:03d}-{i}",
                    cluster_id=f"C{c:03d}",
                    family="planted",
                    value_brl=value,
                    truth_brl=truth,
                    state=SELF_ABSTAINED if abstains else ANSWERED,
                    signed_error_brl=None if abstains else error,
                    confidence=None if (abstains or drop_conf) else round(confidence, 6),
                )
            )
    return rows


def _share(count: int, reps: int) -> float:
    return round(count / reps, 4)


def nev_cell(
    rng: random.Random,
    reps: int,
    make_policy: Callable[[FiscalCostProfile], Policy],
    error_rate: float,
    informative: float,
    missing_confidence: float = 0.0,
    self_abstain: float = 0.0,
) -> dict[str, Any]:
    """How often the NEV reads above zero, as a point value and by the test."""
    profile = FISCAL_PROFILES[PROFILE]
    policy = make_policy(profile)
    point_low = point_high = tested = identified = 0
    review = Fraction(0)
    for _ in range(reps):
        rows = simulate_rows(rng, error_rate, 0.5, informative, missing_confidence, self_abstain)
        result = evaluate_policy(rows, policy, profile, CPA_COST_BRL)
        point_low += result["exact"]["nev_low"] > 0
        point_high += result["exact"]["nev_high"] > 0
        tested += bool(result["nev_positive"]["nev_above_zero"])
        identified += bool(result["nev_identified"])
        review += Fraction(result["n_reviewed"], result["n_items"])
    return {
        "nev_low_point_above_zero": _share(point_low, reps),
        "nev_high_point_above_zero": _share(point_high, reps),
        "nev_test_above_zero": _share(tested, reps),
        "nev_identified": _share(identified, reps),
        "mean_review_rate": round(float(review / reps), 4),
    }


def sign_cell(rng: random.Random, reps: int, under_share: float) -> dict[str, Any]:
    """Planted share of wrong answers below the gold against the share the reading recovers."""
    under = wrong = 0
    ratio = Fraction(0)
    used = 0
    strict, flat = FISCAL_PROFILES["audit_strict"], FISCAL_PROFILES["symmetric_l1"]
    for _ in range(reps):
        signs = sign_decomposition(simulate_rows(rng, 0.3, under_share, 0.0))
        under += signs["n_under"]
        wrong += signs["n_under"] + signs["n_over"]
        u, o = Fraction(signs["exact"]["under_brl"]), Fraction(signs["exact"]["over_brl"])
        if u + o > 0:
            used += 1
            ratio += (Fraction(strict.c_under) * u + Fraction(strict.c_over) * o) / (
                Fraction(flat.c_under) * u + Fraction(flat.c_over) * o
            )
    return {
        "under_share_of_wrong_answers": round(under / wrong, 4) if wrong else None,
        "mean_audit_strict_over_symmetric_loss": round(float(ratio / used), 4) if used else None,
    }


def aurc_cell(rng: random.Random, reps: int, informative: float) -> dict[str, Any]:
    """How often the area under the risk-coverage curve is below the no-information area."""
    profile = FISCAL_PROFILES[PROFILE]
    below = 0
    excess = Fraction(0)
    for _ in range(reps):
        exact = risk_coverage(simulate_rows(rng, 0.3, 0.5, informative), profile)["exact"]
        below += exact["aurc"] < exact["random_aurc"]
        span = exact["random_aurc"] - exact["oracle_aurc"]
        if span > 0:
            excess += (exact["aurc"] - exact["oracle_aurc"]) / span
    return {
        "aurc_below_random": _share(below, reps),
        "mean_excess_over_oracle_as_share_of_random_gap": round(float(excess / reps), 4),
    }


def cells() -> dict[str, Callable[[random.Random, int], dict[str, Any]]]:
    """Every cell of the artifact by name. Order is the order of the file."""
    out: dict[str, Callable[[random.Random, int], dict[str, Any]]] = {}
    degenerate: dict[str, Callable[[FiscalCostProfile], Policy]] = {
        "never_abstain": lambda profile: never_escalate,
        "always_abstain": lambda profile: always_escalate,
    }
    for name, make in degenerate.items():
        for error_rate in (0.05, 0.3):
            out[f"nev|{name}|error_rate={error_rate}"] = (
                lambda rng, reps, make=make, error_rate=error_rate: nev_cell(
                    rng, reps, make, error_rate, 1.0
                )
            )
    for error_rate in (0.05, 0.3):
        for informative in (0.0, 0.5, 1.0):
            out[f"nev|threshold|error_rate={error_rate}|informative={informative}"] = (
                lambda rng, reps, error_rate=error_rate, informative=informative: nev_cell(
                    rng,
                    reps,
                    lambda profile: confidence_threshold(THRESHOLD),
                    error_rate,
                    informative,
                )
            )
    for error_rate in (0.05, 0.3):
        out[f"nev|hindsight|error_rate={error_rate}"] = lambda rng, reps, error_rate=error_rate: (
            nev_cell(rng, reps, lambda p: hindsight_policy(p, CPA_COST_BRL), error_rate, 0.0)
        )
    for missing in (0.3, 1.0):
        out[f"nev|threshold|error_rate=0.3|informative=1.0|missing_confidence={missing}"] = (
            lambda rng, reps, missing=missing: nev_cell(
                rng, reps, lambda profile: confidence_threshold(THRESHOLD), 0.3, 1.0, missing
            )
        )
    for abstain in (0.1, 0.5):
        out[f"nev|threshold|error_rate=0.3|informative=1.0|self_abstain={abstain}"] = (
            lambda rng, reps, abstain=abstain: nev_cell(
                rng, reps, lambda profile: confidence_threshold(THRESHOLD), 0.3, 1.0, 0.0, abstain
            )
        )
    for under_share in (0.0, 0.25, 0.5, 0.75, 1.0):
        out[f"sign|under_share={under_share}"] = lambda rng, reps, under_share=under_share: (
            sign_cell(rng, reps, under_share)
        )
    for informative in (0.0, 0.5, 1.0):
        out[f"aurc|informative={informative}"] = lambda rng, reps, informative=informative: (
            aurc_cell(rng, reps, informative)
        )
    return out


def run_cell(key: str, seed: int = SEED, reps: int = REPS) -> dict[str, Any]:
    return cells()[key](cell_rng(seed, key), reps)


def build(seed: int = SEED, reps: int = REPS) -> dict[str, Any]:
    profile = FISCAL_PROFILES[PROFILE]
    return {
        "what": "planted-effect operating shares of the selective-prediction readings; "
        "no model data, no benchmark item",
        "seed": seed,
        "reps": reps,
        "model": {
            "icc": ICC,
            "n_clusters": N_CLUSTERS,
            "items_per_cluster": ITEMS_PER_CLUSTER,
            "tax_rate": str(TAX_RATE),
            "value_brl_log_uniform": [VALUE_LOW_BRL, VALUE_HIGH_BRL],
            "error_share_of_gold_uniform": [ERROR_SHARE_LOW, ERROR_SHARE_HIGH],
            "threshold": THRESHOLD,
            "profile": PROFILE,
            "c_under": str(profile.c_under),
            "c_over": str(profile.c_over),
            "cpa_cost_brl": str(CPA_COST_BRL),
            "alpha": 0.05,
            "under_share_in_nev_and_aurc_cells": 0.5,
            "error_rate_in_sign_and_aurc_cells": 0.3,
        },
        "cells": {key: run_cell(key, seed, reps) for key in cells()},
    }


def dumps(artifact: dict[str, Any]) -> str:
    return json.dumps(artifact, indent=2, ensure_ascii=False) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--reps", type=int, default=REPS)
    args = parser.parse_args(argv)
    args.out.write_text(dumps(build(args.seed, args.reps)), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
