"""Audit of the orders in which reviewers see the review pack's items.

A reviewer who meets the items grouped by family, or the random part before the coverage part,
learns something the blinding is meant to hide, and two reviewers who get the same order share
whatever the order does to their answers. This module measures each order against reference
orders and says when one is more structured than every reference.

- **Reference orders.** `REFERENCE_DRAWS` permutations of the same review ids, each a keyed
  SHA-256 rank like the pack's own orders, under purposes no pack order uses. They are the
  distribution a statistic has when the order carries no structure.
- **Rule.** A statistic is flagged when its value is beyond every reference draw on the side
  that means structure. With `m` draws, an unstructured order is flagged on one statistic with
  probability `1 / (m + 1)`. The rule is stated before any reviewer exists; it reads no answer
  and no gold.
- **Arithmetic.** Counts and `Fraction` only.

The functions take plain orders and labels, so a blocked or duplicated order can be passed in
as a negative control (`validators/review_dry_run.py`).
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from fractions import Fraction
from itertools import combinations
from typing import Any

REFERENCE_DRAWS = 1000
FILE_ORDER = "items_file_order"

# statistic name -> the side on which a value means structure
ORDER_STATISTICS: dict[str, str] = {
    "adjacent_pairs_with_same_label": "high",
    "longest_run_of_one_label": "high",
    "largest_shift_of_a_label_from_the_centre": "high",
}
FIXED_STATISTICS: dict[str, str] = {
    "footrule_distance_to_items_file_order": "low",
}
PAIR_STATISTICS: dict[str, str] = {
    "footrule_distance_between_orders": "low",
    "adjacent_pairs_shared_by_both_orders": "high",
    "items_at_the_same_position": "high",
}


class RandomizationInputError(ValueError):
    """Orders or labels that cannot be audited."""


def keyed_order(seed: int, purpose: str, review_ids: Sequence[str]) -> list[str]:
    """A permutation of `review_ids` by SHA-256 of seed, purpose and id."""
    return sorted(
        review_ids,
        key=lambda rid: hashlib.sha256(f"{seed}|{purpose}|{rid}".encode()).hexdigest(),
    )


def reference_orders(seed: int, review_ids: Sequence[str], draws: int, tag: str) -> list[list[str]]:
    return [keyed_order(seed, f"audit-reference|{tag}|{j}", review_ids) for j in range(draws)]


def adjacent_same(order: Sequence[str], label: Mapping[str, str]) -> int:
    return sum(label[a] == label[b] for a, b in zip(order, order[1:], strict=False))


def longest_run(order: Sequence[str], label: Mapping[str, str]) -> int:
    best = run = 0
    previous = None
    for rid in order:
        run = run + 1 if label[rid] == previous else 1
        previous = label[rid]
        best = max(best, run)
    return best


def largest_centre_shift(order: Sequence[str], label: Mapping[str, str]) -> Fraction:
    """Largest distance, over label values, of the mean position from the middle of the order.

    In units of the order's length, so 0 is centred and 1/2 is one end. A label carried by a
    single item is left out: one item is always somewhere.
    """
    n = len(order)
    positions: dict[str, list[int]] = {}
    for position, rid in enumerate(order, start=1):
        positions.setdefault(label[rid], []).append(position)
    shifts = [
        abs(Fraction(sum(where), len(where)) - Fraction(n + 1, 2)) / n
        for where in positions.values()
        if len(where) > 1
    ]
    return max(shifts, default=Fraction(0))


def footrule(left: Sequence[str], right: Sequence[str]) -> int:
    where = {rid: position for position, rid in enumerate(right)}
    return sum(abs(position - where[rid]) for position, rid in enumerate(left))


def shared_adjacent(left: Sequence[str], right: Sequence[str]) -> int:
    pairs = {frozenset(pair) for pair in zip(right, right[1:], strict=False)}
    return sum(frozenset(pair) in pairs for pair in zip(left, left[1:], strict=False))


def same_position(left: Sequence[str], right: Sequence[str]) -> int:
    return sum(a == b for a, b in zip(left, right, strict=True))


def _reading(value: Any, reference: Sequence[Any], bad_side: str) -> dict[str, Any]:
    ordered = sorted(reference)
    if bad_side == "high":
        extreme = sum(ref >= value for ref in reference)
        flagged = value > ordered[-1]
    else:
        extreme = sum(ref <= value for ref in reference)
        flagged = value < ordered[0]
    return {
        "value": str(value),
        "structure_is": bad_side,
        "reference_min": str(ordered[0]),
        "reference_median": str(ordered[len(ordered) // 2]),
        "reference_max": str(ordered[-1]),
        "reference_draws_at_least_as_extreme": extreme,
        "flagged": flagged,
    }


def _order_values(order: Sequence[str], label: Mapping[str, str]) -> dict[str, Any]:
    return {
        "adjacent_pairs_with_same_label": adjacent_same(order, label),
        "longest_run_of_one_label": longest_run(order, label),
        "largest_shift_of_a_label_from_the_centre": largest_centre_shift(order, label),
    }


def audit_orders(
    seed: int,
    file_order: Sequence[str],
    orders: Mapping[str, Sequence[str]],
    labels: Mapping[str, Mapping[str, str]],
    draws: int = REFERENCE_DRAWS,
) -> dict[str, Any]:
    """Every order against the reference draws, and every pair of orders against pairs of draws.

    `file_order` is the order of `items.jsonl` (review ids sorted). It is audited too, against
    the labels, because a review id that sorted by family would leak the family. `labels` maps
    a label name (family, part, ...) to `review_id -> value`.
    """
    ids = sorted(file_order)
    if len(set(ids)) != len(ids) or len(ids) < 4:
        raise RandomizationInputError("review ids must be distinct and at least four")
    if draws < 20:
        raise RandomizationInputError("too few reference draws to say anything")
    for name, label in labels.items():
        if set(label) != set(ids):
            raise RandomizationInputError(f"label {name!r} does not cover the review ids")
    structure_problems: list[str] = []
    if list(file_order) != ids:
        structure_problems.append("items file is not in review-id order")
    usable: dict[str, list[str]] = {}
    for slot, order in orders.items():
        if sorted(order) != ids:
            structure_problems.append(f"order {slot} is not a permutation of the pack's items")
            continue
        usable[slot] = list(order)
        if list(order) == ids:
            structure_problems.append(f"order {slot} is the items file order")
    for left, right in combinations(sorted(usable), 2):
        if usable[left] == usable[right]:
            structure_problems.append(f"orders {left} and {right} are the same order")

    singles = reference_orders(seed, ids, draws, "single")
    partners = reference_orders(seed, ids, draws, "partner")
    reference_single = {
        name: [_order_values(ref, label) for ref in singles] for name, label in labels.items()
    }
    reference_fixed = [footrule(ref, ids) for ref in singles]
    reference_pair = {
        "footrule_distance_between_orders": [
            footrule(a, b) for a, b in zip(singles, partners, strict=True)
        ],
        "adjacent_pairs_shared_by_both_orders": [
            shared_adjacent(a, b) for a, b in zip(singles, partners, strict=True)
        ],
        "items_at_the_same_position": [
            same_position(a, b) for a, b in zip(singles, partners, strict=True)
        ],
    }

    flags: list[str] = []

    def read(where: str, name: str, value: Any, reference: Sequence[Any], side: str) -> dict:
        out = _reading(value, reference, side)
        if out["flagged"]:
            flags.append(f"{where}: {name}")
        return out

    by_order: dict[str, Any] = {}
    for slot, order in [(FILE_ORDER, ids), *sorted(usable.items())]:
        block: dict[str, Any] = {}
        for name, label in sorted(labels.items()):
            values = _order_values(order, label)
            block[name] = {
                stat: read(
                    f"{slot}.{name}",
                    stat,
                    values[stat],
                    [ref[stat] for ref in reference_single[name]],
                    side,
                )
                for stat, side in ORDER_STATISTICS.items()
            }
        if slot != FILE_ORDER:
            block["position"] = {
                stat: read(slot, stat, footrule(order, ids), reference_fixed, side)
                for stat, side in FIXED_STATISTICS.items()
            }
        by_order[slot] = block

    pair_values = {
        "footrule_distance_between_orders": footrule,
        "adjacent_pairs_shared_by_both_orders": shared_adjacent,
        "items_at_the_same_position": same_position,
    }
    by_pair = {
        f"{left}_{right}": {
            stat: read(
                f"{left}_{right}",
                stat,
                pair_values[stat](usable[left], usable[right]),
                reference_pair[stat],
                side,
            )
            for stat, side in PAIR_STATISTICS.items()
        }
        for left, right in combinations(sorted(usable), 2)
    }
    n_readings = sum(len(stats) for block in by_order.values() for stats in block.values())
    n_readings += sum(len(stats) for stats in by_pair.values())
    return {
        "what_this_is": (
            "Audit of the reviewer orders of the review pack against reference permutations. "
            "It reads review ids and key labels only: no answer, no gold."
        ),
        "seed": seed,
        "n_items": len(ids),
        "reference": {
            "draws": draws,
            "construction": (
                "sorted by sha256('<seed>|audit-reference|<single or partner>|<j>|<review_id>')"
            ),
            "rule": (
                "a statistic is flagged when it is beyond every reference draw on the side "
                "that means structure"
            ),
            "chance_an_unstructured_order_is_flagged_on_one_statistic": f"1/{draws + 1}",
            "statistics_read": n_readings,
        },
        "labels": sorted(labels),
        "structure_problems": structure_problems,
        "orders": by_order,
        "pairs": by_pair,
        "flags": flags,
        "passed": not structure_problems and not flags,
    }
