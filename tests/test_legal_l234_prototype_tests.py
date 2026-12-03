"""The recorded run of a list of test files against each L2/L3/L4 prototype patch (D151).

The run takes minutes and is not repeated here. These tests hold the record to the patches it
was made on, the document to the record, and the record to what it may claim.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "legal_l234_prototype_tests.py"


def _load():
    spec = importlib.util.spec_from_file_location("legal_l234_prototype_tests", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


mod = _load()


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(mod.OUT.read_text("utf-8"))


def test_the_document_is_what_the_manifest_gives(committed: dict) -> None:
    assert mod.DOC.read_text("utf-8") == mod.render(committed)
    assert mod.OUT.read_text("utf-8") == mod._serialized(committed)


def test_every_patch_was_run_as_it_is_now_and_reversed(committed: dict) -> None:
    patches = {f"data/legal_prototypes/{p.name}" for p in mod.PATCHES.glob("*.patch")}
    assert set(committed["prototypes"]) == patches
    assert mod.staleness(committed)["patches"] == []
    for name, row in committed["prototypes"].items():
        assert row["reversed_patch_restores_every_byte_of_src"] is True, name
        assert row["same_set_of_tests_as_without"] is True, name
        assert row["tests_run"] == row["passed"] + row["failed"] + row["skipped"], name


def test_a_changed_patch_is_refused_and_a_moved_source_is_only_stale(committed: dict) -> None:
    name = sorted(committed["prototypes"])[0]
    changed = json.loads(json.dumps(committed))
    changed["prototypes"][name]["patch_sha256"] = "0" * 64
    assert mod.staleness(changed)["patches"] == [name]
    missing = json.loads(json.dumps(committed))
    del missing["prototypes"][name]
    assert mod.staleness(missing)["patches"] == [name]
    moved = json.loads(json.dumps(committed))
    moved["src_sha256"] = "0" * 64
    got = mod.staleness(moved)
    assert got["patches"] == [] and got["src"] == ["src/"]


def test_the_record_claims_one_partial_run_and_decides_nothing(committed: dict) -> None:
    assert committed["decides_nothing"] is True
    assert committed["edits_no_source_file"] is True
    assert committed["runs"] == 1
    assert committed["is_the_full_suite"] is False
    assert list(committed["test_files"]) == sorted(mod.TEST_FILES)
    base = committed["without_a_patch"]
    assert base["tests_run"] == base["passed"] + base["failed"] + base["skipped"]
    assert len(base["failing"]) == base["failed"]
    for row in committed["prototypes"].values():
        # A test that fails without a patch is never laid at a patch's door.
        assert not set(row["fail_with_the_patch_and_pass_without"]) & set(base["failing"])
    text = mod.DOC.read_text("utf-8")
    assert "Nothing is decided" in text and "not the full suite" in text


def test_the_script_names_no_held_out_split_and_writes_only_its_two_files() -> None:
    source = SCRIPT.read_text("utf-8")
    assert "generate_full_split" not in source
    assert source.count("write_text") == 2
