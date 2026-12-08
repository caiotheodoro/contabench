"""Offline readiness inventory of the wave-17/wave-18 recursive-CI temporary debt.

No test here fetches a run, treats a ledger projection as exact evidence, calls HEAD green, or
executes conversion. The candidate shape is explicitly synthetic/offline even when its commit is real.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location(
        "_ci_recursive_conversion_readiness",
        ROOT / "scripts" / "ci_recursive_conversion_readiness.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rr = _script()

EXPECTED_ROWS = {
    47768197942: ("09504a5c420927b59f2000d2eb93161a2885635e", "cancelled"),
    47772365625: ("b823061c0995a65e5860593df0f47c6a1d4e9068", "failure"),
    47772389881: ("19052b1aaf351467dbc36d7133398a5d530bf760", "failure"),
    47772756079: ("7026222be07df14c4c2c2214796690e6edd64a3b", "failure"),
    47773681228: ("da1e422615ab8f6c5e7f8fdfdf6851314d2aca30", "failure"),
    47774200532: ("ee5ad6029c195b00841db51e9b30ba8f8b7b3397", "failure"),
    47774715290: ("b7f6c79b4e37315640c36b79d67511d68c2e0423", "failure"),
    47784041335: ("044a3bdc9c753d64544e8a9a2488402a9a3d8eac", "failure"),
    47798101625: ("f3262dd7d06087a5678e30de25e1827ba643b545", "failure"),
    48002921515: ("9766066f84628340ca166e34bd2fb433528c31f4", "failure"),
    48003034027: ("3c8382c8bcaf727a2ae5f82203905ef1ebad8365", "failure"),
    48003573518: ("0bf19557478e3eb8a7eac3ca93247d75632c2ade", "failure"),
    48004477179: ("9c7894bcc3e24d695b8e6cd9fd30b4b2c1ec6eac", "failure"),
    48006515439: ("58f799f0af87c18b384f54e1d93d7e3fa47287a1", "failure"),
    48007450330: ("659868a146f83dd1759a5f92d6cdda4c4d25d739", "failure"),
    48019151562: ("b2dd9d173181e9900c98f48b54b14379d1a1fc51", "failure"),
    48026109057: ("1152e49812b95cd1b975dc381764b83f4c8f17e4", "cancelled"),
}


def test_the_committed_readiness_artifact_is_byte_current() -> None:
    assert rr.check_inventory(ROOT) == []
    artifact = json.loads((ROOT / rr.OUT).read_text(encoding="utf-8"))
    assert artifact == rr.inventory(ROOT)
    assert artifact["schema"] == "contabench.ci_recursive_conversion_readiness.v1"


def test_the_inventory_is_exactly_the_seventeen_unexpired_temporary_rows() -> None:
    data = rr.inventory(ROOT)
    assert data["inventory"]["n_temporary_rows"] == 17
    rows = {row["run_id"]: row for row in data["inventory"]["rows"]}
    assert set(rows) == set(EXPECTED_ROWS)
    for run_id, (sha, conclusion) in EXPECTED_ROWS.items():
        row = rows[run_id]
        assert row["head_sha"] == sha
        assert row["conclusion"] == conclusion
        assert row["typed_prose_claim_present"] is True
        assert row["exact_observation_present"] is False
        assert row["green_strict_descendants_in_committed_receipt"] == []
        assert row["readiness_state"] == "blocked_no_green_strict_descendant_in_committed_receipt"
    assert data["inventory"]["counts_by_conclusion"] == {"cancelled": 2, "failure": 15}
    assert data["overall_readiness"] == {
        "state": "blocked_no_green_strict_descendant_in_committed_receipt",
        "n_rows_blocked": 17,
        "n_rows_with_green_strict_descendant": 0,
        "conversion_executed_by_this_reader": False,
        "ledger_boundary": data["overall_readiness"]["ledger_boundary"],
    }
    assert "2026-12-08T09:53:45Z" in data["overall_readiness"]["ledger_boundary"]


def test_the_successor_claim_is_conversion_scope_but_not_inventory_or_evidence() -> None:
    data = rr.inventory(ROOT)
    boundary = data["recording_boundary_rows"]
    assert boundary["n_claimed_outside_ledger_rows"] == 1
    assert boundary["n_unjustified_ledger_rows"] == 0
    assert boundary["n_rows_in_offline_conversion_scope"] == 18
    (successor,) = boundary["claimed_outside_ledger_rows"]
    assert successor["run_id"] == 48039728855
    assert successor["head_sha"] == "5ad5fa00af7d79d63f162390068572f82b9f7c35"
    assert successor["conclusion"] == "cancelled"
    assert successor["claimed_in"] == "DECISIONS.md D278"
    assert successor["state"] == "waiting_for_a_green_observed_descendant_and_ledger_refresh"
    assert successor["recording_state"] == "waiting_for_lawful_ledger_refresh_and_justification_row"
    assert successor["ledger_projection"]["matrix_shape"] == "unknown_no_ledger_row_yet"
    assert successor["ledger_projection"]["timeout_state"].startswith("unknown_not_inferred")
    assert successor["ledger_projection"]["projection_not_evidence"] is True
    assert "unfinished run is not claimable" in boundary["boundary_rule"]


def test_cancellation_failure_timeout_and_unknown_stay_distinct() -> None:
    rows = {row["run_id"]: row for row in rr.inventory(ROOT)["inventory"]["rows"]}
    assert rows[47768197942]["ledger_projection"]["matrix_shape"] == (
        "one_job_cancelled_one_job_success"
    )
    assert rows[47768197942]["conclusion"] == "cancelled"
    assert rows[48026109057]["ledger_projection"]["matrix_shape"] == "all_jobs_cancelled"
    assert rows[48026109057]["permanent_cancellation_kind"]["holds_now"] is False
    assert rows[48026109057]["permanent_cancellation_kind"]["why_not_or_not_applicable"] == (
        "the ledger lists no later run on the same branch"
    )
    assert rows[47798101625]["conclusion"] == "failure"
    assert rows[47798101625]["ledger_projection"]["matrix_shape"] == (
        "one_job_cancelled_one_job_failure"
    )
    for row in rows.values():
        timeout_state = row["ledger_projection"]["timeout_state"]
        if "cancelled" in row["ledger_projection"]["job_conclusions"].values():
            assert timeout_state.startswith("unknown_not_inferred")
            assert "cancellation is not proof of timeout" in timeout_state
        else:
            assert timeout_state == "not_applicable_no_cancelled_run_or_job_in_projection"
        assert row["ledger_projection"]["unread_detail_state"].startswith("unknown:")
        assert row["ledger_projection"]["projection_not_evidence"] is True
    assert "timeout is never inferred" in rr.inventory(ROOT)["preservation_rule"]


def test_the_offline_candidate_shape_names_all_rows_without_calling_the_candidate_green() -> None:
    synthetic_sha = "f" * 40
    candidate = rr.candidate_readiness(
        ROOT,
        synthetic_sha,
        99999999999,
        synthetic_green_ancestors=rr.merged_runs.ancestors(ROOT, "HEAD"),
    )
    assert candidate["schema"] == "contabench.ci_recursive_conversion_candidate_readiness.v1"
    assert candidate["candidate_not_green_by_this_reader"] is True
    assert candidate["conversion_executed_by_this_reader"] is False
    assert candidate["n_rows"] == 18
    assert candidate["n_exact_fetch_required"] == 18
    assert {row["run_id"] for row in candidate["rows"]} == {*EXPECTED_ROWS, 48039728855}
    assert {row["state"] for row in candidate["rows"]} == {"exact_fetch_required"}
    command = candidate["fetch_command"]
    assert command is not None
    for run_id in (*EXPECTED_ROWS, 48039728855):
        assert f":{run_id}" in command
    assert f"--green-sha {synthetic_sha}" in command
    assert "--green-run-id 99999999999" in command
    assert "faithful local validation receipt" in " ".join(
        candidate["external_green_preconditions_uninspected"]
    )
    assert "completed success" in " ".join(candidate["external_green_preconditions_uninspected"])
