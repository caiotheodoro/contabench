"""The decision evidence of D139 is what the tree produces, and says only what its sources say."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import strict_json_decision_evidence as evidence  # noqa: E402
import strict_json_migration as migration  # noqa: E402

pytestmark = pytest.mark.skipif(
    not (ROOT / migration.MANIFEST_REL).exists(), reason="no rehearsal manifest is committed"
)


@pytest.fixture(scope="module")
def built() -> dict:
    return evidence.build()


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(evidence.OUT.read_text(encoding="utf-8"))


def test_committed_manifest_and_document_block_are_what_the_tree_produces(built: dict) -> None:
    assert evidence.OUT.read_text(encoding="utf-8") == evidence.render(built)
    doc = evidence.DOC.read_text(encoding="utf-8")
    assert doc == evidence.doc_with_block(doc, evidence.render_block(built))


def test_it_holds_no_digest_so_the_consequences_manifest_does_not_follow_it() -> None:
    for path in (evidence.OUT, evidence.DOC):
        assert not re.search(r"[0-9a-f]{64}", path.read_text(encoding="utf-8")), path.name
    holders = json.loads((ROOT / "data/manifests/strict_json_policy_consequences.json").read_text())
    assert (
        evidence.OUT.relative_to(ROOT).as_posix()
        not in holders["reversal"]["hash_holders"]["files"]
    )


def test_nothing_is_chosen_signed_or_written(committed: dict) -> None:
    assert committed["chooses_no_policy"] and committed["no_signature_written"]
    assert committed["no_parser_changed"] and committed["no_test_frozen_item"]
    assert committed["inputs"]["signoff_record"]["status"] == "unsigned"
    assert committed["inputs"]["signoff_record"]["signatures_in_force_in_decisions_md"] == []
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert evidence.PROBE_ENTRY not in decisions
    assert not re.search(rf"^{migration.SIGN_MARKER}: D\d{{3}} ", decisions, re.MULTILINE)
    assert migration.tree_status(ROOT)["amount_type"]["by_source"] == evidence.TREE["amount_type"]
    assert (
        migration.tree_status(ROOT)["t1_real_envelope"]["by_source"]
        == evidence.TREE["t1_real_envelope"]
    )


def test_every_pair_and_policy_has_a_row(committed: dict) -> None:
    names = [evidence._pair_name(choice) for choice in evidence.PAIRS]
    assert [row["pair"] for row in committed["signature_gate"]] == names
    assert [row["pair"] for row in committed["restoration"]["source_round_trips"]["pairs"]] == names
    for axis in evidence.AXES:
        assert [r["policy"] for r in committed["options"][axis]] == list(evidence.POLICIES[axis])
    scenarios = [name for name, _ in migration.SCENARIOS]
    assert [r["scenario"] for r in committed["prediction_against_walk"]] == scenarios


def test_the_gate_holds_exactly_the_tree_and_the_walked_pairs(committed: dict) -> None:
    walked = {
        evidence._pair_name(migration._full_choice(partial)) for _, partial in migration.SCENARIOS
    }
    for row in committed["signature_gate"]:
        stands = not row["signed_with_the_parsers_moved"]
        assert stands == (row["is_the_tree"] or row["pair"] in walked), row["pair"]
        assert row["signed_with_the_parsers_moved_then_withdrawn"], row["pair"]
        assert row["record_and_parsers_moved_with_no_signing_line"], row["pair"]
        if not row["is_the_tree"]:
            assert row["signed_with_the_parsers_as_they_are"], row["pair"]


def test_a_planted_difference_between_a_variant_and_its_policy_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A variant that reads what its policy refuses must show as a difference, not as agreement."""
    loose = dict(migration.ENVELOPE_VARIANTS)
    loose["one_bare_object"] = loose["first_to_last_brace"]
    monkeypatch.setitem(migration.REGIONS, "t1_real_envelope", (migration.ENVELOPE_FILE, loose))
    report = evidence._variant_readings([])
    differing = {
        (row["policy"], row["texts"])
        for row in report["comparisons"]
        if row["n_read_differently_by_the_variant_and_the_policy"]
    }
    assert ("one_bare_object", "texts aimed at the variants") in differing
    assert all(policy == "one_bare_object" for policy, _ in differing)


def test_a_planted_unrestored_scenario_and_an_unpredicted_file_are_reported() -> None:
    rehearsal = json.loads((ROOT / migration.MANIFEST_REL).read_text(encoding="utf-8"))
    report = json.loads(evidence.consequences.OUT.read_text(encoding="utf-8"))
    scenario = rehearsal["scenarios"][0]
    scenario["reversal"]["tree_restored_byte_for_byte"] = False
    scenario["reversal"]["files_not_restored"] = ["README.md"]
    scenario["files_moved"].append({"path": "docs/PLANTED.md", "kind": "text"})
    stage = evidence._stage_restoration(rehearsal)[1]
    assert stage["every_byte_as_before"] is False and stage["files_left_different"] == ["README.md"]
    row = evidence._prediction_against_walk(report, rehearsal)[0]
    assert {
        "path": "docs/PLANTED.md",
        "what": "not found by the hash search and predicted nowhere",
    } in row["files"]["moved_and_not_predicted"]
    gate = {r["pair"]: r for r in evidence._gate(rehearsal)}
    name = evidence._pair_name(migration._full_choice(scenario["policies"]))
    assert "the rehearsal of this pair did not hold" in gate[name]["signed_with_the_parsers_moved"]


def test_the_working_tree_parsers_are_not_touched_by_a_build(built: dict) -> None:
    for axis in evidence.AXES:
        assert migration.source_policy(ROOT, axis) == evidence.TREE[axis]
    assert not [name for name in sys.modules if "__variant_" in name]
    assert (
        built["restoration"]["source_round_trips"]["routes_whose_bytes_depend_on_the_start"] == []
    )
