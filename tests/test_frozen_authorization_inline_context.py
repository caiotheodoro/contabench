"""An open code span or a `$$` above a grant refuses it (DECISIONS.md D107).

The wave-4 verifier found two contexts in which the reader of D094 still granted: a marker line
after an inline code span left open across a blank line, and a marker line inside a `$$` math
block. Both are reproduced here against the reading of D094, which is the reader of this tree
with the two predicates of D107 switched off. The oracles below are written apart from
`src/contabench/frozen.py` and say when a page that lets a code span or a math block run past
a blank line would not show a line as a line of its own. No entry is written to the real
`DECISIONS.md`, no item of `test_frozen` is built, and no model is called.
"""

from __future__ import annotations

import importlib.util
import random
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from contabench import frozen

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")


def _load_d094_tests():  # noqa: ANN202
    name = "test_frozen_authorization_context"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "tests" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


D094 = _load_d094_tests()
E900, E901, G, R, GRANT = D094.E900, D094.E901, D094.G, D094.R, D094.GRANT


@contextmanager
def d094_reading() -> Iterator[None]:
    """The reader as it stood before D107: the same code with the two new predicates off."""
    saved = frozen._backticks_left_open, frozen._math_delimiter_shown
    frozen._backticks_left_open = lambda body: False  # type: ignore[assignment]
    frozen._math_delimiter_shown = lambda body, *, literal: False  # type: ignore[assignment]
    try:
        yield
    finally:
        frozen._backticks_left_open, frozen._math_delimiter_shown = saved  # type: ignore[assignment]


def _grants_under_d094(text: str) -> set[tuple[str, str]]:
    with d094_reading():
        return set(frozen.read_decisions(text).grants)


def _refused(tmp_path: Path, text: str) -> str:
    path = tmp_path / "DECISIONS.md"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(frozen.FrozenSplitAccessError) as caught:
        frozen.authorize("leak_probe", "D900", path)
    return str(caught.value)


def test_the_d094_reading_is_the_committed_reader_of_the_base_on_the_base_cases() -> None:
    """With the predicates off, every case of the D094 test file reads as that file expects,
    so the switch stands in for the reader this lane started from."""
    with d094_reading():
        for _, text, _ in D094.HOSTILE:
            assert frozen.read_decisions(text).grants == ()
        for _, text in D094.VALID:
            assert set(frozen.read_decisions(text).grants) == {GRANT}


# ---------------------------------------------------------------------------
# 1. The two findings of the wave-4 verifier, and their neighbours
# ---------------------------------------------------------------------------

SPAN = "leaves an inline code span open"
MATH = "outside a code span"

HOSTILE: list[tuple[str, str, str]] = [
    # (name, whole file, part of the reason given)
    ("open span, blank line, bare line", f"{E900}\nThe line is `not\n\n{G}\n", SPAN),
    ("open span in a list item, blank line, item", f"{E900}- text `open\n\n- {G}\n", SPAN),
    ("open span in the item above", f"{E900}- text `open\n- {G}\n", SPAN),
    ("span closed below the line", f"{E900}- text `open\n\n- {G}\n\nclosed` here.\n", SPAN),
    ("span closed on the next line", f"{E900}- a `b\n  c` d\n\n- {G}\n", SPAN),
    ("open span of two backticks", f"{E900}- text ``open ` still\n\n- {G}\n", SPAN),
    ("open span in an earlier entry", f"{E901}- text `open\n\n{E900}- {G}\n", SPAN),
    ("open span in the entry heading", f"## 2026-12-09 — D900: An `Entry\n\n- {G}\n", SPAN),
    ("open span before the first entry", f"Notes on `this file\n\n{E900}- {G}\n", SPAN),
    ("escaped backtick, then one that opens", f"{E900}- a \\` b ` c\n\n- {G}\n", SPAN),
    ("backtick after a backslash, as text", f"{E900}- a \\` b\n\n- {G}\n", SPAN),
    ("open span after a closed one", f"{E900}- `a` and `b\n\n- {G}\n", SPAN),
    ("span that ends in a backslash", f"{E900}- The path `a\\` and `b`.\n\n- {G}\n", SPAN),
    ("three backticks inside a sentence", f"{E900}- see ``` here\n\n- {G}\n", SPAN),
    ("math block, line between blank lines", f"{E900}\n$$\n\n{G}\n\n$$\n", MATH),
    ("math block, list item", f"{E900}\n$$\n\n- {G}\n\n$$\n", MATH),
    ("math block never closed", f"{E900}\n$$\n\n- **Access:** `{G}`\n", MATH),
    ("math block closed above the line", f"{E900}\n$$\nx\n$$\n\n- {G}\n", MATH),
    ("math opened inside a sentence", f"{E900}- where $$ x =\n\n- {G}\n\n- 1 $$\n", MATH),
    ("math opened in an earlier entry", f"{E901}\n$$\n\n{E900}- {G}\n", MATH),
    ("math in a quote", f"{E900}\n> $$\n\n- {G}\n", MATH),
    ("math indented", f"{E900}\n   $$\n\n- {G}\n", MATH),
    ("math on one line", f"{E900}- $$x$$\n\n- {G}\n", MATH),
    ("three dollar signs", f"{E900}- $$$\n\n- {G}\n", MATH),
    ("escaped dollar signs", f"{E900}- \\$$\n\n- {G}\n", MATH),
    (
        "math delimiter in backticks inside an HTML block",
        f"{E900}\n<div></div>\n`$$`\n\n- {G}\n",
        MATH,
    ),
]


@pytest.mark.parametrize(("name", "text", "why"), HOSTILE, ids=[h[0] for h in HOSTILE])
def test_an_open_span_or_a_math_delimiter_above_the_line_grants_nothing(
    tmp_path: Path, name: str, text: str, why: str
) -> None:
    assert _grants_under_d094(text) == {GRANT}, f"{name}: D094 did not grant, nothing shown"
    before, now = D094._same_but_grants(text)
    assert before == {GRANT} and now == set()
    assert frozen.standing_authorizations(text) == []
    assert why in _refused(tmp_path, text)
    reading = frozen.read_decisions(text)
    assert any(why in reason for _, _, reason in reading.ignored)
    assert reading.inline_unread_from is not None
    # The refusal names the line that opened the span or holds the delimiter.
    opener = text.split("\n")[reading.inline_unread_from - 1]
    assert "`" in opener or "$$" in opener
    assert f"below line {reading.inline_unread_from}," in _refused(tmp_path, text)


def test_the_verifier_cases_were_refused_already_when_the_line_touched_the_delimiter() -> None:
    """Not every form of the two findings granted under D094: a line straight under `$$` or
    under the open span continued the text above it. The finding is the form with blank lines."""
    for text in (f"{E900}\n$$\n{G}\n$$\n", f"{E900}\nThe line is `not\n{G}\n"):
        assert _grants_under_d094(text) == set()
        assert frozen.read_decisions(text).grants == ()


VALID: list[tuple[str, str]] = [
    ("after a closed span", f"{E900}- The line `x` is quoted.\n- {G}\n"),
    ("after a span of two backticks", f"{E900}- Use `` a ` b `` here.\n\n{G}\n"),
    ("after the delimiter in a code span", f"{E900}- A `$$` block hid one.\n- {G}\n"),
    ("after the delimiter in a longer span", f"{E900}- A ``$$ ` $$`` block.\n- {G}\n"),
    ("after one dollar sign", f"{E900}- A service of R$ 1.000,00 in 2025.\n- {G}\n"),
    ("after inline math", f"{E900}- `200027` $\\to$ `200030`.\n- {G}\n"),
    ("after a make variable in a span", f"{E900}- restore `$(MAKE) leak-probe`.\n- {G}\n"),
    ("after a fence that holds both", f"{E900}\n```\n$$\ntext `open\n```\n\n- {G}\n"),
    ("after a math fence", f"{E900}\n```math\nx\n```\n\n- {G}\n"),
    ("delimiter below the line", f"{E900}- {G}\n\n$$\nx\n$$\n"),
    ("open span below the line", f"{E900}- {G}\n- text `open\n"),
    ("open span in a later entry", f"{E900}- {G}\n\n{E901}- text `open\n"),
]


@pytest.mark.parametrize(("name", "text"), VALID, ids=[v[0] for v in VALID])
def test_closed_spans_single_dollars_and_text_below_the_line_bar_nothing(
    tmp_path: Path, name: str, text: str
) -> None:
    before, now = D094._same_but_grants(text)
    assert before == now == {GRANT}
    path = tmp_path / "DECISIONS.md"
    path.write_text(text, encoding="utf-8")
    access = frozen.authorize("leak_probe", "D900", path)
    assert (access.decision, access.purpose) == GRANT


# ---------------------------------------------------------------------------
# 2. A withdrawal is read as D076 read it, in the new contexts too
# ---------------------------------------------------------------------------

WITHDRAWALS: list[tuple[str, str, bool]] = [
    # (name, text after a granting entry D900, withdraws)
    ("after an open span and a blank line", f"- text `open\n\n- {R}\n", True),
    ("straight under an open span", f"The operator wrote `this\n{R}\n", True),
    ("inside a math block", f"\n$$\n\n{R}\n\n$$\n", True),
    ("straight under the delimiter", f"\n$$\n{R}\n$$\n", True),
    ("after math on one line", f"- $$x$$\n- {R}\n", True),
    ("quoted in a sentence after an open span", f"- `open\n\n- A line `{R}` would.\n", False),
    ("fenced, inside a math block", f"\n$$\n\n```\n{R}\n```\n\n$$\n", False),
]


@pytest.mark.parametrize(
    ("name", "tail", "withdraws"), WITHDRAWALS, ids=[w[0] for w in WITHDRAWALS]
)
def test_no_context_added_by_d103_stops_a_withdrawal(name: str, tail: str, withdraws: bool) -> None:
    text = f"{E900}- {G}\n\n{E901}{tail}"
    before, now = D094._same_but_grants(text)
    assert before == now == {GRANT}  # the grant stands above the open span or the delimiter
    reading = frozen.read_decisions(text)
    assert (GRANT in reading.revocations) is withdraws
    assert (GRANT not in reading.standing) is withdraws
    with d094_reading():
        assert frozen.read_decisions(text).revocations == reading.revocations


# ---------------------------------------------------------------------------
# 3. The committed file: nothing granted, nothing lost, nothing barred
# ---------------------------------------------------------------------------


def test_the_committed_file_reads_the_same_with_and_without_d103() -> None:
    now = frozen.read_decisions(DECISIONS)
    with d094_reading():
        before = frozen.read_decisions(DECISIONS)
    assert now == before
    assert now.grants == () and now.inline_unread_from is None
    assert not any(line.inline_unread for line in frozen._page(DECISIONS))


def test_no_committed_line_leaves_a_span_open_or_shows_the_delimiter() -> None:
    """Held by the oracle of this file as well as by the reader, so a later entry that would
    bar every grant below it fails here by name."""
    lines = DECISIONS.split("\n")
    assert [n for n, line in enumerate(lines, 1) if _line_leaves_a_span_open(line)] == []
    assert [n for n, line in enumerate(lines, 1) if _delimiter_outside_spans(line)] == []
    # Single dollar signs are in the file (amounts in reais, one inline formula) and bar nothing.
    assert any("$" in line for line in lines)


def test_a_grant_appended_to_the_committed_file_grants_and_one_open_span_above_bars_it() -> None:
    entry = E900 + f"- **Access:** `{G}`\n"
    text = DECISIONS.rstrip("\n") + "\n\n" + entry
    assert frozen.standing_authorizations(text) == [GRANT]
    for opened in ("- A note with `one backtick.\n", "$$\n"):
        barred = DECISIONS.rstrip("\n") + "\n" + opened + "\n" + entry
        assert _grants_under_d094(barred) == {GRANT}
        assert frozen.standing_authorizations(barred) == []
        # A withdrawal below the same text is still read.
        withdrawn = text + "\n" + opened + "\n" + E901 + f"- {R}\n"
        assert frozen.revocations(withdrawn) == {GRANT: "D901"}


# ---------------------------------------------------------------------------
# 4. Oracles written apart from the reader
# ---------------------------------------------------------------------------

_RUNS = re.compile(r"`+")


def _runs_left_open(line: str) -> bool:
    runs = [len(m.group()) for m in _RUNS.finditer(line)]
    while runs:
        first = runs.pop(0)
        if first not in runs:
            return True
        del runs[: runs.index(first) + 1]
    return False


def _line_leaves_a_span_open(line: str) -> bool:
    """Three readings of one line: a backslash before a backtick is text; it escapes the
    backtick inside a code span and outside; it escapes it outside only, as in CommonMark. In
    any of them, a run that finds no later run of its length is open."""
    if _runs_left_open(line) or _runs_left_open(re.sub(r"\\[\\`]", "\x00\x00", line)):
        return True
    rest = line
    while True:
        # Text up to the first backtick that no backslash escapes, then the run it starts.
        opener = re.match(r"(?:\\[\\`]|\\(?![\\`])|[^`\\])*(`+)", rest)
        if opener is None:
            return False
        run = opener.group(1)
        closer = re.search(rf"(?<!`){run}(?!`)", rest[opener.end() :])
        if closer is None:
            return True
        rest = rest[opener.end() + closer.end() :]


def _delimiter_outside_spans(line: str) -> bool:
    """`$$` survives when the code spans that close on the line are cut out of it."""
    cut = re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", "\x00", line)
    return "$$" in cut


def _fenced_lines(text: str) -> set[int]:
    """0-based numbers of the lines CommonMark, as `markdown-it-py` reads it, puts in a fenced
    block at the top level of the page."""
    from markdown_it import MarkdownIt

    out: set[int] = set()
    for token in MarkdownIt("commonmark").parse(text):
        if token.type == "fence" and token.level == 0 and token.map:
            out.update(range(token.map[0], token.map[1]))
    return out


def _shown_alone_with_spans_and_math_that_cross_blank_lines(text: str) -> set[int]:
    """0-based numbers of the lines a page could show as lines of their own if a code span, or
    a math block opened by `$$`, ran on past blank lines to its closer or to the end of the
    file. Fenced blocks are taken out first. The page modelled is not one renderer: a line is
    kept only if no backtick run above it is open in the loosest pairing and no `$$` above it
    stands outside a code span."""
    fenced = _fenced_lines(text)
    shown: set[int] = set()
    barred = False
    for number, line in enumerate(text.split("\n")):
        if number in fenced:
            continue
        if not barred:
            shown.add(number)
        barred = barred or _line_leaves_a_span_open(line) or _delimiter_outside_spans(line)
    return shown


def _span_and_math_state_by_one_pass(text: str) -> set[int]:
    """A second oracle, one pass over the characters of the file instead of line by line:
    0-based numbers of the lines that start outside every code span and every `$$` block when
    both cross blank lines and a `$$` pairs with the next `$$`. Weaker than the oracle above
    (a block that closed lets later lines through), so every line the reader grants on must be
    in both."""
    fenced = _fenced_lines(text)
    out: set[int] = set()
    span: int | None = None
    math = False
    for number, line in enumerate(text.split("\n")):
        if number in fenced:
            continue
        if span is None and not math:
            out.add(number)
        i = 0
        while i < len(line):
            if line[i] == "`":
                end = i
                while end < len(line) and line[end] == "`":
                    end += 1
                if span is None:
                    span = end - i
                elif span == end - i:
                    span = None
                i = end
            elif span is None and line.startswith("$$", i):
                math = not math
                i += 2
            else:
                i += 1
    return out


def _granting_lines(text: str) -> list[int]:
    """0-based numbers of the lines the reader counts as grants."""
    reading = frozen.read_decisions(text)
    refused = {lineno - 1 for _, lineno, _ in reading.ignored}
    return [
        number
        for number, line in enumerate(text.split("\n"))
        if frozen.MARKER in line
        and number not in refused
        and reading.grants
        and frozen._OWN_LINE.fullmatch(line)
    ]


def test_the_oracles_tell_the_named_cases_apart() -> None:
    pytest.importorskip("markdown_it")
    for name, text, _ in HOSTILE:
        if "HTML block" in name:
            continue  # the oracles do not model raw HTML, where a backtick shields nothing
        marker = next(n for n, line in enumerate(text.split("\n")) if frozen.MARKER in line)
        assert marker not in _shown_alone_with_spans_and_math_that_cross_blank_lines(text), name
    for name, text in VALID:
        marker = next(n for n, line in enumerate(text.split("\n")) if frozen.MARKER in line)
        assert marker in _shown_alone_with_spans_and_math_that_cross_blank_lines(text), name
        assert marker in _span_and_math_state_by_one_pass(text), name
    # The weaker oracle sees the verifier's two cases and lets a closed block through.
    for name in ("open span, blank line, bare line", "math block, line between blank lines"):
        text = next(t for n, t, _ in HOSTILE if n == name)
        marker = next(n for n, line in enumerate(text.split("\n")) if frozen.MARKER in line)
        assert marker not in _span_and_math_state_by_one_pass(text), name
    closed = next(t for n, t, _ in HOSTILE if n == "math block closed above the line")
    assert 8 in _span_and_math_state_by_one_pass(closed)
    assert 8 not in _shown_alone_with_spans_and_math_that_cross_blank_lines(closed)


# ---------------------------------------------------------------------------
# 5. Generated files: the reader against the renderer and against the oracles
# ---------------------------------------------------------------------------

INLINE_FRAGMENTS = [
    "text `open",
    "- text `open",
    "closed` text",
    "- a `b` c",
    "`` a ` b ``",
    "`` a ` b",
    "a \\` b",
    "a \\` b ` c",
    "`a\\` b",
    "see ``` here",
    "$$",
    "$$",
    "$$ x",
    "x $$",
    "- $$",
    "> $$",
    "  $$",
    "$$x$$",
    "- `$$` in a span",
    "``$$ ` $$``",
    "$`x`$",
    "- R$ 0.05",
    "$x$",
    "$",
    "\\$$",
    "```math",
]


GRANT_FORMS = [G, f"- {G}", f"- **Access:** `{G}`", f"`{G}`", f"* {G}"]


def _generated(n: int, seed: int) -> list[str]:
    """Half the files are lines drawn at random, as in the D094 test. The other half put a
    form that grants between blank lines, under lines drawn at random and above others, so
    that what stands above a line that could grant is what varies."""
    rng = random.Random(seed)
    pool = D094.FRAGMENTS + INLINE_FRAGMENTS + INLINE_FRAGMENTS
    out = []
    for _ in range(n):
        if rng.random() < 0.5:
            lines = [rng.choice(pool) for _ in range(rng.randint(2, 16))]
        else:
            above = [rng.choice(pool) for _ in range(rng.randint(0, 5))]
            below = [rng.choice(pool) for _ in range(rng.randint(0, 3))]
            lines = [*above, "", rng.choice(GRANT_FORMS), "", *below]
        out.append(E900.splitlines()[0] + "\n" + "\n".join(lines) + "\n")
    return out


def test_on_generated_files_a_grant_is_shown_alone_by_the_renderer_and_by_both_oracles() -> None:
    pytest.importorskip("markdown_it")
    granted = lost_to_d103 = lost_and_shown_by_commonmark = 0
    for text in _generated(20000, seed=103):
        before, now = D094._same_but_grants(text)  # only grants differ from D076's reading
        under_d094 = _grants_under_d094(text)
        assert now <= under_d094 <= before  # D107 only refuses, and only grants
        granted += bool(now)
        if under_d094 - now:
            lost_to_d103 += 1
            # CommonMark ends a span at the paragraph and knows no math, so it shows most of
            # these alone. They are refused for the pages that do not; counted, not asserted.
            lost_and_shown_by_commonmark += D094._own_block_on_the_page(text)
        if now:
            assert D094._own_block_on_the_page(text), text
            strict = _shown_alone_with_spans_and_math_that_cross_blank_lines(text)
            loose = _span_and_math_state_by_one_pass(text)
            lines = _granting_lines(text)
            assert lines, text
            for number in lines:
                assert number in strict, text
                assert number in loose, text
    # Both outcomes are reached often enough for the assertions above to mean something.
    assert granted > 100 and lost_to_d103 > 300
    assert 0 < lost_and_shown_by_commonmark <= lost_to_d103


def test_the_files_of_the_d094_generator_lose_no_grant_to_d103() -> None:
    """Measured, not assumed: the D094 fragments hold one line that leaves a span open, and on
    its generated files no grant of D094 stood below such a line, so that test's counts are
    the ones it had."""
    kept = 0
    for text in D094._generated(4000, seed=88):
        now = set(frozen.read_decisions(text).grants)
        assert now == _grants_under_d094(text)
        kept += bool(now)
    assert kept > 40


def test_the_line_predicates_agree_with_the_oracle_line_by_line() -> None:
    """The reader's two predicates and this file's two, written differently, on every fragment
    and on random lines over the characters that matter."""
    rng = random.Random(103)
    lines = list(dict.fromkeys(D094.FRAGMENTS + INLINE_FRAGMENTS))
    lines += [
        "".join(rng.choice("`\\$ ax") for _ in range(rng.randint(0, 9))) for _ in range(20000)
    ]
    open_spans = shown = 0
    for line in lines:
        assert frozen._backticks_left_open(line) is _line_leaves_a_span_open(line), line
        got = frozen._math_delimiter_shown(line, literal=False)
        assert got is _delimiter_outside_spans(line), line
        assert frozen._math_delimiter_shown(line, literal=True) is ("$$" in line), line
        open_spans += frozen._backticks_left_open(line)
        shown += got
    assert open_spans > 1000 and shown > 1000
