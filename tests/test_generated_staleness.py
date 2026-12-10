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


def test_reproducibility_boundary_setaside_names_the_real_post_endpoint_gap() -> None:
    """D272 added a direct check target; the remaining staleness gap is endpoint/map coverage,
    not absence of that target. The map must not reintroduce that wording defect."""
    gmap = _map()
    assert "reproducibility-boundary-check" in gs.makefile_targets(_makefile())
    check = next(
        row
        for row in gmap["checks_not_mapped"]
        if row["target"] == "reproducibility-boundary-check"
    )
    output = next(
        row
        for row in gmap["outputs_not_mapped"]
        if row["pattern"] == "data/manifests/reproducibility_boundary.json"
    )
    for reason in (check["reason"], output["reason"]):
        assert "coverage gap" in reason
        assert "no Makefile check target" not in reason
        assert "traced endpoint" in reason


# ---------------------------------------------------------------- the committed records


def test_the_document_blocks_are_what_the_committed_records_give() -> None:
    assert (ROOT / gs.DOC_REL).read_text(encoding="utf-8") == gs.doc_with_blocks(ROOT)
    assert gs.record_consistency_problems(ROOT) == []


FIXED_INTERVAL_END = "2320a6dffd7be64e7a3c562e557034a5428a214c"
RETIREMENT_END = "363b93d6e7a4d7b2abe6421dba21df3982e12ee7"

RETIRED_SCOPE_IDS = [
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

# Measured, not waived: these fixed-endpoint one-byte documentation alterations were not
# noticed by the owning checks. The primary trace uses the same discipline: the gap stays in
# the record instead of becoming either a pass or a hidden failure.
EXPECTED_UNNOTICED_OUTPUT_CONTROLS = [
    "signing-reader-parity: docs/SIGNING_READER_PARITY.md",
    "integration-chain: docs/INTEGRATION_ORDER.md",
    "statute-mutant-rerun-readiness: docs/STATUTE_MUTANT_RERUN_READINESS.md",
    "strict-json-unwalked-pair-design: docs/STRICT_JSON_UNWALKED_PAIR_PROTOCOL.md",
    "strict-json-unwalked-pair-readiness: docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md",
    "operator-decisions: docs/OPERATOR_DECISION_REGISTER.md",
    "operator-decision-agenda: docs/OPERATOR_DECISION_AGENDA.md",
    "merge-validation-backfill: docs/MERGE_VALIDATION_BACKFILL.md",
    "merge-validation-structural-barrier: docs/MERGE_VALIDATION_STRUCTURAL_BARRIER.md",
]


def test_the_m15_map_entry_names_the_inputs_a_traced_run_opened() -> None:
    entry = next(e for e in _map()["entries"] if e["id"] == "m15-offset-cap")
    for path in ("data/tables/simples_annexes_2027.json", "data/tipi/tipi_rates.json"):
        assert gs.covered(path, entry["inputs"]), path


def _retirement_doc() -> dict:
    return json.loads((ROOT / gs.RETIREMENT_REL).read_text(encoding="utf-8"))


def _supplementary_doc() -> dict:
    return json.loads((ROOT / gs.SUPP_TRACE_REL).read_text(encoding="utf-8"))


def test_the_open_retirement_scope_is_exact_and_missingness_is_preserved() -> None:
    """The nineteen entries are retired as unread history, not laundered into coverage."""
    gmap = _map()
    spec = gs.retirement_spec(gmap)
    assert spec["schema"] == "contabench.generated_record_retirement_spec.v1"
    assert gs.retirement_entries(gmap) == RETIRED_SCOPE_IDS
    assert spec["missing_history_is_coverage"] is False
    assert spec["history_interval"]["end"] == RETIREMENT_END
    assert spec["workload_interval_end"] == FIXED_INTERVAL_END
    coverage = gs.record_coverage(ROOT, gmap)
    for rel in (gs.HISTORY_REL, gs.TRACE_REL):
        assert coverage[rel]["missing_entries"] == RETIRED_SCOPE_IDS
        assert coverage[rel]["missing_scoped_entries"] == RETIRED_SCOPE_IDS
    assert not (ROOT / gs.DEBT_REL).exists(), (
        "the bounded debt artifact is retired, not kept as coverage"
    )
    doc = _retirement_doc()
    assert doc["schema"] == "contabench.generated_record_retirement.v1"
    assert doc["retirement"]["entries"] == RETIRED_SCOPE_IDS
    assert [row["id"] for row in doc["entries"]] == RETIRED_SCOPE_IDS
    assert {row["history_coverage_on_retired_interval"] for row in doc["entries"]} == {
        "retired_unread_not_evidence"
    }
    assert all(row["original_history_record"] == "absent" for row in doc["entries"])
    assert all(row["original_trace_record"] == "absent" for row in doc["entries"])
    assert all("not executed as a history" in row["not_evidence"] for row in doc["entries"])
    assert doc["controls"]["retired_history_remains_labelled_unread_not_evidence"] is True
    assert doc["controls"]["original_records_must_still_lack_the_scoped_entries"] is True
    assert doc["controls"]["a_future_entry_cannot_join_the_retirement_silently"] is True


def test_the_supplementary_trace_is_exact_scoped_endpoint_coverage_and_not_history() -> None:
    doc = _supplementary_doc()
    assert doc["schema"] == "contabench.generated_file_trace_supplementary.v1"
    assert doc["scope"] == RETIRED_SCOPE_IDS
    assert doc["endpoint"] == RETIREMENT_END
    assert doc["not_history"] is True
    inner = doc["trace"]
    assert inner["schema"] == "contabench.generated_file_trace.v1"
    assert inner["commit"] == RETIREMENT_END
    assert [row["id"] for row in inner["rows"]] == RETIRED_SCOPE_IDS
    assert inner["entries"] == len(RETIRED_SCOPE_IDS)
    assert inner["map"]["sha256"] == doc["map_sha256_at_endpoint"]
    assert inner["entries_with_undeclared_reads"] == []
    assert inner["outputs_altered_and_not_noticed"] == EXPECTED_UNNOTICED_OUTPUT_CONTROLS
    assert inner["entries_that_wrote_in_the_tree"] == []
    entries = {e["id"]: e for e in _map()["entries"]}
    for row in inner["rows"]:
        entry = entries[row["id"]]
        if entry.get("long"):
            assert row["state"] == "not_run_long"
            continue
        assert row["state"] == "current"
        controls = {c["output"]: c for c in row["output_altered"]}
        assert set(controls) == set(entry["outputs"])
        for control in controls.values():
            assert "noticed" in control and "rc" in control
    # the long omission is the same discipline the primary record used, and it is explicit
    assert inner["entries_not_run_because_long"] == ["number-channel-loss-sensitivity"]


def test_the_control_gap_disposition_bounds_the_nine_documentation_probes_byte_for_byte() -> None:
    doc = _retirement_doc()
    disp = doc["measured_control_gap_disposition"]
    assert disp["schema"] == "contabench.generated_staleness_control_gap_disposition.v1"
    assert disp["endpoint"] == RETIREMENT_END
    rows = disp["documentation_output_alterations_not_noticed"]
    assert [f"{r['entry']}: {r['output']}" for r in rows] == EXPECTED_UNNOTICED_OUTPUT_CONTROLS
    expected_positions = {
        "docs/SIGNING_READER_PARITY.md": (71, 1),
        "docs/INTEGRATION_ORDER.md": (121, 3),
        "docs/STATUTE_MUTANT_RERUN_READINESS.md": (699, 8),
        "docs/STRICT_JSON_UNWALKED_PAIR_PROTOCOL.md": (80, 3),
        "docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md": (131, 3),
        "docs/OPERATOR_DECISION_REGISTER.md": (85, 3),
        "docs/OPERATOR_DECISION_AGENDA.md": (102, 3),
        "docs/MERGE_VALIDATION_BACKFILL.md": (138, 4),
        "docs/MERGE_VALIDATION_STRUCTURAL_BARRIER.md": (409, 10),
    }
    assert set(expected_positions) == {row["output"] for row in rows}
    for row in rows:
        assert (row["byte_altered_at"], row["line_at_endpoint"]) == expected_positions[
            row["output"]
        ]
        assert row["rc"] == 0 and row["noticed"] is False
        assert row["position_relative_to_generated_blocks"] == "before_first_generated_block"
        assert row["inside_a_generated_block"] is False
        assert row["gap_class"] == "whole_file_probe_outside_generated_spans"
        assert row["generated_block_spans"], row["output"]
        assert row["byte_altered_at"] < row["generated_block_spans"][0]["begin_byte"]
        assert "not evidence either way" in row["bounded_meaning"]
        assert "D264 chooses scoped current-tree byte surveillance" in row["closure_condition"]
        assert "separate measurement" in row["closure_condition"]
    summary = disp["documentation_output_summary"]
    assert summary == {
        "documentation_outputs_not_noticed": 9,
        "probes_inside_generated_blocks": 0,
        "probes_outside_generated_blocks": 9,
        "probes_before_first_generated_block": 9,
        "whole_file_prose_surveillance_endpoint_misses": 9,
        "current_tree_prose_byte_surveillance": (
            "scoped separately by the D264 coverage boundary; this disposition remains a "
            "fixed-endpoint positional measurement and does not itself close or keep open that control"
        ),
        "generated_block_control_failures": 0,
        "no_gap_is_erased_or_passed": True,
    }


def test_the_long_entry_and_unread_interval_are_bounded_as_missing_measurement_not_coverage() -> (
    None
):
    disp = _retirement_doc()["measured_control_gap_disposition"]
    long_rows = disp["long_entries_not_run"]
    assert [row["entry"] for row in long_rows] == ["number-channel-loss-sensitivity"]
    row = long_rows[0]
    assert row["endpoint_trace_state"] == "not_run_long"
    assert row["output_alteration_controls_at_endpoint"] == 0
    assert row["fixed_interval_key_executions_under_inheritance"] == 3
    assert row["retired_interval_key_executions_under_inheritance"] == 5
    assert "not executions and not outcomes" in row["bounded_meaning"]
    assert "--long" in row["closure_condition"]
    unread = disp["unread_history_disposition"]
    assert unread["state"] == "bounded_unread_by_open_retirement_not_closed_as_coverage"
    assert unread["entries"] == 19
    assert unread["commits"] == 93
    assert unread["entry_commit_rows"] == 1767
    assert unread["distinct_key_check_executions"] == 878
    assert unread["long_entry_distinct_key_check_executions"] == 5
    assert unread["non_long_distinct_key_check_executions"] == 873
    assert "not states" in unread["bounded_meaning"]
    assert "machine-explicit permanent limitation" in unread["closure_condition"]
    assert "new measurement" in unread["closure_condition"]


def test_generated_block_position_classification_is_positional_only() -> None:
    data = b"hand\n<!-- BEGIN GENERATED: x -->\n123\n<!-- END GENERATED: x -->\ntail\n"
    spans = gs.generated_block_spans(data)
    assert len(spans) == 1
    assert spans[0]["name"] == "x"
    assert gs.byte_position_in_generated_spans(data, 0, spans) == (
        "before_first_generated_block",
        None,
    )
    inside = spans[0]["begin_byte"] + 2
    assert gs.byte_position_in_generated_spans(data, inside, spans) == (
        "inside_generated_block",
        "x",
    )
    assert gs.byte_position_in_generated_spans(data, len(data) - 1, spans) == (
        "after_last_generated_block",
        None,
    )


def test_the_retirement_workload_measurements_carry_the_old_bound_and_the_wider_unread_interval() -> (
    None
):
    doc = _retirement_doc()
    fixed = doc["workload_measurement"]["fixed_interval"]
    assert fixed["schema"] == "contabench.generated_record_retirement_interval.v1"
    assert fixed["start"] == "ffc66244056cf470ba1011d9996c5dd34693532b"
    assert fixed["end"] == FIXED_INTERVAL_END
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
    assert fixed["bounds_not_coverage"] is True
    retired = doc["workload_measurement"]["retired_interval"]
    assert retired["end"] == RETIREMENT_END
    assert retired["commits"] == 93
    assert retired["entry_commit_rows"] == 1767
    assert retired["complete_entry_commit_rows"] == 1110
    assert retired["incomplete_entry_commit_rows"] == 657
    assert retired["audit_runnable_entry_commit_rows"] == 1127
    assert retired["distinct_key_check_executions"] == 878
    assert retired["long_entry_distinct_key_check_executions"] == 5
    assert retired["non_long_distinct_key_check_executions"] == 873
    assert retired["entry_commit_rows"] == retired["commits"] * 19
    assert retired["distinct_key_check_executions"] >= fixed["distinct_key_check_executions"]
    assert retired["bounds_not_coverage"] is True
    rows = {row["id"]: row["fixed_interval"] for row in doc["entries"]}
    assert rows["number-channel-loss-sensitivity"]["long"] is True
    assert rows["number-channel-loss-sensitivity"]["check_executions_under_key_inheritance"] == 3
    assert rows["legal-source-acquisition"]["complete_commits"] == 44
    assert rows["legal-source-acquisition"]["audit_runnable_commits"] == 61
    assert rows["legal-source-acquisition"]["check_executions_under_key_inheritance"] == 50
    assert sum(row["complete_commits"] for row in rows.values()) == 920
    assert sum(row["check_executions_under_key_inheritance"] for row in rows.values()) == 735
    assert sum(row["audit_runnable_commits"] for row in rows.values()) == 937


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
    gmap = {}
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


@needs_working_tree
def test_the_retirement_control_is_strict_and_the_records_reader_passes_only_through_it() -> None:
    assert gs.supplementary_trace_problems(ROOT, _map()) == []
    assert gs.retirement_problems(ROOT) == []
    assert gs.record_problems(ROOT) == []
    # the control is not a licence to forget: the original records still lack every scoped entry
    coverage = gs.record_coverage(ROOT, _map())
    assert coverage[gs.HISTORY_REL]["missing_entries"] == RETIRED_SCOPE_IDS
    assert coverage[gs.TRACE_REL]["missing_entries"] == RETIRED_SCOPE_IDS
    rules = gs.makefile_targets(_makefile())
    assert "--no-staleness" not in rules["integration-step"]
    assert "--no-staleness" not in (ROOT / "scripts" / "integration_gate.py").read_text(
        encoding="utf-8"
    )


@needs_working_tree
def test_the_targeted_generated_content_controls_are_exactly_scoped_and_keep_the_prose_boundary() -> (
    None
):
    """D257's scoped measurement answers only the generated-content question of D247.

    The original probes remain fixed-endpoint prose-surveillance misses: a noticed byte inside
    a generated block does not digest or surveil the hand-written prose outside it. D264's
    separate byte-identity control is outside this measurement record.
    """
    assert gs.targeted_block_control_problems(ROOT) == []
    doc = json.loads((ROOT / gs.TARGETED_BLOCK_REL).read_text(encoding="utf-8"))
    retirement = json.loads((ROOT / gs.RETIREMENT_REL).read_text(encoding="utf-8"))
    gaps = [
        row
        for row in retirement["measured_control_gap_disposition"][
            "documentation_output_alterations_not_noticed"
        ]
        if row["gap_class"] == "whole_file_probe_outside_generated_spans"
    ]
    assert [(r["entry"], r["output"]) for r in doc["rows"]] == [
        (r["entry"], r["output"]) for r in gaps
    ]
    assert doc["endpoint"] == retirement["retirement"]["history_interval"]["end"]
    assert (
        doc["controls"]
        == len(gaps)
        == doc["controls_noticed"]
        == len(EXPECTED_UNNOTICED_OUTPUT_CONTROLS)
    )
    assert doc["all_controls_noticed"] is True
    assert doc["whole_file_prose_surveillance_closed"] is False
    assert not doc["entries_with_undeclared_reads"]
    assert not doc["entries_that_wrote_in_the_tree"]
    for row in doc["rows"]:
        assert row["inside_generated_content"] is True
        assert row["noticed"] is True and row["rc"] != 0
        assert row["paired_unaltered_endpoint_state"] == "current"


def test_the_targeted_byte_choice_is_inside_generated_content_not_its_markers() -> None:
    data = (
        b"hand-written prose\n"
        b"<!-- BEGIN GENERATED: toy -->\nabc 123\n<!-- END GENERATED: toy -->\n"
        b"afterwards\n"
    )
    pos, name = gs._byte_inside_generated_content(data)
    assert name == "toy"
    assert 48 <= data[pos] <= 57
    assert gs.byte_position_in_generated_spans(data, pos, gs.generated_block_spans(data))[0] == (
        "inside_generated_block"
    )
    begin = data.index(b"<!-- BEGIN GENERATED: toy -->")
    end = data.index(b"<!-- END GENERATED: toy -->")
    assert pos > begin + len(b"<!-- BEGIN GENERATED: toy -->")
    assert pos < end


def _coverage_boundary_doc() -> dict:
    return json.loads((ROOT / gs.COVERAGE_BOUNDARY_REL).read_text(encoding="utf-8"))


def test_the_coverage_boundary_is_exact_scoped_byte_surveillance_and_no_semantic_or_retroactive_closure() -> (
    None
):
    """D264 closes only current-tree prose byte surveillance for the nine measured documents."""
    assert gs.coverage_boundary_problems(ROOT) == []
    doc = _coverage_boundary_doc()
    assert doc["schema"] == "contabench.generated_staleness_coverage_boundary.v1"
    assert doc["decision"]["id"] == "D264"
    assert doc["decision"]["declarations"] == {
        "handwritten_prose": gs.PROSE_COVERAGE_DECLARATION,
        "retired_unread_history": gs.UNREAD_LIMITATION_DECLARATION,
    }
    prose = doc["handwritten_prose_surveillance"]
    assert prose["disposition"] == "scoped_current_tree_byte_surveillance_closed_reversibly"
    assert prose["documents"] == len(EXPECTED_UNNOTICED_OUTPUT_CONTROLS) == 9
    assert [
        f"{row['entry']}: {row['output']}" for row in prose["scope"]
    ] == EXPECTED_UNNOTICED_OUTPUT_CONTROLS
    assert prose["byte_surveillance_closed_for_current_tree"] is True
    assert prose["semantic_correctness_closed"] is False
    assert prose["fixed_endpoint_probe_results_reversed"] is False
    assert prose["owning_generated_output_checks_now_digest_prose"] is False
    assert prose["retroactive_endpoint_coverage"] is False
    retirement_gaps = {
        (row["entry"], row["output"]): row
        for row in _retirement_doc()["measured_control_gap_disposition"][
            "documentation_output_alterations_not_noticed"
        ]
        if row["gap_class"] == "whole_file_probe_outside_generated_spans"
    }
    for row in prose["scope"]:
        key = (row["entry"], row["output"])
        endpoint = retirement_gaps[key]
        probe = row["fixed_endpoint_probe"]
        assert probe["byte_altered_at"] == endpoint["byte_altered_at"]
        assert probe["line_at_endpoint"] == endpoint["line_at_endpoint"]
        assert probe["output_sha256_at_endpoint"] == endpoint["output_sha256_at_endpoint"]
        assert probe["noticed"] is False
        assert probe["historical_fact_not_reversed"] is True
        surveillance = row["current_tree_surveillance"]
        assert surveillance["byte_identity_required_outside_generated_blocks"] is True
        assert surveillance["semantic_review"] is False
        assert surveillance["owning_check_rewritten"] is False
        assert surveillance["generated_block_names"]
        segments = surveillance["prose_segments"]
        assert segments
        assert surveillance["prose_segment_bytes"] == sum(s["byte_length"] for s in segments)
        assert all(len(s["sha256"]) == 64 for s in segments)
        assert segments[0]["relation"] == "before_first_generated_block"
        assert segments[-1]["relation"] == "after_last_generated_block"
    residual = doc["residual_boundaries_not_closed"]
    assert residual["long_endpoint_entries_remain_unmeasured"] == [
        "number-channel-loss-sensitivity"
    ]
    assert residual["semantic_truth_of_handwritten_prose"] is False


def test_the_coverage_boundary_makes_unread_history_a_permanent_limitation_without_erasure() -> (
    None
):
    doc = _coverage_boundary_doc()
    unread = doc["retired_unread_history"]
    assert unread["disposition"] == "permanently_unread_not_coverage"
    assert unread["permanent_limitation"] is True
    assert unread["entries"] == RETIRED_SCOPE_IDS
    assert unread["commits"] == 93
    assert unread["entry_commit_rows"] == 1767
    assert unread["distinct_key_check_executions"] == 878
    assert unread["long_entry_distinct_key_check_executions"] == 5
    assert unread["non_long_distinct_key_check_executions"] == 873
    assert unread["rows_remain_labelled"] == "retired_unread_not_evidence"
    assert unread["missingness_preserved"] is True
    assert unread["interval_was_executed_as_history"] is False
    assert unread["commit_chain_state_inferred"] is False
    assert unread["workload_counts_are_outcomes"] is False
    assert unread["erased_or_rewritten"] is False
    retirement = _retirement_doc()
    assert {row["history_coverage_on_retired_interval"] for row in retirement["entries"]} == {
        "retired_unread_not_evidence"
    }
    assert (
        retirement["permanent_limitations"]["retired_unread_history"]["missingness_preserved"]
        is True
    )


def test_prose_segment_surveillance_sees_handwritten_bytes_not_generated_block_content() -> None:
    def document(prose: bytes, generated: bytes, tail: bytes = b"tail\n") -> bytes:
        return (
            prose
            + b"<!-- BEGIN GENERATED: toy -->\n"
            + generated
            + b"\n<!-- END GENERATED: toy -->\n"
            + tail
        )

    base = document(b"hand-written prose\n", b"abc 123")
    same_prose = document(b"hand-written prose\n", b"abc 124")
    changed_prose = document(b"hand-written prose?\n", b"abc 123")
    base_segments = gs.prose_segments_outside_generated_blocks(base, "toy")
    assert gs.prose_segments_outside_generated_blocks(same_prose, "toy") == base_segments
    changed_segments = gs.prose_segments_outside_generated_blocks(changed_prose, "toy")
    assert changed_segments[0]["sha256"] != base_segments[0]["sha256"]
    assert changed_segments[0]["following_block"] == "toy"
    assert base_segments[-1]["preceding_block"] == "toy"


def test_the_coverage_boundary_requires_both_machine_declaration_lines(tmp_path) -> None:
    heading = "## 2026-12-07 — D264: Test boundary\n"
    (tmp_path / "DECISIONS.md").write_text("# no decision\n", encoding="utf-8")
    with pytest.raises(gs.MapError, match="no entry"):
        gs.coverage_boundary_decision(tmp_path)
    (tmp_path / "DECISIONS.md").write_text(
        heading + "\n- **Machine declaration:** " + gs.PROSE_COVERAGE_DECLARATION + ".\n",
        encoding="utf-8",
    )
    with pytest.raises(gs.MapError, match="exactly one"):
        gs.coverage_boundary_decision(tmp_path)
    declarations = (
        "\n- **Machine declaration:** "
        + gs.PROSE_COVERAGE_DECLARATION
        + ".\n"
        + "- **Machine declaration:** "
        + gs.UNREAD_LIMITATION_DECLARATION
        + ".\n"
    )
    (tmp_path / "DECISIONS.md").write_text(heading + declarations, encoding="utf-8")
    with pytest.raises(gs.MapError, match="reversal-clause"):
        gs.coverage_boundary_decision(tmp_path)
    reversal = "- **Reversal clause:** " + "; ".join(gs.COVERAGE_REVERSAL_REQUIRED_PHRASES) + ".\n"
    (tmp_path / "DECISIONS.md").write_text(
        heading + declarations + reversal,
        encoding="utf-8",
    )
    found = gs.coverage_boundary_decision(tmp_path)
    assert found["id"] == "D264"
    assert len(found["declaration_lines"]) == 2
    assert len(found["declarations_sha256"]) == 64
    assert len(found["reversal_clause_sha256"]) == 64
    assert found["reversal_clause_required_phrases"] == list(gs.COVERAGE_REVERSAL_REQUIRED_PHRASES)


@needs_working_tree
def test_the_retirement_spec_is_required_and_explicitly_not_coverage(monkeypatch) -> None:
    gmap = _map()
    missing = copy.deepcopy(gmap)
    del missing["record_retirement"]
    monkeypatch.setattr(gs, "load_map", lambda repo: missing)
    assert gs.retirement_problems(ROOT) == [f"{gs.MAP_REL}: no record_retirement object"]

    broken = copy.deepcopy(gmap)
    broken["record_retirement"]["history_interval"]["end"] = "not-a-commit"
    monkeypatch.setattr(gs, "load_map", lambda repo: broken)
    assert any(
        "history_interval.end is not a full commit id" in p for p in gs.retirement_problems(ROOT)
    )

    laundered = copy.deepcopy(gmap)
    laundered["record_retirement"]["missing_history_is_coverage"] = True
    monkeypatch.setattr(gs, "load_map", lambda repo: laundered)
    assert any(
        "does not deny that missing history is coverage" in p for p in gs.retirement_problems(ROOT)
    )


@needs_working_tree
def test_the_retirement_control_refuses_a_silent_change_of_scope(monkeypatch) -> None:
    gmap = _map()
    shrunk = copy.deepcopy(gmap)
    shrunk["record_retirement"]["entries"] = RETIRED_SCOPE_IDS[1:]
    monkeypatch.setattr(gs, "load_map", lambda repo: shrunk)
    problems = gs.retirement_problems(ROOT)
    assert any(
        "original missing entries are not exactly the retirement scope" in p for p in problems
    )
    assert any("scope is not exactly the hand-written retirement scope" in p for p in problems)

    grown = copy.deepcopy(gmap)
    grown["record_retirement"]["entries"] = [*RETIRED_SCOPE_IDS, "review-pack"]
    monkeypatch.setattr(gs, "load_map", lambda repo: grown)
    problems = gs.retirement_problems(ROOT)
    assert any(
        "original missing entries are not exactly the retirement scope" in p for p in problems
    )
    assert any(
        "retired as unread although the primary history holds it" in p
        for p in gs.record_problems(ROOT)
    )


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
