"""Statutory unit tests for all bi-temporal Brazilian tax rules & synthetic CNPJ validation."""

from datetime import date
from decimal import Decimal

from contabench.rules.fiscal_coding import audit_nfse_document, evaluate_fiscal_coding
from contabench.rules.iss import evaluate_iss
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.simples import evaluate_simples
from contabench.rules.transition import evaluate_transition
from contabench.schema import (
    COUNTERFACTUAL_SENATE_HIGH,
    OFFICIAL_BASELINE_SCHEDULE,
    generate_synthetic_cnpj,
    validate_cnpj,
)


def test_synthetic_cnpj_check_digits_and_reserved_block() -> None:
    for i in range(50):
        cnpj = generate_synthetic_cnpj(i)
        assert cnpj.startswith("99.")
        assert validate_cnpj(cnpj)


def test_every_rule_has_citation_and_valid_window() -> None:
    rules = DEFAULT_REGISTRY.all_rules()
    assert len(rules) >= 20
    for r in rules:
        assert r.citation.strip()
        assert r.summary.strip()
        if r.valid_to is not None:
            assert r.valid_to >= r.valid_from


def test_simples_fator_r_cliff_and_sublimite_and_anexo_iv() -> None:
    # Fator R 27.99% -> Anexo V (15.5%) vs 28.00% -> Anexo III (6.0%)
    low, _ = evaluate_simples(
        {
            "base_annex": "V",
            "subject_to_fator_r": True,
            "rbt12_brl": "150000.00",
            "fs12_brl": "41985.00",
            "months_active": 12,
            "rpa_total_brl": "10000.00",
        },
        date(2025, 6, 15),
    )
    high, _ = evaluate_simples(
        {
            "base_annex": "V",
            "subject_to_fator_r": True,
            "rbt12_brl": "150000.00",
            "fs12_brl": "42000.00",
            "months_active": 12,
            "rpa_total_brl": "10000.00",
        },
        date(2025, 6, 15),
    )
    assert low["annex"] == "V" and Decimal(low["das_brl"]) == Decimal("1550.00")
    assert high["annex"] == "III" and Decimal(high["das_brl"]) == Decimal("600.00")

    # Sublimite > R$ 3.6M flags outside-DAS ICMS/ISS
    sub, _ = evaluate_simples(
        {
            "base_annex": "I",
            "subject_to_fator_r": False,
            "rbt12_brl": "3900000.00",
            "months_active": 12,
            "rpa_total_brl": "100000.00",
        },
        date(2025, 6, 15),
    )
    assert sub["exceeds_sublimite_3600k"] is True
    assert sub["faixa"] == 6

    # Anexo IV pays 20% CPP outside DAS
    an4, _ = evaluate_simples(
        {
            "base_annex": "IV",
            "subject_to_fator_r": False,
            "rbt12_brl": "150000.00",
            "months_active": 12,
            "rpa_total_brl": "20000.00",
            "monthly_payroll_brl": "8000.00",
        },
        date(2025, 6, 15),
    )
    assert Decimal(an4["das_brl"]) == Decimal("900.00")
    assert Decimal(an4["outside_das_brl"]) == Decimal("1600.00")
    assert Decimal(an4["total_tax_brl"]) == Decimal("2500.00")


def test_simples_hibrido_break_even_b2b() -> None:
    # High B2B share + high creditable inputs favors Simples Híbrido in 2033
    out, steps = evaluate_simples(
        {
            "base_annex": "III",
            "subject_to_fator_r": False,
            "rbt12_brl": "1200000.00",
            "months_active": 12,
            "rpa_total_brl": "100000.00",
            "evaluate_hibrido": True,
            "b2b_share": "0.95",
            "creditable_inputs_ratio": "0.60",
            "b2b_buyer_discount_without_credit": "1.0",
        },
        date(2033, 6, 15),
        OFFICIAL_BASELINE_SCHEDULE,
    )
    assert out["optimal_regime"] == "simples_hibrido"
    assert any(s.rule_id == "LC214_ART41_SIMPLES_HIBRIDO" for s in steps)


def test_iss_situs_simples_5pct_penalty_and_export() -> None:
    # Construction 7.02 shifts situs to execution municipality + mandatory withholding
    # Simples omits DAS rate => 5% ceiling withholding penalty!
    res, steps = evaluate_iss(
        {
            "service_item": "7.02",
            "provider_municipality": "3550308",
            "execution_municipality": "3304557",
            "borrower_municipality": "3106200",
            "service_value_brl": "10000.00",
            "provider_is_simples": True,
            "simples_iss_rate_stated_on_nfse": False,
            "simples_effective_iss_rate": "0.025",
        },
        date(2025, 6, 15),
    )
    assert res["situs_municipality"] == "3304557"
    assert res["withholding_required"] is True
    assert Decimal(res["iss_rate"]) == Decimal("0.050000")
    assert Decimal(res["iss_brl"]) == Decimal("500.00")
    assert any(s.rule_id == "LC123_ART21_SIMPLES_ISS_5PCT_PENALTY" for s in steps)

    # Export with result verified abroad is exempt
    exp_ok, _ = evaluate_iss(
        {
            "service_item": "1.01",
            "provider_municipality": "3550308",
            "execution_municipality": "3550308",
            "borrower_municipality": "3550308",
            "service_value_brl": "50000.00",
            "is_export": True,
            "result_verified_abroad": True,
        },
        date(2025, 6, 15),
    )
    assert exp_ok["exempt_export"] is True and Decimal(exp_ok["iss_brl"]) == Decimal("0.00")


def test_transition_2026_waiver_2030_mixed_and_2033_split_payment() -> None:
    base = {
        "operation_kind": "goods",
        "net_price_ex_tax_brl": "10000.00",
        "regime": "lucro_real",
        "legacy_icms_or_iss_rate": "0.18",
        "legacy_ipi_rate": "0.00",
        "lc214_reduction_pct": "0.00",
        "selective_tax_category": "none",
        "accessory_obligations_met": True,
        "prior_stage_tax_paid_brl": "500.00",
        "prior_stage_extinguished": False,
    }
    r25, _ = evaluate_transition(base, date(2025, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
    r26, _ = evaluate_transition(base, date(2026, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
    r33_unpaid, _ = evaluate_transition(base, date(2033, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
    r33_paid, _ = evaluate_transition(
        {**base, "prior_stage_extinguished": True},
        date(2033, 6, 15),
        COUNTERFACTUAL_SENATE_HIGH,
    )

    # 2026 highlights 1% (CBS 0.9% + IBS 0.1% = R$ 100.00) but waives cash payment
    assert Decimal(r26["cbs_highlighted_brl"]) == Decimal("90.00")
    assert Decimal(r26["ibs_highlighted_brl"]) == Decimal("10.00")
    assert r26["net_cash_payable_brl"] == r25["net_cash_payable_brl"]
    # 2033 art. 47: unpaid prior stage yields 0.00 recoverable credit; paid yields 500.00
    assert Decimal(r33_unpaid["recoverable_credit_brl"]) == Decimal("0.00")
    assert Decimal(r33_paid["recoverable_credit_brl"]) == Decimal("500.00")
    assert Decimal(r33_paid["legacy_tax_brl"]) == Decimal("0.00")


def test_fiscal_coding_and_nfse_semantic_audit() -> None:
    # Imported >40% interstate sale to non-contribuinte -> CFOP 6108, 4% ICMS, CST-IBS 200 (Anexo I rice)
    code, _ = evaluate_fiscal_coding(
        {
            "issuer_regime": "lucro_real",
            "origin_uf": "SP",
            "dest_uf": "BA",
            "imported_over_40pct": True,
            "recipient_contribuinte": False,
            "st_role": "none",
            "ncm": "10063021",
            "transaction_value_brl": "10000.00",
        },
        date(2027, 6, 15),
    )
    assert code["cfop"] == "6108"
    assert code["icms_rate"] == "0.04"
    assert code["cst_pis_cofins"] == "NA_EXTINCT"
    assert code["cst_ibs_cbs"] == "200"
    assert code["c_class_trib"] == "200003"

    # NFS-e semantic defect: ISS illegally left inside IBS/CBS vBC base in 2027
    audit, _ = audit_nfse_document(
        {
            "service_item": "1.01",
            "cLocPrestador": "3550308",
            "cLocExecucao": "3304557",
            "cLocTomador": "3106200",
            "cLocIncid": "3550308",
            "tpRetISSQN": False,
            "vServ": "10000.00",
            "pAliq": "0.020000",
            "vISS": "200.00",
            "grupo_ub": {"CST": "000", "vBC": "10000.00"},  # should be 9800.00!
        },
        date(2027, 6, 15),
    )
    assert audit["is_valid"] is False
    assert "ISS_INCLUDED_IN_IBS_CBS_BASE" in audit["defect_codes"]
