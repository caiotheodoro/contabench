"""The IPI rates in the NCM table against the committed check of RFB's compiled TIPI."""

from __future__ import annotations

import json
from pathlib import Path

from contabench.rules.tables import NCM_CLIFF_TABLE

MANIFEST = Path(__file__).resolve().parents[1] / "data" / "manifests" / "tipi_ipi_check.json"


def test_every_ipi_rate_matches_the_tipi_or_is_a_declared_assumption() -> None:
    check = json.loads(MANIFEST.read_text("utf-8"))
    by_code = {c["ncm_8"]: c for c in check["codes"]}
    assert set(by_code) == set(NCM_CLIFF_TABLE)
    for ncm, prof in NCM_CLIFF_TABLE.items():
        row = by_code[ncm]
        # The manifest was built from the table as it is now, not from an older one.
        assert row["benchmark_rate"] == str(prof.ipi_rate), ncm
        assert row["tipi_cell"] is not None, f"{ncm} is not in the TIPI"
        assert row["match"] or row["assumed"], f"{ncm}: {row['tipi_cell']} vs {prof.ipi_rate}"
    assert check["n_unexplained"] == 0


def test_no_t1_item_charges_ipi_after_the_checked_tipi_date() -> None:
    """The table holds one IPI rate per code, checked against the TIPI before Decreto 12.549/2025.

    That decree changed car rates from 2025-11-01 (ISSUES.md, issue 7). A T1 item that charges
    IPI on or after that date would need a dated rate the table does not have.
    """
    import random
    from datetime import date

    from contabench.generators.suite import generate_t1_ncm

    for split in ("dev", "val_cal", "test_frozen"):
        for item in generate_t1_ncm(random.Random(7), split, 200):
            if item.as_of.year <= 2025:  # the generator's legacy branch, the only one using IPI
                assert item.as_of < date(2025, 11, 1), item.as_of
