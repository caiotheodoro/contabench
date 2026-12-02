# Open Issues

Follow-ups are tracked as GitHub issues on `caiotheodoro/contabench`; this file mirrors them, with the issue number in each heading. Each one names what closes it. `README.md` "Remaining Pre-Freeze Gates" is the summary; `DECISIONS.md` has the reasoning.

## 1. Blinded professional review of 200 items (blocks the freeze) (#1)

- **What:** `data/manifests/cpa_blinded_pack.jsonl` has no reviewer. Guard G-a needs an error rate under 2% from a CRC accountant or tax attorney.
- **Why it matters:** every gold error so far (D008–D018) was found by reading answers against primary sources, in rules no government calculator checks.
- **Closes when:** a reviewer's marks are committed and the error rate is computed from them. The pack was regenerated on 2026-11-27 (D017, D018, D020); send the current file.

## 2. Anchor A: ingest real CFC exam items (H6 suspended, D006) (#2)

- **What:** no public CFC item is in the repo; the generator's anchor pairs are synthetic placeholders.
- **Closes when:** real items with source and licence are in `data/anchor/`, or H6 is removed from the pre-registration draft.

## 3. Replace the provisional 2027 start-of-activity rules with the resolution's text (D017, D025) (#3)

- **What:** `RFB_PR_SN_START_OF_ACTIVITY_2027` and `RFB_CURSO_SN_FATOR_R_START_2027` rest on RFB's Q&A item 5.4.2 and on an RFB course slide about Resolução CGSN 190/2026. The resolution itself is on RFB's normas site (`link.action?idAto=152832`; compiled Resolução CGSN 140 at `idAto=92278`), which is rendered by scripts and was not read.
- **Closes when:** the resolution's text is the excerpt in `data/statutes/corpus.json`, both rules are `verified`, and the engine matches it. A person saving the two pages as HTML or PDF into `data/statutes/raw/` is enough to start.

## 4. Simples cases the engine refuses (D024, D025) (#4)

- Fator R during a start of activity, except months 1 and 2 from 2027: needs Resolução CGSN 140 art. 26 as amended (same pages as issue 3).
- Revenue segregation dated 2027 or later: needs the split of the DAS among taxes that applies from 2027.
- The totals of the Simples tables from 2027 are taken as unchanged; not checked against the amended annexes.
- **Closes when:** each has a source in the corpus and a test, and the engine stops raising for it.

## 5. Cigarette IPI is an assumption (D018) (#6)

- **What:** the TIPI gives 300% for `2402.20.00` on a base fixed by separate legislation; T1 uses 30% on the invoiced value.
- **Closes when:** the cigarette regime is modelled from its statute, or the code leaves `NCM_CLIFF_TABLE`.

## 6. TIPI "Ex" exceptions and dated rates (D018) (#7)

- **What:** `scripts/verify_ipi_tipi.py` compares base rows only. Cars `8703.23.10` have an exception at 9.78% and a new base rate from 2025-11-01 (Decreto 12.549/2025); medical instruments `9018.90.99` have several exceptions at 0%.
- **Closes when:** the table holds a rate per date and exception, or T1 descriptions are worded so only the base row can apply. Needed before any T1 item using IPI is dated after 2025-10-31.
- **Guard:** `tests/test_tipi_ipi_check.py` fails if the T1 generator dates an item that charges IPI on or after 2025-11-01. Today the only such date is 2025-06-15.

## 7. T2 codes that rest on a 2014 RFB Q&A (D015) (#8)

- **What:** several CST PIS/COFINS choices come from RFB's EFD-Contribuições Q&A of 2014; no newer official source was found.
- **Closes when:** a current official source confirms or corrects them, or the professional review (issue 1) covers those items.

## 9. T1-Real has nothing after any model's training cutoff (D016) (#10)

- **What:** the newest rulings in RFB's Ceclam compendium are numbered 2025. RFB's rulings search API would give publication dates, but access to it was not approved in the session that built the collector.
- **Closes when:** rulings with publication dates after a tested model's cutoff are collected, and T1-Real is proposed as a hypothesis in a new pre-registration version.

## 10. Pilot width (#12)

- The model-arm pilot is withdrawn (D043, issue 14); what follows describes the runs as they were made and what a new collection inherits.
- All three pilot models are low-cost ones reached through one gateway; frontier models are not in it.
- Every run uses the same first 10 items per family; nothing varies the sampled items.
- Within those 10, the one 2025 Fator R item is below the threshold and the one 2027 item above it (D020), so the pilot cannot separate date from side.
- Abstention was never exercised and no SLP was observed on T7, so the selective-prediction and SLP analyses are unrehearsed on real output.
- `opencode-go/glm-5.3-flash` lost 37 of 120 T1-Real rulings to the 32,000-token budget (D023, D025). Its model-arm runs lost answers the same way; those counts were in the summaries withdrawn under D043 and are not restated here. A rerun with a larger `--max-tokens` would be a new row.
- Arms `arm1a_rag`, `arm2_code_tool` and `arm3` have no pilot run.
- **Item subsets (D052).** Five seeded replicates of 10 units per family are registered on `dev` and `val_cal` beside the pilot's `first10` (`data/manifests/item_subsets.json`, `docs/SAMPLING.md`), and `contabench eval-llm --item-subset r1` runs one. The manifest shows what the choice of items does to the floor arms. No model has answered a replicate.
- **Closes when:** at least one frontier model and the remaining arms have a `val_cal` run, and a model-arm run on a replicate other than `first10` exists.

## 11. Freeze and confirmatory run (#13)

- **Order:** issues 1 and 3 closed or explicitly waived in `DECISIONS.md`; then tag `prereg-v1`; then `contabench eval-llm` on `test_frozen` (seed 999) once per model and arm.
- `test_frozen` has never been scored.

## 12. Partial run files remain in pushed history (#14)

- **What:** commit `e65f8c9` included 13 partial run files under `results/llm_runs/`; `dc89a2d` removed them from the tree, but they are still in the history on `origin/main`.
- **Closes when:** the history is rewritten and force-pushed, or it is decided to leave them (the repo is private and the files hold only model answers to synthetic items).

## 13. Cross-family rate consistency: three gaps the test holds open (D035)

- **T2 ignores ADCT art. 128.** Fixed by D040, merged under D041; `T2_STEPDOWN_OPEN` is deleted from `tests/test_rate_consistency.py`.
- **T2 cites `EC87_2015_DIFAL` from 2033**, after ICMS is extinct and with `difal_required` false. No item is dated 2033. `T2_DIFAL_CITATION_OPEN` is strict.
- **T1 items dated 2025 cite `LC214_REDUCED_RATES_ANNEXES`**, in force from 2026. Changing it changes T1 proofs and the review pack.
- **How the test holds them (D037, D041).** With the T2 fix merged the suite reports 4 expected failures, all in `tests/test_rate_consistency.py`. Two are parameters under the strict marker `T2_DIFAL_CITATION_OPEN` (2033 and 2034): a fix makes the suite fail until the marker is deleted. Two are the `pytest.xfail(...)` call inside `test_generated_proofs_cite_only_rules_in_force` (`dev` and `val_cal`): not strict, and each turns into a pass when the T1 citation gap is gone. The T1 citation gap has no marker, only that call.
- **Not law, only agreed between families:** the IBS proportion of the reference rate in 2029–2032.
- **Closes when:** the remaining marker and the remaining `pytest.xfail` call are gone from the test and the IBS proportion has a source in the corpus or a line in `CONTRACTS.md` "Conventions That Are Not Law".

## 14. The pilot is withdrawn; no model-arm number exists on the current gold (D036, D039, D040, D041, D042, D043) (not filed on GitHub)

- **Imposto Seletivo in the ICMS base (D039).** Merged. T6 gold changed on the items in `data/manifests/gold_diff_d039.json`. The engine refuses a service with a selective category while ISS is due, and Zona Franca IPI together with Imposto Seletivo inside the ICMS base.
- **T2 step-down (D040).** Merged. Issue 13, first item; issue 15. T2 gold and prompts changed on the items in `data/manifests/t2_stepdown_gold_diff.json`.
- **What failed, and what was done (D043).** `240` committed pilot answers in `16` runs were given to prompts this tree no longer renders (`data/manifests/recollection_inventory.json`, `totals.both`), so `make replay` refused all `16` summaries. The collection was attempted on 2026-12-01 and refused by the provider's weekly limit (HTTP 429, D042). The operator chose D042's choice (e): the `16` summaries are removed from the tree and the README pilot table and the claims read from it are gone. The answer rows and usage sidecars are unchanged under `data/withdrawn/pilot_d043/llm_runs/`. `data/manifests/pilot_withdrawal.json` names every file, the pending answers, the gold each arm was scored against and the refusals. No model call was made.
- **State now:** `make replay` passes on 5 artifacts (floors, card, three T1-Real runs) and `data/manifests/replay_receipt.json` is current. No accuracy, EFL, calibration or T7 figure for any model is published. The withdrawn summaries are in history at `95465d7`; they are stale and on mixed gold.
- **Not merged:** commit `59c5e3d` of `contabench-wave0/merge-t2-gold`, which collected the 160 T2 answers from a model on a tree without the Imposto Seletivo fix. Its rows are not in this branch.
- **What the withdrawal costs:** the pipeline (harness, scorer, calibration, T7 decomposition) has not produced a committed model-arm summary on the current gold. T1-Real is the only committed model output.
- **Closes when:** the pending answers are collected in the order `docs/RECOLLECTION.md` gives, starting with `python scripts/pilot_withdrawal.py restore`, with the operator's approval; `make replay` passes with the summaries back; a `DECISIONS.md` entry reverses D043; and each refused T6 case has a source in the corpus with a test or is declared out of scope in `CONTRACTS.md`. Or: the operator decides the pilot is not to be collected again and a new run design replaces it.

## 15. T2 after the art. 128 fix (D040) (not filed on GitHub)

- **Pilot:** the T2 answers of every committed pilot run were given to the prompt as it was before D040 and are not re-collected (`data/manifests/t2_stepdown_gold_diff.json`, `pilot_answers_superseded`). The pilot summaries are withdrawn for that reason among others (D043, issue 14).
- **Stake:** the T2 amount is value times rate for every issuer, a reference stake and not the ICMS due (Simples Nacional, substitution, DIFAL and single-phase fuel are not priced).
- **Reading:** the step-down is applied to the interstate rates as well as to the internal rate; no implementing act was read.
- **Closes when:** a run collected after D040 exists, and the professional review (issue 1) covers T2 items dated 2030 and says whether the stake and the reading stand.

## 16. Prompts name their split; one `dev` case recurs in `val_cal` (D052) (not filed on GitHub)

- **Frame.** The opening line, document prefix, channels, closing request and company names are fixed per split, so every prompt names its split, and the closing request on `val_cal` is not the one on `test_frozen` (`data/manifests/heldout_dev_val_cal.json`, `split_frame`). Calibration fitted under one request is applied under another; the effect is unmeasured.
- **Repeat.** One T1 `val_cal` item has the decision tuple of a `dev` item (`heldout_levels`). G-b does not gate `dev` against `val_cal`.
- **Not held out.** T1–T6 cluster identifiers recur across splits (`cluster_ids`); a cluster bootstrap resamples kinds of case, and the same kinds are in every split.
- **`test_frozen`.** Its levels against the other splits under D052's definitions are not measured; `data/manifests/leak_probe.json` has only the gate counts and a MinHash share with no baseline.
- **Closes when:** a decision either unifies the frame across splits (prompts and input hashes move) or declares it kept and says so in the pre-registration draft; the repeat is removed or G-b's scope is stated to exclude `dev` against `val_cal`; and the freeze procedure includes the held-out measurement of `test_frozen`.
