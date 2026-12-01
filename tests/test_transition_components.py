"""Component fields of `evaluate_transition` and of T6/T7 gold (DECISIONS.md D032)."""

from __future__ import annotations

import itertools
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from contabench.generators.suite import TARGET_FIELDS, generate_full_split
from contabench.rules.transition import evaluate_transition, transition_component_violations
from contabench.schema import (
    COUNTERFACTUAL_SENATE_HIGH,
    COUNTERFACTUAL_SENATE_LOW,
    OFFICIAL_BASELINE_SCHEDULE,
    TRANSITION_COMPONENT_FIELDS,
    TransitionComponents,
    q_brl,
)
from contabench.validators.transition_components import (
    TRANSITION_FAMILIES,
    build_manifest,
    hash_records,
)

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "data/manifests/transition_components.json"

# Fields the engine returned before the components were added. Their values must not move.
LEGACY_OUTPUT_FIELDS = (
    "regime_era",
    "legacy_tax_brl",
    "cbs_highlighted_brl",
    "ibs_highlighted_brl",
    "is_highlighted_brl",
    "highlighted_tax_brl",
    "net_cash_payable_brl",
    "recoverable_credit_brl",
    "pis_cofins_compensation_2026_brl",
    "total_invoice_brl",
)


def _facts(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "operation_kind": "goods",
        "net_price_ex_tax_brl": "10000.00",
        "regime": "lucro_real",
        "legacy_icms_or_iss_rate": "0.18",
        "legacy_ipi_rate": "0.00",
        "is_zfm_protected_ipi": False,
        "is_export": False,
        "lc214_reduction_pct": "0.00",
        "selective_tax_category": "none",
        "accessory_obligations_met": True,
        "prior_stage_tax_paid_brl": "0.00",
        "prior_stage_extinguished": True,
        "is_personal_consumption": False,
        "supplier_is_simples_puro": False,
        "simples_puro_embedded_credit_brl": "0.00",
    }
    base.update(over)
    return base


def test_output_keeps_every_earlier_field_and_adds_exactly_the_six_components() -> None:
    for facts in (_facts(), _facts(is_export=True)):
        out, _ = evaluate_transition(facts, date(2030, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
        assert tuple(out) == LEGACY_OUTPUT_FIELDS + TRANSITION_COMPONENT_FIELDS


def test_components_match_a_hand_computation_at_three_dates() -> None:
    """Goods, lucro real, ICMS 18%, R$ 10,000.00 net, official baseline schedule."""
    v_net = Decimal("10000.00")
    icms, pc = Decimal("0.18"), Decimal("0.0925")

    # 2025: gross G solves V = G - icms*G - pc*(1 - icms)*G (ICMS out of the PIS/COFINS base).
    gross = v_net / (1 - icms - pc * (1 - icms))
    out, _ = evaluate_transition(_facts(), date(2025, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
    assert out["legacy_icms_iss_brl"] == str(q_brl(gross * icms))
    assert out["legacy_pis_cofins_brl"] == str(q_brl(gross * (1 - icms) * pc))
    assert [out[k] for k in ("legacy_ipi_brl", "cbs_cash_brl", "ibs_cash_brl", "is_brl")] == [
        "0.00"
    ] * 4

    # 2027: PIS/COFINS gone; CBS at 8.8% - 0.1 pp; IBS 0.05% + 0.05%; ICMS alone inside the price.
    out, _ = evaluate_transition(_facts(), date(2027, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
    assert out["legacy_icms_iss_brl"] == str(q_brl(v_net / (1 - icms) * icms))
    assert out["legacy_pis_cofins_brl"] == "0.00"
    assert (out["cbs_cash_brl"], out["ibs_cash_brl"]) == ("870.00", "10.00")

    # 2033: ICMS gone; CBS 8.8%; IBS 11.8% + 5.9%.
    out, _ = evaluate_transition(_facts(), date(2033, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
    assert out["legacy_icms_iss_brl"] == "0.00"
    assert (out["cbs_cash_brl"], out["ibs_cash_brl"]) == ("880.00", "1770.00")
    assert out["net_cash_payable_brl"] == "2650.00"


def test_2026_components_follow_the_waiver_and_the_offset() -> None:
    met, _ = evaluate_transition(_facts(), date(2026, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
    assert (met["cbs_cash_brl"], met["ibs_cash_brl"]) == ("0.00", "0.00")
    assert (met["cbs_highlighted_brl"], met["ibs_highlighted_brl"]) == ("90.00", "10.00")

    unmet, _ = evaluate_transition(
        _facts(accessory_obligations_met=False), date(2026, 6, 15), OFFICIAL_BASELINE_SCHEDULE
    )
    assert (unmet["cbs_cash_brl"], unmet["ibs_cash_brl"]) == ("90.00", "10.00")
    assert unmet["pis_cofins_compensation_2026_brl"] == "100.00"
    # The amount paid as CBS/IBS is offset against PIS/COFINS, so the net amount does not move
    # and the six components exceed it by the offset.
    assert unmet["net_cash_payable_brl"] == met["net_cash_payable_brl"]
    gross = TransitionComponents.from_answer(unmet).gross_brl
    assert gross - Decimal("100.00") == Decimal(unmet["net_cash_payable_brl"])


def test_identities_hold_over_an_engine_grid() -> None:
    grid = itertools.product(
        ("goods", "service"),
        ("lucro_real", "lucro_presumido"),
        range(2025, 2035),
        ("0.00", "0.30", "0.60", "1.00"),
        ("none", "alcoholic_beverage"),
        ("0.00", "0.0975"),
        (False, True),  # is_zfm_protected_ipi
        (False, True),  # is_export
        (False, True),  # accessory_obligations_met
        (  # prior tax, extinguished, personal use, Simples supplier
            ("0.00", True, False, False),
            ("800.00", True, False, False),
            ("800.00", False, False, False),
            ("800.00", True, True, False),
            ("800.00", True, False, True),
            ("99999.00", True, False, False),  # credit above the tax due: floor at zero
        ),
        (OFFICIAL_BASELINE_SCHEDULE, COUNTERFACTUAL_SENATE_HIGH, COUNTERFACTUAL_SENATE_LOW),
    )
    n = 0
    n_refused = 0
    floor_hit = False
    for kind, regime, year, red, cat, ipi, zfm, export, acc, credit, schedule in grid:
        prior, extinguished, personal, simples = credit
        facts = _facts(
            operation_kind=kind,
            regime=regime,
            net_price_ex_tax_brl="1234.57",
            legacy_icms_or_iss_rate="0.18" if kind == "goods" else "0.05",
            lc214_reduction_pct=red,
            selective_tax_category=cat,
            legacy_ipi_rate=ipi,
            is_zfm_protected_ipi=zfm,
            is_export=export,
            accessory_obligations_met=acc,
            prior_stage_tax_paid_brl=prior,
            prior_stage_extinguished=extinguished,
            is_personal_consumption=personal,
            supplier_is_simples_puro=simples,
            simples_puro_embedded_credit_brl="240.00",
        )
        as_of = date(year, 6, 15)
        # DECISIONS.md D038: with the Imposto Seletivo inside the ICMS base (2027 to 2032), the
        # engine refuses a service that still pays ISS and a Zona Franca good that still pays
        # IPI, because the corpus has no text on either base. A refusal has no components.
        selective_in_legacy_window = cat != "none" and not export and 2027 <= year <= 2032
        refused = selective_in_legacy_window and (kind == "service" or (zfm and Decimal(ipi) > 0))
        if refused:
            with pytest.raises(ValueError, match="not modelled"):
                evaluate_transition(facts, as_of, schedule)
            n_refused += 1
            continue
        out, _ = evaluate_transition(facts, as_of, schedule)
        assert transition_component_violations(out, as_of, facts) == [], (facts, year)
        comp = TransitionComponents.from_answer(out)
        floor_hit |= comp.gross_brl > 0 and out["net_cash_payable_brl"] == "0.00"
        n += 1
    assert n + n_refused == 2 * 2 * 10 * 4 * 2 * 2 * 2 * 2 * 2 * 6 * 3
    # service: 2 regimes x 6 years x 4 reductions x 2 IPI rates x 2 ZFM flags x 2 accessory
    # x 6 credit cases x 3 schedules; goods: the same with IPI rate and ZFM flag fixed.
    assert n_refused == (2 * 6 * 4 * 2 * 2 * 2 * 6 * 3) + (2 * 6 * 4 * 2 * 6 * 3)
    assert floor_hit, "the grid must reach a case where the credit floors the net amount at zero"


@pytest.mark.parametrize(
    ("year", "field", "why"),
    [
        (2027, "legacy_pis_cofins_brl", "extinct tax charged at a later date"),
        (2033, "legacy_icms_iss_brl", "extinct tax charged at a later date"),
        (2025, "cbs_cash_brl", "new tax charged before it exists"),
        (2025, "ibs_cash_brl", "new tax charged before it exists"),
        (2026, "is_brl", "Imposto Seletivo before 2027"),
        (2027, "legacy_ipi_brl", "IPI after 2026 outside the Zona Franca case"),
    ],
)
def test_checker_catches_a_planted_calendar_error(year: int, field: str, why: str) -> None:
    facts = _facts()
    as_of = date(year, 6, 15)
    out, _ = evaluate_transition(facts, as_of, OFFICIAL_BASELINE_SCHEDULE)
    assert out[field] == "0.00", why
    tampered = {**out, field: "12.34"}
    found = transition_component_violations(tampered, as_of, facts)
    assert any(field in line for line in found), (why, found)


def test_checker_catches_a_component_that_breaks_a_sum_and_a_missing_field() -> None:
    facts = _facts()
    as_of = date(2030, 6, 15)
    out, _ = evaluate_transition(facts, as_of, OFFICIAL_BASELINE_SCHEDULE)
    shifted = {**out, "legacy_icms_iss_brl": str(Decimal(out["legacy_icms_iss_brl"]) + 1)}
    found = transition_component_violations(shifted, as_of, facts)
    assert any("legacy_tax_brl" in line for line in found)
    assert any("net_cash_payable_brl" in line for line in found)
    missing = {k: v for k, v in out.items() if k != "cbs_cash_brl"}
    assert transition_component_violations(missing, as_of, facts)[0].startswith(
        "components do not parse"
    )


@pytest.mark.parametrize("bad", [12.5, 12, "12.5", "12.500", "-1.00", "1e2", " 1.00", None, ""])
def test_components_parse_strictly(bad: object) -> None:
    good = dict.fromkeys(TRANSITION_COMPONENT_FIELDS, "0.00")
    assert TransitionComponents(**good).gross_brl == Decimal("0.00")
    with pytest.raises(ValidationError):
        TransitionComponents(**{**good, "cbs_cash_brl": bad})
    with pytest.raises(ValidationError):
        TransitionComponents(**good, extra_brl="0.00")
    with pytest.raises(KeyError):
        TransitionComponents.from_answer({k: v for k, v in good.items() if k != "is_brl"})


def test_committed_manifest_is_what_dev_and_val_cal_regenerate_to() -> None:
    committed = json.loads(MANIFEST_PATH.read_text("utf-8"))
    assert committed == build_manifest(), (
        "T6/T7 gold changed: rerun `make components-manifest` and explain the hash diff in "
        "DECISIONS.md"
    )
    assert committed["passed"] is True
    assert set(committed["splits"]) == {"dev", "val_cal"}
    for report in committed["splits"].values():
        assert report["n_violations"] == 0
        assert report["items_sha256"] != report["items_sha256_without_components"]


def test_components_are_gold_only_and_reach_every_t6_t7_item_without_touching_the_rest() -> None:
    items, _ = generate_full_split("dev", n_per_family=20)
    seen = 0
    for it in items:
        if it.family in TRANSITION_FAMILIES:
            seen += 1
            assert transition_component_violations(it.ground_truth, it.as_of, it.facts) == []
            # No prompt asks for a component (asking could change the answer; DECISIONS.md D032).
            assert not any(key in it.prompt_pt for key in TRANSITION_COMPONENT_FIELDS)
        else:
            assert not any(key in it.ground_truth for key in TRANSITION_COMPONENT_FIELDS)
    assert seen > 0
    for family in TRANSITION_FAMILIES:
        assert not set(TARGET_FIELDS[family]) & set(TRANSITION_COMPONENT_FIELDS)
    records = [it.model_dump(mode="json") for it in items]
    assert hash_records(records, strip_components=True) != hash_records(
        records, strip_components=False
    )
