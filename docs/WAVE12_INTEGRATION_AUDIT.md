# Hostile audit of the wave-12 integration head and its verifier report

Base challenged: public wave-12 head `2320a6dffd7be64e7a3c562e557034a5428a214c` (`2320a6d`). Report read first: `/home/ubuntu/repos/contabench-wave12-work/verifier/WAVE12_VERIFIER_REPORT.md`, with the verifier logs under `/home/ubuntu/repos/contabench-wave12-work/verifier/logs/`; the wave-11 report at `/home/ubuntu/repos/hillclimb-notes/contabench-w11/verifier.md` was read before it. This is a point-in-time audit, not a release verdict, not validation of this lane, and not a decision of any operator or owner question.

No model was called, no probe ran, no `test_frozen` item was built, no professional or reviewer was contacted, no legal source was fetched, no secret was used, and no full local `make validate` was run under the shared-machine instruction. Public unsigned GitHub HTML was read only. The wave-12 worker and integrator checkouts were not inspected beyond the public verifier report and committed history.

**Integration caveat (D224, D230):** this audit is a point-in-time hostile reading of the wave-12 state. After it was written, the statute-mutant lane completed a fresh controlled measurement of `2320a6dffd7be64e7a3c562e557034a5428a214c`; its committed report and adoption artifacts, not this audit, are the current bounded reading. That measurement's lane-local byte-fresh class does not survive integration unchanged because later lane merges moved hashed test files, so the integrated adoption reading is again `behind`/`kills_supported`. Likewise D223 later corrected the D214 heading date openly, superseding this audit's lane-local choice to explain rather than rewrite it. Neither caveat turns the archived rc=3 named-defect run into current evidence or validates any integration head.

## Verdict: needs-fix is confirmed, not reject

The verifier's central verdict survives hostile reading. The branch is public at the claimed commit, descends from wave-11 head `e84baf97ab3bfced8078a59370654ca82ef34e03`, and the integration does not fabricate statute, citation, human-review, legal-review, professional-review, model-result, frozen-split, probe, RFB, statute-mutant, or named-defect evidence. Protected inputs did not move in the wave-12 range. The wave-12 generated-follower repairs are real and materially improve the tree.

The same head is not acceptable as a validated integration head. There is no exact local validation receipt for `2320a6d`; the verifier did not complete the full suite; and final hosted run `47666025729` was still publicly `In progress` when read at 2026-12-06T15:51Z, with no conclusion inferred. Even a later green hosted run would not be self-recording: a descendant must preserve and record it under the recursive CI protocol. The blocker is therefore validation-unproven, not merely unrecorded bookkeeping.

## Validation, interruption, and redness: distinctions survive

The verifier correctly separates three states that must not be collapsed:

- an interrupted local validation with no failure line is incomplete evidence, neither red nor green;
- a cancelled hosted job or run is not a failed test and not validation;
- a job that completed `failure` in `make validate` is red regardless of what happened to its sibling.

D213's progress/harvest machinery is conservative in the right direction: it writes progress before the monolithic command starts, records an observed signal or explicit runner timeout as incomplete evidence, harvests a dead recorded process as an unobserved interruption without rerunning, and keeps segmented validation supplementary rather than push-gate evidence. That machinery improves post-mortem truthfulness; it does not make the wave-12 head green and does not weaken `make validate`.

The ledger projection now names exact failed tests for the two earlier red integration-relevant runs because the authorized fetch read job logs. Those raw logs are still not committed, so the projection is not exact evidence. The verifier was right not to treat public HTML as independent corroboration of the test names; the sharper statement is that the committed ledger is internally consistent with D212/D222 while remaining a projection, not a log.

## Named-defect evidence: archived rc=3 is useful, limited, and not current

The archival treatment of the run on `98fff1a9e2720afa936178eb85386b2e40c16b3e` is honest in substance. The report, log and complete journal are committed; the record is role `archived_run`; the multi-process departure is explicit; the evidence-provenance label recomputes the journal shape and compares its rows with the archived report; `make named-defects-check RECORD=data/manifests/named_defects_98fff1a_wave10_resumed_run.record.json` correctly refuses current-tree use as `gate_lists_unshown_on_this_tree`.

Hostile precision still matters:

1. exit 3 is not a near-pass. It means the report was written while the tests failing on neutral edits were not the listed gates, so the written totals are unsupported under the protocol;
2. the good neutral-control half and the bad byte-gate half must be quoted together: no adversarial test failed merely because a neutral comment line was added, while many ordinary byte-following tests outside the gate lists did fail;
3. the run is composite multi-process evidence about an old commit, never a current matrix;
4. `scripts/named_defects_harvest.py` itself remains journal-blind: it binds clone/log/report state and takes a departure string, while the separate evidence-provenance label binds this committed journal after the fact. That is adequate disclosure for this archive, but it is not a general harvest control that every future composite run will carry its journal;
5. the prose count of test files added after `98fff1a` is time-anchored. At the wave-12 integrated head the check names more files than the twenty-one counted at the D214 lane commit. The correction in this lane anchors the historical count instead of letting it read as a current count.

No current-tree full named-defect run exists and no gate-list patch is applied here.

## Statute-mutant evidence: the weak class is still the right class

No fresh full statute-mutant control-plus-mutant matrix exists. `make statute-report-adoption-check` remains a static reading of the historical report: hash state `behind`, evidence class `kills_supported`, deciding nothing. That phrase must not be compressed into “the mutants are currently killed.” It means killed rows remain supported by unmoved tests under the documented static analysis; survivors, controls, newly added test files and owner acceptance are not reverified. M15 remains a historical behaviorally killed row and a packet of unapplied correction options with professional questions open.

The verifier's treatment is accurate. The integration's omission is absence of fresh measurement, not overclaiming.

## Recursive CI debt: honest but enlarged, and the final head is outside it

The recursive recording is materially honest: observations, ledger-only rows, prose claims, permanent justifications and temporary disclosure rows are distinct. The wave-12 ledger refresh correctly brought the red wave-11 final head, the first red wave-12 integration head and the nine failed lane-branch rows into merged-history coverage as temporary debt. It did not exact-fetch red evidence before a green descendant.

This is still substantial debt, not closure. The final wave-12 head's run is absent from the committed ledger because it was created after the fetch and remained unresolved at inspection. The pair-fetch ordering is conservative, but no conversion has occurred. The local push gate remains optional and uninstalled in the verifier clone; installation and merge-chain policy are controlled open owner/operator questions, not repaired facts.

## Generated-number and generated-staleness bounds

D220's planted-number precision is correct: zero surviving hand-written document numbers is vacuous when the gated document scope has zero plantable positions, because generated blocks are exempt and held by other gates. The README boundary remains measured rather than total.

A separate wave-12 integration omission is real: `data/manifests/generated_staleness_debt.json` now has nineteen scoped missing-coverage entries after D219 added `number-channel-loss-sensitivity`, while the issue prose still said the integrated scope was eighteen and named only D195/D210/D216. The artifact and the verifier's table are right; the prose was stale. This lane corrects the prose to the artifact's scope and names D219. The strict history/trace records still fail by design; the sharpened first-appearance boundary is evidence of presence only, not coverage.

## Small bookkeeping defects confirmed

Two verifier findings reproduce exactly:

- D214's heading is dated `2026-12-07` although its lane commit and the surrounding integration history are timestamped `2026-12-06`; before this lane no explanation existed in the tree;
- issue 16's header omitted D222 although the D222 bullet was present.

A third related omission was not foregrounded by the verifier: issue 25's prose repeats the D214 lane-commit count of twenty-one test files without anchoring it, although the integrated tree's current `named-defects-check` output names more changed test files. The correction is not to type a new changing count into prose; it is to anchor the historical count and point the reader at the check as the current list.

## Corrections implemented in this lane

Only lane-scoped corrections are made:

1. this audit document records the hostile distinctions above;
2. D214's wrong heading date is explicitly explained in D229 rather than silently rewritten, because the decision-scope machinery treats post-arrival entry edits as hazards;
3. issue 16's header names D222;
4. the generated-staleness issue prose names D219 and the artifact's nineteen-entry missing-coverage scope;
5. the named-defect prose anchors the twenty-one-file count to the D214 lane commit and directs current readers to `make named-defects-check RECORD=...` rather than a stale typed count.

No parser, signing reader, statute, rule engine, RFB-receipt-bound file, contract, pre-registration, result artifact, review artifact, legal artifact, probe manifest, named-defect artifact, gate list or CI evidence log is changed. No hook is installed, no policy is chosen, no validation greenness is claimed for this lane or for the wave-12 head, and no closure gate is signed, waived, staged or closed.
