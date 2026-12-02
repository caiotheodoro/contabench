"""`contabench replay`: rebuild every committed result artifact from committed inputs.

No model is called and no key is read. Every model answer comes from the committed raw rows; a
row that is missing, or that answers a prompt the current tree no longer renders, is a failure
and is never fetched. The rebuilt artifact is compared with the committed file byte for byte.

What a pass means: the scorer, the generators and the gold in this tree turn the committed raw
rows into the committed summaries. What it does not mean: that the raw rows are what a provider
returned (they carry no response id), or that the gold is right.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from contabench.audit.provenance import REPO_ROOT, engine_fingerprint_full, sha256_file
from contabench.eval import t1_real
from contabench.eval.t1_real import CachedAnswerMismatch
from contabench.harness import api_runner
from contabench.harness.arm_checks import ArmSidecarError, check_arm_sidecars
from contabench.harness.summaries import (
    DEFAULT_N_PER_FAMILY,
    baseline_results,
    llm_cache_path,
    llm_run_summary,
    measurement_card,
    number_only_floor_results,
    render_json,
    run_item_subset,
    summary_path_for,
    t1_real_cache_path,
    t1_real_summary,
)

RESULTS_DIR = "results"
BASELINES = "results/dev_baselines.json"
CARD = "MEASUREMENT_CARD.json"
NUMBER_ONLY = "results/number_only_floor.json"
LLM_RUNS = "results/llm_runs"
T1_REAL = "results/t1_real"
RECEIPT_PATH = REPO_ROOT / "data" / "manifests" / "replay_receipt.json"
SCHEMA_VERSION = "1.0.0"
REPLAYABLE_SPLITS = ("dev", "val_cal")
# Inputs of a model run besides the answer rows and the usage sidecar, by arm.
ARM_SIDECARS: dict[str, tuple[str, ...]] = {
    "arm1a_rag": (".retrieval.jsonl",),
    "arm2_code_tool": (".trace.jsonl",),
    "arm3_neuro_symbolic": (".trace.jsonl",),
}


class ReplayError(Exception):
    """A committed artifact cannot be rebuilt from committed inputs."""


class ReplayCacheMiss(ReplayError):
    """Replay asked for an answer that is not in the committed raw rows."""


class _Refusals:
    """Counts the answers replay was asked to fetch and refused."""

    def __init__(self) -> None:
        self.count = 0

    def llm(self, prompt: str) -> str:
        self.count += 1
        raise ReplayCacheMiss("no committed answer for a prompt this tree renders")

    def chat(self, messages: list[dict[str, str]], max_tokens: int) -> tuple[str, dict[str, Any]]:
        self.count += 1
        raise ReplayCacheMiss("no committed answer for a conversation this tree renders")

    def t1(self, system_prompt: str, user_prompt: str) -> tuple[str, dict[str, Any]]:
        self.count += 1
        raise ReplayCacheMiss("no committed answer for a prompt this tree renders")


def _refuse_network(*args: Any, **kwargs: Any) -> Any:
    raise ReplayError("replay attempted a network call")


@contextmanager
def _network_disabled() -> Iterator[None]:
    """Second lock behind the refusing completion functions: the runner's HTTP opener raises."""
    original = api_runner.urlopen
    api_runner.urlopen = _refuse_network
    try:
        yield
    finally:
        api_runner.urlopen = original


def _rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _require_replayable_split(split: str) -> None:
    if split not in REPLAYABLE_SPLITS:
        raise ReplayError(
            f"split {split!r} is not replayed: replay generates only {REPLAYABLE_SPLITS} "
            "(DECISIONS.md D026)"
        )


def _copy_inputs(paths: list[Path], workdir: Path) -> dict[Path, Path]:
    copies = {}
    for src in paths:
        dst = workdir / src.name
        shutil.copyfile(src, dst)
        copies[src] = dst
    return copies


def _assert_untouched(copies: dict[Path, Path]) -> None:
    for src, dst in copies.items():
        if src.read_bytes() != dst.read_bytes():
            raise ReplayError(f"replay changed its copy of {src.name}: rows were appended")


def _rebuild_llm_run(summary: Path, workdir: Path, refusals: _Refusals) -> tuple[str, list[Path]]:
    meta = json.loads(summary.read_text(encoding="utf-8"))
    _require_replayable_split(meta["split"])
    raw = llm_cache_path(
        summary.parent,
        meta["model_id"],
        meta["arm"],
        meta["split"],
        meta["seed"],
        meta["prompt_variant"],
        meta["limit_per_family"],
        meta.get("item_subset"),
    )
    if summary_path_for(raw) != summary:
        raise ReplayError(f"file name does not match its own parameters (expected {raw.name})")
    usage = raw.with_suffix(".usage.jsonl")
    # Arm 1a, Arm 2 and Arm 3 have one more input each: what the harness derived per item.
    sidecars = [raw.with_suffix(suffix) for suffix in ARM_SIDECARS.get(meta["arm"], ())]
    for needed in (raw, usage, *sidecars):
        if not needed.exists():
            raise ReplayError(f"missing input {needed.name}")
    copies = _copy_inputs([raw, usage, *sidecars], workdir)
    # Every arm: the scored fields of each row are recomputed from the text the model wrote.
    # Arm 1a, Arm 2 and Arm 3 also have their sidecars recomputed.
    # The items are the ones the summary is rebuilt on, registered subset included.
    try:
        check_arm_sidecars(
            run_item_subset(
                meta["split"],
                meta["limit_per_family"],
                DEFAULT_N_PER_FAMILY,
                meta.get("item_subset"),
            )[0],
            meta["arm"],
            raw,
            meta["prompt_variant"],
            meta["max_tokens"],
        )
    except ArmSidecarError as exc:
        raise ReplayError(str(exc)) from exc
    rebuilt = llm_run_summary(
        arm=meta["arm"],
        model_id=meta["model_id"],
        split=meta["split"],
        seed=meta["seed"],
        prompt_variant=meta["prompt_variant"],
        limit_per_family=meta["limit_per_family"],
        max_tokens=meta["max_tokens"],
        cache_path=copies[raw],
        n_per_family=DEFAULT_N_PER_FAMILY,
        completion_fn=refusals.llm,
        chat_fn=refusals.chat,
        item_subset=meta.get("item_subset"),
    )
    _assert_untouched(copies)
    return render_json(rebuilt), [raw, usage, *sidecars]


def _check_t1_real_rows(raw: Path) -> None:
    """Every T1-Real row's scored fields equal the parse of its own text (DECISIONS.md D075).

    `t1_real.run` serves a cached row as stored, so without this a row whose code or abstention
    was edited, or written by an earlier parser, would be scored as stored and `--write` would
    rebuild the summary from it. Every line is compared, superseded ones included.
    """
    for number, line in enumerate(raw.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict) or not isinstance(row.get("raw_text"), str):
            raise ReplayError(f"{raw.name}: line {number} has no model text")
        derived = t1_real.parse_ncm(row["raw_text"])
        if (row.get("predicted_ncm_8"), row.get("abstained")) != derived:
            raise ReplayError(
                f"{raw.name}: answer on line {number} differs from what this tree derives "
                "from the model's text"
            )


def _rebuild_t1_real(summary: Path, workdir: Path, refusals: _Refusals) -> tuple[str, list[Path]]:
    meta = json.loads(summary.read_text(encoding="utf-8"))
    _require_replayable_split(meta["split"])
    raw = t1_real_cache_path(
        summary.parent, meta["model_id"], meta["split"], meta["seed"], meta["n_per_stratum"]
    )
    if summary_path_for(raw) != summary:
        raise ReplayError(f"file name does not match its own parameters (expected {raw.name})")
    if not raw.exists():
        raise ReplayError(f"missing input {raw.name}")
    copies = _copy_inputs([raw], workdir)
    _check_t1_real_rows(raw)
    try:
        rebuilt = t1_real_summary(
            model_id=meta["model_id"],
            split=meta["split"],
            seed=meta["seed"],
            n_per_stratum=meta["n_per_stratum"],
            cache_path=copies[raw],
            completion_fn=refusals.t1,
        )
    except CachedAnswerMismatch as exc:
        # The stored code or abstention is re-derived from the model's text, as for every arm.
        raise ReplayError(str(exc)) from exc
    _assert_untouched(copies)
    return render_json(rebuilt), [raw]


def _rebuild_baselines(
    artifact: Path, workdir: Path, refusals: _Refusals
) -> tuple[str, list[Path]]:
    meta = json.loads(artifact.read_text(encoding="utf-8"))
    _require_replayable_split(meta["split"])
    rebuilt = baseline_results(meta["split"], meta["seed"], DEFAULT_N_PER_FAMILY)
    return render_json(rebuilt), []


def _rebuild_number_only(
    artifact: Path, workdir: Path, refusals: _Refusals
) -> tuple[str, list[Path]]:
    """The number-only floor has no input file: both public splits are generated again."""
    meta = json.loads(artifact.read_text(encoding="utf-8"))
    for direction in meta["directions"]:
        _require_replayable_split(direction["target_split"])
        _require_replayable_split(direction["reference_split"])
    if meta["n_per_family"] != DEFAULT_N_PER_FAMILY:
        raise ReplayError(
            f"the number-only floor is committed at {DEFAULT_N_PER_FAMILY} per family"
        )
    return render_json(number_only_floor_results(DEFAULT_N_PER_FAMILY)), []


def _rebuild_card(artifact: Path, workdir: Path, root: Path) -> tuple[str, list[Path]]:
    meta = json.loads(artifact.read_text(encoding="utf-8"))
    source = root / meta["source_artifact"]
    if not source.exists():
        raise ReplayError(f"missing input {meta['source_artifact']}")
    raw = json.loads(source.read_text(encoding="utf-8"))
    return render_json(measurement_card(raw, meta["source_artifact"])), [source]


def _plan(root: Path) -> tuple[list[tuple[str, Path, Callable[..., Any]]], list[str]]:
    """Every artifact to rebuild, and every file under `results/` that no rule accounts for."""
    jobs: list[tuple[str, Path, Callable[..., Any]]] = []
    accounted: set[Path] = set()
    problems: list[str] = []

    baselines = root / BASELINES
    if baselines.exists():
        jobs.append(("floor_baselines", baselines, _rebuild_baselines))
        accounted.add(baselines)
    number_only = root / NUMBER_ONLY
    if number_only.exists():
        jobs.append(("number_only_floor", number_only, _rebuild_number_only))
        accounted.add(number_only)
    card = root / CARD
    if card.exists():
        jobs.append(
            ("measurement_card", card, lambda art, work, _refusals: _rebuild_card(art, work, root))
        )

    for kind, folder, rebuild, sidecars in (
        ("llm_run", root / LLM_RUNS, _rebuild_llm_run, (".usage.jsonl",)),
        ("t1_real", root / T1_REAL, _rebuild_t1_real, ()),
    ):
        if not folder.is_dir():
            continue
        for summary in sorted(folder.glob("*_summary.json")):
            jobs.append((kind, summary, rebuild))
            raw = summary.with_name(summary.name.removesuffix("_summary.json") + ".jsonl")
            accounted.update({summary, raw, *(raw.with_suffix(s) for s in sidecars)})
            if kind == "llm_run":
                try:
                    arm = json.loads(summary.read_text(encoding="utf-8")).get("arm")
                except (ValueError, AttributeError):
                    arm = None  # the rebuild reports the unreadable summary
                accounted.update(raw.with_suffix(s) for s in ARM_SIDECARS.get(arm, ()))

    results = root / RESULTS_DIR
    if results.is_dir():
        for path in sorted(p for p in results.rglob("*") if p.is_file()):
            if path not in accounted:
                problems.append(
                    f"{_rel(path, root)}: no replay rule and no summary accounts for this file"
                )
    return jobs, problems


def replay_all(root: Path = REPO_ROOT, write: bool = False) -> dict[str, Any]:
    """Rebuild every committed artifact under `root` and compare bytes.

    With `write`, an artifact that differs is overwritten with the rebuilt text. Rebuilding
    still refuses on any missing answer, so `write` can re-score committed rows under changed
    gold or a changed scorer but can never fill a gap.
    """
    jobs, problems = _plan(root)
    artifacts: list[dict[str, Any]] = []
    refusals = _Refusals()
    with _network_disabled(), tempfile.TemporaryDirectory(prefix="contabench-replay-") as tmp:
        for index, (kind, artifact, rebuild) in enumerate(jobs):
            workdir = Path(tmp) / f"{index:03d}"
            workdir.mkdir()
            entry: dict[str, Any] = {"artifact": _rel(artifact, root), "kind": kind}
            refused_before = refusals.count
            try:
                text, inputs = rebuild(artifact, workdir, refusals)
            except (ReplayError, KeyError, ValueError, OSError) as exc:
                entry.update(status="error", detail=f"{type(exc).__name__}: {exc}")
                if refusals.count > refused_before:
                    entry["n_answers_missing"] = refusals.count - refused_before
            else:
                entry["inputs"] = {_rel(p, root): sha256_file(p) for p in inputs}
                if text.encode("utf-8") == artifact.read_bytes():
                    entry["status"] = "reproduced"
                elif write:
                    artifact.write_text(text, encoding="utf-8")
                    entry["status"] = "rewritten"
                else:
                    entry["status"] = "differs"
                entry["sha256"] = sha256_file(artifact)
            artifacts.append(entry)
    n_ok = sum(a["status"] == "reproduced" for a in artifacts)
    return {
        "schema_version": SCHEMA_VERSION,
        "engine_sha256": engine_fingerprint_full()["sha256"],
        "n_answers_refused": refusals.count,
        "n_artifacts": len(artifacts),
        "n_reproduced": n_ok,
        "unaccounted_files": problems,
        "passed": bool(artifacts) and n_ok == len(artifacts) and not problems,
        "artifacts": artifacts,
    }


def render_receipt(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"
