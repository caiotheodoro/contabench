"""Execution agenda for the owner/operator decision register (DECISIONS.md D184).

This consolidates the register of D171 with the closure matrix and the committed evidence
packets. It is a reading of committed artifacts, not a decision procedure: no row is decided
here, no option is recommended, no gate is signed and no access is authorized.

    build [--write]   compare (or rewrite) data/manifests/operator_decision_agenda.json and
                      the generated block of docs/OPERATOR_DECISION_AGENDA.md
    status            print the counts and every refusal; exit 2 when anything is refused

The important boundary is in the name "minimum sufficient decision subset". The subsets are
minimum only for the owner/operator decisions visible to the closure matrix and the decision
records named below. They are never sufficient for a milestone: evidence, engineering,
reviewer, professional and outside-party work is reported beside them, not solved by them.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT_REL = "data/manifests/operator_decision_agenda.json"
DOC_REL = "docs/OPERATOR_DECISION_AGENDA.md"
MATRIX_REL = "data/manifests/closure_matrix.json"
REVIEW_PATH_REL = "data/manifests/review_production_path.json"
GB_RECORD_REL = "data/manifests/gb_renewal_record.json"
GB_PROTOCOL_REL = "docs/GB_RENEWAL_PROTOCOL.md"
STRICT_SIGNOFF_REL = "data/manifests/strict_json_signoff.json"
STRICT_EVIDENCE_REL = "data/manifests/strict_json_decision_evidence.json"
LEGAL_PLAN_REL = "data/legal_archive/acquisition_plan.json"
MERGE_BARRIER_REL = "data/integration/merge_validation_structural_barrier/wave9-integrated.json"
REGISTER_OUT_REL = "data/manifests/operator_decision_register.json"
ENTRY = "D184"
BEGIN = "<!-- BEGIN GENERATED: operator-decision-agenda -->"
END = "<!-- END GENERATED: operator-decision-agenda -->"
ROLES = ("operator", "owner")
ACTIONS = ("tag", "leak_probe", "freeze_generation", "confirmatory_run")
REVIEW_TRIGGER_GATES = {"review-reviewers-engaged", "freeze:gold-review-bound"}
GB_TRIGGER_GATES = {"issue-22-probe-authorization", "freeze:seed-decision"}
PUSH_MERGE_ROWS = ("merge-chain-validation-policy", "push-gate-installation-policy")

LIMITS = [
    "A subset is minimum only among owner/operator decision items under the mechanical expansion rules in this manifest. It is not sufficient for the milestone, because evidence, engineering, reviewer, professional and outside-party work is outside the subset.",
    "The closure matrix counts unstaged open decision gates against its actions. The agenda follows that conservative reading rather than deciding which unstaged gate should matter.",
    "Rows without a closure gate enter a milestone subset only when a committed decision record or production path states that they come first. Other ungated rows remain execution-ready but are not claimed to block that milestone.",
    "The paper subset is the tag subset plus the open decision gates in the dependency closure of issue-30-paper-sections. It is not a paper plan and does not choose a paper.",
    "Exact evidence is given as artifact paths, pointers, gate evidence strings and machine states. This script does not judge whether an answer is substantively correct.",
    "The prose detector is a pattern list inherited from the D171 register. It detects operator and owner formulations it knows; it still does not read meaning.",
    "The committed operator register is an input. Its own check is responsible for proving that the register is what the tree gives; this agenda does not rerun that check.",
]


class AgendaError(Exception):
    pass


def load_operator_module():
    if "operator_decisions" in sys.modules:
        return sys.modules["operator_decisions"]
    path = ROOT / "scripts" / "operator_decisions.py"
    spec = importlib.util.spec_from_file_location("operator_decisions", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["operator_decisions"] = module
    spec.loader.exec_module(module)
    return module


def pointer(doc: Any, path: str) -> Any:
    for part in [p for p in path.strip("/").split("/") if p]:
        doc = doc[int(part)] if isinstance(doc, list) else doc[part]
    return doc


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _gate_index(matrix: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {g["id"]: g for g in matrix["gates"]}


def _open_decision_gates(gates: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        gid: g
        for gid, g in gates.items()
        if g["kind"] == "decision" and g["owner"] in ROLES and g["state"] == "open"
    }


def _ancestors(gates: dict[str, dict[str, Any]], gid: str) -> set[str]:
    seen: set[str] = set()
    todo = list(gates.get(gid, {}).get("depends_on", []))
    while todo:
        cur = todo.pop()
        if cur in seen or cur not in gates:
            continue
        seen.add(cur)
        todo.extend(gates[cur]["depends_on"])
    return seen


def _gate_brief(g: dict[str, Any]) -> dict[str, Any]:
    return {
        "gate": g["id"],
        "kind": g["kind"],
        "owner": g["owner"],
        "state": g["state"],
        "binding_stage": g["binding_stage"],
        "title": g["title"],
        "evidence_missing": list(g["evidence_missing"]),
        "next_step": g["next_step"],
        "open_dependencies": list(g["open_dependencies"]),
        "blocks": list(g["blocks"]),
        "workable_now": g["workable_now"],
        "options": list(g["options"]),
    }


def _row_gate_ids(row: dict[str, Any]) -> list[str]:
    return [g["gate"] if isinstance(g, dict) else g for g in row.get("closure_gates", [])]


def _expand_row_subset(rowset: set[str], rows: dict[str, dict[str, Any]]) -> set[str]:
    """Shared gates and row dependencies are part of the same executable decision subset."""
    changed = True
    out = set(rowset)
    while changed:
        changed = False
        gates_in = {g for rid in out for g in _row_gate_ids(rows[rid])}
        for rid, row in rows.items():
            if rid not in out and any(g in gates_in for g in _row_gate_ids(row)):
                out.add(rid)
                changed = True
        for rid in list(out):
            for dep in rows[rid].get("comes_after", []):
                other = dep["row"]
                if other in rows and other not in out:
                    out.add(other)
                    changed = True
    return out


def _review_package(
    rows: dict[str, dict[str, Any]], review_path: dict[str, Any], rowed_gates: set[str]
) -> tuple[dict[str, Any], list[str]]:
    problems = []
    by_q = {
        r.get("question_key"): rid
        for rid, r in rows.items()
        if r.get("question_list") == "review-questions"
    }
    gates_needed = []
    row_ids = []
    for item in review_path["operator_decisions_open"]:
        ident = item["id"]
        if ident.startswith("blind-minimum-Q"):
            key = ident.removeprefix("blind-minimum-")
            rid = by_q.get(key)
            if rid is None:
                problems.append(f"review production path names {ident} and no register row does")
            else:
                row_ids.append(rid)
                if rows[rid]["question"] != item["question"]:
                    problems.append(f"review production path question of {ident} is not {rid}'s")
        else:
            gates_needed.append(ident)
    missing_rows = sorted(set(by_q.values()) - set(row_ids))
    problems += [
        f"review row {r} is not in the production path's open decisions" for r in missing_rows
    ]
    row_ids = sorted(set(row_ids), key=lambda x: (len(x), x))
    unrowed = sorted(g for g in gates_needed if g not in rowed_gates)
    package = {
        "id": "professional-review-before-kit",
        "title": "Answer the review-rule questions before any kit is sent",
        "register_rows": row_ids,
        "unrowed_decision_gates": unrowed,
        "basis": [
            {
                "artifact": REVIEW_PATH_REL,
                "pointer": "/operator_decisions_open",
                "means": "the production path refuses while one listed operator decision is open",
            },
            {
                "artifact": REVIEW_PATH_REL,
                "pointer": "/operator_checklist/0",
                "means": "step 1 says every listed question is answered before a kit is sent",
            },
        ],
        "exact_evidence_needed": [
            "a dated DECISIONS.md entry answering each listed question; `leave as registered` is an answer",
            "the scorer and CONTRACTS.md section 10 changed in the same commit when an answer changes a rule",
            "the operator decision register row updated in the same change for each register row",
        ],
        "consequence_of_no_decision": [
            "review_production_path refuses with operator_decision_open",
            "the professional-review evidence path cannot start its production kit step",
        ],
        "prerequisite_input": ["two reviewers, outside this artifact"],
    }
    return package, problems


def _packages(
    rows: dict[str, dict[str, Any]],
    gates: dict[str, dict[str, Any]],
    review_path: dict[str, Any],
    gb_record: dict[str, Any],
    strict_signoff: dict[str, Any],
    strict_evidence: dict[str, Any],
    legal_plan: dict[str, Any],
    merge_barrier: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    problems = []
    rowed_gates = {g for row in rows.values() for g in _row_gate_ids(row)}
    review, review_problems = _review_package(rows, review_path, rowed_gates)
    problems += review_problems

    record_order = list(gb_record["choices"])
    gb_rows = sorted(
        (rid for rid, r in rows.items() if r.get("question_list") == "gb-choices"),
        key=lambda rid: record_order.index(rows[rid]["question_key"]),
    )
    record_keys = sorted(gb_record["choices"])
    row_keys = sorted(rows[r].get("question_key") for r in gb_rows)
    if record_keys != row_keys:
        problems.append(
            f"G-b record choices {record_keys} are not the register question keys {row_keys}"
        )
    gb_record_package = {
        "id": "gb-renewal-record",
        "title": "Complete the six choices of the G-b renewal record",
        "register_rows": gb_rows,
        "unrowed_decision_gates": [],
        "basis": [
            {
                "artifact": GB_RECORD_REL,
                "pointer": "/choices",
                "means": "the record has one field per choice and is committed not_decided",
            },
            {
                "artifact": GB_PROTOCOL_REL,
                "quote": "Decide the six choices of the record",
                "means": "the protocol puts those choices before the grant and probe",
            },
        ],
        "exact_evidence_needed": [
            "status decided in data/manifests/gb_renewal_record.json with every choice filled",
            "the dated entry, engine fingerprint, design-manifest hash and date the record schema requires",
            "make gb-renewal-record-check passing before leak-probe-preflight is expected to be clean",
        ],
        "consequence_of_no_decision": [
            "the renewal procedure cannot pass its first step",
            "a partial or undecided record grants nothing and binds no probe",
        ],
        "prerequisite_input": [],
    }

    probe_gate = gates["issue-22-probe-authorization"]
    probe_dependency_gates = set(probe_gate["open_dependencies"])
    probe_rows = set(gb_rows)
    probe_rows.add("gb-probe-authorization")
    for rid, row in rows.items():
        if any(g in probe_dependency_gates for g in _row_gate_ids(row)):
            probe_rows.add(rid)
    probe_rows = sorted(_expand_row_subset(probe_rows, rows))
    gb_probe_package = {
        "id": "gb-probe-authorization",
        "title": "Authorize at most one probe only after the renewal record and rule rows",
        "register_rows": probe_rows,
        "unrowed_decision_gates": [],
        "depends_on_packages": ["gb-renewal-record"],
        "basis": [
            {
                "artifact": MATRIX_REL,
                "pointer": "/gates",
                "means": "issue-22-probe-authorization waits on the seed, prior-access, failed-probe and grant-label gates",
            },
            {
                "artifact": GB_PROTOCOL_REL,
                "quote": "Write the dated entry with its reversal clause and its grant line",
                "means": "the grant is step 3, after the record and final-engine steps",
            },
        ],
        "exact_evidence_needed": [
            probe_gate["evidence_missing"][0],
            "the authorization line in the form docs/LEAK_PROBE_OPERATOR_PACKET.md specifies, written by the operator",
            "make leak-probe-preflight DECISION=<id> listing nothing before the one probe is run",
        ],
        "consequence_of_no_decision": [
            "issue-22-probe-authorization stays open",
            "freeze:leak-evidence-current has no authorized current probe record",
            "the stale adopted evidence remains evidence of another engine, not renewal evidence",
        ],
        "prerequisite_input": [],
    }

    strict_rows = sorted(
        rid for rid, r in rows.items() if r.get("question_list") == "strict-choices"
    )
    strict_keys = sorted(strict_signoff["choices"])
    strict_row_keys = sorted(rows[r].get("question_key") for r in strict_rows)
    if strict_keys != strict_row_keys:
        problems.append(
            f"strict signoff choices {strict_keys} are not the register question keys {strict_row_keys}"
        )
    unwalked = [
        row["pair"] for row in strict_evidence["signature_gate"] if row["walked_as"] is None
    ]
    strict_package = {
        "id": "strict-json-signoff",
        "title": "Walk the needed pair and sign both strict-parsing choices together",
        "register_rows": strict_rows,
        "unrowed_decision_gates": [],
        "basis": [
            {
                "artifact": STRICT_SIGNOFF_REL,
                "pointer": "/choices",
                "means": "both choices are fields of one unsigned signoff record",
            },
            {
                "artifact": STRICT_EVIDENCE_REL,
                "pointer": "/signature_gate",
                "means": "the gate refuses a pair no rehearsal scenario walked",
            },
        ],
        "exact_evidence_needed": [
            "data/manifests/strict_json_signoff.json filled by its own tool with both choices, consequences, binding and decision",
            "a SIGNS-STRICT-JSON line in the dated entry named by the record",
            "for the pair chosen, a rehearsal scenario walked or a new rehearsal under the unwalked-pair protocol",
        ],
        "unwalked_pairs": unwalked,
        "consequence_of_no_decision": [
            "issue-25-amount-type and issue-25-t1real-envelope stay open",
            "no strict-parsing pair can be signed while its rehearsal evidence is absent",
        ],
        "prerequisite_input": [],
    }

    loss_rows = sorted(
        rid for rid, r in rows.items() if "issue-31-loss-profiles" in _row_gate_ids(r)
    )
    loss_package = {
        "id": "loss-profile-gate",
        "title": "Answer every loss-profile row before the shared closure gate can be signed",
        "register_rows": loss_rows,
        "unrowed_decision_gates": [],
        "basis": [
            {
                "artifact": MATRIX_REL,
                "pointer": "/gates",
                "means": "every row watches the same open gate issue-31-loss-profiles",
            },
            {
                "artifact": "data/manifests/loss_profile_decision_deepening.json",
                "pointer": "/decides",
                "means": "the deepening artifact still decides nothing",
            },
        ],
        "exact_evidence_needed": list(gates["issue-31-loss-profiles"]["evidence_missing"]),
        "consequence_of_no_decision": [
            "issue-31-loss-profiles stays open and blocks the actions the closure matrix lists",
            "the loss profiles remain registered draft values or conventions without the operator's source decision",
        ],
        "prerequisite_input": [],
    }

    legal_rows = sorted(
        rid for rid, r in rows.items() if r.get("question_list") == "legal-findings"
    )
    legal_package = {
        "id": "legal-scope-and-source-input",
        "title": "Obtain source/professional input before choosing the L2, L3 and L4 policies",
        "register_rows": legal_rows,
        "unrowed_decision_gates": [],
        "basis": [
            {
                "artifact": LEGAL_PLAN_REL,
                "pointer": "/counts",
                "means": "no source address has been requested and the ledger has no record",
            },
            {
                "artifact": LEGAL_PLAN_REL,
                "pointer": "/questions/an_answer_is_in_the_tree",
                "means": "no professional answer is in the tree",
            },
        ],
        "exact_evidence_needed": [
            "the source records required by the acquisition plan for the policy an answer relies on",
            "a professional answer to the committed Portuguese questions when the policy relies on professional interpretation",
            "the closure signing line and any engine/corpus/proof edits the chosen policy names, with the RFB receipt path when rules/transition.py changes",
        ],
        "acquisition_order": list(legal_plan["acquisition_order"]),
        "consequence_of_no_decision": [
            "issue-32-legal-scope and issue-32-l4-personal-consumption-credit stay open",
            "the engine cases remain neither priced nor consciously declared out of scope",
        ],
        "prerequisite_input": ["professional", "outside legal sources"],
    }

    ci_rows = sorted(
        rid for rid, r in rows.items() if rid.startswith("ci-") and r.get("closure_gates")
    )
    ci_ungated_rows = sorted(
        rid for rid, r in rows.items() if rid.startswith("ci-") and not r.get("closure_gates")
    )
    ci_package = {
        "id": "ci-recording-rules",
        "title": "Settle the three CI closure rules; keep the ungated CI questions visibly separate",
        "register_rows": ci_rows,
        "adjacent_ungated_register_rows": ci_ungated_rows,
        "unrowed_decision_gates": [],
        "basis": [
            {
                "artifact": MATRIX_REL,
                "pointer": "/gates",
                "means": "three rows watch closure decision gates; the derived-state and displacement rows have no gate",
            }
        ],
        "exact_evidence_needed": [
            "a dated entry and SIGNS-CLOSURE-GATE line for each of the three gated rules",
            "for an adjacent ungated question, a dated entry in words if the operator takes it up",
        ],
        "consequence_of_no_decision": [
            "issue-16-tag-commit-rule stays open and blocks action:tag directly",
            "the temporary wave-8 recording-order debt has no permanent operator rule",
            "the exact wave-16 green observation remains displaced under the rule in force and make ci-receipt-check stays red",
        ],
        "prerequisite_input": [],
    }

    push_rows = sorted(rid for rid in PUSH_MERGE_ROWS if rid in rows)
    if push_rows != sorted(PUSH_MERGE_ROWS):
        problems.append(
            "the register does not carry exactly the two controlled push/merge-chain rows"
        )
    state = merge_barrier["policy_state"]
    push_open = state["push_gate_installation"]["decision"] is None
    merge_open = state["merge_chain_validation"]["decision"] is None
    if not push_open or not merge_open:
        problems.append("a controlled push/merge-chain policy state is no longer null")
    push_options = [
        row["id"] for row in merge_barrier["push_gate_installation"]["policy_options_not_chosen"]
    ]
    merge_options = [row["id"] for row in merge_barrier["merge_chain_policy_options_not_chosen"]]
    for rid, expected in (
        ("push-gate-installation-policy", push_options),
        ("merge-chain-validation-policy", merge_options),
    ):
        if rid in rows and rows[rid]["options"] != expected:
            problems.append(f"{rid} options are not the controlled packet options")
    push_merge_package = {
        "id": "push-gate-and-merge-chain-policy",
        "title": "Answer the two controlled integration-validation policy rows without calling either answer validation evidence",
        "register_rows": push_rows,
        "unrowed_decision_gates": [],
        "basis": [
            {
                "artifact": MERGE_BARRIER_REL,
                "pointer": "/policy_state",
                "means": "both controlled policy decisions are null and a non-null value is valid only with its dated entry",
            },
            {
                "artifact": MERGE_BARRIER_REL,
                "pointer": "/push_gate_installation/rehearsal",
                "means": "the hook rows are scripted controls in a rehearsal repository, never evidence about a real clone",
            },
            {
                "artifact": MERGE_BARRIER_REL,
                "pointer": "/validation_invariants",
                "means": "supplementary records are not validation, red receipts are not rewritten, and history is not rewritten",
            },
        ],
        "exact_evidence_needed": [
            "one dated owner entry for each row, naming a controlled option and carrying a reversal clause",
            "data/integration/push_gate_merge_chain_policy_state.json moved in the same change to the controlled decision and entry id",
            "for a hook-installation answer, machine-local installation or disclosure evidence exactly scoped to that answer, with no claim of hosted enforcement unless owner evidence exists",
            "for a merge-chain answer, the supplementary-record, backfill, regeneration and exact-validation consequences stated in the same entry",
        ],
        "controlled_options": {
            "push-gate-installation-policy": push_options,
            "merge-chain-validation-policy": merge_options,
        },
        "consequence_of_no_decision": [
            "both controlled policy-state fields stay null and the structural-barrier packet remains open_not_decided",
            "a push from a clone whose hook state is not shown proves no push-gate compliance",
            "the wave-9 merge heads remain not_validated and the recursive recording-order debt remains without a permanent owner policy",
        ],
        "prerequisite_input": ["owner policy answer"],
        "not_evidence_and_not_permission": [
            "the scripted rehearsal does not inspect or install a hook in this or any other real clone",
            "answering either row would operate a policy; it would not validate a merge head or make a red run green",
        ],
    }

    packages = [
        review,
        gb_record_package,
        gb_probe_package,
        strict_package,
        loss_package,
        legal_package,
        ci_package,
        push_merge_package,
    ]
    known = {r for p in packages for r in p["register_rows"]}
    problems += [f"package names unknown row {r}" for r in sorted(known - set(rows))]
    return packages, problems


def _actions_by_gate(matrix: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for action, doc in matrix["actions"].items():
        for reason in doc["reasons"]:
            out.setdefault(reason["gate"], []).append(
                {
                    "action": action,
                    "class": reason["class"],
                    "via": reason.get("via"),
                    "why": reason["why"],
                }
            )
    return out


def _row_item(
    row: dict[str, Any],
    gates: dict[str, dict[str, Any]],
    actions_by_gate: dict[str, list[dict[str, Any]]],
    package_membership: dict[str, list[str]],
    ways_of_recording: dict[str, str],
) -> dict[str, Any]:
    gate_ids = _row_gate_ids(row)
    dependency_gates = sorted(
        {
            dep
            for gid in gate_ids
            if gid in gates
            for dep in gates[gid]["open_dependencies"]
            if dep not in gate_ids
        }
    )
    evidence = [
        {
            "kind": "recording_rule",
            "exact": ways_of_recording[row["recorded_by"]],
            "recorded_by_key": row["recorded_by"],
            "read_from": "data/operator/decision_register.json",
        },
        {
            "kind": "states_that_say_open",
            "exact": row["null_states"],
            "read_from": REGISTER_OUT_REL,
        },
    ]
    if row.get("packet"):
        evidence.append({"kind": "packet", "exact": row["packet"], "read_from": row["packet"]})
    for gid in gate_ids:
        if gid in gates:
            evidence.append(
                {
                    "kind": "closure_gate_evidence_missing",
                    "gate": gid,
                    "exact": list(gates[gid]["evidence_missing"]),
                    "next_step": gates[gid]["next_step"],
                    "read_from": MATRIX_REL,
                }
            )
    for gid in dependency_gates:
        if gid in gates:
            evidence.append(
                {
                    "kind": "prerequisite_gate_evidence_missing",
                    "gate": gid,
                    "exact": list(gates[gid]["evidence_missing"]),
                    "next_step": gates[gid]["next_step"],
                    "read_from": MATRIX_REL,
                }
            )
    if row.get("needs_input_from"):
        evidence.append(
            {
                "kind": "outside_input",
                "exact": list(row["needs_input_from"]),
                "read_from": "data/operator/decision_register.json",
            }
        )
    machine_consequences = []
    for gid in gate_ids:
        if gid in gates:
            machine_consequences.append(
                {
                    "kind": "closure_gate_stays_open",
                    "gate": gid,
                    "blocks": list(gates[gid]["blocks"]),
                    "milestone_reasons": actions_by_gate.get(gid, []),
                }
            )
    if not gate_ids:
        machine_consequences.append(
            {"kind": "no_closure_gate", "exact": row.get("no_gate_because")}
        )
    if "gb-renewal-record" in package_membership.get(row["id"], []):
        machine_consequences.append(
            {
                "kind": "decision_record_incomplete",
                "exact": "data/manifests/gb_renewal_record.json remains not_decided or partly empty, and the renewal procedure stops before its grant step",
            }
        )
    if "professional-review-before-kit" in package_membership.get(row["id"], []):
        machine_consequences.append(
            {
                "kind": "production_path_refusal",
                "exact": "operator_decision_open remains a refusal of the professional-review production path",
            }
        )
    return {
        "id": row["id"],
        "kind": "register_row",
        "question": row["question"],
        "owner": row["owner"],
        "needs_input_from": row.get("needs_input_from", []),
        "issue": row["issue"],
        "entries": row["entries"],
        "decision": row["decision"],
        "decided_by": row.get("decided_by"),
        "layer": row.get("layer"),
        "closure_gates": gate_ids,
        "comes_after_register_rows": row.get("comes_after", []),
        "prerequisite_gates": [_gate_brief(gates[g]) for g in dependency_gates if g in gates],
        "packages": package_membership.get(row["id"], []),
        "options": row["options"],
        "exact_evidence_needed": evidence,
        "consequences_of_no_decision": {
            "machine_visible": machine_consequences,
            "artifact_consequences": row["consequences"],
        },
        "workable_now": not row.get("comes_after"),
    }


def _unrowed_gate_item(
    gate: dict[str, Any], actions_by_gate: dict[str, list[dict[str, Any]]]
) -> dict[str, Any]:
    return {
        "id": "gate:" + gate["id"],
        "gate": gate["id"],
        "kind": "closure_decision_without_register_row",
        "question": gate["title"],
        "owner": gate["owner"],
        "issue": gate.get("issue"),
        "state": gate["state"],
        "binding_stage": gate["binding_stage"],
        "workable_now": gate["workable_now"],
        "open_dependencies": list(gate["open_dependencies"]),
        "options": list(gate["options"]),
        "exact_evidence_needed": list(gate["evidence_missing"]),
        "next_step": gate["next_step"],
        "consequences_of_no_decision": {
            "machine_visible": [
                {
                    "kind": "closure_gate_stays_open",
                    "gate": gate["id"],
                    "blocks": list(gate["blocks"]),
                    "milestone_reasons": actions_by_gate.get(gate["id"], []),
                }
            ]
        },
        "why_not_a_register_row": "outside the row scope of D171; listed here so an execution agenda does not lose it",
    }


def _subset_for_action(
    action: str,
    matrix: dict[str, Any],
    rows: dict[str, dict[str, Any]],
    packages: list[dict[str, Any]],
    open_decision_gates: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    reasons = matrix["actions"][action]["reasons"]
    reason_ids = {r["gate"] for r in reasons}
    rowset = {rid for rid, row in rows.items() if any(g in reason_ids for g in _row_gate_ids(row))}
    unrowed = {
        gid
        for gid in reason_ids
        if gid in open_decision_gates
        and not any(gid in _row_gate_ids(row) for row in rows.values())
    }
    expansions = []
    if reason_ids & REVIEW_TRIGGER_GATES:
        package = next(p for p in packages if p["id"] == "professional-review-before-kit")
        before = set(rowset)
        rowset |= set(package["register_rows"])
        unrowed |= set(package["unrowed_decision_gates"])
        expansions.append(
            {
                "package": package["id"],
                "trigger_gates_present": sorted(reason_ids & REVIEW_TRIGGER_GATES),
                "rows_added": sorted(set(package["register_rows"]) - before),
                "unrowed_gates_added": sorted(set(package["unrowed_decision_gates"])),
                "basis": package["basis"],
            }
        )
    if reason_ids & GB_TRIGGER_GATES:
        package = next(p for p in packages if p["id"] == "gb-probe-authorization")
        before = set(rowset)
        rowset |= set(package["register_rows"])
        expansions.append(
            {
                "package": package["id"],
                "trigger_gates_present": sorted(reason_ids & GB_TRIGGER_GATES),
                "rows_added": sorted(set(package["register_rows"]) - before),
                "unrowed_gates_added": [],
                "basis": package["basis"],
            }
        )
    expanded = _expand_row_subset(rowset, rows)
    non_decision_reasons = [
        {
            "gate": r["gate"],
            "owner": r["owner"],
            "kind": r["kind"],
            "class": r["class"],
            "via": r.get("via"),
            "workable_now": r["workable_now"],
            "waits_on": r["waits_on"],
            "next_step": r["next_step"],
        }
        for r in reasons
        if not (
            r["gate"] in open_decision_gates
            or any(r["gate"] in _row_gate_ids(row) for row in rows.values())
        )
    ]
    return {
        "source": f"{MATRIX_REL} /actions/{action}",
        "action_refused_today": matrix["actions"][action]["refused"],
        "register_rows": sorted(expanded),
        "unrowed_decision_gates": sorted(unrowed),
        "register_rows_not_in_subset": sorted(set(rows) - expanded),
        "expansions": expansions,
        "non_decision_work_still_outside_the_subset": non_decision_reasons,
        "minimum_rule": "the owner/operator decision gates counted as reasons by the closure matrix, expanded to every register row watching the same gate, every row that comes first, and the production-path or decision-record rows those artifacts say come first",
    }


def _paper_subset(
    tag_subset: dict[str, Any],
    rows: dict[str, dict[str, Any]],
    gates: dict[str, dict[str, Any]],
    open_decision_gates: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], list[str]]:
    problems = []
    target = "issue-30-paper-sections"
    ancestors = _ancestors(gates, target) | {target}
    if "action:tag" not in ancestors:
        problems.append("issue-30-paper-sections no longer depends on action:tag")
    direct_decision_gates = {gid for gid in ancestors if gid in open_decision_gates}
    direct_rows = {
        rid
        for rid, row in rows.items()
        if any(g in direct_decision_gates for g in _row_gate_ids(row))
    }
    rowset = _expand_row_subset(set(tag_subset["register_rows"]) | direct_rows, rows)
    unrowed = set(tag_subset["unrowed_decision_gates"]) | {
        gid
        for gid in direct_decision_gates
        if not any(gid in _row_gate_ids(row) for row in rows.values())
    }
    return {
        "source": f"{MATRIX_REL} dependency closure of {target}, with the tag subset because action:tag is in that closure",
        "target_gate": target,
        "action_tag_in_dependency_closure": "action:tag" in ancestors,
        "register_rows": sorted(rowset),
        "unrowed_decision_gates": sorted(unrowed),
        "register_rows_not_in_subset": sorted(set(rows) - rowset),
        "decision_gates_from_the_paper_dependency_closure": sorted(direct_decision_gates),
        "minimum_rule": "the tag subset required by the dependency chain, plus open owner/operator decision gates in the dependency closure of the paper-sections gate",
        "non_decision_work_still_outside_the_subset": [
            {
                "gate": gid,
                "owner": gates[gid]["owner"],
                "kind": gates[gid]["kind"],
                "state": gates[gid]["state"],
                "open_dependencies": list(gates[gid]["open_dependencies"]),
                "evidence_missing": list(gates[gid]["evidence_missing"]),
                "next_step": gates[gid]["next_step"],
            }
            for gid in sorted(ancestors)
            if gid in gates and gates[gid]["state"] == "open" and gid not in open_decision_gates
        ],
    }, problems


def _subset_problems(
    subsets: dict[str, Any],
    matrix: dict[str, Any],
    rows: dict[str, dict[str, Any]],
    open_decision_gates: dict[str, dict[str, Any]],
) -> list[str]:
    problems = []
    for name, subset in subsets.items():
        rowset = set(subset["register_rows"])
        unknown = sorted(rowset - set(rows))
        problems += [f"{name}: subset names unknown row {r}" for r in unknown]
        for rid in rowset & set(rows):
            for dep in rows[rid].get("comes_after", []):
                if dep["row"] in rows and dep["row"] not in rowset:
                    problems.append(
                        f"{name}: {rid} is in the subset and {dep['row']} comes first but is not"
                    )
        gates_of_subset = {g for rid in rowset if rid in rows for g in _row_gate_ids(rows[rid])}
        for rid, row in rows.items():
            shared = set(_row_gate_ids(row)) & gates_of_subset
            if shared and rid not in rowset:
                problems.append(f"{name}: {rid} watches a gate in the subset but is outside it")
        if name in ACTIONS:
            reason_ids = {r["gate"] for r in matrix["actions"][name]["reasons"]}
            for gid in sorted(reason_ids & set(open_decision_gates)):
                rowed = [rid for rid, row in rows.items() if gid in _row_gate_ids(row)]
                if rowed:
                    missing = sorted(set(rowed) - rowset)
                    if missing:
                        problems.append(
                            f"{name}: decision gate {gid} is a reason and rows {missing} are outside the subset"
                        )
                elif gid not in subset["unrowed_decision_gates"]:
                    problems.append(
                        f"{name}: unrowed decision gate {gid} is a reason and outside the subset"
                    )
    return problems


def evaluate(root: Path = ROOT) -> tuple[dict[str, Any], dict[str, str], list[str]]:
    od = load_operator_module()
    register = _json(root / REGISTER_OUT_REL)
    operator_files: dict[str, str] = {}
    matrix = _json(root / MATRIX_REL)
    gates = _gate_index(matrix)
    rows = {r["id"]: r for r in register["rows"]}
    open_decision_gates = _open_decision_gates(gates)
    rowed_open_decision_gates = {
        gid
        for gid in open_decision_gates
        if any(gid in _row_gate_ids(row) for row in rows.values())
    }
    unrowed_open = sorted(set(open_decision_gates) - rowed_open_decision_gates)
    review_path = _json(root / REVIEW_PATH_REL)
    gb_record = _json(root / GB_RECORD_REL)
    strict_signoff = _json(root / STRICT_SIGNOFF_REL)
    strict_evidence = _json(root / STRICT_EVIDENCE_REL)
    legal_plan = _json(root / LEGAL_PLAN_REL)
    merge_barrier = _json(root / MERGE_BARRIER_REL)
    packages, problems = _packages(
        rows,
        gates,
        review_path,
        gb_record,
        strict_signoff,
        strict_evidence,
        legal_plan,
        merge_barrier,
    )
    actions_by_gate = _actions_by_gate(matrix)
    package_membership: dict[str, list[str]] = {}
    for package in packages:
        for rid in package["register_rows"] + package.get("adjacent_ungated_register_rows", []):
            package_membership.setdefault(rid, []).append(package["id"])
    items = [
        _row_item(row, gates, actions_by_gate, package_membership, register["ways_of_recording"])
        for row in register["rows"]
    ]
    unrowed_items = [_unrowed_gate_item(gates[gid], actions_by_gate) for gid in unrowed_open]
    subsets = {
        action: _subset_for_action(action, matrix, rows, packages, open_decision_gates)
        for action in ACTIONS
    }
    paper, paper_problems = _paper_subset(subsets["tag"], rows, gates, open_decision_gates)
    problems += paper_problems
    subsets["paper"] = paper
    problems += _subset_problems(subsets, matrix, rows, open_decision_gates)

    problems += register["refusals"]
    for item in items:
        if not item["exact_evidence_needed"]:
            problems.append(f"{item['id']}: no exact evidence is named")
        if not item["consequences_of_no_decision"]["machine_visible"]:
            problems.append(f"{item['id']}: no machine-visible consequence is named")
    for item in unrowed_items:
        if not item["exact_evidence_needed"]:
            problems.append(f"{item['id']}: no exact evidence is named")

    prose = register["prose"]
    payload = {
        "what": "Execution agenda consolidating the undecided owner/operator register rows with open owner/operator closure decision gates, their dependencies, mechanically minimum decision subsets, exact evidence needed and consequences of no decision. Written by scripts/operator_decision_agenda.py; it decides nothing.",
        "decision": f"DECISIONS.md {ENTRY}",
        "calls_no_model": True,
        "builds_no_test_frozen_item": True,
        "fetches_nothing": True,
        "decides": [],
        "recommends": [],
        "authorizes": [],
        "signs": [],
        "inputs": {
            "operator_register": REGISTER_OUT_REL,
            "register_spec": "data/operator/decision_register.json",
            "closure_matrix": MATRIX_REL,
            "review_production_path": REVIEW_PATH_REL,
            "gb_record": GB_RECORD_REL,
            "strict_signoff": STRICT_SIGNOFF_REL,
            "strict_evidence": STRICT_EVIDENCE_REL,
            "legal_acquisition_plan": LEGAL_PLAN_REL,
            "merge_validation_structural_barrier": MERGE_BARRIER_REL,
        },
        "counts": {
            "register_rows": register["n_rows"],
            "register_rows_undecided": register["n_undecided"],
            "register_rows_decided": register["n_decided"],
            "register_rows_by_owner": {
                owner: sum(r["owner"] == owner for r in register["rows"]) for owner in ROLES
            },
            "register_rows_needing_input": sum(
                bool(r.get("needs_input_from")) for r in register["rows"]
            ),
            "open_owner_operator_decision_gates": len(open_decision_gates),
            "open_decision_gates_with_register_rows": len(rowed_open_decision_gates),
            "open_decision_gates_without_register_rows": len(unrowed_open),
            "packages": len(packages),
        },
        "packages": packages,
        "decision_items": items,
        "unrowed_decision_gate_items": unrowed_items,
        "minimum_sufficient_decision_subsets": subsets,
        "prose_detection": {
            "implemented_in": "scripts/operator_decisions.py",
            "roles_read": list(ROLES),
            "patterns": list(od.PROSE_PATTERNS),
            "open_words": prose["words_that_exempt_a_sentence"],
            "sentences_flagged_on_this_tree": prose["sentences_flagged"],
            "sentences_flagged_and_not_listed": prose["sentences_flagged_and_not_listed"],
            "waivers": prose["listed"],
            "machine_controls": "tests/test_operator_decisions.py::test_prose_reader and the scripted prose controls of the register manifest",
        },
        "refusals": problems,
        "refused": bool(problems),
        "limits": LIMITS,
    }
    return payload, operator_files, problems


def render_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _ids(ids: list[str], prefix: str = "`") -> str:
    if not ids:
        return "none"
    return ", ".join(f"`{_cell(i)}`" for i in ids)


def _evidence_summary(item: dict[str, Any]) -> str:
    parts = []
    for ev in item["exact_evidence_needed"]:
        if ev["kind"] == "closure_gate_evidence_missing":
            parts.append(f"{ev['gate']}: " + "; ".join(ev["exact"]))
        elif ev["kind"] == "prerequisite_gate_evidence_missing":
            parts.append(f"first {ev['gate']}: " + "; ".join(ev["exact"]))
        elif ev["kind"] == "states_that_say_open":
            states = []
            for state in ev["exact"]:
                if "pointer" in state:
                    states.append(f"{state.get('artifact')}{state.get('pointer')}")
                else:
                    states.append(state.get("path", "a quoted state"))
            parts.append("open states " + ", ".join(f"`{_cell(s)}`" for s in states))
        elif ev["kind"] == "recording_rule":
            parts.append(f"record by `{_cell(ev['exact'])}`")
        elif ev["kind"] == "packet":
            parts.append(f"packet `{_cell(ev['exact'])}`")
        elif ev["kind"] == "outside_input":
            parts.append("input from " + ", ".join(ev["exact"]))
    return "<br>".join(parts)


def _consequence_summary(item: dict[str, Any]) -> str:
    bits = []
    for c in item["consequences_of_no_decision"]["machine_visible"]:
        if c["kind"] == "closure_gate_stays_open":
            actions = sorted({x["action"] for x in c["milestone_reasons"]})
            bits.append(
                f"`{c['gate']}` stays open"
                + ("; milestone evidence: " + ", ".join(actions) if actions else "")
                + ("; blocks " + ", ".join(f"`{b}`" for b in c["blocks"]) if c["blocks"] else "")
            )
        else:
            bits.append(str(c.get("exact", c["kind"])))
    return "<br>".join(bits)


def render_block(m: dict[str, Any]) -> str:
    c = m["counts"]
    out = [
        f"**{c['register_rows']} register rows: {c['register_rows_undecided']} undecided, {c['register_rows_decided']} decided. "
        f"{c['open_decision_gates_without_register_rows']} further open owner/operator closure decision gates have no register row.** "
        + (
            "Nothing is refused on this tree."
            if not m["refused"]
            else f"REFUSED on {len(m['refusals'])} points."
        ),
        "",
        "The machine-readable exact evidence is `data/manifests/operator_decision_agenda.json`; this block renders it. No subset below is a recommendation.",
        "",
    ]
    out += [f"- REFUSED: {_cell(r)}" for r in m["refusals"]]
    out += [
        "## Execution packages",
        "",
        "| Package | Register rows | Further gates | Exact evidence before execution | Consequence of no decision |",
        "|---|---|---|---|---|",
    ]
    for p in m["packages"]:
        evidence_bits = list(p["exact_evidence_needed"])
        if p.get("unwalked_pairs"):
            evidence_bits.append(
                "unwalked pairs still needing a walked scenario or a new rehearsal: "
                + ", ".join(p["unwalked_pairs"])
            )
        evidence = "<br>".join(f"- {_cell(x)}" for x in evidence_bits)
        consequence = "<br>".join(f"- {_cell(x)}" for x in p["consequence_of_no_decision"])
        out.append(
            f"| `{p['id']}` — {_cell(p['title'])} | {_ids(p['register_rows'])} | {_ids(p.get('unrowed_decision_gates', []))} | {evidence} | {consequence} |"
        )
    out += [
        "",
        "## Minimum sufficient decision subsets",
        "",
        "Each subset is mechanically minimum under the rule quoted in the manifest. It is a decision subset only: the non-decision work in the same action reason list remains outside it.",
        "",
        "| Milestone | Register rows in subset | Rows outside subset | Unrowed decision gates in subset | Non-decision reasons still outside |",
        "|---|---|---|---|---|",
    ]
    for name, subset in m["minimum_sufficient_decision_subsets"].items():
        out.append(
            f"| `{name}` | {len(subset['register_rows'])}: {_ids(subset['register_rows'])} | {_ids(subset['register_rows_not_in_subset'])} | {_ids(subset['unrowed_decision_gates'])} | {len(subset.get('non_decision_work_still_outside_the_subset', []))} |"
        )
    out += [
        "",
        "### Package expansions applied",
        "",
    ]
    any_expansion = False
    for name, subset in m["minimum_sufficient_decision_subsets"].items():
        for ex in subset.get("expansions", []):
            any_expansion = True
            out.append(
                f"- `{name}`: `{ex['package']}` was expanded because {_ids(ex['trigger_gates_present'])} appeared; rows added: {_ids(ex['rows_added'])}."
            )
    if not any_expansion:
        out.append("- none")
    out += [
        "",
        "## Register rows in execution order",
        "",
        "| Row | Whose | Layer | Comes first | Exact evidence needed | If no decision is made |",
        "|---|---|---|---|---|---|",
    ]
    for item in sorted(
        m["decision_items"], key=lambda x: (x.get("layer") is None, x.get("layer") or 0, x["id"])
    ):
        first = []
        first += [d["row"] for d in item["comes_after_register_rows"]]
        first += [g["gate"] for g in item["prerequisite_gates"]]
        who = item["owner"] + (
            ", input: " + ", ".join(item["needs_input_from"]) if item["needs_input_from"] else ""
        )
        out.append(
            f"| `{item['id']}`<br>{_cell(item['question'])} | {_cell(who)} | {item['layer']} | {_ids(sorted(set(first)))} | {_evidence_summary(item)} | {_consequence_summary(item)} |"
        )
    out += [
        "",
        "## Open owner/operator decision gates with no register row",
        "",
        "These are not new rows and are not silently added to the D171 register. They are visible here because the closure matrix already counts them as owner/operator decisions.",
        "",
        "| Gate | Stage | Exact evidence missing | Next step | If no decision is made |",
        "|---|---|---|---|---|",
    ]
    for item in m["unrowed_decision_gate_items"]:
        consequence = _consequence_summary(item)
        out.append(
            f"| `{item['gate']}`<br>{_cell(item['question'])} | `{item['binding_stage']}` | {'<br>'.join('- ' + _cell(x) for x in item['exact_evidence_needed'])} | {_cell(item['next_step'])} | {consequence} |"
        )
    p = m["prose_detection"]
    out += [
        "",
        "## Machine-checked prose detection",
        "",
        f"The detector of `scripts/operator_decisions.py` reads these roles: {', '.join(f'`{r}`' for r in p['roles_read'])}. "
        f"On this tree it flags {p['sentences_flagged_on_this_tree']} sentences; {p['sentences_flagged_and_not_listed']} of them are not on the waiver list. "
        "Its positive and negative controls are in the register manifest and `tests/test_operator_decisions.py`.",
        "",
        "## Limits",
        "",
    ]
    out += [f"{n}. {_cell(x)}" for n, x in enumerate(m["limits"], 1)]
    return "\n".join(out) + "\n"


def outputs(root: Path = ROOT) -> tuple[dict[str, str], dict[str, Any]]:
    payload, _, _ = evaluate(root)
    doc_path = root / DOC_REL
    doc = doc_path.read_text(encoding="utf-8") if doc_path.is_file() else ""
    if BEGIN not in doc or END not in doc:
        raise AgendaError(f"{DOC_REL} has no generated block")
    head, rest = doc.split(BEGIN, 1)
    return {
        OUT_REL: render_json(payload),
        DOC_REL: head + BEGIN + "\n" + render_block(payload) + END + rest.split(END, 1)[1],
    }, payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").add_argument("--write", action="store_true")
    sub.add_parser("status")
    args = parser.parse_args(argv)
    try:
        files, payload = outputs()
    except (AgendaError, KeyError, IndexError, TypeError, ValueError) as exc:
        print(f"operator-decision-agenda: {exc!r}", file=sys.stderr)
        return 1
    if args.cmd == "status":
        c = payload["counts"]
        print(
            f"operator-decision-agenda: {c['register_rows']} register rows, {c['register_rows_undecided']} undecided, {c['open_decision_gates_without_register_rows']} unrowed open decision gates"
        )
        for name, subset in payload["minimum_sufficient_decision_subsets"].items():
            print(
                f"operator-decision-agenda: {name}: {len(subset['register_rows'])} register rows and {len(subset['unrowed_decision_gates'])} unrowed gates in the decision subset"
            )
        for line in payload["refusals"]:
            print(f"operator-decision-agenda: REFUSED: {line}")
        return 2 if payload["refused"] else 0
    stale = (
        [rel for rel, text in files.items() if (ROOT / rel).read_text(encoding="utf-8") != text]
        if all((ROOT / rel).exists() for rel in files)
        else list(files)
    )
    if args.write:
        for rel in stale:
            (ROOT / rel).write_text(files[rel], encoding="utf-8")
        stale = []
    for rel in stale:
        print(
            f"operator-decision-agenda: {rel} is stale; run make operator-decision-agenda",
            file=sys.stderr,
        )
    for line in payload["refusals"]:
        print(f"operator-decision-agenda: REFUSED: {line}", file=sys.stderr)
    c = payload["counts"]
    print(
        f"operator-decision-agenda: {c['register_rows']} rows, {c['register_rows_undecided']} undecided, {c['open_decision_gates_without_register_rows']} unrowed decision gates, {len(payload['refusals'])} refusals"
    )
    return 1 if stale or payload["refused"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
