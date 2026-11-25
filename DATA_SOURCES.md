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
| S7 | RFB `calculadora-rtc-regime-regular` (Portaria Cotec nº 342) | `https://github.com/ReceitaFederal/calculadora-rtc-regime-regular` | MIT | 2026-11-25 | Pending git clone outside sandbox | Run `scripts/pin_rfb_repos.sh` to lock SHA |
| S8 | RFB `calculadora-rtc-simples-nacional` (Portaria Cotec nº 342) | `https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional` | MIT | 2026-11-25 | Pending git clone outside sandbox | Run `scripts/pin_rfb_repos.sh` to lock SHA |
| S9 | RFB `calculadora-rtc-gerador-danfse` (Portaria Cotec nº 342) | `https://github.com/ReceitaFederal/calculadora-rtc-gerador-danfse` | MIT | 2026-11-25 | Pending git clone outside sandbox | Run `scripts/pin_rfb_repos.sh` to lock SHA |
| S10 | RFB Soluções de Consulta COSIT & DIANA (Classificação de Mercadorias) | `http://normas.receita.fazenda.gov.br` | Public Domain (BR Official Rulings) | 2026-11-25 | Pending scrape script outside sandbox | Real-world T1-Real source (incl. 2025–2026 split) |
| S11 | NT 2025.002 / SVRS `CST-IBS/CBS` & `cClassTrib` Tables | `https://www.nfe.fazenda.gov.br` / SVRS | Public Domain | 2026-11-25 | Curated core subset in `data/tables/`; full SQLite from S7 | Full table synced on S7 clone |
| S12 | TIPI (Decreto 11.158/2022), RFB EFD 4.3.10/4.3.13, CEST (Conv. ICMS 142/2018) | `gov.br/receitafederal` & CONFAZ | Public Domain | 2026-11-25 | Curated multi-tax cliff table in `data/tables/` | Expanded from full official tables in Phase 1 |
| S13 | Public CFC Exame de Suficiência / EQT Items (Anchor A) | `cfc.org.br` / Consulplan / FBC | Public Exam Archive | 2026-11-25 | Public-style paired anchor fixtures in `data/anchor/` | Verify reuse terms before redistributing raw texts |
| S14 | Public `nfse-synth` Synthetic Layouts (`caiotheodoro/nfse-synth`) | Hugging Face / Apache-2.0 `nfse_canvas.synth` | CC BY 4.0 / Apache-2.0 | 2026-11-25 | Synthetic XML fixtures only (zero private LGPD data) | Clean-room verified |
