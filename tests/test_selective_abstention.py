"""Abstention, selective prediction, confidence parsing and loss-profile sign (DECISIONS D050).

Every answer here is scripted or simulated. No model output is scored and `test_frozen` is not
generated.
"""

from __future__ import annotations

import itertools
import json
import random
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from contabench.analysis import selective_planted as planted
from contabench.analysis.selective import (
    ANSWERED,
    CONFIDENCE_FAILURES,
    CONFIDENCE_STATUSES,
    SELF_ABSTAINED,
    UNPARSEABLE,
    SelectiveRow,
    always_escalate,
    answered_loss_brl,
    build_rows,
    calibration_of_reported,
    chow_policy,
    confidence_census,
    confidence_status,
    confidence_threshold,
    critical_gamma,
    evaluate_policy,
    fmt,
    hindsight_policy,
    kendall_tau_b,
    never_escalate,
    profile_loss_from_signs,
    public,
    risk_coverage,
    selective_report,
    sign_decomposition,
    slp_under_abstention,
)
from contabench.calibration.calibrator import fit_val_cal_policy
from contabench.eval.loss import (
    CPA_COST_GRID,
    FISCAL_PROFILES,
    decompose_temporal_errors,
    fiscal_loss_brl,
    score_predictions,
)
from contabench.generators.suite import generate_full_split
from contabench.harness.api_runner import parse_strict_json_prediction, strict_confidence
from contabench.harness.floors import run_floor_arm
from contabench.schema import ModelPrediction
from contabench.t7_design import era_held_window

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "data" / "manifests" / "selective_planted_effects.json"
STRICT = FISCAL_PROFILES["audit_strict"]
FLAT = FISCAL_PROFILES["symmetric_l1"]
CPA = Decimal("150.00")


@pytest.fixture(scope="module")
def dev():
    return generate_full_split("dev", seed=42, n_per_family=30)


def _row(
    i: int,
    error: str | None,
    confidence: float | None = None,
    value: str = "1000.00",
    truth: str = "100.00",
    cluster: str | None = None,
    state: str | None = None,
) -> SelectiveRow:
    return SelectiveRow(
        task_id=f"t{i}",
        cluster_id=cluster or f"c{i}",
        family="scripted",
        value_brl=Decimal(value),
        truth_brl=Decimal(truth),
        state=state or (SELF_ABSTAINED if error is None else ANSWERED),
        signed_error_brl=None if error is None else Decimal(error),
        confidence=confidence,
    )


def _answer(**fields) -> str:
    return json.dumps({"primary_tax_brl": "10.00", **fields})


# ---------------------------------------------------------------------------
# Confidence parsing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("value", [0, 1, 0.0, 1.0, 0.5, 0.999999])
def test_strict_confidence_keeps_a_number_between_zero_and_one(value) -> None:
    assert strict_confidence(value) == float(value)
    assert parse_strict_json_prediction(_answer(confidence=value), "t", "a", "m").confidence == (
        float(value)
    )


@pytest.mark.parametrize(
    ("literal", "status"),
    [
        ('"0.9"', "not_a_number"),
        ('"alta"', "not_a_number"),
        ("true", "not_a_number"),
        ("false", "not_a_number"),
        ("[0.9]", "not_a_number"),
        ('{"p": 0.9}', "not_a_number"),
        ("NaN", "non_finite"),
        ("Infinity", "non_finite"),
        ("-Infinity", "non_finite"),
        ("95", "out_of_range"),
        ("1.0000001", "out_of_range"),
        ("-0.1", "out_of_range"),
    ],
)
def test_a_malformed_confidence_makes_the_answer_unparseable(literal: str, status: str) -> None:
    raw = '{"primary_tax_brl": "10.00", "confidence": ' + literal + "}"
    pred = parse_strict_json_prediction(raw, "t", "a", "m")
    assert pred.parsed_ok is False
    assert pred.predicted_tax_brl is None and pred.confidence is None
    assert confidence_status(raw) == status
    assert status in CONFIDENCE_FAILURES
    # Nothing is clamped or coerced, and the fence changes nothing.
    assert confidence_status(f"```json\n{raw}\n```") == status
    # Scored as a zero declaration, like any unparseable answer.
    loss = fiscal_loss_brl(pred.predicted_tax_brl, Decimal("10.00"), STRICT, parsed_ok=False)
    assert loss == Decimal("17.5000")


def test_absent_and_null_confidence_keep_the_answer_without_a_confidence() -> None:
    for raw, status in ((_answer(), "absent"), (_answer(confidence=None), "null")):
        pred = parse_strict_json_prediction(raw, "t", "a", "m")
        assert pred.parsed_ok is True
        assert pred.predicted_tax_brl == Decimal("10.00")
        assert pred.confidence is None
        assert confidence_status(raw) == status


def test_confidence_failure_is_reported_only_when_it_is_the_sole_failure() -> None:
    assert confidence_status("not json") == "answer_unparseable"
    assert confidence_status("[1, 2]") == "answer_unparseable"
    assert confidence_status('{"confidence": 0.9}') == "answer_unparseable"
    assert confidence_status('{"primary_tax_brl": "x", "confidence": "0.9"}') == (
        "answer_unparseable"
    )
    assert confidence_status(_answer(abstain="false", confidence=95)) == "answer_unparseable"
    assert confidence_status(_answer(confidence=0.9)) == "reported"
    assert confidence_status(_answer(abstain=True, confidence=0.2)) == "reported"


def test_confidence_census_counts_every_status_once() -> None:
    raws = [
        _answer(confidence=0.9),
        _answer(),
        _answer(confidence=None),
        _answer(confidence="0.9"),
        '{"primary_tax_brl": "10.00", "confidence": NaN}',
        _answer(confidence=95),
        "nada",
    ]
    census = confidence_census(raws)
    assert tuple(census) == CONFIDENCE_STATUSES
    assert census == dict.fromkeys(CONFIDENCE_STATUSES, 1)
    assert confidence_census([]) == dict.fromkeys(CONFIDENCE_STATUSES, 0)


def _committed_raw_texts() -> list[str]:
    texts: list[str] = []
    for base in (ROOT / "results", ROOT / "data" / "withdrawn"):
        for path in sorted(base.rglob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if isinstance(row.get("raw_text"), str):
                    texts.append(row["raw_text"])
    return texts


def test_strict_confidence_changes_the_parse_of_no_committed_row() -> None:
    """The stricter reading (D050) is not a re-scoring: no committed or withdrawn answer has a
    confidence the old `float()` accepted and the new rule rejects."""
    texts = _committed_raw_texts()
    assert texts, "no committed raw answer found"
    census = confidence_census(texts)
    assert sum(census.values()) == len(texts)
    assert {status: census[status] for status in CONFIDENCE_FAILURES} == dict.fromkeys(
        CONFIDENCE_FAILURES, 0
    )


# ---------------------------------------------------------------------------
# Degenerate floors: never abstain, always abstain
# ---------------------------------------------------------------------------


def test_never_and_always_abstain_never_have_positive_nev(dev) -> None:
    items, _ = dev
    for arm in ("oracle_engine", "stale_law", "zero_tax_floor", "always_abstain"):
        rows = build_rows(items, run_floor_arm(arm, items))
        for profile in FISCAL_PROFILES.values():
            for cost in CPA_COST_GRID:
                for policy in (never_escalate, always_escalate):
                    result = evaluate_policy(rows, policy, profile, cost)
                    assert result["exact"]["nev_low"] <= 0
                    assert result["exact"]["nev_high"] <= 0
                    assert result["nev_positive"]["nev_above_zero"] is False


def test_never_abstain_on_the_oracle_is_free_and_always_abstain_costs_the_fee(dev) -> None:
    items, _ = dev
    rows = build_rows(items, run_floor_arm("oracle_engine", items))
    never = evaluate_policy(rows, never_escalate, STRICT, CPA)
    assert (never["exact"]["el_policy"], never["exact"]["nev_low"]) == (0, 0)
    assert never["n_reviewed"] == 0 and never["nev_identified"] is True
    always = evaluate_policy(rows, always_escalate, STRICT, CPA)
    assert always["exact"]["el_policy"] == Fraction(CPA)
    assert always["exact"]["nev_low"] == always["exact"]["nev_high"] == -Fraction(CPA)
    assert always["review_rate"] == "1.0000"


def test_always_abstain_floor_has_an_unidentified_never_abstain_reference(dev) -> None:
    """The floor arm drops every amount. `score_predictions` prices the dropped answers as zero
    declarations and reports NEV 0; here the reference is a range and so is the NEV."""
    items, _ = dev
    preds = run_floor_arm("always_abstain", items)
    rows = build_rows(items, preds)
    assert {row.state for row in rows} == {SELF_ABSTAINED}
    result = evaluate_policy(rows, never_escalate, STRICT, CPA)
    assert result["nev_identified"] is False
    assert result["n_self_abstained"] == len(items) and result["n_escalated_by_policy"] == 0
    assert result["exact"]["el_policy"] == Fraction(CPA)
    assert result["exact"]["el_never_low"] == 0
    assert result["exact"]["nev_low"] == -Fraction(CPA)
    # The scorer reports the same range (D068); before, it reported the high end as the NEV.
    scored = score_predictions(items, preds, "audit_strict", n_bootstrap=10)["nev"]
    assert scored == {"policy": "as_answered", **public(result)}
    assert (scored["nev_low_brl"], scored["nev_high_brl"]) == ("-150.0000", "0.0000")
    zero = score_predictions(
        items, run_floor_arm("zero_tax_floor", items), "audit_strict", n_bootstrap=10
    )["nev"]
    assert scored["el_never_abstain_high_brl"] == zero["el_policy_brl"]


def test_without_abstentions_the_reference_is_a_single_value(dev) -> None:
    items, _ = dev
    preds = run_floor_arm("stale_law", items)
    rows = build_rows(items, preds)
    for name, profile in FISCAL_PROFILES.items():
        result = evaluate_policy(rows, never_escalate, profile, CPA)
        scored = score_predictions(items, preds, name, n_bootstrap=10)["nev"]
        assert result["exact"]["el_never_low"] == result["exact"]["el_never_high"]
        assert scored == {"policy": "as_answered", **public(result)}
        assert scored["nev_identified"] is True
        assert scored["nev_low_brl"] == scored["nev_high_brl"]
        assert Decimal(scored["nev_low_brl"]) <= 0


def test_unparseable_answer_is_a_zero_declaration_and_abstention_has_no_error(dev) -> None:
    items, _ = dev
    taxed = next(it for it in items if Decimal(str(it.ground_truth["primary_tax_brl"])) > 0)
    truth = Decimal(str(taxed.ground_truth["primary_tax_brl"]))
    bad = parse_strict_json_prediction("R$ 10", taxed.task_id, "a", "m")
    (row,) = build_rows([taxed], [bad])
    assert (row.state, row.signed_error_brl, row.confidence) == (UNPARSEABLE, -truth, None)
    assert answered_loss_brl(row, STRICT) == STRICT.c_under * truth
    assert row.correct is False
    abst = parse_strict_json_prediction(
        _answer(abstain=True, confidence=0.4), taxed.task_id, "a", "m"
    )
    (row,) = build_rows([taxed], [abst])
    assert (row.state, row.signed_error_brl, row.confidence) == (SELF_ABSTAINED, None, None)
    assert answered_loss_brl(row, STRICT) is None
    with pytest.raises(ValueError, match="no prediction"):
        build_rows([taxed], [])
    with pytest.raises(ValueError, match="two predictions"):
        build_rows([taxed], [bad, bad])


# ---------------------------------------------------------------------------
# Policies, missing confidence, the NEV test
# ---------------------------------------------------------------------------


def test_missing_confidence_is_escalated_and_never_imputed() -> None:
    rows = [_row(0, "-80.00", None), _row(1, "0.00", 0.9), _row(2, "0.00", 0.2)]
    policy = confidence_threshold(0.5)
    assert [policy(row) for row in rows] == [True, False, True]
    assert [chow_policy(lambda conf, value: False)(row) for row in rows] == [True, False, False]
    calibration = calibration_of_reported(rows)
    assert calibration["n_with_confidence"] == 2
    assert calibration["n_answered_without_confidence"] == 1
    assert calibration_of_reported([rows[0]])["metrics"] is None


def test_nev_test_needs_both_trivial_policies_beaten() -> None:
    # 40 clusters; one costly wrong answer with low confidence in each, three right answers.
    rows: list[SelectiveRow] = []
    for c in range(40):
        rows.append(_row(4 * c, "-2000.00", 0.1, "50000.00", "5000.00", f"c{c}"))
        rows.extend(_row(4 * c + k, "0.00", 0.9, cluster=f"c{c}") for k in (1, 2, 3))
    good = evaluate_policy(rows, confidence_threshold(0.5), STRICT, CPA)
    assert good["exact"]["nev_low"] == good["exact"]["nev_high"] == Fraction(CPA) * 3 / 4
    assert good["nev_positive"]["nev_above_zero"] is True
    assert good["nev_positive"]["p_intersection_union"] == max(
        good["nev_positive"]["vs_never_abstain"]["p_one_sided"],
        good["nev_positive"]["vs_always_abstain"]["p_one_sided"],
    )
    # Inverted confidence: review the right answers, file the wrong one.
    inverted = [
        SelectiveRow(
            r.task_id,
            r.cluster_id,
            r.family,
            r.value_brl,
            r.truth_brl,
            r.state,
            r.signed_error_brl,
            1 - r.confidence,
        )
        for r in rows
    ]
    bad = evaluate_policy(inverted, confidence_threshold(0.5), STRICT, CPA)
    assert bad["exact"]["nev_low"] < 0
    assert bad["nev_positive"]["nev_above_zero"] is False
    # The hindsight policy is the best any confidence can do.
    best = evaluate_policy(rows, hindsight_policy(STRICT, CPA), STRICT, CPA)
    assert best["exact"]["el_policy"] <= good["exact"]["el_policy"]
    # One cluster: no test, and the point value is still reported.
    single = evaluate_policy(
        [_row(i, "-500.00", 0.1, cluster="c") for i in range(3)], always_escalate, STRICT, CPA
    )
    assert single["nev_positive"] is None
    assert "exact" not in public(single)
    with pytest.raises(ValueError):
        evaluate_policy([], never_escalate, STRICT, CPA)


def test_self_abstention_is_reviewed_whatever_the_policy_and_widens_the_nev() -> None:
    rows = [_row(0, None), _row(1, "0.00", 0.9), _row(2, "-10.00", 0.9)]
    result = evaluate_policy(rows, never_escalate, STRICT, CPA)
    assert result["n_reviewed"] == 1 and result["n_escalated_by_policy"] == 0
    assert result["exact"]["el_policy"] == (Fraction(CPA) + Fraction("17.5")) / 3
    assert result["exact"]["el_never_low"] == Fraction("17.5") / 3
    assert result["exact"]["el_never_high"] == (Fraction(175) + Fraction("17.5")) / 3
    assert result["exact"]["nev_low"] < result["exact"]["nev_high"]
    assert result["nev_identified"] is False


# ---------------------------------------------------------------------------
# Risk-coverage
# ---------------------------------------------------------------------------


def test_risk_coverage_is_a_function_of_the_set_of_rows() -> None:
    rng = random.Random(3)
    rows = [
        _row(i, rng.choice(["0.00", "-40.00", "25.00", "-100.00"]), rng.choice([0.2, 0.5, 0.9]))
        for i in range(12)
    ]
    rows.append(_row(12, "-70.00", None))
    rows.append(_row(13, None))
    base = risk_coverage(rows, STRICT)["exact"]
    for _ in range(5):
        rng.shuffle(rows)
        assert risk_coverage(rows, STRICT)["exact"] == base
    out = risk_coverage(rows, STRICT)
    assert (out["n_answers"], out["n_excluded_self_abstained"], out["n_without_confidence"]) == (
        13,
        1,
        1,
    )


def test_risk_coverage_ties_are_the_mean_over_every_order() -> None:
    rows = [
        _row(0, "-40.00", 0.9),
        _row(1, "0.00", 0.5),
        _row(2, "-100.00", 0.5),
        _row(3, "30.00", 0.5),
        _row(4, "-10.00", None),
    ]
    losses = [Fraction(answered_loss_brl(row, STRICT)) for row in rows]
    total = Fraction(0)
    orders = list(itertools.permutations((1, 2, 3)))
    for order in orders:
        sequence = [losses[0], *(losses[i] for i in order), losses[4]]
        total += sum(sum(sequence[:k], Fraction(0)) / k for k in range(1, 6)) / 5
    assert risk_coverage(rows, STRICT, in_bps=False)["exact"]["aurc"] == total / len(orders)


def test_risk_coverage_constant_perfect_and_empty() -> None:
    errors = ["0.00", "-40.00", "25.00", "-100.00", "0.00", "60.00"]
    constant = risk_coverage([_row(i, e, 0.7) for i, e in enumerate(errors)], STRICT)["exact"]
    assert constant["aurc"] == constant["random_aurc"]
    none = risk_coverage([_row(i, e, None) for i, e in enumerate(errors)], STRICT)["exact"]
    assert none["aurc"] == constant["aurc"]
    ranked = sorted(errors, key=lambda e: answered_loss_brl(_row(0, e), STRICT))
    perfect = risk_coverage([_row(i, e, 1 - i / 10) for i, e in enumerate(ranked)], STRICT)
    assert perfect["exact"]["aurc"] == perfect["exact"]["oracle_aurc"]
    assert perfect["e_aurc"] == "0.0000"
    assert perfect["exact"]["oracle_aurc"] < constant["aurc"]
    worst = risk_coverage([_row(i, e, i / 10) for i, e in enumerate(ranked)], STRICT)["exact"]
    assert worst["aurc"] > constant["aurc"]
    empty = risk_coverage([_row(0, None)], STRICT)
    assert empty["aurc"] is None and empty["n_answers"] == 0


# ---------------------------------------------------------------------------
# Sign of the error and asymmetry of the profiles
# ---------------------------------------------------------------------------


def _mirror(rows: list[SelectiveRow]) -> list[SelectiveRow]:
    return [
        SelectiveRow(
            r.task_id,
            r.cluster_id,
            r.family,
            r.value_brl,
            r.truth_brl,
            r.state,
            None if r.signed_error_brl is None else -r.signed_error_brl,
            r.confidence,
        )
        for r in rows
    ]


def _scripted_rows() -> list[SelectiveRow]:
    rng = random.Random(7)
    rows = []
    for i in range(60):
        kind = rng.choice(["under", "under", "over", "exact", "abstain"])
        value = Decimal(rng.randrange(100_000, 90_000_000)) / 100
        truth = (value * Decimal("0.12")).quantize(Decimal("0.01"))
        size = (truth * Decimal(rng.randrange(1, 100)) / 100).quantize(Decimal("0.01"))
        error = {"under": -size, "over": size, "exact": Decimal("0.00"), "abstain": None}[kind]
        rows.append(_row(i, None if error is None else str(error), 0.5, str(value), str(truth)))
    return rows


def test_each_profile_charges_the_two_directions_at_its_own_rates() -> None:
    under, over = _row(0, "-100.00"), _row(1, "100.00")
    for profile in FISCAL_PROFILES.values():
        assert answered_loss_brl(under, profile) == profile.c_under * 100
        assert answered_loss_brl(over, profile) == profile.c_over * 100
        assert answered_loss_brl(_row(2, "0.00"), profile) == 0
        # Every statutory profile charges underpayment at least as much as overpayment.
        assert profile.c_under >= profile.c_over
    assert answered_loss_brl(under, STRICT) == Decimal("175.0000")
    assert answered_loss_brl(over, STRICT) == Decimal("100.0000")
    assert answered_loss_brl(under, FLAT) == answered_loss_brl(over, FLAT)


def test_mirroring_the_errors_swaps_the_two_totals() -> None:
    rows = _scripted_rows()
    signs, mirrored = sign_decomposition(rows), sign_decomposition(_mirror(rows))
    assert signs["n_under"] > 0 and signs["n_over"] > 0 and signs["n_self_abstained"] > 0
    assert (signs["n_under"], signs["n_over"]) == (mirrored["n_over"], mirrored["n_under"])
    assert (signs["under_brl"], signs["over_brl"]) == (mirrored["over_brl"], mirrored["under_brl"])
    assert signs["n_exact"] == mirrored["n_exact"]
    flat_a = profile_loss_from_signs(signs, FLAT, CPA)
    flat_b = profile_loss_from_signs(mirrored, FLAT, CPA)
    assert flat_a == flat_b
    # Under an asymmetric profile the mirror image has a different loss, by exactly
    # (c_under - c_over) times the difference of the two totals.
    strict_a = profile_loss_from_signs(signs, STRICT, CPA)["mean_brl"]
    strict_b = profile_loss_from_signs(mirrored, STRICT, CPA)["mean_brl"]
    gap = Fraction(Decimal(signs["under_brl"]) - Decimal(signs["over_brl"]))
    assert strict_a - strict_b == Fraction(STRICT.c_under - STRICT.c_over) * gap / len(rows)


def test_loss_rebuilt_from_the_two_totals_equals_the_item_by_item_loss() -> None:
    rows = _scripted_rows()
    signs = sign_decomposition(rows)
    for profile in FISCAL_PROFILES.values():
        for cost in CPA_COST_GRID:
            direct_brl = direct_bps = Fraction(0)
            for row in rows:
                loss = answered_loss_brl(row, profile)
                loss = cost if loss is None else loss
                direct_brl += Fraction(loss)
                direct_bps += Fraction(loss) * 10_000 / Fraction(row.value_brl)
            rebuilt = profile_loss_from_signs(signs, profile, cost)
            assert rebuilt["mean_brl"] == direct_brl / len(rows)
            assert rebuilt["efl_bps"] == direct_bps / len(rows)
    fixed = STRICT.model_copy(update={"c_fixed": Decimal("10.00")})
    with pytest.raises(ValueError, match="fixed charge"):
        profile_loss_from_signs(signs, fixed, CPA)


def test_critical_gamma_is_where_two_arms_swap_rank() -> None:
    # A underpays 100 on each item, B overpays 150: equal loss at c_under / c_over = 1.5.
    arm_a = sign_decomposition([_row(i, "-100.00") for i in range(4)])
    arm_b = sign_decomposition([_row(i, "150.00") for i in range(4)])
    crossing = critical_gamma(arm_a, arm_b)
    assert crossing["gamma_exact"] == "3/2" and crossing["gamma"] == "1.500000"
    assert crossing["a_better_below"] is True
    assert critical_gamma(arm_b, arm_a)["a_better_below"] is False
    order = {}
    for name, profile in FISCAL_PROFILES.items():
        loss_a = profile_loss_from_signs(arm_a, profile, CPA)["efl_bps"]
        loss_b = profile_loss_from_signs(arm_b, profile, CPA)["efl_bps"]
        order[name] = loss_a < loss_b
        assert order[name] == (
            Fraction(profile.c_under) / Fraction(profile.c_over) < Fraction(3, 2)
        )
    # The rank of the two arms is not the same under every registered profile.
    assert order["symmetric_l1"] is True and order["audit_strict"] is False
    assert len(set(order.values())) == 2
    # No crossing: one arm dominates, equal underpayment, or an arm abstains.
    better = sign_decomposition([_row(i, "-10.00") for i in range(4)])
    assert critical_gamma(better, arm_a)["gamma"] is None
    assert critical_gamma(arm_a, arm_a)["gamma"] is None
    abstains = sign_decomposition([_row(i, None) for i in range(4)])
    assert critical_gamma(arm_a, abstains)["gamma"] is None
    with pytest.raises(ValueError):
        critical_gamma(arm_a, sign_decomposition([_row(0, "1.00")]))


def test_unparseable_on_zero_gold_is_counted_as_costless() -> None:
    rows = [
        _row(0, "0.00", truth="0.00", state=UNPARSEABLE),
        _row(1, "-100.00", state=UNPARSEABLE),
    ]
    signs = sign_decomposition(rows)
    assert (signs["n_unparseable"], signs["n_unparseable_on_zero_gold"]) == (2, 1)
    assert (signs["n_under"], signs["n_exact"]) == (1, 1)


def test_kendall_tau_and_fixed_point_text() -> None:
    assert kendall_tau_b([1, 2, 3, 4], [1, 2, 3, 4]) == 1.0
    assert kendall_tau_b([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0
    assert kendall_tau_b([1, 1, 1], [1, 2, 3]) is None
    assert fmt(Fraction(1, 3)) == "0.3333"
    assert fmt(Fraction(-1, 100000)) == "0.0000"
    assert fmt(Decimal("-150")) == "-150.0000"
    assert fmt(Fraction(1, 8), 2) == "0.12"  # half-even
    assert fmt(None) is None


# ---------------------------------------------------------------------------
# T7: stale-law persistence under abstention
# ---------------------------------------------------------------------------


def _scripted(task_id: str, value: Decimal | None, **kw) -> ModelPrediction:
    return ModelPrediction(
        task_id=task_id, arm="scripted", model_id="scripted", predicted_tax_brl=value, **kw
    )


def _gold(item) -> Decimal:
    return Decimal(str(item.ground_truth["primary_tax_brl"]))


def _treated(trajectories):
    return [
        tr for tr in trajectories if not tr.is_null_flip_control and era_held_window(tr) is None
    ]


def test_slp_on_scripted_policies_oracle_stale_anticipate(dev) -> None:
    items, trajectories = dev
    by_id = lambda preds: {p.task_id: p for p in preds}  # noqa: E731
    oracle = slp_under_abstention(trajectories, by_id(run_floor_arm("oracle_engine", items)))
    assert (oracle["slp_count"], oracle["rfl_count"]) == (0, 0)
    assert oracle["slp_minus_rfl"] == "0.0000"
    assert oracle["post_2025"]["shifted"] > 0 and oracle["at_2025"]["shifted"] > 0
    # 2026 carries the 2025 amount, so it is not a date at which staleness can show.
    assert oracle["post_2025"]["shifted"] < oracle["post_2025"]["n"]

    stale = slp_under_abstention(trajectories, by_id(run_floor_arm("stale_law", items)))
    assert stale["slp_count"] == stale["post_2025"]["shifted"]
    assert stale["slp_rate_answered"] == stale["slp_rate_low"] == stale["slp_rate_high"] == "1.0000"
    assert stale["rfl_count"] == 0 and stale["slp_minus_rfl"] == "1.0000"
    # The legacy rate divides by every post-2025 answer and so cannot reach 1.
    assert Decimal(stale["slp_rate_legacy"]) < 1

    anticipate = []
    for tr in _treated(trajectories):
        last = max(tr.items, key=lambda it: it.as_of)
        anticipate.extend(_scripted(it.task_id, _gold(last)) for it in tr.items)
    early = slp_under_abstention(trajectories, by_id(anticipate))
    assert early["rfl_count"] == early["at_2025"]["shifted"]
    assert early["rfl_rate_answered"] == "1.0000"
    assert early["slp_count"] == 0 and early["slp_minus_rfl"] == "-1.0000"


def test_slp_abstention_is_set_apart_from_wrong_answers(dev) -> None:
    items, trajectories = dev
    preds = {p.task_id: p for p in run_floor_arm("always_abstain", items)}
    out = slp_under_abstention(trajectories, preds)
    shifted = out["post_2025"]["shifted"]
    assert out["post_2025"]["abstained"] == shifted and out["post_2025"]["answered"] == 0
    assert out["slp_rate_answered"] is None and out["slp_minus_rfl"] is None
    assert (out["slp_rate_low"], out["slp_rate_high"]) == ("0.0000", "1.0000")
    assert out["sef_count_answered_shifted"] == 0
    # The scorer's decomposition counted every abstention as a wrong answer of another kind.
    # Since D068 it sets them apart as well, and both count the same stale events.
    legacy = decompose_temporal_errors(trajectories, preds)
    assert legacy["sef_count"] == 0 and legacy["slp_count"] == out["slp_count"] == 0
    assert legacy["n_post_shift_abstained"] == legacy["n_post_shift"] == out["post_2025"]["n"]

    unparsed = {
        it.task_id: parse_strict_json_prediction("?", it.task_id, "a", "m")
        for tr in _treated(trajectories)
        for it in tr.items
    }
    out = slp_under_abstention(trajectories, unparsed)
    assert out["post_2025"]["unparseable"] == shifted
    assert (out["slp_count"], out["slp_rate_high"]) == (0, "1.0000")
    out = slp_under_abstention(trajectories, {})
    assert out["post_2025"]["missing"] == shifted and out["slp_rate_answered"] is None


@pytest.mark.parametrize(("p_stale", "p_abstain"), [(0.0, 0.5), (0.4, 0.0), (0.4, 0.5), (1.0, 0.5)])
def test_planted_stale_rate_is_recovered_and_bracketed(dev, p_stale, p_abstain) -> None:
    """A scripted answerer is stale on a planted share of shifted dates and abstains on a planted
    share. The rate over answers equals the planted count over answers, and the low/high range
    contains the rate it would have had with no abstention."""
    _, trajectories = dev
    rng = random.Random(f"{p_stale}|{p_abstain}")
    preds: dict[str, ModelPrediction] = {}
    shifted = latent_stale = seen_stale = answered = 0
    for tr in _treated(trajectories):
        first = next(it for it in tr.items if it.as_of.year == 2025)
        for it in tr.items:
            can_be_stale = it.as_of.year >= 2026 and abs(_gold(it) - _gold(first)) > Decimal("0.05")
            is_stale = can_be_stale and rng.random() < p_stale
            abstains = rng.random() < p_abstain
            shifted += can_be_stale
            latent_stale += is_stale
            if abstains:
                preds[it.task_id] = _scripted(it.task_id, None, abstained=True)
            else:
                answered += can_be_stale
                seen_stale += is_stale
                preds[it.task_id] = _scripted(it.task_id, _gold(first) if is_stale else _gold(it))
    out = slp_under_abstention(trajectories, preds)
    assert out["post_2025"]["shifted"] == shifted
    assert out["post_2025"]["answered"] == answered
    assert out["post_2025"]["abstained"] == shifted - answered
    assert out["slp_count"] == seen_stale
    assert out["rfl_count"] == 0
    if answered:
        assert out["slp_rate_answered"] == fmt(Fraction(seen_stale, answered))
    latent = Fraction(latent_stale, shifted)
    assert Fraction(out["slp_rate_low"]) - Fraction(1, 10_000) <= latent
    assert latent <= Fraction(out["slp_rate_high"]) + Fraction(1, 10_000)
    if p_abstain == 0.0:
        assert out["slp_rate_low"] == out["slp_rate_high"] == out["slp_rate_answered"]


# ---------------------------------------------------------------------------
# The whole report, on scripted answers
# ---------------------------------------------------------------------------


def test_report_covers_every_profile_fee_and_floor(dev) -> None:
    items, trajectories = dev
    preds = run_floor_arm("stale_law", items)
    chow = fit_val_cal_policy(items, preds, "audit_strict", CPA)
    report = selective_report(
        items,
        preds,
        FISCAL_PROFILES,
        CPA_COST_GRID,
        trajectories,
        extra_policies={"chow": chow_policy(chow.should_escalate)},
    )
    json.dumps(report)  # nothing exact or non-serialisable leaks out
    assert set(report["profiles"]) == set(FISCAL_PROFILES)
    assert report["confidence_census"] is None and report["n_raw_texts"] == 0
    for name, block in report["profiles"].items():
        assert set(block["by_cpa_cost_brl"]) == {str(c) for c in CPA_COST_GRID}
        for cost, cell in block["by_cpa_cost_brl"].items():
            policies = cell["policies"]
            assert {"never_abstain", "always_abstain", "hindsight", "chow"} <= set(policies)
            assert policies["always_abstain"]["el_policy_brl"] == fmt(Decimal(cost))
            assert policies["never_abstain"]["el_policy_brl"] == cell["as_answered_mean_brl"]
            assert policies["never_abstain"]["nev_positive"]["nev_above_zero"] is False
            assert policies["always_abstain"]["nev_positive"]["nev_above_zero"] is False
            best = Decimal(policies["hindsight"]["el_policy_brl"])
            assert all(best <= Decimal(p["el_policy_brl"]) for p in policies.values()), name
    assert report["t7_slp"]["slp_rate_answered"] == "1.0000"
    assert selective_report(items, preds, {}, [])["t7_slp"] is None


# ---------------------------------------------------------------------------
# Planted-effect artifact
# ---------------------------------------------------------------------------


def _artifact() -> dict:
    return json.loads(ARTIFACT.read_text(encoding="utf-8"))


def test_planted_simulation_is_deterministic_and_plants_what_it_says() -> None:
    key = "sign|under_share=1.0"
    assert planted.run_cell(key, reps=3) == planted.run_cell(key, reps=3)
    rows = planted.simulate_rows(planted.cell_rng(1, "x"), 0.3, 1.0, 1.0, 0.25, 0.25)
    assert len(rows) == planted.N_CLUSTERS * planted.ITEMS_PER_CLUSTER
    assert all(r.signed_error_brl <= 0 for r in rows if r.signed_error_brl is not None)
    answered = [r for r in rows if r.state == ANSWERED and r.confidence is not None]
    assert all((r.confidence < 0.5) == (r.signed_error_brl != 0) for r in answered)
    assert any(r.state == SELF_ABSTAINED for r in rows)
    assert any(r.state == ANSWERED and r.confidence is None for r in rows)
    assert all(r.truth_brl == (r.value_brl * planted.TAX_RATE).quantize(planted.CENT) for r in rows)


def test_planted_artifact_recomputes() -> None:
    artifact = _artifact()
    assert (artifact["seed"], artifact["reps"]) == (planted.SEED, planted.REPS)
    assert list(artifact["cells"]) == list(planted.cells())
    assert artifact["model"]["cpa_cost_brl"] == str(planted.CPA_COST_BRL)
    assert artifact["model"]["profile"] == planted.PROFILE
    # Two cells are recomputed here; `make selective-planted` rebuilds the whole file.
    for key in ("sign|under_share=0.25", "aurc|informative=0.5"):
        assert planted.run_cell(key) == artifact["cells"][key], key


def test_planted_effects_come_out_as_planted() -> None:
    cells = _artifact()["cells"]
    # Degenerate policies: never above zero, as a point value or by the test.
    for name in ("never_abstain", "always_abstain"):
        for rate in (0.05, 0.3):
            cell = cells[f"nev|{name}|error_rate={rate}"]
            assert cell["nev_low_point_above_zero"] == 0.0
            assert cell["nev_test_above_zero"] == 0.0
            assert cell["mean_review_rate"] == (0.0 if name == "never_abstain" else 1.0)
    for rate in (0.05, 0.3):
        null = cells[f"nev|threshold|error_rate={rate}|informative=0.0"]
        full = cells[f"nev|threshold|error_rate={rate}|informative=1.0"]
        best = cells[f"nev|hindsight|error_rate={rate}"]
        # A confidence that carries no information: the test stays at or below its level.
        assert null["nev_test_above_zero"] <= 0.05
        assert full["nev_test_above_zero"] > null["nev_test_above_zero"]
        assert best["nev_low_point_above_zero"] >= full["nev_low_point_above_zero"]
    assert cells["nev|threshold|error_rate=0.3|informative=1.0"]["nev_test_above_zero"] >= 0.8
    # No confidence at all: every answer is reviewed and the policy is always-abstain.
    silent = cells["nev|threshold|error_rate=0.3|informative=1.0|missing_confidence=1.0"]
    assert silent["mean_review_rate"] == 1.0 and silent["nev_test_above_zero"] == 0.0
    for share in (0.1, 0.5):
        cell = cells[f"nev|threshold|error_rate=0.3|informative=1.0|self_abstain={share}"]
        assert cell["nev_identified"] == 0.0
    # Direction of the error: recovered share, and the loss ratio between its two ends.
    for share in (0.0, 0.25, 0.5, 0.75, 1.0):
        cell = cells[f"sign|under_share={share}"]
        assert abs(cell["under_share_of_wrong_answers"] - share) <= 0.01
    ratios = [
        cells[f"sign|under_share={s}"]["mean_audit_strict_over_symmetric_loss"]
        for s in (0.0, 0.25, 0.5, 0.75, 1.0)
    ]
    assert ratios[0] == 1.0 and ratios[-1] == 1.75 and ratios == sorted(ratios)
    # Ranking by confidence.
    flat, half, sharp = (cells[f"aurc|informative={v}"] for v in (0.0, 0.5, 1.0))
    assert 0.4 <= flat["aurc_below_random"] <= 0.6
    assert half["aurc_below_random"] >= 0.95 and sharp["aurc_below_random"] == 1.0
    assert (
        sharp["mean_excess_over_oracle_as_share_of_random_gap"]
        < half["mean_excess_over_oracle_as_share_of_random_gap"]
        < flat["mean_excess_over_oracle_as_share_of_random_gap"]
    )
