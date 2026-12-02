"""`contabench replay`: committed summaries rebuild from committed raw rows, with no model call."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from contabench.audit import replay
from contabench.audit.provenance import engine_fingerprint_full, sha256_file
from contabench.cli import app
from contabench.harness import api_runner, summaries

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = json.loads((ROOT / "data/manifests/replay_receipt.json").read_text(encoding="utf-8"))
# No model-run summary is committed while the pilot is withdrawn (DECISIONS.md D043), so the
# model-run rule is exercised on a run written here by a scripted completion function. Its rows
# carry no provenance and never reach the repository.
LLM_MODEL = "synthetic/replay-fixture"
LLM_STEM = "synthetic_replay-fixture_arm0_parametric_dev_s0_p0_k10"
T1_STEM = "opencode-go_deepseek-v4.1-flash_dev_s0_n60"
LLM_SUMMARY = f"results/llm_runs/{LLM_STEM}_summary.json"
T1_SUMMARY = f"results/t1_real/{T1_STEM}_summary.json"


@pytest.fixture(scope="module")
def scripted_run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One closed-book `dev` run answered by a script: raw rows, empty usage sidecar, summary."""
    out_dir = tmp_path_factory.mktemp("scripted_run")
    cache = summaries.llm_cache_path(out_dir, LLM_MODEL, "arm0_parametric", "dev", 0, 0, 10)
    assert cache.name == f"{LLM_STEM}.jsonl"
    calls = 0

    def scripted(prompt: str) -> str:
        nonlocal calls
        calls += 1
        if calls % 9 == 0:
            return "not json"
        amount = f"{(calls * 137) % 5000}.00"
        return json.dumps(
            {"primary_tax_brl": amount, "cited_rule_ids": [], "confidence": 0.5, "abstain": False}
        )

    summary = summaries.llm_run_summary(
        arm="arm0_parametric",
        model_id=LLM_MODEL,
        split="dev",
        seed=0,
        prompt_variant=0,
        limit_per_family=10,
        max_tokens=32000,
        cache_path=cache,
        completion_fn=scripted,
    )
    assert calls == summary["n_items"] > 0
    cache.with_suffix(".usage.jsonl").write_text("", encoding="utf-8")
    summaries.summary_path_for(cache).write_text(summaries.render_json(summary), encoding="utf-8")
    return out_dir


@pytest.fixture
def tree(tmp_path: Path, scripted_run: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A copy of the scripted model run, one T1-Real run, the floors and the card; a key is present."""
    for rel in (
        "MEASUREMENT_CARD.json",
        "results/dev_baselines.json",
        f"results/t1_real/{T1_STEM}.jsonl",
        T1_SUMMARY,
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    shutil.copytree(scripted_run, tmp_path / "results/llm_runs")
    # A configured key must make no difference: replay may not use it.
    monkeypatch.setenv("OPENCODE_API_KEY", "replay-test-placeholder")
    monkeypatch.setenv("CONTABENCH_API_KEY", "replay-test-placeholder")

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("replay reached the provider call")

    monkeypatch.setattr(api_runner, "_call_openai_compat", forbidden)
    return tmp_path


def _status(report: dict, artifact: str) -> dict:
    return next(entry for entry in report["artifacts"] if entry["artifact"] == artifact)


def _last_row_per_key(path: Path, key: str) -> dict[str, int]:
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return {row[key]: index for index, row in enumerate(rows)}


def _rewrite_row(path: Path, index: int, change: dict) -> None:
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    row = json.loads(lines[index])
    row.update(change)
    lines[index] = json.dumps(row, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_untouched_copy_reproduces_every_artifact(tree: Path) -> None:
    report = replay.replay_all(tree)
    assert report["passed"] is True
    assert report["n_artifacts"] == report["n_reproduced"] == 4
    assert report["n_answers_refused"] == 0
    assert {entry["kind"] for entry in report["artifacts"]} == {
        "floor_baselines",
        "measurement_card",
        "llm_run",
        "t1_real",
    }


def test_a_planted_wrong_number_in_a_summary_fails(tree: Path) -> None:
    for rel, mutate in (
        (LLM_SUMMARY, lambda d: d["audit_strict"].update(exact_accuracy=0.9999)),
        (T1_SUMMARY, lambda d: d["strata"]["all"]["ncm_8"].update(mean=0.9999)),
        ("results/dev_baselines.json", lambda d: d.update(n_items=d["n_items"] + 1)),
        ("MEASUREMENT_CARD.json", lambda d: d["arms"]["stale_law"].update(t7_slp_rate=0.0001)),
    ):
        path = tree / rel
        original = path.read_text(encoding="utf-8")
        payload = json.loads(original)
        mutate(payload)
        path.write_text(summaries.render_json(payload), encoding="utf-8")
        report = replay.replay_all(tree)
        assert report["passed"] is False, rel
        assert _status(report, rel)["status"] == "differs", rel
        path.write_text(original, encoding="utf-8")
    assert replay.replay_all(tree)["passed"] is True


def test_whitespace_only_change_to_a_summary_fails(tree: Path) -> None:
    path = tree / LLM_SUMMARY
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert _status(replay.replay_all(tree), LLM_SUMMARY)["status"] == "differs"


def test_a_changed_raw_answer_fails(tree: Path) -> None:
    raw = tree / f"results/llm_runs/{LLM_STEM}.jsonl"
    rows = [json.loads(ln) for ln in raw.read_text(encoding="utf-8").splitlines() if ln.strip()]
    last = _last_row_per_key(raw, "task_id")
    index = next(i for i in sorted(last.values()) if rows[i]["parsed_ok"])
    _rewrite_row(raw, index, {"parsed_ok": False, "predicted_tax_brl": None})
    report = replay.replay_all(tree)
    # The stored fields no longer equal the parse of the stored text: replay stops there and
    # does not score the edited row (D067). Before, it scored it and the summary differed.
    entry = _status(report, LLM_SUMMARY)
    assert entry["status"] == "error" and "differs from what this tree derives" in entry["detail"]
    assert report["passed"] is False
    assert report["n_answers_refused"] == 0


def test_a_missing_answer_is_an_error_and_is_never_fetched(tree: Path) -> None:
    raw = tree / f"results/llm_runs/{LLM_STEM}.jsonl"
    index = max(_last_row_per_key(raw, "task_id").values())
    _rewrite_row(raw, index, {"prompt_sha256": "0" * 64})
    before = raw.read_bytes()
    t1_raw = tree / f"results/t1_real/{T1_STEM}.jsonl"
    t1_index = max(_last_row_per_key(t1_raw, "sha256").values())
    _rewrite_row(t1_raw, t1_index, {"prompt_sha256": "0" * 64})

    report = replay.replay_all(tree)
    assert report["passed"] is False
    assert report["n_answers_refused"] == 2
    for rel in (LLM_SUMMARY, T1_SUMMARY):
        entry = _status(report, rel)
        assert entry["status"] == "error"
        assert entry["n_answers_missing"] == 1
        assert "ReplayCacheMiss" in entry["detail"]
    assert raw.read_bytes() == before, "replay wrote to the committed raw rows"

    # `write` re-scores; it must not turn a missing answer into a summary.
    summary_before = (tree / LLM_SUMMARY).read_bytes()
    rewritten = replay.replay_all(tree, write=True)
    assert _status(rewritten, LLM_SUMMARY)["status"] == "error"
    assert (tree / LLM_SUMMARY).read_bytes() == summary_before
    assert raw.read_bytes() == before


def test_an_edited_t1_real_row_is_refused_and_write_does_not_score_it(tree: Path) -> None:
    """D075: before it, `--write` rebuilt the summary from the edited code and passed after."""
    raw = tree / f"results/t1_real/{T1_STEM}.jsonl"
    summary = tree / T1_SUMMARY
    committed = summary.read_bytes()
    rows = [json.loads(ln) for ln in raw.read_text(encoding="utf-8").splitlines() if ln.strip()]
    index = next(i for i, row in enumerate(rows) if row["predicted_ncm_8"] is not None)
    for change in ({"predicted_ncm_8": "00000000"}, {"abstained": not rows[index]["abstained"]}):
        _rewrite_row(raw, index, change)
        for write in (False, True):
            report = replay.replay_all(tree, write=write)
            entry = _status(report, T1_SUMMARY)
            assert entry["status"] == "error", entry
            assert "differs from what this tree derives" in entry["detail"]
            assert report["passed"] is False and report["n_answers_refused"] == 0
        assert summary.read_bytes() == committed
        _rewrite_row(raw, index, {k: rows[index][k] for k in change})
    assert _status(replay.replay_all(tree), T1_SUMMARY)["status"] == "reproduced"


def test_write_restores_a_tampered_summary_from_the_raw_rows(tree: Path) -> None:
    path = tree / LLM_SUMMARY
    committed = path.read_bytes()
    payload = json.loads(committed)
    payload["audit_strict"]["exact_accuracy"] = 0.9999
    path.write_text(summaries.render_json(payload), encoding="utf-8")
    report = replay.replay_all(tree, write=True)
    assert _status(report, LLM_SUMMARY)["status"] == "rewritten"
    assert report["passed"] is False
    assert path.read_bytes() == committed
    assert replay.replay_all(tree)["passed"] is True


def test_files_no_rule_accounts_for_fail(tree: Path) -> None:
    orphan_raw = tree / "results/llm_runs/partial_run.jsonl"
    orphan_raw.write_text("{}\n", encoding="utf-8")
    report = replay.replay_all(tree)
    assert report["passed"] is False
    assert any("partial_run.jsonl" in line for line in report["unaccounted_files"])
    orphan_raw.unlink()

    stray = tree / "results/analysis/table.json"
    stray.parent.mkdir()
    stray.write_text("{}\n", encoding="utf-8")
    report = replay.replay_all(tree)
    assert report["passed"] is False
    assert any("results/analysis/table.json" in line for line in report["unaccounted_files"])


def test_missing_inputs_and_renamed_summaries_fail(tree: Path) -> None:
    (tree / f"results/llm_runs/{LLM_STEM}.usage.jsonl").unlink()
    assert "missing input" in _status(replay.replay_all(tree), LLM_SUMMARY)["detail"]

    renamed = tree / "results/t1_real/another-model_dev_s0_n60_summary.json"
    (tree / T1_SUMMARY).rename(renamed)
    report = replay.replay_all(tree)
    entry = _status(report, "results/t1_real/another-model_dev_s0_n60_summary.json")
    assert entry["status"] == "error"
    assert "does not match its own parameters" in entry["detail"]


def test_an_empty_tree_does_not_pass(tmp_path: Path) -> None:
    report = replay.replay_all(tmp_path)
    assert report["n_artifacts"] == 0
    assert report["passed"] is False


def test_test_frozen_summaries_are_refused_without_generating_the_split(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated: list[str] = []
    real = summaries.generate_full_split

    def recording(split: str, *args: object, **kwargs: object) -> object:
        generated.append(split)
        return real(split, *args, **kwargs)

    monkeypatch.setattr(summaries, "generate_full_split", recording)
    for stem, folder in ((LLM_STEM, "llm_runs"), (T1_STEM, "t1_real")):
        path = tree / f"results/{folder}/{stem}_summary.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["split"] = "test_frozen"
        path.write_text(summaries.render_json(payload), encoding="utf-8")
    baselines = tree / "results/dev_baselines.json"
    payload = json.loads(baselines.read_text(encoding="utf-8"))
    payload["split"] = "test_frozen"
    baselines.write_text(summaries.render_json(payload), encoding="utf-8")

    report = replay.replay_all(tree)
    assert report["passed"] is False
    for rel in (LLM_SUMMARY, T1_SUMMARY, "results/dev_baselines.json"):
        entry = _status(report, rel)
        assert entry["status"] == "error"
        assert "test_frozen" in entry["detail"]
    assert "test_frozen" not in generated


def test_committed_receipt_covers_every_committed_artifact_as_it_is_now() -> None:
    assert RECEIPT["passed"] is True
    assert RECEIPT["n_answers_refused"] == 0
    assert RECEIPT["unaccounted_files"] == []
    assert RECEIPT["engine_sha256"] == engine_fingerprint_full()["sha256"], (
        "engine changed since the replay receipt was written: run `make manifests`"
    )
    on_disk = {
        p.relative_to(ROOT).as_posix() for p in (ROOT / "results").rglob("*_summary.json")
    } | {"results/dev_baselines.json", "results/number_only_floor.json", "MEASUREMENT_CARD.json"}
    assert {entry["artifact"] for entry in RECEIPT["artifacts"]} == on_disk
    for entry in RECEIPT["artifacts"]:
        assert entry["status"] == "reproduced"
        assert entry["sha256"] == sha256_file(ROOT / entry["artifact"]), entry["artifact"]
        for rel, digest in entry["inputs"].items():
            assert digest == sha256_file(ROOT / rel), rel
    # Every file under results/ is an artifact or one of its inputs.
    named = {entry["artifact"] for entry in RECEIPT["artifacts"]}
    named |= {rel for entry in RECEIPT["artifacts"] for rel in entry["inputs"]}
    files = {p.relative_to(ROOT).as_posix() for p in (ROOT / "results").rglob("*") if p.is_file()}
    assert files <= named


def test_committed_tree_replays_with_the_pilot_withdrawn() -> None:
    """`make replay` on the committed files: every artifact rebuilds and no summary is refused.

    The 16 pilot summaries are withdrawn (DECISIONS.md D043): none is under `results/`, so
    none is an artifact here, and their rows are outside `results/`.
    """
    report = replay.replay_all(ROOT)
    assert report["passed"] is True, [a for a in report["artifacts"] if a["status"] != "reproduced"]
    assert report["n_answers_refused"] == 0
    assert report["unaccounted_files"] == []
    kinds = sorted(entry["kind"] for entry in report["artifacts"])
    assert kinds == [
        "floor_baselines",
        "measurement_card",
        "number_only_floor",
        "t1_real",
        "t1_real",
        "t1_real",
    ]
    assert replay.render_receipt(report) == (ROOT / "data/manifests/replay_receipt.json").read_text(
        encoding="utf-8"
    )


def test_withdrawn_rows_put_back_without_their_summaries_fail_replay(tree: Path) -> None:
    """The withdrawal cannot be half-reversed: rows in `results/` need a summary that rebuilds."""
    manifest = json.loads((ROOT / "data/manifests/pilot_withdrawal.json").read_text("utf-8"))
    run = manifest["runs"][0]
    for kind in ("raw_rows", "usage_rows"):
        shutil.copyfile(ROOT / run[kind]["withdrawn_path"], tree / run[kind]["original_path"])
    report = replay.replay_all(tree)
    assert report["passed"] is False
    assert len(report["unaccounted_files"]) == 2
    assert all(run["run"] in line for line in report["unaccounted_files"])


def test_a_withdrawn_summary_put_back_is_refused_for_its_missing_answers(tree: Path) -> None:
    """A stale summary cannot return to `results/` with its old rows: replay refuses the answers
    given to prompts this tree no longer renders, as many as the withdrawal manifest names."""
    manifest = json.loads((ROOT / "data/manifests/pilot_withdrawal.json").read_text("utf-8"))
    run = manifest["runs"][0]
    for kind in ("raw_rows", "usage_rows"):
        shutil.copyfile(ROOT / run[kind]["withdrawn_path"], tree / run[kind]["original_path"])
    # Parameters only: the withdrawn scores are not in the tree and are not needed to be refused.
    stub = {key: run[key] for key in ("model_id", "arm", "split", "seed", "prompt_variant")}
    stub.update(limit_per_family=run["limit_per_family"], max_tokens=run["max_tokens"])
    rel = run["summary"]["original_path"]
    (tree / rel).write_text(summaries.render_json(stub), encoding="utf-8")
    entry = _status(replay.replay_all(tree), rel)
    assert entry["status"] == "error"
    assert "ReplayCacheMiss" in entry["detail"]
    # The runner stops at the first missing answer, so one refusal is recorded, not the count.
    assert entry["n_answers_missing"] >= 1
    assert run["n_pending"] >= 1


def test_t1_real_cli_needs_no_key_when_every_answer_is_cached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)  # no .env here
    for name in ("OPENCODE_API_KEY", "CONTABENCH_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    out_dir = tmp_path / "t1"
    out_dir.mkdir()
    shutil.copyfile(ROOT / f"results/t1_real/{T1_STEM}.jsonl", out_dir / f"{T1_STEM}.jsonl")
    args = [
        "eval-t1-real",
        "--model-id",
        "opencode-go/deepseek-v4.1-flash",
        "--split",
        "dev",
        "--n-per-stratum",
        "60",
        "--out-dir",
        str(out_dir),
    ]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    assert (out_dir / f"{T1_STEM}_summary.json").read_bytes() == (ROOT / T1_SUMMARY).read_bytes()

    # With an answer missing and no key the command still refuses, and writes no summary.
    raw = out_dir / f"{T1_STEM}.jsonl"
    _rewrite_row(raw, max(_last_row_per_key(raw, "sha256").values()), {"prompt_sha256": "0" * 64})
    (out_dir / f"{T1_STEM}_summary.json").unlink()
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 2
    assert not (out_dir / f"{T1_STEM}_summary.json").exists()
