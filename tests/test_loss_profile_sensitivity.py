"""The loss-profile sensitivity packet (DECISIONS.md D119, ISSUES.md issue 31).

It prices the six open choices on answers that need no model and decides none. These tests
hold the committed manifest and packet to the tree, the linear form to the scorer, the
variant Chow fit to the calibrator, and the script to changing no profile.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from contabench.analysis import selective
from contabench.calibration.calibrator import fit_val_cal_policy
from contabench.eval.loss import FISCAL_PROFILES, score_predictions
from contabench.generators.suite import generate_full_split
from contabench.harness.floors import run_floor_arm

ROOT = Path(__file__).resolve().parents[1]
REGISTERED_TABLE = {
    "audit_strict": ("1.75", "1.00"),
    "audit_strict_selic": ("2.05", "1.00"),
    "self_correction": ("1.20", "0.35"),
    "risk_adjusted": ("0.60", "0.35"),
    "symmetric_l1": ("1.00", "1.00"),
}


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location(
        "loss_profile_sensitivity", ROOT / "scripts" / "loss_profile_sensitivity.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def built(script):
    before = {name: profile.model_dump() for name, profile in FISCAL_PROFILES.items()}
    manifest = script.build()
    after = {name: profile.model_dump() for name, profile in FISCAL_PROFILES.items()}
    assert before == after, "the build changed a registered profile"
    return manifest


@pytest.fixture(scope="module")
def committed(script):
    return json.loads(script.MANIFEST.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def levels(script):
    return script.load_levels(json.loads(script.DERIVATION.read_text(encoding="utf-8")))


@pytest.fixture(scope="module")
def dev_val():
    return generate_full_split("dev", seed=42)[0], generate_full_split("val_cal", seed=137)[0]


def test_committed_manifest_and_packet_are_what_the_tree_builds(script, built):
    assert script.MANIFEST.read_text(encoding="utf-8") == script.render(built)
    assert script.DOC.read_text(encoding="utf-8") == script.document(built)


def test_registered_levels_give_the_profiles_of_the_contract(script, levels):
    coefs = script.coefficients(script.REGISTERED, levels)
    assert set(coefs) == set(FISCAL_PROFILES) == set(REGISTERED_TABLE)
    for name, profile in FISCAL_PROFILES.items():
        assert coefs[name] == (profile.c_under, profile.c_over)
        assert coefs[name] == tuple(Decimal(v) for v in REGISTERED_TABLE[name])


def test_it_decides_nothing_and_touches_no_model_or_frozen_item(script, committed):
    assert committed["decides"] == []
    assert committed["calls_no_model"] is True
    assert committed["builds_no_test_frozen_item"] is True
    assert committed["changes_no_profile"] is True
    assert set(committed["by_split"]) == {"dev", "val_cal"}
    source = (ROOT / "scripts" / "loss_profile_sensitivity.py").read_text(encoding="utf-8")
    code = source.split('"""', 2)[2]
    for word in ("openrouter", "run_arm", "authorize", "requests", "httpx", "urllib"):
        assert word not in code
    assert '"test_frozen"' not in code
    packet = script.DOC.read_text(encoding="utf-8")
    for line in ("SIGNS-CLOSURE-GATE", "SIGNS-H4", "RECORDS-PAPER-CHOICE"):
        assert line not in packet


def test_every_level_is_read_from_the_derivation_manifest(script, levels, committed):
    derivation = json.loads(script.DERIVATION.read_text(encoding="utf-8"))
    selic = derivation["selic_24_months"]
    assert levels["interest"]["registered"][0] == Decimal(selic["registered_interest"])
    assert levels["interest"]["latest_window"][0] == Decimal(selic["latest_window"]["interest"])
    assert levels["audit_probability"] == Decimal(
        derivation["risk_adjusted"]["audit_probability_in_citation"]
    )
    product = script.coefficients(
        {**script.REGISTERED, "risk_adjusted_c_under": "product"}, levels
    )["risk_adjusted"][0]
    assert product == Decimal(derivation["risk_adjusted"]["product_named_by_citation"])
    without = script.coefficients({**script.REGISTERED, "principal": "not_counted"}, levels)
    for name in ("audit_strict", "audit_strict_selic", "self_correction"):
        assert without[name][0] == Decimal(
            derivation["profiles"][name]["without_the_principal"]["c_under"]
        )
    assert without["symmetric_l1"] == (Decimal("1.00"), Decimal("1.00"))
    assert without["risk_adjusted"][0] == FISCAL_PROFILES["risk_adjusted"].c_under
    assert (
        committed["reads"]["derivation_manifest_sha256"]
        == __import__("hashlib").sha256(script.DERIVATION.read_bytes()).hexdigest()
    )
    n = 1
    for block in committed["choices"].values():
        n *= len(block["levels"])
        assert sum(level["is_registered"] for level in block["levels"]) == 1
    assert committed["n_joint_scenarios"] == n == len(script.all_scenarios(levels))


def test_linear_form_is_the_scorer(script, dev_val):
    """EFL from the three numbers equals `score_predictions` and `profile_loss_from_signs`."""
    dev, val = dev_val
    arms = script.build_arms(dev, val)
    for name in ("stale_law", "always_abstain", "zero_tax_floor"):
        preds = run_floor_arm(name, dev)
        signs = selective.sign_decomposition(selective.build_rows(dev, preds))
        for profile in FISCAL_PROFILES.values():
            coef = (profile.c_under, profile.c_over)
            exact = selective.profile_loss_from_signs(signs, profile, script.PRIMARY_FEE)
            assert arms[name].efl(coef) == exact["efl_bps"]
        report = score_predictions(dev, preds, "self_correction", n_bootstrap=10)
        mine = arms[name].efl(
            (FISCAL_PROFILES["self_correction"].c_under, FISCAL_PROFILES["self_correction"].c_over)
        )
        assert abs(float(mine) - report["efl_bps"]["mean"]) < 2e-4


def test_committed_arm_figures_reproduce_the_efl_table(committed):
    """The printed three numbers give the printed EFL of every variant to rounding."""
    fee = Fraction(committed["fee_brl"])
    variants = {v["id"]: v for v in committed["variants"]}
    for block in committed["by_split"].values():
        for vid, reading in block["by_variant"].items():
            cu, co = Fraction(variants[vid]["c_under"]), Fraction(variants[vid]["c_over"])
            for arm, row in block["arms"].items():
                efl = (
                    cu * Fraction(row["under_bps_per_unit_c_under"])
                    + co * Fraction(row["over_bps_per_unit_c_over"])
                    + fee * Fraction(row["abstained_bps_per_brl_of_fee"])
                )
                assert abs(efl - Fraction(reading["efl_bps"][arm])) < Fraction(1, 1000)


def test_orders_change_exactly_at_the_crossings(script, dev_val):
    dev, val = dev_val
    arms = script.build_arms(dev, val)
    crossings = script.gamma_crossings(arms)
    assert crossings
    eps = Fraction(1, 10**9)
    for row in crossings:
        gamma = row["_exact"]
        low, high = row["lower_efl_below"], row["lower_efl_above"]

        def efl(name: str, g: Fraction) -> Fraction:
            return g * arms[name].under + arms[name].over

        assert efl(low, gamma) == efl(high, gamma)
        assert efl(low, gamma - eps) < efl(high, gamma - eps)
        assert efl(low, gamma + eps) > efl(high, gamma + eps)
    cells = script.gamma_cells(arms, crossings)
    orders = [tuple(cell["order"]) for cell in cells]
    assert all(a != b for a, b in zip(orders, orders[1:], strict=False))


def test_nearest_swaps_bound_the_registered_order(script, dev_val, levels):
    """Inside the interval the order is the registered one; just past either end it is not."""
    dev, val = dev_val
    arms = script.build_arms(dev, val)
    fee = script.PRIMARY_FEE
    eps = Fraction(1, 10**7)

    def ranked(c_under: Fraction, c_over: Fraction) -> list[str]:
        def efl(name: str) -> Fraction:
            arm = arms[name]
            return c_under * arm.under + c_over * arm.over + Fraction(fee) * arm.abstained

        return sorted(arms, key=lambda a: (efl(a), script.ARMS.index(a)))

    for coef in script.coefficients(script.REGISTERED, levels).values():
        cu, co = Fraction(coef[0]), Fraction(coef[1])
        base = ranked(cu, co)
        for axis in ("c_under", "c_over"):
            found = script.axis_crossings(arms, coef, axis)
            for key, step in (("nearest_swap_below", eps), ("nearest_swap_above", -eps)):
                if found[key] is None:
                    continue
                at = Fraction(found[key]["value_exact"])
                inside, outside = at + step, at - step
                if axis == "c_under":
                    assert ranked(inside, co) == base
                    assert ranked(outside, co) != base
                else:
                    assert ranked(cu, inside) == base
                    assert ranked(cu, outside) != base


def test_variant_chow_fit_is_the_calibrators_for_registered_profiles(script, dev_val):
    dev, val = dev_val
    h4 = script._h4_script()
    name, scenario = next(iter(h4.SCENARIOS.items()))
    preds = h4.scripted_predictions(scenario.answerers[0], val, name, "val_cal")
    for profile_name, profile in FISCAL_PROFILES.items():
        mine = script.chow_for(val, preds, profile)
        theirs = fit_val_cal_policy(val, preds, profile_name, script.PRIMARY_FEE)
        assert mine.error_loss_ratio == theirs.error_loss_ratio
        assert mine.temperature == theirs.temperature
        assert mine.cpa_cost_brl == theirs.cpa_cost_brl


def test_monotone_reads_both_signs(script):
    rising = script.monotone([-0.5, -0.3, -0.3, -0.1])
    assert rising == {"as_written_tau_falls": False, "agreement_falls": True, "strictly": False}
    falling = script.monotone([-0.1, -0.2, -0.4])
    assert falling == {"as_written_tau_falls": True, "agreement_falls": False, "strictly": True}
    assert script.monotone([0.1, None])["agreement_falls"] is None


def test_packet_says_what_it_is_not(script):
    text = script.DOC.read_text(encoding="utf-8")
    assert "**It decides nothing and changes no profile.**" in text
    assert "No figure is about a model" in text
    assert "Nothing here is a recommendation." in text
