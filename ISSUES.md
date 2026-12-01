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

- All three pilot models are low-cost ones reached through one gateway; frontier models are not in it.
- Every run uses the same first 10 items per family; nothing varies the sampled items.
- Within those 10, the one 2025 Fator R item is below the threshold and the one 2027 item above it (D020), so the pilot cannot separate date from side.
- Abstention was never exercised and no SLP was observed on T7, so the selective-prediction and SLP analyses are unrehearsed on real output.
- `opencode-go/glm-5.3-flash` lost 50 of 110 closed-book answers, 22 of 110 statute-text answers and 37 of 120 T1-Real rulings to the 32,000-token budget (D023, D025). A rerun with a larger `--max-tokens` would be a new row.
- Arms `arm1a_rag`, `arm2_code_tool` and `arm3` have no pilot run.
- **Closes when:** at least one frontier model and the remaining arms have a `val_cal` run, and a run with a different item subset exists.

## 11. Freeze and confirmatory run (#13)

- **Order:** issues 1 and 3 closed or explicitly waived in `DECISIONS.md`; then tag `prereg-v1`; then `contabench eval-llm` on `test_frozen` (seed 999) once per model and arm.
- `test_frozen` has never been scored.

## 12. Partial run files remain in pushed history (#14)

- **What:** commit `e65f8c9` included 13 partial run files under `results/llm_runs/`; `dc89a2d` removed them from the tree, but they are still in the history on `origin/main`.
- **Closes when:** the history is rewritten and force-pushed, or it is decided to leave them (the repo is private and the files hold only model answers to synthetic items).

## 13. Cross-family rate consistency: three gaps the test holds open (D035)

- **T2 ignores ADCT art. 128.** ICMS is priced at the full rate in 2029–2032 (31 `dev` items). Owned by the T2 step-down fix; `T2_STEPDOWN_OPEN` in `tests/test_rate_consistency.py` is strict and must be deleted with the fix.
- **T2 cites `EC87_2015_DIFAL` from 2033**, after ICMS is extinct and with `difal_required` false. No item is dated 2033. `T2_DIFAL_CITATION_OPEN` is strict.
- **T1 items dated 2025 cite `LC214_REDUCED_RATES_ANNEXES`**, in force from 2026. Changing it changes T1 proofs and the review pack.
- **How the test holds them (D037).** The suite reports 10 expected failures, all in `tests/test_rate_consistency.py` and all added by D035. Six are parameters under the two strict markers (`T2_STEPDOWN_OPEN` for 2029 to 2032, `T2_DIFAL_CITATION_OPEN` for 2033 and 2034): a fix makes the suite fail until the marker is deleted. Four are `pytest.xfail(...)` calls inside `test_generated_gold_carries_the_same_proportion` and `test_generated_proofs_cite_only_rules_in_force` (`dev` and `val_cal` each): they are not strict, and each turns into a pass when its defect is gone. The T1 citation gap has no marker, only the second of those calls.
- **Not law, only agreed between families:** the IBS proportion of the reference rate in 2029–2032.
- **Closes when:** both markers and both `pytest.xfail` calls are gone from the test and the IBS proportion has a source in the corpus or a line in `CONTRACTS.md` "Conventions That Are Not Law".

## 14. One gold fix is merged and its statute-text pilot rows are stale; one is not merged (D036, D039) (not filed on GitHub)

- **Imposto Seletivo in the ICMS base: merged on branch `contabench-wave0/merge-is-gold` (D039).** T6 gold changed on the items in `data/manifests/gold_diff_d039.json`. The closed-book pilot summaries were re-scored from the committed answers. The eight statute-text summaries were not: the T6 context gained a rule, their T6 answers were given to the old prompt, and `make replay` fails on them (80 answers missing). The engine refuses a service with a selective category while ISS is due, and Zona Franca IPI together with Imposto Seletivo inside the ICMS base.
- **T2 step-down.** Issue 13, first item. The fix is on branch `contabench-wave0/gold-t2-stepdown` and is not in this branch.
- **Why the T2 fix waits:** it changes T2 prompts of pilot items, and `make replay` then fails on more pilot summaries. No model call was made in either merge.
- **Closes when:** the T2 lane is merged, the missing pilot answers are collected against the corrected prompts and gold (or the operator withdraws the affected runs in a `DECISIONS.md` entry), `make replay` passes, and each refused T6 case has a source in the corpus with a test or is declared out of scope in `CONTRACTS.md`.

## 15. T2 after the art. 128 fix (D040) (not filed on GitHub)

- **Pilot:** the T2 answers of every committed pilot run were given to the prompt as it was before D040 and are not re-collected (`data/manifests/t2_stepdown_gold_diff.json`, `pilot_answers_superseded`).
- **Stake:** the T2 amount is value times rate for every issuer, a reference stake and not the ICMS due (Simples Nacional, substitution, DIFAL and single-phase fuel are not priced).
- **Reading:** the step-down is applied to the interstate rates as well as to the internal rate; no implementing act was read.
- **Closes when:** a run collected after D040 replaces the pilot rows, and the professional review (issue 1) covers T2 items dated 2030 and says whether the stake and the reading stand.
