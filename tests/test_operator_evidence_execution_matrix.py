"""The consolidated operator/professional evidence execution matrix (DECISIONS.md D267)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "operator_evidence_execution_matrix.json"
DOC = ROOT / "docs" / "OPERATOR_EVIDENCE_EXECUTION_MATRIX.md"


def module():
    if "operator_evidence_execution_matrix" in sys.modules:
        return sys.modules["operator_evidence_execution_matrix"]
    spec = importlib.util.spec_from_file_location(
        "operator_evidence_execution_matrix",
        ROOT / "scripts" / "operator_evidence_execution_matrix.py",
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["operator_evidence_execution_matrix"] = mod
    spec.loader.exec_module(mod)
    return mod


def manifest() -> dict:
    return json.loads(OUT.read_text(encoding="utf-8"))


def tracks() -> dict[str, dict]:
    return {row["id"]: row for row in manifest()["tracks"]}


def test_committed_outputs_are_what_the_tree_gives():
    mod = module()
    files, built = mod.outputs(ROOT)
    assert (ROOT / mod.OUT_REL).read_text(encoding="utf-8") == files[mod.OUT_REL]
    assert (ROOT / mod.DOC_REL).read_text(encoding="utf-8") == files[mod.DOC_REL]
    assert built["problems"] == []


def test_the_matrix_is_an_open_state_index_not_evidence_or_permission():
    doc = manifest()
    assert doc["production_evidence"] is False
    assert doc["decides_nothing"] is True
    assert doc["authorizes_nothing"] is True
    assert doc["no_model_call"] is True
    assert doc["no_test_frozen_item"] is True
    assert doc["no_professional_contacted"] is True
    assert doc["no_legal_source_fetched"] is True
    assert doc["no_key_enrolled"] is True
    assert doc["nothing_signed"] is True
    assert doc["overall"]["complete"] is False
    assert doc["overall"]["open_state_matrix"] is True
    assert doc["overall"]["operator_actions_are_not_permission"] is True
    assert len(doc["inputs"]) >= 20
    assert "operator_execution_runbook" not in doc["inputs"], (
        "the runbook binds this matrix; the matrix must not recursively bind the runbook"
    )
    assert all(len(row["sha256"]) == 64 for row in doc["inputs"].values())
    text = DOC.read_text(encoding="utf-8")
    assert "not permission and not production evidence" in text
    assert "Rehearsal gaps" in text


def test_track_coverage_and_current_counts():
    doc = manifest()
    assert doc["overall"]["track_ids"] == [
        "professional_review_minimum_blind",
        "legal_l234_sources_and_answers",
        "strict_parsing_unwalked_pairs_and_signoff",
        "loss_profile_choices",
        "h4_reading_signoff",
    ]
    counts = doc["overall"]["counts_by_track"]
    assert counts == {
        "professional_review_minimum_blind": {
            "asks": 13,
            "operator_decisions": 10,
            "professional_or_source_evidence": 3,
            "missing_predicates": 5,
        },
        "legal_l234_sources_and_answers": {
            "asks": 70,
            "operator_decisions": 4,
            "professional_or_source_evidence": 66,
            "missing_predicates": 4,
        },
        "strict_parsing_unwalked_pairs_and_signoff": {
            "asks": 6,
            "operator_decisions": 4,
            "professional_or_source_evidence": 0,
            "missing_predicates": 5,
        },
        "loss_profile_choices": {
            "asks": 8,
            "operator_decisions": 7,
            "professional_or_source_evidence": 0,
            "missing_predicates": 1,
        },
        "h4_reading_signoff": {
            "asks": 7,
            "operator_decisions": 5,
            "professional_or_source_evidence": 0,
            "missing_predicates": 5,
        },
    }
    assert doc["overall"]["n_asks"] == 104


def test_every_ask_is_executable_indexed_and_has_no_fabricated_completion():
    for track in tracks().values():
        assert track["executable_packet_index"]
        assert track["consequence_pricing_index"]
        assert track["rehearsal_gaps"]
        for row in track["asks"]:
            assert row["id"]
            assert row["actor"]
            assert row["exact_ask"]
            assert row["state"] in {
                "open_decision",
                "missing_evidence",
                "blocked_by_open_decision",
            }
            assert row["acceptance_criteria"]
            assert all(len(x) > 20 for x in row["acceptance_criteria"])
            assert row["evidence_now"]
            assert row["consequence_pricing"]["artifacts"]
            assert row["rehearsal_gap"]
            assert row["authoritative_packet"]
            assert row["forbidden_substitutes"]
            assert row["not_permission"] is True
            assert "decided" not in row
            assert "signed" not in row or row["state"] == "missing_evidence"


def test_professional_review_exact_asks_match_the_production_path_and_slots():
    rows = tracks()["professional_review_minimum_blind"]["asks"]
    production = json.loads(
        (ROOT / "data/manifests/review_production_path.json").read_text(encoding="utf-8")
    )
    expected = [row["id"] for row in production["operator_decisions_open"]]
    assert [row["id"] for row in rows[: len(expected)]] == expected
    by_id = {row["id"]: row for row in rows}
    assert "professional-blind-response-A" in by_id
    assert "professional-blind-response-B" in by_id
    assert "professional-adjudication-and-report" in by_id
    assert len(expected) == 10
    for slot in ("A", "B"):
        row = by_id[f"professional-blind-response-{slot}"]
        assert row["consequence_pricing"]["archive_sha256"]
        assert row["consequence_pricing"]["response_template_sha256"]
        assert any("unchanged" in x for x in row["acceptance_criteria"])
    weakness = by_id["professional-adjudication-and-report"]["consequence_pricing"][
        "registered_weakness"
    ]
    assert weakness["not_professional_evidence"] is True


def test_legal_rows_cover_only_acquisition_order_targets_and_every_professional_question():
    rows = tracks()["legal_l234_sources_and_answers"]["asks"]
    plan = json.loads(
        (ROOT / "data/legal_archive/acquisition_plan.json").read_text(encoding="utf-8")
    )
    intake = json.loads(
        (ROOT / "data/manifests/reviewer_answer_intake.json").read_text(encoding="utf-8")
    )
    source_rows = [row for row in rows if row["kind"] == "source_evidence"]
    assert [row["target"] for row in source_rows] == plan["acquisition_order"]
    assert len(source_rows) == 8
    assert all(not row["target"].startswith("delegated:") for row in source_rows)
    answer_rows = [row for row in rows if row["kind"] == "professional_answer"]
    assert len(answer_rows) == intake["index"]["n_questions"] == 58
    assert {row["question_id"] for row in answer_rows} == set(intake["index"]["questions"])
    assert all(row["consequence_pricing"]["alternatives_pt"] for row in answer_rows)
    by_id = {row["id"]: row for row in rows}
    assert {"legal-l2", "legal-l3", "legal-l4", "legal-answer-correction-protocol"} <= set(by_id)
    prototype_index = tracks()["legal_l234_sources_and_answers"]["consequence_pricing_index"][0]
    assert prototype_index["prototype_rows"]
    assert len(prototype_index["delegated_act_lines_without_candidate_addresses"]) == 9


def test_strict_loss_and_h4_rows_keep_the_open_decision_boundaries():
    strict = tracks()["strict_parsing_unwalked_pairs_and_signoff"]
    strict_ids = {row["id"] for row in strict["asks"]}
    assert {
        "strict-amount-type",
        "strict-t1-real-envelope",
        "strict-unwalked-pair-selection",
        "strict-harness-composition-migration",
        "strict-runtime-matrix-ruling",
        "strict-four-run-matrix-evidence",
    } == strict_ids
    selection = next(row for row in strict["asks"] if row["id"] == "strict-unwalked-pair-selection")
    assert len(selection["consequence_pricing"]["pair_candidates"]) == 6
    assert all(
        row["selection"]["state"] == "undecided"
        for row in selection["consequence_pricing"]["pair_candidates"]
    )
    matrix = next(row for row in strict["asks"] if row["id"] == "strict-four-run-matrix-evidence")
    assert matrix["consequence_pricing"]["evidence_rules"]["not_run"]

    loss = tracks()["loss_profile_choices"]
    loss_ids = [row["id"] for row in loss["asks"]]
    assert loss_ids[:7] == [
        "loss-risk-adjusted-c-under",
        "loss-selic-interest",
        "loss-self-correction-charge",
        "loss-c-over-friction",
        "loss-principal",
        "loss-h5-lists-risk-adjusted",
        "loss-h5-wording",
    ]
    assert loss_ids[7] == "loss-adoption-follower-rebuild"
    assert loss["missing_evidence_matrix"][0]["state"] == "no"

    h4 = tracks()["h4_reading_signoff"]
    h4_ids = {row["id"] for row in h4["asks"]}
    assert {
        "h4-axis-zero_shot_rule",
        "h4-axis-recalibrated_scope",
        "h4-axis-nev_inclusion",
        "h4-axis-reference_endpoint",
        "h4-confidence-control-disposition",
        "h4-model-selective-prediction-evidence",
        "h4-operator-key-and-attestation",
    } == h4_ids
    attestation = next(row for row in h4["asks"] if row["id"] == "h4-operator-key-and-attestation")
    assert "not_enrolled" in attestation["evidence_now"]
    assert "unsigned" in attestation["evidence_now"]
    assert any("rehearsal key" in x for x in attestation["forbidden_substitutes"])
