"""Offline execution planning for recursive CI conversion debt.

The exact rows are integration machinery only. No test here fetches a run, calls a model,
builds `test_frozen`, or treats the synthetic green candidate as validation evidence.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from collections import Counter
from pathlib import Path

import pytest
from history import missing_history

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location(
        "_ci_conversion_execution", ROOT / "scripts" / "ci_conversion_execution.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ce = _script()


def _needs_history() -> None:
    if not (ROOT / ".git").exists():
        pytest.skip("no git history in this copy")
    if (
        subprocess.run(
            ["git", "rev-parse", "--is-shallow-repository"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        == "true"
    ):
        missing_history("this clone is shallow")


def test_the_wave13_execution_spec_is_exact_and_claims_no_hosted_conclusion() -> None:
    spec = ce.load_spec(ROOT)
    rows = {row["run_id"]: row for row in spec["wave13_reconciled_rows"]}
    assert set(rows) == {
        47671726041,
        47671871545,
        47672325215,
        47674027549,
        47675292161,
        47679986516,
        47684270508,
        47684497671,
    }
    assert rows[47684270508]["head_sha"] == "ea694be1b33eea401d396b765acdb042f9b2c035"
    assert rows[47684270508]["reported_conclusion"] == "cancelled"
    assert rows[47684497671]["head_sha"] == "363b93d6e7a4d7b2abe6421dba21df3982e12ee7"
    assert rows[47684497671]["reported_conclusion"] == "failure"
    assert "not hosted evidence" in spec["what"]
    assert rows[47684270508]["kind"] == "permanent_cancellation"
    assert "Never rewrite the cancellation as failure" in rows[47684270508]["conversion_handling"]
    assert rows[47684497671]["kind"] == "temporary"
    assert "No job log is committed" in rows[47684497671]["basis"]


def test_the_wave14_execution_spec_carries_four_concluded_rows_and_no_pending_row() -> None:
    spec = ce.load_spec(ROOT)
    assert spec["schema"] == "contabench.ci_conversion_execution_combined_spec.v1"
    assert spec["input_files"] == [ce.WAVE13_SPEC, ce.WAVE14_SPEC]
    rows = {row["run_id"]: row for row in spec["wave14_reconciled_rows"]}
    assert set(rows) == {47706642379, 47711141770, 47712690157, 47713778590}
    assert rows[47706642379]["head_sha"] == "aadeeee9aa342be125540ff5e3b042f0f8c71706"
    assert rows[47706642379]["reported_conclusion"] == "failure"
    assert rows[47711141770]["head_sha"] == "7f31c489fd79b9d126affe2240fa9790232a950e"
    assert rows[47711141770]["reported_conclusion"] == "cancelled"
    assert rows[47712690157]["head_sha"] == "0c9986f856a2845966bca1be930ed223bc525fe9"
    assert rows[47712690157]["reported_conclusion"] == "cancelled"
    assert rows[47713778590]["head_sha"] == "3619555ef9e5d2508b655d48f6c4734f181ecadf"
    assert rows[47713778590]["reported_conclusion"] == "cancelled"
    assert "maximum execution time" in rows[47713778590]["basis"]
    assert {row["kind"] for row in rows.values()} == {"temporary", "permanent_cancellation"}
    assert rows[47706642379]["kind"] == "temporary"
    assert rows[47713778590]["kind"] == "temporary"
    assert rows[47711141770]["kind"] == "permanent_cancellation"
    assert rows[47712690157]["kind"] == "permanent_cancellation"
    assert spec["pending_rows"] == []
    assert "currently has none" in spec["wave14_what"]


def test_the_execution_self_check_passes_without_calling_head_green() -> None:
    _needs_history()
    result = ce.self_check(ROOT)
    assert result["passed"] is True, result["problems"]
    assert result["schema"] == "contabench.ci_conversion_execution_check.v4"
    assert result["fixed_pre_conversion_input"] == {
        "commit": "09504a5c420927b59f2000d2eb93161a2885635e",
        "read_from_git_object": True,
        "not_reconstructed_by_hand": True,
    }
    assert result["n_base_temporary_rows"] == 67
    assert result["n_red_fetch_rows"] == 67
    assert result["uses_synthetic_green_run_id"] == 99999999999
    assert result["pending_rows_in_committed_input"] == 0
    assert "synthetic descendant" in result["what"]


def test_the_execution_plan_names_every_exact_row_and_preserves_cancellation() -> None:
    _needs_history()
    plan = ce.build_execution_plan(
        ROOT,
        ce._SYNTHETIC_GREEN_SHA,
        99999999999,
        synthetic_green_ancestors=ce.merged_runs.ancestors(ROOT, "HEAD"),
        state=ce.wave16_pre_conversion_state(ROOT),
    )
    assert plan["green_candidate"]["not_green_by_this_plan"] is True
    assert plan["base_conversion_rows"]["n_rows"] == 67
    assert plan["base_conversion_rows"]["n_exact_fetch_required"] == 67
    assert plan["n_red_fetch_rows"] == 67
    assert plan["execution_blocked_by_pending_rows"] == []
    command = plan["execution_command"]
    assert command is not None
    for run_id in (
        47641496560,
        47656872124,
        47671726041,
        47671871545,
        47672325215,
        47674027549,
        47675292161,
        47679986516,
        47684497671,
        47688612071,
        47689901615,
        47690584196,
        47691211810,
        47691602468,
        47692152008,
        47700441223,
        47706642379,
        47713778590,
        47718474278,
        47718810530,
        47719236103,
        47719728731,
        47719807482,
        47720801662,
        47721819519,
        47723682258,
        47730124607,
        47734792995,
    ):
        assert f":{run_id}" in command
    assert ":47684270508" not in command
    for run_id in (47721237363, 47723097040, 47734172214):
        assert f":{run_id}" not in command
    assert ("--green-evidence 2320a6dffd7be64e7a3c562e557034a5428a214c:47666025729") in command
    assert "--green-run-id 99999999999" in command
    wave13 = {row["run_id"]: row for row in plan["wave13_reconciled_rows"]}
    assert wave13[47684270508]["state"] == "permanent_cancellation_kind_committed"
    wave14 = {row["run_id"]: row for row in plan["wave14_reconciled_rows"]}
    assert wave14[47706642379]["state"] == "exact_fetch_required"
    assert wave14[47713778590]["state"] == "exact_fetch_required"
    assert wave14[47711141770]["state"] == "permanent_cancellation_kind_committed"
    assert wave14[47712690157]["state"] == "permanent_cancellation_kind_committed"
    assert "cancelled run or job" in plan["preservation_rule"]
    assert "failure remains a failure" in plan["preservation_rule"]
    assert "successful run is never passed as red debt" in plan["preservation_rule"]
    assert "wave-14 content" not in plan["blocked_today_because"]
    assert "integrated content head" in plan["blocked_today_because"]


def _receipt_run_rows(receipt: dict) -> list[dict]:
    rows = []
    for observation in receipt["observations"]:
        rows.append(observation)
        rows.extend(observation.get("other_observed_runs_of_this_commit", []))
    return rows


def test_the_wave16_conversion_record_is_exactly_answered_by_committed_evidence() -> None:
    """The executed conversion, not a reconstructed count: every fetched row points at exact
    evidence of the same run, cancellation and failure stay distinct, the green answer is the
    exact wave-16 hosted run, and no typed prose claim was erased."""
    _needs_history()
    report = json.loads(
        (ROOT / "data/integration/ci_conversion_fetch_wave16.json").read_text(encoding="utf-8")
    )
    assert report["schema"] == "contabench.ci_red_green_conversion_fetch.v2"
    assert report["writes_completed_after_every_network_read"] is True
    assert report["not_a_receipt_or_validation"] is True
    assert report["self_evidence"] is False
    red = report["red"]
    assert len(red) == 67
    assert Counter(row["conclusion"] for row in red) == {"failure": 53, "cancelled": 14}
    assert Counter(row["storage"] for row in red) == {
        "canonical": 66,
        "supplementary_same_commit": 1,
    }
    assert report["ancestor_green_evidence"] == [
        {
            "sha": "2320a6dffd7be64e7a3c562e557034a5428a214c",
            "run_id": 47666025729,
            "conclusion": "success",
            "storage": "canonical",
            "job_conclusions": {
                "validate (3.12)": "success",
                "validate (3.15)": "success",
            },
            "logs_written": report["ancestor_green_evidence"][0]["logs_written"],
        }
    ]
    assert report["green"]["sha"] == "09504a5c420927b59f2000d2eb93161a2885635e"
    assert report["green"]["run_id"] == 47754479990
    assert report["green"]["conclusion"] == "success"
    assert report["green"]["job_conclusions"] == {
        "validate (3.12)": "success",
        "validate (3.15)": "success",
    }

    receipt = json.loads((ROOT / "data/manifests/ci_receipt.json").read_text(encoding="utf-8"))
    observations = {row["run"]["id"]: row for row in _receipt_run_rows(receipt)}
    for row in [*red, *report["ancestor_green_evidence"], report["green"]]:
        assert row["run_id"] in observations, row["run_id"]
        observation = observations[row["run_id"]]
        assert observation["commit"] == row["sha"]
        assert observation["run"]["conclusion"] == row["conclusion"]
        base = ROOT / "data/manifests/ci_evidence" / row["sha"]
        if row.get("storage") == "supplementary_same_commit":
            base = base / "runs" / str(row["run_id"])
        assert json.loads((base / "run.json").read_text(encoding="utf-8"))["id"] == row["run_id"]
        assert (
            json.loads((base / "run.json").read_text(encoding="utf-8"))["conclusion"]
            == row["conclusion"]
        )
        for log_name in row["logs_written"]:
            log = base / log_name
            assert log.is_file() and log.stat().st_size > 0
    assert observations[47754479990]["green_on_every_matrix_interpreter"] is True

    justifications = json.loads(
        (ROOT / "data/manifests/ci_merged_run_justifications.json").read_text(encoding="utf-8")
    )["justifications"]
    red_ids = {row["run_id"] for row in red}
    assert not red_ids & {row["run_id"] for row in justifications}
    # The regression is scoped to the immutable pre-conversion input. Wave-17 recording
    # legitimately added later temporary rows after that input was converted; those rows are
    # separate debt and must not make the executed wave-16 conversion look unexecuted.
    pre_conversion = ce.wave16_pre_conversion_state(ROOT)
    pre_conversion_temporary = {
        row["run_id"]
        for row in pre_conversion["justifications"]["justifications"]
        if row["kind"] == "disclosed_until_first_green_descendant"
    }
    assert red_ids == pre_conversion_temporary
    current_temporary = {
        row["run_id"]
        for row in justifications
        if row["kind"] == "disclosed_until_first_green_descendant"
    }
    assert not current_temporary & pre_conversion_temporary

    before_text = subprocess.run(
        [
            "git",
            "show",
            "09504a5c420927b59f2000d2eb93161a2885635e:data/manifests/ci_evidence/prose_claims.json",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    before_claims = json.loads(before_text)["claims"]
    now_claims = json.loads(
        (ROOT / "data/manifests/ci_evidence/prose_claims.json").read_text(encoding="utf-8")
    )["claims"]
    assert all(claim in now_claims for claim in before_claims)


CORRECTED_CANCELLATION_TEMPORARY_ROWS = {
    47786888699: ("9890fb031f07f6f32338388c09207be756421f6d", "cancelled", "DECISIONS.md D288"),
    47794311386: ("f3f516f4fae46f27c58b8e001d75f4ed30144d12", "cancelled", "DECISIONS.md D288"),
    48015976002: ("c74554d60d4df33f8adfea694a6a18be92756769", "cancelled", "DECISIONS.md D288"),
    48026109057: ("1152e49812b95cd1b975dc381764b83f4c8f17e4", "cancelled", "DECISIONS.md D288"),
    48067992869: ("d94314b4fe75aae3da63510a455f71f4295504c6", "cancelled", "DECISIONS.md D288"),
}


WAVE17_TEMPORARY_ROWS = {
    47768197942: ("09504a5c420927b59f2000d2eb93161a2885635e", "cancelled", "DECISIONS.md D270"),
    47772365625: ("b823061c0995a65e5860593df0f47c6a1d4e9068", "failure", "DECISIONS.md D270"),
    47772389881: ("19052b1aaf351467dbc36d7133398a5d530bf760", "failure", "DECISIONS.md D270"),
    47772756079: ("7026222be07df14c4c2c2214796690e6edd64a3b", "failure", "DECISIONS.md D270"),
    47773681228: ("da1e422615ab8f6c5e7f8fdfdf6851314d2aca30", "failure", "DECISIONS.md D270"),
    47774200532: ("ee5ad6029c195b00841db51e9b30ba8f8b7b3397", "failure", "DECISIONS.md D270"),
    47774715290: ("b7f6c79b4e37315640c36b79d67511d68c2e0423", "failure", "DECISIONS.md D270"),
    47784041335: ("044a3bdc9c753d64544e8a9a2488402a9a3d8eac", "failure", "DECISIONS.md D270"),
    47798101625: ("f3262dd7d06087a5678e30de25e1827ba643b545", "failure", "DECISIONS.md D271"),
}

WAVE18_TEMPORARY_ROWS = {
    48002921515: ("9766066f84628340ca166e34bd2fb433528c31f4", "failure", "DECISIONS.md D277"),
    48003034027: ("3c8382c8bcaf727a2ae5f82203905ef1ebad8365", "failure", "DECISIONS.md D277"),
    48003573518: ("0bf19557478e3eb8a7eac3ca93247d75632c2ade", "failure", "DECISIONS.md D277"),
    48004477179: ("9c7894bcc3e24d695b8e6cd9fd30b4b2c1ec6eac", "failure", "DECISIONS.md D277"),
    48006515439: ("58f799f0af87c18b384f54e1d93d7e3fa47287a1", "failure", "DECISIONS.md D277"),
    48007450330: ("659868a146f83dd1759a5f92d6cdda4c4d25d739", "failure", "DECISIONS.md D277"),
    48019151562: ("b2dd9d173181e9900c98f48b54b14379d1a1fc51", "failure", "DECISIONS.md D277"),
    48039728855: ("5ad5fa00af7d79d63f162390068572f82b9f7c35", "cancelled", "DECISIONS.md D279"),
}


WAVE19_TEMPORARY_ROWS = {
    48060896030: ("40440f911fe26a7f45fb3648df416ca06960b183", "failure", "DECISIONS.md D285"),
    48061312655: ("24afd4756def0ebaa4b0461925c3ca78d204b6b8", "failure", "DECISIONS.md D285"),
    48067762369: ("3fb434809b284b95be9f49facf9b429435997f32", "failure", "DECISIONS.md D285"),
    48067814899: ("e749b8afb71cb688bea936065f51a222fcb259a7", "cancelled", "DECISIONS.md D285"),
    48067867921: ("1756929c02544308eb48984427b1e61ba8fa5e9f", "failure", "DECISIONS.md D285"),
    48067948843: ("1dace1f490460072a34f42e06c1688da1d13e10e", "cancelled", "DECISIONS.md D285"),
    48068579966: ("9033c4e448722b9296f43fa0a8d5daca10d29049", "failure", "DECISIONS.md D285"),
    48068598098: ("e47b12b8e0bf8ba41279e1d05d107609b373bf02", "failure", "DECISIONS.md D285"),
    48070070787: ("6a795114b277fd88fc220a3911d0f271c59bbe98", "failure", "DECISIONS.md D285"),
    48073394752: ("a69dcb034a031a8dc5d32bfe52c6cf50db73e9b9", "failure", "DECISIONS.md D285"),
    48075445570: ("421405b8facb2676c80ecf2cdc606d243aafc4bf", "cancelled", "DECISIONS.md D285"),
    48075836438: ("242d1dab8462d1793cc673dc62e7a0d052c52125", "failure", "DECISIONS.md D285"),
    48076868261: ("498f8c976aa099a77dd7f0ec076d5fbc8e64fdbe", "cancelled", "DECISIONS.md D285"),
    48088280740: ("ee237d18fc750aa0bee08e01acfef1e51a730094", "failure", "DECISIONS.md D285"),
    48091237572: ("2452a084fc7de9507f48a5accbe1707dcd39fb84", "failure", "DECISIONS.md D285"),
    48092043043: ("fbf0a5e8f9110cc535636aa56d39d55e76a2e577", "failure", "DECISIONS.md D285"),
    48093080803: ("c47b05de4b3e70b5af6138bce037598c52c96f3c", "failure", "DECISIONS.md D285"),
    48093702241: ("2fbb4c5f7f2e9a2f3c489f77a12cf4bc7769585f", "failure", "DECISIONS.md D285"),
    48094263279: ("9c7b4df0bacaf3c39feb0b8a22a61d0b6f571a04", "failure", "DECISIONS.md D285"),
    48095337051: ("55b496b1f6b9f21812058158799411508888879f", "failure", "DECISIONS.md D285"),
    48096148211: ("364bf666ae8072594c1a3fa4e5c9dd620c4ebe21", "failure", "DECISIONS.md D285"),
    48111084213: ("d37dceee096e0c1ac1a8d0dc905a24d153812b6a", "failure", "DECISIONS.md D286"),
    48132347640: ("1c5b8b6ad1cfae6203830f5baa96769d9f368a78", "failure", "DECISIONS.md D287"),
    48146286596: ("118c4c4e82fbcc4c0bfa4da0d38a85f01c3cb86e", "cancelled", "DECISIONS.md D288"),
    48149000013: ("6bffc9105af64c696a1cf4166eca6e1a1bc82f2a", "failure", "DECISIONS.md D288"),
    48168782883: ("91dcd9145fc1f0172c21a99a7e7eaa7d18d502aa", "cancelled", "DECISIONS.md D289"),
    48170814487: ("ec19f092daad77404c046808b6bacb921fe9e880", "failure", "DECISIONS.md D289"),
    48207572902: ("34a0846dc43ad0a880c924ddb79fcca09610add9", "failure", "DECISIONS.md D291"),
    48213460022: ("4d4036a94fef02bc6e9a566152afc5d06c86d5b6", "failure", "DECISIONS.md D292"),
    48207513820: ("3bbda888f3b869f44da9ea5d2bdebb9f7920e570", "failure", "DECISIONS.md D295"),
    48205228876: ("b7772b4f606fb01b826d5c1d42c5cfaf4327ba9e", "failure", "DECISIONS.md D300"),
    48206091902: ("306f6550a1729f98dabcc2f03b16715ee3f3c3d9", "failure", "DECISIONS.md D300"),
    48207281959: ("c9549ebf5ecac4caff978b588c5ad84365e92a16", "failure", "DECISIONS.md D300"),
    48207466387: ("19580f33c774dac9f2b098d8190820cad8e2e750", "failure", "DECISIONS.md D300"),
    48207739402: ("34f042a4e37cedf3cae2eee63b39b98a0f6eef37", "cancelled", "DECISIONS.md D300"),
    48208438673: ("4f9a89c6b8387452397846eae3b54d7180e82bbd", "failure", "DECISIONS.md D300"),
    48216104647: ("d67532d8413498a549da54253691bdbf073cf560", "failure", "DECISIONS.md D300"),
    48217417057: ("de9906848ad193a350c35dd2209bda93138055e0", "failure", "DECISIONS.md D300"),
    48220746593: ("3f43d75b4b97c7dc24a28969a8aebf7ba46a18cc", "failure", "DECISIONS.md D300"),
    48233465111: ("2095b47ee02aeea7b5574b8700436acfec207c0c", "failure", "DECISIONS.md D300"),
    48234276226: ("edf23b03d01c5a020eeb75f69bbee16f1fdc038e", "failure", "DECISIONS.md D300"),
    48237546041: ("8058f1cb2639bd2954d460a6f622aad14cde8ee5", "cancelled", "DECISIONS.md D300"),
    48237630373: ("f48229b5415752f489780da893795dfe3305565a", "failure", "DECISIONS.md D300"),
    48241849442: ("8cab0930e5377ee58e8d1bc533a7d240a0f2bdb6", "failure", "DECISIONS.md D300"),
    48252709883: ("098958e44e92b9128049f1f3eeef8af6a71f61c4", "failure", "DECISIONS.md D302"),
}


WAVE21_TEMPORARY_ROWS = {
    48265925763: ("fd19329523905168b2fd487905b59d3e85865e6c", "cancelled", "DECISIONS.md D304"),
    48265961618: ("cd7f1801f5a664e64ca100ca8405a458a1961813", "failure", "DECISIONS.md D304"),
    48266693016: ("9bc487e23e3378992bde7153fef7314ee924274c", "cancelled", "DECISIONS.md D304"),
    48266708456: ("3d37b0e504bafa4e8ed2ab8931f915f04cd33ecd", "failure", "DECISIONS.md D304"),
    48267117502: ("a995c5d8348b2918f0760bbc25f9ada8879cc3aa", "failure", "DECISIONS.md D304"),
    48267277540: ("769da666c2cf06718000bd353aa6cd936cc7971c", "cancelled", "DECISIONS.md D304"),
    48267547584: ("3155c02b5d1560a424dfd7e1211894d7b128d5c6", "failure", "DECISIONS.md D304"),
    48267573387: ("3aced48d483e38451fcf4e847f65df769b3da5c7", "failure", "DECISIONS.md D304"),
    48267658031: ("2e4a5d19ac0998c1c950ad8a181a3c7797493e28", "failure", "DECISIONS.md D304"),
    48271963789: ("098958e44e92b9128049f1f3eeef8af6a71f61c4", "failure", "DECISIONS.md D304"),
    48272562813: ("fb972451ab15c6bd867ecd060ddbb8087c879d04", "failure", "DECISIONS.md D304"),
    48273353632: ("48adc22648891aa47a50ecfcf95eca36f3c0131f", "failure", "DECISIONS.md D304"),
    48274992055: ("682c435a53884c035c603b10e4277f8bb6dbde36", "failure", "DECISIONS.md D304"),
    48298465134: ("93d114731c8809015574dc64ef6237d58d961619", "failure", "DECISIONS.md D304"),
    48314983788: ("3909cbaa887e2826a6355cc8e3fc85013a3267ae", "cancelled", "DECISIONS.md D304"),
    48317104623: ("5e239b8e2701097f4657afaab7cf52458f0c1169", "cancelled", "DECISIONS.md D304"),
    48318265920: ("377b29fdb18c17afaa141409cf7b7b7675f19cb3", "failure", "DECISIONS.md D304"),
    48319131024: ("79667bbd6a5837c0734fd7df4061a8b64aeed364", "failure", "DECISIONS.md D304"),
    48370925146: ("1b8371b0148d3f0c1ba7e700e48fc3a0401be4e4", "failure", "DECISIONS.md D305"),
    48392930364: ("4377c903138dfab49878b863aeb03e576907f7ce", "failure", "DECISIONS.md D306"),
    48410104213: ("ece0beb6c567b13022fe85e6adec0000a0b70c91", "failure", "DECISIONS.md D307"),
}


def test_the_current_temporary_rows_are_visible_disclosed_debt_with_exact_expiry_state() -> None:
    """Pin the current temporary CI debt exactly, with the wave-17 nine a named subset.

    The wave-17 rows remain because no green observed strict descendant of their commits
    exists. Wave-18 adds exactly the six merged lane-tip failures and intermediate integrated
    failure 48019151562 under D277, plus final successor-run cancellation 48039728855 under
    D279. Wave-19 adds exactly twenty-one lane/integration rows under D285 and one post-integration validation failure row under D286 and one post-repair validation failure row under D287, plus one superseded cancellation row and one follower-repair validation failure row under D288. D288 also corrects eleven whole-cancelled rows formerly carried under the permanent-cancellation kind back into temporary debt because pytest failure/error progress markers were read in their immutable logs; they are pinned separately so the correction cannot disappear. D289 then observes exactly the six of those eleven that already had a green observed strict descendant (they are observations that are not green, no longer temporary rows) and adds one superseded cancellation row and one completed failure row of the two D288 recording commits. Wave-20 adds exactly the completed failure row of the first D290 recording checkpoint under D291 and the completed failure row of the D291 recording checkpoint under D292. This test pins the rows so debt is neither erased nor silently
    converted, and so it cannot grow or shrink without a deliberate edit. It asserts three
    things exactly: these are the only
    `disclosed_until_first_green_descendant` rows in the ledger justifications; each is
    disclosed as a typed prose claim of the same run, commit and conclusion; and no remaining temporary row has a green observed strict descendant. Nothing here converts a row, calls a row green or treats a typed claim as evidence."""
    _needs_history()
    expected = {
        **CORRECTED_CANCELLATION_TEMPORARY_ROWS,
        **WAVE17_TEMPORARY_ROWS,
        **WAVE18_TEMPORARY_ROWS,
        **WAVE19_TEMPORARY_ROWS,
        **WAVE21_TEMPORARY_ROWS,
    }
    justifications = json.loads(
        (ROOT / "data/manifests/ci_merged_run_justifications.json").read_text(encoding="utf-8")
    )["justifications"]
    temporary = {
        row["run_id"]: row
        for row in justifications
        if row["kind"] == "disclosed_until_first_green_descendant"
    }
    assert set(temporary) == set(expected)
    for run_id, (head_sha, conclusion, stated_in) in expected.items():
        row = temporary[run_id]
        assert (row["head_sha"], row["conclusion"]) == (head_sha, conclusion)
        assert stated_in in row["stated_in"]

    claims = json.loads(
        (ROOT / "data/manifests/ci_evidence/prose_claims.json").read_text(encoding="utf-8")
    )["claims"]
    for run_id, (head_sha, conclusion, _stated_in) in expected.items():
        assert any(
            claim.get("run_id") == run_id
            and claim.get("head_sha") == head_sha
            and claim.get("claimed_conclusion") == conclusion
            for claim in claims
        ), f"run {run_id} is not disclosed as a typed prose claim"

    receipt = json.loads((ROOT / "data/manifests/ci_receipt.json").read_text(encoding="utf-8"))
    observations = _receipt_run_rows(receipt)
    assert not {run_id for run_id in expected} & {row["run"]["id"] for row in observations}, (
        "a temporary row is already an exact observation: convert it, do not carry it as debt"
    )
    green_commits = sorted(
        {row["commit"] for row in observations if row["green_on_every_matrix_interpreter"]}
    )
    ancestors_of_green = {
        commit: ce.merged_runs.ancestors(ROOT, commit) for commit in green_commits
    }
    expired_by_d288_correction: set[int] = set()  # D289 observed the six exactly
    for run_id, (head_sha, _conclusion, _stated_in) in expected.items():
        descendants = [
            commit
            for commit in green_commits
            if head_sha != commit and head_sha in ancestors_of_green[commit]
        ]
        if run_id in expired_by_d288_correction:
            assert descendants, (
                f"run {run_id} of {head_sha[:12]} lost the green strict descendant that makes "
                "its correction state exact"
            )
        else:
            assert not descendants, (
                f"run {run_id} of {head_sha[:12]} has a green observed strict descendant: "
                "the row is expired and must be observed or converted, not carried as debt"
            )


def test_corrected_whole_cancelled_rows_are_temporary_not_permanent() -> None:
    """Keep failure-progress cancellations distinct from the narrow clean-cancellation kind."""
    rows = json.loads(
        (ROOT / "data/manifests/ci_merged_run_justifications.json").read_text(encoding="utf-8")
    )["justifications"]
    by_id = {row["run_id"]: row for row in rows}
    for run_id in (48015976002, 48026109057, 48067992869):
        row = by_id[run_id]
        assert row["conclusion"] == "cancelled"
        assert row["kind"] == "disclosed_until_first_green_descendant"
        assert "correcting the permanent-cancellation row" in row["stated_in"]
    assert 48015976002 in CORRECTED_CANCELLATION_TEMPORARY_ROWS
    assert 48026109057 in CORRECTED_CANCELLATION_TEMPORARY_ROWS
    assert 48067992869 in CORRECTED_CANCELLATION_TEMPORARY_ROWS
    superseded = by_id[48146286596]
    assert superseded["conclusion"] == "cancelled"
    assert superseded["kind"] == "disclosed_until_first_green_descendant"
    assert 48146286596 in WAVE19_TEMPORARY_ROWS


def test_a_pending_row_blocks_another_descendant_but_not_the_exact_candidate_shape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Plant the unresolved mechanism in memory only; the committed wave-14 input has none."""
    _needs_history()
    real_load_spec = ce.load_spec
    pending_row = {
        "run_id": 48800000000,
        "head_sha": "0c9986f856a2845966bca1be930ed223bc525fe9",
        "reported_status": "in_progress",
        "basis": "planted in memory only. No conclusion is claimed.",
    }

    def fake_load_spec(root: Path):
        spec = real_load_spec(root)
        spec["pending_rows"] = [pending_row]
        return spec

    monkeypatch.setattr(ce, "load_spec", fake_load_spec)
    head_ancestors = ce.merged_runs.ancestors(ROOT, "HEAD")
    blocked = ce.build_execution_plan(
        ROOT,
        ce._SYNTHETIC_GREEN_SHA,
        99999999999,
        synthetic_green_ancestors=head_ancestors,
        state=ce.wave16_pre_conversion_state(ROOT),
    )
    assert blocked["execution_command"] is None
    assert blocked["execution_blocked_by_pending_rows"] == [
        {
            "run_id": 48800000000,
            "head_sha": "0c9986f856a2845966bca1be930ed223bc525fe9",
            "state": "resolution_required_before_execution",
        }
    ]
    assert blocked["pending_rows"][0]["blocks_execution_command"] is True

    pending_row.update(
        head_sha=ce._SYNTHETIC_GREEN_SHA,
        run_id=99999999999,
    )
    candidate = ce.build_execution_plan(
        ROOT,
        ce._SYNTHETIC_GREEN_SHA,
        99999999999,
        synthetic_green_ancestors=head_ancestors,
        state=ce.wave16_pre_conversion_state(ROOT),
    )
    assert candidate["pending_rows"][0]["state"] == "answering_green_candidate"
    assert candidate["execution_blocked_by_pending_rows"] == []
    assert candidate["execution_command"] is not None
    assert ":48800000000" not in candidate["execution_command"]


def test_a_candidate_that_is_the_final_wave13_commit_refuses_self_evidence() -> None:
    _needs_history()
    plan = ce.build_execution_plan(
        ROOT,
        "363b93d6e7a4d7b2abe6421dba21df3982e12ee7",
        99999999999,
        state=ce.wave16_pre_conversion_state(ROOT),
    )
    wave13 = {row["run_id"]: row for row in plan["wave13_reconciled_rows"]}
    assert wave13[47684497671]["state"] == "refused_self_evidence"
    assert wave13[47684270508]["state"] == "permanent_cancellation_kind_committed"
    assert ":47684497671" not in plan["execution_command"]
    assert ":47684270508" not in plan["execution_command"]


def test_the_planner_is_offline_and_the_specs_are_not_manifest_outputs() -> None:
    source = (ROOT / "scripts" / "ci_conversion_execution.py").read_text(encoding="utf-8")
    assert "_gh(" not in source
    assert "urllib" not in source
    assert "write_text" not in source
    wave13 = json.loads((ROOT / ce.WAVE13_SPEC).read_text(encoding="utf-8"))
    wave14 = json.loads((ROOT / ce.WAVE14_SPEC).read_text(encoding="utf-8"))
    assert wave13["schema"] == "contabench.ci_conversion_execution_spec.v2"
    assert wave14["schema"] == "contabench.ci_conversion_execution_wave14_spec.v1"
