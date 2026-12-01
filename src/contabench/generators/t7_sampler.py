"""Balanced T7 sample: k treated trajectories in each fact-pattern cell, plus non-zero controls.

The sample is a deterministic function of (split, seed, draw size, k, number of controls). It
uses no random number of its own: within a cell or a control stratum it keeps generation order,
so the sample at k = 2 is contained in the sample at k = 4. It never returns a short cell: if the
draw cannot supply k trajectories somewhere, it raises (DECISIONS D034).
"""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from contabench.generators.suite import SCHEDULES, SPLIT_SEEDS, generate_full_split
from contabench.schema import TaskInstance, TemporalTrajectory
from contabench.t7_design import (
    ERA_HELD_WINDOW_ORDER,
    ERA_HELD_WINDOWS,
    N_T7_CELLS,
    T7Cell,
    era_held_window,
    t7_cell,
)

DRAW_N_PER_FAMILY = 800
STAGE1_K_PER_CELL = 2
EXTENSION_K_PER_CELL = 4
STAGE_N_ERA_HELD_NULL = 25

SAMPLER_SPLITS = ("dev", "val_cal")

ALL_T7_CELLS: tuple[T7Cell, ...] = tuple(
    (op, regime, red, sched.schedule_id)
    for op in ("goods", "service")
    for regime in ("lucro_real", "lucro_presumido")
    for red in ("0.00", "0.30", "0.60")
    for sched in SCHEDULES
)
assert len(ALL_T7_CELLS) == N_T7_CELLS

NullStratum = tuple[str, str, str]  # (window, operation kind, regime)
ALL_NULL_STRATA: tuple[NullStratum, ...] = tuple(
    (window, op, regime)
    for window in ERA_HELD_WINDOW_ORDER
    for op in ("goods", "service")
    for regime in ("lucro_real", "lucro_presumido")
)


def cell_label(cell: tuple[str, ...]) -> str:
    return "|".join(cell)


@dataclass(frozen=True)
class T7BalancedSample:
    split: str
    seed: int
    n_per_family: int
    k_per_cell: int
    treated: list[TemporalTrajectory]
    era_held_nulls: list[TemporalTrajectory]
    export_nulls: list[TemporalTrajectory] = field(default_factory=list)

    @property
    def trajectories(self) -> list[TemporalTrajectory]:
        return [*self.treated, *self.era_held_nulls, *self.export_nulls]

    @property
    def items(self) -> list[TaskInstance]:
        return [it for tr in self.trajectories for it in tr.items]

    def manifest(self) -> dict:
        """Counts and hashes only: no prompt, fact or gold leaves through the manifest."""
        ids = [tr.trajectory_id for tr in self.trajectories]
        items = self.items
        null_strata = Counter(_null_stratum(tr) for tr in self.era_held_nulls)
        return {
            "split": self.split,
            "seed": self.seed,
            "n_per_family": self.n_per_family,
            "k_per_cell": self.k_per_cell,
            "n_treated": len(self.treated),
            "n_cells": len({t7_cell(tr) for tr in self.treated}),
            "n_era_held_null": len(self.era_held_nulls),
            "era_held_null_by_window": {
                w: sum(1 for tr in self.era_held_nulls if era_held_window(tr) == w)
                for w in ERA_HELD_WINDOW_ORDER
            },
            "era_held_null_min_per_stratum": min(
                (null_strata.get(s, 0) for s in ALL_NULL_STRATA), default=0
            ),
            "era_held_null_max_per_stratum": max(
                (null_strata.get(s, 0) for s in ALL_NULL_STRATA), default=0
            ),
            "n_export_null": len(self.export_nulls),
            "n_trajectories": len(ids),
            "n_items": len(items),
            "trajectory_ids_sha256": hashlib.sha256("\n".join(ids).encode("utf-8")).hexdigest(),
            "items_sha256": hashlib.sha256(
                "\n".join(it.model_dump_json() for it in items).encode("utf-8")
            ).hexdigest(),
        }


def _null_stratum(traj: TemporalTrajectory) -> NullStratum:
    window = era_held_window(traj)
    if window is None:
        raise ValueError(f"{traj.trajectory_id} is not an era-held control")
    facts = traj.items[0].facts
    return (window, str(facts["operation_kind"]), str(facts["regime"]))


def treated_by_cell(
    trajectories: list[TemporalTrajectory],
) -> dict[T7Cell, list[TemporalTrajectory]]:
    """Treated trajectories per cell, in generation order; every one of the 36 cells is a key."""
    by_cell: dict[T7Cell, list[TemporalTrajectory]] = {cell: [] for cell in ALL_T7_CELLS}
    for tr in trajectories:
        if not tr.is_null_flip_control:
            by_cell[t7_cell(tr)].append(tr)
    return by_cell


def era_held_by_stratum(
    trajectories: list[TemporalTrajectory],
) -> dict[NullStratum, list[TemporalTrajectory]]:
    by_stratum: dict[NullStratum, list[TemporalTrajectory]] = {s: [] for s in ALL_NULL_STRATA}
    for tr in trajectories:
        if era_held_window(tr) is not None:
            by_stratum[_null_stratum(tr)].append(tr)
    return by_stratum


def select_balanced(
    trajectories: list[TemporalTrajectory],
    k_per_cell: int,
    n_era_held_null: int,
    n_export_null: int = 0,
) -> tuple[list[TemporalTrajectory], list[TemporalTrajectory], list[TemporalTrajectory]]:
    """Pick from an already generated draw. Raises if any cell or the control pool is short."""
    if k_per_cell < 1 or n_era_held_null < 0 or n_export_null < 0:
        raise ValueError("k_per_cell must be at least 1 and control counts non-negative")
    by_cell = treated_by_cell(trajectories)
    short = {cell_label(c): len(v) for c, v in by_cell.items() if len(v) < k_per_cell}
    if short:
        raise ValueError(
            f"draw cannot give {k_per_cell} treated trajectories in every cell; short cells: "
            f"{short}"
        )
    treated = [tr for cell in ALL_T7_CELLS for tr in by_cell[cell][:k_per_cell]]

    # Round-robin over (window, operation kind, regime) in a fixed order: after each full round
    # every stratum holds the same number of controls, and a smaller sample is a prefix of a
    # larger one.
    by_stratum = era_held_by_stratum(trajectories)
    nulls: list[TemporalTrajectory] = []
    depth = 0
    while len(nulls) < n_era_held_null:
        took = False
        for stratum in ALL_NULL_STRATA:
            if len(nulls) == n_era_held_null:
                break
            pool = by_stratum[stratum]
            if depth < len(pool):
                nulls.append(pool[depth])
                took = True
        if not took:
            raise ValueError(
                f"draw holds {len(nulls)} era-held controls; {n_era_held_null} were asked for"
            )
        depth += 1

    exports = [tr for tr in trajectories if tr.is_null_flip_control and era_held_window(tr) is None]
    if len(exports) < n_export_null:
        raise ValueError(f"draw holds {len(exports)} export controls; {n_export_null} asked for")
    return treated, nulls, exports[:n_export_null]


def balanced_t7_sample(
    split: Literal["dev", "val_cal"],
    k_per_cell: int = STAGE1_K_PER_CELL,
    n_era_held_null: int = STAGE_N_ERA_HELD_NULL,
    n_export_null: int = 0,
    n_per_family: int = DRAW_N_PER_FAMILY,
    seed: int | None = None,
) -> T7BalancedSample:
    """Balanced T7 sample from a draw of `n_per_family` items per family.

    `test_frozen` is refused: no sampling design for the confirmatory split is registered, and
    choosing one here would be a decision about that split taken outside the registration.
    """
    if split not in SAMPLER_SPLITS:
        raise ValueError(
            f"balanced T7 sampling is defined for {SAMPLER_SPLITS} only; got {split!r}"
        )
    _, trajectories = generate_full_split(split=split, seed=seed, n_per_family=n_per_family)
    treated, nulls, exports = select_balanced(
        trajectories, k_per_cell, n_era_held_null, n_export_null
    )
    return T7BalancedSample(
        split=split,
        seed=SPLIT_SEEDS[split] if seed is None else seed,
        n_per_family=n_per_family,
        k_per_cell=k_per_cell,
        treated=treated,
        era_held_nulls=nulls,
        export_nulls=exports,
    )


def draw_profile(split: Literal["dev", "val_cal"], n_per_family: int) -> dict:
    """How well a draw of this size fills the 36 cells and the control strata."""
    if split not in SAMPLER_SPLITS:
        raise ValueError(f"draw profiles are defined for {SAMPLER_SPLITS} only; got {split!r}")
    _, trajectories = generate_full_split(split=split, n_per_family=n_per_family)
    per_cell = [len(v) for v in treated_by_cell(trajectories).values()]
    per_stratum = [len(v) for v in era_held_by_stratum(trajectories).values()]
    era_held = [tr for tr in trajectories if era_held_window(tr) is not None]
    golds = [it.ground_truth["primary_tax_brl"] for tr in era_held for it in tr.items]
    return {
        "n_per_family": n_per_family,
        "n_trajectories": len(trajectories),
        "n_treated": sum(per_cell),
        "n_export_null": len(trajectories) - sum(per_cell) - len(era_held),
        "n_era_held_null": len(era_held),
        "cells_present": sum(1 for n in per_cell if n > 0),
        "min_treated_per_cell": min(per_cell),
        "max_treated_per_cell": max(per_cell),
        "cells_with_at_least_2": sum(1 for n in per_cell if n >= STAGE1_K_PER_CELL),
        "cells_with_at_least_4": sum(1 for n in per_cell if n >= EXTENSION_K_PER_CELL),
        "max_cell_share_of_treated": str(
            (Decimal(max(per_cell)) / Decimal(sum(per_cell))).quantize(Decimal("0.0001"))
        ),
        "min_era_held_null_per_stratum": min(per_stratum),
        "era_held_null_items_with_zero_gold": sum(1 for g in golds if Decimal(str(g)) == 0),
    }


def build_design_manifest(
    draw_sizes: tuple[int, ...] = (100, 400, 600, DRAW_N_PER_FAMILY),
) -> dict:
    """Everything a document may quote about the balanced design, for `dev` and `val_cal`."""
    out: dict = {
        "schema_version": "1.0.0",
        "decision": "D034",
        "n_cells": N_T7_CELLS,
        "draw_n_per_family": DRAW_N_PER_FAMILY,
        "era_held_windows": {
            w: [d.isoformat() for d in dates] for w, dates in ERA_HELD_WINDOWS.items()
        },
        "splits": {},
    }
    for split in SAMPLER_SPLITS:
        entry: dict = {"draws": {}, "samples": {}}
        for n in draw_sizes:
            entry["draws"][str(n)] = draw_profile(split, n)  # type: ignore[arg-type]
        stages = {
            "stage1": STAGE1_K_PER_CELL,
            "extension": EXTENSION_K_PER_CELL,
        }
        ids: dict[str, set[str]] = {}
        for name, k in stages.items():
            try:
                sample = balanced_t7_sample(split, k_per_cell=k)  # type: ignore[arg-type]
            except ValueError as exc:
                entry["samples"][name] = {"available": False, "reason": str(exc)}
                continue
            entry["samples"][name] = {"available": True, **sample.manifest()}
            ids[name] = {tr.trajectory_id for tr in sample.trajectories}
        entry["stage1_contained_in_extension"] = (
            ids["stage1"] <= ids["extension"] if len(ids) == 2 else None
        )
        out["splits"][split] = entry
    return out
