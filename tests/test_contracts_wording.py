"""`CONTRACTS.md` says what the tree does about the Arm 2 tool and the T6/T7 per-tax amounts.

Two sentences of the contract were contradicted by the sentences next to them (DECISIONS.md
D059): "sandboxed Python calculator tool" beside "It executes no Python", and "they are not
scored" beside a score that reads them. Each test below ties the corrected wording to the code
it describes, so the wording fails here if the code changes.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from contabench.eval.loss import (
    TEMPORAL_COMPONENT_FIELDS,
    decompose_temporal_errors,
    score_predictions,
)
from contabench.generators.suite import TARGET_FIELDS, generate_full_split
from contabench.harness import calc_tool, controls
from contabench.harness.api_runner import parse_strict_json_prediction
from contabench.rehearsal import conditions
from contabench.schema import TRANSITION_COMPONENT_FIELDS, ModelPrediction, TaskInstance
from contabench.validators.review_pack import COMPONENT_FAMILIES, review_fields

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
# Documents that state the contract as it is now. DECISIONS.md is history and quotes the old
# sentences on purpose.
CURRENT_DOCS = ("CONTRACTS.md", "README.md", "AGENTS.md", "ISSUES.md", "docs/ARMS.md")


def _line(start: str) -> str:
    found = [ln for ln in CONTRACTS.splitlines() if ln.startswith(start)]
    assert len(found) == 1, start
    return found[0]


ARM2 = _line("- **Arm 2:**")
COMPONENTS = _line("T6 and T7 gold also carries the amount paid per tax")


# --- Arm 2: a calculator, not a sandbox ---


@pytest.mark.parametrize("doc", CURRENT_DOCS)
def test_no_current_document_promises_a_python_sandbox(doc: str) -> None:
    text = (ROOT / doc).read_text(encoding="utf-8").lower()
    for phrase in ("sandboxed python", "python sandbox", "code interpreter", "code execution"):
        assert phrase not in text, f"{doc} says {phrase!r}; Arm 2 has no such tool"


def test_arm2_line_states_the_tool_that_exists() -> None:
    assert "`Decimal` calculator tool over a whitelisted arithmetic grammar" in ARM2
    assert "is not a sandbox and executes no code" in ARM2
    assert "There is no Arm 1a variant." in ARM2
    assert "`arm2_code_tool` is a label" in ARM2
    assert "D048" in ARM2 and "D059" in ARM2


@pytest.mark.parametrize("expr", controls.TOOL_CODE_EXPRESSIONS)
def test_the_calculator_refuses_code(expr: str) -> None:
    out = calc_tool.tool_result(expr)
    assert out["ok"] is False and out["erro"] in calc_tool.ERROR_CODES


def test_the_calculator_module_runs_no_code() -> None:
    """Nothing in the tool can evaluate a string: no eval, exec, compile, import hook or process."""
    source = Path(calc_tool.__file__).read_text(encoding="utf-8")
    for name in ("eval", "exec", "compile", "__import__", "subprocess", "importlib", "os.system"):
        assert not re.search(rf"(?<![\w.]){re.escape(name)}\s*\(", source), name
        assert not re.search(rf"^\s*(import|from)\s+{re.escape(name)}\b", source, re.M), name


# --- T6/T7 per-tax amounts: what reads them and what does not ---


def test_components_line_no_longer_says_not_scored() -> None:
    assert "they are not scored" not in CONTRACTS
    assert 'says the six T6/T7 amounts "are not scored"' not in CONTRACTS
    assert "gold only" not in COMPONENTS
    for needle in (
        "`score_predictions` does not read them",
        "`decompose_temporal_errors`",
        "`stale_minus_anticipation`",
        "not registered in `PRE-REGISTRATION.md`",
        "D059",
    ):
        assert needle in COMPONENTS, needle
    for name in TRANSITION_COMPONENT_FIELDS:
        assert f"`{name}`" in COMPONENTS


def test_the_scored_names_are_the_gold_names() -> None:
    assert TEMPORAL_COMPONENT_FIELDS == TRANSITION_COMPONENT_FIELDS


def test_the_reading_is_not_registered() -> None:
    prereg = (ROOT / "PRE-REGISTRATION.md").read_text(encoding="utf-8")
    for word in ("stale_minus_anticipation", "stale_component", "anticipation_component"):
        assert word not in prereg
    for name in TRANSITION_COMPONENT_FIELDS:
        assert name not in prereg


@pytest.fixture(scope="module")
def dev():
    return generate_full_split("dev", seed=42, n_per_family=20)


def test_no_item_prompt_or_target_field_names_a_component(dev) -> None:
    items, _ = dev
    for it in items:
        assert not any(name in it.prompt_pt for name in TRANSITION_COMPONENT_FIELDS)
    for family, fields in TARGET_FIELDS.items():
        assert not set(fields) & set(TRANSITION_COMPONENT_FIELDS), family


def test_the_rehearsal_wording_that_asks_for_components_is_a_draft_outside_prompt_pt() -> None:
    assert conditions.WORDING_STATUS == "draft"
    for name in TRANSITION_COMPONENT_FIELDS:
        assert f"`{name}`" in conditions.SYSTEM_PROMPT_V2
        assert f"`{name}`" in conditions.S0_TURN2_PROMPT
        assert name not in conditions.SYSTEM_PROMPT_V1


def test_the_review_pack_reviews_the_components_where_gold_has_them() -> None:
    for family in TARGET_FIELDS:
        reviewed = set(review_fields(family)) & set(TRANSITION_COMPONENT_FIELDS)
        assert reviewed == (
            set(TRANSITION_COMPONENT_FIELDS) if family in COMPONENT_FAMILIES else set()
        )


def _answer(it: TaskInstance, components: dict[str, str] | None) -> ModelPrediction:
    """Gold total, through the strict parser, with or without volunteered components."""
    body: dict[str, object] = {"primary_tax_brl": str(it.ground_truth["primary_tax_brl"])}
    if components is not None:
        body["fields"] = components
    pred = parse_strict_json_prediction(json.dumps(body), it.task_id, "scripted", "wording")
    assert pred.parsed_ok
    return pred


def test_volunteered_components_move_the_t7_decomposition_and_nothing_in_score_predictions(
    dev,
) -> None:
    items, trajectories = dev
    treated = [t for t in trajectories if not t.is_null_flip_control]
    assert treated
    t7 = [it for traj in treated for it in traj.items]
    first = {it.task_id: traj.items[0] for traj in treated for it in traj.items}

    def stale(it: TaskInstance) -> dict[str, str]:
        # The components of the trajectory's first date, reported at every date.
        return {name: first[it.task_id].ground_truth[name] for name in TEMPORAL_COMPONENT_FIELDS}

    silent = [_answer(it, None) for it in t7]
    talkative = [_answer(it, stale(it)) for it in t7]

    for profile in ("audit_strict", "self_correction", "symmetric_l1"):
        assert score_predictions(t7, silent, profile, n_bootstrap=50) == score_predictions(
            t7, talkative, profile, n_bootstrap=50
        )

    quiet = decompose_temporal_errors(treated, {p.task_id: p for p in silent})
    loud = decompose_temporal_errors(treated, {p.task_id: p for p in talkative})
    assert quiet["stale_component_n"] == loud["stale_component_n"] > 0
    assert quiet["stale_component_reported"] == 0 and quiet["stale_component_count"] == 0
    assert loud["stale_component_reported"] == loud["stale_component_n"]
    assert loud["stale_component_count"] > 0
    assert loud["stale_minus_anticipation"] != quiet["stale_minus_anticipation"]
    # The total-level keys do not read the components.
    for key in ("exact_accuracy", "n_total"):
        assert quiet[key] == loud[key]
    assert {k: v for k, v in quiet.items() if k.startswith(("slp_", "rfl_", "ffo_", "sef_"))} == {
        k: v for k, v in loud.items() if k.startswith(("slp_", "rfl_", "ffo_", "sef_"))
    }
