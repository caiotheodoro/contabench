"""Issue 25 residuals closed by DECISIONS.md D077: adversarial cases, no model call.

The T1-Real and rehearsal parsers read through `strict_json`; a numeric amount is read from its
own text; the calculator has its own grammar; a provider's token report is read as written and
its inconsistencies are counted.
"""

from __future__ import annotations

import hashlib
import importlib.util
import inspect
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from contabench.analysis import selective
from contabench.audit import replay
from contabench.eval import t1_real
from contabench.harness import calc_tool, strict_json, token_accounting, tool_loop
from contabench.harness.api_runner import parse_strict_json_prediction
from contabench.rehearsal import dryrun

ROOT = Path(__file__).resolve().parents[1]
T1_REAL_ROWS = sorted((ROOT / "results" / "t1_real").glob("*_n60.jsonl"))
PILOT_ROWS = sorted(
    p
    for p in (ROOT / "data" / "withdrawn" / "pilot_d043" / "llm_runs").glob("*.jsonl")
    if not p.name.endswith(".usage.jsonl")
)


def _rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]


def _parse(text: str) -> Any:
    return parse_strict_json_prediction(text, "t", "arm0_parametric", "m")


# ---- T1-Real parser ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        '{"ncm_8": "04022110", "ncm_8": "84713012", "abstain": false}',  # a key written twice
        '{"ncm_8": "04022110", "abstain": false, "abstain": true}',
        '{"ncm_8": "04022110", "confidence": NaN, "abstain": false}',
        '{"ncm_8": "04022110", "confidence": Infinity, "abstain": false}',
        '{"ncm_8": "04022110", "confidence": -Infinity}',
        '{"ncm_8": "04022110", "abstain": "false"}',  # bool("false") is True
        '{"ncm_8": "04022110", "abstain": 1}',
        '{"ncm_8": "04022110", "abstain": null}',
        '["04022110"]',
        "{" * 100000,
    ],
)
def test_t1_real_refuses_what_json_loads_would_choose(text: str) -> None:
    assert t1_real.parse_ncm(text) == (None, False)


@pytest.mark.parametrize(
    "code",
    [
        "84713012.0",  # nine digits
        "abc8471d3012",  # letters were dropped before D077
        "8471-30-12",
        "８４７１３０１２",  # full-width digits
        "84713012\n",
        "0402211",
    ],
)
def test_t1_real_code_is_eight_ascii_digits_with_dots_and_spaces_only(code: str) -> None:
    assert t1_real.parse_ncm(json.dumps({"ncm_8": code, "abstain": False})) == (None, False)


def test_t1_real_code_is_a_string_and_keeps_its_one_tolerance() -> None:
    assert t1_real.parse_ncm('{"ncm_8": 84713012, "abstain": false}') == (None, False)
    assert t1_real.parse_ncm('{"ncm_8": 8471.3012}') == (None, False)
    assert t1_real.parse_ncm('{"ncm_8": "8471.30.12"}') == ("84713012", False)
    assert t1_real.parse_ncm('{"ncm_8": "8471 30 12", "abstain": true}') == ("84713012", True)
    # Still read, and disclosed: an object with prose around it.
    assert t1_real.parse_ncm('Resposta: {"ncm_8": "84713012"} (RGI 1)') == ("84713012", False)


def test_every_committed_t1_real_row_reads_the_same_and_none_needed_a_choice() -> None:
    """D077 moves no T1-Real answer: stored fields equal the strict reading of the text."""
    assert len(T1_REAL_ROWS) == 3
    n_rows = n_prose = 0
    for path in T1_REAL_ROWS:
        for row in _rows(path):
            n_rows += 1
            assert (row["predicted_ncm_8"], row["abstained"]) == t1_real.parse_ncm(
                row["raw_text"]
            ), row["ruling_id"]
            text = row["raw_text"].strip()
            fenced = tool_loop._FENCE_RE.fullmatch(text)
            n_prose += row["predicted_ncm_8"] is not None and not (
                text.startswith("{") and text.endswith("}") or fenced
            )
    # The residual the decision entry states: answers the main parser would not read, because
    # prose follows the object. Making T1-Real as strict would move these rows.
    assert (n_rows, n_prose) == (360, 31)


def test_t1_real_cached_row_is_trusted_for_its_text_only(tmp_path: Path) -> None:
    items = t1_real.sample_items("dev", 1, seed=0)

    def fake(system_prompt: str, user_prompt: str) -> tuple[str, dict[str, Any]]:
        return '{"ncm_8": "00000000", "abstain": false}', {"finish_reason": "stop"}

    path = tmp_path / "cache.jsonl"
    t1_real.run(items, path, fake)
    rows = _rows(path)
    for field, value in (("predicted_ncm_8", items[0]["ncm_8"]), ("abstained", True)):
        edited = [{**rows[0], field: value}, *rows[1:]]
        path.write_text("".join(json.dumps(r) + "\n" for r in edited), "utf-8")
        with pytest.raises(t1_real.CachedAnswerMismatch):
            t1_real.run(items, path, fake)


def test_replay_fails_on_an_edited_t1_real_answer(tmp_path: Path) -> None:
    summary = sorted((ROOT / "results" / "t1_real").glob("*_summary.json"))[0]
    raw = summary.with_name(summary.name.removesuffix("_summary.json") + ".jsonl")
    folder = tmp_path / "results" / "t1_real"
    folder.mkdir(parents=True)
    (folder / summary.name).write_bytes(summary.read_bytes())
    rows = _rows(raw)
    target = next(r for r in rows if r["predicted_ncm_8"] is not None)
    target["predicted_ncm_8"] = "00000000"
    (folder / raw.name).write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8"
    )
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(replay.ReplayError, match="differs from what this tree (reads|derives)"):
        replay._rebuild_t1_real(folder / summary.name, work, replay._Refusals())


# ---- rehearsal second turn ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        '{"fields": {"cbs_cash_brl": "1.00"}, "fields": {"cbs_cash_brl": "2.00"}}',
        '{"fields": {"cbs_cash_brl": "1.00", "cbs_cash_brl": "2.00"}}',
        '{"fields": {"cbs_cash_brl": NaN}}',
        '{"fields": {"cbs_cash_brl": -Infinity}}',
        '{"fields": ["1.00"]}',
        '{"fields": null}',
        "[" * 100000,
    ],
)
def test_rehearsal_second_turn_refuses_what_json_loads_would_choose(text: str) -> None:
    assert dryrun._turn2_fields(text) is None


def test_rehearsal_second_turn_reads_a_plain_object() -> None:
    assert dryrun._turn2_fields(' {"fields": {"cbs_cash_brl": "1.00"}} ') == {
        "cbs_cash_brl": "1.00"
    }


# ---- an amount written as a JSON number -----------------------------------------------------------


@pytest.mark.parametrize(
    ("literal", "amount"),
    [
        ("12.5", "12.5"),
        ("12.50", "12.50"),
        ("0.1", "0.1"),
        ("-3", "-3"),
        # The nearest double of each of these three prints as another amount.
        ("12345678901234567.89", "12345678901234567.89"),
        ("0.3000000000000000444", "0.3000000000000000444"),
        ("1.0000000000000000001", "1.0000000000000000001"),
        ("1e3", "1E+3"),
    ],
)
def test_a_numeric_amount_is_read_from_its_text_not_through_a_float(
    literal: str, amount: str
) -> None:
    for text in (
        f'{{"primary_tax_brl": {literal}}}',
        f'```json\n{{"confidence": 0.25, "primary_tax_brl": {literal}, "fields": {{"x": 0.1}}}}\n```',
    ):
        pred = _parse(text)
        assert pred.parsed_ok and pred.predicted_tax_brl == Decimal(amount)
        assert str(pred.predicted_tax_brl) == amount
    # Only the amount changes type: confidence and `fields` are what they were.
    assert pred.confidence == 0.25 and pred.predicted_fields == {"x": 0.1}
    assert type(pred.predicted_fields["x"]) is float


@pytest.mark.parametrize("literal", ["1e999", "-1e999", "NaN", "Infinity", "true", "[1]", "{}"])
def test_a_numeric_amount_outside_the_double_range_or_of_another_type_stays_refused(
    literal: str,
) -> None:
    assert not _parse(f'{{"primary_tax_brl": {literal}}}').parsed_ok


def test_a_numeric_amount_does_not_lift_the_refusal_of_a_repeated_key() -> None:
    assert not _parse('{"primary_tax_brl": 1.5, "primary_tax_brl": 2.5}').parsed_ok
    assert not _parse('{"primary_tax_brl": 1.5, "fields": {"a": 1, "a": 2}}').parsed_ok


@pytest.mark.parametrize("other", ["1e99999999999999999999", "1e-99999999999999999999", "1e999"])
def test_reading_a_numeric_amount_exactly_does_not_decide_on_another_key(other: str) -> None:
    """`Decimal` has no value for an exponent of twenty digits; a float has (0 or infinity)."""
    as_text = _parse(f'{{"primary_tax_brl": "1.50", "x": {other}}}')
    as_number = _parse(f'{{"primary_tax_brl": 1.50, "x": {other}}}')
    assert as_text.parsed_ok and as_number.parsed_ok
    assert str(as_text.predicted_tax_brl) == str(as_number.predicted_tax_brl) == "1.50"


@pytest.mark.parametrize("literal", ["1e-99999999999999999999", "0.0e-99999999999999999999"])
def test_a_numeric_amount_whose_text_has_no_decimal_is_refused_not_read_as_zero(
    literal: str,
) -> None:
    assert float(literal) == 0.0  # what the float reading would have declared
    assert not _parse(f'{{"primary_tax_brl": {literal}}}').parsed_ok


def test_strict_loads_options_keep_the_refusal_of_a_repeated_key() -> None:
    for options in ({}, {"exact_numbers": True}, {"allow_constants": True}):
        with pytest.raises(ValueError, match="written twice"):
            strict_json.loads('{"a": 1.5, "a": 2.5}', **options)
    with pytest.raises(ValueError, match="not JSON"):
        strict_json.loads('{"a": NaN}', exact_numbers=True)
    assert strict_json.loads('{"a": 1.10, "b": 3}', exact_numbers=True) == {
        "a": Decimal("1.10"),
        "b": 3,
    }
    assert str(strict_json.loads("[1.10]", exact_numbers=True)[0]) == "1.10"


@pytest.mark.parametrize(
    "text",
    [
        '{"primary_tax_brl": "1.00", "primary_tax_brl": "2.00", "confidence": 0.5}',
        '{"primary_tax_brl": "1.00", "primary_tax_brl": "2.00", "confidence": "0.9"}',
        '{"primary_tax_brl": "1.00", "confidence": 2, "confidence": 0.5}',
        '{"primary_tax_brl": "1.00", "confidence": 0.5, "fields": {"a": 1, "a": 2}}',
    ],
)
def test_confidence_census_does_not_call_a_repeated_key_a_confidence_matter(text: str) -> None:
    """Before D077 the census dropped one of the two values and reported the confidence."""
    assert not _parse(text).parsed_ok
    assert selective.confidence_status(text) == "answer_unparseable"


def test_confidence_census_still_tells_a_non_finite_confidence() -> None:
    for word in ("NaN", "Infinity", "-Infinity"):
        text = f'{{"primary_tax_brl": "1.00", "confidence": {word}}}'
        assert selective.confidence_status(text) == "non_finite"


def test_no_withdrawn_pilot_answer_wrote_its_amount_as_a_number() -> None:
    """So neither reading of a numeric amount, nor refusing one, moves an answer collected."""
    assert PILOT_ROWS
    for path in PILOT_ROWS:
        for row in _rows(path):
            if not _parse(row["raw_text"]).parsed_ok:
                continue
            text = row["raw_text"].strip()
            fenced = tool_loop._FENCE_RE.fullmatch(text)
            obj = json.loads(fenced.group(1) if fenced else text)
            assert obj["primary_tax_brl"] is None or isinstance(obj["primary_tax_brl"], str)


# ---- calculator grammar ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("expr", "code"),
    [
        ("1 + 1 # soma", "unsupported_syntax"),
        ("# 1", "unsupported_syntax"),
        ("1 + \\\n1", "unsupported_syntax"),
        ("1; 2", "unsupported_syntax"),
        ("1 % 2", "unsupported_syntax"),
        ("1 // 2", "unsupported_syntax"),
        ("1 == 1", "unsupported_syntax"),
        ("[1][0]", "unsupported_syntax"),
        ("(1).real", "unsupported_syntax"),
        ("1\u00a0+ 1", "unsupported_syntax"),
        ("1 + １", "unsupported_syntax"),
        ("min", "unsupported_syntax"),
        ("min(1, x)", "unsupported_syntax"),
        ("min(a=1)", "unsupported_syntax"),
        ("", "syntax_error"),
        ("   ", "syntax_error"),
        ("()", "syntax_error"),
        ("(1", "syntax_error"),
        ("1)", "syntax_error"),
        ("1 2", "syntax_error"),
        ("1 (2)", "syntax_error"),
        ("min(1,)", "syntax_error"),
        ("* 2", "syntax_error"),
        ("1 / 0 + (", "syntax_error"),  # structure is judged before anything is evaluated
        ("1e3 + (", "syntax_error"),
        ("1 / 0 + 1e3", "division_by_zero"),  # then evaluation, left to right
        ("1e3 + 1 / 0", "bad_literal"),
        ("nope(1 / 0)", "unknown_function"),
        ("abs(1, 1 / 0)", "bad_arguments"),
        ("round_half_up(1.5, 1.0)", "bad_arguments"),
        ("round_half_up(1.5, -1)", "bad_arguments"),
        ("round_half_up(1.5, 1 + 1)", "bad_arguments"),
        ("round_half_up(1.5, +1)", "bad_arguments"),  # a sign is kept, not folded away
        ("round_half_up(1.5, --1)", "bad_arguments"),
        ("round_half_up(1.5, +-+-1)", "bad_arguments"),
        ("round_half_even(0, +0)", "bad_arguments"),
        ("round_half_up(1.5, " + "9" * 5000 + ")", "too_long"),
        ("round_half_up(1.5, " + "9" * 500 + ")", "bad_arguments"),
        ("1.2.3", "bad_literal"),
        ("1abc", "bad_literal"),
        (".5", "bad_literal"),
        ("5.", "bad_literal"),
        ("1_000", "bad_literal"),
        ("0x10", "bad_literal"),
        ("1j", "bad_literal"),
        ("(" * 33 + "1" + ")" * 33, "too_complex"),
        ("abs(" * 33 + "1" + ")" * 33, "too_complex"),
        ("(" * 900 + "1" + ")" * 900, "too_complex"),  # a recursion error under the old reading
        ("+".join(["1"] * 202), "too_complex"),
        ("-" * 401 + "1", "too_complex"),
        ("0 / 0", "overflow"),
    ],
)
def test_calculator_refusal_is_decided_by_its_own_grammar(expr: str, code: str) -> None:
    assert calc_tool.tool_result(expr) == {"ok": False, "erro": code}


@pytest.mark.parametrize(
    ("expr", "value"),
    [
        ("(" * 32 + "1" + ")" * 32, "1"),
        ("+".join(["1"] * 200), "200"),
        ("1 +\n\t2\r\n", "3"),
        ("007 + 0.50", "7.50"),  # a syntax error under the interpreter's grammar
        ("--2", "2"),
        ("+2", "2"),
        ("++2 - +3", "-1"),
        ("round_half_up(+1.25, 1)", "1.3"),
        ("round_half_up(1.25, (1))", "1.3"),  # brackets are not a node; so it was before D077
        ("-+-2 * -3", "-6"),
        ("2 - -3", "5"),
        ("2 * (3 + 4) / 7", "2"),
        ("1 - 2 - 3", "-4"),
        ("8 / 4 / 2", "1"),
        ("-0", "0"),
        ("max(min(1, 2), abs(-3), round_half_even(0.125, 2))", "3"),
        ("round_half_up(0.125, 2)", "0.13"),
        ("round_half_even(0.125, 2)", "0.12"),
    ],
)
def test_calculator_values_under_its_own_grammar(expr: str, value: str) -> None:
    assert calc_tool.tool_result(expr) == {"ok": True, "valor": value}


def test_calculator_reads_no_interpreter_grammar() -> None:
    source = Path(calc_tool.__file__).read_text(encoding="utf-8")
    code = source.split('"""', 2)[2]
    for name in ("import ast", "ast.", "tokenize.", "import tokenize", "literal_eval"):
        assert name not in code, name
    assert calc_tool.contract()["calc_version"] == 2
    assert calc_tool.contract()["max_depth"] == calc_tool.MAX_DEPTH


def test_calculator_stack_use_is_bounded_by_its_own_depth_limit() -> None:
    """At most a few frames per bracket and `MAX_DEPTH` brackets: 400 spare frames suffice,
    whatever the length of the expression, where the default limit leaves about 900."""
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(400 + len(inspect.stack()))
    try:
        deep = "abs(-(" * 16 + "1" + "))" * 16
        assert calc_tool.tool_result(deep) == {"ok": True, "valor": "1"}
        assert calc_tool.tool_result("(" * 1000)["erro"] == "too_complex"
        assert calc_tool.tool_result("-" * 1990 + "1")["erro"] == "too_complex"
        assert calc_tool.tool_result("+".join(["1"] * 200))["valor"] == "200"
    finally:
        sys.setrecursionlimit(limit)


# ---- provider token report ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "usage",
    [
        None,
        [],
        "x",
        {"prompt_tokens": "12", "completion_tokens": 3.0},
        {"prompt_tokens": True, "completion_tokens": -1},
        {"completion_tokens_details": [1], "opencode": "x"},
        {"completion_tokens_details": {"reasoning_tokens": "4"}, "opencode": {"list_cost": "1"}},
        {"opencode": {"list_cost": float("nan")}},
        {"opencode": {"list_cost": -0.5}},
        {"opencode": {"list_cost": True}},
    ],
)
def test_a_usage_block_of_the_wrong_shape_is_null_and_never_a_crash_or_a_guess(usage: Any) -> None:
    assert token_accounting.read_provider_usage({"usage": usage}) == {
        "prompt_tokens": None,
        "completion_tokens": None,
        "reasoning_tokens": None,
        "list_cost_usd": None,
    }
    assert token_accounting.read_provider_usage([])["completion_tokens"] is None


def test_a_usage_block_is_kept_as_written() -> None:
    body = {
        "usage": {
            "prompt_tokens": 10,
            "completion_tokens": 7,
            "completion_tokens_details": {"reasoning_tokens": 5},
            "opencode": {"list_cost": 0.00012},
        }
    }
    assert token_accounting.read_provider_usage(body) == {
        "prompt_tokens": 10,
        "completion_tokens": 7,
        "reasoning_tokens": 5,
        "list_cost_usd": 0.00012,
    }


FINAL = json.dumps({"primary_tax_brl": "12.34", "confidence": 0.5, "abstain": False})
CALC = json.dumps({"tool": "calc", "expr": "1 + 1"})


def _converse(script: list[tuple[str, dict[str, Any]]], budget: int = 100) -> Any:
    turns = list(script)
    return tool_loop.run_conversation(
        "p", lambda messages, offered: turns.pop(0), budget, lambda text: _parse(text).parsed_ok
    )


def test_token_reports_are_flagged_and_change_no_budget_and_no_status() -> None:
    conv = _converse(
        [
            (CALC, {"completion_tokens": 10}),  # no reasoning count
            (CALC, {"completion_tokens": 10, "reasoning_tokens": 4}),  # consistent
            (CALC, {"completion_tokens": 5, "reasoning_tokens": 50}),  # reasoning outside
            (CALC, {"completion_tokens": 0, "reasoning_tokens": "7"}),  # zero for text
            (FINAL, {"completion_tokens": 90, "reasoning_tokens": 0}),  # 75 were offered
        ]
    )
    record = conv.record()
    assert conv.status == "answered" and record["completion_tokens"] == 115
    assert [t["token_flags"] for t in record["turns"]] == [
        ["reasoning_unreported"],
        [],
        ["reasoning_exceeds_completion"],
        ["zero_completion_for_text", "reasoning_unreported"],
        ["completion_exceeds_offer"],
    ]
    assert [t["reasoning_tokens"] for t in record["turns"]] == [None, 4, 50, None, 0]
    assert [t["max_tokens"] for t in record["turns"]] == [100, 90, 80, 75, 75]
    assert record["token_flags"] == {
        "completion_exceeds_offer": 1,
        "zero_completion_for_text": 1,
        "reasoning_unreported": 2,
        "reasoning_exceeds_completion": 1,
    }
    assert set(record["token_flags"]) == set(token_accounting.TOKEN_FLAGS)
    # Replay recomputes the same flags from the record and calls nothing.
    again = tool_loop.replay_conversation("p", record, 100, lambda text: _parse(text).parsed_ok)
    assert again.record() == record


@pytest.mark.parametrize("count", [None, "10", 10.0, True, -1])
def test_a_completion_count_that_is_not_a_count_still_stops_the_run(count: Any) -> None:
    with pytest.raises(tool_loop.ArmHarnessError):
        _converse([(FINAL, {"completion_tokens": count})])


def test_an_over_reported_turn_ends_the_conversation_at_the_next_one() -> None:
    conv = _converse([(CALC, {"completion_tokens": 500}), (FINAL, {"completion_tokens": 1})])
    assert conv.status == "token_budget_exhausted" and len(conv.turns) == 1
    assert conv.turns[0].token_flags == ["completion_exceeds_offer", "reasoning_unreported"]


def test_a_trace_without_the_token_report_does_not_replay() -> None:
    record = _converse([(FINAL, {"completion_tokens": 1})]).record()
    del record["turns"][0]["reasoning_tokens"]
    with pytest.raises(KeyError):
        tool_loop.replay_conversation("p", record, 100, lambda text: True)


# ---- the calculator against the one it replaced ---------------------------------------------------


def _comparison() -> Any:
    spec = importlib.util.spec_from_file_location(
        "calc_grammar_comparison", ROOT / "scripts" / "calc_grammar_comparison.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_calculator_comparison_with_the_earlier_one_is_the_committed_one() -> None:
    """`data/manifests/calc_grammar_comparison.json` is what the script computes on this tree.

    The counts against the earlier module are compared only under the interpreter that wrote
    them, since that module reads the interpreter's grammar. Under any interpreter: no
    expression has two values and none the earlier one accepted is refused.
    """
    script = _comparison()
    committed = json.loads(script.OUT.read_text("utf-8"))
    report = script.build()
    for key in ("schema_version", "decision", "earlier_module", "generator", "new"):
        assert report[key] == committed[key], key
    if report["against_earlier"]["python"] == committed["against_earlier"]["python"]:
        assert report["against_earlier"] == committed["against_earlier"]
    for found in (report["against_earlier"], committed["against_earlier"]):
        assert found["both_accept_values_differ"] == 0
        assert found["earlier_accepts_new_refuses"] == 0
        # What the new one accepts and the earlier one refused is a literal with a leading zero.
        assert found["new_accepts_earlier_refuses_no_leading_zero"] == 0
    assert script.OUT.read_text("utf-8") == script.render(committed)


def test_the_earlier_calculator_is_kept_byte_for_byte_and_used_by_nothing() -> None:
    script = _comparison()
    earlier = script.EARLIER.read_bytes()
    # The hash `gold_hashes.json` carried for `harness/calc_tool.py` before D077.
    assert hashlib.sha256(earlier).hexdigest() == (
        "9f125beb7ca09bab341e0765a5dc974cf72af01d40c4e8f7a12a3770bdbd22eb"
    )
    for path in sorted((ROOT / "src").rglob("*.py")):
        assert "calc_tool_v1" not in path.read_text("utf-8"), path
