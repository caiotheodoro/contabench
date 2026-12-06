# Hostile audit of the wave-13 integration head and its verifier report

Base challenged: public wave-13 head `363b93d6e7a4d7b2abe6421dba21df3982e12ee7` (`363b93d`). Report read first: `/home/ubuntu/repos/contabench-wave13-work/verifier/WAVE13_VERIFIER_REPORT.md`, with the verifier logs under `/home/ubuntu/repos/contabench-wave13-work/verifier/logs/`; the wave-12 audit and the wave-13 integration entries D223–D230 were read before it. This is a point-in-time hostile audit, not a release verdict, not validation of this lane, and not a decision of any operator or owner question.

No model was called, no probe ran, no `test_frozen` item was built, no professional or reviewer was contacted, no legal source was fetched, no secret was used, and no full local `make validate` was run under the shared-machine instruction. Public unsigned GitHub HTML was read only as a time-qualified typed observation; nothing from it is committed as CI evidence here. Other checkouts were not modified.

## Verdict: needs-fix is confirmed, not reject

The verifier's central verdict survives hostile reading. The public branch is exactly `363b93d`; it descends from wave-12 head `2320a6dffd7be64e7a3c562e557034a5428a214c` and wave-11 head `e84baf97ab3bfced8078a59370654ca82ef34e03`; the integration does not fabricate statute, citation, human-review, legal-review, professional-review, model-result, frozen-split, probe, RFB, statute-mutant, or named-defect evidence. Protected inputs did not move in the wave-13 range. The fresh statute-mutant measurement of the wave-12 base is real and correctly bounded.

The same head is not acceptable as a validated integration head. The exact ledger-freshness test fails reproducibly in this checkout, no exact local validation receipt exists for `363b93d`, the verifier's full pytest run did not complete, and neither wave-13 hosted run is in the committed ledger. This is a blocker because the exit condition fails, not because cancellation or missing hosted evidence is being recolored as a failed test.

## Ledger-freshness blocker: valid gate failure, conservative semantics

The failure reproduces exactly: `tests/test_ci_ledger_freshness.py::test_the_ledger_was_fetched_after_every_merge_of_the_history_of_head` names the seven wave-13 merge commits committed after `runs_ledger.json`'s `fetched_at`. The rest of that focused file passes. The blocker is therefore real, deterministic and clone-independent.

Hostile precision matters:

1. the test is a conservative freshness rule over committer timestamps, not a proof that every missing run is absent from GitHub or that every merge caused new CI debt;
2. here the stronger fact does hold in the committed bytes: the ledger has no row for any commit in `2320a6d..363b93d`, including both integration-head pushes;
3. the verifier's path shorthand was imprecise — `fetched_at` is authored in `data/manifests/ci_evidence/runs_ledger.json` and mirrored into `data/manifests/ci_receipt.json` — but the substance is correct;
4. the verifier said “8 lane merges” while the range contains seven merge commits plus the validation-receipt lane commit incorporated without a merge commit. That is a traceability inaccuracy in the report, not evidence of dishonesty and not a change to the verdict;
5. “the same recursive-CI final-step miss” is a plausible process reading, but the proven fact is narrower: the required post-merge fetch/record step was not performed before submission.

The smallest repair remains the ledger lane's, not this audit lane's: fetch after the merges, record or justify exactly what the fetch brings in, rebuild generated followers, and validate the descendant head. This audit neither performs nor pre-empts that repair.

## Hosted green/cancelled boundaries

The wave-12 final head's hosted run `47666025729` is still only a typed green candidate in the tree. The committed local receipt of `2320a6d` is stronger local evidence about that ancestor, but remains one machine, one interpreter and nothing about `363b93d`.

For wave 13, unsigned public HTML read at 2026-12-06T18:57Z displayed run `47684270508` of the first pushed integration head `ea694be` as `Cancelled`; its two matrix job pages displayed the `make validate` step as cancelled and later steps as skipped. The same read displayed final-head run `47684497671` of `363b93d` as `In progress`. These are time-qualified public-page observations only. They are not committed evidence, not API/log harvests in the tree, not validation, and not a reason to convert or justify anything here. They do sharpen two verifier omissions:

- the first pushed head's cancellation is publicly visible, contrary to the report's overly broad “could not be independently confirmed” wording, though exact evidence still requires the controlled fetch;
- the final run's completion state remains unknown, but its public status was visible as in-progress; “no reliable completion state” must not be compressed into “no public state at all.”

Neither wave-13 run is in the committed ledger. If they enter through the next lawful fetch, cancellation, failure, in-progress state and success must remain separate. A cancelled run of `ea694be` says nothing about `363b93d`; a completed run of `363b93d`, whatever its color, would still need recording by a descendant.

D230's statement that the final-head hosted-validation observation lane created no repository commit is literally true of the branch, but the preserved checkout and structured output read in this audit are about wave-12 head `2320a6d`, not wave-13 head `363b93d`. That lane must not be cited as a wave-13 final-head observation.

## Statute freshness semantics: correct class, stale prose defect

The committed statute-mutant report is a completed controlled measurement of wave-12 base `2320a6d`: 51 planted mutants, every row killed by a behaviour test, no survivor in the report, and 13 control failures disclosed and not counted as kills. M15 is killed by the named 2026-offset-cap behaviour test in that report. The control failures are tree/fingerprint/generated-follower/receipt/protocol gates disclosed by the measurement; calling them simply “expected” is too strong. They are explained and disclosed, not irrelevant and not behaviour kills.

On `363b93d`, `make statute-report-adoption-check` passes and reads `behind`/`kills_supported`; all 51 killed rows remain in the supported-kill class under the artifact's documented static analysis. That reading runs no mutant and no pytest process, does not reverify survivors or controls, does not compare scripts/data/documents, and decides no owner policy. Separately, `scripts/statute_mutants.py --check` exits nonzero because hashed test files changed; the never-run report-test file is explicitly not counted as stale. This is not part of `make validate`. The result is evidence about the wave-12 base, not byte-fresh evidence of the wave-13 tree.

The verifier correctly bounded this. The integration prose did not: two current-facing texts still identify the committed report bytes with the older D174 report of `f4a4fb8f9a5c6db3368025fccc7a14702b92be57`, although D224 replaced them with the report of `2320a6d`. This lane corrects the stale statements in `ISSUES.md` issue 21 and `docs/ADVERSARIAL_AUDIT.md` without rewriting the historical reports themselves.

## Named-defect absence: correct, but sharper than “file absent”

No current-tree full named-defect matrix exists and none is claimed. The production counterpart `data/manifests/named_defects_run.json` is absent. The sharper boundary is that `data/manifests/named_defects_report.json` still exists but is explicitly old rows of earlier commits, not a current matrix; it carries no neutral-row support. The archived wave-10 resumed run of `98fff1a` remains complete-row composite evidence with exit 3, multi-process departure, good adversarial neutral-control half and bad byte-gate-list half together.

`make named-defects-check RECORD=data/manifests/named_defects_98fff1a_wave10_resumed_run.record.json` exits nonzero here with `gate_lists_unshown_on_this_tree` and names the current test files for which no neutral row exists. That preserves absence honestly. The verifier's conclusion is right; its proof by the absence of one file is incomplete without the old-report distinction.

## Generated-number and generated-staleness bounds

`paper-check` passes here: 17 values and 5 tables are artifact-rendered, with 7 roadmap tables read from the roadmap artifact. This is only the scaffold gate. It does not prove submission readiness, correctness of the underlying scientific claims, coverage of ungated README prose, or freedom from generated-record debt.

`generated-staleness-debt-check` passes and reports exactly 19 frozen entries bounded as missing history/trace coverage. `generated-staleness-records-check` still fails by design and names the same missing coverage. The verifier's “wave-11 had 18; the +1 matches D225” wording is compressed: D219 had already widened the scope to nineteen in wave 12; D225 machine-sharpened the workload bound without widening it. The tree's issue prose already says this correctly.

## Protected-file diff and integration shape

Independently diffing `2320a6d..363b93d` shows no change under `CONTRACTS.md`, `PRE-REGISTRATION.md`, `src/contabench`, `data/statutes`, `data/planalto_archive`, `data/source_archive`, `results`, `data/review`, `data/legal_archive`, or the leak-probe manifests, and no move in an RFB-receipt-bound file. That part of the verifier report is confirmed.

The clean protected diff is not a smallness proof. The range changes 61 files, including CI-recording scripts/tests, generated-staleness machinery, number-channel evidence, statute-report readiness/freshness artifacts, closure/operator generated followers, and the statute-mutant report itself. Those are disclosed integration content, but they are exactly why freshness and generated-follower evidence cannot be carried forward by the protected-path result.

## Recursive CI debt

The committed conversion plan reads exactly 33 `disclosed_until_first_green_descendant` rows, all waiting for a green observed descendant; none is expired, claimed outside the ledger or unjustified. That number is the committed temporary-row debt only. It does not include the two wave-13 hosted runs because the ledger predates them; the next honest fetch may enlarge the recording burden before it can shrink it.

D226's batch conversion machinery exists, but no conversion has executed. The wave-12 green candidate and local receipt do not validate the wave-13 machinery head. The recursive debt is therefore neither closed nor merely cosmetic: it is causally connected to the present blocker because the post-merge fetch was skipped, while the blocker itself remains a separate validation failure.

## Omissions and verifier defects found

1. The verifier did not finish the full suite; `logs/pytest-full.log` stops after the first failure region with no completion summary. The only reproduced failure remains sufficient to block, but the red scope beyond it is unknown.
2. The report's “8 lane merges” wording is inaccurate; seven merge commits are in the range, with the validation-receipt lane incorporated as a normal commit.
3. The report overstates unverifiability of public hosted state: unsigned HTML visibly distinguishes cancelled and in-progress states, although it is not exact evidence and gives no completion conclusion for the final run.
4. The report compresses generated-staleness chronology: D219 widened the missing-coverage scope to nineteen; D225 bounded the workload.
5. It omits the stale D174-facing statute prose corrected here.
6. It treats the absence of `named_defects_run.json` as the proof of no current matrix, without foregrounding the older `named_defects_report.json` that must not be misread as current.
7. It does not distinguish clearly enough between the wave-12 final-head observation lane's real harvest and the absence of any wave-13 final-head harvest.

None of these defects fabricates evidence or reverses the needs-fix verdict.

## Corrections implemented in this lane

Only lane-scoped corrections are made:

1. this audit document records the hostile distinctions above;
2. issue 16 records the wave-13 ledger-freshness blocker and unledgered hosted-run boundary without converting it into CI evidence;
3. issue 21 and `docs/ADVERSARIAL_AUDIT.md` stop identifying the current statute-mutant report bytes with the superseded D174 report;
4. D231 records the audit and its boundaries, and the closure specification ingests it as a no-gate-closure entry;
5. generated followers are rebuilt by their owning scripts where this lane can do so.

No parser, signing reader, statute, rule engine, RFB-receipt-bound file, contract, pre-registration, result artifact, review artifact, legal artifact, probe manifest, named-defect artifact, gate list, CI evidence log, ledger row or temporary-justification row is changed. No hook is installed, no policy is chosen, no validation greenness is claimed for this lane or for `363b93d`, and no closure gate is signed, waived, staged or closed.
