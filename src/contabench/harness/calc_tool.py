"""Arm 2 tool: a `Decimal` calculator over a whitelisted arithmetic grammar.

This is not a Python sandbox and executes no code. An expression is read by the tokenizer and
the parser in this file and by nothing else: no `ast`, no interpreter grammar, so the same text
gets the same result or the same refusal code under every Python version (`DECISIONS.md` D072).
Numbers are read from the expression's own text, never through a binary float, so `0.1 + 0.2`
is `0.3`.

Grammar (ASCII only; space, tab, CR and LF separate tokens and mean nothing else):

    expr  := term (("+" | "-") term)*
    term  := unary (("*" | "/") unary)*
    unary := ("+" | "-")* atom
    atom  := NUMBER | NAME "(" [expr ("," expr)*] ")" | "(" expr ")"

NUMBER is ASCII digits with an optional fraction (`123`, `0.0925`; no exponent, no separator,
no leading or trailing dot). NAME must be one of `FUNCTIONS` and must be called. There are no
comments, no strings, no names, no powers and no comparisons.

Every refusal is a code from `ERROR_CODES`, decided in this order:

1. `too_long`: more than `MAX_EXPR_CHARS` characters.
2. `unsupported_syntax`: a character outside the alphabet above (`#`, a quote, `%`, `=`, a
   non-ASCII digit, ...), wherever it stands.
3. Reading left to right, the first of: `syntax_error` (the tokens do not form an expression),
   `unsupported_syntax` (a name that is not called, `**`, `//`, a comma outside a call) or
   `too_complex` (more than `MAX_NODES` operands and operators, or nesting deeper than
   `MAX_DEPTH`).
4. Evaluating left to right, the first of `bad_literal`, `unknown_function`, `bad_arguments`,
   `division_by_zero`, `overflow`.

The tool never guesses and never repairs.
"""

from __future__ import annotations

import re
from decimal import (
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
)
from typing import Any

CALC_VERSION = 2
MAX_EXPR_CHARS = 2000
MAX_NODES = 400
MAX_DEPTH = 32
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
_PLACES_RE = re.compile(r"[0-9]+", flags=re.ASCII)
# One token: blanks; a run that starts like a number (judged as a literal when it is evaluated,
# so `1e3`, `1_000`, `1.`, `.5` and `0x10` are one bad literal and not several tokens); a name;
# the two operators Python has and this grammar does not; a single operator or bracket.
_TOKEN_RE = re.compile(
    r"(?P<blank>[ \t\r\n]+)"
    r"|(?P<number>(?:[0-9]|\.[0-9])[0-9A-Za-z_.]*)"
    r"|(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
    r"|(?P<foreign>\*\*|//)"
    r"|(?P<op>[-+*/(),])",
    flags=re.ASCII,
)
_CTX = Context(
    prec=PRECISION,
    rounding=ROUND_HALF_EVEN,
    Emax=EXPONENT_LIMIT,
    Emin=-EXPONENT_LIMIT,
    traps=[DivisionByZero, InvalidOperation, Overflow],
)

Token = tuple[str, str]  # (kind, text); kind is "number", "name", "foreign", "op" or "end"
# A parsed expression, as nested tuples:
#   ("num", text) | ("pos", node) | ("neg", node) | ("chain", first, ((op, node), ...))
#   | ("call", name, args)
Node = tuple[Any, ...]


class CalcError(Exception):
    """Refusal with a code from `ERROR_CODES`."""

    def __init__(self, code: str) -> None:
        assert code in ERROR_CODES, code
        super().__init__(code)
        self.code = code


def tokenize(expr: str) -> list[Token]:
    """Tokens of the expression, ending with `("end", "")`; `unsupported_syntax` otherwise."""
    tokens: list[Token] = []
    pos = 0
    while pos < len(expr):
        m = _TOKEN_RE.match(expr, pos)
        if m is None:
            raise CalcError("unsupported_syntax")
        pos = m.end()
        kind = m.lastgroup or ""
        if kind != "blank":
            tokens.append((kind, m.group()))
    tokens.append(("end", ""))
    return tokens


class _Parser:
    """Recursive descent over the token list. Recursion happens at a bracket only, and brackets
    are capped by `MAX_DEPTH`: a chain of operators or signs of any length is a loop. The stack
    used is a few frames per bracket, far under the interpreter's limit, so that limit does not
    decide a refusal."""

    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.i = 0
        self.nodes = 0
        self.depth = 0

    def _peek(self) -> Token:
        return self.tokens[self.i]

    def _take(self) -> Token:
        token = self.tokens[self.i]
        self.i += 1
        return token

    def _count(self) -> None:
        self.nodes += 1
        if self.nodes > MAX_NODES:
            raise CalcError("too_complex")

    def _unexpected(self) -> CalcError:
        kind, text = self._peek()
        foreign = kind in ("name", "foreign") or (kind, text) == ("op", ",")
        return CalcError("unsupported_syntax" if foreign else "syntax_error")

    def parse(self) -> Node:
        node = self._chain(self._term, "+-")
        if self._peek()[0] != "end":
            raise self._unexpected()
        return node

    def _expr(self) -> Node:
        return self._chain(self._term, "+-")

    def _term(self) -> Node:
        return self._chain(self._unary, "*/")

    def _chain(self, operand: Any, ops: str) -> Node:
        first = operand()
        rest: list[tuple[str, Node]] = []
        while self._peek()[0] == "op" and self._peek()[1] in ops:
            op = self._take()[1]
            self._count()
            rest.append((op, operand()))
        return ("chain", first, tuple(rest)) if rest else first

    def _unary(self) -> Node:
        signed = negative = False
        while self._peek() in (("op", "+"), ("op", "-")):
            self._count()
            signed = True
            negative ^= self._take()[1] == "-"
        atom = self._atom()
        if not signed:
            return atom
        # A signed number stays a signed node, so `+2` and `--2` are never the bare digits a
        # rounding function asks for as its places.
        return ("neg", atom) if negative else ("pos", atom)

    def _atom(self) -> Node:
        kind, text = self._peek()
        if kind == "number":
            self._take()
            self._count()
            return ("num", text)
        if kind == "name":
            if self.tokens[self.i + 1] != ("op", "("):
                raise CalcError("unsupported_syntax")
            self.i += 2
            self._count()
            return ("call", text, self._bracketed(arguments=True))
        if (kind, text) == ("op", "("):
            self._take()
            return self._bracketed(arguments=False)[0]
        raise self._unexpected()

    def _bracketed(self, arguments: bool) -> tuple[Node, ...]:
        """What stands between an opened bracket and its `)`: one expression, or arguments."""
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise CalcError("too_complex")
        nodes: list[Node] = []
        if not (arguments and self._peek() == ("op", ")")):
            nodes.append(self._expr())
            while arguments and self._peek() == ("op", ","):
                self._take()
                nodes.append(self._expr())
        if self._peek() != ("op", ")"):
            raise self._unexpected()
        self._take()
        self.depth -= 1
        return tuple(nodes)


def _literal(text: str) -> Decimal:
    if _LITERAL_RE.fullmatch(text) is None or len(text.replace(".", "")) > MAX_LITERAL_DIGITS:
        raise CalcError("bad_literal")
    return Decimal(text)


def _places(node: Node) -> int:
    """Second argument of a rounding function: a bare run of ASCII digits, at most the limit."""
    if node[0] != "num" or _PLACES_RE.fullmatch(node[1]) is None or len(node[1]) > 4:
        raise CalcError("bad_arguments")
    places = int(node[1])
    if places > MAX_ROUND_PLACES:
        raise CalcError("bad_arguments")
    return places


def _call(name: str, args: tuple[Node, ...]) -> Decimal:
    if name not in FUNCTIONS:
        raise CalcError("unknown_function")
    if name in ("round_half_up", "round_half_even"):
        if len(args) != 2:
            raise CalcError("bad_arguments")
        value = _walk(args[0])
        quantum = Decimal(1).scaleb(-_places(args[1]))
        mode = ROUND_HALF_UP if name == "round_half_up" else ROUND_HALF_EVEN
        return value.quantize(quantum, rounding=mode, context=_CTX)
    if name == "abs":
        if len(args) != 1:
            raise CalcError("bad_arguments")
        return _CTX.abs(_walk(args[0]))
    if not args:
        raise CalcError("bad_arguments")
    values = [_walk(arg) for arg in args]
    return min(values) if name == "min" else max(values)


def _walk(node: Node) -> Decimal:
    kind = node[0]
    if kind == "num":
        return _literal(node[1])
    if kind == "pos":
        return _walk(node[1])
    if kind == "neg":
        return _CTX.minus(_walk(node[1]))
    if kind == "call":
        return _call(node[1], node[2])
    value = _walk(node[1])
    for op, operand in node[2]:
        right = _walk(operand)
        if op == "+":
            value = _CTX.add(value, right)
        elif op == "-":
            value = _CTX.subtract(value, right)
        elif op == "*":
            value = _CTX.multiply(value, right)
        else:
            value = _CTX.divide(value, right)
    return value


def compute(expr: str) -> Decimal:
    """Value of the expression, or `CalcError`. Deterministic: fixed precision, no float."""
    if len(expr) > MAX_EXPR_CHARS:
        raise CalcError("too_long")
    tree = _Parser(tokenize(expr)).parse()
    try:
        return _walk(tree)
    except DivisionByZero as exc:
        raise CalcError("division_by_zero") from exc
    except (Overflow, InvalidOperation) as exc:
        # 0/0 raises InvalidOperation; so does a quantize that needs more digits than the
        # precision.
        raise CalcError("overflow") from exc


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
        "max_depth": MAX_DEPTH,
        "max_literal_digits": MAX_LITERAL_DIGITS,
        "max_round_places": MAX_ROUND_PLACES,
        "precision": PRECISION,
        "exponent_limit": EXPONENT_LIMIT,
        "rounding": "ROUND_HALF_EVEN",
        "grammar": "own tokenizer and parser; no interpreter grammar",
    }
