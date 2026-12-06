# Hostile audit of the wave-14 integration head and its verifier report

Base challenged: public wave-14 head `3619555ef9e5d2508b655d48f6c4734f181ecadf` (`3619555`). Report read first: `/home/ubuntu/repos/hillclimb-notes/contabench-w14/verifier.md`; the verifier logs under `/home/ubuntu/repos/contabench-wave14-work/verifier/logs/` and the integration entries D231–D240 were read before any correction. This is a point-in-time hostile audit, not a release verdict, not validation of this lane, and not a decision of any operator or owner question.

No model was called, no probe ran, no `test_frozen` item was built, no professional or reviewer was contacted, no legal source was fetched, no secret was used, and no full local `make validate` was run under the shared-machine instruction. Read-only unauthenticated GitHub API state was inspected once for the two post-D240 runs; the later API read was rate-limited. Other checkouts were read only.

## Verdict: needs-fix is confirmed, not reject

The verifier's central verdict survives hostile reading. The public branch was exactly `3619555` at checkout; the wave-13 exact red scope is substantively repaired; protected inputs did not move in the wave-14 integration range; and no statute, citation, human-review, professional-review, legal-review, model-result, frozen-split, probe, RFB, statute-mutant or named-defect evidence was found fabricated.

The same head is not validated. There is no exact local validation receipt for `3619555`. The verifier's independent `make validate` stream did not complete: after the report cutoff it terminated inside pytest at about seventeen percent, so it is incomplete evidence rather than either a pass or a test failure. Final hosted run `47713778590` was still `in_progress` at this lane's first read-only API inspection, with both matrix jobs in `make validate`; no conclusion is inferred. Even a later green run would only begin the next recording chain.

## Wave-13 red-scope closure: correct but narrow

The completed wave-13 pytest stream really reached exit code 1 with exactly two failures: the post-merge CI ledger-freshness test and the stale loss-profile decision-deepening follower test. The verifier's focused batch of the exact red scope passes on this head, and this lane independently passed the focused red/CI/generated-staleness batch before editing. That closes the *known red scope* of wave-13 head `363b93d6e7a4d7b2abe6421dba21df3982e12ee7` only.

Hostile precision matters: the stream is an external verifier log, not a committed validation receipt; it does not make wave 13 green; it does not validate wave 14; and repair of the two named tests does not prove every later generated follower, hosted job or recursive CI row. D238 states most of this correctly. The closure claim is acceptable only with that narrow reading.

## Generated-staleness retirement: honest retirement, over-strong coverage wording

D233 is not a silent rewrite of history. The nineteen entries remain absent from the original records, every retired row is labelled `retired_unread_not_evidence`, and the immutable workload counts measure work not done. The strict reader correctly refuses silent future growth.

The word “coverage” is nevertheless too easy to overread. At the fixed endpoint, one scoped entry is `not_run_long`; eighteen are `current`; thirty-eight output controls were run and twenty-nine noticed the one-byte alteration. The nine unnoticed alterations are measured control gaps, not byte-sensitivity passes. Therefore the supplementary trace is record accounting plus partial endpoint evidence, not output-correctness proof. The smallest correction made here is semantic: the document and strict-reader success line now say exactly that. No artifact is recolored and no missing history is erased.

## Conversion machinery and recursive CI accounting

The conversion chain is structurally conservative: exact red rows, unledgered typed claims, unjustified ledger rows, same-commit supplementary evidence and ancestor green evidence are distinct; self-evidence is refused; every network read precedes every write in the acquisition design; cancellation, failure and success are not rewritten.

The wave-14 head nevertheless under-accounted its own recording debt. Run `47712690157` of repair head `0c9986f856a2845966bca1be930ed223bc525fe9` was absent from the committed typed claims even though it is a merged-history non-success run once completed. This lane's read-only API inspection showed it completed `cancelled`, with both matrix jobs cancelled in `make validate` and no failed test inferred. It is now a typed claim only, not a ledger row or exact evidence. The offline conversion count for a synthetic descendant of this head consequently moves from forty-nine to fifty committed typed/temporary non-success rows. This is worse debt, honestly recorded, not a machinery failure converted away.

A second provenance defect was concrete: run `47711141770` was marked `claimed_in` D239, but D239 does not type that cancellation; D240 does. The claim now names D240, and a regression test pins both cancellations. Run `47713778590` is not typed here because it was still in progress when read and the prose-claim schema types conclusions, not in-progress state. That schema boundary is acceptable, but it means the most important unresolved run remains outside the mechanical count until completion or a lawful ledger refresh.

## Cancellation, failure and timeout typing

The cancellation/failure boundary in the integration is materially honest. Run `47706642379` remains failure; `47711141770` and `47712690157` remain cancellations; the final run remains unresolved rather than success or failure. No cancellation is treated as validation.

The statute-mutant timeout is also correctly bounded but deserves one hostile distinction: runner exit code 1 is not itself a mutant outcome. The only reason it is known to be a timeout is the durable runner message `pytest did not finish in 3600s`; no row, survivor, control list, report byte, completion or all-killed claim exists. The artifact and entries preserve that boundary. A distinct timeout status would be better machinery, but changing the runner protocol is not a smallest audit correction and is not done here.

## Named-defect negative artifact: correct result, stale current-facing prose

No current-tree full named-defect matrix exists; `make named-defects-check` exits 2 with `no_record`. The archived wave-10 run remains historical composite evidence and is not adopted.

The committed wave-14 focused gate-check is more delicate. It really exited 3, and its unmodified-copy failure is explained by the then-stale loss-profile generated follower. But D231 later regenerated that follower. Current-facing prose in `docs/NAMED_DEFECTS_RERUN.md` still said the check ran “on this tree” and spoke as if the staleness remained unrepaired. That is now corrected: the artifact is negative evidence about the pre-repair wave-13 base state only. It cannot be promoted to integrated-tree evidence, cannot be silently recounted, and does not remove the need for a re-measured focused check and a current full journaled matrix.

## Protected-file discipline and integration shape

Independently diffing `363b93d..3619555` shows no change under `CONTRACTS.md`, `PRE-REGISTRATION.md`, `src/contabench`, statute inputs or archives, `results`, `data/review`, the legal ledgers or either leak-probe manifest, and no move in an RFB-receipt-bound file. `git diff --check` over the range is clean.

That discipline is necessary but not sufficient. The range still changes dozens of bookkeeping, CI, generated-evidence, test and documentation files. It is not a proof of smallness, correctness or validation; it is exactly why final-head validation and follower currency cannot be inherited.

## Omissions and verifier defects found

1. The verifier's independent validation process did not remain available as a completable harvest: it later terminated, leaving interruption evidence only.
2. The final run remained in progress at this lane's first read; the verifier correctly refused to infer an outcome, but the integration still lacks any mechanical representation of that run because prose claims type conclusions only.
3. The typed-claim manifest omitted completed cancelled run `47712690157`; added here as disclosure only.
4. The typed claim of `47711141770` named D239 although D240 is the entry that makes the claim; corrected here.
5. Generated-staleness “coverage” could be overread despite the artifact's own `not_run_long` and unnoticed-output-control rows; narrowed here to record accounting.
6. The named-defect focused rc=3 artifact was time-anchored insufficiently in current-facing prose after D231 repaired the follower; corrected here.
7. Issue 16's header omitted D239 and D240 although those entries are part of the CI recording story; corrected here together with D241.

None of these defects fabricates evidence or reverses the verifier's needs-fix verdict.

## Corrections implemented in this lane

Only lane-scoped corrections are made:

1. this audit document records the hostile distinctions above;
2. `data/manifests/ci_evidence/prose_claims.json` carries completed cancelled run `47712690157` as a typed claim and corrects run `47711141770` to `claimed_in` D240;
3. the conversion execution expectations now account for fifty rows for a synthetic descendant of this head, with a regression test for exact cancellation provenance;
4. `docs/GENERATED_STALENESS.md` and the strict-reader success line narrow coverage to record accounting rather than output-correctness proof;
5. `docs/NAMED_DEFECTS_RERUN.md` time-anchors the rc=3 focused gate-check to the pre-repair base state;
6. issue 16 records the wave-14 typed-claim boundary and the still-untyped in-progress final run;
7. D241 records the audit and its boundaries, and the closure specification ingests it as a no-gate-closure entry.

No parser, signing reader, statute, rule engine, RFB-receipt-bound file, contract, pre-registration, result artifact, review artifact, legal artifact, probe manifest, ledger row, exact CI log or temporary-justification row is changed. No hook is installed, no policy is chosen, no validation greenness is claimed for this lane or for `3619555`, and no closure gate is signed, waived, staged or closed.
