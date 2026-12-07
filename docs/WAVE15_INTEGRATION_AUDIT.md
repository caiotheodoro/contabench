# Hostile audit of the wave-15 integration head and its verifier report

Base challenged: public wave-15 head `54b0094a19412bd0d530a838b23f97907b4a1d1e` (`54b0094`). Report read first: `/home/ubuntu/repos/hillclimb-notes/contabench-w15/verifier.md`; the verifier's named-defect harvest, the wave-15 integration entry D251, `CONTRACTS.md`, `ISSUES.md`, and the relevant decision entries were read before writing. This is a point-in-time hostile audit, not a release verdict, not validation of this lane, and not a decision of any operator or owner question.

No model was called, no probe ran, no `test_frozen` item was built, no professional or reviewer was contacted, no legal source was fetched, no secret was used, and no full local `make validate` was run under the shared-machine instruction. Unsigned public GitHub HTML was read only as a time-qualified state boundary; nothing from it is committed as exact CI evidence here. Other checkouts were not modified.

## Verdict: needs-fix is confirmed, not reject

The verifier's central verdict survives hostile reading. The checked-out public integration content is exactly `54b0094`; it descends from wave-14 head `3619555ef9e5d2508b655d48f6c4734f181ecadf`; it does not fabricate statute, citation, human-review, legal-review, professional-review, model-result, frozen-split, probe, RFB, statute-mutant, or named-defect evidence. The integration also does not claim final validation.

The same head is not acceptable as a validated integration head. In this checkout the focused ledger-freshness target fails deterministically: the committed run ledger was fetched at `2026-12-06T23:56:11Z`, before the nine wave-15 merge commits of `2026-12-07`, and the failure names those merges. The rest of the small focused batch run here (`tests/test_final_validation_chain.py` and `tests/test_ci_conversion_execution.py`) passed, so the failure is specific rather than a general environment collapse.

## Ledger freshness: a real gate failure, but not a causal oracle

The verifier is right that repair is feasible in principle: after the final integration merge, a descendant can refresh the ledger, record or justify every newly exposed row, rebuild followers, locally validate, push, and wait for the hosted run. It is not right to read the test as a general proof of causality or current GitHub state. The test uses committer timestamps as a conservative integration-order witness. Git committer timestamps are writable and clock-dependent; they are useful here because the project controls its integration procedure, not because they are adversarially trustworthy time.

There is also a structural repair constraint the report did not state sharply: a ledger refresh committed inside a later merge commit cannot be fetched after that same merge commit. The repair therefore has to be a post-merge recording/content commit on the integration line, or any later merge will conservatively restale the ledger again. This does not make repair impossible; it makes merge discipline part of the repair.

The stronger local fact remains simple: the ledger contains no row for any commit in `3619555..54b0094`, including integration runs `47734172214` and `47734792995`. A future refresh may increase as well as decrease recording debt.

## Interrupted validation semantics confirmed, with no escape hatch

D241's durable progress machinery is honest in design: interruption is incomplete evidence, not a pass and not a validation failure; exact unsegmented validation cannot resume inside pytest; segmented validation is supplementary only. The integrator's interrupted monolithic attempt therefore does not make the head either red as a whole or green by absence.

That semantics does not help the head here. The visible failure in the interrupted stream is independently reproducible at the exact ledger-freshness target. The correct statement is narrower and stronger than “validation was interrupted”: exact monolithic validation is absent, and at least one deterministic validation failure is independently present.

## Conversion logic: internally controlled, externally incomplete

The 49-row synthetic conversion check passed in the verifier clone and passes in the focused batch here. Hostile reading shows what that green does **not** mean:

1. it is a structural control over the stale committed ledger plus the wave-13/wave-14 overlays;
2. no wave-15 execution overlay exists, and neither wave-15 integration run is ledgered or typed;
3. the hard-coded 49-row expectation is only as current as the inputs that produced it, so a lawful ledger refresh can rightly make the old control obsolete;
4. the whole-cancelled permanent rows are not evidence, only controlled justifications whose conditions must keep holding; and
5. a future green descendant is an answering observation candidate, never proof that a red ancestor was valid.

The verifier said most of this in prose, but its “internally reconciled” wording is too easy to misread as coverage of the integrated wave-15 state. It is reconciliation of pre-wave-15 inputs only. One smallest wording correction is made here in `scripts/ci_conversion_execution.py`: the planner no longer says the absent descendant must be of “integrated wave-14 content” when the same machinery is being read on a wave-15 head. No conversion semantics or fetch permission is changed.

At an unsigned public HTML read at about `2026-12-07T03:03Z`, final-head run `47734792995` still displayed as in progress, with one of two matrix jobs completed and a visible Python 3.15 annotation saying the process completed with exit code 2. This sentence is not exact evidence, not a committed claim, not validation, and not a final conclusion; the run must be waited out and then lawfully recorded. It does independently foreclose treating the run as a green candidate at that read time.

## Named-defect evidence: focused rc=0 is real but narrow; rc=1 lane matrix is not a matrix

The verifier's basic reading is correct. `data/manifests/named_defects_gate_check.json` has an empty `failed_on_the_unmodified_copy`, `every_listed_gate_fails_on_its_files_and_only_there` true, and the line-shift control true. That is a focused gate-list re-measurement only. It does not run the full suite on neutral copies, does not show completeness of the lists, and is not a current-tree full matrix.

The harvested wave-15 lane journal is sharper than the report's shorthand. It contains a header, a start row for `unmodified`, one unmodified row after 3,080 seconds, and an end row with rc=1. The unmodified copy failed ten tests, including final-validation, generated-staleness, merge-validation structural-barrier, operator-runbook, review-operator-packet and statute-mutant-report currency tests. Calling these merely “pre-existing tests” is ambiguous: they were pre-existing in the suite before the planted copies, not known pre-existing failures. The focused versions of those tests pass on the integrated head here, so the lane result is evidence of a failed/inapplicable lane attempt, not evidence of integrated-head failure. It is also not a neutral-control result and not adoptable as a matrix.

One stale current-facing prose defect is corrected here: `docs/NAMED_DEFECTS_RERUN.md` still described the older pre-repair rc=3 artifact as the committed gate-check artifact. It now preserves that outcome as history and states the D245 rc=0 artifact's narrower meaning.

## Statute freshness: honest class, still not current measurement

The statute-mutant evidence remains historical. The committed report is of wave-12 base `2320a6dffd7be64e7a3c562e557034a5428a214c`; freshness is `behind`; adoption is `kills_supported`. The last class is weaker than byte identity and weaker than a fresh mutant run: it is a static content reading in which killed rows name tests whose files did not move, while added or changed test files leave survivors unreverified and scripts/data/document inputs are not rerun. D246's timeout/resume controls are machinery and provenance only. No current-tree all-killed claim exists or may be quoted.

## Generated-staleness: a new coverage gap was introduced politely, not loudly enough

D247 correctly refuses to launder the nine unnoticed one-byte documentation probes into generated-block controls. The remaining gap is broader than the verifier emphasized. D250 added `data/manifests/reproducibility_boundary.json`, a static generated artifact, but the generated-file map only set it aside because tests inside `make test` hold it byte-for-byte. The staleness audit deliberately does not run tests, there is no Makefile `-check` target or map entry for it, and no traced endpoint record covers it. That is a coverage gap of the generated-staleness machinery, not a closed provenance chain.

The smallest correction made here is accounting, not fake closure: the map's set-aside reason now says exactly that it is a known coverage gap. Closing it requires a deliberate owning lane to add the check target/map entry and produce lawful trace/history coverage, or to record a different scoped decision. This audit does not run the long trace and does not erase the retired unread interval.

## Protected-file discipline: evidence protected, one phrase too broad

The independent protected-path diff confirms that the wave-15 range does not move `CONTRACTS.md`, `PRE-REGISTRATION.md`, `src/contabench`, statute inputs or archives, results, reviewer evidence, legal evidence, the Guard G-b evidence/access pair, or the RFB receipt. No RFB-receipt-bound file moved.

The integration's phrase “probe manifests” is broader than that fact if read literally: `data/manifests/leak_probe_rehearsal.json` did move, because the stand-in rehearsal follower was regenerated after `scripts/freeze_tools.py` moved. That file is explicitly `test_frozen_built: false` and not Guard G-b evidence, so the substance of the protection claim stands. The precise boundary is “the Guard G-b evidence/access manifests did not move; a non-evidence rehearsal follower did.” The verifier repeated the narrower evidence/access boundary but did not surface the broader integration wording.

## Rejected adversarial branch

The rejection of `contabench-wave15/adversarial-wave14-verifier-integration-audit` remains reasonable. Its branch exists publicly, and the integration did not erase it. The two reasons given are independently plausible: later lanes subsumed its concrete corrections, and adopting it unchanged would import stale current-facing claims. Rejection is therefore not a scientific negative verdict on hostile auditing; it is a deduplication/conflict decision. The omission is symmetrical: because the branch was rejected, its useful hostile-reading discipline was not independently rechecked line by line here, and this wave-15 audit is the corrective rather than a continuation of that branch.

## Omissions and verifier defects found

1. The report did not state the merge-commit/ledger-fetch structural constraint or the writability of committer timestamps.
2. It correctly separated interruption from failure, but the decisive fact is the independently reproducible red target, not the interruption.
3. Its 49-row conversion language can be misread as integrated coverage; the control excludes all wave-15 hosted state.
4. It did not catch the stale present-tense rc=3 named-defect prose corrected here.
5. It did not surface the new reproducibility-boundary generated-staleness coverage gap.
6. It did not challenge the overbroad “probe manifests” integration phrase even though the rehearsal follower moved.
7. Its “pre-existing tests” shorthand for the rc=1 lane matrix is imprecise; those tests existed before planting but were not established pre-existing failures.
8. It did not independently reconcile the final validation chain's “validate before push” order with the recurring post-merge ledger freshness defect: even perfect pre-push validation of a lane cannot validate post-merge integration content.

None of these defects fabricates evidence or reverses the needs-fix verdict.

## Corrections implemented in this lane

Only lane-scoped corrections are made:

1. this audit document records the hostile distinctions above;
2. `docs/NAMED_DEFECTS_RERUN.md` no longer presents the superseded pre-repair rc=3 artifact as the current focused gate-check artifact;
3. `data/staleness/generated_file_map.json` now labels the reproducibility-boundary set-aside as a known coverage gap rather than a satisfactory test-only closure;
4. `scripts/ci_conversion_execution.py` no longer hard-codes “wave-14 content” in a planner output read on later integration heads;
5. issue 16 records the wave-15 ledger-freshness blocker and hosted-run boundary without converting either into evidence; and
6. D252 records this audit and its boundaries, and the closure specification ingests it as a no-gate-closure entry.

No parser, signing reader, statute, rule engine, RFB-receipt-bound file, contract, pre-registration, result artifact, review artifact, legal artifact, Guard G-b evidence/access pair, CI evidence log, ledger row, prose claim, temporary-justification row or conversion state is changed. No hook is installed, no policy is chosen, no validation greenness is claimed for this lane or for `54b0094`, and no closure gate is signed, waived, staged or closed.
