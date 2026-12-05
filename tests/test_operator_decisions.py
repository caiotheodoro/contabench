"""The operator decision register of D171 is what the tree gives, decides nothing, and refuses
each scripted case it has to refuse."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _module():
    if "operator_decisions" in sys.modules:
        return sys.modules["operator_decisions"]
    spec = importlib.util.spec_from_file_location(
        "operator_decisions", ROOT / "scripts" / "operator_decisions.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["operator_decisions"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def built():
    return _module().outputs(ROOT)


def test_committed_register_and_document_are_what_the_tree_gives(built):
    files, _ = built
    for rel, text in files.items():
        assert (ROOT / rel).read_text(encoding="utf-8") == text, (
            f"{rel} is stale; run make operator-decisions"
        )


def test_nothing_is_refused_and_nothing_is_decided(built):
    _, m = built
    assert m["refusals"] == []
    assert m["decides"] == [] and m["recommends"] == []
    assert m["n_decided"] == 0 and m["n_undecided"] == m["n_rows"]
    spec = _module().load_spec(ROOT)
    assert all(r["decision"] is None and r["decided_by"] is None for r in spec["rows"])


def test_every_scripted_case_behaves_as_expected(built):
    _, m = built
    bad = [c for c in m["controls"] if not c["as_expected"]]
    assert bad == []
    refused = [c for c in m["controls"] if c["has_to_be_refused"]]
    assert refused and all(c["refused"] for c in refused)
    assert any(not c["has_to_be_refused"] for c in m["controls"])


def test_every_listed_question_has_a_row(built):
    _, m = built
    for lst in m["coverage"]["question_lists"]:
        assert all(row is not None for row in lst["questions"].values()), lst["read_from"]
    assert m["coverage"]["closure_gates_in_scope_without_a_row"] == []


def test_every_row_has_a_null_state_a_consequence_and_a_way_of_recording(built):
    _, m = built
    for r in m["rows"]:
        assert r["null_states"] and all(s["open"] for s in r["null_states"]), r["id"]
        assert r["consequences"], r["id"]
        assert r["recorded_by"] in m["ways_of_recording"], r["id"]
        assert r["options"], r["id"]
        assert r["closure_gates"] or r["no_gate_because"], r["id"]


@pytest.mark.parametrize(
    "sentence, flagged",
    [
        ("The operator decided the amount type.", True),
        ("The operator has signed the strict-parsing record.", True),
        ("The owner decided the mutation-report policy.", True),
        ("The mutation-report policy was chosen by the owner.", True),
        ("The loss profiles were chosen by the operator.", True),
        ("O operador decidiu a política.", True),
        ("The operator has not decided the amount type.", False),
        ("Nothing is decided until the operator signs.", False),
        ("Whether the operator approved it stays open.", False),
    ],
)
def test_prose_reader(sentence, flagged):
    assert _module().implies_a_decision(sentence) is flagged


def test_the_roadmap_records_in_scope_are_watched_and_open(built):
    _, m = built
    for rec in m["paper_roadmap_operator_records"]:
        assert rec["open"], rec["id"]
        if rec["issue"] in m["issues_in_scope"] and rec["pointer"] != "/status":
            assert rec["row"] is not None, rec["id"]
