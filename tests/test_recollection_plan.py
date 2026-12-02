"""The pending-answer ledger, the recollection units and the reversal gate
(`scripts/recollection_plan.py`, `data/manifests/recollection_plan.json`).

No test here calls a model. The rehearsal that walks the reversal in a temporary copy takes
minutes and is `make recollection-plan-check`; these tests rebuild every other section from
the tree and hold the committed rehearsal to its own counts.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


plan_script = _load("recollection_plan")
recollection = _load("recollection")
PLAN_TEXT = (ROOT / plan_script.PLAN).read_text(encoding="utf-8")
PLAN = json.loads(PLAN_TEXT)
REGISTER = recollection.load_amendments(ROOT)


def test_committed_plan_and_doc_block_are_what_the_tree_produces() -> None:
    """Everything except the rehearsal is recomputed; the rehearsal is carried over."""
    kept = {key: PLAN["rehearsal"][key] for key in ("phases", "controls", "engine_sha256")}
    rebuilt = plan_script.build_plan(ROOT, kept)
    assert plan_script.render_json(rebuilt) == PLAN_TEXT
    doc = (ROOT / plan_script.DOC).read_text(encoding="utf-8")
    assert plan_script.splice_doc(doc, plan_script.render_doc_block(rebuilt)) == doc


def test_ledger_is_the_register_total_and_every_check_holds() -> None:
    ledger = PLAN["ledger"]
    assert ledger["n_pending"] == len(ledger["rows"]) == REGISTER["totals"]["n_pending"]
    assert [c["check"] for c in ledger["checks"] if not c["passed"]] == []
    assert len({(row["run"], row["key"]) for row in ledger["rows"]}) == ledger["n_pending"]
    for field in ("by_decision", "by_family", "by_model", "by_arm", "by_split", "by_run"):
        assert sum(ledger[field].values()) == ledger["n_pending"], field
    by_amendment = {e["decision"]: e["n_rows"] for e in REGISTER["amendments"]}
    for decision, n in by_amendment.items():
        assert ledger["by_decision"][decision] == n
    assert (
        sum(ledger["by_decision"].values()) - sum(by_amendment.values())
        == (REGISTER["totals"]["n_pending_in_inventory"])
    )
    assert PLAN["n_model_calls"] == 0


def test_units_grow_from_the_pending_rows_and_only_the_selective_one_has_a_rule() -> None:
    units = PLAN["dependencies"]["units"]
    assert units[0]["unit"] == "selective"
    assert units[0]["n_calls"] == PLAN["ledger"]["n_pending"]
    assert units[0]["n_calls_beyond_the_pending_rows"] == 0
    assert [u["unit"] for u in units if u["collection_rule_in_tree"]] == ["selective"]
    calls = [u["n_calls"] for u in units]
    assert calls == sorted(calls)
    for unit in units:
        assert unit["n_calls"] - unit["n_calls_beyond_the_pending_rows"] == units[0]["n_calls"]
    arm = next(
        c for c in PLAN["dependencies"]["paired_run_contrasts"] if c["runs_differ_only_in"] == "arm"
    )
    paired = next(u for u in units if u["unit"] == "paired_arms")
    assert paired["n_calls_beyond_the_pending_rows"] == arm["n_items_pending_in_one_run_only"]
    assert PLAN["dependencies"]["clusters_in_runs"]["n_pending_in_part"] == 0


def test_estimate_counts_are_bounded_and_forecast_no_cost() -> None:
    est = PLAN["estimate"]
    assert est["cost_forecast_usd"] is None
    for unit, e in zip(PLAN["dependencies"]["units"], est["units"], strict=True):
        assert e["unit"] == unit["unit"] and e["n_calls"] == unit["n_calls"]
        assert e["requests_min"] == e["n_calls"]
        assert e["requests_max"] == e["n_calls"] * est["max_retries_per_call"]
        assert sum(e["calls_by_model"].values()) == e["n_calls"]
        assert (
            e["prompt_tokens_estimated_low"]
            <= e["prompt_tokens_estimated_for_moved_prompts"]
            <= e["prompt_tokens_estimated_high"]
        )
        assert (
            e["completion_tokens_recorded_for_the_answers_replaced"]
            <= e["completion_tokens_ceiling"]
        )
    moved = {e["prompt_tokens_estimated_for_moved_prompts"] for e in est["units"]}
    assert len(moved) == 1, "the moved prompts are the same rows in every unit"


def test_this_tree_is_not_ready_to_reverse_the_withdrawal() -> None:
    reversal = PLAN["reversal"]
    state = reversal["state_now"]
    assert state["ready"] is False
    unmet = {c["constraint"] for c in state["constraints"] if not c["met"]}
    assert {"rows_are_back_in_results", "nothing_is_pending"} <= unmet
    assert len(state["manual"]) == len(plan_script.MANUAL_CONSTRAINTS) > 0
    assert all("met" not in c for c in state["manual"])
    assert reversal["max_calls_the_collection_needs_now"] == PLAN["ledger"]["n_pending"]
    assert reversal["manifest_reversal_step_is_current"] == (
        reversal["max_calls_in_the_manifest_reversal_step"] == [PLAN["ledger"]["n_pending"]]
    )


def test_every_planted_defect_behaved_as_stated_and_blind_spots_are_named() -> None:
    rehearsal = PLAN["rehearsal"]
    controls = rehearsal["controls"]
    assert rehearsal["engine_sha256"] == PLAN["ledger"]["engine_sha256"]
    assert rehearsal["observed_on_the_engine_of_this_tree"] is True, (
        "the rehearsal was observed on another engine; run `make recollection-plan`"
    )
    assert [c["control"] for c in controls if not c["held"]] == []
    assert rehearsal["n_controls"] == rehearsal["n_controls_held"] == len(controls)
    blind = [c["control"] for c in controls if c["must"].startswith("(a blind spot")]
    assert len(blind) == rehearsal["n_controls_that_record_a_blind_spot"] > 0
    assert len({c["control"] for c in controls}) == len(controls)
    phases = {p["phase"]: p for p in rehearsal["phases"]}
    assert list(phases) == [
        "withdrawn",
        "restored",
        "interrupted",
        "collected_by_the_scripted_function",
    ]
    assert phases["withdrawn"]["replay"]["passed"] is True
    assert phases["withdrawn"]["n_pending"] == PLAN["ledger"]["n_pending"]
    assert phases["restored"]["replay"]["passed"] is False
    assert (
        phases["restored"]["replay"]["n_unaccounted_files"]
        == (phases["restored"]["n_files_moved_back"])
    )
    assert phases["interrupted"]["replay"]["passed"] is False
    assert (
        phases["interrupted"]["n_pending"] + phases["interrupted"]["n_rows_answered"]
        == (PLAN["ledger"]["n_pending"])
    )
    done = phases["collected_by_the_scripted_function"]
    assert done["n_pending"] == 0 and done["replay"]["passed"] is True
    assert done["n_calls_scripted"] == phases["interrupted"]["n_pending"]


def test_decision_entry_must_be_dated_later_and_name_the_withdrawal(tmp_path: Path) -> None:
    read = plan_script._decision_entry
    assert read(ROOT, None)[0] is False
    assert read(ROOT, plan_script.WITHDRAWAL_DECISION)[0] is False
    assert read(ROOT, "D9998")[0] is False
    assert read(ROOT, "not-an-entry")[0] is False
    (tmp_path / "DECISIONS.md").write_text(
        "## 2099-01-01 — D9000: names nothing\n\ntext\n\n"
        "## 2099-01-02 — D9001: reverses D043\n\ntext\n\n"
        "## D9002: undated, D043\n",
        encoding="utf-8",
    )
    assert read(tmp_path, "D9000")[0] is False
    assert read(tmp_path, "D9001")[0] is True
    assert read(tmp_path, "D9002")[0] is False


def test_gate_refuses_a_tree_without_the_withdrawal_manifest(tmp_path: Path) -> None:
    state = plan_script.reversal_readiness(tmp_path, "D9001", with_replay=False)
    assert state["ready"] is False
    assert [c["constraint"] for c in state["constraints"]] == ["withdrawal_manifest_present"]
