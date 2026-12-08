<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/contabench/main/docs/assets/mark-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/contabench/main/docs/assets/mark-light.svg" alt="" width="108" height="72" align="absmiddle">
  </picture>
  &nbsp;contabench
</h1>

<p align="center"><strong>The same transaction, taxed under the law in force on five dates across Brazil's tax reform.</strong></p>

<p align="center">
  <a href="https://github.com/caiotheodoro/contabench/blob/main/pyproject.toml"><img src="https://img.shields.io/badge/python-3.12%2B-666660?style=flat-square&amp;labelColor=111111" alt="python 3.12 or newer"></a>
  <a href="https://github.com/caiotheodoro/contabench/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-666660?style=flat-square&amp;labelColor=111111" alt="license Apache-2.0"></a>
  <a href="#remaining-pre-freeze-gates-before-tagging-prereg-v1--scoring-seed-999"><img src="https://img.shields.io/badge/test__frozen-not%20scored-666660?style=flat-square&amp;labelColor=111111" alt="test_frozen split: not scored by any model"></a>
</p>

<p align="center"><a href="#quick-verification-offline-no-api-key"><strong>Quickstart</strong></a> · <a href="#verified-dev-floors-splitdev-seed42-n850-items-50-5-date-trajectories">Results</a> · <a href="#dev-and-val-cal-pilot-three-models--not-a-result">Pilot</a> · <a href="#live-differential-fuzz-against-receita-federals-calculator">RFB check</a> · <a href="#remaining-pre-freeze-gates-before-tagging-prereg-v1--scoring-seed-999">Limits</a></p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/contabench/main/docs/assets/hero-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/contabench/main/docs/assets/hero-light.svg" alt="A staircase of eight uneven treads stepping down from left to right, one per tax regime from 2025 to 2033, labelled law in force. A sky blue square stands on five of the treads: the same transaction at five dates. A dashed line labelled stale law carries the first tread straight on, with grey squares on it at the four later dates: where an answer under the old law leaves the transaction." width="880">
  </picture>
</p>

<p align="center"><sub>One transaction at the five trajectory dates, standing on the regime in force at each. Grey squares are where the <code>stale_law</code> floor leaves it. Riser heights are drawn, not data.</sub></p>

contabench is a benchmark of Brazilian tax questions with a date attached. The consumption-tax reform phases in year by year, so the same transaction can owe a different amount depending on when it happens, and one task family asks it at five dates in a row. A deterministic engine computes the gold answer and cites the rule behind each step.

An answer is scored by what its error would cost under the statutory penalty, not only by whether it matches. The held-out split has not been scored by any model, and the model runs below are a pilot, not a result.

**Bi-temporal executable Brazilian tax benchmark & deterministic engine:** law-as-code oracles (`as_of` 2025–2033) whose CBS/IBS/Imposto Seletivo arithmetic is differential-fuzzed against Receita Federal's MIT-licensed `calculadora-rtc-regime-regular`, scored under statutory asymmetric fiscal penalties (Lei 9.430/1996 art. 44) and value-aware selective prediction.

- **Interactive web simulator (Hack Brasil 2026 — Track 05):** https://somi-fiscal.vercel.app · [`caiotheodoro/somi-fiscal`](https://github.com/caiotheodoro/somi-fiscal) (`Apache-2.0`)
- **Companion open-access research preprint (SPED ECD/EFD-Contribuições under Lei 8.218/1991, exploratory, outside Hack Brasil submitted code):** https://doi.org/10.5281/zenodo.24697525 (*Priced, not passed*, CC-BY-4.0)
- **Quick offline audit:** `make validate` runs `ruff`, `pytest`, `leak-probe`, `diff-fuzz-offline`, `privacy-gate`, and `check-no-tbd` with zero API keys.

<details>
<summary><strong>Core scientific contributions</strong></summary>

1. **Temporal Statutory Shift (`as_of` 2025–2033):** Evaluates identical underlying transactions across five statutory eras (`2025` pre-reform, `2026` test-year highlight vs art. 348 waiver, `2027` CBS full + PIS/COFINS extinction, `2029–2032` mixed *por dentro*/*por fora* step-downs, `2033` full dual VAT) paired with null-flip invariance controls for a 4-way temporal failure decomposition (`SLP`, `RFL`, `FFO`, `SEF`).
2. **Bi-Temporal Law-as-Code Oracle & Citation Proof-DAGs:** Pure `Decimal` statutory engine (`LC 123/2006`, `LC 116/2003`, `EC 132/2023`, `LC 214/2025`, `NT 2025.002`) emitting deterministic `ProofStep` DAGs, with provisional post-2026 Senate reference rates explicitly separated into versioned & counterfactual `RateSchedule` blocks (never hardcoded as law).
3. **The Fiscal Newsvendor Frontier:** Scores tax errors under statutory asymmetric penalty profiles (`audit_strict` $\gamma = 1.75$ from Lei 9.430/1996 art. 44 75% *multa de ofício*, plus `audit_strict_selic`, `self_correction`, `risk_adjusted`, and `symmetric_l1`), reporting scale-normalized $\text{EFL}_{\text{bps}}$, cluster-robust bootstrap CIs with Design Effect (`DEFF`), Murphy-decomposed Brier/BSS, and value-aware Chow CPA escalation against trivial floors.

</details>

## Verified Dev Floors (`split=dev`, `seed=42`, `n=850` items, `50` 5-date trajectories)

All numbers below come directly from [MEASUREMENT_CARD.json](MEASUREMENT_CARD.json) (built from `results/dev_baselines.json`, enforced by `tests/test_claims.py`). `test_frozen` (`seed 999`) has **not** been scored by any model.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/contabench/main/docs/assets/fig-floors-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/contabench/main/docs/assets/fig-floors-light.svg" alt="Dot and interval chart of audit_strict EFL in basis points for the six arms of the measurement card, lowest loss first. The table below carries the same numbers." width="880">
  </picture>
</p>

<p align="center"><sub><code>audit_strict</code> EFL in basis points of transaction value, mean and 95% cluster bootstrap interval, for every arm in <code>MEASUREMENT_CARD.json</code>. Regenerate with <code>python scripts/make_readme_figure.py</code>.</sub></p>

| Arm | Exact Acc | Citation-DAG F1 | `audit_strict` EFL (bps) | 95% Cluster CI (bps) | DEFF | T7 SLP Rate | T7 FFO Rate |
|---|---:|---:|---:|---|---:|---:|---:|
| `oracle_engine` *(ceiling)* | `1.0000` | `1.0000` | `0.00` | `[0.00, 0.00]` | `1.000` | `0.0000` | `0.0000` |
| `stale_law` *(2025 law floor)* | `0.5282` | `0.6375` | `370.84` | `[255.70, 490.14]` | `4.352` | `0.7500` | `0.0000` |
| `always_abstain` *($c_{\text{CPA}}=\text{R\$ 150}$)* | `0.0000` | `0.0259` | `606.49` | `[488.05, 731.96]` | `2.677` | `0.0000` | `0.0000` |
| `schema_only` | `0.0376` | `0.0259` | `1243.60` | `[1030.47, 1483.30]` | `5.390` | `0.0000` | `1.0000` |
| `flag_everything` | `0.0000` | `0.0259` | `1713.82` | `[1589.26, 1850.10]` | `4.065` | `0.0000` | `1.0000` |
| `zero_tax_floor` | `0.2259` | `0.0259` | `1997.35` | `[1676.78, 2368.30]` | `5.709` | `0.0000` | `0.0000` |

Note the cluster Design Effect (`DEFF = 2.677` to `5.709`): naive item-level i.i.d. bootstraps would understate standard errors by more than $2\times$.

## Quick Verification (Offline, No API Key)

Install once with `make install`, which runs `uv sync --extra dev`.

```bash
make validate      # lint + pytest (incl. RFB receipt check) + cross-split decision-content leak-probe + offline invariants + privacy-gate
make baselines     # regenerate results/dev_baselines.json and MEASUREMENT_CARD.json
make cpa-pack      # export blinded 200-item stratified packet for CRC CPA audit
```

## Dev and Val-Cal Pilot (Three Models — Not a Result)

A pipeline shakedown run before the pre-registration is frozen: `opencode-go/deepseek-v4.1-flash` on both splits, with three seeds on `val_cal`, and `opencode-go/glm-5.3-flash` and `opencode-go/qwen3.8-flash` on `val_cal` once. Every run takes the first 10 items per family plus the first 10 T7 trajectories (`110` items), one prompt variant, at temperature 0. Numbers are read from `results/llm_runs/*_summary.json`. The `dev` prompts were revised after reading this model's answers (`DECISIONS.md` D009, D012, D013, D015). `val_cal` was first run after those revisions; three more fixes then came from reading it (D015), and the T3 items were rebuilt and answered again after D017, so neither split is untouched. `test_frozen` is.

<details>
<summary>Every pilot run, one row per run, and the answers cut short by the token budget</summary>

| Model | Arm | Split | Seed | Prompt variant | Unparseable | Accuracy (±R$ 0.05) | Accuracy (±R$ 0.01) | `fields` accuracy (50 items) | `audit_strict` EFL (bps) | 95% Cluster CI (bps) | Citation-DAG F1 | Abstain rate | Adaptive ECE | T7 accuracy | T7 SLP count |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `dev` | `0` | `0` | `3` | `0.5182` | `0.4636` | `0.7520` | `303.47` | `[192.31, 440.80]` | `n/a` | `0.0000` | `0.3796` | `0.5200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `dev` | `0` | `0` | `0` | `0.8818` | `0.7545` | `0.8840` | `41.48` | `[11.54, 84.95]` | `0.7541` | `0.0000` | `0.0763` | `0.9400` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `0` | `0` | `0` | `0.4727` | `0.4273` | `0.7800` | `259.85` | `[178.89, 351.87]` | `n/a` | `0.0000` | `0.4209` | `0.4800` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `1` | `0` | `0` | `0.4818` | `0.4636` | `0.7660` | `231.83` | `[149.57, 317.21]` | `n/a` | `0.0000` | `0.4091` | `0.4600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `2` | `0` | `0` | `0.4727` | `0.4545` | `0.8000` | `285.34` | `[184.96, 411.61]` | `n/a` | `0.0000` | `0.4254` | `0.5200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `0` | `1` | `1` | `0.5000` | `0.4818` | `0.8060` | `208.95` | `[121.73, 320.55]` | `n/a` | `0.0000` | `0.3968` | `0.4600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `val_cal` | `0` | `2` | `3` | `0.4818` | `0.4636` | `0.7400` | `267.51` | `[138.97, 466.32]` | `n/a` | `0.0000` | `0.4191` | `0.4200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `0` | `0` | `0.8818` | `0.8000` | `0.8980` | `64.35` | `[27.59, 111.81]` | `0.7320` | `0.0000` | `0.0990` | `0.9600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `1` | `0` | `0` | `0.8818` | `0.8000` | `0.9200` | `49.77` | `[17.60, 86.54]` | `0.7372` | `0.0000` | `0.0801` | `0.9200` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `2` | `0` | `0` | `0.9091` | `0.8364` | `0.9520` | `38.17` | `[13.00, 75.00]` | `0.7337` | `0.0000` | `0.0580` | `0.9600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `1` | `0` | `0.9000` | `0.8182` | `0.8640` | `59.78` | `[18.74, 113.32]` | `0.7588` | `0.0000` | `0.0791` | `0.9600` | `0` |
| `opencode-go/deepseek-v4.1-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `2` | `0` | `0.8818` | `0.7909` | `0.9300` | `59.32` | `[27.98, 100.87]` | `0.7234` | `0.0000` | `0.0895` | `0.9400` | `0` |
| `opencode-go/glm-5.3-flash` | `arm0_parametric` | `val_cal` | `0` | `0` | `51` | `0.2455` | `0.2364` | `0.2820` | `1080.40` | `[766.85, 1444.03]` | `n/a` | `0.0000` | `0.4431` | `0.3200` | `0` |
| `opencode-go/glm-5.3-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `0` | `26` | `0.5545` | `0.5091` | `0.5420` | `463.92` | `[290.86, 686.62]` | `0.5088` | `0.0000` | `0.2496` | `0.6000` | `0` |
| `opencode-go/qwen3.8-flash` | `arm0_parametric` | `val_cal` | `0` | `0` | `0` | `0.3455` | `0.3455` | `0.7000` | `629.95` | `[411.86, 836.99]` | `n/a` | `0.0000` | `0.4251` | `0.3400` | `0` |
| `opencode-go/qwen3.8-flash` | `arm1b_oracle_statute` | `val_cal` | `0` | `0` | `0` | `0.7364` | `0.7091` | `0.8560` | `87.36` | `[49.21, 136.43]` | `0.6364` | `0.0000` | `0.1616` | `0.7000` | `0` |

`opencode-go/deepseek-v4.1-flash` `arm0_parametric` (dev, seed 0, variant 0): `3` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`3` unparseable in all).

`opencode-go/deepseek-v4.1-flash` `arm0_parametric` (val_cal, seed 0, variant 1): `1` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`1` unparseable in all).

`opencode-go/deepseek-v4.1-flash` `arm0_parametric` (val_cal, seed 0, variant 2): `3` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`3` unparseable in all).

`opencode-go/glm-5.3-flash` `arm0_parametric` (val_cal, seed 0, variant 0): `50` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`51` unparseable in all). That row measures the budget as much as the model.

`opencode-go/glm-5.3-flash` `arm1b_oracle_statute` (val_cal, seed 0, variant 0): `22` of `110` answers ran out of the `32000`-token budget while reasoning and are scored as unparseable (`26` unparseable in all). That row measures the budget as much as the model.

</details>

Across the three seeds of `deepseek-v4.1-flash` on `val_cal` (prompt variant 0), accuracy ranged `0.4727`–`0.4818` closed-book and `0.8818`–`0.9091` with statute text; EFL ranged `231.83`–`285.34` and `38.17`–`64.35` bps. At temperature 0 the seeds measure the provider's run-to-run variation on the same items, not sampling spread and not item variance, so no margin is claimed from them.

Across the three prompt paraphrases (seed 0, `val_cal`), closed-book accuracy ranged `0.4727`–`0.5000` and EFL `208.95`–`267.51` bps; with statute text accuracy ranged `0.8818`–`0.9000` and EFL `59.32`–`64.35` bps. One run per paraphrase, so this is a range, not an interval.

What the pilot showed about the benchmark, not the model:

- **It found wrong gold repeatedly.** Reading answers against primary sources turned up errors in ISS withholding, the 2027–2028 IBS charge, the 2026 PIS/COFINS offset, the situs of subitem 17.05, NFS-e obligation dates, and three NF-e coding rules (D008, D009, D013, D015). All sat in rules no government calculator checks, and no tax professional has reviewed the rest.
- **It found an underspecified contract.** Inputs without a stated meaning and answer formats without a stated vocabulary were scored as model errors until D012 and D015. The glossary added there makes T6/T7 easier than before.
- **EFL is unstable at this size.** It is dominated by a few large misses: with statute text, runs on the same `val_cal` items differ by a factor of `1.69`. Accuracy moves much less.
- **Closed-book, no model is clearly better than the stale-law floor** (`370.84` bps on all 850 dev items; the pilot is a 110-item subset, so the comparison is rough). The highest closed-book EFL among the other models is `1080.40` bps (`opencode-go/glm-5.3-flash`), above the floor.
- **Citation F1 is not scored closed-book** (rule ids are never shown there). With statute text the ids are printed in the context, so the F1 measures selection among them.
- **Abstention is untested:** the highest abstain rate in any run is `0.0000`.
- **SLP count is `0` over all runs:** no wrong post-2025 answer equalled the 2025 answer. The temporal failure this benchmark is built around was not observed in any model on these subsets.
- **Other models change the level, and the pilot cannot say more.** Their rows are above; with one run per arm no difference between models is claimed.
- **Cost:** the usage logs hold `2810` calls at a list cost of US$ `23.00`, including calls whose prompts were later superseded.

### T1-Real: real classification rulings (descriptive)

Closed-book NCM classification of rulings from RFB's Ceclam compendium, `dev` third, 60 rulings per stratum, read from `results/t1_real/*_summary.json`. Each cell is the share of answers agreeing with the ruling at that many digits, with a cluster-bootstrap 95% interval. The 2025 rulings (`post_cutoff_real`) predate these models' training, so the strata are not a contamination test (`DECISIONS.md` D016).

<details>
<summary>T1-Real agreement at each digit level, by model and stratum</summary>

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

</details>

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

## License

Apache-2.0. See [LICENSE](https://github.com/caiotheodoro/contabench/blob/main/LICENSE).
