#!/usr/bin/env python3
"""Every hosted run in merged history that did not pass is an observation or has a stated
reason not to be one (DECISIONS.md D143; ISSUES.md issue 16).

D104 held the wave-4 range and D121 the wave-5 range, each with a test that named its range.
Wave 6 merged lane commits whose runs had failed and left them ledger rows, as the two waves
before it had. This reads no range: for a commit `rev` (default `HEAD`) it takes every run of
the ledger whose commit `rev` descends from, or is, and whose conclusion is neither `success`
nor missing, and puts it in one of three states.

- `observed`: the receipt holds an observation of that run, with its job records and logs.
- `justified`: a row of `data/manifests/ci_merged_run_justifications.json` names the run, and
  the condition of the row's kind is checked here against the ledger, the receipt and git. A
  kind is one of `KINDS`; a row of another kind justifies nothing.
- `neither`: the run is a ledger row only and nothing says why. `check` fails.

`check` also fails on a justification that names no such run, names an observed run, states
another commit or conclusion than the ledger, or whose condition does not hold.

    python scripts/ci_merged_runs.py report [--rev REV]   # prints the rows as JSON
    python scripts/ci_merged_runs.py check  [--rev REV]   # exit 1 on a problem, 2 without git

Offline; reads git. It fetches nothing, writes nothing, and no state it gives is an
observation: a justified run has no stored log, and what its row says of it is the ledger's.
A run created after the ledger's `fetched_at` is not listed and is not seen here. Since D162 the
runs of merged commits that a typed claim (`ci_evidence/prose_claims.json`) says did not pass,
and that the ledger does not list, are printed under `claimed_outside_ledger`: they are not
rows, the check does not fail on them, and a claim is never evidence (D091). They are what a
refetch of the ledger would bring in as rows to observe or justify.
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
LEDGER = "data/manifests/ci_evidence/runs_ledger.json"
RECEIPT = "data/manifests/ci_receipt.json"
JUSTIFICATIONS = "data/manifests/ci_merged_run_justifications.json"
PROSE_CLAIMS = "data/manifests/ci_evidence/prose_claims.json"
DECISIONS = "DECISIONS.md"

# The closed list of reasons. Adding one is a change to this file and a decision entry.
KINDS = {
    "cancelled_before_any_job_failed": (
        "The run concluded `cancelled`, every job of it concluded `cancelled` with no failed "
        "test or pytest failure/error progress marker read from its log, and the ledger lists "
        "a later run on the same branch: the push that superseded it. Such a run concluded "
        "nothing about its commit."
    ),
    "before_the_first_observation": (
        "The run was created before the run of the earliest observation of the receipt, that "
        "observation is green, and its commit descends from the run's commit. The receipt "
        "protocol did not exist when the run was made."
    ),
    "disclosed_until_first_green_descendant": (
        "The run is already disclosed in `prose_claims.json` and no green observed descendant "
        "of its commit is in the receipt. The row is temporary recording-order debt, never "
        "evidence: it stops holding as soon as such a descendant exists, when the run must be "
        "observed or covered by another kind."
    ),
}
_ENTRY_ID = re.compile(r"\bD\d{3}\b")


class CoverageError(RuntimeError):
    """Git, the ledger, the receipt or the justification file cannot be read."""


def _load(root: Path, rel: str) -> Any:
    try:
        return json.loads((root / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CoverageError(f"{rel}: {exc}") from exc


def ancestors(root: Path, rev: str) -> set[str]:
    """`rev` and every commit it descends from."""
    done = subprocess.run(
        ["git", "rev-list", rev], cwd=root, capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        raise CoverageError(f"git rev-list {rev}: {done.stderr.strip()}")
    return set(done.stdout.split())


def decision_ids(text: str) -> set[str]:
    """Ids that head an entry of DECISIONS.md."""
    return {
        m.group(0)
        for line in text.splitlines()
        if line.startswith("## ")
        for m in [_ENTRY_ID.search(line.split(":", 1)[0])]
        if m
    }


def run_observations(receipt: dict[str, Any]) -> list[dict[str, Any]]:
    """Every exact run observation in the receipt, including same-commit supplementary runs."""
    return [
        run
        for observation in receipt["observations"]
        for run in [
            observation,
            *observation.get("other_observed_runs_of_this_commit", []),
        ]
    ]


def _strictly_reaches(red_sha: str, green_sha: str, merged_into: Any) -> bool:
    """Whether `green_sha` is a strict descendant of `red_sha` under the ancestry reader.

    `merged_into(commit)` includes `commit` itself because it is the `git rev-list` set.
    The red/green protocol is stricter: a run of the green commit cannot answer that same
    commit, so equality is never a descendant answer here.
    """
    return red_sha != green_sha and red_sha in merged_into(green_sha)


def job_failure_signal_read(job: dict[str, Any]) -> bool:
    """A named failed test or a pytest failure/error progress marker was read from the job log."""
    progress = job.get("pytest_progress") or {}
    return bool(job.get("failed_tests")) or bool(progress.get("F") or progress.get("E"))


def _kind_holds(
    kind: str,
    run: dict[str, Any],
    ledger_runs: list[dict[str, Any]],
    observations: list[dict[str, Any]],
    merged_into: Any,
    claims: dict[str, Any] | None = None,
) -> str | None:
    """None when the condition of `kind` holds for `run`, else what does not."""
    if kind == "cancelled_before_any_job_failed":
        if run["conclusion"] != "cancelled":
            return f"the run concluded {run['conclusion']}, not cancelled"
        for job in run["jobs"]:
            if job["conclusion"] != "cancelled" or job_failure_signal_read(job):
                return (
                    f"job {job['name']} concluded {job['conclusion']} or a failed test/failure "
                    "progress marker was read"
                )
        later = [
            r
            for r in ledger_runs
            if r["head_branch"] == run["head_branch"]
            and (r["created_at"], r["id"]) > (run["created_at"], run["id"])
        ]
        if not later:
            return "the ledger lists no later run on the same branch"
        return None
    if kind == "before_the_first_observation":
        if not observations:
            return "the receipt holds no observation"
        first = min(observations, key=lambda o: (o["run"]["created_at"], o["run"]["id"]))
        if not first["green_on_every_matrix_interpreter"]:
            return "the earliest observation is not green"
        if not (run["created_at"], run["id"]) < (first["run"]["created_at"], first["run"]["id"]):
            return "the run was not created before the earliest observed run"
        if run["head_sha"] == first["commit"] or run["head_sha"] not in merged_into(
            first["commit"]
        ):
            return "the earliest observed commit does not descend from the run's commit"
        return None
    if kind == "disclosed_until_first_green_descendant":
        claimed = [
            c
            for c in (claims or {}).get("claims", [])
            if c.get("run_id") == run["id"]
            and c.get("head_sha") == run["head_sha"]
            and c.get("claimed_conclusion") == run["conclusion"]
        ]
        if not claimed:
            return "the run is not disclosed in prose_claims.json"
        for obs in observations:
            if obs["green_on_every_matrix_interpreter"] and _strictly_reaches(
                run["head_sha"], obs["commit"], merged_into
            ):
                return "a green observed descendant exists; the run must be observed"
        return None
    return f"{kind!r} is not a kind this script knows"


def coverage(
    ledger: dict[str, Any],
    receipt: dict[str, Any],
    justifications: dict[str, Any],
    merged: set[str],
    merged_into: Any,
    decisions: set[str],
    claims: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Pure but for `merged_into(sha)`, which gives the ancestors of a commit."""
    observations = run_observations(receipt)
    observed_runs = {o["run"]["id"]: o for o in observations}
    by_run = {}
    problems: list[str] = []
    for row in justifications.get("justifications", []):
        if row.get("run_id") in by_run:
            problems.append(f"run {row.get('run_id')} is justified twice")
        by_run[row.get("run_id")] = row
    listed = {r["id"]: r for r in ledger["runs"]}
    rows = []
    for run in ledger["runs"]:
        if run["head_sha"] not in merged or run["conclusion"] in ("success", None):
            continue
        row: dict[str, Any] = {
            "run_id": run["id"],
            "head_sha": run["head_sha"],
            "head_branch": run["head_branch"],
            "conclusion": run["conclusion"],
        }
        given = by_run.get(run["id"])
        if run["id"] in observed_runs:
            row["state"] = "observed"
            if given is not None:
                problems.append(f"run {run['id']} is an observation and is also justified")
        elif given is None:
            row["state"] = "neither"
            problems.append(
                f"run {run['id']} of {run['head_sha'][:12]} concluded {run['conclusion']}, is "
                "in merged history, and is neither an observation nor justified"
            )
        else:
            why_not = _kind_holds(
                str(given.get("kind")), run, ledger["runs"], observations, merged_into, claims
            )
            stated = _ENTRY_ID.findall(str(given.get("stated_in", "")))
            if (given.get("head_sha"), given.get("conclusion")) != (
                run["head_sha"],
                run["conclusion"],
            ):
                why_not = "the row states another commit or conclusion than the ledger"
            elif not stated or not set(stated) <= decisions:
                why_not = "stated_in names no entry of DECISIONS.md, or one that does not exist"
            row["kind"] = given.get("kind")
            row["state"] = "justified" if why_not is None else "neither"
            if why_not is not None:
                problems.append(f"run {run['id']}: its justification does not hold: {why_not}")
        rows.append(row)
    for run_id in by_run:
        if run_id not in listed:
            problems.append(f"justified run {run_id} is not in the ledger")
        elif listed[run_id]["head_sha"] not in merged:
            problems.append(f"justified run {run_id} is of a commit outside merged history")
        elif listed[run_id]["conclusion"] in ("success", None):
            problems.append(f"justified run {run_id} concluded success or nothing")
    counts = {
        state: sum(r["state"] == state for r in rows)
        for state in ("observed", "justified", "neither")
    }
    outside = sorted(
        (
            {
                "run_id": c["run_id"],
                "head_sha": c["head_sha"],
                "claimed_conclusion": c["claimed_conclusion"],
                "claimed_in": c["claimed_in"],
            }
            for c in (claims or {}).get("claims", [])
            if c.get("head_sha") in merged
            and c.get("claimed_conclusion") not in ("success", None)
            and c.get("run_id") not in listed
            and c.get("run_id") not in observed_runs
        ),
        key=lambda c: c["run_id"],
    )
    return {
        "rows": rows,
        "counts": counts,
        "problems": problems,
        "ledger_fetched_at": ledger.get("fetched_at"),
        "claimed_outside_ledger": outside,
    }


def conversion_plan(
    ledger: dict[str, Any],
    receipt: dict[str, Any],
    justifications: dict[str, Any],
    merged: set[str],
    merged_into: Any,
    claims: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """What converting each temporary row takes, without fetching or writing anything.

    The plan names exact run ids because a typed claim is of one run, not of whichever run
    of the commit happens to be latest when the conversion is read. It never treats the
    temporary row, the prose claim or a green descendant as a log of the red run.
    """
    observations = run_observations(receipt)
    observed_runs = {o["run"]["id"]: o for o in observations}
    listed = {r["id"]: r for r in ledger["runs"]}
    rows: list[dict[str, Any]] = []
    for given in justifications.get("justifications", []):
        if given.get("kind") != "disclosed_until_first_green_descendant":
            continue
        run_id = given.get("run_id")
        run = listed.get(run_id)
        row: dict[str, Any] = {
            "run_id": run_id,
            "head_sha": given.get("head_sha"),
            "conclusion": given.get("conclusion"),
        }
        if run is None:
            row.update(
                state="not_in_ledger",
                action="refetch the ledger before converting; never type a ledger row",
                fetch_command=None,
            )
        elif (run["head_sha"], run["conclusion"]) != (
            given.get("head_sha"),
            given.get("conclusion"),
        ):
            row.update(
                state="row_disagrees_with_ledger",
                action="correct the row only to the ledger's exact commit and conclusion",
                fetch_command=None,
            )
        elif run["head_sha"] not in merged:
            row.update(
                state="outside_merged_history",
                action="remove the temporary row; it is not covering a run of this history",
                fetch_command=None,
            )
        else:
            green_descendant = next(
                (
                    obs
                    for obs in observations
                    if obs["green_on_every_matrix_interpreter"]
                    and _strictly_reaches(run["head_sha"], obs["commit"], merged_into)
                ),
                None,
            )
            if green_descendant is None:
                row.update(
                    state="waiting_for_a_green_observed_descendant",
                    action=(
                        "no conversion is possible yet; the temporary row remains recording-order "
                        "debt and is not evidence"
                    ),
                    fetch_command=None,
                )
            elif run_id in observed_runs:
                row.update(
                    state="expired_and_observed",
                    action=(
                        "remove the temporary row; the exact run is now an observation answered "
                        f"by green observed descendant {green_descendant['commit']}"
                    ),
                    fetch_command=None,
                )
            elif (
                _kind_holds(
                    "cancelled_before_any_job_failed",
                    run,
                    ledger["runs"],
                    observations,
                    merged_into,
                    claims,
                )
                is None
            ):
                row.update(
                    state="expired_and_permanent_kind_available",
                    action=(
                        "replace the temporary kind with cancelled_before_any_job_failed; no "
                        "observation is needed for a run that decided nothing"
                    ),
                    fetch_command=None,
                )
            else:
                row.update(
                    state="expired_and_observation_missing",
                    action=(
                        "fetch exactly this run as an observation, then remove the temporary row; "
                        "the green descendant answers the red observation but is not its log"
                    ),
                    fetch_command=(
                        "python scripts/ci_receipt.py pair-fetch "
                        f"--red-sha {run['head_sha']} --red-run-id {run_id} "
                        f"--green-sha {green_descendant['commit']} "
                        f"--green-run-id {green_descendant['run']['id']}"
                    ),
                )
        rows.append(row)
    rows.sort(key=lambda r: (r["run_id"] is None, r["run_id"] or 0))
    missing = [r for r in rows if r["state"] == "expired_and_observation_missing"]

    # Since D162 a typed claim can be public before the ledger is refreshed. The final head of
    # wave 11 is exactly that case: the run is real and disclosed, but it was created after
    # ledger.fetched_at. Such a claim is not a temporary justification row (the check would
    # refuse a row about a run the ledger does not list), and it must not disappear from the
    # conversion plan for that reason.
    unledgered_rows: list[dict[str, Any]] = []
    for claim in (claims or {}).get("claims", []):
        run_id = claim.get("run_id")
        sha = claim.get("head_sha")
        conclusion = claim.get("claimed_conclusion")
        if (
            run_id in listed
            or run_id in observed_runs
            or conclusion in ("success", None)
            or sha not in merged
        ):
            continue
        green_descendant = next(
            (
                obs
                for obs in observations
                if obs["green_on_every_matrix_interpreter"]
                and _strictly_reaches(sha, obs["commit"], merged_into)
            ),
            None,
        )
        row: dict[str, Any] = {
            "run_id": run_id,
            "head_sha": sha,
            "conclusion": conclusion,
            "claimed_in": claim.get("claimed_in"),
        }
        if green_descendant is None:
            row.update(
                state="waiting_for_a_green_observed_descendant_and_ledger_refresh",
                action=(
                    "no conversion is possible yet; the typed claim is disclosure only, not a "
                    "ledger row, log or observation"
                ),
                fetch_command=None,
            )
        else:
            row.update(
                state="expired_unledgered_observation_missing",
                action=(
                    "pair-fetch exactly this run with its green descendant and refresh the ledger "
                    "in the same recording commit; the green descendant answers the red "
                    "observation but is never its log"
                ),
                fetch_command=(
                    "python scripts/ci_receipt.py pair-fetch "
                    f"--red-sha {sha} --red-run-id {run_id} "
                    f"--green-sha {green_descendant['commit']} "
                    f"--green-run-id {green_descendant['run']['id']}"
                ),
            )
        unledgered_rows.append(row)
    unledgered_rows.sort(key=lambda r: r["run_id"])
    unledgered_missing = [
        r for r in unledgered_rows if r["state"] == "expired_unledgered_observation_missing"
    ]

    # A ledger refresh can bring in a run whose only disclosure so far was a typed claim. At
    # that point the claim is no longer "outside the ledger", while no hand-written temporary
    # row may have been possible before the refresh. Keep the exact run visible here instead of
    # letting it become only a coverage failure. The row is still not evidence.
    justified_run_ids = {row.get("run_id") for row in justifications.get("justifications", [])}
    unjustified_rows: list[dict[str, Any]] = []
    for run in sorted(ledger["runs"], key=lambda r: (r["created_at"], r["id"])):
        run_id = run["id"]
        sha = run["head_sha"]
        if (
            sha not in merged
            or run["conclusion"] in ("success", None)
            or run_id in observed_runs
            or run_id in justified_run_ids
        ):
            continue
        green_descendant = next(
            (
                obs
                for obs in observations
                if obs["green_on_every_matrix_interpreter"]
                and _strictly_reaches(sha, obs["commit"], merged_into)
            ),
            None,
        )
        row = {
            "run_id": run_id,
            "head_sha": sha,
            "conclusion": run["conclusion"],
        }
        if green_descendant is None:
            row.update(
                state="unjustified_waiting_for_a_green_observed_descendant",
                action=(
                    "the ledger row is neither observed nor justified; do not exact-fetch it "
                    "before the green descendant that can answer it"
                ),
                fetch_command=None,
            )
        else:
            row.update(
                state="unjustified_observation_missing",
                action=(
                    "pair-fetch exactly this run with its green descendant or cover it by a "
                    "permanent kind whose condition holds; the ledger row itself is not evidence"
                ),
                fetch_command=(
                    "python scripts/ci_receipt.py pair-fetch "
                    f"--red-sha {sha} --red-run-id {run_id} "
                    f"--green-sha {green_descendant['commit']} "
                    f"--green-run-id {green_descendant['run']['id']}"
                ),
            )
        unjustified_rows.append(row)
    return {
        "temporary_rows": rows,
        "n_temporary_rows": len(rows),
        "n_expired_and_observation_missing": len(missing),
        "claimed_outside_ledger_rows": unledgered_rows,
        "n_claimed_outside_ledger_rows": len(unledgered_rows),
        "n_expired_unledgered_observation_missing": len(unledgered_missing),
        "unjustified_ledger_rows": unjustified_rows,
        "n_unjustified_ledger_rows": len(unjustified_rows),
        "ledger_refetch_guidance": (
            "For one red run answered by one green descendant, pair-fetch reads the exact red "
            "run, the exact green run and only then the ledger before writing either evidence "
            "directory or runs_ledger.json. If red-run evidence is restored from an earlier "
            "commit rather than fetched again, the green descendant's exact run still has to be "
            "fetched so the ledger is refreshed after every converted run has ended. Never edit "
            "the ledger by hand, and never treat the refreshed ledger as a log."
        ),
        "self_observation_guard": (
            "The evidence is committed by a descendant of the commit it names. Do not amend or "
            "rewrite history so that a commit appears to hold its own observation; "
            "ci_receipt.py head-status refuses that impossible state."
        ),
    }


def _source_rows(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """The rows conversion has to account for, deduplicated by exact run id."""
    rows: dict[int, dict[str, Any]] = {}
    for source, key in (
        ("temporary", "temporary_rows"),
        ("claimed_outside_ledger", "claimed_outside_ledger_rows"),
        ("unjustified_ledger", "unjustified_ledger_rows"),
    ):
        for row in plan.get(key, []):
            run_id = row.get("run_id")
            if type(run_id) is int and run_id not in rows:
                rows[run_id] = {**row, "source": source}
    return [rows[run_id] for run_id in sorted(rows)]


def conversion_candidates(
    ledger: dict[str, Any],
    receipt: dict[str, Any],
    justifications: dict[str, Any],
    merged: set[str],
    merged_into: Any,
    claims: dict[str, Any] | None,
    green_sha: str,
    green_run_id: int,
) -> dict[str, Any]:
    """The controlled conversion rows for one completed-green candidate, offline.

    The candidate is only a candidate here: this function performs no hosted inspection and
    calls nothing green. It names the exact fetch command that becomes lawful only after the
    green content commit was locally validated, pushed, and its exact hosted run completed
    successfully. It never treats that run as evidence of itself.
    """
    plan = conversion_plan(ledger, receipt, justifications, merged, merged_into, claims)
    observations = run_observations(receipt)
    observed_runs = {o["run"]["id"] for o in observations}
    listed = {r["id"]: r for r in ledger["runs"]}
    green_ancestors = merged_into(green_sha)
    rows: list[dict[str, Any]] = []
    fetch_rows: list[dict[str, Any]] = []
    for row in _source_rows(plan):
        run_id = row["run_id"]
        sha = row.get("head_sha")
        conclusion = row.get("conclusion")
        out = {
            "run_id": run_id,
            "head_sha": sha,
            "conclusion": conclusion,
            "source": row["source"],
        }
        ledger_run = listed.get(run_id)
        if run_id in observed_runs:
            out.update(
                state="exact_observation_present",
                conversion_action="remove the temporary row, if one exists; the exact evidence stays",
            )
        elif sha == green_sha:
            out.update(
                state="refused_self_evidence",
                conversion_action="a commit cannot be its own green descendant; choose nothing and fetch nothing",
            )
        elif sha not in green_ancestors:
            out.update(
                state="not_answered_by_this_green_descendant",
                conversion_action="leave the row untouched for this candidate",
            )
        elif (
            ledger_run is not None
            and _kind_holds(
                "cancelled_before_any_job_failed",
                ledger_run,
                ledger["runs"],
                receipt["observations"],
                merged_into,
                claims,
            )
            is None
        ):
            out.update(
                state="permanent_cancellation_kind_available",
                conversion_action="replace the temporary kind with cancelled_before_any_job_failed after the green observation is recorded",
            )
        else:
            out.update(
                state="exact_fetch_required",
                conversion_action="fetch exactly this run with the exact green run after that green run completed successfully",
            )
            fetch_rows.append({"sha": sha, "run_id": run_id})
        rows.append(out)
    fetch_rows.sort(key=lambda row: row["run_id"])
    by_sha: dict[str, list[int]] = {}
    for row in fetch_rows:
        by_sha.setdefault(row["sha"], []).append(row["run_id"])
    same_commit_groups = [
        {"head_sha": sha, "run_ids": sorted(ids)}
        for sha, ids in sorted(by_sha.items())
        if len(ids) > 1
    ]
    # A successful run named only by a prose claim is not red debt, so it is not one of the
    # rows above. It still has to become exact evidence in the same recording commit when it
    # is an ancestor of the answering green commit: otherwise the conversion would preserve
    # red history exactly while leaving the green candidate that answered part of it as a
    # typed sentence. The answering run itself is excluded; it is fetched as `--green-sha`.
    ancestor_green_rows: list[dict[str, Any]] = []
    ancestor_fetch_rows: list[dict[str, Any]] = []
    seen_green_claims: set[int] = set()
    for claim in (claims or {}).get("claims", []):
        run_id = claim.get("run_id")
        sha = claim.get("head_sha")
        if (
            type(run_id) is not int
            or run_id in seen_green_claims
            or claim.get("claimed_conclusion") != "success"
            or sha not in merged
        ):
            continue
        seen_green_claims.add(run_id)
        row_out: dict[str, Any] = {
            "run_id": run_id,
            "head_sha": sha,
            "claimed_in": claim.get("claimed_in"),
        }
        if run_id in observed_runs:
            row_out.update(
                state="exact_observation_present",
                conversion_action="no fetch; the exact green evidence stays",
            )
        elif sha == green_sha or run_id == green_run_id:
            row_out.update(
                state="answering_green_candidate",
                conversion_action="fetch as the answering green run, never as ancestor evidence",
            )
        elif sha not in green_ancestors:
            row_out.update(
                state="not_an_ancestor_of_this_green_descendant",
                conversion_action="leave the typed claim untouched for this candidate",
            )
        else:
            row_out.update(
                state="exact_green_evidence_required",
                conversion_action=(
                    "fetch exactly this successful ancestor run as green evidence in the same "
                    "recording commit; the typed claim is never evidence"
                ),
            )
            ancestor_fetch_rows.append({"sha": sha, "run_id": run_id})
        ancestor_green_rows.append(row_out)
    ancestor_green_rows.sort(key=lambda row: row["run_id"])
    ancestor_fetch_rows.sort(key=lambda row: row["run_id"])
    command = None
    if fetch_rows:
        command = (
            "python scripts/ci_receipt.py conversion-fetch "
            + " ".join(f"--red {row['sha']}:{row['run_id']}" for row in fetch_rows)
            + (
                ""
                if not ancestor_fetch_rows
                else " "
                + " ".join(
                    f"--green-evidence {row['sha']}:{row['run_id']}" for row in ancestor_fetch_rows
                )
            )
            + f" --green-sha {green_sha} --green-run-id {green_run_id}"
        )
    return {
        "schema": "contabench.ci_conversion_candidates.v1",
        "what": (
            "Offline conversion rows for exact red/cancelled runs answered by one exact green "
            "descendant. It fetches nothing, writes nothing and is not evidence or validation."
        ),
        "green_candidate": {
            "sha": green_sha,
            "run_id": green_run_id,
            "required_before_fetch": [
                "the content commit has a faithful local validation receipt",
                "the exact hosted run id is completed with conclusion success",
                "HEAD is exactly the green commit and the worktree is clean",
            ],
            "self_evidence": "impossible: only a descendant recording commit can contain the observation",
        },
        "rows": rows,
        "fetch_rows": fetch_rows,
        "n_rows": len(rows),
        "n_exact_fetch_required": len(fetch_rows),
        "n_permanent_cancellation_kind_available": sum(
            row["state"] == "permanent_cancellation_kind_available" for row in rows
        ),
        "n_already_exact": sum(row["state"] == "exact_observation_present" for row in rows),
        "ancestor_green_rows": ancestor_green_rows,
        "n_ancestor_green_rows": len(ancestor_green_rows),
        "n_ancestor_green_exact_fetch_required": len(ancestor_fetch_rows),
        "same_commit_groups": same_commit_groups,
        "fetch_command": command,
        "after_fetch_command": "python scripts/ci_merged_runs.py conversion-rewrite --write",
        "preservation_rule": (
            "No prose claim is removed. A cancelled job remains cancelled, a failed job remains "
            "failed, a successful ancestor run remains green evidence rather than red debt, and "
            "a same-commit earlier run is stored as supplementary exact evidence rather than "
            "being collapsed into the latest run."
        ),
    }


def rewrite_temporary_justifications(
    ledger: dict[str, Any],
    receipt: dict[str, Any],
    justifications: dict[str, Any],
    merged_into: Any,
    claims: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Mechanically convert only temporary rows whose exact/permanent condition now holds.

    The writer never invents a row and never touches a prose claim. An expired row that still
    lacks exact evidence is a refusal, not a row to delete.
    """
    observations = run_observations(receipt)
    observed_runs = {o["run"]["id"] for o in observations}
    listed = {r["id"]: r for r in ledger["runs"]}
    out_rows: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    problems: list[str] = []
    changed = False
    for row in justifications.get("justifications", []):
        if row.get("kind") != "disclosed_until_first_green_descendant":
            out_rows.append(row)
            continue
        run_id = row.get("run_id")
        run = listed.get(run_id)
        if run_id in observed_runs:
            actions.append(
                {"run_id": run_id, "action": "remove_temporary_row_exact_observation_present"}
            )
            changed = True
            continue
        if (
            run is not None
            and _kind_holds(
                "cancelled_before_any_job_failed",
                run,
                ledger["runs"],
                receipt["observations"],
                merged_into,
                claims,
            )
            is None
        ):
            replacement = dict(row)
            replacement["kind"] = "cancelled_before_any_job_failed"
            out_rows.append(replacement)
            actions.append(
                {"run_id": run_id, "action": "replace_with_cancelled_before_any_job_failed"}
            )
            changed = True
            continue
        out_rows.append(row)
        if run is not None:
            green_descendant = next(
                (
                    obs
                    for obs in observations
                    if obs["green_on_every_matrix_interpreter"]
                    and _strictly_reaches(run["head_sha"], obs["commit"], merged_into)
                ),
                None,
            )
            if green_descendant is not None:
                problems.append(
                    f"run {run_id} is expired temporary debt but is neither exact evidence nor "
                    "covered by the permanent cancellation kind"
                )
    rewritten = {**justifications, "justifications": out_rows}
    return {
        "schema": "contabench.ci_conversion_rewrite.v1",
        "what": (
            "Controlled rewrite of temporary CI justification rows after exact conversion. "
            "Rows are removed only when the same run id is exact evidence; cancellation rows "
            "change kind only when the permanent checked condition holds."
        ),
        "actions": actions,
        "n_rows_before": len(justifications.get("justifications", [])),
        "n_rows_after": len(out_rows),
        "changed": changed,
        "problems": problems,
        "rewritten": rewritten,
        "prose_claims_preserved": True,
    }


def conversion_rewrite(root: Path, *, write: bool = False) -> dict[str, Any]:
    """Read the committed conversion state and rewrite temporary rows if controlled."""
    cache: dict[str, set[str]] = {}

    def merged_into(sha: str) -> set[str]:
        if sha not in cache:
            cache[sha] = ancestors(root, sha)
        return cache[sha]

    result = rewrite_temporary_justifications(
        _load(root, LEDGER),
        _load(root, RECEIPT),
        _load(root, JUSTIFICATIONS),
        merged_into,
        _load(root, PROSE_CLAIMS),
    )
    if write and result["changed"] and not result["problems"]:
        (root / JUSTIFICATIONS).write_text(
            json.dumps(result.pop("rewritten"), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        result["written"] = True
    else:
        result.pop("rewritten")
        result["written"] = False
    return result


def resolve_commit(root: Path, rev: str) -> str:
    done = subprocess.run(
        ["git", "rev-parse", "--verify", f"{rev}^{{commit}}"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise CoverageError(f"git rev-parse {rev}: {done.stderr.strip()}")
    return done.stdout.strip()


def read(root: Path, rev: str = "HEAD") -> dict[str, Any]:
    cache: dict[str, set[str]] = {}

    def merged_into(sha: str) -> set[str]:
        if sha not in cache:
            cache[sha] = ancestors(root, sha)
        return cache[sha]

    try:
        decisions = decision_ids((root / DECISIONS).read_text(encoding="utf-8"))
    except OSError as exc:
        raise CoverageError(f"{DECISIONS}: {exc}") from exc
    ledger = _load(root, LEDGER)
    receipt = _load(root, RECEIPT)
    given = _load(root, JUSTIFICATIONS)
    claims = _load(root, PROSE_CLAIMS)
    ancestors_of_rev = merged_into(rev)
    result = coverage(
        ledger,
        receipt,
        given,
        ancestors_of_rev,
        merged_into,
        decisions,
        claims,
    )
    result["conversion_plan"] = conversion_plan(
        ledger, receipt, given, ancestors_of_rev, merged_into, claims
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("report", "check", "conversion-plan"):
        p = sub.add_parser(name)
        p.add_argument("--rev", default="HEAD")
    candidates = sub.add_parser(
        "conversion-candidates",
        help="offline exact conversion rows for one completed-green candidate; writes nothing",
    )
    candidates.add_argument("--rev", default="HEAD")
    candidates.add_argument("--green-sha", required=True)
    candidates.add_argument("--green-run-id", type=int, required=True)
    rewrite = sub.add_parser(
        "conversion-rewrite",
        help="remove/convert only temporary rows whose exact or permanent condition holds",
    )
    rewrite.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "conversion-rewrite":
            result = conversion_rewrite(ROOT, write=args.write)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 1 if result["problems"] else 0
        result = read(ROOT, args.rev)
        if args.command == "conversion-candidates":
            green_sha = resolve_commit(ROOT, args.green_sha)
            cache: dict[str, set[str]] = {}

            def merged_into(sha: str) -> set[str]:
                if sha not in cache:
                    cache[sha] = ancestors(ROOT, sha)
                return cache[sha]

            result = conversion_candidates(
                _load(ROOT, LEDGER),
                _load(ROOT, RECEIPT),
                _load(ROOT, JUSTIFICATIONS),
                merged_into(args.rev),
                merged_into,
                _load(ROOT, PROSE_CLAIMS),
                green_sha,
                args.green_run_id,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
    except CoverageError as exc:
        print(f"ci-merged-runs: {exc}", file=sys.stderr)
        return 2
    if args.command == "report":
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    if args.command == "conversion-plan":
        print(json.dumps(result["conversion_plan"], indent=2, ensure_ascii=False))
        return 0
    counts = result["counts"]
    print(
        f"ci-merged-runs: {len(result['rows'])} runs in the history of {args.rev} did not "
        f"conclude success: {counts['observed']} observed, {counts['justified']} justified, "
        f"{counts['neither']} neither; the ledger was fetched at {result['ledger_fetched_at']} "
        "and a run created after it is not seen"
    )
    outside = result["claimed_outside_ledger"]
    if outside:
        print(
            f"ci-merged-runs: {len(outside)} runs of merged commits are claimed in prose not to "
            "have passed and are not in the ledger; they are claims, not rows, and fail nothing "
            "here (D162): "
            + ", ".join(
                f"{c['run_id']} {c['head_sha'][:7]} {c['claimed_conclusion']}" for c in outside
            )
        )
    for problem in result["problems"]:
        print(f"ci-merged-runs: {problem}", file=sys.stderr)
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
