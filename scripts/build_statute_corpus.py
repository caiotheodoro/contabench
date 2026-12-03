#!/usr/bin/env python3
"""Build data/statutes/corpus.json: the wording in force of every article the engine cites.

Sources are the compiled texts on planalto.gov.br (Brazilian federal law, public domain under
Lei 9.610/1998 art. 8, IV), plus a few official documents that are not statutes (DOCUMENTS). The
raw files are cached in data/statutes/raw/ (not committed); their SHA-256 goes in the corpus so a
later fetch that differs is visible. A Planalto HTML page never has the same SHA-256 twice (it
carries a per-request F5 token), so those pages are compared by the token-stripped hash in
data/manifests/planalto_source_hashes.json (scripts/planalto_source_hashes.py). PDF sources need `pdftotext` (poppler) on PATH and Word 97
sources (`doc`) need `catdoc`.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import importlib.util
import json
import lzma
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from statute_text import articles, page_hashes, planalto_text, text_in_force  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "statutes" / "raw"
CORPUS = ROOT / "data" / "statutes" / "corpus.json"
PINNED = ROOT / "data" / "manifests" / "planalto_source_hashes.json"
BASE = "https://www.planalto.gov.br/ccivil_03/"
SOURCES: dict[str, tuple[str, str]] = {
    "lc214": ("LC 214/2025", BASE + "leis/lcp/lcp214.htm"),
    "lc116": ("LC 116/2003", BASE + "leis/lcp/lcp116.htm"),
    "lc123": ("LC 123/2006", BASE + "leis/lcp/lcp123.htm"),
    "lc87": ("LC 87/1996", BASE + "leis/lcp/lcp87.htm"),
    "ec132": ("EC 132/2023", BASE + "constituicao/emendas/emc/emc132.htm"),
    "l10637": ("Lei 10.637/2002", BASE + "leis/2002/l10637.htm"),
    "l10833": ("Lei 10.833/2003", BASE + "leis/2003/l10.833.htm"),
    "l9718": ("Lei 9.718/1998", BASE + "leis/l9718.htm"),
    "l9715": ("Lei 9.715/1998", BASE + "leis/l9715.htm"),
    "l13097": ("Lei 13.097/2015", BASE + "_ato2015-2018/2015/lei/l13097.htm"),
}

# rule_id -> [(source, article, parts)]; parts None = whole article, else caput / paragraph labels.
ADCT = "adct"  # marks the ADCT articles that EC 132 inserts as quoted text
LOCATORS: dict[str, list[tuple[str, str, list[str] | None]]] = {
    "LC123_ART18_PROG_FORMULA": [
        ("lc123", "18", ["caput", "§1", "§1-A", "§1-B", "§3"]),
        ("lc123", "anexo:I", None),
        ("lc123", "anexo:II", None),
        ("lc123", "anexo:III", None),
        ("lc123", "anexo:IV", None),
        ("lc123", "anexo:V", None),
    ],
    "LC123_ART18_PROP_RBT12": [("lc123", "18", ["§2"])],
    # The compiled LC 123 page does not carry this wording yet; it is quoted in LC 214 art. 517.
    "LC123_ART18_WINDOW_2027": [
        ("lc214", "517>18", ["§1", "§1-A", "§5-K"]),
        ("lc214", "544", ["caput"]),
    ],
    "LC123_ART18_FATOR_R": [("lc123", "18", ["§5-J", "§5-K", "§5-M", "§24"])],
    "LC123_ART13A_SUBLIMITE_3600K": [("lc123", "13-A", None), ("lc123", "19", None)],
    "LC123_ART18_SEGREGACAO": [("lc123", "18", ["§4", "§4-A"])],
    "LC123_ART18_ANEXO_IV_CPP": [("lc123", "18", ["§5-C"]), ("lc123", "13", ["caput"])],
    "LC123_ART18_ISS_CAP_5PCT": [
        ("lc123", "anexo:III", None),
        ("lc123", "anexo:IV", None),
        ("lc123", "anexo:V", None),
    ],
    "LC214_ART41_SIMPLES_HIBRIDO": [("lc214", "41", None), ("lc214", "47", ["§3", "§9"])],
    "LC116_ART3_SITUS_GENERAL": [("lc116", "3", None), ("lc116", "4", None)],
    "LC116_ART3_SITUS_EXCEPTIONS": [("lc116", "3", None)],
    "LC116_ART6_RETENCAO": [("lc116", "6", None)],
    "LC123_ART21_SIMPLES_ISS_5PCT_PENALTY": [("lc123", "21", ["§4", "§4-A"])],
    "LC116_ART8A_FLOOR_CEILING": [("lc116", "8", None), ("lc116", "8-A", None)],
    "LC116_ART2_EXPORT_RESULTADO": [("lc116", "2", None)],
    "LC116_ART7_ISS_BASE": [("lc116", "7", ["caput"])],
    "EC87_2015_DIFAL": [("lc87", "4", ["§2"]), ("lc87", "11", ["caput"])],
    "LC87_ART13_ICMS_POR_DENTRO": [("lc87", "13", ["§1"])],
    "LC87_ART13_IS_IN_ICMS_BASE_2027": [("lc87", "13", ["§1"]), ("lc214", "417", ["§4"])],
    "LC214_ART12_POR_FORA": [("lc214", "12", ["caput", "§1", "§2"])],
    "LC214_ART348_2026_TEST_WAIVER": [
        ("ec132", ADCT + ":125", None),
        ("lc214", "343", None),
        ("lc214", "346", None),
        ("lc214", "348", None),
    ],
    "LC214_2027_CBS_FULL_PIS_EXTINCT": [
        ("ec132", ADCT + ":126", None),
        ("ec132", ADCT + ":127", None),
        ("lc214", "344", None),
        ("lc214", "347", None),
    ],
    "EC132_ADCT128_STEPDOWN_2029_2032": [("ec132", ADCT + ":128", None)],
    "EC132_2033_FULL_DUAL_VAT": [("ec132", ADCT + ":129", None)],
    "LC214_ART47_SPLIT_PAYMENT_CREDIT": [
        ("lc214", "47", ["caput", "§1", "§2", "§3", "§9"]),
        ("lc214", "27", None),
    ],
    "LC214_ART57_PERSONAL_CONSUMPTION": [("lc214", "57", None)],
    "EXPORT_IMMUNITY_ALL_REGIMES": [
        ("lc87", "3", ["caput"]),
        ("lc116", "2", None),
        ("l10637", "5", ["caput"]),
        ("l10833", "6", ["caput"]),
        ("lc214", "8", None),
        ("lc214", "79", None),
    ],
    "LC214_REDUCED_RATES_ANNEXES": [
        ("lc214", "125", None),
        ("lc214", "126", None),
        ("lc214", "127", None),
        ("lc214", "128", None),
    ],
    "LC214_ART409_IMPOSTO_SELETIVO": [
        ("lc214", "409", None),
        ("lc214", "410", None),
        ("lc214", "414", ["caput"]),
        ("lc214", "415", None),
        ("lc214", "417", None),
        ("lc214", "422", None),
    ],
    # The thesis itself is not statute text; Lei 14.592/2023 wrote it into the non-cumulative laws.
    "STF_TEMA69_ICMS_EX_PIS_COFINS": [("l10637", "1", ["§3"]), ("l10833", "1", ["§3"])],
    "LEI10637_10833_PIS_COFINS_NC": [("l10637", "2", ["caput"]), ("l10833", "2", ["caput"])],
    "LEI9718_9715_PIS_COFINS_CUM": [("l9715", "8", ["caput"]), ("l9718", "8", ["caput"])],
    # The NT 005/2015 excerpt is appended to this rule from DOC_LOCATORS.
    "LEI13097_BEBIDAS_FRIAS_PIS_COFINS": [
        ("l13097", "14", None),
        ("l13097", "17", None),
        ("l13097", "25", ["caput", "§1", "§2"]),
        ("l13097", "28", None),
    ],
    # The law's own copy of the Simples annexes from 2027 (LC 214 art. 519). The engine's dated
    # tables are parsed from the CGSN copy (CGSN196_ANEXOS_2027), which has one table row per
    # line; tests/test_simples_annexes_2027.py compares the figures of the two copies.
    "LC214_ART519_SIMPLES_ANNEXES_2027": [
        ("lc214", "519", None),
        *[("lc214", f"anexo:{n}", None) for n in ("XVIII", "XIX", "XX", "XXI", "XXII")],
    ],
}
MISSING: dict[str, str] = {}
# (source, amending article) -> the law whose articles it quotes, for `M>N` locators.
AMENDED_BY: dict[tuple[str, str], str] = {("lc214", "517"): "LC 123/2006"}
# Official documents that are not article-structured statutes: (name, url, kind).
CGIBS = "https://www.cgibs.gov.br/upload/arquivos/"
SPED = "http://sped.rfb.gov.br/arquivo/download/"  # RFB's Sped portal serves files by item number
SIJUT_HOST = "https://normasinternet2.receita.fazenda.gov.br/"
SIJUT = SIJUT_HOST + "api/consulta-externa/ato/"
DOCUMENTS: dict[str, tuple[str, str, str]] = {
    "rsf13": (
        "Resolução do Senado Federal 13/2012",
        BASE + "_Ato2011-2014/2012/Congresso/RSF-13-2012.htm",
        "htm",
    ),
    "ato4": (
        "Ato Conjunto RFB/CGIBS 4/2026",
        CGIBS
        + "202607/31091735-20260730-16h30-ato-conjunto-rfb-cgibs-na-c2-ba-4-260731-090909.pdf",
        "pdf",
    ),
    "ato7": (
        "Ato Conjunto RFB/CGIBS 7/2026",
        CGIBS + "202611/13061456-ato-conjunto-7-rfb-cgibs-alteracao-ato-4.pdf",
        "pdf",
    ),
    "cgsn140": (
        "Resolução CGSN 140/2018, texto compilado em vigor na data da consulta (RFB, idAto 92278)",
        SIJUT + "92278/visao/vigente",
        "sijut",
    ),
    "cgsn190": (
        "Resolução CGSN 190/2026, com as alterações da Resolução CGSN 196/2026 (RFB, idAto 152832)",
        SIJUT + "152832/visao/vigente",
        "sijut",
    ),
    "cgsn196": (
        "Resolução CGSN 196/2026, texto original (RFB, idAto 154694)",
        SIJUT + "154694/visao/original",
        "sijut",
    ),
    **{
        f"cgsn196_anexo_{roman.lower()}": (
            f"Resolução CGSN 196/2026, art. 3º: Anexo {roman} da Resolução CGSN 140/2018 "
            "a partir de 1º/1/2027 (RFB, idAto 154694)",
            SIJUT + f"154694/anexo/{file_id}",
            "pdf",
        )
        for roman, file_id in (
            ("I", 87477),
            ("II", 87478),
            ("III", 87479),
            ("IV", 87480),
            ("V", 87481),
        )
    },
    # Listed here, after the CGSN files, because that is the order of `sources` in the committed
    # corpus; with it a rebuild from the cached files is byte-identical.
    "efd_tab433": (
        "RFB, EFD-Contribuições, Tabela 4.3.3 (CST-PIS), versão 1.0.0",
        SPED + "1629",
        "doc",
    ),
    "efd_contrib_pr": (
        "RFB, Perguntas e Respostas EFD-Contribuições (arquivo de 16/12/2022)",
        SPED + "3024",
        "pdf",
    ),
    "efd_nt005_2015": (
        "RFB, Nota Técnica EFD-Contribuições 005/2015",
        SPED + "1842",
        "doc",
    ),
    "tipi": (
        "Decreto 11.158/2022 (TIPI), Anexo I",
        BASE + "_ato2019-2022/2022/decreto/Anexo/d11158-anexo1.pdf",
        "pdf",
    ),
}
# D055: Resolução CGSN 140/2018 and its amending acts, from RFB's normas API. RFB's Q&A item 5.4.2
# and the course slide (D017, D025) are no longer sources.
_CGSN190_EFFECT = (
    "cgsn190",
    "art. 9º (produção de efeitos, redação da Resolução CGSN 196/2026)",
    r"^Art\. 9º Esta Resolução entra em vigor",
    r"^ADRIANA GOMES",
)
_CGSN140_ART26 = (
    "cgsn140",
    "art. 26 (texto em vigor na data da consulta)",
    r"^Art\. 26\. Na hipótese de a ME ou EPP",
    r"^Subseção V\b",
)
# rule_id -> [(document, label, regex of the first line kept, regex of the first line dropped)];
# a stop of None keeps everything to the end of the document.
DOC_LOCATORS: dict[str, list[tuple[str, str, str, str | None]]] = {
    "SENADO_RES13_2012_4PCT": [("rsf13", "arts. 1 e 2", r"^Art\. 1º", r"^Art\. 3º")],
    "ATO_CONJUNTO_7_2026_NFSE_FIELDS": [
        ("ato4", "art. 1 (redação original)", r"^Art\. 1º", r"^Art\. 2º"),
        ("ato7", "art. 1 (alterações ao Ato Conjunto 4/2026)", r"^Art\. 1º", r"^Art\. 2º"),
    ],
    # D055: the resolution's text replaces RFB's Q&A item 5.4.2 and the course slide (D017, D025).
    "RFB_PR_SN_START_OF_ACTIVITY_2027": [
        (
            "cgsn190",
            "art. 1º: art. 22 da Resolução CGSN 140/2018 (redação a partir de 1º/1/2027)",
            r'^"Art\. 22\. O valor devido mensalmente',
            r'^"Art\. 22-A\.',
        ),
        _CGSN190_EFFECT,
    ],
    "RFB_CURSO_SN_FATOR_R_START_2027": [
        (
            "cgsn190",
            "art. 1º: art. 26 da Resolução CGSN 140/2018 (redação a partir de 1º/1/2027)",
            r'^"Art\. 26 \.',
            r'^"Art\. 27\.',
        ),
        # The paragraphs the amendment leaves untouched (art. 26 §§ 2º, 3º, 5º and the items of
        # § 7º) are read in the compiled text; its § 6º items are revoked from 2027 (below).
        _CGSN140_ART26,
        (
            "cgsn196",
            "arts. 7º e 8º (revogações na Resolução CGSN 140/2018 e produção de efeitos)",
            r"^Art\. 7º Ficam revogados os seguintes dispositivos",
            r"^ADRIANA GOMES",
        ),
        _CGSN190_EFFECT,
    ],
    "CGSN140_ART26_FATOR_R_START": [
        (
            "cgsn140",
            "art. 22 (texto em vigor na data da consulta)",
            r"^Art\. 22\. O valor devido mensalmente",
            r"^Art\. 23\.",
        ),
        _CGSN140_ART26,
    ],
    "CGSN140_ART25_SEGREGACAO_2027": [
        (
            "cgsn190",
            "art. 1º: art. 25 da Resolução CGSN 140/2018 (redação a partir de 1º/1/2027)",
            r'^"Art\. 25\. O valor devido mensalmente',
            r'^"Art\. 26 \.',
        ),
        _CGSN190_EFFECT,
    ],
    "CGSN140_ART22A_REGIME_REGULAR_2027": [
        (
            "cgsn190",
            "art. 1º: art. 22-A da Resolução CGSN 140/2018 (redação a partir de 1º/1/2027)",
            r'^"Art\. 22-A\.',
            r'^"Art\. 24\.',
        ),
        _CGSN190_EFFECT,
    ],
    "CGSN196_ANEXOS_2027": [
        (
            "cgsn196",
            "art. 3º (nova redação dos Anexos I a V da Resolução CGSN 140/2018)",
            r"^Art\. 3º Os anexos I a V",
            r"^Art\. 4º",
        ),
        *[
            (
                f"cgsn196_anexo_{roman.lower()}",
                f"Anexo {roman} (redação a partir de 1º/1/2027)",
                r"^ANEXO " + roman + "$",
                None,
            )
            for roman in ("I", "II", "III", "IV", "V")
        ],
    ],
    "RFB_EFD_CONTRIB_CST_PIS_COFINS": [
        ("efd_tab433", "códigos de saída (01 a 49)", r"^TABELA II$", r"^50\s"),
        (
            "efd_contrib_pr",
            "item 102 (optante do Simples Nacional)",
            r"^102\) Qual o CST a ser informado",
            r"^XXXV\. Receitas de fretes",
        ),
        (
            "efd_contrib_pr",
            "item 116 (revenda sob substituição tributária)",
            r"^116\) Como informar, no PGE",
            r"^XL\. Cancelamento",
        ),
    ],
    "LEI13097_BEBIDAS_FRIAS_PIS_COFINS": [
        (
            "efd_nt005_2015",
            "considerandos e itens 1 a 8",
            r"^Nota Técnica EFD-Contribuições nº 005",
            r"^9\. De conformidade",
        ),
    ],
    "NCM_RGI_SH": [
        (
            "tipi",
            "Regras Gerais para Interpretação do Sistema Harmonizado, RGC e RGC/TIPI",
            r"^REGRAS GERAIS PARA INTERPRETAÇÃO DO SISTEMA HARMONIZADO$",
            r"^_{10,}$",
        )
    ],
}
# The cClassTrib table of NT 2025.002 as shipped in RFB's calculator database (pinned in
# data/manifests/rfb_sqlite_manifest.json), rendered one code per line.
CCLASSTRIB_TABLE = ROOT / "data" / "tables" / "rfb_cclasstrib_verified.json"
# Annexes that only one family needs; rendered after that family's rule excerpts.
# Anexo XIV is absent: the page shows it revoked by LC 227/2026.
FAMILY_EXTRAS: dict[str, list[tuple[str, str, None]]] = {
    "T1_ncm_rgi": [
        ("lc214", f"anexo:{n}", None)
        for n in ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII")
        + ("XIII", "XV", "XVII")
    ],
}

_PARA = re.compile(r"^(?:§\s*(\d+)\s*[ºo°]?(?:\s*-\s*([A-Z])\b|\s([A-Z])\.)?|(Parágrafo único))")
_ROMAN = (
    "I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX XXI XXII XXIII".split()
)


def fetch(key: str, refresh: bool) -> bytes:
    path = RAW / f"{key}.htm"
    if refresh or not path.exists():
        req = Request(SOURCES[key][1], headers={"User-Agent": "Mozilla/5.0 (research client)"})
        with urlopen(req, timeout=120) as resp:  # noqa: S310 - fixed https URLs
            RAW.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resp.read())
    return path.read_bytes()


def fetch_document(key: str, refresh: bool) -> tuple[bytes, str]:
    """Raw bytes and line-normalised text of a DOCUMENTS entry."""
    _, url, kind = DOCUMENTS[key]
    path = RAW / f"{key}.{kind}"
    if refresh or not path.exists():
        headers = {"User-Agent": "Mozilla/5.0 (research client)"}
        if url.startswith(SIJUT_HOST):
            # The API answers 403 without the headers its own page sends.
            headers.update({"Accept": "application/json, text/plain, */*", "Referer": SIJUT_HOST})
        req = Request(url, headers=headers)
        with urlopen(req, timeout=180) as resp:  # noqa: S310 - fixed https URLs
            RAW.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resp.read())
    if kind == "doc":
        text = subprocess.run(  # noqa: S603, S607 - fixed argv, local file
            ["catdoc", "-w", "-d", "utf-8", str(path)], check=True, capture_output=True
        ).stdout.decode("utf-8")
    elif kind == "pdf":
        text = subprocess.run(  # noqa: S603, S607 - fixed argv, local file
            ["pdftotext", "-layout", str(path), "-"], check=True, capture_output=True
        ).stdout.decode("utf-8")
    elif kind == "sijut":
        text = sijut_text(path.read_bytes())
    else:
        text = planalto_text(path)
    return path.read_bytes(), normalise_lines(text)


def normalise_lines(text: str) -> str:
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.replace("\x0c", "\n").split("\n")]
    return "\n".join(ln for ln in lines if ln)


def sijut_text(raw: bytes) -> str:
    """One line per segment of an act served by RFB's normas API, in the act's order.

    Segments flagged `omitir` (superseded wording) or `tachado` are left out, and so are
    segments without text: in the compiled view those are wording scheduled for a later date,
    which the API does not serve before that date.
    """
    doc = json.loads(raw.decode("utf-8"))
    out = []
    for seg in sorted(doc["outrosSegmentos"], key=lambda s: s["ordemSegmentoAto"]):
        if seg["omitir"] or seg["tachado"]:
            continue
        out.append(html.unescape(re.sub(r"<[^>]+>", "", seg["textoIntegra"] or "")))
    return "\n".join(out)


def document_excerpt(text: str, key: str, label: str, start: str, stop: str | None) -> dict:
    lines = text.split("\n")
    first = next((i for i, ln in enumerate(lines) if re.search(start, ln)), None)
    if first is None:
        raise KeyError(f"{key}: start {start!r} not found")
    last = (
        len(lines)
        if stop is None
        else next((i for i in range(first + 1, len(lines)) if re.search(stop, lines[i])), None)
    )
    if last is None:
        raise KeyError(f"{key}: stop {stop!r} not found")
    body = "\n".join(lines[first:last])
    return {
        "source": key,
        "locator": f"{DOCUMENTS[key][0]}, {label}",
        "text": body,
        "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
    }


def cclasstrib_excerpt() -> dict:
    table = json.loads(CCLASSTRIB_TABLE.read_text("utf-8"))
    rows = ["cClassTrib | CST | situação tributária | descrição | redução máxima (%)"]
    for code, row in sorted(table["cclasstrib_ibscbs"].items()):
        desc = re.sub(r"\s+", " ", row["descricao"]).strip()
        rows.append(
            f"{code} | {row['cst']} | {row['cst_desc']} | {desc} | {row['max_reduction_pct']}"
        )
    body = "\n".join(rows)
    return {
        "source": "rfb_cclasstrib",
        "locator": "Tabela cClassTrib IBS/CBS (base da calculadora RFB, "
        f"sha256 {table['source_db_sha256'][:12]})",
        "text": body,
        "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
    }


def parts_of(body: str) -> list[tuple[str, str]]:
    """Split an article into (label, text): caput first, then each paragraph."""
    out: list[tuple[str, list[str]]] = [("caput", [])]
    for line in body.split("\n"):
        m = _PARA.match(line)
        if m:
            label = "pu" if m.group(4) else "§" + m.group(1)
            letter = m.group(2) or m.group(3)
            out.append((label + (f"-{letter}" if letter else ""), [line]))
        else:
            out[-1][1].append(line)
    return [(label, "\n".join(lines)) for label, lines in out]


def article_body(text: str, source: str, art: str) -> str:
    """`N` = article N; `adct:N` = first quoted article N; `M>N` = quoted article N inside M."""
    want_quoted = art.startswith(ADCT + ":") or ">" in art
    label = art.split(":")[-1].split(">")[-1]
    after = 0
    if ">" in art:
        host = art.split(">")[0]
        after = next(s for found, s, _ in articles(text) if found == host and text[s] not in '"“')
    for found, start, end in articles(text):
        quoted = text[start] in '"“'
        if found == label and quoted == want_quoted and start >= after:
            body = text[start:end].strip().strip('"“”')
            # The last article of a law runs into the signature block and the annexes.
            signed = re.search(r"^Brasília, \d", body, re.MULTILINE)
            if signed:
                body = body[: signed.start()].strip()
            # An article that closes a chapter drags the next heading along; drop it.
            lines = body.split("\n")
            while (
                lines
                and re.match(
                    r"^(Seção|Subseção|CAPÍTULO|Capítulo|TÍTULO|Título|LIVRO|Livro)\b", lines[-1]
                )
                or (
                    lines
                    and len(lines) > 1
                    and lines[-1].startswith(("Da ", "Do ", "Das ", "Dos ", "Disposições"))
                )
            ):
                lines.pop()
            return "\n".join(lines)
    raise KeyError(f"{source}: article {art} not found")


def annex_body(text: str, source: str, roman: str) -> str:
    pat = r"^ANEXO %s\b[^\n]*"
    start = re.search(pat % roman, text, re.MULTILINE)
    if start is None:
        raise KeyError(f"{source}: annex {roman} not found")
    nxt = _ROMAN[_ROMAN.index(roman) + 1]
    end = re.compile(pat % nxt, re.MULTILINE).search(text, start.end())
    body = text[start.start() : end.start() if end else len(text)]
    # LC 123 keeps superseded annex tables after the one in force, under a lowercase marker.
    old = re.search(r"^\(vigência: ", body, re.MULTILINE)
    return (body[: old.start()] if old else body).strip()


def excerpt(texts: dict[str, str], source: str, art: str, parts: list[str] | None) -> dict:
    text = texts[source]
    if art.startswith("anexo:"):
        body = annex_body(text, source, art.split(":")[1])
        locator = f"{SOURCES[source][0]}, Anexo {art.split(':')[1]}"
    else:
        body = article_body(text, source, art)
        label = art.split(":")[-1]
        if ">" in art:
            host, label = art.split(">")
            locator = (
                f"{AMENDED_BY[source, host]}, art. {label}, na redação dada pela "
                f"{SOURCES[source][0]}, art. {host}"
            )
        else:
            locator = f"{'ADCT' if art.startswith(ADCT) else SOURCES[source][0]}, art. {label}"
        if art.startswith(ADCT):
            locator += f" (redação da {SOURCES[source][0]})"
        if parts is not None:
            got = parts_of(body)
            have = {lbl for lbl, _ in got}
            absent = [p for p in parts if p not in have]
            if absent:
                raise KeyError(f"{source} art. {art}: parts not found {absent}")
            body = "\n".join(txt for lbl, txt in got if lbl in parts)
            locator += " (" + ", ".join(parts) + ")"
    if not body.strip():
        raise ValueError(f"{source} {art}: empty excerpt")
    return {
        "source": source,
        "locator": locator,
        "text": body,
        "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
    }


def source_record(
    key: str, name: str, url: str, raw: bytes, previous: dict, pinned: dict, today: str = ""
) -> dict:
    """The `sources` row for one fetch.

    A Planalto page carries a per-request F5 token, so a second fetch of an unchanged page has a
    new SHA-256. When the bytes without the F5 element are the ones
    data/manifests/planalto_source_hashes.json pins, the row of the earlier fetch is kept: the
    page did not change, and a rebuild does not move corpus.json. Any other difference is a new
    fetch with a new date, and the manifest has to be written again.
    """
    digest = hashlib.sha256(raw).hexdigest()
    before = previous.get(key)
    if before and before["sha256"] == digest:
        return before
    pin = pinned.get(key)
    if before and pin and pin["raw"]["sha256"] == before["sha256"]:
        if page_hashes(raw)["token_stripped"] == pin["token_stripped"]:
            return before
    return {
        "name": name,
        "url": url,
        "sha256": digest,
        "bytes": len(raw),
        "fetched_on": today or date.today().isoformat(),
    }


def _sibling(name: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def archived_texts() -> tuple[dict[str, str], dict[str, str]]:
    """(statute texts, document texts) read from the two committed archives.

    A Planalto page is taken only when its bytes are the ones the archive index records, which
    are the bytes the manifest pins as `token_stripped`. The text hash of the manifest is not
    compared here: it is what a parser change moves.
    """
    index = json.loads((ROOT / "data/manifests/planalto_archive.json").read_text("utf-8"))["pages"]

    def page(key: str) -> bytes:
        row = index[f"corpus/{key}"]
        data = lzma.decompress((ROOT / row["path"]).read_bytes(), format=lzma.FORMAT_XZ)
        got = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        if got != row["page"] or got != pinned_sources()[key]["token_stripped"]:
            raise SystemExit(f"{key}: the archived page is not the one its index and manifest pin")
        return data

    texts = {key: text_in_force(page(key)) for key in SOURCES}
    archive = _sibling("source_archive")
    contents, problems = archive.read_archive()
    if problems:
        raise SystemExit("data/source_archive: " + "; ".join(problems))
    doc_texts = archive.document_texts(contents)
    for key, (_, _, kind) in DOCUMENTS.items():
        if kind == "htm":
            doc_texts[key] = normalise_lines(text_in_force(page(key)))
    missing = [key for key in DOCUMENTS if key not in doc_texts]
    if missing:
        raise SystemExit(f"not archived: {missing}")
    return texts, doc_texts


def pinned_sources() -> dict:
    return json.loads(PINNED.read_text("utf-8"))["sources"] if PINNED.exists() else {}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--refresh", action="store_true", help="Fetch the pages again.")
    mode.add_argument(
        "--from-archive",
        action="store_true",
        help="Build from data/planalto_archive and data/source_archive; no fetch, no cache.",
    )
    ap.add_argument("--out", type=Path, default=CORPUS)
    args = ap.parse_args()

    sources, texts = {}, {}
    # Rows of earlier fetches come from the file being rewritten, else from the committed corpus,
    # so a build to another path is comparable with the committed one.
    before = args.out if args.out.exists() else CORPUS
    previous = json.loads(before.read_text("utf-8"))["sources"] if before.exists() else {}
    pinned = pinned_sources()
    if args.from_archive:
        expected = [*SOURCES, *DOCUMENTS]
        if list(previous) != expected:
            raise SystemExit(f"sources of {before}: {list(previous)}, expected {expected}")
        sources = previous
        texts, doc_texts = archived_texts()
    else:
        for key, (name, url) in SOURCES.items():
            raw = fetch(key, args.refresh)
            sources[key] = source_record(key, name, url, raw, previous, pinned)
            texts[key] = planalto_text(RAW / f"{key}.htm")
        doc_texts = {}
        for key, (name, url, _kind) in DOCUMENTS.items():
            raw, doc_texts[key] = fetch_document(key, args.refresh)
            sources[key] = source_record(key, name, url, raw, previous, pinned)
    excerpts = {rule: [excerpt(texts, *loc) for loc in locs] for rule, locs in LOCATORS.items()}
    for rule, locs in DOC_LOCATORS.items():
        # A rule may have statute excerpts already; the documents follow them.
        excerpts[rule] = excerpts.get(rule, []) + [
            document_excerpt(doc_texts[k], k, *rest) for k, *rest in locs
        ]
    excerpts["NT2025_002_CST_CCLASSTRIB"] = [cclasstrib_excerpt()]
    corpus = {
        "sources": sources,
        "excerpts": excerpts,
        "family_extras": {
            fam: [excerpt(texts, *loc) for loc in locs] for fam, locs in FAMILY_EXTRAS.items()
        },
        "missing": MISSING,
    }
    args.out.write_text(json.dumps(corpus, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sizes = {r: sum(len(e["text"]) for e in ex) for r, ex in corpus["excerpts"].items()}
    print(json.dumps({"rules": len(sizes), "chars": sizes, "missing": sorted(MISSING)}, indent=1))


if __name__ == "__main__":
    main()
