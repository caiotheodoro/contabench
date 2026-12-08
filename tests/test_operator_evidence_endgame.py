"""The operator/professional evidence endgame reader (DECISIONS.md D271)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "operator_evidence_endgame.json"
DOC = ROOT / "docs" / "OPERATOR_EVIDENCE_ENDGAME.md"


def module():
    if "operator_evidence_endgame" in sys.modules:
        return sys.modules["operator_evidence_endgame"]
    spec = importlib.util.spec_from_file_location(
        "operator_evidence_endgame", ROOT / "scripts" / "operator_evidence_endgame.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["operator_evidence_endgame"] = mod
    spec.loader.exec_module(mod)
    return mod


def manifest() -> dict:
    return json.loads(OUT.read_text(encoding="utf-8"))


def packets() -> dict[str, dict]:
    return {row["id"]: row for row in manifest()["evidence_packets"]}


def test_committed_outputs_are_what_the_tree_gives():
    mod = module()
    files, built = mod.outputs(ROOT)
    assert OUT.read_text(encoding="utf-8") == files[mod.OUT_REL]
    assert DOC.read_text(encoding="utf-8") == files[mod.DOC_REL]
    assert built["problems"] == []


def test_the_endgame_is_a_reader_not_evidence_permission_or_execution():
    doc = manifest()
    assert doc["production_evidence"] is False
    assert doc["decides_nothing"] is True
    assert doc["authorizes_nothing"] is True
    assert doc["executes_no_packet"] is True
    assert doc["no_model_call"] is True
    assert doc["no_test_frozen_item"] is True
    assert doc["no_professional_contacted"] is True
    assert doc["no_legal_source_fetched"] is True
    assert doc["no_key_enrolled"] is True
    assert doc["nothing_signed"] is True
    assert doc["overall"]["complete"] is False
    assert doc["overall"]["endgame_ready"] is False
    assert doc["overall"]["open_state_reader"] is True
    assert len(doc["inputs"]) == 21
    assert all(len(row["sha256"]) == 64 for row in doc["inputs"].values())
    text = DOC.read_text(encoding="utf-8")
    assert "not permission and not production evidence" in text
    assert "indexing a gate is not a waiver" in text


def test_the_lane_facts_are_exactly_machine_visible_and_not_recategorized():
    states = manifest()["current_states"]
    assert states["professional_review_absent"]["value"] is True
    assert states["professional_review_absent"]["production_verdict"] == "refused"
    assert states["professional_review_absent"]["production_stage"] == "designed_not_run"
    assert states["professional_review_absent"]["responses_present"] == []

    assert states["strict_parsing_unsigned"]["value"] is True
    assert states["strict_parsing_unsigned"]["status"] == "unsigned"

    blocked = states["unwalked_pair_execution_blocked"]
    assert blocked["value"] is True
    assert blocked["readiness_state"] == "blocked"
    assert blocked["ready_to_execute"] is False
    assert blocked["pairs"] == 6
    assert "no run of the four-run matrix exists" in blocked["blockers"]

    h4 = states["h4_unsigned_unattested"]
    assert h4["value"] is True
    assert h4["signoff_status"] == "unsigned"
    assert h4["attestation_present"] is False
    assert h4["operator_key_status"] == "not_enrolled"

    legal = states["legal_ledgers_empty"]
    assert legal["value"] is True
    assert legal["acquisition_records"] == 0
    assert legal["answer_records"] == 0
    assert legal["acquisition_order_targets"] == 8
    assert legal["professional_questions"] == 58

    assert states["operator_rows_undecided"]["rows"] == 36
    assert states["operator_rows_undecided"]["undecided"] == 36
    assert states["operator_rows_undecided"]["decided"] == 0
    assert states["before_tag_gates_open"]["open_needed_before_tag"] == 50


def test_packet_rollup_covers_the_five_tracks_without_promoting_rehearsals():
    expected = {
        "professional_review_minimum_blind": (13, 10, 3, 5),
        "legal_l234_sources_and_answers": (70, 4, 66, 4),
        "strict_parsing_unwalked_pairs_and_signoff": (6, 4, 2, 5),
        "loss_profile_choices": (8, 7, 1, 1),
        "h4_reading_signoff": (7, 5, 2, 5),
    }
    assert set(packets()) == set(expected)
    for ident, (asks, decisions, evidence, missing) in expected.items():
        packet = packets()[ident]
        assert packet["counts"]["asks"] == asks
        assert packet["counts"]["operator_decisions"] == decisions
        assert packet["counts"]["outside_or_evidence_asks"] == evidence
        assert packet["counts"]["missing_predicates"] == missing
        assert packet["production_evidence_exists"] is False
        assert packet["not_permission"] is True
        assert packet["not_production_evidence"] is True
        assert packet["rehearsal_gaps"] or ident == "loss_profile_choices"
        for ask in packet["asks"]:
            assert ask["acceptance_criteria"]
            assert ask["forbidden_substitutes"]
            assert ask["evidence_now"]
    assert manifest()["overall"]["counts"]["execution_matrix_asks"] == 104


def test_all_36_operator_decision_rows_carry_consequences_and_none_is_decided():
    rows = manifest()["operator_decision_consequences"]
    assert len(rows) == 36
    assert {row["state"] for row in rows} == {"undecided"}
    assert all(row["decision"] is None and row["decided_by"] is None for row in rows)
    assert all(row["options"] for row in rows)
    assert all(row["exact_evidence_needed"] for row in rows)
    assert all(row["machine_visible_consequences"] for row in rows)
    assert all(row["artifact_consequences"] for row in rows)
    assert sum(bool(row["closure_gates"]) for row in rows) == 24
    by_owner = {}
    for row in rows:
        by_owner[row["owner"]] = by_owner.get(row["owner"], 0) + 1
    assert by_owner == {"operator": 33, "owner": 3}


def test_all_50_before_tag_gates_are_joined_to_exact_machine_consequences():
    rows = manifest()["before_tag_gate_consequences"]
    assert len(rows) == 50
    assert len({row["id"] for row in rows}) == 50
    assert all(row["unified_row"]["id"] == f"gate:{row['id']}" for row in rows)
    assert all(row["unified_row"]["evidence_required_summary"] for row in rows)
    assert all(row["unified_row"]["consequence_of_deferral_summary"] for row in rows)
    assert all(row["unified_row"]["machine_checks"] for row in rows)
    assert any(row["id"] == "freeze:h4-reading-signed" for row in rows)
    assert any(row["id"] == "freeze:gold-review-bound" for row in rows)
    assert any(row["id"] == "issue-25-amount-type" for row in rows)
    assert any(row["id"] == "issue-32-legal-scope" for row in rows)
    counts = manifest()["overall"]["counts"]
    assert counts["before_tag_rows_joined"] == 50
    assert counts["open_closure_gates_needed_before_tag"] == 50
    assert counts["unified_rows_needed_before_tag_or_in_tag_decision_subset"] == 72


def test_failure_closed_reading_refuses_the_named_fabrications():
    reading = manifest()["failure_closed_reading"]
    assert reading == {
        "absence_is_not_negative_evidence": True,
        "zero_ledger_records_mean_no_committed_acquisition_or_answer": True,
        "unsigned_records_do_not_imply_rejection": True,
        "blocked_readiness_is_not_a_pair_failure": True,
        "mock_or_scripted_rows_are_not_model_or_professional_evidence": True,
        "open_gates_are_not_waived_by_being_indexed": True,
    }
