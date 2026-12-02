"""Post-hoc confidence recalibration & value-aware Chow escalation fitted strictly on `val_cal`."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from contabench.eval.loss import FISCAL_PROFILES
from contabench.schema import ModelPrediction, TaskInstance

# A stated confidence of exactly 0 or 1 has no finite logit. Temperature scaling moves it inside
# the open interval by this amount. It is arithmetic of the fit, declared in CONTRACTS.md §4; the
# parser never clamps (DECISIONS.md D050, D058).
LOGIT_EPS = 1e-6
TEMPERATURE_GRID: tuple[float, ...] = tuple(step / 10.0 for step in range(5, 41))


@dataclass(frozen=True)
class CalibratedChowPolicy:
    """Frozen recalibration parameters & expected-error multiplier fitted on `val_cal`.

    The counts say what the fit read. `n_fit` answers carried an amount and a stated
    confidence; the rest were left out, never given a confidence (DECISIONS.md D058).
    """

    temperature: float
    error_loss_ratio: float  # Empirical E[asymmetric_loss / V | error] on val_cal
    cpa_cost_brl: Decimal
    profile_name: str
    n_fit: int = 0
    n_fit_errors: int = 0
    n_excluded_no_confidence: int = 0
    n_excluded_self_abstained: int = 0
    n_excluded_unparseable: int = 0

    def calibrate_prob(self, raw_confidence: float) -> float:
        p = min(1.0 - LOGIT_EPS, max(LOGIT_EPS, raw_confidence))
        logit = math.log(p / (1.0 - p))
        scaled = logit / max(0.05, self.temperature)
        return 1.0 / (1.0 + math.exp(-scaled))

    def should_escalate(self, raw_confidence: float, transaction_value_brl: Decimal) -> bool:
        """Generalized value-aware Chow rule: escalate iff E[asymmetric_loss] > c_CPA.

        Takes a stated confidence. An answer without one is escalated by the caller
        (`analysis.selective.chow_policy`); it never reaches this method.
        """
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
    """Grid-search temperature scaling on NLL over `val_cal` and estimate conditional error severity.

    The fit reads the rows of `analysis.selective.build_rows` and only those that carry an
    amount and a stated confidence, which are the answers the policy can decide on. A
    self-abstention has no amount, and an answer without a confidence, parsed or not, is
    escalated whatever the fit says; none of them is given a confidence of 0.5 and none enters
    the error severity. With no such answer the temperature is 1. With no wrong one the
    severity is 0 and the policy escalates nothing on confidence: no severity was observed, and
    none is assumed.
    """
    from contabench.analysis.selective import (
        ANSWERED,
        SELF_ABSTAINED,
        UNPARSEABLE,
        answered_loss_brl,
        build_rows,
    )

    profile = FISCAL_PROFILES[profile_name]
    rows = build_rows(val_items, val_preds)
    pairs: list[tuple[float, bool, float]] = []
    for row in rows:
        if row.state != ANSWERED or row.confidence is None:
            continue
        loss = answered_loss_brl(row, profile)
        assert loss is not None
        ratio = float(loss / row.value_brl) if row.value_brl > 0 else 0.0
        pairs.append((row.confidence, row.correct, ratio))

    # 1D grid search over temperature minimizing NLL (zero external dependencies)
    best_t = 1.0
    best_nll = float("inf")
    for t in TEMPERATURE_GRID if pairs else ():
        nll = 0.0
        for raw_c, hit, _ in pairs:
            c = min(1.0 - LOGIT_EPS, max(LOGIT_EPS, raw_c))
            logit = math.log(c / (1.0 - c)) / t
            q = 1.0 / (1.0 + math.exp(-logit))
            nll -= math.log(q if hit else (1.0 - q))
        if nll < best_nll:
            best_nll = nll
            best_t = t

    err_ratios = [r for _, hit, r in pairs if not hit]
    mean_err_ratio = (sum(err_ratios) / len(err_ratios)) if err_ratios else 0.0
    return CalibratedChowPolicy(
        temperature=best_t,
        error_loss_ratio=round(mean_err_ratio, 6),
        cpa_cost_brl=cpa_cost_brl,
        profile_name=profile_name,
        n_fit=len(pairs),
        n_fit_errors=len(err_ratios),
        n_excluded_no_confidence=sum(
            1 for row in rows if row.state == ANSWERED and row.confidence is None
        ),
        n_excluded_self_abstained=sum(1 for row in rows if row.state == SELF_ABSTAINED),
        n_excluded_unparseable=sum(1 for row in rows if row.state == UNPARSEABLE),
    )
