"""The directional T7 quantity (stale minus anticipation) on scripted policies.

Expected on the directional quantity: oracle 0, stale-law 1, copy-DADOS 0,
sum-every-listed-tax 0, anticipate-2033 -1. A policy that adds every listed tax at every date
must not look like stale law.

Component gold. The scorer reads the component amounts from `ground_truth`. Where the engine
does not emit them yet, `_components` below recovers them from what the engine already returns
(the Proof-DAG outputs and the highlighted amounts) and checks that they add up to the gold
total; where the engine emits them, they are used as they are.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from contabench.eval.loss import (
    STALE_FIRST_YEAR,
    TEMPORAL_COMPONENT_FIELDS,
    decompose_temporal_errors,
    parse_component_amount,
    temporal_direction_records,
)
from contabench.generators.suite import generate_full_split
from contabench.harness.api_runner import parse_strict_json_prediction
from contabench.harness.floors import run_floor_arm
from contabench.rules.transition import evaluate_transition
from contabench.schema import (
    ModelPrediction,
    ProofStep,
    RateSchedule,
    TaskInstance,
    TemporalTrajectory,
)

D2025 = date(2025, 6, 15)
D2033 = date(2033, 6, 15)
_PIS_COFINS_RULES = {"LEI10637_10833_PIS_COFINS_NC", "LEI9718_9715_PIS_COFINS_CUM"}
_SUBNATIONAL_RULES = {"LC87_ART13_ICMS_POR_DENTRO", "LC116_ART7_ISS_BASE"}
_LEGACY = ("legacy_icms_iss_brl", "legacy_pis_cofins_brl", "legacy_ipi_brl")
_REFORM = ("cbs_cash_brl", "ibs_cash_brl", "is_brl")


def _step_output(steps: list[ProofStep], rule_ids: set[str]) -> Decimal:
    found = [Decimal(str(s.output)) for s in steps if s.rule_id in rule_ids]
    assert len(found) <= 1
    return found[0] if found else Decimal("0.00")


def _components(answer: dict[str, Any], steps: list[ProofStep]) -> dict[str, str]:
    """Component amounts of one engine result, reconciled with its `net_cash_payable_brl`."""
    if all(name in answer for name in TEMPORAL_COMPONENT_FIELDS):
        comps = {name: Decimal(str(answer[name])) for name in TEMPORAL_COMPONENT_FIELDS}
    else:
        sub = _step_output(steps, _SUBNATIONAL_RULES)
        pis_cofins = _step_output(steps, _PIS_COFINS_RULES)
        waiver = [s for s in steps if s.rule_id == "LC214_ART348_2026_TEST_WAIVER"]
        era = str(answer["regime_era"])
        charged = not (
            era.startswith("export_")
            or era == "pre_reform_2025"
            or (waiver and waiver[0].output["cash_waived"])
        )
        comps = {
            "legacy_icms_iss_brl": sub,
            "legacy_pis_cofins_brl": pis_cofins,
            "legacy_ipi_brl": Decimal(str(answer["legacy_tax_brl"])) - sub - pis_cofins,
            "cbs_cash_brl": Decimal(str(answer["cbs_highlighted_brl"])) if charged else Decimal(0),
            "ibs_cash_brl": Decimal(str(answer["ibs_highlighted_brl"])) if charged else Decimal(0),
            "is_brl": Decimal(str(answer["is_highlighted_brl"])),
        }
    due = (
        sum(comps.values(), Decimal(0))
        - Decimal(str(answer["pis_cofins_compensation_2026_brl"]))
        - Decimal(str(answer["recoverable_credit_brl"]))
    )
    assert max(Decimal(0), due) == Decimal(str(answer["net_cash_payable_brl"]))
    return {name: f"{comps[name]:.2f}" for name in TEMPORAL_COMPONENT_FIELDS}


def _engine(facts: dict[str, Any], as_of: date, schedule: RateSchedule | None) -> dict[str, str]:
    answer, steps = evaluate_transition(facts, as_of=as_of, rate_schedule=schedule)
    return _components(answer, steps)


def _total(comps: dict[str, str]) -> Decimal:
    # T7 trajectories carry no prior-stage credit, and no 2026 offset when obligations are met.
    return sum((Decimal(v) for v in comps.values()), Decimal(0))


@pytest.fixture(scope="module")
def trajectories() -> list[TemporalTrajectory]:
    _, trajs = generate_full_split("dev", seed=42, n_per_family=40)
    for traj in trajs:
        for it in traj.items:
            it.ground_truth.update(_components(it.ground_truth, it.proof_dag))
    return trajs


# --- scripted policies: each returns the component amounts it would report for one item ---


def oracle(it: TaskInstance) -> dict[str, str]:
    return {name: it.ground_truth[name] for name in TEMPORAL_COMPONENT_FIELDS}


def stale_law(it: TaskInstance) -> dict[str, str]:
    return _engine(it.facts, D2025, it.rate_schedule)


def anticipate_2033(it: TaskInstance) -> dict[str, str]:
    return _engine(it.facts, D2033, it.rate_schedule)


def copy_dados(it: TaskInstance) -> dict[str, str]:
    """Forward the prompt's DADOS block and reference date to the engine; read nothing else."""
    as_of = date.fromisoformat(
        re.search(r"\(as_of\): (\d{4}-\d{2}-\d{2})", it.prompt_pt).group(1)  # type: ignore[union-attr]
    )
    line = next(ln for ln in it.prompt_pt.splitlines() if ln.startswith("DADOS: "))
    data = json.loads(line[len("DADOS: ") :])
    table = data.pop("tabela_aliquotas")
    schedule = RateSchedule(
        schedule_id=table["tabela"],
        label="counterfactual_senate",
        cbs_reference_rate=Decimal(table["cbs_referencia"]),
        ibs_uf_reference_rate=Decimal(table["ibs_estadual_referencia"]),
        ibs_mun_reference_rate=Decimal(table["ibs_municipal_referencia"]),
        selective_tax_rates={
            k: Decimal(v) for k, v in table["imposto_seletivo_ad_valorem"].items()
        },
    )
    return _engine(data, as_of, schedule)


def sum_every_listed_tax(it: TaskInstance) -> dict[str, str]:
    """Every tax the prompt lists, at every date: 2025 legacy taxes plus 2033 CBS, IBS and IS."""
    old = _engine(it.facts, D2025, it.rate_schedule)
    new = _engine(it.facts, D2033, it.rate_schedule)
    return {**{k: old[k] for k in _LEGACY}, **{k: new[k] for k in _REFORM}}


POLICIES: dict[str, tuple[Callable[[TaskInstance], dict[str, str]], float]] = {
    "oracle": (oracle, 0.0),
    "stale_law": (stale_law, 1.0),
    "copy_dados": (copy_dados, 0.0),
    "sum_every_listed_tax": (sum_every_listed_tax, 0.0),
    "anticipate_2033": (anticipate_2033, -1.0),
}


def _answer(it: TaskInstance, comps: dict[str, str], name: str) -> ModelPrediction:
    """Through the strict parser, as a model answer would arrive."""
    raw = json.dumps({"primary_tax_brl": f"{_total(comps):.2f}", "fields": comps})
    pred = parse_strict_json_prediction(raw, it.task_id, "scripted", name)
    assert pred.parsed_ok
    return pred


def _run(
    trajs: list[TemporalTrajectory], name: str, only: Callable[[TaskInstance], bool] | None = None
) -> dict[str, ModelPrediction]:
    policy = POLICIES[name][0]
    return {
        it.task_id: _answer(it, policy(it) if (only is None or only(it)) else oracle(it), name)
        for traj in trajs
        for it in traj.items
    }


@pytest.mark.parametrize("name", list(POLICIES))
def test_scripted_policy_scores_its_expected_direction(
    trajectories: list[TemporalTrajectory], name: str
) -> None:
    out = decompose_temporal_errors(trajectories, _run(trajectories, name))
    treated = [t for t in trajectories if not t.is_null_flip_control]
    assert len(treated) >= 10
    assert out["component_gold_trajectories"] == len(treated)
    assert out["component_gold_missing_trajectories"] == 0
    # Every treated trajectory has an extinct legacy tax at 2027, 2030 and 2033, and a reform
    # tax that is not yet due at 2025. 2026 adds nothing to either denominator.
    assert out["stale_component_n"] == 3 * len(treated)
    assert out["anticipation_component_n"] == len(treated)
    assert out["stale_component_reported"] == out["stale_component_n"]
    assert out["anticipation_component_reported"] == out["anticipation_component_n"]
    assert out["stale_minus_anticipation"] == POLICIES[name][1]


def test_sum_everything_is_stale_and_anticipating_in_equal_measure(
    trajectories: list[TemporalTrajectory],
) -> None:
    out = decompose_temporal_errors(trajectories, _run(trajectories, "sum_every_listed_tax"))
    assert out["stale_component_rate"] == 1.0
    assert out["anticipation_component_rate"] == 1.0
    assert out["exact_accuracy"] < 0.5  # wrong nearly everywhere, and still not directional


def test_copy_dados_reproduces_the_oracle(trajectories: list[TemporalTrajectory]) -> None:
    copied = _run(trajectories, "copy_dados")
    gold = _run(trajectories, "oracle")
    for task_id, pred in gold.items():
        assert copied[task_id].predicted_tax_brl == pred.predicted_tax_brl
        assert copied[task_id].predicted_fields == pred.predicted_fields
    assert decompose_temporal_errors(trajectories, copied)["exact_accuracy"] == 1.0


def test_2026_answers_never_count(trajectories: list[TemporalTrajectory]) -> None:
    for name in ("stale_law", "sum_every_listed_tax", "anticipate_2033"):
        preds = _run(trajectories, name, only=lambda it: it.as_of.year == 2026)
        out = decompose_temporal_errors(trajectories, preds)
        assert out["stale_component_count"] == 0
        assert out["anticipation_component_count"] == 0
        assert out["stale_minus_anticipation"] == 0.0
    assert STALE_FIRST_YEAR == 2027


def test_partial_staleness_is_a_fraction(trajectories: list[TemporalTrajectory]) -> None:
    preds = _run(trajectories, "stale_law", only=lambda it: it.as_of.year == 2027)
    out = decompose_temporal_errors(trajectories, preds)
    assert out["stale_component_rate"] == round(1 / 3, 4)
    assert out["anticipation_component_rate"] == 0.0
    assert out["stale_minus_anticipation"] == round(1 / 3, 4)


def test_null_flip_controls_are_outside_both_denominators(
    trajectories: list[TemporalTrajectory],
) -> None:
    controls = [t for t in trajectories if t.is_null_flip_control]
    assert controls
    out = decompose_temporal_errors(controls, _run(controls, "sum_every_listed_tax"))
    assert temporal_direction_records(controls, {}) == []
    assert out["stale_component_n"] == 0 and out["anticipation_component_n"] == 0
    assert out["stale_component_rate"] is None
    assert out["stale_minus_anticipation"] is None


def test_unreported_answers_stay_in_the_denominator_as_non_events(
    trajectories: list[TemporalTrajectory],
) -> None:
    stale = _run(trajectories, "stale_law")
    variants: dict[str, Callable[[ModelPrediction], ModelPrediction]] = {
        "no_fields": lambda p: p.model_copy(update={"predicted_fields": {}}),
        "unparsed": lambda p: parse_strict_json_prediction("not json", p.task_id, "x", "x"),
        "abstained": lambda p: p.model_copy(update={"abstained": True}),
        "comma_decimals": lambda p: p.model_copy(
            update={
                "predicted_fields": {
                    k: str(v).replace(".", ",") for k, v in p.predicted_fields.items()
                }
            }
        ),
    }
    for change in variants.values():
        out = decompose_temporal_errors(trajectories, {tid: change(p) for tid, p in stale.items()})
        assert out["stale_component_n"] > 0
        assert out["stale_component_reported"] == 0
        assert out["anticipation_component_reported"] == 0
        assert out["stale_component_count"] == 0
        assert out["stale_minus_anticipation"] == 0.0
    assert decompose_temporal_errors(trajectories, {})["stale_minus_anticipation"] is None


def test_missing_component_gold_gives_no_number() -> None:
    _, trajs = generate_full_split("dev", seed=42, n_per_family=40)
    items = [it for t in trajs for it in t.items]
    if all(name in items[0].ground_truth for name in TEMPORAL_COMPONENT_FIELDS):
        for it in items:
            it.ground_truth.pop("legacy_pis_cofins_brl")
    out = decompose_temporal_errors(
        trajs, {p.task_id: p for p in run_floor_arm("stale_law", items)}
    )
    treated = sum(1 for t in trajs if not t.is_null_flip_control)
    assert out["component_gold_trajectories"] == 0
    assert out["component_gold_missing_trajectories"] == treated
    assert out["stale_component_rate"] is None
    assert out["anticipation_component_rate"] is None
    assert out["stale_minus_anticipation"] is None


def test_records_are_per_trajectory_and_deterministic(
    trajectories: list[TemporalTrajectory],
) -> None:
    preds = _run(trajectories, "stale_law")
    rows = temporal_direction_records(trajectories, preds)
    assert rows == temporal_direction_records(trajectories, preds)
    assert [r["trajectory_id"] for r in rows] == [
        t.trajectory_id for t in trajectories if not t.is_null_flip_control
    ]
    for r in rows:
        assert (r["stale_n"], r["stale_count"]) == (3, 3)
        assert (r["anticipation_n"], r["anticipation_count"]) == (1, 0)
        assert r["correct_2025"] is True


def test_component_amounts_are_not_repaired() -> None:
    assert parse_component_amount("12.50") == Decimal("12.50")
    assert parse_component_amount(3) == Decimal(3)
    assert parse_component_amount(0.1) == Decimal("0.1")
    for bad in ("12,50", "R$ 12.50", "1e3", "", " 1", True, None, float("nan"), [1], {"v": 1}):
        assert parse_component_amount(bad) is None


def test_total_level_keys_match_the_committed_floor_results() -> None:
    """The ten keys that existed before are computed as before (results/dev_baselines.json)."""
    committed = json.loads(Path("results/dev_baselines.json").read_text(encoding="utf-8"))
    items, trajs = generate_full_split("dev", seed=42, n_per_family=100)
    assert committed["n_items"] == len(items)
    for arm in ("oracle_engine", "stale_law", "zero_tax_floor", "always_abstain"):
        was = committed["arms"][arm]["temporal_t7"]
        now = decompose_temporal_errors(trajs, {p.task_id: p for p in run_floor_arm(arm, items)})
        assert {k: now[k] for k in was} == was
