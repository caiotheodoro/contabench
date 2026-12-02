"""Access to the confirmatory split `test_frozen` (DECISIONS.md D058).

Building an item of `test_frozen` is an access to the confirmatory split, whether or not the
item is written, hashed, shown to a model or scored. `generate_full_split` refuses the split
unless it is handed a `FrozenAccess`, and the only way to obtain one is `authorize`, which
needs a `DECISIONS.md` entry that carries an authorization line for that purpose:

    AUTHORIZES-TEST-FROZEN-ACCESS: <entry id> <purpose>

The line is written by the operator in a dated entry. Nothing in this package writes it, and an
entry that only describes the line (with a placeholder for the id) authorizes nothing. It must
stand as a line of its own (`_grant_line`); a sentence that contains it grants nothing. A grant
is not revoked by a later entry: to withdraw one, the entry that carries the line is the one to
amend, which the append-only rule forbids, so a withdrawal needs a code change (`ISSUES.md` 22).

This is a guard against an access nobody decided on. It is not secrecy: the seed is printed in
`CONTRACTS.md` section 5, and the family generators can be called directly. Whether the split
keeps a published seed is a separate, open decision (`docs/FREEZE.md`, `seed-decision`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

FROZEN_SPLIT = "test_frozen"
# `leak_probe`: Guard G-b counts against dev and val_cal; nothing but counts leaves the process.
# `freeze_generation`: the one generation whose hashes are committed between tag and run.
# `confirmatory_run`: the single scored run per model and arm.
PURPOSES: tuple[str, ...] = ("leak_probe", "freeze_generation", "confirmatory_run")
MARKER = "AUTHORIZES-TEST-FROZEN-ACCESS"
DECISIONS_PATH = Path(__file__).resolve().parents[2] / "DECISIONS.md"

_ID = re.compile(r"D\d{3}")
_HEADING = re.compile(r"^## \d{4}-\d{2}-\d{2} — (D\d{3}):", re.MULTILINE)
_TOKEN = object()


class FrozenSplitAccessError(PermissionError):
    """An item of `test_frozen` was about to be built without an authorized access."""


@dataclass(frozen=True)
class FrozenAccess:
    """Proof that a `DECISIONS.md` entry authorizes one purpose. Obtain it from `authorize`."""

    purpose: str
    decision: str
    _token: object = None

    def __post_init__(self) -> None:
        if self._token is not _TOKEN:
            raise FrozenSplitAccessError(
                "a FrozenAccess is issued by contabench.frozen.authorize, not constructed"
            )
        if self.purpose not in PURPOSES:
            raise FrozenSplitAccessError(f"unknown purpose {self.purpose!r}; one of {PURPOSES}")


def decision_entries(text: str) -> dict[str, str]:
    """Entry id -> the entry's text, heading included."""
    marks = list(_HEADING.finditer(text))
    out: dict[str, str] = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.setdefault(m.group(1), text[m.start() : end])
    return out


def _grant_line(ident: str, purpose: str) -> str:
    """The whole line that grants: the marker, the id and the purpose, and nothing else.

    Allowed around it: a list dash, the label `**Access:**`, one pair of backticks, trailing
    blanks. A sentence that mentions the line (a negation, a reversal clause that says which
    line to add, a quotation, a purpose with a suffix) is not the line (DECISIONS.md D075).
    """
    return rf"^(?:- )?(?:\*\*Access:\*\* )?(`?){MARKER}: {ident} {purpose}\1[ \t]*$"


def authorizations(text: str) -> list[tuple[str, str]]:
    """(entry id, purpose) for every authorization line found inside the entry it names."""
    found = []
    for ident, body in decision_entries(text).items():
        for purpose in PURPOSES:
            if re.search(_grant_line(ident, purpose), body, re.MULTILINE):
                found.append((ident, purpose))
    return found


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
    text = path.read_text(encoding="utf-8")
    if decision not in decision_entries(text):
        raise FrozenSplitAccessError(f"{path.name} has no entry {decision}")
    if (decision, purpose) not in authorizations(text):
        raise FrozenSplitAccessError(
            f"entry {decision} does not carry the line `{MARKER}: {decision} {purpose}`; "
            f"{FROZEN_SPLIT} is not built"
        )
    return FrozenAccess(purpose=purpose, decision=decision, _token=_TOKEN)


def require(split: str, access: FrozenAccess | None) -> None:
    """Raise unless `split` may be built with `access`. Other splits need none."""
    if split != FROZEN_SPLIT:
        return
    if not isinstance(access, FrozenAccess):
        raise FrozenSplitAccessError(
            f"{FROZEN_SPLIT} is not built without an authorized access "
            "(contabench.frozen.authorize, DECISIONS.md D058)"
        )
