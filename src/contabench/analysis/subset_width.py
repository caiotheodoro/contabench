"""Item-subset manifest and the spread of the floor arms across subsets (DECISIONS D052).

`data/manifests/item_subsets.json` names the units of every registered subset of `dev` and
`val_cal` and reports, for each deterministic floor arm, the score on each subset beside the
score on the whole population. No model is involved: the floor arms are programs, so the spread
shown is what the choice of 10 units per family does to a fixed policy, and nothing else.

The manifest holds identifiers, counts, hashes and floor scores. No prompt, fact or gold value
leaves through it.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from typing import Any

from contabench.eval.loss import score_predictions
from contabench.generators.item_subsets import (
    DESIGN_SEED,
    DESIGN_VERSION,
    N_REPLICATES,
    PILOT_SUBSET_ID,
    POPULATION_N_PER_FAMILY,
    REPLICATE_IDS,
    SUBSET_IDS,
    SUBSET_K,
    SUBSET_SPLITS,
    T7_FAMILY,
    ItemSubset,
    population_units,
    replicate_pool,
    select_subset,
)
from contabench.generators.suite import SPLIT_SEEDS, generate_full_split
from contabench.harness.floors import run_floor_arm
from contabench.schema import ModelPrediction, TaskInstance

SCHEMA_VERSION = "1.0.0"
WIDTH_ARMS: tuple[str, ...] = (
    "oracle_engine",
    "stale_law",
    "schema_only",
    "flag_everything",
    "always_abstain",
    "zero_tax_floor",
)
WIDTH_PROFILE = "audit_strict"
WIDTH_BOOTSTRAP = 500


def _floor_scores(
    items: Sequence[TaskInstance], preds_by_arm: dict[str, dict[str, ModelPrediction]]
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for arm in WIDTH_ARMS:
        preds = [preds_by_arm[arm][it.task_id] for it in items]
        score = score_predictions(items, preds, WIDTH_PROFILE, n_bootstrap=WIDTH_BOOTSTRAP)
        efl = score["efl_bps"]
        out[arm] = {
            "exact_accuracy": score["exact_accuracy"],
            "efl_bps_mean": efl["mean"],
            "efl_bps_ci_low": efl["ci_low"],
            "efl_bps_ci_high": efl["ci_high"],
        }
    return out


def _subset_entry(
    subset: ItemSubset, preds_by_arm: dict[str, dict[str, ModelPrediction]]
) -> dict[str, Any]:
    families: dict[str, Any] = {}
    for family in sorted({u.family for u in subset.units}):
        units = [u for u in subset.units if u.family == family]
        members = [it for it in subset.items if it.family == family]
        families[family] = {
            "unit_ids": [u.unit_id for u in units],
            "n_units": len(units),
            "n_items": len(members),
            "n_clusters": len({it.cluster_id for it in members}),
            "units_by_stratum": dict(sorted(Counter(u.stratum for u in units).items())),
        }
    return {
        "n_units": len(subset.units),
        "n_items": len(subset.items),
        "n_trajectories": len(subset.trajectories),
        "n_clusters": len({it.cluster_id for it in subset.items}),
        "task_ids_sha256": subset.task_ids_sha256(),
        "items_sha256": subset.items_sha256(),
        "families": families,
        "floors": _floor_scores(subset.items, preds_by_arm),
    }


def _width(entries: dict[str, dict[str, Any]], population: dict[str, Any]) -> dict[str, Any]:
    """Per arm: the population score, the pilot subset's, and the range over the replicates."""
    out: dict[str, Any] = {}
    for arm in WIDTH_ARMS:
        per_metric: dict[str, Any] = {}
        for metric in ("exact_accuracy", "efl_bps_mean"):
            reps = [entries[r]["floors"][arm][metric] for r in REPLICATE_IDS]
            per_metric[metric] = {
                "population": population[arm][metric],
                PILOT_SUBSET_ID: entries[PILOT_SUBSET_ID]["floors"][arm][metric],
                "replicate_min": min(reps),
                "replicate_max": max(reps),
                "replicate_range": round(max(reps) - min(reps), 4),
            }
        out[arm] = per_metric
    return out


def _split_entry(split: str) -> dict[str, Any]:
    items, trajectories = generate_full_split(
        split=split,  # type: ignore[arg-type]
        seed=SPLIT_SEEDS[split],
        n_per_family=POPULATION_N_PER_FAMILY,
    )
    preds_by_arm = {arm: {p.task_id: p for p in run_floor_arm(arm, items)} for arm in WIDTH_ARMS}
    units = population_units(items, trajectories)
    population_floors = _floor_scores(items, preds_by_arm)
    subsets = {
        sid: _subset_entry(select_subset(items, trajectories, split, sid), preds_by_arm)
        for sid in SUBSET_IDS
    }
    replicate_units = [
        uid
        for r in REPLICATE_IDS
        for fam in subsets[r]["families"].values()
        for uid in fam["unit_ids"]
    ]
    pilot_units = {
        uid for fam in subsets[PILOT_SUBSET_ID]["families"].values() for uid in fam["unit_ids"]
    }
    return {
        "seed": SPLIT_SEEDS[split],
        "n_per_family": POPULATION_N_PER_FAMILY,
        "population": {
            "n_items": len(items),
            "n_trajectories": len(trajectories),
            "families": {
                family: {
                    "unit": "trajectory" if family == T7_FAMILY else "item",
                    "n_units": len(members),
                    "n_units_outside_first10": len(members) - SUBSET_K,
                    "replicate_step": len(replicate_pool(members, split)) // SUBSET_K,
                    "units_by_stratum": dict(sorted(Counter(u.stratum for u in members).items())),
                }
                for family, members in units.items()
            },
            "floors": population_floors,
        },
        "subsets": subsets,
        "replicates_pairwise_disjoint": len(replicate_units) == len(set(replicate_units)),
        "replicates_disjoint_from_first10": not (pilot_units & set(replicate_units)),
        "floor_width": _width(subsets, population_floors),
    }


def build_item_subsets_manifest() -> dict[str, Any]:
    """Everything a document may quote about the item subsets, for `dev` and `val_cal`."""
    return {
        "schema_version": SCHEMA_VERSION,
        "decision": "D052",
        "design": {
            "version": DESIGN_VERSION,
            "design_seed": DESIGN_SEED,
            "k_units_per_family": SUBSET_K,
            "n_replicates": N_REPLICATES,
            "subset_ids": list(SUBSET_IDS),
            "strata": {
                "T1-T6": "as_of year",
                T7_FAMILY: "trajectory kind (treated, export_null, era_held_null_<window>)",
            },
            "floor_profile": WIDTH_PROFILE,
            "floor_bootstrap_resamples": WIDTH_BOOTSTRAP,
        },
        "splits": {split: _split_entry(split) for split in SUBSET_SPLITS},
        "not_sampled": {
            "test_frozen": "no subset of the confirmatory split is defined (DECISIONS.md D052)"
        },
    }


def render_manifest(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
