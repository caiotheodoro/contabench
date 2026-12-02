#!/usr/bin/env python3
"""Receipt of hosted CI runs of `make validate` (DECISIONS.md D062; ISSUES.md issue 16).

`fetch` asks the GitHub Actions API, read-only, for the `validate` workflow run of one commit and
stores what it returns under `data/manifests/ci_evidence/<commit>/`: the job records and each
job's log as returned, and the run record reduced to the fields the receipt reads, without
account names. It also stores what the commit itself says the run should
have done (the `validate` target list of its `Makefile` and the interpreter matrix of its
workflow file, read with `git show`), and refreshes a ledger of every run of the workflow,
failures included. `build` reads only those files and writes `data/manifests/ci_receipt.json`;
`check` rebuilds the receipt in memory and compares bytes, so the receipt is never typed.

    python scripts/ci_receipt.py fetch --sha <commit>   # network: `gh api`, GET only
    python scripts/ci_receipt.py build                  # offline: evidence -> receipt
    python scripts/ci_receipt.py check                  # offline: receipt is what evidence gives

A receipt is about the commits it names and no other. A commit made after an observed one has
not been observed until its own run is fetched; the commit that adds an observation cannot hold
its own run. No command here calls a model, reads a key from the tree, or generates a split.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = "data/manifests/ci_receipt.json"
EVIDENCE = "data/manifests/ci_evidence"
LEDGER = f"{EVIDENCE}/runs_ledger.json"
REPOSITORY = "caiotheodoro/contabench"
WORKFLOW_PATH = ".github/workflows/validate.yml"
SCHEMA_VERSION = "1.0.0"
# Step names of the workflow whose success the receipt requires by name.
STEP_VALIDATE = "make validate"
STEP_CLEAN_TREE = "validate left the tree as committed"
STEP_INTERPRETER = "Interpreter under test"
STEP_INSTALL = "Install from the lock, refusing to update it"
REQUIRED_STEPS = (STEP_INSTALL, STEP_INTERPRETER, STEP_VALIDATE, STEP_CLEAN_TREE)

_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T[\d:.]+Z ?")
_RUN_GROUP = "##[group]Run "
_PROGRESS = re.compile(r"^([.sFExX]+)\s+\[\s*\d+%\]$")
_SUBTARGET = re.compile(r"^make ([a-z0-9-]+)$")
_PYTHON = re.compile(r"^Python (\d+)\.(\d+)\.(\d+)\b")
_SHA = re.compile(r"^[0-9a-f]{40}$")


class EvidenceError(RuntimeError):
    """The evidence is missing, or is not what the receipt says it is."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


# --------------------------------------------------------------------------------------------
# Log reading (pure)
# --------------------------------------------------------------------------------------------


def log_lines(raw: bytes) -> list[str]:
    """Lines of a job log without the BOM and the runner's timestamp prefix."""
    text = raw.decode("utf-8-sig")
    return [_TIMESTAMP.sub("", line) for line in text.splitlines()]


def run_steps(lines: list[str]) -> list[dict[str, Any]]:
    """Split a log into its `##[group]Run <title>` sections.

    `body` is what the step printed: the lines after the group's `##[endgroup]`, up to the next
    step or to the runner's post-job section.
    """
    steps: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    in_header = False
    for line in lines:
        if line.startswith(_RUN_GROUP):
            current = {"title": line[len(_RUN_GROUP) :], "body": []}
            steps.append(current)
            in_header = True
            continue
        if current is None:
            continue
        if in_header:
            if line == "##[endgroup]":
                in_header = False
            continue
        if line == "Post job cleanup.":
            current = None
            continue
        current["body"].append(line)
    return steps


def _step(steps: list[dict[str, Any]], title_prefix: str) -> dict[str, Any] | None:
    found = [s for s in steps if s["title"].startswith(title_prefix)]
    return found[0] if len(found) == 1 else None


def read_validate_body(body: list[str]) -> dict[str, Any]:
    """What `make validate` printed: sub-targets entered and left, pytest progress, key lines."""
    entered: list[str] = []
    left: list[str] = []
    current: str | None = None
    progress = {".": 0, "s": 0, "F": 0, "E": 0, "x": 0, "X": 0}
    per_target: dict[str, list[str]] = {}
    for line in body:
        m = _SUBTARGET.match(line)
        if m and current is None:
            current = m.group(1)
            entered.append(current)
            per_target[current] = []
            continue
        if current is not None and line.startswith("make[1]: Leaving directory"):
            left.append(current)
            current = None
            continue
        if current is not None:
            per_target[current].append(line)
            if current == "test":
                p = _PROGRESS.match(line)
                if p:
                    for ch in p.group(1):
                        progress[ch] += 1
    error_lines = [
        line for line in body if "***" in line and line.startswith("make") or "##[error]" in line
    ]

    def one(target: str, pattern: str) -> str | None:
        hits = [ln for ln in per_target.get(target, []) if re.search(pattern, ln)]
        return hits[0] if len(hits) == 1 else None

    def json_block(target: str) -> Any:
        lines = per_target.get(target, [])
        try:
            start = lines.index("{")
            end = len(lines) - 1 - lines[::-1].index("}")
            return json.loads("\n".join(lines[start : end + 1]))
        except (ValueError, json.JSONDecodeError):
            return None

    leak = json_block("leak-probe")
    leak_check = json_block("leak-probe-check")
    fuzz = json_block("diff-fuzz-offline")
    out = {
        "subtargets_entered": entered,
        "subtargets_left": left,
        "pytest_progress": progress,
        "make_error_lines": error_lines,
        "gold_check_line": one("gold-check", r"^gold-hashes: "),
        "replay_line": one("replay", r"^replay: "),
        "review_pack_line": one("review-pack-check", r"^review-pack: "),
        "leak_probe": (
            None
            if not isinstance(leak, dict)
            else {k: leak.get(k) for k in ("passed", "violations", "exact_sha256_overlap")}
        ),
        "diff_fuzz_offline": (
            None
            if not isinstance(fuzz, dict)
            else {k: fuzz.get(k) for k in ("mode", "n_vectors", "discrepancies", "passed")}
        ),
    }
    # A commit whose validate list has `leak-probe-check` (DECISIONS.md D058) prints another
    # block. The key is added only for such a commit, so earlier observations rebuild unchanged.
    if "leak-probe-check" in per_target:
        out["leak_probe_check"] = (
            None
            if not isinstance(leak_check, dict)
            else {
                "passed": leak_check.get("passed"),
                "problems": leak_check.get("problems"),
                "test_frozen_built": leak_check.get("test_frozen_built"),
                "evidence_state": (leak_check.get("evidence") or {}).get("state"),
            }
        )
    return out


def _leak_step_passed(v: dict[str, Any] | None, expected_targets: list[str]) -> bool:
    """The leak step the commit's own `validate` names passed: `leak-probe` up to D057,
    `leak-probe-check` from D058 (which must also say it built no `test_frozen` item)."""
    if v is None:
        return False
    if "leak-probe-check" in expected_targets:
        block = v.get("leak_probe_check")
        return (
            block is not None
            and block["passed"] is True
            and block["problems"] == []
            and block["test_frozen_built"] is False
        )
    return (
        v["leak_probe"] is not None
        and v["leak_probe"]["passed"] is True
        and v["leak_probe"]["violations"] == 0
    )


def read_job(job: dict[str, Any], raw_log: bytes, tree: dict[str, Any]) -> dict[str, Any]:
    """One job of the matrix: the API's record of it against its log and the commit."""
    sha = tree["sha"]
    lines = log_lines(raw_log)
    steps = run_steps(lines)
    api_steps = job.get("steps") or []
    api_by_name = {s["name"]: s for s in api_steps}

    m = re.fullmatch(r"validate \((\d+\.\d+)\)", job.get("name", ""))
    matrix_python = m.group(1) if m else None

    checkout = _step(steps, "actions/checkout@")
    checked_out = None
    if checkout is not None:
        body = checkout["body"]
        for i, line in enumerate(body[:-1]):
            if line.endswith("git log -1 --format=%H") and _SHA.match(body[i + 1]):
                checked_out = body[i + 1]

    interp = _step(steps, ".venv/bin/python -VV")
    interpreter = None
    interpreter_line = None
    if interp is not None and interp["body"]:
        pm = _PYTHON.match(interp["body"][0])
        if pm:
            interpreter = ".".join(pm.groups())
            interpreter_line = interp["body"][0]

    validate = _step(steps, STEP_VALIDATE)
    v = read_validate_body(validate["body"]) if validate is not None else None

    status = _step(steps, "git status --porcelain")
    porcelain = None if status is None else [ln for ln in status["body"] if ln != ""]

    expected_targets = tree["validate_targets"]
    progress = v["pytest_progress"] if v else None
    checks = {
        "job_concluded_success": job.get("status") == "completed"
        and job.get("conclusion") == "success",
        "job_is_of_the_observed_commit": job.get("head_sha") == sha,
        "every_step_concluded_success": bool(api_steps)
        and all(s.get("conclusion") == "success" for s in api_steps),
        "required_steps_present": all(name in api_by_name for name in REQUIRED_STEPS),
        "log_checked_out_the_observed_commit": checked_out == sha,
        "log_interpreter_is_the_matrix_entry": interpreter is not None
        and matrix_python is not None
        and interpreter.startswith(matrix_python + "."),
        "log_validate_ran_every_subtarget_of_the_commit_in_order": v is not None
        and v["subtargets_entered"] == expected_targets
        and v["subtargets_left"] == expected_targets,
        "log_has_no_make_error": v is not None and v["make_error_lines"] == [],
        "log_pytest_progress_has_no_failure_or_error": progress is not None
        and progress["."] > 0
        and progress["F"] == 0
        and progress["E"] == 0,
        "log_tree_clean_after_validate": porcelain == [],
        "log_leak_probe_passed": _leak_step_passed(v, expected_targets),
        "log_gold_check_matched": v is not None and v["gold_check_line"] is not None,
        "log_replay_reproduced": v is not None and v["replay_line"] is not None,
        "log_diff_fuzz_offline_passed": v is not None
        and v["diff_fuzz_offline"] is not None
        and v["diff_fuzz_offline"]["passed"] is True
        and v["diff_fuzz_offline"]["discrepancies"] == 0,
    }
    return {
        "job_id": job.get("id"),
        "name": job.get("name"),
        "matrix_python": matrix_python,
        "interpreter": interpreter,
        "interpreter_line": interpreter_line,
        "run_attempt": job.get("run_attempt"),
        "runner_labels": job.get("labels"),
        "started_at": job.get("started_at"),
        "completed_at": job.get("completed_at"),
        "html_url": job.get("html_url"),
        "conclusion": job.get("conclusion"),
        "steps": [
            {"number": s.get("number"), "name": s.get("name"), "conclusion": s.get("conclusion")}
            for s in api_steps
        ],
        "log": {
            "checked_out_commit": checked_out,
            "validate": v,
            "git_status_porcelain_lines": porcelain,
        },
        "checks": checks,
        "green": all(checks.values()),
    }


# --------------------------------------------------------------------------------------------
# Build (offline)
# --------------------------------------------------------------------------------------------


def _read(root: Path, rel: str) -> bytes:
    path = root / rel
    if not path.is_file():
        raise EvidenceError(f"missing evidence file: {rel}")
    return path.read_bytes()


def build_observation(root: Path, sha: str) -> dict[str, Any]:
    base = f"{EVIDENCE}/{sha}"
    files: dict[str, bytes] = {}
    for name in ("tree.json", "run.json", "jobs.json"):
        files[f"{base}/{name}"] = _read(root, f"{base}/{name}")
    tree = json.loads(files[f"{base}/tree.json"])
    run = json.loads(files[f"{base}/run.json"])
    jobs = json.loads(files[f"{base}/jobs.json"])["jobs"]
    if tree["sha"] != sha:
        raise EvidenceError(f"{base}/tree.json is of {tree['sha']}")

    latest = [j for j in jobs if j.get("run_attempt") == run.get("run_attempt")]
    job_records = []
    for job in sorted(latest, key=lambda j: str(j.get("name"))):
        rel = f"{base}/job_{job['id']}.log"
        files[rel] = _read(root, rel)
        job_records.append(read_job(job, files[rel], tree))

    matrix = tree["matrix_python"]
    green_by_python = {
        py: [j["green"] for j in job_records if j["matrix_python"] == py] for py in matrix
    }
    same = {
        key: sorted({str((j["log"]["validate"] or {}).get(key)) for j in job_records})
        for key in ("gold_check_line", "replay_line")
    }
    checks = {
        "run_is_of_the_observed_commit": run.get("head_sha") == sha,
        "run_tree_is_the_commit_tree": (run.get("head_commit") or {}).get("tree_id")
        == tree["git_tree"],
        "run_is_of_this_repository": (run.get("repository") or {}).get("full_name") == REPOSITORY
        and (run.get("head_repository") or {}).get("full_name") == REPOSITORY,
        "run_is_the_validate_workflow": run.get("path") == WORKFLOW_PATH,
        "run_concluded_success": run.get("status") == "completed"
        and run.get("conclusion") == "success",
        "one_job_per_matrix_interpreter": len(job_records) == len(matrix)
        and all(len(v) == 1 for v in green_by_python.values()),
        "every_matrix_job_green": all(v == [True] for v in green_by_python.values()),
        "gold_check_and_replay_lines_equal_across_interpreters": all(
            len(v) == 1 and v != ["None"] for v in same.values()
        ),
    }
    return {
        "commit": sha,
        "commit_tree": tree,
        "run": {
            "id": run.get("id"),
            "run_number": run.get("run_number"),
            "run_attempt": run.get("run_attempt"),
            "event": run.get("event"),
            "head_branch": run.get("head_branch"),
            "workflow_path": run.get("path"),
            "status": run.get("status"),
            "conclusion": run.get("conclusion"),
            "created_at": run.get("created_at"),
            "updated_at": run.get("updated_at"),
            "html_url": run.get("html_url"),
        },
        "jobs": job_records,
        "checks": checks,
        "green_on_every_matrix_interpreter": all(checks.values()),
        "evidence_sha256": {rel: sha256_bytes(data) for rel, data in sorted(files.items())},
    }


def summarise_ledger(ledger: dict[str, Any]) -> dict[str, Any]:
    runs = ledger["runs"]
    by_conclusion: dict[str, int] = {}
    for r in runs:
        key = r["conclusion"] or r["status"]
        by_conclusion[key] = by_conclusion.get(key, 0) + 1
    failed = [
        {
            "run_id": r["id"],
            "head_branch": r["head_branch"],
            "head_sha": r["head_sha"],
            "created_at": r["created_at"],
            "conclusion": r["conclusion"],
            "jobs": [
                {
                    "name": j["name"],
                    "conclusion": j["conclusion"],
                    "failed_step": j["failed_steps"],
                    "failed_subtarget": j["failed_subtarget"],
                    "failed_tests": j["failed_tests"],
                }
                for j in r["jobs"]
                if j["conclusion"] != "success"
            ],
        }
        for r in runs
        if r["conclusion"] not in ("success", None)
    ]
    return {
        "fetched_at": ledger["fetched_at"],
        "n_runs": len(runs),
        "n_runs_by_conclusion": dict(sorted(by_conclusion.items())),
        "runs_not_success": failed,
    }


def build_receipt(root: Path) -> dict[str, Any]:
    ev = root / EVIDENCE
    shas = sorted(p.name for p in ev.iterdir() if p.is_dir() and _SHA.match(p.name))
    if not shas:
        raise EvidenceError(f"no observation under {EVIDENCE}")
    observations = [build_observation(root, sha) for sha in shas]
    observations.sort(key=lambda o: (o["run"]["created_at"] or "", o["commit"]))
    ledger_raw = _read(root, LEDGER)
    return {
        "schema_version": SCHEMA_VERSION,
        "built_by": "scripts/ci_receipt.py build",
        "repository": REPOSITORY,
        "workflow_path": WORKFLOW_PATH,
        "scope": (
            "Each observation is of one commit. A commit that is not listed has not been "
            "observed in CI by this receipt, whatever its parent's result. The commit that "
            "records an observation cannot hold its own run."
        ),
        "observations": observations,
        "all_observations_green": all(o["green_on_every_matrix_interpreter"] for o in observations),
        "ledger": {
            "path": LEDGER,
            "sha256": sha256_bytes(ledger_raw),
            **summarise_ledger(json.loads(ledger_raw)),
        },
    }


# --------------------------------------------------------------------------------------------
# Fetch (network, GET only) and the commit's own statement
# --------------------------------------------------------------------------------------------


def _gh(path: str) -> bytes:
    done = subprocess.run(["gh", "api", "--method", "GET", path], capture_output=True, check=False)
    if done.returncode != 0:
        raise EvidenceError(f"gh api {path}: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise EvidenceError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def validate_targets(makefile: str) -> list[str]:
    """Sub-targets of `validate`, in order, as `$(MAKE) <target>` recipe lines."""
    out: list[str] = []
    inside = False
    for line in makefile.splitlines():
        if line.startswith("validate:"):
            inside = True
            continue
        if inside:
            m = re.fullmatch(r"\t\$\(MAKE\) ([a-z0-9-]+)", line)
            if not m:
                break
            out.append(m.group(1))
    return out


def matrix_python(workflow: str) -> list[str]:
    m = re.search(r"^\s*python:\s*\[([^\]]*)\]\s*$", workflow, flags=re.M)
    if not m:
        return []
    return [v.strip().strip("\"'") for v in m.group(1).split(",") if v.strip()]


def commit_tree(root: Path, sha: str) -> dict[str, Any]:
    """What the commit says a run of it does. Needs the commit in the clone."""
    makefile = _git(root, "show", f"{sha}:Makefile")
    workflow = _git(root, "show", f"{sha}:{WORKFLOW_PATH}")
    return {
        "sha": sha,
        "git_tree": _git(root, "rev-parse", f"{sha}^{{tree}}").strip(),
        "makefile_git_blob": _git(root, "rev-parse", f"{sha}:Makefile").strip(),
        "workflow_git_blob": _git(root, "rev-parse", f"{sha}:{WORKFLOW_PATH}").strip(),
        "validate_targets": validate_targets(makefile),
        "matrix_python": matrix_python(workflow),
    }


def diagnose_failed_log(raw: bytes) -> dict[str, Any]:
    lines = log_lines(raw)
    validate = _step(run_steps(lines), STEP_VALIDATE)
    body = validate["body"] if validate else []
    entered = [m.group(1) for m in map(_SUBTARGET.match, body) if m]
    tests = sorted(
        {ln.split(" ", 2)[1] for ln in body if ln.startswith(("FAILED tests/", "ERROR tests/"))}
    )
    return {"failed_subtarget": entered[-1] if entered else None, "failed_tests": tests}


def fetch_ledger(root: Path) -> dict[str, Any]:
    """Every run of the workflow in the repository, with why each failed job failed."""
    runs: list[dict[str, Any]] = []
    page = 1
    while True:
        got = json.loads(_gh(f"repos/{REPOSITORY}/actions/runs?per_page=100&page={page}"))
        batch = got.get("workflow_runs", [])
        runs.extend(batch)
        if len(runs) >= got.get("total_count", 0) or not batch:
            break
        page += 1
    out = []
    for r in sorted(runs, key=lambda r: (r["created_at"], r["id"])):
        if r.get("path") != WORKFLOW_PATH:
            continue
        jobs = json.loads(
            _gh(f"repos/{REPOSITORY}/actions/runs/{r['id']}/jobs?filter=latest&per_page=100")
        )["jobs"]
        job_rows = []
        for j in sorted(jobs, key=lambda j: str(j["name"])):
            row = {
                "id": j["id"],
                "name": j["name"],
                "status": j["status"],
                "conclusion": j["conclusion"],
                "failed_steps": [
                    s["name"]
                    for s in j.get("steps") or []
                    if s.get("conclusion") not in ("success", "skipped", None)
                ],
                "failed_subtarget": None,
                "failed_tests": [],
            }
            if j["status"] == "completed" and j["conclusion"] not in ("success", "skipped"):
                try:
                    row.update(
                        diagnose_failed_log(_gh(f"repos/{REPOSITORY}/actions/jobs/{j['id']}/logs"))
                    )
                except EvidenceError as exc:
                    row["log_unavailable"] = str(exc)
            job_rows.append(row)
        out.append(
            {
                "id": r["id"],
                "run_number": r["run_number"],
                "run_attempt": r["run_attempt"],
                "event": r["event"],
                "head_branch": r["head_branch"],
                "head_sha": r["head_sha"],
                "status": r["status"],
                "conclusion": r["conclusion"],
                "created_at": r["created_at"],
                "html_url": r["html_url"],
                "jobs": job_rows,
            }
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "what": (
            "Projection, written by scripts/ci_receipt.py fetch, of every run of "
            f"{WORKFLOW_PATH} the GitHub Actions API listed for {REPOSITORY} at fetched_at. "
            "Not the raw API response: the fields kept are the ones below. failed_subtarget "
            "and failed_tests are read from the log of a job that did not succeed, which is "
            "not stored; for a cancelled job failed_subtarget is the sub-target that was "
            "running when the job was cancelled, not one that failed."
        ),
        "fetched_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "runs": out,
    }


RUN_FIELDS = (
    "id",
    "name",
    "head_branch",
    "head_sha",
    "path",
    "run_number",
    "run_attempt",
    "event",
    "status",
    "conclusion",
    "workflow_id",
    "check_suite_id",
    "created_at",
    "run_started_at",
    "updated_at",
    "html_url",
)


def run_record(run: dict[str, Any]) -> dict[str, Any]:
    """The fields of the API's run record that the receipt reads, and no account name."""
    head_commit = run.get("head_commit") or {}
    return {
        "what": (
            "Projection of GET /repos/{repo}/actions/runs/{id} written by scripts/ci_receipt.py "
            "fetch. URL templates and the accounts (actor, triggering_actor, commit author) are "
            "left out; no other field named here is altered."
        ),
        **{key: run.get(key) for key in RUN_FIELDS},
        "head_commit": {key: head_commit.get(key) for key in ("id", "tree_id", "timestamp")},
        "repository": {"full_name": (run.get("repository") or {}).get("full_name")},
        "head_repository": {"full_name": (run.get("head_repository") or {}).get("full_name")},
        "n_pull_requests": len(run.get("pull_requests") or []),
    }


def fetch(root: Path, sha: str, *, with_ledger: bool = True) -> None:
    sha = _git(root, "rev-parse", "--verify", f"{sha}^{{commit}}").strip()
    listed = json.loads(_gh(f"repos/{REPOSITORY}/actions/runs?head_sha={sha}&per_page=100"))
    runs = [r for r in listed.get("workflow_runs", []) if r.get("path") == WORKFLOW_PATH]
    if not runs:
        raise EvidenceError(f"no run of {WORKFLOW_PATH} for {sha}: nothing to record")
    run_id = max(runs, key=lambda r: (r["created_at"], r["id"]))["id"]
    run_raw = _gh(f"repos/{REPOSITORY}/actions/runs/{run_id}")
    run = json.loads(run_raw)
    if run.get("status") != "completed":
        raise EvidenceError(f"run {run_id} of {sha} is {run.get('status')}: not recorded yet")
    jobs_raw = _gh(f"repos/{REPOSITORY}/actions/runs/{run_id}/jobs?filter=all&per_page=100")
    jobs = json.loads(jobs_raw)["jobs"]
    logs = {
        j["id"]: _gh(f"repos/{REPOSITORY}/actions/jobs/{j['id']}/logs")
        for j in jobs
        if j.get("run_attempt") == run.get("run_attempt")
    }
    base = root / EVIDENCE / sha
    base.mkdir(parents=True, exist_ok=True)
    (base / "run.json").write_text(dump(run_record(run)), encoding="utf-8")
    (base / "jobs.json").write_bytes(jobs_raw)
    for job_id, raw in logs.items():
        (base / f"job_{job_id}.log").write_bytes(raw)
    (base / "tree.json").write_text(dump(commit_tree(root, sha)), encoding="utf-8")
    if with_ledger:
        (root / LEDGER).write_text(dump(fetch_ledger(root)), encoding="utf-8")


# --------------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch", help="record the run of one commit (network, GET only)")
    f.add_argument("--sha", required=True)
    f.add_argument("--no-ledger", action="store_true", help="leave runs_ledger.json as it is")
    sub.add_parser("build", help="write the receipt from the committed evidence (offline)")
    sub.add_parser("check", help="the committed receipt is what the evidence gives (offline)")
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            fetch(ROOT, args.sha, with_ledger=not args.no_ledger)
        receipt = build_receipt(ROOT)
    except EvidenceError as exc:
        print(f"ci-receipt: {exc}", file=sys.stderr)
        return 2
    text = dump(receipt)
    path = ROOT / RECEIPT
    if args.command == "check":
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            print(
                f"ci-receipt: {RECEIPT} is not what the evidence gives; run build", file=sys.stderr
            )
            return 1
    else:
        path.write_text(text, encoding="utf-8")
    for o in receipt["observations"]:
        interpreters = ", ".join(str(j["interpreter"]) for j in o["jobs"])
        verdict = "green" if o["green_on_every_matrix_interpreter"] else "NOT GREEN"
        print(f"ci-receipt: {o['commit'][:12]} run {o['run']['id']} on {interpreters}: {verdict}")
    return 0 if receipt["all_observations_green"] or args.command != "check" else 1


if __name__ == "__main__":
    raise SystemExit(main())
