# Adversarial statutory and validation audit of the wave-0 head

Base: `da19fdd` (D043, pilot withdrawn). Recorded in `DECISIONS.md` D056 and `ISSUES.md` 21.

**Note of 2026-12-05, wave 9 (D176), with the current-report correction of D236.** The mutation-run notes below are dated history. The report committed after D174 was a full run of `f4a4fb8f9a5c6db3368025fccc7a14702b92be57` whose `survivors` list was empty; M15's row named the 2026 offset-cap behaviour test as its kill. Those bytes are superseded history: the committed report is now the completed full run of the wave-12 integration base recorded under D224. Older notes below that say a report "is now" current or has M15 as its survivor describe reports then committed, not current evidence. Freshness and adoption are separate artifact questions, the all-killed mutant report is not the missing named-defect matrix, and the M15 professional questions remain open.

**Note of 2026-12-02, at integration.** The text below describes the tree at `da19fdd`. On the integrated tree: A6 is fixed by D047 and its key now counts no step; the mutation log was not rerun and the anchors of M31, M35 and M44 were moved to the code after D045 and D055; the manifest was recounted. See the integration note of D056.

**Note of 2026-12-02, D064.** A3 is fixed: `evaluate_iss` keeps a rate under 2% on 7.02, 7.05 and 16.01, and `tests/test_iss_floor_exception.py` holds it. The key `iss_rate_given_1pct_on_floor_exception_subitems_2025` was recounted and now reads 1%. The A3 row and the A3 line of section 4 below describe the tree before the fix. The engine fingerprint moved; no gold hash did.

No engine, schema, generator or gold file was changed. The RFB receipt, `gold_hashes.json` and
`replay_receipt.json` are untouched. `test_frozen` was not generated. No model was called.

Every count below is a key of `data/manifests/adversarial_statute_audit.json`, written by
`scripts/adversarial_statute_audit.py` (`make adversarial-audit`) on `dev` and `val_cal`.
`tests/test_statute_mutants.py` fails if the file differs from a recount.

Two kinds of statement are kept apart:

- **Checked here:** against code, generated items, or a statute excerpt in `data/statutes/corpus.json`.
- **Reading:** the auditor's reading of the law with no primary text in the tree. A lead, not a result.

**Note of 2026-12-02, wave 2 (D063).** Section 1 and the first item of section 4 are superseded. The mutation run was completed on the wave-1 integrated tree: `data/manifests/statute_mutants_report.json` then decided every mutant, and the interrupted log was deleted. Its `survivors` were M15 and nine mutants among M31 to M51; the nine were closed by tests in `tests/test_statute_mutants.py` and M15 stayed explained (`recheck_of_survivors`). The mutants under `killed_only_by_regeneration_gate` failed only a test that compared a committed manifest with a regeneration, so they were not pinned by a stated rule (`ISSUES.md` 21). The Guard G-b test was not run on any mutant because it builds `test_frozen`. Findings A1 to A7 are unchanged.

**Note of 2026-12-02, wave 3 (D073).** The run was repeated in full after D064 changed `iss.py`, on a tree that holds the closing tests, and the whole suite was run on every mutant that only a regeneration gate caught. `survivors` in that report was M15 alone. `killed_only_by_regeneration_gate` was M01, M14, M19, M22, M37, M41 and M48: every test that failed on them compared a committed file with a regeneration, and the report listed those tests under `regeneration_gates`. The note of wave 2 above describes the report of D063, which this one replaces. Findings A1 to A7 are unchanged.

**Note of 2026-12-02, wave 3 (D074).** The nine mutants under `killed_only_by_regeneration_gate` each fail a test of `tests/test_regeneration_only_mutants.py` when planted on the D074 tree with the regeneration gates deselected (`data/manifests/statute_mutants_regeneration_only.json`, `make statute-mutants-regeneration-only`). That file is not a mutation run: the other mutants were not planted and only the engine test files were run, so `data/manifests/statute_mutants_report.json` was as it had been, stale since D064 included. The tests for M38 and M41 fix figures that no text in the statute corpus carries (`ISSUES.md` 21).

**Note of 2026-12-02, wave-3 integration (D085).** The two notes above were written on separate lanes. On the merged tree the report was the full run of D073, the mutants under `killed_only_by_regeneration_gate` were the seven it named, and `data/manifests/statute_mutants_regeneration_only.json` was rebuilt for those seven: each failed a test that stated its rule. No full run was completed with the tests of D074 in the suite, so the report still listed the seven.

**Note of 2026-12-03, wave 4 (D089).** A full run was made and committed: `data/manifests/statute_mutants_report.json` then named the commit it was run on, listed no mutant under `killed_only_by_regeneration_gate`, and had M15 as its one survivor. The recheck file named in the notes above is deleted (D074's reversal clause); the notes are left as written. That report recorded the hashes of the source and test files it was run on, and `scripts/statute_mutants.py --check` reported it stale once one of them changed.

**Note of 2026-12-03, wave 5 (D105).** The report then became a full run on the wave-4 head, the commit it names under `run_on`. It was not run in the lane that committed it: it is the file the wave-4 verifier's run wrote in a scratch clone, copied byte for byte, and `data/manifests/statute_mutants_report_origin.json` says so and what was compared at import. Its rows equalled those of the report of D089: M15 was the one survivor and `killed_only_by_regeneration_gate` was empty. `data/manifests/statute_mutants_freshness.json` (`make statute-mutants-freshness`) said which hashed files of the tree it was committed with differed from the run. A change to `tests/test_statute_mutants_report.py`, which no mutant run executes, was named by `--check` and no longer counted as stale.

**Note of 2026-12-03, wave 5 (D106).** The `--regeneration-only` mode named in the notes above can no longer run the test that checks its own file, read that file back, or record a pytest crash as a test that states a rule. There was still no recheck file then: the report of D089 listed no mutant for one, and the mode was not run on a mutant. The report was unchanged.

## 1. Mutation run: partial

`scripts/statute_mutants.py` holds 51 mutants: one wrong rate, date boundary, rounding mode or rule
at a time in `rules/transition.py`, `rules/tables.py`, `rules/iss.py`, `rules/simples.py`,
`rules/fiscal_coding.py` and `schema.py`. A control run that only appends a comment to those files
finds the tests that fail on bytes alone; those are not counted as kills.

- **The run did not finish.** It was stopped on a shared machine. The output is committed
  unedited as `data/manifests/statute_mutants_interrupted_run.log`. It decides M01 to M30.
  M31 to M51 (Simples boundaries and segregation, ICMS rates, T2 coding dates, the T5 audit) are
  **not evaluated**. No report file exists.
- **Limit of the log:** it records killed or survived, not which test killed. The script was
  untracked when the run was made, so the log is tied to this list by mutant id only.
- **Survivors among the 30 decided:** M13, M15, M20.
  - **M13** (Imposto Seletivo rounded half-up, not half-even). A test gap: no test priced an
    exact half centavo. Closed by `test_imposto_seletivo_rounds_half_even_on_an_exact_half_centavo`.
  - **M20** (ISS floor 1%, not 2%). A test gap: no test gave a rate under the floor. Closed by
    `test_iss_below_the_floor_is_raised_to_two_percent`.
  - **M15** (2026 offset not capped at the PIS/COFINS due). Not a test gap: the cap cannot bind
    (`engine.offset_cap_2026`). `test_the_2026_offset_cap_cannot_bind_so_m15_is_not_a_test_gap`
    asserts the reason. The `min(...)` in `transition.py` is dead code on every taxed sale.
- **Re-check after the new tests:** `scripts/statute_mutants.py --only M13,M15,M20` (engine test
  files only, one mutant at a time). M13 and M20 now fail a behaviour test. M15 fails none.
- **What the control found:** 4 tests fail without a behaviour change (first line of the log).
  A full run records their names; this one did not get that far.
- **What this means for the receipt:** before this audit, the rounding mode of the Imposto
  Seletivo was held only by the fingerprint in `tests/test_rfb_receipt.py`. A new receipt made
  from a half-up engine would have agreed with RFB only if no fuzz vector hit a half centavo;
  the receipt does not say how many did.

## 2. Findings on gold

| # | Finding | Kind | Key in the manifest |
|---|---|---|---|
| A1 | T4 and T5 put the ISS of subitem 4.22 at the borrower's municipality. The corpus excerpt of LC 116 art. 3º XXIII says so. STF ADI 5835 (2023) struck the LC 157/2016 change for 4.22, 4.23 and 5.09; compiled Planalto text keeps the inciso. | Reading | `t4_items_4_22_with_situs_at_the_borrower` |
| A2 | `evaluate_iss` prices a Simples Nacional provider at the municipal rate when there is no withholding; `simples_effective_iss_rate` is read only under withholding. A Simples provider pays ISS inside the DAS at its effective rate. | Reading | `t4_simples_items_without_withholding_priced_at_the_municipal_rate` |
| A3 | `evaluate_iss` raises any rate under 2% to 2%, also for 7.02, 7.05 and 16.01. The corpus excerpt of art. 8º-A § 1º excepts those three. No generated item reaches it: the lowest table rate is the floor. | Checked here; latent | `iss_rate_given_1pct_on_floor_exception_subitems_2025`, `floor_clamp_reachable_from_generated_items` |
| A4 | Three of the eight T5 defect codes never occur in gold. The engine branches for a missing Grupo UB, a rate above 5% and a wrong CST-IBS/CBS are unexercised by any item, and an arm cannot be scored on them. | Checked here | `t5_defect_codes_never_in_gold` |
| A5 | On T5 the non-zero gold amount is printed in the prompt for most priced items: a wrong situs or withholding flag is priced at the ISS due, which the document declares as `vISS`. A policy that copies `vISS` is right on those. No such floor arm exists. | Checked here | `items_whose_nonzero_primary_gold_string_is_in_the_prompt` |
| A6 | T1 items dated 2025 cite `LC214_REDUCED_RATES_ANNEXES`, in force from 2026. Known (issue 13); counted here. No other family cites a rule outside its dates. | Checked here | `proof_steps_citing_a_rule_not_in_force` |
| A7 | When the Simples ISS share is capped at 5%, the engine spreads the excess by exact proportion. The annex prints shares rounded to two places. The total DAS is the same; the split differs only on segregated revenue in band 5. | Reading (printed shares not in corpus) | `simples_iss_cap_excess_shares_anexo_iii_band_5` |

No other family has a non-zero gold amount printed in its prompt (same key as A5).

## 3. Checked and found consistent

- **Simples tables.** All 30 bands of `SIMPLES_TABLES` (nominal rate, deduction, shares) were read
  against the auditor's recollection of LC 123 Anexos I to V. No difference. This is a reading,
  not a comparison with a file; the outside evidence is still the 8 RFB examples.
- **Interstate ICMS.** 7% only from the South and Southeast except Espírito Santo to the other
  states, 12% otherwise, 4% for import content, interstate only. Matches the Senate resolutions
  as the auditor reads them.
- **Rounding.** CBS, IBS and Imposto Seletivo use `q_fiscal` and `q_aliq_pp`; legacy taxes use
  `q_brl`. No binary float was found in `src/contabench/rules/`.
- **Date boundaries of the transition calendar.** Every boundary mutant among M08 to M12 and M17
  was killed in the interrupted run.

## 4. Not done

- M31 to M51 are not evaluated. `make statute-mutants` on an idle machine decides them and
  writes `data/manifests/statute_mutants_report.json`.
- A1 and A2 were not checked against a primary source. Neither was fixed: each moves T4 and T5
  gold and the review pack.
- A3 is a one-line fix in `rules/iss.py`. It was not made here because it changes the engine
  fingerprint for a case no item reaches; it belongs with the next change to that file.
- `make validate` was not run in this lane.
