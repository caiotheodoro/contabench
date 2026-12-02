"""What a provider says a call used, read as written, and what that report cannot be trusted for.

The Arm 2 conversation budget is charged from the `completion_tokens` a provider reports
(`harness/tool_loop.py`). The harness has no tokenizer of the model, so it cannot recount. It
can read the report strictly and write down every report that is inconsistent with itself or
that leaves open whether reasoning tokens are inside the count. A flag never changes a score,
a budget or a status; it is counted per run in `arm_checks.arm_accounting`, so a reader sees
how much of a budget rests on figures nobody checked (`DECISIONS.md` D072).
"""

from __future__ import annotations

import math
from typing import Any

# In the order they are tested. A turn may carry several.
TOKEN_FLAGS: tuple[str, ...] = (
    # The provider counts more completion tokens than the `max_tokens` it was sent.
    "completion_exceeds_offer",
    # Text came back and the provider counts zero completion tokens for it.
    "zero_completion_for_text",
    # No reasoning count: the completion count may or may not include reasoning.
    "reasoning_unreported",
    # More reasoning tokens than completion tokens: reasoning is outside the charged count.
    "reasoning_exceeds_completion",
)


def token_count(value: Any) -> int | None:
    """A token count as written: a JSON integer that is not negative; anything else is None."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def read_provider_usage(body: Any) -> dict[str, Any]:
    """The usage figures of a chat-completion body, each as the provider wrote it or None.

    A count that is a string, a float, a boolean or negative is None, and so is a count under
    a `usage` or `completion_tokens_details` that is not an object. The list cost is kept when
    it is a finite number that is not negative. Nothing is converted and nothing is summed.
    """
    usage = _object(_object(body).get("usage"))
    cost = _object(usage.get("opencode")).get("list_cost")
    cost_ok = (
        not isinstance(cost, bool)
        and isinstance(cost, int | float)
        and math.isfinite(cost)
        and cost >= 0
    )
    return {
        "prompt_tokens": token_count(usage.get("prompt_tokens")),
        "completion_tokens": token_count(usage.get("completion_tokens")),
        "reasoning_tokens": token_count(
            _object(usage.get("completion_tokens_details")).get("reasoning_tokens")
        ),
        "list_cost_usd": cost if cost_ok else None,
    }


def token_flags(
    text: str, offered: int, completion_tokens: int, reasoning_tokens: Any
) -> list[str]:
    """Flags of `TOKEN_FLAGS` for one answered call, in that order."""
    reasoning = token_count(reasoning_tokens)
    held = {
        "completion_exceeds_offer": completion_tokens > offered,
        "zero_completion_for_text": completion_tokens == 0 and text != "",
        "reasoning_unreported": reasoning is None,
        "reasoning_exceeds_completion": reasoning is not None and reasoning > completion_tokens,
    }
    return [flag for flag in TOKEN_FLAGS if held[flag]]
