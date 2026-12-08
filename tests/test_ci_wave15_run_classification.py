"""Wave-15 lane-run classification and justification preparation (D253).

Everything is offline. Ledger rows, prose claims, justifications and green observations are planted in
memory; no test fetches hosted state, writes evidence, builds a split, calls a model or infers green.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
from history import missing_history

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location(
        "_ci_wave15_run_classification", ROOT / "scripts" / "ci_wave15_run_classification.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cw = _script()


def _needs_history() -> None:
    if not (ROOT / ".git").exists():
        pytest.skip("no git history in this copy")
    if (
        subprocess.run(
            ["git", "rev-parse", "--is-shallow-repository"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        == "true"
    ):
        missing_history("this clone is shallow")


def _spec() -> dict:
    return json.loads((ROOT / cw.SPEC).read_text(encoding="utf-8"))


def test_the_committed_boundary_is_exact_and_never_claims_the_pending_run_concluded() -> None:
    spec = cw.load_spec(ROOT)
    rows = {row["run_id"]: row for row in spec["integrated_rows"]}
    assert set(rows) == {
        47718474278,
        47718810530,
        47719236103,
        47719728731,
        47719807482,
        47720801662,
        47721237363,
        47721819519,
        47723097040,
        47723682258,
        47730124607,
        47734172214,
        47734792995,
    }
    assert {row["run_id"] for row in spec["outside_integrated_history_rows"]} == {
        47717606596,
        47721289855,
    }
    assert spec["pending_rows"] == []
    final = rows[47734792995]
    assert final["head_sha"] == "54b0094a19412bd0d530a838b23f97907b4a1d1e"
    assert final["reported_status"] == "completed"
    assert final["reported_conclusion"] == "failure"
    assert final["classification"] == "temporary_recording_debt"
    assert "not hosted evidence" in spec["what"]
    assert "never infers success or validation" in spec["what"]


def test_permanent_candidates_and_temporary_cancellations_are_distinct() -> None:
    spec = cw.load_spec(ROOT)
    rows = {row["run_id"]: row for row in spec["integrated_rows"]}
    candidates = {
        run_id
        for run_id, row in rows.items()
        if row["classification"] == "candidate_permanent_cancellation"
    }
    assert candidates == {47721237363, 47723097040, 47734172214}
    for run_id in candidates:
        assert rows[run_id]["reported_conclusion"] == "cancelled"
        assert rows[run_id]["prepared_justification_kind"] == "cancelled_before_any_job_failed"
        assert all(job["reported_conclusion"] == "cancelled" for job in rows[run_id]["jobs"])
    assert rows[47718810530]["classification"] == "temporary_recording_debt"
    assert rows[47718810530]["reported_conclusion"] == "cancelled"
    assert {job["reported_conclusion"] for job in rows[47718810530]["jobs"]} == {
        "cancelled",
        "success",
    }
    assert rows[47723682258]["classification"] == "temporary_recording_debt"
    assert rows[47723682258]["reported_conclusion"] == "cancelled"
    assert "no later same-branch run" in rows[47723682258]["classification_basis"]
    failures = {run_id for run_id, row in rows.items() if row["reported_conclusion"] == "failure"}
    assert len(failures) == 8
    assert all(
        rows[run_id]["prepared_justification_kind"] == "disclosed_until_first_green_descendant"
        for run_id in failures
    )


def test_the_current_committed_post_refresh_justifications_are_read_exactly() -> None:
    _needs_history()
    report = cw.read(ROOT)
    assert report["problems"] == []
    assert report["check_would_fail"] is False
    by_id = {row["run_id"]: row for row in report["rows"]}
    integrated = {
        47718474278,
        47718810530,
        47719236103,
        47719728731,
        47719807482,
        47720801662,
        47721237363,
        47721819519,
        47723097040,
        47723682258,
        47730124607,
        47734172214,
        47734792995,
    }
    # D289: 47734172214 lost the permanent kind under D288 and is now an exact observation.
    permanent = {47721237363, 47723097040}
    exact = integrated - permanent
    assert {
        run_id
        for run_id, row in by_id.items()
        if row["recording_state"] == "justification_committed"
    } == permanent
    assert {
        run_id
        for run_id, row in by_id.items()
        if row["recording_state"] == "exact_observation_present"
    } == exact
    for run_id in permanent:
        assert by_id[run_id]["justification_kind"] == "cancelled_before_any_job_failed"
    for run_id in exact:
        assert "justification_kind" not in by_id[run_id]
        assert "exact evidence controls the run" in by_id[run_id]["action"]
    assert by_id[47717606596]["recording_state"] == "outside_integrated_history"
    assert by_id[47721289855]["recording_state"] == "outside_integrated_history"
    assert report["prepared_justification_rows"] == []
    assert report["prepared_prose_claim_rows"] == []


def _ledger_row(item: dict) -> dict:
    return {
        "id": item["run_id"],
        "run_number": item["run_id"] % 1000,
        "run_attempt": 1,
        "event": "push",
        "head_branch": item["head_branch"],
        "head_sha": item["head_sha"],
        "status": item.get("reported_status", "completed"),
        "conclusion": item.get("reported_conclusion"),
        "created_at": item["created_at"],
        "html_url": f"https://example.invalid/{item['run_id']}",
        "jobs": [
            {
                "id": job["id"],
                "name": job["name"],
                "status": job["reported_status"],
                "conclusion": job["reported_conclusion"],
                "failed_steps": [],
                "failed_subtarget": None,
                "failed_tests": [],
            }
            for job in item["jobs"]
        ],
    }


def _refreshed_fixture(*, final_conclusion: str = "failure") -> tuple[dict, dict, dict, dict]:
    spec = _spec()
    items = copy.deepcopy(spec["integrated_rows"])
    if final_conclusion != "failure":
        for item in items:
            if item["run_id"] == 47734792995:
                item["reported_conclusion"] = final_conclusion
                for job in item["jobs"]:
                    job["reported_conclusion"] = final_conclusion
    ledger = {
        "fetched_at": "2026-12-07T03:00:00Z",
        "runs": [_ledger_row(item) for item in items],
    }
    receipt = {"observations": []}
    justifications = {"justifications": []}
    claims = {"claims": []}
    return ledger, receipt, justifications, claims


def _classify_with(fixture: tuple[dict, dict, dict, dict]):
    ledger, receipt, justifications, claims = fixture
    return cw.classify(
        ROOT,
        ledger=ledger,
        receipt=receipt,
        justifications=justifications,
        claims=claims,
    )


def test_a_refreshed_ledger_prepares_exact_permanent_and_temporary_rows() -> None:
    _needs_history()
    report = _classify_with(_refreshed_fixture())
    assert report["problems"] == []
    by_id = {row["run_id"]: row for row in report["rows"]}
    assert by_id[47721237363]["recording_state"] == "permanent_cancellation_justification_ready"
    assert by_id[47723097040]["recording_state"] == "permanent_cancellation_justification_ready"
    # The intermediate integrated cancellation is a candidate in the typed input, but while the
    # final head run is a failure row it is still a later same-branch row; the permanent kind holds.
    assert by_id[47734172214]["recording_state"] == "permanent_cancellation_justification_ready"
    assert by_id[47718810530]["recording_state"] == "temporary_justification_ready"
    assert by_id[47723682258]["recording_state"] == "temporary_justification_ready"
    assert by_id[47734792995]["recording_state"] == "temporary_justification_ready"
    prepared = {row["run_id"]: row for row in report["prepared_justification_rows"]}
    assert len(prepared) == 13
    assert prepared[47721237363]["kind"] == "cancelled_before_any_job_failed"
    assert prepared[47723097040]["kind"] == "cancelled_before_any_job_failed"
    assert prepared[47734172214]["kind"] == "cancelled_before_any_job_failed"
    assert prepared[47734792995]["kind"] == "disclosed_until_first_green_descendant"
    assert prepared[47718474278]["kind"] == "disclosed_until_first_green_descendant"
    assert len(report["prepared_prose_claim_rows"]) == 13
    assert all(
        row["claimed_in"] == "DECISIONS.md D253" for row in report["prepared_prose_claim_rows"]
    )
    assert all("make ci-prose-claim-record" in cmd for cmd in report["prose_claim_commands"])
    assert report["check_would_fail"] is True


def test_controlled_claims_make_rows_writable_and_the_writer_never_duplicates() -> None:
    _needs_history()
    ledger, receipt, justifications, _claims = _refreshed_fixture()
    first = cw.classify(
        ROOT,
        ledger=ledger,
        receipt=receipt,
        justifications=justifications,
        claims={"claims": []},
    )
    claims = {"claims": first["prepared_prose_claim_rows"]}
    report = cw.classify(
        ROOT,
        ledger=ledger,
        receipt=receipt,
        justifications=justifications,
        claims=claims,
    )
    assert report["prepared_prose_claim_rows"] == []
    assert len(report["prepared_justification_rows"]) == 13

    class Existing(Exception):
        pass

    # Exercise the writer against a temporary justification file without touching the committed one.
    # The exact write path is classification logic plus JSON append; no network or evidence write occurs.
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        target = tmp / "justifications.json"
        target.write_text(json.dumps(justifications) + "\n", encoding="utf-8")
        original_constant = cw.merged_runs.JUSTIFICATIONS
        original_classify = cw.classify
        try:
            cw.merged_runs.JUSTIFICATIONS = str(target)
            cw.classify = lambda root: report
            dry = cw.write_justifications(ROOT, write=False)
            assert dry["files_written"] == []
            written = cw.write_justifications(ROOT, write=True)
            assert written["files_written"] == [str(target)]
            rows = json.loads(target.read_text(encoding="utf-8"))["justifications"]
            assert len(rows) == 13
            assert len({row["run_id"] for row in rows}) == 13
            assert {row["kind"] for row in rows} == {
                "cancelled_before_any_job_failed",
                "disclosed_until_first_green_descendant",
            }
        finally:
            cw.merged_runs.JUSTIFICATIONS = original_constant
            cw.classify = original_classify


def test_a_green_observed_descendant_does_not_convert_temporary_debt_or_infer_red_evidence() -> (
    None
):
    _needs_history()
    ledger, receipt, justifications, _claims = _refreshed_fixture()
    first = cw.classify(
        ROOT,
        ledger=ledger,
        receipt=receipt,
        justifications=justifications,
        claims={"claims": []},
    )
    claims = {"claims": first["prepared_prose_claim_rows"]}
    # Plant a green observed descendant of HEAD in memory. It is not a log of any red or cancelled run.
    receipt = {
        "observations": [
            {
                "commit": "54b0094a19412bd0d530a838b23f97907b4a1d1e",
                "green_on_every_matrix_interpreter": True,
                "run": {"id": 49999999999, "created_at": "2026-12-07T04:00:00Z"},
            }
        ]
    }
    report = cw.classify(
        ROOT,
        ledger=ledger,
        receipt=receipt,
        justifications=justifications,
        claims=claims,
    )
    by_id = {row["run_id"]: row for row in report["rows"]}
    assert by_id[47718474278]["recording_state"] == "temporary_debt_expired_exact_evidence_required"
    assert "not the red log" in by_id[47718474278]["action"]
    assert by_id[47721237363]["recording_state"] == "permanent_cancellation_justification_ready"
    expired = [row for row in report["prepared_justification_rows"] if row["run_id"] == 47718474278]
    assert expired == []


def test_a_successful_ledger_row_cannot_recolor_the_typed_failure_or_become_red_debt() -> None:
    _needs_history()
    report = _classify_with(_refreshed_fixture(final_conclusion="success"))
    by_id = {row["run_id"]: row for row in report["rows"]}
    assert by_id[47734792995]["recording_state"] == "ledger_disagrees_with_boundary"
    assert by_id[47734792995]["ledger_conclusion"] == "success"
    assert "exact run record control" in by_id[47734792995]["action"]
    assert report["problems"]
    assert all(row["run_id"] != 47734792995 for row in report["prepared_justification_rows"])
    assert all(row["run_id"] != 47734792995 for row in report["prepared_prose_claim_rows"])


def test_a_pending_input_is_classified_only_from_the_refreshed_ledger(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Plant the pending mechanism in memory; the committed boundary's final run is already concluded."""
    _needs_history()
    committed = _spec()
    planted = copy.deepcopy(committed)
    final = next(row for row in planted["integrated_rows"] if row["run_id"] == 47734792995)
    planted["integrated_rows"] = [
        row for row in planted["integrated_rows"] if row["run_id"] != 47734792995
    ]
    pending = copy.deepcopy(final)
    pending.pop("reported_conclusion")
    pending.pop("prepared_justification_kind")
    pending["reported_status"] = "in_progress"
    pending["classification"] = "pending_no_conclusion"
    pending["classification_basis"] = "planted in memory only: no run conclusion is claimed"
    planted["pending_rows"] = [pending]
    monkeypatch.setattr(cw, "load_spec", lambda root: planted)

    report = _classify_with(_refreshed_fixture())
    by_id = {row["run_id"]: row for row in report["rows"]}
    assert by_id[47734792995]["resolved_from_pending_input"] is True
    assert by_id[47734792995]["input_classification"] == "temporary_recording_debt"
    assert by_id[47734792995]["recording_state"] == "temporary_justification_ready"

    report_success = _classify_with(_refreshed_fixture(final_conclusion="success"))
    success_row = {row["run_id"]: row for row in report_success["rows"]}[47734792995]
    assert success_row["recording_state"] == "ledger_reports_success_no_red_debt"
    assert "never validation evidence" in success_row["action"]
    assert all(
        row["run_id"] != 47734792995 for row in report_success["prepared_justification_rows"]
    )


def test_the_protocol_makefile_and_orientation_name_the_controlled_path() -> None:
    protocol = (ROOT / "docs" / "CI_RECEIPT.md").read_text(encoding="utf-8")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    issues = (ROOT / "ISSUES.md").read_text(encoding="utf-8")
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert "ci_wave15_run_classification.py" in protocol
    assert "never the red run's log" in protocol
    assert "ci-wave15-run-classification-check" in makefile
    assert "ci-wave15-write-justifications" in makefile
    validate_block = makefile.split("validate:", 1)[1].split("\n\n", 1)[0]
    assert "ci-wave15" not in validate_block
    assert "data/integration/ci_wave15_run_boundaries.json" in agents
    assert "47734792995" in issues
    assert "## 2026-12-07 — D253:" in decisions
