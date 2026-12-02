# Hostile audit of the wave-1 integrated head

Base: `f0e8fd4` (D057). Recorded in `DECISIONS.md` D058 and `ISSUES.md` 22. Read after the wave-1
verifier's report, which found the branch fit as an integration base and not ready to tag.

No engine, schema, generator, gold, result or statute file was changed. The RFB receipt,
`gold_hashes.json` and `replay_receipt.json` are untouched. `test_frozen` was not generated.
No model was called. `make validate` was not run (shared machine, by instruction).

Two kinds of statement are kept apart, as in `docs/ADVERSARIAL_AUDIT.md`:

- **Checked here:** against code, generated `dev` and `val_cal` items, or a committed file.
- **Reading:** the auditor's reading of the law with no primary text consulted. A lead only.

## 1. New finding: the item number in a prompt is a gold channel

Checked here. Every count is a key of `data/manifests/index_leak_audit.json`
(`scripts/index_leak_audit.py`, `make index-leak-audit`); `tests/test_index_leak_audit.py` fails
if the file differs from a recount.

- `generators/suite.py` picks the case by position: `ncms[i % len(ncms)]` (T1), `i % 3` and
  `(i // 3) % 2` (T2), `i % 5` and `i % 10` (T3), `service_codes[i % len(service_codes)]` (T4,
  T5), `defect_mode = i % 5` (T5), `dates[i % len(dates)]` (T6), `i % 4` (T7 export control).
- The same `i` is printed in every prompt (`target_prompts_printing_the_number` equals the item
  count in every family): the document reference and the company name.
- The policies read the printed number, and in one case the date, and nothing else. They are fit
  on `dev` gold and counted on `val_cal`.

| Family, field | Number-only policy | Hits on `val_cal` | Number-blind copy of a `dev` item (hits over all pairs) |
|---|---|---|---|
| T5 `is_valid` | majority by number class and date | `100` of `100` | `5432` of `10000` |
| T5 `defect_codes` | majority by number class and date | `95` of `100` | `2252` of `10000` |
| T5 `defect_codes` | copy the `dev` item of the same number | `76` of `100` | `2252` of `10000` |
| T1 `ncm_8` | copy the `dev` item of the same number | `100` of `100` | `670` of `10000` |
| T3 `annex` | copy the `dev` item of the same number | `85` of `100` | `3006` of `10000` |
| T4 `withholding_required` | majority by number class and date | `91` of `100` | `6680` of `10000` |
| T7 `primary_tax_brl` | copy the `dev` item of the same number | `65` of `310` | `4226` of `96100` |

What the table does and does not say:

- The amounts are not given away except where gold is zero (a valid T5 document, an export).
  T2, T6 and the T3 amount show little or nothing; the rows are in the manifest.
- On T1, T3, T4 and T7 the fact that decides the field is also in `DADOS` and recurs across
  splits (`ISSUES.md` 19), so the number is a second route to an answer the facts already give.
- On T5 it is not: whether the document has a defect is what the item asks, and `i % 5` answers
  it. With the date, the number class has no error on `is_valid`.
- Guard G-b cannot see it. Its tuple leaves out names and document identifiers.
- No floor arm reads the number, so the README floor table does not show this level.
- `test_frozen` is built by the same code. Its size there is not measured, and no model was
  tested for using the channel. It is an exposure, not an observed effect.

Not fixed. The fix moves every prompt and with it every input hash, the review pack and every
withdrawn pilot row; it belongs on one branch, before the tag (`ISSUES.md` 22).

## 2. Corrections made

| # | What | Kind |
|---|---|---|
| C1 | D057 names `tests/test_tipi_ipi_check.py::test_no_t1_item_charges_ipi_after_the_checked_tipi_date`. No such test is in the tree. One test builds `test_frozen` items, not two. Corrected by D058; README line 7 now names the one test. | Checked here |
| C2 | README line 7 omitted `review-pack-check` from the steps of `make validate`. Added, in the order of the `Makefile`. | Checked here |
| C3 | `make withdrawal-check` printed the manifest's pending count only. It now prints that count and the count with `data/manifests/pilot_pending_amendments.json`. The manifest is not rewritten. | Checked here |

## 3. Checked and found as stated

- **Prompt and gold.** `statute_context` on an item lists the rules of its own proof. No module
  under `src/contabench/harness` reads it into a prompt; it appears in the schema, in the
  `inputs_sha256` key list and in the review pack's list of withheld keys.
- **Withdrawal framing.** The README carries no model-arm row. `results/` holds the floors and
  three T1-Real runs. `scripts/pilot_withdrawal.py check` passes.
- **Transition calendar and rounding, read in `rules/transition.py`.** Every boundary is a year
  test on 1 January. CBS, IBS and Imposto Seletivo use `q_fiscal` and `q_aliq_pp`; legacy taxes
  use `q_brl`. Nothing new against `docs/ADVERSARIAL_AUDIT.md` section 3.
- **Registry windows.** Every rule of `DEFAULT_REGISTRY` was listed with its dates and read
  against its citation. The dates the generators read above are the 15th of a month, so none of
  those sits on a window boundary.

## 4. Open, recorded and not acted on

- **Stale reversal step.** `data/manifests/pilot_withdrawal.json` gives
  `--max-calls 240` in its reversal steps; the pending total is in the amendments file. The
  manifest is left as written (D043). `docs/RECOLLECTION.md` step 3 takes the number from the
  totals. Checked here.
- **`NCM_RGI_SH` starts on the decree's date.** The registry dates the TIPI rules from
  2022-07-29, the date of Decreto 11.158/2022. Reading: the decree took effect on a later day.
  No item is dated before 2025, so no gold depends on it.
- **T1 target sentence and 2026.** The prompt says "de 2026 em diante" for CBS and IBS;
  `t1_reference_tax_brl` refuses 2026 because PIS/COFINS and IPI still apply. Known (D035); no
  T1 item is dated 2026. The sentence stays wrong for a date no item has.
- **Everything in the verifier's non-blocking list other than C1 to C3** stands as written
  there: the `leak_probe.json` decision, Planalto hashes that cannot be reproduced, CI
  unobserved, the partial mutation run.

## 5. Not done

- `make validate`, `make leak-probe`, the G-b test, `make statute-mutants`, the live RFB fuzz and
  a rebuild of the statute corpus were not run.
- `rules/simples.py`, `rules/fiscal_coding.py`, `eval/loss.py`, the replay rules and the review
  pack were not re-read line by line; for those this audit relies on the lanes' tests and on the
  verifier's recomputation.
- No statute was fetched. No finding above rests on a primary text read in this lane.

## 6. Paper-readiness, as this audit leaves it

Blocking a paper that reports model accuracy on T5, or field accuracy on T1 and T3: issue 22.
Blocking any model-arm number: issues 1, 10, 14 and 20, unchanged. The floors, the RFB fuzz
receipt and T1-Real are what the tree supports today.
