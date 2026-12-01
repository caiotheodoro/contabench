"""T2 applies the ADCT art. 128 step-down to ICMS from 2029 to 2032 (DECISIONS D040).

The proportions are read from the statute corpus, not typed here, and the T2 rate is compared with
the one T6/T7 (`evaluate_transition`) and T4 (`evaluate_iss`) reach for the same year.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from functools import lru_cache

import pytest

from contabench.generators.suite import generate_full_split
from contabench.harness.floors import _predict_under_2025_law
from contabench.rules.fiscal_coding import evaluate_fiscal_coding
from contabench.rules.iss import evaluate_iss
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.statute_corpus import FAMILY_RULES, load_corpus, oracle_context
from contabench.rules.tables import INTERNAL_ICMS_RATE, interstate_icms_rate
from contabench.rules.transition import evaluate_transition
from contabench.schema import OFFICIAL_BASELINE_SCHEDULE, q_brl, q_rate

RULE = "EC132_ADCT128_STEPDOWN_2029_2032"
STEP_YEARS = (2029, 2030, 2031, 2032)


@lru_cache(maxsize=2)
def _split(split: str) -> list:
    """The split as `make baselines` generates it (the RNG stream depends on the family size)."""
    items, _ = generate_full_split(split=split, n_per_family=100)
    return items


def _statute_proportions() -> dict[int, Decimal]:
    """Year -> proportion, parsed from the incisos of ADCT art. 128 as printed in the corpus."""
    (excerpt,) = load_corpus()["excerpts"][RULE]
    assert "arts. 155, II, e 156, III" in excerpt["text"]  # ICMS and ISS
    found = re.findall(r"^[IVX]+ - (\d+)/(\d+) \([^)]*\), em (\d{4})[;.]$", excerpt["text"], re.M)
    return {int(year): Decimal(num) / Decimal(den) for num, den, year in found}


def _t2(origin: str, dest: str, year: int, **over: object) -> tuple[dict, list]:
    facts = {
        "issuer_regime": "lucro_real",
        "origin_uf": origin,
        "dest_uf": dest,
        "is_export": False,
        "imported_over_40pct": False,
        "recipient_contribuinte": True,
        "st_role": "none",
        "ncm": "10063021",
        "transaction_value_brl": "255000.00",
        **over,
    }
    return evaluate_fiscal_coding(facts, date(year, 6, 15))


def _transition_rate(statutory: Decimal, year: int) -> Decimal:
    """ICMS rate the T6/T7 engine applies in `year` to a stated statutory rate."""
    _, steps = evaluate_transition(
        {
            "operation_kind": "goods",
            "net_price_ex_tax_brl": "1000.00",
            "regime": "lucro_real",
            "legacy_icms_or_iss_rate": str(statutory),
            "lc214_reduction_pct": "0.00",
            "selective_tax_category": "none",
        },
        date(year, 6, 15),
        OFFICIAL_BASELINE_SCHEDULE,
    )
    step = [s for s in steps if s.rule_id == RULE]
    return Decimal(str(step[0].output)) if step else statutory


def test_corpus_prints_one_proportion_for_each_year_of_the_rule() -> None:
    props = _statute_proportions()
    assert tuple(sorted(props)) == STEP_YEARS
    meta = DEFAULT_REGISTRY.get(RULE)
    assert (meta.valid_from, meta.valid_to) == (date(2029, 1, 1), date(2032, 12, 31))
    assert meta.status == "verified"


CASES = [("CE", "CE", False), ("SP", "BA", False), ("BA", "SP", False), ("SP", "BA", True)]


@pytest.mark.parametrize("year", STEP_YEARS)
@pytest.mark.parametrize(("origin", "dest", "imported"), CASES)
def test_t2_rate_is_the_statute_proportion_of_the_statutory_rate(
    year: int, origin: str, dest: str, imported: bool
) -> None:
    statutory = interstate_icms_rate(origin, dest, imported)
    out, steps = _t2(origin, dest, year, imported_over_40pct=imported)
    expected = q_rate(statutory * _statute_proportions()[year])
    assert Decimal(out["icms_rate"]) == expected
    assert Decimal(out["reference_tax_brl"]) == q_brl(Decimal("255000.00") * expected)
    (step,) = [s for s in steps if s.rule_id == RULE]
    assert step.citation == DEFAULT_REGISTRY.get(RULE).citation == "EC 132/2023 ADCT art. 128"
    assert step.inputs == {"base_rate": str(statutory), "year": year}
    assert Decimal(str(step.output)) == expected


@pytest.mark.parametrize("year", range(2025, 2034))
def test_t2_and_t6_reach_the_same_icms_rate_in_every_year(year: int) -> None:
    for origin, dest, imported in CASES:
        statutory = interstate_icms_rate(origin, dest, imported)
        out, _ = _t2(origin, dest, year, imported_over_40pct=imported)
        if year >= 2033:
            assert Decimal(out["icms_rate"]) == 0
        else:
            assert Decimal(out["icms_rate"]) == _transition_rate(statutory, year)


@pytest.mark.parametrize("year", STEP_YEARS)
def test_t2_and_t4_scale_by_the_same_factor(year: int) -> None:
    def iss_rate(y: int) -> Decimal:
        out, _ = evaluate_iss(
            {
                "service_item": "1.01",
                "provider_municipality": "3550308",
                "execution_municipality": "3550308",
                "borrower_municipality": "3550308",
                "service_value_brl": "1000.00",
            },
            as_of=date(y, 6, 15),
        )
        return Decimal(out["iss_rate"])

    out, _ = _t2("CE", "CE", year)
    assert iss_rate(year) / iss_rate(2028) == Decimal(out["icms_rate"]) / INTERNAL_ICMS_RATE["CE"]


def test_no_step_down_outside_2029_2032_or_on_an_untaxed_operation() -> None:
    for year in (2025, 2026, 2027, 2028):
        out, steps = _t2("CE", "CE", year)
        assert out["icms_rate"] == str(INTERNAL_ICMS_RATE["CE"])
        assert all(s.rule_id != RULE for s in steps)
    for out, steps in (_t2("CE", "CE", 2033), _t2("CE", "CE", 2030, is_export=True)):
        assert out["icms_rate"] == "0.00"
        assert out["reference_tax_brl"] == "0.00"
        assert all(s.rule_id != RULE for s in steps)


def test_worked_example_dev_t2_0002() -> None:
    """The item the reviews quote: CE to CE, 2030, R$ 255,000.00 at an internal rate of 20%."""
    items = _split("dev")
    item = next(it for it in items if it.task_id == "dev_T2_0002")
    assert (item.facts["origin_uf"], item.facts["dest_uf"]) == ("CE", "CE")
    assert item.as_of == date(2030, 6, 15)
    statutory = INTERNAL_ICMS_RATE["CE"]
    expected = q_brl(item.transaction_value_brl * statutory * _statute_proportions()[2030])
    assert Decimal(item.ground_truth["primary_tax_brl"]) == expected
    assert expected < q_brl(item.transaction_value_brl * statutory)
    assert RULE in {s.rule_id for s in item.proof_dag}
    assert any(line.startswith(f"[{RULE}]") for line in item.statute_context)


@pytest.mark.parametrize("split", ["dev", "val_cal"])
def test_defect_predicate_trips_on_no_generated_item(split: str) -> None:
    """Predicate R01 of the gold review: a T2 item of 2029-2032 with tax above zero whose gold is
    the full statutory rate, or whose proof does not cite the step-down."""
    items = _split(split)
    props = _statute_proportions()
    in_window = [
        it
        for it in items
        if it.family == "T2_fiscal_coding"
        and it.as_of.year in props
        and Decimal(it.ground_truth["primary_tax_brl"]) > 0
    ]
    assert in_window, "no T2 item exercises the rule"
    tripped = []
    for it in in_window:
        statutory = interstate_icms_rate(
            it.facts["origin_uf"], it.facts["dest_uf"], it.facts["imported_over_40pct"]
        )
        want = q_brl(it.transaction_value_brl * q_rate(statutory * props[it.as_of.year]))
        cites = RULE in {s.rule_id for s in it.proof_dag}
        if Decimal(it.ground_truth["primary_tax_brl"]) != want or not cites:
            tripped.append(it.task_id)
    assert tripped == []
    # Outside the window no T2 proof cites the rule.
    for it in items:
        if it.family == "T2_fiscal_coding" and it.as_of.year not in props:
            assert RULE not in {s.rule_id for s in it.proof_dag}, it.task_id


def test_statute_arm_and_target_sentence_carry_the_rule() -> None:
    assert RULE in FAMILY_RULES["T2_fiscal_coding"]
    context = oracle_context("T2_fiscal_coding")
    assert f"[{RULE}]" in context
    assert "8/10 (oito décimos), em 2030" in context
    items = _split("dev")
    for it in items:
        if it.family == "T2_fiscal_coding":
            assert "art. 128 do ADCT" in it.prompt_pt.split("ALVO:")[1]


def test_stale_law_floor_now_misses_the_step_down() -> None:
    """The 2025 engine prices a 2030 T2 item at the full rate, so the floor overstates the tax."""
    items = _split("dev")
    item = next(it for it in items if it.task_id == "dev_T2_0002")
    stale_tax, _ = _predict_under_2025_law(item)
    assert stale_tax > Decimal(item.ground_truth["primary_tax_brl"])


def test_gold_diff_artifact_names_exactly_the_items_the_rule_reaches() -> None:
    """`data/manifests/t2_stepdown_gold_diff.json` (D040) lists the T2 items that cite the rule,
    and the README sentence about superseded pilot answers carries its counts."""
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    diff = json.loads((root / "data/manifests/t2_stepdown_gold_diff.json").read_text("utf-8"))
    citing = sorted(
        it.task_id
        for split in ("dev", "val_cal")
        for it in _split(split)
        if it.family == "T2_fiscal_coding" and RULE in {s.rule_id for s in it.proof_dag}
    )
    assert diff["gold_changed_task_ids"] == citing
    assert diff["primary_tax_changed"]["n"] == len(citing)
    assert diff["rules_added_to_proofs"] == {RULE: len(citing)}
    assert diff["statute_context_changed"] == ["T2_fiscal_coding"]
    assert diff["task_ids_added_or_removed"] == []
    pilot = diff["pilot_answers_superseded"]
    # On the merged tree the T6 answers of the statute-text runs are superseded too: D039 added a
    # rule to the T6 statute context (DECISIONS.md D041). Every T2 answer is superseded by D040.
    assert set(pilot["superseded_by_family"]) == {"T2_fiscal_coding", "T6_transition_calc"}
    assert pilot["superseded_by_family"]["T2_fiscal_coding"] == 10 * pilot["n_runs"]
    readme = (root / "README.md").read_text("utf-8")
    assert f"`{pilot['n_superseded']}` committed answers in `{pilot['n_runs']}` runs" in readme
    assert f"`{pilot['n_answers_scored_against_gold_that_changed']}` were scored" in readme
