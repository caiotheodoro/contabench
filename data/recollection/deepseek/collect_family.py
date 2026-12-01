"""Collect the invalidated pilot rows of one model family, and nothing else.

`scripts/recollection.py collect` answers every pending row of every run. This driver uses the
same check and the same harness call, restricted to the runs whose `model_id` contains
`--family`, so three families can be collected on three branches. It adds no selection rule:
the rows sent are the rows whose stored `prompt_sha256` differs from the prompt this tree
renders (`run_api_arm`), and the driver refuses unless they are rows the inventory plans.

Per run it checks that the answer file and the usage sidecar were appended to and not
rewritten, that the appended rows are exactly the pending ones, and that each carries a
`provenance` object (CONTRACTS.md section 9). It writes a manifest and a log beside itself.
`test_frozen` and seed 999 are refused. Without `--execute` nothing is sent.

    PYTHONPATH=src:scripts python data/recollection/deepseek/collect_family.py \
        --family deepseek --max-calls N [--execute] [--resume] [--workers W]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import recollection as rc  # noqa: E402

ALLOWED_SPLITS = ("dev", "val_cal")
FROZEN_SEED = 999


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--family", required=True)
    ap.add_argument("--max-calls", type=int, required=True)
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--state", default="both")
    args = ap.parse_args()

    out_dir = HERE
    log_path = out_dir / "execution.log"
    manifest_path = out_dir / "manifest.json"

    def log(msg: str) -> None:
        line = f"{now()} {msg}"
        print(line, flush=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    inv = json.loads((ROOT / rc.INVENTORY).read_text(encoding="utf-8"))
    # The key is taken out of the environment for the probe, as `make recollection-check` does.
    report = rc.pending_in_tree(ROOT)
    # Other families may or may not have been collected in this tree; a pending row the plan
    # does not list is refused either way.
    problems = rc.diff_against_inventory(report, inv, args.state, subset_ok=True)
    if problems:
        log("REFUSED: pending rows are not the inventory's: " + "; ".join(problems))
        return 1
    expected = rc.expected_pending(inv, args.state)
    todo = [r for r in report["runs"] if args.family in r["model_id"] and r["pending"]]
    for run in todo:
        if run["kind"] != "llm_run":
            log(f"REFUSED: {run['run']}: no collection rule for kind {run['kind']}")
            return 1
        if run["split"] not in ALLOWED_SPLITS or run["seed"] == FROZEN_SEED:
            log(f"REFUSED: {run['run']}: split {run['split']} seed {run['seed']}")
            return 1
        if not args.resume and run["pending"] != expected[run["run"]]:
            log(f"REFUSED: {run['run']}: partly collected; pass --resume")
            return 1
    total = sum(len(r["pending"]) for r in todo)
    log(
        f"plan family={args.family} state={args.state} engine={report['engine_sha256'][:12]} "
        f"head={git('rev-parse', 'HEAD')} runs={len(todo)} calls={total} "
        f"execute={args.execute} resume={args.resume} workers={args.workers}"
    )
    for run in todo:
        log(f"  {len(run['pending']):3d}  {run['command']}")
    if total != args.max_calls:
        log(f"REFUSED: --max-calls is {args.max_calls} and the plan needs {total}")
        return 1
    if not args.execute:
        log("nothing sent (no --execute)")
        return 0
    if not os.environ.get("OPENCODE_API_KEY"):
        log("BLOCKED: OPENCODE_API_KEY is not set; nothing sent")
        return 1

    from contabench.harness.summaries import llm_run_summary, summary_path_for
    from contabench.harness.summaries import render_json as render_summary

    manifest: dict[str, Any] = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.exists()
        else {"schema_version": 1, "family": args.family, "state": args.state, "passes": []}
    )
    this_pass: dict[str, Any] = {
        "started_utc": now(),
        "head_commit": git("rev-parse", "HEAD"),
        "engine_sha256": report["engine_sha256"],
        "inventory_sha256": sha((ROOT / rc.INVENTORY).read_bytes()),
        "argv": sys.argv[1:],
        "workers": args.workers,
        "calls_planned": total,
        "runs": [],
    }
    manifest["passes"].append(this_pass)

    def save() -> None:
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    failed = False
    for run in todo:
        cache = ROOT / run["raw_rows"]
        usage = cache.with_suffix(".usage.jsonl")
        before, before_u = cache.read_bytes(), usage.read_bytes()
        entry: dict[str, Any] = {
            "run": run["run"],
            "command": run["command"],
            "raw_rows": run["raw_rows"],
            "pending": run["pending"],
            "rows_sha256_before": sha(before),
            "usage_sha256_before": sha(before_u),
            "started_utc": now(),
        }
        this_pass["runs"].append(entry)
        log(f"start {run['run']} pending={len(run['pending'])}")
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
        except Exception as exc:  # transport failure: rows already appended are kept
            error = f"{type(exc).__name__}: {exc}"
        after, after_u = cache.read_bytes(), usage.read_bytes()
        entry["ended_utc"] = now()
        entry["rows_sha256_after"] = sha(after)
        entry["usage_sha256_after"] = sha(after_u)
        if not after.startswith(before) or not after_u.startswith(before_u):
            entry["error"] = "committed rows were rewritten, not appended to"
            save()
            log(f"FAILED {run['run']}: {entry['error']}")
            return 1
        new = [json.loads(ln) for ln in after[len(before) :].decode("utf-8").splitlines() if ln]
        new_u = [
            json.loads(ln) for ln in after_u[len(before_u) :].decode("utf-8").splitlines() if ln
        ]
        ids = [row["task_id"] for row in new]
        entry["n_rows_appended"] = len(new)
        entry["n_usage_rows_appended"] = len(new_u)
        entry["appended_task_ids"] = ids
        entry["n_rows_with_provenance"] = sum(1 for row in new if row.get("provenance"))
        prov = [row["provenance"] for row in new if row.get("provenance")]
        entry["provider_models"] = sorted({str(p.get("provider_model")) for p in prov})
        entry["endpoints"] = sorted({str(p.get("endpoint")) for p in prov})
        entry["finish_reasons"] = {
            k: sum(1 for p in prov if str(p.get("finish_reason")) == k)
            for k in sorted({str(p.get("finish_reason")) for p in prov})
        }
        entry["transport_attempts"] = sum(int(p.get("attempts") or 0) for p in prov)
        entry["n_parsed_ok"] = sum(1 for row in new if row.get("parsed_ok"))
        entry["first_request_started_utc"] = min(
            (p["request_started_utc"] for p in prov), default=None
        )
        entry["last_response_received_utc"] = max(
            (p["response_received_utc"] for p in prov), default=None
        )
        bad = []
        if set(ids) - set(run["pending"]) or len(set(ids)) != len(ids):
            bad.append("a row was appended that was not pending, or twice")
        if entry["n_rows_with_provenance"] != len(new):
            bad.append("an appended row has no provenance")
        if len(new_u) != len(new):
            bad.append("usage rows appended differ from answer rows appended")
        if error is None and sorted(ids) != run["pending"]:
            bad.append("appended rows are not the pending rows")
        if bad:
            entry["error"] = "; ".join(bad)
            save()
            log(f"FAILED {run['run']}: {entry['error']}")
            return 1
        if error is not None:
            entry["error"] = error
            failed = True
            log(f"INTERRUPTED {run['run']}: appended {len(new)} of {len(run['pending'])}: {error}")
        else:
            path = summary_path_for(cache)
            path.write_text(render_summary(summary), encoding="utf-8")
            entry["summary"] = path.relative_to(ROOT).as_posix()
            entry["summary_sha256"] = sha(path.read_bytes())
            log(
                f"done  {run['run']} appended={len(new)} parsed_ok={entry['n_parsed_ok']} "
                f"provider_models={entry['provider_models']} finish={entry['finish_reasons']} "
                f"attempts={entry['transport_attempts']}"
            )
        save()
    this_pass["ended_utc"] = now()
    this_pass["rows_appended"] = sum(r.get("n_rows_appended", 0) for r in this_pass["runs"])
    save()
    log(f"pass ended: {this_pass['rows_appended']} row(s) appended of {total} planned")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
