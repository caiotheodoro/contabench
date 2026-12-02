#!/usr/bin/env python3
"""Write data/manifests/gold_diff_d044.json: T3 gold before and after D055, item by item.

    git archive <base> src data/tables data/statutes/corpus.json | tar -x -C /tmp/base
    PYTHONPATH=src python scripts/simples_gold_diff.py --base /tmp/base

The base tree is generated in a subprocess so the two engines never share a process.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "gold_diff_d044.json"
_DUMP = """
import json, sys
from contabench.generators.suite import generate_full_split
out = {}
for split in ("dev", "val_cal"):
    items, _ = generate_full_split(split=split, n_per_family=100)
    for it in items:
        if it.family == "T3_simples_nacional":
            d = it.model_dump(mode="json")
            gt = next(v for v in d.values() if isinstance(v, dict) and "total_tax_brl" in v)
            out[it.task_id] = {"subtask": it.subtask, "as_of": str(it.as_of), "gold": gt,
                               "rules": [s.rule_id for s in it.proof_dag]}
json.dump(out, sys.stdout, sort_keys=True)
"""


def _gold(tree: Path) -> dict:
    env = {**os.environ, "PYTHONPATH": str(tree / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run(
        [sys.executable, "-c", _DUMP], cwd=tree, env=env, check=True, capture_output=True
    )
    return json.loads(done.stdout)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", type=Path, required=True, help="Extracted tree of the base commit.")
    ap.add_argument("--base-commit", default="da19fdd1f3b467be90ca2178653c87dc46db914b")
    args = ap.parse_args()
    old, new = _gold(args.base), _gold(ROOT)
    if old.keys() != new.keys():
        raise SystemExit("the two trees generate different task ids")
    changed, proof_only = [], 0
    count: collections.Counter = collections.Counter()
    for task_id in sorted(old):
        o, n = old[task_id], new[task_id]
        fields = sorted(
            f for f in set(o["gold"]) | set(n["gold"]) if o["gold"].get(f) != n["gold"].get(f)
        )
        if fields:
            changed.append(
                {
                    "task_id": task_id,
                    "subtask": n["subtask"],
                    "as_of": n["as_of"],
                    "fields": {
                        f: {"before": o["gold"].get(f), "after": n["gold"].get(f)} for f in fields
                    },
                }
            )
            count[(task_id.rsplit("_T3_", 1)[0], n["subtask"], n["as_of"][:4])] += 1
        elif o["rules"] != n["rules"]:
            proof_only += 1
    doc = {
        "decision": "D055",
        "base_commit": args.base_commit,
        "family": "T3_simples_nacional",
        "n_per_family": 100,
        "splits": ["dev", "val_cal"],
        "items_compared": len(old),
        "items_with_changed_gold": len(changed),
        "items_with_changed_proof_only": proof_only,
        "by_split_subtask_year": [
            {"split": a, "subtask": b, "year": c, "items": v}
            for (a, b, c), v in sorted(count.items())
        ],
        "optimal_regime_flips": sum(1 for c in changed if "optimal_regime" in c["fields"]),
        "primary_tax_changes": sum(1 for c in changed if "primary_tax_brl" in c["fields"]),
        "changed": changed,
    }
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in doc.items() if k != "changed"}))


if __name__ == "__main__":
    main()
