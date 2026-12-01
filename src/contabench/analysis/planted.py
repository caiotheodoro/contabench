"""Planted-effect checks of the decision function: known truths in, operating shares out.

No model data enters. Each cell plants a true rate, difference or removal, simulates trajectories
and reads them through the functions in `contabench.analysis.confirmatory`. The output is a design
calculation about the procedure, not a result about any model.

Simulation model (the one the roadmap notes used, rebuilt here from its description): the
trajectory is the unit; each has 9 answers at the scored dates (3 dates x 3 repeats) and 3 answers
at 2025; a trajectory's propensity is drawn from a Beta distribution with the planted mean and an
intraclass correlation of 0.3, independently across trajectories; answers are independent given
the propensity. Every cell has its own random stream, seeded from the cell's name, so one cell can
be recomputed alone and gives the same bytes.

    python -m contabench.analysis.planted --out data/manifests/confirmatory_planted_effects.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from collections.abc import Callable, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

from contabench.analysis.confirmatory import (
    CLOSED_BOOK,
    DATE_CONTROL,
    STATUTE_TEXT,
    WORDING_ABLATIONS,
    Outcome,
    TrajectoryValue,
    cluster_t_interval,
    decide_from_trajectories,
    procedure_sha256,
)

SEED = 11
REPS = 1000
ICC = 0.3
N_SCORED = 9
N_2025 = 3
N_CELLS = 36
STAGE_1 = 72
EXTENDED = 144
STATUTE_BASE = 0.01
CONTROL_REMOVAL_PLANTED = 0.9

K1_FIRED = {
    Outcome.K1_FIRED_STATUTE_AT_CEILING.value,
    Outcome.K1_FIRED_STATUTE_NOT_AT_CEILING.value,
}


def cell_rng(seed: int, key: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}|{key}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def propensity(rng: random.Random, mean: float) -> float:
    if mean <= 0.0:
        return 0.0
    if mean >= 1.0:
        return 1.0
    return rng.betavariate(mean * (1 - ICC) / ICC, (1 - mean) * (1 - ICC) / ICC)


def draw(rng: random.Random, n: int, p: float) -> int:
    if p <= 0.0:
        return 0
    if p >= 1.0:
        return n
    return rng.binomialvariate(n, p)


def trajectory(
    rng: random.Random, index: int, p_stale: float, p_anticipation: float
) -> TrajectoryValue:
    return TrajectoryValue(
        trajectory_id=f"T{index:04d}",
        cell_id=f"cell{index % N_CELLS:02d}",
        stale=Fraction(draw(rng, N_SCORED, p_stale), N_SCORED),
        anticipation=Fraction(draw(rng, N_2025, p_anticipation), N_2025),
    )


def _shares(counter: Counter[str], reps: int) -> dict[str, float]:
    return {key: round(counter[key] / reps, 4) for key in sorted(counter)}


def coverage_closed_book_rate(rng: random.Random, reps: int, n: int, rate: float) -> dict[str, Any]:
    """Share of intervals on the closed-book stale rate alone that contain the planted rate."""
    covered = 0
    for _ in range(reps):
        values = [Fraction(draw(rng, N_SCORED, propensity(rng, rate)), N_SCORED) for _ in range(n)]
        interval = cluster_t_interval(values)
        covered += interval.low <= rate <= interval.high
    return {"coverage": round(covered / reps, 4)}


def coverage_paired_difference(
    rng: random.Random, reps: int, n: int, delta: float
) -> dict[str, Any]:
    """Coverage of the interval on closed-book minus statute text, and how often it excludes 0."""
    covered = excludes_zero = 0
    for _ in range(reps):
        diffs = []
        for _ in range(n):
            closed = draw(rng, N_SCORED, propensity(rng, STATUTE_BASE + delta))
            statute = draw(rng, N_SCORED, propensity(rng, STATUTE_BASE))
            diffs.append(Fraction(closed - statute, N_SCORED))
        interval = cluster_t_interval(diffs)
        covered += interval.low <= delta <= interval.high
        excludes_zero += interval.low > 0
    return {
        "coverage": round(covered / reps, 4),
        "lower_bound_above_zero": round(excludes_zero / reps, 4),
    }


def _model(
    rng: random.Random,
    n: int,
    rate: float,
    anticipation_equals_stale: bool = False,
    removal: float | None = None,
) -> dict[str, list[TrajectoryValue]]:
    props = [propensity(rng, rate) for _ in range(n)]
    table = {
        CLOSED_BOOK: [
            trajectory(rng, i, p, p if anticipation_equals_stale else 0.0)
            for i, p in enumerate(props)
        ],
        STATUTE_TEXT: [trajectory(rng, i, 0.0, 0.0) for i in range(n)],
    }
    if removal is not None:
        for condition in WORDING_ABLATIONS:
            table[condition] = [
                trajectory(rng, i, p * (1 - removal), 0.0) for i, p in enumerate(props)
            ]
        table[DATE_CONTROL] = [
            trajectory(rng, i, p * (1 - CONTROL_REMOVAL_PLANTED), 0.0) for i, p in enumerate(props)
        ]
    return table


def k1_two_models(rng: random.Random, reps: int, rate: float) -> dict[str, Any]:
    """Two frontier models at the same planted closed-book rate; one extension from 72 to 144."""
    final: Counter[str] = Counter()
    decided_at_stage_1 = 0
    for _ in range(reps):
        full = {name: _model(rng, EXTENDED, rate) for name in ("m1", "m2")}
        first = {m: {c: v[:STAGE_1] for c, v in t.items()} for m, t in full.items()}
        outcome = decide_from_trajectories(first, ["m1", "m2"], extension_used=False)["outcome"]
        if outcome == Outcome.K1_EXTEND.value:
            outcome = decide_from_trajectories(full, ["m1", "m2"], extension_used=True)["outcome"]
        else:
            decided_at_stage_1 += 1
        if outcome in K1_FIRED:
            final["k1_fired_on_evidence"] += 1
        elif outcome == Outcome.K1_FIRED_BY_DEFAULT.value:
            final["k1_fired_by_default"] += 1
        else:
            final["k1_passed"] += 1
    return {"decided_at_stage_1": round(decided_at_stage_1 / reps, 4), **_shares(final, reps)}


def outcomes_one_model(
    rng: random.Random,
    reps: int,
    rate: float,
    anticipation_equals_stale: bool = False,
    removal: float | None = None,
) -> dict[str, Any]:
    """Outcome shares for one frontier model at 72 trajectories, extension not used."""
    final: Counter[str] = Counter()
    for _ in range(reps):
        table = {"m1": _model(rng, STAGE_1, rate, anticipation_equals_stale, removal)}
        final[decide_from_trajectories(table, ["m1"], extension_used=False)["outcome"]] += 1
    return _shares(final, reps)


def cells() -> dict[str, Callable[[random.Random, int], dict[str, Any]]]:
    """Every cell of the artifact by name. Order is the order of the file."""
    out: dict[str, Callable[[random.Random, int], dict[str, Any]]] = {}
    for n in (STAGE_1, EXTENDED):
        for rate in (0.02, 0.05, 0.10):
            out[f"coverage|closed_book_rate|n={n}|rate={rate}"] = lambda rng, reps, n=n, rate=rate: (
                coverage_closed_book_rate(rng, reps, n, rate)
            )
        for delta in (0.0, 0.05, 0.10):
            out[f"coverage|closed_minus_statute|n={n}|delta={delta}"] = (
                lambda rng, reps, n=n, delta=delta: coverage_paired_difference(rng, reps, n, delta)
            )
    for rate in (0.0, 0.02, 0.05, 0.10, 0.15):
        out[f"k1|two_models|n={STAGE_1}->{EXTENDED}|rate={rate}"] = lambda rng, reps, rate=rate: (
            k1_two_models(rng, reps, rate)
        )
    for rate in (0.15, 0.50):
        out[f"direction|adds_every_listed_tax|n={STAGE_1}|rate={rate}"] = (
            lambda rng, reps, rate=rate: outcomes_one_model(
                rng, reps, rate, anticipation_equals_stale=True
            )
        )
    for rate in (0.20, 0.60):
        for removal in (0.0, 0.5, 0.8):
            out[f"k2|one_model|n={STAGE_1}|rate={rate}|wording_removal={removal}"] = (
                lambda rng, reps, rate=rate, removal=removal: outcomes_one_model(
                    rng, reps, rate, removal=removal
                )
            )
    return out


def run_cell(key: str, seed: int = SEED, reps: int = REPS) -> dict[str, Any]:
    return cells()[key](cell_rng(seed, key), reps)


def build(seed: int = SEED, reps: int = REPS) -> dict[str, Any]:
    return {
        "what": "planted-effect operating characteristics of the decision function; no model data",
        "procedure_sha256": procedure_sha256(),
        "seed": seed,
        "reps": reps,
        "model": {
            "icc": ICC,
            "answers_per_trajectory_scored_dates": N_SCORED,
            "answers_per_trajectory_2025": N_2025,
            "statute_text_base_rate": STATUTE_BASE,
            "planted_date_control_removal": CONTROL_REMOVAL_PLANTED,
            "heterogeneity": "independent trajectories",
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
