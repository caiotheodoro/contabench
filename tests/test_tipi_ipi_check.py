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
