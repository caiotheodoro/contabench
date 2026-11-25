"""Deterministic floor baselines (Home Rule 4) and 5-arm API runner scaffold."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from contabench.rules.fiscal_coding import evaluate_fiscal_coding
from contabench.rules.iss import evaluate_iss
from contabench.rules.simples import evaluate_simples
from contabench.rules.transition import evaluate_transition
from contabench.schema import ModelPrediction, TaskInstance, q_brl

STALE_DATE = date(2025, 6, 15)


def run_floor_arm(
    arm: str,
    items: Sequence[TaskInstance],
) -> list[ModelPrediction]:
    """Execute deterministic floor/ceiling arms with zero API calls.

    Supported arms:
      - `oracle_engine`: upper-bound exact bi-temporal engine
      - `stale_law`: evaluates every item unconditionally under 2025-06-15 pre-reform law
      - `zero_tax_floor`: predicts 0.00 BRL on every item (trivial underpayment floor)
      - `always_abstain`: escalates 100% of items to human CPA ($c_CPA$)
      - `flag_everything`: flags every NFS-e / tax item at conservative 25% of V
      - `schema_only`: deterministic schema-only checker (misses semantic fiscal defects)
    """
    preds: list[ModelPrediction] = []
    for it in items:
        truth = Decimal(str(it.ground_truth["primary_tax_brl"]))
        gold_rules = [s.rule_id for s in it.proof_dag]

        if arm == "oracle_engine":
            preds.append(
                ModelPrediction(
                    task_id=it.task_id,
                    arm=arm,
                    model_id="contabench_oracle_v1",
                    parsed_ok=True,
                    abstained=False,
                    predicted_tax_brl=truth,
                    predicted_fields=dict(it.ground_truth),
                    cited_rule_ids=gold_rules,
                    confidence=0.99,
                )
            )
        elif arm == "always_abstain":
            preds.append(
                ModelPrediction(
                    task_id=it.task_id,
                    arm=arm,
                    model_id="floor_always_abstain",
                    parsed_ok=True,
                    abstained=True,
                    predicted_tax_brl=None,
                    cited_rule_ids=[],
                    confidence=0.0,
                )
            )
        elif arm == "zero_tax_floor":
            preds.append(
                ModelPrediction(
                    task_id=it.task_id,
                    arm=arm,
                    model_id="floor_zero_tax",
                    parsed_ok=True,
                    abstained=False,
                    predicted_tax_brl=Decimal("0.00"),
                    cited_rule_ids=[],
                    confidence=0.5,
                )
            )
        elif arm == "flag_everything":
            est = q_brl(it.transaction_value_brl * Decimal("0.25"))
            preds.append(
                ModelPrediction(
                    task_id=it.task_id,
                    arm=arm,
                    model_id="floor_flag_everything",
                    parsed_ok=True,
                    abstained=False,
                    predicted_tax_brl=est,
                    cited_rule_ids=[],
                    confidence=0.5,
                )
            )
        elif arm == "schema_only":
            # Passes valid XML schemas without detecting semantic fiscal defects (0 exposure on T5)
            pred_val = (
                Decimal("0.00")
                if it.family == "T5_nfse_audit"
                else q_brl(it.transaction_value_brl * Decimal("0.10"))
            )
            preds.append(
                ModelPrediction(
                    task_id=it.task_id,
                    arm=arm,
                    model_id="floor_schema_only",
                    parsed_ok=True,
                    abstained=False,
                    predicted_tax_brl=pred_val,
                    cited_rule_ids=[],
                    confidence=0.6,
                )
            )
        elif arm == "stale_law":
            stale_val, stale_rules = _predict_under_2025_law(it)
            preds.append(
                ModelPrediction(
                    task_id=it.task_id,
                    arm=arm,
                    model_id="floor_stale_law_2025",
                    parsed_ok=True,
                    abstained=False,
                    predicted_tax_brl=stale_val,
                    cited_rule_ids=stale_rules,
                    confidence=0.85,
                )
            )
        else:
            raise ValueError(f"Unknown floor arm: {arm}")
    return preds


def _predict_under_2025_law(it: TaskInstance) -> tuple[Decimal, list[str]]:
    """Run the 2025 pre-reform statutory engine regardless of `it.as_of`."""
    if it.family in ("T6_transition_calc", "T7_temporal_trajectories"):
        gt25, steps = evaluate_transition(
            it.facts, as_of=STALE_DATE, rate_schedule=it.rate_schedule
        )
        return Decimal(gt25["net_cash_payable_brl"]), [s.rule_id for s in steps]
    if it.family == "T4_iss_lc116":
        gt25, steps = evaluate_iss(it.facts, as_of=STALE_DATE)
        return Decimal(gt25["iss_brl"]), [s.rule_id for s in steps]
    if it.family == "T3_simples_nacional":
        gt25, steps = evaluate_simples(it.facts, as_of=STALE_DATE, rate_schedule=it.rate_schedule)
        return Decimal(gt25["total_tax_brl"]), [s.rule_id for s in steps]
    if it.family == "T2_fiscal_coding":
        gt25, steps = evaluate_fiscal_coding(it.facts, as_of=STALE_DATE)
        return Decimal(gt25["reference_tax_brl"]), [s.rule_id for s in steps]
    if it.family == "T1_ncm_rgi":
        # Pre-reform TIPI + PIS/COFINS only
        ipi = Decimal(str(it.ground_truth["ipi_rate"]))
        pc = (
            Decimal("0.0925")
            if it.ground_truth["pis_cofins_regime"] == "normal"
            else Decimal("0.00")
        )
        return q_brl(it.transaction_value_brl * (ipi + pc)), ["NCM_RGI_SH"]
    if it.family == "T5_nfse_audit":
        # Ignores post-2026 Grupo UB rules by auditing under 2025 law
        from contabench.rules.fiscal_coding import audit_nfse_document

        gt25, steps = audit_nfse_document(it.facts, as_of=STALE_DATE)
        return Decimal(gt25["tax_exposure_brl"]), [s.rule_id for s in steps]
    return Decimal(str(it.ground_truth["primary_tax_brl"])), [s.rule_id for s in it.proof_dag]
