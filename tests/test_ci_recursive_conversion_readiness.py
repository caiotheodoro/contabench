"""Offline readiness inventory of the wave-17/wave-18 recursive-CI temporary debt.

No test here fetches a run, treats a ledger projection as exact evidence, calls HEAD green, or
executes conversion. The candidate shape is explicitly synthetic/offline even when its commit is real.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

needs_git_checkout = pytest.mark.skipif(
    not (ROOT / ".git").exists(),
    reason="a copy without .git cannot read HEAD or history",
)


def _script():
    spec = importlib.util.spec_from_file_location(
        "_ci_recursive_conversion_readiness",
        ROOT / "scripts" / "ci_recursive_conversion_readiness.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rr = _script()

EXPECTED_ROWS = {
    47786888699: ("9890fb031f07f6f32338388c09207be756421f6d", "cancelled"),
    47794311386: ("f3f516f4fae46f27c58b8e001d75f4ed30144d12", "cancelled"),
    48015976002: ("c74554d60d4df33f8adfea694a6a18be92756769", "cancelled"),
    48026109057: ("1152e49812b95cd1b975dc381764b83f4c8f17e4", "cancelled"),
    48067992869: ("d94314b4fe75aae3da63510a455f71f4295504c6", "cancelled"),
    47768197942: ("09504a5c420927b59f2000d2eb93161a2885635e", "cancelled"),
    47772365625: ("b823061c0995a65e5860593df0f47c6a1d4e9068", "failure"),
    47772389881: ("19052b1aaf351467dbc36d7133398a5d530bf760", "failure"),
    47772756079: ("7026222be07df14c4c2c2214796690e6edd64a3b", "failure"),
    47773681228: ("da1e422615ab8f6c5e7f8fdfdf6851314d2aca30", "failure"),
    47774200532: ("ee5ad6029c195b00841db51e9b30ba8f8b7b3397", "failure"),
    47774715290: ("b7f6c79b4e37315640c36b79d67511d68c2e0423", "failure"),
    47784041335: ("044a3bdc9c753d64544e8a9a2488402a9a3d8eac", "failure"),
    47798101625: ("f3262dd7d06087a5678e30de25e1827ba643b545", "failure"),
    48002921515: ("9766066f84628340ca166e34bd2fb433528c31f4", "failure"),
    48003034027: ("3c8382c8bcaf727a2ae5f82203905ef1ebad8365", "failure"),
    48003573518: ("0bf19557478e3eb8a7eac3ca93247d75632c2ade", "failure"),
    48004477179: ("9c7894bcc3e24d695b8e6cd9fd30b4b2c1ec6eac", "failure"),
    48006515439: ("58f799f0af87c18b384f54e1d93d7e3fa47287a1", "failure"),
    48007450330: ("659868a146f83dd1759a5f92d6cdda4c4d25d739", "failure"),
    48019151562: ("b2dd9d173181e9900c98f48b54b14379d1a1fc51", "failure"),
    48039728855: ("5ad5fa00af7d79d63f162390068572f82b9f7c35", "cancelled"),
    48060896030: ("40440f911fe26a7f45fb3648df416ca06960b183", "failure"),
    48061312655: ("24afd4756def0ebaa4b0461925c3ca78d204b6b8", "failure"),
    48067762369: ("3fb434809b284b95be9f49facf9b429435997f32", "failure"),
    48067814899: ("e749b8afb71cb688bea936065f51a222fcb259a7", "cancelled"),
    48067867921: ("1756929c02544308eb48984427b1e61ba8fa5e9f", "failure"),
    48067948843: ("1dace1f490460072a34f42e06c1688da1d13e10e", "cancelled"),
    48068579966: ("9033c4e448722b9296f43fa0a8d5daca10d29049", "failure"),
    48068598098: ("e47b12b8e0bf8ba41279e1d05d107609b373bf02", "failure"),
    48070070787: ("6a795114b277fd88fc220a3911d0f271c59bbe98", "failure"),
    48073394752: ("a69dcb034a031a8dc5d32bfe52c6cf50db73e9b9", "failure"),
    48075445570: ("421405b8facb2676c80ecf2cdc606d243aafc4bf", "cancelled"),
    48075836438: ("242d1dab8462d1793cc673dc62e7a0d052c52125", "failure"),
    48076868261: ("498f8c976aa099a77dd7f0ec076d5fbc8e64fdbe", "cancelled"),
    48088280740: ("ee237d18fc750aa0bee08e01acfef1e51a730094", "failure"),
    48091237572: ("2452a084fc7de9507f48a5accbe1707dcd39fb84", "failure"),
    48092043043: ("fbf0a5e8f9110cc535636aa56d39d55e76a2e577", "failure"),
    48093080803: ("c47b05de4b3e70b5af6138bce037598c52c96f3c", "failure"),
    48093702241: ("2fbb4c5f7f2e9a2f3c489f77a12cf4bc7769585f", "failure"),
    48094263279: ("9c7b4df0bacaf3c39feb0b8a22a61d0b6f571a04", "failure"),
    48095337051: ("55b496b1f6b9f21812058158799411508888879f", "failure"),
    48096148211: ("364bf666ae8072594c1a3fa4e5c9dd620c4ebe21", "failure"),
    48111084213: ("d37dceee096e0c1ac1a8d0dc905a24d153812b6a", "failure"),
    48132347640: ("1c5b8b6ad1cfae6203830f5baa96769d9f368a78", "failure"),
    48146286596: ("118c4c4e82fbcc4c0bfa4da0d38a85f01c3cb86e", "cancelled"),
    48149000013: ("6bffc9105af64c696a1cf4166eca6e1a1bc82f2a", "failure"),
    48168782883: ("91dcd9145fc1f0172c21a99a7e7eaa7d18d502aa", "cancelled"),
    48170814487: ("ec19f092daad77404c046808b6bacb921fe9e880", "failure"),
    48207572902: ("34a0846dc43ad0a880c924ddb79fcca09610add9", "failure"),
    48213460022: ("4d4036a94fef02bc6e9a566152afc5d06c86d5b6", "failure"),
    48207513820: ("3bbda888f3b869f44da9ea5d2bdebb9f7920e570", "failure"),
    48205228876: ("b7772b4f606fb01b826d5c1d42c5cfaf4327ba9e", "failure"),
    48206091902: ("306f6550a1729f98dabcc2f03b16715ee3f3c3d9", "failure"),
    48207281959: ("c9549ebf5ecac4caff978b588c5ad84365e92a16", "failure"),
    48207466387: ("19580f33c774dac9f2b098d8190820cad8e2e750", "failure"),
    48207739402: ("34f042a4e37cedf3cae2eee63b39b98a0f6eef37", "cancelled"),
    48208438673: ("4f9a89c6b8387452397846eae3b54d7180e82bbd", "failure"),
    48216104647: ("d67532d8413498a549da54253691bdbf073cf560", "failure"),
    48217417057: ("de9906848ad193a350c35dd2209bda93138055e0", "failure"),
    48220746593: ("3f43d75b4b97c7dc24a28969a8aebf7ba46a18cc", "failure"),
    48233465111: ("2095b47ee02aeea7b5574b8700436acfec207c0c", "failure"),
    48234276226: ("edf23b03d01c5a020eeb75f69bbee16f1fdc038e", "failure"),
    48237546041: ("8058f1cb2639bd2954d460a6f622aad14cde8ee5", "cancelled"),
    48237630373: ("f48229b5415752f489780da893795dfe3305565a", "failure"),
    48241849442: ("8cab0930e5377ee58e8d1bc533a7d240a0f2bdb6", "failure"),
    48252709883: ("098958e44e92b9128049f1f3eeef8af6a71f61c4", "failure"),
    48265925763: ("fd19329523905168b2fd487905b59d3e85865e6c", "cancelled"),
    48265961618: ("cd7f1801f5a664e64ca100ca8405a458a1961813", "failure"),
    48266693016: ("9bc487e23e3378992bde7153fef7314ee924274c", "cancelled"),
    48266708456: ("3d37b0e504bafa4e8ed2ab8931f915f04cd33ecd", "failure"),
    48267117502: ("a995c5d8348b2918f0760bbc25f9ada8879cc3aa", "failure"),
    48267277540: ("769da666c2cf06718000bd353aa6cd936cc7971c", "cancelled"),
    48267547584: ("3155c02b5d1560a424dfd7e1211894d7b128d5c6", "failure"),
    48267573387: ("3aced48d483e38451fcf4e847f65df769b3da5c7", "failure"),
    48267658031: ("2e4a5d19ac0998c1c950ad8a181a3c7797493e28", "failure"),
    48271963789: ("098958e44e92b9128049f1f3eeef8af6a71f61c4", "failure"),
    48272562813: ("fb972451ab15c6bd867ecd060ddbb8087c879d04", "failure"),
    48273353632: ("48adc22648891aa47a50ecfcf95eca36f3c0131f", "failure"),
    48274992055: ("682c435a53884c035c603b10e4277f8bb6dbde36", "failure"),
    48298465134: ("93d114731c8809015574dc64ef6237d58d961619", "failure"),
    48314983788: ("3909cbaa887e2826a6355cc8e3fc85013a3267ae", "cancelled"),
    48317104623: ("5e239b8e2701097f4657afaab7cf52458f0c1169", "cancelled"),
    48318265920: ("377b29fdb18c17afaa141409cf7b7b7675f19cb3", "failure"),
    48319131024: ("79667bbd6a5837c0734fd7df4061a8b64aeed364", "failure"),
    48370925146: ("1b8371b0148d3f0c1ba7e700e48fc3a0401be4e4", "failure"),
    48392930364: ("4377c903138dfab49878b863aeb03e576907f7ce", "failure"),
    48410104213: ("ece0beb6c567b13022fe85e6adec0000a0b70c91", "failure"),
}


# D289 observed exactly the six rows the D288 correction had exposed as expired.
EXPIRED_BY_D288_CORRECTION: set[int] = set()


@needs_git_checkout
def test_the_committed_readiness_artifact_is_byte_current() -> None:
    assert rr.check_inventory(ROOT) == []
    artifact = json.loads((ROOT / rr.OUT).read_text(encoding="utf-8"))
    assert artifact == rr.inventory(ROOT)
    assert artifact["schema"] == "contabench.ci_recursive_conversion_readiness.v3"
    assert artifact["input_files"]["receipt"].startswith("data/manifests/ci_receipt.json#sha256:")
    assert len(artifact["input_files"]["receipt"].rsplit("#sha256:", 1)[1]) == 64


@needs_git_checkout
def test_the_inventory_is_exactly_the_88_temporary_rows_with_exact_expiry_state() -> None:
    data = rr.inventory(ROOT)
    assert data["inventory"]["n_temporary_rows"] == 88
    rows = {row["run_id"]: row for row in data["inventory"]["rows"]}
    assert set(rows) == set(EXPECTED_ROWS)
    for run_id, (sha, conclusion) in EXPECTED_ROWS.items():
        row = rows[run_id]
        assert row["head_sha"] == sha
        assert row["conclusion"] == conclusion
        assert row["typed_prose_claim_present"] is True
        assert row["exact_observation_present"] is False
        if run_id in EXPIRED_BY_D288_CORRECTION:
            assert row["green_strict_descendants_in_committed_receipt"]
            assert row["readiness_state"] == "expired_green_strict_descendant_exists"
        else:
            assert row["green_strict_descendants_in_committed_receipt"] == []
            assert (
                row["readiness_state"] == "blocked_no_green_strict_descendant_in_committed_receipt"
            )
    assert data["inventory"]["counts_by_conclusion"] == {"cancelled": 20, "failure": 68}
    assert data["overall_readiness"] == {
        "state": "blocked_no_green_strict_descendant_in_committed_receipt",
        "n_rows_blocked": 88,
        "n_rows_with_green_strict_descendant": 0,
        "conversion_executed_by_this_reader": False,
        "ledger_boundary": data["overall_readiness"]["ledger_boundary"],
    }
    ledger = json.loads(
        (ROOT / "data/manifests/ci_evidence/runs_ledger.json").read_text(encoding="utf-8")
    )
    assert ledger["fetched_at"] in data["overall_readiness"]["ledger_boundary"]


@needs_git_checkout
def test_the_successor_is_inventory_and_conversion_scope_but_not_evidence() -> None:
    data = rr.inventory(ROOT)
    boundary = data["recording_boundary_rows"]
    assert boundary["n_claimed_outside_ledger_rows"] == 0
    assert boundary["claimed_outside_ledger_rows"] == []
    assert boundary["n_unjustified_ledger_rows"] == 0
    assert boundary["unjustified_ledger_rows"] == []
    assert boundary["n_rows_in_offline_conversion_scope"] == 88
    rows = {row["run_id"]: row for row in data["inventory"]["rows"]}
    successor = rows[48039728855]
    assert successor["head_sha"] == "5ad5fa00af7d79d63f162390068572f82b9f7c35"
    assert successor["conclusion"] == "cancelled"
    assert successor["stated_in"] == "DECISIONS.md D279; ISSUES.md issue 16"
    assert successor["readiness_state"] == "blocked_no_green_strict_descendant_in_committed_receipt"
    assert successor["exact_observation_present"] is False
    assert successor["ledger_projection"]["matrix_shape"] == "one_job_cancelled_one_job_success"
    assert successor["ledger_projection"]["timeout_state"].startswith("unknown_not_inferred")
    assert successor["ledger_projection"]["projection_not_evidence"] is True
    assert "unfinished run is not claimable" in boundary["boundary_rule"]


@needs_git_checkout
def test_machine_storage_preflight_names_the_owner_blocker_and_latest_green_requirement() -> None:
    data = rr.inventory(ROOT)
    preflight = data["conversion_storage_preflight"]
    assert preflight["state"] == "blocked_owner_displacement_decision_null"
    assert preflight["counts_by_state"] == {
        "blocked_existing_canonical_observation_latest_row_in_conversion": 1,
        "ordinary_storage_shape_under_current_rule": 86,
        "requires_exact_green_evidence_of_latest_in_same_conversion": 1,
    }
    assert preflight["n_rows_ordinary_storage_shape"] == 86
    assert preflight["conversion_executed_by_this_reader"] is False
    assert preflight["network_or_write_performed_by_this_reader"] is False

    packet = preflight["operator_packet"]
    assert packet["question_id"] == "ci-run-displacement-policy"
    assert packet["owner"] == "operator"
    assert packet["decision"] is None
    assert packet["decision_is_null"] is True
    assert packet["agent_must_not_choose_the_operator_answer"] is True
    assert packet["packet_input"].startswith(
        "data/integration/ci_run_displacement_operator_packet.json#sha256:"
    )

    assert preflight["n_owner_displacement_blocking_rows"] == 1
    blocked = preflight["owner_displacement_blocking_rows"][0]
    assert blocked["run_id"] == 47768197942
    assert blocked["head_sha"] == "09504a5c420927b59f2000d2eb93161a2885635e"
    assert blocked["conclusion"] == "cancelled"
    assert blocked["matrix_shape"] == "one_job_cancelled_one_job_success"
    assert blocked["latest_listed_run"]["run_id"] == 47768197942
    assert blocked["latest_listed_run"]["job_conclusions"] == {
        "validate (3.12)": "success",
        "validate (3.15)": "cancelled",
    }
    assert blocked["canonical_observation_in_committed_receipt"] == {
        "commit": "09504a5c420927b59f2000d2eb93161a2885635e",
        "run_id": 47754479990,
        "conclusion": "success",
        "green_on_every_matrix_interpreter": True,
        "exact_committed_observation": True,
    }
    assert blocked["mechanical_refusal_under_current_storage_rule"] == (
        "the latest run 47768197942 of 09504a5c420927b59f2000d2eb93161a2885635e "
        "is in the conversion but a canonical observation already exists"
    )

    assert preflight["n_rows_requiring_latest_exact_evidence_in_same_conversion"] == 1
    latest = preflight["rows_requiring_latest_exact_evidence_in_same_conversion"][0]
    assert latest["run_id"] == 48039728855
    assert latest["latest_listed_run"]["run_id"] == 48060262334
    assert latest["latest_listed_run"]["conclusion"] == "success"
    assert latest["latest_listed_run"]["job_conclusions"] == {
        "validate (3.12)": "success",
        "validate (3.15)": "success",
    }
    assert latest["latest_listed_run"]["ledger_projection_not_evidence"] is True
    assert latest["required_exact_evidence_to_complete_latest"] == {
        "run_id": 48060262334,
        "head_sha": "5ad5fa00af7d79d63f162390068572f82b9f7c35",
        "conclusion": "success",
        "required_role": "ancestor_green_evidence_in_same_conversion",
        "ledger_projection_not_evidence": True,
    }
    assert latest["mechanical_refusal_under_current_storage_rule"] == (
        "run rows of 5ad5fa00af7d79d63f162390068572f82b9f7c35 do not include "
        "latest listed run 48060262334, and that run is not already exact canonical "
        "evidence: include it in the same conversion"
    )

    rows = {row["run_id"]: row for row in data["inventory"]["rows"]}
    ordinary = rows[48170814487]["same_commit_storage_preflight"]
    assert ordinary["state"] == "ordinary_storage_shape_under_current_rule"
    assert ordinary["projected_write_mode_if_refusal_is_resolved"] == "canonical"
    assert ordinary["owner_decision_required_before_write"] is False
    assert (
        rows[48039728855]["same_commit_storage_preflight"][
            "projected_write_mode_if_refusal_is_resolved"
        ]
        == "supplementary_same_commit"
    )

    preconditions = {row["id"]: row for row in data["execution_preconditions"]}
    assert preconditions["latest_run_completeness"]["state"] == (
        "unsatisfied_in_committed_ledger_projection"
    )
    assert preconditions["same_commit_canonical_storage_policy"]["state"] == (
        "blocked_owner_displacement_decision_null"
    )
    assert (
        "never answers it"
        in preconditions["same_commit_canonical_storage_policy"]["machine_reading"]
    )


@needs_git_checkout
def test_cancellation_failure_timeout_and_unknown_stay_distinct() -> None:
    rows = {row["run_id"]: row for row in rr.inventory(ROOT)["inventory"]["rows"]}
    assert rows[47768197942]["ledger_projection"]["matrix_shape"] == (
        "one_job_cancelled_one_job_success"
    )
    assert rows[47768197942]["conclusion"] == "cancelled"
    assert rows[48039728855]["ledger_projection"]["matrix_shape"] == (
        "one_job_cancelled_one_job_success"
    )
    assert rows[48039728855]["permanent_cancellation_kind"]["holds_now"] is False
    assert rows[48039728855]["permanent_cancellation_kind"]["why_not_or_not_applicable"] == (
        "job validate (3.12) concluded success or a failed test/failure progress marker was read"
    )
    assert rows[47798101625]["conclusion"] == "failure"
    assert rows[47798101625]["ledger_projection"]["matrix_shape"] == (
        "one_job_cancelled_one_job_failure"
    )
    superseded = rows[48146286596]
    assert superseded["ledger_projection"]["matrix_shape"] == "all_jobs_cancelled"
    assert superseded["ledger_projection"]["pytest_failure_error_progress_markers"] == {
        "validate (3.12)": 4,
        "validate (3.15)": 11,
    }
    assert superseded["permanent_cancellation_kind"]["holds_now"] is False
    assert (
        "failure progress marker was read"
        in superseded["permanent_cancellation_kind"]["why_not_or_not_applicable"]
    )
    for row in rows.values():
        timeout_state = row["ledger_projection"]["timeout_state"]
        if "cancelled" in row["ledger_projection"]["job_conclusions"].values():
            assert timeout_state.startswith("unknown_not_inferred")
            assert "cancellation is not proof of timeout" in timeout_state
        else:
            assert timeout_state == "not_applicable_no_cancelled_run_or_job_in_projection"
        assert row["ledger_projection"]["unread_detail_state"].startswith("unknown:")
        assert row["ledger_projection"]["projection_not_evidence"] is True
    assert "timeout is never inferred" in rr.inventory(ROOT)["preservation_rule"]


@needs_git_checkout
def test_the_offline_candidate_shape_names_all_rows_without_calling_the_candidate_green() -> None:
    synthetic_sha = "f" * 40
    candidate = rr.candidate_readiness(
        ROOT,
        synthetic_sha,
        99999999999,
        synthetic_green_ancestors=rr.merged_runs.ancestors(ROOT, "HEAD"),
    )
    assert candidate["schema"] == "contabench.ci_recursive_conversion_candidate_readiness.v1"
    assert candidate["candidate_not_green_by_this_reader"] is True
    assert candidate["conversion_executed_by_this_reader"] is False
    assert candidate["n_rows"] == 88
    assert candidate["n_exact_fetch_required"] == 88
    assert {row["run_id"] for row in candidate["rows"]} == set(EXPECTED_ROWS)
    assert {row["state"] for row in candidate["rows"]} == {"exact_fetch_required"}
    command = candidate["fetch_command"]
    assert command is not None
    for run_id in EXPECTED_ROWS:
        assert f":{run_id}" in command
    assert f"--green-sha {synthetic_sha}" in command
    assert "--green-run-id 99999999999" in command
    assert "faithful local validation receipt" in " ".join(
        candidate["external_green_preconditions_uninspected"]
    )
    assert "completed success" in " ".join(candidate["external_green_preconditions_uninspected"])
