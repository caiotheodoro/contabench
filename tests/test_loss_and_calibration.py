"""Tests for statutory asymmetric fiscal loss, calibration, Chow escalation, temporal decomposition, and floors."""

from decimal import Decimal

from contabench.calibration.calibrator import fit_val_cal_policy
from contabench.eval.loss import (
    FISCAL_PROFILES,
    calibration_metrics,
    decompose_temporal_errors,
    fiscal_loss_brl,
    holm_bonferroni,
    score_predictions,
)
from contabench.generators.suite import generate_full_split
from contabench.harness.api_runner import parse_strict_json_prediction
from contabench.harness.floors import run_floor_arm


def test_asymmetric_fiscal_penalty_and_newsvendor_quantile() -> None:
    strict = FISCAL_PROFILES["audit_strict"]
    # Underpaying by R$ 100 costs R$ 175; overpaying by R$ 100 costs R$ 100
    assert fiscal_loss_brl(Decimal("900.00"), Decimal("1000.00"), strict) == Decimal("175.00")
    assert fiscal_loss_brl(Decimal("1100.00"), Decimal("1000.00"), strict) == Decimal("100.00")
    assert round(float(strict.newsvendor_quantile), 4) == 0.6364


def test_strict_json_parser_never_repairs_broken_output() -> None:
    bad = parse_strict_json_prediction("O imposto é R$ 120,00 aproximadamente", "t1", "arm0", "m1")
    assert bad.parsed_ok is False
    assert bad.predicted_tax_brl is None
    good = parse_strict_json_prediction(
        '```json\n{"primary_tax_brl": "120.50", "cited_rule_ids": ["LC123_ART18_FATOR_R"], "confidence": 0.9}\n```',
        "t1",
        "arm0",
        "m1",
    )
    assert good.parsed_ok is True
    assert good.predicted_tax_brl == Decimal("120.50")


def test_floor_sanity_and_stale_law_slp_detection() -> None:
    items, trajectories = generate_full_split("dev", seed=42, n_per_family=30)
    oracle_preds = run_floor_arm("oracle_engine", items)
    stale_preds = run_floor_arm("stale_law", items)
    zero_preds = run_floor_arm("zero_tax_floor", items)

    oracle_score = score_predictions(items, oracle_preds, "audit_strict", n_bootstrap=200)
    stale_score = score_predictions(items, stale_preds, "audit_strict", n_bootstrap=200)
    zero_score = score_predictions(items, zero_preds, "audit_strict", n_bootstrap=200)

    # Guard G-c: oracle strictly dominates trivial floors
    assert oracle_score["efl_bps"]["mean"] == 0.0
    assert stale_score["efl_bps"]["mean"] > 0.0
    assert zero_score["efl_bps"]["mean"] > stale_score["efl_bps"]["mean"]

    # Stale-law floor exhibits high SLP and 0.0 FFO on T7 null-flip controls!
    stale_t7 = decompose_temporal_errors(trajectories, {p.task_id: p for p in stale_preds})
    assert stale_t7["slp_rate"] > 0.50
    assert stale_t7["ffo_rate"] == 0.0


def test_val_cal_chow_policy_and_holm_and_calibration() -> None:
    val_items, _ = generate_full_split("val_cal", seed=137, n_per_family=20)
    stale_preds = run_floor_arm("stale_law", val_items)
    pol = fit_val_cal_policy(val_items, stale_preds, "audit_strict", Decimal("150.00"))
    # High transaction value escalates; tiny transaction value does not
    assert pol.should_escalate(0.60, Decimal("500000.00")) is True
    assert pol.should_escalate(0.95, Decimal("100.00")) is False

    cal = calibration_metrics([0.9, 0.9, 0.1, 0.1], [True, True, False, False], n_bins=2)
    assert cal["brier"] < 0.02
    assert holm_bonferroni([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]
