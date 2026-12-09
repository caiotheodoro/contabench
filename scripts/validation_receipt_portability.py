#!/usr/bin/env python3
"""Portability and consumption controls for local validation receipts.

A validate receipt is useful provenance and easy to overstate. This script reads the committed
receipt inventory, binds raw receipts, portable companions and compressed complete logs by
digest, and writes `data/manifests/validation_receipt_portability.json`. It also exposes
`verify-file`, the independent-verifier consumption check for one portable package.

    validation_receipt_portability.py build [--write]
    validation_receipt_portability.py verify-file PACKAGE [--repo .]

The check never reruns validation and never decides that validation passed. A valid portable
package means only that the artifact is internally and git-bound consistent as local,
noncryptographic, controlled-environment evidence of the command and exit code it names.
No network, model call, probe or `test_frozen` item.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.validation_receipt_shape import (
        portable_package_shape_problems,
        revision2_raw_shape_problems,
    )
except ModuleNotFoundError:  # importlib direct-file loading in tests
    _shape_spec = importlib.util.spec_from_file_location(
        "_validation_receipt_shape", Path(__file__).with_name("validation_receipt_shape.py")
    )
    assert _shape_spec is not None and _shape_spec.loader is not None
    _shape_module = importlib.util.module_from_spec(_shape_spec)
    _shape_spec.loader.exec_module(_shape_module)
    portable_package_shape_problems = _shape_module.portable_package_shape_problems
    revision2_raw_shape_problems = _shape_module.revision2_raw_shape_problems

ROOT = Path(__file__).resolve().parents[1]
OUT_REL = "data/manifests/validation_receipt_portability.json"
RECEIPT_DIR_REL = "data/integration/validate_receipts"
SCHEMA = "contabench.validation_receipt_portability.v1"
RECEIPT_SCHEMA = "contabench.validate_receipt.v1"
PORTABLE_SCHEMA = "contabench.validate_receipt_portable.v1"
ENVIRONMENT_SCHEMA = "contabench.validate_receipt_environment.v1"
PROGRESS_SCHEMA = "contabench.validate_receipt_progress.v1"
EVIDENCE_CLASS = "local_noncryptographic_controlled_environment"


def render_json(doc: Any) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def required_validate_command(repo: Path) -> str | None:
    try:
        gate = load_json(repo / "data/integration/push_gate.json")
    except (OSError, ValueError):
        return None
    command = gate.get("required_command")
    return command if isinstance(command, str) and command else None


def git_tree(repo: Path, sha: str) -> str | None:
    done = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", f"{sha}^{{tree}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip() if done.returncode == 0 else None


def _forbidden_true_paths(node: Any, prefix: str = "") -> list[str]:
    """Boolean self-promotions a consumer must refuse, wherever nested."""
    forbidden = {
        "hosted",
        "hosted_evidence",
        "cryptographic",
        "cryptographic_authenticity",
        "sterile",
        "sterile_environment",
        "is_sterile",
        "fresh_clean_room",
    }
    found = []
    if isinstance(node, dict):
        for key, value in node.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if key in forbidden and value is True:
                found.append(path)
            found.extend(_forbidden_true_paths(value, path))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found.extend(_forbidden_true_paths(value, f"{prefix}[{index}]"))
    return found


def receipt_inventory_paths(repo: Path) -> list[Path]:
    directory = repo / RECEIPT_DIR_REL
    if not directory.is_dir():
        return []
    return [
        path
        for path in sorted(directory.glob("*.json"))
        if not path.name.endswith(".portable.json")
    ]


def portable_log_name_valid(sha: str, log: dict[str, Any]) -> bool:
    """The flat, commit/attempt-bound compressed-log name a verifier may consume."""
    name = log.get("portable_file_name")
    if not isinstance(name, str):
        return False
    match = re.fullmatch(r"([0-9a-f]{40})\.attempt-([1-9][0-9]*)\.log\.gz", name)
    if match is None or match.group(1) != sha:
        return False
    return type(log.get("attempt")) is int and int(match.group(2)) == log.get("attempt")


def verify_package(
    package_path: Path,
    repo: Path = ROOT,
    raw_path: Path | None = None,
    compressed_log_path: Path | None = None,
) -> dict[str, Any]:
    """Consume one portable package without promoting it beyond local provenance.

    `valid` is artifact integrity only. It is not a green-validation verdict: `validation_rc`
    is reported separately and may be non-zero in a valid package of a completed red run.
    """
    problems: list[str] = []
    try:
        package = load_json(package_path)
    except (OSError, ValueError) as exc:
        return {
            "artifact_integrity": "invalid",
            "valid": False,
            "problems": [f"the package is not readable: {exc.__class__.__name__}"],
            "validation_rc": None,
            "evidence_class": None,
        }
    problems.extend(
        "portable package shape: " + problem for problem in portable_package_shape_problems(package)
    )
    if package.get("schema") != PORTABLE_SCHEMA:
        problems.append("the package is not a portable validate-receipt package")
    sha = package.get("commit")
    if not isinstance(sha, str) or not package_path.name == f"{sha}.portable.json":
        problems.append("the package filename does not name the commit inside it")
    raw_path = raw_path or package_path.with_name(f"{sha}.json")
    if not raw_path.exists():
        problems.append("the raw receipt bound by the package is absent")
        raw = None
    else:
        raw_bytes = raw_path.read_bytes()
        if sha256_bytes(raw_bytes) != package.get("raw_receipt", {}).get("sha256"):
            problems.append("the raw-receipt digest does not match")
        if len(raw_bytes) != package.get("raw_receipt", {}).get("bytes"):
            problems.append("the raw-receipt byte count does not match")
        try:
            raw = load_json(raw_path)
        except ValueError:
            raw = None
            problems.append("the raw receipt is not readable")
    if raw is not None:
        problems.extend(
            "raw receipt shape: " + problem for problem in revision2_raw_shape_problems(raw)
        )
        if raw.get("schema") != RECEIPT_SCHEMA:
            problems.append("the raw receipt is not a validate receipt")
        for key in ("commit", "tree", "command", "rc", "mode"):
            if raw.get(key) != package.get(key):
                problems.append(f"the package and raw receipt disagree on {key}")
        sanitized_copy = package.get("raw_receipt", {}).get("sanitized_copy", {})
        progress = raw.get("progress", {})
        if (
            progress.get("file") != f"progress/{raw.get('commit')}.json"
            or progress.get("machine_local_path_recorded") is not False
        ):
            problems.append(
                "the raw receipt does not use the portable receipt-directory-relative progress binding"
            )
        if progress.get("schema") != PROGRESS_SCHEMA:
            problems.append("the raw receipt progress binding is not the progress schema")
        if type(progress.get("attempt")) is not int or progress.get("attempt", 0) < 1:
            problems.append("the raw receipt progress attempt is not a positive integer")
        if (
            type(progress.get("interrupted_attempts_before_this_one")) is not int
            or progress.get("interrupted_attempts_before_this_one", -1) < 0
        ):
            problems.append(
                "the raw receipt interrupted-attempt count is not a non-negative integer"
            )
        if sanitized_copy != raw:
            problems.append("the sanitized copy is not exactly the machine-independent raw receipt")
        if raw.get("receipt_format_revision") != 2:
            problems.append("the raw receipt is not a revision-2 controlled-environment receipt")
        if type(raw.get("rc")) is not int:
            problems.append("the raw receipt does not record the exit code as an integer")
        if type(package.get("rc")) is not int:
            problems.append("the package does not restate the exit code as an integer")
        if raw.get("mode") not in {"scratch_clone", "in_place"}:
            problems.append("the raw receipt names a mode outside the controlled receipt modes")
        if raw.get("clean_before") is not True:
            problems.append("the raw receipt does not record a clean tree before validation")
        if raw.get("clean_after") is not True:
            problems.append("the raw receipt does not record a clean tree after validation")
        if raw.get("evidence_class") != EVIDENCE_CLASS:
            problems.append(
                "the raw receipt does not name the local noncryptographic controlled-environment class"
            )
        if (
            raw.get("hosted_evidence") is not False
            or raw.get("cryptographic_authenticity") is not False
            or raw.get("sterile_environment") is not False
        ):
            problems.append(
                "the raw revision-2 receipt does not explicitly keep hosted, cryptographic and sterile claims false"
            )
        if package.get("environment") != raw.get("environment"):
            problems.append(
                "the package environment capture is not the raw receipt's environment capture"
            )
        progress = raw.get("progress", {})
        if package.get("log", {}).get("attempt") != progress.get("attempt"):
            problems.append("the compressed-log attempt is not the raw receipt's progress attempt")
        if package.get("progress", {}).get("attempt") != progress.get("attempt"):
            problems.append(
                "the package progress binding is not the raw receipt's progress attempt"
            )
        package_progress = package.get("progress", {})
        if type(package_progress.get("attempt")) is not int:
            problems.append("the package progress attempt is not an integer")
        if type(package.get("log", {}).get("attempt")) is not int:
            problems.append("the package compressed-log attempt is not an integer")
        if (
            type(package_progress.get("interrupted_attempts_before_this_one")) is not int
            or package_progress.get("interrupted_attempts_before_this_one", -1) < 0
        ):
            problems.append("the package interrupted-attempt count is not a non-negative integer")
        if package.get("writer", {}).get("receipt_format_revision") != raw.get(
            "receipt_format_revision"
        ):
            problems.append("the package writer revision is not the raw receipt format revision")
    required_command = required_validate_command(repo)
    if required_command is None:
        problems.append("the repository's required validate command cannot be read")
    elif package.get("command") != required_command:
        problems.append(
            "the package is not an artifact of the repository's required validate command"
        )
    tree = git_tree(repo, sha) if isinstance(sha, str) else None
    if tree is None:
        problems.append("the commit is not in this repository, so the git tree cannot be bound")
    elif tree != package.get("tree"):
        problems.append("the package tree is not the git tree of the commit")
    if package.get("usage_controls", {}).get("evidence_class") != EVIDENCE_CLASS:
        problems.append(
            "the consumption controls do not keep the package in the local noncryptographic class"
        )
    overclaims = _forbidden_true_paths(package)
    if overclaims:
        problems.append("the package contains an evidence self-promotion: " + ", ".join(overclaims))
    if package.get("noncryptographic") is not True:
        problems.append("the package does not state that it is noncryptographic")
    env = package.get("environment")
    if not isinstance(env, dict) or env.get("schema") != ENVIRONMENT_SCHEMA:
        problems.append("the package has no schema-bound environment capture")
    else:
        control = env.get("environment_control", {})
        boundary = env.get("boundary", {})
        if control.get("kind") != "controlled_allowlist_not_sterile":
            problems.append("the environment control is not the controlled non-sterile allowlist")
        if control.get("values_recorded") is not False:
            problems.append("inherited environment values are recorded")
        if control.get("dropped_variable_names_recorded") is not False:
            problems.append("dropped environment-variable names are recorded")
        if boundary.get("sterile_environment") is not False:
            problems.append("the environment boundary does not refuse a sterile claim")
        if boundary.get("scratch_is_not_sterile") is not True:
            problems.append("the scratch/sterile distinction is absent")
    log = package.get("log", {})
    if not isinstance(sha, str) or not portable_log_name_valid(sha, log):
        problems.append("the compressed-log name does not safely bind the commit and attempt")
        compressed_log_path = None
    elif compressed_log_path is None:
        compressed_log_path = package_path.with_name(str(log.get("portable_file_name")))
    if compressed_log_path is None or not compressed_log_path.exists():
        problems.append("the compressed complete-log artifact is absent")
    else:
        compressed = compressed_log_path.read_bytes()
        if sha256_bytes(compressed) != log.get("compressed_sha256"):
            problems.append("the compressed-log digest does not match")
        if len(compressed) != log.get("compressed_bytes"):
            problems.append("the compressed-log byte count does not match")
        try:
            uncompressed = gzip.decompress(compressed)
        except OSError:
            problems.append("the compressed log does not decompress")
        else:
            if sha256_bytes(uncompressed) != log.get("uncompressed_sha256"):
                problems.append("the uncompressed complete-log digest does not match")
            if len(uncompressed) != log.get("uncompressed_bytes"):
                problems.append("the uncompressed complete-log byte count does not match")
            if len(uncompressed.splitlines()) != log.get("uncompressed_lines"):
                problems.append("the uncompressed complete-log line count does not match")
        if log.get("complete_output") is not True:
            problems.append("the log artifact is not marked as the complete output stream")
    valid = not problems
    return {
        "artifact_integrity": "valid" if valid else "invalid",
        "valid": valid,
        "problems": problems,
        "commit": package.get("commit"),
        "tree": package.get("tree"),
        "command": package.get("command"),
        "validation_rc": package.get("rc"),
        "mode": package.get("mode"),
        "evidence_class": package.get("usage_controls", {}).get("evidence_class"),
        "consumption_boundary": (
            "artifact integrity only; local noncryptographic controlled-environment provenance, "
            "never hosted, cryptographic or sterile evidence"
        ),
    }


def _legacy_limitations(raw: dict[str, Any]) -> list[str]:
    out = [
        "legacy revision-1 receipt: no schema-bound environment capture",
        "no portable complete-log companion is committed",
        "the progress path inside the raw receipt is machine-local and not portable",
        "the evidence remains one local noncryptographic run, never hosted or sterile evidence",
    ]
    if raw.get("mode") == "in_place":
        out.append(
            "in-place mode is weaker than exact scratch-source checkout because ignored files can remain in the worktree"
        )
    return out


def inventory(repo: Path = ROOT) -> tuple[list[dict[str, Any]], list[str]]:
    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    for raw_path in receipt_inventory_paths(repo):
        sha = raw_path.stem
        rel = f"{RECEIPT_DIR_REL}/{raw_path.name}"
        raw = load_json(raw_path)
        package_path = raw_path.with_name(f"{sha}.portable.json")
        row: dict[str, Any] = {
            "commit": sha,
            "raw_receipt": {
                "path": rel,
                "sha256": sha256_file(raw_path),
                "bytes": raw_path.stat().st_size,
            },
            "rc": raw.get("rc"),
            "mode": raw.get("mode"),
            "receipt_format_revision": raw.get("receipt_format_revision", 1),
            "environment_capture_present": isinstance(raw.get("environment"), dict),
        }
        if package_path.exists():
            verdict = verify_package(package_path, repo=repo)
            row.update(
                {
                    "portable_package": {
                        "path": f"{RECEIPT_DIR_REL}/{package_path.name}",
                        "sha256": sha256_file(package_path),
                        "bytes": package_path.stat().st_size,
                    },
                    "compressed_complete_log_present": True,
                    "artifact_integrity": verdict["artifact_integrity"],
                    "evidence_class": "portable_committed_local_receipt_noncryptographic",
                    "limitations": [
                        "one local controlled-environment run only",
                        "recorder/host tools are captured, not sterile or independently reconstructed",
                        "noncryptographic provenance a person can edit",
                    ],
                }
            )
            problems.extend(f"{package_path.name}: {p}" for p in verdict["problems"])
        else:
            row.update(
                {
                    "portable_package": None,
                    "compressed_complete_log_present": False,
                    "artifact_integrity": "legacy_raw_receipt_only",
                    "evidence_class": "legacy_committed_receipt_limited",
                    "limitations": _legacy_limitations(raw),
                }
            )
        rows.append(row)
    return rows, problems


def input_hashes(repo: Path, rows: list[dict[str, Any]]) -> dict[str, str]:
    paths = [
        repo / "scripts/validation_receipt_portability.py",
        repo / "scripts/validation_receipt_shape.py",
        repo / "scripts/integration_gate.py",
    ]
    for row in rows:
        paths.append(repo / row["raw_receipt"]["path"])
        if row.get("portable_package"):
            paths.append(repo / row["portable_package"]["path"])
            package = load_json(repo / row["portable_package"]["path"])
            log_name = package.get("log", {}).get("portable_file_name")
            if isinstance(log_name, str):
                paths.append(repo / RECEIPT_DIR_REL / log_name)
    return {
        path.relative_to(repo).as_posix(): sha256_file(path)
        for path in sorted(set(paths), key=lambda p: p.as_posix())
        if path.exists()
    }


def consumer_controls() -> dict[str, Any]:
    return {
        "fresh_clone_rule": (
            "a receipt left only under .git/contabench/validate_receipts is absent from a fresh clone; "
            "that absence is a portability limitation, not evidence that the local run did not happen"
        ),
        "scratch_sterile_rule": (
            "scratch_clone means the exact git source tree was checked out outside the recording tree. "
            "It does not mean sterile: recorder/host Python, pytest, ruff and installed distributions were used"
        ),
        "controlled_environment_rule": (
            "revision-2 receipts use a controlled environment allowlist and record no inherited values; "
            "this reduces hidden environment influence but remains non-sterile local evidence"
        ),
        "independent_verifier_must": [
            "use verify-file or equivalent digest checks before consuming a portable package",
            "bind commit and tree through git objects, not filenames",
            "decompress the complete log and compare all digests and counts",
            "refuse compressed-log names that are paths or do not bind the exact commit and attempt",
            "separate artifact integrity from validation outcome by reading validation_rc explicitly",
            "classify legacy raw receipts as limited rather than treating missing environment capture as sterility or contamination evidence",
        ],
        "never_accepted_as": [
            "hosted CI matrix evidence",
            "cryptographic authenticity, signature or non-repudiation",
            "sterile/clean-room evidence",
            "evidence for any commit other than the exact commit/tree named",
            "evidence that an interrupted or timed-out attempt passed or failed validation",
        ],
    }


def build(repo: Path = ROOT) -> dict[str, Any]:
    rows, problems = inventory(repo)
    return {
        "schema": SCHEMA,
        "what": (
            "A committed portability manifest for local validate receipts. It binds raw receipts, "
            "portable companions and compressed complete logs by digest and states exactly how an "
            "independent verifier may consume them. It is evidence bookkeeping, not validation."
        ),
        "decision": "DECISIONS.md D278",
        "generated_by": "scripts/validation_receipt_portability.py build --write",
        "receipt_count": len(rows),
        "portable_receipt_count": sum(row.get("portable_package") is not None for row in rows),
        "legacy_limited_receipt_count": sum(row.get("portable_package") is None for row in rows),
        "receipts": rows,
        "consumer_controls": consumer_controls(),
        "input_hashes": input_hashes(repo, rows),
        "problems": problems,
        "limits": [
            "the manifest cannot recover a receipt that was never adopted or committed",
            "a valid digest chain is tamper-evidence for committed bytes, not cryptographic proof of who ran validation",
            "the complete log can contain machine-local paths inside output text even when package metadata avoids them; it is evidence, not a claim of sterility",
            "the progress digest is local corroboration only: adoption does not copy progress state, so a fresh clone cannot recompute that digest unless the progress file is independently supplied",
            "absence of a portable companion on a legacy receipt is a limitation of that evidence, not proof of contamination or fabrication",
        ],
    }


def compare(repo: Path = ROOT) -> list[str]:
    out = repo / OUT_REL
    if not out.exists():
        return [f"{OUT_REL} is missing"]
    want = render_json(build(repo))
    if out.read_text(encoding="utf-8") != want:
        return [f"{OUT_REL} is not what this tree gives; run make validation-receipt-portability"]
    return []


def cmd_build(args: argparse.Namespace) -> int:
    if args.write:
        built = build(ROOT)
        (ROOT / OUT_REL).write_text(render_json(built), encoding="utf-8")
        print(f"{OUT_REL}: {built['receipt_count']} receipts, {len(built['problems'])} problems")
        return 0 if not built["problems"] else 2
    problems = compare(ROOT)
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


def cmd_verify_file(args: argparse.Namespace) -> int:
    verdict = verify_package(Path(args.package), repo=Path(args.repo))
    print(render_json(verdict), end="")
    return 0 if verdict["valid"] else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--write", action="store_true")
    build_parser.set_defaults(fn=cmd_build)
    verify_parser = sub.add_parser("verify-file")
    verify_parser.add_argument("package")
    verify_parser.add_argument("--repo", default=str(ROOT))
    verify_parser.set_defaults(fn=cmd_verify_file)
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
