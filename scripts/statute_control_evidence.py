"""Hold the control list of the statute-mutant report to evidence that lets it be derived again.

`scripts/statute_mutants.py` subtracts a control list from every mutant row: a test that fails
with nothing planted is not counted as a kill. A row is therefore only as good as that list. A
list that is too long removes tests from rows; it cannot add a kill, but it can hide the test
that states the rule. Nothing in a report of node ids says whether its list is the tree's or
that run's.

This script reads, runs no test and plants no mutant. It answers three questions from files:

1. Does the committed report carry what a control needs to be derived again and repeated
   (`REQUIRED`)? The journal of the run, the output of both control processes, the command, the
   environment, the clocks and the machine observations must be in the tree, and the list in
   the report must be the list those bytes give.
2. Did the run give the same control list twice? `statute_mutants.py` runs the control a second
   time after the last mutant and writes no report when the two differ.
3. Is a reproduction that contradicts the report registered in the tree (`CLAIMS`)? A registered
   document is quoted by pattern and by hash, never retyped, and it stands against the run it
   names until that report is replaced.

A report is `adoptable` only when all three hold. `scripts/statute_report_adoption.py --check
--require <class>` refuses otherwise, whatever class the report has by its files.

It also reads each report the branch carried against the one before it (`comparison`): how the
control list moved between two runs and whether the files it moved in differ between the two
run commits. That is a description. No cause is derived from it and none is stated.

    PYTHONPATH=src python scripts/statute_control_evidence.py           # writes the record
    PYTHONPATH=src python scripts/statute_control_evidence.py --check   # the record is the tree's
    PYTHONPATH=src python scripts/statute_control_evidence.py --check --require-reproduced

Exit codes of `--check`: 1 the record is not what the tree gives; 2 with `--require-reproduced`
when the control is not adoptable; 3 the clone lacks the history the comparison reads.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD_REL = "data/manifests/statute_control_reproducibility.json"
SCHEMA = "contabench.statute_control_reproducibility.v1"

STATE_REPRODUCED = "reproduced_within_the_run_with_retained_evidence"
STATE_NOT_RETAINED = "control_evidence_not_retained"
STATE_CONTRADICTED = "contradicted_by_a_registered_reproduction"
STATES = (STATE_REPRODUCED, STATE_NOT_RETAINED, STATE_CONTRADICTED)

REQUIRED = [
    "the report names its run and carries a control_evidence block of the schema this tree reads",
    "the journal of the run is a file of the tree, with the hash the report records",
    "the journal's control row is the report's control list, and its lifecycle entries name the same run and content key",
    "the standard output and standard error of both control processes are files of the tree, with the hashes the journal recorded",
    "the control list is what those retained bytes give when read as the script reads them",
    "the command of each control process deselects every test the script never runs, and its environment is recorded",
    "each control process has its start and end, three clocks, the CPU time of its children, a heartbeat of the runner and an observation of the machine before and after",
    "the interpreter, platform, processor count, pytest version and lock-file hash of the run are recorded, and every start of the runner is listed",
    "the control was run a second time in the same run and gave the same list",
]

# A reproduction made outside a measurement run, registered as a document of the tree. Numbers
# are read from the document by pattern; none is typed here.
CLAIMS = (
    {
        "id": "wave20-verifier-control-only-rerun",
        "document": "data/integration/statute_control_wave20_verifier_report.md",
        "run_id_pattern": r"measurement journal `(run-[0-9TZ]+-[0-9]+)`",
        "run_commit_pattern": r"tracked files of `([0-9a-f]{7,40})` copied by the script's own `_prepare`",
        "observed_pattern": r"It ended with \*\*([0-9]+) failures\*\*",
        "not_observed_pattern": r"\*\*([0-9]+) of the report's ([0-9]+) control failures did not occur\*\*",
        "kind": "control only, no mutant planted, one run on one machine",
        "limits": [
            "the node ids of that run are not in the tree; only its counts are, in the document",
            "the document says of itself that it is evidence against the list and not a replacement measurement",
            "no output, journal or environment record of that run is in the tree, so it cannot be derived again either",
        ],
    },
)

CAUSE = {
    "established": False,
    "statement": (
        "why the control list of one run is longer than that of the run before and than the "
        "registered rerun is not known. The run kept node ids only; nothing in the tree says "
        "why any of those tests failed"
    ),
    "not_tested_and_not_asserted": [
        "the runner or its pytest process was paused, stopped or starved during the control",
        "another process of the same account pruned or wrote pytest's shared temporary directory",
        "the copy was read or written by another process while the control ran",
        "the failures are of the tree and the shorter lists are the ones that are off",
    ],
    "what_would_decide_it": (
        "a measurement that retains what REQUIRED lists: the failure text of every control "
        "failure, the clocks and heartbeat of the control, the machine before and after, and "
        "a second control of the same run"
    ),
}

LIMITS = [
    "nothing here runs a test; a control list is compared with retained bytes, not with the tree's behaviour",
    "two equal control runs of one measurement say the list is stable on that machine in that run; they do not say another machine gives it",
    "a registered reproduction is a document; its counts are read from it and are only as good as it is",
    "the comparison describes two lists and the files between two commits; it derives no cause",
    "scripts, data files and documents that tests read are not compared between run commits beyond what is listed",
    "whether a report is good enough to quote is the owner's (issue-21-mutant-report-policy); this record only says what cannot be adopted",
]


def _load_mutants_script(root: Path = ROOT):
    spec = importlib.util.spec_from_file_location(
        "statute_mutants_for_control_evidence", root / "scripts/statute_mutants.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sm = _load_mutants_script()
REPORT_REL = str(sm.REPORT.relative_to(sm.ROOT))


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _phase_problems(phase: str, kept: object, row: object, bundle: Path) -> list[str]:
    if not isinstance(kept, dict) or kept.get("retained") is not True:
        return [f"{phase}: no output of the pytest process was retained"]
    why = []
    streams = {}
    for stream in ("stdout", "stderr"):
        name = kept.get(f"{stream}_file")
        if not isinstance(name, str) or Path(name).name != name:
            why.append(f"{phase}: names no {stream} file")
            continue
        path = bundle / name
        if not path.is_file():
            why.append(f"{phase}: {stream} file is not in the tree")
            continue
        data = path.read_bytes()
        if _sha(data) != kept.get(f"{stream}_sha256"):
            why.append(f"{phase}: {stream} file is not the bytes the run recorded")
            continue
        streams[stream] = data.decode("utf-8")
    returncode = kept.get("returncode")
    if not isinstance(returncode, int) or isinstance(returncode, bool):
        why.append(f"{phase}: no return code of the pytest process")
    elif len(streams) == 2:
        gives = sm.failed_nodes(streams["stdout"], streams["stderr"], returncode)
        if gives != row:
            why.append(f"{phase}: the journal row is not what the retained output gives")
        if kept.get("failed") != gives:
            why.append(f"{phase}: the recorded list is not what the retained output gives")
        if returncode not in (0, 1):
            why.append(f"{phase}: pytest exited {returncode}; that is not a test run")
    argv = kept.get("argv")
    if not isinstance(argv, list) or not all(isinstance(a, str) for a in argv):
        why.append(f"{phase}: no command of the pytest process")
    else:
        deselected = {argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--deselect"}
        if not set(sm.TESTS_NOT_RUN) <= deselected:
            why.append(f"{phase}: the command does not deselect every test the script never runs")
        if "pytest" not in argv:
            why.append(f"{phase}: the command is not a pytest command")
    env = kept.get("env")
    if not isinstance(env, dict) or not {"PYTHONPATH", "PATH", "HOME"} <= set(env):
        why.append(f"{phase}: the environment of the pytest process is not recorded")
    for key in ("started_at", "ended_at", "cwd"):
        if not isinstance(kept.get(key), str) or not kept.get(key):
            why.append(f"{phase}: no {key}")
    elapsed = kept.get("elapsed_seconds")
    if not isinstance(elapsed, dict) or not all(
        _is_number(elapsed.get(k)) for k in ("wall", "monotonic")
    ):
        why.append(f"{phase}: the clocks of the pytest process are not recorded")
    heartbeat = kept.get("heartbeat")
    if not isinstance(heartbeat, dict) or not _is_number(heartbeat.get("longest_gap_seconds")):
        why.append(f"{phase}: no heartbeat of the runner")
    for key in ("machine_before", "machine_after"):
        seen = kept.get(key)
        if not isinstance(seen, dict) or "load_average_1_5_15" not in seen:
            why.append(f"{phase}: no {key.replace('_', ' ')}")
    return why


def evidence_problems(report: dict, root: Path = ROOT) -> list[str]:
    """Why the control list of `report` cannot be derived again from files of `root`."""
    block = report.get(sm.CONTROL_EVIDENCE_KEY)
    run_id = report.get("measurement_journal_run_id")
    if not isinstance(block, dict):
        return [
            "the report carries no control_evidence block: its control list is node ids only, "
            "and neither the journal nor any output of the control is in the tree"
        ]
    why = []
    if block.get("schema") != sm.CONTROL_EVIDENCE_SCHEMA:
        return [f"control_evidence is of schema {block.get('schema')!r}, not one this tree reads"]
    if not isinstance(run_id, str) or not run_id or Path(run_id).name != run_id:
        return ["the report names no run"]
    if block.get("run_id") != run_id:
        why.append("control_evidence names another run than the report")
    bundle_rel = f"{sm.CONTROL_EVIDENCE_DIR}/{run_id}"
    if block.get("bundle_dir") != bundle_rel:
        why.append(f"control_evidence is not kept under {bundle_rel}")
    bundle = root / bundle_rel
    control = report.get("control_failures_not_counted_as_kills")
    journal_path = bundle / "journal.jsonl"
    journal_block = block.get("journal")
    done: dict[str, object] = {}
    if not journal_path.is_file():
        why.append("the journal of the run is not in the tree")
    elif not isinstance(journal_block, dict) or _sha(journal_path.read_bytes()) != journal_block.get(
        "sha256"
    ):
        why.append("the journal in the tree is not the bytes the report records")
    else:
        done = sm._journal_read(journal_path)
        meta = done.get(sm.RUN_META_KEY)
        if not isinstance(meta, dict):
            why.append("the journal has no lifecycle entry")
        else:
            if meta.get("run_id") != run_id:
                why.append("the journal is of another run")
            if meta.get("tree_key") != block.get("tree_key"):
                why.append("the journal is of another content key")
            if meta.get("measurement_state") != sm.ROWS_COMPLETE_STATE:
                why.append("the journal was not copied when every row was complete")
            if meta.get("process_starts") != block.get("process_starts"):
                why.append("the starts of the runner are not the journal's")
        if done.get(sm.CONTROL_KEY) != control:
            why.append("the journal's control row is not the report's control list")
        ids = [m[0] for m in sm.MUTANTS]
        if [i for i in ids if i not in done]:
            why.append("the journal lacks a row of a mutant")
    evidence_file = bundle / "evidence.json"
    if not evidence_file.is_file():
        why.append("evidence.json is not in the tree")
    else:
        try:
            if json.loads(evidence_file.read_text(encoding="utf-8")) != block:
                why.append("evidence.json is not the report's control_evidence")
        except ValueError:
            why.append("evidence.json is not JSON")
    phases = block.get("phases")
    if not isinstance(phases, dict):
        why.append("control_evidence has no phases")
        phases = {}
    for phase in sm.CONTROL_PHASES:
        kept = phases.get(phase)
        if done and isinstance(kept, dict) and kept.get("retained") is True:
            in_journal = done.get(sm.EVIDENCE_PREFIX + phase)
            if {k: v for k, v in kept.items() if k != "retained"} != in_journal:
                why.append(f"{phase}: the report's record is not the journal's")
        why += _phase_problems(phase, kept, done.get(phase), bundle)
    environment = block.get("environment")
    needed = ("python", "platform", "machine", "cpu_count", "pytest", "uv_lock_sha256", "temp_dir")
    if not isinstance(environment, dict) or any(environment.get(k) is None for k in needed):
        why.append("the environment of the run is not recorded in full")
    elif environment["python"] != report.get("python"):
        why.append("the environment names another interpreter than the report")
    starts = block.get("process_starts")
    if not isinstance(starts, list) or not starts:
        why.append("no start of the runner is listed")
    elif block.get("resumed") is not (len(starts) > 1):
        why.append("resumed is not what the starts of the runner say")
    replication = block.get("replication")
    if not isinstance(replication, dict):
        why.append("the control was not run a second time")
    elif done:
        first, second = done.get(sm.CONTROL_KEY), done.get(sm.CONTROL_REPLICATE_KEY)
        if not isinstance(first, list) or not isinstance(second, list):
            why.append("the journal lacks one of the two control rows")
        else:
            a, b = set(first), set(second)
            if (
                replication.get("only_in_control") != sorted(a - b)
                or replication.get("only_in_replicate") != sorted(b - a)
                or replication.get("equal") is not (a == b)
            ):
                why.append("the replication the report states is not what the journal rows give")
            if a != b:
                why.append(
                    f"the control did not give the same list twice: {len(a - b)} only in the "
                    f"first run, {len(b - a)} only in the second"
                )
    return why


def _one(pattern: str, text: str) -> tuple[str, ...] | None:
    """The groups of `pattern` when it matches exactly once; a document is not read loosely."""
    found = re.findall(pattern, text)
    if len(found) != 1:
        return None
    return found[0] if isinstance(found[0], tuple) else (found[0],)


def claims(report: dict, root: Path = ROOT) -> list[dict]:
    """Every registered reproduction, read from its document and set against the report."""
    out = []
    run_id = report.get("measurement_journal_run_id")
    run_commit = (report.get("run_on") or {}).get("commit") or ""
    n_control = len(report.get("control_failures_not_counted_as_kills", []))
    for spec in CLAIMS:
        path = root / spec["document"]
        row: dict[str, object] = {"id": spec["id"], "document": spec["document"], "kind": spec["kind"]}
        if not path.is_file():
            out.append({**row, "read": False, "why_not": "the document is not in the tree"})
            continue
        data = path.read_bytes()
        text = data.decode("utf-8")
        named_run = _one(spec["run_id_pattern"], text)
        named_commit = _one(spec["run_commit_pattern"], text)
        observed = _one(spec["observed_pattern"], text)
        not_observed = _one(spec["not_observed_pattern"], text)
        if not (named_run and named_commit and observed and not_observed):
            out.append(
                {
                    **row,
                    "document_sha256": _sha(data),
                    "read": False,
                    "why_not": "a pattern does not match the document exactly once",
                }
            )
            continue
        n_observed, n_missing, n_of = int(observed[0]), int(not_observed[0]), int(not_observed[1])
        concerns = named_run[0] == run_id and run_commit.startswith(named_commit[0])
        out.append(
            {
                **row,
                "document_sha256": _sha(data),
                "read": True,
                "names_run": named_run[0],
                "names_run_commit": named_commit[0],
                "concerns_the_committed_report": concerns,
                "control_failures_it_observed": n_observed,
                "control_failures_of_the_report_it_did_not_observe": n_missing,
                "control_failures_it_says_the_report_lists": n_of,
                "its_counts_add_up": n_observed + n_missing == n_of,
                "its_count_of_the_report_is_the_report_s": concerns and n_of == n_control,
                "reproduced_the_control_list": n_missing == 0 and n_observed == n_of,
                "node_ids_in_the_tree": False,
                "limits": spec["limits"],
            }
        )
    return out


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True)


def carried_reports(root: Path = ROOT) -> list[dict]:
    """Every run the branch committed a report of, oldest first, as last committed."""
    log = _git(root, "log", "--reverse", "--format=%H", "--", REPORT_REL)
    if log.returncode != 0:
        raise RuntimeError("no git history to read the carried reports from")
    runs: dict[str, dict] = {}
    for commit in log.stdout.decode().split():
        shown = _git(root, "show", f"{commit}:{REPORT_REL}")
        if shown.returncode != 0:
            continue
        report = json.loads(shown.stdout.decode("utf-8"))
        run = (report.get("run_on") or {}).get("commit")
        if not run or "control_failures_not_counted_as_kills" not in report:
            continue
        runs.pop(run, None)
        runs[run] = {"committed_in": commit, "report_sha256": _sha(shown.stdout), "report": report}
    return list(runs.values())


def _blob(root: Path, commit: str, rel: str) -> str | None:
    got = _git(root, "rev-parse", "--verify", "--quiet", f"{commit}:{rel}")
    return got.stdout.decode().strip() if got.returncode == 0 else None


def _file_of(test: str) -> str:
    return test.split("::", 1)[0]


def _transition(root: Path, a: dict, b: dict) -> dict:
    ra, rb = a["report"], b["report"]
    ca, cb = ra["run_on"]["commit"], rb["run_on"]["commit"]
    old = ra["control_failures_not_counted_as_kills"]
    new = rb["control_failures_not_counted_as_kills"]
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    head = {
        "earlier_run": ca,
        "earlier_report_sha256": a["report_sha256"],
        "earlier_run_id": ra.get("measurement_journal_run_id"),
        "later_run": cb,
        "later_report_sha256": b["report_sha256"],
        "later_run_id": rb.get("measurement_journal_run_id"),
        "control_failures": {
            "earlier": len(old),
            "later": len(new),
            "in_both": len(set(old) & set(new)),
            "only_in_the_later": len(added),
            "only_in_the_earlier": len(removed),
        },
        "same_settings": {
            key: ra.get(key) == rb.get(key)
            for key in ("python", "pytest_processes_at_a_time", "tests_not_run", "mutants_sha256")
        },
    }
    if _git(root, "cat-file", "-e", f"{ca}^{{commit}}").returncode or _git(
        root, "cat-file", "-e", f"{cb}^{{commit}}"
    ).returncode:
        return {**head, "read": False, "why_not": "a run commit is not in this clone"}
    files = Counter(_file_of(t) for t in added)
    per_file = []
    for rel, n in sorted(files.items(), key=lambda kv: (-kv[1], kv[0])):
        blob_a, blob_b = _blob(root, ca, rel), _blob(root, cb, rel)
        per_file.append(
            {
                "file": rel,
                "control_failures_only_in_the_later": n,
                "control_failures_in_the_earlier": sum(_file_of(t) == rel for t in old),
                "file_is_the_same_in_both_run_commits": blob_a is not None and blob_a == blob_b,
                "file_is_in_the_earlier_run_commit": blob_a is not None,
            }
        )
    unchanged = {r["file"] for r in per_file if r["file_is_the_same_in_both_run_commits"]}
    earlier_rows = {r["id"]: r for r in ra["rows"]}
    crossed = sorted(
        {
            (r["id"], t)
            for r in rb["rows"]
            for t in earlier_rows.get(r["id"], {}).get("behaviour_tests_failing", [])
            if t in set(added)
        }
    )
    script_then = _git(root, "show", f"{cb}:scripts/statute_mutants.py")
    return {
        **head,
        "read": True,
        "source_tree_is_the_same_in_both_run_commits": _blob(root, ca, "src") == _blob(root, cb, "src"),
        "files_holding_control_failures_only_in_the_later": len(per_file),
        "of_those_the_same_in_both_run_commits": len(unchanged),
        "control_failures_only_in_the_later_in_files_the_same_in_both_run_commits": sum(
            _file_of(t) in unchanged for t in added
        ),
        "tests_a_row_of_the_earlier_counted_as_a_kill_and_the_later_lists_as_control": [
            {"mutant": mid, "test": test} for mid, test in crossed
        ],
        "script_of_the_later_run_kept_control_output": (
            script_then.returncode == 0 and b"CONTROL_EVIDENCE_SCHEMA" in script_then.stdout
        ),
        "later_report_carries_control_evidence": isinstance(rb.get(sm.CONTROL_EVIDENCE_KEY), dict),
        "per_file": per_file,
    }


def comparison(root: Path = ROOT) -> dict:
    """How the control list moved from each carried report to the next. Describes; derives no cause."""
    if not (root / ".git").exists():
        return {"read": False, "why_not": "this tree has no git history", "transitions": []}
    try:
        runs = carried_reports(root)
    except (RuntimeError, ValueError) as exc:
        return {"read": False, "why_not": str(exc), "transitions": []}
    transitions = [_transition(root, a, b) for a, b in zip(runs, runs[1:], strict=False)]
    return {
        "read": all(t["read"] for t in transitions),
        "what": (
            "each report the branch carried, read against the one before it: the two control "
            "lists as sets, and whether the test files the list grew in differ between the two "
            "run commits. No test is run"
        ),
        "reports_carried": len(runs),
        "transitions": transitions,
    }


def record(root: Path = ROOT) -> dict:
    path = root / REPORT_REL
    data = path.read_bytes()
    report = json.loads(data.decode("utf-8"))
    registered = claims(report, root)
    partial = record_without_history(report, root)
    problems, refusals = partial["evidence_problems"], partial["adoption_refusals"]
    unread = [c["id"] for c in registered if not c["read"]]
    against = [
        c["id"]
        for c in registered
        if c["read"] and c["concerns_the_committed_report"] and not c["reproduced_the_control_list"]
    ]
    if against:
        state = STATE_CONTRADICTED
    elif problems or unread:
        state = STATE_NOT_RETAINED
    else:
        state = STATE_REPRODUCED
    return {
        "schema": SCHEMA,
        "what": (
            "whether the control list of data/manifests/statute_mutants_report.json can be "
            "derived again from files of the tree, whether the run gave it twice, and whether "
            "a registered reproduction stands against it"
        ),
        "written_by": "scripts/statute_control_evidence.py; no mutant planted, no test run",
        "report": {
            "file": REPORT_REL,
            "sha256": _sha(data),
            "run_on": report.get("run_on"),
            "measurement_journal_run_id": report.get("measurement_journal_run_id"),
            "control_failures_not_counted_as_kills": len(
                report.get("control_failures_not_counted_as_kills", [])
            ),
        },
        "states": list(STATES),
        "control_state": state,
        "adoptable": not refusals,
        "adoption_refusals": refusals,
        "required": REQUIRED,
        "evidence_problems": problems,
        "registered_reproductions": registered,
        "comparison": comparison(root),
        "cause": CAUSE,
        "limits": LIMITS,
    }


def adoption_refusals(root: Path = ROOT) -> list[str]:
    """Why the committed report's control cannot be adopted on this tree; empty when it can."""
    path = root / REPORT_REL
    if not path.exists():
        return ["no report file"]
    report = json.loads(path.read_text(encoding="utf-8"))
    doc = record_without_history(report, root)
    return doc["adoption_refusals"]


def record_without_history(report: dict, root: Path = ROOT) -> dict:
    """The adoption part of the record alone: reads files of the tree and no git history."""
    problems = evidence_problems(report, root)
    registered = claims(report, root)
    refusals = []
    if problems:
        refusals.append(
            f"the control list cannot be derived again from the tree ({len(problems)} "
            "requirements unmet); a list that cannot be derived again is not adopted"
        )
    for c in registered:
        if not c["read"]:
            refusals.append(
                f"registered reproduction {c['id']} could not be read; it is not read as agreement"
            )
        elif c["concerns_the_committed_report"] and not c["reproduced_the_control_list"]:
            refusals.append(
                f"registered reproduction {c['id']} names this run and did not reproduce its control list"
            )
    return {"adoption_refusals": refusals, "evidence_problems": problems}


def render(doc: dict) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def status_line(doc: dict) -> str:
    return (
        f"control of the report of {((doc['report'].get('run_on') or {}).get('commit') or 'no commit')[:7]}: "
        f"{doc['control_state']}; adoptable: {str(doc['adoptable']).lower()}; "
        f"{len(doc['evidence_problems'])} evidence requirements unmet. No cause is stated"
    )


def check(root: Path = ROOT, require_reproduced: bool = False) -> int:
    rc = 0
    doc = record(root)
    path = root / RECORD_REL
    if not doc["comparison"]["read"]:
        print(
            f"{RECORD_REL}: not compared, {doc['comparison'].get('why_not') or 'a run commit is not in this clone'}",
            file=sys.stderr,
        )
        rc = 3
    elif not path.exists():
        print(f"{RECORD_REL}: not in the tree: make statute-control-evidence", file=sys.stderr)
        rc = 1
    elif path.read_text(encoding="utf-8") != render(doc):
        print(f"{RECORD_REL} is not what this tree gives: make statute-control-evidence", file=sys.stderr)
        rc = 1
    else:
        print(f"{RECORD_REL} is what this tree gives")
    print(status_line(doc))
    if require_reproduced and not doc["adoptable"]:
        for refusal in doc["adoption_refusals"]:
            print(f"control not adoptable: {refusal}", file=sys.stderr)
        for problem in doc["evidence_problems"]:
            print(f"  unmet: {problem}", file=sys.stderr)
        rc = max(rc, 2)
    return rc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="the record is what the tree gives")
    parser.add_argument(
        "--require-reproduced",
        action="store_true",
        help="with --check: exit 2 unless the control is adoptable",
    )
    parser.add_argument("--status", action="store_true", help="one line; writes nothing")
    args = parser.parse_args()
    if args.status:
        print(status_line(record()))
        return 0
    if args.check:
        return check(ROOT, args.require_reproduced)
    if args.require_reproduced:
        parser.error("--require-reproduced goes with --check")
    doc = record()
    if not doc["comparison"]["read"]:
        print(f"{RECORD_REL}: not written, the history the comparison reads is not here", file=sys.stderr)
        return 3
    (ROOT / RECORD_REL).write_text(render(doc), encoding="utf-8")
    print(f"{RECORD_REL}: {doc['control_state']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
