"""Dependency-correct operator execution runbook for the wave-9 evidence packages and closure matrix.

This consolidates committed artifacts; it does not execute them. It writes
`data/manifests/operator_execution_runbook.json` and `docs/OPERATOR_EXECUTION_RUNBOOK.md`.
D268 adds the unified machine-checked closure/operator execution agenda. It decides nothing,
recommends nothing, signs nothing, authorizes nothing, fetches nothing, calls no model and
builds no `test_frozen` item.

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
ENTRY = "D197, D227 and D268"
BEGIN = "<!-- BEGIN GENERATED: operator-execution-runbook -->"
END = "<!-- END GENERATED: operator-execution-runbook -->"

INPUTS = [
    ("data/manifests/operator_decision_register.json", "owner/operator decision inventory"),
    ("data/manifests/operator_decision_agenda.json", "mechanically minimum decision subsets"),
    ("data/manifests/closure_matrix.json", "open gates and action refusals"),
    ("data/manifests/freeze_readiness.json", "freeze and paper readiness items"),
    ("data/manifests/review_operator_packet.json", "professional-review operator packet"),
    ("data/manifests/review_production_path.json", "professional-review refusal state"),
    (
        "data/manifests/review_blind_minimum.json",
        "minimum-blind scripted controls and unregistered candidate rules",
    ),
    ("data/legal_archive/execution_packet.json", "legal-source acquisition execution packet"),
    ("data/legal_archive/acquisition_ledger.json", "legal-source acquisition ledger"),
    ("data/manifests/reviewer_answer_intake.json", "legal professional answer intake machinery"),
    ("data/legal_archive/answer_ledger.json", "legal professional answer ledger"),
    ("data/manifests/legal_l234_review_evidence.json", "L2/L3/L4 evidence gaps and questions"),
    ("data/manifests/legal_l234_prototype_tests.json", "prototype patch test record"),
    ("data/manifests/selective_pair_decision_packages.json", "L2/L3 policy consequences"),
    (
        "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
        "strict-pair execution readiness",
    ),
    ("data/manifests/strict_json_signoff.json", "strict-parsing signoff state"),
    ("data/manifests/strict_json_decision_evidence.json", "strict-pair signature evidence gate"),
    (
        "data/manifests/strict_json_migration_rehearsal.json",
        "completed strict migration rehearsal state",
    ),
    ("data/signing_readers/reader_parity.json", "signing-reader hazard and repair package"),
    ("data/manifests/h4_signoff.json", "H4 signoff state"),
    ("data/manifests/h4_operator_key.json", "H4 operator key state"),
    ("data/manifests/h4_signoff_packet.json", "H4 evidence packet"),
    ("data/manifests/h4_signoff_rehearsal.json", "H4 rehearsal and forgery controls"),
    (
        "data/manifests/evidence_completion_matrix.json",
        "cross-domain conservative evidence-completion matrix",
    ),
    (
        "data/manifests/operator_evidence_execution_matrix.json",
        "actor-level operator/professional evidence execution matrix",
    ),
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


def validation_receipt_paths(root: Path) -> list[Path]:
    """Raw validate receipts only; portable companions are packaging, not second receipts."""
    return sorted(
        path
        for path in (root / "data/integration/validate_receipts").glob("*.json")
        if not path.name.endswith(".portable.json")
    )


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
    static = {rel for rel, _ in INPUTS}
    for path in validation_receipt_paths(root):
        rel = path.relative_to(root).as_posix()
        if rel not in static:
            rows.append(
                {
                    "path": rel,
                    "role": "commit-scoped local validation receipt inventory",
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


def strict_rehearsal_state(root: Path, rehearsal: dict[str, Any]) -> dict[str, Any]:
    """The completed base rehearsal, with its file binding evaluated against this tree.

    This is not the unwalked-pair matrix. It exists so the owner-readable agenda does not ask
    again for the completed rehearsal while still refusing to treat it as evidence for a pair
    no scenario walks.
    """
    file_matches = []
    for rel, expected in rehearsal["bound_to"]["files"].items():
        path = root / rel
        file_matches.append(path.exists() and sha256_file(path) == expected)
    t1_matches = []
    for rel, expected in rehearsal["bound_to"]["t1_real_files"].items():
        path = root / rel
        t1_matches.append(path.exists() and sha256_file(path) == expected)
    scenarios = rehearsal["scenarios"]
    held = sum(
        bool(s["parser_equals_the_packet_policy"]["equal"])
        and bool(s["edited_source_is_lint_clean"])
        and bool(s["reversal"]["tree_restored_byte_for_byte"])
        and not s["reversal"]["files_not_restored"]
        for s in scenarios
    )
    return {
        "artifact": "data/manifests/strict_json_migration_rehearsal.json",
        "scenarios_recorded": len(scenarios),
        "scenarios_held": held,
        "bound_file_hashes_match_tree": all(file_matches),
        "bound_t1_real_file_hashes_match_tree": all(t1_matches),
        "not_rehearsed": sorted(rehearsal["not_rehearsed"]),
        "covers_no_unwalked_pair_by_itself": True,
    }


def minimum_blind_state(blind: dict[str, Any]) -> dict[str, Any]:
    scenario = next(
        s
        for s in blind["scenarios"]
        if s["scenario"]
        == "no_blind_answer_cleared_by_an_outside_adjudicator_citing_the_oldest_entry"
        or s["scenario"] == "no_blind_answer_cleared_by_an_outsider_citing_the_oldest_entry"
    )
    random = scenario["readings"]["random"]
    pack = scenario["readings"]["pack"]
    return {
        "scenario": scenario["scenario"],
        "registered_gate_passed": scenario["registered"]["gate_passed"],
        "registered_evidence_status": scenario["registered"]["evidence_status"],
        "random_items": random["items"],
        "random_cleared_by_resolution": random["cleared_by_resolution"],
        "pack_items": pack["items"],
        "pack_cleared_by_resolution": pack["cleared_by_resolution"],
        "decided": blind["decided"],
        "registered": blind.get("registered", False),
        "candidate_rules_are_unregistered": blind["decided"] is None
        and not blind.get("registered", False),
    }


def validation_receipt_state(root: Path) -> dict[str, Any]:
    """Committed validation receipts as commit-scoped evidence, stable across this commit.

    The generator deliberately does not resolve `HEAD`: a generated file that embeds the
    pre-commit HEAD would be stale the moment its own commit exists. A receipt file is named
    for the commit it measured; descendants may carry evidence about an ancestor, and the
    absence of a receipt for the wave-14 final integration head remains a downstream evidence
    item rather than a green claim.
    """
    rows = []
    for path in validation_receipt_paths(root):
        receipt = json.loads(path.read_text())
        rows.append(
            {
                "commit": receipt.get("head", path.stem),
                "path": path.relative_to(root).as_posix(),
                "rc": receipt.get("rc"),
                "green": receipt.get("rc") == 0,
            }
        )
    return {
        "committed_receipts": rows,
        "green_receipt_commits": [r["commit"] for r in rows if r["green"]],
        "non_green_receipt_commits": [r["commit"] for r in rows if not r["green"]],
        "receipts_are_commit_scoped_not_blanket_integration_evidence": True,
        "reading": "a receipt inside a commit cannot certify that same commit; exact final-head validation is evidence a descendant or hosted path must record",
    }


def _closure_gate_ref(row_gate: Any) -> str:
    return row_gate["gate"] if isinstance(row_gate, dict) else row_gate


def _evidence_sentence(row_id: str, item: dict[str, Any]) -> str:
    exact = item.get("exact")
    if isinstance(exact, str):
        return f"{row_id}: {exact}"
    if isinstance(exact, list):
        if all(isinstance(state, str) for state in exact):
            return f"{row_id}: " + "; ".join(exact)
        states = []
        for state in exact:
            where = (
                state.get("artifact") or state.get("path") or state.get("kind") or "committed state"
            )
            pointer = state.get("pointer") or state.get("quote") or ""
            states.append(f"{where} {pointer} is {state.get('observed')!r}")
        return f"{row_id}: open states move: " + "; ".join(states)
    return f"{row_id}: {item.get('kind', 'evidence')} evidence is required"


def closure_operator_agenda(
    register: dict[str, Any], agenda: dict[str, Any], closure: dict[str, Any]
) -> dict[str, Any]:
    """One deterministic work list joining open closure gates and undecided register rows.

    A register row that names a closure gate is carried on that gate's row, so one decision is
    not listed twice. Rows sharing a gate stay together because the gate cannot be signed until
    every row it represents is answered. Rows without a gate remain rows of their own. The
    ordering is only a dependency-respecting execution order: inside one dependency layer the
    sort is lexical and is not a substantive priority or recommendation.
    """
    register_rows = {r["id"]: r for r in register["rows"]}
    decision_items = {r["id"]: r for r in agenda["decision_items"]}
    unrowed_items = {r["gate"]: r for r in agenda["unrowed_decision_gate_items"]}
    open_gates = {g["id"]: g for g in closure["gates"] if g["state"] == "open"}
    tag_subset = agenda["minimum_sufficient_decision_subsets"]["tag"]
    tag_rows = set(tag_subset["register_rows"])
    tag_gates = set(tag_subset["unrowed_decision_gates"])

    row_gate: dict[str, str] = {}
    gate_rows: dict[str, list[str]] = {}
    for rid, row in register_rows.items():
        gates = [_closure_gate_ref(g) for g in row.get("closure_gates", [])]
        if len(gates) > 1:
            raise RunbookError(f"register row {rid} names more than one closure gate")
        if gates:
            row_gate[rid] = gates[0]
            gate_rows.setdefault(gates[0], []).append(rid)

    nodes: dict[str, dict[str, Any]] = {}

    def new_node(node_id: str) -> dict[str, Any]:
        return {
            "id": node_id,
            "sequence": None,
            "layer": None,
            "closure_gate": None,
            "register_rows": [],
            "unrowed_decision_gate": False,
            "packages": [],
            "package_dependencies": [],
            "dependency_overlays": [],
            "depends_on_closure_gates": [],
            "depends_on_register_rows": [],
            "depends_on": [],
            "options": [],
            "exact_evidence_required": {
                "closure_gate_evidence_missing": [],
                "register_row_evidence": {},
                "unrowed_gate_exact_evidence": [],
            },
            "package_evidence_context": {},
            "evidence_required_summary": [],
            "consequence_of_deferral": {},
            "consequence_of_deferral_summary": [],
            "machine_checks": [],
            "ordering_is_dependency_only_not_a_recommendation": True,
        }

    for gid, gate in open_gates.items():
        node_id = f"gate:{gid}"
        node = new_node(node_id)
        attached = sorted(gate_rows.get(gid, []))
        node.update(
            {
                "kind": (
                    f"joint_register_and_closure_{gate['kind']}"
                    if attached
                    else f"closure_{gate['kind']}"
                ),
                "title": gate["title"],
                "owner": gate["owner"],
                "actor": gate["owner"],
                "issue": gate["issue"],
                "closure_gate": gid,
                "register_rows": attached,
                "unrowed_decision_gate": gid in unrowed_items,
                "state": gate["state"],
                "binding_stage": gate["binding_stage"],
                "effective_stage": gate["effective_stage"],
                "needed_before_tag": gate["needed_before_tag"],
                "workable_now": gate["workable_now"],
                "next_step": gate["next_step"],
                "open_dependencies": list(gate["open_dependencies"]),
                "blocks": list(gate["blocks"]),
                "options": list(gate["options"]),
                "tag_decision_subset": gid in tag_gates or bool(set(attached) & tag_rows),
            }
        )
        node["exact_evidence_required"]["closure_gate_evidence_missing"] = list(
            gate["evidence_missing"]
        )
        node["evidence_required_summary"] += [
            f"closure gate {gid}: {x}" for x in gate["evidence_missing"]
        ]
        node["depends_on_closure_gates"] = list(gate["open_dependencies"])
        if gid in unrowed_items:
            unrowed = unrowed_items[gid]
            node["exact_evidence_required"]["unrowed_gate_exact_evidence"] = list(
                unrowed["exact_evidence_needed"]
            )
            node["evidence_required_summary"] += [
                f"unrowed closure decision {gid}: {x}" for x in unrowed["exact_evidence_needed"]
            ]
        nodes[node_id] = node

    for rid, row in register_rows.items():
        if row["decision"] is not None:
            continue
        gid = row_gate.get(rid)
        if gid in open_gates:
            continue
        node_id = f"row:{rid}"
        node = new_node(node_id)
        item = decision_items[rid]
        node.update(
            {
                "kind": "register_decision_without_open_closure_gate",
                "title": row["question"],
                "owner": row["owner"],
                "actor": row["owner"],
                "issue": row["issue"],
                "closure_gate": None,
                "register_rows": [rid],
                "state": "undecided",
                "binding_stage": "not_closure_staged",
                "effective_stage": "not_closure_staged",
                "needed_before_tag": rid in tag_rows,
                "workable_now": item["workable_now"],
                "next_step": "write the dated owner/operator decision the row's recording rule requires",
                "open_dependencies": [],
                "blocks": [],
                "options": list(row["options"]),
                "tag_decision_subset": rid in tag_rows,
                "no_gate_because": row.get("no_gate_because"),
                "packages": list(item["packages"]),
            }
        )
        nodes[node_id] = node

    def node_for_row(rid: str) -> str | None:
        row = register_rows.get(rid)
        if row is None or row["decision"] is not None:
            return None
        gid = row_gate.get(rid)
        if gid in open_gates:
            return f"gate:{gid}"
        return f"row:{rid}"

    def node_for_gate(gid: str) -> str | None:
        return f"gate:{gid}" if gid in open_gates else None

    action_refusals: dict[str, list[dict[str, Any]]] = {}
    for action, result in closure["actions"].items():
        for reason in result["reasons"]:
            action_refusals.setdefault(reason["gate"], []).append(
                {
                    "action": action,
                    "class": reason["class"],
                    "via": reason["via"],
                    "why": reason["why"],
                }
            )

    for node in nodes.values():
        row_ids = list(node["register_rows"])
        dep_nodes: set[str] = set()
        for gid in node["depends_on_closure_gates"]:
            dep = node_for_gate(gid)
            if dep and dep != node["id"]:
                dep_nodes.add(dep)
        packages: set[str] = set(node["packages"])
        row_consequences: dict[str, Any] = {}
        for rid in row_ids:
            item = decision_items[rid]
            packages.update(item["packages"])
            node["exact_evidence_required"]["register_row_evidence"][rid] = list(
                item["exact_evidence_needed"]
            )
            node["evidence_required_summary"] += [
                _evidence_sentence(rid, x) for x in item["exact_evidence_needed"]
            ]
            row_consequences[rid] = item["consequences_of_no_decision"]
            for dep_row in item["comes_after_register_rows"]:
                dep = node_for_row(dep_row["row"])
                if dep and dep != node["id"]:
                    dep_nodes.add(dep)
                    node["depends_on_register_rows"].append(dep_row["row"])
            for pre in item["prerequisite_gates"]:
                dep = node_for_gate(pre["gate"])
                if dep and dep != node["id"]:
                    dep_nodes.add(dep)
                    if pre["gate"] not in node["depends_on_closure_gates"]:
                        node["depends_on_closure_gates"].append(pre["gate"])
        node["packages"] = sorted(packages)
        package_dependencies: set[str] = set()
        for pid in node["packages"]:
            package = next((p for p in agenda["packages"] if p["id"] == pid), None)
            if package is None:
                continue
            node["package_evidence_context"][pid] = list(package["exact_evidence_needed"])
            for parent_id in package.get("depends_on_packages", []):
                parent = next((p for p in agenda["packages"] if p["id"] == parent_id), None)
                if parent is None:
                    raise RunbookError(f"package {pid} depends on unknown package {parent_id}")
                child_only = set(package["register_rows"]) - set(parent["register_rows"])
                # A row already inside the parent package is a prerequisite, not the part of
                # the child package that waits on the parent's completion. Adding the edge there
                # would make overlapping prerequisite rows wait on one another in a cycle. Where
                # the package has a same-named terminal row, as the probe-authorization package
                # does, that terminal row is the part that waits; the package's own prerequisite
                # rule rows keep only their closure-graph dependencies.
                terminal_rows = {pid} if pid in package["register_rows"] else child_only
                if not set(row_ids) & terminal_rows:
                    continue
                package_dependencies.add(parent_id)
                for dep_rid in parent["register_rows"]:
                    dep = node_for_row(dep_rid)
                    if dep and dep != node["id"]:
                        dep_nodes.add(dep)
                        node["depends_on_register_rows"].append(dep_rid)
                for dep_gid in parent.get("unrowed_decision_gates", []):
                    dep = node_for_gate(dep_gid)
                    if dep and dep != node["id"]:
                        dep_nodes.add(dep)
                        if dep_gid not in node["depends_on_closure_gates"]:
                            node["depends_on_closure_gates"].append(dep_gid)
        if node["closure_gate"] == "review-reviewers-engaged":
            # The production path's first operator checklist step requires every review-rule
            # answer before a kit is sent. This gate closes on response files, so its executable
            # row waits on the professional-review package even though the closure graph only
            # records the downstream gold-review dependency. This is an ordering overlay, not a
            # new closure dependency or a review-rule decision.
            package = next(
                p for p in agenda["packages"] if p["id"] == "professional-review-before-kit"
            )
            for dep_rid in package["register_rows"]:
                dep = node_for_row(dep_rid)
                if dep and dep != node["id"]:
                    dep_nodes.add(dep)
                    node["depends_on_register_rows"].append(dep_rid)
            for dep_gid in package["unrowed_decision_gates"]:
                dep = node_for_gate(dep_gid)
                if dep and dep != node["id"]:
                    dep_nodes.add(dep)
                    if dep_gid not in node["depends_on_closure_gates"]:
                        node["depends_on_closure_gates"].append(dep_gid)
            node["dependency_overlays"].append(
                {
                    "dependent_gate": "review-reviewers-engaged",
                    "package": "professional-review-before-kit",
                    "basis": "data/manifests/review_production_path.json /operator_checklist/0: every listed question is answered before a kit is sent",
                    "means": "response-file closure work is ordered after the review-rule decisions; no gate text or rule is changed",
                }
            )
        node["package_dependencies"] = sorted(package_dependencies)
        node["depends_on_register_rows"] = sorted(set(node["depends_on_register_rows"]))
        node["depends_on_closure_gates"] = sorted(set(node["depends_on_closure_gates"]))
        node["evidence_required_summary"] = list(dict.fromkeys(node["evidence_required_summary"]))
        node["depends_on"] = sorted(dep_nodes)

        gid = node["closure_gate"]
        closure_consequence: dict[str, Any] = {}
        if gid is not None:
            closure_consequence = {
                "closure_gate_stays_open": gid,
                "binding_stage": node["binding_stage"],
                "needed_before_tag": node["needed_before_tag"],
                "blocks": list(node["blocks"]),
                "action_refusals": action_refusals.get(gid, []),
            }
        node["consequence_of_deferral"] = {
            "register_rows_stay_undecided": row_ids,
            "closure": closure_consequence,
            "register_row_consequences": row_consequences,
            "unrowed_gate_consequences": (
                unrowed_items[gid]["consequences_of_no_decision"] if gid in unrowed_items else {}
            ),
            "minimum_sufficient_tag_subset_membership": {
                "register_rows": sorted(set(row_ids) & tag_rows),
                "unrowed_gate": bool(gid in tag_gates),
            },
        }
        summary = []
        if gid is not None:
            summary.append(
                f"closure gate {gid} stays open at binding stage {node['binding_stage']}"
            )
            if node["blocks"]:
                summary.append("dependent gates stay blocked: " + ", ".join(node["blocks"]))
            for refusal in action_refusals.get(gid, []):
                via = f" through {refusal['via']}" if refusal["via"] else ""
                summary.append(f"{refusal['action']} remains refused as {refusal['class']}{via}")
        if row_ids:
            summary.append("register rows remain undecided: " + ", ".join(row_ids))
        for rid in row_ids:
            for item in row_consequences[rid]["machine_visible"]:
                exact = item.get("exact") or item.get("gate") or item.get("kind")
                summary.append(f"{rid}: {exact}")
            for item in row_consequences[rid]["artifact_consequences"]:
                where = item.get("path") or "committed artifact"
                pointer = item.get("pointer")
                at = f" {pointer}" if pointer else ""
                summary.append(f"{rid}: {item['what']} ({where}{at})")
        node["consequence_of_deferral_summary"] = list(dict.fromkeys(summary))

        checks = []
        if gid is not None:
            checks.append(
                {
                    "surface": "closure_matrix",
                    "artifact": "data/manifests/closure_matrix.json",
                    "selector": f"gates[id={gid}].state",
                    "observed": "open",
                    "check_command": "make closure-matrix-check",
                    "after_execution_reading": "the same selector is read again; open remains a refusal",
                }
            )
        for rid in row_ids:
            checks.append(
                {
                    "surface": "operator_decision_register",
                    "artifact": "data/manifests/operator_decision_register.json",
                    "selector": f"rows[id={rid}].decision",
                    "observed": register_rows[rid]["decision"],
                    "check_command": "make operator-decisions-check",
                    "after_execution_reading": "a non-null decision is valid only with the moved state the register check enforces",
                }
            )
        checks.append(
            {
                "surface": "operator_execution_runbook",
                "artifact": "data/manifests/operator_execution_runbook.json",
                "selector": f"closure_operator_agenda.rows[id={node['id']}]",
                "observed": "present",
                "check_command": "make operator-execution-runbook-check",
                "after_execution_reading": "the row is regenerated from the moved inputs rather than edited by hand",
            }
        )
        node["machine_checks"] = checks

    remaining = {nid: set(n["depends_on"]) for nid, n in nodes.items()}
    layers: list[list[str]] = []
    done: set[str] = set()
    while remaining:
        ready = sorted(nid for nid, deps in remaining.items() if not deps)
        if not ready:
            raise RunbookError("the unified closure/operator agenda has a dependency cycle")
        layers.append(ready)
        done.update(ready)
        remaining = {
            nid: deps - done
            for nid, deps in remaining.items()
            if nid not in ready and nid not in done
        }
    sequence = 0
    ordered = []
    for layer, ids in enumerate(layers):
        for nid in ids:
            sequence += 1
            nodes[nid]["sequence"] = sequence
            nodes[nid]["layer"] = layer
            ordered.append(nodes[nid])
    represented_rows = [rid for n in ordered for rid in n["register_rows"]]
    counts = {
        "open_closure_gates": len(open_gates),
        "open_closure_gates_needed_before_tag": closure["n_open_needed_before_tag"],
        "undecided_register_rows": register["n_undecided"],
        "unrowed_open_owner_operator_decision_gates": agenda["counts"][
            "open_decision_gates_without_register_rows"
        ],
        "unified_rows": len(ordered),
        "unified_rows_needed_before_tag_or_in_tag_decision_subset": sum(
            bool(n["needed_before_tag"] or n["tag_decision_subset"]) for n in ordered
        ),
        "represented_register_rows": len(represented_rows),
        "rows_without_exact_evidence": sum(not n["evidence_required_summary"] for n in ordered),
        "rows_without_deferral_consequence": sum(
            not n["consequence_of_deferral_summary"] for n in ordered
        ),
        "rows_without_machine_check": sum(not n["machine_checks"] for n in ordered),
    }
    return {
        "what": (
            "the unified dependency-respecting owner/operator execution agenda over every "
            "open closure gate and every undecided register row; generated and machine-checked, "
            "with exact evidence and deferral consequences carried from committed artifacts"
        ),
        "ordering_rule": (
            "dependency layers first; lexical node id inside one layer. The lexical order is "
            "deterministic executability bookkeeping, not a substantive priority, waiver or recommendation."
        ),
        "relation_to_phase_order": (
            "these rows are the canonical row-level owner/operator work agenda; the later phases "
            "group detailed commands and evidence by package and must not be read as a competing order"
        ),
        "counts": counts,
        "layers": [{"layer": n, "rows": ids} for n, ids in enumerate(layers)],
        "rows": ordered,
        "does_not_include": [
            "closed closure gates, except as satisfied dependencies already enforced by their probes or signatures",
            "register rows already decided under the register's own recording rules",
            "professional, reviewer, legal, model, probe or frozen-split evidence that does not exist",
        ],
    }


def build_manifest(root: Path) -> dict[str, Any]:
    register = load_json(root, "data/manifests/operator_decision_register.json")
    agenda = load_json(root, "data/manifests/operator_decision_agenda.json")
    closure = load_json(root, "data/manifests/closure_matrix.json")
    unified_closure_agenda = closure_operator_agenda(register, agenda, closure)
    freeze = load_json(root, "data/manifests/freeze_readiness.json")
    review = load_json(root, "data/manifests/review_operator_packet.json")
    review_path = load_json(root, "data/manifests/review_production_path.json")
    blind_minimum = load_json(root, "data/manifests/review_blind_minimum.json")
    legal_packet = load_json(root, "data/legal_archive/execution_packet.json")
    legal_ledger = load_json(root, "data/legal_archive/acquisition_ledger.json")
    answer_intake = load_json(root, "data/manifests/reviewer_answer_intake.json")
    answer_ledger = load_json(root, "data/legal_archive/answer_ledger.json")
    legal_tests = load_json(root, "data/manifests/legal_l234_prototype_tests.json")
    strict_ready = load_json(
        root, "data/manifests/strict_json_unwalked_pair_execution_readiness.json"
    )
    strict_signoff = load_json(root, "data/manifests/strict_json_signoff.json")
    strict_evidence = load_json(root, "data/manifests/strict_json_decision_evidence.json")
    strict_rehearsal = load_json(root, "data/manifests/strict_json_migration_rehearsal.json")
    parity = load_json(root, "data/signing_readers/reader_parity.json")
    h4 = load_json(root, "data/manifests/h4_signoff.json")
    h4_key = load_json(root, "data/manifests/h4_operator_key.json")
    h4_rehearsal = load_json(root, "data/manifests/h4_signoff_rehearsal.json")
    evidence_completion = load_json(root, "data/manifests/evidence_completion_matrix.json")
    operator_evidence_execution = load_json(
        root, "data/manifests/operator_evidence_execution_matrix.json"
    )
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
    base_strict_rehearsal = strict_rehearsal_state(root, strict_rehearsal)
    minimum_blind = minimum_blind_state(blind_minimum)
    validation_state = validation_receipt_state(root)
    correction_protocol_open = any(
        "correction of a recorded answer has no protocol" in x
        for x in answer_intake["known_limits"]
    )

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
            "minimum_blind_weakness": minimum_blind,
        },
        "legal_sources": {
            "ledger_records": len(legal_ledger["records"]),
            "ledger_schema_version": legal_packet["ledger"]["schema_version"],
            "answer_ledger_records": len(answer_ledger["records"]),
            "answer_intake_questions": answer_intake["index"]["n_questions"],
            "answer_intake_merit_questions": answer_intake["index"]["n_merit"],
            "answer_intake_source_questions": answer_intake["index"]["n_source"],
            "answer_intake_path_present": True,
            "answer_correction_protocol_open": correction_protocol_open,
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
            "base_rehearsal": base_strict_rehearsal,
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
            "validation_receipts": validation_state,
        },
        "evidence_completion": {
            "complete": evidence_completion["overall"]["complete"],
            "open_domains": evidence_completion["overall"]["open_domains"],
            "blocked_predicates_by_domain": evidence_completion["overall"][
                "blocked_predicates_by_domain"
            ],
            "scripted_completion_controls_held": evidence_completion[
                "n_scripted_completion_controls_held"
            ],
            "scripted_completion_controls": evidence_completion["n_scripted_completion_controls"],
            "production_evidence": evidence_completion["production_evidence"],
            "unknown_not_in_tree_blocks_completion": evidence_completion[
                "unknown_not_in_tree_blocks_completion"
            ],
        },
        "operator_evidence_execution": {
            "complete": operator_evidence_execution["overall"]["complete"],
            "open_state_matrix": operator_evidence_execution["overall"]["open_state_matrix"],
            "n_open_asks": operator_evidence_execution["overall"]["n_asks"],
            "counts_by_track": operator_evidence_execution["overall"]["counts_by_track"],
            "production_evidence": operator_evidence_execution["production_evidence"],
            "decides_nothing": operator_evidence_execution["decides_nothing"],
            "authorizes_nothing": operator_evidence_execution["authorizes_nothing"],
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

    review_state_paths = [
        {
            "path": row["path"],
            "role": row["role"],
            "exists_today": row["exists_today"],
        }
        for row in review["file_set"]["review_state_paths"]
    ]
    legal_record_patterns = list(dict.fromkeys(r["record_path_pattern"] for r in legal_targets))
    strict_unrun_pairs = [
        row["pair"]
        for row in strict_ready["pair_selection_matrix"]
        if row["evidence_state_today"] == "not_run"
    ]
    h4_missing = h4_rehearsal["what_a_signature_would_rest_on_that_the_tree_does_not_hold"]
    attestation_paths = {
        "reading_rule": (
            "Only unresolved work appears as an active path. Completed packets, rehearsals and intake machinery "
            "are named under not_reopened so a stale request for them is not repeated; none of those completed "
            "controls is production evidence, a professional answer, a legal conclusion or a signature."
        ),
        "not_reopened": [
            {
                "item": "professional-review packet machinery",
                "state": review["evidence_status"],
                "evidence": "data/manifests/review_operator_packet.json",
                "why_not_an_open_work_item": "the executable packet and scripted controls exist; the missing part is the operator decisions and the blind review itself",
            },
            {
                "item": "legal professional answer intake machinery",
                "state": "present with an empty answer ledger",
                "evidence": "data/manifests/reviewer_answer_intake.json and data/legal_archive/answer_ledger.json",
                "why_not_an_open_work_item": "the schema, channel-separation refusals, consequence engine and answer sheet exist; the missing part is professional evidence and the correction-protocol decision",
            },
            {
                "item": "base strict-json migration rehearsal",
                "state": f"{base_strict_rehearsal['scenarios_held']} of {base_strict_rehearsal['scenarios_recorded']} recorded scenarios held; bound file hashes match the tree: {base_strict_rehearsal['bound_file_hashes_match_tree']}",
                "evidence": base_strict_rehearsal["artifact"],
                "why_not_an_open_work_item": "the completed rehearsal is not repeated as a stale item; it does not cover the unwalked-pair matrix or sign any policy",
            },
            {
                "item": "H4 rehearsal and forgery controls",
                "state": f"expectations held: {h4_rehearsal['every_expectation_holds']}",
                "evidence": "data/manifests/h4_signoff_rehearsal.json",
                "why_not_an_open_work_item": "the rehearsal uses a key the gate refuses by name; the missing part is the operator key, choice, line and attestation",
            },
            {
                "item": "H4 signing-reader repair",
                "state": "applied in DECISIONS.md D181",
                "evidence": "data/signing_readers/reader_parity.json",
                "why_not_an_open_work_item": "the applied H4 repair is not reopened; the separate strict and authorization prototype patches remain unapplied decisions",
            },
        ],
        "active_paths": [
            {
                "id": "professional-review-attestation",
                "owner": "operator and two blind independent professionals",
                "current_state": {
                    "stage": review["tree_today"]["review_stage"],
                    "production_verdict": review["tree_today"]["production_verdict"],
                    "evidence_status": review["evidence_status"],
                    "responses_present": review["tree_today"]["responses_present"],
                },
                "unresolved_decisions": [x["id"] for x in review_path["operator_decisions_open"]],
                "minimum_blind_weakness": minimum_blind,
                "missing_evidence_now": [
                    "operator answers to every listed review-rule question, including the minimum-blind weakness",
                    "two byte-identical blind response files imported before gold is shown",
                    "the operator's external record of who was engaged and two REVIEW-INTAKE lines written by the operator",
                    "the unblinded adjudication worksheet and the scorer-built report",
                ],
                "attestation_surface": review_state_paths
                + [
                    {
                        "path": "DECISIONS.md REVIEW-INTAKE lines",
                        "role": "operator-written binding of response bytes, kit archive and sending commit; a wrong line is withdrawn and replaced, never edited",
                        "exists_today": False,
                    },
                    {
                        "path": "outside-repository engagement record",
                        "role": "the operator's evidence of who each professional is; checked by nothing in the tree",
                        "exists_today": False,
                    },
                ],
                "does_not_count": [
                    "review dry-runs, plantings, blind-minimum scripted scenarios or packet fixed points",
                    "a passing registered gate by itself when unblinded resolution supplied the clearance",
                    "a pseudonym or response-file self-declaration as proof of professional identity",
                ],
            },
            {
                "id": "legal-source-and-professional-answer-attestation",
                "owner": "owner/operator, the acquisition operator under S2, and the tax professional",
                "current_state": {
                    "acquisition_ledger_records": len(legal_ledger["records"]),
                    "answer_ledger_records": len(answer_ledger["records"]),
                    "answer_intake_questions": answer_intake["index"]["n_questions"],
                    "legal_register_rows_undecided": legal_rows,
                    "correction_protocol_open": correction_protocol_open,
                },
                "unresolved_decisions": legal_rows
                + ["the unrowed correction protocol for a recorded professional answer"],
                "missing_evidence_now": [
                    "a dated S2 acquisition entry before any fetch",
                    "first-pass and distinct-day recheck records for the committed targets that the chosen policy relies on",
                    "professional answers transcribed into the answer ledger under a dated intake entry",
                    "owner/operator L2, L3 and L4 policy entries with their closure signing lines and any engine/corpus/proof consequences",
                ],
                "attestation_surface": [
                    {
                        "path": "data/legal_archive/acquisition_ledger.json",
                        "role": "schema-versioned provenance records; raw response bodies are never committed",
                        "exists_today": True,
                    },
                    {
                        "path": "data/legal_archive/answer_ledger.json",
                        "role": "one strict record per professional answer, written by the operator from the filled sheet; never the decision itself",
                        "exists_today": True,
                    },
                    {
                        "path": "DECISIONS.md legal-policy entries and closure signing lines",
                        "role": "the owner/operator decision that evidence can inform but never becomes by itself",
                        "exists_today": False,
                    },
                ]
                + [
                    {
                        "path": pattern,
                        "role": "committed token-stripped xz page named by an acquisition-ledger record",
                        "exists_today": False,
                    }
                    for pattern in legal_record_patterns
                ],
                "does_not_count": [
                    "a question sheet, prototype patch or consequence matrix as a professional answer",
                    "a fetched page as corpus text, legal advice or a chosen policy",
                    "an answer record that names the blind review channel",
                ],
            },
            {
                "id": "strict-parsing-pair-and-signoff-attestation",
                "owner": "operator, with session execution only after the entries the protocol requires",
                "current_state": {
                    "signoff_status": strict_signoff["status"],
                    "readiness_state": strict_ready["readiness_state"],
                    "ready_to_execute": strict_ready["ready_to_execute"],
                    "base_rehearsal": base_strict_rehearsal,
                    "unrun_pair_rows": strict_unrun_pairs,
                },
                "unresolved_decisions": strict_rows
                + [
                    "which pair is selected for evidence production",
                    "whether and how the harness is migrated for missing scenarios",
                    "the operator's second-machine ruling",
                ],
                "missing_evidence_now": [
                    "explicit operator answers to both strict-parsing choice rows",
                    "for a chosen pair without adequate walked evidence, the harness migration and the four durable runs of the unwalked-pair protocol",
                    "cross-run collection, restoration byte comparison and evaluation of every protocol condition",
                    "strict_json_signoff.json filled by its own tool and the operator's SIGNS-STRICT-JSON line",
                ],
                "attestation_surface": [
                    {
                        "path": strict_ready["durable_log_layout"]["root"],
                        "role": "durable context, preflight, dry-run, rehearsal, archive and matrix records outside the repository",
                        "exists_today": False,
                    },
                    {
                        "path": strict_ready["durable_log_layout"]["matrix_files"][1],
                        "role": "collected evidence assessment; it reports unevaluated conditions and never marks a pair signable by itself",
                        "exists_today": False,
                    },
                    {
                        "path": "data/manifests/strict_json_signoff.json",
                        "role": "the strict-parsing signoff record held to parsers, packet, rehearsal and signing line",
                        "exists_today": True,
                    },
                    {
                        "path": "DECISIONS.md SIGNS-STRICT-JSON line",
                        "role": "the operator's own signing line for both strict choices together",
                        "exists_today": False,
                    },
                ],
                "does_not_count": [
                    "the completed base rehearsal as evidence for a pair no scenario walks",
                    "walking a pair as adoption of either policy",
                    "archived harness facts alone when protocol conditions remain unevaluated",
                ],
            },
            {
                "id": "loss-h4-attestation",
                "owner": "operator only for the key, line, attestation and choices",
                "current_state": {
                    "loss_register_rows_undecided": loss_rows,
                    "h4_signoff_status": h4["status"],
                    "h4_operator_key_status": h4_key["status"],
                    "matrix_rows_are_scripted": h4_missing[
                        "every_row_of_the_matrix_and_the_packet_is_scripted"
                    ],
                    "model_selective_prediction_figure_exists": h4_missing[
                        "a_model_has_a_selective_prediction_figure"
                    ],
                },
                "unresolved_decisions": loss_rows
                + [
                    "the four H4 reading levels and the confidence-control disposition",
                    "the unrowed engineering gate that a command writes the H4 reading from committed rows with a replay rule",
                ],
                "missing_evidence_now": [
                    "a dated operator entry answering every loss-profile row, with source or convention wording and follower rebuilds",
                    "an enrolled ssh-ed25519 operator key whose fingerprint is printed in a dated entry",
                    "a signed H4 record bound to matrix, packet and pre-registration wording, plus the operator's SIGNS-H4-READING line",
                    "the operator's OpenSSH attestation of the record payload and the person-run anchor check at the tag",
                ],
                "attestation_surface": [
                    {
                        "path": "data/manifests/h4_operator_key.json",
                        "role": "the operator-key enrollment record; currently committed not_enrolled",
                        "exists_today": True,
                    },
                    {
                        "path": "data/manifests/h4_signoff.json",
                        "role": "the H4 signoff record that would carry choices, consequences, binding hashes and attestation; currently unsigned",
                        "exists_today": True,
                    },
                    {
                        "path": "DECISIONS.md SIGNS-H4-READING line and key-enrollment fingerprint entry",
                        "role": "the operator's own dated attestation path on the rendered page",
                        "exists_today": False,
                    },
                    {
                        "path": "attestation.signature inside data/manifests/h4_signoff.json",
                        "role": "OpenSSH signature of the canonical record payload under the enrolled key",
                        "exists_today": False,
                    },
                ],
                "does_not_count": [
                    "the rehearsal key or any rehearsed scratch signature",
                    "scripted matrix rows as model evidence",
                    "the offline gate as proof of whose key it is without the separate anchor check",
                ],
            },
        ],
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
                "the answer-intake path exists but its ledger is empty and its correction protocol is an open operator question",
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
                "committed answer-ledger records in the schema of data/legal_archive/answer_ledger.json, transcribed by the operator under a dated entry",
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
                "the committed validation receipts are commit-scoped ancestor evidence; exact final-head validation cannot come from a receipt inside the commit it certifies and remains downstream evidence",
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
        "schema_version": "1.1.0",
        "what": (
            "Dependency-correct execution runbook consolidating the committed professional-review, "
            "legal-source, strict-parsing, signing-reader, H4, loss-profile, push-gate/merge-chain "
            "policy, paper-choice and owner/operator packages, plus the unified machine-checked closure/operator "
            "execution agenda. It reads committed artifacts, binds them by SHA-256, and decides nothing."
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
        "attestation_paths": attestation_paths,
        "closure_operator_agenda": unified_closure_agenda,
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
            "cross_domain_completion": "docs/EVIDENCE_COMPLETION_MATRIX.md",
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
                [
                    "cross-domain evidence completion",
                    f"complete `{c['evidence_completion']['complete']}`; controls {c['evidence_completion']['scripted_completion_controls_held']}/{c['evidence_completion']['scripted_completion_controls']} held",
                    "; ".join(c["evidence_completion"]["open_domains"]),
                ],
            ],
        )
    )
    lines.append("")
    lines.append("## Owner-readable attestation paths")
    lines.append("")
    lines.append(m["attestation_paths"]["reading_rule"])
    lines.append("")
    lines.append("### Completed or machinery-only items not carried forward as work")
    lines.append("")
    lines.extend(
        _table(
            ["Item", "Current state", "Evidence", "Why it is not reopened"],
            [
                [x["item"], x["state"], f"`{x['evidence']}`", x["why_not_an_open_work_item"]]
                for x in m["attestation_paths"]["not_reopened"]
            ],
        )
    )
    lines.append("")
    lines.append("### Active unresolved paths")
    lines.append("")
    lines.extend(
        _table(
            [
                "Path",
                "Owner",
                "Unresolved decisions",
                "Evidence still missing",
                "Attestation surface",
            ],
            [
                [
                    f"`{x['id']}`",
                    x["owner"],
                    "<br>".join(x["unresolved_decisions"]),
                    "<br>".join(x["missing_evidence_now"]),
                    "<br>".join(f"`{r['path']}`" for r in x["attestation_surface"]),
                ]
                for x in m["attestation_paths"]["active_paths"]
            ],
        )
    )
    for x in m["attestation_paths"]["active_paths"]:
        lines.append("")
        lines.append(f"#### `{x['id']}`")
        lines.append("")
        lines.append("- Current state:")
        for key, value in x["current_state"].items():
            if isinstance(value, (list, dict)):
                rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
            else:
                rendered = str(value)
            lines.append(f"  - {key}: `{rendered}`")
        if x.get("minimum_blind_weakness"):
            mb = x["minimum_blind_weakness"]
            lines.append(
                "- Minimum-blind weakness: scenario "
                f"`{mb['scenario']}` has registered gate_passed `{mb['registered_gate_passed']}`; "
                f"random items cleared by resolution `{mb['random_cleared_by_resolution']}` of `{mb['random_items']}`. "
                "Candidate rules are controls only and no rule is registered or decided."
            )
        lines.append("- Does not count:")
        for item in x["does_not_count"]:
            lines.append(f"  - {item}")
        lines.append("- Attestation/evidence paths:")
        lines.extend(
            _table(
                ["Path or line", "Role", "Exists today"],
                [
                    [f"`{r['path']}`", r["role"], str(r["exists_today"]).lower()]
                    for r in x["attestation_surface"]
                ],
            )
        )
    lines.append("")
    lines.append("## Machine-checked closure/operator agenda")
    lines.append("")
    ua = m["closure_operator_agenda"]
    uc = ua["counts"]
    lines.append(ua["what"].capitalize() + ".")
    lines.append("")
    lines.append(f"Ordering rule: {ua['ordering_rule']}")
    lines.append("")
    lines.append(f"Relation to the package phases below: {ua['relation_to_phase_order']}.")
    lines.append("")
    lines.extend(
        _table(
            ["Measure", "Rows"],
            [
                ["open closure gates", str(uc["open_closure_gates"])],
                [
                    "open closure gates needed before the tag",
                    str(uc["open_closure_gates_needed_before_tag"]),
                ],
                ["undecided register rows", str(uc["undecided_register_rows"])],
                [
                    "unrowed open owner/operator decision gates",
                    str(uc["unrowed_open_owner_operator_decision_gates"]),
                ],
                ["unified executable rows", str(uc["unified_rows"])],
                ["rows missing exact evidence", str(uc["rows_without_exact_evidence"])],
                [
                    "rows missing a deferral consequence",
                    str(uc["rows_without_deferral_consequence"]),
                ],
                ["rows missing a machine check", str(uc["rows_without_machine_check"])],
            ],
        )
    )
    lines.append("")
    lines.extend(
        _table(
            [
                "Seq",
                "Layer",
                "Executable row",
                "Actor",
                "Stage/relevance",
                "Depends on",
                "Workable now",
            ],
            [
                [
                    str(r["sequence"]),
                    str(r["layer"]),
                    f"`{r['id']}`",
                    r["actor"],
                    f"{r['binding_stage']}; before-tag `{str(r['needed_before_tag']).lower()}`; tag subset `{str(r['tag_decision_subset']).lower()}`",
                    "<br>".join(f"`{d}`" for d in r["depends_on"]) or "—",
                    str(r["workable_now"]).lower(),
                ]
                for r in ua["rows"]
            ],
        )
    )
    for layer in ua["layers"]:
        lines.append("")
        lines.append(f"### Dependency layer {layer['layer']}")
        for row_id in layer["rows"]:
            r = next(x for x in ua["rows"] if x["id"] == row_id)
            lines.append("")
            lines.append(f"#### {r['sequence']}. `{r['id']}`")
            lines.append("")
            lines.append(f"- Open work requirement — {r['title']}")
            lines.append(f"- Actor/owner: {r['actor']}; kind `{r['kind']}`.")
            if r["closure_gate"]:
                lines.append(f"- Closure gate: `{r['closure_gate']}`; next step: {r['next_step']}")
            else:
                lines.append(
                    f"- Closure gate: none; {r.get('no_gate_because') or 'the register row is still a decision work item'}"
                )
            if r["register_rows"]:
                lines.append(
                    "- Register rows decided or evidenced together here: "
                    + ", ".join(f"`{x}`" for x in r["register_rows"])
                    + "."
                )
            if r["unrowed_decision_gate"]:
                lines.append(
                    "- This is one of the open owner/operator closure decision gates with no register row."
                )
            if r["depends_on"]:
                lines.append(
                    "- Must come after: " + ", ".join(f"`{x}`" for x in r["depends_on"]) + "."
                )
            else:
                lines.append("- Must come after: nothing in the open work graph.")
            lines.append("- Exact evidence required:")
            for item in r["evidence_required_summary"]:
                lines.append(f"  - {item}")
            if r["package_evidence_context"]:
                lines.append(
                    "- Package evidence context, not automatically a prerequisite of this row:"
                )
                for pid, items in r["package_evidence_context"].items():
                    for item in items:
                        lines.append(f"  - package `{pid}`: {item}")
            lines.append("- Consequence of deferral:")
            for item in r["consequence_of_deferral_summary"]:
                lines.append(f"  - {item}")
            lines.append("- Machine-checked rows/surfaces:")
            for check in r["machine_checks"]:
                lines.append(
                    f"  - `{check['artifact']}` selector `{check['selector']}`; check `{check['check_command']}`; {check['after_execution_reading']}"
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
        "The wave-9 packages, closure matrix and owner/operator decision artifacts already contain "
        "detailed commands, controls, evidence requirements and gate states. This document orders "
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
