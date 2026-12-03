"""What the committed statute-mutant report says, and that it is one whole run on a named tree.

`data/manifests/statute_mutants_report.json` is written by `scripts/statute_mutants.py`. The
tests here read that file. They are not run on a mutant (`REPORT_TESTS` in the script): on a
copy of the tree they would judge the report of the run before, and they state nothing about
the engine. The tests that state what the engine does are in `tests/test_statute_mutants.py`
and `tests/test_regeneration_only_mutants.py`.

The check of the recheck file (`data/manifests/statute_mutants_regeneration_only.json`) is here
too since D103. It was a test of `tests/test_regeneration_only_mutants.py`, a file the recheck
runs, so the recheck could record its own check. This file is not run by the recheck or on any
mutant. The tests of the mode itself build files of their own and are in
`tests/test_regeneration_only_manifest.py`.

Whether the report is of the files as they are now is not tested here. `scripts/statute_mutants.py
--check` says so and names what changed; a test of it would fail on every commit that adds a
test, and a new run takes over an hour (`ISSUES.md` 21, `DECISIONS.md` D089).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data/manifests/statute_mutants_report.json"
RULE_TESTS = "tests/test_regeneration_only_mutants.py::"
# Listed under `killed_only_by_regeneration_gate` by the run of D063 (nine) or of D073 (seven).
ONCE_ONLY_A_REGENERATION_GATE = ("M01", "M14", "M19", "M22", "M36", "M37", "M38", "M41", "M48")


def _script():
    spec = importlib.util.spec_from_file_location(
        "statute_mutants", ROOT / "scripts/statute_mutants.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_report_is_of_this_mutant_list_and_every_survivor_is_closed_or_explained() -> None:
    script = _script()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["mutants_sha256"] == script.mutants_sha256(), "rerun `make statute-mutants`"
    assert [r["id"] for r in report["rows"]] == [m[0] for m in script.MUTANTS]
    assert report["survivors"] == [
        r["id"] for r in report["rows"] if not r["killed_by_behaviour_test"]
    ]
    assert set(report["tests_not_run"]) == set(script.TESTS_NOT_RUN)
    assert report["splits_generated_by_the_tests_run"] == ["dev", "val_cal"]
    # M15 cannot change an answer; the test below asserts why. It is the one survivor that is
    # explained and not closed.
    explained = ["M15"]
    recheck = report.get("recheck_of_survivors")
    if recheck is None:
        # The run was made on a tree that already holds the closing tests of this file.
        assert report["survivors"] == explained
    else:
        # The run predates tests of this file; every other survivor fails one since the recheck.
        assert set(recheck["behaviour_tests_failing"]) == set(report["survivors"])
        assert recheck["still_surviving"] == explained
        for mid, tests in recheck["behaviour_tests_failing"].items():
            assert mid in explained or any(
                t.startswith("tests/test_statute_mutants.py::") for t in tests
            )
    # A mutant that only a regeneration gate catches is not reported as pinned.
    only_regeneration = [
        r["id"]
        for r in report["rows"]
        if r["behaviour_tests_failing"]
        and set(r["behaviour_tests_failing"]) <= set(script.REGENERATION_GATES)
    ]
    assert report["killed_only_by_regeneration_gate"] == only_regeneration
    assert report["n_killed_only_by_regeneration_gate"] == len(only_regeneration)
    assert report["n_killed_by_behaviour_test"] + report["n_survived"] == report["n_mutants"]
    assert report["regeneration_gates"] == list(script.REGENERATION_GATES)
    assert "recheck_of_survivors" in report or "full_suite_run_on" in report
    if "full_suite_run_on" in report:
        # Survivors and regeneration-only kills are statements about the whole suite.
        for row in report["rows"]:
            if row["id"] in report["survivors"] + only_regeneration:
                assert row["decided_at"] == "full_suite", row["id"]
            else:
                # Every other kill names at least one test that is not a comparison with
                # committed output.
                assert set(row["behaviour_tests_failing"]) - set(script.REGENERATION_GATES)
    by_kind = report["by_kind"]
    assert sum(cell["mutants"] for cell in by_kind.values()) == report["n_mutants"]
    assert sum(cell["survived"] for cell in by_kind.values()) == report["n_survived"]
    assert sum(cell["killed_only_by_regeneration_gate"] for cell in by_kind.values()) == len(
        only_regeneration
    )
    for row in report["rows"]:
        # A control failure is never counted as a kill, and a row does not hide one.
        assert not set(row["behaviour_tests_failing"]) & set(
            report["control_failures_not_counted_as_kills"]
        )
        assert not set(row["behaviour_tests_failing"]) & set(report["tests_not_run"])


def test_report_names_the_tree_it_was_run_on_and_hashes_the_suite() -> None:
    script = _script()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    run_on = report["run_on"]
    assert re.fullmatch(r"[0-9a-f]{40}", run_on["commit"])
    # A run on files that differ from the commit it names is not a run on that commit.
    assert run_on["tracked_files_changed"] == []
    suite = report["suite_file_sha256"]
    assert all(rel.startswith(("src/contabench/", "tests/")) for rel in suite)
    assert set(script.MUTATED_FILES) <= set(suite)
    assert set(script.ENGINE_TESTS) <= set(suite)
    assert "tests/test_statute_mutants_report.py" in suite
    for rel, sha in report["mutated_file_sha256"].items():
        assert suite[rel] == sha
    assert report["not_compared_by_check"] == script.NOT_COMPARED
    assert report["pytest_processes_at_a_time"] >= 1
    assert "recheck_of_survivors" not in report, "a recheck is not a run: rerun in full"
    assert report["full_suite_run_on"]


def test_no_mutant_is_killed_only_by_a_regeneration_gate_and_the_once_listed_fail_a_rule() -> None:
    # The closing condition of `ISSUES.md` 21 for this part, read from a full run and not from
    # a recheck of a list. If a later run lists a mutant here, that is a finding: write it down
    # in the issue and change this test in the same entry.
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["killed_only_by_regeneration_gate"] == []
    assert report["n_killed_only_by_regeneration_gate"] == 0
    rows = {r["id"]: r for r in report["rows"]}
    for mid in ONCE_ONLY_A_REGENERATION_GATE:
        row = rows[mid]
        assert row["decided_at"] == "engine_tests", mid
        assert any(t.startswith(RULE_TESTS) for t in row["behaviour_tests_failing"]), mid


def test_no_control_failure_is_a_test_that_reads_the_report() -> None:
    # The recheck of D085 recorded its own reader as a control failure, because it was made
    # while the file it writes was behind. A run cannot record that again.
    script = _script()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    recorded = report["control_failures_not_counted_as_kills"] + [
        t
        for row in report["rows"]
        for t in row["behaviour_tests_failing"] + row["byte_gates_failing"]
    ]
    for test in recorded:
        assert not test.startswith(script.REPORT_TESTS), test


def test_recheck_file_is_absent_or_one_this_script_wrote_for_the_committed_report() -> None:
    # While the report lists no mutant under `killed_only_by_regeneration_gate` there is no
    # recheck file (D074's reversal clause, D089). While it lists one, the file is of that
    # report, names a rule test of this tree for every row and holds no outcome of a test the
    # recheck does not run (D103). Hashes of test files are not compared here:
    # `scripts/statute_mutants.py --check` reports a recheck made on other files.
    script = _script()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    recheck = None
    if script.REGENERATION_ONLY.exists():
        recheck = json.loads(script.REGENERATION_ONLY.read_text(encoding="utf-8"))
    assert script.regeneration_only_problems(recheck, report) == []
    if recheck is not None:
        assert recheck["report_sha256"] == hashlib.sha256(REPORT.read_bytes()).hexdigest(), (
            "the recheck is of another report: rerun `make statute-mutants-regeneration-only`"
        )
