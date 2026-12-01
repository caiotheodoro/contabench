"""Recollection of the invalidated pilot rows of one model family (glm), state `both`.

Exact driver of the collection logged in this directory. It applies the same rules as
`scripts/recollection.py collect` (pending rows must equal the inventory's, exact call count,
append-only, dev/val_cal only) restricted to the runs whose model id contains FAMILY. Without
`--execute` it sends nothing. Run from the repository root:

    PYTHONPATH=src:scripts uv run python data/recollection/logs/glm/collect_glm.py --max-calls N [--execute]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import recollection as rc

FAMILY = "glm"
STATE = "both"
HERE = Path(__file__).resolve().parent
ROOT = rc.ROOT


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-calls", type=int, required=True)
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()

    inv = rc._load_inventory(ROOT)
    report = rc.pending_in_tree(ROOT)
    expected = rc.expected_pending(inv, STATE)
    todo = []
    for run in report["runs"]:
        if FAMILY not in run["model_id"]:
            continue
        want, have = set(expected[run["run"]]), set(run["pending"])
        if have - want or (want - have and not args.resume):
            print(f"{run['run']}: pending rows differ from the inventory", file=sys.stderr)
            return 1
        if run["pending"]:
            todo.append(run)
    total = sum(len(r["pending"]) for r in todo)
    for run in todo:
        print(f"{len(run['pending']):4d}  {run['command']}")
    if total != args.max_calls:
        print(f"--max-calls is {args.max_calls}, plan needs {total}", file=sys.stderr)
        return 1
    if not args.execute:
        print(f"{total:4d}  call(s) planned, nothing sent (no --execute)")
        return 0

    from contabench.harness.summaries import llm_run_summary, summary_path_for
    from contabench.harness.summaries import render_json as render_summary

    manifest = {
        "family": FAMILY,
        "state": STATE,
        "engine_sha256": report["engine_sha256"],
        "git_head": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip(),
        "started_utc": now(),
        "workers": args.workers,
        "planned_calls": total,
        "runs": [],
    }
    status = 0
    for run in todo:
        if run["kind"] != "llm_run" or run["split"] not in rc.PLANNABLE_SPLITS:
            print(f"{run['run']}: refused", file=sys.stderr)
            return 1
        cache = ROOT / run["raw_rows"]
        usage = cache.with_suffix(".usage.jsonl")
        before, usage_before = cache.read_bytes(), usage.read_bytes()
        entry = {
            "run": run["run"],
            "command_equivalent": run["command"],
            "raw_rows": run["raw_rows"],
            "pending": run["pending"],
            "raw_rows_sha256_before": sha(cache),
            "usage_sha256_before": sha(usage),
            "started_utc": now(),
        }
        error = None
        summary = None
        try:
            summary = llm_run_summary(
                arm=run["arm"],
                model_id=run["model_id"],
                split=run["split"],
                seed=run["seed"],
                prompt_variant=run["prompt_variant"],
                limit_per_family=run["limit_per_family"],
                max_tokens=run["max_tokens"],
                cache_path=cache,
                workers=args.workers,
            )
        except Exception as exc:  # recorded, never papered over
            error = f"{type(exc).__name__}: {exc}"
        after, usage_after = cache.read_bytes(), usage.read_bytes()
        new_rows = [json.loads(x) for x in after[len(before) :].splitlines()]
        new_usage = [json.loads(x) for x in usage_after[len(usage_before) :].splitlines()]
        entry.update(
            {
                "finished_utc": now(),
                "append_only": after.startswith(before) and usage_after.startswith(usage_before),
                "n_rows_appended": len(new_rows),
                "n_usage_rows_appended": len(new_usage),
                "n_appended_with_provenance": sum(1 for r in new_rows if r.get("provenance")),
                "appended_task_ids": sorted(r.get("task_id") for r in new_rows),
                "provider_models": sorted(
                    {str((r.get("provenance") or {}).get("provider_model")) for r in new_rows}
                ),
                "raw_rows_sha256_after": sha(cache),
                "usage_sha256_after": sha(usage),
                "error": error,
            }
        )
        ok = (
            error is None
            and entry["append_only"]
            and len(new_rows) == len(run["pending"])
            and entry["n_appended_with_provenance"] == len(new_rows)
        )
        entry["ok"] = ok
        if ok:
            summary_path_for(cache).write_text(render_summary(summary), encoding="utf-8")
            entry["summary_sha256_after"] = sha(summary_path_for(cache))
        else:
            status = 1
        manifest["runs"].append(entry)
        print(json.dumps({k: entry[k] for k in ("run", "n_rows_appended", "ok", "error")}))
    manifest["finished_utc"] = now()
    manifest["calls_answered"] = sum(r["n_rows_appended"] for r in manifest["runs"])
    out = HERE / "collection_manifest.json"
    out.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{manifest['calls_answered']:4d}  call(s) answered; manifest {out.relative_to(ROOT)}")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
