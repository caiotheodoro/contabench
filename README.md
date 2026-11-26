# contabench

**Bi-temporal executable Brazilian tax benchmark:** law-as-code oracles (`as_of` 2025–2033) whose CBS/IBS/Imposto Seletivo arithmetic is differential-fuzzed against Receita Federal's MIT-licensed `calculadora-rtc-regime-regular`, scored under statutory asymmetric fiscal penalties (Lei 9.430/1996 art. 44) and value-aware selective prediction.

Strictly complementary to sibling repo `../malha` (which owns 2025 static-law `lucro_real` SPED ECD/EFD-Contribuições auditing under Lei 8.218/1991).

---

## Core Scientific Contributions

1. **Temporal Statutory Shift (`as_of` 2025–2033):** Evaluates identical underlying transactions across five statutory eras (`2025` pre-reform, `2026` test-year highlight vs art. 348 waiver, `2027` CBS full + PIS/COFINS extinction, `2029–2032` mixed *por dentro*/*por fora* step-downs, `2033` full dual VAT) paired with null-flip invariance controls for a 4-way temporal failure decomposition (`SLP`, `RFL`, `FFO`, `SEF`).
2. **Bi-Temporal Law-as-Code Oracle & Citation Proof-DAGs:** Pure `Decimal` statutory engine (`LC 123/2006`, `LC 116/2003`, `EC 132/2023`, `LC 214/2025`, `NT 2025.002`) emitting deterministic `ProofStep` DAGs, with provisional post-2026 Senate reference rates explicitly separated into versioned & counterfactual `RateSchedule` blocks (never hardcoded as law).
3. **The Fiscal Newsvendor Frontier:** Scores tax errors under statutory asymmetric penalty profiles (`audit_strict` $\gamma = 1.75$ from Lei 9.430/1996 art. 44 75% *multa de ofício*, plus `audit_strict_selic`, `self_correction`, `risk_adjusted`, and `symmetric_l1`), reporting scale-normalized $\text{EFL}_{\text{bps}}$, cluster-robust bootstrap CIs with Design Effect (`DEFF`), Murphy-decomposed Brier/BSS, and value-aware Chow CPA escalation against trivial floors.

---

## Verified Dev Floors (`split=dev`, `seed=42`, `n=850` items, `50` 5-date trajectories)

All numbers below come directly from [MEASUREMENT_CARD.json](MEASUREMENT_CARD.json) (built from `results/dev_baselines.json`, enforced by `tests/test_claims.py`). `test_frozen` (`seed 999`) has **not** been scored by any model.

| Arm | Exact Acc | Citation-DAG F1 | `audit_strict` EFL (bps) | 95% Cluster CI (bps) | DEFF | T7 SLP Rate | T7 FFO Rate |
|---|---:|---:|---:|---|---:|---:|---:|
| `oracle_engine` *(ceiling)* | `1.0000` | `1.0000` | `0.00` | `[0.00, 0.00]` | `1.000` | `0.0000` | `0.0000` |
| `stale_law` *(2025 law floor)* | `0.5871` | `0.6507` | `367.46` | `[247.68, 498.72]` | `4.481` | `0.7500` | `0.0000` |
| `always_abstain` *($c_{\text{CPA}}=\text{R\$ 150}$)* | `0.0000` | `0.0259` | `606.49` | `[488.05, 731.96]` | `2.677` | `0.0000` | `0.0000` |
| `schema_only` | `0.0376` | `0.0259` | `1240.80` | `[1026.13, 1480.11]` | `5.371` | `0.0000` | `1.0000` |
| `flag_everything` | `0.0000` | `0.0259` | `1716.17` | `[1591.55, 1852.69]` | `4.170` | `0.0000` | `1.0000` |
| `zero_tax_floor` | `0.2259` | `0.0259` | `1993.24` | `[1673.74, 2356.30]` | `5.747` | `0.0000` | `0.0000` |

Note the cluster Design Effect (`DEFF = 2.677` to `5.747`): naive item-level i.i.d. bootstraps would understate standard errors by more than $2\times$.

---

## Dev and Val-Cal Pilot (One Model — Not a Result)

A pipeline shakedown run before the pre-registration is frozen: `opencode-go/deepseek-v4.1-flash`, first 10 items per family plus the first 10 T7 trajectories (`110` items per run), one prompt variant, temperature 0. Numbers are read from `results/llm_runs/*_summary.json`. The `dev` prompts were revised after reading this model's answers (`DECISIONS.md` D009, D012, D013, D015). `val_cal` was first run after those revisions; three more fixes then came from reading it (D015), so neither split is untouched. `test_frozen` is.

| Arm | Split | Seed | Unparseable | Accuracy (±R$ 0.05) | Accuracy (±R$ 0.01) | `fields` accuracy (50 items) | `audit_strict` EFL (bps) | 95% Cluster CI (bps) | Citation-DAG F1 | Abstain rate | Adaptive ECE | T7 accuracy | T7 SLP count |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `arm0_parametric` | `dev` | `0` | `3` | `0.5727` | `0.5091` | `0.7620` | `299.36` | `[189.66, 435.18]` | `n/a` | `0.0000` | `0.3271` | `0.5200` | `0` |
| `arm1b_oracle_statute` | `dev` | `0` | `0` | `0.8818` | `0.7455` | `0.8740` | `46.69` | `[16.01, 94.94]` | `0.7581` | `0.0000` | `0.0902` | `0.9400` | `0` |
| `arm0_parametric` | `val_cal` | `0` | `0` | `0.5091` | `0.4818` | `0.7900` | `259.93` | `[178.43, 351.51]` | `n/a` | `0.0000` | `0.3859` | `0.4800` | `0` |
| `arm0_parametric` | `val_cal` | `1` | `0` | `0.5091` | `0.4909` | `0.7760` | `232.94` | `[150.59, 317.61]` | `n/a` | `0.0000` | `0.3876` | `0.4600` | `0` |
| `arm0_parametric` | `val_cal` | `2` | `0` | `0.5273` | `0.5000` | `0.8100` | `287.25` | `[186.63, 414.69]` | `n/a` | `0.0000` | `0.3729` | `0.5200` | `0` |
| `arm1b_oracle_statute` | `val_cal` | `0` | `0` | `0.8636` | `0.7818` | `0.8880` | `77.44` | `[35.34, 134.85]` | `0.7314` | `0.0000` | `0.1113` | `0.9600` | `0` |
| `arm1b_oracle_statute` | `val_cal` | `1` | `0` | `0.8727` | `0.7909` | `0.9200` | `49.81` | `[17.61, 86.59]` | `0.7361` | `0.0000` | `0.0859` | `0.9200` | `0` |
| `arm1b_oracle_statute` | `val_cal` | `2` | `0` | `0.9000` | `0.8182` | `0.9520` | `39.16` | `[14.10, 77.28]` | `0.7309` | `0.0000` | `0.0745` | `0.9600` | `0` |

Across the three `val_cal` runs, accuracy ranged `0.5091`–`0.5273` closed-book and `0.8636`–`0.9000` with statute text; EFL ranged `232.94`–`287.25` and `39.16`–`77.44` bps. At temperature 0 the seeds measure the provider's run-to-run variation on the same items, not sampling spread and not item variance, so no margin is claimed from them.

What the pilot showed about the benchmark, not the model:

- **It found wrong gold repeatedly.** Reading answers against primary sources turned up errors in ISS withholding, the 2027–2028 IBS charge, the 2026 PIS/COFINS offset, the situs of subitem 17.05, NFS-e obligation dates, and three NF-e coding rules (D008, D009, D013, D015). All sat in rules no government calculator checks, and no tax professional has reviewed the rest.
- **It found an underspecified contract.** Inputs without a stated meaning and answer formats without a stated vocabulary were scored as model errors until D012 and D015. The glossary added there makes T6/T7 easier than before.
- **EFL is unstable at this size.** It is dominated by a few large misses: with statute text, runs on the same `val_cal` items differ by a factor of `1.98`. Accuracy moves much less.
- **Closed-book, this model is not clearly better than the stale-law floor** (`367.46` bps on all 850 dev items; the pilot is a 110-item subset, so the comparison is rough).
- **Citation F1 is not scored closed-book** (rule ids are never shown there). With statute text the ids are printed in the context, so the F1 measures selection among them.
- **Abstention is untested:** the highest abstain rate in any run is `0.0000`.
- **SLP count is `0` over all runs:** no wrong post-2025 answer equalled the 2025 answer. The temporal failure this benchmark is built around was not observed in this model on these subsets.
- **Cost:** the usage logs hold `1730` calls at a list cost of US$ `11.43`, including calls whose prompts were later superseded.

---

## Quick Verification (Offline, No API Key)

```bash
make validate      # lint + pytest (incl. RFB receipt check) + cross-split decision-content leak-probe + offline invariants + privacy-gate
make baselines     # regenerate results/dev_baselines.json and MEASUREMENT_CARD.json
make cpa-pack      # export blinded 200-item stratified packet for CRC CPA audit
```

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

Closed since the first pilot: the oracle-statute arm is built from hashed primary text and every cited rule has an excerpt (`data/statutes/corpus.json`, D009, D013, D015); citation, tolerance and `fields` scoring are decided (D010); the answer cache is bound to the prompt hash; RFB's Simples Nacional Q&A gives T3 its first outside check (D014).

Open:

1. **Professional review.** The blinded 200-item CRC accountant / tax-attorney audit (`data/manifests/cpa_blinded_pack.jsonl`, Guard G-a `< 2%` error) has no reviewer. Gold errors kept turning up without one (D008–D015), which is the argument for not freezing before it. Anchor A (CFC exam items) stays suspended (D006).
2. **T1-Real is data, not a family.** `data/cosit/ceclam_rulings.jsonl` holds `4555` real classification rulings from RFB's Ceclam compendium (`223` numbered 2025, the latest year it covers). They carry no tax amount, so scoring them needs its own metric and hypothesis in the pre-registration, and nothing in the file postdates current models' training.
3. **T3 has no temporal shift.** The Simples revenue window and start-of-activity rule change in 2027 and the engine models only the rule through 2026 (D014).
4. **Unverified inputs remain:** IPI rates are now given in the prompt instead of checked against the TIPI in force; several T2 codes rest on a 2014 RFB Q&A (D015); T5 exposure weights are this benchmark's convention.
5. **More than one model**, and prompt variants, before any margin is quoted; then tag `prereg-v1`, and only then run `contabench eval-llm` on `seed 999`.
