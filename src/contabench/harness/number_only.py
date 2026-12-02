"""Number-only floor: what the item number printed in a prompt is worth (ISSUES.md issue 26).

The generators choose the case by the item's position and print the position in the document
reference of the prompt. `number_only` answers a split from that number and the gold of another
public split: it copies the answer of the reference item of the same family and number. It
reads the first line of the prompt (number and reference date) and the family, and no fact.

`number_only_scaled` differs in the amount alone: it applies the reference item's ratio of tax
to transaction value to the transaction value of the item it answers. It therefore reads one
fact, the value `flag_everything` and `schema_only` also read, and is not number-only in the
strict sense; it is there because the loss reads the amount and a copied amount belongs to
another transaction value.

`number_blind_copy` and `number_blind_scaled` are the controls: the same answers, with the
reference number drawn by a keyed hash instead of read. The gap between an arm and its control
is the part of a score the number carries.

Both arms answer `dev` and `val_cal` only. Neither is built on `test_frozen` here.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from contabench.frozen import FROZEN_SPLIT
from contabench.generators.suite import TARGET_FIELDS
from contabench.schema import ModelPrediction, TaskInstance, q_brl

NUMBER_ONLY_ARM = "number_only"
BLIND_COPY_ARM = "number_blind_copy"
SCALED_ARM = "number_only_scaled"
BLIND_SCALED_ARM = "number_blind_scaled"
NUMBER_ARMS: tuple[str, ...] = (NUMBER_ONLY_ARM, BLIND_COPY_ARM, SCALED_ARM, BLIND_SCALED_ARM)
# Arm -> the control that draws the number instead of reading it.
CONTROL_OF: dict[str, str] = {NUMBER_ONLY_ARM: BLIND_COPY_ARM, SCALED_ARM: BLIND_SCALED_ARM}
_READS_NUMBER = frozenset(CONTROL_OF)
_SCALES_AMOUNT = frozenset({SCALED_ARM, BLIND_SCALED_ARM})
PUBLIC_SPLITS: tuple[str, ...] = ("dev", "val_cal")
BLIND_KEY = "contabench-number-blind-copy-v1"

# First line of every prompt: "<frame> (<document reference>) | data de referência (as_of): <date>".
# The reference ends in the four-digit position of the item (for T7, of its trajectory).
_HEADER = re.compile(
    r"[^\n]*\((?P<reference>[A-Za-z0-9_-]*[-_](?P<number>\d{4}))\)"
    r" \| data de referência \(as_of\): (?P<as_of>\d{4}-\d{2}-\d{2})"
)


class NumberOnlyError(ValueError):
    """A prompt does not print a number where the arm reads it, or a split is not public."""


@dataclass(frozen=True)
class PrintedHeader:
    """What the arm reads of an item: the family it is told and the first prompt line."""

    task_id: str
    family: str
    number: int
    as_of: date


def read_header(item: TaskInstance) -> PrintedHeader:
    """The number and date printed on the first line of the prompt. Nothing is repaired."""
    match = _HEADER.fullmatch(item.prompt_pt.split("\n", 1)[0])
    if match is None:
        raise NumberOnlyError(f"{item.task_id}: the first prompt line prints no item number")
    return PrintedHeader(
        task_id=item.task_id,
        family=item.family,
        number=int(match["number"]),
        as_of=date.fromisoformat(match["as_of"]),
    )


def _require_public(items: Sequence[TaskInstance], role: str) -> None:
    splits = {it.split for it in items}
    if FROZEN_SPLIT in splits or not splits <= set(PUBLIC_SPLITS):
        raise NumberOnlyError(
            f"{role} items are of {sorted(splits)}; the arm is defined on {PUBLIC_SPLITS} only"
        )


def _reference_table(
    reference: Sequence[TaskInstance],
) -> dict[str, dict[int, list[tuple[date, TaskInstance]]]]:
    table: dict[str, dict[int, list[tuple[date, TaskInstance]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for item in reference:
        header = read_header(item)
        table[header.family][header.number].append((header.as_of, item))
    return table


def _keyed_index(parts: tuple[object, ...], size: int) -> int:
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % size


def _pick(
    header: PrintedHeader,
    table: dict[str, dict[int, list[tuple[date, TaskInstance]]]],
    arm: str,
    draw: int,
) -> TaskInstance | None:
    """The reference item an arm copies, or `None` when an arm that reads the number finds none."""
    by_number = table.get(header.family, {})
    reads_number = arm in _READS_NUMBER
    if reads_number:
        candidates = by_number.get(header.number, [])
    else:
        if not by_number:
            return None
        numbers = sorted(by_number)
        drawn = numbers[_keyed_index((BLIND_KEY, draw, header.family, header.number), len(numbers))]
        candidates = by_number[drawn]
    if len(candidates) == 1:
        return candidates[0][1]
    same_date = [item for as_of, item in candidates if as_of == header.as_of]
    if len(same_date) == 1:
        return same_date[0]
    if reads_number or not candidates:
        return None
    # The control never abstains: a trajectory without the date gives one of its items.
    pool = sorted((item for _, item in candidates), key=lambda it: it.task_id)
    key = (BLIND_KEY, draw, header.family, header.number, header.as_of.isoformat())
    return pool[_keyed_index(key, len(pool))]


def run_number_arm(
    arm: str,
    items: Sequence[TaskInstance],
    reference: Sequence[TaskInstance],
    draw: int = 0,
) -> list[ModelPrediction]:
    """Answer `items` by copying gold of `reference`, chosen by number (or blind to it).

    The answer is the reference item's amount, its target fields and the rules its proof cites.
    The two scaled arms replace the amount with the reference item's tax-to-value ratio times
    the target's transaction value. No confidence is stated. An arm that reads the number
    abstains when the reference split has no item of the family and number (and date, where a
    number holds several items).
    """
    if arm not in NUMBER_ARMS:
        raise ValueError(f"Unknown number arm: {arm}")
    _require_public(items, "target")
    _require_public(reference, "reference")
    if {it.split for it in items} & {it.split for it in reference}:
        raise NumberOnlyError("target and reference are the same split")
    table = _reference_table(reference)
    preds: list[ModelPrediction] = []
    for item in items:
        header = read_header(item)
        source = _pick(header, table, arm, draw)
        if source is None:
            preds.append(
                ModelPrediction(
                    task_id=header.task_id,
                    arm=arm,
                    model_id=f"floor_{arm}",
                    parsed_ok=True,
                    abstained=True,
                    predicted_tax_brl=None,
                    cited_rule_ids=[],
                    confidence=None,
                )
            )
            continue
        amount = Decimal(str(source.ground_truth["primary_tax_brl"]))
        if arm in _SCALES_AMOUNT and source.transaction_value_brl > 0:
            amount = q_brl(item.transaction_value_brl * amount / source.transaction_value_brl)
        preds.append(
            ModelPrediction(
                task_id=header.task_id,
                arm=arm,
                model_id=f"floor_{arm}",
                parsed_ok=True,
                abstained=False,
                predicted_tax_brl=amount,
                predicted_fields={
                    field: source.ground_truth.get(field)
                    for field in TARGET_FIELDS.get(header.family, ())
                },
                cited_rule_ids=[step.rule_id for step in source.proof_dag],
                confidence=None,
            )
        )
    return preds
