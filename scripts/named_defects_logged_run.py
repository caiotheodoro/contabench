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

The controlled `make named-defects-logged` path refuses before writing a journal or starting a
copy unless the journal path and launch directory are the ones requested, the checkout is clean,
an exact green `make validate` receipt of HEAD exists, the heavyweight-authorization environment
value names that same HEAD, and the focused gate-check artifact is internally current and held.
`--preflight` prints those controlling facts and starts nothing. These are operational execution
controls, not evidence about a matrix outcome; artifact consistency cannot prove when the focused
gate-check was last rerun, so the launch procedure still requires that rerun immediately before
the matrix.

The journal is the only thing a stopped run leaves, so it is held three ways. One launcher at a
time has it: the file is locked for the whole run, and a second launcher on the same journal is
refused before it writes a line. A stop in the middle of a write leaves a last line without its
end; the next launcher ends that line before its header, so the header is a whole line and the
cut line is the only one lost. And `--resume` reads the journal strictly before it takes a row:
a line that is not a JSON object anywhere but at the end of a run's part of the file, a first
line that is not a header, or a run that already ended with a report code (0 or 3) is refused.
The header of a resumed run says what the earlier part was: `interrupted_unobserved` (no end
line), `interrupted_by_signal` (SIGTERM or SIGHUP was journalled as it arrived), `ended_raised`
or `ended_without_report`. Each of those is incomplete evidence about the matrix, never a row.
When the green receipt is required the header also names the receipt file's SHA-256, so a
journal says which receipt its launch was allowed by.

`check` holds a finished journal to the report the script wrote: one row a copy, in the order of
the script, equal to the report's rows field for field. With `--launcher` it also holds the
launcher bytes named in the journal's last header to a file kept beside it. Without `--report`
it prints which copies have a row and exits 1 while the journal has no end line.

    python scripts/named_defects_logged_run.py check --journal J [--report R] [--launcher L]

No model is called, no `test_frozen` item is built, and nothing but the journal is written here.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import platform
import signal
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

ROW_KEYS = ("prior_suite_fails", "prior_suite_failing_tests", "new_tests_fail", "new_failing_tests")
UNMODIFIED = "unmodified"
GATE_CHECK_REL = "data/manifests/named_defects_gate_check.json"
# A full current-tree matrix is a heavyweight use of a shared machine. The controlled make
# target requires this variable to name the exact HEAD commit. The variable is an operational
# authorization control only: it is not evidence about the matrix outcome.
HEAVY_ENV = "CONTABENCH_NAMED_DEFECTS_HEAVY_COMMIT"
REPORT_CODES = (0, 3)  # the exit codes with which the script has written a report
JOURNALLED_SIGNALS = ("SIGTERM", "SIGHUP")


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
    for _number, entry in journal_lines(path):
        if entry is not None:
            out.append(entry)
    return out


def journal_lines(path: Path) -> list[tuple[int, dict | None]]:
    """Every line of the journal with its number; None where the line is not a JSON object."""
    out: list[tuple[int, dict | None]] = []
    if not path.is_file():
        return out
    text = path.read_bytes().decode("utf-8", errors="replace")
    for number, line in enumerate(text.splitlines(), 1):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            entry = None
        out.append((number, entry if isinstance(entry, dict) else None))
    return out


def journal_integrity_problems(path: Path) -> list[str]:
    """Why a journal cannot be resumed from: what in it is not what a stop leaves.

    A stop can cut one line short, the last one its process wrote. That line is therefore the
    last of the file or the one just before the next header. Any other line that is not a JSON
    object was not left by a stop, and rows around it are not taken.
    """
    lines = journal_lines(path)
    problems = []
    if not lines:
        return problems
    first = lines[0][1]
    if first is None or first.get("event") != "header":
        problems.append("the journal's first line is not a header")
    for index, (number, entry) in enumerate(lines):
        if entry is not None:
            continue
        following = lines[index + 1][1] if index + 1 < len(lines) else None
        last = index + 1 == len(lines)
        if not last and not (following is not None and following.get("event") == "header"):
            problems.append(
                f"line {number} is not a JSON object and is not the last line a run wrote"
            )
    return problems


def ends_without_newline(path: Path) -> bool:
    """Whether the file's last byte is not a line end: a write was cut short."""
    if not path.is_file() or path.stat().st_size == 0:
        return False
    with path.open("rb") as handle:
        handle.seek(-1, os.SEEK_END)
        return handle.read(1) != b"\n"


def earlier_run_state(entries: list[dict]) -> dict | None:
    """What the last run in a journal was when it stopped, or None for an empty journal.

    Only `ended_with_report_code` is a run that wrote a report. Every other class is incomplete
    evidence: its rows may be taken by `--resume`, and nothing is read from it about a copy that
    has no row.
    """
    last_header = max(
        (i for i, e in enumerate(entries) if e.get("event") == "header"), default=None
    )
    if last_header is None:
        return None if not entries else {"classification": "no_header", "evidence": "incomplete"}
    part = entries[last_header + 1 :]
    ends = [e for e in part if e.get("event") == "end"]
    signals = [e.get("signal") for e in part if e.get("event") == "signal"]
    with_a_row = {e["id"] for e in part if e.get("event") in ("row", "reused") and "id" in e}
    started = [e["id"] for e in part if e.get("event") == "start" and "id" in e]
    if ends:
        rc = ends[-1].get("rc")
        if rc in REPORT_CODES and not isinstance(rc, bool):
            classification = "ended_with_report_code"
        elif rc is None:
            classification = "ended_raised"
        else:
            classification = "ended_without_report"
    elif signals:
        classification = "interrupted_by_signal"
    else:
        classification = "interrupted_unobserved"
    return {
        "classification": classification,
        "evidence": "complete" if classification == "ended_with_report_code" else "incomplete",
        "end": ends[-1] if ends else None,
        "signals": signals,
        "pid": entries[last_header].get("pid"),
        "copies_started_without_a_row": [i for i in dict.fromkeys(started) if i not in with_a_row],
    }


def journal_is_locked(path: Path) -> bool:
    """Whether another process holds the journal's lock now. Writes nothing."""
    if not path.is_file():
        return False
    with path.open("rb") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    return False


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


def head_commit(clone: Path) -> str:
    """HEAD of the clone, or the empty string when git cannot read one."""
    return _git(clone, "rev-parse", "HEAD")


def worktree_status_lines(clone: Path) -> list[str]:
    """`git status --porcelain` of a clone. A scratch stand-in without git has no tracked tree.

    A real matrix clone is a git working tree. Untracked files matter because the matrix copies
    every non-ignored file into its planted trees. If git itself cannot answer, the one synthetic
    line makes a controlling caller fail closed instead of treating silence as clean.
    """
    if not (clone / ".git").exists():
        return []
    out = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=clone,
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode != 0:
        return ["<git status could not be read>"]
    return out.stdout.splitlines()


def validation_receipt_refusal(clone: Path, head: str) -> str | None:
    """Why the local exact green `make validate` receipt does not cover `head`, or None."""
    if not head:
        return "HEAD commit could not be read"
    try:
        spec = importlib.util.spec_from_file_location(
            "integration_gate_for_named_defects_precondition",
            clone / "scripts/integration_gate.py",
        )
        if spec is None or spec.loader is None:
            return "the validation receipt machinery could not be loaded"
        integration_gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(integration_gate)
        cfg = integration_gate.gate_config(clone)
        return integration_gate.receipt_refusal(
            clone, head, integration_gate.receipts_dir(clone), cfg["required_command"]
        )
    except (OSError, ValueError, KeyError, ImportError, RuntimeError) as exc:
        return f"the validation receipt could not be read: {exc}"


def validation_receipt_facts(clone: Path, head: str) -> dict:
    """What is on disk about the exact `make validate` receipt of `head`. Reads only.

    The decision is `validation_receipt_refusal`; this says which file it was made on, so a
    refusal can be told exactly and a launch can name the receipt that allowed it. A durable
    progress state of an interrupted or timed-out validate is reported as what it is: never a
    pass and never a validation failure.
    """
    facts: dict = {
        "commit": head,
        "readable": False,
        "required_command": None,
        "receipt_file": None,
        "receipt_present": False,
        "receipt_sha256": None,
        "receipt_rc": None,
        "validate_progress_state": None,
    }
    if not head:
        return facts
    try:
        spec = importlib.util.spec_from_file_location(
            "integration_gate_for_named_defects_receipt_facts",
            clone / "scripts/integration_gate.py",
        )
        if spec is None or spec.loader is None:
            return facts
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        out_dir = gate.receipts_dir(clone)
        facts["required_command"] = gate.gate_config(clone)["required_command"]
        path = out_dir / f"{head}.json"
        facts["receipt_file"] = str(path)
        if path.is_file():
            raw = path.read_bytes()
            facts["receipt_present"] = True
            facts["receipt_sha256"] = hashlib.sha256(raw).hexdigest()
            try:
                document = json.loads(raw.decode("utf-8"))
            except ValueError:
                document = None
            rc = document.get("rc") if isinstance(document, dict) else None
            facts["receipt_rc"] = rc if isinstance(rc, int) and not isinstance(rc, bool) else None
        progress = gate.load_validate_progress(gate.validate_progress_path(out_dir, head))
        if progress is not None:
            facts["validate_progress_state"] = progress.get("state")
        facts["readable"] = True
    except (OSError, ValueError, KeyError, ImportError, RuntimeError, AttributeError):
        facts["readable"] = False
    return facts


def gate_check_refusal(nd, clone: Path) -> str | None:  # noqa: ANN001
    """Why the committed focused gate-check artifact is not current and held, or None.

    This is an internal consistency control. It cannot prove when an operator last reran the
    focused check; that ordering remains part of the launch procedure documented for the matrix.
    """
    path = clone / GATE_CHECK_REL
    if not path.is_file():
        return f"{GATE_CHECK_REL} is absent"
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return f"{GATE_CHECK_REL} is not readable: {exc}"
    problems = []
    if report.get("byte_change_gates") != list(nd.BYTE_CHANGE_GATES):
        problems.append("its byte-change gate list is not the script's")
    if report.get("file_byte_change_gates") != {
        rel: list(v) for rel, v in nd.FILE_BYTE_CHANGE_GATES.items()
    }:
        problems.append("its per-file byte-change gate lists are not the script's")
    if report.get("line_shift_gates") != {rel: list(v) for rel, v in nd.LINE_SHIFT_GATES.items()}:
        problems.append("its line-shift gate lists are not the script's")
    if report.get("neutral_edit") != nd.NEUTRAL_EDIT:
        problems.append("its added-line neutral edit is not the script's")
    if report.get("inline_neutral_edit") != nd.INLINE_NEUTRAL_EDIT:
        problems.append("its inline neutral edit is not the script's")
    if list(report.get("files", {})) != list(nd.DEFECT_FILES):
        problems.append("its files are not the defect files of the script")
    try:
        holds = nd.gate_check_holds(report)
    except (KeyError, TypeError):
        holds = False
    if not holds:
        problems.append("the listed-gate controls are not held in it")
    return "; ".join(problems) if problems else None


def execution_precondition_problems(
    *,
    head: str,
    heavy_value: str | None,
    validation_refusal: str | None,
    gate_refusal: str | None,
    require_clean_tree: bool,
    require_validation: bool,
    require_heavy: bool,
    require_gate_check: bool,
    status_lines: list[str],
) -> list[str]:
    """Why controlled matrix execution refuses before any copy or pytest process starts."""
    problems = []
    if require_clean_tree and status_lines:
        problems.append(
            "the checkout is not clean; planted copies are of the working tree, "
            "so rows made now would not be rows of HEAD alone"
        )
    if require_validation and validation_refusal is not None:
        problems.append(
            "exact validation receipt of this commit is not green evidence: " + validation_refusal
        )
    if require_heavy:
        if not heavy_value:
            problems.append(
                "heavyweight authorization is absent: set "
                f"{HEAVY_ENV} to the exact target commit only in an explicitly authorized heavy lane"
            )
        elif heavy_value != head:
            problems.append(f"heavyweight authorization names another commit than HEAD ({head})")
    if require_gate_check and gate_refusal is not None:
        problems.append("the focused gate-check artifact is not current and held: " + gate_refusal)
    return problems


def launch_io_problems(args: argparse.Namespace, clone: Path) -> list[str]:
    """Why the journal path or working directory alone would refuse a launch."""
    return [why for _name, why in launch_io_checks(args, clone) if why is not None]


def launch_io_checks(args: argparse.Namespace, clone: Path) -> list[tuple[str, str | None]]:
    """Each journal and working-directory control by name, with why it refuses or None."""
    journal = Path(args.journal).resolve()
    resume = bool(getattr(args, "resume", False))
    in_tree = journal.is_relative_to(clone) and ".git" not in journal.relative_to(clone).parts
    checks: list[tuple[str, str | None]] = [
        (
            "journal_outside_working_tree",
            "the journal must be outside the clone's working tree" if in_tree else None,
        ),
        (
            "launched_from_the_clone",
            f"start it with the clone as the directory: cd {clone}"
            if Path.cwd().resolve() != clone
            else None,
        ),
        (
            "journal_new_or_resume",
            f"{journal} exists; a new run needs a new journal, or --resume"
            if journal.exists() and not resume
            else None,
        ),
    ]
    if journal.exists() and not journal.is_file():
        checks.append(("journal_is_a_file", f"{journal} is not a regular file"))
        return checks
    checks.append(
        (
            "journal_not_held_by_another_launcher",
            f"{journal} is locked: another launcher is writing it"
            if journal_is_locked(journal)
            else None,
        )
    )
    if resume and journal.is_file():
        integrity = journal_integrity_problems(journal)
        checks.append(
            (
                "journal_is_what_a_stop_leaves",
                "the journal cannot be resumed from: " + "; ".join(integrity)
                if integrity
                else None,
            )
        )
        earlier = earlier_run_state(read_journal(journal))
        ended = earlier is not None and earlier["classification"] == "ended_with_report_code"
        checks.append(
            (
                "earlier_run_did_not_end_with_a_report",
                "the journal's run ended with a report code; there is nothing to resume, "
                "and a new run needs a new journal"
                if ended
                else None,
            )
        )
    return checks


def controlled_preflight(args: argparse.Namespace, nd, clone: Path) -> dict:  # noqa: ANN001
    """The controlling facts and refusals of one would-be matrix launch. Runs no test."""
    head = head_commit(clone)
    require_validation = bool(getattr(args, "require_validation_receipt", False))
    require_heavy = bool(getattr(args, "require_heavy_authorization", False))
    require_gate_check = bool(getattr(args, "require_current_gate_check", False))
    require_clean = bool(getattr(args, "require_clean_tree", False))
    validation = validation_receipt_refusal(clone, head) if require_validation else None
    gate = gate_check_refusal(nd, clone) if require_gate_check else None
    status = worktree_status_lines(clone) if require_clean else []
    heavy_value = os.environ.get(HEAVY_ENV)
    receipt = validation_receipt_facts(clone, head) if require_validation else None
    io_checks = launch_io_checks(args, clone)

    def one(**required: bool) -> str | None:
        flags = {
            "require_clean_tree": False,
            "require_validation": False,
            "require_heavy": False,
            "require_gate_check": False,
            **required,
        }
        found = execution_precondition_problems(
            head=head,
            heavy_value=heavy_value,
            validation_refusal=validation,
            gate_refusal=gate,
            status_lines=status,
            **flags,
        )
        return found[0] if found else None

    receipt_refusal = one(require_validation=True) if require_validation else None
    if require_validation and receipt_refusal is None and not (receipt or {}).get("receipt_sha256"):
        # The decision said green and the file it was made on cannot be named: a launch could
        # not say which receipt allowed it, so it is not allowed.
        receipt_refusal = (
            "exact validation receipt of this commit is not green evidence: "
            "the receipt file could not be read again to be named in the journal"
        )
    controls = [
        ("clean_tree", require_clean, one(require_clean_tree=True) if require_clean else None),
        ("exact_green_validation_receipt", require_validation, receipt_refusal),
        (
            "heavy_authorization_names_head",
            require_heavy,
            one(require_heavy=True) if require_heavy else None,
        ),
        (
            "gate_check_artifact_current_and_held",
            require_gate_check,
            one(require_gate_check=True) if require_gate_check else None,
        ),
    ]
    preconditions = [
        {"id": name, "required": True, "held": why is None, "refusal": why}
        for name, why in io_checks
    ] + [
        {
            "id": name,
            "required": required,
            "held": (why is None) if required else None,
            "refusal": why,
        }
        for name, required, why in controls
    ]
    problems = [p["refusal"] for p in preconditions if p["required"] and not p["held"]]
    journal = Path(args.journal).resolve()
    regular = journal.is_file()
    identity = {
        "script_sha256": _sha256(Path(args.script).resolve()),
        "clone_head": head,
        "python": platform.python_version(),
    }
    entries = read_journal(journal) if regular else []
    reusable = rows_of(entries, identity) if getattr(args, "resume", False) else {}
    reusable.pop(UNMODIFIED, None)
    return {
        "preconditions": preconditions,
        "missing_preconditions": [
            p["id"] for p in preconditions if p["required"] and not p["held"]
        ],
        "validation_receipt": receipt,
        "heavy_authorization_value_present": bool(heavy_value),
        "resume_identity": identity,
        "launcher_sha256": _sha256(Path(__file__).resolve()),
        "journal_facts": {
            "exists": journal.exists(),
            "resume_requested": bool(getattr(args, "resume", False)),
            "last_line_cut_short": ends_without_newline(journal) if regular else False,
            "earlier_run": earlier_run_state(entries) if regular else None,
            "rows_resume_would_take": sorted(reusable),
        },
        "head": head,
        "controls": {
            "clean_tree": require_clean,
            "validation_receipt": require_validation,
            "heavy_authorization": require_heavy,
            "current_gate_check": require_gate_check,
        },
        "heavy_authorization_env": HEAVY_ENV,
        "validation_receipt_refusal": validation,
        "gate_check_refusal": gate,
        "status_lines": status,
        "problems": problems,
        "matrix_started": False,
    }


def preflight(args: argparse.Namespace) -> int:
    """Print the controlled launch preflight without writing a journal or starting a copy."""
    script = Path(args.script).resolve()
    clone = script.parents[1]
    nd = load_script(script)
    result = controlled_preflight(args, nd, clone)
    result["journal"] = str(Path(args.journal).resolve())
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 2 if result["problems"] else 0


def run(args: argparse.Namespace) -> int:
    script = Path(args.script).resolve()
    clone = script.parents[1]
    journal = Path(args.journal).resolve()
    nd = load_script(script)
    preflight_result = controlled_preflight(args, nd, clone)
    if preflight_result["problems"]:
        print(
            "controlled matrix preflight refuses; no journal, copy or pytest process started",
            file=sys.stderr,
        )
        for problem in preflight_result["problems"]:
            print(f"- {problem}", file=sys.stderr)
        return 2
    head = head_commit(clone)
    identity = {
        "script_sha256": _sha256(script),
        "clone_head": head,
        "python": platform.python_version(),
    }
    lock = threading.RLock()  # re-entrant: a signal can arrive while this thread is writing
    journal.parent.mkdir(parents=True, exist_ok=True)
    handle = journal.open("a", encoding="utf-8")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        print(
            f"{journal} is locked: another launcher is writing it; nothing written, no copy started",
            file=sys.stderr,
        )
        return 2
    # Read only now, under the lock: nothing else can add a line between this and the header.
    earlier = read_journal(journal)
    reusable = rows_of(earlier, identity) if args.resume else {}
    reusable.pop(UNMODIFIED, None)  # the unmodified copy is always run by the process that reports
    cut_short = ends_without_newline(journal)
    if cut_short:
        # End the line a stop cut short, so the header below is a whole line of its own.
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())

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
            "earlier_run": earlier_run_state(earlier) if args.resume else None,
            "earlier_last_line_cut_short": cut_short,
            "rows_taken_from_the_journal": sorted(reusable),
            "controls": preflight_result["controls"],
            "validation_receipt": (
                {
                    key: preflight_result["validation_receipt"][key]
                    for key in ("commit", "required_command", "receipt_sha256", "receipt_rc")
                }
                if preflight_result["validation_receipt"] is not None
                else None
            ),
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

    previous: dict[int, object] = {}

    def on_signal(number, _frame) -> None:  # noqa: ANN001
        # Say what stopped the run, then let the signal do what it does. No end line is
        # written: the run did not end, it was stopped, and its rows so far are incomplete
        # evidence. Copies already running are not this process's to answer for after it.
        write({"event": "signal", "signal": signal.Signals(number).name, "pid": os.getpid()})
        signal.signal(number, previous.get(number) or signal.SIG_DFL)
        os.kill(os.getpid(), number)

    if threading.current_thread() is threading.main_thread():
        for name in JOURNALLED_SIGNALS:
            number = getattr(signal, name)
            previous[number] = signal.signal(number, on_signal)

    nd._run_one = recorded  # noqa: SLF001
    sys.argv = [str(script), "--workers", str(args.workers)]
    try:
        try:
            code = nd.main()
        except BaseException as exc:
            write({"event": "end", "rc": None, "raised": repr(exc)})
            raise
        write({"event": "end", "rc": code})
        return code
    finally:
        for number, handler in previous.items():
            if signal.getsignal(number) is on_signal:
                signal.signal(number, handler)
        handle.close()  # also gives the lock up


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
    state["last_run"] = earlier_run_state(entries)
    state["integrity_problems"] = journal_integrity_problems(Path(args.journal))
    state["last_line_cut_short"] = ends_without_newline(Path(args.journal))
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
    parser.add_argument(
        "--preflight",
        action="store_true",
        help="print the controlled launch preflight; write no journal and start no copy",
    )
    parser.add_argument("--require-clean-tree", action="store_true")
    parser.add_argument("--require-validation-receipt", action="store_true")
    parser.add_argument("--require-heavy-authorization", action="store_true")
    parser.add_argument("--require-current-gate-check", action="store_true")
    args = parser.parse_args()
    if args.command == "check":
        return check(args)
    if not args.script or not args.journal:
        parser.error("--script and --journal are needed")
    if args.preflight:
        return preflight(args)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
