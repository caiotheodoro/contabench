#!/usr/bin/env python3
"""The temporary recursive-CI rows read against every candidate run-displacement rule.

Two committed artifacts already exist and neither is changed here: the undecided
run-displacement operator packet (`scripts/ci_run_displacement.py`) prices the candidate rules
on stored observations with a later listed run, and the recursive-CI readiness inventory
(`scripts/ci_recursive_conversion_readiness.py`) lists every temporary
`disclosed_until_first_green_descendant` row with its fail-closed storage preflight. This
builder joins them. For every temporary row and every candidate rule it says, from those two
readers, the conversion writer of `scripts/ci_receipt.py` and git ancestry, what the choice
would and would not move: which rows' storage reading depends on the rule at all, which
preconditions stay unmet whatever is chosen, and what an exactly green descendant of HEAD
would answer by ancestry if one ever existed.

    python scripts/ci_temporary_rows_decision_packet.py build [--write]
    python scripts/ci_temporary_rows_decision_packet.py check

`decision` and `recommended_rule` are null by construction: the builder copies the operator
packet's decision and refuses to build when it is not null, because a decided question needs
a new reading and not this one. Offline. It fetches nothing, inspects no hosted run, writes
no evidence or ledger row, converts no row, and calls no model. The descendant boundary uses
a synthetic commit name that is never a run, an observation or a claim that anything is
green.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_merged_runs as merged_runs  # noqa: E402
import ci_recursive_conversion_readiness as readiness  # noqa: E402
import ci_run_displacement as displacement  # noqa: E402

OUT = "data/integration/ci_temporary_rows_displacement_decision_packet.json"
DOC = "docs/CI_TEMPORARY_ROWS_DISPLACEMENT_DECISION_PACKET.md"
SCRIPT = "scripts/ci_temporary_rows_decision_packet.py"
SCHEMA = "contabench.ci_temporary_rows_displacement_decision_packet.v1"
_SYNTHETIC_DESCENDANT_SHA = "f" * 40
_SYNTHETIC_DESCENDANT_RUN_ID = 99999999999
# Names the conversion writer would have to read to apply a displacement rule. Their absence
# from its source is the machine fact behind `writer_refusal_reads_no_displacement_rule`.
_RULE_READERS = ("concluded_nothing_on_another_branch", "ledger_row_of", "ledger_checks")

STANDS = (
    "The rule reads the temporary run as not displacing the stored observation of its commit: "
    "the stored observation stands in the receipt's latest-run check. The run stays a temporary "
    "row, and the conversion writer still refuses it until the code/test change the dated "
    "decision names says how a later run is stored beside a canonical observation."
)
DISPLACED = (
    "The rule reads the temporary run as displacing the stored observation of its commit: the "
    "receipt's latest-run check fails on that commit until the commit is recorded again. The "
    "stored observation's files are not erased by the reading, the run stays a temporary row, "
    "and the conversion writer still refuses it until the code/test change the dated decision "
    "names says how the canonical observation is replaced."
)
INDEPENDENT = (
    "No stored observation of this commit exists, so no candidate rule reads this row: its "
    "state is the same under every rule and under deferral."
)


class PacketError(RuntimeError):
    """The committed inputs cannot be read as an undecided joined packet."""


def _sha256(root: Path, rel: str) -> str:
    try:
        return hashlib.sha256((root / rel).read_bytes()).hexdigest()
    except OSError as exc:
        raise PacketError(f"{rel}: {exc}") from exc


def _dump(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _count(values: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for value in values:
        out[value] = out.get(value, 0) + 1
    return dict(sorted(out.items()))


def _writer_reads_no_rule() -> bool:
    source = inspect.getsource(displacement._ci_receipt()._conversion_write_modes)
    return not any(name in source for name in _RULE_READERS)


def _blockers(row: dict[str, Any], in_history_of_head: bool) -> list[str]:
    """The unmet preconditions of one row, in the order the readiness inventory lists them."""
    preflight = row["same_commit_storage_preflight"]
    out: list[str] = []
    if not row["green_strict_descendants_in_committed_receipt"]:
        out.append("strict_descendant")
    if not in_history_of_head:
        out.append("commit_not_in_history_of_head")
    if preflight["required_exact_evidence_to_complete_latest"] is not None:
        out.append("latest_run_completeness")
    if preflight["owner_decision_required_before_write"]:
        out.append("same_commit_canonical_storage_policy")
    return out


def packet(root: Path = ROOT) -> dict[str, Any]:
    """The joined undecided packet, as the committed inputs and git ancestry give it."""
    inventory = readiness.inventory(root)
    try:
        operator = json.loads((root / displacement.OPERATOR_PACKET).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PacketError(f"{displacement.OPERATOR_PACKET}: {exc}") from exc
    if (
        operator.get("decision") is not None
        or operator.get("decides")
        or operator.get("recommends")
    ):
        raise PacketError(
            "the run-displacement operator packet is no longer undecided: this joined packet "
            "reads an open question only and must be replaced, not rebuilt"
        )
    rule_ids = [option["id"] for option in operator["options"]]
    if rule_ids != list(displacement.RULES):
        raise PacketError("the operator packet's options are not the rules of the reader")
    in_force = [option["id"] for option in operator["options"] if option["in_force"]]
    if in_force != [displacement.IN_FORCE]:
        raise PacketError("the operator packet does not name exactly the rule in force")

    later_runs: dict[tuple[str, int], dict[str, Any]] = {}
    for committed in operator["committed_rows"]:
        for later in committed["later_listed_runs"]:
            later_runs[(committed["commit"], later["run_id"])] = {
                "observed_run_id": committed["observed_run_id"],
                "observed_green": committed["observed_green"],
                "kind": later["kind"],
                "displaces_under": later["displaces_under"],
            }

    head_ancestors = merged_runs.ancestors(root, "HEAD")
    head = merged_runs.resolve_commit(root, "HEAD")
    source_rows = inventory["inventory"]["rows"]
    rows: list[dict[str, Any]] = []
    for row in source_rows:
        preflight = row["same_commit_storage_preflight"]
        canonical = preflight["canonical_observation_in_committed_receipt"]
        in_history = row["head_sha"] in head_ancestors
        strict = row["head_sha"] != head and in_history
        priced = later_runs.get((row["head_sha"], row["run_id"]))
        if canonical is not None and priced is None:
            raise PacketError(
                f"temporary run {row['run_id']} has a stored observation of its commit but the "
                "operator packet does not price it"
            )
        if priced is not None and (
            canonical is None or canonical["run_id"] != priced["observed_run_id"]
        ):
            raise PacketError(
                f"temporary run {row['run_id']} is priced against another stored observation"
            )
        if priced is None:
            sensitivity: dict[str, Any] = {
                "depends_on_the_rule": False,
                "reading": INDEPENDENT,
            }
        else:
            sensitivity = {
                "depends_on_the_rule": True,
                "stored_observation_run_id": priced["observed_run_id"],
                "stored_observation_green": priced["observed_green"],
                "kind_of_this_run": priced["kind"],
                "displaces_stored_observation_under": priced["displaces_under"],
            }
        rows.append(
            {
                "run_id": row["run_id"],
                "head_sha": row["head_sha"],
                "conclusion": row["conclusion"],
                "matrix_shape": row["ledger_projection"]["matrix_shape"],
                "stated_in": row["stated_in"],
                "head_branch": row["head_branch"],
                "created_at": row["created_at"],
                "readiness_state": row["readiness_state"],
                "storage_state": preflight["state"],
                "row_is_latest_listed_run_of_its_commit": preflight["row_is_latest_listed_run"],
                "permanent_cancellation_kind_holds_now": row["permanent_cancellation_kind"][
                    "holds_now"
                ],
                "in_history_of_head": in_history,
                "strict_ancestor_of_head": strict,
                "unmet_preconditions": _blockers(row, in_history),
                "displacement_rule_sensitivity": sensitivity,
            }
        )

    sensitive = [row for row in rows if row["displacement_rule_sensitivity"]["depends_on_the_rule"]]
    n_with_green_descendant = inventory["overall_readiness"]["n_rows_with_green_strict_descendant"]
    writer_reads_no_rule = _writer_reads_no_rule()

    policy_cross: list[dict[str, Any]] = []
    for option in operator["options"]:
        rule = option["id"]
        per_row = [
            {
                "run_id": row["run_id"],
                "head_sha": row["head_sha"],
                "stored_observation_run_id": row["displacement_rule_sensitivity"][
                    "stored_observation_run_id"
                ],
                "displaces_stored_observation": row["displacement_rule_sensitivity"][
                    "displaces_stored_observation_under"
                ][rule],
                "consequence": (
                    DISPLACED
                    if row["displacement_rule_sensitivity"]["displaces_stored_observation_under"][
                        rule
                    ]
                    else STANDS
                ),
            }
            for row in sensitive
        ]
        policy_cross.append(
            {
                "rule": rule,
                "in_force": option["in_force"],
                "n_temporary_rows_read_by_the_rule": len(per_row),
                "n_temporary_rows_not_read_by_the_rule": len(rows) - len(per_row),
                "n_temporary_rows_displacing_a_stored_observation": sum(
                    item["displaces_stored_observation"] for item in per_row
                ),
                "rows_read_by_the_rule": per_row,
                "n_temporary_rows_with_a_green_strict_descendant_after_the_choice": (
                    n_with_green_descendant
                ),
                "n_temporary_rows_still_temporary_after_the_choice_alone": len(rows),
                "conversion_writer_refusal_removed_by_the_choice_alone": False,
                "receipt_latest_run_check_projection": {
                    key: option["projected_receipt_effect"][key]
                    for key in (
                        "projection_condition",
                        "rows_failing_latest_run_check_on_current_committed_rows",
                        "latest_run_check_would_pass_on_current_committed_rows",
                    )
                },
                "implementation_surfaces": option["implementation_surfaces"],
                "rollback": option["rollback_semantics"],
                "cost_named_by_the_operator_packet": option["costs"],
            }
        )

    candidate = readiness.candidate_readiness(
        root,
        _SYNTHETIC_DESCENDANT_SHA,
        _SYNTHETIC_DESCENDANT_RUN_ID,
        synthetic_green_ancestors=set(head_ancestors) | {head},
    )
    candidate_ids = {row["run_id"] for row in candidate["rows"]}
    reachable_ids = {row["run_id"] for row in rows if row["head_sha"] in head_ancestors}
    preconditions = inventory["execution_preconditions"]
    affected = {
        "strict_descendant": sum("strict_descendant" in r["unmet_preconditions"] for r in rows),
        "latest_run_completeness": sum(
            "latest_run_completeness" in r["unmet_preconditions"] for r in rows
        ),
        "same_commit_canonical_storage_policy": sum(
            "same_commit_canonical_storage_policy" in r["unmet_preconditions"] for r in rows
        ),
    }
    storage = inventory["conversion_storage_preflight"]
    rewrite = merged_runs.conversion_rewrite(root, write=False)

    def input_ref(rel: str) -> str:
        return f"{rel}#sha256:{_sha256(root, rel)}"

    self_checks = {
        "decision_is_null": operator.get("decision") is None,
        "operator_packet_decides_and_recommends_nothing": not operator.get("decides")
        and not operator.get("recommends"),
        "every_temporary_row_of_the_inventory_is_carried_once": (
            [row["run_id"] for row in rows] == [row["run_id"] for row in source_rows]
            and len({row["run_id"] for row in rows}) == len(rows)
        ),
        "every_rule_of_the_reader_is_crossed": [item["rule"] for item in policy_cross]
        == list(displacement.RULES),
        "rule_sensitive_rows_are_exactly_the_owner_blocking_rows": sorted(
            row["run_id"] for row in sensitive
        )
        == sorted(row["run_id"] for row in storage["owner_displacement_blocking_rows"]),
        "writer_refusal_reads_no_displacement_rule": writer_reads_no_rule,
        "no_row_has_a_green_strict_descendant": n_with_green_descendant == 0,
        "offline_rewrite_has_no_lawful_action": not rewrite["actions"] and not rewrite["changed"],
        "synthetic_descendant_rows_are_the_rows_in_history_of_head": candidate_ids == reachable_ids,
        "no_conversion_executed": True,
    }
    return {
        "schema": SCHEMA,
        "what": (
            "The temporary recursive-CI rows of the committed inventory read against every "
            "candidate run-displacement rule of the undecided operator packet. A layout of "
            "facts and conditional consequences. Not a decision, a recommendation, a run "
            "observation, hosted evidence, a validation receipt, exact evidence, a conversion "
            "or permission to fetch, convert, tag or close anything."
        ),
        "decision": None,
        "recommended_rule": None,
        "question": operator["question"],
        "decision_recording_contract": operator["decision_recording_contract"],
        "inputs": {
            "readiness_inventory": input_ref(readiness.OUT),
            "run_displacement_operator_packet": input_ref(displacement.OPERATOR_PACKET),
            "ledger": input_ref(merged_runs.LEDGER),
            "receipt": input_ref(merged_runs.RECEIPT),
            "justifications": input_ref(merged_runs.JUSTIFICATIONS),
            "prose_claims": input_ref(merged_runs.PROSE_CLAIMS),
            "script": input_ref(SCRIPT),
        },
        "ledger_boundary": {
            "fetched_at": inventory["ledger_input_state"]["fetched_at"],
            "n_runs": inventory["ledger_input_state"]["n_runs"],
            "reading": inventory["overall_readiness"]["ledger_boundary"],
        },
        "inventory_summary": {
            "n_temporary_rows": len(rows),
            "n_distinct_commits": len({row["head_sha"] for row in rows}),
            "counts_by_conclusion": _count([row["conclusion"] for row in rows]),
            "counts_by_matrix_shape": _count([row["matrix_shape"] for row in rows]),
            "counts_by_storage_state": _count([row["storage_state"] for row in rows]),
            "counts_by_readiness_state": _count([row["readiness_state"] for row in rows]),
            "counts_by_stated_in": _count([row["stated_in"] for row in rows]),
            "n_rows_whose_permanent_cancellation_kind_holds_now": sum(
                row["permanent_cancellation_kind_holds_now"] for row in rows
            ),
            "n_rows_strict_ancestors_of_head": sum(row["strict_ancestor_of_head"] for row in rows),
            "n_rows_outside_history_of_head": sum(
                not row["strict_ancestor_of_head"] for row in rows
            ),
        },
        "what_the_decision_is_necessary_and_sufficient_for": {
            "n_rows_whose_storage_reading_depends_on_the_rule": len(sensitive),
            "n_rows_whose_state_is_the_same_under_every_rule_and_deferral": len(rows)
            - len(sensitive),
            "n_rows_the_writer_refuses_until_the_decision_and_its_code_change": affected[
                "same_commit_canonical_storage_policy"
            ],
            "n_rows_convertible_by_the_decision_alone_under_any_rule": n_with_green_descendant,
            "n_rows_blocked_by_no_green_strict_descendant_whatever_is_chosen": affected[
                "strict_descendant"
            ],
            "n_rows_also_needing_exact_evidence_of_a_later_run_in_the_same_conversion": affected[
                "latest_run_completeness"
            ],
            "writer_refusal_reads_no_displacement_rule": writer_reads_no_rule,
            "reading": (
                "The refusal of `scripts/ci_receipt.py::_conversion_write_modes` is a storage "
                "rule on the latest listed run and the canonical observation; it reads none of "
                "the receipt's displacement functions. Choosing a rule therefore changes how "
                "the receipt check reads the rule-sensitive rows and nothing about what the "
                "writer will store, until the code/test change the dated decision names. No "
                "rule gives any row a green strict descendant."
            ),
        },
        "policy_cross": policy_cross,
        "non_rule_disposition": {
            "id": displacement.DEFER_RECORDING,
            "n_temporary_rows_still_temporary": len(rows),
            "n_rows_the_writer_still_refuses": affected["same_commit_canonical_storage_policy"],
            "rollback": operator["rollback_semantics"]["deferral"],
        },
        "preconditions_unmet_whatever_is_chosen": [
            {
                **item,
                "n_temporary_rows_unmet_in_committed_inputs": affected.get(item["id"]),
                "moved_by_the_displacement_decision": item["id"]
                == "same_commit_canonical_storage_policy",
            }
            for item in preconditions
        ],
        "offline_rewrite_available_now": {
            "command": "make ci-conversion-rewrite",
            "n_actions": len(rewrite["actions"]),
            "changed": rewrite["changed"],
            "problems": rewrite["problems"],
            "written": rewrite["written"],
            "reading": (
                "the controlled rewrite removes a temporary row only when the same run is exact "
                "evidence and changes a cancellation row's kind only when the permanent checked "
                "condition holds; on the committed inputs it has no action"
            ),
        },
        "descendant_boundary": {
            "what": (
                "What one exactly green strict descendant of HEAD would answer by ancestry. "
                "The commit name and run id are synthetic and exist nowhere; no commit is "
                "called green, and HEAD itself can answer no row because equality never does."
            ),
            "synthetic_commit": _SYNTHETIC_DESCENDANT_SHA,
            "synthetic_run_id": _SYNTHETIC_DESCENDANT_RUN_ID,
            "n_rows_answerable_by_ancestry": candidate["n_rows"],
            "n_rows_not_answerable_by_ancestry": len(rows) - len(candidate_ids & reachable_ids),
            "rows_not_answerable_by_ancestry": [
                {"run_id": row["run_id"], "head_sha": row["head_sha"]}
                for row in rows
                if row["run_id"] not in candidate_ids
            ],
            "n_exact_fetch_required": candidate["n_exact_fetch_required"],
            "n_permanent_cancellation_kind_available": candidate[
                "n_permanent_cancellation_kind_available"
            ],
            "n_already_exact": candidate["n_already_exact"],
            "n_ancestor_green_rows": candidate["n_ancestor_green_rows"],
            "n_ancestor_green_exact_fetch_required": candidate[
                "n_ancestor_green_exact_fetch_required"
            ],
            "n_rows_the_writer_would_refuse_inside_that_conversion_today": affected[
                "same_commit_canonical_storage_policy"
            ],
            "external_preconditions_uninspected": candidate[
                "external_green_preconditions_uninspected"
            ],
            "candidate_not_green_by_this_reader": candidate["candidate_not_green_by_this_reader"],
            "conversion_executed_by_this_reader": candidate["conversion_executed_by_this_reader"],
        },
        "rows": rows,
        "machine_self_checks": self_checks,
        "not_established": (
            "Which rule is right; what a cancelled run would have concluded; why a run was "
            "cancelled; that any commit is or will be green; anything about a hosted run "
            "created after the ledger was fetched; that the conversion writer would accept a "
            "batch after any decision, since the code/test change a decision names does not "
            "exist yet."
        ),
        "preservation_rule": inventory["preservation_rule"],
        "calls_no_model": True,
        "fetches_nothing": True,
        "builds_no_test_frozen_item": True,
        "converts_nothing": True,
    }


def _md(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).replace("|", "\\|").replace("\n", " ")


def document_text(data: dict[str, Any]) -> str:
    """The owner-readable rendering. It prints no input hash, so only facts move it."""
    summary = data["inventory_summary"]
    scope = data["what_the_decision_is_necessary_and_sufficient_for"]
    boundary = data["descendant_boundary"]
    lines = [
        "# Temporary recursive-CI rows against the run-displacement decision",
        "",
        f"Generated by `{SCRIPT} build --write` alongside `{OUT}`. Do not edit this file by hand.",
        "",
        f"**Decision:** `{_md(data['decision'])}`. **Recommended rule:** "
        f"`{_md(data['recommended_rule'])}`. **Question:** `{data['question']['id']}`, owned "
        f"by the {data['question']['owner']}; recorded only by "
        f"{data['question']['recording_surface']}.",
        "",
        data["what"],
        "",
        "## What is in scope",
        "",
        f"The committed ledger was fetched at `{data['ledger_boundary']['fetched_at']}` and "
        f"lists {data['ledger_boundary']['n_runs']} runs. A hosted run created after that is "
        "outside this packet.",
        "",
        "| Fact | Rows |",
        "|---|---:|",
        f"| Temporary rows | {summary['n_temporary_rows']} |",
        f"| Distinct commits | {summary['n_distinct_commits']} |",
    ]
    for label, key in (
        ("Conclusion", "counts_by_conclusion"),
        ("Matrix shape", "counts_by_matrix_shape"),
        ("Storage state", "counts_by_storage_state"),
        ("Readiness state", "counts_by_readiness_state"),
    ):
        for name, count in summary[key].items():
            lines.append(f"| {label} `{name}` | {count} |")
    lines += [
        "| Permanent cancellation kind holds now | "
        f"{summary['n_rows_whose_permanent_cancellation_kind_holds_now']} |",
        f"| Strict ancestors of HEAD | {summary['n_rows_strict_ancestors_of_head']} |",
        f"| Outside the history of HEAD | {summary['n_rows_outside_history_of_head']} |",
        "",
        "## What the decision can and cannot move",
        "",
        "| Fact | Rows |",
        "|---|---:|",
        "| Storage reading depends on the rule | "
        f"{scope['n_rows_whose_storage_reading_depends_on_the_rule']} |",
        "| Same state under every rule and under deferral | "
        f"{scope['n_rows_whose_state_is_the_same_under_every_rule_and_deferral']} |",
        "| Refused by the conversion writer until the decision and its code change | "
        f"{scope['n_rows_the_writer_refuses_until_the_decision_and_its_code_change']} |",
        "| Convertible by the decision alone, under any rule | "
        f"{scope['n_rows_convertible_by_the_decision_alone_under_any_rule']} |",
        "| Blocked by no green strict descendant, whatever is chosen | "
        f"{scope['n_rows_blocked_by_no_green_strict_descendant_whatever_is_chosen']} |",
        "| Also needing exact evidence of a later run in the same conversion | "
        f"{scope['n_rows_also_needing_exact_evidence_of_a_later_run_in_the_same_conversion']} |",
        "",
        scope["reading"],
        "",
        "## Each candidate rule on the temporary rows",
        "",
        "Conditional readings, not results. `Displacing` counts temporary rows the rule reads "
        "as displacing a stored observation of their commit.",
        "",
        "| Rule | In force | Rows read | Displacing | Still temporary after the choice alone | "
        "Writer refusal removed by the choice alone | Latest-run check would pass on committed "
        "rows |",
        "|---|---|---:|---:|---:|---|---|",
    ]
    for item in data["policy_cross"]:
        lines.append(
            f"| `{item['rule']}` | {_md(item['in_force'])} | "
            f"{item['n_temporary_rows_read_by_the_rule']} | "
            f"{item['n_temporary_rows_displacing_a_stored_observation']} | "
            f"{item['n_temporary_rows_still_temporary_after_the_choice_alone']} | "
            f"{_md(item['conversion_writer_refusal_removed_by_the_choice_alone'])} | "
            + _md(
                item["receipt_latest_run_check_projection"][
                    "latest_run_check_would_pass_on_current_committed_rows"
                ]
            )
            + " |"
        )
    lines += [
        "",
        f"Deferral (`{data['non_rule_disposition']['id']}`): "
        f"{data['non_rule_disposition']['n_temporary_rows_still_temporary']} rows stay "
        f"temporary and the writer still refuses "
        f"{data['non_rule_disposition']['n_rows_the_writer_still_refuses']}.",
        "",
        "### Rows a rule reads",
        "",
        "| Run | Commit | Stored observation | Rule | Displaces the stored observation |",
        "|---:|---|---:|---|---|",
    ]
    for item in data["policy_cross"]:
        for row in item["rows_read_by_the_rule"]:
            lines.append(
                f"| {row['run_id']} | `{row['head_sha']}` | "
                f"{row['stored_observation_run_id']} | `{item['rule']}` | "
                f"{_md(row['displaces_stored_observation'])} |"
            )
    lines += [
        "",
        f"- **When it does not displace:** {STANDS}",
        f"- **When it displaces:** {DISPLACED}",
        "",
        "## Preconditions that stay unmet whatever is chosen",
        "",
        "| Precondition | State | Temporary rows unmet in committed inputs | Moved by the "
        "displacement decision |",
        "|---|---|---:|---|",
    ]
    for item in data["preconditions_unmet_whatever_is_chosen"]:
        lines.append(
            f"| `{item['id']}` | `{item['state']}` | "
            f"{_md(item['n_temporary_rows_unmet_in_committed_inputs'])} | "
            f"{_md(item['moved_by_the_displacement_decision'])} |"
        )
    rewrite = data["offline_rewrite_available_now"]
    lines += [
        "",
        "A `null` count means the precondition is read at execution time or outside this "
        "reader, not that it is met.",
        "",
        f"`{rewrite['command']}` (dry run) has {rewrite['n_actions']} actions on the committed "
        f"inputs: {rewrite['reading']}.",
        "",
        "## What an exactly green descendant of HEAD would answer",
        "",
        boundary["what"],
        "",
        "| Fact | Rows |",
        "|---|---:|",
        f"| Answerable by ancestry | {boundary['n_rows_answerable_by_ancestry']} |",
        f"| Not answerable by ancestry | {boundary['n_rows_not_answerable_by_ancestry']} |",
        f"| Exact fetch required | {boundary['n_exact_fetch_required']} |",
        "| Permanent cancellation kind available | "
        f"{boundary['n_permanent_cancellation_kind_available']} |",
        f"| Already exact | {boundary['n_already_exact']} |",
        "| Ancestor green runs needing an exact fetch in the same conversion | "
        f"{boundary['n_ancestor_green_exact_fetch_required']} |",
        "| Rows the writer would refuse inside that conversion today | "
        f"{boundary['n_rows_the_writer_would_refuse_inside_that_conversion_today']} |",
        "",
        "Uninspected external preconditions: "
        + "; ".join(boundary["external_preconditions_uninspected"])
        + ".",
        "",
        "## Rows by the entry that disclosed them",
        "",
        "| Stated in | Rows |",
        "|---|---:|",
    ]
    for name, count in summary["counts_by_stated_in"].items():
        lines.append(f"| {_md(name)} | {count} |")
    lines += [
        "",
        "## Every temporary row",
        "",
        "| Run | Commit | Conclusion | Matrix shape | Storage state | Strict ancestor of HEAD "
        "| Depends on the rule | Unmet preconditions |",
        "|---:|---|---|---|---|---|---|---|",
    ]
    for row in data["rows"]:
        lines.append(
            f"| {row['run_id']} | `{row['head_sha']}` | {row['conclusion']} | "
            f"`{row['matrix_shape']}` | `{row['storage_state']}` | "
            f"{_md(row['strict_ancestor_of_head'])} | "
            f"{_md(row['displacement_rule_sensitivity']['depends_on_the_rule'])} | "
            + ", ".join(f"`{name}`" for name in row["unmet_preconditions"])
            + " |"
        )
    lines += [
        "",
        "## Not established",
        "",
        data["not_established"],
        "",
        data["preservation_rule"],
        "",
    ]
    return "\n".join(lines)


def outputs(root: Path = ROOT) -> dict[str, str]:
    data = packet(root)
    return {OUT: _dump(data), DOC: document_text(data)}


def write_packet(root: Path = ROOT) -> None:
    for rel, text in outputs(root).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def check_packet(root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    for rel, text in outputs(root).items():
        path = root / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif path.read_text(encoding="utf-8") != text:
            problems.append(f"{rel} is not what the committed CI inputs give")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build", help="print the packet; with --write, update both files")
    build.add_argument("--write", action="store_true")
    sub.add_parser("check", help="compare both committed files with the committed inputs")
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            problems = check_packet(ROOT)
            if problems:
                for problem in problems:
                    print(f"ci-temporary-rows-decision-packet: {problem}", file=sys.stderr)
                return 1
            print(f"ci-temporary-rows-decision-packet: {OUT} and {DOC} are current")
            return 0
        if args.write:
            write_packet(ROOT)
            print(f"ci-temporary-rows-decision-packet: wrote {OUT} and {DOC}")
        else:
            print(_dump(packet(ROOT)), end="")
    except (
        PacketError,
        readiness.ReadinessError,
        merged_runs.CoverageError,
        displacement.DisplacementError,
    ) as exc:
        print(f"ci-temporary-rows-decision-packet: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
