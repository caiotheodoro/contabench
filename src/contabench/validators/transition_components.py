"""Component fields of T6/T7 gold: identity checks and a hash manifest (DECISIONS.md D026).

`build_manifest` regenerates `dev` and `val_cal` and reports, per split:

- how many T6/T7 items there are and how many fail `transition_component_violations` (must be 0);
- a hash of every item of the split as generated, and a hash of the same items with the six
  component fields removed. The second hash is what the split hashed to before the fields
  existed, so it shows that adding them changed nothing else (prompts, signatures, proofs, the
  other gold fields, the other families);
- per date, how many items carry each component above zero, and how many items have the floor
  at zero or the 2026 offset in play, where the components do not add up to the net amount.

`test_frozen` is never generated here.

Run: `PYTHONPATH=src python -m contabench.validators.transition_components --out <path>`
Hash another `tasks.jsonl` (for example one generated at an earlier commit):
`PYTHONPATH=src python -m contabench.validators.transition_components --hash-tasks <path>`
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Iterable
from decimal import Decimal
from pathlib import Path
from typing import Any

from contabench.generators.suite import SPLIT_SEEDS, generate_full_split
from contabench.rules.transition import transition_component_violations
from contabench.schema import TRANSITION_COMPONENT_FIELDS, TaskInstance, TransitionComponents

TRANSITION_FAMILIES = ("T6_transition_calc", "T7_temporal_trajectories")
MANIFEST_SPLITS = ("dev", "val_cal")
N_PER_FAMILY = 100


def _strip_components(record: dict[str, Any]) -> dict[str, Any]:
    """Drop the six component fields from the gold of a T6/T7 record (a JSON-mode dump)."""
    if record["family"] not in TRANSITION_FAMILIES:
        return record
    gold = {k: v for k, v in record["ground_truth"].items() if k not in TRANSITION_COMPONENT_FIELDS}
    return {**record, "ground_truth": gold}


def hash_records(records: Iterable[dict[str, Any]], *, strip_components: bool) -> str:
    """SHA-256 over records in order, each as canonical JSON (sorted keys) plus a newline."""
    digest = hashlib.sha256()
    for record in records:
        if strip_components:
            record = _strip_components(record)
        digest.update(json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def hash_tasks_file(path: Path) -> dict[str, str]:
    """Both hashes for a `tasks.jsonl` written by `contabench generate`."""
    with path.open("r", encoding="utf-8") as fh:
        records = [json.loads(line) for line in fh if line.strip()]
    return {
        "items_sha256": hash_records(records, strip_components=False),
        "items_sha256_without_components": hash_records(records, strip_components=True),
    }


def _split_report(items: list[TaskInstance]) -> dict[str, Any]:
    records = [it.model_dump(mode="json") for it in items]
    zero = Decimal("0.00")
    n_by_family = dict.fromkeys(TRANSITION_FAMILIES, 0)
    violations: list[dict[str, Any]] = []
    positive_by_year: dict[str, dict[str, int]] = {}
    n_floor_binds = 0
    n_offset_2026 = 0
    n_credit = 0
    n_gross_equals_net = 0
    for it in items:
        if it.family not in TRANSITION_FAMILIES:
            continue
        n_by_family[it.family] += 1
        found = transition_component_violations(it.ground_truth, it.as_of, it.facts)
        if found:
            violations.append({"task_id": it.task_id, "violations": found})
            continue
        comp = TransitionComponents.from_answer(it.ground_truth)
        year = positive_by_year.setdefault(
            str(it.as_of.year), {"n_items": 0, **dict.fromkeys(TRANSITION_COMPONENT_FIELDS, 0)}
        )
        year["n_items"] += 1
        for key in TRANSITION_COMPONENT_FIELDS:
            year[key] += int(getattr(comp, key) > zero)
        offset = Decimal(it.ground_truth["pis_cofins_compensation_2026_brl"])
        credit = Decimal(it.ground_truth["recoverable_credit_brl"])
        net = Decimal(it.ground_truth["net_cash_payable_brl"])
        n_floor_binds += int(comp.gross_brl - offset - credit < zero)
        n_offset_2026 += int(offset > zero)
        n_credit += int(credit > zero)
        n_gross_equals_net += int(comp.gross_brl == net)
    return {
        "n_items_all_families": len(items),
        "n_items": n_by_family,
        "n_violations": len(violations),
        "violations": violations[:20],
        "items_sha256": hash_records(records, strip_components=False),
        "items_sha256_without_components": hash_records(records, strip_components=True),
        "n_components_sum_to_net": n_gross_equals_net,
        "n_floor_at_zero_binds": n_floor_binds,
        "n_offset_2026_above_zero": n_offset_2026,
        "n_credit_above_zero": n_credit,
        "items_with_component_above_zero_by_year": dict(sorted(positive_by_year.items())),
    }


def build_manifest() -> dict[str, Any]:
    """Regenerate `dev` and `val_cal` and report on the component fields of their T6/T7 gold."""
    splits: dict[str, Any] = {}
    for split in MANIFEST_SPLITS:
        items, _ = generate_full_split(split=split, n_per_family=N_PER_FAMILY)  # type: ignore[arg-type]
        splits[split] = {"seed": SPLIT_SEEDS[split], **_split_report(items)}
    return {
        "component_fields": list(TRANSITION_COMPONENT_FIELDS),
        "families": list(TRANSITION_FAMILIES),
        "n_per_family": N_PER_FAMILY,
        "splits": splits,
        "passed": all(s["n_violations"] == 0 for s in splits.values()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--out", type=Path, help="write the manifest here")
    parser.add_argument("--hash-tasks", type=Path, help="hash a tasks.jsonl and exit")
    args = parser.parse_args()
    if args.hash_tasks is not None:
        print(json.dumps(hash_tasks_file(args.hash_tasks), indent=2))
        return 0
    manifest = build_manifest()
    text = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    if args.out is not None:
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if manifest["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
