"""Which committed measurement files the paper may not print from, and why.

`data/paper/measurement_evidence_standing.json` is a hand-written record. Each row names one
committed measurement file by path and SHA-256 and says that those bytes are `unreproduced`
or `withdrawn`, under a dated `DECISIONS.md` entry. While the tree holds those bytes the file
is *held*: the paper gate refuses a value, a table, a scope row, an operator record, a
reproduction clause or a supported claim that reads it, and a negative-result row that reads
it is printed as withheld, with no count, list or verdict of the file. A file whose bytes
quote the SHA-256 of a held file (an adoption reading, a freshness file) is held with it.

Nothing here edits, replaces, reruns or judges a measurement, and no owner question is
decided. The record fails closed: a missing or malformed record, an unknown key, a row whose
file moved without a dated entry saying so, and a row said to have lapsed while the tree still
holds its bytes are each a problem of the paper gate, not a silent return to printing.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

STANDING = "data/paper/measurement_evidence_standing.json"
SCHEMA = "contabench.measurement_evidence_standing.v1"
ADVERSE = ("unreproduced", "withdrawn")
TOP_KEYS = {"schema", "what", "what_it_is_not", "records"}
RECORD_KEYS = {"id", "artifact", "sha256", "standing", "what", "decision", "issue", "lapsed_by"}
ID = re.compile(r"[a-z]+(?:-[a-z]+)*")
SHA256 = re.compile(r"[0-9a-f]{64}")
ENTRY = re.compile(r"D\d+")


class StandingError(ValueError):
    """The standing record cannot be read as its schema; nothing is assumed printable."""


@dataclass(frozen=True)
class Held:
    """Why a file is held: the record, its standing, and whether the file is the measurement
    itself (`via` is None) or a file that quotes the measurement's SHA-256 (`via` is its path)."""

    record: str
    standing: str
    sha256: str
    decision: str
    via: str | None


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [k for k, _ in pairs]
    repeated = sorted({k for k in keys if keys.count(k) > 1})
    if repeated:
        raise StandingError(f"{STANDING}: repeated key {', '.join(repeated)}")
    return dict(pairs)


def _refuse_constant(token: str) -> Any:
    raise StandingError(f"{STANDING}: {token} is not a JSON value")


def load(root: Path) -> dict[str, Any]:
    """The record as written, or StandingError. A missing file is an error, not an empty list."""
    path = root / STANDING
    if path.is_symlink() or not path.is_file():
        raise StandingError(f"{STANDING} is missing; no measurement file is assumed printable")
    try:
        doc = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_pairs,
            parse_constant=_refuse_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StandingError(f"{STANDING} is not JSON: {exc}") from exc
    if not isinstance(doc, dict) or set(doc) != TOP_KEYS:
        raise StandingError(f"{STANDING}: top-level keys are exactly {', '.join(sorted(TOP_KEYS))}")
    if doc["schema"] != SCHEMA:
        raise StandingError(f"{STANDING}: schema is {SCHEMA}")
    if not isinstance(doc["records"], list):
        raise StandingError(f"{STANDING}: /records is a list")
    for n, row in enumerate(doc["records"]):
        if not isinstance(row, dict) or set(row) != RECORD_KEYS:
            raise StandingError(
                f"{STANDING} /records/{n}: keys are exactly {', '.join(sorted(RECORD_KEYS))}"
            )
        for key in ("id", "artifact", "sha256", "standing", "what", "decision"):
            if not isinstance(row[key], str):
                raise StandingError(f"{STANDING} /records/{n}: {key} is a string")
        if not SHA256.fullmatch(row["sha256"]):
            raise StandingError(f"{STANDING} /records/{n}: sha256 is 64 lower-case hex characters")
        if row["standing"] not in ADVERSE:
            raise StandingError(
                f"{STANDING} /records/{n}: standing is one of {', '.join(ADVERSE)}; a file in "
                "good standing has no row"
            )
        artifact = row["artifact"]
        if artifact.startswith("/") or ".." in artifact.split("/") or artifact == STANDING:
            raise StandingError(f"{STANDING} /records/{n}: artifact is another file of the tree")
        if row["lapsed_by"] is not None and not (
            isinstance(row["lapsed_by"], str) and ENTRY.fullmatch(row["lapsed_by"])
        ):
            raise StandingError(f"{STANDING} /records/{n}: lapsed_by is null or a decision id")
        if type(row["issue"]) is not int:
            raise StandingError(f"{STANDING} /records/{n}: issue is an integer")
    return doc


def _sha256(path: Path) -> str | None:
    if path.is_symlink() or not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def applying(root: Path) -> list[dict[str, Any]]:
    """Rows whose bytes the tree still holds. Raises StandingError on an unreadable record."""
    return [r for r in load(root)["records"] if _sha256(root / r["artifact"]) == r["sha256"]]


def held(root: Path, artifact: str) -> Held | None:
    """Why `artifact` may not be printed from, or None. Raises StandingError, never guesses."""
    rows = applying(root)
    if not rows or artifact == STANDING:
        return None
    for row in rows:
        if row["artifact"] == artifact:
            return Held(row["id"], row["standing"], row["sha256"], row["decision"], None)
    path = root / artifact
    if path.is_symlink() or not path.is_file():
        return None
    data = path.read_bytes()
    for row in rows:
        if row["sha256"].encode("ascii") in data:
            return Held(row["id"], row["standing"], row["sha256"], row["decision"], row["artifact"])
    return None


def problems(
    root: Path,
    tracked: set[str] | None,
    decisions: set[str] | None,
    issues: set[int] | None,
    text_problems: Callable[[str], list[str]],
) -> list[str]:
    """Why the record cannot be relied on. Empty when every row is well formed and current."""
    try:
        doc = load(root)
    except StandingError as exc:
        return [str(exc)]
    found: list[str] = []
    for key in ("what", "what_it_is_not"):
        if not isinstance(doc[key], str) or not doc[key].strip():
            found.append(f"{STANDING}: /{key} is text")
        else:
            found += [f"{STANDING} /{key}: {p}" for p in text_problems(doc[key])]
    seen: set[str] = set()
    files: set[str] = set()
    for row in doc["records"]:
        where = f"{STANDING} /records {row['id']}"
        if not ID.fullmatch(row["id"]) or row["id"] in seen:
            found.append(f"{where}: an id is unique lower-case words joined by hyphens")
        seen.add(row["id"])
        if row["artifact"] in files:
            found.append(f"{where}: {row['artifact']} has another row; one row per file")
        files.add(row["artifact"])
        if not row["what"].strip():
            found.append(f"{where}: what is text")
        found += [f"{where}: {p}" for p in text_problems(row["what"])]
        if not ENTRY.fullmatch(row["decision"]) or (
            decisions is not None and row["decision"] not in decisions
        ):
            found.append(f"{where}: {row['decision']!r} is not an entry of DECISIONS.md")
        if issues is not None and row["issue"] not in issues:
            found.append(f"{where}: issue {row['issue']} is not a heading of ISSUES.md")
        if not row["artifact"].endswith(".json"):
            found.append(f"{where}: {row['artifact']} is not a JSON file")
        digest = _sha256(root / row["artifact"])
        lapsed = row["lapsed_by"]
        if digest == row["sha256"]:
            if tracked is not None and row["artifact"] not in tracked:
                found.append(f"{where}: {row['artifact']} is not tracked by git")
            if lapsed is not None:
                found.append(
                    f"{where}: said to have lapsed by {lapsed} while the tree still holds the "
                    f"bytes the row names; a standing does not lapse over the same bytes"
                )
        elif lapsed is None:
            found.append(
                f"{where}: the tree no longer holds the bytes the row names "
                f"({row['artifact']} is {'absent' if digest is None else 'other bytes'}); a "
                "standing lapses by a dated DECISIONS.md entry named in lapsed_by, which says "
                "whether the file was withdrawn, replaced or measured again, not by the file "
                "moving"
            )
        elif decisions is not None and lapsed not in decisions:
            found.append(f"{where}: lapsed_by {lapsed!r} is not an entry of DECISIONS.md")
    return found
