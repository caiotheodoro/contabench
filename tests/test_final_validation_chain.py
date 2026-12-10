"""The final-validation/hosted-observation rehearsal keeps the two evidence classes apart.

These tests run no hosted fetch, no model, no probe and no full validation. They pin the
ordering rules that were repeatedly paid for as red integration heads: local validation before
push, completion before recording, typed disclosure before exact red evidence, and no commit
ever carrying its own future receipt.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

needs_git_checkout = pytest.mark.skipif(
    not (ROOT / ".git").exists(),
    reason="a copy without .git cannot read HEAD or history",
)

spec = importlib.util.spec_from_file_location(
    "_final_validation_chain", ROOT / "scripts" / "final_validation_chain.py"
)
assert spec is not None and spec.loader is not None
chain = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chain)


def test_the_rehearsal_holds_every_ordering_invariant() -> None:
    doc = chain.rehearsal(ROOT)
    assert doc["all_held"], [
        (row["name"], [key for key, ok in row["checks"].items() if not ok])
        for row in doc["scenarios"]
        if not row["held"]
    ]
    assert {row["name"] for row in doc["scenarios"]} == {
        "in_progress_is_waited_out",
        "completed_success_is_only_a_candidate_until_recorded",
        "failure_is_disclosed_and_exact_evidence_waits",
        "cancellation_at_the_declared_timeout_is_not_a_test_failure",
        "recursive_receipt_order_never_closes_in_one_commit",
    }


def test_the_workflow_timeout_is_read_not_transcribed_and_cancellation_is_not_a_test_failure() -> (
    None
):
    text = chain.workflow_text(ROOT, "")
    timeout = chain.workflow_timeout_minutes(text)
    assert timeout == 45
    doc = (ROOT / "docs" / "FINAL_VALIDATION_CHAIN.md").read_text(encoding="utf-8")
    assert f"declares a {timeout}-minute job timeout" in doc
    assert "not a licence to transcribe it elsewhere" in doc
    disclosure = chain.cancellation_disclosure(timeout)
    assert disclosure["declared_timeout_minutes"] == timeout
    assert "not proof of its cause" in disclosure["timeout_meaning"]
    assert (
        "direct platform-visible timeout-cancellation evidence"
        in disclosure["platform_annotation_meaning"]
    )
    classified = chain.classify_run(
        {"id": 7, "status": "completed", "conclusion": "cancelled"},
        [
            {
                "name": "validate (3.12)",
                "status": "completed",
                "conclusion": "cancelled",
                "steps": [{"name": "make validate", "conclusion": "cancelled"}],
            }
        ],
    )
    assert classified["classification"] == "completed_cancelled_not_green"
    assert classified["can_answer_a_not_green_observation"] is False
    assert classified["may_exact_fetch_without_a_green_descendant"] is False
    assert classified["is_green_hosted_observation"] is False
    assert classified["platform_annotated_timeout_cancelled_jobs"] == []
    assert classified["jobs"][0]["cancellation_classification"] == (
        "cancelled_without_timeout_annotation_read_cause_not_inferred"
    )
    assert "typed claim" in classified["safe_next_action"]
    assert "same recording commit" in classified["safe_next_action"]


def test_a_platform_timeout_annotation_is_exact_timeout_cancellation_not_a_test_failure() -> None:
    annotated = chain.classify_run(
        {"id": 10, "status": "completed", "conclusion": "cancelled"},
        [
            {
                "name": "validate (3.15)",
                "status": "completed",
                "conclusion": "cancelled",
                "steps": [{"name": "make validate", "conclusion": "cancelled"}],
                "annotations": [
                    {
                        "annotation_level": "warning",
                        "title": "Job cancelled",
                        "path": ".github/workflows/validate.yml",
                        "message": "The job has exceeded the maximum execution time of 45m0s.",
                    }
                ],
            }
        ],
    )
    assert annotated["classification"] == "completed_cancelled_not_green"
    assert annotated["platform_annotated_timeout_cancelled_jobs"] == ["validate (3.15)"]
    job = annotated["jobs"][0]
    assert job["cancellation_classification"] == (
        "platform_annotated_timeout_cancellation_not_a_test_failure"
    )
    assert job["timeout_annotations"][0]["message"].endswith("45m0s.")
    assert annotated["is_green_hosted_observation"] is False
    assert annotated["can_answer_a_not_green_observation"] is False


def test_in_progress_and_success_have_the_conservative_recording_meanings() -> None:
    waiting = chain.classify_run({"id": 8, "status": "in_progress", "conclusion": None})
    assert waiting["classification"] == "in_progress_or_not_completed"
    assert waiting["fetch_would_write_the_completed_run"] is False
    assert waiting["is_evidence_by_itself"] is False
    assert waiting["may_exact_fetch_without_a_green_descendant"] is False

    success = chain.classify_run({"id": 9, "status": "completed", "conclusion": "success"})
    assert success["classification"] == "completed_success_candidate_observation"
    assert success["fetch_would_write_the_completed_run"] is True
    assert success["is_green_hosted_observation"] is False
    assert success["can_answer_a_not_green_observation"] is True
    assert success["may_exact_fetch_without_a_green_descendant"] is True


def test_the_recursive_order_names_the_red_evidence_and_follower_fixed_point() -> None:
    order = chain.recursive_order(45)
    by_id = {row["id"]: row for row in order}
    assert list(by_id) == [
        "validate_content_before_push",
        "push_then_wait_for_completion",
        "not_green_is_disclosed_not_green",
        "red_exact_evidence_waits_for_green_descendant",
        "multi_red_conversion_preserves_same_commit_runs",
        "recording_commit_rebuilds_derived_followers",
        "recording_head_is_the_next_content_problem",
    ]
    red = by_id["red_exact_evidence_waits_for_green_descendant"]
    assert "ci_conversion_execution.py plan" in red["command"]
    assert "--green-sha <green-descendant>" in red["command"]
    assert "ci-receipt-check must fail" in red["rule"]
    assert "before writing any evidence directory" in red["rule"]
    assert "faithful green local validate receipt" in red["rule"]
    assert "unledgered wave-13 rows" in red["rule"]
    batch = by_id["multi_red_conversion_preserves_same_commit_runs"]
    assert "--red <sha>:<run>" in batch["command"]
    assert "--green-run-id <run>" in batch["command"]
    assert "--green-evidence <ancestor-sha>:<run>" in batch["command"]
    assert "without being called red debt" in batch["rule"]
    assert "never collapses" in batch["rule"]
    assert "cannot observe itself" in batch["rule"]
    followers = by_id["recording_commit_rebuilds_derived_followers"]
    assert "make ci-receipt" in followers["command"]
    assert "make paper" in followers["command"]
    assert "itself unobserved" in followers["rule"]
    assert (
        "cannot carry the receipt of its own future"
        in by_id["recording_head_is_the_next_content_problem"]["rule"]
    )


@needs_git_checkout
def test_chain_status_is_offline_facts_not_validation_and_keeps_typed_claims_separate() -> None:
    status = chain.chain_status(ROOT, "HEAD")
    assert status["schema"] == chain.SCHEMA
    assert len(status["commit"]) == 40
    assert status["head"]["state"] in {
        "observed_green",
        "observed_not_green",
        "recording_only_since_green",
        "recording_and_derived_since_green",
        "content_since_green",
        "last_observed_ancestor_not_green",
        "no_observed_ancestor",
    }
    assert status["local_validation"]["state"] in {
        "no_local_receipt",
        "green_local_receipt",
        "red_local_receipt",
        "not_faithful",
        "unreadable",
        "push_gate_unreadable",
    }
    assert "not_a_validation_or_observation" in status
    for row in status["hosted_receipt"]["unrecorded_typed_claims"]:
        assert set(row) == {"run_id", "head_sha", "claimed_conclusion", "claimed_in"}
        assert row["claimed_conclusion"] in {"success", "failure", "cancelled"}


def test_the_makefile_exposes_the_rehearsal_status_and_read_only_run_inspection() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "final-validation-chain-rehearsal" in makefile
    assert "scripts/final_validation_chain.py rehearsal" in makefile
    assert "scripts/final_validation_chain.py status" in makefile
    assert "scripts/final_validation_chain.py run-status --sha" in makefile
    assert "ci-red-green-pair-plan" in makefile
    assert "scripts/ci_receipt.py pair-plan" in makefile
    assert "ci-red-green-pair-rehearsal" in makefile
    assert "scripts/ci_receipt.py pair-rehearsal" in makefile
    assert "ci-red-green-pair-fetch" in makefile
    assert "scripts/ci_receipt.py pair-fetch" in makefile
    assert "ci-red-green-conversion-candidates" in makefile
    assert "scripts/ci_merged_runs.py conversion-candidates" in makefile
    assert "ci-red-green-conversion-rehearsal" in makefile
    assert "scripts/ci_receipt.py conversion-rehearsal" in makefile
    assert "ci-red-green-conversion-fetch" in makefile
    assert "scripts/ci_receipt.py conversion-fetch" in makefile
    assert "ci-conversion-execution-plan" in makefile
    assert "scripts/ci_conversion_execution.py plan" in makefile
    assert "ci-conversion-execution-check" in makefile
    assert "scripts/ci_conversion_execution.py check" in makefile
    assert "ci-conversion-rewrite" in makefile
    assert "scripts/ci_merged_runs.py conversion-rewrite" in makefile
    assert "validate:" in makefile
    validate_block = makefile.split("validate:", 1)[1].split("\n\n", 1)[0]
    assert "final-validation-chain" not in validate_block


@needs_git_checkout
def test_local_receipt_reader_refuses_a_tree_mismatch(tmp_path: Path) -> None:
    sha = chain._git(ROOT, "rev-parse", "HEAD").strip()
    wrong_tree = "0" * 40
    receipt = {
        "schema": "contabench.validate_receipt.v1",
        "commit": sha,
        "tree": wrong_tree,
        "command": json.loads((ROOT / chain.PUSH_GATE_PATH).read_text())["required_command"],
        "rc": 0,
        "clean_before": True,
        "clean_after": True,
    }
    (tmp_path / f"{sha}.json").write_text(chain.render_json(receipt), encoding="utf-8")
    # The reader uses the environment override exactly as integration_gate does.
    import os

    old = os.environ.get(chain.RECEIPTS_ENV)
    os.environ[chain.RECEIPTS_ENV] = str(tmp_path)
    try:
        state = chain.local_validation_state(ROOT, sha)
    finally:
        if old is None:
            os.environ.pop(chain.RECEIPTS_ENV, None)
        else:
            os.environ[chain.RECEIPTS_ENV] = old
    assert state["state"] == "not_faithful"
    assert "the receipt names another tree" in state["problems"]
