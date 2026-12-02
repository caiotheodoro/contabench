"""Wave-2 rehearsal infrastructure: config records, staged plan, budget, C1 design, NG wording,
provenance checks and the dry run. No test calls a model; one test closes the socket to prove it.
"""

from __future__ import annotations

import copy
import json
import re
import socket
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from contabench.analysis.confirmatory import CONDITIONS, Outcome
from contabench.rehearsal import budget, checks, conditions, dryrun, plan, wording
from contabench.rehearsal.__main__ import POLICIES, build_plan, dumps, main, rehearsal_samples
from contabench.rehearsal.config import Wave2Config, load_config, readiness

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "data/rehearsal/wave2_config.json"
MOCK_CONFIG = ROOT / "data/rehearsal/wave2_config.mock.json"
PLAN = ROOT / "data/manifests/wave2_rehearsal_plan.json"
USAGE_DIR = ROOT / "data/withdrawn/pilot_d043/llm_runs"
PACKAGE = ROOT / "src/contabench/rehearsal"


@pytest.fixture(scope="module")
def samples():
    return rehearsal_samples()


@pytest.fixture(scope="module")
def mock_config() -> Wave2Config:
    return load_config(MOCK_CONFIG)


@pytest.fixture(scope="module")
def frontier_only(mock_config) -> Wave2Config:
    return mock_config.model_copy(update={"models": mock_config.frontier})


def _mock_dict() -> dict:
    return json.loads(MOCK_CONFIG.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- configuration records


def test_committed_config_names_no_model_no_price_no_budget_and_is_not_ready():
    config = load_config(CONFIG)
    assert config.models == () and config.budget_usd is None and config.split == "val_cal"
    state = readiness(config)
    assert state["ready"] is False and len(state["blocking"]) >= 3


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d["providers"][0].update(api_key_env="sk-not-a-name"),
        lambda d: d["providers"][0].update(base_url="https://user:pw@mock.invalid/v1"),
        lambda d: d["providers"][0].update(base_url="https://mock.invalid/v1?key=1"),
        lambda d: d["providers"][0].update(extra_headers={"Authorization": "x"}),
        lambda d: d["providers"][0].update(api_key="x"),
        lambda d: d.update(split="test_frozen"),
        lambda d: d.update(budget_usd="100.00"),  # a budget without its source
        lambda d: d["models"][0].update(provider_id="unknown"),
        lambda d: d["models"][0].update(provider_model_allowed=[]),
        lambda d: d["models"][1].update(model_id=d["models"][0]["model_id"]),
        lambda d: d["models"][0].update(
            price={"input_usd_per_mtok": "1", "output_usd_per_mtok": "2",
                   "source_url": "http://insecure", "retrieved_on": "2026-12-02"}
        ),
    ],
)  # fmt: skip
def test_config_refuses_keys_credentials_test_frozen_and_unsourced_numbers(edit):
    data = _mock_dict()
    edit(data)
    with pytest.raises(ValidationError):
        Wave2Config.model_validate(data)


# ---------------------------------------------------------------- staged plan


def test_plan_manifest_is_what_the_tree_produces():
    built = dumps(build_plan(load_config(CONFIG), USAGE_DIR))
    assert PLAN.read_text(encoding="utf-8") == built, "run `make wave2-plan`"


def test_every_outcome_has_a_next_action_and_an_ng_state():
    assert set(plan.NEXT_ACTION) == set(Outcome) == set(wording.NG_BY_OUTCOME)
    for outcome in Outcome:
        states = wording.NG_BY_OUTCOME[outcome]
        for code, (state, reason) in zip(wording.NG_CODES, states, strict=True):
            if state == wording.LITERAL:
                assert code == "NG5"
                continue
            assert state in wording.NG_WORDING[code]
            assert (state == "not_read") == bool(reason)
    extend = {o for o, a in plan.NEXT_ACTION.items() if a.stage is not None}
    assert extend == {Outcome.K1_EXTEND, Outcome.K2_GATE_CLOSED_EXTEND, Outcome.ABLATIONS_PENDING}
    for outcome in wording.PAPER_NOT_STOPPED_BY_NG:
        assert plan.NEXT_ACTION[outcome].stage is None


def test_ng_sentences_have_no_slot_for_a_number():
    for code, by_state in wording.NG_WORDING.items():
        for state, sentence in by_state.items():
            slots = set(re.findall(r"\{(\w+)\}", sentence))
            assert slots <= {"models", "reason"}, (code, state)
            assert sentence.startswith(code)


def test_call_counts_by_hand_on_a_small_sample():
    counts = plan.call_counts(plan.SampleSize(2, 1), plan.SampleSize(4, 1), repeats=3)
    stage1 = counts["stages"]["stage1"]["by_condition"]
    assert stage1["A0"] == {"turn1": 3 * 5 * 3, "turn2": 0} == stage1["A1b"]
    assert stage1["S0"] == {"turn1": 2 * 3 * 3, "turn2": 2 * 3 * 3}
    assert counts["stages"]["stage2"]["calls"] == 3 * (2 * 4 * 3)
    assert counts["stages"]["stage1_extension"]["calls"] == 2 * (2 * 5 * 3) + 2 * (2 * 3 * 3)
    with pytest.raises(ValueError):
        plan.call_counts(plan.SampleSize(4, 1), plan.SampleSize(2, 1), repeats=3)


# ---------------------------------------------------------------- C1 wording ablation


def test_c1_changes_the_target_substring_and_nothing_else(samples):
    design = conditions.c1_design()
    assert design["adds_no_date"] and design["wording_status"] == "draft"
    assert not re.search(r"\d", conditions.TARGET_NEUTRAL)
    assert not re.search(r"\d{4}", conditions.C2_SENTENCE)
    assert re.search(r"2027", conditions.C3_SENTENCE)
    for traj in samples[0][:6]:
        for item in traj.items:
            a0 = conditions.messages(item, "A0")
            c1 = conditions.messages(item, "C1")
            assert a0[0] == c1[0]  # same system prompt: the answer contract still names the taxes
            assert c1[1]["content"] == a0[1]["content"].replace(
                conditions.TARGET_NAMED, conditions.TARGET_NEUTRAL
            )
            assert a0[1]["content"] != c1[1]["content"]
            dados = lambda text: text[text.index("DADOS") :]  # noqa: E731
            assert dados(a0[1]["content"]) == dados(c1[1]["content"]) or (
                a0[1]["content"].index("DADOS") < a0[1]["content"].index(conditions.TARGET_NAMED)
            )
            # What C1 does not remove (C1_NOT_REMOVED): old taxes are still named elsewhere.
            assert "PIS" in c1[0]["content"] or "pis" in c1[0]["content"]
            rest = c1[1]["content"].replace(conditions.TARGET_NEUTRAL, "")
            assert "ICMS" in rest and "PIS" in rest
    assert len(conditions.C1_NOT_REMOVED) == 3


def test_conditions_are_those_of_the_decision_function_and_refuse_other_items(samples):
    assert tuple(conditions.CONDITION_TABLE) == CONDITIONS
    item = samples[0][0].items[0]
    with pytest.raises(ValueError):
        conditions.messages(item, "A0", turn=2)
    with pytest.raises(ValueError):
        conditions.messages(item, "S0", turn=2)  # no first-turn answer
    with pytest.raises(ValueError):
        conditions.user_prompt(item.model_copy(update={"split": "test_frozen"}), "A0")
    with pytest.raises(ValueError):
        conditions.user_prompt(item.model_copy(update={"family": "T6_transition_calc"}), "A0")
    s0 = conditions.messages(item, "S0", turn=2, previous_answer="{}")
    assert [m["role"] for m in s0] == ["system", "user", "assistant", "user"]
    assert s0[0]["content"] == conditions.SYSTEM_PROMPT_V1


# ---------------------------------------------------------------- budget and NG9


def _priced(budget_usd: str | None) -> Wave2Config:
    data = _mock_dict()
    data["models"] = data["models"][:2]
    for m in data["models"]:
        m["max_tokens"] = 1000
        m["price"] = {
            "input_usd_per_mtok": "1.00", "output_usd_per_mtok": "10.00",
            "source_url": "https://mock.invalid/pricing", "retrieved_on": "2026-12-02",
        }  # fmt: skip
    if budget_usd is not None:
        data.update(budget_usd=budget_usd, budget_source="test fixture, not a real budget")
    return Wave2Config.model_validate(data)


def test_budget_ceiling_by_hand_and_ng9_states():
    profile = {
        "arms": {
            arm: {
                "mean_prompt_tokens_low": 100, "mean_prompt_tokens_high": 200,
                "mean_completion_tokens_low": 300, "mean_completion_tokens_high": 400,
                "max_prompt_tokens": 500,
            }
            for arm in ("arm0_parametric", "arm1b_oracle_statute")
        }
    }  # fmt: skip
    counts = plan.call_counts(plan.SampleSize(2, 1), plan.SampleSize(2, 1), repeats=1)
    # Largest path: stage 1 (15 + 15 + 6 first turns, 6 second turns) and C1-C3 (3 x 8).
    n1, n2 = 15 + 15 + 6 + 24, 6
    prompt = n1 * 500 + n2 * (500 + 1000)
    completion = (n1 + n2) * 1000
    cost = (Decimal(prompt) * 1 + Decimal(completion) * 10) / Decimal(1_000_000)
    per_model = cost.quantize(Decimal("0.01"), rounding="ROUND_CEILING")

    out = budget.estimate(counts, profile, _priced(str(2 * per_model)))
    model = out["models"]["mock/frontier-a"]
    assert model["tokens"]["ceiling"] == {"prompt": prompt, "completion": completion}
    assert model["cost_usd"]["ceiling"] == str(per_model)
    assert out["ng9"]["state"] == "not_fired"
    short = budget.estimate(counts, profile, _priced(str(2 * per_model - Decimal("0.01"))))
    assert short["ng9"]["state"] == "fired"
    assert budget.estimate(counts, profile, _priced(None))["ng9"]["state"] == "not_evaluable"
    unpriced = budget.estimate(counts, profile, load_config(MOCK_CONFIG))
    assert unpriced["ng9"]["state"] == "not_evaluable"
    assert unpriced["ceiling_cost_usd_all_models"] is None
    assert all(m["cost_usd"]["ceiling"] is None for m in unpriced["models"].values())


def test_token_profile_reads_the_withdrawn_sidecars_and_refuses_an_empty_arm(tmp_path):
    profile = budget.token_profile(sorted(USAGE_DIR.glob("*.usage.jsonl")))
    committed = json.loads(PLAN.read_text(encoding="utf-8"))["token_profile"]
    assert profile == committed
    with pytest.raises(ValueError):
        budget.token_profile([])


# ---------------------------------------------------------------- provenance checks


@pytest.fixture(scope="module")
def small(samples, frontier_only):
    treated = [tr for tr in samples[0] if not tr.is_null_flip_control][:3]
    control = [tr for tr in samples[0] if tr.is_null_flip_control][:1]
    trajectories = [*treated, *control]
    model = frontier_only.models[0]
    calls, rows = dryrun.collect_mock(
        model, frontier_only, plan.STAGE1_CONDITIONS, trajectories, dryrun.scripted_responder()
    )
    items = {it.task_id: it for tr in trajectories for it in tr.items}
    return frontier_only, calls, rows, items


def _audit(small, rows, allow_mock=True, calls=None):
    config, planned, _, items = small
    return checks.audit_rehearsal_rows(
        rows, config, planned if calls is None else calls, items, allow_mock=allow_mock
    )


def test_clean_mock_rows_pass_only_when_mock_rows_are_allowed(small):
    rows = small[2]
    report = _audit(small, rows)
    assert report["passed"] and report["defects"] == {}
    assert report["n_response_ids"] == len(rows) == report["n_planned_calls"]
    strict = _audit(small, rows, allow_mock=False)
    assert not strict["passed"] and strict["defects"] == {"mock_row": len(rows)}


def _first(rows, turn):
    return next(i for i, r in enumerate(rows) if r["turn"] == turn)


@pytest.mark.parametrize(
    ("code", "edit"),
    [
        ("response_id_duplicated",
         lambda r: r[1]["provenance"].update(response_id=r[0]["provenance"]["response_id"])),
        ("response_id_missing", lambda r: r[0]["provenance"].update(response_id=None)),
        ("provider_model_missing", lambda r: r[0]["provenance"].update(provider_model=None)),
        ("provider_model_not_allowed",
         lambda r: r[0]["provenance"].update(provider_model="mock/frontier-a")),
        ("raw_text_hash_mismatch", lambda r: r[0].update(raw_text=r[0]["raw_text"] + " ")),
        ("requested_model_mismatch", lambda r: r[0]["provenance"].update(requested_model="x")),
        ("request_seed_mismatch", lambda r: r[0]["provenance"].update(request_seed=7)),
        ("endpoint_mismatch", lambda r: r[0]["provenance"].update(endpoint="https://other/v1")),
        ("max_tokens_mismatch", lambda r: r[0]["provenance"].update(max_tokens=1)),
        ("temperature_mismatch", lambda r: r[0]["provenance"].update(temperature=0.7)),
        ("wording_hash_mismatch", lambda r: r[0].update(wording_sha256="0" * 64)),
        ("messages_hash_mismatch", lambda r: r[0].update(messages_sha256="0" * 64)),
        ("provenance_missing", lambda r: r[0].update(provenance=None)),
        ("provenance_malformed", lambda r: r[0]["provenance"].pop("attempts")),
        ("timestamp_order",
         lambda r: r[0]["provenance"].update(request_started_utc="2001-01-01T00:00:00.000Z")),
        ("row_keys", lambda r: r[0].update(score=1)),
        ("call_duplicated", lambda r: r.append(copy.deepcopy(r[0]))),
        ("model_not_in_config", lambda r: [x.update(model_id="other") for x in r[:1]]),
        ("turn2_parent_mismatch",
         lambda r: r[_first(r, 2)].update(parent_response_id="mock-other")),
        ("turn1_has_parent", lambda r: r[0].update(parent_response_id="mock-other")),
        ("turn2_without_turn1",
         lambda r: r.pop(next(i for i, x in enumerate(r) if x["turn"] == 1
                              and x["condition"] == "S0"))),
        ("split_not_val_cal", lambda r: r[0].update(task_id="dev_" + r[0]["task_id"])),
    ],
)  # fmt: skip
def test_each_planted_provenance_defect_is_caught(small, code, edit):
    rows = copy.deepcopy(small[2])
    edit(rows)
    report = _audit(small, rows)
    assert not report["passed"]
    assert code in report["defects"], report["defects"]


def test_a_missing_call_an_unplanned_call_and_a_length_stop_are_reported(small):
    rows = copy.deepcopy(small[2])
    missing = _audit(small, rows[:-1])
    assert not missing["passed"] and missing["n_planned_calls_missing"] == 1
    unplanned = _audit(small, rows, calls=small[1][:-1])
    assert unplanned["defects"] == {"call_not_in_plan": 1}
    rows[0]["provenance"]["finish_reason"] = "length"
    assert _audit(small, rows)["calls_ended_on_length"] == {"mock/frontier-a": 1}
    assert not _audit(small, [])["passed"]  # an empty collection is not evidence


# ---------------------------------------------------------------- dry run


def _run(config, samples, policy=None, responder=None):
    responder = responder or dryrun.scripted_responder(POLICIES[policy])
    return dryrun.run_staged_dry_run(
        config, samples[0], samples[1], {m.model_id: responder for m in config.models}
    )


def _states(report):
    return {code: report["ng"][code]["state"] for code in wording.NG_CODES}


def test_dry_run_oracle_fires_ng4_and_ng5_without_any_network(samples, mock_config, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("the dry run opened a socket")

    monkeypatch.setattr(socket, "socket", no_network)
    reports = _run(mock_config, samples, "oracle")
    assert [r["status"] for r in reports] == ["read"]
    last = reports[-1]
    assert last["audit"]["passed"] and last["audit"]["mock_rows_allowed"]
    assert last["decision"]["outcome"] == Outcome.K1_FIRED_STATUTE_AT_CEILING.value
    assert last["decision"]["frontier_models"] == ["mock/frontier-a", "mock/frontier-b"]
    assert _states(last) == {"NG4": "fired", "NG5": "fired", "NG6": "not_read"}
    assert last["ng"]["NG4"]["consequence_applies"] and last["next"]["stage"] is None
    committed = json.loads(PLAN.read_text(encoding="utf-8"))["call_counts"]
    assert last["n_rows_collected"] == 3 * committed["stages"]["stage1"]["calls"]
    s0 = last["answer_counts"]["mock/frontier-a"]["S0"]
    assert s0["turn2_answers"] == s0["answers"] and s0["turn2_unparsed"] == 0
    for line in ("`NG4` `fired`", "`NG5` `fired`", "`NG6` `not_read`", "**Next:** nothing more"):
        assert line in last["entry"]


def test_dry_run_dates_remove_the_effect_then_the_claim_proceeds(samples, frontier_only):
    reports = _run(frontier_only, samples, "stale_unless_dated")
    outcomes = [r["decision"]["outcome"] for r in reports]
    assert outcomes == [Outcome.ABLATIONS_PENDING.value, Outcome.TEMPORAL_KNOWLEDGE_GAP.value]
    assert reports[0]["next"]["stage"] == "stage2"
    assert _states(reports[0])["NG6"] == "not_read"
    assert _states(reports[1]) == {"NG4": "not_fired", "NG5": "not_fired", "NG6": "not_fired"}
    committed = json.loads(PLAN.read_text(encoding="utf-8"))["call_counts"]
    assert reports[1]["n_rows_collected"] == 2 * committed["paths"]["stage1_then_stage2"]["calls"]


def test_dry_run_wording_artefact_fires_ng6(samples, frontier_only):
    last = _run(frontier_only, samples, "wording_artefact")[-1]
    assert last["decision"]["outcome"] == Outcome.K2_FIRED.value
    assert _states(last) == {"NG4": "not_fired", "NG5": "not_fired", "NG6": "fired"}
    assert last["ng"]["NG6"]["consequence_applies"]


def test_dry_run_stale_law_everywhere_is_not_a_knowledge_gap(samples, frontier_only):
    last = _run(frontier_only, samples, "stale_law")[-1]
    assert last["decision"]["outcome"] == Outcome.CONTROL_REWRITTEN.value
    assert any("failure to select the version in force" in n for n in last["decision"]["notes"])


def test_dry_run_indeterminate_k1_extends_once_then_fires_by_default(samples, frontier_only):
    treated = [tr.trajectory_id for tr in samples[0] if not tr.is_null_flip_control]
    responder = dryrun.scripted_responder(("A0", "S0"), frozenset(treated[:4]))
    reports = _run(frontier_only, samples, responder=responder)
    outcomes = [r["decision"]["outcome"] for r in reports]
    assert outcomes == [Outcome.K1_EXTEND.value, Outcome.K1_FIRED_BY_DEFAULT.value]
    assert [r["extension_used"] for r in reports] == [False, True]
    assert _states(reports[0]) == dict.fromkeys(wording.NG_CODES, "not_read")
    assert _states(reports[1])["NG4"] == "fired_by_default"
    assert "the rule decided, not the data" in reports[1]["ng"]["NG4"]["sentence"]
    committed = json.loads(PLAN.read_text(encoding="utf-8"))["call_counts"]
    assert reports[1]["n_rows_collected"] == 2 * committed["paths"]["stage1_k1_extension"]["calls"]
    closed = reports[1]["decision"]["models"]["mock/frontier-a"]["conditions"]["A0"]
    assert closed["n_trajectories"] == len({*treated} | {
        tr.trajectory_id for tr in samples[1] if not tr.is_null_flip_control
    })  # fmt: skip


def test_unparseable_second_turns_close_the_coverage_gate_and_nothing_is_decided(
    samples, frontier_only
):
    good = dryrun.scripted_responder()

    def prose_second_turn(item, traj, condition, turn, previous):
        return "Segue a decomposição: ..." if turn == 2 else good(item, traj, condition, turn, None)

    reports = _run(frontier_only, samples, responder=prose_second_turn)
    assert [r["status"] for r in reports] == ["not_read_component_coverage"]
    assert reports[0]["decision"] is None and reports[0]["ng"] is None
    gate = reports[0]["component_coverage"]["mock/frontier-a"]
    assert gate["conditions"]["A0"]["passed"] and not gate["conditions"]["S0"]["passed"]


# ---------------------------------------------------------------- no transport, no key


def test_the_package_has_no_transport_and_reads_no_environment():
    for path in sorted(PACKAGE.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in ("urlopen", "urllib.request", "os.environ", "getenv", "requests", "httpx",
                       "_call_openai_compat", "run_api_arm", "load_dotenv"):  # fmt: skip
            assert needle not in text, f"{path.name} names {needle}"


def test_cli_refuses_a_results_directory_and_a_config_without_models(tmp_path):
    with pytest.raises(SystemExit):
        main(["dry-run", "--config", str(MOCK_CONFIG), "--policy", "oracle",
              "--out-dir", str(tmp_path / "results" / "x")])  # fmt: skip
    with pytest.raises(SystemExit):
        main(["dry-run", "--config", str(CONFIG), "--policy", "oracle",
              "--out-dir", str(tmp_path / "x")])  # fmt: skip


def test_d044_quotes_the_plan_manifest():
    """Every backticked count in D044's `Counts` and `Tokens` bullets is in the manifest."""
    text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    entry = text[text.index("D044: Wave-2 Rehearsal Infrastructure") :]
    committed = json.loads(PLAN.read_text(encoding="utf-8"))
    counts, arm0 = committed["call_counts"], committed["token_profile"]["arms"]["arm0_parametric"]
    stages = counts["stages"]
    expected = {
        stages["stage1"]["calls"], stages["stage1"]["second_turn_calls"],
        stages["stage2"]["calls"], stages["stage1_extension"]["calls"],
        stages["stage2_extension"]["calls"], counts["max_calls_per_frontier_model"],
        committed["token_profile_source"]["n_files"], arm0["mean_completion_tokens_low"],
        arm0["mean_completion_tokens_high"], arm0["calls_ended_on_length"], arm0["n_calls"],
    }  # fmt: skip
    bullets = [ln for ln in entry.splitlines() if ln.startswith(("- **Counts**", "- **Tokens"))]
    assert len(bullets) == 2
    quoted = {int(q.replace(",", "")) for ln in bullets for q in re.findall(r"`([\d,]+)`", ln)}
    assert quoted == expected
    samples_line = bullets[0]
    for name in ("stage1", "extension"):
        assert f"{committed['samples'][name]['n_trajectories']}" in samples_line
