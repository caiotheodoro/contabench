"""Provenance checks on rehearsal rows: response ids, provider model strings, plan coverage.

`contabench.harness.provenance.provenance_defects` checks one row against itself. A rehearsal
has more to hold a row to: the configuration record of its model, the staged plan, the prompt
wording, and for a second turn the first-turn response it continues. This module adds those
checks. It reads rows; it sends nothing.

A rehearsal row is one JSON object per model response:

    model_id, condition, turn, seed, task_id, trajectory_id, wording_sha256, messages_sha256,
    raw_text, parent_response_id (turn 2 only, else null), mock, provenance

`provenance` is the `CallProvenance` object of `CONTRACTS.md` section 9. `mock` is true on rows
written by a scripted completion function; such a row is a defect unless `allow_mock` is set.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from contabench.harness.provenance import endpoint_of, provenance_defects
from contabench.rehearsal.conditions import messages, messages_sha256, wording_sha256
from contabench.rehearsal.config import Wave2Config
from contabench.rehearsal.plan import PLAN_SPLIT, PlannedCall
from contabench.schema import TaskInstance

ROW_KEYS = frozenset(
    {
        "model_id", "condition", "turn", "seed", "task_id", "trajectory_id", "wording_sha256",
        "messages_sha256", "raw_text", "parent_response_id", "mock", "provenance",
    }
)  # fmt: skip
Key = tuple[str, str, int, int, str]


def row_key(row: Mapping[str, Any]) -> Key:
    return (row["model_id"], row["condition"], row["turn"], row["seed"], row["task_id"])


def audit_rehearsal_rows(
    rows: Sequence[Mapping[str, Any]],
    config: Wave2Config,
    planned: Iterable[PlannedCall],
    items_by_task_id: Mapping[str, TaskInstance],
    allow_mock: bool = False,
) -> dict[str, Any]:
    """Defect counts over all rows of a collection. `passed` needs zero defects and zero gaps."""
    defects: Counter[str] = Counter()
    examples: dict[str, str] = {}

    def flag(code: str, where: str) -> None:
        defects[code] += 1
        examples.setdefault(code, where)

    plan = {call.key for call in planned}
    models = {m.model_id: m for m in config.models}
    by_key: dict[Key, Mapping[str, Any]] = {}
    ids: Counter[str] = Counter()
    length_by_model: Counter[str] = Counter()
    provider_models: dict[str, set[str]] = {}
    expected_wording = wording_sha256()

    for number, row in enumerate(rows, start=1):
        where = f"row {number}"
        if set(row) != ROW_KEYS:
            flag("row_keys", where)
            continue
        key = row_key(row)
        where = f"row {number} {key}"
        if key in by_key:
            flag("call_duplicated", where)
            continue
        by_key[key] = row
        if key not in plan:
            flag("call_not_in_plan", where)
        if not str(row["task_id"]).startswith(f"{PLAN_SPLIT}_"):
            flag("split_not_val_cal", where)
        if row["mock"] is not False and not (allow_mock and row["mock"] is True):
            flag("mock_row", where)
        if row["wording_sha256"] != expected_wording:
            flag("wording_hash_mismatch", where)
        prov = row["provenance"]
        if not isinstance(prov, dict):
            flag("provenance_missing", where)
            continue
        for code in provenance_defects(dict(row)):
            flag(code, where)
        if isinstance(prov.get("response_id"), str):
            ids[prov["response_id"]] += 1
        if prov.get("finish_reason") == "length":
            length_by_model[row["model_id"]] += 1
        record = models.get(row["model_id"])
        if record is None:
            flag("model_not_in_config", where)
            continue
        if isinstance(prov.get("provider_model"), str):
            provider_models.setdefault(record.model_id, set()).add(prov["provider_model"])
            if prov["provider_model"] not in record.provider_model_allowed:
                flag("provider_model_not_allowed", where)
        if prov.get("endpoint") != endpoint_of(config.provider_of(record).base_url):
            flag("endpoint_mismatch", where)
        if prov.get("max_tokens") != record.max_tokens:
            flag("max_tokens_mismatch", where)
        if prov.get("temperature") != record.temperature:
            flag("temperature_mismatch", where)
        if row["seed"] not in record.seeds:
            flag("seed_not_in_config", where)

    for rid, count in ids.items():
        if count > 1:
            defects["response_id_duplicated"] += count - 1
            examples.setdefault("response_id_duplicated", rid)

    # Second turns continue one first-turn response, and every row answers the prompt the tree
    # renders for its item, condition and turn.
    for key, row in by_key.items():
        model_id, condition, turn, seed, task_id = key
        item = items_by_task_id.get(task_id)
        if item is None:
            flag("item_unknown", str(key))
            continue
        previous = None
        if turn == 2:
            first = by_key.get((model_id, condition, 1, seed, task_id))
            parent = ((first or {}).get("provenance") or {}).get("response_id")
            if first is None:
                flag("turn2_without_turn1", str(key))
                continue
            if parent is None or row["parent_response_id"] != parent:
                flag("turn2_parent_mismatch", str(key))
            previous = first["raw_text"]
        elif row["parent_response_id"] is not None:
            flag("turn1_has_parent", str(key))
        try:
            rendered = messages_sha256(messages(item, condition, turn, previous))
        except (KeyError, ValueError):
            flag("messages_not_renderable", str(key))
            continue
        if row["messages_sha256"] != rendered:
            flag("messages_hash_mismatch", str(key))

    missing = sorted(plan - set(by_key))
    return {
        "n_rows": len(rows),
        "n_planned_calls": len(plan),
        "n_planned_calls_missing": len(missing),
        "first_missing_call": list(missing[0]) if missing else None,
        "n_response_ids": len(ids),
        "defects": dict(sorted(defects.items())),
        "first_example": dict(sorted(examples.items())),
        "provider_models": {m: sorted(v) for m, v in sorted(provider_models.items())},
        # Gate 2g: a call that ended on the length limit is reported, never interpreted.
        "calls_ended_on_length": dict(sorted(length_by_model.items())),
        "mock_rows_allowed": allow_mock,
        "passed": not defects and not missing and bool(rows),
    }
