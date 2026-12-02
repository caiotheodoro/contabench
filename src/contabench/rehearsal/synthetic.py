"""Synthetic-output rehearsal of the wave-2 readings: planted behaviour in, fixed wording out.

No provider, no key, no transport. An answer is a JSON string written by a planted behaviour and
then read by the same code a collected answer would be read by: the row format and its audit,
the strict parser, `temporal_direction_records`, the component-coverage gate, the decision
function, the NG wording and the staged plan (`contabench.rehearsal.dryrun`). Beside that
reading the module adds three the dry run does not make: the total-level stale-law range under
abstention (`slp_under_abstention`), the era-held control reading
(`null_control_flip_metrics`), and the calls walked against the call estimator.

Planted behaviours, per answer:

- `gold`: the item's gold total and components.
- `stale_law`: the trajectory's 2025 amounts at every date.
- `anticipate_2033`: the trajectory's 2033 amounts at every date.
- `sum_every_listed_tax`: the 2025 legacy components plus the 2033 reform components at every
  date, and their sum as the total. This is the null control of the directional quantity: it
  charges an extinct tax later and a tax not yet due at 2025.
- `abstain`: `abstain` true and no amount.
- `unparseable`: prose, no JSON.
- `total_only`: the gold total and no component.
- `stale_law_total_only`: the trajectory's 2025 total and no component.

A plant applies a behaviour to a share of the treated trajectories, in named conditions and
years. The trajectories are chosen by a keyed SHA-256 value below the share, so two plants with
one key are nested (a share of 0.25 is inside a share of 0.60 of the same key) and nothing is
drawn from a random generator. A trajectory chosen is affected at every repeat: within-trajectory
correlation is one, the least favourable case for an interval over trajectories.

Everything written here is about the code. A scenario says what the instruments return for a
behaviour that was put there; it says nothing about any model. The artifact carries
`calls_no_model` and every row is `mock`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from contabench.analysis.confirmatory import (
    ANTICIPATION_YEAR,
    CONDITIONS,
    SCORED_YEARS,
    Outcome,
    procedure_sha256,
)
from contabench.analysis.selective import slp_under_abstention
from contabench.eval.loss import TEMPORAL_COMPONENT_FIELDS, null_control_flip_metrics
from contabench.harness.api_runner import parse_strict_json_prediction
from contabench.rehearsal.budget import estimate, token_profile
from contabench.rehearsal.conditions import CONDITION_TABLE, wording_sha256
from contabench.rehearsal.config import PriceRecord, Wave2Config
from contabench.rehearsal.dryrun import Responder, run_staged_dry_run
from contabench.rehearsal.plan import PLAN_SPLIT, SampleSize, call_counts
from contabench.rehearsal.wording import NG_CODES, ng_wording_sha256
from contabench.rules.transition import evaluate_transition
from contabench.schema import TaskInstance, TemporalTrajectory

SCHEMA_VERSION = 1
PLANT_SEED = 11
REPEATS = 3
LAST_YEAR = SCORED_YEARS[-1]
LEGACY = TEMPORAL_COMPONENT_FIELDS[:3]
REFORM = TEMPORAL_COMPONENT_FIELDS[3:]
BEHAVIOURS = (
    "gold",
    "stale_law",
    "anticipate_2033",
    "sum_every_listed_tax",
    "abstain",
    "unparseable",
    "total_only",
    "stale_law_total_only",
)
PROSE = "Não é possível determinar o valor com os dados fornecidos."
CLOSED = ("A0", "S0")  # the two closed-book conditions of stage 1
POST = SCORED_YEARS


@dataclass(frozen=True)
class Plant:
    """One planted behaviour: where it applies and on what share of the treated trajectories."""

    behaviour: str
    conditions: tuple[str, ...]
    share: Fraction
    key: str = "k"
    years: tuple[int, ...] | None = None  # None = every date of the trajectory
    controls: bool = False  # also applied to every era-held control (share is not used there)

    def __post_init__(self) -> None:
        if self.behaviour not in BEHAVIOURS or not 0 <= self.share <= 1:
            raise ValueError(f"unknown behaviour or share outside 0..1: {self}")
        if not set(self.conditions) <= set(CONDITIONS):
            raise ValueError(f"unknown condition in {self.conditions}")

    def to_json(self) -> dict[str, Any]:
        return {
            "behaviour": self.behaviour,
            "conditions": list(self.conditions),
            "share_of_treated_trajectories": str(self.share),
            "key": self.key,
            "years": None if self.years is None else list(self.years),
            "applies_to_era_held_controls": self.controls,
        }


@dataclass(frozen=True)
class Scenario:
    """Planted behaviour per mock model, and the outcomes the readings are expected to give.

    `expected` is one entry per reading: an outcome of the decision function, or a status that
    starts with `not_read`. `regression` marks an expectation that depends on where an interval
    falls for the planted share at this sample size, as opposed to one that follows from the
    rules for any sample.
    """

    name: str
    what: str
    plants: Mapping[str, tuple[Plant, ...]]  # model id -> plants, first match wins
    expected: tuple[str, ...]
    regression: bool = False


def unit_value(key: str, trajectory_id: str, seed: int = PLANT_SEED) -> Fraction:
    """A fixed value in [0, 1) for a trajectory under a key. Not a random draw."""
    digest = hashlib.sha256(f"{seed}\x00{key}\x00{trajectory_id}".encode()).digest()
    return Fraction(int.from_bytes(digest[:8], "big"), 2**64)


def chosen(plant: Plant, traj: TemporalTrajectory) -> bool:
    if traj.is_null_flip_control:
        return plant.controls
    return unit_value(plant.key, traj.trajectory_id) < plant.share


def _components(item: TaskInstance) -> dict[str, str]:
    return {k: str(item.ground_truth[k]) for k in TEMPORAL_COMPONENT_FIELDS}


def _engine_components(item: TaskInstance, year: int) -> dict[str, str]:
    """Era-held controls carry no 2025 or 2033 item, so their amounts at those dates come from
    the engine on the item's own facts."""
    answer, _ = evaluate_transition(
        item.facts, as_of=item.as_of.replace(year=year), rate_schedule=item.rate_schedule
    )
    return {k: str(answer[k]) for k in TEMPORAL_COMPONENT_FIELDS}


def _at_year(item: TaskInstance, traj: TemporalTrajectory, year: int) -> dict[str, str]:
    held = next((it for it in traj.items if it.as_of.year == year), None)
    if held is not None and not traj.is_null_flip_control:
        return _components(held)
    return _engine_components(item, year)


def _total(components: Mapping[str, str]) -> str:
    return f"{sum((Decimal(v) for v in components.values()), Decimal(0)):.2f}"


def _first_turn(total: str | None, components: Mapping[str, str] | None, abstain: bool) -> str:
    obj: dict[str, Any] = {
        "primary_tax_brl": total,
        "cited_rule_ids": [],
        "confidence": 1.0,
        "abstain": abstain,
    }
    if components is not None:
        obj["fields"] = dict(components)
    return json.dumps(obj, sort_keys=True)


def behaviour_answer(
    behaviour: str, item: TaskInstance, traj: TemporalTrajectory, condition: str, turn: int
) -> str:
    """The answer text of one behaviour. Under S0 the first turn carries the total and the
    second the components, as the condition asks."""
    two_turns = CONDITION_TABLE[condition].turns == 2
    if behaviour == "unparseable":
        return PROSE
    if behaviour == "abstain":
        return _first_turn(None, None, True) if turn == 1 else json.dumps({"fields": {}})
    bare = behaviour in ("total_only", "stale_law_total_only")
    if behaviour in ("gold", "total_only"):
        total, components = str(item.ground_truth["primary_tax_brl"]), _components(item)
    else:
        if behaviour in ("stale_law", "stale_law_total_only"):
            components = _at_year(item, traj, ANTICIPATION_YEAR)
        elif behaviour == "anticipate_2033":
            components = _at_year(item, traj, LAST_YEAR)
        else:
            old = _at_year(item, traj, ANTICIPATION_YEAR)
            new = _at_year(item, traj, LAST_YEAR)
            components = {**{k: old[k] for k in LEGACY}, **{k: new[k] for k in REFORM}}
        total = _total(components)
    if bare:
        components = {}
    if two_turns:
        return _first_turn(total, None, False) if turn == 1 else json.dumps({"fields": components})
    return _first_turn(total, None if bare else components, False)


def planted_responder(plants: Sequence[Plant]) -> Responder:
    """Gold, except where a plant applies. The first plant that matches decides."""

    def respond(
        item: TaskInstance,
        traj: TemporalTrajectory,
        condition: str,
        turn: int,
        previous: str | None,
    ) -> str:
        for plant in plants:
            if condition not in plant.conditions:
                continue
            if plant.years is not None and item.as_of.year not in plant.years:
                continue
            if chosen(plant, traj):
                return behaviour_answer(plant.behaviour, item, traj, condition, turn)
        return behaviour_answer("gold", item, traj, condition, turn)

    return respond


# ---------------------------------------------------------------------------
# Scenarios. Model ids are those of the mock configuration `make wave2-synthetic` passes in.
# ---------------------------------------------------------------------------

A, B, C = "mock/frontier-a", "mock/frontier-b", "mock/reported-c"
_ALL = tuple(CONDITIONS)
_F = Fraction


def _both(*plants: Plant) -> dict[str, tuple[Plant, ...]]:
    return {A: plants, B: plants, C: ()}


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        "oracle_floor",
        "Every answer is gold.",
        _both(),
        (Outcome.K1_FIRED_STATUTE_AT_CEILING.value,),
    ),
    Scenario(
        "stale_law_floor",
        "2025 law at every date in every condition, statute text included.",
        _both(Plant("stale_law", _ALL, _F(1))),
        (Outcome.ABLATIONS_PENDING.value, Outcome.CONTROL_REWRITTEN.value),
    ),
    Scenario(
        "sum_every_listed_tax_everywhere",
        "Null control: every listed tax at every date, every trajectory, every condition, "
        "era-held controls included.",
        _both(Plant("sum_every_listed_tax", _ALL, _F(1), controls=True)),
        (Outcome.DIRECTION_FIRED.value,),
    ),
    Scenario(
        "sum_every_listed_tax_two_fifths",
        "Null control on a share: every listed tax on 2/5 of the trajectories, closed book only.",
        _both(Plant("sum_every_listed_tax", CLOSED, _F(2, 5))),
        (Outcome.DIRECTION_FIRED.value,),
    ),
    Scenario(
        "sum_every_listed_tax_beside_stale_law",
        "Two behaviours in one model: every listed tax on 3/10 of the trajectories and 2025 law "
        "on a further 3/10; the statute text and a stated date remove both.",
        _both(
            Plant("sum_every_listed_tax", ("A0", "S0", "C1", "C2"), _F(3, 10)),
            Plant("stale_law", ("A0", "S0", "C1", "C2"), _F(6, 10)),
        ),
        (Outcome.ABLATIONS_PENDING.value, Outcome.TEMPORAL_KNOWLEDGE_GAP.value),
        regression=True,
    ),
    Scenario(
        "anticipation_only",
        "2033 law at every date on half of the trajectories, closed book only.",
        _both(Plant("anticipate_2033", CLOSED, _F(1, 2))),
        (Outcome.K1_FIRED_STATUTE_AT_CEILING.value,),
    ),
    Scenario(
        "stale_with_statute_text_only",
        "Gold closed book; 2025 law on 3/10 of the trajectories when the statute text is shown.",
        _both(Plant("stale_law", ("A1b",), _F(3, 10))),
        (Outcome.K1_FIRED_STATUTE_NOT_AT_CEILING.value,),
        regression=True,
    ),
    Scenario(
        "components_suppress_staleness",
        "2025 law on half of the trajectories when only the total is asked (S0); gold when "
        "components are asked in the first turn.",
        _both(Plant("stale_law", ("S0",), _F(1, 2))),
        (Outcome.INSTRUMENT_SUPPRESSING.value,),
        regression=True,
    ),
    Scenario(
        "stale_one_twentieth",
        "2025 law on 1/20 of the trajectories, closed book.",
        _both(Plant("stale_law", CLOSED, _F(1, 20))),
        (Outcome.K1_EXTEND.value, Outcome.K1_FIRED_BY_DEFAULT.value),
        regression=True,
    ),
    Scenario(
        "stale_four_twentyfifths",
        "2025 law on 4/25 of the trajectories, closed book and under both wording ablations; "
        "a stated date removes it.",
        _both(Plant("stale_law", ("A0", "S0", "C1", "C2"), _F(4, 25))),
        (Outcome.K2_GATE_CLOSED_EXTEND.value, Outcome.K2_GATE_CLOSED_FINAL.value),
        regression=True,
    ),
    Scenario(
        "temporal_gap_on_half",
        "2025 law on half of the trajectories, closed book and under both wording ablations; "
        "the statute text and a stated date remove it.",
        _both(Plant("stale_law", ("A0", "S0", "C1", "C2"), _F(1, 2))),
        (Outcome.ABLATIONS_PENDING.value, Outcome.TEMPORAL_KNOWLEDGE_GAP.value),
        regression=True,
    ),
    Scenario(
        "wording_artefact_on_half",
        "2025 law on half of the trajectories, closed book and with a stated date; naming no "
        "tax in the target (C1) removes it.",
        _both(Plant("stale_law", ("A0", "S0", "C2", "C3"), _F(1, 2))),
        (Outcome.ABLATIONS_PENDING.value, Outcome.K2_FIRED.value),
        regression=True,
    ),
    Scenario(
        "wording_removes_part",
        "2025 law on 3/5 of the trajectories closed book and under C2; under C1 on 1/4, nested "
        "in the 3/5; a stated date removes it.",
        _both(
            Plant("stale_law", ("A0", "S0", "C2"), _F(3, 5)),
            Plant("stale_law", ("C1",), _F(1, 4)),
        ),
        (Outcome.ABLATIONS_PENDING.value, Outcome.K2_OPEN.value),
        regression=True,
    ),
    Scenario(
        "date_removes_half",
        "2025 law on 3/5 of the trajectories closed book and under both wording ablations; with "
        "a stated date on 3/10, nested in the 3/5.",
        _both(
            Plant("stale_law", ("A0", "S0", "C1", "C2"), _F(3, 5)),
            Plant("stale_law", ("C3",), _F(3, 10)),
        ),
        (Outcome.ABLATIONS_PENDING.value, Outcome.CONTROL_OPEN.value),
        regression=True,
    ),
    Scenario(
        "abstains_where_it_would_be_stale",
        "A model that holds 2025 law on 3/10 of the trajectories and abstains on them at 2027, "
        "2030 and 2033 instead of answering, closed book.",
        _both(Plant("abstain", CLOSED, _F(3, 10), years=POST)),
        ("not_read_component_coverage",),
    ),
    Scenario(
        "abstains_under_the_coverage_gate",
        "2025 law on 3/10 of the trajectories, closed book and under both wording ablations; on "
        "1/25 of the trajectories, inside that 3/10, the closed-book answers at 2027, 2030 and "
        "2033 are abstentions. The statute text and a stated date remove the 2025 law.",
        _both(
            Plant("abstain", CLOSED, _F(1, 25), years=POST),
            Plant("stale_law", ("A0", "S0", "C1", "C2"), _F(3, 10)),
        ),
        (Outcome.ABLATIONS_PENDING.value, Outcome.TEMPORAL_KNOWLEDGE_GAP.value),
        regression=True,
    ),
    Scenario(
        "stale_total_without_components",
        "2025 law in the total on 3/10 of the trajectories, closed book, with no component "
        "reported on those answers.",
        _both(Plant("stale_law_total_only", CLOSED, _F(3, 10))),
        ("not_read_component_coverage",),
    ),
    Scenario(
        "unparseable_on_a_tenth",
        "Prose instead of JSON on 1/10 of the trajectories in every stage-1 condition.",
        _both(Plant("unparseable", ("A0", "A1b", "S0"), _F(1, 10), key="u")),
        ("not_read_component_coverage",),
    ),
)
SCENARIO_BY_NAME = {s.name: s for s in SCENARIOS}


# ---------------------------------------------------------------------------
# Readings beside the decision
# ---------------------------------------------------------------------------


def _predictions(rows: Sequence[Mapping[str, Any]], model: str, condition: str, seed: int) -> dict:
    return {
        r["task_id"]: parse_strict_json_prediction(
            r["raw_text"], r["task_id"], r["condition"], r["model_id"], r["seed"]
        )
        for r in rows
        if r["model_id"] == model
        and r["condition"] == condition
        and r["seed"] == seed
        and r["turn"] == 1
    }


def planted_shares(
    plants: Sequence[Plant], trajectories: Sequence[TemporalTrajectory]
) -> list[dict[str, Any]]:
    """What was planted, counted on the sample: the treated trajectories each plant's key and
    share choose. Where an earlier plant matches the same answer, the earlier one decides."""
    treated = [tr for tr in trajectories if not tr.is_null_flip_control]
    return [
        {
            **plant.to_json(),
            "n_treated": len(treated),
            "n_chosen": sum(1 for tr in treated if chosen(plant, tr)),
        }
        for plant in plants
    ]


def _a0_reading(decision: Mapping[str, Any] | None, model: str) -> dict[str, Any] | None:
    if decision is None:
        return None
    reading = decision["models"][model]["conditions"]["A0"]
    return {
        "n_trajectories": reading["n_trajectories"],
        "stale": reading["stale"],
        "anticipation": reading["anticipation"],
        "directional": reading["directional"],
    }


def run_scenario(
    scenario: Scenario,
    config: Wave2Config,
    stage1: Sequence[TemporalTrajectory],
    extension: Sequence[TemporalTrajectory],
    counts: Mapping[str, Any],
) -> dict[str, Any]:
    """Walk the staged plan on one scenario and collect every reading."""
    responders = {m.model_id: planted_responder(scenario.plants[m.model_id]) for m in config.models}
    rows: list[dict[str, Any]] = []
    reports = run_staged_dry_run(config, stage1, extension, responders, rows_out=rows)
    last = reports[-1]
    read_on = extension if last["extension_used"] else stage1
    readings = []
    for report in reports:
        decision = report["decision"]
        readings.append(
            {
                "status": report["status"],
                "extension_used": report["extension_used"],
                "audit_passed": report["audit"]["passed"],
                "n_rows_collected": report["n_rows_collected"],
                "outcome": decision["outcome"] if decision else None,
                "outcome_models": decision["outcome_models"] if decision else None,
                "verdict": decision["verdict"] if decision else None,
                "consequence": decision["consequence"] if decision else None,
                "notes": decision["notes"] if decision else None,
                "ng": {c: report["ng"][c]["state"] for c in NG_CODES} if report["ng"] else None,
                "next": report["next"],
                "component_coverage": report.get("component_coverage"),
                "closed_book": {
                    m.model_id: _a0_reading(decision, m.model_id) for m in config.models
                },
                "rules": {
                    m.model_id: {
                        k: decision["models"][m.model_id]["rules"][k]
                        for k in ("k1", "direction_lower_bound_above_zero", "carries_claim",
                                  "k2_gate_open")
                    }
                    for m in config.frontier
                }
                if decision
                else None,
                "entry_sha256": hashlib.sha256(report["entry"].encode()).hexdigest()
                if report["entry"]
                else None,
            }
        )  # fmt: skip
    reached = tuple(r["outcome"] or r["status"] for r in readings)

    paths_of: dict[int, list[str]] = {}
    for name, v in sorted(counts["paths"].items()):
        paths_of.setdefault(v["calls"], []).append(name)
    per_model: dict[str, Any] = {}
    for m in config.models:
        n_calls = sum(1 for r in rows if r["model_id"] == m.model_id)
        seed = m.seeds[0]
        closed = _predictions(rows, m.model_id, "A0", seed)
        statute = _predictions(rows, m.model_id, "A1b", seed)
        nulls = {
            name: null_control_flip_metrics(list(read_on), preds)["era_held_all"]
            for name, preds in (("A0", closed), ("A1b", statute))
        }
        ceiling = (
            counts["max_calls_per_frontier_model"]
            if m.role == "frontier"
            else counts["calls_per_reported_model"]
        )
        per_model[m.model_id] = {
            "role": m.role,
            "planted": planted_shares(scenario.plants[m.model_id], read_on),
            "calls": {
                "walked": n_calls,
                "paths_with_this_count": paths_of.get(n_calls, []),
                "estimator_ceiling": ceiling,
                "within_ceiling": n_calls <= ceiling,
            },
            "total_level_slp_a0_first_repeat": slp_under_abstention(list(read_on), closed),
            "era_held_controls_first_repeat": {
                name: {
                    k: g[k]
                    for k in (
                        "n_trajectories",
                        "flipped",
                        "constant",
                        "constant_correct",
                        "unevaluable",
                        "n_items",
                        "n_items_correct",
                    )
                }
                for name, g in nulls.items()
            },  # fmt: skip
        }
    return {
        "what": scenario.what,
        "expected": list(scenario.expected),
        "expectation_kind": "regression_at_this_sample" if scenario.regression else "rule",
        "reached": list(reached),
        "as_expected": reached == scenario.expected,
        "readings": readings,
        "models": per_model,
    }


# ---------------------------------------------------------------------------
# Call estimator against the calls walked, and NG9 on invented prices
# ---------------------------------------------------------------------------

SYNTHETIC_PRICE = PriceRecord(
    input_usd_per_mtok=Decimal("1.00"),
    output_usd_per_mtok=Decimal("4.00"),
    source_url="https://synthetic.invalid/not-a-price",
    retrieved_on="2000-01-01",
)


def ng9_rehearsal(
    config: Wave2Config, counts: dict[str, Any], profile: dict[str, Any]
) -> dict[str, Any]:
    """NG9 on a price and budgets invented here, to exercise the three states. The price is not
    a list price of any provider and the dollar amounts mean nothing outside this check."""
    priced = config.model_copy(
        update={
            "models": tuple(m.model_copy(update={"price": SYNTHETIC_PRICE}) for m in config.models)
        }
    )
    ceiling = Decimal(estimate(counts, profile, priced)["ceiling_cost_usd_all_models"])
    cases: dict[str, Any] = {}
    for name, cfg in (
        ("no_price", config),
        ("price_without_budget", priced),
        (
            "budget_one_cent_under_ceiling",
            priced.model_copy(
                update={"budget_usd": ceiling - Decimal("0.01"), "budget_source": "synthetic"}
            ),
        ),
        (
            "budget_at_ceiling",
            priced.model_copy(update={"budget_usd": ceiling, "budget_source": "synthetic"}),
        ),
    ):
        est = estimate(counts, profile, cfg)
        cases[name] = {
            "state": est["ng9"]["state"],
            "sentence": est["ng9"]["sentence"],
            "max_calls": {m: v["max_calls"] for m, v in est["models"].items()},
        }
    return {
        "synthetic": True,
        "price_is_invented": SYNTHETIC_PRICE.model_dump(mode="json"),
        "cases": cases,
    }


def calls_summary(scenarios: Mapping[str, Any], counts: Mapping[str, Any]) -> dict[str, Any]:
    walked: dict[str, int] = {}
    unnamed = []
    over = []
    for name, sc in scenarios.items():
        for model, info in sc["models"].items():
            calls = info["calls"]
            if not calls["paths_with_this_count"]:
                unnamed.append(f"{name}/{model}")
            for path in calls["paths_with_this_count"]:
                walked[path] = walked.get(path, 0) + 1
            if not calls["within_ceiling"]:
                over.append(f"{name}/{model}")
    return {
        "paths_in_the_estimator": {k: v["calls"] for k, v in counts["paths"].items()},
        "model_runs_per_path_walked": dict(sorted(walked.items())),
        "call_counts_never_walked": sorted(set(counts["paths"]) - set(walked)),
        "model_runs_on_no_named_path": unnamed,
        "model_runs_over_the_ceiling": over,
    }


# ---------------------------------------------------------------------------
# Artifact
# ---------------------------------------------------------------------------


def source_sha256() -> str:
    """Hash of what decides a scenario: this file, the dry run, the decision procedure and the
    wording. A change in any of them makes the committed artifact stale."""
    h = hashlib.sha256()
    here = Path(__file__).resolve().parent
    for name in ("synthetic.py", "dryrun.py", "plan.py", "conditions.py", "checks.py"):
        h.update((here / name).read_bytes())
    for part in (procedure_sha256(), wording_sha256(), ng_wording_sha256()):
        h.update(part.encode())
    return h.hexdigest()


def build(
    config: Wave2Config,
    stage1: Sequence[TemporalTrajectory],
    extension: Sequence[TemporalTrajectory],
    usage_dir: Path,
    names: Sequence[str] | None = None,
) -> dict[str, Any]:
    def size(sample: Sequence[TemporalTrajectory]) -> SampleSize:
        treated = sum(1 for tr in sample if not tr.is_null_flip_control)
        return SampleSize(treated, len(sample) - treated)

    counts = call_counts(size(stage1), size(extension), REPEATS)
    if any(len(m.seeds) != REPEATS for m in config.models):
        raise ValueError(f"every mock model must have {REPEATS} repeats")
    todo = [s for s in SCENARIOS if names is None or s.name in names]
    scenarios = {s.name: run_scenario(s, config, stage1, extension, counts) for s in todo}
    reached = sorted({o for sc in scenarios.values() for o in sc["reached"]})
    outcomes = [o.value for o in Outcome]
    profile = token_profile(sorted(usage_dir.glob("*.usage.jsonl")))
    return {
        "schema_version": SCHEMA_VERSION,
        "calls_no_model": True,
        "every_row_is_mock": True,
        "what_this_is": (
            "Readings of planted synthetic answers on the val_cal samples. A statement about "
            "the code, not about any model."
        ),
        "split": PLAN_SPLIT,
        "plant_seed": PLANT_SEED,
        "repeats": REPEATS,
        "source_sha256": source_sha256(),
        "decision_procedure_sha256": procedure_sha256(),
        "samples": {
            "stage1": size(stage1).__dict__,
            "extension": size(extension).__dict__,
        },
        "scenarios": scenarios,
        "n_scenarios": len(scenarios),
        "scenarios_not_as_expected": sorted(
            name for name, sc in scenarios.items() if not sc["as_expected"]
        ),
        "outcomes_reached": [o for o in outcomes if o in reached],
        "outcomes_not_reached": [o for o in outcomes if o not in reached],
        "statuses_reached_without_a_decision": [o for o in reached if o not in outcomes],
        "calls": calls_summary(scenarios, counts),
        "ng9_on_invented_prices": ng9_rehearsal(config, counts, profile),
    }


def dumps(payload: Any) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    from contabench.rehearsal.__main__ import rehearsal_samples
    from contabench.rehearsal.config import load_config

    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--usage-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="compare with --out, write nothing")
    args = parser.parse_args(argv)
    if "results" in args.out.resolve().parts:
        parser.error("a synthetic rehearsal is not a result: choose a path outside `results`")
    stage1, extension = rehearsal_samples()
    text = dumps(build(load_config(args.config), stage1, extension, args.usage_dir))
    if args.check:
        if not args.out.exists() or args.out.read_text(encoding="utf-8") != text:
            print(f"{args.out} is not what this tree produces; run `make wave2-synthetic`")
            return 1
        print(f"{args.out}: current")
        return 0
    args.out.write_text(text, encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
