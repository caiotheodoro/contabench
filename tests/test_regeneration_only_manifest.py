"""The regeneration-only recheck: what it writes cannot depend on, or name, its own check.

`scripts/statute_mutants.py --regeneration-only` writes
`data/manifests/statute_mutants_regeneration_only.json` while the committed report lists a mutant
under `killed_only_by_regeneration_gate`. Through wave 3 the test that checked that file was one
of the tests the recheck ran: it failed in the control whenever the file was behind the report,
the file written then listed it as a control failure, and a second run on the same tree wrote
another file. The report of D089 lists no such mutant, so there is no file in the tree now and
the mode writes none; the hardening is kept for the day a full run lists one (`DECISIONS.md`
D106, `ISSUES.md` 21).

No test below plants a mutant, starts pytest, or reads the committed report or a committed
recheck file. Each builds a report of its own that lists three mutants and stands in for the
pytest runs with outcomes made up here. Those outcomes are fixtures: they are not a record of
what any mutant fails, and no number in a document may be taken from them. The check of the
committed file is `tests/test_statute_mutants_report.py`, which is never run on a mutant.

This file refers to the recheck file and is therefore not in `ENGINE_TESTS`; the first tests
say so.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RULE_TESTS = "tests/test_regeneration_only_mutants.py"
REPORT_CHECKS = "tests/test_statute_mutants_report.py"
THIS_FILE = "tests/test_regeneration_only_manifest.py"
# The id the wave-3 file recorded as failing. No test of that name is in the tree.
WAVE3_SELF_CHECK = (
    f"{RULE_TESTS}::test_recheck_names_a_test_of_this_file_for_every_regeneration_only_mutant"
)
COMMITTED_CHECK = f"{REPORT_CHECKS}::test_recheck_file_is_absent_or_one_this_script_wrote_for_the_committed_report"
LISTED = ["M01", "M14", "M48"]


def _script():
    spec = importlib.util.spec_from_file_location(
        "statute_mutants", ROOT / "scripts/statute_mutants.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _test_names(rel: str) -> list[str]:
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
    return [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]


def _report(script, tmp_path: Path, listed: list[str] | None = None) -> Path:
    """A report of this mutant list that lists `listed`; nothing of the committed report."""
    path = tmp_path / "report.json"
    report = {
        "mutants_sha256": script.mutants_sha256(),
        "killed_only_by_regeneration_gate": LISTED if listed is None else listed,
    }
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return path


def _outcomes(script) -> tuple[list[str], dict[str, list[str]]]:
    """Made-up outcomes of the shape a run gives: one byte gate, one rule test per mutant."""
    control = [f"tests/test_rfb_receipt.py::{_test_names('tests/test_rfb_receipt.py')[0]}"]
    rules = _test_names(RULE_TESTS)
    failed = {mid: sorted([*control, f"{RULE_TESTS}::{rules[i]}"]) for i, mid in enumerate(LISTED)}
    return control, failed


def _stand_in(script, control, failed, calls: list) -> None:
    """Replace the pytest runs with the outcomes given."""

    def run(mutant, targets, skip=(), without=()):
        calls.append((mutant[0] if mutant else None, targets, tuple(skip), tuple(without)))
        return list(control if mutant is None else failed[mutant[0]])

    script._run = run


def _built(script, tmp_path: Path) -> tuple[dict, dict]:
    """A recheck file the mode writes for the report of `_report`, and that report."""
    report_path = _report(script, tmp_path)
    control, failed = _outcomes(script)
    _stand_in(script, control, failed, [])
    out = tmp_path / "built.json"
    assert script._regeneration_only(report_path, out) == 0
    return (
        json.loads(out.read_text(encoding="utf-8")),
        json.loads(report_path.read_text(encoding="utf-8")),
    )


# --- where the checks live ----------------------------------------------------------------------


def test_no_file_the_recheck_runs_holds_a_check_of_the_recheck_file() -> None:
    script = _script()
    assert script.RECHECK_CHECK_FILES == (REPORT_CHECKS, THIS_FILE)
    for rel in script.RECHECK_CHECK_FILES:
        assert rel not in script.ENGINE_TESTS
        assert (ROOT / rel).exists()
    assert script.RULE_TEST_FILE == RULE_TESTS
    assert RULE_TESTS in script.ENGINE_TESTS
    # The wave-3 check is gone from the file the recheck runs and stays deselected by name.
    assert WAVE3_SELF_CHECK == script.RECHECK_TEST
    assert WAVE3_SELF_CHECK.split("::")[1] not in (ROOT / RULE_TESTS).read_text(encoding="utf-8")
    assert WAVE3_SELF_CHECK in script.TESTS_NOT_RUN
    # The check of the committed file is a test of a whole file that no run on a mutant runs.
    assert COMMITTED_CHECK.split("::")[1] in _test_names(REPORT_CHECKS)
    assert REPORT_CHECKS in script.TESTS_NOT_RUN


def test_no_test_file_the_recheck_runs_refers_to_the_recheck_file() -> None:
    script = _script()
    assert script.recheck_readers() == []
    assert script.regeneration_only_refusal() == []
    # The scan is not blind: the two files that may refer to the file are found.
    assert script.recheck_readers(ROOT, script.RECHECK_CHECK_FILES) == list(
        script.RECHECK_CHECK_FILES
    )


READERS = {
    "path_in_a_string": (
        "import json\n"
        'X = json.load(open("data/manifests/statute_mutants_regeneration_only.json"))\n'
    ),
    "path_in_an_f_string": 'N = ".json"\nP = f"data/manifests/statute_mutants_regeneration_only{N}"\n',
    "path_in_bytes": 'P = b"statute_mutants_regeneration_only.json"\n',
    "name_of_the_script": "def test_x(script):\n    return script.REGENERATION_ONLY.read_text()\n",
    "relative_name_of_the_script": "def test_x(script):\n    return script.RECHECK_REL\n",
    "staleness_imported": "from statute_mutants import regeneration_only_staleness\n",
    "staleness_called": "def test_x(script):\n    assert not script.regeneration_only_staleness()\n",
    "problems_called": "def test_x(s):\n    assert not s.regeneration_only_problems(None, {})\n",
    "a_file_that_does_not_parse": "def test_x(:\n",
}
NOT_READERS = {
    "module_docstring": '"""data/manifests/statute_mutants_regeneration_only.json records."""\nX = 1\n',
    "function_docstring": (
        'def test_x():\n    """statute_mutants_regeneration_only.json"""\n    assert True\n'
    ),
    "comment": "# statute_mutants_regeneration_only.json and REGENERATION_ONLY\nX = 1\n",
    "the_report": 'P = "data/manifests/statute_mutants_report.json"\n',
}


@pytest.mark.parametrize("name", sorted(READERS))
def test_a_planted_reader_of_the_recheck_file_is_found(name: str, tmp_path: Path) -> None:
    script = _script()
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_planted.py").write_text(READERS[name], encoding="utf-8")
    (tmp_path / "tests/test_clean.py").write_text("X = 1\n", encoding="utf-8")
    files = ("tests/test_clean.py", "tests/test_planted.py", "tests/test_absent.py")
    assert script.recheck_readers(tmp_path, files) == ["tests/test_planted.py"]


@pytest.mark.parametrize("name", sorted(NOT_READERS))
def test_prose_about_the_recheck_file_is_not_a_reader(name: str, tmp_path: Path) -> None:
    script = _script()
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_planted.py").write_text(NOT_READERS[name], encoding="utf-8")
    assert script.recheck_readers(tmp_path, ("tests/test_planted.py",)) == []


@pytest.mark.parametrize(
    "where", [RULE_TESTS, "tests/test_statute_mutants.py", "tests/conftest.py"]
)
def test_the_wave3_check_put_back_in_a_file_the_recheck_runs_is_a_refusal(
    where: str, tmp_path: Path
) -> None:
    # Negative control on the tree's own files: the check as wave 3 had it, appended to a file
    # the recheck runs or to a conftest pytest would load with them.
    script = _script()
    (tmp_path / "tests").mkdir()
    for rel in script.ENGINE_TESTS:
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    assert script.regeneration_only_refusal(tmp_path) == []
    wave3_check = (
        "\n\ndef test_recheck_names_a_test_of_this_file_for_every_regeneration_only_mutant():\n"
        "    import json\n"
        "    from pathlib import Path\n"
        '    recheck = Path("data/manifests/statute_mutants_regeneration_only.json")\n'
        '    assert json.loads(recheck.read_text())["still_only_regeneration_gate"] == []\n'
    )
    target = tmp_path / where
    before = target.read_text(encoding="utf-8") if target.exists() else ""
    target.write_text(before + wave3_check, encoding="utf-8")
    refusal = script.regeneration_only_refusal(tmp_path)
    assert len(refusal) == 1 and where in refusal[0], refusal


# --- the run cannot read the file back ----------------------------------------------------------


def test_the_copy_a_recheck_run_is_made_in_does_not_hold_the_recheck_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = _script()
    source = tmp_path / "source"
    report_rel = str(script.REPORT.relative_to(ROOT))
    for rel in script.MUTATED_FILES:
        (source / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, source / rel)
    (source / "data/manifests").mkdir(parents=True)
    (source / "tests").mkdir()
    (source / report_rel).write_text('{"a report": 1}\n', encoding="utf-8")
    (source / script.RECHECK_REL).write_text('{"a recheck of before": 1}\n', encoding="utf-8")
    few = [*script.MUTATED_FILES, script.RECHECK_REL, report_rel]
    monkeypatch.setattr(script, "ROOT", source)
    monkeypatch.setattr(script, "_tracked_files", lambda: few)
    mutant = script.MUTANTS[0]
    for label, planted in (("control", None), ("mutant", mutant)):
        with_file, without_file = tmp_path / f"{label}-with", tmp_path / f"{label}-without"
        script._prepare(with_file, planted)
        script._prepare(without_file, planted, (script.RECHECK_REL,))
        assert (with_file / script.RECHECK_REL).is_file()  # the full run still copies it
        assert not (without_file / script.RECHECK_REL).exists()
        # Leaving the file out changes nothing else that was copied.
        for rel in (*script.MUTATED_FILES, report_rel):
            assert (without_file / rel).read_bytes() == (with_file / rel).read_bytes()
        assert (without_file / report_rel).read_bytes() == (source / report_rel).read_bytes()
    assert script.COMMENT in (tmp_path / "control-without" / mutant[1]).read_text(encoding="utf-8")
    planted_text = (tmp_path / "mutant-without" / mutant[1]).read_text(encoding="utf-8")
    assert mutant[5] in planted_text and mutant[4] not in planted_text
    # A tree that never held the file is copied all the same.
    (source / script.RECHECK_REL).unlink()
    monkeypatch.setattr(script, "_tracked_files", lambda: few[:-2] + [report_rel])
    script._prepare(tmp_path / "no-file", None, (script.RECHECK_REL,))


def test_every_run_of_the_recheck_leaves_the_file_out_and_deselects_the_gates(
    tmp_path: Path,
) -> None:
    script = _script()
    report_path = _report(script, tmp_path)
    control, failed = _outcomes(script)
    calls: list = []
    _stand_in(script, control, failed, calls)
    out = tmp_path / "out.json"
    assert script._regeneration_only(report_path, out) == 0
    assert [c[0] for c in calls] == [None, *LISTED]
    for _mid, targets, skip, without in calls:
        assert targets == script.ENGINE_TESTS
        assert skip == script.REGENERATION_GATES
        assert without == (script.RECHECK_REL,)
    written = json.loads(out.read_text(encoding="utf-8"))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert script.regeneration_only_problems(written, report) == []
    assert written["schema_version"] == 2
    assert written["report_sha256"] == hashlib.sha256(report_path.read_bytes()).hexdigest()
    assert written["still_only_regeneration_gate"] == []
    assert not set(written["test_file_sha256"]) & set(script.RECHECK_CHECK_FILES)
    assert WAVE3_SELF_CHECK in written["tests_not_run"]
    # The committed report is not the one read, and nothing was written beside it.
    assert not script.REGENERATION_ONLY.exists() or script.REPORT != report_path


@pytest.mark.parametrize(
    "before", ["absent", "garbage", "version_1_with_its_own_check", "current", "another_report"]
)
def test_what_the_recheck_writes_does_not_depend_on_what_the_file_held(
    before: str, tmp_path: Path
) -> None:
    # The pytest runs are stood in for, so this pins the part of the script between the runs
    # and the file. That the runs do not read the file is the tests above; no real run of the
    # mode was made for D106, because the committed report lists no mutant to plant.
    script = _script()
    report_path = _report(script, tmp_path)
    control, failed = _outcomes(script)
    _stand_in(script, control, failed, [])
    reference = tmp_path / "reference.json"
    assert script._regeneration_only(report_path, reference) == 0
    target = tmp_path / "target.json"
    current = json.loads(reference.read_text(encoding="utf-8"))
    if before == "garbage":
        target.write_text("{not json", encoding="utf-8")
    elif before == "version_1_with_its_own_check":
        old = copy.deepcopy(current)
        _wave3_shape(old)
        target.write_text(json.dumps(old), encoding="utf-8")
    elif before == "current":
        target.write_bytes(reference.read_bytes())
    elif before == "another_report":
        current["report_sha256"] = "0" * 64
        current["rows"] = current["rows"][:1]
        target.write_text(json.dumps(current), encoding="utf-8")
    assert script._regeneration_only(report_path, target) == 0
    assert target.read_bytes() == reference.read_bytes()


def test_the_recheck_starts_no_run_while_a_file_it_runs_reads_the_recheck_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    script = _script()
    report_path = _report(script, tmp_path)
    out = tmp_path / "out.json"

    def no_run(*_args, **_kwargs):
        raise AssertionError("a pytest run was started")

    script._run = no_run
    script.recheck_readers = lambda *_a, **_k: [RULE_TESTS]
    assert script._regeneration_only(report_path, out) == 1
    assert not out.exists()
    assert RULE_TESTS in capsys.readouterr().err
    # The same when a file that checks the recheck file is put among the files run.
    script.recheck_readers = lambda *_a, **_k: []
    for rel in script.RECHECK_CHECK_FILES:
        engine_tests = script.ENGINE_TESTS
        script.ENGINE_TESTS = (*engine_tests, rel)
        assert script._regeneration_only(report_path, out) == 1
        assert not out.exists()
        assert rel in capsys.readouterr().err
        script.ENGINE_TESTS = engine_tests


def test_a_report_that_lists_no_mutant_starts_no_run_and_writes_and_deletes_nothing(
    tmp_path: Path,
) -> None:
    # D089: beside a report that lists none the file is a leftover, and the mode is not what
    # removes it. It is refused by the check and named by `--check`.
    script = _script()
    report_path = _report(script, tmp_path, [])

    def no_run(*_args, **_kwargs):
        raise AssertionError("a pytest run was started")

    script._run = no_run
    # Not even the scan decides anything here: there is nothing to run.
    script.recheck_readers = lambda *_a, **_k: [RULE_TESTS]
    out = tmp_path / "out.json"
    assert script._regeneration_only(report_path, out) == 0
    assert not out.exists()
    out.write_text('{"left": "over"}', encoding="utf-8")
    assert script._regeneration_only(report_path, out) == 0
    assert out.read_text(encoding="utf-8") == '{"left": "over"}'
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert script.regeneration_only_problems(None, report) == []
    assert script.regeneration_only_problems({"left": "over"}, report) == [
        "delete the recheck file: the report lists no mutant for it"
    ]
    # And a file is owed as soon as the report lists one.
    report["killed_only_by_regeneration_gate"] = ["M01"]
    assert script.regeneration_only_problems(None, report) == [
        "no recheck file, and the report lists mutants for one"
    ]
    assert script.regeneration_only_problems([], report) == [
        "the recheck file is not a JSON object"
    ]


def test_the_mode_refuses_a_report_of_another_mutant_list(tmp_path: Path) -> None:
    script = _script()
    report_path = _report(script, tmp_path)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["mutants_sha256"] = "0" * 64
    report_path.write_text(json.dumps(report), encoding="utf-8")

    def no_run(*_args, **_kwargs):
        raise AssertionError("a pytest run was started")

    script._run = no_run
    assert script._regeneration_only(report_path, tmp_path / "out.json") == 1
    assert not (tmp_path / "out.json").exists()


# --- outcomes the mode cannot have produced -----------------------------------------------------

IMPOSSIBLE = {
    "the check of the committed file": (COMMITTED_CHECK, "never run by the recheck"),
    "a test of this file": (
        f"{THIS_FILE}::test_no_test_file_the_recheck_runs_refers_to_the_recheck_file",
        "never run by the recheck",
    ),
    "the wave-3 check under its old name": (WAVE3_SELF_CHECK, "deselected in every run"),
    "a regeneration gate": (
        "tests/test_transition_components.py::"
        "test_committed_manifest_is_what_dev_and_val_cal_regenerate_to",
        "deselected in every run",
    ),
    "the anchor test": (
        "tests/test_statute_mutants.py::test_every_mutant_anchor_occurs_exactly_once",
        "deselected in every run",
    ),
    "a test of a file outside the engine-facing files": (
        "tests/test_replay.py::test_some_other_test",
        "a file the recheck does not run",
    ),
    "a pytest process that ended on a collection error": (
        "pytest exited 2: ERROR collecting tests/test_rules_and_invariants.py",
        "is not a test",
    ),
    "a pytest process whose output names a test": (
        f"pytest exited 3: {RULE_TESTS}::test_x INTERNALERROR",
        "is not a test",
    ),
    "a file name alone": (RULE_TESTS, "is not a test"),
}


@pytest.mark.parametrize("name", sorted(IMPOSSIBLE))
@pytest.mark.parametrize("place", ["control", "mutant"])
def test_the_builder_refuses_an_outcome_the_recheck_cannot_have_produced(
    name: str, place: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    script = _script()
    report_path = _report(script, tmp_path)
    control, failed = _outcomes(script)
    outcome, expected = IMPOSSIBLE[name]
    if place == "control":
        control = [*control, outcome]
    else:
        failed = {**failed, LISTED[0]: [*failed[LISTED[0]], outcome]}
    with pytest.raises(ValueError, match=expected):
        script.regeneration_only_manifest(report_path.read_bytes(), control, failed)
    # The mode writes nothing then, and leaves a file that was there as it was.
    _stand_in(script, control, failed, [])
    out = tmp_path / "out.json"
    assert script._regeneration_only(report_path, out) == 1
    assert not out.exists()
    out.write_text("as it was", encoding="utf-8")
    assert script._regeneration_only(report_path, out) == 1
    assert out.read_text(encoding="utf-8") == "as it was"
    assert "no recheck file written" in capsys.readouterr().err


def test_a_mutant_whose_only_failure_is_a_pytest_crash_is_not_recorded_as_killed_by_a_rule(
    tmp_path: Path,
) -> None:
    # Before D106 the line "pytest exited N: ..." was not a control failure and so counted as a
    # test that states a rule.
    script = _script()
    report_path = _report(script, tmp_path)
    control, failed = _outcomes(script)
    failed[LISTED[1]] = ["pytest exited 2: no tests collected"]
    _stand_in(script, control, failed, [])
    out = tmp_path / "out.json"
    assert script._regeneration_only(report_path, out) == 1
    assert not out.exists()


def test_the_builder_refuses_outcomes_for_other_mutants_and_reports_it_cannot_serve(
    tmp_path: Path,
) -> None:
    script = _script()
    report_path = _report(script, tmp_path)
    control, failed = _outcomes(script)
    report_bytes = report_path.read_bytes()
    assert script.regeneration_only_manifest(report_bytes, control, failed)["n_mutants"] == 3
    with pytest.raises(ValueError, match="the report lists"):
        script.regeneration_only_manifest(
            report_bytes, control, {k: v for k, v in failed.items() if k != LISTED[0]}
        )
    with pytest.raises(ValueError, match="the report lists"):
        script.regeneration_only_manifest(
            report_bytes, control, dict(reversed(list(failed.items())))
        )
    with pytest.raises(ValueError, match="no file is written"):
        script.regeneration_only_manifest(_report(script, tmp_path, []).read_bytes(), control, {})
    other = json.loads(report_bytes)
    other["mutants_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="mutant list changed"):
        script.regeneration_only_manifest(json.dumps(other).encode(), control, failed)
    # A mutant with no failure but the byte gate is recorded as still only a regeneration gate.
    bare = {**failed, LISTED[2]: list(control)}
    out = script.regeneration_only_manifest(report_bytes, control, bare)
    assert out["still_only_regeneration_gate"] == [LISTED[2]]
    assert out["n_killed_by_a_test_that_states_a_rule"] == 2
    report = json.loads(report_bytes)
    assert script.regeneration_only_problems(out, report) == [
        f"no test states the rule of {[LISTED[2]]}"
    ]


# --- a file that is not one the script wrote ----------------------------------------------------


def _wave3_shape(recheck: dict) -> None:
    """The file as wave 3 committed it: no version, its own check a control failure."""
    for key in ("schema_version", "independent_of_this_file", "check_files_not_run"):
        del recheck[key]
    del recheck["files_left_out_of_every_copy"]
    recheck["control_failures_not_counted_as_kills"].insert(0, WAVE3_SELF_CHECK)
    for row in recheck["rows"]:
        row["byte_gates_failing"].insert(0, WAVE3_SELF_CHECK)


def _version_only(recheck: dict) -> None:
    del recheck["schema_version"]


def _check_as_control_failure(recheck: dict) -> None:
    recheck["control_failures_not_counted_as_kills"].append(COMMITTED_CHECK)


def _check_as_kill(recheck: dict) -> None:
    recheck["rows"][0]["tests_failing"].append(COMMITTED_CHECK)


def _this_file_as_kill(recheck: dict) -> None:
    recheck["rows"][0]["tests_failing"].append(
        f"{THIS_FILE}::test_no_test_file_the_recheck_runs_refers_to_the_recheck_file"
    )


def _check_file_among_files_run(recheck: dict) -> None:
    recheck["test_file_sha256"][REPORT_CHECKS] = "0" * 64


def _copies_held_the_file(recheck: dict) -> None:
    recheck["files_left_out_of_every_copy"] = []


def _check_files_not_named(recheck: dict) -> None:
    recheck["check_files_not_run"] = [THIS_FILE]


def _a_row_without_a_rule_test(recheck: dict) -> None:
    recheck["rows"][0]["tests_failing"] = []


def _a_row_without_a_rule_test_and_a_consistent_summary(recheck: dict) -> None:
    row = recheck["rows"][0]
    row["tests_failing"] = []
    row["killed_by_a_test_that_states_a_rule"] = False
    recheck["still_only_regeneration_gate"] = [row["id"]]
    recheck["n_killed_by_a_test_that_states_a_rule"] -= 1


def _a_kill_by_a_test_outside_the_rule_file(recheck: dict) -> None:
    recheck["rows"][0]["tests_failing"] = [
        "tests/test_rules_and_invariants.py::"
        + _test_names("tests/test_rules_and_invariants.py")[0]
    ]


def _a_regeneration_gate_as_kill(recheck: dict) -> None:
    recheck["rows"][0]["tests_failing"] = [
        "tests/test_statute_mutants.py::"
        "test_adversarial_audit_manifest_is_what_dev_and_val_cal_recount_to"
    ]


def _a_control_failure_as_kill(recheck: dict) -> None:
    recheck["control_failures_not_counted_as_kills"].append(recheck["rows"][0]["tests_failing"][0])


def _a_test_that_does_not_exist(recheck: dict) -> None:
    recheck["rows"][0]["tests_failing"].append(f"{RULE_TESTS}::test_a_rule_nobody_wrote")


def _a_pytest_crash_as_kill(recheck: dict) -> None:
    recheck["rows"][0]["tests_failing"] = ["pytest exited 2: no tests collected"]


def _a_row_dropped(recheck: dict) -> None:
    recheck["rows"].pop()
    recheck["n_mutants"] -= 1
    recheck["n_killed_by_a_test_that_states_a_rule"] -= 1


def _a_row_dropped_and_the_list_to_match(recheck: dict) -> None:
    _a_row_dropped(recheck)
    recheck["mutants_the_report_lists"].pop()


def _a_gate_run_after_all(recheck: dict) -> None:
    recheck["tests_not_run"].pop(
        "tests/test_transition_components.py::"
        "test_committed_manifest_is_what_dev_and_val_cal_regenerate_to"
    )


def _the_old_check_run_after_all(recheck: dict) -> None:
    recheck["tests_not_run"].pop(WAVE3_SELF_CHECK)


def _another_mutant_list(recheck: dict) -> None:
    recheck["mutants_sha256"] = "0" * 64


def _the_rule_file_not_run(recheck: dict) -> None:
    del recheck["test_file_sha256"][RULE_TESTS]


def _another_split(recheck: dict) -> None:
    recheck["splits_generated_by_the_tests_run"] = ["dev", "val_cal", "test_frozen"]


PLANTED = {
    "the file as wave 3 committed it": (_wave3_shape, "schema version 1"),
    "the wave-3 self-check with the version raised by hand": (
        lambda r: (_wave3_shape(r), r.update(schema_version=2)),
        "deselected in every run",
    ),
    "version 1 and nothing else": (_version_only, "schema version 1"),
    "the check of the file as a control failure": (
        _check_as_control_failure,
        "never run by the recheck",
    ),
    "the check of the file as a kill": (_check_as_kill, "never run by the recheck"),
    "a test of this file as a kill": (_this_file_as_kill, "never run by the recheck"),
    "a checking file among the files run": (_check_file_among_files_run, "among the files run"),
    "copies that held the file": (_copies_held_the_file, "left out of the copies"),
    "the checking files not named": (_check_files_not_named, "files that check it"),
    "a row with no rule test": (_a_row_without_a_rule_test, "not the rows without"),
    "a row with no rule test, summary to match": (
        _a_row_without_a_rule_test_and_a_consistent_summary,
        "no test states the rule",
    ),
    "a kill by a test outside the rule file": (
        _a_kill_by_a_test_outside_the_rule_file,
        f"fails no test of {RULE_TESTS}",
    ),
    "a regeneration gate as a kill": (_a_regeneration_gate_as_kill, "was not run"),
    "a control failure as a kill": (_a_control_failure_as_kill, "counted as a kill"),
    "a test that does not exist": (_a_test_that_does_not_exist, "not a test of this tree"),
    "a pytest crash as a kill": (_a_pytest_crash_as_kill, "is not a test"),
    "a row dropped": (_a_row_dropped, "rows are not the report's"),
    "a row dropped, the list to match": (
        _a_row_dropped_and_the_list_to_match,
        "rows are not the report's",
    ),
    "a gate run after all": (_a_gate_run_after_all, "missing from tests_not_run"),
    "the old check run after all": (_the_old_check_run_after_all, "missing from tests_not_run"),
    "another mutant list": (_another_mutant_list, "another mutant list"),
    "the rule file not among the files run": (_the_rule_file_not_run, "was not among the files"),
    "a split that is not dev or val_cal": (_another_split, "splits generated"),
}


@pytest.mark.parametrize("name", sorted(PLANTED))
def test_a_planted_defect_in_a_recheck_file_is_refused(name: str, tmp_path: Path) -> None:
    script = _script()
    recheck, report = _built(script, tmp_path)
    assert script.regeneration_only_problems(recheck, report) == []
    plant, expected = PLANTED[name]
    planted = copy.deepcopy(recheck)
    plant(planted)
    assert planted != recheck, "the planting changed nothing"
    problems = script.regeneration_only_problems(planted, report)
    assert any(expected in p for p in problems), problems


# --- what `--check` calls stale -----------------------------------------------------------------


def _small_tree(tmp_path: Path, script, listed: list[str]) -> Path:
    for rel in script.MUTATED_FILES:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    path = tmp_path / script.REPORT.relative_to(ROOT)
    path.parent.mkdir(parents=True)
    report = {
        "mutants_sha256": script.mutants_sha256(),
        "killed_only_by_regeneration_gate": listed,
    }
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def test_a_recheck_is_stale_once_its_report_is_replaced_and_a_leftover_when_none_is_listed(
    tmp_path: Path,
) -> None:
    script = _script()
    path = _small_tree(tmp_path, script, [])
    recheck = tmp_path / script.RECHECK_REL
    # The report lists no mutant: no file is wanted, and one that is there is a leftover.
    assert script.regeneration_only_staleness(tmp_path) == []
    recheck.write_text("{}", encoding="utf-8")
    assert "delete it" in script.regeneration_only_staleness(tmp_path)[0]
    recheck.write_text("{not json", encoding="utf-8")
    assert "delete it" in script.regeneration_only_staleness(tmp_path)[0]
    # The report lists one: the recheck must be of that report, byte for byte.
    report = json.loads(path.read_text(encoding="utf-8"))
    report["killed_only_by_regeneration_gate"] = ["M01"]
    path.write_text(json.dumps(report), encoding="utf-8")
    assert script.regeneration_only_staleness(tmp_path) == ["the recheck file is not JSON"]
    current = {
        "schema_version": script.REGENERATION_ONLY_SCHEMA,
        "mutants_sha256": script.mutants_sha256(),
        "report_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "mutated_file_sha256": script.mutated_file_sha256(tmp_path),
    }
    recheck.write_text(json.dumps(current), encoding="utf-8")
    assert script.regeneration_only_staleness(tmp_path) == []
    # A file of the older shape is stale whatever else it says.
    older = {k: v for k, v in current.items() if k != "schema_version"}
    recheck.write_text(json.dumps(older), encoding="utf-8")
    assert script.regeneration_only_staleness(tmp_path) == [
        "schema version 1, this script writes 2"
    ]
    recheck.write_text("[]", encoding="utf-8")
    assert script.regeneration_only_staleness(tmp_path) == ["the recheck file is not a JSON object"]
    recheck.write_text(json.dumps(current), encoding="utf-8")
    path.write_text(json.dumps(report, indent=1), encoding="utf-8")
    assert script.regeneration_only_staleness(tmp_path) == ["the report it rechecks was replaced"]
    path.write_text(json.dumps(report), encoding="utf-8")
    mutated = tmp_path / script.TRANSITION
    mutated.write_text(mutated.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    assert script.regeneration_only_staleness(tmp_path) == [f"{script.TRANSITION} changed"]
    recheck.unlink()
    assert script.regeneration_only_staleness(tmp_path) == ["no recheck file"]
