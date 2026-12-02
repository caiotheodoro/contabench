"""Engine fingerprint and per-split gold hashes (`data/manifests/gold_hashes.json`)."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from contabench.audit import provenance
from contabench.cli import app
from contabench.generators.suite import generate_full_split
from contabench.validators.rfb_diff_fuzz import ENGINE_FILES

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "data/manifests/gold_hashes.json").read_text(encoding="utf-8"))

# Paths under `data/` that the package names but does not read to build gold, prompts or scores.
NOT_RUNTIME_INPUTS = {
    "data/manifests": "manifests and receipts are outputs of the package",
    "data/tables/rfb_cclasstrib_verified.json": "written by `sync-rfb`; read only by tests",
    "data/claims": "read by the documentation claims gate (`audit/claims_gate.py`) only",
    "data/prior_art": "read by the survey gate (`audit/positioning.py`) only",
    "data/review": "reviewer answers, when one exists; read by the review workflow, never by the engine",
}


def test_committed_manifest_is_what_this_tree_produces() -> None:
    differences = provenance.check_gold_manifest()
    assert differences == [], (
        "engine or gold changed since data/manifests/gold_hashes.json was written: "
        + provenance.REGENERATE_HINT
        + "\n"
        + "\n".join(differences)
    )


def test_fingerprint_covers_every_package_file_and_the_rfb_engine_files() -> None:
    covered = set(provenance.fingerprint_files())
    on_disk = {p.relative_to(ROOT).as_posix() for p in (ROOT / "src/contabench").rglob("*.py")}
    assert on_disk <= covered
    assert {f"src/contabench/{rel}" for rel in ENGINE_FILES} <= covered
    assert set(provenance.FINGERPRINT_DATA_FILES) <= covered
    assert covered == set(MANIFEST["engine"]["files"])
    for rel in covered:
        assert (ROOT / rel).is_file(), rel


def test_every_data_file_the_package_names_is_fingerprinted_or_excluded_with_a_reason() -> None:
    named: set[str] = set()
    for source in (ROOT / "src/contabench").rglob("*.py"):
        text = source.read_text(encoding="utf-8")
        for match in re.finditer(r'"data"((?:\s*/\s*"[\w.\-]+")+)', text):
            named.add("data/" + "/".join(re.findall(r'"([\w.\-]+)"', match.group(1))))
        named.update(re.findall(r"data/[\w\-]+/[\w.\-]+\.(?:jsonl|json|csv|txt)", text))
    assert named, "the scan found no data path; the patterns no longer match the code"
    for rel in sorted(named):
        excluded = any(rel == key or rel.startswith(key + "/") for key in NOT_RUNTIME_INPUTS)
        assert rel in provenance.FINGERPRINT_DATA_FILES or excluded, (
            f"{rel} is named in src/contabench but is neither fingerprinted nor excluded"
        )


def test_fingerprint_changes_with_one_byte_and_the_diff_names_the_file(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "src/contabench", tmp_path / "src/contabench")
    for rel in provenance.FINGERPRINT_DATA_FILES:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    before = provenance.engine_fingerprint_full(tmp_path)
    assert before == provenance.engine_fingerprint_full(ROOT)

    for rel in ("src/contabench/rules/iss.py", "data/statutes/corpus.json", "uv.lock"):
        target = tmp_path / rel
        original = target.read_bytes()
        target.write_bytes(original + b"\n")
        after = provenance.engine_fingerprint_full(tmp_path)
        assert after["sha256"] != before["sha256"]
        diff = provenance.diff_manifests({"engine": before}, {"engine": after})
        assert any(line.startswith(f"engine.files.{rel}:") for line in diff), diff
        target.write_bytes(original)

    (tmp_path / "src/contabench/rules/new_rule.py").write_text("X = 1\n", encoding="utf-8")
    added = provenance.engine_fingerprint_full(tmp_path)
    assert added["sha256"] != before["sha256"]
    assert added["n_files"] == before["n_files"] + 1


def test_gold_hash_and_inputs_hash_move_separately() -> None:
    items, trajectories = generate_full_split("dev", n_per_family=5)
    base = provenance.hash_split(items, trajectories)
    family = "T4_iss_lc116"
    index = next(i for i, it in enumerate(items) if it.family == family)

    gold_changed = list(items)
    truth = dict(items[index].ground_truth)
    truth["planted_wrong_field"] = "0.01"
    gold_changed[index] = items[index].model_copy(update={"ground_truth": truth})
    moved = provenance.hash_split(gold_changed, trajectories)
    assert moved["families"][family]["gold_sha256"] != base["families"][family]["gold_sha256"]
    assert moved["families"][family]["inputs_sha256"] == base["families"][family]["inputs_sha256"]
    assert moved["tasks_jsonl_sha256"] != base["tasks_jsonl_sha256"]
    others = [name for name in base["families"] if name != family]
    assert all(moved["families"][name] == base["families"][name] for name in others)

    prompt_changed = list(items)
    prompt_changed[index] = items[index].model_copy(
        update={"prompt_pt": items[index].prompt_pt + " "}
    )
    moved = provenance.hash_split(prompt_changed, trajectories)
    assert moved["families"][family]["gold_sha256"] == base["families"][family]["gold_sha256"]
    assert moved["families"][family]["inputs_sha256"] != base["families"][family]["inputs_sha256"]


def test_generate_writes_the_hashes_of_the_files_it_wrote(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        app, ["generate", "--split", "dev", "--n-per-family", "5", "--out", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    for name in ("tasks", "trajectories"):
        assert manifest["hashes"][f"{name}_jsonl_sha256"] == provenance.sha256_file(
            tmp_path / f"{name}.jsonl"
        )


def test_manifest_hashes_the_size_the_committed_results_use() -> None:
    for split in provenance.HASHED_SPLITS:
        assert MANIFEST["splits"][split]["n_per_family"] == provenance.MANIFEST_N_PER_FAMILY
    baselines = json.loads((ROOT / "results/dev_baselines.json").read_text(encoding="utf-8"))
    assert MANIFEST["splits"]["dev"]["n_tasks"] == baselines["n_items"]
    assert MANIFEST["splits"]["dev"]["n_trajectories"] == baselines["n_trajectories"]
    assert MANIFEST["splits"]["dev"]["seed"] == baselines["seed"]


def test_test_frozen_is_declared_unhashed_and_is_not_generated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert "test_frozen" not in MANIFEST["splits"]
    assert "test_frozen" in MANIFEST["not_hashed"]
    generated: list[str] = []
    real = provenance.generate_full_split

    def recording(split: str, *args: object, **kwargs: object) -> object:
        generated.append(split)
        return real(split, *args, **kwargs)

    monkeypatch.setattr(provenance, "generate_full_split", recording)
    with pytest.raises(ValueError, match="not hashed"):
        provenance.split_gold_hashes("test_frozen")
    provenance.build_gold_manifest()
    assert generated == list(provenance.HASHED_SPLITS)
