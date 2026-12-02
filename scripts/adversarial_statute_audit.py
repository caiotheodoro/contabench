"""Hostile read of the engine and of the dev and val_cal gold; writes what it counts.

Every count in `docs/ADVERSARIAL_AUDIT.md` is a key of the file this script writes,
`data/manifests/adversarial_statute_audit.json`. The script generates `dev` and `val_cal` only.
It never generates `test_frozen`, calls no model and uses no network.

    PYTHONPATH=src python scripts/adversarial_statute_audit.py            # rewrite the manifest
    PYTHONPATH=src python scripts/adversarial_statute_audit.py --check    # fail if it differs
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

from contabench.generators.suite import generate_full_split
from contabench.rules.iss import evaluate_iss
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.tables import CAPITAL_CTM_ISS_RATES, ISS_SERVICE_CATALOG, SIMPLES_TABLES
from contabench.rules.transition import PIS_COFINS_CUM, TEST_CBS_2026, TEST_IBS_UF_2026

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/manifests/adversarial_statute_audit.json"
SPLITS = ("dev", "val_cal")  # test_frozen is never generated here
T5_CODES = (
    "WRONG_SITUS_LC116_ART3",
    "WRONG_WITHHOLDING_LC116_ART6",
    "ISS_BELOW_2PCT_FLOOR",
    "ISS_ABOVE_5PCT_CEILING",
    "WRONG_ISS_RATE_OR_AMOUNT",
    "MISSING_GRUPO_UB_IBS_CBS",
    "ISS_INCLUDED_IN_IBS_CBS_BASE",
    "WRONG_CST_IBS_CBS",
)


def _split_probe(split: str) -> dict:
    items, _ = generate_full_split(split)  # type: ignore[arg-type]
    inactive: Counter[str] = Counter()
    t5_codes: Counter[str] = Counter()
    gold_in_prompt: Counter[str] = Counter()
    nonzero: Counter[str] = Counter()
    situs_422 = simples_unwithheld = t4 = t5 = 0
    for it in items:
        for step in it.proof_dag:
            if not DEFAULT_REGISTRY.is_active(step.rule_id, it.as_of):
                inactive[f"{it.family}|{step.rule_id}|{it.as_of.year}"] += 1
        gold = it.ground_truth
        if it.family == "T5_nfse_audit":
            t5 += 1
            for code in gold["defect_codes"]:
                t5_codes[code] += 1
        if it.family == "T4_iss_lc116":
            t4 += 1
            facts = it.facts
            if (
                facts["service_item"] == "4.22"
                and gold["situs_municipality"] == facts["borrower_municipality"]
            ):
                situs_422 += 1
            if (
                facts.get("provider_is_simples")
                and gold["iss_active"]
                and not gold["exempt_export"]
                and not gold["withholding_required"]
            ):
                simples_unwithheld += 1
        primary = str(gold.get("primary_tax_brl"))
        if gold.get("primary_tax_brl") is not None and Decimal(primary) != 0:
            nonzero[it.family] += 1
            if primary in it.prompt_pt:
                gold_in_prompt[it.family] += 1
    return {
        "n_items": len(items),
        "proof_steps_citing_a_rule_not_in_force": dict(sorted(inactive.items())),
        "t4_items": t4,
        "t4_items_4_22_with_situs_at_the_borrower": situs_422,
        "t4_simples_items_without_withholding_priced_at_the_municipal_rate": simples_unwithheld,
        "t5_items": t5,
        "t5_gold_defect_code_counts": {c: t5_codes.get(c, 0) for c in T5_CODES},
        "t5_defect_codes_never_in_gold": [c for c in T5_CODES if t5_codes.get(c, 0) == 0],
        "items_with_nonzero_primary_gold": dict(sorted(nonzero.items())),
        "items_whose_nonzero_primary_gold_string_is_in_the_prompt": dict(
            sorted(gold_in_prompt.items())
        ),
    }


def _engine_probe() -> dict:
    base = {
        "provider_municipality": "3550308",
        "execution_municipality": "3550308",
        "borrower_municipality": "3550308",
        "service_value_brl": "1000.00",
        "custom_ctm_rates": {"3550308": "0.01"},
    }
    clamp = {
        code: evaluate_iss({**base, "service_item": code}, date(2025, 6, 15))[0]["iss_rate"]
        for code in sorted(c for c, s in ISS_SERVICE_CATALOG.items() if s.floor_exception)
    }
    table_min = min(r for rates in CAPITAL_CTM_ISS_RATES.values() for r in rates.values())
    # ISS cap: shares the engine uses for the excess against the shares printed in LC 123
    # Anexo III, 5ª faixa ("(Alíquota efetiva – 5%) x 6,02%" and so on).
    band = SIMPLES_TABLES["III"][4]
    others = {t: w for t, w in band.repartition.items() if t != "ISS"}
    total = sum(others.values())
    printed = {"IRPJ": "6.02", "CSLL": "5.26", "COFINS": "19.28", "PIS": "4.18", "CPP": "65.26"}
    cap = {
        tax: {
            "engine_pct": str((w / total * 100).quantize(Decimal("0.0001"))),
            "printed_in_annex_pct_from_memory_not_in_corpus": printed[tax],
        }
        for tax, w in others.items()
    }
    return {
        "iss_rate_given_1pct_on_floor_exception_subitems_2025": clamp,
        "lowest_rate_in_CAPITAL_CTM_ISS_RATES": str(table_min),
        "floor_clamp_reachable_from_generated_items": table_min < Decimal("0.02"),
        "offset_cap_2026": {
            "highest_cbs_plus_ibs_rate": str(TEST_CBS_2026 + TEST_IBS_UF_2026),
            "lowest_pis_cofins_rate": str(PIS_COFINS_CUM),
            "cap_can_bind_on_a_taxed_sale": (TEST_CBS_2026 + TEST_IBS_UF_2026) > PIS_COFINS_CUM,
        },
        "simples_iss_cap_excess_shares_anexo_iii_band_5": cap,
    }


def build() -> dict:
    return {
        "what": "counts behind docs/ADVERSARIAL_AUDIT.md; dev and val_cal only, no model, no network",
        "splits": {s: _split_probe(s) for s in SPLITS},
        "not_generated": ["test_frozen"],
        "engine": _engine_probe(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = json.dumps(build(), indent=2, ensure_ascii=False) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale", file=sys.stderr)
            return 1
        print("adversarial statute audit manifest is current")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
