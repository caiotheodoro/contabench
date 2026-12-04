"""The run ledger is not older than the history it is read against (DECISIONS.md D161).

D143 made every run of a merged commit that did not pass an observation or a checked reason,
and wave 7 merged red lane runs made after the ledger's last fetch: the rule passed on a stale
ledger. Here the ledger must be fetched no earlier than the last merge commit of the history of
`HEAD`, and list no run of a merged commit that had not concluded, so that a lane run made
before a merge is in the ledger the rule reads. The wave-7 commits the verifier named are held
by name, and a ledger cut back to the old fetch is shown to fail.

No test here builds an item of `test_frozen`, calls a model, reads a key or uses the network.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from history import missing_history

ROOT = Path(__file__).resolve().parents[1]
LEDGER = "data/manifests/ci_evidence/runs_ledger.json"
RECEIPT = "data/manifests/ci_receipt.json"
GREEN_HEAD = "756faac4811a7f50c4f8a530f607fba6e2d7526e"
# Lane commits merged in wave 7 whose hosted run concluded `failure`, or `cancelled` for
# `345f9a9`, named by the wave-7 verifier (W7-1), and the two red pushed heads (D157, D158).
RED_IN_WAVE7_HISTORY = {
    "ffcdbbc0bedc75e124210564e4c07d24f2fd4e88",
    "58d79dd2380614c523de617b447247a90eb0f15e",
    "48e45c7d7a2c64d14de464c60627530a8098e0e3",
    "8d933c6924f26678be13d4ed8bfb89166f957a89",
    "c8cab1763af17bfad079631e37db2e6e1cee6f3d",
    "c1d64faece86800c09298cf85c1a493d4ce79fdb",
    "345f9a90582bd33462b420668fb6c1b564ab1c1f",
    "8a4259b2f7c832a9d4cd818dbd1fc31defa83c18",
    "07abffb05f4445c0184d53c495fb2fc2ed32fb90",
}
CANCELLED_ON_ANOTHER_BRANCH = 47183427616  # of 5986e38, D144


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"_{name}", ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ci = _load("ci_receipt")
mr = _load("ci_merged_runs")


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


def _json(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def _needs_history(*shas: str) -> None:
    if not (ROOT / ".git").exists():
        pytest.skip("no git history in this copy")
    if _git("rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        missing_history("this clone is shallow")
    for sha in shas:
        if _git("cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            missing_history(f"{sha[:7]} is not in this clone")


def _instant(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)


def stale_against(ledger: dict, merges: dict[str, datetime], merged: set[str]) -> list[str]:
    """Why `ledger` is too old for a history with these merge commits and commits."""
    fetched = _instant(ledger["fetched_at"])
    out = [
        f"merge {sha[:12]} was committed at {when.isoformat()}, after the ledger's fetch"
        for sha, when in sorted(merges.items())
        if when > fetched
    ]
    out += [
        f"run {r['id']} of merged commit {r['head_sha'][:12]} had not concluded at the fetch"
        for r in ledger["runs"]
        if r["head_sha"] in merged and r["conclusion"] is None
    ]
    return out


def _merges_of_head() -> dict[str, datetime]:
    lines = _git("log", "--merges", "--format=%H %cI", "HEAD").stdout.split("\n")
    return {
        sha: datetime.fromisoformat(when).astimezone(UTC)
        for sha, when in (ln.split(" ", 1) for ln in lines if ln)
    }


def test_the_ledger_was_fetched_after_every_merge_of_the_history_of_head() -> None:
    _needs_history()
    merged = set(_git("rev-list", "HEAD").stdout.split())
    problems = stale_against(_json(LEDGER), _merges_of_head(), merged)
    assert problems == [], (
        "fetch the ledger again after the merges (make ci-receipt-fetch without --no-ledger), "
        f"then record or justify what it brings in: {problems}"
    )


def test_the_ledger_of_d143_would_fail_on_this_history() -> None:
    """The ledger the wave-7 integration carried, fetched before the wave-7 lane runs."""
    _needs_history(GREEN_HEAD)
    old = json.loads(_git("show", f"{GREEN_HEAD}:{LEDGER}").stdout)
    merges = {
        sha: when
        for sha, when in _merges_of_head().items()
        if _git("merge-base", "--is-ancestor", sha, GREEN_HEAD).returncode == 0
    }
    assert stale_against(old, merges, set())


def test_a_merge_after_the_fetch_or_a_run_not_concluded_is_stale() -> None:
    ledger = {
        "fetched_at": "2026-01-02T00:00:00Z",
        "runs": [{"id": 1, "head_sha": "a", "conclusion": "success"}],
    }
    early = {"m": _instant("2026-01-01T00:00:00Z")}
    assert stale_against(ledger, early, {"a"}) == []
    assert stale_against(ledger, {"m": _instant("2026-01-03T00:00:00Z")}, {"a"})
    ledger["runs"].append({"id": 2, "head_sha": "a", "conclusion": None})
    assert stale_against(ledger, early, {"a"})
    assert stale_against(ledger, early, set()) == []


def test_the_red_runs_of_wave_7_are_observations_answered_by_a_green_descendant() -> None:
    _needs_history(GREEN_HEAD, *RED_IN_WAVE7_HISTORY)
    receipt = _json(RECEIPT)
    observed = {o["commit"]: o for o in receipt["observations"]}
    assert observed[GREEN_HEAD]["green_on_every_matrix_interpreter"] is True
    for sha in sorted(RED_IN_WAVE7_HISTORY):
        assert sha in observed, f"{sha[:7]} did not pass hosted CI and is not an observation"
        assert observed[sha]["green_on_every_matrix_interpreter"] is False
        assert _git("merge-base", "--is-ancestor", sha, GREEN_HEAD).returncode == 0
    assert ci.unanswered_not_green(ROOT, receipt) == []


def test_the_cancelled_run_on_another_branch_is_justified_and_named_beside_the_verdict() -> None:
    receipt = _json(RECEIPT)
    (obs,) = [
        o
        for o in receipt["observations"]
        if any(
            r["run_id"] == CANCELLED_ON_ANOTHER_BRANCH
            for r in o["ledger_row"].get("other_listed_runs_of_this_commit", [])
        )
    ]
    assert obs["ledger_row"]["is_the_latest_listed_run_of_this_commit"] is False
    (other,) = obs["ledger_row"]["other_listed_runs_of_this_commit"]
    assert other["concluded_nothing_on_another_branch"] is True
    assert "on another branch" in ci.verdict_cell(obs)
    rows = _json(mr.JUSTIFICATIONS)["justifications"]
    (row,) = [r for r in rows if r["run_id"] == CANCELLED_ON_ANOTHER_BRANCH]
    assert row["kind"] == "cancelled_before_any_job_failed" and "D161" in row["stated_in"]


def _run(run_id, branch, conclusion, created, jobs):
    return {
        "id": run_id,
        "head_sha": "x",
        "head_branch": branch,
        "conclusion": conclusion,
        "created_at": created,
        "jobs": [{"name": n, "conclusion": c, "failed_tests": t} for n, c, t in jobs],
    }


@pytest.mark.parametrize(
    ("later", "superseded", "displaces"),
    [
        (_run(2, "other", "cancelled", "2", [("j", "cancelled", [])]), True, False),
        (_run(2, "main", "cancelled", "2", [("j", "cancelled", [])]), True, True),
        (_run(2, "other", "cancelled", "2", [("j", "failure", ["t"])]), True, True),
        (_run(2, "other", "cancelled", "2", [("j", "cancelled", ["t"])]), True, True),
        (_run(2, "other", "failure", "2", [("j", "failure", [])]), True, True),
        (_run(2, "other", "success", "2", [("j", "success", [])]), True, True),
        (_run(2, "other", "cancelled", "2", [("j", "cancelled", [])]), False, True),
        (_run(2, "other", "cancelled", "2", []), True, True),
    ],
    ids=[
        "cancelled_on_another_branch",
        "cancelled_on_the_same_branch",
        "a_job_failed",
        "a_cancelled_job_names_a_failed_test",
        "failed",
        "passed",
        "not_superseded",
        "no_job",
    ],
)
def test_only_a_run_that_concluded_nothing_on_another_branch_leaves_the_observed_run_standing(
    later, superseded, displaces
) -> None:
    observed = _run(1, "main", "success", "1", [("j", "success", [])])
    runs = [observed, later]
    if superseded:
        # The push that superseded it, of another commit.
        runs.append(
            {
                **_run(3, later["head_branch"], "success", "3", [("j", "success", [])]),
                "head_sha": "y",
            }
        )
    obs = {
        "commit": "x",
        "run": {"id": 1, "created_at": "1", "updated_at": None},
        "jobs": [{"name": "j", "conclusion": "success"}],
    }
    row = ci.ledger_row_of(obs, runs)
    assert row["is_the_latest_listed_run_of_this_commit"] is False
    checks = ci.ledger_checks({"runs": runs, "fetched_at": None}, [{**obs, "ledger_row": row}])
    name = "every_observed_run_is_the_latest_listed_run_of_its_commit_that_concluded_something"
    assert checks[name] is (not displaces)
