"""The versioned prompt manifest: which frame the tree renders, and the hash of what it renders.

`data/manifests/prompt_manifest.json` records the frame of `generators/prompt_frame.py` (its
version, its text, its hash), the versions that existed before, and for `dev` and `val_cal` at
the hashed population size a SHA-256 per family over the rendered prompts. A change to the frame
or to any prompt makes the file stale; `tests/test_prompt_frame.py` then fails until
`make prompt-manifest` is run, and the frame version must have been bumped if the frame moved
(DECISIONS D058). `test_frozen` is refused before it is generated.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from contabench.generators.prompt_frame import (
    FRAME_HISTORY,
    PROMPT_FRAME_VERSION,
    frame_payload,
    frame_sha256,
)
from contabench.generators.suite import SPLIT_SEEDS, generate_full_split

SCHEMA_VERSION = "1.0.0"
MANIFEST_SPLITS: tuple[str, ...] = ("dev", "val_cal")
POPULATION_N_PER_FAMILY = 100
MANIFEST_PATH = "data/manifests/prompt_manifest.json"


class PromptManifestError(ValueError):
    """The request names a split the prompt manifest never renders."""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prompts_sha256(items: list[Any]) -> str:
    """SHA-256 over `task_id<TAB>sha256(prompt)` lines in generation order."""
    return _sha("".join(f"{it.task_id}\t{_sha(it.prompt_pt)}\n" for it in items))


def split_block(split: str) -> dict[str, Any]:
    if split not in MANIFEST_SPLITS:
        raise PromptManifestError(
            f"the prompt manifest is defined for {MANIFEST_SPLITS} only; got {split!r}"
        )
    items, _ = generate_full_split(
        split=split,  # type: ignore[arg-type]
        seed=SPLIT_SEEDS[split],
        n_per_family=POPULATION_N_PER_FAMILY,
    )
    families: dict[str, Any] = {}
    for family in sorted({it.family for it in items}):
        members = [it for it in items if it.family == family]
        families[family] = {"n_prompts": len(members), "prompts_sha256": prompts_sha256(members)}
    return {
        "seed": SPLIT_SEEDS[split],
        "n_prompts": len(items),
        "prompts_sha256": prompts_sha256(items),
        "families": families,
    }


def build_prompt_manifest() -> dict[str, Any]:
    versions = [entry["version"] for entry in FRAME_HISTORY]
    if versions[-1] != PROMPT_FRAME_VERSION or len(set(versions)) != len(versions):
        raise PromptManifestError(
            f"FRAME_HISTORY {versions} must end at the current version {PROMPT_FRAME_VERSION} "
            "and list each version once"
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_by": "contabench prompt-manifest (make prompt-manifest)",
        "decision": "D058",
        "frame": {**frame_payload(), "sha256": frame_sha256(), "per_split": False},
        "frame_history": list(FRAME_HISTORY),
        "n_per_family": POPULATION_N_PER_FAMILY,
        "splits": {split: split_block(split) for split in MANIFEST_SPLITS},
        "not_rendered": {
            "test_frozen": (
                "not generated here; it is rendered with the same frame because the renderer "
                "takes no split (src/contabench/generators/suite.py, _render_prompt)"
            )
        },
        "cached_answers": (
            "an answer is reused only while the SHA-256 of the prompt the tree renders equals "
            "the hash stored in its row (harness/api_runner.py); answers given under another "
            "frame version are listed as pending in data/manifests/pilot_pending_amendments.json"
        ),
    }


def render_manifest(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
