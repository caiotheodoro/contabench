"""T2 PIS/COFINS codes against the documents RFB publishes (ISSUES 7, DECISIONS D054)."""

from __future__ import annotations

import importlib.util
import json
from datetime import date
from pathlib import Path

import pytest

from contabench.generators.suite import generate_full_split
from contabench.rules.fiscal_coding import LEI13097_COLD_BEVERAGE_NCMS, evaluate_fiscal_coding
from contabench.rules.statute_corpus import load_corpus
from contabench.rules.tables import NCM_CLIFF_TABLE

ROOT = Path(__file__).resolve().parents[1]
AUDIT = json.loads((ROOT / "data/manifests/cst_pis_cofins_audit.json").read_text("utf-8"))
_spec = importlib.util.spec_from_file_location(
    "audit_cst_pis_cofins", ROOT / "scripts/audit_cst_pis_cofins.py"
)
audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit)

BASE = {
    "issuer_regime": "lucro_real",
    "origin_uf": "SP",
    "dest_uf": "SP",
    "ncm": "22030000",
    "transaction_value_brl": "1000.00",
}
LEGACY = date(2025, 6, 15)


def _cst(as_of: date = LEGACY, **facts: object) -> str:
    return evaluate_fiscal_coding({**BASE, **facts}, as_of)[0]["cst_pis_cofins"]


def test_cold_beverage_follows_lei_13097_and_not_the_single_phase_code() -> None:
    for ncm in sorted(LEI13097_COLD_BEVERAGE_NCMS):
        assert _cst(ncm=ncm, issuer_is_retailer=True) == "06"
        assert _cst(ncm=ncm, issuer_is_retailer=False) == "02"
        assert _cst(ncm=ncm, issuer_regime="lucro_presumido", issuer_is_retailer=True) == "06"
        assert _cst(ncm=ncm, is_export=True, issuer_is_retailer=True) == "08"
        assert _cst(date(2027, 6, 15), ncm=ncm, issuer_is_retailer=True) == "NA_EXTINCT"
        # Unsettled, gold unchanged (question Q2).
        assert _cst(ncm=ncm, issuer_regime="simples", issuer_is_retailer=True) == "04"


def test_retailer_flag_moves_no_other_code() -> None:
    for ncm in NCM_CLIFF_TABLE:
        if ncm in LEI13097_COLD_BEVERAGE_NCMS:
            continue
        for regime in ("simples", "lucro_presumido", "lucro_real"):
            both = {
                _cst(ncm=ncm, issuer_regime=regime, issuer_is_retailer=r) for r in (True, False)
            }
            assert len(both) == 1, (ncm, regime)


def test_cold_beverage_set_is_the_table_codes_inside_art_14() -> None:
    art14 = next(
        e["text"]
        for e in load_corpus()["excerpts"]["LEI13097_BEBIDAS_FRIAS_PIS_COFINS"]
        if e["locator"].endswith("art. 14")
    )
    assert "III - 22.02, exceto" in art14 and "IV - 22.02.90.00 Ex 03 e 22.03." in art14
    assert {n for n in NCM_CLIFF_TABLE if n[:4] in ("2201", "2202", "2203")} == set(
        LEI13097_COLD_BEVERAGE_NCMS
    )


@pytest.mark.parametrize("split", ["dev", "val_cal"])
def test_every_generated_item_takes_an_audited_branch_with_its_gold(split: str) -> None:
    counts: dict[str, int] = {}
    for item in generate_full_split(split)[0]:
        if item.family != "T2_fiscal_coding":
            continue
        assert "issuer_is_retailer" in item.facts
        branch = audit.branch_of(item.facts, item.as_of)
        row = AUDIT["branches"][branch]
        assert item.ground_truth["cst_pis_cofins"] == row["gold_cst_pis_cofins"], item.task_id
        cited = {s.rule_id for s in item.proof_dag}
        assert ("RFB_EFD_CONTRIB_CST_PIS_COFINS" in cited) == (item.as_of < date(2027, 1, 1))
        assert ("LEI13097_BEBIDAS_FRIAS_PIS_COFINS" in cited) == (
            branch.startswith("cold_beverage") and branch.endswith("not_simples")
        )
        counts[branch] = counts.get(branch, 0) + 1
    assert {b: r["n_items"][split] for b, r in AUDIT["branches"].items()} == {
        b: counts.get(b, 0) for b in AUDIT["branches"]
    }


def test_audit_file_is_consistent_with_the_script_and_the_corpus() -> None:
    assert set(AUDIT["branches"]) == set(audit.BRANCHES)
    sources = load_corpus()["sources"]
    for key, src in AUDIT["sources"].items():
        if key in sources:  # one download, two readers
            assert sources[key]["sha256"] == src["sha256"], key
    for name, row in AUDIT["branches"].items():
        code, verdict, questions, _note, wanted = audit.BRANCHES[name]
        assert (row["gold_cst_pis_cofins"], row["verdict"], row["questions"]) == (
            code,
            verdict,
            questions,
        )
        assert [(e["source"], e["pattern"]) for e in row["evidence"]] == wanted
        assert all(e["line"] for e in row["evidence"])
        if verdict == audit.QUESTION:
            assert questions, name
    review = (ROOT / "docs/CST_PIS_COFINS_REVIEW.md").read_text("utf-8")
    asked = {q for row in AUDIT["branches"].values() for q in row["questions"]}
    for q in asked | {"Q3"}:
        assert f"### {q}." in review, q


def test_no_t2_item_is_dated_2026() -> None:
    """NT 012/2026 changes how a zero rate is recorded from 2026-04-01 (LC 224/2025)."""
    for split in ("dev", "val_cal"):
        for item in generate_full_split(split)[0]:
            if item.family == "T2_fiscal_coding":
                assert item.as_of.year != 2026, item.task_id
