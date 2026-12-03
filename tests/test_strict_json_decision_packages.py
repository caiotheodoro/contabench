"""The two strict-parsing choices D077 left open, pinned as they are and measured (D088).

No model call, no `test_frozen` item. The tests of the tree's behaviour fail when a parser is
changed, which is the point: a change is the operator's choice and comes with a decision entry
(`docs/STRICT_JSON_OPERATOR_PACKET.md`).
"""

from __future__ import annotations

import json
import re
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import strict_json_decision_packages as pk  # noqa: E402

from contabench.eval import t1_real  # noqa: E402
from contabench.eval.loss import FISCAL_PROFILES, fiscal_loss_brl  # noqa: E402
from contabench.harness.api_runner import parse_strict_json_prediction  # noqa: E402
from contabench.schema import ModelPrediction  # noqa: E402

COMMITTED = json.loads(pk.OUT.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def report() -> dict[str, Any]:
    return pk.build()


def _parse(text: str) -> ModelPrediction:
    return parse_strict_json_prediction(text, "t", "arm0_parametric", "m")


def _amount(literal: str) -> ModelPrediction:
    return _parse(f'{{"primary_tax_brl": {literal}, "abstain": false}}')


# ---- the committed files ------------------------------------------------------------------------


def test_committed_manifest_and_packet_block_are_what_the_tree_produces(
    report: dict[str, Any],
) -> None:
    assert pk.OUT.read_text(encoding="utf-8") == pk.render(report)
    doc = pk.DOC.read_text(encoding="utf-8")
    assert doc == pk.doc_with_block(doc, pk.render_block(report))


def test_packet_prose_outside_the_generated_block_states_no_measurement() -> None:
    """Above the marker the packet names decisions and nothing else with a digit in it."""
    doc = pk.DOC.read_text(encoding="utf-8")
    prose = doc[: doc.index(pk.BEGIN)] + doc[doc.index(pk.END) + len(pk.END) :]
    # Names in backticks and issue numbers are references, not figures.
    prose = re.sub(r"`[^`\n]*`|\bissue \d+", " ", prose)
    for token in prose.split():
        word = token.strip(".,;:()*")
        if any(ch.isdigit() for ch in word):
            assert re.fullmatch(r"D\d{3}", word) or word == "T1-Real", word


def test_no_policy_is_chosen_and_the_tree_is_its_own_first_policy() -> None:
    for package, tree in (("amount_type", pk.AMOUNT_TREE), ("t1_real_envelope", pk.T1_TREE)):
        block = COMMITTED[package]
        assert block["tree_policy"] == tree == next(iter(block["policies"]))
        assert [p for p, body in block["policies"].items() if body["is_the_tree"]] == [tree]
        assert not {"chosen", "recommended", "decision"} & set(block)
    assert COMMITTED["no_model_call"] is True and COMMITTED["no_test_frozen_item"] is True
    source = Path(pk.__file__).read_text(encoding="utf-8")
    assert "test_frozen" not in pk.SPLITS and "frozen_access" not in source


def test_no_source_file_reads_a_policy_of_the_packet() -> None:
    """The policies live in the script; nothing under `src` applies one."""
    names = [p for p in (*pk.AMOUNT_POLICIES, *pk.T1_POLICIES) if p not in ("number_any",)]
    for path in sorted((ROOT / "src").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "strict_json_decision_packages" not in text, path
        for name in names:
            assert name not in text, (path, name)


# ---- Package A: the tree's reading of an amount -------------------------------------------------


@pytest.mark.parametrize(
    ("literal", "printed", "value"),
    [
        ("1e2", "1E+2", "100"),
        ("1E2", "1E+2", "100"),
        ("1e+2", "1E+2", "100"),
        ("1.0e2", "1.0E+2", "100"),
        ("100e-2", "1.00", "1"),
        ("1e-2", "0.01", "0.01"),
        ("1e-3", "0.001", "0.001"),  # below a centavo; so is the string "0.001"
        ("0e0", "0", "0"),
        ("-1e2", "-1E+2", "-100"),
        ("1e30", "1E+30", "1" + "0" * 30),
        ("1e-400", "1E-400", "1E-400"),  # a float reads this as zero; the text is kept
    ],
)
def test_a_numeric_amount_with_an_exponent_is_read_today(
    literal: str, printed: str, value: str
) -> None:
    pred = _amount(literal)
    assert pred.parsed_ok and not pred.abstained
    assert str(pred.predicted_tax_brl) == printed
    assert pred.predicted_tax_brl == Decimal(value)


@pytest.mark.parametrize(
    "literal",
    ['"1e2"', '"1E2"', '"1e+2"', '"1E+2"', '"1.0e2"', '"100e-2"', '"1e-2"', '"0e0"'],
)
def test_the_same_exponent_written_as_a_string_is_refused_today(literal: str) -> None:
    assert not _amount(literal).parsed_ok


def test_an_exponent_amount_is_priced_as_the_plain_amount_it_equals() -> None:
    profile, truth = FISCAL_PROFILES["audit_strict"], Decimal("100.00")
    as_exponent, as_string = _amount("1e2"), _amount('"100.00"')
    assert as_exponent.predicted_tax_brl == as_string.predicted_tax_brl
    losses = [
        fiscal_loss_brl(p.predicted_tax_brl, truth, profile, parsed_ok=p.parsed_ok)
        for p in (as_exponent, as_string, _amount('"1e2"'))
    ]
    assert losses[0] == losses[1] == 0
    # The refused string is a zero declaration: the whole amount is underpaid.
    assert losses[2] == fiscal_loss_brl(Decimal("0.00"), truth, profile) > 0


def test_a_stored_row_of_an_exponent_amount_keeps_the_exponent_and_reads_back() -> None:
    """The stored amount is `1E+2`, which the parser would refuse as a model's string."""
    pred = _amount("1e2")
    stored = json.loads(pred.model_dump_json())
    assert stored["predicted_tax_brl"] == "1E+2"
    assert not _amount(json.dumps(stored["predicted_tax_brl"])).parsed_ok
    again = ModelPrediction.model_validate_json(pred.model_dump_json())
    assert again == pred and str(again.predicted_tax_brl) == "1E+2"
    # Re-deriving the row from its text, as replay does, gives the same stored row.
    assert _amount("1e2").model_dump_json() == pred.model_dump_json()


@pytest.mark.parametrize("literal", ["1e400", "-1e400", "1e", "1e+", "e2", "1e2.5", "0x10"])
def test_exponent_forms_outside_the_double_range_or_outside_json_are_refused(
    literal: str,
) -> None:
    assert not _amount(literal).parsed_ok


def test_number_and_string_differ_in_sign_and_leading_zeros_too() -> None:
    """Not the exponent only: JSON's number grammar and the string pattern are two grammars."""
    assert _amount('"+5"').predicted_tax_brl == 5 and not _amount("+5").parsed_ok
    assert _amount('"007.50"').predicted_tax_brl == Decimal("7.50")
    assert not _amount("007.50").parsed_ok
    for literal in ("1.", ".5", '"1."', '"."', '".5"', '" 1"', '"1,5"', '"1_000"'):
        assert not _amount(literal).parsed_ok, literal


def test_an_abstention_or_a_null_amount_is_not_asked_for_its_form() -> None:
    for text in (
        '{"primary_tax_brl": 1e2, "abstain": true}',
        '{"primary_tax_brl": null, "abstain": false}',
    ):
        tree = _parse(text)
        assert tree.parsed_ok and tree.predicted_tax_brl is None
        for policy in pk.AMOUNT_POLICIES:
            assert pk.read_amount(text, policy) == pk._tree_prediction(text)
    # The string of an abstention is not read either, so an exponent string passes there.
    assert _parse('{"primary_tax_brl": "1e2", "abstain": true}').parsed_ok


def test_amount_policies_only_refuse_and_the_first_is_the_tree() -> None:
    order = list(pk.AMOUNT_POLICIES)
    for written, _ in pk.AMOUNT_PROBES:
        text = f'{{"primary_tax_brl": {written}, "abstain": false}}'
        tree = pk._tree_prediction(text)
        assert pk.read_amount(text, pk.AMOUNT_TREE) == tree
        read = [pk.read_amount(text, policy) for policy in order]
        for pred in read:
            assert pred == tree or not pred.parsed_ok
        # Each policy refuses whatever the one before it refuses.
        flags = [pred.parsed_ok for pred in read]
        assert flags == sorted(flags, reverse=True), written


def test_amount_form_is_the_models_text_and_not_a_float() -> None:
    cases = {
        '{"primary_tax_brl": "1.00"}': "string",
        '{"primary_tax_brl": 1.00}': "number_plain",
        '{"primary_tax_brl": 100}': "number_plain",
        '```json\n{"primary_tax_brl": 1E2}\n```': "number_exponent",
        '{"primary_tax_brl": 100e-2}': "number_exponent",
        '{"primary_tax_brl": null}': "null",
    }
    for text, form in cases.items():
        assert pk.amount_form(text) == form, text


def test_packet_figures_for_the_amount(report: dict[str, Any]) -> None:
    amount = report["amount_type"]
    pilot = amount["collected_answers"]
    # No answer ever collected wrote a number, so no policy moves one (D077 said so of the
    # tree's reading; here it holds for both refusals).
    assert set(pilot["amount_written_as"]) <= {"string", "null", "unparsed_by_the_tree"}
    assert set(pilot["rows_read_differently_from_the_tree"].values()) == {0}
    assert sum(pilot["amount_written_as"].values()) == pilot["n_rows"]
    for split in pk.SPLITS:
        gold = amount["gold_amounts"][split]
        # A serializer that writes a gold amount as a number writes no exponent.
        assert set(gold["written_with_an_exponent_by"].values()) == {0}
        cells = amount["scripted_bound"][split]
        n = gold["n_items"]
        unparsed = {w: {p: cells[w][p]["n_unparsed"] for p in cells[w]} for w in cells}
        assert unparsed == {
            "string": {"number_any": 0, "number_plain": 0, "string_only": 0},
            "number_plain": {"number_any": 0, "number_plain": 0, "string_only": n},
            "number_exponent": {"number_any": 0, "number_plain": n, "string_only": n},
        }
        for writing in cells:
            for policy, cell in cells[writing].items():
                read = cell["n_unparsed"] == 0
                assert cell["centavo_accuracy"] == (1.0 if read else 0.0), (writing, policy)
                assert (cell["efl_bps_audit_strict"]["mean"] == 0.0) is read


def test_the_exponent_writing_of_a_gold_amount_is_json_and_equals_the_gold() -> None:
    for gold in ("0.00", "7.00", "1234.56", "211528.39", "-12.30"):
        written = pk.AMOUNT_WRITINGS["number_exponent"](Decimal(gold))
        assert "E" in written and json.loads(written) == float(gold)
        assert _amount(written).predicted_tax_brl == Decimal(gold)


# ---- Package B: the tree's reading of a T1-Real answer ------------------------------------------


@pytest.mark.parametrize(
    ("text", "reading"),
    [
        ('```json\n{"ncm_8": "84713012"}\n```\n\n**Justificativa:** RGI 1.', "84713012"),
        ('{"ncm_8": "84713012"} (RGI 1)', "84713012"),
        ('Resposta: {"ncm_8": "84713012"}', "84713012"),
        ('<think>RGI 1</think>{"ncm_8": "84713012"}', "84713012"),
        # A refusal in prose that quotes the format is read as an answer.
        (
            'Não sei classificar. O formato seria {"ncm_8": "00000000", "abstain": false}',
            "00000000",
        ),
        # The object inside a list is read; the main parser refuses a list.
        ('[{"ncm_8": "84713012"}]', "84713012"),
        ('[1, {"ncm_8": "84713012"}, 2]', "84713012"),
        ('x} {"ncm_8": "84713012"}', "84713012"),
        ('{"ncm_8": "84713012"}{', "84713012"),
        # Where the span is not one object, nothing is chosen.
        ('{"ncm_8": "11111111"} ou {"ncm_8": "22222222"}', None),
        ('Nota {RGI 1}: {"ncm_8": "84713012"}', None),
        ('{"ncm_8": "84713012"} (ver {nota})', None),
        ('{"answer": {"ncm_8": "84713012"}}', None),
        ('"{\\"ncm_8\\": \\"84713012\\"}"', None),
        ('{"ncm_8": "8471', None),
        ("", None),
    ],
)
def test_t1_real_reads_an_object_from_surrounding_text_today(
    text: str, reading: str | None
) -> None:
    assert t1_real.parse_ncm(text) == (reading, False)


def test_the_arms_parser_refuses_every_envelope_but_a_bare_object_and_one_fence() -> None:
    body = '{"primary_tax_brl": "1.00", "abstain": false}'
    assert _parse(body).parsed_ok and _parse(f"```json\n{body}\n```").parsed_ok
    assert _parse(f"  ```\n{body}\n```  ").parsed_ok
    for text in (
        f"```json\n{body}\n```\n\n**Justificativa:** art. 1.",
        f"{body} (art. 1)",
        f"Resposta: {body}",
        f"<think>x</think>{body}",
        f"[{body}]",
        f"{body}{{",
        f"x}} {body}",
        f"```json\n{body}\n```\n```json\n{body}\n```",
    ):
        assert not _parse(text).parsed_ok, text


def test_envelope_names_where_the_span_sits() -> None:
    cases = {
        '{"ncm_8": "84713012"}': "bare_object",
        ' \n{"ncm_8": "84713012"}\n': "bare_object",
        '```json\n{"ncm_8": "84713012"}\n```': "one_fence",
        '```\n{"ncm_8": "84713012"}\n```': "one_fence",
        '```json\n{"ncm_8": "84713012"}\n```\ntexto': "fence_then_text",
        '{"ncm_8": "84713012"} texto': "object_then_text",
        'texto {"ncm_8": "84713012"}': "text_then_object",
        'texto {"ncm_8": "84713012"} texto': "text_on_both_sides",
        '```python\n{"ncm_8": "84713012"}\n```': "text_on_both_sides",
        "sem objeto": "no_braces",
        '{"ncm_8": "8471': "no_braces",
    }
    for text, shape in cases.items():
        assert pk.envelope(text) == shape, text


def test_t1_policies_only_refuse_and_the_arms_envelope_is_the_arms_parser() -> None:
    order = list(pk.T1_POLICIES)
    rows = [
        row["raw_text"]
        for path in sorted(pk.T1_REAL_DIR.glob("*_n60.jsonl"))
        for row in pk._jsonl(path)
    ]
    texts = [text for text, _ in pk.T1_PROBES] + rows
    assert len(rows) == COMMITTED["t1_real_envelope"]["totals"]["n_rows"]
    for text in texts:
        tree = t1_real.parse_ncm(text)
        assert pk.read_ncm(text, pk.T1_TREE) == tree
        read = [pk.read_ncm(text, policy) for policy in order]
        for reading in read:
            assert reading in (tree, (None, False))
        kept = [reading == tree for reading in read]
        assert kept == sorted(kept, reverse=True), text
        # `one_object_bare_or_fenced` passes over exactly what the arms' parser passes over:
        # the same text with an amount beside the code is parsed by one iff read by the other.
        if tree != (None, False):
            as_arm_answer = text.replace('"ncm_8"', '"primary_tax_brl": "1.00", "ncm_8"', 1)
            assert _parse(as_arm_answer).parsed_ok is (
                pk.read_ncm(text, "one_object_bare_or_fenced") == tree
            ), text


def test_packet_figures_for_t1_real(report: dict[str, Any]) -> None:
    t1 = report["t1_real_envelope"]
    per_policy = t1["totals"]["per_policy"]
    # The count D077 states and `tests/test_strict_json_residuals.py` asserts: the rows read
    # only because text around the object is passed over.
    assert t1["totals"]["n_rows"] == 360
    assert per_policy["one_object_bare_or_fenced"]["n_rows_whose_stored_reading_moves"] == 31
    assert per_policy["first_to_last_brace"] == {
        "n_rows_whose_stored_reading_moves": 0,
        "n_runs_with_a_changed_summary": 0,
        "n_summary_values_changed": 0,
    }
    # Every one of those rows is a fenced object followed by text; a reader that passes over
    # text after the object and none before it moves no committed row.
    assert per_policy["object_first_then_text"]["n_rows_whose_stored_reading_moves"] == 0
    moved_runs = [
        run
        for run in t1["runs"]
        if run["policies"]["one_object_bare_or_fenced"]["n_rows_whose_stored_reading_moves"]
    ]
    assert len(moved_runs) == 1
    (run,) = moved_runs
    assert run["envelopes"]["fence_then_text"] == {
        "n_code_read_by_the_tree": 31,
        "n_cut_by_token_budget": 0,
        "n_rows": 31,
    }
    # No answer cut by the token budget has an object to read under any policy.
    assert run["envelopes"]["no_braces"]["n_rows"] == run["n_cut_by_token_budget"]
    for each in t1["runs"]:
        committed = json.loads((ROOT / each["summary"]).read_text(encoding="utf-8"))
        assert each["policies"][pk.T1_TREE]["strata"] == committed["strata"]
        for policy, block in each["policies"].items():
            before = committed["strata"]["all"]["n_unparseable"]
            after = block["strata"]["all"]["n_unparseable"]
            assert after - before == block["n_rows_whose_stored_reading_moves"], policy
            # A stricter envelope can only lose agreement at every level.
            for stratum, figures in block["strata"].items():
                for level in t1_real.LEVELS:
                    assert figures[level]["mean"] <= committed["strata"][stratum][level]["mean"]
