#!/usr/bin/env python3
"""Gold diff between a base commit and the working tree, for `dev` and `val_cal` only.

Writes which items changed gold or proof, by how much, and how the committed pilot answers
(`results/llm_runs/*.jsonl`) stand against the old and the new gold of those items. It makes no
model call and never generates `test_frozen`.

    python scripts/gold_diff.py --base 3a9dc37 --out data/manifests/gold_diff_d038.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from decimal import Decimal
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPLITS = ("dev", "val_cal")
_DUMP = """
import hashlib, json, sys
from contabench.generators.suite import generate_full_split
from contabench.rules.statute_corpus import FAMILY_RULES, oracle_context
out = {"items": {}, "context_sha256": {}}
for split in sys.argv[1:]:
    items, _ = generate_full_split(split=split, n_per_family=100)
    out["items"][split] = {
        it.task_id: {
            "family": it.family,
            "as_of": it.as_of.isoformat(),
            "ground_truth": it.ground_truth,
            "proof": [s.model_dump(mode="json") for s in it.proof_dag],
            "prompt_sha256": hashlib.sha256(it.prompt_pt.encode("utf-8")).hexdigest(),
        }
        for it in items
    }
for family in FAMILY_RULES:
    out["context_sha256"][family] = hashlib.sha256(
        oracle_context(family).encode("utf-8")
    ).hexdigest()
json.dump(out, sys.stdout, sort_keys=True, default=str)
"""


def _dump(tree: Path) -> dict:
    res = subprocess.run(  # noqa: S603 - fixed argv
        [sys.executable, "-c", _DUMP, *SPLITS],
        cwd=tree,
        env={"PYTHONPATH": str(tree / "src"), "PYTHONHASHSEED": "0"},
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(res.stdout)


def _pilot(changed: dict[str, dict]) -> dict:
    """Committed pilot answers on the changed items: equal to old gold, new gold, or neither."""
    out: dict[str, dict] = {}
    for path in sorted((ROOT / "results" / "llm_runs").glob("*.jsonl")):
        if path.name.endswith(".usage.jsonl"):
            continue
        last: dict[str, dict] = {}
        for line in path.read_text("utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                last[row["task_id"]] = row  # the cache appends; the last answer is the one scored
        tally: Counter[str] = Counter()
        for task_id, gold in changed.items():
            row = last.get(task_id)
            if row is None:
                continue
            pred = row.get("predicted_tax_brl")
            if not row.get("parsed_ok") or pred is None:
                tally["unparseable"] += 1
            elif Decimal(str(pred)) == Decimal(gold["old"]):
                tally["equals_old_gold"] += 1
            elif Decimal(str(pred)) == Decimal(gold["new"]):
                tally["equals_new_gold"] += 1
            else:
                tally["equals_neither"] += 1
        if tally:
            out[path.name] = dict(sorted(tally.items()))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True, help="Commit whose engine gives the old gold.")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    base_sha = subprocess.run(  # noqa: S603, S607 - fixed argv
        ["git", "-C", str(ROOT), "rev-parse", args.base], check=True, capture_output=True, text=True
    ).stdout.strip()
    archive = subprocess.run(  # noqa: S603, S607 - fixed argv
        ["git", "-C", str(ROOT), "archive", base_sha, "src", "data/statutes", "data/tables"],
        check=True,
        capture_output=True,
    ).stdout
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=BytesIO(archive)) as tar:
            tar.extractall(tmp, filter="data")
        old = _dump(Path(tmp))
    new = _dump(ROOT)

    report: dict = {
        "base_commit": base_sha,
        "splits": {},
        "statute_context_changed": sorted(
            f for f, h in new["context_sha256"].items() if old["context_sha256"].get(f) != h
        ),
        "test_frozen": "not generated",
    }
    all_changed: dict[str, dict] = {}
    for split in SPLITS:
        o, n = old["items"][split], new["items"][split]
        assert o.keys() == n.keys(), "item ids differ"
        gold = sorted(t for t in o if o[t]["ground_truth"] != n[t]["ground_truth"])
        proof = sorted(t for t in o if o[t]["proof"] != n[t]["proof"])
        prompt = sorted(t for t in o if o[t]["prompt_sha256"] != n[t]["prompt_sha256"])
        delta = {
            t: str(
                Decimal(n[t]["ground_truth"]["primary_tax_brl"])
                - Decimal(o[t]["ground_truth"]["primary_tax_brl"])
            )
            for t in gold
        }
        for t in gold:
            all_changed[t] = {
                "old": o[t]["ground_truth"]["primary_tax_brl"],
                "new": n[t]["ground_truth"]["primary_tax_brl"],
            }
        report["splits"][split] = {
            "n_items": len(o),
            "n_gold_changed": len(gold),
            "n_proof_changed": len(proof),
            "n_closed_book_prompt_changed": len(prompt),
            "gold_changed_by_family": dict(sorted(Counter(o[t]["family"] for t in gold).items())),
            "gold_changed_by_year": dict(sorted(Counter(o[t]["as_of"][:4] for t in gold).items())),
            "fields_changed": dict(
                sorted(
                    Counter(
                        k
                        for t in gold
                        for k in n[t]["ground_truth"]
                        if o[t]["ground_truth"].get(k) != n[t]["ground_truth"][k]
                    ).items()
                )
            ),
            "primary_tax_brl_delta_min": min(delta.values(), key=Decimal) if delta else None,
            "primary_tax_brl_delta_max": max(delta.values(), key=Decimal) if delta else None,
            "n_primary_tax_brl_lower": sum(1 for d in delta.values() if Decimal(d) < 0),
            "primary_tax_brl": {t: {**all_changed[t], "delta": delta[t]} for t in gold},
            "proof_changed_only": sorted(set(proof) - set(gold)),
            "items_sha256_old": hashlib.sha256(
                json.dumps(o, sort_keys=True).encode("utf-8")
            ).hexdigest(),
            "items_sha256_new": hashlib.sha256(
                json.dumps(n, sort_keys=True).encode("utf-8")
            ).hexdigest(),
        }
    report["pilot_answers_on_changed_items"] = _pilot(all_changed)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "splits"}, indent=2))


if __name__ == "__main__":
    main()
