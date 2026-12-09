#!/usr/bin/env python3
"""The order of an integration: what a commit of the chain gives before the next is made, what
was run on a head before it is pushed, and a record of the commits that are in history failing.

The wave-7 integration merged fifteen lanes one by one. Its merges from D146 to D154 fail
`make test` before a single test runs (one test file does not import), those from D147 to D154
fail the test of the generated-file map, and the head `07abffb` was pushed without a run of
`make validate` and failed in hosted CI (DECISIONS.md D155, D158; wave-7 verifier W7-2). The
commits are pushed and stay as they are. This script does not rewrite one. It does four things.

1. It reads a commit the way `make test` starts: in a scratch clone outside the tree, with the
   `test` recipe of that commit and `--collect-only`. `collects` or `collection_fails`, with
   the files that did not import. `lanes` does it for lane tips before they are merged, `step`
   for one commit after a merge (with lint, named test files and the generated-file audit of
   `scripts/generated_staleness.py`), `chain` for a first-parent chain, as a record.
2. The record of a chain names every commit that does not collect or fails a named test file.
   `skip-list` prints them for `git bisect skip`, and `bisect-run` is a wrapper for
   `git bisect run` that answers 125 (cannot be tested) at such a commit.
3. `record-validate` runs `make validate` on a clean tree and writes a receipt outside the tree:
   commit, tree, exit code, whether the tree was clean before and after, controlled-environment
   capture, and a portable companion binding the receipt and compressed complete log by digest.
   Durable progress is written before the command starts; every attempt has its own immutable log
   name. An interrupted or explicitly timed-out runner is incomplete evidence, never a validation
   failure. `harvest-validate-progress` marks a dead running attempt interrupted without rerunning
   anything. A commit cannot hold a receipt of itself; `adopt-receipts` copies the receipts of
   ancestors, their schema-valid portable companions and compressed logs into the tree later.
4. `pre-push` is a git hook (`install-hook`). A push that updates a ref matching
   `data/integration/push_gate.json` is refused unless a receipt with exit code 0 is of the
   commit pushed. Lane branches are not gated.

    integration_gate.py collect [--commit C]
    integration_gate.py lanes REF [REF ...]
    integration_gate.py step [--commit C] [--probe FILE ...]
    integration_gate.py chain --base A [--head B] --name NAME [--probe FILE ...] [--write]
    integration_gate.py chain-check
    integration_gate.py chain-report
    integration_gate.py merge-validation --base A [--head B] --name NAME [--write]
    integration_gate.py skip-list
    integration_gate.py bisect-run -- COMMAND ...
    integration_gate.py record-validate [--scratch] [--validate-timeout SECONDS]
    integration_gate.py harvest-validate-progress [--commit C]
    integration_gate.py receipt-status [--commit C]
    integration_gate.py adopt-receipts
    integration_gate.py pre-push REMOTE URL        (stdin: the lines git gives a pre-push hook)
    integration_gate.py install-hook | hook-status
    integration_gate.py controls [--write]

Limits, stated once: a hook is local, is not cloned, and `git push --no-verify` goes past it; a
receipt is a file a person can write by hand; collection says a commit can start its tests, not
that they pass. Standard library only: the hook runs with any `python3`.

No model call, no network, no `test_frozen` item.
"""

from __future__ import annotations

import argparse
import datetime
import fnmatch
import gzip
import hashlib
import importlib.util
import io
import json
import os
import platform
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_REL = "scripts/integration_gate.py"
GATE_REL = "data/integration/push_gate.json"
CHAIN_DIR_REL = "data/integration/chains"
RECEIPT_DIR_REL = "data/integration/validate_receipts"
MERGE_VALIDATION_DIR_REL = "data/integration/merge_validation"
CONTROLS_REL = "data/integration/controls.json"
DOC_REL = "docs/INTEGRATION_ORDER.md"
BEGIN = "<!-- BEGIN GENERATED: integration_gate {name} -->"
END = "<!-- END GENERATED: integration_gate {name} -->"
CHAIN_SCHEMA = "contabench.integration_chain.v1"
RECEIPT_SCHEMA = "contabench.validate_receipt.v1"
PROGRESS_SCHEMA = "contabench.validate_receipt_progress.v1"
ENVIRONMENT_SCHEMA = "contabench.validate_receipt_environment.v1"
PORTABLE_SCHEMA = "contabench.validate_receipt_portable.v1"
MERGE_VALIDATION_SCHEMA = "contabench.merge_validation.v1"
RECEIPTS_ENV = "CONTABENCH_VALIDATE_RECEIPTS"
RECEIPT_FORMAT_REVISION = 2
ZERO = "0" * 40
TAIL_LINES = 12
DEFAULT_TIMEOUT = 1800
BISECT_CANNOT_TEST = 125

HOOK_TEXT = """#!/bin/sh
# contabench push gate, written by `scripts/integration_gate.py install-hook`.
# Refuses a push of a gated ref whose commit has no local receipt of the exit condition,
# or whose first-parent merge chain has a merge with no validation receipt at all.
top=$(git rev-parse --show-toplevel) || exit 1
if [ ! -f "$top/scripts/integration_gate.py" ]; then
    echo "push gate: the tree checked out has no scripts/integration_gate.py; nothing is gated" >&2
    exit 0
fi
exec python3 "$top/scripts/integration_gate.py" pre-push "$@"
"""


# ---------------------------------------------------------------- small helpers


def _git_env() -> dict:
    # a hook is started with GIT_DIR and friends set; every call here names its repository
    return {
        k: v
        for k, v in os.environ.items()
        if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX")
    }


def _git(repo: Path, *args: str, check: bool = True) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
        env=_git_env(),
    )
    if check and out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr.strip()}")
    return out.stdout


def render_json(doc) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tool(given: str | None, name: str, python: str | None = None) -> str:
    """An absolute path to a tool: the one given, the one beside the interpreter, the tree's
    `.venv`, or the one on PATH. A relative path with a slash is taken from the tree."""
    if given:
        if os.sep in given:
            return os.path.abspath(os.path.join(ROOT, given))
        return shutil.which(given) or given
    if python:
        beside = Path(python).parent / name
        if beside.exists():
            return str(beside)
    local = ROOT / ".venv" / "bin" / name
    if local.exists():
        return str(local)
    return shutil.which(name) or name


class Tools:
    def __init__(self, python: str | None, pytest: str | None, ruff: str | None) -> None:
        self.python = _tool(python, "python3") if python else sys.executable
        self.pytest = _tool(pytest, "pytest", self.python)
        self.ruff = _tool(ruff, "ruff", self.python)

    def versions(self) -> dict:
        def first_line(cmd: list[str]) -> str:
            try:
                out = subprocess.run(cmd, capture_output=True, text=True, check=False)
            except OSError as exc:
                return f"not runnable: {exc.__class__.__name__}"
            return (
                (out.stdout + out.stderr).strip().splitlines()[0]
                if out.stdout or out.stderr
                else ""
            )

        return {
            "python": first_line([self.python, "-V"]),
            "pytest": first_line([self.pytest, "--version"]),
            "ruff": first_line([self.ruff, "--version"]),
        }


# ---------------------------------------------------------------- a commit in a scratch clone


class Scratch:
    """A clone outside the tree, checked out at one commit at a time."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self.base = Path(tempfile.mkdtemp(prefix="cb_integration_")).resolve()
        self.tree = self.base / "tree"
        subprocess.run(
            ["git", "clone", "-q", "--shared", "--no-checkout", str(repo), str(self.tree)],
            check=True,
            env=_git_env(),
        )

    def checkout(self, commit: str) -> None:
        _git(self.tree, "checkout", "-q", "-f", "--detach", commit)
        _git(self.tree, "clean", "-q", "-fdx")

    def has(self, rel: str) -> bool:
        return (self.tree / rel).exists()

    def make(self, target: str, variables: dict[str, str], timeout: int) -> tuple[int, str]:
        env = {
            k: v
            for k, v in _git_env().items()
            if not k.startswith(("CONTABENCH_", "OPENCODE_", "PYTEST_"))
        }
        env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0", LC_ALL="C.UTF-8")
        for name in ("PYTHONPATH", "MAKEFLAGS", "MFLAGS", "MAKELEVEL"):
            env.pop(name, None)
        cmd = ["make", "-s", "--no-print-directory", target]
        cmd += [f"{k}={v}" for k, v in variables.items()]
        try:
            done = subprocess.run(
                cmd,
                cwd=self.tree,
                env=env,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout,
                check=False,
            )
            rc, text = done.returncode, done.stdout + done.stderr
        except subprocess.TimeoutExpired:
            rc, text = 124, f"timed out after {timeout} s\n"
        text = text.replace(str(self.tree), "<scratch>").replace(str(self.base), "<scratch-base>")
        return rc, text

    def close(self) -> None:
        shutil.rmtree(self.base, ignore_errors=True)


def _has_target(scratch: Scratch, target: str) -> bool:
    mk = scratch.tree / "Makefile"
    if not mk.exists():
        return False
    return (
        re.search(rf"^{re.escape(target)}:(?!=)", mk.read_text("utf-8", "replace"), re.M)
        is not None
    )


def read_collect(scratch: Scratch, tools: Tools, timeout: int) -> dict:
    """`make test` of the commit checked out, stopped after collection."""
    if not _has_target(scratch, "test"):
        return {"state": "no_test_target", "collected": None, "error_files": [], "error_lines": []}
    rc, text = scratch.make(
        "test",
        {
            "PYTEST": f"{tools.pytest} --collect-only -p no:cacheprovider",
            # A collection probe is not a validate execution and writes no testcase rows;
            # the exact JUnit/collection audit would misclassify that expected shape.
            "PYTEST_EXACT_AUDIT": "0",
        },
        timeout,
    )
    lines = text.splitlines()
    error_files = sorted({m.group(1) for ln in lines if (m := re.match(r"^ERROR (\S+)", ln))})
    error_lines: list[str] = []
    for ln in lines:
        if ln.startswith("E  ") and ln.strip() not in error_lines:
            error_lines.append(ln.strip())
    collected = None
    for ln in lines:
        m = re.search(r"\b(\d+) tests? collected\b", ln) or re.search(
            r"\bcollected (\d+) items?\b", ln
        )
        if m:
            collected = int(m.group(1))
    if collected is None:
        per_file = [int(m.group(1)) for ln in lines if (m := re.match(r"^\S+\.py: (\d+)$", ln))]
        collected = sum(per_file) if per_file else None
    row = {
        "state": "collects" if rc == 0 else "collection_fails",
        "collected": collected,
        "error_files": error_files,
        "error_lines": error_lines[:6],
    }
    if rc != 0 and not error_files:
        row["tail"] = lines[-TAIL_LINES:]
    return row


def read_lint(scratch: Scratch, tools: Tools, timeout: int) -> dict:
    if not _has_target(scratch, "lint"):
        return {"state": "no_lint_target"}
    rc, text = scratch.make("lint", {"RUFF": tools.ruff}, timeout)
    row = {"state": "passes" if rc == 0 else "fails"}
    if rc != 0:
        row["tail"] = text.splitlines()[-TAIL_LINES:]
    return row


def read_probe(scratch: Scratch, tools: Tools, rel: str, timeout: int) -> dict:
    """One named test file of the commit, run through the commit's `test` recipe."""
    if not scratch.has(rel):
        return {"path": rel, "state": "absent", "failed": []}
    rc, text = scratch.make(
        "test", {"PYTEST": f"{tools.pytest} -p no:cacheprovider -rfE {rel}"}, timeout
    )
    failed = sorted(
        {m.group(1) for ln in text.splitlines() if (m := re.match(r"^(?:FAILED|ERROR) (\S+)", ln))}
    )
    row = {"path": rel, "state": "passes" if rc == 0 else "fails", "failed": failed}
    if rc != 0 and not failed:
        row["tail"] = text.splitlines()[-TAIL_LINES:]
    return row


def read_commit(
    scratch: Scratch, tools: Tools, repo: Path, commit: str, probes: list[str], timeout: int
) -> dict:
    sha = _git(repo, "rev-parse", f"{commit}^{{commit}}").strip()
    parents = _git(repo, "rev-list", "--parents", "-n", "1", sha).split()[1:]
    scratch.checkout(sha)
    row = {
        "commit": sha,
        "tree": _git(repo, "rev-parse", f"{sha}^{{tree}}").strip(),
        "subject": _git(repo, "log", "-1", "--format=%s", sha).rstrip("\n"),
        "parents": parents,
        "merge": len(parents) > 1,
        "collect": read_collect(scratch, tools, timeout),
        "lint": read_lint(scratch, tools, timeout),
        "probes": [read_probe(scratch, tools, rel, timeout) for rel in probes],
    }
    row["testable"] = row_testable(row)
    return row


def row_testable(row: dict) -> bool:
    """Can a bisection run this commit's tests and believe a failure is the defect looked for?
    Not when the suite does not start, and not when a named test file fails there."""
    return row["collect"]["state"] == "collects" and all(
        p["state"] != "fails" for p in row["probes"]
    )


def row_problems(row: dict) -> list[str]:
    out = []
    if row["collect"]["state"] != "collects":
        out.append("collect: " + row["collect"]["state"])
    if row["lint"]["state"] == "fails":
        out.append("lint: fails")
    out += [f"{p['path']}: fails" for p in row["probes"] if p["state"] == "fails"]
    return out


# ---------------------------------------------------------------- a first-parent chain


def chain(
    repo: Path,
    base: str,
    head: str,
    name: str,
    probes: list[str],
    tools: Tools,
    timeout: int,
    log=None,
) -> dict:
    base_sha = _git(repo, "rev-parse", f"{base}^{{commit}}").strip()
    head_sha = _git(repo, "rev-parse", f"{head}^{{commit}}").strip()
    shas = _git(repo, "rev-list", "--first-parent", "--reverse", f"{base_sha}..{head_sha}").split()
    scratch = Scratch(repo)
    rows = []
    try:
        for sha in [base_sha, *shas]:
            row = read_commit(scratch, tools, repo, sha, probes, timeout)
            if log:
                log(f"{sha[:12]} {'; '.join(row_problems(row)) or 'collects'}")
            rows.append(row)
    finally:
        scratch.close()
    doc = {
        "schema": CHAIN_SCHEMA,
        "what": (
            "One reading of a first-parent chain, base first. Each commit was checked out in a "
            "scratch clone and read with its own Makefile: `make test` stopped after collection, "
            "`make lint`, and each named test file run alone. A commit that does not collect or "
            "fails a named test file is in history as it is; this record is what says so, and "
            "`scripts/integration_gate.py skip-list` prints those commits for `git bisect skip`. "
            "Collection says the suite can start, not that it passes: no commit here was run "
            "through `make validate` by this reading."
        ),
        "name": name,
        "base": base_sha,
        "head": head_sha,
        "commits": len(rows),
        "read_with": {
            **tools.versions(),
            "collect": "make test PYTEST='<pytest> --collect-only -p no:cacheprovider'",
            "lint": "make lint RUFF=<ruff>",
            "probe": "make test PYTEST='<pytest> -p no:cacheprovider -rfE <file>'",
        },
        "probes": list(probes),
        "rows": rows,
    }
    doc["summary"] = chain_summary(doc)
    return doc


def chain_summary(doc: dict) -> dict:
    rows = doc["rows"]
    not_collecting = [r["commit"] for r in rows if r["collect"]["state"] != "collects"]
    not_testable = [r["commit"] for r in rows if not r["testable"]]
    probes = []
    for rel in doc["probes"]:
        failing = [
            r["commit"]
            for r in rows
            for p in r["probes"]
            if p["path"] == rel and p["state"] == "fails"
        ]
        probes.append({"path": rel, "commits_failing": len(failing), "failing": failing})
    runs = []
    start = None
    for i, r in enumerate(rows):
        if not r["testable"] and start is None:
            start = i
        if r["testable"] and start is not None:
            runs.append(
                {
                    "first": rows[start]["commit"],
                    "last": rows[i - 1]["commit"],
                    "commits": i - start,
                    "testable_again_at": r["commit"],
                }
            )
            start = None
    if start is not None:
        runs.append(
            {
                "first": rows[start]["commit"],
                "last": rows[-1]["commit"],
                "commits": len(rows) - start,
                "testable_again_at": None,
            }
        )
    return {
        "commits": len(rows),
        "merges": len([r for r in rows if r["merge"]]),
        "not_collecting": not_collecting,
        "merges_not_collecting": len(
            [r for r in rows if r["merge"] and r["commit"] in not_collecting]
        ),
        "lint_failing": [r["commit"] for r in rows if r["lint"]["state"] == "fails"],
        "probes": probes,
        "not_testable": not_testable,
        "not_testable_runs": runs,
        "head_testable": bool(rows) and rows[-1]["testable"],
    }


def chain_paths(repo: Path) -> list[Path]:
    d = repo / CHAIN_DIR_REL
    return sorted(d.glob("*.json")) if d.is_dir() else []


def load_chains(repo: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in chain_paths(repo)]


def skip_list(repo: Path) -> list[str]:
    seen: list[str] = []
    for doc in load_chains(repo):
        for r in doc["rows"]:
            if not r["testable"] and r["commit"] not in seen:
                seen.append(r["commit"])
    return seen


def has_history(repo: Path, sha: str) -> bool:
    out = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{sha}^{{commit}}"],
        capture_output=True,
        check=False,
        env=_git_env(),
    )
    return out.returncode == 0


def chain_record_problems(repo: Path, doc: dict, rel: str) -> tuple[list[str], bool]:
    """The record against itself and against the history it names. Reruns nothing. The second
    value says whether the history was there to compare."""
    problems = []
    if doc.get("schema") != CHAIN_SCHEMA:
        problems.append(f"{rel}: schema is not {CHAIN_SCHEMA}")
        return problems, False
    rows = doc["rows"]
    if doc["commits"] != len(rows):
        problems.append(f"{rel}: counts {doc['commits']} commits and lists {len(rows)}")
    if rows and (rows[0]["commit"] != doc["base"] or rows[-1]["commit"] != doc["head"]):
        problems.append(f"{rel}: the rows do not run from base to head")
    for r in rows:
        if r["testable"] != row_testable(r):
            problems.append(f"{rel}: {r['commit'][:12]} testable is not what its states give")
        if [p["path"] for p in r["probes"]] != doc["probes"]:
            problems.append(f"{rel}: {r['commit'][:12]} does not hold every probe")
        if r["merge"] != (len(r["parents"]) > 1):
            problems.append(f"{rel}: {r['commit'][:12]} merge flag is not what its parents give")
    for a, b in zip(rows, rows[1:], strict=False):
        if not b["parents"] or b["parents"][0] != a["commit"]:
            problems.append(
                f"{rel}: {b['commit'][:12]} is not a first-parent child of the row before"
            )
    if doc["summary"] != chain_summary(doc):
        problems.append(f"{rel}: the summary is not what the rows give")
    with_history = bool(rows) and all(has_history(repo, r["commit"]) for r in rows)
    if with_history:
        for r in rows:
            sha = r["commit"]
            parents = _git(repo, "rev-list", "--parents", "-n", "1", sha).split()[1:]
            if parents != r["parents"]:
                problems.append(f"{rel}: {sha[:12]} parents are not those of the commit")
            if _git(repo, "rev-parse", f"{sha}^{{tree}}").strip() != r["tree"]:
                problems.append(f"{rel}: {sha[:12]} tree is not that of the commit")
            if _git(repo, "log", "-1", "--format=%s", sha).rstrip("\n") != r["subject"]:
                problems.append(f"{rel}: {sha[:12]} subject is not that of the commit")
        chain_shas = _git(
            repo, "rev-list", "--first-parent", "--reverse", f"{doc['base']}..{doc['head']}"
        ).split()
        if [doc["base"], *chain_shas] != [r["commit"] for r in rows]:
            problems.append(f"{rel}: the rows are not the first-parent chain from base to head")
    return problems, with_history


# ---------------------------------------------------------------- validation of merge heads


def merge_validation_paths(repo: Path) -> list[Path]:
    d = repo / MERGE_VALIDATION_DIR_REL
    return sorted(d.glob("*.json")) if d.is_dir() else []


def load_merge_validations(repo: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in merge_validation_paths(repo)]


def collection_states(repo: Path) -> dict[str, str]:
    """The collection state committed chain records give a commit, first record winning."""
    out: dict[str, str] = {}
    for doc in load_chains(repo):
        for row in doc["rows"]:
            out.setdefault(row["commit"], row["collect"]["state"])
    return out


def committed_receipt_classification(repo: Path, sha: str, command: str) -> dict:
    """What the receipts committed in this tree say of one commit. Runs nothing."""
    path = repo / RECEIPT_DIR_REL / f"{sha}.json"
    if not path.exists():
        return {"kind": "absent", "receipt": None, "rc": None, "detail": "no receipt in the tree"}
    rel = f"{RECEIPT_DIR_REL}/{sha}.json"
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"kind": "receipt_invalid", "receipt": rel, "rc": None, "detail": "not readable"}
    rc = receipt.get("rc") if isinstance(receipt, dict) else None
    if receipt_refusal(repo, sha, repo / RECEIPT_DIR_REL, command) is None:
        return {"kind": "green", "receipt": rel, "rc": rc, "detail": "exit code 0"}
    if receipt_attempt_refusal(repo, sha, repo / RECEIPT_DIR_REL, command) is None:
        return {
            "kind": "failed",
            "receipt": rel,
            "rc": rc,
            "detail": "the run is recorded and did not pass",
        }
    return {
        "kind": "receipt_invalid",
        "receipt": rel,
        "rc": rc,
        "detail": "not a receipt of this commit and tree",
    }


def merge_head_state(receipt: dict, collection: str) -> str:
    """One word for a merge head. Collection failure is not laundered into an absent run:
    when the suite cannot start, that fact is the state even if a failing validate receipt exists."""
    if receipt["kind"] == "green":
        return "validated"
    if collection != "collects" and collection != "not_recorded":
        return "collection_failure"
    if receipt["kind"] == "failed":
        return "validation_failed"
    if receipt["kind"] == "receipt_invalid":
        return "receipt_invalid"
    return "not_validated"


def merge_validation(repo: Path, base: str, head: str, name: str) -> dict:
    """The first-parent merge heads of a chain and the validation evidence committed for them.

    This reads git, committed validate receipts and committed chain records. It does not check a
    merge out again and does not run a test. `validated` means a green validate receipt of the
    exact commit and tree; it does not mean focused tests were once run nearby.
    """
    command = gate_config(repo)["required_command"]
    base_sha = _git(repo, "rev-parse", f"{base}^{{commit}}").strip()
    head_sha = _git(repo, "rev-parse", f"{head}^{{commit}}").strip()
    shas = _git(
        repo, "rev-list", "--first-parent", "--merges", "--reverse", f"{base_sha}..{head_sha}"
    ).split()
    collections = collection_states(repo)
    rows = []
    for sha in shas:
        parents = _git(repo, "rev-list", "--parents", "-n", "1", sha).split()[1:]
        receipt = committed_receipt_classification(repo, sha, command)
        collection = collections.get(sha, "not_recorded")
        rows.append(
            {
                "commit": sha,
                "tree": _git(repo, "rev-parse", f"{sha}^{{tree}}").strip(),
                "parents": parents,
                "subject": _git(repo, "log", "-1", "--format=%s", sha).rstrip("\n"),
                "collection": collection,
                "receipt": receipt,
                "state": merge_head_state(receipt, collection),
            }
        )
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["state"]] = counts.get(row["state"], 0) + 1
    doc = {
        "schema": MERGE_VALIDATION_SCHEMA,
        "what": (
            "The first-parent merge heads of one integration chain and the validation evidence "
            "committed for them. `validated` is a green validate receipt of the exact merge "
            "commit and tree. `collection_failure` is a committed chain record whose collection "
            "state is not `collects`; it is distinct from a validation run that was never made "
            "and from one that ran and failed. `not_validated` means no usable receipt is in "
            "the tree, not that nobody ran anything outside it. This record is derived; it "
            "reruns no check. Strong bisectability is claimed only when every merge head is "
            "validated."
        ),
        "name": name,
        "base": base_sha,
        "head": head_sha,
        "required_command": command,
        "rows": rows,
        "summary": {
            "merge_heads": len(rows),
            "states": counts,
            "validated": counts.get("validated", 0),
            "collection_failures": counts.get("collection_failure", 0),
            "validation_failed": counts.get("validation_failed", 0),
            "not_validated": counts.get("not_validated", 0),
            "strongly_bisectable": bool(rows) and all(r["state"] == "validated" for r in rows),
        },
    }
    return doc


def merge_validation_record_problems(repo: Path, doc: dict, rel: str) -> tuple[list[str], bool]:
    problems = []
    if doc.get("schema") != MERGE_VALIDATION_SCHEMA:
        return [f"{rel}: schema is not {MERGE_VALIDATION_SCHEMA}"], False
    rows = doc.get("rows", [])
    with_history = bool(doc.get("base") and doc.get("head")) and all(
        has_history(repo, x)
        for x in [doc["base"], doc["head"], *[r.get("commit", "") for r in rows]]
    )
    if not with_history:
        return problems, False
    try:
        want = merge_validation(repo, doc["base"], doc["head"], doc["name"])
    except (RuntimeError, KeyError, ValueError) as exc:
        return [f"{rel}: cannot be rebuilt from the history it names: {exc}"], True
    if doc != want:
        problems.append(f"{rel}: not what the committed receipts, chain records and history give")
    return problems, with_history


# ---------------------------------------------------------------- the document


def _short(sha: str | None) -> str:
    return f"`{sha[:7]}`" if sha else "none"


def chain_block(doc: dict) -> str:
    s = doc["summary"]
    lines = [
        f"Chain `{doc['name']}`: {_short(doc['base'])} to {_short(doc['head'])}, "
        f"{s['commits']} commits with the base, {s['merges']} of them merges. "
        f"Read with {doc['read_with']['python']}, {doc['read_with']['pytest']}.",
        "",
        f"- do not collect: {len(s['not_collecting'])} commits, {s['merges_not_collecting']} of them merges",
    ]
    for p in s["probes"]:
        lines.append(f"- fail `{p['path']}`: {p['commits_failing']} commits")
    lines.append(f"- fail lint: {len(s['lint_failing'])} commits")
    lines.append(
        f"- cannot be tested in a bisection (do not collect, or fail a named file): "
        f"{len(s['not_testable'])} commits"
    )
    for run in s["not_testable_runs"]:
        lines.append(
            f"  - {_short(run['first'])} to {_short(run['last'])} (commits: {run['commits']}); "
            f"testable again at {_short(run['testable_again_at'])}"
        )
    lines.append(f"- the head is testable: {'yes' if s['head_testable'] else 'no'}")
    lines += [
        "",
        "| commit | merge | collection | lint | named files | subject |",
        "|---|---|---|---|---|---|",
    ]
    for r in doc["rows"]:
        c = r["collect"]
        if c["state"] == "collects":
            col = f"collects ({c['collected']})"
        else:
            col = c["state"] + (
                ": " + ", ".join(f"`{f}`" for f in c["error_files"]) if c["error_files"] else ""
            )
        named = "; ".join(
            f"`{Path(p['path']).name}` {p['state']}"
            + (f" ({len(p['failed'])})" if p["failed"] else "")
            for p in r["probes"]
        )
        subject = r["subject"] if len(r["subject"]) <= 90 else r["subject"][:87] + "..."
        subject = subject.replace("|", "\\|")
        lines.append(
            f"| `{r['commit'][:7]}` | {'yes' if r['merge'] else 'no'} | {col} | {r['lint']['state']} "
            f"| {named or 'none'} | {subject} |"
        )
    causes: dict[str, list[str]] = {}
    for r in doc["rows"]:
        for ln in r["collect"]["error_lines"]:
            causes.setdefault(ln, []).append(r["commit"][:7])
    if causes:
        lines += ["", "What the collection errors say, and at how many commits:", ""]
        for ln, shas in causes.items():
            lines.append(f"- `{ln}`: {len(shas)} ({shas[0]} to {shas[-1]})")
    failed: dict[str, list[str]] = {}
    for r in doc["rows"]:
        for p in r["probes"]:
            for node in p["failed"]:
                failed.setdefault(node, []).append(r["commit"][:7])
    if failed:
        lines += ["", "Tests of the named files that fail, and at how many commits:", ""]
        for node, shas in failed.items():
            lines.append(f"- `{node}`: {len(shas)} ({shas[0]} to {shas[-1]})")
    return "\n".join(lines)


def chains_block(repo: Path) -> str:
    docs = load_chains(repo)
    if not docs:
        return "No chain record is in the tree."
    return "\n\n".join(chain_block(d) for d in docs)


def receipts_block(repo: Path) -> str:
    d = repo / RECEIPT_DIR_REL
    paths = (
        sorted(p for p in d.glob("*.json") if not p.name.endswith(".portable.json"))
        if d.is_dir()
        else []
    )
    if not paths:
        return (
            "No receipt of `make validate` is in the tree. No run made before this harness left "
            "one, and a commit cannot hold a receipt of itself."
        )
    lines = [
        "| commit | exit code | clean before | clean after | mode | ended |",
        "|---|---|---|---|---|---|",
    ]
    for p in paths:
        r = json.loads(p.read_text(encoding="utf-8"))
        lines.append(
            f"| `{r['commit'][:7]}` | {r['rc']} | {'yes' if r['clean_before'] else 'no'} | "
            f"{'yes' if r['clean_after'] else 'no'} | {r['mode']} | {r['ended_utc']} |"
        )
    return "\n".join(lines)


def merge_validations_block(repo: Path) -> str:
    docs = load_merge_validations(repo)
    if not docs:
        return "No merge-validation record is in the tree."
    blocks = []
    for doc in docs:
        s = doc["summary"]
        lines = [
            f"Merge-validation record `{doc['name']}`: {_short(doc['base'])} to {_short(doc['head'])}. "
            f"Strongly bisectable under this record: {'yes' if s['strongly_bisectable'] else 'no'}.",
            "",
            "| merge | state | collection | receipt rc | subject |",
            "|---|---|---|---|---|",
        ]
        for row in doc["rows"]:
            rc = row["receipt"]["rc"]
            subject = row["subject"] if len(row["subject"]) <= 90 else row["subject"][:87] + "..."
            lines.append(
                f"| `{row['commit'][:7]}` | {row['state']} | {row['collection']} | "
                f"{rc if rc is not None else 'none'} | {subject.replace('|', chr(92) + '|')} |"
            )
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def replace_block(text: str, name: str, body: str) -> str:
    begin, end = BEGIN.format(name=name), END.format(name=name)
    if begin not in text or end not in text:
        raise RuntimeError(f"{DOC_REL}: no block {name}")
    head, rest = text.split(begin, 1)
    _, tail = rest.split(end, 1)
    return f"{head}{begin}\n{body}\n{end}{tail}"


def doc_with_blocks(repo: Path) -> str:
    text = (repo / DOC_REL).read_text(encoding="utf-8")
    text = replace_block(text, "chains", chains_block(repo))
    text = replace_block(text, "merge-validations", merge_validations_block(repo))
    return replace_block(text, "receipts", receipts_block(repo))


# ---------------------------------------------------------------- hosted runs beside a chain


def hosted_rows(repo: Path, doc: dict) -> list[dict]:
    """What the tree holds of a hosted run of each commit, read now and stored nowhere: a file
    that kept it would go stale at the next fetch of the ledger (DECISIONS.md D138)."""
    ev = repo / "data/manifests/ci_evidence"
    ledger, claims = {}, {}
    if (ev / "runs_ledger.json").exists():
        for run in json.loads((ev / "runs_ledger.json").read_text("utf-8"))["runs"]:
            ledger.setdefault(run["head_sha"], []).append(run)
    if (ev / "prose_claims.json").exists():
        for c in json.loads((ev / "prose_claims.json").read_text("utf-8"))["claims"]:
            claims.setdefault(c["head_sha"], []).append(c)
    out = []
    for r in doc["rows"]:
        sha = r["commit"]
        runs = [
            {
                "run_id": run["id"],
                "conclusion": run["conclusion"],
                "kind": "observation" if (ev / sha).is_dir() else "ledger_row",
            }
            for run in ledger.get(sha, [])
        ]
        seen = {x["run_id"] for x in runs}
        runs += [
            {
                "run_id": c["run_id"],
                "conclusion": c["claimed_conclusion"],
                "kind": "typed_claim",
                "claimed_in": c["claimed_in"],
            }
            for c in claims.get(sha, [])
            if c["run_id"] not in seen
        ]
        receipt = repo / RECEIPT_DIR_REL / f"{sha}.json"
        out.append(
            {
                "commit": sha,
                "testable": r["testable"],
                "hosted_runs": runs,
                "validate_receipt_in_tree": receipt.exists(),
            }
        )
    return out


# ---------------------------------------------------------------- receipts of the exit condition


class ValidateRunInterrupted(RuntimeError):
    """The local validate runner was interrupted; this is not a validation failure."""

    def __init__(self, signal_name: str) -> None:
        super().__init__(signal_name)
        self.signal_name = signal_name


class ValidateRunTimeout(RuntimeError):
    """The caller's explicit validate time bound was reached; this is not a validation failure."""

    def __init__(self, seconds: int) -> None:
        super().__init__(f"validate timeout after {seconds} seconds")
        self.seconds = seconds


def write_json_atomic(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(render_json(doc))
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# ----------------------------- receipt environment and portable provenance


CONTROLLED_ENV_NAMES = {
    "PATH",
    "HOME",
    "TMPDIR",
    "TEMP",
    "TMP",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TZ",
    "USER",
    "LOGNAME",
    "SHELL",
    "TERM",
    "XDG_CACHE_HOME",
    "XDG_CONFIG_HOME",
    "XDG_DATA_HOME",
    "SYSTEMROOT",
    "COMSPEC",
    "PATHEXT",
    "WINDIR",
}
CONTROLLED_ENV_FIXED = {
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONHASHSEED": "0",
    "PYTHONNOUSERSITE": "1",
    "LC_ALL": "C.UTF-8",
    # The hosted workflow validates with PYTEST_WORKERS=auto. Fixing the same
    # test-scheduling value here keeps a local receipt feasible on the shared
    # machine while the exact JUnit/collection audit still requires every node
    # exactly once. The value is disclosed in fixed_values and cannot be
    # silently varied by the agent environment.
    "PYTEST_WORKERS": "auto",
}
SENSITIVE_ENV_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH")
AGENT_ENV_PREFIXES = ("CONTABENCH_", "OPENCODE_", "PYTEST_", "GIT_")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def controlled_validate_environment(base_env: dict[str, str]) -> tuple[dict[str, str], dict]:
    """The bounded process environment a receipt may describe without copying secrets.

    Only operational variables are passed. Values are never written to the receipt. This is a
    controlled boundary, not a sterile one: the executable and installed-package environment
    still come from the machine that recorded the receipt.
    """
    env = {name: base_env[name] for name in sorted(CONTROLLED_ENV_NAMES) if name in base_env}
    env["PATH"] = base_env.get("PATH") or os.defpath
    env.update(CONTROLLED_ENV_FIXED)
    inherited_names = set(base_env)
    passed_inherited = inherited_names & set(env)
    dropped = inherited_names - passed_inherited
    sensitive_dropped = sum(
        any(marker in name.upper() for marker in SENSITIVE_ENV_MARKERS) for name in dropped
    )
    agent_dropped = sum(name.startswith(AGENT_ENV_PREFIXES) for name in dropped)
    control = {
        "kind": "controlled_allowlist_not_sterile",
        "passed_variable_names": sorted(env),
        "fixed_values": dict(CONTROLLED_ENV_FIXED),
        "values_recorded": False,
        "inherited_variable_count": len(inherited_names),
        "inherited_variables_passed_count": len(passed_inherited),
        "dropped_variable_count": len(dropped),
        "sensitive_named_dropped_count": sensitive_dropped,
        "agent_or_test_prefixed_dropped_count": agent_dropped,
        "dropped_variable_names_recorded": False,
        "meaning": (
            "the validate process received only the named operational variables plus fixed "
            "Python/locale/test-scheduling settings; inherited values, including any secret values, are not evidence content"
        ),
    }
    return env, control


def _path_is_under(path: Path, base: Path) -> bool:
    try:
        path.relative_to(base)
        return True
    except ValueError:
        return False


def tool_location_class(executable: str, repo: Path) -> str:
    try:
        path = Path(executable).resolve()
        root = repo.resolve()
    except OSError:
        return "unresolved"
    if _path_is_under(path, root / ".venv"):
        return "recorder_tree_virtualenv"
    if _path_is_under(path, root):
        return "recorder_checkout"
    if str(path).startswith(("/usr/", "/bin/", "/opt/homebrew/", "/Library/")):
        return "system_tool"
    return "outside_recorder_checkout"


def executable_digest(executable: str) -> dict:
    try:
        data = Path(executable).read_bytes()
    except OSError as exc:
        return {"sha256": None, "bytes": None, "error": exc.__class__.__name__}
    return {"sha256": sha256_bytes(data), "bytes": len(data), "error": None}


def python_distribution_fingerprint(python: str) -> dict:
    code = (
        "import hashlib,importlib.metadata as m,json;"
        "rows=sorted((str(d.metadata.get('Name') or '').lower(),str(d.version or '')) "
        "for d in m.distributions());"
        "text=json.dumps(rows,separators=(',',':'),ensure_ascii=True);"
        "print(hashlib.sha256(text.encode()).hexdigest(),len(rows))"
    )
    try:
        done = subprocess.run(
            [python, "-c", code], capture_output=True, text=True, timeout=15, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"sha256": None, "distribution_count": None, "error": exc.__class__.__name__}
    parts = done.stdout.strip().split()
    if done.returncode != 0 or len(parts) != 2:
        return {"sha256": None, "distribution_count": None, "error": "not runnable"}
    return {"sha256": parts[0], "distribution_count": int(parts[1]), "error": None}


def tool_detail(name: str, executable: str, version: str, repo: Path) -> dict:
    digest = executable_digest(executable)
    return {
        "name": name,
        "version_output_first_line": version,
        "executable_location_class": tool_location_class(executable, repo),
        "executable_path_recorded": False,
        "executable_sha256": digest["sha256"],
        "executable_bytes": digest["bytes"],
        "executable_digest_error": digest["error"],
    }


def validate_environment_capture(
    repo: Path, tools: Tools, mode: str, env: dict[str, str], env_control: dict
) -> dict:
    versions = tools.versions()
    source = (
        {
            "class": "scratch_clone_exact_git_tree",
            "exact_git_tree": True,
            "working_tree_might_contain_ignored_files": False,
        }
        if mode == "scratch_clone"
        else {
            "class": "in_place_clean_worktree",
            "exact_git_tree": True,
            "working_tree_might_contain_ignored_files": True,
        }
    )
    toolchain = (
        {
            "class": "recorder_tools_injected_into_scratch_clone",
            "fresh_environment_constructed": False,
            "integrator_tool_environment_used": True,
        }
        if mode == "scratch_clone"
        else {
            "class": "recorder_or_tree_tools_in_place",
            "fresh_environment_constructed": False,
            "integrator_tool_environment_used": True,
        }
    )
    return {
        "schema": ENVIRONMENT_SCHEMA,
        "captured_utc": _now(),
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python_implementation": platform.python_implementation(),
            "hostname_recorded": False,
            "username_recorded": False,
        },
        "tools": {
            "python": tool_detail("python", tools.python, versions["python"], repo),
            "pytest": tool_detail("pytest", tools.pytest, versions["pytest"], repo),
            "ruff": tool_detail("ruff", tools.ruff, versions["ruff"], repo),
        },
        "python_distributions": python_distribution_fingerprint(tools.python),
        "environment_control": env_control,
        "boundary": {
            "source": source,
            "toolchain": toolchain,
            "scratch_is_not_sterile": True,
            "sterile_environment": False,
            "not_sterile_because": [
                "the compiler/interpreter, pytest, ruff and installed distributions are host or recorder tools, not freshly constructed inside the scratch clone",
                "a controlled environment allowlist is not a clean-room operating system, container, hosted runner or cryptographic witness",
                "in-place mode can also be influenced by ignored files even when git porcelain is clean",
            ],
        },
    }


def validate_log_path(out_dir: Path, sha: str, attempt_number: int) -> Path:
    """The create-only log path of one exact validate attempt.

    Attempt numbers are allocated monotonically in the progress document, so a later attempt
    never reuses the path an earlier timeout or interruption row names. A pre-repair
    `<sha>.log` left by wave-18 is outside this namespace and remains untouched as historical
    evidence.
    """
    if int(attempt_number) < 1:
        raise RuntimeError("validate attempt numbers start at 1")
    return out_dir / f"{sha}.attempt-{int(attempt_number)}.log"


def compressed_validate_log_path(out_dir: Path, sha: str, attempt: int) -> Path:
    if int(attempt) < 1:
        raise RuntimeError("validate attempt numbers start at 1")
    return out_dir / f"{sha}.attempt-{int(attempt)}.log.gz"


def portable_usage_controls() -> dict:
    return {
        "evidence_class": "local_noncryptographic_controlled_environment",
        "may_be_used_for": [
            "corroborating that one local controlled-environment process completed the exact command on the exact commit/tree named",
            "a local preflight precondition when the raw receipt hash, commit, tree, command, clean flags and exit code are independently checked",
        ],
        "may_not_be_used_for": [
            "hosted validation or any interpreter-matrix claim",
            "cryptographic authenticity or non-repudiation",
            "a sterile, clean-room, fresh-uv or independent-toolchain claim",
            "validation of a descendant, ancestor other than the commit named, or current HEAD merely because HEAD is nearby",
            "turning an interrupted or timed-out earlier attempt into either a pass or a completed validation failure",
        ],
        "independent_verifier_required_checks": [
            "recompute the raw receipt and compressed-log digests from the bytes consumed",
            "decompress the portable log and compare its uncompressed digest, byte count and line count",
            "require the compressed-log artifact to use the flat <commit>.attempt-<N>.log.gz name and never a path",
            "bind commit and tree with git rather than trusting filenames or prose",
            "read scratch_clone as exact source-tree checkout plus recorder tools, never as a sterile environment",
            "treat absence of a portable package in a fresh clone as absence of portable evidence, not as proof that no local run happened",
        ],
    }


def deterministic_gzip(data: bytes) -> bytes:
    """Canonical gzip bytes for a portable artifact: no name, zero mtime, fixed header."""
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=out, compresslevel=9, mtime=0) as gz:
        gz.write(data)
    return out.getvalue()


def write_portable_validate_receipt(
    out_dir: Path,
    receipt_path: Path,
    receipt: dict,
    log_path: Path,
    progress_file: Path,
) -> Path:
    """Write the portable provenance companion of one local receipt.

    The companion is still not cryptographic evidence. It makes the byte bindings, environment
    boundary and consumption rules portable so a descendant or verifier does not have to infer
    them from a machine-local `.git` file name.
    """
    log_bytes = log_path.read_bytes()
    compressed = deterministic_gzip(log_bytes)
    attempt = int(receipt["progress"]["attempt"])
    compressed_path = compressed_validate_log_path(out_dir, receipt["commit"], attempt)
    compressed_path.write_bytes(compressed)
    sanitized = json.loads(json.dumps(receipt))
    raw = receipt_path.read_bytes()
    package = {
        "schema": PORTABLE_SCHEMA,
        "what": (
            "Portable provenance for one local validate receipt: byte digests, a compressed "
            "complete log artifact, environment capture and consumption controls. It is not "
            "hosted, cryptographic or sterile-environment evidence."
        ),
        "created_utc": _now(),
        "commit": receipt["commit"],
        "tree": receipt["tree"],
        "command": receipt["command"],
        "rc": receipt["rc"],
        "mode": receipt["mode"],
        "writer": {
            "script": SCRIPT_REL,
            "script_sha256": sha256_file(Path(__file__).resolve()),
            "receipt_format_revision": receipt.get("receipt_format_revision", 1),
        },
        "raw_receipt": {
            "file_name": f"{receipt['commit']}.json",
            "sha256": sha256_bytes(raw),
            "bytes": len(raw),
            "sanitized_copy": sanitized,
            "redactions": [
                "the receipt stores the progress file as a receipt-directory-relative symbolic path, so no machine-local path needs redaction",
                "the tail is an excerpt only; the compressed log artifact is the complete output evidence",
            ],
        },
        "log": {
            "attempt": attempt,
            "uncompressed_file_name": log_path.name,
            "portable_file_name": compressed_path.name,
            "compression": "canonical gzip: no filename, compresslevel=9, mtime=0",
            "uncompressed_sha256": sha256_bytes(log_bytes),
            "uncompressed_bytes": len(log_bytes),
            "uncompressed_lines": len(log_bytes.splitlines()),
            "compressed_sha256": sha256_bytes(compressed),
            "compressed_bytes": len(compressed),
            "complete_output": True,
        },
        "progress": {
            "schema": PROGRESS_SCHEMA,
            "file_sha256": sha256_file(progress_file),
            "attempt": attempt,
            "interrupted_attempts_before_this_one": receipt["progress"][
                "interrupted_attempts_before_this_one"
            ],
            "machine_local_path_recorded": False,
        },
        "environment": receipt.get("environment"),
        "usage_controls": portable_usage_controls(),
        "noncryptographic": True,
        "hosted_evidence": False,
        "sterile_environment": False,
    }
    path = out_dir / f"{receipt['commit']}.portable.json"
    write_json_atomic(path, package)
    return path


def pid_start_time(pid: int) -> str | None:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    try:
        after_comm = stat.rsplit(")", 1)[1].split()
        return after_comm[19]
    except (IndexError, ValueError):
        return None


def process_identity_matches(pid: object, started: object) -> bool:
    try:
        number = int(pid)
    except (TypeError, ValueError):
        return False
    if number <= 0 or started in (None, ""):
        return False
    return pid_start_time(number) == str(started)


def validate_progress_path(out_dir: Path, sha: str) -> Path:
    # Keep progress outside the flat receipt glob: `<sha>.json` remains exclusively a completed
    # validate receipt, never a partial artifact.
    return out_dir / "progress" / f"{sha}.json"


def initial_validate_progress(repo: Path, sha: str, tree: str, command: str) -> dict:
    return {
        "schema": PROGRESS_SCHEMA,
        "what": (
            "Durable local progress state for exact unsegmented `make validate` attempts. "
            "It distinguishes a stopped or timed-out runner from a completed validation "
            "failure. It is not a validate receipt and is never read as a pass."
        ),
        "commit": sha,
        "tree": tree,
        "command": command,
        "repo": str(repo.resolve()),
        "state": "no_attempt",
        "current_attempt": None,
        "attempts": [],
        "resume_semantics": {
            "exact_unsegmented_validate_resumable": False,
            "reason": (
                "`make validate` enters pytest as one monolithic test process; this progress "
                "record cannot truthfully restart that process at its last test. A new exact "
                "attempt must start validate from the beginning and prior interrupted attempts "
                "remain recorded."
            ),
            "resumable_supplementary_mechanism": (
                "make segmented-validate / segmented-validate-resume; supplementary only, "
                "never a validate receipt or push-gate evidence"
            ),
        },
        "limits": [
            "a running row with a dead recorded process is harvested as an unobserved interruption; the exact signal or killer is not inferred",
            "output progress is the validate output observed by this runner, not independent proof of pytest internals",
            "attempt logs are durable create-only files, but the directory is operator-writable and not cryptographic authenticity",
            "the file is provenance a person can edit, not cryptographic authenticity",
        ],
    }


def load_validate_progress(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) and doc.get("schema") == PROGRESS_SCHEMA else None


def harvest_validate_progress(repo: Path, out_dir: Path, sha: str) -> tuple[dict | None, bool, str]:
    """Make an already dead unobserved runner explicit without rerunning validation.

    Returns (document, changed, state). A live recorded runner is not touched. A completed
    document is already harvested. This is evidence bookkeeping only: it never writes a
    validate receipt, never retries a failed run, and never turns interruption into failure.
    """
    del repo  # the commit/tree binding is checked by readers of the document, not by process state
    path = validate_progress_path(out_dir, sha)
    doc = load_validate_progress(path)
    if doc is None:
        return None, False, "absent"
    changed = False
    live = False
    for attempt in doc.get("attempts", []):
        if attempt.get("state") != "running":
            continue
        if process_identity_matches(attempt.get("pid"), attempt.get("pid_start_time")):
            live = True
            continue
        attempt["state"] = "interrupted"
        attempt["ended_utc"] = _now()
        attempt["interruption"] = {
            "kind": "unobserved_interruption",
            "detail": (
                "harvest found the recorded runner process absent or reused; the exact "
                "signal, cancellation source or machine stop is unknown"
            ),
        }
        changed = True
    attempts = doc.get("attempts", [])
    latest = attempts[-1] if attempts else {}
    if live:
        doc["state"] = "running"
    elif latest.get("state") == "finished":
        # Earlier interrupted attempts remain in history without erasing the fact that the
        # latest exact attempt completed. The receipt itself still decides pass/failure.
        doc["state"] = "completed"
    elif latest.get("state") == "interrupted":
        if doc.get("state") == "running":
            changed = True
        doc["state"] = "interrupted"
        doc["incomplete_reason"] = (
            "no exact validate attempt completed after the latest interruption"
        )
    elif latest.get("state") == "timeout":
        doc["state"] = "timeout"
    if changed:
        doc["updated_utc"] = _now()
        write_json_atomic(path, doc)
    return doc, changed, str(doc.get("state", "unknown"))


def begin_validate_progress(
    repo: Path, out_dir: Path, sha: str, tree: str, command: str, mode: str
) -> tuple[dict, Path, int]:
    path = validate_progress_path(out_dir, sha)
    doc = load_validate_progress(path)
    if doc is None:
        doc = initial_validate_progress(repo, sha, tree, command)
    if doc.get("commit") != sha or doc.get("tree") != tree or doc.get("command") != command:
        raise RuntimeError(
            "the existing validate progress file names another commit, tree or command; "
            "refusing to blend evidence"
        )
    for attempt in doc.get("attempts", []):
        if attempt.get("state") == "running":
            if process_identity_matches(attempt.get("pid"), attempt.get("pid_start_time")):
                raise RuntimeError(
                    f"another exact validate runner for {sha[:12]} is active as pid "
                    f"{attempt.get('pid')}; harvest or wait rather than blending attempts"
                )
            attempt["state"] = "interrupted"
            attempt["ended_utc"] = _now()
            attempt["interruption"] = {
                "kind": "unobserved_interruption",
                "detail": "a later attempt found the recorded runner process absent or reused",
            }
    number = max([int(a.get("attempt", 0)) for a in doc.get("attempts", [])] or [0]) + 1
    attempt = {
        "attempt": number,
        "state": "running",
        "mode": mode,
        "started_utc": _now(),
        "log": str(validate_log_path(out_dir, sha, number)),
        "pid": os.getpid(),
        "pid_start_time": pid_start_time(os.getpid()),
        "progress": {
            "log_lines": 0,
            "log_bytes": 0,
            "last_output_line": None,
            "last_output_utc": None,
            "progress_write_interval_seconds": 1,
        },
    }
    doc.setdefault("attempts", []).append(attempt)
    doc["current_attempt"] = number
    doc["state"] = "running"
    doc["updated_utc"] = _now()
    write_json_atomic(path, doc)
    return doc, path, number


def current_validate_attempt(doc: dict, number: int) -> dict:
    for attempt in reversed(doc.get("attempts", [])):
        if attempt.get("attempt") == number:
            return attempt
    raise RuntimeError("the current validate attempt is absent from its progress document")


def finish_validate_progress(
    path: Path,
    doc: dict,
    number: int,
    state: str,
    **fields,
) -> None:
    attempt = current_validate_attempt(doc, number)
    attempt["state"] = state
    attempt["ended_utc"] = _now()
    attempt.update(fields)
    doc["state"] = {
        "finished": "completed",
        "interrupted": "interrupted",
        "timeout": "timeout",
    }.get(state, state)
    doc["updated_utc"] = _now()
    write_json_atomic(path, doc)


def terminate_process_tree(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        proc.wait()


def open_validate_log(log_path: Path):
    """Open one validate log create-only, before the validate process is allowed to start."""
    return open(log_path, "x", encoding="utf-8", buffering=1)


def stream_validate_process(
    proc: subprocess.Popen,
    log,
    progress_doc: dict,
    progress_path: Path,
    attempt_number: int,
    timeout_seconds: int | None,
) -> int:
    """Stream validate output to a durable log while maintaining throttled progress state."""
    lines: queue.Queue[tuple[str, str | None]] = queue.Queue()

    def pump() -> None:
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                lines.put(("line", line))
        except Exception as exc:  # pragma: no cover - defensive; the runner must not hide it
            lines.put(("pump_error", str(exc)))
        finally:
            lines.put(("end", None))

    threading.Thread(target=pump, daemon=True).start()
    deadline = (
        time.monotonic() + timeout_seconds
        if timeout_seconds is not None and timeout_seconds > 0
        else None
    )
    last_write = 0.0
    attempt = current_validate_attempt(progress_doc, attempt_number)
    saw_end = False
    try:
        with log:
            while not saw_end:
                try:
                    kind, value = lines.get(timeout=0.1)
                except queue.Empty:
                    kind, value = "tick", None
                if kind == "line" and value is not None:
                    sys.stdout.write(value)
                    sys.stdout.flush()
                    log.write(value)
                    log.flush()
                    progress = attempt["progress"]
                    progress["log_lines"] += 1
                    progress["log_bytes"] += len(value.encode("utf-8", errors="replace"))
                    progress["last_output_line"] = value.rstrip("\r\n")[-500:]
                    progress["last_output_utc"] = _now()
                    now_mono = time.monotonic()
                    if now_mono - last_write >= 1.0:
                        progress_doc["updated_utc"] = _now()
                        write_json_atomic(progress_path, progress_doc)
                        last_write = now_mono
                elif kind == "pump_error":
                    raise RuntimeError(f"could not read validate output: {value}")
                elif kind == "end":
                    saw_end = True
                if deadline is not None and time.monotonic() >= deadline and proc.poll() is None:
                    terminate_process_tree(proc)
                    raise ValidateRunTimeout(int(timeout_seconds or 0))
            return proc.wait()
    except (KeyboardInterrupt, ValidateRunInterrupted) as exc:
        terminate_process_tree(proc)
        name = exc.signal_name if isinstance(exc, ValidateRunInterrupted) else "SIGINT"
        raise ValidateRunInterrupted(name) from exc
    except BaseException:
        if proc.poll() is None:
            terminate_process_tree(proc)
        raise


def receipts_dir(repo: Path) -> Path:
    given = os.environ.get(RECEIPTS_ENV)
    if given:
        return Path(given)
    common = _git(repo, "rev-parse", "--git-common-dir").strip()
    return (repo / common).resolve() / "contabench" / "validate_receipts"


def gate_config(repo: Path) -> dict:
    return json.loads((repo / GATE_REL).read_text(encoding="utf-8"))


def _porcelain(repo: Path) -> str:
    return _git(repo, "status", "--porcelain", "--untracked-files=all")


def record_validate(
    repo: Path,
    tools: Tools | None,
    scratch_mode: bool,
    out_dir: Path,
    commit: str = "HEAD",
    validate_timeout: int | None = None,
) -> dict:
    """Run the exit condition on one commit and write the receipt. In place the commit must be
    HEAD: the tree must be clean, and whether it is clean afterwards is recorded. In a scratch
    clone an ancestor or other commit present in the repository is read exactly, not the working
    tree; this is how a later descendant backfills the receipt of a merge head without moving
    its own HEAD.

    Durable progress is written before the command starts. A stopped runner is incomplete
    evidence, never a validation failure; the exact unsegmented command cannot resume inside
    pytest, so a later attempt is explicitly a new attempt while the interrupted one remains
    recorded."""
    if validate_timeout is not None and validate_timeout <= 0:
        raise RuntimeError("validate timeout must be positive when given")
    command = gate_config(repo)["required_command"]
    sha = _git(repo, "rev-parse", f"{commit}^{{commit}}").strip()
    head = _git(repo, "rev-parse", "HEAD").strip()
    if not scratch_mode and sha != head:
        raise RuntimeError(
            "an in-place receipt can be of HEAD only; use --scratch --commit to read another "
            "commit without moving this checkout"
        )
    tree = _git(repo, "rev-parse", f"{sha}^{{tree}}").strip()
    clean_before = _porcelain(repo) == ""
    if not scratch_mode and not clean_before:
        raise RuntimeError(
            "the working tree is not the commit (git status --porcelain is not empty); commit or "
            "set aside the changes, or use --scratch to read the commit alone"
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    argv = command.split()
    scratch = None
    cwd = repo
    env, env_control = controlled_validate_environment(_git_env())
    mode = "scratch_clone" if scratch_mode else "in_place"
    if scratch_mode:
        assert tools is not None
        scratch = Scratch(repo)
        scratch.checkout(sha)
        cwd = scratch.tree
        argv += [f"PYTHON={tools.python}", f"PYTEST={tools.pytest}", f"RUFF={tools.ruff}"]
        clean_before = True
    progress_doc, progress_file, attempt_number = begin_validate_progress(
        repo, out_dir, sha, tree, command, mode
    )
    log_path = Path(current_validate_attempt(progress_doc, attempt_number)["log"])
    capture_tools = tools or Tools(None, None, None)
    environment = validate_environment_capture(repo, capture_tools, mode, env, env_control)
    started = _now()

    def term_handler(signum, frame) -> None:  # noqa: ARG001
        raise ValidateRunInterrupted(signal.Signals(signum).name)

    old_term = signal.signal(signal.SIGTERM, term_handler)
    log = None
    try:
        try:
            # Reserve the immutable attempt log before validation can start. If this create-only
            # open fails, no validate process runs and the pre-existing bytes are left exactly as
            # they were.
            log = open_validate_log(log_path)
            proc = subprocess.Popen(
                argv,
                cwd=cwd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                start_new_session=True,
            )
            rc = stream_validate_process(
                proc, log, progress_doc, progress_file, attempt_number, validate_timeout
            )
        except ValidateRunTimeout as exc:
            finish_validate_progress(
                progress_file,
                progress_doc,
                attempt_number,
                "timeout",
                timeout={
                    "seconds": exc.seconds,
                    "meaning": "the runner's explicit bound was reached; this is incomplete evidence, not a validation failure",
                },
                log=str(log_path),
            )
            raise
        except ValidateRunInterrupted as exc:
            finish_validate_progress(
                progress_file,
                progress_doc,
                attempt_number,
                "interrupted",
                interruption={"kind": "observed_signal", "signal": exc.signal_name},
                log=str(log_path),
            )
            raise
        except FileExistsError:
            finish_validate_progress(
                progress_file,
                progress_doc,
                attempt_number,
                "interrupted",
                interruption={
                    "kind": "log_path_collision",
                    "detail": (
                        "the create-only immutable validate log path already existed; "
                        "no validate process was started and the existing bytes were not opened"
                    ),
                    "validation_failure": False,
                },
                log=str(log_path),
                log_written=False,
            )
            raise
        except Exception as exc:
            if log is not None and not log.closed:
                log.close()
            finish_validate_progress(
                progress_file,
                progress_doc,
                attempt_number,
                "interrupted",
                interruption={
                    "kind": "runner_error",
                    "error_type": exc.__class__.__name__,
                    "validation_failure": False,
                },
                log=str(log_path),
            )
            raise
        if scratch is not None:
            clean_after = _porcelain(scratch.tree) == ""
            head_after = _git(scratch.tree, "rev-parse", "HEAD").strip()
        else:
            clean_after = _porcelain(repo) == ""
            head_after = _git(repo, "rev-parse", "HEAD").strip()
    finally:
        signal.signal(signal.SIGTERM, old_term)
        if scratch is not None:
            scratch.close()
    finish_validate_progress(
        progress_file,
        progress_doc,
        attempt_number,
        "finished",
        rc=rc,
        log=str(log_path),
    )
    tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-TAIL_LINES:]
    tail = [ln.replace(str(cwd), "<tree>") for ln in tail]
    receipt = {
        "schema": RECEIPT_SCHEMA,
        "what": (
            "One local run of the exit condition on one commit, written by "
            "scripts/integration_gate.py record-validate. Not a hosted run and not an "
            "observation of one; one machine, one interpreter."
        ),
        "receipt_format_revision": RECEIPT_FORMAT_REVISION,
        "evidence_class": "local_noncryptographic_controlled_environment",
        "hosted_evidence": False,
        "cryptographic_authenticity": False,
        "sterile_environment": False,
        "commit": sha,
        "tree": tree,
        "command": command,
        "rc": rc,
        "mode": mode,
        "clean_before": clean_before,
        "clean_after": clean_after and head_after == sha,
        "python": capture_tools.versions()["python"] if scratch_mode else _make_python(repo),
        "environment": environment,
        "started_utc": started,
        "ended_utc": _now(),
        "tail": tail,
        "progress": {
            "file": f"progress/{sha}.json",
            "machine_local_path_recorded": False,
            "attempt": attempt_number,
            "schema": PROGRESS_SCHEMA,
            "interrupted_attempts_before_this_one": len(
                [
                    a
                    for a in progress_doc.get("attempts", [])
                    if a.get("attempt") != attempt_number and a.get("state") == "interrupted"
                ]
            ),
        },
    }
    receipt_path = out_dir / f"{sha}.json"
    write_json_atomic(receipt_path, receipt)
    write_portable_validate_receipt(out_dir, receipt_path, receipt, log_path, progress_file)
    return receipt


def _make_python(repo: Path) -> str:
    """The interpreter the Makefile of the tree would pick, by its own rule."""
    local = repo / ".venv" / "bin" / "python"
    py = str(local) if local.exists() else (shutil.which("python3") or "python3")
    try:
        out = subprocess.run([py, "-V"], capture_output=True, text=True, check=False)
        return (out.stdout + out.stderr).strip()
    except OSError:
        return "not runnable"


def receipt_overclaim_refusal(r: dict) -> str | None:
    """Why a receipt's own evidence-class fields make it unsafe to consume.

    Legacy revision-1 receipts carry none of these fields and remain consumable for exactly
    their old narrow meaning. When the fields are present they may never promote the file to
    hosted, cryptographic or sterile evidence.
    """
    revision = r.get("receipt_format_revision", 1)
    if not isinstance(revision, int) or revision < 1:
        return "the receipt format revision is not a positive integer"
    if revision > RECEIPT_FORMAT_REVISION:
        return "the receipt format revision is newer than this reader"
    if r.get("hosted_evidence") is True:
        return "the receipt claims to be hosted evidence"
    if r.get("cryptographic_authenticity") is True:
        return "the receipt claims cryptographic authenticity"
    if r.get("sterile_environment") is True:
        return "the receipt claims a sterile environment"
    if (
        "evidence_class" in r
        and r.get("evidence_class") != "local_noncryptographic_controlled_environment"
    ):
        return "the receipt names an evidence class outside the local noncryptographic one"
    if revision >= 2:
        if (
            r.get("hosted_evidence") is not False
            or r.get("cryptographic_authenticity") is not False
            or r.get("sterile_environment") is not False
        ):
            return "a revision-2 receipt does not explicitly keep hosted, cryptographic and sterile claims false"
        if r.get("evidence_class") != "local_noncryptographic_controlled_environment":
            return "a revision-2 receipt does not name the local noncryptographic controlled-environment class"
        if not isinstance(r.get("environment"), dict):
            return "a revision-2 receipt has no controlled-environment capture"
    env = r.get("environment")
    if env is not None:
        if not isinstance(env, dict) or env.get("schema") != ENVIRONMENT_SCHEMA:
            return "the environment capture is not a validate-receipt environment capture"
        if env.get("environment_control", {}).get("values_recorded") is not False:
            return "the environment capture records inherited environment values"
        if env.get("boundary", {}).get("sterile_environment") is not False:
            return "the environment capture does not keep scratch distinct from sterile"
    return None


def receipt_document_refusal(
    repo: Path, sha: str, r: dict, command: str, require_green: bool = True
) -> str | None:
    """Why one validate-receipt document is not faithful evidence of this commit."""
    if not isinstance(r, dict) or r.get("schema") != RECEIPT_SCHEMA:
        return "the receipt is not a validate receipt"
    overclaim = receipt_overclaim_refusal(r)
    if overclaim is not None:
        return overclaim
    if r.get("commit") != sha:
        return "the receipt names another commit"
    if r.get("tree") != _git(repo, "rev-parse", f"{sha}^{{tree}}").strip():
        return "the receipt names another tree"
    if r.get("command") != command:
        return f"the receipt is of `{r.get('command')}`, not `{command}`"
    if not isinstance(r.get("rc"), int):
        return "the receipt records no exit code"
    if require_green and r.get("rc") != 0:
        return f"the run ended with exit code {r.get('rc')}"
    if r.get("clean_before") is not True:
        return "the tree was not clean when the run started"
    if r.get("clean_after") is not True:
        return "the run left the tree changed"
    return None


def receipt_refusal(
    repo: Path, sha: str, out_dir: Path, command: str, require_green: bool = True
) -> str | None:
    """Why the receipt of this commit does not let it be pushed; None when it does."""
    path = out_dir / f"{sha}.json"
    if not path.exists():
        return "no receipt of this commit"
    try:
        r = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "the receipt is not readable"
    return receipt_document_refusal(repo, sha, r, command, require_green)


def receipt_attempt_refusal(repo: Path, sha: str, out_dir: Path, command: str) -> str | None:
    """Whether a faithful receipt of the required run exists, whatever its exit code.

    The merge-chain rule is a rule against *unvalidated* merges. A non-zero receipt is not a
    pass and is classified as `validation_failed` in the committed record; it is still evidence
    that the exact merge head was independently read instead of skipped.
    """
    return receipt_refusal(repo, sha, out_dir, command, require_green=False)


def committed_receipt_attempt_refusal(repo: Path, head: str, sha: str, command: str) -> str | None:
    """Whether the commit being pushed carries a faithful receipt of an earlier merge.

    A merge cannot carry a receipt of itself. It can be validated locally before the push, and a
    descendant can then carry that receipt. Reading the pushed commit's tree lets a fresh clone use
    the adopted committed evidence instead of depending on files left in one operator clone.
    """
    rel = f"{RECEIPT_DIR_REL}/{sha}.json"
    out = subprocess.run(
        ["git", "-C", str(repo), "show", f"{head}:{rel}"],
        capture_output=True,
        text=True,
        check=False,
        env=_git_env(),
    )
    if out.returncode != 0:
        return "no committed receipt of this merge in the commit pushed"
    try:
        r = json.loads(out.stdout)
    except ValueError:
        return "the committed receipt is not readable"
    return receipt_document_refusal(repo, sha, r, command, require_green=False)


def merge_chain_push_problems(
    repo: Path, sha: str, remote_ref: str, cfg: dict, out_dir: Path
) -> list[str]:
    """Unvalidated first-parent merge heads a push would publish, under the configured policy.

    The policy starts at a recorded integration base. It asks for a faithful receipt of every
    merge after it, whatever the receipt's exit code; the pushed head itself still needs a green
    receipt under the rule of `gated_refs`. No history is rewritten and no red state is hidden.
    """
    policy = cfg.get("merge_validation") or {}
    patterns = policy.get("gated_refs") or []
    if not any(fnmatch.fnmatchcase(remote_ref, g.get("pattern", "")) for g in patterns):
        return []
    since = policy.get("since")
    if not since:
        return ["the merge-validation policy names no base"]
    if not has_history(repo, since):
        return [f"the merge-validation base {since[:12]} is not in this clone"]
    base_inside = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", since, sha],
        check=False,
        env=_git_env(),
    )
    if base_inside.returncode != 0:
        return [f"the merge-validation base {since[:12]} is not an ancestor of {sha[:12]}"]
    merges = _git(repo, "rev-list", "--first-parent", "--merges", f"{since}..{sha}").split()
    problems = []
    for merge in merges:
        why = receipt_attempt_refusal(repo, merge, out_dir, cfg["required_command"])
        if why is not None:
            why = committed_receipt_attempt_refusal(repo, sha, merge, cfg["required_command"])
        if why is not None:
            problems.append(f"merge {merge[:12]} has no faithful validation receipt: {why}")
    return problems


def pre_push(repo: Path, lines: list[str], out_dir: Path) -> tuple[int, list[str]]:
    """The decision of the hook for the refs git is about to update."""
    cfg = gate_config(repo)
    messages = []
    refused = False
    for line in lines:
        parts = line.split()
        if len(parts) != 4:
            continue
        _local_ref, local_sha, remote_ref, _remote_sha = parts
        pattern = next(
            (
                g["pattern"]
                for g in cfg["gated_refs"]
                if fnmatch.fnmatchcase(remote_ref, g["pattern"])
            ),
            None,
        )
        if pattern is None:
            messages.append(f"push gate: {remote_ref} is not gated")
            continue
        if local_sha == ZERO:
            messages.append(f"push gate: {remote_ref} is deleted, not updated; nothing to hold")
            continue
        sha = _git(repo, "rev-parse", f"{local_sha}^{{commit}}").strip()
        why = receipt_refusal(repo, sha, out_dir, cfg["required_command"])
        merge_problems = merge_chain_push_problems(repo, sha, remote_ref, cfg, out_dir)
        if why is None and not merge_problems:
            messages.append(
                f"push gate: {remote_ref} at {sha[:12]}: `{cfg['required_command']}` passed on it"
            )
        else:
            refused = True
            if why is not None:
                messages.append(
                    f"push gate: REFUSED {remote_ref} at {sha[:12]} (gated by {pattern}): {why}. "
                    f"Check that commit out and run `make validate-receipt`."
                )
            for problem in merge_problems:
                messages.append(
                    f"push gate: REFUSED {remote_ref} at {sha[:12]}: {problem}. "
                    "Check the merge out and run `make validate-receipt`; a non-zero exit code "
                    "is recorded as a failure, but no receipt is an unvalidated merge."
                )
    return (1 if refused else 0), messages


def hook_path(repo: Path) -> Path:
    out = _git(repo, "rev-parse", "--git-path", "hooks/pre-push").strip()
    return (repo / out).resolve()


def hook_state(repo: Path) -> str:
    path = hook_path(repo)
    if not path.exists():
        return "not_installed"
    if path.read_text(encoding="utf-8", errors="replace") != HOOK_TEXT:
        return "another_hook"
    return "installed" if os.access(path, os.X_OK) else "not_executable"


def install_hook(repo: Path) -> str:
    state = hook_state(repo)
    if state == "another_hook":
        raise RuntimeError(
            f"{hook_path(repo)} exists and is not this hook; it is left as it is. Call "
            f'`python3 scripts/integration_gate.py pre-push "$@"` from it by hand.'
        )
    path = hook_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HOOK_TEXT, encoding="utf-8")
    path.chmod(0o755)
    return state


def adopt_receipts(repo: Path, out_dir: Path) -> list[str]:
    """Copy into the tree the receipts of commits that are ancestors of HEAD (never of HEAD)."""
    head = _git(repo, "rev-parse", "HEAD").strip()
    adopted = []
    if not out_dir.is_dir():
        return adopted
    dest = repo / RECEIPT_DIR_REL
    for path in sorted(out_dir.glob("*.json")):
        if path.name.endswith(".portable.json"):
            continue
        sha = path.stem
        if sha == head or not has_history(repo, sha):
            continue
        anc = subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", sha, head],
            check=False,
            env=_git_env(),
        )
        if anc.returncode != 0:
            continue
        cfg = gate_config(repo)
        r = json.loads(path.read_text(encoding="utf-8"))
        if (
            r.get("schema") != RECEIPT_SCHEMA
            or r.get("commit") != sha
            or r.get("command") != cfg["required_command"]
        ):
            continue
        if receipt_overclaim_refusal(r) is not None:
            continue
        dest.mkdir(parents=True, exist_ok=True)
        text = render_json(r)
        if not (dest / path.name).exists() or (dest / path.name).read_text("utf-8") != text:
            (dest / path.name).write_text(text, encoding="utf-8")
            adopted.append(sha)

    # Portable companions are evidence packaging, not receipts accepted by the push gate. Copy
    # one only beside the exact raw receipt it binds; a mismatch is left outside rather than
    # silently blended into the tree.
    for package_path in sorted(out_dir.glob("*.portable.json")):
        sha = package_path.name[: -len(".portable.json")]
        if sha == head or not has_history(repo, sha):
            continue
        anc = subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", sha, head],
            check=False,
            env=_git_env(),
        )
        if anc.returncode != 0:
            continue
        raw_path = out_dir / f"{sha}.json"
        if not raw_path.exists() or not (dest / f"{sha}.json").exists():
            continue
        try:
            package = json.loads(package_path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if package.get("schema") != PORTABLE_SCHEMA or package.get("commit") != sha:
            continue
        raw_info = package.get("raw_receipt", {})
        if raw_info.get("sha256") != sha256_file(raw_path):
            continue
        try:
            raw_receipt = json.loads(raw_path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if not portable_package_matches_raw(package, raw_receipt):
            continue
        log = package.get("log", {})
        log_name = log.get("portable_file_name")
        if not portable_log_name_valid(sha, log):
            continue
        compressed = out_dir / str(log_name)
        if not compressed.exists() or not portable_compressed_log_valid(
            log, compressed.read_bytes()
        ):
            continue
        if not portable_package_boundary_valid(package):
            continue
        dest.mkdir(parents=True, exist_ok=True)
        text = render_json(package)
        if (
            not (dest / package_path.name).exists()
            or (dest / package_path.name).read_text("utf-8") != text
        ):
            (dest / package_path.name).write_text(text, encoding="utf-8")
        data = compressed.read_bytes()
        if not (dest / str(log_name)).exists() or (dest / str(log_name)).read_bytes() != data:
            (dest / str(log_name)).write_bytes(data)
    return adopted


def portable_compressed_log_valid(log: dict, compressed: bytes) -> bool:
    """Whether compressed bytes are exactly the complete-log artifact the package names."""
    if sha256_bytes(compressed) != log.get("compressed_sha256"):
        return False
    if len(compressed) != log.get("compressed_bytes"):
        return False
    try:
        uncompressed = gzip.decompress(compressed)
    except OSError:
        return False
    return (
        sha256_bytes(uncompressed) == log.get("uncompressed_sha256")
        and len(uncompressed) == log.get("uncompressed_bytes")
        and len(uncompressed.splitlines()) == log.get("uncompressed_lines")
        and log.get("complete_output") is True
    )


def portable_package_boundary_valid(package: dict) -> bool:
    """The non-overclaiming boundary a companion must keep before adoption copies it."""
    env = package.get("environment")
    control = env.get("environment_control", {}) if isinstance(env, dict) else {}
    boundary = env.get("boundary", {}) if isinstance(env, dict) else {}
    return (
        package.get("noncryptographic") is True
        and package.get("hosted_evidence") is not True
        and package.get("sterile_environment") is not True
        and package.get("usage_controls", {}).get("evidence_class")
        == "local_noncryptographic_controlled_environment"
        and isinstance(env, dict)
        and env.get("schema") == ENVIRONMENT_SCHEMA
        and control.get("kind") == "controlled_allowlist_not_sterile"
        and control.get("values_recorded") is False
        and control.get("dropped_variable_names_recorded") is False
        and boundary.get("sterile_environment") is False
        and boundary.get("scratch_is_not_sterile") is True
    )


def portable_package_matches_raw(package: dict, raw: dict) -> bool:
    """Whether the companion restates exactly a well-formed revision-2 raw receipt."""
    try:
        from scripts.validation_receipt_shape import (
            portable_package_shape_problems,
            revision2_raw_shape_problems,
        )
    except ModuleNotFoundError:  # importlib direct-file loading in tests
        shape_spec = importlib.util.spec_from_file_location(
            "_validation_receipt_shape", Path(__file__).with_name("validation_receipt_shape.py")
        )
        assert shape_spec is not None and shape_spec.loader is not None
        shape_module = importlib.util.module_from_spec(shape_spec)
        shape_spec.loader.exec_module(shape_module)
        portable_package_shape_problems = shape_module.portable_package_shape_problems
        revision2_raw_shape_problems = shape_module.revision2_raw_shape_problems

    if revision2_raw_shape_problems(raw) or portable_package_shape_problems(package):
        return False
    if raw.get("receipt_format_revision") != RECEIPT_FORMAT_REVISION:
        return False
    if type(raw.get("rc")) is not int:
        return False
    if raw.get("mode") not in {"scratch_clone", "in_place"}:
        return False
    if raw.get("clean_before") is not True or raw.get("clean_after") is not True:
        return False
    for key in ("commit", "tree", "command", "rc", "mode"):
        if package.get(key) != raw.get(key):
            return False
    progress = raw.get("progress", {})
    if (
        progress.get("file") != f"progress/{raw.get('commit')}.json"
        or progress.get("machine_local_path_recorded") is not False
        or progress.get("schema") != PROGRESS_SCHEMA
        or type(progress.get("attempt")) is not int
        or progress.get("attempt", 0) < 1
        or type(progress.get("interrupted_attempts_before_this_one")) is not int
        or progress.get("interrupted_attempts_before_this_one", -1) < 0
    ):
        return False
    if type(package.get("rc")) is not int:
        return False
    package_progress = package.get("progress", {})
    package_log = package.get("log", {})
    if (
        type(package_progress.get("attempt")) is not int
        or type(package_progress.get("interrupted_attempts_before_this_one")) is not int
        or package_progress.get("interrupted_attempts_before_this_one", -1) < 0
        or type(package_log.get("attempt")) is not int
    ):
        return False
    sanitized = json.loads(json.dumps(raw))
    return (
        package.get("raw_receipt", {}).get("sanitized_copy") == sanitized
        and package.get("environment") == raw.get("environment")
        and package.get("log", {}).get("attempt") == progress.get("attempt")
        and package.get("progress", {}).get("attempt") == progress.get("attempt")
        and package.get("progress", {}).get("schema") == progress.get("schema")
        and package.get("progress", {}).get("machine_local_path_recorded")
        == progress.get("machine_local_path_recorded")
        and package.get("progress", {}).get("interrupted_attempts_before_this_one")
        == progress.get("interrupted_attempts_before_this_one")
        and package.get("writer", {}).get("receipt_format_revision")
        == raw.get("receipt_format_revision")
    )


def portable_log_name_valid(sha: str, log: dict) -> bool:
    """The one safe companion-log name a portable package may name.

    The name is a flat artifact beside the package, never a path: this keeps committed-tree and
    independent-verifier reads inside the receipt directory and binds it to the recorded attempt.
    """
    name = log.get("portable_file_name")
    if not isinstance(name, str):
        return False
    match = re.fullmatch(r"([0-9a-f]{40})\.attempt-([1-9][0-9]*)\.log\.gz", name)
    if match is None or match.group(1) != sha:
        return False
    return type(log.get("attempt")) is int and int(match.group(2)) == log.get("attempt")


def receipt_tree_problems(repo: Path) -> list[str]:
    problems = []
    d = repo / RECEIPT_DIR_REL
    paths = sorted(d.glob("*.json")) if d.is_dir() else []
    for path in paths:
        if path.name.endswith(".portable.json"):
            continue
        rel = f"{RECEIPT_DIR_REL}/{path.name}"
        r = json.loads(path.read_text(encoding="utf-8"))
        if r.get("schema") != RECEIPT_SCHEMA or r.get("commit") != path.stem:
            problems.append(f"{rel}: not a receipt of the commit it is named for")
            continue
        overclaim = receipt_overclaim_refusal(r)
        if overclaim is not None:
            problems.append(f"{rel}: {overclaim}")
        if has_history(repo, path.stem):
            if _git(repo, "rev-parse", f"{path.stem}^{{tree}}").strip() != r.get("tree"):
                problems.append(f"{rel}: the tree is not that of the commit")
            if _git(repo, "rev-parse", "HEAD").strip() == path.stem:
                problems.append(f"{rel}: a commit cannot hold a receipt of itself")

    for package_path in paths:
        if not package_path.name.endswith(".portable.json"):
            continue
        rel = f"{RECEIPT_DIR_REL}/{package_path.name}"
        sha = package_path.name[: -len(".portable.json")]
        try:
            package = json.loads(package_path.read_text(encoding="utf-8"))
        except ValueError:
            problems.append(f"{rel}: not readable")
            continue
        if package.get("schema") != PORTABLE_SCHEMA or package.get("commit") != sha:
            problems.append(f"{rel}: not a portable receipt package of the commit it is named for")
            continue
        raw_path = d / f"{sha}.json"
        if not raw_path.exists():
            problems.append(f"{rel}: the raw receipt it binds is absent")
        else:
            if package.get("raw_receipt", {}).get("sha256") != sha256_file(raw_path):
                problems.append(
                    f"{rel}: the raw-receipt digest does not match the committed receipt"
                )
            try:
                raw_receipt = json.loads(raw_path.read_text(encoding="utf-8"))
            except ValueError:
                raw_receipt = None
            if raw_receipt is None or not portable_package_matches_raw(package, raw_receipt):
                problems.append(
                    f"{rel}: the package does not exactly restate the revision-2 raw receipt"
                )
        if (
            package.get("noncryptographic") is not True
            or package.get("hosted_evidence") is not False
            or package.get("sterile_environment") is not False
        ):
            problems.append(f"{rel}: the package overstates or omits its evidence boundary")
        if (
            package.get("usage_controls", {}).get("evidence_class")
            != "local_noncryptographic_controlled_environment"
        ):
            problems.append(f"{rel}: the consumption controls are absent or another class")
        if has_history(repo, sha) and _git(
            repo, "rev-parse", f"{sha}^{{tree}}"
        ).strip() != package.get("tree"):
            problems.append(f"{rel}: the tree is not that of the commit")
        log = package.get("log", {})
        log_name = log.get("portable_file_name")
        if not portable_log_name_valid(sha, log):
            problems.append(
                f"{rel}: the compressed-log name does not safely bind the commit and attempt"
            )
            continue
        compressed_path = d / str(log_name)
        if not compressed_path.exists():
            problems.append(f"{rel}: the compressed complete-log artifact is absent")
        else:
            compressed = compressed_path.read_bytes()
            if sha256_bytes(compressed) != log.get("compressed_sha256"):
                problems.append(f"{rel}: the compressed-log digest does not match")
            try:
                uncompressed = gzip.decompress(compressed)
            except OSError:
                problems.append(f"{rel}: the compressed-log artifact does not decompress")
            else:
                if sha256_bytes(uncompressed) != log.get("uncompressed_sha256"):
                    problems.append(f"{rel}: the uncompressed-log digest does not match")
                if len(uncompressed) != log.get("uncompressed_bytes"):
                    problems.append(f"{rel}: the uncompressed-log byte count does not match")
    return problems


# ---------------------------------------------------------------- planted cases


class Toy:
    """A scripted repository under a temporary directory: a Makefile with `test`, `lint` and
    `validate`, a copy of this script and of the gate file, lanes and merges."""

    ENV = {
        "GIT_AUTHOR_NAME": "toy",
        "GIT_AUTHOR_EMAIL": "toy@example.invalid",
        "GIT_COMMITTER_NAME": "toy",
        "GIT_COMMITTER_EMAIL": "toy@example.invalid",
        "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
        "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
    }
    MAKEFILE = (
        "PYTEST ?= pytest\nRUFF ?= true\n"
        "test:\n\tPYTHONPATH=src $(PYTEST) -q\n"
        "lint:\n\t$(RUFF) --version > /dev/null\n"
        "validate:\n\tsh validate.sh\n"
    )

    def __init__(self) -> None:
        self.base = Path(tempfile.mkdtemp(prefix="cb_integration_toy_")).resolve()
        self.repo = self.base / "repo"
        self.remote = self.base / "remote.git"
        self.receipts = self.base / "receipts"
        self.repo.mkdir()
        self.env = {**_git_env(), **self.ENV}
        self.env.pop(RECEIPTS_ENV, None)
        self.git("init", "-q", "-b", "main")
        self.run(["git", "init", "-q", "--bare", str(self.remote)], cwd=self.base)
        self.git("remote", "add", "origin", str(self.remote))
        self.write("Makefile", self.MAKEFILE)
        self.write("validate.sh", "exit 0\n")
        self.write("pyproject.toml", '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
        self.write("tests/test_a.py", "def test_a():\n    assert True\n")
        self.write("value.txt", "good\n")
        self.write(".gitignore", "__pycache__/\n.pytest_cache/\n")
        self.write(SCRIPT_REL, (ROOT / SCRIPT_REL).read_text(encoding="utf-8"))
        self.write(
            "scripts/validation_receipt_shape.py",
            (ROOT / "scripts/validation_receipt_shape.py").read_text(encoding="utf-8"),
        )
        self.write(GATE_REL, (ROOT / GATE_REL).read_text(encoding="utf-8"))
        self.commit("base")
        # The real gate names the wave-8 base by hash. The toy cannot know its root hash before
        # the root exists, so the same file is copied first and only its base hash is substituted
        # in a second commit; everything below that base is then inside the merge-chain rule.
        cfg = json.loads((self.repo / GATE_REL).read_text(encoding="utf-8"))
        cfg["merge_validation"]["since"] = self.git("rev-parse", "HEAD")
        self.write(GATE_REL, render_json(cfg))
        self.commit("the toy merge-validation base is named")

    def run(
        self,
        argv: list[str],
        cwd: Path | None = None,
        stdin: str | None = None,
        extra_env: dict | None = None,
    ) -> subprocess.CompletedProcess:
        env = {**self.env, RECEIPTS_ENV: str(self.receipts), **(extra_env or {})}
        return subprocess.run(
            argv,
            cwd=cwd or self.repo,
            env=env,
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )

    def git(self, *args: str) -> str:
        out = self.run(["git", *args])
        if out.returncode != 0:
            raise RuntimeError(f"toy git {' '.join(args)}: {out.stderr.strip()}")
        return out.stdout.strip()

    def write(self, rel: str, text: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def gate(self, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
        return self.run([sys.executable, str(self.repo / SCRIPT_REL), *args], stdin=stdin)

    def close(self) -> None:
        shutil.rmtree(self.base, ignore_errors=True)


def controls() -> dict:
    """Planted cases. Each row says what was planted, what was expected and whether it held."""
    rows: list[dict] = []

    def case(name: str, expected, got) -> None:
        rows.append({"name": name, "expected": expected, "got": got, "held": expected == got})

    toy = Toy()
    try:
        base = toy.git("rev-parse", "HEAD")
        # two lanes; the second adds a test file that does not import
        toy.git("checkout", "-q", "-b", "lane-one")
        toy.write("tests/test_one.py", "def test_one():\n    assert True\n")
        toy.commit("lane one")
        toy.git("checkout", "-q", "-b", "lane-two", base)
        toy.write(
            "tests/test_two.py",
            "import module_that_is_nowhere\n\n\ndef test_two():\n    assert True\n",
        )
        toy.write("validate.sh", "exit 3\n")
        toy.commit("lane two")
        toy.git("checkout", "-q", "main")
        toy.git("merge", "-q", "--no-ff", "-m", "merge lane one", "lane-one")
        good_merge = toy.git("rev-parse", "HEAD")
        toy.git("merge", "-q", "--no-ff", "-m", "merge lane two", "lane-two")
        bad_merge = toy.git("rev-parse", "HEAD")
        # a defect is planted while the suite cannot start, and the import is repaired after it
        toy.write("value.txt", "bad\n")
        planted = toy.commit("the planted defect")
        toy.write("tests/test_two.py", "def test_two():\n    assert True\n")
        toy.write("validate.sh", "exit 0\n")
        repaired = toy.commit("repair the import")
        toy.write(
            "tests/test_value.py",
            "def test_value():\n    assert open('value.txt').read() == 'good\\n'\n",
        )
        head = toy.commit("a test of the value, which fails")

        tools = Tools(None, None, None)
        done = toy.gate("lanes", "lane-one", "lane-two")
        case(
            "a lane tip that does not collect is named before it is merged",
            {"rc": 2, "named": ["lane-two"]},
            {
                "rc": done.returncode,
                "named": [
                    ln.split()[1]
                    for ln in done.stdout.splitlines()
                    if ln.startswith("collection_fails")
                ],
            },
        )

        doc = chain(toy.repo, base, head, "toy", ["tests/test_value.py"], tools, 600)
        short = {
            base: "base",
            bad_merge: "merge_two",
            planted: "planted",
            repaired: "repaired",
            head: "head",
        }
        case(
            "the chain names the merge that does not collect and the commit that repairs it",
            ["merge_two", "planted"],
            [short.get(s, "other") for s in doc["summary"]["not_collecting"]],
        )
        case(
            "the collection error names the file",
            ["tests/test_two.py"],
            next(r for r in doc["rows"] if r["commit"] == bad_merge)["collect"]["error_files"],
        )
        case(
            "a named test file that is absent is absent, and fails where it fails",
            ["absent", "absent", "absent", "absent", "absent", "fails"],
            [r["probes"][0]["state"] for r in doc["rows"]],
        )
        case(
            "a head that fails a named file is not testable", False, doc["summary"]["head_testable"]
        )
        problems, with_history = chain_record_problems(toy.repo, doc, "toy")
        case(
            "the record of the chain holds against the history",
            {"problems": [], "history": True},
            {"problems": problems, "history": with_history},
        )
        forged = json.loads(json.dumps(doc))
        forged["rows"][2]["collect"]["state"] = "collects"
        problems, _ = chain_record_problems(toy.repo, forged, "toy")
        case("a row edited by hand to collect is refused", True, bool(problems))
        dropped = json.loads(json.dumps(doc))
        del dropped["rows"][2]
        dropped["commits"] -= 1
        dropped["summary"] = chain_summary(dropped)
        problems, _ = chain_record_problems(toy.repo, dropped, "toy")
        case("a record with a commit of the chain left out is refused", True, bool(problems))

        # bisection: the record is in the tree, and git bisect run skips what cannot be tested
        doc_no_probe = chain(toy.repo, base, repaired, "toy", [], tools, 600)
        toy.write(f"{CHAIN_DIR_REL}/toy.json", render_json(doc_no_probe))
        toy.write("check_value.sh", "grep -q good value.txt\n")
        tip = toy.commit("record of the chain")
        done = toy.gate("skip-list")
        case(
            "skip-list prints the commits that do not collect",
            ["merge_two", "planted"],
            [short.get(s, "other") for s in done.stdout.split()],
        )
        # the wrapper, the check and the record are read from outside the tree: the commits
        # being bisected do not hold the record
        shutil.copy(ROOT / SCRIPT_REL, toy.base / "gate.py")
        shutil.copy(toy.repo / "check_value.sh", toy.base / "check_value.sh")
        (toy.base / "chains").mkdir()
        shutil.copy(toy.repo / CHAIN_DIR_REL / "toy.json", toy.base / "chains" / "toy.json")
        toy.git("bisect", "start", tip, base)
        done = toy.run(
            [
                "git",
                "bisect",
                "run",
                sys.executable,
                str(toy.base / "gate.py"),
                "bisect-run",
                "--chains",
                str(toy.base / "chains"),
                "--",
                "sh",
                str(toy.base / "check_value.sh"),
            ]
        )
        out = done.stdout
        toy.git("bisect", "reset")
        case(
            "git bisect run with the wrapper skips the commits that cannot be tested and says "
            "the defect is among them and the first testable bad commit",
            {"only_skipped_left": True, "planted_named": True, "repair_named": True},
            {
                "only_skipped_left": "only 'skip'ped commits left to test" in out.lower()
                or "only skipped commits left to test" in out.lower(),
                "planted_named": planted in out,
                "repair_named": repaired in out,
            },
        )

        # the push gate
        gated = "refs/heads/contabench-wave9-integrated"

        def push_line(sha: str, ref: str = gated) -> str:
            return f"refs/heads/main {sha} {ref} {ZERO}\n"

        def decide(sha: str, ref: str = gated) -> int:
            return toy.gate(
                "pre-push", "origin", str(toy.remote), stdin=push_line(sha, ref)
            ).returncode

        case("a gated ref with no receipt is refused", 1, decide(tip))
        case("a lane branch is not gated", 0, decide(tip, "refs/heads/contabench-wave9/some-lane"))
        case("a tag is gated", 1, decide(tip, "refs/tags/prereg-v1"))
        done = toy.gate(
            "pre-push", "origin", str(toy.remote), stdin=f"(delete) {ZERO} {gated} {tip}\n"
        )
        case("deleting a gated ref is not a push of a commit", 0, done.returncode)

        toy.write("untracked.txt", "x\n")
        done = toy.gate("record-validate")
        case(
            "record-validate refuses a tree that is not the commit, and writes no receipt",
            {"rc": 2, "receipt": False},
            {"rc": done.returncode, "receipt": (toy.receipts / f"{tip}.json").exists()},
        )
        (toy.repo / "untracked.txt").unlink()

        done = toy.gate("record-validate")
        case(
            "record-validate on a clean tree writes a receipt with exit code 0",
            {"rc": 0, "receipt_rc": 0},
            {
                "rc": done.returncode,
                "receipt_rc": json.loads((toy.receipts / f"{tip}.json").read_text())["rc"]
                if (toy.receipts / f"{tip}.json").exists()
                else None,
            },
        )
        first_receipt = json.loads((toy.receipts / f"{tip}.json").read_text())
        first_portable_path = toy.receipts / f"{tip}.portable.json"
        first_portable = (
            json.loads(first_portable_path.read_text()) if first_portable_path.exists() else {}
        )
        first_log_gz = toy.receipts / first_portable.get("log", {}).get(
            "portable_file_name", "absent"
        )
        case(
            "a revision-2 receipt carries controlled environment capture without a sterile claim",
            {
                "revision": 2,
                "schema": True,
                "values": False,
                "sterile": False,
                "scratch_not_sterile": True,
            },
            {
                "revision": first_receipt.get("receipt_format_revision"),
                "schema": first_receipt.get("environment", {}).get("schema") == ENVIRONMENT_SCHEMA,
                "values": first_receipt.get("environment", {})
                .get("environment_control", {})
                .get("values_recorded"),
                "sterile": first_receipt.get("environment", {})
                .get("boundary", {})
                .get("sterile_environment"),
                "scratch_not_sterile": first_receipt.get("environment", {})
                .get("boundary", {})
                .get("scratch_is_not_sterile"),
            },
        )
        case(
            "record-validate writes a portable package binding the raw receipt and compressed complete log",
            {"schema": True, "raw_digest": True, "log_gz": True, "noncryptographic": True},
            {
                "schema": first_portable.get("schema") == PORTABLE_SCHEMA,
                "raw_digest": first_portable.get("raw_receipt", {}).get("sha256")
                == sha256_file(toy.receipts / f"{tip}.json"),
                "log_gz": first_log_gz.exists(),
                "noncryptographic": first_portable.get("noncryptographic"),
            },
        )
        case(
            "the validate log path is attempt-specific rather than the overwritten per-commit path",
            {"attempt_named": True, "legacy_absent": True},
            {
                "attempt_named": (toy.receipts / f"{tip}.attempt-1.log").exists(),
                "legacy_absent": not (toy.receipts / f"{tip}.log").exists(),
            },
        )
        case(
            "a validated head is still refused while a merge of its chain has no receipt",
            1,
            decide(tip),
        )

        def validate_merge(sha: str) -> int:
            return toy.gate("record-validate", "--scratch", "--commit", sha).returncode

        merge_rcs = sorted({validate_merge(good_merge), validate_merge(bad_merge)})
        case(
            "a validation receipt is written for each exact merge head, green or failing, without moving HEAD",
            [0, 1],
            merge_rcs,
        )
        case(
            "the exact-merge receipts name the merge commits, not the checkout's HEAD",
            [good_merge, bad_merge],
            [
                json.loads((toy.receipts / f"{sha}.json").read_text())["commit"]
                for sha in (good_merge, bad_merge)
            ],
        )
        receipt_names_before = sorted(p.name for p in toy.receipts.glob("*.json"))
        done = toy.gate("record-validate", "--commit", good_merge)
        receipt_names_after = sorted(p.name for p in toy.receipts.glob("*.json"))
        case(
            "an in-place receipt of a commit other than HEAD is refused and writes nothing",
            {"rc": 2, "receipts_before_after_same": True},
            {
                "rc": done.returncode,
                "receipts_before_after_same": receipt_names_before == receipt_names_after,
            },
        )
        case(
            "the gated ref is let through once the head and every merge have receipts",
            0,
            decide(tip),
        )

        receipt_path = toy.receipts / f"{tip}.json"
        good = receipt_path.read_text(encoding="utf-8")
        for name, edit in (
            ("a receipt of another command is refused", {"command": "make lint"}),
            ("a receipt that names another tree is refused", {"tree": "0" * 40}),
            ("a receipt whose run left the tree changed is refused", {"clean_after": False}),
            ("a receipt with a non-zero exit code is refused", {"rc": 2}),
            ("a receipt of another schema is refused", {"schema": "something.else"}),
            ("a receipt claiming a sterile environment is refused", {"sterile_environment": True}),
            ("a receipt claiming hosted evidence is refused", {"hosted_evidence": True}),
            (
                "a revision-2 receipt without controlled-environment capture is refused",
                {"environment": None},
            ),
            (
                "a receipt format revision newer than the reader is refused",
                {"receipt_format_revision": 999},
            ),
        ):
            receipt_path.write_text(render_json({**json.loads(good), **edit}), encoding="utf-8")
            case(name, 1, decide(tip))
        receipt_path.write_text(good, encoding="utf-8")

        toy.write("notes.txt", "one more commit\n")
        child = toy.commit("a commit after the validated one")
        case("the receipt of the parent does not let the child through", 1, decide(child))

        toy.write("validate.sh", "exit 3\n")
        failing = toy.commit("validate fails here")
        done = toy.gate("record-validate")
        case(
            "a failing run is recorded with the exit code of make (2 when a recipe fails) and "
            "the push is refused",
            {"rc": 1, "receipt_rc": 2, "push": 1},
            {
                "rc": done.returncode,
                "receipt_rc": json.loads((toy.receipts / f"{failing}.json").read_text())["rc"],
                "push": decide(failing),
            },
        )

        toy.write("validate.sh", "echo changed >> value.txt\nexit 0\n")
        dirtying = toy.commit("validate passes and changes a tracked file")
        done = toy.gate("record-validate")
        case(
            "a run that passes and leaves the tree changed is refused",
            {"rc": 1, "clean_after": False, "push": 1},
            {
                "rc": done.returncode,
                "clean_after": json.loads((toy.receipts / f"{dirtying}.json").read_text())[
                    "clean_after"
                ],
                "push": decide(dirtying),
            },
        )
        toy.git("checkout", "-q", "--", "value.txt")

        toy.write("validate.sh", "exit 0\n")
        final = toy.commit("validate passes again")
        done = toy.gate("record-validate", "--scratch")
        case(
            "record-validate --scratch reads the commit in a clone and writes its receipt",
            {"rc": 0, "mode": "scratch_clone", "push": 0},
            {
                "rc": done.returncode,
                "mode": json.loads((toy.receipts / f"{final}.json").read_text())["mode"]
                if (toy.receipts / f"{final}.json").exists()
                else None,
                "push": decide(final),
            },
        )

        # timeout and interruption evidence is durable without being a validation outcome.
        toy.write("validate.sh", "sleep 5\nexit 0\n")
        slow = toy.commit("validate sleeps past an explicit runner bound")
        done = toy.gate("record-validate", "--validate-timeout", "1")
        slow_progress_path = validate_progress_path(toy.receipts, slow)
        slow_progress = json.loads(slow_progress_path.read_text(encoding="utf-8"))
        case(
            "an explicit validate timeout is incomplete evidence, never a failure receipt",
            {"rc": 124, "receipt": False, "state": "timeout", "attempt_state": "timeout"},
            {
                "rc": done.returncode,
                "receipt": (toy.receipts / f"{slow}.json").exists(),
                "state": slow_progress.get("state"),
                "attempt_state": slow_progress["attempts"][-1].get("state"),
            },
        )
        done = toy.gate("record-validate", "--validate-timeout", "1")
        slow_progress = json.loads(slow_progress_path.read_text(encoding="utf-8"))
        case(
            "a repeated timeout uses a new immutable attempt log and preserves the first one",
            {"rc": 124, "attempts": 2, "both_logs": True, "distinct_logs": True},
            {
                "rc": done.returncode,
                "attempts": len(slow_progress.get("attempts", [])),
                "both_logs": all(
                    (toy.receipts / f"{slow}.attempt-{n}.log").exists() for n in (1, 2)
                ),
                "distinct_logs": slow_progress["attempts"][0].get("log")
                != slow_progress["attempts"][1].get("log"),
            },
        )
        done = toy.gate("receipt-status")
        case(
            "receipt-status distinguishes the timeout from failure and absence of evidence",
            {"rc": 1, "says_timeout": True},
            {"rc": done.returncode, "says_timeout": "state is timeout" in done.stdout},
        )
        done = toy.gate("harvest-validate-progress")
        case(
            "harvesting a timeout writes no receipt and reruns nothing",
            {"rc": 0, "receipt": False, "says_timeout": True},
            {
                "rc": done.returncode,
                "receipt": (toy.receipts / f"{slow}.json").exists(),
                "says_timeout": "state timeout" in done.stdout,
            },
        )
        planted_progress = json.loads(json.dumps(slow_progress))
        planted_progress["state"] = "running"
        planted_progress["attempts"][-1]["state"] = "running"
        planted_progress["attempts"][-1]["pid"] = 99999999
        planted_progress["attempts"][-1]["pid_start_time"] = "1"
        slow_progress_path.write_text(render_json(planted_progress), encoding="utf-8")
        done = toy.gate("harvest-validate-progress")
        harvested = json.loads(slow_progress_path.read_text(encoding="utf-8"))
        case(
            "a dead running attempt is harvested as an unobserved interruption, not a failure",
            {"rc": 0, "state": "interrupted", "kind": "unobserved_interruption", "receipt": False},
            {
                "rc": done.returncode,
                "state": harvested.get("state"),
                "kind": harvested["attempts"][-1].get("interruption", {}).get("kind"),
                "receipt": (toy.receipts / f"{slow}.json").exists(),
            },
        )

        # the hook, through git itself
        case("the hook is not installed in a new clone", "not_installed", hook_state(toy.repo))
        toy.gate("install-hook")
        case("install-hook writes it", "installed", hook_state(toy.repo))
        toy.write("notes.txt", "a head nobody validated\n")
        unvalidated = toy.commit("a head nobody validated")
        done = toy.run(["git", "push", "-q", "origin", f"main:{gated}"])
        remote_has = toy.run(
            ["git", "--git-dir", str(toy.remote), "rev-parse", "--verify", "-q", gated]
        )
        case(
            "git push of an unvalidated head to a gated ref is refused by the hook",
            {"pushed": False, "refused_in_message": True},
            {
                "pushed": done.returncode == 0 and remote_has.returncode == 0,
                "refused_in_message": "REFUSED" in done.stderr,
            },
        )
        done = toy.run(
            ["git", "push", "-q", "origin", "main:refs/heads/contabench-wave9/some-lane"]
        )
        case("git push of the same head to a lane branch goes through", 0, done.returncode)
        toy.gate("record-validate")
        done = toy.run(["git", "push", "-q", "origin", f"main:{gated}"])
        remote_at = toy.run(
            ["git", "--git-dir", str(toy.remote), "rev-parse", "--verify", "-q", gated]
        )
        case(
            "git push goes through once the head has its receipt",
            {"rc": 0, "remote_is_head": True},
            {"rc": done.returncode, "remote_is_head": remote_at.stdout.strip() == unvalidated},
        )
        done = toy.run(
            ["git", "push", "-q", "--no-verify", "origin", f"{child}:{gated}", "--force"]
        )
        case("git push --no-verify goes past the hook (a limit, kept in view)", 0, done.returncode)

        adopted = adopt_receipts(toy.repo, toy.receipts)
        case(
            "adopt-receipts copies the receipts of ancestors and not that of HEAD",
            {"head_adopted": False, "ancestor_adopted": True},
            {"head_adopted": unvalidated in adopted, "ancestor_adopted": tip in adopted},
        )
        adopted_portable = toy.repo / RECEIPT_DIR_REL / f"{tip}.portable.json"
        adopted_package = (
            json.loads(adopted_portable.read_text()) if adopted_portable.exists() else {}
        )
        adopted_log = (
            toy.repo
            / RECEIPT_DIR_REL
            / adopted_package.get("log", {}).get("portable_file_name", "absent")
        )
        case(
            "adopt-receipts copies portable companions and compressed logs only beside the raw ancestor receipt",
            {"portable": True, "log": True, "head_portable": False},
            {
                "portable": adopted_portable.exists(),
                "log": adopted_log.exists(),
                "head_portable": (
                    toy.repo / RECEIPT_DIR_REL / f"{unvalidated}.portable.json"
                ).exists(),
            },
        )
        source_log_name = adopted_package.get("log", {}).get("portable_file_name", "")
        source_compressed = toy.receipts / source_log_name
        original_compressed = source_compressed.read_bytes() if source_compressed.exists() else b""
        original_adopted_compressed = adopted_log.read_bytes() if adopted_log.exists() else b""
        source_compressed.write_bytes(gzip.compress(b"substituted\n", compresslevel=9, mtime=0))
        adopt_receipts(toy.repo, toy.receipts)
        unchanged_after_bad_log = (
            adopted_log.read_bytes() == original_adopted_compressed
            if adopted_log.exists()
            else False
        )
        source_compressed.write_bytes(original_compressed)
        case(
            "adopt-receipts does not copy a compressed log whose bytes fail the package digests",
            True,
            unchanged_after_bad_log,
        )
        portable_text = adopted_portable.read_text(encoding="utf-8")
        unsafe_package = json.loads(portable_text)
        unsafe_package["log"]["portable_file_name"] = "../escape.log.gz"
        adopted_portable.write_text(render_json(unsafe_package), encoding="utf-8")
        unsafe_problems = receipt_tree_problems(toy.repo)
        adopted_portable.write_text(portable_text, encoding="utf-8")
        case(
            "a portable package whose compressed-log name escapes the flat artifact naming rule is refused",
            True,
            any("safely bind the commit and attempt" in problem for problem in unsafe_problems),
        )
        case(
            "the receipts in the tree hold against the history", [], receipt_tree_problems(toy.repo)
        )

        # Once the receipts are committed in a descendant, a clone no longer needs the local
        # receipt files of the merges themselves. The pushed head still needs its own green one.
        toy.git("add", "-A")
        adopted_tip = toy.commit("adopt the validation receipts")
        for merge in (good_merge, bad_merge):
            (toy.receipts / f"{merge}.json").unlink()
        done = toy.gate("record-validate")
        case(
            "a committed merge receipt is read when its local receipt file is absent",
            {"record_rc": 0, "push": 0},
            {"record_rc": done.returncode, "push": decide(adopted_tip)},
        )

        merge_doc = merge_validation(toy.repo, base, unvalidated, "toy")
        merge_rows = {r["commit"]: r for r in merge_doc["rows"]}
        case(
            "the merge-validation record marks a green exact-head merge receipt validated",
            "validated",
            merge_rows[good_merge]["state"],
        )
        case(
            "a merge whose suite does not collect is a collection failure even when its validate receipt failed",
            {"state": "collection_failure", "receipt_kind": "failed"},
            {
                "state": merge_rows[bad_merge]["state"],
                "receipt_kind": merge_rows[bad_merge]["receipt"]["kind"],
            },
        )
        forged_mv = json.loads(json.dumps(merge_doc))
        forged_mv["rows"][0]["state"] = (
            "not_validated" if forged_mv["rows"][0]["state"] == "validated" else "validated"
        )
        problems_mv, history_mv = merge_validation_record_problems(toy.repo, forged_mv, "toy")
        case(
            "a hand-edited merge-validation state is refused",
            {"problems": True, "history": True},
            {"problems": bool(problems_mv), "history": history_mv},
        )

        hook_path(toy.repo).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        done = toy.gate("install-hook")
        case(
            "install-hook leaves another hook as it is",
            {"rc": 2, "state": "another_hook"},
            {"rc": done.returncode, "state": hook_state(toy.repo)},
        )
    finally:
        toy.close()
    return {
        "schema": "contabench.integration_gate_controls.v1",
        "what": (
            "Planted cases on a scripted repository under a temporary directory, with a copy of "
            "scripts/integration_gate.py and data/integration/push_gate.json. Not a reading of "
            "this repository: no commit of it is read and no check of it is run."
        ),
        "cases": len(rows),
        "held": len([r for r in rows if r["held"]]),
        "rows": rows,
    }


# ---------------------------------------------------------------- commands


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _tools(args) -> Tools:
    return Tools(args.python, args.pytest, args.ruff)


def _print_row(label: str, row: dict) -> None:
    print(f"{row['collect']['state']:<17} {label}")
    for f in row["collect"]["error_files"]:
        print(f"      does not import: {f}")
    for ln in row["collect"]["error_lines"]:
        print(f"      | {ln}")
    for ln in row["collect"].get("tail", []):
        print(f"      | {ln}")
    if row["lint"]["state"] == "fails":
        print("      lint fails")
        for ln in row["lint"].get("tail", []):
            print(f"      | {ln}")
    for p in row["probes"]:
        if p["state"] == "fails":
            print(f"      {p['path']} fails: {', '.join(p['failed']) or 'see tail'}")


def cmd_collect(args) -> int:
    scratch = Scratch(ROOT)
    try:
        row = read_commit(scratch, _tools(args), ROOT, args.commit, [], args.timeout)
    finally:
        scratch.close()
    _print_row(row["commit"][:12], row)
    return 0 if not row_problems(row) else 2


def cmd_lanes(args) -> int:
    scratch = Scratch(ROOT)
    bad = 0
    try:
        for ref in args.refs:
            row = read_commit(scratch, _tools(args), ROOT, ref, [], args.timeout)
            _print_row(f"{ref} ({row['commit'][:12]})", row)
            bad += bool(row_problems(row))
    finally:
        scratch.close()
    print(
        f"{bad} of {len(args.refs)} lane tips do not collect or fail lint; repair on the lane "
        f"or in the merge, before the merge is followed by another"
    )
    return 2 if bad else 0


def cmd_step(args) -> int:
    scratch = Scratch(ROOT)
    try:
        row = read_commit(scratch, _tools(args), ROOT, args.commit, args.probe or [], args.timeout)
    finally:
        scratch.close()
    _print_row(row["commit"][:12], row)
    problems = row_problems(row)
    if (ROOT / "scripts/generated_staleness.py").exists():
        since = row["parents"][0] if row["parents"] else None
        cmd = [
            sys.executable if not args.python else _tools(args).python,
            str(ROOT / "scripts/generated_staleness.py"),
            "audit",
            "--commit",
            row["commit"],
        ]
        if since:
            cmd += ["--since", since]
        done = subprocess.run(cmd, cwd=ROOT, check=False)
        if done.returncode != 0:
            problems.append("generated-file audit: fails")
    for p in problems:
        print(f"step: {p}")
    print(
        f"{row['commit'][:12]}: "
        + (
            "nothing fails; the next merge can be made"
            if not problems
            else "repair this commit before the next merge (it is not pushed: amend it or add a commit), "
            "or go on and let the chain record say it failed"
        )
    )
    return 2 if problems else 0


def cmd_chain(args) -> int:
    doc = chain(
        ROOT, args.base, args.head, args.name, args.probe or [], _tools(args), args.timeout, _log
    )
    if args.write:
        path = ROOT / CHAIN_DIR_REL / f"{args.name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_json(doc), encoding="utf-8")
        (ROOT / DOC_REL).write_text(doc_with_blocks(ROOT), encoding="utf-8")
    else:
        print(render_json(doc), end="")
    s = doc["summary"]
    _log(f"{s['commits']} commits, {len(s['not_testable'])} cannot be tested")
    return 0


def cmd_merge_validation(args) -> int:
    doc = merge_validation(ROOT, args.base, args.head, args.name)
    if args.write:
        path = ROOT / MERGE_VALIDATION_DIR_REL / f"{args.name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_json(doc), encoding="utf-8")
        (ROOT / DOC_REL).write_text(doc_with_blocks(ROOT), encoding="utf-8")
    else:
        print(render_json(doc), end="")
    s = doc["summary"]
    _log(
        f"{s['merge_heads']} merge heads, {s['validated']} validated, "
        f"{s['collection_failures']} collection failures, {s['not_validated']} not validated"
    )
    return 0


def tree_problems(repo: Path) -> tuple[list[str], list[str]]:
    problems, notes = [], []
    for path in chain_paths(repo):
        rel = f"{CHAIN_DIR_REL}/{path.name}"
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("name") != path.stem:
            problems.append(f"{rel}: the name is not that of the file")
        if path.read_text(encoding="utf-8") != render_json(doc):
            problems.append(f"{rel}: not in the form the script writes")
        found, with_history = chain_record_problems(repo, doc, rel)
        problems += found
        if not with_history:
            notes.append(f"{rel}: its commits are not in this clone; compared with itself only")
    for path in merge_validation_paths(repo):
        rel = f"{MERGE_VALIDATION_DIR_REL}/{path.name}"
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("name") != path.stem:
            problems.append(f"{rel}: the name is not that of the file")
        if path.read_text(encoding="utf-8") != render_json(doc):
            problems.append(f"{rel}: not in the form the script writes")
        found, with_history = merge_validation_record_problems(repo, doc, rel)
        problems += found
        if not with_history:
            notes.append(f"{rel}: its commits are not in this clone; compared with itself only")
    problems += receipt_tree_problems(repo)
    if (repo / DOC_REL).read_text(encoding="utf-8") != doc_with_blocks(repo):
        problems.append(f"{DOC_REL}: its generated blocks are not what the records give")
    return problems, notes


def cmd_chain_check(args) -> int:
    problems, notes = tree_problems(ROOT)
    for n in notes:
        print(n)
    for p in problems:
        print(p)
    if not problems:
        print(
            "the chain records are of the history they name, the receipts in the tree are of "
            "their commits and the document blocks are what they give; nothing was run again"
        )
    return 1 if problems else 0


def cmd_chain_report(args) -> int:
    for doc in load_chains(ROOT):
        print(f"chain {doc['name']}: {doc['base'][:12]}..{doc['head'][:12]}")
        for h in hosted_rows(ROOT, doc):
            runs = ", ".join(
                f"{r['run_id']} {r['conclusion']} ({r['kind']})" for r in h["hosted_runs"]
            )
            print(
                f"  {h['commit'][:12]} {'testable    ' if h['testable'] else 'not testable'} "
                f"receipt: {'in tree' if h['validate_receipt_in_tree'] else 'none'}; "
                f"hosted: {runs or 'none in the tree'}"
            )
    return 0


def _skip_from(chains_dir: str | None) -> list[str]:
    if not chains_dir:
        return skip_list(ROOT)
    seen = []
    for p in sorted(Path(chains_dir).glob("*.json")):
        for r in json.loads(p.read_text(encoding="utf-8"))["rows"]:
            if not r["testable"] and r["commit"] not in seen:
                seen.append(r["commit"])
    return seen


def cmd_skip_list(args) -> int:
    for sha in _skip_from(args.chains):
        print(sha)
    return 0


def cmd_bisect_run(args) -> int:
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        _log("bisect-run needs a command after --")
        return 2
    cwd = Path.cwd()
    head = _git(cwd, "rev-parse", "HEAD").strip()
    if head in _skip_from(args.chains):
        _log(f"bisect-run: {head[:12]} is recorded as not testable; skipped")
        return BISECT_CANNOT_TEST
    rc = subprocess.run(command, cwd=cwd, check=False).returncode
    # 125 is git's word for skip, and above 127 aborts the bisection; a check keeps to 0 and 1
    return rc if rc in (0, BISECT_CANNOT_TEST) else 1


def cmd_record_validate(args) -> int:
    try:
        receipt = record_validate(
            ROOT,
            _tools(args) if args.scratch else None,
            args.scratch,
            receipts_dir(ROOT),
            args.commit,
            args.validate_timeout,
        )
    except ValidateRunTimeout as exc:
        _log(
            f"record-validate: explicit timeout after {exc.seconds} seconds; durable progress "
            "is incomplete evidence, not a validation failure"
        )
        return 124
    except ValidateRunInterrupted as exc:
        _log(
            f"record-validate: interrupted by {exc.signal_name}; durable progress is incomplete "
            "evidence, not a validation failure"
        )
        return 130
    except RuntimeError as exc:
        _log(f"record-validate: {exc}")
        return 2
    ok = receipt_refusal(ROOT, receipt["commit"], receipts_dir(ROOT), receipt["command"]) is None
    _log(
        f"receipt of {receipt['commit'][:12]}: `{receipt['command']}` exit code {receipt['rc']}, "
        f"tree clean after: {'yes' if receipt['clean_after'] else 'no'} "
        f"({receipts_dir(ROOT) / (receipt['commit'] + '.json')})"
    )
    return 0 if ok else 1


def cmd_harvest_validate_progress(args) -> int:
    sha = _git(ROOT, "rev-parse", f"{args.commit}^{{commit}}").strip()
    doc, changed, state = harvest_validate_progress(ROOT, receipts_dir(ROOT), sha)
    if doc is None:
        print(f"{sha[:12]}: no durable validate-progress document")
        return 1
    print(
        f"{sha[:12]}: durable validate-progress state {state}"
        + (" (harvested a dead running attempt)" if changed else "")
    )
    if state == "running":
        print("the recorded runner still appears active; nothing was rerun or harvested")
        return 1
    print("no validation was rerun; this is not a validate receipt and not a failure or pass")
    return 0 if state in ("interrupted", "timeout", "completed") else 1


def cmd_receipt_status(args) -> int:
    sha = _git(ROOT, "rev-parse", f"{args.commit}^{{commit}}").strip()
    why = receipt_refusal(ROOT, sha, receipts_dir(ROOT), gate_config(ROOT)["required_command"])
    if why is None:
        print(
            f"{sha[:12]}: a receipt of `{gate_config(ROOT)['required_command']}` with exit code 0 is of this commit"
        )
        return 0
    progress = load_validate_progress(validate_progress_path(receipts_dir(ROOT), sha))
    if progress is not None:
        print(
            f"{sha[:12]}: {why}; durable validate-progress state is "
            f"{progress.get('state', 'unknown')} (never a pass or a validation failure)"
        )
    else:
        print(f"{sha[:12]}: {why}")
    return 1


def cmd_adopt_receipts(args) -> int:
    adopted = adopt_receipts(ROOT, receipts_dir(ROOT))
    for sha in adopted:
        print(f"adopted {RECEIPT_DIR_REL}/{sha}.json")
    (ROOT / DOC_REL).write_text(doc_with_blocks(ROOT), encoding="utf-8")
    print(f"{len(adopted)} receipts copied into the tree; the receipt of HEAD is never copied")
    return 0


def cmd_pre_push(args) -> int:
    lines = sys.stdin.read().splitlines()
    try:
        rc, messages = pre_push(ROOT, lines, receipts_dir(ROOT))
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        _log(f"push gate: could not decide ({exc}); refused")
        return 1
    for m in messages:
        _log(m)
    return rc


def cmd_install_hook(args) -> int:
    try:
        before = install_hook(ROOT)
    except RuntimeError as exc:
        _log(f"install-hook: {exc}")
        return 2
    print(f"{hook_path(ROOT)}: installed (was {before})")
    return 0


def cmd_hook_status(args) -> int:
    state = hook_state(ROOT)
    print(f"{hook_path(ROOT)}: {state}")
    for g in gate_config(ROOT)["gated_refs"]:
        print(f"  gated: {g['pattern']}")
    return 0 if state == "installed" else 1


def cmd_controls(args) -> int:
    doc = controls()
    text = render_json(doc)
    path = ROOT / CONTROLS_REL
    for r in doc["rows"]:
        if not r["held"]:
            print(f"NOT HELD: {r['name']}: expected {r['expected']}, got {r['got']}")
    if args.write:
        path.write_text(text, encoding="utf-8")
        print(f"{CONTROLS_REL}: {doc['held']} of {doc['cases']} planted cases held")
        return 0 if doc["held"] == doc["cases"] else 2
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        print(f"{CONTROLS_REL} is not what the script gives; make integration-gate-controls")
        return 1
    print(
        f"{CONTROLS_REL}: {doc['held']} of {doc['cases']} planted cases held, and the record is current"
    )
    return 0 if doc["held"] == doc["cases"] else 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--python", default=None)
    ap.add_argument("--pytest", default=None)
    ap.add_argument("--ruff", default=None)
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("collect")
    p.add_argument("--commit", default="HEAD")
    p.set_defaults(fn=cmd_collect)
    p = sub.add_parser("lanes")
    p.add_argument("refs", nargs="+")
    p.set_defaults(fn=cmd_lanes)
    p = sub.add_parser("step")
    p.add_argument("--commit", default="HEAD")
    p.add_argument("--probe", nargs="*")
    p.set_defaults(fn=cmd_step)
    p = sub.add_parser("chain")
    p.add_argument("--base", required=True)
    p.add_argument("--head", default="HEAD")
    p.add_argument("--name", required=True)
    p.add_argument("--probe", nargs="*")
    p.add_argument("--write", action="store_true")
    p.set_defaults(fn=cmd_chain)
    sub.add_parser("chain-check").set_defaults(fn=cmd_chain_check)
    sub.add_parser("chain-report").set_defaults(fn=cmd_chain_report)
    p = sub.add_parser("merge-validation")
    p.add_argument("--base", required=True)
    p.add_argument("--head", default="HEAD")
    p.add_argument("--name", required=True)
    p.add_argument("--write", action="store_true")
    p.set_defaults(fn=cmd_merge_validation)
    p = sub.add_parser("skip-list")
    p.add_argument("--chains", default=None)
    p.set_defaults(fn=cmd_skip_list)
    p = sub.add_parser("bisect-run")
    p.add_argument("--chains", default=None)
    p.add_argument("command", nargs=argparse.REMAINDER)
    p.set_defaults(fn=cmd_bisect_run)
    p = sub.add_parser("record-validate")
    p.add_argument("--scratch", action="store_true")
    p.add_argument(
        "--commit",
        default="HEAD",
        help="commit to read; a commit other than HEAD requires --scratch",
    )
    p.add_argument(
        "--validate-timeout",
        type=int,
        default=None,
        help="optional runner bound in seconds; reaching it is incomplete evidence, never a validation failure",
    )
    p.set_defaults(fn=cmd_record_validate)
    p = sub.add_parser("harvest-validate-progress")
    p.add_argument("--commit", default="HEAD")
    p.set_defaults(fn=cmd_harvest_validate_progress)
    p = sub.add_parser("receipt-status")
    p.add_argument("--commit", default="HEAD")
    p.set_defaults(fn=cmd_receipt_status)
    sub.add_parser("adopt-receipts").set_defaults(fn=cmd_adopt_receipts)
    p = sub.add_parser("pre-push")
    p.add_argument("remote", nargs="?")
    p.add_argument("url", nargs="?")
    p.set_defaults(fn=cmd_pre_push)
    sub.add_parser("install-hook").set_defaults(fn=cmd_install_hook)
    sub.add_parser("hook-status").set_defaults(fn=cmd_hook_status)
    p = sub.add_parser("controls")
    p.add_argument("--write", action="store_true")
    p.set_defaults(fn=cmd_controls)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
