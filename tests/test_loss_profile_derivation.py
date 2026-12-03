"""The loss profiles held to their sources, and the base a loss is divided by (DECISIONS.md D110).

`scripts/loss_profile_derivation.py` writes `data/manifests/loss_profile_derivation.json` and
`docs/LOSS_PROFILES.md` from the archived statute pages and SELIC series under
`data/loss_evidence`. These tests fail when either is stale, when a profile value or a row of
`CONTRACTS.md` section 4 moves without the derivation, and when a non-positive base is scored.

No test here fetches a page, builds an item of `test_frozen`, calls a model or reads a key.
"""

from __future__ import annotations

import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import pytest

from contabench.analysis import selective
from contabench.eval.loss import (
    FISCAL_PROFILES,
    MissingPredictionError,
    efl_bps_item,
    positive_base_brl,
    score_predictions,
)
from contabench.generators.suite import generate_full_split
from contabench.harness.floors import run_floor_arm

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location(
        "_lpd_script", ROOT / "scripts" / "loss_profile_derivation.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def script():
    return _script()


@pytest.fixture(scope="module")
def built(script) -> dict:
    return script.build()


@pytest.fixture(scope="module")
def committed(script) -> dict:
    return json.loads(script.MANIFEST.read_text(encoding="utf-8"))


# --- the manifest and the document ----------------------------------------------------------


def test_the_committed_manifest_and_document_are_what_the_tree_gives(script, built) -> None:
    assert script.MANIFEST.read_text(encoding="utf-8") == script.render(built)
    assert script.DOC.read_text(encoding="utf-8") == script.document(built)


def test_every_profile_of_the_code_is_derived_and_agrees_with_the_contract(committed) -> None:
    assert set(committed["profiles"]) == set(FISCAL_PROFILES)
    for name, profile in FISCAL_PROFILES.items():
        row = committed["profiles"][name]
        assert row["citation"] == profile.citation
        assert Decimal(row["c_under"]) == profile.c_under
        assert Decimal(row["c_over"]) == profile.c_over
        assert row["contract_row_agrees"], name
        assert row["c_under_terms_sum_is_registered"], name
        assert row["c_over_terms_sum_is_registered"], name


def test_a_term_called_statute_names_wording_found_in_an_archived_excerpt(committed) -> None:
    seen = 0
    for name, row in committed["profiles"].items():
        for term in row["c_under_terms"] + row["c_over_terms"]:
            if term["basis"] != "statute":
                assert "fact" not in term, name
                continue
            fact = committed["facts"][term["fact"]]
            excerpt = committed["excerpts"][fact["excerpt"]]
            assert Decimal(fact["value"]) == Decimal(term["amount"])
            assert " ".join(fact["wording"].split()) in " ".join(excerpt["text"].split())
            seen += 1
    assert seen == 3  # the fine of art. 44, I twice and the ceiling of art. 61, section 2


def test_only_the_fine_of_the_two_audit_profiles_is_read_from_art_44(committed) -> None:
    from_art_44 = {
        name
        for name, row in committed["profiles"].items()
        for term in row["c_under_terms"] + row["c_over_terms"]
        if term["basis"] == "statute"
        and committed["facts"][term["fact"]]["excerpt"] == "L9430_ART44"
    }
    assert from_art_44 == {"audit_strict", "audit_strict_selic"}
    contract = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    section = contract.split("## 4. Statutory Asymmetric Fiscal Loss Profiles")[1].split("\n## ")[0]
    assert "Grounded in" not in section
    assert "docs/LOSS_PROFILES.md" in section
    assert "art. 61" in section


def test_the_registered_risk_adjusted_value_is_not_the_product_its_citation_names(
    committed,
) -> None:
    """Recorded, not corrected: which of the two figures stands is the operator's
    (ISSUES.md issue 31). A change of either figure fails here until the derivation is rebuilt."""
    risk = committed["risk_adjusted"]
    strict = FISCAL_PROFILES["audit_strict_selic"].c_under
    assert (
        Decimal(risk["product_named_by_citation"])
        == Decimal(risk["audit_probability_in_citation"]) * strict
    )
    assert risk["registered_is_the_product"] is False
    assert Decimal(risk["registered_c_under"]) == FISCAL_PROFILES["risk_adjusted"].c_under
    by_name = {r["reading"]: r for r in risk["readings"]}
    assert by_name["probability_times_tax_fine_interest"]["is_registered"] is False
    assert risk["audit_probability_source"] is None


def test_the_interest_figure_is_held_to_the_archived_series(script, committed) -> None:
    """The windows are recomputed here from the series file with integers, not with the
    script's function."""
    selic = committed["selic_24_months"]
    rows = json.loads((ROOT / committed["sources"]["series"]["path"]).read_text(encoding="utf-8"))
    hundredths = {}
    for row in rows:
        _day, month, year = row["data"].split("/")
        hundredths[int(year) * 12 + int(month) - 1] = int(Decimal(row["valor"]) * 100)
    year, month = (int(v) for v in selic["latest_window"]["paid"].split("-"))
    paid = year * 12 + month - 1
    total = sum(hundredths[m] for m in range(paid - 24 + 1, paid)) + 100
    assert Decimal(total) / 10000 == Decimal(selic["latest_window"]["interest"])
    assert selic["month_of_the_fetch_left_out"] == committed["sources"]["fetched_utc"][:7]
    assert max(hundredths) == paid + 1  # the month of the fetch is in the file and is not used
    windows = selic["windows"]
    assert windows["n"] == windows["n_at_or_above_registered"] + windows["n_below_registered"]
    registered = Decimal(selic["registered_interest"])
    assert registered == (
        FISCAL_PROFILES["audit_strict_selic"].c_under - FISCAL_PROFILES["audit_strict"].c_under
    )
    assert Decimal(selic["latest_window"]["interest"]) < registered
    for row in windows["by_year_of_payment_last_three"].values():
        assert Decimal(row["max"]) < registered


def test_the_archived_pages_carry_no_request_token(script, committed) -> None:
    import lzma

    for row in committed["sources"]["pages"].values():
        page = lzma.decompress((ROOT / row["path"]).read_bytes())
        assert b"f5_cspm" not in page and b"f5_p:" not in page


def test_nothing_under_src_reads_the_loss_evidence() -> None:
    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "loss_evidence" not in text and "loss_profile_derivation" not in text, path


# --- the base a loss is divided by -----------------------------------------------------------


@pytest.mark.parametrize("base", ["0.00", "-0.01", "-1000.00"])
def test_a_base_of_zero_or_less_is_refused(base: str) -> None:
    with pytest.raises(ValueError, match="positive base"):
        positive_base_brl(Decimal(base), "T1-x")
    with pytest.raises(ValueError, match="positive base"):
        efl_bps_item(Decimal("0.00"), Decimal(base))
    assert positive_base_brl(Decimal("0.01")) == Decimal("0.01")


@pytest.mark.parametrize("base", ["0.00", "-1000.00"])
def test_scoring_stops_on_an_item_with_a_base_of_zero_or_less(base: str) -> None:
    """Planted in memory on public items. Before D110 a wrong answer on such an item added
    nothing to the mean; the right answer and the wrong one now both stop the scoring."""
    items, _trajectories = generate_full_split("dev", n_per_family=3)
    items = list(items)
    planted = items[0].model_copy(update={"transaction_value_brl": Decimal(base)})
    for arm in ("oracle_engine", "zero_tax_floor"):
        predictions = run_floor_arm(arm, [planted, *items[1:]])
        with pytest.raises(ValueError, match=planted.task_id) as raised:
            score_predictions([planted, *items[1:]], predictions, n_bootstrap=20)
        assert not isinstance(raised.value, MissingPredictionError)
        with pytest.raises(ValueError, match=planted.task_id):
            selective.build_rows([planted, *items[1:]], predictions)
    predictions = run_floor_arm("zero_tax_floor", items)
    assert score_predictions(items, predictions, n_bootstrap=20)["n_items"] == len(items)
