"""Evidence provenance: which committed records are a stand-in, a planting, a scripted control
or a single run, and what each may not be read as (DECISIONS.md D153).

Reads committed files only, except `repeat-review-kind`, which starts the planting run of
`scripts/review_kind_plantings.py` once more. Calls no model, fetches nothing, builds no
`test_frozen` item, and changes none of the records it labels.

    build [--write]          compare (or rewrite) data/manifests/evidence_provenance.json and the
                             generated block of docs/EVIDENCE_PROVENANCE.md; exit 1 on a
                             difference or on a problem
    status                   one line per record: its class and whether it is production evidence
    require-production PATH  exit 0 only if PATH is labelled production evidence; exit 2 if it
                             is labelled and is not; exit 3 if this file does not label it
    require CLAIM            exit 0 only if the claim holds on the committed files; exit 2 if it
                             does not; exit 3 if the claim is not one this file states
    repeat-review-kind       run the reviewer-kind plantings again in a temporary copy and write
                             data/manifests/review_kind_plantings_repeat.json: whether every row
                             is the committed record's (minutes; one pytest process at a time)

A label is not typed and believed: each record names the facts in the labelled file that make
it what the label says, and `build` fails when one of them no longer holds. Nothing here is a
result about a model or about the gold, and no label promotes a record: no record this file
labels is production evidence, and the only way one becomes that is the command named beside
it, run on the tree.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT_REL = "data/manifests/evidence_provenance.json"
DOC_REL = "docs/EVIDENCE_PROVENANCE.md"
REPEAT_REL = "data/manifests/review_kind_plantings_repeat.json"
BEGIN, END = "<!-- evidence-provenance:begin -->", "<!-- evidence-provenance:end -->"

EXERCISE_REL = "data/manifests/regeneration_only_exercise.json"
REPORT_REL = "data/manifests/statute_mutants_report.json"
RECHECK_REL = "data/manifests/statute_mutants_regeneration_only.json"
PLANTINGS_REL = "data/manifests/review_kind_plantings.json"
GAPS_REL = "data/manifests/review_evidence_gaps.json"
REVIEW_GLOB = "data/review/*.json"
PLANALTO = {
    "corpus": ("data/manifests/planalto_source_hashes.json", "data/statutes/raw/"),
    "tipi": ("data/manifests/planalto_tipi_source_hashes.json", "data/tipi/raw/"),
}
PLANALTO_RECEIPTS = {
    "corpus": "data/manifests/planalto_live_recheck.json",
    "tipi": "data/manifests/planalto_tipi_live_recheck.json",
}
PLANALTO_LOG_REL = "data/manifests/planalto_live_log.json"
PLANALTO_ARCHIVE_REL = "data/manifests/planalto_archive.json"
SOURCE_LIVE_REL = "data/manifests/source_archive_live_recheck.json"
SOURCE_LOG_REL = "data/manifests/source_archive_live_log.json"
CONTROLS_REL = "data/manifests/closure_controls.json"
MATRIX_REL = "data/manifests/closure_matrix.json"
SPEC_REL = "data/closure/closure_spec.json"
PAPER_FILES = ("data/paper/paper_values.json", "data/paper/paper_roadmap.json")
NAMED_INCOMPLETE_REL = "data/manifests/named_defects_98fff1a_wave9_incomplete.journal.jsonl"
NAMED_RESUMED_JOURNAL_REL = "data/manifests/named_defects_98fff1a_wave10_resumed_run.journal.jsonl"
NAMED_RESUMED_REPORT_REL = "data/manifests/named_defects_98fff1a_wave10_resumed_run.json"
NAMED_RESUMED_RECORD_REL = "data/manifests/named_defects_98fff1a_wave10_resumed_run.record.json"
NAMED_W15_BASELINE_JOURNAL_REL = (
    "data/manifests/named_defects_8bf0f56_wave15_baseline_exit1.journal.jsonl"
)
NAMED_W15_BASELINE_LOG_REL = "data/manifests/named_defects_8bf0f56_wave15_baseline_exit1.log"
NAMED_RUN_RECORD_REL = "data/manifests/named_defects_run.json"
REVIEWER_INTAKE_REL = "data/manifests/reviewer_answer_intake.json"
REVIEWER_LEDGER_REL = "data/legal_archive/answer_ledger.json"
EVIDENCE_COMPLETION_REL = "data/manifests/evidence_completion_matrix.json"
LEAK_EVIDENCE_REL = "data/manifests/leak_probe.json"
LEAK_ACCESS_REL = "data/manifests/leak_probe_access.json"
GB_RENEWAL_REL = "data/manifests/gb_renewal_design.json"
LEAK_REHEARSAL_REL = "data/manifests/leak_probe_rehearsal.json"
FROZEN_GUARD_REL = "data/manifests/frozen_guard_controls.json"
REPRO_BOUNDARY_REL = "data/manifests/reproducibility_boundary.json"
OPERATOR_EVIDENCE_EXECUTION_REL = "data/manifests/operator_evidence_execution_matrix.json"
OPERATOR_EVIDENCE_ENDGAME_REL = "data/manifests/operator_evidence_endgame.json"
OPERATOR_EVIDENCE_REVERSAL_ATLAS_REL = "data/manifests/operator_evidence_reversal_atlas.json"
VALIDATION_RECEIPT_PORTABILITY_REL = "data/manifests/validation_receipt_portability.json"
OWNER_OPERATOR_PREREQUISITES_REL = "data/manifests/owner_operator_prerequisites.json"

CLASSES = {
    "stand_in_exercise": (
        "a real command started on an input no run produced, in copies of the tree; it shows "
        "how the command behaves and nothing about the committed input"
    ),
    "planting_record": (
        "defects planted one at a time in a copy of the tree and the tests that failed; "
        "evidence about tests, none about the gold or about a reviewer"
    ),
    "scripted_control": (
        "a reader or gate run in memory on text or files written for the control; it shows "
        "what the code refuses or admits and nothing that a person wrote, signed or answered"
    ),
    "offline_check": (
        "a comparison of committed files with each other; what it would compare with a file "
        "that git ignores is not compared in a clean checkout"
    ),
    "live_recheck": (
        "public sources fetched on one machine and compared with recorded hashes; a record of "
        "the moments in its log and of no other"
    ),
    "incomplete_run_journal": (
        "durable rows written before a run ended or was lost; evidence about which copies "
        "started or returned, never a completed matrix, report, verdict or adoption"
    ),
    "completed_run_journal": (
        "durable rows of a run that ended, joined across the processes of one journal; "
        "evidence about which copies ran or were reused and what each returned, of the clone "
        "head named in its headers only, never this tree's matrix, report, verdict, count "
        "or adoption"
    ),
    "baseline_failure_run_journal": (
        "the durable baseline row and end record of a named-defect run that stopped before "
        "any neutral or defect copy; evidence about the unmodified copy of the clone head "
        "named in its header only, never a matrix, report, verdict, count, adoption or "
        "current-tree failure"
    ),
    "adopted_unreproduced_measurement_claim": (
        "a measurement file carried forward from before the access protocol, bound to an "
        "engine and inputs that are not this tree's and never reproduced since; it preserves "
        "what was claimed, never a current authorized measurement"
    ),
    "withdrawn_unreproduced_measurement_report": (
        "a completed measurement report kept byte for byte after a dated entry withdrew it "
        "because part of it was not reproduced; it preserves what the run wrote and the "
        "reading it gave, never the tree's report, an adoption, or a finding about a row"
    ),
}
PRODUCTION_MEANS = (
    "an observation the named command made on the tracked tree and its committed input, with "
    "nothing planted and nothing standing in for an input"
)
# A gate of the closure matrix whose probe reads a labelled file is refused unless it is here:
# a stand-in must not close a gate that asks for the thing it stands in for.
GATES_ALLOWED = {
    PLANTINGS_REL: {
        "verifier-reviewer-rule-behaviour-tests": (
            "the gate asks which tests fail on the plantings, which is what the record holds; "
            "it asks nothing about a review"
        )
    },
    FROZEN_GUARD_REL: {
        "verifier-auth-context-residuals": (
            "the gate asks whether the scripted authorization and guard controls hold, which "
            "is exactly what the record holds; it asks nothing about test_frozen itself"
        )
    },
}
# A paper scaffold may name a non-production artifact only where the text explicitly uses it
# as a negative status citation. The scan holds the exact stigma phrases; any other naming is
# still refused.
PAPER_ALLOWED_STATUS_CITATIONS = {
    ("data/paper/paper_values.json", LEAK_EVIDENCE_REL): (
        '"data/manifests/leak_probe.json": "overlap evidence, stale"',
    ),
    ("data/paper/paper_roadmap.json", LEAK_EVIDENCE_REL): (
        '"artifact": "data/manifests/leak_probe.json"',
        "The engine of this tree: the measurement is older than it",
    ),
}

MARKERS = (
    "stand-in",
    "scratch",
    "dry-run",
    "dry run",
    "rehears",
    "scripted",
    "in memory",
    "planted",
    "synthetic",
    "simulat",
    "one run",
)
SWEEP_GLOB = "data/manifests/*.json"


def _json(root: Path, rel: str) -> Any:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render(obj: Any) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False) + "\n"


def _plantings_module(root: Path):
    spec = importlib.util.spec_from_file_location(
        "review_kind_plantings_for_provenance", root / "scripts/review_kind_plantings.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- the records --------------------------------------------------------------------------


def regeneration_only(root: Path) -> dict[str, Any]:
    exercise = _json(root, EXERCISE_REL)
    report = _json(root, REPORT_REL)
    listed = report.get("killed_only_by_regeneration_gate")
    recheck = (root / RECHECK_REL).exists()
    facts = {
        "the_record_says_its_report_is_a_stand_in": isinstance(exercise.get("stand_in"), str),
        "scenarios": exercise.get("n_scenarios"),
        "scenarios_held": exercise.get("n_held"),
        "scenarios_not_held": exercise.get("not_held"),
        "limit_the_record_states": exercise.get("limit_observed"),
        "run_on_commit": (exercise.get("run_on") or {}).get("commit"),
        "mutants_the_committed_report_lists_as_killed_only_by_a_regeneration_gate": listed,
        "the_committed_report_carries_a_stand_in_key": "stand_in" in report,
        "the_tree_holds_a_recheck_file": recheck,
    }
    problems = []
    if not facts["the_record_says_its_report_is_a_stand_in"]:
        problems.append(f"{EXERCISE_REL} no longer says its report is a stand-in")
    if "stand_in" in report:
        problems.append(
            f"{REPORT_REL} carries the key stand_in: it is the report of a scratch copy and no "
            "run produced its list"
        )
    if not isinstance(listed, list):
        problems.append(f"{REPORT_REL} holds no list killed_only_by_regeneration_gate")
    if recheck and not listed:
        problems.append(
            f"{RECHECK_REL} is in the tree and the committed report lists no mutant: the mode "
            "plants nothing on this tree, so the file is not of it"
        )
    if recheck and listed:
        rows = _json(root, RECHECK_REL)
        ids = sorted(r.get("id") for r in rows.get("rows", []) if isinstance(r, dict))
        if ids != sorted(listed):
            problems.append(f"{RECHECK_REL} does not name the mutants the committed report lists")
    return {
        "class": "stand_in_exercise",
        "labelled_files": [EXERCISE_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": RECHECK_REL,
            "command": "make statute-mutants-regeneration-only",
            "in_the_tree": recheck,
            "can_exist_when": (
                "a full run's report lists a mutant under killed_only_by_regeneration_gate"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "a recheck of the committed mutation report",
            "which mutant is killed only by a regeneration gate today",
            "that a mutant of the committed report is killed by a test that states a rule",
        ],
        "problems": problems,
    }


def review_kind(root: Path) -> dict[str, Any]:
    record = _json(root, PLANTINGS_REL)
    module = _plantings_module(root)
    planted = sorted({row["file"] for row in record.get("plantings", [])})
    bound = sorted(record.get("test_file_sha256", {}))
    responses = sorted(p.name for p in root.glob(REVIEW_GLOB))
    facts: dict[str, Any] = {
        "plantings": record.get("n_plantings"),
        "files_a_planting_changes": planted,
        "files_the_record_binds_by_hash": bound,
        "a_planted_file_is_bound_by_hash": bool(set(planted) & set(bound)),
        "the_record_names_a_commit": "run_on" in record,
        "the_record_names_an_interpreter": "python" in record,
        "the_record_is_of_these_plantings_and_test_files": not module.stale_reasons(record, root),
        "reviewer_response_files_in_the_tree": len(responses),
    }
    problems = []
    if "no reviewer has answered" not in record.get("what_this_is", ""):
        problems.append(f"{PLANTINGS_REL} no longer says that no reviewer has answered")
    repeat_path = root / REPEAT_REL
    labelled = [PLANTINGS_REL]
    if repeat_path.exists():
        repeat = _json(root, REPEAT_REL)
        labelled.append(REPEAT_REL)
        source_now = {rel: _sha(root / rel) for rel in sorted(repeat["source_file_sha256"])}
        tests_now = module.test_file_sha256(root)
        facts["repeat"] = {
            "run_on_commit": repeat["run_on"]["commit"],
            "python": repeat["python"],
            "every_row_is_the_committed_record's": repeat["every_row_is_the_committed_record's"],
            "rows_that_differ": repeat["rows_that_differ"],
            "the_repeat_is_of_the_committed_record": (
                repeat["committed_record_sha256"] == _sha(root / PLANTINGS_REL)
            ),
            "the_planted_files_are_as_the_repeat_ran_them": (
                source_now == repeat["source_file_sha256"]
            ),
            "the_test_files_are_as_the_repeat_ran_them": tests_now == repeat["test_file_sha256"],
        }
        if facts["repeat"]["the_repeat_is_of_the_committed_record"] and (
            repeat["every_row_is_the_committed_record's"] is not True
        ):
            problems.append(
                f"{REPEAT_REL}: a second run of the plantings did not give the committed rows"
            )
    else:
        facts["repeat"] = None
    return {
        "class": "planting_record",
        "labelled_files": labelled,
        "production_evidence": False,
        "production_counterpart": {
            "path": REVIEW_GLOB,
            "command": "make review-import, on response files two outside reviewers wrote",
            "in_the_tree": bool(responses),
            "can_exist_when": "two reviewers have answered (ISSUES.md issue 1)",
        },
        "facts": facts,
        "not_evidence_of": [
            "a professional review, or anything about the gold",
            "that a response file was written by the person it names",
            "that a defect not on the list of plantings is caught",
        ],
        "problems": problems,
    }


def review_gate_controls(root: Path) -> dict[str, Any]:
    gaps = _json(root, GAPS_REL)
    passing = [
        case["case"]
        for case in gaps.get("hostile_cases", [])
        if isinstance(case.get("observed"), dict) and case["observed"].get("gate_passed") is True
    ]
    status = gaps.get("review_status", {})
    facts = {
        "evidence_status_of_the_record": gaps.get("evidence_status"),
        "review_stage": status.get("stage"),
        "responses": len(status.get("responses", [])),
        "scripted_cases": len(gaps.get("hostile_cases", [])),
        "scripted_cases_in_which_the_gate_passed": passing,
    }
    problems = []
    if gaps.get("evidence_status") != "no_review_scripted_cases_only":
        problems.append(f"{GAPS_REL}: evidence_status is no longer no_review_scripted_cases_only")
    return {
        "class": "scripted_control",
        "labelled_files": [GAPS_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": REVIEW_GLOB,
            "command": "make review-import, then make review-score",
            "in_the_tree": bool(sorted(root.glob(REVIEW_GLOB))),
            "can_exist_when": "two reviewers have answered (ISSUES.md issue 1)",
        },
        "facts": facts,
        "not_evidence_of": [
            "a review: every case is a file written for the control, with the gold copied in",
            "that a gate that passes had a blind answer behind it (DECISIONS.md D125)",
        ],
        "problems": problems,
    }


def _dates(rows: list[dict], key: str) -> list[str]:
    return sorted({str(row[key])[:10] for row in rows})


def planalto_offline(root: Path) -> dict[str, Any]:
    ignore = (root / ".gitignore").read_text(encoding="utf-8").splitlines()
    log = _json(root, PLANALTO_LOG_REL)
    archive = _json(root, PLANALTO_ARCHIVE_REL)
    sets = {}
    problems = []
    for name, (manifest_rel, raw_rel) in PLANALTO.items():
        manifest = _json(root, manifest_rel)
        runs = [r for r in log["runs"] if r["set"] == name]
        complete = [r for r in runs if r["complete"]]
        receipt = _json(root, PLANALTO_RECEIPTS[name])
        sets[name] = {
            "manifest": manifest_rel,
            "pages": len(manifest["sources"]),
            "raw_cache": raw_rel,
            "raw_cache_is_ignored_by_git": raw_rel in ignore,
            "cached_pages_a_clean_checkout_compares": 0 if raw_rel in ignore else None,
            "live_runs_logged": len(runs),
            "live_runs_complete": len(complete),
            "days_with_a_complete_live_run": _dates(complete, "started_utc"),
            "pages_whose_text_in_force_differed_in_a_complete_run": sum(
                r["sources_with_a_completed_fetch_that_differs_in_text_in_force"] for r in complete
            ),
            "receipt": PLANALTO_RECEIPTS[name],
            "receipt_is_of_the_day": receipt.get("checked_on"),
        }
        if raw_rel not in ignore:
            problems.append(
                f"{raw_rel} is no longer ignored by git: say what a clean checkout compares"
            )
    return {
        "class": "offline_check",
        "labelled_files": [PLANALTO_LOG_REL, *PLANALTO_RECEIPTS.values()],
        "labelled_commands": ["make planalto-hash-check"],
        "production_evidence": False,
        "production_counterpart": {
            "path": None,
            "command": (
                "make planalto-hash-check-cached (refuses unless every page is on disk), or "
                "make planalto-hashes-live and make planalto-tipi-hashes-live (network)"
            ),
            "in_the_tree": False,
            "can_exist_when": (
                "the raw pages are fetched again; a raw fetch is never committed (D097)"
            ),
        },
        "facts": {
            "sets": sets,
            "pages_in_the_committed_archive": len(archive.get("pages", archive.get("sources", {}))),
            "what_the_offline_target_compares_in_a_clean_checkout": (
                "the two manifests with corpus.json and tipi_rates.json, and the archived "
                "pages with the manifests; no fetched page"
            ),
        },
        "not_evidence_of": [
            "that a page as the site serves it today has the committed text",
            "a comparison with a raw fetch, in a checkout that holds no raw cache",
        ],
        "problems": problems,
    }


def source_archive_live(root: Path) -> dict[str, Any]:
    receipt = _json(root, SOURCE_LIVE_REL)
    log = _json(root, SOURCE_LOG_REL)
    runs = log["runs"]
    complete = [r for r in runs if r["complete"]]
    problems = []
    if not complete or complete[-1]["checked_at_utc"] != receipt["checked_at_utc"]:
        problems.append(f"{SOURCE_LIVE_REL} is not the last complete run of {SOURCE_LOG_REL}")
    if "One run on one machine" not in receipt.get("what", ""):
        problems.append(f"{SOURCE_LIVE_REL} no longer says it is one run on one machine")
    return {
        "class": "live_recheck",
        "labelled_files": [SOURCE_LIVE_REL, SOURCE_LOG_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": None,
            "command": "make source-archive-live, on another machine or another day (network)",
            "in_the_tree": False,
            "can_exist_when": (
                "a run is made by someone else, or the log records where a run was made; "
                "no row of the log names a machine"
            ),
        },
        "facts": {
            "runs_logged": len(runs),
            "runs_complete": len(complete),
            "moments_of_the_complete_runs": [r["checked_at_utc"] for r in complete],
            "days_with_a_complete_run": _dates(complete, "checked_at_utc"),
            "sources_per_complete_run": sorted({r["n_sources"] for r in complete}),
            "sources_differing_in_a_complete_run": [
                r["n_differing_from_recorded"] for r in complete
            ],
            "a_row_names_the_machine": any("machine" in r or "host" in r for r in runs),
            "the_receipt_is_the_last_complete_run": not problems,
        },
        "not_evidence_of": [
            "that a source equals its recorded hash at any moment not in the log",
            "an independent repetition: every run is by this project and names no machine",
            "that the text extracted from a PDF or Word file is the file's text; the live "
            "comparison is of the fetched bytes",
        ],
        "problems": problems,
    }


def closure_controls(root: Path) -> dict[str, Any]:
    controls = _json(root, CONTROLS_REL)
    matrix = _json(root, MATRIX_REL)
    states: dict[str, int] = {}
    for gate in matrix["gates"]:
        states[gate["state"]] = states.get(gate["state"], 0) + 1
    standing = matrix.get("signatures", {}).get("standing", {})
    problems = []
    if "scripted" not in controls.get("what", "") or "in memory" not in controls.get("what", ""):
        problems.append(f"{CONTROLS_REL} no longer says its inputs are scripted and in memory")
    return {
        "class": "scripted_control",
        "labelled_files": [CONTROLS_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": "DECISIONS.md",
            "command": "make closure-status, after the operator writes a signing line",
            "in_the_tree": bool(standing),
            "can_exist_when": "the operator signs a gate in a dated entry; nothing here writes one",
        },
        "facts": {
            "controls": controls.get("n_controls"),
            "controls_held": controls.get("n_held"),
            "what_the_record_says_it_does_not_show": controls.get("does_not_show"),
            "standing_signatures_in_the_committed_matrix": len(standing),
            "gates_of_the_committed_matrix_by_state": dict(sorted(states.items())),
        },
        "not_evidence_of": [
            "that a gate is signed, closed or waived: a control that expects signed reads a "
            "line written for the control",
            "that a real signing line would be read as the operator meant it",
        ],
        "problems": problems,
    }


def _named_journal_module(root: Path):
    spec = importlib.util.spec_from_file_location(
        "named_defects_logged_run_for_provenance", root / "scripts/named_defects_logged_run.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def named_defect_incomplete_journal(root: Path) -> dict[str, Any]:
    """Label the raw wave-9 journal without completing, resuming or believing it."""
    path = root / NAMED_INCOMPLETE_REL
    lines = path.read_text(encoding="utf-8").splitlines()
    entries = []
    malformed = []
    for number, line in enumerate(lines, 1):
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            malformed.append(number)
    module = _named_journal_module(root)
    headers = [row for row in entries if row.get("event") == "header"]
    ids = headers[-1].get("copies_of_a_full_run", []) if headers else []
    well_formed_ids = isinstance(ids, list) and all(isinstance(x, str) for x in ids)
    state = (
        module.journal_state(entries, ids)
        if well_formed_ids
        else {
            "copies_of_a_full_run": 0,
            "copies_with_a_row": [],
            "copies_started_without_a_row": [],
            "copies_not_started": [],
            "headers": len(headers),
            "reused_rows": [],
            "end": None,
        }
    )
    rows = module.rows_of(entries)
    header_identity = {
        key: sorted({str(row.get(key)) for row in headers})
        for key in ("script_sha256", "clone_head", "python", "launcher_sha256")
    }
    copy_lists = {json.dumps(row.get("copies_of_a_full_run"), sort_keys=True) for row in headers}
    last = entries[-1] if entries else {}
    adoption = (root / NAMED_RUN_RECORD_REL).exists()
    problems = []
    if malformed:
        problems.append(f"{NAMED_INCOMPLETE_REL}: lines not whole JSON objects: {malformed}")
    if not headers:
        problems.append(f"{NAMED_INCOMPLETE_REL}: no header row")
    if not well_formed_ids or not ids:
        problems.append(f"{NAMED_INCOMPLETE_REL}: the last header names no copy list")
    if len(copy_lists) != 1:
        problems.append(f"{NAMED_INCOMPLETE_REL}: its headers do not name one copy list")
    for key, values in header_identity.items():
        if len(values) != 1:
            problems.append(f"{NAMED_INCOMPLETE_REL}: more than one {key} in its headers")
    unknown = sorted(set(rows) - set(ids))
    if unknown:
        problems.append(
            f"{NAMED_INCOMPLETE_REL}: rows of copies the full run does not make: {unknown}"
        )
    if not rows:
        problems.append(f"{NAMED_INCOMPLETE_REL}: no copy row is durable")
    if state["end"] is not None:
        problems.append(
            f"{NAMED_INCOMPLETE_REL}: it has an end row, so the incomplete-journal label is stale"
        )
    facts = {
        "sha256": _sha(path),
        "bytes": path.stat().st_size,
        "lines": len(lines),
        "whole_json_rows": len(entries),
        "malformed_lines": malformed,
        "headers": state["headers"],
        "resume_headers": sum(bool(row.get("resume")) for row in headers),
        "header_identity": header_identity,
        "workers": sorted({row.get("workers") for row in headers}),
        "pids_in_the_headers": sorted({row.get("pid") for row in headers}),
        "process_liveness": "not read; this label reads committed bytes only",
        "copies_of_a_full_run": state["copies_of_a_full_run"],
        "copies_with_a_row": state["copies_with_a_row"],
        "n_copies_with_a_row": len(state["copies_with_a_row"]),
        "copies_started_without_a_row": state["copies_started_without_a_row"],
        "copies_not_started": state["copies_not_started"],
        "reused_rows": state["reused_rows"],
        "end_event": state["end"],
        "first_event_at": entries[0].get("at") if entries else None,
        "last_event_at": last.get("at"),
        "last_event": {k: last.get(k) for k in ("event", "id", "rc")},
        "unmodified_copy_has_a_row": "unmodified" in rows,
        "run_adoption_record_in_the_tree": adoption,
    }
    return {
        "class": "incomplete_run_journal",
        "labelled_files": [NAMED_INCOMPLETE_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": NAMED_RUN_RECORD_REL,
            "command": (
                "finish or safely resume the journaled full run under "
                "docs/NAMED_DEFECTS_RERUN.md, then record, compare and adopt it only through "
                "make named-defects-record/harvest/adopt as applicable"
            ),
            "in_the_tree": adoption,
            "can_exist_when": (
                "a full run has ended and its rows, script, commit, exit code and gate lists "
                "have passed the record or harvest controls"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "a completed named-defect matrix or neutral-control matrix",
            "a named-defect report, verdict, count or adoption",
            "the tree this label is committed with; the journal's rows are of the clone head "
            "named in its headers",
            "an exit code, or whether a process is still alive",
            "why a copy started without returning a row",
        ],
        "problems": problems,
    }


def reviewer_answer_intake(root: Path) -> dict[str, Any]:
    """Label the empty professional-answer intake without treating its controls as an answer."""
    intake = _json(root, REVIEWER_INTAKE_REL)
    ledger = _json(root, REVIEWER_LEDGER_REL)
    ledger_records = ledger.get("records")
    n_ledger_records = len(ledger_records) if isinstance(ledger_records, list) else None
    index = intake.get("index", {})
    crosscheck = intake.get("document_crosscheck", {})
    documents = crosscheck.get("documents", {})
    controls = intake.get("controls", {})
    consequences = intake.get("consequences", {})
    facts = {
        "sha256": _sha(root / REVIEWER_INTAKE_REL),
        "the_artifact_says_no_answer_is_in_the_tree": intake.get("an_answer_is_in_the_tree")
        is False,
        "the_artifact_says_no_professional_was_asked": intake.get("asks_no_professional") is True,
        "the_artifact_says_it_fetches_nothing": intake.get("fetches_nothing") is True,
        "the_artifact_says_it_calls_no_model": intake.get("calls_no_model") is True,
        "the_artifact_says_it_edits_no_source_file": intake.get("edits_no_source_file") is True,
        "the_artifact_says_it_is_not_part_of_the_blind_review_pack": intake.get(
            "part_of_the_blind_review_pack"
        )
        is False,
        "answer_ledger_records": n_ledger_records,
        "the_answer_ledger_says_it_is_empty": "Empty:" in ledger.get("what", ""),
        "questions": index.get("n_questions"),
        "questions_of_merit": index.get("n_merit"),
        "source_questions": index.get("n_source"),
        "outra_is_offered_on_every_question": index.get("outra_is_offered_on_every_question")
        is True,
        "every_question_printed_exactly_once": bool(documents)
        and all(
            row.get("every_question_printed_exactly_once") is True for row in documents.values()
        ),
        "document_crosscheck_problems": crosscheck.get("problems"),
        "ledger_problems": intake.get("ledger_problems"),
        "answers_in_the_consequence_engine": consequences.get("n_answers"),
        "controls": controls.get("n_controls"),
        "controls_held": controls.get("expectations_held"),
        "every_control_answer_is_planted_and_synthetic": controls.get(
            "every_answer_is_planted_and_synthetic"
        )
        is True,
    }
    problems = []
    if not facts["the_artifact_says_no_answer_is_in_the_tree"]:
        problems.append(f"{REVIEWER_INTAKE_REL} no longer says that no answer is in the tree")
    if not facts["the_artifact_says_no_professional_was_asked"]:
        problems.append(f"{REVIEWER_INTAKE_REL} no longer says that no professional was asked")
    if not facts["the_artifact_says_it_fetches_nothing"]:
        problems.append(f"{REVIEWER_INTAKE_REL} no longer says it fetches nothing")
    if not facts["the_artifact_says_it_calls_no_model"]:
        problems.append(f"{REVIEWER_INTAKE_REL} no longer says it calls no model")
    if not facts["the_artifact_says_it_edits_no_source_file"]:
        problems.append(f"{REVIEWER_INTAKE_REL} no longer says it edits no source file")
    if not facts["the_artifact_says_it_is_not_part_of_the_blind_review_pack"]:
        problems.append(f"{REVIEWER_INTAKE_REL} no longer says it is outside the blind review pack")
    if n_ledger_records != 0 or not facts["the_answer_ledger_says_it_is_empty"]:
        problems.append(
            f"{REVIEWER_LEDGER_REL} is not the empty ledger this scripted-control label reads; "
            "the label is stale"
        )
    if not facts["outra_is_offered_on_every_question"]:
        problems.append(f"{REVIEWER_INTAKE_REL} no longer says outra is offered everywhere")
    if not facts["every_question_printed_exactly_once"] or crosscheck.get("problems"):
        problems.append(f"{REVIEWER_INTAKE_REL}: the document cross-check no longer holds")
    if intake.get("ledger_problems"):
        problems.append(f"{REVIEWER_INTAKE_REL}: the answer ledger has validation problems")
    if consequences.get("n_answers") != 0:
        problems.append(f"{REVIEWER_INTAKE_REL}: the consequence engine reads an answer")
    if (
        not facts["every_control_answer_is_planted_and_synthetic"]
        or controls.get("n_controls") != controls.get("expectations_held")
        or not controls.get("n_controls")
    ):
        problems.append(
            f"{REVIEWER_INTAKE_REL}: a control is missing, unheld or no longer planted and synthetic"
        )
    return {
        "class": "scripted_control",
        "labelled_files": [REVIEWER_INTAKE_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": REVIEWER_LEDGER_REL,
            "command": (
                "make reviewer-answer-intake after the operator transcribes the professional's "
                "filled answer sheet into data/legal_archive/answer_ledger.json under a dated "
                "owner decision"
            ),
            "in_the_tree": bool(n_ledger_records),
            "can_exist_when": (
                "the professional has answered and the intake is recorded in a dated decision "
                "entry; even then it is evidence for the owner's decision, never the decision "
                "itself"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "that a tax professional was asked or answered: none was, and the ledger is empty",
            "the legal correctness of any L2, L3 or L4 policy, source-acquisition obligation "
            "or engine/gold choice",
            "a blind professional review of benchmark items or a response under data/review",
            "that the engineer's consequence mapping is the owner's decision or the law",
            "that a future answer came from the person its provenance names",
        ],
        "problems": problems,
    }


def named_defect_resumed_journal(root: Path) -> dict[str, Any]:
    """Label the byte-archived journal of the resumed run of `98fff1a` (D214)."""
    path = root / NAMED_RESUMED_JOURNAL_REL
    lines = path.read_text(encoding="utf-8").splitlines()
    entries = []
    malformed = []
    for number, line in enumerate(lines, 1):
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            malformed.append(number)
    module = _named_journal_module(root)
    headers = [row for row in entries if row.get("event") == "header"]
    ids = headers[-1].get("copies_of_a_full_run", []) if headers else []
    well_formed_ids = isinstance(ids, list) and all(isinstance(x, str) for x in ids)
    state = (
        module.journal_state(entries, ids)
        if well_formed_ids
        else {
            "copies_of_a_full_run": 0,
            "copies_with_a_row": [],
            "copies_started_without_a_row": [],
            "copies_not_started": [],
            "headers": len(headers),
            "reused_rows": [],
            "end": None,
        }
    )
    rows = module.rows_of(entries)
    header_identity = {
        key: sorted({str(row.get(key)) for row in headers})
        for key in ("script_sha256", "clone_head", "python", "launcher_sha256")
    }
    copy_lists = {json.dumps(row.get("copies_of_a_full_run"), sort_keys=True) for row in headers}
    last = entries[-1] if entries else {}
    # consistency between the rows the journal joins and the report archived beside it
    report_path = root / NAMED_RESUMED_REPORT_REL
    report_agreement: Any = "no archived report in the tree"
    if report_path.is_file():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        mismatches = []
        for row in list(report.get("defects", [])) + list(report.get("neutral_controls", [])):
            journal_row = rows.get(row["id"])
            reported = {
                "prior_suite_fails": row["prior_suite_fails"],
                "prior_suite_failing_tests": row["prior_suite_failing_tests"],
                "new_tests_fail": row["new_tests_fail"],
                "new_failing_tests": row["new_failing_tests"],
            }
            if journal_row != reported:
                mismatches.append(row["id"])
        report_agreement = {
            "rows_of_the_report_the_journal_does_not_have": sorted(
                row["id"]
                for row in list(report.get("defects", []))
                + list(report.get("neutral_controls", []))
                if row["id"] not in rows
            ),
            "rows_that_differ": sorted(mismatches),
        }
    problems = []
    if malformed:
        problems.append(f"{NAMED_RESUMED_JOURNAL_REL}: lines not whole JSON objects: {malformed}")
    if not headers:
        problems.append(f"{NAMED_RESUMED_JOURNAL_REL}: no header row")
    if len(copy_lists) != 1:
        problems.append(f"{NAMED_RESUMED_JOURNAL_REL}: its headers do not name one copy list")
    for key, values in header_identity.items():
        if len(values) != 1:
            problems.append(f"{NAMED_RESUMED_JOURNAL_REL}: more than one {key} in its headers")
    if state["end"] is None:
        problems.append(
            f"{NAMED_RESUMED_JOURNAL_REL}: no end row, so the completed-journal label is wrong"
        )
    started = set(state["copies_started_without_a_row"]) | set(state["copies_not_started"])
    if started:
        problems.append(
            f"{NAMED_RESUMED_JOURNAL_REL}: copies without a row in a run that ended: {sorted(started)}"
        )
    if isinstance(report_agreement, dict) and (
        report_agreement["rows_that_differ"]
        or report_agreement["rows_of_the_report_the_journal_does_not_have"]
    ):
        problems.append(
            f"{NAMED_RESUMED_JOURNAL_REL}: the archived report is not the journal's rows: {report_agreement}"
        )
    facts = {
        "sha256": _sha(path),
        "bytes": path.stat().st_size,
        "lines": len(lines),
        "whole_json_rows": len(entries),
        "malformed_lines": malformed,
        "headers": state["headers"],
        "resume_headers": sum(bool(row.get("resume")) for row in headers),
        "header_identity": header_identity,
        "workers": sorted({row.get("workers") for row in headers}),
        "pids_in_the_headers": sorted({row.get("pid") for row in headers}),
        "process_liveness": "not read; this label reads committed bytes only",
        "copies_of_a_full_run": state["copies_of_a_full_run"],
        "n_copies_with_a_row": len(state["copies_with_a_row"]),
        "copies_started_without_a_row": state["copies_started_without_a_row"],
        "copies_not_started": state["copies_not_started"],
        "reused_rows": state["reused_rows"],
        "end_event": state["end"],
        "first_event_at": entries[0].get("at") if entries else None,
        "last_event_at": last.get("at"),
        "last_event": {k: last.get(k) for k in ("event", "id", "rc")},
        "unmodified_copy_has_a_row": "unmodified" in rows,
        "rows_against_the_archived_report": report_agreement,
        "archived_run_record_in_the_tree": (root / NAMED_RESUMED_RECORD_REL).is_file(),
        "run_adoption_record_in_the_tree": (root / NAMED_RUN_RECORD_REL).exists(),
    }
    return {
        "class": "completed_run_journal",
        "labelled_files": [NAMED_RESUMED_JOURNAL_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": NAMED_RUN_RECORD_REL,
            "command": (
                "run the full matrix of this tree under docs/NAMED_DEFECTS_RERUN.md, then "
                "record, compare and adopt it only through make "
                "named-defects-record/harvest/adopt as applicable"
            ),
            "in_the_tree": (root / NAMED_RUN_RECORD_REL).exists(),
            "can_exist_when": (
                "a full run of this tree has ended and its rows, script, commit, exit code "
                "and gate lists have passed the record or harvest controls"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "this tree: the rows are of the clone head named in the journal's headers, and every copy was a copy of that tree",
            "a named-defect matrix, report, verdict, count or adoption of any tree; the archived report beside it is an archived run with its own record and says so",
            "one uninterrupted process: the journal joins rows of every pid in its headers, and a reused row is a row an earlier process wrote",
            "what else ran on the machine, or what the clone held while the run was going",
            "the truth of any row: a row is what one pytest invocation of one copy returned",
        ],
        "problems": problems,
    }


def evidence_completion_matrix(root: Path) -> dict[str, Any]:
    """Label the cross-domain completion matrix without promoting its controls to evidence."""
    artifact = _json(root, EVIDENCE_COMPLETION_REL)
    overall = artifact.get("overall", {})
    controls = artifact.get("scripted_completion_controls", [])
    domains = artifact.get("domains", [])
    facts = {
        "sha256": _sha(root / EVIDENCE_COMPLETION_REL),
        "the_artifact_says_it_is_not_production_evidence": artifact.get("production_evidence")
        is False,
        "the_artifact_says_no_professional_was_contacted": artifact.get("no_professional_contacted")
        is True,
        "the_artifact_says_no_legal_source_was_fetched": artifact.get("no_legal_source_fetched")
        is True,
        "the_artifact_says_nothing_was_signed": artifact.get("nothing_signed") is True,
        "the_artifact_says_no_key_was_enrolled": artifact.get("no_key_enrolled") is True,
        "unknown_not_in_tree_blocks_completion": artifact.get(
            "unknown_not_in_tree_blocks_completion"
        )
        is True,
        "overall_complete": overall.get("complete"),
        "open_domains": overall.get("open_domains"),
        "n_open_domains": overall.get("n_open_domains"),
        "domains": sorted(row.get("id") for row in domains),
        "every_domain_incomplete": bool(domains)
        and all(row.get("complete") is False for row in domains),
        "scripted_completion_controls": len(controls),
        "scripted_completion_controls_held": sum(row.get("held") is True for row in controls),
        "matrix_problems": artifact.get("problems"),
    }
    problems = []
    for key in (
        "the_artifact_says_it_is_not_production_evidence",
        "the_artifact_says_no_professional_was_contacted",
        "the_artifact_says_no_legal_source_was_fetched",
        "the_artifact_says_nothing_was_signed",
        "the_artifact_says_no_key_was_enrolled",
        "unknown_not_in_tree_blocks_completion",
    ):
        if facts[key] is not True:
            problems.append(f"{EVIDENCE_COMPLETION_REL}: {key} no longer holds")
    if facts["overall_complete"] is not False or facts["every_domain_incomplete"] is not True:
        problems.append(
            f"{EVIDENCE_COMPLETION_REL}: the open-state label is stale because a domain is complete"
        )
    if facts["n_open_domains"] != 4:
        problems.append(
            f"{EVIDENCE_COMPLETION_REL}: the label expected four open domains, not {facts['n_open_domains']}"
        )
    if (
        not facts["scripted_completion_controls"]
        or facts["scripted_completion_controls"] != facts["scripted_completion_controls_held"]
    ):
        problems.append(
            f"{EVIDENCE_COMPLETION_REL}: a scripted completion control is missing or unheld"
        )
    if artifact.get("problems"):
        problems.append(f"{EVIDENCE_COMPLETION_REL}: the matrix itself reports problems")
    return {
        "class": "scripted_control",
        "labelled_files": [EVIDENCE_COMPLETION_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": "the domain-specific professional, legal, strict-parsing and H4 evidence records named by the matrix",
            "command": (
                "perform the operator/professional/outside-evidence steps named in each owning "
                "packet and decision entry; the matrix itself can never become that evidence"
            ),
            "in_the_tree": False,
            "can_exist_when": (
                "the owning artifacts record real professional review, legal source/answer, "
                "strict-parsing and H4 signature evidence; even then this matrix remains a reader"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "a professional review, a sent review kit, a blind answer, adjudication or gold-error bound",
            "a fetched legal source, a professional legal answer or the legal correctness of an L2/L3/L4 policy",
            "an unwalked strict-parsing pair rehearsal, pair selection or strict-parsing signature",
            "H4 model evidence, operator-key enrollment, operator attestation or an H4 signature",
            "validation, CI conversion, RFB agreement, Guard G-b renewal, statute-mutant measurement or a named-defect matrix",
        ],
        "problems": problems,
    }


def operator_evidence_execution_matrix(root: Path) -> dict[str, Any]:
    """Label the consolidated execution matrix without promoting its index to evidence."""
    artifact = _json(root, OPERATOR_EVIDENCE_EXECUTION_REL)
    overall = artifact.get("overall", {})
    counts = overall.get("counts_by_track", {})
    facts = {
        "sha256": _sha(root / OPERATOR_EVIDENCE_EXECUTION_REL),
        "the_artifact_says_it_is_not_production_evidence": artifact.get("production_evidence")
        is False,
        "the_artifact_says_it_decides_nothing": artifact.get("decides_nothing") is True,
        "the_artifact_says_it_authorizes_nothing": artifact.get("authorizes_nothing") is True,
        "the_artifact_says_no_professional_was_contacted": artifact.get("no_professional_contacted")
        is True,
        "the_artifact_says_no_legal_source_was_fetched": artifact.get("no_legal_source_fetched")
        is True,
        "the_artifact_says_nothing_was_signed": artifact.get("nothing_signed") is True,
        "the_artifact_says_no_key_was_enrolled": artifact.get("no_key_enrolled") is True,
        "complete": overall.get("complete"),
        "open_state_matrix": overall.get("open_state_matrix"),
        "n_asks": overall.get("n_asks"),
        "track_ids": overall.get("track_ids"),
        "counts_by_track": counts,
        "matrix_problems": artifact.get("problems"),
    }
    problems = []
    for key in (
        "the_artifact_says_it_is_not_production_evidence",
        "the_artifact_says_it_decides_nothing",
        "the_artifact_says_it_authorizes_nothing",
        "the_artifact_says_no_professional_was_contacted",
        "the_artifact_says_no_legal_source_was_fetched",
        "the_artifact_says_nothing_was_signed",
        "the_artifact_says_no_key_was_enrolled",
    ):
        if facts[key] is not True:
            problems.append(f"{OPERATOR_EVIDENCE_EXECUTION_REL}: {key} no longer holds")
    if facts["complete"] is not False or facts["open_state_matrix"] is not True:
        problems.append(
            f"{OPERATOR_EVIDENCE_EXECUTION_REL}: the open-state label is stale because the matrix is complete or not open-state"
        )
    if facts["track_ids"] != [
        "professional_review_minimum_blind",
        "legal_l234_sources_and_answers",
        "strict_parsing_unwalked_pairs_and_signoff",
        "loss_profile_choices",
        "h4_reading_signoff",
    ]:
        problems.append(f"{OPERATOR_EVIDENCE_EXECUTION_REL}: the track set changed")
    if artifact.get("problems"):
        problems.append(f"{OPERATOR_EVIDENCE_EXECUTION_REL}: the matrix itself reports problems")
    return {
        "class": "offline_check",
        "labelled_files": [OPERATOR_EVIDENCE_EXECUTION_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": "the operator decisions and outside professional/legal/strict/H4 evidence records named by each ask",
            "command": (
                "perform only the actor-specific operator, professional or evidence steps named "
                "in the owning packet and decision entry; this index can never become that evidence"
            ),
            "in_the_tree": False,
            "can_exist_when": (
                "the owning artifacts record real decisions, professional review, legal source/answer, "
                "strict-parsing and H4 signature evidence; even then this matrix remains a reader"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "a professional review, sent kit, blind answer, adjudication or gold-error bound",
            "a fetched legal source, professional legal answer or legal correctness of an L2/L3/L4 policy",
            "a strict-parsing pair selection, rehearsal matrix or strict-parsing signature",
            "a loss-profile choice, source derivation, follower rebuild or registration wording",
            "H4 model evidence, operator-key enrollment, operator attestation or an H4 signature",
            "validation, CI conversion, RFB agreement, Guard G-b renewal, statute-mutant measurement or a named-defect matrix",
        ],
        "problems": problems,
    }


def operator_evidence_endgame(root: Path) -> dict[str, Any]:
    """Label the downstream endgame reader without promoting its joins to evidence."""
    artifact = _json(root, OPERATOR_EVIDENCE_ENDGAME_REL)
    overall = artifact.get("overall", {})
    states = artifact.get("current_states", {})
    counts = overall.get("counts", {})
    facts = {
        "sha256": _sha(root / OPERATOR_EVIDENCE_ENDGAME_REL),
        "the_artifact_says_it_is_not_production_evidence": artifact.get("production_evidence")
        is False,
        "the_artifact_says_it_decides_nothing": artifact.get("decides_nothing") is True,
        "the_artifact_says_it_authorizes_nothing": artifact.get("authorizes_nothing") is True,
        "the_artifact_says_it_executes_no_packet": artifact.get("executes_no_packet") is True,
        "the_artifact_says_no_professional_was_contacted": artifact.get("no_professional_contacted")
        is True,
        "the_artifact_says_no_legal_source_was_fetched": artifact.get("no_legal_source_fetched")
        is True,
        "the_artifact_says_nothing_was_signed": artifact.get("nothing_signed") is True,
        "the_artifact_says_no_key_was_enrolled": artifact.get("no_key_enrolled") is True,
        "complete": overall.get("complete"),
        "endgame_ready": overall.get("endgame_ready"),
        "open_state_reader": overall.get("open_state_reader"),
        "counts": counts,
        "current_absence_or_open_states": {
            key: row.get("value") for key, row in sorted(states.items())
        },
        "input_count": len(artifact.get("inputs", {})),
        "artifact_problems": artifact.get("problems"),
    }
    problems = []
    for key in (
        "the_artifact_says_it_is_not_production_evidence",
        "the_artifact_says_it_decides_nothing",
        "the_artifact_says_it_authorizes_nothing",
        "the_artifact_says_it_executes_no_packet",
        "the_artifact_says_no_professional_was_contacted",
        "the_artifact_says_no_legal_source_was_fetched",
        "the_artifact_says_nothing_was_signed",
        "the_artifact_says_no_key_was_enrolled",
    ):
        if facts[key] is not True:
            problems.append(f"{OPERATOR_EVIDENCE_ENDGAME_REL}: {key} no longer holds")
    if facts["complete"] is not False or facts["endgame_ready"] is not False:
        problems.append(
            f"{OPERATOR_EVIDENCE_ENDGAME_REL}: the open-state label is stale because the endgame is complete or ready"
        )
    if facts["open_state_reader"] is not True:
        problems.append(
            f"{OPERATOR_EVIDENCE_ENDGAME_REL}: no longer labels itself an open-state reader"
        )
    expected_states = {
        "before_tag_gates_open",
        "h4_unsigned_unattested",
        "legal_ledgers_empty",
        "operator_rows_undecided",
        "professional_review_absent",
        "strict_parsing_unsigned",
        "unwalked_pair_execution_blocked",
    }
    if set(facts["current_absence_or_open_states"]) != expected_states:
        problems.append(f"{OPERATOR_EVIDENCE_ENDGAME_REL}: the current-state key set changed")
    elif not all(facts["current_absence_or_open_states"].values()):
        problems.append(
            f"{OPERATOR_EVIDENCE_ENDGAME_REL}: an absence/open state moved; this label must be revisited rather than promoted"
        )
    if artifact.get("problems"):
        problems.append(
            f"{OPERATOR_EVIDENCE_ENDGAME_REL}: the endgame reader itself reports problems"
        )
    return {
        "class": "offline_check",
        "labelled_files": [OPERATOR_EVIDENCE_ENDGAME_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": "the operator decisions and outside professional/legal/strict/H4 evidence records named by the joined packets",
            "command": (
                "perform only the actor-specific operator, professional or evidence steps named "
                "in the owning packet and decision entry; this endgame reader can never become that evidence"
            ),
            "in_the_tree": False,
            "can_exist_when": (
                "the owning artifacts record real decisions, professional review, legal source/answer, "
                "strict-parsing and H4 signature evidence; even then this reader remains a reader"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "a professional review, sent kit, blind answer, adjudication or gold-error bound",
            "a fetched legal source, professional legal answer or legal correctness of an L2/L3/L4 policy",
            "a strict-parsing pair selection, rehearsal matrix, execution failure or strict-parsing signature",
            "a loss-profile choice, source derivation, follower rebuild or registration wording",
            "H4 model evidence, operator-key enrollment, operator attestation or an H4 signature",
            "validation, CI conversion, RFB agreement, Guard G-b renewal, statute-mutant measurement or a named-defect matrix",
        ],
        "problems": problems,
    }


def operator_evidence_reversal_atlas(root: Path) -> dict[str, Any]:
    """Label the exact-question/reversal atlas without promoting its inventory to evidence."""
    artifact = _json(root, OPERATOR_EVIDENCE_REVERSAL_ATLAS_REL)
    overall = artifact.get("overall", {})
    counts = overall.get("counts", {})
    facts = {
        "sha256": _sha(root / OPERATOR_EVIDENCE_REVERSAL_ATLAS_REL),
        "the_artifact_says_it_is_not_production_evidence": artifact.get("production_evidence")
        is False,
        "the_artifact_says_it_decides_nothing": artifact.get("decides_nothing") is True,
        "the_artifact_says_it_authorizes_nothing": artifact.get("authorizes_nothing") is True,
        "the_artifact_says_it_executes_no_packet": artifact.get("executes_no_packet") is True,
        "the_artifact_says_no_professional_was_contacted": artifact.get("no_professional_contacted")
        is True,
        "the_artifact_says_no_legal_source_was_fetched": artifact.get("no_legal_source_fetched")
        is True,
        "the_artifact_says_nothing_was_signed": artifact.get("nothing_signed") is True,
        "the_artifact_says_no_key_was_enrolled": artifact.get("no_key_enrolled") is True,
        "complete": overall.get("complete"),
        "open_state_atlas": overall.get("open_state_atlas"),
        "counts": counts,
        "answer_states": counts.get("by_answer_state"),
        "input_count": len(artifact.get("inputs", {})),
        "artifact_problems": artifact.get("problems"),
    }
    problems = []
    for key in (
        "the_artifact_says_it_is_not_production_evidence",
        "the_artifact_says_it_decides_nothing",
        "the_artifact_says_it_authorizes_nothing",
        "the_artifact_says_it_executes_no_packet",
        "the_artifact_says_no_professional_was_contacted",
        "the_artifact_says_no_legal_source_was_fetched",
        "the_artifact_says_nothing_was_signed",
        "the_artifact_says_no_key_was_enrolled",
    ):
        if facts[key] is not True:
            problems.append(f"{OPERATOR_EVIDENCE_REVERSAL_ATLAS_REL}: {key} no longer holds")
    if facts["complete"] is not False or facts["open_state_atlas"] is not True:
        problems.append(
            f"{OPERATOR_EVIDENCE_REVERSAL_ATLAS_REL}: the open-state atlas label is stale"
        )
    expected_answer_states = {
        "unanswered_in_committed_ledger": 58,
        "undecided": 37,
        "unsigned": 5,
    }
    if facts["answer_states"] != expected_answer_states:
        problems.append(
            f"{OPERATOR_EVIDENCE_REVERSAL_ATLAS_REL}: an answer/open state moved; this label must be revisited rather than promoted"
        )
    if artifact.get("problems"):
        problems.append(
            f"{OPERATOR_EVIDENCE_REVERSAL_ATLAS_REL}: the atlas itself reports problems"
        )
    return {
        "class": "offline_check",
        "labelled_files": [OPERATOR_EVIDENCE_REVERSAL_ATLAS_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": "the operator decisions and outside professional/legal/strict/H4 evidence records named by the owning packets",
            "command": (
                "perform only the actor-specific operator, professional or evidence steps named "
                "in the owning packet and decision entry; this atlas can never become that evidence"
            ),
            "in_the_tree": False,
            "can_exist_when": (
                "the owning artifacts record real decisions, professional review, legal source/answer, "
                "strict-parsing and H4 signature evidence; even then this atlas remains a reader"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "a professional review, sent kit, blind answer, adjudication or gold-error bound",
            "a fetched legal source, professional legal answer or legal correctness of an L2/L3/L4 policy",
            "a strict-parsing pair selection, rehearsal matrix, execution failure or strict-parsing signature",
            "H4 model evidence, operator-key enrollment, operator attestation or an H4 signature",
            "an operator/owner decision, paper choice, validation, CI conversion, RFB agreement, Guard G-b renewal, statute-mutant measurement or a named-defect matrix",
            "permission to apply a reversible prototype, walk a parser policy, send a review kit or sign anything",
        ],
        "problems": problems,
    }


def validation_receipt_portability(root: Path) -> dict[str, Any]:
    """Label the validation-receipt portability manifest as provenance bookkeeping only."""
    artifact = _json(root, VALIDATION_RECEIPT_PORTABILITY_REL)
    rows = artifact.get("receipts", [])
    facts = {
        "sha256": _sha(root / VALIDATION_RECEIPT_PORTABILITY_REL),
        "schema_bound": artifact.get("schema") == "contabench.validation_receipt_portability.v1",
        "receipt_count": artifact.get("receipt_count"),
        "portable_receipt_count": artifact.get("portable_receipt_count"),
        "legacy_limited_receipt_count": artifact.get("legacy_limited_receipt_count"),
        "classes": sorted({row.get("evidence_class") for row in rows}),
        "consumer_controls_present": isinstance(artifact.get("consumer_controls"), dict),
        "scratch_sterile_rule_present": "does not mean sterile"
        in artifact.get("consumer_controls", {}).get("scratch_sterile_rule", ""),
        "fresh_clone_rule_present": "fresh clone"
        in artifact.get("consumer_controls", {}).get("fresh_clone_rule", ""),
        "artifact_problems": artifact.get("problems"),
    }
    problems = []
    for key in (
        "schema_bound",
        "consumer_controls_present",
        "scratch_sterile_rule_present",
        "fresh_clone_rule_present",
    ):
        if facts[key] is not True:
            problems.append(f"{VALIDATION_RECEIPT_PORTABILITY_REL}: {key} no longer holds")
    if artifact.get("problems"):
        problems.append(
            f"{VALIDATION_RECEIPT_PORTABILITY_REL}: the portability manifest itself reports problems"
        )
    forbidden_classes = {
        "hosted_evidence",
        "cryptographic_evidence",
        "sterile_environment_evidence",
        "clean_room_evidence",
    }
    if forbidden_classes & set(facts["classes"]):
        problems.append(
            f"{VALIDATION_RECEIPT_PORTABILITY_REL}: a receipt class overstates the evidence"
        )
    return {
        "class": "offline_check",
        "labelled_files": [VALIDATION_RECEIPT_PORTABILITY_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": "a future exact validate receipt and, for hosted claims, the separate committed CI evidence chain",
            "command": (
                "run make validate-receipt lawfully on the exact commit and adopt the resulting artifact in a descendant; "
                "hosted evidence still requires the separate CI observation recording path"
            ),
            "in_the_tree": False,
            "can_exist_when": (
                "the exact local run exists and is committed by a descendant; even then it remains local noncryptographic evidence"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "a validation run, validation pass or validation failure itself",
            "hosted CI matrix evidence",
            "cryptographic authenticity or non-repudiation",
            "a sterile, clean-room or independently reconstructed toolchain",
            "evidence that a missing local receipt never existed or was fabricated",
        ],
        "problems": problems,
    }


def owner_operator_prerequisites(root: Path) -> dict[str, Any]:
    """Label the wave-19 prerequisite binder without promoting copied commands or open states."""
    artifact = _json(root, OWNER_OPERATOR_PREREQUISITES_REL)
    overall = artifact.get("overall", {})
    states = artifact.get("current_states", {})
    counts = overall.get("counts", {})
    books = artifact.get("measurement_runbooks", {})
    facts = {
        "sha256": _sha(root / OWNER_OPERATOR_PREREQUISITES_REL),
        "the_artifact_says_it_is_not_production_evidence": artifact.get("production_evidence")
        is False,
        "the_artifact_says_it_decides_nothing": artifact.get("decides_nothing") is True,
        "the_artifact_says_it_authorizes_nothing": artifact.get("authorizes_nothing") is True,
        "the_artifact_says_it_executes_no_packet": artifact.get("executes_no_packet") is True,
        "the_artifact_says_it_runs_no_live_rfb_comparison": artifact.get(
            "runs_no_live_rfb_comparison"
        )
        is True,
        "the_artifact_says_it_runs_no_probe": artifact.get("runs_no_probe") is True,
        "the_artifact_says_it_contacts_no_professional": artifact.get("contacts_no_professional")
        is True,
        "the_artifact_says_it_fetches_no_legal_source": artifact.get("fetches_no_legal_source")
        is True,
        "the_artifact_says_it_signs_nothing": artifact.get("signs_nothing") is True,
        "complete": overall.get("complete"),
        "ready_for_evidence_execution": overall.get("ready_for_evidence_execution"),
        "open_state_consolidation": overall.get("open_state_consolidation"),
        "counts": counts,
        "current_absence_or_open_states": {
            key: row.get("value") for key, row in sorted(states.items())
        },
        "measurement_evidence_steps": {
            key: row.get("evidence_writing_steps") for key, row in sorted(books.items())
        },
        "input_count": len(artifact.get("inputs", {})),
        "artifact_problems": artifact.get("problems"),
    }
    problems = []
    for key in (
        "the_artifact_says_it_is_not_production_evidence",
        "the_artifact_says_it_decides_nothing",
        "the_artifact_says_it_authorizes_nothing",
        "the_artifact_says_it_executes_no_packet",
        "the_artifact_says_it_runs_no_live_rfb_comparison",
        "the_artifact_says_it_runs_no_probe",
        "the_artifact_says_it_contacts_no_professional",
        "the_artifact_says_it_fetches_no_legal_source",
        "the_artifact_says_it_signs_nothing",
    ):
        if facts[key] is not True:
            problems.append(f"{OWNER_OPERATOR_PREREQUISITES_REL}: {key} no longer holds")
    if facts["complete"] is not False or facts["ready_for_evidence_execution"] is not False:
        problems.append(
            f"{OWNER_OPERATOR_PREREQUISITES_REL}: the open-state label is stale because execution is complete or ready"
        )
    if facts["open_state_consolidation"] is not True:
        problems.append(
            f"{OWNER_OPERATOR_PREREQUISITES_REL}: no longer labels itself an open-state consolidation"
        )
    expected_states = {
        "before_tag_gates_open",
        "guard_gb_adopted_stale_unusable",
        "h4_unsigned_unattested_key_not_enrolled",
        "legal_ledgers_empty",
        "operator_rows_undecided",
        "paper_choice_absent",
        "professional_review_absent",
        "rfb_receipt_file_bound_historical",
        "strict_parsing_unsigned_and_blocked",
    }
    if set(facts["current_absence_or_open_states"]) != expected_states:
        problems.append(f"{OWNER_OPERATOR_PREREQUISITES_REL}: the current-state key set changed")
    elif not all(facts["current_absence_or_open_states"].values()):
        problems.append(
            f"{OWNER_OPERATOR_PREREQUISITES_REL}: an absence/open state moved; this label must be revisited rather than promoted"
        )
    if facts["measurement_evidence_steps"] != {"guard_gb_leak": ["6"], "rfb_guard_g_a": ["5"]}:
        problems.append(
            f"{OWNER_OPERATOR_PREREQUISITES_REL}: the evidence-writing measurement step inventory changed"
        )
    if artifact.get("problems"):
        problems.append(
            f"{OWNER_OPERATOR_PREREQUISITES_REL}: the prerequisite binder itself reports problems"
        )
    return {
        "class": "offline_check",
        "labelled_files": [OWNER_OPERATOR_PREREQUISITES_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": "the operator decisions and outside professional/legal/strict/H4/RFB/Guard G-b evidence records named by the owning packets",
            "command": (
                "perform only the actor-specific operator, professional or evidence steps named "
                "in the owning packet and decision entry; this prerequisite binder can never become that evidence"
            ),
            "in_the_tree": False,
            "can_exist_when": (
                "the owning artifacts record real operator decisions, professional review, legal source/answer, "
                "strict-parsing and H4 signature evidence, a fresh live RFB measurement or an authorized Guard G-b probe; "
                "even then this binder remains a reader"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "a live RFB comparison, current upstream availability, or agreement with any unpinned RFB commit",
            "a Guard G-b probe, a test_frozen build, a renewal grant or current leak evidence",
            "a professional review, sent kit, blind answer, adjudication or gold-error bound",
            "a fetched legal source, professional legal answer or legal correctness of an L2/L3/L4 policy",
            "a strict-parsing pair selection, rehearsal matrix or strict-parsing signature",
            "H4 model evidence, operator-key enrollment, operator attestation or an H4 signature",
            "an owner/operator decision, hook installation, paper choice, validation run or closure-gate waiver",
        ],
        "problems": problems,
    }


def named_defect_wave15_baseline_failure(root: Path) -> dict[str, Any]:
    """Label the wave-15 journal/log that ended at the unmodified copy, without promotion."""
    journal_path = root / NAMED_W15_BASELINE_JOURNAL_REL
    log_path = root / NAMED_W15_BASELINE_LOG_REL
    lines = journal_path.read_text(encoding="utf-8").splitlines()
    entries = []
    malformed = []
    for number, line in enumerate(lines, 1):
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            malformed.append(number)
    module = _named_journal_module(root)
    headers = [row for row in entries if row.get("event") == "header"]
    ids = headers[-1].get("copies_of_a_full_run", []) if headers else []
    well_formed_ids = isinstance(ids, list) and all(isinstance(x, str) for x in ids)
    state = (
        module.journal_state(entries, ids)
        if well_formed_ids
        else {
            "copies_of_a_full_run": 0,
            "copies_with_a_row": [],
            "copies_started_without_a_row": [],
            "copies_not_started": [],
            "headers": len(headers),
            "reused_rows": [],
            "end": None,
        }
    )
    rows = module.rows_of(entries)
    baseline = rows.get("unmodified", {})
    baseline_failures = baseline.get("prior_suite_failing_tests", [])
    log_lines = log_path.read_text(encoding="utf-8").splitlines()
    rc_lines = [line for line in log_lines if line.startswith("rc=")]
    header_identity = {
        key: sorted({str(row.get(key)) for row in headers})
        for key in ("script_sha256", "clone_head", "python", "launcher_sha256")
    }
    copy_lists = {json.dumps(row.get("copies_of_a_full_run"), sort_keys=True) for row in headers}
    started_ids = [row.get("id") for row in entries if row.get("event") == "start"]
    problems = []
    if malformed:
        problems.append(
            f"{NAMED_W15_BASELINE_JOURNAL_REL}: lines not whole JSON objects: {malformed}"
        )
    if not headers or not well_formed_ids or not ids:
        problems.append(f"{NAMED_W15_BASELINE_JOURNAL_REL}: the last header names no copy list")
    if state["headers"] != 1 or any(row.get("resume") for row in headers):
        problems.append(
            f"{NAMED_W15_BASELINE_JOURNAL_REL}: not one non-resume header of one fresh run"
        )
    if len(copy_lists) != 1:
        problems.append(f"{NAMED_W15_BASELINE_JOURNAL_REL}: its headers do not name one copy list")
    for key, values in header_identity.items():
        if len(values) != 1:
            problems.append(f"{NAMED_W15_BASELINE_JOURNAL_REL}: more than one {key} in its headers")
    unknown = sorted(set(rows) - set(ids))
    if unknown:
        problems.append(
            f"{NAMED_W15_BASELINE_JOURNAL_REL}: rows of copies the full run does not make: {unknown}"
        )
    if state["copies_with_a_row"] != ["unmodified"]:
        problems.append(
            f"{NAMED_W15_BASELINE_JOURNAL_REL}: rows beyond the unmodified copy: "
            f"{state['copies_with_a_row']}"
        )
    if started_ids != ["unmodified"] or state["copies_started_without_a_row"]:
        problems.append(
            f"{NAMED_W15_BASELINE_JOURNAL_REL}: a neutral or defect copy started, or the "
            "unmodified copy did not return"
        )
    if state["end"] is None or state["end"].get("rc") != 1:
        problems.append(
            f"{NAMED_W15_BASELINE_JOURNAL_REL}: it does not end with the baseline-refusal rc 1"
        )
    if not baseline.get("prior_suite_fails") or baseline.get("new_tests_fail"):
        problems.append(
            f"{NAMED_W15_BASELINE_JOURNAL_REL}: its unmodified row is not the expected "
            "prior-suite baseline failure"
        )
    if not baseline_failures:
        problems.append(f"{NAMED_W15_BASELINE_JOURNAL_REL}: the baseline row names no failing test")
    if rc_lines != ["rc=1"]:
        problems.append(f"{NAMED_W15_BASELINE_LOG_REL}: rc lines are not exactly ['rc=1']")
    if not any(line.startswith("unmodified tree does not pass:") for line in log_lines):
        problems.append(f"{NAMED_W15_BASELINE_LOG_REL}: no baseline-failure line")
    if any(line.startswith("wrote ") for line in log_lines):
        problems.append(f"{NAMED_W15_BASELINE_LOG_REL}: it claims a report was written")
    missing_in_log = [name for name in baseline_failures if name not in "\n".join(log_lines)]
    if missing_in_log:
        problems.append(
            f"{NAMED_W15_BASELINE_LOG_REL}: failing tests absent from the log: {missing_in_log}"
        )
    facts = {
        "journal_sha256": _sha(journal_path),
        "log_sha256": _sha(log_path),
        "journal_bytes": journal_path.stat().st_size,
        "log_bytes": log_path.stat().st_size,
        "lines": len(lines),
        "whole_json_rows": len(entries),
        "malformed_lines": malformed,
        "headers": state["headers"],
        "header_identity": header_identity,
        "workers": sorted({row.get("workers") for row in headers}),
        "pids_in_the_headers": sorted({row.get("pid") for row in headers}),
        "process_liveness": "not read; this label reads committed bytes only",
        "copies_of_a_full_run": state["copies_of_a_full_run"],
        "copies_with_a_row": state["copies_with_a_row"],
        "copies_started_without_a_row": state["copies_started_without_a_row"],
        "copies_not_started": state["copies_not_started"],
        "reused_rows": state["reused_rows"],
        "end_event": state["end"],
        "first_event_at": entries[0].get("at") if entries else None,
        "last_event_at": entries[-1].get("at") if entries else None,
        "baseline_prior_suite_failing_tests": baseline_failures,
        "baseline_new_tests_fail": baseline.get("new_tests_fail"),
        "unmodified_copy_seconds": next(
            (
                row.get("seconds")
                for row in entries
                if row.get("event") == "row" and row.get("id") == "unmodified"
            ),
            None,
        ),
        "log_rc_lines": rc_lines,
        "run_adoption_record_in_the_tree": (root / NAMED_RUN_RECORD_REL).exists(),
    }
    return {
        "class": "baseline_failure_run_journal",
        "labelled_files": [NAMED_W15_BASELINE_JOURNAL_REL, NAMED_W15_BASELINE_LOG_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": NAMED_RUN_RECORD_REL,
            "command": (
                "after exact validation repair and explicit heavyweight authorization, rerun "
                "the focused gate-check on the current tree; when it exits 0 unchanged, start "
                "a fresh journaled full matrix under docs/NAMED_DEFECTS_RERUN.md in a new "
                "journal, then record, compare and adopt it only through make "
                "named-defects-record/harvest/adopt as applicable"
            ),
            "in_the_tree": (root / NAMED_RUN_RECORD_REL).exists(),
            "can_exist_when": (
                "a full run of the then-current tree has ended and its rows, script, commit, "
                "exit code and gate lists have passed the record or harvest controls"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "this tree or the integrated head: the only row is of the lane clone head named in the journal header",
            "a named-defect matrix, neutral-control matrix, report, verdict, count or adoption of any tree",
            "a current-tree baseline failure or validation failure; no neutral or defect copy started",
            "the behaviour of any planted defect or neutral edit",
            "exact validation, hosted validation, or the cause of the lane tree's baseline failures beyond what the row records",
            "resumable rows for a later tree: the unmodified row is always rerun, the clone identity differs, and no other copy returned",
        ],
        "problems": problems,
    }


# --- Guard G-b evidence, renewal controls and strict-access boundaries ---------------------


def _gb_counterpart() -> dict[str, Any]:
    return {
        "path": f"{LEAK_EVIDENCE_REL} and {LEAK_ACCESS_REL}, rewritten together",
        "command": (
            "one operator-authorized `make leak-probe DECISION=D0NN` on the engine to be "
            "tagged, after the renewal record and preflight pass"
        ),
        "in_the_tree": False,
        "can_exist_when": (
            "the operator has decided the renewal record and written a standing grant in a "
            "dated entry; even then the rehearsal, design and boundary artifacts remain controls"
        ),
    }


def guard_gb_adopted_evidence(root: Path) -> dict[str, Any]:
    evidence = _json(root, LEAK_EVIDENCE_REL)
    ledger = _json(root, LEAK_ACCESS_REL)
    accesses = ledger.get("accesses") or []
    last = accesses[-1] if accesses else {}
    evidence_sha = _sha(root / LEAK_EVIDENCE_REL)
    binding = last.get("binding") if isinstance(last.get("binding"), dict) else {}
    facts = {
        "n_accesses_recorded": len(accesses),
        "last_access": {
            key: last.get(key)
            for key in (
                "n",
                "kind",
                "purpose",
                "authorized_by",
                "asserted_by",
                "recorded_by",
                "evidence_commit",
                "reproduced_since",
            )
        },
        "evidence_sha256": evidence_sha,
        "evidence_sha256_matches_the_record": evidence_sha == last.get("evidence_sha256"),
        "gate": {
            key: evidence.get(key)
            for key in ("exact_sha256_overlap", "decision_tuple_overlap", "passed")
        },
        "binding_keys": sorted(binding),
        "before_protocol_accesses_counted": ledger.get("before_protocol", {}).get(
            "accesses_counted"
        ),
        "commits_that_wrote_the_evidence_file": len(
            ledger.get("before_protocol", {}).get("commits_that_wrote_the_evidence_file", [])
        ),
    }
    problems = []
    if last.get("kind") != "adopted":
        problems.append(
            f"{LEAK_ACCESS_REL}: the last access is no longer the adopted pre-D058 record"
        )
    if last.get("authorized_by") is not None:
        problems.append(f"{LEAK_ACCESS_REL}: the adopted record now names an authorizing entry")
    if last.get("reproduced_since") is not False:
        problems.append(f"{LEAK_ACCESS_REL}: reproduction of the adopted evidence is claimed")
    if not facts["evidence_sha256_matches_the_record"]:
        problems.append(f"{LEAK_EVIDENCE_REL}: bytes do not match the access record")
    if sorted(binding) != ["engine_sha256", "probe_sources", "reference_items"]:
        problems.append(
            f"{LEAK_ACCESS_REL}: the adopted record no longer binds engine, sources and reference items"
        )
    if ledger.get("before_protocol", {}).get("accesses_counted") is not False:
        problems.append(f"{LEAK_ACCESS_REL}: unlogged pre-protocol accesses are now counted")
    return {
        "class": "adopted_unreproduced_measurement_claim",
        "labelled_files": [LEAK_EVIDENCE_REL, LEAK_ACCESS_REL],
        "production_evidence": False,
        "production_counterpart": _gb_counterpart(),
        "facts": facts,
        "not_evidence_of": [
            "a measurement of this tree's engine or reference items",
            "an access authorized by any DECISIONS.md entry",
            "reproduction of the adopted pre-protocol counts",
            "usability at the freeze, even though the recorded gate fields passed on the old tree",
            "the number of unlogged pre-protocol accesses, which the ledger itself says cannot be counted",
        ],
        "problems": problems,
    }


STATUTE_WITHDRAWN_GLOB = "data/withdrawn/statute_mutants_report_*/withdrawal.json"
STATUTE_REPORT_REL = "data/manifests/statute_mutants_report.json"
STATUTE_HISTORY_REL = "data/manifests/statute_report_adoption_history.json"


def statute_report_withdrawals(root: Path) -> dict[str, Any]:
    history = _json(root, STATUTE_HISTORY_REL)
    listed = {
        row.get("withdrawal_record"): row
        for row in history.get("withdrawn_runs") or []
        if isinstance(row, dict)
    }
    tree_sha = _sha(root / STATUTE_REPORT_REL)
    active = {row.get("report_sha256") for row in history.get("runs") or []}
    labelled: list[str] = []
    rows: list[dict[str, Any]] = []
    problems = [
        f"{STATUTE_HISTORY_REL}: {line}" for line in history.get("withdrawal_problems") or []
    ]
    for path in sorted(root.glob(STATUTE_WITHDRAWN_GLOB)):
        rel = path.relative_to(root).as_posix()
        doc = _json(root, rel)
        gone = doc.get("withdrawn_report") if isinstance(doc.get("withdrawn_report"), dict) else {}
        kept = gone.get("preserved_at")
        kept_sha = _sha(root / kept) if isinstance(kept, str) and (root / kept).is_file() else None
        row = listed.get(rel)
        labelled.append(rel)
        if isinstance(kept, str):
            labelled.append(kept)
        rows.append(
            {
                "withdrawal_record": rel,
                "decision": doc.get("decision"),
                "status": doc.get("status"),
                "cause": doc.get("cause"),
                "run_on_commit": gone.get("run_on_commit"),
                "preserved_at": kept,
                "preserved_sha256": kept_sha,
                "preserved_bytes_are_the_recorded_report": kept_sha is not None
                and kept_sha == gone.get("sha256"),
                "is_the_report_of_the_tree": kept_sha is not None and kept_sha == tree_sha,
                "is_a_run_of_the_adoption_chain": gone.get("sha256") in active,
                "listed_by_the_adoption_history_as_withdrawn": row is not None,
            }
        )
        if doc.get("status") != "withdrawn":
            problems.append(f"{rel}: status is not the word withdrawn")
        if not rows[-1]["preserved_bytes_are_the_recorded_report"]:
            problems.append(f"{rel}: the preserved bytes are not the report the record names")
        if rows[-1]["is_the_report_of_the_tree"]:
            problems.append(f"{rel}: the withdrawn report is the report of the tree")
        if rows[-1]["is_a_run_of_the_adoption_chain"]:
            problems.append(f"{rel}: the withdrawn report is still a run of the adoption chain")
        if row is None:
            problems.append(f"{rel}: {STATUTE_HISTORY_REL} does not list this withdrawal")
        elif row.get("report_sha256") != gone.get("sha256"):
            problems.append(f"{rel}: {STATUTE_HISTORY_REL} lists another report for it")
    for rel in sorted(set(listed) - {r["withdrawal_record"] for r in rows}):
        problems.append(f"{STATUTE_HISTORY_REL}: lists a withdrawal record not in the tree: {rel}")
    return {
        "class": "withdrawn_unreproduced_measurement_report",
        "labelled_files": labelled,
        "production_evidence": False,
        "production_counterpart": {
            "path": STATUTE_REPORT_REL,
            "command": (
                "one authorized `make statute-mutants-report` on the tree to be reported, "
                "control and every mutant"
            ),
            "in_the_tree": False,
            "can_exist_when": (
                "a full controlled measurement of the tree completes; the report the tree "
                "holds after a withdrawal is an earlier run's and is not that measurement"
            ),
        },
        "facts": {"n_withdrawals": len(rows), "withdrawals": rows},
        "not_evidence_of": [
            "the statute-mutant report of this tree or of any tree",
            "an adopted or accepted measurement, or a class of the adoption history",
            "a wrong row: a control list that is too long removes tests and adds no kill",
            "a cause of the unreproduced control list, which no record in the tree proves",
            "a measurement made by the withdrawal, which planted and ran nothing",
        ],
        "problems": problems,
    }


def guard_gb_renewal_design(root: Path) -> dict[str, Any]:
    design = _json(root, GB_RENEWAL_REL)
    statement = design.get("statement", {})
    instrument = design.get("instrument_controls", {})
    records = design.get("decision_record", {}).get("controls", {})
    facts = {
        "statement": statement,
        "evidence_state": design.get("staleness", {}).get("state"),
        "usable_at_freeze": design.get("staleness", {}).get("usable_at_freeze"),
        "standing_leak_probe_grants": len(
            design.get("staleness", {}).get("standing_leak_probe_grants", [])
        ),
        "stand_in_seeds": design.get("stand_ins", {}).get("seeds"),
        "instrument_controls": instrument.get("n_rows"),
        "instrument_controls_as_expected": instrument.get("n_as_expected"),
        "record_controls": records.get("n_rows"),
        "record_controls_as_expected": records.get("n_as_expected"),
        "frozen_seed_used_by_seed_equivalence": design.get("seed_equivalence", {}).get(
            "frozen_seed_used_here"
        ),
        "planted_stand_in_refusals_held": design.get("planted_stand_in", {}).get("refusals_held"),
    }
    problems = []
    expected_statement = {
        "test_frozen_built": False,
        "frozen_seed_used": False,
        "probe_run": False,
        "model_calls": 0,
        "measures_guard_gb": False,
    }
    if statement != expected_statement:
        problems.append(f"{GB_RENEWAL_REL}: its non-measurement statement changed")
    if instrument.get("n_rows") != instrument.get("n_as_expected"):
        problems.append(f"{GB_RENEWAL_REL}: an instrument control is not as expected")
    if records.get("n_rows") != records.get("n_as_expected"):
        problems.append(f"{GB_RENEWAL_REL}: a scripted renewal-record control is not as expected")
    if facts["frozen_seed_used_by_seed_equivalence"] is not False:
        problems.append(f"{GB_RENEWAL_REL}: the frozen seed is marked as used")
    return {
        "class": "stand_in_exercise",
        "labelled_files": [GB_RENEWAL_REL],
        "production_evidence": False,
        "production_counterpart": _gb_counterpart(),
        "facts": facts,
        "not_evidence_of": [
            "test_frozen, whose seed and generator are never used for the stand-in counts",
            "an authorized probe or a renewal measurement",
            "the operator's renewal decision, which remains undecided",
            "safety of building the split: the guard stops accidents, not intent",
        ],
        "problems": problems,
    }


def guard_gb_probe_rehearsal(root: Path) -> dict[str, Any]:
    rehearsal = _json(root, LEAK_REHEARSAL_REL)
    auth = rehearsal.get("authorization_cases", [])
    refusals = rehearsal.get("refusals_before_the_split_is_built", [])
    facts = {
        "test_frozen_built": rehearsal.get("test_frozen_built"),
        "model_calls": rehearsal.get("model_calls"),
        "all_held": rehearsal.get("all_held"),
        "stand_in_says_about_test_frozen": rehearsal.get("stand_in", {}).get(
            "says_about_test_frozen"
        ),
        "real_generator_was_asked_for": rehearsal.get("real_generator_was_asked_for"),
        "authorization_cases": len(auth),
        "authorization_cases_held": sum(row.get("held") is True for row in auth),
        "refusals_before_the_split_is_built": len(refusals),
        "refusals_held": sum(row.get("held") is True for row in refusals),
        "stand_in_builds": rehearsal.get("stand_in_builds"),
    }
    problems = []
    if rehearsal.get("test_frozen_built") is not False:
        problems.append(f"{LEAK_REHEARSAL_REL}: it no longer says test_frozen was not built")
    if rehearsal.get("stand_in", {}).get("says_about_test_frozen") != "nothing":
        problems.append(f"{LEAK_REHEARSAL_REL}: its stand-in boundary changed")
    if rehearsal.get("all_held") is not True:
        problems.append(f"{LEAK_REHEARSAL_REL}: an expectation of the rehearsal is not held")
    if len(auth) != facts["authorization_cases_held"]:
        problems.append(f"{LEAK_REHEARSAL_REL}: an authorization case is not held")
    if len(refusals) != facts["refusals_held"]:
        problems.append(f"{LEAK_REHEARSAL_REL}: a pre-build refusal is not held")
    return {
        "class": "stand_in_exercise",
        "labelled_files": [LEAK_REHEARSAL_REL],
        "production_evidence": False,
        "production_counterpart": _gb_counterpart(),
        "facts": facts,
        "not_evidence_of": [
            "test_frozen counts, timing, gate outcome or item content",
            "an authorized access to the real split",
            "proof that the committed evidence is current or reproducible",
            "protection against intentional evasion of the guard",
        ],
        "problems": problems,
    }


def frozen_guard_controls(root: Path) -> dict[str, Any]:
    controls = _json(root, FROZEN_GUARD_REL)
    facts = {
        "test_frozen_built": controls.get("test_frozen_built"),
        "says_about_test_frozen": controls.get("says_about_test_frozen"),
        "accesses_issued_from_the_tree": controls.get("accesses_issued_from_the_tree"),
        "controls": controls.get("n_controls"),
        "controls_held": controls.get("n_held"),
        "all_held": controls.get("all_held"),
        "not_covered": controls.get("not_covered"),
    }
    problems = []
    if controls.get("test_frozen_built") is not False:
        problems.append(f"{FROZEN_GUARD_REL}: it no longer says test_frozen was not built")
    if controls.get("all_held") is not True or controls.get("n_controls") != controls.get("n_held"):
        problems.append(f"{FROZEN_GUARD_REL}: a negative guard control is not held")
    if controls.get("accesses_issued_from_the_tree") != 0:
        problems.append(
            f"{FROZEN_GUARD_REL}: an access was issued from the tree during the controls"
        )
    return {
        "class": "scripted_control",
        "labelled_files": [FROZEN_GUARD_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": "DECISIONS.md",
            "command": (
                "the operator writes a standing grant in a dated entry after deciding the "
                "renewal record; no control artifact can write or substitute for it"
            ),
            "in_the_tree": False,
            "can_exist_when": "the operator alone writes the grant; even then these controls remain negative tests",
        },
        "facts": facts,
        "not_evidence_of": [
            "any item or count of test_frozen",
            "a standing operator authorization",
            "security against a caller that patches the guard, a limit the artifact itself states",
            "the authorized probe path on the real split, which has never run",
        ],
        "problems": problems,
    }


def reproducibility_boundary_controls(root: Path) -> dict[str, Any]:
    boundary = _json(root, REPRO_BOUNDARY_REL)
    generation = boundary.get("generation", {})
    gb = boundary.get("leak_guard_g_b", {})
    rfb = boundary.get("rfb_guard_g_a", {})
    validation = boundary.get("static_control_validation", {})
    facts = {
        "generation": generation,
        "gb_evidence_class": gb.get("evidence_class"),
        "gb_freshness_state": gb.get("freshness", {}).get("state"),
        "gb_usable_at_freeze": gb.get("freshness", {}).get("usable_at_freeze"),
        "gb_standing_grants": gb.get("standing_leak_probe_grants"),
        "rfb_evidence_class": rfb.get("evidence_class"),
        "static_controls": len(validation.get("checks", [])),
        "static_controls_all_passed": validation.get("all_passed"),
    }
    problems = []
    for key in (
        "live_rfb_comparison_run",
        "leak_probe_run",
        "test_frozen_items_built",
        "model_calls",
    ):
        if generation.get(key) is not False:
            problems.append(f"{REPRO_BOUNDARY_REL}: generation no longer denies {key}")
    if validation.get("all_passed") is not True:
        problems.append(f"{REPRO_BOUNDARY_REL}: a static non-automation control does not pass")
    if gb.get("evidence_class") != "adopted_stale_unusable_at_freeze":
        problems.append(f"{REPRO_BOUNDARY_REL}: the Guard G-b evidence class changed")
    if gb.get("standing_leak_probe_grants") != []:
        problems.append(f"{REPRO_BOUNDARY_REL}: a standing leak-probe grant is visible")
    return {
        "class": "offline_check",
        "labelled_files": [REPRO_BOUNDARY_REL],
        "production_evidence": False,
        "production_counterpart": {
            "path": "data/manifests/rfb_diff_fuzz_receipt.json and the Guard G-b evidence pair",
            "command": (
                "the separate operator-controlled RFB receipt runbook and the operator-authorized "
                "Guard G-b probe runbook; this static boundary executes neither"
            ),
            "in_the_tree": False,
            "can_exist_when": (
                "each owning measurement is lawfully run and committed under its own operator "
                "authority; even then this artifact remains a boundary reader"
            ),
        },
        "facts": facts,
        "not_evidence_of": [
            "a live RFB comparison run during generation",
            "a leak probe, a test_frozen build, or a current Guard G-b measurement",
            "operator permission: a passing static control is only a non-automation boundary",
            "freedom from automation hidden in Make variables or included files, which the conservative scan cannot parse",
        ],
        "problems": problems,
    }


RECORDS = {
    "regeneration_only_exercise": regeneration_only,
    "review_kind_plantings": review_kind,
    "review_gate_scripted_cases": review_gate_controls,
    "planalto_offline_check": planalto_offline,
    "source_archive_live_recheck": source_archive_live,
    "closure_controls": closure_controls,
    "named_defect_wave9_incomplete_journal": named_defect_incomplete_journal,
    "reviewer_answer_intake": reviewer_answer_intake,
    "evidence_completion_matrix": evidence_completion_matrix,
    "operator_evidence_execution_matrix": operator_evidence_execution_matrix,
    "operator_evidence_endgame": operator_evidence_endgame,
    "operator_evidence_reversal_atlas": operator_evidence_reversal_atlas,
    "validation_receipt_portability": validation_receipt_portability,
    "owner_operator_prerequisites": owner_operator_prerequisites,
    "named_defect_wave10_resumed_journal": named_defect_resumed_journal,
    "named_defect_wave15_baseline_failure": named_defect_wave15_baseline_failure,
    "guard_gb_adopted_evidence": guard_gb_adopted_evidence,
    "guard_gb_renewal_design": guard_gb_renewal_design,
    "guard_gb_probe_rehearsal": guard_gb_probe_rehearsal,
    "frozen_guard_controls": frozen_guard_controls,
    "reproducibility_boundary_controls": reproducibility_boundary_controls,
    "statute_report_withdrawals": statute_report_withdrawals,
}


# --- who reads a labelled file ------------------------------------------------------------


def _probe_paths(node: Any, found: set[str]) -> set[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("path", "glob") and isinstance(value, str):
                found.add(value)
            else:
                _probe_paths(value, found)
    elif isinstance(node, list):
        for item in node:
            _probe_paths(item, found)
    return found


def gates_reading(root: Path, labelled: dict[str, str]) -> tuple[list[dict], list[str]]:
    rows, problems = [], []
    for gate in _json(root, SPEC_REL)["gates"]:
        for path in sorted(_probe_paths(gate.get("probe"), set()) & set(labelled)):
            why = GATES_ALLOWED.get(path, {}).get(gate["id"])
            rows.append(
                {
                    "gate": gate["id"],
                    "kind": gate["kind"],
                    "owner": gate["owner"],
                    "reads": path,
                    "record": labelled[path],
                    "allowed_because": why,
                }
            )
            if why is None:
                problems.append(
                    f"closure gate {gate['id']} would close on {path}, which is labelled "
                    f"{labelled[path]} and is not production evidence"
                )
    return rows, problems


def paper_reading(root: Path, labelled: dict[str, str]) -> tuple[list[dict], list[str]]:
    rows, problems = [], []
    for rel in PAPER_FILES:
        text = (root / rel).read_text(encoding="utf-8")
        for path in sorted(p for p in labelled if p in text):
            stigma = PAPER_ALLOWED_STATUS_CITATIONS.get((rel, path), ())
            allowed = bool(stigma) and all(phrase in text for phrase in stigma)
            rows.append(
                {
                    "file": rel,
                    "reads": path,
                    "record": labelled[path],
                    "status_citation_only": allowed,
                }
            )
            if not allowed:
                problems.append(
                    f"{rel} names {path}, which is labelled {labelled[path]} and is not "
                    "production evidence; a paper value is not read from it"
                )
    return rows, problems


def unlabelled_with_a_marker(root: Path, labelled: dict[str, str]) -> list[dict]:
    """Records under data/manifests whose own first-level text carries a marker word.

    A list, not a label: this file has read only the records under `records`. A file here says
    of itself that it is planted, scripted, rehearsed or one run, and nothing in this file
    holds a reader to that.
    """
    rows = []
    own = {OUT_REL}
    for path in sorted(root.glob(SWEEP_GLOB)):
        rel = path.relative_to(root).as_posix()
        if rel in labelled or rel in own:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        text = " ".join(
            f"{key} {value}" if isinstance(value, str) else key for key, value in data.items()
        ).lower()
        found = [m for m in MARKERS if m in text]
        if found:
            rows.append({"path": rel, "markers": found})
    return rows


# --- claims -------------------------------------------------------------------------------


def claims(records: dict[str, dict]) -> dict[str, dict]:
    regen = records["regeneration_only_exercise"]["facts"]
    kind = records["review_kind_plantings"]["facts"]
    planalto = records["planalto_offline_check"]["facts"]["sets"]
    source = records["source_archive_live_recheck"]["facts"]
    closure = records["closure_controls"]["facts"]
    named = records["named_defect_wave9_incomplete_journal"]["facts"]
    intake = records["reviewer_answer_intake"]["facts"]
    repeat = kind["repeat"]
    named_complete = bool(named["end_event"]) and named["run_adoption_record_in_the_tree"]
    if named["end_event"] is None:
        named_reason = "the committed wave-9 journal has no end row"
    elif not named["run_adoption_record_in_the_tree"]:
        named_reason = f"no {NAMED_RUN_RECORD_REL} is in the tree"
    else:
        named_reason = None
    out = {
        "named_defect_matrix_adopted_from_the_completed_wave9_journal": (
            named_complete,
            named_reason or "the completed journal is adopted",
        ),
        "regeneration_only_recheck_of_the_committed_report_exists": (
            regen["the_tree_holds_a_recheck_file"]
            and bool(
                regen["mutants_the_committed_report_lists_as_killed_only_by_a_regeneration_gate"]
            )
            and not records["regeneration_only_exercise"]["problems"],
            f"no file {RECHECK_REL} that is of the committed report",
        ),
        "professional_review_response_exists": (
            kind["reviewer_response_files_in_the_tree"] > 0,
            f"no file matches {REVIEW_GLOB}",
        ),
        "tax_professional_answer_recorded": (
            bool(intake["answer_ledger_records"])
            and not intake["ledger_problems"]
            and intake["answers_in_the_consequence_engine"] == intake["answer_ledger_records"],
            f"no answer is recorded in {REVIEWER_LEDGER_REL}; no professional has been asked",
        ),
        "review_kind_plantings_repeated_with_the_same_rows": (
            bool(repeat)
            and repeat["every_row_is_the_committed_record's"] is True
            and repeat["the_repeat_is_of_the_committed_record"],
            f"no {REPEAT_REL} of the committed record with every row equal",
        ),
        "review_kind_repeat_is_of_the_planted_files_as_they_are": (
            bool(repeat)
            and repeat["the_planted_files_are_as_the_repeat_ran_them"]
            and repeat["the_test_files_are_as_the_repeat_ran_them"]
            and repeat["the_repeat_is_of_the_committed_record"],
            "no repeat, or a planted file, a test file or the record changed after it",
        ),
        "planalto_pages_compared_with_a_raw_cache_in_a_clean_checkout": (
            all(
                s["cached_pages_a_clean_checkout_compares"] not in (0, None)
                for s in planalto.values()
            ),
            "the raw caches are ignored by git, so a clean checkout compares no cached page",
        ),
        "planalto_live_recheck_complete_on_two_days": (
            all(len(s["days_with_a_complete_live_run"]) >= 2 for s in planalto.values()),
            "a set has complete live runs on fewer than two days",
        ),
        "source_archive_live_recheck_complete_twice": (
            source["runs_complete"] >= 2 and source["the_receipt_is_the_last_complete_run"],
            "fewer than two complete runs are in the log",
        ),
        "source_archive_live_recheck_complete_on_two_days": (
            len(source["days_with_a_complete_run"]) >= 2,
            "the complete runs of the log are of fewer than two days",
        ),
        "source_archive_live_recheck_independent": (
            source["a_row_names_the_machine"] and source["runs_complete"] >= 2,
            "no row of the log names a machine, so two runs cannot be told from one place",
        ),
        "closure_gate_signed_by_the_operator": (
            closure["standing_signatures_in_the_committed_matrix"] > 0,
            "the committed matrix holds no standing signature",
        ),
    }
    return {
        name: {"holds": bool(holds), "if_not_because": None if holds else why}
        for name, (holds, why) in out.items()
    }


# --- build --------------------------------------------------------------------------------


def build(root: Path = ROOT) -> dict[str, Any]:
    records = {name: make(root) for name, make in RECORDS.items()}
    labelled = {path: name for name, record in records.items() for path in record["labelled_files"]}
    gate_rows, gate_problems = gates_reading(root, labelled)
    paper_rows, paper_problems = paper_reading(root, labelled)
    problems = [p for record in records.values() for p in record["problems"]]
    problems += gate_problems + paper_problems
    for name, record in records.items():
        if record["class"] not in CLASSES:
            problems.append(f"{name}: class {record['class']} is not one of this file's")
        if record["production_evidence"] is not False:
            problems.append(f"{name}: a label here never says production evidence")
    return {
        "schema_version": 1,
        "what": (
            "Which committed records are a stand-in, a planting record, a scripted control, an "
            "offline check or a live recheck, the facts in each that make it so, and what "
            "each is not evidence of. Rebuilt from committed files; no run is repeated, no "
            "model is called, nothing is fetched and no test_frozen item is built. Not a "
            "result, and no label here makes a record more than it was."
        ),
        "written_by": "scripts/evidence_provenance.py",
        "decision": "DECISIONS.md D153",
        "production_evidence_means": PRODUCTION_MEANS,
        "classes": CLASSES,
        "n_records": len(records),
        "n_records_that_are_production_evidence": sum(
            r["production_evidence"] is True for r in records.values()
        ),
        "records": records,
        "claims": claims(records),
        "closure_gates_whose_probe_reads_a_labelled_file": gate_rows,
        "paper_files_that_name_a_labelled_file": paper_rows,
        "not_labelled_here": {
            "what": (
                "records under data/manifests whose own first-level text says planted, "
                "scripted, rehearsed, synthetic, simulated, scratch, stand-in, in memory or "
                "one run, and that this file has not read. A list and not a label: nothing "
                "here says what they are or holds a reader to what they say of themselves"
            ),
            "markers": list(MARKERS),
            "files": unlabelled_with_a_marker(root, labelled),
        },
        "problems": problems,
    }


def doc_block(manifest: dict[str, Any]) -> str:
    lines = [
        BEGIN,
        "",
        "Generated by `make evidence-provenance` from `data/manifests/evidence_provenance.json`; "
        "do not edit between the markers.",
        "",
        "| Record | Class | Labelled files | Production evidence | What would be | In the tree |",
        "|---|---|---|---|---|---|",
    ]
    for name, record in manifest["records"].items():
        counterpart = record["production_counterpart"]
        files = ", ".join(f"`{p}`" for p in record["labelled_files"])
        lines.append(
            f"| `{name}` | `{record['class']}` | {files} | "
            f"{'yes' if record['production_evidence'] else 'no'} | {counterpart['command']} | "
            f"{'yes' if counterpart['in_the_tree'] else 'no'} |"
        )
    lines += ["", "What each is not evidence of:", ""]
    for name, record in manifest["records"].items():
        for item in record["not_evidence_of"]:
            lines.append(f"- `{name}`: {item}")
    lines += ["", "| Claim | Holds on the committed files | If not, because |", "|---|---|---|"]
    for name, claim in manifest["claims"].items():
        lines.append(
            f"| `{name}` | {'yes' if claim['holds'] else 'no'} | {claim['if_not_because'] or ''} |"
        )
    lines += ["", "Closure gates whose probe reads a labelled file:", ""]
    for row in manifest["closure_gates_whose_probe_reads_a_labelled_file"]:
        lines.append(
            f"- `{row['gate']}` reads `{row['reads']}`: "
            f"{row['allowed_because'] or 'REFUSED, not on the list of gates allowed'}"
        )
    if not manifest["closure_gates_whose_probe_reads_a_labelled_file"]:
        lines.append("- none")
    lines += ["", "Paper files that name a labelled file:", ""]
    for row in manifest["paper_files_that_name_a_labelled_file"]:
        disposition = (
            "negative status citation only, not a value source"
            if row.get("status_citation_only")
            else "REFUSED"
        )
        lines.append(f"- `{row['file']}` names `{row['reads']}`: {disposition}")
    if not manifest["paper_files_that_name_a_labelled_file"]:
        lines.append("- none")
    lines += ["", "Records that carry a marker word and are not labelled here (a list only):", ""]
    for row in manifest["not_labelled_here"]["files"]:
        lines.append(f"- `{row['path']}`: {', '.join(row['markers'])}")
    lines += ["", "Problems:", ""]
    lines += [f"- {p}" for p in manifest["problems"]] or ["- none"]
    lines += ["", END]
    return "\n".join(lines)


def doc_with(block: str, text: str) -> str:
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) > text.index(END):
        raise SystemExit(f"{DOC_REL} does not hold one generated block")
    return text[: text.index(BEGIN)] + block + text[text.index(END) + len(END) :]


def differences(root: Path = ROOT) -> list[str]:
    manifest = build(root)
    out = []
    path, doc = root / OUT_REL, root / DOC_REL
    if not path.exists() or path.read_text(encoding="utf-8") != render(manifest):
        out.append(f"{OUT_REL} is not what this tree gives; run make evidence-provenance")
    if not doc.exists() or doc.read_text(encoding="utf-8") != doc_with(
        doc_block(manifest), doc.read_text(encoding="utf-8")
    ):
        out.append(f"the generated block of {DOC_REL} is not what this tree gives")
    return out + manifest["problems"]


# --- refusals -----------------------------------------------------------------------------


def require_production(rel: str, root: Path = ROOT) -> tuple[int, str]:
    manifest = build(root)
    rel = Path(rel).as_posix()
    for name, record in manifest["records"].items():
        if rel in record["labelled_files"]:
            if record["production_evidence"] is True and not record["problems"]:
                return 0, f"{rel}: production evidence ({name})"
            not_of = "; ".join(record["not_evidence_of"])
            return 2, (
                f"REFUSED: {rel} is labelled {record['class']} ({name}) and is not production "
                f"evidence. It is not evidence of: {not_of}. What would be: "
                f"{record['production_counterpart']['command']}"
            )
    return 3, (
        f"REFUSED: {rel} is not labelled by {OUT_REL}; this file says nothing about it, and "
        "that is not a statement that it is production evidence"
    )


def require_claim(name: str, root: Path = ROOT) -> tuple[int, str]:
    stated = build(root)["claims"]
    if name not in stated:
        return 3, f"REFUSED: {name} is not a claim this file states; it states {sorted(stated)}"
    if stated[name]["holds"]:
        return 0, f"{name}: holds on the committed files"
    return 2, f"REFUSED: {name} does not hold: {stated[name]['if_not_because']}"


# --- the repeat of the reviewer-kind plantings ---------------------------------------------

ROW_KEYS = (
    "older_review_tests_fail",
    "older_review_tests_failing",
    "reviewer_kind_tests_fail",
    "reviewer_kind_tests_failing",
)


def repeat_record(committed: dict, again: dict, root: Path, git: dict, sha: str) -> dict:
    """What a second run of the plantings gave, set against the committed record."""
    first = {row["id"]: row for row in committed["plantings"]}
    second = {row["id"]: row for row in again["plantings"]}
    differing = sorted(
        pid
        for pid in sorted(set(first) | set(second))
        if pid not in first
        or pid not in second
        or any(first[pid][k] != second[pid][k] for k in ROW_KEYS)
    )
    planted = sorted({row["file"] for row in again["plantings"]})
    return {
        "what": (
            "One more run of scripts/review_kind_plantings.py in a temporary copy of the tree, "
            "set against the committed record row by row. The committed record is not "
            "rewritten. Evidence about the tests on one machine and none about the gold: no "
            "reviewer has answered."
        ),
        "written_by": "scripts/evidence_provenance.py repeat-review-kind",
        "run_on": git,
        "python": platform.python_version(),
        "committed_record": PLANTINGS_REL,
        "committed_record_sha256": sha,
        "plantings_sha256": again["plantings_sha256"],
        "plantings_are_the_committed_record's": (
            again["plantings_sha256"] == committed["plantings_sha256"]
        ),
        "test_file_sha256": again["test_file_sha256"],
        "source_file_sha256": {rel: _sha(root / rel) for rel in planted},
        "copy_passes_before_any_planting": again["copy_passes_before_any_planting"],
        "n_plantings": again["n_plantings"],
        "rows_compared_on": list(ROW_KEYS),
        "rows_that_differ": differing,
        "every_row_is_the_committed_record's": not differing
        and again["plantings_sha256"] == committed["plantings_sha256"],
        "caught_by_neither": again["caught_by_neither"],
    }


def _git_state(root: Path) -> dict:
    def run(*argv: str) -> str:
        return subprocess.run(
            ["git", *argv], cwd=root, capture_output=True, text=True, check=True
        ).stdout

    return {
        "commit": run("rev-parse", "HEAD").strip(),
        "tracked_files_changed": sorted(
            line[3:] for line in run("status", "--porcelain", "-uno").splitlines()
        ),
    }


def repeat_review_kind(root: Path = ROOT) -> int:
    module = _plantings_module(root)
    committed = _json(root, PLANTINGS_REL)
    git = _git_state(root)
    again = module.build()
    record = repeat_record(committed, again, root, git, _sha(root / PLANTINGS_REL))
    (root / REPEAT_REL).write_text(render(record), encoding="utf-8")
    print(
        json.dumps(
            {k: record[k] for k in ("n_plantings", "rows_that_differ", "caught_by_neither")}
            | {"every_row_is_the_committed_record's": record["every_row_is_the_committed_record's"]}
        )
    )
    return 0 if record["every_row_is_the_committed_record's"] else 1


# --- command line -------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="mode", required=True)
    sub.add_parser("build").add_argument("--write", action="store_true")
    sub.add_parser("status")
    sub.add_parser("require-production").add_argument("path")
    sub.add_parser("require").add_argument("claim")
    sub.add_parser("repeat-review-kind")
    args = ap.parse_args()
    if args.mode == "build":
        if args.write:
            manifest = build()
            (ROOT / OUT_REL).write_text(render(manifest), encoding="utf-8")
            doc = ROOT / DOC_REL
            doc.write_text(
                doc_with(doc_block(manifest), doc.read_text(encoding="utf-8")), encoding="utf-8"
            )
        found = differences()
        for line in found:
            print(line, file=sys.stderr)
        if not found:
            print(
                "evidence-provenance: the labels are what this tree gives; no record labelled "
                "here is production evidence"
            )
        return 1 if found else 0
    if args.mode == "status":
        manifest = build()
        for name, record in manifest["records"].items():
            print(
                f"{name}: {record['class'].upper()}, NOT PRODUCTION EVIDENCE; what would be: "
                f"{record['production_counterpart']['command']}"
            )
        for name, claim in manifest["claims"].items():
            print(f"claim {name}: {'holds' if claim['holds'] else 'does not hold'}")
        for line in manifest["problems"]:
            print(f"problem: {line}", file=sys.stderr)
        return 1 if manifest["problems"] else 0
    if args.mode == "repeat-review-kind":
        return repeat_review_kind()
    code, line = (
        require_production(args.path)
        if args.mode == "require-production"
        else require_claim(args.claim)
    )
    print(line, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
