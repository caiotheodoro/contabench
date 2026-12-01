# contabench

**Bi-temporal executable Brazilian tax benchmark & deterministic engine:** law-as-code oracles (`as_of` 2025–2033) whose CBS/IBS/Imposto Seletivo arithmetic is differential-fuzzed against Receita Federal's MIT-licensed `calculadora-rtc-regime-regular`, scored under statutory asymmetric fiscal penalties (Lei 9.430/1996 art. 44) and value-aware selective prediction.

- **Interactive web simulator (Hack Brasil 2026 — Track 05):** https://somi-fiscal.vercel.app · [`caiotheodoro/somi-fiscal`](https://github.com/caiotheodoro/somi-fiscal) (`Apache-2.0`)
- **Companion open-access research preprint (SPED ECD/EFD-Contribuições under Lei 8.218/1991, exploratory, outside Hack Brasil submitted code):** https://doi.org/10.5281/zenodo.24697525 (*Priced, not passed*, CC-BY-4.0)
- **Quick offline audit:** `make validate` runs `ruff`, `pytest`, `leak-probe`, `diff-fuzz-offline`, `privacy-gate`, and `check-no-tbd` with zero API keys.

---

## Core Scientific Contributions

1. **Temporal Statutory Shift (`as_of` 2025–2033):** Evaluates identical underlying transactions across five statutory eras (`2025` pre-reform, `2026` test-year highlight vs art. 348 waiver, `2027` CBS full + PIS/COFINS extinction, `2029–2032` mixed *por dentro*/*por fora* step-downs, `2033` full dual VAT) paired with null-flip invariance controls for a 4-way temporal failure decomposition (`SLP`, `RFL`, `FFO`, `SEF`).
2. **Bi-Temporal Law-as-Code Oracle & Citation Proof-DAGs:** Pure `Decimal` statutory engine (`LC 123/2006`, `LC 116/2003`, `EC 132/2023`, `LC 214/2025`, `NT 2025.002`) emitting deterministic `ProofStep` DAGs, with provisional post-2026 Senate reference rates explicitly separated into versioned & counterfactual `RateSchedule` blocks (never hardcoded as law).
3. **The Fiscal Newsvendor Frontier:** Scores tax errors under statutory asymmetric penalty profiles (`audit_strict` $\gamma = 1.75$ from Lei 9.430/1996 art. 44 75% *multa de ofício*, plus `audit_strict_selic`, `self_correction`, `risk_adjusted`, and `symmetric_l1`), reporting scale-normalized $\text{EFL}_{\text{bps}}$, cluster-robust bootstrap CIs with Design Effect (`DEFF`), Murphy-decomposed Brier/BSS, and value-aware Chow CPA escalation against trivial floors.

---

## Verified Dev Floors (`split=dev`, `seed=42`, `n=910` items, `62` 5-date trajectories)

All numbers below come directly from [MEASUREMENT_CARD.json](MEASUREMENT_CARD.json) (built from `results/dev_baselines.json`, enforced by `tests/test_claims.py`). `test_frozen` (`seed 999`) has **not** been scored by any model, and no item of it has been written to disk or hashed. It is not true that it was never generated: `make validate` builds it in memory, in the `leak-probe` target and in two tests (`DECISIONS.md` D037).

| Arm | Exact Acc | Citation-DAG F1 | `audit_strict` EFL (bps) | 95% Cluster CI (bps) | DEFF | T7 SLP Rate | T7 FFO Rate | Era-held null flip rate | Era-held null accuracy |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `oracle_engine` *(ceiling)* | `1.0000` | `1.0000` | `0.00` | `[0.00, 0.00]` | `1.000` | `0.0000` | `0.0000` | `0.0000` | `1.0000` |
| `stale_law` *(2025 law floor)* | `0.5154` | `0.6260` | `403.85` | `[284.19, 531.75]` | `4.544` | `0.7500` | `0.0000` | `0.0000` | `0.3333` |
| `always_abstain` *($c_{\text{CPA}}=\text{R\$ 150}$)* | `0.0000` | `0.0242` | `623.94` | `[514.31, 760.53]` | `2.508` | `0.0000` | `0.0000` | `n/a` | `0.0000` |
| `schema_only` | `0.0352` | `0.0242` | `1275.25` | `[1071.33, 1517.16]` | `5.405` | `0.0000` | `1.0000` | `0.0000` | `0.0000` |
| `flag_everything` | `0.0000` | `0.0242` | `1686.20` | `[1567.29, 1817.70]` | `4.235` | `0.0000` | `1.0000` | `0.0000` | `0.0000` |
| `zero_tax_floor` | `0.2110` | `0.0242` | `2092.54` | `[1792.05, 2454.83]` | `5.664` | `0.0000` | `0.0000` | `0.0000` | `0.0000` |

The last two columns cover the `12` era-held null controls added in D034: the same kind of transaction as a treated trajectory, priced at five dates inside one statutory era, so the gold is one non-zero amount. The flip rate is the share of those trajectories whose answers moved between dates; `n/a` means no trajectory could be read (every answer was an abstention). `stale_law` never flips and is wrong on the two windows after 2025, and `zero_tax_floor`, which is right on every export control, is right on none of them. The T7 SLP and FFO columns still cover only the milestone trajectories and the export controls, and `FFO` there counts any wrong answer on an export, not a change of answer. No model has answered an era-held control. A balanced T7 sample (2 treated trajectories in each of the 36 fact patterns plus 25 era-held controls, from a draw of 800 items per family) exists for `dev` and `val_cal`; the extension to 4 per fact pattern exists for `val_cal` and not for `dev`, where the smallest cell holds `2` (`data/manifests/t7_balanced_design.json`, `contabench t7-sample`).

Note the cluster Design Effect (`DEFF = 2.508` to `5.664`): naive item-level i.i.d. bootstraps would understate standard errors by more than $2\times$.

### Known gold defects under these numbers

Two defects in the gold are declared and not fixed on this tree (`DECISIONS.md` D036, known limit 1, and D037; `ISSUES.md` issue 14). Every floor row above and every pilot row below is scored against that gold. The counts are in `data/manifests/known_gold_defects.json`, written by `scripts/known_gold_defects.py` from the generated splits and rebuilt by `tests/test_known_gold_defects.py`.

| Split | Items | Imposto Seletivo left out of the ICMS base | T2 without the ADCT art. 128 proportion | Items with known-wrong gold | Share of the split |
|---|---:|---:|---:|---:|---:|
| `dev` | `910` | `22` | `31` | `53` | `5.82%` |
| `val_cal` | `910` | `14` | `31` | `45` | `4.95%` |

- **Imposto Seletivo left out of the ICMS base.** On T6 goods items that carry a selective-tax category and are dated 2027 to 2032, the engine grosses up ICMS on the net price alone. The excerpt under `LC87_ART13_ICMS_POR_DENTRO` in `data/statutes/corpus.json` (LC 87/1996 art. 13 § 1º, III) puts the Imposto Seletivo in the ICMS base from 2027. No T7 item is affected at 100 items per family.
- **T2 without the ADCT art. 128 proportion.** T2 items dated 2029 to 2032 price ICMS at the full rate, while T4, T6 and T7 apply the art. 128 proportion to the same tax on the same date.
- **Size.** Both shares are above the 2% error rate that Guard G-a allows the blinded professional review to find. No item carries both defects.
- **What is not known.** The floors and the pilot have not been scored against corrected gold on this tree, so the size and the sign of the change in any row are unmeasured. `oracle_engine` scores `1.0000` because it is the engine that wrote the gold, defects included.
- **Why they are still here.** The fixes are written, on `contabench-wave0/gold-is-icms-base` and `contabench-wave0/gold-t2-stepdown`. Each changes the gold or the prompt of pilot items, and `make replay` then cannot rebuild the committed pilot summaries without new model calls (D036).

---

## Dev and Val-Cal Pilot (Three Models — Not a Result)

A pipeline shakedown run before the pre-registration is frozen: `opencode-go/deepseek-v4.1-flash` on both splits, with three seeds on `val_cal`, and `opencode-go/glm-5.3-flash` and `opencode-go/qwen3.8-flash` on `val_cal` once. Every run takes the first 10 items per family plus the first 10 T7 trajectories (`110` items), one prompt variant, at temperature 0. Numbers are read from `results/llm_runs/*_summary.json`. The `dev` prompts were revised after reading this model's answers (`DECISIONS.md` D009, D012, D013, D015). `val_cal` was first run after those revisions; three more fixes then came from reading it (D015), and the T3 items were rebuilt and answered again after D017, so neither split is untouched. No `test_frozen` item has been shown to a model, written to disk or hashed; the split is built in memory by `make validate` (D037).

| Model | Arm | Split | Seed | Prompt variant | Unparseable | Accuracy (±R$ 0.05) | Accuracy (±R$ 0.01) | `fields` accuracy (50 items) | `audit_strict` EFL (bps) | 95% Cluster CI (bps) | Citation-DAG F1 | Abstain rate | Adaptive ECE | T7 accuracy | T7 SLP count |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `dev` | `0` | `0` | `3` | `0.5182` | `0.4636` | `0.7520` | `302.47` | `[192.23, 439.66]` | `n/a` | `0.0000` | `0.3796` | `0.5200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `dev` | `0` | `0` | `0` | `0.8818` | `0.7545` | `0.8840` | `41.48` | `[11.54, 84.95]` | `0.7541` | `0.0000` | `0.0763` | `0.9400` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `0` | `0` | `0` | `0.4727` | `0.4273` | `0.7800` | `258.97` | `[177.40, 351.87]` | `n/a` | `0.0000` | `0.4209` | `0.4800` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `1` | `0` | `0` | `0.4818` | `0.4636` | `0.7660` | `233.37` | `[152.17, 318.92]` | `n/a` | `0.0000` | `0.4091` | `0.4600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `2` | `0` | `0` | `0.4727` | `0.4545` | `0.8000` | `286.87` | `[184.96, 413.07]` | `n/a` | `0.0000` | `0.4254` | `0.5200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `0` | `1` | `1` | `0.5000` | `0.4818` | `0.8060` | `208.07` | `[120.70, 320.24]` | `n/a` | `0.0000` | `0.3968` | `0.4600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `0` | `2` | `3` | `0.4818` | `0.4636` | `0.7400` | `266.64` | `[138.16, 465.45]` | `n/a` | `0.0000` | `0.4191` | `0.4200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `0` | `0` | `0.8818` | `0.8000` | `0.8980` | `64.35` | `[27.59, 111.81]` | `0.7320` | `0.0000` | `0.0990` | `0.9600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `1` | `0` | `0` | `0.8818` | `0.8000` | `0.9200` | `49.77` | `[17.60, 86.54]` | `0.7372` | `0.0000` | `0.0801` | `0.9200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `2` | `0` | `0` | `0.9091` | `0.8364` | `0.9520` | `38.17` | `[13.00, 75.00]` | `0.7337` | `0.0000` | `0.0580` | `0.9600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `1` | `0` | `0.9000` | `0.8182` | `0.8640` | `59.78` | `[18.74, 113.32]` | `0.7588` | `0.0000` | `0.0791` | `0.9600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `2` | `0` | `0.8818` | `0.7909` | `0.9300` | `59.32` | `[27.98, 100.87]` | `0.7234` | `0.0000` | `0.0895` | `0.9400` | `0` |
| `opencode-go/glm-5.3-flash` | `arm0_parametric` | `val_cal` | `0` | `0` | `51` | `0.2455` | `0.2364` | `0.2820` | `1079.52` | `[765.98, 1442.96]` | `n/a` | `0.0000` | `0.4431` | `0.3200` | `0` |
| `opencode-go/glm-5.3-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `0` | `26` | `0.5545` | `0.5091` | `0.5420` | `463.92` | `[290.86, 686.62]` | `0.5088` | `0.0000` | `0.2496` | `0.6000` | `0` |
| `opencode-go/qwen3.8-flash` | `arm0_parametric` | `val_cal` | `0` | `0` | `0` | `0.3455` | `0.3455` | `0.7000` | `629.07` | `[411.86, 836.19]` | `n/a` | `0.0000` | `0.4251` | `0.3400` | `0` |
| `opencode-go/qwen3.8-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `0` | `0` | `0.7364` | `0.7091` | `0.8560` | `87.36` | `[49.21, 136.43]` | `0.6364` | `0.0000` | `0.1616` | `0.7000` | `0` |

Across the three seeds of `deepseek-v4.1-flash` on `val_cal` (prompt variant 0), accuracy ranged `0.4727`–`0.4818` closed-book and `0.8818`–`0.9091` with statute text; EFL ranged `233.37`–`286.87` and `38.17`–`64.35` bps. At temperature 0 the seeds measure the provider's run-to-run variation on the same items, not sampling spread and not item variance, so no margin is claimed from them.

Across the three prompt paraphrases (seed 0, `val_cal`), closed-book accuracy ranged `0.4727`–`0.5000` and EFL `208.07`–`266.64` bps; with statute text accuracy ranged `0.8818`–`0.9000` and EFL `59.32`–`64.35` bps. One run per paraphrase, so this is a range, not an interval.

`opencode-go/deepseek-v4.1-flash` `arm0_parametric` (dev, seed 0, variant 0): `3` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`3` unparseable in all).

`opencode-go/deepseek-v4.1-flash` `arm0_parametric` (val_cal, seed 0, variant 1): `1` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`1` unparseable in all).

`opencode-go/deepseek-v4.1-flash` `arm0_parametric` (val_cal, seed 0, variant 2): `3` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`3` unparseable in all).

`opencode-go/glm-5.3-flash` `arm0_parametric` (val_cal, seed 0, variant 0): `50` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`51` unparseable in all). That row measures the budget as much as the model.

`opencode-go/glm-5.3-flash` `arm1b_oracle_statute` (val_cal, seed 0, variant 0): `22` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`26` unparseable in all). That row measures the budget as much as the model.

What the pilot showed about the benchmark, not the model:

- **It found wrong gold repeatedly.** Reading answers against primary sources turned up errors in ISS withholding, the 2027–2028 IBS charge, the 2026 PIS/COFINS offset, the situs of subitem 17.05, NFS-e obligation dates, and three NF-e coding rules (D008, D009, D013, D015). A later read-only review found T2 pricing 2030 items without the ICMS step-down (D040). All sat in rules no government calculator checks, and no tax professional has reviewed the rest.
- **It found an underspecified contract.** Inputs without a stated meaning and answer formats without a stated vocabulary were scored as model errors until D012 and D015. The glossary added there makes T6/T7 easier than before.
- **EFL is unstable at this size.** It is dominated by a few large misses: with statute text, runs on the same `val_cal` items differ by a factor of `1.69`. Accuracy moves much less.
- **Known-wrong gold is inside every pilot subset.** `3` of the `110` `dev` pilot items (`dev_T2_0002`, `dev_T2_0008`, `dev_T6_0001`) and `4` of the `110` `val_cal` pilot items (`val_cal_T2_0002`, `val_cal_T2_0005`, `val_cal_T2_0008`, `val_cal_T6_0008`) carry one of the two defects listed under the floor table, so all `2` `dev` rows and all `14` `val_cal` rows above are scored against it (`data/manifests/known_gold_defects.json`; `DECISIONS.md` D036 and D037; `ISSUES.md` issue 14). With statute text the model is shown the `LC87_ART13_ICMS_POR_DENTRO` excerpt, which puts the Imposto Seletivo in the ICMS base from 2027, and is then scored against gold that leaves it out. No row has been re-scored against corrected gold.
- **The statute-text rows predate one gold fix and do not replay.** D039 put the Imposto Seletivo in the ICMS base from 2027 and changed the gold of one T6 item in each pilot subset (`data/manifests/gold_diff_d039.json`). The `arm0_parametric` rows above were re-scored against the corrected gold from the committed answers; their prompts did not change. The `arm1b_oracle_statute` rows were not: the T6 statute context gained a rule, so their T6 answers were given to a prompt this tree no longer renders, no model was called again, and `make replay` fails on those eight summaries until the answers are collected (`ISSUES.md` 14). Closed-book and statute-text rows are therefore not scored against the same gold on that item. The floor table is on the current gold.
- **Closed-book, no model is clearly better than the stale-law floor** (`403.85` bps on all 910 dev items, which since D034 include 60 era-held control items no pilot run answered; the pilot is a 110-item subset, so the comparison is rough). The highest closed-book EFL among the other models is `1079.52` bps (`opencode-go/glm-5.3-flash`), above the floor.
- **Citation F1 is not scored closed-book** (rule ids are never shown there). With statute text the ids are printed in the context, so the F1 measures selection among them.
- **Abstention is untested:** the highest abstain rate in any run is `0.0000`.
- **SLP count is `0` over all runs:** no wrong post-2025 answer equalled the 2025 answer. The temporal failure this benchmark is built around was not observed in any model on these subsets.
- **The directional quantity of D033 is close to unmeasured here.** No prompt asks for the amount per tax, so stale minus anticipation rests on what a model volunteers. Over the `16` pilot runs, between `0` and `5` of the `21` stale-eligible answers in a run report a component, and `0` of the `7` anticipation-eligible answers do in any run. The one non-zero stale rate (`0.0476`, `opencode-go/qwen3.8-flash` `arm0_parametric`) is `1` answer. A zero in the other runs is silence, not evidence that the behaviour is absent. `tests/test_directional_endpoint.py` checks the scorer on scripted policies, not on a model.
- **Other models change the level, and the pilot cannot say more.** Their rows are above; with one run per arm no difference between models is claimed.
- **The T2 answers predate a gold fix.** T2 now applies the ADCT art. 128 step-down (D040). `160` of the `1760` pilot answers (every T2 answer) were given to the earlier T2 prompt, and `46` were scored against gold that has since changed (`data/manifests/t2_stepdown_gold_diff.json`). They were not collected again, so every row above still includes them.
- **Cost:** the usage logs hold `2810` calls at a list cost of US$ `23.00`, including calls whose prompts were later superseded.
- **Provenance:** `0` of the `3170` committed answer rows record the model string the provider returned, a response id or a timestamp (`data/manifests/raw_row_provenance_audit.json`). The pilot ran before the harness stored them and they cannot be recovered, so which model snapshot answered, and when, rests on the gateway alias alone. Rows written from now on carry them (`DECISIONS.md` D028).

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
make validate      # lint + pytest (incl. RFB receipt check) + cross-split decision-content leak-probe + gold-check + replay + offline invariants + privacy-gate
make replay        # rebuild every committed result artifact from the committed raw rows and compare bytes; no model call, no key
make gold-check    # engine fingerprint and dev/val_cal gold hashes match data/manifests/gold_hashes.json
make manifests     # rewrite both manifests after an engine, gold or result change (a gold-hash change needs a DECISIONS.md entry)
make baselines     # regenerate results/dev_baselines.json and MEASUREMENT_CARD.json
make cpa-pack      # export blinded 200-item stratified packet for CRC CPA audit
```

`make replay` shows that the scorer and gold in this tree turn the committed raw answers into the committed summaries. It does not show that the answers are what a provider returned, or that the gold is right. `test_frozen` is in neither manifest: it is hashed at the freeze, before any model is scored on it (`DECISIONS.md` D026). `make validate` does build it in memory: the `leak-probe` target at 100 items per family, `tests/test_determinism_and_leakage.py` at 40, and `tests/test_tipi_ipi_check.py` for T1 only. `data/manifests/leak_probe.json` holds counts of that split and no item of it. Nothing of it is written, hashed or scored (D037). `.github/workflows/validate.yml` runs `make validate` on a clean checkout under the lowest and highest supported Python.

## Sovereign RFB Table Verification (Pinned)

All three MIT-licensed Receita Federal calculators (Portaria Cotec nº 342) are pinned in `data/manifests/rfb_repos_manifest.json` (`calculadora-rtc-regime-regular@f1eebd7`, `calculadora-rtc-simples-nacional@a926d5a`, `calculadora-rtc-gerador-danfse@8d79e6b`). All 73 official Flyway SQLite migrations (through `V0073__nova_tabela_cclasstrib_30_10_2026.sql`) build cleanly in pure Python `sqlite3` (57 tables, 0 FK issues; 15,162 NCMs, 5,573 municipalities, 255 LC 116 items, 202 official `cClassTrib` codes exported to `data/tables/rfb_cclasstrib_verified.json` and unit-tested in `tests/test_rfb_alignment.py`).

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

Closed since the first pilot: the Imposto Seletivo is in the ICMS base from 2027 (D039); the oracle-statute arm is built from hashed primary text and every cited rule has an excerpt (`data/statutes/corpus.json`, D009, D013, D015); citation, tolerance and `fields` scoring are decided (D010); the answer cache is bound to the prompt hash; RFB's Simples Nacional Q&A gives T3 its first outside check (D014); T3 has a temporal shift of its own (D017); IPI rates are checked against RFB's compiled TIPI (D018).

Open:

1. **Professional review.** The blinded 200-item CRC accountant / tax-attorney audit (`data/manifests/cpa_blinded_pack.jsonl`, Guard G-a `< 2%` error) has no reviewer. Gold errors kept turning up without one (D008–D015), which is the argument for not freezing before it. Anchor A (CFC exam items) stays suspended (D006).
2. **T1-Real is data, not a family.** `data/cosit/ceclam_rulings.jsonl` holds `4555` real classification rulings from RFB's Ceclam compendium (`223` numbered 2025, the latest year it covers). They carry no tax amount, so they are scored as a descriptive diagnostic outside the hypotheses (D016), and nothing in the file postdates current models' training.
3. **The 2027 start-of-activity rule is provisional.** T3 models the 2027 revenue window from the statute and the start-of-activity rule from RFB's Q&A and an RFB course slide (D017, D025). Resolução CGSN 190/2026 amended Resolução CGSN 140 for 2027, but its text was not read, so both rules stay `provisional`; the engine refuses Fator R in other start-of-activity months and revenue segregation from 2027 (D024).
4. **Unverified inputs remain:** several T2 codes rest on a 2014 RFB Q&A (D015); T5 exposure weights are this benchmark's convention; the cigarette IPI rate is a stated assumption, the one code of `16` that does not match RFB's compiled TIPI (`data/manifests/tipi_ipi_check.json`, D018).
5. **The third model's runs are cut short by the token budget.** `opencode-go/glm-5.3-flash` hit the 32,000-token budget on 50 of 110 closed-book answers, 22 of 110 with statute text and 37 of 120 T1-Real rulings, so its rows are not comparable with the other models' (D022, D023, D025, `ISSUES.md`). Seeds at temperature 0 measure run-to-run variation only, and nothing varies the sampled items. Then tag `prereg-v1`, and only then run `contabench eval-llm` on `seed 999`.
6. **The decision function has read no model answer.** `src/contabench/analysis/confirmatory.py` turns scored T7 answers into one of a closed list of outcomes whose wording is written in advance, including the outcomes that end the temporal claim (D030). It is checked on planted effects only (`data/manifests/confirmatory_planted_effects.json`): the interval K1 reads on the closed-book rate alone covers less than the 0.93 the roadmap asks for at 72 trajectories, and no correction is applied. The scorer that feeds it stale and anticipation flags is separate work.
7. **Two known gold defects are open.** The Imposto Seletivo is left out of the ICMS base on T6 items dated 2027 to 2032, and T2 prices ICMS without the ADCT art. 128 proportion in 2029 to 2032: `53` of `910` `dev` items and `45` of `910` `val_cal` items (`data/manifests/known_gold_defects.json`, table under the floors). The fixes are on two unmerged branches and need a pilot collected against the corrected gold and prompts, or a decision to withdraw the pilot summaries (`DECISIONS.md` D036, D037; `ISSUES.md` issue 14). Both shares are above the Guard G-a limit, so tagging `prereg-v1` on this gold would freeze a known defect.
