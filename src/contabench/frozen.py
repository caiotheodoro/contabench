"""Access to the confirmatory split `test_frozen` (DECISIONS.md D058).

Building an item of `test_frozen` is an access to the confirmatory split, whether or not the
item is written, hashed, shown to a model or scored. `generate_full_split` refuses the split
unless it is handed a `FrozenAccess`, and the only way to obtain one is `authorize`, which
needs a `DECISIONS.md` entry that carries an authorization line for that purpose:

    AUTHORIZES-TEST-FROZEN-ACCESS: <entry id> <purpose>

The line is written by the operator in a dated entry. Nothing in this package writes it, and an
entry that only describes the line (with a placeholder for the id) authorizes nothing.

Since DECISIONS.md D076 the line is read strictly. It grants only when it is a line of its own:
optionally a list bullet and one bold label, then the marker text, optionally in backticks, and
nothing else. A sentence that quotes the marker, a block quote and a fenced block grant nothing.
An id that heads two entries grants nothing. A grant is withdrawn by a line of the same shape,

    REVOKES-TEST-FROZEN-ACCESS: <entry id> <purpose>

anywhere in the file; a withdrawn grant is not restored, a new access needs a new entry.

Since DECISIONS.md D094 a grant is also read in its context, because a line of its own in the
file is not always a line of its own on the page. `_grant_problem` lists what refuses one: an
indented line, a label other than `**Access:**`, an HTML comment or an open HTML element, a
fenced block the D076 reading lost track of, a line that continues the paragraph above it or is
continued by the line below, an entry heading that is not a heading on the page. Nothing granted
by this reading was refused by D076's, and a withdrawal is read exactly as D076 read it: every
context added here refuses a grant and none stops a withdrawal.

Since DECISIONS.md D095 two more things hold. Every family generator of `generators/suite.py`
refuses the split by itself (`require_build`), so calling one directly is no longer a way round
`generate_full_split`. And an access is coupled to what it was issued for: it builds only when
it was issued from the `DECISIONS.md` of this tree, and an access for `leak_probe` builds only
inside the probe that records it (`probe_session`, opened by
`audit.leak_protocol.run_authorized_probe` after its preflight passed). The lane of D095 also
read a marker line in an HTML comment or indented as code as granting and withdrawing nothing;
that rule was not merged, because D094's reading above refuses those grants and more, and keeps
the withdrawal (DECISIONS.md D102).

Since DECISIONS.md D103 two more contexts refuse a grant, and again none stops a withdrawal.
A line that leaves an inline code span open (a run of backticks with no closing run of the same
length on that line, with a backslash before a backtick read every way) and a line that holds
two dollar signs in a row outside a code span each refuse every grant below them in the file:
a page that lets a code span or a display-math block run past a blank line does not show a
later line as a line of its own, and this reader cannot tell where such a page ends either.

This is a guard against an access nobody decided on. It is not secrecy: the seed is printed in
`CONTRACTS.md` section 5, and a caller who patches this module builds what it likes. Whether
the split keeps a published seed is a separate, open decision (`docs/FREEZE.md`,
`seed-decision`).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

FROZEN_SPLIT = "test_frozen"
# `leak_probe`: Guard G-b counts against dev and val_cal; nothing but counts leaves the process.
# `freeze_generation`: the one generation whose hashes are committed between tag and run.
# `confirmatory_run`: the single scored run per model and arm.
PURPOSES: tuple[str, ...] = ("leak_probe", "freeze_generation", "confirmatory_run")
MARKER = "AUTHORIZES-TEST-FROZEN-ACCESS"
REVOKE_MARKER = "REVOKES-TEST-FROZEN-ACCESS"
DECISIONS_PATH = Path(__file__).resolve().parents[2] / "DECISIONS.md"

_ID = re.compile(r"D\d{3}")
_HEADING = re.compile(r"^## \d{4}-\d{2}-\d{2} — (D\d{3}):", re.MULTILINE)
# A line of its own: optional bullet, optional bold label, the marker text, optional backticks.
# The groups name the parts; what the pattern matches is what D076's matched.
_OWN_LINE = re.compile(
    r"(?P<indent>[ \t]*)(?P<bullet>[-*][ \t]+)?(?P<label>\*\*[^*\n]{1,60}\*\*[ \t]+)?"
    rf"(?P<tick>`?)(?P<marker>{MARKER}|{REVOKE_MARKER}): (?P<id>\S+) (?P<purpose>\S+)(?P=tick)"
    r"[ \t]*"
)
_FENCE = re.compile(r"[ \t]*(```|~~~)")

# --- The page a grant is read on (DECISIONS.md D094) ---------------------------------------
# D076's reading above is kept as it was: it decides what a withdrawal is, and no line grants
# that it refused. What follows refuses more grants and nothing else.
_ASCII_ID = re.compile(r"D[0-9]{3}")
GRANT_LABEL = "**Access:**"
# A fence this reader follows: column 0, and for backticks no backtick after the fence.
_FENCE_OPEN = re.compile(r"(?P<fence>`{3,}(?=[^`]*$)|~{3,})")
# Any line a Markdown reader may take for a fence, inside a quote, a list item or a footnote.
_FENCE_LIKE = re.compile(r"(?:[ \t>*+\-]|[0-9]{1,9}[.)]|\[\^[^\]\n]*\]:)*(?:```|~~~)")
# A line that may open an HTML block, which runs to the next blank line.
_HTML_LINE = re.compile(r"(?:[ \t>*+\-]|[0-9]{1,9}[.)]|\[\^[^\]\n]*\]:)*<")
_BULLET_LINE = re.compile(r"[-*] ")
_CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
# Openers and closers of what a page does not show as text of its own.
_HTML_TOKEN = re.compile(
    r"(?P<comment><!--)|(?P<cdata><!\[CDATA\[)|(?P<decl><![A-Za-z])|(?P<pi><\?)"
    r"|</(?P<close>[A-Za-z][A-Za-z0-9-]*)>|<(?P<open>[A-Za-z][A-Za-z0-9-]*)(?=[\s/>]|$)"
)
_REGION_END = {"comment": "-->", "cdata": "]]>", "decl": ">", "pi": "?>"}
_VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
_NEVER_CLOSED = frozenset({"plaintext"})
_MATH_DELIMITER = "$$"
_TOKEN = object()
# The accesses for `leak_probe` that a running probe has opened. Identity, not equality.
_PROBE_SESSIONS: list[FrozenAccess] = []


class FrozenSplitAccessError(PermissionError):
    """An item of `test_frozen` was about to be built without an authorized access."""


@dataclass(frozen=True)
class FrozenAccess:
    """Proof that a `DECISIONS.md` entry authorizes one purpose. Obtain it from `authorize`."""

    purpose: str
    decision: str
    _token: object = None
    # The resolved path of the file `authorize` read the grant from (D095).
    issued_from: str = ""

    def __post_init__(self) -> None:
        if self._token is not _TOKEN:
            raise FrozenSplitAccessError(
                "a FrozenAccess is issued by contabench.frozen.authorize, not constructed"
            )
        if self.purpose not in PURPOSES:
            raise FrozenSplitAccessError(f"unknown purpose {self.purpose!r}; one of {PURPOSES}")


@dataclass(frozen=True)
class DecisionsReading:
    """What `DECISIONS.md` grants, withdraws and leaves unreadable (DECISIONS.md D076)."""

    entries: dict[str, str]
    duplicate_ids: tuple[str, ...]
    grants: tuple[tuple[str, str], ...]
    # (granting entry, purpose) -> the entry whose text holds the withdrawing line.
    revocations: dict[tuple[str, str], str]
    # (entry whose text holds the line, line number in the file, why it does nothing).
    ignored: tuple[tuple[str, int, str], ...]
    # Entry ids whose text holds a `## ` line that is not an entry heading.
    stray_headings: tuple[str, ...]
    # First line that may be a fence and is not one this reader follows; no later line grants.
    fence_unread_from: int | None = None
    # First line that leaves an inline code span open or shows `$$`; no later line grants (D103).
    inline_unread_from: int | None = None

    @property
    def standing(self) -> tuple[tuple[str, str], ...]:
        return tuple(g for g in self.grants if g not in self.revocations)


def _entry_spans(text: str) -> list[tuple[str, int, int]]:
    marks = list(_HEADING.finditer(text))
    return [
        (m.group(1), m.start(), marks[i + 1].start() if i + 1 < len(marks) else len(text))
        for i, m in enumerate(marks)
    ]


def decision_entries(text: str) -> dict[str, str]:
    """Entry id -> the entry's text, heading included. The first entry wins a repeated id;
    `read_decisions` reports the repeat and grants nothing under it."""
    out: dict[str, str] = {}
    for ident, start, end in _entry_spans(text):
        out.setdefault(ident, text[start:end])
    return out


@dataclass(frozen=True)
class _PageLine:
    """Where one line of the file stands on the rendered page, as far as this reader can say."""

    body: str
    plain: bool  # holds no line separator other than its newline
    fenced: bool
    hidden: str  # what hides it ("" when nothing does)
    fence_unread_from: int | None  # a line at or above this one that may be a fence
    prev: str  # "open" (start, blank line, heading), "bullets" (unbroken list items) or "no"
    heading: bool  # a heading of its own on the page
    # Why inline text opened on a line above may still run here ("" when nothing may), D103.
    inline_unread: str = ""


class _Hidden:
    """HTML comments, declarations, CDATA, processing instructions and open elements.

    It errs to one side. Whatever a CommonMark reader treats as raw HTML that runs past the
    line, this holds open at least as long, and an element is closed only where the closing
    tag cannot be text: on the line that opened it, or alone on a line after a blank one, and
    then only if it is the element opened last. A line it calls hidden may be visible."""

    def __init__(self) -> None:
        self.regions: dict[str, int] = {}  # kind -> line it opened on
        self.stack: list[tuple[str, int]] = []  # (element name, line it opened on)

    def what(self) -> str:
        if self.regions:
            kind, line = min(self.regions.items(), key=lambda kv: kv[1])
            name = {"comment": "an HTML comment", "cdata": "a CDATA section"}.get(
                kind, "an HTML declaration or processing instruction"
            )
            return f"inside {name} opened on line {line}"
        if self.stack:
            name, line = self.stack[0]
            return f"inside the HTML element <{name}> opened on line {line} and not closed"
        return ""

    def feed(self, body: str, lineno: int, *, raw_html: bool, after_blank: bool) -> None:
        # In raw HTML a backtick is a character, so there a code span shields no opener. A
        # closing tag in a code span never closes: if the span is real the tag is text.
        spans = [m.span() for m in _CODE_SPAN.finditer(body)]
        literal = raw_html or bool(self.regions or self.stack)
        if after_blank and not self.regions and self.stack:
            name = self.stack[-1][0]
            alone = re.fullmatch(rf"</{re.escape(name)}>[ \t]*", body, re.IGNORECASE)
            if alone and name not in _NEVER_CLOSED:
                self.stack.pop()
                return
        pos = 0
        while True:
            # A region closes at the first closer after its opener, wherever other regions are.
            ends = [
                (at, kind)
                for kind in self.regions
                if (at := body.find(_REGION_END[kind], pos)) >= 0
            ]
            token = _HTML_TOKEN.search(body, pos)
            if token is None and not ends:
                return
            first_end = min(ends) if ends else None
            if first_end is not None and (token is None or first_end[0] < token.start()):
                del self.regions[first_end[1]]
                pos = first_end[0] + 1
                continue
            assert token is not None
            pos = token.end()
            kind = token.lastgroup
            shielded = any(lo <= token.start() < hi for lo, hi in spans)
            if kind == "close":
                # Only an element opened on this very line, and opened last, closes here.
                if not shielded and self.stack[-1:] == [(token["close"].lower(), lineno)]:
                    self.stack.pop()
            elif shielded and not literal:
                continue
            elif kind == "open":
                if token["open"].lower() not in _VOID:
                    self.stack.append((token["open"].lower(), lineno))
            elif kind is not None:
                self.regions.setdefault(kind, lineno)


def _backticks_left_open(body: str) -> bool:
    """Whether a run of backticks on the line finds no closing run of the same length on it.

    Read three times: with a backslash before a backtick taken as text; taken as an escape
    outside a code span, as CommonMark does; and taken as an escape inside one too. Open in any
    reading is open. A run CommonMark would print as text because nothing closes it counts as
    open: a page that lets a code span cross a blank line closes it somewhere below
    (DECISIONS.md D103)."""
    for escapes in ("nowhere", "outside a span", "everywhere"):
        open_run: int | None = None
        i = 0
        while i < len(body):
            escaped = (
                body[i] == "\\"
                and body[i + 1 : i + 2] in ("\\", "`")
                and (escapes == "everywhere" or (escapes == "outside a span" and open_run is None))
            )
            if escaped:
                i += 2
            elif body[i] == "`":
                end = i
                while end < len(body) and body[end] == "`":
                    end += 1
                if open_run is None:
                    open_run = end - i
                elif open_run == end - i:
                    open_run = None
                i = end
            else:
                i += 1
        if open_run is not None:
            return True
    return False


def _math_delimiter_shown(body: str, *, literal: bool) -> bool:
    """Whether the line holds `$$` where a page with math may read it as a delimiter: anywhere
    in raw HTML, and elsewhere outside the code spans that close on the line."""
    spans = [] if literal else [m.span() for m in _CODE_SPAN.finditer(body)]
    at = body.find(_MATH_DELIMITER)
    while at >= 0:
        if not any(lo <= at and at + len(_MATH_DELIMITER) <= hi for lo, hi in spans):
            return True
        at = body.find(_MATH_DELIMITER, at + 1)
    return False


def _page(text: str) -> list[_PageLine]:
    """One `_PageLine` per newline-separated line of `text`."""
    out: list[_PageLine] = []
    hidden = _Hidden()
    fence: tuple[str, int] | None = None
    unread: int | None = None
    html_run = False  # a line since the last blank one may have opened an HTML block
    prev = "open"
    inline_unread = ""  # set once, by the first line that leaves a span or a math block open
    for lineno, raw in enumerate(text.split("\n"), start=1):
        body = raw[:-1] if raw.endswith("\r") else raw
        plain = body.splitlines() in ([], [body])
        blank = not body.strip(" \t")
        was_hidden = hidden.what()
        fenced = heading = False
        inline_above = inline_unread
        if fence is not None:
            fenced = True
            closer = re.fullmatch(r" {0,3}(?P<fence>`{3,}|~{3,})[ \t]*", body)
            if closer and closer["fence"][0] == fence[0] and len(closer["fence"]) >= fence[1]:
                fence = None
        elif _FENCE_LIKE.match(body):
            opener = _FENCE_OPEN.match(body)
            if opener and unread is None and not was_hidden and not html_run:
                fence, fenced = (opener["fence"][0], len(opener["fence"])), True
            elif unread is None:
                unread = lineno
        else:
            html_run = html_run or bool(_HTML_LINE.match(body))
            if not inline_unread and _backticks_left_open(body):
                inline_unread = (
                    f"below line {lineno}, which leaves an inline code span open: a run of "
                    "backticks there has no closing run of the same length on the line"
                )
            elif not inline_unread and _math_delimiter_shown(
                body, literal=html_run or bool(was_hidden)
            ):
                inline_unread = (
                    f"below line {lineno}, which holds `{_MATH_DELIMITER}` outside a code "
                    "span: a page that reads it as math may not show the lines after it"
                )
            hidden.feed(body, lineno, raw_html=html_run, after_blank=prev == "open" and not unread)
            heading = bool(
                _HEADING.match(body) and plain and prev != "no" and not was_hidden and not unread
            )
        out.append(_PageLine(body, plain, fenced, was_hidden, unread, prev, heading, inline_above))
        if blank:
            html_run = False
        if blank and fence is None or heading:
            prev = "open"
        elif not fenced and plain and prev != "no" and _BULLET_LINE.match(body):
            prev = "bullets"
        elif not fenced and plain and prev == "bullets" and body[0] in " \t":
            pass  # nested or continued content of a list item; the next bullet at column 0
            # still starts an item
        else:
            prev = "no"
    return out


def _grant_problem(
    page: list[_PageLine], index: int, match: re.Match[str], heading: int | None
) -> str | None:
    """Why a line that D076 read as a grant grants nothing on the page, or None."""
    line = page[index]
    if not line.plain:
        return "shares its line with a line separator that is not a newline"
    if match["indent"]:
        return "indented"
    if match["bullet"] not in (None, "- ", "* "):
        return "more than one space after the list bullet"
    if match["label"] not in (None, f"{GRANT_LABEL} "):
        return f"a bold label other than `{GRANT_LABEL}` and one space"
    if not _ASCII_ID.fullmatch(match["id"]):
        return "names no entry id in ASCII digits"
    if line.fenced:
        return "inside a fenced block"
    if line.hidden:
        return line.hidden
    if line.fence_unread_from is not None:
        return (
            f"below line {line.fence_unread_from}, which may open a fenced block and is not a "
            "fence at the start of a line after a blank one"
        )
    if line.inline_unread:
        return line.inline_unread
    if heading is None or not page[heading].heading:
        return "the heading of its entry is not a heading of its own on the page"
    if line.prev == "no" or (line.prev == "bullets" and not match["bullet"]):
        return (
            "continues the text above it: it follows neither a blank line, nor its entry's "
            "heading, nor (as a list item) an unbroken run of list items"
        )
    if index + 1 < len(page):
        below = page[index + 1].body
        if below.strip(" \t") and not _BULLET_LINE.match(below) and not _HEADING.match(below):
            return "the line below continues it"
    return None


def read_decisions(text: str) -> DecisionsReading:
    """Every grant and withdrawal in the file, and every marker line that is neither."""
    spans = _entry_spans(text)
    ids = [ident for ident, _, _ in spans]
    duplicates = tuple(sorted({i for i in ids if ids.count(i) > 1}))
    grants: list[tuple[str, str]] = []
    revocations: dict[tuple[str, str], str] = {}
    ignored: list[tuple[str, int, str]] = []
    stray: list[str] = []
    page = _page(text)
    # The text before the first entry is read too: a withdrawal there still withdraws.
    preamble = [("", 0, spans[0][1] if spans else len(text))]
    for ident, start, end in preamble + spans:
        first_line = text.count("\n", 0, start) + 1
        heading = first_line - 1 if ident else None
        fenced = False  # as D076 counted fences: per entry, any fence line toggles
        offset = 0
        chunk = text[start:end]
        n_lines = chunk.count("\n") + (0 if chunk.endswith("\n") or not chunk else 1)
        for index in range(first_line - 1, first_line - 1 + n_lines):
            # D076 read `str.splitlines` lines, which also break at U+2028 and the like.
            for line in page[index].body.splitlines() or [""]:
                lineno = index + 1
                offset += 1
                if _FENCE.match(line):
                    fenced = not fenced
                    continue
                if ident and offset > 1 and not fenced and line.startswith("## "):
                    if ident not in stray:
                        stray.append(ident)
                if MARKER not in line and REVOKE_MARKER not in line:
                    continue
                match = _OWN_LINE.fullmatch(line)
                if fenced or line.lstrip().startswith(">"):
                    ignored.append((ident, lineno, "inside a fenced block or a block quote"))
                elif match is None:
                    ignored.append((ident, lineno, "not a line of its own"))
                elif not _ID.fullmatch(match["id"]) or match["purpose"] not in PURPOSES:
                    ignored.append((ident, lineno, "names no entry id or no known purpose"))
                elif match["marker"] == REVOKE_MARKER:
                    revocations.setdefault((match["id"], match["purpose"]), ident)
                elif match["id"] != ident:
                    ignored.append((ident, lineno, f"names {match['id']}, not the entry it is in"))
                elif ident in duplicates:
                    ignored.append((ident, lineno, f"{ident} heads more than one entry"))
                elif why := _grant_problem(page, index, match, heading):
                    ignored.append((ident, lineno, why))
                elif (ident, match["purpose"]) not in grants:
                    grants.append((ident, match["purpose"]))
    unread = [line.fence_unread_from for line in page if line.fence_unread_from is not None]
    inline = next((n for n, line in enumerate(page) if line.inline_unread), None)
    return DecisionsReading(
        entries=decision_entries(text),
        duplicate_ids=duplicates,
        grants=tuple(grants),
        revocations=revocations,
        ignored=tuple(ignored),
        stray_headings=tuple(stray),
        fence_unread_from=unread[0] if unread else None,
        # `inline_unread` is set on the lines below the one that opened it.
        inline_unread_from=inline,
    )


def _where(ident: str) -> str:
    return f"entry {ident}" if ident else "the text before the first entry"


def authorizations(text: str) -> list[tuple[str, str]]:
    """(entry id, purpose) for every granting line, withdrawn or not. A ledger record made
    under a grant that was withdrawn later was still made under a grant."""
    return list(read_decisions(text).grants)


def standing_authorizations(text: str) -> list[tuple[str, str]]:
    """The grants no line has withdrawn. Only these issue an access."""
    return list(read_decisions(text).standing)


def revocations(text: str) -> dict[tuple[str, str], str]:
    """(granting entry, purpose) -> the entry whose text withdraws it."""
    return dict(read_decisions(text).revocations)


def authorize(
    purpose: str, decision: str | None, decisions_path: Path | None = None
) -> FrozenAccess:
    """Return a `FrozenAccess` for `purpose`, or raise saying what is missing."""
    if purpose not in PURPOSES:
        raise FrozenSplitAccessError(f"unknown purpose {purpose!r}; one of {PURPOSES}")
    if decision is None or not _ASCII_ID.fullmatch(decision):
        raise FrozenSplitAccessError(
            f"building {FROZEN_SPLIT} needs the id of a DECISIONS.md entry that authorizes "
            f"{purpose!r} (DECISIONS.md D058); got {decision!r}"
        )
    path = DECISIONS_PATH if decisions_path is None else decisions_path
    reading = read_decisions(path.read_text(encoding="utf-8"))
    if decision not in reading.entries:
        raise FrozenSplitAccessError(f"{path.name} has no entry {decision}")
    if decision in reading.duplicate_ids:
        raise FrozenSplitAccessError(
            f"{decision} heads more than one entry of {path.name}; which one grants is not "
            f"decidable, so {FROZEN_SPLIT} is not built"
        )
    if decision in reading.stray_headings:
        raise FrozenSplitAccessError(
            f"the text of entry {decision} holds a `## ` line that is not an entry heading, so "
            f"where the entry ends is not decidable; {FROZEN_SPLIT} is not built"
        )
    if (decision, purpose) in reading.revocations:
        raise FrozenSplitAccessError(
            f"the authorization of {purpose!r} by {decision} was withdrawn by a "
            f"`{REVOKE_MARKER}` line in "
            f"{_where(reading.revocations[(decision, purpose)])}; "
            f"{FROZEN_SPLIT} is not built"
        )
    if (decision, purpose) not in reading.grants:
        near = [f"line {n}: {why}" for ident, n, why in reading.ignored if ident == decision]
        raise FrozenSplitAccessError(
            f"entry {decision} does not carry the line `{MARKER}: {decision} {purpose}` on a "
            f"line of its own; {FROZEN_SPLIT} is not built"
            + (f" (marker lines read and not counted: {'; '.join(near)})" if near else "")
        )
    return FrozenAccess(
        purpose=purpose, decision=decision, _token=_TOKEN, issued_from=str(path.resolve())
    )


def require(split: str, access: FrozenAccess | None) -> None:
    """Raise unless `split` may be built with `access`. Other splits need none.

    An access for `leak_probe` builds only while the probe that records it is running
    (`probe_session`): issued and then handed to a generator directly, it is refused, because
    that build would leave no record in the ledger (DECISIONS.md D095).
    """
    if split != FROZEN_SPLIT:
        return
    if not isinstance(access, FrozenAccess):
        raise FrozenSplitAccessError(
            f"{FROZEN_SPLIT} is not built without an authorized access "
            "(contabench.frozen.authorize, DECISIONS.md D058)"
        )
    if access.purpose == "leak_probe" and not any(a is access for a in _PROBE_SESSIONS):
        raise FrozenSplitAccessError(
            f"an access for 'leak_probe' builds {FROZEN_SPLIT} only inside the probe that "
            "records it (contabench.audit.leak_protocol.run_authorized_probe, DECISIONS.md D095)"
        )


def require_build(split: str, access: FrozenAccess | None) -> None:
    """`require`, for the code that draws real items: the grant must also be this tree's.

    `authorize` reads any file it is pointed at, which the rehearsal and the tests need. An
    access issued from another file is an authorization nobody wrote into `DECISIONS.md`, so
    the generators of `generators/suite.py` refuse it (DECISIONS.md D095).
    """
    require(split, access)
    if split != FROZEN_SPLIT:
        return
    assert isinstance(access, FrozenAccess)
    if access.issued_from != str(DECISIONS_PATH.resolve()):
        raise FrozenSplitAccessError(
            f"the access for {access.purpose!r} under {access.decision} was not issued from "
            f"the DECISIONS.md of this tree; {FROZEN_SPLIT} is not built (DECISIONS.md D095)"
        )


@contextmanager
def probe_session(access: FrozenAccess) -> Iterator[FrozenAccess]:
    """The span in which an access for `leak_probe` builds the split.

    Opened in one place, `audit.leak_protocol.run_authorized_probe`, after every refusal the
    preflight can give and immediately before the build; the ledger record follows it. One
    access opens one session: an access that was used does not build again.
    """
    if not isinstance(access, FrozenAccess) or access.purpose != "leak_probe":
        raise FrozenSplitAccessError("a probe session needs an access issued for 'leak_probe'")
    if any(a is access for a in _PROBE_SESSIONS) or getattr(access, "_used", False):
        raise FrozenSplitAccessError(
            f"the access under {access.decision} already opened a probe session; one "
            "authorization builds the split once (DECISIONS.md D076, D095)"
        )
    _PROBE_SESSIONS.append(access)
    try:
        yield access
    finally:
        _PROBE_SESSIONS[:] = [a for a in _PROBE_SESSIONS if a is not access]
        object.__setattr__(access, "_used", True)
