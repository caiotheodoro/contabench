"""Taking up a named-defect run another clone made (DECISIONS.md D141).

`scripts/named_defects_harvest.py` reads a run it did not start: the process list, the clone,
the log. Section 1 holds the reading of a log against rows, on the committed log and file of
the run on `21ce3d1`. Section 2 holds what the rows say of a test that failed on a comment and
is not listed. Section 3 takes a run up in scratch repositories: what is copied, and each
reason nothing is. Section 4 holds the committed comparison to the tree.

No test here reads a file a defect is planted in or compares the tree with a run commit, so
none fails on a comment line. No test starts `scripts/named_defects.py`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ("scripts/named_defects.py", "scripts/named_defects_run.py", "scripts/named_defects_harvest.py")  # fmt: skip


def _load(name: str, path: Path):  # noqa: ANN202
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ndh = _load("_harvest_test_harvest", ROOT / "scripts/named_defects_harvest.py")
nd, ndr = ndh.modules(ROOT)
LISTS = ndh.tree_lists(nd)
MANIFESTS = ROOT / "data/manifests"
ROWS_21CE3D1 = json.loads((MANIFESTS / "named_defects_21ce3d1_verifier_run.json").read_text(encoding="utf-8"))  # fmt: skip
LOG_21CE3D1 = (MANIFESTS / "named_defects_21ce3d1_verifier_run.log").read_text(encoding="utf-8")
RECORD_21CE3D1 = MANIFESTS / "named_defects_21ce3d1_verifier_run.record.json"
LOG_2CFF9A7 = (MANIFESTS / "named_defects_2cff9a7_integration_run.log").read_text(encoding="utf-8")
FOUND_ON_21CE3D1 = "tests/test_generator_guards.py::test_committed_controls_are_current_and_all_held"  # fmt: skip

RULE = "tests/test_rule.py::test_states_a_rule"
NEW_GATE = "tests/test_new_manifest.py::test_committed_manifest_is_current"
ONE_FILE_GATE = "tests/test_one_file.py::test_hash_of_the_runner"
COMMENT_ONLY = "tests/test_odd.py::test_fails_on_a_trailing_comment"


def _listed(rel: str) -> list[str]:
    """Every gate this tree lists for a file, of whichever kinds its script has."""
    return ndh.not_counted_for(LISTS, rel, ndr)


MOVING = ndh.defects_that_move_a_line(nd)


def _counted(report: dict, lists: dict) -> dict:
    return ndh.counted(report, lists, list(nd.DEFECT_FILES), nd, ndr)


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


def _full_run(on_comment: dict[str, list[str]] | None = None, on_defects: dict[str, list[str]] | None = None) -> dict:  # fmt: skip
    """What a full run writes: a comment fails its file's gates and `on_comment`; a defect
    fails the gates, `on_defects` of its file and, S05 apart, a test that states a rule."""
    on_comment, on_defects = on_comment or {}, on_defects or {}
    neutral = [
        _row(nd.neutral_id(rel), rel, "a comment line is added", [*_listed(rel), *on_comment.get(rel, [])], False)
        for rel in nd.DEFECT_FILES
    ]  # fmt: skip
    rows = [
        _row(d[0], d[1], d[2], [*_listed(d[1]), *on_defects.get(d[1], []), *([] if d[0] == "S05" else [RULE])], True)
        for d in nd.DEFECTS
    ]  # fmt: skip
    return nd.summarise(rows, neutral)


def _log_of(report: dict, tail: str = "Thu Dec  3 23:00:00 UTC 2026\n") -> str:
    """The log the starting shell leaves: the script's two streams, `rc=N`, a date."""
    text = ""
    held = report["gate_list_held_by_neutral_edits"]
    if not held:
        text += (
            "the listed gates are not what failed on the neutral edits; the totals above are "
            "not supportable until the lists are corrected and `--resummarise` is run:\n"
            + json.dumps(report["gate_list_against_neutral_edits"], indent=2)
            + "\n"
        )
    text += f"wrote {ndh.REPORT_REL}\n"
    text += (
        f"{report['n_defects']} defects: prior suite {report['caught_by_prior_suite']} "
        f"({report['caught_by_prior_suite_besides_byte_change_gates']} besides the "
        "byte-change gates), "
        f"new tests {report['caught_by_new_tests']}, neither {report['caught_by_neither']}\n"
    )
    return text + f"rc={0 if held else 3}\n" + tail


# ---------------------------------------------------------------------------
# 1. A log is held to the rows
# ---------------------------------------------------------------------------


def test_the_log_of_the_21ce3d1_run_is_the_log_of_its_rows() -> None:
    facts = ndh.log_facts(LOG_21CE3D1)
    assert facts["rc_lines"] == [3] and facts["wrote_lines"] == 1
    assert facts["not_held_printed"] == ROWS_21CE3D1["gate_list_against_neutral_edits"]
    assert facts["count_lines"] == [
        {key: ROWS_21CE3D1[key] for key in facts["count_lines"][0]}
    ]  # fmt: skip
    assert ndh.log_against_report(facts, ROWS_21CE3D1) == []
    # The log the script would print for those rows is read the same way.
    assert ndh.log_against_report(ndh.log_facts(_log_of(ROWS_21CE3D1)), ROWS_21CE3D1) == []


def test_a_log_that_is_not_of_the_rows_is_named() -> None:
    def wrong(log: str, report: dict = ROWS_21CE3D1) -> str:
        return " | ".join(ndh.log_against_report(ndh.log_facts(log), report))

    assert "0 lines of the form rc=N" in wrong(LOG_21CE3D1.replace("rc=3\n", ""))
    assert "2 lines of the form rc=N" in wrong(LOG_21CE3D1 + "rc=3\n")
    assert "wrote no report" in wrong(LOG_2CFF9A7)
    assert ndh.log_facts(LOG_2CFF9A7)["baseline_failed_line"].startswith("unmodified tree does")
    assert "wrote no report" in wrong(LOG_21CE3D1.replace("rc=3", "rc=2"))
    assert "0 lines `wrote" in wrong(LOG_21CE3D1.replace("wrote data", "would write data"))
    assert "caught_by_prior_suite_besides_byte_change_gates 18" in wrong(
        LOG_21CE3D1.replace("(19 besides", "(18 besides")
    )
    assert "caught_by_neither ['S05']" in wrong(LOG_21CE3D1.replace("neither []", "neither ['S05']"))  # fmt: skip
    # The code and the rows have to agree in both directions.
    assert "says its lists were held" in wrong(LOG_21CE3D1, _full_run())
    assert "the lists were not held" in wrong(_log_of(_full_run()), ROWS_21CE3D1)
    assert "are not the report's" in wrong(LOG_21CE3D1.replace("test_generator_guards", "test_other"))  # fmt: skip
    held = _full_run()
    assert wrong(_log_of(held), held) == ""


# ---------------------------------------------------------------------------
# 2. What the rows say of a test that failed on a comment and is not listed
# ---------------------------------------------------------------------------


def test_an_unlisted_test_is_a_gate_only_if_it_also_fails_under_every_defect_of_the_file() -> None:
    everywhere = dict.fromkeys(nd.DEFECT_FILES, [NEW_GATE])
    report = _full_run(
        on_comment={**everywhere, nd.RUNNER: [NEW_GATE, ONE_FILE_GATE], nd.SUITE: [NEW_GATE, COMMENT_ONLY]},
        on_defects={**everywhere, nd.RUNNER: [NEW_GATE, ONE_FILE_GATE]},
    )  # fmt: skip
    found = ndh.unlisted_tests(report, LISTS, ndr, MOVING)
    assert {rel: sorted(tests) for rel, tests in found.items()} == {
        **{rel: [NEW_GATE] for rel in nd.DEFECT_FILES},
        nd.RUNNER: sorted([NEW_GATE, ONE_FILE_GATE]),
        nd.SUITE: sorted([NEW_GATE, COMMENT_ONLY]),
    }
    assert {found[rel][NEW_GATE]["kind"] for rel in nd.DEFECT_FILES} == {"gate_of_every_defect_file"}  # fmt: skip
    assert found[nd.RUNNER][ONE_FILE_GATE]["kind"] == "gate_of_this_file"
    odd = found[nd.SUITE][COMMENT_ONLY]
    assert odd["kind"] == "fails_on_the_comment_alone" and odd["fails_under_defects_of_the_file"] == []  # fmt: skip
    assert set(ndh.KINDS) == {"gate_of_every_defect_file", "gate_of_this_file", "fails_on_the_comment_alone"}  # fmt: skip

    # The lists that are exactly what failed on the comments hold the neutral rows by
    # construction; the test that fails on the comment alone is then a gate missing from a row.
    observed = ndh.lists_the_neutral_rows_give(report, ndr)
    assert NEW_GATE in observed["byte_change_gates"]
    assert observed["file_byte_change_gates"][nd.RUNNER] == sorted(
        [*nd.FILE_BYTE_CHANGE_GATES[nd.RUNNER], ONE_FILE_GATE]
    )
    assert COMMENT_ONLY in observed["file_byte_change_gates"][nd.SUITE]
    counted = _counted(report, observed)
    assert counted["gate_list_held_by_neutral_edits"] is True
    assert counted["listed_gates_missing_from_a_row_of_their_file"] == [COMMENT_ONLY]
    # With the unlisted gates listed, S05 is again caught by gates alone; unlisted, it is not.
    assert counted["caught_by_prior_suite_only_by_byte_change_gates"] == ["S05"]
    assert _counted(report, LISTS)["caught_by_prior_suite_only_by_byte_change_gates"] == []


def test_a_test_that_fails_where_lines_move_is_told_from_one_that_fails_on_the_comment_alone() -> (
    None
):
    # The comment of a full run is a line added at the end of the file. A test that holds a
    # line number fails on it and under the defects that move a line, and under no other.
    by_file: dict[str, list[str]] = {}
    for d in nd.DEFECTS:
        by_file.setdefault(d[1], []).append(d[0])
    rel, ids = next((rel, ids) for rel, ids in by_file.items() if len(ids) > 1)
    report = _full_run(on_comment={rel: [COMMENT_ONLY]})
    for row in report["defects"]:
        if row["id"] == ids[0]:
            row["prior_suite_failing_tests"] = sorted(
                [*row["prior_suite_failing_tests"], COMMENT_ONLY]
            )
    told = ndh.unlisted_tests(report, LISTS, ndr, [ids[0]])[rel][COMMENT_ONLY]
    assert told["kind"] == "fails_on_the_comment_alone"
    assert told["defects_of_the_file_that_move_a_line"] == [ids[0]]
    assert told["fails_under_exactly_the_defects_that_move_a_line"] is True
    # Told that another defect moves a line, or that none does, the rows do not say so.
    for moving in ([ids[1]], ids[:2], [], None):
        other = ndh.unlisted_tests(report, LISTS, ndr, moving)[rel][COMMENT_ONLY]
        assert other["fails_under_exactly_the_defects_that_move_a_line"] is False
    # Which defects move a line is read from the anchors of the script, not typed.
    assert MOVING == [d[0] for d in nd.DEFECTS if d[3].count("\n") != d[4].count("\n")]
    assert set(MOVING) <= {d[0] for d in nd.DEFECTS}


def test_the_lists_of_a_script_are_read_with_whichever_kinds_it_has() -> None:
    class Two:
        BYTE_CHANGE_GATES = ("t::a",)
        FILE_BYTE_CHANGE_GATES = {"f.py": ("t::b",)}

    class Three(Two):
        LINE_SHIFT_GATES = {"f.py": ("t::c",), "g.py": ("t::d",)}

    two, three = ndh.tree_lists(Two), ndh.tree_lists(Three)
    assert two == {"byte_change_gates": ["t::a"], "file_byte_change_gates": {"f.py": ["t::b"]}}
    assert three == {**two, ndh.LINE_SHIFT_KEY: {"f.py": ["t::c"], "g.py": ["t::d"]}}
    assert ndh.not_counted_for(two, "f.py", ndr) == ["t::a", "t::b"]
    assert ndh.not_counted_for(three, "f.py", ndr) == ["t::a", "t::b", "t::c"]
    assert ndh.not_counted_for(three, "g.py", ndr) == ["t::a", "t::d"]
    assert ndh.not_counted_for(three, "h.py", ndr) == ["t::a"]
    # This tree's lists are the tree's script's, and the record script reads the same text.
    source = (ROOT / "scripts/named_defects.py").read_text(encoding="utf-8")
    assert ndr.script_facts(source)["gate_lists"] == LISTS


def test_the_test_the_21ce3d1_run_found_fails_on_the_comment_alone() -> None:
    found = ndh.unlisted_tests(ROWS_21CE3D1, LISTS, ndr, MOVING)
    if FOUND_ON_21CE3D1 in _listed(nd.SUITE):
        # A tree that lists it, as a gate of either kind, has nothing unlisted on that run.
        assert found == {}
        return
    in_suite = [d[0] for d in nd.DEFECTS if d[1] == nd.SUITE]
    assert found == {
        nd.SUITE: {
            FOUND_ON_21CE3D1: {
                "kind": "fails_on_the_comment_alone",
                "fails_under_defects_of_the_file": [],
                "defects_of_the_file": 2,
                "defects_of_the_file_that_move_a_line": [i for i in in_suite if i in MOVING],
                "fails_under_exactly_the_defects_that_move_a_line": False,
                "fails_on_the_comment_in_other_files": [],
            }
        }
    }


def test_two_files_of_rows_are_compared_defect_by_defect_with_the_gates_left_out() -> None:
    here = _full_run()
    assert ndh.rows_against(here, here, LISTS, ndr) == {
        "defects_only_in_the_other_file": [],
        "defects_that_differ": {},
        "defects_whose_verdict_besides_gates_differs": [],
    }
    there = json.loads(json.dumps(here))
    s05 = next(r for r in there["defects"] if r["id"] == "S05")
    s05["prior_suite_failing_tests"] = sorted([*s05["prior_suite_failing_tests"], RULE])
    s01 = next(r for r in there["defects"] if r["id"] == "S01")
    s01["prior_suite_failing_tests"] = sorted([*s01["prior_suite_failing_tests"], COMMENT_ONLY])
    there["defects"] = [r for r in there["defects"] if r["id"] != "G02"]
    diff = ndh.rows_against(here, there, LISTS, ndr)
    assert diff["defects_whose_verdict_besides_gates_differs"] == ["S05"]
    assert diff["defects_that_differ"]["S05"]["prior_tests_besides_gates_only_there"] == [RULE]
    assert diff["defects_that_differ"]["S01"]["caught_besides_gates_here"] is True
    assert diff["defects_that_differ"]["G02"] == {"not_in_the_other_file": True}
    assert ndh.rows_against(there, here, LISTS, ndr)["defects_only_in_the_other_file"] == ["G02"]


# ---------------------------------------------------------------------------
# 3. Taking a run up, in scratch repositories
# ---------------------------------------------------------------------------

VERSION = platform.python_version()


def _git_in(where: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=where,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _scratch(tmp_path: Path, monkeypatch, report: dict | None = None):  # noqa: ANN001, ANN202
    """This tree stood in for by `home`, and `clone`, a clone of it in which a run ended: the
    report it wrote, a log beside the clone, a linked environment."""
    home = tmp_path / "home"
    for rel in SCRIPTS:
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, home / rel)
    for rel in (*nd.DEFECT_FILES, "src/contabench/other.py", "tests/test_a.py"):
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        (home / rel).write_text(f"# {rel}\n", encoding="utf-8")
    (home / ".gitignore").write_text(".venv/\n", encoding="utf-8")
    committed = home / ndh.REPORT_REL
    committed.parent.mkdir(parents=True)
    committed.write_text(nd.render(nd.summarise([], [])), encoding="utf-8")
    _git_in(home, "init", "-q")
    _git_in(home, "add", "-A")
    _git_in(home, "commit", "-q", "-m", "the run commit")
    clone = tmp_path / "elsewhere" / "tree_nd"
    clone.parent.mkdir()
    _git_in(tmp_path, "clone", "-q", str(home), str(clone))
    env = tmp_path / "env" / "bin"
    env.mkdir(parents=True)
    (env / "python").symlink_to(sys.executable)
    (clone / ".venv").symlink_to(tmp_path / "env")
    report = report if report is not None else _full_run()
    (clone / ndh.REPORT_REL).write_text(nd.render(report), encoding="utf-8")
    log = clone.parent / "named_defects_full.log"
    log.write_text(_log_of(report), encoding="utf-8")
    mod = _load("_scratch_named_defects_harvest", home / "scripts/named_defects_harvest.py")
    monkeypatch.setattr(mod, "processes", lambda: [])
    return mod, home, clone, log


def _args(clone: Path, log: Path, **over) -> argparse.Namespace:  # noqa: ANN003
    told = {
        "clone": str(clone),
        "log": str(log),
        "pid": None,
        "commit": "HEAD",
        "workers": 3,
        "python": VERSION,
        "label": "verifier",
        "who": "a test",
        "departure": [],
        "dry_run": False,
    }
    return argparse.Namespace(**{**told, **over})


def _written(home: Path) -> list[str]:
    return sorted(p.name for p in (home / "data/manifests").iterdir())


def test_a_run_that_ended_is_copied_byte_for_byte_with_a_record_and_a_comparison(
    tmp_path: Path, monkeypatch, capsys
) -> None:  # noqa: ANN001
    mod, home, clone, log = _scratch(tmp_path, monkeypatch)
    before = _written(home)
    assert mod.harvest(_args(clone, log, dry_run=True), home) == 0
    assert "dry run" in capsys.readouterr().out and _written(home) == before
    assert mod.harvest(_args(clone, log), home) == 0
    head = _git_in(home, "rev-parse", "HEAD").strip()
    stem = f"named_defects_{head[:7]}_verifier_run"
    assert _written(home) == sorted(
        [*before, f"{stem}.json", f"{stem}.log", f"{stem}.record.json", f"{stem}.comparison.json"]
    )
    manifests = home / "data/manifests"
    assert (manifests / f"{stem}.json").read_bytes() == (clone / ndh.REPORT_REL).read_bytes()
    assert (manifests / f"{stem}.log").read_bytes() == log.read_bytes()
    # The tree's report is not touched: an archived run is not the tree's count.
    assert json.loads((home / ndh.REPORT_REL).read_text(encoding="utf-8"))["defects"] == []
    record = json.loads((manifests / f"{stem}.record.json").read_text(encoding="utf-8"))
    _nd, scratch_ndr = mod.modules(home)
    assert scratch_ndr.problems(record, home) == []
    assert record["role"] == "archived_run" and record["exit_code"] == 0
    assert record["run_on"]["commit"] == head and record["workers"] == 3
    assert record["count_besides_gates_supported_on_the_run_commit"] is True
    seen = record["observed"]["seen_when_taken_up"]
    assert seen["status_of_the_clone"] == [f" M {ndh.REPORT_REL}", "?? .venv"]
    assert seen["untracked_entries_the_script_does_not_copy"] == [".venv"]
    assert seen["sha256_of_the_report_in_the_clone"] == record["file_sha256"]
    assert seen["sha256_of_the_log_beside_the_clone"] == record["log"]["sha256"]
    comparison = json.loads((manifests / f"{stem}.comparison.json").read_text(encoding="utf-8"))
    assert comparison["count_besides_gates_supported_on_the_run_commit_with_the_lists_of_this_tree"] is True  # fmt: skip
    assert comparison["failed_on_a_comment_and_not_listed_in_this_tree"] == {}
    assert comparison["caught_only_by_gates"]["with_the_lists_of_this_tree"] == ["S05"]
    assert mod.held(home) == {f"data/manifests/{stem}.record.json": []}
    # A second run taken up is among "the other rows" of the first: both comparisons hold.
    assert mod.harvest(_args(clone, log, label="again"), home) == 0
    assert sorted(mod.held(home).values()) == [[], []]
    for path in manifests.glob("*_again_run*"):
        path.unlink()
    assert mod.compare(argparse.Namespace(record=None, check=False), home) == 0
    # Taking the same run up again writes the same bytes; other bytes are not overwritten.
    capsys.readouterr()
    assert mod.harvest(_args(clone, log), home) == 0
    (manifests / f"{stem}.log").write_text("another log\nrc=0\n", encoding="utf-8")
    assert mod.harvest(_args(clone, log), home) == 4
    assert "exists with other bytes" in capsys.readouterr().err
    assert mod.held(home)[f"data/manifests/{stem}.record.json"] != []


def test_an_exit_3_is_taken_up_as_what_it_is(tmp_path: Path, monkeypatch, capsys) -> None:  # noqa: ANN001
    report = _full_run(on_comment={nd.SUITE: [COMMENT_ONLY], nd.LOSS: [NEW_GATE]}, on_defects={nd.LOSS: [NEW_GATE]})  # fmt: skip
    mod, home, clone, log = _scratch(tmp_path, monkeypatch, report)
    assert mod.harvest(_args(clone, log), home) == 0
    assert "exit code 3" in capsys.readouterr().out
    record_path = next((home / "data/manifests").glob("*_run.record.json"))
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["exit_code"] == 3
    assert record["count_besides_gates_supported_on_the_run_commit"] is False
    comparison = json.loads(mod.comparison_path(record_path).read_text(encoding="utf-8"))
    found = comparison["failed_on_a_comment_and_not_listed_in_this_tree"]
    assert found[nd.LOSS][NEW_GATE]["kind"] == "gate_of_this_file"
    assert found[nd.SUITE][COMMENT_ONLY]["kind"] == "fails_on_the_comment_alone"
    assert comparison["with_those_lists"]["listed_gates_missing_from_a_row_of_their_file"] == [COMMENT_ONLY]  # fmt: skip
    assert comparison["unsupported_because"] == [
        "the lists of this tree are not what failed on the neutral edits of the run"
    ]
    # A comparison edited by hand, or left behind by a change, is named by `check`.
    path = mod.comparison_path(record_path)
    path.write_text(path.read_text(encoding="utf-8").replace("gate_of_this_file", "x", 1), encoding="utf-8")  # fmt: skip
    assert mod.check(argparse.Namespace(), home) == 1
    assert "NOT held" in capsys.readouterr().out
    rel = str(record_path.relative_to(home))
    assert mod.compare(argparse.Namespace(record=rel, check=True), home) == 1
    assert mod.compare(argparse.Namespace(record=rel, check=False), home) == 0
    assert mod.check(argparse.Namespace(), home) == 0


def test_a_run_is_held_to_the_script_of_its_commit_when_this_tree_lists_other_gates(
    tmp_path: Path, monkeypatch, capsys
) -> None:  # noqa: ANN001
    mod, home, clone, log = _scratch(tmp_path, monkeypatch)
    run_commit = _git_in(home, "rev-parse", "HEAD").strip()
    good_report = (clone / ndh.REPORT_REL).read_bytes()
    # After the run commit this tree lists one more gate, as a lane that corrects the lists
    # does. The rows of the run were written by the script of the run commit.
    script = home / "scripts/named_defects.py"
    text = script.read_text(encoding="utf-8")
    opening = "BYTE_CHANGE_GATES: tuple[str, ...] = (\n"
    assert text.count(opening) == 1
    script.write_text(text.replace(opening, opening + f'    "{NEW_GATE}",\n'), encoding="utf-8")
    _git_in(home, "commit", "-q", "-am", "a gate listed after the run")
    later, _later_ndr = mod.modules(home)
    assert NEW_GATE in later.BYTE_CHANGE_GATES and NEW_GATE not in nd.BYTE_CHANGE_GATES
    of_commit = mod.script_of_commit(run_commit, home)
    assert tuple(of_commit.BYTE_CHANGE_GATES) == tuple(nd.BYTE_CHANGE_GATES)
    assert of_commit.render(of_commit.summarise([], [])) == nd.render(nd.summarise([], []))
    # What this tree's script would write from the same rows is not what the run wrote.
    rows = json.loads(good_report.decode("utf-8"))
    by_this_tree = later.render(later.summarise(rows["defects"], rows["neutral_controls"]))
    assert by_this_tree.encode("utf-8") != good_report

    # The run is taken up: its file is what the script of its commit writes from its rows.
    assert mod.harvest(_args(clone, log, commit=run_commit), home) == 0
    capsys.readouterr()
    record_path = home / f"data/manifests/named_defects_{run_commit[:7]}_verifier_run.record.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["exit_code"] == 0 and record["run_on"]["commit"] == run_commit
    assert record["count_besides_gates_supported_on_the_run_commit"] is True
    assert NEW_GATE not in record["gate_lists_of_the_run"]["byte_change_gates"]
    # The comparison is with the lists this tree has now, and says the run does not hold them.
    comparison = json.loads(mod.comparison_path(record_path).read_text(encoding="utf-8"))
    assert NEW_GATE in comparison["gate_lists_of_this_tree"]["byte_change_gates"]
    assert comparison["gate_lists_changed_since_the_run"] != mod.modules(home)[1].list_changes(
        record["gate_lists_of_the_run"], record["gate_lists_of_the_run"]
    )
    assert comparison["count_besides_gates_supported_on_the_run_commit_with_the_lists_of_this_tree"] is False  # fmt: skip
    assert comparison["with_the_lists_of_this_tree"]["listed_gates_missing_from_a_row_of_their_file"] == [NEW_GATE]  # fmt: skip
    assert mod.held(home) == {str(record_path.relative_to(home)): []}
    for path in (home / "data/manifests").glob("*_verifier_run*"):
        path.unlink()

    # A file with the totals this tree's script would write is not the file of that run, and
    # neither is the log that would go with it.
    (clone / ndh.REPORT_REL).write_text(by_this_tree, encoding="utf-8")
    log.write_text(_log_of(json.loads(by_this_tree)), encoding="utf-8")
    err = _refused(mod, home, capsys, _args(clone, log, commit=run_commit))
    assert "not what the script of the commit writes from these rows" in err or "rc=" in err
    (clone / ndh.REPORT_REL).write_bytes(good_report)
    err = _refused(mod, home, capsys, _args(clone, log, commit=run_commit))
    assert "the log says" in err or "count line" in err or "printed are not the report's" in err

    # Told the later commit, the clone is not that commit.
    assert "not the commit told" in _refused(mod, home, capsys, _args(clone, log, commit="HEAD"))


def test_what_is_seen_of_a_run_names_the_script_its_rows_are_read_with(
    tmp_path: Path, monkeypatch
) -> None:  # noqa: ANN001
    mod, home, clone, log = _scratch(tmp_path, monkeypatch)
    facts = mod.gather(clone, log, None, home)
    assert facts["rows_named_by_the_script_of"] == "the clone's HEAD"
    assert facts["copies_a_full_run_makes"] == 1 + len(nd.DEFECT_FILES) + len(nd.DEFECTS)
    assert facts["ended"] is True and facts["copies_being_run"] == []
    # Reading a clone leaves it as it was.
    assert _git_in(clone, "status", "--porcelain").splitlines() == [f" M {ndh.REPORT_REL}", "?? .venv"]  # fmt: skip


def _refused(mod, home: Path, capsys, args: argparse.Namespace) -> str:  # noqa: ANN001
    before = _written(home)
    assert mod.harvest(args, home) == 4
    assert _written(home) == before
    err = capsys.readouterr().err
    assert err.startswith("refused; nothing written:")
    return err


def test_nothing_is_taken_from_a_run_that_has_not_ended(
    tmp_path: Path, monkeypatch, capsys
) -> None:  # noqa: ANN001
    mod, home, clone, log = _scratch(tmp_path, monkeypatch)
    run = {"pid": 77, "ppid": 1, "cwd": str(clone.resolve()), "cmd": ["python", "scripts/named_defects.py", "--workers", "3"]}  # fmt: skip
    shell = {"pid": 76, "ppid": 1, "cwd": str(clone.resolve()), "cmd": ["bash", "-c", "python scripts/named_defects.py > log; echo rc=$? >> log"]}  # fmt: skip
    child = {"pid": 78, "ppid": 77, "cwd": str(tmp_path), "cmd": ["python", "-m", "pytest", "tests"]}  # fmt: skip
    other = {"pid": 79, "ppid": 1, "cwd": str(home), "cmd": ["python", "scripts/named_defects.py"]}
    # The rows of an unfinished run are in memory only: the files a clone holds meanwhile are
    # the commit's own, or here a complete-looking pair, and neither is taken.
    for alive in ([run, child], [shell]):
        monkeypatch.setattr(mod, "processes", lambda alive=alive: [*alive, other])
        assert "the run has not ended" in _refused(mod, home, capsys, _args(clone, log))
    # A run in another directory is another run.
    monkeypatch.setattr(mod, "processes", lambda: [other])
    assert mod.harvest(_args(clone, log, dry_run=True), home) == 0
    # A process id told and still alive, whatever its directory.
    assert "process [79] is alive" in _refused(mod, home, capsys, _args(clone, log, pid=79))
    # Where the process list cannot be read, the end of the run cannot be seen.
    monkeypatch.setattr(mod, "processes", lambda: None)
    assert "process list cannot be read" in _refused(mod, home, capsys, _args(clone, log))


def test_each_way_the_clone_is_not_a_finished_run_of_the_commit_is_refused(
    tmp_path: Path, monkeypatch, capsys
) -> None:  # noqa: ANN001
    mod, home, clone, log = _scratch(tmp_path, monkeypatch)
    good_log, good_report = log.read_text(encoding="utf-8"), (clone / ndh.REPORT_REL).read_bytes()

    def refused(**over) -> str:  # noqa: ANN003
        return _refused(mod, home, capsys, _args(clone, log, **over))

    # The log.
    log.write_text(good_log.replace("rc=0\n", ""), encoding="utf-8")
    assert "0 lines of the form rc=N" in refused()
    log.write_text(LOG_2CFF9A7, encoding="utf-8")
    assert "wrote no report" in refused()
    log.write_text(good_log.replace("neither []", "neither ['S01']"), encoding="utf-8")
    assert "the count line of the log says caught_by_neither" in refused()
    log.unlink()
    assert "the log is absent" in refused()
    log.write_text(good_log, encoding="utf-8")

    # The report: absent, the commit's own, edited after the run, written after the log.
    (clone / ndh.REPORT_REL).unlink()
    assert "the clone holds no report" in refused()
    _git_in(clone, "checkout", "--", ndh.REPORT_REL)
    assert "the run wrote none" in refused()
    edited = json.loads(good_report.decode("utf-8"))
    edited["defects"][4]["prior_suite_failing_tests"].append(RULE)
    (clone / ndh.REPORT_REL).write_text(nd.render(edited), encoding="utf-8")
    assert "not what the script of the commit writes from these rows" in refused()
    (clone / ndh.REPORT_REL).write_bytes(good_report.replace(b"\n", b"\r\n"))
    assert "not the bytes the script writes" in refused()
    (clone / ndh.REPORT_REL).write_bytes(good_report)
    later = log.stat().st_mtime + 60
    os.utime(clone / ndh.REPORT_REL, (later, later))
    assert "written after the log ended" in refused()
    os.utime(log, (later + 60, later + 60))
    assert mod.harvest(_args(clone, log, dry_run=True), home) == 0
    capsys.readouterr()

    # The told facts.
    assert "not the version told" in refused(python="2.7.18")
    assert "exit code" not in refused(python="2.7.18")
    (clone / ".venv").unlink()
    assert "no environment whose interpreter" in refused()
    (clone / ".venv").symlink_to(tmp_path / "env")

    # The tree of the run: a patched script, a changed test, a file the copies would hold.
    script = clone / "scripts/named_defects.py"
    text = script.read_text(encoding="utf-8")
    script.write_text(text + "\n# patched\n", encoding="utf-8")
    err = refused()
    assert "changed tracked files besides the report: ['scripts/named_defects.py']" in err
    assert "compared files on the clone's disk are not the commit's" in err
    script.write_text(text, encoding="utf-8")
    (clone / "tests/conftest.py").write_text("# left by hand\n", encoding="utf-8")
    assert "were copied into every planted tree: ['tests/conftest.py']" in refused()
    # Told as a departure it is archived, and supports no count.
    assert mod.harvest(_args(clone, log, departure=["tests/conftest.py was in the clone"], dry_run=True), home) == 0  # fmt: skip
    capsys.readouterr()
    (clone / "tests/conftest.py").unlink()

    # Another commit than the one told.
    _git_in(clone, "commit", "-q", "--allow-empty", "-m", "one more")
    assert "not the commit told" in refused()


def test_a_departure_is_archived_and_never_adopted_and_a_clean_run_is(
    tmp_path: Path, monkeypatch, capsys
) -> None:  # noqa: ANN001
    mod, home, clone, log = _scratch(tmp_path, monkeypatch)
    (clone / "notes.txt").write_text("left by hand\n", encoding="utf-8")
    assert mod.harvest(_args(clone, log, label="patched", departure=["notes.txt was in the clone"]), home) == 0  # fmt: skip
    departed = next((home / "data/manifests").glob("*_patched_run.record.json"))
    assert json.loads(departed.read_text(encoding="utf-8"))["count_besides_gates_supported_on_the_run_commit"] is False  # fmt: skip
    capsys.readouterr()

    def adopt(path: Path, dry: bool = False) -> int:
        told = argparse.Namespace(record=str(path.relative_to(home)), dry_run=dry)
        return mod.adopt(told, home)

    assert adopt(departed) == 4
    assert "departed from its commit" in capsys.readouterr().err
    (clone / "notes.txt").unlink()
    assert mod.harvest(_args(clone, log), home) == 0
    record_path = next((home / "data/manifests").glob("*_verifier_run.record.json"))
    _nd, scratch_ndr = mod.modules(home)
    run_path = home / "data/manifests/named_defects_run.json"

    # A defect file that is no longer the run commit's: the rows are not of this tree.
    loss = home / nd.LOSS
    loss.write_text(loss.read_text(encoding="utf-8") + nd.NEUTRAL_EDIT, encoding="utf-8")
    assert adopt(record_path) == 4
    assert f"the rows are not of this tree: these differ from the run commit: ['{nd.LOSS}']" in capsys.readouterr().err  # fmt: skip
    _git_in(home, "checkout", "--", nd.LOSS)

    assert adopt(record_path, dry=True) == 0 and not run_path.exists()
    assert adopt(record_path) == 0
    assert "as the run wrote them" in capsys.readouterr().out
    assert (home / ndh.REPORT_REL).read_bytes() == (clone / ndh.REPORT_REL).read_bytes()
    run = json.loads(run_path.read_text(encoding="utf-8"))
    assert run["role"] == "report" and run["file"] == ndh.REPORT_REL
    assert run["observed"]["adopted_from"] == str(record_path.relative_to(home))
    assert run["log"] == json.loads(record_path.read_text(encoding="utf-8"))["log"]
    state = scratch_ndr.state_of_tree(run_path, home)
    assert state["state"] == "current" and state["supports_the_count_of_this_tree"] is True
    # The comparisons read the tree's report, so they were written again with it.
    assert all(not wrong for wrong in mod.held(home).values())
    # A test added after the run commit: adopted rows, and the check says what they do not show.
    (home / "tests/test_later.py").write_text("# later\n", encoding="utf-8")
    _git_in(home, "add", "tests/test_later.py")
    assert scratch_ndr.state_of_tree(run_path, home)["state"] == "gate_lists_unshown_on_this_tree"
    # The tree's report has one record; a second adoption is refused.
    assert adopt(record_path) == 4
    assert "already has a record" in capsys.readouterr().err


def test_a_planted_copy_is_told_by_its_one_edit(tmp_path: Path) -> None:
    def copy(name: str) -> Path:
        for rel in nd.DEFECT_FILES:
            (tmp_path / name / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, tmp_path / name / rel)
        return tmp_path / name

    clone = copy("clone")
    assert ndh.planted_in(copy("same"), clone, nd) == "unmodified"
    for defect in (nd.DEFECTS[0], nd.DEFECTS[-1]):
        planted = copy(defect[0])
        nd._plant(planted, defect)
        assert ndh.planted_in(planted, clone, nd) == defect[0]
    neutral = copy("neutral")
    nd._plant_neutral(neutral, nd.RUNNER)
    assert ndh.planted_in(neutral, clone, nd) == nd.neutral_id(nd.RUNNER)
    odd = copy("odd")
    (odd / nd.LEAK).write_text("# something else\n", encoding="utf-8")
    assert ndh.planted_in(odd, clone, nd) == f"<an edit to {nd.LEAK} that is no row of the script>"
    assert ndh.planted_in(tmp_path / "gone", clone, nd) is None

    run = {"pid": 5, "ppid": 1, "cwd": str(clone), "cmd": ["python", "scripts/named_defects.py"]}
    children = [
        {"pid": 6, "ppid": 5, "cwd": str(neutral), "cmd": ["python", "-m", "pytest", "tests"]},
        {"pid": 7, "ppid": 5, "cwd": str(tmp_path / "S01"), "cmd": ["python", "-m", "pytest", nd.NEW_TESTS]},
        {"pid": 8, "ppid": 1, "cwd": str(odd), "cmd": ["python", "-m", "pytest", "tests"]},
    ]  # fmt: skip
    assert ndh.runs_in(clone, [run, *children]) == [run]
    seen = ndh.copies_being_run([run], [run, *children], clone, nd)
    assert [(c["row"], c["suite"]) for c in seen] == [(nd.neutral_id(nd.RUNNER), "prior"), ("S01", "adversarial")]  # fmt: skip


# ---------------------------------------------------------------------------
# 4. The committed files
# ---------------------------------------------------------------------------


def test_every_committed_comparison_is_what_its_run_and_this_trees_lists_give() -> None:
    result = ndh.held(ROOT)
    assert str(RECORD_21CE3D1.relative_to(ROOT)) in result
    assert all(not wrong for wrong in result.values()), result


def test_the_comparison_of_the_21ce3d1_run_says_what_d123_found() -> None:
    comparison = json.loads(ndh.comparison_path(RECORD_21CE3D1).read_text(encoding="utf-8"))
    assert comparison["run_commit"].startswith("21ce3d1") and comparison["run_exit_code"] == 3
    assert comparison["failed_on_a_comment_and_not_listed_in_this_tree"] == ndh.unlisted_tests(ROWS_21CE3D1, LISTS, ndr, MOVING)  # fmt: skip
    # Listed or not, the defects caught in the prior suite by gates alone are the same.
    only = comparison["caught_only_by_gates"]
    assert only["with_the_lists_of_this_tree"] == only["with_the_lists_that_are_what_failed_on_the_comments"]  # fmt: skip
    supported = comparison["count_besides_gates_supported_on_the_run_commit_with_the_lists_of_this_tree"]  # fmt: skip
    assert supported is (not comparison["unsupported_because"])
    assert "whether this tree is still the tree of the run" in comparison["does_not_say"]


def test_a_report_is_not_compared_and_only_a_record_named_as_one_is() -> None:
    with pytest.raises(ndh.Refused, match="not named as the record"):
        ndh.comparison_path(MANIFESTS / "named_defects_report.json")
    assert ndh.comparison_path(RECORD_21CE3D1).name == "named_defects_21ce3d1_verifier_run.comparison.json"  # fmt: skip
