"""Start a full named-defect run with a journal of its rows on disk.

`scripts/named_defects.py` keeps every row in memory and writes its report once, at the end, so a
run that is stopped after hours leaves nothing (D086, D112, D141). This launcher loads the script
of a clone from its file, unchanged, and puts a recorder around its `_run_one`: each copy that
starts and each row that comes back is appended to a journal, one JSON object a line, flushed and
synced. Then it calls the script's own `main` with `--workers N`. The script still plants the
copies, runs the tests, counts and writes the report; the launcher reads what `_run_one` returns
and changes none of it.

    cd <clone at the run commit>
    PYTHONPATH=src .venv/bin/python <this file> --script scripts/named_defects.py \
        --journal <a path outside the clone> --workers 3

Keep this file and the journal outside the clone: the script copies every untracked file that is
not ignored into its planted trees.

`--resume` returns the rows a journal already holds for the same script bytes, clone commit and
interpreter without running them again, and runs the rest. A report made that way is put together
from more than one process and says so in the journal (`reused` lines); it is a departure from
the commit's own run and is told as one when the run is recorded.

`check` holds a finished journal to the report the script wrote: one row a copy, in the order of
the script, equal to the report's rows field for field. With `--launcher` it also holds the
launcher bytes named in the journal's last header to a file kept beside it. Without `--report`
it prints which copies have a row and exits 1 while the journal has no end line.

    python scripts/named_defects_logged_run.py check --journal J [--report R] [--launcher L]

No model is called, no `test_frozen` item is built, and nothing but the journal is written here.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

ROW_KEYS = ("prior_suite_fails", "prior_suite_failing_tests", "new_tests_fail", "new_failing_tests")
UNMODIFIED = "unmodified"


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_script(script: Path):  # noqa: ANN201
    """The script as a module, from its file, with `__file__` its own path."""
    spec = importlib.util.spec_from_file_location("named_defects", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def copy_id(nd, defect) -> str:  # noqa: ANN001
    """The id of a copy: `unmodified`, the neutral id of a file, or the id of a defect."""
    if defect is None:
        return UNMODIFIED
    if isinstance(defect, str):
        return nd.neutral_id(defect)
    return defect[0]


def copy_ids_of_a_full_run(nd) -> list[str]:  # noqa: ANN001
    """Every copy a full run of the script makes, in the order it hands them out."""
    return [
        UNMODIFIED,
        *(nd.neutral_id(rel) for rel in nd.DEFECT_FILES),
        *(d[0] for d in nd.DEFECTS),
    ]


def read_journal(path: Path) -> list[dict]:
    """Every whole line of the journal. A last line cut short by a stop is left out."""
    out = []
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def rows_of(entries: list[dict], identity: dict | None = None) -> dict[str, dict]:
    """The rows a journal holds, by copy id. With `identity`, only rows written under a header
    with the same script bytes, clone commit and interpreter."""
    rows: dict[str, dict] = {}
    current_ok = identity is None
    for entry in entries:
        if entry.get("event") == "header":
            current_ok = identity is None or all(entry.get(k) == v for k, v in identity.items())
        elif entry.get("event") in ("row", "reused") and current_ok:
            rows[entry["id"]] = entry["result"]
    return rows


def journal_state(entries: list[dict], ids: list[str]) -> dict:
    """What a journal says of a run: which copies have a row, which started and have none."""
    rows = rows_of(entries)
    started = [e["id"] for e in entries if e.get("event") == "start"]
    ends = [e for e in entries if e.get("event") == "end"]
    return {
        "copies_of_a_full_run": len(ids),
        "copies_with_a_row": [i for i in ids if i in rows],
        "copies_started_without_a_row": sorted(
            {i for i in started if i not in rows}, key=ids.index
        ),
        "copies_not_started": [i for i in ids if i not in rows and i not in started],
        "headers": sum(1 for e in entries if e.get("event") == "header"),
        "reused_rows": [e["id"] for e in entries if e.get("event") == "reused"],
        "end": ends[-1] if ends else None,
    }


def journal_against_report(entries: list[dict], report: dict, ids: list[str]) -> list[str]:
    """Every way the journal is not the journal of the run that wrote this report."""
    problems = []
    rows = rows_of(entries)
    baseline = rows.get(UNMODIFIED)
    if baseline is None:
        problems.append("the journal has no row of the unmodified copy")
    elif baseline["prior_suite_fails"] or baseline["new_tests_fail"]:
        problems.append(
            "the unmodified copy failed in the journal; the script writes no report then"
        )
    listed = [*report.get("neutral_controls", []), *report.get("defects", [])]
    if [r["id"] for r in listed] != ids[1:]:
        problems.append(
            "the report's rows are not the copies of a full run of the script, in order"
        )
    for row in listed:
        seen = rows.get(row["id"])
        if seen is None:
            problems.append(f"{row['id']}: the report has a row and the journal has none")
        elif any(seen.get(k) != row.get(k) for k in ROW_KEYS):
            problems.append(f"{row['id']}: the journal's row is not the report's")
    extra = sorted(set(rows) - set(ids))
    if extra:
        problems.append(f"the journal has rows the script does not make: {extra}")
    ends = [e for e in entries if e.get("event") == "end"]
    if len(ends) != 1:
        problems.append(f"the journal has {len(ends)} end lines; one is needed")
    elif ends[0].get("rc") not in (0, 3):
        problems.append(f"the journal ends with rc {ends[0].get('rc')}: no report was written")
    return problems


def _git(clone: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=clone, capture_output=True, text=True, check=False
    ).stdout.strip()


def run(args: argparse.Namespace) -> int:
    script = Path(args.script).resolve()
    clone = script.parents[1]
    journal = Path(args.journal).resolve()
    if journal.is_relative_to(clone) and ".git" not in journal.relative_to(clone).parts:
        print("the journal must be outside the clone's working tree", file=sys.stderr)
        return 2
    if Path.cwd().resolve() != clone:
        print(f"start it with the clone as the directory: cd {clone}", file=sys.stderr)
        return 2
    nd = load_script(script)
    identity = {
        "script_sha256": _sha256(script),
        "clone_head": _git(clone, "rev-parse", "HEAD"),
        "python": platform.python_version(),
    }
    earlier = read_journal(journal)
    if earlier and not args.resume:
        print(f"{journal} exists; a new run needs a new journal, or --resume", file=sys.stderr)
        return 2
    reusable = rows_of(earlier, identity) if args.resume else {}
    reusable.pop(UNMODIFIED, None)  # the unmodified copy is always run by the process that reports

    lock = threading.Lock()
    journal.parent.mkdir(parents=True, exist_ok=True)
    handle = journal.open("a", encoding="utf-8")

    def write(entry: dict) -> None:
        with lock:
            handle.write(json.dumps({"at": _now(), **entry}, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    write(
        {
            "event": "header",
            **identity,
            "script": str(script),
            "clone_status": _git(clone, "status", "--short").splitlines(),
            "launcher_sha256": _sha256(Path(__file__).resolve()),
            "workers": args.workers,
            "resume": bool(args.resume),
            "pid": os.getpid(),
            "copies_of_a_full_run": copy_ids_of_a_full_run(nd),
        }
    )
    run_one = nd._run_one  # noqa: SLF001

    def recorded(defect):  # noqa: ANN001, ANN202
        key = copy_id(nd, defect)
        if key in reusable:
            write({"event": "reused", "id": key, "result": reusable[key]})
            return dict(reusable[key])
        write({"event": "start", "id": key})
        began = time.monotonic()
        result = run_one(defect)
        write(
            {
                "event": "row",
                "id": key,
                "seconds": round(time.monotonic() - began),
                "result": result,
            }
        )
        return result

    nd._run_one = recorded  # noqa: SLF001
    sys.argv = [str(script), "--workers", str(args.workers)]
    try:
        code = nd.main()
    except BaseException as exc:
        write({"event": "end", "rc": None, "raised": repr(exc)})
        raise
    write({"event": "end", "rc": code})
    return code


def check(args: argparse.Namespace) -> int:
    entries = read_journal(Path(args.journal))
    headers = [e for e in entries if e.get("event") == "header"]
    if not headers:
        print("the journal has no header", file=sys.stderr)
        return 2
    ids = headers[-1]["copies_of_a_full_run"]
    if args.script:
        ids = copy_ids_of_a_full_run(load_script(Path(args.script).resolve()))
    state = journal_state(entries, ids)
    print(json.dumps(state, indent=2))
    if not args.report:
        return 0 if state["end"] else 1
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    problems = journal_against_report(entries, report, ids)
    if args.launcher and _sha256(Path(args.launcher)) != headers[-1].get("launcher_sha256"):
        problems.append("the launcher file is not the bytes the journal's last header names")
    for problem in problems:
        print(problem, file=sys.stderr)
    print("the journal's rows are the report's" if not problems else f"{len(problems)} problems")
    return 0 if not problems else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command")
    chk = sub.add_parser("check", help="hold a journal to a report, or print what it holds")
    chk.add_argument("--journal", required=True)
    chk.add_argument("--report")
    chk.add_argument("--script")
    chk.add_argument("--launcher")
    parser.add_argument("--script")
    parser.add_argument("--journal")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.command == "check":
        return check(args)
    if not args.script or not args.journal:
        parser.error("--script and --journal are needed")
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
