#!/usr/bin/env python3
"""Machine-generated integration lane/run provenance, so downstream prose cannot mis-pair lanes.

The wave-18 integration-result prose written outside the repository mis-paired the four
rejected lane-tip hosted run ids with the wrong lane commits, although the committed branch
records the correct pairs. Hand-written prose that pairs a run id with a commit from memory
is the defect surface. This script removes it: the only typed input is the lane disposition
record (branch, lane-tip commit, disposition, decision entry) — no run id is typed anywhere —
and every run-id-to-commit pair is derived from the committed CI ledger, cross-checked against
the typed prose claims and git ancestry, and written as a machine-generated artifact whose
exact prose lines downstream narratives must copy.

    python scripts/integration_lane_run_provenance.py report [--wave wave18]
    python scripts/integration_lane_run_provenance.py build [--wave wave18]
    python scripts/integration_lane_run_provenance.py check [--wave wave18]
    python scripts/integration_lane_run_provenance.py verify-pairing FILE [--wave wave18] [--text]

`verify-pairing` is the downstream control: an integration-result JSON document (or, with
`--text`, a markdown/prose file) that pairs a known lane run id with the wrong commit fails
with exit 2 and names every mis-pair. The scan can only see pairs that co-occur in one JSON
object or one text line; a document that never writes the two beside each other is outside
the control surface, and a run id unknown to the derived provenance is reported but is not a
mis-pair. No command fetches a run, refreshes the ledger, records a prose claim, calls a
model, builds a split, or treats any run as green validation. The derived pairs are recording
provenance, never evidence.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

SCHEMA_INPUT = "contabench.integration_lane_dispositions.v1"
SCHEMA_ARTIFACT = "contabench.integration_lane_run_provenance.v1"
DECISION = "D278"
DISPOSITIONS = {"integrated", "rejected_or_superseded"}
HEX40 = re.compile(r"^[0-9a-f]{40}$")
RUN_ID_RE = re.compile(r"\b[0-9]{8,12}\b")
SHA40_RE = re.compile(r"\b[0-9a-f]{40}\b")
RUN_KEYS = {"run_id", "run", "runId", "runid", "hosted_run", "hosted_run_id"}


class ProvenanceError(RuntimeError):
    """The typed disposition input or committed CI state is unsafe to use."""


def dump(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def load_json(root: Path, rel: str) -> Any:
    try:
        return json.loads((root / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProvenanceError(f"{rel}: {exc}") from exc


def input_rel(wave: str) -> str:
    return f"data/integration/ci_{wave}_lane_dispositions.json"


def artifact_rel(wave: str) -> str:
    return f"data/integration/ci_{wave}_lane_run_provenance.json"


def _sha(value: Any) -> bool:
    return isinstance(value, str) and bool(HEX40.match(value))


def validate_spec(spec: dict[str, Any], wave: str) -> list[str]:
    """Shape and internal-consistency problems of the typed lane disposition input."""
    problems: list[str] = []
    if spec.get("schema") != SCHEMA_INPUT:
        return [f"schema is not {SCHEMA_INPUT}"]
    if spec.get("wave") != wave:
        problems.append(f"wave is not {wave}")
    prefix = spec.get("branch_prefix")
    if not isinstance(prefix, str) or not prefix.endswith("/"):
        problems.append("branch_prefix is not a controlled branch prefix")
        prefix = ""
    seen_branches: set[str] = set()
    seen_tips: set[str] = set()
    lanes = spec.get("lanes")
    if not isinstance(lanes, list) or not lanes:
        problems.append("lanes is not a non-empty list")
        return problems
    for lane in lanes:
        branch = lane.get("branch")
        if not isinstance(branch, str) or not branch.startswith(prefix or " "):
            problems.append(f"a lane branch is missing or outside {prefix}")
            continue
        if branch in seen_branches:
            problems.append(f"{branch}: repeated lane branch")
        seen_branches.add(branch)
        if not _sha(lane.get("tip")):
            problems.append(f"{branch}: no full lowercase lane-tip commit id")
        elif lane["tip"] in seen_tips:
            problems.append(f"{branch}: repeated lane-tip commit")
        seen_tips.add(lane.get("tip", ""))
        if lane.get("disposition") not in DISPOSITIONS:
            problems.append(f"{branch}: uncontrolled disposition")
        if not isinstance(lane.get("decision_entry"), str) or not re.match(
            r"^D[0-9]+$", str(lane.get("decision_entry"))
        ):
            problems.append(f"{branch}: no decision entry label")
        if not isinstance(lane.get("basis"), str) or not lane["basis"].strip():
            problems.append(f"{branch}: no disposition basis")
        if "run_id" in lane or "runs" in lane:
            problems.append(
                f"{branch}: a run id is typed by hand; run pairing is machine-derived only"
            )
    return problems


def load_spec(root: Path, wave: str) -> dict[str, Any]:
    spec = load_json(root, input_rel(wave))
    if not isinstance(spec, dict):
        raise ProvenanceError(f"{input_rel(wave)}: not a JSON object")
    problems = validate_spec(spec, wave)
    if problems:
        raise ProvenanceError("; ".join(problems))
    return spec


def ancestors(root: Path, rev: str) -> set[str]:
    out = subprocess.run(
        ["git", "rev-list", rev],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return set(out.split())


def _prose_line(pair: dict[str, Any]) -> str:
    return (
        f"run `{pair['run_id']}` is the hosted run of lane tip `{pair['head_sha']}` "
        f"(`{pair['branch']}`, disposition `{pair['disposition']}`, {pair['decision_entry']}), "
        f"ledger conclusion `{pair['conclusion']}`"
    )


def derive(
    root: Path,
    wave: str,
    *,
    ledger: dict[str, Any] | None = None,
    claims: dict[str, Any] | None = None,
    rev: str = "HEAD",
) -> dict[str, Any]:
    """The machine-generated lane/run provenance. Pure but for git ancestry reads."""
    spec = load_spec(root, wave)
    ledger = (
        ledger
        if ledger is not None
        else load_json(root, "data/manifests/ci_evidence/runs_ledger.json")
    )
    claims = (
        claims
        if claims is not None
        else load_json(root, "data/manifests/ci_evidence/prose_claims.json")
    )
    merged = ancestors(root, rev)
    ledger_runs = ledger.get("runs", [])
    claims_by_id = {
        c["run_id"]: c for c in claims.get("claims", []) if type(c.get("run_id")) is int
    }
    problems: list[str] = []
    prefix = spec["branch_prefix"]

    lane_rows: list[dict[str, Any]] = []
    pairs: list[dict[str, Any]] = []
    accounted_run_ids: set[int] = set()
    for lane in spec["lanes"]:
        branch = lane["branch"]
        tip = lane["tip"]
        matching = [
            run
            for run in ledger_runs
            if run.get("head_branch") == branch and run.get("head_sha") == tip
        ]
        wrong_sha_same_branch = [
            run
            for run in ledger_runs
            if run.get("head_branch") == branch and run.get("head_sha") != tip
        ]
        run_rows = []
        for run in sorted(matching, key=lambda r: r.get("id", 0)):
            accounted_run_ids.add(run["id"])
            pair = {
                "run_id": run["id"],
                "head_sha": tip,
                "branch": branch,
                "disposition": lane["disposition"],
                "decision_entry": lane["decision_entry"],
                "conclusion": run.get("conclusion"),
                "created_at": run.get("created_at"),
            }
            pairs.append(pair)
            row = dict(pair)
            claim = claims_by_id.get(run["id"])
            if claim is None:
                row["prose_claim_state"] = "absent"
            elif claim.get("head_sha") == tip:
                row["prose_claim_state"] = "present_consistent"
            else:
                row["prose_claim_state"] = "contradictory"
                problems.append(
                    f"run {run['id']}: the committed prose claim pairs it with "
                    f"{claim.get('head_sha')}, not lane tip {tip}"
                )
            row["prose_line"] = _prose_line(pair)
            run_rows.append(row)
        if not matching:
            problems.append(f"{branch}: no ledger run of the lane tip {tip} exists")
        is_ancestor = tip in merged
        if lane["disposition"] == "integrated" and not is_ancestor:
            problems.append(
                f"{branch}: typed integrated but lane tip {tip} is not an ancestor of {rev}"
            )
        if lane["disposition"] == "rejected_or_superseded" and is_ancestor:
            problems.append(
                f"{branch}: typed rejected_or_superseded but lane tip {tip} is an ancestor of {rev}"
            )
        lane_rows.append(
            {
                "branch": branch,
                "tip": tip,
                "disposition": lane["disposition"],
                "decision_entry": lane["decision_entry"],
                "basis": lane["basis"],
                "tip_is_ancestor_of_rev": is_ancestor,
                "ancestry_rev": rev,
                "runs": run_rows,
                "later_same_branch_runs_of_other_commits": [
                    {"run_id": run["id"], "head_sha": run.get("head_sha")}
                    for run in sorted(wrong_sha_same_branch, key=lambda r: r.get("id", 0))
                ],
            }
        )

    unaccounted = [
        {
            "run_id": run["id"],
            "head_branch": run.get("head_branch"),
            "head_sha": run.get("head_sha"),
        }
        for run in sorted(ledger_runs, key=lambda r: r.get("id", 0))
        if str(run.get("head_branch", "")).startswith(prefix)
        and run.get("id") not in accounted_run_ids
    ]
    for row in unaccounted:
        problems.append(
            f"ledger run {row['run_id']} of {row['head_branch']} is accounted by no typed lane"
        )
    seen_pair_runs: dict[int, str] = {}
    for pair in pairs:
        other = seen_pair_runs.get(pair["run_id"])
        if other is not None and other != pair["head_sha"]:
            problems.append(f"run {pair['run_id']} is paired with two commits")
        seen_pair_runs[pair["run_id"]] = pair["head_sha"]

    pairs_sorted = sorted(pairs, key=lambda p: p["run_id"])
    prose_lines = [_prose_line(pair) for pair in pairs_sorted]
    table_lines = [
        "| run | lane tip commit | lane branch | disposition | ledger conclusion |",
        "|---:|---|---|---|---|",
    ]
    for pair in pairs_sorted:
        table_lines.append(
            f"| `{pair['run_id']}` | `{pair['head_sha']}` | `{pair['branch']}` | "
            f"{pair['disposition']} | {pair['conclusion']} |"
        )
    return {
        "schema": SCHEMA_ARTIFACT,
        "what": (
            "Machine-generated integration lane/run provenance: every run-id-to-lane-commit pair is "
            "derived from the committed CI ledger against the typed lane disposition input, never typed "
            "by hand. The prose lines and markdown table are the only correct text for downstream "
            "narratives; `verify-pairing` fails a document that pairs a known lane run with the wrong "
            "commit. Recording provenance, never evidence of a run or of validation (DECISIONS.md "
            f"{DECISION})."
        ),
        "wave": wave,
        "branch_prefix": prefix,
        "input": input_rel(wave),
        "generated_by": "scripts/integration_lane_run_provenance.py build",
        "ancestry_rev": rev,
        "lanes": lane_rows,
        "run_commit_pairs": pairs_sorted,
        "prose": {
            "lines": prose_lines,
            "markdown_table": "\n".join(table_lines),
        },
        "control_surface": (
            "verify-pairing scans pairs co-occurring in one JSON object or one text line; a document "
            "that never writes a run id beside a commit, or that names a run unknown to this artifact, "
            "is outside the control surface and is reported, not failed"
        ),
        "unaccounted_lane_branch_ledger_runs": unaccounted,
        "problems": problems,
    }


# ------------------------------------------------------------------ verify-pairing scan


def _scan_json_obj(obj: Any, path: str, found: list[dict[str, Any]]) -> None:
    if isinstance(obj, dict):
        run_id = None
        for key in RUN_KEYS:
            value = obj.get(key)
            if type(value) is int and value > 0:
                run_id = value
                break
        if run_id is not None:
            for key, value in obj.items():
                if isinstance(value, str) and HEX40.match(value):
                    found.append({"run_id": run_id, "sha": value, "at": f"{path}.{key}"})
        for key, value in obj.items():
            _scan_json_obj(value, f"{path}.{key}", found)
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            _scan_json_obj(value, f"{path}[{index}]", found)


def scan_json_document(text: str) -> list[dict[str, Any]]:
    doc = json.loads(text)
    found: list[dict[str, Any]] = []
    _scan_json_obj(doc, "$", found)
    return found


def scan_text_document(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        runs = {int(m.group(0)) for m in RUN_ID_RE.finditer(line)}
        shas = {m.group(0) for m in SHA40_RE.finditer(line)}
        for run_id in sorted(runs):
            for sha in sorted(shas):
                found.append({"run_id": run_id, "sha": sha, "at": f"line {lineno}"})
    return found


def verify_pairing(artifact: dict[str, Any], text: str, *, as_text: bool) -> dict[str, Any]:
    """Compare every co-occurring run/commit pair of a downstream document with the artifact."""
    known = {pair["run_id"]: pair for pair in artifact["run_commit_pairs"]}
    found = scan_text_document(text) if as_text else scan_json_document(text)
    mis_pairs: list[dict[str, Any]] = []
    consistent: list[dict[str, Any]] = []
    unknown: list[dict[str, Any]] = []
    seen: set[tuple[int, str, str]] = set()
    for hit in found:
        key = (hit["run_id"], hit["sha"], hit["at"])
        if key in seen:
            continue
        seen.add(key)
        pair = known.get(hit["run_id"])
        if pair is None:
            unknown.append(hit)
        elif pair["head_sha"] == hit["sha"]:
            consistent.append({**hit, "branch": pair["branch"]})
        else:
            mis_pairs.append(
                {
                    **hit,
                    "correct_head_sha": pair["head_sha"],
                    "branch": pair["branch"],
                    "disposition": pair["disposition"],
                }
            )
    return {
        "schema": "contabench.integration_lane_pairing_verdict.v1",
        "wave": artifact["wave"],
        "pairs_scanned": len(found),
        "consistent_pairs": consistent,
        "mis_paired": mis_pairs,
        "unknown_run_ids_reported_not_failed": unknown,
        "control_surface": artifact["control_surface"],
        "verdict": "mis_paired" if mis_pairs else "no_mis_pair_in_surface",
    }


def build(root: Path, wave: str) -> dict[str, Any]:
    artifact = derive(root, wave)
    (root / artifact_rel(wave)).write_text(dump(artifact), encoding="utf-8")
    return artifact


def read(root: Path = ROOT, wave: str = "wave18") -> dict[str, Any]:
    return derive(root, wave)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("report", "build", "check"):
        p = sub.add_parser(name)
        p.add_argument("--wave", default="wave18")
    verify = sub.add_parser(
        "verify-pairing",
        help="fail (exit 2) when a downstream document pairs a known lane run with the wrong commit",
    )
    verify.add_argument("file")
    verify.add_argument("--wave", default="wave18")
    verify.add_argument(
        "--text", action="store_true", help="scan prose lines instead of JSON structure"
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "verify-pairing":
            artifact = derive(ROOT, args.wave)
            if artifact["problems"]:
                print(
                    "integration-lane-provenance: the derived provenance itself is inconsistent: "
                    + "; ".join(artifact["problems"]),
                    file=sys.stderr,
                )
                return 2
            try:
                text = (ROOT / args.file).read_text(encoding="utf-8")
            except OSError:
                text = Path(args.file).read_text(encoding="utf-8")
            verdict = verify_pairing(artifact, text, as_text=args.text)
            print(dump(verdict), end="")
            if verdict["verdict"] == "mis_paired":
                print(
                    "integration-lane-provenance: downstream document mis-pairs a lane run",
                    file=sys.stderr,
                )
                return 2
            return 0
        if args.command == "build":
            artifact = build(ROOT, args.wave)
            print(
                dump({"written": artifact_rel(args.wave), "problems": artifact["problems"]}), end=""
            )
            return 0 if not artifact["problems"] else 1
        artifact = derive(ROOT, args.wave)
        if args.command == "report":
            print(dump(artifact), end="")
            return 0
        committed_path = ROOT / artifact_rel(args.wave)
        problems = list(artifact["problems"])
        if not committed_path.exists():
            problems.append(f"{artifact_rel(args.wave)} is not committed")
        elif committed_path.read_text(encoding="utf-8") != dump(artifact):
            problems.append(
                f"{artifact_rel(args.wave)} is not what this tree derives; rebuild it with the build mode"
            )
        print(dump({"problems": problems, "check_passed": not problems}), end="")
        if problems:
            print("integration-lane-provenance: " + "; ".join(problems), file=sys.stderr)
            return 1
        return 0
    except ProvenanceError as exc:
        print(f"integration-lane-provenance: {exc}", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as exc:
        print(f"integration-lane-provenance: git read failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
