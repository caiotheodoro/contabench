"""Arm 2 tool: a `Decimal` calculator over a whitelisted arithmetic grammar.

This is not a Python sandbox and executes no code. An expression is parsed with `ast` and walked
by hand; anything outside the grammar is refused. Numbers are read from the expression's own
text, never through a binary float, so `0.1 + 0.2` is `0.3`.

Grammar: decimal literals (`123`, `0.0925`; no exponent, sign as unary operator), `+ - * /`,
parentheses, and the functions in `FUNCTIONS`. No names, no powers, no comparisons, no strings.

Every refusal is a code from `ERROR_CODES`. The tool never guesses and never repairs.
"""

from __future__ import annotations

import ast
import re
import warnings
from decimal import (
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
)

CALC_VERSION = 1
MAX_EXPR_CHARS = 2000
MAX_NODES = 400
MAX_LITERAL_DIGITS = 40
MAX_ROUND_PLACES = 10
PRECISION = 50
EXPONENT_LIMIT = 60

FUNCTIONS: tuple[str, ...] = ("round_half_up", "round_half_even", "min", "max", "abs")
ERROR_CODES: tuple[str, ...] = (
    "too_long",
    "syntax_error",
    "too_complex",
    "unsupported_syntax",
    "bad_literal",
    "unknown_function",
    "bad_arguments",
    "division_by_zero",
    "overflow",
)

_LITERAL_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?", flags=re.ASCII)
_CTX = Context(
    prec=PRECISION,
    rounding=ROUND_HALF_EVEN,
    Emax=EXPONENT_LIMIT,
    Emin=-EXPONENT_LIMIT,
    traps=[DivisionByZero, InvalidOperation, Overflow],
)


class CalcError(Exception):
    """Refusal with a code from `ERROR_CODES`."""

    def __init__(self, code: str) -> None:
        assert code in ERROR_CODES, code
        super().__init__(code)
        self.code = code


def _literal(node: ast.Constant, source: str) -> Decimal:
    text = ast.get_source_segment(source, node)
    if (
        isinstance(node.value, bool)
        or not isinstance(node.value, int | float)
        or text is None
        or _LITERAL_RE.fullmatch(text) is None
        or len(text.replace(".", "")) > MAX_LITERAL_DIGITS
    ):
        raise CalcError("bad_literal")
    return Decimal(text)


def _places(node: ast.AST, source: str) -> int:
    if not isinstance(node, ast.Constant) or isinstance(node.value, bool):
        raise CalcError("bad_arguments")
    text = ast.get_source_segment(source, node)
    if not isinstance(node.value, int) or text is None or not (text.isascii() and text.isdigit()):
        raise CalcError("bad_arguments")
    if node.value > MAX_ROUND_PLACES:
        raise CalcError("bad_arguments")
    return node.value


def _call(node: ast.Call, source: str) -> Decimal:
    if not isinstance(node.func, ast.Name) or node.keywords:
        raise CalcError("unsupported_syntax")
    name = node.func.id
    if name not in FUNCTIONS:
        raise CalcError("unknown_function")
    if name in ("round_half_up", "round_half_even"):
        if len(node.args) != 2:
            raise CalcError("bad_arguments")
        value = _walk(node.args[0], source)
        quantum = Decimal(1).scaleb(-_places(node.args[1], source))
        mode = ROUND_HALF_UP if name == "round_half_up" else ROUND_HALF_EVEN
        return value.quantize(quantum, rounding=mode, context=_CTX)
    if name == "abs":
        if len(node.args) != 1:
            raise CalcError("bad_arguments")
        return _CTX.abs(_walk(node.args[0], source))
    if not node.args:
        raise CalcError("bad_arguments")
    values = [_walk(arg, source) for arg in node.args]
    return min(values) if name == "min" else max(values)


def _walk(node: ast.AST, source: str) -> Decimal:
    if isinstance(node, ast.Constant):
        return _literal(node, source)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd | ast.USub):
        value = _walk(node.operand, source)
        return value if isinstance(node.op, ast.UAdd) else _CTX.minus(value)
    if isinstance(node, ast.BinOp):
        left, right = _walk(node.left, source), _walk(node.right, source)
        if isinstance(node.op, ast.Add):
            return _CTX.add(left, right)
        if isinstance(node.op, ast.Sub):
            return _CTX.subtract(left, right)
        if isinstance(node.op, ast.Mult):
            return _CTX.multiply(left, right)
        if isinstance(node.op, ast.Div):
            return _CTX.divide(left, right)
        raise CalcError("unsupported_syntax")
    if isinstance(node, ast.Call):
        return _call(node, source)
    raise CalcError("unsupported_syntax")


def compute(expr: str) -> Decimal:
    """Value of the expression, or `CalcError`. Deterministic: fixed precision, no float."""
    if len(expr) > MAX_EXPR_CHARS:
        raise CalcError("too_long")
    source = expr.strip()
    try:
        # Python warns about some text it still parses (an invalid escape in a string, say). Under
        # `-W error` the warning becomes a SyntaxError and the refusal code would change with the
        # interpreter's flags; ignored here, the code is the same everywhere and nothing is printed.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(source, mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        raise CalcError("syntax_error") from exc
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise CalcError("too_complex")
    try:
        return _walk(tree.body, source)
    except DivisionByZero as exc:
        raise CalcError("division_by_zero") from exc
    except (Overflow, InvalidOperation) as exc:
        # 0/0 raises InvalidOperation; so does a quantize that needs more digits than the
        # precision.
        raise CalcError("overflow") from exc
    except RecursionError as exc:
        raise CalcError("too_complex") from exc


def render(value: Decimal) -> str:
    """Fixed-point text of a result, as the engine writes amounts: no exponent."""
    return format(value, "f")


def tool_result(expr: str) -> dict[str, object]:
    """Tool result as the model sees it: ok with `valor`, or not ok with `erro`."""
    try:
        return {"ok": True, "valor": render(compute(expr))}
    except CalcError as exc:
        return {"ok": False, "erro": exc.code}


def contract() -> dict[str, object]:
    """Constants a tool result depends on; part of the Arm 2 prompt identity."""
    return {
        "calc_version": CALC_VERSION,
        "functions": list(FUNCTIONS),
        "error_codes": list(ERROR_CODES),
        "max_expr_chars": MAX_EXPR_CHARS,
        "max_nodes": MAX_NODES,
        "max_literal_digits": MAX_LITERAL_DIGITS,
        "max_round_places": MAX_ROUND_PLACES,
        "precision": PRECISION,
        "exponent_limit": EXPONENT_LIMIT,
        "rounding": "ROUND_HALF_EVEN",
    }
