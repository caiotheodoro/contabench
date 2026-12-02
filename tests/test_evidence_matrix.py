"""Evidence matrix and outline slots: generated blocks are current; a slot cannot read
"exists" while something it names is absent."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_evidence_matrix as bem  # noqa: E402

from contabench.audit import claims_gate as gate  # noqa: E402
from contabench.audit.positioning import load_json  # noqa: E402

OUTLINE = load_json(ROOT / bem.OUTLINE_DATA)


def test_generated_blocks_are_current() -> None:
    assert bem.problems() == []


def test_every_claim_and_every_named_work_has_a_row() -> None:
    claims = gate.load_claims()["claims"]
    matrix = bem.render_claim_matrix()
    assert all(f"| {c['id']} |" in matrix for c in claims)
    pairs = sum(len(c.get("prior_art", [])) for c in claims)
    assert len(bem.render_positioning_matrix().splitlines()) == pairs + 2
    open_rows = [ln for ln in matrix.splitlines() if "| open |" in ln]
    assert open_rows and not [ln for ln in open_rows if ln.endswith("| nothing |")]


def test_a_slot_reads_exists_only_when_every_need_is_met() -> None:
    assert bem.need_state({"path": "uv.lock"}) is None
    assert "not in the tree" in bem.need_state({"path": "paper/not_written.tex"})
    card = {"path": "MEASUREMENT_CARD.json", "pointer": "/split"}
    assert bem.need_state({**card, "equals": "dev"}) is None
    assert bem.need_state({**card, "equals": "test_frozen"})
    assert bem.need_state({"path": "MEASUREMENT_CARD.json", "pointer": "/no/such"})
    assert bem.need_state({"claim_supported": "C-RFB-AGREE"}) is None
    assert "open" in bem.need_state({"claim_supported": "C-TEMPORAL-FINDING"})
    blocks = bem.render_outline_blocks(OUTLINE)
    review = next(
        ln for ln in blocks["slots-validation"].splitlines() if "Professional review" in ln
    )
    assert "missing: C-GOLD-REVIEW is open" in review
    floors = blocks["slots-floors"]
    assert "exists" in floors and "missing: the pilot is withdrawn" in floors


def test_a_malformed_slot_is_reported() -> None:
    outline = copy.deepcopy(OUTLINE)
    outline["sections"][0]["slots"][0]["claims"] = ["C-NOPE"]
    assert any("unknown claim" in p for p in bem.outline_problems(outline))
    outline = copy.deepcopy(OUTLINE)
    outline["sections"][0]["slots"][0]["needs"] = []
    assert bem.outline_problems(outline)
