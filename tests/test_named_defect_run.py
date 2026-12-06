"""The record of the commit a named-defect run is of, what its exit code meant, and what the
check can say of a tree.

DECISIONS.md D112 and D123. `scripts/named_defects_run.py record` writes a record beside a
file of rows: `data/manifests/named_defects_run.json` for the tree's report, another path for
an archived run. Section 1 holds the rules of a record on rows written here. Section 2 holds
the states of a tree against a record, on synthetic blob ids and in a scratch repository.
Section 3 holds the committed files: the wave-4 verifier's run on `21ce3d1`, which exited 3,
and the tree's report, which has no record while it has no neutral row.

No test here reads a file a defect is planted in, or compares the tree with a record: a test
that did would fail on a comment line and be a byte-change gate itself. Whether the tree is
still the tree of a run is `make named-defects-check`, which is not part of `validate`. The
tests that need a git object skip in a copy with no `.git`, which is where
`scripts/named_defects.py` runs the suite.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):  # noqa: ANN202
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


nd = _load("_run_test_named_defects", ROOT / "scripts/named_defects.py")
ndr = _load("_run_test_named_defects_run", ROOT / "scripts/named_defects_run.py")
RUN = json.loads(ndr.RUN.read_text(encoding="utf-8")) if ndr.RUN.exists() else None
REPORT = json.loads(nd.REPORT.read_text(encoding="utf-8"))
SCRIPT_TEXT = (ROOT / ndr.SCRIPT).read_text(encoding="utf-8")
LISTS = {
    "byte_change_gates": list(nd.BYTE_CHANGE_GATES),
    "file_byte_change_gates": {rel: list(v) for rel, v in nd.FILE_BYTE_CHANGE_GATES.items()},
    "line_shift_gates": {rel: list(v) for rel, v in nd.LINE_SHIFT_GATES.items()},
}
# The lists as they were before D140 added the third kind and before the correction packaged
# from the archived rows of `98fff1a`: what the run on `21ce3d1` was made with.
ORIGINAL_LEAK_FILE_GATE = "tests/test_leak_probe_rehearsal.py::test_rehearsal_manifest_is_of_this_tree_and_every_expectation_held"
LISTS_BEFORE_D139 = {
    "byte_change_gates": list(nd.BYTE_CHANGE_GATES[:7]),
    "file_byte_change_gates": {nd.LEAK: [ORIGINAL_LEAK_FILE_GATE]},
}
LISTS_BEFORE_THE_98FFF1A_CORRECTION = {
    **LISTS_BEFORE_D139,
    "line_shift_gates": {rel: list(v) for rel, v in nd.LINE_SHIFT_GATES.items()},
}
CORRECTION_GATES_AFTER_98FFF1A = sorted(
    set(nd.BYTE_CHANGE_GATES[7:])
    | {
        gate
        for gates in nd.FILE_BYTE_CHANGE_GATES.values()
        for gate in gates
        if gate != ORIGINAL_LEAK_FILE_GATE
    }
)


def _script_before_the_98fff1a_correction(text: str) -> str:
    """The script text with exactly the gate literals of the correction removed.

    Comments are left in place because the record script hash excludes them; every duplicated
    per-file literal is removed for both files it is written out for.
    """
    for gate in CORRECTION_GATES_AFTER_98FFF1A:
        text = text.replace(f'        "{gate}",\n', "").replace(f'    "{gate}",\n', "")
    return text


RULE = "tests/test_rule.py::test_states_a_rule"
UNLISTED = "tests/test_new_manifest.py::test_committed_manifest_is_current"
COMMIT, TREE, BLOB = "c" * 40, "d" * 40, "e" * 40


def _row(ident: str, rel: str, what: str, prior: list[str], new: bool) -> dict:
    return {
        "id": ident,
        "file": rel,
        "defect": what,
        "prior_suite_fails": bool(prior),
        "prior_suite_failing_tests": sorted(prior),
        "new_tests_fail": new,
        "new_failing_tests": [f"{nd.NEW_TESTS}::test_x"] if new else [],
    }


def _full_run(extra_on_neutral: dict[str, list[str]] | None = None) -> dict:
    """What a full run writes when a comment fails its file's gates (and `extra`), and a defect
    fails those and, S05 apart, a test that states a rule."""
    extra = extra_on_neutral or {}
    neutral = [
        _row(nd.neutral_id(rel), rel, "a comment line is added", [*nd.not_counted_for(rel), *extra.get(rel, [])], False)
        for rel in nd.DEFECT_FILES
    ]  # fmt: skip
    rows = [
        _row(d[0], d[1], d[2], [*nd.gates_for(d[1]), *extra.get(d[1], []), *([] if d[0] == "S05" else [RULE])], True)
        for d in nd.DEFECTS
    ]  # fmt: skip
    return nd.summarise(rows, neutral)


def _build(report: dict, **over):  # noqa: ANN003, ANN202
    args = {
        "report": report,
        "report_rel": "data/manifests/named_defects_report.json",
        "report_bytes": nd.render(report).encode("utf-8"),
        "role": "report",
        "commit": COMMIT,
        "tree": TREE,
        "script_blob": BLOB,
        "script_source": SCRIPT_TEXT,
        "blobs": {nd.LOSS: "a" * 40, ndr.SCRIPT: BLOB, "tests/test_x.py": "b" * 40},
        "workers": 2,
        "exit_code": 0 if report["gate_list_held_by_neutral_edits"] else 3,
        "python": "3.12.0",
    }
    return ndr.build(**{**args, **over})


# ---------------------------------------------------------------------------
# 1. What a record is, and what is refused
# ---------------------------------------------------------------------------


def test_the_script_is_read_as_text_and_its_lists_and_defects_are_the_ones_it_runs_with() -> None:
    facts = ndr.script_facts(SCRIPT_TEXT)
    assert facts["gate_lists"] == LISTS
    assert facts["defect_ids"] == [d[0] for d in nd.DEFECTS]
    assert facts["defect_files"] == list(nd.DEFECT_FILES)
    for rel in nd.DEFECT_FILES:
        assert ndr.gates_for(LISTS, rel) == list(nd.gates_for(rel))


def test_the_hash_of_the_script_logic_is_not_of_the_interpreter() -> None:
    """D136: the hash was of `ast.dump`, whose text differs between the interpreters of the CI
    matrix, so the archived record was refused under one of them. The form hashed leaves out
    what an interpreter may or may not write: a field that is None, empty or a zero flag."""
    import ast

    tree = ast.parse("import os\nfrom a import b\nasync def f(x): return [x, None, 0, '0']\n")
    plain = ndr._canonical(tree)
    text = json.dumps(plain)
    assert '"lineno"' not in text and '"col_offset"' not in text
    # Fields an interpreter writes for a flag that is not set, or for nothing given.
    for name in ("is_lazy", "is_async", "type_comment", "type_params", "decorator_list", "kind"):
        assert f'"{name}"' not in text, name
    # What the code says is kept: a constant keeps its type, a relative import its level.
    assert '["Constant", "NoneType", "None"]' in text
    assert '["Constant", "int", "0"]' in text and '["Constant", "str", "\'0\'"]' in text
    relative = json.dumps(ndr._canonical(ast.parse("from . import b\n")))
    assert '"level"' in relative and '"level"' not in text
    assert ndr._canonical(ast.parse("x = 1\n")) != ndr._canonical(ast.parse("x = 2\n"))
    assert ndr._canonical(ast.parse("x = 1\n")) != ndr._canonical(ast.parse("x = '1'\n"))
    # The value for the script of the archived run, as each interpreter of the matrix gives it.
    assert (
        RECORD_21CE3D1["run_on"]["script_logic_sha256"]
        == "850164352bb7a5125d421cd4b18eef7b59f77f8e685881ae074a1de262d71ab6"
    )


def test_a_change_to_a_gate_list_or_a_comment_is_not_a_change_to_what_the_rows_are() -> None:
    logic = ndr.script_facts(SCRIPT_TEXT)["logic_sha256"]
    gate = nd.BYTE_CHANGE_GATES[0]
    assert SCRIPT_TEXT.count(f'    "{gate}",\n') == 1
    one_gate_less = SCRIPT_TEXT.replace(f'    "{gate}",\n', "")
    facts = ndr.script_facts(one_gate_less)
    assert facts["gate_lists"]["byte_change_gates"] == list(nd.BYTE_CHANGE_GATES[1:])
    assert facts["logic_sha256"] == logic
    assert ndr.script_facts(SCRIPT_TEXT + "\n# a comment\n")["logic_sha256"] == logic
    # Another defect, another neutral edit or another way to run the suite is a change.
    for old, new in (
        ('"abstention is free"', '"abstention costs nothing"'),
        ("control: a comment line, no behaviour", "control: another comment"),
        ('"-rfE"', '"-rf"'),
    ):
        assert SCRIPT_TEXT.count(old) == 1, old
        assert ndr.script_facts(SCRIPT_TEXT.replace(old, new))["logic_sha256"] != logic, old
    # A list that is computed cannot be read without running the script, and is refused.
    computed = SCRIPT_TEXT.replace(
        "BYTE_CHANGE_GATES: tuple[str, ...] = (", "BYTE_CHANGE_GATES: tuple[str, ...] = tuple(", 1
    )
    with pytest.raises(ndr.Refused, match="not a literal"):
        ndr.script_facts(computed)


def test_the_rows_are_counted_as_the_script_counts_them() -> None:
    for report in (_full_run(), _full_run({nd.RUNNER: [UNLISTED]}), REPORT):
        counted = ndr.counted(report, LISTS, list(nd.DEFECT_FILES))
        again = nd.summarise(report["defects"], report["neutral_controls"])
        assert counted == {key: again[key] for key in counted}
    assert set(ndr.counted(REPORT, LISTS, list(nd.DEFECT_FILES))) == {
        "gate_list_against_neutral_edits",
        "gate_list_held_by_neutral_edits",
        "caught_by_prior_suite_only_by_byte_change_gates",
        "caught_by_neither",
        "listed_gates_missing_from_a_row_of_their_file",
    }


def test_a_run_that_exits_0_is_recorded_with_its_meaning_and_supports_its_count() -> None:
    report = _full_run()
    record = _build(report)
    assert record["schema"] == ndr.SCHEMA and record["role"] == "report"
    assert record["exit_code"] == 0 and record["exit_code_means"] == ndr.EXIT_CODES[0]
    assert record["file_is_as_the_run_wrote_it"] is True
    assert record["file_sha256"] is None  # the tree's report may be resummarised
    assert record["rows_sha256"] == ndr.rows_sha256(report)
    assert record["rows"]["neutral_rows"] == {rel: nd.neutral_id(rel) for rel in nd.DEFECT_FILES}
    assert record["gate_lists_of_the_run"] == record["gate_lists_of_the_file"] == LISTS
    assert record["gate_lists_changed_after_the_run"] == {"added": {}, "removed": {}}
    assert record["with_the_lists_of_the_run"] == record["with_the_lists_of_the_file"]
    assert record["count_besides_gates_supported_on_the_run_commit"] is True
    assert record["count_besides_gates_unsupported_on_the_run_commit_because"] == []
    assert record["run_on"] == {
        "commit": COMMIT,
        "tree": TREE,
        "script_blob": BLOB,
        "script_logic_sha256": ndr.script_facts(SCRIPT_TEXT)["logic_sha256"],
    }
    assert "no log was given" in record["exit_code_is"]


def test_only_0_and_3_leave_a_report_and_the_code_told_must_be_the_one_the_rows_give() -> None:
    assert set(ndr.EXIT_CODES) == {0, 1, 2, 3} and ndr.RECORDABLE_EXIT_CODES == (0, 3)
    held, not_held = _full_run(), _full_run({nd.RUNNER: [UNLISTED]})
    for code in (1, 2, 4, -1):
        with pytest.raises(ndr.Refused, match="no report to record"):
            _build(held, exit_code=code)
    with pytest.raises(ndr.Refused, match="not the code these rows give"):
        _build(held, exit_code=3)
    with pytest.raises(ndr.Refused, match="not the code these rows give"):
        _build(not_held, exit_code=0)
    record = _build(not_held)
    assert record["exit_code"] == 3 and record["exit_code_means"] == ndr.EXIT_CODES[3]
    assert record["count_besides_gates_supported_on_the_run_commit"] is False
    assert record["with_the_lists_of_the_run"]["gate_list_against_neutral_edits"][
        "fail_on_a_neutral_edit_and_are_not_listed"
    ] == {nd.RUNNER: [UNLISTED]}


def test_rows_that_are_not_a_full_run_are_refused() -> None:
    full = _full_run()
    no_neutral = nd.summarise(full["defects"], [])
    with pytest.raises(ndr.Refused, match="no neutral row"):
        _build(no_neutral, exit_code=3)
    one_short = nd.summarise(full["defects"], full["neutral_controls"][:-1])
    with pytest.raises(ndr.Refused, match="no neutral row"):
        _build(one_short, exit_code=3)
    some = nd.summarise(full["defects"][:3], full["neutral_controls"])
    with pytest.raises(ndr.Refused, match="not the defects of the script"):
        _build(some)
    swapped = nd.summarise([*full["defects"][1:], full["defects"][0]], full["neutral_controls"])
    with pytest.raises(ndr.Refused, match="not the defects of the script"):
        _build(swapped)
    with pytest.raises(ndr.Refused, match="unmodified copy"):
        _build({**full, "unmodified_tree_passes_both": False})


def test_a_log_gives_the_exit_code_only_by_one_rc_line_that_agrees() -> None:
    report = _full_run({nd.RUNNER: [UNLISTED]})
    log = b"wrote data/manifests/named_defects_report.json\nrc=3\n M data/manifests/x.json\n"
    record = _build(report, log_rel="data/manifests/run.log", log_bytes=log)
    assert record["log"]["path"] == "data/manifests/run.log" and len(record["log"]["sha256"]) == 64
    assert "rc= line of the log" in record["exit_code_is"]
    assert ndr.exit_code_of_log(log.decode()) == 3
    with pytest.raises(ndr.Refused, match="rc= line"):
        _build(report, log_rel="x.log", log_bytes=b"rc=0\n")
    for bad in (b"no code here\n", b"rc=3\nrc=3\n", b"  rc=3\n", b"rc=3 \n"):
        with pytest.raises(ndr.Refused, match="lines of the form rc=N"):
            _build(report, log_rel="x.log", log_bytes=bad)


def test_a_run_of_a_patched_script_is_archived_evidence_and_supports_no_count() -> None:
    report = _full_run()
    why = ["one test deselected from the prior suite"]
    with pytest.raises(ndr.Refused, match="archived evidence"):
        _build(report, departures=why)
    record = _build(report, role="archived_run", report_rel="data/manifests/x.json", departures=why)
    assert record["role_means"] == ndr.ROLES["archived_run"]
    assert record["departures_from_the_commit"] == why
    assert len(record["file_sha256"]) == 64
    assert record["count_besides_gates_supported_on_the_run_commit"] is False
    assert record["count_besides_gates_unsupported_on_the_run_commit_because"] == [
        "the run departed from the commit it names"
    ]
    with pytest.raises(ndr.Refused, match="unknown role"):
        _build(report, role="evidence")


def test_lists_corrected_after_an_exit_3_are_recorded_as_a_change_and_can_hold_the_rows() -> None:
    """The run had one gate less; the test it did not list failed on the comment; the list was
    then corrected and the totals recomputed. The exit code stays 3 and the rows stand."""
    dropped = nd.FILE_BYTE_CHANGE_GATES[nd.LEAK][0]
    assert SCRIPT_TEXT.count(f'        "{dropped}",\n') == 1
    script_of_the_run = SCRIPT_TEXT.replace(f'        "{dropped}",\n', "")
    assert ndr.script_facts(script_of_the_run)["gate_lists"]["file_byte_change_gates"][nd.LEAK] == [
        gate for gate in nd.FILE_BYTE_CHANGE_GATES[nd.LEAK] if gate != dropped
    ]
    report = _full_run()  # counted with the lists of this tree
    with pytest.raises(ndr.Refused, match="not the code these rows give"):
        _build(report, script_source=script_of_the_run, exit_code=0)
    record = _build(report, script_source=script_of_the_run, exit_code=3)
    assert record["file_is_as_the_run_wrote_it"] is False
    assert record["gate_lists_changed_after_the_run"] == {
        "added": {nd.LEAK: [dropped]},
        "removed": {},
    }
    assert record["with_the_lists_of_the_run"]["gate_list_held_by_neutral_edits"] is False
    assert record["with_the_lists_of_the_file"]["gate_list_held_by_neutral_edits"] is True
    assert record["count_besides_gates_supported_on_the_run_commit"] is True
    # A correction the neutral rows do not bear out holds nothing.
    wrong = nd.summarise(report["defects"], report["neutral_controls"])
    wrong["byte_change_gates"] = [*wrong["byte_change_gates"], UNLISTED]
    record = _build(wrong, script_source=script_of_the_run, exit_code=3)
    assert record["gate_lists_changed_after_the_run"]["added"] == {
        "*": [UNLISTED],
        nd.LEAK: [dropped],
    }
    assert record["count_besides_gates_supported_on_the_run_commit"] is False
    assert record["with_the_lists_of_the_file"]["gate_list_against_neutral_edits"][
        "listed_and_do_not_fail_on_a_neutral_edit"
    ] == {rel: [UNLISTED] for rel in nd.DEFECT_FILES}  # fmt: skip


def test_a_listed_gate_missing_from_a_row_of_its_file_leaves_the_count_unsupported() -> None:
    report = _full_run()
    gate = nd.BYTE_CHANGE_GATES[0]
    rows = json.loads(json.dumps(report["defects"]))
    rows[0]["prior_suite_failing_tests"].remove(gate)
    older = nd.summarise(rows, report["neutral_controls"])
    assert older["gate_list_held_by_neutral_edits"] is True
    record = _build(older)
    assert record["with_the_lists_of_the_file"][
        "listed_gates_missing_from_a_row_of_their_file"
    ] == [gate]
    assert record["count_besides_gates_supported_on_the_run_commit"] is False  # fmt: skip


def test_a_record_is_held_to_its_file_and_log_without_git(tmp_path: Path) -> None:
    report = _full_run({nd.SUITE: [UNLISTED]})
    rel, log_rel = "data/manifests/run.json", "data/manifests/run.log"
    (tmp_path / rel).parent.mkdir(parents=True)
    data, log = nd.render(report).encode("utf-8"), b"rc=3\n"
    (tmp_path / rel).write_bytes(data)
    (tmp_path / log_rel).write_bytes(log)
    record = _build(
        report,
        role="archived_run",
        report_rel=rel,
        report_bytes=data,
        log_rel=log_rel,
        log_bytes=log,
    )
    assert ndr.problems_without_git(record, tmp_path) == []
    assert ndr.problems(record, tmp_path) == []  # no .git: the same reading

    def wrong(**edit) -> list[str]:  # noqa: ANN003
        return ndr.problems_without_git({**record, **edit}, tmp_path)

    assert any("exit code" in p for p in wrong(exit_code=0))
    assert any("leaves no report" in p for p in wrong(exit_code=1))
    assert any("meaning" in p for p in wrong(exit_code_means=ndr.EXIT_CODES[0]))
    assert any("role" in p for p in wrong(role="report"))
    assert any(
        "supported is said" in p
        for p in wrong(count_besides_gates_supported_on_the_run_commit=True)
    )
    assert any(
        "lists of the run" in p
        for p in wrong(gate_lists_of_the_run=LISTS | {"byte_change_gates": []})
    )
    assert wrong(schema="named_defects_run/1")[0].startswith("schema is")
    (tmp_path / log_rel).write_bytes(b"rc=0\n")
    assert ndr.problems_without_git(record, tmp_path) == ["the log is not the log recorded"]
    (tmp_path / log_rel).write_bytes(log)
    # Recomputed totals do not move the rows, and still an archived run is kept as written.
    (tmp_path / rel).write_bytes(data + b"\n")
    assert ndr.problems_without_git(record, tmp_path) == [
        "an archived run is kept as written; the bytes of the file changed"
    ]
    edited = json.loads(json.dumps(report))
    edited["defects"][0]["prior_suite_failing_tests"].append("tests/x.py::test_y")
    (tmp_path / rel).write_text(nd.render(edited), encoding="utf-8")
    assert "the rows of the file are not the rows recorded" in ndr.problems_without_git(
        record, tmp_path
    )
    (tmp_path / rel).unlink()
    assert ndr.problems_without_git(record, tmp_path) == [f"{rel} is not in the tree"]  # fmt: skip


# ---------------------------------------------------------------------------
# 2. A tree against a record
# ---------------------------------------------------------------------------


def test_every_state_has_one_exit_code_and_only_current_is_zero() -> None:
    assert list(ndr.STATES) == [
        "no_record",
        "record_inconsistent",
        "rows_not_the_recorded_rows",
        "rows_not_of_this_tree",
        "gate_lists_unshown_on_this_tree",
        "lists_not_held",
        "current",
    ]
    assert {name: code for name, (code, _text) in ndr.STATES.items()} == {
        "no_record": 2,
        "record_inconsistent": 4,
        "rows_not_the_recorded_rows": 1,
        "rows_not_of_this_tree": 1,
        "gate_lists_unshown_on_this_tree": 1,
        "lists_not_held": 3,
        "current": 0,
    }


def test_a_changed_defect_file_or_script_means_the_rows_are_not_of_the_tree() -> None:
    recorded = {nd.LOSS: "a" * 40, ndr.SCRIPT: "b" * 40, "tests/test_x.py": "c" * 40}
    assert not any(ndr.differences(recorded, dict(recorded), [nd.LOSS]).values())
    diff = ndr.differences(recorded, {**recorded, nd.LOSS: "d" * 40}, [nd.LOSS])
    assert diff["defect_files_or_script"] == [nd.LOSS]
    assert not (diff["test_files"] or diff["other_source_files"] or diff["script_gate_lists_only"])
    moved = {**recorded, ndr.SCRIPT: "d" * 40}
    # Unknown or different logic: the rows are not of the tree. The same logic: lists only.
    assert ndr.differences(recorded, moved, [nd.LOSS])["defect_files_or_script"] == [ndr.SCRIPT]
    assert ndr.differences(recorded, moved, [nd.LOSS], False)["defect_files_or_script"] == [
        ndr.SCRIPT
    ]
    lists_only = ndr.differences(recorded, moved, [nd.LOSS], True)
    assert lists_only["defect_files_or_script"] == []
    assert lists_only["script_gate_lists_only"] == [ndr.SCRIPT]  # fmt: skip


def test_a_test_added_removed_or_changed_is_named_and_so_is_another_source_file() -> None:
    recorded = {"tests/test_x.py": "c" * 40, "src/contabench/cli.py": "e" * 40}
    now = {"tests/test_new.py": "f" * 40, "src/contabench/cli.py": "0" * 40}
    assert ndr.differences(recorded, now, [nd.LOSS]) == {
        "defect_files_or_script": [],
        "script_gate_lists_only": [],
        "test_files": ["tests/test_new.py", "tests/test_x.py"],
        "other_source_files": ["src/contabench/cli.py"],
    }


def test_the_state_of_a_tree_is_the_first_that_applies() -> None:
    report = _full_run()
    run = _build(report)
    blobs, logic = run["compared_file_blobs"], run["run_on"]["script_logic_sha256"]

    def state(rows=report, now=blobs, record=run, logic_now=logic):  # noqa: ANN001, ANN202
        return ndr.staleness(record, rows, dict(now), logic_now)

    assert state()["state"] == "current" and state()["exit_code"] == 0
    assert state()["supports_the_count_of_this_tree"] is True
    edited = json.loads(json.dumps(report))
    edited["defects"] = edited["defects"][:-1]
    assert state(rows=edited)["state"] == "rows_not_the_recorded_rows"
    assert state(now={**blobs, nd.LOSS: "9" * 40})["state"] == "rows_not_of_this_tree"
    assert (
        state(now={**blobs, ndr.SCRIPT: "9" * 40}, logic_now="0" * 64)["state"]
        == "rows_not_of_this_tree"
    )
    assert state(now={**blobs, ndr.SCRIPT: "9" * 40})["state"] == "current"
    added = state(now={**blobs, "tests/test_added_later.py": "1" * 40})
    assert added["state"] == "gate_lists_unshown_on_this_tree" and added["exit_code"] == 1
    assert added["differs_from_the_run_commit"]["test_files"] == ["tests/test_added_later.py"]
    assert added["current"] is False and added["supports_the_count_of_this_tree"] is False
    assert (
        state(now={**blobs, "src/contabench/cli.py": "1" * 40})["state"]
        == "gate_lists_unshown_on_this_tree"
    )
    # A defect file outranks a test file: the rows come first.
    both = state(now={**blobs, nd.LOSS: "9" * 40, "tests/test_added_later.py": "1" * 40})
    assert both["state"] == "rows_not_of_this_tree"
    # The same tree as an exit-3 run whose lists were not corrected: 3, as the run gave.
    not_held = _full_run({nd.RUNNER: [UNLISTED]})
    unheld = state(rows=not_held, record=_build(not_held))
    assert unheld["state"] == "lists_not_held" and unheld["exit_code"] == 3
    # An archived run can be of this tree and still is not the tree's count.
    archived = _build(report, role="archived_run", report_rel="data/manifests/x.json")
    of_tree = state(record=archived)
    assert of_tree["state"] == "current" and of_tree["supports_the_count_of_this_tree"] is False  # fmt: skip


def _scratch(tmp_path: Path):  # noqa: ANN202
    """A repository with the two scripts of this tree, a file for each defect file, one test
    and the report a full run would write; committed once."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    for rel in (ndr.SCRIPT, "scripts/named_defects_run.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    for rel in (*nd.DEFECT_FILES, "src/contabench/other.py", "tests/test_a.py", "docs/x.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(f"# {rel}\n", encoding="utf-8")
    report = tmp_path / "data/manifests/named_defects_report.json"
    report.parent.mkdir(parents=True)
    report.write_text(nd.render(_full_run()), encoding="utf-8")
    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "the run commit")
    return _load("_scratch_named_defects_run", tmp_path / "scripts/named_defects_run.py"), git


def _cli(module, monkeypatch, *argv: str) -> int:  # noqa: ANN001
    monkeypatch.setattr("sys.argv", ["named_defects_run.py", *argv])
    return module.main()


def test_blobs_are_read_from_a_commit_and_from_disk_alike(tmp_path: Path) -> None:
    mod, git = _scratch(tmp_path)
    at_commit = mod.blobs_of_commit("HEAD")
    assert set(at_commit) == {
        *nd.DEFECT_FILES,
        "src/contabench/other.py",
        "tests/test_a.py",
        ndr.SCRIPT,
    }
    assert mod.blobs_of_tree() == at_commit
    (tmp_path / "tests/test_a.py").write_text("# edited\n", encoding="utf-8")
    (tmp_path / "docs/x.md").write_text("# not compared\n", encoding="utf-8")
    (tmp_path / "tests/test_b.py").write_text("# new\n", encoding="utf-8")
    git("add", "tests/test_b.py")
    diff = mod.differences(at_commit, mod.blobs_of_tree(), [])
    assert diff["test_files"] == ["tests/test_a.py", "tests/test_b.py"]
    assert diff["defect_files_or_script"] == [] and diff["other_source_files"] == []


def test_record_and_check_in_a_scratch_repository(tmp_path: Path, monkeypatch, capsys) -> None:  # noqa: ANN001
    mod, git = _scratch(tmp_path)
    assert _cli(mod, monkeypatch, "check") == 2
    assert "no_record" in capsys.readouterr().out
    told = ("--commit", "HEAD", "--workers", "2", "--python", "3.12.0")
    assert _cli(mod, monkeypatch, "record", *told, "--exit-code", "3") == 4
    assert "not the code these rows give" in capsys.readouterr().err
    assert not mod.RUN.exists()
    assert _cli(mod, monkeypatch, "record", *told, "--exit-code", "0") == 0
    record = json.loads(mod.RUN.read_text(encoding="utf-8"))
    head = git("rev-parse", "HEAD").strip()
    assert record["run_on"]["commit"] == head
    assert record["run_on"]["tree"] == git("rev-parse", "HEAD^{tree}").strip()
    assert record["run_on"]["script_blob"] == record["compared_file_blobs"][ndr.SCRIPT]
    assert mod.problems(record) == []
    capsys.readouterr()

    # The record is not a compared file: committing it leaves the tree the tree of the run.
    git("add", "-A")
    git("commit", "-q", "-m", "the record")
    assert _cli(mod, monkeypatch, "check", "--json") == 0
    state = json.loads(capsys.readouterr().out)
    assert state["state"] == "current" and state["supports_the_count_of_this_tree"] is True
    assert state["head"] == {
        "run_commit_in_this_clone": True,
        "head": git("rev-parse", "HEAD").strip(),
        "run_commit_is_an_ancestor": True,
        "commits_from_the_run_commit_to_head": 1,
    }

    def state_after(rel: str, text: str | None) -> dict:
        path = tmp_path / rel
        before = path.read_text(encoding="utf-8") if path.exists() else None
        path.write_text(
            (before or "") + text, encoding="utf-8"
        ) if text is not None else path.unlink()
        if before is None:
            git("add", rel)
        code = _cli(mod, monkeypatch, "check", "--json")
        out = json.loads(capsys.readouterr().out)
        assert out["exit_code"] == code
        if before is None:
            git("rm", "-q", "--cached", rel)
            path.unlink()
        else:
            path.write_text(before, encoding="utf-8")
        return out  # fmt: skip

    assert state_after("docs/x.md", "more\n")["state"] == "current"
    assert state_after(ndr.SCRIPT, "\n# a comment in the script\n")["state"] == "current"
    assert (
        state_after(ndr.SCRIPT, "\nNEW_TESTS = 'tests/other.py'\n")["state"]
        == "rows_not_of_this_tree"
    )
    assert state_after(nd.DEFECT_FILES[0], nd.NEUTRAL_EDIT)["state"] == "rows_not_of_this_tree"
    added = state_after("tests/test_b.py", "# new\n")
    assert added["state"] == "gate_lists_unshown_on_this_tree" and added["exit_code"] == 1
    assert added["differs_from_the_run_commit"]["test_files"] == ["tests/test_b.py"]
    assert state_after("tests/test_a.py", None)["state"] == "gate_lists_unshown_on_this_tree"
    assert (
        state_after("src/contabench/other.py", "x = 1\n")["state"]
        == "gate_lists_unshown_on_this_tree"
    )

    # A record edited by hand is not what the commit gives, whatever the tree is.
    for key, value in (
        ("workers", 2),
        ("exit_code", 3),
        ("compared_file_blobs", {}),
        ("role", "archived_run"),
    ):
        edited = {**record, key: value}
        if key == "workers":
            edited["run_on"] = {**record["run_on"], "tree": "0" * 40}
        mod.RUN.write_text(json.dumps(edited), encoding="utf-8")
        assert _cli(mod, monkeypatch, "check") == 4, key
        assert "record_inconsistent" in capsys.readouterr().out
    mod.RUN.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    assert _cli(mod, monkeypatch, "check") == 0  # fmt: skip


def test_the_tree_record_is_of_the_tree_report_and_of_no_other_file(
    tmp_path: Path, monkeypatch, capsys
) -> None:  # noqa: ANN001
    mod, _git = _scratch(tmp_path)
    archived = "data/manifests/an_archived_run.json"
    shutil.copy(tmp_path / "data/manifests/named_defects_report.json", tmp_path / archived)
    told = ("--commit", "HEAD", "--workers", "2", "--python", "3.12.0", "--exit-code", "0")
    assert _cli(mod, monkeypatch, "record", *told, "--report", archived) == 4
    assert _cli(mod, monkeypatch, "record", *told, "--out", "data/manifests/other.json") == 4
    assert not mod.RUN.exists()
    assert _cli(mod, monkeypatch, "record", *told, "--departure", "patched") == 4
    out = "data/manifests/an_archived_run.record.json"
    assert (
        _cli(
            mod,
            monkeypatch,
            "record",
            *told,
            "--report",
            archived,
            "--out",
            out,
            "--departure",
            "patched",
        )
        == 0
    )
    record = json.loads((tmp_path / out).read_text(encoding="utf-8"))
    assert record["role"] == "archived_run" and record["file"] == archived
    assert record["departures_from_the_commit"] == ["patched"]
    capsys.readouterr()
    # The same tree as the run, and a departure: the count is unsupported, exit 3.
    assert _cli(mod, monkeypatch, "check", "--record", out, "--json") == 3
    assert json.loads(capsys.readouterr().out)["state"] == "lists_not_held"  # fmt: skip


# ---------------------------------------------------------------------------
# 3. The committed files
# ---------------------------------------------------------------------------

RUN_21CE3D1 = ROOT / "data/manifests/named_defects_21ce3d1_verifier_run.json"
RECORD_21CE3D1 = json.loads(
    (ROOT / "data/manifests/named_defects_21ce3d1_verifier_run.record.json").read_text(encoding="utf-8")
)  # fmt: skip
ROWS_21CE3D1 = json.loads(RUN_21CE3D1.read_text(encoding="utf-8"))
RUN_D929806 = json.loads(
    (ROOT / "data/manifests/named_defects_d929806_verifier_run.json").read_text(encoding="utf-8")
)
in_a_clone = pytest.mark.skipif(
    not (ROOT / ".git").exists() or not ndr.has_commit(RECORD_21CE3D1["run_on"]["commit"]),
    reason="the run commit is not in this copy; the record is read against its file and log only",
)


def test_the_21ce3d1_run_is_kept_as_written_with_its_log_and_is_not_the_report() -> None:
    record = RECORD_21CE3D1
    assert record["file"] == str(RUN_21CE3D1.relative_to(ROOT))
    assert record["role"] == "archived_run" and record["file_is_as_the_run_wrote_it"] is True
    assert ndr.problems_without_git(record) == []
    assert record["departures_from_the_commit"] == []
    assert record["run_on"]["commit"].startswith("21ce3d1")
    assert ROWS_21CE3D1["defects"] != REPORT["defects"]
    assert RUN is None or RUN["file"] != record["file"]
    # The file is what the script writes from its rows with the lists it had then.
    assert ROWS_21CE3D1["gate_list_held_by_neutral_edits"] is False
    assert record["with_the_lists_of_the_run"] == {
        key: ROWS_21CE3D1[key] for key in record["with_the_lists_of_the_run"]
    }


@in_a_clone
def test_the_21ce3d1_record_is_what_its_commit_file_and_log_give() -> None:
    assert ndr.problems(RECORD_21CE3D1) == []
    assert ndr.rebuild(RECORD_21CE3D1) == RECORD_21CE3D1


# The one test that failed on the comment planted in `generators/suite.py` and was not listed.
FOUND_ON_21CE3D1 = (
    "tests/test_generator_guards.py::test_committed_controls_are_current_and_all_held"
)


def test_the_21ce3d1_run_exited_3_for_one_unlisted_test_of_one_file() -> None:
    record = RECORD_21CE3D1
    assert record["exit_code"] == 3 and record["exit_code_means"] == ndr.EXIT_CODES[3]
    assert record["log"]["path"] == str(RUN_21CE3D1.with_suffix(".log").relative_to(ROOT))
    assert ndr.exit_code_of_log((ROOT / record["log"]["path"]).read_text(encoding="utf-8")) == 3
    against = record["with_the_lists_of_the_run"]["gate_list_against_neutral_edits"]
    assert against == {
        "files_without_a_neutral_row": [],
        "fail_on_a_neutral_edit_and_are_not_listed": {nd.SUITE: [FOUND_ON_21CE3D1]},
        "listed_and_do_not_fail_on_a_neutral_edit": {},
        "new_tests_that_fail_on_a_neutral_edit": {},
    }
    assert record["rows"]["neutral_rows"] == {rel: nd.neutral_id(rel) for rel in nd.DEFECT_FILES}
    assert record["rows"]["defect_ids"] == [d[0] for d in nd.DEFECTS]
    # As written the count is not supportable, on the run commit or anywhere.
    assert record["count_besides_gates_supported_on_the_run_commit"] is False
    assert record["gate_lists_of_the_run"] == LISTS_BEFORE_D139  # D123 changed no list


def test_listing_the_test_that_run_found_would_not_hold_its_rows_either() -> None:
    """It failed on the comment and under neither defect of the file, so it is not a test that
    fails on any edit. Unlisted, the neutral row contradicts the lists; listed, the defect rows
    do. D123 left the lists as they were and the count of that run unsupported. D140 lists it
    as a line-shift gate instead; this test counts with a script that has no such list."""
    before_d139 = _script_before_the_98fff1a_correction(SCRIPT_TEXT).replace(
        f'    SUITE: ("{FOUND_ON_21CE3D1}",),\n', ""
    )
    facts_before_d139 = ndr.script_facts(before_d139)["gate_lists"]
    assert facts_before_d139["line_shift_gates"] == {}
    assert facts_before_d139["byte_change_gates"] == LISTS_BEFORE_D139["byte_change_gates"]
    assert {
        rel: gates for rel, gates in facts_before_d139["file_byte_change_gates"].items() if gates
    } == LISTS_BEFORE_D139["file_byte_change_gates"]
    rows = {r["id"]: r for r in ROWS_21CE3D1["defects"]}
    in_suite = [i for i, r in rows.items() if r["file"] == nd.SUITE]
    assert len(in_suite) > 1
    for ident in in_suite:
        assert FOUND_ON_21CE3D1 not in nd.names_of_tests(rows[ident]["prior_suite_failing_tests"])
    assert FOUND_ON_21CE3D1 not in nd.gates_for(nd.SUITE)
    listed = {
        "byte_change_gates": LISTS_BEFORE_D139["byte_change_gates"],
        "file_byte_change_gates": {
            **LISTS_BEFORE_D139["file_byte_change_gates"],
            nd.SUITE: [FOUND_ON_21CE3D1],
        },
    }
    counted = ndr.counted(ROWS_21CE3D1, listed, list(nd.DEFECT_FILES))
    assert counted["gate_list_held_by_neutral_edits"] is True
    assert counted["listed_gates_missing_from_a_row_of_their_file"] == [FOUND_ON_21CE3D1]
    resummarised = {**ROWS_21CE3D1, **counted, **listed}
    record = ndr.build(
        report=resummarised,
        report_rel="x.json",
        report_bytes=b"",
        role="archived_run",
        commit=COMMIT,
        tree=TREE,
        script_blob=BLOB,
        script_source=before_d139,
        blobs={},
        workers=2,
        exit_code=3,
        python="3.12.0",
    )
    assert record["count_besides_gates_supported_on_the_run_commit"] is False
    assert (
        "a listed gate did not fail under a defect of its file"
        in record["count_besides_gates_unsupported_on_the_run_commit_because"]
    )
    # Either way the defects that only gates catch in the prior suite are the same, and the
    # same as in the rows of `d929806` and in the tree's report: the test moves no defect.
    as_run = RECORD_21CE3D1["with_the_lists_of_the_run"][
        "caught_by_prior_suite_only_by_byte_change_gates"
    ]
    assert counted["caught_by_prior_suite_only_by_byte_change_gates"] == as_run
    assert (
        as_run
        == nd.summarise(RUN_D929806["defects"])["caught_by_prior_suite_only_by_byte_change_gates"]
    )
    assert as_run == REPORT["caught_by_prior_suite_only_by_byte_change_gates"]
    assert RECORD_21CE3D1["with_the_lists_of_the_run"]["caught_by_neither"] == []
    assert ROWS_21CE3D1["caught_by_new_tests"] == len(nd.DEFECTS)  # fmt: skip


def test_the_line_shift_gate_explains_21ce3d1_and_the_later_correction_dates_it() -> None:
    """D140's reclassification is still exact on the lists of its time. The rows are not
    rewritten and the archived file keeps the lists it was written with. The later correction
    packaged from `98fff1a` names tests this older run never ran, so counted with today's
    lists the same rows are historical, not supportable current rows."""
    assert nd.LINE_SHIFT_GATES == {nd.SUITE: (FOUND_ON_21CE3D1,)}
    facts = ndr.script_facts(SCRIPT_TEXT)
    assert facts["gate_lists"] == LISTS
    assert facts["defects_that_shift_lines"] == [
        d[0] for d in nd.DEFECTS if d[0] in nd.defects_that_shift_lines()
    ]
    files = list(nd.DEFECT_FILES)
    shifting = facts["defects_that_shift_lines"]
    before_correction = ndr.counted(
        ROWS_21CE3D1, LISTS_BEFORE_THE_98FFF1A_CORRECTION, files, shifting
    )
    assert before_correction["gate_list_held_by_neutral_edits"] is True
    assert before_correction["listed_gates_missing_from_a_row_of_their_file"] == []

    counted = ndr.counted(ROWS_21CE3D1, LISTS, files, shifting)
    assert counted["gate_list_held_by_neutral_edits"] is False
    assert (
        counted["listed_gates_missing_from_a_row_of_their_file"] == CORRECTION_GATES_AFTER_98FFF1A
    )
    again = nd.summarise(ROWS_21CE3D1["defects"], ROWS_21CE3D1["neutral_controls"])
    for key, value in counted.items():
        assert again[key] == value, key
    as_run = RECORD_21CE3D1["with_the_lists_of_the_run"]
    for key in ("caught_by_prior_suite_only_by_byte_change_gates", "caught_by_neither"):
        assert counted[key] == before_correction[key] == as_run[key], key
    # The archived record is of a script and a file older than both corrections.
    assert "line_shift_gates" not in RECORD_21CE3D1["gate_lists_of_the_run"]
    assert "line_shift_gates" not in RECORD_21CE3D1["gate_lists_of_the_file"]
    assert "defects_that_shift_lines" not in RECORD_21CE3D1
    assert RECORD_21CE3D1["exit_code"] == 3
    changes = ndr.list_changes(LISTS_BEFORE_D139, LISTS)
    assert changes["removed"] == {}
    assert changes["added"][f"line shift: {nd.SUITE}"] == [FOUND_ON_21CE3D1]
    assert sorted(changes["added"]["*"]) == sorted(nd.BYTE_CHANGE_GATES[7:])

    # Reconstruct the D140 correction itself, without the later `98fff1a` correction: a file
    # of these rows with the line-shift list added is recorded as a change, keeps exit 3 and
    # supports the count on that run commit. This isolates what D140 settled from what the
    # later correction still leaves to a current full run.
    resummarised = {
        **ROWS_21CE3D1,
        **before_correction,
        "byte_change_gates": LISTS_BEFORE_THE_98FFF1A_CORRECTION["byte_change_gates"],
        "file_byte_change_gates": LISTS_BEFORE_THE_98FFF1A_CORRECTION["file_byte_change_gates"],
        "line_shift_gates": LISTS_BEFORE_THE_98FFF1A_CORRECTION["line_shift_gates"],
    }
    script_before_d140 = _script_before_the_98fff1a_correction(SCRIPT_TEXT).replace(
        f'    SUITE: ("{FOUND_ON_21CE3D1}",),\n', ""
    )
    record = ndr.build(
        report=resummarised,
        report_rel="x.json",
        report_bytes=b"",
        role="report",
        commit=COMMIT,
        tree=TREE,
        script_blob=BLOB,
        script_source=script_before_d140,
        blobs={},
        workers=2,
        exit_code=3,
        python="3.12.0",
    )
    assert record["gate_lists_changed_after_the_run"]["added"] == {
        f"line shift: {nd.SUITE}": [FOUND_ON_21CE3D1]
    }
    assert record["with_the_lists_of_the_run"]["gate_list_held_by_neutral_edits"] is False
    assert record["with_the_lists_of_the_file"]["gate_list_held_by_neutral_edits"] is True
    assert record["count_besides_gates_supported_on_the_run_commit"] is True
    assert record["defects_that_shift_lines"] == shifting

    # A line-shift gate that a line-moving defect of its file did not fail is still missing.
    moved = next(d for d in nd.DEFECTS if d[0] in nd.defects_that_shift_lines())
    lists = {
        **LISTS_BEFORE_THE_98FFF1A_CORRECTION,
        "line_shift_gates": {moved[1]: [RULE.replace("rule", "lines")]},
    }
    counted = ndr.counted(ROWS_21CE3D1, lists, files, shifting)
    assert counted["listed_gates_missing_from_a_row_of_their_file"] == [
        RULE.replace("rule", "lines")
    ]
    assert (
        ndr.counted(ROWS_21CE3D1, lists, files, [])["listed_gates_missing_from_a_row_of_their_file"]
        == []
    )


def test_a_report_that_says_its_lists_are_held_has_a_record_and_one_without_neutral_rows_has_none() -> (
    None
):
    """Closes D112 limit 4: a full report with no record no longer passes by skipping."""
    if RUN is None:
        assert REPORT["gate_list_held_by_neutral_edits"] is False
        assert REPORT["neutral_controls"] == []
        with pytest.raises(ndr.Refused, match="no neutral row"):
            _build(REPORT, exit_code=3)
        return
    assert RUN["role"] == "report" and RUN["file"] == str(nd.REPORT.relative_to(ROOT))
    assert ndr.problems_without_git(RUN) == []
    assert RUN["rows_sha256"] == ndr.rows_sha256(REPORT)
    assert RUN["gate_lists_of_the_file"] == LISTS
    held = (
        REPORT["gate_list_held_by_neutral_edits"]
        and not REPORT["listed_gates_missing_from_a_row_of_their_file"]
    )
    assert RUN["count_besides_gates_supported_on_the_run_commit"] is held  # fmt: skip
