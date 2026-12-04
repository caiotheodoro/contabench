"""Statutory mutants: the list still applies, and each survivor is closed or explained.

`scripts/statute_mutants.py` plants one wrong rate, date boundary or rounding mode at a time.
`data/manifests/statute_mutants_report.json` is its run over all of them; the tests that read
that file are in `tests/test_statute_mutants_report.py` and are not run on a mutant. The mutants that
survived the whole suite, in that run or in the interrupted one before it (DECISIONS D056), were
test gaps and are closed below. M15 cannot change the answer of any generated item, and the reason
is asserted; since D160 a test also states its rule on an input the engine accepts where the cap
binds (`docs/M15_OFFSET_CAP_PACKET.md`). The tests below state what the engine does; none compares it with a source
that is not already in the tree.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

from contabench.rules.fiscal_coding import audit_nfse_document, evaluate_fiscal_coding
from contabench.rules.iss import evaluate_iss
from contabench.rules.simples import SUBLIMITE_BRL, evaluate_simples
from contabench.rules.tables import SIMPLES_TABLES, interstate_icms_rate
from contabench.rules.transition import (
    PIS_COFINS_CUM,
    PIS_COFINS_NC,
    TEST_CBS_2026,
    TEST_IBS_UF_2026,
    evaluate_transition,
    transition_component_violations,
)

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location(
        "statute_mutants", ROOT / "scripts/statute_mutants.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_mutant_anchor_occurs_exactly_once() -> None:
    script = _script()
    assert script.anchors_apply() == []
    ids = [m[0] for m in script.MUTANTS]
    assert len(ids) == len(set(ids))


def test_every_regeneration_gate_is_a_test_of_the_tree_and_stage_one_knows_its_own() -> None:
    script = _script()
    gates = script.REGENERATION_GATES
    assert len(gates) == len(set(gates))
    for gate in gates:
        rel, name = gate.split("::")
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        assert name in names, f"{gate} is not a test of this tree: a renamed gate counts as a rule"
    # A gate added after a run must not change which mutants the whole suite ran on: the gates
    # inside the engine-facing files are the first two and no other.
    in_engine_files = [g for g in gates if g.split("::")[0] in script.ENGINE_TESTS]
    assert tuple(in_engine_files) == script.STAGE1_REGENERATION_GATES


def test_imposto_seletivo_rounds_half_even_on_an_exact_half_centavo() -> None:
    # M13. 100.50 * 5% = 5.025: half-even gives 5.02, half-up 5.03. The rounding is the one the
    # RFB receipt is bound to (DECISIONS D004); 2033 keeps ICMS out of the picture.
    out, _ = evaluate_transition(
        {
            "operation_kind": "goods",
            "net_price_ex_tax_brl": "100.50",
            "legacy_icms_or_iss_rate": "0.18",
            "selective_tax_category": "sugary_beverage",
        },
        date(2033, 6, 15),
    )
    assert out["is_highlighted_brl"] == "5.02"
    assert out["is_brl"] == "5.02"


def test_iss_below_the_floor_is_raised_to_two_percent() -> None:
    # M20. A municipal rate of 1.5% on a subitem without the art. 8º-A § 1º exception.
    out, steps = evaluate_iss(
        {
            "service_item": "1.01",
            "provider_municipality": "3550308",
            "execution_municipality": "3550308",
            "borrower_municipality": "3550308",
            "service_value_brl": "1000.00",
            "custom_ctm_rates": {"3550308": "0.015"},
        },
        date(2025, 6, 15),
    )
    assert (out["iss_rate"], out["iss_brl"]) == ("0.020000", "20.00")
    assert "LC116_ART8A_FLOOR_CEILING" in [s.rule_id for s in steps]


def test_the_2026_offset_cap_cannot_bind_so_m15_is_not_a_test_gap() -> None:
    # M15 removes min(CBS + IBS paid, PIS/COFINS due). CBS + IBS is at most 1% of the net price
    # and PIS/COFINS at least 3.65% of a larger base, so the cap never decides the amount.
    assert TEST_CBS_2026 + TEST_IBS_UF_2026 < min(PIS_COFINS_CUM, PIS_COFINS_NC)
    for regime in ("lucro_real", "lucro_presumido"):
        for kind, rate in (("goods", "0.18"), ("goods", "0.00"), ("service", "0.05")):
            out, _ = evaluate_transition(
                {
                    "operation_kind": kind,
                    "net_price_ex_tax_brl": "1234.56",
                    "regime": regime,
                    "legacy_icms_or_iss_rate": rate,
                    "accessory_obligations_met": False,
                },
                date(2026, 6, 15),
            )
            paid = Decimal(out["cbs_cash_brl"]) + Decimal(out["ibs_cash_brl"])
            assert paid > 0
            assert Decimal(out["pis_cofins_compensation_2026_brl"]) == paid
            assert paid < Decimal(out["legacy_pis_cofins_brl"])


def test_the_2026_offset_never_exceeds_the_pis_cofins_due_where_the_cap_binds() -> None:
    # M15 (D160). LC 214 art. 348, I offsets the CBS + IBS paid in 2026 against the PIS/COFINS
    # due in the same period; II sends what the PIS/COFINS due cannot absorb to another federal
    # tax or to a refund on request, neither of which an item models. So the offset is at most
    # the PIS/COFINS due. Inside the domain the generators draw the cap cannot bind (the test
    # above); it binds at an ICMS rate of 100%, where the PIS/COFINS base after STF Tema 69 is
    # zero. No generated item has that rate. The engine accepts it, and the Arm 3 bridge runs the
    # engine on model-extracted facts that no domain check bounds.
    for regime in ("lucro_real", "lucro_presumido"):
        facts = {
            "operation_kind": "goods",
            "net_price_ex_tax_brl": "1234.56",
            "regime": regime,
            "legacy_icms_or_iss_rate": "1.00",
            "accessory_obligations_met": False,
        }
        out, _ = evaluate_transition(facts, date(2026, 6, 15))
        paid = Decimal(out["cbs_cash_brl"]) + Decimal(out["ibs_cash_brl"])
        due = Decimal(out["legacy_pis_cofins_brl"])
        assert paid > due >= 0
        assert Decimal(out["pis_cofins_compensation_2026_brl"]) == due
        # What the offset cannot absorb is still paid in the item (art. 348, II is outside it).
        assert Decimal(out["net_cash_payable_brl"]) == (
            Decimal(out["legacy_tax_brl"]) + paid - due
        )
        assert transition_component_violations(out, date(2026, 6, 15), facts) == []


def test_rbt12_exactly_on_a_band_limit_stays_in_the_lower_band() -> None:
    # M31. The first Anexo I band runs up to its limit, the limit included.
    limit = SIMPLES_TABLES["I"][0].upper_rbt12
    for rbt12, faixa in ((limit, 1), (limit + Decimal("0.01"), 2)):
        out, _ = evaluate_simples(
            {"base_annex": "I", "rbt12_brl": str(rbt12), "rpa_total_brl": "10000.00"},
            date(2026, 7, 15),
        )
        assert out["faixa"] == faixa


def test_rbt12_exactly_at_the_sublimit_does_not_exceed_it() -> None:
    # M32. The flag and its proof step start one centavo above the sublimit.
    for rbt12, exceeds in ((SUBLIMITE_BRL, False), (SUBLIMITE_BRL + Decimal("0.01"), True)):
        out, steps = evaluate_simples(
            {"base_annex": "I", "rbt12_brl": str(rbt12), "rpa_total_brl": "10000.00"},
            date(2026, 7, 15),
        )
        assert out["exceeds_sublimite_3600k"] is exceeds
        assert ("LC123_ART13A_SUBLIMITE_3600K" in [s.rule_id for s in steps]) is exceeds


def test_export_revenue_of_anexo_ii_drops_the_ipi_share() -> None:
    # M35. Anexo II is the annex with an IPI share; the whole month is export revenue.
    rbt12, rpa = Decimal("825000.00"), Decimal("50000.00")
    band = next(b for b in SIMPLES_TABLES["II"] if rbt12 <= b.upper_rbt12)
    share = band.repartition
    assert share["IPI"] > 0
    eff = (rbt12 * band.aliq_nom - band.pd) / rbt12
    kept = sum(w for t, w in share.items() if t not in {"ICMS", "ISS", "PIS", "COFINS", "IPI"})
    out, _ = evaluate_simples(
        {
            "base_annex": "II",
            "rbt12_brl": str(rbt12),
            "rpa_total_brl": str(rpa),
            "rpa_export_brl": str(rpa),
        },
        date(2026, 7, 15),
    )
    assert Decimal(out["das_brl"]) == (rpa * eff * kept).quantize(Decimal("0.01"))
    assert Decimal(out["das_brl"]) < (rpa * eff * (kept + share["IPI"])).quantize(Decimal("0.01"))


def test_espirito_santo_is_a_seven_percent_destination_and_a_twelve_percent_origin() -> None:
    # M40.
    assert interstate_icms_rate("SP", "ES", False) == Decimal("0.07")
    assert interstate_icms_rate("ES", "BA", False) == Decimal("0.12")
    assert interstate_icms_rate("ES", "SP", False) == Decimal("0.12")


def test_cst_ibs_cbs_is_coded_from_2026_and_not_before() -> None:
    # M43.
    facts = {
        "issuer_regime": "lucro_real",
        "origin_uf": "SP",
        "dest_uf": "BA",
        "imported_over_40pct": False,
        "recipient_contribuinte": True,
        "st_role": "none",
        "ncm": "10063021",
        "transaction_value_brl": "10000.00",
    }
    before, _ = evaluate_fiscal_coding(facts, date(2025, 12, 31))
    first_day, steps = evaluate_fiscal_coding(facts, date(2026, 1, 1))
    later, _ = evaluate_fiscal_coding(facts, date(2027, 6, 15))
    assert (before["cst_ibs_cbs"], before["c_class_trib"]) == ("NA_PRE_2026", "NA_PRE_2026")
    assert first_day["cst_ibs_cbs"] == later["cst_ibs_cbs"] != "NA_PRE_2026"
    assert first_day["c_class_trib"] == later["c_class_trib"] != "NA_PRE_2026"
    assert "NT2025_002_CST_CCLASSTRIB" in [s.rule_id for s in steps]


_NFSE = {
    "service_item": "1.01",
    "cLocPrestador": "3550308",
    "cLocExecucao": "3550308",
    "cLocTomador": "3550308",
    "cLocIncid": "3550308",
    "tpRetISSQN": False,
    "vServ": "10000.00",
    "pAliq": "0.020000",
    "vISS": "200.00",
    "grupo_ub": {"CST": "000", "vBC": "9800.00"},
}


def _nfse_audit(as_of: date, **changed: object) -> dict:
    out, _ = audit_nfse_document({**_NFSE, **changed}, as_of)
    return out


def test_the_nfse_these_tests_start_from_is_valid() -> None:
    assert _nfse_audit(date(2027, 6, 15)) == {
        "is_valid": True,
        "defect_codes": [],
        "tax_exposure_brl": "0.00",
    }


def test_below_floor_code_ends_with_2028() -> None:
    # M47. From 2029 a rate under 2% is coded as a wrong rate, not as a floor violation.
    low = {"pAliq": "0.015000", "vISS": "150.00"}
    assert _nfse_audit(date(2028, 6, 15), **low)["defect_codes"] == ["ISS_BELOW_2PCT_FLOOR"]
    codes_2029 = _nfse_audit(date(2029, 6, 15), **low)["defect_codes"]
    assert "ISS_BELOW_2PCT_FLOOR" not in codes_2029
    assert "WRONG_ISS_RATE_OR_AMOUNT" in codes_2029


def test_missing_ibs_cbs_group_is_priced_at_the_reference_cbs_rate() -> None:
    # M49. 8.8% of the service value is the engine's price for the missing group; this pins the
    # number the engine uses, it is not a comparison with a source.
    out = _nfse_audit(date(2027, 6, 15), grupo_ub=None)
    assert out["defect_codes"] == ["MISSING_GRUPO_UB_IBS_CBS"]
    assert out["tax_exposure_brl"] == "880.00"


def test_a_rate_above_five_percent_gets_the_ceiling_code() -> None:
    # M50.
    out = _nfse_audit(date(2027, 6, 15), pAliq="0.060000", vISS="600.00")
    assert out["defect_codes"] == ["ISS_ABOVE_5PCT_CEILING"]
    assert out["tax_exposure_brl"] == "400.00"


def test_a_wrong_cst_ibs_cbs_on_the_nfse_is_a_defect() -> None:
    # M51.
    out = _nfse_audit(date(2027, 6, 15), grupo_ub={"CST": "200", "vBC": "9800.00"})
    assert out["defect_codes"] == ["WRONG_CST_IBS_CBS"]
    assert out["tax_exposure_brl"] == "980.00"


def test_adversarial_audit_manifest_is_what_dev_and_val_cal_recount_to() -> None:
    spec = importlib.util.spec_from_file_location(
        "adversarial_statute_audit", ROOT / "scripts/adversarial_statute_audit.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    committed = json.loads(module.OUT.read_text(encoding="utf-8"))
    assert module.build() == committed
    assert committed["not_generated"] == ["test_frozen"]


# --- what `--check` calls current (D089) --------------------------------------------------------
# These build a small tree of their own and read no committed report, so they run on a mutant.


def _small_tree(tmp_path: Path, script) -> Path:
    """The six mutated files and two test files, with a report made of their hashes."""
    for rel in (*script.MUTATED_FILES, "tests/test_a.py", "tests/test_b.py"):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        source = ROOT / rel
        if source.exists():
            shutil.copyfile(source, target)
        else:
            target.write_text("def test_nothing() -> None:\n    pass\n", encoding="utf-8")
    report = {
        "mutants_sha256": script.mutants_sha256(),
        "mutated_file_sha256": script.mutated_file_sha256(tmp_path),
        "suite_file_sha256": script.suite_file_sha256(tmp_path),
        "killed_only_by_regeneration_gate": [],
    }
    path = tmp_path / script.REPORT.relative_to(ROOT)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def test_a_report_is_stale_once_a_test_file_changes_is_added_or_is_removed(tmp_path: Path) -> None:
    script = _script()
    _small_tree(tmp_path, script)
    assert script.report_staleness(tmp_path) == []
    # Bytecode caches are not part of the suite.
    (tmp_path / "tests/__pycache__").mkdir()
    (tmp_path / "tests/__pycache__/test_a.cpython-312.pyc").write_bytes(b"x")
    assert script.report_staleness(tmp_path) == []
    # A test edited after the run: its verdict on each mutant is not in the rows.
    (tmp_path / "tests/test_a.py").write_text("def test_other() -> None:\n    pass\n", "utf-8")
    assert script.report_staleness(tmp_path) == ["tests/test_a.py changed"]
    # A test file the run never saw, and one it saw that is gone.
    (tmp_path / "tests/test_c.py").write_text("", encoding="utf-8")
    (tmp_path / "tests/test_b.py").unlink()
    assert script.report_staleness(tmp_path) == [
        "tests/test_a.py changed",
        "tests/test_c.py was added",
        "tests/test_b.py was removed",
    ]


def test_a_report_is_stale_once_a_source_file_outside_the_mutated_six_changes(
    tmp_path: Path,
) -> None:
    script = _script()
    other = tmp_path / "src/contabench/eval/loss.py"
    other.parent.mkdir(parents=True)
    other.write_text("X = 1\n", encoding="utf-8")
    _small_tree(tmp_path, script)
    assert script.report_staleness(tmp_path) == []
    other.write_text("X = 2\n", encoding="utf-8")
    assert script.report_staleness(tmp_path) == ["src/contabench/eval/loss.py changed"]
    # A mutated file is named once, not once per list it is hashed in.
    mutated = tmp_path / script.TRANSITION
    mutated.write_text(mutated.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    assert script.report_staleness(tmp_path).count(f"{script.TRANSITION} changed") == 1


def test_a_report_without_suite_hashes_is_never_called_current(tmp_path: Path) -> None:
    # The report of D073 held the hashes of the six mutated files alone, and `--check` called it
    # current on a tree whose tests had changed under it.
    script = _script()
    path = _small_tree(tmp_path, script)
    report = json.loads(path.read_text(encoding="utf-8"))
    del report["suite_file_sha256"]
    path.write_text(json.dumps(report), encoding="utf-8")
    assert script.report_staleness(tmp_path) == [
        "the report records no hash of the source and test files it was run on"
    ]
    path.unlink()
    assert script.report_staleness(tmp_path) == ["no report file"]


def test_tests_that_read_the_report_are_never_run_on_a_mutant() -> None:
    script = _script()
    # A test that judges the committed report would, on a copy, judge the run before.
    assert set(script.REPORT_TESTS) <= set(script.TESTS_NOT_RUN)
    assert set(script.TESTS_NOT_RUN_WHY) == set(script.TESTS_NOT_RUN)
    for entry in script.TESTS_NOT_RUN:
        rel, _, name = entry.partition("::")
        if entry == script.FROZEN_TEST:
            # Replaced in D058 by a test that builds no `test_frozen` item. The name is kept
            # deselected; if a test of that name returns, the reason given for it must too.
            assert name not in (ROOT / rel).read_text(encoding="utf-8")
            assert "not a test of this tree" in script.TESTS_NOT_RUN_WHY[entry]
            continue
        if entry == script.RECHECK_TEST:
            # Checked the recheck file from inside a file the recheck runs. The check is in
            # `tests/test_statute_mutants_report.py` since D106; the name is kept deselected so
            # that the set is the one the committed report was run with, and no test of that
            # name may come back to an engine-facing file.
            assert name not in (ROOT / rel).read_text(encoding="utf-8")
            assert "not a test of this tree" in script.TESTS_NOT_RUN_WHY[entry]
            assert rel in script.ENGINE_TESTS
            continue
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        assert not name or name in names, f"{entry} is not a test of this tree"
    # The engine-facing files exist; a renamed one would silently leave stage 1.
    assert all((ROOT / rel).exists() for rel in script.ENGINE_TESTS)
