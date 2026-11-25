"""Post-hoc confidence recalibration & value-aware Chow escalation fitted strictly on `val_cal`."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from contabench.eval.loss import FISCAL_PROFILES, fiscal_loss_brl
from contabench.schema import ModelPrediction, TaskInstance


@dataclass(frozen=True)
class CalibratedChowPolicy:
    """Frozen recalibration parameters & expected-error multiplier fitted on `val_cal`."""

    temperature: float
    error_loss_ratio: float  # Empirical E[asymmetric_loss / V | error] on val_cal
    cpa_cost_brl: Decimal
    profile_name: str

    def calibrate_prob(self, raw_confidence: float) -> float:
        p = min(1.0 - 1e-6, max(1e-6, raw_confidence))
        logit = math.log(p / (1.0 - p))
        scaled = logit / max(0.05, self.temperature)
        return 1.0 / (1.0 + math.exp(-scaled))

    def should_escalate(self, raw_confidence: float, transaction_value_brl: Decimal) -> bool:
        """Generalized value-aware Chow rule: escalate iff E[asymmetric_loss] > c_CPA."""
        p_correct = self.calibrate_prob(raw_confidence)
        p_err = 1.0 - p_correct
        expected_brl_loss = p_err * self.error_loss_ratio * float(transaction_value_brl)
        return expected_brl_loss > float(self.cpa_cost_brl)


def fit_val_cal_policy(
    val_items: Sequence[TaskInstance],
    val_preds: Sequence[ModelPrediction],
    profile_name: str = "audit_strict",
    cpa_cost_brl: Decimal = Decimal("150.00"),
) -> CalibratedChowPolicy:
    """Grid-search temperature scaling on NLL over `val_cal` and estimate conditional error severity."""
    profile = FISCAL_PROFILES[profile_name]
    pred_map = {p.task_id: p for p in val_preds}
    pairs: list[tuple[float, bool, float]] = []
    for it in val_items:
        p = pred_map[it.task_id]
        truth = Decimal(str(it.ground_truth["primary_tax_brl"]))
        hit = (
            p.parsed_ok
            and p.predicted_tax_brl is not None
            and abs(p.predicted_tax_brl - truth) <= Decimal("0.05")
        )
        loss = fiscal_loss_brl(
            p.predicted_tax_brl, truth, profile, abstained=False, parsed_ok=p.parsed_ok
        )
        ratio = float(loss / it.transaction_value_brl) if it.transaction_value_brl > 0 else 0.0
        pairs.append((p.confidence if p.confidence is not None else 0.5, hit, ratio))

    # 1D grid search over temperature minimizing NLL (zero external dependencies)
    best_t = 1.0
    best_nll = float("inf")
    for step in range(5, 41):
        t = step / 10.0
        nll = 0.0
        for raw_c, hit, _ in pairs:
            c = min(1.0 - 1e-6, max(1e-6, raw_c))
            logit = math.log(c / (1.0 - c)) / t
            q = 1.0 / (1.0 + math.exp(-logit))
            nll -= math.log(q if hit else (1.0 - q))
        if nll < best_nll:
            best_nll = nll
            best_t = t

    err_ratios = [r for _, hit, r in pairs if not hit]
    mean_err_ratio = (sum(err_ratios) / len(err_ratios)) if err_ratios else 0.15
    return CalibratedChowPolicy(
        temperature=best_t,
        error_loss_ratio=round(mean_err_ratio, 6),
        cpa_cost_brl=cpa_cost_brl,
        profile_name=profile_name,
    )
