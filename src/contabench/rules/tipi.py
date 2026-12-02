"""IPI rates by code, "Ex" row and date, read from `data/tipi/tipi_rates.json`.

The file is built by `scripts/verify_ipi_tipi.py` from RFB's compiled TIPI spreadsheet and from
Decreto 12.549/2025; no rate is typed in this module. A lookup is answered only where the file
has a row for the code, the exception and the date, and the row is one this benchmark prices.
Anything else raises `TipiUnsupported`: a date outside the checked window, a car from the day
Decreto 12.549/2025 takes effect (NC (87-13) changes the rate by criteria no item states), and
cigarettes at any date (Lei 12.546/2011 arts. 14 to 17 set a base and a regime no item states).

The rate returned is the one printed on the TIPI row. It does not apply any Nota Complementar.

`NcmTaxProfile.ipi_rate` in `rules/tables.py` is not read by any generator; `tests/
test_tipi_ipi_check.py` keeps it equal to the base row on the T1 legacy date for the codes T1 uses.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from contabench.rules.tables import NCM_CLIFF_TABLE

RATES_PATH = Path(__file__).resolve().parents[3] / "data" / "tipi" / "tipi_rates.json"
# The one legacy date T1 uses. `aliquota_ipi` in a T1 prompt and `ipi_rate` in T1 gold are the
# base-row rate on this date, whatever the date of the item.
T1_LEGACY_IPI_DATE = date(2025, 6, 15)


class TipiUnsupported(ValueError):
    """The dated table has no priced row for this code, exception and date."""


@dataclass(frozen=True)
class TipiRow:
    ncm: str
    ex: str | None
    description: str
    rate: Decimal
    valid_from: date
    valid_to: date
    source: str
    priced: bool
    not_priced_reason: str | None


@lru_cache(maxsize=1)
def load_rates() -> dict:
    return json.loads(RATES_PATH.read_text("utf-8"))


def window() -> tuple[date, date]:
    """First and last date a lookup is answered for."""
    w = load_rates()["window"]
    return date.fromisoformat(w["from"]), date.fromisoformat(w["to"])


def rows(ncm: str) -> list[TipiRow]:
    """Every row the file holds for a code, base and "Ex", over all periods."""
    entry = load_rates()["codes"].get(ncm)
    if entry is None:
        raise TipiUnsupported(f"NCM {ncm} is not in the dated TIPI table")
    return [
        TipiRow(
            ncm=ncm,
            ex=r["ex"],
            description=r["description"],
            rate=Decimal(r["rate"]),
            valid_from=date.fromisoformat(r["from"]),
            valid_to=date.fromisoformat(r["to"]),
            source=r["source"],
            priced=bool(r["priced"]),
            not_priced_reason=r["not_priced_reason"],
        )
        for r in entry["rows"]
    ]


def t1_excluded_reason(ncm: str) -> str | None:
    """Why T1 does not use a code, or None when it does."""
    entry = load_rates()["codes"].get(ncm)
    if entry is None:
        return "not in the dated TIPI table"
    return entry["t1_excluded_reason"]


def ipi_row(ncm: str, as_of: date, ex: str | None = None) -> TipiRow:
    """The row in force for a code and exception (`None` is the base row) on a date."""
    first, last = window()
    if not first <= as_of <= last:
        raise TipiUnsupported(
            f"{as_of.isoformat()} is outside the checked TIPI window "
            f"{first.isoformat()} to {last.isoformat()}"
        )
    hits = [r for r in rows(ncm) if r.ex == ex and r.valid_from <= as_of <= r.valid_to]
    if not hits:
        label = "base row" if ex is None else f"Ex {ex}"
        raise TipiUnsupported(f"NCM {ncm} has no {label} on {as_of.isoformat()}")
    if len(hits) > 1:
        raise TipiUnsupported(f"NCM {ncm} has overlapping rows on {as_of.isoformat()}")
    row = hits[0]
    if not row.priced:
        raise TipiUnsupported(f"NCM {ncm} on {as_of.isoformat()}: {row.not_priced_reason}")
    return row


def ipi_rate(ncm: str, as_of: date, ex: str | None = None) -> Decimal:
    """The IPI rate printed on the TIPI row in force, as a fraction."""
    return ipi_row(ncm, as_of, ex).rate


def t1_ncms() -> list[str]:
    """The codes T1 draws from, in the order of `NCM_CLIFF_TABLE`."""
    return [ncm for ncm in NCM_CLIFF_TABLE if t1_excluded_reason(ncm) is None]
