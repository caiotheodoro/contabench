# Named defects: the gate lists and the full rerun

`scripts/named_defects.py` plants one textual defect at a time in a copy of the tree and records which tests fail. This file says how a failing test is classified, what is known about the four defects no rule-stating test of the prior suite catches, and how to make the full run that `ISSUES.md` 25 still waits for. `DECISIONS.md` D090 is the entry.

No full run was made for D090. `data/manifests/named_defects_report.json` still holds the rows of `7cb6cfd` and, for S12, of `4148cf8`; D090 recomputed its totals and ran no test for them.

A full run on `21ce3d1` was started by the wave-4 verifier and had not ended when D112 was written. It ended with exit code 3. D123 commits the file it wrote and its log as an archived run with a record; it is not the report, and the report is unchanged. The sections "The run record" and "The run on `21ce3d1`" below say what that means.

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

6. Record the run: `make named-defects-record COMMIT=<sha> WORKERS=<n> EXIT=<code> PYVER=<x.y.z> LOG=<log>` writes `data/manifests/named_defects_run.json`. It runs no test and does not edit the report. "The run record" below says what it holds and what it refuses. `make named-defects-check` then says whether a tree is still that tree. A report that says its lists are held and has no record fails `tests/test_named_defect_run.py`.

`data/manifests/named_defects_d929806_verifier_run.json` stays as it is after the rerun: it is the evidence of the miscount, and the tests of section 1 of `tests/test_named_defect_gates.py` read it.

## The copies have no `.git` (D120)

Every planted tree is a copy of the files git lists, without `.git`. A test that states of the tree it is in something true only of a git working tree fails in the unmodified copy, and the run returns 1 before any defect. On the wave-5 head one test did: `tests/test_strict_json_migration.py` asserted that `--scratch` is refused in its own tree, and in a copy the flag is taken, as the rehearsal needs. D120 changed the test, not the rule: it states the rule of a working tree and of a copy built by the test, and of its own tree says which of the two it is.

`tests/test_tree_without_git.py` makes a named-defect copy and a `git archive` export of the working tree and runs that one file in each. It does not run the suite there. A test added later that is true only of a working tree is found by the baseline of a full run and by nothing sooner; on exit 1, read the failing names the script prints before looking for a red tree.

## The run record

`scripts/named_defects_run.py` (D112, rules of D123). A record is written beside a file of rows and is rebuilt from that file, the run commit and the log; six fields are told and cannot be checked by a program: the commit, the worker count, the exit code, the interpreter version, the departures and the notes under `observed`.

**Two roles.** `report`: the record `data/manifests/named_defects_run.json` of `data/manifests/named_defects_report.json`, the file the tree states its count from, and of no other file. `archived_run`: a file some run wrote, kept byte for byte (`file_sha256`), with its record at another path. An archived run is evidence about its commit and never the tree's count. A run that departed from its commit (a patched script, a deselected test) is recorded with `--departure` and can only be archived.

**Exit code of a run.**

| Code | Recorded | Meaning |
|---|---|---|
| 0 | yes | Report written; the tests that failed on the neutral edits are the gates the script listed. |
| 1 | no, refused | The unmodified copy failed a suite. Nothing was written. |
| 2 | no, refused | An anchor did not occur exactly once, or an id was unknown. Nothing was written. |
| 3 | yes | Report written; the tests that failed on the neutral edits are not the listed gates. The totals as written are not supportable. |

The code told must be the one the rows give when counted with the gate lists the script had at the run commit, which the record reads from that commit's text of the script without running it. With a log, its single `rc=N` line must say the same.

**Neutral rows.** A record needs a neutral row for every defect file of the script at the run commit, a defect row for every defect in order, and `unmodified_tree_passes_both: true`. Rows without them are not a full run and are refused; the report the tree holds today is refused for this reason. `--only` output is never recorded.

**Gate lists.** The record keeps the lists of the run (`gate_lists_of_the_run`), the lists the file is counted with (`gate_lists_of_the_file`), their difference, and the rows counted with each. After an exit 3 the lists may be corrected and the totals recomputed; the exit code stays 3 and the rows stand. A change to the lists or to a comment of the script is not a change to the rows: `script_logic_sha256` is of the script's syntax tree without the two lists.

**Listed gates missing from a row.** A listed gate fails under every defect of its file. If one does not, the rows are older than the list, or the test is not a gate. Either way the count is not supported.

**When the count besides the gates is supported on the run commit.** Only when all hold: the lists of the file are what failed on the neutral edits; no listed gate is missing from a row of its file; the run did not depart from its commit. `count_besides_gates_unsupported_on_the_run_commit_because` lists what fails.

**Commit, tree and blob ids.** `run_on` holds the commit, its tree id, the blob id of the script and the hash above. `compared_file_blobs` holds the blob id of every file of the commit under `src/contabench/` and `tests/` and of the script. Scripts other than that one, data and documents are not compared.

**State of a tree** (`make named-defects-check`, `--json` for the object). The first that applies:

| State | Script exit | Meaning |
|---|---|---|
| `no_record` | 2 | No full run is recorded. |
| `record_inconsistent` | 4 | The record is not what its file, commit and log give. In a copy without the run commit only the file and the log are read. |
| `rows_not_the_recorded_rows` | 1 | The rows of the file changed after the record. |
| `rows_not_of_this_tree` | 1 | A defect file, or the script outside its gate lists, differs from the run commit. A full run is owed. |
| `gate_lists_unshown_on_this_tree` | 1 | A test file or another source file differs. No neutral row shows which tests of this tree fail on a comment. |
| `lists_not_held` | 3 | The tree is the tree of the run and the count is not supported, for the reasons the record lists. |
| `current` | 0 | The rows are of this tree and its lists are held. For an archived run this still says nothing of the tree's report. |

`make` prints 2 for every failure; the first line of output, `exit N: state`, names the script's code. The check also prints how many commits HEAD is after the run commit; that count is not part of the state. No test compares the tree with a record, because such a test would fail on a comment line and be a byte-change gate. A record says nothing by itself about a later head: every merge that changes a file under `src/contabench/` or `tests/` leaves it behind, and only the check says so.

## Two kinds of gate (D140)

**Byte-change gate** (`BYTE_CHANGE_GATES`, `FILE_BYTE_CHANGE_GATES`): fails on any edit to its file. Owed by the neutral row and by every defect row of the file.

**Line-shift gate** (`LINE_SHIFT_GATES`): fails when an edit moves the line numbers of its file and passes on an edit that moves none. Owed by the neutral row, whose comment is a line added at the end, and by the rows of `defects_that_shift_lines` (a replacement with another number of lines than its anchor). Under a defect that moves no line it may pass or fail. It is taken out of the count for every defect of its file, so the totals never count it as a catch.

The one listed is `tests/test_generator_guards.py::test_committed_controls_are_current_and_all_held`, under `generators/suite.py`: `data/manifests/frozen_guard_controls.json` holds two problem lines of the static audit with a line number of the suite, one of them just past the end of the file.

**Telling them apart.** `make named-defects-gate-check` runs the listed gates of both kinds on two copies per defect file: one with the comment line added, one with a comment put after the last line (no line added, same syntax tree; refused where that cannot be done). On the first every listed gate of the file fails. On the second every byte-change gate fails and no line-shift gate does. It exits 3 otherwise. A test that fails on both belongs in a byte-change list; one that fails on neither is not a gate. The check runs no unlisted test, so it does not show the lists complete.

**Known to be unlisted.** Three tests of the wave-6 strict-JSON manifests fail on both neutral edits of `harness/api_runner.py` and pass on an unmodified copy (focused runs, D140 limit 2). No full run has a neutral row with them, so they are not listed and a full run on this tree exits 3. Its `fail_on_a_neutral_edit_and_are_not_listed` is then the list to add.

**After an exit 3 of a full run.** For each test under `fail_on_a_neutral_edit_and_are_not_listed`: if it also failed under every defect row of the file, list it as a byte-change gate; if it failed only under the rows of `defects_that_shift_lines`, or under none, find the line number its manifest holds before listing it as a line-shift gate, and say in a decision entry what was found. Then `make named-defects-resummarise` and `make named-defects-gate-check`.

## The run on `21ce3d1`

**It ended, exit 3 (D123).** `data/manifests/named_defects_21ce3d1_verifier_run.json` is the report the run wrote in the verifier's clone and `data/manifests/named_defects_21ce3d1_verifier_run.log` is its log, both copied byte for byte from the verifier's checkout; `data/manifests/named_defects_21ce3d1_verifier_run.record.json` is the record. The report in the tree is not replaced: `eval/loss.py` and `analysis/selective.py` changed after `21ce3d1` (D110), so those rows are not of this tree, and `make named-defects-check RECORD=data/manifests/named_defects_21ce3d1_verifier_run.record.json` names them.

**What the rows say.** Every defect file has a neutral row. On four files the tests that failed on the comment are the listed gates. On `generators/suite.py` one more failed: `tests/test_generator_guards.py::test_committed_controls_are_current_and_all_held`. That test did not fail under either defect of the file, so it is not a test that fails on any edit. Unlisted, the neutral row contradicts the lists; listed, `listed_gates_missing_from_a_row_of_their_file` names it. The table under "Exit code" assumed a test that fails on a comment is a gate and did not foresee this. D123 changes no list. The defects caught in the prior suite by gates alone are the same with the test listed or not, and the same as in the rows of `d929806` and in the report; every defect fails an adversarial test. `tests/test_named_defect_run.py` holds each of these statements to the rows.

**Since D140** the cause is traced and the test is listed as a line-shift gate (section above); the two paragraphs around this one are as D123 wrote them.

**Not decided here.** Why that test fails on a trailing comment and not on an edit inside a function was not traced. Whether the test is changed so that it does not fail on a comment, or the script gains a class for a test that fails on the neutral edit alone, is open (`ISSUES.md` 25).

**The rest of this section is as D112 wrote it, before the run ended.**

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

Steps 1 to 3 were not followed by D123: the commit of the run is no longer the tree, so its file is archived and the report is left as it was.

## Taking up a run made in another clone (D141)

`scripts/named_defects_harvest.py`. A full run takes hours and writes its report once, at the end, in the clone it ran in; the lane that reads it is seldom the lane that started it. The script reads such a run and starts or stops none.

| Target | What it does |
|---|---|
| `make named-defects-harvest-status CLONE= LOG= [PID=]` | Prints the processes whose directory is the clone and whose command names the script, the planted copies their children are in with the row each copy is, the clone's HEAD and status, and what the log says. Exits 1 while the run has not ended. No row of an unfinished run is in any file, so it names no result. |
| `make named-defects-harvest CLONE= LOG= COMMIT= WORKERS= PYVER= [PID=] [LABEL=] [WHO=] [DEPARTURE=] [DRY=1]` | When nothing is refused: copies the report and the log byte for byte to `data/manifests/named_defects_<commit>_<label>_run.json` and `.log`, writes `.record.json` (role `archived_run`) and `.comparison.json`, and writes every other comparison again. The tree's report is not touched. |
| `make named-defects-harvest-compare [RECORD=]` | Writes the comparison again. |
| `make named-defects-harvest-check` | Holds each archived run that has a comparison to its file, its log and the tree's lists. `tests/test_named_defect_harvest.py` holds the same. |
| `make named-defects-adopt RECORD= [DRY=1]` | Makes an archived run the tree's report and writes `data/manifests/named_defects_run.json`. |

**What `harvest` refuses** (exit 4, nothing written). A process of the script, or the shell that started it, with the clone as its directory, or the process id told still alive; a process list that cannot be read. A log without exactly one `rc=N` line, or with N other than 0 or 3. A clone whose HEAD or tree is not the commit told. A tracked file changed in the clone besides the report. An untracked file the script would have copied into its planted trees, unless told as a departure (the run is then archived evidence that supports no count). A compared file on the clone's disk whose blob id is not the commit's. A report that is the commit's own file. A log that does not say the report was written, or whose count line or, on 3, whose list of unlisted tests is not the report's. A report that is not the bytes the script writes from its own rows. A report newer than the end of the log. An interpreter in the clone's environment that is not the version told. Rows `named_defects_run.build` does not take as a full run with that exit code. A file already in the tree under the same name with other bytes.

**The script a run is held to (D142).** `harvest` loads `scripts/named_defects.py` from the blob of the commit told and holds the report to what that script renders and counts from the rows. The tree that takes a run up may by then list other gates, or lists of another kind; its own script would write other totals from the same rows, and a file with those totals is refused as not the run's. `status` names the rows of the planted copies with the script of the clone's HEAD and prints how many copies a full run of that script makes.

**What it cannot see.** The run itself. The worker count is told. What the clone held while the run was going is known only from what it holds when it is taken up: a file put there and removed again leaves no trace. What else ran on the machine is not recorded.

**The comparison** (`*_run.comparison.json`, generated; no test run, no blob id compared). The rows counted with the lists of the run, with the lists of this tree, and with the lists that are exactly what failed on the comments. For each test that failed on a comment and is not listed in this tree, one of three kinds, from the rows: `gate_of_every_defect_file` (failed on the comment in every defect file and under every defect), `gate_of_this_file` (failed on the comment in this file and under every defect of it), `fails_on_the_comment_alone` (did not fail under every defect of the file; listed, it is a listed gate missing from a row, and unlisted, the neutral row contradicts the lists). The first two can be listed and the rows then hold; the third cannot be settled by a list. Each such test also carries `defects_of_the_file_that_move_a_line` (defects of this tree's script whose replacement has another number of lines than its anchor) and `fails_under_exactly_the_defects_that_move_a_line`: the comment of a full run is a line added at the end of the file, so a test that holds a line number fails on it and under those defects only. The rows say no more than that; for the test the `21ce3d1` run found, no defect of `generators/suite.py` moves a line, and the field is false. Where the tree's script has a list `LINE_SHIFT_GATES`, the comparison reads it as a third list, takes its tests out of every row of their file, and hands the record script the defects that move a line (D142). It also gives, defect by defect, where the rows differ from the tree's report and from each other archived run with the gates left out, and whether the focused gate check and the neutral rows saw the same listed gates fail. It does not say whether the tree is still the tree of the run; `make named-defects-check RECORD=` does. `data/manifests/named_defects_21ce3d1_verifier_run.comparison.json` is the comparison of the run D123 archived, and says of the one test that run found what D123 found by hand.

**What `adopt` refuses.** A record that is not what its file, commit and log give; a run that departed from its commit; a file that is not as the run wrote it; a defect file, or the script outside its gate lists, that differs in this tree from the run commit; a tree that already has `named_defects_run.json`. It writes the rows of the run with totals counted by this tree's lists (the archived bytes when the lists are unchanged) and changes no list. A test file or another source file that differs from the run commit does not stop it: the check then prints `gate_lists_unshown_on_this_tree`, which is what such a report is.

## The run on `5986e38` (wave-6 verifier; not ended when D141 was written)

**What was started.** The wave-6 verifier cloned its checkout of `5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a` to `.git/w6v/tree_nd`, linked its environment as `.venv`, and started `PYTHONPATH=src .venv/bin/python scripts/named_defects.py --workers 3` once under `nice`, with both streams to `.git/w6v/logs/named_defects_full.log`; the starting shell appends `rc=<code>` and a date when the script returns. The command line is the one the process list shows.

**What the D141 lane saw**, with `make named-defects-harvest-status` on 2026-12-03 at about 18:40 UTC and with `harvest` in dry-run: the script and its starting shell alive; the clone's HEAD the commit above; `git status` in the clone one line, the untracked link `.venv`, which the script does not copy; the interpreter 3.12.16; the log empty; the report in the clone the commit's own file; three copies being run, the comment in `audit/contamination.py`, the comment in `generators/suite.py` and S01. `harvest` refused on three grounds: the run is alive, the clone holds no report of the run, the log has no `rc=` line. Nothing was copied.

**What follows from the script, not from a row.** The unmodified copy passed both suites, or the script would have returned 1. The comments in `eval/loss.py`, `harness/api_runner.py` and `analysis/selective.py` ran before the three copies seen. No result of any copy is known.

**To take it up**, in a tree that holds the run commit, once `harvest-status` exits 0:

```
V=/home/ubuntu/repos/contabench-wave6-work/verifier/.git/w6v
make named-defects-harvest-status CLONE=$V/tree_nd LOG=$V/logs/named_defects_full.log PID=2415065
make named-defects-harvest CLONE=$V/tree_nd LOG=$V/logs/named_defects_full.log PID=2415065 \
    COMMIT=5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a WORKERS=3 PYVER=3.12.16 \
    WHO='the wave-6 verifier started the run; <who> took it up' DRY=1
```

Then the same without `DRY=1`; then `make named-defects-check RECORD=data/manifests/named_defects_5986e38_verifier_run.record.json` and `make named-defects-harvest-check`; then the two test files `tests/test_named_defect_harvest.py` and `tests/test_named_defect_run.py`. Read `data/manifests/named_defects_5986e38_verifier_run.comparison.json` before anything is said of a count. On `rc=1` or `rc=2` the script wrote no report; the log alone can be committed as D136 did for `2cff9a7`. If the clone or the log is gone, the run is lost.

**Seen again for D142**, on 2026-12-03 at 20:03 UTC with the same two commands, read only: the three processes alive, the clone and the log as above (log empty, report the commit's own file), and three copies being run in the prior suite, S02, S03 and S04, the copies at positions 7 to 9 of the 29 a full run of that script makes (position 0 is the unmodified copy). `harvest` in dry-run refused on the same three grounds and copied nothing. The position of a copy says which copies were started, not what any of them gave.

**In a tree whose script is no longer the run commit's.** A lane of the same wave changes `scripts/named_defects.py` (a third list, and code besides the lists). In such a tree `harvest` still takes the run up, because the report is held to the script of `5986e38` (D142), and the comparison counts the rows with that tree's lists. `adopt` refuses there: the script outside its gate lists differs from the run commit, so the rows are not of that tree. Whether a change outside the lists that leaves the planted edits and the tests run as they were should count as the same rows is not decided; `adopt` does not tell such a change from one that alters them.

**Whether to adopt it as the report** is not decided by D141 or D142. `make named-defects-adopt RECORD=... DRY=1` says whether the rows are of the tree that asks. Every test file a later lane adds or changes leaves the adopted report at `gate_lists_unshown_on_this_tree`; `tests/test_named_defect_harvest.py` is itself such a file. Adoption replaces the report several generated files read (`data/closure/closure_spec.json`, `data/paper/paper_values.json`, `data/paper/paper_roadmap.json`), and tests of `tests/test_named_defect_run.py` and `tests/test_named_defect_gates.py` state things of the report the tree holds now; both are the adopting commit's to follow. On exit 3 the gate lists are a separate change with its own entry.

## The run on `756faac` (D164): exit 1 at the unmodified copy

One full run was started in a clean clone of `756faac` through `scripts/named_defects_logged_run.py` (`make named-defects-logged JOURNAL=...`), which journals each copy as it starts and as its row returns. The unmodified copy failed one test, `tests/test_gb_renewal_design.py::test_the_committed_design_is_what_the_tree_gives`, and the script returned 1 before any neutral or defect copy. The test passes in the clone and fails in an export without `.git`: the case of D120 above. The log and journal are `data/manifests/named_defects_756faac_baseline_exit1.log` and `.journal.jsonl`; there is no report, record or comparison of the run, and `make named-defects-harvest` would refuse it.

D164 changed the test and added it to `tests/test_tree_without_git.py`. No full run has been made since; the next one is of a commit after `756faac`. The gate lists are as D140 left them, so that run exits 3 unless `data/manifests/named_defects_gate_lists_from_5986e38_unverified.patch` (the lists the archived run of `5986e38` gives, not checked on this tree) is applied first and holds. `make named-defects-journal JOURNAL=...` says what a journal holds while a run is alive; `RESUME=1` takes up a stopped run's rows and makes the report a departure from a single run.

## The run on `98fff1a` (wave-9 start, four resumptions; ended exit 3, archived in D214)

**What it is.** The journaled full run whose incomplete journal wave 9 committed (`named_defects_98fff1a_wave9_incomplete.journal.jsonl`, class `incomplete_run_journal`) ended on 2026-12-06T11:11:52Z with exit code 3. Five processes of one journal wrote it: pid 2530036 started it on 2026-12-05T21:17Z, and pids 3676647, 3336632, 3880389 and 1316142 each resumed it with `--resume`, reusing the rows already durable in the journal. The wave-12 harvest lane took it up from the wave-10 scratch clone with `scripts/named_defects_harvest.py harvest`, which refused nothing. `data/manifests/named_defects_98fff1a_wave10_resumed_run.json` is the report byte for byte as the run wrote it, `.log` the log, `.journal.jsonl` the complete journal, `.record.json` the record (role `archived_run`), `.comparison.json` the comparison. **It is not the tree's report, it is never adopted here, and its rows are of `98fff1a`, not of this tree.** The record carries the departure honestly: the rows are not of one uninterrupted process. Inside that departure the journal is consistent: the unmodified copy ran fresh in three of the processes and passed both suites each time, no fresh row ever contradicts a reused row, and the report agrees with the journal row for row (the `completed_run_journal` label of `data/manifests/evidence_provenance.json` recomputes each of these facts).

**What the rows say.** `unmodified_tree_passes_both` is true; every one of the 23 defects and every one of the 5 neutral edits has a row; no defect is `caught_by_neither`. The adversarial suite stayed clean on every neutral edit: `new_tests_fail` is false and `new_failing_tests` empty in all five neutral rows, so no adversarial test fails merely because a comment line was added — the neutral-control design is vindicated for the adversarial suite. The exit is 3 because 85 (test, defect-file) entries of ordinary byte-following tests failed on the neutral edits without being listed: 41 distinct tests, every one of which also failed under every defect of each file it failed in, so not one is `fails_on_the_comment_alone` and no new line-shift candidate appears.

**Exactly which tests, and where.** The comparison (`failed_on_a_comment_and_not_listed_in_this_tree`, `lists_that_are_exactly_what_failed_on_the_comments`) names them; grouped by the files whose comment they failed on:

| Tests | Failed on the comment in | Count |
|---|---|---|
| `test_signing_reader_parity.py::test_the_committed_manifest_and_block_are_what_the_tree_gives`, `test_strict_json_decision_evidence.py::test_committed_manifest_and_document_block_are_what_the_tree_produces`, `test_strict_json_policy_consequences.py::test_manifest_and_document_are_what_the_tree_produces` | all five defect files | 3 (byte-change gates by observation) |
| 20 tests of `tests/test_paper.py`, 10 of `tests/test_paper_choice.py`, 2 of `tests/test_paper_roadmap.py` | `eval/loss.py` and `generators/suite.py` only | 32 per file |
| `test_strict_json_migration.py::test_the_committed_dry_run_is_of_this_tree_and_every_planted_defect_was_noticed`, `test_strict_json_migration.py::test_the_rehearsal_is_of_this_tree_and_the_document_block_is_its_rendering`, `test_strict_json_unwalked_pair_design.py::test_committed_manifest_and_document_block_are_what_the_tree_produces`, `test_strict_json_unwalked_pair_design.py::test_nothing_is_decided_or_run` | `harness/api_runner.py` only | 4 |
| `test_loss_profile_decision_deepening.py::test_committed_manifest_and_document_are_what_the_tree_builds` | `eval/loss.py` only | 1 |
| `test_gb_renewal_design.py::test_the_committed_design_is_what_the_tree_gives` | `audit/contamination.py` only | 1 |

`tests/test_generator_guards.py::test_committed_controls_are_current_and_all_held` also failed on the comment in `generators/suite.py` and under neither of its defects, exactly what the line-shift gate it is already listed as (D140) is owed to do; it is not in the table because it is listed, and the correction below does not move it. The counted totals with the lists that are exactly what failed on the comments: `caught_by_prior_suite_only_by_byte_change_gates` is S05, S11 and L02, `caught_by_neither` empty — the same three defects the rows of `d929806` and `21ce3d1` left in that list, minus G02: under G02 three tests that are no gate of `generators/suite.py` fail (`test_gb_renewal_design.py`'s two and `test_named_defect_harvest.py::test_a_planted_copy_is_told_by_its_one_edit`), so it is caught besides the gates there. S05, S11 and L02 fail gates and their adversarial tests alone, as the older rows already showed. Those totals are of `98fff1a` with hypothetical lists, a comparison artifact, not a count of any tree.

**Why they fail, as far as was traced.** Each compares a committed artifact with what the tree rebuilds, and the artifact covers the defect file: the paper gate's artifacts digest the files its claims rest on (`eval/loss.py`, `generators/suite.py`), the strict-json and signing-reader manifests cover every file under `src/contabench`, the unwalked-pair and migration artifacts cover the runner, the loss-profile packet digests the loss module, and the gb-renewal design digests the contamination module. The exact digest chain was not traced row by row in the harvest lane; the rows say what failed, and the per-file pattern — each test failing in exactly the files its artifact covers and under every defect of them — is what a byte-change gate does. No test of the adversarial suite is in the pattern.

**What transfers to this tree, and what does not.** No file under `src/contabench/` differs between `98fff1a` and the commit D214 is written at, so the defect files are byte-identical. Of the ten test files the 41 tests live in, nine are byte-identical across the same range; `tests/test_signing_reader_parity.py` changed, and its one listed test still exists under the same name. At the commit D214 was written at, twenty-one other test files were added or changed after `98fff1a`; later integrated work adds to that set. No neutral row of any run shows whether the tests of those files fail on a comment, so even a perfect application of the correction cannot promise the next full run its exit 0 — only a full run of this tree shows completeness, exactly as before. `make named-defects-check RECORD=data/manifests/named_defects_98fff1a_wave10_resumed_run.record.json` prints `gate_lists_unshown_on_this_tree` and names those files, which is the honest state of an archived run on a later tree.

**The correction package.** `data/manifests/named_defects_gate_lists_from_98fff1a_unverified.patch` is the gate-list correction these rows give, written against this tree's `scripts/named_defects.py`: the three global byte-change gates added to `BYTE_CHANGE_GATES`, the per-file tests written out inline for each file of `FILE_BYTE_CHANGE_GATES` — inline because the run record reads the lists as literals and a module-level helper would change the script logic hash (the representation defect of the first `5986e38` patch, corrected the same way the wave-10 draft corrected it). The patch is checked as far as a patch can be without applying it: it applies cleanly in a scratch copy, the patched script parses, `scripts/named_defects_run.py` reads the patched lists as literals, and the script logic hash does not move. It supersedes `named_defects_gate_lists_from_5986e38_unverified.patch` and the wave-10 draft, which are older evidence of the same kind for fewer tests. Before D235 it was **unverified**: not applied, with application owed as a separate commit under the exit-3 correction protocol above — with the honesty that its evidence is the rows of another commit, the strongest such evidence that exists, and still not a full run of this tree.

## The correction is applied (D235); completeness remains unmeasured

D235 applies the correction package above to this tree. That application is justified by the complete archived neutral rows of `98fff1a`, but it is not a new measurement of this tree: the rows remain historical, their run was a disclosed multi-process resumption, and test files added or changed after `98fff1a` still have no neutral-row evidence. The regenerated archived comparison is evidence about the correction's fit to those archived rows only. The rc=3 outcome of the archived run remains negative evidence about the earlier lists and is not adopted as evidence about this tree.

The focused gate-check of the corrected lists first ran on the pre-repair wave-14 tree and exited 3. On the added-line and inline neutral edits of all five defect files, every listed gate of both kinds failed exactly where listed and no test of another file failed — except `tests/test_loss_profile_decision_deepening.py::test_committed_manifest_and_document_are_what_the_tree_builds`, the byte-comparison gate of `src/contabench/eval/loss.py` that was added after `98fff1a`, which failed on every copy including the unmodified one. That failure was not a gate-list error: the integrated tree's committed deepening manifest and document were stale against what the tree built (part of the generated-staleness debt the wave-13 verifier counted on the integrated head; the lane reproduced the staleness on a clean archive of the base commit). That rc=3 outcome remains negative evidence about the pre-repair tree state and is not converted into a pass.

D245 then re-measured the same focused check after D231's follower repair. The committed artifact `data/manifests/named_defects_gate_check.json` is the re-measured one: `failed_on_the_unmodified_copy` is empty, every listed byte-change gate fails only in the files for which it is listed, and the line-shift control holds. This focused rc=0 artifact supersedes the stale pre-repair measurement as the current focused gate-check state, but it still shows only that the corrected listed gates behave as gates on the two kinds of neutral edit. It cannot show that no other test is a gate, and it is not the full neutral-control matrix.

The tree's report after `make named-defects-resummarise` is still the old defect rows with no neutral rows. It must not be quoted as a current-tree result. The focused `data/manifests/named_defects_gate_check.json` shows only that the corrected listed gates behave as gates on the two kinds of neutral edit; it cannot show that no other test is a gate. The next full journaled run is therefore a measurement with an open outcome: exit 0 supports the lists on this tree, exit 1 is a baseline/export defect to preserve, and exit 3 names further unplaced gates without being hidden or patched over retroactively.

## The wave-15 lane run on `8bf0f56`: baseline exit 1, not current-head matrix evidence (D255)

The journaled matrix started from the wave-15 named-defect lane head has ended. Its byte-exact journal and log are `data/manifests/named_defects_8bf0f56_wave15_baseline_exit1.journal.jsonl` and `data/manifests/named_defects_8bf0f56_wave15_baseline_exit1.log`. The journal carries one fresh non-resume header for lane commit `8bf0f56a6d0c558184679cbdb9839abe13d25389`, a start and row for the unmodified copy, and an end row with exit code 1. The failing test names are in that row, not transcribed here. No neutral copy and no defect copy started, no report was written, and nothing may be harvested, recorded, adopted or quoted as a full matrix.

That outcome is evidence only about the unmodified copy of that lane tree. It is not evidence that the integrated head fails, not evidence that it passes, not a neutral-control result, and not a defect measurement. Focused passes of the same tests on another tree do not convert the lane row into integrated-head matrix evidence either; the two kinds of evidence answer different questions.

**Resume boundary.** There are no reusable non-baseline rows. The launcher always runs the unmodified copy again in the process that writes a report, and this journal has no neutral or defect row. Its clone head also is not the tree a current-head run would measure. The file is therefore preserved as a closed negative artifact, never as a journal to resume. This does not change the journal semantics pinned by `tests/test_named_defect_logged_run.py`: a lawful `--resume` reuses durable rows only for the same script bytes, clone commit and interpreter, never reuses the unmodified row, runs only copies without a durable row, and discloses the multi-process departure when the run is recorded.

**Before any fresh current-tree matrix.** All of these must hold, and the absence of one is a refusal rather than something to patch around:

1. The lane or operator instruction explicitly authorizes the one named heavyweight matrix command, one process at a time. An ordinary worker-phase instruction is not enough.
2. The exact-validation repair has landed and the commit to be measured has a green exact `make validate` receipt through `scripts/integration_gate.py`. An interrupted, segmented, focused, hosted or in-progress validation state is not this receipt.
3. The checkout is clean at that commit, the locked environment is present, and the focused `make named-defects-gate-check` has just been rerun there, exited 0 and left `data/manifests/named_defects_gate_check.json` byte-unchanged.
4. The journal path is outside the working tree or under `.git`, does not already exist for a fresh run, and will not be copied into planted trees.

Only then start a fresh journal with `make named-defects-logged JOURNAL=<new path> WORKERS=<authorized worker count>` in the explicitly authorized lane, with `CONTABENCH_NAMED_DEFECTS_HEAVY_COMMIT` set to the exact commit being measured. The target is the controlled path: before writing a journal or starting a copy it refuses when the journal path or launch directory cannot be the one requested, when the checkout is not clean, when no exact green `make validate` receipt of HEAD exists, when that environment value is absent or names another commit, or when the committed focused gate-check artifact is not internally current and held. `make named-defects-preflight JOURNAL=<path>` prints the same mechanical facts as JSON and starts nothing. The artifact control cannot prove the time of the required fresh gate-check rerun; that ordering remains procedural. None of these controls is matrix evidence. If the matrix process is interrupted, resume the same journal only under the launcher's identity rules; do not restart a non-baseline copy with a durable row, while the unmodified copy is always run again by the process that writes the report. Exit 1 or 2 writes no report and remains negative or incomplete evidence exactly as the journal records it; exit 0 or 3 is checked against its report before any record, comparison, adoption or prose claim.

## Wave-21 launcher controls: the receipt is named, the journal is held, a stop is classified

This section describes launcher behaviour only. No matrix was started for it, and nothing in it is matrix evidence. A `DECISIONS.md` entry for it is left to the integration stage, which owns decision numbering.

**The green receipt.** The controlled path still takes its decision from `scripts/integration_gate.py` (`receipt_refusal` with the gate's required command): an exact receipt of HEAD with exit code 0 and a clean tree before and after. What is added is that the launcher also reads which file that decision was made on. `make named-defects-preflight` prints, under `validation_receipt`, the receipt path of the exact commit, whether it is present, its SHA-256 and recorded exit code, and the durable validate-progress state when one exists. A progress state (`interrupted`, a timeout) is printed as a state and is never a receipt. A launch that is allowed writes the receipt's SHA-256 into the journal header, so the journal says which receipt allowed it; if the decision is green and the file cannot be read again to be named, the launch is refused. A resumed launch is held to every control again, the receipt included.

**The preflight, control by control.** `preconditions` lists each control in a fixed order with `required`, `held` and its `refusal`; `missing_preconditions` names the ones that refuse. `problems` is exactly the refusals of that list. A control that is not asked for has `held: null`: it is neither held nor missing.

**The journal.** One launcher holds a journal at a time (an advisory lock for the life of the process, released by the kernel when the process dies, so there is no stale lock file). A second launcher on the same journal is refused before it writes. A stop in the middle of a write leaves a last line without its end; the next launcher ends that line before its own header, and the header records `earlier_last_line_cut_short`. Before this, a header written after a cut line was joined to it and lost.

**Resume.** `--resume` refuses a journal whose first line is not a header, a journal with a line that is not a JSON object anywhere except as the last line a run wrote, and a journal whose last run ended with a report code (0 or 3). The header of a resumed run carries `earlier_run` with one of:

| `classification` | What the journal shows | `evidence` |
|---|---|---|
| `interrupted_unobserved` | no end line and no signal line | `incomplete` |
| `interrupted_by_signal` | a `signal` line (SIGTERM or SIGHUP, journalled as it arrived) and no end line | `incomplete` |
| `ended_raised` | an end line with no exit code | `incomplete` |
| `ended_without_report` | an end line with a code that is not 0 or 3 | `incomplete` |
| `ended_with_report_code` | an end line with 0 or 3 | `complete`; not resumable |

`interrupted_unobserved` does not say what stopped the process. An incomplete run gives its durable rows to a resume under the identity rules above and says nothing about a copy without a row. `make named-defects-journal JOURNAL=...` prints the same classification as `last_run`, with `integrity_problems` and `last_line_cut_short`.

**Limits.** The lock is advisory and local to one machine and filesystem. SIGKILL and a machine stop cannot be journalled; they are `interrupted_unobserved`. The launcher does not stop the pytest processes of copies that were running when it was stopped: look for them (`make named-defects-harvest-status`) before a resume, or two processes may run the same copy. The receipt hash in the header is provenance a person can edit, not cryptographic authenticity.
