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
| S10 | RFB Soluções de Consulta COSIT & DIANA (Classificação de Mercadorias) | `http://normas.receita.fazenda.gov.br` | Public Domain (BR Official Rulings) | 2026-11-25 | **No data.** Parser only (`scripts/scrape_cosit_ncm.py`); the site returns an empty shell to a plain HTTP client | Real-world T1-Real source (incl. 2025–2026 split) |
| S11 | NT 2025.002 / SVRS `CST-IBS/CBS` & `cClassTrib` Tables | Official RFB SQLite (`V0073__nova_tabela_cclasstrib_30_10_2026.sql`) | MIT / Public Domain | 2026-11-25 | Exported in `data/tables/rfb_cclasstrib_verified.json` (202 codes) | **100% synced & unit-tested against RFB SQLite** |
| S12 | TIPI (Decreto 11.158/2022), RFB EFD 4.3.10/4.3.13, CEST (Conv. ICMS 142/2018) | `gov.br/receitafederal` & CONFAZ | Public Domain | 2026-11-25 | Curated multi-tax cliff table in `data/tables/` | Expanded from full official tables in Phase 1 |
| S13 | Public CFC Exame de Suficiência / EQT Items (Anchor A) | `cfc.org.br` / Consulplan / FBC | Public Exam Archive | 2026-11-25 | **Not ingested. No `data/anchor/` exists; the generator's pairs are synthetic Simples items (D006)** | Verify reuse terms before redistributing raw texts |
| S14 | Public `nfse-synth` Synthetic Layouts (`caiotheodoro/nfse-synth`) | Hugging Face / Apache-2.0 `nfse_canvas.synth` | CC BY 4.0 / Apache-2.0 | 2026-11-25 | Synthetic XML fixtures only (zero private LGPD data) | Clean-room verified |

## Statute Text for the Oracle-Statute Arm

`scripts/build_statute_corpus.py` reads the compiled texts on `planalto.gov.br/ccivil_03/` (federal law, public domain under Lei 9.610/1998 art. 8, IV), drops struck-through wording, and writes the cited articles to `data/statutes/corpus.json`. The raw pages are not committed; the full SHA-256 of each is in the corpus file. A compiled page changes when the law is amended, so a later fetch can differ.

| Key | Act | Path under `ccivil_03/` | SHA-256 (first 16) | Fetched |
|---|---|---|---|---|
| `lc214` | LC 214/2025 | `leis/lcp/lcp214.htm` | `51e3e22407e80555` | 2026-11-25 |
| `lc116` | LC 116/2003 | `leis/lcp/lcp116.htm` | `d6b90b54ddb2ee4a` | 2026-11-25 |
| `lc123` | LC 123/2006 | `leis/lcp/lcp123.htm` | `85b3db179c377ab0` | 2026-11-25 |
| `lc87` | LC 87/1996 | `leis/lcp/lcp87.htm` | `92c7c89454a3686a` | 2026-11-25 |
| `ec132` | EC 132/2023 | `constituicao/emendas/emc/emc132.htm` | `25714a77f8bf5273` | 2026-11-25 |
| `l10637` | Lei 10.637/2002 | `leis/2002/l10637.htm` | `2769d27acda21a3b` | 2026-11-25 |
| `l10833` | Lei 10.833/2003 | `leis/2003/l10.833.htm` | `f89ed8a3ea6284b3` | 2026-11-25 |
| `l9718` | Lei 9.718/1998 | `leis/l9718.htm` | `2ddb69d581a5ac1e` | 2026-11-25 |
| `l9715` | Lei 9.715/1998 | `leis/l9715.htm` | `4be9664ffea31736` | 2026-11-25 |

No text in the corpus (stated in each prompt as not included): `STF_TEMA69_ICMS_EX_PIS_COFINS` (court thesis, not statute text), `SENADO_RES13_2012_4PCT` (Senate resolution, not on planalto.gov.br), `NT2025_002_CST_CCLASSTRIB` (technical note (PDF), not ingested), `ATO_CONJUNTO_7_2026_NFSE_FIELDS` (act not located in a primary source), `NCM_RGI_SH` (TIPI decree annex, not ingested). Also outside it: the TIPI and the monophasic PIS/COFINS laws behind T1's 2025 answers, Senate Resolution 22/1989 (interstate ICMS rates), Resolução CGSN 140/2018, and Lei 8.212/1991 art. 22 (the 20% CPP rate).

