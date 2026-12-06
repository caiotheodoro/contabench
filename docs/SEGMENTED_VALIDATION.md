# Segmented validation receipts

This document is the protocol of `scripts/segmented_validate.py`, added for wave-8 verifier
finding W8-N10: the independent verifier's local pytest process reached partial progress with no
failure but did not finish, so that incomplete log could not be counted as passed validation.

## What the runner is

`make segmented-validate` starts a run of the validation recipe on `HEAD` in a scratch clone.
The runner reads the `validate` target instead of copying its step list. It refuses a recipe it
cannot understand. Every non-test step is run in the recipe's order. The single test step is run
through the same `test` recipe, but pytest is given contiguous segments of one collected node-id
list rather than the whole collection in one process.

`make segmented-validate-resume RUN_DIR=<directory>` continues the same run. Passing segments
are not replayed. A failed segment is terminal inside that run and is never retried there. A
segment or non-test step found marked `running` by a later resume is first recorded as an
interrupted attempt; only then is it run again.

`make segmented-validate-status RUN_DIR=<directory>` prints the state without rerunning
anything. A partial run exits non-zero and says that it is partial. If the receipt still says
`running` but the lock does not evidence a live runner, status says so instead of laundering the
state into either a failure or a pass.
`make segmented-validate-harvest RUN_DIR=<directory>` is the no-rerun harvesting step for that
case: it marks dead running step/segment attempts as interrupted with the signal explicitly
unknown, preserves them in the attempt history, and leaves the run incomplete. Harvesting starts
no validation process. A later resume then retries only the unfinished work under the usual
rules. `STEP_TIMEOUT=seconds` on the start or resume target is an explicit per-step/segment
runner bound; reaching it is recorded as timeout/incomplete evidence, never as a failed test.
`make segmented-validate-audit RUN_DIR=<directory>` checks the receipt, collection, segment
states, report rows and step logs against one another without rerunning anything; it catches
corruption and simple forgery, not a determined editor of every file.

## What the receipt proves — and what it does not

`proof_of_no_failure` may be true only when all of these hold:

- collection succeeded and the same collection digest was seen on every invocation of the run;
- every collected node id was allocated exactly once;
- every segment's pytest process exited zero;
- the passive reporter saw exactly the segment's allocated node ids, with no failed node, no
  collection failure and no malformed report row;
- every other validation step passed;
- the tree was clean before and after and `HEAD` did not move.

Even then, this is **not** a `make validate` receipt and is not accepted by the push gate.
Segmentation changes pytest process boundaries. Interactions across a boundary are not measured,
pytest is entered through a generated wrapper using `pytest.main` with a passive outcome
reporter, and collection is a preflight repeated on each resume rather than a bit-for-bit
rehearsal of validate ordering. The pytest cache provider is disabled in these processes. The receipt is supplementary local evidence on one machine and one interpreter. The
unsegmented exit condition is unchanged.

The receipt file is provenance, not cryptographic authenticity: a person can edit a file by
hand. Its value is that honest partial state is already durable when interruption happens, not
that the file cannot be forged.

## Durability rules

`run.json` is both receipt and resume state. It is atomically replaced after every recorded
event. Segment state is written before the segment starts. A machine stop therefore leaves one
of three honest states on disk: a completed segment, a completed run state, or a segment still
marked `running`. The next resume does not interpret a `running` row as a pass or a failure; it
marks the attempt interrupted and retries only that unfinished work.

A lock file refuses concurrent runners for the same run directory. A stale lock is recognized by
the recorded process id and process start time. A run refuses to blend different tool versions;
start a new run if the tool environment changed. An in-place resume refuses a moved `HEAD`; use
scratch mode so the recorded commit can be checked out exactly.

## Files in a run directory

- `run.json` — receipt, progress, coverage digests, step states, gate semantics and limits;
- `collection.json` and `collection.log` — node ids and collection evidence;
- `segments/NNNNNN.nodes.json` — the node ids of one segment;
- `segments/NNNNNN.wrapper.py` — the generated pytest wrapper (rewritten only if the interrupted segment is retried);
- `segments/NNNNNN.attempt<N>.log` — pytest output of one attempt;
- `segments/NNNNNN.attempt<N>.jsonl` — passive per-test report rows;
- `segments/NNNNNN.state.json` — attempts, exit codes, coverage analysis and terminal state;
- `steps/<step>.attempt<N>.log` — output of one attempt of each non-test validation step;
- `runner.lock` — present only while a runner is active or was unable to remove it. A stale or
  absent lock beside a receipt still marked `running` is not evidence of failure; it is the
  condition `harvest` records as an unobserved interruption.

The default location is outside the tracked tree under the repository common directory, in
`contabench/segmented_validate_runs/<commit>/`. `CONTABENCH_SEGMENTED_VALIDATE_RUNS` changes the
base directory for controlled tests. No run file is evidence until its own fields say what it is;
in particular, `state: incomplete` is a truthful partial record and never a pass.

## Controls

`tests/test_segmented_validate.py` plants passing, failing, interrupted, resumed, moved-HEAD,
forged-receipt and unsupported-recipe cases in tiny repositories. One control also places a
segmented receipt where `scripts/integration_gate.py` would read a validate receipt and requires
the existing gate reader to refuse it. Those controls do not run this repository's full suite.
