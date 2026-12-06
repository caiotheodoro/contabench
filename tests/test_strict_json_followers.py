"""The strict-parsing follower chain is explicit and dependency-ordered (D212)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location(
        "strict_json_followers", ROOT / "scripts/strict_json_followers.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


followers = _load()


def test_the_dependency_order_is_the_order_the_artifacts_read_each_other() -> None:
    assert [name for name, _script in followers.STEPS] == [
        "strict-json-consequences",
        "strict-json-evidence",
        "strict-json-unwalked-pair-design",
        "strict-json-unwalked-pair-readiness",
    ]


def test_one_pass_calls_every_owning_builder_in_order(tmp_path: Path, monkeypatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        followers,
        "run_builder",
        lambda root, script: calls.append(script),
    )
    followers.regenerate_once(tmp_path)
    assert calls == [script for _name, script in followers.STEPS]


def test_the_fixed_point_snapshot_covers_every_output_of_the_chain() -> None:
    assert followers.OUTPUTS == [
        "data/manifests/strict_json_policy_consequences.json",
        "docs/STRICT_JSON_POLICY_CONSEQUENCES.md",
        "data/manifests/strict_json_decision_evidence.json",
        "docs/STRICT_JSON_DECISION_EVIDENCE.md",
        "data/manifests/strict_json_unwalked_pair_design.json",
        "docs/STRICT_JSON_UNWALKED_PAIR_PROTOCOL.md",
        "data/manifests/strict_json_unwalked_pair_execution_readiness.json",
        "docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md",
    ]
    assert len(followers.OUTPUTS) == len(set(followers.OUTPUTS))


def test_the_makefile_wires_the_fixed_point_runner_without_weakening_the_owning_checks() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "strict-json-followers:" in makefile
    assert "scripts/strict_json_followers.py" in makefile
    for check in (
        "strict-json-consequences-check",
        "strict-json-evidence-check",
        "strict-json-unwalked-pair-design-check",
        "strict-json-unwalked-pair-readiness-check",
    ):
        assert f"{check}:" in makefile
