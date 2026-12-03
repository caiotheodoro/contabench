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
<!-- END GENERATED: strict-json-migration -->
