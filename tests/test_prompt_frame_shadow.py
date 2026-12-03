"""The shadow frame comparison changes no prompt and builds no `test_frozen` item (D082).

The full rebuild is `make prompt-frame-shadow-check` (about a minute; not part of validate).
These tests hold the rewrite to the lane's committed hashes on the families that are cheap to
build, and hold the committed manifest and packet to each other.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import random
import sys
from pathlib import Path

import pytest

from contabench.audit.provenance import hash_split
from contabench.generators import suite

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "prompt_frame_shadow.py"


def _load():
    spec = importlib.util.spec_from_file_location("prompt_frame_shadow", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["prompt_frame_shadow"] = module
    spec.loader.exec_module(module)
    return module


shadow = _load()
MANIFEST = json.loads((ROOT / shadow.MANIFEST_REL).read_text(encoding="utf-8"))
REFERENCE = json.loads((ROOT / shadow.LANE_REFERENCE_REL).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def dev_t6():
    rng = random.Random(suite.SPLIT_SEEDS["dev"])
    return suite.generate_t6_transition(rng, "dev", 12)


def test_the_script_names_no_split_but_dev_and_val_cal_and_refuses_the_rest():
    assert shadow.SHADOW_SPLITS == ("dev", "val_cal")
    with pytest.raises(shadow.ShadowError, match="D058"):
        shadow.cnpj_seed("test_frozen", 10_000, 0)
    item = suite.generate_t6_transition(random.Random(1), "dev", 1)[0]
    frozen = item.model_copy(update={"split": "test_frozen"})
    with pytest.raises(shadow.ShadowError):
        shadow.shadow_item(frozen, shadow.candidates()["lane_v2"])
    # No call in the script passes the frozen split to a generator: the only uses of the name
    # are constants of the tree's frame read through `_v1` and the lane's marker lists.
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and any(isinstance(a, ast.Constant) and a.value == "test_frozen" for a in node.args)
    ]
    assert {getattr(c.func, "id", None) for c in calls} <= {"_v1", "frozenset"}
    assert MANIFEST["test_frozen"] == {
        "built": False,
        "measured": [],
        "statement": MANIFEST["test_frozen"]["statement"],
    }


def test_the_rewrite_leaves_the_production_item_and_gold_alone(dev_t6):
    before = [it.model_dump_json() for it in dev_t6]
    frame = shadow.candidates()["lane_v2"]
    after = [shadow.shadow_item(it, frame) for it in dev_t6]
    assert [it.model_dump_json() for it in dev_t6] == before
    report = shadow.changes(dev_t6, after)
    assert report["n_prompts_changed"] == len(dev_t6)
    assert report["untouched"]["n_items_where_any_of_it_differs"] == 0
    for old, new in zip(dev_t6, after, strict=True):
        assert new.ground_truth == old.ground_truth and new.proof_dag == old.proof_dag
        assert new.prompt_pt.startswith("Caso fiscal (DOC-T6-")
        assert new.prompt_pt.endswith(suite.SPLIT_NARRATIVE_FRAMING["test_frozen"]["ask"])
        assert not shadow.split_name_tokens(new.prompt_pt)
        assert shadow.split_name_tokens(old.prompt_pt)


def test_the_rewrite_stops_on_an_item_the_generator_did_not_write(dev_t6):
    frame = shadow.candidates()["lane_v2"]
    item = dev_t6[0]
    for update in (
        {"prompt_pt": item.prompt_pt.replace("NF-DEV", "NF-XXX")},
        {"prompt_pt": item.prompt_pt + "\nmais uma linha"},
        {"facts": {**item.facts, "cnpj": "99.000.001/0001-00"}},
        {"facts": {**item.facts, "entity": "Outra 0000 Comercio Ltda"}},
        {"signature_sha256": "0" * 64},
    ):
        with pytest.raises(shadow.ShadowError):
            shadow.shadow_item(item.model_copy(update=update), frame)


@pytest.mark.parametrize("split", ["dev", "val_cal"])
@pytest.mark.parametrize(
    ("family", "generator"),
    [
        ("T1_ncm_rgi", suite.generate_t1_ncm),
        ("T4_iss_lc116", suite.generate_t4_iss),
    ],
)
def test_one_family_rewritten_equals_the_hashes_the_lane_committed(split, family, generator):
    """The first family drawn from the split's stream is T1; T4 is drawn alone on its own stream
    only in this test, so it is compared on what the frame leaves alone and on the lane's shape."""
    items = generator(random.Random(suite.SPLIT_SEEDS[split]), split, 100)
    frame = shadow.candidates()["lane_v2"]
    rewritten = [shadow.shadow_item(it, frame) for it in items]
    got = hash_split(rewritten, [])["families"][family]
    committed = json.loads((ROOT / shadow.GOLD_MANIFEST_REL).read_text(encoding="utf-8"))
    is_the_splits_draw = (
        hash_split(items, [])["families"][family]["items_sha256"]
        == committed["splits"][split]["families"][family]["items_sha256"]
    )
    assert is_the_splits_draw == (family == "T1_ncm_rgi")
    if is_the_splits_draw:
        # The lane's hashes carry the registry wordings of its date; D131 narrowed some, and the
        # record of what it moved gives them back. Without that the hashes differ.
        restored, _ = shadow.split_with_the_wordings_of_the_lane(rewritten, [])
        lane_era = hash_split(restored, [])["families"][family]
        assert lane_era == REFERENCE["gold_hashes_splits"][split]["families"][family]
        assert got != lane_era
    assert got["gold_sha256"] == hash_split(items, [])["families"][family]["gold_sha256"]
    assert got["inputs_sha256"] != hash_split(items, [])["families"][family]["inputs_sha256"]


def test_restoring_the_lane_wordings_touches_two_fields_and_stops_on_an_unknown_wording(dev_t6):
    moved = shadow.wordings_moved_since_the_lane()
    changed = 0
    for item in dev_t6:
        back = shadow.with_the_wordings_of_the_lane(item, moved)
        a, b = item.model_dump(mode="json"), back.model_dump(mode="json")
        assert {k for k in a if a[k] != b[k]} <= {"proof_dag", "statute_context"}
        assert back.ground_truth == item.ground_truth
        for old, new in zip(item.proof_dag, back.proof_dag, strict=True):
            assert old.model_copy(update={"citation": new.citation}) == new
        changed += a != b
    assert changed
    cited = next(it for it in dev_t6 if any(s.rule_id in moved for s in it.proof_dag))
    steps = [
        s.model_copy(update={"citation": s.citation + " & art. 1"}) if s.rule_id in moved else s
        for s in cited.proof_dag
    ]
    with pytest.raises(shadow.ShadowError):
        shadow.with_the_wordings_of_the_lane(cited.model_copy(update={"proof_dag": steps}), moved)


def test_committed_manifest_says_what_the_packet_and_the_lane_reference_say():
    lane = MANIFEST["candidates"]["lane_v2"]
    assert lane["lane_cross_check"]["n_values_different"] == 0
    restored = lane["lane_cross_check"]["wordings_restored_before_comparing"]
    assert restored["n_values_different_without_restoring"] > 0
    assert restored["rules"] == sorted(shadow.wordings_moved_since_the_lane())
    assert lane["lane_cross_check"]["n_values_compared"] > 0
    assert MANIFEST["lane"]["commit"] == REFERENCE["lane_commit"] == shadow.LANE_COMMIT
    assert MANIFEST["lane"]["merged"] is False
    packet = (ROOT / shadow.PACKET_REL).read_text(encoding="utf-8")
    assert shadow.splice_packet(packet, shadow.packet_block(MANIFEST)) == packet
    for name, cand in MANIFEST["candidates"].items():
        assert cand["frame"] == {
            k: v
            for k, v in shadow.candidates()[name].items()
            if k not in ("what", "held_to_lane_hashes")
        }
        assert cand["frame_sha256"] == shadow.frame_sha256(shadow.candidates()[name])
        for split in shadow.SHADOW_SPLITS:
            assert cand["hash_moves"][split]["n_gold_sha256_moved"] == 0
            assert cand["changes"][split]["untouched"]["n_items_where_any_of_it_differs"] == 0
    # The unflattering reading stays in the manifest: one frame does not make the guess blind.
    guess = lane["split_markers"]["split_guess"]
    assert guess["n_right"] + guess["n_wrong"] + guess["n_undecided"] == 1820
    assert {e["id"] for e in MANIFEST["evidence_missing"]} >= {
        "test-frozen-under-the-frame",
        "model-behaviour",
        "wording",
    }


def test_no_authorization_exists_and_the_tree_frame_is_still_per_split():
    from contabench.frozen import authorizations

    text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert authorizations(text) == []
    assert not (ROOT / "src" / "contabench" / "generators" / "prompt_frame.py").exists()
    asks = {suite.SPLIT_NARRATIVE_FRAMING[s]["ask"] for s in ("dev", "val_cal", "test_frozen")}
    assert len(asks) == 3
    assert MANIFEST["production"]["split_markers"]["n_prompts_with_a_split_name_token"] == 1820
