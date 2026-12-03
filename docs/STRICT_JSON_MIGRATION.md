# Strict parsing: the migration rehearsed, the reversal, and the signature

`docs/STRICT_JSON_OPERATOR_PACKET.md` states the two choices of `ISSUES.md` issue 25 and what
each policy reads. It lists the downstream steps of a policy and says they were not rehearsed.
This document is that rehearsal, and the gate a signature would have to pass. It decides
neither choice (`DECISIONS.md` D113). The tree's parsers are as they were.

**State: read it from the tree, not from this paragraph.** `make strict-json-rehearsal-check`
says whether a completed rehearsal of this tree is committed. While the generated block at the
end is empty and `data/manifests/strict_json_migration_rehearsal.json` is absent, none has
completed. What was and was not observed is in the decision entries (D113, D119). No model is
called and no `test_frozen` item is built. No withdrawn row is scored.

## What a rehearsal is

For each scenario the working tree is copied to a temporary directory. The policy is written
into the copy's parser as source text, not as a refusal on top of the tree's reading. Then, in
the copy:

- the edited parser and the packet's policy read one corpus (the packet's probes, the
  committed T1-Real answers, seeded hostile texts) and the readings are compared;
- the cheap gates run after the edit alone, which shows what the edit invalidates;
- the steps run in order: the stored fields of the T1-Real rows are set to what the parser
  reads in their unchanged `raw_text`; `contabench replay --rewrite-artifacts`; the README
  T1-Real rows are rewritten from the summaries; `gold-hashes --write`;
  `replay --write-receipt`; `arm-harness`; `scripts/recollection.py amend` for each decision
  the amendment file names; `scripts/paper.py build`; and, in one scenario, the recollection
  plan;
- every file whose bytes moved is listed with how it moved, and every file the walk added or
  removed is named;
- the gates and a named set of test files run again;
- the tree's variants are written back and the same steps run again. The copy must then equal
  the first copy byte for byte. Nothing is restored from a saved file, so this is the reversal
  an operator without the history would run.

## What a rehearsal is not

- Not a decision, and not a result. A summary a copy took under another policy is not
  committed and is not in the README.
- Not `make validate`. The gates run are named in the manifest; so are the test files run and
  the ones left out, for their cost or because they read this manifest. Tests that fail in a copy after the migration are the ones
  that pin the reading being changed, or that hold a generated file this walk does not
  rebuild; the table names them, and an operator changes them with the behaviour.
- Not the prose. `CONTRACTS.md` section 6, `ISSUES.md` issue 25, the README sentences around
  the T1-Real table and the decision entry are written by hand and no copy has them.
- Not the mutation or named-defect reports, which take hours and hash the parser files.
- The envelope policy that refuses a fence is not walked.
- One interpreter. The copies ran under the interpreter that ran the script.
- Cache directories a tool leaves (`__pycache__`, `.pytest_cache`, `.ruff_cache`,
  `.hypothesis`, `.mypy_cache`) are not files of the tree: they are not hashed, and a copy
  that ends with one has it named in the manifest.

## Running it, and continuing a run that stopped

The untouched copy and the five scenarios are six stages, run in order, one child process at a
time. A stage that ends writes its result to a work directory outside the tree; the manifest
is assembled only when all six have one.

1. `make strict-json-rehearsal-dry-run-check` (about a minute). It makes one copy and checks
   what a rehearsal needs: a child process reads the copy's package and not another
   checkout's, `ruff`, `pytest` and `git` answer, no key reaches a child, temporary files go
   beside the copy. Then it plants defects and fails unless each is noticed: `--scratch` on
   the working tree or on a copy the rehearsal did not make, a parser edited by hand, each
   scenario's parser compared with the tree's policy instead of its own, a stray or missing
   file, a cache directory, a stored field that is not the parser's reading, a failing and a
   hanging child, a checkpoint of another tree, a torn checkpoint, a stopped stage, a work
   directory inside a repository. It walks no migration step.
2. `make strict-json-rehearsal` (tens of minutes). Progress goes to standard error and, line
   by line, to `progress.jsonl` in the work directory: every child process with its phase,
   exit code and seconds; every stage start, end, failure and resumption.
3. If it stops (a signal, a closed session, a failed tool), give the same command again on the
   same tree. Finished stages are read from their checkpoints and logged as resumed; the stage
   that was running starts again from a new copy. `ARGS="--only STAGE"` runs one stage;
   `ARGS="--work-dir DIR"` names the directory (outside every repository).
4. A checkpoint belongs to one tree: its key is a digest of every file a copy holds and of the
   interpreter's version. Any edit, a commit of other files included, gives another key and
   another default directory, and nothing of the earlier one is used. A checkpoint of another
   tree in a directory named by hand is refused and never deleted. The three files a rehearsal
   writes and the block below are not in a copy and not in the key, so a copy is the same
   before and after a rehearsal is committed, and writing does not orphan the checkpoints.
5. At the end `--write` writes the manifest, the block below,
   `data/manifests/strict_json_migration_rehearsal_run.json` (the commit and the paths that
   differed from it, each stage's times, which stages came from a checkpoint, how many
   invocations it took) and `data/manifests/strict_json_migration_rehearsal_progress.jsonl`
   (the log). `make strict-json-rehearsal-check` holds the record and the log to the
   manifest by hash. The manifest holds no time and no path; the record is of one run and a
   rerun does not reproduce it.

A child that outlives three hours (`ARGS="--step-timeout SECONDS"` changes it) is stopped and
recorded as a failed step (exit code 124); the walk goes on and the scenario does not hold. On
a machine shared with other heavy work a step took some twenty-five times its unloaded time
(D119), so read the seconds in the log before trusting a time limit. A stage is run again only
with `ARGS="--redo STAGE"`: its checkpoint is renamed, not deleted, and the log and the run
record name the stage. That is for a stage a time limit or the machine spoiled. A step that
failed on its merits is a finding to read, not a reason to rerun until it passes.

## Tools

| Command | What it does |
|---|---|
| `make strict-json-status` | Which policy each parser implements, by its source and by what it reads on the packet's probes. |
| `make strict-json-rehearsal-dry-run-check` | Preconditions and planted defects on one copy. About a minute; walks no step. `make strict-json-rehearsal-dry-run` writes `data/manifests/strict_json_rehearsal_dry_run.json`. |
| `make strict-json-rehearsal` | Runs or resumes the six stages and writes the manifest, the block below, the run record and the progress log. Tens of minutes; one child process at a time. |
| `make strict-json-rehearsal-check` | Compares the files the rehearsal depends on with the tree. Reruns nothing. |
| `make strict-json-signoff-check` | Holds `data/manifests/strict_json_signoff.json` to the tree, the packet, the rehearsal and `DECISIONS.md`. Passes on the unsigned record only while the parsers are the tree's. |
| `make strict-json-signoff-template ARGS="--amount-type P --t1-real-envelope Q"` | Prints the record and the line a signature would be. Writes nothing. |
| `scripts/strict_json_migration.py apply --decision Dnnn --amount-type P --t1-real-envelope Q` | The walk on the tree itself. Refused unless the entry named carries the signing line for exactly those policies. `--scratch` is for a copy the rehearsal made and is refused anywhere else. |

## Signing

The operator writes a dated `DECISIONS.md` entry with a reversal clause and, on a line of its
own in that entry, the line `signoff-template` prints. `apply` with that entry's id then
writes the parser and walks the steps. The record `data/manifests/strict_json_signoff.json` is
filled from the template with the entry's id and date. `signoff-check` fails when the record
names a policy the parser does not implement, when the parser was changed and the record is
unsigned, when the line is missing, quoted, indented, fenced, in another entry or withdrawn,
when the line is one the rendered page would not show as a line of its own (inside an HTML
comment or block or a math block, below a code span left open, continuing the text above it or
continued by the line below, or under an entry id that heads two entries; the page rules are
those of the authorization line, `DECISIONS.md` D094, D107 and D121),
when the consequences are not the packet's, or when the packet or the rehearsal changed after
the signature. The gate cannot tell who wrote the line; that is a matter of the commit.

A signature that keeps both of the tree's policies changes no file but the entry and the
record.

## Reversal

Before a signature there is nothing to reverse: delete nothing, the tree is unchanged. After
one, a line `WITHDRAWS-STRICT-JSON: <entry id>` in a later entry withdraws it (the marker and
the id withdraw wherever they stand on one line, as a list item, quoted or hidden, D121), and
`apply` with the tree's two policies under a new signing entry walks back. A completed rehearsal
records whether that walk restores every byte the forward walk moved, per scenario.

## Measurements

<!-- BEGIN GENERATED: strict-json-migration -->

Generated by `scripts/strict_json_migration.py` from `data/manifests/strict_json_migration_rehearsal.json`. Every row is what happened in a temporary copy. The tree's policies are `number_any` and `first_to_last_brace`.

An untouched copy: gates failing 0 of 10, focused tests failing 0, the steps leave every byte: yes.

| Scenario | Edited parser reads the corpus as the packet's policy | Steps failed | Files moved | Gates failing after the edit alone | Gates failing after the migration | Focused tests failing after the migration | Reversal restores every byte |
|---|---|---|---|---|---|---|---|
| `amount_number_plain` | yes (2646 texts) | 0 of 8 | 6 | 5 | 2 | 7 | yes |
| `amount_string_only` | yes (2646 texts) | 0 of 8 | 6 | 5 | 2 | 9 | yes |
| `envelope_object_first_then_text` | yes (2646 texts) | 0 of 8 | 6 | 5 | 2 | 3 | yes |
| `envelope_one_object_bare_or_fenced` | yes (2646 texts) | 0 of 8 | 9 | 5 | 2 | 5 | yes |
| `string_only_and_one_object_bare_or_fenced` | yes (2646 texts) | 0 of 9 | 11 | 5 | 2 | 13 | yes |

### `amount_number_plain`

Policies written: `amount_type=number_plain`.

| File moved | Kind | What moved |
|---|---|---|
| `data/manifests/gold_hashes.json` | json | 2 values, 2 of them SHA-256 digests |
| `data/manifests/pilot_pending_amendments.json` | json | 3 values, 3 of them SHA-256 digests |
| `data/manifests/replay_receipt.json` | json | 1 values, 1 of them SHA-256 digests |
| `paper/generated/tab-evidence-matrix.tex` | text | 1 lines removed, 1 added |
| `paper/generated/tab-provenance.tex` | text | 2 lines removed, 2 added |
| `src/contabench/harness/api_runner.py` | text | 0 lines removed, 5 added |
| `data/manifests/recollection_plan.json` | not rebuilt | carries the engine fingerprint; rebuilt in the scenario string_only_and_one_object_bare_or_fenced only (minutes) |

Gates failing after the source edit alone: `gold-check`, `pilot-amendments-check`, `replay`, `strict-json-packages-check`, `strict-json-signoff-check`.

Gates failing after the migration: `strict-json-packages-check`, `strict-json-signoff-check`.

Focused tests failing after the migration: `tests/test_strict_json_decision_packages.py::test_a_numeric_amount_with_an_exponent_is_read_today`, `tests/test_strict_json_decision_packages.py::test_a_stored_row_of_an_exponent_amount_keeps_the_exponent_and_reads_back`, `tests/test_strict_json_decision_packages.py::test_an_exponent_amount_is_priced_as_the_plain_amount_it_equals`, `tests/test_strict_json_decision_packages.py::test_committed_manifest_and_packet_block_are_what_the_tree_produces`, `tests/test_strict_json_decision_packages.py::test_packet_figures_for_the_amount`, `tests/test_strict_json_decision_packages.py::test_the_exponent_writing_of_a_gold_amount_is_json_and_equals_the_gold`, `tests/test_strict_json_residuals.py::test_a_numeric_amount_is_read_from_its_text_not_through_a_float`.

### `amount_string_only`

Policies written: `amount_type=string_only`.

| File moved | Kind | What moved |
|---|---|---|
| `data/manifests/gold_hashes.json` | json | 2 values, 2 of them SHA-256 digests |
| `data/manifests/pilot_pending_amendments.json` | json | 3 values, 3 of them SHA-256 digests |
| `data/manifests/replay_receipt.json` | json | 1 values, 1 of them SHA-256 digests |
| `paper/generated/tab-evidence-matrix.tex` | text | 1 lines removed, 1 added |
| `paper/generated/tab-provenance.tex` | text | 2 lines removed, 2 added |
| `src/contabench/harness/api_runner.py` | text | 0 lines removed, 2 added |
| `data/manifests/recollection_plan.json` | not rebuilt | carries the engine fingerprint; rebuilt in the scenario string_only_and_one_object_bare_or_fenced only (minutes) |

Gates failing after the source edit alone: `gold-check`, `pilot-amendments-check`, `replay`, `strict-json-packages-check`, `strict-json-signoff-check`.

Gates failing after the migration: `strict-json-packages-check`, `strict-json-signoff-check`.

Focused tests failing after the migration: `tests/test_adversarial_validation.py::test_well_formed_output_is_read_as_written`, `tests/test_strict_json_decision_packages.py::test_a_numeric_amount_with_an_exponent_is_read_today`, `tests/test_strict_json_decision_packages.py::test_a_stored_row_of_an_exponent_amount_keeps_the_exponent_and_reads_back`, `tests/test_strict_json_decision_packages.py::test_an_exponent_amount_is_priced_as_the_plain_amount_it_equals`, `tests/test_strict_json_decision_packages.py::test_committed_manifest_and_packet_block_are_what_the_tree_produces`, `tests/test_strict_json_decision_packages.py::test_packet_figures_for_the_amount`, `tests/test_strict_json_decision_packages.py::test_the_exponent_writing_of_a_gold_amount_is_json_and_equals_the_gold`, `tests/test_strict_json_residuals.py::test_a_numeric_amount_is_read_from_its_text_not_through_a_float`, `tests/test_strict_json_residuals.py::test_reading_a_numeric_amount_exactly_does_not_decide_on_another_key`.

### `envelope_object_first_then_text`

Policies written: `t1_real_envelope=object_first_then_text`.

| File moved | Kind | What moved |
|---|---|---|
| `data/manifests/gold_hashes.json` | json | 2 values, 2 of them SHA-256 digests |
| `data/manifests/pilot_pending_amendments.json` | json | 3 values, 3 of them SHA-256 digests |
| `data/manifests/replay_receipt.json` | json | 1 values, 1 of them SHA-256 digests |
| `paper/generated/tab-evidence-matrix.tex` | text | 1 lines removed, 1 added |
| `paper/generated/tab-provenance.tex` | text | 2 lines removed, 2 added |
| `src/contabench/eval/t1_real.py` | text | 1 lines removed, 4 added |
| `data/manifests/recollection_plan.json` | not rebuilt | carries the engine fingerprint; rebuilt in the scenario string_only_and_one_object_bare_or_fenced only (minutes) |

Gates failing after the source edit alone: `gold-check`, `pilot-amendments-check`, `replay`, `strict-json-packages-check`, `strict-json-signoff-check`.

Gates failing after the migration: `strict-json-packages-check`, `strict-json-signoff-check`.

Focused tests failing after the migration: `tests/test_strict_json_decision_packages.py::test_committed_manifest_and_packet_block_are_what_the_tree_produces`, `tests/test_strict_json_decision_packages.py::test_t1_real_reads_an_object_from_surrounding_text_today`, `tests/test_strict_json_residuals.py::test_t1_real_code_is_a_string_and_keeps_its_one_tolerance`.

### `envelope_one_object_bare_or_fenced`

Policies written: `t1_real_envelope=one_object_bare_or_fenced`.

| File moved | Kind | What moved |
|---|---|---|
| `README.md` | text | 3 lines removed, 3 added |
| `data/manifests/gold_hashes.json` | json | 2 values, 2 of them SHA-256 digests |
| `data/manifests/pilot_pending_amendments.json` | json | 3 values, 3 of them SHA-256 digests |
| `data/manifests/replay_receipt.json` | json | 3 values, 3 of them SHA-256 digests |
| `paper/generated/tab-evidence-matrix.tex` | text | 1 lines removed, 1 added |
| `paper/generated/tab-provenance.tex` | text | 2 lines removed, 2 added |
| `results/t1_real/opencode-go_glm-5.3-flash_dev_s0_n60.jsonl` | rows | 31 of 120 rows; fields `predicted_ncm_8` |
| `results/t1_real/opencode-go_glm-5.3-flash_dev_s0_n60_summary.json` | json | 39 values, 0 of them SHA-256 digests |
| `src/contabench/eval/t1_real.py` | text | 3 lines removed, 3 added |
| `data/manifests/recollection_plan.json` | not rebuilt | carries the engine fingerprint; rebuilt in the scenario string_only_and_one_object_bare_or_fenced only (minutes) |

Gates failing after the source edit alone: `gold-check`, `pilot-amendments-check`, `replay`, `strict-json-packages-check`, `strict-json-signoff-check`.

Gates failing after the migration: `strict-json-packages-check`, `strict-json-signoff-check`.

Focused tests failing after the migration: `tests/test_strict_json_decision_packages.py::test_committed_manifest_and_packet_block_are_what_the_tree_produces`, `tests/test_strict_json_decision_packages.py::test_packet_figures_for_t1_real`, `tests/test_strict_json_decision_packages.py::test_t1_real_reads_an_object_from_surrounding_text_today`, `tests/test_strict_json_residuals.py::test_every_committed_t1_real_row_reads_the_same_and_none_needed_a_choice`, `tests/test_strict_json_residuals.py::test_t1_real_code_is_a_string_and_keeps_its_one_tolerance`.

The README T1-Real rows the copy ended with (not in the README; not a result):

| Model | Split | Stratum | Items | Unparseable | 2 digits | 4 digits | 6 digits | 8 digits |
|---|---|---|---:|---:|---|---|---|---|
| `opencode-go/deepseek-v4.1-flash` | `dev` | `all` | `120` | `0` | `0.8750` [0.82, 0.93] | `0.7417` [0.66, 0.82] | `0.6167` [0.53, 0.71] | `0.3250` [0.24, 0.41] |
| `opencode-go/deepseek-v4.1-flash` | `dev` | `post_cutoff_real` | `60` | `0` | `0.8333` [0.73, 0.92] | `0.7500` [0.63, 0.85] | `0.6667` [0.55, 0.78] | `0.3333` [0.22, 0.47] |
| `opencode-go/deepseek-v4.1-flash` | `dev` | `public_pre_cutoff` | `60` | `0` | `0.9167` [0.83, 0.98] | `0.7333` [0.62, 0.85] | `0.5667` [0.43, 0.68] | `0.3167` [0.20, 0.43] |
| `opencode-go/glm-5.3-flash` | `dev` | `all` | `120` | `68` | `0.4000` [0.31, 0.49] | `0.3250` [0.24, 0.41] | `0.2333` [0.16, 0.31] | `0.0583` [0.02, 0.10] |
| `opencode-go/glm-5.3-flash` | `dev` | `post_cutoff_real` | `60` | `33` | `0.4167` [0.30, 0.55] | `0.3500` [0.23, 0.47] | `0.2000` [0.10, 0.30] | `0.0500` [0.00, 0.12] |
| `opencode-go/glm-5.3-flash` | `dev` | `public_pre_cutoff` | `60` | `35` | `0.3833` [0.27, 0.50] | `0.3000` [0.18, 0.42] | `0.2667` [0.15, 0.38] | `0.0667` [0.02, 0.13] |
| `opencode-go/qwen3.8-flash` | `dev` | `all` | `120` | `0` | `0.8667` [0.81, 0.92] | `0.7333` [0.65, 0.81] | `0.5000` [0.41, 0.59] | `0.2000` [0.13, 0.28] |
| `opencode-go/qwen3.8-flash` | `dev` | `post_cutoff_real` | `60` | `0` | `0.8333` [0.73, 0.92] | `0.7333` [0.62, 0.83] | `0.4500` [0.32, 0.57] | `0.1500` [0.07, 0.25] |
| `opencode-go/qwen3.8-flash` | `dev` | `public_pre_cutoff` | `60` | `0` | `0.9000` [0.82, 0.97] | `0.7333` [0.62, 0.83] | `0.5500` [0.42, 0.67] | `0.2500` [0.15, 0.37] |

### `string_only_and_one_object_bare_or_fenced`

Policies written: `amount_type=string_only`, `t1_real_envelope=one_object_bare_or_fenced`.

| File moved | Kind | What moved |
|---|---|---|
| `README.md` | text | 3 lines removed, 3 added |
| `data/manifests/gold_hashes.json` | json | 3 values, 3 of them SHA-256 digests |
| `data/manifests/pilot_pending_amendments.json` | json | 3 values, 3 of them SHA-256 digests |
| `data/manifests/recollection_plan.json` | json | 4 values, 4 of them SHA-256 digests |
| `data/manifests/replay_receipt.json` | json | 3 values, 3 of them SHA-256 digests |
| `paper/generated/tab-evidence-matrix.tex` | text | 1 lines removed, 1 added |
| `paper/generated/tab-provenance.tex` | text | 2 lines removed, 2 added |
| `results/t1_real/opencode-go_glm-5.3-flash_dev_s0_n60.jsonl` | rows | 31 of 120 rows; fields `predicted_ncm_8` |
| `results/t1_real/opencode-go_glm-5.3-flash_dev_s0_n60_summary.json` | json | 39 values, 0 of them SHA-256 digests |
| `src/contabench/eval/t1_real.py` | text | 3 lines removed, 3 added |
| `src/contabench/harness/api_runner.py` | text | 0 lines removed, 2 added |

Gates failing after the source edit alone: `gold-check`, `pilot-amendments-check`, `replay`, `strict-json-packages-check`, `strict-json-signoff-check`.

Gates failing after the migration: `strict-json-packages-check`, `strict-json-signoff-check`.

Focused tests failing after the migration: `tests/test_adversarial_validation.py::test_well_formed_output_is_read_as_written`, `tests/test_strict_json_decision_packages.py::test_a_numeric_amount_with_an_exponent_is_read_today`, `tests/test_strict_json_decision_packages.py::test_a_stored_row_of_an_exponent_amount_keeps_the_exponent_and_reads_back`, `tests/test_strict_json_decision_packages.py::test_an_exponent_amount_is_priced_as_the_plain_amount_it_equals`, `tests/test_strict_json_decision_packages.py::test_committed_manifest_and_packet_block_are_what_the_tree_produces`, `tests/test_strict_json_decision_packages.py::test_packet_figures_for_t1_real`, `tests/test_strict_json_decision_packages.py::test_packet_figures_for_the_amount`, `tests/test_strict_json_decision_packages.py::test_t1_real_reads_an_object_from_surrounding_text_today`, `tests/test_strict_json_decision_packages.py::test_the_exponent_writing_of_a_gold_amount_is_json_and_equals_the_gold`, `tests/test_strict_json_residuals.py::test_a_numeric_amount_is_read_from_its_text_not_through_a_float`, `tests/test_strict_json_residuals.py::test_every_committed_t1_real_row_reads_the_same_and_none_needed_a_choice`, `tests/test_strict_json_residuals.py::test_reading_a_numeric_amount_exactly_does_not_decide_on_another_key`, `tests/test_strict_json_residuals.py::test_t1_real_code_is_a_string_and_keeps_its_one_tolerance`.

The README T1-Real rows the copy ended with (not in the README; not a result):

| Model | Split | Stratum | Items | Unparseable | 2 digits | 4 digits | 6 digits | 8 digits |
|---|---|---|---:|---:|---|---|---|---|
| `opencode-go/deepseek-v4.1-flash` | `dev` | `all` | `120` | `0` | `0.8750` [0.82, 0.93] | `0.7417` [0.66, 0.82] | `0.6167` [0.53, 0.71] | `0.3250` [0.24, 0.41] |
| `opencode-go/deepseek-v4.1-flash` | `dev` | `post_cutoff_real` | `60` | `0` | `0.8333` [0.73, 0.92] | `0.7500` [0.63, 0.85] | `0.6667` [0.55, 0.78] | `0.3333` [0.22, 0.47] |
| `opencode-go/deepseek-v4.1-flash` | `dev` | `public_pre_cutoff` | `60` | `0` | `0.9167` [0.83, 0.98] | `0.7333` [0.62, 0.85] | `0.5667` [0.43, 0.68] | `0.3167` [0.20, 0.43] |
| `opencode-go/glm-5.3-flash` | `dev` | `all` | `120` | `68` | `0.4000` [0.31, 0.49] | `0.3250` [0.24, 0.41] | `0.2333` [0.16, 0.31] | `0.0583` [0.02, 0.10] |
| `opencode-go/glm-5.3-flash` | `dev` | `post_cutoff_real` | `60` | `33` | `0.4167` [0.30, 0.55] | `0.3500` [0.23, 0.47] | `0.2000` [0.10, 0.30] | `0.0500` [0.00, 0.12] |
| `opencode-go/glm-5.3-flash` | `dev` | `public_pre_cutoff` | `60` | `35` | `0.3833` [0.27, 0.50] | `0.3000` [0.18, 0.42] | `0.2667` [0.15, 0.38] | `0.0667` [0.02, 0.13] |
| `opencode-go/qwen3.8-flash` | `dev` | `all` | `120` | `0` | `0.8667` [0.81, 0.92] | `0.7333` [0.65, 0.81] | `0.5000` [0.41, 0.59] | `0.2000` [0.13, 0.28] |
| `opencode-go/qwen3.8-flash` | `dev` | `post_cutoff_real` | `60` | `0` | `0.8333` [0.73, 0.92] | `0.7333` [0.62, 0.83] | `0.4500` [0.32, 0.57] | `0.1500` [0.07, 0.25] |
| `opencode-go/qwen3.8-flash` | `dev` | `public_pre_cutoff` | `60` | `0` | `0.9000` [0.82, 0.97] | `0.7333` [0.62, 0.83] | `0.5500` [0.42, 0.67] | `0.2500` [0.15, 0.37] |

<!-- END GENERATED: strict-json-migration -->
