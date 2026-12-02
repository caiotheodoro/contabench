"""Full statutory ISS engine under LC 116/2003 + LC 123/2006 art. 21 § 4º."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from contabench.rules.ec132_calendar import legacy_icms_iss_factor
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.tables import CAPITAL_CTM_ISS_RATES, ISS_SERVICE_CATALOG
from contabench.schema import ProofStep, q_brl, q_rate

ISS_FLOOR = Decimal("0.02")
ISS_CEILING = Decimal("0.05")


def evaluate_iss(
    facts: dict[str, Any],
    as_of: date,
) -> tuple[dict[str, Any], list[ProofStep]]:
    """Evaluate ISS situs, withholding, rate bounds, export exemption, and BRL tax.

    Expected `facts` keys:
      - service_item: LC 116 code (e.g., "7.02", "1.01", "17.14")
      - provider_municipality: IBGE 7-digit code
      - execution_municipality: IBGE 7-digit code
      - borrower_municipality: IBGE 7-digit code
      - service_value_brl: Decimal
      - is_export: bool = False
      - result_verified_abroad: bool = False
      - provider_is_simples: bool = False
      - simples_iss_rate_stated_on_nfse: bool = True
      - simples_effective_iss_rate: Decimal | None = None
      - custom_ctm_rates: dict[str, Decimal] | None = None (optional municipality -> rate override)
    """
    steps: list[ProofStep] = []
    item_code = str(facts["service_item"])
    service = ISS_SERVICE_CATALOG[item_code]
    value = Decimal(str(facts["service_value_brl"]))

    # 0. Post-2032 ISS extinction (EC 132/2023)
    if as_of >= date(2033, 1, 1):
        steps.append(
            ProofStep(
                rule_id="EC132_2033_FULL_DUAL_VAT",
                citation=DEFAULT_REGISTRY.get("EC132_2033_FULL_DUAL_VAT").citation,
                formula="ISS extinguished from 2033-01-01 (replaced by IBS)",
                inputs={"as_of": as_of.isoformat()},
                output="0.00",
            )
        )
        return {
            "iss_active": False,
            "situs_municipality": "EXTINCT_IBS_DESTINATION",
            "withholding_required": False,
            "iss_rate": "0.000000",
            "iss_brl": "0.00",
            "exempt_export": False,
        }, steps

    # 1. Service export test (LC 116 art. 2º, I & parágrafo único)
    is_export = bool(facts.get("is_export", False))
    result_abroad = bool(facts.get("result_verified_abroad", False))
    if is_export:
        exempt = result_abroad
        steps.append(
            ProofStep(
                rule_id="LC116_ART2_EXPORT_RESULTADO",
                citation=DEFAULT_REGISTRY.get("LC116_ART2_EXPORT_RESULTADO").citation,
                formula="Exempt iff is_export AND result_verified_abroad",
                inputs={"is_export": is_export, "result_verified_abroad": result_abroad},
                output=exempt,
            )
        )
        if exempt:
            return {
                "iss_active": True,
                "situs_municipality": "EXEMPT_EXPORT",
                "withholding_required": False,
                "iss_rate": "0.000000",
                "iss_brl": "0.00",
                "exempt_export": True,
            }, steps

    # 2. Situs determination (LC 116 art. 3º caput vs incisos I–XXV)
    if service.situs_rule == "provider":
        situs = str(facts["provider_municipality"])
        situs_rule_id = "LC116_ART3_SITUS_GENERAL"
    elif service.situs_rule == "execution":
        situs = str(facts["execution_municipality"])
        situs_rule_id = "LC116_ART3_SITUS_EXCEPTIONS"
    else:
        situs = str(facts["borrower_municipality"])
        situs_rule_id = "LC116_ART3_SITUS_EXCEPTIONS"

    steps.append(
        ProofStep(
            rule_id=situs_rule_id,
            citation=DEFAULT_REGISTRY.get(situs_rule_id).citation,
            formula=f"situs_rule={service.situs_rule} for item {item_code}",
            inputs={
                "service_item": item_code,
                "provider_municipality": facts["provider_municipality"],
                "execution_municipality": facts["execution_municipality"],
                "borrower_municipality": facts["borrower_municipality"],
            },
            output=situs,
        )
    )

    # 3. Mandatory withholding (LC 116 art. 6º § 2º)
    withholding = service.mandatory_withholding
    steps.append(
        ProofStep(
            rule_id="LC116_ART6_RETENCAO",
            citation=DEFAULT_REGISTRY.get("LC116_ART6_RETENCAO").citation,
            formula="mandatory_withholding for listed LC 116 art. 6 § 2 services",
            inputs={"service_item": item_code},
            output=withholding,
        )
    )

    # 4. Base municipal rate + Simples 5% default withholding penalty (LC 123 art. 21 § 4º, V)
    custom_rates = facts.get("custom_ctm_rates") or {}
    if situs in custom_rates:
        base_rate = Decimal(str(custom_rates[situs]))
    else:
        base_rate = CAPITAL_CTM_ISS_RATES[situs][item_code]

    provider_is_simples = bool(facts.get("provider_is_simples", False))
    if provider_is_simples and withholding:
        stated = bool(facts.get("simples_iss_rate_stated_on_nfse", True))
        if not stated:
            applied_rate = ISS_CEILING
            steps.append(
                ProofStep(
                    rule_id="LC123_ART21_SIMPLES_ISS_5PCT_PENALTY",
                    citation=DEFAULT_REGISTRY.get("LC123_ART21_SIMPLES_ISS_5PCT_PENALTY").citation,
                    formula="Simples provider omitted DAS ISS rate on NFS-e => withhold 5.00%",
                    inputs={"stated_on_nfse": False},
                    output=str(applied_rate),
                )
            )
        else:
            applied_rate = Decimal(str(facts["simples_effective_iss_rate"]))
    else:
        applied_rate = base_rate

    # 5. Enforce 2% floor / 5% ceiling (LC 116 art. 8º & art. 8º-A). Art. 8º-A § 1º excepts
    # subitems 7.02, 7.05 and 16.01 from the minimum burden, so a rate under 2% is kept for
    # them; the ceiling of art. 8º has no exception.
    below_floor = applied_rate < ISS_FLOOR
    if below_floor and service.floor_exception:
        steps.append(
            ProofStep(
                rule_id="LC116_ART8A_FLOOR_CEILING",
                citation=DEFAULT_REGISTRY.get("LC116_ART8A_FLOOR_CEILING").citation,
                formula=(
                    f"Rate under 2.00% kept: item {item_code} is excepted from the minimum "
                    "by art. 8º-A § 1º"
                ),
                inputs={"raw_rate": str(applied_rate), "service_item": item_code},
                output=str(applied_rate),
            )
        )
    elif below_floor or applied_rate > ISS_CEILING:
        clamped = min(max(applied_rate, ISS_FLOOR), ISS_CEILING)
        steps.append(
            ProofStep(
                rule_id="LC116_ART8A_FLOOR_CEILING",
                citation=DEFAULT_REGISTRY.get("LC116_ART8A_FLOOR_CEILING").citation,
                formula="Clamp effective ISS rate to statutory [2.00%, 5.00%] bounds",
                inputs={"raw_rate": str(applied_rate)},
                output=str(clamped),
            )
        )
        applied_rate = clamped

    # 6. 2029–2032 EC 132 ADCT art. 128 step-down, from the calendar every family shares
    step_factor = legacy_icms_iss_factor(as_of)
    if step_factor != Decimal("1.00"):
        applied_rate = q_rate(applied_rate * step_factor)
        steps.append(
            ProofStep(
                rule_id="EC132_ADCT128_STEPDOWN_2029_2032",
                citation=DEFAULT_REGISTRY.get("EC132_ADCT128_STEPDOWN_2029_2032").citation,
                formula=f"ISS stepped down to {step_factor} of statutory rate in {as_of.year}",
                inputs={"year": as_of.year, "factor": str(step_factor)},
                output=str(applied_rate),
            )
        )

    iss_brl = q_brl(value * applied_rate)
    return {
        "iss_active": True,
        "situs_municipality": situs,
        "withholding_required": withholding,
        "iss_rate": str(q_rate(applied_rate)),
        "iss_brl": str(iss_brl),
        "exempt_export": False,
    }, steps
