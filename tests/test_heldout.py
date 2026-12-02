"""Held-out levels, split frame and prompt similarity on `dev` and `val_cal` (DECISIONS D052)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from contabench import cli
from contabench.audit import heldout
from contabench.audit.contamination import (
    _decision_tuple,
    _shingles,
    exact_jaccard,
    minhash_signature,
)
from contabench.cli import app
from contabench.generators import suite
from contabench.generators.suite import generate_full_split

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "data/manifests/heldout_dev_val_cal.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
DOC = (ROOT / "docs/SAMPLING.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def small():
    return {split: generate_full_split(split, n_per_family=12) for split in ("dev", "val_cal")}


def test_levels_are_exhaustive_ordered_and_agree_with_the_leak_probe_tuple(small) -> None:
    dev, val = small["dev"][0], small["val_cal"][0]
    levels = heldout.heldout_levels(dev, val)
    assert set(levels) == {it.task_id for it in val}
    assert set(levels.values()) <= set(heldout.LEVELS)
    dev_tuples = {_decision_tuple(it) for it in dev}
    for it in val:
        assert (levels[it.task_id] == "repeat") == (_decision_tuple(it) in dev_tuples)
    # An item is a repeat of itself; with one amount changed it is a known case with new amounts;
    # with a new date it is a new configuration.
    target = next(it for it in dev if it.family == "T6_transition_calc")
    assert heldout.heldout_levels([target], [target]) == {target.task_id: "repeat"}
    amount_key = next(
        k for k, v in target.facts.items() if isinstance(v, str) and v.replace(".", "").isdigit()
    )
    moved = target.model_copy(update={"facts": {**target.facts, amount_key: "123456.78"}})
    assert heldout.heldout_levels([target], [moved]) == {target.task_id: "new_amounts"}
    redated = target.model_copy(update={"as_of": target.as_of.replace(year=target.as_of.year + 1)})
    assert heldout.heldout_levels([target], [redated]) == {target.task_id: "new_configuration"}


def test_signature_cache_equals_the_leak_probe_signature(small) -> None:
    cache = heldout._SignatureCache()
    for it in small["dev"][0][::7]:
        assert cache.signature(frozenset(_shingles(it.prompt_pt))) == minhash_signature(
            it.prompt_pt, heldout.MINHASH_NUM_PERM
        )
    assert cache.signature(frozenset()) == (0,) * heldout.MINHASH_NUM_PERM


def test_similarity_baseline_leaves_the_item_and_its_trajectory_out(small) -> None:
    dev = small["dev"][0]
    t1 = [it for it in dev if it.family == "T1_ncm_rgi"]
    t7 = [it for it in dev if it.family == "T7_temporal_trajectories"]
    # A set compared with itself: without the exclusion every nearest neighbour would be 1.0.
    for members in (t1, t7):
        fam = heldout._family_similarity(members, members)
        assert fam["nearest_jaccard_within_reference"]["max"] != "1.0000"
        assert fam["template_shingles_reference_only"] == 0
    brute = max(exact_jaccard(t1[0].prompt_pt, other.prompt_pt) for other in t1[1:])
    keyed = [(it.task_id, frozenset(_shingles(it.prompt_pt))) for it in t1]
    assert heldout._nearest(keyed[:1], keyed)[0] == pytest.approx(brute)
    same_trajectory = [it for it in t7 if it.cluster_id == t7[0].cluster_id]
    assert len(same_trajectory) == 5
    assert {heldout._exclusion_key(it) for it in same_trajectory} == {t7[0].cluster_id}


def test_no_prompt_names_its_split_under_the_one_frame(small) -> None:
    # Until D058 every prompt named its split; `tests/test_prompt_frame.py` holds the full gate.
    for _split, (items, _) in small.items():
        assert not any(heldout.split_name_tokens(it.prompt_pt) for it in items)
    assert heldout.split_name_tokens("Auditoria (amostra de desenvolvimento) (NF-DEV-0001)")


def test_the_confirmatory_split_is_refused_before_it_is_generated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []

    def refuse(split: str, *args: object, **kwargs: object):
        asked.append(split)
        raise AssertionError(f"generated {split}")

    for module in (suite, heldout, cli):
        monkeypatch.setattr(module, "generate_full_split", refuse)
    for reference, target in (("dev", "test_frozen"), ("test_frozen", "val_cal")):
        with pytest.raises(heldout.HeldoutError, match="dev.*val_cal"):
            heldout.build_heldout_manifest(reference, target)
        result = CliRunner().invoke(app, ["heldout", "--reference", reference, "--target", target])
        assert result.exit_code == 2
    assert asked == []


def test_committed_manifest_is_current_and_holds_no_item_content() -> None:
    built = heldout.build_heldout_manifest()
    text = MANIFEST_PATH.read_text(encoding="utf-8")
    assert text == heldout.render_manifest(built)
    assert (MANIFEST["reference_split"], MANIFEST["target_split"]) == ("dev", "val_cal")
    assert set(MANIFEST["population"]) == {"dev", "val_cal"}
    assert "test_frozen" in MANIFEST["not_measured"]
    for leaked in ("prompt_pt", "ground_truth", "DADOS", "primary_tax_brl"):
        assert leaked not in text
    assert not re.search(r"\d{2}\.\d{3}\.\d{3}/\d{4}", text)  # no CNPJ
    levels = MANIFEST["heldout_levels"]
    assert sum(levels[level] for level in heldout.LEVELS) == levels["n_items"]
    for fam in levels["families"].values():
        assert sum(fam[level] for level in heldout.LEVELS) == fam["n_items"]


def test_sampling_doc_quotes_the_manifests() -> None:
    levels = MANIFEST["heldout_levels"]
    markers = MANIFEST["split_markers"]
    guess = markers["split_guess"]
    sim = MANIFEST["prompt_similarity"]
    clusters = MANIFEST["cluster_ids"]
    expected = [
        f"`{levels['repeat']}` of `{levels['n_items']}` `val_cal` items repeat a `dev` decision "
        f"tuple, `{levels['new_amounts']}` are a `dev` configuration with new amounts and "
        f"`{levels['new_configuration']}` are a new configuration",
        f"`{markers['n_prompts_with_a_split_name_token']}` of `{markers['n_prompts']}` prompts "
        "carry a word or phrase that names a split",
        f"right on `{guess['n_right']}`, wrong on `{guess['n_wrong']}` and undecided on "
        f"`{guess['n_undecided']}`",
        f"`{sim['minhash_share_at_or_above_threshold_cross_split']}` across the splits and "
        f"`{sim['minhash_share_at_or_above_threshold_within_reference']}` inside `dev`",
        f"`{clusters['n_target_items_in_a_reference_cluster']}` of `{levels['n_items']}` "
        "`val_cal` items sit in a cluster identifier that `dev` also uses",
    ]
    for sentence in expected:
        assert sentence in DOC, sentence
    for family, fam in sim["families"].items():
        row = (
            f"| `{family}` | `{fam['nearest_jaccard_cross_split']['median']}` "
            f"| `{fam['nearest_jaccard_within_reference']['median']}` "
            f"| `{fam['nearest_jaccard_variable_part_cross_split']['median']}` "
            f"| `{fam['nearest_jaccard_variable_part_within_reference']['median']}` |"
        )
        assert row in DOC, row

        # The reading in the doc: under one frame the constant text is the same in both splits.
        assert fam["template_shingles_reference_only"] == 0, family
        assert fam["template_shingles_target_only"] == 0, family
    subsets = json.loads((ROOT / "data/manifests/item_subsets.json").read_text(encoding="utf-8"))
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    entry = decisions[decisions.index("D052: Registered Item Subsets") :]
    for split in ("dev", "val_cal"):
        efl = subsets["splits"][split]["floor_width"]["stale_law"]["efl_bps_mean"]
        quoted = (
            f"between `{efl['replicate_min']:.2f}` and `{efl['replicate_max']:.2f}` on `{split}` "
            f"against `{efl['population']:.2f}`"
        )
        assert quoted in entry, quoted
    assert f"`{levels['repeat']}` repeats a `dev` decision tuple" in entry
    # D052's count of prompts naming their split is of frame version 1 (the manifest at
    # f0e8fd4); the figures of the one frame are quoted in D058.
    d058 = decisions[decisions.index("D058: One Prompt Frame") :]
    assert (
        f"`{markers['n_prompts_with_a_split_name_token']}` of `{markers['n_prompts']}` prompts "
        "carry a word or phrase that names a split"
    ) in d058
    for family, fam in markers["families"].items():
        g = fam["split_guess"]
        row = f"| `{family}` | `{g['n_right']}` | `{g['n_wrong']}` | `{g['n_undecided']}` |"
        assert row in DOC, row
    for split, entry in subsets["splits"].items():
        for arm, width in entry["floor_width"].items():
            efl = width["efl_bps_mean"]
            row = (
                f"| `{split}` | `{arm}` | `{efl['population']:.2f}` | `{efl['first10']:.2f}` "
                f"| `{efl['replicate_min']:.2f}` | `{efl['replicate_max']:.2f}` |"
            )
            assert row in DOC, row
