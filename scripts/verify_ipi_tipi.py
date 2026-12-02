#!/usr/bin/env python3
"""Build the dated TIPI rows of every NCM in the benchmark and check the NCM table against them.

Writes two files:

- `data/tipi/tipi_rates.json`: for each code, its base row and its "Ex" rows from RFB's compiled
  TIPI spreadsheet, the rows Decreto 12.549/2025 puts in their place, the period each row is taken
  for, and the excerpts of Lei 12.546/2011 that set the cigarette regime. The package reads this
  file (`src/contabench/rules/tipi.py`); T1 takes its IPI rate from it.
- `data/manifests/tipi_ipi_check.json`: the `ipi_rate` of each `NcmTaxProfile` against the base
  row in force on the T1 legacy date.

Sources (official acts, public domain under Lei 9.610/1998 art. 8, IV), cached in `data/tipi/raw/`
and not committed; their SHA-256 go in the output:

- "tipi.xlsx" on gov.br/receitafederal: the TIPI of Decreto 11.158/2022 with later changes applied.
- Decreto 12.549/2025, Decreto 12.665/2025 and Lei 12.546/2011 on planalto.gov.br.

No rate is typed here. A percentage is read from the spreadsheet cell or from the decree's annex.
The dates typed here are `WINDOW_FROM` (the earliest date the benchmark makes a claim for) and
nothing else: the end of the window, the publication dates and the date Decreto 12.549/2025 takes
effect are parsed from the sources.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from statute_text import articles, planalto_text  # noqa: E402

from contabench.rules.tables import NCM_CLIFF_TABLE  # noqa: E402

RAW = ROOT / "data" / "tipi" / "raw"
PLANALTO = "https://www.planalto.gov.br/ccivil_03/"
SOURCES: dict[str, tuple[str, str]] = {
    "tipi_xlsx": (
        "tipi.xlsx",
        "https://www.gov.br/receitafederal/pt-br/acesso-a-informacao/legislacao/"
        "documentos-e-arquivos/tipi.xlsx",
    ),
    "decreto_12549_2025": ("D12549.htm", PLANALTO + "_ato2023-2026/2025/decreto/D12549.htm"),
    "decreto_12665_2025": ("D12665.htm", PLANALTO + "_ato2023-2026/2025/decreto/D12665.htm"),
    "lei_12546_2011": ("l12546.htm", PLANALTO + "_ato2011-2014/2011/lei/l12546.htm"),
}
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
# The earliest date a lookup is answered for: the one legacy date T1 uses. It is the start of
# what the benchmark claims, not a statement that the rows began on that day.
WINDOW_FROM = date(2025, 6, 15)
CIGARETTE_NCM = "24022000"
MONTHS = {
    m: i + 1
    for i, m in enumerate(
        "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro "
        "dezembro".split()
    )
}
_NCM = re.compile(r"\d{4}\.\d{2}\.\d{2}")
_UPDATE_DATE = re.compile(r"de (\d{1,2})º? de (\w+) de (\d{4})")


def fetch(key: str, refresh: bool) -> bytes:
    name, url = SOURCES[key]
    path = RAW / name
    if refresh or not path.exists():
        req = Request(url, headers={"User-Agent": "Mozilla/5.0 (research client)"})
        with urlopen(req, timeout=300) as resp:  # noqa: S310 - fixed https URL
            RAW.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resp.read())
    return path.read_bytes()


def source_entry(key: str, raw: bytes) -> dict:
    return {
        "url": SOURCES[key][1],
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
    }


def sheet_rows() -> list[list[str]]:
    """Every row of the first sheet as strings (stdlib only: the file is a zip of XML)."""
    with zipfile.ZipFile(RAW / SOURCES["tipi_xlsx"][0]) as z:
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


def cell_rate(cell: str) -> str:
    """A percentage cell as a fraction; "NT" (not taxed) counts as 0."""
    if cell == "NT":
        return "0"
    return str((Decimal(cell).quantize(Decimal("0.0001")) / 100).normalize() + 0)


def comma_rate(text: str) -> str:
    """A percentage as the decrees print it ("6,30") as a fraction."""
    return str((Decimal(text.replace(",", ".")) / 100).normalize() + 0)


def update_date(line: str) -> date:
    m = _UPDATE_DATE.search(line)
    if m is None:
        raise ValueError(f"no date in update line: {line!r}")
    return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))


def dou_date(text: str) -> date:
    m = re.search(r"publicado no DOU de (\d{1,2})\.(\d{1,2})\.(\d{4})", text)
    if m is None:
        raise ValueError("no DOU publication date in the page")
    return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))


def first_day_of_fourth_month_after(d: date) -> date:
    month = d.month + 4
    return date(d.year + (month - 1) // 12, (month - 1) % 12 + 1, 1)


def article_text(text: str, label: str) -> str:
    hits = [text[s:e].strip() for lab, s, e in articles(text) if lab == label]
    if not hits:
        raise ValueError(f"article {label} not found")
    return hits[0]


def decree_12549(raw_text: str) -> dict:
    """Publication date, effect date and the Annex I and NC (87-13) lines about benchmark codes."""
    lines = raw_text.split("\n")
    art8 = article_text(raw_text, "8").split("\nBrasília")[0]
    clause = "no primeiro dia do quarto mês subsequente ao de sua publicação, quanto aos demais"
    if clause not in art8:
        raise ValueError("Decreto 12.549/2025 art. 8 does not read as expected")
    published = dou_date(raw_text)
    start = lines.index("ANEXO I")
    end = lines.index("ANEXO II")
    annex1: dict[str, str] = {}
    body = lines[start:end]
    for i, ln in enumerate(body[:-1]):
        if re.fullmatch(r"\d{4}\.\d{2}\.\d{2}( Ex \d{2})?", ln):
            annex1[ln] = body[i + 1]
    nc13 = next(ln for ln in lines if ln.startswith("NC (87-13)"))
    nc13_at = lines.index(nc13)
    nc13_codes = []
    for ln in lines[nc13_at + 1 :]:
        if _NCM.fullmatch(ln):
            nc13_codes.append(ln)
        elif ln.startswith("Critério"):
            break
    return {
        "published_dou": published.isoformat(),
        "art_8": art8,
        "effects_from": first_day_of_fourth_month_after(published).isoformat(),
        "art_7": article_text(raw_text, "7"),
        "annex_i": annex1,
        "nc_87_13": nc13,
        "nc_87_13_codes": nc13_codes,
    }


def dotted(ncm: str) -> str:
    return f"{ncm[:4]}.{ncm[4:6]}.{ncm[6:]}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refresh", action="store_true", help="Download the sources again.")
    ap.add_argument("--rates", type=Path, default=ROOT / "data" / "tipi" / "tipi_rates.json")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "manifests" / "tipi_ipi_check.json")
    args = ap.parse_args()

    raw = {key: fetch(key, args.refresh) for key in SOURCES}
    table = sheet_rows()
    updates_cell = next((r[0] for r in table if r and r[0].startswith("Atualizações:")), "")
    updates = [u.strip() for u in updates_cell.split("\n")[1:] if u.strip()]
    window_to = update_date(updates[-1])
    d12549 = decree_12549(planalto_text(RAW / SOURCES["decreto_12549_2025"][0]))
    d12665_text = planalto_text(RAW / SOURCES["decreto_12665_2025"][0])
    lei = planalto_text(RAW / SOURCES["lei_12546_2011"][0])
    effects_from = date.fromisoformat(d12549["effects_from"])
    day_before = (effects_from - timedelta(days=1)).isoformat()

    # Acts the spreadsheet lists after the start of the window were applied to the rows it shows.
    # One was read here; the others are listed as unread.
    later = [u for u in updates if update_date(u) > WINDOW_FROM]
    read_later = [u for u in later if "12.665" in u]
    listed_12549 = any("12.549" in u for u in updates)

    sheet: dict[str, list[tuple[str | None, str, str]]] = {}
    for r in table:
        if len(r) >= 4 and _NCM.fullmatch(r[0]):
            m = re.fullmatch(r"(?:Ex\s*)?(\d+)", r[1]) if r[1] else None
            if r[1] and m is None:
                raise ValueError(f"unreadable Ex cell {r[1]!r} at {r[0]}")
            ex = f"{int(m.group(1)):02d}" if m else None
            sheet.setdefault(r[0].replace(".", ""), []).append((ex, r[2], r[3]))

    codes: dict[str, dict] = {}
    check = []
    for ncm, prof in sorted(NCM_CLIFF_TABLE.items()):
        found = sheet.get(ncm, [])
        replaced = dotted(ncm) in d12549["annex_i"]
        rows = [
            {
                "ex": ex,
                "description": " ".join(desc.split()),
                "tipi_cell": cell,
                "rate": cell_rate(cell),
                "from": WINDOW_FROM.isoformat(),
                "to": day_before if replaced else window_to.isoformat(),
                "source": "tipi_xlsx",
                "priced": True,
                "not_priced_reason": None,
            }
            for ex, desc, cell in found
        ]
        if replaced:
            in_nc13 = dotted(ncm) in d12549["nc_87_13_codes"]
            rows.append(
                {
                    "ex": None,
                    "description": next((d for ex, d, _ in found if ex is None), ""),
                    "tipi_cell": d12549["annex_i"][dotted(ncm)],
                    "rate": comma_rate(d12549["annex_i"][dotted(ncm)]),
                    "from": effects_from.isoformat(),
                    "to": window_to.isoformat(),
                    "source": "decreto_12549_2025",
                    "priced": not in_nc13,
                    "not_priced_reason": (
                        "NC (87-13) changes this rate by criteria of the vehicle that no item "
                        "states; Annex I does not list the Ex rows of this code, so their state "
                        "from this date is not established here."
                        if in_nc13
                        else None
                    ),
                }
            )
        excluded = None
        if ncm == CIGARETTE_NCM:
            excluded = (
                "Lei 12.546/2011 art. 14 § 2 charges the rate on a taxable value that is a "
                "percentage of the retail price (art. 15), not on the invoiced value, and art. 17 "
                "lets the maker choose a regime with a specific amount per pack of twenty. No "
                "item gives the retail price, the regime or the number of packs."
            )
            for row in rows:
                row["priced"] = False
                row["not_priced_reason"] = (
                    "cigarette regime, see t1_excluded_reason"
                    if row["ex"] is None
                    else "Lei 12.546/2011 art. 14 leaves this Ex row outside the 300% regime; "
                    "the taxable value of these cigarettes was not read, and no item describes "
                    "them."
                )
        codes[ncm] = {"t1_excluded_reason": excluded, "rows": rows}

        base = next(
            (row for row in rows if row["ex"] is None and row["source"] == "tipi_xlsx"), None
        )
        tipi_rate = None if base is None else Decimal(base["rate"])
        check.append(
            {
                "ncm_8": ncm,
                "tipi_cell": None if base is None else base["tipi_cell"],
                "tipi_rate": None if base is None else base["rate"],
                "n_ex_rows": sum(row["ex"] is not None for row in rows),
                "benchmark_rate": str(prof.ipi_rate),
                "match": tipi_rate is not None and tipi_rate == prof.ipi_rate,
                "assumed": excluded
                and (
                    "Not read by T1: the code is outside T1 and `NcmTaxProfile.ipi_rate` is read "
                    "by no generator. " + excluded
                ),
            }
        )

    rates = {
        "schema_version": 1,
        "built_by": "scripts/verify_ipi_tipi.py",
        "window": {
            "from": WINDOW_FROM.isoformat(),
            "to": window_to.isoformat(),
            "from_is": "the T1 legacy date; the earliest date a lookup is answered for",
            "to_is": "the date of the last update the spreadsheet lists",
        },
        "sources": {
            "tipi_xlsx": {
                **source_entry("tipi_xlsx", raw["tipi_xlsx"]),
                "updates_listed": updates,
                "lists_decreto_12549_2025": listed_12549,
                "updates_after_window_start": later,
                "updates_after_window_start_read": read_later,
                "updates_after_window_start_unread": [u for u in later if u not in read_later],
            },
            "decreto_12549_2025": {
                **source_entry("decreto_12549_2025", raw["decreto_12549_2025"]),
                **{k: v for k, v in d12549.items() if k not in ("annex_i", "nc_87_13_codes")},
                "annex_i_benchmark_rows": {
                    k: v
                    for k, v in d12549["annex_i"].items()
                    if k[:10].replace(".", "") in NCM_CLIFF_TABLE
                },
                "nc_87_13_benchmark_codes": [
                    c for c in d12549["nc_87_13_codes"] if c.replace(".", "") in NCM_CLIFF_TABLE
                ],
            },
            "decreto_12665_2025": {
                **source_entry("decreto_12665_2025", raw["decreto_12665_2025"]),
                "published_dou": dou_date(d12665_text).isoformat(),
                "benchmark_codes_mentioned": sorted(
                    n for n in NCM_CLIFF_TABLE if dotted(n) in d12665_text
                ),
            },
            "lei_12546_2011": {
                **source_entry("lei_12546_2011", raw["lei_12546_2011"]),
                **{f"art_{n}": article_text(lei, n) for n in ("14", "15", "17")},
            },
        },
        "codes": codes,
    }
    args.rates.write_text(json.dumps(rates, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    manifest = {
        "rates_file": "data/tipi/tipi_rates.json",
        "rates_sha256": hashlib.sha256(args.rates.read_bytes()).hexdigest(),
        "source_url": SOURCES["tipi_xlsx"][1],
        "source_sha256": hashlib.sha256(raw["tipi_xlsx"]).hexdigest(),
        "source_bytes": len(raw["tipi_xlsx"]),
        "source_last_update_listed": updates[-1:],
        "compared_on": WINDOW_FROM.isoformat(),
        "n_codes": len(check),
        "n_match": sum(c["match"] for c in check),
        "n_assumed": sum(bool(c["assumed"]) for c in check),
        "n_unexplained": sum(not c["match"] and not c["assumed"] for c in check),
        "n_codes_with_ex_rows": sum(c["n_ex_rows"] > 0 for c in check),
        "codes": check,
    }
    args.out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in manifest.items() if k != "codes"}, indent=2))
    for c in check:
        if not c["match"]:
            print("differs:", c["ncm_8"], c["tipi_cell"], "vs", c["benchmark_rate"])


if __name__ == "__main__":
    main()
