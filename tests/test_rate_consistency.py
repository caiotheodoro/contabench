"""One constitutional rule gives one rate in every family at every date.

ADCT arts. 125 to 129 (EC 132/2023) fix a calendar: what CBS, IBS, PIS/COFINS, IPI, the Imposto
Seletivo, ICMS and ISS charge in each year from 2026 to 2033. Every family that reads one of those
rules must read the same value on the same date. The expected values here are parsed from
`data/statutes/corpus.json`, not typed, and each family is probed through its public engine
function. Where the corpus has no text (the IBS proportion for 2029 to 2032), the test demands
agreement between families and says nothing about the law.

A family with no probe for a rule carries the reason in `EXPOSURE`. A known contradiction is a
strict `xfail`: it fails the suite the day it stops failing, so the marker cannot outlive the fix.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache

import pytest

from contabench.generators.suite import SCHEDULES, generate_full_split, t1_reference_tax_brl
from contabench.rules.ec132_calendar import legacy_icms_iss_factor, reform_vat_rate
from contabench.rules.fiscal_coding import audit_nfse_document, evaluate_fiscal_coding
from contabench.rules.iss import evaluate_iss
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.simples import evaluate_simples
from contabench.rules.statute_corpus import FAMILY_RULES, load_corpus
from contabench.rules.tables import CAPITAL_CTM_ISS_RATES, ISS_SERVICE_CATALOG, NCM_CLIFF_TABLE
from contabench.rules.tipi import TipiUnsupported, ipi_rate, t1_excluded_reason
from contabench.rules.transition import evaluate_transition
from contabench.schema import q_brl, q_fiscal, q_rate

YEARS = range(2025, 2035)
PRE_REFORM = date(2025, 6, 15)
# A value large enough that a rate with six decimal places is recovered exactly from centavos.
BIG = Decimal("1000000.00")
ZERO = Decimal("0")


def _dates(year: int) -> list[date]:
    """First day, a mid-year day and last day: a rule that turns on the wrong day fails here."""
    return [date(year, 1, 1), date(year, 6, 15), date(year, 12, 31)]


def _dec(text: str) -> Decimal:
    return Decimal(text.replace(".", "").replace(",", "."))


def _excerpt(rule_id: str, locator_part: str) -> str:
    texts = [
        e["text"]
        for e in load_corpus()["excerpts"][rule_id]
        if e["locator"].startswith(locator_part)
    ]
    assert len(texts) == 1, (rule_id, locator_part)
    return " ".join(texts[0].split())


class Statute:
    """The transition calendar as the corpus prints it."""

    def __init__(self) -> None:
        a125 = _excerpt("LC214_ART348_2026_TEST_WAIVER", "ADCT, art. 125")
        m = re.match(
            r"Art\. 125\. Em (\d{4}), o imposto previsto no art\. 156-A será cobrado à alíquota "
            r"estadual de (\d+,\d+)% .*? art\. 195, V, .*? será cobrada à alíquota de (\d+,\d+)%",
            a125,
        )
        assert m, a125[:200]
        self.test_year = int(m[1])
        self.test_ibs_uf_pp, self.test_cbs_pp = _dec(m[2]), _dec(m[3])

        a126 = _excerpt("LC214_2027_CBS_FULL_PIS_EXTINCT", "ADCT, art. 126")
        m = re.match(r"Art\. 126\. A partir de (\d{4}):", a126)
        assert m, a126[:200]
        self.cbs_start = int(m[1])
        # I: CBS (art. 195, V) and the Imposto Seletivo (art. 153, VIII) are charged; II: COFINS
        # (art. 195, I, "b"), its import leg (IV) and PIS (art. 239) end; III: IPI (art. 153, IV)
        # goes to zero outside the Zona Franca de Manaus.
        assert re.search(
            r"I - serão cobrados: a\) .*?art\. 195, V, .*? b\) .*?art\. 153, VIII,", a126
        )
        assert re.search(
            r'II - serão extintas as contribuições previstas no art\. 195, I, "b", e IV', a126
        )
        assert re.search(
            r"III - o imposto previsto no art\. 153, IV, .*? alíquotas reduzidas a zero, exceto "
            r"em relação aos produtos que tenham industrialização incentivada na Zona Franca",
            a126,
        )

        a127 = _excerpt("LC214_2027_CBS_FULL_PIS_EXTINCT", "ADCT, art. 127")
        m = re.match(
            r"Art\. 127\. Em (\d{4}) e (\d{4}), o imposto previsto no art\. 156-A .*? alíquota "
            r"estadual de (\d+,\d+)% .*? alíquota municipal de (\d+,\d+)% .*? art\. 195, V, .*? "
            r"será reduzida em (\d+,\d+) \(um décimo\) ponto percentual",
            a127,
        )
        assert m, a127[:300]
        self.ibs_test_years = (int(m[1]), int(m[2]))
        self.ibs_test_uf_pp, self.ibs_test_mun_pp = _dec(m[3]), _dec(m[4])
        self.cbs_reducer_pp = _dec(m[5])

        a128 = _excerpt("EC132_ADCT128_STEPDOWN_2029_2032", "ADCT, art. 128")
        m = re.match(
            r"Art\. 128\. De (\d{4}) a (\d{4}), as alíquotas dos impostos previstos nos arts\. 155, II, e 156, III,",
            a128,
        )
        assert m, a128[:200]
        self.step_first, self.step_last = int(m[1]), int(m[2])
        caput = a128.split("§ 1º")[0]
        self.step = {
            int(year): Fraction(int(num), int(den))
            for num, den, year in re.findall(r"- (\d+)/(\d+) \([^)]*\), em (\d{4})", caput)
        }
        assert sorted(self.step) == list(range(self.step_first, self.step_last + 1))

        a129 = _excerpt("EC132_2033_FULL_DUAL_VAT", "ADCT, art. 129")
        m = re.match(
            r"Art\. 129\. Ficam extintos, a partir de (\d{4}), os impostos previstos nos "
            r"arts\. 155, II, e 156, III,",
            a129,
        )
        assert m, a129
        self.extinct_year = int(m[1])
        assert self.extinct_year == self.step_last + 1

        pis = _excerpt("LEI10637_10833_PIS_COFINS_NC", "Lei 10.637/2002, art. 2")
        cofins = _excerpt("LEI10637_10833_PIS_COFINS_NC", "Lei 10.833/2003, art. 2")
        self.pis_cofins_nc = (
            _dec(re.search(r"alíquota de (\d+,\d+)%", pis)[1])
            + _dec(re.search(r"alíquota de (\d+,\d+)%", cofins)[1])
        ) / 100

    def legacy_factor(self, as_of: date) -> Decimal:
        """Proportion of the legislated ICMS or ISS rate (arts. 128 and 129)."""
        if as_of.year >= self.extinct_year:
            return ZERO
        frac = self.step.get(as_of.year, Fraction(1))
        return Decimal(frac.numerator) / Decimal(frac.denominator)

    def pis_cofins_in_force(self, as_of: date) -> bool:
        return as_of.year < self.cbs_start

    def ipi_in_force(self, as_of: date, zfm: bool) -> bool:
        return zfm or as_of.year < self.cbs_start

    def selective_in_force(self, as_of: date) -> bool:
        return as_of.year >= self.cbs_start

    def reform_pp(self, as_of: date, schedule) -> dict[str, Decimal] | None:
        """Nominal CBS / IBS rates in percentage points, or None where the corpus is silent."""
        year, hundred = as_of.year, Decimal("100")
        if year < self.test_year:
            return {"cbs": ZERO, "ibs_uf": ZERO, "ibs_mun": ZERO}
        if year == self.test_year:
            return {"cbs": self.test_cbs_pp, "ibs_uf": self.test_ibs_uf_pp, "ibs_mun": ZERO}
        if self.ibs_test_years[0] <= year <= self.ibs_test_years[1]:
            return {
                "cbs": schedule.cbs_reference_rate * hundred - self.cbs_reducer_pp,
                "ibs_uf": self.ibs_test_uf_pp,
                "ibs_mun": self.ibs_test_mun_pp,
            }
        if year >= self.extinct_year:
            return {
                "cbs": schedule.cbs_reference_rate * hundred,
                "ibs_uf": schedule.ibs_uf_reference_rate * hundred,
                "ibs_mun": schedule.ibs_mun_reference_rate * hundred,
            }
        return None  # 2029 to 2032: the IBS proportion is a convention with no excerpt


@lru_cache(maxsize=1)
def statute() -> Statute:
    return Statute()


# What each family shows of each rule. "probe" means a test below reads it; anything else is the
# reason the family has nothing to read.
EXPOSURE: dict[str, dict[str, str]] = {
    "icms_iss_proportion": {
        "T1_ncm_rgi": "prices no ICMS: the target is IPI + PIS/COFINS, then CBS + IBS + IS",
        "T2_fiscal_coding": "probe",
        "T3_simples_nacional": "ICMS/ISS sit inside the DAS, whose totals are taken as unchanged "
        "from 2027 (D017, ISSUES.md issue 4); the engine applies no proportion to them",
        "T4_iss_lc116": "probe",
        "T5_nfse_audit": "probe",
        "T6_transition_calc": "probe",
        "T7_temporal_trajectories": "probe",
    },
    "pis_cofins_and_ipi_end": {
        "T1_ncm_rgi": "probe",
        "T2_fiscal_coding": "probe",
        "T3_simples_nacional": "PIS/COFINS sit inside the DAS (same limit as above)",
        "T4_iss_lc116": "ISS only",
        "T5_nfse_audit": "ISS and the IBS/CBS group only",
        "T6_transition_calc": "probe",
        "T7_temporal_trajectories": "probe",
    },
    "cbs_ibs_rate": {
        "T1_ncm_rgi": "probe",
        "T2_fiscal_coding": "codes only; no CBS/IBS amount",
        "T3_simples_nacional": "probe",
        "T4_iss_lc116": "ISS only",
        "T5_nfse_audit": "checks the IBS/CBS base, not a rate; the 8.8% exposure for a missing "
        "group is a declared scoring convention (CONTRACTS.md, Conventions That Are Not Law)",
        "T6_transition_calc": "probe",
        "T7_temporal_trajectories": "probe",
    },
    "selective_tax_start": {
        "T1_ncm_rgi": "probe",
        "T2_fiscal_coding": "codes only",
        "T3_simples_nacional": "not modelled",
        "T4_iss_lc116": "ISS only",
        "T5_nfse_audit": "ISS and the IBS/CBS group only",
        "T6_transition_calc": "probe",
        "T7_temporal_trajectories": "probe",
    },
}


def test_every_family_has_a_probe_or_a_stated_reason() -> None:
    for rule, families in EXPOSURE.items():
        assert set(families) == set(FAMILY_RULES), rule
        assert all(reason.strip() for reason in families.values()), rule
        assert sum(reason == "probe" for reason in families.values()) >= 2, rule


# --- the shared calendar and the registry say what the statute says ---------------------------


@pytest.mark.parametrize("year", YEARS)
def test_shared_calendar_matches_the_corpus(year: int) -> None:
    st = statute()
    for d in _dates(year):
        assert legacy_icms_iss_factor(d) == st.legacy_factor(d), d
        for schedule in SCHEDULES:
            expected = st.reform_pp(d, schedule)
            if expected is not None:
                assert reform_vat_rate(d, schedule) == sum(expected.values()) / 100, (d, schedule)


def test_registry_windows_match_the_corpus() -> None:
    st = statute()

    def window(rule_id: str) -> tuple[date, date | None]:
        rule = DEFAULT_REGISTRY.get(rule_id)
        return rule.valid_from, rule.valid_to

    last_legacy_day = date(st.extinct_year - 1, 12, 31)
    last_pis_day = date(st.cbs_start - 1, 12, 31)
    assert window("EC132_ADCT128_STEPDOWN_2029_2032") == (
        date(st.step_first, 1, 1),
        date(st.step_last, 12, 31),
    )
    assert window("EC132_2033_FULL_DUAL_VAT") == (date(st.extinct_year, 1, 1), None)
    assert window("LC214_ART348_2026_TEST_WAIVER") == (
        date(st.test_year, 1, 1),
        date(st.test_year, 12, 31),
    )
    assert window("LC214_2027_CBS_FULL_PIS_EXTINCT") == (date(st.cbs_start, 1, 1), None)
    assert window("LC214_ART409_IMPOSTO_SELETIVO") == (date(st.cbs_start, 1, 1), None)
    for rule_id in (
        "LEI10637_10833_PIS_COFINS_NC",
        "LEI9718_9715_PIS_COFINS_CUM",
        "STF_TEMA69_ICMS_EX_PIS_COFINS",
    ):
        assert window(rule_id)[1] == last_pis_day, rule_id
    for rule_id in (
        "LC87_ART13_ICMS_POR_DENTRO",
        "LC116_ART7_ISS_BASE",
        "SENADO_RES13_2012_4PCT",
        "EC87_2015_DIFAL",
        "LC116_ART3_SITUS_GENERAL",
        "LC116_ART3_SITUS_EXCEPTIONS",
        "LC116_ART6_RETENCAO",
        "LC116_ART8A_FLOOR_CEILING",
        "LC116_ART2_EXPORT_RESULTADO",
        "LC123_ART21_SIMPLES_ISS_5PCT_PENALTY",
    ):
        assert window(rule_id)[1] == last_legacy_day, rule_id


# --- probes: one per family, through the public engine function -----------------------------

T2_CASES = [("SP", "SP", False), ("SP", "BA", False), ("BA", "SP", False), ("SP", "RJ", True)]
T2_VALUE = Decimal("10000.00")
MUNICIPALITIES = sorted(CAPITAL_CTM_ISS_RATES)[:3]


def _t2(origin: str, dest: str, imported: bool, as_of: date, **extra) -> tuple[dict, list]:
    facts = {
        "issuer_regime": "lucro_real",
        "origin_uf": origin,
        "dest_uf": dest,
        "imported_over_40pct": imported,
        "ncm": next(iter(NCM_CLIFF_TABLE)),
        "transaction_value_brl": str(T2_VALUE),
        **extra,
    }
    return evaluate_fiscal_coding(facts, as_of)


def _t4_facts(code: str, **extra) -> dict:
    prov, exec_m, borr = MUNICIPALITIES
    return {
        "service_item": code,
        "provider_municipality": prov,
        "execution_municipality": exec_m,
        "borrower_municipality": borr,
        "service_value_brl": str(T2_VALUE),
        **extra,
    }


def _t6(as_of: date, schedule=None, **facts) -> tuple[dict, list]:
    base = {"operation_kind": "goods", "net_price_ex_tax_brl": str(BIG), "regime": "lucro_real"}
    return evaluate_transition({**base, **facts}, as_of, schedule or SCHEDULES[0])


def _expected_legacy_brl(facts: dict, as_of: date, schedule=None) -> tuple[Decimal, Decimal]:
    """ICMS/ISS + PIS/COFINS + IPI recomputed from the statute calendar; also the ICMS/ISS rate.

    From the year the Imposto Seletivo starts, a good that pays it has it inside the ICMS base
    (LC 87/1996 art. 13 § 1º, III; DECISIONS.md D039). The selective rate is a benchmark input,
    read from the item's rate schedule.
    """
    st = statute()
    goods = facts["operation_kind"] == "goods"
    v_net = Decimal(str(facts["net_price_ex_tax_brl"]))
    sub = q_rate(
        Decimal(str(facts.get("legacy_icms_or_iss_rate", "0.18"))) * st.legacy_factor(as_of)
    )
    pc = ZERO
    if st.pis_cofins_in_force(as_of):
        # The cumulative rates have no percentage in the corpus excerpt; take the engine's.
        from contabench.rules.transition import PIS_COFINS_CUM

        pc = (
            st.pis_cofins_nc
            if facts.get("regime", "lucro_real") == "lucro_real"
            else PIS_COFINS_CUM
        )
    burden = sub + pc * (1 - sub) if goods else sub + pc
    category = facts.get("selective_tax_category", "none")
    selective = ZERO
    if category != "none" and st.selective_in_force(as_of):
        selective = q_fiscal(
            q_fiscal(v_net) * (schedule or SCHEDULES[0]).selective_tax_rates[category]
        )
    if selective > 0 and sub > 0:
        # Only goods pay ICMS, and PIS/COFINS end the year the selective tax starts.
        assert goods and pc == 0, (facts, as_of)
        assert not st.ipi_in_force(as_of, bool(facts.get("is_zfm_protected_ipi", False)))
        return q_brl((v_net + selective) / (1 - sub) * sub), sub
    gross = v_net / (1 - burden)
    total = q_brl(gross * sub) + q_brl((gross * (1 - sub) if goods else gross) * pc)
    zfm = bool(facts.get("is_zfm_protected_ipi", False))
    if goods and st.ipi_in_force(as_of, zfm):
        total += q_brl(gross * Decimal(str(facts.get("legacy_ipi_rate", "0.00"))))
    return q_brl(total), sub


def _sub_rate_in_proof(steps: list) -> Decimal:
    rates = [
        Decimal(s.inputs["rate"])
        for s in steps
        if s.rule_id in ("LC87_ART13_ICMS_POR_DENTRO", "LC116_ART7_ISS_BASE")
    ]
    assert len(rates) <= 1
    return rates[0] if rates else ZERO


# T2 applies the ADCT art. 128 proportion since DECISIONS.md D040; the strict marker that held this
# test open under D035 (`T2_STEPDOWN_OPEN`) was deleted with the fix, as D035 and D036 require.
@pytest.mark.parametrize("year", YEARS)
def test_icms_proportion_in_t2(year: int) -> None:
    for d in _dates(year):
        factor = statute().legacy_factor(d)
        for origin, dest, imported in T2_CASES:
            nominal = Decimal(_t2(origin, dest, imported, PRE_REFORM)[0]["icms_rate"])
            out, _ = _t2(origin, dest, imported, d)
            assert Decimal(out["icms_rate"]) == nominal * factor, (d, origin, dest)
            assert Decimal(out["reference_tax_brl"]) == q_brl(T2_VALUE * nominal * factor), d
            assert out["difal_required"] is False
            difal, _ = _t2(origin, dest, imported, d, recipient_contribuinte=False)
            assert difal["difal_required"] == (origin != dest and factor > 0), (d, origin, dest)


@pytest.mark.parametrize("year", YEARS)
def test_iss_proportion_in_t4(year: int) -> None:
    variants = [{}, {"provider_is_simples": True, "simples_iss_rate_stated_on_nfse": False}]
    for d in _dates(year):
        factor = statute().legacy_factor(d)
        for code in ISS_SERVICE_CATALOG:
            for extra in variants:
                nominal = Decimal(evaluate_iss(_t4_facts(code, **extra), PRE_REFORM)[0]["iss_rate"])
                out, _ = evaluate_iss(_t4_facts(code, **extra), d)
                assert out["iss_active"] == (factor > 0), (d, code)
                assert Decimal(out["iss_rate"]) == q_rate(nominal * factor), (d, code)
                assert Decimal(out["iss_brl"]) == q_brl(T2_VALUE * q_rate(nominal * factor)), (
                    d,
                    code,
                )


def _t5_doc(code: str, ref: dict, rate: Decimal) -> dict:
    """An NFS-e that is right about everything and declares `rate`."""
    prov, exec_m, borr = MUNICIPALITIES
    v_iss = q_brl(T2_VALUE * rate)
    return {
        "service_item": code,
        "cLocPrestador": prov,
        "cLocExecucao": exec_m,
        "cLocTomador": borr,
        "cLocIncid": ref["situs_municipality"],
        "tpRetISSQN": ref["withholding_required"],
        "vServ": str(T2_VALUE),
        "pAliq": str(rate),
        "vISS": str(v_iss),
        "grupo_ub": {
            "CST": "200" if ISS_SERVICE_CATALOG[code].lc214_reduction_pct > 0 else "000",
            "vBC": str(q_brl(T2_VALUE - v_iss)),
        },
    }


@pytest.mark.parametrize("year", YEARS)
def test_iss_proportion_in_t5(year: int) -> None:
    """A note that declares the legislated rate times the proportion is clean; any other is not."""
    for d in _dates(year):
        factor = statute().legacy_factor(d)
        for code in ISS_SERVICE_CATALOG:
            ref, _ = evaluate_iss(_t4_facts(code), PRE_REFORM)
            nominal = Decimal(ref["iss_rate"])
            clean, _ = audit_nfse_document(_t5_doc(code, ref, q_rate(nominal * factor)), d)
            assert clean["is_valid"], (d, code, clean)
            assert Decimal(clean["tax_exposure_brl"]) == 0
            if 0 < factor < 1:
                stale, _ = audit_nfse_document(_t5_doc(code, ref, q_rate(nominal)), d)
                assert "WRONG_ISS_RATE_OR_AMOUNT" in stale["defect_codes"], (d, code)


T6_CASES = [
    {"operation_kind": "goods", "legacy_icms_or_iss_rate": "0.18", "legacy_ipi_rate": "0.10"},
    {
        "operation_kind": "goods",
        "legacy_icms_or_iss_rate": "0.12",
        "legacy_ipi_rate": "0.10",
        "is_zfm_protected_ipi": True,
    },
    {"operation_kind": "goods", "legacy_icms_or_iss_rate": "0.07", "regime": "lucro_presumido"},
    {"operation_kind": "service", "legacy_icms_or_iss_rate": "0.05"},
    {"operation_kind": "service", "legacy_icms_or_iss_rate": "0.02", "regime": "lucro_presumido"},
]


@pytest.mark.parametrize("year", YEARS)
def test_legacy_taxes_in_t6(year: int) -> None:
    """ICMS/ISS proportion, the end of PIS/COFINS and the end of IPI, in rate and in money."""
    st = statute()
    for d in _dates(year):
        for case in T6_CASES:
            facts = {"net_price_ex_tax_brl": str(BIG), "regime": "lucro_real", **case}
            out, steps = evaluate_transition(facts, d, SCHEDULES[0])
            expected_brl, expected_rate = _expected_legacy_brl(facts, d)
            assert _sub_rate_in_proof(steps) == expected_rate, (d, case)
            assert Decimal(out["legacy_tax_brl"]) == expected_brl, (d, case)
            cited = {s.rule_id for s in steps}
            pis_rules = {"LEI10637_10833_PIS_COFINS_NC", "LEI9718_9715_PIS_COFINS_CUM"}
            assert bool(cited & pis_rules) == st.pis_cofins_in_force(d), (d, case)
            assert ("EC132_ADCT128_STEPDOWN_2029_2032" in cited) == (0 < st.legacy_factor(d) < 1), (
                d,
                case,
            )


@pytest.mark.parametrize("split", ["dev", "val_cal"])
def test_generated_gold_carries_the_same_proportion(split: str) -> None:
    """The same check on the items a model is scored on, T2 and T4 to T7."""
    st = statute()
    items, _ = generate_full_split(split=split, n_per_family=100)
    seen: dict[str, int] = {}
    t2_gap = []
    for it in items:
        factor = st.legacy_factor(it.as_of)
        if it.family == "T2_fiscal_coding":
            nominal = Decimal(evaluate_fiscal_coding(it.facts, PRE_REFORM)[0]["icms_rate"])
            expected = q_brl(it.transaction_value_brl * nominal * factor)
            if Decimal(it.ground_truth["primary_tax_brl"]) != expected:
                t2_gap.append((it.task_id, it.as_of.year))
        elif it.family == "T4_iss_lc116":
            nominal = Decimal(evaluate_iss(it.facts, PRE_REFORM)[0]["iss_rate"])
            assert Decimal(it.ground_truth["iss_rate"]) == q_rate(nominal * factor), it.task_id
        elif it.family in ("T6_transition_calc", "T7_temporal_trajectories"):
            if it.facts.get("is_export"):
                assert Decimal(it.ground_truth["legacy_tax_brl"]) == 0, it.task_id
            else:
                expected_brl, expected_rate = _expected_legacy_brl(
                    it.facts, it.as_of, it.rate_schedule
                )
                assert _sub_rate_in_proof(it.proof_dag) == expected_rate, it.task_id
                assert Decimal(it.ground_truth["legacy_tax_brl"]) == expected_brl, it.task_id
        else:
            continue
        seen[it.family] = seen.get(it.family, 0) + 1
    assert set(seen) == {
        "T2_fiscal_coding",
        "T4_iss_lc116",
        "T6_transition_calc",
        "T7_temporal_trajectories",
    }
    # Every T2 miss must be the known one: an item dated inside the art. 128 window.
    assert all(st.step_first <= year <= st.step_last for _, year in t2_gap), t2_gap
    if t2_gap:
        pytest.xfail(
            f"{len(t2_gap)} {split} T2 items priced without the ADCT art. 128 proportion "
            "(DECISIONS.md D035, open)"
        )


@pytest.mark.parametrize("year", YEARS)
def test_pis_cofins_code_ends_in_t2_when_the_contribution_ends(year: int) -> None:
    for d in _dates(year):
        out, _ = _t2("SP", "SP", False, d)
        assert (out["cst_pis_cofins"] != "NA_EXTINCT") == statute().pis_cofins_in_force(d), d


@pytest.mark.parametrize("year", YEARS)
def test_cbs_ibs_and_selective_tax_in_t6(year: int) -> None:
    st = statute()
    for d in _dates(year):
        for schedule in SCHEDULES:
            out, _ = _t6(d, schedule, legacy_icms_or_iss_rate="0.18")
            expected = st.reform_pp(d, schedule)
            if expected is not None:
                assert Decimal(out["cbs_highlighted_brl"]) == q_fiscal(
                    BIG * expected["cbs"] / 100
                ), d
                assert Decimal(out["ibs_highlighted_brl"]) == q_fiscal(
                    BIG * (expected["ibs_uf"] + expected["ibs_mun"]) / 100
                ), d
            # With or without statute text, the engine and the shared calendar agree.
            total = Decimal(out["cbs_highlighted_brl"]) + Decimal(out["ibs_highlighted_brl"])
            assert total == q_fiscal(BIG * reform_vat_rate(d, schedule)), (d, schedule.schedule_id)
            for category, rate in schedule.selective_tax_rates.items():
                sel, _ = _t6(d, schedule, selective_tax_category=category)
                due = q_fiscal(BIG * rate) if st.selective_in_force(d) else ZERO
                assert Decimal(sel["is_highlighted_brl"]) == due, (d, category)


@pytest.mark.parametrize("year", YEARS)
def test_t1_charges_what_t6_charges(year: int) -> None:
    st = statute()
    for d in _dates(year):
        for prof in NCM_CLIFF_TABLE.values():
            for schedule in SCHEDULES:
                if d.year == st.test_year:
                    # PIS/COFINS and IPI still apply and T6 charges them; T1 has no target here.
                    with pytest.raises(ValueError):
                        t1_reference_tax_brl(prof, BIG, d, schedule)
                    continue
                # T1 takes IPI from the dated TIPI table: it refuses a code it does not use
                # and a date that charges IPI without a priced row (D046).
                ipi = ZERO
                if t1_excluded_reason(prof.ncm) is None and st.ipi_in_force(d, zfm=False):
                    try:
                        ipi = ipi_rate(prof.ncm, d)
                    except TipiUnsupported:
                        ipi = None
                if t1_excluded_reason(prof.ncm) is not None or ipi is None:
                    with pytest.raises(TipiUnsupported):
                        t1_reference_tax_brl(prof, BIG, d, schedule)
                    continue
                got = t1_reference_tax_brl(prof, BIG, d, schedule)
                t6, _ = _t6(
                    d,
                    schedule,
                    legacy_icms_or_iss_rate="0.00",
                    lc214_reduction_pct=str(prof.lc214_reduction_pct),
                    selective_tax_category=prof.selective_tax_category,
                )
                reform = sum(
                    Decimal(t6[k])
                    for k in ("cbs_highlighted_brl", "ibs_highlighted_brl", "is_highlighted_brl")
                )
                legacy = ZERO
                if st.pis_cofins_in_force(d) and prof.pis_cofins_regime == "normal":
                    legacy += st.pis_cofins_nc
                legacy += ipi
                assert got == q_brl(BIG * legacy) + reform, (d, prof.ncm, schedule.schedule_id)


def test_no_t1_item_is_dated_in_the_test_year() -> None:
    for split in ("dev", "val_cal"):
        items, _ = generate_full_split(split=split, n_per_family=100)
        years = {it.as_of.year for it in items if it.family == "T1_ncm_rgi"}
        assert statute().test_year not in years, (split, years)


def _hibrido_rate(as_of: date, schedule) -> Decimal | None:
    facts = {
        "base_annex": "III",
        "subject_to_fator_r": False,
        "months_active": 36,
        "monthly_revenue_history_brl": ["75000.00"] * 14,
        "rpa_total_brl": "80000.00",
        "evaluate_hibrido": True,
        "b2b_share": "0.50",
        "creditable_inputs_ratio": "0.30",
    }
    _, steps = evaluate_simples(facts, as_of, schedule)
    rates = [s.inputs["vat_rate"] for s in steps if s.rule_id == "LC214_ART41_SIMPLES_HIBRIDO"]
    return Decimal(rates[0]) if rates else None


@pytest.mark.parametrize("year", YEARS)
def test_simples_hibrido_uses_the_regular_regime_rate_of_the_date(year: int) -> None:
    """LC 214 art. 41 § 3º: the option is for the regular regime, so T3 reads T6's rate."""
    art41 = _excerpt("LC214_ART41_SIMPLES_HIBRIDO", "LC 214/2025, art. 41")
    assert "poderão exercer a opção de apurar e recolher o IBS e a CBS pelo regime regular" in art41
    option_from = DEFAULT_REGISTRY.get("LC214_ART41_SIMPLES_HIBRIDO").valid_from
    for d in _dates(year):
        for schedule in SCHEDULES:
            got = _hibrido_rate(d, schedule)
            if d < option_from:
                assert got is None, d
                continue
            t6, _ = _t6(d, schedule, legacy_icms_or_iss_rate="0.18")
            regular = (
                Decimal(t6["cbs_highlighted_brl"]) + Decimal(t6["ibs_highlighted_brl"])
            ) / BIG
            assert got == q_rate(regular), (d, schedule.schedule_id)


# --- a proof cites a rule only on a date the registry says it is in force ---------------------


def _t2_proofs(as_of: date):
    for origin, dest, imported in T2_CASES:
        for extra in ({}, {"recipient_contribuinte": False}, {"is_export": True}):
            yield _t2(origin, dest, imported, as_of, **extra)[1]


def _other_proofs(as_of: date):
    for code in ISS_SERVICE_CATALOG:
        yield evaluate_iss(_t4_facts(code), as_of)[1]
        yield evaluate_iss(_t4_facts(code, is_export=True, result_verified_abroad=True), as_of)[1]
    for case in T6_CASES:
        for extra in (
            {},
            {"lc214_reduction_pct": "0.60", "selective_tax_category": "tobacco"},
            {"accessory_obligations_met": False},
            {"prior_stage_tax_paid_brl": "5000.00", "is_personal_consumption": True},
            {"prior_stage_tax_paid_brl": "5000.00", "prior_stage_extinguished": False},
        ):
            if _selective_refused(case, extra, as_of):
                # D039: the corpus does not say whether the selective tax enters the ISS base, or
                # how the surviving ZFM IPI treats it, so the engine refuses instead of pricing.
                with pytest.raises(ValueError, match="not modelled"):
                    _t6(as_of, **case, **extra)
                continue
            yield _t6(as_of, **case, **extra)[1]


def _selective_refused(case: dict, extra: dict, as_of: date) -> bool:
    """A selective category on a service that still pays ISS, or on a ZFM good that pays IPI."""
    st = statute()
    if extra.get("selective_tax_category", "none") == "none":
        return False
    if not (st.selective_in_force(as_of) and st.legacy_factor(as_of) > 0):
        return False
    if case["operation_kind"] == "service":
        return True
    zfm_ipi = (
        bool(case.get("is_zfm_protected_ipi")) and Decimal(case.get("legacy_ipi_rate", "0")) > 0
    )
    return zfm_ipi


def _assert_in_force(proofs, as_of: date) -> None:
    for steps in proofs:
        for step in steps:
            if step.rule_id == "EXPORT_IMMUNITY_ALL_REGIMES":
                continue  # one rule id for the immunity under both regimes, by design
            assert DEFAULT_REGISTRY.is_active(step.rule_id, as_of), (step.rule_id, as_of)


@pytest.mark.parametrize("year", YEARS)
def test_t4_and_t6_proofs_cite_only_rules_in_force(year: int) -> None:
    for d in _dates(year):
        _assert_in_force(_other_proofs(d), d)


# Until DECISIONS.md D045, T2 wrote the EC 87/2015 step for an interstate sale to a non-taxpayer
# from 2033 on, while its own `difal_required` was false and the registry ends that rule in 2032.
# The strict marker that held this test open under D035 (`T2_DIFAL_CITATION_OPEN`) was deleted with
# the fix. No T2 item is dated 2033, so no gold moved.
@pytest.mark.parametrize("year", YEARS)
def test_t2_proofs_cite_only_rules_in_force(year: int) -> None:
    for d in _dates(year):
        _assert_in_force(_t2_proofs(d), d)


@pytest.mark.parametrize("year", YEARS)
def test_t2_difal_step_follows_difal_required(year: int) -> None:
    """The DIFAL step is in the proof exactly when the output says a DIFAL is due (D045)."""
    st = statute()
    for d in _dates(year):
        extinct = st.legacy_factor(d) == 0
        assert extinct == (d.year >= st.extinct_year), d
        for origin, dest, imported in T2_CASES:
            for extra in ({}, {"recipient_contribuinte": False}, {"is_export": True}):
                out, steps = _t2(origin, dest, imported, d, **extra)
                cited = [s.rule_id for s in steps]
                assert ("EC87_2015_DIFAL" in cited) == out["difal_required"], (d, origin, dest)
                # ADCT art. 129 is cited once, and only once ICMS is extinct; then the rate is
                # zero and no ICMS-only rule is left in the proof.
                assert cited.count("EC132_2033_FULL_DUAL_VAT") == (1 if extinct else 0), d
                if extinct:
                    assert out["difal_required"] is False
                    assert Decimal(out["icms_rate"]) == 0
                    assert "SENADO_RES13_2012_4PCT" not in cited
                    assert "EC132_ADCT128_STEPDOWN_2029_2032" not in cited
                # The CFOP is the table's and carries no date: 6108 with or without the DIFAL.
                if origin != dest and extra == {"recipient_contribuinte": False}:
                    assert out["cfop"] == "6108", (d, origin, dest)


@pytest.mark.parametrize("split", ["dev", "val_cal"])
def test_generated_proofs_cite_only_rules_in_force(split: str) -> None:
    items, _ = generate_full_split(split=split, n_per_family=100)
    stale = sorted(
        {
            (it.family, step.rule_id, it.as_of.year)
            for it in items
            for step in it.proof_dag
            if not DEFAULT_REGISTRY.is_active(step.rule_id, it.as_of)
        }
    )
    assert stale == []


def test_t1_proofs_price_under_a_rule_in_force_and_never_cite_lc214_before_2026() -> None:
    """D047: the LC 214 reductions take effect in 2026 (art. 544), so a 2025 item cannot cite them.

    The corpus must still carry art. 544 with 2026 as the date for the articles it does not list;
    if that text goes, the registry date this test leans on has lost its source.
    """
    art_544 = [
        ex["text"]
        for excerpts in load_corpus()["excerpts"].values()
        for ex in excerpts
        if ex["locator"].startswith("LC 214/2025, art. 544")
    ]
    assert art_544, "LC 214 art. 544 is not in the corpus"
    assert re.search(r"1º de janeiro de 2026, em relação aos demais dispositivos", art_544[0])
    reduced = DEFAULT_REGISTRY.get("LC214_REDUCED_RATES_ANNEXES")
    assert reduced.valid_from == date(2026, 1, 1)

    seen: set[tuple[bool, str]] = set()
    for split in ("dev", "val_cal"):
        items, _ = generate_full_split(split=split, n_per_family=100)
        for it in (i for i in items if i.family == "T1_ncm_rgi"):
            rules = [s.rule_id for s in it.proof_dag]
            assert rules[0] == "NCM_RGI_SH" and len(rules) == 2, it.task_id
            assert set(rules) <= set(FAMILY_RULES["T1_ncm_rgi"]), it.task_id
            pricing = it.proof_dag[-1]
            assert pricing.output == it.ground_truth["primary_tax_brl"], it.task_id
            assert DEFAULT_REGISTRY.is_active(pricing.rule_id, it.as_of), it.task_id
            pre_reform = it.as_of < reduced.valid_from
            regime = it.ground_truth["pis_cofins_regime"]
            if not pre_reform:
                expected = "LC214_REDUCED_RATES_ANNEXES"
            elif regime == "normal":
                expected = "LEI10637_10833_PIS_COFINS_NC"
            else:
                expected = "NCM_RGI_SH"
            assert pricing.rule_id == expected, (it.task_id, regime)
            # The context an item carries names the rules of its own proof and no other.
            cited = set(re.findall(r"^\[([A-Z0-9_]+)\]", "\n".join(it.statute_context), re.M))
            assert cited == set(rules), it.task_id
            seen.add((pre_reform, expected))
    # Each branch is exercised, so none of the assertions above is vacuous.
    assert seen == {
        (True, "LEI10637_10833_PIS_COFINS_NC"),
        (True, "NCM_RGI_SH"),
        (False, "LC214_REDUCED_RATES_ANNEXES"),
    }
