"""Call counts, token estimates and the NG9 reading for the wave-2 rehearsal. Decimal money.

Tokens per call are not known for a model that has never been called. Two readings are given and
neither is a forecast:

- `measured_elsewhere`: the smallest and largest per-run mean of T7 calls in usage sidecars the
  caller points at (the withdrawn pilot's low-cost models). Reasoning use differs by model.
- `ceiling`: completion tokens at the record's `max_tokens` on every call, the most a provider
  can bill for output. Prompt tokens have no ceiling here; the largest measured value is used.

Second turns (S0 turn 2) have no measurement: their tokens are reported as unknown in the first
reading and at the ceiling in the second. A cost is computed only for a model with a recorded
price. NG9 is read on the ceiling: a budget that covers it covers the run.
"""

from __future__ import annotations

import json
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from typing import Any

from contabench.rehearsal.config import MIN_FRONTIER_MODELS, ModelRecord, Wave2Config

MTOK = Decimal(1_000_000)
CENT = Decimal("0.01")

NG9_WORDING: dict[str, str] = {
    "not_evaluable": (
        "NG9 cannot be read: {reason}. No frontier-model call is sent until it can be."
    ),
    "fired": (
        "NG9 fired: the recorded budget does not cover two frontier models at the ceiling of the "
        "staged plan. The work stops after wave 1 and the engine and receipts are published as a "
        "technical report."
    ),
    "not_fired": (
        "NG9 did not fire: the recorded budget covers every recorded model at the ceiling of the "
        "staged plan."
    ),
}


def token_profile(usage_files: list[Path], t7_marker: str = "_TRAJ_") -> dict[str, Any]:
    """Per-run mean prompt and completion tokens of T7 calls, by arm, from usage sidecars.

    The arm is read from the file name (`arm0_parametric`, `arm1b_oracle_statute`). Rows without
    integer token counts are skipped and counted.
    """
    runs: dict[str, list[dict[str, Any]]] = {"arm0_parametric": [], "arm1b_oracle_statute": []}
    skipped = 0
    for path in sorted(usage_files):
        arm = next((a for a in runs if a in path.name), None)
        if arm is None:
            continue
        prompt: list[int] = []
        completion: list[int] = []
        length = 0
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if t7_marker not in str(row.get("task_id", "")):
                continue
            p, c = row.get("prompt_tokens"), row.get("completion_tokens")
            if type(p) is not int or type(c) is not int:
                skipped += 1
                continue
            prompt.append(p)
            completion.append(c)
            length += row.get("finish_reason") == "length"
        if prompt:
            runs[arm].append(
                {
                    "file": path.name,
                    "n_calls": len(prompt),
                    "mean_prompt_tokens": sum(prompt) // len(prompt),
                    "mean_completion_tokens": sum(completion) // len(completion),
                    "max_prompt_tokens": max(prompt),
                    "ended_on_length": length,
                }
            )
    out: dict[str, Any] = {"n_rows_skipped": skipped, "arms": {}}
    for arm, rows in runs.items():
        if not rows:
            raise ValueError(f"no T7 usage row for {arm}")
        out["arms"][arm] = {
            "n_runs": len(rows),
            "n_calls": sum(r["n_calls"] for r in rows),
            "mean_prompt_tokens_low": min(r["mean_prompt_tokens"] for r in rows),
            "mean_prompt_tokens_high": max(r["mean_prompt_tokens"] for r in rows),
            "mean_completion_tokens_low": min(r["mean_completion_tokens"] for r in rows),
            "mean_completion_tokens_high": max(r["mean_completion_tokens"] for r in rows),
            "max_prompt_tokens": max(r["max_prompt_tokens"] for r in rows),
            "calls_ended_on_length": sum(r["ended_on_length"] for r in rows),
        }
    return out


_ARM_OF = {"A1b": "arm1b_oracle_statute"}  # every other condition is a closed-book prompt


def stage_tokens(stage: dict[str, Any], profile: dict[str, Any], max_tokens: int) -> dict[str, Any]:
    """Token readings of one stage for one model."""
    low = {"prompt": 0, "completion": 0}
    high = {"prompt": 0, "completion": 0}
    ceiling = {"prompt": 0, "completion": 0}
    unmeasured = 0
    for code, calls in stage["by_condition"].items():
        arm = profile["arms"][_ARM_OF.get(code, "arm0_parametric")]
        n1, n2 = calls["turn1"], calls["turn2"]
        low["prompt"] += n1 * arm["mean_prompt_tokens_low"]
        low["completion"] += n1 * arm["mean_completion_tokens_low"]
        high["prompt"] += n1 * arm["mean_prompt_tokens_high"]
        high["completion"] += n1 * arm["mean_completion_tokens_high"]
        # A second turn resends the first prompt and the first answer, itself at most max_tokens.
        ceiling["prompt"] += n1 * arm["max_prompt_tokens"]
        ceiling["prompt"] += n2 * (arm["max_prompt_tokens"] + max_tokens)
        ceiling["completion"] += (n1 + n2) * max_tokens
        unmeasured += n2
    return {
        "measured_elsewhere_low": low,
        "measured_elsewhere_high": high,
        "ceiling": ceiling,
        "second_turn_calls_without_measurement": unmeasured,
    }


def _cost(tokens: dict[str, int], model: ModelRecord) -> str | None:
    if model.price is None:
        return None
    usd = (
        Decimal(tokens["prompt"]) * model.price.input_usd_per_mtok
        + Decimal(tokens["completion"]) * model.price.output_usd_per_mtok
    ) / MTOK
    return str(usd.quantize(CENT, rounding=ROUND_CEILING))


def estimate(
    counts: dict[str, Any], profile: dict[str, Any], config: Wave2Config
) -> dict[str, Any]:
    """Calls, tokens and cost per recorded model, and the NG9 reading."""
    models: dict[str, Any] = {}
    ceiling_total = Decimal(0)
    priced = True
    for m in config.models:
        path = (
            "stage1_k2_gate_extension" if m.role == "frontier" else "stage1_only"
        )  # the largest path a model of this role can take
        stages = counts["paths"][path]["stages"]
        assert m.role != "frontier" or (
            counts["paths"][path]["calls"] == counts["max_calls_per_frontier_model"]
        )
        totals = {
            k: {"prompt": 0, "completion": 0}
            for k in ("measured_elsewhere_low", "measured_elsewhere_high", "ceiling")
        }
        for stage in stages:
            tok = stage_tokens(counts["stages"][stage], profile, m.max_tokens)
            for k in totals:
                totals[k]["prompt"] += tok[k]["prompt"]
                totals[k]["completion"] += tok[k]["completion"]
        cost = {k: _cost(v, m) for k, v in totals.items()}
        if cost["ceiling"] is None:
            priced = False
        else:
            ceiling_total += Decimal(cost["ceiling"])
        models[m.model_id] = {
            "role": m.role,
            "max_calls": counts["paths"][path]["calls"],
            "path": path,
            "tokens": totals,
            "cost_usd": cost,
        }
    if len(config.frontier) < MIN_FRONTIER_MODELS:
        state, reason = "not_evaluable", "fewer than two frontier models are recorded"
    elif not priced:
        state, reason = "not_evaluable", "a recorded model has no list price"
    elif config.budget_usd is None:
        state, reason = "not_evaluable", "no budget is recorded"
    else:
        state = "not_fired" if ceiling_total <= config.budget_usd else "fired"
        reason = ""
    return {
        "models": models,
        "ceiling_cost_usd_all_models": str(ceiling_total) if priced and models else None,
        "budget_usd": None if config.budget_usd is None else str(config.budget_usd),
        "ng9": {"state": state, "sentence": NG9_WORDING[state].format(reason=reason)},
    }
