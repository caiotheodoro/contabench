# contabench — Decisions Log

Every design choice made before or after `PRE-REGISTRATION.md` freezes is logged here with date, rationale, and an explicit reversal clause. Frozen pre-registration text is never edited in place.

---

## 2026-11-25 — D001: Initial Repository Architecture & Non-Overlap with `malha`

- **Decision:** Create `contabench` as an independent clean-room repository focused on bi-temporal statutory regime shifts (`as_of` 2025–2033) across T1–T7 + Anchor A, delegating 2025 static-law `lucro_real` SPED ECD/EFD-Contribuições auditing to sibling repo `../malha`.
- **Rationale:** `malha` already holds 6,174 tracked files (`prereg-v1`) covering static 2025 SPED reconciliation under Lei 8.218/1991. Duplicating T6 reconciliation would dilute both papers.
- **Reversal clause:** If `malha` is later merged into a unified monorepo, `contabench` remains a versioned namespace (`contabench.*`) with frozen `seed 999` pools untouched.

## 2026-11-25 — D002: Pure-Python `Decimal` Engine + Local RFB Differential-Fuzz Harness

- **Decision:** Implement the bi-temporal statutory engine in pure Python (`Decimal`, exact to `0.01` BRL, zero heavy runtime dependencies) and pair it with `validators/rfb_diff_fuzz.py` supporting both live REST calls against Receita Federal's MIT Java/Spring calculators (`ReceitaFederal/calculadora-rtc-regime-regular`, `calculadora-rtc-simples-nacional`) and deterministic offline reference-vector replay when JVM/Docker is unavailable in sandboxed CI.
- **Rationale:** `make validate` must execute offline without GPU, network, or JVM inside standard CI, while Guard G-a still requires 10,000-vector differential verification against pinned RFB calculator commits before `prereg-v1` confirmatory LLM runs.
- **Reversal clause:** Once Docker/JDK 21+ runs the pinned RFB containers locally, commit the 10,000-vector signed differential-fuzz receipt (`data/manifests/rfb_diff_fuzz_receipt.json`) and make its hash check mandatory inside `make validate`.

## 2026-11-25 — D003: Official RFB Flyway SQLite Verification & `cClassTrib` Corrections

- **Decision:** Cloned all three MIT-licensed RFB repositories (`calculadora-rtc-regime-regular@f1eebd7`, `calculadora-rtc-simples-nacional@a926d5a`, `calculadora-rtc-gerador-danfse@8d79e6b`), executed all 73 official Flyway migrations (through `V0073__nova_tabela_cclasstrib_30_10_2026.sql`) in pure Python `sqlite3` (57 tables, 0 FK issues), exported all 202 official `cClassTrib` codes to `data/tables/rfb_cclasstrib_verified.json`, and corrected three initial hand-encoded codes in `NCM_CLIFF_TABLE` (`90189099`: `200027` $\to$ `200030` Anexo IV; `30049099`: `200028` $\to$ `200032` Anvisa medicamentos; `31052000`: `200032` $\to$ `200038` Anexo IX insumos agropecuários).
- **Rationale:** Differential verification against Receita Federal's official database immediately caught 3 non-trivial `cClassTrib` shifts from the October 30, 2026 table revision (`V0073`) and eliminated hand-encoding drift permanently via `tests/test_rfb_alignment.py`.
- **Reversal clause:** Whenever Receita Federal publishes a new `V0074+` migration, re-run `contabench sync-rfb`, log the version bump here, and preserve v1 frozen snapshots separately from v2 additions.

## 2026-11-25 — D004: Live RFB Differential Fuzz, Numeric Policy, and the Real Scope of Guard G-a

- **Decision:** (1) Replaced the live fuzzer, whose endpoint payload and response fields had been guessed and never run, with one written against the running pinned calculator (`POST /api/calculadora/observabilidade/regime-geral`). (2) Adopted RFB's numeric policy for CBS, IBS and Imposto Seletivo (their `docs/adr/ADR003`): half-even rounding, one rounding per published number, the published `vIS` feeds `vBC`, the effective rate is rounded to 4 places in percentage points before multiplying, IBS is computed per entity with `vIBS = vIBSUF + vIBSMun` (NT 2025.002-RTC rule UB54a-10), and nominal rates carry at most 4 places. 2026 IBS is the state share only (0.1% + 0%); 2027–2028 is 0.05% + 0.05%. Legacy taxes keep half-up. (3) Narrowed the wording of G-a in `PRE-REGISTRATION.md` (still a draft, untagged) and `CONTRACTS.md` to what RFB code can verify. (4) Executed D002's reversal clause: the receipt is committed and `tests/test_rfb_receipt.py` binds it to a SHA-256 of the engine sources and to the pinned RFB commit.
- **Rationale:** The first live comparison disagreed with our engine: 170.00 at 0.05% + 0.05% is 0.16 in RFB and was 0.17 in ours. RFB states that no legal provision fixes the rounding mode and that half-even is a project convention, but the per-entity sum is a document validation rule, and a benchmark whose gold differs from the government calculator by a centavo would mark a model that reproduces the calculator as wrong. Reading the Simples repository showed it takes `pIBSSN`/`pCBSSN` as inputs, so the plan's claim that T3 would be fuzzed against it was not achievable; the earlier `diff-fuzz-offline` "1,000 / 1,000" figure is a self-consistency check and was never agreement with RFB.
- **Effect on committed numbers:** `results/dev_baselines.json` and `MEASUREMENT_CARD.json` regenerated; every floor moved by less than 0.01 bps.
- **Known limits:** receipt numbers are in `data/manifests/rfb_diff_fuzz_receipt.json`. Not covered: legacy ICMS/ISS/PIS/COFINS/IPI, Simples DAS, ISS situs/withholding, credit appropriation, art. 348 waiver, `cClassTrib 620001` (RFB answers `NAO_IMPLEMENTADO`), deferral/suspension/monophasic/presumed-credit CSTs. In the table stratum the classification comes from RFB's own tables, so it tests arithmetic, not our classification. From 2027 the rates are inputs to both engines.
- **Reversal clause:** If RFB changes `ArredondamentoUtils` or a legal act fixes a rounding mode, change `q_fiscal`/`q_aliq_pp`, re-run `make diff-fuzz-live`, and log the version bump. If RFB ships a calculator that evaluates the LC 123 progressive formula, extend the live fuzz to T3 and restore the wider G-a wording.

## 2026-11-25 — D005: Open Before Freeze — Centavo Tolerance on Exact-Match Scoring

- **Decision:** None yet; recorded so the freeze cannot skip it. Exact-match accuracy currently requires equality to the centavo on CBS/IBS/IS.
- **Rationale:** RFB documents half-even as a convention with no legal basis, and NT 2025.002-RTC validates value = base × rate with a 0.01 tolerance. A model that rounds half-up is legally acceptable yet scored wrong on tie cases (about 1% of vectors in the negative control). The expected-loss metrics are unaffected in practice (a centavo of error).
- **Reversal clause:** Resolve in `PRE-REGISTRATION.md` before `prereg-v1`: either score CBS/IBS/IS with the NT's 0.01 tolerance per published value, or keep exact match and report the tie-case share separately.

## 2026-11-25 — D006: Anchor A Suspended, H6 Untestable

- **Decision:** Removed Anchor A from every split. The generator stays in the tree, labelled a synthetic placeholder. H6 is marked suspended in `PRE-REGISTRATION.md` (still an untagged draft).
- **Rationale:** The items described as canonical CFC Exame de Suficiência questions were generated Simples Nacional questions, not exam items, and 21 of them repeated exactly across splits. No CFC item has been ingested (`DATA_SOURCES.md` S13).
- **Effect on committed numbers:** dev goes from 890 to 850 items; floors regenerated.
- **Reversal clause:** Restore Anchor A and H6 when real exam items are ingested with source hashes and pass the cross-split leak probe.

## 2026-11-25 — D007: Prompt Contract and Redefinition of Guard G-b

- **Decision:** (1) Every engine input that changes the gold is printed in the prompt (`DADOS`), and each family states what `primary_tax_brl` means (`ALVO`); `tests/test_prompt_contract.py` enforces it. Subtask and difficulty labels no longer appear in prompts. (2) G-b now fails on cross-split overlap of decision content (family, `as_of`, rate table, facts minus identifiers) and on exact text overlap. MinHash similarity of rendered prompts is reported, not gated.
- **Rationale:** Before the change T6/T7 hid the ICMS rate, T3 hid payroll and segregated revenue, T5 hid the municipalities and its exposure heuristic, and T3 printed its own trap label, so a wrong answer could not be told from a missing input. The old MinHash pass came from giving each split different filler phrases; with one shared template it fails by construction and says nothing about leakage.
- **Known limits:** T5 exposure weights and the T3 híbrido cost are heuristics of this benchmark, disclosed in `ALVO`, not law. `data/manifests/leak_probe.json` carries the overlap counts and the reported similarity.
- **Reversal clause:** If items are ever paraphrased per split by a model, add a paraphrase-robust near-duplicate gate back on the decision content.

## 2026-11-25 — D008: Dev Pilot, a Wrong ISS Gold, and What D005 Got Wrong

- **Decision:** (1) Ran a dev pilot (one model, one seed, 110 items per arm, Arms 0 and 1b); artifacts in `results/llm_runs/`. (2) Set `mandatory_withholding` to false for LC 116 subitems 12.01 and 16.01, re-ran the live RFB fuzz because `rules/tables.py` is in the engine fingerprint (counts unchanged), regenerated floors, and re-collected the eight pilot answers whose prompt changed. (3) Corrects D005: the scorer has always accepted ±R$ 0.05 on `primary_tax_brl`; D005's statement that exact match is to the centavo was wrong.
- **Rationale:** A pilot answer flagged the withholding as undue. The Planalto text of LC 116 art. 6 § 2 II (wording of LC 183/2021) lists 3.05, 7.02, 7.04, 7.05, 7.09, 7.10, 7.12, 7.16, 7.17, 7.19, 11.02, 17.05 and 17.10; neither 12.01 nor 16.01 is there. The engine models the federal list only; municipal law can add responsible parties.
- **Known limits:** The catalog has 15 services and only this rule was checked against the statute after the pilot. The first run's usage log (tokens, cost, truncations) was overwritten by mistake while invalidating the eight answers; summaries carry `n_usage_rows` so the gap is visible. The answer cache is keyed by task id, not by prompt.
- **Reversal clause:** If the CPA audit or a primary source contradicts the federal list above, change the catalog, re-run `make diff-fuzz-live` and `make baselines`, and invalidate cached answers for the affected service items.

