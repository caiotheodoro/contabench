"""Arm 1a retrieval, the Arm 2 calculator conversation, Arm 3 strictness and the scripted
controls. Every test runs without a model: text is written by scripts and goes through the same
harness code a model's would."""

from __future__ import annotations

import json
import shutil
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from contabench.audit import replay
from contabench.harness import api_runner, calc_tool, controls, summaries, tool_loop
from contabench.harness.arm_checks import ArmSidecarError, check_arm_sidecars
from contabench.harness.arm_manifest import MANIFEST_PATH, build_manifest, render_manifest
from contabench.harness.retrieval import (
    CONTEXT_HEADER,
    RetrievalConfig,
    RetrievalLogMismatch,
    StatuteRetriever,
    check_retrieval_log,
    default_retriever,
    write_retrieval_log,
)
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.statute_corpus import load_corpus

ROOT = Path(__file__).resolve().parents[1]
MODEL = "scripted-control/oracle"


@pytest.fixture(scope="module")
def items() -> list:
    return summaries.arm_run_items("dev", 3, summaries.DEFAULT_N_PER_FAMILY)


@pytest.fixture(scope="module")
def manifest() -> dict[str, Any]:
    return build_manifest()


def _valid(text: str) -> bool:
    return api_runner.parse_strict_json_prediction(text, "t", "arm2_code_tool", "m").parsed_ok


def _scripted(turns: list[str], tokens: int = 10):
    script = list(turns)
    seen: list[tuple[list[dict[str, str]], int]] = []

    def chat(messages: list[dict[str, str]], budget: int) -> tuple[str, dict[str, Any]]:
        seen.append((messages, budget))
        return script.pop(0), {"completion_tokens": tokens}

    return chat, seen


FINAL = json.dumps({"primary_tax_brl": "12.34", "confidence": 0.5, "abstain": False})


# ---- calculator -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("expr", "value"),
    [
        ("0.1 + 0.2", "0.3"),
        ("(300000 * 0.073 - 5940) / 300000", "0.0532"),
        ("round_half_up(2.345, 2)", "2.35"),
        ("round_half_even(2.345, 2)", "2.34"),
        ("-max(1, 2.5) + abs(-3) - min(4, 5)", "-3.5"),
        ("1000 * 0.0925", "92.5000"),
    ],
)
def test_calculator_is_decimal_and_exact(expr: str, value: str) -> None:
    assert calc_tool.tool_result(expr) == {"ok": True, "valor": value}


@pytest.mark.parametrize(
    ("expr", "code"),
    [
        ("__import__('os').system('id')", "unsupported_syntax"),
        # D077: a quote is outside the calculator's alphabet and `True` is a name that is not
        # called, so these three are `unsupported_syntax`; under the interpreter's grammar they
        # were `unknown_function`, `bad_literal` and `bad_literal`.
        ("open('x')", "unsupported_syntax"),
        ("'12' + 1", "unsupported_syntax"),
        ("True + 1", "unsupported_syntax"),
        ("open(1)", "unknown_function"),
        ("2 ** 8", "unsupported_syntax"),
        ("1e3 + 1", "bad_literal"),
        ("x + 1", "unsupported_syntax"),
        ("1 / 0", "division_by_zero"),
        ("1 +", "syntax_error"),
        ("round_half_up(1.5)", "bad_arguments"),
        ("round_half_up(1.5, 99)", "bad_arguments"),
        ("1" + " + 1" * 1000, "too_long"),
        ("9" * 41, "bad_literal"),
        ("1, 2", "unsupported_syntax"),
        ("(lambda: 1)()", "unsupported_syntax"),
        ("1 if 1 else 2", "unsupported_syntax"),
    ],
)
def test_calculator_refuses_everything_outside_the_grammar(expr: str, code: str) -> None:
    assert calc_tool.tool_result(expr) == {"ok": False, "erro": code}
    assert code in calc_tool.ERROR_CODES


def test_calculator_never_goes_through_a_binary_float() -> None:
    # 0.1 + 0.2 through float is 0.30000000000000004; 1.1 * 1.1 is 1.2100000000000002.
    assert calc_tool.compute("1.1 * 1.1") == Decimal("1.21")
    assert calc_tool.render(calc_tool.compute("100000000000000000000 * 3")) == (
        "300000000000000000000"
    )


# ---- Arm 2 conversation -------------------------------------------------------------------------


def test_tool_result_reaches_the_model_and_is_never_copied_into_the_answer() -> None:
    chat, seen = _scripted([json.dumps({"tool": "calc", "expr": "1000 * 0.0925"}), FINAL])
    conv = tool_loop.run_conversation("caso", chat, 1000, _valid)
    assert conv.status == "answered" and conv.n_tool_calls == 1
    assert seen[1][0][-1] == {
        "role": "user",
        "content": 'RESULTADO DA CALCULADORA: {"ok": true, "valor": "92.5000"}',
    }
    # The model answered 12.34 after the tool said 92.5; the harness keeps the model's answer.
    assert conv.final_text == FINAL
    assert seen[0][0][0]["content"] == tool_loop.ARM2_SYSTEM_PROMPT


def test_token_budget_is_one_budget_for_the_whole_conversation() -> None:
    request = json.dumps({"tool": "calc", "expr": "1 + 1"})
    chat, seen = _scripted([request, request, FINAL], tokens=40)
    conv = tool_loop.run_conversation("caso", chat, 100, _valid)
    assert [budget for _, budget in seen] == [100, 60, 20]
    assert conv.status == "answered"
    chat, seen = _scripted([request, request, request, FINAL], tokens=50)
    conv = tool_loop.run_conversation("caso", chat, 100, _valid)
    assert conv.status == "token_budget_exhausted" and len(seen) == 2


def test_a_call_without_token_counts_stops_the_run() -> None:
    with pytest.raises(tool_loop.ArmHarnessError):
        tool_loop.run_conversation("caso", lambda m, b: (FINAL, {}), 100, _valid)
    with pytest.raises(tool_loop.ArmHarnessError):
        tool_loop.run_conversation(
            "caso", lambda m, b: (FINAL, {"completion_tokens": True}), 100, _valid
        )


@pytest.mark.parametrize(
    ("turn", "status"),
    [
        ('{"tool": "python", "expr": "1"}', "bad_tool_request"),
        ('{"tool": "calc", "expr": 1}', "bad_tool_request"),
        ('{"tool": "calc", "expr": "1", "primary_tax_brl": "1.00"}', "bad_tool_request"),
        ('{"tool": "calc"}', "bad_tool_request"),
        ("Vou calcular: 1 + 1", "unparseable"),
        ('Claro. {"tool": "calc", "expr": "1"}', "unparseable"),
        ("[1, 2]", "unparseable"),
        ('{"primary_tax_brl": "1.00", "abstain": "false"}', "unparseable"),
    ],
)
def test_protocol_violations_end_the_item_unparsed(turn: str, status: str) -> None:
    chat, seen = _scripted([turn, FINAL])
    conv = tool_loop.run_conversation("caso", chat, 1000, _valid)
    assert conv.status == status and len(seen) == 1  # no second chance


def test_tool_call_limit_is_enforced() -> None:
    request = json.dumps({"tool": "calc", "expr": "1 + 1"})
    chat, seen = _scripted([request] * 20)
    conv = tool_loop.run_conversation("caso", chat, 10_000, _valid)
    assert conv.status == "tool_budget_exceeded"
    assert conv.n_tool_calls == tool_loop.MAX_TOOL_CALLS == len(seen) - 1


def test_arm2_identity_covers_the_tool_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    before = api_runner.arm_prompt_sha256("arm2_code_tool", "caso")
    assert before != api_runner.arm_prompt_sha256("arm1b_oracle_statute", "caso")
    monkeypatch.setattr(calc_tool, "MAX_ROUND_PLACES", 4)
    assert api_runner.arm_prompt_sha256("arm2_code_tool", "caso") != before


def test_arm2_user_prompt_is_the_arm1b_prompt(items: list) -> None:
    for it in items:
        assert api_runner.build_arm_prompt(it, "arm2_code_tool") == api_runner.build_arm_prompt(
            it, "arm1b_oracle_statute"
        )


def test_arm0_and_arm1b_identity_is_the_pilot_one(items: list) -> None:
    for arm in ("arm0_parametric", "arm1b_oracle_statute"):
        prompt = api_runner.build_arm_prompt(items[0], arm)
        assert api_runner.arm_prompt_sha256(arm, prompt) == api_runner.prompt_sha256(prompt)


def test_arm2_is_scripted_by_chat_fn_only(items: list, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="chat_fn"):
        api_runner.run_api_arm(
            items, "arm2_code_tool", MODEL, tmp_path / "a.jsonl", completion_fn=lambda p: FINAL
        )
    with pytest.raises(ValueError, match="chat_fn"):
        api_runner.run_api_arm(
            items, "arm0_parametric", MODEL, tmp_path / "b.jsonl", chat_fn=lambda m, b: (FINAL, {})
        )
    with pytest.raises(ValueError, match="Unknown arm"):
        api_runner.run_api_arm(items, "arm3", MODEL, tmp_path / "c.jsonl")


# ---- Arm 1a retrieval -------------------------------------------------------------------------


def test_retrieval_is_blind_to_date_rule_ids_and_gold(items: list) -> None:
    r = default_retriever()
    rule_ids = [rule.rule_id for rule in DEFAULT_REGISTRY.all_rules()]
    by_prompt = {}
    for it in items:
        got = r.for_item(it)
        assert got.context.startswith(CONTEXT_HEADER)
        assert not [rid for rid in rule_ids if rid in got.context]
        assert got == r.retrieve(it.prompt_pt)  # the prompt text is the only input
        assert len(got.chunk_ids) == r.config.top_k == len(set(got.chunk_ids))
        by_prompt[it.task_id] = got
    # Same case text at another date differs only through the date printed in the prompt.
    other = items[0].model_copy(update={"ground_truth": {}, "proof_dag": [], "facts": {}})
    assert r.for_item(other) == by_prompt[items[0].task_id]


def test_retrieval_pool_is_every_excerpt_including_text_not_in_force() -> None:
    r = default_retriever()
    corpus = load_corpus()
    shas = {ex["sha256"] for group in corpus["excerpts"].values() for ex in group}
    shas |= {ex["sha256"] for group in corpus["family_extras"].values() for ex in group}
    assert {c.excerpt_sha256 for c in r.chunks} == shas
    for sha in shas:
        parts = sorted((c for c in r.chunks if c.excerpt_sha256 == sha), key=lambda c: c.part)
        assert all(len(c.text) <= r.config.chunk_max_chars for c in parts)
    assert r.config.validity_filter == "none" and r.config.rule_ids_in_context is False


def test_retrieval_is_deterministic_and_ties_break_by_chunk_id() -> None:
    a, b = StatuteRetriever(), StatuteRetriever()
    query = "Fator R Anexo V Anexo III Simples Nacional folha de salários"
    assert a.retrieve(query) == b.retrieve(query)
    got = a.retrieve(query)
    scores = [Decimal(s) for s in got.scores]
    assert scores == sorted(scores, reverse=True)
    for (s1, c1), (s2, c2) in zip(
        zip(scores, got.chunk_ids, strict=True),
        list(zip(scores, got.chunk_ids, strict=True))[1:],
        strict=False,
    ):
        assert s1 > s2 or c1 < c2
    assert any("LC 123" in a.by_id[cid].locator for cid in got.chunk_ids)
    assert a.retrieve("zzzz qqqq").chunk_ids == ()


def test_retrieval_config_and_corpus_are_part_of_the_identity() -> None:
    base = default_retriever()
    other = StatuteRetriever(config=RetrievalConfig(top_k=3))
    assert other.config_sha256 != base.config_sha256
    corpus = json.loads(json.dumps(load_corpus()))
    first = next(iter(corpus["excerpts"].values()))[0]
    first["text"] += "\nx"
    with pytest.raises(ValueError, match="sha256"):
        StatuteRetriever(corpus=corpus)


def test_retrieval_log_is_checked_not_trusted(items: list, tmp_path: Path) -> None:
    r = default_retriever()
    log = tmp_path / "run.retrieval.jsonl"
    write_retrieval_log(log, r, items)
    assert check_retrieval_log(log, r, items) == len(items)
    rows = log.read_text("utf-8").splitlines()
    row = json.loads(rows[0])
    row["chunk_ids"] = row["chunk_ids"][::-1]
    log.write_text("\n".join([json.dumps(row, sort_keys=True), *rows[1:]]) + "\n", "utf-8")
    with pytest.raises(RetrievalLogMismatch):
        check_retrieval_log(log, r, items)
    with pytest.raises(RetrievalLogMismatch):
        check_retrieval_log(log, StatuteRetriever(config=RetrievalConfig(top_k=3)), items)


# ---- Arm 3 --------------------------------------------------------------------------------------


def test_arm3_never_falls_back_to_the_models_own_number(items: list, tmp_path: Path) -> None:
    t3 = next(it for it in items if it.family == "T3_simples_nacional")
    t1 = next(it for it in items if it.family == "T1_ncm_rgi")
    answers = {
        "no_facts": json.dumps({"primary_tax_brl": "77.00", "abstain": False}),
        "bad_facts": json.dumps(
            {"primary_tax_brl": "77.00", "abstain": False, "fields": {"extracted_facts": {"x": 1}}}
        ),
    }
    for name, expected in (("no_facts", "no_extracted_facts"), ("bad_facts", "rule_api_error")):
        cache = tmp_path / f"{name}.jsonl"
        preds = api_runner.run_api_arm(
            [t3, t1],
            "arm3_neuro_symbolic",
            MODEL,
            cache,
            completion_fn=lambda prompt, text=answers[name]: text,
        )
        assert [p.parsed_ok for p in preds] == [True, True]
        assert [p.predicted_tax_brl for p in preds] == [None, None]
        traces = [
            json.loads(ln) for ln in api_runner.trace_path_for(cache).read_text().splitlines()
        ]
        assert {t["status"] for t in traces} == {expected}
        assert set(traces[0]["status"] for _ in traces) <= set(api_runner.ARM3_STATUSES)


# ---- scripted controls and the manifest -------------------------------------------------------


def test_controls_score_what_each_policy_must_score(manifest: dict[str, Any]) -> None:
    arms = manifest["scripted_controls"]["arms"]
    assert set(arms) == set(api_runner.ARMS)
    for arm, by_policy in arms.items():
        assert set(by_policy) == set(controls.policies_for(arm))
        for policy, row in by_policy.items():
            assert row["n_calls_on_second_pass"] == 0 and row["second_pass_identical"] is True
            if policy in ("prose_wrapped", "malformed", "tool_spam"):
                assert row["n_parsed"] == 0 == row["n_correct"], (arm, policy)
            elif arm != "arm3_neuro_symbolic" and policy in ("oracle", "tool_code"):
                assert row["n_correct"] == row["n_items"] > 0, (arm, policy)
    arm2 = arms["arm2_code_tool"]
    n = arm2["oracle"]["n_items"]
    assert arm2["oracle"]["n_tool_calls"] == n and arm2["oracle"]["n_tool_errors"] == 0
    assert arm2["tool_spam"]["status"] == {"tool_budget_exceeded": n}
    assert arm2["tool_spam"]["n_tool_calls"] == n * tool_loop.MAX_TOOL_CALLS
    assert arm2["tool_code"]["n_tool_errors"] == n * len(controls.TOOL_CODE_EXPRESSIONS)
    for arm, key in (
        ("arm1a_rag", "retrievals"),
        ("arm2_code_tool", "conversations"),
        ("arm3_neuro_symbolic", "rule_api_answers"),
    ):
        checked = arms[arm]["oracle"]["sidecars_checked"]
        assert checked[key] == n
        # Every answer is re-derived from its text once: here for a single-call arm (D067),
        # inside the trace check for the two traced arms.
        assert checked["single_call_answers"] == (n if arm == "arm1a_rag" else 0)
        assert sum(checked.values()) == n + checked["single_call_answers"]


def test_arm3_reproduces_gold_from_copied_dados_except_where_it_has_no_rule_api(
    manifest: dict[str, Any],
) -> None:
    """Arm 3 measures fact copying on these prompts, and has no path to a T1 answer."""
    arm3 = manifest["scripted_controls"]["arms"]["arm3_neuro_symbolic"]
    for policy in ("oracle", "copy_dados"):
        for family, row in arm3[policy]["by_family"].items():
            expected = 0 if family == "T1_ncm_rgi" else row["n_items"]
            assert row["n_correct"] == expected, (policy, family)
    # The same zero answer scores as a zero in the arms with no rule API.
    arm0 = manifest["scripted_controls"]["arms"]["arm0_parametric"]["copy_dados"]
    assert arm0["n_correct"] < arm3["copy_dados"]["n_correct"]


def test_committed_manifest_is_what_this_tree_computes(manifest: dict[str, Any]) -> None:
    assert MANIFEST_PATH.read_text("utf-8") == render_manifest(manifest), "run `make arm-harness`"


def test_manifest_holds_no_float(manifest: dict[str, Any]) -> None:
    def walk(node: Any) -> None:
        assert not isinstance(node, float)
        for child in (
            node.values() if isinstance(node, dict) else node if isinstance(node, list) else ()
        ):
            walk(child)

    walk(manifest)


# ---- replay of the new arms -------------------------------------------------------------------


def _run_and_summarise(arm: str, out_dir: Path) -> Path:
    """A scripted run of `arm` on dev, written as a model run would be: rows, sidecars, summary."""
    split_items = summaries.arm_run_items("dev", 3, summaries.DEFAULT_N_PER_FAMILY)
    policy = controls.ScriptedPolicy("oracle", split_items, arm)
    cache = summaries.llm_cache_path(out_dir, MODEL, arm, "dev", 0, 0, 3)
    summary = summaries.llm_run_summary(
        arm=arm,
        model_id=MODEL,
        split="dev",
        seed=0,
        prompt_variant=0,
        limit_per_family=3,
        max_tokens=4096,
        cache_path=cache,
        completion_fn=policy.complete,
        chat_fn=policy.chat,
    )
    cache.with_suffix(".usage.jsonl").touch()
    summaries.summary_path_for(cache).write_text(summaries.render_json(summary), "utf-8")
    return cache


@pytest.fixture(scope="module")
def arm_runs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out_dir = tmp_path_factory.mktemp("arm_runs")
    for arm in ("arm1a_rag", "arm2_code_tool", "arm3_neuro_symbolic"):
        _run_and_summarise(arm, out_dir)
    return out_dir


@pytest.fixture
def tree(tmp_path: Path, arm_runs: Path) -> Path:
    shutil.copytree(arm_runs, tmp_path / "results/llm_runs")
    return tmp_path


def _entry(report: dict, arm: str) -> dict:
    return next(a for a in report["artifacts"] if f"_{arm}_" in a["artifact"])


def _edit_first_row(path: Path, change) -> None:
    lines = path.read_text("utf-8").splitlines()
    row = json.loads(lines[0])
    change(row)
    path.write_text("\n".join([json.dumps(row, ensure_ascii=False), *lines[1:]]) + "\n", "utf-8")


def test_scripted_runs_of_the_new_arms_replay_with_their_sidecars(tree: Path) -> None:
    report = replay.replay_all(tree)
    assert report["passed"] and report["n_answers_refused"] == 0, report
    for arm, suffix in (
        ("arm1a_rag", ".retrieval.jsonl"),
        ("arm2_code_tool", ".trace.jsonl"),
        ("arm3_neuro_symbolic", ".trace.jsonl"),
    ):
        assert any(name.endswith(suffix) for name in _entry(report, arm)["inputs"])
    arm2 = json.loads((tree / _entry(report, "arm2_code_tool")["artifact"]).read_text("utf-8"))
    acct = arm2["arm_accounting"]
    assert acct["n_calls"] == acct["n_turns"] == 2 * arm2["n_items"] == arm2["n_usage_rows"]
    assert acct["completion_tokens"] == acct["completion_tokens_in_traces"] > 0
    assert acct["n_calls_without_token_counts"] == 0 and acct["status"] == {
        "answered": arm2["n_items"]
    }


@pytest.mark.parametrize(
    ("arm", "suffix"),
    [
        ("arm1a_rag", ".retrieval.jsonl"),
        ("arm2_code_tool", ".trace.jsonl"),
        ("arm3_neuro_symbolic", ".trace.jsonl"),
    ],
)
def test_a_missing_sidecar_fails_replay(tree: Path, arm: str, suffix: str) -> None:
    for path in (tree / "results/llm_runs").glob(f"*_{arm}_*{suffix}"):
        path.unlink()
    entry = _entry(replay.replay_all(tree), arm)
    assert entry["status"] == "error" and "missing input" in entry["detail"]


def test_a_tool_result_that_this_calculator_does_not_give_fails_replay(tree: Path) -> None:
    trace = next((tree / "results/llm_runs").glob("*_arm2_code_tool_*.trace.jsonl"))

    def change(row: dict) -> None:
        row["turns"][0]["tool_result"]["valor"] = "999.99"

    _edit_first_row(trace, change)
    entry = _entry(replay.replay_all(tree), "arm2_code_tool")
    assert entry["status"] == "error" and "differs from what this tree computes" in entry["detail"]


def test_an_arm3_amount_the_engine_does_not_give_fails_replay(tree: Path) -> None:
    rows = next(
        p
        for p in (tree / "results/llm_runs").glob("*_arm3_neuro_symbolic_*.jsonl")
        if p.name.count(".") == 1
    )
    lines = rows.read_text("utf-8").splitlines()
    index = next(i for i, ln in enumerate(lines) if json.loads(ln)["predicted_tax_brl"])
    row = json.loads(lines[index])
    row["predicted_tax_brl"] = "1.23"
    lines[index] = json.dumps(row, ensure_ascii=False)
    rows.write_text("\n".join(lines) + "\n", "utf-8")
    entry = _entry(replay.replay_all(tree), "arm3_neuro_symbolic")
    assert entry["status"] == "error" and "differs from what this tree derives" in entry["detail"]


def test_a_stale_retrieval_log_fails_replay(tree: Path) -> None:
    log = next((tree / "results/llm_runs").glob("*_arm1a_rag_*.retrieval.jsonl"))
    _edit_first_row(log, lambda row: row["chunk_ids"].reverse())
    entry = _entry(replay.replay_all(tree), "arm1a_rag")
    assert entry["status"] == "error" and "differs from the log" in entry["detail"]


def test_sidecar_check_reports_a_trace_cut_short(items: list, tmp_path: Path) -> None:
    out = controls.run_control("oracle", items, "arm2_code_tool", tmp_path)
    assert out["n_correct"] == len(items)
    cache = tmp_path / "oracle_arm2_code_tool.jsonl"
    _edit_first_row(api_runner.trace_path_for(cache), lambda row: row["turns"].pop())
    with pytest.raises(ArmSidecarError):
        check_arm_sidecars(items, "arm2_code_tool", cache, 0, controls.CONTROL_MAX_TOKENS)


def test_the_old_retriever_and_the_overwriting_calculator_are_gone() -> None:
    source = (ROOT / "src/contabench/harness/api_runner.py").read_text("utf-8")
    assert not (ROOT / "src/contabench/harness/bm25.py").exists()
    assert "calc_expr" not in source and "safe_decimal_eval" not in source
