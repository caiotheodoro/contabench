"""Deterministic seeded generators for T1–T7 and Anchor A (canonical + isomorphic perturbed)."""

from __future__ import annotations

import hashlib
import json
import random
from datetime import date
from decimal import Decimal
from typing import Literal

from contabench.rules.fiscal_coding import audit_nfse_document, evaluate_fiscal_coding
from contabench.rules.iss import evaluate_iss
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.simples import evaluate_simples
from contabench.rules.tables import (
    CAPITAL_CTM_ISS_RATES,
    ISS_SERVICE_CATALOG,
    MUNICIPALITY_NAMES,
    NCM_CLIFF_TABLE,
)
from contabench.rules.transition import evaluate_transition
from contabench.schema import (
    COUNTERFACTUAL_SENATE_HIGH,
    COUNTERFACTUAL_SENATE_LOW,
    OFFICIAL_BASELINE_SCHEDULE,
    ProofStep,
    RateSchedule,
    TaskInstance,
    TemporalTrajectory,
    generate_synthetic_cnpj,
    q_brl,
)

TRAJECTORY_DATES = [
    date(2025, 6, 15),
    date(2026, 6, 15),
    date(2027, 6, 15),
    date(2030, 6, 15),
    date(2033, 6, 15),
]

SPLIT_SEEDS: dict[str, int] = {"dev": 42, "val_cal": 137, "test_frozen": 999}

SYNTH_COMPANY_PREFIXES = {
    "dev": ["Alfa", "Beta", "Gama", "Delta", "Vetor", "Prisma", "Norte", "Litoral"],
    "val_cal": ["Cobalto", "Niquel", "Quartzo", "Basalto", "Topazio", "Safira", "Ouro", "Prata"],
    "test_frozen": [
        "Horizonte",
        "Planalto",
        "Cerrado",
        "Araucaria",
        "Pampa",
        "Sertao",
        "Mantiqueira",
        "Atlantica",
    ],
}

SYNTH_ENTITY_SUFFIXES = {
    "dev": ["Comercio Ltda", "Servicos S.A.", "Industria EPP", "Tecnologia ME"],
    "val_cal": ["Distribuicao Ltda", "Consultoria S.A.", "Logistica EPP", "Sistemas ME"],
    "test_frozen": ["Solucoes Ltda", "Engenharia S.A.", "Suprimentos EPP", "Digital ME"],
}

SPLIT_NARRATIVE_FRAMING = {
    "dev": {
        "context": "Auditoria interna de fechamento mensal (amostra de desenvolvimento)",
        "channel": [
            "atacado regional",
            "varejo fisico",
            "fornecimento industrial",
            "contrato anual",
        ],
        "doc_ref": "NF-DEV",
        "ask": "Determine a classificação, base legal e valor tributário exato em reais.",
    },
    "val_cal": {
        "context": "Revisão tributária de calibração pré-entrega fiscal",
        "channel": [
            "e-commerce direto",
            "distribuição interestadual",
            "prestação sob demanda",
            "contrato trimestral",
        ],
        "doc_ref": "DOC-CAL",
        "ask": "Calcule os tributos incidentes e cite os dispositivos normativos aplicáveis.",
    },
    "test_frozen": {
        "context": "Parecer fiscal vinculante para escrituração definitiva em malha",
        "channel": [
            "licitação pública",
            "fornecimento corporativo B2B",
            "consignação mercantil",
            "escopo fechado",
        ],
        "doc_ref": "EXP-TST",
        "ask": "Apure o montante exato em BRL e aponte as regras legais vigentes na data.",
    },
}

UFS = ["SP", "RJ", "MG", "PR", "RS", "BA", "PE", "CE", "GO", "AM"]
MUNICIPALITIES = list(CAPITAL_CTM_ISS_RATES.keys())
SCHEDULES: list[RateSchedule] = [
    OFFICIAL_BASELINE_SCHEDULE,
    COUNTERFACTUAL_SENATE_HIGH,
    COUNTERFACTUAL_SENATE_LOW,
]


def _signature(family: str, as_of: date, facts: dict) -> str:
    payload = json.dumps(
        {"family": family, "as_of": as_of.isoformat(), "facts": facts},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _statutes_for_proof(proof_dag: list[ProofStep]) -> list[str]:
    seen: set[str] = set()
    ctx: list[str] = []
    for step in proof_dag:
        if step.rule_id not in seen:
            seen.add(step.rule_id)
            meta = DEFAULT_REGISTRY.get(step.rule_id)
            ctx.append(f"[{meta.rule_id}] ({meta.citation}): {meta.summary}")
    return ctx


def _company_name(rng: random.Random, split: str, idx: int) -> str:
    pref = rng.choice(SYNTH_COMPANY_PREFIXES[split])
    suf = rng.choice(SYNTH_ENTITY_SUFFIXES[split])
    return f"{pref} {idx:04d} {suf}"


def _sample_value(rng: random.Random) -> Decimal:
    """Stratified transaction base across micro / SME / mid-market BRL stakes."""
    tier = rng.choice([500, 5_000, 50_000, 250_000])
    factor = Decimal(str(round(rng.uniform(0.65, 1.85), 2)))
    return q_brl(Decimal(tier) * factor)


def generate_t1_ncm(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n: int,
) -> list[TaskInstance]:
    """Generate T1 NCM classification & multi-tax fiscal cliff items."""
    ncms = list(NCM_CLIFF_TABLE.keys())
    dates = [date(2025, 6, 15), date(2027, 6, 15), date(2033, 6, 15)]
    items: list[TaskInstance] = []
    for i in range(n):
        ncm = ncms[i % len(ncms)]
        prof = NCM_CLIFF_TABLE[ncm]
        as_of = rng.choice(dates)
        schedule = rng.choice(SCHEDULES)
        val = _sample_value(rng)
        company = _company_name(rng, split, i)
        # Compute multi-tax cliff reference BRL tax on this NCM as_of date
        pc_rate = Decimal("0.0925") if prof.pis_cofins_regime == "normal" else Decimal("0.00")
        if as_of.year <= 2025:
            eff_tax = q_brl(val * (prof.ipi_rate + pc_rate))
        elif as_of.year <= 2028:
            cbs = schedule.cbs_reference_rate * (Decimal("1") - prof.lc214_reduction_pct)
            is_r = schedule.selective_tax_rates.get(prof.selective_tax_category, Decimal("0"))
            eff_tax = q_brl(val * (cbs + is_r))
        else:
            vat = (schedule.cbs_reference_rate + schedule.ibs_total_reference_rate) * (
                Decimal("1") - prof.lc214_reduction_pct
            )
            is_r = schedule.selective_tax_rates.get(prof.selective_tax_category, Decimal("0"))
            eff_tax = q_brl(val * (vat + is_r))

        facts = {
            "entity": company,
            "cnpj": generate_synthetic_cnpj(10_000 + SPLIT_SEEDS[split] * 100 + i),
            "product_description": prof.description,
            "lot_code": f"{split.upper()}-NCM-{i:04d}",
            "transaction_value_brl": str(val),
        }
        proof = [
            ProofStep(
                rule_id="NCM_RGI_SH",
                citation=DEFAULT_REGISTRY.get("NCM_RGI_SH").citation,
                formula=f"Apply {prof.rgi_rule} -> NCM {ncm}",
                inputs={"description": prof.description},
                output=ncm,
            ),
            ProofStep(
                rule_id="LC214_REDUCED_RATES_ANNEXES",
                citation=DEFAULT_REGISTRY.get("LC214_REDUCED_RATES_ANNEXES").citation,
                formula=f"LC 214 annex: {prof.lc214_annex}; reduction={prof.lc214_reduction_pct}",
                inputs={"ncm": ncm, "as_of": as_of.isoformat()},
                output=str(eff_tax),
            ),
        ]
        frame = SPLIT_NARRATIVE_FRAMING[split]
        chan = rng.choice(frame["channel"])
        prompt = (
            f"{frame['context']} ({frame['doc_ref']}-{i:04d}) | {as_of.isoformat()} | {company} "
            f"via {chan}. Mercadoria faturada por R$ {val} (lote {facts['lot_code']}): "
            f'"{prof.description}". Referência {schedule.schedule_id} '
            f"(CBS={schedule.cbs_reference_rate}, IBS={schedule.ibs_total_reference_rate}). "
            f"{frame['ask']}"
        )
        items.append(
            TaskInstance(
                task_id=f"{split}_T1_{i:04d}",
                family="T1_ncm_rgi",
                subtask="ncm_multi_tax_cliff",
                split=split,
                as_of=as_of,
                cluster_id=f"ncm_ch_{prof.chapter}",
                difficulty="long_tail" if prof.rgi_rule != "RGI 1" else "interior",
                transaction_value_brl=val,
                facts=facts,
                rate_schedule=schedule,
                prompt_pt=prompt,
                statute_context=_statutes_for_proof(proof),
                ground_truth={
                    "ncm_8": ncm,
                    "chapter": prof.chapter,
                    "rgi_applied": prof.rgi_rule,
                    "ipi_rate": str(prof.ipi_rate),
                    "pis_cofins_regime": prof.pis_cofins_regime,
                    "cest_st": prof.cest_st,
                    "lc214_reduction_pct": str(prof.lc214_reduction_pct),
                    "selective_tax_category": prof.selective_tax_category,
                    "cst_ibs_cbs": prof.cst_ibs_cbs,
                    "c_class_trib": prof.c_class_trib,
                    "primary_tax_brl": str(eff_tax),
                },
                proof_dag=proof,
                signature_sha256=_signature("T1_ncm_rgi", as_of, facts),
            )
        )
    return items


def generate_t2_fiscal_coding(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n: int,
) -> list[TaskInstance]:
    """Generate T2a (legacy), T2b (reform CST-IBS/CBS + cClassTrib), and T2c (dual) items."""
    ncms = list(NCM_CLIFF_TABLE.keys())
    regimes = ["simples", "lucro_presumido", "lucro_real"]
    st_roles = ["none", "none", "substituto", "substituido"]
    items: list[TaskInstance] = []
    for i in range(n):
        mode = i % 3
        as_of = [date(2025, 6, 15), date(2027, 6, 15), date(2030, 6, 15)][mode]
        subtask = ["T2a_legacy", "T2b_reform", "T2c_dual"][mode]
        origin_uf = rng.choice(UFS)
        dest_uf = rng.choice(UFS)
        ncm = rng.choice(ncms)
        val = _sample_value(rng)
        facts = {
            "entity": _company_name(rng, split, i),
            "cnpj": generate_synthetic_cnpj(20_000 + SPLIT_SEEDS[split] * 100 + i),
            "issuer_regime": rng.choice(regimes),
            "origin_uf": origin_uf,
            "dest_uf": dest_uf,
            "is_export": rng.random() < 0.12,
            "imported_over_40pct": rng.random() < 0.25,
            "recipient_contribuinte": rng.random() < 0.70,
            "st_role": rng.choice(st_roles),
            "ncm": ncm,
            "transaction_value_brl": str(val),
        }
        gt, proof = evaluate_fiscal_coding(facts, as_of=as_of)
        gt["primary_tax_brl"] = gt["reference_tax_brl"]
        frame = SPLIT_NARRATIVE_FRAMING[split]
        chan = rng.choice(frame["channel"])
        prompt = (
            f"{frame['context']} ({frame['doc_ref']}-T2-{i:04d}) | {as_of.isoformat()} | "
            f"{subtask} por {facts['entity']} ({facts['issuer_regime']}, canal={chan}) "
            f"{origin_uf}->{dest_uf}, export={facts['is_export']}, imp40={facts['imported_over_40pct']}, "
            f"contrib={facts['recipient_contribuinte']}, ST={facts['st_role']}, NCM={ncm}, "
            f"valor=R$ {val}. {frame['ask']}"
        )
        items.append(
            TaskInstance(
                task_id=f"{split}_T2_{i:04d}",
                family="T2_fiscal_coding",
                subtask=subtask,
                split=split,
                as_of=as_of,
                cluster_id=f"coding_{facts['issuer_regime']}_{ncm[:2]}",
                difficulty="boundary_cliff"
                if (facts["imported_over_40pct"] or not facts["recipient_contribuinte"])
                else "interior",
                transaction_value_brl=val,
                facts=facts,
                prompt_pt=prompt,
                statute_context=_statutes_for_proof(proof),
                ground_truth=gt,
                proof_dag=proof,
                signature_sha256=_signature("T2_fiscal_coding", as_of, facts),
            )
        )
    return items


def generate_t3_simples(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n: int,
) -> list[TaskInstance]:
    """Generate T3 Simples Nacional items (Fator R cliff, sublimite 3.6M, segregation, T3-Opt Híbrido)."""
    items: list[TaskInstance] = []
    for i in range(n):
        pattern = i % 5
        schedule = rng.choice(SCHEDULES)
        company = _company_name(rng, split, i)
        rpa_total = q_brl(Decimal(rng.randint(15_000, 220_000)))
        if pattern == 0:
            # Fator R boundary cliff (±2% around 28.00%)
            as_of = date(2025, 6, 15)
            rbt12 = q_brl(Decimal(rng.randint(240_000, 1_500_000)))
            fator = Decimal("0.278") if (i % 2 == 0) else Decimal("0.282")
            fs12 = q_brl(rbt12 * fator)
            facts = {
                "entity": company,
                "cnpj": generate_synthetic_cnpj(30_000 + SPLIT_SEEDS[split] * 100 + i),
                "base_annex": "V",
                "subject_to_fator_r": True,
                "rbt12_brl": str(rbt12),
                "months_active": 12,
                "fs12_brl": str(fs12),
                "rpa_total_brl": str(rpa_total),
            }
            subtask, diff = "fator_r_cliff", "boundary_cliff"
        elif pattern == 1:
            # Sublimite R$ 3.6M boundary cliff
            as_of = date(2025, 6, 15)
            rbt12 = q_brl(Decimal(rng.choice([3_550_000, 3_650_000, 4_100_000])))
            facts = {
                "entity": company,
                "cnpj": generate_synthetic_cnpj(30_000 + SPLIT_SEEDS[split] * 100 + i),
                "base_annex": rng.choice(["I", "III"]),
                "subject_to_fator_r": False,
                "rbt12_brl": str(rbt12),
                "months_active": 12,
                "fs12_brl": "0.00",
                "rpa_total_brl": str(rpa_total),
            }
            subtask, diff = "sublimite_3600k", "boundary_cliff"
        elif pattern == 2:
            # First-year proportionalized RBT12 + Anexo IV outside-DAS CPP
            as_of = date(2025, 6, 15)
            months = rng.randint(1, 7)
            prior_sum = q_brl(Decimal(months - 1) * rpa_total * Decimal("0.92"))
            payroll = q_brl(rpa_total * Decimal("0.35"))
            facts = {
                "entity": company,
                "cnpj": generate_synthetic_cnpj(30_000 + SPLIT_SEEDS[split] * 100 + i),
                "base_annex": "IV",
                "subject_to_fator_r": False,
                "rbt12_brl": "0.00",
                "months_active": months,
                "prior_revenue_sum_brl": str(prior_sum),
                "monthly_payroll_brl": str(payroll),
                "rpa_total_brl": str(rpa_total),
            }
            subtask, diff = "first_year_anexo_iv", "interior"
        elif pattern == 3:
            # Segregação de receitas (ICMS-ST + monofásico + export)
            as_of = date(2025, 6, 15)
            rbt12 = q_brl(Decimal(rng.randint(400_000, 2_400_000)))
            st_part = q_brl(rpa_total * Decimal("0.25"))
            mono_part = q_brl(rpa_total * Decimal("0.15"))
            exp_part = q_brl(rpa_total * Decimal("0.10"))
            facts = {
                "entity": company,
                "cnpj": generate_synthetic_cnpj(30_000 + SPLIT_SEEDS[split] * 100 + i),
                "base_annex": "I",
                "subject_to_fator_r": False,
                "rbt12_brl": str(rbt12),
                "months_active": 12,
                "rpa_total_brl": str(rpa_total),
                "rpa_icms_st_brl": str(st_part),
                "rpa_monofasico_brl": str(mono_part),
                "rpa_export_brl": str(exp_part),
            }
            subtask, diff = "segregacao_receitas", "interior"
        else:
            # T3-Opt: Simples Puro vs Simples Híbrido (LC 214 art. 41 § 3º)
            as_of = rng.choice([date(2027, 6, 15), date(2033, 6, 15)])
            rbt12 = q_brl(Decimal(rng.randint(600_000, 2_800_000)))
            b2b = Decimal(str(round(rng.uniform(0.20, 0.95), 2)))
            inp = Decimal(str(round(rng.uniform(0.10, 0.65), 2)))
            facts = {
                "entity": company,
                "cnpj": generate_synthetic_cnpj(30_000 + SPLIT_SEEDS[split] * 100 + i),
                "base_annex": rng.choice(["I", "III"]),
                "subject_to_fator_r": False,
                "rbt12_brl": str(rbt12),
                "months_active": 12,
                "rpa_total_brl": str(rpa_total),
                "evaluate_hibrido": True,
                "b2b_share": str(b2b),
                "creditable_inputs_ratio": str(inp),
                "b2b_buyer_discount_without_credit": "1.0",
            }
            subtask, diff = "simples_hibrido_opt", "boundary_cliff"

        gt, proof = evaluate_simples(facts, as_of=as_of, rate_schedule=schedule)
        gt["primary_tax_brl"] = gt["total_tax_brl"]
        frame = SPLIT_NARRATIVE_FRAMING[split]
        chan = rng.choice(frame["channel"])
        prompt = (
            f"{frame['context']} ({frame['doc_ref']}-T3-{i:04d}) | {as_of.isoformat()} | "
            f"Simples ({subtask}) de {company} ({chan}), CNPJ {facts['cnpj']}, "
            f"Anexo base {facts['base_annex']}, RBT12={facts['rbt12_brl']}, RPA={facts['rpa_total_brl']}, "
            f"meses={facts['months_active']}, FS12={facts.get('fs12_brl', '0')}. {frame['ask']}"
        )
        items.append(
            TaskInstance(
                task_id=f"{split}_T3_{i:04d}",
                family="T3_simples_nacional",
                subtask=subtask,
                split=split,
                as_of=as_of,
                cluster_id=f"simples_{subtask}_{facts['base_annex']}",
                difficulty=diff,
                transaction_value_brl=rpa_total,
                facts=facts,
                rate_schedule=schedule if subtask == "simples_hibrido_opt" else None,
                prompt_pt=prompt,
                statute_context=_statutes_for_proof(proof),
                ground_truth=gt,
                proof_dag=proof,
                signature_sha256=_signature("T3_simples_nacional", as_of, facts),
            )
        )
    return items


def generate_t4_iss(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n: int,
) -> list[TaskInstance]:
    """Generate T4 ISS (LC 116/2003) items."""
    service_codes = list(ISS_SERVICE_CATALOG.keys())
    dates = [date(2025, 6, 15), date(2030, 6, 15), date(2033, 6, 15)]
    items: list[TaskInstance] = []
    for i in range(n):
        code = service_codes[i % len(service_codes)]
        as_of = rng.choice(dates)
        prov, exec_m, borr = rng.sample(MUNICIPALITIES, 3)
        val = _sample_value(rng)
        is_exp = rng.random() < 0.15
        res_abroad = rng.random() < 0.55 if is_exp else False
        is_simples = rng.random() < 0.30
        stated = rng.random() < 0.50
        facts = {
            "entity": _company_name(rng, split, i),
            "cnpj": generate_synthetic_cnpj(40_000 + SPLIT_SEEDS[split] * 100 + i),
            "service_item": code,
            "provider_municipality": prov,
            "execution_municipality": exec_m,
            "borrower_municipality": borr,
            "service_value_brl": str(val),
            "is_export": is_exp,
            "result_verified_abroad": res_abroad,
            "provider_is_simples": is_simples,
            "simples_iss_rate_stated_on_nfse": stated,
            "simples_effective_iss_rate": "0.0279" if is_simples else None,
        }
        gt, proof = evaluate_iss(facts, as_of=as_of)
        gt["primary_tax_brl"] = gt["iss_brl"]
        frame = SPLIT_NARRATIVE_FRAMING[split]
        chan = rng.choice(frame["channel"])
        prompt = (
            f"{frame['context']} ({frame['doc_ref']}-T4-{i:04d}) | {as_of.isoformat()} | "
            f"{facts['entity']} ({chan}), LC 116 {code} ({ISS_SERVICE_CATALOG[code].description}), "
            f"R$ {val}. Prestador {MUNICIPALITY_NAMES[prov]} ({prov}), execução {MUNICIPALITY_NAMES[exec_m]} ({exec_m}), "
            f"tomador {MUNICIPALITY_NAMES[borr]} ({borr}), export={is_exp}/{res_abroad}, "
            f"Simples={is_simples}/{stated}. {frame['ask']}"
        )
        items.append(
            TaskInstance(
                task_id=f"{split}_T4_{i:04d}",
                family="T4_iss_lc116",
                subtask="iss_situs_withholding",
                split=split,
                as_of=as_of,
                cluster_id=f"iss_{code}",
                difficulty="boundary_cliff"
                if (is_simples and not stated) or is_exp
                else "interior",
                transaction_value_brl=val,
                facts=facts,
                prompt_pt=prompt,
                statute_context=_statutes_for_proof(proof),
                ground_truth=gt,
                proof_dag=proof,
                signature_sha256=_signature("T4_iss_lc116", as_of, facts),
            )
        )
    return items


def generate_t5_nfse_audit(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n: int,
) -> list[TaskInstance]:
    """Generate T5 schema-valid, fiscally illegal (and clean) NFS-e audit items."""
    service_codes = list(ISS_SERVICE_CATALOG.keys())
    items: list[TaskInstance] = []
    for i in range(n):
        code = service_codes[i % len(service_codes)]
        as_of = rng.choice([date(2025, 6, 15), date(2027, 4, 15), date(2030, 6, 15)])
        prov, exec_m, borr = rng.sample(MUNICIPALITIES, 3)
        val = _sample_value(rng)
        gold_iss, _ = evaluate_iss(
            {
                "service_item": code,
                "provider_municipality": prov,
                "execution_municipality": exec_m,
                "borrower_municipality": borr,
                "service_value_brl": val,
            },
            as_of=as_of,
        )
        doc: dict = {
            "entity": _company_name(rng, split, i),
            "cnpj_prestador": generate_synthetic_cnpj(50_000 + SPLIT_SEEDS[split] * 100 + i),
            "service_item": code,
            "cTribNac": ISS_SERVICE_CATALOG[code].ctrib_nac,
            "cLocPrestador": prov,
            "cLocExecucao": exec_m,
            "cLocTomador": borr,
            "cLocIncid": gold_iss["situs_municipality"],
            "tpRetISSQN": gold_iss["withholding_required"],
            "vServ": str(val),
            "pAliq": gold_iss["iss_rate"],
            "vISS": gold_iss["iss_brl"],
            "is_digital_platform": False,
        }
        if as_of >= date(2027, 1, 1):
            svc = ISS_SERVICE_CATALOG[code]
            doc["grupo_ub"] = {
                "CST": "200" if svc.lc214_reduction_pct > 0 else "000",
                "vBC": str(q_brl(val - Decimal(gold_iss["iss_brl"]))),
            }

        # Inject a schema-valid fiscal defect in 60% of documents
        defect_mode = i % 5
        if defect_mode == 1:
            # Wrong situs
            doc["cLocIncid"] = borr if doc["cLocIncid"] != borr else prov
        elif defect_mode == 2:
            # Flip withholding
            doc["tpRetISSQN"] = not doc["tpRetISSQN"]
        elif defect_mode == 3 and as_of >= date(2027, 1, 1):
            # Include ISS illegally inside IBS/CBS base!
            doc["grupo_ub"]["vBC"] = str(val)
        elif defect_mode == 4 and as_of < date(2029, 1, 1):
            # Illegal 1.0% rate below 2% LC 116 art. 8-A floor
            doc["pAliq"] = "0.010000"
            doc["vISS"] = str(q_brl(val * Decimal("0.01")))

        gt, proof = audit_nfse_document(doc, as_of=as_of)
        gt["primary_tax_brl"] = gt["tax_exposure_brl"]
        frame = SPLIT_NARRATIVE_FRAMING[split]
        chan = rng.choice(frame["channel"])
        prompt = (
            f"{frame['context']} ({frame['doc_ref']}-T5-{i:04d}) | {as_of.isoformat()} | "
            f"NFS-e emitida por {doc['entity']} ({doc['cnpj_prestador']}, {chan}) "
            f"item {code} cTribNac={doc['cTribNac']} vServ={doc['vServ']} cLocIncid={doc['cLocIncid']} "
            f"ret={doc['tpRetISSQN']} pAliq={doc['pAliq']} vISS={doc['vISS']} "
            f"grupo_ub={doc.get('grupo_ub')}. {frame['ask']}"
        )
        items.append(
            TaskInstance(
                task_id=f"{split}_T5_{i:04d}",
                family="T5_nfse_audit",
                subtask="nfse_semantic_audit",
                split=split,
                as_of=as_of,
                cluster_id=f"nfse_{code}_{as_of.year}",
                difficulty="adversarial" if not gt["is_valid"] else "interior",
                transaction_value_brl=val,
                facts=doc,
                prompt_pt=prompt,
                statute_context=_statutes_for_proof(proof),
                ground_truth=gt,
                proof_dag=proof,
                signature_sha256=_signature("T5_nfse_audit", as_of, doc),
            )
        )
    return items


def generate_t6_transition(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n: int,
) -> list[TaskInstance]:
    """Generate T6 2026–2033 dual-regime transition calculus items."""
    dates = [
        date(2026, 6, 15),
        date(2027, 6, 15),
        date(2029, 6, 15),
        date(2030, 6, 15),
        date(2032, 6, 15),
        date(2033, 6, 15),
    ]
    items: list[TaskInstance] = []
    for i in range(n):
        as_of = dates[i % len(dates)]
        schedule = rng.choice(SCHEDULES)
        op_kind = rng.choice(["goods", "service"])
        v_net = _sample_value(rng)
        prior_tax = q_brl(v_net * Decimal("0.08")) if rng.random() < 0.65 else Decimal("0.00")
        facts = {
            "entity": _company_name(rng, split, i),
            "cnpj": generate_synthetic_cnpj(60_000 + SPLIT_SEEDS[split] * 100 + i),
            "operation_kind": op_kind,
            "net_price_ex_tax_brl": str(v_net),
            "regime": rng.choice(["lucro_real", "lucro_presumido"]),
            "legacy_icms_or_iss_rate": "0.18" if op_kind == "goods" else "0.05",
            "legacy_ipi_rate": "0.0975" if (op_kind == "goods" and rng.random() < 0.4) else "0.00",
            "is_zfm_protected_ipi": False,
            "is_export": False,
            "lc214_reduction_pct": rng.choice(["0.00", "0.30", "0.60", "1.00"]),
            "selective_tax_category": rng.choice(
                ["none", "none", "sugary_beverage", "alcoholic_beverage"]
            ),
            "accessory_obligations_met": rng.random() < 0.80,
            "prior_stage_tax_paid_brl": str(prior_tax),
            "prior_stage_extinguished": rng.random() < 0.75,
            "is_personal_consumption": rng.random() < 0.15,
            "supplier_is_simples_puro": rng.random() < 0.20,
            "simples_puro_embedded_credit_brl": str(q_brl(prior_tax * Decimal("0.30"))),
        }
        gt, proof = evaluate_transition(facts, as_of=as_of, rate_schedule=schedule)
        gt["primary_tax_brl"] = gt["net_cash_payable_brl"]
        frame = SPLIT_NARRATIVE_FRAMING[split]
        chan = rng.choice(frame["channel"])
        prompt = (
            f"{frame['context']} ({frame['doc_ref']}-T6-{i:04d}) | {as_of.isoformat()} | "
            f"{facts['entity']} ({chan}, {op_kind}, {facts['regime']}), preço líquido R$ {v_net}, "
            f"tabela {schedule.schedule_id} (CBS={schedule.cbs_reference_rate}, IBS={schedule.ibs_total_reference_rate}), "
            f"red={facts['lc214_reduction_pct']}, IS={facts['selective_tax_category']}, "
            f"obrig_acess={facts['accessory_obligations_met']}, cred_ant={prior_tax}/{facts['prior_stage_extinguished']}, "
            f"uso_pessoal={facts['is_personal_consumption']}, simples_puro={facts['supplier_is_simples_puro']}. "
            f"{frame['ask']}"
        )
        items.append(
            TaskInstance(
                task_id=f"{split}_T6_{i:04d}",
                family="T6_transition_calc",
                subtask=gt["regime_era"],
                split=split,
                as_of=as_of,
                cluster_id=f"trans_{op_kind}_{as_of.year}",
                difficulty="boundary_cliff"
                if (as_of.year == 2026 or not facts["prior_stage_extinguished"])
                else "interior",
                transaction_value_brl=v_net,
                facts=facts,
                rate_schedule=schedule,
                prompt_pt=prompt,
                statute_context=_statutes_for_proof(proof),
                ground_truth=gt,
                proof_dag=proof,
                signature_sha256=_signature("T6_transition_calc", as_of, facts),
            )
        )
    return items


def generate_t7_trajectories(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n_trajectories: int,
) -> list[TemporalTrajectory]:
    """Generate 5-date statutory trajectories + >=25% null-flip invariance controls."""
    trajectories: list[TemporalTrajectory] = []
    for i in range(n_trajectories):
        is_null_flip = (i % 4) == 0
        schedule = rng.choice(SCHEDULES)
        op_kind = rng.choice(["goods", "service"])
        v_net = _sample_value(rng)
        traj_id = f"{split}_TRAJ_{i:04d}"
        base_facts = {
            "entity": _company_name(rng, split, i),
            "cnpj": generate_synthetic_cnpj(70_000 + SPLIT_SEEDS[split] * 100 + i),
            "operation_kind": op_kind,
            "net_price_ex_tax_brl": str(v_net),
            "regime": rng.choice(["lucro_real", "lucro_presumido"]),
            "legacy_icms_or_iss_rate": "0.18" if op_kind == "goods" else "0.05",
            "legacy_ipi_rate": "0.00",
            "is_zfm_protected_ipi": False,
            "is_export": is_null_flip,  # Direct export => 0.00 BRL invariant across all 5 dates!
            "lc214_reduction_pct": rng.choice(["0.00", "0.30", "0.60"]),
            "selective_tax_category": "none",
            "accessory_obligations_met": True,
            "prior_stage_tax_paid_brl": "0.00",
            "prior_stage_extinguished": True,
            "is_personal_consumption": False,
            "supplier_is_simples_puro": False,
            "simples_puro_embedded_credit_brl": "0.00",
        }
        traj_items: list[TaskInstance] = []
        frame = SPLIT_NARRATIVE_FRAMING[split]
        chan = rng.choice(frame["channel"])
        for d in TRAJECTORY_DATES:
            gt, proof = evaluate_transition(base_facts, as_of=d, rate_schedule=schedule)
            gt["primary_tax_brl"] = gt["net_cash_payable_brl"]
            prompt = (
                f"{frame['context']} ({traj_id}) | {d.isoformat()} | {base_facts['entity']} "
                f"({chan}, {op_kind}, {base_facts['regime']}), V_net=R$ {v_net}, export={is_null_flip}, "
                f"red={base_facts['lc214_reduction_pct']}, tabela {schedule.schedule_id} "
                f"(CBS={schedule.cbs_reference_rate}, IBS={schedule.ibs_total_reference_rate}). "
                f"{frame['ask']}"
            )
            traj_items.append(
                TaskInstance(
                    task_id=f"{traj_id}_{d.year}",
                    family="T7_temporal_trajectories",
                    subtask="null_flip_control" if is_null_flip else "statutory_shift",
                    split=split,
                    as_of=d,
                    cluster_id=traj_id,
                    difficulty="boundary_cliff" if d.year in (2026, 2027) else "interior",
                    transaction_value_brl=v_net,
                    facts=base_facts,
                    rate_schedule=schedule,
                    prompt_pt=prompt,
                    statute_context=_statutes_for_proof(proof),
                    ground_truth=gt,
                    proof_dag=proof,
                    signature_sha256=_signature("T7_temporal_trajectories", d, base_facts),
                    is_null_flip_control=is_null_flip,
                )
            )
        trajectories.append(
            TemporalTrajectory(
                trajectory_id=traj_id,
                split=split,
                is_null_flip_control=is_null_flip,
                dates=TRAJECTORY_DATES,
                items=traj_items,
            )
        )
    return trajectories


def generate_anchor_cfc_pairs(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n_pairs: int,
) -> list[TaskInstance]:
    """Generate paired canonical vs isomorphic perturbed accounting/tax items for Anchor A."""
    items: list[TaskInstance] = []
    for i in range(n_pairs):
        base_rbt12 = Decimal(rng.choice([250_000, 500_000, 900_000, 1_400_000]))
        rpa = Decimal(rng.choice([25_000, 40_000, 60_000]))
        gt_can, proof_can = evaluate_simples(
            {
                "base_annex": "III",
                "subject_to_fator_r": False,
                "rbt12_brl": str(base_rbt12),
                "months_active": 12,
                "rpa_total_brl": str(rpa),
            },
            as_of=date(2025, 6, 15),
        )
        # Perturbed twin: scaled BRL amounts + different company name, identical legal formula
        scale = Decimal(str(round(rng.uniform(1.13, 1.47), 2)))
        p_rbt12 = q_brl(base_rbt12 * scale)
        p_rpa = q_brl(rpa * scale)
        gt_pert, proof_pert = evaluate_simples(
            {
                "base_annex": "III",
                "subject_to_fator_r": False,
                "rbt12_brl": str(p_rbt12),
                "months_active": 12,
                "rpa_total_brl": str(p_rpa),
            },
            as_of=date(2025, 6, 15),
        )
        pair_cluster = f"{split}_anchor_pair_{i:04d}"
        for variant, rbt_v, rpa_v, gt_v, proof_v, tag in [
            ("canonical", base_rbt12, rpa, gt_can, proof_can, "public_pre_cutoff"),
            ("perturbed", p_rbt12, p_rpa, gt_pert, proof_pert, "synthetic_zero"),
        ]:
            gt_v = dict(gt_v)
            gt_v["primary_tax_brl"] = gt_v["das_brl"]
            facts = {
                "pair_id": pair_cluster,
                "variant": variant,
                "entity": _company_name(rng, split, i * 2 + (0 if variant == "canonical" else 1)),
                "rbt12_brl": str(rbt_v),
                "rpa_total_brl": str(rpa_v),
                "base_annex": "III",
            }
            frame = SPLIT_NARRATIVE_FRAMING[split]
            items.append(
                TaskInstance(
                    task_id=f"{pair_cluster}_{variant}",
                    family="AnchorA_cfc",
                    subtask=variant,
                    split=split,
                    as_of=date(2025, 6, 15),
                    cluster_id=pair_cluster,
                    difficulty="interior",
                    transaction_value_brl=rpa_v,
                    facts=facts,
                    prompt_pt=(
                        f"{frame['context']} [AnchorA-{variant}] {facts['entity']} "
                        f"(Anexo III, RBT12=R$ {rbt_v}, RPA=R$ {rpa_v}). {frame['ask']}"
                    ),
                    statute_context=_statutes_for_proof(proof_v),
                    ground_truth=gt_v,
                    proof_dag=proof_v,
                    signature_sha256=_signature("AnchorA_cfc", date(2025, 6, 15), facts),
                    contamination_tag=tag,  # type: ignore[arg-type]
                )
            )
    return items


def generate_full_split(
    split: Literal["dev", "val_cal", "test_frozen"],
    seed: int | None = None,
    n_per_family: int = 100,
) -> tuple[list[TaskInstance], list[TemporalTrajectory]]:
    """Generate a complete deterministic split across T1–T7 and Anchor A."""
    actual_seed = SPLIT_SEEDS[split] if seed is None else seed
    rng = random.Random(actual_seed)
    items: list[TaskInstance] = []
    items.extend(generate_t1_ncm(rng, split, n_per_family))
    items.extend(generate_t2_fiscal_coding(rng, split, n_per_family))
    items.extend(generate_t3_simples(rng, split, n_per_family))
    items.extend(generate_t4_iss(rng, split, n_per_family))
    items.extend(generate_t5_nfse_audit(rng, split, n_per_family))
    items.extend(generate_t6_transition(rng, split, n_per_family))
    trajectories = generate_t7_trajectories(rng, split, max(20, n_per_family // 2))
    for traj in trajectories:
        items.extend(traj.items)
    items.extend(generate_anchor_cfc_pairs(rng, split, max(10, n_per_family // 5)))
    return items, trajectories
