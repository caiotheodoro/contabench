"""Merge-validation backfill records and their cheap controls (DECISIONS.md D191).

These tests read the committed wave-9 record against git and committed evidence. They never run
the heavy historical validations that the collector exists to sequence. The receipt-preservation
controls use temporary receipt directories, not the integration checkout's real receipt cache.
No model output and no `test_frozen` item.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "_merge_validation_backfill", ROOT / "scripts" / "merge_validation_backfill.py"
)
assert _spec is not None and _spec.loader is not None
mvb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mvb)

needs_working_tree = pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(),
    reason="the backfill record is held to git history",
)

RECORD = ROOT / mvb.OUT_DIR_REL / "wave9-integrated.json"
WAVE9_MERGES = [
    "702467a3da77df33a5f12faa2d6174a81d08df7b",
    "810513756134b28dba88b113e54634bdb12598ce",
    "383a442183d09ab5bc2091cd787814e3678c5f59",
    "06b89bd0ad944d212b05bdcbf0a91440902e8244",
    "dd8686d32506018ead89aec77868c9c534281b87",
    "7be874ff3779912ef0b6f1ea24faeb33f92e1b75",
    "c6ac5678e385b927aa439a6124722fc222df1f72",
    "c2374a6e8f8395dee82c8d44a64bb65807ba818e",
    "7903925cd73de313da3f9d5ac5cd7eb2922e0d32",
    "4b385f6ed1421b3c5d5be1cd3bfbb0d8be55f3be",
    "527a8990e856154bbdb9d73b44f1c194c3632369",
]


def record() -> dict:
    return json.loads(RECORD.read_text(encoding="utf-8"))


@needs_working_tree
def test_committed_backfill_record_and_document_are_current() -> None:
    assert mvb.backfill_problems(ROOT) == []


@needs_working_tree
def test_the_wave9_record_is_exactly_the_first_parent_merge_chain() -> None:
    doc = record()
    assert doc["schema"] == mvb.SCHEMA
    assert [row["commit"] for row in doc["rows"]] == WAVE9_MERGES
    assert doc["summary"]["merge_heads"] == len(WAVE9_MERGES)
    for row in doc["rows"]:
        assert len(row["parents"]) == 2
        assert row["first_parent"] == row["parents"][0]
        assert row["merged_lane_tip"] == row["parents"][1]
        assert row["backfill"]["exact_command"].endswith(row["commit"])
        assert row["merge_validation"]["state"] in {
            "validated",
            "validation_failed",
            "collection_failure",
            "receipt_invalid",
            "not_validated",
        }


@needs_working_tree
def test_lane_observations_keep_their_narrow_scope_and_ancestry() -> None:
    doc = record()
    seen = []
    for row in doc["rows"]:
        tip = row["merged_lane_tip"]
        for obs in row["lane_hosted_observations_merged_by_ancestry"]:
            assert "not validation of the merge head" in obs["scope"]
            assert obs["relationship_to_merged_lane_tip"] in {
                "same_commit",
                "ancestor_of_merged_lane_tip",
            }
            observed = obs["observed_commit"]
            assert observed == tip or mvb.is_ancestor(ROOT, observed, tip)
            assert not mvb.is_ancestor(ROOT, observed, row["first_parent"])
            seen.append((observed, obs["run_id"], obs["conclusion"]))
    # The exact observations are committed inputs of the artifact. This assertion does not call
    # a lane failure a merge failure; it only keeps the red lane ancestry from being dropped.
    assert len(seen) == doc["summary"]["lane_hosted_observations_merged_by_ancestry"]
    assert any(conclusion != "success" for _, _, conclusion in seen)


@needs_working_tree
def test_every_wave9_merge_has_the_recursive_decision_scope_exact_green_bar() -> None:
    """Historical merge trees cannot become different trees. The static structural fact is
    therefore stable even after exact red receipts are later backfilled."""
    doc = record()
    for row in doc["rows"]:
        scope = row["recursive_generated_follower"]
        assert scope["entries_arriving_on_the_first_parent_line_at_this_merge"]
        assert scope["decision_scope_test_present"] is True
        assert scope["validate_recipe_invokes_test"] is True
        assert scope["committed_decision_scope_is_certainly_not_the_rebuilt_form"] is True
        assert scope["exact_green_validate_is_structurally_unavailable"] is True
        for entry in scope["entries_arriving_on_the_first_parent_line_at_this_merge"]:
            assert scope["required_decision_scope_arrival"][entry] == {
                "kind": "lane",
                "merge": row["commit"],
                "tip": row["merged_lane_tip"],
            }


@needs_working_tree
def test_a_hand_edited_validation_state_is_not_what_the_inputs_give() -> None:
    doc = record()
    forged = json.loads(json.dumps(doc))
    forged["rows"][0]["merge_validation"]["state"] = (
        "validated"
        if forged["rows"][0]["merge_validation"]["state"] != "validated"
        else "not_validated"
    )
    rebuilt = mvb.build_backfill(ROOT, doc["base"], doc["head"], doc["name"])
    assert forged != rebuilt


def test_an_existing_foreign_receipt_is_preserved_and_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mvb, "receipts_dir", lambda repo: tmp_path)
    sha = WAVE9_MERGES[0]
    foreign = tmp_path / f"{sha}.json"
    foreign.write_text('{"schema":"not-a-receipt"}\n', encoding="utf-8")
    before = foreign.read_text(encoding="utf-8")
    with pytest.raises(RuntimeError, match="preserved"):
        mvb.collect(ROOT, "wave9-integrated", [sha], None, {})
    assert foreign.read_text(encoding="utf-8") == before


def test_an_existing_exact_receipt_is_not_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mvb, "receipts_dir", lambda repo: tmp_path)
    sha = WAVE9_MERGES[0]
    receipt = tmp_path / f"{sha}.json"
    receipt.write_text(
        json.dumps({"schema": "contabench.validate_receipt.v1", "commit": sha, "rc": 2}) + "\n",
        encoding="utf-8",
    )
    before = receipt.read_bytes()
    assert mvb.collect(ROOT, "wave9-integrated", [sha], None, {}) == 0
    assert receipt.read_bytes() == before


def test_a_collector_command_without_a_receipt_is_operational_not_validation_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mvb, "receipts_dir", lambda repo: tmp_path)
    sha = WAVE9_MERGES[0]

    class Done:
        returncode = 1

    monkeypatch.setattr(mvb.subprocess, "run", lambda *args, **kwargs: Done())
    assert mvb.collect(ROOT, "wave9-integrated", [sha], None, {}) == 2
    assert not (tmp_path / f"{sha}.json").exists()
    assert not (tmp_path / "merge_validation_backfill.lock").exists()


def test_the_heavy_collector_is_not_part_of_the_exit_condition() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    validate = makefile.split("validate: ## Exit condition.", 1)[1].split("\n\n", 1)[0]
    assert "merge-validation-backfill-collect" not in validate
    assert "segmented-validate" not in validate
    assert "merge-validation-backfill-check:" in makefile
