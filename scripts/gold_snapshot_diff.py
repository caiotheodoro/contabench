"""Per-item hashes of gold and prompts for `dev` and `val_cal`, and the diff of two snapshots.

A change to an engine rule or to a prompt has to say which items it moved. `snapshot` writes one
row per item at the current checkout; `diff` compares two snapshots and writes the counts a
`DECISIONS.md` entry quotes. `test_frozen` is never generated here.

    PYTHONPATH=src python scripts/gold_snapshot_diff.py snapshot --out tmp/before.json   # at the base commit
    PYTHONPATH=src python scripts/gold_snapshot_diff.py snapshot --out tmp/after.json    # at the new commit
    PYTHONPATH=src python scripts/gold_snapshot_diff.py diff tmp/before.json tmp/after.json --out <artifact>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from decimal import Decimal
from pathlib import Path

from contabench.generators.suite import generate_full_split
from contabench.harness.api_runner import build_arm_prompt, prompt_sha256
from contabench.rules.statute_corpus import FAMILY_RULES, oracle_context

ROOT = Path(__file__).resolve().parents[1]
SPLITS = ("dev", "val_cal")
N_PER_FAMILY = 100


def _sha(obj: object) -> str:
    text = obj if isinstance(obj, str) else json.dumps(obj, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def snapshot() -> dict:
    rows: dict[str, dict] = {}
    for split in SPLITS:
        items, _ = generate_full_split(split=split, n_per_family=N_PER_FAMILY)
        for it in items:
            rows[it.task_id] = {
                "split": split,
                "family": it.family,
                "as_of": it.as_of.isoformat(),
                "primary_tax_brl": str(it.ground_truth.get("primary_tax_brl")),
                "rules_cited": sorted({s.rule_id for s in it.proof_dag}),
                "gold_sha256": _sha(
                    {
                        "ground_truth": it.ground_truth,
                        "proof_dag": [s.model_dump(mode="json") for s in it.proof_dag],
                    }
                ),
                "prompt_sha256": _sha(it.prompt_pt),
            }
    return {
        "commit": _git("rev-parse", "HEAD"),
        "worktree_dirty": bool(_git("status", "--porcelain", "--untracked-files=no")),
        "n_per_family": N_PER_FAMILY,
        "splits": list(SPLITS),
        "statute_context_sha256": {fam: _sha(oracle_context(fam)) for fam in sorted(FAMILY_RULES)},
        "items": rows,
    }


def diff(before: dict, after: dict) -> dict:
    b, a = before["items"], after["items"]
    assert before["n_per_family"] == after["n_per_family"]
    gold_changed = sorted(t for t in b if t in a and b[t]["gold_sha256"] != a[t]["gold_sha256"])
    tax_changed = [t for t in gold_changed if b[t]["primary_tax_brl"] != a[t]["primary_tax_brl"]]
    prompt_changed = sorted(
        t for t in b if t in a and b[t]["prompt_sha256"] != a[t]["prompt_sha256"]
    )

    def by(tasks: list[str], rows: dict) -> dict[str, int]:
        counts = Counter(
            f"{rows[t]['split']}|{rows[t]['family']}|{rows[t]['as_of']}" for t in tasks
        )
        return dict(sorted(counts.items()))

    ratios = Counter()
    rules_added = Counter()
    rules_removed = Counter()
    for t in tax_changed:
        old, new = Decimal(b[t]["primary_tax_brl"]), Decimal(a[t]["primary_tax_brl"])
        ratios[f"{a[t]['family']}|{a[t]['as_of']}|{(new / old).quantize(Decimal('0.0001'))}"] += 1
    for t in gold_changed:
        for rule in sorted(set(a[t]["rules_cited"]) - set(b[t]["rules_cited"])):
            rules_added[rule] += 1
        for rule in sorted(set(b[t]["rules_cited"]) - set(a[t]["rules_cited"])):
            rules_removed[f"{a[t]['family']}|{a[t]['as_of']}|{rule}"] += 1
    examples = {
        t: {
            "as_of": a[t]["as_of"],
            "primary_tax_brl_before": b[t]["primary_tax_brl"],
            "primary_tax_brl_after": a[t]["primary_tax_brl"],
            "rules_cited_before": b[t]["rules_cited"],
            "rules_cited_after": a[t]["rules_cited"],
        }
        for t in tax_changed[:3]
    }
    return {
        "before_commit": before["commit"],
        "after_commit": after["commit"],
        "after_worktree_dirty": after["worktree_dirty"],
        "splits": after["splits"],
        "n_per_family": after["n_per_family"],
        "n_items_before": len(b),
        "n_items_after": len(a),
        "task_ids_added_or_removed": sorted(set(a) ^ set(b)),
        "gold_changed": {"n": len(gold_changed), "by_split_family_date": by(gold_changed, a)},
        "primary_tax_changed": {
            "n": len(tax_changed),
            "by_split_family_date": by(tax_changed, a),
            "after_over_before_by_family_date": dict(sorted(ratios.items())),
        },
        "rules_added_to_proofs": dict(sorted(rules_added.items())),
        "rules_removed_from_proofs": dict(sorted(rules_removed.items())),
        "prompt_changed": {"n": len(prompt_changed), "by_split_family_date": by(prompt_changed, a)},
        "statute_context_changed": sorted(
            fam
            for fam in after["statute_context_sha256"]
            if before["statute_context_sha256"].get(fam) != after["statute_context_sha256"][fam]
        ),
        "examples": examples,
        "gold_changed_task_ids": gold_changed,
    }


def pilot_superseded(run_dir: Path, gold_changed: set[str]) -> dict:
    """Committed pilot answers whose stored prompt hash is not the prompt the item has now.

    Such an answer was given to an earlier wording or context; its run summary was scored against
    the gold of that time and is not recomputed here.
    """
    by_split = {
        split: {it.task_id: it for it in generate_full_split(split, n_per_family=N_PER_FAMILY)[0]}
        for split in SPLITS
    }
    runs: dict[str, dict] = {}
    total: Counter[str] = Counter()
    n_rows = 0
    n_gold_changed = 0
    for path in sorted(run_dir.glob("*.jsonl")):
        if path.name.endswith(".usage.jsonl"):
            continue
        rows = [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]
        latest = {r["task_id"]: r for r in rows}  # the runner keeps the last row per task
        stale: Counter[str] = Counter()
        for task_id, row in latest.items():
            item = by_split[task_id.split("_T")[0]][task_id]
            prompt = build_arm_prompt(item, arm=row["arm"], prompt_variant=row["prompt_variant"])
            if row.get("prompt_sha256") != prompt_sha256(prompt):
                stale[item.family] += 1
        n_rows += len(latest)
        n_gold_changed += len(gold_changed & set(latest))
        total.update(stale)
        runs[path.name] = {
            "n_answers": len(latest),
            "superseded_by_family": dict(sorted(stale.items())),
        }
    return {
        "run_dir": str(run_dir),
        "n_runs": len(runs),
        "n_answers": n_rows,
        "n_superseded": sum(total.values()),
        "superseded_by_family": dict(sorted(total.items())),
        "n_answers_scored_against_gold_that_changed": n_gold_changed,
        "runs": runs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    snap = sub.add_parser("snapshot")
    snap.add_argument("--out", type=Path, required=True)
    dif = sub.add_parser("diff")
    dif.add_argument("before", type=Path)
    dif.add_argument("after", type=Path)
    dif.add_argument("--out", type=Path, required=True)
    dif.add_argument(
        "--pilot-dir", type=Path, default=None, help="also count superseded pilot answers"
    )
    args = parser.parse_args()
    if args.cmd == "snapshot":
        result = snapshot()
    else:
        result = diff(
            json.loads(args.before.read_text("utf-8")), json.loads(args.after.read_text("utf-8"))
        )
        if args.pilot_dir is not None:
            result["pilot_answers_superseded"] = pilot_superseded(
                args.pilot_dir, set(result["gold_changed_task_ids"])
            )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
