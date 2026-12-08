"""The CI receipt (DECISIONS.md D062, D091): `data/manifests/ci_receipt.json` and its evidence.

Everything here is offline. The receipt is rebuilt from the committed evidence and compared byte
for byte, each way a run can fail to be green is planted in a copy, and the prose that closes
issue 16 is held to the receipt. From D091 an observation may be not green, so the tests also
plant each way the receipt could say more than its evidence: a ledger that disagrees with a
stored run, a sentence about a run that the record contradicts, a commit passed off as observed
because its parent was. No test calls the GitHub API, a model, or builds a split.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from history import missing_history

ROOT = Path(__file__).resolve().parents[1]
WAVE1_HEAD = "f0e8fd4440b5dd47927a08315e06465fb64a9b18"
# The commit of D086: hosted CI failed on it (D087). Recorded as an observation from D091.
RED_HEAD = "1c7a66dad4015b0e71352b87115941a2df26ab1f"
RED_RUN = 46973804236
# The commit of D087, which repaired it and was observed green.
REPAIR_HEAD = "d929806ebb10a781f1799f63fdb3f5179aeae43e"
LATEST_RUN_CHECK = (
    "every_observed_run_is_the_latest_listed_run_of_its_commit_that_concluded_something"
)


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ci = _load("ci_receipt")
RECEIPT_TEXT = (ROOT / ci.RECEIPT).read_text(encoding="utf-8")
RECEIPT = json.loads(RECEIPT_TEXT)
OBSERVATIONS = {o["commit"]: o for o in RECEIPT["observations"]}
RUN_OBSERVATIONS = [run for obs in RECEIPT["observations"] for run in ci.iter_run_observations(obs)]


def _copy(tmp_path: Path) -> Path:
    shutil.copytree(ROOT / ci.EVIDENCE, tmp_path / ci.EVIDENCE)
    return tmp_path


def _wave1(root: Path) -> dict:
    return ci.build_observation(root, WAVE1_HEAD)


def _job_log(root: Path, python: str) -> Path:
    base = root / ci.EVIDENCE / WAVE1_HEAD
    jobs = json.loads((base / "jobs.json").read_text(encoding="utf-8"))["jobs"]
    (job,) = [j for j in jobs if j["name"] == f"validate ({python})"]
    return base / f"job_{job['id']}.log"


def _edit_jobs(root: Path, edit) -> None:
    path = root / ci.EVIDENCE / WAVE1_HEAD / "jobs.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    edit(data["jobs"])
    path.write_text(json.dumps(data), encoding="utf-8")


def _failed(observation: dict) -> set[str]:
    out = {name for name, ok in observation["checks"].items() if not ok}
    for job in observation["jobs"]:
        out |= {name for name, ok in job["checks"].items() if not ok}
    return out


# ---------------------------------------------------------------------------------------------
# The committed receipt
# ---------------------------------------------------------------------------------------------


def test_committed_receipt_is_what_the_committed_evidence_gives() -> None:
    assert ci.dump(ci.build_receipt(ROOT)) == RECEIPT_TEXT, "run `make ci-receipt`"


def test_evidence_files_have_the_recorded_hashes_and_none_is_unlisted() -> None:
    listed: set[str] = set()
    for obs in RUN_OBSERVATIONS:
        for rel, digest in obs["evidence_sha256"].items():
            assert ci.sha256_bytes((ROOT / rel).read_bytes()) == digest, rel
            listed.add(rel)
    listed.add(RECEIPT["ledger"]["path"])
    listed.add(RECEIPT["prose_claims"]["path"])
    assert ci.sha256_bytes((ROOT / ci.LEDGER).read_bytes()) == RECEIPT["ledger"]["sha256"]
    assert (
        ci.sha256_bytes((ROOT / ci.PROSE_CLAIMS).read_bytes()) == RECEIPT["prose_claims"]["sha256"]
    )
    on_disk = {
        p.relative_to(ROOT).as_posix() for p in (ROOT / ci.EVIDENCE).rglob("*") if p.is_file()
    }
    assert on_disk == listed


def test_wave1_head_is_observed_green_on_both_interpreters_with_a_clean_tree() -> None:
    obs = OBSERVATIONS[WAVE1_HEAD]
    assert obs["green_on_every_matrix_interpreter"] is True
    assert obs["commit_tree"]["matrix_python"] == ["3.12", "3.15"]
    assert sorted(j["matrix_python"] for j in obs["jobs"]) == ["3.12", "3.15"]
    for job in obs["jobs"]:
        assert job["green"] is True
        assert job["interpreter"].startswith(job["matrix_python"] + ".")
        assert job["log"]["checked_out_commit"] == WAVE1_HEAD
        assert job["log"]["git_status_porcelain_lines"] == []
        assert job["log"]["validate"]["subtargets_left"] == obs["commit_tree"]["validate_targets"]


def test_all_observations_green_is_the_conjunction_and_a_red_run_makes_it_false() -> None:
    """Up to D087 this test required the field to be true, and it was true because the one run
    that failed was left out. The field is now what its name says, over every stored run."""
    verdicts = [o["green_on_every_matrix_interpreter"] for o in RUN_OBSERVATIONS]
    assert RECEIPT["all_observations_green"] is all(verdicts)
    assert OBSERVATIONS[RED_HEAD]["green_on_every_matrix_interpreter"] is False
    assert RECEIPT["all_observations_green"] is False
    for obs in RUN_OBSERVATIONS:
        assert obs["green_on_every_matrix_interpreter"] is (obs["checks_not_passed"] == [])
        assert obs["green_on_every_matrix_interpreter"] is (
            all(obs["checks"].values()) and all(j["green"] for j in obs["jobs"])
        )
    cov = RECEIPT["coverage"]["observations"]
    assert cov["n"] == len(verdicts)
    assert cov["n_green"] == sum(verdicts)
    assert cov["n_not_green"] == len(verdicts) - sum(verdicts)
    assert [r["commit"] for r in cov["not_green"]] == [
        o["commit"] for o in RUN_OBSERVATIONS if not o["green_on_every_matrix_interpreter"]
    ]
    assert "ledger row" in RECEIPT["all_observations_green_scope"]
    assert "commit that holds this file" in RECEIPT["all_observations_green_scope"]


def test_the_red_commit_is_observed_as_it_failed_and_its_repair_is_observed_green() -> None:
    red = OBSERVATIONS[RED_HEAD]
    assert red["run"]["id"] == RED_RUN and red["run"]["conclusion"] == "failure"
    assert "run_concluded_success" in red["checks_not_passed"]
    for job in red["jobs"]:
        assert job["conclusion"] == "failure" and job["green"] is False
        assert job["log"]["checked_out_commit"] == RED_HEAD
        assert job["failure"] == {
            "failed_subtarget": "test",
            "failed_tests": [
                "tests/test_claims_mutation.py::"
                "test_readme_scope_was_built_from_the_committed_readme_and_tests"
            ],
            "pytest_progress": {".": 1558, "s": 7, "F": 1, "E": 0, "x": 0, "X": 0},
        }
        assert job["log"]["validate"]["pytest_progress"]["F"] == 1
    repair = OBSERVATIONS[REPAIR_HEAD]
    assert repair["green_on_every_matrix_interpreter"] is True
    assert all(j["failure"] is None for j in repair["jobs"])
    # Which observation is the latest is not asserted: the next recording commit changes it,
    # and a recording commit must not be able to fail this file (D092).
    latest = RECEIPT["coverage"]["observations"]["latest_green"]["commit"]
    assert OBSERVATIONS[latest]["green_on_every_matrix_interpreter"] is True


UNOBSERVED_ISSUE = "the current target list is unobserved"
UNOBSERVED_README = "the current target list has no hosted run on record"


def test_latest_observation_ran_the_matrix_and_targets_this_tree_declares_or_the_prose_says_not() -> (
    None
):
    """If the workflow matrix or the validate list changes, the last observation no longer
    describes the exit condition and a new one is owed.

    A commit cannot hold its own run, and this test runs inside `make validate`, so a hard
    failure here would keep the changed tree from ever being observed green. The tree is
    therefore in one of two states and its prose must say which: the last observation ran what
    the tree declares and neither sentence below appears, or it did not and both issue 16 and
    the README say the current target list is unobserved.
    """
    # The last green observation: a run that failed did not run the whole list.
    latest = OBSERVATIONS[RECEIPT["coverage"]["observations"]["latest_green"]["commit"]][
        "commit_tree"
    ]
    workflow = (ROOT / ci.WORKFLOW_PATH).read_text(encoding="utf-8")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    current = latest["matrix_python"] == ci.matrix_python(workflow) and latest[
        "validate_targets"
    ] == ci.validate_targets(makefile)
    issue = _issue_16()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert (UNOBSERVED_ISSUE in issue) is (not current)
    assert (UNOBSERVED_README in readme) is (not current)


def test_a_leak_probe_check_step_is_read_for_a_commit_that_declares_it() -> None:
    """From D058 `validate` runs `leak-probe-check`; a run of such a commit is green only if
    that step printed a passing block that built no `test_frozen` item."""
    targets = ["lint", "leak-probe-check"]
    block = {"passed": True, "problems": [], "test_frozen_built": False, "evidence_state": "stale"}
    base = {"leak_probe": None, "leak_probe_check": block}
    assert ci._leak_step_passed(base, targets) is True
    for key, bad in (("passed", False), ("problems", ["x"]), ("test_frozen_built", True)):
        assert (
            ci._leak_step_passed({**base, "leak_probe_check": {**block, key: bad}}, targets)
            is False
        )
    assert ci._leak_step_passed({"leak_probe": None, "leak_probe_check": None}, targets) is False
    assert ci._leak_step_passed({"leak_probe": None}, targets) is False
    assert ci._leak_step_passed(None, targets) is False
    body = [
        "make leak-probe-check",
        "make[1]: Entering directory '/w'",
        "{",
        '  "test_frozen_built": false,',
        '  "evidence": {"state": "stale"},',
        '  "problems": [],',
        '  "passed": true',
        "}",
        "make[1]: Leaving directory '/w'",
    ]
    read = ci.read_validate_body(body)
    assert read["subtargets_left"] == ["leak-probe-check"]
    assert read["leak_probe_check"] == block
    assert "leak_probe_check" not in ci.read_validate_body(["make lint"])


def test_completed_run_reuse_refuses_an_outdated_job_diagnosis_schema() -> None:
    api_run = {
        "run_attempt": 1,
        "head_sha": "a",
        "status": "completed",
        "conclusion": "failure",
        "created_at": "2026-01-01T00:00:00Z",
    }
    job = {
        "status": "completed",
        "conclusion": "failure",
        "failed_subtarget": "test",
        "failed_tests": [],
    }
    prior = dict(api_run, jobs=[job])
    assert not ci.completed_run_ledger_rows_reusable(prior, api_run)
    prior["jobs"][0]["pytest_progress"] = {".": 0, "s": 0, "F": 0, "E": 0, "x": 0, "X": 0}
    assert ci.completed_run_ledger_rows_reusable(prior, api_run)


def test_observed_commits_are_in_history_and_say_what_the_evidence_records() -> None:
    for sha, obs in OBSERVATIONS.items():
        present = subprocess.run(
            ["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=ROOT, capture_output=True
        )
        if present.returncode != 0:
            missing_history(f"observed commit {sha[:12]} is not in this clone")
        ancestor = subprocess.run(
            ["git", "merge-base", "--is-ancestor", sha, "HEAD"], cwd=ROOT, capture_output=True
        )
        assert ancestor.returncode == 0, f"{sha[:12]} is not an ancestor of HEAD"
        assert ci.commit_tree(ROOT, sha) == obs["commit_tree"]
        # The API's record of the commit carries the commit's own date, and no run of a commit
        # starts before the commit exists.
        run = json.loads((ROOT / ci.EVIDENCE / sha / "run.json").read_text(encoding="utf-8"))
        committed = subprocess.run(
            ["git", "show", "-s", "--format=%cI", sha],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        stated = ci._instant(run["head_commit"]["timestamp"])
        assert stated is not None
        assert (
            stated.isoformat()
            == ci.datetime.fromisoformat(committed).astimezone(ci.UTC).isoformat()
        )
        assert obs["checks"]["run_was_created_no_earlier_than_the_commit"] is True


def test_ledger_reports_every_run_that_did_not_succeed_with_its_failing_tests() -> None:
    ledger = json.loads((ROOT / ci.LEDGER).read_text(encoding="utf-8"))
    not_success = [r for r in ledger["runs"] if r["conclusion"] not in ("success", None)]
    assert [r["run_id"] for r in RECEIPT["ledger"]["runs_not_success"]] == [
        r["id"] for r in not_success
    ]
    assert sum(RECEIPT["ledger"]["n_runs_by_conclusion"].values()) == len(ledger["runs"])
    for run in not_success:
        for job in run["jobs"]:
            if job["conclusion"] == "failure":
                assert job["failed_steps"], (run["id"], job["name"])
                assert job["failed_subtarget"] or "log_unavailable" in job
    # The observed run is in the ledger as a success: the ledger is not a list of failures only.
    by_sha = {r["head_sha"]: r for r in ledger["runs"]}
    assert by_sha[WAVE1_HEAD]["conclusion"] == "success"


# ---------------------------------------------------------------------------------------------
# Planted defects: each must turn the observation red and name the check
# ---------------------------------------------------------------------------------------------


def test_untouched_copy_is_green(tmp_path: Path) -> None:
    obs = _wave1(_copy(tmp_path))
    assert obs["green_on_every_matrix_interpreter"] is True
    assert _failed(obs) == set()


def test_a_failed_step_in_the_api_record_is_not_green(tmp_path: Path) -> None:
    root = _copy(tmp_path)

    def edit(jobs: list[dict]) -> None:
        (step,) = [s for s in jobs[0]["steps"] if s["name"] == ci.STEP_CLEAN_TREE]
        step["conclusion"] = "failure"

    _edit_jobs(root, edit)
    obs = _wave1(root)
    assert obs["green_on_every_matrix_interpreter"] is False
    assert "every_step_concluded_success" in _failed(obs)


def test_a_skipped_validate_step_is_not_green(tmp_path: Path) -> None:
    root = _copy(tmp_path)

    def edit(jobs: list[dict]) -> None:
        (step,) = [s for s in jobs[1]["steps"] if s["name"] == ci.STEP_VALIDATE]
        step["conclusion"] = "skipped"

    _edit_jobs(root, edit)
    assert "every_step_concluded_success" in _failed(_wave1(root))


@pytest.mark.parametrize("python", ["3.12", "3.15"])
def test_a_dirty_tree_after_validate_is_not_green(tmp_path: Path, python: str) -> None:
    root = _copy(tmp_path)
    log = _job_log(root, python)
    text = log.read_text(encoding="utf-8-sig")
    marker = '[36;1mtest -z "$(git status --porcelain)"'
    head, sep, tail = text.partition(marker)
    assert sep
    before, end, after = tail.partition("##[endgroup]\n")
    assert end
    log.write_text(
        head + sep + before + end + " M data/manifests/leak_probe.json\n" + after, encoding="utf-8"
    )
    obs = _wave1(root)
    assert obs["green_on_every_matrix_interpreter"] is False
    assert "log_tree_clean_after_validate" in _failed(obs)


def test_a_failed_test_in_the_pytest_progress_is_not_green(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    log = _job_log(root, "3.15")
    text = log.read_text(encoding="utf-8-sig")
    assert "......s. [ 63%]" in text
    log.write_text(text.replace("......s. [ 63%]", "......sF [ 63%]"), encoding="utf-8")
    assert "log_pytest_progress_has_no_failure_or_error" in _failed(_wave1(root))


def test_a_missing_subtarget_is_not_green(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    log = _job_log(root, "3.12")
    lines = log.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    kept = [ln for ln in lines if not ln.rstrip("\n").endswith("Z make replay")]
    assert len(kept) == len(lines) - 1
    log.write_text("".join(kept), encoding="utf-8")
    assert "log_validate_ran_every_subtarget_of_the_commit_in_order" in _failed(_wave1(root))


def test_a_run_of_another_commit_is_not_green(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    path = root / ci.EVIDENCE / WAVE1_HEAD / "run.json"
    run = json.loads(path.read_text(encoding="utf-8"))
    run["head_sha"] = "0" * 40
    path.write_text(json.dumps(run), encoding="utf-8")
    assert "run_is_of_the_observed_commit" in _failed(_wave1(root))


def test_a_log_that_checked_out_another_commit_is_not_green(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    log = _job_log(root, "3.12")
    text = log.read_text(encoding="utf-8-sig")
    marker = "git log -1 --format=%H\n"
    head, sep, tail = text.partition(marker)
    assert sep and WAVE1_HEAD in tail.splitlines()[0]
    log.write_text(head + sep + tail.replace(WAVE1_HEAD, "1" * 40, 1), encoding="utf-8")
    assert "log_checked_out_the_observed_commit" in _failed(_wave1(root))


def test_one_interpreter_alone_is_not_green(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    _edit_jobs(root, lambda jobs: jobs.pop())
    obs = _wave1(root)
    assert obs["green_on_every_matrix_interpreter"] is False
    assert "one_job_per_matrix_interpreter" in _failed(obs)


def test_the_wrong_interpreter_under_a_matrix_name_is_not_green(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    log = _job_log(root, "3.15")
    text = log.read_text(encoding="utf-8-sig")
    assert text.count("Z Python 3.15.") == 1
    log.write_text(text.replace("Z Python 3.15.", "Z Python 3.12."), encoding="utf-8")
    assert "log_interpreter_is_the_matrix_entry" in _failed(_wave1(root))


def test_a_missing_log_is_an_error_and_not_a_pass(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    _job_log(root, "3.12").unlink()
    with pytest.raises(ci.EvidenceError, match="missing evidence file"):
        _wave1(root)


def test_failed_log_diagnosis_names_the_subtarget_and_the_tests() -> None:
    raw = (
        b"2026-01-01T00:00:00.0000000Z ##[group]Run make validate\n"
        b"2026-01-01T00:00:00.0000000Z ##[endgroup]\n"
        b"2026-01-01T00:00:00.0000000Z make lint\n"
        b"2026-01-01T00:00:00.0000000Z make[1]: Leaving directory '/x'\n"
        b"2026-01-01T00:00:00.0000000Z make test\n"
        b"2026-01-01T00:00:00.0000000Z F [  1%]\n"
        b"2026-01-01T00:00:00.0000000Z FAILED tests/test_a.py::test_b - assert 1 == 2\n"
        b"2026-01-01T00:00:00.0000000Z make[1]: *** [Makefile:19: test] Error 1\n"
    )
    assert ci.diagnose_failed_log(raw) == {
        "failed_subtarget": "test",
        "failed_tests": ["tests/test_a.py::test_b"],
        "pytest_progress": {".": 0, "s": 0, "F": 1, "E": 0, "x": 0, "X": 0},
    }


# ---------------------------------------------------------------------------------------------
# Prose held to the receipt
# ---------------------------------------------------------------------------------------------


def _issue_16() -> str:
    text = (ROOT / "ISSUES.md").read_text(encoding="utf-8")
    m = re.search(r"^## 16\. .*?(?=^## )", text, flags=re.M | re.S)
    assert m
    return m.group(0)


def test_issue_16_names_the_receipt_the_table_and_every_run_that_is_not_green() -> None:
    """Up to D087 the issue had to name every observed commit, so recording a run meant editing
    prose, and the commit that did it (D086) broke a gate that hashes prose. Every observation
    is now a row of the generated table, which the issue names; a run that is not green must
    still be in the issue's own words, and so must the first observation. A green observation
    added later requires no sentence (D092: the first version of this test asked for the
    latest green one by name, and the first recording commit failed on it)."""
    section = _issue_16()
    assert ci.RECEIPT in section
    assert ci.OBSERVATIONS_DOC in section
    doc = (ROOT / ci.OBSERVATIONS_DOC).read_text(encoding="utf-8")
    for obs in RUN_OBSERVATIONS:
        sha = obs["commit"]
        assert f"`{sha}`" in doc and f"`{obs['run']['id']}`" in doc
        if not obs["green_on_every_matrix_interpreter"]:
            assert sha[:7] in section, sha
            assert str(obs["run"]["id"]) in section
            assert re.search(rf"{sha[:7]}[^\n]*?(failed|failure|not green)", section), sha
    assert WAVE1_HEAD[:7] in section


def test_issue_16_does_not_say_every_observation_is_green_when_one_is_not() -> None:
    section = _issue_16().lower()
    if not RECEIPT["all_observations_green"]:
        for phrase in ("every observation is green", "all observations are green"):
            assert phrase not in section


def test_readme_no_longer_says_ci_is_unobserved_and_names_the_receipt() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "has not been observed in CI" not in readme
    assert ci.RECEIPT in readme
    assert WAVE1_HEAD[:7] in readme


def test_interpreter_versions_in_issue_16_are_the_receipt_s() -> None:
    section = _issue_16()
    stated = set(re.findall(r"\b3\.\d+\.\d+\b", section))
    recorded = {j["interpreter"] for o in RECEIPT["observations"] for j in o["jobs"]}
    assert stated and stated <= recorded


# ---------------------------------------------------------------------------------------------
# D091: observations, ledger rows and prose are three things; the head is a fourth
# ---------------------------------------------------------------------------------------------


def _ledger(root: Path) -> dict:
    return json.loads((root / ci.LEDGER).read_text(encoding="utf-8"))


def _write_ledger(root: Path, ledger: dict) -> None:
    (root / ci.LEDGER).write_text(ci.dump(ledger), encoding="utf-8")


def _claim(run_id: int, sha: str, conclusion: str) -> dict:
    return {
        "run_id": run_id,
        "head_sha": sha,
        "claimed_conclusion": conclusion,
        "claimed_in": "planted",
    }


def _claims(root: Path, claims) -> None:
    (root / ci.PROSE_CLAIMS).write_text(json.dumps({"claims": claims}), encoding="utf-8")


def _ledger_failures(receipt: dict) -> set[str]:
    return {name for name, ok in receipt["ledger"]["checks"].items() if not ok}


def _observation(receipt: dict, sha: str) -> dict:
    (obs,) = [o for o in receipt["observations"] if o["commit"] == sha]
    return obs


def test_committed_table_is_what_the_receipt_renders_and_marks_the_red_run() -> None:
    doc = (ROOT / ci.OBSERVATIONS_DOC).read_text(encoding="utf-8")
    assert doc == ci.render_observations_doc(RECEIPT), "run `make ci-receipt`"
    for sha, obs in OBSERVATIONS.items():
        (row,) = [ln for ln in doc.splitlines() if ln.startswith(f"| `{sha}`")]
        # D161: a green verdict may carry a note of another listed run of the commit.
        assert ("| green |" in row or "| green (" in row) is obs[
            "green_on_every_matrix_interpreter"
        ]
        assert ("**not green**" in row) is not obs["green_on_every_matrix_interpreter"]
        assert f"`{obs['run']['id']}`" in row


def test_committed_ledger_is_consistent_but_for_the_open_displacement_policy_case() -> None:
    """The receipt states the wave-16 displacement blocker exactly. Every other ledger check
    still passes; the red bit is the undecided policy case, not a repaired or erased row."""
    assert _ledger_failures(RECEIPT) == {LATEST_RUN_CHECK}
    assert RECEIPT["ledger"]["consistent_with_the_observations"] is False
    ledger = RECEIPT["ledger"]
    assert ledger["n_runs_observed"] == len(RUN_OBSERVATIONS)
    assert ledger["n_runs_observed"] + ledger["n_runs_ledger_only"] == ledger["n_runs"]
    observed = {r["run_id"] for r in ledger["runs_not_success"] if r["observed"]}
    assert observed == {
        o["run"]["id"] for o in RUN_OBSERVATIONS if not o["green_on_every_matrix_interpreter"]
    }
    assert RECEIPT["coverage"]["ledger_rows_only"]["n_not_success"] == sum(
        1 for r in ledger["runs_not_success"] if not r["observed"]
    )


def test_the_ledger_of_the_previous_receipt_would_not_pass_now(tmp_path: Path) -> None:
    """The state D087 left: a ledger fetched before the red run, beside `all green`. Rebuilt on
    a ledger cut back to that fetch, the receipt says the ledger does not cover its runs."""
    root = _copy(tmp_path)
    ledger = _ledger(root)
    cut = "2026-12-02T20:51:41Z"
    ledger["runs"] = [r for r in ledger["runs"] if r["created_at"] <= cut]
    ledger["fetched_at"] = cut
    _write_ledger(root, ledger)
    receipt = ci.build_receipt(root)
    assert _ledger_failures(receipt) == {
        "every_observed_run_is_listed_once",
        "every_listed_row_agrees_with_the_observed_run",
        "every_observed_run_is_the_latest_listed_run_of_its_commit_that_concluded_something",
        "fetched_no_earlier_than_every_observed_run_ended",
    }
    assert receipt["ledger"]["consistent_with_the_observations"] is False


def test_a_ledger_that_calls_the_red_run_a_success_disagrees_with_the_stored_run(
    tmp_path: Path,
) -> None:
    root = _copy(tmp_path)
    ledger = _ledger(root)
    (row,) = [r for r in ledger["runs"] if r["id"] == RED_RUN]
    row["conclusion"] = "success"
    _write_ledger(root, ledger)
    receipt = ci.build_receipt(root)
    assert _ledger_failures(receipt) == {
        "every_listed_row_agrees_with_the_observed_run",
        LATEST_RUN_CHECK,
    }
    obs = _observation(receipt, RED_HEAD)
    assert obs["ledger_row"]["fields_that_disagree"] == ["conclusion"]
    # The observation is read from the stored run and its logs, not from the ledger.
    assert obs["green_on_every_matrix_interpreter"] is False
    assert receipt["all_observations_green"] is False


def test_a_ledger_job_conclusion_that_differs_from_the_stored_job_disagrees(
    tmp_path: Path,
) -> None:
    root = _copy(tmp_path)
    ledger = _ledger(root)
    (row,) = [r for r in ledger["runs"] if r["head_sha"] == WAVE1_HEAD]
    row["jobs"][0]["conclusion"] = "failure"
    _write_ledger(root, ledger)
    receipt = ci.build_receipt(root)
    assert _observation(receipt, WAVE1_HEAD)["ledger_row"]["fields_that_disagree"] == ["jobs"]
    assert "every_listed_row_agrees_with_the_observed_run" in _ledger_failures(receipt)


def test_a_later_run_of_an_observed_commit_in_the_ledger_is_not_ignored(tmp_path: Path) -> None:
    """A commit observed green and run again red: the stored run is no longer the last word."""
    root = _copy(tmp_path)
    ledger = _ledger(root)
    (row,) = [r for r in ledger["runs"] if r["head_sha"] == WAVE1_HEAD]
    again = {**row, "id": ledger["runs"][-1]["id"] + 1, "conclusion": "failure"}
    again["created_at"] = ledger["runs"][-1]["created_at"]
    ledger["runs"].append(again)
    _write_ledger(root, ledger)
    receipt = ci.build_receipt(root)
    assert _ledger_failures(receipt) == {
        "every_observed_run_is_the_latest_listed_run_of_its_commit_that_concluded_something"
    }
    assert _observation(receipt, WAVE1_HEAD)["ledger_row"]["n_rows_of_this_commit"] == 2
    (listed,) = [r for r in receipt["ledger"]["runs_not_success"] if r["run_id"] == again["id"]]
    assert listed["observed"] is False


def test_a_repeated_or_misplaced_ledger_row_is_reported(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    ledger = _ledger(root)
    ledger["runs"].append(dict(ledger["runs"][0]))
    _write_ledger(root, ledger)
    assert {"run_ids_are_unique", "runs_are_in_order_of_creation"} <= _ledger_failures(
        ci.build_receipt(root)
    )


def test_a_ledger_fetched_before_an_observed_run_ended_is_reported(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    ledger = _ledger(root)
    for stamp in (OBSERVATIONS[REPAIR_HEAD]["run"]["created_at"], "yesterday", None):
        ledger["fetched_at"] = stamp
        _write_ledger(root, ledger)
        assert _ledger_failures(ci.build_receipt(root)) == {
            "fetched_no_earlier_than_every_observed_run_ended",
            LATEST_RUN_CHECK,
        }


def test_deleting_the_red_evidence_does_not_make_the_failure_go_away(tmp_path: Path) -> None:
    """Without its evidence the red run is a ledger row, counted as a failure nobody stored;
    the observations are greener only in the sense the receipt's scope states."""
    root = _copy(tmp_path)
    shutil.rmtree(root / ci.EVIDENCE / RED_HEAD)
    receipt = ci.build_receipt(root)
    # Not asserted to be all green: another failed run may be recorded (D092).
    before, after = RECEIPT["coverage"]["observations"], receipt["coverage"]["observations"]
    assert after["n_not_green"] == before["n_not_green"] - 1
    assert RED_HEAD not in {r["commit"] for r in after["not_green"]}
    assert receipt["all_observations_green"] is (after["n_not_green"] == 0)
    (row,) = [r for r in receipt["ledger"]["runs_not_success"] if r["run_id"] == RED_RUN]
    assert row["observed"] is False
    assert (
        receipt["coverage"]["ledger_rows_only"]["n_not_success"]
        == RECEIPT["coverage"]["ledger_rows_only"]["n_not_success"] + 1
    )
    (claim,) = [c for c in receipt["prose_claims"]["claims"] if c["run_id"] == RED_RUN]
    assert claim["state"] == "ledger_row_only" and claim["contradicted"] is False
    assert ci.dump(receipt) != RECEIPT_TEXT


def test_a_run_dated_before_its_commit_is_not_green(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    path = root / ci.EVIDENCE / WAVE1_HEAD / "run.json"
    run = json.loads(path.read_text(encoding="utf-8"))
    for stamp in ("2099-01-01T00:00:00Z", None, "2026-12-02"):
        run["head_commit"]["timestamp"] = stamp
        path.write_text(json.dumps(run), encoding="utf-8")
        assert "run_was_created_no_earlier_than_the_commit" in _failed(_wave1(root))


def test_a_green_api_record_over_a_log_that_failed_is_not_green(tmp_path: Path) -> None:
    """The API's conclusions copied from a green run onto the red one: the logs still fail."""
    root = _copy(tmp_path)
    base = root / ci.EVIDENCE / RED_HEAD
    run = json.loads((base / "run.json").read_text(encoding="utf-8"))
    run["conclusion"] = "success"
    (base / "run.json").write_text(json.dumps(run), encoding="utf-8")
    jobs = json.loads((base / "jobs.json").read_text(encoding="utf-8"))
    for job in jobs["jobs"]:
        job["conclusion"] = "success"
        for step in job["steps"]:
            step["conclusion"] = "success"
    (base / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
    obs = ci.build_observation(root, RED_HEAD)
    assert obs["green_on_every_matrix_interpreter"] is False
    assert {
        "log_pytest_progress_has_no_failure_or_error",
        "log_has_no_make_error",
        "log_validate_ran_every_subtarget_of_the_commit_in_order",
    } <= _failed(obs)


def test_evidence_filed_under_another_commit_is_an_error_or_not_green(tmp_path: Path) -> None:
    """The green evidence of one commit moved under the name of the red one."""
    root = _copy(tmp_path)
    shutil.rmtree(root / ci.EVIDENCE / RED_HEAD)
    shutil.copytree(root / ci.EVIDENCE / REPAIR_HEAD, root / ci.EVIDENCE / RED_HEAD)
    with pytest.raises(ci.EvidenceError, match="tree.json is of"):
        ci.build_receipt(root)
    tree = root / ci.EVIDENCE / RED_HEAD / "tree.json"
    data = json.loads(tree.read_text(encoding="utf-8"))
    data["sha"] = RED_HEAD
    tree.write_text(json.dumps(data), encoding="utf-8")
    obs = ci.build_observation(root, RED_HEAD)
    assert obs["green_on_every_matrix_interpreter"] is False
    assert {"run_is_of_the_observed_commit", "log_checked_out_the_observed_commit"} <= _failed(obs)


# Prose claims ---------------------------------------------------------------------------------


def test_committed_prose_claim_of_d087_agrees_with_the_observation() -> None:
    claims = RECEIPT["prose_claims"]
    assert claims["n_contradicted"] == 0
    (claim,) = [c for c in claims["claims"] if c["run_id"] == RED_RUN]
    assert claim["state"] == "recorded_as_observation"
    assert claim["recorded"] == {"head_sha": RED_HEAD, "conclusion": "failure"}
    # How many claims have no record yet is not fixed here: a claim is written before the
    # recording commit that stores its run (D092).
    unrecorded = [c["run_id"] for c in claims["claims"] if c["state"] == "not_recorded"]
    assert RECEIPT["coverage"]["prose_only"]["run_ids"] == unrecorded
    assert RECEIPT["coverage"]["prose_only"]["n"] == claims["n_not_recorded"] == len(unrecorded)


@pytest.mark.parametrize(
    "claim", [_claim(RED_RUN, RED_HEAD, "success"), _claim(RED_RUN, REPAIR_HEAD, "failure")]
)
def test_a_sentence_the_record_contradicts_is_reported(tmp_path: Path, claim: dict) -> None:
    root = _copy(tmp_path)
    _claims(root, [claim])
    receipt = ci.build_receipt(root)
    (got,) = receipt["prose_claims"]["claims"]
    assert got["contradicted"] is True and receipt["prose_claims"]["n_contradicted"] == 1
    assert "**yes**" in ci.render_observations_doc(receipt)


def test_a_claimed_run_with_no_record_is_prose_only_and_adds_no_observation(
    tmp_path: Path,
) -> None:
    """A green run asserted in words: it is counted as said, and nothing else moves."""
    root = _copy(tmp_path)
    _claims(root, [_claim(1, "a" * 40, "success")])
    receipt = ci.build_receipt(root)
    (claim,) = receipt["prose_claims"]["claims"]
    assert claim["state"] == "not_recorded"
    assert claim["recorded"] is None and claim["contradicted"] is None
    assert receipt["coverage"]["prose_only"]["n"] == 1
    assert receipt["coverage"]["prose_only"]["run_ids"] == [1]
    assert receipt["observations"] == RECEIPT["observations"]
    assert receipt["coverage"]["observations"] == RECEIPT["coverage"]["observations"]
    assert receipt["ledger"] == RECEIPT["ledger"]
    assert "no record to compare" in ci.render_observations_doc(receipt)


def test_a_claim_about_a_ledger_row_is_compared_with_the_row(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    row = next(r for r in RECEIPT["ledger"]["runs_not_success"] if not r["observed"])
    _claims(root, [_claim(row["run_id"], row["head_sha"], row["conclusion"])])
    (got,) = ci.build_receipt(root)["prose_claims"]["claims"]
    assert got["state"] == "ledger_row_only" and got["contradicted"] is False
    _claims(root, [_claim(row["run_id"], row["head_sha"], "success")])
    (got,) = ci.build_receipt(root)["prose_claims"]["claims"]
    assert got["state"] == "ledger_row_only" and got["contradicted"] is True


_GOOD = _claim(2, "b" * 40, "failure")


@pytest.mark.parametrize(
    "claims",
    [
        [{**_GOOD, "run_id": "2"}],
        [{**_GOOD, "run_id": True}],
        [{**_GOOD, "head_sha": "b" * 7}],
        [{**_GOOD, "claimed_conclusion": "green"}],
        [{**_GOOD, "claimed_in": ""}],
        [{**_GOOD, "state": "recorded_as_observation"}],
        [{k: v for k, v in _GOOD.items() if k != "claimed_in"}],
        [_GOOD, _GOOD],
        ["46973804236"],
        {"46973804236": "failure"},
    ],
)
def test_a_malformed_claim_is_an_error_and_is_not_repaired(tmp_path: Path, claims) -> None:
    root = _copy(tmp_path)
    _claims(root, claims)
    with pytest.raises(ci.EvidenceError):
        ci.build_receipt(root)


@pytest.mark.parametrize("text", ["", "[]", '{"runs": []}', "{"])
def test_a_claims_file_that_is_not_one_is_an_error(tmp_path: Path, text: str) -> None:
    root = _copy(tmp_path)
    (root / ci.PROSE_CLAIMS).write_text(text, encoding="utf-8")
    with pytest.raises(ci.EvidenceError):
        ci.build_receipt(root)


@pytest.mark.parametrize("rel", [ci.PROSE_CLAIMS, ci.LEDGER])
def test_a_missing_claims_file_or_ledger_is_an_error(tmp_path: Path, rel: str) -> None:
    root = _copy(tmp_path)
    (root / rel).unlink()
    with pytest.raises(ci.EvidenceError, match="missing evidence file"):
        ci.build_receipt(root)


_RUN_ID = re.compile(r"(?<![\w/.-])4\d{10}(?![\w-])")


def test_every_run_id_written_in_prose_is_an_observation_a_ledger_row_or_a_claim() -> None:
    """A run named in a decision, an issue or the README with nothing in the tree behind it is
    what D087 was until D091. It must at least be a row of `prose_claims.json`, where the
    receipt counts it as said and not seen."""
    known = {o["run"]["id"] for o in RUN_OBSERVATIONS}
    known |= {r["id"] for r in json.loads((ROOT / ci.LEDGER).read_text(encoding="utf-8"))["runs"]}
    known |= {c["run_id"] for c in RECEIPT["prose_claims"]["claims"]}
    found: set[int] = set()
    for name in ("DECISIONS.md", "ISSUES.md", "README.md", "docs/CI_RECEIPT.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        ids = {int(m.group(0)) for m in _RUN_ID.finditer(text)}
        assert ids <= known, (name, sorted(ids - known))
        found |= ids
    assert RED_RUN in found, "the pattern no longer finds a run id that is there"
    assert _RUN_ID.findall("run `46973804236`, run 46973804236.") == ["46973804236"] * 2
    assert _RUN_ID.findall("job_46973804236.log 146973804236 4697380423") == []


# The check command ----------------------------------------------------------------------------


def _check(monkeypatch: pytest.MonkeyPatch, root: Path, *, answered: bool = True) -> int:
    monkeypatch.setattr(ci, "ROOT", root)
    monkeypatch.setattr(ci, "_is_ancestor", lambda _root, _older, _newer: answered)
    return ci.main(["check"])


def _built_copy(tmp_path: Path) -> Path:
    root = _copy(tmp_path)
    (root / "docs").mkdir()
    (root / ci.RECEIPT).write_text(RECEIPT_TEXT, encoding="utf-8")
    shutil.copyfile(ROOT / ci.OBSERVATIONS_DOC, root / ci.OBSERVATIONS_DOC)
    return root


def _rebuild(root: Path) -> None:
    receipt = ci.build_receipt(root)
    (root / ci.RECEIPT).write_text(ci.dump(receipt), encoding="utf-8")
    (root / ci.OBSERVATIONS_DOC).write_text(ci.render_observations_doc(receipt), encoding="utf-8")


def test_check_on_a_copy_of_the_committed_state_is_red_only_on_open_displacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _check(monkeypatch, _built_copy(tmp_path)) == 1
    err = capsys.readouterr().err
    assert (
        "every_observed_run_is_the_latest_listed_run_of_its_commit_that_concluded_something" in err
    )
    assert "is not what the evidence gives" not in err
    assert "is observed not green and no commit that descends from it is observed green" not in err


def test_check_fails_on_a_red_observation_that_no_green_descendant_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _check(monkeypatch, _built_copy(tmp_path), answered=False) == 1
    assert f"{RED_HEAD[:12]} is observed not green" in capsys.readouterr().err


def test_check_fails_on_a_stale_table_and_on_a_stale_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _built_copy(tmp_path)
    doc = root / ci.OBSERVATIONS_DOC
    doc.write_text(doc.read_text(encoding="utf-8").replace("**not green**", "green"), "utf-8")
    assert _check(monkeypatch, root) == 1
    assert f"{ci.OBSERVATIONS_DOC} is not what the evidence gives" in capsys.readouterr().err
    _rebuild(root)
    assert _check(monkeypatch, root) == 1
    err = capsys.readouterr().err
    assert "is not what the evidence gives" not in err
    assert (
        "every_observed_run_is_the_latest_listed_run_of_its_commit_that_concluded_something" in err
    )
    receipt = root / ci.RECEIPT
    text = receipt.read_text(encoding="utf-8")
    planted = text.replace('"all_observations_green": false', '"all_observations_green": true')
    assert planted != text
    receipt.write_text(planted, encoding="utf-8")
    capsys.readouterr()
    assert _check(monkeypatch, root) == 1
    assert f"{ci.RECEIPT} is not what the evidence gives" in capsys.readouterr().err


def test_check_fails_on_a_rebuilt_receipt_whose_ledger_or_claim_disagrees(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rebuilding makes the bytes match; what the receipt then says still fails the check."""
    root = _built_copy(tmp_path)
    ledger = _ledger(root)
    ledger["runs"] = [r for r in ledger["runs"] if r["id"] != RED_RUN]
    _write_ledger(root, ledger)
    _rebuild(root)
    assert _check(monkeypatch, root) == 1
    assert "every_observed_run_is_listed_once" in capsys.readouterr().err

    root = _built_copy(tmp_path / "claim")
    _claims(root, [_claim(RED_RUN, RED_HEAD, "success")])
    _rebuild(root)
    assert _check(monkeypatch, root) == 1
    assert "the record says" in capsys.readouterr().err


def test_check_is_an_error_when_evidence_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _built_copy(tmp_path)
    (root / ci.EVIDENCE / REPAIR_HEAD / "jobs.json").unlink()
    assert _check(monkeypatch, root) == 2


def test_the_red_observation_of_this_tree_is_answered_by_a_green_descendant() -> None:
    for sha in OBSERVATIONS:
        present = subprocess.run(
            ["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=ROOT, capture_output=True
        )
        if present.returncode != 0:
            missing_history(f"observed commit {sha[:12]} is not in this clone")
    assert ci.unanswered_not_green(ROOT, RECEIPT) == []
    # Answered by a descendant, not by an ancestor: with every observation after the red one
    # taken out, the green ones left are all older than it.
    red_created = OBSERVATIONS[RED_HEAD]["run"]["created_at"]
    without = {
        **RECEIPT,
        "observations": [
            o for o in RECEIPT["observations"] if o["run"]["created_at"] <= red_created
        ],
    }
    assert len(without["observations"]) > 1
    assert ci.unanswered_not_green(ROOT, without) == [RED_HEAD]


# Where a commit stands ------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> str:
    env = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "PATH": os.environ["PATH"],
        "HOME": str(repo),
    }
    done = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True, env=env
    )
    return done.stdout.strip()


def _commit(repo: Path, files: dict[str, str | None], message: str) -> str:
    for rel, text in files.items():
        path = repo / rel
        if text is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _receipt(*observed: tuple[str, bool]) -> dict:
    return {
        "observations": [
            {
                "commit": sha,
                "green_on_every_matrix_interpreter": green,
                "run": {"id": n, "created_at": f"2026-01-0{n + 1}T00:00:00Z"},
            }
            for n, (sha, green) in enumerate(observed)
        ]
    }


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    return path


def test_head_states_on_a_line_of_commits(repo: Path) -> None:
    unobserved = _commit(repo, {"src/a.py": "1\n"}, "before any observation")
    content = _commit(repo, {"src/a.py": "2\n"}, "content")
    recording = _commit(
        repo,
        {
            f"{ci.EVIDENCE}/{content}/run.json": "{}\n",
            ci.RECEIPT: "{}\n",
            ci.OBSERVATIONS_DOC: "table\n",
        },
        "record the run of content",
    )
    second = _commit(repo, {f"{ci.EVIDENCE}/{recording}/run.json": "{}\n"}, "record again")
    later = _commit(repo, {"src/a.py": "3\n"}, "content again")

    green = _receipt((content, True))
    assert ci.head_status(repo, green, unobserved)["state"] == "no_observed_ancestor"
    own = ci.head_status(repo, green, content)
    assert own["state"] == "observed_green" and own["not_an_observation"] is None
    for rev in (recording, second):
        status = ci.head_status(repo, green, rev)
        assert status["state"] == "recording_only_since_green"
        assert status["has_an_observation_in_this_receipt"] is False
        assert "No hosted run of this commit" in status["not_an_observation"]
        since = status["since_the_observed_ancestor"]
        assert since["observed_commit"] == content
        assert since["n_paths_changed_outside_recording_paths"] == 0
    since = ci.head_status(repo, green, second)["since_the_observed_ancestor"]
    assert since["n_commits_since"] == 2
    status = ci.head_status(repo, green, later)
    assert status["state"] == "content_since_green"
    assert status["since_the_observed_ancestor"]["paths_changed_outside_recording_paths"] == [
        "src/a.py"
    ]

    red = _receipt((content, False))
    assert ci.head_status(repo, red, content)["state"] == "observed_not_green"
    for rev in (recording, second, later):
        assert ci.head_status(repo, red, rev)["state"] == "last_observed_ancestor_not_green"

    # The red commit and, after it, a green one: the later commit stands on the green one.
    answered = _receipt((content, False), (recording, True))
    status = ci.head_status(repo, answered, second)
    assert status["state"] == "recording_only_since_green"
    assert status["not_green_observed_ancestors_answered_by_a_later_green_one"] == [content]
    assert [o["commit"] for o in status["most_recent_observed_ancestors"]] == [recording]
    # A green one and, after it, a red one: the green ancestor does not carry the head.
    regressed = _receipt((content, True), (recording, False))
    assert ci.head_status(repo, regressed, second)["state"] == "last_observed_ancestor_not_green"
    assert ci.unanswered_not_green(repo, regressed) == [recording]
    assert ci.unanswered_not_green(repo, answered) == []


def test_a_parent_s_green_run_is_never_the_child_s_observation(repo: Path) -> None:
    """No state of an unobserved commit says observed, whatever its parent's result."""
    parent = _commit(repo, {"src/a.py": "1\n"}, "observed")
    child = _commit(repo, {ci.RECEIPT: "{}\n"}, "holds the receipt")
    status = ci.head_status(repo, _receipt((parent, True)), child)
    assert status["has_an_observation_in_this_receipt"] is False
    assert not status["state"].startswith("observed")
    assert set(ci.HEAD_STATES_ACCEPTED) == {"observed_green", "recording_only_since_green"}
    assert set(ci.HEAD_STATES) >= {status["state"], *ci.HEAD_STATES_ACCEPTED}


@pytest.mark.parametrize(
    "path",
    [
        "data/manifests/ci_evidence_extra/x.json",
        "data/manifests/ci_receipt.json.bak",
        "data/manifests/ci_receipt.py",
        "docs/CI_OBSERVATIONS.md.orig",
        "docs/CI_RECEIPT.md",
        "data/manifests/gold_hashes.json",
        "tests/test_ci_receipt.py",
        "scripts/ci_receipt.py",
        ".github/workflows/validate.yml",
        "Makefile",
    ],
)
def test_a_path_beside_the_recording_paths_is_content(repo: Path, path: str) -> None:
    assert ci.is_recording_path(path) is False
    base = _commit(repo, {"src/a.py": "1\n"}, "observed")
    head = _commit(repo, {path: "x\n", ci.RECEIPT: "{}\n"}, "not only a recording")
    status = ci.head_status(repo, _receipt((base, True)), head)
    assert status["state"] == "content_since_green"
    assert status["since_the_observed_ancestor"]["paths_changed_outside_recording_paths"] == [path]


def test_recording_paths_are_the_evidence_the_receipt_and_the_table() -> None:
    assert ci.RECORDING_PATHS == (f"{ci.EVIDENCE}/", ci.RECEIPT, ci.OBSERVATIONS_DOC)
    for path in (ci.RECEIPT, ci.OBSERVATIONS_DOC, ci.LEDGER, ci.PROSE_CLAIMS):
        assert ci.is_recording_path(path) is True
    held = RECEIPT["coverage"]["the_commit_that_holds_this_receipt"]
    assert held["recording_paths"] == list(ci.RECORDING_PATHS)


def test_a_file_moved_into_the_evidence_directory_is_content(repo: Path) -> None:
    """With rename detection git names only the destination; the path that left must count."""
    body = "".join(f"line {n}\n" for n in range(40))
    base = _commit(repo, {"src/a.py": body}, "observed")
    head = _commit(
        repo, {"src/a.py": None, f"{ci.EVIDENCE}/a.py": body}, "move a source file into evidence"
    )
    status = ci.head_status(repo, _receipt((base, True)), head)
    assert status["state"] == "content_since_green"
    assert status["since_the_observed_ancestor"]["paths_changed_outside_recording_paths"] == [
        "src/a.py"
    ]


def test_a_change_made_and_undone_between_recordings_leaves_the_tree_equal(repo: Path) -> None:
    """The state compares the two trees; commits in between that cancel out are counted and
    change nothing a run of the head would read."""
    base = _commit(repo, {"src/a.py": "1\n"}, "observed")
    _commit(repo, {"src/a.py": "2\n"}, "change")
    head = _commit(repo, {"src/a.py": "1\n", ci.RECEIPT: "{}\n"}, "undo, and record")
    status = ci.head_status(repo, _receipt((base, True)), head)
    assert status["state"] == "recording_only_since_green"
    assert status["since_the_observed_ancestor"]["n_commits_since"] == 2


def test_a_merge_of_two_observed_lines_is_content(repo: Path) -> None:
    root = _commit(repo, {"src/a.py": "1\n"}, "root")
    left = _commit(repo, {"src/b.py": "1\n"}, "left")
    _git(repo, "checkout", "-q", "-b", "side", root)
    right = _commit(repo, {"src/c.py": "1\n"}, "right")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge", "side")
    merge = _git(repo, "rev-parse", "HEAD")
    both = _receipt((left, True), (right, True))
    status = ci.head_status(repo, both, merge)
    assert status["state"] == "content_since_green"
    assert sorted(o["commit"] for o in status["most_recent_observed_ancestors"]) == sorted(
        [left, right]
    )
    assert status["since_the_observed_ancestor"] is None
    one_red = _receipt((left, True), (right, False))
    assert ci.head_status(repo, one_red, merge)["state"] == "last_observed_ancestor_not_green"
    # An observation on a line the commit does not descend from says nothing about it.
    assert ci.head_status(repo, _receipt((right, True)), left)["state"] == "no_observed_ancestor"


def test_head_commands_refuse_a_stale_receipt_and_gate_on_the_state(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copytree(ROOT / ci.EVIDENCE, repo / ci.EVIDENCE)
    (repo / "docs").mkdir()
    (repo / ci.RECEIPT).write_text(RECEIPT_TEXT, encoding="utf-8")
    _commit(repo, {"src/a.py": "1\n"}, "a tree with the receipt and no observed ancestor")
    monkeypatch.setattr(ci, "ROOT", repo)
    # The observed commits are not in this repository: git cannot place the head, and that
    # is an error, not a state.
    assert ci.main(["head-status"]) == 2
    assert "git cannot compare" in capsys.readouterr().err
    monkeypatch.setattr(ci, "_is_ancestor", lambda _root, _older, _newer: False)
    assert ci.main(["head-status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["state"] == "no_observed_ancestor"
    assert status["commit_holds_the_receipt_read"] is True
    assert ci.main(["head-check"]) == 1
    assert "no_observed_ancestor" in capsys.readouterr().err
    assert ci.main(["head-check", "--accept", "no_observed_ancestor"]) == 0
    (repo / ci.RECEIPT).write_text(RECEIPT_TEXT + "\n", encoding="utf-8")
    assert ci.main(["head-status"]) == 2
    assert ci.main(["head-check", "--accept", "no_observed_ancestor"]) == 2


def test_the_commit_under_test_holds_no_observation_of_itself() -> None:
    """The receipt of this tree, asked about the commit that holds it. Skipped while the tree
    has an uncommitted receipt, which is then a later one than the commit's."""
    for sha in OBSERVATIONS:
        present = subprocess.run(
            ["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=ROOT, capture_output=True
        )
        if present.returncode != 0:
            missing_history(f"observed commit {sha[:12]} is not in this clone")
    status = ci.head_status(ROOT, RECEIPT)
    assert status["state"] in ci.HEAD_STATES
    if not status["commit_holds_the_receipt_read"]:
        pytest.skip("the receipt in the working tree is not the one committed at HEAD")
    assert status["has_an_observation_in_this_receipt"] is False
    assert not status["state"].startswith("observed")
    assert status["commit"] not in OBSERVATIONS
    assert status["not_an_observation"]


def test_issue_16_and_the_protocol_say_what_a_recording_commit_is() -> None:
    section = _issue_16()
    protocol = (ROOT / "docs/CI_RECEIPT.md").read_text(encoding="utf-8")
    for state in ci.HEAD_STATES:
        assert f"`{state}`" in protocol, state
    for path in ci.RECORDING_PATHS:
        assert f"`{path}`" in protocol, path
    assert "docs/CI_RECEIPT.md" in section
    assert "ci-head-check" in section and "ci-head-check" in protocol
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "scripts/ci_receipt.py head-check" in makefile
    assert "scripts/ci_receipt.py head-status" in makefile


def test_no_assertion_here_names_the_latest_observation() -> None:
    """D092. A test that fixes which observation is the latest, or asks prose to name it, is
    failed by the next recording commit, which changes recording paths only. This is a guard
    on the two forms that went wrong, not a proof that no test depends on the newest row."""
    source = Path(__file__).read_text(encoding="utf-8")
    for key in ("latest_green", "latest"):
        assert f'["{key}"]["commit"] ' + "== " not in source
        assert f'["{key}"]["commit"][:7] ' + "in section" not in source
