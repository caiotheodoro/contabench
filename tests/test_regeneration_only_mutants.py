"""Rules behind the nine statute mutants that only a regeneration gate used to catch.

The mutation run of D063 listed M01, M14, M19, M22, M36, M37, M38, M41 and M48 under
`killed_only_by_regeneration_gate` (the run of D073 listed seven of them): each failed a test
that compares a committed manifest with a regeneration and no test that states the rule
(`ISSUES.md` 21). Each test below states one of those rules on a case built so that the mutant
gives another answer. Which tests fail on each mutant is in the rows of the report of a full
run (`tests/test_statute_mutants_report.py`). A recheck file,
`data/manifests/statute_mutants_regeneration_only.json`, exists only while the committed report
lists such a mutant (`scripts/statute_mutants.py --regeneration-only`).

The tests state what the engine does. A comment names the provision the engine cites for the
case, or says that no source for the figure is in the tree. None is a comparison with a source
outside the tree, and none stands in for the professional review (`ISSUES.md` 1).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from contabench.rules.fiscal_coding import audit_nfse_document, evaluate_fiscal_coding
from contabench.rules.iss import evaluate_iss
from contabench.rules.simples import evaluate_simples
from contabench.rules.tables import SIMPLES_TABLES, interstate_icms_rate
from contabench.rules.transition import evaluate_transition
from contabench.schema import q_brl, q_fiscal

ROOT = Path(__file__).resolve().parents[1]
RECHECK = ROOT / "data/manifests/statute_mutants_regeneration_only.json"
THIS_FILE = "tests/test_regeneration_only_mutants.py"
CENT = Decimal("0.01")


def _script():
    spec = importlib.util.spec_from_file_location(
        "statute_mutants", ROOT / "scripts/statute_mutants.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- M01: cumulative PIS/COFINS is 0.65% + 3% (Lei 9.715 art. 8º, I; Lei 9.718 art. 8º) -------


def test_cumulative_pis_cofins_is_three_point_sixty_five_percent_of_gross_revenue() -> None:
    # A service with no ISS, so PIS/COFINS is the only tax inside the price: a net price of
    # 963.50 is a gross price of 1000.00 at 3.65%.
    # The non-cumulative regime is the contrast: 907.50 net is 1000.00 gross at 9.25%.
    for regime, net, due, rule in (
        ("lucro_presumido", "963.50", "36.50", "LEI9718_9715_PIS_COFINS_CUM"),
        ("lucro_real", "907.50", "92.50", "LEI10637_10833_PIS_COFINS_NC"),
    ):
        for year in (2025, 2026):
            out, steps = evaluate_transition(
                {
                    "operation_kind": "service",
                    "net_price_ex_tax_brl": net,
                    "regime": regime,
                    "legacy_icms_or_iss_rate": "0.00",
                },
                date(year, 6, 15),
            )
            assert out["legacy_pis_cofins_brl"] == due
            assert out["legacy_tax_brl"] == due
            if year == 2025:  # nothing is charged on top before 2026
                assert out["total_invoice_brl"] == "1000.00"
            assert rule in [s.rule_id for s in steps]


def test_cumulative_pis_cofins_on_goods_leaves_icms_out_of_its_base() -> None:
    # Same rate on goods: gross 1000.00 with ICMS 18% has a PIS/COFINS base of 820.00 (Tema 69),
    # 3.65% of it is 29.93, and the net price is 1000.00 - 180.00 - 29.93.
    out, _ = evaluate_transition(
        {
            "operation_kind": "goods",
            "net_price_ex_tax_brl": "790.07",
            "regime": "lucro_presumido",
            "legacy_icms_or_iss_rate": "0.18",
        },
        date(2025, 6, 15),
    )
    assert (out["legacy_icms_iss_brl"], out["legacy_pis_cofins_brl"]) == ("180.00", "29.93")


# --- M14: CBS is rounded half-even (RFB calculadora policy, DECISIONS D004) --------------------


def test_cbs_rounds_half_even_on_an_exact_half_centavo() -> None:
    # 2026, CBS 0.9% and IBS 0.1% on 1005.00: 9.045 and 1.005 exactly. Half-even gives 9.04 and
    # 1.00, half-up 9.05 and 1.01. On 1015.00 the two modes agree (9.135 -> 9.14), so the case
    # separates the modes and not a rate.
    out, _ = evaluate_transition(
        {"operation_kind": "goods", "net_price_ex_tax_brl": "1005.00"}, date(2026, 6, 15)
    )
    assert (out["cbs_highlighted_brl"], out["ibs_highlighted_brl"]) == ("9.04", "1.00")
    out, _ = evaluate_transition(
        {"operation_kind": "goods", "net_price_ex_tax_brl": "1015.00"}, date(2026, 6, 15)
    )
    assert out["cbs_highlighted_brl"] == "9.14"
    # The amount paid follows the highlighted one when the 2026 waiver is lost.
    out, _ = evaluate_transition(
        {
            "operation_kind": "goods",
            "net_price_ex_tax_brl": "1005.00",
            "accessory_obligations_met": False,
        },
        date(2026, 6, 15),
    )
    assert (out["cbs_cash_brl"], out["ibs_cash_brl"]) == ("9.04", "1.00")


# --- M19: the taxes that end with the reform are rounded half-up -------------------------------


def test_q_brl_rounds_half_up_and_q_fiscal_half_even() -> None:
    # The two policies differ only on an exact half centavo after an even digit.
    assert (q_brl(Decimal("0.125")), q_fiscal(Decimal("0.125"))) == (
        Decimal("0.13"),
        Decimal("0.12"),
    )
    assert (q_brl(Decimal("0.135")), q_fiscal(Decimal("0.135"))) == (
        Decimal("0.14"),
        Decimal("0.14"),
    )
    assert q_brl(Decimal("25.025")) == Decimal("25.03")


def test_icms_and_iss_round_half_up_on_an_exact_half_centavo() -> None:
    # ICMS 20% inside its own base, 2027 (no PIS/COFINS): base 100.10 / 0.80 = 125.125 and
    # ICMS 25.025 exactly. Half-up 25.03, half-even 25.02.
    out, _ = evaluate_transition(
        {
            "operation_kind": "goods",
            "net_price_ex_tax_brl": "100.10",
            "legacy_icms_or_iss_rate": "0.20",
        },
        date(2027, 6, 15),
    )
    assert out["legacy_icms_iss_brl"] == "25.03"
    assert out["legacy_tax_brl"] == "25.03"
    # ISS 5% of 1000.50 is 50.025 exactly.
    out, _ = evaluate_iss(
        {
            "service_item": "7.02",
            "provider_municipality": "3550308",
            "execution_municipality": "3550308",
            "borrower_municipality": "3550308",
            "service_value_brl": "1000.50",
        },
        date(2025, 6, 15),
    )
    assert (out["iss_rate"], out["iss_brl"]) == ("0.050000", "50.03")


# --- M22: a service export is exempt only when its result is abroad (LC 116 art. 2º) -----------


def test_a_service_export_whose_result_is_in_brazil_pays_iss() -> None:
    facts = {
        "service_item": "1.01",
        "provider_municipality": "3550308",
        "execution_municipality": "3550308",
        "borrower_municipality": "3550308",
        "service_value_brl": "10000.00",
        "is_export": True,
    }
    taxed, steps = evaluate_iss({**facts, "result_verified_abroad": False}, date(2025, 6, 15))
    assert taxed == {
        "iss_active": True,
        "situs_municipality": "3550308",
        "withholding_required": False,
        "iss_rate": "0.020000",
        "iss_brl": "200.00",
        "exempt_export": False,
    }
    test_step = next(s for s in steps if s.rule_id == "LC116_ART2_EXPORT_RESULTADO")
    assert test_step.output is False
    exempt, steps = evaluate_iss({**facts, "result_verified_abroad": True}, date(2025, 6, 15))
    assert (exempt["exempt_export"], exempt["iss_brl"]) == (True, "0.00")
    assert [s.rule_id for s in steps] == ["LC116_ART2_EXPORT_RESULTADO"]


def test_an_nfse_that_declares_no_iss_on_an_export_with_result_in_brazil_is_defective() -> None:
    # The same rule through the T5 auditor: the document treats the export as exempt.
    doc = {
        "service_item": "1.01",
        "cLocPrestador": "3550308",
        "cLocExecucao": "3550308",
        "cLocTomador": "3550308",
        "cLocIncid": "3550308",
        "tpRetISSQN": False,
        "vServ": "10000.00",
        "pAliq": "0.000000",
        "vISS": "0.00",
        "is_export": True,
        "result_verified_abroad": False,
    }
    out, _ = audit_nfse_document(doc, date(2025, 6, 15))
    assert out["is_valid"] is False
    assert out["tax_exposure_brl"] == "200.00"
    out, _ = audit_nfse_document(
        {**doc, "result_verified_abroad": True, "cLocIncid": "EXEMPT_EXPORT"}, date(2025, 6, 15)
    )
    assert out == {"is_valid": True, "defect_codes": [], "tax_exposure_brl": "0.00"}


# --- M36: revenue under ICMS substitution drops the ICMS share (LC 123 art. 18 § 4º-A, I) ------


def test_revenue_under_icms_substitution_drops_the_icms_share_of_the_das() -> None:
    # Anexo I, the whole month under substituição tributária.
    rbt12, rpa = Decimal("900000.00"), Decimal("50000.00")
    band = next(b for b in SIMPLES_TABLES["I"] if rbt12 <= b.upper_rbt12)
    icms_share = band.repartition["ICMS"]
    assert icms_share > 0
    eff = (rbt12 * band.aliq_nom - band.pd) / rbt12
    facts = {"base_annex": "I", "rbt12_brl": str(rbt12), "rpa_total_brl": str(rpa)}
    whole, _ = evaluate_simples(facts, date(2026, 7, 15))
    st, steps = evaluate_simples({**facts, "rpa_icms_st_brl": str(rpa)}, date(2026, 7, 15))
    assert Decimal(whole["das_brl"]) == (rpa * eff).quantize(CENT)
    assert Decimal(st["das_brl"]) == (rpa * eff * (1 - icms_share)).quantize(CENT)
    assert Decimal(st["das_brl"]) < Decimal(whole["das_brl"])
    assert "LC123_ART18_SEGREGACAO" in [s.rule_id for s in steps]
    # Stated once as a figure as well: 8.2% of 50,000.00 less the 33.5% that is ICMS.
    assert (whole["das_brl"], st["das_brl"]) == ("4100.00", "2726.50")


# --- M37: the ISS share of the DAS stops at 5% (LC 123 Anexos III to V, note) -------------------


def test_the_iss_share_of_the_das_is_capped_at_five_percent_through_2026() -> None:
    # Anexo III, faixa 5, at its upper limit: effective rate 17.51%, ISS share 33.5% of it, which
    # is 5.87% and above the cap. A month whose ISS was all withheld pays the DAS less the ISS
    # share, so the amount shows the cap: 100,000.00 * (17.51% - 5%).
    month = {"base_annex": "III", "rpa_total_brl": "100000.00", "rpa_iss_retido_brl": "100000.00"}
    out, steps = evaluate_simples({**month, "rbt12_brl": "3600000.00"}, date(2026, 7, 15))
    assert out["effective_rate"] == "0.175100"
    assert out["das_brl"] == "12510.00"
    cap_step = next(s for s in steps if s.rule_id == "LC123_ART18_ISS_CAP_5PCT")
    assert cap_step.output == "0.05"
    assert cap_step.inputs == {"uncapped_iss": "0.058659"}
    # At an RBT12 of 2,000,000.00 the ISS share is 4.93%: under the cap, so nothing is moved and
    # the month pays the effective rate less 33.5% of it. A cap of 4% would bind here.
    out, steps = evaluate_simples({**month, "rbt12_brl": "2000000.00"}, date(2026, 7, 15))
    eff = (Decimal("2000000") * Decimal("0.21") - Decimal("125640")) / Decimal("2000000")
    assert Decimal("0.04") < eff * Decimal("0.335") < Decimal("0.05")
    assert Decimal(out["das_brl"]) == (Decimal("100000") * eff * Decimal("0.665")).quantize(CENT)
    assert "LC123_ART18_ISS_CAP_5PCT" not in [s.rule_id for s in steps]


# --- M38: 7% from the South and Southeast, less ES, to the other states -------------------------

_T2 = {
    "issuer_regime": "lucro_real",
    "imported_over_40pct": False,
    "recipient_contribuinte": True,
    "st_role": "none",
    "ncm": "10063021",
    "transaction_value_brl": "10000.00",
}


def _t2(origin: str, dest: str, year: int = 2025) -> dict:
    out, _ = evaluate_fiscal_coding(
        {**_T2, "origin_uf": origin, "dest_uf": dest}, date(year, 6, 15)
    )
    return out


def test_interstate_icms_from_the_south_and_southeast_to_the_other_regions_is_seven_percent() -> (
    None
):
    # The 7% and 12% rates are not in the statute corpus (Resolução do Senado 22/1989 is not one
    # of its pages); this pins the engine's figures.
    for origin in ("SP", "RJ", "MG", "PR", "SC", "RS"):
        for dest in ("BA", "PE", "CE", "AM", "GO", "ES"):
            assert interstate_icms_rate(origin, dest, False) == Decimal("0.07")
    for origin, dest in (("SP", "RJ"), ("PR", "SP"), ("BA", "SP"), ("BA", "PE"), ("AM", "RS")):
        assert interstate_icms_rate(origin, dest, False) == Decimal("0.12")
    # Through the T2 engine, with the stake it prices.
    assert (_t2("SP", "BA")["icms_rate"], _t2("SP", "BA")["reference_tax_brl"]) == (
        "0.07",
        "700.00",
    )
    assert (_t2("BA", "SP")["icms_rate"], _t2("BA", "SP")["reference_tax_brl"]) == (
        "0.12",
        "1200.00",
    )


# --- M41: the internal rate of Paraná -----------------------------------------------------------


def test_the_internal_icms_rate_of_parana_is_nineteen_and_a_half_percent() -> None:
    # No state law is in the statute corpus, so 19.5% is the engine's figure and not one checked
    # against a source in the tree. The test fixes it so that a change is a decision.
    assert interstate_icms_rate("PR", "PR", False) == Decimal("0.195")
    assert interstate_icms_rate("PR", "PR", True) == Decimal("0.195")
    out = _t2("PR", "PR")
    assert (out["cfop"], out["icms_rate"], out["reference_tax_brl"]) == ("5102", "0.195", "1950.00")


# --- M48: 7.02, 7.05 and 16.01 are outside the 2% floor (LC 116 art. 8º-A § 1º) -----------------


def test_a_rate_under_two_percent_on_an_excepted_subitem_is_not_a_floor_violation() -> None:
    # São Paulo charges 5% on 7.02 in the engine's table; the document declares 1.5%. For an
    # excepted subitem that is a wrong rate. The same document for 1.01 (2% in the table) is a
    # floor violation, which keeps the contrast in one place.
    def codes(item: str, withheld: bool) -> list[str]:
        out, _ = audit_nfse_document(
            {
                "service_item": item,
                "cLocPrestador": "3550308",
                "cLocExecucao": "3550308",
                "cLocTomador": "3550308",
                "cLocIncid": "3550308",
                "tpRetISSQN": withheld,
                "vServ": "10000.00",
                "pAliq": "0.015000",
                "vISS": "150.00",
            },
            date(2025, 6, 15),
        )
        return out["defect_codes"]

    assert codes("7.02", True) == ["WRONG_ISS_RATE_OR_AMOUNT"]
    assert codes("7.05", True) == ["WRONG_ISS_RATE_OR_AMOUNT"]
    assert codes("16.01", False) == ["WRONG_ISS_RATE_OR_AMOUNT"]
    assert codes("1.01", False) == ["ISS_BELOW_2PCT_FLOOR"]


# --- the recheck file ---------------------------------------------------------------------------


def test_recheck_names_a_test_of_this_file_for_every_regeneration_only_mutant() -> None:
    # Not run on a mutant: it reads two files a run writes (`REPORT_TESTS` in the script).
    # Hashes of test files are not compared here: `scripts/statute_mutants.py --check` reports
    # a recheck made on other files, as it does for the report.
    script = _script()
    report = json.loads(script.REPORT.read_text(encoding="utf-8"))
    listed = report["killed_only_by_regeneration_gate"]
    if not listed:
        # A full run supersedes the recheck (D074's reversal clause): a file left here would be
        # a recheck of a report that is no longer in the tree.
        assert not RECHECK.exists(), "delete the recheck file: the report lists no mutant for it"
        return
    recheck = json.loads(RECHECK.read_text(encoding="utf-8"))
    assert recheck["mutants_sha256"] == script.mutants_sha256(), (
        "rerun `make statute-mutants-regeneration-only`"
    )
    assert recheck["report_sha256"] == hashlib.sha256(script.REPORT.read_bytes()).hexdigest(), (
        "the recheck is of another report: rerun `make statute-mutants-regeneration-only`"
    )
    assert [r["id"] for r in recheck["rows"]] == listed
    assert set(script.REGENERATION_GATES) <= set(recheck["tests_not_run"])
    assert set(script.TESTS_NOT_RUN) <= set(recheck["tests_not_run"])
    assert recheck["splits_generated_by_the_tests_run"] == ["dev", "val_cal"]
    assert THIS_FILE in script.ENGINE_TESTS
    assert recheck["still_only_regeneration_gate"] == [
        r["id"] for r in recheck["rows"] if not r["tests_failing"]
    ]
    assert recheck["still_only_regeneration_gate"] == []
    for row in recheck["rows"]:
        assert not set(row["tests_failing"]) & set(recheck["tests_not_run"])
        assert not set(row["tests_failing"]) & set(recheck["control_failures_not_counted_as_kills"])
        here = [t.split("::", 1)[1] for t in row["tests_failing"] if t.startswith(THIS_FILE + "::")]
        assert here, f"{row['id']} fails no test of this file"
        # A renamed or deleted test must not stay in the file as evidence.
        assert all(callable(globals().get(name)) for name in here), row["id"]
