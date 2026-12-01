"""Bi-temporal 2025–2033 EC 132 / LC 214 dual-regime transition calculus engine.

Implements:
- Pre-reform por dentro ICMS + STF Tema 69 PIS/COFINS (ICMS excluded from PIS/COFINS base) + IPI
- 2026 test year (LC 214 art. 348 § 1º): CBS 0.9% + IBS 0.1% highlighted, cash payment waived
- 2027–2028: PIS/COFINS extinct, CBS full (-0.1pp transitional reduction), IS starts, IBS 0.1% test
- 2027–2032: the Imposto Seletivo is part of the ICMS base (LC 87/1996 art. 13 § 1º, III, added by
  LC 227/2026), while ICMS stays out of the Imposto Seletivo base (LC 214 art. 417 § 4º)
- 2029–2032: ICMS/ISS stepped down 90%→60% (por dentro) while CBS+IBS ramp (por fora),
  with mutually excluded bases (LC 214 art. 12 § 2º)
- 2033+: Full dual VAT (CBS + IBS por fora) + IS; ICMS/ISS extinct
- Art. 47 split-payment / efetiva extinção credit conditioning & art. 57 personal consumption denial
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.schema import (
    OFFICIAL_BASELINE_SCHEDULE,
    TRANSITION_COMPONENT_FIELDS,
    ProofStep,
    RateSchedule,
    TransitionComponents,
    q_aliq_pp,
    q_brl,
    q_fiscal,
    q_rate,
)

PIS_COFINS_NC = Decimal("0.0925")  # Lucro Real não-cumulativo (1.65% + 7.60%)
PIS_COFINS_CUM = Decimal("0.0365")  # Lucro Presumido cumulativo (0.65% + 3.00%)
TEST_CBS_2026 = Decimal("0.009")
TEST_IBS_UF_2026 = Decimal("0.001")  # 2026: IBS test rate is entirely the state share
TEST_IBS_UF_2027_2028 = Decimal("0.0005")
TEST_IBS_MUN_2027_2028 = Decimal("0.0005")
CBS_2027_2028_REDUCER = Decimal("0.001")


def _legacy_step_factor(year: int) -> Decimal:
    if year <= 2028:
        return Decimal("1.00")
    return {
        2029: Decimal("0.90"),
        2030: Decimal("0.80"),
        2031: Decimal("0.70"),
        2032: Decimal("0.60"),
    }.get(year, Decimal("0.00"))


def _ibs_ramp_factor(year: int) -> Decimal:
    if year <= 2025:
        return Decimal("0.00")
    if year in (2026, 2027, 2028):
        return Decimal("0.00")  # handled explicitly as fixed 0.1% test rate
    return {
        2029: Decimal("0.10"),
        2030: Decimal("0.20"),
        2031: Decimal("0.30"),
        2032: Decimal("0.40"),
    }.get(year, Decimal("1.00"))


def reform_nominal_rates_pp(year: int, schedule: RateSchedule) -> dict[str, Decimal]:
    """Nominal CBS / IBS-UF / IBS-Mun rates in percentage points for a calendar year.

    2026 test rates are statutory (and are the only ones RFB ships as reference data); from 2027
    the reference rates come from the explicit `RateSchedule`, never from a hardcoded value.
    """
    hundred = Decimal("100")
    if year <= 2025:
        cbs = uf = mun = Decimal("0")
    elif year == 2026:
        cbs, uf, mun = TEST_CBS_2026, TEST_IBS_UF_2026, Decimal("0")
    elif year in (2027, 2028):
        cbs = max(Decimal("0"), schedule.cbs_reference_rate - CBS_2027_2028_REDUCER)
        uf, mun = TEST_IBS_UF_2027_2028, TEST_IBS_MUN_2027_2028
    else:
        ramp = _ibs_ramp_factor(year)
        cbs = schedule.cbs_reference_rate
        uf = schedule.ibs_uf_reference_rate * ramp
        mun = schedule.ibs_mun_reference_rate * ramp
    # The DF-e layout carries nominal rates with at most 4 decimal places (type 3v2-4).
    return {
        "cbs": q_aliq_pp(cbs * hundred),
        "ibs_uf": q_aliq_pp(uf * hundred),
        "ibs_mun": q_aliq_pp(mun * hundred),
    }


def evaluate_transition(
    facts: dict[str, Any],
    as_of: date,
    rate_schedule: RateSchedule | None = None,
) -> tuple[dict[str, Any], list[ProofStep]]:
    """Evaluate full dual-regime indirect taxes on a goods or service transaction.

    Expected `facts` keys:
      - operation_kind: "goods" | "service"
      - net_price_ex_tax_brl: Decimal (economic net price before indirect taxes)
      - regime: "lucro_real" | "lucro_presumido"
      - legacy_icms_or_iss_rate: Decimal (e.g., 0.18 for ICMS, 0.05 for ISS)
      - legacy_ipi_rate: Decimal = 0
      - is_zfm_protected_ipi: bool = False
      - is_export: bool = False
      - lc214_reduction_pct: Decimal = 0 (0.00, 0.30, 0.60, 1.00)
      - selective_tax_category: str = "none"
      - accessory_obligations_met: bool = True (controls 2026 art. 348 waiver!)
      - prior_stage_tax_paid_brl: Decimal = 0 (input tax highlighted on purchase)
      - prior_stage_extinguished: bool = True (LC 214 art. 47 split-payment credit condition)
      - is_personal_consumption: bool = False (LC 214 art. 57 denial)
      - supplier_is_simples_puro: bool = False (limits credit under art. 47 § 9º)
      - simples_puro_embedded_credit_brl: Decimal = 0
    """
    steps: list[ProofStep] = []
    schedule = rate_schedule or OFFICIAL_BASELINE_SCHEDULE
    year = as_of.year

    op_kind = str(facts["operation_kind"])
    v_net = Decimal(str(facts["net_price_ex_tax_brl"]))
    regime = str(facts.get("regime", "lucro_real"))
    legacy_sub_rate = Decimal(str(facts.get("legacy_icms_or_iss_rate", "0.18")))
    legacy_ipi_rate = Decimal(str(facts.get("legacy_ipi_rate", "0.00")))
    is_zfm = bool(facts.get("is_zfm_protected_ipi", False))
    is_export = bool(facts.get("is_export", False))
    red_pct = Decimal(str(facts.get("lc214_reduction_pct", "0.00")))
    is_cat = str(facts.get("selective_tax_category", "none"))
    acc_met = bool(facts.get("accessory_obligations_met", True))

    # Direct exports are immune/zero-rated across all dates (important null-flip invariant!)
    if is_export:
        steps.append(
            ProofStep(
                rule_id="EXPORT_IMMUNITY_ALL_REGIMES",
                citation=DEFAULT_REGISTRY.get("EXPORT_IMMUNITY_ALL_REGIMES").citation,
                formula="Direct exports are immune/zero-rated across pre- and post-reform regimes",
                inputs={"is_export": True, "as_of": as_of.isoformat()},
                output="0.00",
            )
        )
        return {
            "regime_era": f"export_{year}",
            "legacy_tax_brl": "0.00",
            "cbs_highlighted_brl": "0.00",
            "ibs_highlighted_brl": "0.00",
            "is_highlighted_brl": "0.00",
            "highlighted_tax_brl": "0.00",
            "net_cash_payable_brl": "0.00",
            "recoverable_credit_brl": "0.00",
            "pis_cofins_compensation_2026_brl": "0.00",
            "total_invoice_brl": str(q_brl(v_net)),
            **dict.fromkeys(TRANSITION_COMPONENT_FIELDS, "0.00"),
        }, steps

    # 1. Legacy taxes (ICMS/ISS por dentro, PIS/COFINS through 2026 under STF Tema 69, IPI)
    legacy_factor = _legacy_step_factor(year)
    eff_sub_rate = q_rate(legacy_sub_rate * legacy_factor)
    pis_cofins_rate = (
        (PIS_COFINS_NC if regime == "lucro_real" else PIS_COFINS_CUM)
        if year <= 2026
        else Decimal("0.00")
    )

    if legacy_factor != Decimal("1.00") and year <= 2032:
        steps.append(
            ProofStep(
                rule_id="EC132_ADCT128_STEPDOWN_2029_2032",
                citation=DEFAULT_REGISTRY.get("EC132_ADCT128_STEPDOWN_2029_2032").citation,
                formula=f"legacy_sub_rate * {legacy_factor}",
                inputs={"base_rate": str(legacy_sub_rate), "year": year},
                output=str(eff_sub_rate),
            )
        )

    # Por dentro gross-up:
    # Under STF Tema 69 (RE 574.706), highlighted ICMS is excluded from the PIS/COFINS base.
    # Let G be the por-dentro gross price before por-fora IBS/CBS/IPI/IS.
    # Subnational tax = eff_sub_rate * G.
    # For goods (ICMS): PIS/COFINS base = G * (1 - eff_sub_rate).
    # For services (ISS): PIS/COFINS base = G (legacy conservative RFB rule; Tema 118 pending).
    # Net price ex-tax: V_net = G - sub_tax - pis_cofins_tax.
    if op_kind == "goods":
        eff_in_burden = eff_sub_rate + pis_cofins_rate * (Decimal("1") - eff_sub_rate)
        if pis_cofins_rate > 0 and eff_sub_rate > 0:
            steps.append(
                ProofStep(
                    rule_id="STF_TEMA69_ICMS_EX_PIS_COFINS",
                    citation=DEFAULT_REGISTRY.get("STF_TEMA69_ICMS_EX_PIS_COFINS").citation,
                    formula="PIS/COFINS base excludes highlighted ICMS: P_gross = V_net / (1 - icms - pc*(1-icms))",
                    inputs={"icms": str(eff_sub_rate), "pis_cofins": str(pis_cofins_rate)},
                    output=str(q_rate(eff_in_burden)),
                )
            )
    else:
        eff_in_burden = eff_sub_rate + pis_cofins_rate

    # Imposto Seletivo (from 2027): ad valorem on the price without consumption taxes. ICMS and ISS
    # are outside its base through 2032 (LC 214 art. 417 § 4º), so it does not depend on them and
    # is computed first. The published (rounded) amount is the one that feeds every other base.
    is_rate = (
        schedule.selective_tax_rates.get(is_cat, Decimal("0.00"))
        if year >= 2027
        else Decimal("0.00")
    )
    is_brl = q_fiscal(q_fiscal(v_net) * is_rate)
    is_step = ProofStep(
        rule_id="LC214_ART409_IMPOSTO_SELETIVO",
        citation=DEFAULT_REGISTRY.get("LC214_ART409_IMPOSTO_SELETIVO").citation,
        formula="IS ad valorem on the sale value, outside its own base; enters the IBS/CBS base",
        inputs={"category": is_cat, "rate": str(is_rate)},
        output=str(is_brl),
    )

    # LC 87/1996 art. 13 § 1º, III (LC 227/2026): from 2027-01-01 the Imposto Seletivo is part of
    # the ICMS base. ICMS ends in 2033 (eff_sub_rate is 0), so the window is 2027–2032.
    is_in_sub_base = is_brl > 0 and eff_sub_rate > 0
    if is_in_sub_base and op_kind != "goods":
        # The corpus has no text putting the Imposto Seletivo in the ISS base (LC 116 art. 7º does
        # not mention it), and no generated item is a service with a selective category.
        raise ValueError(
            "Imposto Seletivo on a service that still pays ISS (2027–2032) is not modelled: "
            "no statute text in the corpus says whether it enters the ISS base"
        )
    ipi_active_rate = legacy_ipi_rate if (year <= 2026 or is_zfm) else Decimal("0.00")
    if is_in_sub_base and ipi_active_rate > 0:
        # IPI survives 2027 only for ZFM-protected goods; how its base treats the Imposto Seletivo
        # is not in the corpus either.
        raise ValueError(
            "IPI together with Imposto Seletivo inside the ICMS base (ZFM goods, 2027–2032) "
            "is not modelled"
        )

    if is_in_sub_base:
        # PIS/COFINS are extinct from 2027, so the only por dentro tax is ICMS:
        # base = V_net + IS + ICMS  =>  base = (V_net + IS) / (1 - icms).
        steps.append(is_step)
        sub_base = (v_net + is_brl) / (Decimal("1") - eff_in_burden)
        sub_tax_brl = q_brl(sub_base * eff_sub_rate)
        # Price with ICMS inside and without the Imposto Seletivo, which is charged on top.
        p_por_dentro = sub_base - is_brl
        steps.append(
            ProofStep(
                rule_id="LC87_ART13_IS_IN_ICMS_BASE_2027",
                citation=DEFAULT_REGISTRY.get("LC87_ART13_IS_IN_ICMS_BASE_2027").citation,
                formula="ICMS base = (net price + Imposto Seletivo) / (1 - icms)",
                inputs={
                    "net_price": str(q_brl(v_net)),
                    "imposto_seletivo": str(is_brl),
                    "icms": str(eff_sub_rate),
                },
                output=str(q_brl(sub_base)),
            )
        )
    else:
        p_por_dentro = (
            v_net / (Decimal("1") - eff_in_burden) if eff_in_burden < Decimal("1") else v_net
        )
        sub_tax_brl = q_brl(p_por_dentro * eff_sub_rate)
    pc_base = p_por_dentro * (Decimal("1") - eff_sub_rate) if op_kind == "goods" else p_por_dentro
    pis_cofins_brl = q_brl(pc_base * pis_cofins_rate)

    # IPI (zeroed from 2027 except ZFM-protected items)
    ipi_brl = q_brl(p_por_dentro * ipi_active_rate) if op_kind == "goods" else Decimal("0.00")
    legacy_tax_brl = q_brl(sub_tax_brl + pis_cofins_brl + ipi_brl)
    if sub_tax_brl > 0:
        sub_rule = "LC87_ART13_ICMS_POR_DENTRO" if op_kind == "goods" else "LC116_ART7_ISS_BASE"
        steps.append(
            ProofStep(
                rule_id=sub_rule,
                citation=DEFAULT_REGISTRY.get(sub_rule).citation,
                formula=(
                    "The tax is part of its own base: tax = rate * ICMS base"
                    if is_in_sub_base
                    else "The tax is part of its own base: gross = net / (1 - por dentro burden)"
                ),
                inputs={"rate": str(eff_sub_rate), "net_price": str(q_brl(v_net))},
                output=str(sub_tax_brl),
            )
        )
    if pis_cofins_brl > 0:
        pc_rule = (
            "LEI10637_10833_PIS_COFINS_NC"
            if regime == "lucro_real"
            else "LEI9718_9715_PIS_COFINS_CUM"
        )
        steps.append(
            ProofStep(
                rule_id=pc_rule,
                citation=DEFAULT_REGISTRY.get(pc_rule).citation,
                formula="PIS/COFINS on gross revenue (through 2026)",
                inputs={"rate": str(pis_cofins_rate)},
                output=str(pis_cofins_brl),
            )
        )

    # 2. Dual VAT (CBS + IBS por fora on V_net — strictly excluding legacy ICMS/ISS/PIS/COFINS!)
    # The Imposto Seletivo computed above enters the IBS/CBS base (LC 214 art. 12 § 1º).
    # Numeric policy follows RFB calculadora-rtc ADR003 (see DECISIONS.md D004): every published
    # number is rounded once, half-even; the published vIS feeds vBC; the effective rate is
    # rounded to 4 places in percentage points before it multiplies vBC; IBS is computed per
    # entity and vIBS = vIBSUF + vIBSMun (NT 2025.002-RTC rule UB54a-10).
    vat_base = q_fiscal(v_net + is_brl)
    if is_brl > 0 and not is_in_sub_base:
        steps.append(is_step)
    multiplier = Decimal("1") - red_pct
    nominal = reform_nominal_rates_pp(year, schedule)
    cbs_eff_pp = q_aliq_pp(nominal["cbs"] * multiplier)
    ibs_uf_eff_pp = q_aliq_pp(nominal["ibs_uf"] * multiplier)
    ibs_mun_eff_pp = q_aliq_pp(nominal["ibs_mun"] * multiplier)
    cbs_hl = q_fiscal(vat_base * cbs_eff_pp / 100)
    ibs_hl = q_fiscal(vat_base * ibs_uf_eff_pp / 100) + q_fiscal(vat_base * ibs_mun_eff_pp / 100)
    cbs_eff = cbs_eff_pp / 100
    ibs_eff = (ibs_uf_eff_pp + ibs_mun_eff_pp) / 100

    compensation_2026 = Decimal("0.00")
    if year <= 2025:
        regime_era = "pre_reform_2025"
        cbs_cash = Decimal("0.00")
        ibs_cash = Decimal("0.00")
    elif year == 2026:
        regime_era = "test_year_2026"
        # Art. 348 § 1º: no payment when accessory obligations are fulfilled. Otherwise the amount
        # paid is offset against PIS/COFINS due in the same period (art. 348, I; ADCT art. 125 § 1º).
        cbs_cash = Decimal("0.00") if acc_met else cbs_hl
        ibs_cash = Decimal("0.00") if acc_met else ibs_hl
        compensation_2026 = min(cbs_cash + ibs_cash, pis_cofins_brl)
        steps.append(
            ProofStep(
                rule_id="LC214_ART348_2026_TEST_WAIVER",
                citation=DEFAULT_REGISTRY.get("LC214_ART348_2026_TEST_WAIVER").citation,
                formula="2026: CBS 0.9% + IBS 0.1%; no payment iff accessory obligations met, else offset against PIS/COFINS",
                inputs={"accessory_obligations_met": acc_met, "reduction_pct": str(red_pct)},
                output={"cbs_hl": str(cbs_hl), "ibs_hl": str(ibs_hl), "cash_waived": acc_met},
            )
        )
    elif year in (2027, 2028):
        regime_era = f"cbs_full_ibs_test_{year}"
        cbs_cash = cbs_hl
        ibs_cash = ibs_hl  # LC 214 art. 344: charged at 0.05% + 0.05%; the waiver is 2026 only
        steps.append(
            ProofStep(
                rule_id="LC214_2027_CBS_FULL_PIS_EXTINCT",
                citation=DEFAULT_REGISTRY.get("LC214_2027_CBS_FULL_PIS_EXTINCT").citation,
                formula="2027–2028: PIS/COFINS=0, CBS=(ref-0.1pp)*(1-red), IBS 0.05% + 0.05% charged, IS active",
                inputs={
                    "cbs_eff": str(q_rate(cbs_eff)),
                    "ibs_eff": str(q_rate(ibs_eff)),
                    "is_brl": str(is_brl),
                },
                output={"cbs_cash": str(cbs_cash), "ibs_cash": str(ibs_cash)},
            )
        )
    elif 2029 <= year <= 2032:
        regime_era = f"dual_transition_{year}"
        ibs_ramp = _ibs_ramp_factor(year)
        cbs_cash = cbs_hl
        ibs_cash = ibs_hl
        steps.append(
            ProofStep(
                rule_id="LC214_ART12_POR_FORA",
                citation=DEFAULT_REGISTRY.get("LC214_ART12_POR_FORA").citation,
                formula="Dual 2029–2032: ICMS/ISS por dentro excluded from por fora CBS+IBS base",
                inputs={"vat_base": str(q_brl(vat_base)), "ibs_ramp": str(ibs_ramp)},
                output={"cbs_brl": str(cbs_cash), "ibs_brl": str(ibs_cash)},
            )
        )
    else:
        regime_era = "full_dual_vat_2033"
        cbs_cash = cbs_hl
        ibs_cash = ibs_hl
        steps.append(
            ProofStep(
                rule_id="EC132_2033_FULL_DUAL_VAT",
                citation=DEFAULT_REGISTRY.get("EC132_2033_FULL_DUAL_VAT").citation,
                formula="2033+: ICMS/ISS=0, full por fora CBS + IBS on (V_net + IS)",
                inputs={"vat_base": str(q_brl(vat_base)), "reduction_pct": str(red_pct)},
                output={"cbs_brl": str(cbs_cash), "ibs_brl": str(ibs_cash)},
            )
        )

    if year >= 2026 and red_pct > 0:
        steps.append(
            ProofStep(
                rule_id="LC214_REDUCED_RATES_ANNEXES",
                citation=DEFAULT_REGISTRY.get("LC214_REDUCED_RATES_ANNEXES").citation,
                formula="Apply statutory LC 214 reduction (1 - reduction_pct)",
                inputs={"reduction_pct": str(red_pct)},
                output=str(multiplier),
            )
        )

    # 3. Input credit appropriation (LC 214 art. 47 & art. 57 vs pre-2027)
    prior_tax = Decimal(str(facts.get("prior_stage_tax_paid_brl", "0")))
    prior_extinguished = bool(facts.get("prior_stage_extinguished", True))
    personal_use = bool(facts.get("is_personal_consumption", False))
    supplier_simples_puro = bool(facts.get("supplier_is_simples_puro", False))
    simples_embedded = Decimal(str(facts.get("simples_puro_embedded_credit_brl", "0")))

    if prior_tax <= 0 or personal_use:
        recoverable_credit = Decimal("0.00")
        if personal_use and year >= 2027:
            steps.append(
                ProofStep(
                    rule_id="LC214_ART57_PERSONAL_CONSUMPTION",
                    citation=DEFAULT_REGISTRY.get("LC214_ART57_PERSONAL_CONSUMPTION").citation,
                    formula="Personal use/consumption => zero IBS/CBS credit",
                    inputs={"is_personal_consumption": True},
                    output="0.00",
                )
            )
    elif year >= 2027:
        if not prior_extinguished:
            recoverable_credit = Decimal("0.00")
        elif supplier_simples_puro:
            recoverable_credit = q_brl(min(prior_tax, simples_embedded))
        else:
            recoverable_credit = q_brl(prior_tax)
        steps.append(
            ProofStep(
                rule_id="LC214_ART47_SPLIT_PAYMENT_CREDIT",
                citation=DEFAULT_REGISTRY.get("LC214_ART47_SPLIT_PAYMENT_CREDIT").citation,
                formula="Credit allowed iff prior-stage tax extinguished (capped at DAS slice if Simples Puro)",
                inputs={
                    "prior_tax": str(prior_tax),
                    "prior_extinguished": prior_extinguished,
                    "supplier_simples_puro": supplier_simples_puro,
                },
                output=str(recoverable_credit),
            )
        )
    else:
        # Legacy: Lucro Real non-cumulative credits on invoice issuance (even before cash extinguishment)
        recoverable_credit = q_brl(prior_tax) if regime == "lucro_real" else Decimal("0.00")

    highlighted_tax = q_brl(legacy_tax_brl + cbs_hl + ibs_hl + is_brl)
    net_cash_payable = q_brl(
        max(
            Decimal("0.00"),
            legacy_tax_brl + cbs_cash + ibs_cash - compensation_2026 + is_brl - recoverable_credit,
        )
    )
    total_invoice = q_brl(p_por_dentro + ipi_brl + is_brl + cbs_hl + ibs_hl)

    return {
        "regime_era": regime_era,
        "legacy_tax_brl": str(legacy_tax_brl),
        "cbs_highlighted_brl": str(cbs_hl),
        "ibs_highlighted_brl": str(ibs_hl),
        "is_highlighted_brl": str(is_brl),
        "highlighted_tax_brl": str(highlighted_tax),
        "net_cash_payable_brl": str(net_cash_payable),
        "recoverable_credit_brl": str(recoverable_credit),
        "pis_cofins_compensation_2026_brl": str(q_brl(compensation_2026)),
        "total_invoice_brl": str(total_invoice),
        # Components of the amount paid, one per tax (DECISIONS.md D032). Each is the value
        # already computed above; none is rounded again.
        "legacy_icms_iss_brl": str(sub_tax_brl),
        "legacy_pis_cofins_brl": str(pis_cofins_brl),
        "legacy_ipi_brl": str(ipi_brl),
        "cbs_cash_brl": str(cbs_cash),
        "ibs_cash_brl": str(ibs_cash),
        "is_brl": str(is_brl),
    }, steps


def transition_component_violations(
    answer: Mapping[str, Any],
    as_of: date,
    facts: Mapping[str, Any],
) -> list[str]:
    """Check the component fields of one `evaluate_transition` answer; return what fails.

    An empty list means every check holds. The checks are:

    1. The six fields exist and parse strictly (`TransitionComponents`).
    2. `legacy_tax_brl` is the sum of the three legacy components.
    3. `net_cash_payable_brl` is max(0, sum of the six components
       - `pis_cofins_compensation_2026_brl` - `recoverable_credit_brl`). The components do not
       sum to the net amount by themselves: the 2026 offset and the input credit are subtracted
       and the result is floored at zero.
    4. `is_brl` equals `is_highlighted_brl`; `cbs_cash_brl` and `ibs_cash_brl` are either zero
       or the highlighted amount.
    5. Calendar zeros: no CBS, IBS or Imposto Seletivo paid in 2025; no Imposto Seletivo before
       2027; no PIS/COFINS from 2027; no IPI from 2027 outside the Zona Franca case; no ICMS/ISS
       from 2033; every component zero on an export.
    """
    try:
        comp = TransitionComponents.from_answer(answer)
    except (KeyError, ValueError) as exc:
        return [f"components do not parse: {exc}"]

    def money(key: str) -> Decimal:
        return Decimal(str(answer[key]))

    zero = Decimal("0.00")
    out: list[str] = []
    legacy = comp.legacy_icms_iss_brl + comp.legacy_pis_cofins_brl + comp.legacy_ipi_brl
    if legacy != money("legacy_tax_brl"):
        out.append(
            f"legacy components sum to {legacy}, legacy_tax_brl is {answer['legacy_tax_brl']}"
        )
    expected_net = max(
        zero,
        comp.gross_brl
        - money("pis_cofins_compensation_2026_brl")
        - money("recoverable_credit_brl"),
    )
    if expected_net != money("net_cash_payable_brl"):
        out.append(
            f"components give net {expected_net}, net_cash_payable_brl is "
            f"{answer['net_cash_payable_brl']}"
        )
    if comp.is_brl != money("is_highlighted_brl"):
        out.append("is_brl differs from is_highlighted_brl")
    if comp.cbs_cash_brl not in (zero, money("cbs_highlighted_brl")):
        out.append("cbs_cash_brl is neither zero nor cbs_highlighted_brl")
    if comp.ibs_cash_brl not in (zero, money("ibs_highlighted_brl")):
        out.append("ibs_cash_brl is neither zero nor ibs_highlighted_brl")

    year = as_of.year
    must_be_zero: list[str] = []
    if bool(facts.get("is_export", False)):
        must_be_zero.extend(TRANSITION_COMPONENT_FIELDS)
    if year <= 2025:
        must_be_zero.extend(["cbs_cash_brl", "ibs_cash_brl"])
    if year <= 2026:
        must_be_zero.append("is_brl")
    if year >= 2027:
        must_be_zero.append("legacy_pis_cofins_brl")
        if not bool(facts.get("is_zfm_protected_ipi", False)):
            must_be_zero.append("legacy_ipi_brl")
    if year >= 2033:
        must_be_zero.append("legacy_icms_iss_brl")
    for key in dict.fromkeys(must_be_zero):
        if getattr(comp, key) != zero:
            out.append(f"{key} is {getattr(comp, key)} in {year}, expected 0.00")
    return out
