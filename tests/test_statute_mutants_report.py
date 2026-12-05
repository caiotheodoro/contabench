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
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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
