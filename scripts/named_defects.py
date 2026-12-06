"""Plant named defects one at a time and record which tests notice.

Each defect is one textual replacement in a copy of the tree. For every defect the script runs
(a) the suite without `tests/test_adversarial_validation.py` and (b) that file alone, and writes
which of the two fails to `data/manifests/named_defects_report.json`. The unmodified copy is run
first and must pass both. Nothing here calls a model or the RFB calculator.

    PYTHONPATH=src python scripts/named_defects.py [--workers 4] [--only S01,N-loss]
    PYTHONPATH=src python scripts/named_defects.py --gate-check

A full run also plants a neutral edit (one comment line) in each file a defect touches. A test
that fails on a comment did not notice a wrong result; it is a byte-change gate, and a defect
only such tests report is counted as a change. The lists of gates below are kept by hand, so the
neutral rows are what holds them to the tree: the run exits 3 when a test fails on a neutral
edit and is not listed, or is listed and does not fail (DECISIONS.md D090,
docs/NAMED_DEFECTS_RERUN.md). `--gate-check` runs the listed gates alone on each neutral edit.

Two kinds of gate are listed (D140). A byte-change gate fails on any edit to its file. A
line-shift gate fails when an edit moves the line numbers of its file and passes on an edit
that keeps every line where it was; a comment line added at the end is the first kind of edit,
so such a test fails on the neutral row and need not fail under a defect. Both kinds are taken
out of the count of defects caught as a wrong result. `--gate-check` plants a second neutral
edit, a comment at the end of an existing line, to tell the two kinds apart.

`tests/test_adversarial_validation.py::test_named_defects_still_apply` checks that every anchor
below still occurs exactly once, so the list cannot rot silently when the code moves.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data" / "manifests" / "named_defects_report.json"
GATE_CHECK = ROOT / "data" / "manifests" / "named_defects_gate_check.json"
NEW_TESTS = "tests/test_adversarial_validation.py"
SELF_TESTS = (
    "test_named_defect_report_is_for_the_current_list",
    "test_named_defects_still_apply",
)

LOSS = "src/contabench/eval/loss.py"
RUNNER = "src/contabench/harness/api_runner.py"
SELECTIVE = "src/contabench/analysis/selective.py"
LEAK = "src/contabench/audit/contamination.py"
SUITE = "src/contabench/generators/suite.py"

# (id, file, what the defect does, text to find, replacement)
DEFECTS: tuple[tuple[str, str, str, str, str], ...] = (
    ("S01", LOSS, "abstention is free", "        return cpa_cost_brl\n", '        return Decimal("0.00")\n'),
    ("S02", LOSS, "unparseable output is scored as the right answer", '        pred = Decimal("0.00")\n', "        pred = truth\n"),
    ("S03", LOSS, "accuracy tolerance R$ 0.05 becomes R$ 5.00", 'ACCURACY_TOLERANCE_BRL = Decimal("0.05")', 'ACCURACY_TOLERANCE_BRL = Decimal("5.00")'),
    ("S04", LOSS, "bootstrap treats every item as its own cluster", "        grouped[cid].append(v)\n", "        grouped[str(len(grouped))].append(v)\n"),
    ("S05", LOSS, "an abstained answer can count as accurate", "            and (not pred.abstained)\n            and pred.predicted_tax_brl is not None\n", "            and pred.predicted_tax_brl is not None\n"),
    ("S06", LOSS, "basis points scaled by 1,000 instead of 10,000", '* Decimal("10000"))', '* Decimal("1000"))'),
    ("S07", SELECTIVE, "risk-coverage curve keeps the riskiest answers first", "    for conf in sorted(groups, reverse=True):\n", "    for conf in sorted(groups):\n"),
    ("S08", SELECTIVE, "NEV floor is the dearer trivial policy", "    nev_low = min(el_never_low, el_always) - el_policy\n", "    nev_low = max(el_never_low, el_always) - el_policy\n"),
    ("S09", LOSS, "audit_strict underpayment cost 1.75 becomes 1.50", '        c_under=Decimal("1.75"),\n', '        c_under=Decimal("1.50"),\n'),
    ("S10", LOSS, "overpayment is charged at the underpayment rate", "        return profile.c_over * (pred - truth)\n", "        return profile.c_under * (pred - truth)\n"),
    ("S11", LOSS, "an unparsed answer can count as accurate", "            pred.parsed_ok\n            and (not pred.abstained)\n", "            (not pred.abstained)\n"),
    ("S12", LOSS, "a missing prediction is skipped instead of raising", "            raise MissingPredictionError(\n                it.task_id, sum(i.task_id not in pred_map for i in items), len(items)\n            )\n", "            continue\n"),
    ("P01", RUNNER, "parser pulls a JSON object out of surrounding prose", "    candidate = m.group(1) if m else cleaned\n", '    candidate = m.group(1) if m else cleaned\n    found = re.search(r"\\{.*\\}", candidate, flags=re.DOTALL)\n    candidate = found.group(0) if found else candidate\n'),
    ("P02", RUNNER, 'parser coerces `abstain` with bool(), so "false" abstains', '        abstained = obj.get("abstain", False)\n', '        abstained = bool(obj.get("abstain", False))\n'),
    ("P03", RUNNER, "parser repairs comma decimals", "strict_json.amount(raw_tax)", 'strict_json.amount(str(raw_tax).replace(",", "."))'),
    ("P04", RUNNER, "unparseable output is recorded as an abstention", "            parsed_ok=False,\n            abstained=False,\n", "            parsed_ok=False,\n            abstained=True,\n"),
    ("P05", RUNNER, "parser accepts a JSON list holding the answer", "        obj = strict_json.loads(candidate)\n", "        obj = strict_json.loads(candidate)\n        if isinstance(obj, list) and obj:\n            obj = obj[0]\n"),
    ("L01", LEAK, "leak probe keeps company names in the decision tuple", "if k not in _IDENTIFIER_KEYS}", "if True}"),
    ("L02", LEAK, "leak probe passes on decision-tuple overlap", '"passed": (exact_overlap == 0) and (violations == 0),', '"passed": exact_overlap == 0,'),
    ("L03", LEAK, "leak probe ignores the date", '"as_of": item.as_of.isoformat(), ', '"as_of": "", '),
    ("L04", LEAK, "leak probe ignores monetary amounts when gating", "        if _decision_tuple(it) in dev_tuples:\n", "        if _decision_tuple(it, drop_amounts=True) in dev_configs:\n"),
    ("G01", SUITE, "generator seed depends on the process hash seed", "    rng = random.Random(actual_seed)\n", '    rng = random.Random(actual_seed + hash("contabench") % 1000)\n'),
    ("G02", SUITE, "generator ignores the seed argument", "    actual_seed = SPLIT_SEEDS[split] if seed is None else seed\n", "    actual_seed = SPLIT_SEEDS[split]\n"),
)  # fmt: skip


DEFECT_FILES: tuple[str, ...] = tuple(dict.fromkeys(d[1] for d in DEFECTS))
# A line of comment at the end of the file: the bytes change and nothing a test can state does.
NEUTRAL_EDIT = "\n# named-defects neutral control: a comment line, no behaviour\n"


# A comment at the end of the last line of code: the bytes change, no line is added or moved.
INLINE_NEUTRAL_EDIT = "  # named-defects neutral control: no line added"


def neutral_id(rel: str) -> str:
    return f"N-{Path(rel).stem}"


def inline_neutral_text(text: str) -> str:
    """`text` with a comment put after its last line; refuses when that is not neutral.

    The edit is neutral only when the file parses to the same syntax tree and has the same
    number of lines; a file that ends inside a string, or without a line break, is refused.
    """
    if not text.endswith("\n") or text.endswith("\\\n"):
        raise RuntimeError("the file does not end with a plain line break")
    changed = text[:-1] + INLINE_NEUTRAL_EDIT + "\n"
    if ast.dump(ast.parse(changed)) != ast.dump(ast.parse(text)):
        raise RuntimeError("a comment after the last line changes what the file parses to")
    if changed.count("\n") != text.count("\n"):
        raise RuntimeError("a comment after the last line changes the number of lines")
    return changed


def shifts_lines(old: str, new: str) -> bool:
    """True when replacing `old` by `new` moves the lines below it."""
    return old.count("\n") != new.count("\n")


def defects_that_shift_lines() -> frozenset[str]:
    """Ids of the defects whose replacement has another number of lines than its anchor."""
    return frozenset(d[0] for d in DEFECTS if shifts_lines(d[3], d[4]))


def anchors_apply(root: Path = ROOT) -> list[str]:
    """Ids of defects whose anchor does not occur exactly once, or whose replacement is a no-op."""
    bad = []
    for defect_id, rel, _what, old, new in DEFECTS:
        if (root / rel).read_text(encoding="utf-8").count(old) != 1 or old == new:
            bad.append(defect_id)
    return bad


def _copy_tree(dest: Path) -> None:
    files = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    for rel in files:
        src = ROOT / rel
        if src.is_file():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / rel)


def _pytest(tree: Path, args: list[str]) -> tuple[bool, list[str]]:
    env = {**os.environ, "PYTHONPATH": str(tree / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    where = subprocess.run(
        [sys.executable, "-c", "import contabench; print(contabench.__file__)"],
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if not Path(where).resolve().is_relative_to(tree.resolve()):
        raise RuntimeError(f"tests would import {where}, not the copy in {tree}")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", *args],
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
    )
    failed = failed_test_names(proc.stdout)
    if proc.returncode != 0 and not failed:
        failed = ["<collection or import error>"]
    return proc.returncode == 0, failed


def failed_test_names(pytest_stdout: str) -> list[str]:
    """Test functions pytest reported as FAILED or ERROR, each once, without the parameter id.

    A parameter id can hold spaces and brackets, so the name is cut at the first `[`. Rows
    written before D090 cut only an id that ended the token, and name one test once per failing
    parameter set; `names_of_tests` reads those rows the same way.
    """
    found = re.findall(r"^(?:FAILED|ERROR) (\S+)", pytest_stdout, flags=re.MULTILINE)
    return sorted({f.split("[", 1)[0] for f in found})


def names_of_tests(listed: list[str]) -> set[str]:
    return {name.split("[", 1)[0] for name in listed}


# These tests compare committed bytes that hold the engine fingerprint with the tree, so they
# fail on an edit to any fingerprinted file, a correct one included. A defect that only they
# report was noticed as a change, not as a wrong result; the report counts those separately.
# Rows three and four were added in DECISIONS.md D071: the pending-amendments register and the
# rendered replay receipt both carry `engine_sha256`. The replay test also fails when a result
# file no longer rebuilds, and a row cannot tell the two reasons apart, so a defect it alone
# reports is counted as a change only.
# The last three were added in D090. They came with wave 3 (the leak-probe protocol and its
# rehearsal check the fingerprint in `gold_hashes.json` before they do anything else; the
# recollection plan carries `engine_sha256`), failed under every defect of a full run on
# `d929806` and were not listed, so that run's total counted every defect as caught besides
# the gates.
BYTE_CHANGE_GATES: tuple[str, ...] = (
    "tests/test_provenance.py::test_committed_manifest_is_what_this_tree_produces",
    "tests/test_replay.py::test_committed_receipt_covers_every_committed_artifact_as_it_is_now",
    "tests/test_pilot_withdrawal.py::test_amendments_add_only_rows_the_manifest_does_not_name_and_match_the_tree",
    "tests/test_replay.py::test_committed_tree_replays_with_the_pilot_withdrawn",
    "tests/test_leak_probe_protocol.py::test_authorized_probe_appends_one_record_and_binds_the_evidence",
    "tests/test_leak_probe_rehearsal.py::test_preflight_on_the_committed_tree_builds_no_test_item",
    "tests/test_recollection_plan.py::test_committed_plan_and_doc_block_are_what_the_tree_produces",
    # From the neutral rows of the archived run of `98fff1a` (D214): each failed on the
    # comment in every one of the five defect files and under every defect row of that run.
    # The manifests these tests compare with the tree carry digests that cover every file
    # under `src/contabench`. The rows are of `98fff1a`, not of the tree the lists serve;
    # the tests still exist unchanged at the commit this was written for, but only a full
    # run of that tree holds or changes the list.
    "tests/test_signing_reader_parity.py::test_the_committed_manifest_and_block_are_what_the_tree_gives",
    "tests/test_strict_json_decision_evidence.py::test_committed_manifest_and_document_block_are_what_the_tree_produces",
    "tests/test_strict_json_policy_consequences.py::test_manifest_and_document_are_what_the_tree_produces",
)

# Gates of one file: a committed manifest that records the SHA-256 of that file, so its test
# fails on any edit to it and on no edit to the other defect files. The rehearsal manifest
# hashes `audit/contamination.py` and its test compares the hashes before it reads an
# expectation; under a defect in that file the row cannot tell a moved hash from an expectation
# that no longer holds, so, as with the replay test, it is counted as a change only (D090).
FILE_BYTE_CHANGE_GATES: dict[str, tuple[str, ...]] = {
    LEAK: (
        "tests/test_leak_probe_rehearsal.py::test_rehearsal_manifest_is_of_this_tree_and_every_expectation_held",
        # `gb_renewal` registers rules whose rows carry the digest of this file (D214,
        # archived run of `98fff1a`: failed on the comment in this file alone and under
        # every defect of it).
        "tests/test_gb_renewal_design.py::test_the_committed_design_is_what_the_tree_gives",
    ),
    # The paper gate and the loss-profile, strict-JSON and unwalked-pair manifests below
    # compare committed artifacts with what the tree produces, and the artifacts digest the
    # defect file named. Every entry is written out for each file: the run record reads the
    # lists as literals, and a module-level helper would change the script logic hash.
    # The evidence is the archived run of `98fff1a` (D214): each test failed on the comment
    # in exactly the files it is listed for and under every defect of those files, and no
    # adversarial test failed on any comment. Which artifact field carries the digest was
    # not traced for every row; the rows say what failed, not why.
    LOSS: (
        "tests/test_loss_profile_decision_deepening.py::test_committed_manifest_and_document_are_what_the_tree_builds",
        "tests/test_paper.py::test_a_changed_artifact_or_an_edited_generated_value_is_stale",
        "tests/test_paper.py::test_a_file_the_gate_does_not_read_and_a_second_values_file_fail",
        "tests/test_paper.py::test_a_value_does_not_survive_the_pilot_being_withdrawn_or_a_null",
        "tests/test_paper.py::test_a_withdrawn_run_or_model_named_in_the_paper_fails",
        "tests/test_paper.py::test_an_argument_step_stands_only_by_the_register",
        "tests/test_paper.py::test_an_ungated_paper_source_fails",
        "tests/test_paper.py::test_dropping_or_commenting_out_a_mandatory_block_fails",
        "tests/test_paper.py::test_every_file_read_is_in_the_artifact_table_with_a_stated_kind",
        "tests/test_paper.py::test_it_compiles_and_an_undefined_value_or_reference_stops_the_compiler",
        "tests/test_paper.py::test_planted_definitions_packages_and_numerals_fail",
        "tests/test_paper.py::test_planted_specification_fails",
        "tests/test_paper.py::test_planted_text_fails",
        "tests/test_paper.py::test_scaffold_passes_as_committed_and_its_artifacts_are_tracked",
        "tests/test_paper.py::test_status_after_a_section_and_an_uncited_negative_claim_fail",
        "tests/test_paper.py::test_submission_is_refused_while_the_pilot_is_withdrawn_and_the_tag_is_absent",
        "tests/test_paper.py::test_the_choice_of_paper_is_recorded_only_with_its_decision_entry",
        "tests/test_paper.py::test_the_gate_table_is_the_submission_conditions_and_goes_stale_with_them",
        "tests/test_paper.py::test_the_scaffold_gate_reads_no_submission_condition",
        "tests/test_paper.py::test_untracked_artifact_held_out_result_and_typed_caption_fail",
        "tests/test_paper.py::test_withdrawn_runs_model_summaries_and_nested_held_out_results_are_refused",
        "tests/test_paper_choice.py::test_a_choice_the_log_makes_and_the_specification_does_not_carry_fails",
        "tests/test_paper_choice.py::test_a_key_of_the_specification_written_twice_is_refused",
        "tests/test_paper_choice.py::test_a_malformed_choice_or_entry_id_is_refused",
        "tests/test_paper_choice.py::test_a_missing_decision_log_makes_no_choice",
        "tests/test_paper_choice.py::test_a_new_choice_is_a_new_entry_after_the_old_one_is_withdrawn",
        "tests/test_paper_choice.py::test_a_refused_line_is_named_with_its_line_number_and_reason",
        "tests/test_paper_choice.py::test_a_second_entry_that_records_a_choice_contradicts_the_first",
        "tests/test_paper_choice.py::test_a_withdrawn_choice_is_not_restored_by_writing_the_line_again",
        "tests/test_paper_choice.py::test_the_gate_passes_with_an_entry_that_makes_the_choice_and_only_then",
        "tests/test_paper_choice.py::test_the_gate_refuses_an_existing_entry_that_does_not_make_the_choice",
        "tests/test_paper_roadmap.py::test_every_claim_is_a_row_of_the_evidence_matrix_with_the_digest_of_each_file",
        "tests/test_paper_roadmap.py::test_the_whole_gate_reports_a_roadmap_problem_and_passes_when_it_is_undone",
    ),
    SUITE: (
        "tests/test_paper.py::test_a_changed_artifact_or_an_edited_generated_value_is_stale",
        "tests/test_paper.py::test_a_file_the_gate_does_not_read_and_a_second_values_file_fail",
        "tests/test_paper.py::test_a_value_does_not_survive_the_pilot_being_withdrawn_or_a_null",
        "tests/test_paper.py::test_a_withdrawn_run_or_model_named_in_the_paper_fails",
        "tests/test_paper.py::test_an_argument_step_stands_only_by_the_register",
        "tests/test_paper.py::test_an_ungated_paper_source_fails",
        "tests/test_paper.py::test_dropping_or_commenting_out_a_mandatory_block_fails",
        "tests/test_paper.py::test_every_file_read_is_in_the_artifact_table_with_a_stated_kind",
        "tests/test_paper.py::test_it_compiles_and_an_undefined_value_or_reference_stops_the_compiler",
        "tests/test_paper.py::test_planted_definitions_packages_and_numerals_fail",
        "tests/test_paper.py::test_planted_specification_fails",
        "tests/test_paper.py::test_planted_text_fails",
        "tests/test_paper.py::test_scaffold_passes_as_committed_and_its_artifacts_are_tracked",
        "tests/test_paper.py::test_status_after_a_section_and_an_uncited_negative_claim_fail",
        "tests/test_paper.py::test_submission_is_refused_while_the_pilot_is_withdrawn_and_the_tag_is_absent",
        "tests/test_paper.py::test_the_choice_of_paper_is_recorded_only_with_its_decision_entry",
        "tests/test_paper.py::test_the_gate_table_is_the_submission_conditions_and_goes_stale_with_them",
        "tests/test_paper.py::test_the_scaffold_gate_reads_no_submission_condition",
        "tests/test_paper.py::test_untracked_artifact_held_out_result_and_typed_caption_fail",
        "tests/test_paper.py::test_withdrawn_runs_model_summaries_and_nested_held_out_results_are_refused",
        "tests/test_paper_choice.py::test_a_choice_the_log_makes_and_the_specification_does_not_carry_fails",
        "tests/test_paper_choice.py::test_a_key_of_the_specification_written_twice_is_refused",
        "tests/test_paper_choice.py::test_a_malformed_choice_or_entry_id_is_refused",
        "tests/test_paper_choice.py::test_a_missing_decision_log_makes_no_choice",
        "tests/test_paper_choice.py::test_a_new_choice_is_a_new_entry_after_the_old_one_is_withdrawn",
        "tests/test_paper_choice.py::test_a_refused_line_is_named_with_its_line_number_and_reason",
        "tests/test_paper_choice.py::test_a_second_entry_that_records_a_choice_contradicts_the_first",
        "tests/test_paper_choice.py::test_a_withdrawn_choice_is_not_restored_by_writing_the_line_again",
        "tests/test_paper_choice.py::test_the_gate_passes_with_an_entry_that_makes_the_choice_and_only_then",
        "tests/test_paper_choice.py::test_the_gate_refuses_an_existing_entry_that_does_not_make_the_choice",
        "tests/test_paper_roadmap.py::test_every_claim_is_a_row_of_the_evidence_matrix_with_the_digest_of_each_file",
        "tests/test_paper_roadmap.py::test_the_whole_gate_reports_a_roadmap_problem_and_passes_when_it_is_undone",
    ),
    RUNNER: (
        "tests/test_strict_json_migration.py::test_the_committed_dry_run_is_of_this_tree_and_every_planted_defect_was_noticed",
        "tests/test_strict_json_migration.py::test_the_rehearsal_is_of_this_tree_and_the_document_block_is_its_rendering",
        "tests/test_strict_json_unwalked_pair_design.py::test_committed_manifest_and_document_block_are_what_the_tree_produces",
        "tests/test_strict_json_unwalked_pair_design.py::test_nothing_is_decided_or_run",
    ),
}


# Line-shift gates of one file (D140): a committed manifest holds a line number of that file,
# so its test fails when an edit adds or removes a line above that number and passes on an edit
# that keeps the lines where they were. The neutral edit of a full run adds lines at the end of
# the file, so such a test fails on the neutral row; it does not fail under a defect that
# replaces lines one for one, so it is not a byte-change gate and listing it as one would put
# it under `listed_gates_missing_from_a_row_of_their_file`. The one listed was found by the
# neutral row of `generators/suite.py` in the full run on `21ce3d1` (D123) and traced in D140:
# `data/manifests/frozen_guard_controls.json` holds two problem lines of the static audit that
# carry a line number of the suite, one of them the line after the end of the file.
# A line-shift gate is taken out of the count for every defect of its file, whether or not the
# defect moves a line: under a defect that moves none, the row cannot tell a control whose
# observation changed from a number that moved, so, as with the replay test, a defect it
# alone reports is counted as a change only.
LINE_SHIFT_GATES: dict[str, tuple[str, ...]] = {
    SUITE: ("tests/test_generator_guards.py::test_committed_controls_are_current_and_all_held",),
}


def gates_for(rel: str) -> tuple[str, ...]:
    """The listed byte-change gates of a defect planted in `rel`."""
    return BYTE_CHANGE_GATES + FILE_BYTE_CHANGE_GATES.get(rel, ())


def line_shift_gates_for(rel: str) -> tuple[str, ...]:
    """The listed line-shift gates of `rel`: they fail when its lines move, not on every edit."""
    return LINE_SHIFT_GATES.get(rel, ())


def not_counted_for(rel: str) -> tuple[str, ...]:
    """Every listed gate of `rel`, of both kinds: what a defect row is counted without."""
    return gates_for(rel) + line_shift_gates_for(rel)


def prior_suite_fails_on_behaviour(row: dict) -> bool:
    """True when a prior test other than the row's listed gates fails for this defect."""
    failed = names_of_tests(row["prior_suite_failing_tests"])
    return bool(failed - set(not_counted_for(row["file"])))


def listed_gates_missing_from_rows(rows: list[dict]) -> list[str]:
    """Listed gates that did not fail under a defect they must fail under.

    A byte-change gate fails under every defect of its file. A line-shift gate must fail only
    under a defect that moves a line; under the others it may pass or fail.
    """
    shifting = defects_that_shift_lines()
    missing = set()
    for r in rows:
        failed = names_of_tests(r["prior_suite_failing_tests"])
        owed = set(gates_for(r["file"]))
        if r["id"] in shifting:
            owed |= set(line_shift_gates_for(r["file"]))
        missing |= owed - failed
    return sorted(missing)


def gate_list_against_neutral_edits(neutral: list[dict]) -> dict:
    """Compare the listed gates with what failed when only a comment was planted.

    The comment is a line added at the end of the file, so the gates of both kinds are owed.
    `not_listed` inflates the count of defects caught besides the gates; `not_observed`
    deflates it. Both are per file. A file without a neutral row is unchecked.
    """
    by_file = {row["file"]: row for row in neutral}
    not_listed: dict[str, list[str]] = {}
    not_observed: dict[str, list[str]] = {}
    for rel, row in by_file.items():
        observed = names_of_tests(row["prior_suite_failing_tests"])
        listed = set(not_counted_for(rel))
        if observed - listed:
            not_listed[rel] = sorted(observed - listed)
        if listed - observed:
            not_observed[rel] = sorted(listed - observed)
    return {
        "files_without_a_neutral_row": [rel for rel in DEFECT_FILES if rel not in by_file],
        "fail_on_a_neutral_edit_and_are_not_listed": not_listed,
        "listed_and_do_not_fail_on_a_neutral_edit": not_observed,
        "new_tests_that_fail_on_a_neutral_edit": {
            rel: sorted(names_of_tests(row["new_failing_tests"]))
            for rel, row in by_file.items()
            if row["new_failing_tests"]
        },
    }


def gate_list_holds(check: dict) -> bool:
    """True only when every defect file has a neutral row and the lists equal what failed."""
    return not any(check.values())


def summarise(rows: list[dict], neutral: list[dict] | None = None) -> dict:
    neutral = list(neutral or [])
    gate_only = [
        r["id"] for r in rows if r["prior_suite_fails"] and not prior_suite_fails_on_behaviour(r)
    ]
    # A listed byte-change gate fails under every defect of its file. One that is in no such
    # row was not there, or not a gate, when the rows were made: the rows are older than the
    # list. A line-shift gate is owed only by the rows of defects that move a line.
    in_no_row = listed_gates_missing_from_rows(rows)
    check = gate_list_against_neutral_edits(neutral)
    return {
        "what": "one textual defect at a time; which tests fail",
        "prior_suite": f"tests/ without {NEW_TESTS}",
        "new_tests": NEW_TESTS,
        "new_tests_left_out": list(SELF_TESTS),
        "unmodified_tree_passes_both": True,
        "n_defects": len(rows),
        "caught_by_prior_suite": sum(r["prior_suite_fails"] for r in rows),
        "byte_change_gates": list(BYTE_CHANGE_GATES),
        "file_byte_change_gates": {rel: list(v) for rel, v in FILE_BYTE_CHANGE_GATES.items()},
        "line_shift_gates": {rel: list(v) for rel, v in LINE_SHIFT_GATES.items()},
        "line_shift_gates_are": (
            "tests that fail when an edit moves the line numbers of the file and pass on an "
            "edit that moves none; not counted for any defect of the file, owed by the neutral "
            "row and by the rows of defects_that_shift_lines"
        ),
        "defects_that_shift_lines": [d[0] for d in DEFECTS if d[0] in defects_that_shift_lines()],
        "caught_by_prior_suite_besides_byte_change_gates": sum(
            prior_suite_fails_on_behaviour(r) for r in rows
        ),
        "caught_by_prior_suite_only_by_byte_change_gates": gate_only,
        "listed_gates_missing_from_a_row_of_their_file": in_no_row,
        "neutral_edit": NEUTRAL_EDIT,
        "gate_list_against_neutral_edits": check,
        "gate_list_held_by_neutral_edits": gate_list_holds(check),
        "caught_by_new_tests": sum(r["new_tests_fail"] for r in rows),
        "caught_by_neither": [
            r["id"] for r in rows if not (r["prior_suite_fails"] or r["new_tests_fail"])
        ],
        "defects": rows,
        "neutral_controls": neutral,
    }


def _plant(tree: Path, defect: tuple[str, str, str, str, str]) -> None:
    _id, rel, _what, old, new = defect
    target = tree / rel
    text = target.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise RuntimeError(f"{_id}: anchor occurs {text.count(old)} times in {rel}")
    target.write_text(text.replace(old, new), encoding="utf-8")


def _plant_neutral(tree: Path, rel: str) -> None:
    target = tree / rel
    target.write_text(target.read_text(encoding="utf-8") + NEUTRAL_EDIT, encoding="utf-8")


def _plant_inline_neutral(tree: Path, rel: str) -> None:
    target = tree / rel
    target.write_text(inline_neutral_text(target.read_text(encoding="utf-8")), encoding="utf-8")


def _run_one(defect: tuple[str, str, str, str, str] | str | None) -> dict:
    """Run both suites on a copy: unmodified (None), a neutral edit (a path), or a defect."""
    with tempfile.TemporaryDirectory(prefix="cb-named-") as tmp:
        tree = Path(tmp)
        _copy_tree(tree)
        if isinstance(defect, str):
            _plant_neutral(tree, defect)
        elif defect is not None:
            _plant(tree, defect)
        prior_ok, prior_failed = _pytest(tree, ["tests", f"--ignore={NEW_TESTS}"])
        # Left out: the test that reads this script's own report, and the test that checks the
        # anchors, which a planted defect removes by construction.
        skip = [f"--deselect={NEW_TESTS}::{name}" for name in SELF_TESTS]
        new_ok, new_failed = _pytest(tree, [NEW_TESTS, *skip])
    return {
        "prior_suite_fails": not prior_ok,
        "prior_suite_failing_tests": prior_failed,
        "new_tests_fail": not new_ok,
        "new_failing_tests": sorted(set(new_failed)),
    }


def listed_gates_of_every_file() -> list[str]:
    """Every listed gate of either kind, once, sorted: what `--gate-check` runs."""
    return sorted({g for f in DEFECT_FILES for g in not_counted_for(f)})


def _gate_check_one(case: tuple[str, str] | None) -> list[str]:
    """Listed gates that fail on a copy with one neutral edit (None: unmodified).

    `case` is a defect file and the edit: `line_added` (the neutral edit of a full run) or
    `inline` (a comment after the last line, no line added).
    """
    with tempfile.TemporaryDirectory(prefix="cb-named-gates-") as tmp:
        tree = Path(tmp)
        _copy_tree(tree)
        if case is not None:
            rel, edit = case
            (_plant_neutral if edit == "line_added" else _plant_inline_neutral)(tree, rel)
        _ok, failed = _pytest(tree, listed_gates_of_every_file())
    return failed


def gate_check_report(
    unmodified: list[str],
    by_file: dict[str, list[str]],
    inline_by_file: dict[str, list[str]],
) -> dict:
    """What the listed gates did on the two neutral edits of each defect file.

    On an added line every gate of the file fails, of both kinds, and no gate of another file.
    On a comment after the last line the byte-change gates of the file fail and no line-shift
    gate does: that is what makes a test of the second list a line-shift gate.
    """
    files = {}
    for rel in DEFECT_FILES:
        failed, inline = set(by_file[rel]), set(inline_by_file[rel])
        byte_gates, shift_gates = set(gates_for(rel)), set(line_shift_gates_for(rel))
        files[rel] = {
            "listed_gates_that_failed": sorted(failed & byte_gates),
            "listed_gates_that_did_not_fail": sorted(byte_gates - failed),
            "gates_of_another_file_that_failed": sorted(failed - byte_gates - shift_gates),
            "line_shift_gates_that_failed": sorted(failed & shift_gates),
            "line_shift_gates_that_did_not_fail": sorted(shift_gates - failed),
            "on_an_inline_comment": {
                "listed_gates_that_failed": sorted(inline & byte_gates),
                "listed_gates_that_did_not_fail": sorted(byte_gates - inline),
                "line_shift_gates_that_failed": sorted(inline & shift_gates),
                "gates_of_another_file_that_failed": sorted(inline - byte_gates - shift_gates),
            },
        }
    return {
        "what": (
            "the listed gates alone, run on a copy with one comment line added to each defect "
            "file in turn, and on a copy with a comment put after the last line of each defect "
            "file in turn; no defect planted, no other test run"
        ),
        "does_not_show": (
            "that no other test fails on a neutral edit; only the neutral rows of a full run "
            "of scripts/named_defects.py show that"
        ),
        "neutral_edit": NEUTRAL_EDIT,
        "inline_neutral_edit": INLINE_NEUTRAL_EDIT,
        "byte_change_gates": list(BYTE_CHANGE_GATES),
        "file_byte_change_gates": {rel: list(v) for rel, v in FILE_BYTE_CHANGE_GATES.items()},
        "line_shift_gates": {rel: list(v) for rel, v in LINE_SHIFT_GATES.items()},
        "failed_on_the_unmodified_copy": unmodified,
        "files": files,
        "every_listed_gate_fails_on_its_files_and_only_there": not unmodified
        and all(
            not (
                f["listed_gates_that_did_not_fail"]
                or f["gates_of_another_file_that_failed"]
                or f["on_an_inline_comment"]["listed_gates_that_did_not_fail"]
                or f["on_an_inline_comment"]["gates_of_another_file_that_failed"]
            )
            for f in files.values()
        ),
        "every_line_shift_gate_fails_on_an_added_line_and_not_on_an_inline_comment": not unmodified
        and all(
            not (
                f["line_shift_gates_that_did_not_fail"]
                or f["on_an_inline_comment"]["line_shift_gates_that_failed"]
            )
            for f in files.values()
        ),
    }


def gate_check_holds(report: dict) -> bool:
    return bool(
        report["every_listed_gate_fails_on_its_files_and_only_there"]
        and report["every_line_shift_gate_fails_on_an_added_line_and_not_on_an_inline_comment"]
    )


def render(payload: dict) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--resummarise",
        action="store_true",
        help="recompute the report's totals from its committed rows; runs no test",
    )
    parser.add_argument(
        "--gate-check",
        action="store_true",
        help=f"run the listed gates alone on both neutral edits; writes {GATE_CHECK.name}",
    )
    parser.add_argument(
        "--only",
        default="",
        help="comma-separated defect ids or neutral ids (N-loss, ...); no report written",
    )
    args = parser.parse_args()

    if args.resummarise:
        old = json.loads(REPORT.read_text(encoding="utf-8"))
        report = summarise(old["defects"], old.get("neutral_controls"))
        REPORT.write_text(render(report), encoding="utf-8")
        print(f"rewrote the totals of {REPORT.relative_to(ROOT)}")
        return 0

    if args.gate_check:
        unmodified = _gate_check_one(None)
        cases = [(rel, edit) for edit in ("line_added", "inline") for rel in DEFECT_FILES]
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            failed = dict(zip(cases, pool.map(_gate_check_one, cases), strict=True))
        report = gate_check_report(
            unmodified,
            {rel: failed[(rel, "line_added")] for rel in DEFECT_FILES},
            {rel: failed[(rel, "inline")] for rel in DEFECT_FILES},
        )
        GATE_CHECK.write_text(render(report), encoding="utf-8")
        print(f"wrote {GATE_CHECK.relative_to(ROOT)}")
        return 0 if gate_check_holds(report) else 3

    bad = anchors_apply()
    if bad:
        print(f"anchors no longer apply: {bad}", file=sys.stderr)
        return 2
    wanted = {x for x in args.only.split(",") if x}
    known = {d[0] for d in DEFECTS} | {neutral_id(rel) for rel in DEFECT_FILES}
    if wanted - known:
        print(f"unknown ids: {sorted(wanted - known)}", file=sys.stderr)
        return 2
    defects = [d for d in DEFECTS if not wanted or d[0] in wanted]
    neutral_files = [rel for rel in DEFECT_FILES if not wanted or neutral_id(rel) in wanted]

    baseline = _run_one(None)
    if baseline["prior_suite_fails"] or baseline["new_tests_fail"]:
        print(f"unmodified tree does not pass: {baseline}", file=sys.stderr)
        return 1

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(_run_one, [*neutral_files, *defects]))

    neutral = [
        {"id": neutral_id(rel), "file": rel, "defect": "a comment line is added", **res}
        for rel, res in zip(neutral_files, results, strict=False)
    ]
    rows = [
        {"id": d[0], "file": d[1], "defect": d[2], **res}
        for d, res in zip(defects, results[len(neutral_files) :], strict=True)
    ]
    report = summarise(rows, neutral)
    if wanted:
        sys.stdout.write(render(report))
        return 0
    REPORT.write_text(render(report), encoding="utf-8")
    print(f"wrote {REPORT.relative_to(ROOT)}")
    print(
        f"{report['n_defects']} defects: prior suite {report['caught_by_prior_suite']} "
        f"({report['caught_by_prior_suite_besides_byte_change_gates']} besides the "
        "byte-change gates), "
        f"new tests {report['caught_by_new_tests']}, neither {report['caught_by_neither']}"
    )
    if not report["gate_list_held_by_neutral_edits"]:
        print(
            "the listed gates are not what failed on the neutral edits; the totals above are "
            "not supportable until the lists are corrected and `--resummarise` is run:\n"
            + json.dumps(report["gate_list_against_neutral_edits"], indent=2),
            file=sys.stderr,
        )
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
