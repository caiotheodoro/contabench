"""Consolidated execution matrix for the open operator/professional evidence packets.

The artifact joins, without executing them, the committed professional-review,
legal-evidence, strict-parsing, loss-profile and H4 packets. For each track it binds the
executable packet by hash, copies the open evidence predicates, names the exact actor and
ask, states what would accept the answer or evidence, points at the committed consequence
pricing, and states what rehearsal evidence does not cover.

    build [--write]   compare (or rewrite) data/manifests/operator_evidence_execution_matrix.json
                      and the generated block of docs/OPERATOR_EVIDENCE_EXECUTION_MATRIX.md
    status            print the open asks; exit 2 while any ask remains open

This script contacts nobody, fetches nothing, calls no model, builds no test_frozen item,
enrolls no key, signs nothing and decides nothing. It is an index of evidence obligations,
never evidence that those obligations were met.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT_REL = "data/manifests/operator_evidence_execution_matrix.json"
DOC_REL = "docs/OPERATOR_EVIDENCE_EXECUTION_MATRIX.md"
BEGIN = "<!-- BEGIN GENERATED: operator-evidence-execution-matrix -->"
END = "<!-- END GENERATED: operator-evidence-execution-matrix -->"
DECISION = "DECISIONS.md D267"

INPUTS = {
    "evidence_completion_matrix": "data/manifests/evidence_completion_matrix.json",
    "operator_decision_register": "data/manifests/operator_decision_register.json",
    "operator_decision_agenda": "data/manifests/operator_decision_agenda.json",
    "review_production_path": "data/manifests/review_production_path.json",
    "review_operator_packet": "data/manifests/review_operator_packet.json",
    "review_blind_minimum": "data/manifests/review_blind_minimum.json",
    "legal_acquisition_plan": "data/legal_archive/acquisition_plan.json",
    "legal_acquisition_ledger": "data/legal_archive/acquisition_ledger.json",
    "legal_answer_intake": "data/manifests/reviewer_answer_intake.json",
    "legal_answer_ledger": "data/legal_archive/answer_ledger.json",
    "legal_l234_review_evidence": "data/manifests/legal_l234_review_evidence.json",
    "legal_prototype_tests": "data/manifests/legal_l234_prototype_tests.json",
    "strict_signoff": "data/manifests/strict_json_signoff.json",
    "strict_decision_evidence": "data/manifests/strict_json_decision_evidence.json",
    "strict_pair_readiness": "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
    "strict_policy_consequences": "data/manifests/strict_json_policy_consequences.json",
    "strict_migration_rehearsal": "data/manifests/strict_json_migration_rehearsal.json",
    "loss_profile_sensitivity": "data/manifests/loss_profile_sensitivity.json",
    "loss_profile_deepening": "data/manifests/loss_profile_decision_deepening.json",
    "h4_signoff": "data/manifests/h4_signoff.json",
    "h4_operator_key": "data/manifests/h4_operator_key.json",
    "h4_signoff_packet": "data/manifests/h4_signoff_packet.json",
    "h4_signoff_rehearsal": "data/manifests/h4_signoff_rehearsal.json",
}

TRACK_IDS = [
    "professional_review_minimum_blind",
    "legal_l234_sources_and_answers",
    "strict_parsing_unwalked_pairs_and_signoff",
    "loss_profile_choices",
    "h4_reading_signoff",
]


class MatrixError(Exception):
    pass


def _json(root: Path, rel: str) -> Any:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _artifact(rel: str, what: str) -> dict[str, str]:
    return {"path": rel, "what_it_prices_or_controls": what}


def _ask(
    *,
    actor: str,
    kind: str,
    exact_ask: str,
    state: str,
    acceptance: list[str],
    evidence_now: str,
    consequence: dict[str, Any],
    rehearsal_gap: str,
    packet: str,
    forbidden: list[str],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    row = {
        "actor": actor,
        "kind": kind,
        "exact_ask": exact_ask,
        "state": state,
        "acceptance_criteria": acceptance,
        "evidence_now": evidence_now,
        "consequence_pricing": consequence,
        "rehearsal_gap": rehearsal_gap,
        "authoritative_packet": packet,
        "forbidden_substitutes": forbidden,
        "not_permission": True,
    }
    if extra:
        row.update(extra)
    return row


def _register_rows(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in data["operator_decision_register"]["rows"]}


def _agenda_rows(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        row["id"]: row for row in data["operator_decision_agenda"]["unrowed_decision_gate_items"]
    }


def _matrix_domain(data: dict[str, Any], ident: str) -> dict[str, Any]:
    for row in data["evidence_completion_matrix"]["domains"]:
        if row["id"] == ident:
            return row
    raise MatrixError(f"evidence completion matrix lacks domain {ident}")


def _completion_rows(domain: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "predicate": name,
            "state": row["state"],
            "evidence_now": row["evidence_now"],
            "required_evidence": row["required_evidence"],
        }
        for name, row in domain["completion_predicates"].items()
        if row["blocks_completion"]
    ]


def _register_consequence(row: dict[str, Any] | None, fallback_artifact: str) -> dict[str, Any]:
    if row is None:
        return {
            "artifacts": [_artifact(fallback_artifact, "the authoritative packet for this ask")],
            "options": [],
            "touches": [],
        }
    return {
        "artifacts": [_artifact(fallback_artifact, "the authoritative packet for this ask")],
        "options": row.get("options", []),
        "touches": row.get("consequences", []),
        "recorded_by": row.get("recorded_by"),
    }


def _professional(data: dict[str, Any]) -> dict[str, Any]:
    production = data["review_production_path"]
    packet = data["review_operator_packet"]
    blind = data["review_blind_minimum"]
    register = _register_rows(data)
    agenda = _agenda_rows(data)
    domain = _matrix_domain(data, "professional_review_minimum_blind")
    asks: list[dict[str, Any]] = []

    for open_row in production["operator_decisions_open"]:
        qid = open_row["id"]
        register_row = None
        agenda_row = agenda.get(f"gate:{qid}") or agenda.get(qid)
        if qid.startswith("blind-minimum-Q"):
            suffix = qid.rsplit("Q", 1)[-1]
            register_row = register.get(f"review-q{suffix}")
        elif qid == "review-adjudicator":
            register_row = register.get("review-q4")
        source = register_row or agenda_row
        options = []
        touches: list[Any] = []
        if register_row:
            options = register_row.get("options", [])
            touches = register_row.get("consequences", [])
        elif agenda_row:
            options = agenda_row.get("options", [])
            touches = [
                {
                    "what": agenda_row.get("consequences_of_no_decision"),
                    "path": agenda_row.get("gate"),
                }
            ]
        asks.append(
            _ask(
                actor="operator",
                kind="operator_decision",
                exact_ask=open_row["question"],
                state="open_decision",
                acceptance=[
                    "a dated DECISIONS.md entry answers this exact question before any production kit is sent; 'leave as registered' is an answer where the packet admits it",
                    "an answer that changes a review rule moves CONTRACTS.md section 10 and the scorer in the same committed decision; an answer that does not leaves them byte-identical",
                    "the decision is visible to make review-production-status and the packet is regenerated before any kit is built",
                ],
                evidence_now=f"the production path still lists {qid} as operator_decision_open",
                consequence={
                    "artifacts": [
                        _artifact(
                            open_row.get("packet", "docs/REVIEW_PROTOCOL.md"),
                            "review protocol, exact kit binding, refusal classes and rollback",
                        ),
                        _artifact(
                            "data/manifests/review_blind_minimum.json",
                            "minimum-blind candidate rules and the demonstrated weakness of the loose registered gate",
                        ),
                    ],
                    "options": options,
                    "touches": touches,
                    "source_row": source or {},
                },
                rehearsal_gap=(
                    "the blind-minimum scenarios and production-path controls are scripted; "
                    "they demonstrate the weakness and the plumbing but contain no professional answer"
                ),
                packet=open_row.get("packet", "docs/REVIEW_PROTOCOL.md"),
                forbidden=[
                    "sending a kit while this operator question is open",
                    "letting a scorer report or adjudication answer the operator question retroactively",
                ],
                extra={"id": qid, "read_from": open_row.get("read_from")},
            )
        )

    for slot in ("A", "B"):
        slot_packet = packet["intake_lines"]["slots"][slot]
        asks.append(
            _ask(
                actor="the independent professional engaged for this slot",
                kind="professional_evidence",
                exact_ask=(
                    "answer the blind pass alone, in the order of the slot's caderno.md, without "
                    "the repository, the other slot, gold or AI assistance, and return exactly one UTF-8 respostas.json"
                ),
                state="missing_evidence",
                acceptance=[
                    f"the returned bytes pass make review-check before import and are copied unchanged to data/review/responses/{slot}.json",
                    "the file declares reviewer_kind professional, carries the attestation, follows the slot order and violates no pseudonym or identifier rule",
                    f"the operator writes a REVIEW-INTAKE line binding the response hash to archive {slot_packet['archive_sha256']} and the full sending commit",
                    "no gold, adjudication worksheet or report exists before both blind responses are fixed",
                ],
                evidence_now=f"data/review/responses holds no file for slot {slot}",
                consequence={
                    "artifacts": [
                        _artifact(
                            "data/manifests/review_operator_packet.json",
                            "archive/file hashes, exact import and intake binding, refusal classes and rollback",
                        )
                    ],
                    "archive_sha256": slot_packet["archive_sha256"],
                    "response_template_sha256": slot_packet["response_template_sha256"],
                    "hard_stops": packet["hard_stops"],
                },
                rehearsal_gap=(
                    "dry runs, plantings and file-set fixed points exercise refusals only; "
                    "they do not measure reviewer agreement or gold error"
                ),
                packet="docs/REVIEW_OPERATOR_PACKET.md",
                forbidden=[
                    "repairing malformed reviewer bytes",
                    "treating a self-declared professional kind as external proof of identity",
                    "copying a response by hand rather than importing it",
                ],
                extra={"id": f"professional-blind-response-{slot}", "slot": slot},
            )
        )

    asks.append(
        _ask(
            actor="the adjudicator required by the operator's answer",
            kind="professional_evidence",
            exact_ask=(
                "resolve every open item and disputed convention only after both blind response "
                "files are fixed, using the scorer-built worksheet and a legal basis plus a decision entry for each verdict"
            ),
            state="missing_evidence",
            acceptance=[
                "data/review/adjudication.json is the scorer-rebuilt worksheet with only verdict keys filled",
                "every verdict is gold_right, gold_wrong or item_defective and names each reviewer's own position and the adjudicators",
                "data/review/report.json is rebuilt by make review-score and satisfies the operator-registered blind/resolution and random-part rules",
            ],
            evidence_now="there is no production adjudication worksheet or scorer report",
            consequence={
                "artifacts": [
                    _artifact(
                        "data/manifests/review_blind_minimum.json",
                        "priced candidate minimum-blind rules and the registered-gate weakness",
                    ),
                    _artifact(
                        "data/manifests/review_production_path.json",
                        "binding-chain, refusal and report-reconstruction consequences",
                    ),
                ],
                "registered_weakness": blind["owner_professional_decision_packet"][
                    "registered_weakness"
                ],
            },
            rehearsal_gap=(
                "the zero-blind-concordance scenario shows what the loose gate would pass; "
                "it is not a production report and does not choose the repair"
            ),
            packet="docs/REVIEW_PRODUCTION_PATH.md",
            forbidden=[
                "adjudicating before both blind responses are fixed",
                "counting unblinded resolution as blind agreement",
                "editing the worksheet rather than rebuilding it from responses",
            ],
            extra={"id": "professional-adjudication-and-report"},
        )
    )

    execution = [
        {
            "phase": row["phase"],
            "actor": row["actor"],
            "commands": row["commands"],
            "completion": row["completion"],
            "do_not": row["do_not"],
        }
        for row in packet["execution"]
    ]
    return {
        "id": "professional_review_minimum_blind",
        "title": "Professional review and the minimum-blind weakness",
        "executable_packet_index": execution,
        "missing_evidence_matrix": _completion_rows(domain),
        "asks": asks,
        "consequence_pricing_index": [
            {
                "artifact": "data/manifests/review_blind_minimum.json",
                "prices_or_controls": "candidate minimum-blind rules against scripted responses and the registered gate",
                "not_a_price_of": "professional judgement or actual gold error",
            },
            {
                "artifact": "data/manifests/review_operator_packet.json",
                "prices_or_controls": "archive bytes, intake binding, refusal classes, rollback and hard stops",
                "not_a_price_of": "whether a reviewer was engaged or answered",
            },
        ],
        "rehearsal_gaps": [
            "no blind professional answer exists; every concordance number is scripted",
            "the incomplete-round archive gap is a hard stop, not a rehearsed repair",
            "reviewer identity is outside the tree and is not established by a response-file declaration",
        ],
    }


def _legal(data: dict[str, Any]) -> dict[str, Any]:
    plan = data["legal_acquisition_plan"]
    intake = data["legal_answer_intake"]
    evidence = data["legal_l234_review_evidence"]
    register = _register_rows(data)
    domain = _matrix_domain(data, "legal_l234_sources_and_answers")
    asks: list[dict[str, Any]] = []

    for target_id in plan["acquisition_order"]:
        target = plan["targets"][target_id]
        if target.get("kind") == "act":
            target_label = target["act"]
            findings = ", ".join(target.get("named_under", []))
        elif target.get("kind") == "veto_message":
            target_label = f"the veto message target {target_id}"
            findings = "the vetoed lines the packets quote"
        else:
            raise MatrixError(f"acquisition-order target {target_id} has unknown kind")
        asks.append(
            _ask(
                actor="owner/operator or the person a dated S2 entry delegates",
                kind="source_evidence",
                exact_ask=(
                    f"acquire, inspect before ingest, and distinct-UTC-day recheck {target_label} "
                    f"for {findings}"
                ),
                state="missing_evidence",
                acceptance=[
                    "a dated S2 decision names the targets, actor and day before any fetch",
                    "acquisition-ledger records carry the schema, source address, fetch time, token-stripped content hash and committed page path required by the plan",
                    "a second record on a distinct UTC day exists and either matches by the plan's identity rule or both differing records remain disclosed",
                    "the raw response body is never committed and the inspect-before-ingest scaffold is used",
                ],
                evidence_now="the acquisition ledger has zero records",
                consequence={
                    "artifacts": [
                        _artifact(
                            "data/legal_archive/acquisition_plan.json",
                            "target order, linked addresses, provenance schema, distinct-day recheck and refusals",
                        )
                    ],
                    "candidate_addresses": target.get("candidate_addresses", []),
                    "only_in_an_editorial_note": target.get("only_in_an_editorial_note"),
                },
                rehearsal_gap=(
                    "the execution packet is offline scaffold and refusal design; no fetch or "
                    "distinct-day recheck has rehearsed the live source obligation"
                ),
                packet="docs/LEGAL_SOURCE_EXECUTION_PACKET.md",
                forbidden=[
                    "treating a linked address as permission to ingest without the S2 entry",
                    "treating a fetched page as a legal conclusion or a chosen policy",
                    "using a model summary instead of the source record",
                ],
                extra={"id": f"legal-source-{target_id}", "target": target_id},
            )
        )

    schema = intake["schema"]
    for qid, question in sorted(intake["index"]["questions"].items()):
        asks.append(
            _ask(
                actor="tax professional",
                kind="professional_answer",
                exact_ask=question["text_pt"],
                state="missing_evidence",
                acceptance=[
                    "one answer-ledger record names this question, one offered alternative or outra with other_text, a non-empty provision, answered_on, provenance and the dated intake decision",
                    "the record passes the intake schema and channel-separation refusal exactly",
                    "the answer is transcribed from the professional's filled sheet; the ledger record itself is not the policy decision",
                ],
                evidence_now="the answer ledger has zero records and the intake says no answer is in the tree",
                consequence={
                    "artifacts": [
                        _artifact(
                            question["document"],
                            "the committed Portuguese question sheet this row is read from",
                        ),
                        _artifact(
                            "data/manifests/reviewer_answer_intake.json",
                            "the mechanical consequence of each answer on policies and acquisition obligations",
                        ),
                    ],
                    "letters": question["letters"],
                    "alternatives_pt": question["alternatives_pt"],
                    "required_record_fields": schema["required"],
                },
                rehearsal_gap=(
                    "the intake schema and consequence engine were cross-checked mechanically, "
                    "but no professional has been asked and no answer-correction protocol exists"
                ),
                packet=question["document"],
                forbidden=[
                    "asking through or mentioning the blind professional-review channel",
                    "rewriting the professional's answer into a preferred alternative",
                    "reading an unanswered question as evidence for a policy",
                ],
                extra={
                    "id": f"legal-professional-answer-{qid}",
                    "question_id": qid,
                    "finding": question.get("finding"),
                    "section": question.get("section"),
                    "target": question.get("target"),
                    "question_kind": question["kind"],
                },
            )
        )

    for rid in ("legal-l2", "legal-l3", "legal-l4"):
        row = register[rid]
        asks.append(
            _ask(
                actor="owner/operator",
                kind="operator_decision",
                exact_ask=row["question"],
                state="open_decision",
                acceptance=[
                    "a dated owner/operator decision chooses or explicitly scopes out the policy after the source and professional evidence it relies on is named",
                    "the entry carries the closure signing line and names every consequential corpus, gold, proof, test or receipt obligation",
                    "the chosen consequences are executed or explicitly shown not required; prototype patches are not applied merely by this matrix",
                ],
                evidence_now=f"operator decision register row {rid} is undecided",
                consequence=_register_consequence(
                    row, "data/manifests/legal_l234_review_evidence.json"
                ),
                rehearsal_gap=(
                    "prototype patches were applied and reversed in scratch to price consequences; "
                    "they are not legal correctness and are not the tree's law"
                ),
                packet=row["packet"],
                forbidden=[
                    "choosing from prototype convenience rather than evidence",
                    "treating an answer-ledger row as itself the owner decision",
                ],
                extra={"id": rid, "register_row": rid},
            )
        )

    asks.append(
        _ask(
            actor="owner/operator",
            kind="operator_decision",
            exact_ask=(
                "decide the correction protocol for a recorded professional answer before the first "
                "answer needs correction, including withdrawal and replacement rather than silent editing"
            ),
            state="open_decision",
            acceptance=[
                "a dated decision entry names how a wrong transcription or superseded professional answer is withdrawn, replaced and propagated",
                "the protocol preserves the original ledger record and channel separation",
            ],
            evidence_now="the intake manifest says no correction protocol exists",
            consequence={
                "artifacts": [
                    _artifact(
                        "data/manifests/reviewer_answer_intake.json",
                        "one-answer-perquestion refusal and the open correction-protocol limit",
                    )
                ],
                "options": [],
                "touches": [],
            },
            rehearsal_gap="no recorded answer exists, so no correction path has been exercised even in rehearsal",
            packet="docs/REVIEWER_ANSWER_INTAKE.md",
            forbidden=[
                "editing a committed answer record silently",
                "using a corrected answer without preserving provenance",
            ],
            extra={"id": "legal-answer-correction-protocol"},
        )
    )

    prototype_rows = []
    for key, proto in sorted(evidence["prototypes"]["prototypes"].items()):
        prototype_rows.append(
            {
                "prototype": key,
                "patch": proto["patch"],
                "files_the_patch_edits": proto["files_the_patch_edits"],
                "engine_fingerprint_moves": proto["engine_fingerprint_moves"],
                "rfb_receipt_fingerprint_moves": proto["rfb_receipt_fingerprint_moves"],
                "reversed_patch_restores_every_byte": proto["reversed_patch_restores_every_byte"],
                "probe_cells_that_differ_from_the_tree": proto[
                    "probe_cells_that_differ_from_the_tree"
                ],
            }
        )
    return {
        "id": "legal_l234_sources_and_answers",
        "title": "Legal L2/L3/L4 source acquisition, professional answers and owner policies",
        "executable_packet_index": plan["steps"],
        "missing_evidence_matrix": _completion_rows(domain),
        "asks": asks,
        "consequence_pricing_index": [
            {
                "artifact": "data/manifests/legal_l234_review_evidence.json",
                "prices_or_controls": "source-editing policies as reversible prototype patches, moved items, probe cells and answer-to-policy implications",
                "prototype_rows": prototype_rows,
                "delegated_act_lines_without_candidate_addresses": sorted(
                    key
                    for key, row in plan["targets"].items()
                    if row.get("kind") == "delegated_act" and not row.get("candidate_addresses")
                ),
                "not_a_price_of": "legal correctness or the owner's policy choice",
            },
            {
                "artifact": "data/manifests/legal_l234_prototype_tests.json",
                "prices_or_controls": "one recorded focused test-file run against each prototype patch",
                "is_the_full_suite": data["legal_prototype_tests"].get("is_the_full_suite"),
                "not_a_price_of": "the full test suite or current validation",
            },
        ],
        "rehearsal_gaps": [
            "no legal source is fetched or rechecked",
            "no professional answer exists and the correction protocol is undecided",
            "prototype tests are a recorded focused run, not the full suite",
        ],
    }


def _strict(data: dict[str, Any]) -> dict[str, Any]:
    readiness = data["strict_pair_readiness"]
    signoff = data["strict_signoff"]
    register = _register_rows(data)
    domain = _matrix_domain(data, "strict_parsing_unwalked_pairs_and_signoff")
    asks: list[dict[str, Any]] = []

    for rid in ("strict-amount-type", "strict-t1-real-envelope"):
        row = register[rid]
        asks.append(
            _ask(
                actor="operator",
                kind="operator_decision",
                exact_ask=row["question"],
                state="open_decision",
                acceptance=[
                    "the operator answers both strict-parsing choices together in one decision and one SIGNS-STRICT-JSON line",
                    "the answer follows accepted evidence for the exact pair being signed and names consequences, binding and rollback",
                    "the filled strict_json_signoff.json passes make strict-json-signoff-check before any migration is applied",
                ],
                evidence_now=f"operator decision register row {rid} is undecided and the strict signoff is unsigned",
                consequence=_register_consequence(
                    row, "data/manifests/strict_json_policy_consequences.json"
                ),
                rehearsal_gap=(
                    "single-axis migration rehearsals do not walk every composition of the two choices; "
                    "an unwalked pair cannot be signed from those rehearsals"
                ),
                packet=row["packet"],
                forbidden=[
                    "signing one strict choice before the other",
                    "treating evidence production for a pair as adoption of that pair",
                ],
                extra={"id": rid, "register_row": rid},
            )
        )

    candidates = []
    for row in readiness["pair_selection_matrix"]:
        candidates.append(
            {
                "pair": row["pair"],
                "scenario": row["scenario"],
                "selection": row["selection"],
                "predicted_consequences": row["predicted_consequences"],
                "evidence_state_today": row["evidence_state_today"],
            }
        )
    asks.extend(
        [
            _ask(
                actor="operator",
                kind="operator_decision",
                exact_ask=(
                    "select which unwalked strict-parsing pair or pairs will be rehearsed, expressly "
                    "without adopting either policy of the pair"
                ),
                state="open_decision",
                acceptance=[
                    "a dated operator entry names the selected pair and states that walking it is evidence production, not adoption",
                    "the selection is visible in the readiness package before any harness migration or run",
                ],
                evidence_now="every pair-selection row is undecided",
                consequence={
                    "artifacts": [
                        _artifact(
                            "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
                            "pair-selection states, missing scenarios, machine controls and command blocks",
                        )
                    ],
                    "pair_candidates": candidates,
                },
                rehearsal_gap="no pair has walked_as evidence in the signature-gate matrix",
                packet="docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md",
                forbidden=[
                    "walking whichever pair is easiest without recording the selection",
                    "inferring a composition from one-axis walks",
                ],
                extra={"id": "strict-unwalked-pair-selection"},
            ),
            _ask(
                actor="operator/session only under the operator selection",
                kind="evidence_precondition",
                exact_ask=(
                    "add the selected pair's missing composition scenario and durable per-run artifact "
                    "handling to the rehearsal harness, with rollback copies and regenerated strict followers"
                ),
                state="blocked_by_open_decision",
                acceptance=[
                    "the committed harness contains the selected composition scenario and preserves per-run outputs required by the protocol",
                    "the migration harness change itself is recorded in the dated entry and the old rehearsal is treated as stale until replaced",
                ],
                evidence_now=(
                    "the committed harness lacks the proposed scenarios and finished copies are removed without durable per-run names"
                ),
                consequence={
                    "artifacts": [
                        _artifact(
                            "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
                            "exact missing scenarios and harness blockers",
                        )
                    ],
                    "missing_scenarios": sorted(
                        {
                            row["scenario"]["name"]
                            for row in readiness["pair_selection_matrix"]
                            if not row["scenario"]["present_in_committed_harness"]
                        }
                    ),
                },
                rehearsal_gap="the missing composition scenarios exist only as design rows, not as walked harness scenarios",
                packet="docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md",
                forbidden=[
                    "editing the harness before the operator selection",
                    "using a scratch-only scenario as committed evidence",
                ],
                extra={"id": "strict-harness-composition-migration"},
            ),
            _ask(
                actor="operator",
                kind="operator_decision",
                exact_ask=(
                    "settle the second-machine or second-environment ruling and interpreter matrix required "
                    "for the four-run unwalked-pair protocol"
                ),
                state="open_decision",
                acceptance=[
                    "the operator names the controlled machines/interpreters or the accepted substitute before execution",
                    "the runtime helper records machine and interpreter context for every run",
                ],
                evidence_now="the second machine and hosted-runner status are not settled",
                consequence={
                    "artifacts": [
                        _artifact(
                            "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
                            "machine/interpreter controls and blocked readiness",
                        )
                    ]
                },
                rehearsal_gap="the base rehearsal ran on one machine and one interpreter family; it is not the four-run matrix",
                packet="docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md",
                forbidden=[
                    "calling two runs on the same uncontrolled environment a matrix without the operator's ruling"
                ],
                extra={"id": "strict-runtime-matrix-ruling"},
            ),
            _ask(
                actor="operator/session only under the recorded selections",
                kind="evidence_action",
                exact_ask=(
                    "execute, archive and compare the four durable unwalked-pair rehearsal runs exactly "
                    "under the protocol, including dry-run controls, restoration comparison and evidence assessment"
                ),
                state="missing_evidence",
                acceptance=[
                    "every protocol condition in the operator signature checklist is true for R1 to R4",
                    "evidence-assessment.json resolves unevaluated conditions and reaches the exact pair's signable_evidence or rejects it",
                    "no rerun is used to make a failure disappear",
                ],
                evidence_now="no run of the four-run matrix exists",
                consequence={
                    "artifacts": [
                        _artifact(
                            "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
                            "command ids, durable paths, evidence rules and checklist",
                        )
                    ],
                    "command_ids_blocked_today": [
                        row["id"] for row in readiness["commands"] if row.get("blocked_today")
                    ],
                    "evidence_rules": readiness["evidence_rules"],
                },
                rehearsal_gap="the readiness package prints commands but has executed no rehearsal, dry run or matrix",
                packet="docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md",
                forbidden=[
                    "a successful scratch run without durable archives",
                    "collecting harness facts while protocol conditions remain unevaluated",
                ],
                extra={"id": "strict-four-run-matrix-evidence"},
            ),
        ]
    )
    return {
        "id": "strict_parsing_unwalked_pairs_and_signoff",
        "title": "Strict parsing: unwalked pair evidence and unsigned joint signoff",
        "executable_packet_index": [
            {
                "id": row["id"],
                "phase": row["phase"],
                "run": row.get("run"),
                "writes": row["writes"],
                "blocked_today": row["blocked_today"],
            }
            for row in readiness["commands"]
        ],
        "missing_evidence_matrix": _completion_rows(domain),
        "asks": asks,
        "consequence_pricing_index": [
            {
                "artifact": "data/manifests/strict_json_policy_consequences.json",
                "prices_or_controls": "row-level and interaction consequences of each strict policy and pair",
                "not_a_price_of": "which policy should be chosen",
            },
            {
                "artifact": "data/manifests/strict_json_decision_evidence.json",
                "prices_or_controls": "prediction-against-walk, composition, restoration and signature-gate coverage",
                "not_a_price_of": "unwalked-pair evidence or authority to sign",
            },
        ],
        "rehearsal_gaps": readiness["not_done"]
        + [
            f"base rehearsal not_rehearsed: {', '.join(data['strict_migration_rehearsal']['not_rehearsed'])}",
            f"strict signoff status is {signoff['status']}",
        ],
    }


def _loss(data: dict[str, Any]) -> dict[str, Any]:
    register = _register_rows(data)
    sensitivity = data["loss_profile_sensitivity"]
    deepening = data["loss_profile_deepening"]
    loss_ids = [
        "loss-risk-adjusted-c-under",
        "loss-selic-interest",
        "loss-self-correction-charge",
        "loss-c-over-friction",
        "loss-principal",
        "loss-h5-lists-risk-adjusted",
        "loss-h5-wording",
    ]
    asks: list[dict[str, Any]] = []
    choice_key_by_row = {
        "loss-risk-adjusted-c-under": "risk_adjusted_c_under",
        "loss-selic-interest": "selic_interest",
        "loss-self-correction-charge": "self_correction_charge",
        "loss-c-over-friction": "c_over_friction",
        "loss-principal": "principal",
        "loss-h5-lists-risk-adjusted": "h5_lists_risk_adjusted",
    }
    for rid in loss_ids:
        row = register[rid]
        choice_key = choice_key_by_row.get(rid)
        choice = sensitivity["choices"].get(choice_key, {}) if choice_key else {}
        levels = choice.get("levels", [])
        adoption_levels = [
            x for x in deepening["adoption"]["levels"] if x.get("choice") == choice_key
        ]
        if rid == "loss-h5-wording":
            consequence_extra = {
                "significance_readings": deepening["significance_readings"],
                "adoption_level_count": 0,
            }
        else:
            consequence_extra = {
                "levels": [
                    {
                        "level": level["level"],
                        "is_registered": level["is_registered"],
                        "profiles": sorted(level.get("profiles", {})),
                    }
                    for level in levels
                ],
                "adoption_level_count": len(adoption_levels),
                "adoption_profiles_moved": sorted(
                    {
                        profile
                        for level in adoption_levels
                        for profile in level.get("profiles_moved", [])
                    }
                ),
            }
        consequence = _register_consequence(row, "data/manifests/loss_profile_sensitivity.json")
        consequence["artifacts"].extend(
            [
                _artifact(
                    "data/manifests/loss_profile_decision_deepening.json",
                    "joint interactions, fee sensitivity, H5 readings, adoption commands and rollback consequences",
                )
            ]
        )
        consequence.update(consequence_extra)
        asks.append(
            _ask(
                actor="operator",
                kind="operator_decision",
                exact_ask=row["question"],
                state="open_decision",
                acceptance=[
                    "a dated operator entry answers this row by a value or by the word convention, with source or convention wording",
                    "the answer names and executes the follower rebuilds for every moved typed value, citation, contract row, pre-registration line or fingerprint",
                    "the decision is made before H4 signing and before the pre-registration tag",
                ],
                evidence_now=f"operator decision register row {rid} is undecided",
                consequence=consequence,
                rehearsal_gap=(
                    "the pricing uses floor, number-only and scripted answers on dev/val_cal; "
                    "it is decision evidence, not model evidence and not a professional/legal derivation"
                ),
                packet=row["packet"],
                forbidden=[
                    "choosing a level because it improves a benchmark result",
                    "treating an unweighted coefficient enumeration as a statistical sample or recommendation",
                ],
                extra={"id": rid, "register_row": rid},
            )
        )
    asks.append(
        _ask(
            actor="operator/session only as the operator entries direct",
            kind="conditional_followthrough",
            exact_ask=(
                "after any adopted loss level moves a typed value, execute the ordered derivation, "
                "sensitivity, deepening, number-channel, H4 and gold/fingerprint follower rebuilds named by the adoption packet"
            ),
            state="blocked_by_open_decision",
            acceptance=[
                "every command conditional on the adopted level runs in the order of the deepening artifact",
                "any moved gold hash or fingerprint is disclosed in the dated entry; no RFB receipt claim is made unless its own file set moved",
            ],
            evidence_now="all loss-profile rows are undecided, so no adoption follower sequence is owed yet",
            consequence={
                "artifacts": [
                    _artifact(
                        "data/manifests/loss_profile_decision_deepening.json",
                        "ordered adoption commands, fingerprints, rollback and lines touched",
                    )
                ],
                "commands": deepening["adoption"]["commands"],
            },
            rehearsal_gap="the follower sequence is priced but no adoption has rehearsed it on the real tree",
            packet="docs/LOSS_PROFILE_DECISION_DEEPENING.md",
            forbidden=["running adoption followers as if a level had been chosen"],
            extra={"id": "loss-adoption-follower-rebuild"},
        )
    )
    return {
        "id": "loss_profile_choices",
        "title": "Loss-profile choices feeding H4 and the pre-registration",
        "executable_packet_index": [
            {
                "phase": "read derivation, sensitivity and deepening checks",
                "commands": [
                    "make loss-profile-derivation-check",
                    "make loss-profile-sensitivity-check",
                    "make loss-profile-deepening-check",
                ],
                "completion": "the committed packets are current; they decide nothing",
            },
            {
                "phase": "operator decision entries",
                "commands": [],
                "completion": "every loss row has a dated answer before H4 signing and the tag",
            },
            {
                "phase": "conditional follower rebuild",
                "commands": deepening["adoption"]["commands"],
                "completion": "only after adoption, every follower the entry names is rebuilt or ruled out",
            },
        ],
        "missing_evidence_matrix": [
            {
                "predicate": "loss_profile_rows_answered_before_h4_and_tag",
                "state": "no",
                "evidence_now": "all seven loss rows in the operator register are undecided",
                "required_evidence": "dated operator entries answering every loss-profile row and executing their stated consequences",
            }
        ],
        "asks": asks,
        "consequence_pricing_index": [
            {
                "artifact": "data/manifests/loss_profile_sensitivity.json",
                "prices_or_controls": "each coefficient level on floor, number-only and scripted answers over dev and val_cal",
                "not_a_price_of": "the correct legal/economic coefficient or a recommendation",
            },
            {
                "artifact": "data/manifests/loss_profile_decision_deepening.json",
                "prices_or_controls": "joint choices, fee grid, H5 readings, bootstrap sensitivity, adoption followers and rollback",
                "not_a_price_of": "model evidence or a loss-profile choice",
            },
        ],
        "rehearsal_gaps": [
            "no professional has read the derivation",
            "no adoption follower sequence has run on the real tree because no level is adopted",
            "the loss artifacts call no model and build no test_frozen item",
        ],
    }


def _h4(data: dict[str, Any]) -> dict[str, Any]:
    packet = data["h4_signoff_packet"]
    rehearsal = data["h4_signoff_rehearsal"]
    key = data["h4_operator_key"]
    signoff = data["h4_signoff"]
    domain = _matrix_domain(data, "h4_reading_signoff")
    asks: list[dict[str, Any]] = []

    for axis, spec in sorted(packet["axes"].items()):
        asks.append(
            _ask(
                actor="operator",
                kind="operator_decision",
                exact_ask=f"choose the H4 reading level for axis {axis}",
                state="open_decision",
                acceptance=[
                    "the filled H4 record names one level of this axis and states the consequence of that choice",
                    "the choice is supported by implemented h4-reading machinery and pre-registration wording, or the operator first makes the explicit change the decision names",
                    "the choice is made after the loss-profile phase whose audit_strict premise the committed packet uses",
                ],
                evidence_now="the H4 signoff record is unsigned and the packet chooses nothing",
                consequence={
                    "artifacts": [
                        _artifact(
                            "data/manifests/h4_signoff_packet.json",
                            "scripted matrix consequences, conservative-order evidence and wording/implementation gaps",
                        )
                    ],
                    "levels": spec["levels"],
                    "draft_level": spec["draft_level"],
                    "levels_with_no_wording_in_the_draft": spec[
                        "levels_with_no_wording_in_the_draft"
                    ],
                    "scenarios_where_it_changes_the_verdict_from_draft": spec[
                        "scenarios_where_it_changes_the_verdict_from_draft"
                    ],
                },
                rehearsal_gap=(
                    "all matrix rows are mock/scripted; they show sensitivity of the verdict, "
                    "not the behaviour of any model"
                ),
                packet="docs/H4_SIGNOFF_PACKET.md",
                forbidden=[
                    "treating a conservative ordering as a recommendation",
                    "signing a level the implementation or draft does not support without first changing them openly",
                ],
                extra={"id": f"h4-axis-{axis}", "axis": axis},
            )
        )

    asks.extend(
        [
            _ask(
                actor="operator",
                kind="operator_decision",
                exact_ask="choose the disposition of the uninformative-confidence control",
                state="open_decision",
                acceptance=[
                    "the signed record names accepted_as_a_stated_limit or refused_by_the_signed_reading",
                    "the disposition is consistent with the signed H4 reading and stated in the decision entry",
                ],
                evidence_now="no H4 record is signed",
                consequence={
                    "artifacts": [
                        _artifact(
                            "data/manifests/h4_signoff_packet.json",
                            "planted uninformative-confidence control and its cells",
                        )
                    ],
                    "dispositions": packet["signature"]["dispositions_of_the_control"],
                    "control": packet["confidence_control"],
                },
                rehearsal_gap="the control is planted scenario evidence, not model calibration evidence",
                packet="docs/H4_SIGNOFF_PACKET.md",
                forbidden=["ignoring the control because the planted scenario is unfavorable"],
                extra={"id": "h4-confidence-control-disposition"},
            ),
            _ask(
                actor="the model-evidence track, outside this packet",
                kind="evidence_precondition",
                exact_ask="produce the model selective-prediction evidence the chosen H4 reading interprets",
                state="missing_evidence",
                acceptance=[
                    "committed model-run evidence exists for the reading being signed; scripted matrix rows are not evidence",
                    "the evidence is outside the withdrawn-pilot boundary and satisfies the replay/provenance rules applicable to it",
                ],
                evidence_now="the H4 rehearsal artifact says no model has a selective-prediction figure",
                consequence={
                    "artifacts": [
                        _artifact(
                            "data/manifests/h4_signoff_rehearsal.json",
                            "what a signature would rest on that the tree does not hold",
                        )
                    ]
                },
                rehearsal_gap="the H4 rehearsal signs only mock records in scratch with a public rehearsal key",
                packet="docs/H4_SIGNOFF_REHEARSAL.md",
                forbidden=[
                    "using scripted matrix rows as model evidence",
                    "reviving the withdrawn pilot as current evidence",
                ],
                extra={"id": "h4-model-selective-prediction-evidence"},
            ),
            _ask(
                actor="operator only",
                kind="key_and_attestation",
                exact_ask=(
                    "enroll the operator's ssh-ed25519 key, check its public anchor, inspect the exact "
                    "payload, sign it with that key and write the SIGNS-H4-READING line"
                ),
                state="missing_evidence",
                acceptance=[
                    "data/manifests/h4_operator_key.json is enrolled by the operator and the fingerprint is printed in a dated entry",
                    "make h4-signoff-anchor-check passes against the operator-controlled account at the tag",
                    "data/manifests/h4_signoff.json carries the exact payload attestation and make h4-signoff-check passes",
                ],
                evidence_now=f"operator key status is {key['status']} and H4 signoff status is {signoff['status']}",
                consequence={
                    "artifacts": [
                        _artifact(
                            "data/manifests/h4_signoff_rehearsal.json",
                            "every matrix cell and reversal path rehearsed with a key the gate refuses",
                        )
                    ],
                    "rehearsal_summary": rehearsal["summary"],
                },
                rehearsal_gap=(
                    "the rehearsal key is public and names nobody; a rehearsed scratch signature "
                    "is explicitly refused as an operator attestation"
                ),
                packet="docs/H4_SIGNOFF_REHEARSAL.md",
                forbidden=[
                    "using the rehearsal key as the operator key",
                    "writing the signing line or enrollment for the operator",
                    "signing before the loss-profile and model-evidence prerequisites are satisfied",
                ],
                extra={"id": "h4-operator-key-and-attestation"},
            ),
        ]
    )
    return {
        "id": "h4_reading_signoff",
        "title": "H4 reading, operator key and unsigned attestation",
        "executable_packet_index": [
            {
                "phase": "loss-profile dependency",
                "completion": "all loss-profile rows are answered before H4 signing",
                "commands": ["make loss-profile-deepening-check"],
            },
            {
                "phase": "operator reading and control disposition",
                "completion": "the H4 record names the matrix cell and confidence-control disposition",
                "commands": ["make h4-signoff-template"],
            },
            {
                "phase": "operator key and attestation",
                "completion": "the enrolled key signs the exact payload and the anchor check passes",
                "commands": ["make h4-signoff-payload", "make h4-signoff-check"],
            },
        ],
        "missing_evidence_matrix": _completion_rows(domain),
        "asks": asks,
        "consequence_pricing_index": [
            {
                "artifact": "data/manifests/h4_signoff_packet.json",
                "prices_or_controls": "mock matrix-cell sensitivity, conservative-order readings, wording and implementation gaps",
                "not_a_price_of": "actual model selective prediction or the right H4 reading",
            },
            {
                "artifact": "data/manifests/h4_signoff_rehearsal.json",
                "prices_or_controls": "signature/reversal path coverage and forgery controls with a rehearsal key",
                "not_a_price_of": "operator identity, enrollment or attestation",
            },
        ],
        "rehearsal_gaps": [
            "every packet row is mock/scripted",
            "no operator key is enrolled and no real payload is signed",
            "no model selective-prediction figure exists for the reading",
            "loss-profile assumptions behind the packet remain undecided",
        ],
    }


def build(root: Path = ROOT) -> dict[str, Any]:
    data = {name: _json(root, rel) for name, rel in INPUTS.items()}
    input_rows = {name: {"path": rel, "sha256": _sha(root / rel)} for name, rel in INPUTS.items()}
    tracks = [
        _professional(data),
        _legal(data),
        _strict(data),
        _loss(data),
        _h4(data),
    ]
    problems = []
    review_tree = data["review_production_path"]["tree_today"]
    if review_tree["verdict"] != "refused" or review_tree["stage"] != "designed_not_run":
        problems.append(
            "professional review is no longer in the designed/refused open state this packet consolidates"
        )
    if data["legal_acquisition_ledger"].get("records"):
        problems.append(
            "the legal acquisition ledger is not empty; this open-state matrix must be reread"
        )
    if data["legal_answer_ledger"].get("records"):
        problems.append(
            "the legal answer ledger is not empty; this open-state matrix must be reread"
        )
    if data["strict_signoff"]["status"] != "unsigned":
        problems.append(
            "strict-parsing signoff is not unsigned; this open-state matrix must be reread"
        )
    if data["strict_pair_readiness"]["ready_to_execute"] is not False:
        problems.append(
            "strict-pair readiness no longer refuses execution; this matrix must be reread"
        )
    if (
        data["h4_signoff"]["status"] != "unsigned"
        or data["h4_operator_key"]["status"] != "not_enrolled"
    ):
        problems.append("H4 key/signoff state is no longer the open unsigned/not-enrolled state")
    undecided_loss = [
        row["id"]
        for row in data["operator_decision_register"]["rows"]
        if row["id"].startswith("loss-") and row["decision"] is None
    ]
    if len(undecided_loss) != 7:
        problems.append(
            "the seven loss rows are no longer exactly the open rows this matrix consolidates"
        )
    counts = {}
    for track in tracks:
        counts[track["id"]] = {
            "asks": len(track["asks"]),
            "operator_decisions": sum(row["kind"] == "operator_decision" for row in track["asks"]),
            "professional_or_source_evidence": sum(
                row["kind"] in {"professional_evidence", "professional_answer", "source_evidence"}
                for row in track["asks"]
            ),
            "missing_predicates": len(track["missing_evidence_matrix"]),
        }
    return {
        "schema": "contabench.operator_evidence_execution_matrix.v1",
        "decision": DECISION,
        "what_this_is": (
            "A consolidated, machine-readable execution matrix for the open professional-review, "
            "legal, strict-parsing, loss-profile and H4 evidence obligations. It binds executable "
            "packets by hash, names exact asks and acceptance criteria, indexes consequence pricing, "
            "and separates missing evidence from rehearsal gaps. It decides and performs nothing."
        ),
        "generated_by": "scripts/operator_evidence_execution_matrix.py",
        "no_model_call": True,
        "no_test_frozen_item": True,
        "no_professional_contacted": True,
        "no_legal_source_fetched": True,
        "no_key_enrolled": True,
        "nothing_signed": True,
        "decides_nothing": True,
        "authorizes_nothing": True,
        "production_evidence": False,
        "inputs": input_rows,
        "overall": {
            "complete": False,
            "open_state_matrix": True,
            "track_ids": TRACK_IDS,
            "n_tracks": len(tracks),
            "n_asks": sum(len(row["asks"]) for row in tracks),
            "counts_by_track": counts,
            "operator_actions_are_not_permission": True,
        },
        "tracks": tracks,
        "problems": problems,
        "limits": [
            "This matrix binds and orders committed packets; it does not execute them and does not make their commands permission.",
            "The exact asks are obligations to operator or professional actors. A row is not satisfied by prose, a scratch rehearsal, a model answer or an agent inference.",
            "Consequence-pricing entries are derived from committed floor/scripted/prototype artifacts and are not substantive legal, economic, professional or model evidence.",
            "A future answer, fetch, key or signature makes this open-state matrix stale; the owning packet and this matrix must be reread rather than quietly recolored.",
            "No closure gate, validation debt, CI conversion, RFB refresh, Guard G-b, statute-mutant, named-defect, paper or freeze obligation is closed by this artifact.",
        ],
    }


def _md(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", "<br>")


def render_block(manifest: dict[str, Any]) -> str:
    lines = [
        BEGIN,
        "",
        "Generated by `make operator-evidence-execution-matrix` from committed artifacts; do not edit between the markers.",
        "",
        "This is an execution index of open obligations, not permission and not production evidence. It contacts nobody, fetches nothing, signs nothing and decides nothing.",
        "",
        "| Track | Asks | Operator decisions | Professional/source evidence asks | Missing predicates |",
        "|---|---|---|---|---|",
    ]
    for track in manifest["tracks"]:
        count = manifest["overall"]["counts_by_track"][track["id"]]
        lines.append(
            f"| `{track['id']}` | {count['asks']} | {count['operator_decisions']} | "
            f"{count['professional_or_source_evidence']} | {count['missing_predicates']} |"
        )
    for track in manifest["tracks"]:
        lines += [
            "",
            f"## {track['title']}",
            "",
            "### Missing evidence matrix",
            "",
            "| Predicate | State | Evidence now | Required evidence |",
            "|---|---|---|---|",
        ]
        for row in track["missing_evidence_matrix"]:
            lines.append(
                f"| `{row['predicate']}` | {row['state']} | {_md(row['evidence_now'])} | {_md(row['required_evidence'])} |"
            )
        lines += [
            "",
            "### Exact asks and acceptance criteria",
            "",
            "| Ask | Actor | State | Exact ask | Acceptance criteria | Evidence now |",
            "|---|---|---|---|---|---|",
        ]
        for row in track["asks"]:
            acceptance = "<br>".join(f"• {_md(x)}" for x in row["acceptance_criteria"])
            lines.append(
                f"| `{row['id']}` | {_md(row['actor'])} | `{row['state']}` | {_md(row['exact_ask'])} | {acceptance} | {_md(row['evidence_now'])} |"
            )
        lines += [
            "",
            "### Consequence pricing and rehearsal gaps",
            "",
            "| Artifact | What it prices or controls | Boundary |",
            "|---|---|---|",
        ]
        for row in track["consequence_pricing_index"]:
            boundary = row.get("not_a_price_of") or row.get("not_a_price_of", "see the artifact")
            lines.append(
                f"| `{row['artifact']}` | {_md(row['prices_or_controls'])} | {_md(boundary)} |"
            )
        lines.append("")
        lines.append("Rehearsal gaps:")
        lines += [f"- {_md(row)}" for row in track["rehearsal_gaps"]]
        lines += ["", "Executable packet surface:", ""]
        for row in track["executable_packet_index"][:20]:
            if "phase" in row:
                label = row.get("phase") or row.get("what") or row.get("id")
            else:
                label = row.get("id") or row.get("what")
            actor = row.get("actor") or row.get("whose") or "see packet"
            completion = row.get("completion") or row.get("what") or "see packet"
            lines.append(f"- **{_md(label)}** ({_md(actor)}): {_md(completion)}")
        if len(track["executable_packet_index"]) > 20:
            lines.append(
                f"- plus {len(track['executable_packet_index']) - 20} further machine-indexed rows in the authoritative packet"
            )
    lines += ["", "Problems:", ""]
    lines += [f"- {_md(p)}" for p in manifest["problems"]] or ["- none"]
    lines += ["", "Limits:", ""]
    lines += [f"- {_md(x)}" for x in manifest["limits"]]
    lines += ["", END]
    return "\n".join(lines)


def outputs(root: Path = ROOT) -> tuple[dict[str, str], dict[str, Any]]:
    manifest = build(root)
    doc_path = root / DOC_REL
    doc = doc_path.read_text(encoding="utf-8") if doc_path.is_file() else ""
    if doc.count(BEGIN) != 1 or doc.count(END) != 1 or doc.index(BEGIN) > doc.index(END):
        raise MatrixError(f"{DOC_REL} does not hold one generated block")
    head, rest = doc.split(BEGIN, 1)
    return {
        OUT_REL: render_json(manifest),
        DOC_REL: head + render_block(manifest) + rest.split(END, 1)[1],
    }, manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--write", action="store_true")
    sub.add_parser("status")
    args = parser.parse_args(argv)
    try:
        files, manifest = outputs()
    except (MatrixError, KeyError, TypeError, ValueError, OSError) as exc:
        print(f"operator-evidence-execution-matrix: {exc!r}", file=sys.stderr)
        return 1
    if args.cmd == "status":
        print(
            "operator-evidence-execution-matrix: "
            f"tracks={manifest['overall']['n_tracks']} open_asks={manifest['overall']['n_asks']}"
        )
        for track in manifest["tracks"]:
            print(f"{track['id']}: {len(track['asks'])} open asks")
        for problem in manifest["problems"]:
            print(f"operator-evidence-execution-matrix: PROBLEM: {problem}")
        return 2
    stale = []
    for rel, text in files.items():
        path = ROOT / rel
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            stale.append(rel)
    if args.write:
        for rel in stale:
            (ROOT / rel).write_text(files[rel], encoding="utf-8")
        stale = []
    for rel in stale:
        print(
            f"operator-evidence-execution-matrix: {rel} is stale; run make operator-evidence-execution-matrix",
            file=sys.stderr,
        )
    for problem in manifest["problems"]:
        print(f"operator-evidence-execution-matrix: PROBLEM: {problem}", file=sys.stderr)
    print(
        "operator-evidence-execution-matrix: "
        f"{manifest['overall']['n_tracks']} tracks, {manifest['overall']['n_asks']} open asks indexed"
    )
    return 1 if stale or manifest["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
