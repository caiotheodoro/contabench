"""Endgame consolidation of the open operator/professional evidence packets.

This artifact joins the already committed execution matrix, completion matrix, operator
decision agenda, closure matrix and consolidated runbook into one machine-checkable endgame
reader.  It makes the absence states and the consequence of leaving them open explicit:
professional review is absent, strict parsing is unsigned, the unwalked-pair matrix is
blocked, both legal ledgers are empty, H4 is unsigned and unattested, every operator
register row is undecided, and the before-tag closure gates remain open.

    build [--write]   compare (or rewrite) data/manifests/operator_evidence_endgame.json
                      and the generated block of docs/OPERATOR_EVIDENCE_ENDGAME.md
    status            print the endgame blockers; exit 2 while any blocker remains open

The script reads committed files only.  It executes no packet, contacts no professional,
fetches no source, selects no pair, enrolls no key, signs nothing, calls no model, builds no
`test_frozen` item and decides nothing.  It is a machine-verifiable index of evidence
packets and decision consequences, never the evidence or a decision itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT_REL = "data/manifests/operator_evidence_endgame.json"
DOC_REL = "docs/OPERATOR_EVIDENCE_ENDGAME.md"
BEGIN = "<!-- BEGIN GENERATED: operator-evidence-endgame -->"
END = "<!-- END GENERATED: operator-evidence-endgame -->"
DECISION = "DECISIONS.md D276"
SCHEMA = "contabench.operator_evidence_endgame.v1"

INPUTS = {
    "operator_evidence_execution_matrix": "data/manifests/operator_evidence_execution_matrix.json",
    "evidence_completion_matrix": "data/manifests/evidence_completion_matrix.json",
    "operator_decision_register": "data/manifests/operator_decision_register.json",
    "operator_decision_agenda": "data/manifests/operator_decision_agenda.json",
    "closure_matrix": "data/manifests/closure_matrix.json",
    "operator_execution_runbook": "data/manifests/operator_execution_runbook.json",
    "review_production_path": "data/manifests/review_production_path.json",
    "review_operator_packet": "data/manifests/review_operator_packet.json",
    "review_blind_minimum": "data/manifests/review_blind_minimum.json",
    "legal_acquisition_plan": "data/legal_archive/acquisition_plan.json",
    "legal_acquisition_ledger": "data/legal_archive/acquisition_ledger.json",
    "legal_answer_intake": "data/manifests/reviewer_answer_intake.json",
    "legal_answer_ledger": "data/legal_archive/answer_ledger.json",
    "strict_signoff": "data/manifests/strict_json_signoff.json",
    "strict_pair_readiness": "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
    "strict_decision_evidence": "data/manifests/strict_json_decision_evidence.json",
    "strict_policy_consequences": "data/manifests/strict_json_policy_consequences.json",
    "h4_signoff": "data/manifests/h4_signoff.json",
    "h4_operator_key": "data/manifests/h4_operator_key.json",
    "h4_signoff_packet": "data/manifests/h4_signoff_packet.json",
    "h4_signoff_rehearsal": "data/manifests/h4_signoff_rehearsal.json",
}

TRACK_TITLES = {
    "professional_review_minimum_blind": "Professional review and minimum blind",
    "legal_l234_sources_and_answers": "Legal L2/L3/L4 sources and answers",
    "strict_parsing_unwalked_pairs_and_signoff": "Strict parsing unwalked pairs and signoff",
    "loss_profile_choices": "Loss-profile operator choices",
    "h4_reading_signoff": "H4 reading, key and attestation",
}

TRACK_INPUTS = {
    "professional_review_minimum_blind": [
        "review_production_path",
        "review_operator_packet",
        "review_blind_minimum",
    ],
    "legal_l234_sources_and_answers": [
        "legal_acquisition_plan",
        "legal_acquisition_ledger",
        "legal_answer_intake",
        "legal_answer_ledger",
    ],
    "strict_parsing_unwalked_pairs_and_signoff": [
        "strict_signoff",
        "strict_pair_readiness",
        "strict_decision_evidence",
        "strict_policy_consequences",
    ],
    "loss_profile_choices": [],
    "h4_reading_signoff": [
        "h4_signoff",
        "h4_operator_key",
        "h4_signoff_packet",
        "h4_signoff_rehearsal",
    ],
}


class EndgameError(Exception):
    pass


def _json(root: Path, rel: str) -> Any:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _md_cell(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        text = "<br>".join(str(x) for x in value)
    elif isinstance(value, dict):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    else:
        text = str(value)
    return text.replace("|", "\\|").replace("\n", "<br>")


def _input_bindings(root: Path) -> dict[str, dict[str, Any]]:
    rows = {}
    for key, rel in INPUTS.items():
        path = root / rel
        if not path.exists():
            raise EndgameError(f"missing input {rel}")
        rows[key] = {
            "path": rel,
            "sha256": _sha(path),
            "bytes": path.stat().st_size,
        }
    return rows


def _load_inputs(root: Path) -> dict[str, Any]:
    return {key: _json(root, rel) for key, rel in INPUTS.items()}


def _tracks_by_id(matrix: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in matrix["tracks"]}


def _domains_by_id(matrix: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in matrix["domains"]}


def _compressed_ask(row: dict[str, Any]) -> dict[str, Any]:
    out = {
        "id": row["id"],
        "actor": row["actor"],
        "kind": row["kind"],
        "state": row["state"],
        "exact_ask": row["exact_ask"],
        "acceptance_criteria": row["acceptance_criteria"],
        "evidence_now": row["evidence_now"],
        "authoritative_packet": row["authoritative_packet"],
        "forbidden_substitutes": row["forbidden_substitutes"],
        "rehearsal_gap": row["rehearsal_gap"],
    }
    for key in ("target", "question_id"):
        if key in row:
            out[key] = row[key]
    return out


def _track_packet(
    track: dict[str, Any],
    domain: dict[str, Any] | None,
    input_bindings: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    asks = [_compressed_ask(row) for row in track["asks"]]
    kinds = Counter(row["kind"] for row in asks)
    states = Counter(row["state"] for row in asks)
    packet = {
        "id": track["id"],
        "title": TRACK_TITLES[track["id"]],
        "complete": bool(track.get("complete", False)),
        "production_evidence_exists": bool(domain.get("production_evidence_exists", False))
        if domain
        else False,
        "input_artifacts": [
            {"key": key, **input_bindings[key]} for key in TRACK_INPUTS[track["id"]]
        ],
        "execution_matrix_selector": f"tracks[id={track['id']}]",
        "counts": {
            "asks": len(asks),
            "by_kind": dict(sorted(kinds.items())),
            "by_state": dict(sorted(states.items())),
            "operator_decisions": sum(row["kind"] == "operator_decision" for row in asks),
            "outside_or_evidence_asks": sum(row["kind"] != "operator_decision" for row in asks),
            "missing_predicates": len(track.get("missing_evidence_matrix", [])),
        },
        "missing_evidence_matrix": track.get("missing_evidence_matrix", []),
        "asks": asks,
        "consequence_pricing_index": track.get("consequence_pricing_index", []),
        "rehearsal_gaps": track.get("rehearsal_gaps", []),
        "not_permission": True,
        "not_production_evidence": True,
    }
    if domain:
        packet["completion_domain_selector"] = f"domains[id={track['id']}]"
        packet["completion_predicates"] = domain["completion_predicates"]
        packet["state_now"] = domain["state_now"]
    else:
        packet["completion_domain_selector"] = None
        packet["completion_predicates"] = {}
        packet["state_now"] = {
            "note": "loss-profile choices are indexed by the execution matrix and operator register but are not one of the four completion-matrix domains"
        }
    return packet


def _decision_rows(agenda: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for row in agenda["decision_items"]:
        consequences = row["consequences_of_no_decision"]
        rows.append(
            {
                "id": row["id"],
                "owner": row["owner"],
                "question": row["question"],
                "state": "undecided" if row["decision"] is None else "decided",
                "decision": row["decision"],
                "decided_by": row["decided_by"],
                "issue": row["issue"],
                "entries": row["entries"],
                "needs_input_from": row["needs_input_from"],
                "options": row["options"],
                "closure_gates": row["closure_gates"],
                "packages": row["packages"],
                "workable_now": row["workable_now"],
                "exact_evidence_needed": row["exact_evidence_needed"],
                "machine_visible_consequences": consequences["machine_visible"],
                "artifact_consequences": consequences["artifact_consequences"],
            }
        )
    return rows


def _before_tag_rows(
    closure: dict[str, Any], runbook: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[str]]:
    agenda_rows = {
        row.get("closure_gate"): row
        for row in runbook["closure_operator_agenda"]["rows"]
        if row.get("closure_gate")
    }
    rows = []
    problems = []
    for gate in closure["gates"]:
        if gate["state"] != "open" or not gate.get("needed_before_tag"):
            continue
        joined = agenda_rows.get(gate["id"])
        if joined is None:
            problems.append(f"closure gate {gate['id']} has no unified runbook row")
            continue
        rows.append(
            {
                "id": gate["id"],
                "issue": gate["issue"],
                "kind": gate["kind"],
                "owner": gate["owner"],
                "title": gate["title"],
                "binding_stage": gate["binding_stage"],
                "observed": gate["observed"],
                "next_step": gate["next_step"],
                "open_dependencies": gate["open_dependencies"],
                "blocks": gate["blocks"],
                "evidence_missing": gate["evidence_missing"],
                "packet": gate["packet"],
                "unified_row": {
                    "id": joined["id"],
                    "sequence": joined["sequence"],
                    "layer": joined["layer"],
                    "kind": joined["kind"],
                    "register_rows": joined["register_rows"],
                    "tag_decision_subset": joined["tag_decision_subset"],
                    "evidence_required_summary": joined["evidence_required_summary"],
                    "consequence_of_deferral_summary": joined["consequence_of_deferral_summary"],
                    "machine_checks": joined["machine_checks"],
                },
            }
        )
    return rows, problems


def _current_states(data: dict[str, Any]) -> dict[str, Any]:
    completion_domains = _domains_by_id(data["evidence_completion_matrix"])
    review = completion_domains["professional_review_minimum_blind"]["state_now"]
    legal = completion_domains["legal_l234_sources_and_answers"]["state_now"]
    strict = completion_domains["strict_parsing_unwalked_pairs_and_signoff"]["state_now"]
    h4 = completion_domains["h4_reading_signoff"]["state_now"]
    register = data["operator_decision_register"]
    closure = data["closure_matrix"]
    runbook_counts = data["operator_execution_runbook"]["closure_operator_agenda"]["counts"]
    return {
        "professional_review_absent": {
            "value": review["production_stage"] == "designed_not_run"
            and review["production_verdict"] == "refused"
            and not review["responses_present"],
            "production_stage": review["production_stage"],
            "production_verdict": review["production_verdict"],
            "responses_present": review["responses_present"],
            "operator_review_questions_open": review["operator_review_questions_open"],
        },
        "strict_parsing_unsigned": {
            "value": data["strict_signoff"]["status"] == "unsigned"
            and data["strict_signoff"]["decision"] is None
            and strict["signoff_status"] == data["strict_signoff"]["status"]
            and strict["signoff_decision"] == data["strict_signoff"]["decision"],
            "status": data["strict_signoff"]["status"],
            "decision": data["strict_signoff"]["decision"],
        },
        "unwalked_pair_execution_blocked": {
            "value": data["strict_pair_readiness"]["readiness_state"] == "blocked"
            and data["strict_pair_readiness"]["ready_to_execute"] is False
            and strict["readiness_state"] == data["strict_pair_readiness"]["readiness_state"]
            and strict["ready_to_execute"] is data["strict_pair_readiness"]["ready_to_execute"]
            and strict["blockers"]
            == [row["blocker"] for row in data["strict_pair_readiness"]["blockers"]],
            "readiness_state": data["strict_pair_readiness"]["readiness_state"],
            "ready_to_execute": data["strict_pair_readiness"]["ready_to_execute"],
            "blockers": [row["blocker"] for row in data["strict_pair_readiness"]["blockers"]],
            "pairs": len(data["strict_pair_readiness"]["pair_selection_matrix"]),
        },
        "h4_unsigned_unattested": {
            "value": data["h4_signoff"]["status"] == "unsigned"
            and data["h4_signoff"]["attestation"] is None
            and data["h4_operator_key"]["status"] == "not_enrolled",
            "signoff_status": data["h4_signoff"]["status"],
            "attestation_present": data["h4_signoff"]["attestation"] is not None,
            "operator_key_status": data["h4_operator_key"]["status"],
            "packet_every_row_is_mock": h4["packet_every_row_is_mock"],
        },
        "legal_ledgers_empty": {
            "value": len(data["legal_acquisition_ledger"]["records"]) == 0
            and len(data["legal_answer_ledger"]["records"]) == 0
            and legal["acquisition_records"] == 0
            and legal["answer_records"] == 0
            and legal["answer_intake_says_no_answer"] is True,
            "acquisition_records": len(data["legal_acquisition_ledger"]["records"]),
            "answer_records": len(data["legal_answer_ledger"]["records"]),
            "acquisition_order_targets": len(data["legal_acquisition_plan"]["acquisition_order"]),
            "professional_questions": data["legal_answer_intake"]["index"]["n_questions"],
        },
        "operator_rows_undecided": {
            "value": register["n_rows"] == register["n_undecided"] and register["n_decided"] == 0,
            "rows": register["n_rows"],
            "undecided": register["n_undecided"],
            "decided": register["n_decided"],
        },
        "before_tag_gates_open": {
            "value": closure["n_open_needed_before_tag"] > 0,
            "open_needed_before_tag": closure["n_open_needed_before_tag"],
            "runbook_open_needed_before_tag": runbook_counts[
                "open_closure_gates_needed_before_tag"
            ],
            "open_closure_gates": runbook_counts["open_closure_gates"],
        },
    }


def _problems(data: dict[str, Any], built_parts: dict[str, Any]) -> list[str]:
    problems = list(built_parts["join_problems"])
    matrix = data["operator_evidence_execution_matrix"]
    register = data["operator_decision_register"]
    agenda = data["operator_decision_agenda"]
    closure = data["closure_matrix"]
    runbook = data["operator_execution_runbook"]
    counts = runbook["closure_operator_agenda"]["counts"]
    if matrix["production_evidence"] is not False:
        problems.append("execution matrix no longer denies production evidence")
    if matrix["decides_nothing"] is not True or matrix["authorizes_nothing"] is not True:
        problems.append("execution matrix no longer denies decision and authorization")
    if matrix["overall"]["n_asks"] != sum(row["counts"]["asks"] for row in built_parts["packets"]):
        problems.append("execution matrix ask total does not equal the packet rows")
    if register["n_rows"] != len(built_parts["decision_rows"]):
        problems.append("operator register row count does not equal agenda decision rows")
    if register["n_undecided"] != sum(
        row["state"] == "undecided" for row in built_parts["decision_rows"]
    ):
        problems.append("operator register undecided count does not equal agenda rows")
    if closure["n_open_needed_before_tag"] != len(built_parts["before_tag_rows"]):
        problems.append("closure before-tag count does not equal the joined gate rows")
    if counts["open_closure_gates_needed_before_tag"] != closure["n_open_needed_before_tag"]:
        problems.append("runbook and closure matrix disagree on open before-tag gates")
    if counts["undecided_register_rows"] != register["n_undecided"]:
        problems.append("runbook and operator register disagree on undecided rows")
    for fact in built_parts["current_states"].values():
        if fact["value"] is not True:
            problems.append("a lane absence/open fact is no longer true")
    if agenda["counts"]["register_rows"] != register["n_rows"]:
        problems.append("operator agenda and register disagree on row count")
    return problems


def build(root: Path = ROOT) -> dict[str, Any]:
    input_bindings = _input_bindings(root)
    data = _load_inputs(root)
    tracks = _tracks_by_id(data["operator_evidence_execution_matrix"])
    domains = _domains_by_id(data["evidence_completion_matrix"])
    packets = []
    for track_id in data["operator_evidence_execution_matrix"]["overall"]["track_ids"]:
        packets.append(_track_packet(tracks[track_id], domains.get(track_id), input_bindings))
    decision_rows = _decision_rows(data["operator_decision_agenda"])
    before_tag_rows, join_problems = _before_tag_rows(
        data["closure_matrix"], data["operator_execution_runbook"]
    )
    current_states = _current_states(data)
    parts = {
        "packets": packets,
        "decision_rows": decision_rows,
        "before_tag_rows": before_tag_rows,
        "join_problems": join_problems,
        "current_states": current_states,
    }
    problems = _problems(data, parts)
    runbook_counts = data["operator_execution_runbook"]["closure_operator_agenda"]["counts"]
    register_counts = data["operator_decision_register"]
    matrix_counts = data["operator_evidence_execution_matrix"]["overall"]
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "generated_by": "scripts/operator_evidence_endgame.py",
        "what_this_is": (
            "a machine-verifiable endgame reader that binds the committed professional-review, "
            "legal, strict-parsing, loss-profile and H4 evidence packets to the current absence "
            f"states, the {register_counts['n_undecided']} undecided operator rows and the open "
            "before-tag closure consequences"
        ),
        "inputs": input_bindings,
        "production_evidence": False,
        "decides_nothing": True,
        "authorizes_nothing": True,
        "executes_no_packet": True,
        "no_model_call": True,
        "no_test_frozen_item": True,
        "no_professional_contacted": True,
        "no_legal_source_fetched": True,
        "no_key_enrolled": True,
        "nothing_signed": True,
        "current_states": current_states,
        "overall": {
            "complete": False,
            "endgame_ready": False,
            "open_state_reader": True,
            "track_ids": list(TRACK_TITLES),
            "counts": {
                "execution_matrix_asks": matrix_counts["n_asks"],
                "operator_register_rows": register_counts["n_rows"],
                "operator_register_rows_undecided": register_counts["n_undecided"],
                "operator_register_rows_decided": register_counts["n_decided"],
                "open_closure_gates": runbook_counts["open_closure_gates"],
                "open_closure_gates_needed_before_tag": runbook_counts[
                    "open_closure_gates_needed_before_tag"
                ],
                "unified_rows_needed_before_tag_or_in_tag_decision_subset": runbook_counts[
                    "unified_rows_needed_before_tag_or_in_tag_decision_subset"
                ],
                "evidence_packets": len(packets),
                "before_tag_rows_joined": len(before_tag_rows),
            },
        },
        "evidence_packets": packets,
        "operator_decision_consequences": decision_rows,
        "before_tag_gate_consequences": before_tag_rows,
        "failure_closed_reading": {
            "absence_is_not_negative_evidence": True,
            "zero_ledger_records_mean_no_committed_acquisition_or_answer": True,
            "unsigned_records_do_not_imply_rejection": True,
            "blocked_readiness_is_not_a_pair_failure": True,
            "mock_or_scripted_rows_are_not_model_or_professional_evidence": True,
            "open_gates_are_not_waived_by_being_indexed": True,
        },
        "problems": problems,
        "limits": [
            "the artifact binds and joins committed evidence surfaces; it does not establish that any outside person was contacted, was professional, answered, signed or consented",
            "legal source and answer ledgers being empty is a statement about committed records, not a statement that no source or answer exists anywhere",
            "the strict-parsing blocked state is not a rehearsal failure and the H4 unsigned state is not a rejection of any reading",
            "loss-profile rows are included because they are undecided operator decisions; they are outside the four-domain completion matrix",
            "this file is downstream of the execution matrix and runbook and is not an input to either",
        ],
    }


def render_generated_block(doc: dict[str, Any]) -> str:
    counts = doc["overall"]["counts"]
    lines = [
        "",
        "Generated by `make operator-evidence-endgame` from committed artifacts; do not edit between the markers.",
        "",
        "This is a machine-verifiable evidence and consequence reader, not permission and not production evidence. It executes nothing, contacts nobody, fetches nothing, signs nothing and decides nothing.",
        "",
        "## Current endgame state",
        "",
        "| Fact | Machine state | Detail |",
        "|---|---|---|",
    ]
    labels = {
        "professional_review_absent": "Professional review absent",
        "strict_parsing_unsigned": "Strict parsing unsigned",
        "unwalked_pair_execution_blocked": "Unwalked-pair execution blocked",
        "h4_unsigned_unattested": "H4 unsigned/unattested",
        "legal_ledgers_empty": "Legal ledgers empty",
        "operator_rows_undecided": "Operator rows undecided",
        "before_tag_gates_open": "Before-tag gates open",
    }
    for key, label in labels.items():
        fact = doc["current_states"][key]
        detail = {k: v for k, v in fact.items() if k != "value" and not isinstance(v, list)}
        lines.append(
            f"| {label} | `{str(fact['value']).lower()}` | {_md_cell(json.dumps(detail, ensure_ascii=False, sort_keys=True))} |"
        )
    lines += [
        "",
        "## Packet rollup",
        "",
        "| Packet | Asks | Operator decisions | Evidence/outside asks | Missing predicates | Production evidence |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for packet in doc["evidence_packets"]:
        c = packet["counts"]
        lines.append(
            f"| `{packet['id']}` | {c['asks']} | {c['operator_decisions']} | {c['outside_or_evidence_asks']} | {c['missing_predicates']} | `{str(packet['production_evidence_exists']).lower()}` |"
        )
    lines += [
        "",
        "## Decision and closure consequences",
        "",
        f"- Operator register rows: **{counts['operator_register_rows']}**, undecided **{counts['operator_register_rows_undecided']}**, decided **{counts['operator_register_rows_decided']}**.",
        f"- Open closure gates: **{counts['open_closure_gates']}**; open gates needed before the tag: **{counts['open_closure_gates_needed_before_tag']}**.",
        f"- Unified rows needed before the tag or in the tag decision subset: **{counts['unified_rows_needed_before_tag_or_in_tag_decision_subset']}**.",
        "- Every before-tag row below is joined to the unified runbook row carrying its exact evidence and deferral consequence; the join itself closes nothing.",
        "",
        "| Before-tag gate | Owner | Kind | Blocks | First missing evidence | Deferral consequence |",
        "|---|---|---|---|---|---|",
    ]
    for row in doc["before_tag_gate_consequences"]:
        consequence = row["unified_row"]["consequence_of_deferral_summary"][:2]
        lines.append(
            f"| `{row['id']}` | {row['owner']} | {row['kind']} | {_md_cell(row['blocks'][:4])} | {_md_cell(row['evidence_missing'][0] if row['evidence_missing'] else row['observed'])} | {_md_cell(consequence)} |"
        )
    lines += [
        "",
        "## Failure-closed reading",
        "",
    ]
    for key, value in doc["failure_closed_reading"].items():
        lines.append(f"- `{key}`: `{str(value).lower()}`")
    lines += [
        "",
        "Zero ledger records mean no committed acquisition or answer; unsigned records mean no committed operator choice; blocked readiness means no executable pair evidence; mock, scripted or rehearsal rows are not professional, legal, model, H4 or production evidence.",
        "",
    ]
    return "\n".join(lines)


def replace_block(text: str, block: str) -> str:
    if BEGIN not in text or END not in text:
        raise EndgameError(f"{DOC_REL} lacks its generated markers")
    before, rest = text.split(BEGIN, 1)
    _, after = rest.split(END, 1)
    return before + BEGIN + block + END + after


def outputs(root: Path = ROOT) -> tuple[dict[str, str], dict[str, Any]]:
    built = build(root)
    doc_path = root / DOC_REL
    doc_text = (
        doc_path.read_text(encoding="utf-8")
        if doc_path.exists()
        else ("# Operator evidence endgame\n\n" + BEGIN + "\n\n" + END + "\n")
    )
    return {
        OUT_REL: render_json(built),
        DOC_REL: replace_block(doc_text, render_generated_block(built)),
    }, built


def differences(root: Path = ROOT) -> list[str]:
    files, _ = outputs(root)
    out = []
    for rel, expected in files.items():
        path = root / rel
        if not path.exists() or path.read_text(encoding="utf-8") != expected:
            out.append(rel)
    return out


def status(root: Path = ROOT) -> int:
    doc = build(root)
    for key, fact in doc["current_states"].items():
        print(f"{key}: open_or_absent={fact['value']}")
    counts = doc["overall"]["counts"]
    print(f"operator_register_rows_undecided: {counts['operator_register_rows_undecided']}")
    print(f"open_closure_gates_needed_before_tag: {counts['open_closure_gates_needed_before_tag']}")
    if doc["problems"]:
        print("problems:")
        for row in doc["problems"]:
            print(f"- {row}")
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--write", action="store_true")
    sub.add_parser("status")
    args = parser.parse_args(argv)
    if args.command == "status":
        return status(ROOT)
    files, built = outputs(ROOT)
    if args.write:
        for rel, text in files.items():
            (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / rel).write_text(text, encoding="utf-8")
        return 0 if not built["problems"] else 1
    bad = [rel for rel, text in files.items() if (ROOT / rel).read_text(encoding="utf-8") != text]
    for rel in bad:
        print(f"{rel}: stale; run make operator-evidence-endgame", file=sys.stderr)
    for row in built["problems"]:
        print(f"problem: {row}", file=sys.stderr)
    return 1 if bad or built["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
