"""Executable-readiness package for the strict-parsing pairs no rehearsal walks.

Offline; calls no model, builds no `test_frozen` item, walks no migration, edits no parser and
signs nothing. `--write` writes `data/manifests/strict_json_unwalked_pair_execution_readiness.json`
and the generated block of `docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md`; without it
both are compared byte for byte. The package turns the protocol of D169 into run commands,
durable log paths, preflight/archive/collection controls, a pair-selection matrix and the
operator's signature checklist. It does not answer the operator's selection questions: every
pair row stays undecided and the package is expected to say `blocked` on this tree because the
committed rehearsal harness carries none of the six proposed scenarios.

The file holds no SHA-256 digest. Runtime helpers may write digests into durable run logs;
those logs are outside the tree and are not this generated package.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT / "src", ROOT / "scripts"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import strict_json_migration as migration  # noqa: E402
import strict_json_unwalked_pair_design as design  # noqa: E402
import strict_json_unwalked_pair_run_control as control  # noqa: E402

OUT = ROOT / "data" / "manifests" / "strict_json_unwalked_pair_execution_readiness.json"
DOC = ROOT / "docs" / "STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md"
BEGIN = "<!-- BEGIN GENERATED: strict-json-unwalked-pair-execution-readiness -->"
END = "<!-- END GENERATED: strict-json-unwalked-pair-execution-readiness -->"
DECISION = "DECISIONS.md D175"
DESIGN_REL = "data/manifests/strict_json_unwalked_pair_design.json"
_HEX = re.compile(r"[0-9a-f]{12,}")
SECRET_ENV = control.SECRET_ENV


def render_json(value: Any) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def shell_env_exports(run: str) -> str:
    return " ".join(f"{k}={v}" for k, v in control.FIXED_ENV[run].items())


def interpreter_for(run: str) -> str:
    hosted = control.hosted_interpreters()
    idx = control.RUN_INTERPRETER[run]
    return hosted[idx] if idx < len(hosted) else "<first-hosted-interpreter>"


def secret_unset() -> str:
    return " ".join(f"-u {name}" for name in SECRET_ENV)


def command_setup() -> str:
    return "\n".join(
        [
            "set -euo pipefail",
            'export STRICT_JSON_COMMIT="$(git rev-parse HEAD)"',
            'export STRICT_JSON_LOG_ROOT="$HOME/contabench-durable/strict-json-unwalked-pair/$STRICT_JSON_COMMIT/logs"',
            'export STRICT_JSON_WORK_ROOT="$HOME/contabench-durable/strict-json-unwalked-pair/$STRICT_JSON_COMMIT/work"',
            'mkdir -p "$STRICT_JSON_LOG_ROOT" "$STRICT_JSON_WORK_ROOT"',
            'printf \'commit=%s\\nlog_root=%s\\nwork_root=%s\\n\' "$STRICT_JSON_COMMIT" "$STRICT_JSON_LOG_ROOT" "$STRICT_JSON_WORK_ROOT" | tee "$STRICT_JSON_LOG_ROOT/execution-context.txt"',
        ]
    )


def command_install(run: str) -> str:
    py = interpreter_for(run)
    return "\n".join(
        [
            f"# {run}: install the locked environment under the interpreter of the matrix row",
            f'mkdir -p "$STRICT_JSON_LOG_ROOT/{run}"',
            f'UV_PYTHON={py} uv sync --locked --extra dev 2>&1 | tee "$STRICT_JSON_LOG_ROOT/{run}/uv-sync.console.log"',
            '.venv/bin/python -VV 2>&1 | tee "$STRICT_JSON_LOG_ROOT/'
            + run
            + '/python-version.txt"',
        ]
    )


def command_context_and_preflight(run: str) -> str:
    env = shell_env_exports(run)
    unset = secret_unset()
    return "\n".join(
        [
            f"# {run}: durable machine/interpreter context and preflight (starts no rehearsal)",
            f'mkdir -p "$STRICT_JSON_LOG_ROOT/{run}"',
            f'env {unset} PYTHONPATH=src .venv/bin/python scripts/strict_json_unwalked_pair_run_control.py context --out "$STRICT_JSON_LOG_ROOT/{run}/context.json"',
            f'env {unset} {env} PYTHONPATH=src .venv/bin/python scripts/strict_json_unwalked_pair_run_control.py preflight --run {run} --work-dir "$STRICT_JSON_WORK_ROOT/{run}" --log-dir "$STRICT_JSON_LOG_ROOT/{run}" --out "$STRICT_JSON_LOG_ROOT/{run}/preflight.json" 2>&1 | tee "$STRICT_JSON_LOG_ROOT/{run}/preflight.console.log"',
        ]
    )


def command_dry_run(run: str) -> str:
    env = shell_env_exports(run)
    unset = secret_unset()
    return "\n".join(
        [
            f"# {run}: the harness dry run, after the harness change and before a long run",
            f'env {unset} {env} PYTHONPATH=src .venv/bin/python scripts/strict_json_migration.py dry-run 2>&1 | tee "$STRICT_JSON_LOG_ROOT/{run}/dry-run.console.log"',
        ]
    )


def command_rehearsal(run: str) -> str:
    env = shell_env_exports(run)
    unset = secret_unset()
    return "\n".join(
        [
            f"# {run}: blocked until the harness carries the selected unwalked-pair scenarios",
            "# Do not run this block under `set -e`; the exit code is evidence and is recorded.",
            "set +e",
            f'env {unset} {env} PYTHONPATH=src .venv/bin/python scripts/strict_json_migration.py rehearse --write --work-dir "$STRICT_JSON_WORK_ROOT/{run}" 2>&1 | tee "$STRICT_JSON_LOG_ROOT/{run}/rehearse.console.log"',
            'rc="${PIPESTATUS[0]}"',
            f'printf \'%s\\n\' "$rc" | tee "$STRICT_JSON_LOG_ROOT/{run}/rehearse.exit-code"',
            "set -e",
        ]
    )


def command_archive(run: str) -> str:
    unset = secret_unset()
    return "\n".join(
        [
            f"# {run}: move the four overwritten tree outputs into the durable per-run archive",
            f'env {unset} PYTHONPATH=src .venv/bin/python scripts/strict_json_unwalked_pair_run_control.py archive-run --run {run} --log-root "$STRICT_JSON_LOG_ROOT" 2>&1 | tee "$STRICT_JSON_LOG_ROOT/{run}/archive.console.log"',
        ]
    )


def command_collect() -> str:
    unset = secret_unset()
    return "\n".join(
        [
            "# after R1 to R4: collect the archived runs; this writes an assessment, not a signature",
            f'env {unset} PYTHONPATH=src .venv/bin/python scripts/strict_json_unwalked_pair_run_control.py collect --log-root "$STRICT_JSON_LOG_ROOT" --out "$STRICT_JSON_LOG_ROOT/evidence-assessment.json" 2>&1 | tee "$STRICT_JSON_LOG_ROOT/collect.console.log"',
        ]
    )


def command_restore_compare() -> str:
    unset = secret_unset()
    return "\n".join(
        [
            "# restoration controls, when the harness or operator has produced the two trees to compare",
            'export STRICT_JSON_RESTORED_COPY="<path-to-the-copy-restored-by-the-walk>"',
            'export STRICT_JSON_HISTORY_COPY="<path-to-a-clean-checkout-of-the-pushed-commit>"',
            f'env {unset} PYTHONPATH=src .venv/bin/python scripts/strict_json_unwalked_pair_run_control.py compare-trees --left "$STRICT_JSON_RESTORED_COPY" --right "$STRICT_JSON_HISTORY_COPY" --out "$STRICT_JSON_LOG_ROOT/restored-from-history.compare.json" 2>&1 | tee "$STRICT_JSON_LOG_ROOT/restored-from-history.console.log"',
        ]
    )


def _load(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def pair_rows(design_report: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    present = {name for name, _ in migration.SCENARIOS}
    for p in design_report["pairs"]:
        if p["state"] != "unwalked":
            continue
        prop = p["proposed_scenario"]
        pred = p["predicted"]
        rows.append(
            {
                "pair": p["pair"],
                "policies": dict(p["policies"]),
                "selection": {
                    "state": "undecided",
                    "selected": None,
                    "decided_by": None,
                    "recording_entry": None,
                    "note": "walking a pair is evidence production, not adoption of either policy",
                },
                "scenario": {
                    "name": prop["name"],
                    "policies": dict(prop["policies"]),
                    "present_in_committed_harness": prop["name"] in present,
                    "composes_only_walked_single_walks": prop["composes_only_walked_single_walks"],
                    "walked_neighbours_one_axis_away": list(p["walked_neighbours_one_axis_away"]),
                },
                "predicted_consequences": {
                    "t1_real_rows_whose_stored_reading_moves": pred[
                        "t1_real_rows_whose_stored_reading_moves"
                    ],
                    "t1_real_summary_values_changed": pred["t1_real_summary_values_changed"],
                    "readme_rows_changed": pred["readme_rows_changed"],
                    "pilot_rows_read_differently": pred["pilot_rows_read_differently"],
                    "engine_fingerprint_moves": pred["engine_fingerprint_moves"],
                    "rfb_receipt_fingerprint_moves": pred["rfb_receipt_fingerprint_moves"],
                    "n_files_holding_a_hash_that_moves": pred["n_files_holding_a_hash_that_moves"],
                },
                "evidence_state_today": p["evidence_state"],
                "execution_readiness": "blocked",
            }
        )
    return rows


def command_plan() -> list[dict[str, str]]:
    commands = [
        {
            "id": "setup-durable-roots",
            "phase": "setup",
            "shell": "bash",
            "command": command_setup(),
            "writes": ["$STRICT_JSON_LOG_ROOT/execution-context.txt"],
            "blocked_today": False,
        }
    ]
    for run in control.RUNS:
        for phase, func, blocked in (
            ("install", command_install, False),
            ("context-and-preflight", command_context_and_preflight, False),
            ("dry-run", command_dry_run, True),
            ("rehearsal", command_rehearsal, True),
            ("archive", command_archive, True),
        ):
            commands.append(
                {
                    "id": f"{run}-{phase}",
                    "run": run,
                    "phase": phase,
                    "shell": "bash",
                    "command": func(run),
                    "writes": [f"$STRICT_JSON_LOG_ROOT/{run}/"],
                    "blocked_today": blocked,
                }
            )
    commands.extend(
        [
            {
                "id": "collect-evidence",
                "phase": "assessment",
                "shell": "bash",
                "command": command_collect(),
                "writes": ["$STRICT_JSON_LOG_ROOT/evidence-assessment.json"],
                "blocked_today": True,
            },
            {
                "id": "restoration-byte-comparison",
                "phase": "restoration-control",
                "shell": "bash",
                "command": command_restore_compare(),
                "writes": ["$STRICT_JSON_LOG_ROOT/restored-from-history.compare.json"],
                "blocked_today": True,
            },
        ]
    )
    return commands


def signature_checklist() -> list[dict[str, Any]]:
    items = [
        (
            "pair selection recorded",
            "a dated operator entry says which unwalked pairs the rehearsal is for; this package selects none",
        ),
        (
            "harness migration recorded",
            "the same or a later dated entry says how scripts/strict_json_migration.py gained those scenarios and how run artifacts are kept; the old rehearsal is then stale until replaced",
        ),
        ("preflight green", "R1 to R4 each have context.json and preflight.json with ready true"),
        (
            "dry run green",
            "each run's dry-run console log is durable and the planted defects were noticed",
        ),
        (
            "one rehearsal matrix",
            "R1 to R4 each ran the same selected scenario set once; no rerun is used to make a failure disappear",
        ),
        (
            "durable archive complete",
            "each archive-record.json names the manifest, run record, progress log and document bytes of its run",
        ),
        (
            "evidence assessment read",
            "evidence-assessment.json and the unevaluated conditions are resolved; a pair with any failed condition is evidence_rejected",
        ),
        (
            "consequences reread",
            "the operator reads the pair's rows in strict_json_policy_consequences.json and the unwalked-pair matrix before writing any signature",
        ),
        (
            "template only then entry",
            "make strict-json-signoff-template prints the record and line for the chosen pair; the operator, not this package, writes a dated DECISIONS.md entry and the signing line",
        ),
        (
            "post-signature migration",
            "scripts/strict_json_migration.py apply --decision <entry> walks the real tree only after the signature exists; generated followers, rollback wording and hosted CI recording are handled in that entry",
        ),
    ]
    return [
        {"item": item, "what_must_be_true": what, "checked": False, "checked_by": None}
        for item, what in items
    ]


def build() -> dict[str, Any]:
    design_report = _load(DESIGN_REL)
    rows = pair_rows(design_report)
    missing = sorted(
        r["scenario"]["name"] for r in rows if not r["scenario"]["present_in_committed_harness"]
    )
    signoff = _load(migration.RECORD_REL)
    blockers = [
        {
            "blocker": "operator pair selection is undecided",
            "evidence": "every pair row has selection.state undecided and selection.selected null",
        },
        {
            "blocker": "the committed rehearsal harness lacks the proposed scenarios",
            "evidence": missing,
        },
        {
            "blocker": "the strict-parsing signoff record is unsigned",
            "evidence": signoff.get("status"),
        },
        {
            "blocker": "the second machine and the status of a hosted runner are not settled",
            "evidence": "D169 operator question; no machine is named here",
        },
        {
            "blocker": "the harness keeps no per-run output name and finished copies are removed",
            "evidence": "this package archives outputs externally, but restoration routes through preserved copies remain a harness-change requirement",
        },
        {
            "blocker": "no run of the four-run matrix exists",
            "evidence": "every pair remains not_run in the design manifest",
        },
    ]
    return {
        "schema_version": 1,
        "decision": DECISION,
        "what_this_is": (
            "the executable-readiness package for rehearsing strict-parsing pairs no scenario "
            "walks: exact commands, durable logs, machine/interpreter controls, pair-selection "
            "matrix, predicted consequences and the operator signature checklist. It executes "
            "no rehearsal and decides no pair"
        ),
        "readiness_state": "blocked",
        "ready_to_execute": False,
        "no_model_call": True,
        "no_test_frozen_item": True,
        "no_parser_changed": True,
        "no_bound_file_changed": True,
        "no_signature_written": True,
        "chooses_no_policy": True,
        "selects_no_pair": True,
        "source_protocol": DESIGN_REL,
        "runtime_helper": "scripts/strict_json_unwalked_pair_run_control.py",
        "blockers": blockers,
        "durable_log_layout": {
            "root": "$HOME/contabench-durable/strict-json-unwalked-pair/$STRICT_JSON_COMMIT",
            "work_root": "work/R1..R4 (outside the repository; copies and checkpoints)",
            "log_root": "logs/R1..R4 plus matrix-level comparison and collection files",
            "per_run_files": [
                "context.json",
                "preflight.json",
                "preflight.console.log",
                "dry-run.console.log",
                "rehearse.console.log",
                "rehearse.exit-code",
                "archive.console.log",
                "archive-record.json",
                "tree-artifacts/",
            ],
            "matrix_files": [
                "execution-context.txt",
                "evidence-assessment.json",
                "collect.console.log",
                "restored-from-history.compare.json",
            ],
            "retention_rule": "a log or artifact is never overwritten to make a failed run disappear; archive-run refuses an existing per-run archive",
        },
        "machine_interpreter_controls": [
            {
                "run": r["run"],
                "where": r["where"],
                "interpreter": r["interpreter"],
                "interpreter_version_used_by_commands": interpreter_for(r["run"]),
                "environment": dict(control.FIXED_ENV[r["run"]]),
                "why": r["why"],
                "secret_environment_names_unset": list(SECRET_ENV),
            }
            for r in design.RUNS
        ],
        "commands": command_plan(),
        "pair_selection_matrix": rows,
        "evidence_rules": {
            "not_run": "missing, incomplete or unauthorized execution evidence; the signature gate keeps refusing",
            "evidence_rejected": "any protocol condition fails in any run; the failed logs are durable evidence and the pair remains unsignable",
            "signable_evidence": "every protocol condition holds in R1 to R4 and the unevaluated restoration/staleness controls are supplied; this still is not a policy recommendation",
            "collector_limit": "strict_json_unwalked_pair_run_control.py collect never marks a pair signable from archived harness facts alone; it reports which harness facts are complete and names the conditions still unevaluated, and those must be resolved before a signature",
        },
        "operator_signature_checklist": signature_checklist(),
        "not_done": [
            "no scenario added to the bound harness",
            "no rehearsal, dry run, migration walk or parser edit executed by this package",
            "no second machine or second interpreter used",
            "no pair selected, no policy chosen, no signature written",
            "restoration through history and through a neighbour remain controls to execute, not evidence",
        ],
    }


def _c(value: Any) -> str:
    return f"`{value}`" if value not in (None, "") else "none"


def _yesno(value: bool) -> str:
    return "yes" if value else "no"


def render_block(report: dict[str, Any]) -> str:
    lines: list[str] = [BEGIN, ""]
    add = lines.append
    add(
        "Generated by `scripts/strict_json_unwalked_pair_execution_readiness.py` from "
        f"`{OUT.relative_to(ROOT)}`. Nothing here is a selection, a rehearsal, a policy choice or a signature."
    )
    add("")
    add("### 1. Readiness")
    add("")
    add(
        f"State: `{report['readiness_state']}`. Ready to execute: {_yesno(report['ready_to_execute'])}."
    )
    add("")
    add("| Blocker | Evidence |")
    add("|---|---|")
    for b in report["blockers"]:
        ev = b["evidence"]
        if isinstance(ev, list):
            ev = ", ".join(f"`{x}`" for x in ev) if ev else "none"
        add(f"| {b['blocker']} | {ev} |")
    add("")
    add("### 2. Durable log layout")
    add("")
    layout = report["durable_log_layout"]
    add(f"Root: `{layout['root']}`. Work: `{layout['work_root']}`. Logs: `{layout['log_root']}`.")
    add("")
    add("Per run: " + ", ".join(f"`{x}`" for x in layout["per_run_files"]) + ".")
    add("")
    add("Matrix level: " + ", ".join(f"`{x}`" for x in layout["matrix_files"]) + ".")
    add("")
    add(f"Retention rule: {layout['retention_rule']}.")
    add("")
    add("### 3. Machine, interpreter and environment controls")
    add("")
    add("| Run | Interpreter in commands | Environment | Secret names unset |")
    add("|---|---|---|---|")
    for row in report["machine_interpreter_controls"]:
        env = ", ".join(f"{k}={v}" for k, v in row["environment"].items())
        secrets = ", ".join(f"`{x}`" for x in row["secret_environment_names_unset"])
        add(
            f"| {row['run']} | `{row['interpreter_version_used_by_commands']}` | `{env}` | {secrets} |"
        )
    add("")
    add("### 4. Exact command blocks")
    add("")
    add(
        "Run them under `bash`. Blocks marked blocked are readiness commands for a later harness state, not permission to execute today."
    )
    for cmd in report["commands"]:
        add("")
        suffix = " (blocked today)" if cmd["blocked_today"] else ""
        add(f"#### `{cmd['id']}`{suffix}")
        add("")
        add("```bash")
        add(cmd["command"])
        add("```")
    add("")
    add("### 5. Pair-selection matrix")
    add("")
    add(
        "| Pair | Selected | Scenario | In harness | Composes walked singles | T1-Real rows predicted to move | README rows | Evidence today |"
    )
    add("|---|---|---|---|---|---|---|---|")
    for row in report["pair_selection_matrix"]:
        pred = row["predicted_consequences"]
        add(
            f"| `{row['pair']}` | {_c(row['selection']['selected'])} | `{row['scenario']['name']}` | "
            f"{_yesno(row['scenario']['present_in_committed_harness'])} | "
            f"{_yesno(row['scenario']['composes_only_walked_single_walks'])} | "
            f"{pred['t1_real_rows_whose_stored_reading_moves']} | {pred['readme_rows_changed']} | "
            f"`{row['evidence_state_today']}` |"
        )
    add("")
    add("### 6. Evidence outcomes")
    add("")
    for name, what in report["evidence_rules"].items():
        add(f"- `{name}`: {what}")
    add("")
    add("### 7. Operator signature checklist (nothing checked)")
    add("")
    for item in report["operator_signature_checklist"]:
        add(f"- [ ] **{item['item']}** — {item['what_must_be_true']}")
    add("")
    add("### 8. Not done")
    add("")
    for item in report["not_done"]:
        add(f"- {item}")
    add("")
    add(END)
    return "\n".join(lines)


def doc_with_block(doc_text: str, block: str) -> str:
    start, end = doc_text.index(BEGIN), doc_text.index(END) + len(END)
    return doc_text[:start] + block + doc_text[end:]


def holds_a_digest(text: str) -> bool:
    return any(len(m) not in (40,) for m in _HEX.findall(text))


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = build()
    text = render_json(report)
    doc = doc_with_block(DOC.read_text(encoding="utf-8"), render_block(report))
    if args.write:
        OUT.write_text(text, encoding="utf-8")
        DOC.write_text(doc, encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)} and the block of {DOC.relative_to(ROOT)}")
        return 0
    stale = [
        p.relative_to(ROOT).as_posix()
        for p, want in ((OUT, text), (DOC, doc))
        if not p.exists() or p.read_text(encoding="utf-8") != want
    ]
    if stale:
        print("stale; run `make strict-json-unwalked-pair-readiness`: " + ", ".join(stale))
        return 1
    print(
        "strict-parsing unwalked-pair execution readiness is what the tree produces; blocked, nothing selected"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
