"""Statute text for the oracle-statute arm: what a family may need, not what one item needs.

The context is the same for every item of a family, so it cannot leak which rule applies, and it
contains rules that do not apply to a given item or date. Text comes from
`data/statutes/corpus.json`, built by `scripts/build_statute_corpus.py` from planalto.gov.br.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from contabench.rules.registry import DEFAULT_REGISTRY

CORPUS_PATH = Path(__file__).resolve().parents[3] / "data" / "statutes" / "corpus.json"

_TRANSITION = (
    "LC87_ART13_ICMS_POR_DENTRO",
    "LC116_ART7_ISS_BASE",
    "LEI10637_10833_PIS_COFINS_NC",
    "LEI9718_9715_PIS_COFINS_CUM",
    "STF_TEMA69_ICMS_EX_PIS_COFINS",
    "LC214_ART12_POR_FORA",
    "LC214_ART348_2026_TEST_WAIVER",
    "LC214_2027_CBS_FULL_PIS_EXTINCT",
    "EC132_ADCT128_STEPDOWN_2029_2032",
    "EC132_2033_FULL_DUAL_VAT",
    "LC214_ART409_IMPOSTO_SELETIVO",
    "LC214_REDUCED_RATES_ANNEXES",
    "LC214_ART47_SPLIT_PAYMENT_CREDIT",
    "LC214_ART57_PERSONAL_CONSUMPTION",
    "EXPORT_IMMUNITY_ALL_REGIMES",
)
_ISS = (
    "LC116_ART2_EXPORT_RESULTADO",
    "LC116_ART3_SITUS_GENERAL",
    "LC116_ART3_SITUS_EXCEPTIONS",
    "LC116_ART6_RETENCAO",
    "LC116_ART7_ISS_BASE",
    "LC116_ART8A_FLOOR_CEILING",
    "LC123_ART21_SIMPLES_ISS_5PCT_PENALTY",
    "EC132_ADCT128_STEPDOWN_2029_2032",
    "EC132_2033_FULL_DUAL_VAT",
)
# Every rule a family's proof DAG can cite must be listed (tests/test_statute_corpus.py).
FAMILY_RULES: dict[str, tuple[str, ...]] = {
    "T1_ncm_rgi": (
        "NCM_RGI_SH",
        "LEI10637_10833_PIS_COFINS_NC",
        "LC214_ART12_POR_FORA",
        "LC214_ART348_2026_TEST_WAIVER",
        "LC214_2027_CBS_FULL_PIS_EXTINCT",
        "EC132_2033_FULL_DUAL_VAT",
        "LC214_ART409_IMPOSTO_SELETIVO",
        "LC214_REDUCED_RATES_ANNEXES",
    ),
    "T2_fiscal_coding": (
        "LC87_ART13_ICMS_POR_DENTRO",
        "EC87_2015_DIFAL",
        "SENADO_RES13_2012_4PCT",
        "NT2025_002_CST_CCLASSTRIB",
        "RFB_EFD_CONTRIB_CST_PIS_COFINS",
        "LEI13097_BEBIDAS_FRIAS_PIS_COFINS",
        "EC132_ADCT128_STEPDOWN_2029_2032",
        "EC132_2033_FULL_DUAL_VAT",
    ),
    "T3_simples_nacional": (
        "LC123_ART18_PROG_FORMULA",
        "LC123_ART18_PROP_RBT12",
        "LC123_ART18_WINDOW_2027",
        "RFB_PR_SN_START_OF_ACTIVITY_2027",
        "RFB_CURSO_SN_FATOR_R_START_2027",
        "CGSN140_ART26_FATOR_R_START",
        "LC123_ART18_FATOR_R",
        "CGSN196_ANEXOS_2027",
        "LC123_ART18_SEGREGACAO",
        "CGSN140_ART25_SEGREGACAO_2027",
        "CGSN140_ART22A_REGIME_REGULAR_2027",
        "LC123_ART18_ANEXO_IV_CPP",
        "LC123_ART18_ISS_CAP_5PCT",
        "LC123_ART13A_SUBLIMITE_3600K",
        "LC214_ART41_SIMPLES_HIBRIDO",
    ),
    "T4_iss_lc116": _ISS,
    "T5_nfse_audit": (*_ISS, "LC214_ART12_POR_FORA", "ATO_CONJUNTO_7_2026_NFSE_FIELDS"),
    # Only T6 samples a selective category, so only T6 can cite the Imposto Seletivo inside the
    # ICMS base; T7 fixes the category to "none" and keeps its context unchanged (D039).
    "T6_transition_calc": (*_TRANSITION, "LC87_ART13_IS_IN_ICMS_BASE_2027"),
    "T7_temporal_trajectories": _TRANSITION,
}


@lru_cache(maxsize=1)
def load_corpus() -> dict:
    return json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=16)
def oracle_context(family: str) -> str:
    """Portuguese statute text for every rule the family can need, each under its rule id."""
    corpus = load_corpus()
    printed: set[str] = set()
    blocks: list[str] = []

    def render(excerpts: list[dict]) -> list[str]:
        out = []
        for ex in excerpts:
            if ex["locator"] in printed:
                out.append(f"({ex['locator']}: texto já transcrito acima)")
            else:
                printed.add(ex["locator"])
                out.append(f"-- {ex['locator']} --\n{ex['text']}")
        return out

    for rule_id in FAMILY_RULES[family]:
        head = f"### [{rule_id}] {DEFAULT_REGISTRY.get(rule_id).citation}"
        if rule_id in corpus["excerpts"]:
            blocks.append("\n".join([head, *render(corpus["excerpts"][rule_id])]))
        else:
            blocks.append(f"{head}\n(texto não incluído neste corpus)")
    extras = corpus["family_extras"].get(family, [])
    if extras:
        blocks.append("\n".join(["### Anexos", *render(extras)]))
    return "\n\n".join(blocks)
