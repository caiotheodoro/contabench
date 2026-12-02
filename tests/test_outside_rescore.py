"""Outside re-score harness: its plants change files, its verdict follows from its rows, and a
run on the committed tree passes with both plants caught."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import outside_rescore as orr  # noqa: E402


def _report(**changes: object) -> dict:
    base = {
        "schema_version": orr.SCHEMA_VERSION,
        "party": "A. Reviewer, elsewhere",
        "rehearsal": False,
        "commit": "0" * 40,
        "tree": "1" * 40,
        "run_utc": "2026-12-02T00:00:00Z",
        "python": "3.12.0",
        "platform": "test",
        "uv_lock_sha256": "2" * 64,
        "steps": [{"name": "replay", "passed": True, "detail": ""}],
        "negative_controls": [{"name": "raw_row_removed", "applicable": True, "caught": True}],
        "artifacts": [{"artifact": "results/x.json", "status": "reproduced", "sha256": "3" * 64}],
        "passed": True,
    }
    return {**base, **changes}


def test_verdict_must_follow_from_the_rows() -> None:
    assert orr.report_problems(_report()) == []
    failed_step = [{"name": "replay", "passed": False, "detail": ""}]
    assert orr.report_problems(_report(steps=failed_step))
    assert orr.report_problems(_report(steps=failed_step, passed=False)) == []
    missed = [{"name": "raw_row_removed", "applicable": True, "caught": False}]
    assert orr.report_problems(_report(negative_controls=missed))
    none_applicable = [{"name": "raw_row_removed", "applicable": False, "caught": None}]
    assert orr.report_problems(_report(negative_controls=none_applicable))
    assert orr.report_problems(_report(commit="abc"))
    assert orr.report_problems(_report(party=" "))
    assert orr.report_problems(_report(artifacts=[]))
    assert orr.report_problems({"party": "x"})


def test_plants_change_a_raw_row_file_and_a_result(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "results", tmp_path / "results")
    raw = orr.plant_removed_row(tmp_path)
    assert raw is not None and raw.endswith(".jsonl")
    before = (ROOT / raw).read_text(encoding="utf-8").splitlines()
    assert (tmp_path / raw).read_text(encoding="utf-8").splitlines() == before[:-1]
    changed = orr.plant_changed_digit(tmp_path)
    assert changed is not None
    assert (tmp_path / changed).read_bytes() != (ROOT / changed).read_bytes()
    assert json.loads((tmp_path / changed).read_text(encoding="utf-8"))
    (tmp_path / "empty" / "results").mkdir(parents=True)
    assert orr.plant_removed_row(tmp_path / "empty") is None


def test_committed_reports_are_well_formed() -> None:
    folder = ROOT / "data" / "reproductions"
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        report = json.loads(path.read_text(encoding="utf-8"))
        assert orr.report_problems(report) == [], path.name


def test_rescore_of_the_committed_tree_passes_and_catches_both_plants() -> None:
    probe = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if probe.returncode != 0:
        pytest.skip("not a git clone")
    report = orr.rescore(ROOT, "HEAD", "tests", rehearsal=True)
    assert orr.report_problems(report) == []
    assert report["commit"] == probe.stdout.strip()
    assert report["passed"] is True, [s for s in report["steps"] if not s["passed"]]
    assert [c["caught"] for c in report["negative_controls"]] == [True, True]
    assert report["test_frozen_answer_files"] == []
    assert {a["status"] for a in report["artifacts"]} == {"reproduced"}
