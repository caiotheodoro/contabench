"""Arm 2 protocol: a bounded conversation in which the model may ask for arithmetic.

One item is one conversation. Every assistant message must be exactly one JSON object, either a
calculator request `{"tool": "calc", "expr": "..."}` or the final answer of every other arm.
The harness answers a request with the result of `calc_tool.tool_result` and nothing else. It
never copies a tool result into the answer, never retries a turn and never repairs a message:
the answer scored is the one the model wrote.

Budgets are matched to the single-call arms (`PRE-REGISTRATION.md` §4): `max_tokens` is the
completion budget of the whole conversation, so each turn is offered what the earlier turns
left. A conversation that ends without a valid final answer is a parse failure, with the reason
kept in the trace.

`chat` is any function `(messages, max_tokens) -> (text, meta)`. `meta["completion_tokens"]`
must be an integer: without it the budget cannot be enforced, and the run stops instead of
scoring an answer collected under an unknown budget.

The count is the provider's and is not recounted here. Each turn records the reasoning count
the provider gave, if any, and the flags of `token_accounting.TOKEN_FLAGS` that its report
raises; they change no budget and no status (`DECISIONS.md` D077).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from contabench.harness import calc_tool, strict_json
from contabench.harness.token_accounting import TOKEN_FLAGS, token_count, token_flags

TOOL_LOOP_VERSION = 3
MAX_TOOL_CALLS = 8

STATUSES: tuple[str, ...] = (
    "answered",
    "unparseable",
    "bad_tool_request",
    "tool_budget_exceeded",
    "token_budget_exhausted",
)

ARM2_SYSTEM_PROMPT = (
    "Você é um auditor fiscal brasileiro rigoroso. Cada mensagem sua deve ser EXCLUSIVAMENTE um "
    "objeto JSON válido, em uma de duas formas.\n"
    '(1) Pedido de cálculo: {"tool": "calc", "expr": "<expressão>"}, somente com essas duas '
    "chaves. A expressão aceita números decimais com ponto (sem expoente), os operadores + - * /, "
    "parênteses e as funções round_half_up(x, casas), round_half_even(x, casas), min(...), "
    "max(...) e abs(x). O resultado chega na mensagem seguinte como "
    '{"ok": true, "valor": "<número>"} ou {"ok": false, "erro": "<código>"}. '
    f"São aceitos no máximo {MAX_TOOL_CALLS} pedidos de cálculo por caso. A calculadora só faz "
    "aritmética: não consulta legislação e não conhece o caso.\n"
    "(2) Resposta final: objeto JSON com as chaves `primary_tax_brl` (string decimal com 2 "
    "casas), `cited_rule_ids` (lista de strings), `confidence` (float 0..1), `abstain` (bool) e "
    "`fields` (objeto opcional).\n"
    "Qualquer mensagem fora desses dois formatos, ou um pedido além do limite, encerra o caso "
    "como resposta inválida."
)
TOOL_RESULT_PREFIX = "RESULTADO DA CALCULADORA: "

Message = dict[str, str]
ChatFn = Callable[[list[Message], int], tuple[str, dict[str, Any]]]

_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*\})\s*```", flags=re.DOTALL)


class ArmHarnessError(RuntimeError):
    """The harness could not run the protocol. Never scored as a model answer."""


def contract() -> dict[str, Any]:
    """Everything besides the user prompt that decides what a conversation can contain."""
    return {
        "tool_loop_version": TOOL_LOOP_VERSION,
        "max_tool_calls": MAX_TOOL_CALLS,
        "system_prompt_sha256": hashlib.sha256(ARM2_SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
        "tool_result_prefix": TOOL_RESULT_PREFIX,
        "token_budget": "one completion budget per conversation",
        "token_count": "provider-reported completion_tokens, not recounted",
        "token_flags": list(TOKEN_FLAGS),
        "calc": calc_tool.contract(),
    }


def conversation_sha256(user_prompt: str) -> str:
    """Identity of one Arm 2 item: system prompt, user prompt and the tool contract."""
    blob = json.dumps(
        {"system": ARM2_SYSTEM_PROMPT, "user": user_prompt, "contract": contract()},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def render_tool_result(result: dict[str, object]) -> str:
    return TOOL_RESULT_PREFIX + json.dumps(result, sort_keys=True)


def _json_object(text: str) -> dict[str, Any] | None:
    """The message as a JSON object, bare or in one ```json fence; None for anything else.

    A key written twice, `NaN` and the infinities are refused (`strict_json`), so a request
    with two expressions is not a request.
    """
    cleaned = text.strip()
    m = _FENCE_RE.fullmatch(cleaned)
    try:
        obj = strict_json.loads(m.group(1) if m else cleaned)
    except (ValueError, RecursionError):  # JSONDecodeError is a ValueError
        return None
    return obj if isinstance(obj, dict) else None


def classify_turn(text: str) -> tuple[str, str | None]:
    """`("tool", expr)`, `("bad_tool_request", None)` or `("final", None)`.

    A JSON object with a `tool` key is a request and nothing else: it needs exactly the keys
    `tool` and `expr`, the tool `calc` and a string expression. Everything without a `tool` key,
    JSON or not, is left to the strict answer parser.
    """
    obj = _json_object(text)
    if obj is None or "tool" not in obj:
        return "final", None
    if set(obj) != {"tool", "expr"} or obj["tool"] != "calc" or not isinstance(obj["expr"], str):
        return "bad_tool_request", None
    return "tool", obj["expr"]


@dataclass(frozen=True)
class Turn:
    """One assistant message, what it was offered, what it used and what the tool said."""

    assistant: str
    max_tokens: int
    completion_tokens: int
    tool_result: dict[str, object] | None
    reasoning_tokens: int | None = None

    @property
    def token_flags(self) -> list[str]:
        return token_flags(
            self.assistant, self.max_tokens, self.completion_tokens, self.reasoning_tokens
        )

    def record(self) -> dict[str, Any]:
        return {
            "assistant": self.assistant,
            "max_tokens": self.max_tokens,
            "completion_tokens": self.completion_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "token_flags": self.token_flags,
            "tool_result": self.tool_result,
        }


@dataclass(frozen=True)
class Conversation:
    """Outcome of one item. `final_text` is the last assistant message, whatever it was."""

    status: str
    turns: tuple[Turn, ...]
    metas: tuple[dict[str, Any], ...]

    @property
    def final_text(self) -> str:
        return self.turns[-1].assistant if self.turns else ""

    @property
    def n_tool_calls(self) -> int:
        return sum(1 for t in self.turns if t.tool_result is not None)

    @property
    def n_tool_errors(self) -> int:
        return sum(1 for t in self.turns if t.tool_result is not None and not t.tool_result["ok"])

    def record(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "n_turns": len(self.turns),
            "n_tool_calls": self.n_tool_calls,
            "n_tool_errors": self.n_tool_errors,
            "completion_tokens": sum(t.completion_tokens for t in self.turns),
            "token_flags": {
                flag: sum(flag in t.token_flags for t in self.turns) for flag in TOKEN_FLAGS
            },
            "turns": [t.record() for t in self.turns],
        }


def run_conversation(
    user_prompt: str,
    chat: ChatFn,
    max_tokens: int,
    is_valid_final: Callable[[str], bool],
) -> Conversation:
    """Run one item to its end. `is_valid_final` is the strict answer parser's verdict."""
    messages: list[Message] = [
        {"role": "system", "content": ARM2_SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    turns: list[Turn] = []
    metas: list[dict[str, Any]] = []
    remaining = max_tokens
    calls = 0
    while True:
        if remaining <= 0:
            return Conversation("token_budget_exhausted", tuple(turns), tuple(metas))
        text, meta = chat([dict(m) for m in messages], remaining)
        used = meta.get("completion_tokens")
        if isinstance(used, bool) or not isinstance(used, int) or used < 0:
            raise ArmHarnessError(
                "arm2_code_tool: the call reported no completion_tokens, so the conversation "
                "budget cannot be enforced"
            )
        offered, remaining = remaining, remaining - used
        reasoning = token_count(meta.get("reasoning_tokens"))
        metas.append(meta)
        kind, expr = classify_turn(text)
        if kind == "tool" and calls < MAX_TOOL_CALLS:
            calls += 1
            result = calc_tool.tool_result(expr or "")
            turns.append(Turn(text, offered, used, result, reasoning))
            messages.append({"role": "assistant", "content": text})
            messages.append({"role": "user", "content": render_tool_result(result)})
            continue
        turns.append(Turn(text, offered, used, None, reasoning))
        if kind == "tool":
            status = "tool_budget_exceeded"
        elif kind == "bad_tool_request":
            status = "bad_tool_request"
        else:
            status = "answered" if is_valid_final(text) else "unparseable"
        return Conversation(status, tuple(turns), tuple(metas))


def replay_conversation(
    user_prompt: str,
    recorded: dict[str, Any],
    max_tokens: int,
    is_valid_final: Callable[[str], bool],
) -> Conversation:
    """Re-run a recorded conversation with the assistant messages it holds; no model is called.

    The tool results are recomputed, so a calculator that changed since the record was written
    produces a different conversation. A record with fewer turns than the protocol asks for
    raises `ArmHarnessError`.
    """
    script = list(recorded["turns"])

    def chat(messages: list[Message], offered: int) -> tuple[str, dict[str, Any]]:
        if not script:
            raise ArmHarnessError("recorded conversation ends before the protocol does")
        turn = script.pop(0)
        return turn["assistant"], {
            "completion_tokens": turn["completion_tokens"],
            "reasoning_tokens": turn["reasoning_tokens"],
        }

    out = run_conversation(user_prompt, chat, max_tokens, is_valid_final)
    if script:
        raise ArmHarnessError("recorded conversation has turns after the protocol ended")
    return out
