#!/usr/bin/env python3
"""What the narrowed registry wordings moved in `dev` and `val_cal` (DECISIONS.md D119).

Generates the two public splits twice, once from a checkout of the base commit and once from
this tree, and compares every item field by field. It never generates `test_frozen`, calls no
model and uses no network.

    PYTHONPATH=src python scripts/l5_citation_diff.py --base-tree <checkout of the base commit> \
        --out data/manifests/l5_citation_gold_diff.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPLITS = ("dev", "val_cal")  # test_frozen is never generated here
_DUMP = """
import json, sys
from contabench.generators.suite import generate_full_split
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.statute_corpus import FAMILY_RULES, oracle_context
out = {"items": {}, "contexts": {f: oracle_context(f) for f in sorted(FAMILY_RULES)},
       "registry": {r.rule_id: {"citation": r.citation, "summary": r.summary}
                    for r in DEFAULT_REGISTRY.all_rules()}}
for split in ("dev", "val_cal"):
    items, trajectories = generate_full_split(split=split)
    for it in items:
        row = it.model_dump(mode="json")
        row["split"] = split
        out["items"][it.task_id] = row
    out.setdefault("trajectories", {})[split] = [t.model_dump(mode="json") for t in trajectories]
json.dump(out, sys.stdout, ensure_ascii=False, sort_keys=True)
"""


def _dump(tree: Path) -> dict:
    env = {**os.environ, "PYTHONPATH": str(tree / "src")}
    done = subprocess.run(
        [sys.executable, "-c", _DUMP], cwd=tree, env=env, check=True, capture_output=True
    )
    return json.loads(done.stdout)


def _git(tree: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(tree), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _without_citations(steps: list[dict]) -> list[dict]:
    return [{k: v for k, v in step.items() if k != "citation"} for step in steps]


def compare(before: dict, after: dict) -> dict:
    b, a = before["items"], after["items"]
    fields = sorted({k for row in a.values() for k in row})
    moved = Counter()
    citation_moves = Counter()
    context_moves = Counter()
    steps_moved_beyond_citation = 0
    items_gold_view_moved = Counter()
    for tid in sorted(set(a) & set(b)):
        old, new = b[tid], a[tid]
        for field in fields:
            if old.get(field) != new.get(field):
                moved[field] += 1
        if _without_citations(old["proof_dag"]) != _without_citations(new["proof_dag"]):
            steps_moved_beyond_citation += 1
        if old["proof_dag"] != new["proof_dag"]:
            items_gold_view_moved[f"{new['split']}|{new['family']}"] += 1
        for s_old, s_new in zip(old["proof_dag"], new["proof_dag"], strict=True):
            if s_old["citation"] != s_new["citation"]:
                citation_moves[f"{s_new['rule_id']}|{new['split']}|{new['family']}"] += 1
        for l_old, l_new in zip(old["statute_context"], new["statute_context"], strict=True):
            if l_old != l_new:
                rule = l_new[1 : l_new.index("]")]
                context_moves[f"{rule}|{new['split']}|{new['family']}"] += 1
    registry_moved = {
        rid: {
            key: {"before": before["registry"][rid][key], "after": row[key]}
            for key in ("citation", "summary")
            if before["registry"][rid][key] != row[key]
        }
        for rid, row in after["registry"].items()
        if before["registry"][rid] != row
    }
    return {
        "base_commit": before["commit"],
        "registry_py_sha256_after": after["registry_py_sha256"],
        "splits": list(SPLITS),
        "not_generated": ["test_frozen"],
        "n_items_before": len(b),
        "n_items_after": len(a),
        "task_ids_added_or_removed": sorted(set(a) ^ set(b)),
        "registry_rows_moved": registry_moved,
        "items_with_a_field_moved": dict(sorted(moved.items())),
        "items_whose_ground_truth_moved": moved.get("ground_truth", 0),
        "items_whose_prompt_moved": moved.get("prompt_pt", 0),
        "items_whose_facts_moved": moved.get("facts", 0),
        "items_whose_proof_moved_beyond_a_citation_string": steps_moved_beyond_citation,
        "items_whose_proof_moved_by_split_family": dict(sorted(items_gold_view_moved.items())),
        "proof_steps_whose_citation_moved_by_rule_split_family": dict(
            sorted(citation_moves.items())
        ),
        "statute_context_lines_moved_by_rule_split_family": dict(sorted(context_moves.items())),
        "trajectories_moved": {
            split: before["trajectories"][split] != after["trajectories"][split]
            for split in SPLITS
        },
        "statute_arm_context_moved_families": sorted(
            fam for fam, text in after["contexts"].items() if before["contexts"][fam] != text
        ),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-tree", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    base = args.base_tree.resolve()
    before = _dump(base)
    before["commit"] = _git(base, "rev-parse", "HEAD")
    if _git(base, "status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("the base tree has uncommitted changes")
    after = _dump(ROOT)
    after["registry_py_sha256"] = hashlib.sha256(
        (ROOT / "src" / "contabench" / "rules" / "registry.py").read_bytes()
    ).hexdigest()
    text = json.dumps(compare(before, after), ensure_ascii=False, indent=1) + "\n"
    args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
