"""Runtime controls for the strict-parsing unwalked-pair rehearsal runbook.

This helper records the machine/interpreter context, checks the environment of one planned
run, archives the durable artifacts of a finished run, compares two file trees byte for byte,
and collects the archived runs of the four-run matrix. It never walks a migration itself,
never signs anything, calls no model and builds no `test_frozen` item. The rehearsal harness
itself is `scripts/strict_json_migration.py`; this file does not edit or replace it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT / "src", ROOT / "scripts"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import strict_json_migration as migration  # noqa: E402
import strict_json_unwalked_pair_design as design  # noqa: E402

SECRET_ENV = ("OPENCODE_API_KEY", "CONTABENCH_API_KEY", "CONTABENCH_API_BASE_URL")
CACHE_NAMES = set(migration.CACHE_DIRS) | {".git", ".venv"}
RUNS = tuple(row["run"] for row in design.RUNS)
FIXED_ENV = {
    "R1": {"LC_ALL": "C.UTF-8", "TZ": "UTC", "PYTHONHASHSEED": "0"},
    "R2": {"LC_ALL": "C.UTF-8", "TZ": "UTC", "PYTHONHASHSEED": "0"},
    "R3": {"LC_ALL": "C", "TZ": "America/Sao_Paulo", "PYTHONHASHSEED": "random"},
    "R4": {"LC_ALL": "C.UTF-8", "TZ": "UTC", "PYTHONHASHSEED": "0"},
}
# Hosted workflow order. R3 and R4 use the first interpreter, as D169 specifies.
RUN_INTERPRETER = {"R1": 0, "R2": 1, "R3": 0, "R4": 0}
ARCHIVED = (
    migration.MANIFEST_REL,
    migration.RUN_REL,
    migration.PROGRESS_REL,
    migration.DOC_REL,
)


def dumps(value: Any) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args], text=True, capture_output=True, check=False
    )


def git_state(root: Path = ROOT) -> dict[str, Any]:
    inside = _git(root, "rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return {"inside_work_tree": False}
    head = _git(root, "rev-parse", "HEAD")
    status = _git(root, "status", "--porcelain")
    lines = status.stdout.splitlines() if status.returncode == 0 else []
    return {
        "inside_work_tree": True,
        "head": head.stdout.strip() if head.returncode == 0 else None,
        "status_porcelain_lines": len(lines),
        "clean": status.returncode == 0 and not lines,
    }


def machine_context(root: Path = ROOT) -> dict[str, Any]:
    """Facts of the machine and interpreter, with secret environment values never copied."""
    return {
        "schema_version": 1,
        "what_this_is": "the context of one strict-parsing rehearsal control run; no secret value",
        "collected_at_utc": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "python": {
            "version": platform.python_version(),
            "implementation": platform.python_implementation(),
            "executable": sys.executable,
            "version_info": list(sys.version_info[:3]),
        },
        "platform": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "node": platform.node(),
            "system": platform.system(),
            "release": platform.release(),
        },
        "environment": {name: os.environ.get(name) for name in ("LC_ALL", "TZ", "PYTHONHASHSEED")},
        "secret_environment_names_present": sorted(
            name for name in SECRET_ENV if name in os.environ
        ),
        "cwd": str(Path.cwd()),
        "git": git_state(root),
    }


def hosted_interpreters() -> list[str]:
    """The hosted workflow's interpreter matrix, in its own order."""
    import re

    workflow = (ROOT / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
    found = re.search(r"python:\s*\[([^\]]*)\]", workflow)
    if not found:
        return []
    return [v.strip().strip("\"'") for v in found.group(1).split(",")]


def expected_interpreter(run: str) -> str:
    hosted = hosted_interpreters()
    index = RUN_INTERPRETER[run]
    return hosted[index] if index < len(hosted) else "unknown"


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _dir_empty_or_absent(path: Path) -> bool:
    return not path.exists() or (path.is_dir() and not any(path.iterdir()))


def proposed_scenarios() -> dict[str, str]:
    report = design.build()
    return {
        p["proposed_scenario"]["name"]: p["pair"]
        for p in report["pairs"]
        if p["state"] == "unwalked"
    }


def preflight(
    run: str,
    work_dir: Path,
    log_dir: Path,
    root: Path = ROOT,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Whether one run could start, without starting it. `ready` is necessary, not sufficient."""
    env = dict(os.environ if env is None else env)
    checks: list[dict[str, Any]] = []

    def check(name: str, held: bool, what: str) -> None:
        checks.append({"check": name, "held": bool(held), "what": what})

    check("run_is_in_the_matrix", run in RUNS, f"run is one of {', '.join(RUNS)}")
    expected_env = FIXED_ENV.get(run, {})
    check(
        "environment_is_the_matrix_row",
        all(env.get(k) == v for k, v in expected_env.items()),
        "; ".join(f"{k}={v}" for k, v in expected_env.items()) or "no fixed environment",
    )
    check(
        "no_secret_environment_name",
        not any(name in env for name in SECRET_ENV),
        "OPENCODE_API_KEY, CONTABENCH_API_KEY and CONTABENCH_API_BASE_URL are absent",
    )
    major_minor = f"{sys.version_info.major}.{sys.version_info.minor}"
    expected_python = expected_interpreter(run) if run in RUN_INTERPRETER else "unknown"
    check(
        "interpreter_is_the_matrix_row",
        major_minor == expected_python,
        f"Python {expected_python}; running interpreter is {major_minor}",
    )
    check(
        "work_dir_outside_the_repository",
        not _inside(work_dir, root),
        "copies and checkpoints are outside every repository checkout",
    )
    check(
        "log_dir_outside_the_repository",
        not _inside(log_dir, root),
        "durable logs are outside the checkout so archiving cannot overwrite tracked files",
    )
    check(
        "work_dir_empty_or_absent",
        _dir_empty_or_absent(work_dir),
        "a new run cannot resume another run by accident",
    )
    state = git_state(root)
    check(
        "tree_is_a_git_worktree",
        state.get("inside_work_tree") is True,
        "the rehearsal copies a git working tree",
    )
    check(
        "tree_is_clean", state.get("clean") is True, "no tracked or untracked difference from HEAD"
    )
    present = {name for name, _ in migration.SCENARIOS}
    missing = sorted(set(proposed_scenarios()) - present)
    check(
        "unwalked_pair_scenarios_are_in_the_harness",
        not missing,
        "missing: " + (", ".join(missing) if missing else "none"),
    )
    return {
        "schema_version": 1,
        "what_this_is": "preflight of one planned strict-parsing rehearsal run; it starts nothing",
        "run": run,
        "ready": all(c["held"] for c in checks),
        "checks": checks,
        "context": machine_context(root),
        "limits": [
            "a pass does not mean machine B is independent, that the operator selected any pair, or that the harness change is the one the operator wanted",
            "a fail today is expected while scripts/strict_json_migration.py carries none of the six proposed scenarios",
        ],
    }


def write_json(path: Path, value: Any, overwrite: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise SystemExit(f"refusing to overwrite {path}")
    path.write_text(dumps(value), encoding="utf-8")


def archive_run(run: str, log_root: Path, root: Path = ROOT) -> dict[str, Any]:
    """Copy the artifacts a `--write` rehearsal wrote into a durable per-run directory."""
    if run not in RUNS:
        raise SystemExit(f"no run {run}; the runs are {', '.join(RUNS)}")
    dest = log_root / run / "tree-artifacts"
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"refusing to overwrite archived artifacts in {dest}")
    files = []
    missing = []
    for rel in ARCHIVED:
        source = root / rel
        if not source.exists():
            missing.append(rel)
            continue
        data = source.read_bytes()
        target = dest / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        files.append(
            {
                "path": rel,
                "archived_as": source.name,
                "bytes": len(data),
                "sha256": sha256_bytes(data),
            }
        )
    record = {
        "schema_version": 1,
        "what_this_is": "one archived strict-parsing rehearsal run; the archive is evidence only with the run's console log and context",
        "run": run,
        "archived_at_utc": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "files": files,
        "missing": missing,
        "context": machine_context(root),
    }
    write_json(log_root / run / "archive-record.json", record, overwrite=False)
    return record


def tree_files(path: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for base, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in CACHE_NAMES]
        for name in files:
            p = Path(base) / name
            rel = p.relative_to(path).as_posix()
            out[rel] = p.read_bytes()
    return out


def compare_trees(left: Path, right: Path) -> dict[str, Any]:
    a, b = tree_files(left), tree_files(right)
    differing = sorted(k for k in a.keys() & b.keys() if a[k] != b[k])
    return {
        "schema_version": 1,
        "what_this_is": "a byte comparison of two trees, excluding .git, .venv and cache directories",
        "left": str(left),
        "right": str(right),
        "same_bytes": not differing and not (set(a) - set(b)) and not (set(b) - set(a)),
        "n_left_files": len(a),
        "n_right_files": len(b),
        "only_left": sorted(set(a) - set(b)),
        "only_right": sorted(set(b) - set(a)),
        "differing": differing,
    }


def _load_archived(
    log_root: Path, run: str, name: str
) -> tuple[bytes | None, dict[str, Any] | None]:
    path = log_root / run / "tree-artifacts" / name
    if not path.exists():
        return None, None
    data = path.read_bytes()
    try:
        return data, json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return data, None


def collect(log_root: Path) -> dict[str, Any]:
    """Collect the four archived runs. Missing or unevaluable evidence stays not_run/rejected."""
    rows = []
    manifests: dict[str, bytes] = {}
    parsed_by_run: dict[str, dict[str, Any]] = {}
    for run in RUNS:
        raw, manifest = _load_archived(log_root, run, Path(migration.MANIFEST_REL).name)
        _, run_record = _load_archived(log_root, run, Path(migration.RUN_REL).name)
        if raw is not None:
            manifests[run] = raw
        if manifest is not None:
            parsed_by_run[run] = manifest
        rows.append(
            {
                "run": run,
                "manifest_archived": raw is not None,
                "manifest_parses": manifest is not None,
                "run_record_parses": run_record is not None,
                "timeout_or_redo_visible": bool(
                    run_record
                    and (
                        run_record.get("children_stopped_at_the_time_limit")
                        or run_record.get("checkpoints_set_aside_and_stages_run_again")
                    )
                ),
                "children_stopped_at_the_time_limit": (
                    run_record.get("children_stopped_at_the_time_limit") if run_record else None
                ),
                "stages_run_again": (
                    run_record.get("checkpoints_set_aside_and_stages_run_again")
                    if run_record
                    else None
                ),
            }
        )
    runs_agree = len(manifests) == len(RUNS) and len(set(manifests.values())) == 1
    contexts: dict[str, dict[str, Any]] = {}
    for run in RUNS:
        path = log_root / run / "context.json"
        if path.exists():
            try:
                contexts[run] = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                contexts[run] = {"parse_error": True}
    r1_node = contexts.get("R1", {}).get("platform", {}).get("node")
    r4_node = contexts.get("R4", {}).get("platform", {}).get("node")
    machine_controls = {
        "contexts_present": sorted(contexts),
        "python_versions": {
            run: contexts[run].get("python", {}).get("version")
            for run in sorted(contexts)
            if isinstance(contexts[run].get("python"), dict)
        },
        "machine_nodes": {
            run: contexts[run].get("platform", {}).get("node")
            for run in sorted(contexts)
            if isinstance(contexts[run].get("platform"), dict)
        },
        "r1_and_r4_nodes_differ": (
            None if r1_node is None or r4_node is None else r1_node != r4_node
        ),
        "reading": "a differing node is evidence for the operator's second-machine ruling, not proof of independence; an equal node does not prove the runs shared a machine, and neither is decided here",
    }
    pairs = []
    for scenario, pair in proposed_scenarios().items():
        per_run = []
        for run in RUNS:
            manifest = parsed_by_run.get(run)
            row = (
                next(
                    (s for s in manifest.get("scenarios", []) if s.get("scenario") == scenario),
                    None,
                )
                if manifest is not None
                else None
            )
            per_run.append(
                {
                    "run": run,
                    "scenario_present": row is not None,
                    "scenario_held": migration._scenario_held(row) if row else False,
                    "restored_by_the_walk": bool(
                        row
                        and row.get("reversal", {}).get("tree_restored_byte_for_byte") is True
                        and not row.get("reversal", {}).get("files_not_restored")
                    ),
                }
            )
        harness_facts_complete = len(per_run) == len(RUNS) and all(
            r["scenario_present"] and r["scenario_held"] and r["restored_by_the_walk"]
            for r in per_run
        )
        pairs.append(
            {
                "pair": pair,
                "scenario": scenario,
                # The protocol has conditions this collector cannot see. Until those are
                # supplied by the execution record, no archived manifest can make a pair signable.
                "evidence_state": "not_run",
                "harness_facts_complete": bool(harness_facts_complete and runs_agree),
                "per_run": per_run,
                "unevaluated_conditions": [
                    "restored_from_history",
                    "restored_through_a_neighbour",
                    "no_unexplained_move",
                    "predicted_rows_walked",
                    "stale_after_named",
                ],
                "reading": "the collector evaluates only the archived harness facts it can see; the unevaluated conditions block signable evidence until the execution record supplies them",
            }
        )
    return {
        "schema_version": 1,
        "what_this_is": "collection of the archived four-run strict-parsing rehearsal matrix; it signs nothing",
        "runs": rows,
        "runs_agree_byte_for_byte": runs_agree,
        "machine_interpreter_controls": machine_controls,
        "pairs": pairs,
        "no_signature_written": True,
        "chooses_no_policy": True,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("context")
    p.add_argument("--out", type=Path, required=True)

    p = sub.add_parser("preflight")
    p.add_argument("--run", required=True, choices=RUNS)
    p.add_argument("--work-dir", type=Path, required=True)
    p.add_argument("--log-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)

    p = sub.add_parser("archive-run")
    p.add_argument("--run", required=True, choices=RUNS)
    p.add_argument("--log-root", type=Path, required=True)

    p = sub.add_parser("compare-trees")
    p.add_argument("--left", type=Path, required=True)
    p.add_argument("--right", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)

    p = sub.add_parser("collect")
    p.add_argument("--log-root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)

    args = parser.parse_args(argv)
    if args.command == "context":
        write_json(args.out, machine_context())
        print(f"wrote {args.out}")
        return 0
    if args.command == "preflight":
        report = preflight(args.run, args.work_dir, args.log_dir)
        write_json(args.out, report)
        print(f"wrote {args.out}; ready: {str(report['ready']).lower()}")
        return 0 if report["ready"] else 1
    if args.command == "archive-run":
        record = archive_run(args.run, args.log_root)
        print(f"archived {len(record['files'])} files under {args.log_root / args.run}")
        return 0 if not record["missing"] else 1
    if args.command == "compare-trees":
        report = compare_trees(args.left, args.right)
        write_json(args.out, report)
        print(f"wrote {args.out}; same bytes: {str(report['same_bytes']).lower()}")
        return 0 if report["same_bytes"] else 1
    report = collect(args.log_root)
    write_json(args.out, report)
    print(
        f"wrote {args.out}; runs agree byte for byte: {str(report['runs_agree_byte_for_byte']).lower()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
