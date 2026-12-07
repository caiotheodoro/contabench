"""Strict reading boundaries of Guard G-b grants and withdrawals.

These controls are in memory or in files written under `tmp_path`. They authorize nothing in
the committed tree, run no probe, and build no item of `test_frozen`. They pin the current
strict grammar as a boundary; they do not choose the unapplied proposal to broaden withdrawal
white space.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from contabench import frozen

ROOT = Path(__file__).resolve().parents[1]
ENTRY = "## 2026-12-09 — D900: strict-boundary control\n\n"
NEXT = "\n## 2026-12-10 — D901: withdrawal control\n\n"
GRANT = f"{frozen.MARKER}: D900 leak_probe"
BULLET_GRANT = f"- {GRANT}"
REVOKE = f"{frozen.REVOKE_MARKER}: D900 leak_probe"
BULLET_REVOKE = f"- {REVOKE}"


def _reading(text: str) -> frozen.DecisionsReading:
    return frozen.read_decisions(text)


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "DECISIONS.md"
    path.write_text(text, encoding="utf-8")
    return path


def _grants(text: str) -> tuple[tuple[str, str], ...]:
    return _reading(text).grants


def test_exact_line_forms_that_grant_and_crlf_is_accepted() -> None:
    for line in (
        BULLET_GRANT,
        GRANT,
        f"* {GRANT}",
        f"- **Access:** {GRANT}",
        f"- **Access:** `{GRANT}`",
        f"- `{GRANT}`",
    ):
        assert _grants(ENTRY + line + "\n") == (("D900", "leak_probe"),), line
    assert _grants(ENTRY.replace("\n", "\r\n") + BULLET_GRANT + "\r\n") == (("D900", "leak_probe"),)


@pytest.mark.parametrize(
    "line",
    [
        BULLET_GRANT.replace(" ", "\u00a0", 1),
        BULLET_GRANT.replace(" ", "\u00a0"),
        BULLET_GRANT.replace(": D900", ":  D900"),
        BULLET_GRANT.replace(": D900", ":\tD900"),
        BULLET_GRANT + " trailing words",
        BULLET_GRANT + "\u2028",
        BULLET_GRANT.replace(": ", "：", 1),
        BULLET_GRANT.replace("AUTHORIZES", "AUTHORIZE\u200bs"),
        f"- **Grant:** {GRANT}",
        f"  {BULLET_GRANT}",
        f"- `{GRANT}`x",
    ],
)
def test_a_grant_is_ascii_strict_and_refuses_hostile_spacing_or_decoration(line: str) -> None:
    text = ENTRY + line + "\n"
    reading = _reading(text)
    assert ("D900", "leak_probe") not in reading.grants
    if frozen.MARKER in line:
        assert reading.ignored, line


def test_authorize_reports_the_near_miss_without_issuing_an_access(tmp_path: Path) -> None:
    line = BULLET_GRANT.replace(": D900", ":  D900")
    path = _write(tmp_path, ENTRY + line + "\n")
    with pytest.raises(frozen.FrozenSplitAccessError, match="not a line of its own"):
        frozen.authorize("leak_probe", "D900", path)


@pytest.mark.parametrize(
    "withdrawal_text",
    [
        NEXT + "<!--\n" + BULLET_REVOKE + "\n-->\n",
        NEXT + "  " + BULLET_REVOKE + "\n",
        NEXT + "\t" + BULLET_REVOKE + "\n",
        NEXT + "- **Anything:** " + REVOKE + "\n",
        NEXT + "`a code span left open\n" + BULLET_REVOKE + "\n",
    ],
)
def test_a_validly_spelled_withdrawal_is_broader_than_a_grant(withdrawal_text: str) -> None:
    """Hidden, indented, mislabelled or inline-shadowed withdrawals still withdraw."""
    text = ENTRY + BULLET_GRANT + "\n" + withdrawal_text
    reading = _reading(text)
    assert reading.grants == (("D900", "leak_probe"),)
    assert reading.revocations[("D900", "leak_probe")] in {"D900", "D901"}
    assert reading.standing == ()


def test_the_same_contexts_refuse_a_grant_while_not_shielding_a_withdrawal() -> None:
    hidden_grant = ENTRY + "<!--\n" + BULLET_GRANT + "\n-->\n"
    assert _grants(hidden_grant) == ()
    hidden_revoke = ENTRY + BULLET_GRANT + "\n" + NEXT + "<!--\n" + BULLET_REVOKE + "\n-->\n"
    assert _reading(hidden_revoke).standing == ()

    indented_grant = ENTRY + "  " + BULLET_GRANT + "\n"
    assert _grants(indented_grant) == ()
    indented_revoke = ENTRY + BULLET_GRANT + "\n" + NEXT + "  " + BULLET_REVOKE + "\n"
    assert _reading(indented_revoke).standing == ()


@pytest.mark.parametrize(
    "line",
    [
        BULLET_REVOKE.replace(" ", "\u00a0"),
        BULLET_REVOKE.replace(": D900", ":  D900"),
        BULLET_REVOKE + " trailing words",
        BULLET_REVOKE.replace(": ", "：", 1),
        BULLET_REVOKE.replace("REVOKES", "REVOKE\u200bs"),
        BULLET_REVOKE.lower(),
        "```\n" + BULLET_REVOKE + "\n```",
        "> " + BULLET_REVOKE,
        BULLET_REVOKE.replace("leak_probe", "freeze_generation"),
    ],
)
def test_a_malformed_fenced_quoted_or_wrong_purpose_withdrawal_does_not_withdraw(
    line: str,
) -> None:
    text = ENTRY + BULLET_GRANT + "\n" + NEXT + line + "\n"
    reading = _reading(text)
    assert ("D900", "leak_probe") in reading.standing
    assert ("D900", "leak_probe") not in reading.revocations


def test_a_withdrawal_before_the_grant_or_in_the_same_entry_is_not_undone() -> None:
    before = BULLET_REVOKE + "\n\n" + ENTRY + BULLET_GRANT + "\n"
    reading = _reading(before)
    assert reading.revocations == {("D900", "leak_probe"): ""}
    assert reading.standing == ()

    same_entry = ENTRY + BULLET_GRANT + "\n" + BULLET_REVOKE + "\n" + BULLET_GRANT + "\n"
    reading = _reading(same_entry)
    assert reading.grants == (("D900", "leak_probe"),)
    assert reading.revocations == {("D900", "leak_probe"): "D900"}
    assert reading.standing == ()


def test_a_withdrawn_grant_cannot_issue_even_when_the_access_was_requested_later(
    tmp_path: Path,
) -> None:
    path = _write(tmp_path, ENTRY + BULLET_GRANT + "\n" + NEXT + BULLET_REVOKE + "\n")
    with pytest.raises(frozen.FrozenSplitAccessError, match="withdrawn"):
        frozen.authorize("leak_probe", "D900", path)
    assert frozen.authorizations(path.read_text(encoding="utf-8")) == [("D900", "leak_probe")]
    assert frozen.standing_authorizations(path.read_text(encoding="utf-8")) == []


def test_the_committed_tree_has_no_standing_or_recorded_operator_probe_grant() -> None:
    text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    reading = frozen.read_decisions(text)
    assert not [g for g in reading.standing if g[1] == "leak_probe"]
    assert not [g for g in reading.grants if g[1] == "leak_probe"]
    assert not reading.revocations
