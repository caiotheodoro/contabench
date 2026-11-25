"""Tests aligning contabench statutory tables with Receita Federal's official SQLite snapshot + 5-arm runner."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from contabench.generators.suite import generate_full_split
from contabench.harness.api_runner import (
    build_arm_prompt,
    invoke_neuro_symbolic_rule_api,
    run_api_arm,
    safe_decimal_eval,
)
from contabench.harness.bm25 import StatuteBM25
from contabench.rules.tables import NCM_CLIFF_TABLE

ROOT = Path(__file__).resolve().parents[1]


def test_all_contabench_cclasstrib_match_official_rfb_snapshot() -> None:
    snap_path = ROOT / "data/tables/rfb_cclasstrib_verified.json"
    assert snap_path.exists(), "Run `contabench sync-rfb` to export official RFB snapshot"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    official = snap["cclasstrib_ibscbs"]
    official_is = snap["cclasstrib_is"]
    assert (
        len(official) + len(official_is)
        == snap["official_table_counts"]["CLASSIFICACAO_TRIBUTARIA"]
    )
    assert len(official) >= 170
    assert len(official_is) >= 20
    assert snap["official_table_counts"]["NCM"] >= 15_000
    assert snap["official_table_counts"]["MUNICIPIO"] >= 5_570

    # Verify every cClassTrib and CST in NCM_CLIFF_TABLE matches Receita Federal's official V0073 table!
    for ncm, prof in NCM_CLIFF_TABLE.items():
        assert prof.c_class_trib in official, (
            f"NCM {ncm} uses unknown cClassTrib {prof.c_class_trib}"
        )
        rfb_row = official[prof.c_class_trib]
        assert rfb_row["cst"] == prof.cst_ibs_cbs, (
            f"CST mismatch for {ncm}: {prof.cst_ibs_cbs} vs {rfb_row['cst']}"
        )
        if prof.lc214_reduction_pct > 0:
            expected_pct = float(prof.lc214_reduction_pct * Decimal("100"))
            assert rfb_row["max_reduction_pct"] == expected_pct, (
                f"Reduction mismatch for {ncm} ({prof.c_class_trib}): {expected_pct} vs {rfb_row['max_reduction_pct']}"
            )
    # Also verify export code 410004
    assert official["410004"]["cst"] == "410"


def test_bm25_rag_and_safe_decimal_calculator_and_arm3_runner(tmp_path: Path) -> None:
    retriever = StatuteBM25()
    hits = retriever.retrieve("Fator R Anexo V Anexo III Simples Nacional", top_k=3)
    assert any("LC123_ART18_FATOR_R" in h for h in hits)

    assert safe_decimal_eval("(300000 * 0.073 - 5940) / 300000") == Decimal("0.0532")

    items, _ = generate_full_split("dev", seed=42, n_per_family=5)
    t3_item = next(it for it in items if it.family == "T3_simples_nacional")
    out, rule_ids = invoke_neuro_symbolic_rule_api(t3_item, t3_item.facts)
    assert out["primary_tax_brl"] == t3_item.ground_truth["primary_tax_brl"]
    assert len(rule_ids) >= 1

    # Mock Arm 3 end-to-end with caching
    def mock_llm(_prompt: str) -> str:
        return json.dumps(
            {
                "primary_tax_brl": "0.00",
                "cited_rule_ids": [],
                "confidence": 0.9,
                "abstain": False,
                "fields": {"extracted_facts": t3_item.facts},
            }
        )

    cache = tmp_path / "arm3.jsonl"
    preds = run_api_arm(
        [t3_item], "arm3_neuro_symbolic", "mock-model", cache, completion_fn=mock_llm
    )
    assert len(preds) == 1
    assert preds[0].parsed_ok is True
    assert preds[0].predicted_tax_brl == Decimal(t3_item.ground_truth["primary_tax_brl"])
    assert "BASE LEGAL" in build_arm_prompt(t3_item, "arm1b_oracle_statute")
