"""The dated TIPI table (`data/tipi/tipi_rates.json`), its lookups, and what T1 takes from it.

Issues 5 and 6 of `ISSUES.md` (`DECISIONS.md` D044): cigarettes are outside T1 because their IPI
is not a rate on the invoiced value, and a lookup is refused where the table has no priced row.
"""

from __future__ import annotations

import ast
import hashlib
import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from contabench.generators.suite import (
    SCHEDULES,
    _sample_t1_value,
    generate_t1_ncm,
    t1_reference_tax_brl,
)
from contabench.harness.floors import STALE_DATE, _predict_under_2025_law
from contabench.rules.tables import NCM_CLIFF_TABLE
from contabench.rules.tipi import (
    T1_LEGACY_IPI_DATE,
    TipiUnsupported,
    ipi_rate,
    ipi_row,
    load_rates,
    rows,
    t1_excluded_reason,
    t1_ncms,
    window,
)
from contabench.rules.transition import PIS_COFINS_NC
from contabench.schema import q_brl

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "manifests" / "tipi_ipi_check.json"
RATES = ROOT / "data" / "tipi" / "tipi_rates.json"
CIGARETTES = "24022000"
CAR = "87032310"
MEDICAL = "90189099"
SPLITS = ("dev", "val_cal")


def _decree() -> dict:
    return load_rates()["sources"]["decreto_12549_2025"]


def test_the_check_manifest_was_built_from_the_committed_rates_and_table() -> None:
    check = json.loads(MANIFEST.read_text("utf-8"))
    assert check["rates_sha256"] == hashlib.sha256(RATES.read_bytes()).hexdigest()
    assert check["source_sha256"] == load_rates()["sources"]["tipi_xlsx"]["sha256"]
    by_code = {c["ncm_8"]: c for c in check["codes"]}
    assert set(by_code) == set(NCM_CLIFF_TABLE) == set(load_rates()["codes"])
    for ncm, prof in NCM_CLIFF_TABLE.items():
        row = by_code[ncm]
        # The manifest was built from the table as it is now, not from an older one.
        assert row["benchmark_rate"] == str(prof.ipi_rate), ncm
        assert row["tipi_cell"] is not None, f"{ncm} is not in the TIPI"
        assert row["match"] or row["assumed"], f"{ncm}: {row['tipi_cell']} vs {prof.ipi_rate}"
    assert check["n_unexplained"] == 0
    # The one rate that differs belongs to the one code T1 does not use.
    assert [c["ncm_8"] for c in check["codes"] if not c["match"]] == [CIGARETTES]


def test_profile_rate_equals_the_base_row_on_the_legacy_date_for_every_t1_code() -> None:
    for ncm in t1_ncms():
        assert ipi_rate(ncm, T1_LEGACY_IPI_DATE) == NCM_CLIFF_TABLE[ncm].ipi_rate, ncm


def test_no_module_reads_the_profile_ipi_rate() -> None:
    """`NcmTaxProfile.ipi_rate` stays in `rules/tables.py` (editing it needs a new RFB receipt)
    and holds the cigarette assumption of D018. Nothing in the package may read it."""
    readers = []
    for path in sorted((ROOT / "src" / "contabench").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr == "ipi_rate":
                readers.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert readers == []


def test_cigarettes_are_outside_t1_and_refused_at_every_date() -> None:
    assert t1_excluded_reason(CIGARETTES)
    assert CIGARETTES not in t1_ncms()
    assert t1_ncms() == [n for n in NCM_CLIFF_TABLE if n != CIGARETTES]
    prof = NCM_CLIFF_TABLE[CIGARETTES]
    for as_of in (T1_LEGACY_IPI_DATE, date(2027, 6, 15), date(2033, 6, 15)):
        with pytest.raises(TipiUnsupported):
            t1_reference_tax_brl(prof, Decimal("1000.00"), as_of, SCHEDULES[0])
    for ex in (None, "01"):
        with pytest.raises(TipiUnsupported):
            ipi_rate(CIGARETTES, T1_LEGACY_IPI_DATE, ex=ex)
    for split in SPLITS:
        for item in generate_t1_ncm(random.Random(7), split, 200):
            assert item.ground_truth["ncm_8"] != CIGARETTES


def test_the_cigarette_exclusion_rests_on_the_statute_excerpts_in_the_file() -> None:
    lei = load_rates()["sources"]["lei_12546_2011"]
    art14 = " ".join(lei["art_14"].split())
    assert "2402.20.00" in art14 and "excetuados os classificados no Ex 01" in art14
    assert "O IPI será calculado mediante aplicação da alíquota sobre o valor tributável" in art14
    assert "regime especial" in lei["art_17"] and "por vintena" in lei["art_17"]
    # The TIPI row carries the rate art. 14 names; it is on the retail-price base, so not priced.
    base = [r for r in rows(CIGARETTES) if r.ex is None]
    assert [r.rate for r in base] == [Decimal("3")] and not base[0].priced


def test_the_window_and_the_decree_dates_come_from_the_sources() -> None:
    first, last = window()
    assert first == T1_LEGACY_IPI_DATE
    updates = load_rates()["sources"]["tipi_xlsx"]["updates_listed"]
    assert str(last.year) in updates[-1]
    decree = _decree()
    published = date.fromisoformat(decree["published_dou"])
    effects = date.fromisoformat(decree["effects_from"])
    assert "primeiro dia do quarto mês subsequente ao de sua publicação" in decree["art_8"]
    month = published.month + 4
    assert effects == date(published.year + (month - 1) // 12, (month - 1) % 12 + 1, 1)
    assert first < effects <= last
    # The spreadsheet does not list the decree, which is why its car rows are the earlier ones.
    assert load_rates()["sources"]["tipi_xlsx"]["lists_decreto_12549_2025"] is False
    assert load_rates()["sources"]["decreto_12665_2025"]["benchmark_codes_mentioned"] == []


def test_lookups_outside_the_window_are_refused() -> None:
    first, last = window()
    for ncm in t1_ncms():
        assert ipi_rate(ncm, first) == ipi_rate(ncm, T1_LEGACY_IPI_DATE)
        for outside in (first - timedelta(days=1), last + timedelta(days=1), date(2027, 6, 15)):
            with pytest.raises(TipiUnsupported):
                ipi_rate(ncm, outside)
    with pytest.raises(TipiUnsupported):
        ipi_rate("00000000", T1_LEGACY_IPI_DATE)


def test_car_rate_is_dated_and_refused_from_the_day_the_decree_takes_effect() -> None:
    effects = date.fromisoformat(_decree()["effects_from"])
    eve = effects - timedelta(days=1)
    before = ipi_row(CAR, eve)
    assert before.source == "tipi_xlsx" and before.valid_to == eve
    assert ipi_rate(CAR, T1_LEGACY_IPI_DATE) == before.rate
    with pytest.raises(TipiUnsupported, match="NC \\(87-13\\)"):
        ipi_rate(CAR, effects)
    # The row the decree writes is in the table, with the rate of its Annex I, and is not priced.
    after = [r for r in rows(CAR) if r.source == "decreto_12549_2025"]
    assert len(after) == 1 and after[0].valid_from == effects and not after[0].priced
    printed = _decree()["annex_i_benchmark_rows"]["8703.23.10"]
    assert after[0].rate == Decimal(printed.replace(",", ".")) / 100
    assert after[0].rate != before.rate
    assert _decree()["nc_87_13_benchmark_codes"] == ["8703.23.10"]
    # A code the decree does not touch keeps its row to the end of the window.
    assert ipi_rate(MEDICAL, effects) == ipi_rate(MEDICAL, T1_LEGACY_IPI_DATE)
    # T1 refuses the car on a 2025 date after the decree and prices it before.
    prof = NCM_CLIFF_TABLE[CAR]
    with pytest.raises(TipiUnsupported):
        t1_reference_tax_brl(prof, Decimal("1000.00"), effects, SCHEDULES[0])
    assert t1_reference_tax_brl(prof, Decimal("1000.00"), eve, SCHEDULES[0]) == q_brl(
        Decimal("1000.00") * before.rate
    )


def test_ex_rows_are_held_and_differ_from_the_base_row_where_the_tipi_says_so() -> None:
    assert ipi_rate(CAR, T1_LEGACY_IPI_DATE, ex="01") < ipi_rate(CAR, T1_LEGACY_IPI_DATE)
    medical_ex = [r for r in rows(MEDICAL) if r.ex is not None]
    assert len(medical_ex) >= 1
    for r in medical_ex:
        assert ipi_rate(MEDICAL, T1_LEGACY_IPI_DATE, ex=r.ex) == r.rate == 0
    assert ipi_rate(MEDICAL, T1_LEGACY_IPI_DATE) > 0
    with pytest.raises(TipiUnsupported):
        ipi_rate(MEDICAL, T1_LEGACY_IPI_DATE, ex="99")
    check = json.loads(MANIFEST.read_text("utf-8"))
    with_ex = {n for n in NCM_CLIFF_TABLE if any(r.ex for r in rows(n))}
    assert check["n_codes_with_ex_rows"] == len(with_ex)
    assert {CAR, MEDICAL} <= with_ex


@pytest.mark.parametrize("split", SPLITS)
def test_t1_items_use_the_base_row_and_say_so(split: str) -> None:
    """Every T1 item states that no "Ex" row applies, prints the base-row rate of the legacy
    date, and charges IPI only on a date for which the table has a priced base row."""
    first, last = window()
    for item in generate_t1_ncm(random.Random(7), split, 200):
        ncm = item.ground_truth["ncm_8"]
        legacy = ipi_rate(ncm, T1_LEGACY_IPI_DATE, ex=None)
        assert item.facts["tipi_ex"] == "none"
        assert '"tipi_ex": "none"' in item.prompt_pt
        assert f'"aliquota_ipi": "{legacy}"' in item.prompt_pt
        assert item.ground_truth["ipi_rate"] == str(legacy)
        assert "`tipi_ex`" in item.prompt_pt and "Nota Complementar" in item.prompt_pt
        if item.as_of.year <= 2025:  # the generator's legacy branch, the only one charging IPI
            assert first <= item.as_of <= last
            assert item.as_of == T1_LEGACY_IPI_DATE
            in_force = ipi_rate(ncm, item.as_of, ex=None)
            pc = PIS_COFINS_NC if item.ground_truth["pis_cofins_regime"] == "normal" else 0
            assert Decimal(item.ground_truth["primary_tax_brl"]) == q_brl(
                item.transaction_value_brl * (in_force + pc)
            )
        else:
            # The stale-law floor prices a later item with the same legacy-date rate.
            assert STALE_DATE == T1_LEGACY_IPI_DATE
            stale, _ = _predict_under_2025_law(item)
            pc = PIS_COFINS_NC if item.ground_truth["pis_cofins_regime"] == "normal" else 0
            assert stale == q_brl(item.transaction_value_brl * (legacy + pc))


def test_t1_amounts_of_different_splits_are_on_disjoint_grids() -> None:
    """Split separation of T1 by construction: no amount of one split can occur in another."""
    amounts = {
        split: {it.transaction_value_brl for it in generate_t1_ncm(random.Random(7), split, 400)}
        for split in SPLITS
    }
    assert amounts["dev"] and amounts["val_cal"]
    assert not amounts["dev"] & amounts["val_cal"]
    rng = random.Random(3)
    grids = {
        split: {_sample_t1_value(rng, split) for _ in range(4000)}
        for split in ("dev", "val_cal", "test_frozen")
    }
    assert not grids["dev"] & grids["val_cal"]
    assert not grids["dev"] & grids["test_frozen"]
    assert not grids["val_cal"] & grids["test_frozen"]
