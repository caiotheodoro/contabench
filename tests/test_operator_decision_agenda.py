"""The owner/operator execution agenda of D184 is what the committed artifacts give and
still decides nothing."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _module():
    if "operator_decision_agenda" in sys.modules:
        return sys.modules["operator_decision_agenda"]
    spec = importlib.util.spec_from_file_location(
        "operator_decision_agenda", ROOT / "scripts" / "operator_decision_agenda.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["operator_decision_agenda"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def built():
    return _module().outputs(ROOT)


def test_committed_agenda_files_are_what_the_tree_gives(built):
    files, _ = built
    for rel, text in files.items():
        assert (ROOT / rel).read_text(encoding="utf-8") == text, (
            f"{rel} is stale; run make operator-decision-agenda"
        )


def test_nothing_is_decided_recommended_signed_or_authorized(built):
    _, m = built
    assert m["decides"] == m["recommends"] == m["signs"] == m["authorizes"] == []
    assert m["refusals"] == []
    assert m["counts"]["register_rows_decided"] == 0
    assert all(r["decision"] is None for r in m["decision_items"])


def test_counts_and_rows_match_the_committed_register_and_closure_matrix(built):
    _, m = built
    register = json.loads((ROOT / "data/manifests/operator_decision_register.json").read_text())
    matrix = json.loads((ROOT / "data/manifests/closure_matrix.json").read_text())
    rowed = {
        g["gate"] if isinstance(g, dict) else g
        for r in register["rows"]
        for g in r["closure_gates"]
    }
    open_decisions = [
        g["id"]
        for g in matrix["gates"]
        if g["kind"] == "decision" and g["owner"] in ("operator", "owner") and g["state"] == "open"
    ]
    assert m["counts"]["register_rows"] == register["n_rows"]
    assert m["counts"]["register_rows_undecided"] == register["n_undecided"]
    assert m["counts"]["open_owner_operator_decision_gates"] == len(open_decisions)
    assert m["counts"]["open_decision_gates_without_register_rows"] == len(
        set(open_decisions) - rowed
    )
    assert [r["id"] for r in m["decision_items"]] == [r["id"] for r in register["rows"]]
    assert sorted(x["gate"] for x in m["unrowed_decision_gate_items"]) == sorted(
        set(open_decisions) - rowed
    )


def test_every_item_has_exact_evidence_and_a_consequence(built):
    _, m = built
    for item in m["decision_items"]:
        assert item["exact_evidence_needed"], item["id"]
        assert item["consequences_of_no_decision"]["machine_visible"], item["id"]
        recording = item["exact_evidence_needed"][0]
        assert recording["kind"] == "recording_rule"
        assert "dated entry" in recording["exact"] or "record" in recording["exact"]
    for item in m["unrowed_decision_gate_items"]:
        assert item["exact_evidence_needed"], item["gate"]
        assert item["consequences_of_no_decision"]["machine_visible"], item["gate"]


def test_minimum_subsets_close_row_dependencies_and_shared_gates(built):
    _, m = built
    rows = {r["id"]: r for r in m["decision_items"]}
    for name, subset in m["minimum_sufficient_decision_subsets"].items():
        chosen = set(subset["register_rows"])
        assert chosen <= set(rows), name
        for rid in chosen:
            assert {d["row"] for d in rows[rid]["comes_after_register_rows"]} <= chosen, (name, rid)
        gates = {g for rid in chosen for g in rows[rid]["closure_gates"]}
        for rid, row in rows.items():
            if set(row["closure_gates"]) & gates:
                assert rid in chosen, (name, rid)


def test_action_subsets_cover_the_closure_matrix_decision_reasons(built):
    _, m = built
    for action in ("tag", "leak_probe", "freeze_generation", "confirmatory_run"):
        subset = m["minimum_sufficient_decision_subsets"][action]
        assert subset["register_rows"]
        assert subset["minimum_rule"]
        assert subset["non_decision_work_still_outside_the_subset"], action
        if action != "leak_probe":
            assert "mutants-report-policy" in subset["register_rows"]
    probe = m["minimum_sufficient_decision_subsets"]["leak_probe"]
    assert "gb-probe-authorization" in probe["register_rows"]
    for row in (
        "gb-generator-changes-before-the-tag",
        "gb-one-entry-one-probe",
        "gb-commit-and-clean-tree-in-the-record",
    ):
        assert row in probe["register_rows"]


def test_packages_are_anchored_in_committed_records(built):
    _, m = built
    packages = {p["id"]: p for p in m["packages"]}
    gb_record = json.loads((ROOT / "data/manifests/gb_renewal_record.json").read_text())
    gb_rows = packages["gb-renewal-record"]["register_rows"]
    assert len(gb_rows) == len(gb_record["choices"])
    review_path = json.loads((ROOT / "data/manifests/review_production_path.json").read_text())
    assert (
        packages["professional-review-before-kit"]["basis"][0]["artifact"]
        == "data/manifests/review_production_path.json"
    )
    assert review_path["operator_decisions_open"]
    strict = json.loads((ROOT / "data/manifests/strict_json_decision_evidence.json").read_text())
    expected_unwalked = sorted(
        x["pair"] for x in strict["signature_gate"] if x["walked_as"] is None
    )
    assert sorted(packages["strict-json-signoff"]["unwalked_pairs"]) == expected_unwalked


def test_push_gate_and_merge_chain_policy_is_a_controlled_undecided_package(built):
    _, m = built
    packages = {p["id"]: p for p in m["packages"]}
    package = packages["push-gate-and-merge-chain-policy"]
    assert package["register_rows"] == [
        "merge-chain-validation-policy",
        "push-gate-installation-policy",
    ]
    barrier = json.loads(
        (
            ROOT / "data/integration/merge_validation_structural_barrier/wave9-integrated.json"
        ).read_text()
    )
    assert package["controlled_options"]["push-gate-installation-policy"] == [
        row["id"] for row in barrier["push_gate_installation"]["policy_options_not_chosen"]
    ]
    assert package["controlled_options"]["merge-chain-validation-policy"] == [
        row["id"] for row in barrier["merge_chain_policy_options_not_chosen"]
    ]
    assert barrier["policy_state"]["push_gate_installation"]["decision"] is None
    assert barrier["policy_state"]["merge_chain_validation"]["decision"] is None
    assert package["unrowed_decision_gates"] == []
    assert any("not validate a merge head" in x for x in package["not_evidence_and_not_permission"])
    for subset in m["minimum_sufficient_decision_subsets"].values():
        assert "push-gate-installation-policy" not in subset["register_rows"]
        assert "merge-chain-validation-policy" not in subset["register_rows"]


def test_prose_detection_reports_owner_as_well_as_operator(built):
    _, m = built
    assert m["prose_detection"]["roles_read"] == ["operator", "owner"]
    assert any(
        "operator|owner" in pattern or "(?:operator|owner)" in pattern
        for pattern in m["prose_detection"]["patterns"]
    )
    assert m["prose_detection"]["sentences_flagged_and_not_listed"] == 0
