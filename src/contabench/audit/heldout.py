"""What "held out" means between two splits, measured on `dev` and `val_cal` (DECISIONS D052).

`data/manifests/leak_probe.json` reports that most `test_frozen` prompts have a MinHash
neighbour at or above 0.50 in `dev` and `val_cal`. That one figure mixes three things: the text
every prompt of a family shares, the text every prompt of a split shares (the split frame), and
the content of the item. This module says what is and is not held out, in terms a program
checks, and measures each term on the two splits that may be read before the freeze.
`test_frozen` is never generated here.

Levels, from weakest to strongest, for a target item against a reference set:

- `repeat`: its decision tuple (family, date, rate schedule, every fact except names and
  document identifiers) occurs in the reference. Guard G-b forbids this against `test_frozen`
  and does not gate `dev` against `val_cal`.
- `new_amounts`: the decision tuple is new, but the tuple without its monetary facts (the
  "configuration") occurs in the reference. The item is a known case with other amounts.
- `new_configuration`: the configuration does not occur in the reference.

Held out at no level:

- the family text: `ALVO` and the keys of `DADOS` are the same in every split;
- the cluster identifiers of T1 to T6, which name a kind of case (a chapter, a service code)
  and recur across splits; `cluster_ids` counts them.

Different in every split, and so a marker of the split rather than held-out content: the split
frame (`SPLIT_NARRATIVE_FRAMING` and the company-name lists in `generators/suite.py`: the
opening line, the document prefix, the sales channels, the closing request). `split_frame`
counts how many prompts name their own split through it.

Prompt similarity is measured across the splits and, as the baseline, inside the reference split
with the item itself (in T7, its whole trajectory) left out:

- nearest-neighbour Jaccard over 3-word shingles of the rendered prompt;
- the same on the variable part: each prompt less the shingles every prompt of its own split and
  family carries, so the family text and the frame are both removed;
- the share of items whose nearest MinHash neighbour is at or above the leak probe's threshold,
  with the leak probe's own signature function.

The baseline says what two fresh draws of one generator under one frame look like. A cross-split
figure below it on the whole prompt and near it on the variable part means the frame, not the
content, separates the splits.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from contabench.audit.contamination import (
    _decision_tuple,
    _hash_shingle,
    _shingles,
    approx_jaccard,
)
from contabench.generators.suite import (
    SPLIT_NARRATIVE_FRAMING,
    SPLIT_SEEDS,
    generate_full_split,
)
from contabench.schema import TaskInstance, TemporalTrajectory
from contabench.t7_design import t7_cell

SCHEMA_VERSION = "1.0.0"
HELDOUT_SPLITS: tuple[str, ...] = ("dev", "val_cal")
POPULATION_N_PER_FAMILY = 100
MINHASH_THRESHOLD = 0.50
MINHASH_NUM_PERM = 64
LEVELS: tuple[str, ...] = ("repeat", "new_amounts", "new_configuration")
T7_FAMILY = "T7_temporal_trajectories"
_Q4 = Decimal("0.0001")


class HeldoutError(ValueError):
    """The request names a split this measurement is not defined for."""


def _ratio(num: int, den: int) -> str | None:
    if den == 0:
        return None
    return str((Decimal(num) / Decimal(den)).quantize(_Q4, rounding=ROUND_HALF_EVEN))


def _q(value: float) -> str:
    return str(Decimal(repr(value)).quantize(_Q4, rounding=ROUND_HALF_EVEN))


def heldout_levels(
    reference: Sequence[TaskInstance], targets: Sequence[TaskInstance]
) -> dict[str, str]:
    """Level of every target item against the reference set, by `task_id`."""
    tuples = {_decision_tuple(it) for it in reference}
    configs = {_decision_tuple(it, drop_amounts=True) for it in reference}
    out: dict[str, str] = {}
    for it in targets:
        if _decision_tuple(it) in tuples:
            out[it.task_id] = "repeat"
        elif _decision_tuple(it, drop_amounts=True) in configs:
            out[it.task_id] = "new_amounts"
        else:
            out[it.task_id] = "new_configuration"
    return out


def _level_counts(
    reference: Sequence[TaskInstance], targets: Sequence[TaskInstance]
) -> dict[str, Any]:
    levels = heldout_levels(reference, targets)
    by_family: dict[str, Any] = {}
    for family in sorted({it.family for it in targets}):
        counts = Counter(levels[it.task_id] for it in targets if it.family == family)
        n = sum(counts.values())
        by_family[family] = {
            "n_items": n,
            **{level: counts.get(level, 0) for level in LEVELS},
            "share_new_configuration": _ratio(counts.get("new_configuration", 0), n),
        }
    total = Counter(levels.values())
    return {
        "n_items": len(targets),
        **{level: total.get(level, 0) for level in LEVELS},
        "share_new_configuration": _ratio(total.get("new_configuration", 0), len(targets)),
        "families": by_family,
    }


def _t7_cells(
    reference: Sequence[TemporalTrajectory], targets: Sequence[TemporalTrajectory]
) -> dict[str, Any]:
    """Treated T7 trajectories of the target whose fact-pattern cell occurs in the reference."""
    ref_cells = {t7_cell(tr) for tr in reference if not tr.is_null_flip_control}
    treated = [tr for tr in targets if not tr.is_null_flip_control]
    seen = sum(1 for tr in treated if t7_cell(tr) in ref_cells)
    return {
        "n_reference_cells": len(ref_cells),
        "n_target_cells": len({t7_cell(tr) for tr in treated}),
        "n_target_treated": len(treated),
        "n_target_treated_in_a_reference_cell": seen,
        "share_in_a_reference_cell": _ratio(seen, len(treated)),
    }


class _SignatureCache:
    """`contamination.minhash_signature`, with each (shingle, permutation) hashed once.

    Prompts of a family share most of their shingles, so hashing each shingle once per
    permutation gives the same signatures in a fraction of the time. `tests/test_heldout.py`
    checks equality with the leak probe's function.
    """

    def __init__(self, num_perm: int = MINHASH_NUM_PERM) -> None:
        self.num_perm = num_perm
        self._hashes: dict[str, tuple[int, ...]] = {}

    def signature(self, shingles: frozenset[str]) -> tuple[int, ...]:
        if not shingles:
            return (0,) * self.num_perm
        rows = []
        for sh in shingles:
            row = self._hashes.get(sh)
            if row is None:
                row = tuple(_hash_shingle(sh, p) for p in range(self.num_perm))
                self._hashes[sh] = row
            rows.append(row)
        return tuple(min(column) for column in zip(*rows, strict=True))


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _exclusion_key(item: TaskInstance) -> str:
    # A T7 trajectory is one transaction at five dates: its other four prompts are not neighbours.
    return item.cluster_id if item.family == T7_FAMILY else item.task_id


def _summary(values: list[float]) -> dict[str, Any]:
    ordered = sorted(values)
    n = len(ordered)

    def at(p: float) -> str:
        return _q(ordered[min(n - 1, int(p * n))])

    return {
        "n": n,
        "min": _q(ordered[0]),
        "p10": at(0.10),
        "median": at(0.50),
        "p90": at(0.90),
        "max": _q(ordered[-1]),
        "mean": _q(sum(ordered) / n),
    }


def _nearest(
    targets: Sequence[tuple[str, frozenset[str]]],
    candidates: Sequence[tuple[str, frozenset[str]]],
) -> list[float]:
    """For each target, the largest Jaccard over candidates with another exclusion key."""
    out = []
    for key, shingles in targets:
        best = max((_jaccard(shingles, c) for ckey, c in candidates if ckey != key), default=0.0)
        out.append(best)
    return out


def _minhash_share(
    targets: Sequence[tuple[str, tuple[int, ...]]],
    candidates: Sequence[tuple[str, tuple[int, ...]]],
) -> tuple[int, float]:
    hits = 0
    top = 0.0
    for key, sig in targets:
        best = max((approx_jaccard(sig, c) for ckey, c in candidates if ckey != key), default=0.0)
        top = max(top, best)
        if best >= MINHASH_THRESHOLD:
            hits += 1
    return hits, top


def _template(shingle_sets: Sequence[frozenset[str]]) -> frozenset[str]:
    """Shingles carried by every prompt of one split and family."""
    return frozenset.intersection(*shingle_sets)


def _family_similarity(
    reference: Sequence[TaskInstance], targets: Sequence[TaskInstance]
) -> dict[str, Any]:
    ref_sh = [(_exclusion_key(it), frozenset(_shingles(it.prompt_pt))) for it in reference]
    tgt_sh = [
        (f"target:{_exclusion_key(it)}", frozenset(_shingles(it.prompt_pt))) for it in targets
    ]
    ref_template = _template([s for _, s in ref_sh])
    tgt_template = _template([s for _, s in tgt_sh])
    ref_var = [(k, s - ref_template) for k, s in ref_sh]
    tgt_var = [(k, s - tgt_template) for k, s in tgt_sh]
    cache = _SignatureCache()
    ref_sig = [(k, cache.signature(s)) for k, s in ref_sh]
    tgt_sig = [(k, cache.signature(s)) for k, s in tgt_sh]
    cross_hits, cross_top = _minhash_share(tgt_sig, ref_sig)
    within_hits, within_top = _minhash_share(ref_sig, ref_sig)
    mean_len = sum(len(s) for _, s in ref_sh) / len(ref_sh)
    return {
        "n_reference": len(reference),
        "n_target": len(targets),
        "template_shingles_reference": len(ref_template),
        "template_shingles_target": len(tgt_template),
        "template_shingles_in_both": len(ref_template & tgt_template),
        "template_shingles_reference_only": len(ref_template - tgt_template),
        "template_shingles_target_only": len(tgt_template - ref_template),
        "template_share_of_mean_reference_prompt": _q(len(ref_template) / mean_len),
        "nearest_jaccard_cross_split": _summary(_nearest(tgt_sh, ref_sh)),
        "nearest_jaccard_within_reference": _summary(_nearest(ref_sh, ref_sh)),
        "nearest_jaccard_variable_part_cross_split": _summary(_nearest(tgt_var, ref_var)),
        "nearest_jaccard_variable_part_within_reference": _summary(_nearest(ref_var, ref_var)),
        "minhash_cross_split": {
            "n_at_or_above_threshold": cross_hits,
            "share_at_or_above_threshold": _ratio(cross_hits, len(targets)),
            "max": _q(cross_top),
        },
        "minhash_within_reference": {
            "n_at_or_above_threshold": within_hits,
            "share_at_or_above_threshold": _ratio(within_hits, len(reference)),
            "max": _q(within_top),
        },
    }


def prompt_similarity(
    reference: Sequence[TaskInstance], targets: Sequence[TaskInstance]
) -> dict[str, Any]:
    """Per family, how close target prompts are to reference prompts, beside the baseline."""
    families: dict[str, Any] = {}
    cross = within = n_t = n_r = 0
    for family in sorted({it.family for it in targets}):
        ref = [it for it in reference if it.family == family]
        tgt = [it for it in targets if it.family == family]
        if not ref:
            raise HeldoutError(f"reference holds no item of {family}")
        families[family] = _family_similarity(ref, tgt)
        cross += families[family]["minhash_cross_split"]["n_at_or_above_threshold"]
        within += families[family]["minhash_within_reference"]["n_at_or_above_threshold"]
        n_t += len(tgt)
        n_r += len(ref)
    return {
        "minhash_threshold": _q(MINHASH_THRESHOLD),
        "minhash_num_perm": MINHASH_NUM_PERM,
        "minhash_share_at_or_above_threshold_cross_split": _ratio(cross, n_t),
        "minhash_share_at_or_above_threshold_within_reference": _ratio(within, n_r),
        "families": families,
    }


def _cluster_ids(
    reference: Sequence[TaskInstance], targets: Sequence[TaskInstance]
) -> dict[str, Any]:
    """Cluster identifiers of the target that also occur in the reference, per family."""
    families: dict[str, Any] = {}
    shared_items = 0
    for family in sorted({it.family for it in targets}):
        ref = {it.cluster_id for it in reference if it.family == family}
        tgt = [it for it in targets if it.family == family]
        in_shared = sum(1 for it in tgt if it.cluster_id in ref)
        shared_items += in_shared
        families[family] = {
            "n_reference_clusters": len(ref),
            "n_target_clusters": len({it.cluster_id for it in tgt}),
            "n_target_clusters_in_reference": len({it.cluster_id for it in tgt} & ref),
            "n_target_items_in_a_reference_cluster": in_shared,
            "share_target_items_in_a_reference_cluster": _ratio(in_shared, len(tgt)),
        }
    return {
        "n_target_items_in_a_reference_cluster": shared_items,
        "share_target_items_in_a_reference_cluster": _ratio(shared_items, len(targets)),
        "families": families,
    }


def frame_split(prompt: str, splits: Sequence[str] = HELDOUT_SPLITS) -> str | None:
    """The split whose frame the prompt carries: opening line and closing request. None if not one."""
    found = [
        split
        for split in splits
        if prompt.startswith(SPLIT_NARRATIVE_FRAMING[split]["context"])
        and prompt.endswith(SPLIT_NARRATIVE_FRAMING[split]["ask"])
    ]
    return found[0] if len(found) == 1 else None


def _split_frame(
    reference: str,
    target: str,
    ref_items: Sequence[TaskInstance],
    tgt_items: Sequence[TaskInstance],
) -> dict[str, Any]:
    """How many prompts name their own split through the frame, and whether the frames differ."""
    pair = (reference, target)
    named = {
        split: sum(1 for it in items if frame_split(it.prompt_pt, pair) == split)
        for split, items in ((reference, ref_items), (target, tgt_items))
    }
    n = len(ref_items) + len(tgt_items)
    fields = ("context", "doc_ref", "ask")
    return {
        "fields_compared": list(fields),
        "fields_equal_in_both_splits": [
            f
            for f in fields
            if SPLIT_NARRATIVE_FRAMING[reference][f] == SPLIT_NARRATIVE_FRAMING[target][f]
        ],
        "channels_in_both_splits": len(
            set(SPLIT_NARRATIVE_FRAMING[reference]["channel"])
            & set(SPLIT_NARRATIVE_FRAMING[target]["channel"])
        ),
        "n_prompts": n,
        "n_prompts_naming_their_own_split": sum(named.values()),
        "share_prompts_naming_their_own_split": _ratio(sum(named.values()), n),
    }


def _population(items: Sequence[TaskInstance], trajectories: Sequence[TemporalTrajectory]) -> dict:
    families: dict[str, Any] = {}
    for family in sorted({it.family for it in items}):
        members = [it for it in items if it.family == family]
        families[family] = {
            "n_items": len(members),
            "n_clusters": len({it.cluster_id for it in members}),
            "n_decision_tuples": len({_decision_tuple(it) for it in members}),
            "n_configurations": len({_decision_tuple(it, drop_amounts=True) for it in members}),
            "items_by_as_of_year": dict(
                sorted(Counter(str(it.as_of.year) for it in members).items())
            ),
        }
    treated = [tr for tr in trajectories if not tr.is_null_flip_control]
    return {
        "n_items": len(items),
        "n_trajectories": len(trajectories),
        "n_treated_trajectories": len(treated),
        "n_control_trajectories": len(trajectories) - len(treated),
        "n_t7_cells_present": len({t7_cell(tr) for tr in treated}),
        "families": families,
    }


def _require_split(split: str) -> None:
    if split not in HELDOUT_SPLITS:
        raise HeldoutError(
            f"the held-out measurement is defined for {HELDOUT_SPLITS} only; got {split!r}"
        )


def _generate(split: str) -> tuple[list[TaskInstance], list[TemporalTrajectory]]:
    _require_split(split)
    return generate_full_split(
        split=split,  # type: ignore[arg-type]
        seed=SPLIT_SEEDS[split],
        n_per_family=POPULATION_N_PER_FAMILY,
    )


def build_heldout_manifest(reference: str = "dev", target: str = "val_cal") -> dict[str, Any]:
    """Population, held-out levels and prompt similarity of `target` against `reference`."""
    for split in (reference, target):
        _require_split(split)  # both, before either is generated
    if reference == target:
        raise HeldoutError("reference and target must be two different splits")
    ref_items, ref_traj = _generate(reference)
    tgt_items, tgt_traj = _generate(target)
    return {
        "schema_version": SCHEMA_VERSION,
        "decision": "D052",
        "reference_split": reference,
        "target_split": target,
        "n_per_family": POPULATION_N_PER_FAMILY,
        "seeds": {reference: SPLIT_SEEDS[reference], target: SPLIT_SEEDS[target]},
        "population": {
            reference: _population(ref_items, ref_traj),
            target: _population(tgt_items, tgt_traj),
        },
        "heldout_levels": _level_counts(ref_items, tgt_items),
        "t7_cells": _t7_cells(ref_traj, tgt_traj),
        "cluster_ids": _cluster_ids(ref_items, tgt_items),
        "split_frame": _split_frame(reference, target, ref_items, tgt_items),
        "prompt_similarity": prompt_similarity(ref_items, tgt_items),
        "not_measured": {
            "test_frozen": (
                "not generated here; the only committed figures on it are those of "
                "data/manifests/leak_probe.json (DECISIONS.md D052)"
            )
        },
    }


def render_manifest(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
