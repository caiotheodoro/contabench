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

Since DECISIONS.md D088 three more things are read strictly. A marker line inside an HTML
comment, or indented as a Markdown code block (four columns or a tab), grants and withdraws
nothing. Every family generator of `generators/suite.py` refuses the split by itself
(`require_build`), so calling one directly is no longer a way round `generate_full_split`. And
an access is coupled to what it was issued for: it builds only when it was issued from the
`DECISIONS.md` of this tree, and an access for `leak_probe` builds only inside the probe that
records it (`probe_session`, opened by `audit.leak_protocol.run_authorized_probe` after its
preflight passed).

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
_OWN_LINE = re.compile(
    r"[ \t]*(?:[-*][ \t]+)?(?:\*\*[^*\n]{1,60}\*\*[ \t]+)?(?P<tick>`?)"
    rf"(?P<marker>{MARKER}|{REVOKE_MARKER}): (?P<id>\S+) (?P<purpose>\S+)(?P=tick)[ \t]*"
)
_FENCE = re.compile(r"[ \t]*(```|~~~)")
_TOKEN = object()
# Leading whitespace that makes a Markdown line an indented code block (D088).
_CODE_INDENT = re.compile(r"(?: {4}|[ ]{0,3}\t)")
_COMMENT_OPEN, _COMMENT_CLOSE = "<!--", "-->"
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
    # The resolved path of the file `authorize` read the grant from (D088).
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

    @property
    def standing(self) -> tuple[tuple[str, str], ...]:
        return tuple(g for g in self.grants if g not in self.revocations)


def _comment_open_after(line: str, open_before: bool) -> bool:
    """Whether an HTML comment is open at the end of `line`."""
    state, rest = open_before, line
    while True:
        cut = rest.find(_COMMENT_CLOSE if state else _COMMENT_OPEN)
        if cut < 0:
            return state
        rest = rest[cut + 3 :] if state else rest[cut + 4 :]
        state = not state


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


def read_decisions(text: str) -> DecisionsReading:
    """Every grant and withdrawal in the file, and every marker line that is neither."""
    spans = _entry_spans(text)
    ids = [ident for ident, _, _ in spans]
    duplicates = tuple(sorted({i for i in ids if ids.count(i) > 1}))
    grants: list[tuple[str, str]] = []
    revocations: dict[tuple[str, str], str] = {}
    ignored: list[tuple[str, int, str]] = []
    stray: list[str] = []
    # The text before the first entry is read too: a withdrawal there still withdraws.
    preamble = [("", 0, spans[0][1] if spans else len(text))]
    # A comment left open hides what follows it, in whatever entry: the state is the file's.
    commented = False
    for ident, start, end in preamble + spans:
        first_line = text.count("\n", 0, start) + 1
        fenced = False
        for offset, line in enumerate(text[start:end].splitlines()):
            lineno = first_line + offset
            if not commented and _FENCE.match(line):
                fenced = not fenced
                continue
            # An HTML comment that opens outside a fence hides every line up to its close. A
            # line that opens or closes one is never a line of its own, so only the lines
            # strictly inside need the flag.
            in_comment = commented
            if not fenced:
                commented = _comment_open_after(line, commented)
            if ident and offset and not fenced and line.startswith("## ") and ident not in stray:
                stray.append(ident)
            if MARKER not in line and REVOKE_MARKER not in line:
                continue
            match = _OWN_LINE.fullmatch(line)
            if fenced or line.lstrip().startswith(">"):
                ignored.append((ident, lineno, "inside a fenced block or a block quote"))
            elif in_comment:
                ignored.append((ident, lineno, "inside an HTML comment"))
            elif _CODE_INDENT.match(line):
                ignored.append((ident, lineno, "indented as a code block"))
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
            elif (ident, match["purpose"]) not in grants:
                grants.append((ident, match["purpose"]))
    return DecisionsReading(
        entries=decision_entries(text),
        duplicate_ids=duplicates,
        grants=tuple(grants),
        revocations=revocations,
        ignored=tuple(ignored),
        stray_headings=tuple(stray),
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
    if decision is None or not _ID.fullmatch(decision):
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
    that build would leave no record in the ledger (DECISIONS.md D088).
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
            "records it (contabench.audit.leak_protocol.run_authorized_probe, DECISIONS.md D088)"
        )


def require_build(split: str, access: FrozenAccess | None) -> None:
    """`require`, for the code that draws real items: the grant must also be this tree's.

    `authorize` reads any file it is pointed at, which the rehearsal and the tests need. An
    access issued from another file is an authorization nobody wrote into `DECISIONS.md`, so
    the generators of `generators/suite.py` refuse it (DECISIONS.md D088).
    """
    require(split, access)
    if split != FROZEN_SPLIT:
        return
    assert isinstance(access, FrozenAccess)
    if access.issued_from != str(DECISIONS_PATH.resolve()):
        raise FrozenSplitAccessError(
            f"the access for {access.purpose!r} under {access.decision} was not issued from "
            f"the DECISIONS.md of this tree; {FROZEN_SPLIT} is not built (DECISIONS.md D088)"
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
            "authorization builds the split once (DECISIONS.md D076, D088)"
        )
    _PROBE_SESSIONS.append(access)
    try:
        yield access
    finally:
        _PROBE_SESSIONS[:] = [a for a in _PROBE_SESSIONS if a is not access]
        object.__setattr__(access, "_used", True)
