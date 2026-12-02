#!/usr/bin/env python3
"""Audit every PIS/COFINS CST the T2 engine can emit against what RFB publishes today (ISSUES 7).

Writes data/manifests/cst_pis_cofins_audit.json. For each branch of step 4 of
`evaluate_fiscal_coding` it records the lines of the official documents that bear on it, found
by regular expression in the downloaded file and copied as they are, and how many generated
`dev` and `val_cal` items take the branch. The verdict of each branch is written here by hand and
is the only part that is a judgement; a pattern that stops matching fails the run. Raw files are
cached in data/statutes/raw/ (not committed) under the names below; their SHA-256 is recorded.
Needs `pdftotext` and `catdoc` on PATH. No model call. `test_frozen` is not generated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from statute_text import planalto_text  # noqa: E402

from contabench.generators.suite import generate_full_split  # noqa: E402
from contabench.rules.fiscal_coding import LEI13097_COLD_BEVERAGE_NCMS  # noqa: E402
from contabench.rules.tables import NCM_CLIFF_TABLE  # noqa: E402

RAW = ROOT / "data" / "statutes" / "raw"
OUT = ROOT / "data" / "manifests" / "cst_pis_cofins_audit.json"
SPED = "http://sped.rfb.gov.br/arquivo/download/"
PLANALTO = "https://www.planalto.gov.br/ccivil_03/"
# key -> (name as the publisher titles it, url, file kind)
SOURCES: dict[str, tuple[str, str, str]] = {
    "efd_contrib_pr": ("RFB, Perguntas e Respostas EFD-Contribuições", SPED + "3024", "pdf"),
    "efd_guia_1_35": ("RFB, Guia Prático da EFD-Contribuições, versão 1.35", SPED + "5836", "pdf"),
    "efd_tab433": ("RFB, Tabela 4.3.3 (CST-PIS)", SPED + "1629", "doc"),
    "efd_tab4310": ("RFB, Tabela 4.3.10 (CST 02 e 04)", SPED + "1638", "doc"),
    "efd_tab4312": ("RFB, Tabela 4.3.12 (CST 05)", SPED + "1642", "doc"),
    "efd_tab4313": ("RFB, Tabela 4.3.13 (CST 06)", SPED + "1643", "doc"),
    "efd_tab4315": ("RFB, Tabela 4.3.15 (CST 08)", SPED + "1651", "doc"),
    "efd_nt005_2015": ("RFB, Nota Técnica EFD-Contribuições 005/2015", SPED + "1842", "doc"),
    "efd_nt011_2026": ("RFB, Nota Técnica EFD-Contribuições 011/2026", SPED + "8016", "pdf"),
    "efd_nt012_2026": ("RFB, Nota Técnica EFD-Contribuições 012/2026", SPED + "8126", "pdf"),
    "l13097": ("Lei 13.097/2015", PLANALTO + "_ato2015-2018/2015/lei/l13097.htm", "htm"),
}
CONFIRMED = "confirmed_by_current_official_source"
CORRECTED = "corrected_from_current_official_source"
QUESTION = "not_settled_by_an_official_source_professional_question"
# branch -> (gold code, verdict, question ids in docs/CST_PIS_COFINS_REVIEW.md, note,
#            [(source, pattern of the line copied)])
BRANCHES: dict[str, tuple[str, str, list[str], str, list[tuple[str, str]]]] = {
    "extinct_from_2027": (
        "NA_EXTINCT",
        CONFIRMED,
        [],
        "A benchmark marker, not a CST. The technical note says the contributions end for new "
        "taxable events in January 2027.",
        [("efd_nt011_2026", r"de PIS e COFINS a partir de janeiro de 2027")],
    ),
    "export": (
        "08",
        CONFIRMED,
        [],
        "Direct export; the items do not model a sale to a trading company.",
        [
            ("efd_tab4315", r"^401\s+Exportação de mercadorias para o exterior"),
            ("efd_contrib_pr", r"^específico de exportação: CST 08$"),
        ],
    ),
    "cold_beverage_retailer_not_simples": (
        "06",
        CORRECTED,
        [],
        "Was 04. The single-phase regime of cold beverages ended on 2015-05-01.",
        [
            ("l13097", r"^Art\. 28\. Ficam reduzidas a 0 \(zero\)"),
            ("efd_tab4313", r"^918\s+Receita decorrente da venda de bebidas frias"),
            ("efd_nt005_2015", r"^8\. Ficam reduzidas a 0 \(zero\)"),
        ],
    ),
    "cold_beverage_other_reseller_not_simples": (
        "02",
        CORRECTED,
        ["Q1"],
        "Was 04. The note's example is a manufacturer or wholesaler and uses 02; the items' "
        "`issuer_is_retailer` false is read as a wholesaler.",
        [
            ("l13097", r"^Art\. 25\. As alíquotas das contribuições incidentes sobre a receita"),
            ("efd_nt005_2015", r"^6\. Como regra geral de tributação, devem as pessoas jurídicas"),
            (
                "efd_nt005_2015",
                r"^Considerando que determinada empresa fabricante \(ou atacadista\)",
            ),
            ("efd_nt005_2015", r"^02\s+CST\s+02\s+02$"),
        ],
    ),
    "cold_beverage_simples": (
        "04",
        QUESTION,
        ["Q2"],
        "Gold unchanged. RFB's Q&A lists cold beverages under 04 for a Simples reseller; the "
        "statute excludes Simples from the art. 25 rates and gives a Simples retailer the zero "
        "rate. The two do not agree and no document gives the code.",
        [
            ("efd_contrib_pr", r"^- Tributadas no regime monofásico \(Revenda de Combustíveis"),
            ("l13097", r"^§ 2º As alíquotas de que tratam o caput e o § 1º aplicam-se inclusive"),
            ("l13097", r"^§ 2º O disposto no inciso II do § 1º aplica-se inclusive às pessoas"),
        ],
    ),
    "single_phase_resale": (
        "04",
        CONFIRMED,
        ["Q4"],
        "Medicines, perfumery, gasoline and cars, any issuer regime. The table lists the "
        "headings; whether each 8-digit code and each seller is inside the regime is Q4.",
        [
            ("efd_tab433", r"^04\s+Operação Tributável Monofásica"),
            ("efd_contrib_pr", r"^- Tributadas no regime monofásico \(Revenda de Combustíveis"),
            ("efd_tab4310", r"^101\s+Gasolinas, Exceto Gasolina de Aviação\s+2710\.12\.59"),
            ("efd_tab4310", r"^30\.01, 30\.03 \(exceto no código 3003\.90\.56\), 30\.04"),
            ("efd_tab4310", r"^33\.03 a 33\.07;"),
            ("efd_tab4310", r"87\.01, 87\.02, 87\.03, 87\.04, 87\.05, 87\.06 e 8716\.20\.00"),
        ],
    ),
    "cigarette_resale": (
        "05",
        CONFIRMED,
        ["Q5"],
        "The Q&A and the Guia Prático both give 05 with a zero base. Both quote the decree on "
        "retailers; a wholesaler is Q5.",
        [
            ("efd_tab4312", r"^101\s+Cigarros, de fumo \(tabaco\)"),
            ("efd_contrib_pr", r"^- CST PIS ou CST COFINS: informar o valor 05$"),
            ("efd_guia_1_35", r"^- No campo CST PIS ou CST COFINS: informar o valor 05$"),
        ],
    ),
    "simples_ordinary_goods": (
        "49",
        CONFIRMED,
        ["Q6"],
        "The Q&A file RFB serves today was written in December 2022 and keeps the answer of the "
        "2014 edition. The NF-e portal answer that gave 99 (D015) was not reached in this audit.",
        [
            (
                "efd_contrib_pr",
                r"^- Vendas tributadas no regime do Simples Nacional \(Recolhimento",
            ),
            ("efd_tab433", r"^49\s+Outras Operações de Saída"),
        ],
    ),
    "simples_zero_rate_goods": (
        "49",
        QUESTION,
        ["Q7"],
        "This repository's reading of LC 123/2006 art. 24 § 1º; the Q&A does not treat a "
        "zero-rate product sold by a Simples issuer.",
        [("efd_contrib_pr", r"^- Vendas tributadas no regime do Simples Nacional \(Recolhimento")],
    ),
    "zero_rate_goods": (
        "06",
        CONFIRMED,
        ["Q8"],
        "Rice, beans, milk powder, beef and fertiliser are in the table. From 2026-04-01 the "
        "technical note changes how a zero rate is recorded; no T2 item is dated 2026.",
        [
            ("efd_tab433", r"^06\s+Operação Tributável a Alíquota Zero"),
            ("efd_tab4313", r"^101\s+Adubos ou fertilizantes classificados no Capítulo 31"),
            ("efd_tab4313", r"^105\s+Legumes de vagem, secos, em grão"),
            ("efd_tab4313", r"^110\s+Leite fluido pasteurizado"),
            ("efd_tab4313", r"^a\) 02\.01, 02\.02,"),
            ("efd_nt012_2026", r"benefício a partir de 01/04/2026\.$"),
        ],
    ),
    "basic_rate_goods": (
        "01",
        CONFIRMED,
        ["Q9"],
        "Computers, smartphones, medical instruments and inverters. Heading 90.18 has a "
        "zero-rate entry for hospital use that the 8-digit code alone does not decide (Q9).",
        [
            ("efd_tab433", r"^01\s+Operação Tributável com Alíquota Básica"),
            ("efd_tab4313", r"^308\s+Produtos destinados ao uso em hospitais"),
        ],
    ),
}


def raw_path(key: str) -> Path:
    return RAW / f"{key}.{SOURCES[key][2]}"


def text_of(key: str, refresh: bool) -> str:
    path, kind = raw_path(key), SOURCES[key][2]
    if refresh or not path.exists():
        req = Request(SOURCES[key][1], headers={"User-Agent": "Mozilla/5.0 (research client)"})
        with urlopen(req, timeout=180) as resp:  # noqa: S310 - fixed URLs
            RAW.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resp.read())
    if kind == "htm":
        text = planalto_text(path)
    else:
        argv = ["pdftotext", "-layout"] if kind == "pdf" else ["catdoc", "-w", "-d", "utf-8"]
        tail = [str(path), "-"] if kind == "pdf" else [str(path)]
        text = subprocess.run(  # noqa: S603 - fixed argv, local file
            argv + tail, check=True, capture_output=True
        ).stdout.decode("utf-8")
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.replace("\x0c", "\n").split("\n")]
    return "\n".join(ln for ln in lines if ln)


def pdf_created(key: str) -> str | None:
    if SOURCES[key][2] != "pdf":
        return None
    info = subprocess.run(  # noqa: S603, S607 - fixed argv, local file
        ["pdfinfo", "-isodates", str(raw_path(key))], check=True, capture_output=True
    ).stdout.decode("utf-8", errors="replace")
    found = re.search(r"^CreationDate:\s+(\S+)", info, re.MULTILINE)
    return found.group(1) if found else None


def branch_of(facts: dict, as_of: date) -> str:
    """The branch of step 4 an item takes; mirrors `evaluate_fiscal_coding` and is tested."""
    regime = NCM_CLIFF_TABLE[str(facts["ncm"])].pis_cofins_regime
    simples = facts["issuer_regime"] == "simples"
    if as_of >= date(2027, 1, 1):
        return "extinct_from_2027"
    if facts.get("is_export"):
        return "export"
    if facts["ncm"] in LEI13097_COLD_BEVERAGE_NCMS:
        if simples:
            return "cold_beverage_simples"
        retailer = facts.get("issuer_is_retailer")
        return f"cold_beverage_{'retailer' if retailer else 'other_reseller'}_not_simples"
    if regime == "monofasico":
        return "single_phase_resale"
    if regime == "substituicao_tributaria":
        return "cigarette_resale"
    if simples:
        return "simples_ordinary_goods" if regime == "normal" else "simples_zero_rate_goods"
    return "zero_rate_goods" if regime == "aliquota_zero" else "basic_rate_goods"


def build(refresh: bool) -> dict:
    texts = {key: text_of(key, refresh) for key in SOURCES}
    sources = {}
    for key, (name, url, _kind) in SOURCES.items():
        raw = raw_path(key).read_bytes()
        sources[key] = {
            "name": name,
            "url": url,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            "pdf_creation_date": pdf_created(key),
        }
    counts: dict[str, Counter] = {}
    for split in ("dev", "val_cal"):
        counts[split] = Counter()
        for item in generate_full_split(split)[0]:
            if item.family == "T2_fiscal_coding":
                branch = branch_of(item.facts, item.as_of)
                assert item.ground_truth["cst_pis_cofins"] == BRANCHES[branch][0], item.task_id
                counts[split][branch] += 1
    branches = {}
    for name, (code, verdict, questions, note, wanted) in BRANCHES.items():
        evidence = []
        for key, pattern in wanted:
            line = next((ln for ln in texts[key].split("\n") if re.search(pattern, ln)), None)
            if line is None:
                raise KeyError(f"{name}: {pattern!r} not found in {key}")
            evidence.append({"source": key, "pattern": pattern, "line": line})
        branches[name] = {
            "gold_cst_pis_cofins": code,
            "verdict": verdict,
            "questions": questions,
            "note": note,
            "evidence": evidence,
            "n_items": {split: counts[split][name] for split in counts},
        }
    verdicts = Counter(b["verdict"] for b in branches.values())
    return {
        "generated_by": "scripts/audit_cst_pis_cofins.py",
        "decision": "DECISIONS.md D044",
        "scope": "T2_fiscal_coding, field cst_pis_cofins, splits dev and val_cal",
        "sources": sources,
        "branches": branches,
        "totals": {
            "n_branches": len(branches),
            "by_verdict": dict(sorted(verdicts.items())),
            "n_items_by_verdict": {
                split: {
                    v: sum(b["n_items"][split] for b in branches.values() if b["verdict"] == v)
                    for v in sorted(verdicts)
                }
                for split in counts
            },
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refresh", action="store_true", help="Download the documents again.")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    report = build(args.refresh)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report["totals"], indent=1))


if __name__ == "__main__":
    main()
