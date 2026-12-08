"""The consolidated owner/operator evidence-prerequisite binder (DECISIONS.md D278)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "owner_operator_prerequisites.json"
DOC = ROOT / "docs" / "OWNER_OPERATOR_PREREQUISITES.md"
RUNBOOK = ROOT / "data" / "manifests" / "operator_execution_runbook.json"
BOUNDARY = ROOT / "data" / "manifests" / "reproducibility_boundary.json"


def module():
    if "owner_operator_prerequisites" in sys.modules:
        return sys.modules["owner_operator_prerequisites"]
    spec = importlib.util.spec_from_file_location(
        "owner_operator_prerequisites", ROOT / "scripts" / "owner_operator_prerequisites.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["owner_operator_prerequisites"] = mod
    spec.loader.exec_module(mod)
    return mod


def manifest() -> dict:
    return json.loads(OUT.read_text(encoding="utf-8"))


def runbook() -> dict:
    return json.loads(RUNBOOK.read_text(encoding="utf-8"))


def boundary() -> dict:
    return json.loads(BOUNDARY.read_text(encoding="utf-8"))


def packets() -> dict[str, dict]:
    return {row["id"]: row for row in manifest()["evidence_packets"]}


def test_committed_outputs_are_what_the_tree_gives():
    mod = module()
    files, built = mod.outputs(ROOT)
    assert OUT.read_text(encoding="utf-8") == files[mod.OUT_REL]
    assert DOC.read_text(encoding="utf-8") == files[mod.DOC_REL]
    assert built["problems"] == []


def test_the_binder_is_not_evidence_permission_or_execution():
    doc = manifest()
    assert doc["production_evidence"] is False
    assert doc["decides_nothing"] is True
    assert doc["authorizes_nothing"] is True
    assert doc["executes_no_packet"] is True
    assert doc["runs_no_validation"] is True
    assert doc["runs_no_live_rfb_comparison"] is True
    assert doc["runs_no_probe"] is True
    assert doc["builds_no_test_frozen_item"] is True
    assert doc["calls_no_model"] is True
    assert doc["contacts_no_professional"] is True
    assert doc["fetches_no_legal_source"] is True
    assert doc["enrolls_no_key"] is True
    assert doc["signs_nothing"] is True
    assert doc["writes_no_decision_signing_authorization_or_paper_choice_line"] is True
    assert doc["overall"]["complete"] is False
    assert doc["overall"]["ready_for_evidence_execution"] is False
    assert doc["overall"]["open_state_consolidation"] is True
    assert len(doc["inputs"]) == 21
    assert all(len(row["sha256"]) == 64 for row in doc["inputs"].values())
    text = DOC.read_text(encoding="utf-8")
    assert "not permission and not production evidence" in text
    assert "A copied command is not permission" in text


def test_the_named_evidence_states_are_exactly_preserved_not_recategorized():
    states = manifest()["current_states"]

    rfb = states["rfb_receipt_file_bound_historical"]
    assert rfb["value"] is True
    assert rfb["evidence_class"] == "file_bound_historical_live_receipt"
    assert rfb["file_binding_matches"] is True
    assert rfb["upstream_pin_matches"] is True
    assert rfb["receipt_passed"] is True
    assert rfb["n_vectors"] == 10000
    assert rfb["n_compared"] == 9897
    assert rfb["fresh_live_comparison_run_by_this_artifact"] is False
    assert rfb["closure_freeze_rfb_receipt_state"] == "closed"

    gb = states["guard_gb_adopted_stale_unusable"]
    assert gb["value"] is True
    assert gb["evidence_class"] == "adopted_stale_unusable_at_freeze"
    assert gb["freshness_state"] == "stale"
    assert gb["usable_at_freeze"] is False
    assert gb["accesses_recorded"] == 1
    assert gb["last_access_kind"] == "adopted"
    assert gb["last_access_authorized_by"] is None
    assert gb["standing_grants"] == 0
    assert gb["renewal_record_status"] == "not_decided"
    assert gb["closure_leak_evidence_state"] == "open"

    strict = states["strict_parsing_unsigned_and_blocked"]
    assert strict["value"] is True
    assert strict["signoff_status"] == "unsigned"
    assert strict["decision"] is None
    assert strict["readiness_state"] == "blocked"
    assert strict["ready_to_execute"] is False
    assert strict["pair_candidates"] == 6

    h4 = states["h4_unsigned_unattested_key_not_enrolled"]
    assert h4["value"] is True
    assert h4["signoff_status"] == "unsigned"
    assert h4["attestation_present"] is False
    assert h4["operator_key_status"] == "not_enrolled"

    review = states["professional_review_absent"]
    assert review["value"] is True
    assert review["stage"] == "designed_not_run"
    assert review["verdict"] == "refused"
    assert review["slots_with_files"] == []
    assert review["evidence_refusals"] == 1
    assert review["operator_refusals"] == 10

    legal = states["legal_ledgers_empty"]
    assert legal["value"] is True
    assert legal["acquisition_records"] == 0
    assert legal["answer_records"] == 0
    assert legal["first_pass_targets"] == 8
    assert legal["professional_questions"] == 58

    operator = states["operator_rows_undecided"]
    assert operator["rows"] == 37
    assert operator["undecided"] == 37
    assert operator["decided"] == 0

    paper = states["paper_choice_absent"]
    assert paper["value"] is True
    assert paper["paper_choice"] is None
    assert paper["decision"] is None
    assert paper["standing_record_count"] == 0
    assert paper["closure_paper_choice_state"] == "open"
    assert paper["closure_paper_choice_needed_before_tag"] is False

    closure = states["before_tag_gates_open"]
    assert closure["value"] is True
    assert closure["open_needed_before_tag"] == 50
    assert closure["open_closure_gates"] == 79
    assert closure["closure_gates_total"] == 93


def test_every_runbook_phase_and_command_is_copied_not_retyped():
    doc = manifest()
    source_phases = {row["id"]: row for row in runbook()["phases"]}
    copied_phases = {row["id"]: row for row in doc["execution_phases"]}
    assert list(copied_phases) == list(source_phases)
    assert len(copied_phases) == 13
    for ident, copied in copied_phases.items():
        source = source_phases[ident]
        assert copied["commands"] == source.get("commands", [])
        assert copied["actor"] == source["actor"]
        assert copied["execution_state"] == source["execution_state"]
        assert copied.get("depends_on", []) == source.get("depends_on", [])
        assert copied.get("blockers", []) == source.get("blockers", [])
    assert doc["read_only_orientation"]["id"] == "p00-read-only-orientation"
    assert doc["read_only_orientation"]["execution_state"] == "executable_read_only"


def test_measurement_runbooks_copy_the_boundary_and_keep_evidence_steps_operator_controlled():
    doc = manifest()
    source = boundary()
    books = doc["measurement_runbooks"]
    assert set(books) == {"rfb_guard_g_a", "guard_gb_leak"}
    assert books["rfb_guard_g_a"]["steps"] == source["rfb_guard_g_a"]["operator_runbook"]["steps"]
    assert books["guard_gb_leak"]["steps"] == source["leak_guard_g_b"]["operator_runbook"]["steps"]
    assert len(books["rfb_guard_g_a"]["steps"]) == 8
    assert len(books["guard_gb_leak"]["steps"]) == 8

    rfb_evidence = [
        row
        for row in books["rfb_guard_g_a"]["steps"]
        if row["control"]["writes_committed_measurement_evidence"]
    ]
    assert len(rfb_evidence) == 1
    assert rfb_evidence[0]["command"] == "make diff-fuzz-live"
    assert rfb_evidence[0]["control"]["permission_required"] == "operator_refresh_decision"
    assert rfb_evidence[0]["control"]["agent_unilateral_execution"] == "forbidden"
    assert rfb_evidence[0]["control"]["builds_test_frozen"] is False

    gb_evidence = [
        row
        for row in books["guard_gb_leak"]["steps"]
        if row["control"]["writes_committed_measurement_evidence"]
    ]
    assert len(gb_evidence) == 1
    assert gb_evidence[0]["command"] == "make leak-probe DECISION=D0NN"
    assert (
        gb_evidence[0]["control"]["permission_required"]
        == "operator_renewal_record_and_standing_grant"
    )
    assert gb_evidence[0]["control"]["agent_unilateral_execution"] == "forbidden"
    assert gb_evidence[0]["control"]["builds_test_frozen"] is True
    assert gb_evidence[0]["control"]["requires_standing_test_frozen_grant"] is True


def test_packet_coverage_binds_the_named_domains_without_promotion():
    expected = {
        "owner_operator_decision_inventory",
        "integration_validation_policy",
        "legal_sources_answers_policy",
        "professional_review_minimum_blind",
        "loss_profile_operator_choices",
        "strict_parsing_unwalked_pairs_and_signoff",
        "h4_reading_key_attestation",
        "paper_choice_and_submission_distance",
        "rfb_guard_g_a_receipt_boundary",
        "guard_gb_leak_renewal",
        "downstream_validation_freeze_confirmatory",
    }
    assert set(packets()) == expected
    for packet in packets().values():
        assert packet["not_permission"] is True
        assert packet["not_production_evidence"] is True
        assert packet["agent_unilateral_execution"] == (
            "forbidden_except_read_only_checks_explicitly_marked_in_the_owning_packet"
        )
        assert packet["evidence_that_counts"]
        assert packet["forbidden_substitutes"]
        assert packet["machine_state"]["value"] is True
    integration = packets()["integration_validation_policy"]["machine_state"]
    assert integration["value"] is True
    assert integration["execution_state"] == "blocked_both_controlled_policy_states_null"
    assert integration["push_gate_installation_decision"] is None
    assert integration["merge_chain_validation_decision"] is None
    assert integration["register_rows"] == [
        "push-gate-installation-policy",
        "merge-chain-validation-policy",
    ]

    loss = packets()["loss_profile_operator_choices"]["machine_state"]
    assert loss["value"] is True
    assert loss["execution_state"] == "blocked_all_rows_undecided"
    assert len(loss["register_rows"]) == 7
    assert loss["undecided_register_rows"] == loss["register_rows"]

    assert packets()["paper_choice_and_submission_distance"]["machine_state"]["value"] is True
    assert packets()["rfb_guard_g_a_receipt_boundary"]["measurement_runbook"] == "rfb_guard_g_a"
    assert packets()["guard_gb_leak_renewal"]["measurement_runbook"] == "guard_gb_leak"
    assert {row["id"] for row in packets()["rfb_guard_g_a_receipt_boundary"]["closure_gates"]} == {
        "issue-5-cigarette-ipi-field",
        "issue-23-schema-comment",
        "issue-32-legal-scope",
        "issue-32-l5-registry-wording",
        "freeze:rfb-receipt",
    }
    assert {row["id"] for row in packets()["guard_gb_leak_renewal"]["closure_gates"]} == {
        "issue-22-prior-accesses",
        "issue-22-failed-probe-rule",
        "issue-22-grant-label-rules",
        "issue-22-probe-authorization",
        "freeze:seed-decision",
        "freeze:leak-evidence-current",
    }


def test_operator_and_before_tag_prerequisites_are_indexed_without_decision():
    doc = manifest()
    rows = doc["operator_decision_prerequisites"]
    assert len(rows) == 37
    assert {row["state"] for row in rows} == {"undecided"}
    assert all(row["exact_evidence_needed"] for row in rows)
    assert all(row["machine_visible_consequences"] for row in rows)
    gates = doc["before_tag_gate_prerequisites"]
    assert len(gates) == 50
    assert len({row["id"] for row in gates}) == 50
    assert all(row["evidence_missing"] or row["observed"] for row in gates)
    assert all(row["unified_row"]["evidence_required_summary"] for row in gates)
    assert all(row["unified_row"]["consequence_of_deferral_summary"] for row in gates)
    counts = doc["overall"]["counts"]
    assert counts["before_tag_rows_indexed"] == 50
    assert counts["open_closure_gates_needed_before_tag"] == 50


def test_failure_closed_reading_refuses_the_named_substitutions():
    assert manifest()["failure_closed_reading"] == {
        "file_binding_is_not_a_fresh_measurement": True,
        "a_closed_rfb_freeze_item_is_not_a_new_live_comparison": True,
        "absence_is_not_negative_evidence": True,
        "empty_legal_ledgers_are_not_legal_answers": True,
        "unsigned_records_do_not_imply_rejection": True,
        "blocked_readiness_is_not_a_rehearsal_failure": True,
        "scripted_or_rehearsal_rows_are_not_professional_legal_model_or_h4_evidence": True,
        "copied_commands_are_prerequisites_not_permission": True,
        "indexing_a_gate_or_decision_does_not_waive_or_decide_it": True,
    }
