"""The regeneration-only recheck file: what it must say, and that no run reads it back.

`scripts/statute_mutants.py --regeneration-only` writes
`data/manifests/statute_mutants_regeneration_only.json`. Through wave 3 the test that checked
that file was one of the tests the recheck ran. It failed in the control whenever the file was
behind the report, the file written then listed it as a control failure, and a second run on
the same tree wrote another file (`DECISIONS.md` D088). The checks are here now, in a file the
recheck does not run, and the copy of the tree a recheck run is made in does not hold the file.

No test below plants a mutant or starts pytest. They read the committed file, call the pure
parts of the script, and replace the part that starts pytest with a recording stand-in.
"""

from __future__ import annotations

import ast
import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RULE_TESTS = "tests/test_regeneration_only_mutants.py"
THIS_FILE = "tests/test_regeneration_only_manifest.py"
# The id the wave-3 file recorded as failing. The test no longer exists under that name.
WAVE3_SELF_CHECK = (
    f"{RULE_TESTS}::test_recheck_names_a_test_of_this_file_for_every_regeneration_only_mutant"
)
# Keys whose values are hashes of files or the interpreter: `--check` reports them, not a test.
ENVIRONMENT_KEYS = ("report_sha256", "mutated_file_sha256", "test_file_sha256", "python")


def _script():
    spec = importlib.util.spec_from_file_location(
        "statute_mutants", ROOT / "scripts/statute_mutants.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _committed(script) -> tuple[dict, dict]:
    return (
        json.loads(script.REGENERATION_ONLY.read_text(encoding="utf-8")),
        json.loads(script.REPORT.read_text(encoding="utf-8")),
    )


def _test_names(rel: str) -> set[str]:
    path = ROOT / rel
    if not path.exists():
        return set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}


def _problems(recheck: dict, report: dict, script) -> list[str]:
    """Why `recheck` is not a file the current script wrote for `report`; empty when it is."""
    why = []
    if recheck.get("schema_version") != script.REGENERATION_ONLY_SCHEMA:
        why.append(f"schema version {recheck.get('schema_version', 1)}")
    if recheck.get("mutants_sha256") != script.mutants_sha256():
        why.append("made from another mutant list")
    rows = recheck.get("rows", [])
    if [r["id"] for r in rows] != report["killed_only_by_regeneration_gate"]:
        why.append("rows are not the report's regeneration-only mutants, in its order")
    not_run = set(recheck.get("tests_not_run", {}))
    if not {*script.REGENERATION_GATES, *script.TESTS_NOT_RUN} <= not_run:
        why.append("a regeneration gate or a never-run test is missing from tests_not_run")
    if recheck.get("splits_generated_by_the_tests_run") != ["dev", "val_cal"]:
        why.append("splits generated are not dev and val_cal")
    if recheck.get("check_file_not_run") != script.RECHECK_CHECK_FILE:
        why.append("does not name the file that checks it")
    if recheck.get("files_left_out_of_every_copy") != [script.RECHECK_REL]:
        why.append("does not say it was left out of the copies")
    files_run = set(recheck.get("test_file_sha256", {}))
    if script.RECHECK_CHECK_FILE in files_run:
        why.append("the file that checks it was among the files run")
    control = recheck.get("control_failures_not_counted_as_kills", [])
    still = [r["id"] for r in rows if not r["tests_failing"]]
    if recheck.get("still_only_regeneration_gate") != still:
        why.append("still_only_regeneration_gate is not the rows without a failing test")
    if still:
        why.append(f"no test states the rule of {still}")
    if recheck.get("n_mutants") != len(rows):
        why.append("n_mutants is not the number of rows")
    if recheck.get("n_killed_by_a_test_that_states_a_rule") != len(rows) - len(still):
        why.append("n_killed_by_a_test_that_states_a_rule is not what the rows say")
    for row in rows:
        if row.get("killed_by_a_test_that_states_a_rule") != bool(row["tests_failing"]):
            why.append(f"{row['id']}: the verdict is not what its tests say")
        if set(row["tests_failing"]) & not_run:
            why.append(f"{row['id']}: a test that was not run is listed as failing")
        if set(row["tests_failing"]) & set(control):
            why.append(f"{row['id']}: a control failure is counted as a kill")
        if not set(row["byte_gates_failing"]) <= set(control):
            why.append(f"{row['id']}: a byte gate that is not a control failure")
        if row["tests_failing"] and not any(
            t.startswith(RULE_TESTS + "::") for t in row["tests_failing"]
        ):
            why.append(f"{row['id']} fails no test of {RULE_TESTS}")
    recorded = {
        *control,
        *(t for r in rows for t in (*r["tests_failing"], *r["byte_gates_failing"])),
    }
    for test in sorted(recorded):
        rel, _, name = test.partition("::")
        if rel == script.RECHECK_CHECK_FILE:
            why.append(f"{test} checks this file and is never run by the recheck")
        elif rel not in files_run:
            why.append(f"{test} is in a file the recheck did not run")
        # A renamed or deleted test must not stay in the file as evidence.
        elif name.split("[", 1)[0] not in _test_names(rel):
            why.append(f"{test} is not a test of this tree")
    return why


# --- the committed file -------------------------------------------------------------------------


def test_recheck_names_a_rule_test_for_every_regeneration_only_mutant() -> None:
    # File hashes are not compared here: `scripts/statute_mutants.py --check` reports a recheck
    # made on other files, as it does for the report.
    script = _script()
    recheck, report = _committed(script)
    assert _problems(recheck, report, script) == [], (
        "rerun `make statute-mutants-regeneration-only`"
    )
    assert recheck["still_only_regeneration_gate"] == []


def test_recheck_is_what_the_script_builds_from_the_outcomes_it_records() -> None:
    # A list changed by hand, or a file of an older shape, is not what the builder returns for
    # the same outcomes. The hashes of the tree and the interpreter are left out (see above).
    script = _script()
    recheck, _ = _committed(script)
    control = recheck["control_failures_not_counted_as_kills"]
    failed = {
        r["id"]: sorted({*r["tests_failing"], *r["byte_gates_failing"]}) for r in recheck["rows"]
    }
    built = script.regeneration_only_manifest(script.REPORT.read_bytes(), control, failed)
    assert list(built) == list(recheck), "keys or their order differ"
    for key in built:
        if key not in ENVIRONMENT_KEYS:
            assert built[key] == recheck[key], key


# --- negative controls on the check -------------------------------------------------------------


def _wave3_shape(recheck: dict) -> None:
    del recheck["schema_version"]
    recheck["control_failures_not_counted_as_kills"].insert(0, WAVE3_SELF_CHECK)
    for row in recheck["rows"]:
        row["byte_gates_failing"].insert(0, WAVE3_SELF_CHECK)


def _version_only(recheck: dict) -> None:
    recheck["schema_version"] = 1


def _self_check_as_control_failure(recheck: dict) -> None:
    recheck["control_failures_not_counted_as_kills"].append(
        f"{THIS_FILE}::test_recheck_names_a_rule_test_for_every_regeneration_only_mutant"
    )


def _self_check_as_kill(recheck: dict) -> None:
    recheck["rows"][0]["tests_failing"].append(
        f"{THIS_FILE}::test_recheck_names_a_rule_test_for_every_regeneration_only_mutant"
    )


def _check_file_among_files_run(recheck: dict) -> None:
    recheck["test_file_sha256"][THIS_FILE] = "0" * 64


def _copies_held_the_file(recheck: dict) -> None:
    recheck["files_left_out_of_every_copy"] = []


def _a_row_without_a_rule_test(recheck: dict) -> None:
    recheck["rows"][0]["tests_failing"] = []


def _a_row_without_a_rule_test_and_a_consistent_summary(recheck: dict) -> None:
    row = recheck["rows"][0]
    row["tests_failing"] = []
    row["killed_by_a_test_that_states_a_rule"] = False
    recheck["still_only_regeneration_gate"] = [row["id"]]
    recheck["n_killed_by_a_test_that_states_a_rule"] -= 1


def _a_regeneration_gate_as_kill(recheck: dict) -> None:
    recheck["rows"][0]["tests_failing"] = [next(iter(recheck["tests_not_run"]))]


def _a_control_failure_as_kill(recheck: dict) -> None:
    recheck["control_failures_not_counted_as_kills"].append(recheck["rows"][0]["tests_failing"][0])


def _a_test_that_does_not_exist(recheck: dict) -> None:
    recheck["rows"][0]["tests_failing"].append(f"{RULE_TESTS}::test_a_rule_nobody_wrote")


def _a_row_dropped(recheck: dict) -> None:
    recheck["rows"].pop()
    recheck["n_mutants"] -= 1
    recheck["n_killed_by_a_test_that_states_a_rule"] -= 1


def _a_gate_run_after_all(recheck: dict) -> None:
    recheck["tests_not_run"].pop(
        "tests/test_transition_components.py::"
        "test_committed_manifest_is_what_dev_and_val_cal_regenerate_to"
    )


def _another_mutant_list(recheck: dict) -> None:
    recheck["mutants_sha256"] = "0" * 64


PLANTED = {
    "the file as wave 3 committed it": (_wave3_shape, "schema version 1"),
    "the wave-3 self-check with the version raised by hand": (
        lambda r: (_wave3_shape(r), r.update(schema_version=2)),
        "is not a test of this tree",
    ),
    "version 1 and nothing else": (_version_only, "schema version 1"),
    "this file's check as a control failure": (
        _self_check_as_control_failure,
        "never run by the recheck",
    ),
    "this file's check as a kill": (_self_check_as_kill, "never run by the recheck"),
    "this file among the files run": (_check_file_among_files_run, "among the files run"),
    "copies that held the file": (_copies_held_the_file, "left out of the copies"),
    "a row with no rule test": (_a_row_without_a_rule_test, "not the rows without"),
    "a row with no rule test, summary to match": (
        _a_row_without_a_rule_test_and_a_consistent_summary,
        "no test states the rule",
    ),
    "a regeneration gate as a kill": (_a_regeneration_gate_as_kill, "was not run"),
    "a control failure as a kill": (_a_control_failure_as_kill, "counted as a kill"),
    "a test that does not exist": (_a_test_that_does_not_exist, "not a test of this tree"),
    "a row dropped": (_a_row_dropped, "rows are not the report's"),
    "a gate run after all": (_a_gate_run_after_all, "missing from tests_not_run"),
    "another mutant list": (_another_mutant_list, "another mutant list"),
}


@pytest.mark.parametrize("name", sorted(PLANTED))
def test_a_planted_defect_in_the_recheck_file_is_refused(name: str) -> None:
    script = _script()
    recheck, report = _committed(script)
    if not recheck["rows"]:
        pytest.skip("the report lists no regeneration-only mutant; nothing to plant in a row")
    plant, expected = PLANTED[name]
    planted = copy.deepcopy(recheck)
    plant(planted)
    assert planted != recheck, "the planting changed nothing"
    problems = _problems(planted, report, script)
    assert any(expected in p for p in problems), problems


def test_the_wave3_self_check_no_longer_exists_under_any_file_the_recheck_runs() -> None:
    script = _script()
    assert WAVE3_SELF_CHECK.split("::")[1] not in _test_names(RULE_TESTS)
    assert script.RECHECK_CHECK_FILE == THIS_FILE
    assert THIS_FILE not in script.ENGINE_TESTS
    assert RULE_TESTS in script.ENGINE_TESTS


# --- the run cannot read the file back ----------------------------------------------------------


def test_no_test_file_the_recheck_runs_refers_to_the_recheck_file() -> None:
    script = _script()
    assert script.recheck_readers() == []
    # The scan is not blind: this file refers to the recheck file and is found.
    assert script.recheck_readers(ROOT, (THIS_FILE,)) == [THIS_FILE]


READERS = {
    "path_in_a_string": 'import json\nX = json.load(open("data/manifests/statute_mutants_regeneration_only.json"))\n',
    "path_in_an_f_string": 'N = "regeneration_only"\nP = f"data/manifests/statute_mutants_regeneration_only{N}"\n',
    "path_in_bytes": 'P = b"statute_mutants_regeneration_only.json"\n',
    "name_of_the_script": "def test_x(script):\n    return script.REGENERATION_ONLY.read_text()\n",
    "relative_name_of_the_script": "def test_x(script):\n    return script.RECHECK_REL\n",
    "staleness_of_the_script": "from statute_mutants import regeneration_only_staleness\n",
    "staleness_called": "def test_x(script):\n    assert not script.regeneration_only_staleness()\n",
}
NOT_READERS = {
    "module_docstring": '"""Says data/manifests/statute_mutants_regeneration_only.json records."""\nX = 1\n',
    "function_docstring": 'def test_x():\n    """statute_mutants_regeneration_only.json"""\n    assert True\n',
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


def test_the_copy_a_recheck_run_is_made_in_does_not_hold_the_recheck_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = _script()
    report_rel = str(script.REPORT.relative_to(ROOT))
    # The script copies its own test files whether tracked or not, so the directory must exist.
    few = [*script.MUTATED_FILES, script.RECHECK_REL, report_rel, "tests/test_statute_mutants.py"]
    monkeypatch.setattr(script, "_tracked_files", lambda: few)
    mutant = script.MUTANTS[0]
    for label, planted in (("control", None), ("mutant", mutant)):
        with_file, without_file = tmp_path / f"{label}-with", tmp_path / f"{label}-without"
        script._prepare(with_file, planted)
        script._prepare(without_file, planted, (script.RECHECK_REL,))
        assert (with_file / script.RECHECK_REL).is_file()  # the full run still sees it
        assert not (without_file / script.RECHECK_REL).exists()
        assert (without_file / report_rel).read_bytes() == script.REPORT.read_bytes()
        # Leaving the file out changes nothing else that was copied.
        for rel in (*script.MUTATED_FILES, report_rel):
            assert (without_file / rel).read_bytes() == (with_file / rel).read_bytes()
    assert script.COMMENT in (tmp_path / "control-without" / mutant[1]).read_text(encoding="utf-8")
    planted_text = (tmp_path / "mutant-without" / mutant[1]).read_text(encoding="utf-8")
    assert mutant[5] in planted_text and mutant[4] not in planted_text


def _stand_in(script, recheck: dict, calls: list) -> None:
    """Replace the pytest runs with the outcomes the committed file records."""
    failed = {
        r["id"]: sorted({*r["tests_failing"], *r["byte_gates_failing"]}) for r in recheck["rows"]
    }

    def run(mutant, targets, skip=(), without=()):
        calls.append((mutant[0] if mutant else None, targets, skip, without))
        if mutant is None:
            return list(recheck["control_failures_not_counted_as_kills"])
        return failed[mutant[0]]

    script._run = run


def test_every_run_of_the_recheck_leaves_the_file_out_and_deselects_the_gates(
    tmp_path: Path,
) -> None:
    script = _script()
    recheck, report = _committed(script)
    calls: list = []
    _stand_in(script, recheck, calls)
    assert script._regeneration_only(tmp_path / "out.json") == 0
    assert [c[0] for c in calls] == [None, *report["killed_only_by_regeneration_gate"]]
    for _mid, targets, skip, without in calls:
        assert targets == script.ENGINE_TESTS
        assert tuple(skip) == script.REGENERATION_GATES
        assert tuple(without) == (script.RECHECK_REL,)
    written = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert _problems(written, report, script) == []


@pytest.mark.parametrize("before", ["absent", "garbage", "wave3", "committed"])
def test_what_the_recheck_writes_does_not_depend_on_what_the_file_held(
    before: str, tmp_path: Path
) -> None:
    # The pytest runs are stood in for, so this pins the part of the script between the runs
    # and the file: it writes the same bytes over nothing, over garbage, over a file of the
    # wave-3 shape and over the committed file. That the runs themselves do not read the file
    # is the three tests above; DECISIONS D088 records two real runs that agree.
    script = _script()
    recheck, _ = _committed(script)
    reference = tmp_path / "reference.json"
    _stand_in(script, recheck, [])
    assert script._regeneration_only(reference) == 0
    target = tmp_path / "target.json"
    if before == "garbage":
        target.write_text("{not json", encoding="utf-8")
    elif before == "wave3":
        old = copy.deepcopy(recheck)
        _wave3_shape(old)
        target.write_text(json.dumps(old), encoding="utf-8")
    elif before == "committed":
        target.write_bytes(script.REGENERATION_ONLY.read_bytes())
    assert script._regeneration_only(target) == 0
    assert target.read_bytes() == reference.read_bytes()


def test_the_recheck_refuses_to_start_while_a_file_it_runs_reads_the_recheck_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    script = _script()

    def no_run(*_args, **_kwargs):
        raise AssertionError("a pytest run was started")

    script._run = no_run
    script.recheck_readers = lambda *_a, **_k: [RULE_TESTS]
    assert script._regeneration_only(tmp_path / "out.json") == 1
    assert not (tmp_path / "out.json").exists()
    assert RULE_TESTS in capsys.readouterr().err
    # The same when the checking file is put among the files run.
    script.recheck_readers = lambda *_a, **_k: []
    script.ENGINE_TESTS = (*script.ENGINE_TESTS, THIS_FILE)
    assert script._regeneration_only(tmp_path / "out.json") == 1
    assert not (tmp_path / "out.json").exists()


def test_the_builder_refuses_a_failure_of_the_checking_file_and_outcomes_for_other_mutants() -> (
    None
):
    script = _script()
    recheck, _ = _committed(script)
    report_bytes = script.REPORT.read_bytes()
    control = recheck["control_failures_not_counted_as_kills"]
    failed = {r["id"]: list(r["tests_failing"]) for r in recheck["rows"]}
    own = f"{THIS_FILE}::test_recheck_names_a_rule_test_for_every_regeneration_only_mutant"
    with pytest.raises(ValueError, match="never run by the recheck"):
        script.regeneration_only_manifest(report_bytes, [*control, own], failed)
    if failed:
        first = next(iter(failed))
        with pytest.raises(ValueError, match="never run by the recheck"):
            script.regeneration_only_manifest(
                report_bytes, control, {**failed, first: [*failed[first], own]}
            )
        with pytest.raises(ValueError, match="the report lists"):
            script.regeneration_only_manifest(
                report_bytes, control, {k: v for k, v in failed.items() if k != first}
            )


def test_staleness_names_a_file_of_the_older_shape_and_a_changed_report(tmp_path: Path) -> None:
    script = _script()
    recheck, _ = _committed(script)
    for rel in (*recheck["mutated_file_sha256"], *recheck["test_file_sha256"]):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes((ROOT / rel).read_bytes())
    report_rel = str(script.REPORT.relative_to(ROOT))
    (tmp_path / report_rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / report_rel).write_bytes(script.REPORT.read_bytes())
    target = tmp_path / script.RECHECK_REL
    target.write_text(json.dumps(recheck), encoding="utf-8")
    baseline = script.regeneration_only_staleness(tmp_path)

    old = copy.deepcopy(recheck)
    _wave3_shape(old)
    target.write_text(json.dumps(old), encoding="utf-8")
    assert [w for w in script.regeneration_only_staleness(tmp_path) if w not in baseline] == [
        "schema version 1, this script writes 2"
    ]

    target.write_text(json.dumps(recheck), encoding="utf-8")
    (tmp_path / report_rel).write_bytes(script.REPORT.read_bytes() + b"\n")
    assert [w for w in script.regeneration_only_staleness(tmp_path) if w not in baseline] == [
        "the report whose list it plants changed"
    ]
