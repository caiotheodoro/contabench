"""The order of an integration (wave-7 verifier W7-2, DECISIONS.md D160).

`scripts/integration_gate.py` reads a commit the way `make test` starts, records a first-parent
chain with the commits that cannot be tested, and holds a push of a gated ref to a local receipt
of `make validate` on the commit pushed. These tests hold four things: the planted cases on a
scripted repository say what they were made to say and the committed record of them is what the
script gives; the committed chain records are of the history they name and the document blocks
are what they give; the record of the wave-7 integration says of its merges what D155 says in
words; and the gate file names the integration branches, the default branch and tags.

None reruns a check of this repository at an old commit, hashes a file under `src/`, or reads a
model output: a comment added to an engine file changes no outcome here. No `test_frozen`.
"""

from __future__ import annotations

import fnmatch
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location(
    "_integration_gate", ROOT / "scripts" / "integration_gate.py"
)
assert _spec is not None and _spec.loader is not None
ig = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ig)

needs_git = pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("make") is None,
    reason="the scripted repository needs git and make",
)
needs_working_tree = pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(),
    reason="a copy without .git has no history to hold the chain records to",
)

WAVE7 = ROOT / ig.CHAIN_DIR_REL / "wave7-integrated.json"


def _wave7() -> dict:
    return json.loads(WAVE7.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- planted cases


@needs_git
def test_planted_cases_hold_and_the_committed_record_is_what_the_script_gives() -> None:
    doc = ig.controls()
    not_held = [row["name"] for row in doc["rows"] if not row["held"]]
    assert not not_held, not_held
    committed = (ROOT / ig.CONTROLS_REL).read_text(encoding="utf-8")
    assert committed == ig.render_json(doc), "make integration-gate-controls"


# ---------------------------------------------------------------- records against the tree


def test_the_document_blocks_are_what_the_records_give() -> None:
    assert (ROOT / ig.DOC_REL).read_text(encoding="utf-8") == ig.doc_with_blocks(ROOT)


def test_every_chain_record_is_consistent_with_itself() -> None:
    paths = ig.chain_paths(ROOT)
    assert paths, "no chain record is committed"
    for path in paths:
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc["schema"] == ig.CHAIN_SCHEMA
        assert doc["name"] == path.stem
        assert doc["summary"] == ig.chain_summary(doc)
        for row in doc["rows"]:
            assert row["testable"] == ig.row_testable(row), row["commit"]


@needs_working_tree
def test_every_chain_record_is_of_the_history_it_names() -> None:
    problems, notes = ig.tree_problems(ROOT)
    assert not problems, problems
    if notes:
        from history import missing_history

        missing_history("; ".join(notes))


def test_a_row_edited_to_collect_is_refused_by_the_record_check() -> None:
    doc = _wave7()
    failing = [i for i, r in enumerate(doc["rows"]) if r["collect"]["state"] != "collects"]
    assert failing, "the wave-7 record names no commit that fails collection"
    forged = json.loads(json.dumps(doc))
    forged["rows"][failing[0]]["collect"]["state"] = "collects"
    problems, _ = ig.chain_record_problems(ROOT, forged, "forged")
    assert any("testable" in p or "summary" in p for p in problems), problems


# ---------------------------------------------------------------- what D155 says in words


def test_the_wave7_record_says_of_its_merges_what_d155_says() -> None:
    """D155: the merges from D146 to D154 fail `make test` at collection and those from D147 to
    D154 fail tests/test_generated_staleness.py; the head of the chain is testable."""
    doc = _wave7()
    rows = doc["rows"]

    def merged(n: int) -> int:
        tag = f"(renumbered D{n})"
        idx = [i for i, r in enumerate(rows) if r["merge"] and tag in r["subject"]]
        assert len(idx) == 1, tag
        return idx[0]

    d146, d147, d154 = merged(146), merged(147), merged(154)
    not_collecting = {r["commit"] for r in rows if r["collect"]["state"] != "collects"}
    assert {r["commit"] for r in rows[d146 : d154 + 1]} <= not_collecting
    assert rows[d146 - 1]["collect"]["state"] == "collects"
    for r in rows[d146 : d154 + 1]:
        assert "tests/test_decision_scope.py" in r["collect"]["error_files"], r["commit"]
    staleness = next(
        p for p in doc["summary"]["probes"] if p["path"] == "tests/test_generated_staleness.py"
    )
    assert {r["commit"] for r in rows[d147 : d154 + 1]} <= set(staleness["failing"])
    assert doc["summary"]["head_testable"] is True


# ---------------------------------------------------------------- the gate file


def test_the_gate_names_integration_branches_main_and_tags_and_not_lanes() -> None:
    cfg = ig.gate_config(ROOT)
    assert cfg["required_command"] == "make validate"
    pats = [g["pattern"] for g in cfg["gated_refs"]]
    for g in cfg["gated_refs"]:
        assert len(g["reason"].strip()) >= 12

    def gated(ref: str) -> bool:
        return any(fnmatch.fnmatchcase(ref, p) for p in pats)

    assert gated("refs/heads/contabench-wave7-integrated")
    assert gated("refs/heads/contabench-wave8-integrated")
    assert gated("refs/heads/main")
    assert gated("refs/tags/prereg-v1")
    assert not gated("refs/heads/contabench-wave8/merge-bisectability-validation-order-hardening")
    assert "validate:" in (ROOT / "Makefile").read_text(encoding="utf-8")


def test_the_hook_text_calls_the_script_of_the_tree_checked_out() -> None:
    assert 'scripts/integration_gate.py" pre-push "$@"' in ig.HOOK_TEXT
    assert ig.HOOK_TEXT.startswith("#!/bin/sh\n")


def test_validate_log_paths_are_attempt_specific_and_never_commit_only() -> None:
    sha = "a" * 40
    first = ig.validate_log_path(ROOT, sha, 1)
    second = ig.validate_log_path(ROOT, sha, 2)
    assert first != second
    assert first.name == f"{sha}.attempt-1.log"
    assert second.name == f"{sha}.attempt-2.log"
    assert first.name != f"{sha}.log"
    with pytest.raises(RuntimeError, match="start at 1"):
        ig.validate_log_path(ROOT, sha, 0)


def test_validate_progress_harvest_preserves_later_completion_and_marks_only_dead_running(
    tmp_path: Path,
) -> None:
    sha = "1" * 40
    out_dir = tmp_path / "receipts"
    doc = ig.initial_validate_progress(tmp_path, sha, "2" * 40, "make validate")
    doc["attempts"] = [
        {"attempt": 1, "state": "interrupted", "pid": 99999999, "pid_start_time": "1"},
        {"attempt": 2, "state": "finished", "rc": 0},
    ]
    doc["state"] = "completed"
    ig.write_json_atomic(ig.validate_progress_path(out_dir, sha), doc)

    harvested, changed, state = ig.harvest_validate_progress(tmp_path, out_dir, sha)
    assert state == "completed"
    assert changed is False
    assert harvested["state"] == "completed"

    doc["attempts"].append(
        {"attempt": 3, "state": "running", "pid": 99999999, "pid_start_time": "1"}
    )
    doc["state"] = "running"
    ig.write_json_atomic(ig.validate_progress_path(out_dir, sha), doc)
    harvested, changed, state = ig.harvest_validate_progress(tmp_path, out_dir, sha)
    assert state == "interrupted"
    assert changed is True
    assert harvested["attempts"][-1]["interruption"]["kind"] == "unobserved_interruption"
    assert harvested["attempts"][1]["state"] == "finished"
