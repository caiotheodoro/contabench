"""H4 under every combination of the four reading choices D068 left open (DECISIONS.md D081).

Scripted answers and floor arms only; no model is called and no `test_frozen` item is built.
"""

from __future__ import annotations

import ast
import itertools
import json
import sys
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import h4_sensitivity as h4s  # noqa: E402

from contabench.analysis.selective import (  # noqa: E402
    ANSWERED,
    SELF_ABSTAINED,
    SelectiveRow,
    build_rows,
    chow_policy,
    evaluate_policy,
    h4_model_reading,
    h4_reading,
)
from contabench.calibration.calibrator import CalibratedChowPolicy, fit_val_cal_policy  # noqa: E402
from contabench.eval.loss import FISCAL_PROFILES  # noqa: E402
from contabench.generators.suite import generate_full_split  # noqa: E402
from contabench.harness.floors import run_floor_arm  # noqa: E402

STRICT = FISCAL_PROFILES["audit_strict"]
CPA = Decimal("150.00")
ARTIFACT = json.loads(h4s.OUT.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def splits():
    dev, _ = generate_full_split("dev", seed=42)
    val, _ = generate_full_split("val_cal", seed=137)
    return dev, val


def _row(i: int, error: str | None, confidence: float | None, cluster: str | None = None):
    return SelectiveRow(
        task_id=f"t{i}",
        cluster_id=cluster or f"c{i}",
        family="scripted",
        value_brl=Decimal("10000.00"),
        truth_brl=Decimal("5000.00"),
        state=SELF_ABSTAINED if error is None else ANSWERED,
        signed_error_brl=None if error is None else Decimal(error),
        confidence=confidence,
    )


def _chow(ratio: float = 0.07, temperature: float = 1.0) -> CalibratedChowPolicy:
    return CalibratedChowPolicy(
        temperature=temperature, error_loss_ratio=ratio, cpa_cost_brl=CPA, profile_name=STRICT.name
    )


def _model(
    as_answered: str = "not_above_zero",
    chow_unscaled: str = "not_above_zero",
    p_low: float | None = 0.0,
    p_high: float | None = 0.0,
    nev_low: str = "10.0000",
    nev_high: str = "10.0000",
) -> dict:
    """A hand-written `model_reading` with only the fields a cell reads."""
    return {
        "zero_shot": {
            "as_answered": {"class": as_answered},
            "chow_unscaled": {"class": chow_unscaled},
        },
        "recalibrated": {
            "nev_low_brl": nev_low,
            "nev_high_brl": nev_high,
            "p_low_reference": p_low,
            "p_high_reference": p_high,
        },
    }


def _cell(models: dict, **levels: str) -> dict:
    return h4s.cell_reading(models, {**h4s.DRAFT, **levels})


def _three(*models: dict) -> dict:
    return dict(zip("abc", models, strict=True))


# ---------------------------------------------------------------------------
# The axes and the grid
# ---------------------------------------------------------------------------


def test_the_axes_are_the_four_choices_of_d068_and_the_draft_cell_is_first() -> None:
    assert h4s.AXIS_NAMES == (
        "zero_shot_rule",
        "recalibrated_scope",
        "nev_inclusion",
        "reference_endpoint",
    )
    assert h4s.DRAFT == {
        "zero_shot_rule": "as_answered",
        "recalibrated_scope": "every",
        "nev_inclusion": "high_end",
        "reference_endpoint": "low",
    }
    choices = h4s.all_choices()
    n = 1
    for axis in h4s.AXIS_NAMES:
        levels = list(h4s.AXES[axis][1])
        assert levels[0] == h4s.DRAFT[axis] and len(levels) >= 2
        n *= len(levels)
    assert len(choices) == n == len({tuple(c.values()) for c in choices})
    assert choices[0] == h4s.DRAFT
    # D068 names the four choices as (a) to (d); each draft level cites its letter.
    for axis, letter in zip(h4s.AXIS_NAMES, "abcd", strict=True):
        assert f"(D068 {letter})" in h4s.AXES[axis][1][h4s.DRAFT[axis]]
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert "Choices made here that the operator should confirm before the tag" in decisions


def test_a_choice_must_name_every_axis_and_a_known_level() -> None:
    models = {"a": _model()}
    with pytest.raises(ValueError):
        h4s.cell_reading(models, {"zero_shot_rule": "as_answered"})
    with pytest.raises(ValueError):
        _cell(models, recalibrated_scope="most")
    with pytest.raises(ValueError):
        h4s.cell_reading({}, h4s.DRAFT)


# ---------------------------------------------------------------------------
# Each axis on hand-written readings
# ---------------------------------------------------------------------------


def test_zero_shot_rule_axis() -> None:
    models = _three(*[_model(chow_unscaled="above_zero")] * 3)
    assert _cell(models)["h4_supported"] is True
    other = _cell(models, zero_shot_rule="chow_unscaled")
    assert other["zero_shot_count"] == 0 and other["zero_shot_half_status"] == "fails"
    assert other["recalibrated_half_holds"] is True and other["h4_supported"] is False


@pytest.mark.parametrize(
    ("n_fail", "every", "majority", "at_least_one"),
    [(0, True, True, True), (1, False, True, True), (2, False, False, True), (3, False, False, False)],
)  # fmt: skip
def test_recalibrated_scope_axis(n_fail: int, every: bool, majority: bool, at_least_one: bool) -> None:  # fmt: skip
    models = _three(*[_model(p_low=0.5)] * n_fail, *[_model()] * (3 - n_fail))
    assert _cell(models)["n_recalibrated_pass"] == 3 - n_fail
    assert _cell(models)["h4_supported"] is every
    assert _cell(models, recalibrated_scope="majority")["h4_supported"] is majority
    assert _cell(models, recalibrated_scope="at_least_one")["h4_supported"] is at_least_one


def test_nev_inclusion_axis() -> None:
    straddle = _model(as_answered="straddles_zero")
    above = _model(as_answered="above_zero")

    two = _three(_model(), straddle, straddle)
    high = _cell(two)
    assert (high["zero_shot_count"], high["zero_shot_denominator"]) == (1, 3)
    assert high["zero_shot_half_holds"] is False
    assert high["zero_shot_half_status"] == "not_identified"  # more than half straddle
    low = _cell(two, nev_inclusion="low_end")
    assert (low["zero_shot_count"], low["zero_shot_denominator"]) == (3, 3)
    assert low["zero_shot_half_status"] == "holds" and low["h4_supported"] is True
    only = _cell(two, nev_inclusion="identified_only")
    assert (only["zero_shot_count"], only["zero_shot_denominator"]) == (1, 1)
    assert only["zero_shot_half_status"] == "holds" and only["h4_supported"] is True

    mixed = _three(_model(), straddle, above)
    assert _cell(mixed)["zero_shot_half_status"] == "fails"  # 1 of 3; one straddles, not most
    assert _cell(mixed, nev_inclusion="low_end")["zero_shot_half_holds"] is True  # 2 of 3
    only = _cell(mixed, nev_inclusion="identified_only")
    assert (only["zero_shot_count"], only["zero_shot_denominator"]) == (1, 2)
    assert only["zero_shot_half_status"] == "fails"  # exactly half is not more than half

    none_left = _cell(_three(straddle, straddle, straddle), nev_inclusion="identified_only")
    assert none_left["zero_shot_denominator"] == 0
    assert none_left["zero_shot_half_status"] == "not_identified"
    assert none_left["zero_shot_half_holds"] is False and none_left["h4_supported"] is False


def test_reference_endpoint_axis() -> None:
    # The test passes only at the high reference.
    by_p = _three(_model(), _model(), _model(p_low=0.2, p_high=0.0))
    assert _cell(by_p)["recalibrated_pass"] == {"a": True, "b": True, "c": False}
    assert _cell(by_p)["h4_supported"] is False
    assert _cell(by_p, reference_endpoint="high")["h4_supported"] is True
    # The test passes at both; the NEV end of the reference must be above zero as well.
    by_end = _three(_model(), _model(), _model(nev_low="0.0000", nev_high="3.0000"))
    assert _cell(by_end)["h4_supported"] is False
    assert _cell(by_end, reference_endpoint="high")["h4_supported"] is True
    # The high reference is not the lenient one by construction: its p-value can be the larger.
    reverse = _three(_model(), _model(), _model(p_low=0.0, p_high=0.2))
    assert _cell(reverse)["h4_supported"] is True
    assert _cell(reverse, reference_endpoint="high")["h4_supported"] is False


def test_holm_is_across_every_tested_model_under_every_scope_and_no_p_value_fails() -> None:
    weak = _model(p_low=0.004, p_high=0.004)
    assert _cell({"a": weak})["h4_supported"] is True
    for scope in h4s.AXES["recalibrated_scope"][1]:
        assert _cell(_three(weak, weak, weak), recalibrated_scope=scope)["n_recalibrated_pass"] == 0
    untested = _model(p_low=None, p_high=None)
    mixed = _cell(_three(_model(), _model(), untested), recalibrated_scope="majority")
    assert mixed["recalibrated_pass"]["c"] is False and mixed["h4_supported"] is True
    assert _cell(_three(_model(), _model(), untested))["h4_supported"] is False


def test_what_holds_under_a_stricter_level_holds_under_a_looser_one() -> None:
    classes = ("not_above_zero", "above_zero", "straddles_zero")
    ps = (0.0, 0.5)
    singles = [
        _model(as_answered=c, chow_unscaled=c, p_low=p, p_high=p) for c in classes for p in ps
    ]
    for trio in itertools.combinations_with_replacement(singles, 3):
        models = _three(*trio)
        for choice in h4s.all_choices():
            cell = h4s.cell_reading(models, choice)
            if choice["recalibrated_scope"] == "every" and cell["recalibrated_half_holds"]:
                for scope in ("majority", "at_least_one"):
                    looser = h4s.cell_reading(models, {**choice, "recalibrated_scope": scope})
                    assert looser["recalibrated_half_holds"] is True
            if choice["nev_inclusion"] == "high_end" and cell["zero_shot_half_holds"]:
                for rule in ("low_end", "identified_only"):
                    looser = h4s.cell_reading(models, {**choice, "nev_inclusion": rule})
                    assert looser["zero_shot_half_holds"] is True


# ---------------------------------------------------------------------------
# The per-model quantities against analysis/selective.py
# ---------------------------------------------------------------------------


def _mixed_rows() -> list[SelectiveRow]:
    rows = []
    for i in range(60):
        if i % 5 == 0:
            rows.append(_row(i, None, None, cluster=f"c{i % 12}"))
        elif i % 3 == 0:
            rows.append(_row(i, "-4000.00", 0.2, cluster=f"c{i % 12}"))
        elif i % 7 == 0:
            rows.append(_row(i, "900.00", None, cluster=f"c{i % 12}"))
        else:
            rows.append(_row(i, "0.00", 0.95, cluster=f"c{i % 12}"))
    return rows


def test_low_reference_p_value_is_the_one_of_evaluate_policy_and_high_differs_on_abstentions() -> None:  # fmt: skip
    rows = _mixed_rows()
    policy = chow_policy(_chow().should_escalate)
    result = evaluate_policy(rows, policy, STRICT, CPA)
    loss, never_low, never_high = h4s.policy_losses(rows, policy, STRICT, CPA)
    n = len(rows)
    assert Fraction(sum(loss)) / n == result["exact"]["el_policy"]
    assert Fraction(sum(never_low)) / n == result["exact"]["el_never_low"]
    assert Fraction(sum(never_high)) / n == result["exact"]["el_never_high"]
    p_low = h4s.intersection_union_p(rows, loss, never_low, CPA)
    assert p_low == result["nev_positive"]["p_intersection_union"]
    assert never_low != never_high
    # Without a self-abstention the two references are one.
    answered = [r for r in rows if r.state == ANSWERED]
    loss, never_low, never_high = h4s.policy_losses(answered, policy, STRICT, CPA)
    assert never_low == never_high
    # One cluster: no test at either reference.
    lone = [_row(i, "0.00", 0.9, cluster="one") for i in range(5)]
    reading = h4s.model_reading(lone, _chow())
    assert reading["recalibrated"]["p_low_reference"] is None
    assert reading["recalibrated"]["p_high_reference"] is None
    assert h4s.sensitivity_matrix({"a": reading})["n_cells_h4_supported"] == 0


def test_chow_unscaled_is_the_fitted_policy_at_temperature_one() -> None:
    rows = _mixed_rows()
    at_one = h4s.model_reading(rows, _chow(temperature=1.0))
    assert at_one["zero_shot"]["chow_unscaled"]["nev_low_brl"] == at_one["recalibrated"]["nev_low_brl"]  # fmt: skip
    assert at_one["zero_shot"]["chow_unscaled"]["nev_high_brl"] == at_one["recalibrated"]["nev_high_brl"]  # fmt: skip
    scaled = h4s.model_reading(rows, _chow(temperature=4.0))
    assert scaled["zero_shot"]["chow_unscaled"] == at_one["zero_shot"]["chow_unscaled"]
    assert scaled["zero_shot"]["as_answered"] == at_one["zero_shot"]["as_answered"]
    as_given = at_one["zero_shot"]["as_answered"]
    assert as_given["review_rate"] == "0.2000" and as_given["n_self_abstained"] == 12


def _independent_draft(dev, scored, val, fitted) -> dict:
    """The draft reading by the functions of `analysis/selective.py` alone."""
    per_model = {}
    for name in scored:
        chow = fit_val_cal_policy(val, fitted[name], "audit_strict", CPA)
        rows = build_rows(dev, scored[name])
        per_model[name] = h4_model_reading(rows, chow.should_escalate, STRICT, CPA)
    return h4_reading(per_model)


def _assert_draft_is_registered(matrix: dict, registered: dict) -> None:
    draft = matrix["cells"][0]
    assert draft["is_draft_reading"] is True
    assert sum(c["is_draft_reading"] for c in matrix["cells"]) == 1
    assert draft["zero_shot_count"] == registered["n_zero_shot_not_above_zero"]
    assert draft["zero_shot_half_holds"] is registered["zero_shot_half_holds"]
    assert draft["recalibrated_half_holds"] is registered["recalibrated_half_holds"]
    assert draft["h4_supported"] is registered["h4_supported"]
    for name, passed in draft["recalibrated_pass"].items():
        assert passed is registered["models"][name]["recalibrated_nev_above_zero"]
    assert matrix["draft_reading"]["equals_h4_reading_of_selective_py"] is True


def test_draft_cell_is_h4_reading_on_every_scenario(splits) -> None:
    dev, val = splits
    for name, scenario in h4s.SCENARIOS.items():
        scored = {a.name: h4s.scripted_predictions(a, dev, name, "dev") for a in scenario.answerers}
        fitted = {
            a.name: h4s.scripted_predictions(a, val, name, "val_cal") for a in scenario.answerers
        }
        matrix = h4s.matrix_from_answers(dev, scored, val, fitted)
        _assert_draft_is_registered(matrix, _independent_draft(dev, scored, val, fitted))
        assert matrix["cells"] == ARTIFACT["scenarios"][name]["cells"]


def test_matrix_from_answers_on_floor_arms(splits) -> None:
    """The entry point for a run's answers, on the arms that exist: floors, not models."""
    dev, val = splits
    arms = ("stale_law", "zero_tax_floor", "always_abstain", "flag_everything", "schema_only")
    scored = {arm: run_floor_arm(arm, dev) for arm in arms}
    fitted = {arm: run_floor_arm(arm, val) for arm in arms}
    matrix = h4s.matrix_from_answers(dev, scored, val, fitted)
    _assert_draft_is_registered(matrix, _independent_draft(dev, scored, val, fitted))
    assert matrix["n_cells"] == len(h4s.all_choices())
    # always_abstain has no amount anywhere: its zero-shot range is not one value.
    assert matrix["models"]["always_abstain"]["zero_shot"]["as_answered"]["nev_identified"] is False
    with pytest.raises(ValueError):
        h4s.matrix_from_answers(dev, scored, val, {"stale_law": fitted["stale_law"]})


# ---------------------------------------------------------------------------
# The committed matrix
# ---------------------------------------------------------------------------


def test_committed_matrix_is_current_and_says_what_it_is() -> None:
    assert h4s.OUT.read_text(encoding="utf-8") == h4s.render(), "run make h4-sensitivity"
    assert ARTIFACT["every_row_is_mock"] is True
    assert ARTIFACT["model_figures_exist"] is False
    assert ARTIFACT["profile"] == "audit_strict" and ARTIFACT["cpa_cost_brl"] == "150.00"
    assert ARTIFACT["alpha"] == 0.01
    assert {v["split"] for v in ARTIFACT["items"].values()} == {"dev", "val_cal"}
    assert ARTIFACT["draft_cell_equals_h4_reading_in_every_scenario"] is True
    assert not list((ROOT / "results").rglob("llm_runs/*_summary.json"))


def test_every_axis_changes_the_verdict_in_the_scenario_built_for_it() -> None:
    planted = {}
    for name, scenario in ARTIFACT["scenarios"].items():
        axis = scenario["planted_axis"]
        assert axis == h4s.SCENARIOS[name].planted_axis
        if axis is None:
            assert scenario["planted_axis_changes_verdict_from_draft"] is None
            continue
        planted.setdefault(axis, []).append(name)
        assert scenario["planted_axis_changes_verdict_from_draft"] is True, name
        assert name in ARTIFACT["axes"][axis]["scenarios_where_it_changes_the_verdict_from_draft"]
    assert set(planted) == set(h4s.AXIS_NAMES)


def test_axis_summaries_are_recomputed_from_the_cells() -> None:
    for name, scenario in ARTIFACT["scenarios"].items():
        cells = {tuple(c["choice"][a] for a in h4s.AXIS_NAMES): c for c in scenario["cells"]}
        assert len(cells) == ARTIFACT["n_cells"] == scenario["n_cells"]
        supported = sum(c["h4_supported"] for c in cells.values())
        assert supported == scenario["n_cells_h4_supported"]
        agrees = supported in (0, len(cells))
        assert scenario["verdict_is_the_same_in_every_cell"] is agrees
        assert (name in ARTIFACT["scenarios_where_every_cell_agrees"]) is agrees
        draft_key = tuple(h4s.DRAFT[a] for a in h4s.AXIS_NAMES)
        for i, axis in enumerate(h4s.AXIS_NAMES):
            summary = scenario["axes"][axis]
            by_level = {}
            anywhere = False
            for level in h4s.AXES[axis][1]:
                key = (*draft_key[:i], level, *draft_key[i + 1 :])
                by_level[level] = cells[key]["h4_supported"]
                n = sum(c["h4_supported"] for k, c in cells.items() if k[i] == level)
                assert summary["supported_cells_by_level"][level] == n
            for key in cells:
                verdicts = {
                    cells[(*key[:i], level, *key[i + 1 :])]["h4_supported"]
                    for level in h4s.AXES[axis][1]
                }
                anywhere = anywhere or len(verdicts) > 1
            assert summary["h4_supported_with_the_other_axes_at_draft"] == by_level
            assert summary["changes_verdict_from_draft"] is (len(set(by_level.values())) > 1)
            assert summary["changes_verdict_anywhere"] is anywhere
            if summary["changes_verdict_from_draft"]:
                assert anywhere


def test_uninformative_confidence_control_is_reported_as_it_reads() -> None:
    """A confidence that carries nothing is in the matrix, whatever the draft reading makes of
    it. The Chow rule is value-aware, so the recalibrated half does not need the confidence to
    say which answers are wrong; the artifact, not this test, carries the verdict."""
    control = ARTIFACT["scenarios"]["uninformative_confidence"]
    assert all(a["informative"] == 0.0 for a in control["answerers"].values())
    assert control["planted_axis"] is None
    assert isinstance(control["draft_reading"]["h4_supported"], bool)
    assert isinstance(control["draft_reading"]["recalibrated_half_holds"], bool)


# ---------------------------------------------------------------------------
# The scripted answers
# ---------------------------------------------------------------------------


def test_scripted_answers_are_deterministic_decimal_and_one_per_item(splits) -> None:
    dev, _ = splits
    answerer = h4s.SCENARIOS["two_of_three_abstain_with_small_errors"].answerers[1]
    first = h4s.scripted_predictions(answerer, dev, "s", "dev")
    again = h4s.scripted_predictions(answerer, dev, "s", "dev")
    assert [p.model_dump() for p in first] == [p.model_dump() for p in again]
    other = h4s.scripted_predictions(answerer, dev, "another", "dev")
    assert [p.model_dump() for p in first] != [p.model_dump() for p in other]
    assert [p.task_id for p in first] == [it.task_id for it in dev]
    n_abstained = 0
    for pred in first:
        assert pred.arm == "scripted" and pred.model_id.startswith("scripted:")
        if pred.abstained:
            n_abstained += 1
            assert pred.predicted_tax_brl is None and pred.confidence is None
            continue
        assert isinstance(pred.predicted_tax_brl, Decimal)
        assert pred.predicted_tax_brl == pred.predicted_tax_brl.quantize(Decimal("0.01"))
        assert pred.predicted_tax_brl >= 0
        assert pred.confidence is not None and 0.0 <= pred.confidence <= 1.0
    assert 0 < n_abstained < len(first)


def test_script_builds_only_dev_and_val_cal_and_reads_no_run_row() -> None:
    source = (ROOT / "scripts" / "h4_sensitivity.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    splits_built = [
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", None) == "generate_full_split"
        and isinstance(node.args[0], ast.Constant)
    ]
    assert sorted(splits_built) == ["dev", "val_cal"]
    code_strings = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    } - {ast.get_docstring(tree)}
    for text in code_strings:
        assert "withdrawn/" not in text and "llm_runs" not in text and "results/" not in text
    assert "frozen_access" not in source and "authorize" not in source
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "scripts/h4_sensitivity.py --write" in makefile
