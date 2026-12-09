#!/usr/bin/env python3
"""Audit the exact pytest skip composition against a committed environment boundary.

Exact node coverage answers whether every collected test reached the JUnit report. It does not
answer whether a test ran or was skipped, and the skip count alone does not say which test was
skipped. This audit reads the skipped rows of that same JUnit report and refuses a skip that is
not one of the committed, environment-conditioned allowances in
`data/testing/pytest_skip_composition.json`.

The artifact is a boundary, not a target to make skips occur. If a raw cache or optional tool is
present and the corresponding test runs and passes, that is better evidence and is accepted. If
the condition for an observed skip does not hold, or if any other test skips, validation fails.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
POLICY_REL = "data/testing/pytest_skip_composition.json"
SCHEMA = "contabench.pytest_skip_composition_audit.v1"


class SkipCompositionError(RuntimeError):
    """An unreadable policy/JUnit input or a condition the audit cannot evaluate."""


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise SkipCompositionError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_policy(root: Path = ROOT) -> dict[str, Any]:
    path = root / POLICY_REL
    if not path.is_file():
        raise SkipCompositionError(f"skip-composition policy is absent: {POLICY_REL}")
    try:
        policy = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SkipCompositionError(f"skip-composition policy is unreadable: {exc}") from exc
    if policy.get("schema") != "contabench.pytest_skip_composition.v1":
        raise SkipCompositionError("skip-composition policy has the wrong schema")
    return policy


def environment(root: Path = ROOT) -> dict[str, Any]:
    """Evaluate only the environmental conditions the committed policy names."""
    statutes_raw = root / "data/statutes/raw"
    tipi_raw = root / "data/tipi/raw"
    pdflatex = shutil.which("pdflatex")

    recollection_on_base: bool | None = None
    inventory_path = root / "data/manifests/recollection_inventory.json"
    if inventory_path.is_file():
        try:
            from contabench.audit.provenance import engine_fingerprint_full

            inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
            recollection_on_base = (
                engine_fingerprint_full(root)["sha256"] == inventory["base"]["engine_sha256"]
            )
        except Exception:
            recollection_on_base = None

    raw_caches_present = statutes_raw.is_dir() and tipi_raw.is_dir()
    facts: dict[str, Any] = {
        "always": True,
        "statutes_raw_cache_present": statutes_raw.is_dir(),
        "tipi_raw_cache_present": tipi_raw.is_dir(),
        "raw_caches_present": raw_caches_present,
        "raw_caches_missing": not raw_caches_present,
        "pdflatex_present": pdflatex is not None,
        "pdflatex_missing": pdflatex is None,
        "pdflatex_path": pdflatex,
        "recollection_on_inventory_base": recollection_on_base,
        "recollection_engine_moved": (
            None if recollection_on_base is None else not recollection_on_base
        ),
    }
    return facts


def _condition_value(name: str, facts: dict[str, Any]) -> bool:
    if name not in facts:
        raise SkipCompositionError(f"policy names an unevaluated condition: {name}")
    value = facts[name]
    if not isinstance(value, bool):
        raise SkipCompositionError(f"condition is not decidable in this environment: {name}")
    return value


def _junit_rows(junit: Path, root: Path = ROOT) -> list[dict[str, Any]]:
    coverage = _load_module(
        "_pytest_exact_coverage_for_skips", root / "scripts/pytest_exact_coverage.py"
    )
    try:
        document = coverage.read_junit(junit, root)
    except coverage.CoverageError as exc:
        raise SkipCompositionError(str(exc)) from exc
    return document["skipped_rows"]


def audit(junit: Path, root: Path = ROOT) -> dict[str, Any]:
    policy = load_policy(root)
    facts = environment(root)
    rows = _junit_rows(junit, root)
    allowances = policy["runtime_allowances"]
    problems: list[str] = []
    accepted: list[dict[str, str]] = []
    refused: list[dict[str, str]] = []

    for row in rows:
        nodeid = row["nodeid"]
        reason = row.get("skip_reason", "")
        node_rules = [row2 for row2 in allowances if row2["nodeid"] == nodeid]
        if not node_rules:
            problems.append(f"unexpected_skip:{nodeid}")
            refused.append({"nodeid": nodeid, "reason": reason, "problem": "unexpected_skip"})
            continue
        conditioned = []
        for rule in node_rules:
            try:
                if all(_condition_value(name, facts) for name in rule["allowed_when"]):
                    conditioned.append(rule)
            except SkipCompositionError:
                raise
        if not conditioned:
            problems.append(f"skip_condition_not_met:{nodeid}")
            refused.append(
                {"nodeid": nodeid, "reason": reason, "problem": "skip_condition_not_met"}
            )
            continue
        reason_matches = [
            rule
            for rule in conditioned
            if rule["xunit_type"] == row.get("skip_type", "")
            and re.search(rule["reason_pattern"], reason)
        ]
        if not reason_matches:
            problems.append(f"skip_reason_mismatch:{nodeid}")
            refused.append({"nodeid": nodeid, "reason": reason, "problem": "skip_reason_mismatch"})
            continue
        rule = reason_matches[0]
        accepted.append({"nodeid": nodeid, "reason": reason, "allowance": rule["id"]})

    return {
        "schema": SCHEMA,
        "passed": not problems,
        "problems": problems,
        "skipped": len(rows),
        "pytest_skip_rows": sum(row.get("skip_type") == "pytest.skip" for row in rows),
        "pytest_xfail_rows": sum(row.get("skip_type") == "pytest.xfail" for row in rows),
        "accepted": len(accepted),
        "refused": len(refused),
        "accepted_rows": accepted,
        "refused_rows": refused,
        "environment": {
            key: value for key, value in facts.items() if isinstance(value, bool) or value is None
        }
        | {"pdflatex_path": facts.get("pdflatex_path")},
    }


def render(result: dict[str, Any]) -> str:
    lines = [
        "pytest-skip-composition: "
        f"xunit_skipped={result['skipped']} pytest_skip={result['pytest_skip_rows']} "
        f"pytest_xfail={result['pytest_xfail_rows']} accepted={result['accepted']} "
        f"refused={result['refused']} exact={'yes' if result['passed'] else 'no'}"
    ]
    env = result["environment"]
    lines.append(
        "pytest-skip-environment: "
        f"raw_caches_present={env['raw_caches_present']} "
        f"pdflatex_present={env['pdflatex_present']} "
        f"pdflatex_path={env['pdflatex_path']} "
        f"recollection_engine_moved={env['recollection_engine_moved']}"
    )
    for row in result["accepted_rows"]:
        lines.append(
            "pytest-skip-detail: "
            f"{row['nodeid']} allowance={row['allowance']} reason={row['reason']!r}"
        )
    for row in result["refused_rows"]:
        lines.append(
            "pytest-skip-refused: "
            f"{row['nodeid']} problem={row['problem']} reason={row['reason']!r}"
        )
    return "\n".join(lines)


def write_toy_junit(path: Path, rows: list[tuple[str, str, str]]) -> None:
    """Write a tiny xunit document for this script's tests; never used in validation."""
    cases = "".join(
        f'<testcase classname="{classname}" name="{name}">{inner}</testcase>'
        for classname, name, inner in rows
    )
    path.write_text(f'<testsuite tests="{len(rows)}">{cases}</testsuite>', encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    audit_parser = sub.add_parser("audit", help="audit the skipped rows of a pytest JUnit report")
    audit_parser.add_argument("--junit", required=True, type=Path)
    env_parser = sub.add_parser("environment", help="print the evaluated boundary conditions")
    env_parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.command == "environment":
            print(json.dumps(environment(), indent=2, sort_keys=True))
            return 0
        result = audit(args.junit)
    except (SkipCompositionError, ET.ParseError) as exc:
        print(f"pytest-skip-composition: exact=no operational_error={exc}", file=sys.stderr)
        return 2
    print(render(result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
