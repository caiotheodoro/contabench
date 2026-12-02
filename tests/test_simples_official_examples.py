"""T3 engine against the worked examples in RFB's own Simples Nacional Q&A.

Source: "Perguntas e Respostas Simples Nacional" (PerguntaoSN.pdf, www8.receita.fazenda.gov.br),
SHA-256 08667b6c34527f12bce5db5391b377e3ed84f8dff6ba37b142427bb05a50d73f, fetched 2026-11-25.
Each case names the question it comes from. These are the only numeric examples in that document
that reach an amount or a bracket; none covers Fator R arithmetic, Anexo IV CPP, the sublimite
split, or revenue segregation.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from contabench.rules.simples import evaluate_simples
from contabench.rules.simples_annexes import dated_annex
from contabench.rules.tables import SIMPLES_TABLES

AS_OF = date(2026, 7, 15)


def test_q5_3_1_anexo_i_das() -> None:
    """Q 5.3.1: Anexo I, RBT12 R$ 220.000, month revenue R$ 25.000 -> 4,60% -> R$ 1.150,00."""
    out, _ = evaluate_simples(
        {"base_annex": "I", "rbt12_brl": "220000.00", "rpa_total_brl": "25000.00"}, as_of=AS_OF
    )
    assert out["faixa"] == 2
    assert Decimal(out["effective_rate"]) == Decimal("0.046000")
    assert Decimal(out["das_brl"]) == Decimal("1150.00")


def test_q5_3_1_anexo_ii_bracket() -> None:
    """Q 5.3.1 step 2: RBT12 R$ 825.000 in Anexo II -> nominal 11,20%, deduction R$ 22.500,00."""
    bracket = next(b for b in SIMPLES_TABLES["II"] if Decimal("825000") <= b.upper_rbt12)
    assert bracket.aliq_nom == Decimal("0.1120")
    assert bracket.pd == Decimal("22500.00")


@pytest.mark.parametrize(
    ("months_active", "prior_sum", "rpa", "rbt12", "faixa"),
    [
        (1, "0.00", "9000.00", "108000.00", 1),  # Q 5.4.1 example 1
        (2, "9000.00", "40000.00", "108000.00", 1),  # example 2
        (3, "49000.00", "6000.00", "294000.00", 2),  # example 3
        (4, "60000.00", "50000.00", "240000.00", 2),  # example 4 (two zero months)
    ],
)
def test_q5_4_1_start_of_activity(
    months_active: int, prior_sum: str, rpa: str, rbt12: str, faixa: int
) -> None:
    """Q 5.4.1 (rule through 2026): proportional RBT12 in the first months of activity."""
    out, _ = evaluate_simples(
        {
            "base_annex": "I",
            "rbt12_brl": "0.00",
            "months_active": months_active,
            "prior_revenue_sum_brl": prior_sum,
            "rpa_total_brl": rpa,
        },
        as_of=AS_OF,
    )
    assert Decimal(out["rbt12_used_brl"]) == Decimal(rbt12)
    assert out["faixa"] == faixa


@pytest.mark.parametrize(
    ("history", "rpa", "rbt12"),
    [
        (["8000.00", "7000.00"], "9000.00", "96000.00"),  # Q 5.4.2, third month (PA 05/2027)
        (["8000.00", "7000.00", "9000.00"], "5000.00", "90000.00"),  # fourth month (PA 06/2027)
    ],
)
def test_q5_4_2_start_of_activity_from_2027(history: list[str], rpa: str, rbt12: str) -> None:
    """Q 5.4.2: the proportional RBT12 leaves out the month before the assessment month."""
    out, steps = evaluate_simples(
        {
            "base_annex": "I",
            "months_active": len(history) + 1,
            "monthly_revenue_history_brl": history,
            "rpa_total_brl": rpa,
        },
        as_of=date(2027, 6, 15),
    )
    assert Decimal(out["rbt12_used_brl"]) == Decimal(rbt12)
    assert steps[0].rule_id == "RFB_PR_SN_START_OF_ACTIVITY_2027"


@pytest.mark.parametrize(("history", "rpa"), [([], "40000.00"), (["40000.00"], "45000.00")])
def test_q5_4_2_first_two_months_use_the_first_bracket(history: list[str], rpa: str) -> None:
    """Q 5.4.2: "RBT12p = Não há" in months 1 and 2; the first bracket's rate applies.

    The amounts are ours: under the rule through 2026 they would annualise to R$ 480.000, the
    third bracket, so the first bracket here can only come from the 2027 rule.
    """
    out, steps = evaluate_simples(
        {
            "base_annex": "I",
            "months_active": len(history) + 1,
            "monthly_revenue_history_brl": history,
            "rpa_total_brl": rpa,
        },
        as_of=date(2027, 4, 15),
    )
    assert out["faixa"] == 1
    assert steps[0].rule_id == "RFB_PR_SN_START_OF_ACTIVITY_2027"
    assert Decimal(out["effective_rate"]) == SIMPLES_TABLES["I"][0].aliq_nom
    assert Decimal(out["das_brl"]) == (Decimal(rpa) * SIMPLES_TABLES["I"][0].aliq_nom).quantize(
        Decimal("0.01")
    )


def test_window_moves_back_one_month_from_2027() -> None:
    """LC 123 art. 18 § 1º as rewritten by LC 214 art. 517: no worked example in the Q&A.

    Thirteen months of history, the oldest 99.000 and the rest 10.000: through 2026 the window is
    the last twelve (120.000); from 2027 it drops the latest and reaches the oldest (209.000).
    """
    history = ["99000.00"] + ["10000.00"] * 12
    facts = {"base_annex": "I", "monthly_revenue_history_brl": history, "rpa_total_brl": "1.00"}
    old, old_steps = evaluate_simples(facts, as_of=date(2026, 12, 15))
    new, new_steps = evaluate_simples(facts, as_of=date(2027, 1, 15))
    assert Decimal(old["rbt12_used_brl"]) == Decimal("120000.00")
    assert Decimal(new["rbt12_used_brl"]) == Decimal("209000.00")
    assert "LC123_ART18_WINDOW_2027" not in [s.rule_id for s in old_steps]
    assert "LC123_ART18_WINDOW_2027" in [s.rule_id for s in new_steps]


def test_fator_r_payroll_window_moves_with_the_revenue_window() -> None:
    """Art. 18 § 5º-K in the same rewrite: FS12 and RBT12 use the same twelve months."""
    facts = {
        "base_annex": "V",
        "subject_to_fator_r": True,
        "monthly_revenue_history_brl": ["10000.00"] * 13,
        "monthly_payroll_history_brl": ["9000.00"] + ["2000.00"] * 12,
        "rpa_total_brl": "10000.00",
    }
    old, _ = evaluate_simples(facts, as_of=date(2026, 12, 15))
    new, _ = evaluate_simples(facts, as_of=date(2027, 1, 15))
    assert (old["fator_r"], old["annex"]) == ("0.200000", "V")
    assert (new["fator_r"], new["annex"]) == ("0.258333", "V")


def test_fator_r_side_is_not_tied_to_the_date() -> None:
    """Each date must have Fator R items on both sides of 28% (issue: date/side confound)."""
    import random
    from collections import defaultdict
    from decimal import Decimal

    from contabench.generators.suite import generate_t3_simples

    sides: dict[int, set[bool]] = defaultdict(set)
    for item in generate_t3_simples(random.Random(42), "dev", 100):
        if item.subtask != "fator_r_cliff":
            continue
        revenue = [Decimal(x) for x in item.facts["monthly_revenue_history_brl"]]
        payroll = [Decimal(x) for x in item.facts["monthly_payroll_history_brl"]]
        shifted = item.as_of.year >= 2027
        window = slice(0, 12) if shifted else slice(1, 13)
        ratio = sum(payroll[window], Decimal("0")) / sum(revenue[window], Decimal("0"))
        sides[item.as_of.year].add(ratio >= Decimal("0.28"))
    assert set(sides) == {2025, 2027}
    assert all(s == {True, False} for s in sides.values())


def test_q5_4_1_month_12_is_still_a_start_of_activity_month() -> None:
    """Q 5.4.1 item 2: the 11 months after the first use the average of prior months times 12."""
    history = ["10000.00"] * 11
    out, _ = evaluate_simples(
        {
            "base_annex": "I",
            "months_active": 12,
            "monthly_revenue_history_brl": history,
            "rpa_total_brl": "50000.00",
        },
        as_of=AS_OF,
    )
    assert Decimal(out["rbt12_used_brl"]) == Decimal("120000.00")


@pytest.mark.parametrize("months", [12, 13])
def test_from_2027_months_12_and_13_need_the_history(months: int) -> None:
    with pytest.raises(ValueError, match="months_active - 1"):
        evaluate_simples(
            {
                "base_annex": "I",
                "months_active": months,
                "rbt12_brl": "120000.00",
                "rpa_total_brl": "10000.00",
            },
            as_of=date(2027, 6, 15),
        )


@pytest.mark.parametrize("months", [1, 2])
def test_fator_r_is_028_in_the_first_two_months_from_2027(months: int) -> None:
    """Res. CGSN 140 art. 26 § 6º as amended by Res. CGSN 190/2026: 0,28 in months 1 and 2."""
    out, steps = evaluate_simples(
        {
            "base_annex": "V",
            "subject_to_fator_r": True,
            "months_active": months,
            "monthly_revenue_history_brl": ["10000.00"] * (months - 1),
            "rpa_total_brl": "10000.00",
        },
        as_of=date(2027, 6, 15),
    )
    first = dated_annex("III", 2027).bands[0]
    assert out["annex"] == "III"
    assert Decimal(out["fator_r"]) == Decimal("0.28")
    assert Decimal(out["effective_rate"]) == first.aliq_nom
    assert "RFB_CURSO_SN_FATOR_R_START_2027" in [s.rule_id for s in steps]


@pytest.mark.parametrize("split", ["dev", "val_cal"])
def test_no_gold_sits_on_the_two_open_simples_edges(split: str) -> None:
    """ISSUES.md 29 (D072): what the engine does on two edges is open; no gold may rest on it.

    The established-firm Fator R compares the ratio after rounding it to six places, and a
    revenue above the R$ 4.8M limit is priced in the sixth bracket with no step and no refusal.
    This test does not say which behaviour is right. It fails if an item of the split would
    change under the other one.
    """
    from contabench.generators.suite import generate_full_split
    from contabench.rules.simples import CEILING_BRL, FATOR_R_THRESHOLD

    items, _ = generate_full_split(split)
    simples = [it for it in items if it.family == "T3_simples_nacional"]
    assert simples
    compared = 0
    for item in simples:
        assert Decimal(item.ground_truth["rbt12_used_brl"]) <= CEILING_BRL, item.task_id
        for step in item.proof_dag:
            if step.rule_id != "LC123_ART18_FATOR_R":
                continue
            compared += 1
            exact = Decimal(step.inputs["fs12_brl"]) / Decimal(step.inputs["rbt12_brl"])
            unrounded_side = "III" if exact >= FATOR_R_THRESHOLD else "V"
            assert step.output == unrounded_side, item.task_id
    assert compared


def test_the_two_open_simples_edges_are_as_issue_29_describes() -> None:
    """The behaviour ISSUES.md 29 records, so the issue cannot go stale unnoticed.

    Not an endorsement: when a decision settles either edge, this test changes with it.
    """
    base = {"base_annex": "V", "subject_to_fator_r": True, "rpa_total_brl": "100000.00"}
    for as_of in (date(2025, 6, 15), date(2027, 6, 15)):
        # 279999.60 / 1000000.00 is below 0.28 and rounds to 0.280000.
        out, _ = evaluate_simples(
            {**base, "rbt12_brl": "1000000.00", "fs12_brl": "279999.60"}, as_of
        )
        assert (out["annex"], out["fator_r"]) == ("III", "0.280000")
        out, steps = evaluate_simples(
            {"base_annex": "I", "rbt12_brl": "9000000.00", "rpa_total_brl": "100000.00"}, as_of
        )
        assert out["faixa"] == 6
        assert not any("4800" in s.formula or "ceiling" in s.formula.lower() for s in steps)
