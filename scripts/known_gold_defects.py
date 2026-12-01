#!/usr/bin/env python3
"""Count the dev and val_cal items whose gold carries one of the two known, unfixed defects.

`DECISIONS.md` D036 (known limit 1) and `ISSUES.md` issue 14 declare both; the fixes sit on
unmerged branches. This script only counts. It changes no gold and no prompt, and it lives outside
`src/contabench` so the engine fingerprint does not move.

Defect 1, `is_not_in_icms_base`: a T6 or T7 goods item on which the engine charges both ICMS and
Imposto Seletivo, with ICMS grossed up on the net price alone. The item is counted only if its
gold ICMS equals that formula, so the count falls to zero the day the base includes the tax.

Defect 2, `t2_no_art128_stepdown`: a T2 item whose `primary_tax_brl` is not the transaction value
times the 2025 ICMS rate times the ADCT art. 128 proportion of its date. Same comparison as
`tests/test_rate_consistency.py::test_generated_gold_carries_the_same_proportion`.

`test_frozen` is never generated here: SPLITS is fixed and `build()` takes no split argument.

    python scripts/known_gold_defects.py            # rewrite the manifest
    python scripts/known_gold_defects.py --check    # exit 1 if the committed manifest is stale
"""

from __future__ import annotations

import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contabench.generators.suite import generate_full_split  # noqa: E402
from contabench.harness.summaries import DEFAULT_N_PER_FAMILY, pilot_subset  # noqa: E402
from contabench.rules.ec132_calendar import legacy_icms_iss_factor  # noqa: E402
from contabench.rules.fiscal_coding import evaluate_fiscal_coding  # noqa: E402
from contabench.rules.statute_corpus import load_corpus, oracle_context  # noqa: E402
from contabench.schema import q_brl  # noqa: E402

MANIFEST = ROOT / "data" / "manifests" / "known_gold_defects.json"
SPLITS = ("dev", "val_cal")
PRE_REFORM = date(2025, 6, 15)
TRANSITION_FAMILIES = ("T6_transition_calc", "T7_temporal_trajectories")
ICMS_BASE_RULE = "LC87_ART13_ICMS_POR_DENTRO"
# LC 87/1996 art. 13 § 1º, III, as the corpus excerpt prints it.
SELECTIVE_TAX_CLAUSE = (
    "a partir de 1º de janeiro de 2027, o valor correspondente ao Imposto Seletivo"
)
ZERO = Decimal("0")


def _is_not_in_icms_base(item) -> bool:
    if item.family not in TRANSITION_FAMILIES or item.facts.get("operation_kind") != "goods":
        return False
    selective = Decimal(item.ground_truth["is_brl"])
    icms = Decimal(item.ground_truth["legacy_icms_iss_brl"])
    if selective <= ZERO or icms <= ZERO:
        return False
    rate = Decimal(item.facts["legacy_icms_or_iss_rate"]) * legacy_icms_iss_factor(item.as_of)
    net = Decimal(item.facts["net_price_ex_tax_brl"])
    on_net_alone = q_brl(net / (Decimal("1") - rate) * rate)
    if icms != on_net_alone:
        raise SystemExit(
            f"{item.task_id}: ICMS {icms} with Imposto Seletivo {selective} is not the net-price "
            f"gross-up {on_net_alone}; the defect definition in this script no longer fits the gold"
        )
    return True


def _t2_no_stepdown(item) -> bool:
    if item.family != "T2_fiscal_coding":
        return False
    nominal = Decimal(evaluate_fiscal_coding(item.facts, PRE_REFORM)[0]["icms_rate"])
    expected = q_brl(item.transaction_value_brl * nominal * legacy_icms_iss_factor(item.as_of))
    return Decimal(item.ground_truth["primary_tax_brl"]) != expected


DEFECTS = {
    "is_not_in_icms_base": _is_not_in_icms_base,
    "t2_no_art128_stepdown": _t2_no_stepdown,
}


def _pct(n: int, d: int) -> str:
    return str((Decimal(100 * n) / Decimal(d)).quantize(Decimal("0.01")))


def _split_block(split: str, pilot_k: int) -> dict:
    items, trajectories = generate_full_split(split=split, n_per_family=DEFAULT_N_PER_FAMILY)
    pilot_items, _ = pilot_subset(items, trajectories, pilot_k)
    pilot_ids = {it.task_id for it in pilot_items}
    block: dict = {"n_items": len(items), "n_pilot_items": len(pilot_items), "defects": {}}
    affected: set[str] = set()
    for name, test in DEFECTS.items():
        hits = [it for it in items if test(it)]
        ids = [it.task_id for it in hits]
        assert not affected & set(ids), "an item carries both defects; counts would double"
        affected |= set(ids)
        entry = {
            "n_items": len(ids),
            "years": sorted({it.as_of.year for it in hits}),
            "families": sorted({it.family for it in hits}),
            "task_ids": ids,
            "pilot_task_ids": [i for i in ids if i in pilot_ids],
        }
        if name == "is_not_in_icms_base":
            entry["n_items_whose_statute_context_names_the_icms_base_rule"] = sum(
                any(f"[{ICMS_BASE_RULE}]" in line for line in it.statute_context) for it in hits
            )
        block["defects"][name] = entry
    block["n_items_with_known_wrong_gold"] = len(affected)
    block["pct_items_with_known_wrong_gold"] = _pct(len(affected), len(items))
    block["n_pilot_items_with_known_wrong_gold"] = len(affected & pilot_ids)
    block["pilot_task_ids_with_known_wrong_gold"] = sorted(affected & pilot_ids)
    return block


def _pilot_runs() -> tuple[int, dict[str, int]]:
    """Subset size and number of committed pilot summaries per split, read from `results/`."""
    sizes: set[int] = set()
    runs: dict[str, int] = {}
    for path in sorted((ROOT / "results" / "llm_runs").glob("*_summary.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        sizes.add(summary["limit_per_family"])
        runs[summary["split"]] = runs.get(summary["split"], 0) + 1
    assert len(sizes) == 1, f"pilot summaries use more than one subset size: {sorted(sizes)}"
    return sizes.pop(), runs


def build() -> dict:
    pilot_k, runs = _pilot_runs()
    assert set(runs) <= set(SPLITS), runs
    excerpt = " ".join(e["text"] for e in load_corpus()["excerpts"][ICMS_BASE_RULE])
    return {
        "declared_in": ["DECISIONS.md D036 (known limit 1)", "ISSUES.md issue 14"],
        "n_per_family": DEFAULT_N_PER_FAMILY,
        "pilot_limit_per_family": pilot_k,
        "pilot_summaries_by_split": runs,
        "icms_base_rule": ICMS_BASE_RULE,
        "icms_base_rule_excerpt_names_imposto_seletivo": SELECTIVE_TAX_CLAUSE in excerpt,
        "statute_text_arm_shows_the_selective_tax_clause": all(
            SELECTIVE_TAX_CLAUSE in oracle_context(family) for family in TRANSITION_FAMILIES
        ),
        "not_generated": ["test_frozen"],
        "splits": {split: _split_block(split, pilot_k) for split in SPLITS},
    }


def render(manifest: dict) -> str:
    return json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> int:
    text = render(build())
    if "--check" in sys.argv[1:]:
        if not MANIFEST.exists() or MANIFEST.read_text(encoding="utf-8") != text:
            print(f"{MANIFEST.relative_to(ROOT)} is stale; rerun {Path(__file__).name}")
            return 1
        print("known-gold-defects: manifest is current")
        return 0
    MANIFEST.write_text(text, encoding="utf-8")
    print(f"wrote {MANIFEST.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
