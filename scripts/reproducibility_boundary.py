#!/usr/bin/env python3
"""Machine-visible freshness and evidence boundaries for Guards G-a and G-b.

The two boundaries are easy to blur:

- the RFB receipt can be correctly bound to the bytes of this tree while remaining the record
  of one historical live comparison, not a comparison run now;
- the Guard G-b counts can be well-formed recorded evidence while remaining adopted,
  unreproduced, stale and unusable at the freeze.

This script reads those states and writes `data/manifests/reproducibility_boundary.json` plus
the generated block of `docs/REPRODUCIBILITY_BOUNDARY.md`. It is static evidence accounting:
it starts no calculator, uses no network or Docker, runs no probe, builds no `test_frozen`
item and calls no model. The RFB receipt file itself is never edited except by the live fuzz
command named in the operator runbook; the leak-probe evidence and ledger are never edited
except by the authorized probe.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contabench import frozen  # noqa: E402
from contabench.audit import leak_protocol as lp  # noqa: E402
from contabench.audit.provenance import sha256_bytes  # noqa: E402
from contabench.validators.rfb_diff_fuzz import ENGINE_FILES  # noqa: E402

MANIFEST_REL = "data/manifests/reproducibility_boundary.json"
DOC_REL = "docs/REPRODUCIBILITY_BOUNDARY.md"
BEGIN = "<!-- BEGIN GENERATED: reproducibility-boundary -->"
END = "<!-- END GENERATED: reproducibility-boundary -->"
RFB_RECEIPT_REL = "data/manifests/rfb_diff_fuzz_receipt.json"
RFB_REPOS_REL = "data/manifests/rfb_repos_manifest.json"
SCHEMA = "contabench.reproducibility_boundary.v1"


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def render_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def load_json(root: Path, rel: str) -> dict[str, Any]:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def rfb_engine_fingerprint_at(root: Path) -> str:
    """The digest of `validators.rfb_diff_fuzz.engine_fingerprint`, parameterized by root."""
    digest = hashlib.sha256()
    for rel in ENGINE_FILES:
        digest.update(rel.encode("utf-8"))
        digest.update((root / "src" / "contabench" / rel).read_bytes())
    return digest.hexdigest()


def _step_control(
    *,
    sequence_role: str,
    measurement_effect: str,
    permission_required: str,
    agent_unilateral_execution: str,
    writes_committed_measurement_evidence: bool = False,
    builds_test_frozen: bool = False,
    requires_standing_test_frozen_grant: bool = False,
    operator_decision_step: bool = False,
) -> dict[str, Any]:
    """Machine-readable authority metadata for one runbook step.

    `agent_unilateral_execution == "allowed_static_check"` means only that the isolated step cannot
    create measurement evidence or a `test_frozen` access. It does not make an end-to-end evidence
    refresh agent-authorized; that authority remains with the operator trigger named by the runbook.
    """
    return {
        "sequence_role": sequence_role,
        "measurement_effect": measurement_effect,
        "permission_required": permission_required,
        "agent_unilateral_execution": agent_unilateral_execution,
        "writes_committed_measurement_evidence": writes_committed_measurement_evidence,
        "builds_test_frozen": builds_test_frozen,
        "requires_standing_test_frozen_grant": requires_standing_test_frozen_grant,
        "operator_decision_step": operator_decision_step,
    }


def _with_controls(
    steps: list[dict[str, str]], controls: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    if sorted(controls, key=int) != [str(n) for n in range(1, len(steps) + 1)]:
        raise ValueError("runbook control metadata does not cover every step exactly once")
    return [{**step, "control": controls[step["step"]]} for step in steps]


def _rfb_controls() -> dict[str, dict[str, Any]]:
    def control(step: str, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        return step, _step_control(**kwargs)

    return dict(
        [
            control(
                "1",
                sequence_role="static_boundary_check",
                measurement_effect="none",
                permission_required="none_static_check",
                agent_unilateral_execution="allowed_static_check",
            ),
            control(
                "2",
                sequence_role="external_clone_preparation",
                measurement_effect="external_environment_only",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "3",
                sequence_role="pinned_commit_checkout",
                measurement_effect="external_environment_only",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "4",
                sequence_role="calculator_start",
                measurement_effect="external_service_start_no_comparison",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "5",
                sequence_role="live_measurement",
                measurement_effect="live_rfb_comparison_and_receipt_write",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
                writes_committed_measurement_evidence=True,
            ),
            control(
                "6",
                sequence_role="service_cleanup",
                measurement_effect="external_environment_only",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "7",
                sequence_role="dependent_generated_records",
                measurement_effect="none",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "8",
                sequence_role="inspect_and_commit",
                measurement_effect="none",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
        ]
    )


def _gb_controls() -> dict[str, dict[str, Any]]:
    def control(step: str, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        return step, _step_control(**kwargs)

    return dict(
        [
            control(
                "1",
                sequence_role="ordinary_manifest_preparation",
                measurement_effect="none",
                permission_required="none_public_split_generation",
                agent_unilateral_execution="allowed_static_check",
            ),
            control(
                "2",
                sequence_role="renewal_design_refresh",
                measurement_effect="none",
                permission_required="none_public_split_generation",
                agent_unilateral_execution="allowed_static_check",
            ),
            control(
                "3",
                sequence_role="operator_decision_and_grant_composition",
                measurement_effect="none",
                permission_required="operator_renewal_decision",
                agent_unilateral_execution="forbidden",
                operator_decision_step=True,
            ),
            control(
                "4",
                sequence_role="operator_record_static_check",
                measurement_effect="none",
                permission_required="none_static_check",
                agent_unilateral_execution="allowed_static_check",
            ),
            control(
                "5",
                sequence_role="probe_preflight_without_access",
                measurement_effect="none",
                permission_required="none_static_check",
                agent_unilateral_execution="allowed_static_check",
            ),
            control(
                "6",
                sequence_role="single_authorized_probe",
                measurement_effect="test_frozen_access_probe_and_evidence_write",
                permission_required="operator_renewal_record_and_standing_grant",
                agent_unilateral_execution="forbidden",
                writes_committed_measurement_evidence=True,
                builds_test_frozen=True,
                requires_standing_test_frozen_grant=True,
            ),
            control(
                "7",
                sequence_role="evidence_commit_and_measured_record",
                measurement_effect="none",
                permission_required="operator_renewal_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "8",
                sequence_role="post_measurement_static_checks",
                measurement_effect="none",
                permission_required="none_static_check",
                agent_unilateral_execution="allowed_static_check",
            ),
        ]
    )


def _rfb_step_runtime() -> dict[str, dict[str, Any]]:
    """Provenance, failure-capture and rollback requirements attached to each runbook step.

    These fields are instructions for a future operator-run attempt. Generating the boundary
    captures none of the runtime values and rehearses no command.
    """

    def row(provenance: list[str], failure_capture: str, rollback: str) -> dict[str, Any]:
        return {
            "provenance_capture": provenance,
            "failure_capture": failure_capture,
            "rollback": rollback,
        }

    return {
        "1": row(
            [
                "the operator's reason or decision reference for spending a live comparison",
                "the static checker output that justified or refused continuation",
            ],
            "A static refusal is not an RFB measurement failure; preserve it as the stop reason.",
            "Nothing has been prepared and no tracked measurement file may be touched.",
        ),
        "2": row(
            [
                "the clone origin URL and whether the clone was created or reused",
                "the external clone path and its pre-step HEAD when reused",
            ],
            "Preserve the clone or fetch error verbatim in the operator log; it is preparation failure, not disagreement evidence.",
            "Repair or remove only the external clone; tracked manifests and the receipt stay byte-identical.",
        ),
        "3": row(
            [
                "the expected pinned commit",
                "the external clone HEAD after checkout",
                "the external clone dirty status after checkout",
            ],
            "Preserve the checkout error or HEAD mismatch; a missing pinned object never licenses moving the manifest pin to what is present.",
            "Fetch the pinned object or replace the external clone; do not edit the tracked pin or receipt.",
        ),
        "4": row(
            [
                "the start command's exit status",
                "the container name, id when present, and final status",
                "the readiness result and the external build/database paths used",
            ],
            "Preserve the build, Docker or readiness error and any container log the operator can capture before cleanup.",
            "Stop or remove the container if it exists; because no comparison has started, the receipt remains untouched.",
        ),
        "5": row(
            [
                "the receipt SHA-256 immediately before the command",
                "the command's shell exit status",
                "the receipt SHA-256 immediately after the process ends",
                "the resulting receipt's passed, error, n_compared, negative_control, seed and vector_stream_sha256 fields when present",
                "the operator-log path, start time and end time of the attempt",
            ],
            (
                "Preserve stdout/stderr capture, the shell exit status and the exact resulting receipt bytes. "
                "Classify an interrupted pre-write attempt, an operational failure, a measured disagreement "
                "and a negative-control failure separately before deciding what may be committed or rolled back."
            ),
            (
                "There is no rollback to a passing receipt after a completed measurement. An interrupted attempt "
                "that never wrote the receipt is incomplete evidence and leaves the prior bytes untouched; "
                "restoring bytes after any completed comparison or negative-control outcome is backfilling and is forbidden."
            ),
        ),
        "6": row(
            [
                "the cleanup command's exit status",
                "whether the named container is absent afterwards",
            ],
            "Preserve the Docker error; cleanup failure does not change the measurement outcome either way.",
            "Repeat or repair cleanup only; never use a cleanup failure as a reason to discard or rewrite the receipt.",
        ),
        "7": row(
            [
                "the regeneration commands' exit statuses",
                "the before/after SHA-256 of each regenerated manifest the operator inspects",
            ],
            "Preserve the first failing generated target or byte mismatch exactly rather than hand-editing a follower into equality.",
            "Inspect and repair the input or generator; never force byte equality by editing the receipt or a generated follower by hand.",
        ),
        "8": row(
            [
                "the final git status and diff file list",
                "the dated decision entry id that records the attempt",
                "the exact validation receipt, or the explicit statement that validation was interrupted or not run",
            ],
            "Preserve the exact inspection or validation failure; a completed non-zero validation is red evidence and an interrupted one is incomplete evidence.",
            (
                "Before the live step, abandoning preparation touches no tracked evidence. After the live step, "
                "rollback is a disclosed operator decision about operational artifacts only; it never erases or replaces a completed measurement outcome."
            ),
        ),
    }


def _rfb_refresh_packet() -> dict[str, Any]:
    """Static rehearsal package for the operator-only RFB refresh lifecycle.

    The package is generated without executing any of its cases. Its outcome classes are the
    classification rules an operator must apply to runtime provenance; they are not evidence that
    any such runtime outcome occurred.
    """
    return {
        "schema": "contabench.rfb_refresh_packet.v1",
        "status": "static_rehearsal_package_not_executed",
        "generation": {
            "executes_no_runbook_command": True,
            "contacts_no_network_or_docker": True,
            "writes_no_measurement_evidence": True,
            "substitutes_for_no_operator_decision": True,
        },
        "authority": {
            "end_to_end_refresh_actor": "operator_only",
            "agent_role": (
                "static inspection, copied-input invalidation tests and honest reporting only; "
                "never clone, build, start, measure, cleanup, rewrite or rollback as a refresh"
            ),
            "decision_capture": (
                "the operator's reason or decision reference is required before the live step, "
                "and the dated decision entry committed with the result must state the outcome class"
            ),
        },
        "failure_artifact_convention": {
            "path_pattern": "data/manifests/rfb_refresh_failures/<operator-attempt-label>.receipt.json",
            "required_when": (
                "a failing receipt produced by the live command would be overwritten, removed or followed "
                "by another live run on changed inputs"
            ),
            "required_content": (
                "the byte-for-byte receipt bytes as the live command left them; never a corrected, "
                "summarized or hand-written reconstruction"
            ),
            "decision_entry_must_carry": [
                "the outcome class",
                "the shell exit status",
                "the before and after receipt SHA-256 values",
                "whether any vector comparison or negative-control outcome exists",
                "the reason the failing bytes were committed, preserved or overwritten on changed inputs",
            ],
            "does_not_license": (
                "same-input rollback to a prior passing receipt after a write: the current error-receipt "
                "schema does not prove whether endpoint failure happened before or after vector comparisons"
            ),
        },
        "provenance_minimum": {
            "before_live_measurement": [
                "local HEAD commit and worktree status",
                "receipt SHA-256 before the live command",
                "RFB clone origin URL, expected pin, actual HEAD and dirty status",
                "operator reason or decision reference",
                "start time, machine-local operator-log path and command exit statuses",
            ],
            "at_live_measurement": [
                "shell exit status of make diff-fuzz-live",
                "receipt SHA-256 after the process ends",
                "receipt passed, error, n_compared, discrepancies and negative_control fields when present",
                "RFB commit and database version recorded inside the receipt when present",
                "interruption marker when the process did not complete",
            ],
            "after_live_measurement": [
                "cleanup exit status and container absence",
                "regeneration exit statuses and inspected generated hashes",
                "final git status and diff file list",
                "dated decision entry id and exact validation or non-validation statement",
            ],
        },
        "outcome_classes": [
            {
                "id": "static_refusal_or_operator_stop_before_preparation",
                "measurement_status": "no_attempt",
                "receipt_hash_expectation": "unchanged",
                "failure_capture": "static output and stop reason",
                "rollback": "none: no external service or tracked evidence was touched",
            },
            {
                "id": "clone_or_pin_preparation_failure",
                "measurement_status": "no_attempt",
                "receipt_hash_expectation": "unchanged",
                "failure_capture": "clone, fetch, checkout, HEAD or dirty-status error",
                "rollback": "repair or remove only the external clone; never move the tracked pin to fit it",
            },
            {
                "id": "service_start_failure_before_measurement",
                "measurement_status": "no_attempt",
                "receipt_hash_expectation": "unchanged",
                "failure_capture": "build, Docker, readiness or container-log error",
                "rollback": "stop or remove the container if present; the historical receipt remains untouched",
            },
            {
                "id": "live_interrupted_before_receipt_write",
                "measurement_status": "incomplete_not_a_measurement",
                "receipt_hash_expectation": "unchanged",
                "failure_capture": "shell status, interruption marker and absence of a receipt-hash move",
                "rollback": (
                    "the prior committed receipt bytes are already the bytes present; do not call the "
                    "attempt a run, and do not retry merely to seek a preferred outcome"
                ),
            },
            {
                "id": "live_failed_before_receipt_write",
                "measurement_status": "operational_failure_before_receipt_write_not_agreement_evidence",
                "receipt_hash_expectation": "unchanged",
                "failure_capture": "shell status, stderr/stdout capture and unchanged receipt hash",
                "rollback": (
                    "none to measurement bytes because they never moved; disclose the failed attempt and "
                    "do not retry automatically or merely to seek a preferred outcome"
                ),
            },
            {
                "id": "live_operational_failure_written",
                "measurement_status": "completed_operational_failure_not_agreement_evidence",
                "receipt_hash_expectation": "changed_to_a_failing_receipt",
                "failure_capture": "exact failing receipt bytes, shell status and error field",
                "rollback": (
                    "no same-input rollback to prior passing bytes: the error receipt does not prove whether "
                    "the endpoint failed before or after vector comparisons. Preserve the exact failing bytes "
                    "under data/manifests/rfb_refresh_failures/ before any later overwrite, then either commit "
                    "the failing state or measure changed inputs under a disclosed decision"
                ),
            },
            {
                "id": "live_completed_measurement_failure",
                "measurement_status": "completed_measurement_failure",
                "receipt_hash_expectation": "changed_to_a_failing_receipt",
                "failure_capture": "exact failing receipt bytes, discrepancy or negative-control fields and shell status",
                "rollback": "none: a completed disagreement or negative-control failure is evidence and is never rolled back into a passing receipt",
            },
            {
                "id": "live_completed_pass",
                "measurement_status": "completed_measurement_pass",
                "receipt_hash_expectation": "changed_to_a_passing_receipt",
                "failure_capture": "not applicable; provenance and receipt are still captured",
                "rollback": "none as evidence; any later source or pin move invalidates it forward rather than rewriting it",
            },
            {
                "id": "post_measurement_regeneration_or_validation_failure",
                "measurement_status": "measurement_already_decided_by_receipt",
                "receipt_hash_expectation": "whatever the completed live step wrote",
                "failure_capture": "first failing generated target, validation receipt or interruption state",
                "rollback": "repair generated followers or record red/incomplete validation; never edit measurement evidence to make the follow-on state look clean",
            },
            {
                "id": "capture_inconsistent_or_incomplete",
                "measurement_status": "capture_defect_not_evidence",
                "receipt_hash_expectation": "inconsistent with the recorded process state, or the receipt cannot be read",
                "failure_capture": "every hash, shell status, log and byte artifact that does exist, plus the missing field named as missing",
                "rollback": "no automatic rollback: inconsistent capture is an operator incident to disclose and repair, not evidence to erase",
            },
        ],
        "invalidation_classes": [
            {
                "id": "receipt_bound_file_move",
                "trigger": "one of the four engine files no longer hashes into the receipt fingerprint",
                "effect": "the receipt is not current valid evidence for the tree",
                "copied_input_rehearsal": "append a comment in a copied receipt-bound source and observe the class change",
            },
            {
                "id": "upstream_pin_mismatch",
                "trigger": "the pinned calculator commit in the repository manifest is not the receipt commit",
                "effect": "the receipt is not evidence for the pin now in force",
                "copied_input_rehearsal": "change the copied pin manifest and observe the class change",
            },
            {
                "id": "verdict_not_passing",
                "trigger": "the receipt mode, passed flag or discrepancy count is not the registered passing shape",
                "effect": "the file is a failing or non-receipt record, not current valid Guard G-a evidence",
                "copied_input_rehearsal": "set passed false in a copied receipt and observe the class change",
            },
            {
                "id": "negative_control_not_caught",
                "trigger": "the negative control records zero discrepancies or is absent",
                "effect": "the live comparison has no demonstrated ability to catch the planted rounding defect",
                "copied_input_rehearsal": "set the copied negative-control discrepancy count to zero and observe the class change",
            },
            {
                "id": "time_or_upstream_movement_unknown",
                "trigger": "time passes or upstream may move while the pinned receipt still matches local files",
                "effect": "no invalidation by itself and no freshness either; the state remains file-bound historical evidence",
                "copied_input_rehearsal": "not executable as a file mutation; represented only as a boundary rule",
            },
        ],
        "rollback_rules": [
            "rollback before the live step removes or repairs external preparation only and writes no tracked measurement file",
            "an interrupted pre-write live attempt is incomplete evidence, not a failed measurement and not a pass",
            "an operational failure written over the receipt has no same-input rollback to prior passing bytes because the current error schema cannot prove whether any vector comparison occurred; preserve the exact failure bytes under data/manifests/rfb_refresh_failures/ before any later overwrite",
            "a completed comparison or negative-control outcome is never rolled back into a passing receipt",
            "cleanup, regeneration or validation failure never licenses editing the receipt or a generated follower by hand",
        ],
        "attempt_classifier": {
            "function": "scripts/reproducibility_boundary.py::classify_rfb_attempt",
            "input_required": [
                "process_completed",
                "receipt_hash_before",
                "receipt_hash_after",
                "receipt object when the hash moved",
            ],
            "in_memory_rehearsal": (
                "static validation applies the function to fixed synthetic outcome rows; "
                "the rows are not measurements and no command is run"
            ),
            "conservative_rule": (
                "after a receipt-hash move, an error receipt without comparison fields is still "
                "not rolled back on the same input because the schema cannot prove when the endpoint failed"
            ),
        },
        "copied_input_rehearsal": {
            "executed_by_this_artifact": False,
            "exercised_by": "tests/test_reproducibility_boundary.py on copies under pytest temporary directories",
            "cases": [
                "receipt_bound_file_move",
                "upstream_pin_mismatch",
                "verdict_not_passing",
                "negative_control_not_caught",
            ],
            "proves": "the static classifier notices those exact invalidating moves in copied inputs",
            "does_not_prove": "that a live comparison ran, would pass, or may be executed by an agent",
        },
    }


def classify_rfb_attempt(
    *,
    process_completed: bool,
    receipt_hash_before: str | None,
    receipt_hash_after: str | None,
    receipt: dict[str, Any] | None,
) -> dict[str, str]:
    """Classify one already-captured live-step outcome without rerunning or repairing it.

    This function consumes only provenance values supplied by the operator transcript. It never
    inspects whether a live command *should* have been run and never executes one. Its conservative
    rule is deliberate: once the receipt hash moved, the current error schema cannot prove that an
    endpoint failure happened before the first vector comparison, so there is no same-input rollback.
    """
    hashes_known = bool(receipt_hash_before) and bool(receipt_hash_after)
    unchanged = hashes_known and receipt_hash_before == receipt_hash_after
    changed = hashes_known and receipt_hash_before != receipt_hash_after

    def row(outcome_id: str, reason: str, rollback_boundary: str) -> dict[str, str]:
        return {
            "outcome_id": outcome_id,
            "reason": reason,
            "rollback_boundary": rollback_boundary,
        }

    if not process_completed:
        if unchanged:
            return row(
                "live_interrupted_before_receipt_write",
                "the process did not complete and the receipt hash never moved",
                "the prior bytes are already present; the attempt is incomplete evidence",
            )
        return row(
            "capture_inconsistent_or_incomplete",
            "the process is marked incomplete but the receipt hash moved or a hash is missing",
            "no automatic rollback; preserve every captured byte and disclose the incident",
        )
    if unchanged:
        return row(
            "live_failed_before_receipt_write",
            "the process completed without moving the receipt hash",
            "nothing is rolled back because measurement bytes never moved",
        )
    if not changed or not isinstance(receipt, dict):
        return row(
            "capture_inconsistent_or_incomplete",
            "the receipt hash moved but the before/after hashes or receipt object are missing",
            "no automatic rollback; preserve every captured byte and disclose the incident",
        )

    negative = receipt.get("negative_control")
    if (
        receipt.get("passed") is True
        and receipt.get("discrepancies") == 0
        and isinstance(negative, dict)
        and negative.get("discrepancies", 0) > 0
    ):
        return row(
            "live_completed_pass",
            "the receipt has the registered passing shape and a caught negative control",
            "no rollback as evidence; later input movement invalidates forward",
        )
    measurement_markers = {
        "n_compared",
        "compared_by_stratum",
        "discrepancies",
        "sample_failures",
        "negative_control",
        "vector_stream_sha256",
    }
    if any(key in receipt for key in measurement_markers):
        return row(
            "live_completed_measurement_failure",
            "the written receipt carries comparison or negative-control fields but not the passing shape",
            "a completed measurement failure is never rolled back into a passing receipt",
        )
    if receipt.get("error"):
        return row(
            "live_operational_failure_written",
            "the written receipt is an operational error record without comparison fields",
            "no same-input rollback: the schema cannot prove whether comparisons occurred before the error",
        )
    return row(
        "capture_inconsistent_or_incomplete",
        "the written receipt has neither the passing shape, measurement fields nor an error field",
        "no automatic rollback; preserve every captured byte and disclose the incident",
    )


def rehearse_rfb_attempt_classifier() -> dict[str, Any]:
    """Run fixed in-memory classifier controls; these rows are not measurement outcomes."""
    before = "0" * 64
    after = "1" * 64
    cases = [
        (
            "interrupted_before_write",
            {
                "process_completed": False,
                "receipt_hash_before": before,
                "receipt_hash_after": before,
                "receipt": None,
            },
            "live_interrupted_before_receipt_write",
        ),
        (
            "failed_before_write",
            {
                "process_completed": True,
                "receipt_hash_before": before,
                "receipt_hash_after": before,
                "receipt": None,
            },
            "live_failed_before_receipt_write",
        ),
        (
            "operational_error_written",
            {
                "process_completed": True,
                "receipt_hash_before": before,
                "receipt_hash_after": after,
                "receipt": {"mode": "live_rfb", "passed": False, "error": "endpoint unreachable"},
            },
            "live_operational_failure_written",
        ),
        (
            "measured_failure_written",
            {
                "process_completed": True,
                "receipt_hash_before": before,
                "receipt_hash_after": after,
                "receipt": {
                    "mode": "live_rfb",
                    "passed": False,
                    "n_compared": 1,
                    "discrepancies": 1,
                },
            },
            "live_completed_measurement_failure",
        ),
        (
            "pass_written",
            {
                "process_completed": True,
                "receipt_hash_before": before,
                "receipt_hash_after": after,
                "receipt": {
                    "mode": "live_rfb",
                    "passed": True,
                    "n_compared": 1,
                    "discrepancies": 0,
                    "negative_control": {"discrepancies": 1},
                },
            },
            "live_completed_pass",
        ),
        (
            "hash_moved_receipt_missing",
            {
                "process_completed": True,
                "receipt_hash_before": before,
                "receipt_hash_after": after,
                "receipt": None,
            },
            "capture_inconsistent_or_incomplete",
        ),
    ]
    rows = []
    for name, kwargs, expected in cases:
        got = classify_rfb_attempt(**kwargs)
        rows.append(
            {
                "case": name,
                "expected": expected,
                "got": got["outcome_id"],
                "held": got["outcome_id"] == expected,
                "rollback_boundary": got["rollback_boundary"],
            }
        )
    return {
        "all_held": all(row["held"] for row in rows),
        "rows": rows,
        "not_measurement_evidence": True,
    }


def _rfb_runbook(pinned_sha: str) -> list[dict[str, Any]]:
    clone = "external/rfb-calculators/calculadora-rtc-regime-regular"
    steps = [
        {
            "step": "1",
            "action": "Confirm that refresh is lawful and necessary",
            "command": "PYTHONPATH=src .venv/bin/python scripts/reproducibility_boundary.py --check",
            "writes": "nothing",
            "boundary": (
                "a static read only; time passing is not by itself a reason to spend a live "
                "comparison, and this command starts none"
            ),
        },
        {
            "step": "2",
            "action": "If the pinned clone is absent, clone the public RFB repository",
            "command": (
                "mkdir -p external/rfb-calculators && "
                f"git clone https://github.com/ReceitaFederal/calculadora-rtc-regime-regular.git {clone}"
            ),
            "writes": "the external clone only, outside the tracked tree",
            "boundary": "network use is explicit; no tracked receipt or manifest is edited",
        },
        {
            "step": "3",
            "action": "Check out the exact pinned RFB commit",
            "command": f"git -C {clone} checkout --detach {pinned_sha}",
            "writes": "the external clone only, outside the tracked tree",
            "boundary": (
                "changing the pin is a separate dated decision and manifest change, not an "
                "implicit part of a receipt refresh"
            ),
        },
        {
            "step": "4",
            "action": "Build and start the pinned calculator",
            "command": "PORT=18080 scripts/run_rfb_regular.sh",
            "writes": "the external clone build products, its SQLite database and a Docker container",
            "boundary": "the only service endpoint used by the next step is 127.0.0.1:18080",
        },
        {
            "step": "5",
            "action": "Run the live differential fuzz once",
            "command": "make diff-fuzz-live",
            "writes": RFB_RECEIPT_REL,
            "boundary": (
                "the receipt is written by the fuzzer and is never hand-edited; a failing or "
                "interrupted run is not silently replaced"
            ),
        },
        {
            "step": "6",
            "action": "Stop the calculator container",
            "command": "docker rm -f cb-rfb-regular",
            "writes": "no tracked file",
            "boundary": "cleanup only; omitting it does not make the receipt fresher or older",
        },
        {
            "step": "7",
            "action": "Rebuild dependent generated records",
            "command": (
                "make manifests && PYTHONPATH=src .venv/bin/python "
                "scripts/reproducibility_boundary.py --write"
            ),
            "writes": (
                "data/manifests/gold_hashes.json, data/manifests/replay_receipt.json, "
                "their generated followers and " + MANIFEST_REL
            ),
            "boundary": "a receipt-bound source edit also moves the wider engine fingerprint",
        },
        {
            "step": "8",
            "action": "Inspect and commit the complete delta with a dated decision entry",
            "command": (
                "git diff --check && git status --short && git diff -- "
                "data/manifests/rfb_diff_fuzz_receipt.json data/manifests/rfb_repos_manifest.json"
            ),
            "writes": "nothing",
            "boundary": (
                "the commit names whether the pin changed; no green validation is claimed "
                "unless validation actually completed"
            ),
        },
    ]
    controlled = _with_controls(steps, _rfb_controls())
    runtime = _rfb_step_runtime()
    if sorted(runtime, key=int) != [str(n) for n in range(1, len(controlled) + 1)]:
        raise ValueError("RFB runtime metadata does not cover every step exactly once")
    return [{**step, **runtime[step["step"]]} for step in controlled]


def rfb_boundary(root: Path) -> dict[str, Any]:
    receipt = load_json(root, RFB_RECEIPT_REL)
    repos = load_json(root, RFB_REPOS_REL)
    files = []
    for rel in ENGINE_FILES:
        path = "src/contabench/" + rel
        files.append({"path": path, "sha256": sha256_file(root / path)})
    current_engine = rfb_engine_fingerprint_at(root)
    pinned = repos["repos"]["calculadora-rtc-regime-regular"]["commit_sha"]
    engine_matches = current_engine == receipt.get("engine_sha256")
    pin_matches = pinned == receipt.get("rfb_commit_sha")
    passed_shape = (
        receipt.get("mode") == "live_rfb"
        and receipt.get("passed") is True
        and receipt.get("discrepancies") == 0
        and receipt.get("negative_control", {}).get("discrepancies", 0) > 0
    )
    if engine_matches and pin_matches and passed_shape:
        evidence_class = "file_bound_historical_live_receipt"
        usable_as = (
            "the committed Guard G-a receipt for the exact receipt-bound bytes and pinned "
            "RFB commit it names"
        )
    else:
        evidence_class = "not_a_current_valid_rfb_receipt"
        usable_as = "nothing: the live receipt path in the runbook is required before reliance"
    return {
        "receipt_path": RFB_RECEIPT_REL,
        "receipt_sha256": sha256_file(root / RFB_RECEIPT_REL),
        "receipt_result": {
            key: receipt.get(key)
            for key in (
                "mode",
                "engine_sha256",
                "rfb_commit_sha",
                "seed",
                "n_vectors",
                "n_compared",
                "compared_by_stratum",
                "fields_compared",
                "tolerance_brl",
                "vector_stream_sha256",
                "discrepancies",
                "passed",
                "not_covered",
                "excluded_not_implemented_by_rfb",
            )
        },
        "negative_control": receipt.get("negative_control"),
        "bound_files": files,
        "file_binding": {
            "current_engine_sha256": current_engine,
            "receipt_engine_sha256": receipt.get("engine_sha256"),
            "matches": engine_matches,
            "individual_file_hashes_are_boundary_metadata_not_receipt_schema": True,
            "what_match_means": (
                "the exact files the live comparison exercises have not moved since the "
                "receipt was written"
            ),
            "what_match_does_not_mean": (
                "that a comparison was run now, at this commit, by this script, or against "
                "any newer upstream calculator"
            ),
        },
        "upstream_pin": {
            "manifest_path": RFB_REPOS_REL,
            "manifest_pinned_commit": pinned,
            "receipt_commit": receipt.get("rfb_commit_sha"),
            "matches": pin_matches,
            "rfb_db_version": receipt.get("rfb_db_version"),
            "upstream_availability_or_later_movement_checked": False,
        },
        "time_freshness": {
            "receipt_has_measurement_timestamp": isinstance(receipt.get("measured_at"), str),
            "state": "unknown_by_design_no_timestamp_in_receipt_schema",
            "fresh_live_comparison_run_by_this_artifact": False,
        },
        "evidence_class": evidence_class,
        "usable_as": usable_as,
        "not_evidence_of": [
            "a live comparison run during generation of this boundary artifact",
            "continued availability or immutability of the upstream repository after pinning",
            "correctness of legacy ICMS, ISS, PIS, COFINS, IPI, Simples Nacional DAS, credit appropriation, the art. 348 cash waiver, or ISS situs and withholding",
            "agreement with any RFB commit other than the pinned commit named in the receipt",
        ],
        "operator_refresh_packet": _rfb_refresh_packet(),
        "operator_runbook": {
            "lawful_trigger": (
                "a deliberate change to a receipt-bound file or pinned calculator, or an "
                "explicit operator choice to measure again; never a unilateral freshness "
                "refresh by an agent"
            ),
            "forbidden_shortcuts": [
                "editing data/manifests/rfb_diff_fuzz_receipt.json by hand",
                "copying fields from an old receipt into a new engine",
                "treating make diff-fuzz-offline as agreement with RFB",
                "treating a matching file binding as a newly run comparison",
            ],
            "steps": _rfb_runbook(pinned),
        },
    }


def _gb_runbook() -> list[dict[str, Any]]:
    steps = [
        {
            "step": "1",
            "action": "Finish every generator change planned before the tag and rebuild the ordinary manifests",
            "command": "make manifests",
            "writes": "data/manifests/gold_hashes.json and replay-facing manifests",
            "boundary": "a probe authorized before the final engine is final buys no durable evidence",
        },
        {
            "step": "2",
            "action": "Refresh the renewal design on that exact engine",
            "command": "make gb-renewal-design",
            "writes": "data/manifests/gb_renewal_design.json and docs/GB_RENEWAL_PROTOCOL.md",
            "boundary": "builds dev and val_cal only; never test_frozen",
        },
        {
            "step": "3",
            "action": "The operator records the six renewal choices and writes the dated grant entry",
            "command": "edit data/manifests/gb_renewal_record.json and DECISIONS.md as a human/operator decision; commit",
            "writes": "the operator record and decision entry",
            "boundary": (
                "an agent never writes the grant on its own; the line must be exactly the "
                "line-standing rule in docs/LEAK_PROBE_OPERATOR_PACKET.md"
            ),
        },
        {
            "step": "4",
            "action": "Check the operator record",
            "command": "make gb-renewal-record-check",
            "writes": "nothing",
            "boundary": "refuses undecided, inconsistent, spent, withdrawn or wrong-engine records",
        },
        {
            "step": "5",
            "action": "Preflight the one authorized probe, substituting the entry id for D0NN",
            "command": "make leak-probe-preflight DECISION=D0NN",
            "writes": "nothing",
            "boundary": "builds dev and val_cal only; a refusal here costs no test_frozen access",
        },
        {
            "step": "6",
            "action": "Run the probe exactly once under that entry",
            "command": "make leak-probe DECISION=D0NN",
            "writes": "data/manifests/leak_probe.json and data/manifests/leak_probe_access.json",
            "boundary": (
                "this is the sole step that builds test_frozen in memory; it writes counts "
                "and one ledger record, never an item"
            ),
        },
        {
            "step": "7",
            "action": "Commit evidence and ledger whatever the gate result is, then mark the renewal record measured",
            "command": "edit data/manifests/gb_renewal_record.json to the measured state; commit all three files",
            "writes": "the renewal record plus the two probe artifacts",
            "boundary": "a failed probe is recorded evidence and is not hidden or retried under the same entry",
        },
        {
            "step": "8",
            "action": "Rebuild this static boundary and inspect the freeze state",
            "command": (
                "PYTHONPATH=src .venv/bin/python scripts/reproducibility_boundary.py --write && "
                "make leak-probe-check && make freeze-check"
            ),
            "writes": MANIFEST_REL + " and docs/REPRODUCIBILITY_BOUNDARY.md only",
            "boundary": "the checks build no test_frozen item and do not authorize another access",
        },
    ]
    return _with_controls(steps, _gb_controls())


def gb_boundary(root: Path) -> dict[str, Any]:
    evidence_bytes = (root / lp.EVIDENCE_REL).read_bytes()
    evidence = json.loads(evidence_bytes)
    log = load_json(root, lp.ACCESS_LOG_REL)
    decisions_text = (root / "DECISIONS.md").read_text(encoding="utf-8")
    structural_problems = lp.access_log_problems(log, decisions_text)
    last = log["accesses"][-1] if log.get("accesses") else {}
    readable = isinstance(last.get("binding"), dict) and set(last["binding"]) == lp.BINDING_KEYS
    moved = lp.moved_since(last["binding"], lp.current_binding(root)) if readable else None
    reading = frozen.read_decisions(decisions_text)
    revoked_by = reading.revocations.get((last.get("authorized_by"), "leak_probe"))
    fresh = lp.freshness(last, evidence, moved, revoked_by)
    grants = sorted(entry for entry, purpose in reading.grants if purpose == "leak_probe")
    evidence_class = (
        ("authorized" if last.get("kind") == "authorized" else "adopted")
        + f"_{fresh['state']}"
        + ("_usable_at_freeze" if fresh["usable_at_freeze"] else "_unusable_at_freeze")
    )
    return {
        "evidence_path": lp.EVIDENCE_REL,
        "evidence_sha256": sha256_bytes(evidence_bytes),
        "access_log_path": lp.ACCESS_LOG_REL,
        "access_log_sha256": sha256_file(root / lp.ACCESS_LOG_REL),
        "structural_problems": structural_problems,
        "last_access": {
            key: last.get(key)
            for key in (
                "n",
                "kind",
                "authorized_by",
                "asserted_by",
                "recorded_by",
                "evidence_commit",
                "reproduced_since",
                "n_per_family",
                "evidence_sha256",
            )
        },
        "n_accesses_recorded": len(log.get("accesses") or []),
        "standing_leak_probe_grants": grants,
        "evidence_result": {
            key: evidence.get(key)
            for key in (
                "n_test",
                "exact_sha256_overlap",
                "decision_tuple_overlap",
                "structural_config_overlap_rate",
                "mean_max_minhash_jaccard",
                "passed",
            )
        },
        "freshness": fresh,
        "revoked_by": revoked_by,
        "moved_since_measured": moved,
        "test_frozen_items_built_by_this_artifact": False,
        "evidence_class": evidence_class,
        "usable_as": (
            "current Guard G-b evidence at the freeze"
            if fresh["usable_at_freeze"]
            else "a negative boundary only: recorded or adopted counts that cannot close leak-evidence-current"
        ),
        "not_evidence_of": [
            "a probe run during generation of this boundary artifact",
            "the content, count, gold or hashes of any test_frozen item",
            "reproduction of adopted pre-protocol evidence unless the ledger explicitly says so",
            "sufficiency of dev-against-val_cal overlap as a measurement of test_frozen",
        ],
        "operator_runbook": {
            "lawful_trigger": (
                "only a standing DECISIONS.md entry carrying exactly one leak_probe grant, "
                "after the operator decides the renewal record choices; never an agent's "
                "unilateral freshness refresh"
            ),
            "forbidden_shortcuts": [
                "running make leak-probe without a standing entry-named grant",
                "editing data/manifests/leak_probe.json or data/manifests/leak_probe_access.json by hand",
                "using dev/val_cal overlap as if it measured test_frozen",
                "discarding or renumbering a recorded access after a failed or unwanted probe",
                "running a probe merely to make stale evidence look fresh before the engine to be tagged is final",
            ],
            "steps": _gb_runbook(),
        },
    }


CONTROL_KEYS = {
    "sequence_role",
    "measurement_effect",
    "permission_required",
    "agent_unilateral_execution",
    "writes_committed_measurement_evidence",
    "builds_test_frozen",
    "requires_standing_test_frozen_grant",
    "operator_decision_step",
}
CONTROL_VALIDATION_SCHEMA = "contabench.reproducibility_boundary_controls.v1"
RFB_RUNTIME_KEYS = {"provenance_capture", "failure_capture", "rollback"}
RFB_OUTCOME_IDS = {
    "static_refusal_or_operator_stop_before_preparation",
    "clone_or_pin_preparation_failure",
    "service_start_failure_before_measurement",
    "live_interrupted_before_receipt_write",
    "live_failed_before_receipt_write",
    "live_operational_failure_written",
    "live_completed_measurement_failure",
    "live_completed_pass",
    "post_measurement_regeneration_or_validation_failure",
    "capture_inconsistent_or_incomplete",
}
RFB_REHEARSED_INVALIDATION_IDS = {
    "receipt_bound_file_move",
    "upstream_pin_mismatch",
    "verdict_not_passing",
    "negative_control_not_caught",
}


def _target_block(makefile_text: str, target: str) -> list[str]:
    """Recipe lines of one simple Makefile target, without interpreting make."""
    block: list[str] = []
    inside = False
    target_start = re.compile(rf"^{re.escape(target)}\s*:")
    another_target = re.compile(r"^[A-Za-z0-9_.-]+\s*:")
    for line in makefile_text.splitlines():
        if target_start.match(line):
            inside = True
            continue
        if inside and another_target.match(line):
            break
        if inside:
            block.append(line)
    return block


_TARGET_HEADER = re.compile(
    r"^(?P<names>[A-Za-z0-9_.-]+(?:[ \t]+[A-Za-z0-9_.-]+)*)\s*:(?P<deps>[^#]*)"
)


def _target_entries(makefile_text: str) -> dict[str, dict[str, Any]]:
    """A conservative target-oriented reading of a Makefile, without interpreting make.

    It exists for a negative control only: whether one simple target puts the two sides of a
    measurement sequence together, either as dependencies or in separate recipe lines. It is
    not a Make parser; variables and included files remain outside what the scan can prove.
    """
    entries: dict[str, dict[str, Any]] = {}
    current: list[str] = []
    for line in makefile_text.splitlines():
        if line.startswith("\t"):
            for name in current:
                entries[name]["recipe"].append(line)
            continue
        header = _TARGET_HEADER.match(line)
        if header and not line.startswith("."):
            current = header["names"].split()
            for name in current:
                entries.setdefault(name, {"deps": "", "recipe": []})
                entries[name]["deps"] += " " + header["deps"].strip()
        elif line.strip():
            current = []
    return entries


_TARGET_WORD = r"[A-Za-z0-9_.-]"
_PROBE_TOKEN = rf"(?<!{_TARGET_WORD})leak-probe(?!{_TARGET_WORD})"
_PROBE_PREFLIGHT_TOKEN = rf"(?<!{_TARGET_WORD})leak-probe-preflight(?!{_TARGET_WORD})"
_LIVE_FUZZ_TOKEN = rf"(?<!{_TARGET_WORD})diff-fuzz-live(?!{_TARGET_WORD})"


def _target_text_closure(
    entries: dict[str, dict[str, Any]],
    name: str,
    depth: int = 4,
    seen: frozenset[str] = frozenset(),
) -> str:
    """The text of one target plus its simple target dependencies, for a negative scan only."""
    if name not in entries or name in seen or depth < 0:
        return ""
    entry = entries[name]
    parts = [entry["deps"], *entry["recipe"]]
    for dep in entry["deps"].split():
        if dep in entries:
            parts.append(_target_text_closure(entries, dep, depth - 1, seen | {name}))
    return "\n".join(parts)


def _probe_invocation(line: str) -> bool:
    return (
        re.search(rf"(?:\$\(MAKE\)\s+|\bmake\s+|\brun\s+){_PROBE_TOKEN}", line) is not None
        or re.search(rf"^\s*{_PROBE_TOKEN}(?=\s|$)", line) is not None
    )


def _live_rfb_invocation(line: str) -> bool:
    return re.search(_LIVE_FUZZ_TOKEN, line) is not None or "--mode live" in line


def _script_execution_problems(source: str) -> list[str]:
    """AST-visible measurement/network execution seams of the boundary script itself."""
    tree = ast.parse(source)
    forbidden_imports = {"subprocess", "urllib", "requests", "docker", "socket"}
    forbidden_calls = {
        "urlopen",
        "run_authorized_probe",
        "generate_full_split",
        "run_diff_fuzz",
        "probe_session",
        "Popen",
    }
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in forbidden_imports:
                    problems.append(f"imports {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module.split(".")[0] in forbidden_imports:
                problems.append(f"imports from {module}")
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            else:
                name = ""
            if name in forbidden_calls:
                problems.append(f"calls {name}")
    return sorted(set(problems))


def validate_static_controls(root: Path, boundary: dict[str, Any]) -> dict[str, Any]:
    """Validate the non-automation and authority boundaries without executing any runbook step."""
    checks: list[dict[str, Any]] = []

    def add(check_id: str, passed: bool, detail: str) -> None:
        checks.append({"id": check_id, "passed": bool(passed), "detail": detail})

    rfb_steps = boundary["rfb_guard_g_a"]["operator_runbook"]["steps"]
    gb_steps = boundary["leak_guard_g_b"]["operator_runbook"]["steps"]
    metadata_problems = []
    for label, steps in (("rfb", rfb_steps), ("gb", gb_steps)):
        for step in steps:
            control = step.get("control")
            if not isinstance(control, dict):
                metadata_problems.append(f"{label} step {step.get('step')}: no control")
            elif set(control) != CONTROL_KEYS:
                metadata_problems.append(
                    f"{label} step {step.get('step')}: control keys are not the registered set"
                )
    add(
        "runbook_steps_have_exact_control_metadata",
        not metadata_problems,
        "; ".join(metadata_problems)
        or "every runbook step has exactly the registered control keys",
    )

    rfb_receipt_steps = [
        step
        for step in rfb_steps
        if step.get("control", {}).get("writes_committed_measurement_evidence") is True
    ]
    add(
        "rfb_exactly_one_live_receipt_step",
        len(rfb_receipt_steps) == 1
        and rfb_receipt_steps[0].get("command") == "make diff-fuzz-live"
        and rfb_receipt_steps[0].get("control", {}).get("measurement_effect")
        == "live_rfb_comparison_and_receipt_write",
        "exactly one runbook step writes the RFB receipt: make diff-fuzz-live",
    )
    rfb_live_control = (
        rfb_receipt_steps[0].get("control", {}) if len(rfb_receipt_steps) == 1 else {}
    )
    add(
        "rfb_live_step_is_operator_controlled",
        rfb_live_control.get("permission_required") == "operator_refresh_decision"
        and rfb_live_control.get("agent_unilateral_execution") == "forbidden"
        and rfb_live_control.get("builds_test_frozen") is False,
        "the live RFB step requires an operator refresh decision and is forbidden as a unilateral agent action",
    )
    add(
        "rfb_runbook_has_no_probe_or_frozen_step",
        not any(
            step.get("control", {}).get("builds_test_frozen") is True
            or _probe_invocation(step.get("command", ""))
            for step in rfb_steps
        ),
        "no RFB refresh step invokes the leak probe or builds test_frozen",
    )

    runtime_problems = []
    for step in rfb_steps:
        missing = sorted(key for key in RFB_RUNTIME_KEYS if key not in step)
        empty = sorted(key for key in RFB_RUNTIME_KEYS if key in step and not step[key])
        if missing or empty:
            runtime_problems.append(
                f"step {step.get('step')}: missing {missing or 'none'}, empty {empty or 'none'}"
            )
    add(
        "rfb_steps_carry_provenance_failure_rollback",
        not runtime_problems,
        "; ".join(runtime_problems)
        or "every RFB runbook step carries provenance capture, failure capture and rollback instructions",
    )

    packet = boundary["rfb_guard_g_a"].get("operator_refresh_packet", {})
    packet_generation = packet.get("generation", {})
    add(
        "rfb_refresh_packet_is_static_not_measurement",
        packet.get("schema") == "contabench.rfb_refresh_packet.v1"
        and packet.get("status") == "static_rehearsal_package_not_executed"
        and packet_generation.get("executes_no_runbook_command") is True
        and packet_generation.get("contacts_no_network_or_docker") is True
        and packet_generation.get("writes_no_measurement_evidence") is True
        and packet_generation.get("substitutes_for_no_operator_decision") is True,
        "the RFB refresh packet is explicitly static, non-executing and no substitute for operator authority",
    )
    provenance = packet.get("provenance_minimum", {})
    provenance_passed = all(
        isinstance(provenance.get(group), list)
        and provenance[group]
        and any(needle in " ".join(provenance[group]) for needle in needles)
        for group, needles in {
            "before_live_measurement": ("HEAD", "receipt SHA-256", "operator"),
            "at_live_measurement": ("shell exit status", "receipt SHA-256", "negative_control"),
            "after_live_measurement": ("cleanup", "git status", "validation"),
        }.items()
    )
    add(
        "rfb_refresh_provenance_covers_before_at_after_live",
        provenance_passed,
        "the packet names minimum provenance before, during and after the live measurement",
    )
    failure_artifact = packet.get("failure_artifact_convention", {})
    add(
        "rfb_failure_artifact_convention_is_exact",
        failure_artifact.get("path_pattern", "").startswith("data/manifests/rfb_refresh_failures/")
        and failure_artifact.get("required_content", "").startswith(
            "the byte-for-byte receipt bytes"
        )
        and {
            "the outcome class",
            "the shell exit status",
            "the before and after receipt SHA-256 values",
            "whether any vector comparison or negative-control outcome exists",
            "the reason the failing bytes were committed, preserved or overwritten on changed inputs",
        }
        <= set(failure_artifact.get("decision_entry_must_carry", []))
        and "does not prove whether endpoint failure happened before or after vector comparisons"
        in failure_artifact.get("does_not_license", ""),
        "overwriting a failing receipt requires byte-exact failure capture and decision-entry provenance; same-input rollback is not licensed",
    )

    outcomes = packet.get("outcome_classes", [])
    outcome_ids = {row.get("id") for row in outcomes if isinstance(row, dict)}
    outcome_shape = all(
        isinstance(row, dict)
        and {"id", "measurement_status", "receipt_hash_expectation", "failure_capture", "rollback"}
        <= set(row)
        for row in outcomes
    )
    add(
        "rfb_failure_classes_cover_the_refresh_lifecycle",
        outcome_ids == RFB_OUTCOME_IDS and outcome_shape,
        "the packet distinguishes preparation failure, interruption, operational failure, measured failure, pass, post-measurement failure and capture defects",
    )
    classifier_rehearsal = rehearse_rfb_attempt_classifier()
    add(
        "rfb_attempt_classifier_rehearsal_holds",
        classifier_rehearsal["all_held"] is True
        and classifier_rehearsal["not_measurement_evidence"] is True
        and {row["case"] for row in classifier_rehearsal["rows"]}
        == {
            "interrupted_before_write",
            "failed_before_write",
            "operational_error_written",
            "measured_failure_written",
            "pass_written",
            "hash_moved_receipt_missing",
        },
        "fixed in-memory rows classify interruption, pre-write failure, operational failure, measured failure, pass and capture defect exactly",
    )
    rehearsal = packet.get("copied_input_rehearsal", {})
    invalidation_ids = {
        row.get("id") for row in packet.get("invalidation_classes", []) if isinstance(row, dict)
    }
    rehearsal_cases = set(rehearsal.get("cases", []))
    add(
        "rfb_invalidation_rehearsal_covers_static_classes",
        rehearsal.get("executed_by_this_artifact") is False
        and rehearsal_cases == RFB_REHEARSED_INVALIDATION_IDS
        and RFB_REHEARSED_INVALIDATION_IDS <= invalidation_ids
        and "does_not_prove" in rehearsal,
        "copied-input rehearsals cover file, pin, verdict and negative-control invalidation without executing a measurement",
    )
    rollback_text = (
        json.dumps(packet.get("rollback_rules", []), ensure_ascii=False)
        + "\n"
        + "\n".join(str(row.get("rollback", "")) for row in outcomes)
        + "\n"
        + "\n".join(str(step.get("rollback", "")) for step in rfb_steps)
    )
    add(
        "rfb_rollback_forbids_passing_receipt_backfill",
        "never rolled back into a passing receipt" in rollback_text
        and "restoring bytes after any completed comparison or negative-control outcome is backfilling"
        in rollback_text
        and "never edit" in rollback_text
        and "incomplete evidence" in rollback_text,
        "rollback rules separate pre-measurement cleanup from incomplete attempts and forbid backfilling a passing receipt",
    )

    gb_probe_steps = [
        step
        for step in gb_steps
        if step.get("control", {}).get("writes_committed_measurement_evidence") is True
    ]
    add(
        "gb_exactly_one_probe_step",
        len(gb_probe_steps) == 1
        and gb_probe_steps[0].get("command") == "make leak-probe DECISION=D0NN"
        and gb_probe_steps[0].get("control", {}).get("measurement_effect")
        == "test_frozen_access_probe_and_evidence_write",
        "exactly one renewal step writes Guard G-b evidence: make leak-probe DECISION=D0NN",
    )
    gb_probe_control = gb_probe_steps[0].get("control", {}) if len(gb_probe_steps) == 1 else {}
    add(
        "gb_probe_step_is_grant_and_operator_controlled",
        gb_probe_control.get("permission_required") == "operator_renewal_record_and_standing_grant"
        and gb_probe_control.get("agent_unilateral_execution") == "forbidden"
        and gb_probe_control.get("requires_standing_test_frozen_grant") is True
        and gb_probe_control.get("builds_test_frozen") is True,
        "the probe step requires the operator renewal record and a standing grant, and is forbidden as a unilateral agent action",
    )
    decision_steps = [
        step for step in gb_steps if step.get("control", {}).get("operator_decision_step") is True
    ]
    add(
        "gb_operator_decision_precedes_probe",
        len(decision_steps) == 1
        and len(gb_probe_steps) == 1
        and int(decision_steps[0].get("step", "0")) < int(gb_probe_steps[0].get("step", "0"))
        and decision_steps[0].get("control", {}).get("permission_required")
        == "operator_renewal_decision",
        "the operator decision and grant-composition step is unique and precedes the probe step",
    )
    add(
        "gb_runbook_has_no_live_rfb_step",
        not any(
            step.get("control", {}).get("measurement_effect")
            == "live_rfb_comparison_and_receipt_write"
            or _live_rfb_invocation(step.get("command", ""))
            for step in gb_steps
        ),
        "no Guard G-b renewal step invokes the live RFB comparison",
    )

    makefile_path = root / "Makefile"
    if not makefile_path.exists():
        add("validate_excludes_live_rfb", False, "Makefile is missing")
        add("validate_excludes_test_frozen_probe", False, "Makefile is missing")
        add("probe_target_requires_decision", False, "Makefile is missing")
        add("static_boundary_targets_are_separate", False, "Makefile is missing")
        add("no_composite_rfb_refresh_target", False, "Makefile is missing")
        add("no_composite_probe_renewal_target", False, "Makefile is missing")
    else:
        makefile_text = makefile_path.read_text(encoding="utf-8")
        validate_recipe = _target_block(makefile_text, "validate")
        live_in_validate = [line for line in validate_recipe if _live_rfb_invocation(line)]
        probe_in_validate = [line for line in validate_recipe if _probe_invocation(line)]
        add(
            "validate_excludes_live_rfb",
            bool(validate_recipe) and not live_in_validate,
            "make validate has no live RFB invocation"
            if not live_in_validate
            else "; ".join(live_in_validate),
        )
        add(
            "validate_excludes_test_frozen_probe",
            bool(validate_recipe) and not probe_in_validate,
            "make validate has leak-probe-check but no probe invocation"
            if not probe_in_validate
            else "; ".join(probe_in_validate),
        )
        probe_recipe_text = "\n".join(_target_block(makefile_text, "leak-probe"))
        add(
            "probe_target_requires_decision",
            '[ -z "$(DECISION)" ]' in probe_recipe_text
            and "exit 2" in probe_recipe_text
            and "--frozen-access-decision $(DECISION)" in probe_recipe_text,
            "the leak-probe target refuses without DECISION and passes that decision to the guard",
        )
        boundary_write_text = "\n".join(_target_block(makefile_text, "reproducibility-boundary"))
        boundary_check_text = "\n".join(
            _target_block(makefile_text, "reproducibility-boundary-check")
        )
        add(
            "static_boundary_targets_are_separate",
            "scripts/reproducibility_boundary.py --write" in boundary_write_text
            and "scripts/reproducibility_boundary.py --check" in boundary_check_text
            and "--write" not in boundary_check_text
            and not any(
                _live_rfb_invocation(line) or _probe_invocation(line)
                for line in boundary_write_text.splitlines()
            )
            and not any(
                _live_rfb_invocation(line) or _probe_invocation(line)
                for line in boundary_check_text.splitlines()
            ),
            "the boundary writer and checker are separate Makefile targets and neither invokes a measurement",
        )
        recipes = [line for line in makefile_text.splitlines() if line.startswith("\t")]
        composite_rfb_lines = [
            line.strip()
            for line in recipes
            if "run_rfb_regular.sh" in line and _live_rfb_invocation(line)
        ]
        composite_probe_lines = [
            line.strip()
            for line in recipes
            if re.search(_PROBE_PREFLIGHT_TOKEN, line) and _probe_invocation(line)
        ]
        target_entries = _target_entries(makefile_text)
        composite_rfb_targets = []
        composite_probe_targets = []
        for name in sorted(target_entries):
            target_text = _target_text_closure(target_entries, name)
            if "run_rfb_regular.sh" in target_text and _live_rfb_invocation(target_text):
                composite_rfb_targets.append(name)
            if re.search(_PROBE_PREFLIGHT_TOKEN, target_text) and re.search(
                _PROBE_TOKEN, target_text
            ):
                composite_probe_targets.append(name)
        composite_rfb = [*composite_rfb_lines, *composite_rfb_targets]
        composite_probe = [*composite_probe_lines, *composite_probe_targets]
        add(
            "no_composite_rfb_refresh_target",
            not composite_rfb,
            "no Makefile recipe chains calculator startup into the live fuzz, on one line, "
            "across recipe lines or through target dependencies"
            if not composite_rfb
            else "; ".join(composite_rfb),
        )
        add(
            "no_composite_probe_renewal_target",
            not composite_probe,
            "no Makefile recipe chains preflight into the probe, on one line, across recipe "
            "lines or through target dependencies"
            if not composite_probe
            else "; ".join(composite_probe),
        )

    script_path = root / "scripts" / "reproducibility_boundary.py"
    if not script_path.exists():
        add("script_has_no_measurement_execution_path", False, "script is missing")
    else:
        execution_problems = _script_execution_problems(script_path.read_text(encoding="utf-8"))
        add(
            "script_has_no_measurement_execution_path",
            not execution_problems,
            "the static boundary script has no AST-visible subprocess, network, probe, split-generation or fuzz call"
            if not execution_problems
            else "; ".join(execution_problems),
        )
    add(
        "boundary_writes_are_allowlisted",
        boundary["generation"].get("writes_only_when_invoked_with_write")
        == [MANIFEST_REL, DOC_REL],
        "generation is declared to write only the boundary manifest and document",
    )

    return {
        "schema": CONTROL_VALIDATION_SCHEMA,
        "all_passed": all(check["passed"] for check in checks),
        "reading": (
            "A pass is a static non-automation boundary only: it does not execute, authorize, "
            "refresh or validate either measurement."
        ),
        "checks": checks,
    }


def build_boundary(root: Path = ROOT) -> dict[str, Any]:
    boundary = {
        "schema": SCHEMA,
        "what_this_is": (
            "A static machine-readable boundary between file-bound historical evidence, fresh "
            "measurement, operator authorization and mere validation. It refreshes no evidence "
            "and performs no measurement."
        ),
        "generation": {
            "deterministic_no_timestamp": True,
            "network": False,
            "docker": False,
            "live_rfb_comparison_run": False,
            "leak_probe_run": False,
            "test_frozen_items_built": False,
            "model_calls": False,
            "writes_only_when_invoked_with_write": [MANIFEST_REL, DOC_REL],
        },
        "input_sha256": {
            rel: sha256_file(root / rel)
            for rel in (
                RFB_RECEIPT_REL,
                RFB_REPOS_REL,
                lp.EVIDENCE_REL,
                lp.ACCESS_LOG_REL,
                lp.GOLD_MANIFEST_REL,
                "DECISIONS.md",
                "Makefile",
                "scripts/reproducibility_boundary.py",
            )
        },
        "rfb_guard_g_a": rfb_boundary(root),
        "leak_guard_g_b": gb_boundary(root),
        "combined_rules": [
            "a passing static check is evidence that committed bytes are internally bound, never evidence that a measurement just ran",
            "offline differential fuzzing is an internal invariant check and is never agreement with RFB",
            "dev-against-val_cal leakage counts are a public-split control and are never a test_frozen measurement",
            "staleness does not license an agent to run a live RFB comparison or a test_frozen probe",
            "an operator runbook step that writes evidence must be followed by an honest commit of failure as well as success",
            "the Makefile scan is a negative control over simple targets only: variables, included files and shell indirection remain outside what it can prove",
        ],
    }
    boundary["static_control_validation"] = validate_static_controls(root, boundary)
    return boundary


def _money(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if value is None:
        return "none"
    if isinstance(value, (dict, list)):
        return "`" + json.dumps(value, ensure_ascii=False, sort_keys=True) + "`"
    return f"`{value}`"


def render_generated_block(boundary: dict[str, Any]) -> str:
    rfb = boundary["rfb_guard_g_a"]
    gb = boundary["leak_guard_g_b"]
    moved = gb["moved_since_measured"] or {}
    lines = [
        BEGIN,
        "",
        f"Generated by `scripts/reproducibility_boundary.py` from `{MANIFEST_REL}`. Generation runs no live RFB comparison, no probe and no model, and builds no `test_frozen` item.",
        "",
        "### Machine-visible RFB boundary",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| evidence class | `{rfb['evidence_class']}` |",
        f"| receipt mode and verdict | `{rfb['receipt_result']['mode']}`, passed `{str(rfb['receipt_result']['passed']).lower()}` |",
        f"| receipt-bound engine matches this tree | {str(rfb['file_binding']['matches']).lower()} |",
        f"| pinned RFB commit matches receipt | {str(rfb['upstream_pin']['matches']).lower()} |",
        "| live comparison run by this artifact | no |",
        f"| receipt timestamp | {rfb['time_freshness']['state']} |",
        "",
        "Receipt-bound files, with the hashes this boundary reads now:",
        "",
        "| File | SHA-256 |",
        "|---|---|",
    ]
    lines += [f"| `{row['path']}` | `{row['sha256']}` |" for row in rfb["bound_files"]]
    lines += [
        "",
        "### Machine-visible Guard G-b boundary",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| evidence class | `{gb['evidence_class']}` |",
        f"| last access | {_money({k: gb['last_access'].get(k) for k in ('n', 'kind', 'authorized_by', 'evidence_commit', 'reproduced_since')})} |",
        f"| state | `{gb['freshness']['state']}` |",
        f"| staleness class | `{gb['freshness']['staleness']}` |",
        f"| usable at freeze | {str(gb['freshness']['usable_at_freeze']).lower()} |",
        f"| not usable because | {_money(gb['freshness']['reasons'])} |",
        f"| standing leak-probe grants | {_money(gb['standing_leak_probe_grants'])} |",
        f"| probe sources moved | {_money(moved.get('probe_sources'))} |",
        f"| reference item cells moved | `{len(moved.get('reference_items') or [])}` |",
        f"| engine moved since measurement | {_money(moved.get('engine'))} |",
        "| test_frozen items built by this artifact | no |",
        "",
        "### Static control validation",
        "",
        f"| all controls pass | {str(boundary['static_control_validation']['all_passed']).lower()} |",
        "",
        "| Control | Pass | Reading |",
        "|---|---|---|",
    ]
    lines += [
        f"| `{check['id']}` | {str(check['passed']).lower()} | {check['detail']} |"
        for check in boundary["static_control_validation"]["checks"]
    ]
    lines += [
        "",
        "### Exact operator command sequence index",
        "",
        "The machine-readable runbooks are in the manifest under `rfb_guard_g_a.operator_runbook.steps` and `leak_guard_g_b.operator_runbook.steps`. The human-readable versions below expand the same steps. The generated tables are state and permission boundaries, not evidence refreshed by their generation.",
        "",
        END,
    ]
    return "\n".join(lines) + "\n"


def replace_block(text: str, block: str) -> str:
    start = text.index(BEGIN)
    end = text.index(END, start) + len(END)
    return text[:start] + block.rstrip("\n") + text[end:]


def write_outputs(root: Path = ROOT) -> dict[str, Any]:
    boundary = build_boundary(root)
    (root / MANIFEST_REL).write_text(render_json(boundary), encoding="utf-8")
    doc = root / DOC_REL
    doc.write_text(
        replace_block(doc.read_text(encoding="utf-8"), render_generated_block(boundary)),
        encoding="utf-8",
    )
    return boundary


def problems(root: Path = ROOT) -> list[str]:
    expected = build_boundary(root)
    found: list[str] = []
    path = root / MANIFEST_REL
    if not path.exists():
        found.append(f"{MANIFEST_REL}: missing; run scripts/reproducibility_boundary.py --write")
    elif path.read_text(encoding="utf-8") != render_json(expected):
        found.append(
            f"{MANIFEST_REL}: not what this tree gives; run scripts/reproducibility_boundary.py --write"
        )
    doc = root / DOC_REL
    if not doc.exists():
        found.append(f"{DOC_REL}: missing")
    else:
        try:
            expected_doc = replace_block(
                doc.read_text(encoding="utf-8"), render_generated_block(expected)
            )
        except ValueError:
            found.append(f"{DOC_REL}: generated block markers are missing")
        else:
            if doc.read_text(encoding="utf-8") != expected_doc:
                found.append(
                    f"{DOC_REL}: generated block is stale; run scripts/reproducibility_boundary.py --write"
                )
    for check in expected["static_control_validation"]["checks"]:
        if not check["passed"]:
            found.append(f"static control {check['id']}: {check['detail']}")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="write the manifest and document block")
    mode.add_argument("--check", action="store_true", help="compare without writing")
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.write:
        boundary = write_outputs(root)
        print(
            "wrote "
            f"{MANIFEST_REL} and {DOC_REL}: RFB {boundary['rfb_guard_g_a']['evidence_class']}; "
            f"G-b {boundary['leak_guard_g_b']['evidence_class']}; no measurement run"
        )
        return 0
    found = problems(root)
    if found:
        for problem in found:
            print(problem, file=sys.stderr)
        return 1
    boundary = build_boundary(root)
    print(
        "reproducibility-boundary: current static boundary; no measurement run; "
        f"RFB {boundary['rfb_guard_g_a']['evidence_class']}; "
        f"G-b {boundary['leak_guard_g_b']['evidence_class']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
