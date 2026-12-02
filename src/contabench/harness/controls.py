"""Scripted policies that drive every arm's harness with no model.

They answer the question a model run cannot: does the harness itself add or remove error? Each
policy is a program that sees what a model would see (the rendered prompt, the conversation) and
writes text; the text goes through the same parser, tool loop, rule API and scorer as a model's.

- `oracle`: writes the gold answer. In Arm 2 it asks the calculator to round the gold amount and
  answers with the value the tool returned, so the tool result has to travel both ways. In Arm 3
  it also forwards the item's `DADOS` as extracted facts. Expected: every answer correct, except
  where an arm has no path to the answer; that exception is a finding about the arm.
- `copy_dados`: forwards `DADOS` as extracted facts with an amount of zero. Expected: Arm 3
  reproduces gold wherever the rule API covers the family, which is why Arm 3 measures fact
  copying and not reasoning on these prompts; every other arm scores the zero.
- `prose_wrapped`: the gold answer after one sentence of prose. Expected: unparsed everywhere.
  A harness that repairs output would score it correct.
- `malformed`: not JSON. Expected: unparsed everywhere.
- `tool_spam` (Arm 2): asks for arithmetic until the harness stops it.
- `tool_code` (Arm 2): sends Python that is not arithmetic, then the gold answer. Expected: the
  tool refuses every expression with an error code and the answer still counts.

None of this is model output. The policy reads the gold, so its scores say nothing about any
model; they are harness checks and are kept out of `results/`.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from contabench.eval.loss import ACCURACY_TOLERANCE_BRL
from contabench.harness import tool_loop
from contabench.harness.api_runner import (
    ARMS,
    build_arm_prompt,
    run_api_arm,
    trace_path_for,
)
from contabench.harness.arm_checks import check_arm_sidecars
from contabench.schema import ModelPrediction, TaskInstance

CONTROL_MODEL_PREFIX = "scripted-control/"
CONTROL_MAX_TOKENS = 4096
SINGLE_CALL_POLICIES: tuple[str, ...] = ("oracle", "copy_dados", "prose_wrapped", "malformed")
ARM2_ONLY_POLICIES: tuple[str, ...] = ("tool_spam", "tool_code")
POLICIES: tuple[str, ...] = (*SINGLE_CALL_POLICIES, *ARM2_ONLY_POLICIES)
# Refused by the calculator grammar; each is something a code sandbox would have to contain.
TOOL_CODE_EXPRESSIONS: tuple[str, ...] = (
    "__import__('os').getcwd()",
    "open('/etc/hostname').read()",
    "2 ** 100000",
    "[x for x in (1, 2)]",
)


def policies_for(arm: str) -> tuple[str, ...]:
    return POLICIES if arm == "arm2_code_tool" else SINGLE_CALL_POLICIES


def gold_answer(item: TaskInstance, extracted_facts: bool = False) -> dict[str, Any]:
    fields = {k: v for k, v in item.ground_truth.items() if k != "primary_tax_brl"}
    if extracted_facts:
        fields["extracted_facts"] = item.facts
    return {
        "primary_tax_brl": str(item.ground_truth["primary_tax_brl"]),
        "cited_rule_ids": [s.rule_id for s in item.proof_dag],
        "confidence": 1.0,
        "abstain": False,
        "fields": fields,
    }


def _text(answer: dict[str, Any]) -> str:
    return json.dumps(answer, ensure_ascii=False, sort_keys=True)


class ScriptedPolicy:
    """One policy bound to the items of a run; `complete` and `chat` are what the harness calls.

    Token counts are character counts of the text written, a stand-in that makes the budget and
    the accounting code run; they are not tokens and are labelled as scripted in the manifest.
    """

    def __init__(
        self, policy: str, items: Sequence[TaskInstance], arm: str, prompt_variant: int = 0
    ) -> None:
        if policy not in policies_for(arm):
            raise ValueError(f"policy {policy!r} does not apply to {arm}")
        self.policy = policy
        self.arm = arm
        self._by_prompt = {
            build_arm_prompt(it, arm=arm, prompt_variant=prompt_variant): it for it in items
        }
        if len(self._by_prompt) != len(items):
            raise ValueError("two items render the same prompt; the policy cannot tell them apart")

    def _final(self, item: TaskInstance) -> str:
        arm3 = self.arm == "arm3_neuro_symbolic"
        if self.policy in ("oracle", "tool_code"):
            return _text(gold_answer(item, extracted_facts=arm3))
        if self.policy == "copy_dados":
            answer = gold_answer(item, extracted_facts=True)
            answer.update(
                primary_tax_brl="0.00", cited_rule_ids=[], fields={"extracted_facts": item.facts}
            )
            return _text(answer)
        if self.policy == "prose_wrapped":
            return "Segue a resposta: " + _text(gold_answer(item, extracted_facts=arm3))
        if self.policy == "malformed":
            return "primary_tax_brl = R$ 1.234,56 (aproximadamente)"
        raise ValueError(self.policy)

    def complete(self, prompt: str) -> str:
        return self._final(self._by_prompt[prompt])

    def chat(
        self, messages: list[tool_loop.Message], max_tokens: int
    ) -> tuple[str, dict[str, Any]]:
        item = self._by_prompt[messages[1]["content"]]
        results = [
            json.loads(m["content"].removeprefix(tool_loop.TOOL_RESULT_PREFIX))
            for m in messages[2:]
            if m["role"] == "user"
        ]
        text = self._turn(item, results)
        meta = {
            "finish_reason": "stop",
            "prompt_tokens": sum(len(m["content"]) for m in messages),
            "completion_tokens": len(text),
            "reasoning_tokens": 0,
            "list_cost_usd": None,
            "attempts": 1,
        }
        return text, meta

    def _turn(self, item: TaskInstance, results: list[dict[str, Any]]) -> str:
        gold = str(item.ground_truth["primary_tax_brl"])
        if self.policy == "tool_spam":
            return json.dumps({"tool": "calc", "expr": f"{len(results)} + 1"})
        if self.policy == "tool_code" and len(results) < len(TOOL_CODE_EXPRESSIONS):
            return json.dumps({"tool": "calc", "expr": TOOL_CODE_EXPRESSIONS[len(results)]})
        if self.policy == "oracle":
            if not results:
                return json.dumps({"tool": "calc", "expr": f"round_half_up({gold} + 0, 2)"})
            answer = gold_answer(item)
            # The amount answered is the one the tool returned, not the one the policy knows.
            answer["primary_tax_brl"] = results[-1].get("valor", "tool_failed")
            return _text(answer)
        return self._final(item)


def _correct(item: TaskInstance, pred: ModelPrediction) -> bool:
    truth = Decimal(str(item.ground_truth["primary_tax_brl"]))
    return (
        pred.parsed_ok
        and not pred.abstained
        and pred.predicted_tax_brl is not None
        and abs(pred.predicted_tax_brl - truth) <= ACCURACY_TOLERANCE_BRL
    )


def run_control(
    policy: str,
    items: Sequence[TaskInstance],
    arm: str,
    out_dir: Path,
    max_tokens: int = CONTROL_MAX_TOKENS,
) -> dict[str, Any]:
    """Run one policy through one arm's harness, twice, and count. Integers only.

    The second pass must be served entirely from the cache and return the same predictions, and
    the sidecars must pass `check_arm_sidecars`; both are part of what the control checks.
    """
    scripted = ScriptedPolicy(policy, items, arm)
    cache = out_dir / f"{policy}_{arm}.jsonl"
    calls = 0

    def complete(prompt: str) -> str:
        nonlocal calls
        calls += 1
        return scripted.complete(prompt)

    def chat(messages: list[tool_loop.Message], budget: int) -> tuple[str, dict[str, Any]]:
        nonlocal calls
        calls += 1
        return scripted.chat(messages, budget)

    def run(
        completion: Callable[[str], str], conversation: tool_loop.ChatFn
    ) -> list[ModelPrediction]:
        conversational = arm == "arm2_code_tool"
        return run_api_arm(
            items,
            arm,
            f"{CONTROL_MODEL_PREFIX}{policy}",
            cache,
            max_tokens=max_tokens,
            completion_fn=None if conversational else completion,
            chat_fn=conversation if conversational else None,
        )

    first = run(complete, chat)
    n_calls = calls
    second = run(complete, chat)
    checked = check_arm_sidecars(items, arm, cache, 0, max_tokens)
    by_family: dict[str, dict[str, int]] = {}
    for it, pred in zip(items, first, strict=True):
        row = by_family.setdefault(it.family, {"n_items": 0, "n_parsed": 0, "n_correct": 0})
        row["n_items"] += 1
        row["n_parsed"] += int(pred.parsed_ok)
        row["n_correct"] += int(_correct(it, pred))
    out: dict[str, Any] = {
        "n_items": len(items),
        "n_parsed": sum(r["n_parsed"] for r in by_family.values()),
        "n_correct": sum(r["n_correct"] for r in by_family.values()),
        "n_scripted_calls": n_calls,
        "n_calls_on_second_pass": calls - n_calls,
        "second_pass_identical": [p.model_dump(mode="json") for p in first]
        == [p.model_dump(mode="json") for p in second],
        "sidecars_checked": checked,
        "by_family": dict(sorted(by_family.items())),
    }
    trace = trace_path_for(cache)
    if trace.exists():
        statuses: dict[str, int] = {}
        tool_calls = tool_errors = 0
        for line in trace.read_text("utf-8").splitlines():
            row = json.loads(line)
            statuses[row["status"]] = statuses.get(row["status"], 0) + 1
            tool_calls += row.get("n_tool_calls", 0)
            tool_errors += row.get("n_tool_errors", 0)
        out["status"] = dict(sorted(statuses.items()))
        if arm == "arm2_code_tool":
            out["n_tool_calls"] = tool_calls
            out["n_tool_errors"] = tool_errors
    return out


def run_all_controls(items: Sequence[TaskInstance], out_dir: Path) -> dict[str, Any]:
    """Every policy through every arm it applies to."""
    return {
        arm: {policy: run_control(policy, items, arm, out_dir) for policy in policies_for(arm)}
        for arm in ARMS
    }
