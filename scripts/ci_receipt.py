#!/usr/bin/env python3
"""Receipt of hosted CI runs of `make validate` (DECISIONS.md D062; ISSUES.md issue 16).

`fetch` asks the GitHub Actions API, read-only, for the `validate` workflow run of one commit and
stores what it returns under `data/manifests/ci_evidence/<commit>/`: the job records and each
job's log as returned, and the run record reduced to the fields the receipt reads, without
account names. It also stores what the commit itself says the run should
have done (the `validate` target list of its `Makefile` and the interpreter matrix of its
workflow file, read with `git show`), and refreshes a ledger of every run of the workflow,
failures included. `build` reads only those files and writes `data/manifests/ci_receipt.json` and the table
`docs/CI_OBSERVATIONS.md`; `check` rebuilds both in memory and compares bytes, so neither is typed.

    python scripts/ci_receipt.py fetch --sha <commit>   # network: `gh api`, GET only
    python scripts/ci_receipt.py refresh-ledger         # network: projection only, no exact evidence
    python scripts/ci_receipt.py record-prose-claim     # network: one typed claim, never evidence
    python scripts/ci_receipt.py build                  # offline: evidence -> receipt
    python scripts/ci_receipt.py check                  # offline: receipt is what evidence gives
    python scripts/ci_receipt.py head-status            # offline, git: where HEAD stands
    python scripts/ci_receipt.py head-check             # the same, as a gate before a tag

A receipt is about the commits it names and no other, and what it says of them falls in three
classes that are kept apart (DECISIONS.md D091):

- an observation: the job records and logs of one run are in the tree and every check is made on
  them. An observation may be not green; a run that failed is recorded like one that passed.
- a ledger row: the conclusion the API listed for a run at the time of the fetch, with nothing
  stored to check it against. A statement made by hand about a run (`prose_claims.json`) is
  weaker again, and is compared with the record once there is one.
- the run of the commit that holds the receipt. It cannot be in the receipt: the evidence of a
  run names the commit, and adding it makes another commit. `head-status` says, from git, which
  observed commit HEAD descends from and whether anything but the receipt's own files changed
  since. That is a statement about a difference of trees, never an observation of HEAD.

`all_observations_green` is about the first class only. Red/green evidence acquisition has one
further precondition before its first network request: the answering green commit carries a
faithful green local validate receipt under the receipt directory `scripts/integration_gate.py`
reads. That receipt is limited local evidence, never a hosted observation. No command here calls
a model, reads a key from the tree, or generates a split.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import importlib.util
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
PROSE_CLAIMS = f"{EVIDENCE}/prose_claims.json"
OBSERVATIONS_DOC = "docs/CI_OBSERVATIONS.md"
# What a commit may change and still be a recording commit: the evidence, and the two files
# `build` writes from it. A path is matched whole, or as a prefix when it ends in a slash.
RECORDING_PATHS = (f"{EVIDENCE}/", RECEIPT, OBSERVATIONS_DOC)
# DECISIONS.md D144. Files outside the recording paths that print a digest of the receipt, so
# that a recording moves them: the paper's provenance table lists every file a generated part
# is read from with the first characters of its SHA-256, and the receipt is one of them; the
# run-displacement operator packet also carries exact input digests of the receipt and ledger;
# the recursive-conversion readiness inventory carries one-line exact references to its
# receipt, ledger, justification and typed-claim inputs. They are not recording paths. A
# change to one of them is told apart from any other change only by `receipt_digest_only`,
# which reads both trees.
RUN_DISPLACEMENT_OPERATOR_PACKET = "data/integration/ci_run_displacement_operator_packet.json"
RECURSIVE_CONVERSION_READINESS = "data/integration/ci_recursive_conversion_readiness.json"
TEMPORARY_ROWS_DECISION_PACKET = (
    "data/integration/ci_temporary_rows_displacement_decision_packet.json"
)
MERGED_RUN_JUSTIFICATIONS = "data/manifests/ci_merged_run_justifications.json"
RECEIPT_DIGEST_HOLDERS = (
    RUN_DISPLACEMENT_OPERATOR_PACKET,
    RECURSIVE_CONVERSION_READINESS,
    TEMPORARY_ROWS_DECISION_PACKET,
    "paper/generated/tab-provenance.tex",
)
# The displacement packet is an exact input-provenance follower of the recording evidence: a
# recording moves both its receipt and ledger input digests. The recursive readiness inventory
# may move only the exact input-reference lines of the four CI recording inputs and the
# displacement packet it reads for the undecided owner question and still be a digest-only move;
# any inventory or readiness-content difference remains content. The paper
# provenance table may move only the receipt line. Anything else in either file remains content.
RECORDING_INPUT_DIGESTS_ALLOWED = {
    RUN_DISPLACEMENT_OPERATOR_PACKET: (LEDGER, RECEIPT),
    RECURSIVE_CONVERSION_READINESS: (
        LEDGER,
        RECEIPT,
        MERGED_RUN_JUSTIFICATIONS,
        PROSE_CLAIMS,
        RUN_DISPLACEMENT_OPERATOR_PACKET,
    ),
    TEMPORARY_ROWS_DECISION_PACKET: (
        LEDGER,
        RECEIPT,
        MERGED_RUN_JUSTIFICATIONS,
        PROSE_CLAIMS,
        RUN_DISPLACEMENT_OPERATOR_PACKET,
        RECURSIVE_CONVERSION_READINESS,
    ),
    "paper/generated/tab-provenance.tex": (RECEIPT,),
}
DIGEST_LENGTH = 12
REPOSITORY = "caiotheodoro/contabench"
WORKFLOW_PATH = ".github/workflows/validate.yml"
SCHEMA_VERSION = "2.0.0"
LEDGER_SCHEMA_VERSION = "1.0.0"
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


@functools.lru_cache(maxsize=1)
def _integration_gate_module():
    """The validate-receipt reader beside this script, loaded without a package dependency."""
    spec = importlib.util.spec_from_file_location(
        "_ci_receipt_integration_gate", Path(__file__).with_name("integration_gate.py")
    )
    if spec is None or spec.loader is None:
        raise EvidenceError("scripts/integration_gate.py cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_receipt_refusal(root: Path, sha: str) -> str | None:
    """Why the exact green commit lacks a faithful green local validate receipt.

    This fails closed: a missing or unreadable push-gate configuration, receipt directory or
    git object is a refusal, never a missing check. The receipt remains the limited local
    evidence `integration_gate.py` defines; this function only applies that existing rule.
    """
    try:
        gate = _integration_gate_module()
        config = gate.gate_config(root)
        return gate.receipt_refusal(
            root, sha, gate.receipts_dir(root), config["required_command"], require_green=True
        )
    except Exception as exc:
        return f"the validate-receipt reader failed closed: {exc}"


def require_green_validate_receipt(root: Path, green: str) -> None:
    """Refuse hosted-evidence acquisition at a green head that was not locally validated."""
    why = validate_receipt_refusal(root, green)
    if why is not None:
        raise EvidenceError(
            "the answering green commit has no faithful green local validation receipt: "
            f"{why}; nothing written"
        )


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
        # Read from the log only for a job the API did not conclude `success`; for a job that
        # passed, the last sub-target entered is not one that failed.
        "failure": (
            None
            if job.get("status") == "completed" and job.get("conclusion") == "success"
            else diagnose_failed_log(raw_log)
        ),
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


def _instant(value: Any) -> datetime | None:
    """An API timestamp (`2026-12-02T10:19:32Z`), or None for anything else."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError:
        return None


def _not_before(later: Any, earlier: Any) -> bool:
    a, b = _instant(later), _instant(earlier)
    return a is not None and b is not None and a >= b


def _build_run_observation(root: Path, base: str, sha: str) -> dict[str, Any]:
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

    other_attempts = [j for j in jobs if j.get("run_attempt") != run.get("run_attempt")]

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
        "run_was_created_no_earlier_than_the_commit": _not_before(
            run.get("created_at"), (run.get("head_commit") or {}).get("timestamp")
        ),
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
    out = {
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
        "checks_not_passed": sorted(
            [name for name, ok in checks.items() if not ok]
            + [
                f"{j['name']}: {name}"
                for j in job_records
                for name, ok in j["checks"].items()
                if not ok
            ]
        ),
        "evidence_sha256": {rel: sha256_bytes(data) for rel, data in sorted(files.items())},
    }
    # DECISIONS.md D103. Every check above is made on the attempt the run record names. When
    # that is not the first attempt, or `jobs.json` holds jobs of another one, the run was
    # made again on the same commit, and a verdict that did not say so would hide what the
    # earlier attempt concluded. The key is added only then, so an observation of a run made
    # once rebuilds unchanged.
    if other_attempts or run.get("run_attempt") != 1:
        out["other_attempts"] = {
            "what": (
                "The run of this commit was attempted more than once. The checks and the "
                "verdict are of run_attempt_observed alone. No log of another attempt is "
                "stored; jobs lists what jobs.json holds of them, which may be nothing."
            ),
            "run_attempt_observed": run.get("run_attempt"),
            "jobs": sorted(
                (
                    {
                        "run_attempt": j.get("run_attempt"),
                        "name": j.get("name"),
                        "conclusion": j.get("conclusion"),
                    }
                    for j in other_attempts
                ),
                key=lambda j: (str(j["run_attempt"]), str(j["name"])),
            ),
            "any_not_success": any(j.get("conclusion") != "success" for j in other_attempts),
        }
    return out


def build_observation(root: Path, sha: str) -> dict[str, Any]:
    """The canonical observation of one commit, plus any exact same-commit observations.

    The canonical files directly under ``ci_evidence/<sha>/`` are the latest listed run the
    recording rules allow that commit to carry. Exact evidence of another run of the same
    commit may live under ``runs/<run-id>/``; it is never folded into the canonical verdict.
    """
    base = f"{EVIDENCE}/{sha}"
    out = _build_run_observation(root, base, sha)
    runs_dir = root / base / "runs"
    if runs_dir.exists():
        supplementary = []
        seen = {out["run"]["id"]}
        for path in sorted(
            runs_dir.iterdir(), key=lambda p: int(p.name) if p.name.isdigit() else -1
        ):
            if not path.is_dir() or not path.name.isdigit():
                raise EvidenceError(f"{base}/runs holds a non-run-id entry: {path.name}")
            run_id = int(path.name)
            if run_id in seen:
                raise EvidenceError(f"{base}/runs/{run_id} duplicates another stored run")
            seen.add(run_id)
            extra = _build_run_observation(root, f"{base}/runs/{run_id}", sha)
            if extra["run"]["id"] != run_id:
                raise EvidenceError(
                    f"{base}/runs/{run_id} holds run {extra['run']['id']}: exact evidence is misfiled"
                )
            supplementary.append(extra)
        if supplementary:
            out["other_observed_runs_of_this_commit"] = sorted(
                supplementary,
                key=lambda o: (o["run"]["created_at"] or "", o["run"]["id"]),
            )
    return out


def iter_run_observations(observation: dict[str, Any]) -> list[dict[str, Any]]:
    """The canonical observation and every exact supplementary observation of its commit."""
    return [observation, *observation.get("other_observed_runs_of_this_commit", [])]


def summarise_ledger(ledger: dict[str, Any], observed_run_ids: set[Any]) -> dict[str, Any]:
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
            # True: the run is also an observation, with its job records and logs in the tree.
            # False: this row is all the tree holds of the run.
            "observed": r["id"] in observed_run_ids,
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
        "n_runs_observed": sum(1 for r in runs if r["id"] in observed_run_ids),
        "n_runs_ledger_only": sum(1 for r in runs if r["id"] not in observed_run_ids),
        "n_runs_without_a_conclusion": sum(1 for r in runs if r["conclusion"] is None),
        "runs_not_success": failed,
    }


_LEDGER_RUN_FIELDS = (
    "run_number",
    "run_attempt",
    "event",
    "head_branch",
    "status",
    "conclusion",
    "created_at",
    "html_url",
)


def concluded_nothing_on_another_branch(
    later: dict[str, Any], observed: dict[str, Any], runs: list[dict[str, Any]]
) -> bool:
    """DECISIONS.md D161. A run of an observed commit, listed after the observed run, that
    concluded nothing about the commit: it was made on another branch than the observed run,
    it concluded `cancelled`, every job of it concluded `cancelled` with no failed test read
    from its log, and the ledger lists a later run on its branch (the push that superseded it).
    The same condition as the kind `cancelled_before_any_job_failed` of
    `scripts/ci_merged_runs.py` (D143), with the branch added. A run with a job that failed, or
    a cancelled run on the observed run's own branch, is not of this kind."""
    jobs = later.get("jobs") or []
    return (
        later.get("head_branch") != observed.get("head_branch")
        and later.get("conclusion") == "cancelled"
        and bool(jobs)
        and all(j.get("conclusion") == "cancelled" and not job_failure_signal_read(j) for j in jobs)
        and any(
            r.get("head_branch") == later.get("head_branch")
            and (r["created_at"], r["id"]) > (later["created_at"], later["id"])
            for r in runs
        )
    )


def ledger_row_of(observation: dict[str, Any], runs: list[dict[str, Any]]) -> dict[str, Any]:
    """The ledger's row for an observed run, compared with what the run's own record says."""
    run = observation["run"]
    rows = [r for r in runs if r["id"] == run["id"]]
    of_commit = [r for r in runs if r["head_sha"] == observation["commit"]]
    row = rows[0] if len(rows) == 1 else None
    disagree: list[str] = []
    if row is not None:
        disagree = [k for k in _LEDGER_RUN_FIELDS if row.get(k) != run.get(k)]
        if row.get("head_sha") != observation["commit"]:
            disagree.append("head_sha")
        listed_jobs = sorted((j["name"], j["conclusion"]) for j in row.get("jobs") or [])
        if listed_jobs != sorted((j["name"], j["conclusion"]) for j in observation["jobs"]):
            disagree.append("jobs")
    latest = max(of_commit, key=lambda r: (r["created_at"], r["id"])) if of_commit else None
    later = [
        r
        for r in of_commit
        if row is not None and (r["created_at"], r["id"]) > (row["created_at"], row["id"])
    ]
    out = {
        "n_rows_with_this_run_id": len(rows),
        "n_rows_of_this_commit": len(of_commit),
        "fields_that_disagree": sorted(disagree),
        "is_the_latest_listed_run_of_this_commit": row is not None
        and latest is not None
        and latest["id"] == row["id"],
        # DECISIONS.md D161. A later run of the commit that concluded nothing on another branch
        # (see `concluded_nothing_on_another_branch`) does not displace the observed run; any
        # other later run does. Named in `other_listed_runs_of_this_commit` either way.
        "every_later_listed_run_of_this_commit_concluded_nothing_on_another_branch": row is not None
        and all(concluded_nothing_on_another_branch(r, row, runs) for r in later),
    }
    # DECISIONS.md D103. Another run of the same commit is a ledger row and not an observation,
    # but a commit shown green whose other run failed is not simply green. Named only when
    # there is one, so the row of a commit that ran once rebuilds unchanged.
    others = [r for r in of_commit if r["id"] != run["id"]]
    if others:
        out["other_listed_runs_of_this_commit"] = [
            {
                "run_id": r["id"],
                "created_at": r["created_at"],
                "conclusion": r["conclusion"],
                "created_before_the_observed_run": (r["created_at"], r["id"])
                < (run["created_at"] or "", run["id"]),
                **(
                    {}
                    if row is None or (r["created_at"], r["id"]) < (row["created_at"], row["id"])
                    else {
                        "concluded_nothing_on_another_branch": concluded_nothing_on_another_branch(
                            r, row, runs
                        )
                    }
                ),
            }
            for r in sorted(others, key=lambda r: (r["created_at"], r["id"]))
        ]
    return out


def ledger_checks(ledger: dict[str, Any], observations: list[dict[str, Any]]) -> dict[str, bool]:
    """What the ledger and the observations must say of each other. Nothing here is fetched:
    a ledger that is wrong in a way that agrees with the stored runs is not detected."""
    runs = ledger["runs"]
    ids = [r["id"] for r in runs]
    rows = [o["ledger_row"] for o in observations]
    fetched = _instant(ledger.get("fetched_at"))
    ended = [_instant(o["run"]["updated_at"]) for o in observations]
    return {
        "run_ids_are_unique": len(ids) == len(set(ids)),
        "runs_are_in_order_of_creation": [(r["created_at"], r["id"]) for r in runs]
        == sorted((r["created_at"], r["id"]) for r in runs),
        "every_observed_run_is_listed_once": all(r["n_rows_with_this_run_id"] == 1 for r in rows),
        "every_listed_row_agrees_with_the_observed_run": all(
            r["n_rows_with_this_run_id"] == 1 and r["fields_that_disagree"] == [] for r in rows
        ),
        "every_observed_run_is_the_latest_listed_run_of_its_commit_that_concluded_something": all(
            r["is_the_latest_listed_run_of_this_commit"]
            or r["every_later_listed_run_of_this_commit_concluded_nothing_on_another_branch"]
            for r in rows
        ),
        "fetched_no_earlier_than_every_observed_run_ended": fetched is not None
        and all(e is not None and fetched >= e for e in ended),
    }


_CLAIM_KEYS = {"run_id", "head_sha", "claimed_conclusion", "claimed_in"}
_CLAIM_CONCLUSIONS = {"success", "failure", "cancelled"}


def read_prose_claims(
    root: Path, observations: list[dict[str, Any]], ledger: dict[str, Any]
) -> dict[str, Any]:
    """Statements about a hosted run that were typed, each set beside what the tree records.

    `prose_claims.json` is typed by hand or appended by the narrow `record-prose-claim`
    command after a read-only completed-run check. A row in it is a claim and never evidence:
    it adds no observation and no ledger row, and it is reported `contradicted` as soon as a
    record of the run exists that says otherwise.
    """
    raw = _read(root, PROSE_CLAIMS)
    try:
        doc = json.loads(raw)
        claims = doc["claims"]
    except (ValueError, KeyError, TypeError) as exc:
        raise EvidenceError(f"{PROSE_CLAIMS} is not a claims file: {exc}") from exc
    if not isinstance(claims, list):
        raise EvidenceError(f"{PROSE_CLAIMS}: claims is not a list")
    by_run = {o["run"]["id"]: o for o in observations}
    listed = {r["id"]: r for r in ledger["runs"]}
    out: list[dict[str, Any]] = []
    seen: set[int] = set()
    for claim in claims:
        if not isinstance(claim, dict) or set(claim) != _CLAIM_KEYS:
            raise EvidenceError(
                f"{PROSE_CLAIMS}: a claim has keys other than {sorted(_CLAIM_KEYS)}"
            )
        run_id, sha = claim["run_id"], claim["head_sha"]
        if (
            type(run_id) is not int
            or not isinstance(sha, str)
            or not _SHA.match(sha)
            or claim["claimed_conclusion"] not in _CLAIM_CONCLUSIONS
            or not isinstance(claim["claimed_in"], str)
            or not claim["claimed_in"]
        ):
            raise EvidenceError(f"{PROSE_CLAIMS}: malformed claim about run {run_id!r}")
        if run_id in seen:
            raise EvidenceError(f"{PROSE_CLAIMS}: run {run_id} is claimed twice")
        seen.add(run_id)
        recorded: dict[str, Any] | None = None
        if run_id in by_run:
            state = "recorded_as_observation"
            obs = by_run[run_id]
            recorded = {"head_sha": obs["commit"], "conclusion": obs["run"]["conclusion"]}
        elif run_id in listed:
            state = "ledger_row_only"
            row = listed[run_id]
            recorded = {"head_sha": row["head_sha"], "conclusion": row["conclusion"]}
        else:
            state = "not_recorded"
        out.append(
            {
                **{key: claim[key] for key in sorted(_CLAIM_KEYS)},
                "state": state,
                "recorded": recorded,
                "contradicted": None
                if recorded is None
                else recorded != {"head_sha": sha, "conclusion": claim["claimed_conclusion"]},
            }
        )
    out.sort(key=lambda c: c["run_id"])
    return {
        "path": PROSE_CLAIMS,
        "sha256": sha256_bytes(raw),
        "what": (
            "Statements about a hosted run typed into a document of this repository, compared "
            "with the record. A claim in state not_recorded rests on the sentence named in "
            "claimed_in and on nothing in the tree."
        ),
        "claims": out,
        "n_not_recorded": sum(1 for c in out if c["state"] == "not_recorded"),
        "n_contradicted": sum(1 for c in out if c["contradicted"] is True),
    }


def _brief(observation: dict[str, Any]) -> dict[str, Any]:
    return {
        "commit": observation["commit"],
        "run_id": observation["run"]["id"],
        "created_at": observation["run"]["created_at"],
        "green": observation["green_on_every_matrix_interpreter"],
    }


def coverage(
    observations: list[dict[str, Any]], ledger: dict[str, Any], claims: dict[str, Any]
) -> dict[str, Any]:
    """The three classes of statement about a run, counted apart."""
    green = [o for o in observations if o["green_on_every_matrix_interpreter"]]
    red = [o for o in observations if not o["green_on_every_matrix_interpreter"]]
    return {
        "observations": {
            "what": (
                "Runs whose job records and logs are in the tree. all_observations_green is "
                "about these and nothing else."
            ),
            "n": len(observations),
            "n_green": len(green),
            "n_not_green": len(red),
            "not_green": [
                {
                    **_brief(o),
                    "run_conclusion": o["run"]["conclusion"],
                    "failed": [
                        {"job": j["name"], **j["failure"]}
                        for j in o["jobs"]
                        if j["failure"] is not None
                    ],
                }
                for o in red
            ],
            "latest": _brief(observations[-1]),
            "latest_green": _brief(green[-1]) if green else None,
        },
        "ledger_rows_only": {
            "what": (
                "Runs the ledger lists that are not observations: the conclusion the API "
                "listed at fetched_at, with no job record or log stored. A run created after "
                "fetched_at is not in the ledger at all."
            ),
            "n": ledger["n_runs_ledger_only"],
            "n_not_success": sum(1 for r in ledger["runs_not_success"] if not r["observed"]),
        },
        "prose_only": {
            "what": (
                "Runs a document of this repository speaks of that are in neither the "
                "observations nor the ledger."
            ),
            "n": claims["n_not_recorded"],
            "run_ids": [c["run_id"] for c in claims["claims"] if c["state"] == "not_recorded"],
        },
        "the_commit_that_holds_this_receipt": {
            "what": (
                "Never an observation here: evidence of a run names its commit, and adding "
                "the evidence makes another commit. `scripts/ci_receipt.py head-status` reads "
                "git and reports the observed commit HEAD descends from and whether anything "
                "outside recording_paths changed since. That is a difference of trees, not a "
                "run."
            ),
            "recording_paths": list(RECORDING_PATHS),
        },
    }


def build_receipt(root: Path) -> dict[str, Any]:
    ev = root / EVIDENCE
    shas = sorted(p.name for p in ev.iterdir() if p.is_dir() and _SHA.match(p.name))
    if not shas:
        raise EvidenceError(f"no observation under {EVIDENCE}")
    observations = [build_observation(root, sha) for sha in shas]
    observations.sort(key=lambda o: (o["run"]["created_at"] or "", o["commit"]))
    run_observations = [r for o in observations for r in iter_run_observations(o)]
    run_observations.sort(key=lambda o: (o["run"]["created_at"] or "", o["commit"], o["run"]["id"]))
    ledger_raw = _read(root, LEDGER)
    ledger = json.loads(ledger_raw)
    for o in observations:
        o["ledger_row"] = ledger_row_of(o, ledger["runs"])
    checks = ledger_checks(ledger, observations)
    summary = summarise_ledger(ledger, {o["run"]["id"] for o in run_observations})
    claims = read_prose_claims(root, run_observations, ledger)
    return {
        "schema_version": SCHEMA_VERSION,
        "built_by": "scripts/ci_receipt.py build",
        "repository": REPOSITORY,
        "workflow_path": WORKFLOW_PATH,
        "scope": (
            "Each observation is of one commit. A commit that is not listed has not been "
            "observed in CI by this receipt, whatever its parent's result. The commit that "
            "records an observation cannot hold its own run. An observation may be not "
            "green: a run that failed is recorded like one that passed."
        ),
        "observations": observations,
        "all_observations_green": all(
            o["green_on_every_matrix_interpreter"] for o in run_observations
        ),
        "all_observations_green_scope": (
            "True when every run stored under ci_evidence passed every check made on it. It "
            "says nothing of a ledger row, of a run known from prose only, of a run made "
            "after ledger.fetched_at, or of the commit that holds this file; see coverage."
        ),
        "coverage": coverage(run_observations, summary, claims),
        "ledger": {
            "path": LEDGER,
            "sha256": sha256_bytes(ledger_raw),
            **summary,
            "checks": checks,
            "consistent_with_the_observations": all(checks.values()),
        },
        "prose_claims": claims,
    }


def verdict_cell(observation: dict[str, Any]) -> str:
    """The verdict of one observation, with every other attempt or run of the commit beside it.

    A commit that was run again is never shown with the bare word: the cell says which attempt
    the verdict is of and what the tree holds of the others (DECISIONS.md D103).
    """
    cell = "green" if observation["green_on_every_matrix_interpreter"] else "**not green**"
    notes: list[str] = []
    attempts = observation.get("other_attempts")
    if attempts is not None:
        concluded = sorted({str(j["conclusion"]) for j in attempts["jobs"]})
        notes.append(
            f"attempt `{attempts['run_attempt_observed']}` of the run; jobs of other attempts: "
            + (", ".join(concluded) if concluded else "none recorded")
        )
    exact_same_commit = {
        o["run"]["id"] for o in observation.get("other_observed_runs_of_this_commit", [])
    }
    for other in (observation.get("ledger_row") or {}).get("other_listed_runs_of_this_commit", []):
        notes.append(
            f"run `{other['run_id']}` of the same commit, created "
            f"{'before' if other['created_before_the_observed_run'] else 'after'} this one, "
            f"is listed as {other['conclusion'] or 'not concluded'}"
            + (", exact evidence stored" if other["run_id"] in exact_same_commit else "")
            + (
                ", every job cancelled with no failed test, on another branch, superseded there"
                if other.get("concluded_nothing_on_another_branch")
                else ""
            )
        )
    return cell if not notes else f"{cell} ({'; '.join(notes)})"


def render_observations_doc(receipt: dict[str, Any]) -> str:
    """`docs/CI_OBSERVATIONS.md`: the receipt as a table. Written by `build`, never by hand."""
    cov = receipt["coverage"]
    ledger = receipt["ledger"]
    lines = [
        "# Hosted CI: what is observed, what is only listed, what is only said",
        "",
        f"Generated by `scripts/ci_receipt.py build` from `{RECEIPT}`; do not edit. "
        "`make ci-receipt-check` fails if this file is not what the evidence gives. "
        "The protocol is `docs/CI_RECEIPT.md`.",
        "",
        "## Observations",
        "",
        "A run whose job records and logs are in the tree. One row per commit.",
        "",
        "| Commit | Run | Branch | Created | Interpreters | Verdict | Sub-target that failed | Tests that failed |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for o in receipt["observations"]:
        failures = [j["failure"] for j in o["jobs"] if j["failure"] is not None]
        subtargets = sorted({f["failed_subtarget"] for f in failures if f["failed_subtarget"]})
        tests = sorted({t for f in failures for t in f["failed_tests"]})
        lines.append(
            "| `{}` | `{}` | `{}` | {} | {} | {} | {} | {} |".format(
                o["commit"],
                o["run"]["id"],
                o["run"]["head_branch"],
                o["run"]["created_at"],
                ", ".join(str(j["interpreter"]) for j in o["jobs"]),
                verdict_cell(o),
                ", ".join(f"`{t}`" for t in subtargets) or "none",
                "<br>".join(f"`{t}`" for t in tests) or "none",
            )
        )
    obs = cov["observations"]
    lines += [
        "",
        f"`all_observations_green` is `{str(receipt['all_observations_green']).lower()}`: "
        f"green `{obs['n_green']}`, not green `{obs['n_not_green']}`, of `{obs['n']}` "
        "observations. The field is about the rows above only.",
        "",
        "## Ledger rows that are not observations",
        "",
        f"`{LEDGER}` was fetched at {ledger['fetched_at']} and lists `{ledger['n_runs']}` runs "
        f"of the workflow; `{ledger['n_runs_observed']}` are the observations above and "
        f"`{ledger['n_runs_ledger_only']}` are rows only, of which "
        f"`{cov['ledger_rows_only']['n_not_success']}` did not conclude `success` and "
        f"`{ledger['n_runs_without_a_conclusion']}` had no conclusion yet. A row is the "
        "conclusion the API listed; no job record or log of it is stored. A run created after "
        "the fetch is not listed.",
        "",
        "| Run | Branch | Commit | Created | Conclusion | Sub-target running | Observed |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in ledger["runs_not_success"]:
        subtargets = sorted({j["failed_subtarget"] for j in r["jobs"] if j["failed_subtarget"]})
        lines.append(
            "| `{}` | `{}` | `{}` | {} | {} | {} | {} |".format(
                r["run_id"],
                r["head_branch"],
                r["head_sha"],
                r["created_at"],
                r["conclusion"],
                ", ".join(f"`{t}`" for t in subtargets) or "none",
                "yes" if r["observed"] else "no",
            )
        )
    lines += [
        "",
        "Ledger against observations: "
        + "; ".join(
            f"`{name}` {'holds' if ok else '**does not hold**'}"
            for name, ok in ledger["checks"].items()
        )
        + ".",
        "",
        "## Runs spoken of in prose",
        "",
        f"`{PROSE_CLAIMS}` is typed. Each row is a claim, set beside the record when there is one.",
        "",
        "| Run | Commit | Claimed | Claimed in | State | Contradicted |",
        "|---|---|---|---|---|---|",
    ]
    for c in receipt["prose_claims"]["claims"]:
        lines.append(
            "| `{}` | `{}` | {} | {} | `{}` | {} |".format(
                c["run_id"],
                c["head_sha"],
                c["claimed_conclusion"],
                c["claimed_in"],
                c["state"],
                {None: "no record to compare", True: "**yes**", False: "no"}[c["contradicted"]],
            )
        )
    if not receipt["prose_claims"]["claims"]:
        lines.append("| none | | | | | |")
    lines += [
        "",
        "## The commit that holds this file",
        "",
        "It is not in the first table and cannot be. `make ci-head-status` reads git and says "
        "which observed commit `HEAD` descends from and whether a file outside "
        + ", ".join(f"`{p}`" for p in RECORDING_PATHS)
        + " changed since. It writes nothing, and its answer is about a difference of trees.",
        "",
    ]
    return "\n".join(lines)


def write_build(root: Path, receipt: dict[str, Any]) -> None:
    """Write the two files `build` owns from an already-built receipt."""
    (root / RECEIPT).write_text(dump(receipt), encoding="utf-8")
    (root / OBSERVATIONS_DOC).write_text(render_observations_doc(receipt), encoding="utf-8")


# --------------------------------------------------------------------------------------------
# Where a commit stands (offline; reads git and the receipt, writes nothing)
# --------------------------------------------------------------------------------------------

HEAD_STATES = {
    "observed_green": "The commit has a green observation in the receipt read.",
    "observed_not_green": "The commit has an observation in the receipt read, and it is not green.",
    "recording_only_since_green": (
        "No observation of the commit. The one observed commit it descends from most "
        "recently is green, and only recording paths differ between the two trees."
    ),
    "recording_and_derived_since_green": (
        "No observation of the commit. The one observed commit it descends from most "
        "recently is green, and outside the recording paths the two trees differ only in the "
        "digest of the receipt a listed file prints, which is the digest of the receipt this "
        "commit holds. Not accepted by default."
    ),
    "content_since_green": (
        "No observation of the commit. Every observed commit it descends from most recently "
        "is green, and files outside the recording paths differ, or there is more than one."
    ),
    "last_observed_ancestor_not_green": (
        "No observation of the commit, and an observed commit it descends from most "
        "recently is not green."
    ),
    "no_observed_ancestor": "The commit descends from no observed commit.",
}
# What a gate before a tag accepts by default. Neither is an observation of a later commit.
HEAD_STATES_ACCEPTED = ("observed_green", "recording_only_since_green")


def is_recording_path(path: str) -> bool:
    return any(path.startswith(p) if p.endswith("/") else path == p for p in RECORDING_PATHS)


def _blob(root: Path, sha: str, rel: str) -> bytes | None:
    """The bytes of `rel` in the tree of `sha`, or None when that tree has no such file."""
    held = subprocess.run(
        ["git", "show", f"{sha}:{rel}"], cwd=root, capture_output=True, check=False
    )
    return held.stdout if held.returncode == 0 else None


def _names_the_receipt(line: str) -> bool:
    """The line names the receipt's path, read through the TeX the provenance table writes."""
    plain = line.replace("\\allowbreak{}", "").replace("\\_", "_")
    return RECEIPT in plain


def _plain_digest_line(line: str) -> str:
    return line.replace("\\allowbreak{}", "").replace("\\_", "_")


def receipt_digest_only(root: Path, base: str, sha: str, rel: str) -> dict[str, Any]:
    """Whether `rel` at `sha` is `rel` at `base` with only recording-input digests moved.

    For the paper provenance table this is the one line that names the receipt, exactly as
    D144 required. The run-displacement operator packet is a machine-readable provenance
    follower of the recording evidence, so its receipt and ledger input lines may move
    together; each moved digest must be the digest of the file named on that line in the
    tree it is read from. Read git objects only. Nothing is rendered or rebuilt here: the
    comparison says the file moved as a recording moves it, given that it was current at
    `base`; it never says the file's own check passes.
    """

    def no(why: str) -> dict[str, Any]:
        return {"path": rel, "only_recording_input_digests_moved": False, "why_not": why}

    old_file, new_file = _blob(root, base, rel), _blob(root, sha, rel)
    if old_file is None or new_file is None:
        return no("the file is in one of the two trees only")
    old_receipt, new_receipt = _blob(root, base, RECEIPT), _blob(root, sha, RECEIPT)
    if old_receipt is None or new_receipt is None:
        return no("one of the two trees holds no receipt")
    old_receipt_digest = sha256_bytes(old_receipt)[:DIGEST_LENGTH]
    new_receipt_digest = sha256_bytes(new_receipt)[:DIGEST_LENGTH]
    if old_receipt_digest == new_receipt_digest:
        return no("the receipt did not move, so nothing printed from it did")
    old_lines, new_lines = old_file.split(b"\n"), new_file.split(b"\n")
    if len(old_lines) != len(new_lines):
        return no("a line was added or removed")
    differing = [n for n, (a, b) in enumerate(zip(old_lines, new_lines, strict=True)) if a != b]
    if not differing:
        return no("the file did not move with the receipt")
    allowed = RECORDING_INPUT_DIGESTS_ALLOWED.get(rel, (RECEIPT,))
    if rel not in RECORDING_INPUT_DIGESTS_ALLOWED and len(differing) != 1:
        return no(f"{len(differing)} lines differ, not one")
    if rel == "paper/generated/tab-provenance.tex" and len(differing) != 1:
        return no(f"{len(differing)} lines differ, not one")
    saw_receipt = False
    for line_no in differing:
        try:
            was = old_lines[line_no].decode("utf-8")
            now = new_lines[line_no].decode("utf-8")
        except UnicodeDecodeError:
            return no("the line that differs is not text")
        was_plain, now_plain = _plain_digest_line(was), _plain_digest_line(now)
        targets = [path for path in allowed if path in was_plain and path in now_plain]
        if not targets:
            if len(differing) == 1 and RECEIPT not in allowed:
                return no("the line that differs does not name the receipt")
            if len(differing) == 1 and RECEIPT not in was_plain:
                return no("the line that differs does not name the receipt")
            return no("a differing line names neither the receipt nor the run ledger")
        target = targets[0]
        old_blob = old_receipt if target == RECEIPT else _blob(root, base, target)
        new_blob = new_receipt if target == RECEIPT else _blob(root, sha, target)
        if old_blob is None or new_blob is None:
            return no(f"one of the two trees holds no {target}")
        old_full = sha256_bytes(old_blob)
        new_full = sha256_bytes(new_blob)
        old_digest = old_full[:DIGEST_LENGTH]
        new_digest = new_full[:DIGEST_LENGTH]
        # The packet prints full hashes; the paper table prints only DIGEST_LENGTH characters.
        # Compare at the precision the line actually prints.
        if old_full in was or new_full in now:
            if old_full == new_full:
                return no(f"{target} did not move, so nothing printed from it did")
        elif old_digest == new_digest:
            return no(f"{target} did not move, so nothing printed from it did")
        if was.count(old_full) == 1:
            replacement = was.replace(old_full, new_full)
        elif was.count(old_digest) == 1:
            replacement = was.replace(old_digest, new_digest)
        else:
            if target == RECEIPT:
                return no("the line did not print the digest of the earlier receipt once")
            return no(f"the line did not print the digest of the earlier {target} once")
        if replacement != now:
            if target == RECEIPT:
                return no("the line differs in more than the digest, or prints another digest")
            return no(
                f"the line differs in more than the digest of {target}, or prints another digest"
            )
        saw_receipt = saw_receipt or target == RECEIPT
    if not saw_receipt:
        return no("no differing line moves the digest of the receipt")
    return {"path": rel, "only_recording_input_digests_moved": True, "why_not": None}


def receipt_digest_printed(root: Path, sha: str) -> list[dict[str, Any]]:
    """For each listed file in the tree of `sha`: is the digest it prints this tree's receipt's?

    A commit that changed the receipt and left a listed file as it was holds the digest of an
    earlier receipt there, and the gate that rebuilds that file fails on it (D138).
    """
    receipt = _blob(root, sha, RECEIPT)
    out = []
    for rel in RECEIPT_DIGEST_HOLDERS:
        held = _blob(root, sha, rel)
        if held is None or receipt is None:
            continue
        digest = sha256_bytes(receipt)[:DIGEST_LENGTH]
        lines = [
            ln
            for ln in held.decode("utf-8", errors="replace").split("\n")
            if _names_the_receipt(ln)
        ]
        out.append(
            {
                "path": rel,
                "lines_naming_the_receipt": len(lines),
                "prints_the_digest_of_this_commits_receipt": bool(lines)
                and all(digest in ln for ln in lines),
            }
        )
    return out


@functools.lru_cache(maxsize=8192)
def _commit_exists(root: Path, commit: str) -> bool:
    done = subprocess.run(
        ["git", "cat-file", "-e", f"{commit}^{{commit}}"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    return done.returncode == 0


def _cannot_compare(root: Path, older: str, newer: str, detail: str) -> EvidenceError:
    return EvidenceError(f"git cannot compare {older[:12]} and {newer[:12]}: {detail}")


def _is_ancestor(root: Path, older: str, newer: str) -> bool:
    """Whether `older` is an ancestor of `newer`, with the transitive closure cached.

    The public behavior is the `git merge-base --is-ancestor` behavior this function has
    always exposed: a missing or unreadable commit is an error, never a false ancestry answer.
    The cache only avoids repeating that same immutable relation for commits already present
    in the repository.  Monkeypatching this function in the negative controls still controls
    every ancestry decision made by `head_status`.
    """
    try:
        indexes, ancestor_bits = _ancestor_closure_cached(root, newer)
    except EvidenceError as exc:
        raise _cannot_compare(root, older, newer, str(exc)) from exc
    older_bit = indexes.get(older)
    if older_bit is None or newer not in ancestor_bits:
        if not _commit_exists(root, older) or not _commit_exists(root, newer):
            raise _cannot_compare(root, older, newer, "a commit is not present")
        return False
    return bool(ancestor_bits[newer] & (1 << older_bit))


def _ancestor_closure(root: Path, rev: str) -> tuple[dict[str, int], dict[str, int]]:
    """Ancestor bitsets of every commit reachable from `rev`, read in one git process.

    `head_status` compares every observed commit with the head and then compares the observed
    ancestors with one another.  One `git merge-base` process per pair made that quadratic in
    the number of recorded runs and visibly nonlinear in the history of this repository.  The
    bitsets below are the same transitive ancestor relation, computed once from the parents
    printed by `git rev-list --topo-order --parents`.  A missing shallow boundary is simply not
    reachable beyond the boundary, as it was to the per-pair reader; tests that need deep
    history skip or fail through the existing history guard before they rely on this relation.
    """
    done = subprocess.run(
        ["git", "rev-list", "--topo-order", "--parents", rev],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise EvidenceError(done.stderr.strip())
    lines = done.stdout.splitlines()
    parents: dict[str, list[str]] = {}
    order: list[str] = []
    for line in lines:
        if not line:
            continue
        commit, *ps = line.split()
        if not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise EvidenceError(f"git rev-list printed no commit for {rev[:12]}")
        order.append(commit)
        parents[commit] = ps
    indexes: dict[str, int] = {}
    bits: dict[str, int] = {}
    # Topo order prints a child before its parents, so reversed order has every parent that is
    # inside the walked history before the child that unions it.
    for commit in reversed(order):
        indexes[commit] = len(indexes)
        value = 1 << indexes[commit]
        for parent in parents[commit]:
            value |= bits.get(parent, 0)
        bits[commit] = value
    return indexes, bits


@functools.lru_cache(maxsize=512)
def _ancestor_closure_cached(root: Path, rev: str) -> tuple[dict[str, int], dict[str, int]]:
    return _ancestor_closure(root, rev)


def unanswered_not_green(root: Path, receipt: dict[str, Any]) -> list[str]:
    """Not-green observations with no green observation of a commit that descends from them.

    A red commit stays red. It is answered when a later commit that contains it was observed
    green: the failure is then not the last thing the receipt knows of that line of history.
    """
    run_observations = [r for o in receipt["observations"] for r in iter_run_observations(o)]
    green = [o["commit"] for o in run_observations if o["green_on_every_matrix_interpreter"]]
    out = []
    for o in run_observations:
        if o["green_on_every_matrix_interpreter"]:
            continue
        red = o["commit"]
        if not any(g != red and _is_ancestor(root, red, g) for g in green):
            out.append(red)
    return out


def _committed_receipt(root: Path, sha: str) -> bytes | None:
    """The bytes of the receipt in the tree of `sha`, or None when that tree has none."""
    held = subprocess.run(
        ["git", "show", f"{sha}:{RECEIPT}"], cwd=root, capture_output=True, check=False
    )
    return held.stdout if held.returncode == 0 else None


def head_status(root: Path, receipt: dict[str, Any], rev: str = "HEAD") -> dict[str, Any]:
    """Where `rev` stands against the observations of `receipt`. Reads git; writes nothing."""
    sha = _git(root, "rev-parse", "--verify", f"{rev}^{{commit}}").strip()
    by_commit = {o["commit"]: o for o in receipt["observations"]}
    holds_this_receipt = _committed_receipt(root, sha) == dump(receipt).encode("utf-8")
    if holds_this_receipt and sha in by_commit:
        # Not reachable with real commits: the receipt would have to name the id of the
        # commit that contains it. Refuse before any ancestry walk, so the self-evidence
        # refusal does not depend on the shape or depth of the repository being inspected.
        raise EvidenceError(
            f"the receipt committed at {sha[:12]} lists an observation of {sha[:12]}: "
            "a commit cannot hold its own run"
        )
    observed_ancestors = [c for c in by_commit if c != sha and _is_ancestor(root, c, sha)]
    # The most recent: observed ancestors that no other observed ancestor descends from.
    frontier = sorted(
        c
        for c in observed_ancestors
        if not any(d != c and _is_ancestor(root, c, d) for d in observed_ancestors)
    )
    answered = [
        c
        for c in observed_ancestors
        if not by_commit[c]["green_on_every_matrix_interpreter"]
        and any(
            d != c
            and by_commit[d]["green_on_every_matrix_interpreter"]
            and _is_ancestor(root, c, d)
            for d in observed_ancestors
        )
    ]
    since: dict[str, Any] | None = None
    if len(frontier) == 1:
        base = frontier[0]
        # --no-renames: a file moved into the evidence directory is listed at both ends, so
        # the path it left counts as changed.
        changed = [
            p
            for p in _git(root, "diff", "--name-only", "--no-renames", base, sha).splitlines()
            if p
        ]
        outside = sorted(p for p in changed if not is_recording_path(p))
        commits = _git(root, "rev-list", f"{base}..{sha}").split()
        # D144. A file that prints the receipt's digest is still outside the recording paths.
        # Each one that changed is read in both trees; the others are content whatever they are.
        holders = [
            receipt_digest_only(root, base, sha, p) for p in outside if p in RECEIPT_DIGEST_HOLDERS
        ]
        explained = {h["path"] for h in holders if h["only_recording_input_digests_moved"]}
        since = {
            "observed_commit": base,
            "n_commits_since": len(commits),
            "n_paths_changed": len(changed),
            "n_paths_changed_outside_recording_paths": len(outside),
            "paths_changed_outside_recording_paths": outside[:50],
            "paths_list_is_complete": len(outside) <= 50,
            "receipt_digest_holders_changed": holders,
            "n_paths_changed_that_are_neither": len([p for p in outside if p not in explained]),
        }
    if sha in by_commit:
        own = by_commit[sha]["green_on_every_matrix_interpreter"]
        state = "observed_green" if own else "observed_not_green"
    elif not frontier:
        state = "no_observed_ancestor"
    elif not all(by_commit[c]["green_on_every_matrix_interpreter"] for c in frontier):
        state = "last_observed_ancestor_not_green"
    elif since is not None and since["n_paths_changed_outside_recording_paths"] == 0:
        state = "recording_only_since_green"
    elif since is not None and since["n_paths_changed_that_are_neither"] == 0:
        state = "recording_and_derived_since_green"
    else:
        state = "content_since_green"
    return {
        "commit": sha,
        "state": state,
        "meaning": HEAD_STATES[state],
        # False when the receipt read is a later one (a descendant's, or an uncommitted
        # rebuild): only then can the commit have an observation in it.
        "commit_holds_the_receipt_read": holds_this_receipt,
        "has_an_observation_in_this_receipt": sha in by_commit,
        "most_recent_observed_ancestors": [{**_brief(by_commit[c])} for c in frontier],
        "since_the_observed_ancestor": since,
        # Whether the files that print the receipt's digest print this commit's. False on a
        # commit that recorded a run and rebuilt nothing: its state can be the strongest one
        # and the gate that rebuilds the file still fails on it (D138, D144).
        "receipt_digest_printed_in_this_commit": receipt_digest_printed(root, sha),
        "not_green_observed_ancestors_answered_by_a_later_green_one": sorted(answered),
        "not_an_observation": (
            None
            if sha in by_commit
            else "No hosted run of this commit is in the receipt read. The state compares "
            "trees; `make validate` reads the recording paths too, so a commit that differs "
            "only there can still fail. Its run can only be recorded by a later commit."
        ),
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
    progress = read_validate_body(body)["pytest_progress"]
    return {
        "failed_subtarget": entered[-1] if entered else None,
        "failed_tests": tests,
        "pytest_progress": progress,
    }


def job_failure_signal_read(job: dict[str, Any]) -> bool:
    """A named failed test or a pytest failure/error progress marker was read from the job log."""
    progress = job.get("pytest_progress") or {}
    return bool(job.get("failed_tests")) or bool(progress.get("F") or progress.get("E"))


def completed_job_diagnosis_schema_current(job: dict[str, Any]) -> bool:
    """A completed non-success job carries enough log diagnosis for every cancellation rule.

    A non-empty failed-test list is already a failure signal, so progress counters are not
    needed to keep that row conservative. A row with no named failure needs the counters:
    cancellation before the final summary is exactly the case they distinguish.
    """
    return (
        job.get("status") != "completed"
        or job.get("conclusion") in ("success", "skipped")
        or bool(job.get("failed_tests"))
        or "pytest_progress" in job
        or "log_unavailable" in job
    )


def completed_run_ledger_rows_reusable(prior_run: dict[str, Any], api_run: dict[str, Any]) -> bool:
    """A completed immutable run row may be reused only when its job diagnosis schema is current."""
    return (
        prior_run.get("run_attempt") == api_run.get("run_attempt")
        and prior_run.get("head_sha") == api_run.get("head_sha")
        and prior_run.get("status") == api_run.get("status")
        and prior_run.get("conclusion") == api_run.get("conclusion")
        and prior_run.get("created_at") == api_run.get("created_at")
        and isinstance(prior_run.get("jobs"), list)
        and bool(prior_run.get("jobs"))
        and all(completed_job_diagnosis_schema_current(job) for job in prior_run["jobs"])
    )


def fetch_ledger(root: Path, log_cache: dict[int, bytes] | None = None) -> dict[str, Any]:
    """Every run of the workflow in the repository, with why each failed job failed.

    `log_cache` is exact evidence already read for this recording. The ledger's diagnosis may
    use it for the same job id, but the cached bytes are never written as ledger rows.
    When no cache is passed, committed exact evidence logs are used the same way. For an
    unchanged completed job already diagnosed in the committed ledger, the prior diagnosis is
    carried forward rather than fetched again: the run/job metadata is still read from the
    API, and the reuse is accepted only when run attempt, commit, job id, name, status,
    conclusion and failed-step list all match exactly.
    """
    if log_cache is None:
        log_cache = _committed_evidence_log_cache(root)
    try:
        prior_ledger = json.loads((root / LEDGER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        prior_ledger = {}
    prior_runs = {
        run.get("id"): run for run in prior_ledger.get("runs", []) if type(run.get("id")) is int
    }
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
        prior_run = prior_runs.get(r["id"])
        reusable = prior_run is not None and completed_run_ledger_rows_reusable(prior_run, r)
        if reusable:
            # A completed run attempt is immutable. The current run-list row above is still
            # the freshness/conclusion read; this reuse avoids repeating one immutable jobs
            # read (and immutable log diagnosis) for every historical run on every refresh.
            job_rows = prior_run["jobs"]
        else:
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
                    prior_job = None
                    if prior_run is not None:
                        prior_job = next(
                            (
                                old
                                for old in prior_run.get("jobs", [])
                                if old.get("id") == j["id"]
                                and old.get("name") == row["name"]
                                and old.get("status") == row["status"]
                                and old.get("conclusion") == row["conclusion"]
                                and old.get("failed_steps") == row["failed_steps"]
                            ),
                            None,
                        )
                    if (
                        prior_job is not None
                        and ("failed_subtarget" in prior_job or "log_unavailable" in prior_job)
                        and completed_job_diagnosis_schema_current(prior_job)
                    ):
                        row["failed_subtarget"] = prior_job.get("failed_subtarget")
                        row["failed_tests"] = prior_job.get("failed_tests", [])
                        if "pytest_progress" in prior_job:
                            row["pytest_progress"] = prior_job["pytest_progress"]
                        if "log_unavailable" in prior_job:
                            row["log_unavailable"] = prior_job["log_unavailable"]
                    else:
                        try:
                            raw_log = (log_cache or {}).get(j["id"])
                            if raw_log is None:
                                raw_log = _gh(f"repos/{REPOSITORY}/actions/jobs/{j['id']}/logs")
                            row.update(diagnose_failed_log(raw_log))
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
        "schema_version": LEDGER_SCHEMA_VERSION,
        "what": (
            "Projection, written by scripts/ci_receipt.py fetch, of every run of "
            f"{WORKFLOW_PATH} the GitHub Actions API listed for {REPOSITORY} at fetched_at. "
            "Not the raw API response: the fields kept are the ones below. failed_subtarget, "
            "failed_tests and pytest_progress are read from the log of a job that did not "
            "succeed, which is not stored; for a cancelled job failed_subtarget is the "
            "sub-target that was running when the job was cancelled, not one that failed, "
            "and pytest failure/error progress markers are failure signals even when no "
            "final failed-test summary was reached."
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


def collect_run(root: Path, sha: str, *, run_id: int | None = None) -> dict[str, Any]:
    """Read one completed run and everything an observation of it stores, writing nothing.

    The returned bundle is the unit a pair fetch can hold in memory while it reads the second
    run and the ledger. `run.json` and `tree.json` are projections rendered here; `jobs.json`
    and every log are the exact bytes the API returned.
    """
    sha = _git(root, "rev-parse", "--verify", f"{sha}^{{commit}}").strip()
    listed = json.loads(_gh(f"repos/{REPOSITORY}/actions/runs?head_sha={sha}&per_page=100"))
    runs = [r for r in listed.get("workflow_runs", []) if r.get("path") == WORKFLOW_PATH]
    if not runs:
        raise EvidenceError(f"no run of {WORKFLOW_PATH} for {sha}: nothing to record")
    if run_id is None:
        run_id = max(runs, key=lambda r: (r["created_at"], r["id"]))["id"]
    elif run_id not in {r["id"] for r in runs}:
        raise EvidenceError(
            f"run {run_id} is not a run of {WORKFLOW_PATH} at {sha}: nothing to record"
        )
    run_raw = _gh(f"repos/{REPOSITORY}/actions/runs/{run_id}")
    run = json.loads(run_raw)
    if run.get("head_sha") != sha or run.get("path") != WORKFLOW_PATH:
        raise EvidenceError(
            f"the record of run {run_id} is of {run.get('head_sha')} and "
            f"{run.get('path')}, not {sha} and {WORKFLOW_PATH}: nothing written"
        )
    if run.get("status") != "completed":
        raise EvidenceError(f"run {run_id} of {sha} is {run.get('status')}: not recorded yet")
    jobs_raw = _gh(f"repos/{REPOSITORY}/actions/runs/{run_id}/jobs?filter=all&per_page=100")
    jobs = json.loads(jobs_raw)["jobs"]
    logs = {
        j["id"]: _gh(f"repos/{REPOSITORY}/actions/jobs/{j['id']}/logs")
        for j in jobs
        if j.get("run_attempt") == run.get("run_attempt")
    }
    tree = commit_tree(root, sha)
    return {
        "sha": sha,
        "run_id": run_id,
        "run": run,
        "jobs_raw": jobs_raw,
        "jobs": jobs,
        "logs": logs,
        "tree": tree,
    }


def write_collected_run(
    root: Path, collected: dict[str, Any], *, supplementary: bool = False
) -> None:
    """Write a bundle of `collect_run`. Called only after every network read has succeeded.

    ``supplementary`` is for exact evidence of a non-latest run of a commit whose latest run is
    recorded canonically in the same conversion. It never replaces the canonical observation.
    """
    sha = collected["sha"]
    base = root / EVIDENCE / sha
    if supplementary:
        base = base / "runs" / str(collected["run_id"])
    base.mkdir(parents=True, exist_ok=True)
    (base / "run.json").write_text(dump(run_record(collected["run"])), encoding="utf-8")
    (base / "jobs.json").write_bytes(collected["jobs_raw"])
    for job_id, raw in collected["logs"].items():
        (base / f"job_{job_id}.log").write_bytes(raw)
    (base / "tree.json").write_text(dump(collected["tree"]), encoding="utf-8")


def _latest_listed_run(ledger: dict[str, Any], sha: str) -> dict[str, Any] | None:
    listed = [r for r in ledger["runs"] if r["head_sha"] == sha]
    return max(listed, key=lambda r: (r["created_at"], r["id"]), default=None)


def _check_latest_listed(ledger: dict[str, Any], sha: str, run_id: int) -> None:
    latest = _latest_listed_run(ledger, sha)
    if latest is None or latest["id"] != run_id:
        raise EvidenceError(
            f"run {run_id} of {sha} is not the latest run of the commit the ledger lists "
            f"({None if latest is None else latest['id']}): nothing written; "
            "fetch again"
        )


def fetch(root: Path, sha: str, *, with_ledger: bool = True, run_id: int | None = None) -> None:
    collected = collect_run(root, sha, run_id=run_id)
    sha = collected["sha"]
    run_id = collected["run_id"]
    # DECISIONS.md D122. Every request is made before anything is written, the ledger last, so
    # a fetch that stops part-way leaves the tree as it was. The ledger is read after the run:
    # if it lists another run of the commit as the latest, the commit was run again while this
    # fetch was reading, and the run just read is not the one to record.
    ledger = fetch_ledger(root) if with_ledger else None
    if ledger is not None:
        _check_latest_listed(ledger, sha, run_id)
    write_collected_run(root, collected)
    if ledger is not None:
        (root / LEDGER).write_text(dump(ledger), encoding="utf-8")


def unfinished_merged_ledger_rows(
    root: Path, ledger: dict[str, Any], rev: str = "HEAD"
) -> list[dict[str, Any]]:
    """Rows of commits in ``rev`` whose run had no conclusion in this ledger snapshot."""
    merged = set(_git(root, "rev-list", rev).split())
    return [
        {
            "run_id": run.get("id"),
            "head_sha": run.get("head_sha"),
            "status": run.get("status"),
            "conclusion": run.get("conclusion"),
        }
        for run in ledger.get("runs", [])
        if run.get("head_sha") in merged and run.get("conclusion") is None
    ]


def _committed_evidence_log_cache(root: Path) -> dict[int, bytes]:
    """Committed exact job-log bytes, keyed by job id, for ledger failure diagnosis.

    The ledger is only a projection: these bytes are not written again and no row becomes
    exact evidence by being read here. Reusing the committed bytes simply avoids another
    network read of an immutable log this repository already acquired under the evidence
    protocol. A missing or malformed file name is ignored; the uncached job is fetched.
    """
    cache: dict[int, bytes] = {}
    evidence = root / EVIDENCE
    if not evidence.is_dir():
        return cache
    for path in evidence.rglob("job_*.log"):
        try:
            job_id = int(path.name.removeprefix("job_").removesuffix(".log"))
        except ValueError:
            continue
        try:
            cache[job_id] = path.read_bytes()
        except OSError:
            continue
    return cache


def refresh_ledger_only(root: Path) -> dict[str, Any]:
    """Refresh only the run ledger, writing no run record, job record or log.

    The ordinary ``fetch`` is exact-run acquisition: it writes evidence of one commit and then
    refreshes the ledger. That is the wrong tool when the only lawful act is to update the
    projection and typed-debt coverage — for example when a successful head is still only a
    candidate and exact conversion is not yet lawful, or when a red run must wait for its green
    descendant. Here every network read still precedes the single write. The write is refused
    when the snapshot itself shows an unconcluded run of a commit in HEAD's history, because
    committing that projection would be stale under the ledger-freshness rule on arrival.
    """
    ledger = fetch_ledger(root)
    unfinished = unfinished_merged_ledger_rows(root, ledger)
    if unfinished:
        ids = ", ".join(str(row["run_id"]) for row in unfinished[:10])
        raise EvidenceError(
            "ledger refresh would record unconcluded run(s) of merged history "
            f"({ids}): nothing written; wait and inspect read-only"
        )
    (root / LEDGER).write_text(dump(ledger), encoding="utf-8")
    return {
        "schema": "contabench.ci_ledger_refresh.v1",
        "what": (
            "A ledger-only refresh. It writes no exact hosted evidence and does not make any "
            "row green, red, cancelled, permanent, converted or validated."
        ),
        "path": LEDGER,
        "fetched_at": ledger.get("fetched_at"),
        "n_runs": len(ledger.get("runs", [])),
        "n_not_success": sum(
            1 for run in ledger.get("runs", []) if run.get("conclusion") not in (None, "success")
        ),
        "unfinished_merged_runs": unfinished,
        "files_written": [LEDGER],
        "exact_evidence_written": False,
    }


def completed_run_for_prose_claim(root: Path, sha: str, run_id: int) -> dict[str, Any]:
    """Read exactly one run for a typed claim, refusing every unfinished or other-kind state."""
    resolved = _git(root, "rev-parse", "--verify", f"{sha}^{{commit}}").strip()
    run = json.loads(_gh(f"repos/{REPOSITORY}/actions/runs/{run_id}"))
    if run.get("head_sha") != resolved or run.get("path") != WORKFLOW_PATH:
        raise EvidenceError(
            f"run {run_id} is of {run.get('head_sha')} and {run.get('path')}, "
            f"not {resolved} and {WORKFLOW_PATH}: no claim written"
        )
    if run.get("status") != "completed":
        raise EvidenceError(
            f"run {run_id} of {resolved} is {run.get('status')}: no conclusion may be claimed"
        )
    conclusion = run.get("conclusion")
    if conclusion not in _CLAIM_CONCLUSIONS:
        raise EvidenceError(
            f"run {run_id} completed with conclusion {conclusion!r}, which the prose-claim "
            "schema does not carry: no claim written"
        )
    return {"sha": resolved, "run": run}


def record_prose_claim(root: Path, sha: str, run_id: int, claimed_in: str) -> dict[str, Any]:
    """Append one API-checked typed claim without turning it into evidence.

    The only hosted fact written is the completed run-level conclusion, because that is all the
    prose-claim schema can carry. Job boundaries belong in the decision prose or in exact
    evidence acquired under the red/green conversion protocol. All API reads finish before the
    claims file is written; no evidence directory and no ledger row is touched.
    """
    checked = completed_run_for_prose_claim(root, sha, run_id)
    resolved = checked["sha"]
    run = checked["run"]
    conclusion = run["conclusion"]
    decision_refs = re.findall(r"\bD\d{3}\b", claimed_in)
    decisions_text = (root / "DECISIONS.md").read_text(encoding="utf-8")
    missing = [
        ref
        for ref in decision_refs
        if not re.search(rf"(?m)^## \d{{4}}-\d{{2}}-\d{{2}} — {ref}:", decisions_text)
    ]
    if not decision_refs or missing:
        raise EvidenceError(
            "claimed_in must name at least one decision entry already present in DECISIONS.md"
        )
    path = root / PROSE_CLAIMS
    doc = json.loads(path.read_text(encoding="utf-8"))
    claims = doc.get("claims")
    if not isinstance(claims, list):
        raise EvidenceError(f"{PROSE_CLAIMS}: claims is not a list")
    for claim in claims:
        if claim.get("run_id") == run_id:
            raise EvidenceError(f"run {run_id} already has a prose claim: nothing written")
    row = {
        "run_id": run_id,
        "head_sha": resolved,
        "claimed_conclusion": conclusion,
        "claimed_in": claimed_in,
    }
    doc["claims"] = sorted([*claims, row], key=lambda claim: claim["run_id"])
    path.write_text(dump(doc), encoding="utf-8")
    return {
        "schema": "contabench.ci_prose_claim_record.v1",
        "what": (
            "One typed prose claim appended after read-only inspection of the completed run. "
            "It is disclosure only, never a ledger row, exact observation or validation."
        ),
        "claim": row,
        "run_status": run.get("status"),
        "run_conclusion": conclusion,
        "files_written": [PROSE_CLAIMS],
        "exact_evidence_written": False,
        "ledger_touched": False,
    }


def pair_recording_plan(
    red_sha: str,
    red_run_id: int,
    green_sha: str = "<green-descendant>",
    green_run_id: int | None = None,
) -> dict[str, Any]:
    """The exact acquisition and recording order of one red run and its green answer.

    This is a plan, not evidence: it runs no fetch and writes nothing. The command it prints is
    executable only when the green descendant's hosted run has already completed green.
    """
    return {
        "schema": "contabench.ci_red_green_pair_plan.v1",
        "what": (
            "The recording order of one exact not-green run and the exact green run of the "
            "descendant answering it. It is not a receipt, not a validation, and not evidence."
        ),
        "red": {"sha": red_sha, "run_id": red_run_id},
        "green": {"sha": green_sha, "run_id": green_run_id},
        "preflight": [
            "the red commit is a strict ancestor of the green commit",
            "HEAD is exactly the green commit and the worktree is clean before acquisition",
            "the answering green commit has a faithful local validate receipt with exit code 0",
            "the red run is completed and did not conclude success",
            "the green run is completed and concluded success",
            "both run ids are runs of the commits they are claimed to be of",
        ],
        "acquisition_command": (
            "python scripts/ci_receipt.py pair-fetch "
            f"--red-sha {red_sha} --red-run-id {red_run_id} "
            f"--green-sha {green_sha}"
            + ("" if green_run_id is None else f" --green-run-id {green_run_id}")
        ),
        "read_only_inspection_commands": [
            (
                "python scripts/final_validation_chain.py run-status "
                f"--sha {red_sha} --run-id {red_run_id}"
            ),
            (
                "python scripts/final_validation_chain.py run-status "
                f"--sha {green_sha}" + ("" if green_run_id is None else f" --run-id {green_run_id}")
            ),
        ],
        "network_before_write_order": [
            "red run listing and exact red run record",
            "red job records and the logs of the attempt the red run record names",
            "green run listing and exact green run record",
            "green job records and the logs of the attempt the green run record names",
            "the ledger of every workflow run, read last",
            "only then: write both evidence directories and the refreshed ledger",
        ],
        "files_written_only_after_every_read": [
            f"{EVIDENCE}/<red-sha>/run.json, jobs.json, tree.json, job_<id>.log",
            f"{EVIDENCE}/<green-sha>/run.json, jobs.json, tree.json, job_<id>.log",
            LEDGER,
        ],
        "refusals_before_any_write": [
            "either run is queued, in progress or otherwise not completed",
            "the red run concluded success",
            "the green run did not conclude success",
            "a run id belongs to another commit or another workflow",
            "the green commit is not a descendant of the red commit",
            "HEAD is not the green commit, or the worktree is not clean",
            "the answering green commit has no faithful green local validation receipt",
            "the ledger lists a later run of either commit",
            "any API request fails",
        ],
        "after_evidence_is_written": [
            "run `make ci-recording-followers` so the receipt, observations table and paper provenance move together",
            "run `python scripts/ci_merged_runs.py conversion-plan` and convert or permanently cover every expired temporary row in the same recording commit",
            "inspect the diff: evidence, recording outputs, follower outputs and deliberate justification rows only; no test, statute, result, review or source edit sneaks in",
            "commit the recording commit, validate it locally with `make validate-receipt`, then push it",
            "the recording commit is the next unobserved head; it never carries its own future run",
        ],
        "cancellation_rule": (
            "A cancelled job remains cancelled in jobs.json and its log. It is not rewritten as "
            "a failure, and a failed sibling job is not rewritten as a cancellation or timeout."
        ),
        "self_evidence_rule": (
            "The green commit is evidence only after a descendant recording commit contains the "
            "fetched bytes. Nothing in this plan amends the green commit or pretends it observed "
            "itself."
        ),
    }


def pair_rehearsal() -> dict[str, Any]:
    """Exercise the pair ordering in memory; no network, no write, no validation."""
    scenarios = [
        {
            "name": "red_failure_plus_green_descendant_may_be_acquired",
            "red_conclusion": "failure",
            "green_conclusion": "success",
            "red_is_ancestor": True,
            "head_is_green": True,
            "may_acquire": True,
        },
        {
            "name": "red_cancellation_plus_green_descendant_may_be_acquired",
            "red_conclusion": "cancelled",
            "green_conclusion": "success",
            "red_is_ancestor": True,
            "head_is_green": True,
            "may_acquire": True,
        },
        {
            "name": "green_not_completed_waits",
            "red_conclusion": "failure",
            "green_conclusion": None,
            "red_is_ancestor": True,
            "head_is_green": True,
            "may_acquire": False,
        },
        {
            "name": "red_success_is_not_red_debt",
            "red_conclusion": "success",
            "green_conclusion": "success",
            "red_is_ancestor": True,
            "head_is_green": True,
            "may_acquire": False,
        },
        {
            "name": "green_failure_answers_nothing",
            "red_conclusion": "failure",
            "green_conclusion": "failure",
            "red_is_ancestor": True,
            "head_is_green": True,
            "may_acquire": False,
        },
        {
            "name": "non_descendant_green_answers_nothing",
            "red_conclusion": "failure",
            "green_conclusion": "success",
            "red_is_ancestor": False,
            "head_is_green": True,
            "may_acquire": False,
        },
        {
            "name": "acquisition_at_another_head_would_hide_content",
            "red_conclusion": "failure",
            "green_conclusion": "success",
            "red_is_ancestor": True,
            "head_is_green": False,
            "may_acquire": False,
        },
    ]
    scenarios.append(
        {
            "name": "green_without_local_validation_receipt_is_refused",
            "red_conclusion": "failure",
            "green_conclusion": "success",
            "red_is_ancestor": True,
            "head_is_green": True,
            "local_validation_receipt": False,
            "may_acquire": False,
        }
    )
    rows = []
    for row in scenarios:
        row.setdefault("local_validation_receipt", True)
        may = (
            row["red_conclusion"] not in (None, "success")
            and row["green_conclusion"] == "success"
            and row["red_is_ancestor"]
            and row["head_is_green"]
            and row["local_validation_receipt"]
        )
        rows.append({**row, "held": may is row["may_acquire"]})
    order = pair_recording_plan("<red-sha>", 0)["network_before_write_order"]
    checks = {
        "every_scenario_held": all(row["held"] for row in rows),
        "red_is_read_before_green": order[0].startswith("red run")
        and order[2].startswith("green run"),
        "all_logs_are_read_before_the_ledger": order.index(
            "green job records and the logs of the attempt the green run record names"
        )
        < order.index("the ledger of every workflow run, read last"),
        "writes_are_after_every_read": order[-1]
        == "only then: write both evidence directories and the refreshed ledger",
    }
    return {
        "schema": "contabench.ci_red_green_pair_rehearsal.v1",
        "what": "In-memory rehearsal of exact red/green pair acquisition; writes nothing and is not validation.",
        "scenarios": rows,
        "checks": checks,
        "all_held": all(checks.values()),
    }


def _clean_worktree(root: Path) -> bool:
    return _git(root, "status", "--porcelain").strip() == ""


def pair_preflight(root: Path, red_sha: str, green_sha: str) -> tuple[str, str]:
    """Pair preconditions before any network read. Returns the resolved commit ids."""
    red = _git(root, "rev-parse", "--verify", f"{red_sha}^{{commit}}").strip()
    green = _git(root, "rev-parse", "--verify", f"{green_sha}^{{commit}}").strip()
    if red == green:
        raise EvidenceError("the red and green commits are the same commit: nothing is answered")
    if not _is_ancestor(root, red, green):
        raise EvidenceError(
            f"green commit {green} does not descend from red commit {red}: nothing written"
        )
    head = _git(root, "rev-parse", "HEAD").strip()
    if head != green:
        raise EvidenceError(
            f"HEAD is {head}, not the green commit {green}: acquisition at another head could "
            "hide unvalidated content; nothing written"
        )
    if not _clean_worktree(root):
        raise EvidenceError("the worktree is not clean before pair acquisition: nothing written")
    require_green_validate_receipt(root, green)
    return red, green


def _check_pair_conclusions(red: dict[str, Any], green: dict[str, Any]) -> None:
    red_run, green_run = red["run"], green["run"]
    if red_run.get("conclusion") == "success":
        raise EvidenceError(
            f"run {red_run.get('id')} of {red['sha']} concluded success: it is not red debt; nothing written"
        )
    if green_run.get("conclusion") != "success":
        raise EvidenceError(
            f"run {green_run.get('id')} of {green['sha']} concluded "
            f"{green_run.get('conclusion')}: it answers no red run; nothing written"
        )


def fetch_pair(
    root: Path,
    red_sha: str,
    red_run_id: int,
    green_sha: str,
    *,
    green_run_id: int | None = None,
) -> dict[str, Any]:
    """Acquire one exact not-green run and the exact green run of its descendant.

    Every API object of both runs — run records, job records and logs of the observed attempts
    — is read before the ledger, and the ledger is read before the first byte is written. A
    refusal or failed request therefore leaves the tree as it was. Acquisition is refused before
    the network unless the green head carries a faithful green local validate receipt. The write
    itself is small and deterministic; it is not a commit, and it is never a receipt.
    """
    red_sha, green_sha = pair_preflight(root, red_sha, green_sha)
    red = collect_run(root, red_sha, run_id=red_run_id)
    green = collect_run(root, green_sha, run_id=green_run_id)
    _check_pair_conclusions(red, green)
    ledger = fetch_ledger(root, log_cache={**red["logs"], **green["logs"]})
    _check_latest_listed(ledger, red_sha, red_run_id)
    _check_latest_listed(ledger, green_sha, green["run_id"])
    write_collected_run(root, red)
    write_collected_run(root, green)
    (root / LEDGER).write_text(dump(ledger), encoding="utf-8")
    return {
        "schema": "contabench.ci_red_green_pair_fetch.v1",
        "red": {
            "sha": red_sha,
            "run_id": red_run_id,
            "conclusion": red["run"].get("conclusion"),
            "job_conclusions": {
                str(j.get("name")): j.get("conclusion")
                for j in sorted(red["jobs"], key=lambda row: str(row.get("name")))
                if j.get("run_attempt") == red["run"].get("run_attempt")
            },
            "logs_written": sorted(f"job_{job_id}.log" for job_id in red["logs"]),
        },
        "green": {
            "sha": green_sha,
            "run_id": green["run_id"],
            "conclusion": green["run"].get("conclusion"),
            "job_conclusions": {
                str(j.get("name")): j.get("conclusion")
                for j in sorted(green["jobs"], key=lambda row: str(row.get("name")))
                if j.get("run_attempt") == green["run"].get("run_attempt")
            },
            "logs_written": sorted(f"job_{job_id}.log" for job_id in green["logs"]),
        },
        "ledger_fetched_at": ledger["fetched_at"],
        "writes_completed_after_every_network_read": True,
        "not_a_receipt_or_validation": True,
    }


# --------------------------------------------------------------------------------------------
# Controlled multi-red conversion acquisition
# --------------------------------------------------------------------------------------------


def parse_red_spec(text: str) -> tuple[str, int]:
    """One exact ``<commit>:<run-id>`` conversion argument, strictly shaped."""
    if text.count(":") != 1:
        raise EvidenceError(f"red specification {text!r} is not <commit>:<run-id>")
    sha, run_text = text.split(":", 1)
    if not _SHA.match(sha) or not run_text.isdecimal():
        raise EvidenceError(f"red specification {text!r} is not <40-hex-commit>:<decimal-run-id>")
    run_id = int(run_text)
    if run_id <= 0:
        raise EvidenceError(f"red specification {text!r} has no positive run id")
    return sha, run_id


def conversion_preflight(
    root: Path,
    red_specs: list[tuple[str, int]],
    green_sha: str,
    green_evidence_specs: list[tuple[str, int]] | None = None,
) -> tuple[list[tuple[str, int]], list[tuple[str, int]], str]:
    """Conversion preconditions before any network read. Returns resolved red and ancestor-green rows."""
    if not red_specs:
        raise EvidenceError("conversion-fetch needs at least one exact red run: nothing written")
    green = _git(root, "rev-parse", "--verify", f"{green_sha}^{{commit}}").strip()
    rows: list[tuple[str, int]] = []
    seen_runs: set[int] = set()
    for sha_text, run_id in red_specs:
        red = _git(root, "rev-parse", "--verify", f"{sha_text}^{{commit}}").strip()
        if red == green:
            raise EvidenceError(
                "a red run of the green commit itself cannot answer that commit: self-evidence is impossible"
            )
        if not _is_ancestor(root, red, green):
            raise EvidenceError(
                f"green commit {green} does not descend from red commit {red}: nothing written"
            )
        if run_id in seen_runs:
            raise EvidenceError(f"run {run_id} is named twice: nothing written")
        seen_runs.add(run_id)
        rows.append((red, run_id))
    green_rows: list[tuple[str, int]] = []
    for sha_text, run_id in green_evidence_specs or []:
        ancestor_green = _git(root, "rev-parse", "--verify", f"{sha_text}^{{commit}}").strip()
        if ancestor_green == green:
            raise EvidenceError(
                "ancestor green evidence of the answering commit itself is not a separate observation: nothing written"
            )
        if not _is_ancestor(root, ancestor_green, green):
            raise EvidenceError(
                f"green commit {green} does not descend from ancestor green commit {ancestor_green}: nothing written"
            )
        if run_id in seen_runs:
            raise EvidenceError(f"run {run_id} is named twice: nothing written")
        seen_runs.add(run_id)
        green_rows.append((ancestor_green, run_id))
    head = _git(root, "rev-parse", "HEAD").strip()
    if head != green:
        raise EvidenceError(
            f"HEAD is {head}, not the green commit {green}: acquisition at another head could "
            "hide unvalidated content; nothing written"
        )
    if not _clean_worktree(root):
        raise EvidenceError(
            "the worktree is not clean before conversion acquisition: nothing written"
        )
    require_green_validate_receipt(root, green)
    return rows, green_rows, green


def conversion_recording_plan(
    red_specs: list[tuple[str, int]],
    green_sha: str = "<green-descendant>",
    green_run_id: int | None = None,
    green_evidence_specs: list[tuple[str, int]] | None = None,
) -> dict[str, Any]:
    """The exact acquisition/recording order of red runs, ancestor green evidence, and the answering green run."""
    command = (
        "python scripts/ci_receipt.py conversion-fetch "
        + " ".join(f"--red {sha}:{run_id}" for sha, run_id in red_specs)
        + (
            ""
            if not green_evidence_specs
            else " "
            + " ".join(f"--green-evidence {sha}:{run_id}" for sha, run_id in green_evidence_specs)
        )
        + f" --green-sha {green_sha}"
        + ("" if green_run_id is None else f" --green-run-id {green_run_id}")
    )
    return {
        "schema": "contabench.ci_red_green_conversion_plan.v1",
        "what": (
            "The recording order of exact not-green runs and the exact green run of the "
            "descendant answering them. It is not a receipt, not validation, and not evidence."
        ),
        "red": [{"sha": sha, "run_id": run_id} for sha, run_id in red_specs],
        "ancestor_green_evidence": [
            {"sha": sha, "run_id": run_id} for sha, run_id in green_evidence_specs or []
        ],
        "green": {"sha": green_sha, "run_id": green_run_id},
        "preflight": [
            "every red commit and every ancestor green evidence commit is a strict ancestor of the answering green commit",
            "HEAD is exactly the answering green commit and the worktree is clean before acquisition",
            "the answering green commit has a faithful local validate receipt with exit code 0",
            "every red run is completed and did not conclude success",
            "every ancestor green evidence run is completed and concluded success",
            "the answering green run is completed and concluded success",
            "every run id is a run of the commit it is claimed to be of",
            "no red or ancestor-green run is the answering green run, and no run id is repeated",
            "for each red or ancestor-green commit, the latest listed run is either fetched in the same conversion or already exactly observed",
        ],
        "acquisition_command": command,
        "network_before_write_order": [
            "each red run listing, exact run record, job records and logs, in ascending run-id order",
            "each ancestor green evidence run listing, exact run record, job records and logs, in ascending run-id order",
            "the answering green run listing, exact run record, job records and logs",
            "the ledger of every workflow run, read last",
            "only then: write every red evidence directory, every ancestor green evidence directory, any same-commit supplementary evidence, the answering green evidence directory and the refreshed ledger",
        ],
        "same_commit_rule": (
            "When two converted runs are of one commit, the latest listed run is the canonical "
            "observation and every earlier exact run is stored under runs/<run-id>/ inside the "
            "same commit's evidence directory. Neither run is dropped, rewritten or treated as "
            "the other's log."
        ),
        "refusals_before_any_write": [
            "any run is queued, in progress or otherwise not completed",
            "any red run concluded success",
            "any ancestor green evidence run did not conclude success",
            "the answering green run did not conclude success",
            "a run id belongs to another commit or another workflow",
            "the green commit is not a descendant of every red commit",
            "HEAD is not the green commit, or the worktree is not clean",
            "the answering green commit has no faithful green local validation receipt",
            "the ledger lists a later run of the green commit",
            "a red run is not the latest listed run of its commit and that later run is neither in the conversion nor already exactly observed",
            "any API request fails",
        ],
        "after_evidence_is_written": [
            "run `make ci-receipt` so the new canonical and supplementary observations enter the receipt",
            "run `python scripts/ci_merged_runs.py conversion-rewrite --write` so only exact-observed temporary rows are removed and only rows whose permanent cancellation condition holds change kind",
            "run `make ci-recording-followers` and inspect the diff for anything outside evidence, recording outputs, follower outputs and deliberate justification rows",
            "commit the recording commit, validate it locally with `make validate-receipt`, then push it",
            "the recording commit is the next unobserved head; it never carries its own future run",
        ],
        "self_evidence_rule": (
            "The green commit is evidence only after a descendant recording commit contains the "
            "fetched bytes. Nothing in this plan amends the green commit or pretends it observed itself."
        ),
    }


def conversion_rehearsal() -> dict[str, Any]:
    """Exercise multi-red conversion ordering in memory; no network, no write, no validation."""
    scenarios = [
        {
            "name": "many_red_failures_plus_green_descendant_may_be_acquired",
            "red_conclusions": ["failure", "cancelled", "failure"],
            "green_conclusion": "success",
            "red_is_ancestor": True,
            "head_is_green": True,
            "latest_included": True,
            "may_acquire": True,
        },
        {
            "name": "same_commit_earlier_run_with_latest_may_be_supplementary",
            "red_conclusions": ["failure", "failure"],
            "green_conclusion": "success",
            "red_is_ancestor": True,
            "head_is_green": True,
            "latest_included": True,
            "may_acquire": True,
        },
        {
            "name": "same_commit_earlier_run_without_latest_is_refused",
            "red_conclusions": ["failure"],
            "green_conclusion": "success",
            "red_is_ancestor": True,
            "head_is_green": True,
            "latest_included": False,
            "may_acquire": False,
        },
        {
            "name": "green_not_completed_waits",
            "red_conclusions": ["failure"],
            "green_conclusion": None,
            "red_is_ancestor": True,
            "head_is_green": True,
            "latest_included": True,
            "may_acquire": False,
        },
        {
            "name": "one_red_success_is_not_red_debt",
            "red_conclusions": ["failure", "success"],
            "green_conclusion": "success",
            "red_is_ancestor": True,
            "head_is_green": True,
            "latest_included": True,
            "may_acquire": False,
        },
        {
            "name": "green_failure_answers_nothing",
            "red_conclusions": ["failure"],
            "green_conclusion": "failure",
            "red_is_ancestor": True,
            "head_is_green": True,
            "latest_included": True,
            "may_acquire": False,
        },
        {
            "name": "non_descendant_green_answers_nothing",
            "red_conclusions": ["failure"],
            "green_conclusion": "success",
            "red_is_ancestor": False,
            "head_is_green": True,
            "latest_included": True,
            "may_acquire": False,
        },
        {
            "name": "acquisition_at_another_head_would_hide_content",
            "red_conclusions": ["failure"],
            "green_conclusion": "success",
            "red_is_ancestor": True,
            "head_is_green": False,
            "latest_included": True,
            "may_acquire": False,
        },
    ]
    scenarios.append(
        {
            "name": "green_without_local_validation_receipt_is_refused",
            "red_conclusions": ["failure"],
            "green_conclusion": "success",
            "red_is_ancestor": True,
            "head_is_green": True,
            "latest_included": True,
            "local_validation_receipt": False,
            "may_acquire": False,
        }
    )
    rows = []
    for row in scenarios:
        row.setdefault("local_validation_receipt", True)
        may = (
            all(c not in (None, "success") for c in row["red_conclusions"])
            and row["green_conclusion"] == "success"
            and row["red_is_ancestor"]
            and row["head_is_green"]
            and row["latest_included"]
            and row["local_validation_receipt"]
        )
        rows.append({**row, "held": may is row["may_acquire"]})
    order = conversion_recording_plan([(("<red-sha>" + "0" * 33)[:40], 0)])[
        "network_before_write_order"
    ]
    checks = {
        "every_scenario_held": all(row["held"] for row in rows),
        "reds_are_read_before_green": order[0].startswith("each red run")
        and order[1].startswith("each ancestor green evidence run")
        and order[2].startswith("the answering green run"),
        "all_logs_are_read_before_the_ledger": order.index(
            "the answering green run listing, exact run record, job records and logs"
        )
        < order.index("the ledger of every workflow run, read last"),
        "writes_are_after_every_read": order[-1].startswith("only then: write every red"),
    }
    return {
        "schema": "contabench.ci_red_green_conversion_rehearsal.v1",
        "what": "In-memory rehearsal of controlled multi-red conversion; writes nothing and is not validation.",
        "scenarios": rows,
        "checks": checks,
        "all_held": all(checks.values()),
    }


def _canonical_observed_run_id(root: Path, sha: str) -> int | None:
    path = root / EVIDENCE / sha / "run.json"
    if not path.is_file():
        return None
    try:
        return int(json.loads(path.read_text(encoding="utf-8")).get("id"))
    except (OSError, ValueError, TypeError):
        return None


def _conversion_write_modes(
    root: Path, red_bundles: list[dict[str, Any]], ledger: dict[str, Any]
) -> dict[int, bool]:
    """Canonical/supplementary write mode of every red bundle, or a refusal before writing.

    ``True`` means supplementary. The latest listed run of a commit is canonical. An earlier
    exact run may be stored only when that latest run is in the same conversion or is already
    the committed canonical observation; otherwise the earlier run would silently replace the
    recording the ledger rules require.
    """
    modes: dict[int, bool] = {}
    by_sha: dict[str, list[dict[str, Any]]] = {}
    for bundle in red_bundles:
        by_sha.setdefault(bundle["sha"], []).append(bundle)
    for sha, rows in sorted(by_sha.items()):
        latest = _latest_listed_run(ledger, sha)
        if latest is None:
            raise EvidenceError(f"the refreshed ledger lists no run of {sha}: nothing written")
        latest_id = latest["id"]
        existing = _canonical_observed_run_id(root, sha)
        ids = {row["run_id"] for row in rows}
        for row in rows:
            if (
                existing == row["run_id"]
                or (root / EVIDENCE / sha / "runs" / str(row["run_id"]) / "run.json").is_file()
            ):
                raise EvidenceError(
                    f"run {row['run_id']} of {sha} is already exact evidence: conversion would overwrite it"
                )
        if latest_id in ids:
            if existing is not None:
                raise EvidenceError(
                    f"the latest run {latest_id} of {sha} is in the conversion but a canonical observation already exists"
                )
        elif existing != latest_id:
            raise EvidenceError(
                f"run rows of {sha} do not include latest listed run {latest_id}, and that "
                "run is not already exact canonical evidence: include it in the same conversion"
            )
        for row in sorted(rows, key=lambda r: (r["run"]["created_at"], r["run_id"])):
            supplementary = row["run_id"] != latest_id
            if supplementary and (row["run"]["created_at"], row["run_id"]) >= (
                latest["created_at"],
                latest_id,
            ):
                raise EvidenceError(
                    f"run {row['run_id']} of {sha} is not earlier than latest listed run {latest_id}: nothing written"
                )
            modes[row["run_id"]] = supplementary
    return modes


def fetch_conversion(
    root: Path,
    red_specs: list[tuple[str, int]],
    green_sha: str,
    *,
    green_run_id: int | None = None,
    green_evidence_specs: list[tuple[str, int]] | None = None,
) -> dict[str, Any]:
    """Acquire exact not-green runs, ancestor green evidence, and the exact answering green run.

    Every API object of every run — run records, job records and logs of the observed attempts
    — is read before the ledger, and the ledger is read before the first byte is written. A
    refusal or failed request therefore leaves the tree as it was. Acquisition is refused before
    the network unless the answering green head carries a faithful green local validate receipt.
    Same-commit runs are not collapsed: the latest listed run is canonical and earlier exact
    runs are supplementary.
    """
    if green_run_id is None:
        raise EvidenceError(
            "conversion-fetch needs the exact completed green run id; never substitute whichever run is latest"
        )
    rows, green_rows, green_sha = conversion_preflight(
        root, red_specs, green_sha, green_evidence_specs
    )
    if green_run_id in {run_id for _sha, run_id in rows + green_rows}:
        raise EvidenceError(
            "the answering green run id is repeated as ancestor evidence: nothing written"
        )
    rows = sorted(rows, key=lambda row: row[1])
    green_rows = sorted(green_rows, key=lambda row: row[1])
    red_bundles = [collect_run(root, sha, run_id=run_id) for sha, run_id in rows]
    green_evidence_bundles = [collect_run(root, sha, run_id=run_id) for sha, run_id in green_rows]
    green = collect_run(root, green_sha, run_id=green_run_id)
    for red in red_bundles:
        _check_pair_conclusions(red, green)
    for evidence in green_evidence_bundles:
        if evidence["run"].get("conclusion") != "success":
            raise EvidenceError(
                f"ancestor green evidence run {evidence['run_id']} concluded "
                f"{evidence['run'].get('conclusion')}: nothing written"
            )
    log_cache: dict[int, bytes] = {}
    for bundle in [*red_bundles, *green_evidence_bundles]:
        log_cache.update(bundle["logs"])
    log_cache.update(green["logs"])
    ledger = fetch_ledger(root, log_cache=log_cache)
    _check_latest_listed(ledger, green_sha, green["run_id"])
    ancestor_bundles = [*red_bundles, *green_evidence_bundles]
    modes = _conversion_write_modes(root, ancestor_bundles, ledger)
    for bundle in ancestor_bundles:
        write_collected_run(root, bundle, supplementary=modes[bundle["run_id"]])
    write_collected_run(root, green)
    (root / LEDGER).write_text(dump(ledger), encoding="utf-8")
    return {
        "schema": "contabench.ci_red_green_conversion_fetch.v2",
        "red": [
            {
                "sha": red["sha"],
                "run_id": red["run_id"],
                "conclusion": red["run"].get("conclusion"),
                "storage": "supplementary_same_commit" if modes[red["run_id"]] else "canonical",
                "job_conclusions": {
                    str(j.get("name")): j.get("conclusion")
                    for j in sorted(red["jobs"], key=lambda row: str(row.get("name")))
                    if j.get("run_attempt") == red["run"].get("run_attempt")
                },
                "logs_written": sorted(f"job_{job_id}.log" for job_id in red["logs"]),
            }
            for red in red_bundles
        ],
        "ancestor_green_evidence": [
            {
                "sha": evidence["sha"],
                "run_id": evidence["run_id"],
                "conclusion": evidence["run"].get("conclusion"),
                "storage": "supplementary_same_commit"
                if modes[evidence["run_id"]]
                else "canonical",
                "job_conclusions": {
                    str(j.get("name")): j.get("conclusion")
                    for j in sorted(evidence["jobs"], key=lambda row: str(row.get("name")))
                    if j.get("run_attempt") == evidence["run"].get("run_attempt")
                },
                "logs_written": sorted(f"job_{job_id}.log" for job_id in evidence["logs"]),
            }
            for evidence in green_evidence_bundles
        ],
        "green": {
            "sha": green_sha,
            "run_id": green["run_id"],
            "conclusion": green["run"].get("conclusion"),
            "job_conclusions": {
                str(j.get("name")): j.get("conclusion")
                for j in sorted(green["jobs"], key=lambda row: str(row.get("name")))
                if j.get("run_attempt") == green["run"].get("run_attempt")
            },
            "logs_written": sorted(f"job_{job_id}.log" for job_id in green["logs"]),
        },
        "ledger_fetched_at": ledger["fetched_at"],
        "writes_completed_after_every_network_read": True,
        "not_a_receipt_or_validation": True,
        "self_evidence": False,
    }


# --------------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch", help="record the run of one commit (network, GET only)")
    f.add_argument("--sha", required=True)
    f.add_argument("--no-ledger", action="store_true", help="leave runs_ledger.json as it is")
    f.add_argument(
        "--run-id",
        type=int,
        help="record exactly this run of the commit (still refused if the ledger lists a later one)",
    )
    pair = sub.add_parser(
        "pair-fetch",
        help=(
            "acquire one exact not-green run and the exact green run of its descendant "
            "(network, GET only); every read precedes every write"
        ),
    )
    pair.add_argument("--red-sha", required=True)
    pair.add_argument("--red-run-id", type=int, required=True)
    pair.add_argument("--green-sha", required=True)
    pair.add_argument("--green-run-id", type=int)
    plan = sub.add_parser(
        "pair-plan",
        help="print the exact red/green acquisition and recording order; writes nothing",
    )
    plan.add_argument("--red-sha", required=True)
    plan.add_argument("--red-run-id", type=int, required=True)
    plan.add_argument("--green-sha", default="<green-descendant>")
    plan.add_argument("--green-run-id", type=int)
    sub.add_parser(
        "pair-rehearsal",
        help="rehearse red/green pair acquisition in memory; writes nothing",
    )
    conversion = sub.add_parser(
        "conversion-fetch",
        help=(
            "acquire exact not-green runs with the exact green run of their descendant "
            "(network, GET only); every read precedes every write"
        ),
    )
    conversion.add_argument("--red", action="append", required=True, metavar="SHA:RUN_ID")
    conversion.add_argument(
        "--green-evidence",
        action="append",
        default=[],
        metavar="SHA:RUN_ID",
        help="exact successful run of a strict ancestor to record in the same conversion (repeatable)",
    )
    conversion.add_argument("--green-sha", required=True)
    conversion.add_argument("--green-run-id", type=int)
    cplan = sub.add_parser(
        "conversion-plan",
        help="print the controlled multi-red acquisition and recording order; writes nothing",
    )
    cplan.add_argument("--red", action="append", required=True, metavar="SHA:RUN_ID")
    cplan.add_argument("--green-evidence", action="append", default=[], metavar="SHA:RUN_ID")
    cplan.add_argument("--green-sha", default="<green-descendant>")
    cplan.add_argument("--green-run-id", type=int)
    sub.add_parser(
        "conversion-rehearsal",
        help="rehearse controlled multi-red conversion in memory; writes nothing",
    )
    sub.add_parser(
        "refresh-ledger",
        help=(
            "refresh only runs_ledger.json after every merged run has concluded "
            "(network, GET only); writes no exact evidence"
        ),
    )
    claim = sub.add_parser(
        "record-prose-claim",
        help=(
            "append one typed claim after read-only inspection of a completed run; "
            "writes no ledger row or exact evidence"
        ),
    )
    claim.add_argument("--sha", required=True)
    claim.add_argument("--run-id", type=int, required=True)
    claim.add_argument("--claimed-in", required=True)
    sub.add_parser("build", help="write the receipt from the committed evidence (offline)")
    sub.add_parser("check", help="the committed receipt is what the evidence gives (offline)")
    for name, text in (
        ("head-status", "where a commit stands against the observations (git; writes nothing)"),
        ("head-check", "head-status, exiting non-zero unless the state is an accepted one"),
    ):
        h = sub.add_parser(name, help=text)
        h.add_argument("--rev", default="HEAD")
        if name == "head-check":
            h.add_argument(
                "--accept",
                action="append",
                choices=sorted(HEAD_STATES),
                help=f"state to accept (repeatable; default: {', '.join(HEAD_STATES_ACCEPTED)})",
            )
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            fetch(ROOT, args.sha, with_ledger=not args.no_ledger, run_id=args.run_id)
        elif args.command == "pair-fetch":
            result = fetch_pair(
                ROOT,
                args.red_sha,
                args.red_run_id,
                args.green_sha,
                green_run_id=args.green_run_id,
            )
            print(dump(result), end="")
            return 0
        elif args.command == "pair-plan":
            print(
                dump(
                    pair_recording_plan(
                        args.red_sha,
                        args.red_run_id,
                        args.green_sha,
                        args.green_run_id,
                    )
                ),
                end="",
            )
            return 0
        elif args.command == "pair-rehearsal":
            result = pair_rehearsal()
            print(dump(result), end="")
            if not result["all_held"]:
                print("ci-receipt: a pair rehearsal invariant did not hold", file=sys.stderr)
                return 1
            return 0
        elif args.command == "conversion-fetch":
            red_specs = [parse_red_spec(text) for text in args.red]
            result = fetch_conversion(
                ROOT,
                red_specs,
                args.green_sha,
                green_run_id=args.green_run_id,
                green_evidence_specs=[parse_red_spec(text) for text in args.green_evidence],
            )
            print(dump(result), end="")
            return 0
        elif args.command == "conversion-plan":
            red_specs = [parse_red_spec(text) for text in args.red]
            print(
                dump(
                    conversion_recording_plan(
                        red_specs,
                        args.green_sha,
                        args.green_run_id,
                        [parse_red_spec(text) for text in args.green_evidence],
                    )
                ),
                end="",
            )
            return 0
        elif args.command == "conversion-rehearsal":
            result = conversion_rehearsal()
            print(dump(result), end="")
            if not result["all_held"]:
                print("ci-receipt: a conversion rehearsal invariant did not hold", file=sys.stderr)
                return 1
            return 0
        elif args.command == "refresh-ledger":
            print(dump(refresh_ledger_only(ROOT)), end="")
            return 0
        elif args.command == "record-prose-claim":
            print(
                dump(record_prose_claim(ROOT, args.sha, args.run_id, args.claimed_in)),
                end="",
            )
            return 0
        receipt = build_receipt(ROOT)
        text = dump(receipt)
        doc = render_observations_doc(receipt)
        path = ROOT / RECEIPT
        doc_path = ROOT / OBSERVATIONS_DOC
        if args.command in ("head-status", "head-check"):
            # The state is read from the committed receipt, and only if it is current: a
            # stale receipt would place HEAD against observations the evidence does not give.
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                raise EvidenceError(f"{RECEIPT} is not what the evidence gives; run build")
            status = head_status(ROOT, receipt, args.rev)
            print(dump(status), end="")
            if args.command == "head-status":
                return 0
            accepted = tuple(args.accept or HEAD_STATES_ACCEPTED)
            if status["state"] not in accepted:
                print(
                    f"ci-receipt: {status['commit'][:12]} is {status['state']}; "
                    f"accepted: {', '.join(accepted)}",
                    file=sys.stderr,
                )
                return 1
            return 0
        problems: list[str] = []
        if args.command == "check":
            for target, want in ((path, text), (doc_path, doc)):
                if not target.is_file() or target.read_text(encoding="utf-8") != want:
                    problems.append(
                        f"{target.relative_to(ROOT).as_posix()} is not what the evidence gives; "
                        "run build"
                    )
            problems += [
                f"ledger and observations disagree: {name}"
                for name, ok in receipt["ledger"]["checks"].items()
                if not ok
            ]
            problems += [
                f"{c['claimed_in']} says run {c['run_id']} of {c['head_sha'][:12]} concluded "
                f"{c['claimed_conclusion']}; the record says {c['recorded']}"
                for c in receipt["prose_claims"]["claims"]
                if c["contradicted"]
            ]
            problems += [
                f"{sha[:12]} is observed not green and no commit that descends from it is "
                "observed green"
                for sha in unanswered_not_green(ROOT, receipt)
            ]
        else:
            write_build(ROOT, receipt)
    except EvidenceError as exc:
        print(f"ci-receipt: {exc}", file=sys.stderr)
        return 2
    for o in receipt["observations"]:
        interpreters = ", ".join(str(j["interpreter"]) for j in o["jobs"])
        verdict = "green" if o["green_on_every_matrix_interpreter"] else "NOT GREEN"
        if "other_attempts" in o or "other_listed_runs_of_this_commit" in o["ledger_row"]:
            verdict += " (not the only attempt or run of this commit; see the table)"
        print(f"ci-receipt: {o['commit'][:12]} run {o['run']['id']} on {interpreters}: {verdict}")
    cov = receipt["coverage"]
    print(
        f"ci-receipt: {cov['observations']['n_green']} of {cov['observations']['n']} "
        f"observations green; {cov['ledger_rows_only']['n']} runs are ledger rows only "
        f"({cov['ledger_rows_only']['n_not_success']} not success); "
        f"{cov['prose_only']['n']} known from prose only; the commit holding the receipt is "
        "not among them (head-status)"
    )
    for problem in problems:
        print(f"ci-receipt: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
