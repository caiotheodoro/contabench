"""What the committed statute-mutant report says, and that it is one whole run on a named tree.

`data/manifests/statute_mutants_report.json` is written by `scripts/statute_mutants.py`. The
tests here read that file. They are not run on a mutant (`REPORT_TESTS` in the script): on a
copy of the tree they would judge the report of the run before, and they state nothing about
the engine. The tests that state what the engine does are in `tests/test_statute_mutants.py`
and `tests/test_regeneration_only_mutants.py`.

The check of the recheck file (`data/manifests/statute_mutants_regeneration_only.json`) is here
too since D106. It was a test of `tests/test_regeneration_only_mutants.py`, a file the recheck
runs, so the recheck could record its own check. This file is not run by the recheck or on any
mutant. The tests of the mode itself build files of their own and are in
`tests/test_regeneration_only_manifest.py`.

Whether the report is of the files as they are now is not tested here. `scripts/statute_mutants.py
--check` says so and names what changed; a test of it would fail on every commit that adds a
test, and a new run takes over an hour (`ISSUES.md` 21, `DECISIONS.md` D089).

Since D105 a change to this file does not make the report stale: no test here is run on a
mutant, so none can be in a row. The second half of the file holds that rule and its limits on
small trees of its own, and holds `data/manifests/statute_mutants_freshness.json` and
`data/manifests/statute_mutants_report_origin.json` to the report they name. Those tests do not
compare the freshness file with the tree either, for the reason above: they fail when it names
another report or lists a file that does not differ, and not when a later commit adds one.
The paper-roadmap provenance tests are here for the same reason: they are tests about the
adoption record, not tests run on a mutant, and adding them must not turn a byte-identical
report into a weaker one without naming the never-run exception.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from history import missing_history

ROOT = Path(__file__).resolve().parents[1]

needs_git_checkout = pytest.mark.skipif(
    not (ROOT / ".git").exists(),
    reason="a copy without .git cannot read HEAD or history",
)
REPORT = ROOT / "data/manifests/statute_mutants_report.json"
FRESHNESS = ROOT / "data/manifests/statute_mutants_freshness.json"
ORIGIN = ROOT / "data/manifests/statute_mutants_report_origin.json"
THIS_FILE = "tests/test_statute_mutants_report.py"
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


M15_RULE_FILE = "tests/test_statute_mutants.py"
M15_RULE_TEST = "test_the_2026_offset_never_exceeds_the_pis_cofins_due_where_the_cap_binds"


def report_predates_the_m15_test(report: dict) -> bool:
    """True when the run's copy of the file that states M15's rule (D165) is not this tree's.

    The test exists in this tree; a run whose hash of the file equals this tree's ran it, and on
    such a run M15 is not a survivor.
    """
    here = hashlib.sha256((ROOT / M15_RULE_FILE).read_bytes()).hexdigest()
    return report["suite_file_sha256"].get(M15_RULE_FILE) != here


def test_the_m15_rule_test_is_in_the_tree_and_the_report_lists_m15_only_if_it_predates_it() -> None:
    assert f"def {M15_RULE_TEST}(" in (ROOT / M15_RULE_FILE).read_text(encoding="utf-8")
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    if "M15" in report["survivors"]:
        assert report_predates_the_m15_test(report)


def _m15_packet_script():
    spec = importlib.util.spec_from_file_location(
        "m15_offset_cap", ROOT / "scripts/m15_offset_cap.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_committed_report_is_the_all_killed_report_and_m15_kill_is_behavioural() -> None:
    """Pin the state the repaired prose quotes; a later survivor is a finding, not prose debt."""
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["survivors"] == []
    assert report["n_survived"] == 0
    assert report["n_killed_by_behaviour_test"] == report["n_mutants"]
    row = next(r for r in report["rows"] if r["id"] == "M15")
    assert row["killed_by_behaviour_test"] is True
    assert f"{M15_RULE_FILE}::{M15_RULE_TEST}" in row["behaviour_tests_failing"]
    assert not set(row["behaviour_tests_failing"]) & set(
        report["control_failures_not_counted_as_kills"]
    )


def test_m15_manifest_report_status_is_read_from_the_committed_artifacts() -> None:
    manifest = json.loads((ROOT / "data/manifests/m15_offset_cap.json").read_text(encoding="utf-8"))
    evidence = manifest["statute_mutant_report"]
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    freshness = json.loads(FRESHNESS.read_text(encoding="utf-8"))
    adoption = json.loads(
        (ROOT / "data/manifests/statute_report_adoption.json").read_text(encoding="utf-8")
    )
    row = next(r for r in report["rows"] if r["id"] == "M15")
    assert evidence["run_on"] == report["run_on"]
    assert evidence["survivors"] == report["survivors"]
    assert evidence["n_mutants"] == report["n_mutants"]
    assert evidence["n_killed_by_behaviour_test"] == report["n_killed_by_behaviour_test"]
    assert evidence["n_control_failures_not_counted_as_kills"] == len(
        report["control_failures_not_counted_as_kills"]
    )
    assert evidence["m15_row"]["killed_by_behaviour_test"] == row["killed_by_behaviour_test"]
    assert evidence["m15_row"]["behaviour_tests_failing"] == row["behaviour_tests_failing"]
    assert evidence["freshness_state"] == freshness["state"]
    assert evidence["adoption_hash_state"] == adoption["hash_state"]
    assert evidence["adoption_evidence_class"] == adoption["evidence_class"]


def test_m15_prose_distinguishes_superseded_survivor_reports_from_the_committed_report() -> None:
    issues = (ROOT / "ISSUES.md").read_text(encoding="utf-8")
    audit = (ROOT / "docs/ADVERSARIAL_AUDIT.md").read_text(encoding="utf-8")
    packet = (ROOT / "docs/M15_OFFSET_CAP_PACKET.md").read_text(encoding="utf-8")
    script_text = (ROOT / "scripts/m15_offset_cap.py").read_text(encoding="utf-8")
    for text in (issues, packet, script_text):
        assert "the committed report still lists it until a full run" not in text
        assert "still lists M15 as a survivor; only a full run" not in text
        assert "The committed statute-mutant report is of an earlier tree" not in text
    assert "older bullets are retained as history" in issues
    assert "older survivor reports are superseded history" in issues
    assert "mutation-run notes below are dated history" in audit
    assert "Earlier reports that listed M15 as a survivor are superseded" in packet
    # The kill of the planted mutant closes none of the legal or professional questions.
    assert "four questions for a tax professional are open" in issues
    assert "No professional has read the questions" in packet
    for qid in ("Q1", "Q2", "Q3", "Q4"):
        assert f"**{qid}.**" in packet


def test_m15_packet_rendering_follows_a_planted_old_survivor_report() -> None:
    script = _m15_packet_script()
    manifest = json.loads((ROOT / "data/manifests/m15_offset_cap.json").read_text(encoding="utf-8"))

    old = json.loads(json.dumps(manifest))
    evidence = old["statute_mutant_report"]
    evidence["survivors"] = ["M15"]
    evidence["n_survived"] = 1
    evidence["n_killed_by_behaviour_test"] = evidence["n_mutants"] - 1
    evidence["m15_row"]["killed_by_behaviour_test"] = False
    evidence["m15_row"]["behaviour_tests_failing"] = []
    rendered_old = script.render(old)
    assert "This committed report itself lists M15 as a survivor" in rendered_old
    assert "do not describe it as the all-killed report" in rendered_old
    assert "Earlier reports that listed M15 as a survivor are superseded" not in rendered_old

    inconsistent = json.loads(json.dumps(manifest))
    inconsistent["statute_mutant_report"]["m15_row"]["killed_by_behaviour_test"] = False
    rendered_inconsistent = script.render(inconsistent)
    assert "read the report itself before quoting it" in rendered_inconsistent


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
    # M15 cannot change the answer of a generated item; a test of tests/test_statute_mutants.py
    # asserts why. Since D165 another test there states its rule where the cap binds, so a run
    # of a tree that holds that test does not list M15. A report that lists it is of a tree
    # whose copy of that file is not the one here (D165).
    explained = ["M15"] if report_predates_the_m15_test(report) else []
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


# --- what does not make a report stale, and the freshness file (D105) ---------------------------
# The trees below are built in a temporary directory; no committed report is read by the first
# five tests.

PASSING = "def test_nothing() -> None:\n    pass\n"
FAILING = "def test_fails() -> None:\n    raise AssertionError\n"


def _small_tree(tmp_path: Path, script, never_run: bool = True) -> Path:
    """The six mutated files, this file's name and one other test, with a report of their hashes."""
    for rel in (*script.MUTATED_FILES, THIS_FILE, "tests/test_a.py"):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if (ROOT / rel).exists() and rel != THIS_FILE:
            shutil.copyfile(ROOT / rel, target)
        else:
            target.write_text(PASSING, encoding="utf-8")
    report = {
        "mutants_sha256": script.mutants_sha256(),
        "mutated_file_sha256": script.mutated_file_sha256(tmp_path),
        "suite_file_sha256": script.suite_file_sha256(tmp_path),
        "tests_not_run": dict(script.TESTS_NOT_RUN_WHY) if never_run else {},
        "killed_only_by_regeneration_gate": [],
        "survivors": ["M15"],
        "run_on": {"commit": "0" * 40, "tracked_files_changed": []},
    }
    path = tmp_path / script.REPORT.relative_to(ROOT)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def test_a_change_to_a_file_never_run_on_a_mutant_is_named_and_does_not_make_the_report_stale(
    tmp_path: Path,
) -> None:
    script = _script()
    assert script.NEVER_RUN_FILES == (THIS_FILE,)
    _small_tree(tmp_path, script)
    assert script.report_differences(tmp_path) == ([], [])
    assert script.freshness(tmp_path)["state"] == "current"
    (tmp_path / THIS_FILE).write_text(PASSING + "\n# edited after the run\n", encoding="utf-8")
    assert script.report_differences(tmp_path) == ([], [f"{THIS_FILE} changed"])
    assert script.report_staleness(tmp_path) == []
    record = script.freshness(tmp_path)
    assert record["state"] == "current_but_for_files_never_run_on_a_mutant"
    assert record["differ_and_are_never_run_on_a_mutant"] == [f"{THIS_FILE} changed"]
    assert record["differ_and_make_the_report_stale"] == []
    # Removed altogether: still no test of it in any row.
    (tmp_path / THIS_FILE).unlink()
    assert script.report_differences(tmp_path) == ([], [f"{THIS_FILE} was removed"])
    # Any other test file makes the report stale as before, and both kinds are named.
    (tmp_path / "tests/test_a.py").write_text(FAILING, encoding="utf-8")
    assert script.report_differences(tmp_path) == (
        ["tests/test_a.py changed"],
        [f"{THIS_FILE} was removed"],
    )
    assert script.freshness(tmp_path)["state"] == "behind"


def test_the_exemption_needs_the_run_to_have_left_the_file_out_and_the_file_to_parse(
    tmp_path: Path,
) -> None:
    script = _script()
    # A report of a run that did not leave the file out (no `tests_not_run` entry for it): its
    # rows could name a test of the file, so a change is stale.
    _small_tree(tmp_path / "ran_it", script, never_run=False)
    (tmp_path / "ran_it" / THIS_FILE).write_text(FAILING, encoding="utf-8")
    assert script.report_differences(tmp_path / "ran_it") == ([f"{THIS_FILE} changed"], [])
    # A file pytest cannot collect stops the control and every mutant: not exempt.
    _small_tree(tmp_path / "broken", script)
    (tmp_path / "broken" / THIS_FILE).write_text("def test_x( -> None:\n", encoding="utf-8")
    assert script.report_differences(tmp_path / "broken") == ([f"{THIS_FILE} changed"], [])
    assert script.freshness(tmp_path / "broken")["state"] == "behind"
    # A file of which one test is deselected by name is run on a mutant: never exempt.
    for entry in script.TESTS_NOT_RUN:
        rel, sep, _name = entry.partition("::")
        assert not sep or rel not in script.NEVER_RUN_FILES


def test_pytest_runs_no_test_of_a_file_left_out_as_a_whole_and_stops_on_one_it_cannot_collect(
    tmp_path: Path,
) -> None:
    # The claim the exemption rests on, shown with the function a run uses.
    script = _script()
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_a.py").write_text(FAILING, encoding="utf-8")
    (tmp_path / THIS_FILE).write_text(FAILING + FAILING.replace("test_fails", "test_too"), "utf-8")
    assert script._pytest(tmp_path, ()) == ["tests/test_a.py::test_fails"]
    # Why the file has to parse: a collection error is in the output of every run.
    (tmp_path / THIS_FILE).write_text("def test_x( -> None:\n", encoding="utf-8")
    failed = script._pytest(tmp_path, ())
    assert THIS_FILE in failed and any(f.startswith("pytest exited 2") for f in failed)


def test_the_recheck_mode_cannot_name_the_test_that_reads_its_own_file(tmp_path: Path) -> None:
    # `--regeneration-only` calls `_pytest` with the engine test files and the regeneration
    # gates deselected. The test that reads the file the mode writes is deselected in every
    # call, so it cannot be recorded as the test that states a mutant's rule. Since D106 that
    # name is a retired one (no test of the tree has it) and the copies of a recheck run do not
    # hold the file either; this test still holds the deselection by name.
    script = _script()
    rel, _, name = script.RECHECK_TEST.partition("::")
    assert rel in script.ENGINE_TESTS and script.RECHECK_TEST in script.TESTS_NOT_RUN
    (tmp_path / "tests").mkdir()
    (tmp_path / rel).write_text(
        FAILING.replace("test_fails", name) + FAILING.replace("test_fails", "test_a_rule"),
        encoding="utf-8",
    )
    assert script._pytest(tmp_path, script.ENGINE_TESTS, script.REGENERATION_GATES) == [
        f"{rel}::test_a_rule"
    ]


def test_origin_file_is_held_to_the_report_it_names(tmp_path: Path) -> None:
    script = _script()
    path = _small_tree(tmp_path, script)
    origin = tmp_path / script.ORIGIN.relative_to(ROOT)
    assert script.origin_problems(tmp_path) == []
    assert script.freshness(tmp_path)["report_origin"] is None
    origin.write_text(
        json.dumps({"report_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}), "utf-8"
    )
    assert script.origin_problems(tmp_path) == []
    assert script.freshness(tmp_path)["report_origin"]["names_this_report"] is True
    # A later run replaces the report: the origin file describes one that is gone.
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert "delete the file" in script.origin_problems(tmp_path)[0]
    assert script.freshness(tmp_path)["report_origin"]["names_this_report"] is False
    # The freshness file is compared whole with what the tree gives.
    fresh = tmp_path / script.FRESHNESS.relative_to(ROOT)
    assert script.freshness_problems(tmp_path) == ["no freshness file: run with --freshness"]
    fresh.write_text(json.dumps(script.freshness(tmp_path)), encoding="utf-8")
    assert script.freshness_problems(tmp_path) == []
    (tmp_path / "tests/test_a.py").write_text(FAILING, encoding="utf-8")
    assert script.freshness_problems(tmp_path) == [
        "it is not what this tree gives: run with --freshness"
    ]


def test_committed_freshness_and_origin_files_name_the_committed_report() -> None:
    # Not a comparison with the tree (see the docstring): a later commit that adds a test is
    # reported by `--check`, not here.
    script = _script()
    report_sha = hashlib.sha256(REPORT.read_bytes()).hexdigest()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    record = json.loads(FRESHNESS.read_text(encoding="utf-8"))
    assert record["report_sha256"] == report_sha, "run `make statute-mutants-freshness`"
    assert record["run_on"] == report["run_on"]
    assert record["survivors"] == report["survivors"]
    assert report["survivors"] == (["M15"] if report_predates_the_m15_test(report) else [])
    assert record["killed_only_by_regeneration_gate"] == []
    assert record["not_compared"] == script.NOT_COMPARED
    assert set(record) == set(script.freshness())
    stale = record["differ_and_make_the_report_stale"]
    never_run = record["differ_and_are_never_run_on_a_mutant"]
    assert record["state"] == (
        "behind"
        if stale
        else "current_but_for_files_never_run_on_a_mutant"
        if never_run
        else "current"
    )
    # It never lists a difference the tree does not have, and never calls a file exempt that
    # the report or the script does not leave out.
    now_stale, now_never_run = script.report_differences()
    assert set(stale) <= set(now_stale), "run `make statute-mutants-freshness`"
    assert set(never_run) <= set(now_never_run), "run `make statute-mutants-freshness`"
    assert set(record["never_run_on_a_mutant"]) <= set(script.NEVER_RUN_FILES)
    assert set(record["never_run_on_a_mutant"]) <= set(report["tests_not_run"])
    if ORIGIN.exists():
        origin = json.loads(ORIGIN.read_text(encoding="utf-8"))
        assert origin["report_sha256"] == report_sha, (
            "the report was replaced: delete the origin file or write the new origin"
        )
        assert record["report_origin"]["names_this_report"] is True
        assert origin["copied_byte_for_byte"] is True
        # An imported report is of the commit the origin file says the run was made on.
        assert origin["checked_at_import"]["scratch_clone_head"] == report["run_on"]["commit"]
    else:
        assert record["report_origin"] is None


def test_recheck_file_is_absent_or_one_this_script_wrote_for_the_committed_report() -> None:
    # While the report lists no mutant under `killed_only_by_regeneration_gate` there is no
    # recheck file (D074's reversal clause, D089). While it lists one, the file is of that
    # report, names a rule test of this tree for every row and holds no outcome of a test the
    # recheck does not run (D106). Hashes of test files are not compared here:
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


# --- the recheck mode run for real in scratch copies (D124) -------------------------------------
#
# These tests are here and not in `tests/test_regeneration_only_manifest.py` because that file
# is run on mutants in stage 2 of a full run and is hashed into the report: a test added there
# makes the committed report stale, and a run takes over an hour. This file is never run on a
# mutant (D105). None of the tests below starts a pytest process or needs a git checkout.


def _exercise():
    spec = importlib.util.spec_from_file_location(
        "regeneration_only_exercise", ROOT / "scripts/regeneration_only_exercise.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_line_printed_for_a_mutant_says_killed_only_for_an_outcome_the_recheck_can_have() -> (
    None
):
    # Until D124 the mode printed `killed` for any line that was not a control failure, a
    # pytest crash line included, and refused the file only at the end of the run.
    script = _script()
    gate = "tests/test_rfb_receipt.py::test_receipt_is_for_the_current_engine_and_pinned_rfb_commit"
    rule = RULE_TESTS + "test_cbs_rounds_half_even_on_an_exact_half_centavo"
    progress = script.regeneration_only_progress
    assert progress([gate], [gate, rule]) == "killed"
    assert progress([gate], [gate]) == "STILL ONLY A REGENERATION GATE"
    assert progress([], []) == "STILL ONLY A REGENERATION GATE"
    for impossible in (
        "pytest exited 3: no tests ran",
        "tests/test_t2_stepdown.py",
        f"{THIS_FILE}::test_recheck_file_is_absent_or_one_this_script_wrote_for_the_committed_report",
        script.REGENERATION_GATES[0],
        script.RECHECK_TEST,
        "tests/test_replay.py::test_untouched_copy_reproduces_every_artifact",
    ):
        for control, failed in (([gate], [gate, impossible]), ([gate, impossible], [gate, rule])):
            line = progress(control, failed)
            assert line.startswith("NOT DECIDED: "), impossible
            assert "killed" not in line
            # The file is refused for the same outcome, so the line and the exit code agree.
            assert script._outcome_problem(
                impossible,
                script.ENGINE_TESTS,
                (*script.TESTS_NOT_RUN, *script.REGENERATION_GATES),
            ) == line.removeprefix("NOT DECIDED: ")


def test_what_the_exercise_plants_is_what_it_says_it_plants() -> None:
    script, exercise = _script(), _exercise()
    by_id = {m[0]: m for m in script.MUTANTS}
    assert set(exercise.SEVEN) <= set(ONCE_ONLY_A_REGENERATION_GATE)
    assert exercise.ONE == ("M01",) and exercise.ONE[0] in exercise.SEVEN
    assert exercise.HOST_TEST_FILE in script.ENGINE_TESTS
    assert exercise.HOST_TEST_FILE != script.RULE_TEST_FILE

    # The stand-in is the committed report with one list replaced and a note; it is labelled.
    committed = json.loads(REPORT.read_text(encoding="utf-8"))
    stand_in = json.loads(exercise.stand_in_report(exercise.SEVEN).decode("utf-8"))
    assert stand_in.pop("stand_in").endswith("No run produced this list.")
    assert stand_in.pop("killed_only_by_regeneration_gate") == list(exercise.SEVEN)
    assert committed.pop("killed_only_by_regeneration_gate") == []
    assert stand_in == committed

    # The old file is of the wave-3 shape: no version key, the retired check as a kill.
    old = json.loads(exercise.version_1_file(script).decode("utf-8"))
    assert "schema_version" not in old
    assert old["rows"][0]["tests_failing"] == [script.RECHECK_TEST]

    # The canary is not found as a reader (D106, limit 4), so the mode starts with it; the
    # planted reader is found. Each is appended to a file the mode runs.
    host = (ROOT / exercise.HOST_TEST_FILE).read_text(encoding="utf-8")
    assert not script._code_refers_to_recheck(host + exercise.CANARY_SOURCE)
    assert script._code_refers_to_recheck(host + exercise.CANARY_SOURCE + exercise.READER_SOURCE)
    assert f"def {exercise.CANARY}()" in exercise.CANARY_SOURCE
    assert script.RECHECK_FILE_STEM not in exercise.CANARY_SOURCE
    assert script.RECHECK_FILE_STEM not in exercise.CONFTEST_SOURCE

    # The crash, the collection error and the forged lines hang on the constant M01 changes.
    name, value = exercise.M01_HOLDS.removeprefix("transition.").split(" == ")
    assert by_id["M01"][4] == f"{name} = {value}"
    for source in (exercise.CONFTEST_CRASH_SOURCE, exercise.FORGER_SOURCE):
        assert exercise.M01_HOLDS in source
    assert name in exercise.COLLECTION_ERROR_SOURCE

    # The defect planted in one scenario removes the exclusion at the one place it is made.
    mode = (ROOT / exercise.MODE_SCRIPT).read_text(encoding="utf-8")
    assert mode.count(exercise.EXCLUSION) == 1

    # The forged lines name what they are said to name.
    files_run, not_run = script.ENGINE_TESTS, (*script.TESTS_NOT_RUN, *script.REGENERATION_GATES)
    assert exercise.FORGED_CHECK_FILE.split("::")[0] in script.RECHECK_CHECK_FILES
    assert exercise.FORGED_FILE_NOT_RUN.split("::")[0] not in script.ENGINE_TESTS
    for forged in (exercise.FORGED_CHECK_FILE, exercise.FORGED_FILE_NOT_RUN):
        assert script._outcome_problem(forged, files_run, not_run)
    rel, _, test = exercise.FORGED_TEST_THE_MODE_RUNS.partition("::")
    assert rel == script.RULE_TEST_FILE and test in script._test_names(ROOT, rel)
    assert script._outcome_problem(exercise.FORGED_TEST_THE_MODE_RUNS, files_run, not_run) == ""

    # The quoted tail of pytest's output is cut from what is recorded; the exit code stays.
    cut = exercise._without_quoted_output
    assert cut("x: 'pytest exited 3: !!! in 0.12s' is not a test: y") == (
        "x: 'pytest exited 3: ...' is not a test: y"
    )
    assert cut("x: \"pytest exited 2:  Decimal('1')\\n==\" is not a test") == (
        "x: 'pytest exited 2: ...' is not a test"
    )
    assert cut("M01 killed") == "M01 killed"


def test_the_committed_exercise_record_is_of_this_mutant_list_and_every_scenario_held() -> None:
    # `data/manifests/regeneration_only_exercise.json` is what `make regeneration-only-exercise`
    # observed in scratch copies. Whether it is of the files as they are now is not tested:
    # `make regeneration-only-exercise-check` says so, as for the report above.
    script, exercise = _script(), _exercise()
    record = json.loads(exercise.OUT.read_text(encoding="utf-8"))
    assert record["mutants_sha256"] == script.mutants_sha256(), (
        "rerun `make regeneration-only-exercise`"
    )
    assert record["run_on"]["tracked_files_changed"] == []
    # It is a stand-in and says so; the tree it ran beside listed no mutant and held no file.
    assert "No run produced that list" in record["stand_in"]
    assert record["committed_report_lists"] == []
    assert record["tree_holds_a_recheck_file"] is False
    assert record["splits_generated_by_the_tests_run"] == ["dev", "val_cal"]
    assert {exercise.MODE_SCRIPT, exercise.THIS_SCRIPT, *script.MUTATED_FILES} <= set(
        record["file_sha256"]
    )

    scenarios = {s["name"]: s for s in record["scenarios"]}
    assert list(scenarios) == list(exercise.SCENARIOS)
    assert record["n_scenarios"] == record["n_held"] == len(exercise.SCENARIOS)
    assert record["not_held"] == []
    for s in scenarios.values():
        assert s["expected"] and all(v is True for v in s["expected"].values()), s["name"]
        assert s["held"] is True
        assert s["planted_in_the_scratch_copy"]

    first, second, copies, removed, reader, *refused, limit = scenarios.values()
    # Two real runs on one tree, over two different old files, wrote the same bytes.
    assert first["mutants_the_stand_in_report_lists"] == list(exercise.SEVEN)
    assert first["exit_code"] == second["exit_code"] == 0
    assert first["pytest_processes_started"] == second["pytest_processes_started"] == 8
    assert first["old_file_sha256"] != first["file_sha256_after"]
    assert second["old_file_sha256"] == first["file_sha256_after"] == second["file_sha256_after"]
    # Every mutant listed failed a test of the rule file that is still a test of this tree,
    # and nothing recorded is the canary, a crash line or a test the mode does not run.
    assert [r["id"] for r in first["rows"]] == list(exercise.SEVEN)
    assert first["still_only_regeneration_gate"] == []
    rule_tests = script._test_names(ROOT, script.RULE_TEST_FILE)
    not_run = (*script.TESTS_NOT_RUN, *script.REGENERATION_GATES)
    control = first["control_failures_not_counted_as_kills"]
    for row in first["rows"]:
        assert any(t.startswith(RULE_TESTS) for t in row["tests_failing"]), row["id"]
        assert not set(row["tests_failing"]) & set(control)
        assert set(row["byte_gates_failing"]) <= set(control)
        for test in (*row["tests_failing"], *row["byte_gates_failing"], *control):
            assert test != exercise.CANARY_ID
            assert script._outcome_problem(test, script.ENGINE_TESTS, not_run) == ""
            if test.startswith(RULE_TESTS):
                assert test.removeprefix(RULE_TESTS) in rule_tests

    # The canary can fail: it does in a copy that holds the file, made by hand or by the mode
    # with the exclusion removed, and there it is a control failure and not a kill.
    assert copies["failing_in_the_copy_without_the_file"] == []
    assert copies["failing_in_the_copy_holding_the_file"] == [exercise.CANARY_ID]
    assert exercise.CANARY_ID in removed["control_failures_not_counted_as_kills"]

    # A reader is refused before any pytest process; a crash, a collection error and a forged
    # line of a test the mode cannot have run are refused after the runs. Nothing is written.
    assert reader["exit_code"] == 1 and reader["pytest_processes_started"] == 0
    assert reader["file_sha256_after"] == reader["old_file_sha256"] is not None
    assert len(refused) == 5
    for s in refused:
        assert s["exit_code"] == 1 and s["pytest_processes_started"] == 2, s["name"]
        assert s["file_sha256_after"] == s["old_file_sha256"] is not None
        assert s["refusal"].startswith("no recheck file written: ")
        assert not any(line.startswith("M01 killed") for line in s["stdout"])
    assert [s["refusal"].count("'pytest exited") for s in refused] == [1, 1, 0, 0, 0]

    # The limit is recorded as observed, not as a refusal.
    assert limit["name"] in record["limit_observed"]
    assert limit["exit_code"] == 0
    assert exercise.FORGED_TEST_THE_MODE_RUNS in limit["tests_failing"]
    m01 = next(r for r in first["rows"] if r["id"] == "M01")
    assert exercise.FORGED_TEST_THE_MODE_RUNS not in m01["tests_failing"]


# ------------------------------------------------ what a report is still evidence of (D166)
#
# `scripts/statute_report_adoption.py` reads the files that differ from the run and classifies
# the committed report without running it. The tests below plant each kind of difference on
# trees held in memory, so that a weaker class is shown to be refused where it must be. They
# are in this file because no test of it is run on a mutant (D105): a test elsewhere would put
# the report behind by its own addition. None of them compares the committed record with the
# tree as it is, for the reason the docstring gives; they hold the record to the report it
# names and to differences the tree has.

ADOPTION_RECORD = ROOT / "data/manifests/statute_report_adoption.json"
ADOPTION_HISTORY = ROOT / "data/manifests/statute_report_adoption_history.json"
ENGINE = "src/contabench/rules/fake.py"
ENGINE_SRC = b'RATE = "0.10"\n\n\ndef rate():\n    return RATE\n'
HELPER = "tests/helper_rows.py"
HELPER_SRC = b"ROWS = 3\n"
TEST_A = b"def test_rate():\n    assert 1\n"
TEST_B = b"import helper_rows\n\n\ndef test_rows():\n    assert helper_rows.ROWS\n"
FAKE_MUTANTS = (("X1", ENGINE, "rate", "rate up", 'RATE = "0.10"', 'RATE = "0.11"'),)


def _adoption():
    spec = importlib.util.spec_from_file_location(
        "statute_report_adoption", ROOT / "scripts/statute_report_adoption.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _planted(files: dict[str, bytes]):
    """A run on `files`: X1 killed by both tests, X2 killed by test_a alone, X3 surviving."""
    ad = _adoption()
    old = ad.MemoryTree(files)
    report = {
        "mutants_sha256": "list",
        "mutated_file_sha256": {ENGINE: hashlib.sha256(files[ENGINE]).hexdigest()},
        "suite_file_sha256": old.hashes(),
        "tests_not_run": {THIS_FILE: "reads the report"},
        "rows": [
            {
                "id": "X1",
                "killed_by_behaviour_test": True,
                "behaviour_tests_failing": [
                    "tests/test_a.py::test_rate",
                    "tests/test_b.py::test_rows",
                ],
            },
            {
                "id": "X2",
                "killed_by_behaviour_test": True,
                "behaviour_tests_failing": ["tests/test_a.py::test_rate"],
            },
            {"id": "X3", "killed_by_behaviour_test": False, "behaviour_tests_failing": []},
        ],
    }
    return ad, report, old


def _base() -> dict[str, bytes]:
    return {
        ENGINE: ENGINE_SRC,
        HELPER: HELPER_SRC,
        "tests/test_a.py": TEST_A,
        "tests/test_b.py": TEST_B,
        THIS_FILE: b"def test_report():\n    assert 1\n",
    }


def _classify(new: dict[str, bytes], *, old_at_hand: bool = True, **kw):
    ad, report, old = _planted(_base())
    kw.setdefault("mutants_sha256", "list")
    return ad.classify(
        report,
        old if old_at_hand else None,
        ad.MemoryTree(new),
        mutants=FAKE_MUTANTS,
        never_run_files=(THIS_FILE,),
        regeneration_gates=(),
        **kw,
    )


def test_the_same_bytes_are_identical_and_a_file_never_run_is_named_and_exempt() -> None:
    got = _classify(_base())
    assert got["evidence_class"] == "identical"
    assert got["rows"]["kills_supported"] == ["X1", "X2"]
    assert got["rows"]["survivors_holding"] == ["X3"]
    got = _classify({**_base(), THIS_FILE: b"def test_report():\n    assert 2\n"})
    assert got["evidence_class"] == "identical_but_for_files_never_run"
    assert got["files_that_differ"][0]["effect"] == "none"
    # The exemption needs the run to have left the file out, as in D105.
    ad, report, old = _planted(_base())
    report["tests_not_run"] = {}
    got = ad.classify(
        report,
        old,
        ad.MemoryTree({**_base(), THIS_FILE: b"def test_report():\n    assert 2\n"}),
        mutants=FAKE_MUTANTS,
        mutants_sha256="list",
        never_run_files=(THIS_FILE,),
        regeneration_gates=(),
    )
    assert got["evidence_class"] == "kills_supported"
    assert got["rows"]["survivors_not_reverified"] == ["X3"]


def test_a_change_of_comments_is_equivalent_and_a_change_of_code_is_not() -> None:
    commented = {
        **_base(),
        ENGINE: b'# a comment\nRATE = "0.10"  # why\n\n\ndef rate():\n    return RATE\n',
        "tests/test_a.py": b"def test_rate():\n    # reworded\n    assert 1\n",
    }
    got = _classify(commented)
    assert got["evidence_class"] == "equivalent"
    assert {f["syntax_tree"] for f in got["files_that_differ"]} == {"same"}
    assert got["rows"]["survivors_holding"] == ["X3"]
    # Negative control: one character of the engine's code. The hash would say "behind" here
    # too; a reading by syntax alone must not call it equivalent.
    code = {**_base(), ENGINE: ENGINE_SRC.replace(b"return RATE", b"return RATE * 1")}
    got = _classify(code)
    assert got["evidence_class"] == "not_supported"
    assert got["not_supported_because"] == [f"{ENGINE} changed"]
    assert got["rows"]["kills_not_supported"] == ["X1", "X2"]
    assert got["rows"]["survivors_not_reverified"] == ["X3"]


def test_a_comment_inside_a_mutant_anchor_is_not_equivalent() -> None:
    # Same syntax tree, but the anchor of X1 no longer occurs: the mutant cannot be planted
    # in the new file as it was in the run's.
    moved = {**_base(), ENGINE: ENGINE_SRC.replace(b'RATE = "0.10"', b'RATE = ("0.10")')}
    ad = _adoption()
    assert ad.same_syntax_tree(ENGINE_SRC, moved[ENGINE])
    got = _classify(moved)
    assert got["evidence_class"] == "not_supported"
    assert "anchor of X1" in got["files_that_differ"][0]["syntax_tree"]


def test_without_the_bytes_of_the_run_no_change_is_read_as_a_comment() -> None:
    commented = {**_base(), ENGINE: b"# a comment\n" + ENGINE_SRC}
    got = _classify(commented, old_at_hand=False)
    assert got["evidence_class"] == "not_supported"
    assert got["files_that_differ"][0]["bytes_of_the_run"] == "not at hand"
    # Bytes whose hash is not the one the report recorded are not the run's.
    ad, report, _old = _planted(_base())
    forged = ad.MemoryTree({**_base(), ENGINE: b"# a comment\n" + ENGINE_SRC})
    got = ad.classify(
        report,
        forged,
        ad.MemoryTree(commented),
        mutants=FAKE_MUTANTS,
        mutants_sha256="list",
        never_run_files=(THIS_FILE,),
        regeneration_gates=(),
    )
    assert got["evidence_class"] == "not_supported"


def test_an_added_test_keeps_the_kills_and_leaves_the_survivor_unverified() -> None:
    got = _classify({**_base(), "tests/test_new.py": b"def test_new():\n    assert 1\n"})
    assert got["evidence_class"] == "kills_supported"
    assert got["rows"]["kills_supported"] == ["X1", "X2"]
    assert got["rows"]["survivors_holding"] == []
    assert got["rows"]["survivors_not_reverified"] == ["X3"]
    # A conftest or a data file under tests/ can reach every test: nothing stands.
    for shared in ("tests/conftest.py", "tests/fixtures/rows.json"):
        got = _classify({**_base(), shared: b"X = 1\n"})
        assert got["evidence_class"] == "not_supported", shared
    # A file pytest cannot collect stops every run.
    got = _classify({**_base(), "tests/test_new.py": b"def test_new(:\n"})
    assert got["evidence_class"] == "not_supported"


def test_a_changed_test_takes_its_tests_out_of_every_row_and_a_row_can_lose_its_last() -> None:
    got = _classify({**_base(), "tests/test_a.py": TEST_A.replace(b"assert 1", b"assert 2")})
    assert got["evidence_class"] == "partly_supported"
    assert got["rows"]["kills_supported"] == ["X1"]
    assert got["rows"]["kills_not_supported"] == ["X2"]
    assert got["tests_a_killed_row_no_longer_rests_on"] == {
        "X1": ["tests/test_a.py::test_rate"],
        "X2": ["tests/test_a.py::test_rate"],
    }
    # Removed altogether: the same.
    removed = {k: v for k, v in _base().items() if k != "tests/test_a.py"}
    assert _classify(removed)["rows"]["kills_not_supported"] == ["X2"]


def test_a_changed_helper_takes_down_the_tests_that_import_it() -> None:
    got = _classify({**_base(), HELPER: b"ROWS = 0\n"})
    assert got["test_files_reading_a_file_that_moved"] == {
        "tests/test_b.py": f"imports helper_rows ({HELPER})"
    }
    assert got["rows"]["kills_supported"] == ["X1", "X2"]
    assert got["standing_tests"]["X1"] == ["tests/test_a.py::test_rate"]
    # A helper named only in a string is found too.
    by_name = {**_base(), "tests/test_b.py": b'def test_rows():\n    assert "helper_rows.py"\n'}
    ad, report, _old = _planted(by_name)
    got = ad.classify(
        report,
        ad.MemoryTree(by_name),
        ad.MemoryTree({**by_name, HELPER: b"ROWS = 0\n"}),
        mutants=FAKE_MUTANTS,
        mutants_sha256="list",
        never_run_files=(THIS_FILE,),
        regeneration_gates=(),
    )
    assert "tests/test_b.py" in got["test_files_reading_a_file_that_moved"]


def test_a_kill_standing_only_on_a_regeneration_gate_is_named_and_a_new_mutant_list_refused() -> (
    None
):
    got = _classify(
        {**_base(), "tests/test_b.py": TEST_B + b"\nX = 1\n"},
    )
    assert got["rows"]["kills_supported"] == ["X1", "X2"]
    ad, report, old = _planted(_base())
    changed = ad.MemoryTree({**_base(), "tests/test_b.py": TEST_B + b"\nX = 1\n"})
    got = ad.classify(
        report,
        old,
        changed,
        mutants=FAKE_MUTANTS,
        mutants_sha256="list",
        never_run_files=(THIS_FILE,),
        regeneration_gates=("tests/test_a.py::test_rate",),
    )
    assert got["rows"]["kills_standing_only_on_a_regeneration_gate"] == ["X1", "X2"]
    assert _classify(_base(), mutants_sha256="another list")["evidence_class"] == "not_supported"
    assert ad.classify(None, None, changed)["evidence_class"] == "not_supported"
    assert ad.at_least("identical", "kills_supported")
    assert not ad.at_least("partly_supported", "kills_supported")


def test_a_typed_freshness_claim_is_set_against_what_the_tree_gives(tmp_path: Path) -> None:
    script, ad = _script(), _adoption()
    _small_tree(tmp_path, script)
    sm_fresh = tmp_path / FRESHNESS.relative_to(ROOT)
    sm_fresh.write_text(json.dumps(script.freshness(tmp_path)), encoding="utf-8")
    claims = ad.typed_claims(tmp_path)
    assert [(c["claims"], c["tree_gives"], c["stale"]) for c in claims] == [
        ("current", "current", False)
    ]
    # The claim is typed into a file and a later change of a test is not seen by it.
    (tmp_path / "tests/test_a.py").write_text(FAILING, encoding="utf-8")
    claims = ad.typed_claims(tmp_path)
    assert [(c["claims"], c["tree_gives"], c["stale"]) for c in claims] == [
        ("current", "behind", True)
    ]


def test_committed_adoption_record_names_the_committed_report_and_decides_nothing() -> None:
    # Not a comparison with the tree (see above): `make statute-report-adoption-check` is.
    ad, script = _adoption(), _script()
    record = json.loads(ADOPTION_RECORD.read_text(encoding="utf-8"))
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert record["schema"] == ad.SCHEMA
    assert record["report"]["sha256"] == hashlib.sha256(REPORT.read_bytes()).hexdigest(), (
        "run `make statute-report-adoption`"
    )
    assert record["report"]["run_on"] == report["run_on"]
    assert record["evidence_class"] in ad.CLASSES
    assert [c["class"] for c in record["classes_strongest_first"]] == list(ad.CLASSES)
    assert ad.GATE in record["decides_nothing"]
    assert not any(
        "in_force" in o and o["in_force"] for o in record["policy_options_none_in_force"]
    )
    assert record["limits"] == ad.LIMITS
    # Every file it lists still differs from the run, and the rows are the report's.
    stale, never_run = script.report_differences()
    now = {line.rsplit(" ", 1)[0] for line in stale + never_run if " " in line}
    now |= {line.rsplit(" ", 2)[0] for line in stale + never_run}
    for row in record["files_that_differ"]:
        assert row["path"] in now, "run `make statute-report-adoption`"
    listed = sorted(i for ids in record["rows"].values() for i in ids)
    assert listed == sorted(r["id"] for r in report["rows"])
    if not record["files_that_differ"]:
        assert record["evidence_class"] == "identical"


def test_committed_adoption_history_is_what_the_branch_gives_and_nothing_was_refuted() -> None:
    ad = _adoption()
    if not (ROOT / ".git").exists():
        missing_history("no git history in this copy")
    record = json.loads(ADOPTION_HISTORY.read_text(encoding="utf-8"))
    assert record["schema"] == ad.HISTORY_SCHEMA
    try:
        runs = ad.carried_reports(ROOT)
    except Exception as exc:  # noqa: BLE001 - a clone without the commits
        missing_history(f"the commits of the reports are not in this clone: {exc}")
    if not all(ad.CommitTree(ROOT, r["report"]["run_on"]["commit"]).available() for r in runs):
        missing_history("a run commit of a committed report is not in this clone")
    assert ADOPTION_HISTORY.read_text(encoding="utf-8") == ad.render(ad.history(ROOT)), (
        "run `make statute-report-adoption`"
    )
    # What the classification said of each replaced report, the run that replaced it bore
    # out: no kill said to stand survived it, and every test said to stand failed again or was
    # not listed by a row that stopped earlier. Not a proof of the rule (see `what_it_is_not`).
    assert record["summary"]["refuted"] == []
    assert record["summary"]["tests_said_to_stand_and_on_a_later_control_list"] == 0
    assert record["summary"]["tests_said_to_stand_and_not_listed_by_the_later_run"] == 0
    assert record["withdrawal_problems"] == []


# ------------------------------------------------ a withdrawn report is kept, not accepted (D301)

WITHDRAWN_DIR = ROOT / "data/withdrawn/statute_mutants_report_1257559"
WITHDRAWAL = WITHDRAWN_DIR / "withdrawal.json"


def _carried_or_skip(ad) -> list[dict]:
    if not (ROOT / ".git").exists():
        missing_history("no git history in this copy")
    try:
        return ad.carried_reports(ROOT)
    except Exception as exc:  # noqa: BLE001 - a clone without the commits
        missing_history(f"the commits of the reports are not in this clone: {exc}")


def test_withdrawn_report_is_kept_byte_for_byte_and_is_not_the_report_of_the_tree() -> None:
    doc = json.loads(WITHDRAWAL.read_text(encoding="utf-8"))
    gone, back = doc["withdrawn_report"], doc["replaced_report"]
    kept = ROOT / gone["preserved_at"]
    assert kept.parent == WITHDRAWN_DIR
    assert hashlib.sha256(kept.read_bytes()).hexdigest() == gone["sha256"]
    assert json.loads(kept.read_text(encoding="utf-8"))["run_on"]["commit"] == gone["run_on_commit"]
    tree = REPORT.read_bytes()
    assert hashlib.sha256(tree).hexdigest() == back["sha256"] != gone["sha256"]
    assert json.loads(tree)["run_on"]["commit"] == back["run_on_commit"]
    assert doc["status"] == "withdrawn"
    # No cause is proven, and the record must not come to carry one without a new entry.
    assert doc["cause"] is None
    ad = _adoption()
    entry = ad._decision_entry(ROOT, doc["decision"])
    assert entry is not None and gone["sha256"] in entry and "**Reversal clause:**" in entry
    if not (ROOT / ".git").exists():
        missing_history("no git history in this copy")
    shown = subprocess.run(
        ["git", "show", f"{gone['committed_in']}:data/manifests/statute_mutants_report.json"],
        cwd=ROOT,
        capture_output=True,
    )
    if shown.returncode != 0:
        missing_history("the commit that carried the withdrawn report is not in this clone")
    assert shown.stdout == kept.read_bytes(), "the preserved report is not what history holds"


def test_withdrawn_run_is_out_of_the_chain_and_its_reading_is_still_in_the_history() -> None:
    doc = json.loads(WITHDRAWAL.read_text(encoding="utf-8"))
    sha = doc["withdrawn_report"]["sha256"]
    record = json.loads(ADOPTION_HISTORY.read_text(encoding="utf-8"))
    assert sha not in {r["report_sha256"] for r in record["runs"]}
    for t in record["transitions"]:
        assert sha not in (t["report_sha256"], t.get("later_report_sha256"))
    assert record["runs"][-1]["report_sha256"] == doc["replaced_report"]["sha256"]
    (row,) = record["withdrawn_runs"]
    assert row["report_sha256"] == sha
    assert row["withdrawal_record"] == WITHDRAWAL.relative_to(ROOT).as_posix()
    assert row["withdrawal_record_sha256"] == hashlib.sha256(WITHDRAWAL.read_bytes()).hexdigest()
    assert row["cause"] is None
    # The negative evidence is kept: the reading that made the pin red is in the committed
    # history, counted apart from the accepted chain, with the tests it named.
    stood = row["as_read_while_it_stood"]
    assert stood["read"] and stood["later_report_sha256"] == sha
    assert stood["report_sha256"] == doc["replaced_report"]["sha256"]
    listed = stood["the_later_run_found"]["tests_said_to_stand"]["on_the_later_control_list"]
    assert len(listed) > 0
    summary = record["summary"]["withdrawn"]
    assert summary["reports"] == 1
    assert summary["tests_said_to_stand_and_on_a_withdrawn_control_list"] == len(listed)


def _withdrawal_copy(tmp_path: Path) -> Path:
    root = tmp_path / "tree"
    for rel in (
        "DECISIONS.md",
        "data/manifests/statute_mutants_report.json",
        "data/withdrawn/statute_mutants_report_1257559/withdrawal.json",
        "data/withdrawn/statute_mutants_report_1257559/statute_mutants_report.json",
    ):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, root / rel)
    return root


def test_a_withdrawal_record_that_does_not_hold_withdraws_nothing(tmp_path: Path) -> None:
    ad = _adoption()
    runs = _carried_or_skip(ad)
    root = _withdrawal_copy(tmp_path)
    record = root / "data/withdrawn/statute_mutants_report_1257559/withdrawal.json"
    kept = record.with_name("statute_mutants_report.json")
    good = json.loads(record.read_text(encoding="utf-8"))
    held, problems = ad.withdrawals(root, runs)
    assert problems == [] and [w["decision"] for w in held] == [good["decision"]]

    def refused(change, *, restore=()) -> str:
        doc = json.loads(json.dumps(good))
        saved = {p: p.read_bytes() for p in restore}
        try:
            change(doc)
            record.write_text(json.dumps(doc), encoding="utf-8")
            held, problems = ad.withdrawals(root, runs)
        finally:
            for p, data in saved.items():
                p.write_bytes(data)
        assert held == [], "a record that does not hold withdrew a report"
        (problem,) = problems
        assert problem.endswith("nothing is withdrawn by it")
        return problem

    assert "schema" in refused(lambda d: d.update(schema="x"))
    assert "status" in refused(lambda d: d.update(status="superseded"))
    assert "withdrawn_report" in refused(lambda d: d.pop("withdrawn_report"))
    assert "preserved_at" in refused(
        lambda d: d["withdrawn_report"].update(
            preserved_at="data/manifests/statute_mutants_report.json"
        )
    )
    assert "SHA-256" in refused(lambda d: d["withdrawn_report"].update(sha256="0" * 64))
    assert "preserved bytes" in refused(
        lambda d: kept.write_bytes(kept.read_bytes() + b" "), restore=(kept,)
    )
    assert "run commit" in refused(lambda d: d["withdrawn_report"].update(run_on_commit="0" * 40))
    assert "committed_in" in refused(lambda d: d["withdrawn_report"].update(committed_in="0" * 40))
    assert "replaced_report" in refused(lambda d: d["replaced_report"].update(sha256="0" * 64))
    assert "replaced_report" in refused(
        lambda d: d["replaced_report"].update(
            sha256=d["withdrawn_report"]["sha256"],
            run_on_commit=d["withdrawn_report"]["run_on_commit"],
        )
    )
    assert "DECISIONS.md" in refused(lambda d: d.update(decision="D999"))
    assert "cause" in refused(lambda d: d.update(cause=["flaky"]))
    tree_report = root / "data/manifests/statute_mutants_report.json"
    assert "still the report of the tree" in refused(
        lambda d: tree_report.write_bytes(kept.read_bytes()), restore=(tree_report,)
    )
    decisions = root / "DECISIONS.md"
    assert "reversal clause" in refused(
        lambda d: decisions.write_text(
            decisions.read_text(encoding="utf-8").replace("**Reversal clause:**", "**Undo:**"),
            encoding="utf-8",
        ),
        restore=(decisions,),
    )
    record.write_text("{", encoding="utf-8")
    held, problems = ad.withdrawals(root, runs)
    assert held == [] and "not JSON" in problems[0]


def test_a_refused_withdrawal_leaves_the_report_in_the_chain_and_the_pin_red(
    tmp_path: Path, monkeypatch
) -> None:
    """Without a withdrawal that holds, the history is the red one: the pin is not weakened."""
    ad = _adoption()
    runs = _carried_or_skip(ad)
    if not all(ad.CommitTree(ROOT, r["report"]["run_on"]["commit"]).available() for r in runs):
        missing_history("a run commit of a committed report is not in this clone")
    doc = json.loads(WITHDRAWAL.read_text(encoding="utf-8"))
    monkeypatch.setattr(ad, "withdrawals", lambda root, carried: ([], ["refused for the test"]))
    gives = ad.history(ROOT)
    assert gives["withdrawn_runs"] == [] and gives["withdrawal_problems"]
    assert doc["withdrawn_report"]["sha256"] in {r["report_sha256"] for r in gives["runs"]}
    assert gives["summary"]["tests_said_to_stand_and_on_a_later_control_list"] > 0


def test_adoption_check_fails_on_a_withdrawal_problem(monkeypatch, capsys) -> None:
    ad = _adoption()
    _carried_or_skip(ad)
    committed = json.loads(ADOPTION_HISTORY.read_text(encoding="utf-8"))
    monkeypatch.setattr(
        ad, "history", lambda root=ROOT: {**committed, "withdrawal_problems": ["x: refused"]}
    )
    assert ad.check(ROOT) != 0
    assert "withdrawal refused: x: refused" in capsys.readouterr().err


# ------------------------------------------------ roadmap provenance of an adopted run (W8-N2)


def _paper_modules():
    sys.path.insert(0, str(ROOT / "scripts"))
    import paper_roadmap  # noqa: PLC0415

    import paper  # noqa: PLC0415

    return paper, paper_roadmap


def _roadmap_row(spec: dict, ident: str = "mutant-survivor") -> dict:
    return next(r for r in spec["negative_results"] if r["id"] == ident)


def _edit_json_at(root: Path, rel: str, change) -> None:
    path = root / rel
    doc = json.loads(path.read_text(encoding="utf-8"))
    change(doc)
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _roadmap_box(tmp_path: Path):
    """The files the paper roadmap gate reads, copied where hostile edits are safe."""
    paper, roadmap = _paper_modules()
    claims = json.loads((ROOT / paper.CLAIMS).read_text(encoding="utf-8"))
    files = {paper.SPEC, paper.CLAIMS, paper.REGISTRY, paper.WITHDRAWAL, paper.FREEZE}
    files |= {paper.OUTLINE, paper.DECISIONS}
    files |= {ev["artifact"] for c in claims["claims"] for ev in c.get("evidence", [])}
    files |= set(roadmap.inputs(ROOT))
    for rel in sorted(files):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    shutil.copytree(ROOT / paper.PAPER, tmp_path / paper.PAPER)
    return paper, roadmap, tmp_path


def _roadmap_fails(paper, roadmap, root: Path, needle: str) -> bool:
    return any(needle in p for p in roadmap.problems(paper, root, None))


@needs_git_checkout
def test_committed_mutant_row_carries_machine_checked_adoption_provenance() -> None:
    paper, roadmap = _paper_modules()
    spec = json.loads((ROOT / roadmap.ROADMAP).read_text(encoding="utf-8"))
    row = _roadmap_row(spec)
    adoption = json.loads(ADOPTION_RECORD.read_text(encoding="utf-8"))
    prov = row.get("provenance")
    assert spec["schema_version"] == "1.1.0"
    byte_fresh = adoption["evidence_class"] in roadmap.PROVENANCE_DIFFERING
    expected_schema = (
        roadmap.PROVENANCE_SCHEMA if byte_fresh else roadmap.PROVENANCE_SCHEMA_KILLS_SUPPORTED
    )
    assert prov and prov["schema"] == expected_schema
    assert prov["kind"] == roadmap.PROVENANCE_KIND
    assert prov["artifact"] == ADOPTION_RECORD.relative_to(ROOT).as_posix()
    assert prov["evidence_class_equals"] == adoption["evidence_class"]
    assert roadmap._provenance_problems(paper, ROOT, "committed mutant row", row, None) == []
    relation = roadmap.git_commit_relation(ROOT, adoption["report"]["run_on"]["commit"])
    assert relation == "ancestor_not_head"
    note = roadmap._provenance_note(paper, ROOT, row)
    assert "Provenance: the run was clean on commit" in note
    assert adoption["report"]["run_on"]["commit"][:7] in note
    assert "suite bytes named by the adoption record" in note
    if adoption["evidence_class"] == "identical":
        assert "no hashed suite file differs" in note
    elif adoption["evidence_class"] == "identical_but_for_files_never_run":
        assert "only files whose tests the run left out" in note
    else:
        assert "byte identity does not hold" in note
    assert "planted mutant rows" in note
    assert "wave-8 integration head" not in row["what"]
    assert not roadmap.BLURRED_PROVENANCE_TEXT.search(row["what"])


def test_git_commit_relation_distinguishes_ancestor_head_missing_and_malformed(
    tmp_path: Path,
) -> None:
    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args], cwd=tmp_path, check=True, capture_output=True, text=True
        )

    _paper, roadmap = _paper_modules()
    git("init", "-q")
    git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "--allow-empty",
        "-qm",
        "first",
    )
    first = git("rev-parse", "HEAD").stdout.strip()
    git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "--allow-empty",
        "-qm",
        "second",
    )
    second = git("rev-parse", "HEAD").stdout.strip()
    assert roadmap.git_commit_relation(tmp_path, first) == "ancestor_not_head"
    assert roadmap.git_commit_relation(tmp_path, second) == "head"
    assert roadmap.git_commit_relation(tmp_path, "0" * 40) == "not_in_clone"
    assert roadmap.git_commit_relation(tmp_path, "not-a-commit") == "malformed"


def test_the_roadmap_provenance_schema_refuses_blurring_edits(tmp_path: Path) -> None:
    paper, roadmap, box = _roadmap_box(tmp_path)
    original = (ROOT / roadmap.ROADMAP).read_bytes()
    adoption_now = json.loads(ADOPTION_RECORD.read_text(encoding="utf-8"))
    if adoption_now["evidence_class"] in roadmap.PROVENANCE_DIFFERING:
        wrong_schema_case = (
            lambda p: p["provenance"].update(schema=roadmap.PROVENANCE_SCHEMA_KILLS_SUPPORTED),
            "byte identity is never claimed",
        )
    else:
        wrong_schema_case = (
            lambda p: p["provenance"].update(schema=roadmap.PROVENANCE_SCHEMA),
            "a weaker adoption is not byte identity",
        )
    cases = [
        (lambda p: p.pop("provenance"), "a superseded row carries provenance"),
        wrong_schema_case,
        (
            lambda p: p["provenance"].update(
                differing_files=(
                    "only_files_never_run"
                    if adoption_now["evidence_class"] == "identical"
                    else "no_differing_hashed_files"
                )
            ),
            "differing_files does not match evidence_class_equals",
        ),
        (
            lambda p: p["provenance"].update(claim_limit="all_statutory_defects"),
            "no wider claim is rendered",
        ),
        (
            lambda p: p["provenance"].update(run_commit_relation_to_head="head"),
            "never respelled as a run of this tree",
        ),
        (
            lambda p: p["provenance"].update(extra_key=True),
            "provenance keys are exactly the schema",
        ),
        (
            lambda p: p["provenance"].update(schema="other.schema"),
            "provenance schema is",
        ),
        (
            lambda p: p.update(provenance="adopted"),
            "provenance is an object",
        ),
        (
            lambda p: p["provenance"].update(run_commit_pointer="/report/run_on"),
            "provenance pointers are fixed by the schema",
        ),
        (
            lambda p: p.update(
                what="A full statute-mutant run of the wave-8 integration head kills every error."
            ),
            "asserts the place of the run or byte identity",
        ),
        (
            lambda p: p.update(what="The report is byte-identical here."),
            "asserts the place of the run or byte identity",
        ),
    ]
    for mutate, needle in cases:
        _edit_json_at(box, roadmap.ROADMAP, lambda d, m=mutate: m(_roadmap_row(d)))
        assert _roadmap_fails(paper, roadmap, box, needle), needle
        (box / roadmap.ROADMAP).write_bytes(original)


def test_the_adoption_record_cannot_drift_from_the_provenance_schema(tmp_path: Path) -> None:
    paper, roadmap, box = _roadmap_box(tmp_path)
    rel = ADOPTION_RECORD.relative_to(ROOT).as_posix()
    original = (ROOT / rel).read_bytes()
    adoption_now = json.loads(ADOPTION_RECORD.read_text(encoding="utf-8"))
    empty_diff_needle = (
        "no differing file is listed for the never-run exception"
        if adoption_now["evidence_class"] == "identical_but_for_files_never_run"
        else "defeat byte identity"
    )
    wrong_class = (
        "identical_but_for_files_never_run"
        if adoption_now["evidence_class"] == "identical"
        else "identical"
    )
    wrong_files = (
        [{"path": "tests/planted.py", "effect": "survivors"}]
        if adoption_now["evidence_class"] == "identical"
        else []
    )
    wrong_files_needle = (
        "cannot be read as bytes"
        if adoption_now["evidence_class"] == "identical"
        else empty_diff_needle
    )
    cases = [
        (lambda a: a["report"].update(path="data/manifests/other.json"), "not the report artifact"),
        (lambda a: a["report"].update(sha256="0" * 64), "same report bytes are required"),
        (
            lambda a: a["bytes_of_the_run"].update(commit_is_in_this_clone=False),
            "not recorded as in this clone",
        ),
        (
            lambda a: a["report"]["run_on"].update(tracked_files_changed=["tests/x.py"]),
            "the run was not clean",
        ),
        (lambda a, cls=wrong_class: a.update(evidence_class=cls), "the adoption class is"),
        (lambda a, files=wrong_files: a.update(files_that_differ=files), wrong_files_needle),
    ]
    for mutate, needle in cases:
        _edit_json_at(box, rel, mutate)
        assert _roadmap_fails(paper, roadmap, box, needle), needle
        (box / rel).write_bytes(original)


def test_the_provenance_gate_uses_the_git_relation_when_git_can_answer(
    tmp_path: Path, monkeypatch
) -> None:
    paper, roadmap, box = _roadmap_box(tmp_path)
    monkeypatch.setattr(roadmap, "git_commit_relation", lambda _root, _commit: "head")
    assert _roadmap_fails(paper, roadmap, box, "the run commit is head here")


def _rerun_readiness_script():
    spec = importlib.util.spec_from_file_location(
        "statute_mutant_rerun_readiness",
        ROOT / "scripts/statute_mutant_rerun_readiness.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_statute_mutant_rerun_readiness_manifest_and_document_are_current() -> None:
    readiness = _rerun_readiness_script()
    assert readiness.compare_outputs() == []
    built = readiness.build()
    assert built["schema"] == readiness.SCHEMA
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    adoption = json.loads(
        (ROOT / "data/manifests/statute_report_adoption.json").read_text(encoding="utf-8")
    )
    assert built["state_on_this_tree"]["hash_state"] == adoption["hash_state"]
    assert built["state_on_this_tree"]["evidence_class"] == adoption["evidence_class"]
    assert built["inputs"]["report"]["n_mutants"] == report["n_mutants"]
    assert built["inputs"]["adoption"]["counts"]["kills_supported"] == len(
        adoption["rows"]["kills_supported"]
    )
    assert built["state_on_this_tree"]["exact_report_byte_identity"] is (
        adoption["evidence_class"] == "identical"
    )
    assert built["state_on_this_tree"]["all_killed_rows_have_standing_tests"] is True


def test_rerun_readiness_never_blurs_identical_with_kills_supported() -> None:
    readiness = _rerun_readiness_script()
    built = readiness.build()
    distinction = built["class_distinction"]
    assert distinction["identical"]["is_byte_identity"] is True
    assert distinction["kills_supported"]["is_byte_identity"] is False
    assert "never render kills_supported as identical" in distinction["required_rendering"]
    assert built["owner_policy"]["state"] == "open"
    assert built["owner_policy"]["selected_class"] is None
    text = readiness.DOC.read_text(encoding="utf-8")
    assert "`kills_supported`" in text and "`identical`" in text
    assert "not authorization" in text


def test_rerun_requirements_follow_state_without_choosing_a_policy() -> None:
    readiness = _rerun_readiness_script()
    rows = {"kills_not_supported": [], "survivors_holding": [], "survivors_not_reverified": []}
    supported = readiness.requirements("behind", "kills_supported", rows)
    assert supported["to_restore_identical_byte_identity"]["full_report_run_required"] is True
    assert supported["to_restore_identical_byte_identity"]["selective_scope_can_suffice"] is False
    assert (
        supported["to_keep_the_present_killed_rows_supported_as_kills_supported"][
            "full_report_run_required"
        ]
        is False
    )
    identical = readiness.requirements("current", "identical", rows)
    assert identical["to_restore_identical_byte_identity"]["full_report_run_required"] is False
    lost = readiness.requirements(
        "behind", "partly_supported", {**rows, "kills_not_supported": ["M01"]}
    )
    assert (
        lost["to_keep_the_present_killed_rows_supported_as_kills_supported"][
            "full_report_run_required"
        ]
        is True
    )
    survivor = readiness.requirements(
        "current", "identical", {**rows, "survivors_not_reverified": ["M99"]}
    )
    assert (
        survivor["to_reverify_survivors_and_the_control_list"]["full_report_run_required"] is True
    )


def test_rerun_readiness_commands_parse_and_only_the_full_block_plants_mutants() -> None:
    readiness = _rerun_readiness_script()
    built = readiness.build()
    commands = {row["id"]: row for row in built["commands"]}
    assert set(commands) == {
        "setup-clean-tree-context",
        "install-locked-environment",
        "preflight",
        "full-mutant-run-fresh",
        "full-mutant-run-resume",
        "refresh-freshness-and-adoption",
        "post-run-checks",
        "archive-output-artifacts",
    }
    for row in built["commands"]:
        parsed = subprocess.run(
            ["bash", "-n"], input=row["command"], text=True, capture_output=True
        )
        assert parsed.returncode == 0, (row["id"], parsed.stderr)
        if not row["id"].startswith("full-mutant-run"):
            assert row["starts_mutants"] == 0
            assert "scripts/statute_mutants.py --fresh " not in row["command"]
    full = commands["full-mutant-run-fresh"]
    assert full["starts_mutants"] == "all" and full["long_running"] is True
    assert full["alternative_group"] == "exactly-one-measurement-path"
    assert "initial measurement attempt" in full["execution_role"]
    assert "scripts/statute_mutants.py --fresh --jobs 1" in full["command"]
    assert "--require-validation-receipt" in full["command"]
    assert "--require-heavy-authorization" in full["command"]
    resume = commands["full-mutant-run-resume"]
    assert resume["alternative_group"] == "exactly-one-measurement-path"
    assert "conditional continuation" in resume["execution_role"]
    assert "not a second measurement" in resume["execution_role"]
    assert "scripts/statute_mutants.py --jobs 1" in resume["command"]
    assert "scripts/statute_mutants.py --fresh" not in resume["command"]
    assert "--require-journal" in resume["command"]
    assert "--require-validation-receipt" in resume["command"]
    assert "--require-heavy-authorization" in resume["command"]
    assert "--require-journal" not in full["command"]
    assert "--pytest-timeout-seconds 14400" in resume["command"]
    assert "--pytest-timeout-seconds 14400" in full["command"]
    assert "-full-run-resume" in resume["command"] and "-full-run-fresh" in full["command"]
    for forbidden in ("--only", "--recheck", "--regeneration-only", "--summarise"):
        assert forbidden not in full["command"]
    checks = commands["post-run-checks"]["command"]
    assert "--require identical_but_for_files_never_run" in checks
    assert "--require kills_supported" not in checks
    assert "test_frozen" not in json.dumps(built["commands"])
    assert "generate_full_split" not in json.dumps(built["commands"])


def test_rerun_preflight_is_a_control_not_a_run_or_decision() -> None:
    readiness = _rerun_readiness_script()
    good = {
        "inside_work_tree": True,
        "tracked_status_lines": 0,
        "venv_python_3_12": True,
        "venv_python_version": "3.12",
        "anchors_bad": [],
        "mutant_list_matches": True,
        "live_statute_mutant_runner": False,
        "validation_receipt_refusal": None,
        "heavy_authorization": "matches_head",
    }
    good_report = readiness.evaluate_preflight(good)
    assert good_report["schema"] == "contabench.statute_mutant_rerun_preflight.v2"
    assert good_report["ready"] is True
    for key, value in (
        ("inside_work_tree", False),
        ("tracked_status_lines", 1),
        ("venv_python_3_12", False),
        ("anchors_bad", ["M01"]),
        ("mutant_list_matches", False),
        ("live_statute_mutant_runner", True),
        ("validation_receipt_refusal", "no receipt of this commit"),
        ("heavy_authorization", "absent"),
        ("heavy_authorization", "names_another_commit"),
    ):
        hostile = dict(good, **{key: value})
        report = readiness.evaluate_preflight(hostile)
        assert report["ready"] is False
    assert any("owner accepts" in row for row in report["does_not_prove"])
    script_text = (ROOT / "scripts/statute_mutant_rerun_readiness.py").read_text(encoding="utf-8")
    assert "SIGNS-CLOSURE-GATE" not in script_text
    assert "generate_full_split" not in script_text


def test_rerun_readiness_separates_completion_outcome_currency_and_owner_acceptance() -> None:
    readiness = _rerun_readiness_script()
    built = readiness.build()
    semantics = built["measurement_adoption_owner_semantics"]
    assert [row["question"] for row in semantics["independent_questions"]] == [
        "measurement_completion",
        "measurement_outcome",
        "suite_currency_and_adoption",
        "owner_acceptance",
    ]
    assert any(
        "completed run does not imply an all-killed report" in row
        for row in semantics["non_implications"]
    )
    assert any(
        "byte-fresh adoption check does not imply that survivors are absent" in row
        for row in semantics["non_implications"]
    )
    protocol = built["full_run_reading_protocol"]
    assert any("script exits zero" in row for row in protocol["completion_means"])
    assert "that every mutant was killed" in protocol["completion_does_not_mean"]
    assert "that the owner accepts the report" in protocol["completion_does_not_mean"]
    assert any(
        "survivor is a valid measurement outcome" in row
        for row in protocol["valid_negative_or_limiting_outcomes"]
    )
    assert any("--regeneration-only" in row for row in protocol["not_a_completed_refresh"])
    assert protocol["post_run_reading_order"][-1] == (
        "only then apply the owner's separately chosen acceptance policy"
    )
    choice = built["exact_rerun_unit"]["measurement_command_choice"]
    assert choice["rule"] == "choose exactly one measurement path for one measurement"
    assert choice["initial_path"] == "full-mutant-run-fresh"
    assert "same content-keyed journal" in choice["conditional_path"]
    assert (
        "not completion of the interrupted measurement"
        in choice["fresh_restart_after_interruption"]
    )


def test_adoption_ladder_matches_the_adoption_script_and_selects_none() -> None:
    readiness = _rerun_readiness_script()
    built = readiness.build()
    ladder = built["adoption_ladder_strongest_first"]
    assert [row["class"] for row in ladder] == list(readiness.sra.CLASSES)
    assert [row["strength_order_strongest_first"] for row in ladder] == list(
        range(1, len(readiness.sra.CLASSES) + 1)
    )
    assert all(row["is_an_owner_acceptance_choice"] is False for row in ladder)
    adoption = json.loads(ADOPTION_RECORD.read_text(encoding="utf-8"))
    actual = adoption["evidence_class"]
    exact = {row["class"]: row["is_the_exact_class_on_this_tree"] for row in ladder}
    assert exact[actual] is True
    assert all(value is False for cls, value in exact.items() if cls != actual)
    at_least = {row["class"]: row["the_class_on_this_tree_is_at_least_this"] for row in ladder}
    for cls, value in at_least.items():
        assert value is readiness.sra.at_least(actual, cls)
    assert ladder[0]["byte_freshness_meaning"].startswith("strict byte identity")
    assert ladder[1]["byte_freshness_meaning"].startswith("byte-fresh only")


def test_integration_quotation_boundary_is_artifact_backed_and_conservative() -> None:
    readiness = _rerun_readiness_script()
    built = readiness.build()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    quotation = built["integration_quotation_before_fresh_full_run"]
    assert quotation["status"] == "conservative semantic boundary; not an owner acceptance policy"
    assert "fresh full control-plus-every-mutant run" in quotation["applies_until"]
    rows = {row["key"]: row for row in quotation["artifact_backed_state_integration_may_quote"]}
    assert set(rows) == {
        "committed_report_scope",
        "current_currency_state",
        "content_support",
        "differing_suite_files",
        "open_residual",
    }
    scope = rows["committed_report_scope"]
    assert report["run_on"]["commit"] in scope["statement"]
    assert str(report["n_mutants"]) in scope["statement"]
    assert str(len(report["survivors"])) in scope["statement"]
    assert str(len(report["control_failures_not_counted_as_kills"])) in scope["statement"]
    assert scope["must_cite"] == ["data/manifests/statute_mutants_report.json"]
    adoption = json.loads(ADOPTION_RECORD.read_text(encoding="utf-8"))
    state = rows["current_currency_state"]
    assert f"`{adoption['hash_state']}`" in state["statement"]
    assert f"`{adoption['evidence_class']}`" in state["statement"]
    if adoption["evidence_class"] in {"identical", "identical_but_for_files_never_run"}:
        assert quotation["operative_on_this_tree"] is False
        assert "not a new mutant run" in state["statement"]
        assert "still missing" not in rows["open_residual"]["statement"]
        assert "owner's adoption policy remains open" in rows["open_residual"]["statement"]
    else:
        assert quotation["operative_on_this_tree"] is True
        assert "not a mutant run of this tree" in state["statement"]
        assert "still missing" in rows["open_residual"]["statement"]
    forbidden = "\n".join(
        row["wording"] for row in quotation["misleading_or_forbidden_before_a_fresh_full_run"]
    )
    for wording in (
        "the mutants are killed on this tree",
        "the report is current, byte-identical or identical on this tree",
        "there are no survivors on this tree",
        "the control list is stable or current",
        "mutation testing validates this integration or suite",
        "issue 21 or the owner policy is satisfied",
    ):
        assert wording in forbidden
    assert any(
        "name the report's run commit" in row
        for row in quotation["minimum_non_misleading_qualifications"]
    )
    contexts = {row["context"]: row for row in quotation["contexts"]}
    assert contexts["integration status or merge notes"]["may_not_quote_as"].startswith(
        "validation"
    )
    assert "closure" in contexts["closure, tag or signoff discussion"]["may_not_quote_as"]


def test_owner_policy_package_prices_axes_without_deciding_or_recommending() -> None:
    readiness = _rerun_readiness_script()
    built = readiness.build()
    package = built["owner_policy_package"]
    assert package["gate"] == "issue-21-mutant-report-policy"
    assert package["state"] == "open"
    assert package["no_option_is_recommended_or_in_force"] is True
    assert [axis["axis"] for axis in package["decision_axes_none_decided"]] == [
        "adoption_floor_for_evidence_quotation",
        "measurement_outcome_floor",
        "integration_use_before_a_fresh_run",
        "validation_and_merge_enforcement",
        "rerun_trigger_and_cadence",
        "hash_scope_and_uncompared_inputs",
    ]
    for axis in package["decision_axes_none_decided"]:
        assert axis["question"]
        assert len(axis["options"]) >= 3
        for option in axis["options"]:
            assert option["means"]
            assert option["cost_or_consequence"]
            assert option["leaves_open"]
            assert "selected" not in option and "recommended" not in option
    required = "\n".join(package["what_an_owner_decision_entry_must_state"])
    assert "adoption floor separately" in required
    assert "outcome sufficiency" in required
    assert "who is authorized to execute" in required
    assert "exact closure signing line" in required
    impossible = "\n".join(package["what_no_owner_entry_can_do"])
    assert "byte-identical by wording alone" in impossible
    assert "turn kills_supported into a mutant run" in impossible
    assert built["owner_policy"]["selected_class"] is None


def test_generated_document_carries_the_deepened_boundary_and_no_decision() -> None:
    readiness = _rerun_readiness_script()
    text = readiness.DOC.read_text(encoding="utf-8")
    assert "Measurement, adoption and owner acceptance are different questions" in text
    assert "What integration may quote before a fresh full run" in text
    assert "Owner-policy package; no option chosen" in text
    assert "The fresh and resume blocks are alternatives, not sequential halves" in text
    assert "exit status zero means the measurement process completed" in text
    assert "not an owner acceptance policy" in text
    assert "every option below is undecided" in text
    assert "the mutants are killed on this tree" in text  # named only as forbidden wording


# --- timeout, journal and resume controls (D246) -------------------------------------------------


def test_pytest_timeout_is_interruption_never_a_verdict(monkeypatch, tmp_path: Path) -> None:
    script = _script()

    def times_out(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=["pytest"], timeout=1)

    monkeypatch.setattr(script.subprocess, "run", times_out)
    try:
        script._pytest(tmp_path, (), timeout_seconds=1)
    except script.PytestTimeout as exc:
        assert exc.timeout_seconds == 1
        assert "rerun to resume" in str(exc)
    else:  # pragma: no cover - the negative control is the absence of the exception
        raise AssertionError("a pytest timeout reached measurement code as a verdict")


def test_journal_mirror_restore_rows_and_preservation_controls(tmp_path: Path, monkeypatch) -> None:
    script = _script()
    mirror_root = tmp_path / "mirrors"
    monkeypatch.setenv(script.MIRROR_ENV, str(mirror_root))
    journal = tmp_path / "journal.jsonl"
    tree_key = "a" * 64
    run_id = "run-unit-test"
    mirror = mirror_root / tree_key[:16] / f"{run_id}.jsonl"

    script._journal_add(
        journal,
        script.RUN_META_KEY,
        {"tree_key": tree_key, "run_id": run_id},
        mirror,
        tree_key,
        run_id,
    )
    script._journal_add(journal, "control", ["tests/example.py::test_x"], mirror, tree_key, run_id)
    assert mirror.read_bytes() == journal.read_bytes()
    latest = json.loads((mirror.parent / "latest.json").read_text(encoding="utf-8"))
    assert latest["tree_key"] == tree_key
    assert latest["journal_file"] == mirror.name

    mirrored_bytes = mirror.read_bytes()
    with journal.open("a", encoding="utf-8") as handle:
        handle.write("{cut short\n")
    done = script._journal_read(journal)
    assert script.measurement_journal_rows(done) == {"control": ["tests/example.py::test_x"]}
    assert done[script.RUN_META_KEY]["run_id"] == run_id

    journal.unlink()
    restored = script._restore_journal_from_mirror(journal, tree_key)
    assert restored == mirror
    assert journal.read_bytes() == mirrored_bytes
    journal.unlink()
    assert script._restore_journal_from_mirror(journal, "b" * 64) is None
    assert not journal.exists()
    journal.write_bytes(mirrored_bytes)

    preserved = script._preserve_journal(journal)
    assert preserved is not None and preserved.read_bytes() == mirrored_bytes
    assert not journal.exists()


def test_journal_lock_liveness_is_conservative_and_not_a_measurement(tmp_path: Path) -> None:
    script = _script()
    lock = tmp_path / "active-lock.json"
    assert script._live_lock(lock) is None
    script._write_json_atomic(lock, {"pid": 99999999, "run_id": "dead"})
    assert script._live_lock(lock) is None

    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)", "statute_mutants.py"]
    )
    try:
        deadline = time.monotonic() + 2
        while not script._pid_is_live_runner(proc.pid) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert script._pid_is_live_runner(proc.pid) is True
        token = {"pid": proc.pid, "run_id": "live"}
        assert script._acquire_lock(lock, token) is None
        held_by = script._acquire_lock(lock, {"pid": proc.pid, "run_id": "other"})
        assert held_by is not None and held_by["pid"] == proc.pid
    finally:
        proc.kill()
        proc.wait()
    assert script._pid_is_live_runner(proc.pid) is False


def test_execution_preconditions_are_exact_operational_controls() -> None:
    script = _script()
    head = "a" * 40
    assert (
        script.execution_precondition_problems(
            head,
            head,
            None,
            require_validation=True,
            require_heavy=True,
        )
        == []
    )
    missing = script.execution_precondition_problems(
        head,
        None,
        "no receipt of this commit",
        require_validation=True,
        require_heavy=True,
    )
    assert any("validation receipt" in row and "no receipt" in row for row in missing)
    assert any("heavyweight authorization is absent" in row for row in missing)
    mismatch = script.execution_precondition_problems(
        head,
        "b" * 40,
        None,
        require_validation=True,
        require_heavy=True,
    )
    assert mismatch == [f"heavyweight authorization names another commit than HEAD ({head})"]
    dirty = script.execution_precondition_problems(
        head,
        head,
        None,
        require_validation=True,
        require_heavy=True,
        tracked_lines=[" M tests/test_statute_mutants_report.py"],
    )
    assert dirty == [
        "the tracked tree is not clean before the measurement; exact validation evidence names the clean commit, not these changes"
    ]
    assert (
        script.execution_precondition_problems(
            head,
            None,
            "no receipt of this commit",
            require_validation=False,
            require_heavy=False,
        )
        == []
    )


@needs_git_checkout
def test_controlled_full_run_refuses_before_pytest_without_validation_and_heavy_authorization(
    tmp_path: Path,
) -> None:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(tmp_path / "home"),
        "TMPDIR": str(tmp_path / "tmp"),
        "PYTHONPATH": "src",
        "CONTABENCH_STATUTE_MUTANT_JOURNAL_MIRROR_DIR": str(tmp_path / "mirrors"),
        "CONTABENCH_VALIDATE_RECEIPTS": str(tmp_path / "receipts"),
    }
    env.pop("CONTABENCH_STATUTE_MUTANTS_HEAVY_COMMIT", None)
    (tmp_path / "tmp").mkdir()
    (tmp_path / "receipts").mkdir()
    proc = subprocess.run(
        [
            sys.executable,
            "scripts/statute_mutants.py",
            "--fresh",
            "--require-validation-receipt",
            "--require-heavy-authorization",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 2
    assert "execution precondition refused" in proc.stderr
    assert "validation receipt" in proc.stderr
    assert "heavyweight authorization is absent" in proc.stderr
    assert "control:" not in proc.stdout


@needs_git_checkout
def test_controlled_resume_refuses_when_no_same_content_journal_exists(tmp_path: Path) -> None:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(tmp_path / "home"),
        "TMPDIR": str(tmp_path / "tmp"),
        "PYTHONPATH": "src",
        "CONTABENCH_STATUTE_MUTANT_JOURNAL_MIRROR_DIR": str(tmp_path / "mirrors"),
    }
    (tmp_path / "tmp").mkdir()
    proc = subprocess.run(
        [
            sys.executable,
            "scripts/statute_mutants.py",
            "--pytest-timeout-seconds",
            "14400",
            "--require-journal",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 2
    assert "no usable same-content journal or mirror exists" in proc.stderr
    assert "control:" not in proc.stdout


def test_readiness_resume_controls_are_generated_and_preflight_rejects_a_live_lock() -> None:
    readiness = _rerun_readiness_script()
    built = readiness.build()
    commands = {row["id"]: row["command"] for row in built["commands"]}
    assert "--require-journal" in commands["full-mutant-run-resume"]
    assert "--pytest-timeout-seconds 14400" in commands["full-mutant-run-fresh"]
    assert "interruption evidence rather than a verdict" in "\n".join(built["limits"])
    assert any("live-process lock" in row for row in built["refusal_rules"])
    checks = {row["check"] for row in built["preflight_checks"]}
    assert "no_live_statute_mutant_runner" in checks
    assert "exact_validation_receipt_green" in checks
    assert "heavy_authorization_matches_head" in checks
    heavy = next(
        row
        for row in built["preflight_checks"]
        if row["check"] == "heavy_authorization_matches_head"
    )
    assert "external heavyweight authorization was actually granted" in heavy["does_not_prove"]
    document = (ROOT / "docs/STATUTE_MUTANT_RERUN_READINESS.md").read_text(encoding="utf-8")
    assert "deliberately not satisfied or assigned by the command blocks" in document
    assert "setting it without the external heavyweight authorization is misuse" in document


def _freshness_endgame_script():
    spec = importlib.util.spec_from_file_location(
        "statute_freshness_endgame",
        ROOT / "scripts/statute_freshness_endgame.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_statute_freshness_endgame_manifest_and_document_are_current() -> None:
    endgame = _freshness_endgame_script()
    assert endgame.compare_outputs() == []
    built = endgame.build()
    assert built["schema"] == "contabench.statute_freshness_endgame.v1"
    adoption = json.loads(
        (ROOT / "data/manifests/statute_report_adoption.json").read_text(encoding="utf-8")
    )
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    state = built["state_on_this_tree"]
    assert state["hash_state"] == adoption["hash_state"]
    assert state["evidence_class"] == adoption["evidence_class"]
    assert state["n_kills_supported"] == len(adoption["rows"]["kills_supported"])
    assert state["n_kills_not_supported"] == len(adoption["rows"]["kills_not_supported"])
    assert state["n_survivors_in_report"] == len(report["survivors"])
    assert built["inputs"]["report"]["sha256"] == hashlib.sha256(REPORT.read_bytes()).hexdigest()


def test_endgame_gap_decomposition_is_exactly_derived_from_committed_inputs() -> None:
    endgame = _freshness_endgame_script()
    built = endgame.build()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    adoption = json.loads(
        (ROOT / "data/manifests/statute_report_adoption.json").read_text(encoding="utf-8")
    )
    gap = built["exact_gap_decomposition"]
    differing = {entry["path"] for entry in adoption["files_that_differ"]}
    assert {entry["path"] for entry in gap["files"]} == differing
    # Row-bearing is a machine property, not a typed claim: recompute it from the rows.
    row_files = set()
    for row in report["rows"]:
        for test in row.get("behaviour_tests_failing", []) + row.get("byte_gates_failing", []):
            row_files.add(test.split("::")[0])
    for entry in gap["files"]:
        if entry["classification"] == "row_bearing":
            assert entry["path"] in row_files
        else:
            assert not entry["rows_of_the_report_naming_its_tests"]
    assert gap["totals"]["differing"] == len(differing)
    assert gap["totals"]["row_bearing"] == sum(
        1 for entry in gap["files"] if entry["classification"] == "row_bearing"
    )
    # On this tree no moved file is row-bearing, which is exactly why the class is
    # kills_supported rather than partly_supported; a future tree may differ, and then
    # the adoption record's own rows decide, never this table.
    if adoption["evidence_class"] == "kills_supported":
        assert gap["totals"]["row_bearing"] == 0
    never_run = [e for e in gap["files"] if e["classification"] == "never_run_on_a_mutant"]
    for entry in never_run:
        assert entry["would_execute_on_a_mutant"] is False


def test_endgame_blast_radius_counts_rows_not_predictions() -> None:
    endgame = _freshness_endgame_script()
    built = endgame.build()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    expect: dict[str, set[str]] = {}
    for row in report["rows"]:
        for test in row.get("behaviour_tests_failing", []):
            expect.setdefault(test.split("::")[0], set()).add(row["id"])
    radius = {e["test_file"]: e for e in built["support_blast_radius"]["files"]}
    for rel, ids in expect.items():
        assert radius[rel]["n_killed_rows_resting_on_its_behaviour_tests"] == len(ids)
        assert set(radius[rel]["rows"]) == ids
    total = sum(e["n_killed_rows_resting_on_its_behaviour_tests"] for e in radius.values())
    assert total >= report["n_mutants"]  # rows rest on more than one file


def test_endgame_regeneration_boundary_matches_the_report() -> None:
    endgame = _freshness_endgame_script()
    built = endgame.build()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    regen = built["regeneration_boundary"]
    assert regen["n_regeneration_gates"] == len(report["regeneration_gates"])
    assert (
        regen["rows_killed_only_by_a_regeneration_gate"]
        == report["killed_only_by_regeneration_gate"]
    )
    expect_alongside = sum(
        1
        for row in report["rows"]
        if row.get("byte_gates_failing") and row.get("killed_by_behaviour_test")
    )
    assert regen["n_rows_killed_by_behaviour_with_byte_gates_also_failing"] == expect_alongside
    assert regen["decided"] is None
    assert len(regen["owner_readings_none_decided"]) == 3
    assert {r["reading"] for r in regen["owner_readings_none_decided"]} == {
        "vacuous satisfaction",
        "standing obligation",
        "defer to the first non-empty report",
    }


def test_endgame_precondition_chain_is_ordered_and_never_self_evident() -> None:
    endgame = _freshness_endgame_script()
    built = endgame.build()
    chain = built["precondition_chain_to_byte_identity"]
    assert [link["n"] for link in chain["links"]] == [1, 2, 3, 4, 5, 6, 7]
    receipt_link = chain["links"][1]
    assert "validation receipt" in receipt_link["link"]
    assert "blocked upstream" in receipt_link["state"]
    assert "cannot hold a receipt of itself" in receipt_link["state"]
    reading = receipt_link["machine_reading"]
    assert isinstance(reading["committed_validate_receipts_of_commits"], list)
    assert all(
        not commit.endswith(".portable")
        for commit in reading["committed_validate_receipts_of_commits"]
    )
    heavy = chain["links"][2]
    assert "operator-local" in heavy["state"] or "never committed" in heavy["state"]
    owner = chain["links"][6]
    assert "issue-21-mutant-report-policy" in owner["state"]
    assert "cannot be closed inside statute machinery" in chain["endgame_fact"]
    assert "goes behind the moment" in chain["recurrence_is_structural"]


def test_endgame_never_treats_kills_supported_as_adoption_or_closure() -> None:
    endgame = _freshness_endgame_script()
    built = endgame.build()
    text = json.dumps(built)
    assert '"decided": true' not in text and '"decided":true' not in text
    assert "kills_supported is never owner adoption or closure" in built["decides_nothing"]
    nevers = built["owner_facing_consequences"]["never_owner_adoption_or_closure"]
    joined = " ".join(nevers)
    for forbidden in (
        "not a measurement of this tree",
        "not owner adoption",
        "not closure",
        "not validation",
        "does not reverify survivors",
    ):
        assert forbidden in joined
    # No endgame path is marked chosen or recommended anywhere.
    for path in built["endgame_paths_priced_none_chosen"]:
        assert "chosen" not in path and "recommended" not in path
    document = (ROOT / "docs/STATUTE_FRESHNESS_ENDGAME.md").read_text(encoding="utf-8")
    assert "never owner adoption or closure" in document
    assert "cannot refresh the report until that chain exists" in document


def test_endgame_consumer_surfaces_are_the_committed_ones() -> None:
    endgame = _freshness_endgame_script()
    built = endgame.build()
    closure = json.loads((ROOT / "data/manifests/closure_matrix.json").read_text(encoding="utf-8"))
    gates = {g["id"] for g in closure["gates"]}
    surfaces = built["owner_facing_consequences"]["surfaces"]
    gate_surfaces = [s for s in surfaces if s["surface"].startswith("closure gate")]
    for surface in gate_surfaces:
        gate_id = surface["surface"].removeprefix("closure gate ")
        assert gate_id in gates
        assert gate_id in endgame.MUTANT_GATES
    assert len(gate_surfaces) == len(endgame.MUTANT_GATES)
    assert any("mutant-survivor" in s["surface"] for s in surfaces)
    assert any("mutant-report-of-the-tagged-tree" in s["surface"] for s in surfaces)
    for surface in surfaces:
        assert surface["may_never_say_while_kills_supported"]
        assert surface["deferral_consequence"]


def test_endgame_gap_classification_logic_on_small_inputs() -> None:
    endgame = _freshness_endgame_script()
    report = {
        "rows": [
            {
                "id": "M01",
                "behaviour_tests_failing": ["tests/test_engine.py::test_rule"],
                "byte_gates_failing": ["tests/test_gates.py::test_manifest"],
            }
        ],
        "control_failures_not_counted_as_kills": ["tests/test_meta.py::test_follower"],
    }
    freshness = {"never_run_on_a_mutant": {"tests/test_report.py": "never run"}}
    adoption = {
        "files_that_differ": [
            {"path": "tests/test_engine.py", "how": "changed", "role": "test_module"},
            {"path": "tests/test_meta.py", "how": "changed", "role": "test_module"},
            {"path": "tests/test_idle.py", "how": "was added", "role": "test_module"},
            {"path": "tests/test_report.py", "how": "changed", "role": "test_module"},
        ],
        "test_files_reading_a_file_that_moved": {},
        "rows": {"kills_not_supported": ["M01"]},
    }
    gap = endgame.gap_decomposition(report, freshness, adoption)
    by_path = {e["path"]: e for e in gap["files"]}
    assert by_path["tests/test_engine.py"]["classification"] == "row_bearing"
    assert by_path["tests/test_engine.py"]["rows_of_the_report_naming_its_tests"] == ["M01"]
    assert by_path["tests/test_meta.py"]["classification"] == "control_bearing"
    assert by_path["tests/test_idle.py"]["classification"] == "executing_not_row_bearing"
    assert by_path["tests/test_report.py"]["classification"] == "never_run_on_a_mutant"
    assert by_path["tests/test_report.py"]["would_execute_on_a_mutant"] is False
    assert "read the rows of the adoption record" in gap["why_the_class_is_what_it_is"]
    radius = endgame.support_blast_radius(report, adoption)
    engine = next(f for f in radius["files"] if f["test_file"] == "tests/test_engine.py")
    assert engine["n_killed_rows_resting_on_its_behaviour_tests"] == 1
    assert engine["has_moved_since_the_run"] is True


# --- control evidence: a control list must be derivable again and given twice (wave 21) --------
CONTROL_RECORD = ROOT / "data/manifests/statute_control_reproducibility.json"


def _control_evidence():
    spec = importlib.util.spec_from_file_location(
        "statute_control_evidence", ROOT / "scripts/statute_control_evidence.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fake_control_sink(script, sink: dict, failed: list[str], tree: str = "/scratch/copy") -> None:
    """What `_pytest` puts in an evidence sink, for a control that failed `failed`."""
    stdout = "".join(f"FAILED {test} - AssertionError: bytes differ\n" for test in failed)
    sink.update(
        {
            "argv": [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                *[arg for test in script.TESTS_NOT_RUN for arg in ("--deselect", test)],
            ],
            "env": {"PYTHONPATH": f"{tree}/src", "PATH": "/usr/bin:/bin", "HOME": tree},
            "cwd": tree,
            "timeout_seconds": 60,
            "machine_before": script.machine_observation(),
            "started_at": "2026-01-01T00:00:00Z",
            "ended_at": "2026-01-01T00:10:00Z",
            "returncode": 1 if failed else 0,
            "stdout": stdout,
            "stderr": "",
            "elapsed_seconds": {"wall": 600.0, "monotonic": 600.0, "boottime": 600.0},
            "children_cpu_seconds": 590.0,
            "heartbeat": {"interval_seconds": 1.0, "ticks": 599, "longest_gap_seconds": 1.01},
            "machine_after": script.machine_observation(),
            "failed": sorted(set(failed)),
        }
    )


def _run_fake_measurement(monkeypatch, tmp_path: Path, controls: list[list[str]]):
    """`main()` of the mutant script with every pytest process replaced; returns (script, rc)."""
    script = _script()
    given = iter(controls)

    def fake_run(mutant, targets, skip=(), without=(), timeout_seconds=0, evidence=None):
        if mutant is not None:
            return ["tests/test_rules_and_invariants.py::test_states_the_rule"]
        failed = sorted(next(given))
        assert evidence is not None, "a control was run without an evidence sink"
        _fake_control_sink(script, evidence, failed)
        return failed

    tree = tmp_path / "tree"
    (tree / "data/manifests").mkdir(parents=True)
    (tree / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(script, "_run", fake_run)
    monkeypatch.setattr(script, "ROOT", tree)
    monkeypatch.setattr(script, "REPORT", tree / "data/manifests/statute_mutants_report.json")
    monkeypatch.setattr(script, "FRESHNESS", tree / "data/manifests/statute_mutants_freshness.json")
    monkeypatch.setattr(
        script, "ORIGIN", tree / "data/manifests/statute_mutants_report_origin.json"
    )
    monkeypatch.setattr(script, "_tree_key", lambda: "c" * 64)
    monkeypatch.setattr(
        script, "_git_state", lambda: {"commit": "d" * 40, "tracked_files_changed": []}
    )
    monkeypatch.setattr(
        script, "suite_file_sha256", lambda root=None: {"tests/test_a.py": "e" * 64}
    )
    monkeypatch.setattr(script, "freshness", lambda root=None: {"state": "current"})
    monkeypatch.setattr(script.tempfile, "tempdir", str(scratch))
    monkeypatch.setenv(script.MIRROR_ENV, str(tmp_path / "mirrors"))
    monkeypatch.setattr(sys, "argv", ["statute_mutants.py", "--fresh"])
    return script, tree, script.main()


def test_a_measurement_keeps_its_control_and_runs_it_twice(monkeypatch, tmp_path: Path) -> None:
    control = ["tests/test_meta.py::test_bytes", "tests/test_meta.py::test_more_bytes"]
    script, tree, rc = _run_fake_measurement(monkeypatch, tmp_path, [control, list(control)])
    assert rc == 0
    evidence = _control_evidence()
    report = json.loads(script.REPORT.read_text(encoding="utf-8"))
    block = report[script.CONTROL_EVIDENCE_KEY]
    assert block["replication"] == {
        "what": block["replication"]["what"],
        "equal": True,
        "only_in_control": [],
        "only_in_replicate": [],
    }
    bundle = tree / block["bundle_dir"]
    assert sorted(p.name for p in bundle.iterdir()) == sorted(
        [
            "evidence.json",
            "journal.jsonl",
            *[
                f"{report['measurement_journal_run_id']}.{phase}.{stream}.txt"
                for phase in script.CONTROL_PHASES
                for stream in ("stdout", "stderr")
            ],
        ]
    )
    # The list in the report is what the retained bytes give, and every requirement is met.
    assert evidence.evidence_problems(report, tree) == []

    def broken(change) -> list[str]:
        copy = tmp_path / f"copy-{len(list(tmp_path.glob('copy-*')))}"
        shutil.copytree(tree, copy)
        altered = json.loads(json.dumps(report))
        change(altered, copy / block["bundle_dir"])
        return evidence.evidence_problems(altered, copy)

    # Negative controls: each loss of evidence is named, none is read around.
    assert broken(lambda r, b: r.pop(script.CONTROL_EVIDENCE_KEY)) == [
        "the report carries no control_evidence block: its control list is node ids only, "
        "and neither the journal nor any output of the control is in the tree"
    ]
    assert "the journal of the run is not in the tree" in broken(
        lambda r, b: (b / "journal.jsonl").unlink()
    )
    assert "the journal's control row is not the report's control list" in broken(
        lambda r, b: r["control_failures_not_counted_as_kills"].append("tests/test_x.py::test_y")
    )
    stdout_name = block["phases"]["control"]["stdout_file"]
    assert "control: stdout file is not the bytes the run recorded" in broken(
        lambda r, b: (b / stdout_name).write_text("FAILED tests/test_x.py::test_y - no\n", "utf-8")
    )
    assert "control: stdout file is not in the tree" in broken(
        lambda r, b: (b / stdout_name).unlink()
    )
    assert "control: no output of the pytest process was retained" in broken(
        lambda r, b: r[script.CONTROL_EVIDENCE_KEY]["phases"].update(control={"retained": False})
    )
    assert "the control was not run a second time" in broken(
        lambda r, b: r[script.CONTROL_EVIDENCE_KEY].pop("replication")
    )
    assert "the environment of the run is not recorded in full" in broken(
        lambda r, b: r[script.CONTROL_EVIDENCE_KEY]["environment"].pop("pytest")
    )
    assert "the replication the report states is not what the journal rows give" in broken(
        lambda r, b: r[script.CONTROL_EVIDENCE_KEY]["replication"].update(equal=False)
    )
    assert "control: the command does not deselect every test the script never runs" in broken(
        lambda r, b: r[script.CONTROL_EVIDENCE_KEY]["phases"]["control"].update(
            argv=[sys.executable, "-m", "pytest", "-q"]
        )
    )


def test_a_control_that_is_not_given_twice_writes_no_report_and_keeps_its_evidence(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    first = ["tests/test_meta.py::test_bytes", "tests/test_meta.py::test_only_once"]
    second = ["tests/test_meta.py::test_bytes"]
    script, tree, rc = _run_fake_measurement(monkeypatch, tmp_path, [first, second])
    assert rc == 1
    assert not script.REPORT.exists(), "a report was written from a control that did not repeat"
    assert "no report written" in capsys.readouterr().err
    bundles = list((tree / script.CONTROL_EVIDENCE_DIR).iterdir())
    assert len(bundles) == 1
    kept = json.loads((bundles[0] / "evidence.json").read_text(encoding="utf-8"))
    assert kept["replication"]["equal"] is False
    assert kept["replication"]["only_in_control"] == ["tests/test_meta.py::test_only_once"]
    assert kept["replication"]["only_in_replicate"] == []
    # The journal outside the tree ends in a state that is neither completion nor a verdict.
    journal = next((tmp_path / "scratch").glob("statute_mutants_*.jsonl"))
    meta = script._journal_read(journal)[script.RUN_META_KEY]
    assert meta["measurement_state"] == script.CONTROL_NOT_REPRODUCED_STATE
    # Handed to the reader as if it were a report, the same evidence is refused.
    evidence = _control_evidence()
    as_report = {
        "measurement_journal_run_id": kept["run_id"],
        "python": kept["environment"]["python"],
        "control_failures_not_counted_as_kills": sorted(first),
        script.CONTROL_EVIDENCE_KEY: kept,
    }
    assert any(
        "did not give the same list twice" in why
        for why in evidence.evidence_problems(as_report, tree)
    )


def test_a_resumed_control_row_without_retained_output_is_said_not_to_be_retained() -> None:
    script = _script()
    block = script.control_evidence_block(
        "run-x",
        "c" * 64,
        ["tests/test_meta.py::test_bytes"],
        ["tests/test_meta.py::test_bytes"],
        {"control": None, "control_replicate": None},
        [{"process_id": 1, "started_at": "2026-01-01T00:00:00Z"}],
        b"",
    )
    assert [block["phases"][p]["retained"] for p in script.CONTROL_PHASES] == [False, False]
    assert block["replication"]["equal"] is True, "equal lists; still not retained evidence"


def test_pytest_evidence_sink_holds_what_the_list_is_read_from(tmp_path: Path) -> None:
    script = _script()
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_a.py").write_text(
        "def test_fails() -> None:\n    assert 1 == 2\n\n\ndef test_passes() -> None:\n    pass\n",
        encoding="utf-8",
    )
    sink: dict = {}
    failed = script._pytest(tmp_path, (), evidence=sink)
    assert failed == ["tests/test_a.py::test_fails"] == sink["failed"]
    assert script.failed_nodes(sink["stdout"], sink["stderr"], sink["returncode"]) == failed
    assert "assert 1 == 2" in sink["stdout"], "the failure text is what a later reader needs"
    assert sink["returncode"] == 1
    assert set(sink["env"]) == {"PYTHONPATH", "PATH", "HOME"}
    assert set(sink["elapsed_seconds"]) == {"wall", "monotonic", "boottime"}
    assert sink["heartbeat"]["longest_gap_seconds"] >= 0
    for key in ("machine_before", "machine_after"):
        assert {"observed_at", "load_average_1_5_15", "other_pytest_processes"} <= set(sink[key])
    kept = script.retain_pytest_output(tmp_path / "mirror" / "run-x.control", sink)
    assert "stdout" not in kept and "stderr" not in kept
    stored = (tmp_path / "mirror" / kept["stdout_file"]).read_bytes()
    assert hashlib.sha256(stored).hexdigest() == kept["stdout_sha256"]
    environment = script.measurement_environment()
    assert "node" not in environment and "user" not in environment
    assert environment["temp_dir_is_passed_to_pytest"] is False


def test_committed_control_record_is_what_the_tree_gives_and_states_no_cause() -> None:
    evidence = _control_evidence()
    record = json.loads(CONTROL_RECORD.read_text(encoding="utf-8"))
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert record["schema"] == evidence.SCHEMA
    assert record["report"]["sha256"] == hashlib.sha256(REPORT.read_bytes()).hexdigest(), (
        "run `make statute-control-evidence`"
    )
    # The part that needs no history is held on every copy of the tree.
    partial = evidence.record_without_history(report, ROOT)
    assert record["evidence_problems"] == partial["evidence_problems"]
    assert record["adoption_refusals"] == partial["adoption_refusals"]
    assert record["adoptable"] is (not partial["adoption_refusals"])
    assert record["registered_reproductions"] == evidence.claims(report, ROOT)
    assert record["control_state"] in evidence.STATES
    assert (record["control_state"] == evidence.STATE_REPRODUCED) is record["adoptable"]
    assert record["required"] == evidence.REQUIRED
    assert record["limits"] == evidence.LIMITS
    # No cause is asserted, here or by a later edit of the constant.
    assert record["cause"] == evidence.CAUSE
    assert record["cause"]["established"] is False
    assert record["cause"]["not_tested_and_not_asserted"]
    for claim in record["registered_reproductions"]:
        assert claim["read"], "a registered document no longer matches its patterns"
        assert claim["its_counts_add_up"]
        if claim["concerns_the_committed_report"]:
            # The document counted the list the tree carries; its numbers are read, not typed.
            assert claim["control_failures_it_says_the_report_lists"] == len(
                report["control_failures_not_counted_as_kills"]
            )
    if not (ROOT / ".git").exists():
        missing_history("no git history in this copy")
    built = evidence.record(ROOT)
    if not built["comparison"]["read"]:
        missing_history("a run commit of a carried report is not in this clone")
    assert CONTROL_RECORD.read_text(encoding="utf-8") == evidence.render(built), (
        "run `make statute-control-evidence`"
    )
    for transition in built["comparison"]["transitions"]:
        counts = transition["control_failures"]
        assert counts["later"] == counts["in_both"] + counts["only_in_the_later"]
        assert counts["earlier"] == counts["in_both"] + counts["only_in_the_earlier"]
        assert counts["only_in_the_later"] == sum(
            row["control_failures_only_in_the_later"] for row in transition["per_file"]
        )


def test_a_registered_reproduction_is_read_strictly_and_stands_only_against_its_run(
    tmp_path: Path,
) -> None:
    evidence = _control_evidence()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    spec = evidence.CLAIMS[0]
    target = tmp_path / spec["document"]
    target.parent.mkdir(parents=True)
    text = (ROOT / spec["document"]).read_text(encoding="utf-8")
    target.write_text(text, encoding="utf-8")
    read = evidence.claims(report, tmp_path)[0]
    assert read == evidence.claims(report, ROOT)[0]
    # Another run: the document does not stand against it, and is not read as agreement either.
    other = {**report, "measurement_journal_run_id": "run-20990101T000000Z-1"}
    assert evidence.claims(other, tmp_path)[0]["concerns_the_committed_report"] is False
    # A sentence said twice is not read at all, and an unread document refuses adoption.
    target.write_text(text + "\n" + text, encoding="utf-8")
    twice = evidence.claims(report, tmp_path)[0]
    assert twice["read"] is False
    assert any(
        "could not be read" in why
        for why in evidence.record_without_history(other, tmp_path)["adoption_refusals"]
    )
    target.unlink()
    assert evidence.claims(report, tmp_path)[0]["why_not"] == "the document is not in the tree"


def test_adoption_check_refuses_any_required_class_while_the_control_is_not_adoptable(
    monkeypatch, capsys
) -> None:
    ad = _adoption()
    if not (ROOT / ".git").exists():
        missing_history("no git history in this copy")
    assert ad.control_refusals(ROOT) == _control_evidence().adoption_refusals(ROOT)
    monkeypatch.setattr(ad, "at_least", lambda cls, required: True)
    monkeypatch.setattr(ad, "control_refusals", lambda root: [])
    without = ad.check(ROOT, ad.CLASSES[0])
    if without == 3:
        missing_history("a run commit of a committed report is not in this clone")
    capsys.readouterr()
    monkeypatch.setattr(ad, "control_refusals", lambda root: ["planted: the control was not kept"])
    assert max(without, 2) == ad.check(ROOT, ad.CLASSES[0])
    assert without < 2, "the class alone would have passed"
    err = capsys.readouterr().err
    assert "control of the report: planted: the control was not kept" in err
    assert "refused whatever the class" in err
    # Without a required class the check adopts nothing; it still names the refusal.
    assert ad.check(ROOT) == without
    assert "planted: the control was not kept" in capsys.readouterr().err
