"""Staged plan of the wave-2 rehearsal on `val_cal`: which calls, in which stage, on what trigger.

Stages (each is a set of calls per model; a later stage is sent only on the trigger named):

- stage1            A0, A1b on every date of the stage-1 sample; S0 (two turns) on treated
                    trajectories at the scored dates. Every model.
- stage1_extension  the same conditions on the trajectories the extension sample adds.
                    Trigger: the decision function returns `k1_indeterminate_extend`. Frontier
                    models only.
- stage2            C1, C2, C3 on treated trajectories at 2025 and the scored dates, on the sample
                    the model has been read on. Trigger: `ablations_pending`, for the models it
                    names.
- stage2_extension  A0, A1b and S0 on the added trajectories and C1, C2, C3 on the whole extension
                    sample. Trigger: `k2_gate_closed_extend`, for the models it names.

Every other outcome of the decision function ends the collection. `NEXT_ACTION` covers all of
them; a test fails if the decision function gains an outcome this table does not name.

An extension always carries A1b and S0 with A0: the decision function pairs A0 with A1b and with
S0 by trajectory and raises if they do not cover the same trajectories.

Counts are a function of the sample sizes alone (`call_counts`); `enumerate_calls` lists the same
calls on real items and a test checks that the two agree.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

from contabench.analysis.confirmatory import (
    ANTICIPATION_YEAR,
    SCORED_YEARS,
    WAIVER_YEAR,
    Outcome,
)
from contabench.rehearsal.conditions import CONDITION_TABLE, applies
from contabench.schema import TaskInstance, TemporalTrajectory

PLAN_SPLIT = "val_cal"
N_DATES = len((ANTICIPATION_YEAR, WAIVER_YEAR, *SCORED_YEARS))
STAGE1_CONDITIONS = ("A0", "A1b", "S0")
STAGE2_CONDITIONS = ("C1", "C2", "C3")
STAGES = ("stage1", "stage1_extension", "stage2", "stage2_extension")


@dataclass(frozen=True)
class SampleSize:
    """Trajectory counts of a balanced sample: treated, and era-held controls."""

    n_treated: int
    n_controls: int


@dataclass(frozen=True)
class NextAction:
    stage: str | None  # None = nothing more is collected
    models: str  # frontier | outcome_models | none
    note: str


_STOP = "Collection ends; the outcome's consequence applies."
NEXT_ACTION: dict[Outcome, NextAction] = {
    Outcome.INSTRUMENT_SUPPRESSING: NextAction(
        None, "none", "Collection ends. A new component wording needs a new plan entry."
    ),
    Outcome.K1_EXTEND: NextAction("stage1_extension", "frontier", "Then read again, once."),
    Outcome.K1_FIRED_STATUTE_AT_CEILING: NextAction(None, "none", _STOP),
    Outcome.K1_FIRED_STATUTE_NOT_AT_CEILING: NextAction(None, "none", _STOP),
    Outcome.K1_FIRED_BY_DEFAULT: NextAction(None, "none", _STOP),
    Outcome.DIRECTION_FIRED: NextAction(None, "none", _STOP),
    Outcome.K2_GATE_CLOSED_EXTEND: NextAction(
        "stage2_extension", "outcome_models", "Then read again, once."
    ),
    Outcome.K2_GATE_CLOSED_FINAL: NextAction(None, "none", _STOP),
    Outcome.ABLATIONS_PENDING: NextAction("stage2", "outcome_models", "Then read again."),
    Outcome.K2_FIRED: NextAction(None, "none", _STOP),
    Outcome.K2_OPEN: NextAction(None, "none", _STOP),
    Outcome.CONTROL_REWRITTEN: NextAction(None, "none", _STOP),
    Outcome.CONTROL_OPEN: NextAction(None, "none", _STOP),
    Outcome.TEMPORAL_KNOWLEDGE_GAP: NextAction(None, "none", _STOP),
}


def next_action(result: dict[str, Any]) -> dict[str, Any]:
    """What the plan does after a reading of the decision function."""
    action = NEXT_ACTION[Outcome(result["outcome"])]
    if action.models == "frontier":
        models = list(result["frontier_models"])
    elif action.models == "outcome_models":
        models = list(result["outcome_models"])
    else:
        models = []
    return {"stage": action.stage, "models": models, "note": action.note}


def _condition_calls(code: str, size: SampleSize, repeats: int) -> dict[str, int]:
    """Calls of one condition on a sample, split into first turns and second turns."""
    cond = CONDITION_TABLE[code]
    trajectories = size.n_treated + (size.n_controls if cond.population == "all" else 0)
    dates = N_DATES if cond.years is None else len(cond.years)
    first = trajectories * dates * repeats
    return {"turn1": first, "turn2": first if cond.turns == 2 else 0}


def call_counts(stage1: SampleSize, extension: SampleSize, repeats: int) -> dict[str, Any]:
    """Calls per model and stage, by condition. Pure arithmetic on the sample sizes."""
    if extension.n_treated < stage1.n_treated or extension.n_controls < stage1.n_controls:
        raise ValueError("the extension sample must contain the stage-1 sample")
    added = SampleSize(
        extension.n_treated - stage1.n_treated, extension.n_controls - stage1.n_controls
    )
    spec: dict[str, list[tuple[str, SampleSize]]] = {
        "stage1": [(c, stage1) for c in STAGE1_CONDITIONS],
        "stage1_extension": [(c, added) for c in STAGE1_CONDITIONS],
        "stage2": [(c, stage1) for c in STAGE2_CONDITIONS],
        "stage2_extension": [
            *((c, added) for c in STAGE1_CONDITIONS),
            *((c, extension) for c in STAGE2_CONDITIONS),
        ],
    }
    stages: dict[str, Any] = {}
    for stage, parts in spec.items():
        by_condition = {c: _condition_calls(c, size, repeats) for c, size in parts}
        stages[stage] = {
            "by_condition": by_condition,
            "calls": sum(v["turn1"] + v["turn2"] for v in by_condition.values()),
            "second_turn_calls": sum(v["turn2"] for v in by_condition.values()),
        }
    # Paths a model can take. A model is extended at most once, by K1 or by the K2 gate.
    paths = {
        "stage1_only": ["stage1"],
        "stage1_then_stage2": ["stage1", "stage2"],
        "stage1_k1_extension": ["stage1", "stage1_extension"],
        "stage1_k2_gate_extension": ["stage1", "stage2_extension"],
        # K1 extension first, then C1-C3 on the extension sample the model was read on.
        "stage1_k1_extension_then_ablations": ["stage1", "stage2_extension"],
    }
    per_path = {name: sum(stages[s]["calls"] for s in seq) for name, seq in paths.items()}
    return {
        "repeats": repeats,
        "stage1_sample": stage1.__dict__,
        "extension_sample": extension.__dict__,
        "stages": stages,
        "paths": {name: {"stages": paths[name], "calls": per_path[name]} for name in paths},
        "max_calls_per_frontier_model": max(per_path.values()),
        "calls_per_reported_model": per_path["stage1_only"],
    }


@dataclass(frozen=True)
class PlannedCall:
    model_id: str
    condition: str
    turn: int
    repeat_seed: int
    task_id: str
    trajectory_id: str

    @property
    def key(self) -> tuple[str, str, int, int, str]:
        return (self.model_id, self.condition, self.turn, self.repeat_seed, self.task_id)


def enumerate_calls(
    model_id: str,
    conditions: Sequence[str],
    trajectories: Sequence[TemporalTrajectory],
    seeds: Sequence[int],
) -> Iterator[tuple[PlannedCall, TaskInstance]]:
    """Every call of the named conditions on these trajectories, in a fixed order."""
    for code in conditions:
        for seed in seeds:
            for traj in trajectories:
                if traj.split != PLAN_SPLIT:
                    raise ValueError(f"{traj.trajectory_id}: the plan is on {PLAN_SPLIT} only")
                for item in traj.items:
                    if not applies(code, item, treated=not traj.is_null_flip_control):
                        continue
                    for turn in range(1, CONDITION_TABLE[code].turns + 1):
                        yield (
                            PlannedCall(
                                model_id, code, turn, seed, item.task_id, traj.trajectory_id
                            ),
                            item,
                        )
