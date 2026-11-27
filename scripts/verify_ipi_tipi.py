#!/usr/bin/env python3
"""Compare the IPI rate of every NCM in the benchmark with RFB's compiled TIPI spreadsheet.

Source: "tipi.xlsx" on gov.br/receitafederal (the TIPI of Decreto 11.158/2022 with later changes
applied; official act, public domain under Lei 9.610/1998 art. 8, IV). The file is cached in
data/tipi/raw/ (not committed); its SHA-256 and its own list of updates go in the manifest.
Only the base row of each code is compared, not its "Ex" exceptions. "NT" (not taxed) counts as 0.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from contabench.rules.tables import NCM_CLIFF_TABLE  # noqa: E402

URL = (
    "https://www.gov.br/receitafederal/pt-br/acesso-a-informacao/legislacao/"
    "documentos-e-arquivos/tipi.xlsx"
)
RAW = ROOT / "data" / "tipi" / "raw" / "tipi.xlsx"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
# Codes whose benchmark rate is knowingly not the TIPI rate, with the reason.
ASSUMED: dict[str, str] = {
    "24022000": (
        "TIPI gives 300% for cigarettes, charged on a base fixed by separate legislation; T1 "
        "applies a rate to the invoiced value, so the benchmark rate is a stated assumption."
    ),
}


def fetch(refresh: bool) -> bytes:
    if refresh or not RAW.exists():
        req = Request(URL, headers={"User-Agent": "Mozilla/5.0 (research client)"})
        with urlopen(req, timeout=300) as resp:  # noqa: S310 - fixed https URL
            RAW.parent.mkdir(parents=True, exist_ok=True)
            RAW.write_bytes(resp.read())
    return RAW.read_bytes()


def rows() -> list[list[str]]:
    """Every row of the first sheet as strings (stdlib only: the file is a zip of XML)."""
    with zipfile.ZipFile(RAW) as z:
        shared = [
            "".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t"))
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS)  # noqa: S314
        ]
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))  # noqa: S314
    out = []
    for row in sheet.iter(f"{{{NS['m']}}}row"):
        cells = []
        for c in row.findall("m:c", NS):
            v = c.find("m:v", NS)
            text = "" if v is None else (shared[int(v.text)] if c.get("t") == "s" else v.text)
            cells.append((text or "").strip())
        out.append(cells)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refresh", action="store_true", help="Download the spreadsheet again.")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "manifests" / "tipi_ipi_check.json")
    args = ap.parse_args()

    raw = fetch(args.refresh)
    table = rows()
    updates = next((r[0] for r in table if r and r[0].startswith("Atualizações:")), "")
    base: dict[str, str] = {}
    for r in table:
        if len(r) >= 4 and re.fullmatch(r"\d{4}\.\d{2}\.\d{2}", r[0]) and not r[1]:
            base.setdefault(r[0].replace(".", ""), r[3])

    codes = []
    for ncm, prof in sorted(NCM_CLIFF_TABLE.items()):
        cell = base.get(ncm)
        if cell is None:
            tipi = None
        elif cell == "NT":
            tipi = Decimal("0")
        else:
            tipi = (Decimal(cell).quantize(Decimal("0.0001")) / 100).normalize()
        codes.append(
            {
                "ncm_8": ncm,
                "tipi_cell": cell,
                "tipi_rate": None if tipi is None else str(tipi + 0),
                "benchmark_rate": str(prof.ipi_rate),
                "match": tipi is not None and tipi == prof.ipi_rate,
                "assumed": ASSUMED.get(ncm),
            }
        )
    manifest = {
        "source_url": URL,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source_bytes": len(raw),
        "source_last_update_listed": [u for u in updates.split("\n") if u.strip()][-1:],
        "n_codes": len(codes),
        "n_match": sum(c["match"] for c in codes),
        "n_assumed": sum(bool(c["assumed"]) for c in codes),
        "n_unexplained": sum(not c["match"] and not c["assumed"] for c in codes),
        "codes": codes,
    }
    args.out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in manifest.items() if k != "codes"}, indent=2))
    for c in codes:
        if not c["match"]:
            print("differs:", c["ncm_8"], c["tipi_cell"], "vs", c["benchmark_rate"])


if __name__ == "__main__":
    main()
