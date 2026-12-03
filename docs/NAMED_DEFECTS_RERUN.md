# Named defects: the gate lists and the full rerun

`scripts/named_defects.py` plants one textual defect at a time in a copy of the tree and records which tests fail. This file says how a failing test is classified, what is known about the four defects no rule-stating test of the prior suite catches, and how to make the full run that `ISSUES.md` 25 still waits for. `DECISIONS.md` D090 is the entry.

No full run was made for D090. `data/manifests/named_defects_report.json` still holds the rows of `7cb6cfd` and, for S12, of `4148cf8`; D090 recomputed its totals and ran no test for them.

## How a failing test is classified

| Class | What it is | Where it is listed |
|---|---|---|
| Byte-change gate | Compares committed bytes that carry the engine fingerprint with the tree. Fails on an edit to any fingerprinted file, a correct one included. | `BYTE_CHANGE_GATES` |
| Gate of one file | Compares a committed SHA-256 of one defect file with the tree. Fails on any edit to that file. | `FILE_BYTE_CHANGE_GATES` |
| Anything else | Counted as having noticed the defect. This includes a test that rebuilds a committed manifest and fails because the defect moved a value in it; such a test noticed a wrong value without stating which rule it broke. | not listed |

A defect that only gates report was noticed as a change, not as a wrong result. The report counts it in `caught_by_prior_suite`, leaves it out of `caught_by_prior_suite_besides_byte_change_gates`, and names it in `caught_by_prior_suite_only_by_byte_change_gates`.

The lists are kept by hand. Two things hold them to the tree:

- **Neutral rows.** A full run also adds one comment line to each file a defect touches (`NEUTRAL_EDIT`) and runs both suites on that copy. A test that fails there is a gate by observation. `gate_list_against_neutral_edits` in the report names every test that failed on a comment and is not listed, every listed gate that did not fail, every adversarial test that failed, and every defect file with no neutral row. `gate_list_held_by_neutral_edits` is true only when all four are empty, and the script exits 3 otherwise.
- **The focused check.** `make named-defects-gate-check` runs only the listed gates on each neutral copy and writes `data/manifests/named_defects_gate_check.json`. It shows that every listed gate fails on a comment in the files it is listed for and passes on a comment elsewhere. It cannot show that the lists are complete, because it runs no other test.

`listed_gates_missing_from_a_row_of_their_file` in the report names listed gates that did not fail under some defect of their file. A gate fails under every defect of its file, so a name there means the rows are older than the list.

## What happened on `d929806`

`data/manifests/named_defects_d929806_verifier_run.json` is the report the wave-3 verifier's full run wrote on a scratch clone of `d929806`, byte for byte. It was not rerun here. Its summary counts every defect as caught besides the gates, because these tests, added in wave 3, fail under every row and were not in the list the script had:

- `tests/test_leak_probe_protocol.py::test_authorized_probe_appends_one_record_and_binds_the_evidence`
- `tests/test_leak_probe_rehearsal.py::test_preflight_on_the_committed_tree_builds_no_test_item`
- `tests/test_recollection_plan.py::test_committed_plan_and_doc_block_are_what_the_tree_produces`

`tests/test_named_defect_gates.py` recomputes the count from those rows three ways: with the gates the script had, with these added, and with the gate of `audit/contamination.py` added as well. The first is every defect; the second leaves out S05, S11 and G02; the third leaves out L02 too. The third is the same set of defects the committed report of `7cb6cfd` already left out, on a tree where none of the three tests existed.

## The residual defects

Each fails a test of `tests/test_adversarial_validation.py` in both sets of rows, so none is caught by nothing. In the prior suite each fails gates only.

| Defect | What it plants | Prior suite, rows of `d929806` | Adversarial test that fails |
|---|---|---|---|
| S05 | an abstained answer can count as accurate (`eval/loss.py`) | the gates of `BYTE_CHANGE_GATES` | `test_abstained_or_unparsed_answers_never_count_as_accurate` |
| S11 | an unparsed answer can count as accurate (`eval/loss.py`) | the gates of `BYTE_CHANGE_GATES` | the same test |
| G02 | the generator ignores the seed argument (`generators/suite.py`) | the gates of `BYTE_CHANGE_GATES` | `test_the_seed_changes_the_items` |
| L02 | the leak probe passes on decision-tuple overlap (`audit/contamination.py`) | those gates and the gate of its file | `test_leak_probe_finds_a_planted_copy` |

**L02 and the rehearsal.** `tests/test_leak_probe_rehearsal.py::test_rehearsal_manifest_is_of_this_tree_and_every_expectation_held` fails under L02, and it also reads expectations about the probe. Whether it would catch L02 with its manifest rebuilt was tried once for D090, on scratch copies outside the tree: a comment line in `audit/contamination.py` on one, L02 on the other, then `gold-hashes --write` and `scripts/leak_probe_rehearsal.py --write` on each. Both rehearsals held every expectation, and the two rebuilt manifests differed only in the SHA-256 of `contamination.py`. So the rehearsal does not read the field L02 changes, and its test fails under L02 for the moved hash alone. The copies were deleted; the trial is not a committed artifact and is repeated by the commands above.

**Not decided here.** Whether a defect caught only by `tests/test_adversarial_validation.py` and by gates is caught well enough is the owner's question. The split between the prior suite and that file dates from D057 and both run in `make validate`. No test was added for them, and none was moved between the two sets.

## The full rerun

Not run for D090. It runs the whole suite once per row, so it belongs on a machine with nothing else on it.

**Before.**

1. A clean checkout of the commit the rows are to be of: `git status --short` prints nothing. Untracked files that are not ignored are copied into every planted tree.
2. The locked environment (`uv sync --extra dev --locked`). No key is needed; no model is called; `test_frozen` is not built.
3. `make named-defects-gate-check` exits 0 and leaves `data/manifests/named_defects_gate_check.json` unchanged. If it exits 3 a listed gate is no longer a gate, or fails on a file it is not listed for: correct the lists first.

**Run.**

```bash
make named-defects WORKERS=2
```

One process, started once. The script runs the unmodified copy first, then the neutral rows and the defects, `WORKERS` copies at a time, each in its own temporary directory. It writes the report only at the end, so a run that is stopped writes nothing and is recorded as stopped, as in D086. `--only` prints to the terminal and never writes the report; do not assemble a report from `--only` runs without saying so row by row.

**Exit code.**

| Code | Meaning | What to do |
|---|---|---|
| 0 | Report written; the lists equal what failed on the neutral edits. | Go to "After". |
| 1 | The unmodified copy fails a suite. Nothing written. | The tree is not green; fix that first. |
| 2 | An anchor no longer occurs exactly once, or an unknown id. Nothing written. | Move the anchor in `DEFECTS`, in its own commit. |
| 3 | Report written; the lists are not what failed on the neutral edits. The totals are not supportable. | Read the names on stderr or under `gate_list_against_neutral_edits`. For each, read the test and decide whether it compares committed bytes. Edit `BYTE_CHANGE_GATES` or `FILE_BYTE_CHANGE_GATES`, then `make named-defects-resummarise` and `make named-defects-gate-check`. The rows do not change and no rerun is needed, since no defect file was edited. An adversarial test that fails on a comment is a defect of that test; fix it and rerun. |

**After.**

1. `git status --short` shows the report, and the gate check if the lists changed. Nothing else.
2. Run `tests/test_named_defect_gates.py`, and `test_named_defect_report_is_for_the_current_list` and `test_named_defects_still_apply` of `tests/test_adversarial_validation.py`.
3. In the report: `unmodified_tree_passes_both` true, `gate_list_held_by_neutral_edits` true, `listed_gates_missing_from_a_row_of_their_file` empty, a neutral row for each file of `DEFECT_FILES`.
4. Write the decision entry: the commit the rows are of (not the commit that carries the report), the worker count, what else ran on the machine, and the lists `caught_by_prior_suite_only_by_byte_change_gates` and `caught_by_neither` as the report has them. A defect that moved into either list is reported there, not fixed in the same commit.
5. Update `ISSUES.md` 25.

`data/manifests/named_defects_d929806_verifier_run.json` stays as it is after the rerun: it is the evidence of the miscount, and the tests of section 1 of `tests/test_named_defect_gates.py` read it.
