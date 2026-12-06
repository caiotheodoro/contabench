#!/usr/bin/env python3
"""Integration-ready execution plan for the wave-13 recursive CI conversion debt.

The planner is offline. It reads the committed ledger, receipt, prose claims, temporary
justification rows, git ancestry, and `data/integration/ci_conversion_execution_wave13.json`.
It does not inspect a hosted run, fetch evidence, write evidence, or validate anything. Its
`plan` becomes executable only after the exact descendant content commit has a faithful local
validation receipt, has been pushed, and its exact hosted run has completed successfully.

    python scripts/ci_conversion_execution.py plan --green-sha <commit> --green-run-id <run>
    python scripts/ci_conversion_execution.py check

`check` uses a synthetic, never-resolved descendant shape over HEAD's ancestry. It does not call
HEAD green and is not evidence about HEAD.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_merged_runs as merged_runs  # noqa: E402

SPEC = "data/integration/ci_conversion_execution_wave13.json"
WAVE12_GREEN_RUN_ID = 47666025729
WAVE13_FIRST_PUSH_RUN_ID = 47684270508
WAVE13_FINAL_RUN_ID = 47684497671
_SYNTHETIC_GREEN_RUN_ID = 99999999999
# A synthetically named descendant used only by `check`. It is intentionally not a commit in
# the repository; the check supplies HEAD's ancestry as its ancestry without writing a git object.
_SYNTHETIC_GREEN_SHA = "f" * 40
_SHA = re.compile(r"^[0-9a-f]{40}$")
_REPORTED = {"cancelled_unconfirmed", "unknown", "cancelled", "failure"}
_KINDS = {"temporary", "permanent_cancellation"}


class PlanError(RuntimeError):
    """The execution input or the committed CI state cannot be read safely."""


def _load(root: Path, rel: str) -> Any:
    try:
        return json.loads((root / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PlanError(f"{rel}: {exc}") from exc


def load_spec(root: Path) -> dict[str, Any]:
    """Read the exact wave-13 input rows, refusing shape drift before any plan is printed."""
    spec = _load(root, SPEC)
    if spec.get("schema") != "contabench.ci_conversion_execution_spec.v2":
        raise PlanError(f"{SPEC}: schema is not contabench.ci_conversion_execution_spec.v2")
    rows = spec.get("wave13_reconciled_rows")
    if not isinstance(rows, list) or not rows:
        raise PlanError(f"{SPEC}: wave13_reconciled_rows is empty or not a list")
    seen: set[int] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise PlanError(f"{SPEC}: a wave-13 row is not an object")
        run_id = row.get("run_id")
        sha = row.get("head_sha")
        if type(run_id) is not int or run_id <= 0:
            raise PlanError(f"{SPEC}: a row has no positive integer run_id")
        if run_id in seen:
            raise PlanError(f"{SPEC}: run {run_id} is repeated")
        seen.add(run_id)
        if not isinstance(sha, str) or not _SHA.match(sha):
            raise PlanError(f"{SPEC}: run {run_id} has no full lowercase commit id")
        if row.get("reported_conclusion") not in _REPORTED:
            raise PlanError(f"{SPEC}: run {run_id} has an uncontrolled reported_conclusion")
        if row.get("kind") not in _KINDS:
            raise PlanError(f"{SPEC}: run {run_id} has an uncontrolled kind")
        if row.get("reported_conclusion") == "unknown" and "No conclusion is claimed" not in str(
            row.get("basis")
        ):
            raise PlanError(f"{SPEC}: run {run_id} is unknown but its basis does not say so")
    return spec


def _ancestry_cache(root: Path):
    cache: dict[str, set[str]] = {}

    def merged_into(sha: str) -> set[str]:
        if sha not in cache:
            cache[sha] = merged_runs.ancestors(root, sha)
        return cache[sha]

    return merged_into


def build_execution_plan(
    root: Path,
    green_sha: str,
    green_run_id: int,
    *,
    synthetic_green_ancestors: set[str] | None = None,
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

    ledger = _load(root, merged_runs.LEDGER)
    receipt = _load(root, merged_runs.RECEIPT)
    justifications = _load(root, merged_runs.JUSTIFICATIONS)
    claims = _load(root, merged_runs.PROSE_CLAIMS)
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

    wave13_rows: list[dict[str, Any]] = []
    for item in spec["wave13_reconciled_rows"]:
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
                handling="already covered by the committed temporary conversion rows; exact fetch required without duplication",
            )
        else:
            row.update(
                state="exact_fetch_required",
                handling=item["conversion_handling"],
            )
            exact_red[run_id] = {
                "run_id": run_id,
                "head_sha": sha,
                "source": "wave13_reconciled_execution_input",
                "reported_conclusion": item["reported_conclusion"],
                "handling": item["conversion_handling"],
            }
        wave13_rows.append(row)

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
    if red_fetch_rows:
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
        "schema": "contabench.ci_conversion_execution_plan.v1",
        "what": (
            "Offline exact execution plan for the wave-13 recursive CI conversion debt. "
            "It is not evidence, validation, a hosted inspection, or permission to fetch."
        ),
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
            "remains cancelled, a failure remains a failure, an unknown completion is not typed "
            "as either, and a successful run is never passed as red debt."
        ),
        "blocked_today_because": (
            "no completed green observed descendant of the integrated wave-13 content exists in "
            "the committed receipt; this plan only makes the later recording step exact"
        ),
    }


def self_check(root: Path) -> dict[str, Any]:
    """Structural check over a synthetic descendant shape; no git object or evidence is written."""
    head_ancestors = merged_runs.ancestors(root, "HEAD")
    plan = build_execution_plan(
        root,
        _SYNTHETIC_GREEN_SHA,
        _SYNTHETIC_GREEN_RUN_ID,
        synthetic_green_ancestors=head_ancestors,
    )
    command = plan["execution_command"] or ""
    problems: list[str] = []
    if plan["base_conversion_rows"]["n_rows"] != 47:
        problems.append(
            f"base conversion rows are {plan['base_conversion_rows']['n_rows']}, not 47"
        )
    if plan["base_conversion_rows"]["n_exact_fetch_required"] != 47:
        problems.append(
            "base exact-fetch rows are "
            f"{plan['base_conversion_rows']['n_exact_fetch_required']}, not 47"
        )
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
    if any(row["head_sha"] == _SYNTHETIC_GREEN_SHA for row in plan["red_fetch_rows"]):
        problems.append("a red row is the synthetic answering green commit itself")
    if plan["green_candidate"]["sha"] != _SYNTHETIC_GREEN_SHA:
        problems.append("the synthetic green candidate shape is not the one checked")
    return {
        "schema": "contabench.ci_conversion_execution_check.v1",
        "what": (
            "Offline structural self-check of the conversion execution machinery over a "
            "synthetic descendant shape; nothing here calls HEAD green or validated."
        ),
        "problems": problems,
        "passed": not problems,
        "n_red_fetch_rows": plan["n_red_fetch_rows"],
        "n_base_temporary_rows": plan["base_conversion_rows"]["n_rows"],
        "uses_synthetic_green_run_id": _SYNTHETIC_GREEN_RUN_ID,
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
