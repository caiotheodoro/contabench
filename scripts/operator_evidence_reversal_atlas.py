"""Exact-question, dependency, consequence and reversal atlas for the operator evidence endgame.

This artifact is one level below `operator_evidence_endgame.py`: the endgame says which
packets are absent or open; this atlas enumerates the exact questions already committed in
those packets, joins each one to the artifacts it depends on, copies the machine-stated
consequences of answers or deferral, and separates real rehearsal/reversal surfaces from
places where no reversal surface is stated.  It does not supply an answer.

    build [--write]   compare (or rewrite) data/manifests/operator_evidence_reversal_atlas.json
                      and the generated block of docs/OPERATOR_EVIDENCE_REVERSAL_ATLAS.md
    status            print the open inventory; exit 2 while questions remain unanswered,
                      unsigned or unasked in the committed evidence surfaces

The script reads committed files only.  It contacts no professional, fetches no legal source,
selects no strict-parsing pair, enrolls no key, signs nothing, calls no model, builds no
`test_frozen` item and decides nothing.  A generated question is labelled as generated; it is
a precise statement of what the operator would have to answer, never a claim that anyone was
asked or answered it.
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
OUT_REL = "data/manifests/operator_evidence_reversal_atlas.json"
DOC_REL = "docs/OPERATOR_EVIDENCE_REVERSAL_ATLAS.md"
BEGIN = "<!-- BEGIN GENERATED: operator-evidence-reversal-atlas -->"
END = "<!-- END GENERATED: operator-evidence-reversal-atlas -->"
DECISION = "DECISIONS.md D298"
SCHEMA = "contabench.operator_evidence_reversal_atlas.v1"

INPUTS = {
    "operator_decision_register": "data/manifests/operator_decision_register.json",
    "operator_evidence_endgame": "data/manifests/operator_evidence_endgame.json",
    "review_blind_minimum": "data/manifests/review_blind_minimum.json",
    "review_operator_packet": "data/manifests/review_operator_packet.json",
    "legal_l234_review_evidence": "data/manifests/legal_l234_review_evidence.json",
    "legal_acquisition_plan": "data/legal_archive/acquisition_plan.json",
    "legal_acquisition_ledger": "data/legal_archive/acquisition_ledger.json",
    "legal_answer_intake": "data/manifests/reviewer_answer_intake.json",
    "legal_answer_ledger": "data/legal_archive/answer_ledger.json",
    "strict_decision_evidence": "data/manifests/strict_json_decision_evidence.json",
    "strict_policy_consequences": "data/manifests/strict_json_policy_consequences.json",
    "strict_signoff": "data/manifests/strict_json_signoff.json",
    "strict_pair_readiness": "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
    "h4_signoff": "data/manifests/h4_signoff.json",
    "h4_operator_key": "data/manifests/h4_operator_key.json",
    "h4_signoff_packet": "data/manifests/h4_signoff_packet.json",
    "h4_signoff_rehearsal": "data/manifests/h4_signoff_rehearsal.json",
}

LOCAL_URL_PREFIXES = ("http://", "https://")


class AtlasError(Exception):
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
            raise AtlasError(f"missing input {rel}")
        rows[key] = {"path": rel, "sha256": _sha(path), "bytes": path.stat().st_size}
    return rows


def _load_inputs(root: Path) -> dict[str, Any]:
    return {key: _json(root, rel) for key, rel in INPUTS.items()}


def _source(artifact: str, pointer: str) -> dict[str, str]:
    return {"artifact": artifact, "pointer": pointer}


def _local_path(value: str) -> bool:
    return not value.startswith(LOCAL_URL_PREFIXES) and not value.startswith("make ")


def _dep_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    seen = set()
    for row in rows:
        key = json.dumps(row, ensure_ascii=False, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(row)
    return out


def _operator_question_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    register = data["operator_decision_register"]
    endgame_rows = {
        row["id"]: row
        for row in data["operator_evidence_endgame"]["operator_decision_consequences"]
    }
    rows = []
    for index, row in enumerate(register["rows"]):
        deps = []
        if row.get("options_read_from"):
            deps.append({"kind": "options_read_from", **row["options_read_from"]})
        for null_index, null in enumerate(row.get("null_states", [])):
            dep = {
                "kind": "open_state_read_from",
                "artifact": null.get("artifact") or null.get("path"),
                "observed": null["observed"],
                "index": null_index,
            }
            if "pointer" in null:
                dep["pointer"] = null["pointer"]
            if "open_value" in null:
                dep["open_value"] = null["open_value"]
            if "quote" in null:
                dep["quote"] = null["quote"]
            deps.append(dep)
        for consequence in row.get("consequences", []):
            deps.append({"kind": "artifact_consequence", **consequence})
        if row.get("packet"):
            deps.append({"kind": "packet", "artifact": row["packet"]})
        endgame = endgame_rows.get(row["id"])
        rows.append(
            {
                "id": f"operator:{row['id']}",
                "register_row_id": row["id"],
                "domain": "operator_decision_register",
                "group": row["group"],
                "actor": row["owner"],
                "exact_question": row["question"],
                "question_is_committed": True,
                "answer_state": "undecided" if row["decision"] is None else "decided",
                "decision": row["decision"],
                "decided_by": row["decided_by"],
                "options": row["options"],
                "response_surface": {
                    "recorded_by": row["recorded_by"],
                    "entries": row["entries"],
                    "packet": row["packet"],
                },
                "artifact_dependencies": _dep_rows(deps),
                "closure_gates": row["closure_gates"],
                "needs_input_from": row["needs_input_from"],
                "consequence_join": {
                    "endgame_selector": f"operator_decision_consequences[id={row['id']}]",
                    "endgame_row_present": endgame is not None,
                    "machine_visible_consequences": (
                        endgame["machine_visible_consequences"] if endgame else []
                    ),
                    "artifact_consequences": endgame["artifact_consequences"] if endgame else [],
                    "exact_evidence_needed": endgame["exact_evidence_needed"] if endgame else [],
                },
                "source": _source(
                    "data/manifests/operator_decision_register.json", f"/rows/{index}/question"
                ),
            }
        )
    return rows


def _legal_merit_question_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    legal = data["legal_l234_review_evidence"]
    answer_records = len(data["legal_answer_ledger"]["records"])
    rows = []
    prototypes = legal["prototypes"]["prototypes"]
    for index, question in enumerate(legal["questions"]["questions"]):
        finding = question["finding"]
        patches = [
            {
                "kind": "reversible_prototype_patch",
                "artifact": proto["patch"],
                "patch_sha256": proto["patch_sha256"],
                "policy": proto["policy"],
                "reversed_patch_restores_every_byte": proto["reversed_patch_restores_every_byte"],
            }
            for key, proto in sorted(prototypes.items())
            if key.startswith(f"{finding}/")
        ]
        rows.append(
            {
                "id": f"legal-merit:{question['id']}",
                "register_row_id": f"legal-{finding.lower()}",
                "domain": "legal_professional_merit",
                "finding": finding,
                "actor": "professional legal reviewer",
                "language": "pt-BR",
                "exact_question": question["pt"],
                "question_is_committed": True,
                "answer_state": "unanswered_in_committed_ledger"
                if answer_records == 0
                else "ledger_has_records",
                "asked_state_not_machine_stated_in_source": True,
                "answer_in_the_tree": legal["questions"]["an_answer_is_in_the_tree"],
                "answer_options": question["answers"],
                "answer_consequences": {
                    letter: {"leaves": answer["leaves"], "needs": answer["needs"]}
                    for letter, answer in question["answers"].items()
                },
                "rests_on": question["rests_on"],
                "artifact_dependencies": _dep_rows(
                    [
                        {"kind": "statutory_line", "artifact": row["page"], "label": row["label"]}
                        for row in question["rests_on"]
                    ]
                    + patches
                ),
                "source": _source(
                    "data/manifests/legal_l234_review_evidence.json",
                    f"/questions/questions/{index}/pt",
                ),
            }
        )
    return rows


def _legal_source_question_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    plan = data["legal_acquisition_plan"]
    answer_records = len(data["legal_answer_ledger"]["records"])
    acquisition_records = len(data["legal_acquisition_ledger"]["records"])
    rows = []

    def add(question: dict[str, Any], category: str, target: str | None, index: int) -> None:
        target_info = plan["targets"].get(target or "", {})
        deps = []
        if target:
            deps.append(
                {
                    "kind": "acquisition_target",
                    "target": target,
                    "address_state": target_info.get("address_state"),
                    "candidate_addresses": target_info.get("candidate_addresses", []),
                }
            )
        rows.append(
            {
                "id": f"legal-source:{question['id']}",
                "domain": "legal_professional_source",
                "category": category,
                "target": target,
                "actor": "professional legal reviewer",
                "language": plan["questions"]["language"],
                "exact_question": question["text"],
                "question_is_committed": True,
                "answer_state": "unanswered_in_committed_ledger"
                if answer_records == 0
                else "ledger_has_records",
                "asked_of_anyone": plan["questions"]["asked_of_anyone"],
                "answer_in_the_tree": plan["questions"]["an_answer_is_in_the_tree"],
                "answer_options": question["answers"],
                "machine_stated_follows": question["follows"],
                "acquisition_records_for_target": acquisition_records,
                "artifact_dependencies": _dep_rows(deps),
                "source": _source("data/legal_archive/acquisition_plan.json", index),
            }
        )

    for index, question in enumerate(plan["questions"]["general"]):
        add(question, "general", None, f"/questions/general/{index}/text")
    for category in ("acts", "vetoed_lines", "delegated"):
        for target_index, target_row in enumerate(plan["questions"][category]):
            for question_index, question in enumerate(target_row["questions"]):
                add(
                    question,
                    category,
                    target_row["target"],
                    f"/questions/{category}/{target_index}/questions/{question_index}/text",
                )
    return rows


def _h4_question_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    packet = data["h4_signoff_packet"]
    signoff = data["h4_signoff"]
    rows = []
    common_deps = [
        {"kind": "signoff_record", "artifact": "data/manifests/h4_signoff.json"},
        {"kind": "operator_key_record", "artifact": "data/manifests/h4_operator_key.json"},
        {"kind": "packet", "artifact": "data/manifests/h4_signoff_packet.json"},
        {"kind": "rehearsal", "artifact": "data/manifests/h4_signoff_rehearsal.json"},
    ]
    for index, (axis, spec) in enumerate(packet["axes"].items()):
        rows.append(
            {
                "id": f"h4-choice:{axis}",
                "domain": "h4_operator_reading",
                "actor": "operator",
                "exact_question": (
                    f"Which level does the operator sign for DECISIONS.md D068 "
                    f"({spec['decisions_d068_item']}), `{axis}`?"
                ),
                "question_is_committed": False,
                "generated_from_committed_choice_surface": True,
                "answer_state": "unsigned"
                if signoff["choices"].get(axis) is None
                else "signed_choice_present",
                "signoff_status": signoff["status"],
                "attestation_present": signoff["attestation"] is not None,
                "operator_key_status": data["h4_operator_key"]["status"],
                "draft_level": spec["draft_level"],
                "options": sorted(spec["levels"]),
                "level_meanings": spec["levels"],
                "levels_with_no_wording_in_the_draft": spec["levels_with_no_wording_in_the_draft"],
                "consequences": {
                    "scenarios_where_it_changes_the_verdict_from_draft": spec[
                        "scenarios_where_it_changes_the_verdict_from_draft"
                    ],
                    "scenarios_where_it_changes_the_verdict_anywhere": spec[
                        "scenarios_where_it_changes_the_verdict_anywhere"
                    ],
                    "supported_cells_by_level_over_all_scenarios": spec[
                        "supported_cells_by_level_over_all_scenarios"
                    ],
                    "on_the_scripted_matrix": spec["on_the_scripted_matrix"],
                    "on_enumerated_outcomes": spec["on_enumerated_outcomes"],
                },
                "artifact_dependencies": common_deps,
                "source": _source("data/manifests/h4_signoff_packet.json", f"/axes/{axis}"),
                "generated_question_index": index,
            }
        )
    control = packet["confidence_control"]
    rows.append(
        {
            "id": "h4-choice:confidence_control",
            "domain": "h4_operator_reading",
            "actor": "operator",
            "exact_question": (
                "What disposition does the operator sign for the control whose stated "
                "confidence carries nothing: accepted_as_a_stated_limit or "
                "refused_by_the_signed_reading?"
            ),
            "question_is_committed": False,
            "generated_from_committed_choice_surface": True,
            "answer_state": "unsigned"
            if signoff["confidence_control"] is None
            else "signed_disposition_present",
            "signoff_status": signoff["status"],
            "attestation_present": signoff["attestation"] is not None,
            "operator_key_status": data["h4_operator_key"]["status"],
            "options": ["accepted_as_a_stated_limit", "refused_by_the_signed_reading"],
            "consequences": {
                "scenario": control["scenario"],
                "planted": control["planted"],
                "open_under_the_draft": control["open_under_the_draft"],
                "cells_supported": control["cells_supported"],
                "cells": control["cells"],
                "levels_under_which_no_cell_supports": control[
                    "levels_under_which_no_cell_supports"
                ],
                "refused_cells_where_the_recalibrated_half_still_holds": control[
                    "refused_cells_where_the_recalibrated_half_still_holds"
                ],
                "refused_cells_where_the_zero_shot_half_fails": control[
                    "refused_cells_where_the_zero_shot_half_fails"
                ],
            },
            "artifact_dependencies": common_deps,
            "source": _source("data/manifests/h4_signoff_packet.json", "/confidence_control"),
            "generated_question_index": len(packet["axes"]),
        }
    )
    return rows


def _professional_reversal_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for index, row in enumerate(data["review_operator_packet"]["rollback"]):
        rows.append(
            {
                "id": f"professional-rollback-{index + 1:02d}",
                "domain": "professional_review_minimum_blind",
                "surface_type": "operator_packet_rollback_or_hard_stop",
                "situation": row["situation"],
                "implemented_route": row["implemented_route"],
                "exact_steps": row["exact_steps"],
                "commands": row["commands"],
                "status": row["status"],
                "artifact_dependencies": [
                    {
                        "kind": "rollback_source",
                        "artifact": "data/manifests/review_operator_packet.json",
                    }
                ],
                "source": _source(
                    "data/manifests/review_operator_packet.json", f"/rollback/{index}"
                ),
                "rehearsal_or_hardening_only": True,
                "not_professional_evidence": True,
            }
        )
    return rows


def _legal_reversal_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    prototypes = data["legal_l234_review_evidence"]["prototypes"]["prototypes"]
    for index, (key, proto) in enumerate(sorted(prototypes.items())):
        rows.append(
            {
                "id": f"legal-prototype-{key.replace('/', '-')}",
                "domain": "legal_l234_sources_and_answers",
                "surface_type": "prototype_patch_reversed_in_scratch",
                "finding": proto["finding"],
                "policy": proto["policy"],
                "patch": proto["patch"],
                "patch_sha256": proto["patch_sha256"],
                "applies_to_the_tree": proto["applies_to_the_tree"],
                "reversed_patch_restores_every_byte": proto["reversed_patch_restores_every_byte"],
                "files_the_patch_edits": proto["files_the_patch_edits"],
                "edits_a_file_of_the_rfb_receipt_rule": proto[
                    "edits_a_file_of_the_rfb_receipt_rule"
                ],
                "engine_fingerprint_moves": proto["engine_fingerprint_moves"],
                "rfb_receipt_fingerprint_moves": proto["rfb_receipt_fingerprint_moves"],
                "not_applied_to_the_tree": True,
                "not_legal_evidence": True,
                "artifact_dependencies": [
                    {"kind": "patch", "artifact": proto["patch"]},
                    {
                        "kind": "prototype_evidence",
                        "artifact": "data/manifests/legal_l234_review_evidence.json",
                    },
                ],
                "source": _source(
                    "data/manifests/legal_l234_review_evidence.json",
                    f"/prototypes/prototypes/{key}",
                ),
                "prototype_index": index,
            }
        )
    return rows


def _strict_reversal_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    restoration = data["strict_decision_evidence"]["restoration"]
    rows = []
    for index, stage in enumerate(restoration["stages"]):
        if "n_reversal_steps" not in stage:
            continue
        rows.append(
            {
                "id": f"strict-walk-reversal-{stage['stage']}",
                "domain": "strict_parsing_unwalked_pairs_and_signoff",
                "surface_type": "parser_policy_walk_reversed_in_scratch",
                "stage": stage["stage"],
                "n_reversal_steps": stage["n_reversal_steps"],
                "n_reversal_steps_failed": stage["n_reversal_steps_failed"],
                "reversal_walks_the_same_steps": stage["reversal_walks_the_same_steps"],
                "every_byte_as_before": stage["every_byte_as_before"],
                "files_left_different": stage["files_left_different"],
                "files_added": stage["files_added"],
                "files_removed": stage["files_removed"],
                "caches_left": stage["caches_left"],
                "edited_source_is_lint_clean": stage["edited_source_is_lint_clean"],
                "not_a_pair_execution": True,
                "not_a_signature_or_decision": True,
                "artifact_dependencies": [
                    {
                        "kind": "restoration_evidence",
                        "artifact": "data/manifests/strict_json_decision_evidence.json",
                    }
                ],
                "source": _source(
                    "data/manifests/strict_json_decision_evidence.json",
                    f"/restoration/stages/{index}",
                ),
            }
        )
    reversal = data["strict_policy_consequences"]["reversal"]
    hash_files = reversal["hash_holders"]["files"]
    rows.append(
        {
            "id": "strict-policy-walkback-consequences",
            "domain": "strict_parsing_unwalked_pairs_and_signoff",
            "surface_type": "walkback_artifact_dependency_matrix",
            "what": reversal["what"],
            "stored_fields_round_trip": reversal["stored_fields_round_trip"],
            "hash_holder_files": [
                {"artifact": path, **row} for path, row in sorted(hash_files.items())
            ],
            "signing_state": reversal["signing_state"],
            "not_restored_by_a_walk_back": reversal["not_restored_by_a_walk_back"],
            "not_walked_on_any_copy": restoration["not_walked_on_any_copy"],
            "test_files_not_run_on_any_copy": restoration["test_files_not_run_on_any_copy"],
            "not_a_signature_or_decision": True,
            "artifact_dependencies": [
                {
                    "kind": "consequence_matrix",
                    "artifact": "data/manifests/strict_json_policy_consequences.json",
                }
            ],
            "source": _source("data/manifests/strict_json_policy_consequences.json", "/reversal"),
        }
    )
    return rows


def _h4_reversal_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    rehearsal = data["h4_signoff_rehearsal"]
    paths = rehearsal["paths_rehearsed"]
    shapes = {}
    for row in paths:
        if row["reversal"] is not None:
            shapes.setdefault(json.dumps(row["reversal"], sort_keys=True), row["reversal"])
    reversal = next(iter(shapes.values()), None)
    return [
        {
            "id": "h4-signoff-withdrawal-rehearsal",
            "domain": "h4_reading_signoff",
            "surface_type": "signature_withdrawal_rehearsal_only",
            "paths_rehearsed": len(paths),
            "paths_with_a_reversal_surface": sum(row["reversal"] is not None for row in paths),
            "distinct_reversal_shapes": len(shapes),
            "reversal": reversal,
            "current_signoff_status": data["h4_signoff"]["status"],
            "committed_signature_to_reverse": data["h4_signoff"]["status"] != "unsigned",
            "rehearsal_signs_nothing": rehearsal["signs_nothing"],
            "no_choice_is_made_here": rehearsal["no_choice_is_made_here"],
            "not_a_signature_or_decision": True,
            "artifact_dependencies": [
                {"kind": "rehearsal", "artifact": "data/manifests/h4_signoff_rehearsal.json"},
                {"kind": "signoff_record", "artifact": "data/manifests/h4_signoff.json"},
                {"kind": "operator_key_record", "artifact": "data/manifests/h4_operator_key.json"},
            ],
            "source": _source("data/manifests/h4_signoff_rehearsal.json", "/paths_rehearsed"),
        }
    ]


def _dependency_edges(
    question_rows: list[dict[str, Any]], reversal_rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    edges = {}
    for row in question_rows:
        source = row["source"]
        key = (row["id"], source["artifact"], "question_source", source["pointer"])
        edges[key] = {
            "dependent": row["id"],
            "artifact": source["artifact"],
            "kind": "question_source",
            "detail": source["pointer"],
        }
        for dep in row.get("artifact_dependencies", []):
            artifact = dep.get("artifact") or dep.get("path")
            if not artifact:
                continue
            kind = dep.get("kind", "artifact_dependency")
            detail = (
                dep.get("pointer") or dep.get("what") or dep.get("label") or dep.get("target") or ""
            )
            key = (row["id"], artifact, kind, detail)
            edges[key] = {
                "dependent": row["id"],
                "artifact": artifact,
                "kind": kind,
                "detail": detail,
            }
        join = row.get("consequence_join")
        if join:
            for dep in join.get("artifact_consequences", []):
                artifact = dep.get("path")
                if artifact:
                    detail = dep.get("pointer") or dep.get("what") or ""
                    key = (row["id"], artifact, "endgame_artifact_consequence", detail)
                    edges[key] = {
                        "dependent": row["id"],
                        "artifact": artifact,
                        "kind": "endgame_artifact_consequence",
                        "detail": detail,
                    }
    for row in reversal_rows:
        for dep in row.get("artifact_dependencies", []):
            artifact = dep.get("artifact")
            if artifact:
                kind = f"reversal:{dep.get('kind', 'artifact')}"
                key = (row["id"], artifact, kind, row["source"]["pointer"])
                edges[key] = {
                    "dependent": row["id"],
                    "artifact": artifact,
                    "kind": kind,
                    "detail": row["source"]["pointer"],
                }
        for dep in row.get("hash_holder_files", []):
            artifact = dep.get("artifact")
            if artifact:
                key = (row["id"], artifact, "reversal:hash_holder", dep.get("written_by", ""))
                edges[key] = {
                    "dependent": row["id"],
                    "artifact": artifact,
                    "kind": "reversal:hash_holder",
                    "detail": dep.get("written_by", ""),
                }
    return [
        dict(zip(("dependent", "artifact", "kind", "detail"), key, strict=True)) | value
        for key, value in sorted(edges.items())
    ]


def _problems(
    root: Path,
    data: dict[str, Any],
    question_rows: list[dict[str, Any]],
    reversal_rows: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> list[str]:
    problems = []
    ids = [row["id"] for row in question_rows]
    if len(ids) != len(set(ids)):
        problems.append("duplicate question inventory id")
    source_count = sum(row["domain"] == "legal_professional_source" for row in question_rows)
    merit_count = sum(row["domain"] == "legal_professional_merit" for row in question_rows)
    if source_count != data["legal_acquisition_plan"]["questions"]["n_questions"]:
        problems.append("legal source question count does not match the acquisition plan")
    if source_count + merit_count != data["legal_answer_intake"]["index"]["n_questions"]:
        problems.append("legal merit plus source questions do not match the answer intake")
    endgame_ids = {
        row["id"] for row in data["operator_evidence_endgame"]["operator_decision_consequences"]
    }
    for row in question_rows:
        if (
            row["domain"] == "operator_decision_register"
            and row["register_row_id"] not in endgame_ids
        ):
            problems.append(f"operator row {row['register_row_id']} has no endgame consequence row")
    for row in reversal_rows:
        if row["domain"] == "legal_l234_sources_and_answers" and not row.get(
            "reversed_patch_restores_every_byte", True
        ):
            problems.append(f"legal prototype {row['id']} no longer restores every byte")
        if row.get("surface_type") == "parser_policy_walk_reversed_in_scratch" and (
            row["n_reversal_steps_failed"] != 0
            or not row["reversal_walks_the_same_steps"]
            or not row["every_byte_as_before"]
        ):
            problems.append(f"strict reversal {row['id']} no longer restores the scratch copy")
    h4_rows = [row for row in reversal_rows if row["domain"] == "h4_reading_signoff"]
    if len(h4_rows) != 1 or h4_rows[0]["distinct_reversal_shapes"] not in (0, 1):
        problems.append("the H4 withdrawal rehearsal no longer has one exact reversal shape")
    missing = sorted(
        {
            edge["artifact"]
            for edge in edges
            if _local_path(edge["artifact"])
            and edge["artifact"] not in INPUTS.values()
            and not (root / edge["artifact"]).exists()
        }
    )
    for artifact in missing:
        problems.append(f"dependency artifact missing from the tree: {artifact}")
    return problems


def build(root: Path = ROOT) -> dict[str, Any]:
    input_bindings = _input_bindings(root)
    data = _load_inputs(root)
    question_rows = (
        _operator_question_rows(data)
        + _legal_merit_question_rows(data)
        + _legal_source_question_rows(data)
        + _h4_question_rows(data)
    )
    reversal_rows = (
        _professional_reversal_rows(data)
        + _legal_reversal_rows(data)
        + _strict_reversal_rows(data)
        + _h4_reversal_rows(data)
    )
    edges = _dependency_edges(question_rows, reversal_rows)
    problems = _problems(root, data, question_rows, reversal_rows, edges)
    by_domain = Counter(row["domain"] for row in question_rows)
    answer_states = Counter(row["answer_state"] for row in question_rows)
    dependency_artifacts = sorted({edge["artifact"] for edge in edges})
    local_dependency_artifacts = sorted(path for path in dependency_artifacts if _local_path(path))
    unsigned_h4 = sum(
        row["domain"] == "h4_operator_reading" and row["answer_state"] == "unsigned"
        for row in question_rows
    )
    unanswered_legal = sum(
        row["domain"].startswith("legal_professional")
        and row["answer_state"] == "unanswered_in_committed_ledger"
        for row in question_rows
    )
    undecided_operator = sum(
        row["domain"] == "operator_decision_register" and row["answer_state"] == "undecided"
        for row in question_rows
    )
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "generated_by": "scripts/operator_evidence_reversal_atlas.py",
        "what_this_is": (
            "a machine-verifiable atlas of exact committed operator/professional questions, "
            "their artifact dependencies, machine-stated answer/deferral consequences and "
            "the rehearsal or hard-stop reversal surfaces that committed artifacts actually state"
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
        "question_inventory": question_rows,
        "reversal_path_matrix": reversal_rows,
        "artifact_dependency_edges": edges,
        "overall": {
            "complete": False,
            "open_state_atlas": True,
            "counts": {
                "exact_question_rows": len(question_rows),
                "by_domain": dict(sorted(by_domain.items())),
                "by_answer_state": dict(sorted(answer_states.items())),
                "operator_rows_undecided": undecided_operator,
                "legal_questions_unanswered_in_committed_ledger": unanswered_legal,
                "h4_rows_unsigned": unsigned_h4,
                "reversal_surface_rows": len(reversal_rows),
                "reversal_surface_rows_by_domain": dict(
                    sorted(Counter(row["domain"] for row in reversal_rows).items())
                ),
                "artifact_dependency_edges": len(edges),
                "dependency_artifacts": len(dependency_artifacts),
                "local_dependency_artifacts": len(local_dependency_artifacts),
            },
        },
        "failure_closed_reading": {
            "generated_h4_questions_are_not_claims_that_anyone_was_asked": True,
            "an_exact_question_is_not_an_answer": True,
            "a_reversal_rehearsal_is_not_permission_to_move_forward": True,
            "a_hard_stop_is_not_a_rollback": True,
            "prototype_byte_restoration_is_not_legal_correctness": True,
            "signature_withdrawal_rehearsal_is_not_a_signature": True,
            "artifact_dependencies_are_not_execution_order_or_owner_choice": True,
        },
        "problems": problems,
        "limits": [
            "the atlas copies machine-stated consequences and reversal surfaces; where a packet states none, this file does not invent one",
            "the professional legal questions are committed text, but no professional has been asked or answered according to the committed intake and ledgers",
            "the H4 questions are generated exactly from the committed axes and control surface; they are not committed wording of a human question",
            "strict parser byte restoration in scratch is neither unwalked-pair execution nor signoff evidence",
            "the atlas is downstream of the endgame and does not feed the execution matrix, runbook, closure matrix or any signer",
        ],
    }


def render_generated_block(doc: dict[str, Any]) -> str:
    counts = doc["overall"]["counts"]
    lines = [
        "",
        "Generated by `make operator-evidence-reversal-atlas` from committed artifacts; do not edit between the markers.",
        "",
        "This atlas is not evidence, permission, an execution order or a decision. It does not contact a professional, fetch a source, execute a pair, enroll a key, sign anything or choose anything.",
        "",
        "## Inventory and reversal rollup",
        "",
        "| Surface | Count |",
        "|---|---:|",
        f"| Exact question rows | {counts['exact_question_rows']} |",
    ]
    for domain, count in counts["by_domain"].items():
        lines.append(f"| `{domain}` questions | {count} |")
    lines += [
        f"| Operator rows undecided | {counts['operator_rows_undecided']} |",
        f"| Legal questions unanswered in the committed ledger | {counts['legal_questions_unanswered_in_committed_ledger']} |",
        f"| H4 rows unsigned | {counts['h4_rows_unsigned']} |",
        f"| Reversal/hard-stop surface rows | {counts['reversal_surface_rows']} |",
        f"| Artifact dependency edges | {counts['artifact_dependency_edges']} |",
        "",
        "## Reversal and hard-stop surfaces",
        "",
        "| Row | Domain | Surface | Machine state |",
        "|---|---|---|---|",
    ]
    for row in doc["reversal_path_matrix"]:
        if row["surface_type"] == "operator_packet_rollback_or_hard_stop":
            state = f"{row['status']}: {row['situation']}"
        elif row["surface_type"] == "prototype_patch_reversed_in_scratch":
            state = (
                f"reversed_patch_restores_every_byte={str(row['reversed_patch_restores_every_byte']).lower()}; "
                f"not applied; edits {len(row['files_the_patch_edits'])} file(s)"
            )
        elif row["surface_type"] == "parser_policy_walk_reversed_in_scratch":
            state = (
                f"{row['n_reversal_steps']} reversal steps, failures={row['n_reversal_steps_failed']}, "
                f"every_byte_as_before={str(row['every_byte_as_before']).lower()}"
            )
        elif row["surface_type"] == "walkback_artifact_dependency_matrix":
            state = (
                f"{len(row['hash_holder_files'])} hash-holder files; "
                f"{len(row['not_restored_by_a_walk_back'])} things not restored"
            )
        else:
            state = (
                f"{row['paths_with_a_reversal_surface']} of {row['paths_rehearsed']} rehearsed paths; "
                f"current signoff {row['current_signoff_status']}"
            )
        lines.append(
            f"| `{row['id']}` | `{row['domain']}` | {row['surface_type']} | {_md_cell(state)} |"
        )
    lines += [
        "",
        "## Exact operator decision questions",
        "",
        "| Row | Owner | Exact question | State | Options | Artifact consequences |",
        "|---|---|---|---|---:|---:|",
    ]
    for row in doc["question_inventory"]:
        if row["domain"] != "operator_decision_register":
            continue
        lines.append(
            f"| `{row['register_row_id']}` | {row['actor']} | {_md_cell(row['exact_question'])} | `{row['answer_state']}` | {len(row['options'])} | {len(row['consequence_join']['artifact_consequences'])} |"
        )
    lines += [
        "",
        "## Exact professional legal merit questions",
        "",
        "| Row | Finding | Exact question (pt-BR) | State | Answer letters |",
        "|---|---|---|---|---|",
    ]
    for row in doc["question_inventory"]:
        if row["domain"] != "legal_professional_merit":
            continue
        lines.append(
            f"| `{row['id']}` | `{row['finding']}` | {_md_cell(row['exact_question'])} | `{row['answer_state']}` | {_md_cell(sorted(row['answer_options']))} |"
        )
    lines += [
        "",
        "## Exact professional legal source questions",
        "",
        "| Row | Target | Exact question (pt-BR) | State |",
        "|---|---|---|---|",
    ]
    for row in doc["question_inventory"]:
        if row["domain"] != "legal_professional_source":
            continue
        lines.append(
            f"| `{row['id']}` | {_md_cell(row['target'] or 'general')} | {_md_cell(row['exact_question'])} | `{row['answer_state']}` |"
        )
    lines += [
        "",
        "## H4 exact choice prompts generated from the committed surface",
        "",
        "These are generated prompts, not committed human questions and not evidence that anyone was asked.",
        "",
        "| Row | Exact generated prompt | Draft/state | Options |",
        "|---|---|---|---:|",
    ]
    for row in doc["question_inventory"]:
        if row["domain"] != "h4_operator_reading":
            continue
        draft = row.get("draft_level", "control disposition")
        lines.append(
            f"| `{row['id']}` | {_md_cell(row['exact_question'])} | {_md_cell(draft + '; ' + row['answer_state'])} | {len(row['options'])} |"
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
        "A reversal rehearsal shows how bytes or a signature could be taken back in the surface that rehearsed it. It is not permission to go forward, not a professional/legal judgement, not an unwalked-pair execution, not a signature and not an operator choice.",
        "",
    ]
    return "\n".join(lines)


def replace_block(text: str, block: str) -> str:
    if BEGIN not in text or END not in text:
        raise AtlasError(f"{DOC_REL} lacks its generated markers")
    before, rest = text.split(BEGIN, 1)
    _, after = rest.split(END, 1)
    return before + BEGIN + block + END + after


def outputs(root: Path = ROOT) -> tuple[dict[str, str], dict[str, Any]]:
    built = build(root)
    doc_path = root / DOC_REL
    doc_text = (
        doc_path.read_text(encoding="utf-8")
        if doc_path.exists()
        else ("# Operator evidence reversal atlas\n\n" + BEGIN + "\n\n" + END + "\n")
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
    counts = doc["overall"]["counts"]
    print(f"exact_question_rows: {counts['exact_question_rows']}")
    print(f"operator_rows_undecided: {counts['operator_rows_undecided']}")
    print(
        f"legal_questions_unanswered_in_committed_ledger: {counts['legal_questions_unanswered_in_committed_ledger']}"
    )
    print(f"h4_rows_unsigned: {counts['h4_rows_unsigned']}")
    print(f"reversal_surface_rows: {counts['reversal_surface_rows']}")
    if doc["problems"]:
        print("problems:")
        for row in doc["problems"]:
            print(f"- {row}")
    open_rows = (
        counts["operator_rows_undecided"]
        + counts["legal_questions_unanswered_in_committed_ledger"]
        + counts["h4_rows_unsigned"]
    )
    return 2 if open_rows or doc["problems"] else 0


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
    bad = []
    for rel, text in files.items():
        path = ROOT / rel
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            bad.append(rel)
    for rel in bad:
        print(f"{rel}: stale; run make operator-evidence-reversal-atlas", file=sys.stderr)
    for row in built["problems"]:
        print(f"problem: {row}", file=sys.stderr)
    return 1 if bad or built["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
