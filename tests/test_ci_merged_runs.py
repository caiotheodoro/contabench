"""Every hosted run in merged history that did not pass is observed or justified (D143).

D104 and D121 each held one wave's range with a test that named the range, and the pattern
they repaired came back one wave later both times. `scripts/ci_merged_runs.py` reads no
range: the history of `HEAD`, the ledger, the receipt and a typed file of reasons. The tests
here hold the committed tree to it, hold the wave-6 range by name as the two earlier tests
hold theirs, and plant each way the rule could be met without being true.

No test here builds an item of `test_frozen`, calls a model, reads a key or uses the network.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
from history import missing_history

ROOT = Path(__file__).resolve().parents[1]
WAVE5_HEAD = "4bd99c13986844de93c5f55ecf54e6214fbd3313"
WAVE6_HEAD = "5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a"
# Commits merged in wave 6 with a hosted run in which a job failed. The first four are the
# wave-6 verifier's; `44249af` is a run that concluded `cancelled` after one of its two jobs
# had failed; `b49374f` is the pushed head D136 and D138 recorded.
FAILED_IN_WAVE6_HISTORY = {
    "857c5bd66c57be8f591f006b1a6ac4359634dbf4",
    "d29e8819ea34e80ffcad686921f5c31c282183df",
    "44249aff2553638a7f6e20ee867cb7c3d3552b88",
    "2bb1537a2052b6ac1e834b201e628b3fee695cc7",
    "ceb923ca8605576b509e3aca500e06e582cc9ccb",
    "b49374f1eb180fc448d5b31dc7d1046c5a8ae835",
}
# Runs of that range that were cancelled with no job failed: superseded by the next push.
CANCELLED_IN_WAVE6_HISTORY = {
    "feeff48bf3b6dd7d5d2e94be358f4fbcf94eb7b4",
    "2cff9a7f36a9ad2ceec503fdd3e7ce2d24e19232",
}


def _script():
    spec = importlib.util.spec_from_file_location(
        "_ci_merged_runs", ROOT / "scripts" / "ci_merged_runs.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mr = _script()


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


def _json(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def _json_at_commit(commit: str, rel: str):
    return json.loads(
        subprocess.run(
            ["git", "show", f"{commit}:{rel}"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )


def _needs_history(*shas: str) -> None:
    if not (ROOT / ".git").exists():
        # A source export or a named-defect copy has no history (D136).
        pytest.skip("no git history in this copy")
    if _git("rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        missing_history("this clone is shallow")
    for sha in shas:
        if _git("cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            missing_history(f"{sha[:7]} is not in this clone")


# --- the committed tree ----------------------------------------------------------------------


def test_every_run_in_the_history_of_head_that_did_not_pass_is_observed_or_justified() -> None:
    _needs_history()
    result = mr.read(ROOT)
    assert result["problems"] == []
    assert result["rows"], "the ledger lists no run of a merged commit that did not pass"
    assert {row["state"] for row in result["rows"]} <= {"observed", "justified"}
    # A run in which a job failed, later than the first observation, has no kind to be
    # justified by: it can only be an observation.
    claims = {
        (c["run_id"], c["head_sha"], c["claimed_conclusion"])
        for c in _json(mr.PROSE_CLAIMS)["claims"]
    }
    for row in result["rows"]:
        if row["state"] == "justified":
            assert row["kind"] in mr.KINDS
            if row["kind"] == "disclosed_until_first_green_descendant":
                assert (row["run_id"], row["head_sha"], row["conclusion"]) in claims
            else:
                assert (
                    row["conclusion"] == "cancelled"
                    or row["kind"] == "before_the_first_observation"
                )


def test_the_failed_runs_of_wave_6_are_observations_answered_by_a_green_descendant() -> None:
    """The wave-6 range by name, as D104's and D121's tests hold theirs. Read from the ledger
    and git: the commits between the wave-5 and the wave-6 head with a run that did not
    conclude `success` are these, the ones with a failed job are observations that are not
    green, and each has a green observation of a commit that descends from it."""
    _needs_history(WAVE5_HEAD, WAVE6_HEAD)
    merged = set(_git("rev-list", f"{WAVE5_HEAD}..{WAVE6_HEAD}").stdout.split())
    ledger = _json(mr.LEDGER)
    not_success = {
        run["head_sha"]
        for run in ledger["runs"]
        if run["head_sha"] in merged and run["conclusion"] not in ("success", None)
    }
    # D161: the wave-6 head itself has a second, cancelled run on another branch, listed after
    # its observed green one and justified; it is held in tests/test_ci_ledger_freshness.py.
    assert not_success - {WAVE6_HEAD} == FAILED_IN_WAVE6_HISTORY | CANCELLED_IN_WAVE6_HISTORY
    with_failed_job = {
        run["head_sha"]
        for run in ledger["runs"]
        if run["head_sha"] in merged
        and any(
            job["conclusion"] not in ("success", "cancelled", "skipped", None)
            for job in run["jobs"]
        )
    }
    assert with_failed_job == FAILED_IN_WAVE6_HISTORY
    receipt = _json(mr.RECEIPT)
    observed = {obs["commit"]: obs for obs in receipt["observations"]}
    green = [sha for sha, obs in observed.items() if obs["green_on_every_matrix_interpreter"]]
    for sha in sorted(FAILED_IN_WAVE6_HISTORY):
        assert sha in observed, f"{sha[:7]} failed hosted CI and is a ledger row only"
        assert observed[sha]["green_on_every_matrix_interpreter"] is False
        assert any(
            _git("merge-base", "--is-ancestor", sha, other).returncode == 0 for other in green
        ), f"{sha[:7]} has no green observed descendant"
    # D288 read failure progress markers in the cancelled logs, so the permanent kind no
    # longer holds; D289 observed both runs exactly. They are observations that are not green.
    # D290: an observation is a stricter state than a justification, so D289's inversion of
    # the membership assertion is a semantics correction, not a gate reversal — but the
    # correction is only complete if nothing the permanent kind carried is dropped. The
    # kind existed because each run was superseded and answered by later green work, and
    # the displacement evidence is the failure signal read in the cancelled logs; both are
    # held here exactly, so the stricter state cannot silently go soft.
    for sha in CANCELLED_IN_WAVE6_HISTORY:
        assert sha in observed, f"{sha[:7]} is a ledger row only, not an exact observation"
        assert observed[sha]["green_on_every_matrix_interpreter"] is False
        assert observed[sha]["run"]["conclusion"] == "cancelled"
        # The displacement evidence is preserved, not paraphrased: at least one cancelled
        # job of each run carries the pytest failure progress markers whose reading retired
        # the permanent kind (D288), and no job of either is called green.
        assert observed[sha]["jobs"], f"{sha[:7]} observation carries no job"
        assert any(
            mr.job_failure_signal_read(job.get("failure") or {}) for job in observed[sha]["jobs"]
        ), f"{sha[:7]} observation lost the failure progress markers that displaced its kind"
        assert not any(job["green"] for job in observed[sha]["jobs"])
        # What the justification excused, the observation must still answer: each cancelled
        # commit is answered by a green observation of a strict descendant, exactly as the
        # failed runs of the same range are.
        assert any(
            _git("merge-base", "--is-ancestor", sha, other).returncode == 0 for other in green
        ), f"{sha[:7]} has no green observed descendant"
    assert receipt["all_observations_green"] is False


def test_issue_16_and_the_entry_name_each_commit_and_do_not_call_the_history_green() -> None:
    issues = (ROOT / "ISSUES.md").read_text(encoding="utf-8")
    start = issues.index("\n## 16. ")
    section = issues[start : issues.index("\n## ", start + 1)]
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    (heading,) = [ln for ln in decisions.splitlines() if ln.startswith("## ") and "D143:" in ln]
    entry = decisions[decisions.index(heading) :]
    for sha in FAILED_IN_WAVE6_HISTORY | CANCELLED_IN_WAVE6_HISTORY:
        assert f"`{sha[:7]}`" in section, sha
        assert f"`{sha[:7]}`" in entry, sha
    assert "scripts/ci_merged_runs.py" in section and "D143" in section
    protocol = (ROOT / "docs/CI_RECEIPT.md").read_text(encoding="utf-8")
    assert "make ci-merged-runs-check" in protocol
    assert "conversion-plan" in protocol
    assert "--red-run-id" in protocol and "--green-run-id" in protocol
    assert "Never amend or rewrite history" in protocol
    for kind in mr.KINDS:
        assert f"`{kind}`" in protocol


# --- the rule, planted -----------------------------------------------------------------------


def _fixture():
    """A ledger of four runs on a history a -> b -> c -> d, in memory."""

    def run(run_id, sha, conclusion, created, branch="lane", jobs=None):
        return {
            "id": run_id,
            "head_sha": sha,
            "head_branch": branch,
            "conclusion": conclusion,
            "created_at": created,
            "jobs": jobs
            if jobs is not None
            else [{"name": "validate (3.12)", "conclusion": conclusion, "failed_tests": []}],
        }

    ledger = {
        "runs": [
            run(1, "a", "failure", "2026-01-01T00:00:00Z"),
            run(2, "b", "success", "2026-01-02T00:00:00Z", branch="main"),
            run(3, "c", "cancelled", "2026-01-03T00:00:00Z"),
            run(4, "d", "failure", "2026-01-04T00:00:00Z"),
            run(5, "d2", "success", "2026-01-05T00:00:00Z"),
        ]
    }
    receipt = {
        "observations": [
            {
                "commit": "b",
                "green_on_every_matrix_interpreter": True,
                "run": {"id": 2, "created_at": "2026-01-02T00:00:00Z"},
            },
            {
                "commit": "d",
                "green_on_every_matrix_interpreter": False,
                "run": {"id": 4, "created_at": "2026-01-04T00:00:00Z"},
            },
        ]
    }
    given = {
        "justifications": [
            {
                "run_id": 1,
                "head_sha": "a",
                "conclusion": "failure",
                "kind": "before_the_first_observation",
                "stated_in": "D001",
            },
            {
                "run_id": 3,
                "head_sha": "c",
                "conclusion": "cancelled",
                "kind": "cancelled_before_any_job_failed",
                "stated_in": "D001",
            },
        ]
    }
    history = {"a": {"a"}, "b": {"a", "b"}, "c": {"a", "b", "c"}, "d": {"a", "b", "c", "d"}}
    return ledger, receipt, given, history


def _cover(ledger, receipt, given, history, decisions=frozenset({"D001"})):
    return mr.coverage(ledger, receipt, given, history["d"], history.__getitem__, set(decisions))


def test_the_fixture_is_covered_and_a_run_outside_the_history_is_not_read() -> None:
    result = _cover(*_fixture())
    assert result["problems"] == []
    assert [(r["run_id"], r["state"]) for r in result["rows"]] == [
        (1, "justified"),
        (3, "justified"),
        (4, "observed"),
    ]


def _drop_the_justification_of_the_failure(ledger, receipt, given, history):
    given["justifications"] = given["justifications"][1:]


def _drop_the_observation_of_the_failure(ledger, receipt, given, history):
    receipt["observations"] = receipt["observations"][:1]


def _justify_a_later_failure_as_early(ledger, receipt, given, history):
    receipt["observations"] = receipt["observations"][:1]
    given["justifications"].append(
        {
            "run_id": 4,
            "head_sha": "d",
            "conclusion": "failure",
            "kind": "before_the_first_observation",
            "stated_in": "D001",
        }
    )


def _justify_a_failure_as_a_cancellation(ledger, receipt, given, history):
    given["justifications"][0]["kind"] = "cancelled_before_any_job_failed"


def _a_job_of_the_cancelled_run_failed(ledger, receipt, given, history):
    ledger["runs"][2]["jobs"].append(
        {"name": "validate (3.15)", "conclusion": "failure", "failed_tests": ["tests/t.py::t"]}
    )


def _a_cancelled_job_has_failure_progress(ledger, receipt, given, history):
    ledger["runs"][2]["jobs"][0]["pytest_progress"] = {
        ".": 10,
        "s": 0,
        "F": 1,
        "E": 0,
        "x": 0,
        "X": 0,
    }


def _the_cancelled_run_was_the_last_on_its_branch(ledger, receipt, given, history):
    ledger["runs"] = ledger["runs"][:3]
    receipt["observations"] = receipt["observations"][:1]


def _the_first_observation_is_not_green(ledger, receipt, given, history):
    receipt["observations"][0]["green_on_every_matrix_interpreter"] = False


def _the_first_observation_does_not_descend_from_the_run(ledger, receipt, given, history):
    history["b"] = {"b"}


def _a_kind_the_script_does_not_know(ledger, receipt, given, history):
    given["justifications"][0]["kind"] = "not_worth_recording"


def _the_row_states_another_conclusion(ledger, receipt, given, history):
    given["justifications"][1]["conclusion"] = "failure"


def _the_row_states_another_commit(ledger, receipt, given, history):
    given["justifications"][1]["head_sha"] = "b"


def _the_row_names_no_entry(ledger, receipt, given, history):
    given["justifications"][0]["stated_in"] = "the integrator's hand-off"


def _the_row_names_an_entry_that_does_not_exist(ledger, receipt, given, history):
    given["justifications"][0]["stated_in"] = "D002"


def _an_observed_run_is_also_justified(ledger, receipt, given, history):
    given["justifications"].append(
        {
            "run_id": 4,
            "head_sha": "d",
            "conclusion": "failure",
            "kind": "before_the_first_observation",
            "stated_in": "D001",
        }
    )


def _a_justified_run_is_not_listed(ledger, receipt, given, history):
    given["justifications"].append(
        {
            "run_id": 99,
            "head_sha": "a",
            "conclusion": "failure",
            "kind": "before_the_first_observation",
            "stated_in": "D001",
        }
    )


def _a_green_run_is_justified(ledger, receipt, given, history):
    given["justifications"].append(
        {
            "run_id": 2,
            "head_sha": "b",
            "conclusion": "success",
            "kind": "before_the_first_observation",
            "stated_in": "D001",
        }
    )


def _a_run_is_justified_twice(ledger, receipt, given, history):
    given["justifications"].append(dict(given["justifications"][0]))


@pytest.mark.parametrize(
    "plant",
    [
        _drop_the_justification_of_the_failure,
        _drop_the_observation_of_the_failure,
        _justify_a_later_failure_as_early,
        _justify_a_failure_as_a_cancellation,
        _a_job_of_the_cancelled_run_failed,
        _a_cancelled_job_has_failure_progress,
        _the_cancelled_run_was_the_last_on_its_branch,
        _the_first_observation_is_not_green,
        _the_first_observation_does_not_descend_from_the_run,
        _a_kind_the_script_does_not_know,
        _the_row_states_another_conclusion,
        _the_row_states_another_commit,
        _the_row_names_no_entry,
        _the_row_names_an_entry_that_does_not_exist,
        _an_observed_run_is_also_justified,
        _a_justified_run_is_not_listed,
        _a_green_run_is_justified,
        _a_run_is_justified_twice,
    ],
    ids=lambda plant: plant.__name__.lstrip("_"),
)
def test_each_way_of_meeting_the_rule_without_it_being_true_is_a_problem(plant) -> None:
    ledger, receipt, given, history = copy.deepcopy(_fixture())
    plant(ledger, receipt, given, history)
    assert _cover(ledger, receipt, given, history)["problems"], plant.__name__


def test_a_disclosed_failure_is_only_a_temporary_row_until_a_green_descendant() -> None:
    """The bridge is recording-order debt: it holds before the green descendant exists and
    expires exactly when that observation is present."""
    ledger, receipt, given, history = copy.deepcopy(_fixture())
    receipt["observations"] = receipt["observations"][:1]
    given["justifications"].append(
        {
            "run_id": 4,
            "head_sha": "d",
            "conclusion": "failure",
            "kind": "disclosed_until_first_green_descendant",
            "stated_in": "D001",
        }
    )
    claims = {"claims": [{"run_id": 4, "head_sha": "d", "claimed_conclusion": "failure"}]}
    args = (ledger, receipt, given, history["d"], history.__getitem__, {"D001"})
    result = mr.coverage(*args, claims=claims)
    assert result["problems"] == []
    assert (4, "justified") in [(r["run_id"], r["state"]) for r in result["rows"]]

    receipt["observations"].append(
        {
            "commit": "e",
            "green_on_every_matrix_interpreter": True,
            "run": {"id": 5, "created_at": "2026-01-05T00:00:00Z"},
        }
    )
    history["e"] = {"a", "b", "c", "d", "e"}
    result = mr.coverage(*args, claims=claims)
    assert any("green observed descendant exists" in p for p in result["problems"])

    claims["claims"] = []
    result = mr.coverage(*args, claims=claims)
    assert any("not disclosed in prose_claims.json" in p for p in result["problems"])


def test_a_green_run_of_the_same_commit_is_not_a_descendant_answer() -> None:
    """The strict red/green rule does not let one commit answer its own red run."""
    ledger, receipt, given, history = copy.deepcopy(_fixture())
    receipt["observations"] = [
        {
            "commit": "d",
            "green_on_every_matrix_interpreter": True,
            "run": {"id": 5, "created_at": "2026-01-05T00:00:00Z"},
        }
    ]
    given["justifications"].append(
        {
            "run_id": 4,
            "head_sha": "d",
            "conclusion": "failure",
            "kind": "disclosed_until_first_green_descendant",
            "stated_in": "D001",
        }
    )
    claims = {"claims": [{"run_id": 4, "head_sha": "d", "claimed_conclusion": "failure"}]}
    args = (ledger, receipt, given, history["d"], history.__getitem__, {"D001"})
    result = mr.coverage(*args, claims=claims)
    assert result["problems"] == []

    rewritten = mr.rewrite_temporary_justifications(
        ledger, receipt, given, history.__getitem__, claims
    )
    assert rewritten["problems"] == []


def test_a_run_that_has_not_concluded_and_a_commit_that_is_not_merged_are_not_rows() -> None:
    ledger, receipt, given, history = _fixture()
    ledger["runs"].append(
        {
            "id": 6,
            "head_sha": "d",
            "head_branch": "lane",
            "conclusion": None,
            "created_at": "2026-01-06T00:00:00Z",
            "jobs": [],
        }
    )
    ledger["runs"].append(
        {
            "id": 7,
            "head_sha": "unmerged",
            "head_branch": "other",
            "conclusion": "failure",
            "created_at": "2026-01-07T00:00:00Z",
            "jobs": [],
        }
    )
    result = _cover(ledger, receipt, given, history)
    assert result["problems"] == []
    assert {r["run_id"] for r in result["rows"]} == {1, 3, 4}


def test_the_committed_file_uses_no_permanent_kind_for_a_failed_run_after_the_first_observation() -> (
    None
):
    """Read without git: of the committed rows, a `before_the_first_observation` row is of a
    run created before the earliest observed run; a whole-cancelled row is of a run in which
    every job was cancelled; and the only rows that may name a failure are temporary rows whose
    same run, commit and conclusion are already disclosed as prose claims. Their expiry once a
    green descendant exists is planted in memory above and enforced by the script."""
    ledger = {run["id"]: run for run in _json(mr.LEDGER)["runs"]}
    receipt = _json(mr.RECEIPT)
    claims = {
        (c["run_id"], c["head_sha"], c["claimed_conclusion"])
        for c in _json(mr.PROSE_CLAIMS)["claims"]
    }
    first = min(o["run"]["created_at"] for o in receipt["observations"])
    rows = _json(mr.JUSTIFICATIONS)["justifications"]
    assert rows
    for row in rows:
        run = ledger[row["run_id"]]
        if row["kind"] == "before_the_first_observation":
            assert run["created_at"] < first
        elif row["kind"] == "cancelled_before_any_job_failed":
            assert {job["conclusion"] for job in run["jobs"]} == {"cancelled"}
            assert not any(mr.job_failure_signal_read(job) for job in run["jobs"])
        else:
            assert row["kind"] == "disclosed_until_first_green_descendant"
            assert (row["run_id"], row["head_sha"], row["conclusion"]) in claims


def test_the_conversion_plan_names_the_exact_fetch_and_the_expiry_step() -> None:
    """The conversion path is staged: before a green observed descendant there is nothing to
    do; after it, an unrecorded failure is fetched by exact run id; once that exact observation
    is present the temporary row is removed. The guidance separates evidence from the ledger."""
    ledger, receipt, given, history = copy.deepcopy(_fixture())
    receipt["observations"] = receipt["observations"][:1]
    given["justifications"].append(
        {
            "run_id": 4,
            "head_sha": "d",
            "conclusion": "failure",
            "kind": "disclosed_until_first_green_descendant",
            "stated_in": "D001",
        }
    )
    claims = {"claims": [{"run_id": 4, "head_sha": "d", "claimed_conclusion": "failure"}]}

    def plan():
        return mr.conversion_plan(ledger, receipt, given, history["d"], history.__getitem__, claims)

    (row,) = [r for r in plan()["temporary_rows"] if r["run_id"] == 4]
    assert row["state"] == "waiting_for_a_green_observed_descendant"
    assert row["fetch_command"] is None

    receipt["observations"].append(
        {
            "commit": "e",
            "green_on_every_matrix_interpreter": True,
            "run": {"id": 5, "created_at": "2026-01-05T00:00:00Z"},
        }
    )
    history["e"] = {"a", "b", "c", "d", "e"}
    result = plan()
    (row,) = [r for r in result["temporary_rows"] if r["run_id"] == 4]
    assert row["state"] == "expired_and_observation_missing"
    assert row["fetch_command"] == (
        "python scripts/ci_receipt.py pair-fetch --red-sha d --red-run-id 4 "
        "--green-sha e --green-run-id 5"
    )
    assert "pair-fetch reads the exact red run" in result["ledger_refetch_guidance"]
    assert "never treat the refreshed ledger as a log" in result["ledger_refetch_guidance"]
    assert "descendant" in result["self_observation_guard"]

    receipt["observations"].append(
        {
            "commit": "d",
            "green_on_every_matrix_interpreter": False,
            "run": {"id": 4, "created_at": "2026-01-04T00:00:00Z"},
        }
    )
    (row,) = [r for r in plan()["temporary_rows"] if r["run_id"] == 4]
    assert row["state"] == "expired_and_observed"
    assert "remove the temporary row" in row["action"]


def test_the_conversion_plan_keeps_an_unledgered_exact_claim_visible() -> None:
    """A run created after ledger.fetched_at is not made a ledger row by hand. Its exact claim
    still appears in the conversion plan: waiting before a green observed descendant, exact
    fetch plus ledger refresh after one."""
    ledger, receipt, given, history = copy.deepcopy(_fixture())
    claims = {
        "claims": [
            {
                "run_id": 99,
                "head_sha": "d",
                "claimed_conclusion": "failure",
                "claimed_in": "D001",
            }
        ]
    }

    def plan():
        return mr.conversion_plan(ledger, receipt, given, history["d"], history.__getitem__, claims)

    (row,) = plan()["claimed_outside_ledger_rows"]
    assert row["state"] == "waiting_for_a_green_observed_descendant_and_ledger_refresh"
    assert row["fetch_command"] is None
    assert "not a ledger row, log or observation" in row["action"]

    receipt["observations"].append(
        {
            "commit": "e",
            "green_on_every_matrix_interpreter": True,
            "run": {"id": 5, "created_at": "2026-01-05T00:00:00Z"},
        }
    )
    history["e"] = {"a", "b", "c", "d", "e"}
    result = plan()
    (row,) = result["claimed_outside_ledger_rows"]
    assert row["state"] == "expired_unledgered_observation_missing"
    assert row["fetch_command"] == (
        "python scripts/ci_receipt.py pair-fetch --red-sha d --red-run-id 99 "
        "--green-sha e --green-run-id 5"
    )
    assert result["n_expired_unledgered_observation_missing"] == 1
    assert "refresh the ledger in the same recording commit" in row["action"]


def test_the_conversion_plan_keeps_a_newly_ledgered_unjustified_run_visible() -> None:
    """When a later ledger refresh turns an unledgered claim into a row before any temporary
    justification could exist, the exact red run remains in the conversion plan rather than
    becoming only an unexplained coverage failure."""
    ledger, receipt, given, history = copy.deepcopy(_fixture())
    receipt["observations"] = receipt["observations"][:1]
    claims = {"claims": []}

    def plan():
        return mr.conversion_plan(ledger, receipt, given, history["d"], history.__getitem__, claims)

    result = plan()
    (row,) = [r for r in result["unjustified_ledger_rows"] if r["run_id"] == 4]
    assert row["state"] == "unjustified_waiting_for_a_green_observed_descendant"
    assert row["fetch_command"] is None
    assert result["n_unjustified_ledger_rows"] == 1

    receipt["observations"].append(
        {
            "commit": "e",
            "green_on_every_matrix_interpreter": True,
            "run": {"id": 5, "created_at": "2026-01-05T00:00:00Z"},
        }
    )
    history["e"] = {"a", "b", "c", "d", "e"}
    result = plan()
    (row,) = result["unjustified_ledger_rows"]
    assert row["state"] == "unjustified_observation_missing"
    assert row["fetch_command"] == (
        "python scripts/ci_receipt.py pair-fetch --red-sha d --red-run-id 4 "
        "--green-sha e --green-run-id 5"
    )
    assert "permanent kind" in row["action"]


def test_the_conversion_plan_can_convert_a_whole_cancellation_to_a_permanent_kind() -> None:
    ledger, receipt, given, history = copy.deepcopy(_fixture())
    given["justifications"][1]["kind"] = "disclosed_until_first_green_descendant"
    claims = {"claims": [{"run_id": 3, "head_sha": "c", "claimed_conclusion": "cancelled"}]}
    receipt["observations"].append(
        {
            "commit": "e",
            "green_on_every_matrix_interpreter": True,
            "run": {"id": 5, "created_at": "2026-01-05T00:00:00Z"},
        }
    )
    history["e"] = {"a", "b", "c", "d", "e"}
    result = mr.conversion_plan(ledger, receipt, given, history["d"], history.__getitem__, claims)
    (row,) = [r for r in result["temporary_rows"] if r["run_id"] == 3]
    assert row["state"] == "expired_and_permanent_kind_available"
    assert row["fetch_command"] is None


def test_the_wave12_green_candidate_conversion_plan_covers_every_temporary_row_exactly() -> None:
    """The fixed pre-conversion debt by name: pre-wave-13 rows answered by the wave-12
    candidate are exact, later wave-13/wave-14/wave-15 rows are not answered by it, and the
    candidate is never self-evidence. The input is the immutable wave-16 content commit, not
    the post-conversion working state."""
    green = "2320a6dffd7be64e7a3c562e557034a5428a214c"
    _needs_history(green, "09504a5c420927b59f2000d2eb93161a2885635e")
    cache = {}

    def merged_into(sha: str):
        if sha not in cache:
            cache[sha] = set(_git("rev-list", sha).stdout.split())
        return cache[sha]

    pre = "09504a5c420927b59f2000d2eb93161a2885635e"
    result = mr.conversion_candidates(
        _json_at_commit(pre, mr.LEDGER),
        _json_at_commit(pre, mr.RECEIPT),
        _json_at_commit(pre, mr.JUSTIFICATIONS),
        merged_into("HEAD"),
        merged_into,
        _json_at_commit(pre, mr.PROSE_CLAIMS),
        green,
        47666025729,
    )
    assert result["n_rows"] == 67
    assert result["n_exact_fetch_required"] == 33
    assert result["n_permanent_cancellation_kind_available"] == 0
    later_not_answered = {
        47671726041,
        47671871545,
        47672325215,
        47674027549,
        47675292161,
        47679986516,
        47684497671,
        47688612071,
        47689901615,
        47690584196,
        47691211810,
        47691602468,
        47692152008,
        47700441223,
        47706642379,
        47713778590,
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
        47742604010,
        47742091503,
        47742892901,
        47742445436,
        47742979919,
        47742665896,
        47743655282,
        47746173541,
    }
    states_by_id = {row["run_id"]: row["state"] for row in result["rows"]}
    assert {run_id: states_by_id[run_id] for run_id in sorted(later_not_answered)} == {
        run_id: "not_answered_by_this_green_descendant" for run_id in later_not_answered
    }
    assert result["green_candidate"]["sha"] == green
    assert result["green_candidate"]["run_id"] == 47666025729
    assert "impossible" in result["green_candidate"]["self_evidence"]
    command = result["fetch_command"]
    assert command is not None and command.startswith(
        "python scripts/ci_receipt.py conversion-fetch "
    )
    for run_id in (47641496560, 47656872124):
        assert f":{run_id}" in command
    assert "--green-run-id 47666025729" in command
    green_rows = {row["run_id"]: row for row in result["ancestor_green_rows"]}
    assert green_rows[47666025729]["state"] == "answering_green_candidate"
    assert green_rows[47272772920]["state"] == "exact_observation_present"
    assert result["n_ancestor_green_exact_fetch_required"] == 0
    assert {
        "head_sha": "810ce96b5e45ed9538c154b4147c4f473870d6c7",
        "run_ids": [47624695306, 47627726887],
    } in result["same_commit_groups"]
    states = {row["run_id"]: row["state"] for row in result["rows"]}
    assert states[47641496560] == "exact_fetch_required"
    assert states[47656872124] == "exact_fetch_required"


def test_conversion_rewrite_removes_only_exact_rows_and_converts_only_permanent_cancellations() -> (
    None
):
    ledger, receipt, given, history = copy.deepcopy(_fixture())
    claims = {
        "claims": [
            {"run_id": 3, "head_sha": "c", "claimed_conclusion": "cancelled"},
            {"run_id": 4, "head_sha": "d", "claimed_conclusion": "failure"},
        ]
    }
    given["justifications"] = [
        {
            "run_id": 3,
            "head_sha": "c",
            "conclusion": "cancelled",
            "kind": "disclosed_until_first_green_descendant",
            "stated_in": "D001",
        },
        {
            "run_id": 4,
            "head_sha": "d",
            "conclusion": "failure",
            "kind": "disclosed_until_first_green_descendant",
            "stated_in": "D001",
        },
    ]
    result = mr.rewrite_temporary_justifications(
        ledger, receipt, given, history.__getitem__, claims
    )
    assert result["problems"] == []
    assert result["changed"] is True
    assert {row["run_id"] for row in result["rewritten"]["justifications"]} == {3}
    assert result["rewritten"]["justifications"][0]["kind"] == "cancelled_before_any_job_failed"
    assert {row["run_id"]: row["action"] for row in result["actions"]} == {
        3: "replace_with_cancelled_before_any_job_failed",
        4: "remove_temporary_row_exact_observation_present",
    }
    assert result["prose_claims_preserved"] is True


def test_conversion_rewrite_refuses_an_expired_row_that_is_still_missing() -> None:
    ledger, receipt, given, history = copy.deepcopy(_fixture())
    claims = {"claims": [{"run_id": 1, "head_sha": "a", "claimed_conclusion": "failure"}]}
    given["justifications"] = [
        {
            "run_id": 1,
            "head_sha": "a",
            "conclusion": "failure",
            "kind": "disclosed_until_first_green_descendant",
            "stated_in": "D001",
        }
    ]
    result = mr.rewrite_temporary_justifications(
        ledger, receipt, given, history.__getitem__, claims
    )
    assert result["changed"] is False
    assert result["problems"] == [
        "run 1 is expired temporary debt but is neither exact evidence nor covered by the permanent cancellation kind"
    ]
    assert result["rewritten"]["justifications"] == given["justifications"]


def test_the_wave8_typed_claims_are_converted_on_this_descendant() -> None:
    """W8-N3 by name: the eight rows that were temporary under D173 are now exact
    observations answered by the green observation of the wave-8 integration head; the two
    whole cancellations are permanent rows; no temporary row remains."""
    green_head = "98fff1a9e2720afa936178eb85386b2e40c16b3e"
    _needs_history(green_head)
    receipt = _json(mr.RECEIPT)
    observations = {o["run"]["id"]: o for o in receipt["observations"]}
    assert green_head in {o["commit"] for o in receipt["observations"]}
    head = next(o for o in receipt["observations"] if o["commit"] == green_head)
    assert head["run"]["id"] == 47570708230
    assert head["green_on_every_matrix_interpreter"] is True
    assert any(
        row["run_id"] == 47565956269 and row["conclusion"] == "success"
        for row in head["ledger_row"]["other_listed_runs_of_this_commit"]
    )

    claims = {
        c["run_id"]: c
        for c in _json(mr.PROSE_CLAIMS)["claims"]
        if c["claimed_in"] == "DECISIONS.md D173"
    }
    expected_observed = {
        47322374943,
        47322377605,
        47322388942,
        47322409736,
        47322411866,
        47322440483,
        47322472509,
        47328197940,
    }
    expected_permanent = {47318901135, 47322406022}
    assert set(claims) == expected_observed | expected_permanent
    for run_id in expected_observed:
        claim = claims[run_id]
        assert run_id in observations
        obs = observations[run_id]
        assert obs["commit"] == claim["head_sha"]
        assert obs["run"]["conclusion"] == claim["claimed_conclusion"]
        assert obs["green_on_every_matrix_interpreter"] is False
        assert _git("merge-base", "--is-ancestor", obs["commit"], green_head).returncode == 0

    rows = _json(mr.JUSTIFICATIONS)["justifications"]
    # The D173 temporary rows of the wave-8 commits are all converted; none of those commits
    # may be a temporary row. The lane version of this test asserted no temporary row existed
    # at all, which was true of its tree but is not a property the protocol promises: D187
    # legitimately carries new temporary rows for the red wave-9 head and the lane-branch runs
    # the refreshed ledger exposed, because disclosing a red run before its green descendant
    # exists is exactly what the temporary kind is for.
    wave8_commits = {
        claims[run_id]["head_sha"] for run_id in expected_observed | expected_permanent
    }
    assert not [
        r
        for r in rows
        if r["kind"] == "disclosed_until_first_green_descendant" and r["head_sha"] in wave8_commits
    ]
    permanent = {r["run_id"]: r for r in rows if r["run_id"] in expected_permanent}
    assert set(permanent) == expected_permanent
    assert {r["kind"] for r in permanent.values()} == {"cancelled_before_any_job_failed"}
    assert not expected_permanent & set(observations)
