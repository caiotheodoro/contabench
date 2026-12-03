"""The staleness audit of generated files (wave-6 verifier N7, DECISIONS.md D147).

`scripts/generated_staleness.py` reads which generated file is behind its inputs at a commit
and which commit first made it so. These tests hold three things: the planted cases on a
scripted repository say what they were made to say and the committed record of them is what
the script gives; the hand-written map covers every `-check` target of the Makefile and every
tracked file under the directories it calls generated; and the document's generated blocks
are what the committed records give.

None of them reruns a check of this repository, hashes a file under `src/`, or reads the
history record against the tree: a comment added to an engine file changes no outcome here,
so none is a byte-change gate of `scripts/named_defects.py`. No model call, no `test_frozen`.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location(
    "_generated_staleness", ROOT / "scripts" / "generated_staleness.py"
)
assert _spec is not None and _spec.loader is not None
gs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gs)

needs_git = pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("make") is None,
    reason="the scripted repository needs git and make",
)
needs_working_tree = pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(),
    reason="a copy without .git has no list of tracked files to hold the map to",
)


def _map() -> dict:
    return json.loads((ROOT / gs.MAP_REL).read_text(encoding="utf-8"))


def _makefile() -> str:
    return (ROOT / "Makefile").read_text(encoding="utf-8")


# ---------------------------------------------------------------- planted cases


@needs_git
def test_planted_cases_hold_and_the_committed_record_is_what_the_script_gives() -> None:
    doc = gs.controls(sys.executable)
    not_held = [row["name"] for row in doc["rows"] if not row["held"]]
    assert not not_held, not_held
    assert doc["all_held"] and doc["held"] == doc["scenarios"] == len(doc["rows"])
    committed = (ROOT / gs.CONTROLS_REL).read_text(encoding="utf-8")
    assert committed == gs.render_json(doc), "run make generated-staleness-controls"


@needs_git
def test_a_merge_of_two_current_lanes_is_named_and_not_the_commit_after_it() -> None:
    """The case of D134 limit 1, stated without the record: each lane current alone, the merge
    not, a rebuild after. The merge is the first failing commit; the rebuild repairs it."""
    toy = gs.Toy(sys.executable)
    try:
        toy.branch("lane-a", "base")
        toy.write("a.txt", "5\n")
        toy.build()
        toy.commit("lane-a")
        toy.branch("lane-b", "base")
        toy.write("b.txt", "7\n")
        toy.build()
        toy.commit("lane-b")
        toy.branch("main", "base")
        toy.merge("lane-a", "merge-a")
        toy._g("merge", "-q", "--no-ff", "--no-commit", "-X", "ours", "lane-b")
        toy._g("checkout", "main", "--", "out/sum.json")
        toy.commit("merge-b")
        toy.build()
        toy.commit("rebuild")
        doc = gs.history(
            toy.dir, gs.TOY_MAP, toy.label["base"], toy.label["rebuild"], sys.executable, 120
        )
        row = doc["entries"][0]
        assert row["first_failing_commit"] == toy.label["merge-b"]
        assert row["merge_commits_failing"] == 1 and row["commits_failing"] == 1
        assert doc["merge_commits_with_a_failing_check"] == 1
        stale = row["events"][0]
        assert stale["kind"] == "went_stale" and stale["merge"] is True
        assert stale["how"] == "both_parents_current_the_merge_is_not"
        assert stale["moved_since_first_parent"] == {"inputs": ["b.txt"], "outputs": []}
        assert stale["second_parent"]["state"] == "current"
        assert row["events"][1]["kind"] == "repaired"
        assert row["state_at_head"] == "current"
        # the audit an integrator runs after the merge refuses it, and passes after the rebuild
        after_merge = gs.audit_commit(
            toy.dir, gs.TOY_MAP, toy.label["merge-b"], toy.label["merge-a"], sys.executable, 120
        )
        assert after_merge["failing"] == ["sum"]
        after_rebuild = gs.audit_commit(
            toy.dir, gs.TOY_MAP, toy.label["rebuild"], toy.label["merge-b"], sys.executable, 120
        )
        assert after_rebuild["failing"] == []
    finally:
        toy.close()


@needs_git
def test_a_check_is_not_run_again_when_nothing_it_reads_moved_and_is_when_something_did() -> None:
    toy = gs.Toy(sys.executable)
    try:
        toy.write("notes.md", "changed\n")
        toy.commit("notes")
        toy.write("a.txt", "2\n")
        toy.commit("input")
        aud = gs.Auditor(toy.dir, gs.TOY_MAP, sys.executable, 120)
        try:
            entry = gs.TOY_MAP["entries"][0]
            assert aud.key(toy.label["base"], entry) == aud.key(toy.label["notes"], entry)
            assert aud.key(toy.label["notes"], entry) != aud.key(toy.label["input"], entry)
            assert aud.state(toy.label["base"], entry)["state"] == "current"
            second = aud.state(toy.label["notes"], entry)
            assert second["state"] == "current" and second["inherited_from"] == toy.label["base"]
            assert aud.runs == 1
            third = aud.state(toy.label["input"], entry)
            assert third["state"] == "fails" and third["ran_at"] == toy.label["input"]
            assert aud.runs == 2
        finally:
            aud.close()
    finally:
        toy.close()


@needs_git
def test_the_trace_names_a_read_the_map_lacks_and_an_output_the_check_does_not_hold() -> None:
    toy = gs.Toy(sys.executable)
    try:
        thin = copy.deepcopy(gs.TOY_MAP)
        thin["entries"][0]["inputs"] = ["gen.py", "a.txt"]
        # a second output the generator never compares
        toy.write("out/unheld.json", "{}\n")
        toy.commit("unheld")
        thin["entries"][0]["outputs"].append("out/unheld.json")
        doc = gs.trace(toy.dir, thin, toy.label["unheld"], sys.executable, 120)
        row = doc["rows"][0]
        assert row["state"] == "current"
        assert row["undeclared_reads"] == ["b.txt"]
        assert doc["entries_with_undeclared_reads"] == ["sum"]
        noticed = {c["output"]: c["noticed"] for c in row["output_altered"]}
        assert noticed == {"out/sum.json": True, "out/unheld.json": False}
        assert doc["outputs_altered_and_not_noticed"] == ["sum: out/unheld.json"]
        assert row["wrote_in_tree"] == []
    finally:
        toy.close()


# ---------------------------------------------------------------- pieces


def test_patterns_and_makefile_rules_are_read_as_the_script_says() -> None:
    assert gs.matches("src/contabench/rules/registry.py", "src/contabench/**")
    assert not gs.matches("src/contabench.py", "src/contabench/**")
    assert gs.matches("data/manifests/a.json", "data/manifests/*.json")
    assert gs.matches("anything/at/all", "**")
    assert not gs.matches("docs/A.md", "docs/B.md")
    rules = gs.makefile_targets(
        "X ?= 1\n.PHONY: a-check\na-check: ## prose that changes\n\t$(PYTHON) a.py --check\n\n"
        "b: a-check ## other\n\techo b\nc-check:\n\techo c\n"
    )
    assert set(rules) == {"a-check", "b", "c-check"}
    assert rules["a-check"] == "a-check:\n\t$(PYTHON) a.py --check"
    # the description after `##` is not part of what runs, so rewording it moves no key
    reworded = gs.makefile_targets("a-check: ## other words\n\t$(PYTHON) a.py --check\n")
    assert reworded["a-check"] == rules["a-check"]


def test_the_key_of_an_entry_moves_with_its_inputs_outputs_and_recipe_only() -> None:
    entry = {"id": "x", "check": "x-check", "inputs": ["in/**"], "outputs": ["out.json"]}
    blobs = {"in/a": "1", "out.json": "2", "elsewhere": "3"}
    key = gs.entry_key(entry, blobs, "rule", "c1")
    assert gs.entry_key(entry, {**blobs, "elsewhere": "9"}, "rule", "c2") == key
    assert gs.entry_key(entry, {**blobs, "in/a": "9"}, "rule", "c1") != key
    assert gs.entry_key(entry, {**blobs, "in/new": "1"}, "rule", "c1") != key
    assert gs.entry_key(entry, {**blobs, "out.json": "9"}, "rule", "c1") != key
    assert gs.entry_key(entry, blobs, "another rule", "c1") != key
    # an entry that reads git history is run at every commit
    hist = {**entry, "reads_history": True}
    assert gs.entry_key(hist, blobs, "rule", "c1") != gs.entry_key(hist, blobs, "rule", "c2")


# ---------------------------------------------------------------- the map of this repository


@needs_working_tree
def test_the_map_covers_every_check_target_and_every_file_under_a_generated_directory() -> None:
    tracked = gs._tracked(ROOT)
    assert gs.map_problems(ROOT, _map(), tracked, _makefile()) == []


@needs_working_tree
def test_a_generator_added_without_a_map_entry_is_refused() -> None:
    """What a lane has to do when it adds a generated file: each omission is named."""
    tracked = gs._tracked(ROOT)
    gmap = _map()
    # a new check target on no list
    found = gs.map_problems(
        ROOT, gmap, tracked, _makefile() + "\nplanted-check:\n\t$(PYTHON) x.py --check\n"
    )
    assert any(p.startswith("target planted-check:") for p in found), found
    # a new manifest on no list
    found = gs.map_problems(
        ROOT, gmap, tracked + ["data/manifests/planted_manifest.json"], _makefile()
    )
    assert found == [
        "data/manifests/planted_manifest.json: under a generated directory, the output of no "
        "entry and not under outputs_not_mapped"
    ]
    # an entry taken out: its check target and its outputs are each named
    thin = copy.deepcopy(gmap)
    gone = thin["entries"].pop(0)
    found = gs.map_problems(ROOT, thin, tracked, _makefile())
    assert any(p.startswith(f"target {gone['check']}:") for p in found), found
    under = [o for o in gone["outputs"] if gs.covered(o, gmap["generated_directories"])]
    for out in under:
        assert any(p.startswith(f"{out}: under a generated directory") for p in found), found
    # an entry whose check would build or probe the held-out split
    hostile = copy.deepcopy(gmap)
    hostile["entries"][0]["check"] = "leak-probe"
    found = gs.map_problems(ROOT, hostile, tracked, _makefile())
    assert any("may not be run by this audit" in p for p in found), found


def test_no_entry_names_a_target_that_reaches_the_held_out_split_or_the_network() -> None:
    gmap = _map()
    rules = gs.makefile_targets(_makefile())
    for entry in gmap["entries"]:
        rule = rules[entry["check"]]
        assert entry["check"] not in gs.FORBIDDEN_CHECKS
        assert "gh api" not in rule and "--fetch" not in rule and "-live" not in entry["check"]
        assert "leak-probe " not in rule + " "
    # the targets that do are set aside, each with its reason
    aside = {row["target"] for row in gmap["checks_not_mapped"]}
    assert "h4-signoff-anchor-check" in aside


# ---------------------------------------------------------------- the committed records


def test_the_document_blocks_are_what_the_committed_records_give() -> None:
    assert (ROOT / gs.DOC_REL).read_text(encoding="utf-8") == gs.doc_with_blocks(ROOT)
    assert gs.record_consistency_problems(ROOT) == []


def test_the_history_record_counts_what_it_lists_and_claims_no_run_it_did_not_make() -> None:
    path = ROOT / gs.HISTORY_REL
    if not path.exists():
        pytest.skip("no history record is committed")
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["commits"] == len(doc["per_commit"])
    assert doc["merge_commits"] == len([r for r in doc["per_commit"][1:] if r["merge"]])
    ran = inherited = 0
    for row in doc["entries"]:
        assert len(row["states"]) == doc["commits"]
        for i, st in enumerate(row["states"]):
            assert st["state"] in (
                "current",
                "fails",
                "no_check_target",
                "no_output",
                "not_run_long",
            )
            if st["state"] in ("current", "fails"):
                # a state is of a run at this commit or names the commit whose run it takes
                assert ("ran_at" in st) != ("inherited_from" in st)
                ran += "ran_at" in st
                inherited += "inherited_from" in st
            listed = row["id"] in doc["per_commit"][i]["failing"]
            assert listed == (st["state"] == "fails")
        for ev in row["events"]:
            if ev["kind"] in ("went_stale", "arrived_failing"):
                assert ev["tail"] is not None and "moved_since_first_parent" in ev
                if ev["merge"]:
                    assert ev["how"] in (
                        "the_merged_lane_tip_already_fails",
                        "both_parents_current_the_merge_is_not",
                        "the_lane_has_no_such_file_or_check",
                    )
    assert inherited == doc["states_inherited"]
    # second parents are run too, so the chain's own runs are at most the runs counted
    assert ran <= doc["check_runs"]
    with_failing = [r for r in doc["per_commit"] if r["merge"] and r["failing"]]
    assert doc["merge_commits_with_a_failing_check"] == len(with_failing)
