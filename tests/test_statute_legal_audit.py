"""The wave-5 legal audit manifest is of this tree, and its findings are still as recorded.

A finding closed by a later change makes one of these fail; the change then rewrites the manifest
and the entry that records it (DECISIONS.md D116, ISSUES.md issue 32). Finding L1 was closed that
way by DECISIONS.md D130.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "manifests" / "statute_legal_audit.json"


def _script():
    spec = importlib.util.spec_from_file_location(
        "statute_legal_audit", ROOT / "scripts" / "statute_legal_audit.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_manifest_is_rebuilt_byte_for_byte() -> None:
    built = json.dumps(_script().build(), ensure_ascii=False, indent=1) + "\n"
    assert built == MANIFEST.read_text("utf-8")


def test_manifest_generates_no_frozen_item_and_changes_nothing() -> None:
    doc = json.loads(MANIFEST.read_text("utf-8"))
    assert doc["generated"] == ["dev", "val_cal"]
    assert doc["not_generated"] == ["test_frozen"]
    assert doc["calls_no_model"] is True


def test_transition_figures_are_each_stated_by_their_excerpt() -> None:
    doc = json.loads(MANIFEST.read_text("utf-8"))
    assert doc["constants_against_excerpts"]["all_found"] is True


def test_struck_notes_are_out_of_the_excerpts() -> None:
    """Finding L1 is closed by DECISIONS.md D130: the note of a struck wording is not printed."""
    notes = json.loads(MANIFEST.read_text("utf-8"))["note_only_lines"]
    assert notes["every_such_line_has_a_struck_origin_in_the_page"] is True
    # No excerpt prints "Vigência encerrada" alone, so none prints it above wording in force.
    assert all(row["vigencia_encerrada_lines"] == 0 for row in notes["excerpts"])
    assert not any(row["line_after_each_vigencia_encerrada"] for row in notes["excerpts"])
    assert not any(r["rule_id"] == "STF_TEMA69_ICMS_EX_PIS_COFINS" for r in notes["excerpts"])
    dropped = notes["dropped_by_the_builder"]
    assert dropped["lines"] == sum(dropped["lines_by_archived_page"].values()) > 0
    assert dropped["vigencia_encerrada_alone_dropped_above_a_kept_line"] > 0
    # What is left is counted, not hidden: notes with no struck wording on their own line.
    left = sum(r["vigencia_encerrada_lines"] + r["revogado_only_lines"] for r in notes["excerpts"])
    assert dropped["note_only_lines_left_in_the_excerpts"] == left


def test_unreachable_engine_branches_stay_out_of_generated_items() -> None:
    engine = json.loads(MANIFEST.read_text("utf-8"))["engine_against_text"]
    for split in ("dev", "val_cal"):
        counts = engine["generated_items"][split]
        assert counts["items_zfm_ipi_with_selective_category"] == 0
        assert counts["items_export_with_selective_category"] == 0


def test_l5_wordings_are_narrowed_and_the_open_references_are_counted() -> None:
    reg = json.loads(MANIFEST.read_text("utf-8"))["registry_against_excerpts"]
    assert reg["EC132_ADCT128_STEPDOWN_2029_2032"]["summary_names_ibs"] is False
    assert reg["EC132_2033_FULL_DUAL_VAT"]["citation_names_a_law_without_an_article"] is False
    assert reg["EC132_2033_FULL_DUAL_VAT"]["summary_names_ibs_or_cbs"] is False
    assert reg["LC214_REDUCED_RATES_ANNEXES"]["citation_names_an_annex"] is False
    assert reg["LC214_REDUCED_RATES_ANNEXES"]["cited_and_not_in_corpus"] == []
    cover = reg["citation_coverage"]
    assert cover["rules_read"] == len(cover["per_rule"])
    # Open after D131 (issue 32): none of them is a rule of the T6/T7 transition context.
    assert sorted(cover["rules_citing_text_no_excerpt_of_their_context_holds"]) == [
        "CGSN196_ANEXOS_2027",
        "EC87_2015_DIFAL",
        "LC123_ART13A_SUBLIMITE_3600K",
        "LC123_ART18_PROP_RBT12",
    ]
