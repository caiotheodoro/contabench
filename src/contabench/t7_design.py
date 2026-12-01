"""T7 design constants shared by the generator, the sampler and the scorer (DECISIONS D026).

A T7 trajectory is one transaction priced at five dates. Three kinds exist:

- treated (`statutory_shift`): the five milestone dates, one per statutory era;
- export control (`null_flip_control`): the milestone dates, gold 0.00 at every date;
- era-held control (`era_held_null_<window>`): five dates inside one era, so the same law applies
  at every date and the gold is one non-zero amount.

Nothing here computes a tax. The gold of every item still comes from `evaluate_transition`.
"""

from __future__ import annotations

from datetime import date

from contabench.schema import TemporalTrajectory

ERA_HELD_NULL_PREFIX = "era_held_null_"

# Five dates per window. Each window lies inside one branch of `evaluate_transition` and inside
# the contract range 2025–2033. `2027_2028` is the only one that crosses a calendar year:
# EC 132 ADCT arts. 126–127 give 2027 and 2028 the same rules (`LC214_2027_CBS_FULL_PIS_EXTINCT`),
# and the prompt carries one rate table for both years.
ERA_HELD_WINDOWS: dict[str, tuple[date, ...]] = {
    "2025": (
        date(2025, 2, 15),
        date(2025, 4, 15),
        date(2025, 6, 15),
        date(2025, 9, 15),
        date(2025, 11, 15),
    ),
    "2027_2028": (
        date(2027, 3, 15),
        date(2027, 6, 15),
        date(2027, 10, 15),
        date(2028, 3, 15),
        date(2028, 10, 15),
    ),
    "2033": (
        date(2033, 2, 15),
        date(2033, 4, 15),
        date(2033, 6, 15),
        date(2033, 9, 15),
        date(2033, 11, 15),
    ),
}
ERA_HELD_WINDOW_ORDER: tuple[str, ...] = tuple(ERA_HELD_WINDOWS)

T7Cell = tuple[str, str, str, str]
N_T7_CELLS = 36  # operation kind (2) x regime (2) x LC 214 reduction (3) x rate table (3)


def era_held_window(traj: TemporalTrajectory) -> str | None:
    """Window name of an era-held control; None for treated and export trajectories."""
    if not traj.is_null_flip_control or not traj.items:
        return None
    subtask = traj.items[0].subtask
    if not subtask.startswith(ERA_HELD_NULL_PREFIX):
        return None
    return subtask[len(ERA_HELD_NULL_PREFIX) :]


def t7_cell(traj: TemporalTrajectory) -> T7Cell:
    """Fact pattern of a trajectory: (operation kind, regime, LC 214 reduction, rate table)."""
    first = traj.items[0]
    if first.rate_schedule is None:
        raise ValueError(f"{traj.trajectory_id} has no rate schedule")
    facts = first.facts
    return (
        str(facts["operation_kind"]),
        str(facts["regime"]),
        str(facts["lc214_reduction_pct"]),
        first.rate_schedule.schedule_id,
    )
