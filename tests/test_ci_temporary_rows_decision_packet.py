"""The temporary recursive-CI rows against every candidate run-displacement rule.

No test here fetches a run, calls a commit green, chooses a rule or executes a conversion. The
descendant used for the ancestry boundary is a synthetic name that is no commit and no run.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

needs_git_checkout = pytest.mark.skipif(
    not (ROOT / ".git").exists(),
    reason="a copy without .git cannot read HEAD or history",
)


def _script():
    name = "_ci_temporary_rows_decision_packet"
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "scripts" / "ci_temporary_rows_decision_packet.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


dp = _script()


@pytest.fixture(scope="module")
def packet() -> dict:
    return dp.packet(ROOT)


@pytest.fixture(scope="module")
def inventory() -> dict:
    return json.loads((ROOT / dp.readiness.OUT).read_text(encoding="utf-8"))


@needs_git_checkout
def test_committed_packet_and_document_are_what_the_builder_gives(packet: dict) -> None:
    assert dp.check_packet(ROOT) == []
    assert (ROOT / dp.OUT).read_text(encoding="utf-8") == dp._dump(packet)
    assert (ROOT / dp.DOC).read_text(encoding="utf-8") == dp.document_text(packet)


@needs_git_checkout
def test_nothing_is_decided_recommended_fetched_or_converted(packet: dict) -> None:
    assert packet["decision"] is None
    assert packet["recommended_rule"] is None
    assert packet["converts_nothing"] is True
    assert packet["fetches_nothing"] is True
    assert packet["calls_no_model"] is True
    assert packet["builds_no_test_frozen_item"] is True
    assert packet["descendant_boundary"]["candidate_not_green_by_this_reader"] is True
    assert packet["descendant_boundary"]["conversion_executed_by_this_reader"] is False
    assert all(packet["machine_self_checks"].values())
    document = dp.document_text(packet)
    assert "**Decision:** `null`. **Recommended rule:** `null`." in document
    assert "sha256" not in document


@needs_git_checkout
def test_every_inventory_row_is_carried_once_with_its_own_facts(
    packet: dict, inventory: dict
) -> None:
    source = inventory["inventory"]["rows"]
    rows = packet["rows"]
    assert [row["run_id"] for row in rows] == [row["run_id"] for row in source]
    assert packet["inventory_summary"]["n_temporary_rows"] == len(source)
    for row, src in zip(rows, source, strict=True):
        assert row["head_sha"] == src["head_sha"]
        assert row["conclusion"] == src["conclusion"]
        assert row["storage_state"] == src["same_commit_storage_preflight"]["state"]
        assert row["readiness_state"] == src["readiness_state"]
    assert (
        packet["inventory_summary"]["counts_by_conclusion"]
        == inventory["inventory"]["counts_by_conclusion"]
    )
    assert (
        packet["inventory_summary"]["counts_by_storage_state"]
        == inventory["conversion_storage_preflight"]["counts_by_state"]
    )


@needs_git_checkout
def test_a_rule_reads_exactly_the_owner_blocking_rows_and_no_other(
    packet: dict, inventory: dict
) -> None:
    blocking = {
        row["run_id"]
        for row in inventory["conversion_storage_preflight"]["owner_displacement_blocking_rows"]
    }
    sensitive = {
        row["run_id"]
        for row in packet["rows"]
        if row["displacement_rule_sensitivity"]["depends_on_the_rule"]
    }
    assert sensitive == blocking
    scope = packet["what_the_decision_is_necessary_and_sufficient_for"]
    assert scope["n_rows_whose_storage_reading_depends_on_the_rule"] == len(blocking)
    assert scope["n_rows_whose_state_is_the_same_under_every_rule_and_deferral"] == len(
        packet["rows"]
    ) - len(blocking)
    for row in packet["rows"]:
        if row["run_id"] not in blocking:
            assert row["displacement_rule_sensitivity"] == {
                "depends_on_the_rule": False,
                "reading": dp.INDEPENDENT,
            }
            assert "same_commit_canonical_storage_policy" not in row["unmet_preconditions"]


@needs_git_checkout
def test_every_rule_is_crossed_and_agrees_with_the_operator_packet(packet: dict) -> None:
    operator = json.loads((ROOT / dp.displacement.OPERATOR_PACKET).read_text(encoding="utf-8"))
    assert [item["rule"] for item in packet["policy_cross"]] == list(dp.displacement.RULES)
    assert [item["rule"] for item in packet["policy_cross"] if item["in_force"]] == [
        dp.displacement.IN_FORCE
    ]
    priced = {
        (row["commit"], later["run_id"]): later["displaces_under"]
        for row in operator["committed_rows"]
        for later in row["later_listed_runs"]
    }
    for item in packet["policy_cross"]:
        for row in item["rows_read_by_the_rule"]:
            expected = priced[(row["head_sha"], row["run_id"])][item["rule"]]
            assert row["displaces_stored_observation"] is expected
            assert row["consequence"] == (dp.DISPLACED if expected else dp.STANDS)
        assert item["n_temporary_rows_displacing_a_stored_observation"] == sum(
            row["displaces_stored_observation"] for row in item["rows_read_by_the_rule"]
        )


@needs_git_checkout
def test_no_choice_alone_converts_a_row_or_removes_the_writer_refusal(
    packet: dict, inventory: dict
) -> None:
    n_rows = len(packet["rows"])
    with_descendant = inventory["overall_readiness"]["n_rows_with_green_strict_descendant"]
    scope = packet["what_the_decision_is_necessary_and_sufficient_for"]
    assert scope["n_rows_convertible_by_the_decision_alone_under_any_rule"] == with_descendant
    assert scope["writer_refusal_reads_no_displacement_rule"] is True
    for item in packet["policy_cross"]:
        assert item["n_temporary_rows_still_temporary_after_the_choice_alone"] == n_rows
        assert item["conversion_writer_refusal_removed_by_the_choice_alone"] is False
        assert (
            item["n_temporary_rows_with_a_green_strict_descendant_after_the_choice"]
            == with_descendant
        )
    assert packet["non_rule_disposition"]["n_temporary_rows_still_temporary"] == n_rows
    moved = [
        item["id"]
        for item in packet["preconditions_unmet_whatever_is_chosen"]
        if item["moved_by_the_displacement_decision"]
    ]
    assert moved == ["same_commit_canonical_storage_policy"]
    assert [item["id"] for item in packet["preconditions_unmet_whatever_is_chosen"]] == [
        item["id"] for item in inventory["execution_preconditions"]
    ]


def test_the_writer_refusal_fact_is_read_from_the_writer_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert dp._writer_reads_no_rule() is True
    receipt = dp.displacement._ci_receipt()

    def reads_a_rule(root, red_bundles, ledger):
        return ledger_row_of(red_bundles, ledger)  # noqa: F821

    monkeypatch.setattr(receipt, "_conversion_write_modes", reads_a_rule)
    assert dp._writer_reads_no_rule() is False


@needs_git_checkout
def test_the_descendant_boundary_is_ancestry_only(packet: dict) -> None:
    boundary = packet["descendant_boundary"]
    rows = packet["rows"]
    assert boundary["synthetic_commit"] == "f" * 40
    assert boundary["n_rows_answerable_by_ancestry"] == sum(
        row["in_history_of_head"] for row in rows
    )
    assert boundary["n_rows_answerable_by_ancestry"] + boundary[
        "n_rows_not_answerable_by_ancestry"
    ] == len(rows)
    assert (
        len(boundary["rows_not_answerable_by_ancestry"])
        == boundary["n_rows_not_answerable_by_ancestry"]
    )
    assert (
        boundary["n_exact_fetch_required"]
        + boundary["n_permanent_cancellation_kind_available"]
        + boundary["n_already_exact"]
        == boundary["n_rows_answerable_by_ancestry"]
    )
    for row in rows:
        assert ("commit_not_in_history_of_head" in row["unmet_preconditions"]) is (
            not row["in_history_of_head"]
        )
        if row["head_sha"] == "79667bbd6a5837c0734fd7df4061a8b64aeed364":
            assert row["in_history_of_head"] is True
            assert row["strict_ancestor_of_head"] is True


@needs_git_checkout
def test_the_dry_run_rewrite_reported_is_the_rewrite_of_the_tree(packet: dict) -> None:
    rewrite = dp.merged_runs.conversion_rewrite(ROOT, write=False)
    reported = packet["offline_rewrite_available_now"]
    assert reported["n_actions"] == len(rewrite["actions"])
    assert reported["changed"] is rewrite["changed"]
    assert reported["written"] is False


@needs_git_checkout
def test_a_decided_operator_packet_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = json.loads((ROOT / dp.displacement.OPERATOR_PACKET).read_text(encoding="utf-8"))
    real_loads = json.loads

    for field, value in (
        ("decision", dp.displacement.IN_FORCE),
        ("decides", [dp.displacement.IN_FORCE]),
        ("recommends", [dp.displacement.IN_FORCE]),
    ):
        changed = copy.deepcopy(operator)
        changed[field] = value

        def loads(text, *args, _changed=changed, **kwargs):
            data = real_loads(text, *args, **kwargs)
            if isinstance(data, dict) and data.get("question") == operator["question"]:
                if "options" in data and "committed_rows" in data:
                    return copy.deepcopy(_changed)
            return data

        monkeypatch.setattr(dp.json, "loads", loads)
        with pytest.raises(dp.PacketError, match="no longer undecided"):
            dp.packet(ROOT)
        monkeypatch.setattr(dp.json, "loads", real_loads)


@needs_git_checkout
def test_a_row_with_a_stored_observation_the_operator_packet_does_not_price_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = dp.readiness.inventory

    def without_pricing(root):
        data = copy.deepcopy(real(root))
        row = next(
            r
            for r in data["inventory"]["rows"]
            if r["same_commit_storage_preflight"]["canonical_observation_in_committed_receipt"]
            is None
        )
        row["same_commit_storage_preflight"]["canonical_observation_in_committed_receipt"] = {
            "run_id": 1
        }
        return data

    monkeypatch.setattr(dp.readiness, "inventory", without_pricing)
    with pytest.raises(dp.PacketError, match="does not price it"):
        dp.packet(ROOT)
