"""Concrete patch form of the signing-reader repair package (DECISIONS.md D181).

The behavioural evidence is in `test_signing_reader_parity.py`, whose candidates are applied to
loaded readers in memory. These tests hold the smallest file edits as patches: each unapplied
prototype applies to a scratch copy and reverses to the committed bytes, and the rollback patch
of the H4 repair applied in this tree round-trips. No patch is applied to the tree.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / "data" / "signing_reader_prototypes"

PROTOTYPES = {
    "strict_withdrawal_any_white_space.patch": "scripts/strict_json_migration.py",
    "strict_line_names_a_packet_policy.patch": "scripts/strict_json_migration.py",
    "authorization_bullet_needs_text.patch": "src/contabench/frozen.py",
    "authorization_withdrawal_any_white_space.patch": "src/contabench/frozen.py",
}


def _apply(scratch: Path, patch: Path, *flags: str) -> None:
    subprocess.run(
        ["git", "apply", *flags, str(patch)],
        cwd=scratch,
        check=True,
        capture_output=True,
        text=True,
    )


def _copy_target(scratch: Path, rel: str) -> Path:
    target = scratch / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / rel, target)
    return target


def test_each_unapplied_prototype_applies_and_reverses_to_the_committed_bytes(tmp_path) -> None:
    for name, rel in PROTOTYPES.items():
        scratch = tmp_path / name.removesuffix(".patch")
        target = _copy_target(scratch, rel)
        before = target.read_bytes()
        patch = PATCHES / name
        _apply(scratch, patch)
        assert target.read_bytes() != before, name
        _apply(scratch, patch, "-R")
        assert target.read_bytes() == before, name


def test_the_two_strict_prototypes_compose_in_scratch(tmp_path) -> None:
    rel = "scripts/strict_json_migration.py"
    target = _copy_target(tmp_path, rel)
    before = target.read_bytes()
    for name in (
        "strict_withdrawal_any_white_space.patch",
        "strict_line_names_a_packet_policy.patch",
    ):
        _apply(tmp_path, PATCHES / name)
    text = target.read_text(encoding="utf-8")
    assert r'_WITHDRAWS_ANYWHERE = re.compile(rf"{WITHDRAW_MARKER}:?[^\S\n]*`?(D\d{{3}})")' in text
    assert "amount_type=([a-z_]+) t1_real_envelope=([a-z_]+)" not in text
    for name in (
        "strict_line_names_a_packet_policy.patch",
        "strict_withdrawal_any_white_space.patch",
    ):
        _apply(tmp_path, PATCHES / name, "-R")
    assert target.read_bytes() == before


def test_the_two_authorization_prototypes_compose_in_scratch(tmp_path) -> None:
    rel = "src/contabench/frozen.py"
    target = _copy_target(tmp_path, rel)
    before = target.read_bytes()
    for name in (
        "authorization_bullet_needs_text.patch",
        "authorization_withdrawal_any_white_space.patch",
    ):
        _apply(tmp_path, PATCHES / name)
    text = target.read_text(encoding="utf-8")
    assert r'_BULLET_LINE = re.compile(r"[-*][ \t]+\S")' in text
    assert "_REVOKE_LINE" in text
    assert "or _REVOKE_LINE.fullmatch(line)" in text
    assert "{MARKER}|{REVOKE_MARKER}" not in text
    for name in (
        "authorization_withdrawal_any_white_space.patch",
        "authorization_bullet_needs_text.patch",
    ):
        _apply(tmp_path, PATCHES / name, "-R")
    assert target.read_bytes() == before


def test_the_exact_authorization_patches_change_the_scripted_reader_behavior(tmp_path) -> None:
    """The exact patched `frozen.py` is imported from scratch, not approximated in memory."""
    rel = "src/contabench/frozen.py"
    target = _copy_target(tmp_path, rel)
    for name in (
        "authorization_bullet_needs_text.patch",
        "authorization_withdrawal_any_white_space.patch",
    ):
        _apply(tmp_path, PATCHES / name)
    spec = importlib.util.spec_from_file_location("patched_frozen", target)
    assert spec is not None and spec.loader is not None
    patched = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = patched
    try:
        spec.loader.exec_module(patched)
    finally:
        sys.modules.pop(spec.name, None)

    head = "## 2026-12-04 — D901: an entry made up for this test\n"
    grant = f"{patched.MARKER}: D901 leak_probe"
    plain = f"{head}\n{grant}\n\nMore.\n\n"
    assert patched.read_decisions(plain).standing == (("D901", "leak_probe"),)
    for gap in (" ", "  ", "\t", "\u00a0", "\u2003", "\u202f"):
        withdrawal = f"{patched.REVOKE_MARKER}:{gap}D901{gap}leak_probe\n"
        assert patched.read_decisions(plain + withdrawal).standing == (), repr(gap)
    for gap in ("", "\u200b"):
        withdrawal = f"{patched.REVOKE_MARKER}:{gap}D901{gap}leak_probe\n"
        assert patched.read_decisions(plain + withdrawal).standing == (("D901", "leak_probe"),)
    for marker in ("- ", "-  ", "* "):
        hidden = f"{head}\n{grant}\n{marker}\nMore.\n"
        assert patched.read_decisions(hidden).standing == (), repr(marker)


def test_the_applied_h4_repair_has_an_exact_rollback_round_trip(tmp_path) -> None:
    rel = "scripts/h4_signoff.py"
    target = _copy_target(tmp_path, rel)
    repaired = target.read_bytes()
    rollback = PATCHES / "h4_withdrawal_and_empty_bullet.rollback.patch"
    forward = PATCHES / "h4_withdrawal_and_empty_bullet.applied.patch"
    _apply(tmp_path, rollback)
    text = target.read_text(encoding="utf-8")
    assert r'_WITHDRAWAL = re.compile(rf"{WITHDRAW_MARKER}: (?P<wid>D[0-9]{{3}})' in text
    assert r'_BULLET = re.compile(r"[-*] ")' in text
    _apply(tmp_path, forward)
    assert target.read_bytes() == repaired
