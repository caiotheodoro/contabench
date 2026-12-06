"""Exact-rerun readiness for the statute-mutant report, without starting that run.

The committed report is global evidence about the hashed suite: it records the SHA-256 of every
tracked file under `src/contabench/` and `tests/` at the start of one control run plus one run of
every planted statutory mutant. Once any ordinary hashed test file moves, no partial mode of
`scripts/statute_mutants.py` can make those bytes a report of the later tree. This package writes
that distinction down as data, separates byte identity (`identical`) from the weaker content
reading (`kills_supported`), and fixes the exact shell blocks and preflight controls for the only
refresh path that can restore byte identity: a full mutant run on one clean tree.

It plants no mutant, starts no pytest process, calls no model, uses no network and builds no
`test_frozen` item. It also decides nothing: whether `identical`, another byte-fresh class, or
`kills_supported` is enough for a tag, paper or merge remains the owner's open gate
`issue-21-mutant-report-policy`.

    python scripts/statute_mutant_rerun_readiness.py --write   # rewrite manifest and document
    python scripts/statute_mutant_rerun_readiness.py           # compare both byte for byte
    python scripts/statute_mutant_rerun_readiness.py preflight --out PATH  # cheap local controls
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/manifests/statute_mutant_rerun_readiness.json"
DOC = ROOT / "docs/STATUTE_MUTANT_RERUN_READINESS.md"
BEGIN = "<!-- BEGIN GENERATED: statute-mutant-rerun-readiness -->"
END = "<!-- END GENERATED: statute-mutant-rerun-readiness -->"
SCHEMA = "contabench.statute_mutant_rerun_readiness.v1"
REPORT_REL = "data/manifests/statute_mutants_report.json"
FRESHNESS_REL = "data/manifests/statute_mutants_freshness.json"
ADOPTION_REL = "data/manifests/statute_report_adoption.json"
ADOPTION_HISTORY_REL = "data/manifests/statute_report_adoption_history.json"
GATE = "issue-21-mutant-report-policy"
OUTPUT_RELS = (REPORT_REL, FRESHNESS_REL, ADOPTION_REL, ADOPTION_HISTORY_REL)


def _load_mutants_script(root: Path = ROOT):
    spec = importlib.util.spec_from_file_location(
        "statute_mutants_for_rerun_readiness", root / "scripts/statute_mutants.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


sm = _load_mutants_script()


def render_json(value: Any) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def _json(rel: str) -> dict[str, Any]:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def doc_with_block(document: str, block: str) -> str:
    before, rest = document.split(BEGIN, 1)
    _old, after = rest.split(END, 1)
    return before + BEGIN + "\n\n" + block.rstrip() + "\n\n" + END + after


def _counts(adoption: dict[str, Any]) -> dict[str, int]:
    rows = adoption.get("rows", {})
    return {
        "kills_supported": len(rows.get("kills_supported", [])),
        "kills_not_supported": len(rows.get("kills_not_supported", [])),
        "survivors_holding": len(rows.get("survivors_holding", [])),
        "survivors_not_reverified": len(rows.get("survivors_not_reverified", [])),
        "differing_files": len(adoption.get("files_that_differ", [])),
    }


def requirements(
    hash_state: str, evidence_class: str, rows: dict[str, list[str]]
) -> dict[str, Any]:
    """What follows from the state, not a policy choice about what evidence is enough."""
    byte_fresh = hash_state in {"current", "current_but_for_files_never_run_on_a_mutant"} or (
        evidence_class in {"identical", "identical_but_for_files_never_run"}
    )
    kills_have_support = not rows.get("kills_not_supported", []) and evidence_class in {
        "identical",
        "identical_but_for_files_never_run",
        "equivalent",
        "kills_supported",
    }
    survivors = rows.get("survivors_holding", []) + rows.get("survivors_not_reverified", [])
    return {
        "to_restore_identical_byte_identity": {
            "full_report_run_required": not byte_fresh,
            "selective_scope_can_suffice": False,
            "because": (
                "the report hashes the whole tracked source-and-test suite at the start of one run; "
                "a later partial mode does not rewrite those suite hashes"
            ),
        },
        "to_keep_the_present_killed_rows_supported_as_kills_supported": {
            "full_report_run_required": not kills_have_support,
            "because": (
                "every killed row still names at least one behaviour test in a file that did not move"
                if kills_have_support
                else "at least one killed row has no still-standing behaviour test"
            ),
        },
        "to_reverify_survivors_and_the_control_list": {
            "full_report_run_required": bool(survivors) or not byte_fresh,
            "because": (
                "an added or changed test can fail on a survivor and can enter the control list; "
                "the content reading does not run it"
            ),
        },
    }


def command_rows() -> list[dict[str, Any]]:
    setup = "\n".join(
        [
            "set -euo pipefail",
            'export STATUTE_MUTANT_COMMIT="$(git rev-parse HEAD)"',
            'export STATUTE_MUTANT_LOG_ROOT="$HOME/contabench-durable/statute-mutant-rerun/$STATUTE_MUTANT_COMMIT/logs"',
            'mkdir -p "$STATUTE_MUTANT_LOG_ROOT"',
            'printf \'commit=%s\\nlog_root=%s\\n\' "$STATUTE_MUTANT_COMMIT" "$STATUTE_MUTANT_LOG_ROOT" | tee "$STATUTE_MUTANT_LOG_ROOT/execution-context.txt"',
            'git status --porcelain --untracked-files=no | tee "$STATUTE_MUTANT_LOG_ROOT/tracked-status-before.txt"',
            'test ! -s "$STATUTE_MUTANT_LOG_ROOT/tracked-status-before.txt"',
        ]
    )
    install = "\n".join(
        [
            "set -euo pipefail",
            'UV_PYTHON=3.12 uv sync --locked --extra dev 2>&1 | tee "$STATUTE_MUTANT_LOG_ROOT/uv-sync.console.log"',
            '.venv/bin/python -VV 2>&1 | tee "$STATUTE_MUTANT_LOG_ROOT/python-version.txt"',
        ]
    )
    preflight = "\n".join(
        [
            "set -euo pipefail",
            'env PYTHONPATH=src .venv/bin/python scripts/statute_mutant_rerun_readiness.py preflight --out "$STATUTE_MUTANT_LOG_ROOT/preflight.json" 2>&1 | tee "$STATUTE_MUTANT_LOG_ROOT/preflight.console.log"',
        ]
    )

    def mutant_run(name: str, fresh: bool) -> str:
        flag = " --fresh" if fresh else ""
        return "\n".join(
            [
                "# The only refresh path that can restore byte identity. Do not run it under `set -e`:",
                "# its exit code is evidence and is preserved before the shell stops.",
                'attempt="$STATUTE_MUTANT_LOG_ROOT/$(date -u +%Y%m%dT%H%M%SZ)-' + name + '"',
                "set +e",
                "env PYTHONPATH=src .venv/bin/python scripts/statute_mutants.py"
                + flag
                + ' --jobs 1 2>&1 | tee "$attempt.console.log"',
                'rc="${PIPESTATUS[0]}"',
                'printf \'%s\\n\' "$rc" | tee "$attempt.exit-code"',
                "set -e",
                'test "$rc" -eq 0',
            ]
        )

    full_run = mutant_run("full-run-fresh", fresh=True)
    resume_run = mutant_run("full-run-resume", fresh=False)
    refresh = "\n".join(
        [
            "set -euo pipefail",
            'env PYTHONPATH=src .venv/bin/python scripts/statute_mutants.py --freshness 2>&1 | tee "$STATUTE_MUTANT_LOG_ROOT/freshness.console.log"',
            'env PYTHONPATH=src .venv/bin/python scripts/statute_report_adoption.py 2>&1 | tee "$STATUTE_MUTANT_LOG_ROOT/adoption.console.log"',
        ]
    )
    checks = "\n".join(
        [
            "set -euo pipefail",
            'env PYTHONPATH=src .venv/bin/python scripts/statute_mutants.py --check 2>&1 | tee "$STATUTE_MUTANT_LOG_ROOT/statute-mutants-check.console.log"',
            "# This REQUIRE is the production target of a byte-refresh run, not the owner's acceptance policy.",
            'env PYTHONPATH=src .venv/bin/python scripts/statute_report_adoption.py --check --require identical_but_for_files_never_run 2>&1 | tee "$STATUTE_MUTANT_LOG_ROOT/adoption-check.console.log"',
        ]
    )
    archive = "\n".join(
        [
            "set -euo pipefail",
            'for f in data/manifests/statute_mutants_report.json data/manifests/statute_mutants_freshness.json data/manifests/statute_report_adoption.json data/manifests/statute_report_adoption_history.json; do install -D "$f" "$STATUTE_MUTANT_LOG_ROOT/tree-artifacts/$f"; done',
            'git diff -- data/manifests/statute_mutants_report.json data/manifests/statute_mutants_freshness.json data/manifests/statute_report_adoption.json data/manifests/statute_report_adoption_history.json | tee "$STATUTE_MUTANT_LOG_ROOT/output-files.diff"',
        ]
    )
    return [
        {
            "id": "setup-clean-tree-context",
            "phase": "preparation",
            "long_running": False,
            "starts_mutants": 0,
            "command": setup,
            "must_hold_before_full_run": True,
        },
        {
            "id": "install-locked-environment",
            "phase": "preparation",
            "long_running": False,
            "starts_mutants": 0,
            "command": install,
            "must_hold_before_full_run": True,
        },
        {
            "id": "preflight",
            "phase": "preflight",
            "long_running": False,
            "starts_mutants": 0,
            "command": preflight,
            "must_hold_before_full_run": True,
        },
        {
            "id": "full-mutant-run-fresh",
            "phase": "measurement",
            "long_running": True,
            "starts_mutants": "all",
            "command": full_run,
            "must_hold_before_full_run": False,
        },
        {
            "id": "full-mutant-run-resume",
            "phase": "measurement",
            "long_running": True,
            "starts_mutants": "the rows absent from the same content-keyed journal, then every row not already there",
            "command": resume_run,
            "must_hold_before_full_run": False,
        },
        {
            "id": "refresh-freshness-and-adoption",
            "phase": "post-run",
            "long_running": False,
            "starts_mutants": 0,
            "command": refresh,
            "must_hold_before_full_run": False,
        },
        {
            "id": "post-run-checks",
            "phase": "post-run",
            "long_running": False,
            "starts_mutants": 0,
            "command": checks,
            "must_hold_before_full_run": False,
        },
        {
            "id": "archive-output-artifacts",
            "phase": "post-run",
            "long_running": False,
            "starts_mutants": 0,
            "command": archive,
            "must_hold_before_full_run": False,
        },
    ]


def build() -> dict[str, Any]:
    report = _json(REPORT_REL)
    freshness = _json(FRESHNESS_REL)
    adoption = _json(ADOPTION_REL)
    counts = _counts(adoption)
    rows = adoption.get("rows", {})
    req = requirements(adoption.get("hash_state"), adoption.get("evidence_class"), rows)
    n_mutants = len(sm.MUTANTS)
    mutant_list_matches = report.get("mutants_sha256") == sm.mutants_sha256()
    return {
        "schema": SCHEMA,
        "what": (
            "exact-rerun readiness for the committed statute-mutant report: what byte identity "
            "means, what kills_supported means, why no partial mode refreshes the report, and "
            "the controlled full-run path"
        ),
        "written_by": "scripts/statute_mutant_rerun_readiness.py --write; no mutant planted, no test run",
        "holds_for": "the tree this file is committed with; the check compares it byte for byte",
        "decides_nothing": (
            f"which adoption class is enough remains the owner's open gate {GATE}; "
            "the commands are readiness, not authorization to execute or to quote a class"
        ),
        "inputs": {
            "report": {
                "path": REPORT_REL,
                "sha256": _sha(REPORT_REL),
                "run_on": report.get("run_on"),
                "python": report.get("python"),
                "pytest_processes_at_a_time": report.get("pytest_processes_at_a_time"),
                "n_mutants": report.get("n_mutants"),
                "survivors": report.get("survivors"),
                "n_control_failures_not_counted_as_kills": len(
                    report.get("control_failures_not_counted_as_kills", [])
                ),
                "mutant_list_is_the_scripts": mutant_list_matches,
            },
            "freshness": {
                "path": FRESHNESS_REL,
                "state": freshness.get("state"),
                "n_differ_and_make_the_report_stale": len(
                    freshness.get("differ_and_make_the_report_stale", [])
                ),
                "n_differ_and_are_never_run_on_a_mutant": len(
                    freshness.get("differ_and_are_never_run_on_a_mutant", [])
                ),
            },
            "adoption": {
                "path": ADOPTION_REL,
                "hash_state": adoption.get("hash_state"),
                "evidence_class": adoption.get("evidence_class"),
                "counts": counts,
            },
        },
        "class_distinction": {
            "identical": {
                "is_byte_identity": True,
                "means": (
                    "every hashed tracked file under src/contabench/ and tests/ is the bytes "
                    "the full run started from"
                ),
                "does_not_mean": (
                    "that scripts, data files or documents tests read are unchanged, that no "
                    "statutory defect remains, or that the owner accepts the evidence"
                ),
            },
            "identical_but_for_files_never_run": {
                "is_byte_identity": "byte-fresh under the D105 exception",
                "means": (
                    "the only differing hashed files are test files the run deselected as a whole"
                ),
                "does_not_mean": "a weaker or stronger statutory claim than identical under this hash rule",
            },
            "kills_supported": {
                "is_byte_identity": False,
                "means": (
                    "a content reading finds that every killed row still names a behaviour test "
                    "in a file that did not move; no mutant was planted and no test was run"
                ),
                "does_not_mean": (
                    "byte identity, reverification of survivors, stability of the control list, "
                    "or owner acceptance for a tag, paper or merge"
                ),
            },
            "required_rendering": (
                "never render kills_supported as identical or as a full run of this tree; "
                "identical or the D105 byte-fresh exception may be rendered only when the "
                "adoption record itself carries that stronger class"
            ),
        },
        "state_on_this_tree": {
            "hash_state": adoption.get("hash_state"),
            "evidence_class": adoption.get("evidence_class"),
            "exact_report_byte_identity": adoption.get("evidence_class") == "identical",
            "all_killed_rows_have_standing_tests": not rows.get("kills_not_supported", []),
            "survivors_in_the_committed_report": report.get("survivors"),
            "survivors_not_reverified_on_this_tree": rows.get("survivors_not_reverified", []),
            "files_that_differ": adoption.get("files_that_differ", []),
        },
        "owner_policy": {
            "gate": GATE,
            "state": "open",
            "selected_class": None,
            "make_validate_runs_the_adoption_check": False,
            "options_none_in_force": adoption.get("policy_options_none_in_force", []),
        },
        "why_no_partial_refresh": [
            {
                "pathway": "scripts/statute_mutants.py --only IDS",
                "can_refresh_the_report": False,
                "because": "it runs engine-facing tests only, has no control run and writes no report",
            },
            {
                "pathway": "scripts/statute_mutants.py --recheck",
                "can_refresh_the_report": False,
                "because": "it refuses a stale report and re-plants only survivors of the committed report",
            },
            {
                "pathway": "scripts/statute_mutants.py --regeneration-only",
                "can_refresh_the_report": False,
                "because": "it is a bounded recheck of regeneration-only rows and the committed report lists none",
            },
            {
                "pathway": "editing freshness or adoption manifests",
                "can_refresh_the_report": False,
                "because": "those files are readings of the report and tree; editing them cannot create a missing mutant row",
            },
        ],
        "rerun_required": req,
        "exact_rerun_unit": {
            "scope": "one control run plus every mutant of scripts/statute_mutants.py, in one clean tree",
            "n_mutants_in_the_script": n_mutants,
            "jobs_in_these_commands": 1,
            "why_jobs_1_here": (
                "the conservative shared-machine command; the report records whatever jobs a real run uses"
            ),
            "outputs_that_move_together": list(OUTPUT_RELS),
            "required_conditions": [
                "the target commit is chosen by the integration or owner context, not improvised by the runner",
                "the tracked tree is clean before the run",
                "the locked environment is installed under Python 3.12 in these commands",
                "every mutant anchor occurs exactly once",
                "no tracked file changes while the run is in progress",
                "the report is committed as the run wrote it; rows are never edited by hand",
                "survivors and control failures are reported even when unflattering",
            ],
        },
        "commands": command_rows(),
        "preflight_checks": [
            {
                "check": "git_work_tree_present",
                "proves": "the command runs in a checkout whose commit and tracked status git can read",
                "does_not_prove": "that the commit is the owner- or integration-chosen target",
            },
            {
                "check": "tracked_tree_is_clean",
                "proves": "no tracked file differs before the run starts",
                "does_not_prove": "that a file cannot change during the run; the runner checks again at the end",
            },
            {
                "check": "locked_environment_python_3_12",
                "proves": ".venv/bin/python exists and is Python 3.12",
                "does_not_prove": "that this interpreter choice validates every supported interpreter",
            },
            {
                "check": "mutant_anchors_apply",
                "proves": "every planted replacement can be placed exactly once on this tree",
                "does_not_prove": "that any mutant is killed or survives",
            },
            {
                "check": "mutant_list_matches_committed_report",
                "proves": "the committed report rows and this script name the same mutant list",
                "does_not_prove": "that the report is current; on this tree it is not",
            },
        ],
        "refusal_rules": [
            "do not use --only, --recheck, --regeneration-only or --summarise as a freshness substitute",
            "do not edit a report row, survivor list, control list or suite hash by hand",
            "do not copy a journal across trees; a journal resumes only the content-keyed run that wrote it, and an interrupted run is resumed rather than restarted or hidden",
            "do not delete or rerun away a survivor or control failure because it is unflattering",
            "do not quote kills_supported with wording reserved for identical byte identity",
            "do not run the long block in a dirty tracked tree or before the preflight passes",
        ],
        "limits": [
            "a readiness package only: no mutant was planted and no pytest process was started for it",
            "the exact commands are fixed for Python 3.12 and one mutant worker; they are not a claim that other environments are invalid",
            "scripts, data files and documents tests read remain outside the report hash, as the adoption record already states",
            "the target commit is deliberately not hardcoded: choosing it is integration or owner context",
            "a completed full run supersedes this package's state rows but does not decide the owner's adoption policy",
        ],
    }


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell).replace("\n", "<br>") for cell in row) + " |")
    return "\n".join(lines)


def render_block(built: dict[str, Any]) -> str:
    inp = built["inputs"]
    state = built["state_on_this_tree"]
    req = built["rerun_required"]
    commands = built["commands"]
    parts = [
        "Generated by `scripts/statute_mutant_rerun_readiness.py` from committed report, freshness and adoption artifacts. Nothing here is a mutation run, an owner policy, or permission to execute.",
        "### 1. State on this tree",
        _table(
            ["Quantity", "Value"],
            [
                ["report run commit", f"`{inp['report']['run_on'].get('commit')}`"],
                ["hash state", f"`{state['hash_state']}`"],
                ["evidence class", f"`{state['evidence_class']}`"],
                ["killed rows still supported", inp["adoption"]["counts"]["kills_supported"]],
                ["killed rows not supported", inp["adoption"]["counts"]["kills_not_supported"]],
                ["survivors in report", len(inp["report"]["survivors"] or [])],
                [
                    "control failures in report",
                    inp["report"]["n_control_failures_not_counted_as_kills"],
                ],
                [
                    "files differing under the hash rule",
                    inp["adoption"]["counts"]["differing_files"],
                ],
            ],
        ),
        "### 2. The distinction that must not be blurred",
        _table(
            ["Class", "Byte identity?", "Means", "Does not mean"],
            [
                [
                    "`identical`",
                    "yes",
                    built["class_distinction"]["identical"]["means"],
                    built["class_distinction"]["identical"]["does_not_mean"],
                ],
                [
                    "`kills_supported`",
                    "no",
                    built["class_distinction"]["kills_supported"]["means"],
                    built["class_distinction"]["kills_supported"]["does_not_mean"],
                ],
            ],
        ),
        "### 3. Why no partial mode refreshes the report",
        _table(
            ["Pathway", "Can refresh?", "Why"],
            [
                [f"`{row['pathway']}`", "no", row["because"]]
                for row in built["why_no_partial_refresh"]
            ],
        ),
        "### 4. What a rerun is required for",
        _table(
            ["Purpose", "Full report run required?", "Selective scope sufficient?"],
            [
                [
                    "restore identical byte identity",
                    req["to_restore_identical_byte_identity"]["full_report_run_required"],
                    req["to_restore_identical_byte_identity"]["selective_scope_can_suffice"],
                ],
                [
                    "keep present killed rows supported as kills_supported",
                    req["to_keep_the_present_killed_rows_supported_as_kills_supported"][
                        "full_report_run_required"
                    ],
                    "not applicable",
                ],
                [
                    "reverify survivors and the control list",
                    req["to_reverify_survivors_and_the_control_list"]["full_report_run_required"],
                    "no",
                ],
            ],
        ),
        "### 5. Exact command blocks",
        "Run from the root of a clean clone of the chosen target commit, in order. The long block is a measurement run; every other block is cheap. `bash -n` parses these blocks in the tests, but the package itself executes none of them.",
    ]
    for command in commands:
        suffix = " (long-running measurement)" if command["long_running"] else ""
        parts.extend(
            [
                f"#### `{command['id']}`{suffix}",
                "```bash\n" + command["command"] + "\n```",
            ]
        )
    parts.extend(
        [
            "### 6. Preflight controls",
            _table(
                ["Check", "Proves", "Does not prove"],
                [
                    [f"`{row['check']}`", row["proves"], row["does_not_prove"]]
                    for row in built["preflight_checks"]
                ],
            ),
            "### 7. Refusals",
            "\n".join(f"- {row}" for row in built["refusal_rules"]),
            "### 8. Limits",
            "\n".join(f"- {row}" for row in built["limits"]),
        ]
    )
    return "\n\n".join(parts) + "\n"


def write_outputs() -> None:
    built = build()
    OUT.write_text(render_json(built), encoding="utf-8")
    document = DOC.read_text(encoding="utf-8")
    DOC.write_text(doc_with_block(document, render_block(built)), encoding="utf-8")


def compare_outputs() -> list[str]:
    built = build()
    problems = []
    if not OUT.exists() or OUT.read_text(encoding="utf-8") != render_json(built):
        problems.append(f"{OUT.relative_to(ROOT)} is not what this tree gives")
    if DOC.exists():
        document = DOC.read_text(encoding="utf-8")
        if document != doc_with_block(document, render_block(built)):
            problems.append(f"{DOC.relative_to(ROOT)} generated block is not what this tree gives")
    else:
        problems.append(f"{DOC.relative_to(ROOT)} is missing")
    return problems


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, check=False)


def evaluate_preflight(observed: dict[str, Any]) -> dict[str, Any]:
    checks = {
        "git_work_tree_present": bool(observed.get("inside_work_tree")),
        "tracked_tree_is_clean": observed.get("tracked_status_lines") == 0,
        "locked_environment_python_3_12": bool(observed.get("venv_python_3_12")),
        "mutant_anchors_apply": observed.get("anchors_bad") == [],
        "mutant_list_matches_committed_report": bool(observed.get("mutant_list_matches")),
    }
    rows = [
        {"check": name, "held": held, "observed": observed.get(observed_key)}
        for (name, held), observed_key in zip(
            checks.items(),
            [
                "inside_work_tree",
                "tracked_status_lines",
                "venv_python_version",
                "anchors_bad",
                "mutant_list_matches",
            ],
            strict=True,
        )
    ]
    return {
        "schema": "contabench.statute_mutant_rerun_preflight.v1",
        "ready": all(checks.values()),
        "checks": rows,
        "does_not_prove": [
            "that this checkout is the owner- or integration-chosen target commit",
            "that no file can change during the long run",
            "that any mutant is killed or survives",
            "that the owner accepts identical or any other adoption class",
        ],
    }


def observe_preflight(root: Path = ROOT) -> dict[str, Any]:
    inside = _git(root, "rev-parse", "--is-inside-work-tree")
    status = _git(root, "status", "--porcelain", "--untracked-files=no")
    venv = root / ".venv/bin/python"
    version = None
    venv_ok = False
    if venv.exists():
        got = subprocess.run(
            [
                str(venv),
                "-c",
                "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')",
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        version = got.stdout.strip() if got.returncode == 0 else None
        venv_ok = version == "3.12"
    try:
        report = _json(REPORT_REL)
        mutant_list_matches = report.get("mutants_sha256") == sm.mutants_sha256()
    except (OSError, ValueError):
        mutant_list_matches = False
    try:
        anchors_bad = sm.anchors_apply(root)
    except (OSError, ValueError):
        anchors_bad = ["anchors could not be read"]
    return {
        "inside_work_tree": inside.returncode == 0 and inside.stdout.strip() == "true",
        "head": (_git(root, "rev-parse", "HEAD").stdout.strip() or None),
        "tracked_status_lines": len(status.stdout.splitlines()) if status.returncode == 0 else None,
        "venv_python_version": version,
        "venv_python_3_12": venv_ok,
        "anchors_bad": anchors_bad,
        "mutant_list_matches": mutant_list_matches,
        "python_running_preflight": platform.python_version(),
        "pid": os.getpid(),
    }


def preflight(out_path: Path | None = None) -> int:
    observed = observe_preflight()
    report = evaluate_preflight(observed)
    report["observed"] = observed
    text = render_json(report)
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0 if report["ready"] else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="rewrite the manifest and document")
    sub = parser.add_subparsers(dest="command")
    pre = sub.add_parser("preflight", help="cheap local controls; starts no run")
    pre.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    if args.command == "preflight":
        return preflight(args.out)
    if args.write:
        write_outputs()
        return 0
    problems = compare_outputs()
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
