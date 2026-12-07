#!/usr/bin/env python3
"""Executable operator/reviewer packet for the professional review's production-evidence path.

The packet is a reading of committed files. It does not answer any operator question, does not
write an intake line, does not import or invent a reviewer response, and changes neither the
registered review gate nor the scorer. Its use is narrower: put in one machine-readable place
the exact files and hashes of the kit, the commands of the path, the intake-line fields that
cannot be known before a response exists, the blind-minimum controls already prototyped, the
refusal classes of the production path, and the rollback routes the tree does or does not
implement.

    PYTHONPATH=src python scripts/review_operator_packet.py          # write record and document
    PYTHONPATH=src python scripts/review_operator_packet.py --check  # compare, write nothing

No reviewer has answered. No model is called, nothing is fetched, and no `test_frozen` item is
built. Every scenario quoted here is scripted and is not evidence about the gold.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT_REL = "data/manifests/review_operator_packet.json"
DOC_REL = "docs/REVIEW_OPERATOR_PACKET.md"
PRODUCTION_REL = "data/manifests/review_production_path.json"
BLIND_REL = "data/manifests/review_blind_minimum.json"
KITS_REL = "data/manifests/review_pack/kits.json"


def _load(name: str, rel: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


rpp = _load("_review_production_path_for_operator_packet", "scripts/review_production_path.py")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_row(path: str, role: str, send_class: str) -> dict[str, Any]:
    data = (ROOT / path).read_bytes()
    return {
        "path": path,
        "sha256": sha256_bytes(data),
        "bytes": len(data),
        "role": role,
        "send_class": send_class,
    }


# The file set is deliberately wider than the zip: a production claim is about the exact kit,
# the exact tools that verify and score it, and the exact operator-side records that bind the
# two. The packet itself is not in the list: a file cannot carry its own final hash.
OPERATOR_FILES = [
    (
        "data/manifests/review_pack/items.jsonl",
        "blind item source; `pack_items_sha256` in a returned file is compared with it",
        "embedded_in_caderno_not_sent_as_this_file",
    ),
    (
        "data/manifests/review_pack/key.jsonl",
        "gold key and hidden labels",
        "never_sent",
    ),
    (
        "data/manifests/review_pack/manifest.json",
        "population hashes, sample, orders, coverage and bound design",
        "never_sent",
    ),
    (
        "data/manifests/review_pack/COVERAGE.md",
        "rendered coverage tables",
        "never_sent",
    ),
    (
        "data/manifests/review_pack/randomization_audit.json",
        "reviewer-order audit and cluster counts",
        "never_sent",
    ),
    (
        "data/manifests/review_pack/kits.json",
        "committed checksums of every kit member and archive",
        "never_sent",
    ),
    (
        "docs/review/INSTRUCOES_REVISOR.md",
        "the reviewer instructions, copied into each kit",
        "inside_kit",
    ),
    (
        "docs/REVIEW_PROTOCOL.md",
        "the protocol the operator follows",
        "operator_only",
    ),
    (
        "DECISIONS.md",
        "the decision log in which operator answers, resolution citations and intake lines stand",
        "never_sent",
    ),
    (
        "data/closure/closure_spec.json",
        "closure gates for the open review decisions",
        "operator_only",
    ),
    (
        "data/operator/decision_register.json",
        "hand-kept register of operator questions, all undecided unless the operator acts",
        "operator_only",
    ),
    (
        "docs/OPERATOR_DECISION_REGISTER.md",
        "rendered operator-decision register used before engagement",
        "operator_only",
    ),
    (
        "docs/REVIEW_BLIND_MINIMUM_PACKET.md",
        "the undecided blind-minimum policy packet",
        "operator_only",
    ),
    (
        "data/manifests/review_blind_minimum.json",
        "scripted candidate-rule readings behind that packet",
        "operator_only",
    ),
    (
        "docs/REVIEW_PRODUCTION_PATH.md",
        "the production-evidence path and refusal table",
        "operator_only",
    ),
    (
        "data/manifests/review_production_path.json",
        "machine-readable record of the production path and controls",
        "operator_only",
    ),
    (
        "src/contabench/validators/review_pack.py",
        "pack, order, blinding and deterministic zip implementation",
        "operator_only",
    ),
    (
        "src/contabench/validators/review_score.py",
        "strict parser, worksheet, scorer and registered gate",
        "operator_only",
    ),
    (
        "src/contabench/validators/review_workflow.py",
        "format check, import receipt, status and round archive implementation",
        "operator_only",
    ),
    (
        "scripts/review_production_path.py",
        "intake-line reader, production-path evaluator and status command",
        "operator_only",
    ),
    (
        "scripts/review_blind_minimum.py",
        "candidate blind-minimum rules and scripted scenarios",
        "operator_only",
    ),
    (
        "scripts/review_operator_packet.py",
        "the script that builds this operator packet",
        "operator_only",
    ),
    (
        "Makefile",
        "the target names used by this runbook",
        "operator_only",
    ),
]


# The packet binds the bytes of generated files, so rebuilding it before those files are
# rebuilt would only bind stale bytes. This order is deliberately small and explicit: the
# generated inputs whose bytes the packet itself prints, then the packet. Inputs of those
# generators outside this set are constants of the pass, not silently claimed fresh; that
# boundary is printed in the artifact. The order is not a claim about the whole repository's
# generated-file graph, and it does not run a downstream follower.
REGENERATION_ORDER = [
    "review-pack",
    "review-blind-minimum",
    "operator-decisions",
    "review-production-path",
    "review-operator-packet",
]

DIRECT_GENERATED_INPUTS = {
    "review-pack": [
        "data/manifests/review_pack/items.jsonl",
        "data/manifests/review_pack/key.jsonl",
        "data/manifests/review_pack/manifest.json",
        "data/manifests/review_pack/COVERAGE.md",
        "data/manifests/review_pack/randomization_audit.json",
        "data/manifests/review_pack/kits.json",
    ],
    "review-blind-minimum": [
        "data/manifests/review_blind_minimum.json",
        "docs/REVIEW_BLIND_MINIMUM_PACKET.md",
    ],
    "operator-decisions": [
        "docs/OPERATOR_DECISION_REGISTER.md",
    ],
    "review-production-path": [
        "data/manifests/review_production_path.json",
        "docs/REVIEW_PRODUCTION_PATH.md",
    ],
}

# The upstream generators never read the packet. This list is test-held; it is what makes a
# single ordered pass a fixed point rather than a hope that iteration will terminate.
UPSTREAM_GENERATOR_SCRIPTS = [
    "scripts/review_blind_minimum.py",
    "scripts/review_production_path.py",
    "scripts/operator_decisions.py",
    "scripts/closure_matrix.py",
]


REVIEWER_EXECUTION = [
    {
        "step": "verify the archive contents",
        "authoritative_text": "INSTRUCOES_REVISOR.md inside the slot archive",
        "action": "after unpacking, run `sha256sum -c SHA256SUMS`; opening kit_manifest.json is not required",
    },
    {
        "step": "answer the blind pass",
        "authoritative_text": "INSTRUCOES_REVISOR.md inside the slot archive",
        "action": "fill `respostas.json` in the order of `caderno.md`, alone, without the repository or its code and without AI assistants",
    },
    {
        "step": "route questions",
        "authoritative_text": "INSTRUCOES_REVISOR.md inside the slot archive",
        "action": "write content doubts as item objections; only format questions go back to the operator before delivery",
    },
    {
        "step": "return exactly one file",
        "authoritative_text": "INSTRUCOES_REVISOR.md inside the slot archive",
        "action": "save `respostas.json` as UTF-8 without BOM and return only that file, with that name",
    },
]


STATE_PATHS = [
    (
        "data/review/responses/A.json",
        "slot A response bytes, created only by review-import",
        "make review-import RESPONSE=<file returned for slot A>, then commit data/review",
        "SHA-256 of the imported bytes; copied into the receipt, the intake line and the worksheet",
    ),
    (
        "data/review/responses/B.json",
        "slot B response bytes, created only by review-import",
        "make review-import RESPONSE=<file returned for slot B>, then commit data/review",
        "SHA-256 of the imported bytes; copied into the receipt, the intake line and the worksheet",
    ),
    (
        "data/review/import_receipt.json",
        "receipt rebuilt from the response files; never hand-written",
        "rewritten by review-import and checked by review-status",
        "rebuilt from the response files; review-status compares it with what the files give",
    ),
    (
        "data/review/adjudication.json",
        "unblinded worksheet and verdicts; written only after every response is fixed",
        "make review-score RESPONSES=... TEMPLATE=data/review/adjudication.json, then fill only verdict keys",
        "the scorer rebuilds the worksheet from response hashes and refuses changed answers, gold or item rows",
    ),
    (
        "data/review/report.json",
        "report rebuilt by the scorer; never hand-written",
        "make review-score RESPONSES=... ADJUDICATION=data/review/adjudication.json OUT=data/review/report.json",
        "byte-identical to what the scorer rebuilds from the committed responses, adjudication and DECISIONS.md",
    ),
    (
        "data/review/rounds/<n>/",
        "archived round and the pack it answered, after a report and before a gold fix",
        "make review-archive-round TREE_COMMIT=<commit whose tree rebuilds the report>",
        "every file is bound by the round's SHA256SUMS, checked by review-status",
    ),
]


EXECUTION = [
    {
        "phase": "0. Stop before engagement until the policy questions are answered",
        "actor": "operator",
        "commands": [
            "make operator-decisions-status",
            "make review-production-status",
            "make closure-preflight ACTION=tag OWNER=operator",
        ],
        "completion": "Every review question named in this packet has a dated decision entry. `Leave as registered` is an answer; this packet does not choose it. The status command is expected to refuse while the review is incomplete; the operator reads whether any `operator_decision_open` reason remains.",
        "do_not": [
            "do not send a kit while an operator decision this packet lists is open",
            "do not write a signing, decision or intake line for the operator",
        ],
        "refusal_classes": ["operator"],
    },
    {
        "phase": "1. Freeze the exact sending tree",
        "actor": "operator",
        "commands": [
            "make review-pack-check",
            "git status --porcelain",
            "git rev-parse HEAD",
        ],
        "completion": "The pack check passes, the work tree is clean, and the full commit id printed is written down as `sent_from` before anything is sent.",
        "do_not": [
            "do not use a short commit id in an intake line",
            "do not treat a commit printed before the final clean commit as `sent_from`",
        ],
        "refusal_classes": ["evidence"],
    },
    {
        "phase": "2. Build and verify each archive outside the repository",
        "actor": "operator",
        "commands": [
            'A_PARENT=$(mktemp -d); make review-kit REVIEWER=A OUT="$A_PARENT/kit"; make review-kit-verify REVIEWER=A KIT="$A_PARENT/kit_revisor_A.zip"',
            'B_PARENT=$(mktemp -d); make review-kit REVIEWER=B OUT="$B_PARENT/kit"; make review-kit-verify REVIEWER=B KIT="$B_PARENT/kit_revisor_B.zip"',
        ],
        "completion": "Each archive's SHA-256 is the exact hash in the file-set table. Send the archive for one slot and nothing else to the professional engaged for that slot.",
        "do_not": [
            "do not send the repository, its address, the key, the manifest, the coverage file, the randomization audit, or the other slot's archive",
            "do not compress, re-date, rename inside, or otherwise rebuild the zip; verification is byte equality",
        ],
        "refusal_classes": ["evidence", "binding"],
    },
    {
        "phase": "3. Receive and format-check one returned file",
        "actor": "operator and reviewer",
        "commands": [
            'RETURNED_FILE="<path to the file the reviewer returned>"',
            'make review-check RESPONSE="$RETURNED_FILE"',
        ],
        "completion": "The check prints no problem. If it lists a problem, the same bytes go back to the reviewer for correction; the operator repairs nothing.",
        "do_not": [
            "do not edit malformed JSON, missing fields, ordering, pseudonyms, amounts, or free text",
            "do not import a file the format check refuses",
        ],
        "refusal_classes": ["evidence"],
    },
    {
        "phase": "4. Import and commit each response before gold is shown",
        "actor": "operator",
        "commands": [
            'make review-import RESPONSE="$RETURNED_FILE"',
            "git status --porcelain data/review",
            "git add data/review && git commit",
        ],
        "completion": "The response is at `data/review/responses/<slot>.json`, unchanged byte for byte, committed before any worksheet or report exists.",
        "do_not": [
            "do not overwrite an existing response",
            "do not batch the worksheet or report into the commit that fixes an answer",
        ],
        "refusal_classes": ["evidence", "history"],
    },
    {
        "phase": "5. Write the operator intake statement",
        "actor": "operator",
        "commands": [
            'SENT_FROM="<full commit id from phase 1>"',
            'INTAKE_DECISION="<entry id>"',
            'make review-intake-line SLOT=A SENT_FROM="$SENT_FROM" DECISION="$INTAKE_DECISION"',
            'make review-intake-line SLOT=B SENT_FROM="$SENT_FROM" DECISION="$INTAKE_DECISION"',
        ],
        "completion": "A dated DECISIONS.md entry written by the operator states, in the operator's own words, who was engaged for each slot and how that is recorded outside the repository; each printed line stands alone as its own paragraph in that entry.",
        "do_not": [
            "do not let a session write the statement or decide that it is true",
            "do not place the line in a fence, comment, list item, quotation, details element, or indented block",
        ],
        "refusal_classes": ["binding"],
    },
    {
        "phase": "6. Unblind, resolve, report, and read the production status",
        "actor": "operator and reviewers",
        "commands": [
            'make review-score RESPONSES="data/review/responses/A.json data/review/responses/B.json" TEMPLATE=data/review/adjudication.json',
            'make review-score RESPONSES="data/review/responses/A.json data/review/responses/B.json" ADJUDICATION=data/review/adjudication.json OUT=data/review/report.json',
            "make review-production-status",
        ],
        "completion": "Only verdict keys are filled in the worksheet; the report is byte-identical to what the scorer rebuilds; the production status either completes or names every refusal.",
        "do_not": [
            "do not edit the report by hand",
            "do not call a closed registered gate a passed review; completeness and the gate's outcome are separate",
        ],
        "refusal_classes": ["evidence", "history", "binding"],
    },
]


def rollback_rows() -> list[dict[str, Any]]:
    return [
        {
            "situation": "an operator decision is still open or a kit has not been sent",
            "implemented_route": "stop before engagement; no review round exists and there is nothing to roll back",
            "exact_steps": [
                "Do not send any archive.",
                "Record the answer only in the way the open question itself requires; this packet does not choose it.",
            ],
            "commands": [],
            "status": "implemented_as_refusal",
        },
        {
            "situation": "a kit directory or archive was built locally but not sent",
            "implemented_route": "the scratch output is outside the repository and is not evidence; discard it or leave it outside the tree",
            "exact_steps": [
                "Do not commit scratch kit output.",
                "Rebuild from the clean sending commit when needed and verify the archive hash again.",
            ],
            "commands": [
                "make review-kit-verify REVIEWER=A KIT=<archive>; the same for B",
            ],
            "status": "implemented_as_rebuild",
        },
        {
            "situation": "the wrong file, an extra file, or the other slot's archive was sent",
            "implemented_route": "none registered",
            "exact_steps": [
                "Stop the round; do not import a response produced after the disclosure.",
                "Record the disclosure outside the response file.",
                "Whether any restart is possible is not decided by this packet or by the registered gate.",
            ],
            "commands": [],
            "status": "hard_stop_no_registered_rollback",
        },
        {
            "situation": "a returned file fails the format check before import",
            "implemented_route": "return the same file and the printed problem list to the reviewer; no tree state has changed",
            "exact_steps": [
                "Do not repair the bytes.",
                "Run the format check again only on the file the reviewer returns.",
            ],
            "commands": ['make review-check RESPONSE="$RETURNED_FILE"'],
            "status": "implemented_as_rejection_before_import",
        },
        {
            "situation": "the wrong bytes were imported or a response was changed after import",
            "implemented_route": "none for an incomplete round",
            "exact_steps": [
                "Do not overwrite, repair, or quietly delete the response.",
                "Do not write a worksheet or report over the disputed bytes.",
                "The production path reads later modification as `response_changed_after_added`; whether an incomplete round may be archived or abandoned is an operator question the tree does not answer.",
            ],
            "commands": ["make review-production-status"],
            "status": "hard_stop_no_registered_rollback",
        },
        {
            "situation": "an intake line names the wrong response, kit, entry or sending commit, or two lines stand for one slot",
            "implemented_route": "withdraw the earlier line in a later dated entry, then write the correct line as its own paragraph",
            "exact_steps": [
                "Do not edit the old entry or the old line.",
                "Write a withdrawal line naming the slot, or naming no slot to withdraw both.",
                "Print the replacement from the committed response bytes and write it in the entry whose id it names.",
            ],
            "commands": [
                "make review-intake-line SLOT=<A|B> SENT_FROM=<full commit id> DECISION=<entry id>",
            ],
            "status": "implemented_not_registered",
        },
        {
            "situation": "the report differs from the files, or the scorer cannot rebuild it",
            "implemented_route": "rebuild the report from the committed responses and adjudication; never repair report bytes by hand",
            "exact_steps": [
                "Resolve the scorer's printed input problem if it is in the adjudication.",
                "Write the report with the scorer and commit the result.",
            ],
            "commands": [
                'make review-score RESPONSES="data/review/responses/A.json data/review/responses/B.json" ADJUDICATION=data/review/adjudication.json OUT=data/review/report.json',
            ],
            "status": "implemented_not_registered",
        },
        {
            "situation": "the report owes a gold fix and the pack will become stale",
            "implemented_route": "archive the complete round before the gold fix, in its own commit",
            "exact_steps": [
                "Commit the report first and record that commit id.",
                "Archive the round with the commit whose tree rebuilds the report.",
                "Commit the archive before changing gold or rebuilding the pack.",
                "Never rescore the archived round against corrected gold; report it beside any later round.",
            ],
            "commands": [
                "git rev-parse HEAD",
                'make review-archive-round TREE_COMMIT="<full commit id whose tree rebuilds the report>"',
            ],
            "status": "implemented_in_protocol",
        },
        {
            "situation": "the pack changed after a kit was sent but before the round completed",
            "implemented_route": "none that preserves the round",
            "exact_steps": [
                "Do not import a response to the stale kit as evidence of the current pack.",
                "If no response entered the tree, restart from the current pack and record a new sending commit.",
                "If response bytes entered the tree, the incomplete-round gap above applies; the tree implements archive only for a round with answers and a report.",
            ],
            "commands": ["make review-production-status"],
            "status": "hard_stop_no_registered_rollback",
        },
        {
            "situation": "git history was rewritten after response or report bytes entered it",
            "implemented_route": "none",
            "exact_steps": [
                "Treat the production-evidence chain as broken.",
                "Hosted history outside the repository may evidence what happened, but this packet and the production-path reader do not read it.",
            ],
            "commands": [],
            "status": "hard_stop_limit_of_evidence",
        },
    ]


def scenario_row(row: dict[str, Any]) -> dict[str, Any]:
    out = {
        "scenario": row["scenario"],
        "what": row["what"],
        "reading": row["reading"],
    }
    if "registered" in row:
        out["registered_gate_passed"] = row["registered"]["gate_passed"]
        out["candidate_evidence_status"] = row["candidate_evidence_status"]
        out["rule_set_results"] = row["gate_with_rule_set"]
    else:
        out["observed_by_way"] = row["observed_by_way"]
    return out


def build() -> dict[str, Any]:
    production = json.loads((ROOT / PRODUCTION_REL).read_text(encoding="utf-8"))
    blind = json.loads((ROOT / BLIND_REL).read_text(encoding="utf-8"))
    kits = json.loads((ROOT / KITS_REL).read_text(encoding="utf-8"))
    files = [file_row(path, role, send) for path, role, send in OPERATOR_FILES]
    missing = [row["path"] for row in files if not (ROOT / row["path"]).is_file()]
    if missing:
        raise RuntimeError("packet input missing: " + ", ".join(missing))

    refusal_codes: dict[str, list[str]] = {cls: [] for cls in rpp.CLASSES}
    for code, row in production["refusals"].items():
        refusal_codes[row["class"]].append(code)
    class_rows = {
        "evidence": {
            "meaning": "a review file is absent, stale, malformed, not reproducible, or not professional-review evidence",
            "operator_response": "fix the workflow input or rebuild the derived file; never edit reviewer bytes or report bytes by hand",
            "codes": refusal_codes["evidence"],
        },
        "history": {
            "meaning": "git does not show that answers were fixed before gold was shown, or shows later alteration",
            "operator_response": "stop when the order is broken; a commit order cannot be repaired by editing files",
            "codes": refusal_codes["history"],
        },
        "binding": {
            "meaning": "the operator intake line does not bind the committed response bytes to the exact kit archive and sending commit",
            "operator_response": "withdraw and rewrite the operator statement; never edit the old line in place",
            "codes": refusal_codes["binding"],
        },
        "operator": {
            "meaning": "a question the tree puts before review evidence has no recorded operator answer",
            "operator_response": "only the operator answers it in the form its packet requires; `leave as registered` is an answer",
            "codes": refusal_codes["operator"],
        },
    }

    slots = {}
    for slot, row in kits["slots"].items():
        slots[slot] = {
            "archive_name": row["archive_name"],
            "archive_sha256": row["archive_sha256"],
            "archive_bytes": row["archive_bytes"],
            "files": row["files"],
            "response_template_sha256": row["response_template_sha256"],
            "intake_template_not_a_line": (
                "REVIEW-INTAKE: D<nnn> slot="
                + slot
                + " kit="
                + row["archive_sha256"]
                + " sent_from=<40 lowercase hex captured live at sending> "
                + "response=<64 lowercase hex of the committed response>"
            ),
            "print_after_import": (
                "make review-intake-line SLOT="
                + slot
                + " SENT_FROM=<full commit id captured before sending> DECISION=<entry id>"
            ),
        }

    review_dir = ROOT / "data" / "review"
    state = []
    for path, role, created_by, hash_rule in STATE_PATHS:
        if "<n>" in path:
            exists = (review_dir / "rounds").exists()
        else:
            exists = (ROOT / path).exists()
        state.append(
            {
                "path": path,
                "role": role,
                "created_by": created_by,
                "exists_today": exists,
                "hash_rule": hash_rule,
            }
        )

    return {
        "schema_version": "1.0.0",
        "what_this_is": (
            "An executable operator/reviewer packet for the professional review's "
            "production-evidence path: exact file sets and hashes, commands, intake-line "
            "construction, blind-minimum controls, refusal classes and rollback routes. "
            "It decides nothing and is not a review."
        ),
        "evidence_status": "no_review_operator_packet_only",
        "decided": None,
        "registered": False,
        "written_by": "scripts/review_operator_packet.py",
        "source_records": {
            "production_path": PRODUCTION_REL,
            "blind_minimum": BLIND_REL,
            "kits": KITS_REL,
        },
        "regeneration_fixed_point": {
            "build_order": REGENERATION_ORDER,
            "direct_generated_inputs": DIRECT_GENERATED_INPUTS,
            "upstream_generator_scripts_read_no_packet_output": UPSTREAM_GENERATOR_SCRIPTS,
            "decision_log_rule": (
                "DECISIONS.md is hand-written and is not the output of a build in this order. "
                "An edit can make the committed packet stale exactly once; one regeneration "
                "after the edit is a fixed point because neither packet output is an input of "
                "the packet's build or of an upstream generator in this order."
            ),
            "scope": (
                "the exact bytes this packet binds and the direct generated files that carry "
                "them; inputs of those generators outside the build order are constants of "
                "the pass, not claimed fresh; no downstream follower such as the operator "
                "execution runbook is rebuilt"
            ),
            "known_boundary": (
                "when review-state files first exist under data/review, the packet must be "
                "regenerated; those future evidence files are outside the current tracked-file "
                "input map rather than silently treated as impossible"
            ),
        },
        "tree_today": {
            "review_stage": production["tree_today"]["stage"],
            "production_verdict": production["tree_today"]["verdict"],
            "production_reasons": production["tree_today"]["reasons"],
            "responses_present": production["tree_today"].get("responses", []),
            "operator_decisions_open": production["operator_decisions_open"],
        },
        "file_set": {
            "operator_files": files,
            "reviewer_receives_exactly_one_archive_per_slot": slots,
            "never_sent": production["packet"]["never_sent"],
            "review_state_paths": state,
            "pack_items_sha256": kits["pack_items_sha256"],
            "archive_format": kits["archive_format"],
        },
        "execution": EXECUTION,
        "reviewer_execution": REVIEWER_EXECUTION,
        "intake_lines": {
            "form": production["intake_line"]["form"],
            "withdrawal_form": production["intake_line"]["withdrawal_form"],
            "printed_by": production["intake_line"]["printed_by"],
            "standing_rules": production["intake_line"]["stands_only"],
            "withdrawal_rule": production["intake_line"]["withdrawn_by"],
            "not_printed_in_advance": [
                "sent_from is the clean commit captured live before sending; a packet committed before that commit cannot contain it",
                "response is the SHA-256 of bytes that do not exist yet; printing one now would fabricate an answer hash",
                "the decision id is the id of the operator's future dated entry",
            ],
            "slots": slots,
        },
        "blind_minimum_controls": {
            "record": BLIND_REL,
            "decided": blind["decided"],
            "evidence_status": blind["evidence_status"],
            "decision_packet": {
                "json_pointer": "/owner_professional_decision_packet",
                "schema": blind["owner_professional_decision_packet"]["schema"],
                "status": blind["owner_professional_decision_packet"]["status"],
                "decision": blind["owner_professional_decision_packet"]["decision"],
                "contains": [
                    "candidate_rules",
                    "rule_set_consequences",
                    "professional_consequences",
                    "adoption_proof_obligations",
                    "report_proof_obligations",
                    "rollback_phases",
                ],
            },
            "questions": blind["questions"],
            "rules": blind["rules"],
            "rule_sets": blind["rule_sets"],
            "scenarios": [scenario_row(row) for row in blind["scenarios"]],
            "limits": blind["limits"],
        },
        "refusal_classes": class_rows,
        "rollback": rollback_rows(),
        "hard_stops": [
            "any disclosure of key material or another slot's archive to a reviewer",
            "any response bytes changed after import",
            "gold shown before every response is fixed",
            "a stale pack or kit mismatch after bytes entered the tree",
            "rewritten git history",
        ],
        "limits": [
            "The packet is executable runbook evidence about the workflow, not professional evidence about the gold.",
            "No command can show who a reviewer is or that the reviewer worked blind and independently; the operator's external record and statement carry that claim.",
            "The exact sending commit and response hashes cannot exist before the operator performs the path; their absence here is intentional.",
            "Rollback is asymmetric: format failures before import are reversible, while several post-import failures are hard stops because the tree implements no incomplete-round archive.",
            "The blind-minimum scenarios are scripted controls. They compare candidate rules; they do not choose one.",
            "Nothing here changes CONTRACTS.md, the scorer, the review pack, or the registered gate.",
        ],
    }


def _text(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_doc(record: dict[str, Any]) -> str:
    fs = record["file_set"]
    out = [
        "# Professional review: executable operator/reviewer packet",
        "",
        f"Generated by `make review-operator-packet` from `{OUT_REL}`. Do not edit. "
        "**No reviewer has answered, nothing here is registered, and nothing here decides an "
        "operator question.** This packet sharpens the production-evidence path of "
        "`docs/REVIEW_PRODUCTION_PATH.md` into the exact files, hashes, commands, intake-line "
        "construction, blind-minimum controls, refusal classes and rollback routes an operator "
        "needs. It is a runbook, not evidence about the gold.",
        "",
        "## Tree today",
        "",
        f"- Review stage: `{record['tree_today']['review_stage']}`.",
        f"- Production-path verdict: `{record['tree_today']['production_verdict']}`.",
        "- Open operator decisions: "
        + ", ".join(f"`{row['id']}`" for row in record["tree_today"]["operator_decisions_open"])
        + ".",
        "- Responses present in the tree: "
        + (", ".join(record["tree_today"]["responses_present"]) or "none")
        + ".",
        "",
        "## Exact operator-side file set",
        "",
        "These are the committed bytes this packet reads. `send_class` says whether the file "
        "itself may be sent; it does not override the stricter rule that a reviewer receives "
        "only that slot's zip archive.",
        "",
        "| Path | SHA-256 | Bytes | Role | Send class |",
        "|---|---|---:|---|---|",
    ]
    out += [
        f"| `{row['path']}` | `{row['sha256']}` | {row['bytes']} | {_cell(row['role'])} | "
        f"`{row['send_class']}` |"
        for row in fs["operator_files"]
    ]
    fixed = record["regeneration_fixed_point"]
    out += [
        "",
        "## Regeneration fixed point",
        "",
        "Rebuild the exact generated inputs before this packet, in this order: "
        + " → ".join(f"`{target}`" for target in fixed["build_order"])
        + ". `make review-operator-packet-fixedpoint` is the target that carries this order.",
        "",
        fixed["decision_log_rule"],
        "",
        "The boundary is deliberate: " + fixed["scope"] + ". " + fixed["known_boundary"] + ".",
        "",
        "| Generated input owner | Bytes this packet binds |",
        "|---|---|",
    ]
    out += [
        f"| `{owner}` | " + ", ".join(f"`{path}`" for path in paths) + " |"
        for owner, paths in fixed["direct_generated_inputs"].items()
    ]
    out += [
        "",
        "## Exact reviewer file set",
        "",
        f"Pack items `{fs['pack_items_sha256']}`; archive format: {fs['archive_format']}. "
        "Send exactly one archive to the professional engaged for its slot, and nothing else.",
        "",
        "| Slot | Archive | Archive SHA-256 | Bytes | Empty response SHA-256 |",
        "|---|---|---|---:|---|",
    ]
    out += [
        f"| {slot} | `{row['archive_name']}` | `{row['archive_sha256']}` | "
        f"{row['archive_bytes']} | `{row['response_template_sha256']}` |"
        for slot, row in fs["reviewer_receives_exactly_one_archive_per_slot"].items()
    ]
    for slot, row in fs["reviewer_receives_exactly_one_archive_per_slot"].items():
        out += ["", f"### Slot {slot} archive members", "", "| Member | SHA-256 |", "|---|---|"]
        out += [f"| `{name}` | `{digest}` |" for name, digest in row["files"].items()]
    out += ["", "Never sent:", ""]
    out += [f"- `{name}`" if name.startswith("data/") else f"- {name}" for name in fs["never_sent"]]
    out += [
        "",
        "## Reviewer execution contract",
        "",
        "The authoritative reviewer text is the Portuguese instruction file inside the archive, "
        "whose hash is listed above. This English index is only the operator's checklist for "
        "what that file asks; it adds no instruction, and a difference from the archive text is "
        "a packet defect.",
        "",
        "| Step | Action indexed from the instruction file |",
        "|---|---|",
    ]
    out += [
        f"| {_cell(row['step'])} | {_cell(row['action'])} |" for row in record["reviewer_execution"]
    ]
    out += [
        "",
        "## Review-state file set",
        "",
        "These files are the only review-state files the protocol uses. Absence today is the "
        "honest state: no response exists. When one exists, its bytes are fixed at import and "
        "derived files are rebuilt rather than typed.",
        "",
        "| Path | Exists today | Created by | Hash rule |",
        "|---|---|---|---|",
    ]
    out += [
        f"| `{row['path']}` | {str(row['exists_today']).lower()} | {_cell(row['created_by'])} "
        f"| {_cell(row['hash_rule'])} |"
        for row in fs["review_state_paths"]
    ]
    out += [
        "",
        "## Execution runbook",
        "",
        "Run the phases in order. A later phase does not repair a failure of an earlier one. "
        "Commands are for the operator; this repository lane ran none of the review commands "
        "that would create evidence.",
        "",
    ]
    for row in record["execution"]:
        out += [
            f"### {row['phase']}",
            "",
            f"Actor: {row['actor']}. Completion: {row['completion']}",
            "",
            "```sh",
            *row["commands"],
            "```",
            "",
            "Do not:",
            "",
            *[f"- {item}" for item in row["do_not"]],
            "",
            "Refusal classes implicated: "
            + ", ".join(f"`{cls}`" for cls in row["refusal_classes"])
            + ".",
            "",
        ]
    intake = record["intake_lines"]
    out += [
        "## Intake lines",
        "",
        "The fixed form is:",
        "",
        "```",
        intake["form"],
        intake["withdrawal_form"],
        "```",
        "",
        "No complete intake line is printed in this packet. That is deliberate:",
        "",
        *[f"- {item}" for item in intake["not_printed_in_advance"]],
        "",
        "The slot-specific construction rows below are templates, not lines that can stand. "
        "After import and commit, the print command computes the response hash from the "
        "committed bytes and refuses if the response is absent or uncommitted.",
        "",
        "| Slot | Template with the kit hash filled, still not a valid line | Print command |",
        "|---|---|---|",
    ]
    out += [
        f"| {slot} | `{_cell(row['intake_template_not_a_line'])}` | `{_cell(row['print_after_import'])}` |"
        for slot, row in intake["slots"].items()
    ]
    out += [
        "",
        "A line stands only:",
        "",
        *[f"- {item}" for item in intake["standing_rules"]],
        "",
        f"Withdrawal: {intake['withdrawal_rule']}.",
        "",
        "## Blind-minimum controls and open choices",
        "",
        "These controls are the D148 scripted scenarios, reproduced here so the operator does "
        "not have to assemble the policy packet from two places. The exact owner/professional "
        "decision packet is not copied into this file: it is the JSON pointer "
        f"`{record['blind_minimum_controls']['decision_packet']['json_pointer']}` of "
        f"`{BLIND_REL}`, schema `{record['blind_minimum_controls']['decision_packet']['schema']}`. "
        "They decide nothing: `decided` is `null` and the evidence status "
        f"is `{record['blind_minimum_controls']['evidence_status']}`.",
        "",
        "| Question | Options the tree lists | Contract rows an answer touches |",
        "|---|---|---|",
    ]
    out += [
        f"| `{q['id']}` {_cell(q['question'])} | {_cell('; '.join(q['options']))} | "
        + ", ".join(f"`{r}`" for r in q["contract_rows"])
        + " |"
        for q in record["blind_minimum_controls"]["questions"]
    ]
    out += [
        "",
        "| Candidate rule | Question | Statement |",
        "|---|---|---|",
    ]
    out += [
        f"| `{rid}` | {row['question']} | {_cell(row['statement'])} |"
        for rid, row in record["blind_minimum_controls"]["rules"].items()
    ]
    out += [
        "",
        "| Scripted scenario | What is planted | Registered gate | Reading |",
        "|---|---|---|---|",
    ]
    for row in record["blind_minimum_controls"]["scenarios"]:
        if "registered_gate_passed" in row:
            gate = str(row["registered_gate_passed"]).lower()
        else:
            gate = "passed in every way listed; see the record"
        out += [
            f"| `{row['scenario']}` | {_cell(row['what'])} | {gate} | {_cell(row['reading'])} |"
        ]
    out += [
        "",
        "## Refusal classes",
        "",
        "`make review-production-status` refuses with a reason in one of these classes. The "
        "classes are a routing device; they do not rank severity and none is silently waived.",
        "",
        "| Class | Meaning | Operator response | Reason codes |",
        "|---|---|---|---|",
    ]
    out += [
        f"| `{cls}` | {_cell(row['meaning'])} | {_cell(row['operator_response'])} | "
        + ", ".join(f"`{code}`" for code in row["codes"])
        + " |"
        for cls, row in record["refusal_classes"].items()
    ]
    out += [
        "",
        "## Rollback",
        "",
        "Rollback means returning the workflow to a state whose evidence status is honest. It "
        "never means editing a reviewer answer, editing a committed intake line, rewriting "
        "history, or hiding a failed round. Routes marked as hard stops are not operator "
        "permission slips; they are places where the tree has no registered repair.",
        "",
        "| Situation | Route | Status | Exact steps | Commands |",
        "|---|---|---|---|---|",
    ]
    out += [
        f"| {_cell(row['situation'])} | {_cell(row['implemented_route'])} | `{row['status']}` "
        f"| {_cell(' '.join(row['exact_steps']))} | {_cell('; '.join(row['commands']) or 'none')} |"
        for row in record["rollback"]
    ]
    out += [
        "",
        "Hard stops:",
        "",
        *[f"- {item}" for item in record["hard_stops"]],
        "",
        "## Limits",
        "",
        *[f"- {item}" for item in record["limits"]],
        "",
    ]
    return "\n".join(out)


def outputs() -> dict[str, str]:
    record = build()
    return {OUT_REL: _text(record), DOC_REL: render_doc(record)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="compare outputs and write nothing")
    args = parser.parse_args(argv)
    files = outputs()
    if args.check:
        stale = [
            rel
            for rel, text in files.items()
            if not (ROOT / rel).exists() or (ROOT / rel).read_text(encoding="utf-8") != text
        ]
        for rel in stale:
            print(f"{rel} is not what this tree gives; run `make review-operator-packet`")
        return 1 if stale else 0
    for rel, text in files.items():
        (ROOT / rel).write_text(text, encoding="utf-8")
        print(f"wrote {rel}")
    print("review-operator-packet: no review evidence created; nothing decided")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
