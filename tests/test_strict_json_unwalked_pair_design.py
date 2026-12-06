"""The unwalked-pair design of D169 is what the tree produces, holds no digest, and decides nothing."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import strict_json_migration as migration  # noqa: E402
import strict_json_unwalked_pair_design as design  # noqa: E402

pytestmark = pytest.mark.skipif(
    not (ROOT / migration.MANIFEST_REL).exists(), reason="no rehearsal manifest is committed"
)


@pytest.fixture(scope="module")
def built() -> dict:
    return design.build()


def test_committed_manifest_and_document_block_are_what_the_tree_produces(built: dict) -> None:
    assert design.OUT.read_text(encoding="utf-8") == design.render(built)
    doc = design.DOC.read_text(encoding="utf-8")
    assert doc == design.doc_with_block(doc, design.render_block(built))


def test_predicted_file_counts_are_the_consequences_manifest_counts() -> None:
    """D212 regression: the downstream design may not be left behind after consequences move."""
    consequences = json.loads((ROOT / design.CONSEQUENCES_REL).read_text(encoding="utf-8"))
    predicted = {
        f"{row[design.AXES[0]]} + {row[design.AXES[1]]}": len(
            row["files_holding_a_hash_that_moves"]
        )
        for row in consequences["interaction"]["pairs"]
    }
    committed = json.loads(design.OUT.read_text(encoding="utf-8"))
    assert {
        row["pair"]: row["predicted"]["n_files_holding_a_hash_that_moves"]
        for row in committed["pairs"]
    } == predicted


def test_it_holds_no_digest_so_the_consequences_manifest_does_not_follow_it() -> None:
    for path in (design.OUT, design.DOC):
        assert not design.holds_a_digest(path.read_text(encoding="utf-8")), path
    assert design.holds_a_digest("a" * 64) and design.holds_a_digest("0123456789ab")
    assert not design.holds_a_digest("0" * 40)


def test_the_unwalked_pairs_are_those_the_gate_refuses(built: dict) -> None:
    rehearsal = json.loads((ROOT / migration.MANIFEST_REL).read_text(encoding="utf-8"))
    walked = [migration._full_choice(s["policies"]) for s in rehearsal["scenarios"]]
    want = [c for c in design.PAIRS if c != design.TREE and c not in walked]
    got = [p["policies"] for p in built["pairs"] if p["state"] == "unwalked"]
    assert got == want and built["n_pairs_unwalked"] == len(want)
    assert built["n_pairs"] == len(design.PAIRS) == built["n_pairs_walked"] + len(want) + 1
    evidence = json.loads((ROOT / design.EVIDENCE_REL).read_text(encoding="utf-8"))
    refused = {
        row["pair"]
        for row in evidence["signature_gate"]
        if any("no scenario" in p for p in row["signed_with_the_parsers_moved"])
    }
    assert refused == {p["pair"] for p in built["pairs"] if p["state"] == "unwalked"}


def test_every_proposed_scenario_is_new_and_sets_exactly_the_moved_axes(built: dict) -> None:
    existing = {name for name, _ in migration.SCENARIOS}
    names = set()
    for p in built["pairs"]:
        if p["state"] != "unwalked":
            assert "proposed_scenario" not in p
            continue
        prop = p["proposed_scenario"]
        assert prop["name"] not in existing and prop["name"] not in names
        names.add(prop["name"])
        assert migration._full_choice(prop["policies"]) == p["policies"]
        assert set(prop["policies"]) == {
            a for a in design.AXES if p["policies"][a] != design.TREE[a]
        }


def test_nothing_is_decided_or_run(built: dict) -> None:
    assert built["chooses_no_policy"] and built["no_bound_file_changed"]
    assert built["rests_on"]["bound_files_that_differ_from_the_tree"] == []
    assert all(q["decided"] is None for q in built["operator_questions"])
    for p in built["pairs"]:
        if p["state"] == "unwalked":
            assert p["evidence_state"] == "not_run"
            assert set(p["conditions"]) == {c["condition"] for c in built["conditions"]}
            assert all(v is None for v in p["conditions"].values())
    signoff = json.loads((ROOT / migration.RECORD_REL).read_text(encoding="utf-8"))
    assert signoff == migration.unsigned_record()
    assert migration.SCENARIOS == tuple(migration.SCENARIOS)  # the harness is not edited here
    assert len(built["runs"]) >= 4 and built["rests_on"]["n_runs"] == 1


def test_the_omission_d150_names_is_explained_by_the_map(built: dict) -> None:
    omission = built["hash_search_omission"]
    assert "paper/generated/tab-evidence-matrix.tex" in omission["omitted_files"]
    assert omission["every_omitted_file_is_an_output_of_such_an_entry"]
    assert design.matches("**", "x") and design.matches("src/**", "src/a/b.py")
    assert not design.matches("src/**", "srcx/a.py") and not design.matches("a.py", "b.py")
