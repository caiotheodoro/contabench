"""The operator/professional exact-question and reversal atlas (DECISIONS.md D298)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "operator_evidence_reversal_atlas.json"
DOC = ROOT / "docs" / "OPERATOR_EVIDENCE_REVERSAL_ATLAS.md"


def module():
    if "operator_evidence_reversal_atlas" in sys.modules:
        return sys.modules["operator_evidence_reversal_atlas"]
    spec = importlib.util.spec_from_file_location(
        "operator_evidence_reversal_atlas",
        ROOT / "scripts" / "operator_evidence_reversal_atlas.py",
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["operator_evidence_reversal_atlas"] = mod
    spec.loader.exec_module(mod)
    return mod


def manifest() -> dict:
    return json.loads(OUT.read_text(encoding="utf-8"))


def questions() -> dict[str, dict]:
    return {row["id"]: row for row in manifest()["question_inventory"]}


def reversals() -> dict[str, dict]:
    return {row["id"]: row for row in manifest()["reversal_path_matrix"]}


def test_committed_outputs_are_what_the_tree_gives():
    mod = module()
    files, built = mod.outputs(ROOT)
    assert OUT.read_text(encoding="utf-8") == files[mod.OUT_REL]
    assert DOC.read_text(encoding="utf-8") == files[mod.DOC_REL]
    assert built["problems"] == []


def test_the_atlas_is_a_reader_not_evidence_permission_or_execution():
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
    assert doc["overall"]["open_state_atlas"] is True
    assert len(doc["inputs"]) == 17
    assert all(len(row["sha256"]) == 64 for row in doc["inputs"].values())
    text = DOC.read_text(encoding="utf-8")
    assert "not evidence, permission, an execution order or a decision" in text
    assert "not claims that a person was asked" in text


def test_the_exact_question_inventory_has_the_current_open_shape():
    counts = manifest()["overall"]["counts"]
    assert counts["exact_question_rows"] == 100
    assert counts["by_domain"] == {
        "h4_operator_reading": 5,
        "legal_professional_merit": 12,
        "legal_professional_source": 46,
        "operator_decision_register": 37,
    }
    assert counts["by_answer_state"] == {
        "unanswered_in_committed_ledger": 58,
        "undecided": 37,
        "unsigned": 5,
    }
    assert counts["operator_rows_undecided"] == 37
    assert counts["legal_questions_unanswered_in_committed_ledger"] == 58
    assert counts["h4_rows_unsigned"] == 5
    assert len(questions()) == 100
    assert all(row["exact_question"] for row in questions().values())
    assert all(
        row["artifact_dependencies"] or row["domain"] == "legal_professional_source"
        for row in questions().values()
    )


def test_committed_operator_and_legal_questions_are_exact_and_joined_to_consequences():
    rows = questions()
    review = rows["operator:review-q1"]
    assert (
        review["exact_question"] == "Must each reviewer answer a smallest share of the items blind?"
    )
    assert review["answer_state"] == "undecided"
    assert review["consequence_join"]["endgame_row_present"] is True
    assert review["consequence_join"]["machine_visible_consequences"]
    assert review["consequence_join"]["artifact_consequences"]

    strict = rows["operator:strict-amount-type"]
    assert (
        strict["exact_question"]
        == "may primary_tax_brl be a JSON number, and if it may, may the number carry an exponent"
    )
    assert len(strict["options"]) == 3

    merit = rows["legal-merit:L2-1"]
    assert merit["exact_question"].startswith("A partir de 2027, em uma operação com produto")
    assert merit["answer_in_the_tree"] is False
    assert set(merit["answer_options"]) == {"a", "b", "c", "d", "e"}
    assert merit["answer_consequences"]["c"]["leaves"] == ["tree"]
    assert any(
        dep["artifact"] == "data/planalto_archive/corpus/ec132.htm.xz"
        for dep in merit["artifact_dependencies"]
    )
    assert any(
        dep["kind"] == "reversible_prototype_patch" for dep in merit["artifact_dependencies"]
    )

    source = rows["legal-source:A-l10485-1"]
    assert source["exact_question"].startswith("As linhas abaixo remetem à Lei nº 10.485")
    assert source["target"] == "act:l10485"
    assert source["machine_stated_follows"][0] == "fetch the act (S3)"
    assert source["answer_state"] == "unanswered_in_committed_ledger"


def test_h4_rows_are_generated_choice_prompts_unsigned_and_consequence_bound():
    rows = [row for row in questions().values() if row["domain"] == "h4_operator_reading"]
    assert len(rows) == 5
    assert {row["answer_state"] for row in rows} == {"unsigned"}
    assert all(row["question_is_committed"] is False for row in rows)
    assert all(row["generated_from_committed_choice_surface"] is True for row in rows)
    by_id = {row["id"]: row for row in rows}
    zero = by_id["h4-choice:zero_shot_rule"]
    assert zero["draft_level"] == "as_answered"
    assert zero["options"] == ["as_answered", "chow_unscaled"]
    assert zero["consequences"]["supported_cells_by_level_over_all_scenarios"] == {
        "as_answered": 93,
        "chow_unscaled": 12,
    }
    control = by_id["h4-choice:confidence_control"]
    assert control["options"] == ["accepted_as_a_stated_limit", "refused_by_the_signed_reading"]
    assert control["consequences"]["open_under_the_draft"] is True
    assert control["consequences"]["cells_supported"] == 18
    assert control["consequences"]["cells"] == 36


def test_reversal_surfaces_are_exactly_rehearsals_or_hard_stops_not_evidence():
    counts = manifest()["overall"]["counts"]
    assert counts["reversal_surface_rows"] == 24
    assert counts["reversal_surface_rows_by_domain"] == {
        "h4_reading_signoff": 1,
        "legal_l234_sources_and_answers": 7,
        "professional_review_minimum_blind": 10,
        "strict_parsing_unwalked_pairs_and_signoff": 6,
    }
    rows = reversals()
    professional = [
        row for row in rows.values() if row["domain"] == "professional_review_minimum_blind"
    ]
    assert len(professional) == 10
    assert {row["status"] for row in professional} >= {
        "implemented_as_refusal",
        "hard_stop_no_registered_rollback",
        "hard_stop_limit_of_evidence",
    }
    assert all(row["not_professional_evidence"] is True for row in professional)

    legal = [row for row in rows.values() if row["domain"] == "legal_l234_sources_and_answers"]
    assert len(legal) == 7
    assert all(row["reversed_patch_restores_every_byte"] is True for row in legal)
    assert all(row["not_applied_to_the_tree"] is True for row in legal)
    assert all(row["not_legal_evidence"] is True for row in legal)

    strict_walks = [
        row
        for row in rows.values()
        if row.get("surface_type") == "parser_policy_walk_reversed_in_scratch"
    ]
    assert len(strict_walks) == 5
    assert all(row["n_reversal_steps_failed"] == 0 for row in strict_walks)
    assert all(row["every_byte_as_before"] is True for row in strict_walks)
    walkback = rows["strict-policy-walkback-consequences"]
    assert len(walkback["hash_holder_files"]) == 28
    assert len(walkback["not_restored_by_a_walk_back"]) == 5

    h4 = rows["h4-signoff-withdrawal-rehearsal"]
    assert h4["paths_rehearsed"] == 72
    assert h4["paths_with_a_reversal_surface"] == 36
    assert h4["distinct_reversal_shapes"] == 1
    assert h4["current_signoff_status"] == "unsigned"
    assert h4["committed_signature_to_reverse"] is False
    assert h4["reversal"]["a_withdrawn_signature_fails_the_gate"] is True
    assert h4["reversal"]["the_first_attestation_replayed_on_a_second_signature_is_refused"] is True


def test_dependency_edges_are_machine_checkable_and_every_local_artifact_exists():
    doc = manifest()
    edges = doc["artifact_dependency_edges"]
    counts = doc["overall"]["counts"]
    assert len(edges) == counts["artifact_dependency_edges"] == 523
    assert counts["dependency_artifacts"] == counts["local_dependency_artifacts"] == 85
    assert all(edge["dependent"] and edge["artifact"] and edge["kind"] for edge in edges)
    assert all((ROOT / edge["artifact"]).exists() for edge in edges)
    assert any(
        edge["dependent"] == "operator:review-q1"
        and edge["artifact"] == "data/manifests/review_blind_minimum.json"
        for edge in edges
    )
    assert any(
        edge["dependent"] == "legal-merit:L2-1"
        and edge["artifact"] == "data/legal_prototypes/L2_ipi_only.patch"
        for edge in edges
    )
    assert any(
        edge["dependent"] == "strict-policy-walkback-consequences"
        and edge["artifact"] == "data/manifests/operator_evidence_endgame.json"
        and edge["kind"] == "reversal:hash_holder"
        for edge in edges
    )


def test_status_is_open_not_green():
    mod = module()
    assert mod.status(ROOT) == 2
