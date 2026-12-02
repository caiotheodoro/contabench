"""CI runs the history-backed withdrawal checks instead of skipping them (DECISIONS.md D044)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from history import in_ci, missing_history

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "validate.yml"


def test_ci_checks_out_full_history_and_runs_make_validate() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    checkout = text[text.index("uses: actions/checkout@") :]
    checkout = checkout[: checkout.index("- uses:", 1) if "- uses:" in checkout[1:] else None]
    assert re.search(r"^\s+fetch-depth: 0\s*$", checkout, flags=re.M), "CI clone is shallow"
    assert re.search(r"^\s+run: make validate\s*$", text, flags=re.M)
    assert 'test -z "$(git status --porcelain)"' in text, "CI no longer requires a clean tree"


def test_missing_history_skips_locally_and_fails_in_ci(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert in_ci() is False
    with pytest.raises(pytest.skip.Exception):
        missing_history("commit absent")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert in_ci() is True
    with pytest.raises(pytest.fail.Exception, match="fetch-depth: 0"):
        missing_history("commit absent")
    monkeypatch.delenv("GITHUB_ACTIONS")
    monkeypatch.setenv("CI", "true")
    assert in_ci() is True


def test_the_history_backed_checks_use_the_helper() -> None:
    """Neither withdrawal test calls `pytest.skip` on a missing commit directly."""
    for name in ("test_pilot_disclosure.py", "test_pilot_withdrawal.py"):
        source = (ROOT / "tests" / name).read_text(encoding="utf-8")
        assert "missing_history(" in source, name
        assert "pytest.skip(" not in source, name
