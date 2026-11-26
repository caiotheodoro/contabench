"""The statute corpus is intact, covers what the engine cites, and the engine's tables match it."""

from __future__ import annotations

import hashlib
import re
from decimal import Decimal

import pytest

from contabench.generators.suite import generate_full_split
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.statute_corpus import FAMILY_RULES, load_corpus, oracle_context
from contabench.rules.tables import ISS_SERVICE_CATALOG, SIMPLES_TABLES

CORPUS = load_corpus()


def _excerpt(rule_id: str, locator_part: str) -> str:
    return next(e["text"] for e in CORPUS["excerpts"][rule_id] if locator_part in e["locator"])


def test_excerpt_hashes_and_registry_coverage() -> None:
    for excerpts in [*CORPUS["excerpts"].values(), *CORPUS["family_extras"].values()]:
        for ex in excerpts:
            assert hashlib.sha256(ex["text"].encode("utf-8")).hexdigest() == ex["sha256"]
    known = set(CORPUS["excerpts"]) | set(CORPUS["missing"])
    for rule in DEFAULT_REGISTRY.all_rules():
        assert rule.rule_id in known, f"{rule.rule_id} has neither text nor a stated gap"


@pytest.mark.parametrize("split", ["dev", "val_cal"])
def test_family_context_covers_every_cited_rule(split: str) -> None:
    items, _ = generate_full_split(split=split, n_per_family=60)
    for it in items:
        cited = {s.rule_id for s in it.proof_dag}
        assert cited <= set(FAMILY_RULES[it.family]), (
            it.task_id,
            cited - set(FAMILY_RULES[it.family]),
        )
    for family in FAMILY_RULES:
        text = oracle_context(family)
        for rule_id in FAMILY_RULES[family]:
            assert f"[{rule_id}]" in text


def _num(cell: str) -> Decimal:
    cell = cell.replace("(*)", "").replace("%", "").strip()
    return (
        Decimal("0") if cell in ("-", "–", "") else Decimal(cell.replace(".", "").replace(",", "."))
    )


def _annex_tables(
    roman: str,
) -> tuple[list[tuple[Decimal, Decimal, Decimal]], list[dict[str, Decimal]]]:
    lines = _excerpt("LC123_ART18_PROG_FORMULA", f"Anexo {roman}").split("\n")
    start = lines.index("Valor a Deduzir (em R$)") + 1
    bands = []
    for k in range(6):
        _, rng, aliq, pd = lines[start + 4 * k : start + 4 * k + 4]
        upper = _num(re.findall(r"[\d.]+,\d\d", rng)[-1])
        bands.append((upper, _num(aliq) / 100, _num(pd)))
    head = lines.index("Percentual de Repartição dos Tributos") + 1
    first = lines.index("1a Faixa", head)
    names = [n.replace("Cofins", "COFINS").replace("PIS/Pasep", "PIS") for n in lines[head:first]]
    names = [re.sub(r"\s*\(\*\)", "", n) for n in names]
    shares = []
    for k in range(6):
        row = lines[first + (len(names) + 1) * k : first + (len(names) + 1) * (k + 1)]
        shares.append({n: _num(v) / 100 for n, v in zip(names, row[1:], strict=True)})
    return bands, shares


@pytest.mark.parametrize("roman", ["I", "II", "III", "IV", "V"])
def test_simples_tables_match_lc123_annexes(roman: str) -> None:
    bands, shares = _annex_tables(roman)
    for band, (upper, aliq, pd), share in zip(SIMPLES_TABLES[roman], bands, shares, strict=True):
        assert (band.upper_rbt12, band.aliq_nom, band.pd) == (upper, aliq, pd), (roman, band.faixa)
        engine = {k: v for k, v in band.repartition.items() if v != 0}
        statute = {k: v for k, v in share.items() if v != 0}
        assert engine == statute, (roman, band.faixa)


def test_iss_withholding_matches_lc116_art6() -> None:
    art6 = _excerpt("LC116_ART6_RETENCAO", "art. 6")
    inciso = next(ln for ln in art6.split("\n") if ln.startswith("II "))
    listed = set(re.findall(r"\d{1,2}\.\d{2}", inciso.split("exceto")[0]))
    assert len(listed) == 13
    for code, rule in ISS_SERVICE_CATALOG.items():
        assert rule.mandatory_withholding == (code in listed), code


def test_iss_situs_matches_lc116_art3() -> None:
    art3 = _excerpt("LC116_ART3_SITUS_EXCEPTIONS", "art. 3")
    incisos = [ln for ln in art3.split("\n") if re.match(r"^[IVXL]+ ", ln)]
    for code, rule in ISS_SERVICE_CATALOG.items():
        item = code.split(".")[0]
        hits = [
            ln
            for ln in incisos
            if re.search(rf"(?<![\d.]){re.escape(code)}(?!\d)", ln)
            or re.search(rf"\bitem {item}\b", ln)
        ]
        if rule.situs_rule == "provider":
            assert not hits, (code, hits)
        else:
            assert len(hits) == 1, (code, hits)
            assert ("tomador" in hits[0]) == (rule.situs_rule == "borrower"), (code, hits[0])


def test_nfse_ibs_cbs_dates_match_the_ato_conjunto_text() -> None:
    """The engine's NFS-e obligation dates are the ones printed in Ato Conjunto 4/2026 and 7/2026."""
    from datetime import date

    from contabench.rules.fiscal_coding import nfse_ibs_cbs_mandatory_from

    original, amended = (
        e["text"] for e in load_corpus()["excerpts"]["ATO_CONJUNTO_7_2026_NFSE_FIELDS"]
    )
    flat_original = " ".join(original.split())
    flat_amended = " ".join(amended.split())
    assert "não incluídos nas alíneas “a”, “b” e “c”: 1º de outubro de 2026" in flat_original
    assert "subitens 1.03, 1.05 e 1.09" in flat_amended
    assert "subitem 16.01 da lista de serviços" in flat_amended
    assert flat_amended.count("1º de março de 2027") >= 3
    assert (
        "I - 1º de janeiro de 2027, em relação às hipóteses de que tratam as alíneas “d” a “h”"
        in flat_amended
    )
    assert nfse_ibs_cbs_mandatory_from("7.02", False, False) == date(2026, 10, 1)
    assert nfse_ibs_cbs_mandatory_from("7.02", False, True) == date(2027, 1, 1)
    assert nfse_ibs_cbs_mandatory_from("16.01", False, False) == date(2027, 3, 1)
    assert nfse_ibs_cbs_mandatory_from("7.02", True, True) == date(2027, 3, 1)
