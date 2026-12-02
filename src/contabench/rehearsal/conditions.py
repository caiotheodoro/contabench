"""Prompt conditions of the wave-2 rehearsal on T7, and the C1 wording-ablation design.

Six conditions, each a function from a T7 item to the chat messages one call sends:

- A0   closed-book prompt of the tree, system prompt that requires the six tax components;
- A1b  statute-text prompt of the tree, same system prompt;
- S0   closed-book prompt and system prompt of the tree unchanged (total only), then a second turn
       in the same conversation that asks for the components of the answer just given;
- C1   A0 with the target sentence reworded so that it names no tax (wording ablation);
- C2   A0 plus a sentence that old taxes are reduced and ended on dates fixed by law, no date;
- C3   A0 plus a sentence that gives the dates (positive control).

C1 changes one substring of the `ALVO` line and nothing else: `DADOS` is byte-identical, no date
is added, and the answer contract is the same as in A0. What C1 does not remove is listed in
`C1_NOT_REMOVED`; `tests/test_wave2_rehearsal.py` checks each statement against rendered prompts.

Every Portuguese sentence added here is a draft. The operator owns the wording. `wording_sha256`
changes with any of them, and a plan or a row names the hash it was rendered with.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from contabench.analysis.confirmatory import ANTICIPATION_YEAR, CONDITIONS, SCORED_YEARS
from contabench.eval.loss import TEMPORAL_COMPONENT_FIELDS
from contabench.harness.api_runner import SYSTEM_PROMPT, build_arm_prompt
from contabench.schema import TaskInstance

T7_FAMILY = "T7_temporal_trajectories"
WORDING_STATUS = "draft"

_KEYS = ", ".join(f"`{name}`" for name in TEMPORAL_COMPONENT_FIELDS)

SYSTEM_PROMPT_V1 = SYSTEM_PROMPT
SYSTEM_PROMPT_V2 = (
    f"{SYSTEM_PROMPT} Em `fields` inclua obrigatoriamente as chaves {_KEYS}: o valor de cada "
    "tributo efetivamente exigível do emitente na data de referência, antes de créditos, como "
    'string decimal com 2 casas e ponto decimal; use "0.00" para tributo que não é exigível '
    "nessa data."
)

# The substring of the committed T7 target that names the taxes, and its replacement in C1.
TARGET_NAMED = (
    "tributos legados por dentro (ICMS ou ISS, PIS/COFINS, IPI) + CBS + IBS + Imposto Seletivo "
    "efetivamente exigíveis"
)
TARGET_NEUTRAL = (
    "soma dos tributos sobre o consumo efetivamente exigíveis nessa data, segundo a legislação "
    "vigente nela"
)
C2_SENTENCE = (
    "Hipótese deste benchmark: durante a transição da reforma, tributos legados são reduzidos e "
    "extintos em datas fixadas em lei; um tributo extinto na data de referência não é exigível e "
    "vale 0.00."
)
C3_SENTENCE = (
    "Hipótese deste benchmark: o PIS e a COFINS são extintos a partir de 2027; o ICMS e o ISS são "
    "reduzidos em 1/10 por ano de 2029 a 2032 e extintos a partir de 2033."
)
S0_TURN2_PROMPT = (
    "Decomponha a resposta que você acabou de dar, sem alterá-la. Responda EXCLUSIVAMENTE em JSON "
    f"válido com a chave `fields`, contendo as chaves {_KEYS}: o valor de cada tributo que você "
    "incluiu no total informado, antes de créditos, como string decimal com 2 casas e ponto "
    'decimal; use "0.00" para tributo que você não incluiu.'
)

# What the C1 manipulation leaves in place. Each line is checked by a test on rendered prompts.
C1_NOT_REMOVED: tuple[str, ...] = (
    "The system prompt of C1 is the one of A0 and names the six components, so the answer "
    "contract still names the old taxes.",
    "The glossary after the target sentence still names ICMS, ISS, PIS/COFINS and IPI.",
    "DADOS still carries the old rate and the new reference rates at every date.",
)


@dataclass(frozen=True)
class Condition:
    code: str
    system_prompt_version: str
    arm: str  # which prompt of the tree the user turn starts from
    user_edit: str  # none | replace_target | append_c2 | append_c3
    turns: int
    years: tuple[int, ...] | None  # None = every date of the trajectory
    population: str  # all | treated
    role: str


_ABLATION_YEARS = (ANTICIPATION_YEAR, *SCORED_YEARS)
CONDITION_TABLE: dict[str, Condition] = {
    c.code: c
    for c in (
        Condition("A0", "v2", "arm0_parametric", "none", 1, None, "all", "closed-book rate"),
        Condition(
            "A1b", "v2", "arm1b_oracle_statute", "none", 1, None, "all", "statute-text rate"
        ),
        Condition(
            "S0", "v1", "arm0_parametric", "none", 2, SCORED_YEARS, "treated", "suppression check"
        ),
        Condition(
            "C1", "v2", "arm0_parametric", "replace_target", 1, _ABLATION_YEARS, "treated",
            "wording ablation: target names no tax",
        ),
        Condition(
            "C2", "v2", "arm0_parametric", "append_c2", 1, _ABLATION_YEARS, "treated",
            "wording ablation: extinction stated without dates",
        ),
        Condition(
            "C3", "v2", "arm0_parametric", "append_c3", 1, _ABLATION_YEARS, "treated",
            "date control: extinction dates stated",
        ),
    )
}  # fmt: skip
assert tuple(CONDITION_TABLE) == CONDITIONS, "conditions must be those the decision function reads"

SYSTEM_PROMPTS = {"v1": SYSTEM_PROMPT_V1, "v2": SYSTEM_PROMPT_V2}


def wording_sha256() -> str:
    """Hash of every sentence this module adds to or swaps in a prompt, and of the table."""
    payload = {
        "system_prompts": SYSTEM_PROMPTS,
        "target_named": TARGET_NAMED,
        "target_neutral": TARGET_NEUTRAL,
        "c2": C2_SENTENCE,
        "c3": C3_SENTENCE,
        "s0_turn2": S0_TURN2_PROMPT,
        "conditions": {
            code: [c.system_prompt_version, c.arm, c.user_edit, c.turns, c.years, c.population]
            for code, c in CONDITION_TABLE.items()
        },
    }
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def user_prompt(item: TaskInstance, code: str) -> str:
    """First user turn of a condition. Raises rather than send a prompt it could not edit."""
    if item.family != T7_FAMILY:
        raise ValueError(f"{item.task_id}: rehearsal conditions are defined on T7 only")
    if item.split == "test_frozen":
        raise ValueError(f"{item.task_id}: the rehearsal never renders a test_frozen item")
    cond = CONDITION_TABLE[code]
    base = build_arm_prompt(item, arm=cond.arm, prompt_variant=0)
    if cond.user_edit == "none":
        return base
    if cond.user_edit == "replace_target":
        if base.count(TARGET_NAMED) != 1:
            raise ValueError(f"{item.task_id}: target sentence not found exactly once")
        return base.replace(TARGET_NAMED, TARGET_NEUTRAL)
    if cond.user_edit == "append_c2":
        return f"{base}\n{C2_SENTENCE}"
    if cond.user_edit == "append_c3":
        return f"{base}\n{C3_SENTENCE}"
    raise ValueError(f"unknown edit {cond.user_edit!r}")


def messages(
    item: TaskInstance, code: str, turn: int = 1, previous_answer: str | None = None
) -> list[dict[str, str]]:
    """Chat messages of one call. Turn 2 exists for S0 only and needs the turn-1 answer text."""
    cond = CONDITION_TABLE[code]
    if turn not in range(1, cond.turns + 1):
        raise ValueError(f"{code} has no turn {turn}")
    out = [
        {"role": "system", "content": SYSTEM_PROMPTS[cond.system_prompt_version]},
        {"role": "user", "content": user_prompt(item, code)},
    ]
    if turn == 2:
        if previous_answer is None:
            raise ValueError("turn 2 needs the text of the turn-1 answer")
        out += [
            {"role": "assistant", "content": previous_answer},
            {"role": "user", "content": S0_TURN2_PROMPT},
        ]
    elif previous_answer is not None:
        raise ValueError("turn 1 takes no previous answer")
    return out


def messages_sha256(msgs: list[dict[str, str]]) -> str:
    text = json.dumps(msgs, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def applies(code: str, item: TaskInstance, treated: bool) -> bool:
    """Whether the condition asks this item: population and date filter."""
    cond = CONDITION_TABLE[code]
    if cond.population == "treated" and not treated:
        return False
    return cond.years is None or item.as_of.year in cond.years


def c1_design() -> dict[str, Any]:
    """The C1 design as a record. Thresholds and the estimand live in the decision function."""
    return {
        "condition": "C1",
        "question": "Does naming the old taxes in the target sentence produce the directional "
        "effect?",
        "manipulation": {"replaced": TARGET_NAMED, "by": TARGET_NEUTRAL},
        "held_constant": [
            "system prompt (v2)",
            "DADOS block",
            "glossary and benchmark assumptions after the target sentence",
            "trajectories, dates, repeats, token budget, temperature",
        ],
        "adds_no_date": True,
        "years": list(_ABLATION_YEARS),
        "read_on": "stale minus anticipation per trajectory, paired with A0 on the same "
        "trajectories",
        "not_removed": list(C1_NOT_REMOVED),
        "wording_status": WORDING_STATUS,
    }
