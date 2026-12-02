"""The CI receipt (DECISIONS.md D062): `data/manifests/ci_receipt.json` and its evidence.

Everything here is offline. The receipt is rebuilt from the committed evidence and compared byte
for byte, each way a run can fail to be green is planted in a copy, and the prose that closes
issue 16 is held to the receipt. No test calls the GitHub API, a model, or builds a split.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from history import missing_history

ROOT = Path(__file__).resolve().parents[1]
WAVE1_HEAD = "f0e8fd4440b5dd47927a08315e06465fb64a9b18"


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
    for obs in RECEIPT["observations"]:
        for rel, digest in obs["evidence_sha256"].items():
            assert ci.sha256_bytes((ROOT / rel).read_bytes()) == digest, rel
            listed.add(rel)
    listed.add(RECEIPT["ledger"]["path"])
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


def test_every_observation_is_green_and_the_receipt_says_so() -> None:
    assert RECEIPT["all_observations_green"] is True
    assert all(o["green_on_every_matrix_interpreter"] for o in RECEIPT["observations"])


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
    latest = RECEIPT["observations"][-1]["commit_tree"]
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
        b"2026-01-01T00:00:00.0000000Z FAILED tests/test_a.py::test_b - assert 1 == 2\n"
        b"2026-01-01T00:00:00.0000000Z make[1]: *** [Makefile:19: test] Error 1\n"
    )
    assert ci.diagnose_failed_log(raw) == {
        "failed_subtarget": "test",
        "failed_tests": ["tests/test_a.py::test_b"],
    }


# ---------------------------------------------------------------------------------------------
# Prose held to the receipt
# ---------------------------------------------------------------------------------------------


def _issue_16() -> str:
    text = (ROOT / "ISSUES.md").read_text(encoding="utf-8")
    m = re.search(r"^## 16\. .*?(?=^## )", text, flags=re.M | re.S)
    assert m
    return m.group(0)


def test_issue_16_names_the_receipt_and_every_observed_commit() -> None:
    section = _issue_16()
    assert ci.RECEIPT in section
    for sha, obs in OBSERVATIONS.items():
        assert sha[:7] in section, sha
        assert str(obs["run"]["id"]) in section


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
