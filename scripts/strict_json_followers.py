#!/usr/bin/env python3
"""Rebuild the strict-parsing generated followers in dependency order, to a byte fixed point.

The strict-parsing artifacts are coupled: the decision evidence reads the consequences
manifest, the unwalked-pair design reads both, and the execution-readiness package reads the
design. Rebuilding only the artifact whose scan changed can therefore leave a downstream
artifact stale even though every owning builder is honest. This runner makes the order
explicit: consequences, decision evidence, unwalked-pair design, then execution readiness.
The whole pass is repeated until no output byte moves; oscillation is refused rather than
called a fixed point.

Every write is made by the owning builder script. The runner walks no migration, changes no
parser, signs nothing, calls no model, builds no `test_frozen` item and decides none of the
strict-parsing questions (DECISIONS.md D212).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ci_recording_followers import FixedPointError, run_to_fixed_point  # noqa: E402

SECRET_ENV = ("OPENCODE_API_KEY", "CONTABENCH_API_KEY", "CONTABENCH_API_BASE_URL")

STEPS = (
    ("strict-json-consequences", "scripts/strict_json_policy_consequences.py"),
    ("strict-json-evidence", "scripts/strict_json_decision_evidence.py"),
    ("strict-json-unwalked-pair-design", "scripts/strict_json_unwalked_pair_design.py"),
    (
        "strict-json-unwalked-pair-readiness",
        "scripts/strict_json_unwalked_pair_execution_readiness.py",
    ),
)

OUTPUTS = [
    "data/manifests/strict_json_policy_consequences.json",
    "docs/STRICT_JSON_POLICY_CONSEQUENCES.md",
    "data/manifests/strict_json_decision_evidence.json",
    "docs/STRICT_JSON_DECISION_EVIDENCE.md",
    "data/manifests/strict_json_unwalked_pair_design.json",
    "docs/STRICT_JSON_UNWALKED_PAIR_PROTOCOL.md",
    "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
    "docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md",
]


def run_builder(root: Path, script: str) -> None:
    """Run one owning builder in `--write` mode, with secret-bearing variables removed."""
    env = os.environ.copy()
    for name in SECRET_ENV:
        env.pop(name, None)
    env["PYTHONPATH"] = "src"
    subprocess.run(
        [sys.executable, script, "--write"],
        cwd=root,
        env=env,
        check=True,
    )


def regenerate_once(root: Path) -> None:
    """One complete dependency-ordered pass through the owning builders."""
    for _name, script in STEPS:
        run_builder(root, script)


def build(root: Path = ROOT) -> dict[str, Any]:
    """Rebuild to a byte fixed point and return the fixed-point report."""
    return run_to_fixed_point(root, regenerate_once, list(OUTPUTS))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--print-order",
        action="store_true",
        help="print the dependency order and outputs without rebuilding",
    )
    args = parser.parse_args()
    if args.print_order:
        print("order: " + " -> ".join(name for name, _script in STEPS))
        print("outputs:")
        for rel in OUTPUTS:
            print(f"- {rel}")
        return 0
    try:
        report = build()
    except (FixedPointError, subprocess.CalledProcessError) as exc:
        print(f"strict-json-followers: {exc}", file=sys.stderr)
        return 1
    print(
        "strict-json-followers: fixed point after "
        f"{report['passes']} complete pass{'es' if report['passes'] != 1 else ''}; "
        f"{len(report['outputs'])} outputs are byte-stable "
        "(consequences -> evidence -> unwalked-pair design -> execution readiness)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
