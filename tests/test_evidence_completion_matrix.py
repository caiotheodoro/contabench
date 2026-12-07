"""The cross-domain evidence-completion matrix is current, conservative and non-evidence."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "evidence_completion_matrix.json"
DOC = ROOT / "docs" / "EVIDENCE_COMPLETION_MATRIX.md"


def module():
    if "evidence_completion_matrix" in sys.modules:
        return sys.modules["evidence_completion_matrix"]
    spec = importlib.util.spec_from_file_location(
        "evidence_completion_matrix", ROOT / "scripts" / "evidence_completion_matrix.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["evidence_completion_matrix"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_committed_outputs_are_what_the_tree_gives():
    mod = module()
    files, manifest = mod.outputs(ROOT)
    assert (ROOT / mod.OUT_REL).read_text(encoding="utf-8") == files[mod.OUT_REL]
    assert (ROOT / mod.DOC_REL).read_text(encoding="utf-8") == files[mod.DOC_REL]
    assert manifest["problems"] == []


def test_the_matrix_is_not_completion_or_production_evidence():
    manifest = json.loads(OUT.read_text(encoding="utf-8"))
    assert manifest["production_evidence"] is False
    assert manifest["overall"]["complete"] is False
    assert manifest["overall"]["n_open_domains"] == 4
    assert manifest["unknown_not_in_tree_blocks_completion"] is True
    assert manifest["no_professional_contacted"] is True
    assert manifest["no_legal_source_fetched"] is True
    assert manifest["no_pair_selected"] is True
    assert manifest["no_key_enrolled"] is True
    assert manifest["nothing_signed"] is True
    assert all(not row["complete"] for row in manifest["domains"])


def test_current_open_states_are_not_recollored():
    manifest = json.loads(OUT.read_text(encoding="utf-8"))
    domains = {row["id"]: row for row in manifest["domains"]}
    professional = domains["professional_review_minimum_blind"]["state_now"]
    assert professional["production_verdict"] == "refused"
    assert professional["production_stage"] == "designed_not_run"
    assert professional["responses_present"] == []
    assert professional["registered_weakness"]["not_professional_evidence"] is True
    legal = domains["legal_l234_sources_and_answers"]["state_now"]
    assert legal["acquisition_records"] == 0
    assert legal["answer_records"] == 0
    assert legal["answer_intake_says_no_answer"] is True
    strict = domains["strict_parsing_unwalked_pairs_and_signoff"]["state_now"]
    assert strict["readiness_state"] == "blocked"
    assert strict["ready_to_execute"] is False
    assert strict["signoff_status"] == "unsigned"
    assert strict["unwalked_signature_gate_pairs"]
    h4 = domains["h4_reading_signoff"]["state_now"]
    assert h4["signoff_status"] == "unsigned"
    assert h4["operator_key_status"] == "not_enrolled"
    assert h4["packet_every_row_is_mock"] is True


def test_scripted_completion_controls_hold_and_are_labelled_as_controls():
    manifest = json.loads(OUT.read_text(encoding="utf-8"))
    controls = manifest["scripted_completion_controls"]
    assert len(controls) == manifest["n_scripted_completion_controls"] >= 12
    assert manifest["n_scripted_completion_controls_held"] == len(controls)
    assert all(row["held"] is True for row in controls)
    positive = [row for row in controls if row["control"] == "none"]
    negative = [row for row in controls if row["control"] != "none"]
    assert len(positive) == 4
    assert all(row["matrix_logic_complete"] is True for row in positive)
    assert all(row["matrix_logic_complete"] is False for row in negative)
    text = json.dumps(manifest, ensure_ascii=False)
    assert "not production evidence" in text
    assert "not evidence of any outside act" in DOC.read_text(encoding="utf-8")


def test_every_blocking_predicate_is_tri_state_and_carries_required_evidence():
    manifest = json.loads(OUT.read_text(encoding="utf-8"))
    for domain in manifest["domains"]:
        assert domain["completion_predicates"]
        for row in domain["completion_predicates"].values():
            assert row["state"] in {"yes", "no", "unknown_not_in_tree"}
            assert row["blocks_completion"] is (row["state"] != "yes")
            assert row["required_evidence"]
            assert row["evidence_now"]


def test_strict_hash_follower_registry_and_operator_runbook_carry_the_matrix():
    strict_text = (ROOT / "data/manifests/strict_json_policy_consequences.json").read_text(
        encoding="utf-8"
    )
    assert "data/manifests/evidence_completion_matrix.json" in strict_text
    assert "data/manifests/evidence_provenance.json" in strict_text
    runbook = json.loads(
        (ROOT / "data/manifests/operator_execution_runbook.json").read_text(encoding="utf-8")
    )
    state = runbook["current_state"]["evidence_completion"]
    assert state["complete"] is False
    assert state["production_evidence"] is False
    assert len(state["open_domains"]) == 4
    assert state["scripted_completion_controls_held"] == state[
        "scripted_completion_controls"
    ]
    assert any(
        row["path"] == "data/manifests/evidence_completion_matrix.json"
        for row in runbook["inputs"]
    )
