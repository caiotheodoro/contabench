"""Bi-temporal Catala-lineage statutory rule registry."""

from __future__ import annotations

from datetime import date

from contabench.schema import RuleMetadata


class RuleRegistry:
    """Stores versioned statutory rules indexed by rule_id with bi-temporal validity checks."""

    def __init__(self) -> None:
        self._rules: dict[str, RuleMetadata] = {}

    def register(self, rule: RuleMetadata) -> None:
        if rule.rule_id in self._rules:
            raise ValueError(f"Duplicate rule_id: {rule.rule_id}")
        self._rules[rule.rule_id] = rule

    def get(self, rule_id: str) -> RuleMetadata:
        return self._rules[rule_id]

    def is_active(self, rule_id: str, as_of: date, known_at: date | None = None) -> bool:
        rule = self._rules[rule_id]
        if as_of < rule.valid_from:
            return False
        if rule.valid_to is not None and as_of > rule.valid_to:
            return False
        if known_at is not None and known_at < rule.enacted_at:
            return False
        return True

    def active_rules(self, as_of: date, known_at: date | None = None) -> list[RuleMetadata]:
        return [
            r for r in self._rules.values() if self.is_active(r.rule_id, as_of, known_at=known_at)
        ]

    def all_rules(self) -> list[RuleMetadata]:
        return list(self._rules.values())


def build_default_registry() -> RuleRegistry:
    """Register all verified statutory rules used across T1–T7."""
    reg = RuleRegistry()
    rules = [
        # --- Legacy Simples Nacional (LC 123/2006 + Res. CGSN 140/2018) ---
        RuleMetadata(
            rule_id="LC123_ART18_PROG_FORMULA",
            citation="LC 123/2006 art. 18 § 1º-A",
            statute="LC 123/2006",
            valid_from=date(2018, 1, 1),
            enacted_at=date(2016, 10, 27),
            summary="Progressive Simples Nacional effective rate: (RBT12 * AliqNom - PD) / RBT12.",
        ),
        RuleMetadata(
            rule_id="LC123_ART18_PROP_RBT12",
            citation="LC 123/2006 art. 18 § 2º; Res. CGSN 140/2018 art. 21",
            statute="LC 123/2006",
            valid_from=date(2018, 1, 1),
            enacted_at=date(2018, 5, 22),
            summary="First-year proportionalized RBT12 equals average prior months * 12 (or month 1 * 12).",
        ),
        RuleMetadata(
            rule_id="LC123_ART18_WINDOW_2027",
            citation="LC 123/2006 art. 18 §§ 1º, 1º-A e 5º-K (redação da LC 214/2025 art. 517)",
            statute="LC 123/2006",
            valid_from=date(2027, 1, 1),
            enacted_at=date(2025, 1, 16),
            summary="From 2027, RBT12 and FS12 cover the 12 months preceding the month before the assessment month.",
        ),
        RuleMetadata(
            rule_id="RFB_PR_SN_START_OF_ACTIVITY_2027",
            citation="Res. CGSN 140/2018 art. 22 §§ 2º e 4º (redação da Res. CGSN 190/2026)",
            statute="LC 123/2006",
            valid_from=date(2027, 1, 1),
            enacted_at=date(2026, 8, 10),
            summary="Start of activity from 2027: first bracket in months 1 and 2; months 3 to 13 use (revenue before the previous month / (months - 2)) * 12.",
        ),
        RuleMetadata(
            rule_id="RFB_CURSO_SN_FATOR_R_START_2027",
            citation="Res. CGSN 140/2018 art. 26 § 6º (redação da Res. CGSN 190/2026)",
            statute="LC 123/2006",
            valid_from=date(2027, 1, 1),
            enacted_at=date(2026, 8, 10),
            summary="Start of activity from 2027: Fator R is taken as 0.28 in months 1 and 2.",
        ),
        RuleMetadata(
            rule_id="CGSN140_ART26_FATOR_R_START",
            citation="Res. CGSN 140/2018 art. 26 §§ 4º, 6º e 7º",
            statute="LC 123/2006",
            valid_from=date(2018, 5, 24),
            enacted_at=date(2018, 5, 24),
            summary="Fator R during a start of activity: payroll annualised as the revenue is; fixed values 0.28 and 0.01 when a term is zero.",
        ),
        RuleMetadata(
            rule_id="CGSN196_ANEXOS_2027",
            citation="Res. CGSN 140/2018 Anexos I a V (redação da Res. CGSN 196/2026 art. 3º; LC 214/2025 art. 519)",
            statute="LC 123/2006",
            valid_from=date(2027, 1, 1),
            enacted_at=date(2026, 11, 24),
            summary="Simples annexes from 2027: CBS and IBS shares, dated share tables to 2033, ISS ceiling falling from 2029.",
        ),
        RuleMetadata(
            rule_id="CGSN140_ART25_SEGREGACAO_2027",
            citation="Res. CGSN 140/2018 art. 25 (redação da Res. CGSN 190/2026)",
            statute="LC 123/2006",
            valid_from=date(2027, 1, 1),
            enacted_at=date(2026, 8, 10),
            summary="Revenue segregation from 2027: exports drop IBS, CBS, IPI, ICMS and ISS; substituted ICMS drops ICMS.",
        ),
        RuleMetadata(
            rule_id="CGSN140_ART22A_REGIME_REGULAR_2027",
            citation="Res. CGSN 140/2018 art. 22-A (redação da Res. CGSN 190/2026)",
            statute="LC 123/2006",
            valid_from=date(2027, 1, 1),
            enacted_at=date(2026, 8, 10),
            summary="Under the regular-regime option the DAS loses its CBS and IBS shares.",
        ),
        RuleMetadata(
            rule_id="LC123_ART18_FATOR_R",
            citation="LC 123/2006 art. 18 § 5º-J",
            statute="LC 123/2006",
            valid_from=date(2018, 1, 1),
            enacted_at=date(2016, 10, 27),
            summary="Fator R = FS12 / RBT12 >= 0.28 shifts eligible Anexo V activities into Anexo III.",
        ),
        RuleMetadata(
            rule_id="LC123_ART13A_SUBLIMITE_3600K",
            citation="LC 123/2006 art. 13-A & art. 19; Res. CGSN 140/2018 art. 24",
            statute="LC 123/2006",
            valid_from=date(2018, 1, 1),
            enacted_at=date(2016, 10, 27),
            summary="When RBT12 > R$ 3,600,000 (up to R$ 4,800,000), ICMS and ISS are collected outside DAS.",
        ),
        RuleMetadata(
            rule_id="LC123_ART18_SEGREGACAO",
            citation="LC 123/2006 art. 18 § 4º-A",
            statute="LC 123/2006",
            valid_from=date(2018, 1, 1),
            enacted_at=date(2016, 10, 27),
            summary="Revenue segregation zeroes DAS tax slices for ICMS-ST, PIS/COFINS monofásico, ISS retido, and exports.",
        ),
        RuleMetadata(
            rule_id="LC123_ART18_ANEXO_IV_CPP",
            citation="LC 123/2006 art. 18 § 5º-C",
            statute="LC 123/2006",
            valid_from=date(2018, 1, 1),
            enacted_at=date(2016, 10, 27),
            summary="Anexo IV excludes CPP from DAS; employer pays 20% CPP outside DAS via DCTFWeb/eSocial.",
        ),
        RuleMetadata(
            rule_id="LC123_ART18_ISS_CAP_5PCT",
            citation="LC 123/2006 Anexos III–V, nota (*)",
            statute="LC 123/2006",
            valid_from=date(2018, 1, 1),
            enacted_at=date(2018, 5, 22),
            summary="Effective ISS inside DAS is capped at 5.00%; excess is redistributed proportionally across remaining taxes.",
        ),
        RuleMetadata(
            rule_id="LC214_ART41_SIMPLES_HIBRIDO",
            citation="LC 214/2025 art. 41 § 3º & art. 47 § 9º",
            statute="LC 214/2025",
            valid_from=date(2027, 1, 1),
            enacted_at=date(2025, 1, 16),
            summary="Simples Nacional firms may opt into Simples Híbrido (regular IBS/CBS outside DAS) to transfer full B2B VAT credits.",
        ),
        # --- ISS (LC 116/2003) ---
        RuleMetadata(
            rule_id="LC116_ART3_SITUS_GENERAL",
            citation="LC 116/2003 art. 3º caput",
            statute="LC 116/2003",
            valid_from=date(2003, 8, 1),
            valid_to=date(2032, 12, 31),
            enacted_at=date(2003, 7, 31),
            summary="General rule: ISS is due at the municipality of the service provider's establishment.",
        ),
        RuleMetadata(
            rule_id="LC116_ART3_SITUS_EXCEPTIONS",
            citation="LC 116/2003 art. 3º incisos I–XXV",
            statute="LC 116/2003",
            valid_from=date(2003, 8, 1),
            valid_to=date(2032, 12, 31),
            enacted_at=date(2003, 7, 31),
            summary="Statutory exceptions shift ISS situs to execution or borrower municipality (e.g., 7.02, 7.05, 7.10, 11.02, 12.xx, 17.05).",
        ),
        RuleMetadata(
            rule_id="LC116_ART6_RETENCAO",
            citation="LC 116/2003 art. 6º § 2º",
            statute="LC 116/2003",
            valid_from=date(2003, 8, 1),
            valid_to=date(2032, 12, 31),
            enacted_at=date(2003, 7, 31),
            summary="Mandatory ISS withholding by the service borrower (tomador) for listed services and imports.",
        ),
        RuleMetadata(
            rule_id="LC123_ART21_SIMPLES_ISS_5PCT_PENALTY",
            citation="LC 123/2006 art. 21 § 4º, V",
            statute="LC 123/2006",
            valid_from=date(2009, 1, 1),
            valid_to=date(2032, 12, 31),
            enacted_at=date(2008, 12, 19),
            summary="If a Simples provider omits its effective DAS ISS rate on the NFS-e, withholding applies at the 5% ceiling.",
        ),
        RuleMetadata(
            rule_id="LC116_ART8A_FLOOR_CEILING",
            citation="LC 116/2003 art. 8º & art. 8º-A (LC 157/2016)",
            statute="LC 116/2003",
            valid_from=date(2016, 12, 30),
            valid_to=date(2032, 12, 31),
            enacted_at=date(2016, 12, 29),
            summary="Statutory ISS rate bounds: minimum 2.00% floor and maximum 5.00% ceiling (exceptions: 7.02, 7.05, 16.01).",
        ),
        RuleMetadata(
            rule_id="LC116_ART2_EXPORT_RESULTADO",
            citation="LC 116/2003 art. 2º, I & parágrafo único",
            statute="LC 116/2003",
            valid_from=date(2003, 8, 1),
            valid_to=date(2032, 12, 31),
            enacted_at=date(2003, 7, 31),
            summary="Service exports are exempt from ISS only when the result is verified outside Brazil.",
        ),
        # --- Legacy Consumption & Coding ---
        RuleMetadata(
            rule_id="STF_TEMA69_ICMS_EX_PIS_COFINS",
            citation="STF RE 574.706 (Tema 69); Lei 10.637/2002 art. 1º § 3º XIV; Lei 10.833/2003 art. 1º § 3º XIII",
            statute="Jurisprudência STF / RFB",
            valid_from=date(2017, 3, 15),
            valid_to=date(2026, 12, 31),
            enacted_at=date(2021, 5, 13),
            summary="Highlighted ICMS is excluded from the PIS/COFINS calculation base.",
        ),
        RuleMetadata(
            rule_id="SENADO_RES13_2012_4PCT",
            citation="Resolução do Senado Federal nº 13/2012",
            statute="Res. Senado 13/2012",
            valid_from=date(2013, 1, 1),
            valid_to=date(2032, 12, 31),
            enacted_at=date(2012, 4, 25),
            summary="Interstate ICMS rate is 4% on imported goods with >40% foreign content (ICMS origin 1, 2, 3, or 8).",
        ),
        RuleMetadata(
            rule_id="EC87_2015_DIFAL",
            citation="EC 87/2015; LC 190/2022",
            statute="EC 87/2015",
            valid_from=date(2016, 1, 1),
            valid_to=date(2032, 12, 31),
            enacted_at=date(2015, 4, 16),
            summary="Interstate sales to non-ICMS taxpayers (consumidor final) require DIFAL and CFOP 6108.",
        ),
        # --- Tax Reform (EC 132/2023 + LC 214/2025 + LC 227/2026 + NT 2025.002) ---
        RuleMetadata(
            rule_id="LC214_ART12_POR_FORA",
            citation="LC 214/2025 art. 12 § 2º",
            statute="LC 214/2025",
            valid_from=date(2026, 1, 1),
            enacted_at=date(2025, 1, 16),
            summary="IBS and CBS are calculated por fora (excluded from their own base and from legacy ICMS/ISS/PIS/COFINS bases).",
        ),
        RuleMetadata(
            rule_id="LC214_ART348_2026_TEST_WAIVER",
            citation="EC 132/2023 ADCT art. 125; LC 214/2025 arts. 343, 346 & 348",
            statute="LC 214/2025",
            valid_from=date(2026, 1, 1),
            valid_to=date(2026, 12, 31),
            enacted_at=date(2025, 1, 16),
            summary="In 2026 test year, CBS 0.9% + IBS 0.1% are highlighted on invoices, payment is waived when accessory obligations are fulfilled; otherwise the amount paid is offset against PIS/COFINS.",
        ),
        RuleMetadata(
            rule_id="LC214_2027_CBS_FULL_PIS_EXTINCT",
            citation="EC 132/2023 ADCT arts. 126–127; LC 214/2025 arts. 344 & 347",
            statute="LC 214/2025",
            valid_from=date(2027, 1, 1),
            enacted_at=date(2025, 1, 16),
            summary="From 2027-01-01, PIS/COFINS are extinguished, CBS enters full force (-0.1pp in 2027–2028), IS starts, IPI zeroed except ZFM, IBS is charged at 0.05% state + 0.05% municipal.",
        ),
        RuleMetadata(
            rule_id="EC132_ADCT128_STEPDOWN_2029_2032",
            citation="EC 132/2023 ADCT art. 128",
            statute="EC 132/2023",
            valid_from=date(2029, 1, 1),
            valid_to=date(2032, 12, 31),
            enacted_at=date(2023, 12, 20),
            summary="ICMS and ISS rates step down 10% per year (90% in 2029, 80% in 2030, 70% in 2031, 60% in 2032) as IBS ramps 10%→40%.",
        ),
        RuleMetadata(
            rule_id="EC132_2033_FULL_DUAL_VAT",
            citation="EC 132/2023 ADCT art. 129; LC 214/2025",
            statute="EC 132/2023",
            valid_from=date(2033, 1, 1),
            enacted_at=date(2023, 12, 20),
            summary="From 2033-01-01, ICMS and ISS are extinguished; full dual VAT (CBS + IBS) and IS apply.",
        ),
        RuleMetadata(
            rule_id="LC214_ART47_SPLIT_PAYMENT_CREDIT",
            citation="LC 214/2025 art. 47 & arts. 31–35",
            statute="LC 214/2025",
            valid_from=date(2027, 1, 1),
            enacted_at=date(2025, 1, 16),
            summary="IBS/CBS input credit appropriation is conditioned on effective extinguishment of prior-stage tax debit (e.g., via split payment or confirmed payment).",
        ),
        RuleMetadata(
            rule_id="LC214_ART57_PERSONAL_CONSUMPTION",
            citation="LC 214/2025 art. 57",
            statute="LC 214/2025",
            valid_from=date(2027, 1, 1),
            enacted_at=date(2025, 1, 16),
            summary="Full non-cumulativeness excludes goods and services classified as personal use and consumption.",
        ),
        RuleMetadata(
            rule_id="EXPORT_IMMUNITY_ALL_REGIMES",
            citation="LC 87/1996 art. 3º II; LC 116/2003 art. 2º I; Lei 10.637/2002 art. 5º; Lei 10.833/2003 art. 6º; LC 214/2025 arts. 8º & 79",
            statute="LC 87/1996; LC 116/2003; LC 214/2025",
            valid_from=date(2004, 2, 1),
            enacted_at=date(1996, 9, 13),
            summary="Exports of goods and services bear no ICMS, ISS, PIS/COFINS, IBS or CBS, before and after the reform.",
        ),
        RuleMetadata(
            rule_id="LC214_REDUCED_RATES_ANNEXES",
            citation="LC 214/2025 arts. 125–148 & Anexos I–XV",
            statute="LC 214/2025",
            valid_from=date(2026, 1, 1),
            enacted_at=date(2025, 1, 16),
            summary="Statutory IBS/CBS rate reductions: 100% (Cesta Básica Nacional Anexo I), 60% (health, education, agro inputs, selected foods), 30% (regulated liberal professions).",
        ),
        RuleMetadata(
            rule_id="NT2025_002_CST_CCLASSTRIB",
            citation="NT 2025.002 (Grupo UB) / SVRS Tabela cClassTrib",
            statute="NT 2025.002",
            valid_from=date(2026, 1, 1),
            enacted_at=date(2025, 6, 1),
            summary="3-digit CST-IBS/CBS and 6-digit cClassTrib mapping each XML item 1-to-1 to LC 214/2025 legal provisions.",
        ),
        RuleMetadata(
            rule_id="ATO_CONJUNTO_7_2026_NFSE_FIELDS",
            citation="Ato Conjunto RFB/CGIBS nº 4/2026 art. 1º III & § 1º, com a redação do Ato Conjunto nº 7/2026",
            statute="Ato Conjunto RFB/CGIBS 4/2026",
            valid_from=date(2026, 10, 1),
            enacted_at=date(2026, 7, 30),
            summary="NFS-e with IBS/CBS fields is mandatory from 2026-10-01 for LC 116 list services, 2027-03-01 for digital platforms and subitems 1.03, 1.05, 1.09 and 16.01; Simples Nacional providers from 2027-01-01 (2027-03-01 for the late group).",
        ),
        RuleMetadata(
            rule_id="LC87_ART13_ICMS_POR_DENTRO",
            citation="LC 87/1996 art. 13 § 1º, I",
            statute="LC 87/1996",
            valid_from=date(1996, 11, 1),
            valid_to=date(2032, 12, 31),
            enacted_at=date(1996, 9, 13),
            summary="ICMS is part of its own calculation base (por dentro).",
        ),
        RuleMetadata(
            rule_id="LC87_ART13_IS_IN_ICMS_BASE_2027",
            citation="LC 87/1996 art. 13 § 1º, III (incluído pela LC 227/2026); LC 214/2025 art. 417 § 4º",
            statute="LC 87/1996",
            valid_from=date(2027, 1, 1),
            valid_to=date(2032, 12, 31),
            enacted_at=date(2026, 1, 13),
            summary="From 2027 the Imposto Seletivo is part of the ICMS base; ICMS stays out of the Imposto Seletivo base through 2032.",
        ),
        RuleMetadata(
            rule_id="LC116_ART7_ISS_BASE",
            citation="LC 116/2003 art. 7º",
            statute="LC 116/2003",
            valid_from=date(2003, 8, 1),
            valid_to=date(2032, 12, 31),
            enacted_at=date(2003, 7, 31),
            summary="The ISS base is the price of the service, which contains the ISS itself.",
        ),
        RuleMetadata(
            rule_id="LEI10637_10833_PIS_COFINS_NC",
            citation="Lei 10.637/2002 art. 2º; Lei 10.833/2003 art. 2º",
            statute="Lei 10.637/2002",
            valid_from=date(2004, 2, 1),
            valid_to=date(2026, 12, 31),
            enacted_at=date(2003, 12, 29),
            summary="Non-cumulative PIS 1.65% and COFINS 7.6% on revenue (lucro real).",
        ),
        RuleMetadata(
            rule_id="RFB_EFD_CONTRIB_CST_PIS_COFINS",
            citation="RFB, EFD-Contribuições: Tabela 4.3.3 (CST-PIS) e Perguntas e Respostas, itens 102 e 116",
            statute="IN RFB 1.052/2010 e IN RFB 1.252/2012 (EFD-Contribuições)",
            valid_from=date(2011, 1, 1),
            valid_to=date(2026, 12, 31),
            enacted_at=date(2010, 7, 7),
            summary="Two-digit CST for PIS/COFINS: the code table and RFB's guidance for Simples issuers and for resale under substitution.",
        ),
        RuleMetadata(
            rule_id="LEI13097_BEBIDAS_FRIAS_PIS_COFINS",
            citation="Lei 13.097/2015 arts. 14, 17, 25 e 28; Nota Técnica EFD-Contribuições 005/2015",
            statute="Lei 13.097/2015",
            valid_from=date(2015, 5, 1),
            valid_to=date(2026, 12, 31),
            enacted_at=date(2015, 1, 19),
            summary="Cold beverages left the single-phase regime: zero rate for a retailer (CST 06), ad valorem rates for other sellers (CST 02).",
        ),
        RuleMetadata(
            rule_id="LEI9718_9715_PIS_COFINS_CUM",
            citation="Lei 9.715/1998 art. 8º, I; Lei 9.718/1998 art. 8º",
            statute="Lei 9.718/1998",
            valid_from=date(1999, 2, 1),
            valid_to=date(2026, 12, 31),
            enacted_at=date(1998, 11, 27),
            summary="Cumulative PIS 0.65% and COFINS 3% on revenue (lucro presumido).",
        ),
        RuleMetadata(
            rule_id="LC214_ART409_IMPOSTO_SELETIVO",
            citation="LC 214/2025 arts. 409, 414, 415, 417; art. 12 § 1º, V",
            statute="LC 214/2025",
            valid_from=date(2027, 1, 1),
            enacted_at=date(2025, 1, 16),
            summary="Imposto Seletivo: single incidence, outside its own base, part of the IBS/CBS base.",
        ),
        RuleMetadata(
            rule_id="NCM_RGI_SH",
            citation="TIPI (Decreto 11.158/2022) Regras Gerais para Interpretação do SH (RGI 1–6), RGC 1–2 & RGC/TIPI",
            statute="Decreto 11.158/2022 (TIPI)",
            valid_from=date(2022, 7, 29),
            enacted_at=date(2022, 7, 29),
            summary="Hierarchical Mercosul NCM 8-digit classification governed by RGI 1–6 and legally binding Section/Chapter Notes.",
        ),
    ]
    for r in rules:
        reg.register(r)
    return reg


DEFAULT_REGISTRY = build_default_registry()
