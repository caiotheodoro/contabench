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
