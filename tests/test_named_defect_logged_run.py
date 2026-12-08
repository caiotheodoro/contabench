"""The launcher that journals a full named-defect run (`scripts/named_defects_logged_run.py`).

Section 1 runs the launcher on a stand-in for `scripts/named_defects.py` in a scratch directory:
a script with the same names (`DEFECT_FILES`, `DEFECTS`, `neutral_id`, `_run_one`, `main`) whose
copies take no time. It shows that the journal holds every row the script's own report holds,
that the report is the bytes the script writes without the launcher, what a stopped run leaves,
and what `--resume` takes from an earlier journal. Section 2 holds the committed journal and log of
the run on `756faac`, which ended at its unmodified copy with exit code 1 (D164), to each other.

No test here starts `scripts/named_defects.py`, reads a file a defect is planted in, or compares
the tree with a run commit, so none fails on a comment line in a defect file.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = ROOT / "data/manifests"


def _load(name: str, path: Path):  # noqa: ANN202
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lr = _load("_logged_run_test", ROOT / "scripts/named_defects_logged_run.py")

STAND_IN = """
import argparse, json, os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEFECT_FILES = ("a.py", "b.py")
DEFECTS = (("S01", "a.py", "x", "o", "n"), ("S02", "b.py", "x", "o", "n"), ("S03", "b.py", "x", "o", "n"))
CALLS = Path(__file__).with_name("calls.txt")

def neutral_id(rel):
    return "N-" + rel[0]

def _run_one(defect):
    key = "unmodified" if defect is None else defect[0] if isinstance(defect, tuple) else neutral_id(defect)
    with CALLS.open("a") as handle:
        handle.write(key + "\\n")
    if key == os.environ.get("STAND_IN_RAISES"):
        raise RuntimeError("stopped at " + key)
    fails = defect is not None or os.environ.get("STAND_IN_BASELINE_FAILS") == "1"
    return {
        "prior_suite_fails": fails,
        "prior_suite_failing_tests": ["tests/t.py::test_" + key] if fails else [],
        "new_tests_fail": False,
        "new_failing_tests": [],
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    baseline = _run_one(None)
    if baseline["prior_suite_fails"]:
        return 1
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(_run_one, [*DEFECT_FILES, *DEFECTS]))
    report = {
        "neutral_controls": [{"id": neutral_id(r), "file": r, **x} for r, x in zip(DEFECT_FILES, results)],
        "defects": [{"id": d[0], "file": d[1], **x} for d, x in zip(DEFECTS, results[2:])],
    }
    Path(__file__).with_name("report.json").write_text(json.dumps(report, indent=2))
    return 3
"""
IDS = ["unmodified", "N-a", "N-b", "S01", "S02", "S03"]


@pytest.fixture
def clone(tmp_path, monkeypatch):  # noqa: ANN001, ANN201
    """A scratch directory with the stand-in script; the launcher is started from it."""
    root = tmp_path / "clone"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts/named_defects.py").write_text(STAND_IN, encoding="utf-8")
    monkeypatch.chdir(root)
    monkeypatch.setattr("sys.argv", ["launcher"])
    monkeypatch.delenv("STAND_IN_RAISES", raising=False)
    monkeypatch.delenv("STAND_IN_BASELINE_FAILS", raising=False)
    return root


def _start(clone: Path, journal: Path, *, resume: bool = False, workers: int = 2) -> int:
    args = argparse.Namespace(
        script=str(clone / "scripts/named_defects.py"),
        journal=str(journal),
        workers=workers,
        resume=resume,
    )
    return lr.run(args)


def _calls(clone: Path) -> list[str]:
    path = clone / "scripts/calls.txt"
    return path.read_text().split() if path.exists() else []


# --- 1. the launcher on a stand-in ---------------------------------------------------------------


def test_the_journal_holds_every_row_of_the_report_and_the_exit_code_is_the_scripts(
    clone, tmp_path
):  # noqa: ANN001
    journal = tmp_path / "journal.jsonl"
    assert _start(clone, journal) == 3
    entries = lr.read_journal(journal)
    report = json.loads((clone / "scripts/report.json").read_text())
    assert lr.journal_against_report(entries, report, IDS) == []
    assert entries[0]["event"] == "header" and entries[0]["copies_of_a_full_run"] == IDS
    assert (
        entries[0]["launcher_sha256"] == hashlib.sha256(Path(lr.__file__).read_bytes()).hexdigest()
    )
    # The unmodified copy starts and returns before any other copy starts.
    assert [(e["event"], e["id"]) for e in entries[1:3]] == [
        ("start", "unmodified"),
        ("row", "unmodified"),
    ]
    assert entries[-1]["event"] == "end" and entries[-1]["rc"] == 3
    state = lr.journal_state(entries, IDS)
    assert state["copies_with_a_row"] == IDS
    assert state["copies_started_without_a_row"] == state["copies_not_started"] == []
    assert sorted(_calls(clone)) == sorted(IDS)


def test_the_report_is_the_bytes_the_script_writes_without_the_launcher(clone, tmp_path):  # noqa: ANN001
    assert _start(clone, tmp_path / "journal.jsonl") == 3
    with_launcher = (clone / "scripts/report.json").read_bytes()
    alone = lr.load_script(clone / "scripts/named_defects.py")
    assert alone.main() == 3
    assert (clone / "scripts/report.json").read_bytes() == with_launcher


def test_a_row_of_the_journal_that_differs_from_the_report_is_named(clone, tmp_path):  # noqa: ANN001
    journal = tmp_path / "journal.jsonl"
    _start(clone, journal)
    entries = lr.read_journal(journal)
    report = json.loads((clone / "scripts/report.json").read_text())
    edited = json.loads(json.dumps(report))
    edited["defects"][1]["prior_suite_failing_tests"] = []
    assert lr.journal_against_report(entries, edited, IDS) == [
        "S02: the journal's row is not the report's"
    ]
    short = {**report, "defects": report["defects"][:-1]}
    assert "the report's rows are not the copies of a full run of the script, in order" in (
        lr.journal_against_report(entries, short, IDS)
    )
    without_s03 = [e for e in entries if e.get("id") != "S03"]
    assert "S03: the report has a row and the journal has none" in (
        lr.journal_against_report(without_s03, report, IDS)
    )
    assert "the journal has 0 end lines; one is needed" in (
        lr.journal_against_report(entries[:-1], report, IDS)
    )


def test_a_failing_unmodified_copy_is_journalled_and_no_report_is_claimed(
    clone, tmp_path, monkeypatch
):  # noqa: ANN001
    monkeypatch.setenv("STAND_IN_BASELINE_FAILS", "1")
    journal = tmp_path / "journal.jsonl"
    assert _start(clone, journal) == 1
    entries = lr.read_journal(journal)
    assert not (clone / "scripts/report.json").exists()
    assert entries[-1] == {"at": entries[-1]["at"], "event": "end", "rc": 1}
    assert lr.rows_of(entries)["unmodified"]["prior_suite_failing_tests"] == [
        "tests/t.py::test_unmodified"
    ]
    problems = lr.journal_against_report(entries, {"neutral_controls": [], "defects": []}, IDS)
    assert "the unmodified copy failed in the journal; the script writes no report then" in problems
    assert "the journal ends with rc 1: no report was written" in problems


def test_what_is_refused_before_anything_is_run(clone, tmp_path, monkeypatch):  # noqa: ANN001
    journal = tmp_path / "journal.jsonl"
    # A journal in the working tree would be copied into every planted tree.
    assert _start(clone, clone / "journal.jsonl") == 2
    assert _start(clone, clone / ".git/scratch/journal.jsonl") == 3
    (clone / "scripts/calls.txt").unlink()
    # Not started from the clone.
    monkeypatch.chdir(tmp_path)
    assert _start(clone, journal) == 2
    monkeypatch.chdir(clone)
    assert _start(clone, journal) == 3
    # A journal that exists is not written over or added to without --resume.
    before = journal.read_bytes()
    (clone / "scripts/calls.txt").unlink()
    assert _start(clone, journal) == 2
    assert journal.read_bytes() == before and _calls(clone) == []


def test_controlled_preconditions_refuse_before_a_journal_or_copy(clone, tmp_path, monkeypatch):  # noqa: ANN001
    """A refused controlled launch writes no journal header and starts no copy.

    The refusals are execution controls only. In particular the validation receipt belongs to
    `scripts/integration_gate.py`; this test substitutes fixed refusals so no validation or
    matrix measurement is run here.
    """
    head = "a" * 40
    monkeypatch.chdir(clone)
    monkeypatch.setattr(lr, "head_commit", lambda _clone: head)
    monkeypatch.setattr(lr, "worktree_status_lines", lambda _clone: [" M scripts/x.py"])
    monkeypatch.setattr(lr, "validation_receipt_refusal", lambda _clone, _head: "no receipt")
    monkeypatch.setattr(lr, "gate_check_refusal", lambda _nd, _clone: "not held")
    monkeypatch.delenv(lr.HEAVY_ENV, raising=False)
    journal = tmp_path / "refused.jsonl"
    args = argparse.Namespace(
        script=str(clone / "scripts/named_defects.py"),
        journal=str(journal),
        workers=2,
        resume=False,
        require_clean_tree=True,
        require_validation_receipt=True,
        require_heavy_authorization=True,
        require_current_gate_check=True,
    )
    assert lr.run(args) == 2
    assert not journal.exists()
    assert _calls(clone) == []

    problems = lr.execution_precondition_problems(
        head=head,
        heavy_value=None,
        validation_refusal="no receipt",
        gate_refusal="not held",
        require_clean_tree=True,
        require_validation=True,
        require_heavy=True,
        require_gate_check=True,
        status_lines=[" M scripts/x.py"],
    )
    assert len(problems) == 4
    assert any("not clean" in problem for problem in problems)
    assert any("no receipt" in problem for problem in problems)
    assert any("authorization is absent" in problem for problem in problems)
    assert any("not held" in problem for problem in problems)
    assert (
        lr.execution_precondition_problems(
            head=head,
            heavy_value=head,
            validation_refusal=None,
            gate_refusal=None,
            require_clean_tree=True,
            require_validation=True,
            require_heavy=True,
            require_gate_check=True,
            status_lines=[],
        )
        == []
    )
    assert any(
        "names another commit" in problem
        for problem in lr.execution_precondition_problems(
            head=head,
            heavy_value="b" * 40,
            validation_refusal=None,
            gate_refusal=None,
            require_clean_tree=True,
            require_validation=True,
            require_heavy=True,
            require_gate_check=True,
            status_lines=[],
        )
    )


def test_preflight_prints_the_controlling_facts_and_writes_nothing(
    clone, tmp_path, monkeypatch, capsys
):  # noqa: ANN001
    head = "c" * 40
    monkeypatch.chdir(clone)
    monkeypatch.setattr(lr, "head_commit", lambda _clone: head)
    monkeypatch.setattr(lr, "worktree_status_lines", lambda _clone: [])
    monkeypatch.setattr(lr, "validation_receipt_refusal", lambda _clone, _head: None)
    monkeypatch.setattr(lr, "gate_check_refusal", lambda _nd, _clone: None)
    monkeypatch.setenv(lr.HEAVY_ENV, head)
    journal = tmp_path / "preflight.jsonl"
    args = argparse.Namespace(
        script=str(clone / "scripts/named_defects.py"),
        journal=str(journal),
        workers=2,
        resume=False,
        require_clean_tree=True,
        require_validation_receipt=True,
        require_heavy_authorization=True,
        require_current_gate_check=True,
    )
    assert lr.preflight(args) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["head"] == head
    assert printed["problems"] == []
    assert printed["matrix_started"] is False
    assert printed["controls"] == {
        "clean_tree": True,
        "validation_receipt": True,
        "heavy_authorization": True,
        "current_gate_check": True,
    }
    assert not journal.exists() and _calls(clone) == []


def test_the_committed_gate_check_artifact_is_internally_current_and_held() -> None:
    """The mechanical gate-check precondition accepts the artifact pinned by D245.

    This compares the artifact with the script's lists and control fields only. It does not
    prove when the focused check was last rerun and is not the full neutral-control matrix.
    """
    nd = _load("_named_defects_for_gate_preflight", ROOT / "scripts/named_defects.py")
    assert lr.gate_check_refusal(nd, ROOT) is None


def test_the_gate_check_precondition_refuses_a_stale_or_unheld_artifact(tmp_path):  # noqa: ANN001
    nd = _load("_named_defects_for_gate_preflight_negative", ROOT / "scripts/named_defects.py")
    clone = tmp_path / "clone"
    manifest = clone / lr.GATE_CHECK_REL
    manifest.parent.mkdir(parents=True)
    assert lr.gate_check_refusal(nd, clone) == f"{lr.GATE_CHECK_REL} is absent"
    report = json.loads((ROOT / lr.GATE_CHECK_REL).read_text(encoding="utf-8"))
    report["byte_change_gates"] = report["byte_change_gates"][1:]
    manifest.write_text(json.dumps(report), encoding="utf-8")
    refusal = lr.gate_check_refusal(nd, clone)
    assert refusal is not None and "byte-change gate list" in refusal
    report = json.loads((ROOT / lr.GATE_CHECK_REL).read_text(encoding="utf-8"))
    report["every_listed_gate_fails_on_its_files_and_only_there"] = False
    manifest.write_text(json.dumps(report), encoding="utf-8")
    refusal = lr.gate_check_refusal(nd, clone)
    assert refusal is not None and "not held" in refusal


def test_a_stopped_run_leaves_its_rows_and_resume_runs_only_the_rest(clone, tmp_path, monkeypatch):  # noqa: ANN001
    journal = tmp_path / "journal.jsonl"
    monkeypatch.setenv("STAND_IN_RAISES", "S02")
    with pytest.raises(RuntimeError, match="stopped at S02"):
        _start(clone, journal, workers=1)
    entries = lr.read_journal(journal)
    assert entries[-1]["event"] == "end" and entries[-1]["rc"] is None
    assert "stopped at S02" in entries[-1]["raised"]
    state = lr.journal_state(entries, IDS)
    # The pool hands out every copy; the one that was stopped is the only one without a row.
    assert state["copies_with_a_row"] == ["unmodified", "N-a", "N-b", "S01", "S03"]
    assert state["copies_started_without_a_row"] == ["S02"]
    assert not (clone / "scripts/report.json").exists()

    (clone / "scripts/calls.txt").unlink()
    monkeypatch.delenv("STAND_IN_RAISES")
    assert _start(clone, journal, resume=True, workers=1) == 3
    # The unmodified copy is run again by the process that writes the report; rows are not.
    assert _calls(clone) == ["unmodified", "S02"]
    entries = lr.read_journal(journal)
    state = lr.journal_state(entries, IDS)
    assert state["headers"] == 2 and state["reused_rows"] == ["N-a", "N-b", "S01", "S03"]
    assert entries[-1]["rc"] == 3
    report = json.loads((clone / "scripts/report.json").read_text())
    assert [r["id"] for r in report["neutral_controls"] + report["defects"]] == IDS[1:]


def test_resume_takes_no_row_written_for_other_script_bytes(clone, tmp_path, monkeypatch):  # noqa: ANN001
    journal = tmp_path / "journal.jsonl"
    monkeypatch.setenv("STAND_IN_RAISES", "S03")
    with pytest.raises(RuntimeError):
        _start(clone, journal, workers=1)
    script = clone / "scripts/named_defects.py"
    script.write_text(script.read_text() + "\n# another script\n", encoding="utf-8")
    (clone / "scripts/calls.txt").unlink()
    monkeypatch.delenv("STAND_IN_RAISES")
    assert _start(clone, journal, resume=True, workers=1) == 3
    assert _calls(clone) == IDS
    assert lr.journal_state(lr.read_journal(journal), IDS)["reused_rows"] == []


def test_a_line_cut_short_by_a_stop_is_left_out(tmp_path):  # noqa: ANN001
    journal = tmp_path / "journal.jsonl"
    journal.write_text('{"event": "start", "id": "S01"}\n{"event": "row", "id": "S01", "resu', encoding="utf-8")  # fmt: skip
    assert lr.read_journal(journal) == [{"event": "start", "id": "S01"}]
    assert lr.read_journal(tmp_path / "absent.jsonl") == []


# --- Section 2: the run on `756faac` ended at the unmodified copy (D164) ------------------------

BASELINE_JOURNAL = MANIFESTS / "named_defects_756faac_baseline_exit1.journal.jsonl"
BASELINE_LOG = MANIFESTS / "named_defects_756faac_baseline_exit1.log"
RUN_COMMIT = "756faac4811a7f50c4f8a530f607fba6e2d7526e"
FAILED_IN_THE_COPY = (
    "tests/test_gb_renewal_design.py::test_the_committed_design_is_what_the_tree_gives"
)


def test_the_archived_journal_of_756faac_is_a_run_that_ended_at_its_unmodified_copy() -> None:
    entries = lr.read_journal(BASELINE_JOURNAL)
    headers = [e for e in entries if e["event"] == "header"]
    assert len(headers) == 1
    header = headers[0]
    assert header["clone_head"] == RUN_COMMIT
    assert header["clone_status"] == [] and header["resume"] is False
    state = lr.journal_state(entries, header["copies_of_a_full_run"])
    # One copy ran, the unmodified one, and no other was started: the script returns before it.
    assert state["copies_with_a_row"] == ["unmodified"]
    assert state["copies_started_without_a_row"] == []
    assert state["copies_not_started"] == header["copies_of_a_full_run"][1:]
    assert state["end"]["rc"] == 1
    row = lr.rows_of(entries)["unmodified"]
    assert row["prior_suite_failing_tests"] == [FAILED_IN_THE_COPY]
    assert row["new_tests_fail"] is False and row["new_failing_tests"] == []
    # No report can be held to it, and the check says why.
    problems = lr.journal_against_report(
        entries, {"neutral_controls": [], "defects": []}, header["copies_of_a_full_run"]
    )
    assert any("the unmodified copy failed in the journal" in p for p in problems)


def test_the_archived_log_of_756faac_says_what_its_journal_says() -> None:
    lines = BASELINE_LOG.read_text(encoding="utf-8").splitlines()
    entries = lr.read_journal(BASELINE_JOURNAL)
    assert [ln for ln in lines if ln.startswith("rc=")] == ["rc=1"]
    said = [ln for ln in lines if ln.startswith("unmodified tree does not pass")]
    assert len(said) == 1 and FAILED_IN_THE_COPY in said[0]
    assert not any(ln.startswith("wrote ") for ln in lines)
    # The shell's `git status --short` after the run printed nothing: the last line is the end.
    assert lines[-1].startswith("end=")
    assert lines[0] == "start=" + entries[1]["at"] and lines[-1] == "end=" + entries[-1]["at"]


# --- Section 3: the wave-15 lane run on `8bf0f56` ended at its unmodified copy (D255) ----------

W15_BASELINE_JOURNAL = MANIFESTS / "named_defects_8bf0f56_wave15_baseline_exit1.journal.jsonl"
W15_BASELINE_LOG = MANIFESTS / "named_defects_8bf0f56_wave15_baseline_exit1.log"
W15_RUN_COMMIT = "8bf0f56a6d0c558184679cbdb9839abe13d25389"
W15_JOURNAL_SHA256 = "76b23edb723f92152c62e5a208f29429b73964c1dbc055375f64b06444197a4e"
W15_LOG_SHA256 = "e9649e5732b6089946757d1b2356e03545c3e02b253455fb98dad9dae1a4cbf4"
W15_LAUNCHER_SHA256 = "3067d575f45b052f8125d8233ce2c895850c12f404f5598d7e8aff02b660291d"


def test_the_wave15_baseline_journal_is_byte_immutable_and_has_only_the_unmodified_row() -> None:
    assert hashlib.sha256(W15_BASELINE_JOURNAL.read_bytes()).hexdigest() == W15_JOURNAL_SHA256
    entries = lr.read_journal(W15_BASELINE_JOURNAL)
    headers = [e for e in entries if e["event"] == "header"]
    assert len(headers) == 1
    header = headers[0]
    assert header["clone_head"] == W15_RUN_COMMIT
    assert header["clone_status"] == [] and header["resume"] is False
    assert header["launcher_sha256"] == W15_LAUNCHER_SHA256
    assert header["workers"] == 3 and header["python"] == "3.12.16"
    state = lr.journal_state(entries, header["copies_of_a_full_run"])
    assert len(header["copies_of_a_full_run"]) == 29
    assert state["copies_with_a_row"] == ["unmodified"]
    assert state["copies_started_without_a_row"] == []
    assert state["copies_not_started"] == header["copies_of_a_full_run"][1:]
    assert state["reused_rows"] == [] and state["end"]["rc"] == 1
    rows = lr.rows_of(entries)
    assert sorted(rows) == ["unmodified"]
    row = rows["unmodified"]
    assert row["prior_suite_fails"] is True
    assert len(row["prior_suite_failing_tests"]) == 10
    assert row["new_tests_fail"] is False and row["new_failing_tests"] == []
    # The run cannot supply a later tree any reusable copy row: its only row is the baseline,
    # which the launcher always runs again, and no neutral or defect copy ever started.
    problems = lr.journal_against_report(
        entries, {"neutral_controls": [], "defects": []}, header["copies_of_a_full_run"]
    )
    assert any("the unmodified copy failed in the journal" in p for p in problems)
    assert any("the journal ends with rc 1: no report was written" in p for p in problems)


def test_the_wave15_baseline_log_is_byte_immutable_and_agrees_with_the_journal() -> None:
    assert hashlib.sha256(W15_BASELINE_LOG.read_bytes()).hexdigest() == W15_LOG_SHA256
    text = W15_BASELINE_LOG.read_text(encoding="utf-8")
    lines = text.splitlines()
    entries = lr.read_journal(W15_BASELINE_JOURNAL)
    row = lr.rows_of(entries)["unmodified"]
    assert [ln for ln in lines if ln.startswith("rc=")] == ["rc=1"]
    assert lines[0].startswith("unmodified tree does not pass:")
    assert not any(ln.startswith("wrote ") for ln in lines)
    for name in row["prior_suite_failing_tests"]:
        assert name in text
