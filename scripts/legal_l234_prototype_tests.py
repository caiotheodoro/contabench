"""Which committed tests each L2/L3/L4 prototype patch breaks (DECISIONS.md D139).

The evidence script of D139 compares a patch with the packets and never runs a test. This
script copies the tracked files of the tree to a scratch directory, once per patch under
`data/legal_prototypes/` and once with no patch, runs a fixed list of test files there in one
pytest process, and records the tests that fail with the patch and pass without it. The patch
is then reversed and the copy's `src/` compared with the tree's.

It is a recorded observation, not a gate: a run takes minutes, so `--check` does not repeat it.
`--check` fails if a patch differs from the one that was run or the document is not what the
manifest gives, and prints `stale` (exit 0) if `src/` or a test file of the list has moved
since, in which case the rows are of an older tree and say so.

Decides nothing and edits no file of the tree but its own two outputs. No model call, no
network. The tests run are committed ones that `make validate` already runs; they build no
`test_frozen` item, with a patch or without.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET  # noqa: S405 - reads only the report pytest wrote here
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / "data" / "legal_prototypes"
OUT = ROOT / "data" / "manifests" / "legal_l234_prototype_tests.json"
DOC = ROOT / "docs" / "LEGAL_L234_PROTOTYPE_TESTS.md"
DECISION = "DECISIONS.md D139"

# The files that call the engine or the generators on the facts the three findings are about,
# or hold the wording and citations a patch would have to keep. The full suite is not run:
# every test that compares a committed manifest with the tree fails once a fingerprint moves,
# which the table of the evidence document already says per patch, and the lane was told to keep
# the shared machine free of full-suite runs.
TEST_FILES = (
    "tests/test_rules_and_invariants.py",
    "tests/test_transition_components.py",
    "tests/test_is_in_icms_base.py",
    "tests/test_generator_guards.py",
    "tests/test_l4_credit_evidence.py",
    "tests/test_selective_pair_decision_packages.py",
    "tests/test_prompt_contract.py",
    "tests/test_determinism_and_leakage.py",
    "tests/test_citation_coverage.py",
    "tests/test_conventions_and_agents.py",
    "tests/test_contracts_wording.py",
    "tests/test_statute_corpus.py",
    "tests/test_t7_nulls_and_sampler.py",
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _src_hashes(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): _sha(p.read_bytes())
        for p in sorted((root / "src").rglob("*.py"))
    }


def _digest(hashes: dict[str, str]) -> str:
    return _sha(json.dumps(hashes, sort_keys=True).encode())


def _tracked() -> list[str]:
    res = subprocess.run(  # noqa: S603 - fixed argv
        ["git", "ls-files", "-z"],  # noqa: S607
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return [f for f in res.stdout.decode().split("\0") if f and (ROOT / f).is_file()]


def _copy(parent: Path, name: str) -> Path:
    """The tracked files as they are in the working tree; no `.git`."""
    root = parent / name
    for rel in _tracked():
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, dest)
    return root


def _git_apply(root: Path, patch: Path, *flags: str) -> None:
    subprocess.run(  # noqa: S603 - fixed argv
        ["git", "apply", *flags, str(patch)],  # noqa: S607
        cwd=root,
        check=True,
        capture_output=True,
        env={"PATH": os.environ["PATH"], "GIT_CEILING_DIRECTORIES": str(root.parent)},
    )


def _run_tests(root: Path, report: Path) -> dict[str, Any]:
    res = subprocess.run(  # noqa: S603 - fixed argv
        [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            f"--junitxml={report}",
            "-o",
            "junit_family=xunit1",
            *TEST_FILES,
        ],
        cwd=root,
        env={
            "PYTHONPATH": str(root / "src"),
            "PYTHONHASHSEED": "0",
            "PATH": os.environ["PATH"],
            "HOME": os.environ.get("HOME", str(root)),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    outcome: dict[str, str] = {}
    for case in ET.parse(report).getroot().iter("testcase"):  # noqa: S314
        node = f"{case.get('file')}::{case.get('name')}"
        kinds = {child.tag for child in case}
        if "failure" in kinds or "error" in kinds:
            outcome[node] = "failed"
        elif "skipped" in kinds:
            outcome[node] = "skipped"
        else:
            outcome[node] = "passed"
    return {"exit_code": res.returncode, "outcome": outcome}


def _count(outcome: dict[str, str], kind: str) -> int:
    return sum(v == kind for v in outcome.values())


def run() -> dict[str, Any]:
    tree = _src_hashes(ROOT)
    rows: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="legal_l234_tests_") as tmp:
        parent = Path(tmp)
        root = _copy(parent, "tree")
        base = _run_tests(root, parent / "tree.xml")
        shutil.rmtree(root)
        for patch in sorted(PATCHES.glob("*.patch")):
            root = _copy(parent, patch.stem)
            _git_apply(root, patch)
            got = _run_tests(root, parent / f"{patch.stem}.xml")
            _git_apply(root, patch, "-R")
            restored = _src_hashes(root) == tree
            shutil.rmtree(root)
            broken = sorted(
                n
                for n, v in got["outcome"].items()
                if v == "failed" and base["outcome"].get(n) == "passed"
            )
            rows[f"data/legal_prototypes/{patch.name}"] = {
                "patch_sha256": _sha(patch.read_bytes()),
                "pytest_exit_code": got["exit_code"],
                "tests_run": len(got["outcome"]),
                "passed": _count(got["outcome"], "passed"),
                "failed": _count(got["outcome"], "failed"),
                "skipped": _count(got["outcome"], "skipped"),
                "fail_with_the_patch_and_pass_without": broken,
                "files_with_a_broken_test": sorted({n.split("::")[0] for n in broken}),
                "pass_with_the_patch_and_fail_without": sorted(
                    n
                    for n, v in got["outcome"].items()
                    if v == "passed" and base["outcome"].get(n) == "failed"
                ),
                "same_set_of_tests_as_without": sorted(got["outcome"]) == sorted(base["outcome"]),
                "reversed_patch_restores_every_byte_of_src": restored,
            }
    return {
        "decision": DECISION,
        "issue": 32,
        "decides_nothing": True,
        "edits_no_source_file": True,
        "calls_no_model": True,
        "fetches_nothing": True,
        "runs": 1,
        "is_the_full_suite": False,
        "where": "a copy of the tracked files without .git, one pytest process per copy",
        "python": platform.python_version(),
        "test_files": {f: _sha((ROOT / f).read_bytes()) for f in TEST_FILES},
        "src_sha256": _digest(tree),
        "without_a_patch": {
            "pytest_exit_code": base["exit_code"],
            "tests_run": len(base["outcome"]),
            "passed": _count(base["outcome"], "passed"),
            "failed": _count(base["outcome"], "failed"),
            "skipped": _count(base["outcome"], "skipped"),
            "failing": sorted(n for n, v in base["outcome"].items() if v == "failed"),
        },
        "prototypes": rows,
    }


def staleness(m: dict[str, Any]) -> dict[str, list[str]]:
    """What has moved since the run. A moved patch makes the rows wrong; the rest makes them old."""
    patches = {
        f"data/legal_prototypes/{p.name}": _sha(p.read_bytes()) for p in PATCHES.glob("*.patch")
    }
    recorded = {k: v["patch_sha256"] for k, v in m["prototypes"].items()}
    return {
        "patches": sorted(
            k for k in patches.keys() | recorded.keys() if patches.get(k) != recorded.get(k)
        ),
        "test_files": sorted(
            f
            for f, h in m["test_files"].items()
            if not (ROOT / f).is_file() or _sha((ROOT / f).read_bytes()) != h
        ),
        "src": [] if _digest(_src_hashes(ROOT)) == m["src_sha256"] else ["src/"],
    }


def render(m: dict[str, Any]) -> str:
    base = m["without_a_patch"]
    out = [
        "# Findings L2, L3 and L4: the tests each prototype patch breaks",
        "",
        "Generated by `scripts/legal_l234_prototype_tests.py` (`make legal-l234-prototype-tests`)",
        "from `data/manifests/legal_l234_prototype_tests.json`; do not edit by hand. Recorded by",
        f"`{m['decision']}`; it stands beside `docs/LEGAL_L234_REVIEW_EVIDENCE.md`, whose script",
        "compares each patch with the packets and runs no test.",
        "",
        "**Nothing is decided and no source file is edited.** A test that a patch breaks is not",
        "evidence against the policy the patch prototypes: most of these tests pin the engine as",
        "it is, so a patch that changes the engine is expected to break them. The list is what",
        "an entry that applies a patch would have to rewrite, beside the manifests the evidence",
        "document names.",
        "",
        "## What ran",
        "",
        f"- {m['runs']} run, under Python {m['python']}, in {m['where']}.",
        f"- {len(m['test_files'])} test files, not the full suite. Tests that compare a committed "
        "manifest with the tree are outside the list unless they are in one of these files; "
        "they fail whenever a fingerprint moves, which the evidence document states per patch.",
        f"- Without a patch: {base['tests_run']} tests, {base['passed']} passed, "
        f"{base['failed']} failed, {base['skipped']} skipped (pytest exit code "
        f"{base['pytest_exit_code']}).",
    ]
    if base["failing"]:
        out += ["- Failing without a patch, and so not counted against any patch:"]
        out += [f"  - `{n}`" for n in base["failing"]]
    out += ["", "Test files:", ""]
    out += [f"- `{f}`" for f in sorted(m["test_files"])]
    out += [
        "",
        "## Per patch",
        "",
        "| patch | tests | passed | failed | skipped | fail with the patch, pass without | "
        "reversal restores `src/` |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, row in m["prototypes"].items():
        out.append(
            f"| `{name.rsplit('/', 1)[1]}` | {row['tests_run']} | {row['passed']} | "
            f"{row['failed']} | {row['skipped']} | "
            f"{len(row['fail_with_the_patch_and_pass_without'])} | "
            f"{'yes' if row['reversed_patch_restores_every_byte_of_src'] else 'no'} |"
        )
    out += ["", "## The tests", ""]
    for name, row in m["prototypes"].items():
        broken = row["fail_with_the_patch_and_pass_without"]
        out.append(f"### `{name.rsplit('/', 1)[1]}`")
        out.append("")
        if not broken:
            out.append("No test of the list fails with the patch and passes without it.")
        out += [f"- `{n}`" for n in broken]
        fixed = row["pass_with_the_patch_and_fail_without"]
        if fixed:
            out += ["", "Pass with the patch and fail without:"]
            out += [f"- `{n}`" for n in fixed]
        out.append("")
    out += [
        "## Limits",
        "",
        "- One run on a shared machine. No test of the list is known to be flaky, and none was "
        "run twice to find out.",
        "- A test is named, not explained: the manifest holds no failure message, because the "
        "messages carry scratch paths that differ from run to run.",
        "- A patch that breaks no test of the list is not shown to be safe; the list is "
        f"{len(m['test_files'])} files and the full suite was not run.",
        "- The copy has no `.git`; a test that reads history behaves there as in an exported "
        "tree, not as in a clone.",
        "- `--check` does not repeat the run. It prints `stale` when `src/` or a listed test "
        "file has moved since; the rows are then of an older tree.",
        "",
    ]
    return "\n".join(out)


def _serialized(m: dict[str, Any]) -> str:
    return json.dumps(m, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.check:
        manifest = run()
        OUT.write_text(_serialized(manifest), "utf-8")
        DOC.write_text(render(manifest), "utf-8")
        print(f"wrote {OUT.relative_to(ROOT)} and {DOC.relative_to(ROOT)}")
        return 0
    manifest = json.loads(OUT.read_text("utf-8"))
    moved = staleness(manifest)
    bad = [f"{p}: not the patch that was run" for p in moved["patches"]]
    if DOC.read_text("utf-8") != render(manifest):
        bad.append(f"{DOC.relative_to(ROOT)} is not what the manifest gives")
    for line in bad:
        print(f"legal-l234-prototype-tests: {line}", file=sys.stderr)
    if bad:
        print("legal-l234-prototype-tests: run `make legal-l234-prototype-tests`", file=sys.stderr)
        return 1
    old = moved["test_files"] + moved["src"]
    state = f"stale ({', '.join(old)} moved since the run)" if old else "current"
    print(f"legal-l234-prototype-tests: {state}; one recorded run, not repeated here")
    return 0


if __name__ == "__main__":
    sys.exit(main())
