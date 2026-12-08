# Final validation and hosted-observation chain

This is the operator-facing order for closing one integration head honestly. It does not replace
`docs/CI_RECEIPT.md`: that document is the evidence model; this one is the sequence that keeps a
local validation receipt, a hosted observation, and the recursive recording commit apart.

`python scripts/final_validation_chain.py rehearsal` exercises the ordering in memory. It writes
nothing and is not a validation run. `status` reads local receipts, git objects and the working
tree's CI evidence offline; its output says whether the commit holds the receipt that was read.
`run-status` is the only network-facing helper; it uses read-only API requests and writes
nothing, so an unfinished run can be inspected without being turned into evidence.

## The order

1. **Validate the content commit before pushing it.** On a clean tree run
   `make validate-receipt`. The receipt is outside the tree, of the exact commit and tree, and
   is evidence of one local machine and interpreter only. A red receipt is useful negative
   evidence; it is not a push gate pass.
2. **Push, then wait for the hosted run to complete.** Use
   `python scripts/final_validation_chain.py run-status --sha <commit>` or the API directly for
   inspection. A queued or in-progress run is not evidence and is not fetched.
3. **Classify completion conservatively.**
   - `success` is only a candidate observation. It becomes an observation when a later recording
     commit stores the run record, matrix job records and logs and the receipt checks pass.
   - `failure` is not green. Disclose it in words as a typed claim when the commit matters;
     exact evidence is fetched only in a recording commit that also fetches the completed
     green run of the descendant that answers it.
   - `cancelled` is also not green, and it is not a failed test. Disclose the commit, run, job,
     attempt, timestamps, what the log had completed, and the workflow timeout separately. Never
     infer the cancellation's cause from those facts.
4. **Repair a red content head in a new content commit.** Return to step 1. Do not weaken a gate
   to make the chain shorter.
5. **When exact acquisition is not yet lawful, keep ledger and prose apart from evidence.**
   `make ci-ledger-refresh` refreshes only `runs_ledger.json` after every merged run visible in
   the snapshot has concluded; it writes no run record, job record or log. `make
   ci-prose-claim-record SHA=<commit> RUN_ID=<run> CLAIMED_IN='DECISIONS.md D0NN'` appends only
   an API-checked typed claim of a completed `success`/`failure`/`cancelled` run. Neither
   command is evidence, validation, conversion or a green inference.
6. **Fetch every due red run and the green answer together.** Once a descendant's exact hosted
   run has completed green, `python scripts/ci_conversion_execution.py plan --green-sha
   <green> --green-run-id <run>` is the offline recursive-CI execution planner: it classifies
   the committed conversion rows, exact ancestor green evidence, the reconciled wave-13 rows and
   the concluded wave-14 rows, keeps a pending row out of red input, and prints the exact batch
   command without evidence only when no unresolved pending ancestor would be omitted. The executable batch form is
   `python scripts/ci_receipt.py conversion-fetch --red <red-commit>:<red-run> [--red <red-commit>:<red-run> ...] [--green-evidence <ancestor-green-commit>:<green-run> ...] --green-sha <green> --green-run-id <run>`
   with `HEAD` exactly at the green commit and a clean tree. It requires the exact green run id
   and fails closed unless the answering green commit has a faithful local `make validate`
   receipt with exit code 0 (under the git directory, or `$CONTABENCH_VALIDATE_RECEIPTS`). It
   reads every red run record/job/log in ascending run-id order, then every ancestor green evidence
   run record/job/log, then the answering green run
   record/job/log, then the ledger; only after every read does it write the evidence directories,
   same-commit supplementary evidence and `runs_ledger.json`. It refuses an unfinished run, a red
   success, a not-green ancestor green evidence run, an answering green non-success, a non-descendant green commit, the wrong HEAD, a dirty tree, a missing,
   unfaithful or red local validation receipt, a
   repeated or mismatched run id, self-evidence, or a missing latest same-commit run. The latest
   listed run is canonical; an earlier exact run of that commit is stored under
   `runs/<run-id>/` and is never rewritten as it. `conversion-plan` prints this order and
   `conversion-rehearsal` exercises it in memory; neither writes evidence. The one-red
   `pair-fetch` remains as the simple historical form, not as a loop that dirties the tree
   between acquisitions.
7. **Rebuild derived followers in the recording commit.** At minimum `make ci-receipt`, then
   `python scripts/ci_merged_runs.py conversion-rewrite --write`, then the merged-run controls
   and `make paper`; other generated followers are rebuilt in dependency order when their inputs
   moved. The rewrite removes an expired temporary row only for exact same-run evidence or
   replaces it by the permanent cancellation kind when that checked condition holds; it refuses
   and writes nothing when an expired row is still missing. The recording commit is itself
   unobserved even when this fixed point is green.
8. **Validate and push the recording commit as the next head.** No commit can carry the receipt
   of its own future run. The chain therefore never closes inside one commit; it advances one
   link at a time.

## Timeout and cancellation disclosure

The workflow currently declares a 45-minute job timeout. That number is read from
`.github/workflows/validate.yml` by `scripts/final_validation_chain.py` and is pinned by
`tests/test_final_validation_chain.py`; it is not a licence to transcribe it elsewhere without
updating both. The timeout is a configured bound. If a job is cancelled at or near the bound,
the disclosure may say that the cancellation occurred under that configuration and may quote the
runner's own annotation when one exists. It may not say the timeout caused the cancellation
unless the hosted record itself says so. When the record does carry that annotation,
`run-status` classifies the job as a platform-annotated timeout cancellation; that class is
exactly not green evidence and not a failed-test classification.

A completed failure is different from a cancellation. If both matrix jobs complete `failure`,
the timeout did not prevent completion of that run; the validation result is red on its own
evidence. If one interpreter passes and another is cancelled, the run is still not green: a
matrix is green only when every required interpreter job is green.

## What the rehearsal refuses to compress

- Local green does not imply hosted green.
- Hosted API success does not imply a committed observation.
- A typed prose claim is disclosure, not evidence.
- A cancelled job is not a test failure and not a pass.
- Exact red evidence without a green descendant recorded in the same commit is a check
  failure, not a chain shortcut.
- A recording commit's green local validation does not observe its own future hosted run.
- The observed-green state of an ancestor does not validate later content changes.

These limits are intentional. They preserve red history instead of laundering it through a later
repair.
