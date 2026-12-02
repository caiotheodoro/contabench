"""Simples Nacional from 2027 against Resolução CGSN 140/2018 as amended (D044, issues 3 and 4).

Every expected figure is read from `data/statutes/corpus.json` or computed from the facts of the
test; the amounts in the facts are ours.
"""

from __future__ import annotations

import importlib.util
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.simples import evaluate_simples
from contabench.rules.simples_annexes import ANNEXES_PATH, dated_annex
from contabench.rules.statute_corpus import load_corpus
from contabench.rules.tables import SIMPLES_TABLES

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("bsa", ROOT / "scripts" / "build_simples_annexes.py")
assert _spec and _spec.loader
bsa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bsa)
BUILT = json.loads(ANNEXES_PATH.read_text("utf-8"))
D = Decimal


def _text(rule_id: str) -> str:
    return " ".join(" ".join(e["text"].split()) for e in load_corpus()["excerpts"][rule_id])


def test_annex_file_is_what_the_corpus_builds() -> None:
    assert bsa.build() == BUILT


def test_the_two_official_copies_differ_only_where_recorded() -> None:
    """One figure differs; the other four entries are end years printed in table headings."""
    figures = [d for d in BUILT["disagreements"] if d["faixa"] > 0]
    assert [(d["annex"], d["table"], d["from_year"], d["faixa"], d["field"]) for d in figures] == [
        ("I", "bands", 2029, 6, "aliq_nom")
    ]
    assert {d["field"] for d in BUILT["disagreements"] if d["faixa"] == 0} == {"to_year"}
    assert dated_annex("I", 2029).disputed_faixas == {6}
    assert dated_annex("I", 2028).disputed_faixas == frozenset()


@pytest.mark.parametrize("annex", ["I", "II", "III", "IV", "V"])
@pytest.mark.parametrize("year", [2027, 2028, 2029, 2030, 2031, 2032, 2033])
def test_dated_annex_shares_sum_to_one_and_brackets_1_to_5_keep_their_totals(
    annex: str, year: int
) -> None:
    dated = dated_annex(annex, year)
    for new, old in zip(dated.bands, SIMPLES_TABLES[annex], strict=True):
        assert sum(new.repartition.values()) == 1, (annex, year, new.faixa)
        assert not {"PIS", "COFINS"} & set(new.repartition)
        assert new.upper_rbt12 == old.upper_rbt12 and new.pd == old.pd
        if new.faixa < 6:
            assert new.aliq_nom == old.aliq_nom
    assert ("ICMS" in dated.bands[0].repartition or "ISS" in dated.bands[0].repartition) == (
        year < 2033
    )


def test_sixth_bracket_total_is_lower_in_2027_and_2028() -> None:
    """Issue 4 took the totals as unchanged; the annexes print 0,10 point less in 2027-2028."""
    for annex in ("I", "II", "III", "IV", "V"):
        old = SIMPLES_TABLES[annex][5].aliq_nom
        assert dated_annex(annex, 2027).bands[5].aliq_nom == old - D("0.001")
        if annex != "I":
            assert dated_annex(annex, 2029).bands[5].aliq_nom == old
    facts = {"base_annex": "III", "rbt12_brl": "4000000.00", "rpa_total_brl": "100000.00"}
    hist = {"monthly_revenue_history_brl": [str(D("4000000") / 12)] * 12 + ["1.00"]}
    before, _ = evaluate_simples(facts, as_of=date(2026, 6, 15))
    after, steps = evaluate_simples({**facts, **hist}, as_of=date(2027, 6, 15))
    assert D(before["das_brl"]) - D(after["das_brl"]) == D("100.00")
    assert "CGSN196_ANEXOS_2027" in [s.rule_id for s in steps]


def test_disputed_bracket_is_refused() -> None:
    facts = {"base_annex": "I", "rbt12_brl": "4000000.00", "rpa_total_brl": "100000.00"}
    evaluate_simples(facts, as_of=date(2028, 6, 15))
    with pytest.raises(ValueError, match="print different figures"):
        evaluate_simples(facts, as_of=date(2029, 6, 15))


def test_iss_ceiling_follows_the_annex_year() -> None:
    assert [dated_annex("III", y).iss_cap for y in (2027, 2029, 2030, 2031, 2032, 2033)] == [
        D("0.05"),
        D("0.045"),
        D("0.04"),
        D("0.035"),
        D("0.03"),
        None,
    ]
    assert "máximo devido ao ISS será de 4,5%" in _text("CGSN196_ANEXOS_2027")


def test_registry_rules_are_verified_and_sourced_in_the_resolution() -> None:
    for rule_id in ("RFB_PR_SN_START_OF_ACTIVITY_2027", "RFB_CURSO_SN_FATOR_R_START_2027"):
        assert DEFAULT_REGISTRY.get(rule_id).status == "verified"
        assert {e["source"] for e in load_corpus()["excerpts"][rule_id]} <= {
            "cgsn140",
            "cgsn190",
            "cgsn196",
        }
    art22 = _text("RFB_PR_SN_START_OF_ACTIVITY_2027")
    assert (
        "no 1º (primeiro) e 2º (segundo) mês de atividade, as alíquotas previstas na primeira faixa"
        in art22
    )
    assert "do 3º (terceiro) mês até o 13º (décimo-terceiro) mês de atividade" in art22
    assert "meses antecedentes ao mês anterior do período de apuração, multiplicada por 12" in art22
    art26 = _text("RFB_CURSO_SN_FATOR_R_START_2027")
    assert (
        '§ 6º O fator "r" referente aos 2 (dois) primeiros meses de início de atividades será considerado 0,28'
        in art26
    )
    assert "mais de 2 (dois) meses e menos de 14 (quatorze) meses de atividade" in art26
    assert "a partir de 1º de janeiro de 2027, em relação às demais alterações" in art26


def _start(as_of: date, revenue: list[str], payroll: list[str], **extra: str) -> dict:
    out, steps = evaluate_simples(
        {
            "base_annex": "V",
            "subject_to_fator_r": True,
            "months_active": len(revenue) + 1,
            "monthly_revenue_history_brl": revenue,
            "monthly_payroll_history_brl": payroll,
            "rpa_total_brl": "10000.00",
            **extra,
        },
        as_of=as_of,
    )
    assert "CGSN140_ART26_FATOR_R_START" in [s.rule_id for s in steps]
    assert "LC123_ART18_FATOR_R" not in [s.rule_id for s in steps]
    return out


def test_fator_r_start_of_activity_through_2026() -> None:
    """Art. 26 § 4º (under 13 months): payroll over revenue of every prior month."""
    as_of = date(2026, 7, 15)
    out = _start(as_of, ["10000.00", "30000.00"], ["4000.00", "8000.00"])
    assert (out["fator_r"], out["annex"]) == ("0.300000", "III")
    out = _start(as_of, ["10000.00"] * 11, ["2000.00"] * 11)
    assert (out["fator_r"], out["annex"]) == ("0.200000", "V")
    # § 7º, II and IV
    assert _start(as_of, ["0.00"], ["500.00"])["fator_r"] == "0.280000"
    assert _start(as_of, ["9000.00"], ["0.00"])["fator_r"] == "0.010000"
    text = _text("CGSN140_ART26_FATOR_R_START")
    assert (
        "se a FS12 for maior do que 0 (zero), e a RBT12r for igual a 0 (zero), o fator “r” será igual a 0,28"
        in text
    )
    assert (
        'se a FS12 for igual a 0 (zero) e a RBT12r for maior do que 0 (zero), o fator "r" corresponderá a 0,01'
        in text
    )


def test_fator_r_month_of_start_through_2026() -> None:
    """Art. 26 § 6º, I to III, wording in force through 2026."""
    as_of = date(2026, 7, 15)
    assert _start(as_of, [], [], payroll_pa_brl="3000.00")["fator_r"] == "0.300000"
    assert _start(as_of, [], [], payroll_pa_brl="0.00")["annex"] == "V"
    with pytest.raises(ValueError, match="payroll_pa_brl"):
        _start(as_of, [], [])


def test_fator_r_start_of_activity_from_2027_leaves_out_the_previous_month() -> None:
    """Art. 26 § 4º as amended: months 3 to 13 follow art. 22; the previous month is left out."""
    as_of = date(2027, 6, 15)
    out = _start(as_of, ["10000.00", "90000.00"], ["3000.00", "0.00"])
    assert (out["fator_r"], out["annex"]) == ("0.300000", "III")
    out = _start(as_of, ["10000.00"] * 12, ["1000.00"] * 11 + ["90000.00"])
    assert (out["fator_r"], out["annex"]) == ("0.100000", "V")
    with pytest.raises(ValueError, match="months_active - 1"):
        _start(as_of, ["10000.00", "9000.00"], ["3000.00"])


def test_segregation_from_2027() -> None:
    """Art. 25 §§ 3º and 8º as amended; shares are the 2027 Anexo I, third bracket."""
    facts = {
        "base_annex": "I",
        "monthly_revenue_history_brl": ["40000.00"] * 12 + ["1.00"],
        "rpa_total_brl": "40000.00",
        "rpa_icms_st_brl": "10000.00",
        "rpa_export_brl": "5000.00",
    }
    out, steps = evaluate_simples(facts, as_of=date(2027, 6, 15))
    band = dated_annex("I", 2027).bands[2]
    eff = (D("480000") * band.aliq_nom - band.pd) / D("480000")
    share = band.repartition
    expected = (
        D("25000") * eff
        + D("10000") * eff * (1 - share["ICMS"])
        + D("5000") * eff * (1 - share["ICMS"] - share["CBS"] - share["IBS"])
    )
    assert D(out["das_brl"]) == expected.quantize(D("0.01"))
    assert "CGSN140_ART25_SEGREGACAO_2027" in [s.rule_id for s in steps]
    assert "LC123_ART18_SEGREGACAO" not in [s.rule_id for s in steps]
    text = _text("CGSN140_ART25_SEGREGACAO_2027")
    assert (
        "os percentuais relativos ao IBS, à CBS, ao IPI, ao ICMS e ao ISS constantes dos Anexos I a V"
        in text
    )
    assert (
        "será desconsiderado, no cálculo do valor devido no âmbito do Simples Nacional, o percentual do ICMS, do IBS ou da CBS"
        in text
    )


def test_monofasico_from_2027_is_refused() -> None:
    facts = {
        "base_annex": "I",
        "rbt12_brl": "500000.00",
        "rpa_total_brl": "40000.00",
        "rpa_monofasico_brl": "5000.00",
    }
    evaluate_simples(facts, as_of=date(2026, 7, 15))
    with pytest.raises(ValueError, match="monofásico"):
        evaluate_simples(facts, as_of=date(2027, 6, 15))


def test_regular_regime_option_removes_cbs_and_ibs_only() -> None:
    facts = {
        "base_annex": "III",
        "rbt12_brl": "900000.00",
        "rpa_total_brl": "100000.00",
        "evaluate_hibrido": True,
        "b2b_share": "0.5",
        "creditable_inputs_ratio": "0.3",
    }
    out, steps = evaluate_simples(facts, as_of=date(2027, 6, 15))
    band = dated_annex("III", 2027).bands[3]
    eff = (D("900000") * band.aliq_nom - band.pd) / D("900000")
    das_left = (
        D("100000") * eff * (1 - band.repartition["CBS"] - band.repartition["IBS"])
    ).quantize(D("0.01"))
    step = next(s for s in steps if s.rule_id == "LC214_ART41_SIMPLES_HIBRIDO")
    net_vat = (D("100000") * D(step.inputs["vat_rate"]) * D("0.7")).quantize(D("0.01"))
    assert D(out["hibrido_economic_cost_brl"]) == das_left + net_vat
    assert "CGSN140_ART22A_REGIME_REGULAR_2027" in [s.rule_id for s in steps]
    assert "deduzidas as parcelas correspondentes à CBS e ao IBS" in _text(
        "CGSN140_ART22A_REGIME_REGULAR_2027"
    )
