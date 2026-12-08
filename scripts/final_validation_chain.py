#!/usr/bin/env python3
"""The final-validation and hosted-observation chain, rehearsed without writing evidence.

The chain has two kinds of evidence that are easy to confuse:

- a local validation receipt, written outside the tree by
  ``scripts/integration_gate.py record-validate``: one machine and one interpreter;
- a hosted CI observation, written into a later commit by ``scripts/ci_receipt.py fetch``:
  the workflow's interpreter matrix, with the job records and logs kept as evidence.

Neither can evidence the commit that carries it. This script makes the order executable as a
small rehearsal and reports the current chain state without pushing, fetching, writing a
receipt, or claiming a run. ``run-status`` is the network exception: it is read-only, writes
nothing, and exists so an in-progress or cancelled hosted run is inspected as what it is rather
than paraphrased into evidence.

    python scripts/final_validation_chain.py rehearsal
    python scripts/final_validation_chain.py status [--rev HEAD]
    python scripts/final_validation_chain.py run-status --sha <commit> [--run-id <id>]

No model call, no split generation, no probe, no secret stored in the tree.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = ".github/workflows/validate.yml"
PUSH_GATE_PATH = "data/integration/push_gate.json"
RECEIPTS_ENV = "CONTABENCH_VALIDATE_RECEIPTS"
SCHEMA = "contabench.final_validation_chain.v1"
VALIDATE_RECEIPT_SCHEMA = "contabench.validate_receipt.v1"
RUN_STATUSES_NOT_EVIDENCE = {"queued", "in_progress", "requested", "waiting", "pending"}
NOT_GREEN_CONCLUSIONS = {"failure", "cancelled", "timed_out", "action_required", "neutral"}


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ci_receipt = _load_module("_final_chain_ci_receipt", ROOT / "scripts" / "ci_receipt.py")


def render_json(doc: Any) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def workflow_text(root: Path, rev: str = "HEAD") -> str:
    """The workflow bytes of one commit, or of the working tree when ``rev`` is empty."""
    if rev:
        return _git(root, "show", f"{rev}:{WORKFLOW_PATH}")
    return (root / WORKFLOW_PATH).read_text(encoding="utf-8")


def workflow_timeout_minutes(text: str) -> int | None:
    """The job timeout declared by the workflow, or None when none is declared."""
    match = re.search(r"^\s*timeout-minutes:\s*(\d+)\s*$", text, flags=re.M)
    return int(match.group(1)) if match else None


def cancellation_disclosure(timeout_minutes: int | None) -> dict[str, Any]:
    """How a cancelled job is described. A bare timeout is a bound, never a cause."""
    return {
        "rule": (
            "A cancelled conclusion is neither a green validation nor a failed test. Report "
            "the run, job, attempt, commit, timestamps, what the log had completed, and the "
            "workflow's declared timeout separately. Do not infer why the hosted runner "
            "cancelled the job. When the platform's own annotation explicitly says the job "
            "exceeded its maximum execution time, quote that as a platform-stated timeout "
            "cancellation; that annotation is still not a pytest failure or green evidence."
        ),
        "declared_timeout_minutes": timeout_minutes,
        "timeout_meaning": (
            "The maximum the commit declares for one hosted job. A cancellation at or near "
            "that duration is consistent with the bound but is not proof of its cause."
        ),
        "platform_annotation_meaning": (
            "A platform annotation explicitly stating that the maximum execution time was "
            "exceeded is direct platform-visible timeout-cancellation evidence, not an "
            "inference from elapsed time; it still says nothing about test correctness."
        ),
    }


_TIMEOUT_ANNOTATION_RE = re.compile(r"maximum execution time", flags=re.I)


def platform_timeout_annotations(job: dict[str, Any]) -> list[dict[str, Any]]:
    """Timeout annotations explicitly present on one hosted job record.

    Elapsed time alone is never upgraded to a cause. This reader only recognizes the platform's
    own annotation text when the record carries it, and copies the annotation fields relevant to
    disclosure without treating them as test evidence.
    """
    rows = []
    annotations = job.get("annotations")
    if not isinstance(annotations, list):
        return rows
    for annotation in annotations:
        if not isinstance(annotation, dict):
            continue
        message = annotation.get("message")
        if not isinstance(message, str) or _TIMEOUT_ANNOTATION_RE.search(message) is None:
            continue
        rows.append(
            {
                "message": message,
                "annotation_level": annotation.get("annotation_level"),
                "title": annotation.get("title"),
                "path": annotation.get("path"),
            }
        )
    return rows


def cancelled_job_classification(job: dict[str, Any]) -> str | None:
    """The exact cancellation class of one job, limited to what the record itself carries."""
    if job.get("conclusion") != "cancelled":
        return None
    if platform_timeout_annotations(job):
        return "platform_annotated_timeout_cancellation_not_a_test_failure"
    return "cancelled_without_timeout_annotation_read_cause_not_inferred"


def classify_run(run: dict[str, Any], jobs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """What one API run may be used for before anything is written.

    This is deliberately narrower than ``fetch``: a completed green run is only a candidate
    observation until its job records, logs, ledger and tree statement are fetched and checked.
    """
    status = run.get("status")
    conclusion = run.get("conclusion")
    jobs = jobs or []
    job_rows = [
        {
            "id": job.get("id"),
            "name": job.get("name"),
            "status": job.get("status"),
            "conclusion": job.get("conclusion"),
            "run_attempt": job.get("run_attempt"),
            "started_at": job.get("started_at"),
            "completed_at": job.get("completed_at"),
            "non_success_steps": [
                step.get("name")
                for step in job.get("steps") or []
                if step.get("conclusion") not in ("success", "skipped", None)
            ],
            "cancellation_classification": cancelled_job_classification(job),
            "timeout_annotations": platform_timeout_annotations(job),
        }
        for job in sorted(jobs, key=lambda row: str(row.get("name")))
    ]
    if status != "completed" or status in RUN_STATUSES_NOT_EVIDENCE:
        cls = "in_progress_or_not_completed"
        action = "wait; record nothing and make no claim from the API row alone"
    elif conclusion == "success":
        cls = "completed_success_candidate_observation"
        action = "fetch may record it; the observation exists only in the later recording commit"
    elif conclusion == "cancelled":
        cls = "completed_cancelled_not_green"
        action = (
            "disclose as a typed claim now if the commit matters; defer exact evidence until "
            "it can be exact-fetched in the same recording commit as a completed green run of a descendant"
        )
    elif conclusion in NOT_GREEN_CONCLUSIONS:
        cls = "completed_not_green"
        action = (
            "disclose as a typed claim now if the commit matters; defer exact evidence until "
            "it can be exact-fetched in the same recording commit as a completed green run of a descendant"
        )
    else:
        cls = "completed_with_unclassified_conclusion"
        action = "do not treat as green; inspect before recording anything"
    return {
        "run_id": run.get("id"),
        "head_sha": run.get("head_sha"),
        "head_branch": run.get("head_branch"),
        "status": status,
        "conclusion": conclusion,
        "run_attempt": run.get("run_attempt"),
        "created_at": run.get("created_at"),
        "updated_at": run.get("updated_at"),
        "classification": cls,
        "is_evidence_by_itself": False,
        "is_green_hosted_observation": False,
        "fetch_would_write_the_completed_run": status == "completed",
        "may_exact_fetch_without_a_green_descendant": status == "completed"
        and conclusion == "success",
        "can_answer_a_not_green_observation": status == "completed" and conclusion == "success",
        "safe_next_action": action,
        "platform_annotated_timeout_cancelled_jobs": [
            row["name"]
            for row in job_rows
            if row["cancellation_classification"]
            == "platform_annotated_timeout_cancellation_not_a_test_failure"
        ],
        "jobs": job_rows,
    }


def recursive_order(timeout_minutes: int | None) -> list[dict[str, Any]]:
    """The ordering constraints the rehearsal exercises, in operator-facing terms."""
    return [
        {
            "id": "validate_content_before_push",
            "command": "make validate-receipt",
            "rule": (
                "A clean content commit is validated locally before it is pushed. The local "
                "receipt stays outside the tree and is one machine/interpreter only."
            ),
        },
        {
            "id": "push_then_wait_for_completion",
            "command": "python scripts/final_validation_chain.py run-status --sha <commit>",
            "rule": (
                "A queued or in-progress hosted run is not evidence and is not fetched. When "
                "it completes, its conclusion is classified without inventing a cause."
            ),
        },
        {
            "id": "not_green_is_disclosed_not_green",
            "command": "edit the typed prose claim and the issue text, then rebuild the receipt",
            "rule": (
                "Failure and cancellation are disclosed in words as typed claims. A cancelled "
                "job is not a failed test and not a passed validation; the declared "
                f"{timeout_minutes}-minute timeout is reported as a configured bound, not as "
                "the cause."
                if timeout_minutes is not None
                else "Failure and cancellation are disclosed as typed claims; no timeout is declared."
            ),
        },
        {
            "id": "red_exact_evidence_waits_for_green_descendant",
            "command": (
                "python scripts/ci_conversion_execution.py plan --green-sha "
                "<green-descendant> --green-run-id <run>; then the execution command it prints"
            ),
            "rule": (
                "A not-green run is exact-fetched only in a recording commit that also carries "
                "a completed green run of the descendant answering it; after that commit the green descendant is observed, and otherwise ci-receipt-check must fail. "
                "The recursive execution planner also carries exact ancestor green evidence, "
                "the unledgered wave-13 rows, and the wave-14 overlay; a pending row blocks "
                "execution rather than becoming red debt. The controlled conversion command fails closed "
                "unless the answering green commit has a faithful green local validate receipt; "
                "it reads every red run's job records and logs, then every ancestor green run's, then the answering green run's, and then the ledger before writing any evidence directory."
            ),
        },
        {
            "id": "multi_red_conversion_preserves_same_commit_runs",
            "command": (
                "python scripts/ci_receipt.py conversion-fetch --red <sha>:<run> [--red <sha>:<run> ...] "
                "[--green-evidence <ancestor-sha>:<run> ...] --green-sha <green-descendant> --green-run-id <run>"
            ),
            "rule": (
                "A batch conversion never collapses two runs of one commit: the latest listed "
                "run is canonical and every earlier exact run is supplementary evidence. Exact "
                "green evidence of a strict ancestor is recorded beside red rows without being "
                "called red debt. A green commit still cannot observe itself; only the descendant "
                "recording commit contains the fetched bytes."
            ),
        },
        {
            "id": "recording_commit_rebuilds_derived_followers",
            "command": "make ci-receipt; make paper",
            "rule": (
                "The recording commit contains evidence written before it, rebuilds the receipt "
                "and generated followers from it, and is itself unobserved."
            ),
        },
        {
            "id": "recording_head_is_the_next_content_problem",
            "command": "make validate-receipt",
            "rule": (
                "A commit cannot carry the receipt of its own future hosted run. After the recording commit "
                "is validated and pushed, the chain begins again at the new head rather than "
                "closing recursively."
            ),
        },
    ]


def rehearsal(root: Path = ROOT) -> dict[str, Any]:
    """Run the ordering rehearsal in memory and say which invariant each scenario holds."""
    text = workflow_text(root, "")
    timeout = workflow_timeout_minutes(text)
    scenarios: list[dict[str, Any]] = []

    def add(name: str, run: dict[str, Any], expected: dict[str, Any]) -> None:
        jobs = run.get("jobs", [])
        run_row = {key: value for key, value in run.items() if key != "jobs"}
        got = classify_run(run_row, jobs)
        checks = {key: got.get(key) == value for key, value in expected.items() if key in got}
        checks["safe_action_matches"] = all(
            fragment in got["safe_next_action"] for fragment in expected.get("action_fragments", [])
        )
        scenarios.append(
            {
                "name": name,
                "classification": got["classification"],
                "checks": checks,
                "held": all(checks.values()),
                "what_this_rehearses": expected["what"],
            }
        )

    add(
        "in_progress_is_waited_out",
        {"id": 1, "status": "in_progress", "conclusion": None, "jobs": []},
        {
            "what": "an unfinished run is neither fetched nor called red or green",
            "classification": "in_progress_or_not_completed",
            "fetch_would_write_the_completed_run": False,
            "can_answer_a_not_green_observation": False,
            "action_fragments": ["wait", "record nothing"],
        },
    )
    add(
        "completed_success_is_only_a_candidate_until_recorded",
        {"id": 2, "status": "completed", "conclusion": "success", "jobs": []},
        {
            "what": "success in the API is not yet a committed observation",
            "classification": "completed_success_candidate_observation",
            "fetch_would_write_the_completed_run": True,
            "is_green_hosted_observation": False,
            "can_answer_a_not_green_observation": True,
        },
    )
    add(
        "failure_is_disclosed_and_exact_evidence_waits",
        {"id": 3, "status": "completed", "conclusion": "failure", "jobs": []},
        {
            "what": "a failed run remains not green until answered by a green descendant",
            "classification": "completed_not_green",
            "fetch_would_write_the_completed_run": True,
            "can_answer_a_not_green_observation": False,
            "action_fragments": ["typed claim", "same recording commit"],
        },
    )
    add(
        "cancellation_at_the_declared_timeout_is_not_a_test_failure",
        {
            "id": 4,
            "status": "completed",
            "conclusion": "cancelled",
            "jobs": [
                {
                    "id": 40,
                    "name": "validate (x)",
                    "status": "completed",
                    "conclusion": "cancelled",
                    "steps": [{"name": "make validate", "conclusion": "cancelled"}],
                }
            ],
        },
        {
            "what": (
                "cancellation is disclosed with the configured timeout as a bound, without "
                "inferring that the timeout or anything else caused it"
            ),
            "classification": "completed_cancelled_not_green",
            "fetch_would_write_the_completed_run": True,
            "can_answer_a_not_green_observation": False,
            "action_fragments": ["typed claim", "same recording commit"],
        },
    )

    order = recursive_order(timeout)
    order_ids = [row["id"] for row in order]
    order_checks = {
        "local_validation_precedes_hosted_waiting": order_ids.index("validate_content_before_push")
        < order_ids.index("push_then_wait_for_completion"),
        "disclosure_precedes_exact_red_fetch": order_ids.index("not_green_is_disclosed_not_green")
        < order_ids.index("red_exact_evidence_waits_for_green_descendant"),
        "receipt_is_built_before_the_next_head_is_validated": order_ids.index(
            "recording_commit_rebuilds_derived_followers"
        )
        < order_ids.index("recording_head_is_the_next_content_problem"),
        "declared_timeout_is_the_workflows": timeout == workflow_timeout_minutes(text),
    }
    scenarios.append(
        {
            "name": "recursive_receipt_order_never_closes_in_one_commit",
            "classification": "ordering_rules",
            "checks": order_checks,
            "held": all(order_checks.values()),
            "what_this_rehearses": (
                "a commit cannot carry the receipt of its own future run; a recording commit "
                "is the next unobserved head"
            ),
        }
    )
    return {
        "schema": SCHEMA,
        "what": (
            "An in-memory rehearsal of the final-validation and hosted-observation ordering. "
            "It writes no evidence, fetches nothing, and is not a validation run."
        ),
        "declared_timeout": cancellation_disclosure(timeout),
        "ordering": order,
        "scenarios": scenarios,
        "all_held": all(row["held"] for row in scenarios),
    }


def _receipts_dir(root: Path) -> Path:
    given = os.environ.get(RECEIPTS_ENV)
    if given:
        return Path(given)
    common = _git(root, "rev-parse", "--git-common-dir").strip()
    return (root / common).resolve() / "contabench" / "validate_receipts"


def local_validation_state(root: Path, sha: str) -> dict[str, Any]:
    """The local validate receipt of ``sha``, without treating it as hosted evidence."""
    try:
        gate = json.loads(_git(root, "show", f"{sha}:{PUSH_GATE_PATH}"))
        command = gate["required_command"]
    except (RuntimeError, ValueError, KeyError) as exc:
        return {"state": "push_gate_unreadable", "problem": str(exc)}
    expected_tree = _git(root, "rev-parse", f"{sha}^{{tree}}").strip()
    directory = _receipts_dir(root)
    path = directory / f"{sha}.json"
    if not path.exists():
        return {
            "state": "no_local_receipt",
            "required_command": command,
            "receipt_path": str(path),
            "meaning": "no local full-validation receipt of this exact commit is visible here",
        }
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"state": "unreadable", "required_command": command, "problem": str(exc)}
    problems = []
    if receipt.get("schema") != VALIDATE_RECEIPT_SCHEMA:
        problems.append("the receipt is not a validate receipt")
    if not isinstance(receipt.get("rc"), int):
        problems.append("the receipt records no integer exit code")
    if receipt.get("commit") != sha:
        problems.append("the receipt names another commit")
    if receipt.get("tree") != expected_tree:
        problems.append("the receipt names another tree")
    if receipt.get("command") != command:
        problems.append("the receipt is of another command")
    if receipt.get("clean_before") is not True:
        problems.append("the tree was not clean before the run")
    if receipt.get("clean_after") is not True:
        problems.append("the tree was not clean after the run")
    if problems:
        state = "not_faithful"
    elif receipt.get("rc") == 0:
        state = "green_local_receipt"
    else:
        state = "red_local_receipt"
    return {
        "state": state,
        "required_command": command,
        "receipt_path": str(path),
        "rc": receipt.get("rc"),
        "problems": problems,
        "evidence_limit": "one local machine and interpreter; not a hosted matrix observation",
    }


def chain_status(root: Path, rev: str = "HEAD") -> dict[str, Any]:
    """Current local/hosted chain facts, offline. Writes nothing."""
    receipt = ci_receipt.build_receipt(root)
    head = ci_receipt.head_status(root, receipt, rev)
    sha = head["commit"]
    text = workflow_text(root, rev)
    timeout = workflow_timeout_minutes(text)
    prose = receipt["prose_claims"]["claims"]
    unrecorded = [
        {
            "run_id": row["run_id"],
            "head_sha": row["head_sha"],
            "claimed_conclusion": row["claimed_conclusion"],
            "claimed_in": row["claimed_in"],
        }
        for row in prose
        if row["state"] == "not_recorded"
    ]
    return {
        "schema": SCHEMA,
        "commit": sha,
        "head": head,
        "local_validation": local_validation_state(root, sha),
        "hosted_receipt": {
            "state": head["state"],
            "meaning": head["meaning"],
            "unrecorded_typed_claims": unrecorded,
            "all_observations_green": receipt["all_observations_green"],
            "scope": receipt["all_observations_green_scope"],
        },
        "declared_timeout": cancellation_disclosure(timeout),
        "ordering_reminder": [row["id"] for row in recursive_order(timeout)],
        "not_a_validation_or_observation": (
            "This report runs no tests and fetches nothing. It arranges evidence that already "
            "exists and states what may safely happen next."
        ),
    }


def _gh_json(path: str) -> Any:
    done = subprocess.run(["gh", "api", "--method", "GET", path], capture_output=True, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"gh api {path}: {done.stderr.decode(errors='replace').strip()}")
    return json.loads(done.stdout)


def run_status(root: Path, sha: str, run_id: int | None = None) -> dict[str, Any]:
    """Read-only hosted status of one run; writes nothing and records nothing."""
    sha = _git(root, "rev-parse", "--verify", f"{sha}^{{commit}}").strip()
    listed = _gh_json(f"repos/{ci_receipt.REPOSITORY}/actions/runs?head_sha={sha}&per_page=100")
    runs = [
        row
        for row in listed.get("workflow_runs", [])
        if row.get("path") == ci_receipt.WORKFLOW_PATH
    ]
    if not runs:
        raise RuntimeError(f"no validate workflow run of {sha}")
    if run_id is None:
        run = max(runs, key=lambda row: (row["created_at"], row["id"]))
    else:
        matches = [row for row in runs if row.get("id") == run_id]
        if not matches:
            raise RuntimeError(f"run {run_id} is not a validate workflow run of {sha}")
        run = matches[0]
    detailed = _gh_json(f"repos/{ci_receipt.REPOSITORY}/actions/runs/{run['id']}")
    jobs = _gh_json(
        f"repos/{ci_receipt.REPOSITORY}/actions/runs/{run['id']}/jobs?filter=all&per_page=100"
    )["jobs"]
    annotated_jobs = []
    for job in jobs:
        row = dict(job)
        job_id = row.get("id")
        if isinstance(job_id, int):
            row["annotations"] = _gh_json(
                f"repos/{ci_receipt.REPOSITORY}/check-runs/{job_id}/annotations"
            )
        annotated_jobs.append(row)
    classified = classify_run(detailed, annotated_jobs)
    text = workflow_text(root, sha)
    timeout = workflow_timeout_minutes(text)
    return {
        "schema": SCHEMA,
        "what": (
            "A read-only inspection of the hosted API. It writes no evidence and does not "
            "refresh the ledger; use ci_receipt.py fetch only when the recording order permits."
        ),
        "commit": sha,
        "run": classified,
        "declared_timeout": cancellation_disclosure(timeout),
        "recording_rule": {
            "if_completed_success": "a candidate observation only; record it in a later commit",
            "if_failure_or_cancelled": (
                "disclose as a typed claim, repair in a content commit, and exact-fetch it only "
                "in the same recording commit as the completed green run of a descendant"
            ),
            "if_not_completed": "wait; nothing is evidence yet",
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("rehearsal", help="run the in-memory ordering rehearsal")
    status = sub.add_parser("status", help="offline chain facts of one commit; writes nothing")
    status.add_argument("--rev", default="HEAD")
    watched = sub.add_parser("run-status", help="read-only hosted run status; writes nothing")
    watched.add_argument("--sha", required=True)
    watched.add_argument("--run-id", type=int)
    args = parser.parse_args(argv)
    try:
        if args.command == "rehearsal":
            doc = rehearsal(ROOT)
        elif args.command == "status":
            doc = chain_status(ROOT, args.rev)
        else:
            doc = run_status(ROOT, args.sha, args.run_id)
    except (RuntimeError, ci_receipt.EvidenceError) as exc:
        print(f"final-validation-chain: {exc}", file=sys.stderr)
        return 2
    print(render_json(doc), end="")
    if args.command == "rehearsal" and not doc["all_held"]:
        print("final-validation-chain: a rehearsal invariant did not hold", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
