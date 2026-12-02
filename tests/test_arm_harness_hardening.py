"""Hostile checks of the Arm 1a and Arm 2 harnesses and of the parser every arm shares
(`DECISIONS.md` D058). No model is called: text is scripted, and where a provider is needed the
runner's HTTP function is replaced by a script."""

from __future__ import annotations

import json
import shutil
import threading
import time
import warnings
from pathlib import Path
from typing import Any

import pytest

from contabench.audit import replay
from contabench.harness import api_runner, calc_tool, controls, strict_json, summaries, tool_loop
from contabench.harness.arm_checks import (
    ArmSidecarError,
    arm_accounting,
    check_arm_sidecars,
    check_derived_answers,
)
from contabench.harness.provenance import RawModelRow
from contabench.harness.retrieval import StatuteRetriever
from contabench.rules.statute_corpus import load_corpus

ROOT = Path(__file__).resolve().parents[1]
WITHDRAWN = ROOT / "data/withdrawn/pilot_d043/llm_runs"
MODEL = "scripted-control/oracle"
FINAL = json.dumps({"primary_tax_brl": "12.34", "confidence": 0.5, "abstain": False})


@pytest.fixture(scope="module")
def items() -> list:
    return summaries.arm_run_items("dev", 1, summaries.DEFAULT_N_PER_FAMILY)


def _parse(text: str):
    return api_runner.parse_strict_json_prediction(text, "t", "arm0_parametric", "m")


# ---- strict parsing ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        '{"primary_tax_brl": "1.00", "primary_tax_brl": "2.00"}',
        '{"primary_tax_brl": "1.00", "abstain": true, "abstain": false}',
        '{"primary_tax_brl": "1.00", "fields": {"a": 1, "a": 2}}',
        '{"primary_tax_brl": NaN}',
        '{"primary_tax_brl": "1.00", "fields": {"x": Infinity}}',
        '{"primary_tax_brl": "1.00", "fields": {"x": -Infinity}}',
        '{"primary_tax_brl": "1_000.00"}',
        '{"primary_tax_brl": "1e3"}',
        '{"primary_tax_brl": " 12.50 "}',
        '{"primary_tax_brl": "１２.00"}',
        '{"primary_tax_brl": "1.234,56"}',
        '{"primary_tax_brl": "12,50"}',
        '[{"primary_tax_brl": "1.00"}]',
        '{"primary_tax_brl": "R$ 12.50"}',
        '{"primary_tax_brl": "12."}',
        '{"primary_tax_brl": ".5"}',
        '{"primary_tax_brl": "NaN"}',
        '{"primary_tax_brl": "Infinity"}',
        '{"primary_tax_brl": 1e400}',
        '{"primary_tax_brl": true}',
        '{"primary_tax_brl": ["1.00"]}',
        '{"primary_tax_brl": "1.00", "cited_rule_ids": "LC116_ART3"}',
        '{"primary_tax_brl": "1.00", "cited_rule_ids": [1]}',
        '{"primary_tax_brl": "1.00", "cited_rule_ids": ["A", null]}',
        '{"primary_tax_brl": "1.00", "cited_rule_ids": {"A": 1}}',
        '{"primary_tax_brl": "1.00", "fields": "x"}',
        '{"primary_tax_brl": "1.00", "fields": [1]}',
        '{"primary_tax_brl": "1.00"} {"primary_tax_brl": "2.00"}',
        '\ufeff{"primary_tax_brl": "1.00"}',
        "[" * 100_000,
    ],
)
def test_an_answer_that_needs_a_choice_made_for_the_model_is_unparsed(text: str) -> None:
    pred = _parse(text)
    assert pred.parsed_ok is False
    assert pred.predicted_tax_brl is None and pred.cited_rule_ids == []
    assert pred.raw_text == text


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ('{"primary_tax_brl": "12.34"}', "12.34"),
        ('{"primary_tax_brl": "-5.00"}', "-5.00"),
        ('{"primary_tax_brl": "+5"}', "5"),
        ('{"primary_tax_brl": 12.5}', "12.5"),
        ('{"primary_tax_brl": 7}', "7"),
        ('{"primary_tax_brl": "1.00", "cited_rule_ids": null, "fields": null}', "1.00"),
        ('```json\n{"primary_tax_brl": "1.00", "cited_rule_ids": ["A"]}\n```', "1.00"),
    ],
)
def test_what_the_strict_parser_still_reads(text: str, amount: str) -> None:
    pred = _parse(text)
    assert pred.parsed_ok is True and str(pred.predicted_tax_brl) == amount


def test_an_abstention_is_read_without_its_amount_but_not_with_a_repeated_key() -> None:
    kept = _parse('{"primary_tax_brl": "n/a", "abstain": true}')
    assert kept.parsed_ok and kept.abstained and kept.predicted_tax_brl is None
    assert _parse('{"primary_tax_brl": "n/a", "abstain": true, "abstain": true}').parsed_ok is False


def test_strict_json_helpers_refuse_and_never_coerce() -> None:
    assert strict_json.loads('{"a": {"b": 1}, "c": [{"b": 2}, {"b": 3}]}')["c"][1]["b"] == 3
    for bad in ('{"a": 1, "a": 1}', '[{"a": 1, "a": 2}]', "NaN", "[Infinity]", "-Infinity"):
        with pytest.raises(ValueError):
            strict_json.loads(bad)
    for bad in ("", "1e3", "0x10", "1,5", "١٢", None, True, [1], {"v": 1}, float("nan")):
        with pytest.raises(ValueError):
            strict_json.amount(bad)


def test_every_withdrawn_pilot_row_is_what_the_strict_parser_derives_from_its_text() -> None:
    """The tightening of D058 moves no answer ever collected: each stored row of the withdrawn
    single-call runs equals the parse of its own text under the parser of this tree."""
    files = sorted(p for p in WITHDRAWN.glob("*.jsonl") if not p.name.endswith(".usage.jsonl"))
    assert files
    keep = set(api_runner.ModelPrediction.model_fields) - {"prompt_sha256"}
    n = 0
    for path in files:
        for line in path.read_text("utf-8").splitlines():
            row = RawModelRow.model_validate_json(line)
            assert row.arm in ("arm0_parametric", "arm1b_oracle_statute"), path.name
            again = api_runner.parse_strict_json_prediction(
                row.raw_text, row.task_id, row.arm, row.model_id, row.seed, row.prompt_variant
            )
            assert row.model_dump(mode="json", include=keep) == again.model_dump(
                mode="json", include=keep
            ), (path.name, row.task_id)
            n += 1
    assert n > 0


# ---- Arm 2: conversation and calculator -------------------------------------------------------


def _valid(text: str) -> bool:
    return api_runner.parse_strict_json_prediction(text, "t", "arm2_code_tool", "m").parsed_ok


def _script(turns: list[Any], tokens: int = 10):
    script = list(turns)
    calls: list[int] = []

    def chat(messages: list[dict[str, str]], budget: int) -> tuple[str, dict[str, Any]]:
        calls.append(budget)
        turn = script.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return turn, {"completion_tokens": tokens}

    return chat, calls


@pytest.mark.parametrize(
    "turn",
    [
        '{"tool": "calc", "expr": "1 + 1", "expr": "2 + 2"}',
        '{"tool": "x", "tool": "calc", "expr": "1"}',
        '{"primary_tax_brl": "12.34", "primary_tax_brl": "99.00"}',
    ],
)
def test_a_message_with_a_repeated_key_ends_the_conversation_unparsed(turn: str) -> None:
    chat, calls = _script([turn, FINAL])
    conv = tool_loop.run_conversation("caso", chat, 100, _valid)
    assert conv.status == "unparseable" and conv.n_tool_calls == 0 and len(calls) == 1


def test_a_final_answer_is_never_taken_from_an_earlier_turn_or_a_tool_result() -> None:
    chat, _ = _script([FINAL.replace("12.34", "bad"), FINAL])
    conv = tool_loop.run_conversation("caso", chat, 100, _valid)
    assert conv.status == "unparseable" and len(conv.turns) == 1
    chat, _ = _script(['{"tool": "calc", "expr": "1 + 1"}', "2"])
    conv = tool_loop.run_conversation("caso", chat, 100, _valid)
    assert conv.status == "unparseable" and conv.final_text == "2"


def test_an_overspent_turn_leaves_nothing_for_the_next() -> None:
    chat, calls = _script(['{"tool": "calc", "expr": "1"}', FINAL], tokens=500)
    conv = tool_loop.run_conversation("caso", chat, 100, _valid)
    assert conv.status == "token_budget_exhausted" and calls == [100]
    with pytest.raises(tool_loop.ArmHarnessError):
        tool_loop.run_conversation(
            "caso", lambda m, b: (FINAL, {"completion_tokens": -1}), 9, _valid
        )
    with pytest.raises(tool_loop.ArmHarnessError):
        tool_loop.run_conversation(
            "caso", lambda m, b: (FINAL, {"completion_tokens": True}), 9, _valid
        )


@pytest.mark.parametrize("expr", ['"\\d"', "'\\q' + 1", "1 is 1", "1 (2)"])
def test_a_refusal_code_does_not_depend_on_the_warning_filter(expr: str) -> None:
    results = []
    for action in ("default", "error", "ignore"):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter(action)
            results.append(calc_tool.tool_result(expr))
        assert caught == []
    assert results[0] == results[1] == results[2] and results[0]["ok"] is False


@pytest.mark.parametrize(
    "expr", ["１２ + 1", "round_half_up(1.005, ２)", "1__0", "0x10", "1e2", "1_0", "0b1", "1.", "²"]
)
def test_only_ascii_decimal_literals_are_numbers(expr: str) -> None:
    assert calc_tool.tool_result(expr)["ok"] is False


def test_replay_of_a_conversation_uses_no_recorded_tool_result() -> None:
    chat, _ = _script(['{"tool": "calc", "expr": "0.1 + 0.2"}', FINAL])
    conv = tool_loop.run_conversation("caso", chat, 100, _valid)
    record = json.loads(json.dumps(conv.record()))
    record["turns"][0]["tool_result"] = {"ok": True, "valor": "999"}
    again = tool_loop.replay_conversation("caso", record, 100, _valid)
    assert again.record()["turns"][0]["tool_result"] == {"ok": True, "valor": "0.3"}
    assert again.record() == conv.record() != record


# ---- cache identity ---------------------------------------------------------------------------


def _run(items: list, arm: str, cache: Path, model: str = MODEL, seed: int = 0, **kw: Any):
    policy = controls.ScriptedPolicy("oracle", items, arm)
    conversational = arm == "arm2_code_tool"
    completion_fn = kw.pop("completion_fn", policy.complete)
    chat_fn = kw.pop("chat_fn", policy.chat)
    return api_runner.run_api_arm(
        items,
        arm,
        model,
        cache,
        seed=seed,
        completion_fn=None if conversational else completion_fn,
        chat_fn=chat_fn if conversational else None,
        **kw,
    )


@pytest.mark.parametrize("arm", ["arm0_parametric", "arm1a_rag", "arm2_code_tool"])
def test_a_cached_row_of_another_model_or_seed_is_refused_before_any_call(
    items: list, tmp_path: Path, arm: str
) -> None:
    cache = tmp_path / "run.jsonl"
    _run(items, arm, cache)

    def never(*args: Any) -> Any:
        raise AssertionError("a call was made")

    for other in ({"model": "scripted-control/other"}, {"seed": 1}):
        with pytest.raises(api_runner.CachedRowMismatch):
            _run(items, arm, cache, completion_fn=never, chat_fn=never, **other)
    assert len(cache.read_text("utf-8").splitlines()) == len(items)


def test_a_second_pass_is_served_from_the_cache_byte_for_byte(items: list, tmp_path: Path) -> None:
    for arm in ("arm1a_rag", "arm2_code_tool"):
        cache = tmp_path / f"{arm}.jsonl"
        first = _run(items, arm, cache)
        before = {p.name: p.read_bytes() for p in tmp_path.glob(f"{arm}.*")}

        def never(*args: Any) -> Any:
            raise AssertionError("a call was made")

        second = _run(items, arm, cache, completion_fn=never, chat_fn=never)
        assert [p.model_dump(mode="json") for p in first] == [
            p.model_dump(mode="json") for p in second
        ]
        assert before == {p.name: p.read_bytes() for p in tmp_path.glob(f"{arm}.*")}


# ---- cost accounting when a call fails --------------------------------------------------------


def test_a_failed_provider_call_stops_the_run_and_keeps_what_was_paid_for(
    items: list, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Before D058 every queued item was still sent after the failure and its answer dropped."""
    policy = controls.ScriptedPolicy("oracle", items, "arm0_parametric")
    answered: list[str] = []
    lock = threading.Lock()
    failing = api_runner.build_arm_prompt(items[1], "arm0_parametric")

    def fake_call(**kw: Any) -> tuple[str, dict[str, Any]]:
        time.sleep(0.2)
        if kw["user_prompt"] == failing:
            raise RuntimeError("provider down")
        with lock:
            answered.append(kw["user_prompt"])
        meta = dict.fromkeys(api_runner._USAGE_KEYS)
        meta.update(finish_reason="stop", prompt_tokens=1, completion_tokens=1, list_cost_usd=0.5)
        return policy.complete(kw["user_prompt"]), meta

    monkeypatch.setattr(api_runner, "_call_openai_compat", fake_call)
    cache = tmp_path / "run.jsonl"
    with pytest.raises(RuntimeError, match="provider down"):
        api_runner.run_api_arm(items, "arm0_parametric", "m", cache, api_key="k", base_url="x")
    rows = [json.loads(ln) for ln in cache.read_text("utf-8").splitlines()]
    usage = [json.loads(ln) for ln in cache.with_suffix(".usage.jsonl").read_text().splitlines()]
    assert len(items) > 3
    assert len(answered) < len(items) - 1  # the queue was cancelled
    assert len(rows) == len(usage) == len(answered) >= 1  # no paid answer was lost
    assert all(r["parsed_ok"] for r in rows)


def test_turns_of_a_conversation_that_raised_are_logged_as_aborted_and_kept_out_of_the_answer(
    items: list, tmp_path: Path
) -> None:
    one = items[:1]
    cache = tmp_path / "run.jsonl"
    chat, _ = _script(['{"tool": "calc", "expr": "1 + 1"}', RuntimeError("provider down")])
    with pytest.raises(RuntimeError, match="provider down"):
        _run(one, "arm2_code_tool", cache, chat_fn=chat)
    usage_path = cache.with_suffix(".usage.jsonl")
    usage = [json.loads(ln) for ln in usage_path.read_text("utf-8").splitlines()]
    assert [(u["turn"], u["aborted"], u["completion_tokens"]) for u in usage] == [(0, True, 10)]
    assert cache.read_text("utf-8") == "" and api_runner.trace_path_for(cache).read_text() == ""

    preds = _run(one, "arm2_code_tool", cache)
    acct = arm_accounting("arm2_code_tool", cache, {p.prompt_sha256 for p in preds})
    assert acct["n_aborted_calls"] == 1
    assert acct["n_calls"] == acct["n_turns"] == 2
    assert acct["completion_tokens"] == acct["completion_tokens_in_traces"]
    usage = [json.loads(ln) for ln in usage_path.read_text("utf-8").splitlines()]
    assert len(usage) == 3  # the aborted turn stays on file beside the two of the answer
    assert check_arm_sidecars(one, "arm2_code_tool", cache, 0, 8192)["conversations"] == 1


def test_a_call_without_token_counts_is_still_on_file(items: list, tmp_path: Path) -> None:
    cache = tmp_path / "run.jsonl"

    def chat(messages: list[dict[str, str]], budget: int) -> tuple[str, dict[str, Any]]:
        return FINAL, {"completion_tokens": None, "list_cost_usd": 0.25}

    with pytest.raises(tool_loop.ArmHarnessError):
        _run(items[:1], "arm2_code_tool", cache, chat_fn=chat)
    usage = [json.loads(ln) for ln in cache.with_suffix(".usage.jsonl").read_text().splitlines()]
    assert len(usage) == 1 and usage[0]["aborted"] is True and usage[0]["list_cost_usd"] == 0.25


# ---- replay: rows of every arm are re-derived --------------------------------------------------


def _summarise(arm: str, out_dir: Path, limit: int = 1, subset: str | None = None) -> Path:
    n = summaries.DEFAULT_N_PER_FAMILY
    run_items = summaries.run_item_subset("dev", limit, n, subset)[0]
    policy = controls.ScriptedPolicy("oracle", run_items, arm)
    cache = summaries.llm_cache_path(out_dir, MODEL, arm, "dev", 0, 0, limit, subset)
    summary = summaries.llm_run_summary(
        arm=arm,
        model_id=MODEL,
        split="dev",
        seed=0,
        prompt_variant=0,
        limit_per_family=limit,
        max_tokens=4096,
        cache_path=cache,
        completion_fn=policy.complete,
        chat_fn=policy.chat,
        item_subset=subset,
    )
    cache.with_suffix(".usage.jsonl").touch()
    summaries.summary_path_for(cache).write_text(summaries.render_json(summary), "utf-8")
    return cache


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out_dir = tmp_path_factory.mktemp("runs")
    for arm in ("arm0_parametric", "arm1a_rag", "arm1b_oracle_statute"):
        _summarise(arm, out_dir)
    return out_dir


@pytest.fixture
def tree(tmp_path: Path, runs: Path) -> Path:
    shutil.copytree(runs, tmp_path / "results/llm_runs")
    return tmp_path


def _entry(report: dict, arm: str) -> dict:
    return next(a for a in report["artifacts"] if f"_{arm}_" in a["artifact"])


def _rows_file(tree: Path, arm: str) -> Path:
    return next(
        p for p in (tree / "results/llm_runs").glob(f"*_{arm}_*.jsonl") if p.name.count(".") == 1
    )


def _edit_row(path: Path, index: int, change) -> None:
    lines = path.read_text("utf-8").splitlines()
    row = json.loads(lines[index])
    change(row)
    lines[index] = json.dumps(row, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", "utf-8")


def test_untouched_single_call_runs_replay(tree: Path) -> None:
    report = replay.replay_all(tree)
    assert report["passed"] and report["n_answers_refused"] == 0, report


@pytest.mark.parametrize("arm", ["arm0_parametric", "arm1a_rag", "arm1b_oracle_statute"])
@pytest.mark.parametrize(
    "change",
    [
        lambda row: row.update(predicted_tax_brl="1.23"),
        lambda row: row.update(parsed_ok=False, predicted_tax_brl=None),
        lambda row: row.update(abstained=True),
        lambda row: row.update(confidence=0.01),
        lambda row: row.update(cited_rule_ids=[]),
        lambda row: row.update(raw_text="{}"),
    ],
    ids=["amount", "parsed_ok", "abstained", "confidence", "citations", "raw_text"],
)
def test_a_row_edited_away_from_its_own_text_fails_replay(tree: Path, arm: str, change) -> None:
    """Before D058 replay scored the stored fields of Arm 0, Arm 1a and Arm 1b rows as found."""
    _edit_row(_rows_file(tree, arm), 0, change)
    entry = _entry(replay.replay_all(tree), arm)
    assert entry["status"] == "error", entry
    assert "differs from what this tree derives" in entry["detail"]


def test_a_row_under_another_models_name_fails_replay(tree: Path) -> None:
    _edit_row(_rows_file(tree, "arm0_parametric"), 0, lambda row: row.update(model_id="other/m"))
    entry = _entry(replay.replay_all(tree), "arm0_parametric")
    assert entry["status"] == "error" and "CachedRowMismatch" in entry["detail"]


def test_an_unreadable_sidecar_is_a_replay_error_not_a_crash(items: list, tmp_path: Path) -> None:
    cache = tmp_path / "run.jsonl"
    _run(items, "arm2_code_tool", cache)
    trace = api_runner.trace_path_for(cache)
    good = trace.read_text("utf-8")
    for bad in ("[1, 2]\n" + good, '{"task_id": "x"}\n' + good, "not json\n" + good):
        trace.write_text(bad, "utf-8")
        with pytest.raises(ArmSidecarError):
            check_arm_sidecars(items, "arm2_code_tool", cache, 0, 8192)
    trace.write_text(good, "utf-8")
    assert check_arm_sidecars(items, "arm2_code_tool", cache, 0, 8192)["conversations"] == len(
        items
    )
    assert check_derived_answers(items, "arm2_code_tool", cache, 0) == 0


def test_replay_checks_a_registered_subset_run_on_the_items_of_that_subset(tmp_path: Path) -> None:
    """Before D058 the sidecar check drew the first-k items whatever the summary's subset was,
    so an Arm 1a run on a replicate could not replay."""
    out_dir = tmp_path / "results/llm_runs"
    out_dir.mkdir(parents=True)
    _summarise("arm1a_rag", out_dir, limit=0, subset="r1")
    report = replay.replay_all(tmp_path)
    assert report["passed"] and report["n_answers_refused"] == 0, report["artifacts"]


# ---- retrieval provenance ---------------------------------------------------------------------


def test_one_excerpt_text_under_two_locators_is_refused() -> None:
    corpus = json.loads(json.dumps(load_corpus()))
    rule_id, listed = next((k, v) for k, v in corpus["excerpts"].items() if v)
    clone = dict(listed[0], locator=listed[0]["locator"] + " (outra)")
    corpus["excerpts"]["ZZ_CLONE"] = [clone]
    with pytest.raises(ValueError, match="two locators"):
        StatuteRetriever(corpus)
    corpus["excerpts"]["ZZ_CLONE"] = [dict(listed[0])]
    assert rule_id in StatuteRetriever(corpus).excerpt_owners[listed[0]["sha256"]]


def test_the_retrieval_log_ties_each_row_to_the_prompt_that_was_hashed(
    items: list, tmp_path: Path
) -> None:
    cache = tmp_path / "run.jsonl"
    preds = _run(items, "arm1a_rag", cache)
    log = [
        json.loads(ln)
        for ln in api_runner.retrieval_log_path_for(cache).read_text("utf-8").splitlines()
    ]
    assert [row["task_id"] for row in log] == [it.task_id for it in items]
    retriever = api_runner.default_retriever()
    for it, row, pred in zip(items, log, preds, strict=True):
        got = retriever.for_item(it)
        assert row["context_sha256"] == got.context_sha256
        assert row["config_sha256"] == retriever.config_sha256
        prompt = api_runner.build_arm_prompt(it, "arm1a_rag")
        assert prompt.startswith(got.context) and pred.prompt_sha256 == api_runner.prompt_sha256(
            prompt
        )
    assert check_arm_sidecars(items, "arm1a_rag", cache, 0, 8192) == {
        "retrievals": len(items),
        "conversations": 0,
        "rule_api_answers": 0,
        "single_call_answers": len(items),
    }


# ---- scripted controls stay out of the results ------------------------------------------------


def test_no_committed_result_file_is_a_scripted_control() -> None:
    results = ROOT / "results"
    files = [p for p in results.rglob("*") if p.is_file()]
    assert files
    for path in files:
        assert controls.CONTROL_MODEL_PREFIX not in path.read_text("utf-8"), path.name
        assert "scripted-control" not in path.name


def test_a_control_policy_reads_the_gold_and_a_model_run_cannot_be_scripted_by_name(
    items: list, tmp_path: Path
) -> None:
    out = controls.run_control("malformed", items, "arm2_code_tool", tmp_path)
    assert out["n_parsed"] == 0 and out["n_correct"] == 0 and out["second_pass_identical"]
    rows = [
        json.loads(ln)
        for ln in (tmp_path / "malformed_arm2_code_tool.jsonl").read_text("utf-8").splitlines()
    ]
    assert all(r["model_id"].startswith(controls.CONTROL_MODEL_PREFIX) for r in rows)
    assert all(r["provenance"] is None for r in rows)
