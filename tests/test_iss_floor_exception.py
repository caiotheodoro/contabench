"""ISS minimum rate and its exception (LC 116/2003 art. 8º-A § 1º), `DECISIONS.md` D064.

The expected subitems are read from the committed excerpt of art. 8º-A, not typed here. Every
amount is a rate times R$ 1.000,00 and can be checked by eye.
"""

from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from contabench.rules.ec132_calendar import legacy_icms_iss_factor
from contabench.rules.iss import ISS_CEILING, ISS_FLOOR, evaluate_iss
from contabench.rules.tables import CAPITAL_CTM_ISS_RATES, ISS_SERVICE_CATALOG
from contabench.schema import q_rate

ROOT = Path(__file__).resolve().parents[1]
RULE = "LC116_ART8A_FLOOR_CEILING"
CITY = "3550308"
AS_OF = date(2025, 6, 15)


def _art_8a() -> str:
    corpus = json.loads((ROOT / "data/statutes/corpus.json").read_text(encoding="utf-8"))
    (excerpt,) = [e for e in corpus["excerpts"][RULE] if e["locator"].endswith("art. 8-A")]
    return excerpt["text"]


def _excepted_subitems() -> set[str]:
    """Subitems named after "exceto para os serviços a que se referem os subitens" in § 1º."""
    match = re.search(
        r"§ 1o .*?exceto para os serviços a que se referem os subitens ([^\n]*?) da lista",
        _art_8a(),
    )
    assert match is not None
    return set(re.findall(r"\d+\.\d+", match.group(1)))


EXCEPTED = sorted(_excepted_subitems())
NOT_EXCEPTED = sorted(set(ISS_SERVICE_CATALOG) - set(EXCEPTED))


def _iss(code: str, rate: str, as_of: date = AS_OF, **extra: object):
    facts = {
        "service_item": code,
        "provider_municipality": CITY,
        "execution_municipality": CITY,
        "borrower_municipality": CITY,
        "service_value_brl": "1000.00",
        "custom_ctm_rates": {CITY: rate},
        **extra,
    }
    return evaluate_iss(facts, as_of)


def _floor_steps(steps: list) -> list:
    return [s for s in steps if s.rule_id == RULE]


def test_the_excerpt_states_the_minimum_and_names_three_excepted_subitems() -> None:
    text = _art_8a()
    assert "A alíquota mínima do Imposto sobre Serviços de Qualquer Natureza é de 2%" in text
    assert EXCEPTED == ["16.01", "7.02", "7.05"]
    assert Decimal("0.02") == ISS_FLOOR


def test_catalog_flags_exactly_the_subitems_the_excerpt_excepts() -> None:
    flagged = {code for code, rule in ISS_SERVICE_CATALOG.items() if rule.floor_exception}
    assert flagged == set(EXCEPTED)


@pytest.mark.parametrize("code", EXCEPTED)
def test_a_rate_under_the_minimum_is_kept_on_an_excepted_subitem(code: str) -> None:
    out, steps = _iss(code, "0.01")
    assert out["iss_rate"] == "0.010000"
    assert out["iss_brl"] == "10.00"  # 1000.00 x 1%
    (step,) = _floor_steps(steps)
    assert step.output == "0.01"
    assert step.inputs == {"raw_rate": "0.01", "service_item": code}
    assert "§ 1º" in step.formula


@pytest.mark.parametrize("code", NOT_EXCEPTED)
def test_a_rate_under_the_minimum_is_raised_on_every_other_subitem(code: str) -> None:
    out, steps = _iss(code, "0.01")
    assert out["iss_rate"] == "0.020000"
    assert out["iss_brl"] == "20.00"  # 1000.00 x 2%
    (step,) = _floor_steps(steps)
    assert step.output == "0.02"


@pytest.mark.parametrize("code", EXCEPTED + ["7.10"])
def test_the_ceiling_has_no_exception(code: str) -> None:
    out, steps = _iss(code, "0.06")
    assert out["iss_rate"] == "0.050000"
    assert out["iss_brl"] == "50.00"  # 1000.00 x 5%
    (step,) = _floor_steps(steps)
    assert Decimal(step.output) == ISS_CEILING


@pytest.mark.parametrize("code", EXCEPTED + ["7.10"])
@pytest.mark.parametrize("rate", ["0.02", "0.035", "0.05"])
def test_a_rate_inside_the_bounds_adds_no_step(code: str, rate: str) -> None:
    out, steps = _iss(code, rate)
    assert Decimal(out["iss_rate"]) == Decimal(rate)
    assert _floor_steps(steps) == []


def test_simples_withholding_rate_under_the_minimum_follows_the_same_rule() -> None:
    simples = {
        "provider_is_simples": True,
        "simples_iss_rate_stated_on_nfse": True,
        "simples_effective_iss_rate": "0.015",
    }
    # 7.02 and 7.10 are both withheld (art. 6º § 2º II); only 7.02 is excepted.
    kept, _ = _iss("7.02", "0.03", **simples)
    raised, _ = _iss("7.10", "0.03", **simples)
    assert (kept["iss_rate"], kept["iss_brl"]) == ("0.015000", "15.00")
    assert (raised["iss_rate"], raised["iss_brl"]) == ("0.020000", "20.00")


@pytest.mark.parametrize("year", [2029, 2030, 2031, 2032])
def test_the_step_down_applies_to_the_kept_rate(year: int) -> None:
    as_of = date(year, 6, 15)
    factor = legacy_icms_iss_factor(as_of)
    assert factor < 1
    kept, _ = _iss("7.02", "0.01", as_of)
    raised, _ = _iss("7.10", "0.01", as_of)
    assert kept["iss_rate"] == str(q_rate(Decimal("0.01") * factor))
    assert raised["iss_rate"] == str(q_rate(Decimal("0.02") * factor))


def test_no_table_rate_is_under_the_minimum_so_no_generated_item_reaches_the_exception() -> None:
    lowest = min(r for rates in CAPITAL_CTM_ISS_RATES.values() for r in rates.values())
    assert lowest >= ISS_FLOOR
