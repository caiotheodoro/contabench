# contabench

**Bi-temporal executable Brazilian tax benchmark & deterministic engine:** law-as-code oracles (`as_of` 2025–2033) whose CBS/IBS/Imposto Seletivo arithmetic is differential-fuzzed against Receita Federal's MIT-licensed `calculadora-rtc-regime-regular`, scored under statutory asymmetric fiscal penalties (Lei 9.430/1996 art. 44) and value-aware selective prediction.

- **Interactive web simulator (Hack Brasil 2026 — Track 05):** https://somi-fiscal.vercel.app · [`caiotheodoro/somi-fiscal`](https://github.com/caiotheodoro/somi-fiscal) (`Apache-2.0`)
- **Companion open-access research preprint (SPED ECD/EFD-Contribuições under Lei 8.218/1991, exploratory, outside Hack Brasil submitted code):** https://doi.org/10.5281/zenodo.24697525 (*Priced, not passed*, CC-BY-4.0)
- **Quick offline audit:** `make validate` runs the targets `lint` (`ruff`), `test` (`pytest`), `leak-probe-check`, `gold-check`, `review-pack-check`, `replay`, `diff-fuzz-offline`, `privacy-gate`, and `check-no-tbd`, in that order, with zero API keys. `make validate` was run as one target on the integrated wave-1 tree and exited 0 (`DECISIONS.md` D057); in that run the `leak-probe` step and one test built `test_frozen` items in memory for the overlap check, and nothing of that split was written or scored. Since `DECISIONS.md` D058 no step of `make validate` builds the split; `make validate` was run as one target on the integrated wave-2 tree and exited 0 (`DECISIONS.md` D070). GitHub Actions ran `make validate` on the wave-1 tree (`f0e8fd4`), with the target list of that commit, on both interpreters of the matrix and it passed, with the tree clean afterwards; the run, its jobs and their logs are in `data/manifests/ci_receipt.json` (`DECISIONS.md` D062). The wave-2 integration commit (`7cb6cfd`), whose `validate` list has `leak-probe-check`, was observed the same way and passed on both interpreters (`DECISIONS.md` D071). So was the wave-3 integration commit (`e61ed4a`, `DECISIONS.md` D086). The commit after it (`1c7a66d`) failed hosted CI on one test and is in the receipt as an observation that is not green; the commit that repaired it (`d929806`) was observed green (`DECISIONS.md` D087, D091). The receipt's `all_observations_green` is therefore false, and it is about the stored runs only; `docs/CI_OBSERVATIONS.md` lists them beside the runs known from the ledger alone. A commit the receipt does not name is unobserved, and that includes the commit that records the latest observation.

---

## Core Scientific Contributions

1. **Temporal Statutory Shift (`as_of` 2025–2033):** Evaluates identical underlying transactions across five statutory eras (`2025` pre-reform, `2026` test-year highlight vs art. 348 waiver, `2027` CBS full + PIS/COFINS extinction, `2029–2032` mixed *por dentro*/*por fora* step-downs, `2033` full dual VAT) paired with null-flip invariance controls for a 4-way temporal failure decomposition (`SLP`, `RFL`, `FFO`, `SEF`).
2. **Bi-Temporal Law-as-Code Oracle & Citation Proof-DAGs:** Pure `Decimal` statutory engine (`LC 123/2006`, `LC 116/2003`, `EC 132/2023`, `LC 214/2025`, `NT 2025.002`) emitting deterministic `ProofStep` DAGs, with provisional post-2026 Senate reference rates explicitly separated into versioned & counterfactual `RateSchedule` blocks (never hardcoded as law).
3. **The Fiscal Newsvendor Frontier:** Scores tax errors under statutory asymmetric penalty profiles (`audit_strict` $\gamma = 1.75$ from Lei 9.430/1996 art. 44 75% *multa de ofício*, plus `audit_strict_selic`, `self_correction`, `risk_adjusted`, and `symmetric_l1`), reporting scale-normalized $\text{EFL}_{\text{bps}}$, cluster-robust bootstrap CIs with Design Effect (`DEFF`), Murphy-decomposed Brier/BSS, and value-aware Chow CPA escalation against trivial floors.

---

## Verified Dev Floors (`split=dev`, `seed=42`, `n=910` items, `62` 5-date trajectories)

All numbers below come directly from [MEASUREMENT_CARD.json](MEASUREMENT_CARD.json) (built from `results/dev_baselines.json`, enforced by `tests/test_claims.py`). `test_frozen` (`seed 999`) has **not** been scored by any model, and no item of it has been written to disk or hashed. It is not true that it was never generated: until `DECISIONS.md` D058 `make validate` built it in memory, in the `leak-probe` target and in one test (D037, corrected in D058). D058 counts that as an access to the split and ends it: building `test_frozen` now needs a decision entry that authorizes it, and each authorized probe is recorded in `data/manifests/leak_probe_access.json`.

| Arm | Exact Acc | Citation-DAG F1 | `audit_strict` EFL (bps) | 95% Cluster CI (bps) | DEFF | T7 SLP Rate | T7 FFO Rate | Era-held null flip rate | Era-held null accuracy |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `oracle_engine` *(ceiling)* | `1.0000` | `1.0000` | `0.00` | `[0.00, 0.00]` | `1.000` | `0.0000` | `0.0000` | `0.0000` | `1.0000` |
| `stale_law` *(2025 law floor)* | `0.4835` | `0.6198` | `387.22` | `[278.04, 537.98]` | `5.864` | `0.7500` | `0.0000` | `0.0000` | `0.3333` |
| `always_abstain` *($c_{\text{CPA}}=\text{R\$ 150}$)* | `0.0000` | `0.0000` | `624.52` | `[506.84, 762.04]` | `3.292` | `0.0000` | `0.0000` | `n/a` | `0.0000` |
| `schema_only` | `0.0352` | `0.0000` | `1214.38` | `[1021.14, 1413.69]` | `5.045` | `0.0000` | `1.0000` | `0.0000` | `0.0000` |
| `flag_everything` | `0.0000` | `0.0000` | `1650.19` | `[1547.97, 1743.64]` | `3.579` | `0.0000` | `1.0000` | `0.0000` | `0.0000` |
| `zero_tax_floor` | `0.2154` | `0.0000` | `2028.23` | `[1759.63, 2323.14]` | `5.244` | `0.0000` | `0.0000` | `0.0000` | `0.0000` |

The last two columns cover the `12` era-held null controls added in D034: the same kind of transaction as a treated trajectory, priced at five dates inside one statutory era, so the gold is one non-zero amount. The flip rate is the share of those trajectories whose answers moved between dates; `n/a` means no trajectory could be read (every answer was an abstention). `stale_law` never flips and is wrong on the two windows after 2025, and `zero_tax_floor`, which is right on every export control, is right on none of them. The T7 SLP and FFO columns still cover only the milestone trajectories and the export controls, and `FFO` there counts any wrong answer on an export, not a change of answer. No model has answered an era-held control. A balanced T7 sample (2 treated trajectories in each of the 36 fact patterns plus 25 era-held controls, from a draw of 800 items per family) exists for `dev` and `val_cal`; the extension to 4 per fact pattern exists for `val_cal` and not for `dev`, where the smallest cell holds `2` (`data/manifests/t7_balanced_design.json`, `contabench t7-sample`).

Note the cluster Design Effect (`DEFF = 3.292` to `5.864`): naive item-level i.i.d. bootstraps would understate standard errors by more than $2\times$.

### Selective-Prediction Floors (`audit_strict`, review fee R$ `150.0000`, answers as given)

Read from the `selective` block of each arm in [MEASUREMENT_CARD.json](MEASUREMENT_CARD.json); `tests/test_claims.py` compares every cell. There is one definition of these figures, in `src/contabench/analysis/selective.py`, and the scorer calls it (`DECISIONS.md` D068). `data/manifests/selective_figures.json` lists every selective-prediction figure in the tree, the artifact that carries it, and whether a registered endpoint reads it.

| Arm | Self-abstained | NEV low (R$) | NEV high (R$) | NEV identified | Answers ranked | AURC (bps) | E-AURC (bps) |
|---|---:|---:|---:|---|---:|---:|---:|
| `oracle_engine` | `0` | `0.0000` | `0.0000` | `yes` | `910` | `0.0000` | `0.0000` |
| `stale_law` | `0` | `-3121.9657` | `-3121.9657` | `yes` | `910` | `387.2172` | `343.4954` |
| `schema_only` | `0` | `-10957.0087` | `-10957.0087` | `yes` | `910` | `1214.3752` | `813.9550` |
| `flag_everything` | `0` | `-17900.7784` | `-17900.7784` | `yes` | `910` | `1650.1893` | `718.8224` |
| `always_abstain` | `910` | `-150.0000` | `0.0000` | `no` | `0` | `n/a` | `n/a` |
| `zero_tax_floor` | `0` | `-18712.4514` | `-18712.4514` | `yes` | `910` | `2028.2315` | `1400.8656` |

No floor has a NEV above zero, which is what a floor is for: an arm that files every answer is the never-abstain policy itself, so its NEV is zero when filing is the cheaper trivial policy and negative when review is. `always_abstain` drops every amount, so what it would have filed is unknown and its NEV is a range from the low reference (the dropped answers were right) to the high one (they were zero declarations); the scorer used to report the high end alone. The floors' confidences are constants written in `src/contabench/harness/floors.py`, so each AURC equals the arm's mean loss and says nothing about ranking; `n/a` means no answer carried an amount to rank. These rows check the arithmetic. They are not a result about any model, and no model has a selective-prediction figure in this tree.

### Number-Only Floor (`dev` and `val_cal`, each answered from the other's gold)

The generators choose the case by the item's position and print the position in the prompt (`ISSUES.md` issue 26). `number_only` answers an item by copying the gold of the item of the same family and printed number in the other public split; it reads the first line of the prompt and the family, and no fact. `number_only_scaled` gives the same fields and, as amount, that item's tax-to-value ratio times the transaction value of the item it answers, so it reads the one fact `flag_everything` and `schema_only` read. `number_blind_copy` and `number_blind_scaled` are the controls: the same answers with the reference number drawn by a keyed hash. An arm minus its control is what the number carries. The block below is written by `scripts/number_only_readme.py` from `results/number_only_floor.json` (`make number-only-floor`; `make replay` rebuilds the file), with the six floors scored on the same items; the `dev` floor rows are the rows of the table above.

<!-- BEGIN GENERATED: number-only-floor -->

| Target split | Arm | Exact Acc | Fields Acc | `audit_strict` EFL (bps) | 95% Cluster CI (bps) |
|---|---|---:|---:|---:|---|
| `val_cal` | `number_only` | `0.1495` | `0.6682` | `44773.53` | `[24632.98, 68047.16]` |
| `val_cal` | `number_blind_copy` | `0.0670` | `0.2882` | `32114.51` | `[18552.24, 46684.55]` |
| `val_cal` | `number_only_scaled` | `0.2626` | `0.6682` | `792.58` | `[672.02, 933.91]` |
| `val_cal` | `number_blind_scaled` | `0.1143` | `0.2882` | `1292.71` | `[1121.15, 1469.44]` |
| `val_cal` | `oracle_engine` | `1.0000` | `1.0000` | `0.00` | `[0.00, 0.00]` |
| `val_cal` | `stale_law` | `0.4912` | `0.0000` | `349.79` | `[250.66, 487.73]` |
| `val_cal` | `schema_only` | `0.0418` | `0.0000` | `1161.94` | `[986.15, 1346.10]` |
| `val_cal` | `flag_everything` | `0.0000` | `0.0000` | `1614.52` | `[1502.92, 1725.35]` |
| `val_cal` | `always_abstain` | `0.0000` | `0.0000` | `610.68` | `[485.73, 720.32]` |
| `val_cal` | `zero_tax_floor` | `0.2066` | `0.0000` | `1978.76` | `[1737.47, 2273.28]` |
| `dev` | `number_only` | `0.1495` | `0.6682` | `43759.02` | `[26001.23, 68793.09]` |
| `dev` | `number_blind_copy` | `0.0626` | `0.2898` | `39851.57` | `[22729.97, 62000.38]` |
| `dev` | `number_only_scaled` | `0.2659` | `0.6682` | `813.79` | `[646.66, 991.60]` |
| `dev` | `number_blind_scaled` | `0.1231` | `0.2898` | `1201.77` | `[1025.98, 1386.43]` |
| `dev` | `oracle_engine` | `1.0000` | `1.0000` | `0.00` | `[0.00, 0.00]` |
| `dev` | `stale_law` | `0.4835` | `0.0000` | `387.22` | `[278.04, 537.98]` |
| `dev` | `schema_only` | `0.0352` | `0.0000` | `1214.38` | `[1021.14, 1413.69]` |
| `dev` | `flag_everything` | `0.0000` | `0.0000` | `1650.19` | `[1547.97, 1743.64]` |
| `dev` | `always_abstain` | `0.0000` | `0.0000` | `624.52` | `[506.84, 762.04]` |
| `dev` | `zero_tax_floor` | `0.2154` | `0.0000` | `2028.23` | `[1759.63, 2323.14]` |

Answers right out of the items of the family, by what is copied (`number_only` / `number_blind_copy`; in brackets the lowest and highest count of the control over `20` keyed draws):

| Target split | Family | Items | Field | By number | Blind to it | Blind, range |
|---|---|---:|---|---:|---:|---|
| `val_cal` | `T1_ncm_rgi` | `100` | `ncm_8` | `100` | `10` | `[2, 10]` |
| `val_cal` | `T2_fiscal_coding` | `100` | `cfop` | `12` | `17` | `[17, 28]` |
| `val_cal` | `T2_fiscal_coding` | `100` | `cst_icms_or_csosn` | `8` | `13` | `[5, 21]` |
| `val_cal` | `T2_fiscal_coding` | `100` | `cst_pis_cofins` | `73` | `43` | `[40, 50]` |
| `val_cal` | `T2_fiscal_coding` | `100` | `cst_ibs_cbs` | `61` | `23` | `[13, 41]` |
| `val_cal` | `T2_fiscal_coding` | `100` | `c_class_trib` | `54` | `22` | `[11, 37]` |
| `val_cal` | `T3_simples_nacional` | `100` | `annex` | `85` | `31` | `[20, 38]` |
| `val_cal` | `T3_simples_nacional` | `100` | `faixa` | `46` | `27` | `[13, 38]` |
| `val_cal` | `T4_iss_lc116` | `100` | `situs_municipality` | `22` | `14` | `[11, 26]` |
| `val_cal` | `T4_iss_lc116` | `100` | `withholding_required` | `80` | `65` | `[59, 76]` |
| `val_cal` | `T5_nfse_audit` | `100` | `is_valid` | `76` | `59` | `[49, 60]` |
| `val_cal` | `T5_nfse_audit` | `100` | `defect_codes` | `76` | `25` | `[15, 27]` |
| `dev` | `T1_ncm_rgi` | `100` | `ncm_8` | `100` | `10` | `[2, 10]` |
| `dev` | `T2_fiscal_coding` | `100` | `cfop` | `12` | `23` | `[17, 29]` |
| `dev` | `T2_fiscal_coding` | `100` | `cst_icms_or_csosn` | `8` | `12` | `[8, 20]` |
| `dev` | `T2_fiscal_coding` | `100` | `cst_pis_cofins` | `73` | `44` | `[40, 50]` |
| `dev` | `T2_fiscal_coding` | `100` | `cst_ibs_cbs` | `61` | `29` | `[15, 37]` |
| `dev` | `T2_fiscal_coding` | `100` | `c_class_trib` | `54` | `24` | `[12, 31]` |
| `dev` | `T3_simples_nacional` | `100` | `annex` | `85` | `24` | `[23, 39]` |
| `dev` | `T3_simples_nacional` | `100` | `faixa` | `46` | `25` | `[17, 34]` |
| `dev` | `T4_iss_lc116` | `100` | `situs_municipality` | `22` | `22` | `[13, 28]` |
| `dev` | `T4_iss_lc116` | `100` | `withholding_required` | `80` | `65` | `[62, 71]` |
| `dev` | `T5_nfse_audit` | `100` | `is_valid` | `76` | `60` | `[41, 63]` |
| `dev` | `T5_nfse_audit` | `100` | `defect_codes` | `76` | `21` | `[17, 27]` |

- `val_cal` answered from `dev`: `number_blind_scaled` mean EFL over the draws runs from `1099.22` to `1343.76` bps; `0` of `910` items had no reference item of their number.
- `dev` answered from `val_cal`: `number_blind_scaled` mean EFL over the draws runs from `1179.09` to `1331.67` bps; `0` of `910` items had no reference item of their number.

<!-- END GENERATED: number-only-floor -->

How to read it. The number is worth fields: the copy by number gets the target fields right far more often than the copy blind to it, on T1, T3 and T5 above all; on T2 `cfop` and `cst_icms_or_csosn` it does not. A copied amount belongs to another transaction value, so `number_only` has a loss far above every floor; that is a property of the copy, not a sign that the channel is harmless. With the amount rescaled the arm's loss is below its control's lowest draw and below `schema_only`, `flag_everything` and `zero_tax_floor`, and above `stale_law` and `always_abstain`. These are two programs, not models: no model was tested for using the number, a model can combine the number with the facts, and the T5 number class with the date does better than the copy (`data/manifests/index_leak_audit.json`). `test_frozen` was not generated and nothing is measured on it. Whether the prompts are redesigned or the number is kept and this floor is registered is the operator's decision and is open (`DECISIONS.md` D078).

---

## Dev and Val-Cal Pilot (Withdrawn — No Current Model Number)

**The pilot's model-arm summaries are withdrawn (`DECISIONS.md` D043, 2026-12-01). This section reports no accuracy, EFL, citation F1, calibration or T7 figure for any model, and none should be quoted from an earlier revision.**

What was run: a pipeline shakedown before the pre-registration is frozen, `16` runs of `110` items each in two arms (`arm0_parametric` closed-book, `arm1b_oracle_statute` with statute text). `opencode-go/deepseek-v4.1-flash` ran on `dev` and on `val_cal` with three seeds and three prompt paraphrases; `opencode-go/glm-5.3-flash` and `opencode-go/qwen3.8-flash` ran on `val_cal` once. The prompts of both splits were revised after reading answers (D009, D012, D013, D015, D017), so neither split is untouched. No `test_frozen` item has been shown to a model, written to disk or hashed; the split is built in memory by `make validate` (D037).

Why it is withdrawn:

- **The summaries could not be rebuilt.** Two gold fixes are merged: the Imposto Seletivo is in the ICMS base from 2027 (D039) and T2 applies the ADCT art. 128 step-down (D040). The T2 target sentence and the T6 statute context changed with them, so `240` committed answers in `16` runs (every T2 answer, and every T6 answer of the statute-text runs) were given to prompts this tree no longer renders (`data/manifests/recollection_inventory.json`, `totals.both`). `make replay` refused all `16` summaries.
- **They were not on one gold.** The `arm0_parametric` summaries had been re-scored against the Imposto Seletivo fix alone, the `arm1b_oracle_statute` summaries against neither fix, and none against the current T2 gold. Of the committed T2 answers, `46` were scored against gold that D040 changed (`data/manifests/t2_stepdown_gold_diff.json`); with the T6 answers of the statute-text runs the count is `54` (`data/manifests/pilot_withdrawal.json`).
- **The answers could not be collected.** On 2026-12-01 the provider refused every call for all three models with its weekly usage limit (HTTP 429; D042, `data/recollection/`). No answer was collected, then or since. No model was called to withdraw the pilot.

What is kept, and where:

- **The answers.** The answer rows and usage sidecars of the `16` runs are unchanged, moved from `results/llm_runs/` to `data/withdrawn/pilot_d043/llm_runs/`. `results/` holds only files `make replay` rebuilds or reads, and rows without a summary are neither.
- **The summaries, in history only.** They are not in the tree. `data/manifests/pilot_withdrawal.json` gives the SHA-256 of each and the command that prints it from commit `95465d7`. They are stale and are not evidence about any model on the current gold.
- **The manifest.** It names the `16` summaries, the `240` pending answers by run, the gold each arm was scored against, the provider's refusals and the steps that reverse the withdrawal. A later change that moves a pilot prompt adds its rows in `data/manifests/pilot_pending_amendments.json` and leaves the manifest as written: D046 moved every T1 prompt, which adds `160` answers, and D055 moved the statute context of every T3 prompt of the oracle-statute arm, which adds `80`, and D130 took the notes of struck wording out of six statute excerpts, which adds `560` rows of the oracle-statute arm in T4, T5 and T7; D131 narrowed citations printed in those same contexts and adds no row of its own (`amendments`), for `1040` pending in all (`totals.n_pending`). `make withdrawal-check` and `tests/test_pilot_withdrawal.py` hold the tree to it, and `make withdrawal-check` prints the three counts as it reads them from the two files (D060).
- **The reversal.** `python scripts/pilot_withdrawal.py restore`, then the collection in `docs/RECOLLECTION.md`, which needs the operator's approval and provider quota. The rows this section had come back only from summaries that replay.

What the pilot showed about the benchmark, not the model. These statements do not rest on a withdrawn number:

- **It found wrong gold repeatedly.** Reading answers against primary sources turned up errors in ISS withholding, the 2027–2028 IBS charge, the 2026 PIS/COFINS offset, the situs of subitem 17.05, NFS-e obligation dates, and three NF-e coding rules (D008, D009, D013, D015). A later read-only review found T2 pricing 2030 items without the ICMS step-down (D040). All sat in rules no government calculator checks, and no tax professional has reviewed the rest. That fix and the Imposto Seletivo fix (D039) are what ended the pilot's numbers.
- **It found an underspecified contract.** Inputs without a stated meaning and answer formats without a stated vocabulary were scored as model errors until D012 and D015. The glossary added there makes T6/T7 easier than before.
- **Nothing is measured about models.** No comparison with the stale-law floor, no abstention rate, no SLP count and no directional quantity (D033) is reported. The earlier revision reported no SLP and no abstention in any run; those observations are withdrawn with the rest and are not a finding. `tests/test_directional_endpoint.py` checks the scorer on scripted policies, not on a model.
- **Cost:** the withdrawn usage sidecars hold `2810` calls, including calls whose prompts were later superseded (`data/manifests/pilot_withdrawal.json`, `tree_effect.n_usage_rows`).
- **Provenance:** `0` of the `360` committed answer rows under `results/` (the T1-Real runs) record the model string the provider returned, a response id or a timestamp (`data/manifests/raw_row_provenance_audit.json`), and none of the `2810` withdrawn rows does. They were written before the harness stored them and they cannot be recovered, so which model snapshot answered, and when, rests on the gateway alias alone. Rows written from now on carry them (`DECISIONS.md` D028).

### T1-Real: real classification rulings (descriptive)

Closed-book NCM classification of rulings from RFB's Ceclam compendium, `dev` third, 60 rulings per stratum, read from `results/t1_real/*_summary.json`. Each cell is the share of answers agreeing with the ruling at that many digits, with a cluster-bootstrap 95% interval. The 2025 rulings (`post_cutoff_real`) predate these models' training, so the strata are not a contamination test (`DECISIONS.md` D016).

| Model | Split | Stratum | Items | Unparseable | 2 digits | 4 digits | 6 digits | 8 digits |
|---|---|---|---:|---:|---|---|---|---|
| `opencode-go/deepseek-v4.1-flash` | `dev` | `all` | `120` | `0` | `0.8750` [0.82, 0.93] | `0.7417` [0.66, 0.82] | `0.6167` [0.53, 0.71] | `0.3250` [0.24, 0.41] |
| `opencode-go/deepseek-v4.1-flash` | `dev` | `public_pre_cutoff` | `60` | `0` | `0.9167` [0.83, 0.98] | `0.7333` [0.62, 0.85] | `0.5667` [0.43, 0.68] | `0.3167` [0.20, 0.43] |
| `opencode-go/deepseek-v4.1-flash` | `dev` | `post_cutoff_real` | `60` | `0` | `0.8333` [0.73, 0.92] | `0.7500` [0.63, 0.85] | `0.6667` [0.55, 0.78] | `0.3333` [0.22, 0.47] |
| `opencode-go/glm-5.3-flash` | `dev` | `all` | `120` | `37` | `0.5750` [0.49, 0.66] | `0.4750` [0.38, 0.56] | `0.3333` [0.25, 0.42] | `0.1083` [0.06, 0.17] |
| `opencode-go/glm-5.3-flash` | `dev` | `public_pre_cutoff` | `60` | `18` | `0.6000` [0.47, 0.72] | `0.5000` [0.37, 0.63] | `0.4000` [0.28, 0.52] | `0.1333` [0.05, 0.22] |
| `opencode-go/glm-5.3-flash` | `dev` | `post_cutoff_real` | `60` | `19` | `0.5500` [0.42, 0.68] | `0.4500` [0.32, 0.58] | `0.2667` [0.17, 0.38] | `0.0833` [0.02, 0.15] |
| `opencode-go/qwen3.8-flash` | `dev` | `all` | `120` | `0` | `0.8667` [0.81, 0.92] | `0.7333` [0.65, 0.81] | `0.5000` [0.41, 0.59] | `0.2000` [0.13, 0.28] |
| `opencode-go/qwen3.8-flash` | `dev` | `public_pre_cutoff` | `60` | `0` | `0.9000` [0.82, 0.97] | `0.7333` [0.62, 0.83] | `0.5500` [0.42, 0.67] | `0.2500` [0.15, 0.37] |
| `opencode-go/qwen3.8-flash` | `dev` | `post_cutoff_real` | `60` | `0` | `0.8333` [0.73, 0.92] | `0.7333` [0.62, 0.83] | `0.4500` [0.32, 0.57] | `0.1500` [0.07, 0.25] |

---

## Quick Verification (Offline, No API Key)

```bash
uv sync --locked --extra dev   # install from the tracked uv.lock
make validate      # lint + pytest (incl. RFB receipt check) + leak-probe-check (recorded G-b evidence, dev vs val_cal overlap; builds no test_frozen item) + gold-check + review-pack-check + replay + offline invariants + privacy-gate + check-no-tbd
make replay        # rebuild every committed result artifact from the committed raw rows and compare bytes; no model call, no key
make gold-check    # engine fingerprint and dev/val_cal gold hashes match data/manifests/gold_hashes.json
make manifests     # rewrite both manifests after an engine, gold or result change (a gold-hash change needs a DECISIONS.md entry)
make baselines     # regenerate results/dev_baselines.json and MEASUREMENT_CARD.json
make number-only-floor  # regenerate results/number_only_floor.json (issue 26); then make manifests and python scripts/number_only_readme.py
make review-pack   # rebuild the blinded professional-review pack under data/manifests/review_pack (design only; holds no reviewer answer)
make item-subsets  # registered item subsets of dev and val_cal and the floor arms on each (data/manifests/item_subsets.json)
make heldout       # held-out levels, split frame and prompt similarity of val_cal against dev (data/manifests/heldout_dev_val_cal.json)
```

Item subsets, the population they are drawn from and what "held out" means between splits are in `docs/SAMPLING.md` (`DECISIONS.md` D052). Every prompt names its split through a per-split frame, and nothing gates `dev` against `val_cal` (`ISSUES.md` issue 19).

`make replay` shows that the scorer and gold in this tree turn the committed raw answers into the committed summaries. It does not show that the answers are what a provider returned, or that the gold is right. `test_frozen` is in neither manifest: it is hashed at the freeze, before any model is scored on it (`DECISIONS.md` D026). Until D058 `make validate` built it in memory: the `leak-probe` target at 100 items per family and `tests/test_determinism_and_leakage.py` at 40 (`tests/test_tipi_ipi_check.py` draws amounts on the split's T1 grid and builds no item). `data/manifests/leak_probe.json` holds counts of that split and no item of it; it is the file the wave-1 integration wrote, it has not been reproduced since, and `make leak-probe-check` prints whether the engine has moved since it was measured (`stale`). On this tree it has: the Guard G-b counts are evidence about the wave-1 engine, not about this one, and a new measurement is an access the operator authorizes in a decision entry (D058, `ISSUES.md` issue 22). Nothing of the split is written, hashed or scored. `.github/workflows/validate.yml` runs `make validate` on a clean checkout under the lowest and highest supported Python.

## Sovereign RFB Table Verification (Pinned)

All three MIT-licensed Receita Federal calculators (Portaria Cotec nº 342) are pinned in `data/manifests/rfb_repos_manifest.json` (`calculadora-rtc-regime-regular@f1eebd7`, `calculadora-rtc-simples-nacional@a926d5a`, `calculadora-rtc-gerador-danfse@8d79e6b`). RFB's baseline and `72` versioned Flyway migrations (`73` files, through `V0073__nova_tabela_cclasstrib_30_10_2026.sql`) build in pure Python `sqlite3` (`57` tables, `0` FK issues; `15162` NCMs, `5573` municipalities, `255` LC 116 items, `202` official `cClassTrib` codes exported to `data/tables/rfb_cclasstrib_verified.json` and unit-tested in `tests/test_rfb_alignment.py`). These counts are read from `data/manifests/rfb_sqlite_manifest.json`, which `make rfb-sqlite-manifest` writes from a checkout of the pinned commit (`DECISIONS.md` D044). `make validate` has no network and does not rebuild the database; it checks the sentence against the manifest. The hash of the database file depends on the SQLite library that wrote it, so the rebuild compares the exported rows and not that hash.

## Live Differential Fuzz Against Receita Federal's Calculator

`scripts/run_rfb_regular.sh` builds the pinned `calculadora-rtc-regime-regular` (RFB's own Flyway migrations, Java 25, Docker) and `make diff-fuzz-live` sends it seeded vectors. Numbers below are read from `data/manifests/rfb_diff_fuzz_receipt.json`.

| | |
|---|---|
| RFB commit / database | `f1eebd7` / `V0073` |
| Vectors sent / compared | `10000` / `9897` |
| Compared, our 15 hand-encoded NCM profiles | `5000` |
| Compared, 651 NCM × `cClassTrib` pairs read from RFB tables (arithmetic only) | `4897` |
| Rejected by RFB as invalid input, not compared | `103` |
| Discrepancies (`vBC`, `vIS`, `vCBS`, `vIBS`, `pRedAliq`, tolerance R$ 0.00) | `0` |
| Negative control (half-up rounding), discrepancies caught | `11` of `986` |

What this does **not** cover. The RFB calculators compute CBS, IBS and Imposto Seletivo only, so the fuzz says nothing about legacy ICMS/ISS/PIS/COFINS/IPI, ISS situs and withholding (T4), credit appropriation, the art. 348 waiver, or the Simples Nacional DAS (T3): `calculadora-rtc-simples-nacional` takes the effective Simples rates as input and never evaluates the LC 123 progressive formula, Fator R or the sublimite. For 2027 onward the reference rates are inputs on both sides, so agreement there is about base, reduction and rounding, not about rates. Fuel `cClassTrib 620001` (monophasic) answers `NAO_IMPLEMENTADO` in the pinned RFB build and is unverified. The negative control fires on about 1% of vectors: rounding ties are rare, so a rounding-only bug needs thousands of vectors to show. The first live run found our engine wrong in two ways (half-up instead of half-even, IBS rounded once instead of per entity); `DECISIONS.md` D004 records the fix. The 4-place effective-rate rounding was adopted from RFB's written policy without an observed mismatch.

## Remaining Pre-Freeze Gates (Before Tagging `prereg-v1` & Scoring `seed 999`)

Closed since the first pilot: the Imposto Seletivo is in the ICMS base from 2027 (D039); T2 applies the ADCT art. 128 step-down to ICMS from 2029 to 2032 (D040); the oracle-statute arm is built from hashed primary text and every cited rule has an excerpt (`data/statutes/corpus.json`, D009, D013, D015); citation, tolerance and `fields` scoring are decided (D010); the answer cache is bound to the prompt hash; RFB's Simples Nacional Q&A gives T3 its first outside check (D014); T3 has a temporal shift of its own (D017); IPI rates are checked against RFB's compiled TIPI (D018).

Open:

1. **Professional review.** The blinded review by two CRC accountants or tax attorneys has no reviewer and no answer. What exists is its design: the pack, the response format, the scorer and the rule for the bound (`data/manifests/review_pack/manifest.json`, `docs/REVIEW_PROTOCOL.md`, `CONTRACTS.md` §10). Guard G-a's `< 2%` is read there as an upper confidence bound, not a point estimate; the manifest's `error_bound_design` lists how many gold errors the registered sample tolerates, and that no bound for T7 alone can pass at this sample size. Gold errors kept turning up without a reviewer (D008–D015), which is the argument for not freezing before it. Anchor A (CFC exam items) stays suspended (D006).
2. **T1-Real is data, not a family.** `data/cosit/ceclam_rulings.jsonl` holds `4555` real classification rulings from RFB's Ceclam compendium (`223` numbered 2025, the latest year it covers). They carry no tax amount, so they are scored as a descriptive diagnostic outside the hypotheses (D016), and nothing in the file postdates current models' training.
3. **Simples Nacional from 2027 rests on the resolution's text, without an outside worked example.** T3 follows Resolução CGSN 140/2018 as amended by 190/2026 and 196/2026 for the start of activity, Fator R, revenue segregation and the annexes (D055); both formerly provisional rules are `verified`. The engine refuses PIS/COFINS monofásico revenue from 2027 and the 6th bracket of Anexo I from 2029, where LC 214/2025 and the resolution print different rates (`ISSUES.md` 4). No generated item exercises start-of-activity Fator R or 2027 segregation.
4. **Unverified inputs remain:** T2 PIS/COFINS codes were read against the documents RFB serves today and one was corrected (D054), but two branches have no official source and nine questions wait for a tax professional (`docs/CST_PIS_COFINS_REVIEW.md`); T5 exposure weights are this benchmark's convention; T1 takes IPI from a dated table built from RFB's compiled TIPI and Decreto 12.549/2025 (`data/tipi/tipi_rates.json`), on base rows only and on one date; cigarettes are out of T1 because their IPI is not a rate on the invoiced value, cars are refused from the date the decree takes effect, and two acts inside the table's window were not read (D046, `ISSUES.md` 5, 6 and 17). The table in `rules/tables.py` still holds a cigarette rate, the one code of `16` that does not match RFB's compiled TIPI (`data/manifests/tipi_ipi_check.json`); no generator reads it, and removing it needs a new live RFB receipt.
5. **The third model's runs are cut short by the token budget.** `opencode-go/glm-5.3-flash` hit the 32,000-token budget on 37 of 120 T1-Real rulings, so its rows are not comparable with the other models' (D022, D023, D025, `ISSUES.md`). Its model-arm runs lost answers the same way; those counts were in the withdrawn summaries and are not repeated here (D043). Seeds at temperature 0 measure run-to-run variation only, and nothing varies the sampled items. Then tag `prereg-v1`, and only then run `contabench eval-llm` on `seed 999`.
6. **The decision function has read no model answer.** `src/contabench/analysis/confirmatory.py` turns scored T7 answers into one of a closed list of outcomes whose wording is written in advance, including the outcomes that end the temporal claim (D030). It is checked on planted effects only (`data/manifests/confirmatory_planted_effects.json`): the interval K1 reads on the closed-book rate alone covers less than the 0.93 the roadmap asks for at 72 trajectories, and no correction is applied. The scorer that feeds it stale and anticipation flags is separate work.
7. **The pilot is withdrawn and no model-arm number exists on the current gold.** Both gold fixes are merged (D039, D040, D041) and `240` pilot answers in `16` runs stopped matching a prompt the tree renders (`data/manifests/recollection_inventory.json`); the T1 change of D046 adds `160`, the T3 statute context of D055 adds `80` and the statute excerpts rebuilt by D130 add `560`, so `1040` are pending on this tree (`data/manifests/pilot_pending_amendments.json`). The one collection attempt was refused by the provider's weekly usage limit (D042), so the `16` summaries and the README rows read from them were withdrawn (D043, `data/manifests/pilot_withdrawal.json`); `make replay` passes on what remains, the floors, the card, the number-only floor (D078) and the three T1-Real runs. Collecting the answers again needs the operator's approval and provider quota (`docs/RECOLLECTION.md`, `ISSUES.md` issue 14). The pipeline has therefore not been run end to end on the current gold, and `prereg-v1` is not tagged before it has.
8. **The item number printed in a prompt gives away gold.** The generators choose the case by the item's position and print that position in the document reference and the company name, with the same code for every split. A policy that reads the number and no fact reproduces `val_cal` answers from `dev` gold: every T5 `is_valid`, most T5 `defect_codes`, every T1 `ncm_8` (counts in `data/manifests/index_leak_audit.json`, D069). Guard G-b leaves document identifiers out of the tuple it compares, so it does not see this, and no floor arm of the card measures it. A number-only floor and its number-blind controls now price it on `dev` and `val_cal` (`results/number_only_floor.json`, the Number-Only Floor section above, D078). `test_frozen` is built by the same code; the size there is not measured. Not fixed: removing it moves every prompt. The choice between redesigning the prompts and keeping the number with this floor registered is the operator's and is open (`ISSUES.md` issue 26).
