"""Controlled ledger-only refresh and typed prose-claim recording (DECISIONS.md D241).

Everything here is offline: hosted responses and git answers are planted. No test calls the
network, writes exact CI evidence, builds a split, calls a model or reads a secret.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40
OTHER_SHA = "b" * 40


def _load():
    spec = importlib.util.spec_from_file_location(
        "_ci_observation_recording", ROOT / "scripts" / "ci_receipt.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ci = _load()


def _git_for_merged(monkeypatch: pytest.MonkeyPatch, merged: str = SHA) -> None:
    def fake_git(root: Path, *args: str) -> str:
        if args == ("rev-list", "HEAD"):
            return merged + "\n"
        raise AssertionError(f"unexpected git call: {args}")

    monkeypatch.setattr(ci, "_git", fake_git)


def test_ledger_only_refresh_writes_only_the_ledger_after_conclusion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger = {
        "schema_version": "1.0.0",
        "fetched_at": "2026-01-02T03:04:05Z",
        "runs": [
            {"id": 1, "head_sha": SHA, "status": "completed", "conclusion": "success"},
            {"id": 2, "head_sha": SHA, "status": "completed", "conclusion": "failure"},
            {"id": 3, "head_sha": SHA, "status": "completed", "conclusion": "cancelled"},
        ],
    }
    monkeypatch.setattr(ci, "fetch_ledger", lambda root: ledger)
    _git_for_merged(monkeypatch)
    (tmp_path / ci.EVIDENCE).mkdir(parents=True)

    result = ci.refresh_ledger_only(tmp_path)

    written = tmp_path / ci.LEDGER
    assert json.loads(written.read_text(encoding="utf-8")) == ledger
    assert result["files_written"] == [ci.LEDGER]
    assert result["exact_evidence_written"] is False
    assert result["n_not_success"] == 2
    assert result["unfinished_merged_runs"] == []
    assert not (tmp_path / ci.EVIDENCE / SHA).exists()


def test_ledger_only_refresh_refuses_an_unconcluded_merged_run_before_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger = {
        "fetched_at": "2026-01-02T03:04:05Z",
        "runs": [
            {"id": 4, "head_sha": SHA, "status": "in_progress", "conclusion": None},
            {"id": 5, "head_sha": OTHER_SHA, "status": "in_progress", "conclusion": None},
        ],
    }
    monkeypatch.setattr(ci, "fetch_ledger", lambda root: ledger)
    _git_for_merged(monkeypatch)

    with pytest.raises(ci.EvidenceError, match="nothing written"):
        ci.refresh_ledger_only(tmp_path)

    assert not (tmp_path / ci.LEDGER).exists()
    rows = ci.unfinished_merged_ledger_rows(tmp_path, ledger)
    assert [row["run_id"] for row in rows] == [4]


def _claim_file(root: Path) -> None:
    path = root / ci.PROSE_CLAIMS
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"what": "claims", "claims": []}) + "\n", encoding="utf-8")
    (root / "DECISIONS.md").write_text("## 2026-01-02 — D999: planted\n", encoding="utf-8")


def _git_for_claim(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_git(root: Path, *args: str) -> str:
        if args == ("rev-parse", "--verify", f"{SHA}^{{commit}}"):
            return SHA + "\n"
        raise AssertionError(f"unexpected git call: {args}")

    monkeypatch.setattr(ci, "_git", fake_git)


def _plant_run(monkeypatch: pytest.MonkeyPatch, run: dict) -> None:
    def fake_gh(path: str) -> bytes:
        assert path == f"repos/{ci.REPOSITORY}/actions/runs/77"
        return json.dumps(run).encode()

    monkeypatch.setattr(ci, "_gh", fake_gh)


def test_prose_claim_records_a_completed_conclusion_without_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _claim_file(tmp_path)
    _git_for_claim(monkeypatch)
    _plant_run(
        monkeypatch,
        {
            "id": 77,
            "head_sha": SHA,
            "path": ci.WORKFLOW_PATH,
            "status": "completed",
            "conclusion": "cancelled",
        },
    )

    result = ci.record_prose_claim(tmp_path, SHA, 77, "DECISIONS.md D999")

    claims = json.loads((tmp_path / ci.PROSE_CLAIMS).read_text(encoding="utf-8"))["claims"]
    assert claims == [
        {
            "run_id": 77,
            "head_sha": SHA,
            "claimed_conclusion": "cancelled",
            "claimed_in": "DECISIONS.md D999",
        }
    ]
    assert result["exact_evidence_written"] is False
    assert result["ledger_touched"] is False
    assert not (tmp_path / ci.EVIDENCE / SHA).exists()
    assert not (tmp_path / ci.LEDGER).exists()


def test_prose_claim_refuses_in_progress_and_never_types_a_conclusion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _claim_file(tmp_path)
    before = (tmp_path / ci.PROSE_CLAIMS).read_text(encoding="utf-8")
    _git_for_claim(monkeypatch)
    _plant_run(
        monkeypatch,
        {
            "id": 77,
            "head_sha": SHA,
            "path": ci.WORKFLOW_PATH,
            "status": "in_progress",
            "conclusion": None,
        },
    )

    with pytest.raises(ci.EvidenceError, match="no conclusion may be claimed"):
        ci.record_prose_claim(tmp_path, SHA, 77, "DECISIONS.md D999")

    assert (tmp_path / ci.PROSE_CLAIMS).read_text(encoding="utf-8") == before


def test_makefile_and_protocol_keep_these_paths_outside_validation_and_evidence() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "ci-ledger-refresh" in makefile
    assert "scripts/ci_receipt.py refresh-ledger" in makefile
    assert "ci-prose-claim-record" in makefile
    assert "scripts/ci_receipt.py record-prose-claim" in makefile
    validate_block = makefile.split("validate:", 1)[1].split("\n\n", 1)[0]
    assert "ci-ledger-refresh" not in validate_block
    assert "ci-prose-claim-record" not in validate_block

    protocol = (ROOT / "docs" / "CI_RECEIPT.md").read_text(encoding="utf-8")
    assert "ledger-only refresh" in protocol
    assert "record-prose-claim" in protocol
    assert "never evidence" in protocol
