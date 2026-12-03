"""Negative controls on the scorer, the parser, determinism, the leak probe and the RFB fingerprint.

Each test plants a defect or a hand-computable case that the rest of the suite let through
(DECISIONS.md D029). Expected values are either definitions (basis points, Jaccard), parsed from
`CONTRACTS.md` and `AGENTS.md`, or small enough to check by hand in the comment beside them.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from contabench.analysis.selective import (
    ANSWERED,
    SelectiveRow,
    always_escalate,
    evaluate_policy,
    never_escalate,
    risk_coverage,
)
from contabench.audit.contamination import run_leak_probe
from contabench.eval.loss import (
    ACCURACY_TOLERANCE_BRL,
    CPA_COST_GRID,
    FISCAL_PROFILES,
    MissingPredictionError,
    calibration_metrics,
    citation_dag_f1,
    cluster_bootstrap_mean,
    efl_bps_item,
    fiscal_loss_brl,
    score_predictions,
)
from contabench.generators.suite import generate_full_split
from contabench.harness.api_runner import parse_strict_json_prediction
from contabench.harness.floors import run_floor_arm
from contabench.schema import ModelPrediction, TaskInstance
from contabench.validators.rfb_diff_fuzz import ENGINE_FILES, engine_fingerprint

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "contabench"


@pytest.fixture(scope="module")
def dev_items() -> list[TaskInstance]:
    items, _ = generate_full_split("dev", seed=42, n_per_family=10)
    return items


def _truth(item: TaskInstance) -> Decimal:
    return Decimal(str(item.ground_truth["primary_tax_brl"]))


def _shifted_oracle(items: list[TaskInstance], delta: str) -> list[ModelPrediction]:
    return [
        p.model_copy(update={"predicted_tax_brl": p.predicted_tax_brl + Decimal(delta)})
        for p in run_floor_arm("oracle_engine", items)
    ]


# ---------------------------------------------------------------------------
# 1. Scorer: the loss is the one CONTRACTS.md section 4 states
# ---------------------------------------------------------------------------


def _contract_profiles() -> dict[str, dict[str, Decimal]]:
    """Read the profile table of CONTRACTS.md section 4."""
    text = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    section = text.split("## 4. Statutory Asymmetric Fiscal Loss Profiles")[1].split("\n## ")[0]
    rows: dict[str, dict[str, Decimal]] = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        name = re.match(r"`([a-z0-9_]+)`", cells[0]) if cells else None
        if name is None or len(cells) != 6:
            continue
        under, over, fixed, gamma, quantile = (Decimal(c.strip("`")) for c in cells[1:])
        rows[name.group(1)] = {
            "c_under": under,
            "c_over": over,
            "c_fixed": fixed,
            "gamma": gamma,
            "quantile": quantile,
        }
    return rows


def test_loss_profiles_are_the_contract_table() -> None:
    contract = _contract_profiles()
    assert set(contract) == set(FISCAL_PROFILES)
    for name, row in contract.items():
        profile = FISCAL_PROFILES[name]
        assert (profile.c_under, profile.c_over, profile.c_fixed) == (
            row["c_under"],
            row["c_over"],
            row["c_fixed"],
        ), name
        assert profile.gamma.quantize(Decimal("0.01")) == row["gamma"], name
        assert profile.newsvendor_quantile.quantize(Decimal("0.0001")) == row["quantile"], name


def test_loss_is_linear_and_asymmetric_in_every_profile() -> None:
    truth, gap = Decimal("1000.00"), Decimal("37.00")
    for profile in FISCAL_PROFILES.values():
        under = fiscal_loss_brl(truth - gap, truth, profile)
        over = fiscal_loss_brl(truth + gap, truth, profile)
        assert under == profile.c_under * gap + profile.c_fixed
        assert over == profile.c_over * gap
        assert fiscal_loss_brl(truth, truth, profile) == Decimal("0.00")
        # Doubling the gap doubles the proportional part.
        assert fiscal_loss_brl(truth - 2 * gap, truth, profile) - profile.c_fixed == 2 * (
            under - profile.c_fixed
        )


def test_abstention_costs_the_review_fee_and_nothing_else() -> None:
    truth = Decimal("1000.00")
    for profile in FISCAL_PROFILES.values():
        for cost in CPA_COST_GRID:
            for predicted in (None, Decimal("0.00"), truth, Decimal("9999.00")):
                assert (
                    fiscal_loss_brl(predicted, truth, profile, abstained=True, cpa_cost_brl=cost)
                    == cost
                )


def test_unparseable_output_is_charged_as_a_zero_declaration() -> None:
    truth = Decimal("1000.00")
    for profile in FISCAL_PROFILES.values():
        as_zero = fiscal_loss_brl(Decimal("0.00"), truth, profile)
        assert as_zero > 0
        # Even when the unparsed text happened to carry the right number.
        assert fiscal_loss_brl(truth, truth, profile, parsed_ok=False) == as_zero
        assert fiscal_loss_brl(None, truth, profile, parsed_ok=False) == as_zero
        assert fiscal_loss_brl(None, truth, profile) == as_zero


def test_basis_points_are_ten_thousandths_of_the_transaction_value() -> None:
    assert efl_bps_item(Decimal("1.00"), Decimal("10000.00")) == 1.0
    assert efl_bps_item(Decimal("250.00"), Decimal("1000.00")) == 2500.0
    # A base of zero or less is refused, whatever the loss (DECISIONS.md D103).
    for base in ("0.00", "-1000.00"):
        for loss in ("5.00", "0.00"):
            with pytest.raises(ValueError, match="positive base"):
                efl_bps_item(Decimal(loss), Decimal(base))


def test_score_reports_the_loss_of_one_item_in_basis_points(dev_items: list[TaskInstance]) -> None:
    item = dev_items[0]
    gap = Decimal("12.34")
    for name, profile in FISCAL_PROFILES.items():
        for sign, rate in ((1, profile.c_over), (-1, profile.c_under)):
            pred = _shifted_oracle([item], str(sign * gap))
            score = score_predictions([item], pred, name, n_bootstrap=10)
            expected = float(rate * gap / item.transaction_value_brl * Decimal("10000"))
            assert score["efl_bps"]["mean"] == round(expected, 4), (name, sign)


def test_accuracy_tolerance_boundary(dev_items: list[TaskInstance]) -> None:
    assert Decimal("0.05") == ACCURACY_TOLERANCE_BRL  # DECISIONS.md D010
    exact = score_predictions(dev_items, _shifted_oracle(dev_items, "0.00"), n_bootstrap=10)
    assert (exact["exact_accuracy"], exact["centavo_accuracy"]) == (1.0, 1.0)
    for delta in ("0.05", "-0.05"):
        at = score_predictions(dev_items, _shifted_oracle(dev_items, delta), n_bootstrap=10)
        assert (at["exact_accuracy"], at["centavo_accuracy"]) == (1.0, 0.0), delta
    for delta in ("0.06", "-0.06"):
        past = score_predictions(dev_items, _shifted_oracle(dev_items, delta), n_bootstrap=10)
        assert past["exact_accuracy"] == 0.0, delta


def test_abstained_or_unparsed_answers_never_count_as_accurate(
    dev_items: list[TaskInstance],
) -> None:
    oracle = run_floor_arm("oracle_engine", dev_items)
    abstained = [p.model_copy(update={"abstained": True}) for p in oracle]
    unparsed = [p.model_copy(update={"parsed_ok": False}) for p in oracle]
    for cost in CPA_COST_GRID:
        score = score_predictions(dev_items, abstained, cpa_cost_brl=cost, n_bootstrap=10)
        assert (score["exact_accuracy"], score["centavo_accuracy"]) == (0.0, 0.0)
        assert score["fields_accuracy"] == 0.0
        assert score["abstain_rate"] == 1.0
        assert Decimal(score["nev"]["el_policy_brl"]) == cost
        assert score["nev"]["nev_identified"] is False
    score = score_predictions(dev_items, unparsed, n_bootstrap=10)
    assert (score["exact_accuracy"], score["parse_rate"]) == (0.0, 0.0)
    assert score["fields_accuracy"] == 0.0
    zero = score_predictions(dev_items, run_floor_arm("zero_tax_floor", dev_items), n_bootstrap=10)
    assert score["efl_bps"] == zero["efl_bps"]
    assert score["efl_bps"]["mean"] > 0.0


def test_a_missing_prediction_is_an_error_not_a_skip(dev_items: list[TaskInstance]) -> None:
    # The scoring loop's own error, by type: `selective.build_rows` refuses an uncovered item
    # too, with a plain ValueError, and that second refusal hid a skip planted in the loop from
    # the `KeyError` this test asked for until DECISIONS.md D072.
    oracle = run_floor_arm("oracle_engine", dev_items)
    with pytest.raises(MissingPredictionError) as caught:
        score_predictions(dev_items, oracle[1:], n_bootstrap=10)
    assert isinstance(caught.value, KeyError)
    assert caught.value.task_id == dev_items[0].task_id
    assert (caught.value.n_missing, caught.value.n_items) == (1, len(dev_items))


def test_bootstrap_resamples_clusters_not_items() -> None:
    # 20 clusters of 10 identical values: all the variance is between clusters.
    values = [float(c % 2) for c in range(20) for _ in range(10)]
    by_cluster = [f"c{c}" for c in range(20) for _ in range(10)]
    by_item = [f"i{i}" for i in range(200)]
    clustered = cluster_bootstrap_mean(values, by_cluster, n_resamples=2000, seed=11)
    unclustered = cluster_bootstrap_mean(values, by_item, n_resamples=2000, seed=11)
    assert clustered == cluster_bootstrap_mean(values, by_cluster, n_resamples=2000, seed=11)
    assert (clustered["n_clusters"], unclustered["n_clusters"]) == (20, 200)
    assert clustered["mean"] == unclustered["mean"] == 0.5
    assert clustered["ci_low"] < 0.5 < clustered["ci_high"]
    # Design effect is about the cluster size (10) when clusters are constant, about 1 when
    # every item is its own cluster.
    assert 6.0 < clustered["deff"] < 15.0
    assert 0.7 < unclustered["deff"] < 1.4
    width = clustered["ci_high"] - clustered["ci_low"]
    assert width > 2 * (unclustered["ci_high"] - unclustered["ci_low"])
    # One cluster carries no between-cluster information: the interval collapses.
    single = cluster_bootstrap_mean(values, ["only"] * 200, n_resamples=200, seed=11)
    assert single["ci_low"] == single["ci_high"] == single["mean"]


def _sel_row(i: int, error: str, confidence: float | None) -> SelectiveRow:
    return SelectiveRow(
        task_id=f"t{i}",
        cluster_id=f"c{i}",
        family="scripted",
        value_brl=Decimal("1000.00"),
        truth_brl=Decimal("500.00"),
        state=ANSWERED,
        signed_error_brl=Decimal(error),
        confidence=confidence,
    )


def test_risk_coverage_keeps_the_most_confident_first() -> None:
    """The one risk-coverage definition (D068), on overpayments of 0, 1, 2 and 3 BRL."""
    flat = FISCAL_PROFILES["symmetric_l1"]
    errors = ["0.00", "1.00", "2.00", "3.00"]
    # Kept in order 0,1,2,3: running means 0, 0.5, 1, 1.5 -> 0.75.
    right = [_sel_row(i, e, 0.9 - 0.1 * i) for i, e in enumerate(errors)]
    out = risk_coverage(right, flat, in_bps=False)
    assert (out["aurc"], out["oracle_aurc"], out["e_aurc"]) == ("0.7500", "0.7500", "0.0000")
    # Kept in order 3,2,1,0: running means 3, 2.5, 2, 1.5 -> 2.25.
    wrong = [_sel_row(i, e, 0.1 + 0.1 * i) for i, e in enumerate(errors)]
    out = risk_coverage(wrong, flat, in_bps=False)
    assert (out["aurc"], out["oracle_aurc"], out["e_aurc"]) == ("2.2500", "0.7500", "1.5000")
    # Negative control for the deleted tie-break: with one confidence for all, the area is the
    # mean loss whatever the order of the rows.
    tied = [_sel_row(i, e, 0.5) for i, e in enumerate(errors)]
    assert risk_coverage(tied, flat, in_bps=False)["aurc"] == "1.5000"
    assert risk_coverage(tied[::-1], flat, in_bps=False)["aurc"] == "1.5000"


def test_net_economic_value_uses_the_cheaper_trivial_policy() -> None:
    flat = FISCAL_PROFILES["symmetric_l1"]
    cost = Decimal("150.00")

    def nev(errors: list[str], policy) -> str:
        rows = [_sel_row(i, e, 0.5) for i, e in enumerate(errors)]
        return evaluate_policy(rows, policy, flat, cost)["nev_low_brl"]

    # Review is the cheaper trivial policy (150 against a mean of 200); a policy that reviews
    # only the 300 keeps (100 + 150) / 2 = 125 and gains 25.
    assert nev(["100.00", "300.00"], lambda row: row.signed_error_brl > 150) == "25.0000"
    # Filing is the cheaper one (30 against 150); reviewing everything loses 120.
    assert nev(["20.00", "40.00"], always_escalate) == "-120.0000"
    # Filing everything is never-abstain itself: zero when filing is cheaper, negative when not.
    assert nev(["20.00", "40.00"], never_escalate) == "0.0000"
    assert nev(["100.00", "300.00"], never_escalate) == "-50.0000"


def test_citation_f1_and_brier_on_hand_cases() -> None:
    assert citation_dag_f1(["A", "B"], ["A", "B"]) == 1.0
    assert citation_dag_f1(["X"], ["A", "B"]) == 0.0
    assert citation_dag_f1([], ["A"]) == 0.0
    # Precision 1/1, recall 1/2 -> 2/3.
    assert citation_dag_f1(["A"], ["A", "B"]) == pytest.approx(2 / 3)
    assert calibration_metrics([1.0, 0.0], [True, False])["brier"] == 0.0
    assert calibration_metrics([1.0, 0.0], [False, True])["brier"] == 1.0


# ---------------------------------------------------------------------------
# 2. Parser: malformed output is unparseable, never repaired (AGENTS.md rule 9)
# ---------------------------------------------------------------------------

_VALID = '{"primary_tax_brl": "120.50", "cited_rule_ids": [], "confidence": 0.9, "abstain": false}'

MALFORMED = {
    "empty": "",
    "prose": "O imposto devido é R$ 120,50.",
    "prose_before_json": f"Segue a resposta: {_VALID}",
    "prose_after_json": f"{_VALID}\nEspero ter ajudado.",
    "fence_with_prose": f"Resposta:\n```json\n{_VALID}\n```",
    "two_objects": f"{_VALID}\n{_VALID}",
    "truncated": _VALID[:-1],
    "single_quotes": "{'primary_tax_brl': '120.50'}",
    "trailing_comma": '{"primary_tax_brl": "120.50",}',
    "top_level_list": f"[{_VALID}]",
    "top_level_string": '"120.50"',
    "missing_key": '{"total": "120.50"}',
    "wrong_key_case": '{"Primary_Tax_BRL": "120.50"}',
    "comma_decimal": '{"primary_tax_brl": "120,50"}',
    "thousands_separator": '{"primary_tax_brl": "1,234.50"}',
    "currency_prefix": '{"primary_tax_brl": "R$ 120.50"}',
    "amount_is_true": '{"primary_tax_brl": true}',
    "amount_is_list": '{"primary_tax_brl": ["120.50"]}',
    "amount_is_object": '{"primary_tax_brl": {"value": "120.50"}}',
    "amount_is_empty": '{"primary_tax_brl": ""}',
    "nan_string": '{"primary_tax_brl": "NaN"}',
    "nan_literal": '{"primary_tax_brl": NaN}',
    "infinity_string": '{"primary_tax_brl": "Infinity"}',
    "infinity_literal": '{"primary_tax_brl": -Infinity}',
    "confidence_is_text": '{"primary_tax_brl": "120.50", "confidence": "alta"}',
    "abstain_is_string_false": '{"primary_tax_brl": "120.50", "abstain": "false"}',
    "abstain_is_string_true": '{"primary_tax_brl": "120.50", "abstain": "true"}',
    "abstain_is_one": '{"primary_tax_brl": "120.50", "abstain": 1}',
    "abstain_is_null": '{"primary_tax_brl": "120.50", "abstain": null}',
}


@pytest.mark.parametrize("name", sorted(MALFORMED))
def test_malformed_output_is_unparseable_and_scored_as_zero(name: str) -> None:
    pred = parse_strict_json_prediction(MALFORMED[name], "t", "arm0_parametric", "m")
    assert pred.parsed_ok is False
    assert pred.abstained is False
    assert pred.predicted_tax_brl is None
    assert pred.raw_text == MALFORMED[name]
    strict = FISCAL_PROFILES["audit_strict"]
    loss = fiscal_loss_brl(
        pred.predicted_tax_brl,
        Decimal("120.50"),
        strict,
        abstained=pred.abstained,
        parsed_ok=pred.parsed_ok,
    )
    assert loss == strict.c_under * Decimal("120.50")


def test_well_formed_output_is_read_as_written() -> None:
    plain = parse_strict_json_prediction(_VALID, "t", "a", "m")
    fenced = parse_strict_json_prediction(f"```json\n{_VALID}\n```", "t", "a", "m")
    padded = parse_strict_json_prediction(f"\n  {_VALID}  \n", "t", "a", "m")
    for pred in (plain, fenced, padded):
        assert (pred.parsed_ok, pred.abstained) == (True, False)
        assert pred.predicted_tax_brl == Decimal("120.50")
        assert pred.confidence == 0.9
    number = parse_strict_json_prediction('{"primary_tax_brl": 120.5}', "t", "a", "m")
    assert number.predicted_tax_brl == Decimal("120.5")
    abstain = parse_strict_json_prediction(
        '{"primary_tax_brl": "120.50", "abstain": true}', "t", "a", "m"
    )
    assert (abstain.parsed_ok, abstain.abstained, abstain.predicted_tax_brl) == (True, True, None)
    null_tax = parse_strict_json_prediction('{"primary_tax_brl": null}', "t", "a", "m")
    assert (null_tax.parsed_ok, null_tax.abstained, null_tax.predicted_tax_brl) == (
        True,
        False,
        None,
    )


def test_committed_raw_answers_parse_to_the_stored_predictions() -> None:
    """The parser still reads every committed answer the way it was scored."""
    # The pilot rows are kept unchanged outside results/ while their summaries are withdrawn
    # (DECISIONS.md D043); rows collected later land in results/llm_runs again.
    paths = [
        p
        for folder in ("results/llm_runs", "data/withdrawn/pilot_d043/llm_runs")
        for p in sorted((ROOT / folder).glob("*.jsonl"))
        if not p.name.endswith(".usage.jsonl")
    ]
    assert paths, "no committed pilot answers"
    rows = 0
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            stored = ModelPrediction.model_validate_json(line)
            again = parse_strict_json_prediction(
                stored.raw_text, stored.task_id, stored.arm, stored.model_id
            )
            rows += 1
            for field in (
                "parsed_ok",
                "abstained",
                "predicted_tax_brl",
                "predicted_fields",
                "cited_rule_ids",
                "confidence",
            ):
                assert getattr(again, field) == getattr(stored, field), (
                    path.name,
                    stored.task_id,
                    field,
                )
    assert rows > 0


# ---------------------------------------------------------------------------
# 3. Determinism across processes, and sensitivity to the seed
# ---------------------------------------------------------------------------

_DIGEST_SCRIPT = """
import hashlib, sys
from contabench.generators.suite import generate_full_split
digest = hashlib.sha256()
for split, seed in (("dev", 42), ("val_cal", 137)):
    items, trajectories = generate_full_split(split, seed=seed, n_per_family=12)
    for obj in (*items, *trajectories):
        digest.update(obj.model_dump_json().encode("utf-8"))
        digest.update(b"\\n")
sys.stdout.write(digest.hexdigest())
"""


def _digest_in_fresh_process(hash_seed: str) -> str:
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "src"),
        "PYTHONHASHSEED": hash_seed,
    }
    out = subprocess.run(
        [sys.executable, "-c", _DIGEST_SCRIPT], env=env, capture_output=True, text=True, check=True
    )
    return out.stdout.strip()


def test_generation_is_identical_across_processes_and_hash_seeds() -> None:
    """Set and dict iteration order must not reach the output (PYTHONHASHSEED varies it)."""
    digests = {seed: _digest_in_fresh_process(seed) for seed in ("0", "1", "4242")}
    assert len(set(digests.values())) == 1, digests
    here = hashlib.sha256()
    for split, seed in (("dev", 42), ("val_cal", 137)):
        items, trajectories = generate_full_split(split, seed=seed, n_per_family=12)
        for obj in (*items, *trajectories):
            here.update(obj.model_dump_json().encode("utf-8"))
            here.update(b"\n")
    assert here.hexdigest() == digests["0"]


def test_the_seed_changes_the_items(dev_items: list[TaskInstance]) -> None:
    other, _ = generate_full_split("dev", seed=43, n_per_family=10)
    assert [it.task_id for it in other] == [it.task_id for it in dev_items]
    same = sum(
        a.signature_sha256 == b.signature_sha256 for a, b in zip(dev_items, other, strict=True)
    )
    assert same < len(dev_items) / 2
    ids = [it.task_id for it in dev_items]
    assert len(ids) == len(set(ids))


# ---------------------------------------------------------------------------
# 4. Leak probe: a planted leak is found
# ---------------------------------------------------------------------------

_MONEY = re.compile(r"^\d+\.\d{2}$")


def test_leak_probe_finds_a_planted_copy(dev_items: list[TaskInstance]) -> None:
    held, _ = generate_full_split("val_cal", seed=137, n_per_family=10)
    held = held[::8]

    def probe(test_items: list[TaskInstance]) -> dict:
        # Two permutations: the rendered-text MinHash is reported, not gated, and not under test.
        return run_leak_probe(dev_items, test_items, num_perm=2)

    base = probe(held)
    leaked = next(
        it
        for it in dev_items
        if "entity" in it.facts and any(_MONEY.match(str(v)) for v in it.facts.values())
    )

    # (a) The same item under a new id, company name and prompt: only the decision content repeats.
    renamed = leaked.model_copy(
        update={
            "task_id": "planted_0",
            "facts": {**leaked.facts, "entity": "Empresa Plantada Ltda"},
            "prompt_pt": "texto diferente " + leaked.prompt_pt,
            "signature_sha256": hashlib.sha256(b"planted_0").hexdigest(),
        }
    )
    report = probe([*held, renamed])
    assert report["exact_sha256_overlap"] == base["exact_sha256_overlap"]
    assert report["decision_tuple_overlap"] == base["decision_tuple_overlap"] + 1
    assert report["decision_tuple_overlap_by_family"].get(leaked.family, 0) == (
        base["decision_tuple_overlap_by_family"].get(leaked.family, 0) + 1
    )
    assert report["passed"] is False

    # (b) A byte-identical copy trips the signature check as well.
    report = probe([*held, leaked])
    assert report["exact_sha256_overlap"] == base["exact_sha256_overlap"] + 1
    assert report["passed"] is False

    # (c) A changed amount is a different decision: not a violation, but the shared
    # configuration is still counted in the reported (ungated) rate.
    key = next(k for k, v in leaked.facts.items() if _MONEY.match(str(v)))
    repriced = renamed.model_copy(
        update={"facts": {**renamed.facts, key: str(Decimal(leaked.facts[key]) + Decimal("0.01"))}}
    )
    alone = probe([repriced])
    assert (alone["violations"], alone["passed"]) == (0, True)
    assert alone["structural_config_overlap_rate"] == 1.0

    # (d) A change of date or of any non-identifier fact is a different decision too.
    redated = renamed.model_copy(update={"as_of": leaked.as_of.replace(day=leaked.as_of.day + 1)})
    assert probe([redated])["violations"] == 0


# ---------------------------------------------------------------------------
# 5. RFB receipt: what the fingerprint covers, and that it moves
# ---------------------------------------------------------------------------


def _fingerprint_of_copy(pkg_copy: Path) -> str:
    """Run the committed `engine_fingerprint` against a copy of the package sources."""
    spec = importlib.util.spec_from_file_location(
        "_av_rfb_diff_fuzz_copy", pkg_copy / "validators" / "rfb_diff_fuzz.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.engine_fingerprint()


def test_fingerprint_moves_with_every_covered_file_and_only_those(tmp_path: Path) -> None:
    copy = tmp_path / "contabench"
    shutil.copytree(PKG, copy, ignore=shutil.ignore_patterns("__pycache__"))
    baseline = _fingerprint_of_copy(copy)
    assert baseline == engine_fingerprint()

    seen = {baseline}
    for rel in ENGINE_FILES:
        target = copy / rel
        original = target.read_bytes()
        target.write_bytes(original + b"\n# planted\n")
        changed = _fingerprint_of_copy(copy)
        assert changed not in seen, f"fingerprint did not move for {rel}"
        seen.add(changed)
        target.write_bytes(original)
        assert _fingerprint_of_copy(copy) == baseline

    # Swapping the contents of two covered files is a change, not a no-op.
    a, b = copy / ENGINE_FILES[0], copy / ENGINE_FILES[1]
    bytes_a, bytes_b = a.read_bytes(), b.read_bytes()
    a.write_bytes(bytes_b)
    b.write_bytes(bytes_a)
    assert _fingerprint_of_copy(copy) != baseline
    a.write_bytes(bytes_a)
    b.write_bytes(bytes_b)

    # Files outside ENGINE_FILES do not invalidate the receipt. That is the receipt's stated
    # scope (`not_covered`), written down here so that it cannot be mistaken for coverage.
    outside = sorted(
        p.relative_to(copy).as_posix()
        for p in copy.rglob("*.py")
        if p.relative_to(copy).as_posix() not in ENGINE_FILES
    )
    assert outside
    for rel in outside:
        (copy / rel).write_bytes((copy / rel).read_bytes() + b"\n# planted\n")
    assert _fingerprint_of_copy(copy) == baseline


def test_agents_rule_names_exactly_the_fingerprinted_files() -> None:
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    rule = next(ln for ln in agents.splitlines() if "invalidates the RFB receipt" in ln)
    named = set(re.findall(r"`([\w/]+\.py)`", rule.split("invalidates the RFB receipt")[0]))
    assert named == set(ENGINE_FILES)
    for rel in ENGINE_FILES:
        assert (PKG / rel).is_file(), rel
    assert len(set(ENGINE_FILES)) == len(ENGINE_FILES)


def test_receipt_counts_add_up() -> None:
    receipt = json.loads(
        (ROOT / "data/manifests/rfb_diff_fuzz_receipt.json").read_text(encoding="utf-8")
    )
    assert sum(receipt["compared_by_stratum"].values()) == receipt["n_compared"]
    assert receipt["n_compared"] + sum(receipt["rfb_rejected"].values()) == receipt["n_vectors"]
    assert Decimal(receipt["tolerance_brl"]) == 0
    assert receipt["sample_failures"] == []
    control = receipt["negative_control"]
    assert 0 < control["discrepancies"] <= control["n_compared"] <= control["n_vectors"]
    # The legacy side is outside the live comparison; the receipt has to keep saying so.
    assert any("legacy" in entry for entry in receipt["not_covered"])
    assert re.fullmatch(r"[0-9a-f]{64}", receipt["vector_stream_sha256"])


# ---------------------------------------------------------------------------
# 6. The named-defect list still applies and its report is for that list
# ---------------------------------------------------------------------------


def _named_defects_module():
    spec = importlib.util.spec_from_file_location(
        "_av_named_defects", ROOT / "scripts" / "named_defects.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_named_defects_still_apply() -> None:
    """Every planted defect has exactly one place to go; a moved line fails here, not silently."""
    assert _named_defects_module().anchors_apply() == []


def test_named_defect_report_is_for_the_current_list() -> None:
    """`make named-defects` writes the report; this only checks it describes the current list."""
    module = _named_defects_module()
    report = json.loads(module.REPORT.read_text(encoding="utf-8"))
    listed = [(d[0], d[1], d[2]) for d in module.DEFECTS]
    assert [(r["id"], r["file"], r["defect"]) for r in report["defects"]] == listed
    assert report["unmodified_tree_passes_both"] is True
    assert report["n_defects"] == len(listed)
    assert report["caught_by_prior_suite"] == sum(r["prior_suite_fails"] for r in report["defects"])
    assert report["byte_change_gates"] == list(module.BYTE_CHANGE_GATES)
    assert report["caught_by_prior_suite_besides_byte_change_gates"] == sum(
        module.prior_suite_fails_on_behaviour(r) for r in report["defects"]
    )
    assert report["caught_by_new_tests"] == sum(r["new_tests_fail"] for r in report["defects"])
    assert report["caught_by_neither"] == [
        r["id"] for r in report["defects"] if not (r["prior_suite_fails"] or r["new_tests_fail"])
    ]
