"""The M15 decision packet (DECISIONS.md D160) is what this tree gives, and says what it claims."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location(
        "m15_offset_cap", ROOT / "scripts/m15_offset_cap.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_committed_manifest_and_packet_are_what_this_tree_gives() -> None:
    script = _script()
    manifest = script.build()
    assert script.OUT.read_text("utf-8") == script._serialized(manifest)
    assert script.DOC.read_text("utf-8") == script.render(manifest)


def test_the_packet_decides_nothing_and_quotes_only_the_corpus() -> None:
    script = _script()
    m = json.loads(script.OUT.read_text("utf-8"))
    assert m["decides_nothing"] and m["builds_no_test_frozen_item"] and m["calls_no_model"]
    corpus = json.loads((ROOT / "data/statutes/corpus.json").read_text("utf-8"))
    excerpts = {e["sha256"]: e for e in corpus["excerpts"][m["statute_rule"]]}
    for ex in m["statute"]:
        assert ex["sha256"] in excerpts
        for line in ex["lines"]:
            assert line in excerpts[ex["sha256"]]["text"].split("\n")
    # The cap never binds on a generated item, and binds on at least one accepted input.
    assert m["generated"]["calls_in_2026_where_the_cap_binds"] == 0
    assert m["rounding_grid"]["combinations_where_the_cap_binds"] == 0
    assert any(r["cap_binds"] and r["m15_changes_the_answer"] for r in m["out_of_domain"])


def test_only_option_o1_is_applied_and_each_prototype_is_the_committed_patch() -> None:
    m = json.loads((ROOT / "data/manifests/m15_offset_cap.json").read_text("utf-8"))
    applied = [o["id"] for o in m["options"] if o["applied"]]
    assert applied == ["O1"]
    for o in m["options"]:
        if "patch" in o:
            assert hashlib.sha256((ROOT / o["patch"]).read_bytes()).hexdigest() == o["patch_sha256"]
            # A prototype is not in the tree: the engine does not carry its marker.
            marker = f"Prototype {o['id']} (DECISIONS.md D160, not applied)"
            assert marker not in (ROOT / "src/contabench/rules/transition.py").read_text("utf-8")


def test_the_kill_test_and_the_domain_test_exist() -> None:
    m = json.loads((ROOT / "data/manifests/m15_offset_cap.json").read_text("utf-8"))
    for node in (m["kill_test"], m["domain_test"]):
        rel, name = node.split("::")
        assert f"def {name}(" in (ROOT / rel).read_text("utf-8")
