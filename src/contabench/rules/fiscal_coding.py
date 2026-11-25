"""Fiscal coding engine (T2a Legacy, T2b Reform CST-IBS/CBS + cClassTrib, T2c Dual) and T5 NFS-e auditor."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from contabench.rules.iss import evaluate_iss
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.tables import ISS_SERVICE_CATALOG, NCM_CLIFF_TABLE, interstate_icms_rate
from contabench.schema import ProofStep, q_brl


def evaluate_fiscal_coding(
    facts: dict[str, Any],
    as_of: date,
) -> tuple[dict[str, Any], list[ProofStep]]:
    """Evaluate T2a (legacy CFOP/CST/CSOSN), T2b (CST-IBS/CBS + cClassTrib), and T2c (dual)."""
    steps: list[ProofStep] = []
    issuer_regime = str(facts["issuer_regime"])  # "simples" | "lucro_presumido" | "lucro_real"
    origin_uf = str(facts["origin_uf"])
    dest_uf = str(facts["dest_uf"])
    is_export = bool(facts.get("is_export", False))
    imported_over_40 = bool(facts.get("imported_over_40pct", False))
    recipient_contribuinte = bool(facts.get("recipient_contribuinte", True))
    st_role = str(facts.get("st_role", "none"))  # "none" | "substituto" | "substituido"
    ncm = str(facts["ncm"])
    profile = NCM_CLIFF_TABLE[ncm]
    value = Decimal(str(facts["transaction_value_brl"]))

    interstate = (origin_uf != dest_uf) and not is_export
    prefix = "7" if is_export else ("6" if interstate else "5")

    # 1. CFOP selection
    if is_export:
        cfop = "7102"
    elif st_role == "substituto":
        cfop = f"{prefix}403"
    elif st_role == "substituido":
        cfop = "5405" if not interstate else "6404"
    elif interstate and not recipient_contribuinte:
        cfop = "6108"
        steps.append(
            ProofStep(
                rule_id="EC87_2015_DIFAL",
                citation=DEFAULT_REGISTRY.get("EC87_2015_DIFAL").citation,
                formula="Interstate sale to non-contribuinte => CFOP 6108 + DIFAL",
                inputs={
                    "origin_uf": origin_uf,
                    "dest_uf": dest_uf,
                    "recipient_contribuinte": False,
                },
                output="6108",
            )
        )
    else:
        cfop = f"{prefix}102"

    # 2. ICMS CST vs CSOSN. Origin digit (Convênio s/nº 1970, Tabela A): 0 domestic; 3 domestic
    # with import content above 40% and up to 70%, which is what `imported_over_40pct` states.
    origin_digit = "3" if imported_over_40 else "0"
    if issuer_regime == "simples":
        if is_export:
            cst_icms_or_csosn = "300"
        elif st_role == "substituto":
            cst_icms_or_csosn = "201" if recipient_contribuinte else "202"
        elif st_role == "substituido":
            cst_icms_or_csosn = "500"
        else:
            cst_icms_or_csosn = "101" if recipient_contribuinte else "102"
    else:
        if is_export:
            cst_icms_or_csosn = f"{origin_digit}41"
        elif st_role == "substituto":
            cst_icms_or_csosn = f"{origin_digit}10"
        elif st_role == "substituido":
            cst_icms_or_csosn = f"{origin_digit}60"
        else:
            cst_icms_or_csosn = f"{origin_digit}00"

    # 3. Interstate ICMS rate check (Res. Senado 13/2012 4% rule)
    icms_rate = (
        Decimal("0.00")
        if is_export or as_of >= date(2033, 1, 1)
        else interstate_icms_rate(origin_uf, dest_uf, imported_over_40)
    )
    if interstate and imported_over_40 and as_of < date(2033, 1, 1):
        steps.append(
            ProofStep(
                rule_id="SENADO_RES13_2012_4PCT",
                citation=DEFAULT_REGISTRY.get("SENADO_RES13_2012_4PCT").citation,
                formula="Interstate imported goods (>40% foreign content) => 4% ICMS",
                inputs={"origin_uf": origin_uf, "dest_uf": dest_uf, "imported_over_40pct": True},
                output="0.04",
            )
        )

    # 4. PIS/COFINS CST (extinct from 2027)
    if as_of >= date(2027, 1, 1):
        cst_pis_cofins = "NA_EXTINCT"
    elif is_export:
        cst_pis_cofins = "08"
    elif profile.pis_cofins_regime == "monofasico":
        cst_pis_cofins = "04"
    elif profile.pis_cofins_regime == "aliquota_zero":
        cst_pis_cofins = "06"
    else:
        cst_pis_cofins = "01"

    # 5. Reform NT 2025.002 CST-IBS/CBS & cClassTrib (active from 2026)
    if as_of >= date(2026, 1, 1):
        if is_export:
            cst_ibs_cbs = "410"
            c_class_trib = "410004"
        else:
            cst_ibs_cbs = profile.cst_ibs_cbs
            c_class_trib = profile.c_class_trib
        steps.append(
            ProofStep(
                rule_id="NT2025_002_CST_CCLASSTRIB",
                citation=DEFAULT_REGISTRY.get("NT2025_002_CST_CCLASSTRIB").citation,
                formula="Map NCM/operation to 3-digit CST-IBS/CBS and 6-digit cClassTrib",
                inputs={"ncm": ncm, "is_export": is_export, "as_of": as_of.isoformat()},
                output={"cst_ibs_cbs": cst_ibs_cbs, "c_class_trib": c_class_trib},
            )
        )
    else:
        cst_ibs_cbs = "NA_PRE_2026"
        c_class_trib = "NA_PRE_2026"

    # Priced fiscal stake (tax exposure if misclassified)
    difal_required = interstate and (not recipient_contribuinte) and (as_of < date(2033, 1, 1))
    est_tax = q_brl(value * icms_rate)

    return {
        "cfop": cfop,
        "cst_icms_or_csosn": cst_icms_or_csosn,
        "cst_pis_cofins": cst_pis_cofins,
        "icms_rate": str(icms_rate),
        "difal_required": difal_required,
        "cst_ibs_cbs": cst_ibs_cbs,
        "c_class_trib": c_class_trib,
        "reference_tax_brl": str(est_tax),
    }, steps


def audit_nfse_document(
    doc: dict[str, Any],
    as_of: date,
) -> tuple[dict[str, Any], list[ProofStep]]:
    """Semantic fiscal-consistency auditor for T5 (schema-valid, fiscally illegal NFS-e XMLs)."""
    steps: list[ProofStep] = []
    defects: list[str] = []
    exposure_brl = Decimal("0.00")

    service_item = str(doc["service_item"])
    service = ISS_SERVICE_CATALOG[service_item]
    val = Decimal(str(doc["vServ"]))
    declared_situs = str(doc["cLocIncid"])
    declared_ret = bool(doc["tpRetISSQN"])
    declared_aliq = Decimal(str(doc["pAliq"]))
    declared_viss = Decimal(str(doc["vISS"]))

    gold_iss, iss_steps = evaluate_iss(
        {
            "service_item": service_item,
            "provider_municipality": doc["cLocPrestador"],
            "execution_municipality": doc["cLocExecucao"],
            "borrower_municipality": doc["cLocTomador"],
            "service_value_brl": val,
            "is_export": bool(doc.get("is_export", False)),
            "result_verified_abroad": bool(doc.get("result_verified_abroad", False)),
            "provider_is_simples": bool(doc.get("provider_is_simples", False)),
            "simples_iss_rate_stated_on_nfse": bool(doc.get("simples_rate_stated", True)),
            "simples_effective_iss_rate": doc.get("simples_effective_iss_rate"),
        },
        as_of=as_of,
    )
    steps.extend(iss_steps)

    # Check 1: Situs mismatch (LC 116 art. 3º)
    if gold_iss["iss_active"] and declared_situs != gold_iss["situs_municipality"]:
        defects.append("WRONG_SITUS_LC116_ART3")
        exposure_brl += Decimal(gold_iss["iss_brl"])

    # Check 2: Withholding mismatch (LC 116 art. 6º § 2º)
    if gold_iss["iss_active"] and declared_ret != gold_iss["withholding_required"]:
        defects.append("WRONG_WITHHOLDING_LC116_ART6")
        exposure_brl += Decimal(gold_iss["iss_brl"])

    # Check 3: Illegal ISS rate (<2% floor, >5% ceiling, or Simples 5% default omission)
    gold_rate = Decimal(gold_iss["iss_rate"])
    if gold_iss["iss_active"] and (
        declared_aliq != gold_rate or declared_viss != Decimal(gold_iss["iss_brl"])
    ):
        if declared_aliq < Decimal("0.02") and not service.floor_exception and as_of.year < 2029:
            defects.append("ISS_BELOW_2PCT_FLOOR")
        elif declared_aliq > Decimal("0.05"):
            defects.append("ISS_ABOVE_5PCT_CEILING")
        else:
            defects.append("WRONG_ISS_RATE_OR_AMOUNT")
        exposure_brl += abs(Decimal(gold_iss["iss_brl"]) - declared_viss)

    # Check 4: Post-2026 IBS/CBS Grupo UB rules (Ato Conjunto RFB/CGIBS 7/2026 & LC 214 art. 12 § 2º)
    if as_of >= date(2027, 1, 1):
        grupo_ub = doc.get("grupo_ub")
        is_platform = bool(doc.get("is_digital_platform", False))
        mandatory_ub = (not is_platform) or (as_of >= date(2027, 3, 1))
        if mandatory_ub and not grupo_ub:
            defects.append("MISSING_GRUPO_UB_IBS_CBS")
            exposure_brl += q_brl(val * Decimal("0.088"))
            steps.append(
                ProofStep(
                    rule_id="ATO_CONJUNTO_7_2026_NFSE_FIELDS",
                    citation=DEFAULT_REGISTRY.get("ATO_CONJUNTO_7_2026_NFSE_FIELDS").citation,
                    formula="Grupo UB mandatory from 2027-01-01 (2027-03-01 for platforms)",
                    inputs={"as_of": as_of.isoformat(), "is_platform": is_platform},
                    output="MISSING_GRUPO_UB_IBS_CBS",
                )
            )
        elif grupo_ub:
            vbc_ub = Decimal(str(grupo_ub["vBC"]))
            # LC 214 art. 12 § 2º: ISS must NOT be left inside IBS/CBS base!
            expected_vbc = q_brl(val - Decimal(gold_iss["iss_brl"]))
            if abs(vbc_ub - expected_vbc) > Decimal("0.01"):
                defects.append("ISS_INCLUDED_IN_IBS_CBS_BASE")
                exposure_brl += q_brl(abs(vbc_ub - expected_vbc) * Decimal("0.20"))
                steps.append(
                    ProofStep(
                        rule_id="LC214_ART12_POR_FORA",
                        citation=DEFAULT_REGISTRY.get("LC214_ART12_POR_FORA").citation,
                        formula="IBS/CBS vBC must exclude highlighted ISS",
                        inputs={"declared_vBC": str(vbc_ub), "expected_vBC": str(expected_vbc)},
                        output="ISS_INCLUDED_IN_IBS_CBS_BASE",
                    )
                )
            expected_cst = "200" if service.lc214_reduction_pct > 0 else "000"
            if str(grupo_ub.get("CST")) != expected_cst:
                defects.append("WRONG_CST_IBS_CBS")
                exposure_brl += q_brl(expected_vbc * Decimal("0.10"))

    defects = sorted(set(defects))
    return {
        "is_valid": len(defects) == 0,
        "defect_codes": defects,
        "tax_exposure_brl": str(q_brl(exposure_brl)),
    }, steps
