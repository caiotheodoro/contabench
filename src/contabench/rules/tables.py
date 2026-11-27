"""Statutory lookup tables (exact Decimal precision, grounded in Brazilian federal law)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

# ---------------------------------------------------------------------------
# 1. LC 123/2006 — Simples Nacional Anexos I–V (Faixas 1–6, effective 2018+)
#    Fields: (upper_rbt12, aliq_nom, pd, repartition dict summing to 1.00)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SimplesBand:
    faixa: int
    upper_rbt12: Decimal
    aliq_nom: Decimal
    pd: Decimal
    repartition: dict[str, Decimal]


SIMPLES_TABLES: dict[str, list[SimplesBand]] = {
    "I": [
        SimplesBand(
            1,
            Decimal("180000"),
            Decimal("0.040"),
            Decimal("0"),
            {
                "IRPJ": Decimal("0.055"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1274"),
                "PIS": Decimal("0.0276"),
                "CPP": Decimal("0.415"),
                "ICMS": Decimal("0.340"),
            },
        ),
        SimplesBand(
            2,
            Decimal("360000"),
            Decimal("0.073"),
            Decimal("5940"),
            {
                "IRPJ": Decimal("0.055"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1274"),
                "PIS": Decimal("0.0276"),
                "CPP": Decimal("0.415"),
                "ICMS": Decimal("0.340"),
            },
        ),
        SimplesBand(
            3,
            Decimal("720000"),
            Decimal("0.095"),
            Decimal("13860"),
            {
                "IRPJ": Decimal("0.055"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1274"),
                "PIS": Decimal("0.0276"),
                "CPP": Decimal("0.420"),
                "ICMS": Decimal("0.335"),
            },
        ),
        SimplesBand(
            4,
            Decimal("1800000"),
            Decimal("0.107"),
            Decimal("22500"),
            {
                "IRPJ": Decimal("0.055"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1274"),
                "PIS": Decimal("0.0276"),
                "CPP": Decimal("0.420"),
                "ICMS": Decimal("0.335"),
            },
        ),
        SimplesBand(
            5,
            Decimal("3600000"),
            Decimal("0.143"),
            Decimal("87300"),
            {
                "IRPJ": Decimal("0.055"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1274"),
                "PIS": Decimal("0.0276"),
                "CPP": Decimal("0.420"),
                "ICMS": Decimal("0.335"),
            },
        ),
        SimplesBand(
            6,
            Decimal("4800000"),
            Decimal("0.190"),
            Decimal("378000"),
            {
                "IRPJ": Decimal("0.135"),
                "CSLL": Decimal("0.100"),
                "COFINS": Decimal("0.2827"),
                "PIS": Decimal("0.0613"),
                "CPP": Decimal("0.421"),
                "ICMS": Decimal("0.000"),
            },
        ),
    ],
    "II": [
        SimplesBand(
            1,
            Decimal("180000"),
            Decimal("0.045"),
            Decimal("0"),
            {
                "IRPJ": Decimal("0.055"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1151"),
                "PIS": Decimal("0.0249"),
                "CPP": Decimal("0.375"),
                "IPI": Decimal("0.075"),
                "ICMS": Decimal("0.320"),
            },
        ),
        SimplesBand(
            2,
            Decimal("360000"),
            Decimal("0.078"),
            Decimal("5940"),
            {
                "IRPJ": Decimal("0.055"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1151"),
                "PIS": Decimal("0.0249"),
                "CPP": Decimal("0.375"),
                "IPI": Decimal("0.075"),
                "ICMS": Decimal("0.320"),
            },
        ),
        SimplesBand(
            3,
            Decimal("720000"),
            Decimal("0.100"),
            Decimal("13860"),
            {
                "IRPJ": Decimal("0.055"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1151"),
                "PIS": Decimal("0.0249"),
                "CPP": Decimal("0.375"),
                "IPI": Decimal("0.075"),
                "ICMS": Decimal("0.320"),
            },
        ),
        SimplesBand(
            4,
            Decimal("1800000"),
            Decimal("0.112"),
            Decimal("22500"),
            {
                "IRPJ": Decimal("0.055"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1151"),
                "PIS": Decimal("0.0249"),
                "CPP": Decimal("0.375"),
                "IPI": Decimal("0.075"),
                "ICMS": Decimal("0.320"),
            },
        ),
        SimplesBand(
            5,
            Decimal("3600000"),
            Decimal("0.147"),
            Decimal("85500"),
            {
                "IRPJ": Decimal("0.055"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1151"),
                "PIS": Decimal("0.0249"),
                "CPP": Decimal("0.375"),
                "IPI": Decimal("0.075"),
                "ICMS": Decimal("0.320"),
            },
        ),
        SimplesBand(
            6,
            Decimal("4800000"),
            Decimal("0.300"),
            Decimal("720000"),
            {
                "IRPJ": Decimal("0.085"),
                "CSLL": Decimal("0.075"),
                "COFINS": Decimal("0.2096"),
                "PIS": Decimal("0.0454"),
                "CPP": Decimal("0.235"),
                "IPI": Decimal("0.350"),
                "ICMS": Decimal("0.000"),
            },
        ),
    ],
    "III": [
        SimplesBand(
            1,
            Decimal("180000"),
            Decimal("0.060"),
            Decimal("0"),
            {
                "IRPJ": Decimal("0.040"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1282"),
                "PIS": Decimal("0.0278"),
                "CPP": Decimal("0.434"),
                "ISS": Decimal("0.335"),
            },
        ),
        SimplesBand(
            2,
            Decimal("360000"),
            Decimal("0.112"),
            Decimal("9360"),
            {
                "IRPJ": Decimal("0.040"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1405"),
                "PIS": Decimal("0.0305"),
                "CPP": Decimal("0.434"),
                "ISS": Decimal("0.320"),
            },
        ),
        SimplesBand(
            3,
            Decimal("720000"),
            Decimal("0.135"),
            Decimal("17640"),
            {
                "IRPJ": Decimal("0.040"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1364"),
                "PIS": Decimal("0.0296"),
                "CPP": Decimal("0.434"),
                "ISS": Decimal("0.325"),
            },
        ),
        SimplesBand(
            4,
            Decimal("1800000"),
            Decimal("0.160"),
            Decimal("35640"),
            {
                "IRPJ": Decimal("0.040"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1364"),
                "PIS": Decimal("0.0296"),
                "CPP": Decimal("0.434"),
                "ISS": Decimal("0.325"),
            },
        ),
        SimplesBand(
            5,
            Decimal("3600000"),
            Decimal("0.210"),
            Decimal("125640"),
            {
                "IRPJ": Decimal("0.040"),
                "CSLL": Decimal("0.035"),
                "COFINS": Decimal("0.1282"),
                "PIS": Decimal("0.0278"),
                "CPP": Decimal("0.434"),
                "ISS": Decimal("0.335"),
            },
        ),
        SimplesBand(
            6,
            Decimal("4800000"),
            Decimal("0.330"),
            Decimal("648000"),
            {
                "IRPJ": Decimal("0.350"),
                "CSLL": Decimal("0.150"),
                "COFINS": Decimal("0.1603"),
                "PIS": Decimal("0.0347"),
                "CPP": Decimal("0.305"),
                "ISS": Decimal("0.000"),
            },
        ),
    ],
    "IV": [
        SimplesBand(
            1,
            Decimal("180000"),
            Decimal("0.045"),
            Decimal("0"),
            {
                "IRPJ": Decimal("0.188"),
                "CSLL": Decimal("0.152"),
                "COFINS": Decimal("0.1767"),
                "PIS": Decimal("0.0383"),
                "ISS": Decimal("0.445"),
            },
        ),
        SimplesBand(
            2,
            Decimal("360000"),
            Decimal("0.090"),
            Decimal("8100"),
            {
                "IRPJ": Decimal("0.198"),
                "CSLL": Decimal("0.152"),
                "COFINS": Decimal("0.2055"),
                "PIS": Decimal("0.0445"),
                "ISS": Decimal("0.400"),
            },
        ),
        SimplesBand(
            3,
            Decimal("720000"),
            Decimal("0.102"),
            Decimal("12420"),
            {
                "IRPJ": Decimal("0.208"),
                "CSLL": Decimal("0.152"),
                "COFINS": Decimal("0.1973"),
                "PIS": Decimal("0.0427"),
                "ISS": Decimal("0.400"),
            },
        ),
        SimplesBand(
            4,
            Decimal("1800000"),
            Decimal("0.140"),
            Decimal("39780"),
            {
                "IRPJ": Decimal("0.178"),
                "CSLL": Decimal("0.192"),
                "COFINS": Decimal("0.1890"),
                "PIS": Decimal("0.0410"),
                "ISS": Decimal("0.400"),
            },
        ),
        SimplesBand(
            5,
            Decimal("3600000"),
            Decimal("0.220"),
            Decimal("183780"),
            {
                "IRPJ": Decimal("0.188"),
                "CSLL": Decimal("0.192"),
                "COFINS": Decimal("0.1808"),
                "PIS": Decimal("0.0392"),
                "ISS": Decimal("0.400"),
            },
        ),
        SimplesBand(
            6,
            Decimal("4800000"),
            Decimal("0.330"),
            Decimal("828000"),
            {
                "IRPJ": Decimal("0.535"),
                "CSLL": Decimal("0.215"),
                "COFINS": Decimal("0.2055"),
                "PIS": Decimal("0.0445"),
                "ISS": Decimal("0.000"),
            },
        ),
    ],
    "V": [
        SimplesBand(
            1,
            Decimal("180000"),
            Decimal("0.155"),
            Decimal("0"),
            {
                "IRPJ": Decimal("0.250"),
                "CSLL": Decimal("0.150"),
                "COFINS": Decimal("0.1410"),
                "PIS": Decimal("0.0305"),
                "CPP": Decimal("0.2885"),
                "ISS": Decimal("0.140"),
            },
        ),
        SimplesBand(
            2,
            Decimal("360000"),
            Decimal("0.180"),
            Decimal("4500"),
            {
                "IRPJ": Decimal("0.230"),
                "CSLL": Decimal("0.150"),
                "COFINS": Decimal("0.1410"),
                "PIS": Decimal("0.0305"),
                "CPP": Decimal("0.2785"),
                "ISS": Decimal("0.170"),
            },
        ),
        SimplesBand(
            3,
            Decimal("720000"),
            Decimal("0.195"),
            Decimal("9900"),
            {
                "IRPJ": Decimal("0.240"),
                "CSLL": Decimal("0.150"),
                "COFINS": Decimal("0.1492"),
                "PIS": Decimal("0.0323"),
                "CPP": Decimal("0.2385"),
                "ISS": Decimal("0.190"),
            },
        ),
        SimplesBand(
            4,
            Decimal("1800000"),
            Decimal("0.205"),
            Decimal("17100"),
            {
                "IRPJ": Decimal("0.210"),
                "CSLL": Decimal("0.150"),
                "COFINS": Decimal("0.1574"),
                "PIS": Decimal("0.0341"),
                "CPP": Decimal("0.2385"),
                "ISS": Decimal("0.210"),
            },
        ),
        SimplesBand(
            5,
            Decimal("3600000"),
            Decimal("0.230"),
            Decimal("62100"),
            {
                "IRPJ": Decimal("0.230"),
                "CSLL": Decimal("0.125"),
                "COFINS": Decimal("0.1410"),
                "PIS": Decimal("0.0305"),
                "CPP": Decimal("0.2385"),
                "ISS": Decimal("0.235"),
            },
        ),
        SimplesBand(
            6,
            Decimal("4800000"),
            Decimal("0.305"),
            Decimal("540000"),
            {
                "IRPJ": Decimal("0.350"),
                "CSLL": Decimal("0.155"),
                "COFINS": Decimal("0.1644"),
                "PIS": Decimal("0.0356"),
                "CPP": Decimal("0.2950"),
                "ISS": Decimal("0.000"),
            },
        ),
    ],
}

# ---------------------------------------------------------------------------
# 2. LC 116/2003 — ISS Service Catalog & Versioned State-Capital CTM Rates
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IssServiceRule:
    item_code: str
    ctrib_nac: str
    description: str
    situs_rule: str  # "provider" | "execution" | "borrower"
    # LC 116 art. 6 § 2 II (wording of LC 183/2021): subitems 3.05, 7.02, 7.04, 7.05, 7.09, 7.10,
    # 7.12, 7.16, 7.17, 7.19, 11.02, 17.05, 17.10. Municipal law may add others (art. 6 caput);
    # the engine models the federal list only.
    mandatory_withholding: bool
    lc214_reduction_pct: Decimal  # 0.00, 0.30, 0.60
    floor_exception: bool = False  # art. 8-A §1: 7.02, 7.05, 16.01


ISS_SERVICE_CATALOG: dict[str, IssServiceRule] = {
    "1.01": IssServiceRule(
        "1.01",
        "010101",
        "Análise e desenvolvimento de sistemas",
        "provider",
        False,
        Decimal("0.00"),
    ),
    "1.03": IssServiceRule(
        "1.03",
        "010301",
        "Processamento e hospedagem de dados em nuvem",
        "provider",
        False,
        Decimal("0.00"),
    ),
    "4.01": IssServiceRule(
        "4.01", "040101", "Medicina e biomedicina", "provider", False, Decimal("0.60")
    ),
    "7.02": IssServiceRule(
        "7.02",
        "070201",
        "Execução de obras de construção civil",
        "execution",
        True,
        Decimal("0.00"),
        True,
    ),
    "7.05": IssServiceRule(
        "7.05",
        "070501",
        "Reparação, conservação e reforma de edifícios",
        "execution",
        True,
        Decimal("0.00"),
        True,
    ),
    "7.10": IssServiceRule(
        "7.10",
        "071001",
        "Limpeza, manutenção e conservação de imóveis",
        "execution",
        True,
        Decimal("0.00"),
    ),
    "8.01": IssServiceRule(
        "8.01",
        "080101",
        "Ensino regular pré-escolar, fundamental, médio e superior",
        "provider",
        False,
        Decimal("0.60"),
    ),
    "11.02": IssServiceRule(
        "11.02",
        "110201",
        "Vigilância, segurança ou monitoramento de bens e pessoas",
        "execution",
        True,
        Decimal("0.00"),
    ),
    "12.01": IssServiceRule(
        "12.01",
        "120101",
        "Espetáculos teatrais e eventos culturais",
        "execution",
        False,
        Decimal("0.60"),
    ),
    "16.01": IssServiceRule(
        "16.01",
        "160101",
        "Serviços de transporte coletivo municipal",
        "execution",
        False,
        Decimal("0.60"),
        True,
    ),
    "17.01": IssServiceRule(
        "17.01",
        "170101",
        "Assessoria ou consultoria de qualquer natureza",
        "provider",
        False,
        Decimal("0.00"),
    ),
    "17.05": IssServiceRule(
        "17.05",
        "170501",
        "Fornecimento de mão-de-obra temporária",
        "borrower",
        True,
        Decimal("0.00"),
    ),
    "17.14": IssServiceRule(
        "17.14", "171401", "Advocacia (profissão regulamentada)", "provider", False, Decimal("0.30")
    ),
    "17.19": IssServiceRule(
        "17.19",
        "171901",
        "Contabilidade, inclusive serviços técnicos e auxiliares",
        "provider",
        False,
        Decimal("0.30"),
    ),
    "4.22": IssServiceRule(
        "4.22",
        "042201",
        "Planos de medicina de grupo ou individual",
        "borrower",
        False,
        Decimal("0.60"),
    ),
}

# Versioned municipal CTM rate table for 5 capitals (explicitly passed in prompts too)
CAPITAL_CTM_ISS_RATES: dict[str, dict[str, Decimal]] = {
    "3550308": {  # São Paulo - SP
        "1.01": Decimal("0.02"),
        "1.03": Decimal("0.02"),
        "4.01": Decimal("0.02"),
        "7.02": Decimal("0.05"),
        "7.05": Decimal("0.05"),
        "7.10": Decimal("0.05"),
        "8.01": Decimal("0.02"),
        "11.02": Decimal("0.05"),
        "12.01": Decimal("0.05"),
        "16.01": Decimal("0.02"),
        "17.01": Decimal("0.05"),
        "17.05": Decimal("0.05"),
        "17.14": Decimal("0.05"),
        "17.19": Decimal("0.05"),
        "4.22": Decimal("0.02"),
    },
    "3304557": {  # Rio de Janeiro - RJ
        "1.01": Decimal("0.02"),
        "1.03": Decimal("0.02"),
        "4.01": Decimal("0.05"),
        "7.02": Decimal("0.03"),
        "7.05": Decimal("0.03"),
        "7.10": Decimal("0.05"),
        "8.01": Decimal("0.05"),
        "11.02": Decimal("0.05"),
        "12.01": Decimal("0.05"),
        "16.01": Decimal("0.02"),
        "17.01": Decimal("0.05"),
        "17.05": Decimal("0.05"),
        "17.14": Decimal("0.05"),
        "17.19": Decimal("0.05"),
        "4.22": Decimal("0.02"),
    },
    "3106200": {  # Belo Horizonte - MG
        "1.01": Decimal("0.025"),
        "1.03": Decimal("0.025"),
        "4.01": Decimal("0.03"),
        "7.02": Decimal("0.05"),
        "7.05": Decimal("0.05"),
        "7.10": Decimal("0.05"),
        "8.01": Decimal("0.02"),
        "11.02": Decimal("0.05"),
        "12.01": Decimal("0.05"),
        "16.01": Decimal("0.02"),
        "17.01": Decimal("0.05"),
        "17.05": Decimal("0.05"),
        "17.14": Decimal("0.05"),
        "17.19": Decimal("0.05"),
        "4.22": Decimal("0.02"),
    },
    "4106902": {  # Curitiba - PR
        "1.01": Decimal("0.02"),
        "1.03": Decimal("0.02"),
        "4.01": Decimal("0.02"),
        "7.02": Decimal("0.05"),
        "7.05": Decimal("0.05"),
        "7.10": Decimal("0.05"),
        "8.01": Decimal("0.02"),
        "11.02": Decimal("0.05"),
        "12.01": Decimal("0.05"),
        "16.01": Decimal("0.02"),
        "17.01": Decimal("0.05"),
        "17.05": Decimal("0.05"),
        "17.14": Decimal("0.05"),
        "17.19": Decimal("0.05"),
        "4.22": Decimal("0.02"),
    },
    "2611606": {  # Recife - PE
        "1.01": Decimal("0.02"),
        "1.03": Decimal("0.02"),
        "4.01": Decimal("0.05"),
        "7.02": Decimal("0.05"),
        "7.05": Decimal("0.05"),
        "7.10": Decimal("0.05"),
        "8.01": Decimal("0.02"),
        "11.02": Decimal("0.05"),
        "12.01": Decimal("0.05"),
        "16.01": Decimal("0.02"),
        "17.01": Decimal("0.05"),
        "17.05": Decimal("0.05"),
        "17.14": Decimal("0.05"),
        "17.19": Decimal("0.05"),
        "4.22": Decimal("0.02"),
    },
}

MUNICIPALITY_NAMES: dict[str, str] = {
    "3550308": "São Paulo - SP",
    "3304557": "Rio de Janeiro - RJ",
    "3106200": "Belo Horizonte - MG",
    "4106902": "Curitiba - PR",
    "2611606": "Recife - PE",
}

# ---------------------------------------------------------------------------
# 3. NCM Multi-Tax Cliff Table (TIPI + EFD 4.3.10/13 + CEST + LC 214 Annexes)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NcmTaxProfile:
    ncm: str
    chapter: str
    description: str
    rgi_rule: str
    ipi_rate: Decimal
    pis_cofins_regime: str  # "normal" | "monofasico" | "substituicao_tributaria" | "aliquota_zero"
    cest_st: bool
    lc214_reduction_pct: Decimal  # 0.00, 0.60, 1.00
    lc214_annex: str
    selective_tax_category: str  # matches RateSchedule.selective_tax_rates keys
    c_class_trib: str
    cst_ibs_cbs: str


NCM_CLIFF_TABLE: dict[str, NcmTaxProfile] = {
    "10063021": NcmTaxProfile(
        "10063021",
        "10",
        "Arroz semibranqueado ou branqueado, polido ou brunido",
        "RGI 1 + RGI 6",
        Decimal("0.00"),
        "aliquota_zero",
        False,
        Decimal("1.00"),
        "Anexo I (Cesta Básica Nacional)",
        "none",
        "200003",
        "200",
    ),
    "07133319": NcmTaxProfile(
        "07133319",
        "07",
        "Feijão comum preto em grão seco",
        "RGI 1 + RGI 6",
        Decimal("0.00"),
        "aliquota_zero",
        False,
        Decimal("1.00"),
        "Anexo I (Cesta Básica Nacional)",
        "none",
        "200003",
        "200",
    ),
    "04022110": NcmTaxProfile(
        "04022110",
        "04",
        "Leite em pó integral sem adição de açúcar",
        "RGI 1 + RGI 6",
        Decimal("0.00"),
        "aliquota_zero",
        True,
        Decimal("1.00"),
        "Anexo I (Cesta Básica Nacional)",
        "none",
        "200003",
        "200",
    ),
    "02013000": NcmTaxProfile(
        "02013000",
        "02",
        "Carne bovina fresca ou refrigerada desossada",
        "RGI 1 + RGI 6",
        Decimal("0.00"),
        "aliquota_zero",
        False,
        Decimal("1.00"),
        "Anexo I (Cesta Básica Nacional)",
        "none",
        "200003",
        "200",
    ),
    "22021000": NcmTaxProfile(
        "22021000",
        "22",
        "Águas minerais ou gaseificadas adicionadas de açúcar (refrigerante)",
        "RGI 1",
        Decimal("0.026"),
        "monofasico",
        True,
        Decimal("0.00"),
        "Regime Geral + Imposto Seletivo",
        "sugary_beverage",
        "000001",
        "000",
    ),
    "22030000": NcmTaxProfile(
        "22030000",
        "22",
        "Cerveja de malte",
        "RGI 1",
        Decimal("0.039"),
        "monofasico",
        True,
        Decimal("0.00"),
        "Regime Geral + Imposto Seletivo",
        "alcoholic_beverage",
        "000001",
        "000",
    ),
    "24022000": NcmTaxProfile(
        "24022000",
        "24",
        "Cigarros contendo tabaco",
        "RGI 1 + RGI 6",
        # Not the TIPI rate (300%, on a base set outside the TIPI): a stated assumption, see
        # data/manifests/tipi_ipi_check.json and DECISIONS.md D018.
        Decimal("0.30"),
        "substituicao_tributaria",
        True,
        Decimal("0.00"),
        "Regime Geral + Imposto Seletivo",
        "tobacco",
        "000001",
        "000",
    ),
    "30049099": NcmTaxProfile(
        "30049099",
        "30",
        "Medicamento de uso humano dosado para venda a retalho (Anvisa / LC 214)",
        "RGI 1 + RGI 6",
        Decimal("0.00"),
        "monofasico",
        True,
        Decimal("0.60"),
        "Medicamentos registrados na Anvisa (-60%)",
        "none",
        "200032",
        "200",
    ),
    "33030010": NcmTaxProfile(
        "33030010",
        "33",
        "Perfumes (extratos) de perfumaria",
        "RGI 1",
        Decimal("0.273"),
        "monofasico",
        True,
        Decimal("0.00"),
        "Regime Geral",
        "none",
        "000001",
        "000",
    ),
    "27101259": NcmTaxProfile(
        "27101259",
        "27",
        "Gasolina automotiva (exceto aviação)",
        "RGI 1 + RGI 6",
        Decimal("0.00"),
        "monofasico",
        True,
        Decimal("0.00"),
        "Regime Específico Combustíveis (Monofásico)",
        "none",
        "620001",
        "620",
    ),
    "84713012": NcmTaxProfile(
        "84713012",
        "84",
        "Máquina automática portátil para processamento de dados (notebook < 3.5kg)",
        "RGI 1 + Nota 6 Cap. 84",
        Decimal("0.15"),
        "normal",
        True,
        Decimal("0.00"),
        "Regime Geral",
        "none",
        "000001",
        "000",
    ),
    "85171300": NcmTaxProfile(
        "85171300",
        "85",
        "Telefones inteligentes (smartphones)",
        "RGI 1 + Nota 5 Cap. 85",
        Decimal("0.15"),
        "normal",
        True,
        Decimal("0.00"),
        "Regime Geral",
        "none",
        "000001",
        "000",
    ),
    "87032310": NcmTaxProfile(
        "87032310",
        "87",
        "Automóvel de passageiros motor a combustão 1500cc–3000cc",
        "RGI 1 + RGI 2a",
        Decimal("0.1881"),  # TIPI before Decreto 12.549/2025 took effect on 2025-11-01
        "monofasico",
        True,
        Decimal("0.00"),
        "Regime Geral + Imposto Seletivo",
        "polluting_vehicle",
        "000001",
        "000",
    ),
    "90189099": NcmTaxProfile(
        "90189099",
        "90",
        "Instrumentos e aparelhos médicos/cirúrgicos (Anexo IV)",
        "RGI 3b + RGI 6",
        Decimal("0.052"),
        "normal",
        False,
        Decimal("0.60"),
        "Anexo IV (Dispositivos Médicos -60%)",
        "none",
        "200030",
        "200",
    ),
    "31052000": NcmTaxProfile(
        "31052000",
        "31",
        "Adubos/fertilizantes minerais contendo NPK (insumo agropecuário)",
        "RGI 1 + RGI 6",
        Decimal("0.00"),
        "aliquota_zero",
        False,
        Decimal("0.60"),
        "Anexo IX (Insumos Agropecuários -60%)",
        "none",
        "200038",
        "200",
    ),
    "85044090": NcmTaxProfile(
        "85044090",
        "85",
        "Inversor estático de frequência composto com módulo de controle",
        "RGI 3b (Caráter Essencial)",
        Decimal("0.0975"),
        "normal",
        False,
        Decimal("0.00"),
        "Regime Geral",
        "none",
        "000001",
        "000",
    ),
}

# ---------------------------------------------------------------------------
# 4. Interstate ICMS Origin Regions (Res. Senado 22/1989 & 13/2012)
# ---------------------------------------------------------------------------

SUL_SUDESTE_EXC_ES = {"SP", "RJ", "MG", "PR", "SC", "RS"}
INTERNAL_ICMS_RATE: dict[str, Decimal] = {
    "SP": Decimal("0.18"),
    "RJ": Decimal("0.20"),
    "MG": Decimal("0.18"),
    "PR": Decimal("0.195"),
    "RS": Decimal("0.17"),
    "BA": Decimal("0.205"),
    "PE": Decimal("0.205"),
    "CE": Decimal("0.20"),
    "AM": Decimal("0.20"),
    "GO": Decimal("0.19"),
}


def interstate_icms_rate(origin_uf: str, dest_uf: str, imported_over_40pct: bool) -> Decimal:
    """Return statutory ICMS rate for intra-state or interstate operations."""
    if origin_uf == dest_uf:
        return INTERNAL_ICMS_RATE.get(origin_uf, Decimal("0.18"))
    if imported_over_40pct:
        return Decimal("0.04")
    if origin_uf in SUL_SUDESTE_EXC_ES and dest_uf not in SUL_SUDESTE_EXC_ES:
        return Decimal("0.07")
    return Decimal("0.12")
