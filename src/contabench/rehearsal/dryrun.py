"""Dry run of the staged plan with scripted answers: rows, audit, scoring, decision, next stage.

Nothing here can reach a provider: a call is answered by a `Responder`, a function of the item,
the condition and the turn that a test or the command line supplies. The module has no transport
and reads no key. What it rehearses is everything after the answer: the row format, the
provenance audit, the scorer (`contabench.eval.loss.temporal_direction_records`), the decision
function, the NG4-NG6 wording and the plan's next stage.

Rows written here carry `mock: true` and a provenance object built by the harness's own
`build_provenance` from a canned response body, so the audit runs on the fields a provider
would return. A dry-run result says nothing about any model.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any

from contabench.analysis.confirmatory import (
    ALLOWED_YEARS,
    ANTICIPATION_YEAR,
    CLOSED_BOOK,
    SCORED_YEARS,
    TOTAL_ONLY,
    AnswerRow,
    decide,
)
from contabench.eval.loss import (
    TEMPORAL_COMPONENT_FIELDS,
    parse_component_amount,
    temporal_direction_records,
)
from contabench.generators.t7_sampler import cell_label
from contabench.harness import strict_json
from contabench.harness.api_runner import parse_strict_json_prediction
from contabench.harness.provenance import build_provenance
from contabench.rehearsal.checks import audit_rehearsal_rows
from contabench.rehearsal.conditions import (
    CONDITION_TABLE,
    messages,
    messages_sha256,
    wording_sha256,
)
from contabench.rehearsal.config import ModelRecord, Wave2Config
from contabench.rehearsal.plan import (
    STAGE1_CONDITIONS,
    STAGE2_CONDITIONS,
    PlannedCall,
    enumerate_calls,
    next_action,
)
from contabench.rehearsal.wording import ng_reading, render_wave2_entry
from contabench.schema import ModelPrediction, TaskInstance, TemporalTrajectory
from contabench.t7_design import t7_cell

# (item, trajectory, condition, turn, text of the first-turn answer or None) -> answer text
Responder = Callable[[TaskInstance, TemporalTrajectory, str, int, str | None], str]

COMPONENT_COVERAGE_GATE = Fraction(95, 100)
TOLERANCE_BRL = Decimal("0.05")
_MOCK_CLOCK = "2000-01-01T00:00:00.000Z"  # fixed: a dry run is byte-reproducible


def _answer(total: str, components: Mapping[str, str] | None) -> str:
    obj: dict[str, Any] = {
        "primary_tax_brl": total,
        "cited_rule_ids": [],
        "confidence": 1.0,
        "abstain": False,
    }
    if components is not None:
        obj["fields"] = dict(components)
    return json.dumps(obj, sort_keys=True)


def _gold(item: TaskInstance) -> tuple[str, dict[str, str]]:
    truth = item.ground_truth
    return str(truth["primary_tax_brl"]), {k: str(truth[k]) for k in TEMPORAL_COMPONENT_FIELDS}


def scripted_responder(
    stale_in: Sequence[str] = (),
    stale_trajectories: frozenset[str] | None = None,
) -> Responder:
    """A policy that answers with gold, except that in the conditions named it answers every
    date with the trajectory's 2025 amounts (the stale-law policy). `stale_trajectories` limits
    the stale behaviour to those trajectories. S0 turn 1 gives the total only; turn 2 gives the
    components of that answer."""

    def respond(
        item: TaskInstance,
        traj: TemporalTrajectory,
        condition: str,
        turn: int,
        previous: str | None,
    ) -> str:
        source = item
        stale = condition in stale_in and (
            stale_trajectories is None or traj.trajectory_id in stale_trajectories
        )
        if stale and not traj.is_null_flip_control:
            source = next(it for it in traj.items if it.as_of.year == ANTICIPATION_YEAR)
        total, components = _gold(source)
        if CONDITION_TABLE[condition].turns == 2:
            return _answer(total, None) if turn == 1 else json.dumps({"fields": components})
        return _answer(total, components)

    return respond


def _mock_row(
    model: ModelRecord,
    config: Wave2Config,
    call: PlannedCall,
    msgs: list[dict[str, str]],
    text: str,
    parent: str | None,
) -> dict[str, Any]:
    digest = messages_sha256(msgs)
    rid = hashlib.sha256(f"{model.model_id}\x00{call.repeat_seed}\x00{digest}".encode()).hexdigest()
    body = {
        "id": f"mock-{rid[:24]}",
        "model": model.provider_model_allowed[0],
        "created": 0,
        "choices": [{"finish_reason": "stop", "message": {"content": text}}],
    }
    prov = build_provenance(
        body=body,
        body_bytes=json.dumps(body, sort_keys=True).encode("utf-8"),
        raw_text=text,
        requested_model=model.model_id,
        base_url=config.provider_of(model).base_url,
        request_seed=call.repeat_seed,
        temperature=model.temperature,
        max_tokens=model.max_tokens,
        request_started_utc=_MOCK_CLOCK,
        response_received_utc=_MOCK_CLOCK,
        attempts=1,
    )
    return {
        "model_id": model.model_id,
        "condition": call.condition,
        "turn": call.turn,
        "seed": call.repeat_seed,
        "task_id": call.task_id,
        "trajectory_id": call.trajectory_id,
        "wording_sha256": wording_sha256(),
        "messages_sha256": digest,
        "raw_text": text,
        "parent_response_id": parent,
        "mock": True,
        "provenance": prov.model_dump(mode="json"),
    }


def collect_mock(
    model: ModelRecord,
    config: Wave2Config,
    conditions: Sequence[str],
    trajectories: Sequence[TemporalTrajectory],
    responder: Responder,
) -> tuple[list[PlannedCall], list[dict[str, Any]]]:
    """Answer every planned call of these conditions with the responder. No network."""
    by_id = {tr.trajectory_id: tr for tr in trajectories}
    calls: list[PlannedCall] = []
    rows: list[dict[str, Any]] = []
    first_turn: dict[tuple[str, int, str], dict[str, Any]] = {}
    for call, item in enumerate_calls(model.model_id, conditions, trajectories, model.seeds):
        slot = (call.condition, call.repeat_seed, call.task_id)
        previous = first_turn[slot] if call.turn == 2 else None
        previous_text = previous["raw_text"] if previous else None
        msgs = messages(item, call.condition, call.turn, previous_text)
        text = responder(item, by_id[call.trajectory_id], call.condition, call.turn, previous_text)
        parent = previous["provenance"]["response_id"] if previous else None
        row = _mock_row(model, config, call, msgs, text, parent)
        if call.turn == 1:
            first_turn[slot] = row
        calls.append(call)
        rows.append(row)
    return calls, rows


def _turn2_fields(text: str) -> dict[str, Any] | None:
    """Strict read of a second-turn answer: one JSON object whose `fields` is an object."""
    try:
        obj = strict_json.loads(text.strip())
    except (ValueError, RecursionError):  # a key written twice, NaN, an infinity, not JSON
        return None
    if not isinstance(obj, dict) or not isinstance(obj.get("fields"), dict):
        return None
    return obj["fields"]


def score_rows(
    rows: Sequence[Mapping[str, Any]], trajectories: Sequence[TemporalTrajectory]
) -> tuple[list[AnswerRow], dict[str, Any]]:
    """Rows of treated trajectories at the milestone dates, as the decision function reads them.

    One answer is scored at a time through `temporal_direction_records`, so the flags are the
    scorer's. For S0 the total is the first-turn answer and the components are the second-turn
    `fields`; a second turn that does not parse leaves the components unreported. Era-held
    controls are not passed on: their dates are not milestone dates and the decision function
    reads treated trajectories only.
    """
    traj_of = {tr.trajectory_id: tr for tr in trajectories}
    item_of = {it.task_id: it for tr in trajectories for it in tr.items}
    turn2 = {
        (r["model_id"], r["condition"], r["seed"], r["task_id"]): r for r in rows if r["turn"] == 2
    }
    out: list[AnswerRow] = []
    stats: dict[str, dict[str, dict[str, int]]] = {}
    for row in rows:
        traj, item = traj_of[row["trajectory_id"]], item_of[row["task_id"]]
        if row["turn"] != 1 or traj.is_null_flip_control or item.as_of.year not in ALLOWED_YEARS:
            continue
        pred: ModelPrediction = parse_strict_json_prediction(
            row["raw_text"], row["task_id"], row["condition"], row["model_id"], row["seed"]
        )
        cell = stats.setdefault(row["model_id"], {}).setdefault(
            row["condition"],
            {
                "answers": 0, "unparsed": 0, "event_dates": 0, "event_dates_reported": 0,
                "turn2_answers": 0, "turn2_unparsed": 0, "turn2_sum_equals_total": 0,
            },
        )  # fmt: skip
        cell["answers"] += 1
        cell["unparsed"] += int(not pred.parsed_ok)
        if CONDITION_TABLE[row["condition"]].turns == 2:
            second = turn2.get((row["model_id"], row["condition"], row["seed"], row["task_id"]))
            fields = _turn2_fields(second["raw_text"]) if second else None
            cell["turn2_answers"] += int(second is not None)
            cell["turn2_unparsed"] += int(second is not None and fields is None)
            pred = pred.model_copy(update={"predicted_fields": fields or {}})
            amounts = [parse_component_amount((fields or {}).get(k)) for k in
                       TEMPORAL_COMPONENT_FIELDS]  # fmt: skip
            if pred.predicted_tax_brl is not None and all(a is not None for a in amounts):
                total = sum((a for a in amounts if a is not None), Decimal(0))
                cell["turn2_sum_equals_total"] += int(
                    abs(total - pred.predicted_tax_brl) <= TOLERANCE_BRL
                )
        record = temporal_direction_records([traj], {item.task_id: pred}, TOLERANCE_BRL)[0]
        if not record["component_gold"]:
            raise ValueError(f"{traj.trajectory_id}: gold carries no component fields")
        cell["event_dates"] += record["stale_n"] + record["anticipation_n"]
        cell["event_dates_reported"] += record["stale_reported"] + record["anticipation_reported"]
        truth = Decimal(str(item.ground_truth["primary_tax_brl"]))
        correct = bool(
            pred.parsed_ok
            and pred.predicted_tax_brl is not None
            and abs(pred.predicted_tax_brl - truth) <= TOLERANCE_BRL
        )
        out.append(
            AnswerRow(
                model=row["model_id"],
                condition=row["condition"],
                trajectory_id=traj.trajectory_id,
                cell_id=cell_label(t7_cell(traj)),
                as_of_year=item.as_of.year,
                repeat=row["seed"],
                treated=True,
                stale=item.as_of.year in SCORED_YEARS and record["stale_count"] > 0,
                anticipation=item.as_of.year == ANTICIPATION_YEAR
                and record["anticipation_count"] > 0,
                correct=correct,
            )
        )
    return out, stats


def coverage_gate(stats: Mapping[str, Any], model_id: str) -> dict[str, Any]:
    """Gate 2b on one model: components reported on at least 95% of the answers that can carry
    a stale or anticipation event, under A0 and under S0 (second turn)."""
    out: dict[str, Any] = {"passed": True, "conditions": {}}
    for condition in (CLOSED_BOOK, TOTAL_ONLY):
        cell = stats.get(model_id, {}).get(condition)
        if cell is None or cell["event_dates"] == 0:
            out["conditions"][condition] = None
            out["passed"] = False
            continue
        share = Fraction(cell["event_dates_reported"], cell["event_dates"])
        ok = share >= COMPONENT_COVERAGE_GATE
        out["conditions"][condition] = {"reported_share": str(share), "passed": ok}
        out["passed"] = out["passed"] and ok
    return out


def read_collection(
    rows: Sequence[Mapping[str, Any]],
    planned: Sequence[PlannedCall],
    trajectories: Sequence[TemporalTrajectory],
    config: Wave2Config,
    extension_used: bool,
    allow_mock: bool,
) -> dict[str, Any]:
    """Audit, score and decide. The decision is read only if the audit passes, and only on
    frontier models that pass the component-coverage gate."""
    items = {it.task_id: it for tr in trajectories for it in tr.items}
    audit = audit_rehearsal_rows(rows, config, planned, items, allow_mock=allow_mock)
    report: dict[str, Any] = {
        "audit": audit, "decision": None, "ng": None, "next": None, "entry": None,
    }  # fmt: skip
    if not audit["passed"]:
        report["status"] = "not_read_audit_failed"
        return report
    scored, stats = score_rows(rows, trajectories)
    gates = {m.model_id: coverage_gate(stats, m.model_id) for m in config.frontier}
    frontier = [m for m, gate in gates.items() if gate["passed"]]
    report["answer_counts"] = stats
    report["component_coverage"] = gates
    if not frontier:
        report["status"] = "not_read_component_coverage"
        return report
    result = decide(scored, frontier, extension_used)
    action = next_action(result)
    report.update(
        status="read",
        decision=result,
        ng=ng_reading(result),
        next=action,
        entry=render_wave2_entry(result, action),
    )
    return report


def run_staged_dry_run(
    config: Wave2Config,
    stage1: Sequence[TemporalTrajectory],
    extension: Sequence[TemporalTrajectory],
    responders: Mapping[str, Responder],
    max_readings: int = 4,
    rows_out: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Walk the staged plan with scripted answers until the plan says nothing more is collected.

    Returns one report per reading. Every recorded model needs a responder. Reported (not
    frontier) models get stage 1 only. `rows_out`, when given, receives every row collected, so
    a caller can read what the decision function does not (era-held controls, the total).
    """
    stage1_ids = {tr.trajectory_id for tr in stage1}
    added = [tr for tr in extension if tr.trajectory_id not in stage1_ids]
    if len(added) + len(stage1) != len(extension):
        raise ValueError("the extension sample must contain the stage-1 sample")
    planned: list[PlannedCall] = []
    rows: list[dict[str, Any]] = []

    def send(model_id: str, conditions: Sequence[str], trajs: Sequence[TemporalTrajectory]) -> None:
        calls, new = collect_mock(
            config.model(model_id), config, conditions, trajs, responders[model_id]
        )
        planned.extend(calls)
        rows.extend(new)

    for m in config.models:
        send(m.model_id, STAGE1_CONDITIONS, stage1)
    sample: dict[str, Sequence[TemporalTrajectory]] = {m.model_id: stage1 for m in config.models}
    extension_used = False
    reports: list[dict[str, Any]] = []
    for _ in range(max_readings):
        read_on = extension if extension_used else stage1
        # A reading pairs conditions by trajectory, so it uses the rows of the sample in force.
        ids = {tr.trajectory_id for tr in read_on}
        keep = [i for i, r in enumerate(rows) if r["trajectory_id"] in ids]
        report = read_collection(
            [rows[i] for i in keep], [planned[i] for i in keep], read_on, config,
            extension_used, allow_mock=True,
        )  # fmt: skip
        report["extension_used"] = extension_used
        report["n_rows_collected"] = len(rows)
        reports.append(report)
        action = report["next"]
        if action is None or action["stage"] is None:
            if rows_out is not None:
                rows_out.extend(rows)
            return reports
        for model_id in action["models"]:
            if action["stage"] == "stage1_extension":
                send(model_id, STAGE1_CONDITIONS, added)
            elif action["stage"] == "stage2":
                send(model_id, STAGE2_CONDITIONS, sample[model_id])
            elif action["stage"] == "stage2_extension":
                send(model_id, STAGE1_CONDITIONS, added)
                send(model_id, STAGE2_CONDITIONS, extension)
            if action["stage"] != "stage2":
                sample[model_id] = extension
        if action["stage"] != "stage2":
            extension_used = True
    raise RuntimeError("the staged plan did not end; NEXT_ACTION loops")
