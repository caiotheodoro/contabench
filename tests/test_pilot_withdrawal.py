"""The pilot withdrawal (DECISIONS.md D043): `data/manifests/pilot_withdrawal.json` and the tree.

No test here calls a model or generates `test_frozen`. The reversal is rehearsed in a temporary
copy; nothing it moves reaches the repository.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest
from history import missing_history

from contabench.audit import replay
from contabench.harness.provenance import audit_results

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


withdrawal = _load("pilot_withdrawal")
recollection = sys.modules.get("recollection") or _load("recollection")

MANIFEST = json.loads((ROOT / withdrawal.MANIFEST).read_text(encoding="utf-8"))
INVENTORY = json.loads((ROOT / withdrawal.INVENTORY).read_text(encoding="utf-8"))
# Rows that became pending after the withdrawal, by decision (scripts/recollection.py amend).
AMENDMENTS = recollection.load_amendments(ROOT)
AMENDED = recollection.amended_pending(ROOT)


def _copy_tree(dest: Path) -> Path:
    for rel in (withdrawal.MANIFEST, withdrawal.INVENTORY):
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dest / rel)
    shutil.copytree(ROOT / withdrawal.WITHDRAWN_ROOT, dest / withdrawal.WITHDRAWN_ROOT)
    shutil.copytree(ROOT / "results", dest / "results")
    shutil.copytree(ROOT / "data/recollection", dest / "data/recollection")
    shutil.copyfile(ROOT / "MEASUREMENT_CARD.json", dest / "MEASUREMENT_CARD.json")
    return dest


def test_the_tree_is_the_withdrawn_state_the_manifest_describes() -> None:
    assert withdrawal.check(ROOT) == []
    assert MANIFEST["decision"] == "D043" and MANIFEST["status"] == "withdrawn"
    assert len(MANIFEST["runs"]) == 16
    assert not list((ROOT / "results").rglob("llm_runs/*")), "a model-run file is under results/"


def test_manifest_names_exactly_the_planned_model_runs_and_their_pending_rows() -> None:
    planned = {run["run"]: run for run in INVENTORY["runs"] if run["kind"] == "llm_run"}
    assert {run["run"] for run in MANIFEST["runs"]} == set(planned)
    # The manifest names the inventory's rows; rows amended later are not in it.
    expected = recollection.expected_pending(INVENTORY, "both")
    for run in MANIFEST["runs"]:
        inventory_rows = sorted(set(expected[run["run"]]) - set(AMENDED.get(run["run"], [])))
        assert run["pending_keys"] == inventory_rows
        assert run["n_pending"] == len(run["pending_keys"]) > 0
        assert run["raw_rows"]["sha256"] == planned[run["run"]]["raw_rows_sha256"]
        assert run["raw_rows"]["n_rows"] == planned[run["run"]]["n_raw_rows"]
        for field in ("model_id", "arm", "split", "seed", "prompt_variant", "limit_per_family"):
            assert run[field] == planned[run["run"]][field]
        assert run["split"] in ("dev", "val_cal")
        assert run["summary"]["removed_from_tree"] is True
    pending = MANIFEST["reason"]["pending_answers"]
    both = INVENTORY["totals"]["both"]
    assert pending["n_pending"] == both["min_api_calls"] == 240
    assert pending["n_runs"] == both["n_runs_needing_calls"] == 16
    assert pending["n_rescore_only"] == both["n_rescore_only"]
    assert sum(pending["by_family"].values()) == sum(pending["by_model"].values()) == 240
    assert pending["n_answers_in_withdrawn_summaries"] == 16 * 110


def test_manifest_records_mixed_gold_and_the_provider_refusal() -> None:
    mixed = MANIFEST["reason"]["mixed_gold"]
    assert mixed["n_summaries_scored_against_current_gold"] == 0
    assert set(mixed["by_arm"]) == {run["arm"] for run in MANIFEST["runs"]}
    assert len({arm["scored_against"] for arm in mixed["by_arm"].values()}) == 2
    for run in MANIFEST["runs"]:
        assert run["summary"]["scored_against"] == mixed["by_arm"][run["arm"]]["scored_against"]
    by_family = mixed["n_answers_scored_against_superseded_gold_by_family"]
    assert sum(by_family.values()) == mixed["n_answers_scored_against_superseded_gold"]
    t2 = json.loads((ROOT / "data/manifests/t2_stepdown_gold_diff.json").read_text("utf-8"))
    assert (
        by_family["T2_fiscal_coding"]
        == t2["pilot_answers_superseded"]["n_answers_scored_against_gold_that_changed"]
    )
    quota = MANIFEST["reason"]["provider_quota"]
    assert (quota["http_status"], quota["n_answers_collected"]) == (429, 0)
    assert {item["model_id"] for item in quota["evidence"]} == {
        run["model_id"] for run in MANIFEST["runs"]
    }
    for item in quota["evidence"]:
        text = (ROOT / item["path"]).read_text(encoding="utf-8")
        assert "429" in text, item["path"]
    assert any(
        quota["error_type"] in (ROOT / item["path"]).read_text("utf-8")
        for item in quota["evidence"]
    )


def test_withdrawn_rows_are_the_rows_of_the_base_commit() -> None:
    problems = withdrawal.check_history(ROOT)
    if problems is None:
        missing_history("the base commit is not in this clone (shallow clone)")
    assert problems == []


def test_withdrawn_rows_carry_no_provenance_and_the_counts_in_the_manifest() -> None:
    audit = audit_results(ROOT / withdrawal.WITHDRAWN_ROOT)
    assert audit["passed"] is True
    assert audit["n_files"] == len(MANIFEST["runs"])
    assert audit["n_rows"] == MANIFEST["tree_effect"]["n_raw_rows"]
    assert audit["n_rows_with_provenance"] == 0


def test_check_catches_each_way_the_withdrawal_can_rot(tmp_path: Path) -> None:
    """Negative controls: a changed row, a summary put back, a stray file, an edited count."""
    tree = _copy_tree(tmp_path / "tree")
    assert withdrawal.check(tree) == []
    run = MANIFEST["runs"][0]

    raw = tree / run["raw_rows"]["withdrawn_path"]
    original = raw.read_bytes()
    raw.write_bytes(original + b"{}\n")
    assert any("bytes differ" in line for line in withdrawal.check(tree))
    raw.write_bytes(original)

    summary = tree / run["summary"]["original_path"]
    summary.parent.mkdir(parents=True, exist_ok=True)
    summary.write_text("{}\n", encoding="utf-8")
    assert any("withdrawn summary is in the tree" in line for line in withdrawal.check(tree))
    summary.unlink()

    stray = tree / withdrawal.WITHDRAWN_RUNS / "extra.jsonl"
    stray.write_text("{}\n", encoding="utf-8")
    assert any("not in the manifest" in line for line in withdrawal.check(tree))
    stray.unlink()

    (tree / run["usage_rows"]["withdrawn_path"]).unlink()
    assert any("withdrawn file is missing" in line for line in withdrawal.check(tree))
    shutil.copyfile(
        ROOT / run["usage_rows"]["withdrawn_path"], tree / run["usage_rows"]["withdrawn_path"]
    )

    evidence = tree / MANIFEST["reason"]["provider_quota"]["evidence"][0]["path"]
    evidence.write_text("edited\n", encoding="utf-8")
    assert any("quota evidence differs" in line for line in withdrawal.check(tree))
    shutil.copyfile(ROOT / evidence.relative_to(tree), evidence)

    edited = copy.deepcopy(MANIFEST)
    edited["reason"]["pending_answers"]["n_pending"] = 0
    assert any("pending total" in line for line in withdrawal.check(tree, edited))
    edited = copy.deepcopy(MANIFEST)
    edited["runs"][0]["pending_keys"] = edited["runs"][0]["pending_keys"][1:]
    edited["runs"][0]["n_pending"] -= 1
    assert any("pending keys differ" in line for line in withdrawal.check(tree, edited))
    assert withdrawal.check(tree) == []


def test_pending_rows_in_this_tree_are_the_ones_the_manifest_names() -> None:
    """Rendered now, with this engine, against the withdrawn rows: not a copy of the inventory."""
    report = recollection.pending_in_tree(ROOT)
    assert recollection.diff_against_inventory(report, INVENTORY, "both") == []
    named = {
        run["run"]: sorted({*run["pending_keys"], *AMENDED.get(run["run"], [])})
        for run in MANIFEST["runs"]
    }
    seen = {run["run"]: run["pending"] for run in report["runs"] if run["kind"] == "llm_run"}
    assert seen == named
    assert report["total"] == AMENDMENTS["totals"]["n_pending"]
    assert (
        AMENDMENTS["totals"]["n_pending_in_inventory"]
        == MANIFEST["reason"]["pending_answers"]["n_pending"]
    )
    assert all(run.get("withdrawn") for run in report["runs"] if run["kind"] == "llm_run")


def test_amendments_add_only_rows_the_manifest_does_not_name_and_match_the_tree() -> None:
    """The register is what `amend` writes for this tree, entry by entry, and adds to the
    manifest's rows without repeating one. D046 moved T1 prompts and nothing else; D055 moved
    the statute context of T3, which only the oracle-statute arm is given."""
    named = {run["run"]: set(run["pending_keys"]) for run in MANIFEST["runs"]}
    assert AMENDMENTS["inventory_state"] == withdrawal.PENDING_STATE
    seen: dict[str, set[str]] = {}
    for entry in AMENDMENTS["amendments"]:
        assert entry["n_rows"] == sum(len(keys) for keys in entry["rows"].values()) > 0
        assert entry["n_rows"] == sum(entry["by_family"].values())
        assert entry["n_runs"] == len(entry["rows"])
        for run, keys in entry["rows"].items():
            assert keys == sorted(set(keys))
            assert not set(keys) & named[run], (entry["decision"], run)
            assert not set(keys) & seen.setdefault(run, set()), (entry["decision"], run)
            seen[run].update(keys)
    totals = AMENDMENTS["totals"]
    assert totals["n_pending_added"] == sum(e["n_rows"] for e in AMENDMENTS["amendments"])
    assert totals["n_pending"] == totals["n_pending_in_inventory"] + totals["n_pending_added"]
    assert totals["n_pending_in_inventory"] == INVENTORY["totals"]["both"]["min_api_calls"]
    d046 = next(e for e in AMENDMENTS["amendments"] if e["decision"] == "D046")
    assert set(d046["by_family"]) == {"T1_ncm_rgi"}
    assert all("_T1_" in key for keys in d046["rows"].values() for key in keys)
    d055 = next(e for e in AMENDMENTS["amendments"] if e["decision"] == "D055")
    assert set(d055["by_family"]) == {"T3_simples_nacional"}
    assert all("_arm1b_" in run for run in d055["rows"])
    assert all("_T3_" in key for keys in d055["rows"].values() for key in keys)
    # D130 took note lines out of excerpts and D131 narrowed citations printed as headings of the
    # same statute contexts; the rows are recorded once, under D130: the statute arm only, and
    # no family whose rows an earlier entry or the inventory already holds.
    d130 = next(e for e in AMENDMENTS["amendments"] if e["decision"] == "D130")
    assert all("_arm1b_" in run for run in d130["rows"])
    assert not set(d130["by_family"]) & {"T1_ncm_rgi", "T3_simples_nacional"}
    # Recomputing an entry for this tree must give the file back.
    report = recollection.pending_in_tree(ROOT)
    for entry in AMENDMENTS["amendments"]:
        rebuilt = recollection.build_amendments(ROOT, entry["decision"], None, report=report)
        assert recollection.render_json(rebuilt) == (ROOT / recollection.AMENDMENTS).read_text(
            encoding="utf-8"
        )


def test_collect_refuses_withdrawn_rows_before_any_call() -> None:
    calls: list[str] = []

    def never(prompt: str) -> str:
        calls.append(prompt)
        return "{}"

    total = AMENDMENTS["totals"]["n_pending"]
    with pytest.raises(recollection.RecollectionError, match="pilot_withdrawal.py restore"):
        recollection.collect(ROOT, INVENTORY, "both", total, execute=True, completion_fn=never)
    assert calls == []
    assert withdrawal.check(ROOT) == []


def test_reversal_step_one_puts_the_rows_back_and_replay_then_refuses_them(tmp_path: Path) -> None:
    """`restore` moves every file back with its bytes checked. The tree is then deliberately
    not valid: replay accounts for no restored file until the collection writes summaries."""
    tree = _copy_tree(tmp_path / "tree")
    moved = withdrawal.restore(tree)
    assert len(moved) == 2 * len(MANIFEST["runs"])
    for run in MANIFEST["runs"]:
        for kind in ("raw_rows", "usage_rows"):
            entry = run[kind]
            assert withdrawal.sha256_file(tree / entry["original_path"]) == entry["sha256"]
            assert not (tree / entry["withdrawn_path"]).exists()
    runs = recollection.discover_runs(tree)
    restored = [run for run in runs if run["kind"] == "llm_run"]
    assert len(restored) == len(MANIFEST["runs"])
    assert not any(run.get("withdrawn") for run in restored)
    assert all(run["raw_rows"].startswith("results/llm_runs/") for run in restored)
    report = replay.replay_all(tree)
    assert report["passed"] is False
    assert len(report["unaccounted_files"]) == len(moved)
    with pytest.raises(withdrawal.WithdrawalError):
        withdrawal.restore(tree)
    # A changed withdrawn file is not restored.
    other = _copy_tree(tmp_path / "other")
    target = other / MANIFEST["runs"][3]["raw_rows"]["withdrawn_path"]
    target.write_bytes(target.read_bytes()[:-2])
    with pytest.raises(withdrawal.WithdrawalError, match="bytes differ"):
        withdrawal.restore(other)
    assert not (other / "results/llm_runs").exists()


def test_check_prints_the_pending_counts_the_two_files_hold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The printed line is the manifest's count, the rows added since and their sum, each read
    from its file (DECISIONS.md D060). The manifest's count alone understated what is pending."""
    counts = withdrawal.pending_counts(ROOT)
    totals = AMENDMENTS["totals"]
    assert counts["in_manifest"] == MANIFEST["reason"]["pending_answers"]["n_pending"]
    assert counts["added"] == totals["n_pending_added"] > 0
    assert counts["now"] == totals["n_pending"] == recollection.pending_in_tree(ROOT)["total"]
    assert counts["decisions"] == [entry["decision"] for entry in AMENDMENTS["amendments"]]
    assert withdrawal.main(["check"]) == 0
    line = capsys.readouterr().out
    assert withdrawal.pending_line(counts) in line
    for field in ("now", "in_manifest", "added"):
        assert f"{counts[field]} " in withdrawal.pending_line(counts)
    assert line.index(f"{counts['now']} answers pending") < line.index("named in the manifest")
    assert all(decision in line for decision in counts["decisions"])

    # Without the register nothing was added, and the line says whose count it is.
    tree = _copy_tree(tmp_path / "tree")
    alone = withdrawal.pending_counts(tree)
    assert (alone["now"], alone["added"]) == (counts["in_manifest"], 0)
    assert "no later amendment" in withdrawal.pending_line(alone)

    # A register that disagrees with the manifest or with itself fails the check.
    register = tree / withdrawal.AMENDMENTS
    for field, needle in (
        ("n_pending_in_inventory", "differs from the manifest"),
        ("n_pending_added", "not the sum over amendments"),
        ("n_pending", "plus the rows added"),
    ):
        edited = copy.deepcopy(AMENDMENTS)
        edited["totals"][field] += 1
        register.write_text(json.dumps(edited), encoding="utf-8")
        assert any(needle in problem for problem in withdrawal.check(tree)), field
    register.write_text(json.dumps(AMENDMENTS), encoding="utf-8")
    assert withdrawal.check(tree) == []
