"""Findings L2, L3 and L4 one level below their packets (DECISIONS.md D151).

The manifest and the two documents are rebuilt and compared, so every figure in them is of this
tree. The other tests pin what the lane may not do: decide a finding, edit a source file, leave
a patch that does not reverse, or print a statute line that is not a committed one.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "legal_l234_review_evidence.py"


def _load():
    spec = importlib.util.spec_from_file_location("legal_l234_review_evidence", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


mod = _load()


@pytest.fixture(scope="module")
def built() -> dict:
    return mod.build()


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(mod.OUT.read_text("utf-8"))


def test_committed_files_are_what_the_tree_produces(built: dict) -> None:
    assert mod.OUT.read_text("utf-8") == mod._serialized(built)
    assert mod.DOC.read_text("utf-8") == mod.render(built)
    assert mod.DOC_PT.read_text("utf-8") == mod.render_pt(built)


def test_nothing_is_decided_and_no_split_but_dev_and_val_cal_is_built(committed: dict) -> None:
    assert committed["decides_nothing"] is True
    assert committed["edits_no_source_file"] is True
    assert committed["generated"] == ["dev", "val_cal"]
    assert committed["not_generated"] == ["test_frozen"]
    assert committed["questions"]["an_answer_is_in_the_tree"] is False
    source = SCRIPT.read_text("utf-8")
    assert '"test_frozen"' not in source.replace('"not_generated": ["test_frozen"]', "")


def test_every_patch_is_listed_applies_and_reverses(committed: dict) -> None:
    rows = committed["prototypes"]["prototypes"]
    on_disk = sorted(p.name for p in mod.PATCHES.glob("*.patch"))
    assert on_disk == sorted(Path(r["patch"]).name for r in rows.values())
    for name, row in rows.items():
        assert row["applies_to_the_tree"] is True, name
        assert row["reversed_patch_restores_every_byte"] is True, name
        assert row["files_the_patch_edits"], name
        assert all(f.startswith("src/contabench/") for f in row["files_the_patch_edits"]), name


def test_no_patch_is_applied_to_the_tree() -> None:
    for patch in sorted(mod.PATCHES.glob("*.patch")):
        forward = subprocess.run(  # noqa: S603
            ["git", "apply", "--check", str(patch)],  # noqa: S607
            cwd=ROOT,
            capture_output=True,
        )
        assert forward.returncode == 0, f"{patch.name} no longer applies to the tree"
        backward = subprocess.run(  # noqa: S603
            ["git", "apply", "--check", "-R", str(patch)],  # noqa: S607
            cwd=ROOT,
            capture_output=True,
        )
        assert backward.returncode != 0, f"{patch.name} is already in the tree"


def test_prototypes_return_what_the_packets_printed(committed: dict) -> None:
    for name, row in committed["prototypes"]["prototypes"].items():
        agreement = row["agreement_with_the_packet"]
        if row["finding"] == "L2":
            assert agreement["grid_equals_the_packet"], name
            assert all(agreement["examples_equal_the_packet"].values()), name
        elif row["finding"] == "L3":
            assert agreement["is_by_year_equals_the_packet"], name
            assert agreement["example_2030_equals_the_packet"], name
        else:
            for split in ("dev", "val_cal"):
                assert agreement[split]["the_same_items"], name
                assert agreement[split]["credit_equals_the_packet_value_with_the_flag_false"], name


def test_l2_and_l3_prototypes_move_no_item_and_l4_moves_only_t6_gold(committed: dict) -> None:
    for name, row in committed["prototypes"]["prototypes"].items():
        for split in ("dev", "val_cal"):
            moved = row["items_moved"][split]["n_items_moved"]
            gold_families = row["family_hashes_that_move"][split]["gold_sha256"]
            if row["finding"] in ("L2", "L3"):
                assert moved == {"gold": 0, "facts": 0, "prompt": 0, "proof": 0}, name
                assert gold_families == [], name
            else:
                assert gold_families == ["T6_transition_calc"], name
                assert moved["gold"] > 0, name


def test_receipt_rule_follows_the_files_a_patch_edits(committed: dict) -> None:
    for name, row in committed["prototypes"]["prototypes"].items():
        touches = bool(row["edits_a_file_of_the_rfb_receipt_rule"])
        assert row["rfb_receipt_fingerprint_moves"] is touches, name
        assert row["engine_fingerprint_moves"] is True, name


def test_every_policy_of_the_packets_is_prototyped_or_says_why_not(committed: dict) -> None:
    pairs = json.loads(mod.PAIRS.read_text("utf-8"))["options"]
    wanted = {f"{f}/{p}" for f in ("L2", "L3") for p in pairs[f]} | {
        f"L4/{p}" for p in mod.POLICIES["L4"]
    }
    have = set(committed["prototypes"]["prototypes"]) | {
        f"{r['finding']}/{r['policy']}" for r in committed["prototypes"]["not_prototyped"]
    }
    assert have == wanted
    assert {f: set(mod.POLICIES[f]) for f in ("L2", "L3")} == {
        f: set(pairs[f]) for f in ("L2", "L3")
    }


def test_questions_name_known_policies_and_quote_committed_lines(committed: dict) -> None:
    pairs = json.loads(mod.PAIRS.read_text("utf-8"))["evidence"]["quoted_lines"]
    l4 = {
        r["label"]: r["line"]
        for r in json.loads(mod.L4.read_text("utf-8"))["committed_text"]["lines"]
    }
    ids = [q["id"] for q in committed["questions"]["questions"]]
    assert len(ids) == len(set(ids))
    for q in committed["questions"]["questions"]:
        assert q["id"].startswith(q["finding"] + "-")
        for line in q["rests_on"]:
            source = l4 if q["finding"] == "L4" else {k: v["line"] for k, v in pairs.items()}
            assert line["line"] == source[line["label"]], q["id"]
        for key, answer in q["answers"].items():
            assert answer["leaves"], (q["id"], key)
            assert set(answer["leaves"]) <= set(mod.POLICIES[q["finding"]]), (q["id"], key)
    # No policy is left standing by every answer of its finding, and none is excluded by all:
    # the questions can tell the policies apart and rule none out before they are asked.
    for finding, names in mod.POLICIES.items():
        for name in names:
            assert committed["questions"]["answers_that_leave_a_policy_standing"][finding][name]
            assert committed["questions"]["answers_that_exclude_a_policy"][finding][name]


def test_portuguese_document_prints_every_question_and_no_policy_name(committed: dict) -> None:
    text = mod.DOC_PT.read_text("utf-8")
    for q in committed["questions"]["questions"]:
        assert q["pt"] in text
        assert f"### {q['id']}" in text
    # The reviewer is not shown which code path an answer leads to.
    for name in ("refuse_pair", "is_only", "ipi_only", "charge_on_sale_value", "out_of_scope"):
        assert name not in text


def test_the_review_pack_and_the_packets_are_not_edited_by_the_script() -> None:
    source = SCRIPT.read_text("utf-8")
    assert "review_pack" not in source.split("def main")[1]
    written = {mod.OUT, mod.DOC, mod.DOC_PT}
    assert mod.PAIRS not in written and mod.L4 not in written
