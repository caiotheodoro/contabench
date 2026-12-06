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
5. **Fetch red and green together when exact red evidence is due.** Once a descendant's hosted
   run has completed green, one recording commit may fetch the earlier red or cancelled run and
   that green run before the receipt is rebuilt; after the commit, the descendant is the green
   observation. A recording that exact-fetches red evidence without its green answer must fail
   `make ci-receipt-check`. The executable pair form is
   `python scripts/ci_receipt.py pair-fetch --red-sha <red> --red-run-id <run> --green-sha <green> [--green-run-id <run>]`
   with `HEAD` exactly at the green commit and a clean tree. It reads the red run record, job
   records and logs, then the green run record, job records and logs, then the ledger; only after
   every read does it write the two evidence directories and `runs_ledger.json`. It refuses an
   unfinished run, a red success, a green non-success, a non-descendant green commit, the wrong
   HEAD, a dirty tree, a mismatched run id, or a later run of either commit. `pair-plan` prints
   this order and `pair-rehearsal` exercises it in memory; neither writes evidence.
6. **Rebuild derived followers in the recording commit.** At minimum `make ci-receipt` and
   `make paper`; other generated followers are rebuilt in dependency order when their inputs
   moved. The recording commit is itself unobserved even when this fixed point is green.
7. **Validate and push the recording commit as the next head.** No commit can carry the receipt
   of its own future run. The chain therefore never closes inside one commit; it advances one
   link at a time.

## Timeout and cancellation disclosure

The workflow currently declares a 45-minute job timeout. That number is read from
`.github/workflows/validate.yml` by `scripts/final_validation_chain.py` and is pinned by
`tests/test_final_validation_chain.py`; it is not a licence to transcribe it elsewhere without
updating both. The timeout is a configured bound. If a job is cancelled at or near the bound,
the disclosure may say that the cancellation occurred under that configuration and may quote the
runner's own annotation when one exists. It may not say the timeout caused the cancellation
unless the hosted record itself says so.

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
