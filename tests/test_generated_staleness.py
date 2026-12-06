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


FIXED_INTERVAL_END = "2320a6dffd7be64e7a3c562e557034a5428a214c"

SCOPED_DEBT_IDS = [
    "number-channel-loss-sensitivity",
    "signing-reader-parity",
    "integration-gate-controls",
    "integration-chain",
    "integration-merge-validation",
    "m15-offset-cap",
    "statute-report-adoption",
    "statute-mutant-rerun-readiness",
    "review-production-path",
    "review-operator-packet",
    "strict-json-unwalked-pair-design",
    "strict-json-unwalked-pair-readiness",
    "legal-source-acquisition",
    "operator-decisions",
    "operator-decision-agenda",
    "merge-validation-backfill",
    "merge-validation-structural-barrier",
    "operator-execution-runbook",
    "reviewer-answer-intake",
]


def test_the_m15_map_entry_names_the_inputs_a_traced_run_opened() -> None:
    entry = next(e for e in _map()["entries"] if e["id"] == "m15-offset-cap")
    for path in ("data/tables/simples_annexes_2027.json", "data/tipi/tipi_rates.json"):
        assert gs.covered(path, entry["inputs"]), path


def test_the_scoped_record_debt_is_exact_and_is_not_coverage() -> None:
    """The scoped map entries missing from both wave-7 records are bounded, not laundered."""
    gmap = _map()
    assert gs.debt_scope_entries(gmap) == SCOPED_DEBT_IDS
    coverage = gs.record_coverage(ROOT, gmap)
    for rel in (gs.HISTORY_REL, gs.TRACE_REL):
        assert coverage[rel]["missing_entries"] == SCOPED_DEBT_IDS
        assert coverage[rel]["missing_scoped_entries"] == SCOPED_DEBT_IDS
    doc = json.loads((ROOT / gs.DEBT_REL).read_text(encoding="utf-8"))
    assert doc["schema"] == "contabench.generated_record_debt.v1"
    assert [row["id"] for row in doc["entries"]] == SCOPED_DEBT_IDS
    assert {row["state_in_committed_records"] for row in doc["entries"]} == {"not_read"}
    assert doc["scope"]["not_coverage"] is True
    assert doc["controls"]["strict_records_check_remains_strict"] is True
    boundary = doc["coverage_boundary"]
    assert boundary["state"] == "computed_without_running_checks"
    assert boundary["history_head"] == boundary["trace_commit"]
    assert [row["id"] for row in boundary["entries"]] == SCOPED_DEBT_IDS
    assert {row["coverage"] for row in boundary["entries"]} == {"none_no_check_run"}
    assert all(row["first_commit_with_entry_target_and_outputs"] for row in boundary["entries"])
    assert all(
        row["first_complete_appearance_is_after_the_record_endpoint"] for row in boundary["entries"]
    )
    assert "boundary_head" not in boundary
    fixed = boundary["fixed_interval"]
    assert fixed["schema"] == "contabench.generated_record_debt_fixed_interval.v1"
    assert fixed["start"] == boundary["history_head"]
    assert fixed["end"] == FIXED_INTERVAL_END
    assert fixed["end_configured_in"] == gs.MAP_REL
    assert fixed["bounds_not_coverage"] is True
    # the fixed interval ends at the public wave-12 integrated base of this sharpening lane;
    # because that endpoint is immutable, these counts do not move when later commits are added
    assert fixed["commits"] == 83
    assert fixed["scoped_entries"] == 19
    assert fixed["entry_commit_rows"] == 19 * 83
    assert fixed["complete_entry_commit_rows"] == 920
    assert fixed["incomplete_entry_commit_rows"] == 657
    assert fixed["audit_runnable_entry_commit_rows"] == 937
    assert fixed["distinct_key_check_executions"] == 735
    assert fixed["long_entry_distinct_key_check_executions"] == 3
    assert fixed["non_long_distinct_key_check_executions"] == 732
    assert fixed["output_files_across_scoped_entries"] == 40
    assert fixed["output_files_present_at_fixed_interval_end"] == 40
    assert fixed["output_alteration_controls_at_most"] == 40
    assert gs.scoped_debt_problems(ROOT) == []


def test_the_fixed_interval_key_bound_counts_distinct_keys_not_commit_rows() -> None:
    """The workload bound uses the audit key exactly: a repeated key is not a second execution."""
    entry = {"id": "x", "check": "x-check", "inputs": ["in/**"], "outputs": ["out.json"]}
    rows = []
    for commit, blob in (("c1", "1"), ("c2", "2"), ("c3", "1")):
        rows.append(
            {
                "commit": commit,
                "blobs": {"in/a": blob, "out.json": "out", "unrelated": commit},
                "rules": {"x-check": "x-check:\n\t$(PYTHON) x.py --check"},
                "map_text": '{"id": "x"}',
            }
        )
    gmap = {"record_debt_fixed_interval": {"basis": "test"}}
    summary, per = gs.fixed_interval_measurement(gmap, "c1", "c3", rows, ["x"], {"x": entry})
    assert per["x"]["complete_commits"] == 3
    assert per["x"]["distinct_entry_keys_on_complete_commits"] == 2
    assert per["x"]["audit_runnable_commits"] == 3
    assert per["x"]["distinct_entry_keys_on_audit_runnable_commits"] == 2
    assert per["x"]["check_executions_under_key_inheritance"] == 2
    assert per["x"]["audit_runnable_states_key_inheritance_would_not_rerun"] == 1
    assert summary["entry_commit_rows"] == 3
    assert summary["complete_entry_commit_rows"] == 3
    assert summary["distinct_key_check_executions"] == 2
    assert summary["bounds_not_coverage"] is True


def test_the_fixed_interval_is_a_workload_bound_not_coverage_or_a_validation_claim() -> None:
    doc = json.loads((ROOT / gs.DEBT_REL).read_text(encoding="utf-8"))
    fixed = doc["coverage_boundary"]["fixed_interval"]
    assert "never coverage" in fixed["what_this_is"]
    assert "no check" in fixed["what_this_is"] and "no output is altered" in fixed["what_this_is"]
    assert "never a validation claim" in fixed["end_basis"]
    assert doc["controls"]["the_fixed_interval_is_immutable_and_git_only"] is True
    assert (
        doc["controls"]["the_fixed_interval_bounds_workload_under_the_audit_key_discipline_only"]
        is True
    )
    assert doc["controls"]["long_entries_remain_unread_unless_explicitly_included"] is True
    rows = {row["id"]: row["fixed_interval"] for row in doc["coverage_boundary"]["entries"]}
    assert rows["number-channel-loss-sensitivity"]["long"] is True
    assert rows["number-channel-loss-sensitivity"]["check_executions_under_key_inheritance"] == 3
    # legal-source-acquisition had a target and some outputs before every output existed:
    # the audit would run those partially present failing states even though they are not
    # strictly complete presence rows
    assert rows["legal-source-acquisition"]["complete_commits"] == 44
    assert rows["legal-source-acquisition"]["audit_runnable_commits"] == 61
    assert rows["legal-source-acquisition"]["check_executions_under_key_inheritance"] == 50
    assert sum(row["complete_commits"] for row in rows.values()) == 920
    assert sum(row["check_executions_under_key_inheritance"] for row in rows.values()) == 735
    assert sum(row["audit_runnable_commits"] for row in rows.values()) == 937
    for row in rows.values():
        assert "no check was run" in row["not_evidence"]
        assert row["complete_commits"] + row["incomplete_commits"] == fixed["commits"]


def test_the_commit_boundary_is_file_presence_evidence_not_a_staleness_reading() -> None:
    """The sharpened boundary narrows where coverage starts without pretending to supply it."""
    doc = json.loads((ROOT / gs.DEBT_REL).read_text(encoding="utf-8"))
    boundary = doc["coverage_boundary"]
    assert doc["controls"]["the_commit_boundary_checks_file_and_target_presence_only"] is True
    assert (
        doc["controls"]["the_commit_boundary_infers_no_current_failing_or_repaired_state"] is True
    )
    for row in boundary["entries"]:
        assert "current" not in row["coverage"]
        assert "no check was run" in row["not_evidence"]
        first = row["first_commit_with_entry_target_and_outputs"]
        assert first
        # the machine-bound fact is about first appearance on first-parent history only
        assert first != boundary["history_head"]


def test_the_committed_boundary_is_carried_not_invented_without_git_metadata(tmp_path) -> None:
    """An exported tree cannot re-read first-parent history; it must not fabricate a boundary."""
    target = tmp_path / gs.DEBT_REL
    target.parent.mkdir(parents=True)
    shutil.copy2(ROOT / gs.DEBT_REL, target)
    committed = json.loads((ROOT / gs.DEBT_REL).read_text(encoding="utf-8"))["coverage_boundary"]
    got = gs.coverage_boundary(tmp_path, SCOPED_DEBT_IDS, {e["id"]: e for e in _map()["entries"]})
    assert got == committed
    assert "without git metadata" in committed["fixed_point_note"]


def test_the_scoped_debt_control_does_not_weaken_the_strict_records_reading() -> None:
    problems = gs.record_problems(ROOT)
    assert any(p.startswith(gs.HISTORY_REL + ": read with another map") for p in problems)
    assert any(p.startswith(gs.TRACE_REL + ": read with another map") for p in problems)
    for ident in SCOPED_DEBT_IDS:
        assert any(ident in p for p in problems), ident


def test_the_fixed_interval_spec_is_required_and_explicitly_not_coverage(monkeypatch) -> None:
    gmap = _map()
    missing = copy.deepcopy(gmap)
    del missing["record_debt_fixed_interval"]
    monkeypatch.setattr(gs, "load_map", lambda repo: missing)
    assert any("no record_debt_fixed_interval object" in p for p in gs.scoped_debt_problems(ROOT))

    broken = copy.deepcopy(gmap)
    broken["record_debt_fixed_interval"]["end"] = "not-a-commit"
    monkeypatch.setattr(gs, "load_map", lambda repo: broken)
    assert any("end is not a full commit id" in p for p in gs.scoped_debt_problems(ROOT))

    laundered = copy.deepcopy(gmap)
    laundered["record_debt_fixed_interval"]["not_coverage"] = False
    monkeypatch.setattr(gs, "load_map", lambda repo: laundered)
    assert any("does not say it is not coverage" in p for p in gs.scoped_debt_problems(ROOT))


def test_the_scoped_debt_control_refuses_a_silent_change_of_scope(monkeypatch) -> None:
    gmap = _map()
    shrunk = copy.deepcopy(gmap)
    shrunk["record_debt_scope"]["entries"] = SCOPED_DEBT_IDS[1:]
    monkeypatch.setattr(gs, "load_map", lambda repo: shrunk)
    problems = gs.scoped_debt_problems(ROOT)
    assert any("not exactly the frozen debt scope" in p for p in problems)

    grown = copy.deepcopy(gmap)
    grown["record_debt_scope"]["entries"] = [*SCOPED_DEBT_IDS, "review-pack"]
    monkeypatch.setattr(gs, "load_map", lambda repo: grown)
    problems = gs.scoped_debt_problems(ROOT)
    assert any("not exactly the frozen debt scope" in p for p in problems)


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
