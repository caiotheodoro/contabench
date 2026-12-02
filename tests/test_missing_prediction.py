"""A prediction set that does not cover the items is refused by the scorer, never scored short.

DECISIONS.md D072. Named defect S12 (`scripts/named_defects.py`) plants a `continue` where
`score_predictions` meets an item without a prediction. Between D068 and D072 a second lookup
later in the function raised the same `KeyError`, so no behaviour test could tell the planted
tree from the real one. These tests read the scoring loop's own error, plant S12 in memory and
show the difference, and state which callers the refusal covers.
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest

from contabench.eval.loss import (
    FISCAL_PROFILES,
    MissingPredictionError,
    decompose_temporal_errors,
    score_predictions,
)
from contabench.generators.suite import generate_full_split
from contabench.harness.floors import run_floor_arm
from contabench.harness.summaries import pilot_subset
from contabench.schema import ModelPrediction, TaskInstance, TemporalTrajectory

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def dev() -> tuple[list[TaskInstance], list[TemporalTrajectory]]:
    return generate_full_split("dev", seed=42, n_per_family=10)


@pytest.fixture(scope="module")
def items(dev: tuple[list[TaskInstance], list[TemporalTrajectory]]) -> list[TaskInstance]:
    return dev[0]


@pytest.fixture(scope="module")
def oracle(items: list[TaskInstance]) -> list[ModelPrediction]:
    return run_floor_arm("oracle_engine", items)


def _named_defect(defect_id: str) -> tuple[str, str, str, str, str]:
    spec = importlib.util.spec_from_file_location(
        "_mp_named_defects", ROOT / "scripts" / "named_defects.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return next(d for d in module.DEFECTS if d[0] == defect_id)


@pytest.mark.parametrize("where", ["first", "middle", "last"])
@pytest.mark.parametrize("profile", sorted(FISCAL_PROFILES))
def test_one_missing_prediction_is_refused_wherever_it_is(
    items: list[TaskInstance], oracle: list[ModelPrediction], where: str, profile: str
) -> None:
    drop = {"first": 0, "middle": len(items) // 2, "last": len(items) - 1}[where]
    short = oracle[:drop] + oracle[drop + 1 :]
    with pytest.raises(MissingPredictionError) as caught:
        score_predictions(items, short, profile, n_bootstrap=10)
    assert caught.value.task_id == items[drop].task_id
    assert (caught.value.n_missing, caught.value.n_items) == (1, len(items))
    assert items[drop].task_id in str(caught.value)
    # The lookup raised a bare KeyError before; a caller that caught that still does.
    assert isinstance(caught.value, KeyError)


def test_the_error_names_the_first_uncovered_item_and_counts_all_of_them(
    items: list[TaskInstance], oracle: list[ModelPrediction]
) -> None:
    with pytest.raises(MissingPredictionError) as caught:
        score_predictions(items, oracle[3:10] + oracle[12:], n_bootstrap=10)
    assert caught.value.task_id == items[0].task_id
    assert (caught.value.n_missing, caught.value.n_items) == (5, len(items))
    with pytest.raises(MissingPredictionError) as none_given:
        score_predictions(items, [], n_bootstrap=10)
    assert none_given.value.n_missing == len(items)


def test_two_predictions_for_one_item_are_refused(
    items: list[TaskInstance], oracle: list[ModelPrediction]
) -> None:
    # Before D072 the later one was scored and the earlier one dropped without a word.
    other = oracle[0].model_copy(update={"predicted_tax_brl": None, "parsed_ok": False})
    for doubled in ([*oracle, other], [other, *oracle], [*oracle, oracle[0]]):
        with pytest.raises(ValueError, match=f"two predictions for {items[0].task_id}"):
            score_predictions(items, doubled, n_bootstrap=10)


def test_a_prediction_for_an_item_not_scored_is_not_read(
    items: list[TaskInstance], oracle: list[ModelPrediction]
) -> None:
    # Unchanged by D072 and stated in the docstring: scoring a subset of the items with the
    # full prediction list is how a caller scores a subset.
    head = items[:40]
    assert score_predictions(head, oracle, n_bootstrap=10) == score_predictions(
        head, oracle[:40], n_bootstrap=10
    )
    assert score_predictions([], oracle, n_bootstrap=10)["n_items"] == 0


def test_a_complete_set_scores_every_item(
    items: list[TaskInstance], oracle: list[ModelPrediction]
) -> None:
    score = score_predictions(items, list(reversed(oracle)), n_bootstrap=10)
    assert score["n_items"] == len(items)
    assert score["exact_accuracy"] == 1.0
    assert score["nev"]["n_items"] == len(items)


def _loss_module_with(defect_id: str) -> types.ModuleType:
    """`contabench.eval.loss` with one named defect planted, as a module of its own."""
    _id, rel, _what, old, new = _named_defect(defect_id)
    source = (ROOT / rel).read_text(encoding="utf-8")
    if source.count(old) != 1:
        # A tree with the defect already planted (`make named-defects`) has no anchor left.
        # `tests/test_adversarial_validation.py::test_named_defects_still_apply` is the test
        # that fails on a lost anchor; failing here too would count as catching the defect.
        pytest.skip(f"the {defect_id} anchor does not occur exactly once in {rel}")
    name = f"_mp_loss_{defect_id}"
    module = types.ModuleType(name)
    module.__file__ = str(ROOT / rel)
    sys.modules[name] = module
    try:
        exec(compile(source.replace(old, new), str(ROOT / rel), "exec"), module.__dict__)
    finally:
        del sys.modules[name]
    return module


def test_planted_s12_is_told_apart_by_behaviour(
    items: list[TaskInstance], oracle: list[ModelPrediction]
) -> None:
    """The test above fails on the S12 tree for a reason other than changed bytes.

    With the skip planted the loop prices one item fewer and says nothing. What stops a short
    score from being returned is then `selective.build_rows`, which is handed the predictions
    the loop priced and refuses the uncovered item with a plain `ValueError`. That is a second
    refusal, kept on purpose; it is not the scoring loop's, and `pytest.raises` on
    `MissingPredictionError` does not accept it.
    """
    planted = _loss_module_with("S12")
    assert planted.score_predictions(items, oracle, n_bootstrap=10) == score_predictions(
        items, oracle, n_bootstrap=10
    )
    with pytest.raises(ValueError, match=f"no prediction for {items[0].task_id}") as caught:
        planted.score_predictions(items, oracle[1:], n_bootstrap=10)
    assert not isinstance(caught.value, KeyError)
    assert type(caught.value).__name__ != MissingPredictionError.__name__


def test_planted_s12_scores_short_once_the_second_refusal_is_gone(
    items: list[TaskInstance], oracle: list[ModelPrediction], monkeypatch: pytest.MonkeyPatch
) -> None:
    """What S12 costs if the loop were the only guard: a figure, and a wrong one.

    `build_rows` is replaced by one that drops an uncovered item instead of refusing it. The
    planted tree then returns a score in which the oracle is not exact and the bootstrap ran on
    one item fewer than `n_items` says; the real tree still refuses.
    """
    from contabench.analysis import selective

    strict = selective.build_rows

    def lenient(its, preds):  # type: ignore[no-untyped-def]
        have = {p.task_id for p in preds}
        return strict([it for it in its if it.task_id in have], preds)

    monkeypatch.setattr(selective, "build_rows", lenient)
    planted = _loss_module_with("S12")
    short = planted.score_predictions(items, oracle[1:], n_bootstrap=10)
    assert short["n_items"] == len(items)
    assert short["efl_bps"]["n_items"] == len(items) - 1
    assert short["exact_accuracy"] < 1.0
    with pytest.raises(MissingPredictionError):
        score_predictions(items, oracle[1:], n_bootstrap=10)


def test_the_refusal_covers_the_items_of_every_trajectory_a_summary_scores(
    dev: tuple[list[TaskInstance], list[TemporalTrajectory]],
) -> None:
    """Why the T7 functions can stay lenient where a summary calls them.

    `decompose_temporal_errors`, `temporal_direction_records` and `null_control_flip_metrics`
    take a mapping and pass over an item that is not in it; that is how one answer is scored
    alone. Both summaries call `score_predictions` on the same run first, and every item of
    every trajectory they pass on is among the items scored there.
    """
    items, trajectories = dev
    for scored, trajs in ((items, trajectories), pilot_subset(items, trajectories, 3)):
        ids = {it.task_id for it in scored}
        assert trajs and all(it.task_id in ids for tr in trajs for it in tr.items)
    # The leniency itself, so the sentence above cannot go stale unnoticed.
    treated = [tr for tr in trajectories if not tr.is_null_flip_control]
    assert decompose_temporal_errors(treated, {})["n_post_shift"] == 0
