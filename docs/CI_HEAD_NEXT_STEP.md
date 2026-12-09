# The head of the CI chain: the next step, and what it may not claim

`DECISIONS.md` D163, `ISSUES.md` 16. This file states the operator's choices at the head of the recording chain and what may be committed meanwhile. Nothing in this file is decided: `scripts/ci_receipt.py` and its defaults are as D103, D122 and D144 left them. It carries no count; counts are in `docs/CI_OBSERVATIONS.md` and in what `scripts/ci_run_displacement.py report` prints.

## Where the head stands

`make ci-head-status` on the commit of D159 gives `content_since_green` against the observation of `5986e38`. The runs of the wave-7 heads are rows of `data/manifests/ci_evidence/prose_claims.json` and not observations, because a fetch rewrites the ledger and the ledger then lists a later, cancelled run of `5986e38` (D144, "A run started on another branch"). An uncommitted recording of the run of `f6411a2` is kept as a stash in the wave-7 lane checkout `ci-head-recursive-recording-design`; it was not applied, dropped or committed here.

Two questions are open, and the second blocks the first from being answered by a recording.

## Question A: does a later run of an observed commit displace the stored one?

`scripts/ci_run_displacement.py` reads the ledger and the receipt and, for every observed commit with a later listed run, names the kind of that run and whether the observation would be displaced under each candidate rule. `--ledger` reads a ledger a fetch wrote and nobody committed. `check` exits 1 when an observation is displaced under `--rule`; its default is the rule in force, and under it the reader agrees with the receipt's ledger check (`tests/test_ci_run_displacement.py`).

Kinds of later run, read from its ledger row:

| Kind | Read when |
|---|---|
| `not_concluded` | the row has no conclusion |
| `cancelled_in_every_job_with_no_failed_evidence_read` | concluded `cancelled`, every job `cancelled`, no failed test read from a log |
| `cancelled_with_failed_or_unknown_evidence_read` | concluded `cancelled`, and a failed test was read, a job concluded `failure`, or the job rows are absent/unknown |
| `cancelled_with_a_job_success_and_no_failed_evidence_read` | concluded `cancelled`, every listed job concluded `success` or `cancelled`, at least one concluded `success`, and no failed test was read |
| `failure` | concluded `failure` |
| `success` | concluded `success` |
| `other_conclusion` | any other conclusion |

Rules. When D163 was written `latest_listed_run` was the rule in force. D161, written beside it in the same wave, fetched the ledger again, met the cancelled run of `5986e38` there, and narrowed the ledger check of the receipt by one case; the integration set the two entries side by side (D172). Since then `latest_listed_run_that_concluded_something` is the rule in force in `make ci-receipt-check`; `fetch` still stores the latest listed run whatever it concluded; the other rules are applied by nothing, and naming one with `--rule` moves no gate. D161 took that step without the operator, to let a refetched ledger be committed at all; it is narrower than rule 2 below, its reversal clause is in D161, and whether it stays is part of Question A.

| Rule | Displaces the stored run when | What it costs |
|---|---|---|
| `latest_listed_run_that_concluded_something` | any later listed run of the commit, but one cancelled in every job with no failed test read, started by another branch than the stored run, with a later run of that branch listed (D161) | the stored run stands on a ledger row of the spared run, whose logs are not stored; a fetch of the commit would still replace the stored run with the spared one; put in force before the operator answered |
| `latest_listed_run` | any later listed run of the commit, of any kind, from any branch | a branch pushed with an observed commit as its head and pushed again turns `make ci-receipt-check` red for every later recording, and the repair, fetching the commit again, replaces a stored green run with one that concluded nothing |
| `latest_run_that_was_not_cancelled_whole` | a later run of any kind but `cancelled_in_every_job_with_no_failed_evidence_read` | the stored run stands on a ledger row whose logs are not stored; a job cancelled inside `make test` before pytest printed a name reads as the whole-cancelled kind. `fetch` would have to choose a run by its jobs, not its date |
| `latest_concluded_run_unless_inconclusive_cancellation` | any later concluded run, unless it was cancelled in every job with no failed evidence read or cancelled after a job succeeded with no failed evidence read; cancelled failed/unknown evidence still displaces | a cancellation can hide a failure before pytest prints a name; a successful job in a cancelled run is not a completed matrix outcome; the ledger row is thinner than the logs |
| `latest_run_on_the_observed_branch` | a later run started by the branch of the stored run | a later failure of the same commit on another branch would not displace a green run, though the tree is the same and the failure is about it |

On the stash's ledger (`report --ledger` on the file the stash holds), the cancelled run of `5986e38` is of the kind `cancelled_in_every_job_with_no_failed_evidence_read` and is from another branch: it displaces the observation under `latest_listed_run` and under neither other rule. That reading is a run of the script on an uncommitted file, made while D163 was written, and is not evidence in the tree. The committed ledger now lists that run (D161): `report` on it gives the same kind, a later run of its branch listed, and the observation standing under the rule in force (`tests/test_ci_run_displacement.py`).

The exact wave-16 case is narrower and harder. Exact green observation `47754479990` of `09504a5c420927b59f2000d2eb93161a2885635e` is followed by listed run `47768197942`, started by another branch and completed `cancelled`: `validate (3.12)` completed `success`, `validate (3.15)` completed `cancelled`, and no failed test or failed job is read in the ledger row. A successful job is not a failed job, and `failed_steps`/`failed_subtarget` only name what cancellation interrupted. It is nevertheless outside D161's spare case, because not every job concluded `cancelled` and no later run of that branch is listed. Under the rule in force it therefore displaces the stored green observation and `make ci-receipt-check` is red. Under `latest_concluded_run_unless_inconclusive_cancellation` or `latest_run_on_the_observed_branch` it would not; under `latest_run_that_was_not_cancelled_whole` it still would, because the cancellation was not whole. Those are prices of policies, not a choice.

`data/integration/ci_run_displacement_operator_packet.json` is the machine-readable form of this question. It is rebuilt by `scripts/ci_run_displacement.py packet --write`, carries `decision: null`, and prices every rule against the committed rows without moving the receipt, `fetch`, or any green evidence. `docs/CI_RUN_DISPLACEMENT_OWNER_PACKET.md` is the generated owner-readable rendering of the same packet: all affected runs in the committed displacement scope, the projected receipt consequence and implementation surfaces of each policy, rollback semantics, the validation cascade and the machine checks. It decides nothing and carries no volatile input hash.

Options for the operator, none chosen. The tree stands at option 0 since D161, by a lane's entry and not by the operator's:

0. Keep `latest_listed_run_that_concluded_something` (D161): confirm it in an entry, and decide whether `fetch` should follow it, which today it does not.
1. Go back to `latest_listed_run` (the reversal clause of D161). The next recording fetches `5986e38` again in the same recording commit. The receipt then holds a cancelled run as the observation of `5986e38`, which is not green, and `make ci-receipt-check` requires a green observed descendant of it; the wave-7 heads would have to be fetched in the same commit for it to pass, and their own reds (D157, D158) need the same.
2. Adopt `latest_run_that_was_not_cancelled_whole`: a change to `fetch` and to `ledger_row_of` in `scripts/ci_receipt.py`, a decision entry, and the tests of D103 and D122 that fix "the later run is stored whatever it concluded" changed with it.
3. Adopt `latest_run_on_the_observed_branch`: the same files, with the cost in the table.
4. Leave the head unrecorded, as D157 to D159 did, and say so; the claims stay typed.
5. Adopt `latest_concluded_run_unless_inconclusive_cancellation`: the same files, with the cost in the table. This is the first option that distinguishes the wave-16 row by the absence of failed evidence rather than by branch or by whether every job was cancelled.

## Question B: is `recording_and_derived_since_green` accepted?

The states are `observed_green`, `observed_not_green`, `recording_only_since_green`, `recording_and_derived_since_green`, `content_since_green`, `last_observed_ancestor_not_green` and `no_observed_ancestor` (`docs/CI_RECEIPT.md`). The default gate accepts the first and the third. The options and their costs are the table of `docs/CI_RECEIPT.md`, "What is left to decide"; this file adds three things the tests of D144 did not plant:

- `make ci-head-check` reads no ledger check. The state and the gate rest on an observation whether or not the ledger still lets it stand, so under either accepted set a head can pass the gate while `make ci-receipt-check` fails on the observation it rests on. A gate before a tag needs both commands; `scripts/ci_run_displacement.py report` sets them side by side (`head`).
- The comparison of the provenance table is of bytes: a carriage return, a trailing space or a TeX comment on the receipt's row, with the right digest, is `content_since_green`, and so is a table with CRLF line endings.
- No commit that had the state has an observation in this tree. `f6411a2` had it under its own receipt; its run is in the stash and not in the tree. So the state has no record to be judged by, where `recording_only_since_green` has been followed by green runs and by a red one. The test that holds this sentence fails when a recording adds such an observation.

## What may be committed without faking self-observation

- An observation of a run of an earlier commit, written by `make ci-receipt-fetch` and nothing typed, once Question A lets the ledger check pass.
- A typed claim of a run in `data/manifests/ci_evidence/prose_claims.json`, saying it is a claim.
- A tool or a test that reads the receipt and states what it says, as here.

Not committable: an observation of the commit that holds it (`head-status` refuses one, D103); a statement that a head is observed because its parent or its content commit was; a ledger edited to agree with a stored run; a stored green run kept over a later listed run while the rule in force says the later one displaces it.
