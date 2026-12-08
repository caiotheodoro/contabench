"""The consolidated operator execution runbook is generated, dependency-ordered and inert."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _module():
    if "operator_execution_runbook" in sys.modules:
        return sys.modules["operator_execution_runbook"]
    spec = importlib.util.spec_from_file_location(
        "operator_execution_runbook", ROOT / "scripts" / "operator_execution_runbook.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["operator_execution_runbook"] = module
    spec.loader.exec_module(module)
    return module


def _built():
    return _module().outputs(ROOT)


def test_committed_runbook_files_are_what_the_tree_gives():
    files, _ = _built()
    for rel, text in files.items():
        assert (ROOT / rel).read_text(encoding="utf-8") == text, (
            f"{rel} is stale; run make operator-execution-runbook"
        )


def test_the_runbook_decides_signs_authorizes_fetches_and_imports_nothing():
    _, m = _built()
    assert m["decides"] == []
    assert m["recommends"] == []
    assert m["authorizes"] == []
    assert m["signs"] == []
    assert m["fetches"] == []
    assert m["calls_no_model"] is True
    assert m["builds_no_test_frozen_item"] is True
    assert m["fetches_nothing"] is True
    assert m["imports_no_professional_answer"] is True
    assert m["writes_no_intake_signing_authorization_or_paper_choice_line"] is True


def test_input_hashes_are_exact_and_cover_the_wave9_packages():
    _, m = _built()
    rows = {r["path"]: r for r in m["inputs"]}
    required = {
        "data/manifests/review_operator_packet.json",
        "data/legal_archive/execution_packet.json",
        "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
        "data/signing_readers/reader_parity.json",
        "data/manifests/h4_signoff.json",
        "data/manifests/loss_profile_decision_deepening.json",
        "data/paper/paper_values.json",
        "data/manifests/operator_decision_agenda.json",
        "data/manifests/review_blind_minimum.json",
        "data/manifests/reviewer_answer_intake.json",
        "data/legal_archive/answer_ledger.json",
        "data/manifests/strict_json_migration_rehearsal.json",
        "data/integration/merge_validation_structural_barrier/wave9-integrated.json",
        "data/manifests/operator_evidence_execution_matrix.json",
    }
    assert required <= set(rows)
    for rel in required:
        data = (ROOT / rel).read_bytes()
        import hashlib

        assert rows[rel]["sha256"] == hashlib.sha256(data).hexdigest()
        assert rows[rel]["bytes"] == len(data)


def test_dependencies_are_acyclic_and_do_not_make_paper_choice_a_freeze_prerequisite():
    _, m = _built()
    phases = {p["id"]: p for p in m["phases"]}
    for phase in phases.values():
        for dep in phase.get("depends_on", []):
            assert dep in phases
            assert dep != phase["id"]
    assert (
        "p09-paper-choice-and-submission-distance"
        not in phases["p10-downstream-validation-probe-freeze-confirmatory"]["depends_on"]
    )
    assert "p06-loss-profile-decision" in phases["p08-h4-reading-signoff"]["depends_on"]
    assert (
        "p01a-integration-validation-policy"
        not in phases["p10-downstream-validation-probe-freeze-confirmatory"]["depends_on"]
    )
    assert set(phases["p11-paper-submission-readiness"]["depends_on"]) == {
        "p09-paper-choice-and-submission-distance",
        "p10-downstream-validation-probe-freeze-confirmatory",
    }
    # Kahn topological sort: every hard dependency must have a valid order.
    remaining = {k: set(p.get("depends_on", [])) for k, p in phases.items()}
    done = []
    while remaining:
        ready = sorted(k for k, deps in remaining.items() if not deps)
        assert ready, "dependency cycle"
        done.extend(ready)
        remaining = {k: deps - set(ready) for k, deps in remaining.items() if k not in ready}
    assert set(done) == set(phases)


def test_current_blockers_are_read_from_committed_state_not_invented():
    _, m = _built()
    state = m["current_state"]
    strict = json.loads(
        (ROOT / "data/manifests/strict_json_unwalked_pair_execution_readiness.json").read_text()
    )
    review = json.loads((ROOT / "data/manifests/review_operator_packet.json").read_text())
    ledger = json.loads((ROOT / "data/legal_archive/acquisition_ledger.json").read_text())
    assert state["strict_parsing"]["readiness_state"] == strict["readiness_state"]
    assert [b["blocker"] for b in state["strict_parsing"]["blockers"]] == [
        b["blocker"] for b in strict["blockers"]
    ]
    assert (
        state["professional_review"]["production_verdict"]
        == review["tree_today"]["production_verdict"]
    )
    assert state["legal_sources"]["ledger_records"] == len(ledger["records"])
    assert state["h4"]["signoff_status"] == "unsigned"
    assert state["paper"]["paper_choice"] is None
    execution = json.loads(
        (ROOT / "data/manifests/operator_evidence_execution_matrix.json").read_text()
    )
    indexed = state["operator_evidence_execution"]
    assert indexed["complete"] is False
    assert indexed["open_state_matrix"] is True
    assert indexed["n_open_asks"] == execution["overall"]["n_asks"]
    assert indexed["counts_by_track"] == execution["overall"]["counts_by_track"]
    assert indexed["production_evidence"] is False
    assert indexed["decides_nothing"] is True
    assert indexed["authorizes_nothing"] is True


def test_execution_phases_carry_commands_consequences_and_hard_stops():
    _, m = _built()
    phases = {p["id"]: p for p in m["phases"]}
    for ident, phase in phases.items():
        assert phase["commands"], ident
        assert phase["consequences"], ident
        assert phase["evidence_produced"] is not None, ident
    review = phases["p05-professional-review-production"]
    assert review["hash_binding"]["A"]["archive_sha256"]
    assert review["hash_binding"]["B"]["archive_sha256"]
    assert (
        "any disclosure of key material or another slot's archive to a reviewer"
        in review["hard_no"]
    )
    legal = phases["p03-legal-source-acquisition"]
    assert len(legal["targets"]) == len(
        json.loads((ROOT / "data/legal_archive/execution_packet.json").read_text())[
            "exact_first_pass_plan"
        ]
    )
    assert all(row["fetch_command"] for row in legal["targets"])
    strict = phases["p07-strict-pair-evidence-and-signoff"]
    assert strict["exact_command_blocks_are_in"]["blocked_today_ids"]
    assert any("not permission" in row["expected_result"] for row in strict["commands"])
    downstream = phases["p10-downstream-validation-probe-freeze-confirmatory"]
    assert any("never run a probe" in item for item in downstream["hard_no"])


def test_loss_h4_dependency_and_push_merge_phase_are_bounded_by_committed_evidence():
    _, m = _built()
    phases = {p["id"]: p for p in m["phases"]}
    h4 = phases["p08-h4-reading-signoff"]
    loss_deep = json.loads(
        (ROOT / "data/manifests/loss_profile_decision_deepening.json").read_text()
    )
    packet = json.loads((ROOT / "data/manifests/h4_signoff_packet.json").read_text())
    assert h4["loss_profile_dependency"]["h4_profile"] == packet["profile"] == "audit_strict"
    assert h4["loss_profile_dependency"]["h4_cpa_cost_brl"] == packet["cpa_cost_brl"]
    assert (
        h4["loss_profile_dependency"]["loss_deepening_h4_scenarios_depend_on_principal"]
        == loss_deep["scripted_answerers"]["h4_scenarios_whose_verdict_depends_on_the_principal"]
    )
    assert any("loss-principal" in item for item in h4["blockers"])
    assert h4["loss_profile_dependency"]["principal_register_row"] == "loss-principal"
    assert "smallest committed decision phase" in h4["loss_profile_dependency"]["why_hard"]

    push = phases["p01a-integration-validation-policy"]
    barrier = json.loads(
        (
            ROOT / "data/integration/merge_validation_structural_barrier/wave9-integrated.json"
        ).read_text()
    )
    assert push["register_rows"] == [
        "push-gate-installation-policy",
        "merge-chain-validation-policy",
    ]
    assert push["controlled_policy_state"] == barrier["policy_state"]
    assert push["controlled_policy_state"]["push_gate_installation"]["decision"] is None
    assert push["controlled_policy_state"]["merge_chain_validation"]["decision"] is None
    assert (
        push["rehearsal_boundary"]
        == barrier["push_gate_installation"]["rehearsal"]["not_evidence_of"]
    )
    assert any("not a committed hard prerequisite" in item for item in push["consequences"])
    assert any(
        "never install or inspect a hook in another clone" in item for item in push["hard_no"]
    )
    state = m["current_state"]["push_gate_merge_chain"]
    assert state["installation_is_machine_local"] is True
    assert state["packet_installs_no_hook"] is True
    assert state["supplementary_records_are_validation"] is False


def test_document_contains_the_dependency_and_hash_sections():
    text = (ROOT / "docs/OPERATOR_EXECUTION_RUNBOOK.md").read_text(encoding="utf-8")
    for needle in (
        "## Current blockers at a glance",
        "## Owner-readable attestation paths",
        "### Completed or machinery-only items not carried forward as work",
        "#### `professional-review-attestation`",
        "#### `legal-source-and-professional-answer-attestation`",
        "#### `strict-parsing-pair-and-signoff-attestation`",
        "#### `loss-h4-attestation`",
        "## Dependency order",
        "## Input artifact hashes",
        "### `p05-professional-review-production`",
        "### `p07-strict-pair-evidence-and-signoff`",
        "### `p11-paper-submission-readiness`",
        "never run a probe or build test_frozen",
    ):
        assert needle in text


def test_actor_labels_do_not_claim_an_owner_or_operator_decision():
    spec = importlib.util.spec_from_file_location(
        "operator_decisions", ROOT / "scripts" / "operator_decisions.py"
    )
    assert spec is not None and spec.loader is not None
    decisions = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(decisions)
    _, m = _built()
    labels = []
    for phase in m["phases"]:
        labels.append(phase["actor"])
        labels.extend(row["actor"] for row in phase["commands"])
    assert labels
    assert [label for label in labels if decisions.implies_a_decision(label)] == []


def test_attestation_paths_are_exact_current_agenda_and_not_stale_completed_work():
    _, m = _built()
    attestation = m["attestation_paths"]
    assert [x["id"] for x in attestation["active_paths"]] == [
        "professional-review-attestation",
        "legal-source-and-professional-answer-attestation",
        "strict-parsing-pair-and-signoff-attestation",
        "loss-h4-attestation",
    ]
    serialized = json.dumps(m)
    assert (
        "the tree has no import path that turns a professional answer into evidence"
        not in serialized
    )
    assert "whatever intake format a dated entry establishes" not in serialized
    assert "even though the integration head has green evidence" not in serialized

    phases = {p["id"]: p for p in m["phases"]}
    legal = phases["p04-legal-professional-questions-and-policy"]
    assert any(
        "answer-intake path exists but its ledger is empty" in item for item in legal["blockers"]
    )
    downstream = phases["p10-downstream-validation-probe-freeze-confirmatory"]
    assert any(
        "exact final-head validation cannot come from a receipt inside the commit it certifies"
        in item
        for item in downstream["blockers"]
    )
    validation = m["current_state"]["downstream_evidence"]["validation_receipts"]
    assert "exact final-head validation" in validation["reading"]
    assert validation["green_receipt_commits"]
    assert validation["non_green_receipt_commits"]
    assert all(
        not row["path"].endswith(".portable.json") for row in validation["committed_receipts"]
    )
    assert all(len(row["commit"]) == 40 for row in validation["committed_receipts"])

    review = next(
        x for x in attestation["active_paths"] if x["id"] == "professional-review-attestation"
    )
    mb = review["minimum_blind_weakness"]
    assert mb["scenario"] == "no_blind_answer_cleared_by_an_outsider_citing_the_oldest_entry"
    assert mb["registered_gate_passed"] is True
    assert mb["random_cleared_by_resolution"] == mb["random_items"]
    assert mb["candidate_rules_are_unregistered"] is True
    assert "data/review/responses/A.json" in {x["path"] for x in review["attestation_surface"]}
    assert "DECISIONS.md REVIEW-INTAKE lines" in {x["path"] for x in review["attestation_surface"]}

    legal_path = next(
        x
        for x in attestation["active_paths"]
        if x["id"] == "legal-source-and-professional-answer-attestation"
    )
    assert legal_path["current_state"]["answer_ledger_records"] == 0
    assert legal_path["current_state"]["correction_protocol_open"] is True
    assert (
        "the unrowed correction protocol for a recorded professional answer"
        in legal_path["unresolved_decisions"]
    )

    strict_path = next(
        x
        for x in attestation["active_paths"]
        if x["id"] == "strict-parsing-pair-and-signoff-attestation"
    )
    rehearsal = json.loads(
        (ROOT / "data/manifests/strict_json_migration_rehearsal.json").read_text()
    )
    base = strict_path["current_state"]["base_rehearsal"]
    assert base["scenarios_recorded"] == len(rehearsal["scenarios"])
    assert base["scenarios_held"] == len(rehearsal["scenarios"])
    assert base["bound_file_hashes_match_tree"] is True
    assert base["covers_no_unwalked_pair_by_itself"] is True

    not_reopened = {x["item"] for x in attestation["not_reopened"]}
    assert "legal professional answer intake machinery" in not_reopened
    assert "base strict-json migration rehearsal" in not_reopened
    assert "H4 rehearsal and forgery controls" in not_reopened


def test_unified_closure_operator_agenda_covers_open_gates_and_undecided_rows_once():
    _, m = _built()
    unified = m["closure_operator_agenda"]
    closure = json.loads((ROOT / "data/manifests/closure_matrix.json").read_text())
    register = json.loads((ROOT / "data/manifests/operator_decision_register.json").read_text())
    agenda = json.loads((ROOT / "data/manifests/operator_decision_agenda.json").read_text())

    rows = unified["rows"]
    open_gates = {g["id"] for g in closure["gates"] if g["state"] == "open"}
    represented_gates = [r["closure_gate"] for r in rows if r["closure_gate"]]
    assert len(represented_gates) == len(set(represented_gates))
    assert set(represented_gates) == open_gates

    undecided = {r["id"] for r in register["rows"] if r["decision"] is None}
    represented_rows = [rid for row in rows for rid in row["register_rows"]]
    assert len(represented_rows) == len(set(represented_rows))
    assert set(represented_rows) == undecided

    unrowed = {r["gate"] for r in agenda["unrowed_decision_gate_items"]}
    assert {r["closure_gate"] for r in rows if r["unrowed_decision_gate"]} == unrowed
    assert unified["counts"] == {
        "open_closure_gates": len(open_gates),
        "open_closure_gates_needed_before_tag": closure["n_open_needed_before_tag"],
        "undecided_register_rows": register["n_undecided"],
        "unrowed_open_owner_operator_decision_gates": agenda["counts"][
            "open_decision_gates_without_register_rows"
        ],
        "unified_rows": len(rows),
        "unified_rows_needed_before_tag_or_in_tag_decision_subset": sum(
            bool(r["needed_before_tag"] or r["tag_decision_subset"]) for r in rows
        ),
        "represented_register_rows": len(represented_rows),
        "rows_without_exact_evidence": 0,
        "rows_without_deferral_consequence": 0,
        "rows_without_machine_check": 0,
    }


def test_unified_closure_operator_agenda_order_evidence_consequences_and_machine_rows():
    _, m = _built()
    rows = m["closure_operator_agenda"]["rows"]
    by_id = {r["id"]: r for r in rows}
    assert [r["sequence"] for r in rows] == list(range(1, len(rows) + 1))
    layer = 0
    for row in rows:
        assert row["layer"] >= layer
        layer = row["layer"]
        assert row["evidence_required_summary"], row["id"]
        assert row["consequence_of_deferral_summary"], row["id"]
        assert row["machine_checks"], row["id"]
        assert row["ordering_is_dependency_only_not_a_recommendation"] is True
        for dep in row["depends_on"]:
            assert dep in by_id
            assert by_id[dep]["sequence"] < row["sequence"], (dep, row["id"])
        for check in row["machine_checks"]:
            assert check["artifact"].startswith(("data/manifests/", "docs/"))
            assert check["check_command"].startswith("make ")
            assert check["selector"]
    assert all("decides" not in r or r["decides"] == [] for r in rows)

    # A dependency-sensitive pair fixed by the committed closure graph: strict rehearsal must
    # precede both strict decision gates, and probe authorization must follow its four rule gates.
    assert (
        by_id["gate:issue-25-strict-json-rehearsal"]["sequence"]
        < by_id["gate:issue-25-amount-type"]["sequence"]
    )
    assert (
        by_id["gate:issue-25-strict-json-rehearsal"]["sequence"]
        < by_id["gate:issue-25-t1real-envelope"]["sequence"]
    )
    probe = by_id["gate:issue-22-probe-authorization"]
    for dep in (
        "gate:freeze:seed-decision",
        "gate:issue-22-failed-probe-rule",
        "gate:issue-22-grant-label-rules",
        "gate:issue-22-prior-accesses",
        "row:gb-commit-and-clean-tree-in-the-record",
        "row:gb-generator-changes-before-the-tag",
        "row:gb-one-entry-one-probe",
    ):
        assert dep in probe["depends_on"]
        assert by_id[dep]["sequence"] < probe["sequence"]

    review_rows = [
        "row:review-q1",
        "row:review-q2",
        "row:review-q3",
        "row:review-q5",
        "row:review-q6",
    ]
    assert all(
        by_id[row]["sequence"] < by_id["gate:review-reviewers-engaged"]["sequence"]
        for row in review_rows
    )


def test_unified_closure_operator_agenda_document_section_is_generated():
    text = (ROOT / "docs/OPERATOR_EXECUTION_RUNBOOK.md").read_text(encoding="utf-8")
    for needle in (
        "## Machine-checked closure/operator agenda",
        "open closure gates needed before the tag",
        "unified executable rows",
        "#### 1. `gate:freeze:interval-coverage`",
        "Exact evidence required:",
        "Consequence of deferral:",
        "Machine-checked rows/surfaces:",
        "Ordering rule: dependency layers first; lexical node id inside one layer",
    ):
        assert needle in text
