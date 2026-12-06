"""Dependency-correct operator execution runbook for the wave-9 evidence packages.

This consolidates committed artifacts; it does not execute them. It writes
`data/manifests/operator_execution_runbook.json` and `docs/OPERATOR_EXECUTION_RUNBOOK.md`.
It decides nothing, recommends nothing, signs nothing, authorizes nothing, fetches nothing,
calls no model and builds no `test_frozen` item.

    build [--write]   compare (or rewrite) the manifest and document
    status            print the blockers and exit 2 while execution is blocked

The runbook is deliberately conservative: where a package requires a person, an outside
professional, a second machine, a network fetch, or an operator/owner entry, this script
represents that as a blocker rather than as a step an agent may perform.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT_REL = "data/manifests/operator_execution_runbook.json"
DOC_REL = "docs/OPERATOR_EXECUTION_RUNBOOK.md"
ENTRY = "D197"
BEGIN = "<!-- BEGIN GENERATED: operator-execution-runbook -->"
END = "<!-- END GENERATED: operator-execution-runbook -->"

INPUTS = [
    ("data/manifests/operator_decision_register.json", "owner/operator decision inventory"),
    ("data/manifests/operator_decision_agenda.json", "mechanically minimum decision subsets"),
    ("data/manifests/closure_matrix.json", "open gates and action refusals"),
    ("data/manifests/freeze_readiness.json", "freeze and paper readiness items"),
    ("data/manifests/review_operator_packet.json", "professional-review operator packet"),
    ("data/manifests/review_production_path.json", "professional-review refusal state"),
    ("data/legal_archive/execution_packet.json", "legal-source acquisition execution packet"),
    ("data/legal_archive/acquisition_ledger.json", "legal-source acquisition ledger"),
    ("data/manifests/legal_l234_review_evidence.json", "L2/L3/L4 evidence gaps and questions"),
    ("data/manifests/legal_l234_prototype_tests.json", "prototype patch test record"),
    ("data/manifests/selective_pair_decision_packages.json", "L2/L3 policy consequences"),
    (
        "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
        "strict-pair execution readiness",
    ),
    ("data/manifests/strict_json_signoff.json", "strict-parsing signoff state"),
    ("data/manifests/strict_json_decision_evidence.json", "strict-pair signature evidence gate"),
    ("data/signing_readers/reader_parity.json", "signing-reader hazard and repair package"),
    ("data/manifests/h4_signoff.json", "H4 signoff state"),
    ("data/manifests/h4_operator_key.json", "H4 operator key state"),
    ("data/manifests/h4_signoff_packet.json", "H4 evidence packet"),
    ("data/manifests/h4_signoff_rehearsal.json", "H4 rehearsal and forgery controls"),
    ("data/manifests/loss_profile_derivation.json", "loss-profile derivation"),
    ("data/manifests/loss_profile_sensitivity.json", "loss-profile sensitivity packet"),
    ("data/manifests/loss_profile_decision_deepening.json", "loss-profile adoption consequences"),
    ("data/paper/paper_values.json", "paper choice and value specification"),
    ("data/paper/paper_roadmap.json", "paper roadmap state"),
    ("data/manifests/statute_mutants_freshness.json", "statute-mutant freshness state"),
    ("data/manifests/statute_report_adoption.json", "statute-mutant adoption state"),
    ("data/manifests/named_defects_report.json", "old named-defect report state"),
    ("data/manifests/gb_renewal_record.json", "G-b renewal decision state"),
    (
        "data/integration/merge_validation_structural_barrier/wave9-integrated.json",
        "push-gate installation and merge-chain policy packet",
    ),
    ("scripts/operator_execution_runbook.py", "this generator"),
]

NO_DECISION_SENTENCE = (
    "Nothing in this runbook decides, recommends, signs, authorizes, fetches, imports, "
    "enrolls a key, writes an intake line or invents professional evidence."
)


class RunbookError(Exception):
    pass


def load_json(root: Path, rel: str) -> Any:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def input_rows(root: Path) -> list[dict[str, Any]]:
    rows = []
    for rel, role in INPUTS:
        path = root / rel
        rows.append(
            {
                "path": rel,
                "role": role,
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
        )
    return rows


def rows_by_prefix(register: dict[str, Any], prefix: str) -> list[str]:
    return [r["id"] for r in register["rows"] if r["id"].startswith(prefix)]


def rows_by_question_list(register: dict[str, Any], question_list: str) -> list[str]:
    return [r["id"] for r in register["rows"] if r.get("question_list") == question_list]


def simplified_strict_pairs(strict_ready: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "pair": row["pair"],
            "scenario": row["scenario"]["name"],
            "scenario_present_in_committed_harness": row["scenario"][
                "present_in_committed_harness"
            ],
            "selection_state": row["selection"]["state"],
            "selected": row["selection"]["selected"],
            "evidence_state_today": row["evidence_state_today"],
            "execution_readiness": row["execution_readiness"],
        }
        for row in strict_ready["pair_selection_matrix"]
    ]


def command_rows(commands: list[str], *, actor: str, expected: str) -> list[dict[str, str]]:
    return [{"actor": actor, "command": c, "expected_result": expected} for c in commands]


def build_manifest(root: Path) -> dict[str, Any]:
    register = load_json(root, "data/manifests/operator_decision_register.json")
    agenda = load_json(root, "data/manifests/operator_decision_agenda.json")
    freeze = load_json(root, "data/manifests/freeze_readiness.json")
    review = load_json(root, "data/manifests/review_operator_packet.json")
    load_json(root, "data/manifests/review_production_path.json")
    legal_packet = load_json(root, "data/legal_archive/execution_packet.json")
    legal_ledger = load_json(root, "data/legal_archive/acquisition_ledger.json")
    legal_tests = load_json(root, "data/manifests/legal_l234_prototype_tests.json")
    strict_ready = load_json(
        root, "data/manifests/strict_json_unwalked_pair_execution_readiness.json"
    )
    strict_signoff = load_json(root, "data/manifests/strict_json_signoff.json")
    strict_evidence = load_json(root, "data/manifests/strict_json_decision_evidence.json")
    parity = load_json(root, "data/signing_readers/reader_parity.json")
    h4 = load_json(root, "data/manifests/h4_signoff.json")
    h4_key = load_json(root, "data/manifests/h4_operator_key.json")
    h4_rehearsal = load_json(root, "data/manifests/h4_signoff_rehearsal.json")
    loss_deep = load_json(root, "data/manifests/loss_profile_decision_deepening.json")
    paper_values = load_json(root, "data/paper/paper_values.json")
    mutants_freshness = load_json(root, "data/manifests/statute_mutants_freshness.json")
    mutants_adoption = load_json(root, "data/manifests/statute_report_adoption.json")
    named_defects = load_json(root, "data/manifests/named_defects_report.json")
    gb_record = load_json(root, "data/manifests/gb_renewal_record.json")
    merge_barrier = load_json(
        root, "data/integration/merge_validation_structural_barrier/wave9-integrated.json"
    )

    legal_rows = rows_by_question_list(register, "legal-findings")
    loss_rows = rows_by_prefix(register, "loss-")
    strict_rows = rows_by_question_list(register, "strict-choices")
    review_rows = rows_by_question_list(register, "review-questions")
    ci_rows = rows_by_prefix(register, "ci-")
    gb_rows = rows_by_prefix(register, "gb-")
    push_merge_rows = [
        rid
        for rid in ("push-gate-installation-policy", "merge-chain-validation-policy")
        if any(row["id"] == rid for row in register["rows"])
    ]

    review_slots = review["file_set"]["reviewer_receives_exactly_one_archive_per_slot"]
    legal_targets = legal_packet["exact_first_pass_plan"]
    legal_rechecks = legal_packet["second_day_recheck_protocol"]["rows"]
    candidate_repairs = parity["candidate_repairs_in_memory"]
    freeze_not_passing = [
        {"stage": i["stage"], "id": i["id"], "status": i["status"]}
        for i in freeze["items"]
        if i["status"] != "pass"
    ]

    current_state = {
        "operator_register": {
            "rows": register["n_rows"],
            "undecided": register["n_undecided"],
            "decided": register["n_decided"],
            "agenda_rows_undecided": agenda["counts"]["register_rows_undecided"],
            "unrowed_open_owner_operator_decision_gates": agenda["counts"][
                "open_decision_gates_without_register_rows"
            ],
        },
        "professional_review": {
            "stage": review["tree_today"]["review_stage"],
            "production_verdict": review["tree_today"]["production_verdict"],
            "production_reasons": review["tree_today"]["production_reasons"],
            "responses_present": review["tree_today"]["responses_present"],
            "open_operator_decisions": [
                x["id"] for x in review["tree_today"]["operator_decisions_open"]
            ],
            "evidence_status": review["evidence_status"],
        },
        "legal_sources": {
            "ledger_records": len(legal_ledger["records"]),
            "ledger_schema_version": legal_packet["ledger"]["schema_version"],
            "counts": legal_packet["counts"],
            "first_pass_targets": [r["target"] for r in legal_targets],
            "recheck_states": {r["target"]: r["state"] for r in legal_rechecks},
            "unanswered_source_refusals": [
                r["target"] for r in legal_packet["unanswered_source_refusals"]
            ],
        },
        "strict_parsing": {
            "readiness_state": strict_ready["readiness_state"],
            "ready_to_execute": strict_ready["ready_to_execute"],
            "signoff_status": strict_signoff["status"],
            "blockers": strict_ready["blockers"],
            "pairs": simplified_strict_pairs(strict_ready),
        },
        "signing_readers": {
            "repairs_applied": sorted(parity["repairs_applied"]),
            "candidate_repairs_unapplied": sorted(candidate_repairs),
            "committed_decisions_signs_nothing_in_any_reader": parity[
                "committed_decisions_signs_nothing_in_any_reader"
            ],
        },
        "h4": {
            "signoff_status": h4["status"],
            "operator_key_status": h4_key["status"],
            "unsigned": h4["status"] == "unsigned",
            "key_enrolled": h4_key["status"] != "not_enrolled",
            "rehearsal_every_expectation_holds": h4_rehearsal["every_expectation_holds"],
            "what_signature_would_rest_on": h4_rehearsal[
                "what_a_signature_would_rest_on_that_the_tree_does_not_hold"
            ],
        },
        "loss_profiles": {
            "undecided_register_rows": loss_rows,
            "derivation_decides": load_json(
                root, "data/manifests/loss_profile_derivation.json"
            ).get("decides", []),
            "sensitivity_decides": load_json(root, "data/manifests/loss_profile_sensitivity.json")[
                "decides"
            ],
            "deepening_decides": loss_deep["decides"],
        },
        "paper": {
            "paper_choice": paper_values["submission"]["paper_choice"],
            "decision": paper_values["submission"]["decision"],
            "freeze_ready_to_tag": freeze["ready_to_tag"],
            "freeze_not_passing": freeze_not_passing,
        },
        "downstream_evidence": {
            "statute_mutants_freshness_state": mutants_freshness["state"],
            "statute_report_adoption_class": mutants_adoption["evidence_class"],
            "statute_report_hash_state": mutants_adoption["hash_state"],
            "named_defects_gate_list_held_by_neutral_edits": named_defects[
                "gate_list_held_by_neutral_edits"
            ],
            "gb_renewal_record_status": gb_record["status"],
        },
        "push_gate_merge_chain": {
            "register_rows": push_merge_rows,
            "push_gate_decision": merge_barrier["policy_state"]["push_gate_installation"][
                "decision"
            ],
            "merge_chain_decision": merge_barrier["policy_state"]["merge_chain_validation"][
                "decision"
            ],
            "owner_or_operator_question_status": merge_barrier["owner_or_operator_question"][
                "status"
            ],
            "scripted_rehearsal_cases_held": merge_barrier["push_gate_installation"]["rehearsal"][
                "source_cases_held"
            ],
            "installation_is_machine_local": merge_barrier["push_gate_installation"]["mechanism"][
                "installation_is_machine_local"
            ],
            "packet_installs_no_hook": merge_barrier["push_gate_installation"]["mechanism"][
                "this_packet_installs_no_hook"
            ],
            "supplementary_records_are_validation": merge_barrier["validation_invariants"][
                "supplementary_records_are_validation"
            ],
        },
    }

    phases = [
        {
            "id": "p00-read-only-orientation",
            "title": "Read the current artifacts before using any package",
            "actor": "session or operator",
            "depends_on": [],
            "execution_state": "executable_read_only",
            "human_or_external_input": [],
            "blockers": [],
            "commands": command_rows(
                [
                    "make operator-execution-runbook-check",
                    "make operator-decision-agenda-check",
                    "make review-operator-packet-check",
                    "make legal-source-acquisition-check",
                    "make strict-json-unwalked-pair-readiness-check",
                    "make signing-reader-parity-check",
                    "make h4-signoff-check",
                    "make h4-signoff-rehearsal-check",
                    "make loss-profile-deepening-check",
                    "make paper-choice-check",
                ],
                actor="session or operator",
                expected="exit 0 on the committed tree; a mismatch means rebuild or investigate before execution",
            )
            + command_rows(
                [
                    "make operator-decisions-status",
                    "make operator-decision-agenda-status",
                    "make closure-preflight ACTION=tag OWNER=operator",
                ],
                actor="session or operator",
                expected="diagnostic; non-zero is the honest state while rows or gates are open",
            ),
            "evidence_produced": [],
            "consequences": [
                "a stale input invalidates the runbook as a description of the tree",
                "this phase creates no evidence and does not make an open decision smaller",
            ],
            "hard_no": [
                "do not treat a diagnostic refusal as a passed gate",
                "do not edit generated artifacts by hand",
            ],
        },
        {
            "id": "p01-decision-inventory-and-cross-cutting-rules",
            "title": "Owner/operator decision inventory before execution",
            "actor": "owner and operator",
            "depends_on": ["p00-read-only-orientation"],
            "execution_state": "blocked_until_people_decide",
            "register_rows": {
                "ci": ci_rows,
                "gb": gb_rows,
                "review_policy_rows_are_detailed_in_p05": review_rows,
                "loss_rows_are_detailed_in_p06": loss_rows,
                "strict_rows_are_detailed_in_p07": strict_rows,
                "legal_rows_are_detailed_in_p04": legal_rows,
                "push_merge_rows_are_detailed_in_p01a": push_merge_rows,
            },
            "human_or_external_input": ["owner/operator dated entries and closure signing lines"],
            "blockers": [
                "every register row is undecided in the committed inventory",
                "the paper choice is an additional owner/operator decision outside the D171 rows",
                "minimum decision subsets in the agenda are mechanical and are not sufficiency claims",
            ],
            "commands": command_rows(
                [
                    "make operator-decisions-status",
                    "make operator-decision-agenda-status",
                    "make closure-preflight ACTION=tag OWNER=operator",
                ],
                actor="owner/operator",
                expected="read-only diagnosis; decisions themselves are dated entries, never tool output",
            ),
            "evidence_produced": [
                "dated DECISIONS.md entries written by the person whose decision it is",
                "closure signing lines only where the relevant packet requires one",
            ],
            "consequences": [
                "a decision that changes a rule must move the scorer, engine, contract, register and generated followers in the same recorded change",
                "the gb renewal record must be complete before any probe authorization; the record itself grants nothing",
                "ci recording rules are prerequisites to relying on a head-state rule at the tag",
            ],
            "hard_no": [
                "no agent writes the operator's answer, signing line, authorization line or paper choice",
                "`leave as registered` is an answer only when the operator writes it as one",
            ],
        },
        {
            "id": "p01a-integration-validation-policy",
            "title": "Keep push-gate installation and merge-chain validation policy visible as controlled owner questions",
            "actor": "owner for the policy entries; session only for checks",
            "depends_on": ["p01-decision-inventory-and-cross-cutting-rules"],
            "execution_state": "blocked_both_controlled_policy_states_null",
            "register_rows": push_merge_rows,
            "human_or_external_input": [
                "owner dated entry for the local push-gate installation policy",
                "owner dated entry for the prospective merge-chain validation policy",
            ],
            "blockers": [
                "both controlled policy-state fields are null",
                "the hook is machine-local and a committed artifact cannot report this clone's hook state",
                "scripted rehearsal rows are controls, not evidence about the integrator clone",
                "the historical merge rows remain not_validated under the source packet",
            ],
            "commands": command_rows(
                [
                    "make merge-validation-structural-barrier-check",
                    "make push-gate-status",
                ],
                actor="session",
                expected="read-only consistency/status diagnosis; neither installs a hook nor validates a merge",
            )
            + command_rows(
                ["make push-gate-install"],
                actor="session under owner authorization after a dated hook-installation policy",
                expected="machine-local hook installation in that clone only; never validation evidence by itself",
            ),
            "controlled_policy_state": merge_barrier["policy_state"],
            "controlled_choices": {
                "push_gate_installation": merge_barrier["push_gate_installation"][
                    "policy_options_not_chosen"
                ],
                "merge_chain_validation": merge_barrier["merge_chain_policy_options_not_chosen"],
            },
            "rehearsal_boundary": merge_barrier["push_gate_installation"]["rehearsal"][
                "not_evidence_of"
            ],
            "evidence_produced": [
                "dated owner entries and the controlled policy-state update if the owner decides either row",
                "procedure or hosted-enforcement evidence only within the limits of the chosen policy",
            ],
            "consequences": [
                "answering these rows does not validate any historical merge head and does not make a red run green",
                "this phase is not a committed hard prerequisite of the scientific evidence sequence; this runbook does not invent one",
                "without an answer, every unproven push and every temporary recording-order row remains disclosure debt",
            ],
            "hard_no": [
                "never install or inspect a hook in another clone as repository automation",
                "never treat push-gate status, a lane-tip run or a supplementary record as make validate evidence",
                "never use --no-verify as a recorded compliance path or rewrite red history",
            ],
        },
        {
            "id": "p02-signing-reader-repair-decision",
            "title": "Decide whether unapplied signing-reader repairs are applied before dependent evidence",
            "actor": "owner/operator and session",
            "depends_on": ["p00-read-only-orientation"],
            "execution_state": "blocked_on_decision_and_optional_engineering",
            "register_rows": [],
            "human_or_external_input": ["owner/operator decision on each candidate repair"],
            "blockers": [
                "the H4 repair is already applied; the strict-parsing and authorization repairs remain unapplied patches",
                "an authorization-reader repair moves the engine fingerprint and dependent evidence",
                "a strict-parsing repair makes the old strict rehearsal stale",
            ],
            "candidate_repairs": candidate_repairs,
            "commands": command_rows(
                ["make signing-reader-parity-check"],
                actor="session",
                expected="read-only consistency check",
            )
            + command_rows(
                [
                    "git apply data/signing_reader_prototypes/strict_withdrawal_any_white_space.patch",
                    "git apply data/signing_reader_prototypes/strict_line_names_a_packet_policy.patch",
                    "make strict-json-rehearsal",
                ],
                actor="session under owner authorization, only if strict repairs are chosen",
                expected="strict rehearsal evidence is regenerated before any dependent signature",
            )
            + command_rows(
                [
                    "git apply data/signing_reader_prototypes/authorization_bullet_needs_text.patch",
                    "git apply data/signing_reader_prototypes/authorization_withdrawal_any_white_space.patch",
                    "make manifests",
                    "make leak-probe-rehearsal",
                    "make statute-mutants-freshness",
                    "make statute-report-adoption",
                ],
                actor="session under owner authorization, only if authorization repairs are chosen",
                expected="engine fingerprint followers and mutation evidence are refreshed; a full mutant run or valid adoption remains a separate question",
            ),
            "evidence_produced": [
                "a dated entry applying or consciously leaving each patch",
                "updated rehearsal/fingerprint followers when a patch is applied",
            ],
            "consequences": [
                "strict patches should be settled before the strict-pair matrix so one rehearsal pays for the final harness",
                "authorization patches should be settled before any probe authorization because they move the engine fingerprint and leak-evidence state",
                "leaving a patch unapplied leaves its documented hazard open and must not be described as repaired",
            ],
            "hard_no": [
                "do not widen a grant or signature while widening a withdrawal",
                "do not apply an engine-moving authorization patch casually during evidence collection",
            ],
        },
        {
            "id": "p03-legal-source-acquisition",
            "title": "Acquire legal sources under the S2 entry, then recheck on a distinct UTC day",
            "actor": "operator or lane under owner authorization",
            "depends_on": ["p00-read-only-orientation"],
            "execution_state": "blocked_no_s2_entry_no_records",
            "register_rows": [],
            "human_or_external_input": [
                "dated S2 entry naming which targets are fetched, by whom and on which day",
                "public network access to the allowed Planalto host",
            ],
            "blockers": [
                "the ledger has no records",
                "no first-pass target is acquired",
                "no distinct-day recheck is complete",
                "delegated targets have no candidate address until a professional or owner answer names one in an entry",
            ],
            "hash_binding": {
                "ledger": "data/legal_archive/acquisition_ledger.json",
                "schema_version": legal_packet["ledger"]["schema_version"],
                "raw_bodies_never_committed": True,
                "compare_on_recheck": "content.sha256 of token-stripped HTML only",
            },
            "commands": command_rows(
                ["make legal-source-acquisition-check"],
                actor="session",
                expected="read-only consistency check before acquisition",
            )
            + command_rows(
                [r["fetch_command"] for r in legal_targets],
                actor="operator or lane under owner authorization, after S2",
                expected="one public response at a time, in packet order; no command is permission before S2",
            )
            + command_rows(
                ["make legal-source-acquisition", "make legal-source-acquisition-check"],
                actor="operator or lane under owner authorization",
                expected="rebuilt plan and clean check after each acquisition batch",
            ),
            "offline_import_commands": legal_packet["offline_import_scaffold"]["commands"],
            "targets": legal_targets,
            "second_day_recheck_protocol": legal_packet["second_day_recheck_protocol"],
            "evidence_produced": [
                "hash-pinned xz pages under data/legal_archive/pages/",
                "schema-versioned acquisition ledger records with provenance fields",
                "distinct-day recheck records; differing content hashes both stay",
            ],
            "consequences": [
                "a fetched page is provenance evidence, not corpus text and not a legal answer",
                "second-hop veto targets can appear only after the act page is acquired and the plan is rebuilt",
                "offline inspect cannot prove time or final address; those remain operator statements",
            ],
            "hard_no": [
                "never commit raw inbox HTML",
                "never type a statute excerpt from a fetched page into the corpus by hand",
                "never fetch a delegated target with no candidate address",
            ],
        },
        {
            "id": "p04-legal-professional-questions-and-policy",
            "title": "Put the legal questions to a professional, then choose or scope out L2/L3/L4",
            "actor": "professional, owner and operator",
            "depends_on": ["p03-legal-source-acquisition"],
            "execution_state": "blocked_no_professional_answer_no_policy_decision",
            "register_rows": legal_rows,
            "human_or_external_input": [
                "answers to docs/LEGAL_L234_PERGUNTAS_AO_REVISOR.md",
                "answers to docs/LEGAL_L234_PERGUNTAS_SOBRE_FONTES.md",
                "owner/operator closure decisions for L2, L3 and L4",
            ],
            "blockers": [
                "no professional answer is in the tree",
                "the tree has no import path that turns a professional answer into evidence",
                "every L2/L3/L4 register row remains undecided",
                "prototype patches are evidence about consequences, not applied law",
            ],
            "commands": command_rows(
                [
                    "make legal-l234-evidence-check",
                    "make legal-l234-prototype-tests-check",
                    "make selective-pair-packages-check",
                ],
                actor="session",
                expected="read-only consistency checks of the evidence packages",
            )
            + command_rows(
                [
                    "python -m pytest " + " ".join(legal_tests["test_files"]),
                    "make manifests",
                    "make statute-mutants-freshness",
                    "make statute-report-adoption",
                ],
                actor="session under owner authorization only after a dated policy chooses a patch",
                expected="the chosen policy's test and fingerprint consequences are measured in the same change; heavy mutant work is separately scheduled",
            ),
            "prototype_patches": {
                path: {
                    "sha256": row["patch_sha256"],
                    "reversed_patch_restores_every_byte_of_src": row[
                        "reversed_patch_restores_every_byte_of_src"
                    ],
                    "pytest_exit_code_in_recorded_run": row["pytest_exit_code"],
                }
                for path, row in legal_tests["prototypes"].items()
            },
            "evidence_produced": [
                "committed professional answers in whatever intake format a dated entry establishes",
                "a dated entry and closure signing line for each chosen policy",
                "engine/corpus/proof edits only when the chosen policy requires them",
            ],
            "consequences": [
                "rules/transition.py, rules/tables.py, schema.py or validators/rfb_diff_fuzz.py invalidate the RFB receipt and require the live receipt path",
                "source or corpus edits require the archive/corpus rebuild path, never typed excerpts",
                "a decision to leave cases out of scope still requires the dated entry and closure line",
            ],
            "hard_no": [
                "do not convert prototype patches into law without a decision entry",
                "do not treat a professional question sheet as an answer",
                "do not mix the legal-question intake with the blind review key, gold, kit or reviewer instructions",
            ],
        },
        {
            "id": "p05-professional-review-production",
            "title": "Run the blinded professional review production path",
            "actor": "operator and two blind independent professionals",
            "depends_on": ["p00-read-only-orientation"],
            "execution_state": "blocked_operator_decisions_open_no_responses",
            "register_rows": review_rows,
            "human_or_external_input": [
                "operator answers to every review-rule question",
                "two professionals working blind and independently",
                "the operator's external record of who was engaged",
            ],
            "blockers": [
                "production path verdict is refused",
                "no response file exists",
                "every listed review operator decision is open",
                "scripted blind-minimum scenarios are controls, not review evidence",
            ],
            "hash_binding": {
                slot: {
                    "archive": row["archive_name"],
                    "archive_sha256": row["archive_sha256"],
                    "archive_bytes": row["archive_bytes"],
                    "response_template_sha256": row["response_template_sha256"],
                    "archive_members_sha256": row["files"],
                }
                for slot, row in review_slots.items()
            },
            "commands": command_rows(
                [c for phase in review["execution"] for c in phase["commands"]],
                actor="operator/reviewer as each phase names",
                expected="the phase completion stated in the review packet; phase zero remains blocked while decisions are open",
            ),
            "phase_detail": review["execution"],
            "refusal_classes": review["refusal_classes"],
            "rollback": review["rollback"],
            "evidence_produced": [
                "byte-identical response files committed before gold is shown",
                "operator intake lines printed from committed response bytes",
                "adjudication worksheet and byte-reproducible report under data/review/",
            ],
            "consequences": [
                "a wrong intake line is withdrawn and replaced, never edited",
                "a completed round with a gold fix owed is archived before the gold changes",
                "closure of the registered gate is separate from calling the review substantively passed",
            ],
            "hard_no": review["hard_stops"],
        },
        {
            "id": "p06-loss-profile-decision",
            "title": "Answer every loss-profile row and rebuild every follower of an adopted level",
            "actor": "operator, with professional input only when relied on",
            "depends_on": ["p00-read-only-orientation"],
            "conditional_dependencies": [
                "if the operator relies on professional legal interpretation for a coefficient, p04 comes first"
            ],
            "execution_state": "blocked_all_rows_undecided",
            "register_rows": loss_rows,
            "human_or_external_input": [
                "operator source/convention decisions for every loss-profile row",
                "professional input only for a coefficient whose answer relies on it",
            ],
            "blockers": [
                "every loss-profile register row is undecided",
                "the evidence packets price choices but decide none",
                "a non-registered typed value moves eval/loss.py and the engine fingerprint",
            ],
            "commands": command_rows(
                [
                    "make loss-profile-derivation-check",
                    "make loss-profile-sensitivity-check",
                    "make loss-profile-deepening-check",
                ],
                actor="session or operator",
                expected="read-only consistency checks before deciding",
            )
            + command_rows(
                [c["command"] for c in loss_deep["adoption"]["commands"]],
                actor="session under owner authorization after an operator entry adopts a moving level",
                expected="run in the order of the deepening artifact; some rows are conditional on the moved profile",
            ),
            "adoption_commands": loss_deep["adoption"]["commands"],
            "fingerprint_consequences": loss_deep["adoption"]["fingerprints"],
            "rollback": loss_deep["adoption"]["rollback"],
            "evidence_produced": [
                "a dated operator entry answering each row by a sourced value or the word convention",
                "CONTRACTS.md and citation strings made consistent before the tag when an answer changes them",
                "rebuilt derivation, sensitivity, deepening, baselines, number-only and paper artifacts as applicable",
            ],
            "consequences": [
                "eval/loss.py is in the gold engine fingerprint but not in the RFB receipt file set",
                "no RFB live comparison is owed for eval/loss.py alone",
                "after the tag, a different level is exploratory beside frozen text rather than an edit to it",
            ],
            "hard_no": [
                "do not choose the statistically convenient level after seeing model results",
                "do not describe a convention as statute",
            ],
        },
        {
            "id": "p07-strict-pair-evidence-and-signoff",
            "title": "Select and walk strict-parsing pairs, then sign both strict choices together",
            "actor": "operator and session under owner authorization",
            "depends_on": ["p02-signing-reader-repair-decision", "p00-read-only-orientation"],
            "execution_state": strict_ready["readiness_state"],
            "register_rows": strict_rows,
            "human_or_external_input": [
                "operator pair-selection entry",
                "harness-migration entry",
                "operator ruling on the second machine",
                "four durable rehearsal runs",
                "operator strict-parsing signature",
            ],
            "blockers": [b["blocker"] for b in strict_ready["blockers"]],
            "pair_matrix": simplified_strict_pairs(strict_ready),
            "commands": command_rows(
                ["make strict-json-unwalked-pair-readiness-check"],
                actor="session",
                expected="read-only consistency check",
            )
            + command_rows(
                [
                    "setup-durable-roots",
                    "R1-install; R1-context-and-preflight; R1-dry-run; R1-rehearsal; R1-archive",
                    "R2-install; R2-context-and-preflight; R2-dry-run; R2-rehearsal; R2-archive",
                    "R3-install; R3-context-and-preflight; R3-dry-run; R3-rehearsal; R3-archive",
                    "R4-install; R4-context-and-preflight; R4-dry-run; R4-rehearsal; R4-archive",
                    "collect-evidence",
                    "restoration-byte-comparison",
                ],
                actor="session under owner authorization after selection and harness migration",
                expected="copy the exact shell blocks of docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md; ids are not shell commands and not permission",
            ),
            "exact_command_blocks_are_in": {
                "document": "docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md",
                "manifest": "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
                "command_ids": [c["id"] for c in strict_ready["commands"]],
                "blocked_today_ids": [
                    c["id"] for c in strict_ready["commands"] if c["blocked_today"]
                ],
            },
            "operator_signature_checklist": strict_ready["operator_signature_checklist"],
            "signature_gate_unwalked_pairs": [
                row["pair"] for row in strict_evidence["signature_gate"] if row["walked_as"] is None
            ],
            "evidence_produced": [
                "durable context/preflight/dry-run/rehearsal/archive records for the four runs",
                "cross-run collection and restoration byte comparison",
                "strict_json_signoff.json filled by its own tool and a SIGNS-STRICT-JSON line in the operator entry",
            ],
            "consequences": [
                "walking a pair is evidence production, not adoption of either policy",
                "a harness edit invalidates the old rehearsal and strict artifacts",
                "machine context differences are evidence for the operator's second-machine ruling, not proof by themselves",
            ],
            "hard_no": [
                "do not run blocks marked blocked on the present harness",
                "do not sign from archived harness facts alone when the protocol conditions are unevaluated",
            ],
        },
        {
            "id": "p08-h4-reading-signoff",
            "title": "Choose the H4 reading, enroll the operator key, and sign the record",
            "actor": "operator only for key, line and signature; session only for checks",
            "depends_on": ["p00-read-only-orientation", "p06-loss-profile-decision"],
            "execution_state": "blocked_unsigned_key_not_enrolled",
            "register_rows": [],
            "loss_profile_dependency": {
                "why_hard": (
                    "the committed H4 matrix and signoff packet evaluate audit_strict at the fixed primary review fee; "
                    "the open principal choice changes audit_strict and the loss packets show H4 artifacts moving with it. "
                    "The edge is to the whole loss phase because that is the smallest committed decision phase containing "
                    "loss-principal; it is not a claim that every loss coefficient substantively moves H4."
                ),
                "principal_register_row": "loss-principal",
                "h4_profile": load_json(root, "data/manifests/h4_signoff_packet.json")["profile"],
                "h4_cpa_cost_brl": load_json(root, "data/manifests/h4_signoff_packet.json")[
                    "cpa_cost_brl"
                ],
                "loss_deepening_h4_scenarios_depend_on_principal": loss_deep["scripted_answerers"][
                    "h4_scenarios_whose_verdict_depends_on_the_principal"
                ],
                "loss_deepening_h4_scenarios_depend_on_fee": loss_deep["scripted_answerers"][
                    "h4_scenarios_whose_verdict_depends_on_the_fee"
                ],
            },
            "human_or_external_input": [
                "operator choice of four levels and the confidence-control disposition",
                "operator-controlled ssh-ed25519 key",
                "operator dated DECISIONS.md entry and attestation",
            ],
            "blockers": [
                "the H4 signoff record is unsigned",
                "the operator key is not enrolled",
                "the loss-principal row feeding audit_strict is still undecided",
                "the matrix and packet rows are scripted; no model selective-prediction figure exists",
                "some matrix levels require moving h4_reading and the draft wording before they can complete",
            ],
            "commands": command_rows(
                [
                    "make h4-signoff-check",
                    "make h4-signoff-rehearsal-check",
                    'make h4-signoff-template ARGS="--choice <axis=level ...>"',
                    "PYTHONPATH=src python scripts/h4_signoff.py payload",
                ],
                actor="session for checks; operator for template/payload decisions",
                expected="template and payload are printing aids only; they sign nothing",
            )
            + command_rows(
                [
                    "ssh-keygen -Y sign -f <operator private key> -n contabench-h4-signoff <payload file>",
                    "make h4-signoff-check",
                    "make h4-signoff-anchor-check",
                ],
                actor="operator",
                expected="the operator signs outside repository automation; anchor-check is a person-run network check and not validate",
            ),
            "hash_binding": {
                "matrix": load_json(root, "data/manifests/h4_signoff_packet.json")["bound_to"],
                "record": "data/manifests/h4_signoff.json",
                "key_record": "data/manifests/h4_operator_key.json",
            },
            "evidence_produced": [
                "filled signed H4 record with matrix/packet/wording hashes",
                "SIGNS-H4-READING line standing as its own line in the dated operator entry",
                "enrolled ssh-ed25519 public key and OpenSSH attestation of the record bytes",
            ],
            "consequences": [
                "a loss-profile answer that moves the principal inside audit_strict invalidates the economic premise under which the H4 packet was read",
                "a non-draft level also moves h4_reading, H4 wording and the draft level in the sensitivity script before the tag",
                "editing H4 wording makes the packet stale until rebuilt",
                "the offline gate cannot prove whose key it is; the anchor check is separate and networked",
            ],
            "hard_no": [
                "never enroll a key, write the signing line or sign the record for the operator",
                "do not use the rehearsal key as the operator key",
            ],
        },
        {
            "id": "p09-paper-choice-and-submission-distance",
            "title": "Record the paper choice only as the operator's own entry, and keep submission distance visible",
            "actor": "operator for the choice; session for checks",
            "depends_on": ["p00-read-only-orientation"],
            "conditional_dependencies": [
                "submission readiness depends on the professional, legal, strict, H4, loss, validation, freeze and confirmatory evidence tracks"
            ],
            "execution_state": "blocked_no_choice_submission_gate_not_ready",
            "register_rows": [],
            "human_or_external_input": ["operator choice of temporal or fallback"],
            "blockers": [
                "no paper choice is recorded",
                "the submission gate is not a validate step and is not ready",
                "the pilot is withdrawn and freeze readiness is false",
            ],
            "commands": command_rows(
                [
                    "make paper-choice-check",
                    "make paper",
                    "make paper-check",
                    "make paper-submission-check",
                ],
                actor="session or operator",
                expected="paper-choice and scaffold checks are consistency checks; submission check honestly fails while conditions are absent",
            ),
            "recording_line_form": "RECORDS-PAPER-CHOICE: <entry id> <temporal or fallback>",
            "withdrawal_form": "WITHDRAWS-PAPER-CHOICE: <entry id> <choice>",
            "freeze_not_passing": freeze_not_passing,
            "evidence_produced": [
                "a dated operator DECISIONS.md entry carrying the recording line as its own line",
                "paper_values.json /submission set to the same choice and entry",
                "regenerated paper scaffold and honest submission-gate output",
            ],
            "consequences": [
                "a recording line hidden, continued, contradicted or withdrawn does not stand",
                "choosing fallback does not make missing evidence unnecessary; it changes which claims the paper needs",
                "passing the submission gate is necessary and not sufficient because it does not read the paper",
            ],
            "hard_no": [
                "never write RECORDS-PAPER-CHOICE for the operator",
                "do not put a number in hand-written paper source",
            ],
        },
        {
            "id": "p10-downstream-validation-probe-freeze-confirmatory",
            "title": "Only after the evidence tracks: validation, mutation/named-defect evidence, G-b, freeze and confirmatory sequence",
            "actor": "owner/operator and session under owner authorization",
            "depends_on": [
                "p01-decision-inventory-and-cross-cutting-rules",
                "p04-legal-professional-questions-and-policy",
                "p05-professional-review-production",
                "p06-loss-profile-decision",
                "p07-strict-pair-evidence-and-signoff",
                "p08-h4-reading-signoff",
            ],
            "execution_state": "blocked_by_every_upstream_track_and_by_open_evidence_gates",
            "register_rows": [],
            "human_or_external_input": [
                "completed upstream evidence",
                "owner/operator G-b renewal decisions and probe authorization",
                "full validation and any heavyweight evidence runs scheduled outside a crowded worker phase",
            ],
            "blockers": [
                "the statute-mutant freshness state is not current on this tree",
                "the adoption class is weaker than byte-identical on this tree",
                "no completed full named-defect matrix on the integration head is committed",
                "the G-b renewal record is not decided and no new authorized probe evidence exists",
                "intermediate merge heads are only partially validated even though the integration head has green evidence",
            ],
            "commands": command_rows(
                [
                    "make closure-preflight ACTION=leak_probe OWNER=operator",
                    "make closure-preflight ACTION=freeze_generation OWNER=operator",
                    "make closure-preflight ACTION=confirmatory_run OWNER=operator",
                    "make closure-preflight ACTION=tag OWNER=operator",
                ],
                actor="session or operator",
                expected="diagnostic refusals until the upstream tracks close; performs nothing",
            )
            + command_rows(
                [
                    "make validate",
                    "make named-defects-logged",
                    "make statute-mutants",
                    "make leak-probe-preflight DECISION=<entry id>",
                ],
                actor="operator or session under owner authorization at the scheduled evidence stage",
                expected="heavyweight commands are not worker-phase commands and are never permission to build or probe test_frozen",
            ),
            "evidence_produced": [
                "exact-head validation and hosted CI evidence",
                "current mutation and named-defect evidence or honestly disclosed negative/incomplete records",
                "current authorized G-b evidence before freeze generation",
                "tag, freeze and confirmatory evidence only after their own gates",
            ],
            "consequences": [
                "a stale or revoked leak probe is evidence of another engine, not renewal evidence",
                "a segmented validation receipt is supplementary and is not accepted as the unsegmented exit condition",
                "a mutation-report adoption is limited to the planted rows and does not close named defects",
            ],
            "hard_no": [
                "never run a probe or build test_frozen without the operator's valid authorization entry",
                "never call a full run complete from an interrupted log",
                "never hide a red hosted run or a failed neutral control",
            ],
        },
        {
            "id": "p11-paper-submission-readiness",
            "title": "Evaluate paper submission only after the paper choice and the evidence sequence",
            "actor": "operator and session under owner authorization",
            "depends_on": [
                "p09-paper-choice-and-submission-distance",
                "p10-downstream-validation-probe-freeze-confirmatory",
            ],
            "execution_state": "blocked_choice_absent_and_upstream_evidence_open",
            "register_rows": [],
            "human_or_external_input": [
                "recorded operator paper choice",
                "closed upstream evidence and decision gates",
                "a readable paper, which no gate supplies",
            ],
            "blockers": [
                "no paper choice is recorded",
                "the tag, freeze and confirmatory sequence is downstream and open",
                "the submission gate is necessary and not sufficient because it does not read the paper",
            ],
            "commands": command_rows(
                [
                    "make paper",
                    "make paper-check",
                    "make paper-choice-check",
                    "make paper-submission-check",
                    "make paper-pdf",
                ],
                actor="session under owner authorization at the paper stage",
                expected="the scaffold, choice, submission and PDF checks are read with their stated limits; no failure is edited away",
            ),
            "evidence_produced": [
                "a generated paper whose values come from committed artifacts",
                "an honest submission-gate result and, when available, a clean PDF compile outside the tree",
            ],
            "consequences": [
                "the temporal paper needs its named temporal claims; the fallback paper needs its own smaller claim set",
                "a missing model result, withdrawn pilot, unsigned H4 record or absent gold review keeps the distance visible",
            ],
            "hard_no": [
                "do not call a scaffold a result paper",
                "do not pass over a failing submission row because the prose looks ready",
            ],
        },
    ]

    dependency_edges = []
    for phase in phases:
        for dep in phase.get("depends_on", []):
            dependency_edges.append({"from": dep, "to": phase["id"], "kind": "hard"})

    return {
        "schema_version": "1.0.0",
        "what": (
            "Dependency-correct execution runbook consolidating the committed professional-review, "
            "legal-source, strict-parsing, signing-reader, H4, loss-profile, push-gate/merge-chain "
            "policy, paper-choice and owner/operator packages. It reads committed artifacts, binds "
            "them by SHA-256, and decides nothing."
        ),
        "decision": f"DECISIONS.md {ENTRY}",
        "calls_no_model": True,
        "builds_no_test_frozen_item": True,
        "fetches_nothing": True,
        "decides": [],
        "recommends": [],
        "authorizes": [],
        "signs": [],
        "fetches": [],
        "imports_no_professional_answer": True,
        "writes_no_intake_signing_authorization_or_paper_choice_line": True,
        "inputs": input_rows(root),
        "current_state": current_state,
        "execution_order_reading": [
            "p00 is first.",
            "p01, p02 and the evidence-oriented tracks are parallel only where their dependencies say so.",
            "p03 may proceed in parallel with p05 after its own S2 entry; p04 may send professional questions in parallel but cannot close policy before source/professional input.",
            "p07 waits for the signing-reader repair decision so the final strict harness is rehearsed once.",
            "p08 waits for the loss-profile phase because that phase contains the open principal row of audit_strict on which the committed H4 evidence is evaluated; the edge is conservative phase granularity, not a claim that every loss coefficient moves H4.",
            "p01a is parallel validation-governance visibility, not a committed hard prerequisite of the scientific evidence sequence.",
            "p09 is only the paper-choice recording track; it does not block tag, probe, freeze or confirmatory evidence.",
            "p10 is downstream of the substantive tracks and is not a worker-phase command list; p11 is downstream of both p09 and p10.",
        ],
        "dependency_edges": dependency_edges,
        "phases": phases,
        "package_cross_reference": {
            "professional_review": "docs/REVIEW_OPERATOR_PACKET.md",
            "legal_sources": "docs/LEGAL_SOURCE_EXECUTION_PACKET.md",
            "legal_policy": "docs/LEGAL_L234_REVIEW_EVIDENCE.md",
            "strict_pairs": "docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md",
            "signing_readers": "docs/SIGNING_READER_PARITY.md",
            "h4": "docs/H4_SIGNOFF_PACKET.md and docs/H4_SIGNOFF_REHEARSAL.md",
            "loss_profiles": "docs/LOSS_PROFILE_DECISION_DEEPENING.md",
            "push_gate_merge_chain": "docs/MERGE_VALIDATION_STRUCTURAL_BARRIER.md",
            "paper": "docs/PAPER.md",
            "owner_operator_inventory": "docs/OPERATOR_DECISION_AGENDA.md",
        },
        "limits": [
            "The runbook consolidates evidence packages; it is not itself evidence about law, gold, a model, a reviewer or validation.",
            "Commands are bound to the tree state that wrote them. A regenerated input can move a hash, a refusal or a consequence and requires this runbook to be rebuilt.",
            "A command copied here for future execution is not authorization to execute it today.",
            "Mechanical dependency ordering cannot judge the substantive correctness of an operator, owner or professional answer.",
            "The wave-8 verifier report is context outside the repository. This artifact uses committed repository artifacts as its reproducible inputs rather than depending on that external file.",
        ],
    }


def _fmt_list(items: list[str]) -> str:
    if not items:
        return "—"
    return "<br>".join(f"`{x}`" if "/" in x or x.startswith("make ") else x for x in items)


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for row in rows:
        out.append("| " + " | ".join(str(x).replace("\n", "<br>") for x in row) + " |")
    return out


def render_block(m: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(BEGIN)
    lines.append("")
    lines.append(
        "Generated by `scripts/operator_execution_runbook.py` from the committed artifacts whose "
        "SHA-256 values are below. It executes no command and decides nothing."
    )
    lines.append("")
    c = m["current_state"]
    lines.append("## Current blockers at a glance")
    lines.append("")
    lines.extend(
        _table(
            ["Area", "State read from artifacts", "Immediate blockers"],
            [
                [
                    "owner/operator register",
                    f"{c['operator_register']['undecided']} undecided; {c['operator_register']['decided']} decided",
                    f"{c['operator_register']['unrowed_open_owner_operator_decision_gates']} further open owner/operator closure decision gates have no register row",
                ],
                [
                    "professional review",
                    f"{c['professional_review']['stage']}; production `{c['professional_review']['production_verdict']}`",
                    "no responses; "
                    + ", ".join(c["professional_review"]["open_operator_decisions"]),
                ],
                [
                    "legal sources",
                    f"{c['legal_sources']['ledger_records']} ledger records",
                    f"{c['legal_sources']['counts']['second_day_rechecks_complete']} completed rechecks; {c['legal_sources']['counts']['unanswered_source_refusals']} unanswered-source refusals",
                ],
                [
                    "strict parsing",
                    f"{c['strict_parsing']['readiness_state']}; signoff `{c['strict_parsing']['signoff_status']}`",
                    "; ".join(b["blocker"] for b in c["strict_parsing"]["blockers"]),
                ],
                [
                    "H4",
                    f"record `{c['h4']['signoff_status']}`; key `{c['h4']['operator_key_status']}`",
                    "unsigned record; key not enrolled; packet rows are scripted; loss-profile assumptions undecided",
                ],
                [
                    "loss profiles",
                    "all listed register rows undecided",
                    ", ".join(c["loss_profiles"]["undecided_register_rows"]),
                ],
                [
                    "push-gate/merge-chain policy",
                    f"push `{c['push_gate_merge_chain']['push_gate_decision']}`; merge chain `{c['push_gate_merge_chain']['merge_chain_decision']}`",
                    "machine-local hook boundary; scripted rehearsal only; historical merge rows not validated",
                ],
                [
                    "paper",
                    f"choice `{c['paper']['paper_choice']}`; decision `{c['paper']['decision']}`",
                    f"freeze ready_to_tag `{c['paper']['freeze_ready_to_tag']}`; submission distance remains",
                ],
                [
                    "downstream evidence",
                    f"mutant freshness `{c['downstream_evidence']['statute_mutants_freshness_state']}`; adoption `{c['downstream_evidence']['statute_report_adoption_class']}`; G-b `{c['downstream_evidence']['gb_renewal_record_status']}`",
                    "no completed current full named-defect matrix; no current authorized G-b renewal evidence",
                ],
            ],
        )
    )
    lines.append("")
    lines.append("## Dependency order")
    lines.append("")
    for item in m["execution_order_reading"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.extend(
        _table(
            ["From", "To", "Kind"],
            [[e["from"], e["to"], e["kind"]] for e in m["dependency_edges"]],
        )
    )
    lines.append("")
    lines.append("## Input artifact hashes")
    lines.append("")
    lines.extend(
        _table(
            ["Input", "Role", "SHA-256", "Bytes"],
            [[r["path"], r["role"], f"`{r['sha256']}`", str(r["bytes"])] for r in m["inputs"]],
        )
    )
    lines.append("")
    lines.append("## Execution phases")
    for phase in m["phases"]:
        lines.append("")
        lines.append(f"### `{phase['id']}` — {phase['title']}")
        lines.append("")
        lines.append(f"- Actor: {phase['actor']}.")
        lines.append(f"- State: `{phase['execution_state']}`.")
        if phase.get("depends_on"):
            lines.append(
                "- Hard dependencies: " + ", ".join(f"`{x}`" for x in phase["depends_on"]) + "."
            )
        else:
            lines.append("- Hard dependencies: none.")
        if phase.get("conditional_dependencies"):
            lines.append(
                "- Conditional dependencies: " + "; ".join(phase["conditional_dependencies"]) + "."
            )
        if phase.get("register_rows"):
            rr = phase["register_rows"]
            if isinstance(rr, dict):
                flat = sorted({x for v in rr.values() for x in v})
            else:
                flat = list(rr)
            lines.append(
                "- Register rows in scope: "
                + (", ".join(f"`{x}`" for x in flat) if flat else "none")
                + "."
            )
        if phase.get("human_or_external_input"):
            lines.append(
                "- Human/external input: " + "; ".join(phase["human_or_external_input"]) + "."
            )
        if phase.get("blockers"):
            lines.append("- Blockers:")
            for b in phase["blockers"]:
                lines.append(f"  - {b}")
        if phase.get("loss_profile_dependency"):
            dep = phase["loss_profile_dependency"]
            lines.append("- Loss-profile dependency of H4:")
            lines.append(f"  - {dep['why_hard']}")
            lines.append(
                f"  - committed H4 arithmetic: profile `{dep['h4_profile']}`, fee `{dep['h4_cpa_cost_brl']}`; "
                "scenarios depending on principal "
                + ", ".join(
                    f"`{x}`" for x in dep["loss_deepening_h4_scenarios_depend_on_principal"]
                )
                + "; scenarios depending on fee "
                + ", ".join(f"`{x}`" for x in dep["loss_deepening_h4_scenarios_depend_on_fee"])
                + "."
            )
        if phase.get("controlled_policy_state"):
            state = phase["controlled_policy_state"]
            lines.append("- Controlled push/merge-chain policy state:")
            lines.append(
                f"  - push-gate installation decision `{state['push_gate_installation']['decision']}`; "
                f"merge-chain validation decision `{state['merge_chain_validation']['decision']}`. "
                "Null means undecided; a non-null value is valid only with the dated entry the state names."
            )
            lines.append(
                "  - Rehearsal is not evidence of: " + "; ".join(phase["rehearsal_boundary"]) + "."
            )
        if phase.get("hash_binding"):
            lines.append("- Hash binding:")
            hb = phase["hash_binding"]
            if phase["id"] == "p05-professional-review-production":
                for slot, row in hb.items():
                    lines.append(
                        f"  - slot {slot}: archive `{row['archive_sha256']}` ({row['archive_bytes']} bytes); empty response `{row['response_template_sha256']}`"
                    )
            else:
                for k, v in hb.items():
                    lines.append(f"  - {k}: `{v}`")
        lines.append("- Commands:")
        lines.extend(
            _table(
                ["Actor", "Command", "Expected result"],
                [
                    [r["actor"], f"`{r['command']}`", r["expected_result"]]
                    for r in phase.get("commands", [])
                ],
            )
        )
        if phase.get("offline_import_commands"):
            lines.append("- Offline import command forms:")
            for name, cmd in phase["offline_import_commands"].items():
                lines.append(f"  - `{name}`: `{cmd}`")
        if phase.get("exact_command_blocks_are_in"):
            x = phase["exact_command_blocks_are_in"]
            lines.append(
                f"- Exact strict command blocks: `{x['document']}` / `{x['manifest']}`. Blocked-today ids: "
                + ", ".join(f"`{i}`" for i in x["blocked_today_ids"])
                + "."
            )
        if phase.get("targets"):
            lines.append("- Legal target rows with exact packet commands:")
            lines.extend(
                _table(
                    ["Seq", "Target", "Network command after S2", "Offline inspect command"],
                    [
                        [
                            str(r["sequence"]),
                            f"`{r['target']}`",
                            f"`{r['fetch_command']}`",
                            f"`{r['offline_inspect_command']}`",
                        ]
                        for r in phase["targets"]
                    ],
                )
            )
        if phase.get("pair_matrix"):
            lines.append("- Strict pair matrix, all unselected:")
            lines.extend(
                _table(
                    ["Pair", "Scenario", "In harness", "Evidence", "Readiness"],
                    [
                        [
                            r["pair"],
                            f"`{r['scenario']}`",
                            str(r["scenario_present_in_committed_harness"]).lower(),
                            r["evidence_state_today"],
                            r["execution_readiness"],
                        ]
                        for r in phase["pair_matrix"]
                    ],
                )
            )
        if phase.get("adoption_commands"):
            lines.append(
                "- Ordered follower commands if an adopted loss level moves a typed value:"
            )
            lines.extend(
                _table(
                    ["Order", "Command", "Rebuilds"],
                    [
                        [str(i + 1), f"`{r['command']}`", r["rebuilds"]]
                        for i, r in enumerate(phase["adoption_commands"])
                    ],
                )
            )
        if phase.get("prototype_patches"):
            lines.append("- Legal prototype patches, none applied:")
            lines.extend(
                _table(
                    ["Patch", "SHA-256", "Rollback restores src bytes", "Recorded pytest exit"],
                    [
                        [
                            f"`{p}`",
                            f"`{r['sha256']}`",
                            str(r["reversed_patch_restores_every_byte_of_src"]).lower(),
                            str(r["pytest_exit_code_in_recorded_run"]),
                        ]
                        for p, r in phase["prototype_patches"].items()
                    ],
                )
            )
        if phase.get("freeze_not_passing"):
            lines.append("- Freeze items not passing:")
            lines.extend(
                _table(
                    ["Stage", "Item", "Status"],
                    [
                        [r["stage"], f"`{r['id']}`", r["status"]]
                        for r in phase["freeze_not_passing"]
                    ],
                )
            )
        if phase.get("recording_line_form"):
            lines.append(
                f"- Recording form, for the operator only: `{phase['recording_line_form']}`"
            )
            lines.append(f"- Withdrawal form: `{phase['withdrawal_form']}`")
        lines.append("- Evidence that would be produced:")
        for item in phase.get("evidence_produced", []):
            lines.append(f"  - {item}")
        lines.append("- Consequences:")
        for item in phase.get("consequences", []):
            lines.append(f"  - {item}")
        if phase.get("hard_no"):
            lines.append("- Hard no:")
            for item in phase["hard_no"]:
                lines.append(f"  - {item}")
    lines.append("")
    lines.append("## Cross-reference to authoritative package text")
    lines.append("")
    lines.extend(
        _table(
            ["Area", "Artifact"],
            [[k, f"`{v}`"] for k, v in m["package_cross_reference"].items()],
        )
    )
    lines.append("")
    lines.append("## Limits")
    lines.append("")
    for item in m["limits"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append(END)
    return "\n".join(lines) + "\n"


def render_doc(block: str) -> str:
    return (
        "# Operator execution runbook\n\n"
        "**Consolidated runbook, not evidence and not a decision.** "
        + NO_DECISION_SENTENCE
        + "\n\n"
        "The wave-9 packages already contain detailed commands and controls. This document orders "
        "those packages against each other, binds their current bytes by hash, names the blockers, "
        "and states the consequences of executing or not executing each track. Where text differs, "
        "the domain packet named in the cross-reference is authoritative for its own details and this "
        "runbook is authoritative only for the consolidation it actually reads.\n\n"
        "Do not execute heavyweight, network, professional-evidence, signing, probe or validation "
        "steps merely because they are printed here. They are dependency instructions for a later "
        "authorized operator/state, not permission.\n\n" + block
    )


def outputs(root: Path) -> tuple[dict[str, str], dict[str, Any]]:
    m = build_manifest(root)
    manifest_text = json.dumps(m, indent=2, ensure_ascii=False) + "\n"
    doc_text = render_doc(render_block(m))
    return {OUT_REL: manifest_text, DOC_REL: doc_text}, m


def write_or_check(root: Path, write: bool) -> list[str]:
    files, _ = outputs(root)
    problems = []
    for rel, text in files.items():
        path = root / rel
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        elif not path.exists():
            problems.append(f"{rel}: missing")
        elif path.read_text(encoding="utf-8") != text:
            problems.append(f"{rel}: stale; run make operator-execution-runbook")
    return problems


def status(root: Path) -> int:
    m = build_manifest(root)
    c = m["current_state"]
    blocked = []
    for phase in m["phases"]:
        if phase["execution_state"] != "executable_read_only":
            blocked.append((phase["id"], phase["execution_state"]))
    print(f"operator register: {c['operator_register']['undecided']} undecided rows")
    print(f"professional review: {c['professional_review']['production_verdict']}")
    print(f"legal ledger records: {c['legal_sources']['ledger_records']}")
    print(f"strict parsing: {c['strict_parsing']['readiness_state']}")
    print(f"H4: {c['h4']['signoff_status']}; key {c['h4']['operator_key_status']}")
    print(f"paper choice: {c['paper']['paper_choice']}")
    print("blocked phases:")
    for ident, state in blocked:
        print(f"- {ident}: {state}")
    print(NO_DECISION_SENTENCE)
    return 2 if blocked else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    build = sub.add_parser("build")
    build.add_argument("--write", action="store_true")
    sub.add_parser("status")
    args = parser.parse_args(argv)
    if args.cmd == "status":
        return status(ROOT)
    problems = write_or_check(ROOT, args.write)
    if problems:
        for p in problems:
            print(p, file=sys.stderr)
        return 1
    print(
        "operator execution runbook: current"
        if not args.write
        else "operator execution runbook: written"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
