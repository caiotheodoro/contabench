# Open Issues

This repo has no GitHub remote, so follow-ups are tracked here. Each one names what closes it. `README.md` "Remaining Pre-Freeze Gates" is the summary; `DECISIONS.md` has the reasoning.

## 1. Blinded professional review of 200 items (blocks the freeze)

- **What:** `data/manifests/cpa_blinded_pack.jsonl` has no reviewer. Guard G-a needs an error rate under 2% from a CRC accountant or tax attorney.
- **Why it matters:** every gold error so far (D008–D018) was found by reading answers against primary sources, in rules no government calculator checks.
- **Closes when:** a reviewer's marks are committed and the error rate is computed from them. The pack was regenerated on 2026-11-26 (D017, D018); send the current file.

## 2. Anchor A: ingest real CFC exam items (H6 suspended, D006)

- **What:** no public CFC item is in the repo; the generator's anchor pairs are synthetic placeholders.
- **Closes when:** real items with source and licence are in `data/anchor/`, or H6 is removed from the pre-registration draft.

## 3. Replace the provisional 2027 start-of-activity rule (D017)

- **What:** `RFB_PR_SN_START_OF_ACTIVITY_2027` rests on RFB's Q&A item 5.4.2. The Q&A says CGSN Resolution 140 is still to be amended.
- **Closes when:** the amended resolution is the excerpt in `data/statutes/corpus.json`, the rule is `verified`, and the engine matches it.

## 4. Simples rules still not modelled in T3

- Through 2026 the engine treats `months_active = 12` as an established firm; RFB's Q&A 5.4.1 says month 12 is still a start-of-activity month. The generator never produces it.
- Segregation items take `rbt12_brl` as a given and are all dated 2025; from 2027 the split of the DAS among taxes changes (CBS and IBS), which the tables do not carry.
- Whether the first-bracket rule changes Fator R in months 1 and 2 from 2027 is not stated in the Q&A.
- From 2027, `months_active` of 12 or 13 with `rbt12_brl` and no history raises; a Fator R firm in its first 13 months raises on a short payroll history, and in months 1 and 2 gets Fator R 0 (Anexo V) without a source saying so. The generator produces none of these.
- **Closes when:** each has a source and a test, or a line in `DECISIONS.md` saying it stays out.

## 4b. Every 2027 Fator R item sits above the threshold (found in review, 2026-11-26)

- **What:** in `generate_t3_simples` the date and the side of the 28% threshold both follow the item index, so all Fator R items dated 2027 have 0.282 (Anexo III) and all dated 2025 have 0.278 (Anexo V). Date and side are confounded.
- **Closes when:** the side is drawn independently of the date (for example from `(i // 10) % 2`), the items are regenerated, and the pilot's Fator R answers are collected again.

## 5. Cigarette IPI is an assumption (D018)

- **What:** the TIPI gives 300% for `2402.20.00` on a base fixed by separate legislation; T1 uses 30% on the invoiced value.
- **Closes when:** the cigarette regime is modelled from its statute, or the code leaves `NCM_CLIFF_TABLE`.

## 6. TIPI "Ex" exceptions and dated rates (D018)

- **What:** `scripts/verify_ipi_tipi.py` compares base rows only. Cars `8703.23.10` have an exception at 9.78% and a new base rate from 2025-11-01 (Decreto 12.549/2025); medical instruments `9018.90.99` have several exceptions at 0%.
- **Closes when:** the table holds a rate per date and exception, or T1 descriptions are worded so only the base row can apply. Needed before any T1 item using IPI is dated after 2025-10-31.

## 7. T2 codes that rest on a 2014 RFB Q&A (D015)

- **What:** several CST PIS/COFINS choices come from RFB's EFD-Contribuições Q&A of 2014; no newer official source was found.
- **Closes when:** a current official source confirms or corrects them, or the professional review (issue 1) covers those items.

## 8. T6 `legacy_ipi_rate` and T5 exposure weights are conventions

- **What:** T6 takes a 9.75% IPI rate as a given input; T5 prices defects with weights chosen for this benchmark.
- **Closes when:** each is sourced, or stated as a convention in `CONTRACTS.md` and the pre-registration.

## 9. T1-Real has nothing after any model's training cutoff (D016)

- **What:** the newest rulings in RFB's Ceclam compendium are numbered 2025. RFB's rulings search API would give publication dates, but access to it was not approved in the session that built the collector.
- **Closes when:** rulings with publication dates after a tested model's cutoff are collected, and T1-Real is proposed as a hypothesis in a new pre-registration version.

## 9b. Finish the prompt-variant and third-model runs (D019)

- **What:** `eval-llm` for prompt variants 1 and 2 (`opencode-go/deepseek-v4.1-flash`, `val_cal`, seed 0, arms `arm0_parametric` and `arm1b_oracle_statute`), the same two arms for `opencode-go/glm-5.3-flash`, and `eval-t1-real` on `dev` for that model. Seven runs at once hit the gateway's rate limit (HTTP 429) on 2026-11-26 and none finished.
- **How:** two runs at a time, four workers each, as the earlier runs were; the README generator then needs its prompt-variant paragraph back.
- **Closes when:** each run has a committed summary and the README table carries its row.

## 10. Pilot width

- All three pilot models are low-cost ones reached through one gateway; frontier models are not in it.
- Every run uses the same first 10 items per family; nothing varies the sampled items.
- Abstention was never exercised and no SLP was observed on T7, so the selective-prediction and SLP analyses are unrehearsed on real output.
- Arms `arm1a_rag`, `arm2_code_tool` and `arm3` have no pilot run.
- **Closes when:** at least one frontier model and the remaining arms have a `val_cal` run, and a run with a different item subset exists.

## 11. Freeze and confirmatory run

- **Order:** issues 1 and 3 closed or explicitly waived in `DECISIONS.md`; then tag `prereg-v1`; then `contabench eval-llm` on `test_frozen` (seed 999) once per model and arm.
- `test_frozen` has never been scored.
