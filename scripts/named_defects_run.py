"""Say which commit the rows of a named-defect run are of, what its exit code meant, and
whether this tree is still that tree.

`scripts/named_defects.py` writes `data/manifests/named_defects_report.json` and records
nothing about the tree it ran on. This script keeps that in a record beside the file and never
edits the file (DECISIONS.md D112; the rules below are D123, docs/NAMED_DEFECTS_RERUN.md
"The run record").

    PYTHONPATH=src python scripts/named_defects_run.py record --commit SHA --workers 2 \
        --exit-code 0 --python 3.12.16 [--log run.log] [--notes notes.json]
    PYTHONPATH=src python scripts/named_defects_run.py record --report ARCHIVED.json \
        --out ARCHIVED.record.json --commit SHA ...
    PYTHONPATH=src python scripts/named_defects_run.py check [--record PATH] [--json]

`record` runs no test. Everything in a record but six told fields (the commit, the worker
count, the exit code, the interpreter, the departures, the notes) is computed from the rows,
from the named commit and from the log, so `problems` can compute it again and compare.

A record is of one of two things. The tree's report (`role: report`) is the file the tree
states its count from. An archived run (`role: archived_run`) is a file some run wrote, kept
as it was written; it is evidence about its commit and is never the tree's count.

What `record` refuses, because the rows would not be a full run or the exit code would not be
theirs: an exit code other than 0 or 3 (1 and 2 write no report); a defect file of the script
at the run commit with no neutral row; defect rows that are not the defects of that script, in
order; a row that says the unmodified copy failed; an exit code that is not the one the rows
give with the gate lists the script had at the run commit; a log whose `rc=` line says another
code; a departure from the commit on the tree's report.

`check` exits 0 when the rows are of this tree and its lists are held, 1 when the tree is not
the tree of the run (a full run is owed, or new tests are unshown), 2 when no record exists,
3 when the tree is the tree of the run and the lists are not held, 4 when the record is not
what its inputs give. `make` prints 2 for any of these; the line `exit N:` names the code.
Scripts other than the one named, data and documents are not compared.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "data" / "manifests" / "named_defects_run.json"
SCHEMA = "named_defects_run/2"
SCRIPT = "scripts/named_defects.py"
COMPARED = ("src/contabench", "tests", SCRIPT)
NOT_COMPARED = (
    "scripts other than scripts/named_defects.py, data files and documents that tests read; "
    "the environment the run was made in beyond the Python version it was told"
)
GATE_LIST_NAMES = ("BYTE_CHANGE_GATES", "FILE_BYTE_CHANGE_GATES", "LINE_SHIFT_GATES")
# The list D140 added. A script or a file older than it has none, and its lists are written
# without the key, so a record made before D140 is still what its inputs give.
LINE_SHIFT_KEY = "line_shift_gates"

# What `scripts/named_defects.py` returns from a full run. Only 0 and 3 leave a report.
EXIT_CODES: dict[int, str] = {
    0: (
        "report written; the tests that failed on the neutral edits are the gates the script listed"
    ),
    1: "the unmodified copy failed a suite; nothing written",
    2: "an anchor did not occur exactly once, or an id was unknown; nothing written",
    3: (
        "report written; the tests that failed on the neutral edits are not the gates the "
        "script listed, so the totals as the run wrote them are not supportable"
    ),
}
RECORDABLE_EXIT_CODES = (0, 3)

ROLES: dict[str, str] = {
    "report": "the file the tree states its named-defect count from",
    "archived_run": (
        "a file a run wrote, kept as written; evidence about its commit, not the tree's count"
    ),
}

# What `check` says of a tree, with its exit code. Ordered: the first that applies is the state.
STATES: dict[str, tuple[int, str]] = {
    "no_record": (2, "no full run is recorded"),
    "record_inconsistent": (4, "the record is not what its rows, commit and log give"),
    "rows_not_the_recorded_rows": (1, "the rows of the file are not the rows recorded"),
    "rows_not_of_this_tree": (
        1,
        "a defect file, or the script outside its gate lists, differs from the run commit; "
        "a full run is owed",
    ),
    "gate_lists_unshown_on_this_tree": (
        1,
        "a test file or another source file differs from the run commit; no neutral row "
        "shows which of the tests of this tree fail on a comment",
    ),
    "lists_not_held": (
        3,
        "the tree is the tree of the run and the count besides the gates is not supported",
    ),
    "current": (0, "the rows are of this tree and its gate lists are held by the neutral rows"),
}


class Refused(Exception):
    """The inputs are not a full run, or the told exit code is not theirs."""


def _named_defects():
    spec = importlib.util.spec_from_file_location("_run_named_defects", ROOT / SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(*args: str, root: Path = ROOT) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True
    ).stdout


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rows_sha256(report: dict) -> str:
    """SHA-256 of the rows alone, so recomputed totals do not move it."""
    rows = {"defects": report["defects"], "neutral_controls": report.get("neutral_controls", [])}
    text = json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- the script at a commit, read as text ------------------------------------------------------


def _module_constants(tree: ast.Module) -> dict[str, object]:
    """Module-level names bound to a string, so `LEAK` in a list can be read without a run."""
    names: dict[str, object] = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        elif isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        else:
            continue
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            for target in targets:
                if isinstance(target, ast.Name):
                    names[target.id] = value.value
    return names


def _assigned(tree: ast.Module, name: str) -> ast.expr | None:
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id == name:
                return node.value
        elif isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
                return node.value
    return None


def _literal(tree: ast.Module, name: str) -> object:
    """The value of a module-level literal that may name string constants. Nothing is called."""
    node = _assigned(tree, name)
    if node is None:
        raise Refused(f"the script has no {name}")
    for sub in ast.walk(node):
        if isinstance(sub, (ast.Call, ast.Attribute, ast.Lambda, ast.Subscript, ast.Await)):
            raise Refused(f"{name} of the script is not a literal")
    code = compile(ast.Expression(body=node), "<named_defects.py>", "eval")
    return eval(code, {"__builtins__": {}}, _module_constants(tree))  # noqa: S307


def _canonical(node: object) -> object:
    """A syntax tree as nested lists that do not depend on the interpreter that parsed it.

    `ast.dump` writes a field that is None or an empty list on some interpreters and leaves it
    out on others, and later interpreters add optional fields; a hash of its text is therefore
    of the interpreter as much as of the script (D136). Here a field that is None, an empty
    list or a bare zero (a flag such as `level` or `is_async` not set) is left out
    everywhere, positions are not read, and a constant is its type and its `repr`.
    """
    if isinstance(node, ast.Constant):
        return ["Constant", type(node.value).__name__, repr(node.value)]
    if isinstance(node, ast.AST):
        fields = []
        for name in node._fields:
            value = getattr(node, name, None)
            if value is None or value == [] or (isinstance(value, int) and value == 0):
                continue
            fields.append([name, _canonical(value)])
        return [type(node).__name__, fields]
    if isinstance(node, list):
        return [_canonical(item) for item in node]
    return [type(node).__name__, repr(node)]


def script_facts(source: str) -> dict:
    """The gate lists, the defects and a hash of everything else, of one text of the script.

    `logic_sha256` is of the syntax tree with the gate lists taken out: a change to a list
    or to a comment does not move it, any other change does. The rows of a run depend on the
    rest of the script (which defects, which edit, which tests are run) and not on the lists,
    which only say how the rows are counted.
    """
    tree = ast.parse(source)
    defects = _literal(tree, "DEFECTS")
    assert isinstance(defects, tuple)
    file_gates = _literal(tree, "FILE_BYTE_CHANGE_GATES")
    assert isinstance(file_gates, dict)
    kept = [
        node
        for node in tree.body
        if not any(_assigned(ast.Module(body=[node], type_ignores=[]), n) for n in GATE_LIST_NAMES)
    ]
    dump = json.dumps(_canonical(ast.Module(body=kept, type_ignores=[])), separators=(",", ":"))
    gate_lists: dict[str, object] = {
        "byte_change_gates": list(_literal(tree, "BYTE_CHANGE_GATES")),  # type: ignore[call-overload]
        "file_byte_change_gates": {rel: list(v) for rel, v in file_gates.items()},
    }
    if _assigned(tree, "LINE_SHIFT_GATES") is not None:
        shift_gates = _literal(tree, "LINE_SHIFT_GATES")
        assert isinstance(shift_gates, dict)
        gate_lists[LINE_SHIFT_KEY] = {rel: list(v) for rel, v in shift_gates.items()}
    return {
        "gate_lists": gate_lists,
        "defect_ids": [d[0] for d in defects],
        "defects_that_shift_lines": [d[0] for d in defects if d[3].count("\n") != d[4].count("\n")],
        "defect_files": list(dict.fromkeys(d[1] for d in defects)),
        "logic_sha256": _sha256(dump.encode("utf-8")),
    }


# --- the rows, counted with a pair of gate lists -----------------------------------------------


def names_of_tests(listed: list[str]) -> set[str]:
    return {name.split("[", 1)[0] for name in listed}


def gates_for(lists: dict, rel: str) -> list[str]:
    return [*lists["byte_change_gates"], *lists["file_byte_change_gates"].get(rel, [])]


def line_shift_gates_for(lists: dict, rel: str) -> list[str]:
    return list(lists.get(LINE_SHIFT_KEY, {}).get(rel, []))


def not_counted_for(lists: dict, rel: str) -> list[str]:
    return [*gates_for(lists, rel), *line_shift_gates_for(lists, rel)]


def lists_of_file(report: dict) -> dict:
    """The gate lists a file of rows is counted with, as the file states them."""
    lists: dict[str, object] = {
        "byte_change_gates": list(report["byte_change_gates"]),
        "file_byte_change_gates": {
            rel: list(v) for rel, v in report.get("file_byte_change_gates", {}).items()
        },
    }
    if LINE_SHIFT_KEY in report:
        lists[LINE_SHIFT_KEY] = {rel: list(v) for rel, v in report[LINE_SHIFT_KEY].items()}
    return lists


def counted(
    report: dict, lists: dict, defect_files: list[str], shifting: list[str] | None = None
) -> dict:
    """What the rows give with these lists: the same arithmetic as the script's `summarise`.

    `shifting` names the defects that move a line of their file; a line-shift gate is owed by
    their rows and by the neutral rows, and is taken out of the count of every row of its file.
    """
    shifting = list(shifting or [])
    neutral = {row["file"]: row for row in report.get("neutral_controls", [])}
    not_listed: dict[str, list[str]] = {}
    not_observed: dict[str, list[str]] = {}
    for rel, row in neutral.items():
        observed, listed = (
            names_of_tests(row["prior_suite_failing_tests"]),
            set(not_counted_for(lists, rel)),
        )
        if observed - listed:
            not_listed[rel] = sorted(observed - listed)
        if listed - observed:
            not_observed[rel] = sorted(listed - observed)
    against = {
        "files_without_a_neutral_row": [rel for rel in defect_files if rel not in neutral],
        "fail_on_a_neutral_edit_and_are_not_listed": not_listed,
        "listed_and_do_not_fail_on_a_neutral_edit": not_observed,
        "new_tests_that_fail_on_a_neutral_edit": {
            rel: sorted(names_of_tests(row["new_failing_tests"]))
            for rel, row in neutral.items()
            if row["new_failing_tests"]
        },
    }
    rows = report["defects"]
    besides = [
        r["id"]
        for r in rows
        if names_of_tests(r["prior_suite_failing_tests"]) - set(not_counted_for(lists, r["file"]))
    ]
    return {
        "gate_list_against_neutral_edits": against,
        "gate_list_held_by_neutral_edits": not any(against.values()),
        "caught_by_prior_suite_only_by_byte_change_gates": [
            r["id"] for r in rows if r["prior_suite_fails"] and r["id"] not in besides
        ],
        "caught_by_neither": [
            r["id"] for r in rows if not (r["prior_suite_fails"] or r["new_tests_fail"])
        ],
        "listed_gates_missing_from_a_row_of_their_file": sorted(
            {
                gate
                for r in rows
                for gate in (
                    not_counted_for(lists, r["file"])
                    if r["id"] in shifting
                    else gates_for(lists, r["file"])
                )
                if gate not in names_of_tests(r["prior_suite_failing_tests"])
            }
        ),
    }


def list_changes(before: dict, after: dict) -> dict:
    """Gates in one pair of lists and not in the other; `*` is the list of every file."""

    def flat(lists: dict) -> dict[str, set[str]]:
        out = {"*": set(lists["byte_change_gates"])}
        out.update({rel: set(v) for rel, v in lists["file_byte_change_gates"].items()})
        out.update(
            {f"line shift: {rel}": set(v) for rel, v in lists.get(LINE_SHIFT_KEY, {}).items()}
        )
        return out

    a, b = flat(before), flat(after)
    keys = sorted(set(a) | set(b))
    return {
        "added": {k: sorted(b.get(k, set()) - a.get(k, set())) for k in keys if b.get(k, set()) - a.get(k, set())},
        "removed": {k: sorted(a.get(k, set()) - b.get(k, set())) for k in keys if a.get(k, set()) - b.get(k, set())},
    }  # fmt: skip


def exit_code_of_log(text: str) -> int:
    """The code of the one `rc=N` line the starting shell appended after the run."""
    found = re.findall(r"^rc=(\d+)$", text, flags=re.MULTILINE)
    if len(found) != 1:
        raise Refused(f"the log has {len(found)} lines of the form rc=N; one is needed")
    return int(found[0])


def unsupported_because(record: dict) -> list[str]:
    """Why the count besides the gates is not supported on the run commit; empty when it is."""
    now = record["with_the_lists_of_the_file"]
    why = []
    if not now["gate_list_held_by_neutral_edits"]:
        why.append("the lists the file is counted with are not what failed on the neutral edits")
    if now["listed_gates_missing_from_a_row_of_their_file"]:
        why.append("a listed gate did not fail under a defect of its file")
    if record["departures_from_the_commit"]:
        why.append("the run departed from the commit it names")
    if record["file_is_as_the_run_wrote_it"] is False and record["role"] == "archived_run":
        why.append("an archived run is kept as written and this one was not")
    return why


# --- the record --------------------------------------------------------------------------------


def build(
    *,
    report: dict,
    report_rel: str,
    report_bytes: bytes,
    role: str,
    commit: str,
    tree: str,
    script_blob: str,
    script_source: str,
    blobs: dict[str, str],
    workers: int,
    exit_code: int,
    python: str,
    log_rel: str | None = None,
    log_bytes: bytes | None = None,
    departures: list[str] | None = None,
    observed: dict | None = None,
) -> dict:
    """The record of one run. Raises `Refused` when the inputs are not a full run."""
    if role not in ROLES:
        raise Refused(f"unknown role {role}")
    if exit_code not in RECORDABLE_EXIT_CODES:
        meaning = EXIT_CODES.get(exit_code, "not a code of the script")
        raise Refused(f"exit code {exit_code} ({meaning}): there is no report to record")
    departures = list(departures or [])
    if departures and role == "report":
        raise Refused(
            "a run that departed from its commit is archived evidence, not the tree's report"
        )
    facts = script_facts(script_source)
    file_lists = lists_of_file(report)
    defect_files = facts["defect_files"]
    shifting = facts["defects_that_shift_lines"]
    at_run = counted(report, facts["gate_lists"], defect_files, shifting)
    in_file = counted(report, file_lists, defect_files, shifting)
    missing = at_run["gate_list_against_neutral_edits"]["files_without_a_neutral_row"]
    if missing:
        raise Refused(f"not a full run: no neutral row for {missing}")
    if [r["id"] for r in report["defects"]] != facts["defect_ids"]:
        raise Refused("not a full run: the defect rows are not the defects of the script, in order")
    if report.get("unmodified_tree_passes_both") is not True:
        raise Refused("the file does not say the unmodified copy passed both suites")
    of_rows = 0 if at_run["gate_list_held_by_neutral_edits"] else 3
    if exit_code != of_rows:
        raise Refused(
            f"exit code {exit_code} is not the code these rows give with the gate lists of the "
            f"script at {commit[:7]} ({of_rows})"
        )
    log = None
    if log_bytes is not None:
        if exit_code_of_log(log_bytes.decode("utf-8")) != exit_code:
            raise Refused("the rc= line of the log is not the exit code told")
        log = {"path": log_rel, "sha256": _sha256(log_bytes)}
    as_written = all(report.get(key) == value for key, value in at_run.items()) and (
        file_lists == facts["gate_lists"]
    )
    record = {
        "schema": SCHEMA,
        "what": (
            "the commit the rows of the file named under `file` were made on and what the run "
            "that made them returned; the file is not edited"
        ),
        "file": report_rel,
        "role": role,
        "role_means": ROLES[role],
        "file_sha256": _sha256(report_bytes) if role == "archived_run" else None,
        "file_is_as_the_run_wrote_it": as_written,
        "rows_sha256": rows_sha256(report),
        "rows_sha256_is_of": "defects and neutral_controls, keys sorted, no whitespace",
        "run_on": {
            "commit": commit,
            "tree": tree,
            "script_blob": script_blob,
            "script_logic_sha256": facts["logic_sha256"],
        },
        "departures_from_the_commit": departures,
        "command": f"PYTHONPATH=src python scripts/named_defects.py --workers {workers}",
        "workers": workers,
        "python": python,
        "exit_code": exit_code,
        "exit_code_means": EXIT_CODES[exit_code],
        "exit_code_is": (
            "told to this script, equal to the code the rows give with the lists of the run"
            + (", and equal to the rc= line of the log" if log else "; no log was given")
        ),
        "log": log,
        "rows": {
            "defect_ids": [r["id"] for r in report["defects"]],
            "neutral_rows": {r["file"]: r["id"] for r in report["neutral_controls"]},
            "unmodified_tree_passes_both": True,
        },
        "gate_lists_of_the_run": facts["gate_lists"],
        "gate_lists_of_the_file": file_lists,
        "gate_lists_changed_after_the_run": list_changes(facts["gate_lists"], file_lists),
        "with_the_lists_of_the_run": at_run,
        "with_the_lists_of_the_file": in_file,
        "defect_files": defect_files,
        "compared": list(COMPARED),
        "not_compared": NOT_COMPARED,
        "compared_file_blobs": blobs,
        "observed": observed or {},
    }
    if LINE_SHIFT_KEY in facts["gate_lists"] or LINE_SHIFT_KEY in file_lists:
        # Only where a line-shift list is in play: a record older than D140 has no such key.
        record["defects_that_shift_lines"] = shifting
    record["count_besides_gates_unsupported_on_the_run_commit_because"] = unsupported_because(
        record
    )
    record["count_besides_gates_supported_on_the_run_commit"] = not record[
        "count_besides_gates_unsupported_on_the_run_commit_because"
    ]
    return record


def blobs_of_commit(commit: str, root: Path = ROOT) -> dict[str, str]:
    """Path to git blob id for the compared files of a commit."""
    out = _git("ls-tree", "-r", "-z", commit, "--", *COMPARED, root=root)
    blobs = {}
    for entry in out.split("\0"):
        if entry:
            meta, path = entry.split("\t", 1)
            blobs[path] = meta.split()[2]
    return dict(sorted(blobs.items()))


def blobs_of_tree(root: Path = ROOT) -> dict[str, str]:
    """Path to git blob id for the compared tracked files as they are on disk."""
    paths = [p for p in _git("ls-files", "-z", "--", *COMPARED, root=root).split("\0") if p]
    paths = [p for p in paths if (root / p).is_file()]
    ids = subprocess.run(
        ["git", "hash-object", "--no-filters", "--stdin-paths"],
        cwd=root,
        input="\n".join(paths) + "\n",
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return dict(sorted(zip(paths, ids, strict=True)))


def has_commit(commit: str, root: Path = ROOT) -> bool:
    proc = subprocess.run(
        ["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=root, capture_output=True
    )
    return proc.returncode == 0


def rebuild(record: dict, root: Path = ROOT) -> dict:
    """The record its own told fields give on this clone. Needs the run commit."""
    commit = record["run_on"]["commit"]
    path = root / record["file"]
    data = path.read_bytes()
    log = record["log"]
    return build(
        report=json.loads(data.decode("utf-8")),
        report_rel=record["file"],
        report_bytes=data,
        role=record["role"],
        commit=_git("rev-parse", "--verify", f"{commit}^{{commit}}", root=root).strip(),
        tree=_git("rev-parse", f"{commit}^{{tree}}", root=root).strip(),
        script_blob=_git("rev-parse", f"{commit}:{SCRIPT}", root=root).strip(),
        script_source=_git("show", f"{commit}:{SCRIPT}", root=root),
        blobs=blobs_of_commit(commit, root=root),
        workers=record["workers"],
        exit_code=record["exit_code"],
        python=record["python"],
        log_rel=log["path"] if log else None,
        log_bytes=(root / log["path"]).read_bytes() if log else None,
        departures=record["departures_from_the_commit"],
        observed=record["observed"],
    )


def problems_without_git(record: dict, root: Path = ROOT) -> list[str]:
    """What is wrong with a record, read against the file and the log alone."""
    out = []
    if record.get("schema") != SCHEMA:
        return [f"schema is {record.get('schema')!r}, not {SCHEMA!r}; write the record again"]
    path = root / record["file"]
    if not path.is_file():
        return [f"{record['file']} is not in the tree"]
    data = path.read_bytes()
    report = json.loads(data.decode("utf-8"))
    if record["role"] not in ROLES or record["role_means"] != ROLES.get(record["role"]):
        out.append("role is not one of the two this script writes")
    if record["exit_code"] not in RECORDABLE_EXIT_CODES:
        out.append(f"exit code {record['exit_code']} leaves no report")
    elif record["exit_code_means"] != EXIT_CODES[record["exit_code"]]:
        out.append("the meaning written beside the exit code is not the script's")
    if rows_sha256(report) != record["rows_sha256"]:
        out.append("the rows of the file are not the rows recorded")
    if record["role"] == "archived_run" and _sha256(data) != record["file_sha256"]:
        out.append("an archived run is kept as written; the bytes of the file changed")
    if record["role"] == "report" and record["departures_from_the_commit"]:
        out.append("the tree's report cannot be of a run that departed from its commit")
    lists = record["gate_lists_of_the_run"]
    shifting = record.get("defects_that_shift_lines", [])
    at_run = counted(report, lists, record["defect_files"], shifting)
    if at_run != record["with_the_lists_of_the_run"]:
        out.append("the rows counted with the lists of the run are not what is recorded")
    held = record["with_the_lists_of_the_run"]["gate_list_held_by_neutral_edits"]
    if record["exit_code"] != (0 if held else 3):
        out.append("the exit code is not the one the rows give with the lists of the run")
    file_lists = lists_of_file(report)
    if file_lists != record["gate_lists_of_the_file"]:
        out.append("the gate lists of the file are not the lists recorded; write the record again")
    elif counted(report, file_lists, record["defect_files"], shifting) != record["with_the_lists_of_the_file"]:  # fmt: skip
        out.append("the rows counted with the lists of the file are not what is recorded")
    if list_changes(lists, record["gate_lists_of_the_file"]) != record["gate_lists_changed_after_the_run"]:  # fmt: skip
        out.append("the change of the lists after the run is not what the two lists give")
    if unsupported_because(record) != record["count_besides_gates_unsupported_on_the_run_commit_because"]:  # fmt: skip
        out.append("the reasons the count is unsupported are not what the record gives")
    if record["count_besides_gates_supported_on_the_run_commit"] is not (
        not record["count_besides_gates_unsupported_on_the_run_commit_because"]
    ):
        out.append("supported is said with reasons against it, or unsupported with none")
    if record["log"] is not None:
        log_path = root / record["log"]["path"]
        if not log_path.is_file():
            out.append(f"{record['log']['path']} is not in the tree")
        else:
            log_bytes = log_path.read_bytes()
            if _sha256(log_bytes) != record["log"]["sha256"]:
                out.append("the log is not the log recorded")
            else:
                try:
                    if exit_code_of_log(log_bytes.decode("utf-8")) != record["exit_code"]:
                        out.append("the rc= line of the log is not the exit code recorded")
                except Refused as exc:
                    out.append(str(exc))
    return out


def problems(record: dict, root: Path = ROOT) -> list[str]:
    """Every way the record is not what its inputs give. With the run commit in the clone the
    whole record is built again and compared; without it (a shallow clone, a copy with no
    `.git`) only the file and the log are read and the blob ids are not compared."""
    out = problems_without_git(record, root)
    if out and out[0].startswith(("schema is", f"{record.get('file')} is not")):
        return out
    if not (root / ".git").exists() or not has_commit(record["run_on"]["commit"], root):
        return out
    try:
        again = rebuild(record, root)
    except Refused as exc:
        return [*out, f"refused when built again: {exc}"]
    out.extend(
        f"`{key}` is not what the commit, the file and the log give"
        for key in sorted(set(record) | set(again))
        if record.get(key) != again.get(key)
    )
    return out


# --- this tree against the record --------------------------------------------------------------


def differences(
    recorded: dict[str, str],
    now: dict[str, str],
    defect_files: list[str],
    script_logic_is_the_same: bool | None = None,
) -> dict:
    """Files whose blob differs, or that exist on one side only, by what that means.

    The script is a difference of the rows unless its text is known to differ from the run
    commit's in the gate lists and comments alone (`script_logic_is_the_same`): the lists say
    how rows are counted, not what the rows are.
    """
    differing = sorted(p for p in set(recorded) | set(now) if recorded.get(p) != now.get(p))
    lists_only = SCRIPT in differing and script_logic_is_the_same is True
    rows_not_of_tree = [
        p for p in differing if p in defect_files or (p == SCRIPT and not lists_only)
    ]
    tests = [p for p in differing if p.startswith("tests/")]
    other = [p for p in differing if p not in rows_not_of_tree and p not in tests and p != SCRIPT]
    return {
        "defect_files_or_script": rows_not_of_tree,
        "script_gate_lists_only": [SCRIPT] if lists_only else [],
        "test_files": tests,
        "other_source_files": other,
    }


def staleness(
    run: dict, report: dict, now: dict[str, str], script_logic_now: str | None = None
) -> dict:
    """The state of a tree against a record; `STATES` says what each state means."""
    same_logic = (
        None if script_logic_now is None else script_logic_now == run["run_on"]["script_logic_sha256"]
    )  # fmt: skip
    diff = differences(run["compared_file_blobs"], now, run["defect_files"], same_logic)
    rows_match = run["rows_sha256"] == rows_sha256(report)
    if not rows_match:
        state = "rows_not_the_recorded_rows"
    elif diff["defect_files_or_script"]:
        state = "rows_not_of_this_tree"
    elif diff["test_files"] or diff["other_source_files"]:
        state = "gate_lists_unshown_on_this_tree"
    elif not run["count_besides_gates_supported_on_the_run_commit"]:
        state = "lists_not_held"
    else:
        state = "current"
    return {
        "state": state,
        "state_means": STATES[state][1],
        "exit_code": STATES[state][0],
        "rows_are_the_recorded_rows": rows_match,
        "differs_from_the_run_commit": diff,
        "current": state == "current",
        "supports_the_count_of_this_tree": state == "current" and run["role"] == "report",
    }


def head_against(commit: str, root: Path = ROOT) -> dict:
    """Where HEAD is from the run commit; said beside the state, never part of it."""
    if not has_commit(commit, root):
        return {"run_commit_in_this_clone": False}
    head = _git("rev-parse", "HEAD", root=root).strip()
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", commit, head], cwd=root, capture_output=True
    ).returncode
    out = {
        "run_commit_in_this_clone": True,
        "head": head,
        "run_commit_is_an_ancestor": ancestor == 0,
    }
    if ancestor == 0:
        out["commits_from_the_run_commit_to_head"] = int(
            _git("rev-list", "--count", f"{commit}..{head}", root=root).strip()
        )
    return out  # fmt: skip


def state_of_tree(record_path: Path = RUN, root: Path = ROOT) -> dict:
    """Everything `check` prints, as one object."""
    if not record_path.exists():
        code, means = STATES["no_record"]
        return {"state": "no_record", "state_means": means, "exit_code": code, "current": False,
                "supports_the_count_of_this_tree": False, "record": str(record_path.relative_to(root))}  # fmt: skip
    run = json.loads(record_path.read_text(encoding="utf-8"))
    wrong = problems(run, root)
    if wrong:
        code, means = STATES["record_inconsistent"]
        return {"state": "record_inconsistent", "state_means": means, "exit_code": code,
                "current": False, "supports_the_count_of_this_tree": False, "problems": wrong,
                "record": str(record_path.relative_to(root))}  # fmt: skip
    report = json.loads((root / run["file"]).read_text(encoding="utf-8"))
    logic_now = script_facts((root / SCRIPT).read_text(encoding="utf-8"))["logic_sha256"]
    state = staleness(run, report, blobs_of_tree(root), logic_now)
    return {
        **state,
        "record": str(record_path.relative_to(root)),
        "file": run["file"],
        "role": run["role"],
        "run_on": run["run_on"]["commit"],
        "run_exit_code": run["exit_code"],
        "count_besides_gates_unsupported_on_the_run_commit_because": run[
            "count_besides_gates_unsupported_on_the_run_commit_because"
        ],
        "head": head_against(run["run_on"]["commit"], root),
        "not_compared": run["not_compared"],
    }


def record(args: argparse.Namespace) -> int:
    nd = _named_defects()
    report_path = (ROOT / args.report).resolve() if args.report else nd.REPORT
    out_path = (ROOT / args.out).resolve() if args.out else RUN
    role = "report" if report_path == nd.REPORT else "archived_run"
    if (role == "report") != (out_path == RUN):
        print(
            f"refused: {RUN.relative_to(ROOT)} is the record of {nd.REPORT.relative_to(ROOT)} "
            "and of no other file",
            file=sys.stderr,
        )
        return 4
    data = report_path.read_bytes()
    commit = _git("rev-parse", "--verify", f"{args.commit}^{{commit}}").strip()
    log_path = (ROOT / args.log).resolve() if args.log else None
    try:
        payload = build(
            report=json.loads(data.decode("utf-8")),
            report_rel=str(report_path.relative_to(ROOT)),
            report_bytes=data,
            role=role,
            commit=commit,
            tree=_git("rev-parse", f"{commit}^{{tree}}").strip(),
            script_blob=_git("rev-parse", f"{commit}:{SCRIPT}").strip(),
            script_source=_git("show", f"{commit}:{SCRIPT}"),
            blobs=blobs_of_commit(commit),
            workers=args.workers,
            exit_code=args.exit_code,
            python=args.python,
            log_rel=str(log_path.relative_to(ROOT)) if log_path else None,
            log_bytes=log_path.read_bytes() if log_path else None,
            departures=args.departure,
            observed=json.loads(Path(args.notes).read_text(encoding="utf-8")) if args.notes else {},
        )
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 4
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out_path.relative_to(ROOT)}")
    return 0


def check(args: argparse.Namespace) -> int:
    record_path = (ROOT / args.record).resolve() if args.record else RUN
    state = state_of_tree(record_path)
    code = state["exit_code"]
    if args.json:
        sys.stdout.write(json.dumps(state, indent=2, ensure_ascii=False) + "\n")
        return code
    print(f"exit {code}: {state['state']}: {state['state_means']}")
    if state["state"] == "no_record":
        print(f"{state['record']} is absent")
        return code
    if state["state"] == "record_inconsistent":
        for line in state["problems"]:
            print(f"  {line}")
        return code
    commit = state["run_on"]
    print(
        f"{state['file']} ({state['role']}): rows of {commit}, run exit code {state['run_exit_code']}"
    )
    for line in state["count_besides_gates_unsupported_on_the_run_commit_because"]:
        print(f"  on the run commit: {line}")
    diff = state["differs_from_the_run_commit"]
    for label, text in (
        ("defect_files_or_script", "the rows are not of this tree; a full run is owed"),
        ("script_gate_lists_only", "gate lists or comments only; the rows stand"),
        ("test_files", "no neutral row shows these tests pass on a comment"),
        ("other_source_files", "no row was made with these files as they are"),
    ):
        if diff[label]:
            print(f"differs from {commit} ({text}):")
            for path in diff[label]:
                print(f"  {path}")
    head = state["head"]
    if head.get("run_commit_is_an_ancestor"):
        print(f"HEAD is {head['commits_from_the_run_commit_to_head']} commits after the run commit")
    elif head["run_commit_in_this_clone"]:
        print("the run commit is not an ancestor of HEAD")
    if state["current"] and state["role"] != "report":
        print("an archived run: this says nothing of the tree's report")
    print(f"not compared: {state['not_compared']}")
    return code  # fmt: skip


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    rec = sub.add_parser("record", help="write the record of a run; no test run")
    rec.add_argument("--commit", required=True)
    rec.add_argument("--workers", type=int, required=True)
    rec.add_argument("--exit-code", type=int, required=True)
    rec.add_argument("--python", required=True)
    rec.add_argument("--report", default="", help="an archived run; default: the tree's report")
    rec.add_argument("--out", default="", help="where the record of an archived run goes")
    rec.add_argument("--log", default="", help="the log of the run, with its rc=N line")
    rec.add_argument(
        "--departure",
        action="append",
        default=[],
        help="one way the run was not the commit's script on the commit's tree; archived runs only",
    )
    rec.add_argument("--notes", default="")
    chk = sub.add_parser("check", help="compare a record with this tree")
    chk.add_argument("--record", default="", help="default: the record of the tree's report")
    chk.add_argument("--json", action="store_true")
    args = parser.parse_args()
    return record(args) if args.mode == "record" else check(args)


if __name__ == "__main__":
    sys.exit(main())
