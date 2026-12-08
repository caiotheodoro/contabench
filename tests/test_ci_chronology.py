"""Order in the CI receipt: red before green, green before red, and the commit that records.

DECISIONS.md D103. `tests/test_ci_receipt.py` holds the receipt to its evidence and plants the
ways one run can fail to be green. This file is about sequence. A red run is answered by a green
run of a commit that contains it and by nothing else: not by a green parent, not by a green
sibling, not by a date. A green run says nothing of an ancestor or of a child. A run made again
on the same commit is never shown as a bare verdict. And no commit, in a made-up history or in
this one, is given an observation of itself.

No test here fixes which observation is the latest (D092): each one is about every observation,
or about a commit named for what happened to it.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest
import test_ci_receipt as base
from history import missing_history

ROOT = base.ROOT
ci = base.ci
RECEIPT = base.RECEIPT
OBSERVATIONS = base.OBSERVATIONS
WAVE1_HEAD = base.WAVE1_HEAD
# The first recording commit made under the protocol (D092). Its state under its own receipt
# was `recording_only_since_green`, and hosted CI failed on it.
FAILED_RECORDING_COMMIT = "4a70e81eb6fefd5935f0dfccbc0b166ed41e1677"

_git = base._git
_commit = base._commit


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    return path


def _obs(sha: str, green: bool, n: int, created: str | None = None) -> dict:
    return {
        "commit": sha,
        "green_on_every_matrix_interpreter": green,
        "run": {"id": n, "created_at": created or f"2026-01-{n + 1:02d}T00:00:00Z"},
    }


def _record(repo: Path, observations: list[dict], message: str) -> tuple[str, dict]:
    """A recording commit: the receipt of `observations`, written as `build` would dump it."""
    receipt = {"observations": list(observations)}
    files = {ci.RECEIPT: ci.dump(receipt)}
    files.update({f"{ci.EVIDENCE}/{o['commit']}/run.json": "{}\n" for o in observations})
    return _commit(repo, files, message), receipt


# ---------------------------------------------------------------------------------------------
# A history recorded one link at a time
# ---------------------------------------------------------------------------------------------


def test_a_chain_recorded_link_by_link_never_gives_a_commit_its_own_run(repo: Path) -> None:
    """Content, record, a red content commit, record, repair, record, record again. Each commit
    is asked about with the receipt its own tree holds, which is all it could know."""
    c1 = _commit(repo, {"src/a.py": "1\n"}, "content")
    seen = [_obs(c1, True, 1)]
    r1, receipt_r1 = _record(repo, seen, "record the green run of c1")
    c2 = _commit(repo, {"src/a.py": "2\n"}, "content that will fail")
    seen = [*seen, _obs(c2, False, 2)]
    r2, receipt_r2 = _record(repo, seen, "record the red run of c2")
    c3 = _commit(repo, {"src/a.py": "3\n"}, "repair")
    seen = [*seen, _obs(c3, True, 3)]
    r3, receipt_r3 = _record(repo, seen, "record the green run of c3")
    seen = [*seen, _obs(r3, True, 4)]
    r4, receipt_r4 = _record(repo, seen, "record the green run of r3")

    empty: dict = {"observations": []}
    own = [
        (c1, empty, "no_observed_ancestor"),
        (r1, receipt_r1, "recording_only_since_green"),
        (c2, receipt_r1, "content_since_green"),
        (r2, receipt_r2, "last_observed_ancestor_not_green"),
        # The repair is written and not yet run: nothing observed says it repaired anything.
        (c3, receipt_r2, "last_observed_ancestor_not_green"),
        (r3, receipt_r3, "recording_only_since_green"),
        (r4, receipt_r4, "recording_only_since_green"),
    ]
    for sha, receipt, state in own:
        status = ci.head_status(repo, receipt, sha)
        assert status["state"] == state, (sha, status["state"])
        assert status["has_an_observation_in_this_receipt"] is False
        assert status["not_an_observation"]
        assert sha not in {o["commit"] for o in receipt["observations"]}
    for sha, receipt in ((r1, receipt_r1), (r2, receipt_r2), (r3, receipt_r3), (r4, receipt_r4)):
        assert ci.head_status(repo, receipt, sha)["commit_holds_the_receipt_read"] is True
        # Everything a recording commit's receipt names is a strict ancestor of it.
        for o in receipt["observations"]:
            assert o["commit"] != sha and ci._is_ancestor(repo, o["commit"], sha)

    assert ci.unanswered_not_green(repo, receipt_r2) == [c2]
    assert ci.unanswered_not_green(repo, receipt_r3) == []
    answered = ci.head_status(repo, receipt_r3, r3)
    assert answered["not_green_observed_ancestors_answered_by_a_later_green_one"] == [c2]

    # Read back with the last receipt, nothing that came later rewrites an earlier commit.
    final = receipt_r4
    assert ci.head_status(repo, final, c2)["state"] == "observed_not_green"
    assert ci.head_status(repo, final, r2)["state"] == "last_observed_ancestor_not_green"
    assert ci.head_status(repo, final, r1)["state"] == "recording_only_since_green"
    later = ci.head_status(repo, final, r3)
    assert later["state"] == "observed_green"
    assert later["commit_holds_the_receipt_read"] is False
    assert ci.head_status(repo, final, r4)["state"] == "recording_only_since_green"
    assert ci.head_status(repo, final, r4)["has_an_observation_in_this_receipt"] is False


def test_a_repair_that_was_never_run_answers_nothing(repo: Path) -> None:
    red = _commit(repo, {"src/a.py": "1\n"}, "fails")
    receipt = {"observations": [_obs(red, False, 1)]}
    head = red
    for n in range(3):
        head = _commit(repo, {"src/a.py": f"repair {n}\n"}, "repair, not pushed")
        head, _ = _record(repo, receipt["observations"], "record again")
        assert ci.head_status(repo, receipt, head)["state"] == "last_observed_ancestor_not_green"
    assert ci.unanswered_not_green(repo, receipt) == [red]


def test_a_date_does_not_answer_a_red_run(repo: Path) -> None:
    """A green run of the parent made after the child's red run (a re-run, say) is newer by
    the clock and still a run of a tree without the child's change."""
    parent = _commit(repo, {"src/a.py": "1\n"}, "parent")
    child = _commit(repo, {"src/a.py": "2\n"}, "child")
    head = _commit(repo, {ci.RECEIPT: "{}\n"}, "record")
    receipt = {
        "observations": [
            _obs(child, False, 1, "2026-01-01T00:00:00Z"),
            _obs(parent, True, 2, "2026-01-09T00:00:00Z"),
        ]
    }
    assert ci.unanswered_not_green(repo, receipt) == [child]
    status = ci.head_status(repo, receipt, head)
    assert status["state"] == "last_observed_ancestor_not_green"
    assert [o["commit"] for o in status["most_recent_observed_ancestors"]] == [child]
    assert status["not_green_observed_ancestors_answered_by_a_later_green_one"] == []
    # The order the observations are listed in changes nothing either.
    receipt["observations"].reverse()
    assert ci.unanswered_not_green(repo, receipt) == [child]
    assert ci.head_status(repo, receipt, head)["state"] == "last_observed_ancestor_not_green"


def test_answered_is_by_descent_even_when_the_red_run_is_the_newer_one(repo: Path) -> None:
    """The limit of the rule, pinned so that it is not mistaken for more. A commit observed
    green contains its ancestor; if the ancestor is run later and fails, the receipt still
    calls the red run answered. The ancestor itself stays `observed_not_green`."""
    older = _commit(repo, {"src/a.py": "1\n"}, "older")
    newer = _commit(repo, {"src/a.py": "2\n"}, "newer")
    receipt = {
        "observations": [
            _obs(newer, True, 1, "2026-01-01T00:00:00Z"),
            _obs(older, False, 2, "2026-01-09T00:00:00Z"),
        ]
    }
    assert ci.unanswered_not_green(repo, receipt) == []
    assert ci.head_status(repo, receipt, older)["state"] == "observed_not_green"
    protocol = (ROOT / "docs/CI_RECEIPT.md").read_text(encoding="utf-8")
    assert "by descent and not by date" in protocol


def test_a_green_run_beside_a_red_one_answers_it_only_through_an_observed_merge(
    repo: Path,
) -> None:
    root = _commit(repo, {"src/a.py": "1\n"}, "root")
    red = _commit(repo, {"src/b.py": "1\n"}, "fails on main")
    _git(repo, "checkout", "-q", "-b", "side", root)
    side = _commit(repo, {"src/c.py": "1\n"}, "passes on a side branch")
    receipt = {"observations": [_obs(red, False, 1), _obs(side, True, 2)]}
    assert ci.unanswered_not_green(repo, receipt) == [red]
    # A green root does not answer it either: the root is on both lines and under both.
    with_root = {"observations": [*receipt["observations"], _obs(root, True, 3)]}
    assert ci.unanswered_not_green(repo, with_root) == [red]

    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge", "side")
    merge = _git(repo, "rev-parse", "HEAD")
    # The merge contains both and has not run.
    assert ci.unanswered_not_green(repo, receipt) == [red]
    status = ci.head_status(repo, receipt, merge)
    assert status["state"] == "last_observed_ancestor_not_green"
    assert sorted(o["commit"] for o in status["most_recent_observed_ancestors"]) == sorted(
        [red, side]
    )
    # A red merge answers nothing; a green one does.
    for green, unanswered in ((False, sorted([red, merge])), (True, [])):
        observed = {"observations": [*receipt["observations"], _obs(merge, green, 4)]}
        assert sorted(ci.unanswered_not_green(repo, observed)) == unanswered


def test_a_green_run_says_nothing_of_an_ancestor_or_of_a_child(repo: Path) -> None:
    grandparent = _commit(repo, {"src/a.py": "1\n"}, "grandparent")
    parent = _commit(repo, {"src/a.py": "2\n"}, "parent")
    child = _commit(repo, {"src/a.py": "3\n"}, "child")
    record = _commit(repo, {ci.RECEIPT: "{}\n"}, "record")
    green_child = {"observations": [_obs(child, True, 1)]}
    for rev in (grandparent, parent):
        status = ci.head_status(repo, green_child, rev)
        assert status["state"] == "no_observed_ancestor"
        assert status["has_an_observation_in_this_receipt"] is False
    assert ci.head_status(repo, green_child, record)["state"] == "recording_only_since_green"
    # With a red grandparent, the commit between the two is under the red one and not the
    # green one, whatever the child went on to do.
    both = {"observations": [_obs(grandparent, False, 1), _obs(child, True, 2)]}
    assert ci.head_status(repo, both, parent)["state"] == "last_observed_ancestor_not_green"
    assert ci.head_status(repo, both, record)["state"] == "recording_only_since_green"


# ---------------------------------------------------------------------------------------------
# A commit that would hold its own run
# ---------------------------------------------------------------------------------------------


def test_a_receipt_that_names_the_commit_it_is_committed_in_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git cannot produce it: the receipt would have to contain the id of the commit that
    contains the receipt. The reader is told it happened, and must not answer `observed_green`."""
    sha = _commit(repo, {"src/a.py": "1\n"}, "content")
    receipt = {"observations": [_obs(sha, True, 1)]}
    # The honest reading: a later receipt, not the commit's own, names the commit.
    assert ci.head_status(repo, receipt, sha)["state"] == "observed_green"
    monkeypatch.setattr(ci, "_committed_receipt", lambda _root, _sha: ci.dump(receipt).encode())
    with pytest.raises(ci.EvidenceError, match="cannot hold its own run"):
        ci.head_status(repo, receipt, sha)
    red = {"observations": [_obs(sha, False, 1)]}
    monkeypatch.setattr(ci, "_committed_receipt", lambda _root, _sha: ci.dump(red).encode())
    with pytest.raises(ci.EvidenceError, match="cannot hold its own run"):
        ci.head_status(repo, red, sha)


def test_no_accepted_state_lets_the_gate_pass_a_commit_that_claims_its_own_run(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copytree(ROOT / ci.EVIDENCE, repo / ci.EVIDENCE)
    (repo / "docs").mkdir()
    (repo / ci.RECEIPT).write_text(base.RECEIPT_TEXT, encoding="utf-8")
    _commit(repo, {"src/a.py": "1\n"}, "a tree with the receipt")
    monkeypatch.setattr(ci, "ROOT", repo)
    monkeypatch.setattr(ci, "_is_ancestor", lambda _root, _older, _newer: False)
    real_git = ci._git

    def claims_to_be_observed(root: Path, *args: str) -> str:
        # HEAD is made to resolve to a commit the committed receipt observes green.
        if args[:2] == ("rev-parse", "--verify"):
            return WAVE1_HEAD + "\n"
        return real_git(root, *args)

    monkeypatch.setattr(ci, "_git", claims_to_be_observed)
    monkeypatch.setattr(ci, "_committed_receipt", lambda _root, _sha: base.RECEIPT_TEXT.encode())
    accept_all = [arg for state in sorted(ci.HEAD_STATES) for arg in ("--accept", state)]
    for argv in (["head-status"], ["head-check"], ["head-check", *accept_all]):
        assert ci.main(argv) == 2, argv
        captured = capsys.readouterr()
        assert "cannot hold its own run" in captured.err
        assert "observed_green" not in captured.out


def _commits_present() -> None:
    for sha in OBSERVATIONS:
        present = subprocess.run(
            ["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=ROOT, capture_output=True
        )
        if present.returncode != 0:
            missing_history(f"observed commit {sha[:12]} is not in this clone")


def _receipt_committed_at(sha: str) -> dict | None:
    raw = ci._committed_receipt(ROOT, sha)
    return None if raw is None else json.loads(raw)


def test_no_observed_commit_of_this_history_held_its_own_evidence_or_named_itself() -> None:
    _commits_present()
    for sha in OBSERVATIONS:
        own = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", sha, "--", f"{ci.EVIDENCE}/{sha}/"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        assert own == "", f"{sha[:12]} holds evidence filed under its own id"
        held = _receipt_committed_at(sha)
        if held is None:
            continue
        named = [o["commit"] for o in held["observations"]]
        assert sha not in named, f"the receipt committed at {sha[:12]} names {sha[:12]}"
        for other in named:
            assert ci._is_ancestor(ROOT, other, sha), (
                f"the receipt committed at {sha[:12]} names {other[:12]}, which it does not "
                "descend from"
            )
        status = ci.head_status(ROOT, held, sha)
        assert status["commit_holds_the_receipt_read"] is True
        assert status["has_an_observation_in_this_receipt"] is False
        assert not status["state"].startswith("observed")


def test_each_run_of_this_history_was_recorded_by_a_later_commit_after_the_run_ended() -> None:
    """The commit that first put a run's record in the tree descends from the commit that ran,
    is another commit, and is dated no earlier than the end of the run by its own clock. The
    run a recording commit answers to is the one its own tree stored: when a later run of the
    same commit displaces the stored observation (the first one is D187's, run 47570708230 of
    98fff1a over 47565956269), the commit that recorded the displaced run was dated after that
    run ended, and the commit that moved the record answers to the later run's end. Both are
    recording events, so a commit that adds the record or one that moves it is held here."""
    _commits_present()
    for sha in OBSERVATIONS:
        rel = f"{ci.EVIDENCE}/{sha}/run.json"
        added = subprocess.run(
            ["git", "log", "--diff-filter=AM", "--format=%H %cI", "HEAD", "--", rel],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split("\n")
        added = [line.split(" ") for line in added if line]
        if not added:
            # Not committed yet: a run just fetched, in a working tree about to record it.
            continue
        for recorder, committed in added:
            assert recorder != sha
            assert ci._is_ancestor(ROOT, sha, recorder), (sha[:12], recorder[:12])
            run_raw = subprocess.run(
                ["git", "show", f"{recorder}:{rel}"], cwd=ROOT, capture_output=True
            )
            assert run_raw.returncode == 0, f"{recorder[:12]}: no run record of {sha[:12]}"
            stored = json.loads(run_raw.stdout)
            ended = ci._instant(stored["updated_at"])
            assert ended is not None
            assert datetime.fromisoformat(committed).astimezone(ci.UTC) >= ended, (
                f"{recorder[:12]} is dated before run {stored['id']} of {sha[:12]} ended"
            )


def test_the_strongest_head_state_has_been_followed_by_a_red_run_in_this_history() -> None:
    """`docs/CI_RECEIPT.md` says `recording_only_since_green` is not an observation and has
    been wrong about passing. That sentence is read here from the receipt and git, not typed:
    the commit it names had the state under its own receipt and is observed not green."""
    _commits_present()
    held = _receipt_committed_at(FAILED_RECORDING_COMMIT)
    assert held is not None
    then = ci.head_status(ROOT, held, FAILED_RECORDING_COMMIT)
    assert then["state"] == "recording_only_since_green"
    assert then["state"] in ci.HEAD_STATES_ACCEPTED
    assert then["commit_holds_the_receipt_read"] is True
    now = ci.head_status(ROOT, RECEIPT, FAILED_RECORDING_COMMIT)
    assert now["state"] == "observed_not_green"
    assert OBSERVATIONS[FAILED_RECORDING_COMMIT]["green_on_every_matrix_interpreter"] is False
    protocol = (ROOT / "docs/CI_RECEIPT.md").read_text(encoding="utf-8")
    assert FAILED_RECORDING_COMMIT[:7] in protocol


# ---------------------------------------------------------------------------------------------
# A run made again on the same commit
# ---------------------------------------------------------------------------------------------


def _wave1_files(root: Path) -> tuple[Path, Path]:
    folder = root / ci.EVIDENCE / WAVE1_HEAD
    return folder / "run.json", folder / "jobs.json"


def _set_attempt(root: Path, attempt: int, *, keep_first: str | None) -> None:
    """Make the stored run the given attempt. `keep_first` is the conclusion of a first
    attempt whose job records stay in `jobs.json`, as `filter=all` returns them, or None."""
    run_path, jobs_path = _wave1_files(root)
    run = json.loads(run_path.read_text(encoding="utf-8"))
    run["run_attempt"] = attempt
    run_path.write_text(json.dumps(run), encoding="utf-8")
    data = json.loads(jobs_path.read_text(encoding="utf-8"))
    first = []
    for job in data["jobs"]:
        if keep_first is not None:
            first.append({**job, "id": job["id"] + 1, "conclusion": keep_first})
        job["run_attempt"] = attempt
    data["jobs"] = first + data["jobs"]
    jobs_path.write_text(json.dumps(data), encoding="utf-8")


def _row(doc: str, sha: str) -> str:
    (line,) = [ln for ln in doc.splitlines() if ln.startswith(f"| `{sha}`")]
    return line


def test_a_green_second_attempt_is_not_shown_as_a_bare_green(tmp_path: Path) -> None:
    root = base._copy(tmp_path)
    _set_attempt(root, 2, keep_first="failure")
    receipt = ci.build_receipt(root)
    obs = base._observation(receipt, WAVE1_HEAD)
    # The attempt observed did pass every check, and the receipt says which attempt that is.
    assert obs["green_on_every_matrix_interpreter"] is True
    other = obs["other_attempts"]
    assert other["run_attempt_observed"] == 2
    assert other["any_not_success"] is True
    assert sorted((j["run_attempt"], j["conclusion"]) for j in other["jobs"]) == [
        (1, "failure"),
        (1, "failure"),
    ]
    assert ci.verdict_cell(obs) != "green"
    row = _row(ci.render_observations_doc(receipt), WAVE1_HEAD)
    assert "attempt `2`" in row and "failure" in row
    assert "| green |" not in row


def test_a_later_attempt_with_no_record_of_the_first_says_none_is_recorded(
    tmp_path: Path,
) -> None:
    root = base._copy(tmp_path)
    _set_attempt(root, 3, keep_first=None)
    obs = base._observation(ci.build_receipt(root), WAVE1_HEAD)
    assert obs["green_on_every_matrix_interpreter"] is True
    assert obs["other_attempts"]["jobs"] == []
    assert obs["other_attempts"]["any_not_success"] is False
    cell = ci.verdict_cell(obs)
    assert "attempt `3`" in cell and "none recorded" in cell


def test_a_run_record_of_an_attempt_whose_jobs_are_not_stored_is_not_green(
    tmp_path: Path,
) -> None:
    """The run record says a second attempt; every stored job and log is of the first."""
    root = base._copy(tmp_path)
    run_path, _ = _wave1_files(root)
    run = json.loads(run_path.read_text(encoding="utf-8"))
    run["run_attempt"] = 2
    run_path.write_text(json.dumps(run), encoding="utf-8")
    obs = base._observation(ci.build_receipt(root), WAVE1_HEAD)
    assert obs["green_on_every_matrix_interpreter"] is False
    assert "one_job_per_matrix_interpreter" in base._failed(obs)
    assert len(obs["other_attempts"]["jobs"]) == 2
    assert ci.verdict_cell(obs).startswith("**not green**")


def test_a_first_attempt_that_passed_does_not_stand_in_for_a_second_that_failed(
    tmp_path: Path,
) -> None:
    """Green then red on one commit: the stored jobs of the second attempt failed, the first
    attempt's green job records are still in the file, and its logs are still on disk."""
    root = base._copy(tmp_path)
    run_path, jobs_path = _wave1_files(root)
    run = json.loads(run_path.read_text(encoding="utf-8"))
    run.update({"run_attempt": 2, "conclusion": "failure"})
    run_path.write_text(json.dumps(run), encoding="utf-8")
    data = json.loads(jobs_path.read_text(encoding="utf-8"))
    second = [{**job, "run_attempt": 2, "conclusion": "failure"} for job in data["jobs"]]
    data["jobs"] = data["jobs"] + second
    jobs_path.write_text(json.dumps(data), encoding="utf-8")
    receipt = ci.build_receipt(root)
    obs = base._observation(receipt, WAVE1_HEAD)
    assert obs["green_on_every_matrix_interpreter"] is False
    assert {"run_concluded_success", "job_concluded_success"} <= base._failed(obs)
    assert receipt["all_observations_green"] is False
    assert {j["conclusion"] for j in obs["other_attempts"]["jobs"]} == {"success"}
    assert ci.verdict_cell(obs).startswith("**not green**")


def _add_run_of_wave1(root: Path, *, earlier: bool, conclusion: str) -> int:
    ledger = base._ledger(root)
    (row,) = [r for r in ledger["runs"] if r["head_sha"] == WAVE1_HEAD]
    index = ledger["runs"].index(row)
    if earlier:
        neighbour = ledger["runs"][index - 1]
        other = {**row, "id": row["id"] - 1, "created_at": neighbour["created_at"]}
        assert (neighbour["created_at"], neighbour["id"]) <= (other["created_at"], other["id"])
        ledger["runs"].insert(index, other)
    else:
        neighbour = ledger["runs"][index + 1]
        other = {**row, "id": row["id"] + 1, "created_at": row["created_at"]}
        assert (other["created_at"], other["id"]) <= (neighbour["created_at"], neighbour["id"])
        ledger["runs"].insert(index + 1, other)
    other["conclusion"] = conclusion
    other["run_number"] = row["run_number"] + (-1 if earlier else 1)
    base._write_ledger(root, ledger)
    return other["id"]


def _remove_the_committed_wave16_displacement_row(root: Path) -> None:
    """Isolate one planted chronology case from the committed open wave-16 displacement.

    The real ledger's later partially cancelled run `47768197942` of the wave-16 green commit
    lawfully makes the latest-run check red in the committed receipt; the displacement tests pin
    that exact state. These chronology cases are about one planted rerun of the wave-1 commit,
    so their copies leave that unrelated open row out rather than letting it mask or duplicate
    the planted case.
    """
    ledger = base._ledger(root)
    n_rows = len(ledger["runs"])
    ledger["runs"] = [r for r in ledger["runs"] if r["id"] != 47768197942]
    assert len(ledger["runs"]) == n_rows - 1
    base._write_ledger(root, ledger)


def test_an_earlier_failed_run_of_a_commit_observed_green_is_named_beside_the_verdict(
    tmp_path: Path,
) -> None:
    """Red first, then a green run of the same commit under another run id. The green run is
    the latest and is the observation; apart from the unrelated committed displacement row
    isolated out of this copy, every ledger check holds; the table still says the commit
    failed once."""
    root = base._copy(tmp_path)
    _remove_the_committed_wave16_displacement_row(root)
    run_id = _add_run_of_wave1(root, earlier=True, conclusion="failure")
    receipt = ci.build_receipt(root)
    obs = base._observation(receipt, WAVE1_HEAD)
    assert obs["green_on_every_matrix_interpreter"] is True
    assert base._ledger_failures(receipt) == set()
    assert obs["ledger_row"]["other_listed_runs_of_this_commit"] == [
        {
            "run_id": run_id,
            "created_at": obs["ledger_row"]["other_listed_runs_of_this_commit"][0]["created_at"],
            "conclusion": "failure",
            "created_before_the_observed_run": True,
        }
    ]
    row = _row(ci.render_observations_doc(receipt), WAVE1_HEAD)
    assert f"`{run_id}`" in row and "before this one" in row and "failure" in row
    assert "| green |" not in row
    assert run_id in {r["run_id"] for r in receipt["ledger"]["runs_not_success"]}


def test_a_later_failed_run_of_a_commit_observed_green_fails_the_ledger_and_is_named(
    tmp_path: Path,
) -> None:
    """Green first, then red on the same commit: the stored green run is no longer the last
    word on the commit, and the receipt does not let it be."""
    root = base._copy(tmp_path)
    _remove_the_committed_wave16_displacement_row(root)
    run_id = _add_run_of_wave1(root, earlier=False, conclusion="failure")
    receipt = ci.build_receipt(root)
    assert base._ledger_failures(receipt) == {
        "every_observed_run_is_the_latest_listed_run_of_its_commit_that_concluded_something"
    }
    obs = base._observation(receipt, WAVE1_HEAD)
    (other,) = obs["ledger_row"]["other_listed_runs_of_this_commit"]
    assert other["run_id"] == run_id
    assert other["created_before_the_observed_run"] is False
    row = _row(ci.render_observations_doc(receipt), WAVE1_HEAD)
    assert "after this one" in row and "failure" in row


def test_the_committed_table_shows_a_bare_verdict_only_for_a_commit_that_ran_once() -> None:
    doc = (ROOT / ci.OBSERVATIONS_DOC).read_text(encoding="utf-8")
    for sha, obs in OBSERVATIONS.items():
        once = (
            "other_attempts" not in obs
            and "other_listed_runs_of_this_commit" not in obs["ledger_row"]
        )
        assert once == (
            obs["run"]["run_attempt"] == 1 and (obs["ledger_row"]["n_rows_of_this_commit"] == 1)
        ), sha
        cell = ci.verdict_cell(obs)
        assert (cell in ("green", "**not green**")) == once, sha
        assert f"| {cell} |" in _row(doc, sha)


# ---------------------------------------------------------------------------------------------
# What the prose says of all this
# ---------------------------------------------------------------------------------------------


def test_the_protocol_and_issue_16_state_the_rules_this_file_holds() -> None:
    protocol = (ROOT / "docs/CI_RECEIPT.md").read_text(encoding="utf-8")
    for name in ("other_attempts", "other_listed_runs_of_this_commit"):
        assert f"`{name}`" in protocol, name
    assert "cannot hold its own run" in protocol
    section = base._issue_16()
    assert "D103" in section
    assert "tests/test_ci_chronology.py" in section
    # The issue does not say the head is observed: the commit that holds the receipt has no
    # run in it, and the heading says so.
    assert "never observed by it" in section.splitlines()[0]
    # The issue says no stored run was made more than once; that is read here, not typed.
    if "no stored run is of that kind" in section:
        for obs in OBSERVATIONS.values():
            assert "other_attempts" not in obs
            assert "other_listed_runs_of_this_commit" not in obs["ledger_row"]
