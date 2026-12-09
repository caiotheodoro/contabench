# contabench wave-20 independent verifier report

**Verdict: needs-fix.** `098958e` is an honest, coherent, preserved **red** checkpoint. It is not a validated checkpoint and not a working base, closure, tag, paper or production evidence. The finisher's account is accurate; the one thing it left open I can now narrow: the statute-mutant report merged from `edf23b0` did not reproduce here and should be replaced, not read around.

- Repository: `caiotheodoro/contabench`
- Verified commit: `098958e44e92b9128049f1f3eeef8af6a71f61c4`. Remote `contabench-wave20-integrated` still points at it; it has not advanced.
- Base `1257559e6af5d17e06a54602ce47bcb8892dacba` is an ancestor: 28 commits, 10 merges, 101 files changed (15 added, 86 modified).
- Verifier made no edit, push, PR, arXiv action, model call, probe, `test_frozen` build or `/submission/paper_choice` write. Fresh clone left clean at the verified commit.

## Validation evidence, by class

| Fact | Class | Result |
|---|---|---|
| `make validate PYTEST_WORKERS=8`, fresh clone, fresh `uv sync --locked --extra dev`, Python 3.12.16 | **completed red, run by this verifier** | rc=2, 2026-12-09T07:53:05Z to 08:08:33Z. Lint passed; `test` failed on exactly one test; tree clean afterwards. Log sha256 `c4004163…53bb46`. |
| Hosted run `48252709883` | **completed red**, read from the API and both job logs | `failure` on `098958e`; `validate (3.12)` on 3.12.3 and `validate (3.15)` on 3.15.2 each fail the same single test. |
| Remaining `validate` steps, run separately here | separate invocations, not a green validate | `leak-probe-check`, `gold-check`, `review-pack-check`, `replay` (6 of 6, 0 model answers), `diff-fuzz-offline`, `privacy-gate`, `check-no-tbd` all rc=0. |
| Finisher's local receipt and the earlier red/cancelled runs | not rerun | Consistent with D300 and the hosted run above; I did not re-read the other fourteen runs. |

The failing test in all three places is `tests/test_statute_mutants_report.py::test_committed_adoption_history_is_what_the_branch_gives_and_nothing_was_refuted`, `assert 2 == 0`. The finisher's failure claim is reproduced exactly.

## The M09/M17 pin: what it is

**Verified facts**

1. The committed `statute_report_adoption_history.json` equals what the builder gives (the byte-equality assertion in the same test passes). It is not a stale follower.
2. The count comes from one transition: the old report (run on `09504a5`) read against the new one (run on `1257559`). All 51 kills were killed again and nothing is refuted. The two hits are one test, `tests/test_rfb_alignment.py::test_arm3_runner_answers_with_the_engine_on_extracted_facts`, credited to `M09` and `M17` in the old report and listed as a control failure in the new one.
3. The new report's control list has 472 entries; the old one had 25, all of them still present. `src/` and `tests/test_rfb_alignment.py` are identical between `09504a5` and `1257559`.
4. The report's 226 suite hashes all match the Git blobs of `1257559`. Against the head it is stale: 10 test files changed and 2 were added. `make statute-mutants-check` says so (rc 2).
5. **I reran the control only** (no mutant planted): tracked files of `1257559` copied by the script's own `_prepare`, comment appended to the mutated files, the script's exact pytest command, deselections and environment, serial, Python 3.12.16. It ended with **38 failures**. All 38 are in the report's list and all 25 of the old report's are among them. **434 of the report's 472 control failures did not occur**, including the arm3 test, which passed (also when its file was run alone).

**Inference**

- The pin failure is not a merge regression and not a test-design artifact. It enters with the lane commit `edf23b0` and is the pin correctly firing on the measurement artifact.
- The lane's control run was very likely disturbed. The manifest says the measurement finished after the shared worker pause, and the unreproduced failures cluster in tests that read the copied tree, git or generated files (70, 65, 61 and 41 in four files). I could not inspect the measurement journal `run-20261209T012424Z-2377113`; it is outside the tree. The cause is therefore unproven.
- An inflated control list can only remove tests from mutant rows, so it cannot manufacture a kill. But rows of that report may be missing behaviour tests, and "51 killed, 0 survivors" rests on a control I could not reproduce.
- My control is one run on one machine. It is strong evidence against the report's control list, not a replacement measurement.

**Consequence.** Of the finisher's two exits, a dated `DECISIONS.md` entry on how to read the two kills is the wrong one: it would accept a control list that does not reproduce. The report should be withdrawn (revert to the `09504a5` report with its honest stale state) or re-measured on a quiet machine with the journal kept.

## Worker branches

All ten manifest tips are on the remote at the manifest hashes, each descends from `1257559`, and each is an ancestor of `098958e`.

| Lane | Verifier reading |
|---|---|
| green-run ledger, portability strict pin, merged-runs inversion, skip-composition, audit, displacement packet, operator atlas | Integrated as described. Displacement `decision` is `null`; `paper_choice` is `null`. |
| recursive-CI conversion | Preflight only. Readiness says 66 rows blocked, 0 with a green strict descendant, no conversion executed. |
| named-defect | Refusal record only (`matrix_started: false`). No current-tree matrix exists; `make named-defects-check` rc 2. The branch name overstates it, as the finisher says. |
| statute measurement (`edf23b0`, preservation commit) | **Accepted too readily.** Provenance against `1257559` was checked (hashes), but the control list was not sanity-checked against the previous 25. It was not relabelled as current-tree evidence, and the red pin was kept red and disclosed. |

Numbering D290–D300 is consistent; `DECISIONS.md` is append-only across the wave (128 lines added, 0 removed).

## Diff, frozen files, discipline

- No change under `src/`, `CONTRACTS.md`, `PRE-REGISTRATION.md`, `README.md`, `MEASUREMENT_CARD.json`, `results/`, `data/statutes`, the statute and source archives, the RFB receipt, the leak-probe manifests, `gold_hashes.json`, `replay_receipt.json`, `pyproject.toml` or `uv.lock`. No tag exists.
- No `**Access:**` grant line and no paper-choice recording line was added.
- `Makefile` and the workflow add the skip-composition audit and a printed skip-environment fact; nothing is removed from `validate`.
- Paper tables changed only in input hashes, the statute run commit and the control count (25 to 472). `paper-check` passes: no typed number. That 472 is now printed in a paper table from a report I could not reproduce.
- Test pins: the changed pins I read grow with disclosed rows (49 to 66 temporary rows) or add assertions; the wave-19 portability weakening is restored exactly. I did not read every line of the 12 test files.

## Other checks run here

| Target | Result |
|---|---|
| `paper-check`, `paper-choice-check`, `ci-conversion-execution-check`, `reproducibility-boundary-check`, `frozen-guard-controls`, `ci-run-displacement-packet-check` | pass |
| `ci-merged-runs-check` | pass: 198 not-success runs in history, 114 observed, 84 justified, 0 neither |
| `ci-receipt-check` | red (rc 2), as at wave 19; 25 of 139 observations green |
| `statute-mutants-check` | red (rc 2): report stale against the head |
| `named-defects-check` | red (rc 2): no run record |

## Secrets and private data

Scan of all 27,127 added lines: no token, key or password pattern; no CNPJ; the only e-mail addresses are the two author addresses quoted in prose. The committed `1257559` receipt log (gzip) has no token strings and records no hostname or username. Three `/home/ubuntu/...` scratch paths are committed (notes path, named-defect journal path, one in the log); harmless.

## Blocking findings

1. `make validate` is red on the head, locally and hosted on both interpreters.
2. The merged statute-mutant report's control list (472) did not reproduce (38 here). It should not stay as the tree's statute evidence, and the pin should not be answered by a reading decision.

## Nonblocking findings

1. Hosted run `48252709883` of the head is not in the ledger or in D300; the finisher disclosed this.
2. Eight integration commits carry `dev.caiotheodoro@gmail.com`, not the repo-local noreply address of AGENTS.md rule 10. Disclosed; fixing it rewrites pushed history.
3. 66 temporary CI rows remain blocked; no conversion is eligible.
4. D300 records fourteen not-green runs honestly; cancelled runs are not read as pass, failure or timeout.
5. Unchanged open blockers: professional review, legal evidence, strict-parsing signoff, H4, operator decisions, paper choice, displacement policy, named-defect matrix, fresh RFB and Guard G-b evidence.

## Not run by this verifier

Statute-mutant measurement (only its control), named-defect matrix, live RFB differential, leak probe, any model arm, CI conversion or its fetch, a serial or Python 3.15 local validate, and a re-read of the fourteen D300 runs. A current-tree statute measurement is **missing evidence**.
