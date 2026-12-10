"""Controls of the statute re-measurement protocol tools. No mutant is planted, no suite is run."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

needs_git_checkout = pytest.mark.skipif(
    not (ROOT / ".git").exists(),
    reason="a copy without .git cannot read HEAD or history",
)


def _tool():
    name = "statute_remeasure_protocol"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@needs_git_checkout
def test_selftest_of_the_classification_and_operator_blocks_passes() -> None:
    assert _tool().selftest(ROOT) == 0


def test_no_operator_block_sets_authorization_or_weakens_a_precondition() -> None:
    tool = _tool()
    for block in tool.command_blocks():
        text = block["bash"]
        assert tool.load_sm(ROOT).HEAVY_ENV + "=" not in text, block["id"]
        for partial in ("--only", "--recheck", "--regeneration-only", "--summarise"):
            assert partial not in text, (block["id"], partial)


def test_survivors_and_control_failures_are_outcomes_not_acceptance() -> None:
    tool = _tool()
    facts = tool._synthetic(["M01", "M02"])
    facts["report"]["rows"][0]["killed_by_behaviour_test"] = False
    facts["journal_rows"]["M01"]["killed_by_behaviour_test"] = False
    verdict = tool.classify_bundle(facts, "c" * 40)
    assert verdict["class"] == "valid_measurement"
    assert verdict["outcome"]["survivors"] == ["M01"]
    assert verdict["outcome"]["n_control_failures"] == len(facts["journal_control"])
