"""Negative and positive controls of the resumable segmented validation receipt (W8-N10).

These tests use tiny scripted repositories under `tmp_path`. They never run this repository's
suite, never build `test_frozen`, and never treat a segmented receipt as the exit condition.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sv = _load("_segmented_validate", ROOT / "scripts" / "segmented_validate.py")
ig = _load("_integration_gate_for_segmented", ROOT / "scripts" / "integration_gate.py")

needs_git = pytest.mark.skipif(
    shutil.which("git") is None, reason="the scripted repository needs git"
)


def tools() -> sv.Tools:
    python = Path(sys.executable)
    pytest_bin = python.with_name("pytest")
    ruff_bin = python.with_name("ruff")
    return sv.Tools(
        str(python),
        str(pytest_bin) if pytest_bin.exists() else None,
        str(ruff_bin) if ruff_bin.exists() else None,
    )


class ToyRepo:
    def __init__(self, base: Path, failing: bool = False, count: int = 4) -> None:
        self.repo = base / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "toy")
        self.git("config", "user.email", "toy@example.invalid")
        self.write(
            "Makefile",
            "PYTHON ?= python3\n"
            "PYTEST ?= pytest\n"
            "RUFF ?= true\n"
            "test:\n\tPYTHONPATH=src $(PYTEST) -q\n"
            "lint:\n\techo lint >/dev/null\n"
            'check:\n\ttest "$$(cat value.txt)" = good\n'
            "validate:\n\t$(MAKE) lint\n\t$(MAKE) test\n\t$(MAKE) check\n",
        )
        body = "".join(
            f"def test_{i}():\n    assert {False if failing and i == 1 else True}\n\n"
            for i in range(count)
        )
        self.write("tests/test_toy.py", body)
        self.write("value.txt", "good\n")
        self.commit("base")

    def run(self, *args: str) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env["GIT_CONFIG_GLOBAL"] = os.devnull
        env["GIT_CONFIG_SYSTEM"] = os.devnull
        return subprocess.run(
            ["git", *args], cwd=self.repo, env=env, capture_output=True, text=True, check=False
        )

    def git(self, *args: str) -> str:
        done = self.run(*args)
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    def write(self, rel: str, text: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")


def start(toy: ToyRepo, run_dir: Path, scratch: bool = False, **kwargs):
    return sv.start_run(
        toy.repo, "HEAD", tools(), scratch, kwargs.pop("segment_size", 2), run_dir, **kwargs
    )


def segment_state(run_dir: Path, index: int) -> dict:
    return json.loads(
        (run_dir / "segments" / f"{index:06d}.state.json").read_text(encoding="utf-8")
    )


@needs_git
def test_passing_run_covers_every_node_and_is_not_a_validate_receipt(tmp_path: Path) -> None:
    toy = ToyRepo(tmp_path, count=5)
    receipt, run_dir = start(
        toy, tmp_path / "run", scratch=True, segment_size=2, max_segments=None, echo=False
    )

    assert receipt["state"] == "passed"
    assert receipt["proof_of_no_failure"] is True
    assert receipt["run_complete"] is True
    assert receipt["mode"] == "scratch_clone"
    assert receipt["clean_after"] is True
    assert receipt["head_unchanged"] is True
    assert receipt["coverage"]["complete_allocation"] is True
    assert receipt["progress"]["test_nodes_collected"] == 5
    assert receipt["progress"]["test_nodes_passing_segments"] == 5
    assert receipt["segmentation"]["segments_total"] == 3
    assert not sv.receipt_problems(receipt)
    assert sv.check_run(run_dir) == []
    assert sv.main(["check", str(run_dir)]) == 0
    assert sv.main(["status", str(run_dir)]) == 0

    nodes = json.loads((run_dir / "collection.json").read_text(encoding="utf-8"))["nodeids"]
    allocated = [
        node
        for i in range(3)
        for node in json.loads(
            (run_dir / "segments" / f"{i:06d}.nodes.json").read_text(encoding="utf-8")
        )
    ]
    assert allocated == nodes
    assert len(set(allocated)) == 5

    # The artifact is supplementary evidence only. The existing push-gate receipt reader must
    # refuse it even if it is placed where a validate receipt would be read.
    receipts = tmp_path / "validate-receipts"
    receipts.mkdir()
    sha = receipt["commit"]
    (receipts / f"{sha}.json").write_text(
        (run_dir / "run.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    refusal = ig.receipt_refusal(toy.repo, sha, receipts, "make validate")
    assert refusal is not None
    assert refusal == "the receipt is not a validate receipt"
    assert receipt["gate_semantics"]["accepted_as_make_validate_receipt"] is False
    assert receipt["gate_semantics"]["accepted_by_push_gate"] is False


@needs_git
def test_failed_node_is_not_hidden_and_is_never_retried_inside_the_run(tmp_path: Path) -> None:
    toy = ToyRepo(tmp_path, failing=True, count=3)
    receipt, run_dir = start(toy, tmp_path / "run", segment_size=1, max_segments=None, echo=False)

    assert receipt["state"] == "failed"
    assert receipt["finished"] is True
    assert receipt["run_complete"] is False
    assert receipt["proof_of_no_failure"] is False
    assert receipt["progress"]["segments_failed"] == 1
    assert receipt["progress"]["failed_test_nodes"] == ["tests/test_toy.py::test_1"]
    assert sv.check_run(run_dir) == []
    attempts_before = [len(segment_state(run_dir, i)["attempts"]) for i in range(3)]
    assert attempts_before == [1, 1, 1]

    again = sv.resume_run(run_dir, tools(), None, False)
    attempts_after = [len(segment_state(run_dir, i)["attempts"]) for i in range(3)]
    assert again["state"] == "failed"
    assert attempts_after == attempts_before


@needs_git
def test_diagnostic_limit_is_partial_and_resume_finishes_without_replaying_passed_segments(
    tmp_path: Path,
) -> None:
    toy = ToyRepo(tmp_path, count=3)
    receipt, run_dir = start(toy, tmp_path / "run", segment_size=1, max_segments=1, echo=False)

    assert receipt["state"] == "incomplete"
    assert receipt["proof_of_no_failure"] is False
    assert "diagnostic segment limit" in receipt["incomplete_reason"]
    assert receipt["progress"]["segments_passed"] == 1
    assert receipt["progress"]["segments_pending"] == 2
    assert sv.check_run(run_dir) == []

    resumed = sv.resume_run(run_dir, tools(), None, False)
    assert resumed["state"] == "passed"
    assert resumed["proof_of_no_failure"] is True
    assert [len(segment_state(run_dir, i)["attempts"]) for i in range(3)] == [1, 1, 1]


@needs_git
def test_a_segment_left_marked_running_is_recorded_as_interrupted_then_rerun(
    tmp_path: Path,
) -> None:
    toy = ToyRepo(tmp_path, count=3)
    partial, run_dir = start(toy, tmp_path / "run", segment_size=1, max_segments=1, echo=False)
    assert partial["state"] == "incomplete"

    nodes = json.loads((run_dir / "collection.json").read_text(encoding="utf-8"))["nodeids"]
    second = sv.load_segment_state(run_dir, 1, [nodes[1]])
    second["state"] = "running"
    second["attempts"] = [{"attempt": 1, "state": "running", "started_utc": "2026-01-01T00:00:00Z"}]
    sv.write_segment_state(run_dir, 1, second)

    resumed = sv.resume_run(run_dir, tools(), None, False)
    assert resumed["state"] == "passed"
    state = segment_state(run_dir, 1)
    assert len(state["attempts"]) == 2
    assert state["attempts"][0]["state"] == "interrupted"
    assert "resume found" in state["attempts"][0]["interruption"]
    assert state["attempts"][1]["state"] == "finished"


@needs_git
def test_scratch_run_reads_the_makefile_of_the_recorded_commit_not_the_working_tree(
    tmp_path: Path,
) -> None:
    toy = ToyRepo(tmp_path, count=1)
    base_commit = toy.git("rev-parse", "HEAD")
    toy.write(
        "Makefile",
        "test:\n\tPYTHONPATH=src $(PYTEST) -q\nvalidate:\n\techo changed-afterwards\n",
    )
    toy.commit("make the working validate recipe unsupported")

    receipt, run_dir = sv.start_run(
        toy.repo,
        base_commit,
        tools(),
        True,
        1,
        tmp_path / "run",
        None,
        False,
    )
    assert receipt["commit"] == base_commit
    assert receipt["state"] == "passed"
    assert receipt["proof_of_no_failure"] is True
    assert sv.check_run(run_dir) == []


@needs_git
def test_collection_failure_is_a_failed_test_step_not_a_hidden_partial(tmp_path: Path) -> None:
    toy = ToyRepo(tmp_path, count=1)
    toy.write("tests/test_broken.py", "import module_that_is_nowhere\n")
    toy.commit("break collection")

    receipt, run_dir = start(toy, tmp_path / "run", segment_size=1, max_segments=None, echo=False)
    assert receipt["state"] == "failed"
    assert receipt["finished"] is True
    assert receipt["proof_of_no_failure"] is False
    assert receipt["failure_scope"] == "pytest_collection"
    assert receipt["steps"]["test"]["failed_before_segmentation"] is True
    assert receipt["failed_steps"] == ["test"]
    assert sv.check_run(run_dir) == []


@needs_git
def test_head_moving_prevents_an_in_place_resume_from_being_blended(tmp_path: Path) -> None:
    toy = ToyRepo(tmp_path, count=2)
    partial, run_dir = start(toy, tmp_path / "run", segment_size=1, max_segments=1, echo=False)
    assert partial["state"] == "incomplete"
    toy.write("notes.txt", "another commit\n")
    toy.commit("move head")

    with pytest.raises(sv.SegmentedError, match="HEAD moved"):
        sv.resume_run(run_dir, tools(), None, False)
    receipt = sv.load_receipt(run_dir)
    assert receipt["state"] == "incomplete"
    assert receipt["proof_of_no_failure"] is False
    assert "HEAD moved" in receipt["incomplete_reason"]


@needs_git
def test_receipt_forgery_is_internally_inconsistent(tmp_path: Path) -> None:
    toy = ToyRepo(tmp_path, count=1)
    receipt, run_dir = start(toy, tmp_path / "run", segment_size=1, max_segments=None, echo=False)
    assert receipt["proof_of_no_failure"] is True
    forged = json.loads(json.dumps(receipt))
    forged["progress"]["segments_pending"] = 1
    assert "proof despite a pending segment" in sv.receipt_problems(forged)
    forged = json.loads(json.dumps(receipt))
    forged["coverage"]["complete_allocation"] = False
    assert "proof without complete allocation" in sv.receipt_problems(forged)

    tampered = segment_state(run_dir, 0)
    tampered["state"] = "pending"
    sv.write_segment_state(run_dir, 0, tampered)
    problems = sv.check_run(run_dir)
    assert any("progress.segments_passed" in problem for problem in problems)


def test_an_unsupported_validate_recipe_is_refused_instead_of_reinterpreted(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "Makefile").write_text(
        "test:\n\tPYTHONPATH=src $(PYTEST) -q\nvalidate:\n\techo not-a-recursive-step\n",
        encoding="utf-8",
    )
    with pytest.raises(sv.SegmentedError, match="simple sequence"):
        sv.validate_plan(repo)


def test_this_tree_validate_plan_is_recognized_exactly() -> None:
    plan = sv.validate_plan(ROOT)
    assert plan["test_index"] == plan["steps"].index("test")
    assert plan["test_recipe"] == "PYTHONPATH=src $(PYTEST) -q"


def test_collection_only_disables_skip_audit_but_executed_segments_do_not() -> None:
    wrapper = "collection-or-segment-wrapper"
    collection = sv.make_cmd("test", tools(), wrapper, skip_audit=False)
    segment = sv.make_cmd("test", tools(), wrapper)
    assert "PYTEST_EXACT_AUDIT=0" in collection
    assert "PYTEST_SKIP_AUDIT=0" in collection
    assert "PYTEST_EXACT_AUDIT=0" in segment
    assert "PYTEST_SKIP_AUDIT=0" not in segment
    source = (ROOT / "scripts" / "segmented_validate.py").read_text(encoding="utf-8")
    assert 'make_cmd("test", tools, str(wrapper), skip_audit=False)' in source


@needs_git
def test_step_timeout_is_incomplete_resumable_evidence_not_a_test_failure(tmp_path: Path) -> None:
    toy = ToyRepo(tmp_path, count=1)
    first_attempt = tmp_path / "slow-first-attempt"
    toy.write(
        "tests/test_slow.py",
        "import time\n"
        "from pathlib import Path\n\n\n"
        "def test_slow():\n"
        f"    first_attempt = Path({str(first_attempt)!r})\n"
        "    if not first_attempt.exists():\n"
        "        first_attempt.write_text('started', encoding='utf-8')\n"
        "        time.sleep(10)\n",
    )
    toy.commit("add a slow test")
    receipt, run_dir = start(
        toy,
        tmp_path / "run",
        segment_size=1,
        max_segments=None,
        echo=False,
        timeout_seconds=4,
    )

    assert receipt["state"] == "incomplete"
    assert receipt["proof_of_no_failure"] is False
    assert "timeout" in receipt["incomplete_reason"]
    assert receipt.get("failed_steps") != ["test"]
    running_or_pending = [
        segment_state(run_dir, i)["state"] for i in range(receipt["segmentation"]["segments_total"])
    ]
    assert "failed" not in running_or_pending
    interrupted_attempts = [
        attempt
        for i in range(receipt["segmentation"]["segments_total"])
        for attempt in segment_state(run_dir, i)["attempts"]
        if attempt["state"] == "interrupted"
    ]
    assert interrupted_attempts
    assert any("timeout after 4 seconds" in a["interruption"] for a in interrupted_attempts)

    resumed = sv.resume_run(run_dir, tools(), None, False)
    assert resumed["state"] == "passed"
    assert resumed["proof_of_no_failure"] is True
    # The timed-out segment was retried, the interrupted attempt remains recorded, and no
    # passing segment was replayed merely to finish the run.
    attempts = [len(segment_state(run_dir, i)["attempts"]) for i in range(2)]
    assert attempts[0] == 2
    assert attempts[1] == 1


@needs_git
def test_harvest_marks_a_dead_running_attempt_interrupted_without_rerunning(tmp_path: Path) -> None:
    toy = ToyRepo(tmp_path, count=3)
    partial, run_dir = start(toy, tmp_path / "run", segment_size=1, max_segments=1, echo=False)
    assert partial["state"] == "incomplete"

    receipt = sv.load_receipt(run_dir)
    receipt["state"] = "running"
    receipt["incomplete_reason"] = None
    sv.save_receipt(run_dir, receipt)
    nodes = json.loads((run_dir / "collection.json").read_text(encoding="utf-8"))["nodeids"]
    second = sv.load_segment_state(run_dir, 1, [nodes[1]])
    second["state"] = "running"
    second["attempts"] = [{"attempt": 1, "state": "running", "started_utc": "2026-01-01T00:00:00Z"}]
    sv.write_segment_state(run_dir, 1, second)

    harvested, changed = sv.harvest_interrupted_run(run_dir)
    assert changed is True
    assert harvested["state"] == "incomplete"
    assert harvested["proof_of_no_failure"] is False
    assert harvested["harvested_interruption"]["signal"] is None
    assert harvested["harvested_interruption"]["validation_failure"] is False
    state = segment_state(run_dir, 1)
    assert state["state"] == "pending"
    assert state["attempts"][0]["state"] == "interrupted"
    assert "exact signal" in state["attempts"][0]["interruption"]

    resumed = sv.resume_run(run_dir, tools(), None, False)
    assert resumed["state"] == "passed"
    assert [len(segment_state(run_dir, i)["attempts"]) for i in range(3)] == [1, 2, 1]


@needs_git
def test_resume_restores_running_state_and_preserves_the_prior_exit_summary(tmp_path: Path) -> None:
    # D241: a resumed runner is active work again. If it then dies unobserved, the receipt must
    # not still read as the earlier recorded interruption, or harvest cannot see the death.
    toy = ToyRepo(tmp_path, count=3)
    partial, run_dir = start(toy, tmp_path / "run", segment_size=1, max_segments=1, echo=False)
    assert partial["state"] == "incomplete"
    assert "diagnostic segment limit" in partial["incomplete_reason"]

    resumed = sv.resume_run(run_dir, tools(), 1, False)
    # The prior receipt-level exit summary was moved into interruption events, never erased,
    # when the resume transitioned the receipt back to running.
    events = resumed.get("interruption_events", [])
    assert any(
        "diagnostic segment limit" in str(event.get("incomplete_reason")) for event in events
    )
    assert all("superseded_by_resume_utc" in event for event in events)

    finished = sv.resume_run(run_dir, tools(), None, False)
    assert finished["state"] == "passed"
    assert finished["proof_of_no_failure"] is True
    assert sv.check_run(run_dir) == []


@needs_git
def test_harvest_recovers_dead_work_when_an_earlier_interruption_was_already_recorded(
    tmp_path: Path,
) -> None:
    # D241: the wave-14 shared-machine failure mode is repeated interruption. After a first
    # interruption is recorded the receipt says `incomplete`, so a hard-killed resumed runner
    # leaves dead running rows beside a receipt that is not `running`. Harvest must still mark
    # them; before the repair it returned `nothing to harvest` and left the segment `running`
    # forever.
    toy = ToyRepo(tmp_path, count=3)
    partial, run_dir = start(toy, tmp_path / "run", segment_size=1, max_segments=1, echo=False)
    assert partial["state"] == "incomplete"

    receipt = sv.load_receipt(run_dir)
    assert receipt["state"] == "incomplete"
    assert receipt.get("incomplete_reason")
    lock = run_dir / "runner.lock"
    lock.unlink(missing_ok=True)
    nodes = json.loads((run_dir / "collection.json").read_text(encoding="utf-8"))["nodeids"]
    second = sv.load_segment_state(run_dir, 1, [nodes[1]])
    second["state"] = "running"
    second["attempts"] = [{"attempt": 1, "state": "running", "started_utc": "2026-01-01T00:00:00Z"}]
    sv.write_segment_state(run_dir, 1, second)

    harvested, changed = sv.harvest_interrupted_run(run_dir)
    assert changed is True
    assert harvested["state"] == "incomplete"
    assert harvested["proof_of_no_failure"] is False
    assert harvested["harvested_interruption"]["signal"] is None
    assert harvested["harvested_interruption"]["validation_failure"] is False
    # The earlier recorded interruption is preserved in the events, never erased.
    assert any(
        "diagnostic segment limit" in str(event.get("incomplete_reason"))
        for event in harvested.get("interruption_events", [])
    )
    state = segment_state(run_dir, 1)
    assert state["state"] == "pending"
    assert state["attempts"][0]["state"] == "interrupted"
    assert "exact signal" in state["attempts"][0]["interruption"]
    assert sv.check_run(run_dir) == []

    # A second harvest has nothing left to mark and says so honestly.
    again, changed_again = sv.harvest_interrupted_run(run_dir)
    assert changed_again is False
    assert again["state"] == "incomplete"

    resumed = sv.resume_run(run_dir, tools(), None, False)
    assert resumed["state"] == "passed"
    assert [len(segment_state(run_dir, i)["attempts"]) for i in range(3)] == [1, 2, 1]
