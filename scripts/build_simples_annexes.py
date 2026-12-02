#!/usr/bin/env python3
"""Build data/tables/simples_annexes_2027.json from the statute corpus. Nothing here is typed.

The Simples Nacional annexes in force from 2027 exist in two official copies, both excerpts of
data/statutes/corpus.json: LC 214/2025 Anexos XVIII to XXII (art. 519) and Resolução CGSN
196/2026 art. 3º. Both are parsed with the same code. The tables written are the CGSN copy; every
cell where the law's copy differs or is absent is listed under `disagreements`, and the engine
refuses the bracket it belongs to (src/contabench/rules/simples_annexes.py).
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "statutes" / "corpus.json"
OUT = ROOT / "data" / "tables" / "simples_annexes_2027.json"
ANNEXES = ("I", "II", "III", "IV", "V")
_VIG = re.compile(r"\(Vigência: 1º/1/(\d{4})(?: (?:a|até) 31/12/(\d{4}))?\)")
_BAND = re.compile(
    r"(\d)[ªa] Faixa (?:Até|De [\d.]+,\d\d a) ([\d.]+,\d\d) (\d+,\d+)% ([\d.]+,\d\d|[-_–])(?= |$)"
)
_TAX = r"(?:IRPJ|CSLL|CBS|CPP|IPI|ICMS|ISS|IBS)"
_HEAD = re.compile(rf"({_TAX}(?: (?:{_TAX}|\(\*\)))+) 1[ªa] Faixa")
_CELL = r"(?:\d+,\d+%|[-_–])(?: \(\*\))?"
_CAP = re.compile(r"máximo devido ao ISS será de (\d+(?:,\d+)?)%")


def _dec(cell: str) -> str:
    """A printed figure as a decimal string; a dash is zero. Percentages become fractions."""
    cell = cell.replace("(*)", "").strip()
    if cell in "-_–":
        return "0"
    pct = cell.endswith("%")
    digits = cell.rstrip("%").replace(".", "").replace(",", "")
    places = len(cell.rstrip("%").split(",")[1]) if "," in cell else 0
    places += 2 if pct else 0
    digits = digits.rjust(places + 1, "0")
    return (digits[:-places] + "." + digits[-places:]) if places else digits


def parse_annex(text: str) -> dict:
    """Band tables and share tables of one annex, each with the years its heading states."""
    flat = " ".join(text.split())
    marks = list(_VIG.finditer(flat))
    bands, shares = [], []
    for k, m in enumerate(marks):
        chunk = flat[m.end() : marks[k + 1].start() if k + 1 < len(marks) else len(flat)]
        period = {"from_year": int(m.group(1)), "to_year": int(m.group(2)) if m.group(2) else None}
        rows = _BAND.findall(chunk)
        if rows:
            if [r[0] for r in rows] != list("123456"):
                raise ValueError(f"band rows {rows}")
            bands.append(
                {
                    **period,
                    "rows": [
                        {"upper_rbt12": _dec(u), "aliq_nom": _dec(a + "%"), "pd": _dec(p)}
                        for _, u, a, p in rows
                    ],
                }
            )
        head = _HEAD.search(chunk)
        if head:
            names = [n for n in head.group(1).split() if n != "(*)"]
            # The law's copy leaves the last cells of the 6th bracket empty where the CGSN copy
            # prints a dash; a row shorter than the heading is padded with zeros on the right.
            got = re.findall(rf"(\d)[ªa] Faixa ((?:{_CELL} ?){{1,{len(names)}}})(?= |$)", chunk)
            if [g[0] for g in got[:6]] != list("123456"):
                raise ValueError(f"share rows {got}")
            cap = _CAP.search(chunk)
            shares.append(
                {
                    **period,
                    "iss_cap": _dec(cap.group(1) + "%") if cap else None,
                    "rows": [
                        dict(
                            zip(
                                names,
                                (
                                    [_dec(c) for c in re.findall(r"\d+,\d+%|[-_–]", cells)]
                                    + ["0"] * len(names)
                                )[: len(names)],
                                strict=True,
                            )
                        )
                        for _, cells in got[:6]
                    ],
                }
            )
    if not bands or not shares:
        raise ValueError("no table found")
    return {"bands": bands, "shares": shares}


def _cells(parsed: dict) -> dict[tuple, str]:
    out: dict[tuple, str] = {}
    for kind in ("bands", "shares"):
        for table in parsed[kind]:
            key = (kind, table["from_year"])
            out[(*key, 0, "to_year")] = str(table["to_year"])
            if kind == "shares":
                out[(*key, 0, "iss_cap")] = str(table["iss_cap"])
            for faixa, row in enumerate(table["rows"], start=1):
                for field, value in row.items():
                    out[(*key, faixa, field)] = value
    return out


def build() -> dict:
    corpus = json.loads(CORPUS.read_text("utf-8"))
    law = corpus["excerpts"]["LC214_ART519_SIMPLES_ANNEXES_2027"][1:]
    cgsn = corpus["excerpts"]["CGSN196_ANEXOS_2027"][1:]
    annexes, disagreements = {}, []
    for roman, a, b in zip(ANNEXES, law, cgsn, strict=True):
        annexes[roman] = parse_annex(b["text"])
        mine, theirs = _cells(annexes[roman]), _cells(parse_annex(a["text"]))
        for key in sorted(set(mine) | set(theirs), key=str):
            if mine.get(key) != theirs.get(key):
                kind, year, faixa, field = key
                disagreements.append(
                    {
                        "annex": roman,
                        "table": kind,
                        "from_year": year,
                        "faixa": faixa,
                        "field": field,
                        "cgsn196": mine.get(key),
                        "lc214": theirs.get(key),
                    }
                )
    return {
        "built_by": "scripts/build_simples_annexes.py",
        "tables_from": {r: b["sha256"] for r, b in zip(ANNEXES, cgsn, strict=True)},
        "compared_with": {r: a["sha256"] for r, a in zip(ANNEXES, law, strict=True)},
        "annexes": annexes,
        "disagreements": disagreements,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--check", action="store_true", help="Fail if the file on disk differs.")
    args = ap.parse_args()
    body = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if args.check:
        if args.out.read_text("utf-8") != body:
            raise SystemExit(f"{args.out} is stale; run scripts/build_simples_annexes.py")
        return
    args.out.write_text(body, encoding="utf-8")
    built = json.loads(body)
    print(json.dumps({"disagreements": len(built["disagreements"])}))


if __name__ == "__main__":
    main()
