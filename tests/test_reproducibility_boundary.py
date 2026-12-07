"""Machine-visible reproducibility boundaries for the RFB receipt and Guard G-b.

These tests never run the live RFB comparison, never run a probe and never build `test_frozen`.
They hold the committed static boundary to exactly what the tree gives, and exercise a file-move
classification on copied receipt-bound sources only.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "_reproducibility_boundary", ROOT / "scripts" / "reproducibility_boundary.py"
)
assert _spec is not None and _spec.loader is not None
rb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rb)


@pytest.fixture(scope="module")
def boundary() -> dict:
    return rb.build_boundary(ROOT)


def test_committed_manifest_and_document_block_are_what_the_tree_gives(boundary: dict) -> None:
    assert (ROOT / rb.MANIFEST_REL).read_text(encoding="utf-8") == rb.render_json(boundary), (
        f"run {rb.MANIFEST_REL}'s generator: scripts/reproducibility_boundary.py --write"
    )
    doc = (ROOT / rb.DOC_REL).read_text(encoding="utf-8")
    assert rb.replace_block(doc, rb.render_generated_block(boundary)) == doc, (
        f"{rb.DOC_REL}: run scripts/reproducibility_boundary.py --write"
    )
    assert rb.problems(ROOT) == []


def test_generation_is_explicitly_not_a_measurement(boundary: dict) -> None:
    generation = boundary["generation"]
    assert generation["deterministic_no_timestamp"] is True
    assert generation["network"] is False
    assert generation["docker"] is False
    assert generation["live_rfb_comparison_run"] is False
    assert generation["leak_probe_run"] is False
    assert generation["test_frozen_items_built"] is False
    assert generation["model_calls"] is False


def test_rfb_boundary_is_file_bound_historical_not_fresh(boundary: dict) -> None:
    rfb = boundary["rfb_guard_g_a"]
    assert rfb["evidence_class"] == "file_bound_historical_live_receipt"
    assert rfb["file_binding"]["matches"] is True
    assert rfb["upstream_pin"]["matches"] is True
    assert rfb["receipt_result"]["mode"] == "live_rfb"
    assert rfb["receipt_result"]["passed"] is True
    assert rfb["negative_control"]["discrepancies"] > 0
    assert rfb["time_freshness"] == {
        "receipt_has_measurement_timestamp": False,
        "state": "unknown_by_design_no_timestamp_in_receipt_schema",
        "fresh_live_comparison_run_by_this_artifact": False,
    }
    assert {row["path"] for row in rfb["bound_files"]} == {
        "src/contabench/schema.py",
        "src/contabench/rules/transition.py",
        "src/contabench/rules/tables.py",
        "src/contabench/validators/rfb_diff_fuzz.py",
    }
    assert "a live comparison run during generation" in rfb["not_evidence_of"][0]


def test_gb_boundary_is_adopted_stale_and_unusable_at_freeze(boundary: dict) -> None:
    gb = boundary["leak_guard_g_b"]
    assert gb["evidence_class"] == "adopted_stale_unusable_at_freeze"
    assert gb["last_access"]["kind"] == "adopted"
    assert gb["last_access"]["authorized_by"] is None
    assert gb["last_access"]["reproduced_since"] is False
    assert gb["freshness"]["state"] == "stale"
    assert gb["freshness"]["staleness"] == "reference_items"
    assert gb["freshness"]["usable_at_freeze"] is False
    assert gb["freshness"]["reasons"] == [
        "reference_items_moved",
        "item_sources_moved",
        "engine_moved",
        "adopted_not_measured",
        "not_reproduced",
    ]
    assert gb["standing_leak_probe_grants"] == []
    assert gb["test_frozen_items_built_by_this_artifact"] is False
    assert gb["moved_since_measured"]["engine"] is True
    assert gb["moved_since_measured"]["probe_sources"] == ["src/contabench/generators/suite.py"]
    assert len(gb["moved_since_measured"]["reference_items"]) == 12


def _copy_rfb_boundary_inputs(tmp_path: Path) -> Path:
    root = tmp_path / "tree"
    for rel in (rb.RFB_RECEIPT_REL, rb.RFB_REPOS_REL):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, root / rel)
    for row in rb.build_boundary(ROOT)["rfb_guard_g_a"]["bound_files"]:
        rel = row["path"]
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, root / rel)
    return root


def test_a_receipt_bound_file_move_is_classified_as_receipt_invalidating(tmp_path: Path) -> None:
    copied = _copy_rfb_boundary_inputs(tmp_path)
    before = rb.rfb_boundary(copied)
    assert before["evidence_class"] == "file_bound_historical_live_receipt"
    target = copied / "src/contabench/rules/transition.py"
    target.write_text(target.read_text(encoding="utf-8") + "\n# boundary test comment\n", "utf-8")
    after = rb.rfb_boundary(copied)
    assert after["file_binding"]["matches"] is False
    assert after["evidence_class"] == "not_a_current_valid_rfb_receipt"
    assert after["usable_as"].startswith("nothing:")
    before_hashes = {row["path"]: row["sha256"] for row in before["bound_files"]}
    after_hashes = {row["path"]: row["sha256"] for row in after["bound_files"]}
    moved = [path for path in before_hashes if before_hashes[path] != after_hashes[path]]
    assert moved == ["src/contabench/rules/transition.py"]


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def test_an_upstream_pin_move_is_classified_as_receipt_invalidating(tmp_path: Path) -> None:
    copied = _copy_rfb_boundary_inputs(tmp_path)
    repos = json.loads((copied / rb.RFB_REPOS_REL).read_text(encoding="utf-8"))
    repos["repos"]["calculadora-rtc-regime-regular"]["commit_sha"] = "0" * 40
    _write_json(copied / rb.RFB_REPOS_REL, repos)
    after = rb.rfb_boundary(copied)
    assert after["upstream_pin"]["matches"] is False
    assert after["evidence_class"] == "not_a_current_valid_rfb_receipt"


def test_a_failing_receipt_verdict_is_not_promoted_by_matching_files(tmp_path: Path) -> None:
    copied = _copy_rfb_boundary_inputs(tmp_path)
    receipt = json.loads((copied / rb.RFB_RECEIPT_REL).read_text(encoding="utf-8"))
    receipt["passed"] = False
    _write_json(copied / rb.RFB_RECEIPT_REL, receipt)
    after = rb.rfb_boundary(copied)
    assert after["file_binding"]["matches"] is True
    assert after["upstream_pin"]["matches"] is True
    assert after["evidence_class"] == "not_a_current_valid_rfb_receipt"


def test_an_uncaught_negative_control_is_receipt_invalidating(tmp_path: Path) -> None:
    copied = _copy_rfb_boundary_inputs(tmp_path)
    receipt = json.loads((copied / rb.RFB_RECEIPT_REL).read_text(encoding="utf-8"))
    receipt["negative_control"]["discrepancies"] = 0
    _write_json(copied / rb.RFB_RECEIPT_REL, receipt)
    after = rb.rfb_boundary(copied)
    assert after["file_binding"]["matches"] is True
    assert after["upstream_pin"]["matches"] is True
    assert after["evidence_class"] == "not_a_current_valid_rfb_receipt"


def test_runbooks_are_exact_boundaries_not_permissions(boundary: dict) -> None:
    rfb_steps = boundary["rfb_guard_g_a"]["operator_runbook"]["steps"]
    gb_steps = boundary["leak_guard_g_b"]["operator_runbook"]["steps"]
    assert [step["step"] for step in rfb_steps] == [str(n) for n in range(1, 9)]
    assert [step["step"] for step in gb_steps] == [str(n) for n in range(1, 9)]
    assert [step["command"] for step in rfb_steps][3:6] == [
        "PORT=18080 scripts/run_rfb_regular.sh",
        "make diff-fuzz-live",
        "docker rm -f cb-rfb-regular",
    ]
    assert [step["command"] for step in gb_steps][3:6] == [
        "make gb-renewal-record-check",
        "make leak-probe-preflight DECISION=D0NN",
        "make leak-probe DECISION=D0NN",
    ]
    rfb_forbidden = boundary["rfb_guard_g_a"]["operator_runbook"]["forbidden_shortcuts"]
    gb_forbidden = boundary["leak_guard_g_b"]["operator_runbook"]["forbidden_shortcuts"]
    assert any("never hand-edited" in step["boundary"] for step in rfb_steps)
    assert any(
        "editing data/manifests/rfb_diff_fuzz_receipt.json by hand" in x for x in rfb_forbidden
    )
    assert any("without a standing entry-named grant" in x for x in gb_forbidden)
    assert any("dev/val_cal overlap" in x for x in gb_forbidden)
    assert gb_steps[5]["writes"] == (
        "data/manifests/leak_probe.json and data/manifests/leak_probe_access.json"
    )
    assert "never an item" in gb_steps[5]["boundary"]


def test_measurement_steps_carry_exact_operator_only_controls(boundary: dict) -> None:
    rfb_steps = boundary["rfb_guard_g_a"]["operator_runbook"]["steps"]
    gb_steps = boundary["leak_guard_g_b"]["operator_runbook"]["steps"]
    rfb_live = rfb_steps[4]["control"]
    assert rfb_live == {
        "sequence_role": "live_measurement",
        "measurement_effect": "live_rfb_comparison_and_receipt_write",
        "permission_required": "operator_refresh_decision",
        "agent_unilateral_execution": "forbidden",
        "writes_committed_measurement_evidence": True,
        "builds_test_frozen": False,
        "requires_standing_test_frozen_grant": False,
        "operator_decision_step": False,
    }
    gb_probe = gb_steps[5]["control"]
    assert gb_probe == {
        "sequence_role": "single_authorized_probe",
        "measurement_effect": "test_frozen_access_probe_and_evidence_write",
        "permission_required": "operator_renewal_record_and_standing_grant",
        "agent_unilateral_execution": "forbidden",
        "writes_committed_measurement_evidence": True,
        "builds_test_frozen": True,
        "requires_standing_test_frozen_grant": True,
        "operator_decision_step": False,
    }
    assert gb_steps[2]["control"]["operator_decision_step"] is True
    assert gb_steps[2]["control"]["agent_unilateral_execution"] == "forbidden"
    assert all(set(step["control"]) == rb.CONTROL_KEYS for step in rfb_steps + gb_steps)


def test_rfb_refresh_packet_is_a_static_operator_only_lifecycle(boundary: dict) -> None:
    packet = boundary["rfb_guard_g_a"]["operator_refresh_packet"]
    assert packet["schema"] == "contabench.rfb_refresh_packet.v1"
    assert packet["status"] == "static_rehearsal_package_not_executed"
    assert packet["generation"] == {
        "executes_no_runbook_command": True,
        "contacts_no_network_or_docker": True,
        "writes_no_measurement_evidence": True,
        "substitutes_for_no_operator_decision": True,
    }
    assert packet["authority"]["end_to_end_refresh_actor"] == "operator_only"
    assert set(packet["provenance_minimum"]) == {
        "before_live_measurement",
        "at_live_measurement",
        "after_live_measurement",
    }
    failure_artifact = packet["failure_artifact_convention"]
    assert failure_artifact["path_pattern"] == (
        "data/manifests/rfb_refresh_failures/<operator-attempt-label>.receipt.json"
    )
    assert failure_artifact["required_content"].startswith("the byte-for-byte receipt bytes")
    assert (
        "does not prove whether endpoint failure happened before or after vector comparisons"
        in (failure_artifact["does_not_license"])
    )
    outcome_ids = {row["id"] for row in packet["outcome_classes"]}
    assert outcome_ids == rb.RFB_OUTCOME_IDS
    by_id = {row["id"]: row for row in packet["outcome_classes"]}
    assert by_id["live_interrupted_before_receipt_write"]["measurement_status"] == (
        "incomplete_not_a_measurement"
    )
    assert (
        "never rolled back into a passing receipt"
        in (by_id["live_completed_measurement_failure"]["rollback"])
    )
    assert "no same-input rollback" in by_id["live_operational_failure_written"]["rollback"]
    assert set(packet["copied_input_rehearsal"]["cases"]) == rb.RFB_REHEARSED_INVALIDATION_IDS
    assert packet["copied_input_rehearsal"]["executed_by_this_artifact"] is False
    for step in boundary["rfb_guard_g_a"]["operator_runbook"]["steps"]:
        assert rb.RFB_RUNTIME_KEYS <= set(step)
        assert step["provenance_capture"]
        assert step["failure_capture"]
        assert step["rollback"]
    live_step = boundary["rfb_guard_g_a"]["operator_runbook"]["steps"][4]
    assert "the receipt SHA-256 immediately before the command" in live_step["provenance_capture"]
    assert "shell exit status" in " ".join(live_step["provenance_capture"])
    assert "backfilling and is forbidden" in live_step["rollback"]


def test_rfb_attempt_classifier_rehearsal_is_in_memory_and_exact() -> None:
    rehearsal = rb.rehearse_rfb_attempt_classifier()
    assert rehearsal["not_measurement_evidence"] is True
    assert rehearsal["all_held"] is True
    rows = {row["case"]: row for row in rehearsal["rows"]}
    assert rows["interrupted_before_write"]["got"] == "live_interrupted_before_receipt_write"
    assert rows["failed_before_write"]["got"] == "live_failed_before_receipt_write"
    assert rows["operational_error_written"]["got"] == "live_operational_failure_written"
    assert "no same-input rollback" in rows["operational_error_written"]["rollback_boundary"]
    assert rows["measured_failure_written"]["got"] == "live_completed_measurement_failure"
    assert rows["pass_written"]["got"] == "live_completed_pass"
    assert rows["hash_moved_receipt_missing"]["got"] == "capture_inconsistent_or_incomplete"


def test_static_control_validation_passes_on_this_tree(boundary: dict) -> None:
    validation = boundary["static_control_validation"]
    assert validation["schema"] == rb.CONTROL_VALIDATION_SCHEMA
    assert validation["all_passed"] is True
    assert "does not execute, authorize, refresh or validate" in validation["reading"]
    assert [check["id"] for check in validation["checks"]] == [
        "runbook_steps_have_exact_control_metadata",
        "rfb_exactly_one_live_receipt_step",
        "rfb_live_step_is_operator_controlled",
        "rfb_runbook_has_no_probe_or_frozen_step",
        "rfb_steps_carry_provenance_failure_rollback",
        "rfb_refresh_packet_is_static_not_measurement",
        "rfb_refresh_provenance_covers_before_at_after_live",
        "rfb_failure_artifact_convention_is_exact",
        "rfb_failure_classes_cover_the_refresh_lifecycle",
        "rfb_attempt_classifier_rehearsal_holds",
        "rfb_invalidation_rehearsal_covers_static_classes",
        "rfb_rollback_forbids_passing_receipt_backfill",
        "gb_exactly_one_probe_step",
        "gb_probe_step_is_grant_and_operator_controlled",
        "gb_operator_decision_precedes_probe",
        "gb_runbook_has_no_live_rfb_step",
        "validate_excludes_live_rfb",
        "validate_excludes_test_frozen_probe",
        "probe_target_requires_decision",
        "static_boundary_targets_are_separate",
        "no_composite_rfb_refresh_target",
        "no_composite_probe_renewal_target",
        "script_has_no_measurement_execution_path",
        "boundary_writes_are_allowlisted",
    ]
    assert all(check["passed"] is True for check in validation["checks"])


def _static_control_root(tmp_path: Path, makefile_text: str) -> Path:
    root = tmp_path / "tree"
    (root / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts" / "reproducibility_boundary.py", root / "scripts")
    (root / "Makefile").write_text(makefile_text, encoding="utf-8")
    return root


def _control(validation: dict, check_id: str) -> dict:
    return next(check for check in validation["checks"] if check["id"] == check_id)


def test_static_validation_refuses_a_composite_rfb_refresh_target(
    tmp_path: Path, boundary: dict
) -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8") + (
        "\nrfb-refresh-automation:\n"
        "\tPORT=18080 scripts/run_rfb_regular.sh && make diff-fuzz-live\n"
    )
    root = _static_control_root(tmp_path, makefile)
    validation = rb.validate_static_controls(root, boundary)
    check = _control(validation, "no_composite_rfb_refresh_target")
    assert check["passed"] is False
    assert "run_rfb_regular.sh" in check["detail"]
    assert validation["all_passed"] is False


def test_static_validation_refuses_a_composite_probe_renewal_target(
    tmp_path: Path, boundary: dict
) -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8") + (
        "\nprobe-renewal-automation:\n"
        "\tmake leak-probe-preflight DECISION=D0NN && make leak-probe DECISION=D0NN\n"
    )
    root = _static_control_root(tmp_path, makefile)
    validation = rb.validate_static_controls(root, boundary)
    check = _control(validation, "no_composite_probe_renewal_target")
    assert check["passed"] is False
    assert "leak-probe-preflight" in check["detail"]
    assert validation["all_passed"] is False


@pytest.mark.parametrize(
    "extra,check_id,target_name",
    [
        (
            "\nrfb-refresh-automation:\n"
            "\tPORT=18080 scripts/run_rfb_regular.sh\n"
            "\tmake diff-fuzz-live\n",
            "no_composite_rfb_refresh_target",
            "rfb-refresh-automation",
        ),
        (
            "\nrfb-refresh-automation: run-rfb-regular diff-fuzz-live\n"
            "\t@true\n"
            "\nrun-rfb-regular:\n"
            "\tPORT=18080 scripts/run_rfb_regular.sh\n",
            "no_composite_rfb_refresh_target",
            "rfb-refresh-automation",
        ),
        (
            "\nprobe-renewal-automation:\n"
            "\tmake leak-probe-preflight DECISION=D0NN\n"
            "\tmake leak-probe DECISION=D0NN\n",
            "no_composite_probe_renewal_target",
            "probe-renewal-automation",
        ),
        (
            "\nprobe-renewal-automation: leak-probe-preflight leak-probe\n\t@true\n",
            "no_composite_probe_renewal_target",
            "probe-renewal-automation",
        ),
    ],
)
def test_static_validation_refuses_composites_across_lines_or_dependencies(
    tmp_path: Path, boundary: dict, extra: str, check_id: str, target_name: str
) -> None:
    """A chain does not become operator-controlled by splitting it across recipe lines."""
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8") + extra
    root = _static_control_root(tmp_path, makefile)
    validation = rb.validate_static_controls(root, boundary)
    check = _control(validation, check_id)
    assert check["passed"] is False
    assert target_name in check["detail"]
    assert validation["all_passed"] is False


def test_static_validation_still_allows_the_separate_canonical_targets(boundary: dict) -> None:
    entries = rb._target_entries((ROOT / "Makefile").read_text(encoding="utf-8"))
    assert "leak-probe" in entries and "leak-probe-preflight" in entries
    assert "diff-fuzz-live" in entries
    probe_text = "\n".join([entries["leak-probe"]["deps"], *entries["leak-probe"]["recipe"]])
    assert rb._probe_invocation(probe_text) or "run leak-probe" in probe_text
    assert "leak-probe-preflight" not in probe_text


def test_make_variable_indirection_is_a_disclosed_scan_limit_not_detected(
    tmp_path: Path, boundary: dict
) -> None:
    """The hostile case is written down as a limit, not mistaken for a proof of absence."""
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8") + (
        "\nPROBE_GOAL = leak-probe\n"
        "probe-renewal-automation:\n"
        "\tmake leak-probe-preflight DECISION=D0NN\n"
        "\tmake $(PROBE_GOAL) DECISION=D0NN\n"
    )
    root = _static_control_root(tmp_path, makefile)
    validation = rb.validate_static_controls(root, boundary)
    check = _control(validation, "no_composite_probe_renewal_target")
    assert check["passed"] is True
    assert any(
        "variables, included files and shell indirection" in rule
        for rule in boundary["combined_rules"]
    )


def test_static_validation_refuses_an_unguarded_probe_target(
    tmp_path: Path, boundary: dict
) -> None:
    makefile = (
        (ROOT / "Makefile")
        .read_text(encoding="utf-8")
        .replace('[ -z "$(DECISION)" ]', '[ -n "$(DECISION)" ]', 1)
    )
    root = _static_control_root(tmp_path, makefile)
    validation = rb.validate_static_controls(root, boundary)
    check = _control(validation, "probe_target_requires_decision")
    assert check["passed"] is False
    assert validation["all_passed"] is False


def test_the_script_has_no_measurement_or_network_execution_path() -> None:
    source = (ROOT / "scripts" / "reproducibility_boundary.py").read_text(encoding="utf-8")
    assert "import subprocess" not in source
    assert "urlopen(" not in source
    assert "run_authorized_probe(" not in source
    assert "generate_full_split(" not in source
    assert "run_diff_fuzz(" not in source
    assert "probe_session(" not in source


def test_document_states_the_hard_boundaries() -> None:
    doc = (ROOT / rb.DOC_REL).read_text(encoding="utf-8")
    normalized = " ".join(doc.split())
    for needle in (
        "not new evidence",
        "file-bound",
        "freshly measured",
        "never edit that file by hand",
        "An agent must never write that grant",
        "staleness does not license an agent",
        "does not close issue 22",
        "no same-input rollback",
        "classify_rfb_attempt",
        "capture defect, not evidence",
    ):
        assert needle in normalized
    generated = doc[doc.index(rb.BEGIN) : doc.index(rb.END) + len(rb.END)]
    assert "live comparison run by this artifact | no" in generated
    assert "test_frozen items built by this artifact | no" in generated


def test_document_probe_runbook_has_the_machine_sequence_in_the_same_order() -> None:
    doc = (ROOT / rb.DOC_REL).read_text(encoding="utf-8")
    section = doc[doc.index("### Exact operator runbook for the one probe") :]
    headings = [
        "1. Finish planned generator/engine work",
        "2. Refresh the renewal design",
        "3. The operator, not an agent, records",
        "4. Check the operator record:",
        "5. Preflight the one authorized probe",
        "6. Run the probe exactly once",
        "7. Commit the evidence and access ledger",
        "8. Rebuild this boundary and inspect",
    ]
    positions = [section.index(heading) for heading in headings]
    assert positions == sorted(positions)
    assert "   make gb-renewal-record-check\n   ```" in section
    assert (
        "PYTHONPATH=src .venv/bin/python scripts/reproducibility_boundary.py --write && "
        "make leak-probe-check && make freeze-check"
    ) in section
    rfb_section = doc[doc.index("### Exact operator runbook for a receipt refresh") :]
    assert (
        "git diff --check && git status --short && git diff -- "
        "data/manifests/rfb_diff_fuzz_receipt.json data/manifests/rfb_repos_manifest.json"
    ) in rfb_section
