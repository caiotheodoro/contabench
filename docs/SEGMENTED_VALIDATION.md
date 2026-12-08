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

When that `test` recipe is the unsegmented exact-coverage form, the runner recognizes only the
exact audited shell shape; another wrapper is refused rather than reinterpreted. For that one
shape it overrides the pytest executable as before and passes `PYTEST_EXACT_AUDIT=0` so the outer
whole-suite audit does not run against a segment. This is not a weakened accounting mode: the
passive reporter records every node of each segment, and the runner refuses completion unless
the allocated node multiset, per-segment reports, exits and repeated collection agree. The outer
audit remains active in the unsegmented `make test`/`make validate` path.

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

## Completing a run on an interruption-prone shared machine

This is the operator procedure for the failure mode the wave-14 verifier recorded: a validator
interrupted by SIGTERM with lint passed and pytest incomplete, where the partial stream is
evidence of neither outcome. It decides nothing; in particular it does not decide the open
operator questions of ISSUES.md (hosted timeout, segmentation in CI, reattempt and displacement
rules), and it does not change what the push gate or the exit condition accept.

1. Start once: `make segmented-validate COMMIT=<commit>` (scratch mode is the default target
   form). The runner prints the run directory only at the end of an invocation; if the
   invocation dies before printing, the run directory is the newest
   `<stamp>-<id>` under `contabench/segmented_validate_runs/<commit>/` of the repository common
   directory, or the `--run-dir` the caller passed to the script directly.
2. After any interruption, inspect before acting: `make segmented-validate-status
   RUN_DIR=<dir>`. Two honest shapes exist. A receipt already marked `incomplete` with an
   interruption reason means the runner caught the signal itself and recorded the interrupted
   attempt; resume directly. A receipt still marked `running` beside a lock that evidences no
   live runner means the runner died unobserved (SIGKILL, machine stop); run
   `make segmented-validate-harvest RUN_DIR=<dir>` first, which starts no validation process and
   marks the dead attempt interrupted with the signal explicitly unknown.
3. Continue with `make segmented-validate-resume RUN_DIR=<dir>`, repeating after each further
   interruption. Every resume re-collects the suite and refuses to blend a changed collection or
   changed tool versions into the run. Passing segments are never rerun; failed segments are
   terminal inside the run and are never retried there; only interrupted or pending work is
   attempted again. An interruption therefore costs at most the one segment in flight plus one
   collection.
4. Stop only at a terminal state. `passed` with `proof_of_no_failure: true` is the strongest
   state this machinery produces, and it is still only the supplementary evidence defined above:
   never a `make validate` receipt, never push-gate evidence. `failed` is validation-failure
   evidence of the same weight a failed validate step would carry. Anything else is incomplete
   and is evidence of neither outcome.
5. Never delete a run directory to hide a failed or interrupted run, never edit `run.json` or a
   segment state by hand, and never read a partial log stream as a pass. `make
   segmented-validate-audit RUN_DIR=<dir>` cross-checks the durable files before any use of the
   run as evidence.

The wave-15 worker exercise of this procedure on the integrated tree is recorded in DECISIONS.md
D241: a real run on this tree was driven through start, SIGTERM mid-segment, hard kill, harvest
and resume, and every state transition was the honest one. That exercise is a machinery control,
not a validation of the tree.

## Controls

`tests/test_segmented_validate.py` plants passing, failing, interrupted, resumed, moved-HEAD,
forged-receipt and unsupported-recipe cases in tiny repositories. One control also places a
segmented receipt where `scripts/integration_gate.py` would read a validate receipt and requires
the existing gate reader to refuse it. Those controls do not run this repository's full suite.
