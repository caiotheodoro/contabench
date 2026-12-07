"""Cross-domain completion matrix for the professional-review, legal, strict-parsing and H4
evidence blockers (DECISIONS.md D252).

This is a conservative reading of committed artifacts. It closes nothing: an answer, source,
signature, key, rehearsal matrix or professional review exists only when the committed input
artifact says so. `unknown_not_in_tree` also blocks completion, because an outside event no
committed artifact binds is not evidence. The scripted completion controls are in-memory
negative/positive controls of this matrix's own logic; they are not evidence that any human,
professional, legal source, operator or key did anything.

    build [--write]   compare (or rewrite) data/manifests/evidence_completion_matrix.json and
                      the generated block of docs/EVIDENCE_COMPLETION_MATRIX.md
    status            print the open blockers; exit 2 while any domain is incomplete

No model is called, no professional is contacted, nothing is fetched, no test_frozen item is
built, no legal conclusion is drawn, no pair is selected, no key is enrolled and nothing is
signed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT_REL = "data/manifests/evidence_completion_matrix.json"
DOC_REL = "docs/EVIDENCE_COMPLETION_MATRIX.md"
BEGIN = "<!-- BEGIN GENERATED: evidence-completion-matrix -->"
END = "<!-- END GENERATED: evidence-completion-matrix -->"
DECISION = "DECISIONS.md D252"

INPUTS = {
    "review_blind_minimum": "data/manifests/review_blind_minimum.json",
    "review_production_path": "data/manifests/review_production_path.json",
    "review_operator_packet": "data/manifests/review_operator_packet.json",
    "legal_acquisition_plan": "data/legal_archive/acquisition_plan.json",
    "legal_acquisition_ledger": "data/legal_archive/acquisition_ledger.json",
    "legal_answer_intake": "data/manifests/reviewer_answer_intake.json",
    "legal_answer_ledger": "data/legal_archive/answer_ledger.json",
    "legal_prototype_tests": "data/manifests/legal_l234_prototype_tests.json",
    "strict_signoff": "data/manifests/strict_json_signoff.json",
    "strict_decision_evidence": "data/manifests/strict_json_decision_evidence.json",
    "strict_pair_readiness": "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
    "strict_migration_rehearsal": "data/manifests/strict_json_migration_rehearsal.json",
    "h4_signoff": "data/manifests/h4_signoff.json",
    "h4_operator_key": "data/manifests/h4_operator_key.json",
    "h4_signoff_packet": "data/manifests/h4_signoff_packet.json",
    "h4_signoff_rehearsal": "data/manifests/h4_signoff_rehearsal.json",
}

TRI = ("yes", "no", "unknown_not_in_tree")


class MatrixError(Exception):
    pass


def _json(root: Path, rel: str) -> Any:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def predicate(value: str, evidence: str, required_evidence: str) -> dict[str, str]:
    if value not in TRI:
        raise MatrixError(f"not a tri-state completion value: {value!r}")
    return {
        "state": value,
        "evidence_now": evidence,
        "required_evidence": required_evidence,
        "blocks_completion": value != "yes",
    }


def complete(predicates: dict[str, dict[str, Any]]) -> bool:
    return all(row["state"] == "yes" for row in predicates.values())


def _professional(data: dict[str, Any]) -> dict[str, Any]:
    production = data["review_production_path"]
    minimum = data["review_blind_minimum"]["owner_professional_decision_packet"]
    weakness = minimum["registered_weakness"]
    tree = production["tree_today"]
    reasons = tree["reasons"]
    operator_open = [r["detail"] for r in reasons if r.get("class") == "operator"]
    evidence_open = [r["detail"] for r in reasons if r.get("class") == "evidence"]
    predicates = {
        "review_rule_questions_answered_before_any_kit": predicate(
            "no" if operator_open else "yes",
            f"{len(operator_open)} operator review-rule questions remain open in the production path",
            "a dated operator decision for every production-path review question, including the minimum-blind Q1-Q6; 'leave as registered' is an answer",
        ),
        "production_kit_bound_and_sent_after_those_answers": predicate(
            "unknown_not_in_tree",
            "the tree binds kit bytes, but no operator/production event says a kit was sent after the rule decisions",
            "the committed kit hash, the sent file set, the operator intake statement and the dated decision chain required by the production path",
        ),
        "two_professional_responses_imported_without_repair": predicate(
            "no" if evidence_open else "unknown_not_in_tree",
            "; ".join(evidence_open) or "no absence reason is currently printed, so the state is not inferred here",
            "at least the registered number of response files under data/review/responses, imported byte-identically by review-import",
        ),
        "blind_pass_and_resolution_satisfy_the_registered_rule": predicate(
            "unknown_not_in_tree",
            "there is no production report; the scripted minimum-blind demonstration is not a production report",
            "a production scorer report showing the blind-answer/resolution rule the operator registered, not merely the loose registered gate",
        ),
        "random_part_bound_and_all_disputed_conventions_close_the_gate": predicate(
            "unknown_not_in_tree",
            "there is no production scorer report or adjudication worksheet",
            "a scorer report whose registered random-part gate passes and whose resolution/convention requirements are satisfied from committed responses",
        ),
    }
    return {
        "id": "professional_review_minimum_blind",
        "title": "Professional review and the minimum-blind weakness",
        "complete": complete(predicates),
        "production_evidence_exists": False,
        "state_now": {
            "production_verdict": tree["verdict"],
            "production_stage": tree["stage"],
            "operator_review_questions_open": operator_open,
            "evidence_reasons_open": evidence_open,
            "responses_present": data["review_operator_packet"]["tree_today"].get(
                "responses_present", []
            ),
            "minimum_blind_packet_status": minimum["status"],
            "registered_weakness": weakness,
        },
        "completion_predicates": predicates,
        "execution_sequence_not_permission": [
            {
                "step": 1,
                "actor": "operator",
                "action": "answer the review-rule and minimum-blind questions in dated DECISIONS.md entries before any kit is sent",
                "machine_check": "make review-production-path-check && make review-operator-packet-check",
            },
            {
                "step": 2,
                "actor": "operator",
                "action": "if an answer changes a rule, change CONTRACTS.md and the scorer in the same committed decision; otherwise leave them byte-identical",
                "machine_check": "make review-pack-check && make review-dry-run-check && make review-blind-minimum-check",
            },
            {
                "step": 3,
                "actor": "operator and two professionals",
                "action": "build and send the exact committed kits, receive independent blind answers, then import each file without repair",
                "machine_check": "make review-kit REVIEWER=A OUT=<dir>; make review-kit REVIEWER=B OUT=<dir>; make review-import RESPONSE=<file>",
            },
            {
                "step": 4,
                "actor": "the adjudicator required by the operator's answer",
                "action": "resolve open items only after both blind responses are fixed, with entry refs satisfying the registered rule",
                "machine_check": "make review-score RESPONSES=<a b> ADJUDICATION=<worksheet> and make review-production-status",
            },
        ],
        "forbidden_substitutes": [
            "the scripted no-blind-answer demonstration of the weakness",
            "review dry-run negative controls or reviewer-kind plantings",
            "a response file copied by hand rather than imported",
            "an operator inference that a kit was sent or a person is professional",
        ],
    }


def _legal(data: dict[str, Any]) -> dict[str, Any]:
    plan = data["legal_acquisition_plan"]
    acq_ledger = data["legal_acquisition_ledger"]
    answer_intake = data["legal_answer_intake"]
    answer_ledger = data["legal_answer_ledger"]
    acq_records = len(acq_ledger.get("records", []))
    answer_records = len(answer_ledger.get("records", []))
    counts = plan["counts"]
    predicates = {
        "required_sources_acquired_and_rechecked_on_distinct_days": predicate(
            "no",
            f"the acquisition ledger has {acq_records} records; the plan counts {counts['targets_with_records_of_two_days']} targets with records of two days",
            "ledger records satisfying the acquisition plan's provenance and distinct-UTC-day recheck rules for every source the chosen policy relies on",
        ),
        "professional_answers_recorded_through_the_intake_schema": predicate(
            "no",
            f"the answer ledger has {answer_records} records and the intake says an_answer_is_in_the_tree={answer_intake['an_answer_is_in_the_tree']}",
            "the professional's filled answer sheet transcribed into the answer ledger under a dated owner decision, with channel separation preserved",
        ),
        "l2_l3_l4_owner_policies_chosen_after_the_evidence": predicate(
            "unknown_not_in_tree",
            "the evidence packet decides nothing and the intake records no answer",
            "dated owner decisions choosing or explicitly scoping out each L2, L3 and L4 policy, with the professional/source evidence each relies on named",
        ),
        "consequential_tree_and_receipts_refreshed_or_explicitly_not_required": predicate(
            "unknown_not_in_tree",
            "no policy is chosen, so whether engine, corpus, gold or the RFB receipt must move is not yet decidable",
            "for the chosen policy, regenerated corpus/gold/proof/review artifacts as applicable and the RFB receipt path whenever a receipt-bound file moves, or an explicit dated statement why none is required",
        ),
    }
    return {
        "id": "legal_l234_sources_and_answers",
        "title": "Legal L2/L3/L4 source acquisition, professional answers and owner policies",
        "complete": complete(predicates),
        "production_evidence_exists": False,
        "state_now": {
            "acquisition_records": acq_records,
            "answer_records": answer_records,
            "acts_named_and_not_archived": counts["acts_named_and_not_archived"],
            "addresses_requested": counts["addresses_requested"],
            "targets_with_records_of_two_days": counts["targets_with_records_of_two_days"],
            "answer_intake_says_no_answer": not answer_intake["an_answer_is_in_the_tree"],
            "prototype_tests_are_full_suite": data["legal_prototype_tests"].get(
                "is_the_full_suite"
            ),
        },
        "completion_predicates": predicates,
        "execution_sequence_not_permission": [
            {
                "step": 1,
                "actor": "operator",
                "action": "decide whether and when public legal-source acquisition may start; the packet itself is not permission",
                "machine_check": "make legal-source-acquisition-check",
            },
            {
                "step": 2,
                "actor": "operator or delegated evidence gatherer under that decision",
                "action": "fetch only the public sources named by the packet, inspect before ingest, and perform the distinct-day recheck protocol",
                "machine_check": "the exact offline inspect/ingest commands of docs/LEGAL_SOURCE_EXECUTION_PACKET.md, then make legal-source-acquisition-check",
            },
            {
                "step": 3,
                "actor": "tax professional",
                "action": "answer the committed Portuguese question sheet, including outra where the offered options do not state their position",
                "machine_check": "make reviewer-answer-intake-check after a lawful answer-ledger transcription",
            },
            {
                "step": 4,
                "actor": "owner/operator",
                "action": "choose or consciously scope out each L2/L3/L4 policy and execute every consequential rebuild/receipt path",
                "machine_check": "the decision's own named checks; never this matrix as a substitute",
            },
        ],
        "forbidden_substitutes": [
            "prototype patch behavior in scratch copies",
            "questions written in Portuguese but never asked",
            "an empty ledger read as absence of obligation",
            "a model's legal reasoning or any text generated for it",
        ],
    }


def _strict(data: dict[str, Any]) -> dict[str, Any]:
    signoff = data["strict_signoff"]
    readiness = data["strict_pair_readiness"]
    evidence = data["strict_decision_evidence"]
    pairs = [row["pair"] for row in evidence["signature_gate"] if row["walked_as"] is None]
    selection = readiness["pair_selection_matrix"]
    missing_scenarios = sorted(
        {
            row["scenario"]["name"]
            for row in selection
            if not row["scenario"]["present_in_committed_harness"]
        }
    )
    predicates = {
        "operator_selects_a_pair_without_adopting_its_policies": predicate(
            "no",
            "every readiness-matrix selection is undecided",
            "a dated operator selection of the pair whose evidence is to be produced, expressly not adopting either policy",
        ),
        "the_needed_composition_scenario_exists_in_the_harness": predicate(
            "no" if missing_scenarios else "yes",
            f"the committed harness lacks {len(missing_scenarios)} proposed scenarios",
            "a committed harness change adding the selected pair's composition scenario, with the protocol's hash and rollback obligations",
        ),
        "four_run_matrix_archived_and_compared": predicate(
            "no",
            next(
                (
                    row["evidence"]
                    for row in readiness["blockers"]
                    if "four-run matrix" in row["blocker"]
                ),
                "no four-run-matrix blocker or completion evidence is recorded",
            ),
            "the two-interpreter/two-environment or two-machine matrix required by D169/D180, archived durably and compared under its evidence rules",
        ),
        "walked_pair_evidence_accepted_for_the_exact_pair": predicate(
            "no",
            f"{len(pairs)} signature-gate pairs have walked_as null",
            "walked evidence for the exact strict-parsing pair being signed, or rejection of that pair as a candidate",
        ),
        "both_strict_choices_signed_together_with_binding_line": predicate(
            "no" if signoff["status"] == "unsigned" else "unknown_not_in_tree",
            f"strict_json_signoff status is {signoff['status']}",
            "the filled signoff record and the operator-written SIGNS-STRICT-JSON line naming both choices, consequences, binding and decision",
        ),
    }
    return {
        "id": "strict_parsing_unwalked_pairs_and_signoff",
        "title": "Strict parsing: unwalked pair evidence and unsigned joint signoff",
        "complete": complete(predicates),
        "production_evidence_exists": False,
        "state_now": {
            "readiness_state": readiness["readiness_state"],
            "ready_to_execute": readiness["ready_to_execute"],
            "blockers": [row["blocker"] for row in readiness["blockers"]],
            "unwalked_signature_gate_pairs": pairs,
            "missing_composition_scenarios": missing_scenarios,
            "signoff_status": signoff["status"],
            "signoff_decision": signoff["decision"],
        },
        "completion_predicates": predicates,
        "execution_sequence_not_permission": [
            {
                "step": 1,
                "actor": "operator",
                "action": "select the pair to walk, without treating evidence production as policy adoption",
                "machine_check": "make strict-json-unwalked-pair-readiness-check",
            },
            {
                "step": 2,
                "actor": "operator/session under that selection",
                "action": "add only the required rehearsal scenario and controls, preserving rollback copies",
                "machine_check": "the preflight command block of the readiness package",
            },
            {
                "step": 3,
                "actor": "operator/session",
                "action": "run and archive the prescribed matrix on the controlled interpreters/machines, then compare trees",
                "machine_check": "scripts/strict_json_unwalked_pair_run_control.py exactly as the readiness package prints it",
            },
            {
                "step": 4,
                "actor": "operator",
                "action": "only after accepted pair evidence, fill and sign both strict choices together",
                "machine_check": "make strict-json-signoff-check",
            },
        ],
        "forbidden_substitutes": [
            "single-axis scenarios composed by implication",
            "the migration rehearsal of other pairs",
            "a successful scratch run with no durable four-run matrix",
            "signing one strict choice before the other",
        ],
    }


def _h4(data: dict[str, Any]) -> dict[str, Any]:
    signoff = data["h4_signoff"]
    key = data["h4_operator_key"]
    packet = data["h4_signoff_packet"]
    rehearsal = data["h4_signoff_rehearsal"]
    missing = rehearsal["what_a_signature_would_rest_on_that_the_tree_does_not_hold"]
    predicates = {
        "conservative_h4_reading_explicitly_chosen": predicate(
            "unknown_not_in_tree",
            "the packet chooses nothing and the signoff record is unsigned",
            "the operator's filled H4 record choosing the matrix cell and confidence-control disposition, with consequences stated",
        ),
        "model_selective_prediction_evidence_exists_for_that_reading": predicate(
            "no" if missing["a_model_has_a_selective_prediction_figure"] is False else "unknown_not_in_tree",
            "the rehearsal artifact says no model has a selective-prediction figure",
            "the model-run evidence the H4 reading interprets; scripted matrix rows are not model evidence",
        ),
        "operator_key_enrolled_and_anchor_checked": predicate(
            "no" if key["status"] == "not_enrolled" else "unknown_not_in_tree",
            f"h4_operator_key status is {key['status']}",
            "the operator-enrolled key in h4_operator_key.json and a successful anchor check against the operator-controlled account",
        ),
        "record_signed_by_operator_key_with_decision_line": predicate(
            "no" if signoff["status"] == "unsigned" else "unknown_not_in_tree",
            f"h4_signoff status is {signoff['status']} and attestation is {signoff['attestation']}",
            "the exact payload signed by the enrolled operator key and the operator-written signing line in the dated decision entry",
        ),
        "implementation_and_draft_support_the_chosen_levels": predicate(
            "no",
            "the rehearsal records unimplemented levels and levels with no sentence in the draft for parts of the matrix",
            "either a conservative implemented/worded path or the explicit pre-registration/engineering changes the decision names before signature",
        ),
    }
    return {
        "id": "h4_reading_signoff",
        "title": "H4 reading, operator key and unsigned attestation",
        "complete": complete(predicates),
        "production_evidence_exists": False,
        "state_now": {
            "signoff_status": signoff["status"],
            "operator_key_status": key["status"],
            "packet_every_row_is_mock": packet["every_row_is_mock"],
            "rehearsal_summary": rehearsal["summary"],
            "unimplemented_levels": missing["levels_h4_reading_does_not_implement"],
            "levels_with_no_sentence_in_the_draft": missing[
                "levels_with_no_sentence_in_the_draft"
            ],
        },
        "completion_predicates": predicates,
        "execution_sequence_not_permission": [
            {
                "step": 1,
                "actor": "operator",
                "action": "read the packet and decide the exact matrix cell/control disposition; no recommendation in the packet is a choice",
                "machine_check": "make h4-signoff-check",
            },
            {
                "step": 2,
                "actor": "operator",
                "action": "enroll the operator key and check its public anchor; no agent performs this step",
                "machine_check": "make h4-signoff-anchor-check",
            },
            {
                "step": 3,
                "actor": "operator",
                "action": "fill the record, inspect the exact payload, sign it with the enrolled key and write the decision line",
                "machine_check": "make h4-signoff-payload, then make h4-signoff-check",
            },
            {
                "step": 4,
                "actor": "operator/session only as the decision directs",
                "action": "perform any pre-registration or h4-reading implementation change first and regenerate dependent artifacts",
                "machine_check": "the checks named in that decision, not this matrix",
            },
        ],
        "forbidden_substitutes": [
            "the public rehearsal key printed in the rehearsal tool",
            "a rehearsal path that reaches the operator-key step",
            "mock matrix rows or scripted scenario draws",
            "an unsigned record plus a correct-looking decision entry",
        ],
    }


def _control(domain: str, facts: dict[str, bool], missing: list[str], expected: bool, why: str):
    required = list(facts)
    state = all(facts[key] for key in required)
    return {
        "domain": domain,
        "control": " + ".join(missing) if missing else "all_predicates_true",
        "scripted_facts": facts,
        "matrix_logic_complete": state,
        "expected_complete": expected,
        "held": state is expected,
        "means": why,
    }


def completion_controls() -> list[dict[str, Any]]:
    """Controls of this matrix's conservative all-required logic, in memory only."""
    controls = []

    def add(domain, required, yes, control, expected, why):
        facts = {key: key in yes for key in required}
        controls.append(_control(domain, facts, [control], expected, why))

    prof = [
        "rules",
        "kit",
        "responses",
        "blind_rule",
        "gate",
    ]
    add("professional", prof, set(prof), "none", True, "positive control: every required predicate yes completes the logic")
    add("professional", prof, set(prof) - {"rules"}, "rules", False, "a production review cannot complete while the operator rule questions are open")
    add("professional", prof, set(prof) - {"responses"}, "responses", False, "decided rules alone are not professional evidence")
    add("professional", prof, set(prof) - {"blind_rule"}, "blind_rule", False, "a passed loose gate cannot substitute for the registered blind-minimum rule")

    legal = ["sources", "answers", "policies", "receipts"]
    add("legal", legal, set(legal), "none", True, "positive control: every required predicate yes completes the logic")
    add("legal", legal, set(legal) - {"sources"}, "sources", False, "professional answers do not supply missing source acquisition")
    add("legal", legal, set(legal) - {"answers"}, "answers", False, "source acquisition does not invent professional answers")
    add("legal", legal, set(legal) - {"policies"}, "policies", False, "evidence intake does not choose the owner policy")

    strict = ["selection", "scenario", "matrix", "accepted", "signed"]
    add("strict", strict, set(strict), "none", True, "positive control: every required predicate yes completes the logic")
    add("strict", strict, set(strict) - {"matrix"}, "matrix", False, "a selected pair and harness scenario are not the four-run evidence matrix")
    add("strict", strict, set(strict) - {"signed"}, "signed", False, "pair evidence alone does not sign the strict choices")
    add("strict", strict, set(strict) - {"accepted"}, "accepted", False, "a signature cannot supply unwalked-pair evidence")

    h4 = ["choice", "model_evidence", "key", "signature", "implementation"]
    add("h4", h4, set(h4), "none", True, "positive control: every required predicate yes completes the logic")
    add("h4", h4, set(h4) - {"key"}, "key", False, "a signed-looking record without the enrolled operator key is incomplete")
    add("h4", h4, set(h4) - {"signature"}, "signature", False, "key enrollment without the attested signature is incomplete")
    add("h4", h4, set(h4) - {"model_evidence"}, "model_evidence", False, "matrix rehearsal rows are not model selective-prediction evidence")

    return controls


def build(root: Path = ROOT) -> dict[str, Any]:
    data = {name: _json(root, rel) for name, rel in INPUTS.items()}
    input_rows = {
        name: {"path": rel, "sha256": _sha(root / rel)} for name, rel in INPUTS.items()
    }
    domains = [
        _professional(data),
        _legal(data),
        _strict(data),
        _h4(data),
    ]
    controls = completion_controls()
    problems = []
    review_tree = data["review_production_path"]["tree_today"]
    if review_tree["verdict"] != "refused" or review_tree["stage"] != "designed_not_run":
        problems.append("the professional-review production state is no longer the open designed/refused state this matrix reads")
    if data["review_operator_packet"]["tree_today"].get("responses_present"):
        problems.append("a professional-review response is present; reread the completion state before trusting this matrix")
    if len(data["legal_acquisition_ledger"].get("records", [])) != 0:
        problems.append("the legal acquisition ledger is not empty; reread the completion state before trusting this matrix")
    if len(data["legal_answer_ledger"].get("records", [])) != 0:
        problems.append("the legal answer ledger is not empty; reread the completion state before trusting this matrix")
    if data["strict_pair_readiness"]["readiness_state"] != "blocked" or data["strict_pair_readiness"]["ready_to_execute"] is not False:
        problems.append("the strict-pair readiness state is no longer blocked/not-ready; the matrix must be reread")
    if data["strict_signoff"]["status"] != "unsigned":
        problems.append("the strict-parsing signoff is not unsigned; the matrix must be reread")
    if data["h4_signoff"]["status"] != "unsigned":
        problems.append("the H4 signoff is not unsigned; the matrix must be reread")
    if data["h4_operator_key"]["status"] != "not_enrolled":
        problems.append("the H4 operator key is enrolled or otherwise changed; the matrix must be reread")
    for row in controls:
        if not row["held"]:
            problems.append(f"completion control failed for {row['domain']}:{row['control']}")
    blocked = {
        row["id"]: sorted(k for k, v in row["completion_predicates"].items() if v["blocks_completion"])
        for row in domains
    }
    return {
        "schema": "contabench.evidence_completion_matrix.v1",
        "decision": DECISION,
        "what_this_is": (
            "A conservative machine-readable completion matrix and execution rehearsal map for "
            "the open professional-review/minimum-blind, legal-evidence, strict-parsing and H4 "
            "evidence paths. It reads committed artifacts and controls only its own logic in "
            "memory. It chooses nothing, signs nothing and is not production evidence."
        ),
        "generated_by": "scripts/evidence_completion_matrix.py",
        "no_model_call": True,
        "no_test_frozen_item": True,
        "no_professional_contacted": True,
        "no_legal_source_fetched": True,
        "no_pair_selected": True,
        "no_key_enrolled": True,
        "nothing_signed": True,
        "production_evidence": False,
        "unknown_not_in_tree_blocks_completion": True,
        "inputs": input_rows,
        "overall": {
            "complete": all(row["complete"] for row in domains),
            "open_domains": sorted(row["id"] for row in domains if not row["complete"]),
            "n_domains": len(domains),
            "n_open_domains": sum(not row["complete"] for row in domains),
            "blocked_predicates_by_domain": blocked,
            "conservative_rule": "a domain completes only when every predicate is yes; no and unknown_not_in_tree both block",
        },
        "domains": domains,
        "rehearsal_evidence_map": [
            {
                "artifact": "data/manifests/review_blind_minimum.json",
                "rehearsed_or_controlled": "candidate minimum-blind rules on scripted responses, including the zero-blind-concordance weakness",
                "does_not_supply": "professional review answers, a production report, or an operator choice",
            },
            {
                "artifact": "data/manifests/review_production_path.json",
                "rehearsed_or_controlled": "production-path refusal controls in temporary repositories",
                "does_not_supply": "a sent kit, a returned response, adjudication or gate passage",
            },
            {
                "artifact": "data/manifests/legal_l234_prototype_tests.json",
                "rehearsed_or_controlled": "fixed focused tests against source-editing prototype patches in scratch copies",
                "does_not_supply": "the full suite, legal correctness, source acquisition or professional answers",
            },
            {
                "artifact": "data/manifests/strict_json_migration_rehearsal.json",
                "rehearsed_or_controlled": "strict-parsing migration scenarios for pairs other than the unwalked compositions",
                "does_not_supply": "the unwalked-pair evidence or authority to sign",
            },
            {
                "artifact": "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
                "rehearsed_or_controlled": "command layout, durable-log design, controls and refusal accounting for a future unwalked-pair run",
                "does_not_supply": "pair selection, harness scenarios, a four-run matrix or execution readiness",
            },
            {
                "artifact": "data/manifests/h4_signoff_rehearsal.json",
                "rehearsed_or_controlled": "every H4 matrix cell and reversal path signed only with a public rehearsal key in scratch",
                "does_not_supply": "operator key enrollment, operator attestation, a passing freeze item or model evidence",
            },
        ],
        "scripted_completion_controls": controls,
        "n_scripted_completion_controls": len(controls),
        "n_scripted_completion_controls_held": sum(row["held"] for row in controls),
        "problems": problems,
        "limits": [
            "This matrix is deliberately conservative: it does not infer outside events and it does not know whether an operator privately contacted anyone.",
            "A yes in a future committed artifact is still not substantive correctness; the owning gate or decision entry must interpret it.",
            "The scripted completion controls test only this file's all-required tri-state logic, never the underlying evidence systems.",
            "The execution sequences are not permission. Several steps are operator-only or professional-only and must not be performed by an agent.",
            "No domain closing here closes validation, CI conversion, RFB refresh, Guard G-b, statute mutants, named defects or paper readiness.",
        ],
    }


def render_block(manifest: dict[str, Any]) -> str:
    lines = [
        BEGIN,
        "",
        "Generated by `make evidence-completion-matrix` from committed artifacts; do not edit between the markers.",
        "",
        f"Overall completion: **{'yes' if manifest['overall']['complete'] else 'no'}**. "
        "`unknown_not_in_tree` blocks completion. This artifact is not production evidence.",
        "",
        "| Domain | Complete | Blocking predicates | Current boundary |",
        "|---|---|---|---|",
    ]
    for row in manifest["domains"]:
        blocked = [
            k for k, v in row["completion_predicates"].items() if v["blocks_completion"]
        ]
        if row["id"] == "professional_review_minimum_blind":
            boundary = f"production verdict `{row['state_now']['production_verdict']}`; {len(row['state_now']['operator_review_questions_open'])} operator review questions open"
        elif row["id"] == "legal_l234_sources_and_answers":
            boundary = f"acquisition ledger records {row['state_now']['acquisition_records']}; answer ledger records {row['state_now']['answer_records']}"
        elif row["id"] == "strict_parsing_unwalked_pairs_and_signoff":
            boundary = f"readiness `{row['state_now']['readiness_state']}`; signoff `{row['state_now']['signoff_status']}`; {len(row['state_now']['unwalked_signature_gate_pairs'])} unwalked signature-gate pairs"
        else:
            boundary = f"signoff `{row['state_now']['signoff_status']}`; operator key `{row['state_now']['operator_key_status']}`"
        lines.append(
            f"| `{row['id']}` | {'yes' if row['complete'] else 'no'} | "
            f"{len(blocked)} | {boundary} |"
        )
    lines += [
        "",
        "## Completion predicates",
        "",
    ]
    for row in manifest["domains"]:
        lines += [f"### {row['title']}", ""]
        for name, pred in row["completion_predicates"].items():
            lines.append(
                f"- `{name}`: **{pred['state']}** — {pred['evidence_now']} Required: {pred['required_evidence']}"
            )
        lines += ["", "Forbidden substitutes:"]
        lines += [f"- {x}" for x in row["forbidden_substitutes"]]
        lines.append("")
    lines += [
        "## Rehearsal evidence map",
        "",
        "| Artifact | What is rehearsed or controlled | What it does not supply |",
        "|---|---|---|",
    ]
    for row in manifest["rehearsal_evidence_map"]:
        lines.append(
            f"| `{row['artifact']}` | {row['rehearsed_or_controlled']} | {row['does_not_supply']} |"
        )
    lines += [
        "",
        "## Scripted completion controls",
        "",
        f"{manifest['n_scripted_completion_controls_held']} of {manifest['n_scripted_completion_controls']} controls held. "
        "These are controls of this matrix's own tri-state logic in memory, not evidence of any outside act.",
        "",
        "| Domain | Missing in scripted facts | Complete under matrix logic | Expected | Held |",
        "|---|---|---|---|---|",
    ]
    for row in manifest["scripted_completion_controls"]:
        lines.append(
            f"| `{row['domain']}` | `{row['control']}` | {'yes' if row['matrix_logic_complete'] else 'no'} | {'yes' if row['expected_complete'] else 'no'} | {'yes' if row['held'] else 'no'} |"
        )
    lines += ["", "Problems:", ""]
    lines += [f"- {p}" for p in manifest["problems"]] or ["- none"]
    lines += ["", "Limits:", ""]
    lines += [f"- {x}" for x in manifest["limits"]]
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
        print(f"evidence-completion-matrix: {exc!r}", file=sys.stderr)
        return 1
    if args.cmd == "status":
        print(
            f"evidence-completion-matrix: complete={manifest['overall']['complete']} "
            f"open_domains={len(manifest['overall']['open_domains'])}"
        )
        for domain in manifest["domains"]:
            blocked = [
                k
                for k, row in domain["completion_predicates"].items()
                if row["blocks_completion"]
            ]
            print(f"{domain['id']}: blocked by {', '.join(blocked)}")
        for problem in manifest["problems"]:
            print(f"evidence-completion-matrix: PROBLEM: {problem}")
        return 2 if not manifest["overall"]["complete"] or manifest["problems"] else 0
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
            f"evidence-completion-matrix: {rel} is stale; run make evidence-completion-matrix",
            file=sys.stderr,
        )
    for problem in manifest["problems"]:
        print(f"evidence-completion-matrix: PROBLEM: {problem}", file=sys.stderr)
    print(
        f"evidence-completion-matrix: {len(manifest['overall']['open_domains'])} open domains, "
        f"{manifest['n_scripted_completion_controls_held']}/{manifest['n_scripted_completion_controls']} controls held"
    )
    return 1 if stale or manifest["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
