"""What a test does when the commit it needs is not in the clone.

A local shallow clone skips. CI checks out full history (`fetch-depth: 0` in
`.github/workflows/validate.yml`), so there a missing commit is a failure: a check that never
runs where the exit condition is decided is not a check (DECISIONS.md D044).
"""

from __future__ import annotations

import os

import pytest


def in_ci() -> bool:
    return os.environ.get("CI", "").lower() in ("1", "true") or bool(
        os.environ.get("GITHUB_ACTIONS")
    )


def missing_history(reason: str) -> None:
    """Skip locally; fail in CI."""
    if in_ci():
        pytest.fail(f"{reason}; CI must check out full history (fetch-depth: 0)")
    pytest.skip(reason)
