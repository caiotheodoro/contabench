"""`data/manifests/arm_harness.json`: what the arm harnesses do with no model in the loop.

Three blocks, all integers, hashes and constants: the Arm 1a retrieval contract with how often
BM25 returned text of an item's gold rules on `dev` and `val_cal`; the Arm 2 tool contract; and
the scripted controls of `harness/controls.py` through every arm on the first items of `dev`.
`test_frozen` is never generated here.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from contabench.harness import tool_loop
from contabench.harness.controls import CONTROL_MAX_TOKENS, run_all_controls
from contabench.harness.retrieval import (
    default_retriever,
    retrieval_diagnostics,
    retrieval_log_rows,
)
from contabench.harness.summaries import DEFAULT_N_PER_FAMILY, arm_run_items

MANIFEST_PATH = Path(__file__).resolve().parents[3] / "data" / "manifests" / "arm_harness.json"
SCHEMA_VERSION = "1.0.0"
RETRIEVAL_SPLITS: tuple[str, ...] = ("dev", "val_cal")
CONTROL_SPLIT = "dev"
CONTROL_LIMIT_PER_FAMILY = 10


def build_manifest() -> dict[str, Any]:
    retriever = default_retriever()
    splits: dict[str, Any] = {}
    for split in RETRIEVAL_SPLITS:
        items = arm_run_items(split, 0, DEFAULT_N_PER_FAMILY)
        log = "".join(
            json.dumps(row, sort_keys=True) + "\n" for row in retrieval_log_rows(retriever, items)
        )
        splits[split] = {
            "n_items": len(items),
            "retrieval_log_sha256": hashlib.sha256(log.encode("utf-8")).hexdigest(),
            **retrieval_diagnostics(retriever, items),
        }
    control_items = arm_run_items(CONTROL_SPLIT, CONTROL_LIMIT_PER_FAMILY, DEFAULT_N_PER_FAMILY)
    with tempfile.TemporaryDirectory(prefix="contabench-controls-") as tmp:
        controls = run_all_controls(control_items, Path(tmp))
    return {
        "schema_version": SCHEMA_VERSION,
        "what_this_is": (
            "Harness checks computed with no model call. Scripted controls read the gold, so "
            "their counts are not a result about any model. Retrieval counts are excerpt-level: "
            "a gold rule counts as retrieved when any retrieved chunk is cut from an excerpt the "
            "corpus lists under it."
        ),
        "n_per_family": DEFAULT_N_PER_FAMILY,
        "arm1a_retrieval": {
            "config": asdict(retriever.config),
            "config_sha256": retriever.config_sha256,
            "corpus_sha256": retriever.corpus_sha256,
            "n_chunks": len(retriever.chunks),
            "splits": splits,
        },
        "arm2_tool_contract": tool_loop.contract(),
        "scripted_controls": {
            "split": CONTROL_SPLIT,
            "limit_per_family": CONTROL_LIMIT_PER_FAMILY,
            "max_tokens": CONTROL_MAX_TOKENS,
            "token_counts": "character counts of scripted text, not tokens",
            "arms": controls,
        },
    }


def render_manifest(manifest: dict[str, Any]) -> str:
    return json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
