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

## 14. Two gold fixes are written and not merged (D036) (not filed on GitHub)

- **Imposto Seletivo in the ICMS base.** From 2027 to 2032 the engine prices ICMS on the net price alone for T6/T7 goods with a selective category; the excerpt under `LC87_ART13_ICMS_POR_DENTRO` says the selective tax is in the base. The fix is on branch `contabench-wave0/gold-is-icms-base`. Affected at 100 items per family: 22 `dev` and 14 `val_cal` items, all T6.
- **T2 step-down.** Issue 13, first item. The fix is on branch `contabench-wave0/gold-t2-stepdown`. Affected: 31 `dev` and 31 `val_cal` items.
- **Size and disclosure (D037).** 53 of 910 `dev` items and 45 of 910 `val_cal` items have known-wrong gold, above the 2% of Guard G-a; 3 of the 110 `dev` pilot items and 4 of the 110 `val_cal` pilot items are among them. Ids and counts are in `data/manifests/known_gold_defects.json` (`scripts/known_gold_defects.py`), and `README.md` states them under the floor table, in the pilot notes and in the open gates. `tests/test_known_gold_defects.py` rebuilds the manifest and fails when a count reaches zero, so the disclosure cannot outlive a fix. The Imposto Seletivo defect still has no test of the law itself; the manifest only counts it.
- **Why they wait:** each changes prompts or gold of pilot items, and `make replay` then fails on the committed pilot summaries. No model call was allowed in the integration.
- **Closes when:** both lanes are merged together with a pilot collected against the corrected prompts and gold, and `make replay` passes. The README paragraphs, the manifest, its script and its test are deleted in the same change.
