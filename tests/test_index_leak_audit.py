"""The item number a prompt prints gives away gold; the measured size is pinned (D069).

`scripts/index_leak_audit.py` counts, on `dev` against `val_cal`, the answers a policy gets right
that reads the number in the document reference and no fact. Nothing here generates `test_frozen`.
The assertions below are the finding. When the generator stops printing the position, or stops
choosing the case by it, they fail and are replaced with the entry that makes the change.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/index_leak_audit.py"
MANIFEST = json.loads((ROOT / "data/manifests/index_leak_audit.json").read_text("utf-8"))


def _load():
    spec = importlib.util.spec_from_file_location("index_leak_audit", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


AUDIT = _load()


def test_the_manifest_is_what_the_script_counts_on_this_tree() -> None:
    assert AUDIT.build() == MANIFEST


def test_the_script_never_builds_test_frozen() -> None:
    assert (AUDIT.REFERENCE, AUDIT.TARGET) == ("dev", "val_cal")
    source = SCRIPT.read_text("utf-8")
    assert 'generate_full_split("test_frozen"' not in source
    assert "test_frozen" in MANIFEST["not_measured"]
    assert not MANIFEST["seeds"].keys() - {"dev", "val_cal"}


def test_every_prompt_prints_the_position_of_its_item() -> None:
    for family, entry in MANIFEST["families"].items():
        assert entry["target_prompts_printing_the_number"] == entry["n_target_items"], family


def test_the_number_alone_decides_whether_a_t5_document_is_valid() -> None:
    t5 = MANIFEST["families"]["T5_nfse_audit"]
    by_class = t5["majority_by_number_class_and_date"]["is_valid"]
    assert by_class["period_chosen_on_reference"] == 5  # `defect_mode = i % 5` in the generator
    assert by_class["hits_on_target"] == t5["n_target_items"]
    blind = t5["copy_any_reference_item"]
    assert blind["hits_over_all_pairs"]["is_valid"] * 10 < blind["n_pairs"] * 6


def test_copying_the_dev_item_of_the_same_number_beats_a_number_blind_copy() -> None:
    """Fields a number-blind copy gets right under 1 time in 3 and the same number over 3 in 4."""
    found = []
    for family, entry in MANIFEST["families"].items():
        same = entry["copy_reference_item_of_same_number"]
        blind = entry["copy_any_reference_item"]
        for field, hits in same["hits"].items():
            blind_hits = blind["hits_over_all_pairs"][field]
            if blind_hits * 3 < blind["n_pairs"] and hits * 4 > same["n_answered"] * 3:
                found.append((family, field))
    assert sorted(found) == [
        ("T1_ncm_rgi", "all_fields"),
        ("T1_ncm_rgi", "ncm_8"),
        ("T3_simples_nacional", "annex"),
        ("T5_nfse_audit", "all_fields"),
        ("T5_nfse_audit", "defect_codes"),
    ]
