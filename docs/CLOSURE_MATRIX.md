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
Gates: 93. Open and needed before the tag, directly or through a dependency: 50. Open with no open dependency: 54.

| Stage | open | closed | signed | waived |
|---|---|---|---|---|
| before tag | 20 | 5 | 0 | 0 |
| before run | 3 | 0 | 0 | 0 |
| before paper | 3 | 1 | 0 | 0 |
| unstaged | 53 | 8 | 0 | 0 |
| not blocking | 0 | 0 | 0 | 0 |

With inheritance: a gate that an earlier gate waits on binds at that gate's stage.

| Binding stage | open | closed | signed | waived |
|---|---|---|---|---|
| before tag | 50 | 7 | 0 | 0 |
| before run | 3 | 0 | 0 | 0 |
| before paper | 3 | 1 | 0 | 0 |
| unstaged | 23 | 6 | 0 | 0 |
| not blocking | 0 | 0 | 0 | 0 |

| Owner | open | closed | signed | waived |
|---|---|---|---|---|
| operator | 50 | 0 | 0 | 0 |
| owner | 1 | 0 | 0 | 0 |
| reviewers | 4 | 0 | 0 | 0 |
| outside party | 1 | 0 | 0 | 0 |
| session | 23 | 14 | 0 | 0 |

### What each action is refused on today

- `tag`: refused on 73 reasons (13 staged, 37 dependency, 23 unstaged); by owner: 47 operator, 1 owner, 4 reviewers, 21 session; workable now: 53.
- `leak_probe`: refused on 33 reasons (32 dependency, 1 authorization); by owner: 20 operator, 2 reviewers, 11 session; workable now: 25.
- `freeze_generation`: refused on 74 reasons (13 staged, 37 dependency, 23 unstaged, 1 authorization); by owner: 48 operator, 1 owner, 4 reviewers, 21 session; workable now: 53.
- `confirmatory_run`: refused on 77 reasons (15 staged, 38 dependency, 23 unstaged, 1 authorization); by owner: 50 operator, 1 owner, 4 reviewers, 22 session; workable now: 53.

### Order the dependencies allow, open gates only

0. `freeze:interval-coverage`, `freeze:seed-decision`, `freeze:temporal-endpoint-ignores-date-blind-policies`, `issue-12-history`, `issue-13-regimes-rule`, `issue-14-pilot-path`, `issue-16-ci-head-check-rule`, `issue-16-reattempt-rule`, `issue-16-tag-commit-rule`, `issue-17-t1-chain-level`, `issue-18-h4-operator-key`, `issue-19-frame`, `issue-2-anchor-a`, `issue-20-rehearsal-config`, `issue-21-mutant-report-policy`, `issue-21-t5-design`, `issue-22-failed-probe-rule`, `issue-22-grant-label-rules`, `issue-22-other-frozen-paths`, `issue-22-prior-accesses`, `issue-23-arm-name`, `issue-23-component-reading`, `issue-23-schema-comment`, `issue-24-live-recheck-procedure`, `issue-24-planalto-archive`, `issue-24-struck-ordinal-sign`, `issue-24-tipi-fetch-date`, `issue-25-adversarial-only-catch`, `issue-25-flagged-token-rule`, `issue-25-strict-json-rehearsal`, `issue-25-strict-provenance`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-28-claims-masks`, `issue-29-simples-edges`, `issue-30-paper-choice`, `issue-31-loss-profiles`, `issue-32-l1-struck-notes`, `issue-32-l4-personal-consumption-credit`, `issue-32-l5-registry-wording`, `issue-32-legal-scope`, `issue-4-simples-refusals`, `issue-5-cigarette-ipi-field`, `issue-6-tipi-acts`, `issue-9-t1real-post-cutoff`, `review-adjudicator`, `review-minimum-files-rule`, `review-not-gated-report-rule`, `review-reviewers-engaged`, `review-t7-bound`, `verifier5-n1-suite-in-export`, `verifier5-n2-gate-lists-known-gap`, `verifier5-n4-zero-base-on-frozen`, `verifier5-n8-regeneration-only-real-run`
1. `freeze:gold-review-bound`, `freeze:h4-reading-signed`, `freeze:model-arm-summary-on-current-gold`, `freeze:prereg-one-claim-both-outcomes`, `freeze:seed-commitment`, `issue-15-t2-post-d040`, `issue-21-iss-readings`, `issue-22-probe-authorization`, `issue-25-amount-type`, `issue-25-t1real-envelope`, `issue-26-floor-registration`, `issue-7-cst-questions`, `verifier-ci-head-recorded`
2. `freeze:prereg-not-a-draft`, `freeze:rehearsal-decision`, `issue-18-h4-command`
3. `freeze:leak-evidence-current`, `issue-10-pilot-width`, `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`
4. `action:tag`
5. `freeze:frozen-split-hashed`, `freeze:replay-admits-frozen-split`
6. `freeze:outside-reproduction`
7. `issue-30-paper-sections`

### Every gate

| Gate | Issue | Kind | Owner | Stage | State | Needed before tag | Waits on | Evidence still missing |
|---|---|---|---|---|---|---|---|---|
| `freeze:claims-gate-catches-planted-numbers` |  | evidence | session | before tag | closed | yes | nothing | none |
| `freeze:interval-coverage` |  | evidence | operator | before tag | open | yes | nothing | every planted coverage cell of data/manifests/confirmatory_planted_effects.json inside the bounds, or a dated entry that changes the interval or the bounds |
| `freeze:lockfile-and-ci` |  | evidence | session | before tag | closed | yes | nothing | none |
| `freeze:no-frozen-answer-in-tree` |  | evidence | session | before tag | closed | yes | nothing | none |
| `freeze:paper-sources-gated` |  | evidence | session | before paper | closed | no | nothing | none |
| `freeze:replay-receipt` |  | evidence | session | before tag | closed | yes | nothing | none |
| `freeze:rfb-receipt` |  | evidence | session | before tag | closed | yes | nothing | none |
| `freeze:seed-decision` | 22 | evidence | operator | before tag | open | yes | nothing | a dated entry: the published seed is kept, or a private one is committed |
| `freeze:temporal-endpoint-ignores-date-blind-policies` |  | evidence | session | before tag | open | yes | nothing | claim C-ENDPOINT-DIRECTIONAL supported in data/claims/claims.json |
| `issue-12-history` | 12 | decision | operator | unstaged | open | no | nothing | a dated entry |
| `issue-13-regimes-rule` | 13 | engineering | session | before tag (inherited) | open | yes | nothing | registry rules and corpus text for the IPI rate and the single-phase, substitution and zero-rate regimes, or their declaration in CONTRACTS.md; a source or a convention line for the IBS proportion of 2029 to 2032 |
| `issue-14-pilot-path` | 14 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry; under recollect: the unit, the provider, the quota, the budget and the approval, then make recollection-gate DECISION=<entry> passing |
| `issue-16-ci-head-check-rule` | 16 | decision | operator | unstaged | open | no | nothing | a dated entry |
| `issue-16-reattempt-rule` | 16 | decision | operator | unstaged | open | no | nothing | a dated entry |
| `issue-16-tag-commit-rule` | 16 | decision | operator | before tag | open | yes | nothing | a dated entry |
| `issue-17-t1-chain-level` | 17 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry; under fix_entity the concentrated rates from their statutes |
| `issue-18-h4-operator-key` | 18 | evidence | operator | before tag (inherited) | open | yes | nothing | a key in data/manifests/h4_operator_key.json, enrolled in a dated entry; make h4-signoff-anchor-check (network, run by a person at the tag) finding that key listed |
| `issue-19-frame` | 19 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry; under unify_frame every input hash moves and the G-b evidence needs an authorized probe; under keep_frame the pre-registration draft says so; dev against val_cal gated, or G-b's scope stated to exclude it; the held-out measurement of test_frozen in the freeze procedure |
| `issue-2-anchor-a` | 2 | decision | operator | unstaged | open | no | nothing | real items with source and licence under data/anchor/, or the draft without H6 |
| `issue-20-rehearsal-config` | 20 | decision | operator | before tag (inherited) | open | yes | nothing | at least two frontier models with prices and a budget in data/rehearsal/wave2_config.json; approved Portuguese wording for C1, C2, C3, the component system prompt and the S0 second turn; a transport that sends a second turn, its rows passing audit_rehearsal_rows |
| `issue-21-mutant-report-policy` | 21 | decision | owner | unstaged | open | no | nothing | a dated entry: how far behind a report may be, or a run cheap enough to gate |
| `issue-21-t5-design` | 21 | engineering | session | before tag (inherited) | open | yes | nothing | T5 items for the three defect codes that never occur, or their removal; a copy-vISS floor arm beside the others |
| `issue-22-failed-probe-rule` | 22 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry |
| `issue-22-grant-label-rules` | 22 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry; the render evidence behind D107 is four texts from one endpoint; the entry says whether that is enough |
| `issue-22-other-frozen-paths` | 22 | engineering | session | unstaged | open | no | nothing | a decision entry or a guard for eval-t1-real --split test_frozen; the same for the T1 grid of tests/test_tipi_ipi_check.py |
| `issue-22-prior-accesses` | 22 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry |
| `issue-23-arm-name` | 23 | decision | operator | unstaged | open | no | nothing | a dated entry that regenerates the arm manifest |
| `issue-23-component-reading` | 23 | decision | operator | before tag | open | yes | nothing | the pre-registration draft edited under a dated entry |
| `issue-23-schema-comment` | 23 | engineering | session | before tag (inherited) | open | yes | nothing | the corrected comment in src/contabench/schema.py; a new RFB receipt from make diff-fuzz-live, since the edit invalidates the committed one |
| `issue-24-live-recheck-procedure` | 24 | decision | operator | unstaged | open | no | nothing | a dated entry; make source-archive-live named in the procedure; its committed recheck is one run |
| `issue-24-planalto-archive` | 24 | decision | operator | unstaged | open | no | nothing | a dated entry; the entry names both archives; committing the PDF, Word and spreadsheet files beside the extractions is a separate choice of the same entry (issue 24 still open (9)) |
| `issue-24-struck-ordinal-sign` | 24 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry; under keep_sign the change to scripts/statute_text.py, the corpus and every excerpt hash it moves rebuilt |
| `issue-24-tipi-fetch-date` | 24 | engineering | session | unstaged | open | no | nothing | a fetch date for the pages of data/tipi/tipi_rates.json, written by its builder |
| `issue-25-adversarial-only-catch` | 25 | decision | operator | unstaged | open | no | nothing | a dated entry |
| `issue-25-flagged-token-rule` | 25 | decision | operator | unstaged | open | no | nothing | a dated entry stating whether a flagged run is admitted |
| `issue-25-strict-json-rehearsal` | 25 | evidence | session | before tag (inherited) | open | yes | nothing | data/manifests/strict_json_migration_rehearsal.json from make strict-json-rehearsal (one long process), with make strict-json-rehearsal-check exiting zero |
| `issue-25-strict-provenance` | 25 | engineering | session | before tag (inherited) | open | yes | nothing | the requirement in the audit and a test that a scripted row under a model's name is refused |
| `issue-26-number-channel` | 26 | decision | operator | before tag | open | yes | nothing | a dated entry; under redesign_prompts the hashes that moved and the audit's same-number counts at the number-blind level; under keep_and_register the pre-registration draft naming the arm; under redesign_prompts an acceptance rule chosen with its false-alarm rate in view: the wording of D098 E1 held on none of the keys D115 tried (docs/NUMBER_CHANNEL_REDESIGN.md) |
| `issue-27-fields-contract` | 27 | decision | operator | before tag | open | yes | nothing | a dated entry with a test for each equivalence kept and each refused |
| `issue-28-claims-masks` | 28 | decision | operator | unstaged | open | no | nothing | a dated entry |
| `issue-29-simples-edges` | 29 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry citing the primary text for the Fator R comparison and the revenue above the limit; the T3 target sentence changed or declared kept |
| `issue-30-paper-choice` | 30 | decision | operator | before paper | open | no | nothing | a dated entry and /submission/paper_choice set in data/paper/paper_values.json; the entry carries the recording line scripts/paper_choice.py reads; make paper-choice-check |
| `issue-31-contract-header` | 31 | engineering | session | unstaged | closed | no | nothing | none |
| `issue-31-loss-profiles` | 31 | decision | operator | before tag | open | yes | nothing | a dated entry with the SELIC period and the audit probability stated with a source, or the convention line in CONTRACTS.md section 4; the citation strings and the registered value made to agree with it; an answer to each of (1) to (6) of issue 31 as D110 lists them, with make loss-profile-derivation rerun |
| `issue-31-zero-base` | 31 | engineering | session | before tag (inherited) | closed | yes | nothing | none |
| `issue-32-l1-struck-notes` | 32 | engineering | session | before tag (inherited) | open | yes | nothing | a reviewer's or the operator's confirmation that leaving out the note of a struck wording is the right reading (D116 left the removal to them; D130 made it as a reversible engineering change from the committed archives) |
| `issue-32-l4-personal-consumption-credit` | 32 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry; under cite_source the rule and its excerpt in the corpus and the proof step that cites it; under send_to_review the item ids in the reviewers' kit and their answer (issue 1); gold regenerated if the answer moves it |
| `issue-32-l5-registry-wording` | 32 | engineering | session | before tag (inherited) | open | yes | nothing | the four rules outside the transition whose citation names text no excerpt holds read against their excerpts, and the 2033 step of T6 and T7 citing the rule that states its base, with the RFB receipt rerun (what D131 left of L5) |
| `issue-32-legal-scope` | 32 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry for L2 and L3 of docs/STATUTE_LEGAL_AUDIT.md; the RFB receipt path if rules/transition.py changes |
| `issue-4-simples-refusals` | 4 | engineering | session | before tag (inherited) | open | yes | nothing | a corpus source and a test for each refusal listed in issue 4; one official worked example on the 2027 annexes |
| `issue-5-cigarette-ipi-field` | 5 | engineering | session | before tag (inherited) | open | yes | nothing | the edit of rules/tables.py; a new data/manifests/rfb_diff_fuzz_receipt.json from make diff-fuzz-live; scripts/verify_ipi_tipi.py without its ASSUMED entry |
| `issue-6-tipi-acts` | 6 | engineering | session | before tag (inherited) | open | yes | nothing | ADE RFB 3/2025 and ADE RFB 1/2026 read by the builder; T1 samples Ex rows with descriptions that select them, or the benchmark says it will not |
| `issue-9-t1real-post-cutoff` | 9 | external | operator | unstaged | open | no | nothing | rulings with publication dates after a tested model's cutoff; T1-Real proposed as a hypothesis in a new pre-registration version |
| `review-adjudicator` | 1 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry naming the adjudication rule |
| `review-minimum-files-rule` | 1 | decision | operator | unstaged | open | no | nothing | a dated entry; under refuse_below_minimum the change to the scorer with a test |
| `review-not-gated-report-rule` | 1 | decision | operator | before tag (inherited) | open | yes | nothing | a dated entry; data/manifests/review_dry_run.json limits_demonstrated holds what was observed |
| `review-reviewers-engaged` | 1 | external | operator | before tag | open | yes | nothing | two response files under data/review/, taken in by make review-import from kits built on the commit whose pack is current; how the operator records who each reviewer is |
| `review-t7-bound` | 1 | decision | operator | unstaged | open | no | nothing | a dated entry; data/manifests/review_pack/manifest.json error_bound_design shows the random part cannot give one under the registered value |
| `verifier-auth-context-residuals` | 22 | engineering | session | before tag (inherited) | closed | yes | nothing | none |
| `verifier-planalto-other-sources` | 24 | engineering | session | unstaged | closed | no | nothing | none |
| `verifier-regeneration-only-selfreference` | 21 | engineering | session | unstaged | closed | no | nothing | none |
| `verifier-reviewer-rule-behaviour-tests` | 1 | engineering | session | unstaged | closed | no | nothing | none |
| `verifier5-n1-suite-in-export` | 25 | engineering | session | before tag (inherited) | open | yes | nothing | the named test passing in a git archive export of the tree: by a change to the test, to how scripts/strict_json_migration.py tells a scratch copy, or to the copy scripts/named_defects.py makes, in a dated entry that says which |
| `verifier5-n10-wave5-head-run-recorded` | 16 | evidence | session | unstaged | closed | no | nothing | none |
| `verifier5-n2-gate-lists-known-gap` | 25 | engineering | session | before tag (inherited) | open | yes | nothing | the neutral rows of a full run on this tree failing exactly the listed gates of both kinds; placement or exclusion evidence for byte-comparison tests added or changed after 98fff1a |
| `verifier5-n3-red-lane-head-observed` | 16 | evidence | session | unstaged | closed | no | nothing | none |
| `verifier5-n4-zero-base-on-frozen` | 31 | evidence | session | unstaged | open | no | nothing | a generator refusal or a test that no generated item of any split can carry a transaction value of zero or less (dev and val_cal are held by a test), or a count recorded at the freeze generation; the integration record saying that D110 changed scoring behaviour and not only the fingerprint |
| `verifier5-n8-regeneration-only-real-run` | 21 | evidence | session | unstaged | open | no | nothing | a recheck run of scripts/statute_mutants.py --regeneration-only on a mutant that a full run lists under killed_only_by_regeneration_gate; the committed report lists none, so no such run can be made today and the gate leaves the matrix only by the operator's line or by a later report that lists one |
| `freeze:gold-review-bound` | 1 | evidence | reviewers | before tag | open | yes | `review-adjudicator`, `review-not-gated-report-rule`, `review-reviewers-engaged` | the adjudication file and the report of make review-score under data/review/; claim C-GOLD-REVIEW supported |
| `freeze:h4-reading-signed` | 18 | evidence | operator | before tag | open | yes | `issue-18-h4-operator-key` | a signing line for the H4 reading in a dated entry and a record that make h4-signoff-check passes; the operator's SSH signature of the record under the enrolled key, and a disposition of the control (D109) |
| `freeze:model-arm-summary-on-current-gold` | 14 | evidence | operator | before tag | open | yes | `issue-14-pilot-path` | a val_cal model-arm summary under results/llm_runs that make replay rebuilds |
| `freeze:prereg-one-claim-both-outcomes` |  | evidence | operator | before tag | open | yes | `issue-19-frame` | a dated entry in which an outside reader confirms no hypothesis is true by construction |
| `freeze:seed-commitment` |  | evidence | operator | before tag | open | yes | `freeze:seed-decision` | data/manifests/frozen_seed_commitment.json, if the seed is private |
| `issue-15-t2-post-d040` | 15 | evidence | reviewers | unstaged | open | no | `issue-14-pilot-path`, `review-reviewers-engaged` | a model run collected after D040; the review's statement on the T2 stake and on the step-down reading |
| `issue-21-iss-readings` | 21 | external | reviewers | before tag (inherited) | open | yes | `review-reviewers-engaged` | a corpus source or a reviewer's answer for the situs of subitem 4.22, the Simples provider without withholding, and the points D064 left open |
| `issue-22-probe-authorization` | 22 | decision | operator | before tag | open | yes | `freeze:seed-decision`, `issue-22-failed-probe-rule`, `issue-22-grant-label-rules`, `issue-22-prior-accesses` | an entry carrying the authorization line for leak_probe, written by the operator after every gate that can move the engine is closed |
| `issue-25-amount-type` | 25 | decision | operator | before tag | open | yes | `issue-25-strict-json-rehearsal` | the signature record of D113 (data/manifests/strict_json_signoff.json) signed with /choices/amount_type one of: any_json_number, number_without_exponent, string_only; make strict-json-signoff-check passing; a closure signing line does not close this gate; the rehearsal dependency is this lane's reading: the signature gate refuses a choice that moves a parser until a rehearsal is committed, and does not refuse one that keeps the tree's parsers; a dated entry; under a policy other than the tree's, the parser change and its effect on the withdrawn rows |
| `issue-25-t1real-envelope` | 25 | decision | operator | before tag (inherited) | open | yes | `issue-25-strict-json-rehearsal` | the signature record of D113 (data/manifests/strict_json_signoff.json) signed with /choices/t1_real_envelope one of: first_to_last_brace, opening_object, arms_envelope, bare_object; make strict-json-signoff-check passing; a closure signing line does not close this gate; the rehearsal dependency is this lane's reading: the signature gate refuses a choice that moves a parser until a rehearsal is committed, and does not refuse one that keeps the tree's parsers; a dated entry; a policy other than the tree's moves committed T1-Real results |
| `issue-26-floor-registration` | 26 | decision | operator | unstaged | open | no | `issue-26-number-channel` | a dated entry fixing the parameters docs/NUMBER_ONLY_POSITIONING.md lists; not needed under redesign_prompts |
| `issue-7-cst-questions` | 7 | external | reviewers | before tag (inherited) | open | yes | `review-reviewers-engaged` | an answer to each of Q1 to Q9 from the professional review or an official source, each recorded in DECISIONS.md; gold regenerated where an answer changes it |
| `verifier-ci-head-recorded` | 16 | evidence | session | unstaged | open | no | `issue-16-tag-commit-rule` | make ci-receipt-fetch SHA=<head> committed, green or not; make ci-head-check passing on the commit to be tagged |
| `freeze:prereg-not-a-draft` | 11 | evidence | operator | before tag | open | yes | `freeze:h4-reading-signed`, `freeze:prereg-one-claim-both-outcomes`, `freeze:seed-decision`, `issue-23-component-reading`, `issue-25-amount-type`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-31-loss-profiles` | PRE-REGISTRATION.md without the word draft, in the commit to be tagged |
| `freeze:rehearsal-decision` | 20 | evidence | operator | before tag | open | yes | `freeze:model-arm-summary-on-current-gold`, `issue-20-rehearsal-config` | the rehearsal summaries of at least two frontier models; the dated entry in the wording fixed in advance |
| `issue-18-h4-command` | 18 | engineering | session | before tag (inherited) | open | yes | `freeze:h4-reading-signed` | the command; its replay rule in CONTRACTS.md section 8 terms |
| `freeze:leak-evidence-current` | 22 | evidence | operator | before tag | open | yes | `issue-13-regimes-rule`, `issue-17-t1-chain-level`, `issue-18-h4-command`, `issue-19-frame`, `issue-21-iss-readings`, `issue-21-t5-design`, `issue-22-probe-authorization`, `issue-23-schema-comment`, `issue-24-struck-ordinal-sign`, `issue-25-amount-type`, `issue-25-strict-provenance`, `issue-25-t1real-envelope`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-29-simples-edges`, `issue-31-loss-profiles`, `issue-32-l1-struck-notes`, `issue-32-l4-personal-consumption-credit`, `issue-32-l5-registry-wording`, `issue-32-legal-scope`, `issue-4-simples-refusals`, `issue-5-cigarette-ipi-field`, `issue-6-tipi-acts`, `issue-7-cst-questions` | a record of an authorized probe in data/manifests/leak_probe_access.json, made on the engine to be tagged, with no engine change after it |
| `issue-10-pilot-width` | 10 | evidence | operator | unstaged | open | no | `freeze:rehearsal-decision` | a val_cal run of at least one frontier model; a val_cal run of arm1a_rag, arm2_code_tool and arm3_neuro_symbolic; a model-arm run on a replicate other than first10 |
| `issue-25-named-defects-full-run` | 25 | evidence | session | before tag | open | yes | `issue-13-regimes-rule`, `issue-17-t1-chain-level`, `issue-18-h4-command`, `issue-19-frame`, `issue-21-iss-readings`, `issue-21-t5-design`, `issue-23-schema-comment`, `issue-24-struck-ordinal-sign`, `issue-25-amount-type`, `issue-25-strict-provenance`, `issue-25-t1real-envelope`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-29-simples-edges`, `issue-31-loss-profiles`, `issue-32-l1-struck-notes`, `issue-32-l4-personal-consumption-credit`, `issue-32-l5-registry-wording`, `issue-32-legal-scope`, `issue-4-simples-refusals`, `issue-5-cigarette-ipi-field`, `issue-6-tipi-acts`, `issue-7-cst-questions`, `verifier5-n1-suite-in-export`, `verifier5-n2-gate-lists-known-gap` | a full make named-defects run of the unpatched script on the tree to be tagged, committed with gate_list_held_by_neutral_edits true and a neutral row for each defect file; data/manifests/named_defects_run.json from make named-defects-record, with make named-defects-check exiting zero |
| `verifier-statute-report-fresh` | 21 | evidence | session | unstaged | open | no | `issue-13-regimes-rule`, `issue-17-t1-chain-level`, `issue-18-h4-command`, `issue-19-frame`, `issue-21-iss-readings`, `issue-21-t5-design`, `issue-23-schema-comment`, `issue-24-struck-ordinal-sign`, `issue-25-amount-type`, `issue-25-strict-provenance`, `issue-25-t1real-envelope`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-29-simples-edges`, `issue-31-loss-profiles`, `issue-32-l1-struck-notes`, `issue-32-l4-personal-consumption-credit`, `issue-32-l5-registry-wording`, `issue-32-legal-scope`, `issue-4-simples-refusals`, `issue-5-cigarette-ipi-field`, `issue-6-tipi-acts`, `issue-7-cst-questions` | a full make statute-mutants run on the tree to be tagged, committed; make statute-mutants-check exiting zero |
| `action:tag` | 11 | evidence | operator | before run | open | no | `freeze:gold-review-bound`, `freeze:h4-reading-signed`, `freeze:interval-coverage`, `freeze:leak-evidence-current`, `freeze:model-arm-summary-on-current-gold`, `freeze:prereg-not-a-draft`, `freeze:prereg-one-claim-both-outcomes`, `freeze:rehearsal-decision`, `freeze:seed-commitment`, `freeze:seed-decision`, `freeze:temporal-endpoint-ignores-date-blind-policies`, `issue-16-tag-commit-rule`, `issue-22-probe-authorization`, `issue-23-component-reading`, `issue-25-amount-type`, `issue-25-named-defects-full-run`, `issue-26-number-channel`, `issue-27-fields-contract`, `issue-31-loss-profiles`, `review-reviewers-engaged` | the tag prereg-v1, local and on origin |
| `freeze:frozen-split-hashed` | 11 | evidence | operator | before run | open | no | `action:tag` | an entry that authorizes freeze_generation; hashes of the split in data/manifests/gold_hashes.json, keyed if the seed is private |
| `freeze:replay-admits-frozen-split` | 11 | evidence | session | before run | open | no | `action:tag` | test_frozen among REPLAYABLE_SPLITS of src/contabench/audit/replay.py |
| `freeze:outside-reproduction` | 11 | evidence | outside party | before paper | open | no | `freeze:frozen-split-hashed`, `freeze:replay-admits-frozen-split` | a report under data/reproductions/ that passed and is not a rehearsal |
| `issue-30-paper-sections` | 30 | engineering | session | before paper | open | no | `freeze:outside-reproduction`, `issue-30-paper-choice` | make paper-submission-check exiting zero, or each remaining failure named in the paper's limitations |

### Closed gates, and what each probe does not check

| Gate | Issue | What the probe read | Not checked by the probe |
|---|---|---|---|
| `freeze:claims-gate-catches-planted-numbers` |  | freeze item claims-gate-catches-planted-numbers: pass | nothing stated |
| `freeze:lockfile-and-ci` |  | freeze item lockfile-and-ci: pass | nothing stated |
| `freeze:no-frozen-answer-in-tree` |  | freeze item no-frozen-answer-in-tree: pass | nothing stated |
| `freeze:paper-sources-gated` |  | freeze item paper-sources-gated: pass | nothing stated |
| `freeze:replay-receipt` |  | freeze item replay-receipt: pass | nothing stated |
| `freeze:rfb-receipt` |  | freeze item rfb-receipt: pass | nothing stated |
| `issue-31-contract-header` | 31 | CONTRACTS.md has 'Nothing here is frozen yet: the tag `prereg-v1` does not exist.' | that the operator accepts the wording D110 gave the first lines, and the title, which still carries a version number that D110 says names the draft |
| `issue-31-zero-base` | 31 | src/contabench/eval/loss.py has 'def positive_base_brl('; CONTRACTS.md has 'D110' | that every scoring path calls it, and what a value of zero or less would do on test_frozen, where the behaviour changed from a cost of nothing to a refusal (gate verifier5-n4-zero-base-on-frozen) |
| `verifier-auth-context-residuals` | 22 | data/manifests/frozen_guard_controls.json /all_held = true; CONTRACTS.md has 'D107'; tests/test_frozen_authorization_inline_context.py has 'def test_closed_spans_single_dollars_and_text_below_the_line_bar_nothing(' | that the reader refuses both contexts: tests/test_frozen_authorization_inline_context.py does that inside make test. The render evidence behind D107 is four texts from one endpoint (finding N8) |
| `verifier-planalto-other-sources` | 24 | data/manifests/source_archive.json /sources has 15 entries; 15 files match data/source_archive/*/* | that every excerpt is cut again from the archive (make source-archive-check and tests/test_source_archive.py do that), that an extracted text is what its PDF or Word file holds (shown only where the raw cache and the recorded tool are), and that a file is what its publisher serves (one live run) |
| `verifier-regeneration-only-selfreference` | 21 | scripts/statute_mutants.py has 'def regeneration_only_refusal(' | that the refusal is complete: a test that builds the recheck file's name from parts is not found (D106 limit 4), and the mode has never run on a real mutant (gate verifier5-n8-regeneration-only-real-run) |
| `verifier-reviewer-rule-behaviour-tests` | 1 | data/manifests/review_kind_plantings.json /plantings has 25 entries; data/manifests/review_kind_plantings.json /verifier_wave4_plantings has 3 entries; data/manifests/review_kind_plantings.json /copy_passes_before_any_planting = true; data/manifests/review_kind_plantings.json /caught_by_neither has 0 entries; data/manifests/review_kind_plantings.json /caught_by_neither_and_not_declared_equivalent has 0 entries | that each test states its rule rightly, and that the record is of this tree: tests/test_review_reviewer_kind.py holds the record to the tree inside make test, this probe does not |
| `verifier5-n10-wave5-head-run-recorded` | 16 | 1 rows of data/manifests/ci_receipt.json /observations have commit starting 4bd99c1 | what the run concluded: the verifier read success once from the public page, unauthenticated |
| `verifier5-n3-red-lane-head-observed` | 16 | 1 rows of data/manifests/ci_receipt.json /observations have commit starting 60d2bcd | that no other merged commit of wave 5 failed a hosted run and is unrecorded |

### Findings of the wave-5 verifier report and the gates that carry them

The report is not in the tree; its SHA-256 is `c5050e568a6d4136ef6f234681150fb5cd3fd3e2c1181502981078aa9ab56d1c` and it read commit `4bd99c1`. The wording below is this file's, not the report's.

| Finding | What | Gates | Open among them |
|---|---|---|---|
| N1 | make named-defects stops at its baseline: one test fails in a copy of the tree without .git | `verifier5-n1-suite-in-export` | 1 of 1 |
| N2 | no full named-defect run of the head; the count besides the gates rests on gate lists known to miss a gate | `issue-25-named-defects-full-run`, `verifier5-n2-gate-lists-known-gap` | 2 of 2 |
| N3 | a merged lane head that failed hosted CI is a ledger row only | `verifier5-n3-red-lane-head-observed` | 0 of 1 |
| N4 | D110 changed scoring behaviour: a transaction value of zero or less raises | `issue-31-zero-base`, `verifier5-n4-zero-base-on-frozen` | 1 of 2 |
| N5 | the strict-parsing rehearsal never completed | `issue-25-strict-json-rehearsal` | 1 of 1 |
| N6 | five legal and source findings, none corrected | `issue-32-legal-scope`, `issue-32-l4-personal-consumption-credit`, `issue-32-l1-struck-notes`, `issue-32-l5-registry-wording` | 4 of 4 |
| N7 | the integrator ran the full validation on the commit before the head; the verifier ran it on the head | `verifier-ci-head-recorded`, `issue-16-tag-commit-rule` | 2 of 2 |
| N8 | not evidence yet: no real regeneration-only run, render evidence from one endpoint, one live recheck of the source archive | `verifier5-n8-regeneration-only-real-run`, `issue-22-grant-label-rules`, `issue-24-live-recheck-procedure` | 3 of 3 |
| N9 | every operator decision is open; no professional review, answers pending, no tag, stale G-b evidence | `issue-30-paper-choice`, `freeze:h4-reading-signed`, `issue-18-h4-operator-key`, `issue-31-loss-profiles`, `issue-25-amount-type`, `issue-25-t1real-envelope`, `issue-26-number-channel`, `issue-24-planalto-archive`, `freeze:leak-evidence-current`, `review-reviewers-engaged`, `freeze:model-arm-summary-on-current-gold`, `freeze:prereg-not-a-draft` | 12 of 12 |
| N10 | the hosted run of the wave-5 head is not recorded in the tree (not numbered in the report: section 2 row Hosted CI, section 3 row 8) | `verifier5-n10-wave5-head-run-recorded` | 0 of 1 |

### Entries D103 to D238 and the gates that carry what each left open

| Entry | Gates | Open among them |
|---|---|---|
| D103 | `issue-16-reattempt-rule`, `verifier-ci-head-recorded` | 2 of 2 |
| D104 | `verifier5-n3-red-lane-head-observed`, `issue-24-struck-ordinal-sign` | 1 of 2 |
| D105 | `verifier-statute-report-fresh`, `issue-21-mutant-report-policy` | 2 of 2 |
| D106 | `verifier-regeneration-only-selfreference`, `verifier5-n8-regeneration-only-real-run` | 1 of 2 |
| D107 | `verifier-auth-context-residuals`, `issue-22-grant-label-rules` | 1 of 2 |
| D108 | `issue-30-paper-choice` | 1 of 1 |
| D109 | `freeze:h4-reading-signed`, `issue-18-h4-operator-key` | 2 of 2 |
| D110 | `issue-31-loss-profiles`, `issue-31-zero-base`, `issue-31-contract-header`, `verifier5-n4-zero-base-on-frozen` | 2 of 4 |
| D111 | `verifier-reviewer-rule-behaviour-tests`, `review-minimum-files-rule` | 1 of 2 |
| D112 | `issue-25-named-defects-full-run`, `verifier5-n1-suite-in-export`, `verifier5-n2-gate-lists-known-gap` | 3 of 3 |
| D113 | `issue-25-strict-json-rehearsal`, `issue-25-amount-type`, `issue-25-t1real-envelope` | 3 of 3 |
| D114 | `verifier-planalto-other-sources`, `issue-24-planalto-archive`, `issue-24-live-recheck-procedure`, `issue-24-tipi-fetch-date` | 3 of 4 |
| D115 | `issue-26-number-channel`, `issue-26-floor-registration` | 2 of 2 |
| D116 | `issue-32-legal-scope`, `issue-32-l4-personal-consumption-credit`, `issue-32-l1-struck-notes`, `issue-32-l5-registry-wording` | 4 of 4 |
| D117 | none: the entry adds this matrix and closes, signs, waives and stages nothing; its staging rule, dependencies and owners are the lane's reading and the operator's to change, as docs/CLOSURE_MATRIX.md says | 0 of 0 |
| D118 | `verifier5-n10-wave5-head-run-recorded`, `issue-25-named-defects-full-run`, `issue-25-strict-json-rehearsal` | 2 of 3 |
| D119 | `issue-25-strict-json-rehearsal` | 1 of 1 |
| D120 | `verifier5-n1-suite-in-export`, `issue-25-named-defects-full-run` | 2 of 2 |
| D121 | `verifier5-n3-red-lane-head-observed`, `issue-25-amount-type`, `issue-25-t1real-envelope` | 2 of 3 |
| D122 | `verifier5-n10-wave5-head-run-recorded`, `verifier-ci-head-recorded` | 1 of 2 |
| D123 | `issue-25-named-defects-full-run`, `verifier5-n2-gate-lists-known-gap` | 2 of 2 |
| D124 | `verifier5-n8-regeneration-only-real-run` | 1 of 1 |
| D125 | `review-minimum-files-rule` | 1 of 1 |
| D126 | `issue-25-amount-type`, `issue-25-t1real-envelope` | 2 of 2 |
| D127 | `issue-31-loss-profiles` | 1 of 1 |
| D128 | `issue-32-legal-scope` | 1 of 1 |
| D129 | `issue-32-l4-personal-consumption-credit` | 1 of 1 |
| D130 | `issue-32-l1-struck-notes` | 1 of 1 |
| D131 | `issue-32-l5-registry-wording` | 1 of 1 |
| D132 | none: the entry updates this matrix for the wave-5 verifier report and closes by probe only what committed files show; it signs, waives and stages nothing, and its owners, order and staging are the lane's reading and the operator's to change | 0 of 0 |
| D133 | `issue-30-paper-choice` | 1 of 1 |
| D134 | `issue-25-named-defects-full-run`, `issue-25-strict-json-rehearsal`, `verifier-ci-head-recorded` | 3 of 3 |
| D135 | `issue-25-strict-json-rehearsal` | 1 of 1 |
| D136 | `issue-25-named-defects-full-run`, `verifier-ci-head-recorded` | 2 of 2 |
| D137 | `issue-25-strict-json-rehearsal`, `issue-25-named-defects-full-run`, `verifier-ci-head-recorded` | 3 of 3 |
| D138 | `verifier-ci-head-recorded` | 1 of 1 |
| D139 | `verifier-statute-report-fresh`, `issue-21-mutant-report-policy` | 2 of 2 |
| D140 | `issue-25-named-defects-full-run`, `verifier5-n2-gate-lists-known-gap` | 2 of 2 |
| D141 | `issue-25-named-defects-full-run` | 1 of 1 |
| D142 | `issue-25-named-defects-full-run` | 1 of 1 |
| D143 | `verifier5-n3-red-lane-head-observed` | 0 of 1 |
| D144 | `issue-16-ci-head-check-rule`, `verifier-ci-head-recorded` | 2 of 2 |
| D145 | none: the entry narrows this matrix's own signing reader and adds refusal controls; it closes, signs, waives and stages nothing. It was listed under own_entries on its lane, where it lay after the ingested range; at integration it is inside the range (D155). The two withdrawal gaps it names in readers it did not change are in ISSUES.md issue 11 | 0 of 0 |
| D146 | none: the entry adds a generated index of which tree each entry was written on and a check that no entry changed after it arrived; it edits no entry, moves no hash, and signs, waives and stages nothing | 0 of 0 |
| D147 | none: the entry adds a hand-kept map of generated files, an audit of which check fails at which commit and planted controls; none of it is a step of validate, and it closes, signs, waives and stages nothing. The lane left the entry out of this spec and it is ingested at integration (D155) | 0 of 0 |
| D148 | `review-adjudicator` | 1 of 1 |
| D149 | `issue-31-loss-profiles` | 1 of 1 |
| D150 | `issue-25-amount-type`, `issue-25-t1real-envelope`, `issue-25-strict-json-rehearsal` | 3 of 3 |
| D151 | `issue-32-legal-scope`, `issue-32-l4-personal-consumption-credit` | 2 of 2 |
| D152 | `issue-22-prior-accesses`, `issue-22-failed-probe-rule`, `issue-22-other-frozen-paths`, `issue-22-probe-authorization` | 4 of 4 |
| D153 | none: the entry labels committed records from their own facts and refuses the labelled ones as production evidence; it closes, signs, waives and stages nothing, and a labelled record supports nothing more than before. It was listed under own_entries on its lane; at integration it is inside the ingested range (D155) | 0 of 0 |
| D154 | `verifier-ci-head-recorded`, `verifier-statute-report-fresh` | 2 of 2 |
| D155 | `issue-25-named-defects-full-run`, `verifier-statute-report-fresh`, `verifier-ci-head-recorded` | 3 of 3 |
| D156 | `issue-25-named-defects-full-run` | 1 of 1 |
| D157 | `verifier-ci-head-recorded`, `verifier-statute-report-fresh`, `issue-21-mutant-report-policy` | 3 of 3 |
| D158 | `verifier-ci-head-recorded`, `verifier-statute-report-fresh`, `issue-21-mutant-report-policy` | 3 of 3 |
| D159 | `verifier-ci-head-recorded`, `verifier-statute-report-fresh`, `issue-21-mutant-report-policy` | 3 of 3 |
| D160 | none: the entry adds a harness for the order of an integration, a local push hook and a record of the wave-7 commits that cannot be tested; it closes, signs, waives and stages nothing, rewrites no commit and adds nothing to make validate. Whether the hook is installed and whether a hosted job reads the records is left to the operator and is no gate of this spec | 0 of 0 |
| D161 | `verifier-ci-head-recorded` | 1 of 1 |
| D162 | `issue-16-reattempt-rule`, `verifier-ci-head-recorded`, `verifier-statute-report-fresh`, `issue-25-named-defects-full-run` | 4 of 4 |
| D163 | `issue-16-reattempt-rule`, `verifier-ci-head-recorded` | 2 of 2 |
| D164 | `issue-25-named-defects-full-run`, `verifier5-n2-gate-lists-known-gap` | 2 of 2 |
| D165 | `verifier-statute-report-fresh`, `issue-21-mutant-report-policy` | 2 of 2 |
| D166 | `verifier-statute-report-fresh`, `issue-21-mutant-report-policy` | 2 of 2 |
| D167 | none: the entry reads the four signing readers on scripted text in memory, at the file and on one CommonMark page and tries candidate repairs in memory only; it changes no reader and closes, signs, waives and stages nothing. The repairs it proposes and the hazards it names are in ISSUES.md issue 11 | 0 of 0 |
| D168 | `review-reviewers-engaged`, `review-adjudicator` | 2 of 2 |
| D169 | `issue-25-strict-json-rehearsal` | 1 of 1 |
| D170 | `issue-32-legal-scope`, `issue-32-l4-personal-consumption-credit` | 2 of 2 |
| D171 | none: the operator-decision register records open questions and decides none; every row it lists remains undecided and no closure gate is signed, waived or staged | 0 of 0 |
| D172 | none: the integration entry records what the wave merged and what evidence was fetched; it closes no gate because the named-defect matrix, the final statute-mutant run, the head CI observation and every operator, legal, source, professional-review, signing, strict-parsing and paper question it names remain open | 0 of 0 |
| D173 | none: the CI recording order is corrected, but the final statute-mutant run, the first green integration-head observation, the wave-8 lane-run observations, the named-defect full matrix and every operator question remain open | 0 of 0 |
| D174 | none: the final-head statute-mutant run is recorded and adopted as file evidence, but it decides no policy: the named-defect matrix, hosted-head CI recording, mutant-report policy and every operator, legal, source, professional-review, signing, strict-parsing, loss-profile and paper question remain open | 0 of 0 |
| D175 | none: the entry converts temporary typed CI claims into committed observations or permanent cancellation rows and tests the exact-run conversion path; it decides no permanent recording, reattempt, tag, legal, professional-review, signing, strict-parsing, loss-profile, H4 or paper question, and the descendant commit remains unobserved | 0 of 0 |
| D176 | none: the stale M15 prose correction changes no evidence byte and closes no gate; the professional M15 questions, mutant-report adoption policy, named-defect matrix and every other operator, legal, review, signing, strict-parsing and paper question remain open | 0 of 0 |
| D177 | none: the precise mutant provenance schema closes no gate and decides no adoption policy; the supported claim remains limited to planted mutant rows, while the named-defect matrix, full final-head evidence, CI recording and every operator question remain open | 0 of 0 |
| D178 | none: the entry records merge-validation debt and prevents future unvalidated integration pushes in a local hook, but it closes no gate: whether failing merges may be published and whether the hook becomes a project gate remain open, with every operator, legal, review, signing, strict-parsing, CI-recording and named-defect question | 0 of 0 |
| D179 | `review-reviewers-engaged`, `review-adjudicator`, `review-t7-bound`, `review-not-gated-report-rule`, `review-minimum-files-rule` | 5 of 5 |
| D180 | none: the strict-pair execution-readiness package selects no pair, runs no rehearsal and signs nothing; every strict-parsing pair and policy question remains open and no closure gate is closed, signed, waived or staged | 0 of 0 |
| D181 | none: the H4 reader repair is applied and the strict-parsing and authorization repairs remain unapplied prototypes; no closure gate is signed, waived, staged or closed, and the strict-parsing rehearsal, strict-parsing choices, H4 signature and engine-moving authorization repair remain open | 0 of 0 |
| D182 | `issue-32-legal-scope`, `issue-32-l4-personal-consumption-credit` | 2 of 2 |
| D183 | none: the segmented validation runner is supplementary local evidence only: it does not replace make validate, is not accepted by the push gate, does not close the absent full local pytest evidence by itself, and decides no operator, legal, professional-review, signing, strict-parsing, loss-profile, paper or CI-recording question | 0 of 0 |
| D184 | none: the execution agenda consolidates open owner and operator questions and decides none; every register row and closure decision gate it lists remains open, and no closure gate is signed, waived or staged | 0 of 0 |
| D185 | none: the hostile audit records CI evidence and corrects provenance prose but closes no gate; the named-defect matrix, first-parent chain record, strict-parsing rehearsal, signing hazards, professional review, legal acquisition and every operator question remain open | 0 of 0 |
| D186 | none: the wave-9 integration accepts repair and evidence-packet lanes but closes no gate; validation debt, statute-mutant freshness, the named-defect matrix and every legal, review, strict-parsing, signing, CI-recording, mutant-policy and owner/operator question remain open | 0 of 0 |
| D187 | none: the entry discloses and repairs the red first wave-9 integration head without closing a gate; the red run still owes observation beside a green observed descendant, full validation remains unfinished, and every permanent CI-recording, reattempt, displacement, tag and operator question remains open | 0 of 0 |
| D188 | none: the entry discloses and repairs the lint-level failure of the D187 repair head without closing a gate; both red wave-9 runs still owe observation beside a green observed descendant, the ten lane-branch runs remain temporary debt, and every permanent CI-recording, reattempt, displacement, tag and operator question remains open | 0 of 0 |
| D189 | none: the entry repairs two chronology tests for the first real displacement without closing a gate; every red wave-9 run still owes observation beside a green observed descendant, the lane-branch runs remain temporary debt, and every permanent CI-recording, reattempt, displacement, tag and operator question remains open | 0 of 0 |
| D190 | none: the entry records the green observation of the integration head and converts the red debt to exact evidence without closing a gate; the recording commit's own hosted run is unobserved, the named-defect matrix, statute-mutant freshness, staleness trace debt, merge-head validation, push-gate installation and every operator, legal, review, strict-parsing, signing, H4, loss-profile and paper-choice question remains open | 0 of 0 |
| D191 | none: the parity dependency repair excludes immutable CI recording paths from a hash search and regenerates the stale outputs; it changes no reader, closes no signing hazard and signs, waives, stages or closes no closure gate, while every signing, CI-recording, validation, statute-mutant and operator question remains open | 0 of 0 |
| D192 | none: the entry repairs one stale generated follower and discloses the red run of the recording head without closing a gate; that run still owes observation beside a green observed descendant, and every permanent CI-recording, reattempt, displacement, tag and operator question remains open | 0 of 0 |
| D193 | none: the entry discloses the cancelled rerun of the repair head and lengthens only the hosted job timeout without closing a gate; the red and cancelled runs still owe observation beside a green observed descendant, validation of the timeout repair is incomplete, and every permanent CI-recording, reattempt, displacement, tag and operator question remains open | 0 of 0 |
| D194 | none: the statute-mutant exact-rerun readiness package starts no run, chooses no adoption class and closes no gate; the owner's mutant-report policy, the missing full rerun on the moved tree, the named-defect matrix and every other operator, legal, review, strict-parsing, signing, CI-recording, H4, loss-profile and paper-choice question remain open | 0 of 0 |
| D195 | none: the generated-staleness coverage debt is bounded and machine-controlled but not repaired; the strict records check still fails, no history or trace coverage is claimed, and the named-defect matrix, statute-mutant freshness, merge-head validation, push-gate installation and every legal, professional-review, strict-parsing, signing, H4, loss-profile, paper-choice and owner/operator question remains open | 0 of 0 |
| D196 | none: the entry adds a merge-validation backfill record and collection path but runs no validation and closes no gate; the heavy collection, recursive generated-follower design choice, strong-bisectability rule and every operator or owner question remain open | 0 of 0 |
| D197 | none: the operator execution runbook consolidates wave-9 packages and decides none; every register row and closure decision gate it lists remains open, no human evidence is invented, and no closure gate is signed, waived, staged or closed | 0 of 0 |
| D198 | none: the hostile audit confirms the verifier's needs-fix verdict and regenerates stale followers without closing a gate; the recording tip remains unvalidated, statute-mutant evidence remains behind with adoption only kills_supported, the named-defect matrix, staleness trace debt, merge-head validation and every operator, legal, review, strict-parsing, signing, H4, loss-profile and paper-choice question remains open | 0 of 0 |
| D199 | none: the entry discloses the cancelled hosted run of the D198 audit head as a typed claim without closing a gate; the run is not green, exact observation or permanent justification remains owed after a ledger refresh, the timeout, segmentation, rerun, reattempt and displacement questions remain undecided, and every operator, legal, review, strict-parsing, signing, H4, loss-profile, paper-choice, mutant-policy, named-defect, staleness and merge-validation question remains open | 0 of 0 |
| D200 | none: the integration records and consolidates repairs and open evidence paths but validates no merge head by assertion; the statute-mutant report remains behind, the named-defect matrix is incomplete and not adopted, generated-staleness record debt is bounded rather than repaired, merge heads remain not_validated, CI red/cancelled claims await exact protocol recording, and every professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice, mutant-policy and owner/operator question remains open | 0 of 0 |
| D201 | none: the lane adds the machine intake path of a professional answer (question index, ledger schema and refusals, consequence engine, planted controls, answer sheet) without asking a professional, recording an answer or deciding anything; the L2/L3/L4 findings, the source acquisition, the correction-protocol question and every other operator and owner question remain open exactly as before, and the stale-follower repair of the wave-10 head is unchanged integration work | 0 of 0 |
| D202 | none: the lane registers the operator-runbook outputs in the strict-json WRITTEN_BY ownership registry and regenerates the stale generated followers of the wave-10 head by their own scripts; the statute-mutant report remains behind, the named-defect matrix absent, merge heads not_validated, the CI head content_since_green, generated-staleness debt bounded, and every professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice and owner/operator question remains open | 0 of 0 |
| D203 | none: the lane maps the intake packet's generated files and widens the frozen record-debt scope in the open from sixteen to seventeen entries as disclosure, never coverage; the missing history and trace records remain owed, the wave-10 substantive limitations are untouched, and every operator and owner question remains open | 0 of 0 |
| D204 | none: the receipt-to-paper regeneration order is made executable and the stale paper artifacts are rebuilt, but the recording-state acceptance, digest-printing, consequences-recursion, reattempt, displacement, timeout and tag-placement questions remain open; no closure gate is signed, waived, staged or closed | 0 of 0 |
| D205 | none: the entry repairs dependency bookkeeping for the professional-review operator packet without closing a gate; the packet still binds the current decision-log bytes and must be regenerated after later edits, the repository-wide generated-follower graph and downstream operator runbook remain outside the scoped proof, and every professional-review, legal, strict-parsing, signing, H4, loss-profile, paper-choice, statute-mutant, named-defect, merge-validation, CI-recording and owner/operator question remains open | 0 of 0 |
| D206 | none: the entry discloses the completed failure of the wave-10 integration head as a typed claim and adds an ordering rehearsal without closing a gate; exact hosted evidence still waits for a recording commit that fetches it together with the completed green run of a descendant, the timeout, segmentation, rerun, reattempt and displacement questions remain undecided, and every professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice, mutant-policy, named-defect, staleness, merge-validation and owner/operator question remains open | 0 of 0 |
| D207 | none: the statute-mutant readiness semantics and conservative integration quotation boundary are deepened without running a mutant, choosing an adoption class, authorizing a matrix or closing a gate; the report remains behind with kills_supported content evidence only, the fresh full control-plus-every-mutant run is still missing, and every owner/operator, legal, review, strict-parsing, signing, CI-recording, H4, loss-profile, paper-choice, named-defect and merge-validation question remains open | 0 of 0 |
| D208 | none: the structural merge-validation barrier packet and controlled supplementary-record mechanism decide no owner or operator policy, run and validate nothing, adopt no receipt, weaken no gate and close no gate; the heavy exact-receipt collection, recursive generated-follower design choice, strong-bisectability rule and every other operator or owner question remain open | 0 of 0 |
| D209 | none: the hostile audit confirms the wave-10 needs-fix verdict, machine-labels the incomplete named-defect journal as non-production evidence and mechanically refreshes stale bookkeeping without deciding anything; the four exact-head generated/ownership blockers, statute full-run/adoption policy, recursive CI green-chain debt, merge-head validation, named-defect completion and every professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice and owner/operator question remain open | 0 of 0 |
| D210 | none: the wave-11 lanes are integrated and their colliding decision numbers rekeyed in the open, but no validation of the integration head is claimed, the named-defect matrix remains absent with the durable run still incomplete, statute evidence remains behind/kills_supported, merge heads remain not_validated, CI evidence remains content_since_green, and every professional, legal, strict, signing, H4, loss-profile, paper-choice and owner/operator question remains open; no closure gate is signed, waived, staged or closed | 0 of 0 |
| D211 | none: the ledger refresh discloses the merged red and cancelled runs and carries the non-permanent rows as temporary recording-order debt without exact-fetching them before a green observed descendant; no hosted run is made green, no validation is claimed, no closure gate is signed, waived, staged or closed, and the timeout, reattempt, displacement, permanent recording, mutant, merge-validation, professional, legal, strict, signing, H4, loss-profile and paper-choice questions remain open | 0 of 0 |
| D212 | none: the lane reproduces and repairs exact hosted generated-follower and interpreter-canonicalization failures without closing a gate; the red run remains disclosure awaiting exact recording beside a green observed descendant, full validation and hosted observation remain owed, and statute, named-defect, staleness, push/merge-chain, professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice and owner/operator questions remain open | 0 of 0 |
| D213 | none: durable validation progress, interruption, timeout and harvest machinery is added without weakening make validate, accepting segmented evidence as a validate receipt, running a full validation, closing the unknown hosted failure, or deciding any timeout, reattempt, CI-recording, merge-validation, professional, legal, strict, signing, H4, loss-profile, paper-choice or owner/operator question | 0 of 0 |
| D214 | `issue-25-named-defects-full-run`, `verifier5-n2-gate-lists-known-gap` | 2 of 2 |
| D215 | none: the entry discloses the final wave-11 head as a typed completed failure, keeps its failed and cancelled jobs apart, and makes exact red/green pair acquisition executable without fetching exact evidence before a green descendant; no failing test is guessed, no cancellation cause is inferred, no green descendant or validation is invented, the final head remains content_since_green, temporary recording-order rows remain debt, and every timeout, reattempt, displacement, permanent recording, mutant, merge-validation, professional, legal, strict, signing, H4, loss-profile, paper-choice and owner/operator question remains open | 0 of 0 |
| D216 | none: the generated-staleness debt is machine-sharpened with first-appearance commit boundaries but is not repaired; the strict records check still fails, no check is run, no output is altered, no coverage is claimed, and the statute-mutant, named-defect, merge-validation, CI-recording, professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice and owner/operator questions remain open | 0 of 0 |
| D217 | none: the push-gate installation boundary and merge-chain policy are packaged as controlled open owner/operator questions with scripted rehearsal evidence bound, but no hook is installed, no policy is chosen, no receipt is collected, no merge head is validated and no validation or gate semantics are weakened | 0 of 0 |
| D218 | none: the reviewer-answer intake artifact is machine-labelled as a planted scripted control rather than a professional answer and the issue-16 header is made traceable to D211, but no professional was asked, no answer exists, no legal or review question is decided, exact-head validation remains unrun here, hosted run 47641496560 remains red history to preserve, and every professional, legal, strict, signing, H4, loss-profile, paper-choice, mutant, named-defect, merge-validation and owner/operator question remains open | 0 of 0 |
| D219 | none: the printed-number channel is priced across open loss-profile choices on public dev and val_cal data without choosing a loss level, fee, redesign, key, acceptance rule or registration wording; the missing generated-history/trace coverage is widened as debt rather than coverage, and every professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice and owner/operator question remains open | 0 of 0 |
| D220 | none: the hostile audit confirms the wave-11 needs-fix verdict and sharpens fixed-point, composite-run, hosted-red/local-interrupted, statute and generated-number boundaries without closing a gate; the final head remains unvalidated and hosted-red, the rc=3 run remains historical composite unsupported evidence, statute evidence remains behind/kills_supported, CI recursive and generated-staleness debt remain open, and every professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice, mutant, merge-validation and owner/operator question remains open | 0 of 0 |
| D221 | none: the wave-12 lanes are integrated and their colliding decision numbers rekeyed in the open, but no validation of the integration head is claimed; the exact hosted failure repair is not green evidence, the archived rc=3 named-defect run is historical only, statute-mutant evidence remains behind/kills_supported with an interrupted pre-measurement attempt, red CI evidence still awaits the protocol green descendant, and every professional, legal, strict, signing, H4, loss-profile, paper-choice, push-gate, merge-chain and owner/operator question remains open | 0 of 0 |
| D222 | none: the first wave-12 integration head is disclosed as a completed hosted failure, loss-profile generated followers are repaired without choosing a loss level, and the refreshed ledger rows remain temporary recording-order debt; no exact red evidence is fetched before a green observed descendant, no gate is closed, and every CI-recording, statute, named-defect, professional, legal, strict, signing, H4, loss-profile, paper-choice, push-gate, merge-chain and owner/operator question remains open | 0 of 0 |
| D223 | none: the D214 heading-date and issue-16 decision-list corrections are bookkeeping only, openly recorded and regenerated through their owning followers; the archived rc=3 named-defect run remains historical and unadopted, no CI row is converted, no evidence or validation is created, no gate is closed, and every statute, named-defect, CI-recording, professional, legal, strict, signing, H4, loss-profile, paper-choice, push-gate, merge-chain and owner/operator question remains open | 0 of 0 |
| D224 | `verifier-statute-report-fresh`, `issue-21-mutant-report-policy` | 2 of 2 |
| D225 | none: the generated-staleness debt is machine-sharpened with immutable git-only workload bounds across nineteen entries but is not repaired; no check is run, no output is altered, no coverage or validation is claimed, the strict records check still fails, and the statute-mutant, named-defect, merge-validation, CI-recording, professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice and owner/operator questions remain open | 0 of 0 |
| D226 | none: controlled multi-red CI conversion machinery and same-commit supplementary evidence are implemented without fetching or converting any run; the final wave-12 green candidate remains a typed claim rather than self-evidence, red runs 47641496560 and 47656872124 remain preserved temporary debt, and every CI-recording, reattempt, displacement, timeout, permanent head-recording, professional, legal, strict, signing, H4, loss-profile, paper-choice, push-gate, merge-chain and owner/operator question remains open | 0 of 0 |
| D227 | none: the push-gate and merge-chain rows are packaged in the operator agenda and execution runbook and the H4 signoff is ordered after the loss-profile phase at conservative phase granularity, but no hook is installed or inspected, no policy or coefficient is chosen, no professional or legal evidence exists, strict and H4 remain unsigned, every loss row remains undecided, no validation is claimed, and no closure gate is signed, waived, staged or closed | 0 of 0 |
| D228 | none: the public-split number-channel loss artifact is deepened with exact continuous-asymmetry scan geometry and leave-one-control-draw composition sensitivity without choosing a loss level, fee, redesign, key, acceptance rule or registration wording; intermediate ratios are not substantive coefficient levels, the control is not a statistical sample, no model, probe or held-out item is touched, and every professional, legal, strict-parsing, signing, H4, loss-profile, number-channel, paper-choice and owner/operator question remains open | 0 of 0 |
| D229 | none: the hostile audit confirms the wave-12 needs-fix verdict and explains the decision-date inconsistency and corrects issue-header, generated-staleness and named-defect count traceability without changing evidence or closing a gate; the final head remains validation-unproven, the archived rc=3 run remains historical composite unsupported evidence, statute evidence remains behind/kills_supported, generated-staleness and recursive CI debt remain open, and every professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice, mutant, named-defect, push-gate, merge-chain and owner/operator question remains open | 0 of 0 |
| D230 | none: the wave-13 integration records lane rekeying, historical-audit supersession and rejected incomplete checkpoints without deciding a policy, installing a hook, converting CI debt, adopting incomplete named-defect work, or claiming validation; the ancestor receipt and completed statute-mutant measurement keep their exact bounds, red runs remain preserved, and every professional, legal, strict, signing, H4, loss-profile, paper-choice, statute-adoption, named-defect, push-gate, merge-chain, CI-recording and owner/operator question remains open | 0 of 0 |
| D231 | none: the post-merge wave-13 CI ledger refresh and loss-profile generated-follower repair record or justify newly exposed hosted rows without converting CI debt, exact-fetching red evidence, choosing a loss or operator policy, or claiming validation; the final wave-13 head remains a disclosed hosted failure, the wave-13 rows remain temporary or permanently justified recording rows as stated, and every professional, legal, strict, signing, H4, loss-profile, paper-choice, statute-adoption, named-defect, push-gate, merge-chain, CI-recording and owner/operator question remains open | 0 of 0 |
| D232 | none: exact recursive-CI conversion execution machinery is integration-ready without a green descendant, hosted fetch, conversion or validation claim; cancellation, failure, unknown completion and ancestor green evidence remain distinct, and every CI-recording, timeout, reattempt, displacement, permanent head-recording, professional, legal, strict, signing, H4, loss-profile, paper-choice, statute-adoption, named-defect, push-gate, merge-chain and owner/operator question remains open | 0 of 0 |
| D233 | none: the nineteen-entry generated-staleness history gap is openly retired unread on an immutable interval with exact controlled endpoint trace coverage and stricter prospective integration-step controls; the missing interval is preserved as not evidence rather than erased, the long entry remains explicit, no validation or hook is claimed, and every professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice, statute-adoption, named-defect, CI-recording, push-gate, merge-chain and owner/operator question remains open | 0 of 0 |
| D234 | none: the public-split number-channel loss artifact is deepened with reverse-calibration, prototype-carrier and numeric cross-check robustness without choosing a loss level, fee, redesign, key, carrier, acceptance rule or registration wording; direction agreement is not independent replication, uniformity is not correctness, the cross-check is not external validation, no model, probe or held-out item is touched, and every professional, legal, strict-parsing, signing, H4, loss-profile, number-channel, paper-choice and owner/operator question remains open | 0 of 0 |
| D235 | `issue-25-named-defects-full-run`, `verifier5-n2-gate-lists-known-gap` | 2 of 2 |
| D236 | none: the hostile audit confirms the wave-13 needs-fix verdict and corrects ledger-freshness, hosted-state, statute-currentness and traceability prose without fetching, converting or inventing evidence; the wave-13 head remains locally red on ledger freshness and validation-unproven, statute evidence remains behind/kills_supported, no current-tree named-defect matrix exists, generated-staleness and recursive CI debt remain open, and every professional, legal, strict-parsing, signing, H4, loss-profile, paper-choice, mutant-adoption, push-gate, merge-chain and owner/operator question remains open | 0 of 0 |
| D237 | none: the determination that the wave-13 head requires a fresh full control-plus-every-mutant statute measurement is a reading of already committed freshness, adoption and readiness artifacts, and the controlled measurement is only started, with no row, survivor, control failure, exit status or report byte seen at entry time; no mutant evidence is created yet, the volatile freshness probe is neither closed nor opened by it, no owner adoption class is accepted, no validation is claimed, and every owner/operator, professional, legal, strict, signing, H4, loss-profile, paper-choice, statute-adoption, named-defect, push-gate, merge-chain and CI-recording question remains open | 0 of 0 |
| D238 | none: the wave-14 integration rekeys and merges seven lanes, rejects duplicate or empty checkpoints without erasing them, reconciles conversion planning with the ledgered wave-13 rows, preserves the interrupted statute measurement and pre-repair named-defect gate-check as non-current incomplete evidence, and records the completed wave-13 red pytest scope without claiming validation; no CI row is converted, no statute or named-defect measurement is completed, no operator or owner policy is chosen, and every professional, legal, strict, signing, H4, loss-profile, paper-choice, statute-adoption, named-defect, push-gate, merge-chain, timeout, reattempt, displacement and CI-recording question remains open | 0 of 0 |
<!-- END GENERATED: closure-matrix -->
