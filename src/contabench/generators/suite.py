"""Deterministic seeded generators for T1–T7 and Anchor A (canonical + isomorphic perturbed)."""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Literal

from contabench.frozen import FrozenAccess
from contabench.frozen import require_build as require_frozen_access
from contabench.rules.fiscal_coding import audit_nfse_document, evaluate_fiscal_coding
from contabench.rules.iss import evaluate_iss
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.simples import evaluate_simples
from contabench.rules.tables import (
    CAPITAL_CTM_ISS_RATES,
    INTERNAL_ICMS_RATE,
    ISS_SERVICE_CATALOG,
    MUNICIPALITY_NAMES,
    NCM_CLIFF_TABLE,
    NcmTaxProfile,
)
from contabench.rules.tipi import (
    T1_LEGACY_IPI_DATE,
    TipiUnsupported,
    ipi_rate,
    t1_excluded_reason,
    t1_ncms,
)
from contabench.rules.transition import PIS_COFINS_NC, _ibs_ramp_factor, evaluate_transition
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
from contabench.t7_design import ERA_HELD_NULL_PREFIX, ERA_HELD_WINDOW_ORDER, ERA_HELD_WINDOWS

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


_HIDDEN_FACT_KEYS = frozenset({"entity", "pair_id", "variant"})

NFSE_DEFECT_CODES: tuple[str, ...] = (
    "WRONG_SITUS_LC116_ART3",
    "WRONG_WITHHOLDING_LC116_ART6",
    "ISS_BELOW_2PCT_FLOOR",
    "ISS_ABOVE_5PCT_CEILING",
    "WRONG_ISS_RATE_OR_AMOUNT",
    "MISSING_GRUPO_UB_IBS_CBS",
    "ISS_INCLUDED_IN_IBS_CBS_BASE",
    "WRONG_CST_IBS_CBS",
)
_TABELA_NOTE = (
    "As alíquotas de referência de `tabela_aliquotas` são as de 2033; de 2029 a 2032 o IBS é a "
    "referência multiplicada por `ibs_fator_transicao` do ano (hipótese deste benchmark, pois as "
    "alíquotas de cada ano serão fixadas por resolução do Senado)."
)
# What each T6/T7 input means, plus the simplifications that are this benchmark's and not the
# law's. Rates, dates and credit conditions that come from statute are left to the model.
_TRANSITION_GLOSSARY = (
    "Significado de DADOS: `legacy_icms_or_iss_rate` = alíquota nominal de ICMS (bens) ou ISS "
    "(serviços) antes de qualquer redução de transição; `legacy_ipi_rate` = alíquota de IPI, "
    "aplicada sobre o preço com ICMS e PIS/COFINS por dentro; `is_zfm_protected_ipi` = produto "
    "com industrialização incentivada na Zona Franca de Manaus; `lc214_reduction_pct` = fração "
    "de redução das alíquotas de CBS e IBS que a LC 214/2025 dá ao item (0.60 = redução de 60%; "
    "1.00 = alíquota zero), sem efeito sobre tributos legados nem sobre o Imposto Seletivo; "
    "`selective_tax_category` = categoria do Imposto Seletivo, com alíquota em "
    "`imposto_seletivo_ad_valorem`, aplicada sobre `net_price_ex_tax_brl`; "
    "`accessory_obligations_met` = cumprimento das obrigações acessórias de IBS e CBS; "
    "`prior_stage_tax_paid_brl` = tributo destacado no documento fiscal de aquisição; "
    "`prior_stage_extinguished` = se o débito do fornecedor nessa aquisição foi efetivamente "
    "extinto; `is_personal_consumption` = aquisição de uso ou consumo pessoal; "
    "`supplier_is_simples_puro` = fornecedor do Simples Nacional que recolhe IBS e CBS dentro "
    "do DAS, caso em que o crédito se limita a `simples_puro_embedded_credit_brl`. Hipóteses "
    "deste benchmark: até 2026 o crédito da etapa anterior é integral no `lucro_real` e nulo "
    "no `lucro_presumido` ou em aquisição de uso ou consumo pessoal; de 2027 em diante segue as condições de crédito de IBS e CBS; o "
    "PIS/COFINS de serviços incide sobre o preço com o ISS por dentro."
)
# Fields a model is asked for, per family; scored as a secondary metric.
TARGET_FIELDS: dict[str, tuple[str, ...]] = {
    "T1_ncm_rgi": ("ncm_8",),
    "T2_fiscal_coding": (
        "cfop",
        "cst_icms_or_csosn",
        "cst_pis_cofins",
        "cst_ibs_cbs",
        "c_class_trib",
    ),
    "T3_simples_nacional": ("annex", "faixa"),
    "T4_iss_lc116": ("situs_municipality", "withholding_required"),
    "T5_nfse_audit": ("is_valid", "defect_codes"),
    "T6_transition_calc": (),
    "T7_temporal_trajectories": (),
}
TARGETS_PT: dict[str, str] = {
    "T1_ncm_rgi": (
        "`primary_tax_brl` = em 2025: IPI (alíquota dada em `aliquota_ipi`, que é a da linha "
        "da TIPI vigente em 15/06/2025 para o destaque informado em `tipi_ex`, sem alteração "
        "por Nota Complementar; aplicá-la ao valor faturado é hipótese deste benchmark) + "
        "PIS/COFINS não cumulativo (9,25% quando a NCM tem "
        "tributação normal; zero se monofásica, sujeita a substituição tributária ou alíquota "
        "zero), ambos aplicados diretamente "
        "sobre o valor faturado; de 2026 em diante: CBS + IBS + Imposto Seletivo destacados por "
        "fora sobre o valor faturado, com as alíquotas da tabela informada e as reduções da "
        "LC 214/2025 aplicáveis à NCM. " + _TABELA_NOTE + " Em `fields`: `ncm_8`."
    ),
    "T2_fiscal_coding": (
        "`primary_tax_brl` = ICMS próprio da operação = valor × alíquota de ICMS aplicável "
        "(interna do Estado de origem, dada em `aliquota_interna_icms_origem`; interestadual "
        "7%, 12% ou 4%; de 2029 a 2032, essa alíquota na proporção fixada para o ano no art. 128 "
        "do ADCT; zero em exportação e a partir de 2033). A mercadoria foi adquirida de "
        "terceiros para revenda. `imported_over_40pct` = mercadoria nacional com conteúdo de "
        "importação superior a 40% e até 70% (se falso, nacional sem conteúdo de importação); "
        "`st_role` = papel do emitente na substituição tributária do ICMS; "
        "`recipient_contribuinte` = destinatário contribuinte do ICMS, não optante do Simples "
        "Nacional, que adquire para comercialização (o crédito do art. 23 da LC 123/2006 é "
        "permitido quando o emitente é do Simples); `issuer_is_retailer` = o emitente é pessoa "
        "jurídica varejista na definição do art. 17 da Lei 13.097/2015 (se falso, atacadista). Em "
        "`fields`, só os dígitos de cada código: `cfop` (4 dígitos), `cst_icms_or_csosn` (CST de "
        "3 dígitos, origem + tributação, ou CSOSN de 3 dígitos se o emitente é do Simples), "
        "`cst_pis_cofins` (2 dígitos; `NA_EXTINCT` a partir de 2027), `cst_ibs_cbs` (3 dígitos) "
        "e `c_class_trib` (6 dígitos); os dois últimos valem `NA_PRE_2026` antes de 2026."
    ),
    "T3_simples_nacional": (
        "`primary_tax_brl` = total devido no mês de apuração = DAS + CPP patronal recolhida "
        "fora do DAS (Anexo IV), quando houver. Em `fields`: `annex` (`I` a `V`, o anexo "
        "efetivamente aplicado), `faixa` (inteiro de 1 a 6) e, se "
        "`evaluate_hibrido` for verdadeiro, `optimal_regime`. Nos dados: `months_active` = "
        "meses de atividade da empresa, contando o mês de apuração; "
        "`monthly_revenue_history_brl` = receita bruta de cada mês anterior ao de apuração, do "
        "mais antigo ao mais recente (o último valor é o do mês imediatamente anterior); "
        "`monthly_payroll_history_brl` = folha de salários, incluídos encargos, dos mesmos "
        "meses; `rbt12_brl` e `fs12_brl`, quando informados, já estão apurados pela regra "
        "vigente na data de referência."
    ),
    "T4_iss_lc116": (
        "`primary_tax_brl` = ISS devido na operação na data de referência (zero se isento ou "
        "extinto). Em `fields`: `situs_municipality` (código IBGE do Município credor; "
        "`EXEMPT_EXPORT` se exportação isenta; `EXTINCT_IBS_DESTINATION` se o ISS está extinto) "
        "e `withholding_required` (retenção obrigatória pela lista federal da LC 116)."
    ),
    "T5_nfse_audit": (
        "`primary_tax_brl` = exposição fiscal da nota (zero se válida), somando: o ISS devido "
        "para cada erro de local de incidência e de retenção; |ISS devido − vISS declarado| "
        "para erro de alíquota ou valor; 20% da diferença de base se o ISS ficou dentro da base "
        "de IBS/CBS; 10% da base correta se o CST de IBS/CBS está errado; 8,8% do valor se o "
        "grupo UB obrigatório está ausente. Em `fields`: `is_valid` e `defect_codes`, lista com "
        "zero ou mais de: " + ", ".join(f"`{c}`" for c in NFSE_DEFECT_CODES) + ". Um erro de "
        "alíquota ou valor do ISS recebe um único código: `ISS_BELOW_2PCT_FLOOR` se a alíquota "
        "declarada viola o piso legal, `ISS_ABOVE_5PCT_CEILING` se viola o teto, e "
        "`WRONG_ISS_RATE_OR_AMOUNT` nos demais casos."
    ),
    "T6_transition_calc": (
        "`primary_tax_brl` = valor líquido a recolher pelo emitente nesta operação na data de "
        "referência: tributos legados por dentro (ICMS ou ISS, PIS/COFINS, IPI) + CBS + IBS + "
        "Imposto Seletivo efetivamente exigíveis, menos o crédito apropriável da etapa anterior "
        "(mínimo zero). `net_price_ex_tax_brl` é o preço sem nenhum tributo sobre o consumo. "
        + _TABELA_NOTE
        + " "
        + _TRANSITION_GLOSSARY
    ),
    "AnchorA_cfc": "`primary_tax_brl` = valor do DAS do mês de apuração.",
}
TARGETS_PT["T7_temporal_trajectories"] = TARGETS_PT["T6_transition_calc"]


def _schedule_block(schedule: RateSchedule) -> dict:
    return {
        "tabela": schedule.schedule_id,
        "cbs_referencia": str(schedule.cbs_reference_rate),
        "ibs_estadual_referencia": str(schedule.ibs_uf_reference_rate),
        "ibs_municipal_referencia": str(schedule.ibs_mun_reference_rate),
        "ibs_fator_transicao": {str(y): str(_ibs_ramp_factor(y)) for y in range(2029, 2033)},
        "imposto_seletivo_ad_valorem": {
            k: str(v) for k, v in sorted(schedule.selective_tax_rates.items())
        },
    }


def _render_prompt(
    split: str,
    family: str,
    doc_ref: str,
    as_of: date,
    narrative: str,
    facts: dict,
    extra: dict | None = None,
) -> str:
    """Narrative line + every engine input as JSON + the declared scalar target.

    `tests/test_prompt_contract.py` checks that no engine input is withheld from the prompt.
    """
    frame = SPLIT_NARRATIVE_FRAMING[split]
    data = {k: v for k, v in facts.items() if k not in _HIDDEN_FACT_KEYS}
    data.update(extra or {})
    blob = json.dumps(data, ensure_ascii=False, sort_keys=True, default=str)
    return (
        f"{frame['context']} ({doc_ref}) | data de referência (as_of): {as_of.isoformat()}\n"
        f"{narrative}\nDADOS: {blob}\nALVO: {TARGETS_PT[family]}\n{frame['ask']}"
    )


def _iss_rates_for(code: str, municipalities: list[str]) -> dict:
    return {m: str(CAPITAL_CTM_ISS_RATES[m][code]) for m in sorted(set(municipalities))}


def _company_name(rng: random.Random, split: str, idx: int) -> str:
    pref = rng.choice(SYNTH_COMPANY_PREFIXES[split])
    suf = rng.choice(SYNTH_ENTITY_SUFFIXES[split])
    return f"{pref} {idx:04d} {suf}"


def _sample_value(rng: random.Random) -> Decimal:
    """Stratified transaction base across micro / SME / mid-market BRL stakes."""
    tier = rng.choice([500, 5_000, 50_000, 250_000])
    factor = Decimal(str(round(rng.uniform(0.65, 1.85), 2)))
    return q_brl(Decimal(tier) * factor)


_T1_VALUE_RESIDUE = {"dev": 0, "val_cal": 1, "test_frozen": 2}


def _sample_t1_value(rng: random.Random, split: str) -> Decimal:
    """A T1 base on a grid of factors that no other split uses.

    Same tiers, range and draws as `_sample_value`, so the stream the later families read is
    unchanged. The factor, in hundredths, is then moved to the residue modulo 3 fixed by the
    split, so two T1 items of different splits never carry the same amount and cannot have the
    same decision content. T1 has 15 codes, 3 dates and 3 schedules; with one shared grid a
    cross-split repeat is a matter of chance, and one occurred (D046).
    """
    tier = rng.choice([500, 5_000, 50_000, 250_000])
    drawn = int(Decimal(str(round(rng.uniform(0.65, 1.85), 2))) * 100)
    hundredths = 65 + 3 * ((drawn - 65) // 3 % 40) + _T1_VALUE_RESIDUE[split]
    return q_brl(Decimal(tier) * Decimal(hundredths) / Decimal(100))


def t1_reference_tax_brl(
    prof: NcmTaxProfile, value: Decimal, as_of: date, schedule: RateSchedule
) -> Decimal:
    """T1 `primary_tax_brl`: IPI + PIS/COFINS on the invoiced value in 2025; CBS + IBS + IS after.

    The IPI rate is the base row of the dated TIPI table on `as_of` (`rules/tipi.py`). A code T1
    does not use (cigarettes, D046) is refused at every date, and a 2025 date for which the table
    has no priced row is refused (`TipiUnsupported`, a `ValueError`).

    2026 is refused. The target sentence in the prompt says "de 2026 em diante" for the CBS/IBS
    side, but PIS/COFINS and IPI are still charged in 2026 (ADCT art. 126 starts in 2027) and T6/T7
    charge them, so a 2026 answer under that sentence would contradict them. No T1 item is dated
    2026 (`DECISIONS.md` D035).
    """
    if as_of.year == 2026:
        raise ValueError("T1 has no target for 2026: PIS/COFINS and IPI still apply (D035)")
    excluded = t1_excluded_reason(prof.ncm)
    if excluded is not None:
        raise TipiUnsupported(f"T1 does not price NCM {prof.ncm}: {excluded}")
    if as_of.year <= 2025:
        pc_rate = PIS_COFINS_NC if prof.pis_cofins_regime == "normal" else Decimal("0.00")
        return q_brl(value * (ipi_rate(prof.ncm, as_of, ex=None) + pc_rate))
    # Same CBS / IBS / IS arithmetic the live RFB fuzz verifies.
    reform, _ = evaluate_transition(
        {
            "operation_kind": "goods",
            "net_price_ex_tax_brl": str(value),
            "legacy_icms_or_iss_rate": "0.00",
            "lc214_reduction_pct": str(prof.lc214_reduction_pct),
            "selective_tax_category": prof.selective_tax_category,
        },
        as_of=as_of,
        rate_schedule=schedule,
    )
    return q_brl(
        Decimal(reform["cbs_highlighted_brl"])
        + Decimal(reform["ibs_highlighted_brl"])
        + Decimal(reform["is_highlighted_brl"])
    )


def _t1_amount_step(prof: NcmTaxProfile, ncm: str, as_of: date, eff_tax: Decimal) -> ProofStep:
    """The step that prices a T1 item, under a rule in force on `as_of`.

    The LC 214 reductions produce effects from 2026 (LC 214 art. 544), so an item dated 2025 does
    not cite them: its amount is IPI plus PIS/COFINS (`t1_reference_tax_brl`). With the
    non-cumulative regime the step cites Lei 10.637/10.833 art. 2; with any other regime the
    amount is IPI alone and the step cites the TIPI decree, the only source the registry has for
    it. The registry has no rule for the single-phase, substitution or zero-rate PIS/COFINS
    regimes, and the formula says so (`DECISIONS.md` D047).
    """
    rule_id = "LC214_REDUCED_RATES_ANNEXES"
    if DEFAULT_REGISTRY.is_active(rule_id, as_of):
        return ProofStep(
            rule_id=rule_id,
            citation=DEFAULT_REGISTRY.get(rule_id).citation,
            formula=f"LC 214 annex: {prof.lc214_annex}; reduction={prof.lc214_reduction_pct}",
            inputs={"ncm": ncm, "as_of": as_of.isoformat()},
            output=str(eff_tax),
        )
    # The rate is the dated TIPI row `t1_reference_tax_brl` charges (D046), not the profile's.
    inputs = {
        "ncm": ncm,
        "as_of": as_of.isoformat(),
        "ipi_rate": str(ipi_rate(ncm, as_of, ex=None)),
    }
    if prof.pis_cofins_regime == "normal":
        rule_id = "LEI10637_10833_PIS_COFINS_NC"
        formula = "Pre-reform: V * (IPI rate of the NCM + non-cumulative PIS/COFINS rate)"
        inputs["pis_cofins_rate"] = str(PIS_COFINS_NC)
    else:
        rule_id = "NCM_RGI_SH"
        formula = (
            "Pre-reform: V * IPI rate of the NCM in the TIPI; no PIS/COFINS charged on this sale "
            f"under regime {prof.pis_cofins_regime} (benchmark table, no rule in the registry)"
        )
    if not DEFAULT_REGISTRY.is_active(rule_id, as_of):
        raise ValueError(f"T1 has no pricing rule in force on {as_of.isoformat()}: {rule_id}")
    return ProofStep(
        rule_id=rule_id,
        citation=DEFAULT_REGISTRY.get(rule_id).citation,
        formula=formula,
        inputs=inputs,
        output=str(eff_tax),
    )


def generate_t1_ncm(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n: int,
    *,
    frozen_access: FrozenAccess | None = None,
) -> list[TaskInstance]:
    """Generate T1 NCM classification & multi-tax fiscal cliff items.

    Every item is the base row of its code (`tipi_ex` is "none"), and `aliquota_ipi` is that
    row's rate on `T1_LEGACY_IPI_DATE` whatever the item's date. The only date that charges IPI
    is that same date.
    """
    require_frozen_access(split, frozen_access)
    ncms = t1_ncms()
    dates = [T1_LEGACY_IPI_DATE, date(2027, 6, 15), date(2033, 6, 15)]
    items: list[TaskInstance] = []
    for i in range(n):
        ncm = ncms[i % len(ncms)]
        prof = NCM_CLIFF_TABLE[ncm]
        as_of = rng.choice(dates)
        schedule = rng.choice(SCHEDULES)
        val = _sample_t1_value(rng, split)
        company = _company_name(rng, split, i)
        eff_tax = t1_reference_tax_brl(prof, val, as_of, schedule)
        legacy_ipi = ipi_rate(ncm, T1_LEGACY_IPI_DATE, ex=None)

        facts = {
            "entity": company,
            "cnpj": generate_synthetic_cnpj(10_000 + SPLIT_SEEDS[split] * 100 + i),
            "product_description": prof.description,
            "lot_code": f"{split.upper()}-NCM-{i:04d}",
            "transaction_value_brl": str(val),
            # The product fits no "Ex" row of its code: only the base row can apply.
            "tipi_ex": "none",
        }
        proof = [
            ProofStep(
                rule_id="NCM_RGI_SH",
                citation=DEFAULT_REGISTRY.get("NCM_RGI_SH").citation,
                formula=f"Apply {prof.rgi_rule} -> NCM {ncm}",
                inputs={"description": prof.description},
                output=ncm,
            ),
            _t1_amount_step(prof, ncm, as_of, eff_tax),
        ]
        frame = SPLIT_NARRATIVE_FRAMING[split]
        chan = rng.choice(frame["channel"])
        prompt = _render_prompt(
            split,
            "T1_ncm_rgi",
            f"{frame['doc_ref']}-{i:04d}",
            as_of,
            f"{company}, lucro real, vende via {chan} a mercadoria descrita em `product_description`.",
            facts,
            {"tabela_aliquotas": _schedule_block(schedule), "aliquota_ipi": str(legacy_ipi)},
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
                    "ipi_rate": str(legacy_ipi),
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
    *,
    frozen_access: FrozenAccess | None = None,
) -> list[TaskInstance]:
    """Generate T2a (legacy), T2b (reform CST-IBS/CBS + cClassTrib), and T2c (dual) items."""
    require_frozen_access(split, frozen_access)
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
        # Keep the draws (stable RNG stream); a substitute retains ICMS for later sales, so its
        # customer is a taxpayer.
        if facts["st_role"] == "substituto":
            facts["recipient_contribuinte"] = True
        # Lei 13.097/2015 art. 17: retailer or not decides the PIS/COFINS code of a cold beverage.
        # Derived from the index, so the RNG stream is the one earlier items were drawn from.
        facts["issuer_is_retailer"] = (i // 3) % 2 == 0
        gt, proof = evaluate_fiscal_coding(facts, as_of=as_of)
        gt["primary_tax_brl"] = gt["reference_tax_brl"]
        frame = SPLIT_NARRATIVE_FRAMING[split]
        chan = rng.choice(frame["channel"])
        prompt = _render_prompt(
            split,
            "T2_fiscal_coding",
            f"{frame['doc_ref']}-T2-{i:04d}",
            as_of,
            f"{facts['entity']} emite NF-e de revenda de mercadoria ({chan}) de {origin_uf} para {dest_uf}.",
            facts,
            {
                "aliquota_interna_icms_origem": str(
                    INTERNAL_ICMS_RATE.get(origin_uf, Decimal("0.18"))
                )
            },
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


# Month-to-month revenue profile for T3 histories (fixed, so no extra RNG draws).
_T3_MONTH_PROFILE = tuple(
    Decimal(x) for x in "0.80 1.05 0.92 1.20 0.70 0.95 1.10 0.85 1.15 0.90 1.00 1.08 0.88".split()
)
_T3_ESTABLISHED_MONTHS = 36


def _t3_history(target_rbt12: Decimal, offset: int, shifted: bool) -> list[Decimal]:
    """13 months of revenue whose window in force at the item's date sums to about the target."""
    profile = [_T3_MONTH_PROFILE[(k + offset) % 13] for k in range(13)]
    window = profile[:12] if shifted else profile[1:]
    return [q_brl(target_rbt12 * w / sum(window, Decimal("0"))) for w in profile]


def generate_t3_simples(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n: int,
    *,
    frozen_access: FrozenAccess | None = None,
) -> list[TaskInstance]:
    """Generate T3 Simples Nacional items (Fator R cliff, sublimite 3.6M, segregation, T3-Opt Híbrido)."""
    require_frozen_access(split, frozen_access)
    items: list[TaskInstance] = []
    for i in range(n):
        pattern = i % 5
        schedule = rng.choice(SCHEDULES)
        company = _company_name(rng, split, i)
        rpa_total = q_brl(Decimal(rng.randint(15_000, 220_000)))
        if pattern == 0:
            # Fator R boundary cliff (±2% around 28.00%)
            # Every second one is dated after the 12-month windows move (LC 214 art. 517).
            shifted = i % 10 == 5
            as_of = date(2027, 6, 15) if shifted else date(2025, 6, 15)
            rbt12 = q_brl(Decimal(rng.randint(240_000, 1_500_000)))
            # The side of the 28% threshold must not follow the date: over each 20 items both
            # dates get one item on each side.
            below = ((i // 5) + (i // 10)) % 2 == 0
            fator = Decimal("0.278") if below else Decimal("0.282")
            revenue = _t3_history(rbt12, i, shifted)
            in_window = sum(revenue[:12] if shifted else revenue[1:], Decimal("0"))
            payroll = q_brl(in_window * fator / Decimal("12"))
            facts = {
                "entity": company,
                "cnpj": generate_synthetic_cnpj(30_000 + SPLIT_SEEDS[split] * 100 + i),
                "base_annex": "V",
                "subject_to_fator_r": True,
                "months_active": _T3_ESTABLISHED_MONTHS,
                "monthly_revenue_history_brl": [str(x) for x in revenue],
                "monthly_payroll_history_brl": [str(payroll)] * 13,
                "rpa_total_brl": str(rpa_total),
            }
            subtask, diff = "fator_r_cliff", "boundary_cliff"
        elif pattern == 1:
            # Sublimite R$ 3.6M boundary cliff
            shifted = i % 10 == 6
            as_of = date(2027, 6, 15) if shifted else date(2025, 6, 15)
            rbt12 = q_brl(Decimal(rng.choice([3_550_000, 3_650_000, 4_100_000])))
            facts = {
                "entity": company,
                "cnpj": generate_synthetic_cnpj(30_000 + SPLIT_SEEDS[split] * 100 + i),
                "base_annex": rng.choice(["I", "III"]),
                "subject_to_fator_r": False,
                "months_active": _T3_ESTABLISHED_MONTHS,
                "monthly_revenue_history_brl": [str(x) for x in _t3_history(rbt12, i, shifted)],
                "rpa_total_brl": str(rpa_total),
            }
            subtask, diff = "sublimite_3600k", "boundary_cliff"
        elif pattern == 2:
            # First-year proportionalized RBT12 + Anexo IV outside-DAS CPP
            # Every second one falls under the start-of-activity rule announced for 2027.
            as_of = date(2027, 6, 15) if i % 10 == 7 else date(2025, 6, 15)
            months = rng.randint(1, 7)
            payroll = q_brl(rpa_total * Decimal("0.35"))
            facts = {
                "entity": company,
                "cnpj": generate_synthetic_cnpj(30_000 + SPLIT_SEEDS[split] * 100 + i),
                "base_annex": "IV",
                "subject_to_fator_r": False,
                "months_active": months,
                "monthly_revenue_history_brl": [
                    str(q_brl(rpa_total * Decimal("0.92") * _T3_MONTH_PROFILE[(k + i) % 13]))
                    for k in range(months - 1)
                ],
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
                "months_active": _T3_ESTABLISHED_MONTHS,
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
                "months_active": _T3_ESTABLISHED_MONTHS,
                "monthly_revenue_history_brl": [str(x) for x in _t3_history(rbt12, i, True)],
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
        prompt = _render_prompt(
            split,
            "T3_simples_nacional",
            f"{frame['doc_ref']}-T3-{i:04d}",
            as_of,
            f"{company} ({chan}) é optante do Simples Nacional e apura o mês corrente.",
            facts,
            {"tabela_aliquotas": _schedule_block(schedule)}
            if subtask == "simples_hibrido_opt"
            else None,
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
    *,
    frozen_access: FrozenAccess | None = None,
) -> list[TaskInstance]:
    """Generate T4 ISS (LC 116/2003) items."""
    require_frozen_access(split, frozen_access)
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
        prompt = _render_prompt(
            split,
            "T4_iss_lc116",
            f"{frame['doc_ref']}-T4-{i:04d}",
            as_of,
            f"{facts['entity']} ({chan}) presta o serviço do item {code} da LC 116 "
            f"({ISS_SERVICE_CATALOG[code].description}). Prestador em {MUNICIPALITY_NAMES[prov]}, "
            f"execução em {MUNICIPALITY_NAMES[exec_m]}, tomador em {MUNICIPALITY_NAMES[borr]}.",
            facts,
            {"aliquotas_iss_municipais": _iss_rates_for(code, [prov, exec_m, borr])},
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
    *,
    frozen_access: FrozenAccess | None = None,
) -> list[TaskInstance]:
    """Generate T5 schema-valid, fiscally illegal (and clean) NFS-e audit items."""
    require_frozen_access(split, frozen_access)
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
        prompt = _render_prompt(
            split,
            "T5_nfse_audit",
            f"{frame['doc_ref']}-T5-{i:04d}",
            as_of,
            f"NFS-e emitida por {doc['entity']} ({chan}) para o item {code} da LC 116 "
            f"({ISS_SERVICE_CATALOG[code].description}). Audite os campos declarados.",
            doc,
            {"aliquotas_iss_municipais": _iss_rates_for(code, [prov, exec_m, borr])},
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
    *,
    frozen_access: FrozenAccess | None = None,
) -> list[TaskInstance]:
    """Generate T6 2026–2033 dual-regime transition calculus items."""
    require_frozen_access(split, frozen_access)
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
        # Keep the draws above (stable RNG stream) but drop combinations no real invoice has:
        # the sampled Imposto Seletivo categories are goods, and none of them has a reduced rate.
        if op_kind == "service":
            facts["selective_tax_category"] = "none"
        if facts["selective_tax_category"] != "none":
            facts["lc214_reduction_pct"] = "0.00"
        gt, proof = evaluate_transition(facts, as_of=as_of, rate_schedule=schedule)
        gt["primary_tax_brl"] = gt["net_cash_payable_brl"]
        frame = SPLIT_NARRATIVE_FRAMING[split]
        chan = rng.choice(frame["channel"])
        prompt = _render_prompt(
            split,
            "T6_transition_calc",
            f"{frame['doc_ref']}-T6-{i:04d}",
            as_of,
            f"{facts['entity']} ({chan}) realiza a operação descrita em DADOS.",
            facts,
            {"tabela_aliquotas": _schedule_block(schedule)},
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


def _t7_trajectory(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    i: int,
    dates: Sequence[date],
    subtask: str,
    is_export: bool,
    is_null_flip: bool,
    milestone_ids: bool,
    *,
    frozen_access: FrozenAccess | None = None,
) -> TemporalTrajectory:
    """One transaction priced at each of `dates`. The order of the RNG draws is fixed."""
    require_frozen_access(split, frozen_access)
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
        "is_export": is_export,  # Direct export => 0.00 BRL invariant across all 5 dates!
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
    for d in dates:
        gt, proof = evaluate_transition(base_facts, as_of=d, rate_schedule=schedule)
        gt["primary_tax_brl"] = gt["net_cash_payable_brl"]
        prompt = _render_prompt(
            split,
            "T7_temporal_trajectories",
            traj_id,
            d,
            f"{base_facts['entity']} ({chan}) realiza a operação descrita em DADOS.",
            base_facts,
            {"tabela_aliquotas": _schedule_block(schedule)},
        )
        traj_items.append(
            TaskInstance(
                # Milestone dates fall in five different years; an era-held window repeats a year.
                task_id=f"{traj_id}_{d.year}" if milestone_ids else f"{traj_id}_{d.isoformat()}",
                family="T7_temporal_trajectories",
                subtask=subtask,
                split=split,
                as_of=d,
                cluster_id=traj_id,
                difficulty="boundary_cliff"
                if (milestone_ids and d.year in (2026, 2027))
                else "interior",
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
    return TemporalTrajectory(
        trajectory_id=traj_id,
        split=split,
        is_null_flip_control=is_null_flip,
        dates=list(dates),
        items=traj_items,
    )


def generate_t7_trajectories(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n_trajectories: int,
    *,
    frozen_access: FrozenAccess | None = None,
) -> list[TemporalTrajectory]:
    """Five-date trajectories: treated, export controls, then era-held controls (D034).

    The first `n_trajectories` are the milestone trajectories (one in four an export control with
    gold 0.00). They are followed by `n_trajectories // 4` era-held controls: the same kind of
    transaction as a treated trajectory, priced at five dates inside one statutory era, so its
    gold is one non-zero amount. The era-held controls are drawn after every milestone
    trajectory, so adding them changes no earlier item.
    """
    require_frozen_access(split, frozen_access)
    trajectories: list[TemporalTrajectory] = []
    for i in range(n_trajectories):
        is_null_flip = (i % 4) == 0
        trajectories.append(
            _t7_trajectory(
                rng,
                split,
                i,
                TRAJECTORY_DATES,
                subtask="null_flip_control" if is_null_flip else "statutory_shift",
                is_export=is_null_flip,
                is_null_flip=is_null_flip,
                milestone_ids=True,
                frozen_access=frozen_access,
            )
        )
    for j in range(n_trajectories // 4):
        window = ERA_HELD_WINDOW_ORDER[j % len(ERA_HELD_WINDOW_ORDER)]
        traj = _t7_trajectory(
            rng,
            split,
            n_trajectories + j,
            ERA_HELD_WINDOWS[window],
            subtask=f"{ERA_HELD_NULL_PREFIX}{window}",
            is_export=False,
            is_null_flip=True,
            milestone_ids=False,
            frozen_access=frozen_access,
        )
        golds = {Decimal(str(it.ground_truth["primary_tax_brl"])) for it in traj.items}
        if len(golds) != 1 or min(golds) <= 0:
            # The control exists only if the engine prices every date of the window alike.
            raise ValueError(
                f"{traj.trajectory_id}: era-held window {window} is not one non-zero gold: "
                f"{sorted(golds)}"
            )
        trajectories.append(traj)
    return trajectories


def generate_anchor_cfc_pairs(
    rng: random.Random,
    split: Literal["dev", "val_cal", "test_frozen"],
    n_pairs: int,
    *,
    frozen_access: FrozenAccess | None = None,
) -> list[TaskInstance]:
    """Synthetic placeholder pairs. NOT a contamination anchor: no item here is a CFC question.

    Kept only as the pairing scaffold for when real public CFC items are ingested.
    """
    require_frozen_access(split, frozen_access)
    items: list[TaskInstance] = []
    for i in range(n_pairs):
        base_rbt12 = Decimal(rng.choice([250_000, 500_000, 900_000, 1_400_000]))
        rpa = Decimal(rng.choice([25_000, 40_000, 60_000]))
        gt_can, proof_can = evaluate_simples(
            {
                "base_annex": "III",
                "subject_to_fator_r": False,
                "rbt12_brl": str(base_rbt12),
                "months_active": 36,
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
                "months_active": 36,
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
                    prompt_pt=_render_prompt(
                        split,
                        "AnchorA_cfc",
                        f"{frame['doc_ref']}-A-{i:04d}-{variant[0]}",
                        date(2025, 6, 15),
                        f"{facts['entity']} é optante do Simples Nacional, sem Fator R.",
                        facts,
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
    *,
    frozen_access: FrozenAccess | None = None,
) -> tuple[list[TaskInstance], list[TemporalTrajectory]]:
    """Generate a complete deterministic split across T1–T7.

    `test_frozen` is refused, at any seed and any size, unless `frozen_access` was issued by
    `contabench.frozen.authorize` (DECISIONS.md D058). The check comes before the first draw.
    Every family generator it calls makes the same check on its own (DECISIONS.md D088), and
    `contabench.audit.frozen_guards` fails `make validate` if one of them stops.
    """
    require_frozen_access(split, frozen_access)
    actual_seed = SPLIT_SEEDS[split] if seed is None else seed
    rng = random.Random(actual_seed)
    items: list[TaskInstance] = []
    items.extend(generate_t1_ncm(rng, split, n_per_family, frozen_access=frozen_access))
    items.extend(generate_t2_fiscal_coding(rng, split, n_per_family, frozen_access=frozen_access))
    items.extend(generate_t3_simples(rng, split, n_per_family, frozen_access=frozen_access))
    items.extend(generate_t4_iss(rng, split, n_per_family, frozen_access=frozen_access))
    items.extend(generate_t5_nfse_audit(rng, split, n_per_family, frozen_access=frozen_access))
    items.extend(generate_t6_transition(rng, split, n_per_family, frozen_access=frozen_access))
    trajectories = generate_t7_trajectories(
        rng, split, max(20, n_per_family // 2), frozen_access=frozen_access
    )
    for traj in trajectories:
        items.extend(traj.items)
    # Anchor A is not part of any split: `generate_anchor_cfc_pairs` emits synthetic Simples
    # items, not public CFC exam questions, so it cannot measure memorisation (DECISIONS D006).
    return items, trajectories
