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
| `stale_law` *(2025 law floor)* | `0.5835` | `0.5622` | `367.01` | `[246.91, 497.03]` | `4.414` | `0.7500` | `0.0000` |
| `always_abstain` *($c_{\text{CPA}}=\text{R\$ 150}$)* | `0.0000` | `0.0271` | `606.49` | `[488.05, 731.96]` | `2.677` | `0.0000` | `0.0000` |
| `schema_only` | `0.0376` | `0.0271` | `1212.59` | `[1009.71, 1431.53]` | `5.211` | `0.0000` | `1.0000` |
| `flag_everything` | `0.0000` | `0.0271` | `1676.28` | `[1547.31, 1809.98]` | `4.301` | `0.0000` | `1.0000` |
| `zero_tax_floor` | `0.2200` | `0.0271` | `1982.01` | `[1688.39, 2324.53]` | `5.574` | `0.0000` | `0.0000` |

Note the cluster Design Effect (`DEFF = 2.677` to `5.574`): naive item-level i.i.d. bootstraps would understate standard errors by more than $2\times$.

---

## Dev Pilot (One Model, One Seed — Not a Result)

A pipeline shakedown on `dev`, run before the pre-registration is frozen: `opencode-go/deepseek-v4.1-flash`, first 10 items per family plus the first 10 T7 trajectories, seed 0, one prompt variant. Numbers are read from `results/llm_runs/*_summary.json`. One seed means no across-seed spread, so no margin between the two arms is claimed; the intervals overlap.

| Arm | Items | Unparseable | Accuracy (±R$ 0.05) | `audit_strict` EFL (bps) | 95% Cluster CI (bps) | Citation-DAG F1 | Abstain rate | Adaptive ECE | T7 accuracy | T7 SLP count |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `arm0_parametric` | `110` | `3` | `0.5091` | `562.83` | `[374.49, 758.68]` | `0.0000` | `0.0000` | `0.3828` | `0.4800` | `0` |
| `arm1b_oracle_statute` | `110` | `1` | `0.5727` | `303.97` | `[180.62, 441.94]` | `0.9430` | `0.0000` | `0.3533` | `0.4600` | `0` |

What the pilot showed about the benchmark, not the model:

- **It found a wrong gold.** The model flagged an ISS withholding the engine required for LC 116 subitem 12.01; the engine was wrong (12.01 and 16.01 are not in art. 6 § 2 II). Fixed, and the eight affected answers re-collected (`DECISIONS.md` D008). Other T4/T5 gold has had no review by a tax professional.
- **Arm 1b is not yet an oracle-statute arm.** Its context is one-line English rule summaries, and it omits rules the answer needs: a 2025 service item gets only the ISS rule and the model then drops PIS/COFINS it had included without context. T7 accuracy did not improve with context.
- **Citation F1 measures copying.** It is `0` closed-book because rule ids are internal names a model cannot know, and high in Arm 1b because the ids are printed in the context.
- **The model never abstained** and reported confidence near 0.9 at about half accuracy, so the selective-prediction metrics are untested.
- **SLP count is `0`:** no wrong post-2025 answer equalled the 2025 answer. In the wrong rows read by hand the errors were arithmetic and scope errors (gross-up of legacy taxes, full IBS rate applied in a test year), not stale law.
- **Token and cost fields in the summaries cover only the eight re-collected calls** (`n_usage_rows`); the usage log of the first run was overwritten by mistake.
- `fields` targets that use engine-internal vocabulary (T5 `defect_codes`, T4 `EXEMPT_EXPORT`) are not stated in the prompt and are not scored.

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

1. Find fidelity evidence for what RFB's code cannot check (Simples DAS, ISS, legacy taxes): official PGDAS-D worked examples with primary-source hashes, and the CPA audit below. The pilot already found one wrong ISS rule.
2. Build Arm 1b from statute text (pinned Planalto hashes in `DATA_SOURCES.md`) with every rule the answer depends on; today it is rule summaries.
3. Decide what citation scoring means closed-book, and state or drop the `fields` targets that use internal vocabulary.
4. `T1-Real` has no data: `scripts/scrape_cosit_ncm.py` is a parser with no collector. Anchor A (CFC exam items) is suspended for the same reason (D006).
5. Bind the answer cache to a hash of the prompt; today it is keyed by task id, so a gold or prompt fix needs manual invalidation.
6. Resolve D005 (the scorer accepts ±R$ 0.05; the pre-registration must say so or change it).
7. Complete the blinded 200-item CRC Brazilian CPA / tax-attorney audit (`data/manifests/cpa_blinded_pack.jsonl`, Guard G-a `< 2%` error), then tag `prereg-v1` before running `contabench eval-llm` on `seed 999`.
