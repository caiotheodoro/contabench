"""The L4 evidence manifest and review packet are of this tree, and L4 is still open as recorded.

L4 (docs/STATUTE_LEGAL_AUDIT.md, DECISIONS.md D116): through 2026 the engine denies the legacy
credit on `is_personal_consumption` and cites no rule. D129 corrected nothing and wrote a packet
that names every affected `dev` and `val_cal` item. A change that settles L4 makes a test here
fail; it then rewrites the manifest, the packet and the entry that records it.
"""

from __future__ import annotations

import importlib.util
import json
import lzma
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "manifests" / "l4_credit_evidence.json"
PACKET = ROOT / "docs" / "L4_REVIEW_PACKET.md"
AUDIT = ROOT / "data" / "manifests" / "statute_legal_audit.json"
SPLITS = ("dev", "val_cal")


def _script():
    spec = importlib.util.spec_from_file_location(
        "l4_credit_evidence", ROOT / "scripts" / "l4_credit_evidence.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _doc() -> dict:
    return json.loads(MANIFEST.read_text("utf-8"))


def test_manifest_and_packet_are_rebuilt_byte_for_byte() -> None:
    mod = _script()
    built = mod.build()
    assert json.dumps(built, ensure_ascii=False, indent=1) + "\n" == MANIFEST.read_text("utf-8")
    assert mod.render(built) == PACKET.read_text("utf-8")


def test_no_frozen_item_no_model_and_no_correction() -> None:
    doc = _doc()
    assert doc["generated"] == ["dev", "val_cal"]
    assert doc["not_generated"] == ["test_frozen"]
    assert doc["calls_no_model"] is True
    assert doc["correction_made"] is False
    assert _script().SPLITS == SPLITS


def test_counts_agree_with_the_legal_audit_manifest() -> None:
    """Two scripts count the same items; neither is the other's source."""
    audit = json.loads(AUDIT.read_text("utf-8"))["engine_against_text"]["generated_items"]
    for split in SPLITS:
        mine, theirs = _doc()["affected_items"][split], audit[split]
        assert (
            mine["t6_items_with_the_flag_through_2026"]
            == theirs["items_personal_consumption_through_2026"]
        )
        assert (
            mine["of_those_gold_credit_moves_with_the_flag"]
            == theirs["of_those_gold_credit_moves_with_the_flag"]
        )
        assert (
            mine["moving_items_with_no_cited_rule"]
            == theirs["of_those_no_proof_step_cites_a_rule_for_the_denial"]
        )


def test_item_rows_are_consistent_and_every_one_is_in_the_packet() -> None:
    packet = PACKET.read_text("utf-8")
    seen = 0
    for split in SPLITS:
        block = _doc()["affected_items"][split]
        rows = block["items"]
        assert len(rows) == block["t6_items_with_the_flag_through_2026"]
        assert block["t7_steps_with_the_flag_through_2026"] == 0
        assert block["of_those_citing_the_rule"] == block["t6_items_with_the_flag_from_2027"]
        for r in rows:
            seen += 1
            assert r["task_id"].startswith(f"{split}_T6_")
            assert date.fromisoformat(r["as_of"]).year <= 2026
            assert f"| `{r['task_id']}` | {r['as_of']} |" in packet
            assert r["gold_recoverable_credit_brl"] == "0.00"
            assert r["a_proof_step_cites_a_rule_for_the_denial"] is False
            assert r["prompt_states_the_denial_as_a_benchmark_hypothesis"] is True
            assert r["gold_moves_with_the_flag"] == (r["why_the_flag_is_inert"] is None)
            if r["gold_moves_with_the_flag"]:
                assert r["credit_with_the_flag_false_brl"] == r["prior_stage_tax_paid_brl"]
                assert r["regime"] == "lucro_real"
                assert r["primary_tax_moves_with_the_flag"] is True
            else:
                assert r["credit_with_the_flag_false_brl"] == "0.00"
                assert r["primary_tax_with_the_flag_false_brl"] == r["gold_primary_tax_brl"]
            if split != "dev":
                assert r["in_review_pack"] is False
    assert seen > 0


def test_an_item_row_is_what_the_generator_and_engine_give() -> None:
    """Independent of the script: regenerate `dev`, flip the flag, compare with the rows."""
    from contabench.generators.suite import generate_full_split
    from contabench.rules.transition import evaluate_transition

    items, _ = generate_full_split("dev")
    flagged = {
        it.task_id: it
        for it in items
        if it.family == "T6_transition_calc"
        and it.facts.get("is_personal_consumption")
        and it.as_of.year <= 2026
    }
    rows = {r["task_id"]: r for r in _doc()["affected_items"]["dev"]["items"]}
    assert set(rows) == set(flagged)
    for task_id, it in flagged.items():
        other, steps = evaluate_transition(
            {**it.facts, "is_personal_consumption": False}, it.as_of, it.rate_schedule
        )
        assert rows[task_id]["credit_with_the_flag_false_brl"] == other["recoverable_credit_brl"]
        assert rows[task_id]["gold_primary_tax_brl"] == it.ground_truth["primary_tax_brl"]
        assert "LC214_ART57_PERSONAL_CONSUMPTION" not in {s.rule_id for s in it.proof_dag}


def test_every_quoted_line_is_in_its_archived_page() -> None:
    text = _doc()["committed_text"]
    assert text["every_line_found"] is True
    mod, packet = _script(), PACKET.read_text("utf-8")
    for row in text["lines"]:
        page = mod.text_in_force(lzma.decompress((ROOT / row["archived_page"]).read_bytes()))
        assert row["line"] in page.split("\n")
        assert row["lines_matching"] == 1
        assert f"  > {row['line']}" in packet


def test_the_reasons_no_citation_was_added_still_hold() -> None:
    """Each is a fact of the tree. When one flips, L4 can be reopened with new evidence."""
    doc = _doc()
    why = doc["why_no_correction"]
    assert why == {
        "a_committed_text_in_force_through_2026_names_personal_use_or_consumption": False,
        "a_legacy_credit_line_is_in_a_corpus_excerpt": False,
        "an_ipi_statute_is_among_the_corpus_sources": False,
        "a_moving_item_prompt_says_which_tax_the_prior_stage_amount_is": False,
        "every_moving_item_prompt_states_the_denial_as_a_hypothesis": True,
        "the_contract_lists_it_as_a_convention": False,
    }
    text = doc["committed_text"]
    assert text["of_those_valid_through_2026"] == []
    assert text["archived_iss_page_lines_on_a_credit_of_the_tax"] == 0
    by_label = {r["label"]: r for r in text["lines"]}
    for label in ("icms_no_credit_outside_the_activity", "icms_use_or_consumption_from_2033"):
        assert by_label[label]["names_personal_use_or_consumption"] is False
        assert by_label[label]["in_the_excerpt_of_rules"] == []
    assert doc["declared"]["rule_valid_from"] == "2027-01-01"
    assert doc["declared"]["review_pack_questions_on_the_credit"] == []


def test_packet_names_no_choice_as_made() -> None:
    packet = PACKET.read_text("utf-8")
    assert "**Nothing was corrected.**" in packet
    assert "None is chosen here." in packet
    for option in ("- **A. ", "- **B. ", "- **C. ", "- **D. "):
        assert option in packet
