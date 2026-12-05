"""A later run of an observed commit, and what the head states do not read (DECISIONS.md D163).

D144 left two things open at the head of the chain: whether a run that was cancelled whole
displaces a stored green run of the same commit, and whether `recording_and_derived_since_green`
is accepted. Neither is decided here. `scripts/ci_run_displacement.py` names the kinds of later
run and three candidate rules, of which only one is in force; this file holds the kinds, what
each rule says of each kind, that the rule in force is still what `fetch` and the ledger check
of the receipt apply, and three things about the weaker head state that the tests of D144 do not
plant: a line ending, the gate passing over a displaced observation, and what the tree says of
commits that had the state.

Everything is offline. No test calls the GitHub API; `fetch` is run against a table.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import test_ci_chronology as chrono
import test_ci_receipt as base
import test_ci_recording_derived as derived
import test_ci_recording_order as order

ROOT = base.ROOT
ci = base.ci
if "ci_run_displacement" in sys.modules:
    disp = sys.modules["ci_run_displacement"]
else:
    disp = base._load("ci_run_displacement")

STATE = derived.STATE
PACKET = "docs/CI_HEAD_NEXT_STEP.md"
WHOLE = "cancelled_before_any_job_failed"
PARTLY = "cancelled_after_a_job_failed"
NOT_WHOLE = "latest_run_that_was_not_cancelled_whole"
SAME_BRANCH = "latest_run_on_the_observed_branch"
OLD = "latest_listed_run"  # in force from D103 and D122 until D161

repo = derived.repo


def _row(run_id: int, sha: str, day: int, conclusion: str | None = "success", **more) -> dict:
    job = {"name": "validate (3.12)", "conclusion": conclusion, "failed_tests": []}
    return {
        "id": run_id,
        "head_sha": sha,
        "head_branch": "line",
        "conclusion": conclusion,
        "created_at": f"2026-01-{day:02d}T00:00:00Z",
        "jobs": [job, {**job, "name": "validate (3.15)"}],
        **more,
    }


def _observed(sha: str, run_id: int, green: bool = True) -> dict:
    return {"commit": sha, "green_on_every_matrix_interpreter": green, "run": {"id": run_id}}


def _later(kind: str, *, branch: str = "line") -> dict:
    """A run of commit `c` made after the observed one, of the kind named."""
    row = _row(9, "c", 9, "cancelled", head_branch=branch)
    if kind == "not_concluded":
        row["conclusion"] = None
    elif kind == PARTLY:
        row["jobs"][0]["conclusion"] = "failure"
    elif kind == "other_conclusion":
        row["conclusion"] = "timed_out"
    elif kind != WHOLE:
        row["conclusion"] = kind
    return row


def _read(*later: dict) -> dict:
    ledger = {"fetched_at": "2026-01-20T00:00:00Z", "runs": [_row(5, "c", 5), *later]}
    return disp.read(ledger, {"observations": [_observed("c", 5)]})


# ---------------------------------------------------------------------------------------------
# The kinds
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", sorted(disp.KINDS))
def test_each_kind_is_read_from_the_row_that_plants_it(kind: str) -> None:
    assert disp.kind_of(_later(kind)) == kind


def test_a_cancelled_run_is_whole_only_when_every_job_is_cancelled_and_names_no_test() -> None:
    """The run D143 found: cancelled after one of its jobs had failed. And each way the row
    can fall short of saying every job was cancelled, which is read as the stricter kind."""
    one_failed = _later(WHOLE)
    one_failed["jobs"][1]["conclusion"] = "failure"
    names_a_test = _later(WHOLE)
    names_a_test["jobs"][0]["failed_tests"] = ["tests/test_x.py::test_y"]
    one_passed = _later(WHOLE)
    one_passed["jobs"][0]["conclusion"] = "success"
    no_jobs = {**_later(WHOLE), "jobs": []}
    jobs_missing = {k: v for k, v in _later(WHOLE).items() if k != "jobs"}
    for row in (one_failed, names_a_test, one_passed, no_jobs, jobs_missing):
        assert disp.kind_of(row) == PARTLY
    # The sub-target that was running when a job was cancelled is not a failure (the ledger
    # says so of `failed_subtarget`), and does not change the kind.
    running = _later(WHOLE)
    for job in running["jobs"]:
        job["failed_subtarget"] = "test"
        job["failed_steps"] = ["make validate"]
    assert disp.kind_of(running) == WHOLE
    assert "not evidence that no test had failed" in disp.KINDS[WHOLE]


# ---------------------------------------------------------------------------------------------
# The rules, kind by kind
# ---------------------------------------------------------------------------------------------

# kind of the later run, whether the observed run's branch started it -> rules that displace.
# One later run and no run after it on its branch: the case D161 spares is not planted in this
# table, so the rule in force and the rule before it say the same of every row.
EVERY = {disp.IN_FORCE, OLD, NOT_WHOLE, SAME_BRANCH}
EXPECTED = {
    (kind, same): {disp.IN_FORCE, OLD}
    | ({NOT_WHOLE} if kind != WHOLE else set())
    | ({SAME_BRANCH} if same else set())
    for kind in disp.KINDS
    for same in (True, False)
}


def test_the_table_of_rules_is_the_one_written_here() -> None:
    assert set(disp.RULES) == EVERY
    assert EXPECTED[(WHOLE, False)] == {disp.IN_FORCE, OLD}
    assert EXPECTED[("failure", False)] == {disp.IN_FORCE, OLD, NOT_WHOLE}
    assert EXPECTED[(WHOLE, True)] == {disp.IN_FORCE, OLD, SAME_BRANCH}
    assert all(EXPECTED[(kind, True)] == EVERY for kind in disp.KINDS if kind != WHOLE)
    for spec in disp.RULES.values():
        assert spec["what"] and spec["costs"]


@pytest.mark.parametrize(("kind", "same"), sorted(EXPECTED))
def test_what_each_rule_says_of_each_kind_of_later_run(kind: str, same: bool) -> None:
    result = _read(_later(kind, branch="line" if same else "another"))
    (row,) = result["observations_with_a_later_listed_run"]
    (later,) = row["later_listed_runs"]
    assert later["kind"] == kind
    assert later["started_by_the_observed_branch"] is same
    assert {rule for rule, hit in row["displaced_under"].items() if hit} == EXPECTED[(kind, same)]
    assert result["n_displaced_under"] == {
        rule: int(rule in EXPECTED[(kind, same)]) for rule in EVERY
    }


def test_the_rule_before_d161_is_displaced_by_every_kind_and_the_others_never_add_to_it() -> None:
    """No rule displaces an observation the rule of D103 and D122 lets stand: each is a
    weakening of it, the rule in force since D161 included, which is why none is applied
    without an entry. The rule in force differs from it by the one case of D161 and no kind."""
    for rule in (OLD, disp.IN_FORCE):
        assert set(disp.RULES[rule]["displaces"]) == set(disp.KINDS)
        assert disp.RULES[rule]["also_requires_same_branch"] is False
    spares = "spares_a_run_that_concluded_nothing_on_another_branch"
    assert [rule for rule, spec in disp.RULES.items() if spec.get(spares)] == [disp.IN_FORCE]
    for spec in disp.RULES.values():
        assert set(spec["displaces"]) <= set(disp.KINDS)


def test_the_rule_in_force_spares_only_the_case_of_d161() -> None:
    """Cancelled in every job, on another branch, and that branch pushed again: spared. Take
    any one of the three away and the run displaces, as under the rule before D161."""
    pushed_again = _row(11, "e", 11, head_branch="another")
    cases = {
        "the case of D161": ([_later(WHOLE, branch="another"), pushed_again], False),
        "no later run on its branch": ([_later(WHOLE, branch="another")], True),
        "on the observed branch": ([_later(WHOLE), _row(11, "e", 11)], True),
        "a job failed": ([_later(PARTLY, branch="another"), pushed_again], True),
        "failure": ([_later("failure", branch="another"), pushed_again], True),
        "not concluded": ([_later("not_concluded", branch="another"), pushed_again], True),
    }
    for name, (rows, displaced) in cases.items():
        (row,) = _read(*rows)["observations_with_a_later_listed_run"]
        assert row["displaced_under"][disp.IN_FORCE] is displaced, name
        assert row["displaced_under"][OLD] is True, name


def test_a_failure_on_another_branch_stands_under_the_branch_rule_and_the_cost_says_so() -> None:
    (row,) = _read(_later("failure", branch="another"))["observations_with_a_later_listed_run"]
    assert row["observed_green"] is True
    assert row["displaced_under"] == {
        disp.IN_FORCE: True,
        OLD: True,
        NOT_WHOLE: True,
        SAME_BRANCH: False,
    }
    assert "evidence about the commit" in disp.RULES[SAME_BRANCH]["costs"]


def test_one_later_run_that_displaces_is_enough_and_a_whole_cancellation_does_not_hide_it() -> None:
    whole = {**_later(WHOLE), "id": 8, "created_at": "2026-01-08T00:00:00Z"}
    (row,) = _read(whole, _later("failure"))["observations_with_a_later_listed_run"]
    assert [r["kind"] for r in row["later_listed_runs"]] == [WHOLE, "failure"]
    assert row["displaced_under"][NOT_WHOLE] is True
    # The other order: a failure, then a cancellation after it. The failure still displaces.
    failed = {**_later("failure"), "id": 8, "created_at": "2026-01-08T00:00:00Z"}
    (row,) = _read(failed, _later(WHOLE))["observations_with_a_later_listed_run"]
    assert row["displaced_under"][NOT_WHOLE] is True


def test_an_earlier_run_another_commit_and_an_unlisted_observation_are_not_rows() -> None:
    earlier = _row(3, "c", 3, "failure")
    other_commit = _row(9, "d", 9, "failure")
    assert _read(earlier, other_commit)["observations_with_a_later_listed_run"] == []
    # An observation whose run the ledger does not list: the receipt's own check fails on it,
    # and nothing here places other runs after a run that has no row.
    ledger = {"runs": [_row(9, "c", 9, "failure")]}
    result = disp.read(ledger, {"observations": [_observed("c", 5)]})
    assert result["observations_with_a_later_listed_run"] == []


def test_two_runs_created_in_the_same_second_are_ordered_by_id_as_the_receipt_orders_them() -> None:
    same_second = {**_later("failure"), "created_at": "2026-01-05T00:00:00Z"}
    (row,) = _read(same_second)["observations_with_a_later_listed_run"]
    assert row["displaced_under"][disp.IN_FORCE] is True
    lower_id = {**same_second, "id": 4}
    assert _read(lower_id)["observations_with_a_later_listed_run"] == []


def test_the_push_that_cancelled_a_run_is_reported_and_not_required() -> None:
    cancelled = _later(WHOLE, branch="another")
    alone = _read(cancelled)["observations_with_a_later_listed_run"][0]["later_listed_runs"][0]
    assert alone["a_later_run_on_its_branch_is_listed"] is False
    pushed_again = _row(11, "e", 11, head_branch="another")
    (row,) = _read(cancelled, pushed_again)["observations_with_a_later_listed_run"]
    assert row["later_listed_runs"][0]["a_later_run_on_its_branch_is_listed"] is True
    assert row["displaced_under"][NOT_WHOLE] is False


# ---------------------------------------------------------------------------------------------
# The rule in force is the receipt's, on the committed evidence and in `fetch`
# ---------------------------------------------------------------------------------------------

LATEST = "every_observed_run_is_the_latest_listed_run_of_its_commit_that_concluded_something"
D144_COMMIT = "5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a"
D144_CANCELLED_RUN = 47183427616
W7_GREEN_COMMIT = "756faac4811a7f50c4f8a530f607fba6e2d7526e"
W7_CANCELLED_RUN = 47322406022


def _cancel_whole(root: Path, run_id: int, branch: str) -> None:
    ledger = base._ledger(root)
    (row,) = [r for r in ledger["runs"] if r["id"] == run_id]
    row["head_branch"] = branch
    for job in row["jobs"]:
        job.update(conclusion="cancelled", failed_steps=["make validate"], failed_subtarget="test")
    base._write_ledger(root, ledger)


def test_the_committed_ledger_lists_the_run_of_d144_and_the_rule_in_force_spares_it() -> None:
    """The ledger fetched again by D161 lists the cancelled run D144 described. It displaces
    the observation under the rule before D161 and under no other; the receipt's check and
    this reader's default agree that the observation stands."""
    result = disp.read(base._ledger(ROOT), base.RECEIPT)
    rows = result["observations_with_a_later_listed_run"]
    assert {r["commit"] for r in rows} == {D144_COMMIT, W7_GREEN_COMMIT}
    by_commit = {r["commit"]: r for r in rows}
    for commit, cancelled in (
        (D144_COMMIT, D144_CANCELLED_RUN),
        (W7_GREEN_COMMIT, W7_CANCELLED_RUN),
    ):
        row = by_commit[commit]
        assert row["observed_green"] is True
        (later,) = row["later_listed_runs"]
        assert (later["run_id"], later["kind"]) == (cancelled, WHOLE)
    assert later["started_by_the_observed_branch"] is False
    assert later["a_later_run_on_its_branch_is_listed"] is True
    assert row["displaced_under"] == {
        disp.IN_FORCE: False,
        OLD: True,
        NOT_WHOLE: False,
        SAME_BRANCH: False,
    }
    assert base.RECEIPT["ledger"]["checks"][LATEST] is True
    assert disp.main(["check"]) == 0
    assert disp.main(["check", "--rule", OLD]) == 1


def test_a_run_cancelled_whole_on_another_branch_fails_the_receipt_as_the_rule_in_force_says(
    tmp_path: Path,
) -> None:
    """The case of D144, planted on the committed evidence: a green observed commit, then a
    run of it started by another branch and cancelled in both jobs. The receipt's ledger check
    fails, as it does for a later failure, because no later run of that branch is listed and
    the rule in force (D161) spares the run only when one is; the two other rules would let
    the green run stand, and nothing in the receipt applies them."""
    root = base._copy(tmp_path)
    run_id = chrono._add_run_of_wave1(root, earlier=False, conclusion="cancelled")
    _cancel_whole(root, run_id, "another-branch")
    receipt = ci.build_receipt(root)
    assert base._ledger_failures(receipt) == {LATEST}
    rows = disp.read(base._ledger(root), receipt)["observations_with_a_later_listed_run"]
    # The committed ledger's own row of D144 is the other one, and it is spared.
    assert {r["commit"] for r in rows} == {base.WAVE1_HEAD, D144_COMMIT, W7_GREEN_COMMIT}
    (row,) = [r for r in rows if r["commit"] == base.WAVE1_HEAD]
    assert row["observed_green"] is True
    (later,) = row["later_listed_runs"]
    assert (later["run_id"], later["kind"]) == (run_id, WHOLE)
    assert row["displaced_under"] == {
        disp.IN_FORCE: True,
        OLD: True,
        NOT_WHOLE: False,
        SAME_BRANCH: False,
    }
    # The table names the cancelled run beside the verdict, whatever rule is chosen later.
    table_row = chrono._row(ci.render_observations_doc(receipt), base.WAVE1_HEAD)
    assert f"`{run_id}`" in table_row and "after this one" in table_row
    assert "| green |" not in table_row


@pytest.mark.parametrize("conclusion", ["cancelled", "failure", "success"])
def test_under_the_rule_in_force_the_reader_and_the_receipt_agree_on_the_committed_evidence(
    tmp_path: Path, conclusion: str
) -> None:
    for earlier in (True, False):
        root = base._copy(tmp_path / str(earlier))
        chrono._add_run_of_wave1(root, earlier=earlier, conclusion=conclusion)
        receipt = ci.build_receipt(root)
        rows = disp.read(base._ledger(root), receipt)["observations_with_a_later_listed_run"]
        displaced = any(r["displaced_under"][disp.IN_FORCE] for r in rows)
        assert displaced is (LATEST in base._ledger_failures(receipt))
        assert displaced is (not earlier)


def test_fetch_replaces_a_stored_green_run_with_a_later_run_that_was_cancelled_whole(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What the next fetch of the commit does today, and why the recording of D144 was not
    committed: the run stored is the latest listed, and a run that concluded nothing is one."""
    sha = order._pushed(repo)
    green = order._run(7, sha, "2026-01-02T00:00:00Z")
    cancelled = order._run(
        9, sha, "2026-01-03T00:00:00Z", conclusion="cancelled", head_branch="another"
    )
    jobs = {7: [order._job(71, green)], 9: [order._job(91, cancelled, conclusion="cancelled")]}
    monkeypatch.setattr(ci, "_gh", order.Api([green], jobs))
    ci.fetch(repo, sha)
    assert order._stored_run(repo, sha)["id"] == 7
    monkeypatch.setattr(ci, "_gh", order.Api([green, cancelled], jobs))
    ci.fetch(repo, sha)
    stored = order._stored_run(repo, sha)
    assert (stored["id"], stored["conclusion"]) == (9, "cancelled")
    ledger = json.loads((repo / ci.LEDGER).read_text(encoding="utf-8"))
    (row,) = [r for r in ledger["runs"] if r["id"] == 9]
    assert disp.kind_of(row) == WHOLE
    # The log of the green run is still on disk beside the cancelled one's: `fetch` removes
    # nothing, and the receipt reads only the jobs of the stored run.
    assert (repo / ci.EVIDENCE / sha / "job_71.log").is_file()


def test_check_exits_by_the_rule_named_and_a_rule_not_in_force_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = base._copy(tmp_path)
    run_id = chrono._add_run_of_wave1(root, earlier=False, conclusion="cancelled")
    _cancel_whole(root, run_id, "another-branch")
    ledger = str(root / ci.LEDGER)
    assert disp.main(["check", "--ledger", ledger]) == 1
    assert f"{run_id} {WHOLE}" in capsys.readouterr().err
    assert disp.main(["check", "--ledger", ledger, "--rule", disp.IN_FORCE]) == 1
    capsys.readouterr()
    assert disp.main(["check", "--ledger", ledger, "--rule", OLD]) == 1
    assert "not the rule in force, and no gate reads this" in capsys.readouterr().out
    for rule in (NOT_WHOLE, SAME_BRANCH):
        assert disp.main(["check", "--ledger", ledger, "--rule", rule]) == 0
        assert "not the rule in force, and no gate reads this" in capsys.readouterr().out
    assert disp.main(["check", "--ledger", str(tmp_path / "absent.json")]) == 2
    assert disp.main(["report", "--ledger", ledger]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["rule_in_force"] == disp.IN_FORCE
    assert set(report["rules"]) == EVERY
    # Under the rule before D161 the committed ledger's rows of D144 and wave 7 are displaced as well.
    assert report["n_displaced_under"] == {disp.IN_FORCE: 1, OLD: 3, NOT_WHOLE: 0, SAME_BRANCH: 0}


# ---------------------------------------------------------------------------------------------
# The weaker head state: what D144's tests do not plant
# ---------------------------------------------------------------------------------------------


def test_the_gate_passes_the_state_by_name_over_an_observation_the_ledger_displaces(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`head-status` and `head-check` read git and the observations. They do not read the
    ledger checks, so the state stands, and the gate told to accept it passes, while the green
    run it rests on is not the latest listed run of its commit. `make ci-receipt-check` is
    the gate that fails then; the two are separate commands and a tag needs both."""
    c = derived._content(repo)
    files, receipt = derived._recording([chrono._obs(c, True, 5)])
    r = base._commit(repo, files, "record")
    receipt = {**receipt, "ledger": {"checks": {LATEST: False}}}
    ledger = {"runs": [_row(5, c, 5), _row(9, c, 9, "failure")]}
    result = disp.read(ledger, receipt)
    head = disp.head(repo, receipt, result, r)
    assert head["state"] == STATE
    assert head["rests_on_the_observation_of"] == [c]
    assert head["an_observation_it_rests_on_is_displaced_under"] == dict.fromkeys(EVERY, True)
    assert head["read_by_head_check"] is False
    assert ci.head_status(repo, receipt, r)["state"] == STATE
    monkeypatch.setattr(ci, "ROOT", repo)
    monkeypatch.setattr(ci, "build_receipt", lambda _root: receipt)
    monkeypatch.setattr(ci, "render_observations_doc", lambda _receipt: "")
    (repo / ci.RECEIPT).write_text(ci.dump(receipt), encoding="utf-8")
    assert ci.main(["head-check", "--accept", STATE]) == 0
    capsys.readouterr()
    assert ci.main(["head-check"]) == 1
    packet = (ROOT / PACKET).read_text(encoding="utf-8")
    assert "`make ci-head-check` reads no ledger check" in packet


def test_the_stronger_state_rests_on_a_displaced_observation_in_the_same_way(repo: Path) -> None:
    c = derived._content(repo)
    files, receipt = derived._recording([chrono._obs(c, True, 5)], table=False)
    r = base._commit(repo, files, "record and rebuild nothing")
    result = disp.read({"runs": [_row(5, c, 5), _later(WHOLE) | {"head_sha": c}]}, receipt)
    head = disp.head(repo, receipt, result, r)
    assert head["state"] == "recording_only_since_green"
    assert head["state"] in ci.HEAD_STATES_ACCEPTED
    assert head["an_observation_it_rests_on_is_displaced_under"] == {
        disp.IN_FORCE: True,
        OLD: True,
        NOT_WHOLE: False,
        SAME_BRANCH: True,
    }


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (lambda line: line + "\r", "differs in more than the digest"),
        (lambda line: line + " ", "differs in more than the digest"),
        (lambda line: line.replace("\\\\", "\\\\ % rebuilt"), "differs in more than the digest"),
    ],
)
def test_the_receipt_row_with_the_right_digest_and_another_byte_is_content(
    repo: Path, change, why: str
) -> None:
    """The digest on the receipt's row is the right one and the row moved in one more byte: a
    carriage return, a space, a TeX comment. The comparison is of bytes, so each is content."""

    def planted(table: str, _text: str) -> str:
        lines = table.split("\n")
        (index,) = [n for n, ln in enumerate(lines) if ci._names_the_receipt(ln)]
        lines[index] = change(lines[index])
        return "\n".join(lines)

    derived._refused(derived._planted(repo, planted), why)


def test_a_table_whose_every_line_ends_in_a_carriage_return_is_content(repo: Path) -> None:
    status = derived._planted(repo, lambda table, _text: table.replace("\n", "\r\n"))
    derived._refused(status, "lines differ, not one")


def test_what_the_tree_says_of_commits_that_had_the_state_is_what_the_receipt_gives() -> None:
    """Every observed commit that had the weaker state under the receipt it held, with what
    its run then concluded. While there is none, the protocol says none has been observed and
    the packet says the state has no record to be judged by; when a recording adds one, both
    sentences have to go, and this is the test that says so."""
    chrono._commits_present()
    outcomes: dict[str, bool] = {}
    for sha, obs in base.OBSERVATIONS.items():
        held = chrono._receipt_committed_at(sha)
        if held is None or "observations" not in held:
            continue
        if not all("green_on_every_matrix_interpreter" in o for o in held["observations"]):
            continue
        if ci.head_status(ROOT, held, sha)["state"] == STATE:
            outcomes[sha] = obs["green_on_every_matrix_interpreter"]
    protocol = (ROOT / "docs/CI_RECEIPT.md").read_text(encoding="utf-8")
    packet = (ROOT / PACKET).read_text(encoding="utf-8")
    none_yet = "no commit that had it has been observed yet"
    no_record = "No commit that had the state has an observation in this tree"
    assert (none_yet in protocol) is (not outcomes), sorted(outcomes)
    assert (no_record in packet) is (not outcomes), sorted(outcomes)
    # The one commit made under the rule is in the history and is not an observation.
    derived._in_this_clone(derived.RECORDED_UNDER_THE_RULE)
    assert (derived.RECORDED_UNDER_THE_RULE in base.OBSERVATIONS) is (
        derived.RECORDED_UNDER_THE_RULE in outcomes
    )


# ---------------------------------------------------------------------------------------------
# The packet and the issue decide nothing
# ---------------------------------------------------------------------------------------------


def test_the_packet_names_every_rule_kind_and_state_and_chooses_none() -> None:
    packet = (ROOT / PACKET).read_text(encoding="utf-8")
    for name in (*disp.RULES, *disp.KINDS, *ci.HEAD_STATES):
        assert f"`{name}`" in packet, name
    assert "scripts/ci_run_displacement.py" in packet
    assert "tests/test_ci_run_displacement.py" in packet
    assert "Nothing in this file is decided" in packet
    # The accepted states are the ones of D103 and D122. The displacement rule was the one of
    # D103 and D122 when D163 was written; D161, a sibling entry, narrowed the ledger check,
    # and the integration set the two side by side (D172). D163 moved neither.
    assert set(ci.HEAD_STATES_ACCEPTED) == {"observed_green", "recording_only_since_green"}
    assert disp.IN_FORCE == "latest_listed_run_that_concluded_something"
    assert disp.BEFORE_D161 == OLD
    assert f"`{disp.IN_FORCE}` is the rule in force" in packet


def test_issue_16_and_the_protocol_point_at_the_packet_and_leave_the_questions_open() -> None:
    section = base._issue_16()
    protocol = (ROOT / "docs/CI_RECEIPT.md").read_text(encoding="utf-8")
    for text in (section, protocol):
        assert "D163" in text
        assert f"`{PACKET}`" in text
        assert "scripts/ci_run_displacement.py" in text
    assert "tests/test_ci_run_displacement.py" in section
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    (heading,) = [ln for ln in decisions.splitlines() if ln.startswith("## ") and "D163:" in ln]
    assert "Nothing Is Chosen" in heading
