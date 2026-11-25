"""Answerability contract: a prompt withholds no engine input and declares its scalar target."""

from __future__ import annotations

import json

from contabench.generators.suite import _HIDDEN_FACT_KEYS, TARGETS_PT, generate_full_split


def _data_block(prompt: str) -> dict:
    line = next(ln for ln in prompt.splitlines() if ln.startswith("DADOS: "))
    return json.loads(line[len("DADOS: ") :])


def test_every_engine_input_is_in_the_prompt_and_the_target_is_declared() -> None:
    items, _ = generate_full_split("dev", n_per_family=40)
    assert {it.family for it in items} == set(TARGETS_PT) - {"AnchorA_cfc"}
    for it in items:
        data = _data_block(it.prompt_pt)
        missing = set(it.facts) - _HIDDEN_FACT_KEYS - set(data)
        assert not missing, f"{it.task_id} hides engine inputs: {sorted(missing)}"
        assert f"ALVO: {TARGETS_PT[it.family]}" in it.prompt_pt
        assert it.as_of.isoformat() in it.prompt_pt
        if it.rate_schedule is not None:
            assert data["tabela_aliquotas"]["tabela"] == it.rate_schedule.schedule_id


def test_prompts_do_not_leak_the_trap_or_the_gold() -> None:
    items, _ = generate_full_split("dev", n_per_family=40)
    for it in items:
        assert it.subtask not in it.prompt_pt, (
            f"{it.task_id} leaks its subtask label {it.subtask!r}"
        )
        assert it.difficulty not in it.prompt_pt
