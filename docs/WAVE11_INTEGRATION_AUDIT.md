# Hostile audit of the wave-11 integration head and its verifier report

Base challenged: public wave-11 head `e84baf97ab3bfced8078a59370654ca82ef34e03` (`e84baf9`). Report read first: `/home/ubuntu/repos/hillclimb-notes/contabench-w11/verifier.md`, with the verifier's logs under `/home/ubuntu/repos/contabench-wave11-work/verifier/logs/`. This is a point-in-time audit, not a release verdict, not validation of this lane, and not a decision of any operator or owner question.

No model was called, no probe ran, no `test_frozen` item was built, no professional or reviewer was contacted, no legal source was fetched, no secret was used, and no full local `make validate` was run under the shared-machine instruction. The wave-11 verifier tree, integration evidence, public unsigned GitHub HTML, and the ended wave-10 named-defect scratch state were read only. One read-only harvest dry-run was performed; it wrote nothing.

## Verdict: needs-fix is confirmed, not reject

The verifier's central verdict survives hostile reading. The branch is public at the claimed commit, descends from the wave-10 head, and the integration does not fabricate statute, citation, human-review, legal-review, model-result, frozen-split, probe, RFB, statute-mutant, or named-defect evidence. The wave-10 B1-B4 generated-follower defects are closed **as currency defects** at the audited head. The same head is nevertheless not acceptable as a green integration head: exact local validation is absent, and hosted run `47641496560` cannot be green.

The verifier is broadly accurate, but four precision points matter before wave 12 builds on it:

1. the fixed-point evidence is weaker than the report's wording;
2. the rc=3 named-defect run is a composite resumed run, not an ordinary single-process matrix-in-waiting;
3. the generated-number mutation result has a vacuous document scope, not merely a partial README scope; and
4. the statute-mutant quotation boundary is correct but still narrower than a reader may infer if only the phrase `kills_supported` is repeated.

## B1-B4: closed as currency, not as semantics or process proof

Independently rerun here on the audited bytes before this lane's edits:

- `make signing-reader-parity-check` passed;
- `make strict-json-consequences-check` and `make strict-json-evidence-check` passed;
- `make paper-check` passed;
- `make review-operator-packet-check` passed;
- `make operator-decisions-check` passed.

That is enough to close the wave-10 currency blockers. It is not enough to close the semantic or evidentiary questions:

- signing-reader parity still records unresolved authorization/strict signing-line and withdrawal-gap hazards; nothing is signed;
- the paper remains a scaffold and openly fails the separate submission gate;
- the review packet still has evidence status `no_review_operator_packet_only` and production verdict `refused`;
- no reviewer answer, professional answer, legal-source acquisition, or operator decision exists.

**Challenge to the verifier's fixed-point wording.** The scratch regeneration logs show that already-current outputs do not move when regenerated at the final head. That is idempotence at one byte state. It is not a demonstration of convergence from the stale wave-10 state, nor proof that non-monotonic intermediate masking can no longer occur. In particular, the CI/paper runner has a real byte-stability loop, but the logged final-head run needed only one pass because the outputs were already current; the review/operator-packet target is an ordered regeneration sequence plus a check, not itself an iterative fixed-point solver. This does not reopen B1-B4: currency is checked directly. It does mean the integration should not cite those logs as proof of a general dependency-order fixed-point procedure.

## Hosted red versus local interrupted: distinction confirmed and now sharper

At the time the verifier wrote, its distinction was correct:

- its local `make validate` had lint passing and pytest output through 44% before the runner was terminated; no failure line was visible, so that attempt is interrupted evidence of neither success nor failure;
- the public hosted page then showed the run still in progress, but the `validate (3.15)` job had already failed `make validate` with exit code 2, so the run could never become green.

A later read-only inspection of the public unsigned HTML in this lane shows the same run completed with overall conclusion `Failure`: the 3.15 job failed in 29m58s with exit code 2, while the 3.12 job was cancelled after exceeding the workflow's 45-minute maximum. The 3.12 cancellation is not a failed test and is not independent validation evidence. The exact failing test or check in the 3.15 job remains unknown because the public unsigned page exposes only the annotation, not the log. This audit does not invent a cause.

The correct operational statement is therefore stronger than the verifier's time-qualified one, but not different in kind: run `47641496560` is now publicly completed red, with one failing job and one timed-out/cancelled job. It must be preserved as red/cancelled history under the CI protocol. The verifier report itself was not wrong when written; any wave-12 text that repeats “still in progress” without a time qualifier would now be stale.

## rc=3 named-defect run: harvestable shape, but composite and still not current evidence

The verifier correctly says the scratch run ended rc=3, has rows for the unmodified control, the five neutral edits and the 23 named defects, and is unadopted/historical. This lane went one read-only step further: `scripts/named_defects_harvest.py harvest ... --dry-run` against the ended clone and log, with an explicit departure string naming the composite resume, returned “nothing refused” for commit `98fff1a9e2720afa936178eb85386b2e40c16b3e`, worker count 3 and Python 3.12.16. That is evidence that the existing harvest mechanism would accept the durable shape as an archived run when the caller supplies the departure text; it is not evidence that the mechanism detects the composite provenance itself. Nothing was written, copied, adopted or promoted.

The verifier nevertheless omits a material evidentiary limitation. The journal beside the run has five headers, resume markers, 21 distinct copies whose rows were reused across processes, 42 reuse events in total, and one end event with rc=3. The script path recorded in the journal changes between the first two and the later headers, while script bytes and clone commit match. This is exactly the composite-resume case `scripts/named_defects_logged_run.py` warns about: the report is assembled from rows produced by more than one process, and the report bytes do not themselves carry that provenance. `named_defects_harvest.py` validates the clone, log, report and blob state, but it does not read or bind the journal. Therefore even a technically acceptable harvest would be archived evidence of a composite resumed measurement on an old commit, not an ordinary single-process full run and never evidence for the wave-11 or wave-12 tree.

The rc=3 meaning is also easy to flatten. It does not mean “complete valid matrix with a minor bookkeeping issue.” It means the report was written, but the tests failing on neutral comment edits are not the listed gates, so the totals as written are not supportable until the gate-list question is corrected and the protocol is followed. The neutral rows are encouraging for the adversarial tests, because no listed adversarial test fails merely on the neutral edit; they are simultaneously damaging for many ordinary byte-following/generated tests outside the gate lists. Both halves must be reported.

## Statute-mutant quotation boundary: correct, but narrow in two directions

The verifier is right that the integration does not overclaim the statute evidence. Focused checks rerun here pass: `make statute-report-adoption-check` reports the committed report of `f4a4fb8` as hash state `behind`, evidence class `kills_supported`, with 21 differing hashed files and 51 killed rows still supported; `make statute-mutant-rerun-readiness-check` passes. The paper roadmap uses the weaker `kills_supported` provenance schema rather than byte identity.

Two boundaries must stay attached to every quotation:

1. `kills_supported` is a static content reading: no mutant was planted, no pytest process ran for the adoption reading, survivors and controls are not reverified, and owner acceptance remains undecided.
2. even the stronger byte-freshness classes are scoped: the report and freshness rule compare tracked source and test files, while scripts, data files and documents tests read are outside the hash scope. The committed report also names control failures separately; they are not kills.

The M15 packet follows the right pattern: it quotes archived statute excerpts, marks the behavioural kill as a report row, and leaves source patches, RFB receipt consequences and professional questions open. No fresh full control-plus-every-mutant run exists. Any prose that turns the static adoption class into current mutation evidence would be fabrication; none was found in the wave-11 integration.

## CI recursive debt: honest, substantial, and still structurally open

`make ci-receipt-check` and `make ci-merged-runs-check` pass here with the verifier's counts: 23 of 64 committed observations green, 147 ledger-only runs, 81 non-success runs in history, 41 observed, 40 justified and 0 neither. The 40 justifications comprise 22 temporary `disclosed_until_first_green_descendant` rows, 9 `before_the_first_observation` rows and 9 `cancelled_before_any_job_failed` rows.

This is good bookkeeping, not closure. The final wave-11 head is absent from the receipt for the correct recursive reason, but it is now an additional completed red run that the next honest recording chain must preserve. The chain remains structurally expensive: recording changes content, content requires validation, and no commit can contain the receipt of its own future hosted run. The local optional push gate was not installed in the integrator clone, so the wave-11 push was not proof of gate compliance. D208's merge-chain policy remains unresolved.

## Generated-number bounds: the verifier under-specifies a vacuity

The verifier correctly reports 275 of 313 planted README numbers caught and 38 outside the measured gates. It also says the committed mutation report has 21 registered claim values and zero surviving planted value/document mutations. The last clause needs a precision the report artifact already exposes but the verifier did not foreground: the document scope has **zero plantable hand-written numbers**. Generated blocks are deliberately exempt because they are regenerated from artifacts and checked for staleness; the generated paper files consist of such blocks. Thus “zero survivors” in the document scope is vacuous as a measurement of real document positions. It is not evidence that a generated paper figure was mutated and caught by the claims mutation harness.

This does not make the paper gate weak or dishonest: `tests/test_paper.py` separately plants generated-value defects, and the paper files are byte-compared with artifact renderings. It does mean the mutation report cannot be quoted as end-to-end number coverage. The smallest correction in this lane is to expose the document-scope count in the registered claim evidence and to say the vacuity in the claim scope, rather than leaving the zero-survivor row to be read as nonzero coverage. The README bound remains unchanged: 38 of 313 planted positions are outside the measured README gates, and the mutation harness does not claim them.

## Other omissions and lane boundaries

Two minor defects named by the verifier are real but deliberately not duplicated here because wave 12 assigns them to a separate small-repair lane: the central evidence-provenance registry does not yet label the reviewer-answer-intake planted-control artifact, and issue 16's header omits D211 although the D211 bullet exists.

The professional-review, legal-evidence, strict-parsing, signing-reader, H4, loss-profile, paper-choice and operator/owner questions remain open. No closure gate is signed, waived, staged or closed here. Generated-staleness history/trace debt remains bounded debt, not coverage. The push-gate and merge-chain policy repair belongs to its own lane. The red-run recording mechanics likewise belong to the CI lane; this audit does not fetch or commit the final-head logs.

## Corrections implemented in this lane

Only lane-scoped corrections are made:

1. this audit document records the hostile distinctions above;
2. `data/claims/claims.json` now exposes `/gated_documents/n_numbers` in the registered planted-number claim evidence and states in that claim's scope that a zero position count makes the zero-survivor document measurement vacuous, with generated paper bytes held by the paper/staleness gates instead.

No parser, signing reader, statute, rule engine, RFB-receipt-bound file, contract, pre-registration, result artifact, review artifact, legal artifact, probe manifest, named-defect artifact or CI evidence log is changed. No validation greenness is claimed for this lane or for the wave-11 head.
