"""Decision function on planted effects: intervals, exact permutation, every outcome, wording."""

from __future__ import annotations

import itertools
import json
import math
import random
import re
from fractions import Fraction as F
from pathlib import Path
from statistics import NormalDist

import pytest

from contabench.analysis import planted
from contabench.analysis.confirmatory import (
    CONDITIONS,
    OUTCOME_WORDING,
    ROW_FIELDS,
    SCORED_YEARS,
    AnswerRow,
    Outcome,
    cluster_t_interval,
    decide,
    dumps_result,
    exact_sign_flip_test,
    load_rows,
    main,
    parse_row,
    procedure_sha256,
    removal_bounds,
    render_decision_entry,
    t_cdf,
    t_quantile,
)

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "data" / "manifests" / "confirmatory_planted_effects.json"

# ---------------------------------------------------------------------------
# Student-t and the cluster-t interval
# ---------------------------------------------------------------------------


def test_t_quantile_matches_closed_forms() -> None:
    for p in (0.9, 0.975, 0.995):
        # 1 degree of freedom is the Cauchy distribution; 2 has an algebraic quantile.
        assert t_quantile(p, 1) == pytest.approx(math.tan(math.pi * (p - 0.5)), rel=1e-10)
        assert t_quantile(p, 2) == pytest.approx(
            (2 * p - 1) / math.sqrt(2 * p * (1 - p)), rel=1e-10
        )
        assert t_quantile(1 - p, 7) == -t_quantile(p, 7)
    assert t_quantile(0.975, 10**7) == pytest.approx(NormalDist().inv_cdf(0.975), abs=1e-6)
    for df in (1, 3, 13, 71, 143, 287):
        assert t_cdf(t_quantile(0.975, df), df) == pytest.approx(0.975, abs=1e-12)
        if df > 1:
            assert t_quantile(0.975, df) < t_quantile(0.975, df - 1)


def test_cluster_t_interval_by_hand() -> None:
    values = [F(0), F(1, 3), F(2, 3), F(1)]
    interval = cluster_t_interval(values)
    assert interval.mean == F(1, 2)
    # Sample variance 5/27 over 4 clusters.
    se = math.sqrt(5 / 27 / 4)
    assert interval.se == pytest.approx(se, rel=1e-12)
    assert interval.high - 0.5 == pytest.approx(t_quantile(0.975, 3) * se, rel=1e-12)
    assert interval.low + interval.high == pytest.approx(1.0, abs=1e-12)
    assert not interval.degenerate


def test_cluster_t_interval_refuses_one_cluster_and_floats() -> None:
    with pytest.raises(ValueError):
        cluster_t_interval([F(1, 2)])
    with pytest.raises(TypeError):
        cluster_t_interval([0.5, 0.25])  # type: ignore[list-item]
    flat = cluster_t_interval([F(0)] * 10)
    assert flat.degenerate and flat.low == flat.high == 0.0


# ---------------------------------------------------------------------------
# Exact sign-flip permutation
# ---------------------------------------------------------------------------


def _brute_force(diffs: list[F]) -> tuple[F, F]:
    observed = sum(diffs)
    greater = two_sided = 0
    for signs in itertools.product((1, -1), repeat=len(diffs)):
        total = sum(s * d for s, d in zip(signs, diffs, strict=True))
        greater += total >= observed
        two_sided += abs(total) >= abs(observed)
    return F(two_sided, 2 ** len(diffs)), F(greater, 2 ** len(diffs))


def test_permutation_equals_full_enumeration() -> None:
    rng = random.Random(5)
    for _ in range(40):
        n = rng.randint(1, 11)
        diffs = [F(rng.randint(-9, 9), rng.choice((1, 3, 9, 18))) for _ in range(n)]
        result = exact_sign_flip_test(diffs)
        two_sided, greater = _brute_force(diffs)
        assert F(result["p_two_sided"]) == two_sided
        assert F(result["p_greater"]) == greater


def test_permutation_smallest_p_is_set_by_non_zero_trajectories() -> None:
    # k non-zero differences of one sign: two of the 2^k assignments are as extreme.
    for k, zeros in ((5, 9), (6, 1)):
        result = exact_sign_flip_test([F(1, 3)] * k + [F(0)] * zeros)
        assert F(result["p_two_sided"]) == F(2, 2**k)
        assert (result["n_positive"], result["n_negative"], result["n_zero"]) == (k, 0, zeros)
    assert exact_sign_flip_test([F(1, 9), F(-1, 9)] + [F(0)] * 5)["p_two_sided"] == "1"
    assert exact_sign_flip_test([F(0)] * 4)["p_two_sided"] == "1"


def test_permutation_is_exact_at_the_planned_size_and_never_approximates() -> None:
    rng = random.Random(7)
    diffs = [F(rng.randint(0, 9) - rng.randint(0, 3), 9) for _ in range(144)]
    p = F(exact_sign_flip_test(diffs)["p_two_sided"])
    assert 0 < p <= 1
    # The denominator divides 2^n: every assignment was counted, none sampled.
    assert (2**144) % p.denominator == 0
    assert exact_sign_flip_test(list(reversed(diffs)))["p_two_sided"] == str(p)
    with pytest.raises(ValueError, match="refusing to approximate"):
        exact_sign_flip_test([F(1, 10**7 + 1), F(1, 10**7)])


def test_permutation_detects_a_planted_shift_and_not_a_null() -> None:
    rng = random.Random(3)
    shifted = [F(rng.randint(0, 9), 9) - F(rng.randint(0, 2), 9) for _ in range(72)]
    null = [F(rng.randint(0, 9), 9) - F(rng.randint(0, 9), 9) for _ in range(72)]
    assert F(exact_sign_flip_test(shifted)["p_two_sided"]) < F(1, 1000)
    assert F(exact_sign_flip_test(null)["p_two_sided"]) > F(1, 20)


def test_removal_bounds_are_the_linear_combination() -> None:
    x = [F(k % 4 + 6, 9) for k in range(40)]
    removes_most = [v / 10 for v in x]
    removes_none = list(x)
    assert removal_bounds(x, removes_most, F(1, 2))["lower_bound_of_removal_above_threshold"]
    assert removal_bounds(x, removes_none, F(2, 3))["upper_bound_of_removal_below_threshold"]
    assert not removal_bounds(x, removes_none, F(1, 2))["lower_bound_of_removal_above_threshold"]
    with pytest.raises(ValueError):
        removal_bounds(x, x[:-1], F(1, 2))


# ---------------------------------------------------------------------------
# Rows and scripted policies
# ---------------------------------------------------------------------------

N_TRAJ = 24


def _rows(
    model: str,
    condition: str,
    stale,
    anticipation=lambda i, r: False,
    n: int = N_TRAJ,
    years=(2025, 2026, *SCORED_YEARS),
    correct_2025=lambda i, r: True,
) -> list[AnswerRow]:
    """Rows for one model and condition; `stale(i, year, r)` and `anticipation(i, r)` plant."""
    out = []
    for i in range(n):
        for year in years:
            for r in range(3):
                is_stale = year in SCORED_YEARS and stale(i, year, r)
                is_antic = year == 2025 and anticipation(i, r)
                out.append(
                    AnswerRow(
                        model=model,
                        condition=condition,
                        trajectory_id=f"val_cal_TRAJ_{i:04d}",
                        cell_id=f"cell{i % 6}",
                        as_of_year=year,
                        repeat=r,
                        treated=True,
                        stale=is_stale,
                        anticipation=is_antic,
                        correct=correct_2025(i, r) if year == 2025 else not is_stale,
                    )
                )
    return out


def never(i, year, r):
    return False


def always(i, year, r):
    return True


def share(numerator: int, denominator: int):
    """Stale on trajectories i with i % denominator < numerator, at every scored date."""
    return lambda i, year, r: i % denominator < numerator


def _base(model: str, closed, anticipation=lambda i, r: False, statute=never, **kw):
    return _rows(model, "A0", closed, anticipation, **kw) + _rows(model, "A1b", statute, **kw)


def _directional(result, model: str, condition: str = "A0") -> F:
    return F(result["models"][model]["conditions"][condition]["directional"]["mean"])


def test_scripted_policies_score_zero_one_zero_zero_minus_one() -> None:
    """The registered quantity is 0 for every policy that ignores the date."""
    policies = {
        "oracle": (never, lambda i, r: False),
        "stale_law": (always, lambda i, r: False),
        "copy_dados": (never, lambda i, r: False),
        "sum_every_listed_tax": (always, lambda i, r: True),
        "anticipate_2033": (never, lambda i, r: True),
    }
    expected = {
        "oracle": 0,
        "stale_law": 1,
        "copy_dados": 0,
        "sum_every_listed_tax": 0,
        "anticipate_2033": -1,
    }
    for name, (stale, anticipation) in policies.items():
        result = decide(_base(name, stale, anticipation), [name], extension_used=False)
        assert _directional(result, name) == expected[name], name
    # A model that adds every listed tax at every date has a stale rate of 1 and no claim.
    summed = decide(_base("m", always, lambda i, r: True), ["m"], extension_used=True)
    assert summed["outcome"] == Outcome.DIRECTION_FIRED
    assert "date-insensitive summation" in summed["consequence"]
    stale = decide(_base("m", always), ["m"], extension_used=False)
    assert stale["outcome"] == Outcome.ABLATIONS_PENDING
    assert decide(_base("m", never), ["m"], False)["outcome"] == (
        Outcome.K1_FIRED_STATUTE_AT_CEILING
    )


def _with_ablations(model: str, closed, c1, c2, c3) -> list[AnswerRow]:
    return (
        _base(model, closed)
        + _rows(model, "C1", c1)
        + _rows(model, "C2", c2)
        + _rows(model, "C3", c3)
    )


HALF = share(1, 2)  # stale on half of the trajectories: rate 0.5, lower bound well above 0.10
FEW = share(1, 12)  # stale on 2 of 24: neither bound decides K1
TWELFTH = share(1, 12)  # at 400 trajectories: K1 passes, lower bound stays under 0.10


def _planted_outcomes() -> dict[Outcome, dict]:
    """One planted data set per outcome. Deterministic; no random draw."""
    # Removes the effect on half of the stale trajectories and leaves the rest: removal is
    # one half at the point and neither bound settles it.
    on_half_of_them = share(1, 4)
    cases = {
        Outcome.INSTRUMENT_SUPPRESSING: (
            _base("m", never) + _rows("m", "S0", HALF, years=SCORED_YEARS),
            False,
        ),
        Outcome.K1_EXTEND: (_base("m", FEW), False),
        Outcome.K1_FIRED_BY_DEFAULT: (_base("m", FEW), True),
        Outcome.K1_FIRED_STATUTE_AT_CEILING: (_base("m", never), False),
        Outcome.K1_FIRED_STATUTE_NOT_AT_CEILING: (_base("m", never, statute=HALF), False),
        Outcome.DIRECTION_FIRED: (_base("m", HALF, lambda i, r: i % 2 == 0), False),
        Outcome.K2_GATE_CLOSED_EXTEND: (_base("m", TWELFTH, n=400), False),
        Outcome.K2_GATE_CLOSED_FINAL: (_base("m", TWELFTH, n=400), True),
        Outcome.ABLATIONS_PENDING: (_base("m", HALF), False),
        Outcome.K2_FIRED: (_with_ablations("m", HALF, never, HALF, never), False),
        Outcome.K2_OPEN: (_with_ablations("m", HALF, on_half_of_them, HALF, never), False),
        Outcome.CONTROL_REWRITTEN: (_with_ablations("m", HALF, HALF, HALF, HALF), False),
        Outcome.CONTROL_OPEN: (_with_ablations("m", HALF, HALF, HALF, on_half_of_them), False),
        Outcome.TEMPORAL_KNOWLEDGE_GAP: (_with_ablations("m", HALF, HALF, HALF, never), False),
    }
    return {
        outcome: decide(rows, ["m"], extension_used=used) for outcome, (rows, used) in cases.items()
    }


def test_every_outcome_is_reached_by_a_planted_effect_and_has_fixed_wording() -> None:
    results = _planted_outcomes()
    assert set(results) == set(Outcome) == set(OUTCOME_WORDING)
    for outcome, result in results.items():
        assert result["outcome"] == outcome.value, outcome
        wording = OUTCOME_WORDING[outcome]
        assert result["verdict"] == wording["verdict"].format(models="m")
        assert result["consequence"] == wording["consequence"].format(models="m")
        entry = render_decision_entry(result)
        assert result["verdict"] in entry and result["consequence"] in entry
        assert result["procedure_sha256"] in entry
        json.loads(dumps_result(result))


def test_wording_takes_model_names_only_and_writes_both_branches() -> None:
    for outcome, wording in OUTCOME_WORDING.items():
        assert set(wording) == {"verdict", "consequence"}
        for text in wording.values():
            assert set(re.findall(r"\{(\w*)\}", text)) <= {"models"}, outcome
            assert not re.search(r"\b(TBD|TODO)\b", text)
    positive = OUTCOME_WORDING[Outcome.TEMPORAL_KNOWLEDGE_GAP]["consequence"]
    negative = OUTCOME_WORDING[Outcome.K1_FIRED_STATUTE_AT_CEILING]["consequence"]
    assert "temporal paper proceeds" in positive
    assert "abandoned" in negative
    assert "default, not evidence" in OUTCOME_WORDING[Outcome.K1_FIRED_BY_DEFAULT]["verdict"]


def test_claim_needs_k1_and_direction_on_the_same_model() -> None:
    # "big" passes K1 but adds every tax; "small" is directional but its rate does not pass K1.
    rows = _base("big", HALF, lambda i, r: i % 2 == 0) + _base("small", TWELFTH, n=96)
    result = decide(rows, ["big", "small"], extension_used=True)
    assert result["outcome"] == Outcome.DIRECTION_FIRED
    assert result["models"]["small"]["rules"]["direction_lower_bound_above_zero"]
    assert not result["models"]["small"]["rules"]["carries_claim"]


def test_one_passing_frontier_model_is_enough_and_others_are_reported() -> None:
    rows = _with_ablations("strong", HALF, HALF, HALF, never) + _base("weak", never)
    rows += _base("pilot", always, lambda i, r: True)  # not frontier: reported, no verdict
    result = decide(rows, ["strong", "weak"], extension_used=False)
    assert result["outcome"] == Outcome.TEMPORAL_KNOWLEDGE_GAP
    assert result["outcome_models"] == ["strong"]
    assert result["models"]["weak"]["rules"]["k1"] == "below"
    assert result["models"]["pilot"]["frontier"] is False
    assert "rules" not in result["models"]["pilot"]
    assert "`pilot` | no" in render_decision_entry(result)


def test_statute_arm_failure_is_noted_beside_the_outcome() -> None:
    result = decide(_base("m", HALF, statute=HALF), ["m"], extension_used=False)
    assert result["models"]["m"]["rules"]["statute_arm"]["version_selection_failure"]
    assert any("select the version in force" in note for note in result["notes"])
    assert any("suppression check was not read" in note for note in result["notes"])


def test_strata_by_2025_answer_and_2026_not_pooled() -> None:
    rows = _base("m", HALF, correct_2025=lambda i, r: i % 4 == 0)
    result = decide(rows, ["m"], extension_used=False)
    strata = result["counts"]["strata_by_2025_answer"]["m"]["A0"]
    assert strata["correct_2025"]["pairs"] == N_TRAJ // 4 * 3
    assert strata["correct_2025"]["pairs_with_stale"] == strata["correct_2025"]["pairs"]
    assert strata["wrong_2025"]["pairs"] == N_TRAJ * 3 - strata["correct_2025"]["pairs"]
    assert strata["wrong_2025"]["stale_answers"] == (N_TRAJ // 2 - N_TRAJ // 4) * 9
    assert result["counts"]["rows_2026_not_pooled"] == 2 * N_TRAJ * 3
    # Dropping 2026 rows changes no reading.
    without = decide([r for r in rows if r.as_of_year != 2026], ["m"], extension_used=False)
    assert without["models"] == result["models"]


def test_untreated_rows_are_excluded_and_counted() -> None:
    rows = _base("m", HALF)
    nulls = [
        AnswerRow("m", "A0", "val_cal_NULL_0001", "null", year, 0, False, False, False, True)
        for year in (2025, 2027)
    ]
    result = decide(rows + nulls, ["m"], extension_used=False)
    assert result["counts"]["rows_untreated_excluded"] == 2
    assert result["models"] == decide(rows, ["m"], extension_used=False)["models"]


def test_result_does_not_depend_on_row_order() -> None:
    rows = _with_ablations("a", HALF, HALF, HALF, never) + _base("b", FEW)
    shuffled = list(rows)
    random.Random(1).shuffle(shuffled)
    first = dumps_result(decide(rows, ["a", "b"], extension_used=False))
    assert first == dumps_result(decide(shuffled, ["b", "a"], extension_used=False))


def test_cell_interval_is_reported_beside_the_trajectory_interval() -> None:
    # Behaviour set by the cell: the cell interval is wider than the trajectory interval.
    result = decide(_base("m", lambda i, year, r: i % 6 < 2), ["m"], extension_used=False)
    closed = result["models"]["m"]["conditions"]["A0"]
    assert closed["stale_by_cell"]["n_clusters"] == 6
    assert closed["stale_by_cell"]["mean"] == closed["stale"]["mean"]
    width = lambda d: d["high"] - d["low"]  # noqa: E731
    assert width(closed["stale_by_cell"]) > width(closed["stale"])


# ---------------------------------------------------------------------------
# Strict input
# ---------------------------------------------------------------------------


def _row_dict(**changes) -> dict:
    base = {
        "model": "m",
        "condition": "A0",
        "trajectory_id": "t1",
        "cell_id": "c1",
        "as_of_year": 2027,
        "repeat": 0,
        "treated": True,
        "stale": False,
        "anticipation": False,
        "correct": True,
    }
    base.update(changes)
    return base


def test_rows_are_parsed_strictly() -> None:
    assert parse_row(_row_dict()).as_of_year == 2027
    assert set(_row_dict()) == set(ROW_FIELDS)
    bad = [
        _row_dict(stale="false"),
        _row_dict(stale=0),
        _row_dict(repeat=True),
        _row_dict(as_of_year="2027"),
        _row_dict(as_of_year=2028),
        _row_dict(condition="A9"),
        _row_dict(model=""),
        _row_dict(as_of_year=2025, stale=True),
        _row_dict(as_of_year=2027, anticipation=True),
        _row_dict(as_of_year=2026, stale=True),
        {k: v for k, v in _row_dict().items() if k != "correct"},
        {**_row_dict(), "note": "x"},
        [1, 2],
    ]
    for obj in bad:
        with pytest.raises(ValueError):
            parse_row(obj)
    assert set(CONDITIONS) == {"A0", "A1b", "S0", "C1", "C2", "C3"}


def test_inconsistent_inputs_are_refused() -> None:
    rows = _base("m", HALF)
    with pytest.raises(ValueError, match="duplicate"):
        decide(rows + rows[:1], ["m"], extension_used=False)
    with pytest.raises(ValueError, match="A1b"):
        decide(_rows("m", "A0", HALF), ["m"], extension_used=False)
    with pytest.raises(ValueError, match="at least one frontier"):
        decide(rows, [], extension_used=False)
    with pytest.raises(ValueError, match="needed"):
        decide(rows, ["absent"], extension_used=False)
    # An ablation on different trajectories cannot be paired.
    partial = _with_ablations("m", HALF, HALF, HALF, never)
    partial = [r for r in partial if not (r.condition == "C1" and r.trajectory_id.endswith("3"))]
    with pytest.raises(ValueError, match="same trajectories"):
        decide(partial, ["m"], extension_used=False)
    # An ablation without 2025 answers has no directional quantity: asked for, not guessed.
    no_2025 = _base("m", HALF) + [
        r for c in ("C1", "C2", "C3") for r in _rows("m", c, HALF, years=SCORED_YEARS)
    ]
    assert decide(no_2025, ["m"], False)["outcome"] == Outcome.ABLATIONS_PENDING
    some_2025 = [r for r in rows if not (r.as_of_year == 2025 and r.trajectory_id.endswith("1"))]
    with pytest.raises(ValueError, match="all or none"):
        decide(some_2025, ["m"], extension_used=False)


def test_command_line_reads_jsonl_and_writes_result_and_entry(tmp_path: Path) -> None:
    rows = _with_ablations("m", HALF, HALF, HALF, never)
    path = tmp_path / "rows.jsonl"
    path.write_text("".join(json.dumps(r.__dict__) + "\n" for r in rows), encoding="utf-8")
    assert load_rows(path) == rows
    out, entry = tmp_path / "result.json", tmp_path / "entry.md"
    assert main(["--rows", str(path), "--frontier", "m", "--out", str(out)]) == 0
    assert (
        main(["--rows", str(path), "--frontier", "m", "--out", str(out), "--entry", str(entry)])
        == 0
    )
    assert out.read_text(encoding="utf-8") == dumps_result(decide(rows, ["m"], False))
    assert "temporal_knowledge_gap" in entry.read_text(encoding="utf-8")
    path.write_text(path.read_text(encoding="utf-8") + "{not json}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="rows.jsonl:"):
        load_rows(path)


# ---------------------------------------------------------------------------
# Planted-effect artifact
# ---------------------------------------------------------------------------


def _artifact() -> dict:
    return json.loads(ARTIFACT.read_text(encoding="utf-8"))


def test_planted_artifact_is_for_this_procedure_and_recomputes() -> None:
    artifact = _artifact()
    assert artifact["procedure_sha256"] == procedure_sha256()
    assert (artifact["seed"], artifact["reps"]) == (planted.SEED, planted.REPS)
    assert list(artifact["cells"]) == list(planted.cells())
    # Coverage cells are cheap: recompute all, and one decision cell. `make confirmatory-planted`
    # rebuilds the whole file.
    recomputed = [k for k in artifact["cells"] if k.startswith("coverage|")]
    recomputed.append("k2|one_model|n=72|rate=0.6|wording_removal=0.8")
    for key in recomputed:
        assert planted.run_cell(key) == artifact["cells"][key], key


def test_planted_effects_come_out_as_planted() -> None:
    cells = _artifact()["cells"]
    for n in (planted.STAGE_1, planted.EXTENDED):
        for delta in (0.05, 0.1):
            cell = cells[f"coverage|closed_minus_statute|n={n}|delta={delta}"]
            assert 0.93 <= cell["coverage"] <= 0.97
        null = cells[f"coverage|closed_minus_statute|n={n}|delta=0.0"]
        assert null["coverage"] >= 0.93
        assert null["lower_bound_above_zero"] <= 0.03
    assert cells["k1|two_models|n=72->144|rate=0.0"]["k1_fired_on_evidence"] == 1.0
    assert "k1_passed" not in cells["k1|two_models|n=72->144|rate=0.02"]
    assert cells["k1|two_models|n=72->144|rate=0.15"]["k1_passed"] == 1.0
    for rate in (0.15, 0.5):
        cell = cells[f"direction|adds_every_listed_tax|n=72|rate={rate}"]
        assert cell["direction_fired"] >= 0.95
        assert "temporal_knowledge_gap" not in cell
    for rate in (0.2, 0.6):
        assert "k2_fired" not in cells[f"k2|one_model|n=72|rate={rate}|wording_removal=0.0"]
        strong = cells[f"k2|one_model|n=72|rate={rate}|wording_removal=0.8"]
        assert "temporal_knowledge_gap" not in strong and strong["k2_fired"] >= 0.9
        assert cells[f"k2|one_model|n=72|rate={rate}|wording_removal=0.5"]["k2_fired"] <= 0.07


def test_decision_entry_quotes_the_artifact() -> None:
    """Figures D026 quotes from the planted-effect artifact are the artifact's."""
    cells = _artifact()["cells"]
    text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    entry = text.split("D026:")[1].split("\n## ")[0]
    quoted = [
        cells[f"coverage|closed_book_rate|n=72|rate={rate}"]["coverage"]
        for rate in (0.02, 0.05, 0.1)
    ]
    quoted += [
        cells[f"coverage|closed_book_rate|n=144|rate={rate}"]["coverage"]
        for rate in (0.02, 0.05, 0.1)
    ]
    quoted += [
        cells[f"coverage|closed_minus_statute|n={n}|delta={d}"]["coverage"]
        for n in (72, 144)
        for d in (0.0, 0.05, 0.1)
    ]
    quoted += [
        cells["k1|two_models|n=72->144|rate=0.05"]["k1_fired_by_default"],
        cells["direction|adds_every_listed_tax|n=72|rate=0.5"]["direction_fired"],
        cells["k2|one_model|n=72|rate=0.2|wording_removal=0.5"]["k2_fired"],
        cells["k2|one_model|n=72|rate=0.2|wording_removal=0.5"]["k2_open"],
    ]
    for value in quoted:
        assert f"{value:.3f}" in entry, value
    assert str(_artifact()["reps"]) in entry.replace(",", "")
