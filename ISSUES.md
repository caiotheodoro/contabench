# Open Issues

Follow-ups are tracked as GitHub issues on `caiotheodoro/contabench`; this file mirrors them, with the issue number in each heading. Each one names what closes it. `README.md` "Remaining Pre-Freeze Gates" is the summary; `DECISIONS.md` has the reasoning.

## 1. Blinded professional review by two reviewers (blocks the freeze) (#1)

- **What:** No reviewer is engaged and no answer exists. The pack is built and waits: `data/manifests/review_pack/` (items, key, coverage, error-bound design), `docs/review/INSTRUCOES_REVISOR.md`, `docs/REVIEW_PROTOCOL.md`. Guard G-a needs, from two CRC accountants or tax attorneys working blind, an upper bound on the gold error rate under 2% (`CONTRACTS.md` §10). The workflow around it is hardened and exercised on scripted files only (D065): `make review-status` reports `designed_not_run`, and `data/manifests/review_dry_run.json` is negative controls, not a review.
- **Why it matters:** every gold error so far (D008–D018, D039) was found by reading answers against primary sources, in rules no government calculator checks.
- **Closes when:** two reviewers' response files, the adjudication file and the report `make review-score` builds from them are committed under `data/review/`, every open item and every disputed convention cites a `DECISIONS.md` entry, and the report's gate passes or its failure is published. Send each reviewer the output of `make review-kit`, built from the commit whose pack is current; a gold change after that makes the pack stale and the review is repeated on the changed families.
- **Operator decisions still open:** whether to register a bound for T7 alone (the manifest's `error_bound_design` shows the random part cannot give one under the registered value); who adjudicates when the two reviewers do not agree after seeing the gold. Until the second is decided, a `gold_right` verdict on which a reviewer's own position differs does not clear the item (D065), so a split costs an error. Also open: how the operator records who each reviewer is, since a response file that declares `professional` is believed (`review_dry_run.json` → `limits_demonstrated`).

## 2. Anchor A: ingest real CFC exam items (H6 suspended, D006) (#2)

- **What:** no public CFC item is in the repo; the generator's anchor pairs are synthetic placeholders.
- **Closes when:** real items with source and licence are in `data/anchor/`, or H6 is removed from the pre-registration draft.

## 3. Replace the provisional 2027 start-of-activity rules with the resolution's text (D017, D025) (#3)

- **Closed in the tree by D055.** Both rules are `verified`; their excerpts are Resolução CGSN 140/2018 arts. 22 and 26 as amended by 190/2026 and 196/2026, read from RFB's normas API by `scripts/build_statute_corpus.py`. `tests/test_simples_annexes_2027.py` quotes the wording the engine follows. The GitHub issue is not closed from this lane.

## 4. Simples cases the engine refuses (D024, D025, D055) (#4)

Done in D055, each with a corpus excerpt and a test: Fator R during a start of activity; revenue segregation from 2027 for exports, substituted ICMS and withheld ISS; the annexes from 2027, whose 6th-bracket totals did change.

Still refused or open:

- `rpa_monofasico_brl` dated 2027 or later. The 2027 annexes carry no PIS or COFINS. Needs a fact that describes concentrated IBS/CBS (Resolução CGSN 140 art. 25 § 6º as amended) and the list of goods it applies to.
- Anexo I, 6th bracket, from 2029: LC 214/2025 Anexo XVIII and Resolução CGSN 196/2026 print different rates (`data/tables/simples_annexes_2027.json`, `disagreements`). Needs a rectification or a later official text.
- Withheld ISS in 2033, when the annexes have no ISS share.
- The new annexes and art. 26 have no outside worked example; RFB's Q&A examples predate them. The generator emits no item on the paths D055 opened.
- **Closes when:** each refusal has a source in the corpus and a test and the engine stops raising for it, and one official worked example on the 2027 annexes is reproduced.

## 5. Cigarette IPI is an assumption (D018) (#6)

- **State (D046): closed for T1, one residue.** T1 no longer draws `2402.20.00`. Lei 12.546/2011 art. 14 charges 300% on a taxable value that art. 15 sets as a share of the retail price, and art. 17 offers a regime with an amount per pack of twenty; no item states the retail price, the regime or the packs, so the regime is not modelled and the code is refused (`src/contabench/rules/tipi.py`; excerpts and hashes in `data/tipi/tipi_rates.json`).
- **Residue:** the code is still a key of `NCM_CLIFF_TABLE`, where T2 and the RFB fuzz use its reform fields, and `NcmTaxProfile.ipi_rate` still holds `0.30` for it. `tests/test_tipi_ipi_check.py` fails if any module reads that field. Editing `rules/tables.py` needs a new RFB receipt (AGENTS rule 11), which was not run here.
- **Closes when:** the `ipi_rate` field leaves `NcmTaxProfile` in a change that regenerates the RFB receipt, and `scripts/verify_ipi_tipi.py` drops its `ASSUMED` entry.

## 6. TIPI "Ex" exceptions and dated rates (D018) (#7)

- **State (D046): both closing conditions met in part.** `data/tipi/tipi_rates.json` holds, for each code of `NCM_CLIFF_TABLE`, the base row and every "Ex" row of RFB's compiled TIPI with the dates each is held for, and the car row Decreto 12.549/2025 writes from the date its art. 8 fixes. T1 items state `tipi_ex: "none"` and the target sentence says the rate is the row's, on 15/06/2025, with no Nota Complementar applied.
- **Still open:** (1) the window ends at the last update the spreadsheet lists, and two acts it lists inside the window (ADE RFB 3/2025, ADE RFB 1/2026) were not read; the rows before them are taken from the compiled file, which is exact only if neither changed a benchmark row. (2) The car row from the decree is recorded and refused: NC (87-13) changes it by vehicle criteria no item states, and Annex I does not say what became of the code's "Ex" rows. (3) No T1 item exercises an "Ex" row: the rows are held and looked up in tests, not sampled. (4) T1 product descriptions were not reworded; the statement that no "Ex" row applies is a fact of the item, not something the description proves (for `9018.90.99` the description is generic).
- **Guard:** `tests/test_tipi_ipi_check.py` fails if a T1 item charges IPI on a date without a priced base row, and `t1_reference_tax_brl` raises on such a date.
- **Closes when:** the two acts are read into the builder, and either T1 samples "Ex" rows with descriptions that select them or the benchmark says it will not.

## 17. T1 mixes two levels of the chain in its 2025 target (found under D046; not filed on GitHub)

- **What:** the 2025 T1 target adds IPI, which the manufacturer or importer owes, to PIS/COFINS at 9.25% or at zero when the code is single-phase, under substitution or zero-rated, which is how a reseller is taxed. For a single-phase product the manufacturer owes PIS/COFINS at the concentrated rates and the reseller owes no IPI. The target sentence states the rule the gold follows, so the gold is consistent with its prompt; it is not what one taxpayer owes.
- **Not changed here:** it changes the T1 target and needs the concentrated rates from their statutes.
- **Closes when:** the T1 entity is fixed as one link of the chain and the 2025 target follows it, or the target is renamed as a convention in `CONTRACTS.md`.

## 7. T2 PIS/COFINS codes not settled by an official source (D015, D054) (#8)

- **What:** D054 read every `cst_pis_cofins` branch against the documents RFB serves today (`data/manifests/cst_pis_cofins_audit.json`). The Q&A that D015 called "of 2014" is served in a file written in December 2022 with the same answers, so most branches now rest on a current document. Cold beverages sold by a non-Simples issuer were wrong and are corrected. Two branches are settled by no official document (a Simples issuer selling a cold beverage; a Simples issuer selling a zero-rate product), and the confirmed branches carry narrower questions (wholesaler, 8-digit code, hospital use, code 99). All are written out in `docs/CST_PIS_COFINS_REVIEW.md`, Q1 to Q9. Q3 is outside T2: T1, T6 and T7 price a cold-beverage resale at zero PIS/COFINS, which Lei 13.097/2015 gives a retailer only.
- **Not read:** RFB's normas site, the NF-e portal and COSIT rulings.
- **Closes when:** the professional review (issue 1) answers Q1 to Q9, or an official source does; each answer is recorded in `DECISIONS.md` and the gold regenerated where it changes.

## 9. T1-Real has nothing after any model's training cutoff (D016) (#10)

- **What:** the newest rulings in RFB's Ceclam compendium are numbered 2025. RFB's rulings search API would give publication dates, but access to it was not approved in the session that built the collector.
- **Closes when:** rulings with publication dates after a tested model's cutoff are collected, and T1-Real is proposed as a hypothesis in a new pre-registration version.

## 10. Pilot width (#12)

- The model-arm pilot is withdrawn (D043, issue 14); what follows describes the runs as they were made and what a new collection inherits.
- All three pilot models are low-cost ones reached through one gateway; frontier models are not in it.
- Every run uses the same first 10 items per family; nothing varies the sampled items.
- Within those 10, the one 2025 Fator R item is below the threshold and the one 2027 item above it (D020), so the pilot cannot separate date from side.
- The withdrawn summaries reported no abstention and no SLP on T7. Those observations are withdrawn with the rest (D043) and are not a finding; the selective-prediction and SLP analyses are unrehearsed on real output either way.
  - They are rehearsed on scripted and simulated answers only (D050, `tests/test_selective_abstention.py`, `data/manifests/selective_planted_effects.json`). That shows the readings recover what was planted; it says nothing about any model.
- `opencode-go/glm-5.3-flash` lost 37 of 120 T1-Real rulings to the 32,000-token budget (D023, D025). Its model-arm runs lost answers the same way; those counts were in the summaries withdrawn under D043 and are not restated here. A rerun with a larger `--max-tokens` would be a new row.
- Arms `arm1a_rag`, `arm2_code_tool` and `arm3_neuro_symbolic` have no model run. Their harnesses run offline on scripted controls (`DECISIONS.md` D048, `docs/ARMS.md`, `data/manifests/arm_harness.json`); that is a check of the harness and says nothing about a model. Open on these arms: the Arm 1a parameters are untuned and its retrieval misses most gold-rule text on T6 and T7; Arm 2 has no Arm 1a variant; Arm 3 has no rule API for T1 and is reproduced by copying `DADOS`.
- **Item subsets (D052).** Five seeded replicates of 10 units per family are registered on `dev` and `val_cal` beside the pilot's `first10` (`data/manifests/item_subsets.json`, `docs/SAMPLING.md`), and `contabench eval-llm --item-subset r1` runs one. The manifest shows what the choice of items does to the floor arms. No model has answered a replicate.
- **Closes when:** at least one frontier model and the remaining arms have a `val_cal` run, and a model-arm run on a replicate other than `first10` exists.

## 11. Freeze and confirmatory run (#13)

- **Order:** issues 1 and 3 closed or explicitly waived in `DECISIONS.md`; then tag `prereg-v1`; then `contabench eval-llm` on `test_frozen` (seed 999) once per model and arm.
- `test_frozen` has never been scored.
- **Checklist (D051):** `docs/FREEZE.md`, read from the tree by `scripts/freeze_tools.py` (`make freeze-check`). It reports not ready. Two items it adds: `replay` refuses a `test_frozen` summary, so the confirmatory run cannot yet be re-scored; and the confirmatory seed is published in the tree, so keeping it or committing a private one needs a dated entry before the tag.
- **Outside re-score (D051):** `scripts/outside_rescore.py` and `docs/OUTSIDE_RESCORE.md` exist; no party outside the project has run it.

## 12. Partial run files remain in pushed history (#14)

- **What:** commit `e65f8c9` included 13 partial run files under `results/llm_runs/`; `dc89a2d` removed them from the tree, but they are still in the history on `origin/main`.
- **Closes when:** the history is rewritten and force-pushed, or it is decided to leave them (the repo is private and the files hold only model answers to synthetic items).

## 13. Cross-family rate consistency: the citation gaps are closed; two things stay open (D035, D040, D045, D047)

- **T2 ignores ADCT art. 128.** Fixed by D040, merged under D041; `T2_STEPDOWN_OPEN` is deleted from `tests/test_rate_consistency.py`.
- **T2 cited `EC87_2015_DIFAL` from 2033**, after ICMS is extinct and with `difal_required` false. Fixed by D045: the step is written only when `difal_required` is true, and from 2033 the proof cites ADCT art. 129 instead. `T2_DIFAL_CITATION_OPEN` is deleted from `tests/test_rate_consistency.py`. No item is dated 2033 and no gold hash moved.
- **T1 items dated 2025 cited `LC214_REDUCED_RATES_ANNEXES`**, in force from 2026. Fixed by D047: they cite the pre-reform rule that prices them, and no amount or prompt moved (`data/manifests/t1_citation_gold_diff.json`, taken on the tree after D046).
- **Left open by D047:** the registry has no rule for the IPI rate or for the single-phase, substitution and zero-rate PIS/COFINS regimes, so a 2025 T1 item of those regimes cites the TIPI decree for an amount of IPI alone and the proof says the missing PIS/COFINS has no rule behind it.
- **How the test holds them (D037, D041, D045, D047).** `tests/test_rate_consistency.py` has no strict marker left and the T1 `pytest.xfail(...)` call is deleted; `test_generated_proofs_cite_only_rules_in_force` fails on any generated proof that cites a rule out of force.
- **Not law, only agreed between families:** the IBS proportion of the reference rate in 2029–2032.
- **Closes when:** the regimes D047 left without a rule have one in the registry and the corpus or are declared in `CONTRACTS.md`, and the IBS proportion has a source in the corpus or a line in `CONTRACTS.md` "Conventions That Are Not Law".

## 14. The pilot is withdrawn; no model-arm number exists on the current gold (D036, D039, D040, D041, D042, D043) (not filed on GitHub)

- **Imposto Seletivo in the ICMS base (D039).** Merged. T6 gold changed on the items in `data/manifests/gold_diff_d039.json`. The engine refuses a service with a selective category while ISS is due, and Zona Franca IPI together with Imposto Seletivo inside the ICMS base.
- **T2 step-down (D040).** Merged. Issue 13, first item; issue 15. T2 gold and prompts changed on the items in `data/manifests/t2_stepdown_gold_diff.json`.
- **What failed, and what was done (D043).** `240` committed pilot answers in `16` runs were given to prompts this tree no longer renders (`data/manifests/recollection_inventory.json`, `totals.both`), so `make replay` refused all `16` summaries. The collection was attempted on 2026-12-01 and refused by the provider's weekly limit (HTTP 429, D042). The operator chose D042's choice (e): the `16` summaries are removed from the tree and the README pilot table and the claims read from it are gone. The answer rows and usage sidecars are unchanged under `data/withdrawn/pilot_d043/llm_runs/`. `data/manifests/pilot_withdrawal.json` names every file, the pending answers, the gold each arm was scored against and the refusals. No model call was made.
- **State now:** `make replay` passes on 5 artifacts (floors, card, three T1-Real runs) and `data/manifests/replay_receipt.json` is current. No accuracy, EFL, calibration or T7 figure for any model is published. The withdrawn summaries are in history at `95465d7`; they are stale and on mixed gold.
- **T1 rows added by D046.** The T1 change moved every T1 prompt, so the ten T1 answers of each of the `16` withdrawn runs are pending too. They are named in `data/manifests/pilot_pending_amendments.json` (`totals.n_pending` with them); the inventory and the withdrawal manifest are left as written. A collection under `docs/RECOLLECTION.md` has to answer them as well.
- **T3 rows added by D055.** The T3 statute context changed, so the ten T3 answers of each oracle-statute (`arm1b`) run are pending as well, under the same file.
- **Not merged:** commit `59c5e3d` of `contabench-wave0/merge-t2-gold`, which collected the 160 T2 answers from a model on a tree without the Imposto Seletivo fix. Its rows are not in this branch.
- **What the withdrawal costs:** the pipeline (harness, scorer, calibration, T7 decomposition) has not produced a committed model-arm summary on the current gold. T1-Real is the only committed model output.
- **Closes when:** the pending answers are collected in the order `docs/RECOLLECTION.md` gives, starting with `python scripts/pilot_withdrawal.py restore`, with the operator's approval; `make replay` passes with the summaries back; a `DECISIONS.md` entry reverses D043; and each refused T6 case has a source in the corpus with a test or is declared out of scope in `CONTRACTS.md`. Or: the operator decides the pilot is not to be collected again and a new run design replaces it.

## 15. T2 after the art. 128 fix (D040) (not filed on GitHub)

- **Pilot:** the T2 answers of every committed pilot run were given to the prompt as it was before D040 and are not re-collected (`data/manifests/t2_stepdown_gold_diff.json`, `pilot_answers_superseded`). The pilot summaries are withdrawn for that reason among others (D043, issue 14).
- **Stake:** the T2 amount is value times rate for every issuer, a reference stake and not the ICMS due (Simples Nacional, substitution, DIFAL and single-phase fuel are not priced).
- **Reading:** the step-down is applied to the interstate rates as well as to the internal rate; no implementing act was read.
- **Closes when:** a run collected after D040 exists, and the professional review (issue 1) covers T2 items dated 2030 and says whether the stake and the reading stand.

## 16. `make validate` in CI: observed green on the wave-1 head and on the wave-2 integration commit on both interpreters; a later head is unobserved until the receipt names it (D041, D042, D043, D044, D057, D062, D071) (not filed on GitHub)

- **State (D062): closed for `f0e8fd4`.** GitHub Actions run `46859986729` of `.github/workflows/validate.yml` on `f0e8fd4` (the wave-1 integration head) concluded `success` in both jobs of the matrix, on CPython `3.12.3` and `3.15.2`. In each job every step concluded `success`, the log shows that commit checked out, every sub-target of its `validate` entered and left in order, no failure or error in the pytest progress, and nothing printed by `git status --porcelain` after `make validate`. The record is `data/manifests/ci_receipt.json`, built by `scripts/ci_receipt.py` from the job records and logs under `data/manifests/ci_evidence/`; `tests/test_ci_receipt.py` rebuilds it and plants each way a run can fail to be green.
- **Second observation.** The commit that added the receipt, `c83030e`, was pushed and its own run `46895616846` is recorded the same way: green on both interpreters, tree clean. That is the first hosted run of `tests/test_ci_receipt.py`, including the test that requires the observed commit in the clone's history.
- **What the observation does not cover.** (1) Any commit the receipt does not name, the one that records the latest observation included: a commit cannot hold its own run. (2) The names of the skipped tests: `pytest -q` prints progress characters and no summary, so the receipt has their count (`pytest_progress`) and not their names. (3) The low end of the matrix is the runner image's own `python3.12`, not a pinned patch release; the local runs of D057 were on another patch release of 3.12. (4) `leak-probe` ran in CI as it does locally: it builds `test_frozen` in memory at the public seed, and nothing of the split is written, hashed or scored.
- **Runs that did not pass.** The ledger (`data/manifests/ci_evidence/runs_ledger.json`, summarised under `ledger` in the receipt) lists every run of the workflow at the time of the fetch. The runs that concluded `failure` are named there with the step that failed. All but one are of wave-0 and wave-1 lane heads that failed in `make test` on both interpreters; those heads are ancestors of `f0e8fd4`, which passes, and D057 limit (5) already says lane commits were not validated one by one. The other is the head of the wave-2 lane `contabench-wave2/prompt-split-leakage-redesign` (`a054d33`), which failed the step that requires the tree to be as committed after `make validate`; that lane is not merged (D070) and is not an ancestor of the integration branch. A run that concluded `cancelled` was superseded by a later push to its branch (the workflow's concurrency group) and decides nothing about its commit.
- **Third observation (D071): the current target list.** From D058 the `validate` step is `leak-probe-check`, which builds no `test_frozen` item and writes nothing. The wave-2 integration commit `7cb6cfd` was pushed and its run `46922774753` is recorded the same way: green on both interpreters, every sub-target of the current list entered and left in order, the `leak-probe-check` block passed with `test_frozen_built` false, tree clean. The commit that records this observation, and any later one, is unobserved until the receipt names it.
- **Reopens when:** a head that is to be tagged, integrated or run on has no observation in the receipt, an observation in it is not green, or the workflow matrix or the `validate` target list differs from what the last observation ran (`tests/test_ci_receipt.py` fails on the last two). Record a pushed head with `make ci-receipt-fetch SHA=<commit>` and commit the evidence and the receipt.

## 18. Two sets of selective-prediction figures (D050, D068) (not filed on GitHub)

- **What was wrong:** `score_predictions` (`src/contabench/eval/loss.py`) gave an answer with no confidence the value 0.5, priced a self-abstention as a zero declaration in the never-abstain reference, broke confidence ties by item order in the risk-coverage area, and put abstentions in `sef_count`. `src/contabench/analysis/selective.py` did none of these, and the committed floor artifacts came from the first.
- **Done (D068):** the definitions of `analysis/selective.py` are the registered ones and the only ones. `score_predictions` calls them; `risk_coverage_aurc` and `net_economic_value` are deleted; the Chow fit imputes nothing; `sef_count` leaves abstentions out. `PRE-REGISTRATION.md` H4 names the test and the abstention rule. `make baselines` was rerun: no cell of the README floor table moved, and the card gained a `selective` block per arm, shown in a README table that `tests/test_claims.py` holds cell by cell. `data/manifests/selective_figures.json` (`make selective-figures`) lists every figure, its status and its carriers, and fails on a result file with a key of the deleted functions.
- **Still open:** (1) The reading of "zero-shot verbalized confidence" in H4 as the answers as given is a choice made in D068; the operator confirms it or replaces it before the tag. (2) No `contabench` command writes `selective_report` or the H4 reading for a model run; `h4_model_reading` and `h4_reading` are functions and tests on scripted answers, and no model has a selective-prediction figure. (3) The stale-law denominator of `slp_rate` still counts abstentions (as not stale); that is the registered reading, kept so that H1's figure does not move, with the range in `slp_under_abstention` as the diagnostic.
- **Closes when:** the operator signs the H4 wording at the tag, and a command writes the H4 reading from committed rows with a replay rule.

## 19. Prompts name their split; nothing gates `dev` against `val_cal` (D052) (not filed on GitHub)

- **Frame.** The opening line, document prefix, channels, closing request and company names are fixed per split, so every prompt names its split, and the closing request on `val_cal` is not the one on `test_frozen` (`data/manifests/heldout_dev_val_cal.json`, `split_frame`). Calibration fitted under one request is applied under another; the effect is unmeasured.
- **Repeat.** On the lane's tree one T1 `val_cal` item had the decision tuple of a `dev` item. After D046 none does (`heldout_levels`), but G-b still does not gate `dev` against `val_cal`, so nothing keeps it that way.
- **Not held out.** T1–T6 cluster identifiers recur across splits (`cluster_ids`); a cluster bootstrap resamples kinds of case, and the same kinds are in every split.
- **`test_frozen`.** Its levels against the other splits under D052's definitions are not measured; `data/manifests/leak_probe.json` has only the gate counts and a MinHash share with no baseline.
- **Since D058:** `make leak-probe-check` gates signature and decision-tuple overlap of `val_cal` against `dev`. The frame, the cluster identifiers and the `test_frozen` levels are as above.
- **A redesign exists and is not merged (D070).** Branch `contabench-wave2/prompt-split-leakage-redesign` renders every split with one frame and moves every input hash. It is left out of the integrated tree: its G-b evidence needs a build of `test_frozen` that only the operator can authorize (D058), its opening wording waits for the operator, and it makes every withdrawn pilot row pending. Nothing in this tree changed the frame.
- **Closes when:** a decision either unifies the frame across splits (prompts and input hashes move) or declares it kept and says so in the pre-registration draft; `dev` against `val_cal` is gated or G-b's scope is stated to exclude it; and the freeze procedure includes the held-out measurement of `test_frozen`.

## 20. Wave-2 rehearsal: built and dry-run, not collected (D053) (not filed on GitHub)

- **What exists:** configuration records, the staged plan with call counts, the C1 design, fixed wording for NG4, NG5 and NG6, provenance checks and a dry run on scripted answers (`src/contabench/rehearsal/`, `data/manifests/wave2_rehearsal_plan.json`).
- **What does not:** a recorded frontier model, price or budget (`data/rehearsal/wave2_config.json` is empty of them, so NG9 is not evaluable); a transport that can send a second turn; approved Portuguese wording for C1, C2, C3, the component system prompt and the S0 second turn; a definition of the S0 consistency gate where credits apply; any model answer.
- **Closes when:** the operator records at least two frontier models with prices and a budget and approves the wording and the collection in a `DECISIONS.md` entry; the transport is added and its rows pass `audit_rehearsal_rows` with mock rows refused; and the reading is recorded as an entry in the fixed wording, whatever the outcome.

## 21. Adversarial audit of the wave-0 head (D056) (not filed on GitHub)

- **Mutation run repeated in full on the wave-2 integrated tree (D073); seven mutants are caught only by regeneration gates.** `data/manifests/statute_mutants_report.json` decides every mutant of `scripts/statute_mutants.py` on the current `iss.py`, with the closing tests of D063 in the suite. `survivors` is M15 alone, which cannot change an answer and has a test that says why. Still open: the mutants under `killed_only_by_regeneration_gate` (M01, M14, M19, M22, M37, M41, M48). The whole suite was run on each, and every test that fails on them compares a committed file with a regeneration (`regeneration_gates` in the report), so they are caught as a change of output and no test states the rule each one breaks. `n_killed_by_behaviour_test` counts them. M36 and M38, on this list after D063, now fail a test that states a rule. The Guard G-b test was not run on any mutant because it builds `test_frozen`. The tests D063 added state what the engine does; they are not a comparison with a source.
- **The report can go stale without a gate noticing.** `scripts/statute_mutants.py --check` fails when a mutated file or the mutant list changed after the report; it is not part of `make validate`, and the run takes over an hour. The report of D063 was stale from D064 until D073.
- **The nine now fail a test that states their rule (D074); the report still lists them, because no new run was made.** `tests/test_regeneration_only_mutants.py` has one or more tests per mutant. `scripts/statute_mutants.py --regeneration-only` (`make statute-mutants-regeneration-only`) planted the nine again on the D074 tree with the two regeneration gates deselected; `data/manifests/statute_mutants_regeneration_only.json` names the tests each fails and has an empty `still_only_regeneration_gate`. Limits: only the engine test files were run and only these nine mutants were planted; the report's `killed_only_by_regeneration_gate` is unchanged and stays so until a full run. M38 already failed a test of D063 that was written after the run, so the list was one too long for the tree it described. The 7% and 12% interstate rates (M38) and the 19.5% internal rate of Paraná (M41) have no text in the statute corpus: their tests fix the engine's figure and check it against nothing. `ISS_CAP_RATE` (M37) is read only for dates through 2026; from 2027 the ceiling comes from the dated annexes, which no mutant of the list changes. No behaviour was found unreachable for any of the nine.
- **ISS readings that would move T4 and T5 gold:** situs of subitem 4.22 after ADI 5835; a Simples Nacional provider without withholding priced at the municipal rate. Neither is checked against a primary source.
- **ISS floor exception:** fixed in D064. `evaluate_iss` keeps a rate under 2% on 7.02, 7.05 and 16.01 (`tests/test_iss_floor_exception.py`); no gold moved. Left open by D064: whether the exception covers a nominal rate or only a benefit, the 2% raise outside art. 8º-A § 2º, a Simples Nacional rate under 2% under withholding, and the unread transitional articles of LC 157/2016.
- **T5 design:** three defect codes never occur in gold; a copy-`vISS` policy is right on the items priced at the ISS due and no floor arm measures it.
- **Details and counts:** `docs/ADVERSARIAL_AUDIT.md`, `data/manifests/adversarial_statute_audit.json`.
- **Closes when:** a new run of `make statute-mutants` on the current tree has an empty `killed_only_by_regeneration_gate` (the tests exist since D074; the run does not); A1 and A2 have a source in the corpus or go to the professional review (issue 1); the readings D064 left open on A3 go to the professional review (issue 1); T5 gold exercises every defect code or the unused codes leave the task; a copy-`vISS` floor is reported.

## 22. The Guard G-b evidence is stale and a new measurement is the operator's to authorize (D058) (not filed on GitHub)

- **What:** `data/manifests/leak_probe.json` is the file the wave-1 integration wrote (D057). Nobody has reproduced it. D058 added a guard to the generator, so the engine fingerprint moved and `make leak-probe-check` prints `stale`; the per-family item hashes of `dev` and `val_cal` did not move. Any later change under `src/contabench` keeps it stale.
- **Why it is left:** measuring G-b builds `test_frozen`. D058 counts that as an access and no session may take it on its own.
- **Operator decisions open:** (1) whether the accesses before D058 are accepted as they stand (D058 records them as a deviation from the session constraint and not as an event that spends the split); (2) when to authorize the one probe the freeze needs, on the final engine; (3) the seed decision of `docs/FREEZE.md`, which D058 does not take.
- **Not covered by the guard:** the family generators can be called directly; `eval-t1-real --split test_frozen` is a third of the real rulings and has its own interlock; `tests/test_tipi_ipi_check.py` draws amounts on the split's T1 grid.
- **Found by the wave-2 audit (D075):** a sentence that contained the authorization line with the entry's own id granted the access, a negation included; the line must now stand alone. Still open, for the operator: a grant cannot be withdrawn by a later entry; a grant is not spent by use, so one line authorizes any number of builds for its purpose; of two headings with one id the first is read. `docs/WAVE2_INTEGRATION_AUDIT.md` §1.
- **Closes when:** an entry carrying `AUTHORIZES-TEST-FROZEN-ACCESS: <id> leak_probe` exists, `make leak-probe DECISION=<id>` has been run on the engine to be tagged, its record is in `data/manifests/leak_probe_access.json`, and `leak-evidence-current` passes in `make freeze-check`.

## 23. Contract wording after D059: what the correction left open (D059) (not filed on GitHub)

- **Corrected:** `CONTRACTS.md` no longer promises that the Arm 2 tool runs Python in a sandbox and no longer says the six T6/T7 per-tax amounts are not scored (`tests/test_contracts_wording.py`).
- **Open:** the comment above `TRANSITION_COMPONENT_FIELDS` in `src/contabench/schema.py` omits the D033 reading, and editing it invalidates the RFB receipt. The arm name `arm2_code_tool` names a tool that does not exist. The T7 component reading is in every run summary, depends on what a model volunteers, and is not registered. `PRE-REGISTRATION.md` speaks of "tool budgets" across arms while one arm has a tool.
- **Closes when:** the comment is corrected in a change that reruns the live RFB comparison anyway; the arm is renamed, or the label is kept by a decision, in an entry that regenerates the arm manifest; and the pre-registration, before it is tagged, either registers the component reading with the prompt that asks for it or calls it exploratory, and states the tool budget of the one arm that has one.

## 24. Planalto source hashes: the eleven corpus pages are pinned; other Planalto pages are not (D061) (not filed on GitHub)

- **State (D061): closed for the pages of `data/statutes/corpus.json`.** `data/manifests/planalto_source_hashes.json` keeps the raw-fetch hash and adds a token-stripped hash and a text hash that a refetch reproduces; `data/manifests/planalto_live_recheck.json` is the record of one refetch.
- **Still open:** the Planalto pages read by `scripts/verify_ipi_tipi.py` (Decreto 12.549/2025, Decreto 12.665/2025, Lei 12.546/2011; rows S19 to S21 of `DATA_SOURCES.md`) are recorded by a raw-hash prefix only, which the F5 token makes unrepeatable. The raw pages are not committed, so a clean checkout checks the manifest against synthetic pages and `corpus.json`, not against the real bytes. The text hash was run under six CPython versions by hand; no artifact records that.
- **Closes when:** that script records `page_hashes` for its Planalto pages, and either the raw pages are archived somewhere a clean checkout can read or CI runs `make planalto-hashes-live`.

## 25. Arm harnesses after the hostile pass (D067) (not filed on GitHub)

- **Two parsers are not the strict one.** `eval/t1_real.py` and `rehearsal/dryrun.py` call `json.loads` directly: a repeated key or `NaN` is read there.
- **A JSON number is an amount.** `{"primary_tax_brl": 12.5}` is read through the float's text, although the prompt asks for a string. No withdrawn pilot row wrote one. Measured in D075: the number `1E2` is read as 100.0 while the string `"1E2"` is refused, and a number with more digits than a float holds is changed without a refusal.
- **Calculator.** A `#` comment is accepted. Which text is a syntax error is decided by the running interpreter's `ast`, so a refusal code may differ between the two interpreters of the CI matrix; replay would report it as a trace that differs.
- **Budget.** The Arm 2 conversation budget is enforced from the `completion_tokens` the provider reports. Whether that count includes reasoning tokens is the provider's choice and is not checked.
- **Scripted rows.** A row written through `completion_fn` or `chat_fn` under a real model name differs from a model's only by `provenance: null`. `audit-provenance --strict` is required for `test_frozen` alone.
- **Cost.** `list_cost_usd` is a float sum rounded to four places. A call whose HTTP exchange fails leaves no usage row; only completed calls are on file.
- **Named-defect report rerun on the integrated tree (D071).** `data/manifests/named_defects_report.json` is of `7cb6cfd`, all rows. Open from it: the rows under which no test outside `byte_change_gates` and outside `tests/test_adversarial_validation.py` fails are caught as a change to a fingerprinted file and by the adversarial tests only; and S12 (a missing prediction skipped in the scoring loop of `eval/loss.py`) fails no test but the byte-change gates, because since D068 a second lookup in `score_predictions` raises the same `KeyError`. The defect list was not changed to replace S12. **S12 after D072:** the loop raises `MissingPredictionError` and the second lookup is gone; the S12 row was rerun alone on `4148cf8` and fails two tests of `tests/test_missing_prediction.py` and its adversarial test besides the gates. The other rows are still of `7cb6cfd` and were not rerun after `eval/loss.py` changed.
- **Arm 1a.** Parameters untuned, retrieval misses most gold-rule text on T6 and T7 (issue 10); unchanged here.
- **T1-Real rows (D075).** Replay now refuses a `results/t1_real` row whose stored code or abstention differs from `parse_ncm` of its text; before, `replay --write` rebuilt the summary from an edited row. The reader is still the non-strict one. Every committed row equals its parse; in one of the three files some answers carry the object inside other text, which the strict reader of the arms would refuse. `docs/WAVE2_INTEGRATION_AUDIT.md` §2.
- **Closes when:** the two parsers use `strict_json` or are declared out of Guard G-e; the amount type is fixed in a decision before the tag; the calculator's grammar is checked by its own tokenizer or the interpreter is pinned for collection and replay; `--strict` provenance is required for every model run under `results/llm_runs`.

## 26. The item number printed in a prompt gives away gold (D069) (not filed on GitHub)

- **What:** `src/contabench/generators/suite.py` chooses the case by the item's position `i` (the T1 code, the T2 mode and `issuer_is_retailer`, the T3 pattern, the T4 and T5 service item, the T5 planted defect `i % 5`, the T6 date, the T7 export control) and prints `i` in the document reference and in the company name. The code is the same for every split, and `dev` is public with its gold.
- **Measured, `dev` to `val_cal`** (`data/manifests/index_leak_audit.json`, `make index-leak-audit`; integer counts, no fact of the item read): the number class and the date give T5 `is_valid` on `100` of `100` items and `defect_codes` on `95`; copying the `dev` item of the same number gives T1 `ncm_8` on `100` of `100`, T3 `annex` on `85`, T5 `defect_codes` on `76`. A copy of any `dev` item, blind to the number, gets `is_valid` on `5432` of `10000` pairs, `defect_codes` on `2252`, `ncm_8` on `670`, `annex` on `3006`.
- **What it does not show:** on T1, T3 and T4 the same answer also follows from a fact the prompt gives (the 15 descriptions, the activity, the service item recur across splits; issue 19), so the number adds a second route there. On T5 the number replaces the audit itself. No model was tested for using it. `test_frozen` was not generated; the channel is there by construction and its size is unmeasured.
- **Why G-b misses it:** the decision tuple leaves out names and document identifiers, which is where the number is.
- **Not fixed here:** removing it changes every prompt, so every `inputs_sha256`, the review pack and every withdrawn pilot row move. That is one change on one branch.
- **Closes when:** the printed number no longer orders the cases (a seeded permutation of the printed number, or cases drawn instead of cycled) and the audit's same-number counts fall to the number-blind level, in an entry that names the hashes that moved; or the number is kept and a number-only floor arm is reported beside the others, with the pre-registration draft saying so. Either before the tag.

## 27. `fields` are compared more loosely than D010 says (D075) (not filed on GitHub)

- **What:** `src/contabench/eval/loss.py::_norm_field` strips hyphens and outer blanks, reads the strings `true` and `false` as booleans and compares numbers by their `str`, beyond the "dots, case and list order only" of D010. A JSON float loses its point, so `1.0` equals the string `10` and `5.0` does not equal `5`. `docs/WAVE2_INTEGRATION_AUDIT.md` §3.
- **Reach:** `fields_accuracy` of every arm and the field comparison of `validators/review_score.py`. No amount passes through it. No committed model-arm result exists (D043), so no committed figure is known to depend on it; that was not measured on the withdrawn rows.
- **Why it is left:** it is the scorer. Which equivalences are wanted (a string for a boolean, a float for an integer, a hyphen in a code) is a choice of the answer contract, and it belongs in an entry before the tag.
- **Closes when:** an entry fixes the accepted types per field and the function and D010's sentence agree, with a test for each equivalence kept and each refused; or the entry declares the present behaviour as the contract.

## 28. The claims gate does not see some ways of writing a number (D075) (not filed on GitHub)

- **What:** `src/contabench/audit/claims_gate.py::document_problems` lets a line pass with no claim cited when the number is a four-digit count between 1900 and 2099 (masked as a year), is glued to a colon before it or to a letter, hyphen or slash after it, follows the word item, section, gate or wave, opens a line before a space, or is spelled in words. `docs/WAVE2_INTEGRATION_AUDIT.md` §4 lists the lines tried.
- **Reach:** the six documents of `gated_documents` in `data/claims/claims.json`. A coarse pattern search of them found two DOIs and no measurement written in one of these forms; the documents were not read line by line for it. `scripts/claims_mutation.py` changes values the gate already reads and does not measure this.
- **Why it is left:** narrowing a mask changes which committed lines fail, and what counts as a year or a reference is the gate's contract.
- **Closes when:** `docs/CLAIMS.md` states the forms the gate does not read, or the masks are narrowed with a test line for each form, in an entry that names the committed lines that had to change.

## 29. Two edges of the Simples engine are decided by the code and by no entry (D075) (not filed on GitHub)

- **What:** in `src/contabench/rules/simples.py`, (a) the established-firm Fator R is compared with the threshold after rounding to six places, so a ratio just under it that rounds up goes to Anexo III, while the start-of-activity branch compares before rounding; (b) the engine never reads `CEILING_BRL` and an RBT12 above the last bracket's bound is priced in the sixth bracket with no step and no refusal; (c) the T3 target sentence says "total devido no mês" for an amount that leaves out the ICMS or ISS collected outside the DAS above the sublimit. `docs/WAVE2_INTEGRATION_AUDIT.md` §6.
- **Reach:** no `dev` or `val_cal` gold value depends on (a) or (b); `tests/test_simples_official_examples.py::test_no_gold_sits_on_the_two_open_simples_edges` fails if one comes to. Not measured on `test_frozen`. (c) is wording: what the sentence defines is what is scored.
- **Why it is left:** each is a statement about the law, and no primary text was read for it here.
- **Closes when:** an entry citing the text fixes the comparison in both branches and either refuses a revenue above the limit or models it, with the two tests changed to match; and the T3 target sentence either names what it leaves out or the entry says the present wording stands. A change to the sentence moves every T3 prompt and is reported as such.
