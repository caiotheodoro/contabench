"""The named-defect report counts a defect as caught only by a test that states a rule.

DECISIONS.md D090. `scripts/named_defects.py` keeps by hand the list of tests that fail on any
edit to a fingerprinted file. Wave 3 added three such tests and the list was not extended; a
full run on `d929806` then reported every defect as caught besides the gates. These tests hold
the accounting to the rows of that run, which are committed as they were written
(`data/manifests/named_defects_d929806_verifier_run.json`), and hold the mechanism that now
ties the list to the tree: the neutral rows of a full run and the focused gate check.

Nothing here plants a defect or reads a file a defect is planted in, so no test of this file is
itself a byte-change gate.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUN_D929806 = ROOT / "data" / "manifests" / "named_defects_d929806_verifier_run.json"
# The bytes of the wave-3 verifier's `.git/w3v/logs/named_defects_rebuilt.json`.
RUN_D929806_SHA256 = "dcd81faeef650fe10bbe409f4bf63e6c545f53066449051b7f6ea04c53619cd4"


def _module():
    spec = importlib.util.spec_from_file_location(
        "_gates_named_defects", ROOT / "scripts" / "named_defects.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


nd = _module()
RUN = json.loads(RUN_D929806.read_text(encoding="utf-8"))
REPORT = json.loads(nd.REPORT.read_text(encoding="utf-8"))
GATE_CHECK = json.loads(nd.GATE_CHECK.read_text(encoding="utf-8"))

GATES_BEFORE_D090 = nd.BYTE_CHANGE_GATES[:4]
ADDED_IN_D090 = nd.BYTE_CHANGE_GATES[4:7]
ADDED_AFTER_THE_98FFF1A_ROWS = nd.BYTE_CHANGE_GATES[7:]
BYTE_GATES_THROUGH_D090 = (*GATES_BEFORE_D090, *ADDED_IN_D090)
ORIGINAL_LEAK_FILE_GATE = "tests/test_leak_probe_rehearsal.py::test_rehearsal_manifest_is_of_this_tree_and_every_expectation_held"
CORRECTION_GATES_AFTER_98FFF1A = sorted(
    set(ADDED_AFTER_THE_98FFF1A_ROWS)
    | {
        gate
        for gates in nd.FILE_BYTE_CHANGE_GATES.values()
        for gate in gates
        if gate != ORIGINAL_LEAK_FILE_GATE
    }
)


def _gates_listed_when_d929806_ran(rel: str) -> set[str]:
    return set(BYTE_GATES_THROUGH_D090) | ({ORIGINAL_LEAK_FILE_GATE} if rel == nd.LEAK else set())


def _caught_besides(rows: list[dict], gates_of) -> list[str]:  # noqa: ANN001
    return [
        r["id"]
        for r in rows
        if nd.names_of_tests(r["prior_suite_failing_tests"]) - set(gates_of(r["file"]))
    ]


def _row(defect_id: str, rel: str, prior: list[str], new: list[str] | None = None) -> dict:
    return {
        "id": defect_id,
        "file": rel,
        "defect": "synthetic",
        "prior_suite_fails": bool(prior),
        "prior_suite_failing_tests": prior,
        "new_tests_fail": bool(new),
        "new_failing_tests": new or [],
    }


# ---------------------------------------------------------------------------
# 1. The run on d929806, counted with the list the script had and with the lists it has now
# ---------------------------------------------------------------------------


def test_the_d929806_run_is_the_file_the_verifier_wrote_and_is_not_the_report() -> None:
    assert hashlib.sha256(RUN_D929806.read_bytes()).hexdigest() == RUN_D929806_SHA256
    assert RUN["byte_change_gates"] == list(GATES_BEFORE_D090)
    assert [(r["id"], r["file"], r["defect"]) for r in RUN["defects"]] == [
        (d[0], d[1], d[2]) for d in nd.DEFECTS
    ]
    # It carries no neutral row, and it is not what the report file holds.
    assert "neutral_controls" not in RUN
    assert RUN["defects"] != REPORT["defects"]


def test_the_three_wave3_tests_fail_under_every_defect_of_that_run() -> None:
    assert len(ADDED_IN_D090) == 3
    assert len(ADDED_AFTER_THE_98FFF1A_ROWS) == 3
    assert len(CORRECTION_GATES_AFTER_98FFF1A) == 41
    assert set(ADDED_IN_D090).isdisjoint(ADDED_AFTER_THE_98FFF1A_ROWS)
    for row in RUN["defects"]:
        assert set(ADDED_IN_D090) <= nd.names_of_tests(row["prior_suite_failing_tests"]), row["id"]
    # No other unlisted test fails under all of them. The three global gates added from the
    # neutral rows of `98fff1a` are not here because the rows of `d929806` predate those tests.
    everywhere = set.intersection(
        *(nd.names_of_tests(r["prior_suite_failing_tests"]) for r in RUN["defects"])
    )
    assert everywhere == set(BYTE_GATES_THROUGH_D090)


def test_the_tests_that_fail_under_every_defect_of_a_file_are_the_gates_listed_for_it() -> None:
    """Indirect: the run has no neutral row. A gate of a file fails under each of its defects."""
    for rel in nd.DEFECT_FILES:
        rows = [r for r in RUN["defects"] if r["file"] == rel]
        assert rows, rel
        under_all = set.intersection(
            *(nd.names_of_tests(r["prior_suite_failing_tests"]) for r in rows)
        )
        assert under_all == _gates_listed_when_d929806_ran(rel), rel


def test_the_run_counted_every_defect_and_three_were_caught_by_gates_alone() -> None:
    rows = RUN["defects"]
    as_the_script_stood = _caught_besides(rows, lambda rel: GATES_BEFORE_D090)
    assert len(as_the_script_stood) == RUN["caught_by_prior_suite_besides_byte_change_gates"]
    assert len(as_the_script_stood) == RUN["n_defects"] == len(nd.DEFECTS)

    with_the_three = _caught_besides(rows, lambda rel: BYTE_GATES_THROUGH_D090)
    assert sorted(set(as_the_script_stood) - set(with_the_three)) == ["G02", "S05", "S11"]

    as_listed_now = _caught_besides(rows, nd.gates_for)
    assert sorted(set(with_the_three) - set(as_listed_now)) == ["L02"]

    summary = nd.summarise(rows)
    assert summary["caught_by_prior_suite_only_by_byte_change_gates"] == [
        "S05",
        "S11",
        "L02",
        "G02",
    ]
    assert summary["caught_by_prior_suite_besides_byte_change_gates"] == len(as_listed_now)
    assert len(as_listed_now) == len(nd.DEFECTS) - 4
    # Every one of the four fails an adversarial test, so none is caught by nothing.
    assert summary["caught_by_neither"] == []
    # The rows predate every gate of the correction packaged from the neutral rows of
    # `98fff1a`: counted with today's lists they are rows older than those gates, which the
    # summary must say rather than silently treat as current evidence.
    assert (
        summary["listed_gates_missing_from_a_row_of_their_file"] == CORRECTION_GATES_AFTER_98FFF1A
    )


def test_l02_is_caught_besides_the_gates_only_by_the_manifest_that_hashes_its_file() -> None:
    row = next(r for r in RUN["defects"] if r["id"] == "L02")
    assert row["file"] == nd.LEAK
    rest = nd.names_of_tests(row["prior_suite_failing_tests"]) - set(nd.BYTE_CHANGE_GATES)
    assert rest == {ORIGINAL_LEAK_FILE_GATE}
    # That test fails under every defect planted in the file and under none planted elsewhere.
    gate = ORIGINAL_LEAK_FILE_GATE
    hit = [
        r["id"] for r in RUN["defects"] if gate in nd.names_of_tests(r["prior_suite_failing_tests"])
    ]
    assert hit == ["L01", "L02", "L03", "L04"]


def test_the_run_fails_the_neutral_edit_check_for_want_of_neutral_rows() -> None:
    summary = nd.summarise(RUN["defects"])
    assert summary["gate_list_held_by_neutral_edits"] is False
    assert summary["gate_list_against_neutral_edits"]["files_without_a_neutral_row"] == list(
        nd.DEFECT_FILES
    )


# ---------------------------------------------------------------------------
# 2. The mechanism, on rows written here
# ---------------------------------------------------------------------------

RULE = "tests/test_rule.py::test_states_a_rule"
UNLISTED = "tests/test_new_manifest.py::test_committed_manifest_is_current"


def test_a_gate_is_scoped_to_its_file() -> None:
    leak_gate = nd.FILE_BYTE_CHANGE_GATES[nd.LEAK][0]
    assert leak_gate == ORIGINAL_LEAK_FILE_GATE
    assert leak_gate in nd.gates_for(nd.LEAK)
    assert leak_gate not in nd.gates_for(nd.LOSS)
    assert set(nd.BYTE_CHANGE_GATES) <= set(nd.gates_for(nd.SUITE))
    gates = list(nd.BYTE_CHANGE_GATES)
    assert not nd.prior_suite_fails_on_behaviour(_row("X", nd.LEAK, [*gates, leak_gate]))
    assert nd.prior_suite_fails_on_behaviour(_row("X", nd.LOSS, [*gates, leak_gate]))
    assert nd.prior_suite_fails_on_behaviour(_row("X", nd.LEAK, [*gates, RULE]))
    assert not nd.prior_suite_fails_on_behaviour(_row("X", nd.LOSS, []))


def test_failing_parameter_sets_are_one_test_and_a_parametrized_gate_is_still_a_gate() -> None:
    out = (
        'FAILED tests/test_a.py::test_p[{"p": 1}] - AssertionError\n'
        'FAILED tests/test_a.py::test_p[{"p": 2}] - AssertionError\n'
        "FAILED tests/test_a.py::test_p[x[0]]\n"
        "ERROR tests/test_b.py::test_q - RuntimeError\n"
        "tests/test_c.py::test_r PASSED\n"
    )
    assert nd.failed_test_names(out) == ["tests/test_a.py::test_p", "tests/test_b.py::test_q"]
    # Rows written before D090 keep the opening of a parameter id that held a space.
    gate = nd.BYTE_CHANGE_GATES[0]
    old_style = _row("X", nd.LOSS, [gate, gate, f'{gate}[{{"p":'])
    assert not nd.prior_suite_fails_on_behaviour(old_style)


def _neutral(rel: str, prior: list[str], new: list[str] | None = None) -> dict:
    return {**_row(nd.neutral_id(rel), rel, prior, new), "defect": "a comment line is added"}


def _all_neutral(extra: dict[str, list[str]] | None = None) -> list[dict]:
    extra = extra or {}
    return [
        _neutral(rel, [*nd.not_counted_for(rel), *extra.get(rel, [])]) for rel in nd.DEFECT_FILES
    ]


def test_neutral_rows_that_fail_exactly_the_listed_gates_hold_the_list() -> None:
    rows = [_row("A", nd.LOSS, [*nd.gates_for(nd.LOSS), RULE]), _row("B", nd.LEAK, [])]
    summary = nd.summarise(rows, _all_neutral())
    assert summary["gate_list_held_by_neutral_edits"] is True
    assert not any(summary["gate_list_against_neutral_edits"].values())
    assert summary["caught_by_prior_suite_besides_byte_change_gates"] == 1
    assert summary["neutral_controls"] == _all_neutral()
    assert [n["id"] for n in summary["neutral_controls"]] == [
        "N-loss",
        "N-selective",
        "N-api_runner",
        "N-contamination",
        "N-suite",
    ]


def test_an_unlisted_test_that_fails_on_a_comment_is_reported_and_the_list_does_not_hold() -> None:
    """The wave-3 case: a new manifest test fails on every edit and nobody lists it."""
    rows = [_row("A", nd.LOSS, [*nd.gates_for(nd.LOSS), UNLISTED])]
    summary = nd.summarise(rows, _all_neutral({nd.LOSS: [UNLISTED]}))
    assert summary["caught_by_prior_suite_besides_byte_change_gates"] == 1  # inflated
    assert summary["gate_list_held_by_neutral_edits"] is False
    check = summary["gate_list_against_neutral_edits"]
    assert check["fail_on_a_neutral_edit_and_are_not_listed"] == {nd.LOSS: [UNLISTED]}
    assert check["listed_and_do_not_fail_on_a_neutral_edit"] == {}


def test_a_listed_gate_that_passes_on_a_comment_is_reported_too() -> None:
    dropped = nd.BYTE_CHANGE_GATES[-1]
    neutral = [
        _neutral(rel, [g for g in nd.not_counted_for(rel) if g != dropped or rel != nd.SUITE])
        for rel in nd.DEFECT_FILES
    ]
    summary = nd.summarise([], neutral)
    assert summary["gate_list_held_by_neutral_edits"] is False
    assert summary["gate_list_against_neutral_edits"][
        "listed_and_do_not_fail_on_a_neutral_edit"
    ] == {nd.SUITE: [dropped]}


def test_a_missing_neutral_row_or_a_failing_adversarial_test_does_not_hold() -> None:
    missing = nd.summarise([], _all_neutral()[:-1])
    assert missing["gate_list_held_by_neutral_edits"] is False
    assert missing["gate_list_against_neutral_edits"]["files_without_a_neutral_row"] == [nd.SUITE]
    noisy = _all_neutral()
    noisy[0] = _neutral(nd.DEFECT_FILES[0], list(nd.gates_for(nd.DEFECT_FILES[0])), [RULE])
    summary = nd.summarise([], noisy)
    assert summary["gate_list_held_by_neutral_edits"] is False
    assert summary["gate_list_against_neutral_edits"]["new_tests_that_fail_on_a_neutral_edit"] == {
        nd.DEFECT_FILES[0]: [RULE]
    }


def test_rows_older_than_a_listed_gate_are_flagged() -> None:
    old = [_row("A", nd.LOSS, list(GATES_BEFORE_D090))]
    assert nd.summarise(old)["listed_gates_missing_from_a_row_of_their_file"] == sorted(
        set(nd.not_counted_for(nd.LOSS)) - set(GATES_BEFORE_D090)
    )


def test_the_neutral_edit_is_a_comment_and_every_defect_file_gets_one() -> None:
    lines = [line for line in nd.NEUTRAL_EDIT.splitlines() if line]
    assert lines and all(line.startswith("#") for line in lines)
    assert nd.NEUTRAL_EDIT.startswith("\n") and nd.NEUTRAL_EDIT.endswith("\n")
    assert set(nd.DEFECT_FILES) == {d[1] for d in nd.DEFECTS}
    assert set(nd.FILE_BYTE_CHANGE_GATES) <= set(nd.DEFECT_FILES)
    assert len({nd.neutral_id(rel) for rel in nd.DEFECT_FILES}) == len(nd.DEFECT_FILES)
    assert not {nd.neutral_id(rel) for rel in nd.DEFECT_FILES} & {d[0] for d in nd.DEFECTS}
    listed = [g for rel in nd.DEFECT_FILES for g in nd.gates_for(rel)]
    assert len(set(nd.BYTE_CHANGE_GATES)) == len(nd.BYTE_CHANGE_GATES)
    for gate in set(listed):
        path, _, name = gate.partition("::")
        assert f"def {name}(" in (ROOT / path).read_text(encoding="utf-8"), gate


def _stub_run(extra_on_neutral: dict[str, list[str]] | None = None):  # noqa: ANN202
    """Stands in for the suites: the unmodified copy passes, a comment fails its file's gates,
    a defect fails those gates and, S05 apart, a test that states a rule."""
    extra = extra_on_neutral or {}
    calls: list[object] = []

    def run(defect):  # noqa: ANN001, ANN202
        calls.append(defect)
        if defect is None:
            prior: list[str] = []
        elif isinstance(defect, str):
            prior = [*nd.not_counted_for(defect), *extra.get(defect, [])]
        else:
            prior = [*nd.gates_for(defect[1]), *([] if defect[0] == "S05" else [RULE])]
        return {
            "prior_suite_fails": bool(prior),
            "prior_suite_failing_tests": sorted(prior),
            "new_tests_fail": not isinstance(defect, str) and defect is not None,
            "new_failing_tests": [],
        }

    return run, calls


def _main(monkeypatch, tmp_path: Path, argv: list[str], run) -> tuple[int, Path]:  # noqa: ANN001
    report = tmp_path / "report.json"
    monkeypatch.setattr(nd, "REPORT", report)
    monkeypatch.setattr(nd, "ROOT", tmp_path)
    monkeypatch.setattr(nd, "anchors_apply", lambda: [])
    monkeypatch.setattr(nd, "_run_one", run)
    monkeypatch.setattr("sys.argv", ["named_defects.py", *argv])
    return nd.main(), report


def test_a_full_run_plants_a_comment_in_every_defect_file_and_writes_the_rows(
    monkeypatch, tmp_path: Path, capsys
) -> None:  # noqa: ANN001
    run, calls = _stub_run()
    code, report = _main(monkeypatch, tmp_path, ["--workers", "1"], run)
    assert code == 0
    assert calls == [None, *nd.DEFECT_FILES, *nd.DEFECTS]
    written = json.loads(report.read_text(encoding="utf-8"))
    assert written == nd.summarise(written["defects"], written["neutral_controls"])
    assert [n["file"] for n in written["neutral_controls"]] == list(nd.DEFECT_FILES)
    assert [r["id"] for r in written["defects"]] == [d[0] for d in nd.DEFECTS]
    assert written["gate_list_held_by_neutral_edits"] is True
    assert written["caught_by_prior_suite_only_by_byte_change_gates"] == ["S05"]
    assert written["caught_by_prior_suite_besides_byte_change_gates"] == len(nd.DEFECTS) - 1
    assert "besides the byte-change gates" in capsys.readouterr().out


def test_a_full_run_exits_3_when_an_unlisted_test_fails_on_a_comment(
    monkeypatch, tmp_path: Path, capsys
) -> None:  # noqa: ANN001
    run, _calls = _stub_run({nd.RUNNER: [UNLISTED]})
    code, report = _main(monkeypatch, tmp_path, ["--workers", "1"], run)
    assert code == 3
    written = json.loads(report.read_text(encoding="utf-8"))
    assert written["gate_list_held_by_neutral_edits"] is False
    assert written["gate_list_against_neutral_edits"][
        "fail_on_a_neutral_edit_and_are_not_listed"
    ] == {nd.RUNNER: [UNLISTED]}
    err = capsys.readouterr().err
    assert UNLISTED in err and "not supportable" in err


def test_only_runs_the_ids_asked_for_and_writes_no_report(
    monkeypatch, tmp_path: Path, capsys
) -> None:  # noqa: ANN001
    run, calls = _stub_run()
    code, report = _main(monkeypatch, tmp_path, ["--only", "N-contamination,L02"], run)
    assert code == 0 and not report.exists()
    assert calls == [None, nd.LEAK, next(d for d in nd.DEFECTS if d[0] == "L02")]
    printed = json.loads(capsys.readouterr().out)
    assert [n["id"] for n in printed["neutral_controls"]] == ["N-contamination"]
    assert printed["caught_by_prior_suite_besides_byte_change_gates"] == 1
    run, calls = _stub_run()
    code, _ = _main(monkeypatch, tmp_path, ["--only", "S99"], run)
    assert code == 2 and calls == []


def test_a_baseline_that_fails_stops_the_run_before_any_defect(monkeypatch, tmp_path: Path) -> None:  # noqa: ANN001
    calls: list[object] = []

    def run(defect):  # noqa: ANN001, ANN202
        calls.append(defect)
        return {
            "prior_suite_fails": True,
            "prior_suite_failing_tests": [RULE],
            "new_tests_fail": False,
            "new_failing_tests": [],
        }

    code, report = _main(monkeypatch, tmp_path, [], run)
    assert code == 1 and calls == [None] and not report.exists()


def test_planting_edits_one_file_of_the_copy(tmp_path: Path) -> None:
    target = tmp_path / "pkg" / "mod.py"
    target.parent.mkdir()
    target.write_text("x = 1\ny = 2\n", encoding="utf-8")
    nd._plant_neutral(tmp_path, "pkg/mod.py")
    assert target.read_text(encoding="utf-8") == "x = 1\ny = 2\n" + nd.NEUTRAL_EDIT
    compile(target.read_text(encoding="utf-8"), "mod.py", "exec")
    nd._plant(tmp_path, ("Z1", "pkg/mod.py", "y is three", "y = 2\n", "y = 3\n"))
    assert target.read_text(encoding="utf-8") == "x = 1\ny = 3\n" + nd.NEUTRAL_EDIT


# ---------------------------------------------------------------------------
# 3. The committed files
# ---------------------------------------------------------------------------


DEEPENING_BYTE_GATE = "tests/test_loss_profile_decision_deepening.py::test_committed_manifest_and_document_are_what_the_tree_builds"


def test_the_gate_check_is_of_the_current_lists_and_records_the_measured_rc3_outcome() -> None:
    """`make named-defects-gate-check` writes it; on this tree the run exited 3 (D235).

    The wave-14 run of the corrected lists is negative evidence and is pinned here as measured,
    not as the outcome the correction hoped for. Every listed gate of both kinds failed exactly
    where listed on every neutral edit of every defect file, and no other test failed on any
    neutral edit, with one exception: the deepening byte-comparison gate of `eval/loss.py`
    failed on every copy, including the unmodified one, because the integrated tree's committed
    deepening artifacts are stale against what the tree builds (the wave-13 generated-staleness
    debt the verifier counted). That failure is a tree-consistency defect of the base the lane
    started from, not evidence against the corrected lists; it is also what a repair of the
    staleness debt must re-measure, and this test then changes with the new artifact.
    """
    assert DEEPENING_BYTE_GATE in nd.FILE_BYTE_CHANGE_GATES["src/contabench/eval/loss.py"]
    assert GATE_CHECK["byte_change_gates"] == list(nd.BYTE_CHANGE_GATES)
    assert GATE_CHECK["file_byte_change_gates"] == {
        rel: list(v) for rel, v in nd.FILE_BYTE_CHANGE_GATES.items()
    }
    assert GATE_CHECK["line_shift_gates"] == {
        rel: list(v) for rel, v in nd.LINE_SHIFT_GATES.items()
    }
    assert GATE_CHECK["neutral_edit"] == nd.NEUTRAL_EDIT
    assert GATE_CHECK["inline_neutral_edit"] == nd.INLINE_NEUTRAL_EDIT
    assert list(GATE_CHECK["files"]) == list(nd.DEFECT_FILES)
    assert GATE_CHECK["failed_on_the_unmodified_copy"] == [DEEPENING_BYTE_GATE]
    for rel, row in GATE_CHECK["files"].items():
        assert row["listed_gates_that_failed"] == sorted(nd.gates_for(rel)), rel
        assert row["listed_gates_that_did_not_fail"] == [], rel
        # The deepening gate is listed for `eval/loss.py` alone. On the other files it failed
        # as a gate of another file, which it only did because it fails on the unmodified copy.
        expected_other = [] if rel == "src/contabench/eval/loss.py" else [DEEPENING_BYTE_GATE]
        assert row["gates_of_another_file_that_failed"] == expected_other, rel
        # D140: a line-shift gate fails on the added line and passes on the comment that adds
        # none, where every byte-change gate of the file still fails.
        assert row["line_shift_gates_that_failed"] == sorted(nd.line_shift_gates_for(rel)), rel
        assert row["line_shift_gates_that_did_not_fail"] == [], rel
        inline = row["on_an_inline_comment"]
        assert inline["listed_gates_that_failed"] == sorted(nd.gates_for(rel)), rel
        assert inline["listed_gates_that_did_not_fail"] == [], rel
        assert inline["line_shift_gates_that_failed"] == [], rel
        assert inline["gates_of_another_file_that_failed"] == expected_other, rel
    assert GATE_CHECK["every_listed_gate_fails_on_its_files_and_only_there"] is False
    assert (
        GATE_CHECK["every_line_shift_gate_fails_on_an_added_line_and_not_on_an_inline_comment"]
        is False
    )
    # The negative outcome is pinned, not hidden: the check does not hold on this tree.
    assert not nd.gate_check_holds(GATE_CHECK)
    by_file = {
        rel: [
            *row["listed_gates_that_failed"],
            *row["line_shift_gates_that_failed"],
            *row["gates_of_another_file_that_failed"],
        ]
        for rel, row in GATE_CHECK["files"].items()
    }
    inline_by_file = {
        rel: [
            *row["on_an_inline_comment"]["listed_gates_that_failed"],
            *row["on_an_inline_comment"]["line_shift_gates_that_failed"],
            *row["on_an_inline_comment"]["gates_of_another_file_that_failed"],
        ]
        for rel, row in GATE_CHECK["files"].items()
    }
    assert (
        nd.gate_check_report(GATE_CHECK["failed_on_the_unmodified_copy"], by_file, inline_by_file)
        == GATE_CHECK
    )
    assert "no other test" in GATE_CHECK["does_not_show"]


# ---------------------------------------------------------------------------
# D140: line-shift gates, and the comment that adds no line
# ---------------------------------------------------------------------------

RUN_21CE3D1 = json.loads(
    (ROOT / "data/manifests/named_defects_21ce3d1_verifier_run.json").read_text(encoding="utf-8")
)
GUARD_CONTROLS = "tests/test_generator_guards.py::test_committed_controls_are_current_and_all_held"


def test_the_one_line_shift_gate_is_the_test_the_21ce3d1_neutral_row_found() -> None:
    assert nd.LINE_SHIFT_GATES == {nd.SUITE: (GUARD_CONTROLS,)}
    assert set(nd.LINE_SHIFT_GATES) <= set(nd.DEFECT_FILES)
    every_byte_gate = {g for rel in nd.DEFECT_FILES for g in nd.gates_for(rel)}
    for rel, gates in nd.LINE_SHIFT_GATES.items():
        assert not set(gates) & every_byte_gate, rel
        assert nd.not_counted_for(rel) == nd.gates_for(rel) + gates
    assert nd.not_counted_for(nd.LOSS) == nd.gates_for(nd.LOSS)
    found = RUN_21CE3D1["gate_list_against_neutral_edits"][
        "fail_on_a_neutral_edit_and_are_not_listed"
    ]
    assert found == {rel: list(v) for rel, v in nd.LINE_SHIFT_GATES.items()}


def test_the_21ce3d1_rows_are_older_than_the_98fff1a_gate_correction() -> None:
    """Rows of another commit, counted again; no test was run for this and it is not the
    tree's count. The line-shift reclassification still explains the one gate those rows
    found, but the correction packaged from the later `98fff1a` rows names tests this older
    run never ran. Counted with today's lists, the rows must say exactly that."""
    again = nd.summarise(RUN_21CE3D1["defects"], RUN_21CE3D1["neutral_controls"])
    assert again["gate_list_held_by_neutral_edits"] is False
    assert again["listed_gates_missing_from_a_row_of_their_file"] == CORRECTION_GATES_AFTER_98FFF1A
    check = again["gate_list_against_neutral_edits"]
    assert check["fail_on_a_neutral_edit_and_are_not_listed"] == {}
    assert check["new_tests_that_fail_on_a_neutral_edit"] == {}
    assert (
        sorted(
            {
                gate
                for gates in check["listed_and_do_not_fail_on_a_neutral_edit"].values()
                for gate in gates
            }
        )
        == CORRECTION_GATES_AFTER_98FFF1A
    )
    in_suite = [r for r in RUN_21CE3D1["defects"] if r["file"] == nd.SUITE]
    assert in_suite and not {r["id"] for r in in_suite} & nd.defects_that_shift_lines()
    for row in in_suite:
        assert GUARD_CONTROLS not in nd.names_of_tests(row["prior_suite_failing_tests"])
    # The correction moves no defect in or out of the count in these rows or the report's:
    # the added gates are absent from the old rows, so subtracting them changes no verdict.
    for key in (
        "caught_by_prior_suite_besides_byte_change_gates",
        "caught_by_prior_suite_only_by_byte_change_gates",
        "caught_by_neither",
    ):
        assert again[key] == RUN_21CE3D1[key] == REPORT[key], key
    assert REPORT["line_shift_gates"] == again["line_shift_gates"]
    assert REPORT["gate_list_held_by_neutral_edits"] is False  # the report has no neutral row


def test_a_line_shift_gate_is_never_counted_and_is_owed_only_where_a_line_moves() -> None:
    gates = list(nd.gates_for(nd.SUITE))
    shifting = sorted(nd.defects_that_shift_lines())
    assert shifting == sorted(d[0] for d in nd.DEFECTS if d[3].count("\n") != d[4].count("\n"))
    assert shifting and len(shifting) < len(nd.DEFECTS)
    moves, keeps = shifting[0], next(d[0] for d in nd.DEFECTS if d[0] not in shifting)
    # Counted: the gate alone, with or without the byte gates, is a change and not a catch.
    only_gates = _row(keeps, nd.SUITE, [*gates, GUARD_CONTROLS])
    assert nd.prior_suite_fails_on_behaviour(only_gates) is False
    assert nd.prior_suite_fails_on_behaviour(_row(keeps, nd.SUITE, [*gates, RULE])) is True
    # The same test under a defect of another file is not a listed gate there, and counts.
    assert nd.prior_suite_fails_on_behaviour(_row(keeps, nd.LOSS, [GUARD_CONTROLS])) is True
    # Owed: by a row whose defect moves a line, not by one whose defect moves none.
    assert nd.listed_gates_missing_from_rows([_row(keeps, nd.SUITE, gates)]) == []
    assert nd.listed_gates_missing_from_rows([_row(moves, nd.SUITE, gates)]) == [GUARD_CONTROLS]
    assert (
        nd.listed_gates_missing_from_rows([_row(moves, nd.SUITE, [*gates, GUARD_CONTROLS])]) == []
    )
    # A byte-change gate is owed by every row of its file, as before.
    assert nd.listed_gates_missing_from_rows([_row(keeps, nd.SUITE, gates[1:])]) == [gates[0]]


def test_a_line_shift_gate_that_passes_on_the_added_line_does_not_hold_the_list() -> None:
    neutral = [
        _neutral(rel, list(nd.gates_for(rel))) for rel in nd.DEFECT_FILES
    ]  # the byte-change gates only
    summary = nd.summarise([], neutral)
    assert summary["gate_list_held_by_neutral_edits"] is False
    assert summary["gate_list_against_neutral_edits"][
        "listed_and_do_not_fail_on_a_neutral_edit"
    ] == {rel: sorted(v) for rel, v in nd.LINE_SHIFT_GATES.items()}


def test_the_inline_comment_changes_bytes_and_no_line_and_refuses_where_it_is_not_neutral() -> None:
    for rel in nd.DEFECT_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        changed = nd.inline_neutral_text(text)
        assert changed != text and changed.count("\n") == text.count("\n"), rel
        assert changed.splitlines()[:-1] == text.splitlines()[:-1], rel
        assert changed.splitlines()[-1] == text.splitlines()[-1] + nd.INLINE_NEUTRAL_EDIT, rel
        assert (text + nd.NEUTRAL_EDIT).count("\n") > text.count("\n")
    assert nd.INLINE_NEUTRAL_EDIT.lstrip().startswith("#") and "\n" not in nd.INLINE_NEUTRAL_EDIT
    # No line break at the end, or a line continued past the end: not neutral, refused.
    for not_neutral in ("x = 1", "x = 1\\\n"):
        with pytest.raises(RuntimeError):
            nd.inline_neutral_text(not_neutral)
    assert nd.shifts_lines("a\n", "a\nb\n") and not nd.shifts_lines("a\n", "b\n")


def test_the_gate_check_report_tells_the_two_kinds_apart() -> None:
    added = {rel: list(nd.not_counted_for(rel)) for rel in nd.DEFECT_FILES}
    inline = {rel: list(nd.gates_for(rel)) for rel in nd.DEFECT_FILES}
    assert nd.gate_check_holds(nd.gate_check_report([], added, inline))
    # Fails on the inline comment too: it is a byte-change gate listed in the wrong list.
    wrong_kind = nd.gate_check_report([], added, added)
    assert wrong_kind["every_listed_gate_fails_on_its_files_and_only_there"] is True
    assert not nd.gate_check_holds(wrong_kind)
    assert wrong_kind["files"][nd.SUITE]["on_an_inline_comment"][
        "line_shift_gates_that_failed"
    ] == [GUARD_CONTROLS]
    # Passes on the added line: not a gate of either kind.
    not_a_gate = nd.gate_check_report([], inline, inline)
    assert not_a_gate["files"][nd.SUITE]["line_shift_gates_that_did_not_fail"] == [GUARD_CONTROLS]
    assert not nd.gate_check_holds(not_a_gate)
    # A byte-change gate that passes on the inline comment is reported as well.
    dropped = {**inline, nd.LOSS: list(nd.gates_for(nd.LOSS))[1:]}
    assert not nd.gate_check_holds(nd.gate_check_report([], added, dropped))
    assert not nd.gate_check_holds(nd.gate_check_report([GUARD_CONTROLS], added, inline))


def test_the_report_says_whether_its_rows_hold_the_gate_list() -> None:
    """Until a full run with neutral rows is committed the report says it is unchecked.

    A report that claims the list is held must carry a neutral row for every defect file and
    no row older than a listed gate; one that does not claim it is the state D090 leaves.
    """
    assert REPORT == nd.summarise(REPORT["defects"], REPORT["neutral_controls"])
    stale = REPORT["listed_gates_missing_from_a_row_of_their_file"]
    if REPORT["gate_list_held_by_neutral_edits"]:
        assert [n["file"] for n in REPORT["neutral_controls"]] == list(nd.DEFECT_FILES)
        assert stale == []
    else:
        check = REPORT["gate_list_against_neutral_edits"]
        # Unchecked is allowed; contradicted is not.
        assert check["fail_on_a_neutral_edit_and_are_not_listed"] == {}
        assert check["listed_and_do_not_fail_on_a_neutral_edit"] == {}
        assert check["new_tests_that_fail_on_a_neutral_edit"] == {}
        assert check["files_without_a_neutral_row"] == list(nd.DEFECT_FILES)
        assert REPORT["neutral_controls"] == []
