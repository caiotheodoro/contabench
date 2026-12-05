"""The strict-parsing unwalked-pair readiness package is current, executable-shaped and decides nothing."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import strict_json_migration as migration  # noqa: E402
import strict_json_unwalked_pair_execution_readiness as readiness  # noqa: E402
import strict_json_unwalked_pair_run_control as control  # noqa: E402


@pytest.fixture(scope="module")
def built() -> dict:
    return readiness.build()


def test_committed_manifest_and_document_block_are_what_the_tree_produces(built: dict) -> None:
    assert readiness.OUT.read_text(encoding="utf-8") == readiness.render_json(built)
    doc = readiness.DOC.read_text(encoding="utf-8")
    assert doc == readiness.doc_with_block(doc, readiness.render_block(built))


def test_it_holds_no_digest_and_neither_script_signs_or_acts(built: dict) -> None:
    assert not readiness.holds_a_digest(readiness.OUT.read_text(encoding="utf-8"))
    assert not readiness.holds_a_digest(readiness.DOC.read_text(encoding="utf-8"))
    assert built["no_signature_written"] and built["chooses_no_policy"] and built["selects_no_pair"]
    for path in (
        ROOT / "scripts" / "strict_json_unwalked_pair_execution_readiness.py",
        ROOT / "scripts" / "strict_json_unwalked_pair_run_control.py",
    ):
        text = path.read_text(encoding="utf-8")
        assert "SIGNS-STRICT-JSON" not in text
        assert "WITHDRAWS-STRICT-JSON" not in text
        assert "generate_full_split" not in text


def test_readiness_is_blocked_for_the_reasons_the_tree_has(built: dict) -> None:
    assert built["readiness_state"] == "blocked" and built["ready_to_execute"] is False
    blockers = {b["blocker"]: b["evidence"] for b in built["blockers"]}
    assert "operator pair selection is undecided" in blockers
    assert "the committed rehearsal harness lacks the proposed scenarios" in blockers
    missing = blockers["the committed rehearsal harness lacks the proposed scenarios"]
    assert len(missing) == len(built["pair_selection_matrix"])
    signoff = json.loads((ROOT / migration.RECORD_REL).read_text(encoding="utf-8"))
    assert signoff["status"] == "unsigned"


def test_pair_selection_matrix_is_the_design_matrix_with_consequences_and_no_selection(
    built: dict,
) -> None:
    design_report = json.loads((ROOT / readiness.DESIGN_REL).read_text(encoding="utf-8"))
    want = [p for p in design_report["pairs"] if p["state"] == "unwalked"]
    rows = built["pair_selection_matrix"]
    assert [r["pair"] for r in rows] == [p["pair"] for p in want]
    for row, source in zip(rows, want, strict=True):
        assert row["scenario"]["name"] == source["proposed_scenario"]["name"]
        assert row["scenario"]["present_in_committed_harness"] is False
        assert row["evidence_state_today"] == "not_run"
        assert row["execution_readiness"] == "blocked"
        assert row["selection"] == {
            "state": "undecided",
            "selected": None,
            "decided_by": None,
            "recording_entry": None,
            "note": "walking a pair is evidence production, not adoption of either policy",
        }
        pred = row["predicted_consequences"]
        assert (
            pred["t1_real_rows_whose_stored_reading_moves"]
            == source["predicted"]["t1_real_rows_whose_stored_reading_moves"]
        )
        assert pred["readme_rows_changed"] == source["predicted"]["readme_rows_changed"]
        assert (
            pred["n_files_holding_a_hash_that_moves"]
            == source["predicted"]["n_files_holding_a_hash_that_moves"]
        )


def test_commands_cover_every_run_and_shell_parse_without_executing(built: dict) -> None:
    commands = {c["id"]: c for c in built["commands"]}
    assert "setup-durable-roots" in commands and "collect-evidence" in commands
    for run in control.RUNS:
        for phase in ("install", "context-and-preflight", "dry-run", "rehearsal", "archive"):
            assert f"{run}-{phase}" in commands
    for cmd in built["commands"]:
        done = subprocess.run(["bash", "-n"], input=cmd["command"], text=True, capture_output=True)
        assert done.returncode == 0, (cmd["id"], done.stderr)
        assert "$STRICT_JSON_LOG_ROOT" in cmd["command"] or cmd["phase"] == "restoration-control"
        assert "OPENCODE_API_KEY" not in cmd["command"] or "-u OPENCODE_API_KEY" in cmd["command"]
        assert (
            "CONTABENCH_API_KEY" not in cmd["command"] or "-u CONTABENCH_API_KEY" in cmd["command"]
        )
    assert "UV_PYTHON=3.15" in commands["R2-install"]["command"]
    assert "TZ=America/Sao_Paulo" in commands["R3-rehearsal"]["command"]
    assert "PYTHONHASHSEED=random" in commands["R3-rehearsal"]["command"]
    assert commands["R1-rehearsal"]["blocked_today"] is True
    assert commands["R1-context-and-preflight"]["blocked_today"] is False


def test_machine_context_names_secret_presence_but_never_copies_a_secret_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENCODE_API_KEY", "secret-value-that-must-not-appear")
    context = control.machine_context(ROOT)
    assert context["secret_environment_names_present"] == ["OPENCODE_API_KEY"]
    assert "secret-value-that-must-not-appear" not in json.dumps(context)


def test_preflight_controls_fail_on_wrong_environment_secret_and_inside_paths(
    tmp_path: Path,
) -> None:
    report = control.preflight(
        "R1",
        ROOT / "inside-work",
        ROOT / "inside-log",
        env={"LC_ALL": "C", "TZ": "UTC", "PYTHONHASHSEED": "0", "OPENCODE_API_KEY": "x"},
    )
    checks = {c["check"]: c["held"] for c in report["checks"]}
    assert report["ready"] is False
    assert checks["environment_is_the_matrix_row"] is False
    assert checks["no_secret_environment_name"] is False
    assert checks["work_dir_outside_the_repository"] is False
    assert checks["log_dir_outside_the_repository"] is False
    assert checks["unwalked_pair_scenarios_are_in_the_harness"] is False


def test_preflight_positive_shape_when_harness_and_git_controls_hold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenarios = tuple(
        (name, {"amount_type": "number_plain"}) for name in control.proposed_scenarios()
    )
    monkeypatch.setattr(migration, "SCENARIOS", migration.SCENARIOS + scenarios)
    monkeypatch.setattr(
        control,
        "git_state",
        lambda root=ROOT: {
            "inside_work_tree": True,
            "head": None,
            "status_porcelain_lines": 0,
            "clean": True,
        },
    )
    report = control.preflight(
        "R1",
        tmp_path / "work",
        tmp_path / "logs",
        env={"LC_ALL": "C.UTF-8", "TZ": "UTC", "PYTHONHASHSEED": "0"},
    )
    checks = {c["check"]: c["held"] for c in report["checks"]}
    assert checks["unwalked_pair_scenarios_are_in_the_harness"] is True
    assert checks["tree_is_clean"] is True and checks["work_dir_empty_or_absent"] is True
    if f"{sys.version_info.major}.{sys.version_info.minor}" == control.expected_interpreter("R1"):
        assert report["ready"] is True


def test_compare_trees_byte_controls_ignore_only_cache_and_vcs_directories(tmp_path: Path) -> None:
    left = tmp_path / "left"
    right = tmp_path / "right"
    for root in (left, right):
        (root / "d").mkdir(parents=True)
        (root / "d" / "same.txt").write_text("same", encoding="utf-8")
        (root / ".git").mkdir()
        (root / ".git" / "x").write_text("different ignored", encoding="utf-8")
        (root / "__pycache__").mkdir()
        (root / "__pycache__" / "x.pyc").write_bytes(b"different ignored")
    (left / "d" / "changed.txt").write_text("left", encoding="utf-8")
    (right / "d" / "changed.txt").write_text("right", encoding="utf-8")
    (right / "extra.txt").write_text("extra", encoding="utf-8")
    report = control.compare_trees(left, right)
    assert report["same_bytes"] is False
    assert report["differing"] == ["d/changed.txt"]
    assert report["only_right"] == ["extra.txt"]


def test_archive_refuses_to_overwrite_and_collect_empty_root_signs_nothing(tmp_path: Path) -> None:
    fake = tmp_path / "fake-tree"
    for rel in control.ARCHIVED:
        path = fake / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n" if rel.endswith(".json") else "x\n", encoding="utf-8")
    logs = tmp_path / "logs"
    record = control.archive_run("R1", logs, root=fake)
    assert len(record["files"]) == len(control.ARCHIVED) and record["missing"] == []
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        control.archive_run("R1", logs, root=fake)

    collected = control.collect(tmp_path / "empty-logs")
    assert collected["runs_agree_byte_for_byte"] is False
    assert collected["machine_interpreter_controls"]["contexts_present"] == []
    assert collected["machine_interpreter_controls"]["r1_and_r4_nodes_differ"] is None
    assert collected["no_signature_written"] and collected["chooses_no_policy"]
    assert len(collected["pairs"]) == len(control.proposed_scenarios())
    assert all(p["evidence_state"] == "not_run" for p in collected["pairs"])
    assert all(p["harness_facts_complete"] is False for p in collected["pairs"])
    assert all("restored_from_history" in p["unevaluated_conditions"] for p in collected["pairs"])


def test_collect_reports_a_corrupt_archived_manifest_instead_of_crashing(tmp_path: Path) -> None:
    corrupt = tmp_path / "logs" / "R1" / "tree-artifacts"
    corrupt.mkdir(parents=True)
    (corrupt / Path(migration.MANIFEST_REL).name).write_text("not json\n", encoding="utf-8")
    report = control.collect(tmp_path / "logs")
    row = next(r for r in report["runs"] if r["run"] == "R1")
    assert row["manifest_archived"] is True and row["manifest_parses"] is False
    assert all(p["evidence_state"] == "not_run" for p in report["pairs"])


def test_signature_checklist_is_unchecked_and_puts_the_operator_at_the_pen(built: dict) -> None:
    checklist = built["operator_signature_checklist"]
    assert len(checklist) >= 8
    assert all(item["checked"] is False and item["checked_by"] is None for item in checklist)
    text = "\n".join(item["what_must_be_true"] for item in checklist)
    assert "the operator, not this package" in text
    assert "no rerun is used to make a failure disappear" in text
