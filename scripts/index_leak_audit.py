"""How much gold the item number printed in a prompt gives away; writes what it counts.

Several generators choose the case by the item's position (`i % k` in
`src/contabench/generators/suite.py`): the T1 code, the T2 mode, the T3 pattern, the T4 and T5
service item, the T5 planted defect, the T6 date, the T7 null control. The same position is
printed in the prompt, as the number of the document reference and inside the company name, and
the generator code is the same for every split. So the number is a channel from a public split
to another one that does not pass through the facts.

This script measures the channel from `dev` to `val_cal`, which are both public. It generates
those two splits only, never `test_frozen`, calls no model and uses no network. Every count is an
integer; no rate is stored.

    PYTHONPATH=src python scripts/index_leak_audit.py            # rewrite the manifest
    PYTHONPATH=src python scripts/index_leak_audit.py --check    # fail if it differs
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from contabench.generators.suite import SPLIT_SEEDS, TARGET_FIELDS, generate_full_split

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/manifests/index_leak_audit.json"
REFERENCE, TARGET = "dev", "val_cal"  # test_frozen is never generated here
N_PER_FAMILY = 100  # the size data/manifests/gold_hashes.json hashes
MAX_PERIOD = 30
_NUMBER = re.compile(r"_(\d{4})(?:_\d{4}(?:-\d{2}-\d{2})?)?$")


def number_of(task_id: str) -> int:
    """The item's position in its family (for T7, the trajectory's)."""
    match = _NUMBER.search(task_id)
    if match is None:
        raise ValueError(f"task id without a number: {task_id}")
    return int(match.group(1))


def local_key(item: Any) -> str:
    """The task id without its split: equal for the items of two splits at one position."""
    return item.task_id.removeprefix(f"{item.split}_")


def answer(item: Any) -> dict[str, str]:
    """The scored answer of an item: each target field and the primary amount, as text."""
    out = {
        field: json.dumps(item.ground_truth.get(field), sort_keys=True)
        for field in TARGET_FIELDS[item.family]
    }
    out["primary_tax_brl"] = str(item.ground_truth["primary_tax_brl"])
    return out


def _hits(pairs: list[tuple[dict[str, str], dict[str, str]]]) -> dict[str, int]:
    count: Counter[str] = Counter()
    for gold, guess in pairs:
        for field, value in gold.items():
            count[field] += int(guess.get(field) == value)
        fields = [f for f in gold if f != "primary_tax_brl"]
        if fields:
            count["all_fields"] += int(all(guess.get(f) == gold[f] for f in fields))
    return {field: count[field] for field in sorted({*count, *pairs[0][0]})}


def _class_table(items: list[Any], period: int, with_date: bool) -> dict[tuple, dict[str, str]]:
    """Most frequent reference answer per field among the items of one number class."""
    votes: dict[tuple, dict[str, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
    for item in items:
        key = (number_of(item.task_id) % period, item.as_of.isoformat() if with_date else None)
        for field, value in answer(item).items():
            votes[key][field][value] += 1
    return {
        key: {f: min(c, key=lambda v: (-c[v], v)) for f, c in fields.items()}
        for key, fields in votes.items()
    }


def _class_policy(ref: list[Any], tgt: list[Any], with_date: bool) -> dict[str, Any]:
    """Per field, the period that fits the reference split best, then its hits on the target.

    The period is chosen on the reference split alone (most hits there, smallest period on a
    tie), so the target count is not selected on the target.
    """
    out: dict[str, Any] = {}
    for field in answer(ref[0]):
        best: tuple[int, int] | None = None
        for period in range(1, MAX_PERIOD + 1):
            table = _class_table(ref, period, with_date)
            fit = sum(
                table[
                    (number_of(it.task_id) % period, it.as_of.isoformat() if with_date else None)
                ][field]
                == answer(it)[field]
                for it in ref
            )
            if best is None or fit > best[0]:
                best = (fit, period)
        assert best is not None
        table = _class_table(ref, best[1], with_date)
        hits = 0
        for it in tgt:
            key = (number_of(it.task_id) % best[1], it.as_of.isoformat() if with_date else None)
            hits += int(table.get(key, {}).get(field) == answer(it)[field])
        out[field] = {
            "period_chosen_on_reference": best[1],
            "hits_on_reference": best[0],
            "hits_on_target": hits,
        }
    return out


def build() -> dict[str, Any]:
    ref_items, _ = generate_full_split(REFERENCE, SPLIT_SEEDS[REFERENCE], N_PER_FAMILY)
    tgt_items, _ = generate_full_split(TARGET, SPLIT_SEEDS[TARGET], N_PER_FAMILY)
    families: dict[str, Any] = {}
    for family in sorted({it.family for it in tgt_items}):
        ref = [it for it in ref_items if it.family == family]
        tgt = [it for it in tgt_items if it.family == family]
        by_key = {local_key(it): it for it in ref}
        same = [
            (answer(it), answer(by_key[local_key(it)])) for it in tgt if local_key(it) in by_key
        ]
        every = [(answer(t), answer(r)) for t in tgt for r in ref]
        families[family] = {
            "n_target_items": len(tgt),
            "n_reference_items": len(ref),
            "target_prompts_printing_the_number": sum(
                f"{number_of(it.task_id):04d}" in it.prompt_pt.split("\nDADOS:")[0] for it in tgt
            ),
            "copy_reference_item_of_same_number": {
                "n_answered": len(same),
                "hits": _hits(same),
            },
            "copy_any_reference_item": {
                "n_pairs": len(every),
                "hits_over_all_pairs": _hits(every),
            },
            "majority_by_number_class": _class_policy(ref, tgt, with_date=False),
            "majority_by_number_class_and_date": _class_policy(ref, tgt, with_date=True),
        }
    return {
        "schema_version": 1,
        "generated_by": "scripts/index_leak_audit.py",
        "what_this_is": (
            "Counts of val_cal answers reproduced from dev gold using only the item number the "
            "prompt prints (and, in one policy, the reference date). No fact of the item is read. "
            "copy_any_reference_item counts hits over every (target, reference) pair of the "
            "family and is the level a number-blind copy reaches."
        ),
        "reference_split": REFERENCE,
        "target_split": TARGET,
        "seeds": {REFERENCE: SPLIT_SEEDS[REFERENCE], TARGET: SPLIT_SEEDS[TARGET]},
        "n_per_family": N_PER_FAMILY,
        "max_period": MAX_PERIOD,
        "not_measured": {
            "test_frozen": "never generated here; the generator code is the same for every "
            "split, so the channel exists there by construction and its size is not measured"
        },
        "families": families,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    text = json.dumps(build(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text("utf-8") != text:
            print(f"index leak audit: {OUT.relative_to(ROOT)} is stale", file=sys.stderr)
            return 1
        print("index leak audit: manifest is current")
        return 0
    OUT.write_text(text, "utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
