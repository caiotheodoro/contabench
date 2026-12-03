"""The positioning of the number-only floor decides nothing and carries no typed figure (D088).

The full rebuild is `make number-only-positioning-check` (about a minute; not part of
validate). These tests hold the committed manifest to the two artifacts it reads, the document
block to the manifest, the hand-written text to carrying no figure and to the readings it
states, and the script to building no `test_frozen` item.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from contabench.generators.suite import SPLIT_SEEDS, TARGET_FIELDS
from contabench.harness.number_only import (
    BLIND_COPY_ARM,
    BLIND_SCALED_ARM,
    NUMBER_ONLY_ARM,
    PUBLIC_SPLITS,
    SCALED_ARM,
    run_number_arm,
)
from contabench.harness.summaries import FLOOR_ARMS

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "number_only_positioning.py"


def _load():
    spec = importlib.util.spec_from_file_location("number_only_positioning", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["number_only_positioning"] = module
    spec.loader.exec_module(module)
    return module


pos = _load()
MANIFEST = json.loads((ROOT / pos.MANIFEST_REL).read_text(encoding="utf-8"))
DOC = (ROOT / pos.DOC_REL).read_text(encoding="utf-8")
READINGS = {"lower", "higher", "not_separated"}


def _by_target(section: str) -> dict[str, dict]:
    return {block["target_split"]: block for block in MANIFEST[section]}


# --- the manifest is of the committed artifacts and of this tree's public items ---


def test_manifest_names_the_bytes_of_the_artifacts_and_items_it_was_built_from():
    inputs = MANIFEST["inputs"]
    for rel in (pos.FLOOR_REL, pos.AUDIT_REL):
        assert inputs[rel] == hashlib.sha256((ROOT / rel).read_bytes()).hexdigest(), (
            f"{rel} changed; run make number-only-positioning"
        )
    gold = json.loads((ROOT / pos.GOLD_REL).read_text(encoding="utf-8"))
    assert inputs["tasks_jsonl_sha256"] == {
        split: gold["splits"][split]["tasks_jsonl_sha256"] for split in PUBLIC_SPLITS
    }, "dev or val_cal moved; run make number-only-positioning"


def test_the_reading_of_the_two_artifacts_is_rebuilt_from_them():
    floor = json.loads((ROOT / pos.FLOOR_REL).read_text(encoding="utf-8"))
    audit = json.loads((ROOT / pos.AUDIT_REL).read_text(encoding="utf-8"))
    assert pos.artifact_reading(floor, audit) == MANIFEST["artifact_reading"]


def test_the_routes_of_one_direction_are_rebuilt_from_the_generator():
    # The cheap section of the build, on one direction: a moved generator or scorer shows here
    # without the bootstrap.
    items, ref = pos._public("val_cal"), pos._public("dev")
    assert pos._routes_direction("val_cal", "dev", items, ref) == _by_target("routes")["val_cal"]


def test_document_block_is_what_the_manifest_renders():
    assert pos.doc_with_block(DOC, pos.render_block(MANIFEST)) == DOC
    assert pos.render_manifest(MANIFEST) == (ROOT / pos.MANIFEST_REL).read_text(encoding="utf-8")


# --- it decides nothing and builds no test_frozen item ---


def test_it_decides_nothing_and_the_draft_registers_no_number_arm():
    assert MANIFEST["decides_nothing"] is True
    assert set(MANIFEST["not_measured"]) == {"test_frozen", "models"}
    prereg = (ROOT / "PRE-REGISTRATION.md").read_text(encoding="utf-8")
    assert "number_only" not in prereg and "number_blind" not in prereg
    assert "G-g" not in prereg  # the candidate guard of section E4 is in no frozen text


def test_the_script_generates_public_splits_and_stand_ins_only():
    with pytest.raises(pos.PositioningError, match="D058"):
        pos._public("test_frozen")
    with pytest.raises(pos.PositioningError):
        pos._stand_in(SPLIT_SEEDS["test_frozen"])
    assert pos.STAND_IN_SOURCE in PUBLIC_SPLITS
    assert not set(pos.STAND_IN_SEEDS) & set(SPLIT_SEEDS.values())
    assert MANIFEST["parameters"]["stand_in_seeds"] == list(pos.STAND_IN_SEEDS)
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            values = [*node.args, *(k.value for k in node.keywords)]
            assert not any(
                isinstance(v, ast.Constant) and v.value == "test_frozen" for v in values
            ), "no call in the script names the frozen split"
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "generate_full_split":
            assert not any(k.arg == "frozen_access" for k in node.keywords)


def test_the_restated_answer_is_the_arm_s_answer():
    items, ref = pos._public("val_cal"), pos._public("dev")
    table = pos.arm_module._reference_table(ref)
    for arm, scaled in ((NUMBER_ONLY_ARM, False), (SCALED_ARM, True), (BLIND_SCALED_ARM, True)):
        theirs = run_number_arm(arm, items, ref, draw=3)
        mine = [
            pos.answer_from(
                it, pos.arm_module._pick(pos.read_header(it), table, arm, 3), arm, scaled
            )
            for it in items
        ]
        assert [p.model_dump() for p in mine] == [p.model_dump() for p in theirs]
    assert MANIFEST["restatement_held_to_run_number_arm"]["n_answers_compared"] > 0


def test_paired_difference_says_a_direction_only_when_the_interval_excludes_zero():
    clusters = [f"c{i // 2}" for i in range(40)]
    apart = pos.paired_difference([1.0] * 40, [3.0 + (i % 3) for i in range(40)], clusters, 200)
    assert apart["reading"] == "lower" and apart["ci_high"] < 0
    same = pos.paired_difference(
        [float(i % 2) for i in range(40)], [float((i + 1) % 2) for i in range(40)], clusters, 200
    )
    assert same["reading"] == "not_separated" and same["ci_low"] <= 0 <= same["ci_high"]
    for pair in MANIFEST["paired"]:
        for arm in (NUMBER_ONLY_ARM, SCALED_ARM):
            for row in pair["overall"][arm]["minus"].values():
                assert row["reading"] in READINGS
                assert (row["reading"] == "lower") == (row["ci_high"] < 0)
                assert (row["reading"] == "higher") == (row["ci_low"] > 0)


# --- the hand-written text carries no figure ---

_ALLOWED = re.compile(
    r"D0\d\d|\bT[1-7]\b|\b[BEF]\d{1,2}\b|\bH[1-6]\b|issues? \d+|section \d+|sha256|"
    r"(?m:^\d+\. )"
)


def test_hand_written_text_carries_no_figure():
    start = DOC.index(pos.BLOCK_BEGIN)
    end = DOC.index(pos.BLOCK_END) + len(pos.BLOCK_END)
    hand = DOC[:start] + DOC[end:]
    left = re.findall(r"[^\n]*\d[^\n]*", _ALLOWED.sub("", hand))
    assert not left, f"a figure typed outside the generated block: {left[:3]}"
    # The check has teeth: a count typed into the prose is seen.
    assert re.search(r"\d", _ALLOWED.sub("", hand + "\nthe arm gets 76 of them\n"))


# --- the readings section C and D state, pinned to the manifest ---


def test_c1_the_scaled_arm_is_lower_than_its_control_on_every_draw_and_both_splits():
    for pair in MANIFEST["paired"]:
        scaled = pair["overall"][SCALED_ARM]
        assert scaled["minus"][BLIND_SCALED_ARM]["reading"] == "lower"
        draws = scaled["minus_control_over_draws"]
        assert draws["readings"] == {"lower": draws["n_draws"], "not_separated": 0, "higher": 0}


def test_c2_the_order_against_the_floors_is_the_one_d078_states():
    for pair in MANIFEST["paired"]:
        minus = pair["overall"][SCALED_ARM]["minus"]
        assert {a for a in FLOOR_ARMS if minus[a]["reading"] == "lower"} == {
            "schema_only",
            "flag_everything",
            "zero_tax_floor",
        }
        assert {a for a in FLOOR_ARMS if minus[a]["reading"] == "higher"} == {
            "oracle_engine",
            "stale_law",
            "always_abstain",
        }
        # The plain copy loses to every floor and is not separated from its own control.
        plain = pair["overall"][NUMBER_ONLY_ARM]["minus"]
        assert all(plain[a]["reading"] == "higher" for a in FLOOR_ARMS)
        assert plain[BLIND_COPY_ARM]["reading"] == "not_separated"
    # The comparison section C calls weaker: on one split the separate intervals overlap.
    separate = {
        d["target_split"]: d["arms"][SCALED_ARM]["against"]["always_abstain"]
        for d in MANIFEST["artifact_reading"]["directions"]
    }
    assert "higher_intervals_overlap" in separate.values()


def test_c3_c4_per_family_the_arm_is_never_lower_than_stale_law_and_not_always_below_control():
    for pair in MANIFEST["paired"]:
        assert pair["families_scaled_lower_than"]["stale_law"] == []
        lower = pair["families_scaled_lower_than"][BLIND_SCALED_ARM]
        assert lower and len(lower) < len(pair["by_family"])
        for family in ("T1_ncm_rgi", "T3_simples_nacional", "T5_nfse_audit"):
            assert family in lower


def test_c5_d_on_t5_and_t2_the_number_gives_what_the_facts_copy_does_not():
    for block in MANIFEST["routes"]:
        t5 = block["families"]["T5_nfse_audit"]["answers"]
        for field in TARGET_FIELDS["T5_nfse_audit"]:
            assert t5[field]["number_alone"] > t5[field]["both"] + t5[field]["facts_alone"]
        t2 = block["families"]["T2_fiscal_coding"]
        assert t2["n_items_with_a_reference_item_of_equal_configuration"] == 0
        # and on T1 the facts give part of it too: a second route
        t1 = block["families"]["T1_ncm_rgi"]["answers"]["ncm_8"]
        assert t1["both"] > 0 and t1["number_alone"] > 0
        for row in block["families"].values():
            for cell in row["answers"].values():
                assert sum(cell.values()) == row["n_items"]
    cls = {
        (r["family"], r["field"]): r
        for r in MANIFEST["artifact_reading"]["class_policy_beside_copy"]["fields"]
    }
    valid, codes = cls[("T5_nfse_audit", "is_valid")], cls[("T5_nfse_audit", "defect_codes")]
    assert valid["class_and_date"] == valid["n_items"]
    assert 2 * codes["class_and_date"] > codes["n_items"]
    assert valid["relation"] == codes["relation"] == "class_above_copy"


def test_c6_with_the_numbers_permuted_the_arm_is_at_the_level_of_its_control():
    floor = json.loads((ROOT / pos.FLOOR_REL).read_text(encoding="utf-8"))
    for block, direction in zip(MANIFEST["permuted_number"], floor["directions"], strict=True):
        assert block["scaled_arm_against_permuted"] == "below_every_draw"
        permuted = block["efl_bps_scaled_mean"]
        blind = direction["controls_over_draws"]["arms"][BLIND_SCALED_ARM][
            "efl_bps_audit_strict_mean"
        ]
        assert permuted["min"] <= blind["max"] and blind["min"] <= permuted["max"]
        for row in block["fields"]:
            # Every field the number is worth by the control is worth it by the permutation.
            if row["by_number"] > row["blind_max"]:
                assert row["by_number_against_permuted"] == "above_every_draw"
            assert (
                row["permuted_min"] <= row["blind_max"] and row["blind_min"] <= row["permuted_max"]
            )


def test_c7_the_reference_rule_moves_the_level_on_every_stand_in():
    rules = MANIFEST["stand_in_reference_rules"]
    n = len(rules["stand_ins"])
    assert n == len(pos.STAND_IN_SEEDS)
    for s in rules["stand_ins"]:
        agree = s["rules"]["agree_or_abstain"]
        assert agree["n_abstained"] > agree["n_answered"]
        for split in PUBLIC_SPLITS:
            assert agree["efl_bps"]["mean"] < s["rules"][split]["efl_bps"]["mean"]
            assert s["rules"][split]["n_abstained"] == 0
            assert s["rules"][split]["against_blind_draws"] == "below_every_draw"
        assert s["n_items"] + s["n_removed_for_repeating_dev_or_val_cal"] == s["n_drawn"]
        assert s["n_removed_for_repeating_dev_or_val_cal"] == 0  # D088 says none was removed
    across = rules["across_stand_ins"]
    assert across["agree_or_abstain"]["stand_ins_with_lower_loss_than"]["always_abstain"] == n
    for split in PUBLIC_SPLITS:
        assert across[split]["stand_ins_with_lower_loss_than"]["always_abstain"] == 0
        assert across[split]["stand_ins_with_lower_loss_than"]["stale_law"] == 0
        assert across[split]["stand_ins_with_higher_loss_than"]["stale_law"] == n


def test_c8_beyond_the_reference_range_the_copy_is_silent_and_the_class_is_not():
    beyond = MANIFEST["beyond_reference_range"]["families"]
    cls = {
        (r["family"], r["field"]): r["class_and_date"]
        for r in MANIFEST["artifact_reading"]["class_policy_beside_copy"]["fields"]
    }
    for row in beyond.values():
        assert row["n_items_beyond_range"] > 0
        assert row["n_answered_by_same_number_copy"] == 0
    for family, field in (
        ("T1_ncm_rgi", "ncm_8"),
        ("T5_nfse_audit", "is_valid"),
        ("T5_nfse_audit", "defect_codes"),
    ):
        cell = beyond[family]["fields"][field]
        # The level the audit measures inside the range, on as many items.
        assert beyond[family]["n_items_beyond_range"] == pos.N_PER_FAMILY
        assert cell["class_and_date_hits"] == cls[(family, field)]


def test_the_document_names_every_section_it_reads_and_every_option():
    block = pos.render_block(MANIFEST)
    for n in range(1, 8):
        assert f"### B{n}. " in block
    for heading in ("### E1.", "### E2.", "### E3.", "### E4.", "### E5.", "| F11 |"):
        assert heading in DOC
    assert "It is not in `PRE-REGISTRATION.md`" in " ".join(DOC.split())
