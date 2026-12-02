"""Fiscal coding engine (T2a Legacy, T2b Reform CST-IBS/CBS + cClassTrib, T2c Dual) and T5 NFS-e auditor."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

# One calendar for every family that prices ICMS or ISS (T2 here, T4 in `iss`, T6/T7 in
# `transition`); DECISIONS D035 and D040.
from contabench.rules.ec132_calendar import legacy_icms_iss_factor
from contabench.rules.iss import evaluate_iss
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.tables import ISS_SERVICE_CATALOG, NCM_CLIFF_TABLE, interstate_icms_rate
from contabench.schema import ProofStep, q_brl, q_rate

# NCMs of `NCM_CLIFF_TABLE` inside Lei 13.097/2015 art. 14 (III: 22.02; IV: 22.03). They keep
# `pis_cofins_regime == "monofasico"` in the table, which T1, T6 and T7 read as a zero rate on
# resale; that holds for a retailer only (ISSUES 7, question Q3).
LEI13097_COLD_BEVERAGE_NCMS = frozenset({"22021000", "22030000"})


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

    # ADCT art. 129 (EC 132/2023): ICMS is extinct from 2033. One predicate decides the rate, the
    # DIFAL flag and every ICMS-only citation, so a proof cannot cite a rule the output denies
    # (DECISIONS D045).
    step_factor = legacy_icms_iss_factor(as_of)
    icms_in_force = step_factor > Decimal("0.00")
    difal_required = interstate and (not recipient_contribuinte) and icms_in_force

    # 1. CFOP selection
    # CFOP table (Convênio s/nº 1970, Anexo), note to 6.108: "Quaisquer operações de venda
    # destinadas a não contribuintes deverão ser classificadas neste código", so it comes first.
    if is_export:
        cfop = "7102"
    elif interstate and not recipient_contribuinte:
        cfop = "6108"
        # The CFOP comes from the table's own note and has no date in it. The DIFAL is ICMS
        # (LC 87 art. 4 § 2º), so its step is written only while `difal_required` is true.
        if difal_required:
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
    elif st_role == "substituto":
        cfop = f"{prefix}403"
    elif st_role == "substituido":
        cfop = "5405" if not interstate else "6404"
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
        if is_export or not icms_in_force
        else interstate_icms_rate(origin_uf, dest_uf, imported_over_40)
    )
    if interstate and imported_over_40 and icms_in_force:
        steps.append(
            ProofStep(
                rule_id="SENADO_RES13_2012_4PCT",
                citation=DEFAULT_REGISTRY.get("SENADO_RES13_2012_4PCT").citation,
                formula="Interstate imported goods (>40% foreign content) => 4% ICMS",
                inputs={"origin_uf": origin_uf, "dest_uf": dest_uf, "imported_over_40pct": True},
                output="0.04",
            )
        )

    # 3b. ADCT art. 128 (EC 132/2023): from 2029 to 2032 the ICMS rate is 9/10, 8/10, 7/10 and
    # 6/10 of the rate fixed in the legislation. Applied to the internal rate and to the
    # interstate rates alike (DECISIONS D040), as T6/T7 apply it to the rate they are given.
    if icms_rate > 0 and Decimal("0.00") < step_factor < Decimal("1.00"):
        statutory_rate = icms_rate
        icms_rate = q_rate(statutory_rate * step_factor)
        steps.append(
            ProofStep(
                rule_id="EC132_ADCT128_STEPDOWN_2029_2032",
                citation=DEFAULT_REGISTRY.get("EC132_ADCT128_STEPDOWN_2029_2032").citation,
                formula=f"statutory ICMS rate * {step_factor}",
                inputs={"base_rate": str(statutory_rate), "year": as_of.year},
                output=str(icms_rate),
            )
        )

    # 3c. ADCT art. 129: from 2033 the zero rate and the absent DIFAL have a rule to cite.
    if not icms_in_force:
        steps.append(
            ProofStep(
                rule_id="EC132_2033_FULL_DUAL_VAT",
                citation=DEFAULT_REGISTRY.get("EC132_2033_FULL_DUAL_VAT").citation,
                formula="ICMS extinct from 2033 => icms_rate 0.00, no DIFAL",
                inputs={"year": as_of.year},
                output={"icms_rate": str(icms_rate), "difal_required": difal_required},
            )
        )

    # 4. PIS/COFINS CST (extinct from 2027). Every branch is audited against the documents RFB
    # publishes today in data/manifests/cst_pis_cofins_audit.json (DECISIONS D054).
    cold_beverage = ncm in LEI13097_COLD_BEVERAGE_NCMS
    if as_of >= date(2027, 1, 1):
        cst_pis_cofins = "NA_EXTINCT"
    elif is_export:
        cst_pis_cofins = "08"
    elif cold_beverage and issuer_regime != "simples":
        # Lei 13.097/2015 arts. 14, 25 and 28 ended the single-phase regime for cold beverages on
        # 2015-05-01: a retailer (art. 17) sells at zero rate, any other reseller at the ad valorem
        # rates of art. 25, which EFD-Contribuições records as 06 and 02 (Nota Técnica 005/2015).
        is_retailer = bool(facts.get("issuer_is_retailer", False))
        cst_pis_cofins = "06" if is_retailer else "02"
        steps.append(
            ProofStep(
                rule_id="LEI13097_BEBIDAS_FRIAS_PIS_COFINS",
                citation=DEFAULT_REGISTRY.get("LEI13097_BEBIDAS_FRIAS_PIS_COFINS").citation,
                formula="Cold beverage resale: retailer (art. 17) => 06, otherwise => 02",
                inputs={"ncm": ncm, "issuer_is_retailer": is_retailer},
                output=cst_pis_cofins,
            )
        )
    elif profile.pis_cofins_regime == "monofasico":
        # A Simples issuer reselling a cold beverage also lands here: RFB's Q&A item 102 still
        # lists "bebidas frias" under 04, against Lei 13.097/2015 arts. 25 § 2º and 28 § 2º. No
        # official source gives the code, so the gold is unchanged and the case is question Q2
        # of docs/CST_PIS_COFINS_REVIEW.md.
        cst_pis_cofins = "04"
    elif profile.pis_cofins_regime == "substituicao_tributaria":
        # Resale of cigarettes: Guia Prático EFD-Contribuições, "informar o valor 05".
        cst_pis_cofins = "05"
    elif issuer_regime == "simples":
        # RFB, Perguntas e Respostas EFD-Contribuições, item 102: "Vendas tributadas no regime do
        # Simples Nacional (Recolhimento único): CST 49". A federal zero rate does not reach the
        # DAS (LC 123 art. 24 § 1º), so a zero-rate NCM is 49 as well; that step is our reading.
        cst_pis_cofins = "49"
    elif profile.pis_cofins_regime == "aliquota_zero":
        cst_pis_cofins = "06"
    else:
        cst_pis_cofins = "01"
    if as_of < date(2027, 1, 1):
        steps.append(
            ProofStep(
                rule_id="RFB_EFD_CONTRIB_CST_PIS_COFINS",
                citation=DEFAULT_REGISTRY.get("RFB_EFD_CONTRIB_CST_PIS_COFINS").citation,
                formula="CST-PIS/COFINS of the resale, from Tabela 4.3.3 and RFB's guidance",
                inputs={
                    "ncm": ncm,
                    "issuer_regime": issuer_regime,
                    "is_export": is_export,
                    "pis_cofins_regime": profile.pis_cofins_regime,
                },
                output=cst_pis_cofins,
            )
        )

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


NFSE_LATE_SUBITEMS = frozenset({"1.03", "1.05", "1.09", "16.01"})


def nfse_ibs_cbs_mandatory_from(service_item: str, is_platform: bool, is_simples: bool) -> date:
    """First date the NFS-e must carry IBS/CBS for an LC 116 list service.

    Ato Conjunto RFB/CGIBS 4/2026 art. 1º III: 2026-10-01 for list services (alínea d); 2027-03-01
    for digital platforms and subitems 1.03, 1.05, 1.09 and 16.01 (alíneas a–c, as amended by Ato
    Conjunto 7/2026). § 1º, as amended: Simples Nacional providers start on 2027-01-01 for alínea
    d and on 2027-03-01 for alíneas a–c.
    """
    if is_platform or service_item in NFSE_LATE_SUBITEMS:
        return date(2027, 3, 1)
    return date(2027, 1, 1) if is_simples else date(2026, 10, 1)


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

    # Check 4: IBS/CBS Grupo UB (Ato Conjunto RFB/CGIBS 4/2026 art. 1º III & § 1º, as amended by
    # Ato Conjunto 7/2026) and its base (LC 214 art. 12 § 2º). A group that is present is checked
    # from 2026 on; a missing group is a defect only from the date it became mandatory.
    if as_of >= date(2026, 1, 1):
        grupo_ub = doc.get("grupo_ub")
        is_platform = bool(doc.get("is_digital_platform", False))
        mandatory_from = nfse_ibs_cbs_mandatory_from(
            service_item, is_platform, bool(doc.get("provider_is_simples", False))
        )
        mandatory_ub = as_of >= mandatory_from
        if mandatory_ub and not grupo_ub:
            defects.append("MISSING_GRUPO_UB_IBS_CBS")
            exposure_brl += q_brl(val * Decimal("0.088"))
            steps.append(
                ProofStep(
                    rule_id="ATO_CONJUNTO_7_2026_NFSE_FIELDS",
                    citation=DEFAULT_REGISTRY.get("ATO_CONJUNTO_7_2026_NFSE_FIELDS").citation,
                    formula="Grupo UB mandatory from the date set for the service and provider",
                    inputs={
                        "as_of": as_of.isoformat(),
                        "is_platform": is_platform,
                        "mandatory_from": mandatory_from.isoformat(),
                    },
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
