# T2 PIS/COFINS codes: what the official sources settle and what a professional is asked

Scope: the field `cst_pis_cofins` of T2 items dated before 2027 (`ISSUES.md` issue 7, `DECISIONS.md` D054). The evidence for every branch, with the line copied from each document, its URL and hash, and the number of `dev` and `val_cal` items on each branch, is in `data/manifests/cst_pis_cofins_audit.json`, written by `scripts/audit_cst_pis_cofins.py`. This file holds only the questions. No number is quoted here; read the counts in the manifest.

Documents read are those RFB serves at `sped.rfb.gov.br` and the compiled Lei 13.097/2015 at `planalto.gov.br`. Not read: IN RFB 1.009/2010 and the other acts on RFB's normas site (rendered by scripts), the NF-e portal (no answer during this audit), COSIT rulings. A reviewer who knows a ruling on any question below overrides this file.

Each question names a branch of the manifest. "Gold" is the code the engine gives today.

### Q1. Cold beverage sold by a reseller that is not a retailer (branch `cold_beverage_other_reseller_not_simples`, gold 02)

The items say only that the goods were bought for resale and that `issuer_is_retailer` is false. Nota Técnica 005/2015 item 6 names importers, manufacturers and wholesalers, and its example uses CST 02. Is 02 right for every non-retailer reseller under `lucro_presumido` and `lucro_real`, or does a case need 03 (minimum amount per litre, Lei 13.097/2015 art. 33)?

### Q2. Cold beverage sold by a Simples Nacional issuer (branch `cold_beverage_simples`, gold 04, unchanged)

RFB's Q&A item 102 lists "bebidas frias" among single-phase resales, code 04. Lei 13.097/2015 art. 25 § 2º excludes Simples issuers from its rates and art. 28 § 2º gives a Simples retailer the zero rate. Which code does a Simples issuer put on the NF-e: 04, 06 or 49, and does it depend on being a retailer?

### Q3. Cold beverages in T1, T6 and T7 (not a T2 code)

`NCM_CLIFF_TABLE` keeps `22021000` and `22030000` as `monofasico`, and T1, T6 and T7 take the PIS/COFINS on their resale as zero. Under Lei 13.097/2015 that holds for a retailer; a wholesaler pays the art. 25 rates. Those families do not say which the seller is. Should they state a retailer, or price the wholesaler?

### Q4. Single-phase resale (branch `single_phase_resale`, gold 04)

Tabela 4.3.10 lists headings 30.04, 33.03, 87.03 and code 2710.12.59. Is 04 right for a reseller of each 8-digit code in `NCM_CLIFF_TABLE` (`30049099`, `33030010`, `27101259`, `87032310`), whatever the issuer regime, including a wholesaler and a Simples issuer?

### Q5. Cigarettes (branch `cigarette_resale`, gold 05)

The Q&A item 116 and the Guia Prático quote Decreto 4.524/2002 art. 37, which speaks of retailers. Is 05 also the code for a wholesaler, and for a Simples issuer?

### Q6. Simples Nacional issuer, ordinary goods (branch `simples_ordinary_goods`, gold 49)

The Q&A file now served keeps code 49. D015 records that the NF-e portal answered 99. Is 49 the code to require, and should 99 be accepted as well?

### Q7. Simples Nacional issuer, zero-rate goods (branch `simples_zero_rate_goods`, gold 49)

The engine reads LC 123/2006 art. 24 § 1º as keeping a federal zero rate out of the DAS, so the sale is taxed in the single payment and coded 49. No official document read treats the case. Is it 49 or 06?

### Q8. Zero-rate goods (branch `zero_rate_goods`, gold 06)

Is 06 right for `10063021`, `07133319`, `04022110`, `02013000` and `31052000` on a resale dated 2025-06-15, for any buyer? Nota Técnica 012/2026 changes the record from 2026-04-01; no T2 item is dated 2026 and a test fails if one is.

### Q9. Basic-rate goods (branch `basic_rate_goods`, gold 01)

Tabela 4.3.13 code 308 gives a zero rate to products of heading 90.18 for hospital and clinic use. `90189099` is coded 01 here. Does the item need to say the product is outside that entry, or is 06 the code?
