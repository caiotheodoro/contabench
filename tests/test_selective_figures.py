"""One definition of the selective-prediction figures, and a registry of where each is carried
(DECISIONS.md D068). Scripted answers only; no model is called."""

from __future__ import annotations

import ast
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import selective_figures as registry  # noqa: E402

from contabench.analysis import selective  # noqa: E402
from contabench.analysis.selective import (  # noqa: E402
    ANSWERED,
    SELF_ABSTAINED,
    SelectiveRow,
    build_rows,
    chow_policy,
    evaluate_policy,
    h4_model_reading,
    h4_reading,
    public,
    risk_coverage,
    slp_under_abstention,
)
from contabench.calibration.calibrator import CalibratedChowPolicy, fit_val_cal_policy  # noqa: E402
from contabench.eval import loss  # noqa: E402
from contabench.eval.loss import (  # noqa: E402
    FISCAL_PROFILES,
    decompose_temporal_errors,
    score_predictions,
)
from contabench.generators.suite import generate_full_split  # noqa: E402
from contabench.harness.floors import run_floor_arm  # noqa: E402

FLOOR_ARMS = tuple(json.loads((ROOT / "MEASUREMENT_CARD.json").read_text(encoding="utf-8"))["arms"])
STRICT = FISCAL_PROFILES["audit_strict"]
CPA = Decimal("150.00")


@pytest.fixture(scope="module")
def dev():
    return generate_full_split("dev", seed=42, n_per_family=20)


def _row(i: int, error: str | None, confidence: float | None, value: str = "10000.00"):
    return SelectiveRow(
        task_id=f"t{i}",
        cluster_id=f"c{i}",
        family="scripted",
        value_brl=Decimal(value),
        truth_brl=Decimal("5000.00"),
        state=SELF_ABSTAINED if error is None else ANSWERED,
        signed_error_brl=None if error is None else Decimal(error),
        confidence=confidence,
    )


# ---------------------------------------------------------------------------
# The registry
# ---------------------------------------------------------------------------


def test_registry_is_current_and_no_result_carries_a_legacy_key() -> None:
    assert registry.OUT.read_text(encoding="utf-8") == registry.render(), (
        "run make selective-figures"
    )
    manifest = json.loads(registry.OUT.read_text(encoding="utf-8"))
    assert manifest["result_files_with_legacy_keys"] == {}
    assert all(c["legacy_keys_present"] == [] for c in manifest["carriers"])
    assert all(c["figures_present"] for c in manifest["carriers"])
    # No model has a selective-prediction figure while the pilot is withdrawn.
    assert manifest["model_figures_exist"] is bool(manifest["model_run_summaries"])
    statuses = {f["status"] for f in manifest["figures"]}
    assert statuses == {"registered", "secondary", "diagnostic"}
    functions = {f["function"] for f in manifest["figures"]}
    for name in functions:
        module, attr = (loss, name.rsplit(".", 1)[1]) if "." in name else (selective, name)
        assert callable(getattr(module, attr)), name


def test_registry_catches_a_result_written_by_the_deleted_scorer(tmp_path: Path) -> None:
    """Negative control: a summary with the old `nev` block is named, wherever it sits."""
    (tmp_path / "results" / "llm_runs").mkdir(parents=True)
    (tmp_path / "data" / "manifests").mkdir(parents=True)
    for rel, _answers, _by in registry.CARRIERS:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text((ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
    assert registry.build(tmp_path)["result_files_with_legacy_keys"] == {}
    old = {"audit_strict": {"nev": {"nev_brl": 12.5, "floor_mean_brl": 150.0}}}
    planted = tmp_path / "results" / "llm_runs" / "m_arm0_dev_s0_summary.json"
    planted.write_text(json.dumps(old), encoding="utf-8")
    built = registry.build(tmp_path)
    assert built["result_files_with_legacy_keys"] == {
        "results/llm_runs/m_arm0_dev_s0_summary.json": ["nev_brl", "floor_mean_brl"]
    }
    assert built["model_figures_exist"] is True
    assert registry.render(tmp_path) != registry.OUT.read_text(encoding="utf-8")


def test_every_selective_key_the_scorer_writes_is_in_the_registry(dev) -> None:
    items, _ = dev
    names = {f[0] for f in registry.FIGURES}
    score = score_predictions(items, run_floor_arm("stale_law", items), n_bootstrap=10)
    counts = {"policy", "n_items", "n_reviewed", "n_escalated_by_policy", "n_self_abstained"}
    assert set(score["nev"]) - counts <= names
    curve_counts = {"n_answers", "n_excluded_self_abstained", "n_without_confidence", "unit"}
    assert set(score["selective"]) - curve_counts <= names
    assert {"brier", "adaptive_ece_15"} <= set(score["calibration"]["metrics"])
    assert not set(registry.LEGACY_KEYS) & (set(score["nev"]) | set(score["selective"]))


# ---------------------------------------------------------------------------
# One definition: the scorer's blocks are the module's, and nothing else computes them
# ---------------------------------------------------------------------------


def test_scorer_blocks_are_the_modules_for_every_floor_and_profile(dev) -> None:
    items, _ = dev
    for arm in FLOOR_ARMS:
        preds = run_floor_arm(arm, items)
        rows = build_rows(items, preds)
        for name, profile in FISCAL_PROFILES.items():
            score = score_predictions(items, preds, name, n_bootstrap=10)
            expected = public(evaluate_policy(rows, selective.never_escalate, profile, CPA))
            assert score["nev"] == {"policy": "as_answered", **expected}, (arm, name)
            assert score["selective"] == public(risk_coverage(rows, profile)), (arm, name)
            assert score["calibration"] == selective.calibration_of_reported(rows), (arm, name)
            test = score["nev"]["nev_positive"]
            assert test is None or test["nev_above_zero"] is False, (arm, name)
            assert Decimal(score["nev"]["nev_high_brl"]) <= 0, (arm, name)


def test_no_second_definition_is_left_in_the_scorer_or_the_calibrator() -> None:
    """Negative control on the source: the deleted functions and the imputed 0.5 are gone."""
    assert not hasattr(loss, "risk_coverage_aurc") and not hasattr(loss, "net_economic_value")
    for rel in ("src/contabench/eval/loss.py", "src/contabench/calibration/calibrator.py"):
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        halves = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.IfExp)
            and isinstance(node.orelse, ast.Constant)
            and node.orelse.value == 0.5
        ]
        assert halves == [], f"{rel} still replaces a missing value by 0.5"


def test_score_does_not_depend_on_item_order_or_on_a_missing_confidence_being_half(dev) -> None:
    items, _ = dev
    preds = run_floor_arm("stale_law", items)
    silent = [p.model_copy(update={"confidence": None}) for p in preds]
    forward = score_predictions(items, silent, n_bootstrap=10)
    backward = score_predictions(items[::-1], silent[::-1], n_bootstrap=10)
    assert forward["selective"] == backward["selective"]
    assert forward["selective"]["n_without_confidence"] == len(items)
    # Nothing to calibrate: the block says so instead of scoring an invented 0.5.
    assert forward["calibration"]["metrics"] is None
    assert forward["calibration"]["n_answered_without_confidence"] == len(items)


def test_temporal_slp_counts_agree_and_abstention_is_neither_stale_nor_another_error(dev) -> None:
    items, trajectories = dev
    for arm in FLOOR_ARMS:
        preds = {p.task_id: p for p in run_floor_arm(arm, items)}
        scorer = decompose_temporal_errors(trajectories, preds)
        reading = slp_under_abstention(trajectories, preds)
        assert scorer["slp_count"] == reading["slp_count"], arm
        assert scorer["rfl_count"] == reading["rfl_count"], arm
        assert scorer["n_post_shift"] == reading["post_2025"]["n"], arm
        assert reading["slp_rate_legacy"] == f"{scorer['slp_rate']:.4f}", arm
    stale = {p.task_id: p for p in run_floor_arm("stale_law", items)}
    base = decompose_temporal_errors(trajectories, stale)
    half = dict(stale)
    for i, (task_id, pred) in enumerate(sorted(stale.items())):
        if i % 2:
            half[task_id] = pred.model_copy(update={"abstained": True, "predicted_tax_brl": None})
    mixed = decompose_temporal_errors(trajectories, half)
    assert 0 < mixed["n_post_shift_abstained"] < mixed["n_post_shift"]
    assert mixed["sef_count"] <= base["sef_count"] and mixed["slp_count"] < base["slp_count"]
    assert (
        mixed["slp_count"] + mixed["sef_count"] + mixed["n_post_shift_abstained"]
        <= mixed["n_post_shift"]
    )


# ---------------------------------------------------------------------------
# The Chow fit
# ---------------------------------------------------------------------------


def test_chow_fit_reads_only_answers_with_an_amount_and_a_stated_confidence(dev) -> None:
    items, _ = dev
    preds = run_floor_arm("stale_law", items)
    base = fit_val_cal_policy(items, preds, "audit_strict", CPA)
    assert base.n_fit == len(items) and base.n_fit_errors > 0
    assert base.n_excluded_no_confidence == base.n_excluded_self_abstained == 0

    # Rows the fit must not read: silent, abstained and unparseable copies of every third answer.
    changed = []
    for i, pred in enumerate(preds):
        if i % 3 == 0:
            changed.append(pred.model_copy(update={"confidence": None}))
        elif i % 3 == 1:
            changed.append(pred.model_copy(update={"abstained": True, "predicted_tax_brl": None}))
        else:
            changed.append(pred)
    kept_items = [it for i, it in enumerate(items) if i % 3 == 2]
    kept_preds = [p for i, p in enumerate(preds) if i % 3 == 2]
    partial = fit_val_cal_policy(items, changed, "audit_strict", CPA)
    alone = fit_val_cal_policy(kept_items, kept_preds, "audit_strict", CPA)
    assert (partial.temperature, partial.error_loss_ratio) == (
        alone.temperature,
        alone.error_loss_ratio,
    )
    assert partial.n_fit == len(kept_items)
    assert partial.n_excluded_no_confidence + partial.n_excluded_self_abstained == len(items) - len(
        kept_items
    )

    unparsed = [p.model_copy(update={"parsed_ok": False}) for p in preds]
    empty = fit_val_cal_policy(items, unparsed, "audit_strict", CPA)
    assert (empty.n_fit, empty.n_excluded_unparseable) == (0, len(items))
    assert (empty.temperature, empty.error_loss_ratio) == (1.0, 0.0)


def test_chow_fit_assumes_no_severity_when_no_error_was_seen(dev) -> None:
    items, _ = dev
    fit = fit_val_cal_policy(items, run_floor_arm("oracle_engine", items), "audit_strict", CPA)
    assert (fit.n_fit_errors, fit.error_loss_ratio) == (0, 0.0)
    assert fit.should_escalate(0.01, Decimal("10000000.00")) is False
    # An answer without a confidence is still escalated: by the policy wrapper, not by the fit.
    assert chow_policy(fit.should_escalate)(_row(0, "0.00", None)) is True


# ---------------------------------------------------------------------------
# H4 as worded after D068, on scripted answers
# ---------------------------------------------------------------------------


def _informative_rows(n: int = 40) -> list[SelectiveRow]:
    """Half the answers underpay by R$ 4,000 at confidence 0.2; the rest are right at 0.95."""
    return [_row(i, "-4000.00", 0.2) if i % 2 else _row(i, "0.00", 0.95) for i in range(n)]


def _chow(ratio: float = 0.07) -> CalibratedChowPolicy:
    return CalibratedChowPolicy(
        temperature=1.0, error_loss_ratio=ratio, cpa_cost_brl=CPA, profile_name="audit_strict"
    )


def test_h4_reading_holds_on_a_planted_informative_confidence_and_fails_on_its_controls() -> None:
    good = h4_model_reading(_informative_rows(), _chow().should_escalate, STRICT, CPA)
    assert good["zero_shot"]["class"] == "not_above_zero"
    assert good["zero_shot"]["n_reviewed"] == 0
    assert Decimal(good["recalibrated"]["nev_low_brl"]) > 0
    assert good["recalibrated_p"] < 0.01
    supported = h4_reading({"a": good, "b": good, "c": good})
    assert supported["h4_supported"] is True
    assert supported["n_zero_shot_not_above_zero"] == 3

    # Control 1: the confidence carries nothing, so the Chow policy reviews all or none.
    flat = [SelectiveRow(**{**r.__dict__, "confidence": 0.5}) for r in _informative_rows()]
    blind = h4_model_reading(flat, _chow().should_escalate, STRICT, CPA)
    assert Decimal(blind["recalibrated"]["nev_low_brl"]) <= 0
    assert h4_reading({"a": good, "b": good, "c": blind})["h4_supported"] is False
    assert h4_reading({"a": good, "b": good, "c": blind})["recalibrated_half_holds"] is False

    # Control 2: a model that abstains on its own errors already has NEV above zero zero-shot.
    own = [_row(i, None, None) if i % 2 else _row(i, "0.00", 0.95) for i in range(40)]
    self_aware = h4_model_reading(own, _chow().should_escalate, STRICT, CPA)
    assert self_aware["zero_shot"]["class"] == "not_identified"
    assert self_aware["zero_shot"]["nev_identified"] is False
    reading = h4_reading({"a": good, "b": self_aware, "c": self_aware})
    assert reading["zero_shot_half_holds"] is False and reading["h4_supported"] is False

    # Control 3: one cluster gives no test, so the second half cannot hold.
    lone = [SelectiveRow(**{**r.__dict__, "cluster_id": "one"}) for r in _informative_rows()]
    untested = h4_model_reading(lone, _chow().should_escalate, STRICT, CPA)
    assert untested["recalibrated_p"] is None
    assert h4_reading({"a": untested})["recalibrated_half_holds"] is False

    # Control 4: Holm. A p-value under the level alone is over it among enough models.
    weak = {**good, "recalibrated_p": 0.004}
    assert h4_reading({"a": weak})["recalibrated_half_holds"] is True
    assert h4_reading({"a": weak, "b": weak, "c": weak})["recalibrated_half_holds"] is False
    with pytest.raises(ValueError):
        h4_reading({})
