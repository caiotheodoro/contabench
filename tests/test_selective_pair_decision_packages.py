"""The two engine pairs of issue 32 (L2, L3): pinned as they are, probed, and not decided (D128).

No model call, no `test_frozen` item. The tests of the tree's behaviour fail when the engine or a
generator changes how it treats either pair, which is the point: that change is the operator's
choice and comes with a decision entry (`docs/SELECTIVE_PAIRS_OPERATOR_PACKET.md`).
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import selective_pair_decision_packages as pk  # noqa: E402

from contabench.rules.transition import evaluate_transition  # noqa: E402
from contabench.schema import OFFICIAL_BASELINE_SCHEDULE  # noqa: E402

COMMITTED = json.loads(pk.OUT.read_text(encoding="utf-8"))
SCHEDULE = OFFICIAL_BASELINE_SCHEDULE


@pytest.fixture(scope="module")
def report() -> dict[str, Any]:
    return pk.build()


def _zfm(icms: str = "0.18", category: str = "sugary_beverage") -> dict[str, Any]:
    return {
        **pk.PROBE_FACTS,
        "legacy_icms_or_iss_rate": icms,
        "legacy_ipi_rate": pk.T6_IPI_RATE,
        "is_zfm_protected_ipi": True,
        "selective_tax_category": category,
    }


def _export(category: str = pk.EXTRACTION) -> dict[str, Any]:
    return {**pk.PROBE_FACTS, "is_export": True, "selective_tax_category": category}


# ---- the committed files ------------------------------------------------------------------------


def test_committed_manifest_and_packet_block_are_what_the_tree_produces(
    report: dict[str, Any],
) -> None:
    assert pk.OUT.read_text(encoding="utf-8") == pk.render(report)
    doc = pk.DOC.read_text(encoding="utf-8")
    assert doc == pk.doc_with_block(doc, pk.render_block(report))


def test_manifest_builds_no_frozen_item_and_decides_nothing() -> None:
    assert COMMITTED["generated"] == ["dev", "val_cal"]
    assert COMMITTED["not_generated"] == ["test_frozen"]
    assert COMMITTED["calls_no_model"] is True
    assert COMMITTED["decides_nothing"] is True
    source = (ROOT / "scripts" / "selective_pair_decision_packages.py").read_text("utf-8")
    assert "frozen_access" not in source and "authorize" not in source


def test_packet_prose_outside_the_generated_block_states_no_measurement() -> None:
    """Outside the markers the packet names texts and decisions; it carries no amount or count."""
    doc = pk.DOC.read_text(encoding="utf-8")
    prose = doc[: doc.index(pk.BEGIN)] + doc[doc.index(pk.END) + len(pk.END) :]
    prose = re.sub(r"`[^`]*`", "", prose)  # names of files, facts and policies
    prose = re.sub(r"\b(D|L|T|issue |arts?\. |§ |rule |section |LC |EC |Arm )\d+[\w/º]*", "", prose)
    prose = re.sub(r"\b20(2[5-9]|3[0-3])\b", "", prose)  # years of the transition
    assert not re.findall(r"\d", prose), re.findall(r".{20}\d.{10}", prose)


# ---- the wording --------------------------------------------------------------------------------


def test_every_quoted_line_is_read_from_the_archive_and_none_is_typed() -> None:
    ev = COMMITTED["evidence"]
    for name, q in ev["quoted_lines"].items():
        assert q["line"] in ev["blocks"][q["block"]]["lines"], name
    for page in ev["pages"].values():
        assert (ROOT / page["file"]).exists()
    # The script holds a phrase that finds each line, never a whole line of more than the phrase.
    source = (ROOT / "scripts" / "selective_pair_decision_packages.py").read_text("utf-8")
    for q in ev["quoted_lines"].values():
        if len(q["line"]) > 60:
            assert q["line"] not in source


def test_what_the_corpus_has_and_does_not_have_on_each_finding() -> None:
    q = COMMITTED["evidence"]["quoted_lines"]
    # L2: the non-cumulation line is in a statute-arm context; no line says which tax yields.
    assert q["ipi_not_cumulative_with_is"]["printed_in_a_corpus_excerpt"] is True
    # L3: neither the export rule of the Imposto Seletivo nor its extraction exception is.
    assert q["is_not_on_exports"]["printed_in_a_corpus_excerpt"] is False
    assert q["is_on_extraction_whatever_destination"]["printed_in_a_corpus_excerpt"] is False
    assert q["lc214_export_non_incidence_vetoed"]["printed_in_a_corpus_excerpt"] is False
    assert "VETADO" in q["lc214_export_non_incidence_vetoed"]["line"]


# ---- the tree as it is --------------------------------------------------------------------------


@pytest.mark.parametrize("year", range(2027, 2033))
def test_tree_refuses_the_zfm_pair_while_icms_is_charged(year: int) -> None:
    with pytest.raises(ValueError, match="IPI together with Imposto Seletivo"):
        evaluate_transition(_zfm(), date(year, 6, 15), SCHEDULE)


@pytest.mark.parametrize(
    ("icms", "year"), [("0.18", 2033), *(("0.00", y) for y in range(2027, 2034))]
)
def test_tree_charges_ipi_and_imposto_seletivo_together_when_no_icms_is(
    icms: str, year: int
) -> None:
    """Also in 2027-2032 at a zero ICMS rate, which `docs/STATUTE_LEGAL_AUDIT.md` does not say."""
    out, _ = evaluate_transition(_zfm(icms), date(year, 6, 15), SCHEDULE)
    assert Decimal(out["legacy_ipi_brl"]) > 0 and Decimal(out["is_brl"]) > 0


@pytest.mark.parametrize("year", pk.YEARS)
def test_tree_charges_nothing_on_an_exported_extraction(year: int) -> None:
    out, steps = evaluate_transition(_export(), date(year, 6, 15), SCHEDULE)
    assert out["is_brl"] == "0.00" and out["net_cash_payable_brl"] == "0.00"
    assert [s.rule_id for s in steps] == ["EXPORT_IMMUNITY_ALL_REGIMES"]


# ---- the policies are the engine, not a second engine -------------------------------------------


def test_every_policy_is_the_tree_off_its_pair(report: dict[str, Any]) -> None:
    for split in pk.SPLITS:
        moved = report["reach_in_splits"][split]["gold_answers_a_policy_would_move"]
        assert all(n == 0 for package in moved.values() for n in package.values()), split


def test_a_policy_changes_only_what_it_names() -> None:
    as_of = date(2033, 6, 15)
    both = pk.tree(_zfm(), as_of, SCHEDULE)["answer"]
    is_only = pk.L2_POLICIES["is_only"]["run"](_zfm(), as_of, SCHEDULE)["answer"]
    ipi_only = pk.L2_POLICIES["ipi_only"]["run"](_zfm(), as_of, SCHEDULE)["answer"]
    assert is_only["legacy_ipi_brl"] == "0.00" and is_only["is_brl"] == both["is_brl"]
    assert ipi_only["is_brl"] == "0.00" and ipi_only["legacy_ipi_brl"] == both["legacy_ipi_brl"]
    assert pk.L2_POLICIES["refuse_pair"]["run"](_zfm(), as_of, SCHEDULE)["status"] == "refused"
    # Off the pair (no flag) every policy is the tree.
    plain = {**_zfm(), "is_zfm_protected_ipi": False}
    for spec in pk.L2_POLICIES.values():
        assert spec["run"](plain, as_of, SCHEDULE) == pk.tree(plain, as_of, SCHEDULE)

    as_of = date(2030, 6, 15)
    charged = pk.L3_POLICIES["charge_on_sale_value"]["run"](_export(), as_of, SCHEDULE)["answer"]
    home, _ = evaluate_transition({**_export(), "is_export": False}, as_of, SCHEDULE)
    assert charged["is_brl"] == home["is_brl"] == charged["net_cash_payable_brl"]
    assert charged["cbs_cash_brl"] == charged["ibs_cash_brl"] == "0.00"
    for spec in pk.L3_POLICIES.values():
        other = _export("tobacco")
        assert spec["run"](other, as_of, SCHEDULE) == pk.tree(other, as_of, SCHEDULE)


def test_charging_the_export_breaks_the_component_check_as_the_packet_says() -> None:
    policies = COMMITTED["L3"]["example_2030"]["policies"]
    assert policies["charge_on_sale_value"]["component_check_violations"]
    assert policies["tree"]["component_check_violations"] == []


# ---- reach --------------------------------------------------------------------------------------


def test_no_generator_can_emit_either_pair_on_any_split(report: dict[str, Any]) -> None:
    """Read from the source, so it holds for `test_frozen` without building an item of it."""
    src = report["reach_in_source"]
    assert src["is_zfm_protected_ipi_is_false_or_absent_in_every_one"] is True
    assert src["is_export_can_be_true_only_where_the_category_is_none"] is True
    assert list(src["files_with_the_literal_mineral_extraction"]) == ["src/contabench/schema.py"]
    assert pk.EXTRACTION not in src["ncm_profiles_by_selective_category"]
    for split in pk.SPLITS:
        counts = report["reach_in_splits"][split]
        assert counts["l2_pair"] == counts["l3_pair"] == 0
        assert counts["zfm_flag_true"] == counts["category_mineral_extraction"] == 0


def test_options_name_the_tree_first_and_say_what_each_needs() -> None:
    for package in ("L2", "L3"):
        options = COMMITTED["options"][package]
        assert next(iter(options)) == "tree" and options["tree"]["is_the_tree"] is True
        assert [n for n, o in options.items() if o["is_the_tree"]] == ["tree"]
        for name, option in options.items():
            assert option["needs"], name
            touches_receipt = any("RFB receipt path" in n for n in option["needs"])
            assert touches_receipt == option["edits_engine"], name
