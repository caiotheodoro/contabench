"""Non-zero null controls and the balanced T7 sample (DECISIONS D026)."""

from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest
from typer.testing import CliRunner

from contabench.cli import app
from contabench.eval.loss import decompose_temporal_errors, null_control_flip_metrics
from contabench.generators.suite import TRAJECTORY_DATES, generate_full_split
from contabench.generators.t7_sampler import (
    ALL_NULL_STRATA,
    ALL_T7_CELLS,
    balanced_t7_sample,
    build_design_manifest,
    select_balanced,
)
from contabench.harness.floors import run_floor_arm
from contabench.schema import ModelPrediction
from contabench.t7_design import ERA_HELD_WINDOWS, era_held_window, t7_cell

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def dev_split():
    return generate_full_split("dev", n_per_family=100)


@pytest.fixture(scope="module")
def val_cal_800():
    return generate_full_split("val_cal", n_per_family=800)


def _pred(task_id: str, value: Decimal | None, **kw) -> ModelPrediction:
    return ModelPrediction(
        task_id=task_id, arm="scripted", model_id="scripted", predicted_tax_brl=value, **kw
    )


def _era_held(trajectories):
    return [tr for tr in trajectories if era_held_window(tr) is not None]


def test_era_held_controls_have_one_non_zero_gold_inside_one_era(dev_split) -> None:
    _, trajectories = dev_split
    controls = _era_held(trajectories)
    assert len(controls) == 12
    assert Counter(era_held_window(tr) for tr in controls) == dict.fromkeys(ERA_HELD_WINDOWS, 4)
    for tr in controls:
        window = era_held_window(tr)
        assert tuple(tr.dates) == ERA_HELD_WINDOWS[window]
        assert [it.as_of for it in tr.items] == tr.dates
        golds = {Decimal(str(it.ground_truth["primary_tax_brl"])) for it in tr.items}
        assert len(golds) == 1 and golds.pop() > 0
        # Same law at every date: the proof cites the same rules in the same order.
        assert len({tuple(s.rule_id for s in it.proof_dag) for it in tr.items}) == 1
        assert all(it.is_null_flip_control and not it.facts["is_export"] for it in tr.items)
        assert len({it.task_id for it in tr.items}) == 5


def test_milestone_trajectories_are_untouched_by_the_controls(dev_split) -> None:
    """Treated and export trajectories keep their ids, dates and position; controls come last."""
    _, trajectories = dev_split
    milestone = trajectories[:50]
    assert all(era_held_window(tr) is None and tr.dates == TRAJECTORY_DATES for tr in milestone)
    assert [tr.trajectory_id for tr in milestone] == [f"dev_TRAJ_{i:04d}" for i in range(50)]
    assert milestone[0].items[0].task_id == "dev_TRAJ_0000_2025"
    assert all(era_held_window(tr) is not None for tr in trajectories[50:])
    exports = [tr for tr in milestone if tr.is_null_flip_control]
    assert len(exports) == 13
    assert all(it.ground_truth["primary_tax_brl"] == "0.00" for tr in exports for it in tr.items)


def test_controls_share_the_treated_fact_space_and_the_prompt_template(dev_split) -> None:
    _, trajectories = dev_split
    for tr in _era_held(trajectories):
        assert t7_cell(tr) in ALL_T7_CELLS
        for it in tr.items:
            assert "era_held" not in it.prompt_pt and "null" not in it.prompt_pt
            assert f"(as_of): {it.as_of.isoformat()}" in it.prompt_pt


def test_floors_on_era_held_controls(dev_split) -> None:
    items, trajectories = dev_split
    by_arm = {}
    for arm in ("oracle_engine", "stale_law", "zero_tax_floor", "always_abstain"):
        preds = {p.task_id: p for p in run_floor_arm(arm, items)}
        by_arm[arm] = null_control_flip_metrics(trajectories, preds)
    oracle, stale = by_arm["oracle_engine"], by_arm["stale_law"]
    assert oracle["era_held_all"]["flip_rate"] == 0.0
    assert oracle["era_held_all"]["item_accuracy"] == 1.0
    assert oracle["era_held_all"]["constant_correct"] == 12
    # 2025 law at every date: never flips, right only where 2025 law is the law.
    assert stale["era_held_all"]["flip_rate"] == 0.0
    assert stale["2025"]["item_accuracy"] == 1.0
    assert stale["2027_2028"]["item_accuracy"] == 0.0
    assert stale["2033"]["item_accuracy"] == 0.0
    # Silence is right on every export and on no era-held control.
    zero = by_arm["zero_tax_floor"]
    assert zero["export_immunity"]["item_accuracy"] == 1.0
    assert zero["era_held_all"]["item_accuracy"] == 0.0
    # Abstentions are not read as R$ 0.00 and give no flip rate.
    abstain = by_arm["always_abstain"]
    assert abstain["era_held_all"]["flip_rate"] is None
    assert abstain["era_held_all"]["unevaluable"] == 12
    assert abstain["era_held_all"]["flip_rate_low"] == 0.0
    assert abstain["era_held_all"]["flip_rate_high"] == 1.0


def test_scripted_flip_policies(dev_split) -> None:
    _, trajectories = dev_split
    controls = _era_held(trajectories)
    gold = {
        it.task_id: Decimal(str(it.ground_truth["primary_tax_brl"]))
        for tr in controls
        for it in tr.items
    }

    # Changes its answer at every date.
    always = {
        it.task_id: _pred(it.task_id, gold[it.task_id] + Decimal(k))
        for tr in controls
        for k, it in enumerate(tr.items)
    }
    assert null_control_flip_metrics(trajectories, always)["era_held_all"]["flip_rate"] == 1.0

    # Changes its answer only when the calendar year changes: caught on the one window that
    # crosses a year, and on no other.
    by_year = {
        it.task_id: _pred(it.task_id, gold[it.task_id] + Decimal(it.as_of.year - tr.dates[0].year))
        for tr in controls
        for it in tr.items
    }
    m = null_control_flip_metrics(trajectories, by_year)
    assert (m["2025"]["flip_rate"], m["2027_2028"]["flip_rate"], m["2033"]["flip_rate"]) == (
        0.0,
        1.0,
        0.0,
    )

    # Five answers each within the tolerance of the gold are correct and are not a flip.
    jitter = {
        it.task_id: _pred(it.task_id, gold[it.task_id] + Decimal("0.05") * (-1) ** k)
        for tr in controls
        for k, it in enumerate(tr.items)
    }
    m = null_control_flip_metrics(trajectories, jitter)["era_held_all"]
    assert m["flip_rate"] == 0.0 and m["item_accuracy"] == 1.0

    # One unparseable answer among four equal ones: the trajectory is not decided either way.
    partial = {
        it.task_id: _pred(it.task_id, None, parsed_ok=False)
        if k == 0
        else _pred(it.task_id, gold[it.task_id])
        for tr in controls
        for k, it in enumerate(tr.items)
    }
    m = null_control_flip_metrics(trajectories, partial)["era_held_all"]
    assert m["unevaluable"] == 12 and m["flip_rate"] is None

    # One unparseable answer does not hide a flip the other four show.
    moved = {
        it.task_id: _pred(it.task_id, None, parsed_ok=False)
        if k == 0
        else _pred(it.task_id, Decimal(100 * k))
        for tr in controls
        for k, it in enumerate(tr.items)
    }
    assert null_control_flip_metrics(trajectories, moved)["era_held_all"]["flipped"] == 12


def test_legacy_decomposition_ignores_era_held_controls(dev_split) -> None:
    items, trajectories = dev_split
    preds = {p.task_id: p for p in run_floor_arm("stale_law", items)}
    with_controls = decompose_temporal_errors(trajectories, preds)
    assert with_controls == decompose_temporal_errors(trajectories[:50], preds)
    assert with_controls["n_total"] == 250


def test_balanced_sample_is_balanced_nested_and_deterministic(val_cal_800) -> None:
    _, trajectories = val_cal_800
    stage1 = balanced_t7_sample("val_cal", k_per_cell=2)
    extension = balanced_t7_sample("val_cal", k_per_cell=4)
    assert Counter(t7_cell(tr) for tr in stage1.treated) == dict.fromkeys(ALL_T7_CELLS, 2)
    assert Counter(t7_cell(tr) for tr in extension.treated) == dict.fromkeys(ALL_T7_CELLS, 4)
    assert len(stage1.era_held_nulls) == 25 and len(extension.era_held_nulls) == 25
    assert {tr.trajectory_id for tr in stage1.trajectories} <= {
        tr.trajectory_id for tr in extension.trajectories
    }
    assert not any(tr.is_null_flip_control for tr in stage1.treated)
    strata = Counter(
        (era_held_window(tr), tr.items[0].facts["operation_kind"], tr.items[0].facts["regime"])
        for tr in stage1.era_held_nulls
    )
    assert set(strata) == set(ALL_NULL_STRATA) and set(strata.values()) <= {2, 3}
    assert all(
        Decimal(str(it.ground_truth["primary_tax_brl"])) > 0
        for tr in stage1.era_held_nulls
        for it in tr.items
    )
    assert len(stage1.items) == 5 * (72 + 25) == len({it.task_id for it in stage1.items})
    # Same answer from the draw generated once and from a fresh call.
    treated, nulls, exports = select_balanced(trajectories, 2, 25)
    assert [tr.model_dump_json() for tr in (*treated, *nulls, *exports)] == [
        tr.model_dump_json() for tr in stage1.trajectories
    ]
    assert stage1.manifest() == balanced_t7_sample("val_cal", k_per_cell=2).manifest()


def test_sampler_refuses_short_cells_and_the_confirmatory_split(dev_split) -> None:
    _, trajectories = dev_split
    with pytest.raises(ValueError, match="short cells"):
        select_balanced(trajectories, 2, 0)
    with pytest.raises(ValueError, match="era-held controls"):
        select_balanced(generate_full_split("val_cal", n_per_family=800)[1], 2, 101)
    with pytest.raises(ValueError, match="dev.*val_cal"):
        balanced_t7_sample("test_frozen")  # type: ignore[arg-type]
    result = CliRunner().invoke(app, ["t7-sample", "--split", "test_frozen"])
    assert result.exit_code != 0


def test_committed_design_manifest_is_current_and_readme_quotes_it() -> None:
    committed = json.loads(
        (ROOT / "data/manifests/t7_balanced_design.json").read_text(encoding="utf-8")
    )
    assert committed == build_design_manifest()
    assert "test_frozen" not in committed["splits"]
    val, dev = committed["splits"]["val_cal"], committed["splits"]["dev"]
    assert val["samples"]["stage1"]["available"] and val["samples"]["extension"]["available"]
    assert val["stage1_contained_in_extension"] is True
    assert dev["samples"]["stage1"]["available"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    dev_min = dev["draws"]["800"]["min_treated_per_cell"]
    if not dev["samples"]["extension"]["available"]:
        assert f"not for `dev`, where the smallest cell holds `{dev_min}`" in readme
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text(encoding="utf-8"))
    for arm, metrics in card["arms"].items():
        row = next(ln for ln in readme.splitlines() if ln.startswith(f"| `{arm}`"))
        era = metrics["t7_era_held_null"]
        flip = "`n/a`" if era["flip_rate"] is None else f"`{era['flip_rate']:.4f}`"
        assert row.rstrip().endswith(f"| {flip} | `{era['item_accuracy']:.4f}` |")
    n_controls = card["arms"]["oracle_engine"]["t7_era_held_null"]["n_trajectories"]
    assert f"cover the `{n_controls}` era-held null controls" in readme
