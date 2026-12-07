"""Offline execution planning for recursive CI conversion debt.

The exact rows are integration machinery only. No test here fetches a run, calls a model,
builds `test_frozen`, or treats the synthetic green candidate as validation evidence.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
from history import missing_history

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location(
        "_ci_conversion_execution", ROOT / "scripts" / "ci_conversion_execution.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ce = _script()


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


def _synthetic_plan() -> dict:
    return ce.build_execution_plan(
        ROOT,
        ce._SYNTHETIC_GREEN_SHA,
        99999999999,
        synthetic_green_ancestors=ce.merged_runs.ancestors(ROOT, "HEAD"),
    )


def test_the_wave13_execution_spec_is_exact_and_claims_no_hosted_conclusion() -> None:
    spec = ce.load_spec(ROOT)
    rows = {row["run_id"]: row for row in spec["wave13_reconciled_rows"]}
    assert set(rows) == {
        47671726041,
        47671871545,
        47672325215,
        47674027549,
        47675292161,
        47679986516,
        47684270508,
        47684497671,
    }
    assert rows[47684270508]["head_sha"] == "ea694be1b33eea401d396b765acdb042f9b2c035"
    assert rows[47684270508]["reported_conclusion"] == "cancelled"
    assert rows[47684497671]["head_sha"] == "363b93d6e7a4d7b2abe6421dba21df3982e12ee7"
    assert rows[47684497671]["reported_conclusion"] == "failure"
    assert "not hosted evidence" in spec["what"]
    assert rows[47684270508]["kind"] == "permanent_cancellation"
    assert "Never rewrite the cancellation as failure" in rows[47684270508]["conversion_handling"]
    assert rows[47684497671]["kind"] == "temporary"
    assert "No job log is committed" in rows[47684497671]["basis"]


def test_the_wave14_execution_spec_carries_four_concluded_rows_and_no_pending_row() -> None:
    spec = ce.load_spec(ROOT)
    assert spec["schema"] == "contabench.ci_conversion_execution_combined_spec.v2"
    assert spec["input_files"] == [ce.WAVE13_SPEC, ce.WAVE14_SPEC, ce.WAVE15_SPEC]
    rows = {row["run_id"]: row for row in spec["wave14_reconciled_rows"]}
    assert set(rows) == {47706642379, 47711141770, 47712690157, 47713778590}
    assert rows[47706642379]["head_sha"] == "aadeeee9aa342be125540ff5e3b042f0f8c71706"
    assert rows[47706642379]["reported_conclusion"] == "failure"
    assert rows[47711141770]["head_sha"] == "7f31c489fd79b9d126affe2240fa9790232a950e"
    assert rows[47711141770]["reported_conclusion"] == "cancelled"
    assert rows[47712690157]["head_sha"] == "0c9986f856a2845966bca1be930ed223bc525fe9"
    assert rows[47712690157]["reported_conclusion"] == "cancelled"
    assert rows[47713778590]["head_sha"] == "3619555ef9e5d2508b655d48f6c4734f181ecadf"
    assert rows[47713778590]["reported_conclusion"] == "cancelled"
    assert "maximum execution time" in rows[47713778590]["basis"]
    assert {row["kind"] for row in rows.values()} == {"temporary", "permanent_cancellation"}
    assert rows[47706642379]["kind"] == "temporary"
    assert rows[47713778590]["kind"] == "temporary"
    assert rows[47711141770]["kind"] == "permanent_cancellation"
    assert rows[47712690157]["kind"] == "permanent_cancellation"
    assert "currently has none" in spec["wave14_what"]


def test_the_wave15_execution_spec_records_two_concluded_rows_and_no_pending_row() -> None:
    spec = ce.load_spec(ROOT)
    rows = {row["run_id"]: row for row in spec["wave15_reconciled_rows"]}
    assert set(rows) == {47734172214, 47734792995}
    assert rows[47734172214]["head_sha"] == "6a7a99e6a86fed0992cd0364f3990d3316d35175"
    assert rows[47734172214]["reported_conclusion"] == "cancelled"
    assert rows[47734172214]["kind"] == "temporary"
    assert "never exact evidence" in rows[47734172214]["basis"]
    assert rows[47734792995]["head_sha"] == "54b0094a19412bd0d530a838b23f97907b4a1d1e"
    assert rows[47734792995]["reported_conclusion"] == "failure"
    assert rows[47734792995]["kind"] == "temporary"
    assert "ledger-freshness test" in rows[47734792995]["basis"]
    assert "cancelled" in rows[47734792995]["basis"]
    assert "never exact evidence" in rows[47734792995]["basis"]
    assert spec["pending_rows"] == []
    assert "currently has none" in spec["wave15_what"]
    assert "not hosted evidence" in spec["wave15_what"]


def test_the_execution_self_check_passes_without_calling_head_green() -> None:
    _needs_history()
    result = ce.self_check(ROOT)
    assert result["passed"] is True, result["problems"]
    assert result["n_base_temporary_rows"] == 49
    assert result["n_red_fetch_rows"] == 51
    assert result["uses_synthetic_green_run_id"] == 99999999999
    assert result["pending_rows_in_committed_input"] == 0
    assert result["execution_blocked_by_committed_pending_rows"] == []
    assert "synthetic descendant" in result["what"]


def test_the_concluded_wave15_rows_join_the_exact_batch_without_becoming_evidence() -> None:
    _needs_history()
    plan = _synthetic_plan()
    assert plan["green_candidate"]["not_green_by_this_plan"] is True
    assert plan["base_conversion_rows"]["n_rows"] == 49
    assert plan["base_conversion_rows"]["n_exact_fetch_required"] == 49
    assert plan["n_red_fetch_rows"] == 51
    assert plan["execution_command"] is not None
    assert plan["execution_blocked_by_pending_rows"] == []
    red_ids = {row["run_id"] for row in plan["red_fetch_rows"]}
    for run_id in (
        47641496560,
        47656872124,
        47671726041,
        47671871545,
        47672325215,
        47674027549,
        47675292161,
        47679986516,
        47684497671,
        47688612071,
        47689901615,
        47690584196,
        47691211810,
        47691602468,
        47692152008,
        47700441223,
        47706642379,
        47713778590,
        47734172214,
        47734792995,
    ):
        assert run_id in red_ids
    assert 47684270508 not in red_ids
    assert 47711141770 not in red_ids
    assert 47712690157 not in red_ids
    wave15 = {row["run_id"]: row for row in plan["wave15_reconciled_rows"]}
    assert wave15[47734172214]["state"] == "exact_fetch_required"
    assert wave15[47734792995]["state"] == "exact_fetch_required"
    assert "cancelled run or job" in plan["preservation_rule"]
    assert "failure remains a failure" in plan["preservation_rule"]
    assert "successful run is never passed as red debt" in plan["preservation_rule"]


def test_the_synthetic_command_shape_is_exact() -> None:
    """The synthetic command is offline shape only; it is not permission to fetch or evidence."""
    _needs_history()
    plan = _synthetic_plan()
    assert plan["execution_blocked_by_pending_rows"] == []
    command = plan["execution_command"]
    assert command is not None
    for run_id in (
        47641496560,
        47656872124,
        47671726041,
        47671871545,
        47672325215,
        47674027549,
        47675292161,
        47679986516,
        47684497671,
        47688612071,
        47689901615,
        47690584196,
        47691211810,
        47691602468,
        47692152008,
        47700441223,
        47706642379,
        47713778590,
        47734172214,
        47734792995,
    ):
        assert f":{run_id}" in command
    assert ":47684270508" not in command
    assert ":47711141770" not in command
    assert ":47712690157" not in command
    assert ("--green-evidence 2320a6dffd7be64e7a3c562e557034a5428a214c:47666025729") in command
    assert "--green-run-id 99999999999" in command
    wave13 = {row["run_id"]: row for row in plan["wave13_reconciled_rows"]}
    assert wave13[47684270508]["state"] == "permanent_cancellation_kind_committed"
    wave14 = {row["run_id"]: row for row in plan["wave14_reconciled_rows"]}
    assert wave14[47706642379]["state"] == "exact_fetch_required"
    assert wave14[47713778590]["state"] == "exact_fetch_required"
    assert wave14[47711141770]["state"] == "permanent_cancellation_kind_committed"
    assert wave14[47712690157]["state"] == "permanent_cancellation_kind_committed"


def test_a_pending_row_blocks_another_descendant_but_not_the_exact_candidate_shape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Plant the unresolved mechanism in memory only; committed pending state is replaced for isolation."""
    _needs_history()
    real_load_spec = ce.load_spec
    pending_row = {
        "run_id": 48800000000,
        "head_sha": "0c9986f856a2845966bca1be930ed223bc525fe9",
        "reported_status": "in_progress",
        "basis": "planted in memory only. No conclusion is claimed.",
    }

    def fake_load_spec(root: Path):
        spec = real_load_spec(root)
        spec["pending_rows"] = [pending_row]
        return spec

    monkeypatch.setattr(ce, "load_spec", fake_load_spec)
    head_ancestors = ce.merged_runs.ancestors(ROOT, "HEAD")
    blocked = ce.build_execution_plan(
        ROOT,
        ce._SYNTHETIC_GREEN_SHA,
        99999999999,
        synthetic_green_ancestors=head_ancestors,
    )
    assert blocked["execution_command"] is None
    assert blocked["execution_blocked_by_pending_rows"] == [
        {
            "run_id": 48800000000,
            "head_sha": "0c9986f856a2845966bca1be930ed223bc525fe9",
            "state": "resolution_required_before_execution",
        }
    ]
    assert blocked["pending_rows"][0]["blocks_execution_command"] is True

    pending_row.update(
        head_sha=ce._SYNTHETIC_GREEN_SHA,
        run_id=99999999999,
    )
    candidate = ce.build_execution_plan(
        ROOT,
        ce._SYNTHETIC_GREEN_SHA,
        99999999999,
        synthetic_green_ancestors=head_ancestors,
    )
    assert candidate["pending_rows"][0]["state"] == "answering_green_candidate"
    assert candidate["execution_blocked_by_pending_rows"] == []
    assert candidate["execution_command"] is not None
    assert ":48800000000" not in candidate["execution_command"]


def test_a_candidate_that_is_the_final_wave13_commit_refuses_self_evidence() -> None:
    _needs_history()
    plan = ce.build_execution_plan(
        ROOT,
        "363b93d6e7a4d7b2abe6421dba21df3982e12ee7",
        99999999999,
    )
    wave13 = {row["run_id"]: row for row in plan["wave13_reconciled_rows"]}
    assert wave13[47684497671]["state"] == "refused_self_evidence"
    assert wave13[47684270508]["state"] == "permanent_cancellation_kind_committed"
    red_ids = {row["run_id"] for row in plan["red_fetch_rows"]}
    assert 47684497671 not in red_ids
    assert 47684270508 not in red_ids


def test_the_planner_is_offline_and_the_specs_are_not_manifest_outputs() -> None:
    source = (ROOT / "scripts" / "ci_conversion_execution.py").read_text(encoding="utf-8")
    assert "_gh(" not in source
    assert "urllib" not in source
    assert "write_text" not in source
    wave13 = json.loads((ROOT / ce.WAVE13_SPEC).read_text(encoding="utf-8"))
    wave14 = json.loads((ROOT / ce.WAVE14_SPEC).read_text(encoding="utf-8"))
    wave15 = json.loads((ROOT / ce.WAVE15_SPEC).read_text(encoding="utf-8"))
    assert wave13["schema"] == "contabench.ci_conversion_execution_spec.v2"
    assert wave14["schema"] == "contabench.ci_conversion_execution_wave14_spec.v1"
    assert wave15["schema"] == "contabench.ci_conversion_execution_wave15_spec.v1"
