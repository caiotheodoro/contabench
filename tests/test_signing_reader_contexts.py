"""The closure signing reader and the strict-parsing signing reader, on the same hostile text.

The wave-6 verifier found the two readers apart on two contexts (finding N5 of its report):
`scripts/closure_matrix.py` tested the neighbouring lines with `str.strip()`, which removes a
no-break space, so a line between two lines of U+00A0 signed there and not in
`scripts/strict_json_migration.py`; and the strict-parsing reader read a CRLF string where the
closure reader refused it. DECISIONS.md D145 makes the closure reader the intersection: a
closure line stands only where the strict-parsing reader lets its own line stand in the same
place. One string-level difference is left and held here by name: the strict-parsing reader
reads CRLF. D167 and D181 are explicit that this is not a file-level difference, because every
reader reaches `DECISIONS.md` through universal-newline decoding.

Every text here is scripted in memory. No signing line is written to any file, and the
committed `DECISIONS.md` is asserted to carry none.
"""

from __future__ import annotations

import importlib.util
import random
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HEAD = "## 2026-12-04 — D901: an entry made up for this test\n"
ABOVE = "## 2026-12-03 — D900: an entry above, made up for this test\n\n{body}\n\n"
BELOW = "\n## 2026-12-05 — D902: an entry below, made up for this test\n\n{body}\n"

# White space `str.strip()` removes and a Markdown page does not read as a blank line.
NOT_BLANK = [
    c for c in map(chr, range(0x3001)) if c.isspace() and c not in " \t\n" and not c.strip()
]


def _script(name: str):
    spec = importlib.util.spec_from_file_location(f"_n5_{name}", ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def readers():
    cm, mg = _script("closure_matrix"), _script("strict_json_migration")
    gates = cm.all_gates(cm.load_spec(), ROOT)
    gate = next(g for g in gates if g.get("options"))
    closure_line = f"{cm.SIGN}: D901 {gate['id']}={gate['options'][0]['id']}"
    strict_line = mg.signing_line(dict(mg.TREE_POLICY), "D901")

    def read(template: str) -> tuple[bool, bool, list[str]]:
        """(the closure line stands, the strict-parsing line stands, closure reasons)."""
        closure = cm.read_signatures(template.replace("{L}", closure_line), gates)
        strict = mg.read_signatures(template.replace("{L}", strict_line))
        return (
            bool(closure["standing"]),
            bool(strict["in_force"]),
            [row["reason"] for row in closure["ignored"]],
        )

    return cm, mg, gates, gate, read


def _name(chars: str) -> str:
    return "+".join(f"U+{ord(c):04X}" for c in chars)


# --- the two contexts of the finding ----------------------------------------------------------


def test_the_white_space_that_is_not_blank_holds_the_characters_of_the_finding() -> None:
    assert {"\u00a0", "\r", "\x0c", "\x0b", "\x1c", "\x85", "\u2028", "\u2029", "\u3000"} <= set(
        NOT_BLANK
    )
    assert all(unicodedata.category(c) in ("Zs", "Zl", "Zp", "Cc") for c in NOT_BLANK)


def test_a_line_between_blank_lines_and_between_lines_of_spaces_and_tabs_signs_in_both(
    readers,
) -> None:
    *_, read = readers
    for text in (
        f"{HEAD}\nText.\n\n{{L}}\n\nMore.\n",
        f"{HEAD}\nText.\n \t\n{{L}}\n  \nMore.\n",
        f"{HEAD}\n{{L}}\n",
        f"{HEAD}\nText.\n\n{{L}}",
    ):
        assert read(text) == (True, True, []), text


@pytest.mark.parametrize("char", [c for c in NOT_BLANK if c != "\r"], ids=_name)
@pytest.mark.parametrize("side", ["above", "below", "both"])
def test_a_neighbouring_line_of_white_space_that_is_not_a_space_or_a_tab_is_not_blank(
    readers, char, side
) -> None:
    """Before D145 the closure reader let every one of these stand, U+00A0 among them. A
    carriage return is the subject of the next test: one before the newline is a CRLF."""
    *_, read = readers
    above = char if side in ("above", "both") else ""
    below = char if side in ("below", "both") else ""
    for fill in ("{c}", " {c}\t", "{c}{c}"):
        text = (
            f"{HEAD}\nText.\n{fill.format(c=above) if above else ''}\n{{L}}\n"
            f"{fill.format(c=below) if below else ''}\nMore.\n"
        )
        closure, strict, reasons = read(text)
        assert not closure and not strict, (side, _name(char), fill)
        assert len(reasons) == 1 and reasons[0].startswith("not between blank lines")
        assert _name(char) in reasons[0]


def test_crlf_is_the_one_context_the_two_readers_read_apart_and_the_closure_reader_says_why(
    readers,
) -> None:
    """On strings the strict-parsing reader reads CRLF as the authorization reader does (D094);
    its file is bound by the rehearsal manifest and was not changed. The closure reader refuses,
    and no longer for a reason that names the form of the line. At a real file both see `\n`,
    because `Path.read_text` has already normalized CRLF and lone CR."""
    *_, read = readers
    plain = f"{HEAD}\nText.\n\n{{L}}\n\nMore.\n"
    for text in (plain.replace("\n", "\r\n"), f"{HEAD}\nText.\n\n{{L}}\r\n\nMore.\n"):
        closure, strict, reasons = read(text)
        assert (closure, strict) == (False, True)
        assert len(reasons) == 1 and "carriage return" in reasons[0]
    # The line ends with a newline alone and its neighbours with CRLF.
    closure, strict, reasons = read(f"{HEAD}\nText.\n\r\n{{L}}\n\r\nMore.\n")
    assert (closure, strict) == (False, True)
    assert "U+000D" in reasons[0]


@pytest.mark.parametrize(
    "text",
    [
        f"{HEAD}\nText.\n\n{{L}}\r\r\n\nMore.\n",
        f"{HEAD}\nText.\n\n\r{{L}}\n\nMore.\n",
        f"{HEAD}\nText.\r{{L}}\n\nMore.\n",
        f"{HEAD}\nText.\n\n{{L}}\rMore.\n",
        f"{HEAD}\nText.\n\r\r\n{{L}}\n\nMore.\n",
        f"{HEAD}\nText.\n\n{{L}}\u00a0\n\nMore.\n",
        f"{HEAD}\nText.\n\n\u00a0{{L}}\n\nMore.\n",
        f"{HEAD}\nText.\n\n{{L}} \n\nMore.\n",
        f"{HEAD}\nText.\n\n{{L}}\u2028\nMore.\n",
    ],
)
def test_a_carriage_return_that_is_not_one_crlf_or_white_space_on_the_line_signs_in_neither(
    readers, text
) -> None:
    *_, read = readers
    closure, strict, _ = read(text)
    assert not closure and not strict


# --- text a page does not show as a line of its own, with and without the white space --------

HIDING = {
    "html_comment": "<!--\n\n{L}\n\n-->",
    "html_comment_on_the_line": "<!-- {L} -->",
    "backtick_fence": "```\n\n{L}\n\n```",
    "tilde_fence": "~~~\n\n{L}\n\n~~~",
    "fence_in_a_block_quote": "> ```\n\n{L}\n\n> ```",
    "details": "<details>\n\n{L}\n\n</details>",
    "pre": "<pre>\n\n{L}\n\n</pre>",
    "script": "<script>\n\n{L}\n\n</script>",
    "math_block": "$$\n\n{L}\n\n$$",
    "unclosed_code_span": "A span left `open.\n\n{L}\n\nand closed` here.",
    "joined_to_the_line_above": "A sentence that runs on\n{L}\n\nMore.",
    "joined_to_the_line_below": "Text.\n\n{L}\nand a sentence below it.",
    "joined_on_both_sides": "A sentence\n{L}\nthat goes on.",
    "below_a_list_item": "- an item\n{L}\n\nMore.",
    "indented": "Text.\n\n    {L}\n\nMore.",
    "block_quote": "Text.\n\n> {L}\n\nMore.",
    "inside_a_sentence": "The line {L} is quoted here.",
    "in_a_code_span": "Text.\n\n`{L}`\n\nMore.",
}
WHITE = {
    "as_written": lambda t: t,
    "crlf": lambda t: t.replace("\n", "\r\n"),
    "nbsp_for_blank_lines": lambda t: t.replace("\n\n", "\n\u00a0\n"),
    "line_separator_for_blank_lines": lambda t: t.replace("\n\n", "\n\u2028\n"),
}


@pytest.mark.parametrize("white", WHITE)
@pytest.mark.parametrize("hiding", HIDING)
def test_a_line_hidden_or_joined_in_its_own_entry_signs_in_neither(readers, hiding, white) -> None:
    *_, read = readers
    text = WHITE[white](f"{HEAD}\n{HIDING[hiding]}\n")
    closure, strict, reasons = read(text)
    assert not closure and not strict, (hiding, white)
    assert len(reasons) == 1


OPENED_ABOVE = {
    "html_comment": ("<!--", "-->"),
    "backtick_fence": ("```", "```"),
    "tilde_fence": ("~~~", "~~~"),
    "details": ("<details>", "</details>"),
    "pre": ("<pre>", "</pre>"),
    "script": ("<script>", "</script>"),
    "math_block": ("$$", "$$"),
    "unclosed_code_span": ("a span left `open", "and closed` here"),
}


@pytest.mark.parametrize("white", ["as_written", "crlf"])
@pytest.mark.parametrize("opened", OPENED_ABOVE)
def test_a_line_hidden_by_text_opened_in_the_entry_above_signs_in_neither(
    readers, opened, white
) -> None:
    *_, read = readers
    opens, closes = OPENED_ABOVE[opened]
    text = WHITE[white](
        ABOVE.format(body=f"- text\n\n{opens}")
        + f"{HEAD}\nText.\n\n{{L}}\n\nMore.\n"
        + BELOW.format(body=f"{closes}\n\n- text")
    )
    closure, strict, reasons = read(text)
    assert not closure and not strict, (opened, white)
    assert len(reasons) == 1


def test_the_same_entries_with_nothing_opened_above_sign_in_both(readers) -> None:
    """The control of the test above: what refuses there is the opened text, not the entries."""
    *_, read = readers
    text = (
        ABOVE.format(body="- text\n\nplain")
        + f"{HEAD}\nText.\n\n{{L}}\n\nMore.\n"
        + BELOW.format(body="plain\n\n- text")
    )
    assert read(text) == (True, True, [])


# --- the closure reader is the narrower one ---------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        f"{HEAD}{{L}}\n\nMore.\n",  # directly under its heading
        f"{HEAD}\nText.\n\n{{L}}\n- an item\n",  # a list item directly below
        f"{HEAD}\nText.\n\n{{L}}\n## 2026-12-05 — D902: the next entry\n\nText.\n",
    ],
)
def test_where_the_strict_reader_stands_without_two_blank_lines_the_closure_reader_does_not(
    readers, text
) -> None:
    """The last of the three stood in the closure reader before D145: it looked for the line
    below inside the entry, and the heading of the next entry is not in it."""
    *_, read = readers
    closure, strict, reasons = read(text)
    assert (closure, strict) == (False, True)
    assert reasons == ["not between blank lines"]


_PIECES = [
    "", "", "", " ", "\t", "\u00a0", "\u2028", "\x0c", "\r", "Text.", "- an item", "* an item",
    "  continued", "<!--", "-->", "```", "~~~", "<details>", "</details>", "<pre>", "</pre>",
    "<script>", "</script>", "$$", "a span left `open", "closed` here", "> quoted", "{L}",
    "## 2026-12-06 — D903: another entry", "<!-- a comment -->", "`code`", "\u00a0{L}", "{L}\r",
]  # fmt: skip


def test_no_scripted_text_signs_in_the_closure_reader_and_not_in_the_strict_reader(
    readers,
) -> None:
    """The intersection, held on texts drawn with a fixed seed from the pieces above: wherever
    the closure line stands, the strict-parsing line in its place stands too. The draw also has
    to reach every outcome but the one refused, or it shows nothing."""
    *_, read = readers
    rng = random.Random(20261204)
    seen: dict[tuple[bool, bool], int] = {}
    for _ in range(4000):
        above = [rng.choice(_PIECES) for _ in range(rng.randint(0, 4))]
        below = [rng.choice(_PIECES) for _ in range(rng.randint(0, 4))]
        text = "\n".join([HEAD.rstrip("\n"), "", *above, "{L}", *below]) + rng.choice(["\n", ""])
        if rng.random() < 0.15:
            text = text.replace("\n", "\r\n")
        closure, strict, _ = read(text)
        seen[closure, strict] = seen.get((closure, strict), 0) + 1
        assert strict or not closure, repr(text)
    assert set(seen) == {(True, True), (False, True), (False, False)}, seen


def test_status_prints_where_a_refused_line_stands_and_why(readers) -> None:
    """Before D145 the reason was returned by the reader and printed by no command."""
    cm, _, gates, gate, _ = readers
    line = f"{cm.SIGN}: D901 {gate['id']}={gate['options'][0]['id']}"
    assert cm.refused_lines(f"{HEAD}\nText.\n\n{line}\n\nMore.\n", gates) == [
        "signing lines refused: none"
    ]
    (shown,) = cm.refused_lines(f"{HEAD}\nText.\n\n{line}\r\n\nMore.\n", gates)
    assert shown.startswith("signing line refused: D901, line 5: ") and "carriage return" in shown
    (shown,) = cm.refused_lines(f"{HEAD}\nText.\n\u00a0\n{line}\n\nMore.\n", gates)
    assert "line 5" in shown and "U+00A0" in shown
    committed = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert cm.refused_lines(committed, gates) == ["signing lines refused: none"]


# --- withdrawals ------------------------------------------------------------------------------


@pytest.mark.parametrize("gap", [" ", "  ", "\t", "\u00a0", "\u202f", "\u3000"], ids=_name)
@pytest.mark.parametrize("end", ["", "\r"], ids=["lf", "crlf"])
def test_a_closure_withdrawal_withdraws_whatever_white_space_separates_its_parts(
    readers, gap, end
) -> None:
    """Before D145 only single spaces withdrew: with a no-break space the signature stood and
    nothing was reported."""
    cm, _, gates, gate, _ = readers
    line = f"{cm.SIGN}: D901 {gate['id']}={gate['options'][0]['id']}"
    signed = f"{HEAD}\nText.\n\n{line}\n\nMore.\n\n"
    assert cm.read_signatures(signed, gates)["standing"]
    gone = f"{cm.WITHDRAW}:{gap}D901{gap}{gate['id']}{end}\n"
    assert not cm.read_signatures(signed + gone, gates)["standing"]
    # A withdrawal of another gate, or one cut by the end of its line, withdraws nothing here.
    other = f"{cm.WITHDRAW}:{gap}D901{gap}no-such-gate{end}\n"
    assert cm.read_signatures(signed + other, gates)["standing"]
    cut = f"{cm.WITHDRAW}:{gap}D901\n{gate['id']}\n"
    assert cm.read_signatures(signed + cut, gates)["standing"]


def test_known_limit_the_strict_reader_does_not_withdraw_across_a_no_break_space(readers) -> None:
    """Not repaired by D145: `scripts/strict_json_migration.py` is bound by the rehearsal
    manifest. The withdrawal that withdraws nothing is listed, so it is not silent. When the
    reader is changed this test fails and is to be rewritten as a withdrawal."""
    _, mg, *_ = readers
    signed = f"{HEAD}\nText.\n\n{mg.signing_line(dict(mg.TREE_POLICY), 'D901')}\n\nMore.\n\n"
    for gap, withdraws in ((" ", True), ("\t", True), ("\u00a0", False)):
        reading = mg.read_signatures(signed + f"{mg.WITHDRAW_MARKER}:{gap}D901\n")
        assert (reading["in_force"] == {}) is withdraws, _name(gap)
        assert bool(reading["ignored"]) is not withdraws
    crlf = mg.read_signatures(signed + f"{mg.WITHDRAW_MARKER}: D901\r\n")
    assert crlf["in_force"] == {} and crlf["withdrawn"] == ["D901"]


def test_the_h4_reader_on_the_same_white_space_after_d175() -> None:
    """`scripts/h4_signoff.py` refuses the neighbours as the strict-parsing reader does and,
    on a string, reads CRLF as it does. Since D181 its withdrawal withdraws across any
    white space other than a newline; the no-gap and zero-width forms still withdraw nothing
    and are listed."""
    h4 = _script("h4_signoff")
    choice = dict.fromkeys(h4.h4s.AXIS_NAMES, "made_up")
    line = h4.signing_line(choice, h4.DISPOSITIONS[0], "D901")
    plain = f"{HEAD}\nText.\n\n{line}\n\nMore.\n"
    for text in (plain, plain.replace("\n", "\r\n")):
        assert len(h4.read_signatures(text)["standing"]) == 1
    for char in ("\u00a0", "\u2028", "\x0c"):
        for text in (
            f"{HEAD}\nText.\n{char}\n{line}\n\nMore.\n",
            f"{HEAD}\nText.\n\n{line}\n{char}\nMore.\n",
        ):
            reading = h4.read_signatures(text)
            assert reading["signed"] == [] and len(reading["ignored"]) == 1, _name(char)
    for gap, withdraws in (
        (" ", True),
        ("  ", True),
        ("\t", True),
        ("\u00a0", True),
        ("\u2003", True),
        ("", False),
        ("\u200b", False),
    ):
        reading = h4.read_signatures(plain + f"\n{h4.WITHDRAW_MARKER}:{gap}D901\n")
        assert (reading["standing"] == []) is withdraws, _name(gap)
        assert bool(reading["ignored"]) is not withdraws


# --- the committed file -----------------------------------------------------------------------


def test_the_committed_decisions_carry_no_signature_in_either_reader(readers) -> None:
    """The file names the strict-parsing marker inside sentences, which sign nothing; it does
    not hold the closure markers at all."""
    cm, mg, gates, *_ = readers
    raw = (ROOT / "DECISIONS.md").read_bytes()
    assert b"\r" not in raw
    text = raw.decode("utf-8")
    for marker in (cm.SIGN, cm.WITHDRAW):
        assert marker not in text, marker
    for shown in (text, text.replace("\n", "\r\n"), text.replace("\n\n", "\n\u00a0\n")):
        closure, strict = cm.read_signatures(shown, gates), mg.read_signatures(shown)
        assert closure == {"standing": {}, "ignored": [], "conflicts": []}
        assert strict["in_force"] == {} and strict["withdrawn"] == []
