#!/usr/bin/env python3
"""Prepare wave-15 lane-run recording and justification rows without green inference.

The committed input is `data/integration/ci_wave15_run_boundaries.json`: typed read-only
hosted-run boundaries, never evidence. This script reads that input, the committed CI ledger,
receipt, prose claims, justifications and git ancestry. It classifies every wave-15 lane or
integration-chain run as outside integrated history, pending without a conclusion, waiting for
a ledger refresh, ready for a permanent cancellation justification, or temporary recording
debt. It writes nothing unless `write-justifications --write` is given, and that writer only
appends rows whose exact ledger shape and prose claim already exist.

    python scripts/ci_wave15_run_classification.py report
    python scripts/ci_wave15_run_classification.py check
    python scripts/ci_wave15_run_classification.py write-justifications [--write]

No command fetches a run, refreshes the ledger, records a prose claim, calls a model, builds a
split, or treats any run as green validation. A successful descendant never converts a red or
cancelled run into evidence; temporary rows still wait for the exact-evidence conversion
protocol, while permanent cancellation rows are available only when the existing
`cancelled_before_any_job_failed` condition holds in the ledger itself.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_merged_runs as merged_runs  # noqa: E402

SPEC = "data/integration/ci_wave15_run_boundaries.json"
SCHEMA = "contabench.ci_wave15_run_boundaries.v1"
DECISION = "D252"
CLAIMED_IN = f"DECISIONS.md {DECISION}"
CLASSIFICATIONS = {
    "temporary_recording_debt",
    "candidate_permanent_cancellation",
    "pending_no_conclusion",
    "outside_integrated_history",
}
CONCLUSIONS = {"failure", "cancelled"}
JOB_KEYS = {"id", "name", "reported_status", "reported_conclusion"}


class ClassificationError(RuntimeError):
    """The typed boundary input or committed CI state is unsafe to use."""


def dump(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def load_json(root: Path, rel: str) -> Any:
    try:
        return json.loads((root / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ClassificationError(f"{rel}: {exc}") from exc


def _positive_int(value: Any) -> bool:
    return type(value) is int and value > 0


def _sha(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 40
        and all(ch in "0123456789abcdef" for ch in value)
    )


def _validate_job_rows(rows: list[dict[str, Any]], *, rel: str, run_id: int) -> None:
    if not rows:
        raise ClassificationError(f"{rel}: run {run_id} has no matrix job rows")
    names = set()
    for job in rows:
        if set(job) != JOB_KEYS:
            raise ClassificationError(f"{rel}: run {run_id} has an uncontrolled job row shape")
        if not _positive_int(job["id"]) or job["name"] in names:
            raise ClassificationError(f"{rel}: run {run_id} has a bad or repeated job row")
        names.add(job["name"])
        if job["reported_status"] not in {"queued", "in_progress", "completed"}:
            raise ClassificationError(f"{rel}: run {run_id} has an uncontrolled job status")
        if job["reported_conclusion"] not in {"success", "failure", "cancelled", "skipped", None}:
            raise ClassificationError(f"{rel}: run {run_id} has an uncontrolled job conclusion")


def validate_spec(spec: dict[str, Any]) -> list[str]:
    """Shape and internal-consistency problems of the typed wave-15 boundary input."""
    problems: list[str] = []
    if spec.get("schema") != SCHEMA:
        return [f"schema is not {SCHEMA}"]
    seen: set[int] = set()

    def common(row: dict[str, Any], rel: str) -> None:
        run_id = row.get("run_id")
        if not _positive_int(run_id):
            problems.append(f"{rel}: a row has no positive integer run_id")
            return
        if run_id in seen:
            problems.append(f"{rel}: run {run_id} is repeated")
        seen.add(run_id)
        if not _sha(row.get("head_sha")):
            problems.append(f"{rel}: run {run_id} has no full lowercase commit id")
        if not isinstance(row.get("head_branch"), str) or not row["head_branch"].startswith(
            "contabench-wave15"
        ):
            problems.append(f"{rel}: run {run_id} has no wave-15 branch name")
        if row.get("classification") not in CLASSIFICATIONS:
            problems.append(f"{rel}: run {run_id} has an uncontrolled classification")
        if not isinstance(row.get("classification_basis"), str) or not row[
            "classification_basis"
        ].strip():
            problems.append(f"{rel}: run {run_id} has no classification basis")
        if not isinstance(row.get("jobs"), list):
            problems.append(f"{rel}: run {run_id} jobs are not a list")
        else:
            try:
                _validate_job_rows(row["jobs"], rel=rel, run_id=run_id)
            except ClassificationError as exc:
                problems.append(str(exc))

    for row in spec.get("integrated_rows", []):
        common(row, "integrated_rows")
        if row.get("reported_status") != "completed":
            problems.append(f"integrated_rows: run {row.get('run_id')} is not completed")
        if row.get("reported_conclusion") not in CONCLUSIONS:
            problems.append(
                f"integrated_rows: run {row.get('run_id')} is not concluded failure or cancelled"
            )
        if row.get("classification") not in {
            "temporary_recording_debt",
            "candidate_permanent_cancellation",
        }:
            problems.append(
                f"integrated_rows: run {row.get('run_id')} has an outside/pending classification"
            )
        expected = (
            "cancelled_before_any_job_failed"
            if row.get("classification") == "candidate_permanent_cancellation"
            else "disclosed_until_first_green_descendant"
        )
        if row.get("prepared_justification_kind") != expected:
            problems.append(
                f"integrated_rows: run {row.get('run_id')} prepares the wrong justification kind"
            )
        jobs = row.get("jobs") if isinstance(row.get("jobs"), list) else []
        all_cancelled = bool(jobs) and all(
            job.get("reported_status") == "completed"
            and job.get("reported_conclusion") == "cancelled"
            for job in jobs
        )
        if row.get("classification") == "candidate_permanent_cancellation":
            if row.get("reported_conclusion") != "cancelled" or not all_cancelled:
                problems.append(
                    f"integrated_rows: run {row.get('run_id')} is not an all-cancelled candidate"
                )
            if "later same-branch run exists" not in row.get("classification_basis", ""):
                problems.append(
                    f"integrated_rows: run {row.get('run_id')} does not name later same-branch supersession"
                )
        elif row.get("reported_conclusion") == "cancelled" and all_cancelled:
            if "no later same-branch run" not in row.get("classification_basis", ""):
                problems.append(
                    f"integrated_rows: all-cancelled run {row.get('run_id')} does not say why it is temporary"
                )
    all_boundary_rows = [
        *spec.get("integrated_rows", []),
        *spec.get("pending_rows", []),
        *spec.get("outside_integrated_history_rows", []),
    ]
    for row in spec.get("integrated_rows", []):
        if not isinstance(row.get("created_at"), str) or not row["created_at"].endswith("Z"):
            problems.append(f"integrated_rows: run {row.get('run_id')} has no UTC created_at")
            continue
        later_same_branch = [
            other
            for other in all_boundary_rows
            if other.get("run_id") != row.get("run_id")
            and other.get("head_branch") == row.get("head_branch")
            and isinstance(other.get("created_at"), str)
            and other["created_at"] > row["created_at"]
        ]
        if row.get("classification") == "candidate_permanent_cancellation" and not later_same_branch:
            problems.append(
                f"integrated_rows: candidate run {row.get('run_id')} has no later same-branch boundary row"
            )
        jobs = row.get("jobs") if isinstance(row.get("jobs"), list) else []
        all_cancelled = bool(jobs) and all(
            job.get("reported_status") == "completed"
            and job.get("reported_conclusion") == "cancelled"
            for job in jobs
        )
        if (
            row.get("classification") == "temporary_recording_debt"
            and row.get("reported_conclusion") == "cancelled"
            and all_cancelled
            and later_same_branch
        ):
            problems.append(
                f"integrated_rows: all-cancelled run {row.get('run_id')} is misclassified as temporary"
            )
    for row in spec.get("pending_rows", []):
        common(row, "pending_rows")
        if row.get("classification") != "pending_no_conclusion":
            problems.append(f"pending_rows: run {row.get('run_id')} is not pending_no_conclusion")
        if row.get("reported_status") not in {"queued", "in_progress"}:
            problems.append(f"pending_rows: run {row.get('run_id')} has a concluded status")
        if "reported_conclusion" in row and row.get("reported_conclusion") is not None:
            problems.append(f"pending_rows: run {row.get('run_id')} types a conclusion")
        if "no run conclusion" not in row.get("classification_basis", ""):
            problems.append(f"pending_rows: run {row.get('run_id')} does not disclaim a conclusion")
    for row in spec.get("outside_integrated_history_rows", []):
        common(row, "outside_integrated_history_rows")
        if row.get("classification") != "outside_integrated_history":
            problems.append(
                f"outside_integrated_history_rows: run {row.get('run_id')} has another classification"
            )
        if row.get("reported_conclusion") not in CONCLUSIONS:
            problems.append(
                f"outside_integrated_history_rows: run {row.get('run_id')} is not a concluded non-success"
            )
    for key in ("integrated_rows", "pending_rows", "outside_integrated_history_rows"):
        if not isinstance(spec.get(key), list):
            problems.append(f"{key} is not a list")
    return problems


def load_spec(root: Path) -> dict[str, Any]:
    spec = load_json(root, SPEC)
    problems = validate_spec(spec)
    if problems:
        raise ClassificationError("; ".join(problems))
    return spec


def _claims_by_id(claims: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {c["run_id"]: c for c in claims.get("claims", []) if type(c.get("run_id")) is int}


def _justifications_by_id(justifications: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {
        row["run_id"]: row
        for row in justifications.get("justifications", [])
        if type(row.get("run_id")) is int
    }


def _permanent_condition(
    ledger_run: dict[str, Any],
    ledger: dict[str, Any],
    observations: list[dict[str, Any]],
    merged_into: Any,
    claims: dict[str, Any],
) -> str | None:
    return merged_runs._kind_holds(
        "cancelled_before_any_job_failed",
        ledger_run,
        ledger["runs"],
        observations,
        merged_into,
        claims,
    )


def classify(
    root: Path,
    *,
    ledger: dict[str, Any] | None = None,
    receipt: dict[str, Any] | None = None,
    justifications: dict[str, Any] | None = None,
    claims: dict[str, Any] | None = None,
    rev: str = "HEAD",
) -> dict[str, Any]:
    """The wave-15 recording preparation state. Pure but for git ancestry reads."""
    spec = load_spec(root)
    ledger = ledger if ledger is not None else load_json(root, merged_runs.LEDGER)
    receipt = receipt if receipt is not None else load_json(root, merged_runs.RECEIPT)
    justifications = (
        justifications if justifications is not None else load_json(root, merged_runs.JUSTIFICATIONS)
    )
    claims = claims if claims is not None else load_json(root, merged_runs.PROSE_CLAIMS)
    merged = merged_runs.ancestors(root, rev)
    cache: dict[str, set[str]] = {}

    def merged_into(sha: str) -> set[str]:
        if sha not in cache:
            cache[sha] = merged_runs.ancestors(root, sha)
        return cache[sha]

    observations = merged_runs.run_observations(receipt)
    observed_ids = {obs["run"]["id"] for obs in observations}
    green_observations = [obs for obs in observations if obs["green_on_every_matrix_interpreter"]]
    ledger_by_id = {run["id"]: run for run in ledger.get("runs", [])}
    claims_by_id = _claims_by_id(claims)
    just_by_id = _justifications_by_id(justifications)
    problems: list[str] = []
    rows: list[dict[str, Any]] = []
    prepared_claims: list[dict[str, Any]] = []
    prepared_justifications: list[dict[str, Any]] = []
    commands: list[str] = []

    for item in spec["outside_integrated_history_rows"]:
        in_history = item["head_sha"] in merged
        state = "outside_integrated_history" if not in_history else "spec_ancestry_disagrees"
        if in_history:
            problems.append(
                f"run {item['run_id']} is marked outside integrated history but is in {rev}"
            )
        rows.append(
            {
                "run_id": item["run_id"],
                "head_sha": item["head_sha"],
                "head_branch": item["head_branch"],
                "input_classification": item["classification"],
                "reported_conclusion": item["reported_conclusion"],
                "recording_state": state,
                "action": "no justification row: the commit is outside the integrated history of HEAD",
            }
        )

    dynamic_integrated_rows = list(spec["integrated_rows"])
    for item in spec["pending_rows"]:
        ledger_run = ledger_by_id.get(item["run_id"])
        state = "pending_no_conclusion_not_in_ledger"
        action = "wait for the run to conclude; refresh nothing and type no conclusion"
        if ledger_run is not None:
            if ledger_run.get("conclusion") is None:
                state = "pending_no_conclusion_in_ledger"
                action = "the unconcluded merged run blocks a lawful ledger refresh"
                rows.append(
                    {
                        "run_id": item["run_id"],
                        "head_sha": item["head_sha"],
                        "head_branch": item["head_branch"],
                        "input_classification": item["classification"],
                        "reported_conclusion": None,
                        "recording_state": state,
                        "action": action,
                    }
                )
                continue
            conclusion = ledger_run.get("conclusion")
            if conclusion == "success":
                rows.append(
                    {
                        "run_id": item["run_id"],
                        "head_sha": item["head_sha"],
                        "head_branch": item["head_branch"],
                        "input_classification": item["classification"],
                        "reported_conclusion": "success",
                        "recording_state": "ledger_reports_success_no_red_debt",
                        "action": (
                            "no justification row is needed for a successful ledger row; this is still "
                            "only a ledger projection, never validation evidence or a green inference"
                        ),
                    }
                )
                continue
            if conclusion not in CONCLUSIONS:
                rows.append(
                    {
                        "run_id": item["run_id"],
                        "head_sha": item["head_sha"],
                        "head_branch": item["head_branch"],
                        "input_classification": item["classification"],
                        "reported_conclusion": conclusion,
                        "recording_state": "ledger_conclusion_uncontrolled",
                        "action": "do not write anything; inspect the exact run through the controlled path",
                    }
                )
                problems.append(f"run {item['run_id']} resolved to uncontrolled conclusion {conclusion!r}")
                continue
            jobs = ledger_run.get("jobs", [])
            all_cancelled = bool(jobs) and all(
                job.get("conclusion") == "cancelled" and not job.get("failed_tests")
                for job in jobs
            )
            later_same_branch = any(
                other.get("head_branch") == ledger_run.get("head_branch")
                and other.get("id") != ledger_run.get("id")
                and (other.get("created_at"), other.get("id"))
                > (ledger_run.get("created_at"), ledger_run.get("id"))
                for other in ledger.get("runs", [])
            )
            candidate = conclusion == "cancelled" and all_cancelled and later_same_branch
            dynamic_integrated_rows.append(
                {
                    **item,
                    "reported_status": "completed",
                    "reported_conclusion": conclusion,
                    "classification": (
                        "candidate_permanent_cancellation" if candidate else "temporary_recording_debt"
                    ),
                    "prepared_justification_kind": (
                        "cancelled_before_any_job_failed"
                        if candidate
                        else "disclosed_until_first_green_descendant"
                    ),
                    "classification_basis": (
                        "the input was pending when typed; this row is dynamically classified only "
                        "after the refreshed ledger itself carries a conclusion"
                    ),
                    "resolved_from_pending_input": True,
                }
            )
            continue
        rows.append(
            {
                "run_id": item["run_id"],
                "head_sha": item["head_sha"],
                "head_branch": item["head_branch"],
                "input_classification": item["classification"],
                "reported_conclusion": None,
                "recording_state": state,
                "action": action,
            }
        )

    for item in dynamic_integrated_rows:
        run_id = item["run_id"]
        sha = item["head_sha"]
        out: dict[str, Any] = {
            "run_id": run_id,
            "head_sha": sha,
            "head_branch": item["head_branch"],
            "input_classification": item["classification"],
            "reported_conclusion": item["reported_conclusion"],
            "prepared_justification_kind": item["prepared_justification_kind"],
        }
        if item.get("resolved_from_pending_input"):
            out["resolved_from_pending_input"] = True
        if sha not in merged:
            out.update(
                recording_state="spec_ancestry_disagrees",
                action="do not record it as integrated debt; repair the boundary in a new decision entry",
            )
            problems.append(f"run {run_id} is marked integrated but its commit is outside {rev}")
        elif run_id in observed_ids:
            out.update(
                recording_state="exact_observation_present",
                action="no justification row; exact evidence controls the run",
            )
        else:
            ledger_run = ledger_by_id.get(run_id)
            if ledger_run is None:
                out.update(
                    recording_state="waiting_for_ledger_refresh",
                    action=(
                        "no justification can exist yet; after every merged pending run concludes, "
                        "refresh the ledger and compare this exact run id"
                    ),
                )
            elif (ledger_run.get("head_sha"), ledger_run.get("conclusion")) != (
                sha,
                item["reported_conclusion"],
            ):
                out.update(
                    recording_state="ledger_disagrees_with_boundary",
                    action="do not write anything; the refreshed ledger and exact run record control",
                    ledger_conclusion=ledger_run.get("conclusion"),
                )
                problems.append(
                    f"run {run_id}: ledger commit/conclusion disagrees with the typed boundary"
                )
            else:
                claim = claims_by_id.get(run_id)
                claim_state = "absent"
                if claim is not None:
                    if (claim.get("head_sha"), claim.get("claimed_conclusion")) == (
                        sha,
                        item["reported_conclusion"],
                    ):
                        claim_state = "present"
                    else:
                        claim_state = "contradictory"
                        problems.append(f"run {run_id}: the prose claim contradicts the boundary")
                given = just_by_id.get(run_id)
                if given is not None:
                    kind = given.get("kind")
                    why_not = merged_runs._kind_holds(
                        str(kind), ledger_run, ledger["runs"], observations, merged_into, claims
                    )
                    if why_not is None and (given.get("head_sha"), given.get("conclusion")) == (
                        sha,
                        item["reported_conclusion"],
                    ):
                        out.update(
                            recording_state="justification_committed",
                            justification_kind=kind,
                            action="no append; the committed justification condition holds",
                        )
                    else:
                        out.update(
                            recording_state="committed_justification_does_not_hold",
                            justification_kind=kind,
                            action="do not append a duplicate; repair only through a new decision entry",
                            reason=why_not,
                        )
                        problems.append(f"run {run_id}: its committed justification does not hold")
                else:
                    permanent_why = _permanent_condition(
                        ledger_run, ledger, observations, merged_into, claims
                    )
                    candidate_holds = permanent_why is None
                    has_green_descendant = any(
                        sha in merged_into(obs["commit"]) for obs in green_observations
                    )
                    if item["classification"] == "candidate_permanent_cancellation":
                        if candidate_holds:
                            state = "permanent_cancellation_justification_ready"
                            action = (
                                "append cancelled_before_any_job_failed after the controlled prose "
                                "claim exists; no red log fetch is needed while the condition holds"
                            )
                            kind = "cancelled_before_any_job_failed"
                        else:
                            state = "permanent_candidate_condition_not_holding"
                            action = (
                                "do not use the permanent kind; record temporary debt or repair the boundary: "
                                + str(permanent_why)
                            )
                            kind = "disclosed_until_first_green_descendant"
                            problems.append(
                                f"run {run_id}: candidate permanent cancellation does not hold in the ledger"
                            )
                    elif has_green_descendant:
                        state = "temporary_debt_expired_exact_evidence_required"
                        action = (
                            "a green observed descendant exists, so the temporary justification can no longer "
                            "hold; exact red evidence or a permanent kind is required. The green run is not the red log"
                        )
                        kind = "disclosed_until_first_green_descendant"
                    else:
                        state = "temporary_justification_ready"
                        action = (
                            "append disclosed_until_first_green_descendant after the controlled prose claim exists; "
                            "this is temporary recording-order debt only"
                        )
                        kind = "disclosed_until_first_green_descendant"
                    out.update(
                        recording_state=state,
                        action=action,
                        prose_claim_state=claim_state,
                    )
                    if claim_state == "absent":
                        prepared_claims.append(
                            {
                                "run_id": run_id,
                                "head_sha": sha,
                                "claimed_conclusion": item["reported_conclusion"],
                                "claimed_in": CLAIMED_IN,
                            }
                        )
                        commands.append(
                            "make ci-prose-claim-record "
                            f"SHA={sha} RUN_ID={run_id} CLAIMED_IN='{CLAIMED_IN}'"
                        )
                    if state in {
                        "permanent_cancellation_justification_ready",
                        "temporary_justification_ready",
                    }:
                        prepared_justifications.append(
                            {
                                "run_id": run_id,
                                "head_sha": sha,
                                "conclusion": item["reported_conclusion"],
                                "kind": kind,
                                "stated_in": CLAIMED_IN,
                            }
                        )
        rows.append(out)

    states = {}
    for row in rows:
        states[row["recording_state"]] = states.get(row["recording_state"], 0) + 1
    actionable = {
        "permanent_cancellation_justification_ready",
        "temporary_justification_ready",
        "temporary_debt_expired_exact_evidence_required",
        "permanent_candidate_condition_not_holding",
        "committed_justification_does_not_hold",
        "ledger_disagrees_with_boundary",
        "pending_row_resolved_in_ledger",
        "spec_ancestry_disagrees",
    }
    return {
        "schema": "contabench.ci_wave15_run_classification.v1",
        "what": (
            "Offline wave-15 hosted-run recording preparation. Rows and commands are preparation only: "
            "they are not evidence, refresh nothing, and infer no green validation."
        ),
        "boundary_input": SPEC,
        "decision": DECISION,
        "rows": rows,
        "counts": {
            "integrated_concluded_rows": len(spec["integrated_rows"]),
            "pending_rows": len(spec["pending_rows"]),
            "outside_integrated_history_rows": len(spec["outside_integrated_history_rows"]),
            "by_recording_state": states,
        },
        "prepared_prose_claim_rows": prepared_claims,
        "prepared_justification_rows": prepared_justifications,
        "prose_claim_commands": commands,
        "problems": problems,
        "check_would_fail": bool(problems)
        or any(row["recording_state"] in actionable for row in rows),
    }


def write_justifications(root: Path, *, write: bool) -> dict[str, Any]:
    """Append prepared justification rows, only after claims and exact ledger rows exist."""
    report = classify(root)
    if report["problems"]:
        raise ClassificationError("; ".join(report["problems"]))
    rows = report["prepared_justification_rows"]
    missing_claims = {row["run_id"] for row in report["prepared_prose_claim_rows"]}
    ready = [row for row in rows if row["run_id"] not in missing_claims]
    withheld = [row["run_id"] for row in rows if row["run_id"] in missing_claims]
    result = {
        "schema": "contabench.ci_wave15_justification_write.v1",
        "write_requested": write,
        "rows_ready": ready,
        "rows_withheld_until_controlled_prose_claim": sorted(withheld),
        "files_written": [],
        "nothing_written_reason": None,
    }
    if not write:
        result["nothing_written_reason"] = "dry run"
        return result
    if not ready:
        result["nothing_written_reason"] = "no row is ready; controlled prose claims or ledger rows are missing"
        return result
    path = root / merged_runs.JUSTIFICATIONS
    current = load_json(root, merged_runs.JUSTIFICATIONS)
    existing = {row.get("run_id") for row in current.get("justifications", [])}
    overlap = sorted(existing & {row["run_id"] for row in ready})
    if overlap:
        raise ClassificationError(f"justification rows already exist for {overlap}; nothing written")
    updated = dict(current)
    updated["justifications"] = [*current.get("justifications", []), *ready]
    path.write_text(dump(updated), encoding="utf-8")
    result["files_written"] = [merged_runs.JUSTIFICATIONS]
    result["nothing_written_reason"] = None
    return result


def read(root: Path = ROOT) -> dict[str, Any]:
    return classify(root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("report", help="print the offline classification and preparation rows")
    sub.add_parser("check", help="fail on contradiction or actionable ledgered recording debt")
    writer = sub.add_parser(
        "write-justifications",
        help="append only ready wave-15 justification rows; dry-run unless --write",
    )
    writer.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "write-justifications":
            result = write_justifications(ROOT, write=args.write)
            print(dump(result), end="")
            return 0
        result = read(ROOT)
        print(dump(result), end="")
        if args.command == "check" and result["check_would_fail"]:
            print("ci-wave15-run-classification: contradiction or actionable debt", file=sys.stderr)
            return 1
        return 0
    except ClassificationError as exc:
        print(f"ci-wave15-run-classification: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
