"""Freeze tooling: the readiness report is current, the tree is not ready, the seed stays out."""

from __future__ import annotations

import json
import shutil
import stat
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import freeze_tools as ft  # noqa: E402

KEY = bytes(range(32))
SEED = ft.MIN_SEED + 12345


def test_committed_readiness_is_current_and_says_not_ready() -> None:
    report = ft.readiness()
    assert json.loads(ft.READINESS.read_text(encoding="utf-8")) == report
    assert ft.READINESS.read_text(encoding="utf-8") == ft.render(report)
    by_id = {i["id"]: i for i in report["items"]}
    assert len(by_id) == len(report["items"])
    assert {i["stage"] for i in report["items"]} == set(ft.STAGES)
    # Nothing is tagged and no reviewer has marked the pack; a report that says ready is wrong.
    assert report["ready_to_tag"] is False
    assert by_id["gold-review-bound"]["status"] == "fail"
    assert by_id["no-frozen-answer-in-tree"]["status"] == "pass"
    assert all(
        i["status"] != "pass" for i in report["items"] if i["detail"].startswith("no machine")
    )


def test_rfb_readiness_is_file_bound_and_never_claims_a_fresh_run(tmp_path: Path) -> None:
    item = next(i for i in ft.readiness()["items"] if i["id"] == "rfb-receipt")
    assert item["status"] == "pass"
    assert "receipt-bound files=unmoved" in item["detail"]
    assert "pin=matches" in item["detail"]
    assert "fresh_live_comparison_run=false" in item["detail"]

    from contabench.validators.rfb_diff_fuzz import ENGINE_FILES

    copied = tmp_path / "tree"
    for rel in (
        "data/manifests/rfb_diff_fuzz_receipt.json",
        "data/manifests/rfb_repos_manifest.json",
    ):
        (copied / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, copied / rel)
    for rel in ENGINE_FILES:
        full = "src/contabench/" + rel
        (copied / full).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / full, copied / full)
    assert ft._c_rfb(copied)[0] is True
    target = copied / "src/contabench/rules/tables.py"
    target.write_text(
        target.read_text(encoding="utf-8") + "\n# copied boundary mutation\n", "utf-8"
    )
    passed, detail = ft._c_rfb(copied)
    assert passed is False
    assert "receipt-bound files=moved" in detail
    assert "fresh_live_comparison_run=false" in detail


def test_a_manual_item_never_counts_as_passed(monkeypatch: pytest.MonkeyPatch) -> None:
    always = tuple((i, s, t, src, (lambda root: (True, "ok"))) for i, s, t, src, _ in ft.ITEMS)
    monkeypatch.setattr(ft, "ITEMS", always)
    assert ft.readiness()["ready_to_tag"] is True
    one_manual = (("x", "before_tag", "t", "src", ft._manual("needs a person")), *always[1:])
    monkeypatch.setattr(ft, "ITEMS", one_manual)
    assert ft.readiness()["ready_to_tag"] is False


def test_seed_commitment_opens_only_with_the_seed_and_key() -> None:
    record = ft.commitment_record(SEED, KEY, (42, 137, 999))
    assert ft.record_problems(record) == []
    assert ft.opens(record, SEED, KEY)
    assert not ft.opens(record, SEED + 1, KEY)
    assert not ft.opens(record, SEED, bytes(32))
    assert str(SEED) not in json.dumps(record) and KEY.hex() not in json.dumps(record)
    revealed = {**record, "revealed": {"seed": str(SEED), "key_hex": KEY.hex()}}
    assert ft.record_problems(revealed) == []
    wrong = {**record, "revealed": {"seed": str(SEED + 1), "key_hex": KEY.hex()}}
    assert any("do not open" in p for p in ft.record_problems(wrong))
    assert ft.record_problems({**record, "commitment": "abc"})
    assert ft.file_commitment(b"x", KEY) != ft.file_commitment(b"x", bytes(32))


def test_published_and_small_seeds_are_refused() -> None:
    from contabench.generators.suite import SPLIT_SEEDS

    for seed in (*SPLIT_SEEDS.values(), 2**40):
        with pytest.raises(ft.FreezeError):
            ft.commitment_record(seed, KEY, tuple(SPLIT_SEEDS.values()))


def test_secret_lives_outside_the_repository_and_is_never_overwritten(tmp_path: Path) -> None:
    with pytest.raises(ft.FreezeError):
        ft.new_secret(ROOT / "data" / "secret.json")
    assert not (ROOT / "data" / "secret.json").exists()
    path = tmp_path / "secret.json"
    ft.new_secret(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    seed, key = ft.load_secret(path)
    assert seed >= ft.MIN_SEED and len(key) == ft.KEY_BYTES
    with pytest.raises(ft.FreezeError):
        ft.new_secret(path)
    with pytest.raises(ft.FreezeError):
        ft.load_secret(ROOT / "uv.lock")


def test_no_commitment_or_tagged_claim_is_in_the_tree_and_the_tool_never_generates() -> None:
    if ft.COMMITMENT.exists():
        assert ft.record_problems(json.loads(ft.COMMITMENT.read_text(encoding="utf-8"))) == []
    source = (ROOT / "scripts" / "freeze_tools.py").read_text(encoding="utf-8")
    assert "generate_full_split" not in source and "git tag" not in source
    assert '["git", "tag"' not in source and '"push"' not in source
