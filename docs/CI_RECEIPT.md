# The CI receipt: what it can say, and the chain at the head

`data/manifests/ci_receipt.json` is built by `scripts/ci_receipt.py` from files under `data/manifests/ci_evidence/` and is never typed. `docs/CI_OBSERVATIONS.md` is the same receipt as a table, written by the same command. This file is the protocol (`DECISIONS.md` D062, D091, D092; `ISSUES.md` 16). It carries no count: counts are in the table.

## Three kinds of statement about a run

| Kind | What is in the tree | What it supports |
|---|---|---|
| Observation | The run record, the job records and each job's log, under `data/manifests/ci_evidence/<commit>/` | Every check of the receipt: the commit checked out, the interpreter, each sub-target entered and left, the pytest progress, the tree clean afterwards. An observation may be not green. |
| Ledger row | One row of `data/manifests/ci_evidence/runs_ledger.json`: the conclusion the API listed at `fetched_at`, and for a job that did not succeed the sub-target and tests read from a log that is not stored | That the API listed that conclusion at that time. Nothing is stored to check it against. A run created after `fetched_at` is not listed. |
| Prose claim | A row of `data/manifests/ci_evidence/prose_claims.json`, typed, naming the sentence that makes the claim | Nothing, until the run is an observation or a ledger row. Then the receipt says whether the record contradicts the sentence. |

`all_observations_green` is the conjunction over the observations and over nothing else. It was `true` up to D087 because the run that failed had been left out; a failed run is now recorded with `make ci-receipt-fetch` like any other, and the field is `false` while one is in the receipt. `coverage` in the receipt counts the three kinds apart.

`make ci-receipt-check` fails when the receipt or the table is not what the evidence gives, when the ledger and a stored run disagree (a row missing, a conclusion that differs, a later run of an observed commit, a ledger fetched before an observed run ended), when a prose claim is contradicted, or when a run observed not green has no green observation of a commit that descends from it. The last condition reads git. A red commit stays red: "answered" means only that the failure is not the last thing the receipt knows about that line of history.

**A commit that was run more than once (`DECISIONS.md` D103).** An observation is of one attempt of one run. `fetch` stores the latest run of the commit and the logs of that run's latest attempt. When the run record names an attempt after the first, or `jobs.json` holds job records of another attempt, the observation carries `other_attempts`: the attempt the verdict is of, and what the job records say the other attempts concluded. No log of another attempt is stored, so that part is the API's word. When the ledger lists another run of the same commit, the observation's ledger row carries `other_listed_runs_of_this_commit`, each with its conclusion and whether it was created before or after the observed run. In both cases the verdict cell of the table names them: a commit that failed and was run again until it passed is not shown as a bare `green`. `green_on_every_matrix_interpreter` stays what the checks on the observed attempt give. Whether a green attempt after a red one should count as green for a tag is the operator's to decide. A later run of an observed commit already fails `make ci-receipt-check`; an earlier one does not, and is named.

**A run in merged history that did not pass (`DECISIONS.md` D139).** A ledger row of a run that failed says a conclusion and stores nothing behind it. D104 and D121 made such rows observations for one wave's range each, and the next wave merged red lane commits as rows again. `scripts/ci_merged_runs.py` (`make ci-merged-runs-check`, and `tests/test_ci_merged_runs.py` inside `make test`) reads no range: every run of the ledger whose commit `HEAD` descends from, and whose conclusion is neither `success` nor missing, is an observation, or is named by a row of `data/manifests/ci_merged_run_justifications.json` whose kind holds. The file is typed and is not a recording path. The kinds are two, each checked against the ledger, the receipt and git:

| Kind | Holds when | What the row is not |
|---|---|---|
| `cancelled_before_any_job_failed` | the run concluded `cancelled`, every job of it concluded `cancelled` with no failed test read from its log, and the ledger lists a later run on the same branch | evidence that the commit would have passed |
| `before_the_first_observation` | the run was created before the run of the earliest observation, that observation is green, and its commit descends from the run's commit | an observation of the failure: no log of it is stored |

A run in which a job failed, made after the first observation, fits neither kind: it is recorded with `make ci-receipt-fetch`, in the commit that records a green descendant of it or after one. A run that concluded `cancelled` after one of its jobs had failed is recorded the same way. A further kind is a change to the script and a decision entry. The check sees what the ledger lists: a run created after `fetched_at` is not seen, and a commit that was never pushed has no run. So a recording commit that refreshes the ledger can fail this check on rows the fetch brought in, and the repair is to fetch those commits in the same recording commit (step 4 below).

`tests/test_ci_receipt.py` requires every run id written in `DECISIONS.md`, `ISSUES.md`, `README.md` or this file to be an observation, a ledger row or a prose claim.

## The fourth thing: the commit that holds the receipt

The evidence of a run names the commit it ran on. Adding the evidence to the tree makes another commit, with another id, whose own run is not in it. So no commit can hold an observation of itself, and there is no last commit of a branch whose run is in the branch. A receipt that claimed otherwise would be typed. `head-status` refuses to answer in that case: if the receipt committed at a commit lists an observation of that commit, it exits with an error that says a commit cannot hold its own run, whatever states `head-check` was told to accept (D103). Git cannot produce such a commit; the refusal is there so that no state can say it.

What can be said of such a commit is a difference of trees. `make ci-head-status` reads git and the committed receipt, writes nothing, and reports one state:

| State | Meaning |
|---|---|
| `observed_green` | The commit has a green observation in the receipt read. Only possible when the receipt is a later one than the commit's own. |
| `observed_not_green` | The commit has an observation in the receipt read, and it is not green. |
| `recording_only_since_green` | No observation of the commit. The one observed commit it descends from most recently is green, and only recording paths differ between the two trees. |
| `content_since_green` | No observation of the commit. The observed commits it descends from most recently are green, and a file outside the recording paths differs, or there is more than one such commit (a merge). |
| `last_observed_ancestor_not_green` | No observation of the commit, and an observed commit it descends from most recently is not green. |
| `no_observed_ancestor` | The commit descends from no observed commit. |

The recording paths are `data/manifests/ci_evidence/`, `data/manifests/ci_receipt.json` and `docs/CI_OBSERVATIONS.md`: the evidence and the two files built from it. A file moved into the evidence directory counts at the path it left.

`recording_only_since_green` is the strongest state a branch head can have, and it is not an observation. `make validate` reads the recording paths (this test file rebuilds the receipt from them), so a commit that differs from a green one only there can still fail. What the state rules out is that source, data, a gate or a document changed since the last green run. It has already been wrong about passing once: the first recording commit made under this protocol, `4a70e81`, had this state and failed hosted CI on three tests that named the latest observation (`DECISIONS.md` D092). Recording commits that had the state under their own receipt and were run afterwards have been followed by green runs and by a red one; `tests/test_ci_recording_order.py` reads which from git and the committed receipts, and the table has their rows. A green run of one of them is an observation of that commit and of no other: the commit that records it is again unobserved (`DECISIONS.md` D122).

## The chain

1. **Content commit `C`.** Everything that is not a recording path, the decision entry included. Run `make validate` locally as one target before pushing; D087 is what skipping it cost.
2. **Push `C` and wait for its run to complete.**
3. **Recording commit `R1`.** `make ci-receipt-fetch SHA=<C>`; commit what it wrote and nothing else. `fetch` makes every request before it writes a file, and reads the ledger last: a run that has not completed, a request that fails, or a ledger that lists a later run of `<C>` than the one just read leaves the tree as it was (D122). If the run of `C` is green, `R1` touches recording paths only and `make ci-head-status` on it says `recording_only_since_green`. No sentence has to change: the observation is a row of the generated table. If the run is not green, the observation is recorded all the same, `ISSUES.md` 16 must name it in words (the test requires it), and the state is `last_observed_ancestor_not_green` until a repair is observed green.
4. **Test `R1` before pushing it.** Run `tests/test_ci_receipt.py` and `make ci-receipt-check` on the commit and read the result; if either fails, the fix is a content commit and the chain starts again at step 1. When a red commit and its repair are both unrecorded, fetch both in the same recording commit: a red observation without a green observed descendant fails `make ci-receipt-check`.
5. **Push `R1`.** Its run is not in the tree. Whoever needs it reads it from the API, or records it in a further recording commit `R2`, which is then the unobserved one. The chain can be extended by one link at a time and never closes.
6. **Gate.** `make ci-head-check` exits 0 on `observed_green` and `recording_only_since_green` and non-zero otherwise. It is not part of `make validate`: inside it, a head whose content changed could never be pushed to be observed.

What a tag or a held-out run should require is the operator's to decide, and no entry decides it; that includes whether `recording_only_since_green` should stay an accepted state after D092. The two candidates the chain allows:

- **Tag the content commit `C`.** The tagged commit is observed green, and the proof is in `R1`, one commit later on the branch. The tagged tree does not contain its own receipt.
- **Tag a recording commit.** The tagged tree contains the receipt of `C`, and `ci-head-check` passes on it as `recording_only_since_green`. The tagged commit itself has no observation.

## What this does not establish

- That a red run answered by a green one was followed by it in time. "Answered" is by descent and not by date: a green observation of a commit that contains the red one answers it even if the red run was made later, as a re-run of the older commit would be. A green run of a parent, of a sibling branch or of a commit that only came later by the clock answers nothing (`tests/test_ci_chronology.py`).
- What an earlier attempt of a run did, beyond the conclusions in `jobs.json`. Its logs are not stored, and a `jobs.json` without those records leaves only the attempt number.

- That the dates in the order checks are true. The date of a commit is the committer's clock, the ledger's `fetched_at` is the clock of the machine that ran `fetch`, and a run's dates are the API's. The tests compare them; a commit made with a set date passes.
- That a run recorded with `fetch --no-ledger` was the commit's latest when the fetch ended: the comparison with the ledger is skipped with the ledger, and is made only by the next `make ci-receipt-check` on a ledger fetched later.
- That the ledger is what the API returned. It is a projection written by `fetch`; a ledger edited to agree with the stored runs passes every check here.
- That a stored log is the log GitHub produced. The files are hashed in the receipt, which detects a change after the receipt was built and not before.
- Anything about a run that was re-run after the fetch. The ledger check on the latest listed run of a commit sees a later run only at the next fetch.
- The names of skipped tests, and anything else `pytest -q` does not print.
