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
| S10 | RFB Ceclam, Compêndio de Ementas (Soluções de Consulta e de Divergência de classificação de mercadorias) | `https://www.gov.br/receitafederal/pt-br/assuntos/aduana-e-comercio-exterior/classificacao-fiscal-de-mercadorias/compedio-ceclam.pdf` | Public Domain (BR Official Rulings) | 2026-11-25 | `77e4d27dc225f4d9` (PDF, updated to 29/08/2025) | **Collected:** `scripts/collect_ceclam_rulings.py` writes `data/cosit/ceclam_rulings.jsonl` (4555 rulings, 223 numbered 2025); counts in `data/manifests/ceclam_rulings.json`. Year only, no publication date, no RGI citations. Not yet a scored family |
| S11 | NT 2025.002 / SVRS `CST-IBS/CBS` & `cClassTrib` Tables | Official RFB SQLite (`V0073__nova_tabela_cclasstrib_30_10_2026.sql`) | MIT / Public Domain | 2026-11-25 | Exported in `data/tables/rfb_cclasstrib_verified.json` (202 codes) | **100% synced & unit-tested against RFB SQLite** |
| S12 | TIPI (Decreto 11.158/2022), RFB EFD 4.3.10/4.3.13, CEST (Conv. ICMS 142/2018) | `gov.br/receitafederal` & CONFAZ | Public Domain | 2026-11-25 | Curated multi-tax cliff table in `data/tables/` | Expanded from full official tables in Phase 1 |
| S13 | Public CFC Exame de Suficiência / EQT Items (Anchor A) | `cfc.org.br` / Consulplan / FBC | Public Exam Archive | 2026-11-25 | **Not ingested. No `data/anchor/` exists; the generator's pairs are synthetic Simples items (D006)** | Verify reuse terms before redistributing raw texts |
| S14 | Public `nfse-synth` Synthetic Layouts (`caiotheodoro/nfse-synth`) | Hugging Face / Apache-2.0 `nfse_canvas.synth` | CC BY 4.0 / Apache-2.0 | 2026-11-25 | Synthetic XML fixtures only (zero private LGPD data) | Clean-room verified |
| S15 | RFB "Perguntas e Respostas Simples Nacional" (worked examples) | `https://www8.receita.fazenda.gov.br/SimplesNacional/Arquivos/manual/PerguntaoSN.pdf` | Public Domain (BR Official Guidance) | 2026-11-25 | `08667b6c34527f12` (PDF, not committed) | Eight numeric examples (Q 5.3.1, Q 5.4.1, Q 5.4.2) encoded in `tests/test_simples_official_examples.py`; the engine reproduces all eight. Item 5.4.2 is also the excerpt for the provisional 2027 start-of-activity rule in `data/statutes/corpus.json` (D017). No example covers Fator R arithmetic, Anexo IV CPP, sublimite or segregation |
| S16 | CONFAZ, Convênio s/nº de 1970: CFOP table, Tabela A (origem), Tabela B (CST), Anexo III-A (CSOSN) | `https://www.confaz.fazenda.gov.br/legislacao/ajustes/sinief/cfop_cvsn_1-6.24` and `.../cvsn_70` | Public Domain (BR Official Acts) | 2026-11-25 | Read, not committed | T2 CFOP order, origin digit and CSOSN checked against it (D015) |
| S17 | RFB, Perguntas e Respostas EFD-Contribuições; Guia Prático EFD-Contribuições v1.35 | `http://sped.rfb.gov.br/` | Public Domain (BR Official Guidance) | 2026-11-25 | `2b0b094f6faa8042` and `60eace4591692388` (PDFs, not committed) | Source of the T2 PIS/COFINS codes for Simples issuers (49), monophasic resale (04) and cigarette resale (05). The Q&A is dated 2014. Re-read on 2026-12-02 (D054): the Q&A file served at `/arquivo/download/3024` has hash `2bc1dfe299777ac1` and PDF creation date 2022-12-16; the file behind the hash `2b0b094f6faa8042` recorded earlier was not kept and could not be compared. The corpus also reads Tabela 4.3.3 (`34e886b14ad80744`) and Nota Técnica 005/2015 (`55608867d7666ef6`). All documents of the audit, with URL and full hash, are in `data/manifests/cst_pis_cofins_audit.json` |
| S18 | RFB, TIPI compiled with later changes (`tipi.xlsx`) | `https://www.gov.br/receitafederal/pt-br/acesso-a-informacao/legislacao/documentos-e-arquivos/tipi.xlsx` | Public Domain (BR Official Act) | 2026-11-26 | `d155f1baafb4039d` (xlsx, not committed) | Base and "Ex" rows of every NCM in the benchmark, built by `scripts/verify_ipi_tipi.py` into `data/tipi/tipi_rates.json` and compared into `data/manifests/tipi_ipi_check.json` (D018, D046). The file's own update list ends at ADE RFB 1/2026 and does not list Decreto 12.549/2025; ADE RFB 3/2025 and ADE RFB 1/2026 were not read |
| S19 | Decreto 12.549/2025 (IPI on vehicles; Annex I rates, NC (87-13)) | `https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/decreto/D12549.htm` | Public Domain (BR Official Act) | 2026-12-02 | `ff5a35a0209fb95a` (html, not committed) | Publication date, art. 8 (effects), art. 7, the Annex I row of `8703.23.10` and the opening of NC (87-13), extracted by `scripts/verify_ipi_tipi.py` into `data/tipi/tipi_rates.json` (D046) |
| S20 | Decreto 12.665/2025 (TIPI "Ex" rows, chapters 39 and 48) | `https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/decreto/D12665.htm` | Public Domain (BR Official Act) | 2026-12-02 | `af7907813d652238` (html, not committed) | Read only to record that it names no benchmark code (D046) |
| S21 | Lei 12.546/2011 arts. 14, 15 and 17 (IPI on cigarettes) | `https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2011/lei/l12546.htm` | Public Domain (BR Official Act) | 2026-12-02 | `38935124438236a2` (html, not committed) | Excerpts in `data/tipi/tipi_rates.json` that state why T1 does not price `2402.20.00` (D046) |

## Statute Text for the Oracle-Statute Arm

`scripts/build_statute_corpus.py` reads the compiled texts on `planalto.gov.br/ccivil_03/` (federal law, public domain under Lei 9.610/1998 art. 8, IV), drops struck-through wording, and writes the cited articles to `data/statutes/corpus.json`. The raw pages are not committed; the full SHA-256 of each fetch is in the corpus file. A compiled page changes when the law is amended, so a later fetch can differ.

**The raw SHA-256 of a Planalto HTML page cannot be reproduced.** planalto.gov.br appends one `<script id="f5_cspm">` element after `</html>` with a token that is new on every request and of fixed length, so two fetches of an unchanged page have the same size and different hashes. `data/manifests/planalto_source_hashes.json` (`make planalto-hashes`, D061) keeps the raw-fetch record and adds two hashes that leave the token out, computed from the cached bytes whose raw hash `corpus.json` records:

- **token-stripped**: the same bytes without the F5 element and with nothing else changed. It pins markup, struck-through wording and encoding and depends on no parser.
- **text in force**: the UTF-8 text `scripts/statute_text.py::text_in_force` returns, which is the text every excerpt is cut from. It depends on that module and on Python's `html.parser`.

`make planalto-hash-check` compares the manifest with `corpus.json`, and with the raw cache when it is on disk; it needs no network. `make planalto-hashes-live` fetches every page again and writes `data/manifests/planalto_live_recheck.json`, which records for each fetch its raw hash and whether each of the three hashes equals the committed one. That file is a record of one day. The manifest's `earlier_fetch` rows compare the first fetch of each page (`corpus.json` at the commit named in `earlier_commit`) with the token-stripped hash; where they are equal that fetch was served without the element. The table below is printed by `scripts/planalto_source_hashes.py --table` and held to the manifest by `tests/test_planalto_source_hashes.py`. It replaces a table that still carried the hashes of the first fetch after the pages were fetched again, and that omitted `l13097`; `rsf13` moved here from the table of documents because it is a Planalto HTML page.

| Key | Act | Path under `planalto.gov.br/ccivil_03/` | Fetched | Raw SHA-256 (first 16, not reproducible) | Token-stripped SHA-256 (first 16) | Text-in-force SHA-256 (first 16) |
|---|---|---|---|---|---|---|
| `lc214` | LC 214/2025 | `leis/lcp/lcp214.htm` | 2026-12-01 | `e1d5bd9f099c646e` | `63ab295a401de723` | `9c31d272db76ef36` |
| `lc116` | LC 116/2003 | `leis/lcp/lcp116.htm` | 2026-12-01 | `7ec5777c2d8d8e12` | `02d0d679274e72ab` | `e0c647a32c0f87f8` |
| `lc123` | LC 123/2006 | `leis/lcp/lcp123.htm` | 2026-12-01 | `a25b932c3146a8d5` | `3c49467485e7ff07` | `28e7116a4fdb8579` |
| `lc87` | LC 87/1996 | `leis/lcp/lcp87.htm` | 2026-12-01 | `43b301d50caa2c3b` | `92c7c89454a3686a` | `e1e1a10b8b0fd28d` |
| `ec132` | EC 132/2023 | `constituicao/emendas/emc/emc132.htm` | 2026-12-01 | `95102c370e9b5694` | `25714a77f8bf5273` | `a9a89235975e0311` |
| `l10637` | Lei 10.637/2002 | `leis/2002/l10637.htm` | 2026-12-01 | `1665f3545896c295` | `4c9920152f91be79` | `68714afea6318752` |
| `l10833` | Lei 10.833/2003 | `leis/2003/l10.833.htm` | 2026-12-01 | `915283dd7f64a588` | `f89ed8a3ea6284b3` | `535c56b06ce429ac` |
| `l9718` | Lei 9.718/1998 | `leis/l9718.htm` | 2026-12-01 | `583977bd9426f57a` | `bf1dc537023ea4f9` | `1ee074411ebadb68` |
| `l9715` | Lei 9.715/1998 | `leis/l9715.htm` | 2026-12-01 | `5c41cbd9eb59d729` | `46ca0699bc13e67b` | `79f3d93c78103f84` |
| `l13097` | Lei 13.097/2015 | `_ato2015-2018/2015/lei/l13097.htm` | 2026-12-02 | `e1e47c4c21217967` | `faa7a1f53be32144` | `990e51cc68dfe663` |
| `rsf13` | Resolução do Senado Federal 13/2012 | `_Ato2011-2014/2012/Congresso/RSF-13-2012.htm` | 2026-12-01 | `3c66c484bdb870c8` | `795e733e2db548e0` | `b14a6c1e8be0fe46` |

Official documents that are not article-structured statutes (PDFs read with `pdftotext`):

| Key | Document | Host | SHA-256 (first 16) | Fetched |
|---|---|---|---|---|
| `ato4` | Ato Conjunto RFB/CGIBS 4/2026 | `cgibs.gov.br` | `4a76f0afbf306557` | 2026-11-25 |
| `ato7` | Ato Conjunto RFB/CGIBS 7/2026 | `cgibs.gov.br` | `6a8c6a2605435333` | 2026-11-25 |
| `tipi` | Decreto 11.158/2022 (TIPI), Anexo I | `planalto.gov.br` | `b2ca40a400a19c74` | 2026-11-25 |
| `cgsn140` | Resolução CGSN 140/2018, texto compilado em vigor na data da consulta (RFB, idAto 92278) | `normasinternet2.receita.fazenda.gov.br` | `819f423fc5169cb8` | 2026-12-02 |
| `cgsn190` | Resolução CGSN 190/2026, com as alterações da Resolução CGSN 196/2026 (RFB, idAto 152832) | `normasinternet2.receita.fazenda.gov.br` | `5b690da2ba50f744` | 2026-12-02 |
| `cgsn196` | Resolução CGSN 196/2026, texto original (RFB, idAto 154694) | `normasinternet2.receita.fazenda.gov.br` | `89fa0e17cac34e89` | 2026-12-02 |
| `cgsn196_anexo_i` | Resolução CGSN 196/2026, art. 3º: Anexo I da Resolução CGSN 140/2018 a partir de 1º/1/2027 (RFB, idAto 154694) | `normasinternet2.receita.fazenda.gov.br` | `1d5a2e01b55d1572` | 2026-12-02 |
| `cgsn196_anexo_ii` | Resolução CGSN 196/2026, art. 3º: Anexo II da Resolução CGSN 140/2018 a partir de 1º/1/2027 (RFB, idAto 154694) | `normasinternet2.receita.fazenda.gov.br` | `bbc0358064d0ab67` | 2026-12-02 |
| `cgsn196_anexo_iii` | Resolução CGSN 196/2026, art. 3º: Anexo III da Resolução CGSN 140/2018 a partir de 1º/1/2027 (RFB, idAto 154694) | `normasinternet2.receita.fazenda.gov.br` | `6f69ff8f9ad48b1c` | 2026-12-02 |
| `cgsn196_anexo_iv` | Resolução CGSN 196/2026, art. 3º: Anexo IV da Resolução CGSN 140/2018 a partir de 1º/1/2027 (RFB, idAto 154694) | `normasinternet2.receita.fazenda.gov.br` | `f43abf935606d16a` | 2026-12-02 |
| `cgsn196_anexo_v` | Resolução CGSN 196/2026, art. 3º: Anexo V da Resolução CGSN 140/2018 a partir de 1º/1/2027 (RFB, idAto 154694) | `normasinternet2.receita.fazenda.gov.br` | `c5bad9145121eed3` | 2026-12-02 |

The `cgsn*` rows come from RFB's normas API (`api/consulta-externa/ato/<idAto>`), which serves an act as JSON segments and its annexes as PDF. Segments flagged as superseded or struck are left out. `data/tables/simples_annexes_2027.json` is built from the annex excerpts by `scripts/build_simples_annexes.py` (D055). RFB's Simples Nacional Q&A (S15) is still the source of the worked examples in `tests/test_simples_official_examples.py`; it and the course slide are no longer in the corpus.

The `cClassTrib` table printed for `NT2025_002_CST_CCLASSTRIB` is rendered from `data/tables/rfb_cclasstrib_verified.json` (S11), not from the technical note.

Every rule a proof can cite now has text. For `STF_TEMA69_ICMS_EX_PIS_COFINS` the text is the ICMS exclusion that Lei 14.592/2023 wrote into Lei 10.637 art. 1 § 3 and Lei 10.833 art. 1 § 3, not the court thesis, and it covers the non-cumulative regime only.

