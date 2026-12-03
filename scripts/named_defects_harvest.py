"""Take up a full named-defect run that another checkout made: look at it while it runs, hold
what it left to its commit, its log and its rows when it has ended, and copy it only then.

`scripts/named_defects.py` keeps its rows in memory and writes its report once, at the end,
in the clone it ran in. A run takes hours, so the lane that starts one is seldom the lane that
reads it. This script is the reading. It starts no run, stops none, and writes nothing
outside this tree (DECISIONS.md D141, docs/NAMED_DEFECTS_RERUN.md "Taking up a run made in
another clone").

    PYTHONPATH=src python scripts/named_defects_harvest.py status --clone DIR --log FILE [--pid N]
    PYTHONPATH=src python scripts/named_defects_harvest.py harvest --clone DIR --log FILE \
        --commit SHA --workers 3 --python 3.12.16 [--pid N] [--label verifier] [--who TEXT] \
        [--departure TEXT] [--dry-run]
    PYTHONPATH=src python scripts/named_defects_harvest.py compare [--record RECORD] [--check]
    PYTHONPATH=src python scripts/named_defects_harvest.py check
    PYTHONPATH=src python scripts/named_defects_harvest.py adopt --record RECORD [--dry-run]

`status` reads the process list, the clone and the log and prints what it sees. A row of a
run that has not ended is in no file, so `status` names the copies being run and no result.

`harvest` refuses (exit 4, nothing written) unless every one of these holds: no process of
the script has the clone as its directory; the log has one `rc=N` line and N is 0 or 3; the
clone's HEAD is the commit told and that commit is in this clone with the same tree; the only
tracked file the clone changed is the report; no untracked file is one the script would have
copied into its planted trees (or each is told as a departure); every compared file on the
clone's disk has the blob id of the commit; the report is newer than nothing the log is older
than; the log says the report was written and its count line and, on 3, its list of unlisted
tests are the report's; the report is the bytes the script writes from its own rows; the
interpreter of the clone's environment is the version told; and `named_defects_run.build`
takes the rows as a full run with that exit code. Then it copies the report and the log byte
for byte as an archived run, writes the record, and writes the comparison below. An archived
run is evidence about its commit and is never the tree's count.

The report is held to the script of the commit told, loaded from its blob (D142): a tree
that takes a run up after its own gate lists changed still takes it, and the totals this
tree's script would write from the same rows are not the run's.

`compare` reads an archived run against the gate lists of this tree, against the rows of the
tree's report and of the other archived runs, and against `named_defects_gate_check.json`. It
says, for every test that failed on a comment and is not listed, whether it also failed under
every defect of that file (a gate) or under none or some (a test that fails on the comment
alone, which no list holds), and whether it failed under exactly the defects that move a line
of the file. Where the tree's script has a list of line-shift gates, that list is read too. It runs no test and compares no blob id with the tree: whether
the tree is still the tree of the run is `make named-defects-check RECORD=`. A comparison
reads every file of rows in the tree, so taking a run up or adopting one writes them all again.

`check` holds every committed archived-run record that has a comparison to its file, its log
and this tree's lists. `adopt` makes an archived run the tree's report and writes
`data/manifests/named_defects_run.json`; it refuses a run that departed from its commit, a
run whose defect files or script logic are not this tree's, and a tree that already has a
record. It does not change a gate list.
"""

from __future__ import annotations

import argparse
import ast
import datetime
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = "data/manifests"
SCHEMA = "named_defects_harvest_comparison/1"
REPORT_REL = f"{MANIFESTS}/named_defects_report.json"
GATE_CHECK_REL = f"{MANIFESTS}/named_defects_gate_check.json"
LINE_SHIFT_KEY = "line_shift_gates"
RECORD_SUFFIX = "_run.record.json"
COMPARISON_SUFFIX = "_run.comparison.json"
WROTE_LINE = f"wrote {REPORT_REL}"
COUNT_LINE = re.compile(
    r"^(\d+) defects: prior suite (\d+) \((\d+) besides the byte-change gates\), "
    r"new tests (\d+), neither (\[.*\])$",
    flags=re.MULTILINE,
)
NOT_HELD_MARK = "`--resummarise` is run:\n"

# What a test that failed on a comment and is not listed turned out to be, from the rows.
KINDS: dict[str, str] = {
    "gate_of_every_defect_file": (
        "failed on the comment in every defect file and under every defect: a byte-change gate"
    ),
    "gate_of_this_file": (
        "failed on the comment in this file and under every defect of it, and on no comment "
        "elsewhere: a gate of one file"
    ),
    "fails_on_the_comment_alone": (
        "failed on the comment and not under every defect of the file: listed, it is a listed "
        "gate missing from a row; unlisted, the neutral row contradicts the lists"
    ),
}


class Refused(Exception):
    """What the other clone holds is not a finished, unaltered full run of the commit told."""


def _load(name: str, path: Path):  # noqa: ANN202
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def modules(root: Path = ROOT):  # noqa: ANN201
    """The two scripts of the tree at `root`: the run and its record."""
    return (
        _load("_harvest_named_defects", root / "scripts/named_defects.py"),
        _load("_harvest_named_defects_run", root / "scripts/named_defects_run.py"),
    )


def _git(root: Path, *args: str) -> str:
    """Git in a directory, without taking the lock that `status` takes to refresh an index."""
    return subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
    ).stdout


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _utc(stamp: float) -> str:
    moment = datetime.datetime.fromtimestamp(stamp, tz=datetime.UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def script_of_commit(commit: str, root: Path = ROOT):  # noqa: ANN201
    """`scripts/named_defects.py` as the commit has it, loaded from its blob.

    A run is held to the script that made it. The script of the tree that takes the run up may
    list other gates, or lists of another kind, and would then write other totals from the
    same rows. Loading defines the lists and the functions; nothing of the script is run.
    """
    source = _git(root, "show", f"{commit}:scripts/named_defects.py")
    with tempfile.TemporaryDirectory(prefix="cb-harvest-script-") as tmp:
        path = Path(tmp) / "scripts" / "named_defects.py"
        path.parent.mkdir()
        path.write_text(source, encoding="utf-8")
        return _load(f"_harvest_named_defects_of_{commit[:12]}", path)


def tree_lists(nd) -> dict:  # noqa: ANN001
    """The gate lists of a loaded script, in the form a record keeps them. A script that has a
    list of line-shift gates gives it under the key the record uses; one without gives none."""
    lists = {
        "byte_change_gates": list(nd.BYTE_CHANGE_GATES),
        "file_byte_change_gates": {rel: list(v) for rel, v in nd.FILE_BYTE_CHANGE_GATES.items()},
    }
    if hasattr(nd, "LINE_SHIFT_GATES"):
        lists[LINE_SHIFT_KEY] = {rel: list(v) for rel, v in nd.LINE_SHIFT_GATES.items()}
    return lists


def not_counted_for(lists: dict, rel: str, ndr) -> list[str]:  # noqa: ANN001
    """Every listed gate of a file, of whichever kinds the lists hold."""
    return [*ndr.gates_for(lists, rel), *lists.get(LINE_SHIFT_KEY, {}).get(rel, [])]


def defects_that_move_a_line(nd) -> list[str]:  # noqa: ANN001
    """Ids of the defects of a loaded script whose replacement has another number of lines
    than its anchor: the lines below it move, as they do under the comment a full run adds."""
    return [d[0] for d in nd.DEFECTS if d[3].count("\n") != d[4].count("\n")]


def counted(report: dict, lists: dict, files: list[str], nd, ndr) -> dict:  # noqa: ANN001
    """The rows counted with `lists` by the record script of the tree. Where the lists hold
    line-shift gates the record script is told which defects move a line; a record script
    that knows no such list is not handed one."""
    if LINE_SHIFT_KEY in lists:
        return ndr.counted(report, lists, files, defects_that_move_a_line(nd))
    return ndr.counted(report, lists, files)


# --- the process list --------------------------------------------------------------------------


def processes(proc: Path = Path("/proc")) -> list[dict] | None:
    """Every process this user can read: pid, parent, directory, command. None without /proc."""
    if not proc.is_dir():
        return None
    out = []
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text(encoding="utf-8", errors="replace")
            cmdline = (entry / "cmdline").read_bytes().split(b"\0")
            cwd = os.readlink(entry / "cwd")
        except OSError:
            continue
        # The command name is in brackets and may hold spaces; the parent is the second
        # field after the last bracket.
        parent = int(stat.rsplit(")", 1)[1].split()[1])
        out.append(
            {
                "pid": int(entry.name),
                "ppid": parent,
                "cwd": cwd,
                "cmd": [part.decode("utf-8", "replace") for part in cmdline if part],
            }
        )
    return sorted(out, key=lambda p: p["pid"])


def runs_in(clone: Path, listed: list[dict] | None) -> list[dict] | None:
    """Processes whose directory is the clone and whose command names the script: the run, and
    the shell that started it and has yet to append the exit code to the log."""
    if listed is None:
        return None
    here = str(clone.resolve())
    return [
        p
        for p in listed
        if p["cwd"] == here and any("scripts/named_defects.py" in part for part in p["cmd"])
    ]


def planted_in(copy: Path, clone: Path, nd) -> str | None:  # noqa: ANN001
    """Which row a planted copy is: a defect id, a neutral id, `unmodified`, or None."""
    found = []
    for rel in nd.DEFECT_FILES:
        try:
            there = (copy / rel).read_text(encoding="utf-8")
            here = (clone / rel).read_text(encoding="utf-8")
        except OSError:
            return None
        if there == here:
            continue
        if there == here + nd.NEUTRAL_EDIT:
            found.append(nd.neutral_id(rel))
            continue
        ids = [d[0] for d in nd.DEFECTS if d[1] == rel and here.replace(d[3], d[4]) == there]
        found.extend(ids or [f"<an edit to {rel} that is no row of the script>"])
    if not found:
        return "unmodified"
    return found[0] if len(found) == 1 else f"<more than one edit: {found}>"


def copies_being_run(runs: list[dict], listed: list[dict], clone: Path, nd) -> list[dict]:  # noqa: ANN001
    """The planted copies the children of the runs are in, with the row each is."""
    pids = {p["pid"] for p in runs}
    order = ["unmodified", *(nd.neutral_id(rel) for rel in nd.DEFECT_FILES)]
    order += [d[0] for d in nd.DEFECTS]
    seen: dict[str, dict] = {}
    for p in listed:
        if p["ppid"] in pids and p["pid"] not in pids and p["cwd"] not in seen:
            row = planted_in(Path(p["cwd"]), clone, nd)
            seen[p["cwd"]] = {
                "copy": p["cwd"],
                "row": row,
                "position_in_the_order_of_the_script": order.index(row) if row in order else None,
                "suite": "adversarial" if nd.NEW_TESTS in p["cmd"] else "prior",
            }
    return sorted(seen.values(), key=lambda c: c["position_in_the_order_of_the_script"] or 0)


def rows_of_a_full_run(nd) -> int:  # noqa: ANN001
    """How many copies a full run makes: the unmodified one, a comment per defect file, and
    one per defect. Each of the last two kinds is one row of the report."""
    return 1 + len(nd.DEFECT_FILES) + len(nd.DEFECTS)


# --- the log -----------------------------------------------------------------------------------


def log_facts(text: str) -> dict:
    """What the log of a run says, read as text. Nothing here trusts it over the rows."""
    codes = [int(c) for c in re.findall(r"^rc=(\d+)$", text, flags=re.MULTILINE)]
    counts = [
        {
            "n_defects": int(m.group(1)),
            "caught_by_prior_suite": int(m.group(2)),
            "caught_by_prior_suite_besides_byte_change_gates": int(m.group(3)),
            "caught_by_new_tests": int(m.group(4)),
            "caught_by_neither": ast.literal_eval(m.group(5)),
        }
        for m in COUNT_LINE.finditer(text)
    ]
    not_held = None
    if NOT_HELD_MARK in text:
        start = text.index(NOT_HELD_MARK) + len(NOT_HELD_MARK)
        try:
            not_held, _end = json.JSONDecoder().raw_decode(text[start:])
        except json.JSONDecodeError:
            not_held = "<not JSON>"
    after = text.rsplit("\nrc=", 1)[1].splitlines()[1:] if "\nrc=" in text else []
    return {
        "rc_lines": codes,
        "wrote_lines": len(re.findall(rf"^{re.escape(WROTE_LINE)}$", text, flags=re.MULTILINE)),
        "count_lines": counts,
        "not_held_printed": not_held,
        "baseline_failed_line": next(
            (ln for ln in text.splitlines() if ln.startswith("unmodified tree does not pass")),
            None,
        ),
        "lines_after_rc": after,
    }


def log_against_report(facts: dict, report: dict) -> list[str]:
    """Every way the log is not the log of the run that wrote these rows."""
    out = []
    if len(facts["rc_lines"]) != 1:
        return [f"the log has {len(facts['rc_lines'])} lines of the form rc=N; one is needed"]
    code = facts["rc_lines"][0]
    if code not in (0, 3):
        return [f"the log says rc={code}: the script wrote no report, and there is none to take"]
    if facts["wrote_lines"] != 1:
        out.append(f"the log has {facts['wrote_lines']} lines `{WROTE_LINE}`; one is needed")
    if len(facts["count_lines"]) != 1:
        out.append(f"the log has {len(facts['count_lines'])} count lines; one is needed")
    else:
        for key, value in facts["count_lines"][0].items():
            if report.get(key) != value:
                out.append(f"the count line of the log says {key} {value}; the report says {report.get(key)}")  # fmt: skip
    held = report.get("gate_list_held_by_neutral_edits")
    if code == 0 and (held is not True or facts["not_held_printed"] is not None):
        out.append("the log says rc=0 and the report or the log says the lists were not held")
    if code == 3:
        if held is not False:
            out.append("the log says rc=3 and the report says its lists were held")
        if facts["not_held_printed"] != report.get("gate_list_against_neutral_edits"):
            out.append("the unlisted and unobserved tests the log printed are not the report's")
    return out


# --- the clone ---------------------------------------------------------------------------------


def clone_facts(clone: Path) -> dict:
    """What git says of the other clone. Reads; takes no lock; writes nothing."""
    status = [e for e in _git(clone, "status", "--porcelain=v1", "-z", "--untracked-files=all").split("\0") if e]  # fmt: skip
    untracked = [e[3:] for e in status if e.startswith("?? ")]
    return {
        "head": _git(clone, "rev-parse", "HEAD").strip(),
        "tree": _git(clone, "rev-parse", "HEAD^{tree}").strip(),
        "status": status,
        "changed_tracked_files": sorted(e[3:] for e in status if not e.startswith("?? ")),
        # `scripts/named_defects.py` copies every untracked file git does not ignore that is a
        # regular file (a link to a directory is not), so such a file was in every planted tree.
        "untracked_files_the_script_copies": sorted(p for p in untracked if (clone / p).is_file()),
        "untracked_entries_the_script_does_not_copy": sorted(
            p for p in untracked if not (clone / p).is_file()
        ),
    }


def interpreter_of(clone: Path) -> str | None:
    """The version the clone's environment reports, or None when it has no interpreter."""
    python = clone / ".venv" / "bin" / "python"
    if not python.exists():
        return None
    proc = subprocess.run(
        [str(python), "-c", "import platform; print(platform.python_version())"],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    return proc.stdout.strip() or None


def script_of_clone(clone: Path, root: Path = ROOT):  # noqa: ANN201
    """The script of the clone's HEAD, read from the clone's own objects; the tree's script
    when the clone cannot give it. Used to name the row a planted copy is."""
    try:
        return script_of_commit(_git(clone, "rev-parse", "HEAD").strip(), clone), "the clone's HEAD"
    except (subprocess.CalledProcessError, OSError, SyntaxError):
        return modules(root)[0], "this tree, the clone's HEAD could not give one"


def gather(clone: Path, log: Path, pid: int | None, root: Path = ROOT) -> dict:
    """Everything `status` prints and `harvest` decides on, read once."""
    nd, script_from = script_of_clone(clone, root)
    listed = processes()
    runs = runs_in(clone, listed)
    told_pid = None
    if pid is not None and listed is not None:
        told_pid = next((p for p in listed if p["pid"] == pid), None)
    report_path = clone / REPORT_REL
    facts: dict = {
        "clone": str(clone),
        "log": str(log),
        "process_list_readable": listed is not None,
        "runs_with_the_clone_as_directory": runs,
        "pid_told": pid,
        "pid_told_is_alive": None if pid is None or listed is None else told_pid is not None,
        "copies_being_run": copies_being_run(runs or [], listed or [], clone, nd),
        "rows_named_by_the_script_of": script_from,
        "copies_a_full_run_makes": rows_of_a_full_run(nd),
        "git": clone_facts(clone),
        "interpreter": interpreter_of(clone),
        "report_mtime": _utc(report_path.stat().st_mtime) if report_path.is_file() else None,
        "log_exists": log.is_file(),
        "log_bytes": log.stat().st_size if log.is_file() else None,
        "log_mtime": _utc(log.stat().st_mtime) if log.is_file() else None,
    }
    facts["ended"] = facts["process_list_readable"] and not runs and not facts["pid_told_is_alive"]
    return facts


def refusals(
    facts: dict,
    *,
    commit: str,
    tree: str,
    python: str,
    report_bytes: bytes | None,
    log_bytes: bytes | None,
    report_at_commit: bytes | None,
    blobs_of_commit: dict[str, str],
    blobs_of_clone: dict[str, str],
    departures: list[str],
    nd,  # noqa: ANN001
) -> list[str]:
    """Every reason what the clone holds is not taken. Empty when it can be archived."""
    out = []
    if not facts["process_list_readable"]:
        out.append("the process list cannot be read here, so the run cannot be seen to have ended")
    elif not facts["ended"]:
        pids = [p["pid"] for p in facts["runs_with_the_clone_as_directory"] or []]
        if facts["pid_told_is_alive"] and facts["pid_told"] not in pids:
            pids.append(facts["pid_told"])
        out.append(f"the run has not ended: process {pids} is alive; nothing is taken from it")
    git = facts["git"]
    if git["head"] != commit:
        out.append(f"the clone's HEAD is {git['head']}, not the commit told ({commit})")
    if git["tree"] != tree:
        out.append("the tree of the clone's HEAD is not the tree of the commit in this clone")
    other = [p for p in git["changed_tracked_files"] if p != REPORT_REL]
    if other:
        out.append(f"the clone changed tracked files besides the report: {other}")
    copied = git["untracked_files_the_script_copies"]
    if copied and not departures:
        out.append(
            f"untracked files in the clone were copied into every planted tree: {copied}; "
            "the run is of the commit only with each told as a departure"
        )
    differing = sorted(
        p for p in set(blobs_of_commit) | set(blobs_of_clone)
        if blobs_of_commit.get(p) != blobs_of_clone.get(p)
    )  # fmt: skip
    if differing:
        out.append(f"compared files on the clone's disk are not the commit's: {differing}")
    if facts["interpreter"] is None:
        out.append("the clone has no environment whose interpreter can say its version")
    elif facts["interpreter"] != python:
        out.append(f"the clone's interpreter is {facts['interpreter']}, not the version told ({python})")  # fmt: skip
    if log_bytes is None:
        return [*out, "the log is absent"]
    try:
        logged = log_facts(log_bytes.decode("utf-8"))
    except UnicodeDecodeError:
        return [*out, "the log is not UTF-8"]
    if report_bytes is None:
        return [*out, *log_against_report(logged, {})[:1], "the clone holds no report"]
    if REPORT_REL not in git["changed_tracked_files"] or report_bytes == report_at_commit:
        out.append("the report in the clone is the commit's own file: the run wrote none")
    try:
        report = json.loads(report_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [*out, "the report in the clone is not JSON"]
    out.extend(log_against_report(logged, report))
    if nd.render(report).encode("utf-8") != report_bytes:
        out.append("the report is not the bytes the script writes for its content")
    if nd.render(nd.summarise(report.get("defects", []), report.get("neutral_controls"))).encode("utf-8") != report_bytes and not out:  # fmt: skip
        # `nd` is the script of the run commit, and the blob ids above hold the clone's script
        # to it: the totals of the file are then what its own rows give. Said only when
        # nothing else is wrong, since any other difference would also show here.
        out.append("the report is not what the script of the commit writes from these rows")
    if facts["report_mtime"] and facts["log_mtime"] and facts["report_mtime"] > facts["log_mtime"]:
        out.append("the report was written after the log ended: something wrote it after the run")
    return out


# --- the comparison ----------------------------------------------------------------------------


def unlisted_tests(report: dict, lists: dict, ndr, moving: list[str] | None = None) -> dict:  # noqa: ANN001
    """Each test that failed on a comment and is not on `lists`, with what the rows say of it.

    `moving` names the defects that move a line of their file. The comment of a full run is a
    line added at the end, so a test that fails on it and under exactly the defects that move a
    line is what a test of a line number would do; the rows cannot say more than that.
    """
    neutral = {row["file"]: ndr.names_of_tests(row["prior_suite_failing_tests"]) for row in report.get("neutral_controls", [])}  # fmt: skip
    by_file: dict[str, list[dict]] = {}
    for row in report["defects"]:
        by_file.setdefault(row["file"], []).append(row)
    out: dict[str, dict] = {}
    moving = set(moving or [])
    for rel, failed in neutral.items():
        for test in sorted(failed - set(not_counted_for(lists, rel, ndr))):
            under = [r["id"] for r in by_file.get(rel, []) if test in ndr.names_of_tests(r["prior_suite_failing_tests"])]  # fmt: skip
            movers = [r["id"] for r in by_file.get(rel, []) if r["id"] in moving]
            every_defect = len(under) == len(by_file.get(rel, [])) and bool(under)
            elsewhere = sorted(f for f, tests in neutral.items() if f != rel and test in tests)
            everywhere = every_defect and len(elsewhere) == len(neutral) - 1
            kind = (
                "fails_on_the_comment_alone"
                if not every_defect
                else "gate_of_every_defect_file"
                if everywhere
                else "gate_of_this_file"
            )
            out.setdefault(rel, {})[test] = {
                "kind": kind,
                "fails_under_defects_of_the_file": under,
                "defects_of_the_file": len(by_file.get(rel, [])),
                "defects_of_the_file_that_move_a_line": movers,
                "fails_under_exactly_the_defects_that_move_a_line": bool(movers)
                and sorted(under) == sorted(movers),
                "fails_on_the_comment_in_other_files": elsewhere,
            }
    return out


def lists_the_neutral_rows_give(report: dict, ndr) -> dict:  # noqa: ANN001
    """The pair of lists that is exactly what failed on the comments: a test that failed in
    every defect file is a gate of all, any other is a gate of the files it failed in."""
    neutral = {row["file"]: ndr.names_of_tests(row["prior_suite_failing_tests"]) for row in report.get("neutral_controls", [])}  # fmt: skip
    everywhere = set.intersection(*neutral.values()) if neutral else set()
    return {
        "byte_change_gates": sorted(everywhere),
        "file_byte_change_gates": {
            rel: sorted(tests - everywhere) for rel, tests in neutral.items() if tests - everywhere
        },
    }


def rows_against(report: dict, other: dict, lists: dict, ndr) -> dict:  # noqa: ANN001
    """Defect by defect: where two files of rows differ, the gates of `lists` left out."""
    theirs = {r["id"]: r for r in other["defects"]}
    out: dict[str, dict] = {}
    for row in report["defects"]:
        if row["id"] not in theirs:
            out[row["id"]] = {"not_in_the_other_file": True}
            continue
        gates = set(not_counted_for(lists, row["file"], ndr))
        mine = ndr.names_of_tests(row["prior_suite_failing_tests"]) - gates
        them = ndr.names_of_tests(theirs[row["id"]]["prior_suite_failing_tests"]) - gates
        new_mine = ndr.names_of_tests(row["new_failing_tests"])
        new_them = ndr.names_of_tests(theirs[row["id"]]["new_failing_tests"])
        diff = {
            "prior_tests_besides_gates_only_here": sorted(mine - them),
            "prior_tests_besides_gates_only_there": sorted(them - mine),
            "adversarial_tests_only_here": sorted(new_mine - new_them),
            "adversarial_tests_only_there": sorted(new_them - new_mine),
        }
        if any(diff.values()):
            out[row["id"]] = {
                **diff,
                "caught_besides_gates_here": bool(mine),
                "caught_besides_gates_there": bool(them),
            }
    return {
        "defects_only_in_the_other_file": sorted(set(theirs) - {r["id"] for r in report["defects"]}),
        "defects_that_differ": out,
        "defects_whose_verdict_besides_gates_differs": sorted(
            i for i, d in out.items()
            if d.get("caught_besides_gates_here") != d.get("caught_besides_gates_there")
        ),
    }  # fmt: skip


def comparison(record: dict, root: Path = ROOT) -> dict:
    """An archived run against this tree's lists and the other rows the tree holds."""
    nd, ndr = modules(root)
    report = json.loads((root / record["file"]).read_text(encoding="utf-8"))
    files = record["defect_files"]
    now = tree_lists(nd)
    observed = lists_the_neutral_rows_give(report, ndr)
    with_now = counted(report, now, files, nd, ndr)
    with_observed = counted(report, observed, files, nd, ndr)
    why_not = []
    if not with_now["gate_list_held_by_neutral_edits"]:
        why_not.append("the lists of this tree are not what failed on the neutral edits of the run")
    if with_now["listed_gates_missing_from_a_row_of_their_file"]:
        why_not.append("a gate this tree lists did not fail under a defect of its file")
    if record["departures_from_the_commit"]:
        why_not.append("the run departed from the commit it names")
    others = {}
    for path in sorted((root / MANIFESTS).glob("named_defects_*.json")):
        rel = str(path.relative_to(root))
        if rel == record["file"] or rel.endswith((RECORD_SUFFIX, COMPARISON_SUFFIX)):
            continue
        other = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(other.get("defects"), list) and other["defects"]:
            others[rel] = {
                "only_by_gates_as_that_file_says": other.get("caught_by_prior_suite_only_by_byte_change_gates"),
                "has_neutral_rows": bool(other.get("neutral_controls")),
                **rows_against(report, other, now, ndr),
            }  # fmt: skip
    gate_check = None
    if (root / GATE_CHECK_REL).is_file():
        focused = json.loads((root / GATE_CHECK_REL).read_text(encoding="utf-8"))
        neutral = {row["file"]: ndr.names_of_tests(row["prior_suite_failing_tests"]) for row in report["neutral_controls"]}  # fmt: skip
        gate_check = {
            "file": GATE_CHECK_REL,
            "listed_gates_the_focused_check_saw_fail_and_the_run_did_not": {
                rel: sorted(set(seen["listed_gates_that_failed"]) - neutral.get(rel, set()))
                for rel, seen in focused["files"].items()
                if set(seen["listed_gates_that_failed"]) - neutral.get(rel, set())
            },
            "listed_gates_the_run_saw_fail_and_the_focused_check_did_not": {
                rel: sorted((neutral.get(rel, set()) & set(ndr.gates_for(now, rel))) - set(seen["listed_gates_that_failed"]))
                for rel, seen in focused["files"].items()
                if (neutral.get(rel, set()) & set(ndr.gates_for(now, rel))) - set(seen["listed_gates_that_failed"])
            },
        }  # fmt: skip
    return {
        "schema": SCHEMA,
        "what": (
            "the rows of one archived named-defect run read against the gate lists of this "
            "tree and the other rows the tree holds; no test run, no blob id compared"
        ),
        "does_not_say": (
            "whether this tree is still the tree of the run: `make named-defects-check "
            "RECORD=` names the files that differ from the run commit"
        ),
        "record": None,
        "file": record["file"],
        "run_commit": record["run_on"]["commit"],
        "run_exit_code": record["exit_code"],
        "departures_from_the_commit": record["departures_from_the_commit"],
        "n_defects": len(report["defects"]),
        "caught_by_prior_suite": sum(r["prior_suite_fails"] for r in report["defects"]),
        "caught_by_new_tests": sum(r["new_tests_fail"] for r in report["defects"]),
        "gate_lists_of_the_run": record["gate_lists_of_the_run"],
        "gate_lists_of_this_tree": now,
        "gate_lists_changed_since_the_run": ndr.list_changes(record["gate_lists_of_the_run"], now),
        "with_the_lists_of_the_run": record["with_the_lists_of_the_run"],
        "with_the_lists_of_this_tree": with_now,
        "kinds": KINDS,
        "failed_on_a_comment_and_not_listed_in_this_tree": unlisted_tests(report, now, ndr, defects_that_move_a_line(nd)),
        "lists_that_are_exactly_what_failed_on_the_comments": observed,
        "with_those_lists": with_observed,
        "caught_only_by_gates": {
            "with_the_lists_of_the_run": record["with_the_lists_of_the_run"]["caught_by_prior_suite_only_by_byte_change_gates"],
            "with_the_lists_of_this_tree": with_now["caught_by_prior_suite_only_by_byte_change_gates"],
            "with_the_lists_that_are_what_failed_on_the_comments": with_observed["caught_by_prior_suite_only_by_byte_change_gates"],
        },
        "count_besides_gates_supported_on_the_run_commit_with_the_lists_of_this_tree": not why_not,
        "unsupported_because": why_not,
        "against_the_other_rows_in_the_tree": others,
        "against_the_focused_gate_check": gate_check,
    }  # fmt: skip


def comparison_path(record_path: Path) -> Path:
    name = record_path.name
    if not name.endswith(RECORD_SUFFIX):
        raise Refused(f"{name} is not named as the record of an archived run (*{RECORD_SUFFIX})")
    return record_path.with_name(name[: -len(RECORD_SUFFIX)] + COMPARISON_SUFFIX)


def rewrite_comparisons(root: Path = ROOT) -> list[str]:
    """Write again every comparison the tree holds. Each reads the other files of rows in the
    tree, so a run taken up or a report adopted leaves the others behind until this is done."""
    done = []
    for record_path in sorted((root / MANIFESTS).glob(f"named_defects_*{RECORD_SUFFIX}")):
        out = comparison_path(record_path)
        if out.is_file():
            out.write_text(comparison_text(record_path, root), encoding="utf-8")
            done.append(str(out.relative_to(root)))
    return done


def render(payload: dict) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def comparison_text(record_path: Path, root: Path = ROOT) -> str:
    record = json.loads(record_path.read_text(encoding="utf-8"))
    if record.get("role") != "archived_run":
        raise Refused("only an archived run is compared; the tree's report is the tree's own")
    payload = comparison(record, root)
    payload["record"] = str(record_path.relative_to(root))
    return render(payload)


# --- the commands ------------------------------------------------------------------------------


def status(args: argparse.Namespace) -> int:
    clone, log = Path(args.clone).resolve(), Path(args.log).resolve()
    facts = gather(clone, log, args.pid)
    if facts["log_exists"]:
        facts["log_says"] = log_facts(log.read_text(encoding="utf-8", errors="replace"))
    sys.stdout.write(render(facts))
    return 0 if facts["ended"] else 1


def harvest(args: argparse.Namespace, root: Path = ROOT) -> int:
    _nd, ndr = modules(root)
    clone, log = Path(args.clone).resolve(), Path(args.log).resolve()
    commit = _git(root, "rev-parse", "--verify", f"{args.commit}^{{commit}}").strip()
    # The report is held to the script that wrote it, which is the commit's, not this tree's.
    nd = script_of_commit(commit, root)
    facts = gather(clone, log, args.pid, root)
    report_path = clone / REPORT_REL
    report_bytes = report_path.read_bytes() if report_path.is_file() else None
    log_bytes = log.read_bytes() if log.is_file() else None
    at_commit = subprocess.run(
        ["git", "show", f"{commit}:{REPORT_REL}"], cwd=root, capture_output=True
    )
    why = refusals(
        facts,
        commit=commit,
        tree=_git(root, "rev-parse", f"{commit}^{{tree}}").strip(),
        python=args.python,
        report_bytes=report_bytes,
        log_bytes=log_bytes,
        report_at_commit=at_commit.stdout if at_commit.returncode == 0 else None,
        blobs_of_commit=ndr.blobs_of_commit(commit, root=root),
        blobs_of_clone=ndr.blobs_of_tree(clone),
        departures=args.departure,
        nd=nd,
    )
    stem = f"{MANIFESTS}/named_defects_{commit[:7]}_{args.label}_run"
    dest = {"report": root / f"{stem}.json", "log": root / f"{stem}.log"}
    record_path = root / f"{stem}.record.json"
    if not why:
        assert report_bytes is not None and log_bytes is not None
        for path, data in ((dest["report"], report_bytes), (dest["log"], log_bytes)):
            if path.exists() and path.read_bytes() != data:
                why.append(f"{path.relative_to(root)} exists with other bytes; it is not overwritten")  # fmt: skip
    if not why:
        observed = {
            "who": args.who,
            "where": f"{clone} (log {log})",
            "taken_up_by": "scripts/named_defects_harvest.py harvest, which refused nothing",
            "seen_when_taken_up": {
                "process_of_the_script_with_the_clone_as_directory": "none",
                "pid_told": args.pid,
                "head_of_the_clone": facts["git"]["head"],
                "status_of_the_clone": facts["git"]["status"],
                "untracked_entries_the_script_does_not_copy": facts["git"]["untracked_entries_the_script_does_not_copy"],
                "interpreter_of_the_clone": facts["interpreter"],
                "report_written": facts["report_mtime"],
                "log_ended": facts["log_mtime"],
                "lines_of_the_log_after_rc": log_facts(log_bytes.decode("utf-8"))["lines_after_rc"],
                "sha256_of_the_report_in_the_clone": _sha256(report_bytes),
                "sha256_of_the_log_beside_the_clone": _sha256(log_bytes),
            },
            "not_seen": [
                "the run itself: the worker count is told, and what the clone held while the "
                "run was going is known only from what it holds now",
                "what else ran on the machine",
            ],
        }  # fmt: skip
        try:
            record = ndr.build(
                report=json.loads(report_bytes.decode("utf-8")),
                report_rel=f"{stem}.json",
                report_bytes=report_bytes,
                role="archived_run",
                commit=commit,
                tree=_git(root, "rev-parse", f"{commit}^{{tree}}").strip(),
                script_blob=_git(root, "rev-parse", f"{commit}:{ndr.SCRIPT}").strip(),
                script_source=_git(root, "show", f"{commit}:{ndr.SCRIPT}"),
                blobs=ndr.blobs_of_commit(commit, root=root),
                workers=args.workers,
                exit_code=log_facts(log_bytes.decode("utf-8"))["rc_lines"][0],
                python=args.python,
                log_rel=f"{stem}.log",
                log_bytes=log_bytes,
                departures=args.departure,
                observed=observed,
            )
        except ndr.Refused as exc:
            why.append(f"not a full run: {exc}")
    if why:
        print("refused; nothing written:", file=sys.stderr)
        for line in why:
            print(f"  {line}", file=sys.stderr)
        return 4
    print(f"nothing refused: exit code {record['exit_code']} ({record['exit_code_means']})")
    if args.dry_run:
        print(f"dry run; would write {stem}.json, .log, .record.json and .comparison.json")
        return 0
    dest["report"].write_bytes(report_bytes)
    dest["log"].write_bytes(log_bytes)
    record_path.write_text(render(record), encoding="utf-8")
    wrong = ndr.problems(record, root)
    if wrong:
        print(f"written, and the record is not what its inputs give: {wrong}", file=sys.stderr)
        return 4
    comparison_path(record_path).write_text(comparison_text(record_path, root), encoding="utf-8")
    for path in (dest["report"], dest["log"], record_path):
        print(f"wrote {path.relative_to(root)}")
    for rel in rewrite_comparisons(root):
        print(f"wrote {rel}")
    print(
        "an archived run: the tree's report is unchanged. Next: "
        f"`make named-defects-check RECORD={stem}.record.json`, then read {stem}.comparison.json"
    )
    return 0


def compare(args: argparse.Namespace, root: Path = ROOT) -> int:
    if not args.record:
        if args.check:
            return check(args, root)
        for rel in rewrite_comparisons(root):
            print(f"wrote {rel}")
        return 0
    record_path = (root / args.record).resolve()
    try:
        text, out = comparison_text(record_path, root), comparison_path(record_path)
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 4
    if args.check:
        if not out.is_file() or out.read_text(encoding="utf-8") != text:
            print(f"{out.relative_to(root)} is not what the tree gives; run compare without --check")  # fmt: skip
            return 1
        print(f"{out.relative_to(root)} is what the tree gives")
        return 0
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out.relative_to(root)}")
    return 0


def held(root: Path = ROOT) -> dict[str, list[str]]:
    """Each archived-run record that has a comparison, with what is wrong with either."""
    _nd, ndr = modules(root)
    out: dict[str, list[str]] = {}
    for record_path in sorted((root / MANIFESTS).glob(f"named_defects_*{RECORD_SUFFIX}")):
        if not comparison_path(record_path).is_file():
            continue
        rel = str(record_path.relative_to(root))
        record = json.loads(record_path.read_text(encoding="utf-8"))
        wrong = list(ndr.problems(record, root))
        if record.get("role") != "archived_run":
            wrong.append("a record beside a comparison is of an archived run")
        elif not wrong and comparison_path(record_path).read_text(encoding="utf-8") != comparison_text(record_path, root):  # fmt: skip
            wrong.append("the comparison is not what the file and this tree's lists give")
        out[rel] = wrong
    return out


def check(_args: argparse.Namespace, root: Path = ROOT) -> int:
    result = held(root)
    for rel, wrong in result.items():
        print(f"{rel}: {'held' if not wrong else 'NOT held'}")
        for line in wrong:
            print(f"  {line}")
    if not result:
        print("no archived run with a comparison is in the tree")
    return 1 if any(result.values()) else 0


def adopt(args: argparse.Namespace, root: Path = ROOT) -> int:
    nd, ndr = modules(root)
    record_path = (root / args.record).resolve()
    record = json.loads(record_path.read_text(encoding="utf-8"))
    why = list(ndr.problems(record, root))
    if record.get("role") != "archived_run":
        why.append("only an archived run is adopted")
    if record.get("departures_from_the_commit"):
        why.append("the run departed from its commit; it stays archived evidence")
    if record.get("file_is_as_the_run_wrote_it") is not True:
        why.append("the archived file is not as the run wrote it")
    run_path = root / ndr.RUN.relative_to(ndr.ROOT)
    if run_path.exists():
        why.append(f"{run_path.relative_to(root)} exists: the tree's report already has a record")
    if not why:
        logic = ndr.script_facts((root / ndr.SCRIPT).read_text(encoding="utf-8"))["logic_sha256"]
        diff = ndr.differences(
            record["compared_file_blobs"],
            ndr.blobs_of_tree(root),
            record["defect_files"],
            logic == record["run_on"]["script_logic_sha256"],
        )
        if diff["defect_files_or_script"]:
            why.append(
                "the rows are not of this tree: these differ from the run commit: "
                f"{diff['defect_files_or_script']}"
            )
    if why:
        print("refused; nothing written:", file=sys.stderr)
        for line in why:
            print(f"  {line}", file=sys.stderr)
        return 4
    archived = json.loads((root / record["file"]).read_text(encoding="utf-8"))
    # The rows are the run's; the totals are counted with the lists this tree has now, which
    # is what `--resummarise` would write. With unchanged lists these are the archived bytes.
    text = nd.render(nd.summarise(archived["defects"], archived["neutral_controls"]))
    same = text.encode("utf-8") == (root / record["file"]).read_bytes()
    commit = record["run_on"]["commit"]
    try:
        payload = ndr.build(
            report=json.loads(text),
            report_rel=REPORT_REL,
            report_bytes=text.encode("utf-8"),
            role="report",
            commit=commit,
            tree=record["run_on"]["tree"],
            script_blob=record["run_on"]["script_blob"],
            script_source=_git(root, "show", f"{commit}:{ndr.SCRIPT}"),
            blobs=ndr.blobs_of_commit(commit, root=root),
            workers=record["workers"],
            exit_code=record["exit_code"],
            python=record["python"],
            log_rel=record["log"]["path"] if record["log"] else None,
            log_bytes=(root / record["log"]["path"]).read_bytes() if record["log"] else None,
            departures=[],
            observed={
                "adopted_from": str(record_path.relative_to(root)),
                "sha256_of_the_archived_file": record["file_sha256"],
                "report_is_the_archived_bytes": same,
                "notes_of_the_archived_run": record["observed"],
            },
        )
    except ndr.Refused as exc:
        print(f"refused; nothing written: {exc}", file=sys.stderr)
        return 4
    print(
        f"the rows of {commit[:7]} (exit code {record['exit_code']}) "
        + ("as the run wrote them" if same else "with totals recounted by this tree's lists")
    )
    if args.dry_run:
        print(f"dry run; would write {REPORT_REL} and {run_path.relative_to(root)}")
        return 0
    (root / REPORT_REL).write_text(text, encoding="utf-8")
    run_path.write_text(render(payload), encoding="utf-8")
    print(f"wrote {REPORT_REL}\nwrote {run_path.relative_to(root)}")
    for rel in rewrite_comparisons(root):
        print(f"wrote {rel}")
    print("Next: `make named-defects-check`; it says what this tree is against the run.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    for name in ("status", "harvest"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--clone", required=True, help="the clone the run was started in")
        cmd.add_argument("--log", required=True, help="the file the starting shell wrote")
        cmd.add_argument("--pid", type=int, default=None, help="the process of the run, if known")
        if name == "harvest":
            cmd.add_argument("--commit", required=True)
            cmd.add_argument("--workers", type=int, required=True)
            cmd.add_argument("--python", required=True)
            cmd.add_argument("--label", default="verifier", help="who made the run, in the name")
            cmd.add_argument("--who", default="", help="one sentence: who started it, who took it")
            cmd.add_argument("--departure", action="append", default=[])
            cmd.add_argument("--dry-run", action="store_true")
    cmp_ = sub.add_parser("compare")
    cmp_.add_argument("--record", default="", help="default: every comparison in the tree")
    cmp_.add_argument("--check", action="store_true")
    sub.add_parser("check")
    adp = sub.add_parser("adopt")
    adp.add_argument("--record", required=True)
    adp.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    return {"status": status, "harvest": harvest, "compare": compare, "check": check, "adopt": adopt}[args.mode](args)  # fmt: skip


if __name__ == "__main__":
    sys.exit(main())
