"""Say which commit the rows of the named-defect report are of, and whether this tree is it.

`scripts/named_defects.py` writes `data/manifests/named_defects_report.json` and records
nothing about the tree it ran on. This script keeps that beside the report, in
`data/manifests/named_defects_run.json`, and never edits the report (DECISIONS.md D112).

    PYTHONPATH=src python scripts/named_defects_run.py record --commit SHA --workers 2 \
        --exit-code 0 --python 3.12.16 --notes notes.json
    PYTHONPATH=src python scripts/named_defects_run.py check

`record` reads the committed report and the named commit; it runs no test. It stores the git
blob id of every file of that commit under `src/contabench/` and `tests/`, and of
`scripts/named_defects.py`, and a SHA-256 of the report's rows (defects and neutral rows, not
the totals, which `--resummarise` may recompute). `--notes` is a JSON object written as it is
under `observed`: what the person who made the run saw, which no program here can check.

`check` compares those ids with the tracked files of this tree and names what differs, in three
classes. A defect file or the script changed: the rows are not of this tree. A test file
changed, appeared or went: no neutral row has shown that the new test passes on a comment, so
the gate lists are unshown for it. Another file under `src/contabench/` changed: the same, for
the tests that read it. Scripts other than the one named, data and documents are not compared.
Exits 1 when anything differs.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "data" / "manifests" / "named_defects_run.json"
SCRIPT = "scripts/named_defects.py"
COMPARED = ("src/contabench", "tests", SCRIPT)
NOT_COMPARED = (
    "scripts other than scripts/named_defects.py, data files and documents that tests read; "
    "the environment the run was made in beyond the Python version it was told"
)


def _named_defects():
    spec = importlib.util.spec_from_file_location("_run_named_defects", ROOT / SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(*args: str, root: Path = ROOT) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True
    ).stdout


def rows_sha256(report: dict) -> str:
    """SHA-256 of the rows alone, so recomputed totals do not move it."""
    rows = {"defects": report["defects"], "neutral_controls": report["neutral_controls"]}
    text = json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def blobs_of_commit(commit: str, root: Path = ROOT) -> dict[str, str]:
    """Path to git blob id for the compared files of a commit."""
    out = _git("ls-tree", "-r", "-z", commit, "--", *COMPARED, root=root)
    blobs = {}
    for entry in out.split("\0"):
        if entry:
            meta, path = entry.split("\t", 1)
            blobs[path] = meta.split()[2]
    return dict(sorted(blobs.items()))


def blobs_of_tree(root: Path = ROOT) -> dict[str, str]:
    """Path to git blob id for the compared tracked files as they are on disk."""
    paths = [p for p in _git("ls-files", "-z", "--", *COMPARED, root=root).split("\0") if p]
    paths = [p for p in paths if (root / p).is_file()]
    ids = subprocess.run(
        ["git", "hash-object", "--no-filters", "--stdin-paths"],
        cwd=root,
        input="\n".join(paths) + "\n",
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return dict(sorted(zip(paths, ids, strict=True)))


def differences(recorded: dict[str, str], now: dict[str, str], defect_files: list[str]) -> dict:
    """Files whose blob differs, or that exist on one side only, by what that means."""
    differing = sorted(p for p in set(recorded) | set(now) if recorded.get(p) != now.get(p))
    rows_not_of_tree = [p for p in differing if p in defect_files or p == SCRIPT]
    tests = [p for p in differing if p.startswith("tests/")]
    other = [p for p in differing if p not in rows_not_of_tree and p not in tests]
    return {
        "defect_files_or_script": rows_not_of_tree,
        "test_files": tests,
        "other_source_files": other,
    }


def staleness(run: dict, report: dict, now: dict[str, str]) -> dict:
    diff = differences(run["compared_file_blobs"], now, run["defect_files"])
    rows_match = run["rows_sha256"] == rows_sha256(report)
    return {
        "rows_are_the_recorded_rows": rows_match,
        "differs_from_the_run_commit": diff,
        "current": rows_match and not any(diff.values()),
    }


def record(args: argparse.Namespace) -> int:
    nd = _named_defects()
    report = json.loads(nd.REPORT.read_text(encoding="utf-8"))
    commit = _git("rev-parse", "--verify", f"{args.commit}^{{commit}}").strip()
    observed = json.loads(Path(args.notes).read_text(encoding="utf-8")) if args.notes else {}
    payload = {
        "what": (
            "the commit the rows of data/manifests/named_defects_report.json were made on, "
            "as told to this script by whoever made the run; the report is not edited"
        ),
        "report": str(nd.REPORT.relative_to(ROOT)),
        "rows_sha256": rows_sha256(report),
        "rows_sha256_is_of": "defects and neutral_controls, keys sorted, no whitespace",
        "run_on": {"commit": commit, "tree": _git("rev-parse", f"{commit}^{{tree}}").strip()},
        "command": f"PYTHONPATH=src python scripts/named_defects.py --workers {args.workers}",
        "workers": args.workers,
        "exit_code": args.exit_code,
        "python": args.python,
        "defect_files": list(nd.DEFECT_FILES),
        "compared": list(COMPARED),
        "not_compared": NOT_COMPARED,
        "compared_file_blobs": blobs_of_commit(commit),
        "observed": observed,
    }
    RUN.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {RUN.relative_to(ROOT)}")
    return 0


def check() -> int:
    nd = _named_defects()
    if not RUN.exists():
        print(f"no full run is recorded: {RUN.relative_to(ROOT)} is absent")
        return 1
    run = json.loads(RUN.read_text(encoding="utf-8"))
    report = json.loads(nd.REPORT.read_text(encoding="utf-8"))
    state = staleness(run, report, blobs_of_tree())
    commit = run["run_on"]["commit"]
    if state["current"]:
        print(f"the rows are of {commit} and no compared file differs from it")
        print(f"not compared: {run['not_compared']}")
        return 0
    if not state["rows_are_the_recorded_rows"]:
        print("the rows of the report are not the rows this record was written for")
    diff = state["differs_from_the_run_commit"]
    for label, text in (
        ("defect_files_or_script", "the rows are not of this tree; a full run is owed"),
        ("test_files", "no neutral row shows these tests pass on a comment"),
        ("other_source_files", "no row was made with these files as they are"),
    ):
        if diff[label]:
            print(f"differs from {commit} ({text}):")
            for path in diff[label]:
                print(f"  {path}")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    rec = sub.add_parser("record", help="write the record for the committed report; no test run")
    rec.add_argument("--commit", required=True)
    rec.add_argument("--workers", type=int, required=True)
    rec.add_argument("--exit-code", type=int, required=True)
    rec.add_argument("--python", required=True)
    rec.add_argument("--notes", default="")
    sub.add_parser("check", help="compare the record with this tree; exits 1 on a difference")
    args = parser.parse_args()
    return record(args) if args.mode == "record" else check()


if __name__ == "__main__":
    sys.exit(main())
