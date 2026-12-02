"""Recompute what the arm sidecars and derived answer fields say; no model, no network.

A cached answer row is trusted only for the text the model wrote. What the harness derived from
that text is recomputed here from committed files: the retrieval of Arm 1a, the calculator
results and the outcome of every Arm 2 conversation, and the engine's answer in Arm 3. `replay`
calls this, so a calculator, corpus or rule engine that changed since collection fails replay
instead of being scored from a stale row.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from contabench.harness import tool_loop
from contabench.harness.api_runner import (
    TRACED_ARMS,
    arm_prompt_sha256,
    build_arm_prompt,
    derive_prediction,
    parse_strict_json_prediction,
    retrieval_log_path_for,
    trace_path_for,
)
from contabench.harness.provenance import RawModelRow
from contabench.harness.retrieval import (
    RetrievalLogMismatch,
    check_retrieval_log,
    default_retriever,
)
from contabench.schema import TaskInstance


class ArmSidecarError(Exception):
    """A sidecar or a derived answer field is not what this tree computes."""


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]


def current_rows(
    items: Sequence[TaskInstance], arm: str, cache_path: Path, prompt_variant: int
) -> dict[str, RawModelRow]:
    """Last cached row per item whose prompt hash is the one this tree renders."""
    retriever = default_retriever() if arm == "arm1a_rag" else None
    hashes = {
        it.task_id: arm_prompt_sha256(
            arm, build_arm_prompt(it, arm=arm, prompt_variant=prompt_variant, retriever=retriever)
        )
        for it in items
    }
    rows: dict[str, RawModelRow] = {}
    for line in cache_path.read_text("utf-8").splitlines():
        if line.strip():
            row = RawModelRow.model_validate_json(line)
            if hashes.get(row.task_id) == row.prompt_sha256:
                rows[row.task_id] = row
    return rows


def _same_answer(row: RawModelRow, derived: Any) -> bool:
    keep = set(type(derived).model_fields) - {"prompt_sha256"}
    return row.model_dump(mode="json", include=keep) == derived.model_dump(
        mode="json", include=keep
    )


def check_derived_answers(
    items: Sequence[TaskInstance], arm: str, cache_path: Path, prompt_variant: int
) -> int:
    """Every scored row of a single-call arm equals the strict parse of its own text.

    The runner serves a cached row as stored, so without this a row whose amount, parse flag,
    abstention, confidence or citations were edited, or were written by an earlier parser,
    would be scored as stored. Arm 2 and Arm 3 rows are compared in `check_arm_sidecars`,
    which needs their traces. Returns the rows compared; raises `ArmSidecarError` on the first
    that differs.
    """
    if arm in TRACED_ARMS:
        return 0
    rows = current_rows(items, arm, cache_path, prompt_variant)
    for it in items:
        row = rows.get(it.task_id)
        if row is None:
            continue  # a missing answer is replay's own error, reported there
        derived, _ = derive_prediction(
            it, arm, row.model_id, row.seed, row.prompt_variant, row.raw_text
        )
        if row.arm != arm or not _same_answer(row, derived):
            raise ArmSidecarError(
                f"{cache_path.name}: answer of {it.task_id} differs from what this tree derives "
                "from the model's text"
            )
    return len(rows)


def check_arm_sidecars(
    items: Sequence[TaskInstance],
    arm: str,
    cache_path: Path,
    prompt_variant: int,
    max_tokens: int,
) -> dict[str, int]:
    """Raise `ArmSidecarError` on the first difference; return what was checked.

    A sidecar that cannot be read (a line that is not a JSON object, a row without its keys)
    is a difference, not a crash.
    """
    try:
        return _check_arm_sidecars(items, arm, cache_path, prompt_variant, max_tokens)
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError) as exc:
        raise ArmSidecarError(
            f"{cache_path.name}: sidecar unreadable ({type(exc).__name__}: {exc})"
        ) from exc


def _check_arm_sidecars(
    items: Sequence[TaskInstance],
    arm: str,
    cache_path: Path,
    prompt_variant: int,
    max_tokens: int,
) -> dict[str, int]:
    checked = {
        "retrievals": 0,
        "conversations": 0,
        "rule_api_answers": 0,
        "single_call_answers": check_derived_answers(items, arm, cache_path, prompt_variant),
    }
    if arm == "arm1a_rag":
        log = retrieval_log_path_for(cache_path)
        if not log.exists():
            raise ArmSidecarError(f"missing input {log.name}")
        try:
            checked["retrievals"] = check_retrieval_log(log, default_retriever(), items)
        except RetrievalLogMismatch as exc:
            raise ArmSidecarError(str(exc)) from exc
        return checked
    if arm not in TRACED_ARMS:
        return checked
    trace_path = trace_path_for(cache_path)
    if not trace_path.exists():
        raise ArmSidecarError(f"missing input {trace_path.name}")
    traces = {(t["task_id"], t["prompt_sha256"]): t for t in _jsonl(trace_path)}
    rows = current_rows(items, arm, cache_path, prompt_variant)
    for it in items:
        row = rows.get(it.task_id)
        if row is None:
            continue  # a missing answer is replay's own error, reported there
        trace = traces.get((it.task_id, row.prompt_sha256))
        if trace is None:
            raise ArmSidecarError(f"{trace_path.name}: no trace for {it.task_id}")
        body = {k: v for k, v in trace.items() if k not in ("task_id", "prompt_sha256")}
        conv = None
        if arm == "arm2_code_tool":
            prompt = build_arm_prompt(it, arm=arm, prompt_variant=prompt_variant)
            try:
                conv = tool_loop.replay_conversation(
                    prompt,
                    body,
                    max_tokens,
                    lambda text, tid=it.task_id, model=row.model_id: (
                        parse_strict_json_prediction(text, tid, arm, model).parsed_ok
                    ),
                )
            except (tool_loop.ArmHarnessError, KeyError, TypeError) as exc:
                raise ArmSidecarError(f"{trace_path.name}: {it.task_id}: {exc}") from exc
            if conv.final_text != row.raw_text:
                raise ArmSidecarError(
                    f"{trace_path.name}: last message of {it.task_id} is not the answer row's text"
                )
        derived, recomputed = derive_prediction(
            it, arm, row.model_id, row.seed, row.prompt_variant, row.raw_text, conversation=conv
        )
        if recomputed != body:
            raise ArmSidecarError(
                f"{trace_path.name}: trace of {it.task_id} differs from what this tree computes"
            )
        if not _same_answer(row, derived):
            raise ArmSidecarError(
                f"{cache_path.name}: answer of {it.task_id} differs from what this tree derives "
                "from the model's text"
            )
        checked["conversations" if conv is not None else "rule_api_answers"] += 1
    return checked


def arm_accounting(arm: str, cache_path: Path, current: set[str]) -> dict[str, Any] | None:
    """Summary block for Arm 1a, Arm 2 and Arm 3; None for the single-call arms.

    Integers only (`token_flags` is a count of turns per flag), over the answers scored (`current` holds their prompt hashes). Token sums
    cover every turn of those answers; a null count from the provider adds nothing and is
    counted in `n_calls_without_token_counts`. Turns of a conversation that raised before it
    ended belong to no answer: they are counted in `n_aborted_calls` and their tokens are in
    no sum here (the run's `list_cost_usd` covers every usage row, theirs included).
    """
    if arm == "arm1a_rag":
        r = default_retriever()
        return {"retrieval_config_sha256": r.config_sha256, "corpus_sha256": r.corpus_sha256}
    if arm not in TRACED_ARMS:
        return None
    trace_path = trace_path_for(cache_path)
    traces = {
        t["task_id"]: t
        for t in (_jsonl(trace_path) if trace_path.exists() else [])
        if t["prompt_sha256"] in current
    }
    statuses: dict[str, int] = {}
    for t in traces.values():
        statuses[t["status"]] = statuses.get(t["status"], 0) + 1
    out: dict[str, Any] = {"n_traced": len(traces), "status": dict(sorted(statuses.items()))}
    if arm != "arm2_code_tool":
        return out
    usage_path = cache_path.with_suffix(".usage.jsonl")
    usage = [u for u in (_jsonl(usage_path) if usage_path.exists() else [])]
    used = [u for u in usage if u.get("prompt_sha256") in current and not u.get("aborted")]
    out.update(
        tool_contract=tool_loop.contract(),
        n_turns=sum(t["n_turns"] for t in traces.values()),
        n_tool_calls=sum(t["n_tool_calls"] for t in traces.values()),
        n_tool_errors=sum(t["n_tool_errors"] for t in traces.values()),
        completion_tokens_in_traces=sum(t["completion_tokens"] for t in traces.values()),
        # What the budget rests on: turns whose token report is inconsistent with itself or
        # silent on reasoning (`harness/token_accounting.py`). Counts of turns, per flag.
        token_flags={
            flag: sum(t["token_flags"][flag] for t in traces.values())
            for flag in tool_loop.TOKEN_FLAGS
        },
        reasoning_tokens_in_traces=sum(
            turn["reasoning_tokens"] or 0 for t in traces.values() for turn in t["turns"]
        ),
        n_calls=len(used),
        n_aborted_calls=sum(1 for u in usage if u.get("aborted")),
        prompt_tokens=sum(u.get("prompt_tokens") or 0 for u in used),
        completion_tokens=sum(u.get("completion_tokens") or 0 for u in used),
        n_calls_without_token_counts=sum(
            1 for u in used if u.get("prompt_tokens") is None or u.get("completion_tokens") is None
        ),
    )
    return out
