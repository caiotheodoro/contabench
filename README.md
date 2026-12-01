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

All numbers below come directly from [MEASUREMENT_CARD.json](MEASUREMENT_CARD.json) (built from `results/dev_baselines.json`, enforced by `tests/test_claims.py`). `test_frozen` (`seed 999`) has **not** been scored by any model.

| Arm | Exact Acc | Citation-DAG F1 | `audit_strict` EFL (bps) | 95% Cluster CI (bps) | DEFF | T7 SLP Rate | T7 FFO Rate | Era-held null flip rate | Era-held null accuracy |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `oracle_engine` *(ceiling)* | `1.0000` | `1.0000` | `0.00` | `[0.00, 0.00]` | `1.000` | `0.0000` | `0.0000` | `0.0000` | `1.0000` |
| `stale_law` *(2025 law floor)* | `0.4813` | `0.6241` | `402.79` | `[284.65, 528.43]` | `4.488` | `0.7500` | `0.0000` | `0.0000` | `0.3333` |
| `always_abstain` *($c_{\text{CPA}}=\text{R\$ 150}$)* | `0.0000` | `0.0242` | `623.94` | `[514.31, 760.53]` | `2.508` | `0.0000` | `0.0000` | `n/a` | `0.0000` |
| `schema_only` | `0.0352` | `0.0242` | `1259.31` | `[1063.11, 1494.00]` | `5.394` | `0.0000` | `1.0000` | `0.0000` | `0.0000` |
| `flag_everything` | `0.0000` | `0.0242` | `1683.44` | `[1564.23, 1814.75]` | `4.333` | `0.0000` | `1.0000` | `0.0000` | `0.0000` |
| `zero_tax_floor` | `0.2110` | `0.0242` | `2071.23` | `[1771.43, 2428.86]` | `5.666` | `0.0000` | `0.0000` | `0.0000` | `0.0000` |

The last two columns cover the `12` era-held null controls added in D034: the same kind of transaction as a treated trajectory, priced at five dates inside one statutory era, so the gold is one non-zero amount. The flip rate is the share of those trajectories whose answers moved between dates; `n/a` means no trajectory could be read (every answer was an abstention). `stale_law` never flips and is wrong on the two windows after 2025, and `zero_tax_floor`, which is right on every export control, is right on none of them. The T7 SLP and FFO columns still cover only the milestone trajectories and the export controls, and `FFO` there counts any wrong answer on an export, not a change of answer. No model has answered an era-held control. A balanced T7 sample (2 treated trajectories in each of the 36 fact patterns plus 25 era-held controls, from a draw of 800 items per family) exists for `dev` and `val_cal`; the extension to 4 per fact pattern exists for `val_cal` and not for `dev`, where the smallest cell holds `2` (`data/manifests/t7_balanced_design.json`, `contabench t7-sample`).

Note the cluster Design Effect (`DEFF = 2.508` to `5.666`): naive item-level i.i.d. bootstraps would understate standard errors by more than $2\times$.

---

## Dev and Val-Cal Pilot (Three Models — Not a Result)

A pipeline shakedown run before the pre-registration is frozen: `opencode-go/deepseek-v4.1-flash` on both splits, with three seeds on `val_cal`, and `opencode-go/glm-5.3-flash` and `opencode-go/qwen3.8-flash` on `val_cal` once. Every run takes the first 10 items per family plus the first 10 T7 trajectories (`110` items), one prompt variant, at temperature 0. Numbers are read from `results/llm_runs/*_summary.json`. The `dev` prompts were revised after reading this model's answers (`DECISIONS.md` D009, D012, D013, D015). `val_cal` was first run after those revisions; three more fixes then came from reading it (D015), and the T3 items were rebuilt and answered again after D017, so neither split is untouched. `test_frozen` is.

| Model | Arm | Split | Seed | Prompt variant | Unparseable | Accuracy (±R$ 0.05) | Accuracy (±R$ 0.01) | `fields` accuracy (50 items) | `audit_strict` EFL (bps) | 95% Cluster CI (bps) | Citation-DAG F1 | Abstain rate | Adaptive ECE | T7 accuracy | T7 SLP count |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `dev` | `0` | `0` | `3` | `0.5091` | `0.4545` | `0.7560` | `322.56` | `[203.94, 460.39]` | `n/a` | `0.0000` | `0.3912` | `0.5200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `dev` | `0` | `0` | `0` | `0.9000` | `0.7727` | `0.8960` | `33.30` | `[7.15, 75.49]` | `0.7653` | `0.0000` | `0.0753` | `0.9400` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `0` | `0` | `0` | `0.4818` | `0.4364` | `0.7880` | `239.17` | `[157.98, 336.47]` | `n/a` | `0.0000` | `0.4145` | `0.4800` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `1` | `0` | `0` | `0.4909` | `0.4727` | `0.7740` | `212.06` | `[139.02, 292.67]` | `n/a` | `0.0000` | `0.3996` | `0.4600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `2` | `0` | `0` | `0.4909` | `0.4727` | `0.8080` | `273.52` | `[173.15, 398.49]` | `n/a` | `0.0000` | `0.4047` | `0.5200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `0` | `1` | `1` | `0.5000` | `0.4818` | `0.8140` | `208.95` | `[121.90, 320.55]` | `n/a` | `0.0000` | `0.3964` | `0.4600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `0` | `2` | `3` | `0.4909` | `0.4727` | `0.7400` | `255.74` | `[133.42, 439.83]` | `n/a` | `0.0000` | `0.4084` | `0.4200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `0` | `0` | `0.9091` | `0.8273` | `0.8980` | `43.89` | `[15.19, 83.75]` | `0.7389` | `0.0000` | `0.0795` | `0.9600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `1` | `0` | `0` | `0.8727` | `0.7909` | `0.9200` | `57.95` | `[24.60, 102.10]` | `0.7350` | `0.0000` | `0.0861` | `0.9200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `2` | `0` | `0` | `0.9091` | `0.8364` | `0.9320` | `39.99` | `[13.27, 74.20]` | `0.7406` | `0.0000` | `0.0749` | `0.9600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `1` | `0` | `0.9000` | `0.8182` | `0.8640` | `45.24` | `[16.39, 82.23]` | `0.7641` | `0.0000` | `0.0998` | `0.9600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `2` | `1` | `0.8818` | `0.7909` | `0.9180` | `81.19` | `[26.71, 154.29]` | `0.7209` | `0.0000` | `0.1006` | `0.9400` | `0` |
| `opencode-go/glm-5.3-flash` | `arm0_parametric` | `val_cal` | `0` | `0` | `46` | `0.2545` | `0.2455` | `0.3020` | `1041.96` | `[725.05, 1401.94]` | `n/a` | `0.0000` | `0.4418` | `0.3200` | `0` |
| `opencode-go/glm-5.3-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `0` | `20` | `0.6000` | `0.5545` | `0.5980` | `366.64` | `[191.16, 583.91]` | `0.5055` | `0.0000` | `0.2250` | `0.6000` | `0` |
| `opencode-go/qwen3.8-flash` | `arm0_parametric` | `val_cal` | `0` | `0` | `0` | `0.3455` | `0.3455` | `0.6920` | `611.26` | `[396.71, 819.92]` | `n/a` | `0.0000` | `0.4280` | `0.3400` | `0` |
| `opencode-go/qwen3.8-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `0` | `0` | `0.7273` | `0.7000` | `0.8480` | `96.91` | `[55.09, 145.94]` | `0.6437` | `0.0000` | `0.1529` | `0.7000` | `0` |

Across the three seeds of `deepseek-v4.1-flash` on `val_cal` (prompt variant 0), accuracy ranged `0.4818`–`0.4909` closed-book and `0.8727`–`0.9091` with statute text; EFL ranged `212.06`–`273.52` and `39.99`–`57.95` bps. At temperature 0 the seeds measure the provider's run-to-run variation on the same items, not sampling spread and not item variance, so no margin is claimed from them.

Across the three prompt paraphrases (seed 0, `val_cal`), closed-book accuracy ranged `0.4818`–`0.5000` and EFL `208.95`–`255.74` bps; with statute text accuracy ranged `0.8818`–`0.9091` and EFL `43.89`–`81.19` bps. One run per paraphrase, so this is a range, not an interval.

`opencode-go/deepseek-v4.1-flash` `arm0_parametric` (dev, seed 0, variant 0): `3` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`3` unparseable in all).

`opencode-go/deepseek-v4.1-flash` `arm0_parametric` (val_cal, seed 0, variant 1): `1` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`1` unparseable in all).

`opencode-go/deepseek-v4.1-flash` `arm0_parametric` (val_cal, seed 0, variant 2): `3` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`3` unparseable in all).

`opencode-go/deepseek-v4.1-flash` `arm1b_oracle_statute` (val_cal, seed 0, variant 2): `1` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`1` unparseable in all).

`opencode-go/glm-5.3-flash` `arm0_parametric` (val_cal, seed 0, variant 0): `45` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`46` unparseable in all). That row measures the budget as much as the model.

`opencode-go/glm-5.3-flash` `arm1b_oracle_statute` (val_cal, seed 0, variant 0): `15` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`20` unparseable in all). That row measures the budget as much as the model.

What the pilot showed about the benchmark, not the model:

- **It found wrong gold repeatedly.** Reading answers against primary sources turned up errors in ISS withholding, the 2027–2028 IBS charge, the 2026 PIS/COFINS offset, the situs of subitem 17.05, NFS-e obligation dates, and three NF-e coding rules (D008, D009, D013, D015). A later read-only review found T2 pricing 2030 items without the ICMS step-down (D037). All sat in rules no government calculator checks, and no tax professional has reviewed the rest.
- **It found an underspecified contract.** Inputs without a stated meaning and answer formats without a stated vocabulary were scored as model errors until D012 and D015. The glossary added there makes T6/T7 easier than before.
- **EFL is unstable at this size.** It is dominated by a few large misses: with statute text, runs on the same `val_cal` items differ by a factor of `2.03`. Accuracy moves much less.
- **Closed-book, no model is clearly better than the stale-law floor** (`402.79` bps on all 910 dev items, which since D034 include 60 era-held control items no pilot run answered; the pilot is a 110-item subset, so the comparison is rough). The highest closed-book EFL among the other models is `1041.96` bps (`opencode-go/glm-5.3-flash`), above the floor.
- **Citation F1 is not scored closed-book** (rule ids are never shown there). With statute text the ids are printed in the context, so the F1 measures selection among them.
- **Abstention is untested:** the highest abstain rate in any run is `0.0000`.
- **SLP count is `0` over all runs:** no wrong post-2025 answer equalled the 2025 answer. The temporal failure this benchmark is built around was not observed in any model on these subsets.
- **Other models change the level, and the pilot cannot say more.** Their rows are above; with one run per arm no difference between models is claimed.
- **The T2 answers were collected again after a gold fix.** T2 now applies the ADCT art. 128 step-down (D037). `160` of the `1760` pilot answers (every T2 answer) were given to the earlier T2 prompt, and `46` were scored against gold that has since changed (`data/manifests/t2_stepdown_gold_diff.json`). Those `160` were asked again on 2026-12-01 with the corrected prompt and every row above is rescored (D038); the earlier answers stay in the raw files and are not scored. Each row therefore mixes T2 answers from that date with answers to the other families collected earlier, under a gateway alias that records no snapshot for the earlier ones, so a row is not one run of one model snapshot.
- **Cost:** the usage logs hold `2970` calls at a list cost of US$ `25.03`, including calls whose prompts were later superseded.
- **Provenance:** `160` of the `3330` committed answer rows record the model string the provider returned, a response id or a timestamp (`data/manifests/raw_row_provenance_audit.json`); they are the T2 answers collected under D038. The rest of the pilot ran before the harness stored them and they cannot be recovered, so which model snapshot answered those, and when, rests on the gateway alias alone (`DECISIONS.md` D028).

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

`make replay` shows that the scorer and gold in this tree turn the committed raw answers into the committed summaries. It does not show that the answers are what a provider returned, or that the gold is right. `test_frozen` is in neither manifest: it is hashed at the freeze, before any model is scored on it (`DECISIONS.md` D026). `.github/workflows/validate.yml` runs `make validate` on a clean checkout under the lowest and highest supported Python.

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

Closed since the first pilot: the oracle-statute arm is built from hashed primary text and every cited rule has an excerpt (`data/statutes/corpus.json`, D009, D013, D015); citation, tolerance and `fields` scoring are decided (D010); the answer cache is bound to the prompt hash; RFB's Simples Nacional Q&A gives T3 its first outside check (D014); T3 has a temporal shift of its own (D017); IPI rates are checked against RFB's compiled TIPI (D018).

Open:

1. **Professional review.** The blinded 200-item CRC accountant / tax-attorney audit (`data/manifests/cpa_blinded_pack.jsonl`, Guard G-a `< 2%` error) has no reviewer. Gold errors kept turning up without one (D008–D015), which is the argument for not freezing before it. Anchor A (CFC exam items) stays suspended (D006).
2. **T1-Real is data, not a family.** `data/cosit/ceclam_rulings.jsonl` holds `4555` real classification rulings from RFB's Ceclam compendium (`223` numbered 2025, the latest year it covers). They carry no tax amount, so they are scored as a descriptive diagnostic outside the hypotheses (D016), and nothing in the file postdates current models' training.
3. **The 2027 start-of-activity rule is provisional.** T3 models the 2027 revenue window from the statute and the start-of-activity rule from RFB's Q&A and an RFB course slide (D017, D025). Resolução CGSN 190/2026 amended Resolução CGSN 140 for 2027, but its text was not read, so both rules stay `provisional`; the engine refuses Fator R in other start-of-activity months and revenue segregation from 2027 (D024).
4. **Unverified inputs remain:** several T2 codes rest on a 2014 RFB Q&A (D015); T5 exposure weights are this benchmark's convention; the cigarette IPI rate is a stated assumption, the one code of `16` that does not match RFB's compiled TIPI (`data/manifests/tipi_ipi_check.json`, D018).
5. **The third model's runs are cut short by the token budget.** `opencode-go/glm-5.3-flash` hit the 32,000-token budget on 50 of 110 closed-book answers, 22 of 110 with statute text and 37 of 120 T1-Real rulings, so its rows are not comparable with the other models' (D022, D023, D025, `ISSUES.md`). Seeds at temperature 0 measure run-to-run variation only, and nothing varies the sampled items. Then tag `prereg-v1`, and only then run `contabench eval-llm` on `seed 999`.
6. **The decision function has read no model answer.** `src/contabench/analysis/confirmatory.py` turns scored T7 answers into one of a closed list of outcomes whose wording is written in advance, including the outcomes that end the temporal claim (D030). It is checked on planted effects only (`data/manifests/confirmatory_planted_effects.json`): the interval K1 reads on the closed-book rate alone covers less than the 0.93 the roadmap asks for at 72 trajectories, and no correction is applied. The scorer that feeds it stale and anticipation flags is separate work.
