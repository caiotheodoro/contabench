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


def _load_adoption_script(root: Path = ROOT):
    spec = importlib.util.spec_from_file_location(
        "statute_report_adoption_for_rerun_readiness", root / "scripts/statute_report_adoption.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


sra = _load_adoption_script()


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


def adoption_ladder(adoption: dict[str, Any]) -> list[dict[str, Any]]:
    """The adoption classes in the script's own strength order, with no acceptance choice."""
    actual = adoption.get("evidence_class")
    rows = []
    for index, cls in enumerate(sra.CLASSES, start=1):
        if cls == "identical":
            byte_meaning = "strict byte identity of every hashed suite file"
        elif cls == "identical_but_for_files_never_run":
            byte_meaning = "byte-fresh only under the never-run-file exception of D105"
        else:
            byte_meaning = "not byte identity"
        rows.append(
            {
                "class": cls,
                "strength_order_strongest_first": index,
                "meaning": sra.CLASS_MEANS[cls],
                "byte_freshness_meaning": byte_meaning,
                "is_the_exact_class_on_this_tree": actual == cls,
                "the_class_on_this_tree_is_at_least_this": sra.at_least(actual, cls),
                "is_an_owner_acceptance_choice": False,
            }
        )
    return rows


def measurement_adoption_owner_semantics() -> dict[str, Any]:
    """Four questions this package keeps separate; none is decided for the owner."""
    return {
        "independent_questions": [
            {
                "question": "measurement_completion",
                "asked_of": "the statute_mutants.py process and its report rows",
                "means": (
                    "exit status zero means the measurement process completed and wrote a report; "
                    "it does not mean every mutant was killed"
                ),
            },
            {
                "question": "measurement_outcome",
                "asked_of": "the rows of that report",
                "means": (
                    "survivors and control failures are measurement outcomes to publish, including "
                    "when unflattering; they are not process failure and not owner acceptance"
                ),
            },
            {
                "question": "suite_currency_and_adoption",
                "asked_of": "freshness and adoption artifacts on a later tree",
                "means": (
                    "byte identity, byte-fresh exceptions and content support describe whether and "
                    "how an old measurement still applies to different suite bytes"
                ),
            },
            {
                "question": "owner_acceptance",
                "asked_of": "the open owner gate",
                "means": (
                    "which currency class, outcome and enforcement rule is enough for integration, "
                    "validation, merge, tag or paper use"
                ),
            },
        ],
        "non_implications": [
            "a completed run does not imply an all-killed report",
            "an all-killed report does not imply byte identity on a later tree",
            "byte identity does not imply the owner accepts the evidence",
            "kills_supported does not imply a test was run for the adoption reading",
            "a byte-fresh adoption check does not imply that survivors are absent",
            "a survivor-free report does not imply that a moved tree has no survivor",
            "a control list of one run does not imply the control list is stable after tests move",
        ],
    }


def integration_quotation_before_fresh_full_run(
    report: dict[str, Any], freshness: dict[str, Any], adoption: dict[str, Any], n_mutants: int
) -> dict[str, Any]:
    """The conservative quotation boundary integration can use before a fresh full run.

    This is not the owner's sufficiency policy. When the adoption record is byte-fresh the
    boundary is disclosed as non-operative rather than silently continuing to call byte-fresh
    evidence a behind content reading.
    """
    run_on = report.get("run_on") or {}
    commit = run_on.get("commit")
    survivors = report.get("survivors") or []
    control_count = len(report.get("control_failures_not_counted_as_kills", []))
    hash_state = adoption.get("hash_state")
    evidence_class = adoption.get("evidence_class")
    differing_files = adoption.get("files_that_differ", [])
    differing = len(differing_files)
    byte_fresh = evidence_class in {"identical", "identical_but_for_files_never_run"}
    never_run_exception = evidence_class == "identical_but_for_files_never_run"
    report_scope = (
        f"The committed statute-mutant report records one control measurement plus one run of "
        f"each of the {n_mutants} planted statutory mutants on commit {commit}; it lists "
        f"{len(survivors)} survivors and {control_count} control failures not counted as kills."
    )
    if byte_fresh:
        if never_run_exception:
            byte_scope = (
                "byte-fresh under the D105 exception: the only differing hashed files are test "
                "files the run deselected as a whole"
            )
        else:
            byte_scope = "byte-identical for every hashed suite file"
        current_state = (
            f"On the tree this artifact describes, the hash state is `{hash_state}` and the adoption "
            f"class is `{evidence_class}`; that class is {byte_scope}. It is still an adoption "
            "reading of the committed report bytes, not a new mutant run, pytest process or owner "
            "acceptance decision."
        )
        content_statement = (
            "Every row classified as supported still names at least one behaviour test in a file "
            "that did not move, and the byte-fresh adoption class is stronger than the weaker "
            "kills_supported content reading. It does not decide owner acceptance and does not "
            "compare scripts, data files or documents outside the report hash."
        )
        content_may = "the byte-fresh adoption reading and its exact hash scope"
        if differing:
            differing_statement = (
                f"The adoption record lists {differing} hashed suite files that differ from the run, "
                "all under the never-run-file exception it records; scripts, data files and documents "
                "tests read remain outside that hash scope."
            )
            differing_may = "the exact D105 exception and the boundary of the hash scope"
        else:
            differing_statement = (
                "The adoption record lists no hashed suite file differing from the run; scripts, "
                "data files and documents tests read remain outside that hash scope."
            )
            differing_may = "the absence of a hashed-suite difference and the boundary of the hash scope"
        open_residual_statement = (
            "A fresh full control-plus-every-mutant report exists on the commit named in the report "
            "and the hashed suite is byte-fresh under the class the adoption record names; the "
            "owner's adoption policy remains open, and scripts, data files, documents and later "
            "suite changes remain outside or ahead of that byte reading."
        )
        residual_may = "the artifact-backed freshness state and the open owner-policy residual"
        operative = False
        operative_reason = (
            "not operative as a before-fresh-run limitation on this tree because the adoption "
            f"class is `{evidence_class}`; the owner-policy and unhashed-input limits remain"
        )
    else:
        current_state = (
            f"On the tree this artifact describes, the hash state is `{hash_state}` and the adoption "
            f"class is `{evidence_class}`; `{evidence_class}` is a content reading, not a mutant run "
            f"of this tree."
        )
        content_statement = (
            "Every row classified as supported still names at least one behaviour test in "
            "a file that did not move; this is weaker than byte identity and does not "
            "reverify survivors or the control list."
        )
        content_may = "a bounded content reading of killed rows while the exact class is kills_supported"
        differing_statement = (
            f"The adoption record lists {differing} hashed suite files that differ from "
            "the run; scripts, data files and documents tests read remain outside that "
            "hash scope."
        )
        differing_may = "the size and boundary of the freshness gap"
        open_residual_statement = (
            "Statute-mutant evidence remains behind byte identity, the owner's adoption "
            "policy is open, and a fresh full control-plus-every-mutant run is still missing."
        )
        residual_may = "the honest integration residual"
        operative = True
        operative_reason = (
            "operative on this tree because the adoption record is not byte-fresh"
        )
    return {
        "applies_until": (
            "a fresh full control-plus-every-mutant run of the integration or owner target commit "
            "is completed, committed, refreshed and read under the post-run protocol"
        ),
        "operative_on_this_tree": operative,
        "why_operative_on_this_tree": operative_reason,
        "status": "conservative semantic boundary; not an owner acceptance policy",
        "artifact_backed_state_integration_may_quote": [
            {
                "key": "committed_report_scope",
                "statement": report_scope,
                "must_cite": [REPORT_REL],
                "may_carry": "the historical measurement on the commit named in the report",
                "must_not_imply": "that the measurement is of the integration tree now being described",
            },
            {
                "key": "current_currency_state",
                "statement": current_state,
                "must_cite": [FRESHNESS_REL, ADOPTION_REL],
                "may_carry": "the present artifact-backed freshness and adoption state as a limitation",
                "must_not_imply": "that a mutant was planted or a pytest process ran for this reading",
            },
            {
                "key": "content_support",
                "statement": content_statement,
                "must_cite": [ADOPTION_REL],
                "may_carry": content_may,
                "must_not_imply": "owner acceptance, current-tree mutation coverage or stability of controls",
            },
            {
                "key": "differing_suite_files",
                "statement": differing_statement,
                "must_cite": [ADOPTION_REL],
                "may_carry": differing_may,
                "must_not_imply": "that the unhashed inputs were compared or are unchanged",
            },
            {
                "key": "open_residual",
                "statement": open_residual_statement,
                "must_cite": [FRESHNESS_REL, ADOPTION_REL, "docs/CLOSURE_MATRIX.md"],
                "may_carry": residual_may,
                "must_not_imply": "closure of issue 21 or of verifier-statute-report-fresh",
            },
        ],
        "misleading_or_forbidden_before_a_fresh_full_run": [
            {
                "wording": "the mutants are killed on this tree, this head or this integration",
                "why": "the rows are measurements of the report's run commit and hash scope, not an unqualified validation of every file in a later tree",
            },
            {
                "wording": "the report is current, byte-identical or identical on this tree",
                "why": "before a byte-fresh adoption record this wording is forbidden; afterward only the exact scoped class the record carries may be quoted",
            },
            {
                "wording": "there are no survivors on this tree",
                "why": "an empty survivor list is a row outcome of the report's commit and hash scope, not proof about unhashed or later files",
            },
            {
                "wording": "the control list is stable or current",
                "why": "new or changed tests can enter the control list and scripts, data files or documents are outside the hash scope",
            },
            {
                "wording": "mutation testing validates this integration or suite",
                "why": "mutation rows are scoped evidence, are outside make validate, and are not owner acceptance",
            },
            {
                "wording": "issue 21 or the owner policy is satisfied",
                "why": "the gate is open and no adoption class is selected",
            },
            {
                "wording": "kills_supported is equivalent to rerunning the full matrix",
                "why": "the reading plants no mutant, starts no pytest process and writes no report rows",
            },
        ],
        "minimum_non_misleading_qualifications": [
            "name the report's run commit whenever row outcomes are quoted",
            "name the hash state and exact adoption class beside any use of the evidence",
            "say that the adoption reading ran no mutant and no pytest process",
            "separate a completed measurement from the outcome of its rows",
            "separate artifact currency checks from mutation evidence",
            "do not omit survivors or control failures when summarizing the report outcome",
        ],
        "contexts": [
            {
                "context": "integration status or merge notes",
                "may_quote": "the artifact-backed state as provenance, limitation or residual",
                "may_not_quote_as": "validation, mutation evidence of the merged tree or gate closure",
            },
            {
                "context": "validation or CI notes",
                "may_quote": "whether currency/comparison checks passed, exactly as checks of artifacts",
                "may_not_quote_as": "a full mutant run or evidence that any mutant outcome moved",
            },
            {
                "context": "paper scaffold or public prose",
                "may_quote": "the historical report and the present freshness/adoption state with its exact byte scope",
                "may_not_quote_as": "unscoped current mutation robustness, submission evidence or a claim of owner approval",
            },
            {
                "context": "closure, tag or signoff discussion",
                "may_quote": "that the owner gate is open and what evidence is missing",
                "may_not_quote_as": "a signature, waiver, closure or satisfaction of the gate",
            },
        ],
    }

def owner_policy_package() -> dict[str, Any]:
    """Decision axes and costs for the owner packet; every option is undecided."""
    return {
        "gate": GATE,
        "owner": "owner",
        "state": "open",
        "no_option_is_recommended_or_in_force": True,
        "decision_axes_none_decided": [
            {
                "axis": "adoption_floor_for_evidence_quotation",
                "question": "which adoption class a quotation as mutant evidence must have",
                "options": [
                    {
                        "id": "strict_identical_only",
                        "means": "only identical may be quoted as evidence of the suite",
                        "cost_or_consequence": "nearly every test-adding merge owes a fresh full run before such a quotation",
                        "leaves_open": "whether formatting-only differences need relief",
                    },
                    {
                        "id": "byte_fresh_exception",
                        "means": "identical or the D105 never-run-file exception is enough",
                        "cost_or_consequence": "the exception must remain tightly machine-checked",
                        "leaves_open": "whether a file never run on a mutant can still affect collection or fixtures",
                    },
                    {
                        "id": "equivalent_or_better",
                        "means": "formatting-only syntax-tree equality may also count",
                        "cost_or_consequence": "the syntax-tree limits must be disclosed and controlled",
                        "leaves_open": "tests that read source text, line numbers or comments",
                    },
                    {
                        "id": "kills_supported_or_better",
                        "means": "standing killed rows may be quoted while survivors are not reverified",
                        "cost_or_consequence": "integration can quote weaker evidence without a fresh matrix, but never as byte identity",
                        "leaves_open": "control-list drift, survivor drift and added-test drift",
                    },
                    {
                        "id": "limitations_only_until_fresh",
                        "means": "before a fresh run, integration may quote only the gap and the historical report",
                        "cost_or_consequence": "the tree carries less positive evidence but the least risk of overclaiming",
                        "leaves_open": "whether the owner accepts a lower floor later for a named use",
                    },
                ],
            },
            {
                "axis": "measurement_outcome_floor",
                "question": "what row outcome a completed full run must have for a named use",
                "options": [
                    {
                        "id": "completed_measurement_any_outcome",
                        "means": "survivors and control failures are publishable negative or limiting outcomes",
                        "cost_or_consequence": "closure cannot claim mutant robustness when rows are unflattering",
                        "leaves_open": "how a paper or tag words a survivor",
                    },
                    {
                        "id": "all_killed_required_for_closure",
                        "means": "a survivor keeps the mutation-evidence gate open even when the run is valid",
                        "cost_or_consequence": "a statutory defect or missing test can block closure until repaired or scoped",
                        "leaves_open": "whether a disclosed survivor can still be a valid negative result",
                    },
                    {
                        "id": "mutant_by_mutant_dispositions",
                        "means": "the owner dispositions individual survivors, control failures or regeneration-only rows",
                        "cost_or_consequence": "finer review cost and more decision surface",
                        "leaves_open": "who may waive a row and under what evidence",
                    },
                ],
            },
            {
                "axis": "integration_use_before_a_fresh_run",
                "question": "what an integration may do with behind/kills_supported evidence",
                "options": [
                    {
                        "id": "quote_limitations_only",
                        "means": "use it only to disclose the residual and historical report",
                        "cost_or_consequence": "integration remains honest but carries a prominent evidence gap",
                        "leaves_open": "whether a later owner floor permits positive quotation",
                    },
                    {
                        "id": "quote_supported_kills_with_qualification",
                        "means": "use the content class as lower-bound evidence with the behind state beside it",
                        "cost_or_consequence": "readers may overrate it unless every qualification survives",
                        "leaves_open": "survivor and control-list drift",
                    },
                    {
                        "id": "forbid_positive_mutant_claims",
                        "means": "no positive mutant evidence is quoted until byte-fresh evidence exists",
                        "cost_or_consequence": "more full runs or delayed integration claims",
                        "leaves_open": "the cost of the matrix and whether it can be made cheaper",
                    },
                ],
            },
            {
                "axis": "validation_and_merge_enforcement",
                "question": "which mechanical gate enforces the chosen policy and where",
                "options": [
                    {
                        "id": "status_only_outside_validate",
                        "means": "keep the adoption checks outside make validate and report state manually",
                        "cost_or_consequence": "the report can fall behind silently in ordinary validation",
                        "leaves_open": "integration discipline remains procedural",
                    },
                    {
                        "id": "currency_check_in_validate",
                        "means": "validate checks only that freshness/adoption artifacts are current readings",
                        "cost_or_consequence": "stale bookkeeping fails, but a behind report still does not",
                        "leaves_open": "the acceptance floor itself",
                    },
                    {
                        "id": "owner_floor_in_validate",
                        "means": "validate requires the owner-selected adoption class",
                        "cost_or_consequence": "ordinary development can be blocked by an expensive full matrix",
                        "leaves_open": "worker cost, timeout and rerun cadence",
                    },
                    {
                        "id": "integration_or_push_gate",
                        "means": "the floor binds integration, push or tag rather than every test run",
                        "cost_or_consequence": "intermediate development is cheaper but integration debt can accumulate",
                        "leaves_open": "which lane is authorized to run the matrix",
                    },
                ],
            },
            {
                "axis": "rerun_trigger_and_cadence",
                "question": "when a fresh full control-plus-every-mutant run is owed",
                "options": [
                    {
                        "id": "before_any_positive_quote",
                        "means": "every positive current-tree mutation claim needs a byte-fresh report of that tree",
                        "cost_or_consequence": "strongest provenance and the highest matrix cost",
                        "leaves_open": "whether negative limitations still may be quoted",
                    },
                    {
                        "id": "before_integration_and_before_tag",
                        "means": "integration heads and the tag target need fresh runs, ordinary lane commits do not",
                        "cost_or_consequence": "fewer runs but a less granular chain",
                        "leaves_open": "what a merge may say while awaiting the run",
                    },
                    {
                        "id": "before_tag_only",
                        "means": "only the frozen target needs byte-fresh evidence",
                        "cost_or_consequence": "cheapest in runs but weakest during integration review",
                        "leaves_open": "whether papers or merges may quote older content classes",
                    },
                    {
                        "id": "redesign_first",
                        "means": "no cadence is chosen until a cheaper or incremental measurement design is evaluated",
                        "cost_or_consequence": "the policy gate stays open and current evidence remains insufficient for positive claims",
                        "leaves_open": "the correctness of any incremental design",
                    },
                ],
            },
            {
                "axis": "hash_scope_and_uncompared_inputs",
                "question": "how to treat scripts, data files and documents tests read but the report hash excludes",
                "options": [
                    {
                        "id": "accept_documented_scope",
                        "means": "keep the existing suite hash and state the exclusion in every limitation",
                        "cost_or_consequence": "uncompared input movement can affect outcomes outside the evidence",
                        "leaves_open": "whether separate artifact checks are enough",
                    },
                    {
                        "id": "separate_input_evidence",
                        "means": "pair the mutation report with independent gold/statute/generated-input checks",
                        "cost_or_consequence": "more artifacts and a more complex provenance story",
                        "leaves_open": "whether mutation rows themselves remain blind to input movement",
                    },
                    {
                        "id": "expand_mutation_hash_scope",
                        "means": "redesign the report to hash more inputs and rerun the matrix",
                        "cost_or_consequence": "a broader but costlier measurement unit, invalidating old comparability",
                        "leaves_open": "what belongs in the hash and how history is compared",
                    },
                ],
            },
        ],
        "what_an_owner_decision_entry_must_state": [
            "the adoption floor separately for integration quotation, validation or merge enforcement, tag and paper use",
            "whether outcome sufficiency is completion, all-killed or row-by-row disposition",
            "what integration may say before a fresh full control-plus-every-mutant run",
            "the rerun trigger and who is authorized to execute that heavyweight run",
            "whether the D105 never-run exception and syntax-tree equivalence are accepted",
            "how uncompared scripts, data files and documents are controlled",
            "the mechanical gate that enforces the choice and the exact closure signing line",
            "a reversal clause that does not retroactively change evidence already collected",
        ],
        "what_no_owner_entry_can_do": [
            "make the present behind report byte-identical by wording alone",
            "turn kills_supported into a mutant run or a pytest result",
            "erase survivors or control failures already measured",
            "authorize a matrix run merely by writing this packet",
            "close the gate without the evidence its own chosen policy requires",
        ],
    }


def full_run_reading_protocol(n_mutants: int) -> dict[str, Any]:
    """How to read a future full run after completion; quality and acceptance stay separate."""
    return {
        "exact_measurement_unit": (
            f"one control measurement plus one row for each of the {n_mutants} mutants of "
            "scripts/statute_mutants.py, all on one clean target tree"
        ),
        "completion_means": [
            "the script exits zero after writing the report",
            "the report names the target commit and no tracked files changed at start",
            "the rows are exactly the script's mutant ids, once each and in script order",
            "the end-of-run suite comparison did not detect movement during the run",
        ],
        "completion_does_not_mean": [
            "that every mutant was killed",
            "that the control list was empty",
            "that the owner accepts the report",
            "that later suite bytes are covered",
        ],
        "valid_negative_or_limiting_outcomes": [
            "a survivor is a valid measurement outcome and must remain in the report",
            "a control failure is excluded from kills but must remain disclosed",
            "a regeneration-only observation is weaker than a behaviour kill and must not be respelled",
        ],
        "not_a_completed_refresh": [
            "a nonzero exit before report write",
            "a tracked file moving during the run",
            "a partial mutant list, --only, --recheck, --regeneration-only or --summarise invocation",
            "a journal copied from another content-keyed tree",
            "a hand-edited report, freshness file, adoption file or history file",
        ],
        "post_run_reading_order": [
            "first establish completion and target identity",
            "then read survivors, control failures and row-level outcomes without suppressing negatives",
            "then regenerate freshness and adoption and read byte freshness of the new report",
            "then run the report and adoption comparison checks",
            "only then apply the owner's separately chosen acceptance policy",
        ],
        "post_run_word_boundary": (
            "after such a run, integration may call it a full control-plus-every-mutant measurement "
            "of the exact target commit; it still may not call it all-killed unless the rows say so, "
            "and may not call it owner-accepted unless the owner has decided so"
        ),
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
                + ' --jobs 1 --pytest-timeout-seconds 14400'
                + ' --require-validation-receipt --require-heavy-authorization'
                + ("" if fresh else " --require-journal")
                + ' 2>&1 | tee "$attempt.console.log"',
                'rc="${PIPESTATUS[0]}"',
                'printf \'%s\\n\' "$rc" | tee "$attempt.exit-code"',
                "set -e",
                "# Zero means the measurement completed and wrote a report, not that every mutant was killed.",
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
            "execution_role": "initial measurement attempt; use this unless resuming an interrupted same-tree journal",
            "alternative_group": "exactly-one-measurement-path",
            "command": full_run,
            "must_hold_before_full_run": False,
        },
        {
            "id": "full-mutant-run-resume",
            "phase": "measurement",
            "long_running": True,
            "starts_mutants": "the rows absent from the same content-keyed journal, then every row not already there",
            "execution_role": "conditional continuation of an interrupted measurement on the same content-keyed tree; not a second measurement and not a block to run after fresh",
            "alternative_group": "exactly-one-measurement-path",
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
    if adoption.get("evidence_class") in {"identical", "identical_but_for_files_never_run"}:
        mutant_currency_note = "the report is byte-fresh under the adoption class on this tree"
    else:
        mutant_currency_note = "on this tree the report is not byte-fresh"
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
        "adoption_ladder_strongest_first": adoption_ladder(adoption),
        "measurement_adoption_owner_semantics": measurement_adoption_owner_semantics(),
        "integration_quotation_before_fresh_full_run": integration_quotation_before_fresh_full_run(
            report, freshness, adoption, n_mutants
        ),
        "owner_policy_package": owner_policy_package(),
        "full_run_reading_protocol": full_run_reading_protocol(n_mutants),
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
            "measurement_command_choice": {
                "rule": "choose exactly one measurement path for one measurement",
                "initial_path": "full-mutant-run-fresh",
                "conditional_path": (
                    "full-mutant-run-resume only continues an interrupted measurement whose journal "
                    "is the same content-keyed journal of the same tree"
                ),
                "never": (
                    "do not run the fresh and resume blocks as two sequential halves, do not use a "
                    "journal copied across trees, and do not hide or rerun away an interrupted attempt"
                ),
                "fresh_restart_after_interruption": (
                    "allowed only as a new disclosed attempt after preserving the old logs and journal; "
                    "it is not completion of the interrupted measurement"
                ),
            },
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
                "a green exact validation receipt of the target commit exists before the measurement starts",
                f"{sm.HEAVY_ENV} names the target commit exactly as an operational heavyweight authorization",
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
                "does_not_prove": f"that the report is current; {mutant_currency_note}",
            },
            {
                "check": "no_live_statute_mutant_runner",
                "proves": "no live process holds this content key's statute-mutant journal lock in the configured mirror location",
                "does_not_prove": "that no independently improvised runner exists outside the lock discipline, or that a dead process finished a row",
            },
            {
                "check": "exact_validation_receipt_green",
                "proves": "a faithful local receipt records exit status zero for the required validation command of this exact commit and tree",
                "does_not_prove": "that validation of another commit or tree covers this measurement, or that validation is mutation evidence",
            },
            {
                "check": "heavy_authorization_matches_head",
                "proves": f"the operational heavyweight-authorization variable {sm.HEAVY_ENV} names this exact HEAD commit",
                "does_not_prove": "that external heavyweight authorization was actually granted, owner acceptance, scientific adequacy, or permission to bypass validation or the journal controls",
            },
        ],
        "refusal_rules": [
            "do not use --only, --recheck, --regeneration-only or --summarise as a freshness substitute",
            "do not edit a report row, survivor list, control list or suite hash by hand",
            "do not copy a journal across trees; a journal resumes only the content-keyed run that wrote it, and an interrupted run is resumed rather than restarted or hidden",
            "do not start a parallel runner of the same content key while its live-process lock is held, and do not delete a journal or mirror to make a timeout disappear",
            "do not use the resume block without --require-journal or treat its refusal as a measurement outcome; refusal means no lawful same-content resume state was found",
            "do not start the controlled measurement without a green exact validation receipt and explicit heavyweight authorization of the same commit; a precondition refusal is not a measurement outcome",
            "do not delete or rerun away a survivor or control failure because it is unflattering",
            "do not quote kills_supported with wording reserved for identical byte identity",
            "do not run the long block in a dirty tracked tree or before the preflight passes",
        ],
        "limits": [
            "a readiness package only: no mutant was planted and no pytest process was started for it",
            "the exact commands are fixed for Python 3.12, one mutant worker and a 14400-second resource bound for each pytest process; they are not a claim that other environments are invalid",
            "a pytest timeout remains interruption evidence rather than a verdict; lifecycle journal entries and mirrors make it visible but do not create partial mutant rows",
            "validation and heavyweight-authorization preconditions are operational execution controls; they neither validate the mutant outcome nor decide owner acceptance",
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


def _bullets(rows: list[str]) -> str:
    return "\n".join(f"- {row}" for row in rows)


def _owner_axes_table(package: dict[str, Any]) -> str:
    rows = []
    for axis in package["decision_axes_none_decided"]:
        options = "<br>".join(
            f"`{option['id']}` — {option['means']}; cost/consequence: "
            f"{option['cost_or_consequence']}; leaves open: {option['leaves_open']}"
            for option in axis["options"]
        )
        rows.append([axis["axis"], axis["question"], options])
    return _table(["Axis", "Question", "Options; none recommended or in force"], rows)


def render_block(built: dict[str, Any]) -> str:
    inp = built["inputs"]
    state = built["state_on_this_tree"]
    req = built["rerun_required"]
    commands = built["commands"]
    semantics = built["measurement_adoption_owner_semantics"]
    quotation = built["integration_quotation_before_fresh_full_run"]
    owner_package = built["owner_policy_package"]
    protocol = built["full_run_reading_protocol"]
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
        "Run the preparation and preflight blocks from the root of a clean clone of the chosen target commit, in order. Then choose exactly one measurement path: the fresh block for an initial attempt, or the resume block only to continue an interrupted measurement from the same content-keyed journal of the same tree. The fresh and resume blocks are alternatives, not sequential halves. Post-run blocks follow one completed measurement. `bash -n` parses these blocks in the tests, but the package itself executes none of them.",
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
            "### 7. Measurement, adoption and owner acceptance are different questions",
            _table(
                ["Question", "Asked of", "Means"],
                [
                    [row["question"], row["asked_of"], row["means"]]
                    for row in semantics["independent_questions"]
                ],
            ),
            "Non-implications:\n\n" + _bullets(semantics["non_implications"]),
            "### 8. The full adoption ladder, strongest first",
            _table(
                [
                    "Class",
                    "Order",
                    "Byte freshness",
                    "Meaning",
                    "Exact class here?",
                    "Class here at least this?",
                ],
                [
                    [
                        f"`{row['class']}`",
                        row["strength_order_strongest_first"],
                        row["byte_freshness_meaning"],
                        row["meaning"],
                        row["is_the_exact_class_on_this_tree"],
                        row["the_class_on_this_tree_is_at_least_this"],
                    ]
                    for row in built["adoption_ladder_strongest_first"]
                ],
            ),
            "### 9. What integration may quote before a fresh full run",
            "Applies until: "
            + quotation["applies_until"]
            + ". Status: "
            + quotation["status"]
            + ".",
            _table(
                [
                    "Key",
                    "Statement integration may quote",
                    "Must cite",
                    "May carry",
                    "Must not imply",
                ],
                [
                    [
                        f"`{row['key']}`",
                        row["statement"],
                        "<br>".join(f"`{path}`" for path in row["must_cite"]),
                        row["may_carry"],
                        row["must_not_imply"],
                    ]
                    for row in quotation["artifact_backed_state_integration_may_quote"]
                ],
            ),
            "Misleading or forbidden before that run:\n\n"
            + _bullets(
                [
                    f"{row['wording']} — {row['why']}"
                    for row in quotation["misleading_or_forbidden_before_a_fresh_full_run"]
                ]
            ),
            "Minimum qualifications:\n\n"
            + _bullets(quotation["minimum_non_misleading_qualifications"]),
            _table(
                ["Context", "May quote", "May not quote as"],
                [
                    [row["context"], row["may_quote"], row["may_not_quote_as"]]
                    for row in quotation["contexts"]
                ],
            ),
            "### 10. Owner-policy package; no option chosen",
            "The gate remains `"
            + owner_package["gate"]
            + "`; every option below is undecided, none is recommended, and none is in force.",
            _owner_axes_table(owner_package),
            "An owner decision entry must state:\n\n"
            + _bullets(owner_package["what_an_owner_decision_entry_must_state"]),
            "No owner entry can:\n\n" + _bullets(owner_package["what_no_owner_entry_can_do"]),
            "### 11. How to read a future full run",
            "Exact measurement unit: " + protocol["exact_measurement_unit"] + ".",
            "Completion means:\n\n" + _bullets(protocol["completion_means"]),
            "Completion does not mean:\n\n" + _bullets(protocol["completion_does_not_mean"]),
            "Valid negative or limiting outcomes:\n\n"
            + _bullets(protocol["valid_negative_or_limiting_outcomes"]),
            "Not a completed refresh:\n\n" + _bullets(protocol["not_a_completed_refresh"]),
            "Post-run reading order:\n\n"
            + "\n".join(
                f"{index}. {row}" for index, row in enumerate(protocol["post_run_reading_order"], 1)
            ),
            "Post-run word boundary: " + protocol["post_run_word_boundary"] + ".",
            "### 12. Refusals",
            _bullets(built["refusal_rules"]),
            "### 13. Limits",
            _bullets(built["limits"]),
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
        "no_live_statute_mutant_runner": not bool(observed.get("live_statute_mutant_runner")),
        "exact_validation_receipt_green": observed.get("validation_receipt_refusal") is None,
        "heavy_authorization_matches_head": observed.get("heavy_authorization") == "matches_head",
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
                "live_statute_mutant_runner",
                "validation_receipt_refusal",
                "heavy_authorization",
            ],
            strict=True,
        )
    ]
    return {
        "schema": "contabench.statute_mutant_rerun_preflight.v2",
        "ready": all(checks.values()),
        "checks": rows,
        "does_not_prove": [
            "that this checkout is the owner- or integration-chosen target commit",
            "that no file can change during the long run",
            "that any mutant is killed or survives",
            "that validation is mutation evidence or that a measurement outcome is owner-accepted",
            "that the heavyweight-authorization variable proves the external authorization was granted",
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
    try:
        tree_key = sm._tree_key()
        lock_path = sm._mirror_key_dir(tree_key) / "active-lock.json"
        live_lock = sm._live_lock(lock_path)
    except (OSError, ValueError):
        live_lock = {"error": "the journal lock could not be read"}
    head = _git(root, "rev-parse", "HEAD").stdout.strip() or None
    heavy_value = os.environ.get(sm.HEAVY_ENV)
    if not heavy_value:
        heavy_state = "absent"
    elif head is not None and heavy_value == head:
        heavy_state = "matches_head"
    else:
        heavy_state = "names_another_commit"
    validation_refusal = None
    if head is not None:
        validation_refusal = sm.validation_receipt_refusal(head, root=root)
    else:
        validation_refusal = "HEAD could not be read"
    return {
        "inside_work_tree": inside.returncode == 0 and inside.stdout.strip() == "true",
        "head": head,
        "tracked_status_lines": len(status.stdout.splitlines()) if status.returncode == 0 else None,
        "venv_python_version": version,
        "venv_python_3_12": venv_ok,
        "anchors_bad": anchors_bad,
        "mutant_list_matches": mutant_list_matches,
        "live_statute_mutant_runner": live_lock is not None,
        "live_statute_mutant_lock": live_lock,
        "validation_receipt_refusal": validation_refusal,
        "heavy_authorization": heavy_state,
        "heavy_authorization_variable": sm.HEAVY_ENV,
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
