"""Engine fingerprint and per-split gold hashes (`data/manifests/gold_hashes.json`).

Two questions a reader of a committed number has to be able to answer without trusting anyone:

1. *Which code produced it?* `engine_fingerprint_full` hashes every file that can change gold or
   a score: all of `src/contabench`, the data files the package reads at run time, and the
   dependency lock. It is deliberately wider than `validators.rfb_diff_fuzz.engine_fingerprint`,
   which covers only the four files the live RFB comparison exercises and stays bound to that
   receipt.
2. *Did the gold move?* `split_gold_hashes` hashes each split as `contabench generate` writes it,
   and per family separates the answer key (`gold_sha256`) from what the model is shown
   (`inputs_sha256`), so a diff says which family changed and whether the key or the question
   did.

`test_frozen` is not hashed here. Hashing it means generating it; that is left to the freeze
(`DECISIONS.md` D026). Until then the fingerprint is what binds it: the generator is a pure
function of the seed and the fingerprinted files.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from contabench.generators.suite import SPLIT_SEEDS, generate_full_split
from contabench.schema import TaskInstance, TemporalTrajectory

REPO_ROOT = Path(__file__).resolve().parents[3]
PACKAGE_DIR = Path(__file__).resolve().parents[1]
GOLD_MANIFEST_PATH = REPO_ROOT / "data" / "manifests" / "gold_hashes.json"

# Files outside the package that the package reads when it builds prompts, samples items or
# resolves dependencies. A new run-time data file must be added here; `tests/test_provenance.py`
# fails when the package opens a file under `data/` that is not listed.
FINGERPRINT_DATA_FILES: tuple[str, ...] = (
    "data/cosit/ceclam_rulings.jsonl",
    "data/statutes/corpus.json",
    "data/tipi/tipi_rates.json",
    "data/tables/simples_annexes_2027.json",
    "uv.lock",
)
# The size every committed result was generated at (`make baselines`, `eval-llm` default).
MANIFEST_N_PER_FAMILY = 100
HASHED_SPLITS: tuple[str, ...] = ("dev", "val_cal")
SCHEMA_VERSION = "1.0.0"
REGENERATE_HINT = (
    "run `make manifests`, commit the result, and explain any gold-hash change in DECISIONS.md"
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def fingerprint_files(root: Path = REPO_ROOT) -> list[str]:
    """Repository-relative POSIX paths of every fingerprinted file, sorted."""
    package = root / "src" / "contabench"
    sources = [p.relative_to(root).as_posix() for p in package.rglob("*.py")]
    return sorted([*sources, *FINGERPRINT_DATA_FILES])


def engine_fingerprint_full(root: Path = REPO_ROOT) -> dict[str, Any]:
    """Per-file SHA-256 and one combined digest over path and content, in sorted path order."""
    files = {rel: sha256_file(root / rel) for rel in fingerprint_files(root)}
    digest = hashlib.sha256()
    for rel, file_hash in files.items():
        digest.update(f"{rel}\x00{file_hash}\n".encode())
    return {"sha256": digest.hexdigest(), "n_files": len(files), "files": files}


def _canonical(payload: Any) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )


def _gold_view(item: TaskInstance) -> dict[str, Any]:
    """What the scorer reads from an item."""
    dump = item.model_dump(mode="json")
    keys = (
        "task_id",
        "family",
        "as_of",
        "cluster_id",
        "transaction_value_brl",
        "ground_truth",
        "proof_dag",
        "is_null_flip_control",
    )
    return {key: dump[key] for key in keys}


def _inputs_view(item: TaskInstance) -> dict[str, Any]:
    """What a model can be shown for an item."""
    dump = item.model_dump(mode="json")
    keys = ("task_id", "as_of", "facts", "rate_schedule", "prompt_pt", "statute_context")
    return {key: dump[key] for key in keys}


def _digest_lines(lines: list[bytes]) -> str:
    digest = hashlib.sha256()
    for line in lines:
        digest.update(line)
        digest.update(b"\n")
    return digest.hexdigest()


def hash_split(items: list[TaskInstance], trajectories: list[TemporalTrajectory]) -> dict[str, Any]:
    """Hashes of one generated split. The two file hashes are of the bytes `generate` writes."""
    families: dict[str, dict[str, Any]] = {}
    for family in sorted({it.family for it in items}):
        members = [it for it in items if it.family == family]
        families[family] = {
            "n_items": len(members),
            "items_sha256": _digest_lines([it.model_dump_json().encode("utf-8") for it in members]),
            "gold_sha256": _digest_lines([_canonical(_gold_view(it)) for it in members]),
            "inputs_sha256": _digest_lines([_canonical(_inputs_view(it)) for it in members]),
        }
    return {
        "n_tasks": len(items),
        "n_trajectories": len(trajectories),
        "tasks_jsonl_sha256": _digest_lines([it.model_dump_json().encode("utf-8") for it in items]),
        "trajectories_jsonl_sha256": _digest_lines(
            [tr.model_dump_json().encode("utf-8") for tr in trajectories]
        ),
        "families": families,
    }


def split_gold_hashes(split: str, n_per_family: int = MANIFEST_N_PER_FAMILY) -> dict[str, Any]:
    if split not in HASHED_SPLITS:
        raise ValueError(
            f"split {split!r} is not hashed: only {HASHED_SPLITS} are generated for the manifest "
            "(DECISIONS.md D026)"
        )
    items, trajectories = generate_full_split(split=split, n_per_family=n_per_family)
    return {
        "seed": SPLIT_SEEDS[split],
        "n_per_family": n_per_family,
        **hash_split(items, trajectories),
    }


def build_gold_manifest() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "engine": engine_fingerprint_full(),
        "splits": {split: split_gold_hashes(split) for split in HASHED_SPLITS},
        "not_hashed": {
            "test_frozen": {
                "seed": SPLIT_SEEDS["test_frozen"],
                "reason": (
                    "not generated for this manifest; its hash is committed at the freeze, "
                    "before any model is scored on it (DECISIONS.md D026)"
                ),
            }
        },
    }


def render_manifest(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _walk_diff(committed: Any, current: Any, path: str, out: list[str]) -> None:
    if isinstance(committed, dict) and isinstance(current, dict):
        for key in sorted(set(committed) | set(current)):
            where = f"{path}.{key}" if path else str(key)
            if key not in current:
                out.append(f"{where}: in the committed manifest, not produced now")
            elif key not in committed:
                out.append(f"{where}: produced now, not in the committed manifest")
            else:
                _walk_diff(committed[key], current[key], where, out)
    elif committed != current:
        out.append(f"{path}: committed {committed!r}, now {current!r}")


def diff_manifests(committed: dict[str, Any], current: dict[str, Any]) -> list[str]:
    """Human-readable differences, one per leaf, naming the file, split or family that moved."""
    out: list[str] = []
    _walk_diff(committed, current, "", out)
    return out


def check_gold_manifest(path: Path = GOLD_MANIFEST_PATH) -> list[str]:
    """Differences between the committed manifest and what this tree produces. Empty is a pass."""
    if not path.exists():
        return [f"{path} is missing"]
    committed = json.loads(path.read_text(encoding="utf-8"))
    return diff_manifests(committed, build_gold_manifest())
