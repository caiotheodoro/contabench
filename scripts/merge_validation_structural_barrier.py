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
BEGIN = "<!-- BEGIN GENERATED: merge_validation_structural_barrier -->"
END = "<!-- END GENERATED: merge_validation_structural_barrier -->"

INPUT_RELS = (
    BACKFILL_REL,
    MERGE_VALIDATION_REL,
    "Makefile",
    "scripts/decision_scope.py",
    "scripts/integration_gate.py",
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
    makefile = (repo / "Makefile").read_text(encoding="utf-8")
    recipe = validate_recipe(makefile)
    supplement = controlled_supplementary_record(repo, backfill)
    controls = control_cases(backfill)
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
            "mechanism for the recursive decision-scope barrier in intermediate merge validation. "
            "It decides nothing, runs nothing and changes no validation semantics."
        ),
        "decision": "DECISIONS.md D208",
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
        "rejected_because_they_weaken_or_rewrite_evidence": rejected_options(),
        "owner_or_operator_question": {
            "status": "open_not_decided",
            "question": (
                "Should future integration validation keep the current recursive decision-scope "
                "representation and accept permanent red exact receipts for such merge heads, or "
                "should the representation/integration order change prospectively while historical "
                "red and missing evidence remains unchanged?"
            ),
            "not_answered_by_this_artifact": True,
        },
        "non_decisions_and_non_evidence": [
            "no owner/operator policy is chosen",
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
