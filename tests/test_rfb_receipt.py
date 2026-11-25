"""Guard G-a (live part): the committed RFB differential-fuzz receipt matches the current engine."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from contabench.rules.transition import evaluate_transition, reform_nominal_rates_pp
from contabench.schema import OFFICIAL_BASELINE_SCHEDULE
from contabench.validators.rfb_diff_fuzz import engine_fingerprint

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = json.loads((ROOT / "data/manifests/rfb_diff_fuzz_receipt.json").read_text("utf-8"))
REPOS = json.loads((ROOT / "data/manifests/rfb_repos_manifest.json").read_text("utf-8"))


def test_receipt_is_for_the_current_engine_and_pinned_rfb_commit() -> None:
    assert RECEIPT["engine_sha256"] == engine_fingerprint(), (
        "engine changed since the live RFB fuzz: re-run `make diff-fuzz-live`"
    )
    pinned = REPOS["repos"]["calculadora-rtc-regime-regular"]["commit_sha"]
    assert RECEIPT["rfb_commit_sha"] == pinned


def test_receipt_passed_with_zero_discrepancies_and_a_live_negative_control() -> None:
    assert RECEIPT["mode"] == "live_rfb"
    assert RECEIPT["passed"] is True
    assert RECEIPT["discrepancies"] == 0
    assert RECEIPT["n_vectors"] >= 10_000
    assert RECEIPT["compared_by_stratum"]["profile"] >= 5_000
    assert not any(key.startswith("profile:") for key in RECEIPT["rfb_rejected"])
    assert RECEIPT["negative_control"]["discrepancies"] > 0


def _goods(base: str, reduction: str = "0.00", is_cat: str = "none") -> dict[str, str]:
    return {
        "operation_kind": "goods",
        "net_price_ex_tax_brl": base,
        "regime": "lucro_real",
        "legacy_icms_or_iss_rate": "0.00",
        "lc214_reduction_pct": reduction,
        "selective_tax_category": is_cat,
    }


def test_rfb_documented_examples_reproduce_offline() -> None:
    """Values RFB's calculator returned for these inputs (docs/exemplos.md and live probes)."""
    # 2027, base 170.00, CBS 8.7 / IBS 0.05 + 0.05: each IBS share is 0.085 -> 0.08 (half-even).
    out, _ = evaluate_transition(_goods("170.00"), date(2027, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
    assert (out["cbs_highlighted_brl"], out["ibs_highlighted_brl"]) == ("14.79", "0.16")
    # Same base with a 60% reduction: 3.48% CBS, 0.02% + 0.02% IBS.
    out, _ = evaluate_transition(
        _goods("170.00", "0.60"), date(2027, 6, 15), OFFICIAL_BASELINE_SCHEDULE
    )
    assert (out["cbs_highlighted_brl"], out["ibs_highlighted_brl"]) == ("5.92", "0.06")
    # 2026 test year: CBS 0.9%, IBS 0.1% (state share only).
    out, _ = evaluate_transition(
        _goods("170.00", "0.60"), date(2026, 6, 15), OFFICIAL_BASELINE_SCHEDULE
    )
    assert (out["cbs_highlighted_brl"], out["ibs_highlighted_brl"]) == ("0.61", "0.07")
    # Imposto Seletivo enters the IBS/CBS base: 170.33 + 15% = 195.88.
    out, _ = evaluate_transition(
        _goods("170.33", is_cat="alcoholic_beverage"), date(2027, 6, 15), OFFICIAL_BASELINE_SCHEDULE
    )
    assert out["is_highlighted_brl"] == "25.55"
    assert (out["cbs_highlighted_brl"], out["ibs_highlighted_brl"]) == ("17.04", "0.20")


def test_nominal_rates_fit_the_dfe_layout() -> None:
    for year in range(2026, 2034):
        for value in reform_nominal_rates_pp(year, OFFICIAL_BASELINE_SCHEDULE).values():
            assert value == value.quantize(Decimal("0.0001"))
    assert reform_nominal_rates_pp(2026, OFFICIAL_BASELINE_SCHEDULE) == {
        "cbs": Decimal("0.9000"),
        "ibs_uf": Decimal("0.1000"),
        "ibs_mun": Decimal("0.0000"),
    }
