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
import subprocess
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


def _toy_validate_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    git("config", "user.email", "test@example.invalid")
    git("config", "user.name", "Test")
    toy = repo / "validate-toy"
    state = tmp_path / "toy-state"
    toy.write_text(
        "#!/bin/sh\n"
        f'if [ ! -f "{state}" ]; then\n'
        "  echo first-attempt-start\n"
        f'  touch "{state}"\n'
        "  sleep 30\n"
        "else\n"
        "  echo second-attempt-success\n"
        "fi\n",
        encoding="utf-8",
    )
    toy.chmod(0o755)
    git("add", "validate-toy")
    git("commit", "-q", "-m", "toy validate command")
    return repo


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


@needs_git
def test_validate_attempt_logs_are_attempt_specific_and_preserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression for the wave-18 verifier defect: one per-commit log path let a later exact
    attempt overwrite the durable log named by an earlier timeout/interruption row."""
    repo = _toy_validate_repo(tmp_path)
    monkeypatch.setattr(ig, "gate_config", lambda _repo: {"required_command": "./validate-toy"})
    out_dir = tmp_path / "receipts"

    with pytest.raises(ig.ValidateRunTimeout):
        ig.record_validate(repo, None, False, out_dir, validate_timeout=1)
    receipt = ig.record_validate(repo, None, False, out_dir)

    progress = ig.load_validate_progress(ig.validate_progress_path(out_dir, receipt["commit"]))
    assert progress is not None
    first, second = progress["attempts"]
    assert first["state"] == "timeout"
    assert second["state"] == "finished"
    first_log = Path(first["log"])
    second_log = Path(second["log"])
    assert first_log != second_log
    assert first_log.name != f"{receipt['commit']}.log"
    assert second_log.name != f"{receipt['commit']}.log"
    assert "first-attempt-start" in first_log.read_text(encoding="utf-8")
    assert "second-attempt-success" in second_log.read_text(encoding="utf-8")
    assert "first-attempt-start" not in second_log.read_text(encoding="utf-8")


def test_a_pre_repair_shared_log_row_and_file_are_preserved(tmp_path: Path) -> None:
    sha = "1" * 40
    out_dir = tmp_path / "receipts"
    legacy_log = out_dir / f"{sha}.log"
    out_dir.mkdir()
    legacy_log.write_text("wave-18 interrupted attempt\n", encoding="utf-8")
    doc = ig.initial_validate_progress(tmp_path, sha, "2" * 40, "make validate")
    doc["attempts"] = [{"attempt": 1, "state": "timeout", "log": str(legacy_log)}]
    ig.write_json_atomic(ig.validate_progress_path(out_dir, sha), doc)

    begun, _, number = ig.begin_validate_progress(
        tmp_path, out_dir, sha, "2" * 40, "make validate", "in_place"
    )

    assert number == 2
    new_log = Path(ig.current_validate_attempt(begun, number)["log"])
    assert new_log != legacy_log
    assert legacy_log.read_text(encoding="utf-8") == "wave-18 interrupted attempt\n"
    assert begun["attempts"][0] == doc["attempts"][0]


def test_an_existing_validate_attempt_log_is_never_truncated(tmp_path: Path) -> None:
    sha = "1" * 40
    log_path = ig.validate_log_path(tmp_path, sha, 1)
    log_path.write_text("historical log\n", encoding="utf-8")
    with pytest.raises(FileExistsError):
        ig.open_validate_log(log_path)

    assert log_path.read_text(encoding="utf-8") == "historical log\n"


@needs_git
def test_a_validate_log_collision_starts_no_process_and_is_not_a_validation_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _toy_validate_repo(tmp_path)
    monkeypatch.setattr(ig, "gate_config", lambda _repo: {"required_command": "./validate-toy"})
    state = tmp_path / "toy-state"
    sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    out_dir = tmp_path / "receipts"
    out_dir.mkdir()
    log_path = ig.validate_log_path(out_dir, sha, 1)
    log_path.write_text("foreign bytes\n", encoding="utf-8")

    with pytest.raises(FileExistsError):
        ig.record_validate(repo, None, False, out_dir)

    assert not state.exists()
    assert log_path.read_text(encoding="utf-8") == "foreign bytes\n"
    progress = ig.load_validate_progress(ig.validate_progress_path(out_dir, sha))
    assert progress is not None
    (attempt,) = progress["attempts"]
    assert attempt["state"] == "interrupted"
    assert attempt["interruption"]["kind"] == "log_path_collision"
    assert attempt["interruption"]["validation_failure"] is False
    assert attempt["log_written"] is False


def test_portable_adoption_matching_refuses_a_consistently_malformed_raw_receipt() -> None:
    sha = "6bffc9105af64c696a1cf4166eca6e1a1bc82f2a"
    receipt_dir = ROOT / "data" / "integration" / "validate_receipts"
    raw = json.loads((receipt_dir / f"{sha}.json").read_text(encoding="utf-8"))
    package = json.loads((receipt_dir / f"{sha}.portable.json").read_text(encoding="utf-8"))
    assert ig.portable_package_matches_raw(package, raw) is True

    for key, value in (
        ("rc", "2"),
        ("mode", "synthetic_mode"),
        ("clean_before", False),
        ("clean_after", False),
    ):
        mutated_raw = json.loads(json.dumps(raw))
        mutated_package = json.loads(json.dumps(package))
        mutated_raw[key] = value
        mutated_package[key] = value
        mutated_package["raw_receipt"]["sanitized_copy"] = mutated_raw
        assert ig.portable_package_matches_raw(mutated_package, mutated_raw) is False, key

    mutated_raw = json.loads(json.dumps(raw))
    mutated_package = json.loads(json.dumps(package))
    mutated_raw["progress"]["machine_local_path_recorded"] = True
    mutated_package["raw_receipt"]["sanitized_copy"] = mutated_raw
    assert ig.portable_package_matches_raw(mutated_package, mutated_raw) is False

    mutated_raw = json.loads(json.dumps(raw))
    mutated_package = json.loads(json.dumps(package))
    mutated_raw["progress"]["attempt"] = True
    mutated_package["log"]["attempt"] = True
    mutated_package["progress"]["attempt"] = True
    mutated_package["raw_receipt"]["sanitized_copy"] = mutated_raw
    assert ig.portable_package_matches_raw(mutated_package, mutated_raw) is False

    mutated_raw = json.loads(json.dumps(raw))
    mutated_package = json.loads(json.dumps(package))
    mutated_raw["python"] = 1
    mutated_raw["environment"]["host"]["system"] = 1
    mutated_package["environment"] = mutated_raw["environment"]
    mutated_package["raw_receipt"]["sanitized_copy"] = mutated_raw
    assert ig.portable_package_matches_raw(mutated_package, mutated_raw) is False
