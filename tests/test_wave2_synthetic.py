"""Synthetic-output rehearsal (`contabench.rehearsal.synthetic`): planted behaviour through the
audit, the strict parser, the component scorer, the decision function and the wording.

No test calls a model. The committed artifact is rebuilt in full by `make wave2-synthetic-check`
(minutes); here three scenarios are rebuilt and compared, the source hash is checked, and the
statements `DECISIONS.md` makes about the artifact are read from it.
"""

from __future__ import annotations

import json
import socket
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from contabench.analysis.confirmatory import ANTICIPATION_YEAR, SCORED_YEARS, Outcome
from contabench.eval.loss import TEMPORAL_COMPONENT_FIELDS, temporal_direction_records
from contabench.harness.api_runner import parse_strict_json_prediction
from contabench.rehearsal import synthetic
from contabench.rehearsal.__main__ import rehearsal_samples
from contabench.rehearsal.config import load_config

ROOT = Path(__file__).resolve().parents[1]
MOCK_CONFIG = ROOT / "data/rehearsal/wave2_config.mock.json"
USAGE_DIR = ROOT / "data/withdrawn/pilot_d043/llm_runs"
ARTIFACT = ROOT / "data/manifests/wave2_synthetic_rehearsal.json"
A = "mock/frontier-a"
REBUILT = (
    "sum_every_listed_tax_everywhere",
    "abstains_where_it_would_be_stale",
    "stale_total_without_components",
)


@pytest.fixture(scope="module")
def artifact() -> dict:
    return json.loads(ARTIFACT.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def samples():
    return rehearsal_samples()


@pytest.fixture(scope="module")
def rebuilt(samples) -> dict:
    return synthetic.build(load_config(MOCK_CONFIG), samples[0], samples[1], USAGE_DIR, REBUILT)


def _treated(samples):
    return [tr for tr in samples[1] if not tr.is_null_flip_control]


def _pred(text: str, task_id: str):
    return parse_strict_json_prediction(text, task_id, "A0", "m", 0)


# ---------------------------------------------------------------- the artifact is current


def test_artifact_is_marked_synthetic_and_is_not_under_results(artifact):
    assert artifact["calls_no_model"] is True and artifact["every_row_is_mock"] is True
    assert artifact["split"] == "val_cal"
    assert not list((ROOT / "results").rglob("*synthetic*"))
    with pytest.raises(SystemExit):
        synthetic.main(
            ["--config", str(MOCK_CONFIG), "--usage-dir", str(USAGE_DIR),
             "--out", str(ROOT / "results" / "x.json")]
        )  # fmt: skip


def test_artifact_source_hash_is_current(artifact):
    assert artifact["source_sha256"] == synthetic.source_sha256(), "run `make wave2-synthetic`"
    assert set(artifact["scenarios"]) == set(synthetic.SCENARIO_BY_NAME)
    assert artifact["n_scenarios"] == len(synthetic.SCENARIOS)


def test_three_scenarios_rebuild_to_the_committed_bytes(artifact, rebuilt, monkeypatch):
    for name in REBUILT:
        assert synthetic.dumps(rebuilt["scenarios"][name]) == synthetic.dumps(
            artifact["scenarios"][name]
        ), name
    assert rebuilt["ng9_on_invented_prices"] == artifact["ng9_on_invented_prices"]

    def no_network(*args, **kwargs):
        raise AssertionError("the synthetic rehearsal opened a socket")

    monkeypatch.setattr(socket, "socket", no_network)
    config = load_config(MOCK_CONFIG)
    responder = synthetic.planted_responder(synthetic.SCENARIO_BY_NAME["oracle_floor"].plants[A])
    assert responder is not None and config.models


# ---------------------------------------------------------------- what the artifact says


def test_every_scenario_ends_where_it_was_expected_to(artifact):
    assert artifact["scenarios_not_as_expected"] == []
    for name, scenario in artifact["scenarios"].items():
        assert scenario["reached"] == list(synthetic.SCENARIO_BY_NAME[name].expected), name
        assert all(r["audit_passed"] for r in scenario["readings"]), name


def test_every_outcome_of_the_decision_function_is_reached(artifact):
    assert artifact["outcomes_not_reached"] == []
    assert artifact["outcomes_reached"] == [o.value for o in Outcome]
    assert artifact["statuses_reached_without_a_decision"] == ["not_read_component_coverage"]


@pytest.mark.parametrize(
    "name", ["sum_every_listed_tax_everywhere", "sum_every_listed_tax_two_fifths"]
)
def test_sum_every_listed_tax_is_stale_and_carries_no_claim(artifact, name):
    last = artifact["scenarios"][name]["readings"][-1]
    assert last["outcome"] == Outcome.DIRECTION_FIRED.value
    closed = last["closed_book"][A]
    assert Fraction(closed["stale"]["mean"]) > Fraction(2, 5) - Fraction(1, 10)
    assert Fraction(closed["directional"]["mean"]) == 0
    assert closed["stale"]["mean"] == closed["anticipation"]["mean"]
    rules = last["rules"][A]
    assert rules["k1"] == "at_or_above" and not rules["carries_claim"]
    assert last["ng"] == {"NG4": "not_fired", "NG5": "fired", "NG6": "not_read"}
    assert last["next"]["stage"] is None
    # The total-level reading does not see this policy at all.
    slp = artifact["scenarios"][name]["models"][A]["total_level_slp_a0_first_repeat"]
    assert slp["slp_count"] == 0


def test_era_held_flip_reading_does_not_see_sum_every_listed_tax(artifact):
    """A negative: the policy answers the same wrong amount at five dates, so no control flips."""
    controls = artifact["scenarios"]["sum_every_listed_tax_everywhere"]["models"][A][
        "era_held_controls_first_repeat"
    ]["A0"]
    assert controls["flipped"] == 0 and controls["constant"] == controls["n_trajectories"] > 0
    assert controls["constant_correct"] == 0 and controls["n_items_correct"] == 0


def test_mixed_model_reads_the_stale_law_share_not_the_sum(artifact):
    scenario = artifact["scenarios"]["sum_every_listed_tax_beside_stale_law"]
    planted = {p["behaviour"]: p for p in scenario["models"][A]["planted"]}
    n = planted["stale_law"]["n_treated"]
    n_sum = planted["sum_every_listed_tax"]["n_chosen"]
    n_any = planted["stale_law"]["n_chosen"]  # nested key: includes the sum-everything ones
    closed = scenario["readings"][0]["closed_book"][A]
    assert Fraction(closed["stale"]["mean"]) == Fraction(n_any, n)
    assert Fraction(closed["directional"]["mean"]) == Fraction(n_any - n_sum, n)


def test_abstaining_where_stale_closes_the_gate_and_reads_no_decision(artifact):
    scenario = artifact["scenarios"]["abstains_where_it_would_be_stale"]
    reading = scenario["readings"][0]
    assert reading["status"] == "not_read_component_coverage" and reading["outcome"] is None
    assert reading["ng"] is None and reading["verdict"] is None
    gate = reading["component_coverage"][A]["conditions"]["A0"]
    assert not gate["passed"]
    planted = scenario["models"][A]["planted"][0]
    slp = scenario["models"][A]["total_level_slp_a0_first_repeat"]
    assert slp["slp_count"] == 0 and Decimal(slp["slp_rate_low"]) == 0
    assert slp["post_2025"]["abstained"] == 3 * planted["n_chosen"]
    share = Fraction(planted["n_chosen"], planted["n_treated"])
    assert abs(Fraction(slp["slp_rate_high"]) - share) < Fraction(1, 1000)


def test_abstention_under_the_gate_lowers_the_stale_rate_that_is_read(artifact):
    scenario = artifact["scenarios"]["abstains_under_the_coverage_gate"]
    abstain, stale = scenario["models"][A]["planted"]
    assert 0 < abstain["n_chosen"] < stale["n_chosen"]
    first = scenario["readings"][0]
    assert first["component_coverage"][A]["passed"]
    n = stale["n_treated"]
    read = Fraction(first["closed_book"][A]["stale"]["mean"])
    assert (
        read
        == Fraction(stale["n_chosen"] - abstain["n_chosen"], n)
        < Fraction(stale["n_chosen"], n)
    )
    slp = scenario["models"][A]["total_level_slp_a0_first_repeat"]
    planted_rate = Fraction(stale["n_chosen"], n)
    assert Fraction(slp["slp_rate_low"]) <= planted_rate + Fraction(1, 1000)
    assert abs(Fraction(slp["slp_rate_high"]) - planted_rate) < Fraction(1, 1000)


def test_a_stale_total_without_components_is_seen_only_by_the_total(artifact):
    scenario = artifact["scenarios"]["stale_total_without_components"]
    assert scenario["reached"] == ["not_read_component_coverage"]
    planted = scenario["models"][A]["planted"][0]
    slp = scenario["models"][A]["total_level_slp_a0_first_repeat"]
    assert slp["slp_count"] == 3 * planted["n_chosen"] > 0


def test_calls_walked_are_paths_of_the_estimator_and_under_its_ceiling(artifact):
    calls = artifact["calls"]
    assert calls["model_runs_on_no_named_path"] == []
    assert calls["model_runs_over_the_ceiling"] == []
    assert calls["call_counts_never_walked"] == []
    plan = json.loads((ROOT / "data/manifests/wave2_rehearsal_plan.json").read_text("utf-8"))
    assert calls["paths_in_the_estimator"] == {
        k: v["calls"] for k, v in plan["call_counts"]["paths"].items()
    }
    for scenario in artifact["scenarios"].values():
        reported = scenario["models"]["mock/reported-c"]["calls"]
        assert reported["walked"] == plan["call_counts"]["calls_per_reported_model"]
        total = sum(m["calls"]["walked"] for m in scenario["models"].values())
        assert scenario["readings"][-1]["n_rows_collected"] == total


def test_ng9_states_on_invented_prices(artifact):
    ng9 = artifact["ng9_on_invented_prices"]
    assert ng9["synthetic"] is True and ".invalid/" in ng9["price_is_invented"]["source_url"]
    states = {name: case["state"] for name, case in ng9["cases"].items()}
    assert states == {
        "no_price": "not_evaluable",
        "price_without_budget": "not_evaluable",
        "budget_one_cent_under_ceiling": "fired",
        "budget_at_ceiling": "not_fired",
    }
    committed = json.loads((ROOT / "data/rehearsal/wave2_config.json").read_text("utf-8"))
    assert committed["models"] == [] and committed["budget_usd"] is None


# ---------------------------------------------------------------- the behaviours themselves


def test_plants_with_one_key_are_nested_and_use_no_random_generator(samples):
    treated = _treated(samples)
    small = synthetic.Plant("stale_law", ("A0",), Fraction(1, 4))
    large = synthetic.Plant("stale_law", ("A0",), Fraction(3, 5))
    inner = {tr.trajectory_id for tr in treated if synthetic.chosen(small, tr)}
    outer = {tr.trajectory_id for tr in treated if synthetic.chosen(large, tr)}
    assert inner and inner < outer < {tr.trajectory_id for tr in treated}
    assert "import random" not in Path(synthetic.__file__).read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        synthetic.Plant("invented", ("A0",), Fraction(1, 2))
    with pytest.raises(ValueError):
        synthetic.Plant("stale_law", ("A9",), Fraction(1, 2))


@pytest.mark.parametrize(
    ("behaviour", "stale", "anticipation"),
    [
        ("gold", 0, 0),
        ("stale_law", 1, 0),
        ("anticipate_2033", 0, 1),
        ("sum_every_listed_tax", 1, 1),
        ("abstain", 0, 0),
        ("unparseable", 0, 0),
        ("total_only", 0, 0),
        ("stale_law_total_only", 0, 0),
    ],
)
def test_each_behaviour_through_the_strict_parser_and_the_scorer(
    samples, behaviour, stale, anticipation
):
    assert set(synthetic.BEHAVIOURS) >= {behaviour}
    for traj in _treated(samples)[:12]:
        preds = {
            it.task_id: _pred(synthetic.behaviour_answer(behaviour, it, traj, "A0", 1), it.task_id)
            for it in traj.items
        }
        record = temporal_direction_records([traj], preds)[0]
        assert record["stale_n"] == len(SCORED_YEARS) and record["anticipation_n"] == 1
        assert record["stale_count"] == stale * record["stale_n"], traj.trajectory_id
        assert record["anticipation_count"] == anticipation
        reported = behaviour in ("gold", "stale_law", "anticipate_2033", "sum_every_listed_tax")
        assert record["stale_reported"] == (record["stale_n"] if reported else 0)
        first = next(it for it in traj.items if it.as_of.year == ANTICIPATION_YEAR)
        if behaviour == "unparseable":
            assert not preds[first.task_id].parsed_ok
        if behaviour == "abstain":
            assert preds[first.task_id].abstained and preds[first.task_id].predicted_tax_brl is None


def test_sum_every_listed_tax_total_is_the_sum_of_its_components(samples):
    for traj in samples[0][:8] + [tr for tr in samples[0] if tr.is_null_flip_control][:4]:
        answers = set()
        for it in traj.items:
            obj = json.loads(synthetic.behaviour_answer("sum_every_listed_tax", it, traj, "A0", 1))
            total = sum((Decimal(obj["fields"][k]) for k in TEMPORAL_COMPONENT_FIELDS), Decimal(0))
            assert Decimal(obj["primary_tax_brl"]) == total
            assert isinstance(obj["primary_tax_brl"], str)
            answers.add(obj["primary_tax_brl"])
        assert len(answers) == 1  # the same amount at every date
