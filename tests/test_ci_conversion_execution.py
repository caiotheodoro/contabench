"""Offline execution planning for the wave-13 recursive CI conversion debt.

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


def test_the_execution_self_check_passes_without_calling_head_green() -> None:
    _needs_history()
    result = ce.self_check(ROOT)
    assert result["passed"] is True, result["problems"]
    assert result["n_base_temporary_rows"] == 50
    assert result["n_red_fetch_rows"] == 50
    assert result["uses_synthetic_green_run_id"] == 99999999999
    assert "synthetic descendant" in result["what"]


def test_the_execution_plan_names_every_exact_row_and_preserves_cancellation() -> None:
    _needs_history()
    plan = ce.build_execution_plan(
        ROOT,
        ce._SYNTHETIC_GREEN_SHA,
        99999999999,
        synthetic_green_ancestors=ce.merged_runs.ancestors(ROOT, "HEAD"),
    )
    assert plan["green_candidate"]["not_green_by_this_plan"] is True
    assert plan["base_conversion_rows"]["n_rows"] == 50
    assert plan["base_conversion_rows"]["n_exact_fetch_required"] == 50
    assert plan["n_red_fetch_rows"] == 50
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
        47711141770,
        47712690157,
    ):
        assert f":{run_id}" in command
    assert ":47684270508" not in command
    assert ("--green-evidence 2320a6dffd7be64e7a3c562e557034a5428a214c:47666025729") in command
    assert "--green-run-id 99999999999" in command
    wave13 = {row["run_id"]: row for row in plan["wave13_reconciled_rows"]}
    assert wave13[47684270508]["reported_conclusion"] == "cancelled"
    assert wave13[47684497671]["reported_conclusion"] == "failure"
    assert wave13[47684270508]["state"] == "permanent_cancellation_kind_committed"
    assert {row["state"] for row in wave13.values()} == {
        "exact_fetch_required",
        "permanent_cancellation_kind_committed",
    }
    assert "cancelled run or job" in plan["preservation_rule"]
    assert "failure remains a failure" in plan["preservation_rule"]
    assert "successful run is never passed as red debt" in plan["preservation_rule"]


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
    assert ":47684497671" not in plan["execution_command"]
    assert ":47684270508" not in plan["execution_command"]


def test_the_wave14_superseded_cancellation_claims_have_exact_provenance() -> None:
    claims = {
        row["run_id"]: row
        for row in json.loads((ROOT / "data/manifests/ci_evidence/prose_claims.json").read_text())[
            "claims"
        ]
    }
    assert claims[47711141770]["claimed_conclusion"] == "cancelled"
    assert claims[47711141770]["claimed_in"] == "DECISIONS.md D240"
    assert claims[47712690157]["head_sha"] == "0c9986f856a2845966bca1be930ed223bc525fe9"
    assert claims[47712690157]["claimed_conclusion"] == "cancelled"
    assert claims[47712690157]["claimed_in"] == "DECISIONS.md D241"


def test_the_planner_is_offline_and_the_spec_is_not_a_manifest_output() -> None:
    source = (ROOT / "scripts" / "ci_conversion_execution.py").read_text(encoding="utf-8")
    assert "_gh(" not in source
    assert "urllib" not in source
    assert "write_text" not in source
    assert (ROOT / "data/integration/ci_conversion_execution_wave13.json").is_file()
    data = json.loads((ROOT / ce.SPEC).read_text(encoding="utf-8"))
    assert data["schema"] == "contabench.ci_conversion_execution_spec.v2"
