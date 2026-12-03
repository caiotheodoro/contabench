# Closure matrix: what stands between this tree and the tag, the probe and the run

**Status: not ready, and this file decides nothing.** The tag `prereg-v1` does not exist, the
pilot is withdrawn, `test_frozen` has not been generated for a freeze or scored. The block below
is written by `scripts/closure_matrix.py` (`make closure-matrix`) from
`data/closure/closure_spec.json`, the items of `scripts/freeze_tools.py`, `ISSUES.md` and
`DECISIONS.md`; `tests/test_closure_matrix.py` fails when it is not what the tree gives
(`DECISIONS.md` D117).

## How to read it

- A **gate** is one thing that is open: a decision, a piece of evidence, work by someone
  outside the project, or work a session may do. Every issue of `ISSUES.md` has a gate or is
  listed as closed with the sentence that closes it, and every item of `docs/FREEZE.md` is a
  gate; the build fails otherwise.
- **State.** `closed`: the gate's probe passes on committed files. `signed`: a decision gate
  carries one standing signing line naming one of its options. `waived`: the operator lifted it
  by a line; it is counted apart. `open`: anything else. A gate no program can check stays open.
- **Stage.** A stage is given only where a committed sentence sets it; the packet quotes the
  sentence. The rest are `unstaged`. The tag preflight refuses on an open unstaged gate. That
  is a rule of this tool, chosen because it refuses more; it is not a rule of the
  registration, and one line of the operator stages, defers or waives a gate.
- **Waits on** is the order the work allows, not a ranking. A gate that can move the engine or
  a prompt comes before the probe of `test_frozen` and before the two full reruns, because each
  is evidence about one tree.
- **Hash-dependent gates** (the leak evidence, the statute-mutants report, the tag itself) are
  recorded as open in the committed file whatever their probe gives; `make closure-status`
  evaluates them on the clone. The committed file therefore never reports them closed.

## What it does not do

It does not show that a closed gate's work is right: a probe says a file is in a stated
condition. It does not rank options or recommend one. The dependencies are this lane's reading
of the issues and are hand-made; an operator who orders the work otherwise edits the spec in a
dated entry. `make closure-preflight ACTION=...` performs nothing: with no reason left it still
creates no tag and builds no split, and the guards of `src/contabench/frozen.py` and
`make leak-probe-preflight` are the ones that bind.

## The matrix

<!-- BEGIN GENERATED: closure-matrix -->
Gates: 79. Open and needed before the tag, directly or through a dependency: 45. Open with no open dependency: 51.

| Stage | open | closed | signed | waived |
|---|---|---|---|---|
| before tag | 20 | 5 | 0 | 0 |
| before run | 3 | 0 | 0 | 0 |
| before paper | 3 | 1 | 0 | 0 |
| unstaged | 47 | 0 | 0 | 0 |
| not blocking | 0 | 0 | 0 | 0 |

| Owner | open | closed | signed | waived |
|---|---|---|---|---|
| operator | 46 | 0 | 0 | 0 |
| owner | 1 | 0 | 0 | 0 |
| reviewers | 4 | 0 | 0 | 0 |
| outside party | 1 | 0 | 0 | 0 |
| session | 21 | 6 | 0 | 0 |

### What each action is refused on today

- `tag`: refused on 67 reasons.
- `leak_probe`: refused on 30 reasons.
- `freeze_generation`: refused on 68 reasons.
- `confirmatory_run`: refused on 71 reasons.

### Order the dependencies allow, open gates only

0. `freeze:h4-reading-signed`, `freeze:interval-coverage`, `freeze:seed-decision`, `freeze:temporal-endpoint-ignores-date-blind-policies`, `issue-12-history`, `issue-13-regimes-rule`, `issue-14-pilot-path`, `issue-16-ci-head-check-rule`, `issue-16-tag-commit-rule`, `issue-17-t1-chain-level`, `issue-19-frame`, `issue-2-anchor-a`, `issue-20-rehearsal-config`, `issue-21-mutant-report-policy`, `issue-21-t5-design`, `issue-22-failed-probe-rule`, `issue-22-grant-label-rules`, `issue-22-other-frozen-paths`, `issue-22-prior-accesses`, `issue-23-arm-name`, `issue-23-component-reading`, `issue-23-schema-comment`, `issue-24-live-recheck-procedure`, `issue-24-planalto-archive`, `issue-25-adversarial-only-catch`, `issue-25-amount-type`, `issue-25-flagged-token-rule`, `issue-25-strict-provenance`, `issue-25-t1real-envelope`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-28-claims-masks`, `issue-29-simples-edges`, `issue-30-paper-choice`, `issue-31-contract-header`, `issue-31-loss-profiles`, `issue-31-zero-base`, `issue-32-excerpt-notes-and-registry-wording`, `issue-32-legal-scope`, `issue-4-simples-refusals`, `issue-5-cigarette-ipi-field`, `issue-6-tipi-acts`, `issue-9-t1real-post-cutoff`, `review-adjudicator`, `review-not-gated-report-rule`, `review-reviewers-engaged`, `review-t7-bound`, `verifier-auth-context-residuals`, `verifier-planalto-other-sources`, `verifier-regeneration-only-selfreference`, `verifier-reviewer-rule-behaviour-tests`
1. `freeze:gold-review-bound`, `freeze:model-arm-summary-on-current-gold`, `freeze:prereg-one-claim-both-outcomes`, `freeze:seed-commitment`, `issue-15-t2-post-d040`, `issue-18-h4-command`, `issue-21-iss-readings`, `issue-22-probe-authorization`, `issue-26-floor-registration`, `issue-7-cst-questions`, `verifier-ci-head-recorded`
2. `freeze:leak-evidence-current`, `freeze:prereg-not-a-draft`, `freeze:rehearsal-decision`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
3. `action:tag`, `issue-10-pilot-width`
4. `freeze:frozen-split-hashed`, `freeze:replay-admits-frozen-split`
5. `freeze:outside-reproduction`
6. `issue-30-paper-sections`

### Every gate

| Gate | Issue | Kind | Owner | Stage | State | Needed before tag | Waits on | Evidence still missing |
|---|---|---|---|---|---|---|---|---|
| `freeze:claims-gate-catches-planted-numbers` |  | evidence | session | before tag | closed | yes | nothing | none |
| `freeze:h4-reading-signed` | 18 | evidence | operator | before tag | open | yes | nothing | a signing line for the H4 reading in a dated entry and a record that make h4-signoff-check passes |
| `freeze:interval-coverage` |  | evidence | operator | before tag | open | yes | nothing | every planted coverage cell of data/manifests/confirmatory_planted_effects.json inside the bounds, or a dated entry that changes the interval or the bounds |
| `freeze:lockfile-and-ci` |  | evidence | session | before tag | closed | yes | nothing | none |
| `freeze:no-frozen-answer-in-tree` |  | evidence | session | before tag | closed | yes | nothing | none |
| `freeze:paper-sources-gated` |  | evidence | session | before paper | closed | no | nothing | none |
| `freeze:replay-receipt` |  | evidence | session | before tag | closed | yes | nothing | none |
| `freeze:rfb-receipt` |  | evidence | session | before tag | closed | yes | nothing | none |
| `freeze:seed-decision` | 22 | evidence | operator | before tag | open | yes | nothing | a dated entry: the published seed is kept, or a private one is committed |
| `freeze:temporal-endpoint-ignores-date-blind-policies` |  | evidence | session | before tag | open | yes | nothing | claim C-ENDPOINT-DIRECTIONAL supported in data/claims/claims.json |
| `issue-12-history` | 12 | decision | operator | unstaged | open | no | nothing | a dated entry |
| `issue-13-regimes-rule` | 13 | engineering | session | unstaged | open | yes | nothing | registry rules and corpus text for the IPI rate and the single-phase, substitution and zero-rate regimes, or their declaration in CONTRACTS.md; a source or a convention line for the IBS proportion of 2029 to 2032 |
| `issue-14-pilot-path` | 14 | decision | operator | unstaged | open | yes | nothing | a dated entry; under recollect: the unit, the provider, the quota, the budget and the approval, then make recollection-gate DECISION=<entry> passing |
| `issue-16-ci-head-check-rule` | 16 | decision | operator | unstaged | open | no | nothing | a dated entry |
| `issue-16-tag-commit-rule` | 16 | decision | operator | before tag | open | yes | nothing | a dated entry |
| `issue-17-t1-chain-level` | 17 | decision | operator | unstaged | open | yes | nothing | a dated entry; under fix_entity the concentrated rates from their statutes |
| `issue-19-frame` | 19 | decision | operator | unstaged | open | yes | nothing | a dated entry; under unify_frame every input hash moves and the G-b evidence needs an authorized probe; under keep_frame the pre-registration draft says so; dev against val_cal gated, or G-b's scope stated to exclude it; the held-out measurement of test_frozen in the freeze procedure |
| `issue-2-anchor-a` | 2 | decision | operator | unstaged | open | no | nothing | real items with source and licence under data/anchor/, or the draft without H6 |
| `issue-20-rehearsal-config` | 20 | decision | operator | unstaged | open | yes | nothing | at least two frontier models with prices and a budget in data/rehearsal/wave2_config.json; approved Portuguese wording for C1, C2, C3, the component system prompt and the S0 second turn; a transport that sends a second turn, its rows passing audit_rehearsal_rows |
| `issue-21-mutant-report-policy` | 21 | decision | owner | unstaged | open | no | nothing | a dated entry: how far behind a report may be, or a run cheap enough to gate |
| `issue-21-t5-design` | 21 | engineering | session | unstaged | open | yes | nothing | T5 items for the three defect codes that never occur, or their removal; a copy-vISS floor arm beside the others |
| `issue-22-failed-probe-rule` | 22 | decision | operator | unstaged | open | yes | nothing | a dated entry |
| `issue-22-grant-label-rules` | 22 | decision | operator | unstaged | open | yes | nothing | a dated entry |
| `issue-22-other-frozen-paths` | 22 | engineering | session | unstaged | open | no | nothing | a decision entry or a guard for eval-t1-real --split test_frozen; the same for the T1 grid of tests/test_tipi_ipi_check.py |
| `issue-22-prior-accesses` | 22 | decision | operator | unstaged | open | yes | nothing | a dated entry |
| `issue-23-arm-name` | 23 | decision | operator | unstaged | open | no | nothing | a dated entry that regenerates the arm manifest |
| `issue-23-component-reading` | 23 | decision | operator | before tag | open | yes | nothing | the pre-registration draft edited under a dated entry |
| `issue-23-schema-comment` | 23 | engineering | session | unstaged | open | yes | nothing | the corrected comment in src/contabench/schema.py; a new RFB receipt from make diff-fuzz-live, since the edit invalidates the committed one |
| `issue-24-live-recheck-procedure` | 24 | decision | operator | unstaged | open | no | nothing | a dated entry |
| `issue-24-planalto-archive` | 24 | decision | operator | unstaged | open | no | nothing | a dated entry |
| `issue-25-adversarial-only-catch` | 25 | decision | operator | unstaged | open | no | nothing | a dated entry |
| `issue-25-amount-type` | 25 | decision | operator | before tag | open | yes | nothing | a dated entry; under a policy other than the tree's, the parser change and its effect on the withdrawn rows |
| `issue-25-flagged-token-rule` | 25 | decision | operator | unstaged | open | no | nothing | a dated entry stating whether a flagged run is admitted |
| `issue-25-strict-provenance` | 25 | engineering | session | unstaged | open | yes | nothing | the requirement in the audit and a test that a scripted row under a model's name is refused |
| `issue-25-t1real-envelope` | 25 | decision | operator | unstaged | open | yes | nothing | a dated entry; a policy other than the tree's moves committed T1-Real results |
| `issue-26-number-channel` | 26 | decision | operator | before tag | open | yes | nothing | a dated entry; under redesign_prompts the hashes that moved and the audit's same-number counts at the number-blind level; under keep_and_register the pre-registration draft naming the arm |
| `issue-27-fields-contract` | 27 | decision | operator | before tag | open | yes | nothing | a dated entry with a test for each equivalence kept and each refused |
| `issue-28-claims-masks` | 28 | decision | operator | unstaged | open | no | nothing | a dated entry |
| `issue-29-simples-edges` | 29 | decision | operator | unstaged | open | yes | nothing | a dated entry citing the primary text for the Fator R comparison and the revenue above the limit; the T3 target sentence changed or declared kept |
| `issue-30-paper-choice` | 30 | decision | operator | before paper | open | no | nothing | a dated entry and /submission/paper_choice set in data/paper/paper_values.json |
| `issue-31-contract-header` | 31 | decision | operator | unstaged | open | no | nothing | the header edited under a dated entry |
| `issue-31-loss-profiles` | 31 | decision | operator | before tag | open | yes | nothing | a dated entry with the SELIC period and the audit probability stated with a source, or the convention line in CONTRACTS.md section 4; the citation strings and the registered value made to agree with it |
| `issue-31-zero-base` | 31 | engineering | session | unstaged | open | yes | nothing | the raise with a test, or a count taken at the freeze generation |
| `issue-32-excerpt-notes-and-registry-wording` | 32 | engineering | session | unstaged | open | yes | nothing | the corpus, the Planalto manifests and the archive index rebuilt from the raw caches after the builder change (L1); the four rules outside the transition whose citation names text no excerpt holds read against their excerpts, and the 2033 step of T6 and T7 citing the rule that states its base, with the RFB receipt rerun (what D119 left of L5) |
| `issue-32-legal-scope` | 32 | decision | operator | unstaged | open | yes | nothing | a dated entry for L2, L3 and L4 of docs/STATUTE_LEGAL_AUDIT.md; the RFB receipt path if rules/transition.py changes |
| `issue-4-simples-refusals` | 4 | engineering | session | unstaged | open | yes | nothing | a corpus source and a test for each refusal listed in issue 4; one official worked example on the 2027 annexes |
| `issue-5-cigarette-ipi-field` | 5 | engineering | session | unstaged | open | yes | nothing | the edit of rules/tables.py; a new data/manifests/rfb_diff_fuzz_receipt.json from make diff-fuzz-live; scripts/verify_ipi_tipi.py without its ASSUMED entry |
| `issue-6-tipi-acts` | 6 | engineering | session | unstaged | open | yes | nothing | ADE RFB 3/2025 and ADE RFB 1/2026 read by the builder; T1 samples Ex rows with descriptions that select them, or the benchmark says it will not |
| `issue-9-t1real-post-cutoff` | 9 | external | operator | unstaged | open | no | nothing | rulings with publication dates after a tested model's cutoff; T1-Real proposed as a hypothesis in a new pre-registration version |
| `review-adjudicator` | 1 | decision | operator | unstaged | open | yes | nothing | a dated entry naming the adjudication rule |
| `review-not-gated-report-rule` | 1 | decision | operator | unstaged | open | yes | nothing | a dated entry; data/manifests/review_dry_run.json limits_demonstrated holds what was observed |
| `review-reviewers-engaged` | 1 | external | operator | before tag | open | yes | nothing | two response files under data/review/, taken in by make review-import from kits built on the commit whose pack is current; how the operator records who each reviewer is |
| `review-t7-bound` | 1 | decision | operator | unstaged | open | no | nothing | a dated entry; data/manifests/review_pack/manifest.json error_bound_design shows the random part cannot give one under the registered value |
| `verifier-auth-context-residuals` | 22 | engineering | session | unstaged | open | yes | nothing | a refusal of both in src/contabench/frozen.py with a control for each, or the operator's entry that they stand |
| `verifier-planalto-other-sources` | 24 | engineering | session | unstaged | open | no | nothing | an archive or a pinned hash with a rebuild check for each source that is not a Planalto HTML page; a fetch date for the pages of data/tipi/tipi_rates.json |
| `verifier-regeneration-only-selfreference` | 21 | engineering | session | unstaged | open | no | nothing | the hardening of lane contabench-wave4/regeneration-only-selfreference-fix merged, or the mode removed |
| `verifier-reviewer-rule-behaviour-tests` | 1 | engineering | session | unstaged | open | no | nothing | a behaviour test each for the startswith kind, the truthy attestation and the dropped minimum reviewer count, and a planting record that shows each killed by it |
| `freeze:gold-review-bound` | 1 | evidence | reviewers | before tag | open | yes | `review-adjudicator`, `review-not-gated-report-rule`, `review-reviewers-engaged` | the adjudication file and the report of make review-score under data/review/; claim C-GOLD-REVIEW supported |
| `freeze:model-arm-summary-on-current-gold` | 14 | evidence | operator | before tag | open | yes | `issue-14-pilot-path` | a val_cal model-arm summary under results/llm_runs that make replay rebuilds |
| `freeze:prereg-one-claim-both-outcomes` |  | evidence | operator | before tag | open | yes | `issue-19-frame` | a dated entry in which an outside reader confirms no hypothesis is true by construction |
| `freeze:seed-commitment` |  | evidence | operator | before tag | open | yes | `freeze:seed-decision` | data/manifests/frozen_seed_commitment.json, if the seed is private |
| `issue-15-t2-post-d040` | 15 | evidence | reviewers | unstaged | open | no | `issue-14-pilot-path`, `review-reviewers-engaged` | a model run collected after D040; the review's statement on the T2 stake and on the step-down reading |
| `issue-18-h4-command` | 18 | engineering | session | unstaged | open | yes | `freeze:h4-reading-signed` | the command; its replay rule in CONTRACTS.md section 8 terms |
| `issue-21-iss-readings` | 21 | external | reviewers | unstaged | open | yes | `review-reviewers-engaged` | a corpus source or a reviewer's answer for the situs of subitem 4.22, the Simples provider without withholding, and the points D064 left open |
| `issue-22-probe-authorization` | 22 | decision | operator | before tag | open | yes | `freeze:seed-decision`, `issue-22-failed-probe-rule`, `issue-22-grant-label-rules`, `issue-22-prior-accesses`, `verifier-auth-context-residuals` | an entry carrying the authorization line for leak_probe, written by the operator after every gate that can move the engine is closed |
| `issue-26-floor-registration` | 26 | decision | operator | unstaged | open | no | `issue-26-number-channel` | a dated entry fixing the parameters docs/NUMBER_ONLY_POSITIONING.md lists; not needed under redesign_prompts |
| `issue-7-cst-questions` | 7 | external | reviewers | unstaged | open | yes | `review-reviewers-engaged` | an answer to each of Q1 to Q9 from the professional review or an official source, each recorded in DECISIONS.md; gold regenerated where an answer changes it |
| `verifier-ci-head-recorded` | 16 | evidence | session | unstaged | open | no | `issue-16-tag-commit-rule` | make ci-receipt-fetch SHA=<head> committed, green or not; make ci-head-check passing on the commit to be tagged |
| `freeze:leak-evidence-current` | 22 | evidence | operator | before tag | open | yes | `issue-13-regimes-rule`, `issue-17-t1-chain-level`, `issue-18-h4-command`, `issue-19-frame`, `issue-21-iss-readings`, `issue-21-t5-design`, `issue-22-probe-authorization`, `issue-23-schema-comment`, `issue-25-amount-type`, `issue-25-strict-provenance`, `issue-25-t1real-envelope`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-29-simples-edges`, `issue-31-loss-profiles`, `issue-31-zero-base`, `issue-32-excerpt-notes-and-registry-wording`, `issue-32-legal-scope`, `issue-4-simples-refusals`, `issue-5-cigarette-ipi-field`, `issue-6-tipi-acts`, `issue-7-cst-questions`, `verifier-auth-context-residuals` | a record of an authorized probe in data/manifests/leak_probe_access.json, made on the engine to be tagged, with no engine change after it |
| `freeze:prereg-not-a-draft` | 11 | evidence | operator | before tag | open | yes | `freeze:h4-reading-signed`, `freeze:prereg-one-claim-both-outcomes`, `freeze:seed-decision`, `issue-23-component-reading`, `issue-25-amount-type`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-31-loss-profiles` | PRE-REGISTRATION.md without the word draft, in the commit to be tagged |
| `freeze:rehearsal-decision` | 20 | evidence | operator | before tag | open | yes | `freeze:model-arm-summary-on-current-gold`, `issue-20-rehearsal-config` | the rehearsal summaries of at least two frontier models; the dated entry in the wording fixed in advance |
| `issue-25-named-defects-full-run` | 25 | evidence | session | before tag | open | yes | `issue-13-regimes-rule`, `issue-17-t1-chain-level`, `issue-18-h4-command`, `issue-19-frame`, `issue-21-iss-readings`, `issue-21-t5-design`, `issue-23-schema-comment`, `issue-25-amount-type`, `issue-25-strict-provenance`, `issue-25-t1real-envelope`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-29-simples-edges`, `issue-31-loss-profiles`, `issue-31-zero-base`, `issue-32-excerpt-notes-and-registry-wording`, `issue-32-legal-scope`, `issue-4-simples-refusals`, `issue-5-cigarette-ipi-field`, `issue-6-tipi-acts`, `issue-7-cst-questions`, `verifier-auth-context-residuals` | a full make named-defects run committed with gate_list_held_by_neutral_edits true and a neutral row for each defect file |
| `verifier-statute-report-fresh` | 21 | evidence | session | unstaged | open | no | `issue-13-regimes-rule`, `issue-17-t1-chain-level`, `issue-18-h4-command`, `issue-19-frame`, `issue-21-iss-readings`, `issue-21-t5-design`, `issue-23-schema-comment`, `issue-25-amount-type`, `issue-25-strict-provenance`, `issue-25-t1real-envelope`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-29-simples-edges`, `issue-31-loss-profiles`, `issue-31-zero-base`, `issue-32-excerpt-notes-and-registry-wording`, `issue-32-legal-scope`, `issue-4-simples-refusals`, `issue-5-cigarette-ipi-field`, `issue-6-tipi-acts`, `issue-7-cst-questions`, `verifier-auth-context-residuals` | a full make statute-mutants run on the tree to be tagged, committed; make statute-mutants-check exiting zero |
| `action:tag` | 11 | evidence | operator | before run | open | no | `freeze:gold-review-bound`, `freeze:h4-reading-signed`, `freeze:interval-coverage`, `freeze:leak-evidence-current`, `freeze:model-arm-summary-on-current-gold`, `freeze:prereg-not-a-draft`, `freeze:prereg-one-claim-both-outcomes`, `freeze:rehearsal-decision`, `freeze:seed-commitment`, `freeze:seed-decision`, `freeze:temporal-endpoint-ignores-date-blind-policies`, `issue-16-tag-commit-rule`, `issue-22-probe-authorization`, `issue-23-component-reading`, `issue-25-amount-type`, `issue-25-named-defects-full-run`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-31-loss-profiles`, `review-reviewers-engaged` | the tag prereg-v1, local and on origin |
| `issue-10-pilot-width` | 10 | evidence | operator | unstaged | open | no | `freeze:rehearsal-decision` | a val_cal run of at least one frontier model; a val_cal run of arm1a_rag, arm2_code_tool and arm3_neuro_symbolic; a model-arm run on a replicate other than first10 |
| `freeze:frozen-split-hashed` | 11 | evidence | operator | before run | open | no | `action:tag` | an entry that authorizes freeze_generation; hashes of the split in data/manifests/gold_hashes.json, keyed if the seed is private |
| `freeze:replay-admits-frozen-split` | 11 | evidence | session | before run | open | no | `action:tag` | test_frozen among REPLAYABLE_SPLITS of src/contabench/audit/replay.py |
| `freeze:outside-reproduction` | 11 | evidence | outside party | before paper | open | no | `freeze:frozen-split-hashed`, `freeze:replay-admits-frozen-split` | a report under data/reproductions/ that passed and is not a rehearsal |
| `issue-30-paper-sections` | 30 | engineering | session | before paper | open | no | `freeze:outside-reproduction`, `issue-30-paper-choice` | make paper-submission-check exiting zero, or each remaining failure named in the paper's limitations |
<!-- END GENERATED: closure-matrix -->
