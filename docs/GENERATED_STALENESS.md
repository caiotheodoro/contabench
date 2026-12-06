# Generated files against their inputs, commit by commit

The wave-6 integration merged fifteen lanes one after another and rebuilt the generated files
once, on the merged tree. `DECISIONS.md` D134 says, as its first known limit, that the merge
commits before that rebuild were not validated one by one and that generated manifests are
stale in several of them; the wave-6 verifier lists it as finding N7. This document is the
audit of that statement and the check that is meant to keep it from recurring (D147).

Nothing here rewrites a commit. The merge commits stay in history as they are, with what they
carried.

## What is read

`data/staleness/generated_file_map.json` is written by hand. An entry names

- `outputs`: the files one generator writes;
- `check`: the Makefile target that says whether those files are what the tree gives;
- `inputs`: patterns over the tracked files that check reads (`dir/**` is everything under
  `dir`);
- `build`: the target that rewrites the outputs, for the reader;
- `run_record: true` when the outputs record a run the check cannot repeat (a mutation run, a
  rehearsal) and the check compares the hashes that record names;
- `reads_history: true` when the check reads git history, so that it is run at every commit.

Two lists keep the map honest about what it leaves out. `checks_not_mapped` holds every
Makefile target ending in `-check` that is not the check of an entry, with the reason.
`outputs_not_mapped` holds every tracked file under a directory the map calls generated
(`generated_directories`) that is the output of no entry, with the reason. `make
generated-map-check` (seconds, also a test) fails when a `-check` target or a file under those
directories is on neither side. A lane that adds a manifest or a check target has to say which.

## How a commit is read

`scripts/generated_staleness.py` makes one clone under a temporary directory, checks out the
commit and runs `make <check>` there with the Makefile of that commit, one process at a time.
Exit 0 is `current`. Any other exit is `fails`, and the last lines printed are kept. The script
does not decide whether a failing check failed because a file is stale: the lines are there to
be read.

A check is run once per key. The key of an entry at a commit is the rule of its target in that
commit's Makefile, without the description after `##`, and the blob id of every tracked file
its inputs and outputs match. A commit whose key was already run takes the state of that run
and says so (`inherited_from`). This is sound only if `inputs` names everything the check
reads. So every run is traced: each Python process the recipe starts loads an audit hook that
writes down the files it opens under the clone, and a tracked file a check opened that no
pattern of its entry covers is recorded as an undeclared read.

## What a merge is asked

For the first commit at which an entry fails after being current, the record keeps the files
of the entry that moved since the first parent and, when the commit is a merge, the state of
the same entry at the second parent, the tip of the merged lane:

- `both_parents_current_the_merge_is_not`: each side was current alone and the merge is not.
  No lane could have seen it; only a rebuild in the merge commit prevents it.
- `the_merged_lane_tip_already_fails`: the lane was merged with the check already failing on
  its own tip.
- `the_lane_has_no_such_file_or_check`: the entry came from the other side.

## After each merge

    make merge-staleness-check                 # HEAD against its first parent
    make merge-staleness-check COMMIT=<merge>  # any commit against its first parent
    make head-staleness-check                  # every entry, nothing skipped

The first runs the checks of the entries whose inputs or outputs moved since the first parent
and exits 2 naming those that fail, with the inputs that moved. It reads the commit, not the
working tree, so what it passes is what was committed. The integration is expected to run it
after each merge commit and to rebuild inside that merge (`git commit --amend` before the next
merge, or a rebuild commit recorded as such) what it names. This is a procedure the tree
offers; nothing enforces it on a branch, and `make validate` does not run it.

## Wave 6, as read

<!-- BEGIN GENERATED: generated_staleness history -->
Read on the first-parent chain `5986e38` to `ffc6624`: 21 commits, 15 of them merges, 43 entries (7 of them marked long in the map and not run), 323 check runs, 351 states taken from a run at another commit. Merge commits on which at least one check fails: 14.

| commit | merge | checks failing | first failing here |
|---|---|---|---|
| `5986e38` | no | 1 | - |
| `4e85da4` | yes | 0 | - |
| `d8272ca` | yes | 1 | statute-mutants-report |
| `7143228` | yes | 1 | - |
| `940c049` | yes | 1 | - |
| `6d17ce6` | yes | 1 | - |
| `e87d2a9` | yes | 1 | - |
| `40d0440` | yes | 2 | decision-scope |
| `48d1c09` | yes | 2 | - |
| `b6f160d` | yes | 2 | - |
| `af42251` | yes | 2 | - |
| `d69fbd9` | yes | 2 | - |
| `60a70df` | yes | 2 | - |
| `73ff51b` | yes | 2 | - |
| `f11534e` | yes | 2 | - |
| `094dc87` | yes | 2 | - |
| `e59cee4` | no | 1 | - |
| `4fa165c` | no | 2 | loss-profile-deepening |
| `8a4259b` | no | 1 | - |
| `07abffb` | no | 2 | regeneration-only-exercise |
| `ffc6624` | no | 1 | - |

| entry | first failing commit | merge | how | repaired at | at head |
|---|---|---|---|---|---|
| `statute-mutants-report` | `5986e38` | no | fails at base | `4e85da4` | current |
| `regeneration-only-exercise` | `07abffb` | no | went stale | - | fails |
| `decision-scope` | `40d0440` | yes | both parents current the merge is not | `e59cee4` | current |
| `loss-profile-deepening` | `4fa165c` | no | went stale | `8a4259b` | current |

Entries with no failing commit on the chain: 33.

No run opened a tracked file its entry does not name.
<!-- END GENERATED: generated_staleness history -->

The record is `data/manifests/generated_staleness_history.json`: per entry, the state at each
commit, the events, the lines the failing check printed and the files that moved.

## The map against one commit

<!-- BEGIN GENERATED: generated_staleness trace -->
Read on `ffc6624`: 43 entries, 7 marked long and not run, 35 current, 1 failing (`regeneration-only-exercise`). Outputs altered by one byte: 80; noticed by the check: 65.

Not noticed:
- `h4-signoff-packet: docs/H4_SIGNOFF_PACKET.md`
- `planalto-hashes: data/manifests/planalto_source_hashes.json`
- `planalto-hashes: data/manifests/planalto_tipi_source_hashes.json`
- `planalto-archive: data/manifests/planalto_archive.json`
- `source-archive: data/manifests/source_archive.json`
- `selective-pair-packages: docs/SELECTIVE_PAIRS_OPERATOR_PACKET.md`
- `strict-json-packages: docs/STRICT_JSON_OPERATOR_PACKET.md`
- `strict-json-consequences: docs/STRICT_JSON_POLICY_CONSEQUENCES.md`
- `closure-matrix: docs/CLOSURE_MATRIX.md`
- `closure-matrix: docs/CLOSURE_SIGNOFF_PACKETS.md`
- `evidence-provenance: docs/EVIDENCE_PROVENANCE.md`
- `gb-renewal-design: docs/GB_RENEWAL_PROTOCOL.md`
- `strict-json-evidence: docs/STRICT_JSON_DECISION_EVIDENCE.md`

Not noticed, in a record of a run the check cannot repeat:
- `review-kind-plantings: data/manifests/review_kind_plantings.json`
- `strict-json-rehearsal: docs/STRICT_JSON_MIGRATION.md`

No check opened a tracked file its entry does not name.
<!-- END GENERATED: generated_staleness trace -->

The record is `data/manifests/generated_file_trace.json`.

## Bounded missing coverage of the two records

Both records above were read with the wave-7 map. Entries added to the map after that reading are
not in either record. `data/manifests/generated_staleness_debt.json` is the machine-readable
boundary of that debt: the hand-written map carries a frozen `record_debt_scope`, and
`make generated-staleness-debt-check` fails if an entry outside that scope is missing, if a scoped
entry is present in either record, or if the artifact is not what the tree gives.

This is deliberately **not** a trace or history repair. The debt file runs no check, alters no
output and infers no current, failing or repaired state. It now carries a sharper machine boundary
as well as the list of names: for each scoped entry, the first first-parent commit at which the map
entry, its check target and every output are present together, and the first appearances of the map
entry and target themselves. Those facts are read from git history. They narrow where a real repair
must begin; they are presence evidence only, not a staleness reading. The hand-written map also names
one immutable interval end, the public wave-12 integrated base of the wave-13 sharpening lane; the
generated block below prints the exact git-only workload counts inside that closed interval. They
measure what the existing audit key discipline would have to execute, not whether any execution
passed. No current HEAD or count of later commits is written into the artifact, because either one
would make the committed disclosure stale at the next commit without adding evidence. In an exported
copy without git metadata the committed boundary is carried rather than recomputed; the artifact
says so.

<!-- BEGIN GENERATED: generated_staleness debt -->
The frozen missing-coverage scope holds 19 entries. The strict record check still fails: the rows below bound the repair workload and are not history, trace, current, failing or repaired evidence.

On the immutable first-parent interval `ffc6624` to `2320a6d`: 83 commits, 1577 entry/commit rows, 920 with entry, target and every output present, and 735 distinct entry keys under the audit's inheritance key. Of those distinct keys, 3 belong to entries marked long and 732 do not. At the fixed interval end 40 scoped output files are present, so one-output-at-a-time trace controls are at most 40 alteration runs under the existing trace discipline.

| entry | complete rows | runnable rows | key executions | long | outputs at end |
|---|---:|---:|---:|---|---:|
| `number-channel-loss-sensitivity` | 11 | 11 | 3 | yes | 2 |
| `signing-reader-parity` | 67 | 67 | 66 | no | 2 |
| `integration-gate-controls` | 81 | 81 | 4 | no | 1 |
| `integration-chain` | 81 | 81 | 81 | no | 2 |
| `integration-merge-validation` | 48 | 48 | 48 | no | 1 |
| `m15-offset-cap` | 71 | 71 | 21 | no | 2 |
| `statute-report-adoption` | 69 | 69 | 69 | no | 2 |
| `statute-mutant-rerun-readiness` | 30 | 30 | 9 | no | 2 |
| `review-production-path` | 65 | 65 | 64 | no | 2 |
| `review-operator-packet` | 47 | 47 | 41 | no | 2 |
| `strict-json-unwalked-pair-design` | 63 | 63 | 62 | no | 2 |
| `strict-json-unwalked-pair-readiness` | 46 | 46 | 45 | no | 2 |
| `legal-source-acquisition` | 44 | 61 | 50 | no | 5 |
| `operator-decisions` | 59 | 59 | 58 | no | 2 |
| `operator-decision-agenda` | 42 | 42 | 41 | no | 2 |
| `merge-validation-backfill` | 28 | 28 | 28 | no | 2 |
| `merge-validation-structural-barrier` | 17 | 17 | 17 | no | 2 |
| `operator-execution-runbook` | 27 | 27 | 26 | no | 2 |
| `reviewer-answer-intake` | 24 | 24 | 2 | no | 3 |

A distinct key is not a passed check. It is the unit that the audit would have to execute once before inheritance; no execution happened for this boundary.
<!-- END GENERATED: generated_staleness debt -->

The strict `make generated-staleness-records-check` continues to fail while the records do not hold
the scoped entries; the debt control only keeps the failure exactly scoped and visible. A later
repair has to read the records again with a current map, or commit a supplementary record with a
control at least as strict, and retire the scope in the same open change.

## Planted cases

`data/manifests/generated_staleness_controls.json` (`make generated-staleness-controls`,
seconds, checked by a test) runs the same functions on a scripted repository of one generator
and two inputs: a merge of two lanes each current alone, the same merge with the rebuild
inside it, a lane merged already stale, an ordinary commit that goes stale before an unrelated
merge, a change to a file nothing reads, an output edited by hand, a map that leaves an input
out, and seven defects of the map. They show what the audit says of a case made for it. They
are not evidence about this repository.

## Limits

- **A failing check is not always a stale file.** A check can fail in a scratch clone for a
  reason of its own (a file outside the tree, a tool that is not installed, the commit's own
  defect). The record keeps the lines; the reading is the reader's.
- **Inherited states rest on the map.** A file read by a process that is not Python, or
  through a route the audit hook does not see, is not traced. An entry with a missing input
  inherits a state it should not; the planted case
  `an_input_missing_from_the_map_is_named_and_shown_to_matter` shows it happening.
- **The patterns are those of the map as it is now**, applied to every commit of the chain.
  A check of an older commit that read other files is covered only as far as the patterns are
  wide.
- **One run each, one interpreter, one machine.** The second interpreter of the CI matrix was
  not used.
- **Only the first-parent chain is read**, and second parents where a merge first fails.
  Commits inside a lane are not.
- **Not every generated file is in the map.** `outputs_not_mapped` and `checks_not_mapped` say
  which and why; the long checks named there are not run by this audit.
- **One altered byte is one byte.** The trace alters the first digit of an output, or its middle
  byte when it holds none. In a document that byte can lie in the title or in hand-written
  text outside the block a generator writes, and in a manifest it can lie in a field the check
  does not compare. An output listed as not noticed is a place to look; it is not a finding
  that its check holds nothing of that file.
- **The trace was read on the commit before the records were committed, and one check it
  names is still failing.** It says the planted cases of the closure matrix fail there. That
  commit added a decision entry, and `data/closure/closure_spec.json` does not account for an
  entry after its range; a rebuild alone does not repair it, because two of the planted cases
  then do not hold. The spec was not extended in this lane and `closure-controls-check` fails on
  this tree until the integration, which renumbers the entry, accounts for it. The trace was
  not read again.
- **The bounded debt file is not evidence of state.** It is a machine control around missing
  coverage, not a supplementary history or trace. Its commit-boundary rows establish only when an
  entry, target and outputs first appeared together; its fixed-interval rows count presence and
  distinct audit keys on one closed interval. Neither says whether any output was current, and the
  strict records check still names the missing entries.
- **Nothing is enforced on a branch.** No hook and no hosted job runs the merge check.
