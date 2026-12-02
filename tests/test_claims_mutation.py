"""Planted wrong numbers: the committed report is current and the gated scopes have no survivor."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import claims_mutation as cm  # noqa: E402

from contabench.audit import claims_gate as gate  # noqa: E402

REPORT = json.loads(cm.OUT.read_text(encoding="utf-8"))


def test_gated_scopes_are_current_and_have_no_survivor() -> None:
    fast = cm.fast_scopes()
    assert REPORT["claim_evidence"] == fast["claim_evidence"]
    assert REPORT["gated_documents"] == fast["gated_documents"]
    assert REPORT["gated_scopes_have_no_survivor"] is True
    assert REPORT["claim_evidence"]["n_values"] > 0
    assert cm.paper_problems(gate.load_claims()) == []


def test_readme_scope_was_built_from_the_committed_readme_and_tests() -> None:
    """The README scope takes longer, so it is bound by the hashes of what it read."""
    assert REPORT["readme_inputs_sha256"] == cm.readme_inputs(), "run make claims-mutation"
    readme = REPORT["readme"]
    assert readme["tests_failing_before_any_plant"] == []
    assert readme["n_caught"] + readme["n_not_gated"] == readme["n_numbers"]
    assert sum(s["n_numbers"] for s in readme["by_section"].values()) == readme["n_numbers"]
    assert 0 < readme["n_caught"] < readme["n_numbers"], "the README is measured, not gated"


def test_perturbation_keeps_the_format_and_changes_the_value() -> None:
    for number, planted in (("0", "1"), ("9", "0"), ("410.60", "410.61"), ("75%", "76%")):
        assert cm.perturb(number) == planted
    text = "Agreement was 12 of 13 [C-X] and `14` in code.\n"
    assert [text[s:e] for _, s, e in cm.number_spans(text)] == ["12", "13"]
    assert [text[s:e] for _, s, e in cm.number_spans(text, code_is_text=False)] == [
        "12",
        "13",
        "14",
    ]


def test_single_digit_at_the_end_of_a_clause_is_a_number() -> None:
    claims = gate.load_claims()
    for text in ("The count is 0.", "It found 3, then stopped."):
        assert gate.document_problems(text, claims, label="planted"), text
    assert gate.document_problems("See `CONTRACTS.md` section 5.", claims, label="planted") == []


def test_a_paper_source_must_be_gated_and_keep_numbers_out_of_code_spans(tmp_path: Path) -> None:
    claims = {"gated_documents": ["paper/main.md"], "claims": []}
    (tmp_path / "paper").mkdir()
    (tmp_path / "paper" / "main.md").write_text("Accuracy was `91.5%`.\n", encoding="utf-8")
    (tmp_path / "paper" / "appendix.tex").write_text("No figure here.\n", encoding="utf-8")
    problems = cm.paper_problems(claims, tmp_path)
    assert any("appendix.tex: paper source is not in gated_documents" in p for p in problems)
    assert any("main.md:1: number 91.5% is in a code span" in p for p in problems)
    assert not (ROOT / "paper").exists() or cm.paper_problems(gate.load_claims()) == []
