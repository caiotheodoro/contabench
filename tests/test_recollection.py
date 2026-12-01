"""Selective recollection plan: `data/manifests/recollection_inventory.json` (scripts/recollection.py).

No test here calls a model. The collection test injects a completion function into a temporary
copy of the tree; the rows it writes never reach the repository.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from contabench.audit.provenance import engine_fingerprint_full

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("recollection", ROOT / "scripts/recollection.py")
assert _SPEC is not None and _SPEC.loader is not None
recollection = importlib.util.module_from_spec(_SPEC)
sys.modules["recollection"] = recollection
_SPEC.loader.exec_module(recollection)

INVENTORY = json.loads((ROOT / recollection.INVENTORY).read_text(encoding="utf-8"))
ON_BASE = engine_fingerprint_full(ROOT)["sha256"] == INVENTORY["base"]["engine_sha256"]

# Runs in a copy of the tree whose engine has both lanes applied, with PYTHONPATH on that copy.
DRIVER = """
import importlib.util, json, sys
from pathlib import Path
tree, script, step = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
spec = importlib.util.spec_from_file_location("recollection", script)
rc = importlib.util.module_from_spec(spec); sys.modules["recollection"] = rc
spec.loader.exec_module(rc)
from contabench.audit import replay
import contabench
assert Path(contabench.__file__).resolve().is_relative_to(tree), contabench.__file__
inv = json.loads((tree / rc.INVENTORY).read_text(encoding="utf-8"))
out = {}
if step == "replay":
    out = replay.replay_all(tree)
elif step == "collect":
    calls = []
    def fake(prompt):
        calls.append(prompt)
        return '{"primary_tax_brl": "0.00", "cited_rule_ids": [], "confidence": 0.5, "abstain": false}'
    refused = []
    for state, max_calls in (("both", 239), ("gold_t2_stepdown", 160), ("base", 0)):
        try:
            rc.collect(tree, inv, state, max_calls, True, completion_fn=fake)
        except rc.RecollectionError as exc:
            refused.append(str(exc).splitlines()[0])
    out["refused"] = refused
    out["calls_after_refusals"] = len(calls)
    dry = rc.collect(tree, inv, "both", inv["totals"]["both"]["min_api_calls"], False, completion_fn=fake)
    out["calls_after_dry_run"] = len(calls)
    out["dry_total"] = dry["total"]
    done = rc.collect(tree, inv, "both", inv["totals"]["both"]["min_api_calls"], True, completion_fn=fake)
    out["calls"] = len(calls)
    out["distinct_prompts"] = len(set(calls))
    out["appended"] = {run["run"]: run["n_rows_appended"] for run in done["runs"]}
    out["pending_after"] = rc.pending_in_tree(tree)["total"]
    out["rewrite"] = replay.replay_all(tree, write=True)
    out["replay_after"] = replay.replay_all(tree)
print(json.dumps(out))
"""


def _both_tree(dest: Path) -> Path:
    recollection.build_state(ROOT, "both", dest)
    shutil.copytree(ROOT / "results", dest / "results")
    shutil.copyfile(ROOT / "MEASUREMENT_CARD.json", dest / "MEASUREMENT_CARD.json")
    (dest / "data/manifests").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / recollection.INVENTORY, dest / recollection.INVENTORY)
    return dest


def _drive(tree: Path, step: str) -> dict:
    driver = tree / "driver.py"
    driver.write_text(DRIVER, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    env["PYTHONPATH"] = str(tree / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    done = subprocess.run(
        [sys.executable, str(driver), str(tree), str(ROOT / "scripts/recollection.py"), step],
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout)


needs_base = pytest.mark.skipif(
    not ON_BASE,
    reason=(
        "the engine is no longer the one the inventory was planned on, so the lane patches "
        "are not expected to apply; test_no_row_is_pending_that_the_plan_does_not_list still runs"
    ),
)


@needs_base
def test_committed_inventory_and_doc_block_are_what_the_tree_produces() -> None:
    inv = recollection.build_inventory(ROOT)
    assert recollection.render_json(inv) == (ROOT / recollection.INVENTORY).read_text("utf-8")
    doc = (ROOT / recollection.DOC).read_text(encoding="utf-8")
    assert recollection.splice_doc(doc, recollection.render_doc_block(inv)) == doc


def test_no_row_is_pending_that_the_plan_does_not_list() -> None:
    """Holds on the base tree, with either lane merged, and after the collection."""
    report = recollection.pending_in_tree(ROOT)
    planned = recollection.expected_pending(INVENTORY, "both")
    for run in report["runs"]:
        assert set(run["pending"]) <= set(planned.get(run["run"], [])), run["run"]
    if ON_BASE:
        assert report["total"] == 0
        assert recollection.diff_against_inventory(report, INVENTORY, "base") == []
        assert recollection.diff_against_inventory(report, INVENTORY, "both") != []


def test_base_state_has_nothing_pending_and_no_gold_change() -> None:
    base = INVENTORY["totals"]["base"]
    assert base["min_api_calls"] == 0
    assert base["n_rescore_only"] == 0
    assert INVENTORY["base"]["n_rows_pending_on_base"] == 0
    assert INVENTORY["states"]["base"]["engine_sha256"] == INVENTORY["base"]["engine_sha256"]
    assert len({st["engine_sha256"] for st in INVENTORY["states"].values()}) == len(
        INVENTORY["states"]
    )


def test_totals_are_counts_of_the_listed_rows() -> None:
    for state, total in INVENTORY["totals"].items():
        rows = [r for r in INVENTORY["rows"] if r["states"][state]["action"] == "recollect"]
        rescored = [r for r in INVENTORY["rows"] if r["states"][state]["action"] == "rescore_only"]
        assert total["min_api_calls"] == len(rows)
        assert total["n_rescore_only"] == len(rescored)
        n_items = sum(run["states"][state]["n_items"] for run in INVENTORY["runs"])
        assert total["full_recollection_api_calls"] == n_items
        assert total["min_api_calls"] + total["n_rescore_only"] + total["n_unaffected"] == n_items
        assert sum(g["min_api_calls"] for g in total["by_model_arm_split"]) == len(rows)
        for run in INVENTORY["runs"]:
            mine = [r for r in rows if r["run"] == run["run"]]
            st = run["states"][state]
            assert st["n_recollect"] == len(mine)
            assert sum(f["recollect"] for f in st["by_family"].values()) == len(mine)
            assert st["replaced_calls"]["n_rows"] == len(mine)
        for group in total["by_model_arm_split"]:
            mine = [
                run["states"][state]["n_recollect"]
                for run in INVENTORY["runs"]
                if (run["model_id"], run["arm"], run["split"])
                == (group["model_id"], group["arm"], group["split"])
            ]
            assert group["min_api_calls"] == sum(mine)
            assert group["n_runs"] == len(mine)


def test_a_row_to_recollect_has_a_cause_and_a_new_hash() -> None:
    for row in INVENTORY["rows"]:
        for state in row["states"].values():
            if state["action"] == "recollect":
                assert state["causes"]
                assert state["prompt_sha256"] != row["committed_prompt_sha256"]
            elif state["action"] == "rescore_only":
                assert state["prompt_sha256"] == row["committed_prompt_sha256"]
                assert state["gold_changed"] is True


def test_resume_accepts_a_subset_and_never_an_unplanned_row() -> None:
    planned = recollection.expected_pending(INVENTORY, "both")
    name = next(run for run, keys in planned.items() if keys)
    runs = [
        {"run": run, "pending": keys[1:] if run == name else keys} for run, keys in planned.items()
    ]
    report = {"runs": runs}
    assert recollection.diff_against_inventory(report, INVENTORY, "both") != []
    assert recollection.diff_against_inventory(report, INVENTORY, "both", subset_ok=True) == []
    runs[0]["pending"] = [*runs[0]["pending"], "dev_T1_9999"]
    assert recollection.diff_against_inventory(report, INVENTORY, "both", subset_ok=True) != []


def test_no_planned_run_is_on_test_frozen() -> None:
    assert {run["split"] for run in INVENTORY["runs"]} <= set(recollection.PLANNABLE_SPLITS)
    with pytest.raises(recollection.RecollectionError):
        recollection.probe([{"kind": "llm_run", "split": "test_frozen", "run": "x"}], None)


def test_collect_refuses_when_the_tree_is_not_the_planned_state() -> None:
    if not ON_BASE:
        pytest.skip("on a moved tree the pending rows may be the planned ones")
    calls = INVENTORY["totals"]["both"]["min_api_calls"]
    with pytest.raises(recollection.RecollectionError, match="differ from the inventory"):
        recollection.collect(ROOT, INVENTORY, "both", calls, execute=True)
    with pytest.raises(recollection.RecollectionError, match="--max-calls"):
        recollection.collect(ROOT, INVENTORY, "base", 1, execute=True)


@needs_base
def test_replay_gate_misses_exactly_the_planned_rows(tmp_path: Path) -> None:
    """The plan agrees with the gate it is meant to satisfy: `replay` on a tree with both lanes
    applied refuses, run by run, as many answers as the inventory lists."""
    report = _drive(_both_tree(tmp_path / "tree"), "replay")
    assert report["passed"] is False
    missing = {
        Path(entry["artifact"]).name.removesuffix("_summary.json"): entry.get(
            "n_answers_missing", 0
        )
        for entry in report["artifacts"]
        if entry["kind"] in ("llm_run", "t1_real")
    }
    planned = {run["run"]: run["states"]["both"]["n_recollect"] for run in INVENTORY["runs"]}
    assert missing == planned
    assert report["n_answers_refused"] == INVENTORY["totals"]["both"]["min_api_calls"]


@needs_base
def test_collection_sends_only_the_planned_rows_and_replay_then_passes(tmp_path: Path) -> None:
    tree = _both_tree(tmp_path / "tree")
    before = {p: p.read_bytes() for p in sorted((tree / "results").rglob("*.jsonl"))}
    out = _drive(tree, "collect")
    total = INVENTORY["totals"]["both"]["min_api_calls"]
    # Wrong call count, wrong state (twice): refused before any call.
    assert len(out["refused"]) == 3
    assert out["calls_after_refusals"] == 0
    assert out["calls_after_dry_run"] == 0 and out["dry_total"] == total
    assert out["calls"] == total
    assert out["appended"] == {
        run["run"]: run["states"]["both"]["n_recollect"]
        for run in INVENTORY["runs"]
        if run["states"]["both"]["n_recollect"]
    }
    assert out["pending_after"] == 0
    for path, old in before.items():
        new = path.read_bytes()
        assert new.startswith(old), f"{path.name}: committed rows were rewritten"
        if path.name.endswith(".usage.jsonl") or "t1_real" in path.parts:
            assert new == old
    assert out["replay_after"]["passed"] is True
    assert out["replay_after"]["n_answers_refused"] == 0
    # Nothing leaked into the repository.
    assert recollection.pending_in_tree(ROOT)["total"] == 0


def test_lane_patches_are_the_lane_commits() -> None:
    for lane, spec in INVENTORY["lanes"].items():
        assert spec == {
            **recollection.LANES[lane],
            "patch_sha256": recollection.sha256_file(ROOT / spec["patch"]),
        }
    if not recollection.lane_commits_present(ROOT):
        pytest.skip("lane commits are not in this checkout's object store (shallow or CI clone)")
    for lane, spec in recollection.LANES.items():
        assert recollection.lane_patch(ROOT, lane) == (ROOT / spec["patch"]).read_bytes()
