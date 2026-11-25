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
