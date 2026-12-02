"""Simples Nacional annexes in force from 2027, read from a file built out of the statute corpus.

`data/tables/simples_annexes_2027.json` is written by `scripts/build_simples_annexes.py` from
Resolução CGSN 196/2026 art. 3º and compared there with LC 214/2025 Anexos XVIII to XXII. Where
the two official copies print a different figure for a bracket, no table is returned for it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from contabench.rules.tables import SimplesBand

ANNEXES_PATH = Path(__file__).resolve().parents[3] / "data" / "tables" / "simples_annexes_2027.json"
ANNEXES_FROM = date(2027, 1, 1)


@dataclass(frozen=True)
class DatedAnnex:
    bands: tuple[SimplesBand, ...]
    iss_cap: Decimal | None
    disputed_faixas: frozenset[int]


@lru_cache(maxsize=1)
def _load() -> dict:
    return json.loads(ANNEXES_PATH.read_text(encoding="utf-8"))


def _table(tables: list[dict], year: int) -> dict:
    """The table whose heading starts latest at or before `year`.

    The end year in a heading is not used: the two copies differ on it for some tables (listed
    in the file), and no table starts later than the one picked.
    """
    return max((t for t in tables if t["from_year"] <= year), key=lambda t: t["from_year"])


@lru_cache(maxsize=64)
def dated_annex(annex: str, year: int) -> DatedAnnex:
    if year < ANNEXES_FROM.year:
        raise ValueError("the annexes of 2027 do not apply before 2027")
    data = _load()
    bands = _table(data["annexes"][annex]["bands"], year)
    shares = _table(data["annexes"][annex]["shares"], year)
    disputed = frozenset(
        d["faixa"]
        for d in data["disagreements"]
        if d["annex"] == annex
        and d["faixa"] > 0
        and d["from_year"] == (bands if d["table"] == "bands" else shares)["from_year"]
    )
    out = tuple(
        SimplesBand(
            faixa,
            Decimal(row["upper_rbt12"]),
            Decimal(row["aliq_nom"]),
            Decimal(row["pd"]),
            {tax: Decimal(v) for tax, v in share.items() if Decimal(v) != 0},
        )
        for faixa, (row, share) in enumerate(
            zip(bands["rows"], shares["rows"], strict=True), start=1
        )
    )
    cap = Decimal(shares["iss_cap"]) if shares["iss_cap"] is not None else None
    return DatedAnnex(out, cap, disputed)
