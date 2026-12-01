"""Full statutory Simples Nacional & Simples Híbrido engine (LC 123/2006 + LC 214/2025)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from contabench.rules.ec132_calendar import reform_vat_rate
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.tables import SIMPLES_TABLES, SimplesBand
from contabench.schema import OFFICIAL_BASELINE_SCHEDULE, ProofStep, RateSchedule, q_brl, q_rate

SUBLIMITE_BRL = Decimal("3600000.00")
CEILING_BRL = Decimal("4800000.00")
FATOR_R_THRESHOLD = Decimal("0.28")
ISS_CAP_RATE = Decimal("0.05")
ANEXO_IV_CPP_RATE = Decimal("0.20")
# LC 214/2025 art. 517 rewrites LC 123 art. 18 §§ 1º, 1º-A and 5º-K with effect from this date
# (art. 544, III): the 12-month windows end one month earlier.
WINDOW_SHIFT_FROM = date(2027, 1, 1)


def _history(facts: dict[str, Any], key: str) -> list[Decimal]:
    """Monthly amounts before the assessment month, oldest first (last = previous month)."""
    return [Decimal(str(x)) for x in facts.get(key) or []]


def _window_12(history: list[Decimal], shifted: bool, key: str) -> Decimal:
    need = 13 if shifted else 12
    if len(history) < need:
        raise ValueError(f"{key} needs at least {need} months, got {len(history)}")
    return q_brl(sum(history[-13:-1] if shifted else history[-12:], Decimal("0")))


def _select_band(annex: str, rbt12: Decimal) -> SimplesBand:
    for band in SIMPLES_TABLES[annex]:
        if rbt12 <= band.upper_rbt12:
            return band
    return SIMPLES_TABLES[annex][-1]


def evaluate_simples(
    facts: dict[str, Any],
    as_of: date,
    rate_schedule: RateSchedule | None = None,
) -> tuple[dict[str, Any], list[ProofStep]]:
    """Evaluate Simples Nacional DAS + outside-DAS obligations + Simples Híbrido break-even.

    Expected `facts` keys:
      - base_annex: "I" | "II" | "III" | "IV" | "V"
      - subject_to_fator_r: bool
      - rbt12_brl: Decimal (or string), already measured under the rule in force at `as_of`
      - months_active: int, months of activity counting the assessment month; absent = an
        established firm. Through 2026, months 1 to 12 use the proportional RBT12 (RFB Q&A 5.4.1). From 2027 the first
        two months use the first bracket and months 3 to 13 a proportional RBT12 that leaves out
        the previous month (RFB Q&A 5.4.2).
      - monthly_revenue_history_brl: list, revenue of each month before the assessment month,
        oldest first. Replaces `rbt12_brl` (13+ entries) and `prior_revenue_sum_brl`; required
        for a start of activity dated 2027 or later.
      - prior_revenue_sum_brl: Decimal (start of activity through 2026, if no history is given)
      - fs12_brl: Decimal (12-month payroll + pró-labore + FGTS + CPP), measured as `rbt12_brl`
      - monthly_payroll_history_brl: list, same months as the revenue history; replaces `fs12_brl`
      - monthly_payroll_brl: Decimal (used for Anexo IV outside-DAS CPP)
      - rpa_total_brl: Decimal (current month gross revenue)
      - rpa_icms_st_brl: Decimal = 0
      - rpa_monofasico_brl: Decimal = 0
      - rpa_iss_retido_brl: Decimal = 0
      - rpa_export_brl: Decimal = 0
      - b2b_share: Decimal = 0 (for T3-Opt Simples Híbrido)
      - creditable_inputs_ratio: Decimal = 0 (inputs / revenue for T3-Opt)
      - b2b_buyer_discount_without_credit: Decimal = 1.0 (fraction of lost VAT credit passed back as price cut)
    """
    steps: list[ProofStep] = []
    schedule = rate_schedule or OFFICIAL_BASELINE_SCHEDULE

    base_annex = str(facts["base_annex"])
    subject_to_fator_r = bool(facts.get("subject_to_fator_r", False))
    months_raw = facts.get("months_active")
    months_active = int(months_raw) if months_raw is not None else None
    rpa_total = Decimal(str(facts["rpa_total_brl"]))
    shifted = as_of >= WINDOW_SHIFT_FROM
    revenue_history = _history(facts, "monthly_revenue_history_brl")
    first_bracket_only = False

    starting = months_active is not None and months_active <= (13 if shifted else 12)
    fator_r_fixed = (
        shifted
        and months_active is not None
        and months_active <= 2
        and subject_to_fator_r
        and base_annex in ("III", "V")
    )
    if starting and subject_to_fator_r and base_annex in ("III", "V") and not fator_r_fixed:
        # Res. CGSN 140/2018 art. 26 has its own Fator R rules for a start of activity; only the
        # 2027 rule for months 1 and 2 has a source here, so no gold is produced for the rest.
        raise ValueError("Fator R during a start of activity is not modelled")
    if shifted and any(
        Decimal(str(facts.get(k, "0"))) > 0
        for k in ("rpa_icms_st_brl", "rpa_monofasico_brl", "rpa_iss_retido_brl", "rpa_export_brl")
    ):
        # From 2027 the DAS is shared among different taxes (CBS replaces PIS/COFINS); the tables
        # here carry only the split in force through 2026.
        raise ValueError("Revenue segregation from 2027 is not modelled")

    # 1. RBT12: start of activity (LC 123 art. 18 § 2º) or the 12-month window (§ 1º)
    if shifted and months_active is not None and months_active <= 2:
        # No proportional RBT12 in the first two months; the first bracket applies.
        rbt12 = Decimal("0.00")
        first_bracket_only = True
        steps.append(
            ProofStep(
                rule_id="RFB_PR_SN_START_OF_ACTIVITY_2027",
                citation=DEFAULT_REGISTRY.get("RFB_PR_SN_START_OF_ACTIVITY_2027").citation,
                formula="months 1 and 2 of activity: first bracket, no proportional RBT12",
                inputs={"months_active": months_active},
                output="faixa 1",
            )
        )
    elif shifted and months_active is not None and months_active <= 13:
        if len(revenue_history) != months_active - 1:
            raise ValueError("monthly_revenue_history_brl must hold months_active - 1 months")
        base = sum(revenue_history[:-1], Decimal("0"))
        rbt12 = q_brl((base / Decimal(months_active - 2)) * Decimal("12"))
        steps.append(
            ProofStep(
                rule_id="RFB_PR_SN_START_OF_ACTIVITY_2027",
                citation=DEFAULT_REGISTRY.get("RFB_PR_SN_START_OF_ACTIVITY_2027").citation,
                formula="RBT12_prop = (revenue before the previous month / (NMIA - 2)) * 12",
                inputs={"months_active": months_active, "revenue_before_previous": str(base)},
                output=str(rbt12),
            )
        )
    elif not shifted and months_active is not None and months_active <= 12:
        if months_active == 1:
            rbt12 = q_brl(rpa_total * Decimal("12"))
            formula = "RBT12_prop = RPA_month1 * 12"
        else:
            if revenue_history:
                if len(revenue_history) != months_active - 1:
                    raise ValueError(
                        "monthly_revenue_history_brl must hold months_active - 1 months"
                    )
                prior_sum = sum(revenue_history, Decimal("0"))
            else:
                prior_sum = Decimal(str(facts["prior_revenue_sum_brl"]))
            rbt12 = q_brl((prior_sum / Decimal(months_active - 1)) * Decimal("12"))
            formula = "RBT12_prop = (prior_revenue_sum / (months_active - 1)) * 12"
        steps.append(
            ProofStep(
                rule_id="LC123_ART18_PROP_RBT12",
                citation=DEFAULT_REGISTRY.get("LC123_ART18_PROP_RBT12").citation,
                formula=formula,
                inputs={"months_active": months_active, "rpa_total_brl": str(rpa_total)},
                output=str(rbt12),
            )
        )
    elif revenue_history:
        rbt12 = _window_12(revenue_history, shifted, "monthly_revenue_history_brl")
    else:
        rbt12 = Decimal(str(facts["rbt12_brl"]))

    payroll_history = _history(facts, "monthly_payroll_history_brl")
    if shifted and not first_bracket_only and (len(revenue_history) >= 13 or payroll_history):
        steps.append(
            ProofStep(
                rule_id="LC123_ART18_WINDOW_2027",
                citation=DEFAULT_REGISTRY.get("LC123_ART18_WINDOW_2027").citation,
                formula="12 months preceding the month before the assessment month",
                inputs={"as_of": as_of.isoformat()},
                output=str(rbt12),
            )
        )

    # 2. Fator R discontinuity (LC 123 art. 18 § 5º-J)
    if payroll_history:
        fs12 = _window_12(payroll_history, shifted, "monthly_payroll_history_brl")
    else:
        fs12 = Decimal(str(facts.get("fs12_brl", "0")))
    fator_r = q_rate(fs12 / rbt12) if rbt12 > 0 else Decimal("0")
    effective_annex = base_annex
    if fator_r_fixed:
        fator_r = q_rate(FATOR_R_THRESHOLD)
        effective_annex = "III"
        steps.append(
            ProofStep(
                rule_id="RFB_CURSO_SN_FATOR_R_START_2027",
                citation=DEFAULT_REGISTRY.get("RFB_CURSO_SN_FATOR_R_START_2027").citation,
                formula="months 1 and 2 of activity: Fator R taken as 0.28 => Anexo III",
                inputs={"months_active": months_active},
                output=effective_annex,
            )
        )
    elif subject_to_fator_r and base_annex in ("III", "V"):
        effective_annex = "III" if fator_r >= FATOR_R_THRESHOLD else "V"
        steps.append(
            ProofStep(
                rule_id="LC123_ART18_FATOR_R",
                citation=DEFAULT_REGISTRY.get("LC123_ART18_FATOR_R").citation,
                formula="Anexo III if FS12/RBT12 >= 0.28 else Anexo V",
                inputs={"fs12_brl": str(fs12), "rbt12_brl": str(rbt12), "fator_r": str(fator_r)},
                output=effective_annex,
            )
        )

    # 3. Progressive bracket formula (LC 123 art. 18 § 1º-A)
    band = _select_band(effective_annex, rbt12)
    if rbt12 <= Decimal("0"):
        eff_rate_raw = band.aliq_nom
    else:
        eff_rate_raw = (rbt12 * band.aliq_nom - band.pd) / rbt12
    eff_rate = q_rate(eff_rate_raw)
    steps.append(
        ProofStep(
            rule_id="LC123_ART18_PROG_FORMULA",
            citation=DEFAULT_REGISTRY.get("LC123_ART18_PROG_FORMULA").citation,
            formula="(RBT12 * AliqNom - PD) / RBT12",
            inputs={
                "annex": effective_annex,
                "faixa": band.faixa,
                "rbt12_brl": str(rbt12),
                "aliq_nom": str(band.aliq_nom),
                "pd": str(band.pd),
            },
            output=str(eff_rate),
        )
    )

    # 4. Effective per-tax slices with 5% ISS cap redistribution (Faixa 5 Anexos III-V)
    slices: dict[str, Decimal] = {
        tax: eff_rate_raw * weight for tax, weight in band.repartition.items()
    }
    if "ISS" in slices and slices["ISS"] > ISS_CAP_RATE:
        excess = slices["ISS"] - ISS_CAP_RATE
        slices["ISS"] = ISS_CAP_RATE
        other_weight = sum(w for t, w in band.repartition.items() if t != "ISS")
        for tax, weight in band.repartition.items():
            if tax != "ISS" and other_weight > 0:
                slices[tax] += excess * (weight / other_weight)
        steps.append(
            ProofStep(
                rule_id="LC123_ART18_ISS_CAP_5PCT",
                citation=DEFAULT_REGISTRY.get("LC123_ART18_ISS_CAP_5PCT").citation,
                formula="Cap ISS slice at 5.00% and redistribute excess proportionally",
                inputs={"uncapped_iss": str(q_rate(eff_rate_raw * band.repartition["ISS"]))},
                output=str(ISS_CAP_RATE),
            )
        )

    # 5. Sublimite R$ 3.6M check (ICMS/ISS outside DAS in Faixa 6)
    exceeds_sublimite = rbt12 > SUBLIMITE_BRL
    if exceeds_sublimite:
        steps.append(
            ProofStep(
                rule_id="LC123_ART13A_SUBLIMITE_3600K",
                citation=DEFAULT_REGISTRY.get("LC123_ART13A_SUBLIMITE_3600K").citation,
                formula="RBT12 > 3,600,000 => ICMS/ISS collected outside DAS (Faixa 6 federal slices)",
                inputs={"rbt12_brl": str(rbt12)},
                output=True,
            )
        )

    # 6. Segregação de receitas (LC 123 art. 18 § 4º-A)
    rpa_st = Decimal(str(facts.get("rpa_icms_st_brl", "0")))
    rpa_mono = Decimal(str(facts.get("rpa_monofasico_brl", "0")))
    rpa_iss_ret = Decimal(str(facts.get("rpa_iss_retido_brl", "0")))
    rpa_export = Decimal(str(facts.get("rpa_export_brl", "0")))
    rpa_normal = rpa_total - rpa_st - rpa_mono - rpa_iss_ret - rpa_export
    if rpa_normal < 0:
        raise ValueError("Segregated revenues exceed total RPA")

    def bucket_rate(zero_taxes: set[str]) -> Decimal:
        return sum((r for t, r in slices.items() if t not in zero_taxes), Decimal("0"))

    das_normal = rpa_normal * bucket_rate(set())
    das_st = rpa_st * bucket_rate({"ICMS"})
    das_mono = rpa_mono * bucket_rate({"PIS", "COFINS"})
    das_iss_ret = rpa_iss_ret * bucket_rate({"ISS"})
    das_export = rpa_export * bucket_rate({"ICMS", "ISS", "PIS", "COFINS", "IPI"})
    das_brl = q_brl(das_normal + das_st + das_mono + das_iss_ret + das_export)

    if any(x > 0 for x in (rpa_st, rpa_mono, rpa_iss_ret, rpa_export)):
        steps.append(
            ProofStep(
                rule_id="LC123_ART18_SEGREGACAO",
                citation=DEFAULT_REGISTRY.get("LC123_ART18_SEGREGACAO").citation,
                formula="Sum(bucket_revenue * (eff_rate - excluded_tax_slices))",
                inputs={
                    "normal": str(rpa_normal),
                    "icms_st": str(rpa_st),
                    "monofasico": str(rpa_mono),
                    "iss_retido": str(rpa_iss_ret),
                    "export": str(rpa_export),
                },
                output=str(das_brl),
            )
        )

    # 7. Anexo IV outside-DAS employer CPP (20% of monthly payroll)
    outside_das_brl = Decimal("0.00")
    monthly_payroll = Decimal(str(facts.get("monthly_payroll_brl", "0")))
    if effective_annex == "IV" and monthly_payroll > 0:
        cpp_outside = q_brl(monthly_payroll * ANEXO_IV_CPP_RATE)
        outside_das_brl += cpp_outside
        steps.append(
            ProofStep(
                rule_id="LC123_ART18_ANEXO_IV_CPP",
                citation=DEFAULT_REGISTRY.get("LC123_ART18_ANEXO_IV_CPP").citation,
                formula="Anexo IV outside-DAS CPP = 0.20 * monthly_payroll",
                inputs={"monthly_payroll_brl": str(monthly_payroll)},
                output=str(cpp_outside),
            )
        )

    total_tax_brl = q_brl(das_brl + outside_das_brl)

    # 8. Optional T3-Opt: Simples Puro vs Simples Híbrido (LC 214 art. 41 § 3º & art. 47 § 9º)
    result: dict[str, Any] = {
        "annex": effective_annex,
        "faixa": band.faixa,
        "rbt12_used_brl": str(q_brl(rbt12)),
        "fator_r": str(fator_r),
        "effective_rate": str(eff_rate),
        "exceeds_sublimite_3600k": exceeds_sublimite,
        "das_brl": str(das_brl),
        "outside_das_brl": str(outside_das_brl),
        "total_tax_brl": str(total_tax_brl),
    }

    if as_of >= date(2027, 1, 1) and facts.get("evaluate_hibrido", False):
        b2b_share = Decimal(str(facts.get("b2b_share", "0")))
        input_ratio = Decimal(str(facts.get("creditable_inputs_ratio", "0")))
        pass_back = Decimal(str(facts.get("b2b_buyer_discount_without_credit", "1.0")))
        # LC 214 art. 41 § 3º: the option puts the firm under the regular regime, so the rate is
        # the one the regular regime charges on this date (same source as T6/T7; D026).
        vat_rate = reform_vat_rate(as_of, schedule)
        # Under Simples Puro: firm pays DAS, but B2B buyers only get credit for DAS-embedded
        # PIS/COFINS/ICMS/ISS slice, demanding a price discount for the missing VAT credit.
        das_vat_slice = sum(
            (slices.get(t, Decimal("0")) for t in ("PIS", "COFINS", "ICMS", "ISS")),
            Decimal("0"),
        )
        credit_gap_rate = max(Decimal("0"), vat_rate - das_vat_slice)
        puro_economic_cost = q_brl(
            total_tax_brl + rpa_total * b2b_share * credit_gap_rate * pass_back
        )
        # Under Simples Híbrido: firm excludes VAT slices from DAS, pays net regular VAT
        # (vat_rate * (1 - input_ratio) * rpa_total), and transfers 100% credit to B2B buyers.
        das_no_vat = q_brl(rpa_total * bucket_rate({"PIS", "COFINS", "ICMS", "ISS"}))
        net_regular_vat = q_brl(rpa_total * vat_rate * (Decimal("1") - input_ratio))
        hibrido_economic_cost = q_brl(das_no_vat + outside_das_brl + net_regular_vat)
        optimal_regime = (
            "simples_hibrido" if hibrido_economic_cost < puro_economic_cost else "simples_puro"
        )
        steps.append(
            ProofStep(
                rule_id="LC214_ART41_SIMPLES_HIBRIDO",
                citation=DEFAULT_REGISTRY.get("LC214_ART41_SIMPLES_HIBRIDO").citation,
                formula="Compare Simples Puro (DAS + B2B lost-credit discount) vs Híbrido (reduced DAS + net VAT)",
                inputs={
                    "vat_rate": str(q_rate(vat_rate)),
                    "b2b_share": str(b2b_share),
                    "input_ratio": str(input_ratio),
                    "puro_cost_brl": str(puro_economic_cost),
                    "hibrido_cost_brl": str(hibrido_economic_cost),
                },
                output=optimal_regime,
            )
        )
        result.update(
            {
                "puro_economic_cost_brl": str(puro_economic_cost),
                "hibrido_economic_cost_brl": str(hibrido_economic_cost),
                "optimal_regime": optimal_regime,
            }
        )

    return result, steps
