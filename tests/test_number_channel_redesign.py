"""The redesign prototype of the printed number decides nothing and types no figure (D115).

The full rebuild is `make number-channel-redesign-check` (several minutes; not part of
validate). These tests hold the manifest to the artifacts it reads, the document block to the
manifest, the rewriting to touching nothing but the places that print the position, and the
readings of section C to the manifest.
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

from contabench.audit import contamination
from contabench.harness.number_only import PUBLIC_SPLITS, SCALED_ARM, run_number_arm

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "number_channel_redesign.py"


def _load():
    spec = importlib.util.spec_from_file_location("number_channel_redesign", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["number_channel_redesign"] = module
    spec.loader.exec_module(module)
    return module


red = _load()
MANIFEST = json.loads((ROOT / red.MANIFEST_REL).read_text(encoding="utf-8"))
DOC = (ROOT / red.DOC_REL).read_text(encoding="utf-8")
SUMMARY = MANIFEST["summary"]
N_DIRECTIONS = len(PUBLIC_SPLITS)


@pytest.fixture(scope="module")
def public():
    return {split: red._public(split) for split in PUBLIC_SPLITS}


def test_manifest_names_the_bytes_of_the_artifacts_and_items_it_was_built_from():
    inputs = MANIFEST["inputs"]
    for rel in (red.FLOOR_REL, red.AUDIT_REL):
        assert inputs[rel] == hashlib.sha256((ROOT / rel).read_bytes()).hexdigest(), (
            f"{rel} changed; run make number-channel-redesign"
        )
    gold = json.loads((ROOT / red.GOLD_REL).read_text(encoding="utf-8"))
    assert inputs["tasks_jsonl_sha256"] == {
        split: gold["splits"][split]["tasks_jsonl_sha256"] for split in PUBLIC_SPLITS
    }, "dev or val_cal moved; run make number-channel-redesign"


def test_document_block_is_what_the_manifest_renders():
    assert red.doc_with_block(DOC, red.render_block(MANIFEST)) == DOC
    assert red.render_manifest(MANIFEST) == (ROOT / red.MANIFEST_REL).read_text(encoding="utf-8")
    assert red.candidate_parameters(MANIFEST) == MANIFEST["candidate_parameters"]


def test_it_decides_nothing_and_no_frozen_text_names_it():
    assert MANIFEST["decides_nothing"] is True
    assert {"test_frozen", "models", "generator"} <= set(MANIFEST["not_measured"])
    for rel in ("PRE-REGISTRATION.md", "CONTRACTS.md"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "number_channel_redesign" not in text and "NUMBER_CHANNEL_REDESIGN" not in text
    assert "This document decides nothing" in DOC


def test_the_script_generates_and_rewrites_public_splits_only(public):
    with pytest.raises(red.RedesignError, match="D058"):
        red._public("test_frozen")
    item = public["dev"][0].model_copy(update={"split": "test_frozen"})
    with pytest.raises(red.RedesignError):
        red.redesign_item(item, red.Numbering(red.ALL_PERMUTED, 0, red._units(public)))
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            values = [*node.args, *(k.value for k in node.keywords)]
            assert not any(
                isinstance(v, ast.Constant) and v.value == "test_frozen" for v in values
            ), "no call in the script names the frozen split"
            assert getattr(node.func, "id", "") != "generate_full_split"


def test_a_rewriting_moves_the_places_and_nothing_else_and_is_deterministic(public):
    assert red.redesign(public, red.AS_PRINTED) == {s: list(v) for s, v in public.items()}
    for variant in red.CANDIDATES:
        once, again = red.redesign(public, variant), red.redesign(public, variant)
        assert once == again
        assert red.moves(public, once) == MANIFEST["variants"][variant]["moves"]
        for split in PUBLIC_SPLITS:
            for a, b in zip(public[split], once[split], strict=True):
                assert (a.task_id, a.cluster_id, a.ground_truth, a.proof_dag) == (
                    b.task_id,
                    b.cluster_id,
                    b.ground_truth,
                    b.proof_dag,
                )
                assert contamination._decision_tuple(a) == contamination._decision_tuple(b)
                changed = {k for k in a.facts if a.facts[k] != b.facts[k]}
                assert changed <= contamination._IDENTIFIER_KEYS
        assert once != red.redesign(public, variant, 1)  # the key matters


def test_the_copy_at_the_document_reference_is_the_arm_of_d078(public):
    items = red.redesign(public, red.ALL_PERMUTED)
    mine = red.copy_by_carrier(items["val_cal"], items["dev"], red.DOCUMENT_REFERENCE)
    theirs = run_number_arm(SCALED_ARM, items["val_cal"], items["dev"])
    assert [(p.abstained, p.predicted_tax_brl, p.predicted_fields) for p in mine] == [
        (p.abstained, p.predicted_tax_brl, p.predicted_fields) for p in theirs
    ]
    block = MANIFEST["variants"][red.ALL_PERMUTED]["attacks"][0]
    assert block["target_split"] == "val_cal"
    row = red._summary(items["val_cal"], mine)
    stored = block["copy_by"][red.DOCUMENT_REFERENCE]
    assert {k: stored[k] for k in row} == row
    assert MANIFEST["held_to_committed_artifacts"]["n_figures_compared"] > 0


_ALLOWED = re.compile(
    r"D0\d\d|D1\d\d|\bT[1-7]\b|\b[BEF]\d{1,2}\b|issues? \d+|section \d+|sha256|(?m:^\d+\. )"
)


def test_hand_written_text_carries_no_figure():
    start = DOC.index(red.BLOCK_BEGIN)
    end = DOC.index(red.BLOCK_END) + len(red.BLOCK_END)
    hand = DOC[:start] + DOC[end:]
    left = re.findall(r"[^\n]*\d[^\n]*", _ALLOWED.sub("", hand))
    assert not left, f"a figure typed outside the generated block: {left[:3]}"
    assert re.search(r"\d", _ALLOWED.sub("", hand + "\nthe rule held on 9 keys\n"))


# --- the readings of section C, pinned to the manifest ---


def _copies(variant: str, carrier: str) -> list[dict]:
    return [d["copy_by"][carrier] for d in MANIFEST["variants"][variant]["attacks"]]


def test_c1_as_printed_every_place_that_reads_every_family_gives_the_same_copy():
    base = _copies(red.AS_PRINTED, red.DOCUMENT_REFERENCE)
    for carrier in (red.ENTITY_NUMBER, red.CNPJ_RULE, red.CNPJ_RANK):
        for mine, ref in zip(_copies(red.AS_PRINTED, carrier), base, strict=True):
            assert (mine["efl_bps_mean"], mine["fields"]) == (ref["efl_bps_mean"], ref["fields"])
            assert (
                mine["minus_control_over_draws"]["readings"]["lower"] == red.NUMBER_ONLY_BLIND_DRAWS
            )
    assert not SUMMARY[red.AS_PRINTED]["rule_f_counts_only_holds_at_every_place"]


def test_c2_rewriting_the_reference_alone_leaves_the_other_places_open():
    per = SUMMARY[red.REFERENCE_PERMUTED]["by_carrier"]
    assert per[red.DOCUMENT_REFERENCE]["directions_with_loss_below_every_draw"] == 0
    for carrier in (red.ENTITY_NUMBER, red.CNPJ_RULE, red.CNPJ_RANK, red.LOT_CODE):
        assert not per[carrier]["rule_f_counts_only_holds"]
    for carrier in (red.ENTITY_NUMBER, red.CNPJ_RULE, red.CNPJ_RANK):
        assert per[carrier]["directions_with_loss_below_every_draw"] == N_DIRECTIONS
        assert _copies(red.REFERENCE_PERMUTED, carrier) == _copies(red.AS_PRINTED, carrier) or all(
            a["fields"] == b["fields"]
            for a, b in zip(
                _copies(red.REFERENCE_PERMUTED, carrier),
                _copies(red.AS_PRINTED, carrier),
                strict=True,
            )
        )


def test_c3_a_key_without_the_split_leaves_the_copy_where_it_was_and_the_class_falls():
    for mine, ref in zip(
        _copies(red.SHARED_KEY, red.DOCUMENT_REFERENCE),
        _copies(red.AS_PRINTED, red.DOCUMENT_REFERENCE),
        strict=True,
    ):
        assert (mine["efl_bps_mean"], mine["fields"]) == (ref["efl_bps_mean"], ref["fields"])
        cell = "T5_nfse_audit.is_valid"
        assert (
            mine["class_and_date"][cell]["hits_on_target"]
            < ref["class_and_date"][cell]["hits_on_target"]
        )
    assert not SUMMARY[red.SHARED_KEY]["rule_f_counts_only_holds_at_every_place"]


def test_c4_with_every_place_permuted_the_copy_is_among_the_draws_of_its_control():
    per = SUMMARY[red.ALL_PERMUTED]["by_carrier"]
    for carrier in red.CARRIERS:
        if carrier == red.LOT_CODE:
            continue  # answers one family and abstains on the rest
        assert per[carrier]["directions_with_loss_below_every_draw"] == 0
        for row in _copies(red.ALL_PERMUTED, carrier):
            assert row["against_control"]["efl_bps_mean_against_draws"] == "within_the_draws"
            lower = row["minus_control_over_draws"]["readings"]["lower"]
            assert 2 * lower < red.NUMBER_ONLY_BLIND_DRAWS
    for mine, ref in zip(
        _copies(red.ALL_PERMUTED, red.DOCUMENT_REFERENCE),
        _copies(red.AS_PRINTED, red.DOCUMENT_REFERENCE),
        strict=True,
    ):
        for cell in ("T5_nfse_audit.is_valid", "T5_nfse_audit.defect_codes", "T1_ncm_rgi.ncm_8"):
            assert (
                mine["class_and_date"][cell]["hits_on_target"]
                < ref["class_and_date"][cell]["hits_on_target"]
            )


def test_c5_gold_decision_content_and_the_facts_copy_do_not_move():
    for name, block in MANIFEST["variants"].items():
        assert block["facts_copy_answers_equal_to_as_printed"] is True
        for s in block["moves"]["splits"].values():
            assert s["gold_changed"] == s["decision_tuples_changed"] == 0
            assert s["task_or_cluster_ids_changed"] == s["statute_contexts_changed"] == 0
            assert s["t7_trajectories_with_one_reference_name_and_cnpj"] == s["t7_trajectories"]
            assert s["distinct_cnpjs"] == s["n_units"]
        assert block["moves"]["cnpjs_shared_between_the_public_splits"] == 0
        if name in red.CANDIDATES:
            for r in block["routes"]:
                assert r["answers"]["number_alone"] < next(
                    b["answers"]["number_alone"]
                    for b in MANIFEST["variants"][red.AS_PRINTED]["routes"]
                    if b["target_split"] == r["target_split"]
                )


def test_c6_c7_the_rules_over_the_keys():
    sweeps = MANIFEST["key_sweep"]
    for name in red.CANDIDATES:
        assert sweeps[name]["n_keys"] == red.N_KEYS == len(sweeps[name]["keys"])
        assert sweeps[name]["n_keys_rule_s_two_sided_holds"] == 0
    dense, sparse = sweeps[red.ALL_PERMUTED], sweeps[red.ALL_SPARSE]
    assert 0 < dense["n_keys_rule_f_counts_only_holds"] < red.N_KEYS
    assert dense["n_keys_rule_u_one_sided_holds"] <= dense["n_keys_rule_f_counts_only_holds"]
    assert sparse["n_keys_rule_f_counts_only_holds"] == red.N_KEYS
    assert sparse["n_keys_rule_u_one_sided_holds"] == 0
    for d in sparse["per_direction"]:
        n_items = MANIFEST["variants"][red.ALL_SPARSE]["moves"]["splits"][d["target_split"]][
            "n_items"
        ]
        assert 10 * d["n_answered"]["max"] < n_items  # the copy abstains on nearly every item
        floor = MANIFEST["floors_efl_bps_mean"][d["target_split"]]["always_abstain"]
        assert abs(d["efl_bps_mean"]["min"] - floor) < 0.1 * floor
    assert SUMMARY[red.ALL_SPARSE]["rule_f_counts_only_holds_at_every_place"]
    assert not SUMMARY[red.ALL_SPARSE]["rule_u_one_sided_holds_at_every_place"]


def test_the_document_has_every_section_and_every_parameter():
    block = red.render_block(MANIFEST)
    for n in range(1, 9):
        assert f"### B{n}. " in block
        assert f"| P{n} |" in block
    for heading in ("## A.", "## C.", "## D.", "## E.", "## F."):
        assert heading in DOC
