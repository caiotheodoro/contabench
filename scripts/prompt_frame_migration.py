#!/usr/bin/env python3
"""What the move from prompt frame version 1 to 2 changed, from two committed manifests (D058).

Reads `data/manifests/gold_hashes.json` at the last commit of frame version 1 (`git show`) and
in the working tree, and writes `data/manifests/prompt_frame_migration.json`: per split and
family, the gold hash before and after (equal: no gold moved) and the input and item hashes
(moved: every prompt changed). It generates nothing and never touches `test_frozen`, which
neither manifest hashes.

`--check` compares with the committed file. Without the base commit in the object store it
checks only the half that the working tree can rebuild and says so.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BASE_COMMIT = "f0e8fd4440b5dd47927a08315e06465fb64a9b18"
GOLD = "data/manifests/gold_hashes.json"
OUT = "data/manifests/prompt_frame_migration.json"
KINDS = ("gold_sha256", "inputs_sha256", "items_sha256")


def _base() -> dict[str, Any] | None:
    got = subprocess.run(
        ["git", "show", f"{BASE_COMMIT}:{GOLD}"], cwd=ROOT, capture_output=True, text=True
    )
    return json.loads(got.stdout) if got.returncode == 0 else None


def build(base: dict[str, Any], now: dict[str, Any]) -> dict[str, Any]:
    splits: dict[str, Any] = {}
    moved = {kind: 0 for kind in KINDS}
    n_families = 0
    for split in sorted(now["splits"]):
        families: dict[str, Any] = {}
        for family, after in sorted(now["splits"][split]["families"].items()):
            before = base["splits"][split]["families"][family]
            row: dict[str, Any] = {}
            for kind in KINDS:
                row[f"{kind}_before"] = before[kind]
                row[f"{kind}_after"] = after[kind]
                moved[kind] += before[kind] != after[kind]
            families[family] = row
            n_families += 1
        splits[split] = {"families": families}
    return {
        "schema_version": "1.0.0",
        "generated_by": "scripts/prompt_frame_migration.py",
        "decision": "D058",
        "from_version": "1",
        "to_version": "2",
        "base_commit": BASE_COMMIT,
        "source": f"{GOLD} at base_commit and in this tree",
        "totals": {
            "n_families": n_families,
            "n_families_gold_moved": moved["gold_sha256"],
            "n_families_inputs_moved": moved["inputs_sha256"],
            "n_families_items_moved": moved["items_sha256"],
        },
        "splits": splits,
        "not_hashed": "test_frozen is in neither manifest; no figure here is about it",
    }


def render(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    now = json.loads((ROOT / GOLD).read_text(encoding="utf-8"))
    base = _base()
    out = ROOT / OUT
    if base is None:
        if not args.check:
            print(f"{BASE_COMMIT} is not in the object store; cannot build {OUT}", file=sys.stderr)
            return 1
        committed = json.loads(out.read_text(encoding="utf-8"))
        stale = [
            (split, family, kind)
            for split, block in committed["splits"].items()
            for family, row in block["families"].items()
            for kind in KINDS
            if row[f"{kind}_after"] != now["splits"][split]["families"][family][kind]
        ]
        if stale:
            print(f"{OUT}: 'after' hashes are not this tree's: {stale[:5]}", file=sys.stderr)
            return 1
        print(f"{OUT}: 'after' half current; base commit absent, 'before' half not checked")
        return 0
    text = render(build(base, now))
    if args.check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            print(f"{OUT} is stale; run scripts/prompt_frame_migration.py", file=sys.stderr)
            return 1
        print(f"{OUT}: current")
        return 0
    out.write_text(text, encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
