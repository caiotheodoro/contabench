"""Run `scripts/statute_mutants.py --regeneration-only` for real, in scratch copies of the tree.

The committed mutation report lists no mutant under `killed_only_by_regeneration_gate`, so in
this tree the mode plants nothing, starts no pytest process and writes nothing (D089), and the
hardening of D106 has only been tested with pytest outcomes written by hand. This script makes
the runs D106 could not: each scenario copies the tracked files to a scratch directory outside
the tree, makes that copy a git checkout of its own, puts a stand-in report there that lists
mutants, and starts the mode as a command in that copy. The mode then plants the mutants and
starts its pytest processes as it would on a tree whose report lists them.

What is a stand-in and what is not. The report in a scratch copy is the committed report with
one list replaced; no run produced it and nothing may be quoted from it. The mode, the mutants,
the engine, the test files and every pytest process are the tree's own, except for the files a
scenario says it plants. The mode's script in the copy is the same bytes as the tree's in every
scenario but one, which removes the exclusion on purpose and says so.

Every scratch copy also gets:

- a `conftest.py` at its root that appends one line to a file outside the copy when a pytest
  session starts. That is how a scenario counts the pytest processes the mode started; a
  refusal before any run is a count of zero and not an elapsed time.
- a canary test in a file the mode runs. It fails when the copy it runs in holds the file the
  mode writes. It builds the file's name from parts, which `recheck_readers` does not find
  (D106, limit 4), so the mode starts with it in place.
- an old file at the path the mode writes, added to the scratch index. The mode copies tracked
  files only, so an untracked old file would be absent from the copies whatever the mode did.

    PYTHONPATH=src python scripts/regeneration_only_exercise.py           # writes the record (minutes)
    PYTHONPATH=src python scripts/regeneration_only_exercise.py --check   # is the record of these files; no run
    PYTHONPATH=src python scripts/regeneration_only_exercise.py --only NAME[,NAME]   # prints, writes nothing

One pytest process at a time. Not part of `make validate`. The tree is not written to except
for `data/manifests/regeneration_only_exercise.json`; the committed report is read and left
alone and no recheck file is put in the tree. No model is called, no network is used, and the
tests the mode runs generate `dev` and `val_cal` only.

The record is of the files whose hashes it names. `--check` exits 1 when one of them changed;
no test compares them, for the reason the mutation report's are not compared (`ISSUES.md` 21).
"""

from __future__ import annotations

import argparse
import filecmp
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/manifests/regeneration_only_exercise.json"
MODE_SCRIPT = "scripts/statute_mutants.py"
THIS_SCRIPT = "scripts/regeneration_only_exercise.py"
REPORT_REL = "data/manifests/statute_mutants_report.json"

# The seven the report of D073 listed under `killed_only_by_regeneration_gate` (`ISSUES.md` 21).
# The committed report lists none of them; the list is a stand-in and decides nothing.
SEVEN = ("M01", "M14", "M19", "M22", "M37", "M41", "M48")
ONE = ("M01",)
# What M01 changes; the planted crash, collection error and forged lines happen only under it.
M01_HOLDS = 'transition.PIS_COFINS_CUM == Decimal("0.0365")'

# A file of `ENGINE_TESTS` that the canary and the planted tests are appended to.
HOST_TEST_FILE = "tests/test_t2_stepdown.py"
CANARY = "test_exercise_canary_this_copy_does_not_hold_the_file_the_mode_writes"
CANARY_ID = f"{HOST_TEST_FILE}::{CANARY}"
CANARY_SOURCE = f"""

def {CANARY}():
    from pathlib import Path

    name = "_".join(("statute", "mutants", "regeneration", "only")) + ".json"
    assert not (Path(__file__).resolve().parents[1] / "data" / "manifests" / name).exists()
"""
READER = "test_exercise_reader_of_the_file_the_mode_writes"
READER_SOURCE = f"""

def {READER}():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "data/manifests/statute_mutants_regeneration_only.json"
    assert json.loads(path.read_text(encoding="utf-8"))["schema_version"] == 2
"""
COLLECTION_ERROR_SOURCE = """

from decimal import Decimal as _ExerciseDecimal

from contabench.rules import transition as _exercise_transition

assert _exercise_transition.PIS_COFINS_CUM == _ExerciseDecimal("0.0365"), "exercise: planted collection error"
"""
FORGER = "test_exercise_fails_under_the_mutant_and_prints_a_line_of_its_own"
FORGER_ID = f"{HOST_TEST_FILE}::{FORGER}"
FORGER_SOURCE = f"""

def {FORGER}():
    from decimal import Decimal

    from contabench.rules import transition

    if not ({M01_HOLDS}):
        print("\\nFAILED __FORGED__")
        raise AssertionError("exercise: planted failure under the mutant")
"""
CONFTEST_SOURCE = '''"""Planted by scripts/regeneration_only_exercise.py; not a file of the tree."""


def pytest_sessionstart(session):
    with open(__LOG__, "a", encoding="utf-8") as log:
        log.write("pytest session started\\n")
'''
CONFTEST_CRASH_SOURCE = f"""    from decimal import Decimal

    import pytest

    from contabench.rules import transition

    if not ({M01_HOLDS}):
        pytest.exit("exercise: planted exit under the mutant", returncode=3)
"""
EXCLUSION = "    without = (RECHECK_REL,)\n"
EXCLUSION_REMOVED = "    without = ()\n"

# The lines a forging test prints; each is a line the mode's reader of pytest's output takes
# for an outcome. The first three name tests the mode cannot have run.
FORGED_CHECK_FILE = (
    "tests/test_statute_mutants_report.py::"
    "test_recheck_file_is_absent_or_one_this_script_wrote_for_the_committed_report"
)
FORGED_FILE_NOT_RUN = "tests/test_replay.py::test_exercise_no_such_test"
# A test of the rule file that states another mutant's rule (M48's) and does not fail on M01.
FORGED_TEST_THE_MODE_RUNS = (
    "tests/test_regeneration_only_mutants.py::"
    "test_a_rate_under_two_percent_on_an_excepted_subitem_is_not_a_floor_violation"
)

SCENARIOS = (
    "first_run_over_a_version_1_file",
    "second_run_over_the_file_the_first_wrote",
    "copy_with_and_without_the_file",
    "mode_with_the_exclusion_removed",
    "reader_in_a_file_the_mode_runs",
    "pytest_exit_under_the_mutant",
    "collection_error_under_the_mutant",
    "forged_line_of_a_file_that_checks_the_file",
    "forged_line_of_a_deselected_gate",
    "forged_line_of_a_file_the_mode_does_not_run",
    "forged_line_of_a_test_the_mode_runs",
)


def _load(root: Path, name: str = "statute_mutants"):
    spec = importlib.util.spec_from_file_location(name, root / MODE_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_sha(path: Path) -> str | None:
    return _sha(path.read_bytes()) if path.exists() else None


def stand_in_report(listed: tuple[str, ...]) -> bytes:
    """The committed report with `killed_only_by_regeneration_gate` replaced. Not a run."""
    report = json.loads((ROOT / REPORT_REL).read_text(encoding="utf-8"))
    report["killed_only_by_regeneration_gate"] = list(listed)
    report["stand_in"] = (
        "written by scripts/regeneration_only_exercise.py into a scratch copy: the committed "
        "report with killed_only_by_regeneration_gate replaced. No run produced this list."
    )
    return (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def version_1_file(script) -> bytes:
    """An old file of the shape written through wave 3: no version key, its own check as a kill."""
    old = {
        "what": "planted by scripts/regeneration_only_exercise.py; no run wrote this",
        "control_failures_not_counted_as_kills": [script.RECHECK_TEST],
        "still_only_regeneration_gate": [],
        "rows": [{"id": "M01", "tests_failing": [script.RECHECK_TEST]}],
    }
    return (json.dumps(old, indent=2) + "\n").encode("utf-8")


def _git(scratch: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=scratch, check=True, capture_output=True, text=True
    ).stdout


def build_scratch(
    scratch: Path,
    log: Path,
    listed: tuple[str, ...],
    append_to_host: str = CANARY_SOURCE,
    crash: bool = False,
    remove_exclusion: bool = False,
) -> None:
    """A git checkout of its own holding the tracked files, the stand-in and what is planted."""
    script = _load(ROOT)
    for rel in {*script._tracked_files(ROOT), MODE_SCRIPT, THIS_SCRIPT}:
        target = scratch / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, target)
    (scratch / REPORT_REL).write_bytes(stand_in_report(listed))
    (scratch / script.RECHECK_REL).write_bytes(version_1_file(script))
    conftest = CONFTEST_SOURCE.replace("__LOG__", repr(str(log)))
    if crash:
        conftest += CONFTEST_CRASH_SOURCE
    assert not (scratch / "conftest.py").exists(), "the tree has a conftest.py of its own now"
    (scratch / "conftest.py").write_text(conftest, encoding="utf-8")
    host = scratch / HOST_TEST_FILE
    assert HOST_TEST_FILE in script.ENGINE_TESTS
    host.write_text(host.read_text(encoding="utf-8") + append_to_host, encoding="utf-8")
    if remove_exclusion:
        mode = scratch / MODE_SCRIPT
        text = mode.read_text(encoding="utf-8")
        assert text.count(EXCLUSION) == 1, "the line that leaves the file out moved"
        mode.write_text(text.replace(EXCLUSION, EXCLUSION_REMOVED), encoding="utf-8")
    _git(scratch, "init", "-q")
    _git(scratch, "add", "-A", "-f")
    tracked = set(_git(scratch, "ls-files").splitlines())
    assert {script.RECHECK_REL, "conftest.py", REPORT_REL, HOST_TEST_FILE} <= tracked


def _sessions(log: Path) -> int:
    return len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0


def _without_quoted_output(line: str) -> str:
    """`line` without the tail of pytest's output the mode quotes; the exit code is kept.

    A line that is not a test is quoted by its first 80 characters, which hold a slice of
    pytest's output (a duration, a temporary path) and differ from run to run.
    """
    return re.sub(
        r"""['"]pytest exited (\d+): .*['"] is not a test""",
        r"'pytest exited \1: ...' is not a test",
        line,
    )


def _refusal(stderr: str) -> str | None:
    """The mode's last line on stderr."""
    lines = [line for line in stderr.splitlines() if line.strip()]
    return _without_quoted_output(lines[-1]) if lines else None


def run_mode(scratch: Path, log: Path) -> dict:
    """Start the mode as a command in `scratch`; what it printed, wrote and started."""
    script = _load(ROOT)
    path = scratch / script.RECHECK_REL
    before, started = _file_sha(path), _sessions(log)
    proc = subprocess.run(
        [sys.executable, MODE_SCRIPT, "--regeneration-only"],
        cwd=scratch,
        capture_output=True,
        text=True,
        env={
            "PYTHONPATH": str(scratch / "src"),
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(scratch),
        },
    )
    return {
        "exit_code": proc.returncode,
        "pytest_processes_started": _sessions(log) - started,
        "stdout": [_without_quoted_output(line) for line in proc.stdout.splitlines()],
        "refusal": _refusal(proc.stderr) if proc.returncode else None,
        "old_file_sha256": before,
        "file_sha256_after": _file_sha(path),
    }


def _written(scratch: Path) -> dict:
    script = _load(ROOT)
    return json.loads((scratch / script.RECHECK_REL).read_text(encoding="utf-8"))


def _outcomes(recheck: dict) -> list[str]:
    out = list(recheck["control_failures_not_counted_as_kills"])
    for row in recheck["rows"]:
        out += [*row["tests_failing"], *row["byte_gates_failing"]]
    return out


def _problems(scratch: Path) -> list[str]:
    """What the scratch copy's own script says against the file the mode wrote there."""
    script = _load(scratch, "statute_mutants_in_scratch")
    report = json.loads((scratch / REPORT_REL).read_text(encoding="utf-8"))
    return [
        *script.regeneration_only_problems(_written(scratch), report, scratch),
        *script.regeneration_only_staleness(scratch),
    ]


def _same_script(scratch: Path) -> bool:
    return (scratch / MODE_SCRIPT).read_bytes() == (ROOT / MODE_SCRIPT).read_bytes()


def _record(name: str, what: str, planted: list[str], listed, run: dict, expected: dict) -> dict:
    return {
        "name": name,
        "what": what,
        "planted_in_the_scratch_copy": planted,
        "mutants_the_stand_in_report_lists": list(listed),
        **run,
        "expected": expected,
        "held": all(expected.values()),
    }


COMMON = [
    "a stand-in report that lists mutants",
    "conftest.py that counts the pytest sessions started",
    f"{CANARY_ID}, which fails in a copy that holds the file the mode writes",
    "an old version-1 file at the path the mode writes, tracked in the scratch checkout",
]


def two_runs_and_the_copies(work: Path) -> list[dict]:
    """The mode twice on one scratch tree, then the copy it makes with and without the file."""
    scratch, log = work / "two-runs", work / "two-runs.log"
    scratch.mkdir()
    build_scratch(scratch, log, SEVEN)
    script = _load(ROOT)
    refusal_before = script.regeneration_only_refusal(scratch)
    first = run_mode(scratch, log)
    recheck = _written(scratch) if first["exit_code"] == 0 else {}
    outcomes = _outcomes(recheck) if recheck else []
    rows = [
        {
            "id": r["id"],
            "tests_failing": r["tests_failing"],
            "byte_gates_failing": r["byte_gates_failing"],
        }
        for r in recheck.get("rows", [])
    ]
    records = [
        _record(
            SCENARIOS[0],
            "the mode run for real over an old file of the wave-3 shape",
            COMMON,
            SEVEN,
            {
                **first,
                "control_failures_not_counted_as_kills": recheck.get(
                    "control_failures_not_counted_as_kills"
                ),
                "still_only_regeneration_gate": recheck.get("still_only_regeneration_gate"),
                "rows": rows,
            },
            {
                "the mode's script in the copy is the tree's, byte for byte": _same_script(scratch),
                "the mode did not refuse to start: the canary is not found as a reader": refusal_before
                == [],
                "exit code 0": first["exit_code"] == 0,
                "one pytest process for the control and one for each mutant listed": first[
                    "pytest_processes_started"
                ]
                == 1 + len(SEVEN),
                "the old file was replaced": first["file_sha256_after"]
                not in (None, first["old_file_sha256"]),
                "the file written is schema version 2": recheck.get("schema_version") == 2,
                "the script finds nothing against the file written": bool(recheck)
                and _problems(scratch) == [],
                "the canary failed nowhere: no copy held the old file": bool(recheck)
                and CANARY_ID not in outcomes,
                "every outcome recorded is a node id": bool(recheck)
                and all("::" in t for t in outcomes),
                "the test the old file named is not in the file written": bool(recheck)
                and script.RECHECK_TEST not in outcomes,
            },
        )
    ]
    # The file the first run wrote is now what a copy would hold, were it copied.
    _git(scratch, "add", "-A", "-f")
    second = run_mode(scratch, log)
    records.append(
        _record(
            SCENARIOS[1],
            "the mode run again on the same scratch tree, over the file the first run wrote",
            [*COMMON[:3], "the file the first run wrote, added to the scratch index"],
            SEVEN,
            second,
            {
                "exit code 0": second["exit_code"] == 0,
                "one pytest process for the control and one for each mutant listed": second[
                    "pytest_processes_started"
                ]
                == 1 + len(SEVEN),
                "the old file is the one the first run wrote": second["old_file_sha256"]
                == first["file_sha256_after"],
                "the second run wrote the same bytes as the first": second["file_sha256_after"]
                is not None
                and second["file_sha256_after"] == first["file_sha256_after"],
            },
        )
    )
    in_scratch = _load(scratch, "statute_mutants_in_scratch")
    without, holding = work / "copy-without", work / "copy-holding"
    started = _sessions(log)
    in_scratch._prepare(without, None, (in_scratch.RECHECK_REL,))
    in_scratch._prepare(holding, None, ())
    diff = filecmp.dircmp(without, holding)
    fails_without = in_scratch._pytest(without, (HOST_TEST_FILE,), in_scratch.REGENERATION_GATES)
    fails_holding = in_scratch._pytest(holding, (HOST_TEST_FILE,), in_scratch.REGENERATION_GATES)
    records.append(
        _record(
            SCENARIOS[2],
            "the copy the mode makes for a pytest run, made by the mode's own function with "
            "the file left out and with it kept, and the canary's file run in each",
            ["the scratch tree of the two runs above, unchanged"],
            SEVEN,
            {
                "pytest_processes_started": _sessions(log) - started,
                "failing_in_the_copy_without_the_file": fails_without,
                "failing_in_the_copy_holding_the_file": fails_holding,
            },
            {
                "the copy made as the mode makes it does not hold the file": not (
                    without / in_scratch.RECHECK_REL
                ).exists(),
                "a copy made without the exclusion holds it": (
                    holding / in_scratch.RECHECK_REL
                ).exists(),
                "the two copies differ in that file alone": _only_difference(diff)
                == [in_scratch.RECHECK_REL],
                "the canary passes in the copy without the file": CANARY_ID not in fails_without,
                "the canary fails in the copy holding the file": CANARY_ID in fails_holding,
            },
        )
    )
    return records


def _only_difference(diff: filecmp.dircmp, prefix: str = "") -> list[str]:
    """Paths that are in one copy only or differ; a shallow comparison of every directory."""
    out = [
        prefix + name
        for name in (*diff.left_only, *diff.right_only, *diff.diff_files, *diff.funny_files)
    ]
    for name, sub in diff.subdirs.items():
        out += _only_difference(sub, f"{prefix}{name}/")
    return sorted(out)


def exclusion_removed(work: Path) -> dict:
    scratch, log = work / "exclusion-removed", work / "exclusion-removed.log"
    scratch.mkdir()
    build_scratch(scratch, log, ONE, remove_exclusion=True)
    run = run_mode(scratch, log)
    recheck = _written(scratch) if run["exit_code"] == 0 else {}
    control = recheck.get("control_failures_not_counted_as_kills", [])
    row = (recheck.get("rows") or [{}])[0]
    return _record(
        SCENARIOS[3],
        "a defect planted in the scratch copy of the mode's script: the copies hold the old file",
        [
            *COMMON,
            f"{MODE_SCRIPT} with {EXCLUSION.strip()!r} replaced by {EXCLUSION_REMOVED.strip()!r}",
        ],
        ONE,
        {**run, "control_failures_not_counted_as_kills": control or None},
        {
            "the mode's script in the copy is not the tree's": not _same_script(scratch),
            "exit code 0": run["exit_code"] == 0,
            "the canary fails in the control: it sees a copy that holds the file": CANARY_ID
            in control,
            "the canary is a byte gate of the mutant and not a kill": CANARY_ID
            in row.get("byte_gates_failing", [])
            and CANARY_ID not in row.get("tests_failing", [CANARY_ID]),
        },
    )


def reader_refused(work: Path) -> dict:
    scratch, log = work / "reader", work / "reader.log"
    scratch.mkdir()
    build_scratch(scratch, log, SEVEN, append_to_host=CANARY_SOURCE + READER_SOURCE)
    run = run_mode(scratch, log)
    return _record(
        SCENARIOS[4],
        "a test that reads the file the mode writes, by its name, in a file the mode runs",
        [*COMMON, f"{HOST_TEST_FILE}::{READER}"],
        SEVEN,
        run,
        {
            "the mode's script in the copy is the tree's, byte for byte": _same_script(scratch),
            "exit code 1": run["exit_code"] == 1,
            "no pytest process was started": run["pytest_processes_started"] == 0,
            "the refusal names the file that holds the reader": HOST_TEST_FILE
            in (run["refusal"] or ""),
            "the old file is left as it was": run["file_sha256_after"] == run["old_file_sha256"],
        },
    )


def _not_a_kill(name: str, what: str, planted: str, work: Path, says: str, **build) -> dict:
    """A scenario in which the mode must end with exit 1, the old file untouched."""
    scratch, log = work / name, work / f"{name}.log"
    scratch.mkdir()
    build_scratch(scratch, log, ONE, **build)
    run = run_mode(scratch, log)
    lines = [line for line in run["stdout"] if line.startswith("M01 ")]
    return _record(
        name,
        what,
        [*COMMON, planted],
        ONE,
        run,
        {
            "the mode's script in the copy is the tree's, byte for byte": _same_script(scratch),
            "exit code 1": run["exit_code"] == 1,
            "one pytest process for the control and one for the mutant": run[
                "pytest_processes_started"
            ]
            == 2,
            f"the refusal says: {says}": says in (run["refusal"] or ""),
            "the line printed for the mutant says NOT DECIDED and not killed": len(lines) == 1
            and lines[0].startswith("M01 NOT DECIDED")
            and "killed" not in lines[0],
            "the old file is left as it was": run["file_sha256_after"] == run["old_file_sha256"],
        },
    )


def _forger(line: str) -> str:
    return CANARY_SOURCE + FORGER_SOURCE.replace("__FORGED__", line)


def forged_line_recorded(work: Path, first_rows: list[dict]) -> dict:
    """The limit: a forged line that names a test the mode runs is taken for an outcome."""
    name = SCENARIOS[10]
    scratch, log = work / name, work / f"{name}.log"
    scratch.mkdir()
    build_scratch(scratch, log, ONE, append_to_host=_forger(FORGED_TEST_THE_MODE_RUNS))
    run = run_mode(scratch, log)
    recheck = _written(scratch) if run["exit_code"] == 0 else {}
    row = (recheck.get("rows") or [{}])[0]
    genuine = next((r["tests_failing"] for r in first_rows if r["id"] == "M01"), None)
    return _record(
        name,
        "a limit, observed: a planted test that fails under the mutant prints a line shaped "
        "like pytest's own, naming a test of the rule file that the mutant does not fail",
        [*COMMON, f"{FORGER_ID}, printing 'FAILED {FORGED_TEST_THE_MODE_RUNS}'"],
        ONE,
        {**run, "tests_failing": row.get("tests_failing")},
        {
            "the mode's script in the copy is the tree's, byte for byte": _same_script(scratch),
            "in the first run M01 did not fail the test the forged line names": genuine is not None
            and FORGED_TEST_THE_MODE_RUNS not in genuine,
            "exit code 0: the mode does not refuse": run["exit_code"] == 0,
            "the forged test is recorded as failing on the mutant": FORGED_TEST_THE_MODE_RUNS
            in row.get("tests_failing", []),
            "the script finds nothing against the file written": bool(recheck)
            and _problems(scratch) == [],
        },
    )


def run_all(only: tuple[str, ...] = ()) -> list[dict]:
    script = _load(ROOT)
    gate = script.REGENERATION_GATES[0]
    records: list[dict] = []
    wanted = lambda *names: not only or any(n in only for n in names)  # noqa: E731
    with tempfile.TemporaryDirectory(prefix="regeneration-only-exercise-") as tmp:
        work = Path(tmp)
        first_rows: list[dict] = []
        if wanted(*SCENARIOS[:3], SCENARIOS[10]):
            trio = two_runs_and_the_copies(work)
            first_rows = trio[0]["rows"]
            records += trio
        if wanted(SCENARIOS[3]):
            records.append(exclusion_removed(work))
        if wanted(SCENARIOS[4]):
            records.append(reader_refused(work))
        not_a_test = "is not a test: a pytest process did not end as a test run"
        if wanted(SCENARIOS[5]):
            records.append(
                _not_a_kill(
                    SCENARIOS[5],
                    "pytest ends with exit code 3 before any test, under the mutant only",
                    "conftest.py calls pytest.exit(returncode=3) at session start when M01 is planted",
                    work,
                    "'pytest exited 3: ...' " + not_a_test,
                    crash=True,
                )
            )
        if wanted(SCENARIOS[6]):
            records.append(
                _not_a_kill(
                    SCENARIOS[6],
                    "a file the mode runs cannot be collected, under the mutant only",
                    f"a module-level assertion in {HOST_TEST_FILE} that fails when M01 is planted",
                    work,
                    "'pytest exited 2: ...' " + not_a_test,
                    append_to_host=CANARY_SOURCE + COLLECTION_ERROR_SOURCE,
                )
            )
        forged = (
            (
                SCENARIOS[7],
                FORGED_CHECK_FILE,
                "checks the recheck file and is never run by the recheck",
            ),
            (SCENARIOS[8], gate, "is deselected in every run of the recheck"),
            (SCENARIOS[9], FORGED_FILE_NOT_RUN, "is in a file the recheck does not run"),
        )
        for name, line, says in forged:
            if wanted(name):
                records.append(
                    _not_a_kill(
                        name,
                        "a planted test that fails under the mutant prints a line shaped like "
                        "pytest's own, naming a test the mode cannot have run",
                        f"{FORGER_ID}, printing 'FAILED {line}'",
                        work,
                        f"{line} {says}",
                        append_to_host=_forger(line),
                    )
                )
        if wanted(SCENARIOS[10]):
            records.append(forged_line_recorded(work, first_rows))
    return records


def hashed_files() -> dict[str, str]:
    """The files the record is of: both scripts, the mutated files and the files the mode runs."""
    script = _load(ROOT)
    rels = (MODE_SCRIPT, THIS_SCRIPT, REPORT_REL, *script.MUTATED_FILES, *script.ENGINE_TESTS)
    return {rel: _sha((ROOT / rel).read_bytes()) for rel in rels if (ROOT / rel).exists()}


def staleness() -> list[str]:
    """Why the committed record is not of the files as they are now."""
    if not OUT.exists():
        return ["no record"]
    record = json.loads(OUT.read_text(encoding="utf-8"))
    script = _load(ROOT)
    why = []
    if record.get("mutants_sha256") != script.mutants_sha256():
        why.append("the mutant list changed")
    if [s["name"] for s in record.get("scenarios", [])] != list(SCENARIOS):
        why.append("the scenarios are not the ones this script runs")
    now = hashed_files()
    for rel, sha in record.get("file_sha256", {}).items():
        if now.get(rel) != sha:
            why.append(f"{rel} changed")
    why += [
        f"{rel} is not in the record" for rel in now if rel not in record.get("file_sha256", {})
    ]
    return why


def build_record(scenarios: list[dict]) -> dict:
    script = _load(ROOT)
    report = json.loads((ROOT / REPORT_REL).read_text(encoding="utf-8"))
    return {
        "what": (
            "scripts/statute_mutants.py --regeneration-only started as a command in scratch "
            "copies of the tree that hold a stand-in report listing mutants; every pytest "
            "process is one the mode started"
        ),
        "written_by": f"{THIS_SCRIPT}; one pytest process at a time; no model call, no network",
        "stand_in": (
            "the report in each scratch copy is the committed report with "
            "killed_only_by_regeneration_gate replaced. No run produced that list. The "
            "committed report lists none of these mutants and is not changed, and no recheck "
            "file is written into the tree."
        ),
        "not_shown": [
            "that any mutant is killed only by a regeneration gate on this tree: the committed report says none is",
            "a run of the mode on the tree itself: there the mode plants nothing (D089)",
            "anything about the full run, which still counts a pytest crash line as a kill (ISSUES.md 21)",
            "the other mutants, or the test files outside ENGINE_TESTS",
        ],
        "limit_observed": (
            f"{SCENARIOS[10]}: the mode reads pytest's printed lines, so a failing test that "
            "prints a line naming a test the mode runs has that test recorded as failing"
        ),
        "run_on": script._git_state(),
        "python": platform.python_version(),
        "committed_report_lists": report["killed_only_by_regeneration_gate"],
        "tree_holds_a_recheck_file": script.REGENERATION_ONLY.exists(),
        "mutants_sha256": script.mutants_sha256(),
        "file_sha256": hashed_files(),
        "splits_generated_by_the_tests_run": ["dev", "val_cal"],
        "n_scenarios": len(scenarios),
        "n_held": sum(s["held"] for s in scenarios),
        "not_held": [s["name"] for s in scenarios if not s["held"]],
        "scenarios": scenarios,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="staleness of the record; no run")
    parser.add_argument("--only", default="", help="comma-separated scenario names; prints only")
    args = parser.parse_args()
    if args.check:
        why = staleness()
        for line in why:
            print(f"stale: {line}", file=sys.stderr)
        if not why:
            print(f"{OUT.relative_to(ROOT)} is of the files as they are now")
        return 1 if why else 0
    only = tuple(name for name in args.only.split(",") if name)
    unknown = [name for name in only if name not in SCENARIOS]
    if unknown:
        print(f"no such scenario: {unknown}", file=sys.stderr)
        return 1
    script = _load(ROOT)
    report_before = _file_sha(ROOT / REPORT_REL)
    scenarios = run_all(only)
    assert _file_sha(ROOT / REPORT_REL) == report_before, "the committed report was written to"
    assert not script.REGENERATION_ONLY.exists(), "a recheck file was put in the tree"
    for s in scenarios:
        print(s["name"], "held" if s["held"] else "NOT HELD", flush=True)
        for name, ok in s["expected"].items():
            if not ok:
                print(f"  not held: {name}", flush=True)
    if only:
        print(json.dumps(scenarios, indent=2, ensure_ascii=False))
        return 0 if all(s["held"] for s in scenarios) else 1
    OUT.write_text(
        json.dumps(build_record(scenarios), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return 0 if all(s["held"] for s in scenarios) else 1


if __name__ == "__main__":
    raise SystemExit(main())
