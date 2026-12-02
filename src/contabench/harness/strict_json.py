"""Strict reading of a model's JSON: what the parser refuses instead of choosing for the model.

`json.loads` alone makes three choices nobody asked the model about: of two values written
under one key it keeps the last, it reads the bare words `NaN` and `Infinity` (not JSON) as
numbers, and `Decimal` then accepts digit separators, exponents, padding and non-ASCII digits
in an amount. Each is refused here, so a message that needs one of those choices is unparsed
(Guard G-e, `DECISIONS.md` D067). Nothing is repaired.

A fourth choice is the binary float: `json.loads` turns the number `12345678901234567.89` into
the nearest double, which prints as another amount. `loads(text, exact_numbers=True)` keeps
every number with a fraction or an exponent as the `Decimal` of its own text, and the answer
parser reads a numeric amount from there (`DECISIONS.md` D072).
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any

# An amount written as text: optional sign, ASCII digits, optional fraction. No exponent, no
# digit separator, no surrounding space, no currency sign, no comma.
PLAIN_DECIMAL_RE = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?", flags=re.ASCII)


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"key written twice: {key!r}")
        out[key] = value
    return out


def _no_constant(name: str) -> Any:
    raise ValueError(f"{name} is not JSON")


def loads(text: str, exact_numbers: bool = False) -> Any:
    """`json.loads` that raises `ValueError` on a repeated key and on NaN or an infinity.

    With `exact_numbers`, a number written with a fraction or an exponent is the `Decimal` of
    its text instead of a float; integers are exact either way.
    """
    if exact_numbers:
        return json.loads(
            text, object_pairs_hook=_unique, parse_constant=_no_constant, parse_float=Decimal
        )
    return json.loads(text, object_pairs_hook=_unique, parse_constant=_no_constant)


def amount(value: Any) -> Decimal:
    """An amount as written: a plain decimal string or a finite JSON number; else `ValueError`."""
    if isinstance(value, str):
        if PLAIN_DECIMAL_RE.fullmatch(value) is None:
            raise ValueError("amount is not a plain decimal")
        return Decimal(value)
    if isinstance(value, bool) or not isinstance(value, int | float | Decimal):
        raise ValueError("amount must be a decimal string or a JSON number")
    out = value if isinstance(value, Decimal) else Decimal(str(value))
    if not out.is_finite():
        raise ValueError("amount is not finite")
    return out


def string_list(value: Any) -> list[str]:
    """Absent or null gives []; a list of strings is kept; anything else raises `ValueError`."""
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise ValueError("expected a list of strings")
    return list(value)


def object_or_empty(value: Any) -> dict[str, Any]:
    """Absent or null gives {}; an object is kept; anything else raises `ValueError`."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError("expected an object")
    return value
