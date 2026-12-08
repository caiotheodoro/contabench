#!/usr/bin/env python3
"""Exact inventory and fail-closed readiness reader for current recursive-CI conversion debt.

The builder is offline. It reads only the committed CI ledger projection, receipt, temporary
justification rows, typed prose claims and git ancestry. It writes a deterministic integration
artifact; it does not inspect a hosted run, infer a timeout or other cancellation cause, write
exact evidence, refresh the ledger, convert debt, or validate anything.

    python scripts/ci_recursive_conversion_readiness.py build --write
    python scripts/ci_recursive_conversion_readiness.py check
    python scripts/ci_recursive_conversion_readiness.py candidate --green-sha <commit> --green-run-id <run>

The candidate command is an offline shape only. A candidate becomes executable only after the
exact content commit has a faithful green local validation receipt, is pushed, and the exact
hosted run id has completed successfully on the hosted matrix.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_merged_runs as merged_runs  # noqa: E402

OUT = "data/integration/ci_recursive_conversion_readiness.json"
TEMPORARY_KIND = "disclosed_until_first_green_descendant"
PERMANENT_CANCELLATION_KIND = "cancelled_before_any_job_failed"
_SHA = re.compile(r"^[0-9a-f]{40}$")


class ReadinessError(RuntimeError):
    """The committed CI recording inputs cannot be read as a controlled inventory."""


def _load(root: Path, rel: str) -> Any:
    try:
        return json.loads((root / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ReadinessError(f"{rel}: {exc}") from exc


def _sha256(root: Path, rel: str) -> str:
    try:
        return hashlib.sha256((root / rel).read_bytes()).hexdigest()
    except OSError as exc:
        raise ReadinessError(f"{rel}: {exc}") from exc


def _dump(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _matrix_shape(job_conclusions: list[str]) -> str:
    values = sorted(job_conclusions)
    if values and all(value == "failure" for value in values):
        return "all_jobs_failure"
    if values and all(value == "cancelled" for value in values):
        return "all_jobs_cancelled"
    if values == ["cancelled", "failure"]:
        return "one_job_cancelled_one_job_failure"
    if values == ["cancelled", "success"]:
        return "one_job_cancelled_one_job_success"
    if not values:
        return "no_jobs_in_ledger_projection"
    return "other_matrix_shape"


def _timeout_state(job_conclusions: list[str]) -> str:
    if "cancelled" not in job_conclusions:
        return "not_applicable_no_cancelled_run_or_job_in_projection"
    return (
        "unknown_not_inferred: the committed projection records cancellation but no timeout "
        "annotation or exact log for this row; cancellation is not proof of timeout"
    )


def _strictly_reaches(red_sha: str, green_sha: str, ancestors_of_green: set[str]) -> bool:
    return red_sha != green_sha and red_sha in ancestors_of_green


def inventory(root: Path = ROOT) -> dict[str, Any]:
    """The exact committed temporary-row inventory, with no conclusion promoted to evidence."""
    ledger = _load(root, merged_runs.LEDGER)
    receipt = _load(root, merged_runs.RECEIPT)
    justifications = _load(root, merged_runs.JUSTIFICATIONS)
    claims = _load(root, merged_runs.PROSE_CLAIMS)
    ledger_runs = {row["id"]: row for row in ledger["runs"]}
    prose_claims = {
        (row.get("run_id"), row.get("head_sha"), row.get("claimed_conclusion"))
        for row in claims.get("claims", [])
    }
    observations = merged_runs.run_observations(receipt)
    observed_run_ids = {row["run"]["id"] for row in observations}
    green_observations = [row for row in observations if row["green_on_every_matrix_interpreter"]]
    green_ancestors: dict[str, set[str]] = {}
    ancestry_cache: dict[str, set[str]] = {}

    def merged_into(sha: str) -> set[str]:
        if sha not in ancestry_cache:
            ancestry_cache[sha] = merged_runs.ancestors(root, sha)
        return ancestry_cache[sha]

    rows: list[dict[str, Any]] = []
    for row in sorted(
        (
            item
            for item in justifications.get("justifications", [])
            if item.get("kind") == TEMPORARY_KIND
        ),
        key=lambda item: item["run_id"],
    ):
        run_id = row.get("run_id")
        sha = row.get("head_sha")
        conclusion = row.get("conclusion")
        if type(run_id) is not int or not isinstance(sha, str):
            raise ReadinessError("a temporary row lacks a controlled run id or commit")
        ledger_row = ledger_runs.get(run_id)
        if ledger_row is None:
            raise ReadinessError(f"temporary run {run_id} is absent from the committed ledger")
        if ledger_row["head_sha"] != sha or ledger_row["conclusion"] != conclusion:
            raise ReadinessError(f"temporary run {run_id} disagrees with the committed ledger")
        job_conclusions = [job["conclusion"] for job in ledger_row.get("jobs", [])]
        failed_test_projection = (
            "at_least_one_failed_test_named_in_ledger_projection"
            if any(job.get("failed_tests") for job in ledger_row.get("jobs", []))
            else "no_failed_test_named_in_ledger_projection"
        )
        exact_green_descendants: list[dict[str, Any]] = []
        for observation in green_observations:
            green_sha = observation["commit"]
            if green_sha not in green_ancestors:
                green_ancestors[green_sha] = merged_runs.ancestors(root, green_sha)
            if _strictly_reaches(sha, green_sha, green_ancestors[green_sha]):
                exact_green_descendants.append(
                    {
                        "commit": green_sha,
                        "run_id": observation["run"]["id"],
                        "conclusion": observation["run"]["conclusion"],
                    }
                )
        exact_green_descendants.sort(key=lambda item: item["run_id"])
        permanent_reason = merged_runs._kind_holds(
            PERMANENT_CANCELLATION_KIND,
            ledger_row,
            ledger["runs"],
            receipt["observations"],
            merged_into,
            claims,
        )
        rows.append(
            {
                "run_id": run_id,
                "head_sha": sha,
                "conclusion": conclusion,
                "stated_in": row["stated_in"],
                "head_branch": ledger_row["head_branch"],
                "created_at": ledger_row["created_at"],
                "typed_prose_claim_present": (run_id, sha, conclusion) in prose_claims,
                "exact_observation_present": run_id in observed_run_ids,
                "ledger_projection": {
                    "matrix_shape": _matrix_shape(job_conclusions),
                    "job_conclusions": {
                        job["name"]: job["conclusion"] for job in ledger_row.get("jobs", [])
                    },
                    "failed_test_projection": failed_test_projection,
                    "pytest_failure_error_progress_markers": {
                        job["name"]: (job.get("pytest_progress") or {}).get("F", 0)
                        + (job.get("pytest_progress") or {}).get("E", 0)
                        for job in ledger_row.get("jobs", [])
                    },
                    "timeout_state": _timeout_state(job_conclusions),
                    "unread_detail_state": (
                        "unknown: neither a job log nor an annotation is exact committed evidence "
                        "for this row"
                    ),
                    "projection_not_evidence": True,
                },
                "green_strict_descendants_in_committed_receipt": exact_green_descendants,
                "permanent_cancellation_kind": {
                    "holds_now": permanent_reason is None,
                    "why_not_or_not_applicable": permanent_reason,
                    "conditional_boundary": (
                        "only a whole-cancelled run whose every job concluded cancelled with no "
                        "failed test or pytest failure/error progress marker read and whose ledger "
                        "lists a later same-branch run may use the permanent cancellation kind; a partial cancellation, mixed matrix, "
                        "failure, timeout, unfinished run or unknown completion may not"
                    ),
                },
                "readiness_state": (
                    "expired_green_strict_descendant_exists"
                    if exact_green_descendants
                    else "blocked_no_green_strict_descendant_in_committed_receipt"
                ),
                "conversion_requirement_if_candidate_becomes_exactly_green": (
                    "exact_fetch_required_after_every_external_precondition"
                    if permanent_reason is not None
                    else "permanent_cancellation_rewrite_available_after_recording_order"
                ),
            }
        )

    conversion_plan = merged_runs.conversion_plan(
        ledger,
        receipt,
        justifications,
        merged_into("HEAD"),
        merged_into,
        claims,
    )
    claimed_outside_ledger_rows = [
        {
            **row,
            "ledger_projection": {
                "matrix_shape": "unknown_no_ledger_row_yet",
                "timeout_state": "unknown_not_inferred: no ledger row or exact log is committed for this row",
                "unread_detail_state": "unknown: the typed prose claim carries only the completed run-level conclusion",
                "projection_not_evidence": True,
            },
            "recording_state": "waiting_for_lawful_ledger_refresh_and_justification_row",
        }
        for row in conversion_plan.get("claimed_outside_ledger_rows", [])
    ]
    unjustified_ledger_rows = [
        {
            **row,
            "recording_state": "ledger_row_present_without_a_controlled_justification_row",
        }
        for row in conversion_plan.get("unjustified_ledger_rows", [])
    ]

    counts_by_conclusion: dict[str, int] = {}
    counts_by_matrix_shape: dict[str, int] = {}
    for row in rows:
        counts_by_conclusion[row["conclusion"]] = counts_by_conclusion.get(row["conclusion"], 0) + 1
        shape = row["ledger_projection"]["matrix_shape"]
        counts_by_matrix_shape[shape] = counts_by_matrix_shape.get(shape, 0) + 1

    def input_ref(rel: str) -> str:
        return f"{rel}#sha256:{_sha256(root, rel)}"

    return {
        "schema": "contabench.ci_recursive_conversion_readiness.v2",
        "what": (
            "Exact offline inventory and fail-closed readiness state of the committed temporary "
            "recursive-CI rows. It is not hosted evidence, exact evidence, validation, permission "
            "to fetch, or a conversion. Input references use the one-line path#sha256 form so the "
            "CI receipt digest-holder reader can audit which recording inputs the artifact prints."
        ),
        "input_files": {
            "ledger": input_ref(merged_runs.LEDGER),
            "receipt": input_ref(merged_runs.RECEIPT),
            "justifications": input_ref(merged_runs.JUSTIFICATIONS),
            "prose_claims": input_ref(merged_runs.PROSE_CLAIMS),
        },
        "ledger_input_state": {
            "fetched_at": ledger["fetched_at"],
            "n_runs": len(ledger["runs"]),
        },
        "inventory": {
            "n_temporary_rows": len(rows),
            "counts_by_conclusion": dict(sorted(counts_by_conclusion.items())),
            "counts_by_matrix_shape": dict(sorted(counts_by_matrix_shape.items())),
            "rows": rows,
        },
        "recording_boundary_rows": {
            "n_claimed_outside_ledger_rows": len(claimed_outside_ledger_rows),
            "claimed_outside_ledger_rows": claimed_outside_ledger_rows,
            "n_unjustified_ledger_rows": len(unjustified_ledger_rows),
            "unjustified_ledger_rows": unjustified_ledger_rows,
            "n_rows_in_offline_conversion_scope": (
                len(rows) + len(claimed_outside_ledger_rows) + len(unjustified_ledger_rows)
            ),
            "boundary_rule": (
                "a typed claim outside the ledger and an unjustified ledger row are recording "
                "debt in the offline conversion scope, but neither is exact evidence; an "
                "unfinished run is not claimable and is not typed as a conclusion"
            ),
        },
        "overall_readiness": {
            "state": (
                "blocked_no_green_strict_descendant_in_committed_receipt"
                if rows
                and not any(row["green_strict_descendants_in_committed_receipt"] for row in rows)
                else "at_least_one_row_needs_controlled_conversion_or_rewrite"
            ),
            "n_rows_blocked": sum(
                not row["green_strict_descendants_in_committed_receipt"] for row in rows
            ),
            "n_rows_with_green_strict_descendant": sum(
                bool(row["green_strict_descendants_in_committed_receipt"]) for row in rows
            ),
            "conversion_executed_by_this_reader": False,
            "ledger_boundary": (
                f"the committed ledger was fetched at {ledger['fetched_at']}; a later hosted run "
                "is outside this inventory until lawful recording, and that absence is neither "
                "success, failure, cancellation, timeout nor unknown justification evidence"
            ),
        },
        "execution_preconditions": [
            {
                "id": "strict_descendant",
                "state": "unsatisfied_in_committed_receipt",
                "requirement": (
                    "the answering green commit must be a strict git descendant of each red or "
                    "cancelled commit it answers; equality never answers a row"
                ),
            },
            {
                "id": "faithful_local_validation_receipt",
                "state": "external_precondition_not_satisfied_by_this_reader",
                "requirement": (
                    "the exact green content commit must have a faithful local make validate "
                    "receipt with exit code zero before any network fetch"
                ),
            },
            {
                "id": "exact_hosted_green_run",
                "state": "external_precondition_not_satisfied_by_this_reader",
                "requirement": (
                    "the exact hosted run id of that same content commit must be completed with "
                    "run conclusion success and green matrix jobs; no partial success, cancelled "
                    "sibling, timeout, failure, unknown state or substituted run qualifies"
                ),
            },
            {
                "id": "recording_position",
                "state": "execution_time_precondition",
                "requirement": "HEAD must be exactly the green commit and the worktree must be clean",
            },
            {
                "id": "latest_run_completeness",
                "state": "execution_time_preflight",
                "requirement": (
                    "for every red or cancelled commit, the latest listed run must be in the same "
                    "conversion or already exact canonical evidence"
                ),
            },
            {
                "id": "network_before_write",
                "state": "execution_time_preflight",
                "requirement": "every API read and log read must complete before any evidence or ledger write",
            },
        ],
        "preservation_rule": (
            "Failure remains failure, cancellation remains cancellation, partial success plus "
            "cancellation remains partial rather than green or failed, timeout is never inferred "
            "from cancellation, unknown or unfinished state is never typed as a conclusion, and "
            "a successful run is never passed as red debt."
        ),
    }


def write_inventory(root: Path = ROOT) -> dict[str, Any]:
    data = inventory(root)
    path = root / OUT
    new = _dump(data)
    old = path.read_text(encoding="utf-8") if path.exists() else None
    path.parent.mkdir(parents=True, exist_ok=True)
    if old != new:
        path.write_text(new, encoding="utf-8")
    return data


def check_inventory(root: Path = ROOT) -> list[str]:
    path = root / OUT
    if not path.is_file():
        return [f"{OUT} is missing"]
    expected = _dump(inventory(root))
    actual = path.read_text(encoding="utf-8")
    return [] if actual == expected else [f"{OUT} is not what the committed CI inputs give"]


def candidate_readiness(
    root: Path,
    green_sha: str,
    green_run_id: int,
    *,
    synthetic_green_ancestors: set[str] | None = None,
) -> dict[str, Any]:
    """Offline candidate rows for the current inventory; never a green/validation claim."""
    cache: dict[str, set[str]] = {}

    def real_merged_into(sha: str) -> set[str]:
        if sha not in cache:
            cache[sha] = merged_runs.ancestors(root, sha)
        return cache[sha]

    if synthetic_green_ancestors is None:
        green = merged_runs.resolve_commit(root, green_sha)
        merged_into = real_merged_into
    else:
        if not _SHA.match(green_sha):
            raise ReadinessError("a synthetic green descendant must be full lowercase hex")
        green = green_sha
        synthetic = set(synthetic_green_ancestors) | {green}

        def merged_into(sha: str) -> set[str]:
            return synthetic if sha == green else real_merged_into(sha)

    base = merged_runs.conversion_candidates(
        _load(root, merged_runs.LEDGER),
        _load(root, merged_runs.RECEIPT),
        _load(root, merged_runs.JUSTIFICATIONS),
        merged_into("HEAD"),
        merged_into,
        _load(root, merged_runs.PROSE_CLAIMS),
        green,
        green_run_id,
    )
    base["schema"] = "contabench.ci_recursive_conversion_candidate_readiness.v1"
    base["candidate_not_green_by_this_reader"] = True
    base["external_green_preconditions_uninspected"] = [
        "faithful local validation receipt of the exact content commit",
        "completed success of the exact hosted run id on every matrix job",
        "HEAD equality and a clean worktree at execution time",
    ]
    base["conversion_executed_by_this_reader"] = False
    return base


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build", help="print the inventory; with --write, update the artifact")
    build.add_argument("--write", action="store_true")
    sub.add_parser("check", help="compare the committed artifact with committed inputs")
    candidate = sub.add_parser(
        "candidate",
        help="offline candidate conversion rows; writes nothing and never evidence",
    )
    candidate.add_argument("--green-sha", required=True)
    candidate.add_argument("--green-run-id", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            data = write_inventory(ROOT) if args.write else inventory(ROOT)
        elif args.command == "candidate":
            data = candidate_readiness(ROOT, args.green_sha, args.green_run_id)
        else:
            problems = check_inventory(ROOT)
            if problems:
                for problem in problems:
                    print(f"ci-recursive-conversion-readiness: {problem}", file=sys.stderr)
                return 1
            print("ci-recursive-conversion-readiness: inventory artifact is current")
            return 0
    except (ReadinessError, merged_runs.CoverageError) as exc:
        print(f"ci-recursive-conversion-readiness: {exc}", file=sys.stderr)
        return 2
    if args.command == "build" and args.write:
        print(f"ci-recursive-conversion-readiness: wrote {OUT}")
    else:
        print(_dump(data), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
