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
Read on the first-parent chain `4bd99c1` to `5986e38`: 22 commits, 15 of them merges, 36 entries (7 of them marked long in the map and not run), 277 check runs, 291 states taken from a run at another commit. Merge commits on which at least one check fails: 15.

| commit | merge | checks failing | first failing here |
|---|---|---|---|
| `4bd99c1` | no | 1 | - |
| `96b17e3` | yes | 2 | statute-mutants-report |
| `238a94e` | yes | 2 | - |
| `5570109` | yes | 2 | - |
| `60e18a4` | yes | 2 | - |
| `bfb453c` | yes | 2 | - |
| `703a5a1` | yes | 2 | - |
| `4eba1bd` | yes | 2 | - |
| `6db2cf6` | yes | 2 | - |
| `8eca247` | yes | 2 | - |
| `3f53760` | yes | 2 | - |
| `732a780` | yes | 2 | - |
| `aa4ddab` | yes | 6 | review-evidence-gaps, paper-generated, loss-profile-sensitivity, strict-json-consequences |
| `80f54eb` | yes | 8 | gold-hashes, closure-matrix |
| `530e6ec` | yes | 7 | - |
| `b4dbeae` | yes | 8 | closure-controls |
| `2cff9a7` | no | 2 | - |
| `b49374f` | no | 2 | - |
| `73ee23e` | no | 3 | paper-generated, strict-json-consequences |
| `054b546` | no | 2 | strict-json-rehearsal |
| `222641c` | no | 1 | - |
| `5986e38` | no | 1 | - |

| entry | first failing commit | merge | how | repaired at | at head |
|---|---|---|---|---|---|
| `review-evidence-gaps` | `aa4ddab` | yes | the lane has no such file or check | `2cff9a7` | current |
| `gold-hashes` | `80f54eb` | yes | both parents current the merge is not | `2cff9a7` | current |
| `paper-generated` | `aa4ddab` | yes | the merged lane tip already fails | `2cff9a7` | current |
| `statute-mutants-report` | `96b17e3` | yes | the merged lane tip already fails | - | fails |
| `loss-profile-sensitivity` | `aa4ddab` | yes | the lane has no such file or check | `2cff9a7` | current |
| `strict-json-consequences` | `aa4ddab` | yes | the lane has no such file or check | `2cff9a7` | current |
| `strict-json-rehearsal` | `4bd99c1` | no | fails at base | `73ee23e` | current |
| `closure-matrix` | `80f54eb` | yes | both parents current the merge is not | `530e6ec` | current |
| `closure-controls` | `b4dbeae` | yes | both parents current the merge is not | `2cff9a7` | current |

Entries with no failing commit on the chain: 23.

No run opened a tracked file its entry does not name.
<!-- END GENERATED: generated_staleness history -->

The record is `data/manifests/generated_staleness_history.json`: per entry, the state at each
commit, the events, the lines the failing check printed and the files that moved.

## The map against one commit

<!-- BEGIN GENERATED: generated_staleness trace -->
Read on `58d79dd`: 36 entries, 7 marked long and not run, 27 current, 2 failing (`statute-mutants-report`, `closure-controls`). Outputs altered by one byte: 65; noticed by the check: 52.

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

Not noticed, in a record of a run the check cannot repeat:
- `review-kind-plantings: data/manifests/review_kind_plantings.json`
- `regeneration-only-exercise: data/manifests/regeneration_only_exercise.json`
- `strict-json-rehearsal: docs/STRICT_JSON_MIGRATION.md`

No check opened a tracked file its entry does not name.
<!-- END GENERATED: generated_staleness trace -->

The record is `data/manifests/generated_file_trace.json`.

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
- **Nothing is enforced on a branch.** No hook and no hosted job runs the merge check.
