"""Seeded item subsets of `dev` and `val_cal` (DECISIONS D052).

Every pilot run scored the same first 10 items per family (`ISSUES.md` issue 10), so nothing in
the tree says how much a number moves when the items change. This module defines the subsets a
later run may use instead, and the population they are drawn from.

Population: the split as `generate_full_split(split, n_per_family=100)` returns it, the size
`data/manifests/gold_hashes.json` hashes. The sampling unit is the item in T1–T6 and the
trajectory (five items) in T7.

Subsets:

- `first10` is the pilot subset, kept under a name: the first `k` units of every family.
- `r1` .. `rN` are replicates drawn from the units `first10` does not hold. Per family the pool
  is ordered by stratum (the `as_of` year in T1–T6, the trajectory kind in T7), each stratum
  shuffled by a generator seeded from the design seed, the split and the family. Replicate `j`
  takes every `step`-th unit starting at offset `j - 1`, with `step = len(pool) // k`. So the
  replicates of a family are pairwise disjoint, disjoint from `first10`, hold exactly `k` units
  each, and follow the strata of the pool as closely as a systematic sample can.

The selection reads `task_id`, `family`, `as_of`, `subtask` and trajectory membership only. It
never reads a fact, a prompt or a gold value, and it has no dependence on any model output.

`test_frozen` is refused. No subset of the confirmatory split is registered, and choosing one
here would be a decision about that split taken outside the registration.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Sequence
from dataclasses import dataclass

from contabench.generators.suite import SPLIT_SEEDS, generate_full_split
from contabench.schema import TaskInstance, TemporalTrajectory
from contabench.t7_design import ERA_HELD_NULL_PREFIX

SUBSET_SPLITS: tuple[str, ...] = ("dev", "val_cal")
POPULATION_N_PER_FAMILY = 100
SUBSET_K = 10
N_REPLICATES = 5
DESIGN_SEED = 20261202
DESIGN_VERSION = "item-subsets-v1"
PILOT_SUBSET_ID = "first10"
REPLICATE_IDS: tuple[str, ...] = tuple(f"r{j}" for j in range(1, N_REPLICATES + 1))
SUBSET_IDS: tuple[str, ...] = (PILOT_SUBSET_ID, *REPLICATE_IDS)
T7_FAMILY = "T7_temporal_trajectories"


class SubsetError(ValueError):
    """The request names a split, subset or population this design does not define."""


@dataclass(frozen=True)
class Unit:
    """One sampling unit: an item (T1–T6) or a trajectory (T7)."""

    unit_id: str
    family: str
    stratum: str
    task_ids: tuple[str, ...]


@dataclass(frozen=True)
class ItemSubset:
    split: str
    subset_id: str
    units: tuple[Unit, ...]
    items: tuple[TaskInstance, ...]
    trajectories: tuple[TemporalTrajectory, ...]

    @property
    def task_ids(self) -> list[str]:
        return [it.task_id for it in self.items]

    def task_ids_sha256(self) -> str:
        return hashlib.sha256("\n".join(self.task_ids).encode("utf-8")).hexdigest()

    def items_sha256(self) -> str:
        return hashlib.sha256(
            "\n".join(it.model_dump_json() for it in self.items).encode("utf-8")
        ).hexdigest()


def _require_split(split: str) -> None:
    if split not in SUBSET_SPLITS:
        raise SubsetError(f"item subsets are defined for {SUBSET_SPLITS} only; got {split!r}")


def trajectory_kind(traj: TemporalTrajectory) -> str:
    """`treated`, `export_null` or `era_held_null_<window>`."""
    if not traj.is_null_flip_control:
        return "treated"
    subtask = traj.items[0].subtask
    return subtask if subtask.startswith(ERA_HELD_NULL_PREFIX) else "export_null"


def population_units(
    items: Sequence[TaskInstance], trajectories: Sequence[TemporalTrajectory]
) -> dict[str, list[Unit]]:
    """Sampling units per family, in generation order."""
    by_family: dict[str, list[Unit]] = {}
    for it in items:
        if it.family == T7_FAMILY:
            continue
        by_family.setdefault(it.family, []).append(
            Unit(it.task_id, it.family, str(it.as_of.year), (it.task_id,))
        )
    in_trajectory: set[str] = set()
    for tr in trajectories:
        ids = tuple(it.task_id for it in tr.items)
        in_trajectory.update(ids)
        by_family.setdefault(T7_FAMILY, []).append(
            Unit(tr.trajectory_id, T7_FAMILY, trajectory_kind(tr), ids)
        )
    loose = [
        it.task_id for it in items if it.family == T7_FAMILY and it.task_id not in in_trajectory
    ]
    if loose:
        raise SubsetError(f"T7 items outside every trajectory: {loose[:3]}")
    return dict(sorted(by_family.items()))


def _stratum_rng(split: str, family: str, stratum: str, design_seed: int) -> random.Random:
    # A string seed is hashed with SHA-512 by `random.Random`, so the stream does not depend on
    # PYTHONHASHSEED or on the platform.
    return random.Random(f"{DESIGN_VERSION}:{design_seed}:{split}:{family}:{stratum}")


def replicate_pool(
    units: Sequence[Unit], split: str, k: int = SUBSET_K, design_seed: int = DESIGN_SEED
) -> list[Unit]:
    """Units of one family outside `first10`, ordered by stratum and shuffled within it."""
    rest = list(units[k:])
    ordered: list[Unit] = []
    for stratum in sorted({u.stratum for u in rest}):
        members = [u for u in rest if u.stratum == stratum]
        _stratum_rng(split, members[0].family, stratum, design_seed).shuffle(members)
        ordered.extend(members)
    return ordered


def select_units(
    units: Sequence[Unit],
    split: str,
    subset_id: str,
    k: int = SUBSET_K,
    n_replicates: int = N_REPLICATES,
    design_seed: int = DESIGN_SEED,
) -> list[Unit]:
    """The units of one family that `subset_id` holds, in generation order. Never short."""
    _require_split(split)
    if k < 1 or n_replicates < 1:
        raise SubsetError("k and n_replicates must be at least 1")
    if subset_id == PILOT_SUBSET_ID:
        if len(units) < k:
            raise SubsetError(f"family holds {len(units)} units; {k} were asked for")
        return list(units[:k])
    valid = [f"r{j}" for j in range(1, n_replicates + 1)]
    if subset_id not in valid:
        raise SubsetError(f"unknown subset {subset_id!r}; defined: {[PILOT_SUBSET_ID, *valid]}")
    pool = replicate_pool(units, split, k, design_seed)
    step = len(pool) // k
    if step < n_replicates:
        raise SubsetError(
            f"{len(pool)} units outside {PILOT_SUBSET_ID} cannot give {n_replicates} disjoint "
            f"replicates of {k}"
        )
    offset = valid.index(subset_id)
    chosen = {pool[offset + step * i].unit_id for i in range(k)}
    return [u for u in units if u.unit_id in chosen]


def select_subset(
    items: Sequence[TaskInstance],
    trajectories: Sequence[TemporalTrajectory],
    split: str,
    subset_id: str,
    k: int = SUBSET_K,
    n_replicates: int = N_REPLICATES,
    design_seed: int = DESIGN_SEED,
) -> ItemSubset:
    """Pick `subset_id` from an already generated population.

    Items and trajectories come back in generation order, so `first10` equals what
    `harness.summaries.pilot_subset(items, trajectories, 10)` returns.
    """
    _require_split(split)
    wrong = sorted({it.split for it in items} - {split})
    if wrong:
        raise SubsetError(f"population holds items of {wrong}, not only of {split!r}")
    chosen: list[Unit] = []
    for units in population_units(items, trajectories).values():
        chosen.extend(select_units(units, split, subset_id, k, n_replicates, design_seed))
    keep_tasks = {tid for u in chosen for tid in u.task_ids}
    keep_units = {u.unit_id for u in chosen}
    return ItemSubset(
        split=split,
        subset_id=subset_id,
        units=tuple(chosen),
        items=tuple(it for it in items if it.task_id in keep_tasks),
        trajectories=tuple(tr for tr in trajectories if tr.trajectory_id in keep_units),
    )


def item_subset(split: str, subset_id: str) -> ItemSubset:
    """The registered subset: population of 100 per family at the split's own seed."""
    _require_split(split)
    items, trajectories = generate_full_split(
        split=split,  # type: ignore[arg-type]
        seed=SPLIT_SEEDS[split],
        n_per_family=POPULATION_N_PER_FAMILY,
    )
    return select_subset(items, trajectories, split, subset_id)
