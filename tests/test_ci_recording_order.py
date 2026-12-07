"""Order of the steps that record a hosted run (DECISIONS.md D122).

`tests/test_ci_chronology.py` holds what a receipt says about order once it exists. This file
is about how one comes to exist: what `fetch` asks for and in which order, which of several
runs of a commit it stores, what it leaves behind when a request fails, and whether the state
of a head depends on the order in which runs were recorded. The API is replaced by a table of
responses; no test here reaches the network, calls a model or builds a split.

The tests of this history read git and the receipts committed at earlier commits. None fixes
which observation is the latest (D092).
"""

from __future__ import annotations

import itertools
import json
import subprocess
from datetime import datetime
from pathlib import Path

import pytest
import test_ci_chronology as chrono
import test_ci_receipt as base

ROOT = base.ROOT
ci = base.ci
RECEIPT = base.RECEIPT
OBSERVATIONS = base.OBSERVATIONS

_git = base._git
_commit = base._commit
_obs = chrono._obs

MAKEFILE = "validate:\n\t$(MAKE) lint\n\t$(MAKE) test\n"
WORKFLOW = 'jobs:\n  validate:\n    strategy:\n      matrix:\n        python: ["3.12", "3.15"]\n'


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    return path


# ---------------------------------------------------------------------------------------------
# `fetch`, with the API replaced by a table
# ---------------------------------------------------------------------------------------------


def _run(run_id: int, sha: str, created: str, *, conclusion: str = "success", **more) -> dict:
    return {
        "id": run_id,
        "name": "validate",
        "head_branch": "main",
        "head_sha": sha,
        "path": ci.WORKFLOW_PATH,
        "run_number": run_id,
        "run_attempt": 1,
        "event": "push",
        "status": "completed",
        "conclusion": conclusion,
        "workflow_id": 1,
        "check_suite_id": 1,
        "created_at": created,
        "run_started_at": created,
        "updated_at": created,
        "html_url": f"https://example.invalid/runs/{run_id}",
        "head_commit": {"id": sha, "tree_id": "t", "timestamp": created},
        "repository": {"full_name": ci.REPOSITORY},
        "head_repository": {"full_name": ci.REPOSITORY},
        "pull_requests": [],
        "actor": {"login": "someone"},
        **more,
    }


def _job(job_id: int, run: dict, attempt: int = 1, conclusion: str = "success") -> dict:
    return {
        "id": job_id,
        "run_id": run["id"],
        "name": f"validate ({job_id})",
        "run_attempt": attempt,
        "status": "completed",
        "conclusion": conclusion,
        "steps": [],
    }


class Api:
    """What the API would answer, and every path asked of it, in order."""

    def __init__(self, runs: list[dict], jobs: dict[int, list[dict]]) -> None:
        self.runs = runs
        self.jobs = jobs
        self.asked: list[str] = []
        self.fail_on: str | None = None
        # Runs that exist only from the moment the ledger is listed: created mid-fetch.
        self.appear_at_ledger: list[dict] = []

    def __call__(self, path: str) -> bytes:
        self.asked.append(path)
        if self.fail_on is not None and self.fail_on in path:
            raise ci.EvidenceError(f"gh api {path}: planted failure")
        prefix = f"repos/{ci.REPOSITORY}/actions/"
        assert path.startswith(prefix), path
        rest = path[len(prefix) :]
        if rest.startswith("runs?head_sha="):
            sha = rest.split("=", 1)[1].split("&")[0]
            found = [r for r in self.runs if r["head_sha"] == sha]
            return json.dumps({"total_count": len(found), "workflow_runs": found}).encode()
        if rest.startswith("runs?per_page="):
            self.runs = [*self.runs, *self.appear_at_ledger]
            self.appear_at_ledger = []
            return json.dumps({"total_count": len(self.runs), "workflow_runs": self.runs}).encode()
        if rest.startswith("runs/") and "/jobs?" in rest:
            run_id = int(rest.split("/")[1])
            jobs = self.jobs.get(run_id, [])
            if "filter=latest" in rest:
                last = max((j["run_attempt"] for j in jobs), default=1)
                jobs = [j for j in jobs if j["run_attempt"] == last]
            return json.dumps({"jobs": jobs}).encode()
        if rest.startswith("runs/"):
            (run,) = [r for r in self.runs if r["id"] == int(rest.split("/")[1])]
            return json.dumps(run).encode()
        if rest.startswith("jobs/") and rest.endswith("/logs"):
            return f"log of job {rest.split('/')[1]}\n".encode()
        raise AssertionError(f"unexpected request {path}")


def _tree_files(repo: Path) -> dict[str, bytes]:
    return {
        p.relative_to(repo).as_posix(): p.read_bytes()
        for p in sorted(repo.rglob("*"))
        if p.is_file() and ".git" not in p.relative_to(repo).parts
    }


def _pushed(repo: Path) -> str:
    """A commit with a `validate` target and a workflow, and a ledger from an earlier fetch."""
    return _commit(
        repo,
        {
            "Makefile": MAKEFILE,
            ci.WORKFLOW_PATH: WORKFLOW,
            "data/integration/push_gate.json": json.dumps({"required_command": "make validate"}),
            ci.LEDGER: ci.dump({"fetched_at": "2026-01-01T00:00:00Z", "runs": []}),
            ci.PROSE_CLAIMS: ci.dump({"claims": []}),
        },
        "content",
    )


def _write_green_validate_receipt(repo: Path, sha: str, *, rc: int = 0) -> Path:
    """A faithful-shaped local receipt outside the worktree, as `make validate-receipt` writes."""
    tree = _git(repo, "rev-parse", f"{sha}^{{tree}}").strip()
    common = _git(repo, "rev-parse", "--git-common-dir").strip()
    directory = (repo / common).resolve() / "contabench" / "validate_receipts"
    directory.mkdir(parents=True, exist_ok=True)
    receipt = {
        "schema": "contabench.validate_receipt.v1",
        "commit": sha,
        "tree": tree,
        "command": "make validate",
        "rc": rc,
        "clean_before": True,
        "clean_after": True,
    }
    path = directory / f"{sha}.json"
    path.write_text(json.dumps(receipt), encoding="utf-8")
    return path


def _stored_run(repo: Path, sha: str) -> dict:
    return json.loads((repo / ci.EVIDENCE / sha / "run.json").read_text(encoding="utf-8"))


def test_fetch_stores_the_run_its_jobs_their_logs_and_the_ledger(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sha = _pushed(repo)
    run = _run(7, sha, "2026-01-02T00:00:00Z")
    api = Api([run], {7: [_job(71, run), _job(72, run)]})
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    ci.fetch(repo, sha)
    after = _tree_files(repo)
    folder = f"{ci.EVIDENCE}/{sha}"
    assert sorted(set(after) - set(before)) == [
        f"{folder}/job_71.log",
        f"{folder}/job_72.log",
        f"{folder}/jobs.json",
        f"{folder}/run.json",
        f"{folder}/tree.json",
    ]
    assert [rel for rel in before if before[rel] != after[rel]] == [ci.LEDGER]
    stored = _stored_run(repo, sha)
    assert stored["id"] == 7 and stored["head_sha"] == sha
    # No account is kept, and the run record is not the raw response.
    assert "actor" not in stored and "someone" not in json.dumps(stored)
    tree = json.loads((repo / folder / "tree.json").read_text(encoding="utf-8"))
    assert tree["sha"] == sha
    assert tree["validate_targets"] == ["lint", "test"]
    assert tree["matrix_python"] == ["3.12", "3.15"]
    ledger = json.loads((repo / ci.LEDGER).read_text(encoding="utf-8"))
    assert [r["id"] for r in ledger["runs"]] == [7]
    # Everything a recording commit may change, and nothing else.
    assert all(ci.is_recording_path(rel) for rel in set(after) - set(before))
    # The ledger is the last thing read, after the run, its jobs and their logs.
    first_ledger_request = next(i for i, p in enumerate(api.asked) if "runs?per_page=" in p)
    assert all("/logs" not in p or i < first_ledger_request for i, p in enumerate(api.asked))


def _pair_repo(repo: Path) -> tuple[str, str]:
    """A red content commit and its locally validated repair, HEAD exactly on the repair."""
    red = _pushed(repo)
    green = _commit(repo, {"src/repair.py": "repair\n"}, "repair")
    _write_green_validate_receipt(repo, green)
    return red, green


def test_pair_fetch_reads_both_runs_their_logs_and_the_ledger_before_any_write(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red, green = _pair_repo(repo)
    red_run = _run(7, red, "2026-01-02T00:00:00Z", conclusion="failure")
    green_run = _run(9, green, "2026-01-03T00:00:00Z")
    api = Api(
        [red_run, green_run],
        {
            7: [_job(71, red_run, conclusion="failure")],
            9: [_job(91, green_run)],
        },
    )

    def no_write_yet(path: str) -> bytes:
        # Every API response is read while neither evidence directory exists. The first
        # filesystem write happens only after the last ledger response.
        assert not (repo / ci.EVIDENCE / red).exists()
        assert not (repo / ci.EVIDENCE / green).exists()
        return api(path)

    monkeypatch.setattr(ci, "_gh", no_write_yet)
    before = _tree_files(repo)
    result = ci.fetch_pair(repo, red, 7, green, green_run_id=9)
    after = _tree_files(repo)
    assert result["red"] == {
        "sha": red,
        "run_id": 7,
        "conclusion": "failure",
        "job_conclusions": {"validate (71)": "failure"},
        "logs_written": ["job_71.log"],
    }
    assert result["green"]["run_id"] == 9
    assert result["green"]["job_conclusions"] == {"validate (91)": "success"}
    assert result["writes_completed_after_every_network_read"] is True
    assert result["not_a_receipt_or_validation"] is True
    for sha, job_id in ((red, 71), (green, 91)):
        base = repo / ci.EVIDENCE / sha
        assert (base / "run.json").is_file()
        assert (base / "jobs.json").is_file()
        assert (base / "tree.json").is_file()
        assert (base / f"job_{job_id}.log").read_text() == f"log of job {job_id}\n"
    assert [rel for rel in before if before[rel] != after[rel]] == [ci.LEDGER]
    ledger = json.loads((repo / ci.LEDGER).read_text(encoding="utf-8"))
    assert [(r["id"], r["conclusion"]) for r in ledger["runs"]] == [
        (7, "failure"),
        (9, "success"),
    ]
    first_ledger_request = next(i for i, p in enumerate(api.asked) if "runs?per_page=" in p)
    assert all("/logs" not in p or i < first_ledger_request for i, p in enumerate(api.asked))


def test_pair_fetch_preserves_a_cancelled_job_beside_a_failed_one(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red, green = _pair_repo(repo)
    red_run = _run(7, red, "2026-01-02T00:00:00Z", conclusion="failure")
    green_run = _run(9, green, "2026-01-03T00:00:00Z")
    api = Api(
        [red_run, green_run],
        {
            7: [
                _job(71, red_run, conclusion="cancelled"),
                _job(72, red_run, conclusion="failure"),
            ],
            9: [_job(91, green_run)],
        },
    )
    monkeypatch.setattr(ci, "_gh", api)
    result = ci.fetch_pair(repo, red, 7, green, green_run_id=9)
    assert result["red"]["conclusion"] == "failure"
    assert result["red"]["job_conclusions"] == {
        "validate (71)": "cancelled",
        "validate (72)": "failure",
    }
    assert result["red"]["logs_written"] == ["job_71.log", "job_72.log"]


@pytest.mark.parametrize(
    "red_conclusion,green_conclusion,match",
    [
        ("success", "success", "not red debt"),
        ("failure", "failure", "answers no red run"),
    ],
)
def test_pair_fetch_refuses_a_pair_that_is_not_red_answered_by_green(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    red_conclusion: str,
    green_conclusion: str,
    match: str,
) -> None:
    red, green = _pair_repo(repo)
    red_run = _run(7, red, "2026-01-02T00:00:00Z", conclusion=red_conclusion)
    green_run = _run(9, green, "2026-01-03T00:00:00Z", conclusion=green_conclusion)
    api = Api(
        [red_run, green_run],
        {
            7: [_job(71, red_run, conclusion=red_conclusion)],
            9: [_job(91, green_run, conclusion=green_conclusion)],
        },
    )
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match=match):
        ci.fetch_pair(repo, red, 7, green, green_run_id=9)
    assert _tree_files(repo) == before


def test_pair_fetch_refuses_another_head_before_touching_the_network(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red, green = _pair_repo(repo)
    _commit(repo, {"src/later.py": "later\n"}, "unvalidated later content")
    api = Api([], {})
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="not the green commit"):
        ci.fetch_pair(repo, red, 7, green, green_run_id=9)
    assert api.asked == []
    assert _tree_files(repo) == before


def test_pair_fetch_refuses_a_green_head_without_a_green_local_receipt_before_the_network(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red = _pushed(repo)
    green = _commit(repo, {"src/repair.py": "repair\n"}, "repair")
    api = Api([], {})
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="no faithful green local validation receipt"):
        ci.fetch_pair(repo, red, 7, green, green_run_id=9)
    assert api.asked == []
    assert _tree_files(repo) == before


def test_pair_fetch_refuses_a_red_local_receipt_before_the_network(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red = _pushed(repo)
    green = _commit(repo, {"src/repair.py": "repair\n"}, "repair")
    _write_green_validate_receipt(repo, green, rc=2)
    api = Api([], {})
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="exit code 2"):
        ci.fetch_pair(repo, red, 7, green, green_run_id=9)
    assert api.asked == []
    assert _tree_files(repo) == before


def test_pair_rehearsal_and_plan_keep_exact_red_identity_cancellation_and_self_evidence_apart() -> (
    None
):
    rehearsal = ci.pair_rehearsal()
    assert rehearsal["all_held"], [row for row in rehearsal["scenarios"] if not row["held"]]
    assert {row["name"] for row in rehearsal["scenarios"]} == {
        "red_failure_plus_green_descendant_may_be_acquired",
        "red_cancellation_plus_green_descendant_may_be_acquired",
        "green_not_completed_waits",
        "red_success_is_not_red_debt",
        "green_failure_answers_nothing",
        "non_descendant_green_answers_nothing",
        "acquisition_at_another_head_would_hide_content",
        "green_without_local_validation_receipt_is_refused",
    }
    plan = ci.pair_recording_plan("a" * 40, 47641496560, "b" * 40, 99)
    assert plan["red"] == {"sha": "a" * 40, "run_id": 47641496560}
    assert plan["green"] == {"sha": "b" * 40, "run_id": 99}
    assert "--red-run-id 47641496560" in plan["acquisition_command"]
    assert "--green-run-id 99" in plan["acquisition_command"]
    assert any(
        "faithful local validate receipt with exit code 0" in row for row in plan["preflight"]
    )
    assert any(
        "no faithful green local validation receipt" in row
        for row in plan["refusals_before_any_write"]
    )
    assert "read last" in plan["network_before_write_order"][-2]
    assert plan["network_before_write_order"][-1].startswith("only then: write both evidence")
    assert "not rewritten as a failure" in plan["cancellation_rule"]
    assert "observed itself" in plan["self_evidence_rule"]


def _conversion_repo(repo: Path) -> tuple[str, str, str]:
    """Two red content commits and their locally validated repair, HEAD exactly on it."""
    red1 = _pushed(repo)
    red2 = _commit(repo, {"src/second.py": "second\n"}, "second red content")
    green = _commit(repo, {"src/repair.py": "repair\n"}, "repair")
    _write_green_validate_receipt(repo, green)
    return red1, red2, green


def test_conversion_fetch_reads_every_run_and_the_ledger_before_any_write(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red1, red2, green = _conversion_repo(repo)
    run7 = _run(7, red1, "2026-01-02T00:00:00Z", conclusion="failure")
    run8 = _run(8, red2, "2026-01-03T00:00:00Z", conclusion="cancelled")
    run9 = _run(9, green, "2026-01-04T00:00:00Z")
    api = Api(
        [run7, run8, run9],
        {
            7: [_job(71, run7, conclusion="failure")],
            8: [_job(81, run8, conclusion="cancelled")],
            9: [_job(91, run9)],
        },
    )

    def no_write_yet(path: str) -> bytes:
        for sha in (red1, red2, green):
            assert not (repo / ci.EVIDENCE / sha).exists()
        return api(path)

    monkeypatch.setattr(ci, "_gh", no_write_yet)
    result = ci.fetch_conversion(repo, [(red1, 7), (red2, 8)], green, green_run_id=9)
    assert [row["run_id"] for row in result["red"]] == [7, 8]
    assert [row["storage"] for row in result["red"]] == ["canonical", "canonical"]
    assert result["red"][1]["job_conclusions"] == {"validate (81)": "cancelled"}
    assert result["green"]["run_id"] == 9
    assert result["self_evidence"] is False
    for sha, job_id in ((red1, 71), (red2, 81), (green, 91)):
        assert (repo / ci.EVIDENCE / sha / f"job_{job_id}.log").is_file()
    ledger = json.loads((repo / ci.LEDGER).read_text(encoding="utf-8"))
    assert [r["id"] for r in ledger["runs"]] == [7, 8, 9]
    first_ledger_request = next(i for i, p in enumerate(api.asked) if "runs?per_page=" in p)
    assert all("/logs" not in p or i < first_ledger_request for i, p in enumerate(api.asked))


def test_conversion_fetch_stores_two_runs_of_one_commit_without_collapsing_either(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red = _pushed(repo)
    green = _commit(repo, {"src/repair.py": "repair\n"}, "repair")
    _write_green_validate_receipt(repo, green)
    earlier = _run(7, red, "2026-01-02T00:00:00Z", conclusion="failure")
    latest = _run(8, red, "2026-01-03T00:00:00Z", conclusion="failure")
    green_run = _run(9, green, "2026-01-04T00:00:00Z")
    api = Api(
        [earlier, latest, green_run],
        {
            7: [_job(71, earlier, conclusion="failure")],
            8: [_job(81, latest, conclusion="failure")],
            9: [_job(91, green_run)],
        },
    )
    monkeypatch.setattr(ci, "_gh", api)
    result = ci.fetch_conversion(repo, [(red, 7), (red, 8)], green, green_run_id=9)
    modes = {row["run_id"]: row["storage"] for row in result["red"]}
    assert modes == {7: "supplementary_same_commit", 8: "canonical"}
    base = repo / ci.EVIDENCE / red
    assert json.loads((base / "run.json").read_text())["id"] == 8
    assert json.loads((base / "runs" / "7" / "run.json").read_text())["id"] == 7
    assert (base / "runs" / "7" / "job_71.log").is_file()
    receipt = ci.build_receipt(repo)
    canonical = next(o for o in receipt["observations"] if o["commit"] == red)
    assert [o["run"]["id"] for o in canonical["other_observed_runs_of_this_commit"]] == [7]
    row = next(r for r in receipt["ledger"]["runs_not_success"] if r["run_id"] == 7)
    assert row["observed"] is True
    claim_state = receipt["coverage"]["observations"]
    assert claim_state["n"] == 3


def test_conversion_fetch_records_exact_ancestor_green_evidence_beside_red_debt(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The wave-12-shaped case: an older successful candidate is exact evidence, while the
    later answering green run remains the only run that answers the red debt."""
    red, ancestor_green, answering_green = _conversion_repo(repo)
    red_run = _run(7, red, "2026-01-02T00:00:00Z", conclusion="failure")
    ancestor_run = _run(8, ancestor_green, "2026-01-03T00:00:00Z")
    answering_run = _run(9, answering_green, "2026-01-04T00:00:00Z")
    api = Api(
        [red_run, ancestor_run, answering_run],
        {
            7: [_job(71, red_run, conclusion="failure")],
            8: [_job(81, ancestor_run)],
            9: [_job(91, answering_run)],
        },
    )
    monkeypatch.setattr(ci, "_gh", api)
    result = ci.fetch_conversion(
        repo,
        [(red, 7)],
        answering_green,
        green_run_id=9,
        green_evidence_specs=[(ancestor_green, 8)],
    )
    assert [row["run_id"] for row in result["red"]] == [7]
    assert result["ancestor_green_evidence"] == [
        {
            "sha": ancestor_green,
            "run_id": 8,
            "conclusion": "success",
            "storage": "canonical",
            "job_conclusions": {"validate (81)": "success"},
            "logs_written": ["job_81.log"],
        }
    ]
    assert result["green"]["run_id"] == 9
    assert result["schema"] == "contabench.ci_red_green_conversion_fetch.v2"
    for sha, job_id in ((red, 71), (ancestor_green, 81), (answering_green, 91)):
        assert (repo / ci.EVIDENCE / sha / f"job_{job_id}.log").is_file()
    first_red = next(i for i, path in enumerate(api.asked) if f"head_sha={red}" in path)
    first_ancestor = next(
        i for i, path in enumerate(api.asked) if f"head_sha={ancestor_green}" in path
    )
    first_answer = next(
        i for i, path in enumerate(api.asked) if f"head_sha={answering_green}" in path
    )
    first_ledger = next(i for i, path in enumerate(api.asked) if "runs?per_page=" in path)
    assert first_red < first_ancestor < first_answer < first_ledger


@pytest.mark.parametrize("conclusion", ["failure", "cancelled"])
def test_conversion_fetch_refuses_not_green_ancestor_evidence_and_writes_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch, conclusion: str
) -> None:
    red, ancestor_green, answering_green = _conversion_repo(repo)
    red_run = _run(7, red, "2026-01-02T00:00:00Z", conclusion="failure")
    not_green = _run(8, ancestor_green, "2026-01-03T00:00:00Z", conclusion=conclusion)
    answering_run = _run(9, answering_green, "2026-01-04T00:00:00Z")
    api = Api(
        [red_run, not_green, answering_run],
        {
            7: [_job(71, red_run, conclusion="failure")],
            8: [_job(81, not_green, conclusion=conclusion)],
            9: [_job(91, answering_run)],
        },
    )
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="ancestor green evidence run 8"):
        ci.fetch_conversion(
            repo,
            [(red, 7)],
            answering_green,
            green_run_id=9,
            green_evidence_specs=[(ancestor_green, 8)],
        )
    assert _tree_files(repo) == before


def test_conversion_fetch_refuses_a_repeated_answering_green_run_before_the_network(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red, ancestor_green, answering_green = _conversion_repo(repo)
    api = Api([], {})
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="repeated as ancestor evidence"):
        ci.fetch_conversion(
            repo,
            [(red, 7)],
            answering_green,
            green_run_id=9,
            green_evidence_specs=[(ancestor_green, 9)],
        )
    assert api.asked == []
    assert _tree_files(repo) == before


def test_conversion_fetch_refuses_an_earlier_same_commit_run_without_the_latest(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red = _pushed(repo)
    green = _commit(repo, {"src/repair.py": "repair\n"}, "repair")
    _write_green_validate_receipt(repo, green)
    earlier = _run(7, red, "2026-01-02T00:00:00Z", conclusion="failure")
    latest = _run(8, red, "2026-01-03T00:00:00Z", conclusion="failure")
    green_run = _run(9, green, "2026-01-04T00:00:00Z")
    api = Api(
        [earlier, latest, green_run],
        {
            7: [_job(71, earlier, conclusion="failure")],
            8: [_job(81, latest, conclusion="failure")],
            9: [_job(91, green_run)],
        },
    )
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="include it in the same conversion"):
        ci.fetch_conversion(repo, [(red, 7)], green, green_run_id=9)
    assert _tree_files(repo) == before


def test_conversion_fetch_requires_the_exact_green_run_before_touching_the_network(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red, _red2, green = _conversion_repo(repo)
    api = Api([], {})
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="exact completed green run id"):
        ci.fetch_conversion(repo, [(red, 7)], green)
    assert api.asked == []
    assert _tree_files(repo) == before


def test_conversion_fetch_refuses_red_self_evidence_before_touching_the_network(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _red1, _red2, green = _conversion_repo(repo)
    api = Api([], {})
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="self-evidence is impossible"):
        ci.fetch_conversion(repo, [(green, 7)], green, green_run_id=9)
    assert api.asked == []
    assert _tree_files(repo) == before


def test_conversion_fetch_refuses_a_green_head_without_a_green_local_receipt_before_the_network(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red = _pushed(repo)
    green = _commit(repo, {"src/repair.py": "repair\n"}, "repair")
    api = Api([], {})
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="no faithful green local validation receipt"):
        ci.fetch_conversion(repo, [(red, 7)], green, green_run_id=9)
    assert api.asked == []
    assert _tree_files(repo) == before


@pytest.mark.parametrize(
    "text",
    [
        "",
        "abc",
        "a" * 40,
        "a" * 40 + ":",
        "a" * 40 + ":0",
        "a" * 39 + ":7",
        "g" * 40 + ":7",
        "a" * 40 + ":7:8",
        "a" * 40 + ":-7",
    ],
)
def test_a_conversion_red_specification_is_strictly_shaped(text: str) -> None:
    with pytest.raises(ci.EvidenceError, match="red specification"):
        ci.parse_red_spec(text)
    assert ci.parse_red_spec("a" * 40 + ":7") == ("a" * 40, 7)


def test_conversion_rehearsal_and_plan_keep_batch_identity_and_self_evidence_apart() -> None:
    rehearsal = ci.conversion_rehearsal()
    assert rehearsal["all_held"], [row for row in rehearsal["scenarios"] if not row["held"]]
    assert {row["name"] for row in rehearsal["scenarios"]} == {
        "many_red_failures_plus_green_descendant_may_be_acquired",
        "same_commit_earlier_run_with_latest_may_be_supplementary",
        "same_commit_earlier_run_without_latest_is_refused",
        "green_not_completed_waits",
        "one_red_success_is_not_red_debt",
        "green_failure_answers_nothing",
        "non_descendant_green_answers_nothing",
        "acquisition_at_another_head_would_hide_content",
        "green_without_local_validation_receipt_is_refused",
    }
    specs = [("a" * 40, 47641496560), ("b" * 40, 47656872124)]
    plan = ci.conversion_recording_plan(specs, "c" * 40, 47666025729)
    assert plan["green"] == {"sha": "c" * 40, "run_id": 47666025729}
    assert "--red " + "a" * 40 + ":47641496560" in plan["acquisition_command"]
    assert "--red " + "b" * 40 + ":47656872124" in plan["acquisition_command"]
    assert "--green-run-id 47666025729" in plan["acquisition_command"]
    assert any(
        "faithful local validate receipt with exit code 0" in row for row in plan["preflight"]
    )
    assert any(
        "no faithful green local validation receipt" in row
        for row in plan["refusals_before_any_write"]
    )
    assert "runs/<run-id>/" in plan["same_commit_rule"]
    assert "observed itself" in plan["self_evidence_rule"]
    with_ancestor = ci.conversion_recording_plan(
        specs,
        "c" * 40,
        99,
        [("d" * 40, 47666025729)],
    )
    assert with_ancestor["ancestor_green_evidence"] == [{"sha": "d" * 40, "run_id": 47666025729}]
    assert "--green-evidence " + "d" * 40 + ":47666025729" in with_ancestor["acquisition_command"]
    assert "ancestor green evidence run" in with_ancestor["network_before_write_order"][1]


@pytest.mark.parametrize("status", ["in_progress", "queued"])
def test_a_run_that_has_not_ended_is_not_recorded_and_nothing_is_written(
    repo: Path, monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    sha = _pushed(repo)
    run = _run(7, sha, "2026-01-02T00:00:00Z", conclusion=None, status=status)  # type: ignore[arg-type]
    monkeypatch.setattr(ci, "_gh", Api([run], {7: [_job(71, run)]}))
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="not recorded yet"):
        ci.fetch(repo, sha)
    assert _tree_files(repo) == before


def test_a_commit_with_no_run_of_the_workflow_is_not_recorded(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sha = _pushed(repo)
    other = _run(7, sha, "2026-01-02T00:00:00Z", path=".github/workflows/other.yml")
    parent_run = _run(8, "0" * 40, "2026-01-02T00:00:00Z")
    monkeypatch.setattr(ci, "_gh", Api([other, parent_run], {}))
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="nothing to record"):
        ci.fetch(repo, sha)
    assert _tree_files(repo) == before


@pytest.mark.parametrize("listed_first", ["green", "red"])
def test_of_two_runs_of_a_commit_the_later_is_stored_whatever_it_concluded(
    repo: Path, monkeypatch: pytest.MonkeyPatch, listed_first: str
) -> None:
    """Green first and red after it: the red run is the one recorded. The order in which the
    API lists the two changes nothing."""
    sha = _pushed(repo)
    green = _run(7, sha, "2026-01-02T00:00:00Z")
    red = _run(9, sha, "2026-01-03T00:00:00Z", conclusion="failure")
    runs = [green, red] if listed_first == "green" else [red, green]
    api = Api(runs, {7: [_job(71, green)], 9: [_job(91, red, conclusion="failure")]})
    monkeypatch.setattr(ci, "_gh", api)
    ci.fetch(repo, sha)
    stored = _stored_run(repo, sha)
    assert stored["id"] == 9 and stored["conclusion"] == "failure"
    assert (repo / ci.EVIDENCE / sha / "job_91.log").is_file()
    assert not (repo / ci.EVIDENCE / sha / "job_71.log").exists()
    # The earlier green run stays a row of the ledger, where the receipt names it.
    ledger = json.loads((repo / ci.LEDGER).read_text(encoding="utf-8"))
    assert [(r["id"], r["conclusion"]) for r in ledger["runs"]] == [
        (7, "success"),
        (9, "failure"),
    ]


def test_red_first_and_green_after_it_stores_the_green_run_and_lists_the_red_one(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sha = _pushed(repo)
    red = _run(7, sha, "2026-01-02T00:00:00Z", conclusion="failure")
    green = _run(9, sha, "2026-01-03T00:00:00Z")
    api = Api([green, red], {7: [_job(71, red, conclusion="failure")], 9: [_job(91, green)]})
    monkeypatch.setattr(ci, "_gh", api)
    ci.fetch(repo, sha)
    assert _stored_run(repo, sha)["id"] == 9
    ledger = json.loads((repo / ci.LEDGER).read_text(encoding="utf-8"))
    assert (7, "failure") in [(r["id"], r["conclusion"]) for r in ledger["runs"]]


def test_the_logs_stored_are_of_the_attempt_the_run_record_names(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run made again: the job records of both attempts are kept as returned, and only the
    logs of the attempt the verdict will be read from are fetched."""
    sha = _pushed(repo)
    run = _run(7, sha, "2026-01-02T00:00:00Z", run_attempt=2)
    jobs = [_job(71, run, attempt=1, conclusion="failure"), _job(72, run, attempt=2)]
    api = Api([run], {7: jobs})
    monkeypatch.setattr(ci, "_gh", api)
    ci.fetch(repo, sha)
    folder = repo / ci.EVIDENCE / sha
    assert (folder / "job_72.log").is_file() and not (folder / "job_71.log").exists()
    kept = json.loads((folder / "jobs.json").read_text(encoding="utf-8"))["jobs"]
    assert sorted((j["id"], j["run_attempt"], j["conclusion"]) for j in kept) == [
        (71, 1, "failure"),
        (72, 2, "success"),
    ]
    assert any("jobs?filter=all" in p for p in api.asked)


@pytest.mark.parametrize(
    "failing", ["/jobs?filter=all", "/logs", "runs?per_page=", "filter=latest"]
)
def test_a_fetch_that_fails_part_way_writes_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    """Whichever request fails, the tree is as it was: no evidence beside an old ledger, and
    no new ledger beside a missing run."""
    sha = _pushed(repo)
    run = _run(7, sha, "2026-01-02T00:00:00Z")
    api = Api([run], {7: [_job(71, run)]})
    api.fail_on = failing
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="planted failure"):
        ci.fetch(repo, sha)
    assert _tree_files(repo) == before
    assert not (repo / ci.EVIDENCE / sha).exists()


def test_a_run_made_while_the_fetch_was_reading_is_not_overtaken(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The commit is run again between the reading of its run and the reading of the ledger.
    The run just read is no longer the last word on the commit; nothing is written."""
    sha = _pushed(repo)
    run = _run(7, sha, "2026-01-02T00:00:00Z")
    api = Api([run], {7: [_job(71, run)]})
    again = _run(9, sha, "2026-01-03T00:00:00Z", conclusion="failure")
    api.appear_at_ledger = [again]
    api.jobs[9] = [_job(91, again, conclusion="failure")]
    monkeypatch.setattr(ci, "_gh", api)
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="not the latest run of the commit"):
        ci.fetch(repo, sha)
    assert _tree_files(repo) == before
    # Asked again, with the second run listed from the start, the second run is recorded.
    ci.fetch(repo, sha)
    assert _stored_run(repo, sha)["id"] == 9


def test_a_fetch_without_the_ledger_leaves_the_ledger_and_reads_no_list_of_all_runs(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sha = _pushed(repo)
    run = _run(7, sha, "2026-01-02T00:00:00Z")
    api = Api([run], {7: [_job(71, run)]})
    monkeypatch.setattr(ci, "_gh", api)
    ledger_before = (repo / ci.LEDGER).read_bytes()
    ci.fetch(repo, sha, with_ledger=False)
    assert (repo / ci.LEDGER).read_bytes() == ledger_before
    assert not any("runs?per_page=" in p for p in api.asked)
    assert _stored_run(repo, sha)["id"] == 7


def test_every_request_of_a_fetch_is_a_get(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`fetch` reads. The command line of every request names the method, and it is GET."""
    sha = _pushed(repo)
    run = _run(7, sha, "2026-01-02T00:00:00Z")
    api = Api([run], {7: [_job(71, run)]})
    real_run = subprocess.run
    commands: list[list[str]] = []

    def fake(cmd, **kwargs):
        if cmd[0] != "gh":
            return real_run(cmd, **kwargs)
        commands.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout=api(cmd[-1]), stderr=b"")

    monkeypatch.setattr(ci.subprocess, "run", fake)
    ci.fetch(repo, sha)
    assert commands
    for cmd in commands:
        assert cmd[:4] == ["gh", "api", "--method", "GET"] and len(cmd) == 5, cmd


# ---------------------------------------------------------------------------------------------
# The order in which runs are recorded does not change what a head is told
# ---------------------------------------------------------------------------------------------


def _expected(colours: tuple[bool | None, ...], content_after: tuple[bool, ...]) -> dict:
    """What a line of commits says of its last commit, worked out without the script.

    `colours[i]` is the verdict of commit i (None: not observed); `content_after[i]` says
    whether a file outside the recording paths differs between commit i and the head."""
    observed = [i for i, c in enumerate(colours) if c is not None]
    red = [i for i in observed if colours[i] is False]
    answered = [i for i in red if any(colours[j] is True for j in observed if j > i)]
    if not observed:
        state = "no_observed_ancestor"
    elif colours[observed[-1]] is False:
        state = "last_observed_ancestor_not_green"
    elif content_after[observed[-1]]:
        state = "content_since_green"
    else:
        state = "recording_only_since_green"
    return {
        "state": state,
        "frontier": [observed[-1]] if observed else [],
        "answered": answered,
        "unanswered": [i for i in red if i not in answered],
    }


def test_the_state_of_a_head_is_the_same_in_whatever_order_its_ancestors_were_recorded(
    repo: Path,
) -> None:
    """Three commits that may each be unobserved, green or red, under a head that records.
    Every combination, with the observations listed in every order: oldest first, newest
    first, and each order between. A run recorded late (an older commit's, after a newer
    one's) is read exactly as if it had been recorded in its turn."""
    line = [
        _commit(repo, {"src/a.py": "1\n"}, "content"),
        _commit(repo, {"src/a.py": "2\n"}, "content"),
        _commit(repo, {f"{ci.EVIDENCE}/x/run.json": "{}\n"}, "recording only"),
    ]
    head = _commit(repo, {ci.RECEIPT: "{}\n"}, "recording only, the head")
    content_after = (True, False, False)
    seen_states: set[str] = set()
    for colours in itertools.product((None, True, False), repeat=len(line)):
        want = _expected(colours, content_after)
        named = [
            _obs(sha, bool(colour), n, f"2026-01-0{n + 1}T00:00:00Z")
            for n, (sha, colour) in enumerate(zip(line, colours, strict=True))
            if colour is not None
        ]
        for order in itertools.permutations(named):
            receipt = {"observations": list(order)}
            status = ci.head_status(repo, receipt, head)
            assert status["state"] == want["state"], (colours, [o["run"]["id"] for o in order])
            assert [o["commit"] for o in status["most_recent_observed_ancestors"]] == [
                line[i] for i in want["frontier"]
            ]
            assert status["not_green_observed_ancestors_answered_by_a_later_green_one"] == sorted(
                line[i] for i in want["answered"]
            )
            # Listed in the order of the receipt; the set is what must not depend on it.
            assert sorted(ci.unanswered_not_green(repo, receipt)) == sorted(
                line[i] for i in want["unanswered"]
            )
            assert status["has_an_observation_in_this_receipt"] is False
        seen_states.add(want["state"])
    # The table above reaches every state an unobserved commit can have on one line.
    assert seen_states == {
        "no_observed_ancestor",
        "last_observed_ancestor_not_green",
        "content_since_green",
        "recording_only_since_green",
    }


def test_the_date_a_run_carries_never_moves_a_head(repo: Path) -> None:
    """The same three commits and the same verdicts, with the dates of the runs in every
    order: a re-run of an old commit carries a late date, and a state that read dates would
    take it for the most recent word."""
    old = _commit(repo, {"src/a.py": "1\n"}, "old, green")
    mid = _commit(repo, {"src/a.py": "2\n"}, "mid, red")
    new = _commit(repo, {"src/a.py": "3\n"}, "new, green")
    head = _commit(repo, {ci.RECEIPT: "{}\n"}, "record")
    days = ("2026-01-01T00:00:00Z", "2026-01-05T00:00:00Z", "2026-01-09T00:00:00Z")
    for dates in itertools.permutations(days):
        receipt = {
            "observations": [
                _obs(old, True, 1, dates[0]),
                _obs(mid, False, 2, dates[1]),
                _obs(new, True, 3, dates[2]),
            ]
        }
        status = ci.head_status(repo, receipt, head)
        assert status["state"] == "recording_only_since_green", dates
        assert [o["commit"] for o in status["most_recent_observed_ancestors"]] == [new]
        assert ci.unanswered_not_green(repo, receipt) == []
        without_new = {"observations": receipt["observations"][:2]}
        assert (
            ci.head_status(repo, without_new, head)["state"] == "last_observed_ancestor_not_green"
        ), dates
        assert ci.unanswered_not_green(repo, without_new) == [mid]


def test_a_recording_commit_that_failed_is_not_stepped_over_to_the_green_commit_behind_it(
    repo: Path,
) -> None:
    """Content observed green, then a recording commit that is itself observed not green (what
    happened under D092). Every later commit that only records is under the red one, however
    many there are; only a green run of a commit after it changes that, and that run may be of
    a recording commit."""
    content = _commit(repo, {"src/a.py": "1\n"}, "content")
    seen = [_obs(content, True, 1)]
    r1, _ = chrono._record(repo, seen, "record content")
    seen = [*seen, _obs(r1, False, 2)]
    later = []
    for n in range(3):
        sha, receipt = chrono._record(repo, seen, f"record again {n}")
        later.append(sha)
        status = ci.head_status(repo, receipt, sha)
        assert status["state"] == "last_observed_ancestor_not_green"
        assert status["state"] not in ci.HEAD_STATES_ACCEPTED
        assert ci.unanswered_not_green(repo, receipt) == [r1]
        # Between the green commit and this one only recording paths differ, and it is still
        # not `recording_only_since_green`: the nearest observed commit is the red one.
        changed = _git(repo, "diff", "--name-only", content, sha).splitlines()
        assert changed and all(ci.is_recording_path(p) for p in changed)
    seen = [*seen, _obs(later[0], True, 3)]
    head, receipt = chrono._record(repo, seen, "record the green run of a recording commit")
    status = ci.head_status(repo, receipt, head)
    assert status["state"] == "recording_only_since_green"
    assert status["not_green_observed_ancestors_answered_by_a_later_green_one"] == [r1]
    assert ci.head_status(repo, receipt, r1)["state"] == "observed_not_green"


def test_the_fetch_is_made_on_the_commit_it_records_and_the_commit_made_next_is_unobserved(
    repo: Path,
) -> None:
    """Step 3 of the chain as it is run: the head is the commit whose run is fetched. Until
    the commit is made, the rebuilt receipt is a later one than the head's own and names the
    head; once it is committed, the new head holds it and is named by nothing."""
    content = _commit(repo, {"src/a.py": "1\n"}, "content")
    first = [_obs(content, True, 1)]
    r1, receipt_r1 = chrono._record(repo, first, "record content")
    # In the working tree, before the commit: the receipt rebuilt after fetching the run of r1.
    working = {"observations": [*first, _obs(r1, True, 2)]}
    before = ci.head_status(repo, working, "HEAD")
    assert before["commit"] == r1 and before["state"] == "observed_green"
    assert before["commit_holds_the_receipt_read"] is False
    r2, receipt_r2 = chrono._record(repo, working["observations"], "record r1")
    assert receipt_r2 == working
    after = ci.head_status(repo, receipt_r2, "HEAD")
    assert after["commit"] == r2 and after["state"] == "recording_only_since_green"
    assert after["commit_holds_the_receipt_read"] is True
    assert after["has_an_observation_in_this_receipt"] is False
    assert [o["commit"] for o in after["most_recent_observed_ancestors"]] == [r1]
    # What r1 could say of itself has not changed: its own receipt never named it.
    own = ci.head_status(repo, receipt_r1, r1)
    assert own["state"] == "recording_only_since_green"
    assert own["has_an_observation_in_this_receipt"] is False


# ---------------------------------------------------------------------------------------------
# This history
# ---------------------------------------------------------------------------------------------


def _recorders() -> dict[str, list[tuple[str, datetime]]]:
    """For each observed commit, the commits that first put its run record in the tree."""
    chrono._commits_present()
    out: dict[str, list[tuple[str, datetime]]] = {}
    for sha in OBSERVATIONS:
        rel = f"{ci.EVIDENCE}/{sha}/run.json"
        lines = subprocess.run(
            ["git", "log", "--diff-filter=A", "--format=%H %cI", "HEAD", "--", rel],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split("\n")
        out[sha] = [
            (line.split(" ")[0], datetime.fromisoformat(line.split(" ")[1]).astimezone(ci.UTC))
            for line in lines
            if line
        ]
    return out


def _show(sha: str, rel: str) -> bytes | None:
    held = subprocess.run(["git", "show", f"{sha}:{rel}"], cwd=ROOT, capture_output=True)
    return held.stdout if held.returncode == 0 else None


def _recorders_or_movers() -> dict[str, list[tuple[str, datetime]]]:
    """For each observed commit, the commits that put its run record in the tree or moved it.

    `--diff-filter=A` alone is the answer only while no stored observation is ever displaced
    by a later run of the same commit. D187 carried the first displacement of the history
    (run 47570708230 of 98fff1a over 47565956269, both green, same tree), which a commit made
    by *modifying* run.json, and the addition-only form then compared the new run's end with
    the ledger of the commit that had recorded the old one — a chronology neither commit ever
    broke. Every commit that adds or moves the record is a recording event and is held here.
    """
    chrono._commits_present()
    out: dict[str, list[tuple[str, datetime]]] = {}
    for sha in OBSERVATIONS:
        rel = f"{ci.EVIDENCE}/{sha}/run.json"
        lines = subprocess.run(
            ["git", "log", "--diff-filter=AM", "--format=%H %cI", "HEAD", "--", rel],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split("\n")
        out[sha] = [
            (line.split(" ")[0], datetime.fromisoformat(line.split(" ")[1]).astimezone(ci.UTC))
            for line in lines
            if line
        ]
    return out


def test_the_ledger_committed_with_each_run_was_fetched_after_the_run_and_before_the_commit() -> (
    None
):
    """Commit, run, end of run, fetch, recording commit: the ledger a recorder holds is dated
    between the end of every run it recorded and the recorder's own date. A ledger dated after
    the commit that holds it would have been typed. The run a recorder is held to is the one
    its own tree stored: a displacement rewrites which run the current receipt carries, and a
    commit that recorded the displaced run answered to that run's end, not its successor's."""
    for sha, recorders in _recorders_or_movers().items():
        for recorder, committed in recorders:
            raw = _show(recorder, ci.LEDGER)
            if raw is None:
                # The first receipts had no ledger (it dates from D062's second commit).
                continue
            run_raw = _show(recorder, f"{ci.EVIDENCE}/{sha}/run.json")
            assert run_raw is not None, f"{recorder[:12]}: no run record of {sha[:12]} in its tree"
            ended = ci._instant(json.loads(run_raw)["updated_at"])
            assert ended is not None
            fetched = ci._instant(json.loads(raw)["fetched_at"])
            assert fetched is not None
            assert ended <= fetched, f"{recorder[:12]}: ledger older than run of {sha[:12]}"
            assert fetched <= committed, f"{recorder[:12]}: ledger dated after its commit"


def test_every_commit_that_recorded_a_run_named_neither_itself_nor_a_commit_it_lacks() -> None:
    """`tests/test_ci_chronology.py` asks this of the observed commits. The commits that record
    are asked here whether or not they were observed later; the newest of them never is."""
    recorders = {r for rs in _recorders().values() for r, _ in rs}
    assert recorders
    for recorder in sorted(recorders):
        raw = ci._committed_receipt(ROOT, recorder)
        assert raw is not None, recorder
        held = json.loads(raw)
        named = _receipt_commits(held)
        assert recorder not in named
        own = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", recorder, "--", f"{ci.EVIDENCE}/{recorder}/"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        assert own == "", f"{recorder[:12]} holds evidence filed under its own id"
        for other in named:
            assert ci._is_ancestor(ROOT, other, recorder), (recorder[:12], other[:12])


def _receipt_commits(receipt: dict) -> list[str]:
    """Commits a committed receipt gives a run to. Receipts before D091 (schema 1) listed
    them under the same key."""
    return [o["commit"] for o in receipt.get("observations", [])]


def test_recording_only_since_green_has_been_followed_by_green_runs_and_by_a_red_one() -> None:
    """Every observed commit whose own receipt gave it the strongest state a head can have,
    with what its hosted run then concluded. Both outcomes are in this history, so the state
    predicts neither; the protocol's sentence that says so is read from here."""
    chrono._commits_present()
    outcomes: dict[str, bool] = {}
    for sha, obs in OBSERVATIONS.items():
        held = chrono._receipt_committed_at(sha)
        if held is None or "observations" not in held:
            continue
        if not all("green_on_every_matrix_interpreter" in o for o in held["observations"]):
            continue
        then = ci.head_status(ROOT, held, sha)
        if then["state"] != "recording_only_since_green":
            continue
        assert then["commit_holds_the_receipt_read"] is True
        assert then["has_an_observation_in_this_receipt"] is False
        outcomes[sha] = obs["green_on_every_matrix_interpreter"]
        # The later receipt is what observes it; the state it had is not rewritten by that.
        now = ci.head_status(ROOT, RECEIPT, sha)
        assert now["state"] == ("observed_green" if outcomes[sha] else "observed_not_green")
        assert now["commit_holds_the_receipt_read"] is False
    assert outcomes.get(chrono.FAILED_RECORDING_COMMIT) is False
    assert any(outcomes.values()), "no recording commit of this history was observed green"
    protocol = (ROOT / "docs/CI_RECEIPT.md").read_text(encoding="utf-8")
    assert "followed by green runs and by a red one" in protocol


def test_the_head_of_this_tree_is_not_said_to_be_observed_by_the_prose() -> None:
    """D122 records a run; it does not close the chain. The issue and the entry say that the
    commit holding the receipt has no run in it, and name the test file that holds the order."""
    section = base._issue_16()
    assert "D122" in section
    assert "tests/test_ci_recording_order.py" in section
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    (heading,) = [ln for ln in decisions.splitlines() if ln.startswith("## ") and "D122:" in ln]
    assert "Not Closed" in heading
    if not (ROOT / ".git").exists():
        # A source export or a named-defect copy has no history to place HEAD in (D136); the
        # sentences above are held there, the position of HEAD is held in a clone.
        return
    status = ci.head_status(ROOT, RECEIPT)
    if status["commit_holds_the_receipt_read"]:
        assert status["has_an_observation_in_this_receipt"] is False


def test_fetch_can_record_the_exact_run_a_typed_claim_names(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A conversion is of the claimed run id, not of whichever run of the commit is latest.
    The exact form is still a fetch of one completed run of the named commit."""
    sha = _pushed(repo)
    first = _run(7, sha, "2026-01-02T00:00:00Z", conclusion="failure")
    later = _run(9, sha, "2026-01-03T00:00:00Z")
    api = Api([first, later], {7: [_job(71, first, conclusion="failure")], 9: [_job(91, later)]})
    monkeypatch.setattr(ci, "_gh", api)
    ci.fetch(repo, sha, with_ledger=False, run_id=7)
    stored = _stored_run(repo, sha)
    assert stored["id"] == 7 and stored["conclusion"] == "failure"
    assert (repo / ci.EVIDENCE / sha / "job_71.log").is_file()
    assert not (repo / ci.EVIDENCE / sha / "job_91.log").exists()


def test_fetch_refuses_a_run_id_of_another_commit_or_workflow_and_writes_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sha = _pushed(repo)
    run = _run(7, sha, "2026-01-02T00:00:00Z")
    other = _run(8, "0" * 40, "2026-01-02T00:00:00Z")
    monkeypatch.setattr(ci, "_gh", Api([run, other], {7: [_job(71, run)], 8: [_job(81, other)]}))
    before = _tree_files(repo)
    with pytest.raises(ci.EvidenceError, match="not a run of"):
        ci.fetch(repo, sha, with_ledger=False, run_id=8)
    assert _tree_files(repo) == before
