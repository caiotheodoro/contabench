# Named defects: the gate lists and the full rerun

`scripts/named_defects.py` plants one textual defect at a time in a copy of the tree and records which tests fail. This file says how a failing test is classified, what is known about the four defects no rule-stating test of the prior suite catches, and how to make the full run that `ISSUES.md` 25 still waits for. `DECISIONS.md` D090 is the entry.

No full run was made for D090. `data/manifests/named_defects_report.json` still holds the rows of `7cb6cfd` and, for S12, of `4148cf8`; D090 recomputed its totals and ran no test for them.

A full run on `21ce3d1` was started by the wave-4 verifier and had not ended when D112 was written; no row of it is committed. The section "The run on `21ce3d1`" below says what was seen of it and how to take it up.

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

6. Record the commit: `make named-defects-record COMMIT=<sha> WORKERS=<n> EXIT=<code> PYVER=<x.y.z>` writes `data/manifests/named_defects_run.json` (the commit, its tree, the blob ids of its files under `src/contabench/` and `tests/` and of the script, a SHA-256 of the rows). It runs no test and does not edit the report. `make named-defects-check` then says whether a tree is still that tree, and names what differs. `tests/test_named_defect_run.py` holds the record to the rows; three of its tests are skipped while no record exists.

`data/manifests/named_defects_d929806_verifier_run.json` stays as it is after the rerun: it is the evidence of the miscount, and the tests of section 1 of `tests/test_named_defect_gates.py` read it.

## The copies have no `.git` (D119)

Every planted tree is a copy of the files git lists, without `.git`. A test that states of the tree it is in something true only of a git working tree fails in the unmodified copy, and the run returns 1 before any defect. On the wave-5 head one test did: `tests/test_strict_json_migration.py` asserted that `--scratch` is refused in its own tree, and in a copy the flag is taken, as the rehearsal needs. D119 changed the test, not the rule: it states the rule of a working tree and of a copy built by the test, and of its own tree says which of the two it is.

`tests/test_tree_without_git.py` makes a named-defect copy and a `git archive` export of the working tree and runs that one file in each. It does not run the suite there. A test added later that is true only of a working tree is found by the baseline of a full run and by nothing sooner; on exit 1, read the failing names the script prints before looking for a red tree.

## The run on `21ce3d1`

Not finished when D112 was written. Nothing in `data/manifests/named_defects_report.json` changed: it holds the rows of `7cb6cfd` and `4148cf8`, no neutral row, and `gate_list_held_by_neutral_edits: false`.

**What was started.** The wave-4 verifier cloned the repository to a scratch directory inside its own checkout (`.git/w4v/tree2`), checked out `21ce3d14e60b5e60b2d529826eebd690cefdba5e`, ran `uv sync --extra dev --locked`, and started `PYTHONPATH=src .venv/bin/python scripts/named_defects.py --workers 2` once, with output to a log beside the clone. The command line is the one `ps` showed for the shell that started it. The D112 lane found the process alive, did not restart it and started no second run.

**What was seen by the D112 lane.** In the clone, `git rev-parse HEAD` printed that commit and `git status --short` printed nothing. The interpreter of its environment reports Python 3.12.16. The log was empty, as it is until the script ends. A read-only watcher, started about an hour after the run, logged each `pytest` process of the run with the planted copy it ran in and what that copy differed in from the clone; `data/manifests/named_defects_21ce3d1_run_watch.log` is that log as written, less one line in which the watcher matched its own shell. Its first lines find the run inside S04 and S05; its last line is the latest copy seen before the checkpoint. The copies it names are the defects of `DEFECTS` in order, two at a time.

**What follows from the script, not from a row.** The script returns 1 before any defect when the unmodified copy fails, so the unmodified copy passed both suites. It hands the neutral edits and then the defects to the pool in order, so the five neutral copies and S01 to S03 ran before the watcher began. No result of any copy is known: the script keeps the rows in memory and writes the report once, at the end.

**What is not known.** Whether the tests that fail on a comment are the listed gates; which defects only gates catch on this commit; the exit code. The count besides the gates in the committed report rests on the lists and on rows older than four of the listed gates.

**What else ran on the machine.** The machine has eight cores and was shared with other lanes' test runs; the load figures are in the watcher log. A copy took between about ten and about nineteen minutes there. Load changes how long a row takes, and nothing else unless a test of the suite depends on time; none is known to.

**To take it up.** If the process ended on its own, the clone holds the report it wrote, and the shell that started it appended `rc=<code>` and the clone's `git status --short` to `.git/w4v/logs/named_defects.log` and copied the report to `.git/w4v/logs/named_defects_rebuilt.json`. Then:

1. Read `rc`. On 1 or 2 nothing was written. On 0 or 3 copy `named_defects_rebuilt.json` over `data/manifests/named_defects_report.json`, byte for byte.
2. On 3, follow the table above (correct the lists, `make named-defects-resummarise`, `make named-defects-gate-check`).
3. `make named-defects-record COMMIT=21ce3d14e60b5e60b2d529826eebd690cefdba5e WORKERS=2 EXIT=<rc> PYVER=3.12.16`, then steps 2 to 5 of "After".
4. `make named-defects-check` on the tree that will carry the report. It names every file under `src/contabench/` and `tests/` that differs from `21ce3d1`. A defect file or the script there means the rows are not of that tree. A test file there means no neutral row has shown that test passes on a comment; `tests/test_named_defect_run.py` is one such file, and reads no defect file.

If the clone or the process is gone, the run is lost and is made again from "Before".
