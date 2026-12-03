"""Closure matrix (DECISIONS.md D103): current, complete, nothing closed by fiat, refusals hold."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import closure_matrix as cm  # noqa: E402
import freeze_tools  # noqa: E402


@pytest.fixture(scope="module")
def matrix() -> dict:
    return json.loads((ROOT / cm.MATRIX_REL).read_text(encoding="utf-8"))


def test_committed_matrix_and_documents_are_what_the_tree_gives() -> None:
    for rel, text in cm.outputs().items():
        assert (ROOT / rel).read_text(encoding="utf-8") == text, f"{rel}: run make closure-matrix"


def test_spec_has_no_problem_and_every_issue_is_accounted_for(matrix: dict) -> None:
    spec = cm.load_spec()
    assert cm.spec_problems(spec) == []
    issues = {int(n) for n in re.findall(r"^## (\d+)\. ", (ROOT / "ISSUES.md").read_text(), re.M)}
    covered = {g["issue"] for g in matrix["gates"] if g["issue"] is not None}
    covered |= {row["issue"] for row in spec["closed_issues"]}
    covered |= {int(n) for n in spec["issues_carried_by_freeze_items"]}
    assert issues <= covered


def test_every_freeze_item_is_a_gate_with_the_state_the_checklist_gives(matrix: dict) -> None:
    by_id = {g["id"]: g for g in matrix["gates"]}
    report = freeze_tools.readiness()
    for item in report["items"]:
        gate = by_id[f"freeze:{item['id']}"]
        assert gate["stage"] == item["stage"]
        if gate["volatile"]:
            assert gate["state"] == "open"
        else:
            assert (gate["state"] == "closed") == (item["status"] == "pass"), item["id"]


def test_nothing_is_signed_waived_or_ready(matrix: dict) -> None:
    assert matrix["signatures"]["standing"] == {}
    assert all(g["state"] in ("open", "closed") for g in matrix["gates"])
    assert all(a["refused"] for a in matrix["actions"].values())
    for action in ("leak_probe", "freeze_generation", "confirmatory_run"):
        gates = [r["gate"] for r in matrix["actions"][action]["reasons"]]
        assert f"authorization:{action}" in gates
    closed = [g for g in matrix["gates"] if g["state"] == "closed"]
    assert all(g["probe"] is not None and not g["volatile"] for g in closed)


def test_open_gates_say_what_is_missing_and_staged_gates_quote_their_basis(matrix: dict) -> None:
    for g in matrix["gates"]:
        if g["state"] == "open":
            assert g["evidence_missing"], g["id"]
        if g["stage"] != "unstaged":
            basis = g["stage_basis"]
            assert basis["quote"] in (ROOT / basis["path"]).read_text(encoding="utf-8"), g["id"]


def test_order_respects_the_dependencies(matrix: dict) -> None:
    layer = {g["id"]: g["layer"] for g in matrix["gates"]}
    for g in matrix["gates"]:
        assert all(layer[d] < g["layer"] for d in g["depends_on"]), g["id"]
    engine = {g["id"] for g in matrix["gates"] if g["may_change_engine"]}
    for late in ("freeze:leak-evidence-current", "issue-25-named-defects-full-run"):
        assert engine <= set(next(g for g in matrix["gates"] if g["id"] == late)["depends_on"])


def test_committed_controls_are_what_the_tree_gives_and_all_held() -> None:
    report = cm.controls()
    assert (ROOT / cm.CONTROLS_REL).read_text(encoding="utf-8") == cm.render(report)
    assert report["all_held"] and report["n_held"] == report["n_controls"]
    names = {c["control"] for c in report["controls"]}
    assert {"after_an_unclosed_code_span", "inside_a_math_block", "html_comment"} <= names
    assert any(n.startswith("positive_") for n in names)


def test_preflight_exits_two_on_every_action_and_the_script_cannot_act(capsys) -> None:
    for action in ("tag", "freeze_generation", "confirmatory_run"):
        assert cm.main(["preflight", action]) == 2
        assert "performs nothing and authorizes nothing" in capsys.readouterr().out
    source = (ROOT / "scripts" / "closure_matrix.py").read_text(encoding="utf-8")
    for needle in ("contabench.generators", "generate_full_split", "authorize(", '"tag", "-a"',
                   "git\", \"tag", "git\", \"push"):  # fmt: skip
        assert needle not in source, needle
    assert f"{cm.SIGN}: D" not in (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
