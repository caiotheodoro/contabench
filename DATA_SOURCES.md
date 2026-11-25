# contabench — Public Data Sources & Provenance Manifest

Clean-room attestation (Home Rule 7): **100% public and synthetic data only.** Zero customer traces, client invoices, tenant names, or day-job materials appear anywhere in this repository.

## Primary Legal & Government Software Sources

| ID | Source | URL / Identifier | License | Access / Pin Date | SHA-256 / Commit Pin | Verification Status |
|---|---|---|---|---|---|---|
| S1 | EC nº 132/2023 (Reforma Tributária) | `https://www.planalto.gov.br/ccivil_03/constituicao/emendas/emc/emc132.htm` | Public Domain (BR Law) | 2026-11-25 | Pending primary download outside sandbox | Secondary corroborated; pin hash in Phase 0 |
| S2 | LC nº 214/2025 (IBS, CBS, IS) | `https://www.planalto.gov.br/ccivil_03/leis/lcp/Lcp214.htm` | Public Domain (BR Law) | 2026-11-25 | Pending primary download outside sandbox | Secondary corroborated; pin hash in Phase 0 |
| S3 | LC nº 227/2026 (CGIBS, PAT, ITCMD) | `https://www.planalto.gov.br/ccivil_03/leis/lcp/Lcp227.htm` | Public Domain (BR Law) | 2026-11-25 | Pending primary download outside sandbox | Secondary corroborated; pin hash in Phase 0 |
| S4 | LC nº 123/2006 + Res. CGSN nº 140/2018 (Simples Nacional) | `https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp123.htm` | Public Domain (BR Law) | 2026-11-25 | Pending primary download outside sandbox | Statutory tables encoded & unit-tested |
| S5 | LC nº 116/2003 (ISS) | `https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp116.htm` | Public Domain (BR Law) | 2026-11-25 | Pending primary download outside sandbox | Art. 2º, 3º, 6º, 8º, 8º-A encoded & unit-tested |
| S6 | Lei nº 9.430/1996 art. 44 + Lei nº 14.689/2023 (Fiscal Penalties) | `https://www.planalto.gov.br/ccivil_03/leis/l9430.htm` | Public Domain (BR Law) | 2026-11-25 | Pending primary download outside sandbox | 75% multa de ofício / 20% mora profiles encoded |
| S7 | RFB `calculadora-rtc-regime-regular` (Portaria Cotec nº 342) | `https://github.com/ReceitaFederal/calculadora-rtc-regime-regular` | MIT | 2026-11-25 | `f1eebd7ce3157423b1a6aaca7dc1d6c3395452c4` | **Pinned; built with RFB's Flyway + Maven (Java 25); live differential fuzz receipt `data/manifests/rfb_diff_fuzz_receipt.json`; the pure-Python rebuild of the database equals the Flyway build in all 57 tables except migration timestamps in `VERSAO_BASE_DADO`** |
| S8 | RFB `calculadora-rtc-simples-nacional` (Portaria Cotec nº 342) | `https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional` | MIT | 2026-11-25 | `a926d5a76095ac0295a6612a9a54db7ffead2396` | **Pinned; not usable as a T3 oracle: takes effective Simples rates as input, does not compute the DAS (D004)** |
| S9 | RFB `calculadora-rtc-gerador-danfse` (Portaria Cotec nº 342) | `https://github.com/ReceitaFederal/calculadora-rtc-gerador-danfse` | MIT | 2026-11-25 | `8d79e6b2f7fad6375340afcb51c85ed370c64a14` | **Pinned** |
| S10 | RFB Soluções de Consulta COSIT & DIANA (Classificação de Mercadorias) | `http://normas.receita.fazenda.gov.br` | Public Domain (BR Official Rulings) | 2026-11-25 | Parser ready (`scripts/scrape_cosit_ncm.py`) | Real-world T1-Real source (incl. 2025–2026 split) |
| S11 | NT 2025.002 / SVRS `CST-IBS/CBS` & `cClassTrib` Tables | Official RFB SQLite (`V0073__nova_tabela_cclasstrib_30_10_2026.sql`) | MIT / Public Domain | 2026-11-25 | Exported in `data/tables/rfb_cclasstrib_verified.json` (202 codes) | **100% synced & unit-tested against RFB SQLite** |
| S12 | TIPI (Decreto 11.158/2022), RFB EFD 4.3.10/4.3.13, CEST (Conv. ICMS 142/2018) | `gov.br/receitafederal` & CONFAZ | Public Domain | 2026-11-25 | Curated multi-tax cliff table in `data/tables/` | Expanded from full official tables in Phase 1 |
| S13 | Public CFC Exame de Suficiência / EQT Items (Anchor A) | `cfc.org.br` / Consulplan / FBC | Public Exam Archive | 2026-11-25 | **Not ingested. No `data/anchor/` exists; the generator's pairs are synthetic Simples items (D006)** | Verify reuse terms before redistributing raw texts |
| S14 | Public `nfse-synth` Synthetic Layouts (`caiotheodoro/nfse-synth`) | Hugging Face / Apache-2.0 `nfse_canvas.synth` | CC BY 4.0 / Apache-2.0 | 2026-11-25 | Synthetic XML fixtures only (zero private LGPD data) | Clean-room verified |
