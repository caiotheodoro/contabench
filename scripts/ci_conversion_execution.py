#!/usr/bin/env python3
"""Integration-ready execution plan for recursive CI conversion debt.

The planner is offline. It reads the committed ledger, receipt, prose claims, temporary
justification rows, git ancestry, `data/integration/ci_conversion_execution_wave13.json`, and
`data/integration/ci_conversion_execution_wave14.json`. It does not inspect a hosted run,
fetch evidence, write evidence, or validate anything. Its `plan` becomes executable only after
the exact descendant content commit has a faithful local validation receipt, has been pushed,
and its exact hosted run has completed successfully.

    python scripts/ci_conversion_execution.py plan --green-sha <commit> --green-run-id <run>
    python scripts/ci_conversion_execution.py check

`check` uses a synthetic descendant shape over HEAD's ancestry. A pending row, if a future
input carries one, is only an offline candidate or blocking shape. Neither shape calls a commit
green and neither is evidence.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_merged_runs as merged_runs  # noqa: E402

WAVE13_SPEC = "data/integration/ci_conversion_execution_wave13.json"
WAVE14_SPEC = "data/integration/ci_conversion_execution_wave14.json"
# Kept for compatibility with callers that imported the original wave-13 input path.
SPEC = WAVE13_SPEC
WAVE12_GREEN_RUN_ID = 47666025729
WAVE16_PRE_CONVERSION_COMMIT = "09504a5c420927b59f2000d2eb93161a2885635e"
WAVE16_GREEN_RUN_ID = 47754479990
WAVE13_FIRST_PUSH_RUN_ID = 47684270508
WAVE13_FINAL_RUN_ID = 47684497671
_SYNTHETIC_GREEN_RUN_ID = 99999999999
# A synthetically named descendant used only by `check`. It is intentionally not a commit in
# the repository; the check supplies HEAD's ancestry as its ancestry without writing a git object.
_SYNTHETIC_GREEN_SHA = "f" * 40
_SHA = re.compile(r"^[0-9a-f]{40}$")
_REPORTED = {"cancelled_unconfirmed", "unknown", "cancelled", "failure"}
_KINDS = {"temporary", "permanent_cancellation"}
_PENDING_STATUSES = {"queued", "in_progress"}


class PlanError(RuntimeError):
    """The execution input or the committed CI state cannot be read safely."""


def _load(root: Path, rel: str) -> Any:
    try:
        return json.loads((root / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PlanError(f"{rel}: {exc}") from exc


def _validate_concluded_rows(rows: Any, *, rel: str, label: str, seen: set[int]) -> None:
    if not isinstance(rows, list) or not rows:
        raise PlanError(f"{rel}: {label} is empty or not a list")
    for row in rows:
        if not isinstance(row, dict):
            raise PlanError(f"{rel}: a {label} row is not an object")
        run_id = row.get("run_id")
        sha = row.get("head_sha")
        if type(run_id) is not int or run_id <= 0:
            raise PlanError(f"{rel}: a {label} row has no positive integer run_id")
        if run_id in seen:
            raise PlanError(f"{rel}: run {run_id} is repeated")
        seen.add(run_id)
        if not isinstance(sha, str) or not _SHA.match(sha):
            raise PlanError(f"{rel}: run {run_id} has no full lowercase commit id")
        if row.get("reported_conclusion") not in _REPORTED:
            raise PlanError(f"{rel}: run {run_id} has an uncontrolled reported_conclusion")
        if row.get("kind") not in _KINDS:
            raise PlanError(f"{rel}: run {run_id} has an uncontrolled kind")
        if row.get("reported_conclusion") == "unknown" and "No conclusion is claimed" not in str(
            row.get("basis")
        ):
            raise PlanError(f"{rel}: run {run_id} is unknown but its basis does not say so")


def _validate_pending_rows(rows: Any, *, rel: str, seen: set[int]) -> None:
    if not isinstance(rows, list):
        raise PlanError(f"{rel}: pending_rows is not a list")
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "run_id",
            "head_sha",
            "reported_status",
            "basis",
        }:
            raise PlanError(f"{rel}: a pending row does not have exactly its controlled keys")
        run_id = row.get("run_id")
        sha = row.get("head_sha")
        if type(run_id) is not int or run_id <= 0:
            raise PlanError(f"{rel}: a pending row has no positive integer run_id")
        if run_id in seen:
            raise PlanError(f"{rel}: pending run {run_id} repeats a conversion row")
        seen.add(run_id)
        if not isinstance(sha, str) or not _SHA.match(sha):
            raise PlanError(f"{rel}: pending run {run_id} has no full lowercase commit id")
        if row.get("reported_status") not in _PENDING_STATUSES:
            raise PlanError(f"{rel}: pending run {run_id} has an uncontrolled reported_status")
        if "No conclusion is claimed" not in str(row.get("basis")):
            raise PlanError(
                f"{rel}: pending run {run_id} does not say that no conclusion is claimed"
            )


def load_spec(root: Path) -> dict[str, Any]:
    """Read the exact wave-13 and wave-14 inputs, refusing shape drift before planning."""
    spec13 = _load(root, WAVE13_SPEC)
    if spec13.get("schema") != "contabench.ci_conversion_execution_spec.v2":
        raise PlanError(f"{WAVE13_SPEC}: schema is not contabench.ci_conversion_execution_spec.v2")
    spec14 = _load(root, WAVE14_SPEC)
    if spec14.get("schema") != "contabench.ci_conversion_execution_wave14_spec.v1":
        raise PlanError(
            f"{WAVE14_SPEC}: schema is not contabench.ci_conversion_execution_wave14_spec.v1"
        )
    seen: set[int] = set()
    _validate_concluded_rows(
        spec13.get("wave13_reconciled_rows"),
        rel=WAVE13_SPEC,
        label="wave13_reconciled_rows",
        seen=seen,
    )
    _validate_concluded_rows(
        spec14.get("wave14_reconciled_rows"),
        rel=WAVE14_SPEC,
        label="wave14_reconciled_rows",
        seen=seen,
    )
    _validate_pending_rows(spec14.get("pending_rows"), rel=WAVE14_SPEC, seen=seen)
    return {
        **spec13,
        "schema": "contabench.ci_conversion_execution_combined_spec.v1",
        "wave14_reconciled_rows": spec14["wave14_reconciled_rows"],
        "pending_rows": spec14["pending_rows"],
        "input_files": [WAVE13_SPEC, WAVE14_SPEC],
        "wave14_what": spec14["what"],
    }


def _ancestry_cache(root: Path):
    cache: dict[str, set[str]] = {}

    def merged_into(sha: str) -> set[str]:
        if sha not in cache:
            cache[sha] = merged_runs.ancestors(root, sha)
        return cache[sha]

    return merged_into


def wave16_pre_conversion_state(root: Path) -> dict[str, Any]:
    """The immutable ledger/receipt/justification/claim input immediately before conversion.

    This is read from the wave-16 content commit itself, never reconstructed by hand. The
    successful hosted run of that commit was not yet ledgered there; its completion is an
    external precondition of the execution regression, exactly as the protocol requires.
    """
    state: dict[str, Any] = {}
    for key, rel in (
        ("ledger", merged_runs.LEDGER),
        ("receipt", merged_runs.RECEIPT),
        ("justifications", merged_runs.JUSTIFICATIONS),
        ("claims", merged_runs.PROSE_CLAIMS),
    ):
        done = subprocess.run(
            ["git", "show", f"{WAVE16_PRE_CONVERSION_COMMIT}:{rel}"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            raise PlanError(
                f"{WAVE16_PRE_CONVERSION_COMMIT}:{rel} is not readable in this clone: "
                "the fixed pre-conversion regression cannot run"
            )
        try:
            state[key] = json.loads(done.stdout)
        except ValueError as exc:
            raise PlanError(f"{WAVE16_PRE_CONVERSION_COMMIT}:{rel}: {exc}") from exc
    return state


def build_execution_plan(
    root: Path,
    green_sha: str,
    green_run_id: int,
    *,
    synthetic_green_ancestors: set[str] | None = None,
    state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The exact conversion execution rows for one completed-green candidate, offline."""
    spec = load_spec(root)
    real_merged_into = _ancestry_cache(root)
    if synthetic_green_ancestors is None:
        green = merged_runs.resolve_commit(root, green_sha)
        merged_into = real_merged_into
    else:
        if not _SHA.match(green_sha):
            raise PlanError("a synthetic green descendant must be full lowercase hex")
        green = green_sha
        synthetic = set(synthetic_green_ancestors) | {green}

        def merged_into(sha: str) -> set[str]:
            return synthetic if sha == green else real_merged_into(sha)

    if state is None:
        ledger = _load(root, merged_runs.LEDGER)
        receipt = _load(root, merged_runs.RECEIPT)
        justifications = _load(root, merged_runs.JUSTIFICATIONS)
        claims = _load(root, merged_runs.PROSE_CLAIMS)
    else:
        try:
            ledger = state["ledger"]
            receipt = state["receipt"]
            justifications = state["justifications"]
            claims = state["claims"]
        except KeyError as exc:
            raise PlanError(f"an injected conversion state lacks {exc.args[0]}") from exc
    history_of_head = merged_into("HEAD")
    base = merged_runs.conversion_candidates(
        ledger,
        receipt,
        justifications,
        history_of_head,
        merged_into,
        claims,
        green,
        green_run_id,
    )
    green_ancestors = merged_into(green)
    observed_ids = {o["run"]["id"] for o in merged_runs.run_observations(receipt)}

    exact_red: dict[int, dict[str, Any]] = {}
    for row in base["rows"]:
        if row["state"] == "exact_fetch_required":
            exact_red[row["run_id"]] = {
                "run_id": row["run_id"],
                "head_sha": row["head_sha"],
                "source": row["source"],
                "reported_conclusion": row["conclusion"],
                "handling": "exact_fetch_required",
            }

    def reconcile(item: dict[str, Any], source: str) -> dict[str, Any]:
        run_id = item["run_id"]
        sha = item["head_sha"]
        row: dict[str, Any] = {
            "run_id": run_id,
            "head_sha": sha,
            "reported_conclusion": item["reported_conclusion"],
            "basis": item["basis"],
        }
        if item.get("kind") == "permanent_cancellation":
            row.update(
                state="permanent_cancellation_kind_committed",
                handling="do not fetch as red debt while the permanent cancellation row holds",
            )
        elif sha == green:
            row.update(
                state="refused_self_evidence",
                handling="a commit cannot be red debt answered by its own run; choose another green descendant and fetch nothing",
            )
        elif sha not in green_ancestors:
            row.update(
                state="not_answered_by_this_green_descendant",
                handling="do not fetch it in this conversion",
            )
        elif run_id in observed_ids:
            row.update(
                state="exact_observation_present",
                handling="no fetch; exact evidence already controls the conclusion",
            )
        elif run_id in exact_red:
            row.update(
                state="exact_fetch_required",
                handling="already covered by the committed conversion rows; exact fetch required without duplication",
            )
        else:
            row.update(
                state="exact_fetch_required",
                handling=item["conversion_handling"],
            )
            exact_red[run_id] = {
                "run_id": run_id,
                "head_sha": sha,
                "source": source,
                "reported_conclusion": item["reported_conclusion"],
                "handling": item["conversion_handling"],
            }
        return row

    wave13_rows = [
        reconcile(item, "wave13_reconciled_execution_input")
        for item in spec["wave13_reconciled_rows"]
    ]
    wave14_rows = [
        reconcile(item, "wave14_reconciled_execution_input")
        for item in spec["wave14_reconciled_rows"]
    ]

    pending_rows: list[dict[str, Any]] = []
    blocking_pending: list[dict[str, Any]] = []
    for item in spec["pending_rows"]:
        run_id = item["run_id"]
        sha = item["head_sha"]
        row: dict[str, Any] = {
            "run_id": run_id,
            "head_sha": sha,
            "reported_status": item["reported_status"],
            "basis": item["basis"],
        }
        blocks = False
        if sha == green and run_id == green_run_id:
            row.update(
                state="answering_green_candidate",
                handling=(
                    "the pending row names the exact green candidate; it is never red fetch input. "
                    "Completed success is an external precondition this offline plan does not inspect"
                ),
            )
        elif sha not in green_ancestors:
            row.update(
                state="not_answered_by_this_green_descendant",
                handling="do not fetch it in this conversion",
            )
        elif sha == green:
            row.update(
                state="pending_same_commit_not_the_candidate",
                handling=(
                    "another pending run of the green commit is unresolved; resolve or supersede it "
                    "before conversion so no red debt is omitted"
                ),
            )
            blocks = True
        else:
            row.update(
                state="resolution_required_before_execution",
                handling=(
                    "the run had no conclusion when typed; do not fetch it as red debt now, and do "
                    "not execute a conversion that would omit it if it later completed red"
                ),
            )
            blocks = True
        row["blocks_execution_command"] = blocks
        pending_rows.append(row)
        if blocks:
            blocking_pending.append({"run_id": run_id, "head_sha": sha, "state": row["state"]})

    green_evidence_rows = [
        {
            "run_id": row["run_id"],
            "head_sha": row["head_sha"],
            "claimed_in": row.get("claimed_in"),
            "state": row["state"],
        }
        for row in base["ancestor_green_rows"]
    ]
    green_fetch_rows = [
        {"sha": row["head_sha"], "run_id": row["run_id"]}
        for row in base["ancestor_green_rows"]
        if row["state"] == "exact_green_evidence_required"
    ]
    red_fetch_rows = sorted(exact_red.values(), key=lambda row: row["run_id"])
    green_fetch_rows.sort(key=lambda row: row["run_id"])
    command = None
    if red_fetch_rows and not blocking_pending:
        command = (
            "python scripts/ci_receipt.py conversion-fetch "
            + " ".join(f"--red {row['head_sha']}:{row['run_id']}" for row in red_fetch_rows)
            + (
                ""
                if not green_fetch_rows
                else " "
                + " ".join(
                    f"--green-evidence {row['sha']}:{row['run_id']}" for row in green_fetch_rows
                )
            )
            + f" --green-sha {green} --green-run-id {green_run_id}"
        )
    return {
        "schema": "contabench.ci_conversion_execution_plan.v2",
        "what": (
            "Offline exact execution plan for recursive CI conversion debt. It is not evidence, "
            "validation, a hosted inspection, or permission to fetch."
        ),
        "input_files": spec["input_files"],
        "green_candidate": {
            "sha": green,
            "run_id": green_run_id,
            "not_green_by_this_plan": True,
            "required_before_execution": [
                "the exact content commit has a faithful local validation receipt outside the tree",
                "the exact hosted run id is completed with conclusion success by read-only inspection",
                "HEAD is exactly the green commit and the worktree is clean",
                "the operator/integration chain has not substituted another run, commit or conclusion",
            ],
        },
        "base_conversion_rows": {
            "n_rows": base["n_rows"],
            "n_exact_fetch_required": base["n_exact_fetch_required"],
            "n_permanent_cancellation_kind_available": base[
                "n_permanent_cancellation_kind_available"
            ],
            "same_commit_groups": base["same_commit_groups"],
        },
        "wave13_reconciled_rows": wave13_rows,
        "wave14_reconciled_rows": wave14_rows,
        "pending_rows": pending_rows,
        "execution_blocked_by_pending_rows": blocking_pending,
        "red_fetch_rows": red_fetch_rows,
        "n_red_fetch_rows": len(red_fetch_rows),
        "ancestor_green_evidence_rows": green_evidence_rows,
        "ancestor_green_fetch_rows": green_fetch_rows,
        "execution_command": command,
        "after_fetch_order": [
            "make ci-receipt",
            "python scripts/ci_merged_runs.py conversion-rewrite --write",
            "make ci-recording-followers",
            "inspect the diff for anything outside evidence, recording outputs, follower outputs and deliberate justification rows",
            "commit the recording commit, validate it locally with make validate-receipt, then push it as the next unobserved head",
        ],
        "preservation_rule": (
            "The exact API record and job logs control every conclusion. A cancelled run or job "
            "remains cancelled, a failure remains a failure, an in-progress or otherwise unknown "
            "completion is not typed as either, and a successful run is never passed as red debt."
        ),
        "blocked_today_because": (
            "no completed green observed descendant of the integrated content head exists in "
            "the committed receipt; this plan only makes the later recording step exact"
        ),
    }


def self_check(root: Path) -> dict[str, Any]:
    """Regression-check the fixed pre-conversion input over a synthetic descendant shape."""
    head_ancestors = merged_runs.ancestors(root, "HEAD")
    state = wave16_pre_conversion_state(root)
    plan = build_execution_plan(
        root,
        _SYNTHETIC_GREEN_SHA,
        _SYNTHETIC_GREEN_RUN_ID,
        synthetic_green_ancestors=head_ancestors,
        state=state,
    )
    command = plan["execution_command"] or ""
    problems: list[str] = []
    if plan["base_conversion_rows"]["n_rows"] != 67:
        problems.append(
            f"base conversion rows are {plan['base_conversion_rows']['n_rows']}, not 67"
        )
    if plan["base_conversion_rows"]["n_exact_fetch_required"] != 67:
        problems.append(
            "base exact-fetch rows are "
            f"{plan['base_conversion_rows']['n_exact_fetch_required']}, not 67"
        )
    if plan["n_red_fetch_rows"] != 67:
        problems.append(f"red fetch rows are {plan['n_red_fetch_rows']}, not 67")
    green_ids = {row["run_id"] for row in plan["ancestor_green_fetch_rows"]}
    if WAVE12_GREEN_RUN_ID not in green_ids:
        problems.append("wave-12 green candidate 47666025729 is not exact ancestor green evidence")
    wave13 = {row["run_id"]: row for row in plan["wave13_reconciled_rows"]}
    if (
        wave13.get(WAVE13_FIRST_PUSH_RUN_ID, {}).get("state")
        != "permanent_cancellation_kind_committed"
    ):
        problems.append("wave-13 whole-cancelled run 47684270508 is not kept out of red conversion")
    if f":{WAVE13_FIRST_PUSH_RUN_ID}" in command:
        problems.append(
            "wave-13 whole-cancelled run 47684270508 is wrongly in the red execution command"
        )
    if wave13.get(WAVE13_FINAL_RUN_ID, {}).get("state") != "exact_fetch_required":
        problems.append("wave-13 run 47684497671 is not exact_fetch_required in the plan")
    if f":{WAVE13_FINAL_RUN_ID}" not in command:
        problems.append("wave-13 run 47684497671 is absent from the execution command")
    wave14 = {row["run_id"]: row for row in plan["wave14_reconciled_rows"]}
    for run_id in (47706642379, 47713778590):
        if wave14.get(run_id, {}).get("state") != "exact_fetch_required":
            problems.append(
                f"wave-14 temporary run {run_id} is not exact_fetch_required in the plan"
            )
        if f":{run_id}" not in command:
            problems.append(f"wave-14 temporary run {run_id} is absent from the execution command")
    for run_id in (47711141770, 47712690157):
        if wave14.get(run_id, {}).get("state") != "permanent_cancellation_kind_committed":
            problems.append(
                f"wave-14 whole-cancelled run {run_id} is not kept as a permanent cancellation"
            )
        if f":{run_id}" in command:
            problems.append(
                f"wave-14 whole-cancelled run {run_id} is wrongly in the red execution command"
            )
    for run_id in (
        47718474278,
        47718810530,
        47719236103,
        47719728731,
        47719807482,
        47720801662,
        47721819519,
        47723682258,
        47730124607,
        47734792995,
    ):
        if f":{run_id}" not in command:
            problems.append(f"wave-15 temporary run {run_id} is absent from the execution command")
    for run_id in (47721237363, 47723097040, 47734172214):
        if f":{run_id}" in command:
            problems.append(
                f"wave-15 whole-cancelled run {run_id} is wrongly in the red execution command"
            )
    if plan["pending_rows"] != []:
        problems.append("the resolved wave-14 input still carries a pending row")
    for run_id in (47641496560, 47656872124):
        if f":{run_id}" not in command:
            problems.append(f"red run {run_id} is absent from the execution command")
    if (
        f"--green-evidence 2320a6dffd7be64e7a3c562e557034a5428a214c:{WAVE12_GREEN_RUN_ID}"
        not in command
    ):
        problems.append("the wave-12 green exact-evidence argument is absent or inexact")
    if "cancelled run or job" not in plan["preservation_rule"]:
        problems.append("the preservation rule does not keep cancellation distinct")
    if "in-progress" not in plan["preservation_rule"]:
        problems.append("the preservation rule does not keep unfinished state distinct")
    if any(row["head_sha"] == _SYNTHETIC_GREEN_SHA for row in plan["red_fetch_rows"]):
        problems.append("a red row is the synthetic answering green commit itself")
    if plan["green_candidate"]["sha"] != _SYNTHETIC_GREEN_SHA:
        problems.append("the synthetic green candidate shape is not the one checked")
    return {
        "schema": "contabench.ci_conversion_execution_check.v4",
        "what": (
            "Offline structural regression check of the conversion execution machinery over the "
            "fixed pre-conversion input of the wave-16 content commit and a synthetic descendant "
            "shape; nothing here calls HEAD green or validated."
        ),
        "fixed_pre_conversion_input": {
            "commit": WAVE16_PRE_CONVERSION_COMMIT,
            "read_from_git_object": True,
            "not_reconstructed_by_hand": True,
        },
        "problems": problems,
        "passed": not problems,
        "n_red_fetch_rows": plan["n_red_fetch_rows"],
        "n_base_temporary_rows": plan["base_conversion_rows"]["n_rows"],
        "uses_synthetic_green_run_id": _SYNTHETIC_GREEN_RUN_ID,
        "pending_rows_in_committed_input": len(plan["pending_rows"]),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="print the offline exact execution plan; writes nothing")
    plan.add_argument("--green-sha", required=True)
    plan.add_argument("--green-run-id", type=int, required=True)
    sub.add_parser("check", help="structural self-check only; writes nothing")
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            result = self_check(ROOT)
        else:
            result = build_execution_plan(ROOT, args.green_sha, args.green_run_id)
    except (PlanError, merged_runs.CoverageError) as exc:
        print(f"ci-conversion-execution: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.command == "check" and not result["passed"]:
        for problem in result["problems"]:
            print(f"ci-conversion-execution: {problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
