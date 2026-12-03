"""The record of the commit the named-defect rows are of, and what its check can say.

DECISIONS.md D112. `data/manifests/named_defects_run.json` is written by
`scripts/named_defects_run.py record` beside the report and names the commit of the full run.
These tests hold the record to the committed rows and hold the comparison `check` makes, on
synthetic inputs.

Until a full run is recorded the record does not exist and the three tests that read it are
skipped with that reason; the tests of the comparison run either way.

No test here reads a file a defect is planted in or compares the tree with the record: a test
that did would fail on a comment line and be a byte-change gate itself. Whether the tree is
still the tree of the run is `make named-defects-check`, which is not part of `validate`.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):  # noqa: ANN202
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


nd = _load("_run_test_named_defects", "scripts/named_defects.py")
ndr = _load("_run_test_named_defects_run", "scripts/named_defects_run.py")
RUN = json.loads(ndr.RUN.read_text(encoding="utf-8")) if ndr.RUN.exists() else None
needs_record = pytest.mark.skipif(
    RUN is None, reason="no full run is recorded: data/manifests/named_defects_run.json is absent"
)
REPORT = json.loads(nd.REPORT.read_text(encoding="utf-8"))


@needs_record
def test_the_record_is_of_the_committed_rows() -> None:
    """Rows replaced without a new record fail here; recomputed totals do not."""
    assert RUN["report"] == str(nd.REPORT.relative_to(ROOT))
    assert RUN["rows_sha256"] == ndr.rows_sha256(REPORT)
    resummarised = nd.summarise(REPORT["defects"], REPORT["neutral_controls"])
    assert ndr.rows_sha256(resummarised) == RUN["rows_sha256"]
    edited = json.loads(json.dumps(REPORT))
    edited["defects"][0]["prior_suite_failing_tests"].append("tests/x.py::test_y")
    assert ndr.rows_sha256(edited) != RUN["rows_sha256"]


@needs_record
def test_the_record_names_a_commit_and_every_file_a_defect_is_planted_in() -> None:
    assert len(RUN["run_on"]["commit"]) == 40
    assert len(RUN["run_on"]["tree"]) == 40
    assert RUN["defect_files"] == list(nd.DEFECT_FILES)
    assert RUN["compared"] == list(ndr.COMPARED)
    blobs = RUN["compared_file_blobs"]
    assert set(nd.DEFECT_FILES) | {ndr.SCRIPT} <= set(blobs)
    assert any(path.startswith("tests/") for path in blobs)
    assert all(len(blob) == 40 for blob in blobs.values())
    assert "data files" in RUN["not_compared"]


@needs_record
def test_the_exit_code_recorded_is_the_one_the_rows_give() -> None:
    """A full run exits 0 only when the neutral rows hold the lists, and 3 when they do not."""
    assert RUN["exit_code"] == (0 if REPORT["gate_list_held_by_neutral_edits"] else 3)
    assert RUN["command"].endswith(f"--workers {RUN['workers']}")


def test_a_changed_defect_file_or_script_means_the_rows_are_not_of_the_tree() -> None:
    recorded = {nd.LOSS: "a" * 40, ndr.SCRIPT: "b" * 40, "tests/test_x.py": "c" * 40}
    assert not any(ndr.differences(recorded, dict(recorded), [nd.LOSS]).values())
    diff = ndr.differences(recorded, {**recorded, nd.LOSS: "d" * 40}, [nd.LOSS])
    assert diff == {"defect_files_or_script": [nd.LOSS], "test_files": [], "other_source_files": []}
    diff = ndr.differences(recorded, {**recorded, ndr.SCRIPT: "d" * 40}, [nd.LOSS])
    assert diff["defect_files_or_script"] == [ndr.SCRIPT]


def test_a_test_added_removed_or_changed_is_named_and_so_is_another_source_file() -> None:
    recorded = {"tests/test_x.py": "c" * 40, "src/contabench/cli.py": "e" * 40}
    now = {"tests/test_new.py": "f" * 40, "src/contabench/cli.py": "0" * 40}
    assert ndr.differences(recorded, now, [nd.LOSS]) == {
        "defect_files_or_script": [],
        "test_files": ["tests/test_new.py", "tests/test_x.py"],
        "other_source_files": ["src/contabench/cli.py"],
    }


def test_staleness_is_current_only_with_the_recorded_rows_and_no_difference() -> None:
    blobs = {nd.LOSS: "a" * 40, "tests/test_x.py": "c" * 40}
    run = {
        "rows_sha256": ndr.rows_sha256(REPORT),
        "compared_file_blobs": blobs,
        "defect_files": list(nd.DEFECT_FILES),
    }
    assert ndr.staleness(run, REPORT, dict(blobs))["current"] is True
    edited = json.loads(json.dumps(REPORT))
    edited["defects"] = edited["defects"][:-1]
    state = ndr.staleness(run, edited, dict(blobs))
    assert state["rows_are_the_recorded_rows"] is False and state["current"] is False
    moved = {**blobs, "tests/test_added_later.py": "1" * 40}
    state = ndr.staleness(run, REPORT, moved)
    assert state["current"] is False
    assert state["differs_from_the_run_commit"]["test_files"] == ["tests/test_added_later.py"]


def test_blobs_are_read_from_a_commit_and_from_disk_alike(tmp_path: Path) -> None:
    """In a scratch repository: equal after a commit, different after an edit or a new file."""

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    for rel in ("src/contabench/a.py", "tests/test_a.py", ndr.SCRIPT, "docs/x.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(f"# {rel}\n", encoding="utf-8")
    git("init", "-q")
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "x")
    at_commit = ndr.blobs_of_commit("HEAD", root=tmp_path)
    assert list(at_commit) == [ndr.SCRIPT, "src/contabench/a.py", "tests/test_a.py"]
    assert ndr.blobs_of_tree(root=tmp_path) == at_commit
    (tmp_path / "tests/test_a.py").write_text("# edited\n", encoding="utf-8")
    (tmp_path / "docs/x.md").write_text("# not compared\n", encoding="utf-8")
    (tmp_path / "tests/test_b.py").write_text("# new\n", encoding="utf-8")
    git("add", "tests/test_b.py")
    diff = ndr.differences(at_commit, ndr.blobs_of_tree(root=tmp_path), [])
    assert diff["test_files"] == ["tests/test_a.py", "tests/test_b.py"]
    assert diff["defect_files_or_script"] == [] and diff["other_source_files"] == []
