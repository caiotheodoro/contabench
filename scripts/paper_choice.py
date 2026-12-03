"""Whether `DECISIONS.md` makes the choice of paper that the paper specification records.

`data/paper/paper_values.json` `/submission` carries `paper_choice` and the id of the entry said
to make it. Until DECISIONS.md D108 the paper gate checked only that the entry exists, so any
entry of the file could be named. Here the entry has to make the choice, in a form a program
can read, and nothing in the file may withdraw or contradict it.

An entry makes the choice with one line of its own:

    RECORDS-PAPER-CHOICE: <entry id> <temporal or fallback>

The line is written by the operator in a dated entry. Nothing in the tree writes it, and an
entry that only describes the line (with a placeholder for the id) records nothing. The choice
is withdrawn by a line

    WITHDRAWS-PAPER-CHOICE: <entry id> <the choice withdrawn>

anywhere in the file. A withdrawn choice is not restored; a new choice is a new entry.

A recording line is read on the page with the reader `contabench.frozen` uses for the
`test_frozen` authorization line (D076, D094): it records only as a line of its own, at the
start of a line, optionally a list bullet and the bold label `**Paper choice:**`, optionally in
backticks, in the entry it names, under a heading that is a heading on the page. A sentence
that quotes it, a block quote, a fenced block, an HTML comment, an indented line and a line
that continues a paragraph record nothing. A withdrawal is read to the other side: any line
that carries the withdrawing marker and names the entry stops the choice from standing, even
where the page would not show it, because a line that may be a withdrawal is not something
this reader can rule out.

The choice the specification names stands when all of these hold:

- the entry exists, its id heads one entry, its date is a date, and no `## ` line that is not
  an entry heading makes its end undecidable;
- its heading does not say that no choice is made;
- it carries a recording line for that choice and for no other;
- no line withdraws it;
- no other entry carries a recording line that is not withdrawn. To change the choice, withdraw
  the old entry and record the new one.

And the reverse: a recording line that stands while the specification is null is a problem
too, because the scaffold would print "not decided" over a decision that was made.

What this does not read: the prose of the entry beyond its heading. An entry whose sentences
argue against its own line is not caught, and neither is an entry written by someone who is not
the operator. No model is called and nothing is scored.
"""

from __future__ import annotations

import datetime
import json
import re
from dataclasses import dataclass
from typing import Any, cast

from contabench import frozen

PAPER_CHOICES = ("temporal", "fallback")
MARKER = "RECORDS-PAPER-CHOICE"
WITHDRAW_MARKER = "WITHDRAWS-PAPER-CHOICE"
LABEL = "**Paper choice:**"
DECISIONS = "DECISIONS.md"
DECISION_ID = re.compile(r"D[0-9]{3}")

_OWN_LINE = re.compile(
    r"(?P<indent>[ \t]*)(?P<bullet>[-*][ \t]+)?(?P<label>\*\*[^*\n]{1,60}\*\*[ \t]+)?"
    rf"(?P<tick>`?){MARKER}: (?P<id>\S+) (?P<choice>\S+)(?P=tick)[ \t]*"
)
_HEADING = re.compile(r"## (?P<date>\d{4}-\d{2}-\d{2}) — (?P<id>D\d{3}): ?(?P<title>.*)")
# The one piece of prose read: a heading that says the entry makes no choice. D100's does.
_DISCLAIMS = re.compile(
    r"\bno\s+choice\b"
    r"|\bchoice\s+of\s+paper\b[^;]*\b(?:not\s+(?:made|decided)|stays\s+with|left\s+to)\b",
    re.IGNORECASE,
)
# The withdrawing marker followed by an entry id, wherever on a line it stands.
_WITHDRAWS = re.compile(rf"{WITHDRAW_MARKER}:?[ \t]*`?(D[0-9]{{3}})")


@dataclass(frozen=True)
class Record:
    """A line that records a choice of paper, as read on the page."""

    entry: str
    choice: str
    line: int


@dataclass(frozen=True)
class ChoiceReading:
    """What `DECISIONS.md` records about the choice of paper, withdraws and leaves unread."""

    # Entry id -> (date as written, title of the heading). The first entry wins a repeated id.
    headings: dict[str, tuple[str, str]]
    duplicate_ids: tuple[str, ...]
    stray_headings: tuple[str, ...]
    records: tuple[Record, ...]
    # Entry id -> (entry whose text holds the first line that names it, line number, exact).
    # `exact` is False for a line that carries the withdrawing marker and the id and is not a
    # line of its own: it still stops the choice from standing.
    withdrawals: dict[str, tuple[str, int, bool]]
    # (entry whose text holds the line, line number, why it records nothing).
    ignored: tuple[tuple[str, int, str], ...]

    @property
    def standing(self) -> tuple[Record, ...]:
        return tuple(r for r in self.records if r.entry not in self.withdrawals)


def _record_problem(
    page: list[Any], index: int, match: re.Match[str], ident: str, heading: int | None
) -> str | None:
    """Why a line shaped like a recording line records nothing, or None."""
    if match["label"] is not None and match["label"] != f"{LABEL} ":
        return f"a bold label other than `{LABEL}` and one space"
    if not DECISION_ID.fullmatch(match["id"]):
        return "names no entry id in ASCII digits"
    if match["choice"] not in PAPER_CHOICES:
        return f"names no choice; one of {', '.join(PAPER_CHOICES)}"
    if not ident:
        return "stands before the first entry"
    if match["id"] != ident:
        return f"names {match['id']}, not the entry it is in"
    # The page rules of the authorization line, with the label already judged above.
    parts = {"indent": match["indent"], "bullet": match["bullet"], "label": None, "id": ident}
    return frozen._grant_problem(page, index, cast("re.Match[str]", parts), heading)


def read_choices(text: str) -> ChoiceReading:
    """Every line of `text` that records or withdraws a choice of paper, and every line that
    carries a marker and does neither."""
    base = frozen.read_decisions(text)
    page = frozen._page(text)
    spans = frozen._entry_spans(text)
    starts = [(text.count("\n", 0, start), ident) for ident, start, _ in spans]
    headings: dict[str, tuple[str, str]] = {}
    for line, ident in starts:
        found = _HEADING.fullmatch(page[line].body.rstrip())
        headings.setdefault(ident, (found["date"], found["title"]) if found else ("", ""))
    records: list[Record] = []
    withdrawals: dict[str, tuple[str, int, bool]] = {}
    ignored: list[tuple[str, int, str]] = []
    ident, heading, nxt = "", None, 0
    for index, line in enumerate(page):
        while nxt < len(starts) and starts[nxt][0] <= index:
            heading, ident = starts[nxt]
            nxt += 1
        body = line.body
        if WITHDRAW_MARKER in body:
            exact = re.fullmatch(
                r"[ \t]*(?:[-*][ \t]+)?(?:\*\*[^*\n]{1,60}\*\*[ \t]+)?"
                rf"(?P<tick>`?){WITHDRAW_MARKER}: (?P<id>D[0-9]{{3}}) \S+(?P=tick)[ \t]*",
                body,
            )
            named = [exact["id"]] if exact else sorted(set(_WITHDRAWS.findall(body)))
            for target in named:
                withdrawals.setdefault(target, (ident, index + 1, exact is not None))
            if not named:
                ignored.append((ident, index + 1, "a withdrawing marker that names no entry"))
        if MARKER not in body:
            continue
        match = _OWN_LINE.fullmatch(body)
        if match is None:
            ignored.append((ident, index + 1, "not a line of its own"))
        elif ident in base.duplicate_ids:
            ignored.append((ident, index + 1, f"{ident} heads more than one entry"))
        elif why := _record_problem(page, index, match, ident, heading):
            ignored.append((ident, index + 1, why))
        else:
            records.append(Record(ident, match["choice"], index + 1))
    return ChoiceReading(
        headings=headings,
        duplicate_ids=base.duplicate_ids,
        stray_headings=base.stray_headings,
        records=tuple(records),
        withdrawals=withdrawals,
        ignored=tuple(ignored),
    )


def _where(ident: str) -> str:
    return f"entry {ident}" if ident else "the text before the first entry"


def standing_problems(reading: ChoiceReading, choice: str, decision: str) -> list[str]:
    """Why entry `decision` does not make the choice `choice`, as far as the file says."""
    if decision not in reading.headings:
        return [f"{decision} is not an entry of {DECISIONS}"]
    problems: list[str] = []
    if decision in reading.duplicate_ids:
        problems.append(
            f"{decision} heads more than one entry of {DECISIONS}; which one makes the choice "
            "is not decidable"
        )
    if decision in reading.stray_headings:
        problems.append(
            f"the text of entry {decision} holds a `## ` line that is not an entry heading, so "
            "where the entry ends is not decidable"
        )
    date, title = reading.headings[decision]
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        problems.append(f"entry {decision} is dated {date!r}, which is not a date")
    if _DISCLAIMS.search(title):
        problems.append(
            f"the heading of entry {decision} says that no choice is made; an entry that makes "
            "the choice of paper says so in its heading or does not deny it there"
        )
    own = [r for r in reading.records if r.entry == decision]
    made = sorted({r.choice for r in own})
    near = [f"line {n}: {why}" for ident, n, why in reading.ignored if ident == decision]
    if not own:
        problems.append(
            f"entry {decision} does not make the choice: it carries no line "
            f"`{MARKER}: {decision} {choice}` of its own"
            + (f" (marker lines read and not counted: {'; '.join(near)})" if near else "")
        )
    elif len(made) > 1:
        problems.append(
            f"entry {decision} records more than one choice ({', '.join(made)}); it makes none"
        )
    elif made != [choice]:
        problems.append(
            f"entry {decision} records the choice {made[0]} (line {own[0].line}), not {choice}"
        )
    if decision in reading.withdrawals:
        holder, line, exact = reading.withdrawals[decision]
        problems.append(
            f"the choice recorded by {decision} was withdrawn by a `{WITHDRAW_MARKER}` line in "
            f"{_where(holder)} (line {line}); a withdrawn choice is not restored"
            if exact
            else f"line {line} of {DECISIONS}, in {_where(holder)}, carries `{WITHDRAW_MARKER}` "
            f"and names {decision}; whether the choice stands is not decidable, so it does not"
        )
    for other in reading.standing:
        if other.entry != decision:
            problems.append(
                f"entry {other.entry} records the choice {other.choice} (line {other.line}) "
                f"and is not withdrawn; it contradicts {decision}. One entry makes the choice: "
                f"withdraw the other with `{WITHDRAW_MARKER}: {other.entry} {other.choice}`"
            )
    return problems


def unrecorded_problems(reading: ChoiceReading) -> list[str]:
    """A choice the file makes while the specification carries none."""
    return [
        f"entry {r.entry} of {DECISIONS} records the choice {r.choice} (line {r.line}) and "
        "/submission/paper_choice is null; the specification says what the entry says, or the "
        "entry is withdrawn"
        for r in reading.standing
    ]


def duplicate_keys(text: str) -> list[str]:
    """Keys written twice in one object of a JSON text. A parser keeps the last and drops the
    first, so a choice could be written and unwritten in one block."""
    repeated: set[str] = set()

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [k for k, _ in items]
        repeated.update(k for k in keys if keys.count(k) > 1)
        return dict(items)

    json.loads(text, object_pairs_hook=pairs)
    return [f"the key {key} is written more than once in one object" for key in sorted(repeated)]


def describe(reading: ChoiceReading) -> list[str]:
    """The reading in lines an operator can check against the file."""
    out = [
        f"records: entry {r.entry} line {r.line}: {r.choice}"
        + ("" if r.entry not in reading.withdrawals else " (withdrawn)")
        for r in reading.records
    ]
    out += [
        f"withdrawal: of {target}, line {line} in {_where(holder)}"
        + ("" if exact else " (not a line of its own; still stops the choice)")
        for target, (holder, line, exact) in sorted(reading.withdrawals.items())
    ]
    out += [
        f"not counted: line {line} in {_where(holder)}: {why}"
        for holder, line, why in reading.ignored
    ]
    return out or ["no line of DECISIONS.md records or withdraws a choice of paper"]
