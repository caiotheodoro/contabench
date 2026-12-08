# Hostile audit of the wave-18 integration head and its verifier report

Base challenged: public wave-18 integration head `5ad5fa00af7d79d63f162390068572f82b9f7c35` (`5ad5fa0`). Report read first: `/home/ubuntu/repos/hillclimb-notes/contabench-w18/verifier.md`; `CONTRACTS.md`, `ISSUES.md`, the relevant decision entries and the wave-15 audit precedent were read before writing. This is a point-in-time hostile audit, not a release verdict, not validation of this lane, and not a decision of any operator or owner question.

No model was called, no probe ran, no `test_frozen` item was built or scored, no professional or reviewer was contacted, no legal source was fetched, no secret was written or inspected, no private data was read, no pull request or external publication was made, and no full local `make validate` was run under the shared-machine instruction. Public unsigned GitHub HTML and read-only public GitHub API state were read only as time-qualified state boundaries; nothing from either is committed here as exact CI evidence. Other checkouts were not modified.

## Verdict: narrow readiness survives, but only as an open-blocker checkpoint

The verifier's central verdict survives hostile reading: `5ad5fa0` is acceptable as the next honest working base under the narrow status `completed_pushed_green_local_validate__hosted_cancelled__open_blockers_preserved`. It is **not** hosted-green validation, recursive-CI completion, closure, a tag, paper evidence, production evidence, a current statute or named-defect measurement, professional/legal/strict/H4/operator evidence, or a validation of this audit lane.

The word “ready” is operationally dangerous whenever separated from that exact scope. The strongest honest reading is only: no blocking integrity defect was found in the integration's narrow accounting, while hard project blockers remain open and visible. It is not a positive validation verdict on the hosted matrix.

## Local receipt: structurally strong as reported, not portable or sterile proof

The verifier reports a structurally faithful exact scratch-clone receipt of the final tree: right commit, right tree, `make validate`, rc 0, clean before/after, one finished attempt and no prior interrupted attempt. The receipt also records one machine and one interpreter. That is meaningful local evidence, and the successful hosted Python 3.12 job independently corroborates the same tree's monolithic validate under a clean hosted sync.

Hostile limits remain decisive:

1. the receipt is outside the committed tree and a fresh clone does not carry it;
2. it is a writable file, not cryptographic authenticity;
3. scratch mode injects the integrator's Python/pytest/ruff executables and environment rather than proving a sterile hosted-like environment;
4. the original receipt cannot be re-read from the committed branch alone, so downstream acceptance must either trust the verifier's external inspection or adopt a descendant-portable copy; and
5. even when present, it does not validate Python 3.15 or any descendant.

`python scripts/integration_gate.py receipt-status --commit 5ad5fa00af7d79d63f162390068572f82b9f7c35` in this checkout says exactly `no receipt of this commit`. That is expected structural nonportability, not evidence that the verifier fabricated the receipt. A descendant still needs its own exact receipt; adopting the wave-18 receipt would make it portable but would not make it cryptographic or hosted evidence.

## Hosted cancellation: platform timeout annotation, not unexplained cancellation and not a test failure

At a public unsigned HTML read at about `2026-12-08T12:22Z`, run `48039728855` of `5ad5fa0` displayed as cancelled as a matrix. Job `147385562143`, `validate (3.12)`, displayed as succeeded in 40m 31s. Job `147385561918`, `validate (3.15)`, displayed as cancelled in 45m 15s with two annotations: “The job has exceeded the maximum execution time of 45m0s” and “The operation was canceled.”

That exact classification is narrower and stronger than both “green” and “failure”: the Python 3.15 job is a **platform-annotated timeout cancellation**, not a pytest failure and not evidence either that Python 3.15 would pass or fail. The run is a partial-matrix cancellation. The successful Python 3.12 job corroborates hosted validation on that interpreter only; it does not complete the matrix.

The verifier noticed this distinction but its “no cancellation cause is inferred” criticism of the integration wording was easy to understate. A platform annotation explicitly stating the maximum-execution-time cancellation is not an inference from elapsed time. The smallest machinery correction made here is in `scripts/final_validation_chain.py`: job records carrying such an annotation are now classified as `platform_annotated_timeout_cancellation_not_a_test_failure`, while cancellation without that annotation remains cause-not-inferred. No hosted bytes are committed and no recording debt is converted.

## Rejected-lane metadata: committed mapping is right; external result prose is wrong

The verifier says the integration-result JSON supplied to it shifted the four rejected run ids onto the wrong lane commits, while the committed branch records them correctly. Both halves survive independent checking. `data/manifests/ci_evidence/prose_claims.json` pairs:

| run | rejected lane tip | lane |
|---:|---|---|
| `48000636025` | `7852fd9d9e3be6daac749313d7b213c5994f4d32` | issuesprose-hostedfailure-ledger-temporalization |
| `48001198513` | `c832f25b9501b7672e23010bb5598f491b9e3694` | conversionregression-ninetemporary-rows-scoping |
| `48002974428` | `4fc798b8725572fd96f3e051ea27753f9534f99f` | reproducibilityboundary-follower-decisions-fixedpoint |
| `48003010277` | `e57d4cd7c7699935238236094429aad8625c1a15` | exacthead-validation-hostedfailure-endgame |

Read-only `git ls-remote` independently binds those branch names to those commits. After fetching the four public rejected tips into this lane's object store, none is an ancestor of `5ad5fa0`; their subjects also match the lane names. The six accepted lane tips named by the verifier are ancestors of HEAD.

Because the defective integration-result JSON is external to the committed branch, there is no committed file here to correct. This audit is the corrective downstream narrative. Any downstream result prose that repeats the shifted pairing is exactness-defective even though the mistake has no evidence-conversion consequence: all four lanes were rejected and all four runs failed.

## Protected-input diff: verified empty for the challenged range

This lane independently compared wave-17 head `f3262dd7d06087a5678e30de25e1827ba643b545` with `5ad5fa0` over `src/contabench`, `CONTRACTS.md`, `PRE-REGISTRATION.md`, statute inputs and archives, source archives, gold/table/TIPI inputs, Guard G-b evidence/access manifests, the RFB receipt, results, reviewer evidence and legal evidence/prototypes. The diff was empty. The four RFB receipt-bound implementation files also did not move.

This audit lane itself does not touch `src/contabench`, `CONTRACTS.md`, `PRE-REGISTRATION.md`, statute inputs or archives, gold inputs, results, reviewer evidence, legal evidence, the Guard G-b evidence/access pair, the RFB receipt or an RFB-receipt-bound implementation file. Therefore it does not invalidate the pinned historical RFB receipt; it also does not refresh that receipt.

## Focused tests are corroboration, not a substitute for monolithic validation

The verifier properly disclosed that it did not independently rerun the hour-long monolithic validate. Its overlapping focused batches are strong defect-directed evidence, but they are not equivalent to the monolith: they can miss cross-test order interactions, generated-file side effects, omitted targets and exact clean-tree behavior. The exact scratch receipt and successful hosted Python 3.12 job carry most of the validation weight; the focused batches are corroboration and repair localization.

The same rule applies more strongly to this lane. This lane runs focused/static checks only and must not be described as validated, even if every focused check passes. A future content or recording commit still owes the exact monolithic receipt path.

## Validation-log overwrite defect: real, small, and repaired here

The verifier reproduced a real durability defect: repeated exact validation attempts of one commit wrote the same `<sha>.log`, so a later attempt could overwrite the log named by an earlier timeout or interruption row. That defect did not affect the final wave-18 receipt because its successful attempt had no interrupted predecessor, but it undermined the provenance of interrupted attempts in general.

The smallest correction is implemented here: `scripts/integration_gate.py` now writes `<sha>.attempt-N.log`, refuses a pre-existing attempt log path rather than blending evidence, and the planted integration-gate controls include a repeated-attempt case showing that two attempts have two distinct existing logs. This is evidence-bookkeeping hardening only. It does not validate this lane, make interrupted evidence resumable, or turn timeout/interruption into failure.

## Generated-staleness coverage: improved disclosure, still not closed

The verifier correctly says generated-staleness byte controls pass while structural coverage gaps remain. Hostile reading found one additional exact wording defect in the committed map: `data/manifests/reproducibility_boundary.json` was described as having no Makefile check-target coverage even though wave 18 has `reproducibility-boundary-check`, which checks the artifact directly. That wording is false as a current-map reason.

The correction here is accounting, not fake closure: the map now says the target exists but is deliberately set aside as a post-endpoint coverage gap because no generated-file-map entry or traced endpoint record covers the artifact. The statute-endgame, operator-endgame, operator-execution-matrix and displacement-posterior artifacts remain post-endpoint/test-held gaps rather than complete generated-provenance coverage. Semantic prose surveillance also remains byte surveillance, not truth review.

## Issue-prose omission found: wave-18 CI debt is not current in issue 16

The wave-17 bullet in `ISSUES.md` remains accurate as a wave-17 checkpoint, but before this lane the issue had no wave-18-current bullet. A reader stopping there could miss that D277 increased the visible temporary-debt set to seventeen rows and that the final wave-18 cancellation is additional unrecorded successor debt. D277 itself states the correct count; the omission is in issue navigation, not in the integration entry. This lane adds a bounded wave-18 issue bullet without exact-fetching or converting the run.

## Omissions and verifier defects found

1. The verifier did not repair the validate-log overwrite defect it reproduced; this lane does.
2. It did not catch the stale generated-map claim that no Makefile check target covered the reproducibility-boundary artifact.
3. It did not surface the issue-navigation gap between the wave-17 nine-row temporary-debt bullet and the wave-18 seventeen-row state.
4. Its local-receipt acceptance is reasonable but easy to overread: the receipt is nonportable, editable, environment-injecting local evidence that the committed branch alone cannot reproduce for inspection.
5. Its focused batches are strong corroboration but not a monolithic-validation substitute; the report says this, yet downstream prose must not compress it into “independently validated.”
6. It correctly identified the external rejected-run mis-pairing but could not correct the external artifact; exact downstream narratives must use the committed mapping reproduced above.
7. It did not record even typed successor disclosure of the final cancellation. This lane now adds the controlled typed claim, while exact fetch/conversion remains descendant debt under the green-descendant protocol.
8. The public HTML annotations used here are unsigned platform-rendered state at a read time, not committed exact evidence. Nothing in this audit upgrades them to an observation.

None of these defects reverses the narrow checkpoint verdict. They do block any stronger hosted-green, recursive-CI-complete, measurement-complete or closure-ready reading.

## Corrections implemented in this lane

Only lane-scoped corrections are made:

1. this audit document records the hostile distinctions above;
2. `scripts/integration_gate.py` writes attempt-specific validation logs and its planted controls pin non-overwrite behavior;
3. `scripts/final_validation_chain.py` classifies explicit platform timeout annotations exactly while preserving cancellation/not-green/not-test-failure semantics;
4. `docs/FINAL_VALIDATION_CHAIN.md` states that classification boundary;
5. `data/staleness/generated_file_map.json` corrects the reproducibility-boundary coverage-gap wording without closing the gap;
6. `tests/test_integration_gate.py`, `tests/test_final_validation_chain.py` and `tests/test_generated_staleness.py` hold the corrections;
7. issue 16 records the wave-18 recursive-CI state boundary without converting successor debt;
8. the controlled prose-claim path appends the final wave-18 cancelled run as typed disclosure only, with no ledger row or exact evidence; and
9. D280 records this audit and its boundaries, and the closure specification ingests it as a no-gate-closure entry.

No parser, signing reader, statute, rule engine, RFB-receipt-bound file, contract, pre-registration, result artifact, review artifact, legal artifact, Guard G-b evidence/access pair, CI evidence log, ledger row, temporary-justification row or conversion state is changed. Exactly one prose-claim row is added through the controlled API-checked writer, and it is disclosure only. No hook is installed, no policy is chosen, no validation greenness is claimed for this lane or for `5ad5fa0` beyond the narrow corroborated wave-18 facts above, and no closure gate is signed, waived, staged or closed.
