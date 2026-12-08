#!/usr/bin/env python3
"""Consolidated owner/operator evidence packets and executable prerequisites.

This artifact is the wave-19 endgame binder for the evidence surfaces an agent must not
fabricate: the historical file-bound RFB receipt, the adopted/stale/unusable Guard G-b leak
evidence, unsigned strict-parsing and H4 records, absent professional/legal evidence, the
undecided operator register, the absent paper choice and the open before-tag closure gates.

    build [--write]   compare (or rewrite) data/manifests/owner_operator_prerequisites.json
                      and the generated block of docs/OWNER_OPERATOR_PREREQUISITES.md
    status            print the current blockers; exit 2 while any named state remains open

The script reads committed files only. It runs no live RFB comparison, no probe, no model,
no rehearsal and no validation; it builds no `test_frozen` item; it contacts no professional;
fetches no legal source; enrolls no key; writes no decision, signing, authorization or
paper-choice line; and decides nothing. Its commands are copied from the committed operator
runbook or reproducibility boundary so a prerequisite can be checked against its owner rather
than typed here as permission.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import paper_choice  # noqa: E402

OUT_REL = "data/manifests/owner_operator_prerequisites.json"
DOC_REL = "docs/OWNER_OPERATOR_PREREQUISITES.md"
BEGIN = "<!-- BEGIN GENERATED: owner-operator-prerequisites -->"
END = "<!-- END GENERATED: owner-operator-prerequisites -->"
DECISION = "DECISIONS.md D283"
SCHEMA = "contabench.owner_operator_prerequisites.v1"

INPUTS = {
    "reproducibility_boundary": "data/manifests/reproducibility_boundary.json",
    "rfb_diff_fuzz_receipt": "data/manifests/rfb_diff_fuzz_receipt.json",
    "leak_probe_access": "data/manifests/leak_probe_access.json",
    "gb_renewal_record": "data/manifests/gb_renewal_record.json",
    "operator_execution_runbook": "data/manifests/operator_execution_runbook.json",
    "operator_evidence_endgame": "data/manifests/operator_evidence_endgame.json",
    "closure_matrix": "data/manifests/closure_matrix.json",
    "operator_decision_register": "data/manifests/operator_decision_register.json",
    "paper_values": "data/paper/paper_values.json",
    "strict_signoff": "data/manifests/strict_json_signoff.json",
    "strict_pair_readiness": "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
    "h4_signoff": "data/manifests/h4_signoff.json",
    "h4_operator_key": "data/manifests/h4_operator_key.json",
    "review_production_path": "data/manifests/review_production_path.json",
    "review_operator_packet": "data/manifests/review_operator_packet.json",
    "legal_acquisition_plan": "data/legal_archive/acquisition_plan.json",
    "legal_acquisition_ledger": "data/legal_archive/acquisition_ledger.json",
    "legal_answer_intake": "data/manifests/reviewer_answer_intake.json",
    "legal_answer_ledger": "data/legal_archive/answer_ledger.json",
    "decisions": "DECISIONS.md",
    "generator": "scripts/owner_operator_prerequisites.py",
}

PHASE_COPY_KEYS = (
    "id",
    "title",
    "actor",
    "depends_on",
    "conditional_dependencies",
    "execution_state",
    "register_rows",
    "human_or_external_input",
    "blockers",
    "commands",
    "evidence_produced",
    "consequences",
    "hard_no",
)

RFB_CORE_GATES = {"freeze:rfb-receipt"}
GB_CORE_GATES = {
    "issue-22-prior-accesses",
    "issue-22-failed-probe-rule",
    "issue-22-grant-label-rules",
    "issue-22-probe-authorization",
    "freeze:seed-decision",
    "freeze:leak-evidence-current",
}
STRICT_GATES = {
    "issue-25-amount-type",
    "issue-25-strict-json-rehearsal",
    "issue-25-t1real-envelope",
    "issue-25-strict-provenance",
}
H4_GATES = {
    "issue-18-h4-command",
    "issue-18-h4-operator-key",
    "freeze:h4-reading-signed",
}
PROFESSIONAL_GATES = {
    "review-reviewers-engaged",
    "review-adjudicator",
    "review-t7-bound",
    "review-not-gated-report-rule",
    "review-minimum-files-rule",
    "issue-7-cst-questions",
    "issue-21-iss-readings",
    "freeze:gold-review-bound",
}
LEGAL_GATES = {
    "issue-7-cst-questions",
    "issue-21-iss-readings",
    "issue-32-legal-scope",
    "issue-32-l4-personal-consumption-credit",
    "issue-32-l1-struck-notes",
    "issue-32-l5-registry-wording",
}
LOSS_GATES = {
    "issue-31-loss-profiles",
    "issue-31-zero-base",
    "issue-31-contract-header",
    "verifier5-n4-zero-base-on-frozen",
}
PAPER_GATES = {"issue-30-paper-choice", "issue-30-paper-sections", "freeze:paper-sources-gated"}
DOWNSTREAM_GATES = {
    "verifier-statute-report-fresh",
    "issue-21-mutant-report-policy",
    "issue-25-named-defects-full-run",
    "verifier5-n1-suite-in-export",
    "verifier5-n2-gate-lists-known-gap",
    "freeze:leak-evidence-current",
    "freeze:seed-decision",
    "action:tag",
}
INTEGRATION_GATES = {
    "verifier-ci-head-recorded",
    "verifier5-n3-red-lane-head-observed",
    "verifier5-n10-wave5-head-run-recorded",
    "issue-16-ci-head-check-rule",
    "issue-16-reattempt-rule",
}


class PrerequisiteError(Exception):
    pass


def _json(root: Path, rel: str) -> Any:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _md_cell(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        text = "<br>".join(str(x) for x in value)
    elif isinstance(value, dict):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    else:
        text = str(value)
    return text.replace("|", "\\|").replace("\n", "<br>")


def _input_bindings(root: Path) -> dict[str, dict[str, Any]]:
    rows = {}
    for key, rel in INPUTS.items():
        path = root / rel
        if not path.exists():
            raise PrerequisiteError(f"missing input {rel}")
        rows[key] = {"path": rel, "sha256": _sha(path), "bytes": path.stat().st_size}
    return rows


def _load_inputs(root: Path) -> dict[str, Any]:
    return {
        key: (
            _json(root, rel) if rel.endswith(".json") else (root / rel).read_text(encoding="utf-8")
        )
        for key, rel in INPUTS.items()
        if key != "generator"
    }


def _unique(rows: list[Any]) -> list[Any]:
    seen = set()
    out = []
    for row in rows:
        key = json.dumps(row, ensure_ascii=False, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(row)
    return out


def _phase_copy(phase: dict[str, Any]) -> dict[str, Any]:
    return {key: copy.deepcopy(phase[key]) for key in PHASE_COPY_KEYS if key in phase}


def _gate_copy(gate: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "id",
        "issue",
        "kind",
        "owner",
        "title",
        "state",
        "binding_stage",
        "needed_before_tag",
        "workable_now",
        "observed",
        "next_step",
        "open_dependencies",
        "blocks",
        "evidence_missing",
        "packet",
    )
    return {key: copy.deepcopy(gate.get(key)) for key in keys}


def _gate_rows(
    closure: dict[str, Any], wanted: set[str], context: str
) -> tuple[list[dict[str, Any]], list[str]]:
    present = {row["id"] for row in closure["gates"]}
    missing = sorted(wanted - present)
    return [_gate_copy(gate) for gate in closure["gates"] if gate["id"] in wanted], [
        f"{context}: closure gate {row} is absent" for row in missing
    ]


def _rfb_gate_rows(closure: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    wanted = set(RFB_CORE_GATES)
    for gate in closure["gates"]:
        text = json.dumps(
            {"title": gate.get("title"), "missing": gate.get("evidence_missing")},
            ensure_ascii=False,
        ).lower()
        if (
            "rfb receipt" in text
            or "rfb_diff_fuzz_receipt" in text
            or "make diff-fuzz-live" in text
        ):
            wanted.add(gate["id"])
    return _gate_rows(closure, wanted, "rfb_guard_g_a")


def _evidence_and_refusals(
    phases: dict[str, dict[str, Any]],
    phase_ids: list[str],
    gates: list[dict[str, Any]],
    extra_refusals: list[str] | None = None,
) -> tuple[list[Any], list[Any]]:
    evidence = []
    refusals = list(extra_refusals or [])
    for phase_id in phase_ids:
        phase = phases[phase_id]
        evidence += copy.deepcopy(phase.get("evidence_produced", []))
        refusals += copy.deepcopy(phase.get("hard_no", []))
    for gate in gates:
        evidence += copy.deepcopy(gate.get("evidence_missing") or [])
    return _unique(evidence), _unique(refusals)


def _packet(
    *,
    ident: str,
    title: str,
    phase_ids: list[str],
    phases: dict[str, dict[str, Any]],
    gates: list[dict[str, Any]],
    machine_state: dict[str, Any],
    source_artifacts: list[str],
    measurement_runbook: str | None = None,
    extra_refusals: list[str] | None = None,
) -> dict[str, Any]:
    evidence, refusals = _evidence_and_refusals(phases, phase_ids, gates, extra_refusals)
    return {
        "id": ident,
        "title": title,
        "source_artifacts": source_artifacts,
        "machine_state": machine_state,
        "runbook_phase_ids": phase_ids,
        "execution_prerequisite_refs": [
            {
                "source": "operator_execution_runbook",
                "phase_id": phase_id,
                "artifact_pointer": f"execution_phases[id={phase_id}]",
                "actor": phases[phase_id]["actor"],
                "execution_state": phases[phase_id]["execution_state"],
                "depends_on": copy.deepcopy(phases[phase_id].get("depends_on", [])),
                "commands_pointer": f"execution_phases[id={phase_id}]/commands",
            }
            for phase_id in phase_ids
        ],
        "measurement_runbook": measurement_runbook,
        "closure_gates": gates,
        "evidence_that_counts": evidence,
        "forbidden_substitutes": refusals,
        "not_permission": True,
        "not_production_evidence": True,
        "agent_unilateral_execution": "forbidden_except_read_only_checks_explicitly_marked_in_the_owning_packet",
    }


def _paper_state(paper_values: dict[str, Any], decisions_text: str) -> dict[str, Any]:
    submission = paper_values["submission"]
    reading = paper_choice.read_choices(decisions_text)
    standing = [
        {"entry": row.entry, "choice": row.choice, "line": row.line} for row in reading.standing
    ]
    unchosen = (
        submission.get("paper_choice") is None
        and submission.get("decision") is None
        and not standing
    )
    return {
        "value": unchosen,
        "spec_paper_choice": submission.get("paper_choice"),
        "spec_decision": submission.get("decision"),
        "standing_record_count": len(standing),
        "standing_records": standing,
        "ignored_marker_lines": len(reading.ignored),
        "withdrawn_entries": sorted(reading.withdrawals),
        "unchosen_and_consistent": unchosen,
        "reader": "scripts/paper_choice.py read_choices; a page-invisible or placeholder line records nothing",
    }


def _current_states(data: dict[str, Any], paper_state: dict[str, Any]) -> dict[str, Any]:
    boundary = data["reproducibility_boundary"]
    rfb = boundary["rfb_guard_g_a"]
    gb = boundary["leak_guard_g_b"]
    closure = data["closure_matrix"]
    closure_by_id = {row["id"]: row for row in closure["gates"]}
    register = data["operator_decision_register"]
    runbook_counts = data["operator_execution_runbook"]["closure_operator_agenda"]["counts"]
    review_tree = data["review_production_path"]["tree_today"]
    return {
        "rfb_receipt_file_bound_historical": {
            "value": rfb["evidence_class"] == "file_bound_historical_live_receipt"
            and rfb["time_freshness"]["fresh_live_comparison_run_by_this_artifact"] is False
            and data["rfb_diff_fuzz_receipt"]["mode"] == "live_rfb"
            and data["rfb_diff_fuzz_receipt"]["passed"] is True,
            "evidence_class": rfb["evidence_class"],
            "file_binding_matches": rfb["file_binding"]["matches"],
            "upstream_pin_matches": rfb["upstream_pin"]["matches"],
            "receipt_passed": data["rfb_diff_fuzz_receipt"]["passed"],
            "n_vectors": data["rfb_diff_fuzz_receipt"]["n_vectors"],
            "n_compared": data["rfb_diff_fuzz_receipt"]["n_compared"],
            "fresh_live_comparison_run_by_this_artifact": rfb["time_freshness"][
                "fresh_live_comparison_run_by_this_artifact"
            ],
            "closure_freeze_rfb_receipt_state": closure_by_id["freeze:rfb-receipt"]["state"],
        },
        "guard_gb_adopted_stale_unusable": {
            "value": gb["evidence_class"] == "adopted_stale_unusable_at_freeze"
            and gb["freshness"]["state"] == "stale"
            and gb["freshness"]["usable_at_freeze"] is False
            and gb["last_access"]["kind"] == "adopted"
            and gb["last_access"]["authorized_by"] is None
            and gb["last_access"]["reproduced_since"] is False
            and not gb["standing_leak_probe_grants"]
            and data["gb_renewal_record"]["status"] == "not_decided"
            and data["gb_renewal_record"]["measured"] is None,
            "evidence_class": gb["evidence_class"],
            "freshness_state": gb["freshness"]["state"],
            "usable_at_freeze": gb["freshness"]["usable_at_freeze"],
            "accesses_recorded": gb["n_accesses_recorded"],
            "last_access_kind": gb["last_access"]["kind"],
            "last_access_authorized_by": gb["last_access"]["authorized_by"],
            "standing_grants": len(gb["standing_leak_probe_grants"]),
            "renewal_record_status": data["gb_renewal_record"]["status"],
            "closure_leak_evidence_state": closure_by_id["freeze:leak-evidence-current"]["state"],
        },
        "strict_parsing_unsigned_and_blocked": {
            "value": data["strict_signoff"]["status"] == "unsigned"
            and data["strict_signoff"]["decision"] is None
            and data["strict_pair_readiness"]["readiness_state"] == "blocked"
            and data["strict_pair_readiness"]["ready_to_execute"] is False,
            "signoff_status": data["strict_signoff"]["status"],
            "decision": data["strict_signoff"]["decision"],
            "readiness_state": data["strict_pair_readiness"]["readiness_state"],
            "ready_to_execute": data["strict_pair_readiness"]["ready_to_execute"],
            "pair_candidates": len(data["strict_pair_readiness"]["pair_selection_matrix"]),
        },
        "h4_unsigned_unattested_key_not_enrolled": {
            "value": data["h4_signoff"]["status"] == "unsigned"
            and data["h4_signoff"]["attestation"] is None
            and data["h4_operator_key"]["status"] == "not_enrolled",
            "signoff_status": data["h4_signoff"]["status"],
            "attestation_present": data["h4_signoff"]["attestation"] is not None,
            "operator_key_status": data["h4_operator_key"]["status"],
        },
        "professional_review_absent": {
            "value": review_tree["stage"] == "designed_not_run"
            and review_tree["verdict"] == "refused"
            and not review_tree["slots"]
            and review_tree["reasons_by_class"]["evidence"] >= 1,
            "stage": review_tree["stage"],
            "verdict": review_tree["verdict"],
            "slots_with_files": sorted(review_tree["slots"]),
            "evidence_refusals": review_tree["reasons_by_class"]["evidence"],
            "operator_refusals": review_tree["reasons_by_class"]["operator"],
        },
        "legal_ledgers_empty": {
            "value": len(data["legal_acquisition_ledger"]["records"]) == 0
            and len(data["legal_answer_ledger"]["records"]) == 0
            and data["legal_answer_intake"]["an_answer_is_in_the_tree"] is False,
            "acquisition_records": len(data["legal_acquisition_ledger"]["records"]),
            "answer_records": len(data["legal_answer_ledger"]["records"]),
            "first_pass_targets": len(data["legal_acquisition_plan"]["acquisition_order"]),
            "professional_questions": data["legal_answer_intake"]["index"]["n_questions"],
        },
        "operator_rows_undecided": {
            "value": register["n_rows"] == register["n_undecided"] and register["n_decided"] == 0,
            "rows": register["n_rows"],
            "undecided": register["n_undecided"],
            "decided": register["n_decided"],
        },
        "paper_choice_absent": {
            "value": paper_state["unchosen_and_consistent"] is True,
            "paper_choice": paper_state["spec_paper_choice"],
            "decision": paper_state["spec_decision"],
            "closure_paper_choice_state": closure_by_id["issue-30-paper-choice"]["state"],
            "closure_paper_choice_needed_before_tag": closure_by_id["issue-30-paper-choice"][
                "needed_before_tag"
            ],
            "standing_record_count": paper_state["standing_record_count"],
        },
        "before_tag_gates_open": {
            "value": closure["n_open_needed_before_tag"] > 0,
            "open_needed_before_tag": closure["n_open_needed_before_tag"],
            "runbook_open_needed_before_tag": runbook_counts[
                "open_closure_gates_needed_before_tag"
            ],
            "open_closure_gates": runbook_counts["open_closure_gates"],
            "closure_gates_total": closure["n_gates"],
        },
    }


def _decision_index(endgame: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for row in endgame["operator_decision_consequences"]:
        rows.append(
            {
                "id": row["id"],
                "owner": row["owner"],
                "state": row["state"],
                "issue": row["issue"],
                "entries": copy.deepcopy(row["entries"]),
                "needs_input_from": copy.deepcopy(row["needs_input_from"]),
                "options": copy.deepcopy(row["options"]),
                "closure_gates": copy.deepcopy(row["closure_gates"]),
                "packages": copy.deepcopy(row["packages"]),
                "workable_now": row["workable_now"],
                "exact_evidence_needed": copy.deepcopy(row["exact_evidence_needed"]),
                "machine_visible_consequences": copy.deepcopy(row["machine_visible_consequences"]),
                "artifact_consequences": copy.deepcopy(row["artifact_consequences"]),
            }
        )
    return rows


def _before_tag_index(endgame: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for row in endgame["before_tag_gate_consequences"]:
        rows.append(
            {
                "id": row["id"],
                "issue": row["issue"],
                "kind": row["kind"],
                "owner": row["owner"],
                "title": row["title"],
                "binding_stage": row["binding_stage"],
                "observed": row["observed"],
                "next_step": row["next_step"],
                "open_dependencies": copy.deepcopy(row["open_dependencies"]),
                "blocks": copy.deepcopy(row["blocks"]),
                "evidence_missing": copy.deepcopy(row["evidence_missing"]),
                "packet": row["packet"],
                "unified_row": copy.deepcopy(row["unified_row"]),
            }
        )
    return rows


def _measurement_runbooks(boundary: dict[str, Any]) -> dict[str, Any]:
    rfb_steps = copy.deepcopy(boundary["rfb_guard_g_a"]["operator_runbook"]["steps"])
    gb_steps = copy.deepcopy(boundary["leak_guard_g_b"]["operator_runbook"]["steps"])
    return {
        "rfb_guard_g_a": {
            "source_pointer": "reproducibility_boundary/rfb_guard_g_a/operator_runbook",
            "lawful_trigger": boundary["rfb_guard_g_a"]["operator_runbook"].get(
                "lawful_trigger", "operator refresh decision; never an agent freshness refresh"
            ),
            "forbidden_shortcuts": copy.deepcopy(
                boundary["rfb_guard_g_a"]["operator_runbook"].get("forbidden_shortcuts", [])
            ),
            "steps": rfb_steps,
            "evidence_writing_steps": [
                row["step"]
                for row in rfb_steps
                if row["control"]["writes_committed_measurement_evidence"]
            ],
        },
        "guard_gb_leak": {
            "source_pointer": "reproducibility_boundary/leak_guard_g_b/operator_runbook",
            "lawful_trigger": boundary["leak_guard_g_b"]["operator_runbook"]["lawful_trigger"],
            "forbidden_shortcuts": copy.deepcopy(
                boundary["leak_guard_g_b"]["operator_runbook"]["forbidden_shortcuts"]
            ),
            "steps": gb_steps,
            "evidence_writing_steps": [
                row["step"]
                for row in gb_steps
                if row["control"]["writes_committed_measurement_evidence"]
            ],
        },
    }


def _problems(
    data: dict[str, Any],
    phases: dict[str, dict[str, Any]],
    packets: list[dict[str, Any]],
    measurement_runbooks: dict[str, Any],
    current_states: dict[str, Any],
    paper_state: dict[str, Any],
    join_problems: list[str],
) -> list[str]:
    problems = list(join_problems)
    runbook = data["operator_execution_runbook"]
    closure = data["closure_matrix"]
    boundary = data["reproducibility_boundary"]
    if closure.get("entries_not_ingested"):
        problems.append(
            "closure matrix has entries not ingested: " + ", ".join(closure["entries_not_ingested"])
        )
    if (
        runbook.get("decides")
        or runbook.get("recommends")
        or runbook.get("authorizes")
        or runbook.get("signs")
    ):
        problems.append(
            "the source operator runbook no longer denies decision, recommendation, authorization and signature"
        )
    if runbook.get("fetches_nothing") is not True or runbook.get("calls_no_model") is not True:
        problems.append("the source operator runbook no longer denies fetching and model calls")
    if boundary["static_control_validation"].get("all_passed") is not True:
        problems.append(
            "the reproducibility boundary static non-automation controls do not all pass"
        )
    for key, fact in current_states.items():
        if fact["value"] is not True:
            problems.append(
                f"current state {key} moved; revisit this consolidation instead of promoting it"
            )
    if paper_state["unchosen_and_consistent"] is not True:
        problems.append("paper choice is recorded, inconsistent or no longer absent")
    for packet in packets:
        if packet["machine_state"].get("value") is not True:
            problems.append(
                f"packet {packet['id']} machine state moved; revisit this consolidation instead of promoting it"
            )
    expected_phases = [row["id"] for row in runbook["phases"]]
    if list(phases) != expected_phases:
        problems.append(
            "execution phase order or coverage differs from the operator execution runbook"
        )
    covered = sorted(
        {
            phase
            for packet in packets
            for phase in packet["runbook_phase_ids"]
            if phase != "p00-read-only-orientation"
        }
    )
    missing_phases = sorted(set(expected_phases) - set(covered) - {"p00-read-only-orientation"})
    if missing_phases:
        problems.append("execution phases not owned by any packet: " + ", ".join(missing_phases))
    for name, expected_step_count, forbidden_word in (
        ("rfb_guard_g_a", 8, "operator refresh decision"),
        ("guard_gb_leak", 8, "operator_renewal_record_and_standing_grant"),
    ):
        book = measurement_runbooks[name]
        if len(book["steps"]) != expected_step_count:
            problems.append(f"{name} runbook step count changed")
        evidence_steps = [
            row for row in book["steps"] if row["control"]["writes_committed_measurement_evidence"]
        ]
        if len(evidence_steps) != 1:
            problems.append(f"{name} no longer has exactly one evidence-writing step")
        elif evidence_steps[0]["control"]["agent_unilateral_execution"] != "forbidden":
            problems.append(
                f"{name} evidence-writing step is not forbidden as a unilateral agent action"
            )
        if (
            name == "guard_gb_leak"
            and evidence_steps
            and evidence_steps[0]["control"]["permission_required"] != forbidden_word
        ):
            problems.append(
                "Guard G-b evidence-writing step no longer requires the renewal record and standing grant"
            )
    return problems


def build(root: Path = ROOT) -> dict[str, Any]:
    input_bindings = _input_bindings(root)
    data = _load_inputs(root)
    runbook = data["operator_execution_runbook"]
    boundary = data["reproducibility_boundary"]
    closure = data["closure_matrix"]
    phases = {row["id"]: _phase_copy(row) for row in runbook["phases"]}
    paper_state = _paper_state(data["paper_values"], data["decisions"])
    measurement_runbooks = _measurement_runbooks(boundary)

    rfb_gates, rfb_gate_problems = _rfb_gate_rows(closure)
    gb_gates, gb_gate_problems = _gate_rows(closure, GB_CORE_GATES, "guard_gb_leak")
    strict_gates, strict_gate_problems = _gate_rows(closure, STRICT_GATES, "strict_parsing")
    h4_gates, h4_gate_problems = _gate_rows(closure, H4_GATES, "h4_signoff")
    professional_gates, professional_gate_problems = _gate_rows(
        closure, PROFESSIONAL_GATES, "professional_review"
    )
    legal_gates, legal_gate_problems = _gate_rows(
        closure, LEGAL_GATES, "legal_sources_answers_policy"
    )
    loss_gates, loss_gate_problems = _gate_rows(closure, LOSS_GATES, "loss_profiles")
    paper_gates, paper_gate_problems = _gate_rows(closure, PAPER_GATES, "paper_choice_submission")
    downstream_gates, downstream_gate_problems = _gate_rows(
        closure, DOWNSTREAM_GATES, "downstream_validation_freeze"
    )
    integration_gates, integration_gate_problems = _gate_rows(
        closure, INTEGRATION_GATES, "integration_validation_policy"
    )
    empty_gates: list[dict[str, Any]] = []
    join_problems = (
        rfb_gate_problems
        + gb_gate_problems
        + strict_gate_problems
        + h4_gate_problems
        + professional_gate_problems
        + legal_gate_problems
        + loss_gate_problems
        + paper_gate_problems
        + downstream_gate_problems
        + integration_gate_problems
    )

    states = _current_states(data, paper_state)
    rfb_state = states["rfb_receipt_file_bound_historical"]
    gb_state = states["guard_gb_adopted_stale_unusable"]
    strict_state = states["strict_parsing_unsigned_and_blocked"]
    h4_state = states["h4_unsigned_unattested_key_not_enrolled"]
    professional_state = states["professional_review_absent"]
    legal_state = states["legal_ledgers_empty"]
    operator_state = states["operator_rows_undecided"]
    source_phases = {row["id"]: row for row in runbook["phases"]}
    integration_phase = source_phases["p01a-integration-validation-policy"]
    integration_policy_state = integration_phase.get("controlled_policy_state") or {}
    push_gate_state = integration_policy_state.get("push_gate_installation", {})
    merge_chain_state = integration_policy_state.get("merge_chain_validation", {})
    integration_machine_state = {
        "value": integration_phase["execution_state"]
        == "blocked_both_controlled_policy_states_null"
        and push_gate_state.get("decision") is None
        and push_gate_state.get("decided_by") is None
        and merge_chain_state.get("decision") is None
        and merge_chain_state.get("decided_by") is None,
        "execution_state": integration_phase["execution_state"],
        "push_gate_installation_decision": push_gate_state.get("decision"),
        "push_gate_installation_decided_by": push_gate_state.get("decided_by"),
        "merge_chain_validation_decision": merge_chain_state.get("decision"),
        "merge_chain_validation_decided_by": merge_chain_state.get("decided_by"),
        "register_rows": copy.deepcopy(integration_phase.get("register_rows", [])),
    }
    loss_phase = source_phases["p06-loss-profile-decision"]
    loss_register_rows = copy.deepcopy(loss_phase.get("register_rows", []))
    register_rows = {row["id"]: row for row in data["operator_decision_register"]["rows"]}
    loss_machine_state = {
        "value": loss_phase["execution_state"] == "blocked_all_rows_undecided"
        and bool(loss_register_rows)
        and all(
            row_id in register_rows
            and register_rows[row_id]["decision"] is None
            and register_rows[row_id]["decided_by"] is None
            for row_id in loss_register_rows
        ),
        "execution_state": loss_phase["execution_state"],
        "register_rows": loss_register_rows,
        "undecided_register_rows": [
            row_id
            for row_id in loss_register_rows
            if row_id in register_rows and register_rows[row_id]["decision"] is None
        ],
    }

    packets = [
        _packet(
            ident="owner_operator_decision_inventory",
            title="Owner/operator decision inventory before execution",
            phase_ids=["p01-decision-inventory-and-cross-cutting-rules"],
            phases=phases,
            gates=empty_gates,
            machine_state=operator_state,
            source_artifacts=[
                "operator_decision_register",
                "operator_evidence_endgame",
                "operator_execution_runbook",
            ],
        ),
        _packet(
            ident="integration_validation_policy",
            title="Controlled push-gate and recursive merge-validation policy questions",
            phase_ids=["p01a-integration-validation-policy"],
            phases=phases,
            gates=integration_gates,
            machine_state=integration_machine_state,
            source_artifacts=["operator_execution_runbook"],
        ),
        _packet(
            ident="legal_sources_answers_policy",
            title="Legal source acquisition, professional answers and L2/L3/L4 owner policy",
            phase_ids=[
                "p03-legal-source-acquisition",
                "p04-legal-professional-questions-and-policy",
            ],
            phases=phases,
            gates=legal_gates,
            machine_state=legal_state,
            source_artifacts=[
                "legal_acquisition_plan",
                "legal_acquisition_ledger",
                "legal_answer_intake",
                "legal_answer_ledger",
                "operator_execution_runbook",
            ],
        ),
        _packet(
            ident="professional_review_minimum_blind",
            title="Professional review production path and minimum blind",
            phase_ids=["p05-professional-review-production"],
            phases=phases,
            gates=professional_gates,
            machine_state=professional_state,
            source_artifacts=[
                "review_production_path",
                "review_operator_packet",
                "operator_execution_runbook",
            ],
        ),
        _packet(
            ident="loss_profile_operator_choices",
            title="Loss-profile choices that feed strict/H4 consequences",
            phase_ids=["p06-loss-profile-decision"],
            phases=phases,
            gates=loss_gates,
            machine_state=loss_machine_state,
            source_artifacts=["operator_execution_runbook", "operator_evidence_endgame"],
        ),
        _packet(
            ident="strict_parsing_unwalked_pairs_and_signoff",
            title="Strict-parsing signing-reader decision, unwalked pairs and joint signoff",
            phase_ids=[
                "p02-signing-reader-repair-decision",
                "p07-strict-pair-evidence-and-signoff",
            ],
            phases=phases,
            gates=strict_gates,
            machine_state=strict_state,
            source_artifacts=[
                "strict_signoff",
                "strict_pair_readiness",
                "operator_execution_runbook",
            ],
        ),
        _packet(
            ident="h4_reading_key_attestation",
            title="H4 reading, operator key and attestation",
            phase_ids=["p08-h4-reading-signoff"],
            phases=phases,
            gates=h4_gates,
            machine_state=h4_state,
            source_artifacts=["h4_signoff", "h4_operator_key", "operator_execution_runbook"],
        ),
        _packet(
            ident="paper_choice_and_submission_distance",
            title="Paper choice and downstream submission distance",
            phase_ids=[
                "p09-paper-choice-and-submission-distance",
                "p11-paper-submission-readiness",
            ],
            phases=phases,
            gates=paper_gates,
            machine_state=paper_state,
            source_artifacts=["paper_values", "decisions", "operator_execution_runbook"],
        ),
        _packet(
            ident="rfb_guard_g_a_receipt_boundary",
            title="RFB Guard G-a receipt boundary and conditional refresh prerequisites",
            phase_ids=["p10-downstream-validation-probe-freeze-confirmatory"],
            phases=phases,
            gates=rfb_gates,
            machine_state=rfb_state,
            source_artifacts=["reproducibility_boundary", "rfb_diff_fuzz_receipt"],
            measurement_runbook="rfb_guard_g_a",
            extra_refusals=copy.deepcopy(
                boundary["rfb_guard_g_a"]["operator_runbook"].get("forbidden_shortcuts", [])
            ),
        ),
        _packet(
            ident="guard_gb_leak_renewal",
            title="Guard G-b leak-evidence renewal and single authorized probe prerequisites",
            phase_ids=["p10-downstream-validation-probe-freeze-confirmatory"],
            phases=phases,
            gates=gb_gates,
            machine_state=gb_state,
            source_artifacts=["reproducibility_boundary", "leak_probe_access", "gb_renewal_record"],
            measurement_runbook="guard_gb_leak",
            extra_refusals=copy.deepcopy(
                boundary["leak_guard_g_b"]["operator_runbook"]["forbidden_shortcuts"]
            ),
        ),
        _packet(
            ident="downstream_validation_freeze_confirmatory",
            title="Validation, heavy measurements, freeze and confirmatory sequence after upstream evidence",
            phase_ids=["p10-downstream-validation-probe-freeze-confirmatory"],
            phases=phases,
            gates=downstream_gates,
            machine_state=states["before_tag_gates_open"],
            source_artifacts=[
                "operator_execution_runbook",
                "closure_matrix",
                "operator_evidence_endgame",
            ],
        ),
    ]

    decision_index = _decision_index(data["operator_evidence_endgame"])
    before_tag_index = _before_tag_index(data["operator_evidence_endgame"])
    current_states = states
    problems = _problems(
        data,
        phases,
        packets,
        measurement_runbooks,
        current_states,
        paper_state,
        join_problems,
    )
    counts = data["operator_execution_runbook"]["closure_operator_agenda"]["counts"]
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "generated_by": "scripts/owner_operator_prerequisites.py",
        "what_this_is": (
            "a machine-verifiable consolidation of owner/operator evidence packets and executable "
            "prerequisites across RFB/Guard G-b reproducibility, professional review, legal evidence, "
            "strict parsing, H4, loss-profile and paper-choice decisions, the operator register and "
            "the open before-tag closure gates"
        ),
        "inputs": input_bindings,
        "production_evidence": False,
        "decides_nothing": True,
        "authorizes_nothing": True,
        "executes_no_packet": True,
        "runs_no_validation": True,
        "runs_no_live_rfb_comparison": True,
        "runs_no_probe": True,
        "builds_no_test_frozen_item": True,
        "calls_no_model": True,
        "contacts_no_professional": True,
        "fetches_no_legal_source": True,
        "enrolls_no_key": True,
        "signs_nothing": True,
        "writes_no_decision_signing_authorization_or_paper_choice_line": True,
        "current_states": current_states,
        "overall": {
            "complete": False,
            "ready_for_evidence_execution": False,
            "open_state_consolidation": True,
            "counts": {
                "input_artifacts": len(input_bindings),
                "execution_phases": len(phases),
                "evidence_packets": len(packets),
                "measurement_runbooks": len(measurement_runbooks),
                "rfb_runbook_steps": len(measurement_runbooks["rfb_guard_g_a"]["steps"]),
                "guard_gb_runbook_steps": len(measurement_runbooks["guard_gb_leak"]["steps"]),
                "operator_register_rows": operator_state["rows"],
                "operator_register_rows_undecided": operator_state["undecided"],
                "open_closure_gates": counts["open_closure_gates"],
                "open_closure_gates_needed_before_tag": counts[
                    "open_closure_gates_needed_before_tag"
                ],
                "before_tag_rows_indexed": len(before_tag_index),
            },
        },
        "read_only_orientation": copy.deepcopy(phases["p00-read-only-orientation"]),
        "execution_phases": list(phases.values()),
        "measurement_runbooks": measurement_runbooks,
        "evidence_packets": packets,
        "operator_decision_prerequisites": decision_index,
        "before_tag_gate_prerequisites": before_tag_index,
        "failure_closed_reading": {
            "file_binding_is_not_a_fresh_measurement": True,
            "a_closed_rfb_freeze_item_is_not_a_new_live_comparison": True,
            "absence_is_not_negative_evidence": True,
            "empty_legal_ledgers_are_not_legal_answers": True,
            "unsigned_records_do_not_imply_rejection": True,
            "blocked_readiness_is_not_a_rehearsal_failure": True,
            "scripted_or_rehearsal_rows_are_not_professional_legal_model_or_h4_evidence": True,
            "copied_commands_are_prerequisites_not_permission": True,
            "indexing_a_gate_or_decision_does_not_waive_or_decide_it": True,
        },
        "problems": problems,
        "limits": [
            "the artifact copies executable prerequisites from committed owner artifacts; it does not establish that any actor is authorized, available, professional or willing",
            "the RFB receipt proves only the pinned historical live comparison and exact file binding stated by its own boundary; it is not fresh evidence about the current moment or later upstream movement",
            "Guard G-b absence and staleness are committed-file states; they are not claims about what exists outside the tree and cannot be repaired without the operator-controlled renewal sequence",
            "strict/H4 unsigned states are not rejections, and blocked execution readiness is not a failed rehearsal",
            "professional and legal ledgers being empty means no committed response or answer; it is not negative evidence about the world",
            "the paper-choice reader proves only the machine-visible absence of a standing recording line in DECISIONS.md beside a null specification",
            "heavy commands named by the runbook remain outside worker-phase automation and require their owning authorization path",
        ],
    }


def render_generated_block(doc: dict[str, Any]) -> str:
    counts = doc["overall"]["counts"]
    lines = [
        "",
        "Generated by `make owner-operator-prerequisites` from committed artifacts; do not edit between the markers.",
        "",
        "This is a machine-verifiable prerequisite binder, not permission and not production evidence. Copied commands remain subject to the actor, decision, authorization and ordering constraints of their owning packet.",
        "",
        "## Current machine states",
        "",
        "| State | Open/absent as consolidated | Detail |",
        "|---|---|---|",
    ]
    labels = {
        "rfb_receipt_file_bound_historical": "RFB receipt historical/file-bound",
        "guard_gb_adopted_stale_unusable": "Guard G-b adopted/stale/unusable",
        "strict_parsing_unsigned_and_blocked": "Strict parsing unsigned/blocked",
        "h4_unsigned_unattested_key_not_enrolled": "H4 unsigned/unattested/key not enrolled",
        "professional_review_absent": "Professional review absent",
        "legal_ledgers_empty": "Legal ledgers empty",
        "operator_rows_undecided": "Operator rows undecided",
        "paper_choice_absent": "Paper choice absent",
        "before_tag_gates_open": "Before-tag gates open",
    }
    for key, label in labels.items():
        fact = doc["current_states"][key]
        detail = {k: v for k, v in fact.items() if k != "value" and not isinstance(v, list)}
        lines.append(
            f"| {label} | `{str(fact['value']).lower()}` | {_md_cell(json.dumps(detail, ensure_ascii=False, sort_keys=True))} |"
        )
    lines += [
        "",
        "## Evidence packets",
        "",
        "| Packet | Phases | Measurement runbook | Closure gates | First blocker/prerequisite surface |",
        "|---|---|---|---:|---|",
    ]
    for packet in doc["evidence_packets"]:
        first = "none copied"
        if packet["runbook_phase_ids"]:
            phase = next(
                row
                for row in doc["execution_phases"]
                if row["id"] == packet["runbook_phase_ids"][0]
            )
            first = phase["blockers"][0] if phase.get("blockers") else phase["execution_state"]
        lines.append(
            f"| `{packet['id']}` | {_md_cell(packet['runbook_phase_ids'])} | `{packet['measurement_runbook']}` | {len(packet['closure_gates'])} | {_md_cell(first)} |"
        )
    lines += [
        "",
        "## Measurement evidence-writing controls",
        "",
        "| Runbook | Steps | Evidence-writing steps | Unilateral agent execution |",
        "|---|---:|---|---|",
    ]
    for name, book in doc["measurement_runbooks"].items():
        controls = sorted(
            {
                row["control"]["agent_unilateral_execution"]
                for row in book["steps"]
                if row["control"]["writes_committed_measurement_evidence"]
            }
        )
        lines.append(
            f"| `{name}` | {len(book['steps'])} | {_md_cell(book['evidence_writing_steps'])} | {_md_cell(controls)} |"
        )
    lines += [
        "",
        "## Decision and closure inventory",
        "",
        f"- Execution phases copied from the committed runbook: **{counts['execution_phases']}**.",
        f"- Operator register rows: **{counts['operator_register_rows']}**, undecided **{counts['operator_register_rows_undecided']}**.",
        f"- Open closure gates: **{counts['open_closure_gates']}**; open gates needed before the tag: **{counts['open_closure_gates_needed_before_tag']}**; indexed here: **{counts['before_tag_rows_indexed']}**.",
        "- The JSON artifact carries the exact per-row evidence, consequence, command and refusal surfaces. This document intentionally prints only the rollup.",
        "",
        "## Failure-closed reading",
        "",
    ]
    for key, value in doc["failure_closed_reading"].items():
        lines.append(f"- `{key}`: `{str(value).lower()}`")
    lines += [
        "",
        "A copied command is not permission. A file-bound receipt is not a fresh measurement. Empty ledgers and unsigned records are absences in the tree, never fabricated negative evidence.",
        "",
    ]
    return "\n".join(lines)


def replace_block(text: str, block: str) -> str:
    if BEGIN not in text or END not in text:
        raise PrerequisiteError(f"{DOC_REL} lacks its generated markers")
    before, rest = text.split(BEGIN, 1)
    _, after = rest.split(END, 1)
    return before + BEGIN + block + END + after


def outputs(root: Path = ROOT) -> tuple[dict[str, str], dict[str, Any]]:
    built = build(root)
    doc_path = root / DOC_REL
    doc_text = (
        doc_path.read_text(encoding="utf-8")
        if doc_path.exists()
        else (
            "# Owner/operator evidence prerequisites\n\n"
            "Machine consolidation of evidence packets and executable prerequisites. "
            "Indexing a prerequisite is not permission, a decision or evidence.\n\n"
            + BEGIN
            + "\n\n"
            + END
            + "\n"
        )
    )
    return {
        OUT_REL: render_json(built),
        DOC_REL: replace_block(doc_text, render_generated_block(built)),
    }, built


def differences(root: Path = ROOT) -> list[str]:
    files, _ = outputs(root)
    out = []
    for rel, expected in files.items():
        path = root / rel
        if not path.exists() or path.read_text(encoding="utf-8") != expected:
            out.append(rel)
    return out


def status(root: Path = ROOT) -> int:
    doc = build(root)
    for key, fact in doc["current_states"].items():
        print(f"{key}: open_or_absent={fact['value']}")
    counts = doc["overall"]["counts"]
    print(f"operator_register_rows_undecided: {counts['operator_register_rows_undecided']}")
    print(f"open_closure_gates_needed_before_tag: {counts['open_closure_gates_needed_before_tag']}")
    if doc["problems"]:
        print("problems:")
        for row in doc["problems"]:
            print(f"- {row}")
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--write", action="store_true")
    sub.add_parser("status")
    args = parser.parse_args(argv)
    if args.command == "status":
        return status(ROOT)
    files, built = outputs(ROOT)
    if args.write:
        for rel, text in files.items():
            (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / rel).write_text(text, encoding="utf-8")
        return 0 if not built["problems"] else 1
    bad = [rel for rel, text in files.items() if (ROOT / rel).read_text(encoding="utf-8") != text]
    for rel in bad:
        print(f"{rel}: stale; run make owner-operator-prerequisites", file=sys.stderr)
    for row in built["problems"]:
        print(f"problem: {row}", file=sys.stderr)
    return 1 if bad or built["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
