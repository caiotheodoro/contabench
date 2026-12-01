"""Imposto Seletivo is part of the ICMS base from 2027 (LC 87/1996 art. 13 § 1º, III; D038)."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import pytest

from contabench.generators.suite import generate_full_split
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.statute_corpus import FAMILY_RULES, load_corpus
from contabench.rules.transition import evaluate_transition
from contabench.schema import COUNTERFACTUAL_SENATE_HIGH, OFFICIAL_BASELINE_SCHEDULE

RULE = "LC87_ART13_IS_IN_ICMS_BASE_2027"
CENT = Decimal("0.01")


def _goods(**over: object) -> dict[str, object]:
    return {
        "operation_kind": "goods",
        "net_price_ex_tax_brl": "1000.00",
        "regime": "lucro_real",
        "legacy_icms_or_iss_rate": "0.18",
        "legacy_ipi_rate": "0.00",
        "lc214_reduction_pct": "0.00",
        "selective_tax_category": "alcoholic_beverage",
        **over,
    }


def _run(facts: dict[str, object], year: int, schedule=OFFICIAL_BASELINE_SCHEDULE):
    return evaluate_transition(facts, date(year, 6, 15), schedule)


def test_statute_text_behind_the_rule_is_in_the_corpus() -> None:
    """The wording the engine relies on is the corpus excerpt, not a typed summary."""
    excerpts = {e["locator"]: e["text"] for e in load_corpus()["excerpts"][RULE]}
    lc87 = next(t for loc, t in excerpts.items() if loc.startswith("LC 87/1996, art. 13"))
    inciso = next(ln for ln in lc87.split("\n") if ln.startswith("III - "))
    assert "a partir de 1º de janeiro de 2027" in inciso
    assert "Imposto Seletivo" in inciso
    assert "Lei Complementar nº 227, de 2026" in inciso
    art417 = next(t for loc, t in excerpts.items() if "art. 417" in loc)
    assert art417.startswith("§ 4º Até 31 de dezembro de 2032, não integra a base de cálculo")
    assert "(ICMS)" in art417
    rule = DEFAULT_REGISTRY.get(RULE)
    assert (rule.valid_from, rule.valid_to) == (date(2027, 1, 1), date(2032, 12, 31))
    assert rule.status == "verified"


@pytest.mark.parametrize("year", [2027, 2028, 2029, 2030, 2031, 2032])
@pytest.mark.parametrize("schedule", [OFFICIAL_BASELINE_SCHEDULE, COUNTERFACTUAL_SENATE_HIGH])
@pytest.mark.parametrize("category", ["sugary_beverage", "alcoholic_beverage", "tobacco"])
@pytest.mark.parametrize("net", ["1000.00", "740.00", "33333.33", "0.07"])
def test_icms_is_charged_on_net_price_plus_selective_tax(
    year: int, schedule, category: str, net: str
) -> None:
    out, steps = _run(
        _goods(net_price_ex_tax_brl=net, selective_tax_category=category), year, schedule
    )
    plain, _ = _run(_goods(net_price_ex_tax_brl=net, selective_tax_category="none"), year, schedule)
    is_brl = Decimal(out["is_highlighted_brl"])
    factor = {2027: "1", 2028: "1", 2029: "0.9", 2030: "0.8", 2031: "0.7", 2032: "0.6"}[year]
    rate = Decimal("0.18") * Decimal(factor)
    # Independent arithmetic: base = (net + IS) / (1 - rate); ICMS = rate * base, half-up cents.
    expected = ((Decimal(net) + is_brl) / (1 - rate) * rate).quantize(CENT, ROUND_HALF_UP)
    assert Decimal(out["legacy_tax_brl"]) == expected
    # The selective tax itself is unchanged by ICMS (LC 214 art. 417 § 4º): rate * net price.
    assert is_brl == (Decimal(net) * schedule.selective_tax_rates[category]).quantize(CENT)
    if is_brl > 0:
        assert RULE in [s.rule_id for s in steps]
        assert Decimal(out["legacy_tax_brl"]) >= Decimal(plain["legacy_tax_brl"])
    # Every total moves by exactly the extra ICMS; CBS and IBS do not depend on it.
    extra = Decimal(out["legacy_tax_brl"]) - Decimal(plain["legacy_tax_brl"])
    for key in ("highlighted_tax_brl", "net_cash_payable_brl", "total_invoice_brl"):
        cbs_ibs_is = sum(
            Decimal(out[k]) - Decimal(plain[k])
            for k in ("cbs_highlighted_brl", "ibs_highlighted_brl", "is_highlighted_brl")
        )
        assert Decimal(out[key]) - Decimal(plain[key]) == extra + cbs_ibs_is, key


def test_documented_example_2027() -> None:
    """R$ 1,000 net, ICMS 18%, selective tax 15%: base 1,150 / 0.82, ICMS 252.44 (was 219.51)."""
    with_is, steps = _run(_goods(), 2027)
    without, _ = _run(_goods(selective_tax_category="none"), 2027)
    assert with_is["is_highlighted_brl"] == "150.00"
    assert without["legacy_tax_brl"] == "219.51"
    assert with_is["legacy_tax_brl"] == "252.44"
    assert with_is["total_invoice_brl"] == str(
        Decimal("1000.00")
        + Decimal("252.44")
        + Decimal("150.00")
        + Decimal(with_is["cbs_highlighted_brl"])
        + Decimal(with_is["ibs_highlighted_brl"])
    )
    ids = [s.rule_id for s in steps]
    # The selective tax is derived before the ICMS base that consumes it.
    assert (
        ids.index("LC214_ART409_IMPOSTO_SELETIVO")
        < ids.index(RULE)
        < ids.index("LC87_ART13_ICMS_POR_DENTRO")
    )
    step = next(s for s in steps if s.rule_id == RULE)
    assert step.output == "1402.44"
    assert step.inputs == {"net_price": "1000.00", "imposto_seletivo": "150.00", "icms": "0.180000"}


@pytest.mark.parametrize("year", [2025, 2026, 2033])
def test_rule_does_not_fire_outside_2027_2032(year: int) -> None:
    """No selective tax before 2027; no ICMS from 2033."""
    with_is, steps = _run(_goods(), year)
    without, _ = _run(_goods(selective_tax_category="none"), year)
    assert RULE not in [s.rule_id for s in steps]
    assert with_is["legacy_tax_brl"] == without["legacy_tax_brl"]


def test_rule_does_not_fire_without_icms_or_without_selective_tax() -> None:
    zero_icms, steps = _run(_goods(legacy_icms_or_iss_rate="0.00"), 2027)
    assert RULE not in [s.rule_id for s in steps] and zero_icms["legacy_tax_brl"] == "0.00"
    _, steps = _run(_goods(selective_tax_category="none"), 2030)
    assert RULE not in [s.rule_id for s in steps]


def test_unmodelled_combinations_are_refused_not_guessed() -> None:
    service = _goods(operation_kind="service", legacy_icms_or_iss_rate="0.05")
    with pytest.raises(ValueError, match="ISS"):
        _run(service, 2027)
    _run(service, 2033)  # no ISS left: nothing to decide
    _run(service, 2026)  # no selective tax yet
    zfm = _goods(legacy_ipi_rate="0.0975", is_zfm_protected_ipi=True)
    with pytest.raises(ValueError, match="IPI"):
        _run(zfm, 2030)
    _run(_goods(legacy_ipi_rate="0.0975"), 2030)  # IPI is zero from 2027 outside the ZFM


@pytest.mark.parametrize("split", ["dev", "val_cal"])
def test_generated_gold_cites_the_rule_exactly_where_it_applies(split: str) -> None:
    items, _ = generate_full_split(split=split, n_per_family=100)
    exposed = cited = 0
    for it in items:
        ids = {s.rule_id for s in it.proof_dag}
        applies = (
            it.family == "T6_transition_calc"
            and it.facts["operation_kind"] == "goods"
            and it.facts["selective_tax_category"] != "none"
            and 2027 <= it.as_of.year <= 2032
        )
        exposed += applies
        cited += RULE in ids
        assert (RULE in ids) == applies, it.task_id
        if it.family == "T7_temporal_trajectories":
            assert it.facts["selective_tax_category"] == "none"
    assert exposed == cited > 0
    assert RULE in FAMILY_RULES["T6_transition_calc"]
    assert RULE not in FAMILY_RULES["T7_temporal_trajectories"]
