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

## Supplementary endpoint trace and openly retired history

Both primary records above were read with the wave-7 map. Entries added to the map after that
reading are not in either record. D233 separates two questions that the earlier bounded debt
correctly refused to conflate:

1. **Endpoint trace coverage exists.** `data/manifests/generated_file_trace_supplementary_wave14.json`
   reads exactly the nineteen entries at the fixed public wave-13 integration endpoint, using the
   same traced check and one-byte output-control machinery as the primary trace. It is scoped
   supplementary trace coverage at that commit only. It is not a history and says nothing about
   earlier commits.
2. **Commit-chain history coverage is retired, not reconstructed.** The interval from the primary
   record endpoint to the wave-13 endpoint remains explicitly unread for those entries. The
   machine-readable retirement is `data/manifests/generated_staleness_retirement.json`; every row
   says `retired_unread_not_evidence`. The artifact carries the immutable git-only workload counts
   as a cost measure of what was not done, never as evidence that a check passed. D261 makes that
   exact missing interval a permanent evidence-base limitation; this is not coverage closure.

The control is deliberately narrower than a rewrite and stricter than silent absence. The scope is
hand-written in the map and anchored in tests; the original records must still lack exactly those
entries; the supplementary trace must cover exactly those entries at the fixed endpoint, with no
undeclared reads, no tracked writes, no failing non-long entry and a measured alteration control
for every declared output present at the endpoint. An unnoticed alteration is neither erased nor
called a pass: it remains listed as a control gap under the same discipline as the primary trace;
a future missing entry cannot join the retirement silently; and `integration-step` continues to run
the generated-file merge audit by default. This does not install a push hook or prove that every
future integrator follows the procedure. It also does not make the unread interval pass, fail or
become irrelevant: that missing history is preserved as a limitation while the strict records
reader accepts the explicitly bounded retirement.

<!-- BEGIN GENERATED: generated_staleness supplementary_trace -->
Supplementary scoped trace at the fixed endpoint `363b93d`. It is produced by the same traced-check and one-byte-output-control machinery as the primary trace, covers exactly the retirement scope, and is not history.
Read on `363b93d`: 19 entries, 1 marked long and not run, 18 current, 0 failing. Outputs altered by one byte: 38; noticed by the check: 29.

Not noticed:
- `signing-reader-parity: docs/SIGNING_READER_PARITY.md`
- `integration-chain: docs/INTEGRATION_ORDER.md`
- `statute-mutant-rerun-readiness: docs/STATUTE_MUTANT_RERUN_READINESS.md`
- `strict-json-unwalked-pair-design: docs/STRICT_JSON_UNWALKED_PAIR_PROTOCOL.md`
- `strict-json-unwalked-pair-readiness: docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md`
- `operator-decisions: docs/OPERATOR_DECISION_REGISTER.md`
- `operator-decision-agenda: docs/OPERATOR_DECISION_AGENDA.md`
- `merge-validation-backfill: docs/MERGE_VALIDATION_BACKFILL.md`
- `merge-validation-structural-barrier: docs/MERGE_VALIDATION_STRUCTURAL_BARRIER.md`

No check opened a tracked file its entry does not name.
<!-- END GENERATED: generated_staleness supplementary_trace -->

<!-- BEGIN GENERATED: generated_staleness retirement -->
The openly retired missing-history scope holds 19 entries on the immutable first-parent interval `ffc6624` to `363b93d`. That interval was not executed as a history and remains labelled unread; this is a scoped retirement, not coverage reconstructed after the fact.

The supplementary endpoint trace is real trace coverage only at its commit: 19 entries, 56 check/control runs, 18 current, 0 failing, 38 outputs altered and 29 noticed. It says nothing about earlier commits.

| entry | endpoint trace state | output controls | retired history |
|---|---|---:|---|
| `number-channel-loss-sensitivity` | not_run_long | 0 | unread, retired openly |
| `signing-reader-parity` | current | 2 | unread, retired openly |
| `integration-gate-controls` | current | 1 | unread, retired openly |
| `integration-chain` | current | 2 | unread, retired openly |
| `integration-merge-validation` | current | 1 | unread, retired openly |
| `m15-offset-cap` | current | 2 | unread, retired openly |
| `statute-report-adoption` | current | 2 | unread, retired openly |
| `statute-mutant-rerun-readiness` | current | 2 | unread, retired openly |
| `review-production-path` | current | 2 | unread, retired openly |
| `review-operator-packet` | current | 2 | unread, retired openly |
| `strict-json-unwalked-pair-design` | current | 2 | unread, retired openly |
| `strict-json-unwalked-pair-readiness` | current | 2 | unread, retired openly |
| `legal-source-acquisition` | current | 5 | unread, retired openly |
| `operator-decisions` | current | 2 | unread, retired openly |
| `operator-decision-agenda` | current | 2 | unread, retired openly |
| `merge-validation-backfill` | current | 2 | unread, retired openly |
| `merge-validation-structural-barrier` | current | 2 | unread, retired openly |
| `operator-execution-runbook` | current | 2 | unread, retired openly |
| `reviewer-answer-intake` | current | 3 | unread, retired openly |

The git-only workload bound of the retired interval is 93 commits, 1767 entry/commit rows and 878 distinct keys under the audit's inheritance discipline. These counts measure the work not done; they are not states and are not evidence that any check passed.

The unnoticed documentation-output controls are bounded byte for byte, not erased: 9 measured documentation probes were not noticed, 0 altered a byte inside a generated block and 9 altered bytes outside every generated block. Every outside-block probe remains a historical whole-file prose-surveillance miss at that endpoint; standing alone, it was not evidence either way about whether the generated block itself was held. D261 does not reverse those probes: it scopes current-tree prose byte surveillance separately.

| entry | output | byte | line | measured position |
|---|---|---:|---:|---|
| `signing-reader-parity` | `docs/SIGNING_READER_PARITY.md` | 71 | 1 | before first generated block |
| `integration-chain` | `docs/INTEGRATION_ORDER.md` | 121 | 3 | before first generated block |
| `statute-mutant-rerun-readiness` | `docs/STATUTE_MUTANT_RERUN_READINESS.md` | 699 | 8 | before first generated block |
| `strict-json-unwalked-pair-design` | `docs/STRICT_JSON_UNWALKED_PAIR_PROTOCOL.md` | 80 | 3 | before first generated block |
| `strict-json-unwalked-pair-readiness` | `docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md` | 131 | 3 | before first generated block |
| `operator-decisions` | `docs/OPERATOR_DECISION_REGISTER.md` | 85 | 3 | before first generated block |
| `operator-decision-agenda` | `docs/OPERATOR_DECISION_AGENDA.md` | 102 | 3 | before first generated block |
| `merge-validation-backfill` | `docs/MERGE_VALIDATION_BACKFILL.md` | 138 | 4 | before first generated block |
| `merge-validation-structural-barrier` | `docs/MERGE_VALIDATION_STRUCTURAL_BARRIER.md` | 409 | 10 | before first generated block |

The scoped generated-content follow-up measurement is `data/manifests/generated_staleness_targeted_block_controls.json`: at the same immutable endpoint it altered one byte inside generated content for each of those documentation outputs and the owning check noticed 9 of 9 controls. This closes only the prior ambiguity about generated-content byte sensitivity for those scoped probes. It does not close whole-file prose surveillance by itself: hand-written prose outside the generated blocks remains undigested by the owning checks. The separate D261 coverage-boundary artifact is the scoped current-tree byte-surveillance control; this measurement is not a regenerated supplementary trace, not history, and not a current-head validation measurement.

Long entries remain explicitly unmeasured at the endpoint:
- `number-channel-loss-sensitivity` is `not_run_long`, with 0 endpoint output controls. The fixed/retired workload counts of 3 and 5 key executions are work not done, not executions or outcomes.

The retired interval itself remains `bounded_unread_by_open_retirement_not_closed_as_coverage`: 93 commits and 878 distinct keys bound the omitted workload, while no commit-chain state is inferred. D261 makes that exact missing interval a machine-explicit permanent limitation of the evidence base: it is not coverage closure, erasure, reconstruction, or a state of any commit.
<!-- END GENERATED: generated_staleness retirement -->

## Scoped coverage boundary and permanent limitation

<!-- BEGIN GENERATED: generated_staleness coverage_boundary -->
D261 adds a scoped coverage boundary, not new measurement evidence. Hand-written prose surveillance is closed only as current-tree byte identity for 9 documentation outputs whose fixed-endpoint probes lay outside generated blocks. The control hashes prose segments by their neighbouring generated-block names; it does not review the prose semantically, rewrite the owning checks, reverse the unnoticed endpoint probes, or reach back to the fixed endpoint.

The retired first-parent interval is now a machine-explicit permanent limitation: 19 entries, 93 commits, 1767 entry/commit rows and 878 distinct keys remain workload not done. The interval was not executed as a history, no state is inferred, and this is not coverage closure.

Still not closed: `number-channel-loss-sensitivity` remains unmeasured at the endpoint; the merge audit is not self-enforcing on a branch; and the integration recording unit remains an operator question.
<!-- END GENERATED: generated_staleness coverage_boundary -->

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
  that its check holds nothing of that file. For the nine documentation outputs measured that
  way, D261 adds only a current-tree byte-identity tripwire over prose outside complete generated
  blocks; it is not semantic review and does not reverse the endpoint measurements.
- **The trace was read on the commit before the records were committed, and one check it
  names is still failing.** It says the planted cases of the closure matrix fail there. That
  commit added a decision entry, and `data/closure/closure_spec.json` does not account for an
  entry after its range; a rebuild alone does not repair it, because two of the planted cases
  then do not hold. The spec was not extended in this lane and `closure-controls-check` fails on
  this tree until the integration, which renumbers the entry, accounts for it. The trace was
  not read again.
- **The retirement and coverage-boundary artifacts are not evidence of state.** They are machine
  controls around missing coverage and current-tree prose bytes, not a supplementary history or a
  semantic review. Their interval rows count presence and distinct audit keys on one closed
  interval. Neither says whether any output was current inside the retired interval.
- **Nothing is enforced on a branch.** No hook and no hosted job runs the merge check.
