"""Blinded Brazilian CPA / tax-attorney audit packet generator and agreement scorer (Guard G-a)."""

from __future__ import annotations

import json
import random
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

from contabench.schema import TaskInstance


def export_blinded_cpa_packet(
    items: Sequence[TaskInstance],
    out_path: Path,
    n_sample: int = 200,
    seed: int = 11,
) -> dict[str, int | str]:
    """Stratified blinded sample hiding oracle ground truth for independent CRC CPA review."""
    rng = random.Random(seed)
    by_fam: dict[str, list[TaskInstance]] = {}
    for it in items:
        by_fam.setdefault(it.family, []).append(it)

    per_fam = max(1, n_sample // max(1, len(by_fam)))
    selected: list[TaskInstance] = []
    leftovers: list[TaskInstance] = []
    for fam in sorted(by_fam):
        pool = list(by_fam[fam])
        rng.shuffle(pool)
        selected.extend(pool[:per_fam])
        leftovers.extend(pool[per_fam:])
    if len(selected) < n_sample and leftovers:
        rng.shuffle(leftovers)
        selected.extend(leftovers[: n_sample - len(selected)])
    selected = selected[:n_sample]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for it in selected:
            record = {
                "task_id": it.task_id,
                "family": it.family,
                "subtask": it.subtask,
                "as_of": it.as_of.isoformat(),
                "prompt_pt": it.prompt_pt,
                "facts": it.facts,
                "rate_schedule": it.rate_schedule.model_dump(mode="json")
                if it.rate_schedule
                else None,
                # Reviewer fills these three fields blindly:
                "cpa_primary_tax_brl": None,
                "cpa_statutory_citation": None,
                "cpa_notes": None,
            }
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return {"n_exported": len(selected), "out_path": str(out_path)}


def score_cpa_audit(
    items: Sequence[TaskInstance],
    cpa_jsonl_path: Path,
    tol_brl: Decimal = Decimal("0.05"),
) -> dict[str, float | int | bool]:
    """Score returned blinded CPA labels against oracle answers (Guard G-a bar: error_rate < 0.02)."""
    item_map = {it.task_id: it for it in items}
    reviewed = 0
    agreements = 0
    disagreements: list[str] = []

    with cpa_jsonl_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            if row.get("cpa_primary_tax_brl") is None:
                continue
            it = item_map[row["task_id"]]
            reviewed += 1
            cpa_val = Decimal(str(row["cpa_primary_tax_brl"]))
            oracle_val = Decimal(str(it.ground_truth["primary_tax_brl"]))
            if abs(cpa_val - oracle_val) <= tol_brl:
                agreements += 1
            else:
                disagreements.append(it.task_id)

    err_rate = (1.0 - agreements / reviewed) if reviewed else 1.0
    return {
        "n_reviewed": reviewed,
        "agreements": agreements,
        "error_rate": round(err_rate, 4),
        "guard_ga_passed": reviewed >= 200 and err_rate < 0.02,
        "disagreement_ids": disagreements[:20],
    }
