"""The structural merge-validation barrier packet (DECISIONS.md D208)."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _script():
    path = ROOT / "scripts" / "merge_validation_structural_barrier.py"
    spec = importlib.util.spec_from_file_location("_merge_validation_structural_barrier", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_committed_packet_and_document_block_are_current() -> None:
    script = _script()
    assert script.problems(ROOT) == []


def test_the_packet_decides_nothing_and_preserves_the_source_states() -> None:
    script = _script()
    packet = json.loads((ROOT / script.OUT_REL).read_text(encoding="utf-8"))
    backfill = json.loads((ROOT / script.BACKFILL_REL).read_text(encoding="utf-8"))
    assert packet["owner_or_operator_question"]["status"] == "open_not_decided"
    assert packet["owner_or_operator_question"]["not_answered_by_this_artifact"] is True
    assert packet["controlled_supplementary_record"]["derived_record_admission_refusals"] == []
    assert packet["controlled_supplementary_record"]["derived_supplementary_record"] == (
        script.controlled_supplementary_record(ROOT, backfill)
    )
    assert packet["source_state"]["summary"] == backfill["summary"]
    assert packet["validation_invariants"]["supplementary_records_are_validation"] is False
    assert (
        packet["validation_invariants"]["red_receipts_may_be_edited_or_retried_into_passes"]
        is False
    )
    assert packet["validation_invariants"]["history_may_be_rewritten"] is False
    assert (
        packet["validation_invariants"]["merge_validation_backfill_collect_in_validate_recipe"]
        is False
    )
    source_rows = {row["commit"]: row for row in backfill["rows"]}
    for row in packet["source_state"]["rows"]:
        source = source_rows[row["commit"]]
        assert row["merge_validation_state"] == source["merge_validation"]["state"]
        assert row["receipt_kind"] == source["merge_validation"]["receipt"].get("kind")
        assert (
            row["structural_exact_green_bar"]
            == source["recursive_generated_follower"][
                "exact_green_validate_is_structurally_unavailable"
            ]
        )


def test_every_planted_control_holds_and_forbidden_promotions_are_refused() -> None:
    script = _script()
    backfill = json.loads((ROOT / script.BACKFILL_REL).read_text(encoding="utf-8"))
    controls = script.control_cases(backfill)
    assert controls
    assert all(row["held"] for row in controls)
    by_id = {row["id"]: row for row in controls}
    for ident in (
        "lane_tip_success_cannot_validate_a_merge",
        "descendant_green_cannot_validate_a_merge",
        "segmented_validate_cannot_be_a_validate_receipt",
        "supplement_cannot_claim_strong_bisectability",
        "supplement_cannot_claim_to_be_make_validate",
        "merge_state_cannot_be_rewritten",
        "failed_exact_receipt_cannot_have_rc_zero",
        "invalid_exact_receipt_cannot_be_claimed_as_valid",
    ):
        assert by_id[ident]["admitted"] is False, ident
        assert by_id[ident]["refusals"], ident
    assert by_id["empty_supplement_is_admitted"]["admitted"] is True
    assert by_id["a_hash_bound_failed_exact_receipt_reference_is_admissible"]["admitted"] is True


def test_the_admission_reader_refuses_hand_edits_not_in_the_planted_cases() -> None:
    script = _script()
    backfill = json.loads((ROOT / script.BACKFILL_REL).read_text(encoding="utf-8"))
    supplement = script.controlled_supplementary_record(ROOT, backfill)

    changed = copy.deepcopy(supplement)
    changed["claims"]["changes_push_gate"] = True
    assert any("changes_push_gate" in p for p in script.admission_problems(changed, backfill))

    changed = copy.deepcopy(supplement)
    changed["rows"][1]["structural_exact_green_bar"] = False
    assert any("structural barrier" in p for p in script.admission_problems(changed, backfill))

    changed = copy.deepcopy(supplement)
    changed["rows"][0]["supplementary_evidence"].append(
        {"kind": "focused_tests", "claimed_as": "exact_merge_head_evidence"}
    )
    assert any("focused_tests" in p for p in script.admission_problems(changed, backfill))


def test_committed_exact_receipts_become_hash_bound_references_not_promotions(tmp_path) -> None:
    script = _script()
    backfill = json.loads((ROOT / script.BACKFILL_REL).read_text(encoding="utf-8"))
    row = backfill["rows"][0]
    receipt_dir = tmp_path / "data" / "integration" / "validate_receipts"
    receipt_dir.mkdir(parents=True)
    receipt = {
        "schema": "contabench.validate_receipt.v1",
        "commit": row["commit"],
        "tree": row["tree"],
        "command": "make validate",
        "rc": 1,
    }
    (receipt_dir / f"{row['commit']}.json").write_text(json.dumps(receipt), encoding="utf-8")

    supplement = script.controlled_supplementary_record(tmp_path, backfill)
    item = supplement["rows"][0]["supplementary_evidence"][0]
    assert item["kind"] == "exact_validate_receipt"
    assert item["outcome"] == "failed"
    assert item["rc"] == 1
    assert len(item["receipt_sha256"]) == 64
    assert item["identity_consistency_problems"] == []
    assert supplement["claims"]["validates_any_merge_head"] is False
    assert script.admission_problems(supplement, backfill) == []

    receipt["rc"] = "1"
    (receipt_dir / f"{row['commit']}.json").write_text(json.dumps(receipt), encoding="utf-8")
    invalid = script.controlled_supplementary_record(tmp_path, backfill)
    item = invalid["rows"][0]["supplementary_evidence"][0]
    assert item["outcome"] == "invalid"
    assert item["claimed_as"] == "invalid_exact_receipt"
    assert "receipt rc is not an integer" in item["identity_consistency_problems"]
    assert script.admission_problems(invalid, backfill) == []


def test_the_heavy_collector_is_not_added_to_validate() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    script = _script()
    recipe = "\n".join(script.validate_recipe(makefile))
    assert "merge-validation-backfill-collect" not in recipe
    assert "merge-validation-structural-barrier-check:" in makefile
    assert "$(MAKE) test" in recipe


def test_push_gate_installation_is_packaged_without_installing_or_deciding() -> None:
    script = _script()
    packet = json.loads((ROOT / script.OUT_REL).read_text(encoding="utf-8"))
    push = packet["push_gate_installation"]
    assert push["decision"]["status"] == "open_not_decided"
    assert push["decision"]["not_answered_by_this_artifact"] is True
    mechanism = push["mechanism"]
    assert mechanism["install_command"] == "make push-gate-install"
    assert mechanism["status_command"] == "make push-gate-status"
    assert mechanism["required_validation_command"] == "make validate"
    assert mechanism["installation_is_machine_local"] is True
    assert mechanism["this_packet_installs_no_hook"] is True
    assert mechanism["a_committed_artifact_cannot_report_the_current_clone_hook_state"] is True
    assert packet["policy_state"]["push_gate_installation"] == {
        "decision": None,
        "decided_by": None,
    }
    assert packet["policy_state"]["merge_chain_validation"] == {
        "decision": None,
        "decided_by": None,
    }
    assert packet["policy_state_problems"] == []
    assert (
        "no hook is installed or inspected by building this packet"
        in packet["non_decisions_and_non_evidence"]
    )


def test_push_gate_rehearsal_rows_are_exactly_committed_planted_controls() -> None:
    script = _script()
    packet = json.loads((ROOT / script.OUT_REL).read_text(encoding="utf-8"))
    controls = json.loads((ROOT / script.CONTROLS_REL).read_text(encoding="utf-8"))
    by_name = {row["name"]: row for row in controls["rows"]}
    rehearsal = packet["push_gate_installation"]["rehearsal"]
    assert rehearsal["source_schema"] == controls["schema"]
    assert rehearsal["missing_required_cases"] == []
    assert rehearsal["all_required_cases_present_and_held"] is True
    assert len(rehearsal["required_cases"]) == len(script.PUSH_GATE_REHEARSAL_CASES)
    for row in rehearsal["required_cases"]:
        committed = by_name[row["name"]]
        assert row["held"] is True
        assert row["expected"] == committed["expected"]
        assert row["got"] == committed["got"]
    assert any("integrator checkout" in item for item in rehearsal["not_evidence_of"])


def test_policy_state_reader_refuses_malformed_or_uncontrolled_decisions() -> None:
    script = _script()
    valid = {
        "schema": "contabench.push_gate_merge_chain_policy_state.v1",
        "push_gate_installation": {"decision": None, "decided_by": None},
        "merge_chain_validation": {"decision": None, "decided_by": None},
    }
    assert script.policy_state_problems(valid) == []

    changed = copy.deepcopy(valid)
    changed["push_gate_installation"]["decided_by"] = "D999"
    assert any("undecided but decided_by" in p for p in script.policy_state_problems(changed))

    changed = copy.deepcopy(valid)
    changed["push_gate_installation"]["decision"] = "hook_not_needed"
    changed["push_gate_installation"]["decided_by"] = "D999"
    assert any(
        "not one of the controlled choices" in p for p in script.policy_state_problems(changed)
    )

    changed = copy.deepcopy(valid)
    changed["merge_chain_validation"]["decision"] = "redesign_decision_scope_for_future_merges"
    changed["merge_chain_validation"]["decided_by"] = "not-an-entry"
    assert any(
        "decided_by is not a decision entry id" in p for p in script.policy_state_problems(changed)
    )

    changed = copy.deepcopy(valid)
    changed["merge_chain_validation"]["decision"] = "redesign_decision_scope_for_future_merges"
    changed["merge_chain_validation"]["decided_by"] = "D999"
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert any(
        "names no dated decision entry" in p
        for p in script.policy_state_problems(changed, decisions)
    )

    without_reversal = "## 2026-12-07 — D999: Example\n\n- **What is added:** x\n"
    assert any(
        "has no reversal clause" in p
        for p in script.policy_state_problems(changed, without_reversal)
    )
    with_reversal = without_reversal + "- **Reversal clause:** reverse it openly.\n"
    assert script.policy_state_problems(changed, with_reversal) == []


def test_merge_chain_policy_choices_are_controlled_and_unchosen() -> None:
    script = _script()
    packet = json.loads((ROOT / script.OUT_REL).read_text(encoding="utf-8"))
    options = packet["merge_chain_policy_options_not_chosen"]
    ids = [row["id"] for row in options]
    assert ids == packet["merge_chain_policy_choices"]
    assert set(ids) == {
        "keep_recursive_representation_and_collect_exact_red_receipts",
        "redesign_decision_scope_for_future_merges",
        "change_future_integration_order_without_changing_validation",
        "combine_decision_scope_and_integration_order_redesign",
    }
    assert all(row["choice_required"] is True for row in options)
    assert all(row["status"].startswith("open_owner") for row in options)
    assert packet["owner_or_operator_question"]["status"] == "open_not_decided"
