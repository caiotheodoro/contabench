"""The authorization line is read on the page, not only on its line (DECISIONS.md D094).

The wave-3 verifier found that a grant inside an HTML comment and a grant on an indented line
issued an access. Both are reproduced here against the reading of D076, kept below as it was,
together with the other contexts in which a line of its own in the file is not a line of its
own on the page. No entry is written to the real `DECISIONS.md`, no item of `test_frozen` is
built, and no model is called.
"""

from __future__ import annotations

import random
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from contabench import frozen

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
HEAD = "## 2026-12-09 — {ident}: An Entry Written for a Test\n\n- **Decision:** none.\n"
E900, E901 = HEAD.format(ident="D900"), HEAD.format(ident="D901")
G = f"{frozen.MARKER}: D900 leak_probe"
R = f"{frozen.REVOKE_MARKER}: D900 leak_probe"
GRANT = ("D900", "leak_probe")


# ---------------------------------------------------------------------------
# The reading of D076, as `src/contabench/frozen.py` held it at d929806
# ---------------------------------------------------------------------------

_D076_OWN_LINE = re.compile(
    r"[ \t]*(?:[-*][ \t]+)?(?:\*\*[^*\n]{1,60}\*\*[ \t]+)?(?P<tick>`?)"
    rf"(?P<marker>{frozen.MARKER}|{frozen.REVOKE_MARKER}): (?P<id>\S+) (?P<purpose>\S+)(?P=tick)"
    r"[ \t]*"
)
_D076_HEADING = re.compile(r"^## \d{4}-\d{2}-\d{2} — (D\d{3}):", re.MULTILINE)


def d076_reading(text: str) -> dict[str, object]:
    marks = list(_D076_HEADING.finditer(text))
    spans = [
        (m.group(1), m.start(), marks[i + 1].start() if i + 1 < len(marks) else len(text))
        for i, m in enumerate(marks)
    ]
    ids = [ident for ident, _, _ in spans]
    duplicates = tuple(sorted({i for i in ids if ids.count(i) > 1}))
    grants: list[tuple[str, str]] = []
    revocations: dict[tuple[str, str], str] = {}
    stray: list[str] = []
    entries: dict[str, str] = {}
    for ident, start, end in spans:
        entries.setdefault(ident, text[start:end])
    for ident, start, end in [("", 0, spans[0][1] if spans else len(text)), *spans]:
        fenced = False
        for offset, line in enumerate(text[start:end].splitlines()):
            if re.match(r"[ \t]*(```|~~~)", line):
                fenced = not fenced
                continue
            if ident and offset and not fenced and line.startswith("## ") and ident not in stray:
                stray.append(ident)
            if frozen.MARKER not in line and frozen.REVOKE_MARKER not in line:
                continue
            match = _D076_OWN_LINE.fullmatch(line)
            if fenced or line.lstrip().startswith(">") or match is None:
                continue
            if not re.fullmatch(r"D\d{3}", match["id"]) or match["purpose"] not in frozen.PURPOSES:
                continue
            if match["marker"] == frozen.REVOKE_MARKER:
                revocations.setdefault((match["id"], match["purpose"]), ident)
            elif match["id"] == ident and ident not in duplicates:
                if (ident, match["purpose"]) not in grants:
                    grants.append((ident, match["purpose"]))
    return {
        "entries": entries,
        "duplicate_ids": duplicates,
        "grants": tuple(grants),
        "revocations": revocations,
        "stray_headings": tuple(stray),
    }


def _same_but_grants(text: str) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    """Assert that only grants differ from D076's reading; return (D076's grants, today's)."""
    before, now = d076_reading(text), frozen.read_decisions(text)
    assert now.entries == before["entries"]
    assert now.duplicate_ids == before["duplicate_ids"]
    assert now.revocations == before["revocations"]
    assert now.stray_headings == before["stray_headings"]
    assert set(now.grants) <= set(before["grants"])  # type: ignore[arg-type]
    return set(before["grants"]), set(now.grants)  # type: ignore[arg-type]


def _refused(tmp_path: Path, text: str) -> str:
    path = tmp_path / "DECISIONS.md"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(frozen.FrozenSplitAccessError) as caught:
        frozen.authorize("leak_probe", "D900", path)
    return str(caught.value)


# ---------------------------------------------------------------------------
# 1. The two findings of the wave-3 verifier
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "body", "why"),
    [
        ("comment over several lines", f"\n<!--\n{G}\n-->\n", "HTML comment opened on line 5"),
        ("comment, bullet inside", f"\n<!--\n- {G}\n-->\n", "HTML comment"),
        ("comment opened in a sentence", f"- Not granted <!--\n- {G}\n- -->\n", "HTML comment"),
        ("comment never closed", f"\n<!-- struck\n\n{G}\n", "HTML comment"),
        ("four spaces", f"\n    {G}\n", "indented"),
        ("one space", f"\n {G}\n", "indented"),
        ("a tab", f"\n\t{G}\n", "indented"),
        ("nested bullet", f"  - {G}\n", "indented"),
        ("bullet after one space", f" - {G}\n", "indented"),
    ],
)
def test_verifier_finding_a_comment_or_an_indented_line_no_longer_grants(
    tmp_path: Path, name: str, body: str, why: str
) -> None:
    text = E900 + body
    assert GRANT in d076_reading(text)["grants"], f"{name}: D076 did not grant, nothing shown"
    assert _same_but_grants(text)[1] == set()
    assert why in _refused(tmp_path, text)


# ---------------------------------------------------------------------------
# 2. Other places where a line of its own in the file is not one on the page
# ---------------------------------------------------------------------------

FAKE_ENTRY_IN_A_FENCE = (
    HEAD.format(ident="D899")
    + "\nAn entry would look like this:\n\n```\n"
    + E900
    + f"\n{G}\n\n```\n"
)

HOSTILE: list[tuple[str, str, str]] = [
    # (name, whole file, part of the reason given)
    (
        "sentence continued on the next line",
        f"{E900}\nThis entry does not carry the line\n{G}\nand grants nothing.\n",
        "continues the text above it",
    ),
    ("bare line that continues a list item", f"{E900}{G}\n", "continues the text above it"),
    ("line continued below", f"{E900}- {G}\nis what this entry does not grant.\n", "line below"),
    ("line made a heading by the line below", f"{E900}\n{G}\n===\n", "line below"),
    ("continues a block quote", f"{E900}\n> The operator did not write\n{G}\n", "continues"),
    ("label that denies", f"{E900}- **Struck, not granted:** {G}\n", "bold label other than"),
    ("label that is not the label", f"{E900}- **Decision:** {G}\n", "bold label other than"),
    ("code inside a list item", f"{E900}-     {G}\n", "more than one space"),
    ("entry that exists only in a fence", FAKE_ENTRY_IN_A_FENCE, "inside a fenced block"),
    ("tildes inside a backtick fence", f"{E900}\n```\n~~~\n\n{G}\n\n```\n", "fenced block"),
    ("shorter fence inside a longer", f"{E900}\n````\n```\n\n{G}\n\n````\n", "fenced block"),
    ("closing fence with words", f"{E900}\n```\n``` not a close\n\n{G}\n\n```\n", "fenced"),
    ("fence opened in an earlier entry", f"{E901}\n```\n\n{E900}- {G}\n", "fenced block"),
    (
        "fences this reader does not follow",
        f"{E900}- a\n  ```\nb\n\n```\n\n{G}\n\n```\n- c\n  ```\n",
        "may open a fenced block",
    ),
    ("collapsed element", f"{E900}\n<details>\n\n- {G}\n\n</details>\n", "<details>"),
    ("hidden element", f"{E900}\n<div hidden>\n\n{G}\n\n</div>\n", "<div>"),
    ("script", f"{E900}\n<script>\n\n{G}\n\n</script>\n", "<script>"),
    ("element opened in an earlier entry", f"{E901}\n<details>\n\n{E900}- {G}\n", "<details>"),
    (
        "element shielded by backticks inside an HTML block",
        f"{E900}\n<div></div>\n`<details>`\n\n- {G}\n\n</details>\n",
        "<details>",
    ),
    ("closing tag in a code span", f"{E900}\n<details>\n\n`</details>`\n\n{G}\n", "<details>"),
    ("closing tag in a code block", f"{E900}\n<details>\n\n    </details>\n\n{G}\n", "<details>"),
    ("closing tag in a comment", f"{E900}\n<details>\n\n<!-- </details> -->\n\n{G}\n", "<details>"),
    (
        "closing tag in a paragraph that starts with a link",
        f"{E900}\n<details>\n\n<https://example.org> `</details>`\n\n- {G}\n",
        "<details>",
    ),
    (
        "closing tag inside a script",
        f"{E900}\n<details>\n\n<script>\n\n</details>\n\n</script>\n\n- {G}\n",
        "<details>",
    ),
    ("struck through from the item above", f"{E900}- <s>\n- {G}\n", "<s>"),
    ("closing tag with a space", f"{E900}\n<script>\n</script >\n\n{G}\n", "<script>"),
    ("processing instruction", f"{E900}\n<?php\n\n{G}\n\n?>\n", "processing instruction"),
    ("CDATA", f"{E900}\n<![CDATA[\n\n{G}\n\n]]>\n", "CDATA"),
    ("comment inside an element", f"{E900}\n<pre>\n<!--\n</pre>\n-->\n\n{G}\n", "<pre>"),
    ("U+2028 before the line", f"{E900}- This entry does not grant\u2028{G}\n", "separator"),
    ("form feed before the line", f"{E900}- This entry does not grant\x0c{G}\n", "separator"),
    ("heading inside an HTML block", f"<div></div>\n{E900}- {G}\n", "heading of its entry"),
    ("heading inside a comment", f"<!--\n{E900}-->\n\n- {G}\n", "heading of its entry"),
    ("heading that continues a sentence", f"Not an entry:\n{E900}- {G}\n", "heading of its entry"),
    (
        "id in digits that are not ASCII",
        E900.replace("D900", "D９００") + f"- {frozen.MARKER}: D９００ leak_probe\n",
        "",
    ),
]


@pytest.mark.parametrize(("name", "text", "why"), HOSTILE, ids=[h[0] for h in HOSTILE])
def test_a_line_that_is_not_its_own_on_the_page_grants_nothing(
    tmp_path: Path, name: str, text: str, why: str
) -> None:
    before, now = _same_but_grants(text)
    assert before, f"{name}: D076 did not grant either, so the case shows nothing"
    assert now == set()
    assert frozen.standing_authorizations(text) == []
    if why:
        assert why in _refused(tmp_path, text)
        reasons = [reason for _, _, reason in frozen.read_decisions(text).ignored]
        assert any(why in reason for reason in reasons)
    else:
        path = tmp_path / "DECISIONS.md"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(frozen.FrozenSplitAccessError):
            frozen.authorize("leak_probe", "D９００", path)


VALID: list[tuple[str, str]] = [
    ("list item", f"{E900}- {G}\n"),
    ("list item, label, backticks", f"{E900}- **Access:** `{G}`\n"),
    ("list item with an asterisk", f"{E900}* {G}\n"),
    ("label without backticks", f"{E900}- **Access:** {G}\n"),
    ("list item followed by a list item", f"{E900}- {G}\n- **Reversal clause:** none.\n"),
    ("list item followed by the next entry", f"{E900}- {G}\n{E901}"),
    ("bare line between blank lines", f"{E900}\n{G}\n\nMore text.\n"),
    ("bare line in backticks, trailing spaces", f"{E900}\n`{G}`   \n"),
    ("bare line under the heading", f"## 2026-12-09 — D900: x\n{G}\n"),
    ("after a nested list", f"{E900}- **Why:**\n  - one\n  - two\n- {G}\n"),
    ("after a fence that closed", f"{E900}\n```\n{G}\n```\n\n- {G}\n"),
    ("after a longer fence", f"{E900}\n~~~~text\n```\n~~~\n~~~~~\n\n{G}\n"),
    ("after a comment that closed", f"{E900}\n<!-- a note -->\n\n- {G}\n"),
    ("after an element that closed", f"{E900}\n<details>\n\nold\n\n</details>\n\n- {G}\n"),
    ("after tags in code spans", f"{E900}- The line `{frozen.MARKER}: <id> <purpose>`.\n- {G}\n"),
    ("after a comment opener in a code span", f"{E900}- A `<!--` hid one.\n- {G}\n"),
    ("after an element closed on its line", f"{E900}- H<sub>2</sub>O and <b>`x`</b>.\n- {G}\n"),
    ("after a void element", f"{E900}- one<br>two\n- {G}\n"),
    ("after an autolink", f"{E900}- See <https://example.org/a>.\n- {G}\n"),
    ("in a later entry than a fence", f"{E901}\n```\ncode\n```\n\n{E900}- {G}\n"),
    ("CRLF", f"{E900}- {G}\n".replace("\n", "\r\n")),
]


@pytest.mark.parametrize(("name", "text"), VALID, ids=[v[0] for v in VALID])
def test_a_line_of_its_own_on_the_page_still_grants(tmp_path: Path, name: str, text: str) -> None:
    before, now = _same_but_grants(text)
    assert before == now == {GRANT}
    path = tmp_path / "DECISIONS.md"
    path.write_bytes(text.encode("utf-8"))
    access = frozen.authorize("leak_probe", "D900", path)
    assert (access.decision, access.purpose) == GRANT


# ---------------------------------------------------------------------------
# 3. A withdrawal is read as D076 read it, wherever it stands
# ---------------------------------------------------------------------------

WITHDRAWALS: list[tuple[str, str, bool]] = [
    # (name, text after a granting entry D900, withdraws)
    ("list item", f"- {R}\n", True),
    ("inside an HTML comment", f"\n<!--\n{R}\n-->\n", True),
    ("indented", f"\n    {R}\n", True),
    ("continues a sentence", f"The operator wrote\n{R}\n", True),
    ("any bold label", f"- **Withdrawn:** {R}\n", True),
    ("inside a collapsed element", f"\n<details>\n\n{R}\n\n</details>\n", True),
    ("after U+2028", f"- text\u2028{R}\n", True),
    ("block quote", f"> {R}\n", False),
    ("fenced block", f"```\n{R}\n```\n", False),
    ("sentence", f"- A line `{R}` would withdraw it.\n", False),
]


@pytest.mark.parametrize(
    ("name", "tail", "withdraws"), WITHDRAWALS, ids=[w[0] for w in WITHDRAWALS]
)
def test_no_context_added_here_stops_a_withdrawal(name: str, tail: str, withdraws: bool) -> None:
    text = f"{E900}- {G}\n\n{E901}{tail}"
    before, now = _same_but_grants(text)
    assert before == now == {GRANT}
    assert (GRANT in frozen.read_decisions(text).revocations) is withdraws
    assert (GRANT not in frozen.standing_authorizations(text)) is withdraws


# ---------------------------------------------------------------------------
# 4. The committed file: nothing granted, nothing lost, every entry could still carry a grant
# ---------------------------------------------------------------------------


def test_committed_decisions_read_as_under_d076_and_grant_nothing() -> None:
    before, now = _same_but_grants(DECISIONS)
    assert before == now == set()
    reading = frozen.read_decisions(DECISIONS)
    assert reading.revocations == {} and reading.fence_unread_from is None
    assert reading.grants == () and reading.standing == ()
    for purpose in frozen.PURPOSES:
        with pytest.raises(frozen.FrozenSplitAccessError):
            frozen.authorize(purpose, list(reading.entries)[-1])


def test_every_committed_entry_is_one_a_grant_could_be_written_in() -> None:
    """The stricter reading bars no committed entry by where it stands in the file: each
    heading is a heading on the page, and nothing above it is left open."""
    page = frozen._page(DECISIONS)
    headings = [line for line in page if frozen._HEADING.match(line.body)]
    assert len(headings) == len(frozen.read_decisions(DECISIONS).entries)
    assert all(line.heading for line in headings)
    assert not any(line.fenced or line.hidden or line.fence_unread_from for line in page)
    spans = frozen._entry_spans(DECISIONS)
    for ident, start, end in spans:
        line = f"- {frozen.MARKER}: {ident} leak_probe\n"
        body = DECISIONS[start:end].rstrip("\n") + "\n"
        text = DECISIONS[:start] + body + line + "\n" + DECISIONS[end:]
        assert frozen.standing_authorizations(text) == [(ident, "leak_probe")], ident
        assert d076_reading(text)["grants"] == ((ident, "leak_probe"),)


def test_an_entry_appended_to_the_committed_file_grants_and_can_be_withdrawn() -> None:
    text = DECISIONS.rstrip("\n") + "\n\n" + E900 + f"- **Access:** `{G}`\n"
    assert frozen.standing_authorizations(text) == [GRANT]
    assert frozen.standing_authorizations(text + f"\n{E901}- {R}\n") == []


# ---------------------------------------------------------------------------
# 5. Generated files: only grants are lost, and a grant is a paragraph or item of its own
# ---------------------------------------------------------------------------

FRAGMENTS = [
    "",
    "",
    "",
    G,
    G,
    f"- {G}",
    f"- {G}",
    f"- **Access:** `{G}`",
    f"`{G}`",
    f"* {G}",
    f" {G}",
    f"    {G}",
    f"\t- {G}",
    f"> {G}",
    f"- **Struck:** {G}",
    f"-   {G}",
    f"{G} and more",
    f"x\u2028{G}",
    R,
    f"- {R}",
    f"  {R}",
    "```",
    "```",
    "~~~",
    "````",
    "```text",
    "``` x",
    "```a`b",
    "  ```",
    "    ```",
    "- ```",
    "> ```",
    "1. ~~~",
    "<!--",
    "-->",
    "<!-- x -->",
    "text <!--",
    "<!-->",
    "<div>",
    "</div>",
    "<div></div>",
    "- <div>",
    "<details>",
    "</details>",
    "`<details>`",
    "`</details>`",
    "<pre>",
    "</pre>",
    "</pre >",
    "<script>",
    "</script>",
    "<style>",
    "</style>",
    "<textarea>",
    "</textarea>",
    "<?",
    "?>",
    "<![CDATA[",
    "]]>",
    "<!X",
    ">",
    "<br>",
    "<span hidden>",
    "</span>",
    "text <b>",
    "text",
    "text `",
    "- item",
    "  - nested",
    "  more of the item",
    "* item",
    "1. item",
    "> quote",
    "===",
    "---",
    "| a |",
    "## Notes",
    E900.splitlines()[0],
    E901.splitlines()[0],
]
BLOCK_TEXTS = {G, f"Access: {G}"}
PLAIN_ANCESTORS = {"ul", "li", "p"}
PLAIN_INSIDE = {"p", "code", "strong"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "wbr"}


class _Blocks(HTMLParser):
    """Text of every `<p>` and `<li>` of a rendered page, with the elements around it."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.open: list[tuple[int, list[str], set[str]]] = []
        self.blocks: list[tuple[str, tuple[str, ...], set[str]]] = []

    def handle_starttag(self, tag: str, attrs: object) -> None:
        if tag in VOID:
            return
        for _, _, inside in self.open:
            inside.add(tag)
        self.stack.append(tag)
        if tag in ("p", "li"):
            self.open.append((len(self.stack), [], set()))

    def handle_endtag(self, tag: str) -> None:
        if tag not in self.stack:
            return
        while self.stack:
            depth = len(self.stack)
            top = self.stack.pop()
            if self.open and self.open[-1][0] == depth:
                _, parts, inside = self.open.pop()
                self.blocks.append(("".join(parts).strip(), tuple(self.stack), inside))
            if top == tag:
                return

    def handle_data(self, data: str) -> None:
        for _, parts, _ in self.open:
            parts.append(data)


def _own_block_on_the_page(text: str) -> bool:
    """A CommonMark renderer shows the line as the whole text of a paragraph or list item that
    stands in nothing but lists and holds nothing but the label and a code span."""
    from markdown_it import MarkdownIt

    parser = _Blocks()
    parser.feed(MarkdownIt("commonmark").render(text))
    parser.close()
    return any(
        block in BLOCK_TEXTS and set(around) <= PLAIN_ANCESTORS and inside <= PLAIN_INSIDE
        for block, around, inside in parser.blocks
    )


def _generated(n: int, seed: int) -> list[str]:
    rng = random.Random(seed)
    return [
        E900.splitlines()[0]
        + "\n"
        + "\n".join(rng.choice(FRAGMENTS) for _ in range(rng.randint(2, 16)))
        + "\n"
        for _ in range(n)
    ]


def test_on_generated_files_only_grants_are_lost_and_a_grant_is_a_block_of_its_own() -> None:
    pytest.importorskip("markdown_it")
    granted = lost = wrongly = 0
    for text in _generated(20000, seed=88):
        before, now = _same_but_grants(text)
        granted += bool(now)
        lost += bool(before - now)
        if before - now and _own_block_on_the_page(text):
            wrongly += 1  # refused although the renderer shows it alone: allowed, counted
        if now:
            assert _own_block_on_the_page(text), text
    # The generator reaches both outcomes often enough for the assertions above to mean something.
    assert granted > 200 and lost > 1000
    assert wrongly < lost


def test_the_renderer_check_itself_tells_the_cases_apart() -> None:
    pytest.importorskip("markdown_it")
    for _, text in VALID:
        assert _own_block_on_the_page(text.replace("\r\n", "\n"))
    # What the check does not see: whether the entry's heading is one (it looks at the line,
    # not at its entry) and a browser carrying an open <s> into the next list item.
    for name, text, _ in HOSTILE:
        if "ASCII" in name or name.startswith("heading "):
            continue
        beyond = name == "struck through from the item above"
        assert _own_block_on_the_page(text) is beyond, name
