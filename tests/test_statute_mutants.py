"""Statutory mutants: the list still applies, and the survivors found so far are pinned.

`scripts/statute_mutants.py` plants one wrong rate, date boundary or rounding mode at a time.
Its one run so far was interrupted (`data/manifests/statute_mutants_interrupted_run.log`): of the
mutants it decided, three survived the whole suite. Two were test gaps and are closed below; the
third cannot change any answer and the reason is asserted instead.
"""

from __future__ import annotations

import importlib.util
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from contabench.rules.iss import evaluate_iss
from contabench.rules.transition import (
    PIS_COFINS_CUM,
    PIS_COFINS_NC,
    TEST_CBS_2026,
    TEST_IBS_UF_2026,
    evaluate_transition,
)

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "data/manifests/statute_mutants_interrupted_run.log"


def _script():
    spec = importlib.util.spec_from_file_location(
        "statute_mutants", ROOT / "scripts/statute_mutants.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_mutant_anchor_occurs_exactly_once() -> None:
    script = _script()
    assert script.anchors_apply() == []
    ids = [m[0] for m in script.MUTANTS]
    assert len(ids) == len(set(ids))


def test_interrupted_run_log_names_only_listed_mutants_and_is_partial() -> None:
    ids = {m[0] for m in _script().MUTANTS}
    rows = dict(re.findall(r"^(M\d+) (killed|SURVIVED)$", LOG.read_text(), flags=re.M))
    assert rows and set(rows) < ids  # a strict subset: the run did not finish
    assert sorted(k for k, v in rows.items() if v == "SURVIVED") == ["M13", "M15", "M20"]


def test_imposto_seletivo_rounds_half_even_on_an_exact_half_centavo() -> None:
    # M13. 100.50 * 5% = 5.025: half-even gives 5.02, half-up 5.03. The rounding is the one the
    # RFB receipt is bound to (DECISIONS D004); 2033 keeps ICMS out of the picture.
    out, _ = evaluate_transition(
        {
            "operation_kind": "goods",
            "net_price_ex_tax_brl": "100.50",
            "legacy_icms_or_iss_rate": "0.18",
            "selective_tax_category": "sugary_beverage",
        },
        date(2033, 6, 15),
    )
    assert out["is_highlighted_brl"] == "5.02"
    assert out["is_brl"] == "5.02"


def test_iss_below_the_floor_is_raised_to_two_percent() -> None:
    # M20. A municipal rate of 1.5% on a subitem without the art. 8º-A § 1º exception.
    out, steps = evaluate_iss(
        {
            "service_item": "1.01",
            "provider_municipality": "3550308",
            "execution_municipality": "3550308",
            "borrower_municipality": "3550308",
            "service_value_brl": "1000.00",
            "custom_ctm_rates": {"3550308": "0.015"},
        },
        date(2025, 6, 15),
    )
    assert (out["iss_rate"], out["iss_brl"]) == ("0.020000", "20.00")
    assert "LC116_ART8A_FLOOR_CEILING" in [s.rule_id for s in steps]


def test_the_2026_offset_cap_cannot_bind_so_m15_is_not_a_test_gap() -> None:
    # M15 removes min(CBS + IBS paid, PIS/COFINS due). CBS + IBS is at most 1% of the net price
    # and PIS/COFINS at least 3.65% of a larger base, so the cap never decides the amount.
    assert TEST_CBS_2026 + TEST_IBS_UF_2026 < min(PIS_COFINS_CUM, PIS_COFINS_NC)
    for regime in ("lucro_real", "lucro_presumido"):
        for kind, rate in (("goods", "0.18"), ("goods", "0.00"), ("service", "0.05")):
            out, _ = evaluate_transition(
                {
                    "operation_kind": kind,
                    "net_price_ex_tax_brl": "1234.56",
                    "regime": regime,
                    "legacy_icms_or_iss_rate": rate,
                    "accessory_obligations_met": False,
                },
                date(2026, 6, 15),
            )
            paid = Decimal(out["cbs_cash_brl"]) + Decimal(out["ibs_cash_brl"])
            assert paid > 0
            assert Decimal(out["pis_cofins_compensation_2026_brl"]) == paid
            assert paid < Decimal(out["legacy_pis_cofins_brl"])


def test_adversarial_audit_manifest_is_what_dev_and_val_cal_recount_to() -> None:
    spec = importlib.util.spec_from_file_location(
        "adversarial_statute_audit", ROOT / "scripts/adversarial_statute_audit.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    committed = json.loads(module.OUT.read_text(encoding="utf-8"))
    assert module.build() == committed
    assert committed["not_generated"] == ["test_frozen"]
