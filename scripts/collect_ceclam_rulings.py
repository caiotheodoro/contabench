#!/usr/bin/env python3
"""Collect real NCM classification rulings from RFB's Ceclam compendium (T1-Real source).

Source: "Compêndio de Ementas do Centro de Classificação Fiscal de Mercadorias (Ceclam)", one PDF
published on gov.br/receitafederal (official acts, public domain under Lei 9.610/1998 art. 8, IV).
Each entry gives the NCM code, the description of the goods (ementa), the ruling number with its
year, and the deciding panel. The PDF is cached in data/cosit/raw/ (not committed); its SHA-256
goes in the manifest. Needs `pdftotext` (poppler) on PATH.

The compendium carries the ruling year, not the publication date, and no RGI citations, so
`contamination_tag` is assigned by year: rulings numbered in or after `--post-cutoff-year` are
`post_cutoff_real`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
URL = (
    "https://www.gov.br/receitafederal/pt-br/assuntos/aduana-e-comercio-exterior/"
    "classificacao-fiscal-de-mercadorias/compedio-ceclam.pdf"
)
RAW = ROOT / "data" / "cosit" / "raw" / "compendio-ceclam.pdf"

_START = re.compile(r"^(\d{4}\.\d{2}\.\d{2})\s+(.*?)\s{2,}(S[CD])\s+([\d.]+)/(\d{4})\s*$")
_PANEL = re.compile(r"^(.*?)\s{2,}(\dª Turma|Comitê|Ceclam|Cosit|Coana|Diana\S*)\s*$")
_PANEL_ONLY = re.compile(r"^\s*(\dª Turma|Comitê|Ceclam|Cosit|Coana|Diana\S*)\s*$")
_HEADER = re.compile(
    r"^\s*(COMPÊNDIO DE EMENTAS|Atualizado até .*|Código\s+SC/SD|Ementa|SC/SD\s+Equipe|\d+)\s*$"
    r"|^\s*COMPÊNDIO DE EMENTAS DO CENTRO"
)


def fetch(refresh: bool) -> bytes:
    if refresh or not RAW.exists():
        req = Request(URL, headers={"User-Agent": "Mozilla/5.0 (research client)"})
        with urlopen(req, timeout=300) as resp:  # noqa: S310 - fixed https URL
            RAW.parent.mkdir(parents=True, exist_ok=True)
            RAW.write_bytes(resp.read())
    return RAW.read_bytes()


def parse(text: str) -> tuple[list[dict], Counter]:
    """Rows of the two-column layout -> one record per ruling. Counts what it could not place."""
    records: list[dict] = []
    stats: Counter = Counter()
    current: dict | None = None
    for raw_line in text.replace("\x0c", "\n").split("\n"):
        line = raw_line.rstrip()
        if not line.strip() or _HEADER.match(line):
            continue
        m = _START.match(line)
        if m:
            current = {
                "ncm": m.group(1),
                "kind": m.group(3),
                "number": m.group(4),
                "year": int(m.group(5)),
                "panel": "",
                "lines": [m.group(2)],
            }
            records.append(current)
            continue
        if current is None:
            stats["lines_before_first_record"] += 1
            continue
        if re.match(r"^\d{4}\.\d{2}\.\d{2}\s", line):
            stats["code_line_without_ruling_id"] += 1
            current = None
            continue
        only = _PANEL_ONLY.match(line)
        if only:
            current["panel"] = current["panel"] or only.group(1)
            continue
        m = _PANEL.match(line)
        if m:
            current["panel"] = current["panel"] or m.group(2)
            current["lines"].append(m.group(1).strip())
        else:
            current["lines"].append(line.strip())
    return records, stats


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refresh", action="store_true", help="Download the PDF again.")
    ap.add_argument("--post-cutoff-year", type=int, default=2025)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "cosit" / "ceclam_rulings.jsonl")
    ap.add_argument(
        "--manifest", type=Path, default=ROOT / "data" / "manifests" / "ceclam_rulings.json"
    )
    args = ap.parse_args()

    raw = fetch(args.refresh)
    text = subprocess.run(  # noqa: S603, S607 - fixed argv, local file
        ["pdftotext", "-layout", str(RAW), "-"], check=True, capture_output=True
    ).stdout.decode("utf-8")
    updated = re.search(r"Atualizado até (\d{2}/\d{2}/\d{4})", text)
    records, stats = parse(text)

    rows, seen = [], set()
    for rec in records:
        ementa = re.sub(r"\s+", " ", " ".join(rec["lines"])).strip()
        ruling_id = f"{rec['kind']} {rec['number']}/{rec['year']}"
        if rec["ncm"] == "0000.00.00":
            stats["dropped_no_classification"] += 1
            continue
        if not ementa:
            stats["dropped_empty_ementa"] += 1
            continue
        key = (ruling_id, rec["ncm"], ementa)
        if key in seen:
            stats["dropped_exact_duplicate"] += 1
            continue
        seen.add(key)
        ncm_8 = rec["ncm"].replace(".", "")
        rows.append(
            {
                "ruling_id": ruling_id,
                "ruling_year": rec["year"],
                "ncm_8": ncm_8,
                "chapter": ncm_8[:2],
                "panel": rec["panel"],
                "ementa": ementa,
                "contamination_tag": "post_cutoff_real"
                if rec["year"] >= args.post_cutoff_year
                else "public_pre_cutoff",
                "sha256": hashlib.sha256(ementa.encode("utf-8")).hexdigest(),
            }
        )
    rows.sort(key=lambda r: (r["ncm_8"], r["ruling_year"], r["ruling_id"], r["sha256"]))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    by_year = Counter(r["ruling_year"] for r in rows)
    previous = json.loads(args.manifest.read_text("utf-8")) if args.manifest.exists() else {}
    digest = hashlib.sha256(raw).hexdigest()
    manifest = {
        "source_url": URL,
        "source_sha256": digest,
        "source_bytes": len(raw),
        "source_updated_until": updated.group(1) if updated else None,
        "fetched_on": previous.get("fetched_on")
        if previous.get("source_sha256") == digest
        else date.today().isoformat(),
        "post_cutoff_year": args.post_cutoff_year,
        "n_records": len(rows),
        "n_post_cutoff_real": sum(r["contamination_tag"] == "post_cutoff_real" for r in rows),
        "n_without_panel": sum(not r["panel"] for r in rows),
        "n_chapters": len({r["chapter"] for r in rows}),
        "by_year": {str(y): by_year[y] for y in sorted(by_year)},
        "parse_stats": dict(sorted(stats.items())),
        "out": str(args.out.relative_to(ROOT)),
        "out_sha256": hashlib.sha256(args.out.read_bytes()).hexdigest(),
    }
    args.manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
