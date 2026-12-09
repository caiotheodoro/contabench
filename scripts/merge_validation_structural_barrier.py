#!/usr/bin/env python3
"""Owner/operator packet for the recursive merge-validation barrier (DECISIONS.md D208).

The wave-9 intermediate merge heads remain ``not_validated``. D196 already proved, statically,
why an exact green receipt is unavailable for those commits under the recursive decision-scope
follower. This script turns that open owner/operator question into a controlled packet without
choosing an answer.

It also implements the admission rules for a *supplementary* merge-validation record. Such a
record may preserve exact receipts, lane-run context, segmented diagnostics and the structural
barrier. It may not promote any of them into ``make validate`` evidence, may not call the chain
strongly bisectable, and may not rewrite a red receipt or state. Nothing here runs validation,
rewrites history, changes the push gate, or weakens the exit condition.

    merge_validation_structural_barrier.py           compare the committed artifact and block
    merge_validation_structural_barrier.py --write   write both

Standard library only. No model call, no network, no probe, and no ``test_frozen`` item.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "contabench.merge_validation_structural_barrier_packet.v1"
SUPPLEMENT_SCHEMA = "contabench.merge_validation_supplementary.v1"
BACKFILL_REL = "data/integration/merge_validation_backfill/wave9-integrated.json"
MERGE_VALIDATION_REL = "data/integration/merge_validation/wave9-integrated.json"
RECEIPT_DIR_REL = "data/integration/validate_receipts"
OUT_REL = "data/integration/merge_validation_structural_barrier/wave9-integrated.json"
DOC_REL = "docs/MERGE_VALIDATION_STRUCTURAL_BARRIER.md"
CONTROLS_REL = "data/integration/controls.json"
PUSH_GATE_REL = "data/integration/push_gate.json"
POLICY_STATE_REL = "data/integration/push_gate_merge_chain_policy_state.json"
BEGIN = "<!-- BEGIN GENERATED: merge_validation_structural_barrier -->"
END = "<!-- END GENERATED: merge_validation_structural_barrier -->"

INPUT_RELS = (
    BACKFILL_REL,
    MERGE_VALIDATION_REL,
    CONTROLS_REL,
    PUSH_GATE_REL,
    POLICY_STATE_REL,
    "DECISIONS.md",
    "Makefile",
    "scripts/decision_scope.py",
    "scripts/integration_gate.py",
    "scripts/validation_receipt_shape.py",
    "scripts/merge_validation_backfill.py",
    "scripts/merge_validation_structural_barrier.py",
    "tests/test_decision_scope.py",
)

CONTEXT_ONLY_KINDS = {
    "lane_tip_hosted_run",
    "descendant_hosted_or_local_run",
    "focused_tests",
    "segmented_validate",
    "static_generated_follower_fact",
}
EXACT_KIND = "exact_validate_receipt"


def read_json(repo: Path, rel: str) -> dict[str, Any]:
    return json.loads((repo / rel).read_text(encoding="utf-8"))


def render_json(doc: Any) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def sha256_file(repo: Path, rel: str) -> str:
    return hashlib.sha256((repo / rel).read_bytes()).hexdigest()


def validate_recipe(makefile: str) -> list[str]:
    lines: list[str] = []
    in_validate = False
    for line in makefile.splitlines():
        if re.match(r"^validate:(?!=)", line):
            in_validate = True
            continue
        if in_validate and line and not line.startswith(("\t", " ", "#")):
            break
        if in_validate:
            lines.append(line)
    return lines


def source_rows(backfill: dict[str, Any]) -> list[dict[str, Any]]:
    """The merge facts a supplementary record must carry forward unchanged."""
    rows = []
    for row in backfill["rows"]:
        rows.append(
            {
                "commit": row["commit"],
                "tree": row["tree"],
                "merge_validation": copy.deepcopy(row["merge_validation"]),
                "structural_exact_green_bar": row["recursive_generated_follower"][
                    "exact_green_validate_is_structurally_unavailable"
                ],
                "lane_hosted_observations_merged_by_ancestry": copy.deepcopy(
                    row["lane_hosted_observations_merged_by_ancestry"]
                ),
                "supplementary_evidence": [],
            }
        )
    return rows


def exact_receipt_reference(repo: Path, row: dict[str, Any]) -> dict[str, Any] | None:
    """The hash-bound reference of a committed exact receipt for one merge row, if one exists.

    The reference is not the receipt and does not re-validate it. Consistency here is limited to
    identity fields; the merge-validation reader remains responsible for receipt semantics.
    """
    commit = row["commit"]
    rel = f"{RECEIPT_DIR_REL}/{commit}.json"
    path = repo / rel
    if not path.exists():
        return None
    raw = path.read_bytes()
    consistency: list[str] = []
    try:
        receipt = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        receipt = {}
        consistency.append("not readable JSON")
    if receipt.get("schema") != "contabench.validate_receipt.v1":
        consistency.append("schema is not contabench.validate_receipt.v1")
    if receipt.get("commit") != commit:
        consistency.append("receipt commit is not the merge commit")
    if receipt.get("tree") != row["tree"]:
        consistency.append("receipt tree is not the merge tree")
    if receipt.get("command") != "make validate":
        consistency.append("receipt command is not make validate")
    if not isinstance(receipt.get("rc"), int):
        consistency.append("receipt rc is not an integer")
    valid = not consistency
    rc = receipt.get("rc")
    return {
        "kind": EXACT_KIND,
        "claimed_as": "exact_merge_head_evidence" if valid else "invalid_exact_receipt",
        "outcome": ("green" if rc == 0 else "failed") if valid else "invalid",
        "receipt_path": rel,
        "receipt_sha256": hashlib.sha256(raw).hexdigest(),
        "rc": rc,
        "identity_consistency_problems": consistency,
    }


def supplementary_record_document(
    backfill: dict[str, Any], rows: list[dict[str, Any]]
) -> dict[str, Any]:
    summary = backfill["summary"]
    return {
        "schema": SUPPLEMENT_SCHEMA,
        "record_name": backfill["name"],
        "evidence_class": "supplementary_not_validation",
        "source_backfill_artifact": BACKFILL_REL,
        "claims": {
            "is_make_validate_evidence": False,
            "validates_any_merge_head": False,
            "changes_make_validate": False,
            "changes_push_gate": False,
            "validation_semantics_changed": False,
            "strongly_bisectable": bool(summary["strongly_bisectable_under_merge_validation"]),
        },
        "preserved_red_history": {
            "lane_hosted_observations_merged_by_ancestry": summary[
                "lane_hosted_observations_merged_by_ancestry"
            ],
            "lane_hosted_observations_not_green": summary["lane_hosted_observations_not_green"],
            "integration_line_observations_after_chain_head": copy.deepcopy(
                backfill["integration_line_observations_after_chain_head"]
            ),
        },
        "rows": rows,
    }


def empty_supplementary_record(backfill: dict[str, Any]) -> dict[str, Any]:
    """A control baseline with the source states and red context but no evidence items."""
    return supplementary_record_document(backfill, source_rows(backfill))


def controlled_supplementary_record(repo: Path, backfill: dict[str, Any]) -> dict[str, Any]:
    """The supplement this tree gives: exact states, red context and exact receipt references."""
    rows = source_rows(backfill)
    for row in rows:
        reference = exact_receipt_reference(repo, row)
        if reference is not None:
            row["supplementary_evidence"].append(reference)
    return supplementary_record_document(backfill, rows)


def admission_problems(supplement: dict[str, Any], backfill: dict[str, Any]) -> list[str]:
    """Refuse every promotion a supplementary record is not allowed to make."""
    problems: list[str] = []
    if supplement.get("schema") != SUPPLEMENT_SCHEMA:
        problems.append("schema is not the supplementary-record schema")
    if supplement.get("record_name") != backfill.get("name"):
        problems.append("record_name is not the source backfill record")
    if supplement.get("evidence_class") != "supplementary_not_validation":
        problems.append("evidence_class is not supplementary_not_validation")
    claims = supplement.get("claims", {})
    for key in (
        "is_make_validate_evidence",
        "validates_any_merge_head",
        "changes_make_validate",
        "changes_push_gate",
        "validation_semantics_changed",
    ):
        if claims.get(key) is not False:
            problems.append(f"claims.{key} is not false")
    if claims.get("strongly_bisectable") is not bool(
        backfill["summary"]["strongly_bisectable_under_merge_validation"]
    ):
        problems.append("claims.strongly_bisectable does not repeat the source record")

    source_by_commit = {row["commit"]: row for row in source_rows(backfill)}
    rows = supplement.get("rows", [])
    if not isinstance(rows, list):
        return problems + ["rows is not a list"]
    if [row.get("commit") for row in rows] != list(source_by_commit):
        problems.append("rows are not exactly the source merge rows in source order")
    for row in rows if isinstance(rows, list) else []:
        commit = row.get("commit")
        source = source_by_commit.get(commit)
        if source is None:
            continue
        if row.get("merge_validation") != source["merge_validation"]:
            problems.append(f"{commit}: merge_validation state or receipt was rewritten")
        if row.get("structural_exact_green_bar") != source["structural_exact_green_bar"]:
            problems.append(f"{commit}: the structural barrier fact was rewritten")
        if (
            row.get("lane_hosted_observations_merged_by_ancestry")
            != source["lane_hosted_observations_merged_by_ancestry"]
        ):
            problems.append(f"{commit}: lane red-history context was rewritten")
        evidence = row.get("supplementary_evidence", [])
        if not isinstance(evidence, list):
            problems.append(f"{commit}: supplementary_evidence is not a list")
            continue
        for item in evidence:
            kind = item.get("kind")
            claimed_as = item.get("claimed_as")
            if kind in CONTEXT_ONLY_KINDS and claimed_as != "context_only":
                problems.append(f"{commit}: {kind} is claimed as {claimed_as!r}, not context_only")
            elif kind == EXACT_KIND:
                if claimed_as not in ("exact_merge_head_evidence", "invalid_exact_receipt"):
                    problems.append(
                        f"{commit}: an exact receipt has impermissible claim {claimed_as!r}"
                    )
                for field in ("receipt_path", "receipt_sha256", "rc"):
                    if item.get(field) in (None, ""):
                        problems.append(f"{commit}: an exact receipt reference lacks {field}")
                expected_path = f"data/integration/validate_receipts/{commit}.json"
                if item.get("receipt_path") not in (None, "", expected_path):
                    problems.append(
                        f"{commit}: an exact receipt reference is not the commit-implied path"
                    )
                if not re.fullmatch(r"[0-9a-f]{64}", str(item.get("receipt_sha256", ""))):
                    problems.append(
                        f"{commit}: an exact receipt reference hash is not lowercase sha256 hex"
                    )
                outcome = item.get("outcome")
                if outcome not in ("green", "failed", "invalid"):
                    problems.append(
                        f"{commit}: an exact receipt outcome is not green/failed/invalid"
                    )
                if outcome == "failed" and item.get("rc") == 0:
                    problems.append(f"{commit}: a failed exact receipt was rewritten to rc 0")
                if outcome == "green" and item.get("rc") != 0:
                    problems.append(f"{commit}: a green exact receipt does not have rc 0")
                consistency = item.get("identity_consistency_problems", [])
                if outcome == "invalid":
                    if claimed_as != "invalid_exact_receipt":
                        problems.append(
                            f"{commit}: an invalid exact receipt is claimed as valid evidence"
                        )
                    if not consistency:
                        problems.append(
                            f"{commit}: an invalid exact receipt names no consistency problem"
                        )
                elif claimed_as == "exact_merge_head_evidence" and consistency:
                    problems.append(
                        f"{commit}: a valid exact receipt claim carries consistency problems"
                    )
            elif kind is not None:
                problems.append(f"{commit}: unknown supplementary evidence kind {kind!r}")
    return sorted(set(problems))


def control_cases(backfill: dict[str, Any]) -> list[dict[str, Any]]:
    """Planted admissions. A control passes exactly when the forbidden promotion is refused."""
    valid = empty_supplementary_record(backfill)
    first = valid["rows"][0]["commit"]

    def mutated(name: str, change: Any) -> dict[str, Any]:
        doc = copy.deepcopy(valid)
        change(doc)
        found = admission_problems(doc, backfill)
        return {
            "id": name,
            "admitted": not found,
            "refusals": found,
            "expected": "admitted" if name == "empty_supplement_is_admitted" else "refused",
            "held": (not found) if name == "empty_supplement_is_admitted" else bool(found),
        }

    def lane_promotion(doc: dict[str, Any]) -> None:
        doc["rows"][0]["supplementary_evidence"].append(
            {"kind": "lane_tip_hosted_run", "claimed_as": "exact_merge_head_evidence"}
        )

    def descendant_promotion(doc: dict[str, Any]) -> None:
        doc["rows"][0]["supplementary_evidence"].append(
            {"kind": "descendant_hosted_or_local_run", "claimed_as": "exact_merge_head_evidence"}
        )

    def segmented_promotion(doc: dict[str, Any]) -> None:
        doc["rows"][0]["supplementary_evidence"].append(
            {"kind": "segmented_validate", "claimed_as": "exact_merge_head_evidence"}
        )

    def strong_claim(doc: dict[str, Any]) -> None:
        doc["claims"]["strongly_bisectable"] = True

    def validate_claim(doc: dict[str, Any]) -> None:
        doc["claims"]["is_make_validate_evidence"] = True

    def rewritten_state(doc: dict[str, Any]) -> None:
        doc["rows"][0]["merge_validation"]["state"] = "validated"

    def bad_failed_receipt(doc: dict[str, Any]) -> None:
        doc["rows"][0]["supplementary_evidence"].append(
            {
                "kind": EXACT_KIND,
                "claimed_as": "exact_merge_head_evidence",
                "outcome": "failed",
                "receipt_path": "data/integration/validate_receipts/x.json",
                "receipt_sha256": "0" * 64,
                "rc": 0,
            }
        )

    def exact_failed_receipt(doc: dict[str, Any]) -> None:
        doc["rows"][0]["supplementary_evidence"].append(
            {
                "kind": EXACT_KIND,
                "claimed_as": "exact_merge_head_evidence",
                "outcome": "failed",
                "receipt_path": f"data/integration/validate_receipts/{first}.json",
                "receipt_sha256": "0" * 64,
                "rc": 1,
            }
        )

    def invalid_receipt_misclaimed(doc: dict[str, Any]) -> None:
        doc["rows"][0]["supplementary_evidence"].append(
            {
                "kind": EXACT_KIND,
                "claimed_as": "exact_merge_head_evidence",
                "outcome": "invalid",
                "receipt_path": f"data/integration/validate_receipts/{first}.json",
                "receipt_sha256": "0" * 64,
                "rc": 1,
                "identity_consistency_problems": ["receipt commit is not the merge commit"],
            }
        )

    cases = [
        mutated("empty_supplement_is_admitted", lambda doc: None),
        mutated("lane_tip_success_cannot_validate_a_merge", lane_promotion),
        mutated("descendant_green_cannot_validate_a_merge", descendant_promotion),
        mutated("segmented_validate_cannot_be_a_validate_receipt", segmented_promotion),
        mutated("supplement_cannot_claim_strong_bisectability", strong_claim),
        mutated("supplement_cannot_claim_to_be_make_validate", validate_claim),
        mutated("merge_state_cannot_be_rewritten", rewritten_state),
        mutated("failed_exact_receipt_cannot_have_rc_zero", bad_failed_receipt),
        mutated("invalid_exact_receipt_cannot_be_claimed_as_valid", invalid_receipt_misclaimed),
        mutated("a_hash_bound_failed_exact_receipt_reference_is_admissible", exact_failed_receipt),
    ]
    # The last planted row is substantively acceptable evidence, but it is not merge-green evidence.
    # It is nevertheless admitted only as a receipt reference; the top-level claims remain false.
    cases[-1]["expected"] = "admitted"
    cases[-1]["held"] = not cases[-1]["refusals"]
    return cases


PUSH_GATE_REHEARSAL_CASES = {
    "the hook is not installed in a new clone": (
        "installation is machine-local; the repository file alone installs nothing"
    ),
    "install-hook writes it": "the owner-visible install command can install the hook in a clone",
    "install-hook leaves another hook as it is": "installation does not overwrite an unrelated hook",
    "git push of an unvalidated head to a gated ref is refused by the hook": (
        "an installed hook refuses a gated push with no exact green head receipt"
    ),
    "git push of the same head to a lane branch goes through": (
        "the rehearsal does not widen the gate to lane branches"
    ),
    "git push goes through once the head has its receipt": (
        "the rehearsed refusal is evidence-specific, not a blanket push ban"
    ),
    "git push --no-verify goes past the hook (a limit, kept in view)": (
        "the local hook is not server-side enforcement and leaves no bypass record"
    ),
    "a validated head is still refused while a merge of its chain has no receipt": (
        "the merge-chain rule refuses unvalidated first-parent merges"
    ),
    "the gated ref is let through once the head and every merge have receipts": (
        "faithful merge receipts, green or red, are the controlled merge-chain evidence unit"
    ),
    "a committed merge receipt is read when its local receipt file is absent": (
        "a descendant can carry exact merge receipts so a fresh clone is not tied to one machine"
    ),
}

PUSH_GATE_POLICY_OPTIONS = [
    {
        "id": "require_local_hook_installation_in_integration_clones",
        "status": "open_owner_or_operator_decision",
        "choice_required": True,
        "what_it_does": (
            "Make `make push-gate-install` a required local setup step in every clone used for "
            "integration pushes, with `make push-gate-status` recorded in the operator procedure."
        ),
        "what_it_preserves": [
            "the exact-head green receipt rule",
            "the exact-merge receipt rule",
            "the visibility of the local-hook limitation",
        ],
        "what_it_cannot_do": [
            "prove pushes made before installation complied",
            "stop or record `git push --no-verify`",
            "enforce anything on a clone where the operator did not install the hook",
        ],
        "decision_needs": [
            "a dated owner/operator entry naming this policy and the procedure text it changes",
            "a statement that installation is a local control, never validation evidence by itself",
        ],
    },
    {
        "id": "keep_local_hook_optional_and_disclose_unproven_pushes",
        "status": "open_owner_or_operator_decision",
        "choice_required": True,
        "what_it_does": (
            "Leave installation voluntary and continue to disclose that a pushed branch is not "
            "proof of push-gate compliance unless exact receipts and installation state are shown."
        ),
        "what_it_preserves": ["the current validation semantics and the existing local tool"],
        "what_it_cannot_do": [
            "prevent another unvalidated gated push",
            "turn an uninstalled hook into evidence of compliance",
        ],
        "decision_needs": [
            "a dated owner/operator entry that consciously accepts this weaker operational control"
        ],
    },
    {
        "id": "require_local_installation_and_seek_hosted_enforcement",
        "status": "open_owner_decision_with_infrastructure_outside_this_repository",
        "choice_required": True,
        "what_it_does": (
            "Require the local hook where integrations are made and separately ask the owner for "
            "hosted branch protection or a server-side/CI rule that reads the same records."
        ),
        "what_it_preserves": [
            "local operator feedback before a push",
            "the possibility of enforcement that does not depend on one clone",
        ],
        "what_it_cannot_do": [
            "be implemented by this repository alone",
            "use credentials or change GitHub settings without the owner",
            "retroactively validate the wave-9 or wave-11 chains",
        ],
        "decision_needs": [
            "an owner decision because repository/hosting settings are outside this tree",
            "an exact hosted rule design that does not call red history green",
        ],
    },
]

PUSH_GATE_REJECTED_OPTIONS = [
    {
        "id": "claim_gate_compliance_because_the_script_or_configuration_is_committed",
        "why_rejected": (
            "A committed hook installer is not an installed hook, and a push is not evidence "
            "that a local optional hook ran."
        ),
    },
    {
        "id": "install_hooks_in_other_clones_without_authorization",
        "why_rejected": (
            "The mechanism is machine-local by design. Writing another clone's `.git/hooks` "
            "outside an authorized operator procedure would hide rather than repair the boundary."
        ),
    },
    {
        "id": "count_a_lane_branch_push_or_no_verify_push_as_gate_compliance",
        "why_rejected": (
            "Lane branches are deliberately ungated and `--no-verify` bypasses the hook without "
            "a record; neither is evidence about a gated integration ref."
        ),
    },
    {
        "id": "accept_segmented_or_focused_validation_as_a_push_gate_receipt",
        "why_rejected": (
            "The gate's receipt schema is for `make validate` on the exact commit and tree. "
            "Supplementary diagnostics may explain a failure but never satisfy the gate."
        ),
    },
]

MERGE_CHAIN_POLICY_CHOICES = [
    "keep_recursive_representation_and_collect_exact_red_receipts",
    "redesign_decision_scope_for_future_merges",
    "change_future_integration_order_without_changing_validation",
    "combine_decision_scope_and_integration_order_redesign",
]


def read_policy_state(repo: Path) -> dict[str, Any]:
    return read_json(repo, POLICY_STATE_REL)


def policy_state_problems(state: dict[str, Any], decisions_text: str = "") -> list[str]:
    """Refuse a malformed or prose-only hand-kept policy state.

    Null is the only state committed here. If a future owner/operator answer fills a
    decision, its entry id must exist as a dated DECISIONS.md entry carrying a reversal
    clause; the state file cannot make a decision real by naming an absent or uncontrolled
    entry.
    """
    problems: list[str] = []
    if state.get("schema") != "contabench.push_gate_merge_chain_policy_state.v1":
        problems.append("schema is not contabench.push_gate_merge_chain_policy_state.v1")
    domains = {
        "push_gate_installation": {row["id"] for row in PUSH_GATE_POLICY_OPTIONS},
        "merge_chain_validation": set(MERGE_CHAIN_POLICY_CHOICES),
    }
    for domain, choices in domains.items():
        row = state.get(domain)
        if not isinstance(row, dict):
            problems.append(f"{domain} is not an object")
            continue
        decision = row.get("decision")
        decided_by = row.get("decided_by")
        if decision is None:
            if decided_by is not None:
                problems.append(f"{domain}: undecided but decided_by is set")
        else:
            if decision != "stated_in_entry" and decision not in choices:
                problems.append(f"{domain}: decision is not one of the controlled choices")
            if not isinstance(decided_by, str) or not re.fullmatch(r"D\d{3}", decided_by):
                problems.append(f"{domain}: decided_by is not a decision entry id")
            else:
                entry = re.search(
                    rf"^## \d{{4}}-\d{{2}}-\d{{2}} — {decided_by}:.*?(?=^## |\Z)",
                    decisions_text,
                    re.MULTILINE | re.DOTALL,
                )
                if entry is None:
                    problems.append(f"{domain}: decided_by names no dated decision entry")
                elif "**Reversal clause:**" not in entry.group(0):
                    problems.append(f"{domain}: decision entry has no reversal clause")
    return sorted(problems)


def policy_status(state: dict[str, Any], domain: str) -> str:
    row = state.get(domain, {})
    return (
        "open_not_decided"
        if row.get("decision") is None
        else "decision_recorded_not_implemented_here"
    )


def push_gate_rehearsal(repo: Path) -> dict[str, Any]:
    """Extract the installation and merge-chain hook rehearsal already controlled in a toy repo.

    This is deliberately a reference to committed planted controls, not a claim about the clone
    in which this packet is built. It neither installs nor inspects that clone's hook.
    """
    controls = read_json(repo, CONTROLS_REL)
    by_name = {row.get("name"): row for row in controls.get("rows", [])}
    rows = []
    missing = []
    for name, shows in PUSH_GATE_REHEARSAL_CASES.items():
        row = by_name.get(name)
        if row is None:
            missing.append(name)
            rows.append({"name": name, "what_it_shows": shows, "present": False, "held": False})
        else:
            rows.append(
                {
                    "name": name,
                    "what_it_shows": shows,
                    "present": True,
                    "held": row.get("held") is True,
                    "expected": row.get("expected"),
                    "got": row.get("got"),
                }
            )
    return {
        "source_artifact": CONTROLS_REL,
        "source_schema": controls.get("schema"),
        "source_cases": controls.get("cases"),
        "source_cases_held": controls.get("held"),
        "required_cases": rows,
        "missing_required_cases": missing,
        "all_required_cases_present_and_held": not missing and all(row["held"] for row in rows),
        "not_evidence_of": [
            "hook installation in this checkout, the integrator checkout, or any other clone",
            "server-side or hosted enforcement",
            "push-gate compliance of any historical push",
            "a green make validate run",
        ],
    }


def push_gate_installation_packet(repo: Path, state: dict[str, Any]) -> dict[str, Any]:
    cfg = read_json(repo, PUSH_GATE_REL)
    makefile = (repo / "Makefile").read_text(encoding="utf-8")
    integration_source = (repo / "scripts" / "integration_gate.py").read_text(encoding="utf-8")
    mechanism = {
        "install_command": "make push-gate-install",
        "status_command": "make push-gate-status",
        "required_validation_command": cfg.get("required_command"),
        "gated_refs": copy.deepcopy(cfg.get("gated_refs", [])),
        "merge_validation_policy": copy.deepcopy(cfg.get("merge_validation", {})),
        "install_target_present_in_makefile": "push-gate-install:" in makefile,
        "status_target_present_in_makefile": "push-gate-status:" in makefile,
        "hook_invokes_tree_script": 'scripts/integration_gate.py" pre-push "$@"'
        in integration_source,
        "merge_chain_reader_present": "def merge_chain_push_problems" in integration_source,
        "installation_is_machine_local": True,
        "this_packet_installs_no_hook": True,
        "a_committed_artifact_cannot_report_the_current_clone_hook_state": True,
    }
    return {
        "decision": {
            "status": policy_status(state, "push_gate_installation"),
            "not_answered_by_this_artifact": state.get("push_gate_installation", {}).get("decision")
            is None,
            "question": (
                "Should integration clones be required to install the local pre-push hook, should "
                "installation remain optional with every unproven push disclosed, or should local "
                "installation be required while owner-hosted enforcement is sought?"
            ),
        },
        "mechanism": mechanism,
        "rehearsal": push_gate_rehearsal(repo),
        "policy_options_not_chosen": copy.deepcopy(PUSH_GATE_POLICY_OPTIONS),
        "rejected_because_they_weaken_or_hide_the_boundary": copy.deepcopy(
            PUSH_GATE_REJECTED_OPTIONS
        ),
    }


def policy_options() -> list[dict[str, Any]]:
    return [
        {
            "id": "collect_exact_receipts_under_the_current_rule",
            "status": "available_now_not_a_closure",
            "choice_required": False,
            "what_it_does": (
                "Use the existing sequential collector to write exact receipts of the historical "
                "merge commits, preserving non-zero receipts and their logs. Because the static "
                "decision-scope mismatch is certain, the expected merge-validation outcome is red "
                "for the structural follower even when lane content is sound."
            ),
            "what_it_preserves": [
                "the exact make validate evidence standard",
                "red receipts as immutable evidence",
                "the distinction between absence of evidence and a substantive lane defect",
            ],
            "what_it_cannot_do": [
                "produce exact green merge-head validation while the recursive rule is unchanged",
                "make the chain strongly bisectable",
                "clear any non-recursive defect a red receipt also records",
            ],
        },
        {
            "id": "controlled_supplementary_record",
            "status": "implemented_here_as_a_non_validating_index_not_adopted_as_validation",
            "choice_required": False,
            "what_it_does": (
                "Bind supplementary evidence to exact commit identities and receipt hashes while "
                "carrying the original merge-validation states forward unchanged. The admission "
                "controls in this packet refuse lane-tip, descendant, focused-test or segmented "
                "evidence when it is claimed as merge-head validation."
            ),
            "what_it_preserves": [
                "red lane observations as labelled context",
                "missing evidence as missing",
                "failed exact receipts as failed exact receipts",
            ],
            "what_it_cannot_do": [
                "validate a merge head",
                "alter the push gate or make validate",
                "decide whether strong bisectability should remain the integration standard",
            ],
        },
        {
            "id": "redesign_decision_scope_for_future_merges",
            "status": "open_owner_or_operator_decision",
            "choice_required": True,
            "what_it_does": (
                "Remove the self-reference prospectively, for example by separating a pre-merge "
                "generated index from a post-merge arrival overlay, or by defining lane-arrival "
                "indexing one commit after the merge. The exact design is not chosen here."
            ),
            "what_it_preserves": [
                "historical commits and their red or missing evidence byte for byte",
                "the ability to validate future merge heads exactly if the redesign is sound",
            ],
            "what_it_cannot_do": [
                "make already committed wave-9 merge trees byte-current retroactively",
                "erase the eleven existing not_validated rows",
                "avoid a full regeneration, control and exact-head validation programme",
            ],
            "decision_needs": [
                "a dated owner/operator decision entry with a reversal clause",
                "planted positive and negative controls for the new representation",
                "a migration statement distinguishing historical records from future validation semantics",
                "regenerated followers and a full exact-head validation after the repair",
            ],
        },
        {
            "id": "change_future_integration_order_without_changing_validation",
            "status": "open_owner_or_operator_decision",
            "choice_required": True,
            "what_it_does": (
                "Change how future lane decisions and generated followers are sequenced so the "
                "self-reference is not introduced by a merge whose own validation must read it."
            ),
            "what_it_preserves": ["the current definition of exact validation evidence"],
            "what_it_cannot_do": [
                "repair historical wave-9 bytes",
                "by itself validate any merge that already carries a lane decision",
            ],
            "decision_needs": [
                "a proof or planted control that the new ordering really avoids self-reference",
                "an explicit statement of which commit is the evidence unit for a merge",
            ],
        },
    ]


def merge_chain_policy_options() -> list[dict[str, Any]]:
    """The mutually exclusive prospective policy postures an owner/operator may choose.

    The earlier `policy_options` list separates already available mechanisms from redesigns. This
    list is the controlled choice layer: exactly one posture may be adopted later, or an entry may
    state a more precise policy, but none is adopted here.
    """
    return [
        {
            "id": "keep_recursive_representation_and_collect_exact_red_receipts",
            "status": "open_owner_or_operator_decision",
            "choice_required": True,
            "what_it_does": (
                "Keep the recursive decision-scope representation for future merges and use the "
                "existing collector so each exact merge head has a faithful receipt, expecting "
                "structurally red receipts where the self-reference remains."
            ),
            "what_it_preserves": [
                "the exact make validate evidence unit",
                "the committed generated-follower semantics",
                "red exact receipts as red exact receipts",
            ],
            "what_it_cannot_do": [
                "make such merge heads green or strongly bisectable",
                "distinguish lane-content defects from the structural follower failure inside one red receipt",
            ],
            "decision_needs": [
                "a dated owner/operator entry accepting permanent red exact receipts under this design",
                "the heavy exact-receipt collection and adoption protocol",
            ],
        },
        {
            "id": "redesign_decision_scope_for_future_merges",
            "status": "open_owner_or_operator_decision",
            "choice_required": True,
            "what_it_does": (
                "Change the decision-scope representation prospectively so the merge commit no "
                "longer has to name itself inside generated content fixed by that same commit."
            ),
            "what_it_preserves": [
                "historical red and missing evidence unchanged",
                "the possibility of exact green validation for future merge heads",
            ],
            "what_it_cannot_do": [
                "repair already committed wave-9 trees retroactively",
                "avoid regeneration and a fresh exact-head validation programme",
            ],
            "decision_needs": [
                "a dated owner/operator entry naming the representation",
                "planted positive and negative controls for the new generated-follower rule",
            ],
        },
        {
            "id": "change_future_integration_order_without_changing_validation",
            "status": "open_owner_or_operator_decision",
            "choice_required": True,
            "what_it_does": (
                "Sequence future lane decisions and generated followers so the self-reference is "
                "not introduced by the merge whose validation must read it, while keeping the "
                "same `make validate` evidence unit."
            ),
            "what_it_preserves": ["the current meaning of an exact validation receipt"],
            "what_it_cannot_do": [
                "repair historical wave-9 bytes",
                "validate an already self-referential merge without a representation repair",
            ],
            "decision_needs": [
                "a dated owner/operator entry naming the evidence unit of every merge step",
                "a proof or planted control that the order avoids self-reference",
            ],
        },
        {
            "id": "combine_decision_scope_and_integration_order_redesign",
            "status": "open_owner_or_operator_decision",
            "choice_required": True,
            "what_it_does": (
                "Adopt both prospective changes together when neither alone is shown sufficient: "
                "remove the recursive representation and sequence future integrations around the "
                "new rule."
            ),
            "what_it_preserves": [
                "the exact validation evidence unit",
                "the complete historical record of red and missing evidence",
            ],
            "what_it_cannot_do": [
                "reduce the migration cost",
                "retroactively validate or invalidate wave-9 lane content",
            ],
            "decision_needs": [
                "a dated owner/operator entry giving the combined design and migration boundary",
                "controls showing the combination rather than either half alone",
            ],
        },
    ]


def rejected_options() -> list[dict[str, Any]]:
    return [
        {
            "id": "accept_lane_tip_descendant_focused_or_segmented_evidence_as_merge_validation",
            "why_rejected": (
                "It would weaken validation by changing the evidence unit after the fact. Such "
                "evidence may be useful context, but it is not make validate of the merge commit."
            ),
        },
        {
            "id": "rewrite_or_rebase_the_public_merge_history",
            "why_rejected": (
                "It would destroy the red/missing history being audited and is not a validation "
                "repair. Public commits remain as they are."
            ),
        },
        {
            "id": "mark_not_validated_rows_validated_because_green_is_structurally_impossible",
            "why_rejected": (
                "Impossibility explains the missing green evidence; it is not evidence of a pass. "
                "The rows remain not_validated unless exact green evidence exists under a valid rule."
            ),
        },
    ]


def build_packet(repo: Path) -> dict[str, Any]:
    backfill = read_json(repo, BACKFILL_REL)
    state = read_policy_state(repo)
    makefile = (repo / "Makefile").read_text(encoding="utf-8")
    recipe = validate_recipe(makefile)
    supplement = controlled_supplementary_record(repo, backfill)
    controls = control_cases(backfill)
    push_gate = push_gate_installation_packet(repo, state)
    input_rels = list(INPUT_RELS)
    receipt_dir = repo / RECEIPT_DIR_REL
    if receipt_dir.is_dir():
        input_rels += [
            f"{RECEIPT_DIR_REL}/{path.name}" for path in sorted(receipt_dir.glob("*.json"))
        ]
    inputs = {
        rel: {"sha256": sha256_file(repo, rel)} for rel in input_rels if (repo / rel).exists()
    }
    summary = copy.deepcopy(backfill["summary"])
    return {
        "schema": SCHEMA,
        "what": (
            "A generated owner/operator decision packet and controlled supplementary-record "
            "mechanism for the recursive decision-scope barrier in intermediate merge validation, "
            "with the local push-gate installation boundary and its scripted rehearsal. It decides "
            "nothing, runs nothing, installs nothing and changes no validation semantics."
        ),
        "decision": "DECISIONS.md D208, extended by D217",
        "record_name": backfill["name"],
        "source_state": {
            "summary": summary,
            "rows": [
                {
                    "commit": row["commit"],
                    "merge_validation_state": row["merge_validation"]["state"],
                    "receipt_kind": row["merge_validation"]["receipt"].get("kind"),
                    "structural_exact_green_bar": row["recursive_generated_follower"][
                        "exact_green_validate_is_structurally_unavailable"
                    ],
                    "lane_hosted_observations_not_green": sum(
                        1
                        for obs in row["lane_hosted_observations_merged_by_ancestry"]
                        if obs.get("conclusion") != "success"
                    ),
                }
                for row in backfill["rows"]
            ],
        },
        "validation_invariants": {
            "exact_evidence_unit": "a faithful receipt of make validate on the same commit and tree",
            "validate_recipe_invokes_test": any(
                re.search(r"(?:^|\s)(?:\$\(MAKE\)\s+)?test(?:\s|$)", line) for line in recipe
            ),
            "merge_validation_backfill_collect_in_validate_recipe": any(
                "merge-validation-backfill-collect" in line for line in recipe
            ),
            "supplementary_records_are_validation": False,
            "a_commit_may_carry_its_own_receipt": False,
            "red_receipts_may_be_edited_or_retried_into_passes": False,
            "history_may_be_rewritten": False,
        },
        "controlled_supplementary_record": {
            "schema": SUPPLEMENT_SCHEMA,
            "standing": "supplementary_not_validation",
            "derived_supplementary_record": supplement,
            "derived_record_admission_refusals": admission_problems(supplement, backfill),
            "admission_rules": [
                "the source merge-validation state and receipt fields are carried byte-semantically unchanged",
                "lane-tip, descendant, focused-test, segmented and static structural evidence are context_only",
                "an exact receipt reference must name commit-implied path, sha256, rc and green/failed/invalid outcome",
                "a failed exact receipt may never have rc 0; a green exact receipt must have rc 0",
                "top-level claims may never say the supplement is make validate evidence, changes semantics, or validates a merge",
                "strong bisectability only repeats the source record; the supplement cannot create it",
            ],
            "planted_admission_controls": controls,
        },
        "policy_options_not_chosen": policy_options(),
        "merge_chain_policy_choices": list(MERGE_CHAIN_POLICY_CHOICES),
        "merge_chain_policy_options_not_chosen": merge_chain_policy_options(),
        "rejected_because_they_weaken_or_rewrite_evidence": rejected_options(),
        "push_gate_installation": push_gate,
        "policy_state": copy.deepcopy(state),
        "policy_state_problems": policy_state_problems(
            state, (repo / "DECISIONS.md").read_text(encoding="utf-8")
        ),
        "owner_or_operator_question": {
            "status": policy_status(state, "merge_chain_validation"),
            "question": (
                "Should future integration validation keep the current recursive decision-scope "
                "representation and accept permanent red exact receipts for such merge heads, or "
                "should the representation/integration order change prospectively while historical "
                "red and missing evidence remains unchanged?"
            ),
            "not_answered_by_this_artifact": state.get("merge_chain_validation", {}).get("decision")
            is None,
        },
        "non_decisions_and_non_evidence": [
            "no owner/operator policy is chosen",
            "no hook is installed or inspected by building this packet",
            "no validation was run by building this packet",
            "no merge head is validated, invalidated or promoted",
            "no lane content is cleared by the structural explanation",
            "no red lane, integration-line or exact receipt is hidden",
            "no model, probe, test_frozen item, network fetch or human evidence exists here",
        ],
        "inputs_bound": inputs,
    }


def markdown_block(doc: dict[str, Any]) -> str:
    summary = doc["source_state"]["summary"]
    controls = doc["controlled_supplementary_record"]["planted_admission_controls"]
    held = sum(1 for row in controls if row["held"])
    lines = [
        f"Record `{doc['record_name']}`; decision status: **open, not decided**.",
        "",
        f"- merge heads in the source record: {summary['merge_heads']}",
        "- merge-validation state counts: "
        + ", ".join(
            f"`{key}` {value}" for key, value in sorted(summary["merge_validation_states"].items())
        ),
        f"- exact committed validate receipts: {summary['exact_receipts_committed']}",
        f"- rows with the structural exact-green bar: {summary['rows_where_exact_green_validate_is_structurally_unavailable']}",
        f"- lane hosted observations preserved as context: {summary['lane_hosted_observations_merged_by_ancestry']} ({summary['lane_hosted_observations_not_green']} not green)",
        f"- strongly bisectable under the existing record: {'yes' if summary['strongly_bisectable_under_merge_validation'] else 'no'}",
        f"- planted supplementary-record controls held: {held} of {len(controls)}",
        "",
        "The controlled supplementary mechanism admits context and exact receipt references only under these rules:",
    ]
    for rule in doc["controlled_supplementary_record"]["admission_rules"]:
        lines.append(f"- {rule}")
    lines += [
        "",
        "| control | expected | held |",
        "|---|---|---|",
    ]
    for row in controls:
        lines.append(f"| `{row['id']}` | {row['expected']} | {'yes' if row['held'] else 'no'} |")
    lines += [
        "",
        "| option | status | choice required |",
        "|---|---|---|",
    ]
    for option in doc["policy_options_not_chosen"]:
        lines.append(
            f"| `{option['id']}` | {option['status']} | {'yes' if option['choice_required'] else 'no'} |"
        )
    lines += [
        "",
        "Rejected because they weaken or rewrite evidence: "
        + ", ".join(
            f"`{row['id']}`" for row in doc["rejected_because_they_weaken_or_rewrite_evidence"]
        )
        + ".",
    ]
    lines += [
        "",
        "| controlled merge-chain policy choice | status | choice required |",
        "|---|---|---|",
    ]
    for option in doc["merge_chain_policy_options_not_chosen"]:
        lines.append(
            f"| `{option['id']}` | {option['status']} | {'yes' if option['choice_required'] else 'no'} |"
        )
    push = doc["push_gate_installation"]
    rehearsal = push["rehearsal"]
    held = sum(1 for row in rehearsal["required_cases"] if row["held"])
    lines += [
        "",
        "## Push-gate installation boundary and rehearsal",
        "",
        f"Decision status: **{push['decision']['status']}**. This packet installs no hook and cannot report the hook state of the checkout reading it.",
        "",
        f"- install command for an authorized integration clone: `{push['mechanism']['install_command']}`",
        f"- status command: `{push['mechanism']['status_command']}`",
        f"- validation command named by the gate: `{push['mechanism']['required_validation_command']}`",
        f"- installation is machine-local: {'yes' if push['mechanism']['installation_is_machine_local'] else 'no'}",
        f"- rehearsal source: `{rehearsal['source_artifact']}`",
        f"- required installation/merge-chain rehearsal rows held: {held} of {len(rehearsal['required_cases'])}",
        "",
        "| rehearsal row | held |",
        "|---|---|",
    ]
    for row in rehearsal["required_cases"]:
        lines.append(f"| `{row['name']}` | {'yes' if row['held'] else 'no'} |")
    lines += [
        "",
        "| installation policy option | status | choice required |",
        "|---|---|---|",
    ]
    for option in push["policy_options_not_chosen"]:
        lines.append(
            f"| `{option['id']}` | {option['status']} | {'yes' if option['choice_required'] else 'no'} |"
        )
    lines += [
        "",
        "Rejected because they hide the local boundary or weaken evidence: "
        + ", ".join(
            f"`{row['id']}`" for row in push["rejected_because_they_weaken_or_hide_the_boundary"]
        )
        + ".",
        "",
        "The rehearsal rows are planted controls in a scripted repository. They are not evidence that the integrator clone installed the hook, that any historical push complied, that hosted enforcement exists, or that `make validate` passed.",
    ]
    return "\n".join(lines)


def replace_block(text: str, body: str) -> str:
    if BEGIN not in text or END not in text:
        raise RuntimeError(f"{DOC_REL}: generated block markers are absent")
    head, rest = text.split(BEGIN, 1)
    _, tail = rest.split(END, 1)
    return f"{head}{BEGIN}\n{body}\n{END}{tail}"


def document_text(repo: Path, doc: dict[str, Any]) -> str:
    path = repo / DOC_REL
    return replace_block(path.read_text(encoding="utf-8"), markdown_block(doc))


def write_packet(repo: Path, doc: dict[str, Any]) -> None:
    out = repo / OUT_REL
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_json(doc), encoding="utf-8")
    (repo / DOC_REL).write_text(document_text(repo, doc), encoding="utf-8")


def problems(repo: Path) -> list[str]:
    found: list[str] = []
    try:
        committed = read_json(repo, OUT_REL)
    except (OSError, ValueError) as exc:
        return [f"{OUT_REL}: not readable: {exc}"]
    try:
        want = build_packet(repo)
    except (KeyError, OSError, RuntimeError, ValueError) as exc:
        return [f"packet cannot be rebuilt: {exc}"]
    if committed != want:
        found.append(f"{OUT_REL}: not what the committed inputs and controls give")
    if (repo / OUT_REL).read_text(encoding="utf-8") != render_json(committed):
        found.append(f"{OUT_REL}: not in the canonical form the script writes")
    try:
        if (repo / DOC_REL).read_text(encoding="utf-8") != document_text(repo, want):
            found.append(f"{DOC_REL}: generated block is not what the packet gives")
    except (OSError, RuntimeError) as exc:
        found.append(f"{DOC_REL}: {exc}")
    controlled = want["controlled_supplementary_record"]
    if controlled["derived_record_admission_refusals"]:
        found.append("the derived supplementary record is refused by its own admission rules")
    controls = controlled["planted_admission_controls"]
    if not all(row["held"] for row in controls):
        found.append("a planted supplementary-record admission control does not hold")
    if want["policy_state_problems"]:
        found.extend(want["policy_state_problems"])
    push = want["push_gate_installation"]
    mechanism = push["mechanism"]
    for key in (
        "install_target_present_in_makefile",
        "status_target_present_in_makefile",
        "hook_invokes_tree_script",
        "merge_chain_reader_present",
        "installation_is_machine_local",
        "this_packet_installs_no_hook",
        "a_committed_artifact_cannot_report_the_current_clone_hook_state",
    ):
        if mechanism.get(key) is not True:
            found.append(f"push-gate mechanism invariant {key} does not hold")
    if not push["rehearsal"]["all_required_cases_present_and_held"]:
        found.append(
            "a required push-gate installation or merge-chain rehearsal row is missing or unheld"
        )
    if want["validation_invariants"]["merge_validation_backfill_collect_in_validate_recipe"]:
        found.append("the heavy collector appears in the validate recipe")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--write", action="store_true", help="write the artifact and document block"
    )
    args = parser.parse_args(argv)
    if args.write:
        write_packet(ROOT, build_packet(ROOT))
        print(f"{OUT_REL}: written; no validation was run and no policy was decided")
        return 0
    found = problems(ROOT)
    for problem in found:
        print(problem)
    if not found:
        print(
            "merge-validation structural-barrier packet is current; controls hold; nothing was validated or decided"
        )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
