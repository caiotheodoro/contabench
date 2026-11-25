#!/usr/bin/env python3
"""Public RFB Soluções de Consulta COSIT/DIANA (NCM classification) manifest & parser scaffold.

Clean-room public source: http://normas.receita.fazenda.gov.br (Brazilian public domain).
Extracts ementa, ruling date, authoritative 8-digit NCM, and RGI citations; automatically tags
rulings published >= 2025-01-01 as `post_cutoff_real` for contamination-free T1-Real evaluation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

NCM_RE = re.compile(r"\b(\d{4}\.\d{2}\.\d{2})\b")
RGI_RE = re.compile(r"\b(RGI\s*[1-6][a-c]?|RGC\s*[1-2])\b", re.IGNORECASE)


def parse_cosit_text(
    ruling_id: str,
    ruling_date: str,
    ementa: str,
    source_url: str,
) -> dict[str, Any] | None:
    """Parse a raw public COSIT/DIANA ementa into a structured T1-Real record."""
    m = NCM_RE.search(ementa)
    if not m:
        return None
    ncm_8 = m.group(1).replace(".", "")
    rgis = sorted({r.upper().replace("  ", " ") for r in RGI_RE.findall(ementa)})
    parsed_date = date.fromisoformat(ruling_date)
    tag = "post_cutoff_real" if parsed_date >= date(2025, 1, 1) else "public_pre_cutoff"
    return {
        "ruling_id": ruling_id,
        "ruling_date": ruling_date,
        "ncm_8": ncm_8,
        "chapter": ncm_8[:2],
        "rgi_citations": rgis,
        "ementa": ementa.strip(),
        "source_url": source_url,
        "contamination_tag": tag,
        "sha256": hashlib.sha256(ementa.strip().encode("utf-8")).hexdigest(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Parse raw public COSIT/DIANA JSON into T1-Real JSONL."
    )
    parser.add_argument(
        "--input", type=Path, required=True, help="Raw scraped JSON array of COSIT rulings."
    )
    parser.add_argument("--out", type=Path, default=Path("data/cosit/rulings.jsonl"))
    args = parser.parse_args()

    raw_rows = json.loads(args.input.read_text(encoding="utf-8"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    kept = 0
    post_cutoff = 0
    with args.out.open("w", encoding="utf-8") as fh:
        for row in raw_rows:
            rec = parse_cosit_text(
                ruling_id=str(row["ruling_id"]),
                ruling_date=str(row["ruling_date"]),
                ementa=str(row["ementa"]),
                source_url=str(row.get("source_url", "http://normas.receita.fazenda.gov.br")),
            )
            if rec is None:
                continue
            kept += 1
            if rec["contamination_tag"] == "post_cutoff_real":
                post_cutoff += 1
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(
        json.dumps({"kept": kept, "post_cutoff_real": post_cutoff, "out": str(args.out)}, indent=2)
    )


if __name__ == "__main__":
    main()
