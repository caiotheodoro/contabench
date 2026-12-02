#!/usr/bin/env python3
"""Withdrawal of the 16 pilot run summaries (DECISIONS.md D043; choice (e) of D042).

The summaries could not be rebuilt from the committed answers: 240 of them were given to
prompts this tree no longer renders, and the provider refused the collection. `withdraw`
removes the summaries from the tree and moves each run's answer rows and usage sidecar,
unchanged, from `results/llm_runs/` to `data/withdrawn/pilot_d043/llm_runs/`, outside the
directory `make replay` accounts for. `data/manifests/pilot_withdrawal.json` names every file
with its SHA-256 and the commit that still holds the summaries.

    python scripts/pilot_withdrawal.py check      # manifest against the tree; no model call
    python scripts/pilot_withdrawal.py restore    # step 1 of the reversal: rows back in results/
    python scripts/pilot_withdrawal.py withdraw   # what wrote the manifest; refuses to run twice

No command here calls a model, reads a key, or generates a split. Nothing is deleted from git
history: `git show <base_commit>:<summary path>` prints each withdrawn summary.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "data/manifests/pilot_withdrawal.json"
INVENTORY = "data/manifests/recollection_inventory.json"
# Rows that became pending after the withdrawal (`scripts/recollection.py amend`). The manifest
# is a record of its date and is not rewritten; the number pending now is this file's total.
AMENDMENTS = "data/manifests/pilot_pending_amendments.json"
LLM_RUNS = "results/llm_runs"
WITHDRAWN_ROOT = "data/withdrawn/pilot_d043"
WITHDRAWN_RUNS = f"{WITHDRAWN_ROOT}/llm_runs"
DECISION = "D043"
WITHDRAWN_ON = "2026-12-01"
SCHEMA_VERSION = "1.0.0"
PENDING_STATE = "both"
RUN_PARAMETERS = (
    "model_id",
    "arm",
    "split",
    "seed",
    "prompt_variant",
    "limit_per_family",
    "max_tokens",
)
# Which gold each arm's withdrawn summaries were scored against, and the commit whose tree
# rebuilt them byte for byte (checked by `withdraw` against the object store).
GOLD_STATE_BY_ARM = {
    "arm0_parametric": {
        "scored_against": "gold_after_D039_before_D040",
        "summary_written_on_commit": "7bf9cd72c8f5999e58d51029e0cf354f445a4a0d",
        "note": (
            "Re-scored under D039 (Imposto Seletivo in the ICMS base); T2 still scored "
            "against the gold D040 replaced."
        ),
    },
    "arm1b_oracle_statute": {
        "scored_against": "gold_before_D039_and_D040",
        "summary_written_on_commit": "3a9dc37a92c0a3f8197d6d5efe4956e283a66a81",
        "note": "As scored before both gold fixes.",
    },
}
# The provider's refusals of the collection attempt (D042). No completion was returned.
QUOTA_EVIDENCE = (
    ("opencode-go/deepseek-v4.1-flash", "data/recollection/deepseek/provider_429.json"),
    ("opencode-go/deepseek-v4.1-flash", "data/recollection/deepseek/BLOCKED.md"),
    ("opencode-go/qwen3.8-flash", "data/recollection/qwen/provider_probe_429.txt"),
    ("opencode-go/qwen3.8-flash", "data/recollection/qwen/STATUS.md"),
    ("opencode-go/glm-5.3-flash", "data/recollection/logs/glm/03_provider_probe.log"),
    ("opencode-go/glm-5.3-flash", "data/recollection/logs/glm/BLOCKED.md"),
)
REVERSAL_STEPS = (
    "python scripts/pilot_withdrawal.py restore  (moves the answer rows and usage sidecars back "
    "to results/llm_runs, each checked against its SHA-256 here; summaries are not restored)",
    "make recollection-check STATE=both  (must list exactly the pending rows named here)",
    "python scripts/recollection.py collect --expect-state both --max-calls 240 --execute  "
    "(needs the operator's approval and provider quota; rewrites all 16 summaries)",
    "make baselines; contabench replay --rewrite-artifacts; delete this manifest and "
    "data/withdrawn/pilot_d043; make manifests; make audit-provenance",
    "README pilot rows from the new summaries; restore the summary-backed checks in "
    "tests/test_claims.py and tests/test_pilot_disclosure.py; a DECISIONS.md entry that "
    "reverses D043 and names the rows replaced",
)


class WithdrawalError(Exception):
    pass


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render_json(payload: Any) -> str:
    return json.dumps(payload, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def _n_rows(path: Path) -> int:
    return sum(1 for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip())


def _git(root: Path, *args: str) -> str | None:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def load_manifest(root: Path = ROOT) -> dict[str, Any] | None:
    path = root / MANIFEST
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _file_entry(root: Path, original: str, withdrawn: str | None = None) -> dict[str, Any]:
    path = root / original
    entry: dict[str, Any] = {"original_path": original}
    if withdrawn is not None:
        entry["withdrawn_path"] = withdrawn
    entry["sha256"] = sha256_file(path)
    entry["n_bytes"] = path.stat().st_size
    return entry


def build_manifest(root: Path, base_commit: str) -> dict[str, Any]:
    """Describe the withdrawal from a tree that still holds the summaries in `results/`."""
    inv = json.loads((root / INVENTORY).read_text(encoding="utf-8"))
    planned = {run["run"]: run for run in inv["runs"] if run["kind"] == "llm_run"}
    rows_by_run: dict[str, list[dict[str, Any]]] = {name: [] for name in planned}
    for row in inv["rows"]:
        if row["run"] in rows_by_run:
            rows_by_run[row["run"]].append(row)

    summaries = sorted((root / LLM_RUNS).glob("*_summary.json"))
    if not summaries:
        raise WithdrawalError(f"no summary under {LLM_RUNS}: nothing to withdraw")
    runs = []
    for summary in summaries:
        stem = summary.name.removesuffix("_summary.json")
        if stem not in planned:
            raise WithdrawalError(f"{stem}: not in {INVENTORY}")
        meta = json.loads(summary.read_text(encoding="utf-8"))
        for field in RUN_PARAMETERS:
            if field in planned[stem] and planned[stem][field] != meta[field]:
                raise WithdrawalError(f"{stem}: {field} differs between summary and inventory")
        rel = f"{LLM_RUNS}/{summary.name}"
        gold = GOLD_STATE_BY_ARM[meta["arm"]]
        blob = _git(root, "rev-parse", f"{base_commit}:{rel}")
        if blob is None or blob != _git(root, "hash-object", rel):
            raise WithdrawalError(f"{rel}: not the file of commit {base_commit}")
        if blob != _git(root, "rev-parse", f"{gold['summary_written_on_commit']}:{rel}"):
            raise WithdrawalError(f"{rel}: not the file of {gold['summary_written_on_commit']}")
        rows = rows_by_run[stem]
        pending = sorted(
            r["key"] for r in rows if r["states"][PENDING_STATE]["action"] == "recollect"
        )
        rescore = sorted(
            r["key"] for r in rows if r["states"][PENDING_STATE]["action"] == "rescore_only"
        )
        moved = [r for r in rows if r["states"][PENDING_STATE].get("gold_changed")]
        # arm0 summaries already carry the D039 re-score of T6; every other moved-gold answer
        # in a withdrawn summary was scored against the gold it replaced.
        stale_scored = sorted(
            r["key"]
            for r in moved
            if not (meta["arm"] == "arm0_parametric" and r["family"] == "T6_transition_calc")
        )
        raw = f"{LLM_RUNS}/{stem}.jsonl"
        usage = f"{LLM_RUNS}/{stem}.usage.jsonl"
        if planned[stem]["raw_rows_sha256"] != sha256_file(root / raw):
            raise WithdrawalError(f"{raw}: not the rows the inventory was planned on")
        raw_entry = _file_entry(root, raw, f"{WITHDRAWN_RUNS}/{stem}.jsonl")
        raw_entry["n_rows"] = _n_rows(root / raw)
        usage_entry = _file_entry(root, usage, f"{WITHDRAWN_RUNS}/{stem}.usage.jsonl")
        usage_entry["n_rows"] = _n_rows(root / usage)
        summary_entry = _file_entry(root, rel)
        summary_entry.update(
            git_blob=blob,
            removed_from_tree=True,
            recover_with=f"git show {base_commit}:{rel}",
            scored_against=gold["scored_against"],
            summary_written_on_commit=gold["summary_written_on_commit"],
        )
        runs.append(
            {
                "run": stem,
                **{field: meta[field] for field in RUN_PARAMETERS},
                "n_items": meta["n_items"],
                "summary": summary_entry,
                "raw_rows": raw_entry,
                "usage_rows": usage_entry,
                "n_pending": len(pending),
                "pending_by_family": dict(
                    sorted(
                        Counter(
                            r["family"]
                            for r in rows
                            if r["states"][PENDING_STATE]["action"] == "recollect"
                        ).items()
                    )
                ),
                "pending_keys": pending,
                "rescore_only_keys": rescore,
                "answers_scored_against_superseded_gold": stale_scored,
            }
        )
    if {run["run"] for run in runs} != set(planned):
        raise WithdrawalError("the summaries in the tree are not the inventory's model runs")

    by_family: Counter[str] = Counter()
    by_model: Counter[str] = Counter()
    for run in runs:
        by_family.update(run["pending_by_family"])
        by_model[run["model_id"]] += run["n_pending"]
    stale_by_family: Counter[str] = Counter()
    for run in runs:
        family_of = {r["key"]: r["family"] for r in rows_by_run[run["run"]]}
        stale_by_family.update(
            family_of[key] for key in run["answers_scored_against_superseded_gold"]
        )
    evidence = []
    for model_id, rel in QUOTA_EVIDENCE:
        evidence.append({"model_id": model_id, "path": rel, "sha256": sha256_file(root / rel)})
    return {
        "schema_version": SCHEMA_VERSION,
        "written_by": "scripts/pilot_withdrawal.py withdraw",
        "decision": DECISION,
        "withdrawn_on": WITHDRAWN_ON,
        "status": "withdrawn",
        "what_is_withdrawn": (
            "The 16 pilot run summaries under results/llm_runs and the README pilot rows and "
            "claims read from them. A temporary withdrawal of a measurement: the answer rows "
            "and usage sidecars are kept unchanged outside results/, and the summaries stay "
            "in git history."
        ),
        "base_commit": base_commit,
        "base_branch": "contabench-wave0-closure",
        "reason": {
            "replay": (
                "make replay could not rebuild any of the 16 summaries: answers were missing "
                "for prompts the tree renders (ReplayCacheMiss), 5 of 21 artifacts reproduced."
            ),
            "pending_answers": {
                "source": f"{INVENTORY} (totals.{PENDING_STATE})",
                "n_pending": sum(run["n_pending"] for run in runs),
                "n_runs": sum(1 for run in runs if run["n_pending"]),
                "n_answers_in_withdrawn_summaries": sum(run["n_items"] for run in runs),
                "by_family": dict(sorted(by_family.items())),
                "by_model": dict(sorted(by_model.items())),
                "n_rescore_only": sum(len(run["rescore_only_keys"]) for run in runs),
            },
            "mixed_gold": {
                "status": "the withdrawn summaries were not scored against one gold",
                "by_arm": GOLD_STATE_BY_ARM,
                "current_gold_decisions": ["D039", "D040"],
                "n_summaries_scored_against_current_gold": 0,
                "n_answers_scored_against_superseded_gold": sum(
                    len(run["answers_scored_against_superseded_gold"]) for run in runs
                ),
                "n_answers_scored_against_superseded_gold_by_family": dict(
                    sorted(stale_by_family.items())
                ),
            },
            "provider_quota": {
                "decision": "D042",
                "attempted_on": "2026-12-01",
                "http_status": 429,
                "error_type": "GoUsageLimitError",
                "limit": "weekly",
                "n_answers_collected": 0,
                "evidence": evidence,
            },
        },
        "tree_effect": {
            "summaries_removed_from_tree": len(runs),
            "raw_rows_moved_unchanged": len(runs),
            "usage_sidecars_moved_unchanged": len(runs),
            "withdrawn_dir": WITHDRAWN_RUNS,
            "why_moved": (
                "CONTRACTS.md section 8: every file under results/ is a result artifact with a "
                "rebuild rule or an input of one. Rows without a summary are neither, so they "
                "leave results/ and the replay gate is unchanged."
            ),
            "n_raw_rows": sum(run["raw_rows"]["n_rows"] for run in runs),
            "n_usage_rows": sum(run["usage_rows"]["n_rows"] for run in runs),
        },
        "not_withdrawn": [
            "results/dev_baselines.json",
            "MEASUREMENT_CARD.json",
            "results/t1_real (3 runs; no gold fix touched them and they replay)",
        ],
        "reversal": {
            "condition": (
                "The pending answers are collected with the operator's approval, by any of "
                "choices (a) to (d) of D042, and make replay passes with the summaries back."
            ),
            "steps": list(REVERSAL_STEPS),
        },
        "runs": runs,
    }


def withdraw(root: Path, base_commit: str) -> dict[str, Any]:
    if (root / MANIFEST).exists():
        raise WithdrawalError(f"{MANIFEST} exists: the pilot is already withdrawn")
    resolved = _git(root, "rev-parse", f"{base_commit}^{{commit}}")
    if resolved is None:
        raise WithdrawalError(f"base commit {base_commit} is not in the object store")
    manifest = build_manifest(root, resolved)
    (root / WITHDRAWN_RUNS).mkdir(parents=True, exist_ok=False)
    for run in manifest["runs"]:
        for entry in (run["raw_rows"], run["usage_rows"]):
            shutil.move(root / entry["original_path"], root / entry["withdrawn_path"])
        (root / run["summary"]["original_path"]).unlink()
    (root / MANIFEST).write_text(render_json(manifest), encoding="utf-8")
    return manifest


def check(root: Path = ROOT, manifest: dict[str, Any] | None = None) -> list[str]:
    """Why the tree is not the withdrawn state the manifest describes; empty when it is."""
    manifest = load_manifest(root) if manifest is None else manifest
    if manifest is None:
        return [f"{MANIFEST} is missing"]
    problems: list[str] = []
    listed: set[str] = set()
    for run in manifest["runs"]:
        summary = root / run["summary"]["original_path"]
        if summary.exists():
            problems.append(
                f"{run['summary']['original_path']}: a withdrawn summary is in the tree; "
                "remove it or reverse the withdrawal (DECISIONS.md D043)"
            )
        for kind in ("raw_rows", "usage_rows"):
            entry = run[kind]
            listed.add(entry["withdrawn_path"])
            path = root / entry["withdrawn_path"]
            if (root / entry["original_path"]).exists():
                problems.append(f"{entry['original_path']}: withdrawn rows are back in results/")
            if not path.exists():
                problems.append(f"{entry['withdrawn_path']}: withdrawn file is missing")
            elif sha256_file(path) != entry["sha256"]:
                problems.append(f"{entry['withdrawn_path']}: bytes differ from the manifest")
            elif _n_rows(path) != entry["n_rows"]:
                problems.append(f"{entry['withdrawn_path']}: row count differs from the manifest")
        if run["n_pending"] != len(run["pending_keys"]):
            problems.append(f"{run['run']}: n_pending is not the number of pending keys")
    folder = root / WITHDRAWN_ROOT
    on_disk = (
        {p.relative_to(root).as_posix() for p in folder.rglob("*") if p.is_file()}
        if folder.is_dir()
        else set()
    )
    for extra in sorted(on_disk - listed):
        problems.append(f"{extra}: under {WITHDRAWN_ROOT} and not in the manifest")
    pending = manifest["reason"]["pending_answers"]
    if pending["n_pending"] != sum(run["n_pending"] for run in manifest["runs"]):
        problems.append("pending total is not the sum over runs")
    inventory = root / INVENTORY
    if inventory.exists():
        inv = json.loads(inventory.read_text(encoding="utf-8"))
        total = inv["totals"][PENDING_STATE]
        if pending["n_pending"] != total["min_api_calls"]:
            problems.append(f"pending total differs from {INVENTORY}")
        if pending["n_runs"] != total["n_runs_needing_calls"]:
            problems.append(f"runs with pending answers differ from {INVENTORY}")
        planned: dict[str, list[str]] = {}
        for row in inv["rows"]:
            if row["states"][PENDING_STATE]["action"] == "recollect":
                planned.setdefault(row["run"], []).append(row["key"])
        for run in manifest["runs"]:
            if sorted(planned.get(run["run"], [])) != run["pending_keys"]:
                problems.append(f"{run['run']}: pending keys differ from {INVENTORY}")
    else:
        problems.append(f"{INVENTORY} is missing")
    for item in manifest["reason"]["provider_quota"]["evidence"]:
        path = root / item["path"]
        if not path.exists():
            problems.append(f"{item['path']}: quota evidence is missing")
        elif sha256_file(path) != item["sha256"]:
            problems.append(f"{item['path']}: quota evidence differs from the manifest")
    try:
        pending_counts(root, manifest)
    except WithdrawalError as exc:
        problems.append(str(exc))
    return problems


def pending_counts(root: Path = ROOT, manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    """Answers pending, read from the two files that hold the counts. Nothing is typed here.

    `in_manifest` is the manifest's total, as written on the day of the withdrawal. `added` is
    what `AMENDMENTS` adds since, by decision, and `now` is that file's total. Without the
    register, nothing was added and `now` is the manifest's total.
    """
    manifest = load_manifest(root) if manifest is None else manifest
    if manifest is None:
        raise WithdrawalError(f"{MANIFEST} is missing")
    in_manifest = manifest["reason"]["pending_answers"]["n_pending"]
    path = root / AMENDMENTS
    if not path.exists():
        return {"in_manifest": in_manifest, "added": 0, "decisions": [], "now": in_manifest}
    register = json.loads(path.read_text(encoding="utf-8"))
    totals = register["totals"]
    added = sum(entry["n_rows"] for entry in register["amendments"])
    if totals["n_pending_in_inventory"] != in_manifest:
        raise WithdrawalError(f"{AMENDMENTS}: n_pending_in_inventory differs from the manifest")
    if totals["n_pending_added"] != added:
        raise WithdrawalError(f"{AMENDMENTS}: n_pending_added is not the sum over amendments")
    if totals["n_pending"] != in_manifest + added:
        raise WithdrawalError(
            f"{AMENDMENTS}: n_pending is not the manifest's total plus the rows added"
        )
    return {
        "in_manifest": in_manifest,
        "added": added,
        "decisions": [entry["decision"] for entry in register["amendments"]],
        "now": totals["n_pending"],
    }


def pending_line(counts: dict[str, Any]) -> str:
    """The sentence `check` prints about pending answers."""
    if not counts["added"]:
        return f"{counts['now']} answers pending (the manifest's count; no later amendment)"
    return (
        f"{counts['now']} answers pending: {counts['in_manifest']} named in the manifest as "
        f"written, {counts['added']} added since by {', '.join(counts['decisions'])} ({AMENDMENTS})"
    )


def check_history(root: Path = ROOT, manifest: dict[str, Any] | None = None) -> list[str] | None:
    """The withdrawn summaries are still in git history. `None` when the commit is not here."""
    manifest = load_manifest(root) if manifest is None else manifest
    if manifest is None:
        return [f"{MANIFEST} is missing"]
    base = manifest["base_commit"]
    if _git(root, "cat-file", "-e", f"{base}^{{commit}}") is None:
        return None
    problems = []
    for run in manifest["runs"]:
        for kind in ("summary", "raw_rows", "usage_rows"):
            entry = run[kind]
            done = subprocess.run(
                ["git", "show", f"{base}:{entry['original_path']}"], cwd=root, capture_output=True
            )
            if done.returncode != 0:
                problems.append(f"{entry['original_path']}: not in commit {base}")
            elif hashlib.sha256(done.stdout).hexdigest() != entry["sha256"]:
                problems.append(f"{entry['original_path']}: differs from commit {base}")
    return problems


def restore(root: Path = ROOT) -> list[str]:
    """Reversal step 1: move the withdrawn rows back to `results/llm_runs`, bytes checked.

    Summaries are not restored: they were stale, and the collection rewrites all of them.
    Until it has, `make replay` fails on the restored rows (no summary accounts for them).
    """
    manifest = load_manifest(root)
    if manifest is None:
        raise WithdrawalError(f"{MANIFEST} is missing")
    moves = []
    for run in manifest["runs"]:
        for kind in ("raw_rows", "usage_rows"):
            entry = run[kind]
            src, dst = root / entry["withdrawn_path"], root / entry["original_path"]
            if not src.exists():
                raise WithdrawalError(f"{entry['withdrawn_path']}: missing")
            if sha256_file(src) != entry["sha256"]:
                raise WithdrawalError(f"{entry['withdrawn_path']}: bytes differ from the manifest")
            if dst.exists():
                raise WithdrawalError(f"{entry['original_path']}: already exists")
            moves.append((src, dst))
    (root / LLM_RUNS).mkdir(parents=True, exist_ok=True)
    for src, dst in moves:
        shutil.move(src, dst)
    return [dst.relative_to(root).as_posix() for _, dst in moves]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="manifest against the tree and the recollection inventory")
    sub.add_parser("restore", help="move the withdrawn rows back to results/llm_runs")
    wd = sub.add_parser("withdraw", help="remove the summaries, move the rows, write the manifest")
    wd.add_argument("--base-commit", required=True)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "withdraw":
            manifest = withdraw(ROOT, args.base_commit)
            print(f"pilot withdrawal: {len(manifest['runs'])} runs withdrawn; {MANIFEST} written")
            return 0
        if args.cmd == "restore":
            moved = restore(ROOT)
            print(f"pilot withdrawal: {len(moved)} files moved back to {LLM_RUNS}")
            return 0
        problems = check(ROOT)
        history = check_history(ROOT)
        for line in [*problems, *(history or [])]:
            print(f"pilot withdrawal: {line}", file=sys.stderr)
        if problems or history:
            return 1
        manifest = load_manifest(ROOT)
        assert manifest is not None
        note = "" if history is not None else "; base commit not in this clone, history not checked"
        print(
            f"pilot withdrawal: {len(manifest['runs'])} runs withdrawn ({DECISION}), "
            f"{pending_line(pending_counts(ROOT, manifest))}; "
            f"rows unchanged under {WITHDRAWN_RUNS}{note}"
        )
        return 0
    except WithdrawalError as exc:
        print(f"pilot withdrawal: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
