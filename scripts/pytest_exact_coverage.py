#!/usr/bin/env python3
"""Exact pytest node coverage audit for parallel validation.

The audit is deliberately narrow: collect the suite once with pytest, read the JUnit XML written
by the validation pytest invocation, and require the two node-id multisets to be identical. It
also refuses a report carrying a failure or error element. The command writes nothing in the
repository tree and is not a replacement for pytest's own exit status.
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "contabench.pytest_exact_coverage.v1"


class CoverageError(RuntimeError):
    """An unreadable collection/report or a representation this audit cannot make exact."""


def collect_nodeids(pytest: str, root: Path = ROOT) -> list[str]:
    """Collect node ids with the ini addopts controlled, so `-q` cannot hide the node list."""
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    done = subprocess.run(
        [*shlex.split(pytest), "-o", "addopts=", "--collect-only", "-q"],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        tail = "\n".join((done.stdout + done.stderr).splitlines()[-20:])
        raise CoverageError(f"pytest collection exited {done.returncode}: {tail}")
    nodeids = [
        line.strip()
        for line in done.stdout.splitlines()
        if line.strip().startswith("tests/") and ".py::" in line.strip()
    ]
    if not nodeids:
        raise CoverageError("pytest collection produced no test node ids")
    if len(nodeids) != len(set(nodeids)):
        duplicates = [node for node, count in Counter(nodeids).items() if count > 1]
        raise CoverageError(f"pytest collection repeated node ids: {duplicates[:5]}")
    return nodeids


def junit_nodeid(case: ET.Element, root: Path = ROOT) -> str:
    """Reconstruct one pytest node id from xunit's classname/name pair.

    Pytest's xunit output does not carry the original node id. For the function tests that make
    up this suite the conversion is direct. The loop also handles nested test modules and class
    qualifiers when the corresponding file exists; if it cannot make the representation exact it
    raises instead of dropping the row.
    """
    classname = case.get("classname") or ""
    name = case.get("name") or ""
    if not classname.startswith("tests.") or not name:
        raise CoverageError(f"JUnit row is not a tests/ pytest row: {case.attrib!r}")
    parts = classname.split(".")
    for end in range(len(parts), 0, -1):
        module_path = Path(*parts[:end]).with_suffix(".py")
        if (root / module_path).exists():
            qualifiers = parts[end:]
            node = f"{module_path.as_posix()}::"
            if qualifiers:
                node += "::".join(qualifiers) + "::"
            return node + name
    raise CoverageError(f"JUnit row names no test module of this tree: {case.attrib!r}")


def read_junit(path: Path, root: Path = ROOT) -> dict[str, Any]:
    if not path.exists():
        raise CoverageError(f"JUnit report does not exist: {path}")
    try:
        document = ET.parse(path)
    except ET.ParseError as exc:
        raise CoverageError(f"JUnit report is malformed XML: {exc}") from exc
    cases = list(document.getroot().iter("testcase"))
    if not cases:
        raise CoverageError("JUnit report carries no testcase rows")
    rows = []
    for case in cases:
        skipped_element = case.find("skipped")
        rows.append(
            {
                "nodeid": junit_nodeid(case, root),
                "failed": case.find("failure") is not None,
                "error": case.find("error") is not None,
                "skipped": skipped_element is not None,
                "skip_reason": (
                    skipped_element.get("message", "") if skipped_element is not None else ""
                ),
                "skip_type": skipped_element.get("type", "") if skipped_element is not None else "",
            }
        )
    return {
        "nodeids": [row["nodeid"] for row in rows],
        "failures": [row["nodeid"] for row in rows if row["failed"]],
        "errors": [row["nodeid"] for row in rows if row["error"]],
        "skipped": [row["nodeid"] for row in rows if row["skipped"]],
        "skipped_rows": [row for row in rows if row["skipped"]],
    }


def audit(pytest: str, junit: Path, root: Path = ROOT) -> dict[str, Any]:
    collected = collect_nodeids(pytest, root)
    reported_doc = read_junit(junit, root)
    reported = reported_doc["nodeids"]
    collected_counter = Counter(collected)
    reported_counter = Counter(reported)
    missing = list((collected_counter - reported_counter).elements())
    unexpected = list((reported_counter - collected_counter).elements())
    duplicates = [node for node, count in reported_counter.items() if count > 1]
    problems: list[str] = []
    if missing:
        problems.append(f"missing={len(missing)}")
    if unexpected:
        problems.append(f"unexpected={len(unexpected)}")
    if duplicates:
        problems.append(f"duplicates={len(duplicates)}")
    if reported_doc["failures"]:
        problems.append(f"junit_failures={len(reported_doc['failures'])}")
    if reported_doc["errors"]:
        problems.append(f"junit_errors={len(reported_doc['errors'])}")
    return {
        "schema": SCHEMA,
        "passed": not problems,
        "problems": problems,
        "collected": len(collected),
        "reported": len(reported),
        "distinct_collected": len(collected_counter),
        "distinct_reported": len(reported_counter),
        "skipped": len(reported_doc["skipped"]),
        "missing_examples": sorted(set(missing))[:5],
        "unexpected_examples": sorted(set(unexpected))[:5],
        "duplicate_examples": sorted(set(duplicates))[:5],
        "failure_examples": sorted(reported_doc["failures"])[:5],
        "error_examples": sorted(reported_doc["errors"])[:5],
    }


def render(result: dict[str, Any]) -> str:
    base = (
        "pytest-exact-coverage: "
        f"collected={result['collected']} reported={result['reported']} "
        f"distinct={result['distinct_reported']} skipped={result['skipped']}"
    )
    if result["passed"]:
        return base + " exact=yes"
    detail = ",".join(result["problems"])
    examples = []
    for key in (
        "missing_examples",
        "unexpected_examples",
        "duplicate_examples",
        "failure_examples",
        "error_examples",
    ):
        if result[key]:
            examples.append(f"{key}={result[key]!r}")
    return base + f" exact=no problems={detail} " + " ".join(examples)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    collect_parser = sub.add_parser("collect", help="print the exact collected node count")
    collect_parser.add_argument("--pytest", default=str(ROOT / ".venv" / "bin" / "pytest"))
    audit_parser = sub.add_parser("audit", help="compare collection with a JUnit XML report")
    audit_parser.add_argument("--pytest", default=str(ROOT / ".venv" / "bin" / "pytest"))
    audit_parser.add_argument("--junit", required=True, type=Path)
    args = parser.parse_args(argv)

    try:
        if args.command == "collect":
            nodes = collect_nodeids(args.pytest)
            print(f"pytest-exact-coverage: collected={len(nodes)}")
            return 0
        result = audit(args.pytest, args.junit)
    except CoverageError as exc:
        print(f"pytest-exact-coverage: exact=no operational_error={exc}", file=sys.stderr)
        return 2
    print(render(result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
