"""Seeded item subsets of `dev` and `val_cal` (DECISIONS D052). No model call, no `test_frozen`."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

import pytest
from typer.testing import CliRunner

from contabench import cli
from contabench.analysis import subset_width
from contabench.cli import app
from contabench.generators import item_subsets, suite
from contabench.generators.item_subsets import (
    PILOT_SUBSET_ID,
    REPLICATE_IDS,
    SUBSET_IDS,
    SUBSET_K,
    T7_FAMILY,
    SubsetError,
    population_units,
    replicate_pool,
    select_subset,
    select_units,
)
from contabench.generators.suite import generate_full_split
from contabench.harness import summaries

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "data/manifests/item_subsets.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def populations():
    return {split: generate_full_split(split, n_per_family=100) for split in ("dev", "val_cal")}


@pytest.fixture(scope="module")
def subsets(populations):
    return {
        (split, sid): select_subset(items, trajectories, split, sid)
        for split, (items, trajectories) in populations.items()
        for sid in SUBSET_IDS
    }


@pytest.fixture
def no_generation(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record every split a test tries to generate, and generate nothing."""
    asked: list[str] = []

    def refuse(split: str, *args: object, **kwargs: object):
        asked.append(split)
        raise AssertionError(f"generated {split}")

    for module in (suite, item_subsets, summaries, subset_width, cli):
        monkeypatch.setattr(module, "generate_full_split", refuse)
    return asked


def test_first10_is_the_pilot_subset(populations, subsets) -> None:
    for split, (items, trajectories) in populations.items():
        pilot_items, pilot_traj = summaries.pilot_subset(items, trajectories, SUBSET_K)
        subset = subsets[(split, PILOT_SUBSET_ID)]
        assert [it.model_dump_json() for it in subset.items] == [
            it.model_dump_json() for it in pilot_items
        ]
        assert [tr.trajectory_id for tr in subset.trajectories] == [
            tr.trajectory_id for tr in pilot_traj
        ]


def test_replicates_hold_k_units_per_family_and_never_overlap(populations, subsets) -> None:
    for split, (items, trajectories) in populations.items():
        families = sorted(population_units(items, trajectories))
        seen: dict[str, str] = {}
        for sid in SUBSET_IDS:
            subset = subsets[(split, sid)]
            assert Counter(u.family for u in subset.units) == dict.fromkeys(families, SUBSET_K)
            for unit in subset.units:
                assert unit.unit_id not in seen, (unit.unit_id, sid, seen.get(unit.unit_id))
                seen[unit.unit_id] = sid
            assert len(subset.task_ids) == len(set(subset.task_ids))


def test_t7_is_sampled_by_whole_trajectory(subsets) -> None:
    for subset in subsets.values():
        assert len(subset.trajectories) == SUBSET_K
        t7_items = [it.task_id for it in subset.items if it.family == T7_FAMILY]
        in_trajectories = [it.task_id for tr in subset.trajectories for it in tr.items]
        assert sorted(t7_items) == sorted(in_trajectories)
        assert all(len(tr.items) == 5 for tr in subset.trajectories)


def test_replicates_follow_the_strata_of_the_pool(populations, subsets) -> None:
    for split, (items, trajectories) in populations.items():
        for family, units in population_units(items, trajectories).items():
            pool = replicate_pool(units, split)
            step = len(pool) // SUBSET_K
            pool_strata = Counter(u.stratum for u in pool)
            for sid in REPLICATE_IDS:
                got = Counter(u.stratum for u in subsets[(split, sid)].units if u.family == family)
                for stratum, size in pool_strata.items():
                    # A systematic sample with this step takes size/step units, give or take one.
                    assert math.floor(size / step) - 1 <= got.get(stratum, 0), (family, sid)
                    assert got.get(stratum, 0) <= math.ceil(size / step), (family, sid, stratum)


def test_selection_is_deterministic_and_depends_on_seed_and_split(populations, subsets) -> None:
    items, trajectories = populations["dev"]
    again = select_subset(items, trajectories, "dev", "r1")
    assert again.items_sha256() == subsets[("dev", "r1")].items_sha256()
    fresh = item_subsets.item_subset("dev", "r1")
    assert fresh.task_ids_sha256() == again.task_ids_sha256()
    assert fresh.items_sha256() == again.items_sha256()
    units = population_units(items, trajectories)["T1_ncm_rgi"]
    base = [u.unit_id for u in select_units(units, "dev", "r1")]
    other_seed = [u.unit_id for u in select_units(units, "dev", "r1", design_seed=1)]
    assert base != other_seed
    assert len(set(base)) == len(set(other_seed)) == SUBSET_K
    # The split enters the stream: the same positions are not taken in both splits.
    positions = {
        split: [
            int(u.unit_id.rsplit("_", 1)[1])
            for u in subsets[(split, "r1")].units
            if u.family == "T1_ncm_rgi"
        ]
        for split in ("dev", "val_cal")
    }
    assert positions["dev"] != positions["val_cal"]


def test_selection_reads_no_fact_prompt_or_gold(populations, subsets) -> None:
    items, trajectories = populations["dev"]
    blank = {"facts": {}, "prompt_pt": "", "ground_truth": {}, "proof_dag": []}
    blank_items = [it.model_copy(update=blank) for it in items]
    by_id = {it.task_id: it for it in blank_items}
    blank_traj = [
        tr.model_copy(update={"items": [by_id[it.task_id] for it in tr.items]})
        for tr in trajectories
    ]
    for sid in SUBSET_IDS:
        blanked = select_subset(blank_items, blank_traj, "dev", sid)
        assert blanked.task_ids == subsets[("dev", sid)].task_ids


def test_a_short_pool_is_refused_not_shortened(populations) -> None:
    items, trajectories = populations["dev"]
    units = population_units(items, trajectories)["T1_ncm_rgi"]
    with pytest.raises(SubsetError, match="cannot give"):
        select_units(units[:40], "dev", "r1")
    with pytest.raises(SubsetError, match="were asked for"):
        select_units(units[:5], "dev", PILOT_SUBSET_ID)
    with pytest.raises(SubsetError, match="unknown subset"):
        select_units(units, "dev", "r6")
    with pytest.raises(SubsetError, match="not only of"):
        select_subset(items, trajectories, "val_cal", "r1")


def test_the_confirmatory_split_is_refused_before_it_is_generated(no_generation) -> None:
    with pytest.raises(SubsetError, match="dev.*val_cal"):
        item_subsets.item_subset("test_frozen", "r1")
    with pytest.raises(SubsetError, match="dev.*val_cal"):
        select_subset([], [], "test_frozen", "r1")
    with pytest.raises(SubsetError, match="dev.*val_cal"):
        select_units([], "test_frozen", PILOT_SUBSET_ID)
    with pytest.raises(SubsetError, match="test_frozen"):
        summaries.run_item_subset("test_frozen", 0, 100, "r1")
    runner = CliRunner()
    base = ["eval-llm", "--model-id", "synthetic/none", "--item-subset", "r1"]
    for extra in (
        ["--split", "test_frozen", "--confirm-single-use-test-999"],
        ["--split", "test_frozen"],
        ["--split", "dev", "--limit-per-family", "10"],
        ["--split", "dev", "--n-per-family", "60"],
    ):
        assert runner.invoke(app, [*base, *extra]).exit_code == 2, extra
    for sid in (PILOT_SUBSET_ID, "r6"):
        args = ["eval-llm", "--model-id", "synthetic/none", "--split", "dev", "--item-subset", sid]
        assert runner.invoke(app, args).exit_code == 2, sid
    assert no_generation == []


def test_a_run_on_a_replicate_records_it_and_the_pilot_rule_is_unchanged(
    tmp_path: Path, subsets
) -> None:
    model = "synthetic/subset-fixture"
    reply = json.dumps(
        {"primary_tax_brl": "1.00", "cited_rule_ids": [], "confidence": 0.5, "abstain": False}
    )
    prompts: list[str] = []

    def scripted(prompt: str) -> str:
        prompts.append(prompt)
        return reply

    def run(limit: int, item_subset: str | None) -> tuple[Path, dict]:
        cache = summaries.llm_cache_path(
            tmp_path, model, "arm0_parametric", "val_cal", 0, 0, limit, item_subset
        )
        summary = summaries.llm_run_summary(
            arm="arm0_parametric",
            model_id=model,
            split="val_cal",
            seed=0,
            prompt_variant=0,
            limit_per_family=limit,
            max_tokens=32000,
            cache_path=cache,
            completion_fn=scripted,
            item_subset=item_subset,
        )
        return cache, summary

    cache, summary = run(0, "r2")
    expected = subsets[("val_cal", "r2")]
    assert cache.name.endswith("_val_cal_s0_p0_sub-r2.jsonl")
    assert summary["item_subset"] == "r2" and summary["limit_per_family"] == 0
    assert summary["n_items"] == len(expected.items) == len(prompts)
    rows = [json.loads(ln) for ln in cache.read_text(encoding="utf-8").splitlines()]
    assert sorted(row["task_id"] for row in rows) == sorted(expected.task_ids)

    pilot_cache, pilot = run(10, None)
    assert pilot_cache.name.endswith("_val_cal_s0_p0_k10.jsonl")
    assert "item_subset" not in pilot
    assert pilot["n_items"] == len(subsets[("val_cal", PILOT_SUBSET_ID)].items)
    for limit, sid in ((10, "r1"), (0, PILOT_SUBSET_ID)):
        with pytest.raises(SubsetError):
            run(limit, sid)


def test_committed_manifest_is_current_and_holds_no_item_content() -> None:
    built = subset_width.build_item_subsets_manifest()
    assert MANIFEST_PATH.read_text(encoding="utf-8") == subset_width.render_manifest(built)
    assert set(MANIFEST["splits"]) == {"dev", "val_cal"}
    assert "test_frozen" in MANIFEST["not_sampled"]
    text = MANIFEST_PATH.read_text(encoding="utf-8")
    for leaked in ("prompt_pt", "ground_truth", "DADOS", "primary_tax_brl"):
        assert leaked not in text
    assert not re.search(r"\d{2}\.\d{3}\.\d{3}/\d{4}", text)  # no CNPJ
    for split in MANIFEST["splits"].values():
        assert split["replicates_pairwise_disjoint"] is True
        assert split["replicates_disjoint_from_first10"] is True
        assert set(split["subsets"]) == set(SUBSET_IDS)
        # The oracle is exact on every subset and the floors are not: the spread is not vacuous.
        width = split["floor_width"]
        assert width["oracle_engine"]["exact_accuracy"]["replicate_min"] == 1.0
        assert width["stale_law"]["efl_bps_mean"]["replicate_range"] > 0


def test_manifest_subsets_are_the_ones_the_sampler_returns(subsets) -> None:
    for (split, sid), subset in subsets.items():
        entry = MANIFEST["splits"][split]["subsets"][sid]
        assert entry["task_ids_sha256"] == subset.task_ids_sha256()
        assert entry["items_sha256"] == subset.items_sha256()
        listed = [uid for fam in entry["families"].values() for uid in fam["unit_ids"]]
        assert sorted(listed) == sorted(u.unit_id for u in subset.units)
