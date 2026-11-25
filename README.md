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
| `stale_law` *(2025 law floor)* | `0.5871` | `0.6467` | `367.46` | `[247.68, 498.72]` | `4.481` | `0.7500` | `0.0000` |
| `always_abstain` *($c_{\text{CPA}}=\text{R\$ 150}$)* | `0.0000` | `0.0271` | `606.49` | `[488.05, 731.96]` | `2.677` | `0.0000` | `0.0000` |
| `schema_only` | `0.0376` | `0.0271` | `1240.80` | `[1026.13, 1480.11]` | `5.371` | `0.0000` | `1.0000` |
| `flag_everything` | `0.0000` | `0.0271` | `1716.17` | `[1591.55, 1852.69]` | `4.170` | `0.0000` | `1.0000` |
| `zero_tax_floor` | `0.2259` | `0.0271` | `1993.24` | `[1673.74, 2356.30]` | `5.747` | `0.0000` | `0.0000` |

Note the cluster Design Effect (`DEFF = 2.677` to `5.747`): naive item-level i.i.d. bootstraps would understate standard errors by more than $2\times$.

---

## Dev Pilot (One Model, One Seed — Not a Result)

A pipeline shakedown on `dev`, run before the pre-registration is frozen: `opencode-go/deepseek-v4.1-flash`, first 10 items per family plus the first 10 T7 trajectories, seed 0, one prompt variant. Numbers are read from `results/llm_runs/*_summary.json`. One seed means no across-seed spread, so the gap between the two arms is not a claimed margin. The dev prompts were revised twice after reading this model's answers (`DECISIONS.md` D009, D012), so these rows describe the current contract, not a held-out measurement.

| Arm | Items | Unparseable | Accuracy (±R$ 0.05) | Accuracy (±R$ 0.01) | `fields` accuracy (50 items) | `audit_strict` EFL (bps) | 95% Cluster CI (bps) | Citation-DAG F1 | Abstain rate | Adaptive ECE | T7 accuracy | T7 SLP count |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `arm0_parametric` | `110` | `2` | `0.5455` | `0.4727` | `0.7420` | `291.03` | `[185.81, 423.58]` | `n/a` | `0.0000` | `0.3634` | `0.5200` | `0` |
| `arm1b_oracle_statute` | `110` | `0` | `0.8636` | `0.7545` | `0.8340` | `71.49` | `[29.14, 131.68]` | `0.7368` | `0.0000` | `0.0911` | `0.9200` | `0` |

What the pilot showed about the benchmark, not the model:

- **It found wrong gold four times.** Reading the model's answers against Planalto text turned up an ISS withholding list with two extra subitems, a 2027–2028 IBS waiver the law does not give, a missing 2026 PIS/COFINS offset, and a wrong situs for subitem 17.05 (D008, D009). All sat in rules no government calculator checks. No tax professional has reviewed the rest.
- **It found an underspecified contract.** With statute text T6 scored far below T7 on the same engine, because T6 inputs had no stated meaning and the generator emitted combinations no invoice has. D012 lists the five fixes. The glossary added there makes T6/T7 easier than before.
- **Closed-book, this model is not clearly better than the stale-law floor.** Its EFL interval overlaps the `stale_law` floor above (`367.46` bps on all 850 dev items; the pilot is a 110-item subset, so the comparison is rough).
- **Citation F1 is not scored closed-book** (rule ids are never shown there). In Arm 1b the ids are printed in the context, so the F1 measures selection among them.
- **The model never abstained**, so the selective-prediction and escalation metrics are untested.
- **SLP count is `0`:** no wrong post-2025 answer equalled the 2025 answer. The temporal failure this benchmark is built around was not observed in this model on this subset.
- **`fields` accuracy is low where the gold is least reviewed:** T2 tax-situation codes and T5 defect codes. The T2 context holds little beyond LC 87, and `cClassTrib`, NCM rules and three other sources are not in the corpus at all.
- **Cost:** the usage logs hold `400` calls at a list cost of US$ `3.10` across both arms, which includes the calls whose prompts were later superseded by D012.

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

Closed since the first pilot: Arm 1b is built from hashed Planalto text (`data/statutes/corpus.json`, D009); citation, tolerance and `fields` scoring are decided (D010); the answer cache is bound to the prompt hash.

Open, each blocks the freeze (D011):

1. Complete the blinded 200-item CRC Brazilian CPA / tax-attorney audit (`data/manifests/cpa_blinded_pack.jsonl`, Guard G-a `< 2%` error). It has no reviewer. Four gold errors were found without one.
2. `T1-Real` has no data: `scripts/scrape_cosit_ncm.py` is a parser with no collector, and the RFB rulings site did not answer a plain HTTP client. Anchor A (CFC exam items) is suspended for the same reason (D006).
3. Five cited sources have no text in the corpus (STF Tema 69, Senate Resolution 13/2012, NT 2025.002, Ato Conjunto 7/2026, the NCM interpretation rules); Arm 1b prints them as missing.
4. Find fidelity evidence for what RFB's code cannot check (Simples DAS, ISS, legacy taxes), such as official PGDAS-D worked examples with primary-source hashes.
5. Run the pilot on `val_cal` with more than one seed and model before any margin is quoted; then tag `prereg-v1` and only then run `contabench eval-llm` on `seed 999`.
