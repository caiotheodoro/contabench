"""Command line of the wave-2 rehearsal infrastructure. No subcommand calls a model.

    python -m contabench.rehearsal plan    --config C --usage-dir D --out PLAN.json [--check]
    python -m contabench.rehearsal dry-run --config C --policy P --out-dir DIR

`plan` writes the staged plan, the call counts, the token and cost readings, the C1 design and
the NG wording as one manifest. `dry-run` walks the plan with a scripted policy on the `val_cal`
samples and writes the rows and one report per reading; it refuses a directory under `results`.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from contabench.analysis.confirmatory import (
    CONDITIONS,
    OUTCOME_WORDING,
    Outcome,
    procedure_sha256,
)
from contabench.generators.suite import generate_full_split
from contabench.generators.t7_sampler import (
    DRAW_N_PER_FAMILY,
    EXTENSION_K_PER_CELL,
    STAGE1_K_PER_CELL,
    STAGE_N_ERA_HELD_NULL,
    select_balanced,
)
from contabench.rehearsal.budget import NG9_WORDING, estimate, token_profile
from contabench.rehearsal.conditions import CONDITION_TABLE, c1_design, wording_sha256
from contabench.rehearsal.config import Wave2Config, load_config, readiness
from contabench.rehearsal.dryrun import (
    COMPONENT_COVERAGE_GATE,
    run_staged_dry_run,
    scripted_responder,
)
from contabench.rehearsal.plan import (
    NEXT_ACTION,
    PLAN_SPLIT,
    STAGE1_CONDITIONS,
    STAGE2_CONDITIONS,
    SampleSize,
    call_counts,
    enumerate_calls,
)
from contabench.rehearsal.wording import NG_BY_OUTCOME, NG_WORDING, ng_wording_sha256
from contabench.schema import TemporalTrajectory

PLAN_SCHEMA_VERSION = 1
# Scripted policies of the dry run: the conditions in which the policy answers with 2025 law.
POLICIES: dict[str, tuple[str, ...]] = {
    "oracle": (),
    "stale_law": CONDITIONS,
    "stale_unless_dated": ("A0", "S0", "C1", "C2"),
    "wording_artefact": ("A0", "S0", "C2", "C3"),
}


def rehearsal_samples() -> tuple[list[TemporalTrajectory], list[TemporalTrajectory]]:
    """The stage-1 and extension samples on `val_cal`, from one draw. Stage 1 comes first in
    the extension's order of selection, so the extension contains it."""
    _, trajectories = generate_full_split(split=PLAN_SPLIT, n_per_family=DRAW_N_PER_FAMILY)
    out = []
    for k in (STAGE1_K_PER_CELL, EXTENSION_K_PER_CELL):
        treated, nulls, _ = select_balanced(trajectories, k, STAGE_N_ERA_HELD_NULL)
        out.append([*treated, *nulls])
    return out[0], out[1]


def _size(sample: Sequence[TemporalTrajectory]) -> SampleSize:
    treated = sum(1 for tr in sample if not tr.is_null_flip_control)
    return SampleSize(treated, len(sample) - treated)


def build_plan(config: Wave2Config, usage_dir: Path) -> dict[str, Any]:
    stage1, extension = rehearsal_samples()
    ids1 = {tr.trajectory_id for tr in stage1}
    if not ids1 <= {tr.trajectory_id for tr in extension}:
        raise ValueError("the extension sample does not contain the stage-1 sample")
    added = [tr for tr in extension if tr.trajectory_id not in ids1]
    repeats = 3
    counts = call_counts(_size(stage1), _size(extension), repeats)
    # The arithmetic must equal an enumeration on the real items.
    seeds = tuple(range(repeats))
    enumerated = {
        "stage1": sum(1 for _ in enumerate_calls("m", STAGE1_CONDITIONS, stage1, seeds)),
        "stage1_extension": sum(1 for _ in enumerate_calls("m", STAGE1_CONDITIONS, added, seeds)),
        "stage2": sum(1 for _ in enumerate_calls("m", STAGE2_CONDITIONS, stage1, seeds)),
        "stage2_extension": sum(1 for _ in enumerate_calls("m", STAGE1_CONDITIONS, added, seeds))
        + sum(1 for _ in enumerate_calls("m", STAGE2_CONDITIONS, extension, seeds)),
    }
    for stage, n in enumerated.items():
        if counts["stages"][stage]["calls"] != n:
            raise ValueError(f"{stage}: {counts['stages'][stage]['calls']} counted, {n} listed")
    usage_files = sorted(usage_dir.glob("*.usage.jsonl"))
    profile = token_profile(usage_files)
    return {
        "schema_version": PLAN_SCHEMA_VERSION,
        "split": PLAN_SPLIT,
        "calls_no_model": True,
        "draw_n_per_family": DRAW_N_PER_FAMILY,
        "samples": {
            "stage1": {"n_trajectories": len(stage1), "n_items": sum(len(t.items) for t in stage1)},
            "extension": {
                "n_trajectories": len(extension),
                "n_items": sum(len(t.items) for t in extension),
            },
        },
        "conditions": {
            code: {
                "system_prompt": c.system_prompt_version,
                "arm": c.arm,
                "edit": c.user_edit,
                "turns": c.turns,
                "years": None if c.years is None else list(c.years),
                "population": c.population,
                "role": c.role,
            }
            for code, c in CONDITION_TABLE.items()
        },  # fmt: skip
        "wording_sha256": wording_sha256(),
        "wording_status": c1_design()["wording_status"],
        "c1_design": c1_design(),
        "call_counts": counts,
        "next_action_by_outcome": {
            o.value: {"stage": NEXT_ACTION[o].stage, "models": NEXT_ACTION[o].models}
            for o in Outcome
        },
        "decision_procedure_sha256": procedure_sha256(),
        "outcome_wording": {o.value: OUTCOME_WORDING[o] for o in Outcome},
        "ng_wording_sha256": ng_wording_sha256(),
        "ng_wording": NG_WORDING,
        "ng_state_by_outcome": {
            o.value: dict(zip(("NG4", "NG5", "NG6"), (s for s, _ in NG_BY_OUTCOME[o]), strict=True))
            for o in Outcome
        },
        "ng9_wording": NG9_WORDING,
        "component_coverage_gate": str(COMPONENT_COVERAGE_GATE),
        "token_profile_source": {
            "what": "T7 calls in the usage sidecars of the withdrawn pilot (D043): low-cost "
            "models, not the models of the rehearsal",
            "n_files": len(usage_files),
        },
        "token_profile": profile,
        "config": json.loads(config.model_dump_json()),
        "readiness": readiness(config),
        "estimate": estimate(counts, profile, config),
    }


def dumps(payload: Any) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="contabench.rehearsal", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("--config", type=Path, required=True)
    plan.add_argument("--usage-dir", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    plan.add_argument("--check", action="store_true", help="compare with --out, write nothing")
    dry = sub.add_parser("dry-run")
    dry.add_argument("--config", type=Path, required=True)
    dry.add_argument("--policy", choices=sorted(POLICIES), required=True)
    dry.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    config = load_config(args.config)
    if args.command == "plan":
        text = dumps(build_plan(config, args.usage_dir))
        if args.check:
            if not args.out.exists() or args.out.read_text(encoding="utf-8") != text:
                print(f"{args.out} is not what this tree produces; run `make wave2-plan`")
                return 1
            print(f"{args.out}: current")
            return 0
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
        return 0

    if "results" in args.out_dir.resolve().parts:
        parser.error("a dry run is not a result: choose a directory outside `results`")
    if not config.models:
        parser.error("the config records no model; a dry run needs scripted model records")
    stage1, extension = rehearsal_samples()
    responder = scripted_responder(POLICIES[args.policy])
    reports = run_staged_dry_run(
        config, stage1, extension, {m.model_id: responder for m in config.models}
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    slim = [{k: v for k, v in r.items() if k != "entry"} for r in reports]
    (args.out_dir / "readings.json").write_text(dumps(slim), encoding="utf-8")
    (args.out_dir / "entry.md").write_text(reports[-1]["entry"] or "", encoding="utf-8")
    for number, report in enumerate(reports, start=1):
        outcome = (report["decision"] or {}).get("outcome")
        print(f"reading {number}: {report['status']} {outcome} next={report['next']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
