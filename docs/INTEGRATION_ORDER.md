# The order of an integration, and the commits that are in history failing

`scripts/integration_gate.py` (DECISIONS.md D160). It answers the wave-7 verifier's finding W7-2:
the merges of the wave-7 integration from D146 to D154 fail `make test` before a single test runs,
those from D147 to D154 fail the test of the generated-file map, and `07abffb` was pushed without
a run of `make validate` and failed in hosted CI (D155, D158). No commit is rewritten. Pushed
history stays as it is, and the record below says which of its commits cannot be tested.

## What an integrator runs, in order

0. **Before the first commit or merge in a clone:** `make author-email-identity` reads the
   author and committer e-mail git would write and exits 2 when either is not the one of
   `AGENTS.md` rule 10; `make author-email-hooks-install` makes `git commit` and `git merge`
   refuse it. `make author-email-history` (also a test) reads the history afterwards
   (`docs/AUTHOR_EMAIL_CONTROL.md`).
1. **Before a lane is merged:** `make integration-lanes REFS="lane-a lane-b ..."` reads each lane
   tip in a scratch clone: does its `make test` collect, and does `make lint` pass. A lane tip
   that does not collect is repaired on the lane or in the merge, not after it.
2. **After each merge, before the next:** `make integration-step PROBE="tests/test_x.py ..."`
   reads the commit just made (not the working tree): collection, lint, the named test files,
   and the generated-file audit of D147 (`scripts/generated_staleness.py audit --since` the first
   parent). Exit 2 names what fails. Nothing is pushed yet, so the commit can still be amended;
   a commit that is left failing is a commit the chain record will name. Then run
   `make validate-receipt SCRATCH=1` at the merge head. The receipt is the exact-head evidence
   the merge-chain rule reads; a non-zero receipt is a recorded failure, never a pass.
3. **Before a gated ref is pushed:** `make validate-receipt` on a clean checkout of the head runs
   `make validate` and writes a receipt outside the tree (under the git directory, or
   `$CONTABENCH_VALIDATE_RECEIPTS`). Before the command starts it also writes durable progress
   under `progress/` beside the receipts: attempt, process identity, output-log counters, last
   observed output line and whether the attempt finished, was interrupted or reached an explicit
   runner bound (`VALIDATE_TIMEOUT=seconds`). Each attempt writes its own create-only
   `<sha>.attempt-N.log`; a pre-repair `<sha>.log` is never truncated or folded into a new
   attempt and remains historical evidence. A timeout or interruption is incomplete evidence,
   never a validation failure. `make validate-receipt-harvest` reads that state without rerunning
   anything and marks a dead attempt still marked running as an unobserved interruption; it does
   not infer the signal, cancellation source or machine stop. The exact unsegmented command cannot
   resume inside its one pytest process, so a later exact attempt starts again while the interrupted
   attempt remains recorded. Revision-2 receipts also carry controlled-environment capture and are
   accompanied by a portable package and compressed complete log; scratch-source checkout is exact
   source provenance but remains non-sterile recorder-tool evidence (D278,
   `docs/VALIDATION_RECEIPT_PORTABILITY.md`). The resumable mechanism is the segmented runner of D183, supplementary
   only. With the hook installed (`make push-gate-install`), a push
   that updates a ref named in `data/integration/push_gate.json` is refused unless a receipt of
   that commit, of its tree, with exit code 0, from a clean tree left clean, is there. A receipt
   of the parent does not let the child through: a commit made after the run (a recording
   commit, a rebuilt follower) needs its own run. For an integration branch the hook also reads
   the first-parent merge chain after the base named in `data/integration/push_gate.json` and
   refuses a merge with no faithful validation receipt at all, whether the receipt is local to the pushing clone or committed in the descendant being pushed. This second rule is only against
   unvalidated merges: it does not call a recorded failing merge green. Lane branches are not gated.
4. **After the push:** `make integration-chain BASE=<base> NAME=<name>` reads the first-parent
   chain and writes `data/integration/chains/<name>.json` and the block below. A commit that does
   not collect, or fails a named test file, is a row of the record, not a sentence in a merge
   message. `make integration-chain-check` holds the record to the history it names.
   `make integration-adopt-receipts` copies the local receipts of ancestors into the tree; a
   commit never holds a receipt of itself. Schema-valid portable companions and digest-valid
   compressed complete logs are copied beside their exact raw receipts, never as a substitute for them. Then
   `make integration-merge-validation BASE=<base> HEAD=<head> NAME=<name>` derives
   the merge-head validation record from the committed receipts and chain records;
   it reruns nothing.

## Bisecting across the commits that cannot be tested

`python3 scripts/integration_gate.py skip-list` prints the commits the records name; pass them to
`git bisect skip`. Or let the wrapper answer for them: copy the script and the records out of the
tree first, because the commits being bisected do not hold them, then

    git bisect run python3 /tmp/gate.py bisect-run --chains /tmp/chains -- <check>

answers 125 (cannot be tested) at a recorded commit and the check's own verdict elsewhere. Where a
defect sits inside a run of commits that cannot be tested, git names the run, not the commit; the
record says how long each run is.

## What this does not do

- The hook is local. It is not cloned, CI does not run it, and `git push --no-verify` goes past
  it and leaves no record (a planted case below shows it). It is an order the integrator keeps,
  with a refusal when it is forgotten, not a proof that it was kept.
- A receipt is a file a person can write by hand. The tree checks that a receipt it holds names
  its commit's tree; it cannot check that the run took place. The portable package is digest
  provenance, not cryptographic authenticity, and the controlled environment is not sterile.
  Progress state has the same limit,
  and additionally records only what the local runner observed; it is never a receipt, a pass or
  a failure.
- Collection says the suite can start at a commit, not that it passes. A chain record runs
  `make validate` on no commit; the named files are the ones the integrator chose. A
  merge-validation record is the joining layer: it says which merge heads have an exact green
  receipt, which have a recorded failing receipt, which are collection failures under a chain
  record, and which have no usable receipt. It does not turn focused tests or a run of a nearby
  follower commit into validation of the merge head.
- Hosted runs beside the chain (`make integration-chain-report`) are read from the ledger and the
  typed claims at the time of reading and are stored nowhere: a stored copy would go stale at the
  next fetch (D138).
- Whether the hook, or a CI job that reads the records, becomes a gate of the project is the
  operator's; D160 adds nothing to `make validate`.

## The chains read

<!-- BEGIN GENERATED: integration_gate chains -->
Chain `wave7-integrated`: `5986e38` to `756faac`, 22 commits with the base, 15 of them merges. Read with Python 3.12.16, pytest 9.2.0.

- do not collect: 9 commits, 9 of them merges
- fail `tests/test_generated_staleness.py`: 9 commits
- fail `tests/test_decision_scope.py`: 9 commits
- fail lint: 0 commits
- cannot be tested in a bisection (do not collect, or fail a named file): 10 commits
  - `40d0440` to `094dc87` (commits: 9); testable again at `e59cee4`
  - `07abffb` to `07abffb` (commits: 1); testable again at `ffc6624`
- the head is testable: yes

| commit | merge | collection | lint | named files | subject |
|---|---|---|---|---|---|
| `5986e38` | no | collects (2672) | passes | `test_generated_staleness.py` absent; `test_decision_scope.py` absent | D138: hosted run 47145293775 of 222641c recorded green on both interpreters and the red... |
| `4e85da4` | yes | collects (2672) | passes | `test_generated_staleness.py` absent; `test_decision_scope.py` absent | Merge contabench-wave7/statute-mutant-5986e38-report-adoption (D139): the wave-6 verifi... |
| `d8272ca` | yes | collects (2679) | passes | `test_generated_staleness.py` absent; `test_decision_scope.py` absent | Merge contabench-wave7/named-defect-gate-list-specificity-repair (renumbered D140) |
| `7143228` | yes | collects (2697) | passes | `test_generated_staleness.py` absent; `test_decision_scope.py` absent | Merge contabench-wave7/named-defect-5986e38-harvest-adoption (renumbered D141, D142); t... |
| `940c049` | yes | collects (2720) | passes | `test_generated_staleness.py` absent; `test_decision_scope.py` absent | Merge contabench-wave7/wave6-red-lane-run-observations (renumbered D143); followers reb... |
| `6d17ce6` | yes | collects (2743) | passes | `test_generated_staleness.py` absent; `test_decision_scope.py` absent | Merge contabench-wave7/ci-head-recursive-recording-design (renumbered D144); the receip... |
| `e87d2a9` | yes | collects (2939) | passes | `test_generated_staleness.py` absent; `test_decision_scope.py` absent | Merge contabench-wave7/signing-reader-nbsp-crlf-harmonization (renumbered D145); follow... |
| `40d0440` | yes | collection_fails: `tests/test_decision_scope.py` | passes | `test_generated_staleness.py` absent; `test_decision_scope.py` fails (1) | Merge contabench-wave7/decision-entry-reading-hazard-index (renumbered D146); D145 move... |
| `48d1c09` | yes | collection_fails: `tests/test_decision_scope.py` | passes | `test_generated_staleness.py` fails (2); `test_decision_scope.py` fails (1) | Merge contabench-wave7/integration-stale-generated-file-harness (renumbered D147); the ... |
| `b6f160d` | yes | collection_fails: `tests/test_decision_scope.py` | passes | `test_generated_staleness.py` fails (2); `test_decision_scope.py` fails (1) | Merge contabench-wave7/professional-review-blind-minimum-packet (renumbered D148); foll... |
| `af42251` | yes | collection_fails: `tests/test_decision_scope.py` | passes | `test_generated_staleness.py` fails (2); `test_decision_scope.py` fails (1) | Merge contabench-wave7/loss-coefficient-decision-deepening (renumbered D149); the closu... |
| `d69fbd9` | yes | collection_fails: `tests/test_decision_scope.py` | passes | `test_generated_staleness.py` fails (2); `test_decision_scope.py` fails (1) | Merge contabench-wave7/strict-parsing-operator-decision-packet (renumbered D150); evide... |
| `60a70df` | yes | collection_fails: `tests/test_decision_scope.py` | passes | `test_generated_staleness.py` fails (2); `test_decision_scope.py` fails (1) | Merge contabench-wave7/legal-l234-review-evidence-deepening (renumbered D151); evidence... |
| `73ff51b` | yes | collection_fails: `tests/test_decision_scope.py` | passes | `test_generated_staleness.py` fails (2); `test_decision_scope.py` fails (1) | Merge contabench-wave7/gb-measurement-staleness-renewal-design (renumbered D152); desig... |
| `f11534e` | yes | collection_fails: `tests/test_decision_scope.py` | passes | `test_generated_staleness.py` fails (2); `test_decision_scope.py` fails (1) | Merge contabench-wave7/evidence-standin-single-run-hardening (renumbered D153); the clo... |
| `094dc87` | yes | collection_fails: `tests/test_decision_scope.py` | passes | `test_generated_staleness.py` fails (2); `test_decision_scope.py` fails (1) | Merge contabench-wave7/adversarial-wave6-verifier-integration-audit (renumbered D154); ... |
| `e59cee4` | no | collects (3102) | passes | `test_generated_staleness.py` passes; `test_decision_scope.py` passes | D155: wave-7 integration entry; the closure spec ingests it; the generated-file map nam... |
| `4fa165c` | no | collects (3102) | passes | `test_generated_staleness.py` passes; `test_decision_scope.py` passes | D156: the wave-6 verifier's named-defect run on 5986e38 ended with exit code 3 and is a... |
| `8a4259b` | no | collects (3102) | passes | `test_generated_staleness.py` passes; `test_decision_scope.py` passes | Loss-profile deepening manifest and document rebuilt: they list the files under data/ma... |
| `07abffb` | no | collects (3102) | passes | `test_generated_staleness.py` fails (2); `test_decision_scope.py` passes | D157: the hosted run of 8a4259b failed on two tests of the entry-scope index whose fixt... |
| `ffc6624` | no | collects (3102) | passes | `test_generated_staleness.py` passes; `test_decision_scope.py` passes | D158: the hosted run of 07abffb failed on two tests of the generated-file map, which st... |
| `756faac` | no | collects (3102) | passes | `test_generated_staleness.py` passes; `test_decision_scope.py` passes | D159: the hosted run of ffc6624 concluded success on both interpreters and is a typed c... |

What the collection errors say, and at how many commits:

- `E   ModuleNotFoundError: No module named 'tests'`: 9 (40d0440 to 094dc87)

Tests of the named files that fail, and at how many commits:

- `tests/test_decision_scope.py`: 9 (40d0440 to 094dc87)
- `tests/test_generated_staleness.py::test_a_generator_added_without_a_map_entry_is_refused`: 9 (48d1c09 to 07abffb)
- `tests/test_generated_staleness.py::test_the_map_covers_every_check_target_and_every_file_under_a_generated_directory`: 9 (48d1c09 to 07abffb)
<!-- END GENERATED: integration_gate chains -->

## Merge heads validated, failed, or not validated

<!-- BEGIN GENERATED: integration_gate merge-validations -->
Merge-validation record `wave8-integrated`: `756faac` to `98fff1a`. Strongly bisectable under this record: no.

| merge | state | collection | receipt rc | subject |
|---|---|---|---|---|
| `96ba797` | not_validated | not_recorded | none | Merge contabench-wave8/merge-bisectability-validation-order-hardening (keeps D160); fol... |
| `7ffb31e` | not_validated | not_recorded | none | Merge contabench-wave8/red-lane-run-ledger-refetch-observations (renumbered D161); foll... |
| `5c0252d` | not_validated | not_recorded | none | Merge contabench-wave8/adversarial-wave7-verifier-integration-audit (renumbered D162); ... |
| `2d364b2` | not_validated | not_recorded | none | Merge contabench-wave8/ci-head-recursive-recording-next-step (renumbered D163); its rea... |
| `8099311` | not_validated | not_recorded | none | Merge contabench-wave8/full-named-defect-run-756faac (renumbered D164); the run of 756f... |
| `3ecb10a` | not_validated | not_recorded | none | Merge contabench-wave8/statute-mutant-m15-kill-or-legal-decision-package (renumbered D1... |
| `c022f32` | not_validated | not_recorded | none | Merge contabench-wave8/statute-report-freshness-policy-automation (renumbered D166); fo... |
| `c1c44f0` | not_validated | not_recorded | none | Merge contabench-wave8/signing-reader-residual-harmonization-design (renumbered D167); ... |
| `1aed1aa` | not_validated | not_recorded | none | Merge contabench-wave8/professional-review-production-evidence-path (renumbered D168); ... |
| `c0dcfa2` | not_validated | not_recorded | none | Merge contabench-wave8/strict-json-unwalked-pair-rehearsal-design (renumbered D169); a ... |
| `47457cd` | not_validated | not_recorded | none | Merge contabench-wave8/legal-l234-archive-and-professional-packet (renumbered D170); no... |
| `227ffcc` | not_validated | not_recorded | none | Merge contabench-wave8/operator-decision-consolidation-packet (renumbered D171); follow... |

Merge-validation record `wave9-integrated`: `98fff1a` to `5d14dc3`. Strongly bisectable under this record: no.

| merge | state | collection | receipt rc | subject |
|---|---|---|---|---|
| `702467a` | not_validated | not_recorded | none | Merge wave-9 lane: typed CI claims conversion (D175) |
| `8105137` | not_validated | not_recorded | none | Merge wave-9 lane: stale M15 prose repair (D176) |
| `383a442` | not_validated | not_recorded | none | Merge wave-9 lane: mutant adoption ancestry precision (D177) |
| `06b89bd` | not_validated | not_recorded | none | Merge wave-9 lane: merge-chain validation policy (D178) |
| `dd8686d` | not_validated | not_recorded | none | Merge wave-9 lane: professional-review operator path (D179) |
| `7be874f` | not_validated | not_recorded | none | Merge wave-9 lane: strict-pair execution readiness (D180) |
| `c6ac567` | not_validated | not_recorded | none | Merge wave-9 lane: signing-reader hazard repair package (D181) |
| `c2374a6` | not_validated | not_recorded | none | Merge wave-9 lane: legal-source acquisition execution packet (D182) |
| `7903925` | not_validated | not_recorded | none | Merge wave-9 lane: segmented validation receipt (D183) |
| `4b385f6` | not_validated | not_recorded | none | Merge wave-9 lane: operator decision execution agenda (D184) |
| `527a899` | not_validated | not_recorded | none | Merge wave-9 lane: adversarial wave-8 verifier audit (D185) |
<!-- END GENERATED: integration_gate merge-validations -->

## Receipts of the exit condition in the tree

<!-- BEGIN GENERATED: integration_gate receipts -->
| commit | exit code | clean before | clean after | mode | ended |
|---|---|---|---|---|---|
| `1257559` | 0 | yes | yes | in_place | 2026-12-09T01:23:37Z |
| `1c5b8b6` | 2 | yes | yes | in_place | 2026-12-08T19:10:55Z |
| `2320a6d` | 0 | yes | yes | in_place | 2026-12-06T16:47:00Z |
| `293159f` | 2 | yes | yes | scratch_clone | 2026-12-07T04:36:48Z |
| `3e9f46d` | 2 | yes | yes | in_place | 2026-12-10T03:56:16Z |
| `4d838d4` | 0 | yes | yes | scratch_clone | 2026-12-10T01:02:24Z |
| `5d918c3` | 2 | yes | yes | scratch_clone | 2026-12-05T19:23:41Z |
| `6bffc91` | 2 | yes | yes | in_place | 2026-12-08T20:19:19Z |
| `98fff1a` | 0 | yes | yes | scratch_clone | 2026-12-05T20:14:52Z |
| `b9b1137` | 2 | yes | yes | in_place | 2026-12-08T18:22:17Z |
<!-- END GENERATED: integration_gate receipts -->
