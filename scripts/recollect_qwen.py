"""Collect the pending pilot rows of one model family, and only those.

`scripts/recollection.py collect` answers every run of the plan in one go. This driver takes the
same plan (`data/manifests/recollection_inventory.json`, state `both`) and restricts it to the
runs whose `model_id` contains FAMILY, so that model families can be collected in separate
lanes. It refuses unless the pending rows of those runs are exactly the planned ones, calls the
ordinary harness (`llm_run_summary`), and verifies that the answer file and the usage sidecar
were appended to, never rewritten. `test_frozen` is refused.

Without `--execute` it prints the plan and sends nothing. With it, it writes
`data/recollection/qwen/manifest.json`: file hashes before and after, and for every appended row
the provider's own model string and response id as stored in the row's `provenance` block.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import recollection as rc  # noqa: E402

FAMILY = "qwen"
STATE = "both"
OUT = ROOT / "data" / "recollection" / FAMILY / "manifest.json"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _lines(data: bytes) -> list[dict]:
    return [json.loads(ln) for ln in data.decode("utf-8").splitlines() if ln.strip()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-calls", type=int, required=True)
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args(argv)

    inv = rc._load_inventory(ROOT)
    expected = rc.expected_pending(inv, STATE)
    report = rc.pending_in_tree(ROOT)
    runs = [r for r in report["runs"] if FAMILY in r["model_id"]]
    problems = []
    for run in runs:
        want, have = set(expected.get(run["run"], [])), set(run["pending"])
        if have - want or (want - have and not args.resume):
            problems.append(
                f"{run['run']}: {sorted(have - want)} pending and not planned, "
                f"{sorted(want - have)} planned and not pending"
            )
    if problems:
        print("pending rows differ from the inventory:\n" + "\n".join(problems), file=sys.stderr)
        return 1
    todo = [r for r in runs if r["pending"]]
    total = sum(len(r["pending"]) for r in todo)
    print(f"engine {report['engine_sha256']}; family {FAMILY!r}; {total} call(s) pending")
    for run in todo:
        print(f"{len(run['pending']):4d}  {run['run']}\n      {run['command']}")
    if total != args.max_calls:
        print(f"--max-calls is {args.max_calls}; the plan needs {total}", file=sys.stderr)
        return 1
    if not args.execute:
        print("dry run: nothing sent")
        return 0

    from contabench.harness.summaries import llm_run_summary, summary_path_for
    from contabench.harness.summaries import render_json as render_summary

    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    manifest = {
        "family": FAMILY,
        "state": STATE,
        "engine_sha256": report["engine_sha256"],
        "git_head_at_collection": head,
        "started_utc": _now(),
        "workers": args.workers,
        "resume": args.resume,
        "runs": [],
    }
    for run in todo:
        if run["kind"] != "llm_run" or run["split"] not in rc.PLANNABLE_SPLITS:
            print(f"{run['run']}: refused (kind {run['kind']}, split {run['split']})")
            return 1
        cache = ROOT / run["raw_rows"]
        usage = cache.with_suffix(".usage.jsonl")
        before, usage_before = cache.read_bytes(), usage.read_bytes()
        started = _now()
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
        after, usage_after = cache.read_bytes(), usage.read_bytes()
        if not after.startswith(before) or not usage_after.startswith(usage_before):
            print(f"{run['run']}: committed rows were rewritten, not appended to", file=sys.stderr)
            return 1
        added = _lines(after[len(before) :])
        usage_added = _lines(usage_after[len(usage_before) :])
        keys = sorted(r["task_id"] for r in added)
        if keys != sorted(run["pending"]) or len(usage_added) != len(added):
            print(f"{run['run']}: appended {keys}, planned {run['pending']}", file=sys.stderr)
            return 1
        if any(r.get("provenance") is None for r in added):
            print(f"{run['run']}: an appended row has no provenance", file=sys.stderr)
            return 1
        summary_path_for(cache).write_text(render_summary(summary), encoding="utf-8")
        manifest["runs"].append(
            {
                "run": run["run"],
                "command_equivalent": run["command"],
                "raw_rows": run["raw_rows"],
                "started_utc": started,
                "finished_utc": _now(),
                "raw_rows_sha256_before": rc.sha256_bytes(before),
                "raw_rows_sha256_after": rc.sha256_bytes(after),
                "usage_sha256_before": rc.sha256_bytes(usage_before),
                "usage_sha256_after": rc.sha256_bytes(usage_after),
                "n_rows_before": len(_lines(before)),
                "n_rows_appended": len(added),
                "n_usage_rows_appended": len(usage_added),
                "n_appended_unparsed": sum(1 for r in added if not r["parsed_ok"]),
                "appended_list_cost_usd": round(
                    sum(u.get("list_cost_usd") or 0 for u in usage_added), 6
                ),
                "appended": [
                    {
                        "task_id": r["task_id"],
                        "prompt_sha256": r["prompt_sha256"],
                        "parsed_ok": r["parsed_ok"],
                        "provider_model": r["provenance"]["provider_model"],
                        "response_id": r["provenance"]["response_id"],
                        "finish_reason": r["provenance"]["finish_reason"],
                        "attempts": r["provenance"]["attempts"],
                        "request_started_utc": r["provenance"]["request_started_utc"],
                        "response_received_utc": r["provenance"]["response_received_utc"],
                        "raw_text_sha256": r["provenance"]["raw_text_sha256"],
                    }
                    for r in added
                ],
            }
        )
        manifest["finished_utc"] = _now()
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{run['run']}: {len(added)} row(s) appended")
    print(f"done: {sum(r['n_rows_appended'] for r in manifest['runs'])} row(s); {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
