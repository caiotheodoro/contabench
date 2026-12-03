"""The strict-parsing migration rehearsal and the signature gate (DECISIONS.md D113).

No model call, no `test_frozen` item. The rehearsal itself takes minutes and is not rerun here:
these tests hold the committed manifest to the files it depends on, the source variants to the
packet's policies, and the signature gate to its negative controls.
"""

from __future__ import annotations

import json
import shutil
import sys
import types
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import strict_json_decision_packages as pk  # noqa: E402
import strict_json_migration as mg  # noqa: E402

_MANIFEST_PATH = ROOT / mg.MANIFEST_REL
MANIFEST = (
    json.loads(_MANIFEST_PATH.read_text(encoding="utf-8")) if _MANIFEST_PATH.exists() else None
)
needs_rehearsal = pytest.mark.skipif(
    MANIFEST is None,
    reason="no completed rehearsal is committed (DECISIONS.md D113); make strict-json-rehearsal",
)
PACKET = json.loads((ROOT / mg.PACKET_REL).read_text(encoding="utf-8"))
DECISIONS = (ROOT / mg.DECISIONS_REL).read_text(encoding="utf-8")


def _module_with(axis: str, policy: str) -> types.ModuleType:
    """The parser's module with `policy` written into its region, executed in memory."""
    rel, variants = mg.REGIONS[axis]
    source = (ROOT / rel).read_text(encoding="utf-8")
    assert source.count(variants[mg.TREE_POLICY[axis]]) == 1
    module = types.ModuleType(f"edited_{axis}_{policy}")
    module.__file__ = str(ROOT / rel)
    edited = source.replace(variants[mg.TREE_POLICY[axis]], variants[policy])
    exec(compile(edited, str(ROOT / rel), "exec"), module.__dict__)  # noqa: S102
    return module


def test_the_tree_implements_the_policies_the_packet_calls_the_trees() -> None:
    status = mg.tree_status(ROOT)
    for axis in mg.AXES:
        assert status[axis] == {
            "by_source": mg.TREE_POLICY[axis],
            "by_behaviour_on_the_packet_probes": [mg.TREE_POLICY[axis]],
            "agree": True,
        }
    assert mg.TREE_POLICY == {"amount_type": pk.AMOUNT_TREE, "t1_real_envelope": pk.T1_TREE}
    assert list(mg.AMOUNT_VARIANTS) == list(pk.AMOUNT_POLICIES)
    assert list(mg.ENVELOPE_VARIANTS) == list(pk.T1_POLICIES)


@pytest.mark.parametrize("policy", list(mg.ENVELOPE_VARIANTS))
def test_each_envelope_variant_reads_as_the_packets_policy(policy: str) -> None:
    """Source text against refusal-on-top, on the probes and on every committed answer."""
    module = _module_with("t1_real_envelope", policy)
    texts = [text for text, _ in pk.T1_PROBES]
    for path in sorted((ROOT / mg.T1_DIR_REL).glob("*.jsonl")):
        texts += [row["raw_text"] for row in mg._jsonl(path)]
    for text in texts:
        assert module.parse_ncm(text) == pk.read_ncm(text, policy), text


@pytest.mark.parametrize("policy", list(mg.AMOUNT_VARIANTS))
def test_each_amount_variant_reads_as_the_packets_policy(policy: str) -> None:
    module = _module_with("amount_type", policy)
    for written, _ in pk.AMOUNT_PROBES:
        for abstain in ("false", "true"):
            text = f'{{"primary_tax_brl": {written}, "abstain": {abstain}}}'
            got = module.parse_strict_json_prediction(text, "probe", "arm0_parametric", "scripted")
            want = pk.read_amount(text, policy)
            assert (got.parsed_ok, got.abstained, got.predicted_tax_brl) == (
                want.parsed_ok,
                want.abstained,
                want.predicted_tax_brl,
            ), text


def test_set_policy_round_trips_a_copy_and_a_foreign_region_is_refused(tmp_path: Path) -> None:
    for rel in (mg.AMOUNT_FILE, mg.ENVELOPE_FILE):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    for axis in mg.AXES:
        rel, variants = mg.REGIONS[axis]
        first = (tmp_path / rel).read_bytes()
        for policy in variants:
            mg.set_policy(tmp_path, axis, policy)
            assert mg.source_policy(tmp_path, axis) == policy
        assert mg.set_policy(tmp_path, axis, mg.TREE_POLICY[axis])
        assert (tmp_path / rel).read_bytes() == first
        (tmp_path / rel).write_text("nothing of the parser\n", encoding="utf-8")
        assert mg.source_policy(tmp_path, axis) is None
        with pytest.raises(SystemExit):
            mg.set_policy(tmp_path, axis, mg.TREE_POLICY[axis])


def test_the_tree_needs_no_migration_and_a_parser_change_is_refused_without_a_signature() -> None:
    assert all(run["n_rows_moved"] == 0 for run in mg.migrate_rows(ROOT, write=False).values())
    assert mg.readme_table(ROOT, write=False)["n_rows_changed"] == 0
    choice = {"amount_type": "string_only", "t1_real_envelope": "one_object_bare_or_fenced"}
    with pytest.raises(SystemExit, match="refused"):
        mg._authorize(choice, scratch=False, decision=None)
    with pytest.raises(SystemExit, match="refused"):
        mg._authorize(choice, scratch=False, decision="D113")
    # In a git working tree and in a copy without `.git` that the rehearsal did not make (a
    # source export, a mutation copy), `--scratch` is refused alike (D119).
    with pytest.raises(SystemExit, match="refused: --scratch"):
        mg._authorize(choice, scratch=True, decision=None)


# ---- the committed rehearsal ------------------------------------------------------------------


@needs_rehearsal
def test_the_rehearsal_is_of_this_tree_and_the_document_block_is_its_rendering() -> None:
    assert mg.stale_bindings(ROOT) == [], "run make strict-json-rehearsal (tens of minutes)"
    assert mg.run_record_problems(ROOT) == []
    doc = (ROOT / mg.DOC_REL).read_text(encoding="utf-8")
    assert mg.doc_with_block(doc, mg.render_block(MANIFEST)) == doc
    assert [s["scenario"] for s in MANIFEST["scenarios"]] == [name for name, _ in mg.SCENARIOS]
    assert MANIFEST["tree_policies"] == mg.TREE_POLICY


@needs_rehearsal
def test_an_untouched_copy_is_clean_and_every_scenario_held() -> None:
    base = MANIFEST["untouched_copy"]
    assert base["gates_failing"] == [] and base["focused_tests_failing"] == []
    assert base["steps_leave_every_byte"] and all(step["rc"] == 0 for step in base["steps"])
    for scenario in MANIFEST["scenarios"]:
        assert mg._scenario_held(scenario), scenario["scenario"]
        assert scenario["edited_source_is_lint_clean"]
        assert scenario["reversal"]["files_not_restored"] == []
        assert scenario["files_added"] == [] and scenario["files_removed"] == []


@needs_rehearsal
def test_what_moved_in_a_copy_is_what_the_packet_said_would_move() -> None:
    """The packet counted rows and summary values with a refusal on top; the copies moved them."""
    per_policy = PACKET["t1_real_envelope"]["totals"]["per_policy"]
    for scenario in MANIFEST["scenarios"]:
        policy = scenario["policies"].get("t1_real_envelope", mg.TREE_POLICY["t1_real_envelope"])
        moved = {m["path"]: m for m in scenario["files_moved"]}
        rows = [m for p, m in moved.items() if p.startswith("results/") and m["kind"] == "rows"]
        summaries = [m for p, m in moved.items() if p.endswith("_summary.json")]
        assert (
            sum(m["n_rows_changed"] for m in rows)
            == (per_policy[policy]["n_rows_whose_stored_reading_moves"])
        )
        assert (
            sum(m["n_values_changed"] for m in summaries)
            == (per_policy[policy]["n_summary_values_changed"])
        )
        assert len(summaries) == per_policy[policy]["n_runs_with_a_changed_summary"]
        assert (mg.README_REL in moved) == bool(summaries)
        # The source file of each policy written, and nothing else under src.
        sources = {p for p in moved if p.startswith("src/")}
        assert sources == {mg.REGIONS[axis][0] for axis in scenario["policies"]}
        # Every scenario moves the engine fingerprint and what carries it.
        assert {"data/manifests/gold_hashes.json", "data/manifests/replay_receipt.json"} <= set(
            moved
        )
        # No gold moved: outside results/, a manifest moved in its digests only.
        for path, m in moved.items():
            if m["kind"] == "json" and not path.startswith("results/"):
                assert path.startswith(("data/manifests/", "paper/generated/")), path
        assert not any(p.startswith(("data/withdrawn/", "data/statutes/")) for p in moved)


@needs_rehearsal
def test_the_signature_gate_fails_in_a_copy_whose_parser_changed_unsigned() -> None:
    for scenario in MANIFEST["scenarios"]:
        for key in (
            "gates_failing_after_the_source_edit_alone",
            "gates_failing_after_the_migration",
        ):
            assert "strict-json-signoff-check" in scenario[key]
        assert "replay" not in scenario["gates_failing_after_the_migration"]
        assert "gold-check" not in scenario["gates_failing_after_the_migration"]


# ---- the signature gate -----------------------------------------------------------------------

CHOICE = {"amount_type": "string_only", "t1_real_envelope": "one_object_bare_or_fenced"}
LINE = mg.signing_line(CHOICE, "D900")
ENTRY = "## 2027-01-05 — D900: A Signature\n\n- **Decision:** signed.\n\n"


def _status(choice: dict[str, str]) -> dict[str, Any]:
    return {
        axis: {
            "by_source": choice[axis],
            "by_behaviour_on_the_packet_probes": [choice[axis]],
            "agree": True,
        }
        for axis in mg.AXES
    }


def _signed() -> dict[str, Any]:
    record = mg.unsigned_record()
    record.update(
        status="signed",
        choices=dict(CHOICE),
        consequences=mg.consequences(CHOICE, PACKET),
        bound_to={"packet_sha256": "p", "rehearsal_sha256": "r"},
        decision="D900",
        signed_on="2027-01-05",
    )
    return record


def _check(record: Any, decisions: str, status: dict[str, Any] | None = None) -> list[str]:
    return mg.check_record(
        record,
        status=status or _status(CHOICE),
        packet=PACKET,
        packet_sha256="p",
        rehearsal=MANIFEST,
        rehearsal_sha256="r",
        decisions_text=decisions,
    )


def test_the_committed_record_is_unsigned_and_holds() -> None:
    record = json.loads((ROOT / mg.RECORD_REL).read_text(encoding="utf-8"))
    assert record == mg.unsigned_record()
    assert mg.check_tree(ROOT) == ("unsigned", [])
    assert mg.read_signatures(DECISIONS)["in_force"] == {}


@needs_rehearsal
def test_a_consistent_signature_holds_and_each_defect_fails() -> None:
    good = DECISIONS + "\n" + ENTRY + LINE + "\n"
    assert _check(_signed(), good) == []
    # The parser is not the one signed; the parser moved and nobody signed.
    assert _check(_signed(), good, _status(mg.TREE_POLICY))
    assert _check(mg.unsigned_record(), DECISIONS, _status(CHOICE))
    assert _check(mg.unsigned_record(), DECISIONS, _status(mg.TREE_POLICY)) == []
    # A signing line with no record.
    assert _check(mg.unsigned_record(), good, _status(mg.TREE_POLICY))
    # Source and behaviour disagree.
    split = _status(CHOICE)
    split["amount_type"]["by_behaviour_on_the_packet_probes"] = ["number_any"]
    split["amount_type"]["agree"] = False
    assert _check(_signed(), good, split)
    # Lines that sign nothing.
    for bad in (
        DECISIONS + "\n" + ENTRY,
        DECISIONS + "\n" + ENTRY + f"The line would be `{LINE}`.\n",
        DECISIONS + "\n" + ENTRY + f"> {LINE}\n",
        DECISIONS + "\n" + ENTRY + f"    {LINE}\n",
        DECISIONS + "\n" + ENTRY + f"- {LINE}\n",
        DECISIONS + "\n" + ENTRY + f"```\n{LINE}\n```\n",
        DECISIONS + "\n" + ENTRY + f"{LINE} and more\n",
        DECISIONS + "\n" + LINE + "\n" + ENTRY,  # in the entry before
        DECISIONS + "\n" + ENTRY + LINE.replace("string_only", "number_plain") + "\n",
        good + f"\n{mg.WITHDRAW_MARKER}: D900\n",
    ):
        assert _check(_signed(), bad), bad[-200:]
    # A withdrawal that is quoted withdraws as well (D121): the marker and the id on one line
    # are enough, since a signature that stands after its withdrawal moves a parser. This
    # test said the opposite and was skipped while no rehearsal manifest existed (D136).
    assert _check(_signed(), good + f"\nSee `{mg.WITHDRAW_MARKER}: D900`.\n")
    # A marker that names no entry withdraws nothing.
    assert _check(_signed(), good + f"\nSee `{mg.WITHDRAW_MARKER}: <entry id>`.\n") == []
    # Record fields.
    for key, value in (
        ("signed_on", "2027-01-06"),
        ("decision", "D901"),
        ("consequences", {**mg.consequences(CHOICE, PACKET), "t1_real_summary_values_changed": 0}),
        ("bound_to", {"packet_sha256": "other", "rehearsal_sha256": "r"}),
        ("bound_to", {"packet_sha256": "p", "rehearsal_sha256": "other"}),
        ("status", "approved"),
    ):
        assert _check({**_signed(), key: value}, good), key
    extra = {**_signed(), "note": "x"}
    assert _check(extra, good)


@needs_rehearsal
def test_a_pair_no_scenario_walked_cannot_be_signed_and_keeping_the_tree_can() -> None:
    unwalked = {"amount_type": "number_plain", "t1_real_envelope": "one_bare_object"}
    record = _signed()
    record.update(choices=unwalked, consequences=mg.consequences(unwalked, PACKET))
    decisions = DECISIONS + "\n" + ENTRY + mg.signing_line(unwalked, "D900") + "\n"
    assert any("no scenario" in p for p in _check(record, decisions, _status(unwalked)))
    kept = dict(mg.TREE_POLICY)
    record.update(choices=kept, consequences=mg.consequences(kept, PACKET))
    decisions = DECISIONS + "\n" + ENTRY + mg.signing_line(kept, "D900") + "\n"
    assert _check(record, decisions, _status(kept)) == []
    assert all(v == 0 for v in record["consequences"].values())


def test_the_template_is_a_record_the_gate_would_take_once_the_entry_exists() -> None:
    record = mg.template(CHOICE, ROOT)
    assert tuple(record) == mg.RECORD_KEYS and record["status"] == "signed"
    assert record["consequences"] == mg.consequences(CHOICE, PACKET)
    with pytest.raises(SystemExit):
        mg.template({**CHOICE, "amount_type": "anything"}, ROOT)


def test_without_a_rehearsal_a_pair_that_moves_a_parser_cannot_be_signed() -> None:
    decisions = DECISIONS + "\n" + ENTRY + LINE + "\n"
    problems = mg.check_record(
        _signed(),
        status=_status(CHOICE),
        packet=PACKET,
        packet_sha256="p",
        rehearsal=None,
        rehearsal_sha256="r",
        decisions_text=decisions,
    )
    assert any("no rehearsal manifest" in p for p in problems)


# ---- the harness: scratch marker, stages, checkpoints, the dry run (D119) ----------------------

KEY = "a" * 64


def _fake_scenario(name: str, partial: dict[str, str], failed: list[str]) -> dict[str, Any]:
    return {
        "scenario": name,
        "policies": dict(partial),
        "parser_equals_the_packet_policy": {
            "equal": True,
            "n_texts": {"t1_real": 1, "amount": 1},
            "n_read_differently": {"t1_real": 0, "amount": 0},
        },
        "steps": [{"step": "planted", "rc": 0}],
        "files_moved": [],
        "n_files_moved": 0,
        "files_added": ["planted/added.txt"],
        "files_removed": [],
        "files_invalidated_and_not_rebuilt_here": [],
        "gates_failing_after_the_source_edit_alone": [],
        "gates_failing_after_the_migration": [],
        "_focused_tests_failed": failed,
        "readme_t1_real_rows_after": [],
        "reversal": {"steps": [], "tree_restored_byte_for_byte": True, "files_not_restored": []},
    }


def _fake_stages() -> dict[str, dict[str, Any]]:
    stages: dict[str, dict[str, Any]] = {
        mg.UNTOUCHED: {
            "gates_failing": [],
            "focused_tests_failing": ["tests/test_a.py::fails_anyway"],
            "steps": [],
            "steps_leave_every_byte": True,
        }
    }
    for name, partial in mg.SCENARIOS:
        stages[name] = _fake_scenario(
            name, partial, ["tests/test_a.py::fails_anyway", "tests/test_b.py::pins_the_reading"]
        )
    return stages


def test_a_scratch_copy_is_one_the_rehearsal_made(tmp_path: Path) -> None:
    (tmp_path / "export" / "tree").mkdir(parents=True)
    assert not mg._is_scratch(tmp_path / "export" / "tree")  # no .git, and no marker
    (tmp_path / "export" / mg.SCRATCH_MARKER).write_text("another\n", encoding="utf-8")
    assert not mg._is_scratch(tmp_path / "export" / "tree")
    (tmp_path / "src.txt").write_text("x", encoding="utf-8")
    copy = mg.scratch_copy(tmp_path / "stage", ["src.txt"], tmp_path)
    assert mg._is_scratch(copy) and (copy / "src.txt").read_text(encoding="utf-8") == "x"
    assert mg.hash_tree(copy) == {"src.txt": mg._sha(tmp_path / "src.txt")}  # marker is beside
    (copy / ".git").mkdir()
    assert not mg._is_scratch(copy)
    assert not mg._is_scratch(ROOT) or not (ROOT / ".git").exists()


def test_set_policy_writes_neither_parser_when_one_region_is_foreign(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = [mg.AMOUNT_FILE, mg.ENVELOPE_FILE]
    copy = mg.scratch_copy(tmp_path / "stage", files)
    region = copy / mg.ENVELOPE_FILE
    region.write_text(
        region.read_text(encoding="utf-8").replace("strict_json.loads(", "strict_json.loads (", 1),
        encoding="utf-8",
    )
    before = mg.hash_tree(copy)
    monkeypatch.setattr(mg, "ROOT", copy)
    args = ["set-policy", "--scratch", "--amount-type", "string_only"]
    with pytest.raises(SystemExit, match="nothing was written"):
        mg.main([*args, "--t1-real-envelope", "one_object_bare_or_fenced"])
    assert mg.hash_tree(copy) == before
    # Without the marker the same copy is not edited at all.
    (tmp_path / "stage" / mg.SCRATCH_MARKER).unlink()
    with pytest.raises(SystemExit, match="refused: --scratch"):
        mg.main(args)
    assert mg.hash_tree(copy) == before


def test_caches_are_named_not_hashed_and_added_or_removed_files_are_seen(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    before = mg.hash_tree(tmp_path)
    for rel in (".ruff_cache/x", "pkg/__pycache__/y.pyc", ".hypothesis/z", ".pytest_cache/v"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x", encoding="utf-8")
    assert mg.hash_tree(tmp_path) == before
    assert mg.caches_in(tmp_path) == [".hypothesis", ".pytest_cache", ".ruff_cache", "__pycache__"]
    (tmp_path / "a.txt").write_text("A", encoding="utf-8")
    (tmp_path / "b.txt").unlink()
    (tmp_path / "pkg" / "c.txt").write_text("c", encoding="utf-8")
    assert mg.tree_difference(before, mg.hash_tree(tmp_path)) == {
        "changed": ["a.txt"],
        "added": ["pkg/c.txt"],
        "removed": ["b.txt"],
    }


def test_a_row_file_that_gained_a_row_is_described_and_does_not_stop_the_run() -> None:
    one, two = b'{"a": 1}\n', b'{"a": 2}\n{"a": 3}\n'
    move = mg.describe_move("results/x.jsonl", one, two)
    assert (move["n_rows_before"], move["n_rows"], move["n_rows_changed"]) == (1, 2, 2)
    assert "n_rows_before" not in mg.describe_move("results/x.jsonl", one, b'{"a": 2}\n')


def test_a_child_gets_no_key_and_one_that_hangs_is_a_failed_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("OPENCODE_API_KEY", "CONTABENCH_API_KEY", "SOME_OTHER_API_KEY"):
        monkeypatch.setenv(name, "planted")
    monkeypatch.setenv("CONTABENCH_API_BASE_URL", "http://planted.invalid")
    env = mg._child_env(tmp_path)
    assert not [k for k in env if k.endswith("_API_KEY") or k == "CONTABENCH_API_BASE_URL"]
    assert env["PYTHONDONTWRITEBYTECODE"] == "1" and env["RUFF_NO_CACHE"] == "true"
    assert "TMPDIR" not in env or env["TMPDIR"] != str(tmp_path / "tmp")  # not a scratch copy
    hung = mg._py(tmp_path, ["-c", "import time; time.sleep(60)"], timeout=1)
    assert hung.returncode == mg.TIMEOUT_RC and "timed out" in hung.stderr
    assert mg._py(tmp_path, ["-c", "raise SystemExit(3)"]).returncode == 3
    log = mg.Progress(tmp_path / "progress.jsonl")
    log.stage = "planted"
    mg._child(tmp_path, log, "steps", "fails", ["-c", "raise SystemExit(3)"])
    (line,) = (tmp_path / "progress.jsonl").read_text(encoding="utf-8").splitlines()
    event = json.loads(line)
    assert (event["event"], event["stage"], event["phase"], event["name"], event["rc"]) == (
        "child",
        "planted",
        "steps",
        "fails",
        3,
    )


def test_the_planted_defects_of_the_stage_machinery_are_all_noticed(tmp_path: Path) -> None:
    controls = mg.checkpoint_controls(tmp_path, KEY)
    assert len(controls) == 8 and len({name for name, _, _ in controls}) == 8
    assert [name for name, held, _ in controls if not held] == []


def test_a_stage_resumes_from_its_checkpoint_and_the_log_says_so(tmp_path: Path) -> None:
    work = tmp_path / "work"
    mg.open_work_dir(work, KEY)
    mg.open_work_dir(work, KEY)  # the same run may open it again
    log = mg.Progress(work / "progress.jsonl")
    calls: list[str] = []

    def stage(stage_dir: Path) -> dict[str, Any]:
        calls.append(stage_dir.name)
        assert stage_dir.is_dir()
        return {"value": len(calls)}

    def fails(stage_dir: Path) -> dict[str, Any]:
        raise SystemExit("a tool failed")

    with pytest.raises(SystemExit, match="a tool failed"):
        mg.run_stage(work, KEY, "two", fails, log)
    assert (work / "copies" / "two").is_dir()  # kept for reading
    first = mg.run_stage(work, KEY, "one", stage, log)
    again = mg.run_stage(work, KEY, "one", stage, log)
    two = mg.run_stage(work, KEY, "two", stage, log)
    assert calls == ["one", "two"]
    assert not first["resumed_from_a_checkpoint"] and again["resumed_from_a_checkpoint"]
    assert again["result"] == first["result"] == {"value": 1} and two["result"] == {"value": 2}
    assert not (work / "copies" / "one").exists() and not (work / "copies" / "two").exists()
    assert sorted(p.name for p in (work / "stages").iterdir()) == ["one.json", "two.json"]
    events = [json.loads(ln) for ln in (work / "progress.jsonl").read_text("utf-8").splitlines()]
    assert [(e["event"], e["stage"]) for e in events] == [
        ("stage_start", "two"),
        ("stage_failed", "two"),
        ("stage_start", "one"),
        ("stage_end", "one"),
        ("stage_resumed_from_checkpoint", "one"),
        ("copy_of_a_stopped_stage_removed", "two"),
        ("stage_start", "two"),
        ("stage_end", "two"),
    ]
    assert all(e["utc"].endswith("Z") for e in events)
    with pytest.raises(SystemExit, match="another tree"):
        mg.open_work_dir(work, "b" * 64)
    with pytest.raises(SystemExit, match="not a checkpoint"):
        mg.load_checkpoint(work, "b" * 64, "one")
    assert (work / "stages" / "one.json").exists()


def test_the_manifest_is_assembled_from_every_stage_and_holds_no_time_or_path() -> None:
    stages = _fake_stages()
    report = mg.assemble(stages)
    assert [s["scenario"] for s in report["scenarios"]] == [name for name, _ in mg.SCENARIOS]
    for scenario in report["scenarios"]:
        assert "_focused_tests_failed" not in scenario
        assert scenario["focused_tests_failing_after_the_migration"] == [
            "tests/test_b.py::pins_the_reading"
        ]
    assert "_focused_tests_failed" in stages[mg.SCENARIOS[0][0]]  # the stage result is not edited
    text = mg.render_json(report)
    assert "utc" not in text and "/tmp" not in text and str(ROOT) not in text
    assert report["cache_directories_not_hashed"] == list(mg.CACHE_DIRS)
    block = mg.render_block(report)
    assert block.count("| `planted/added.txt` | added |") == len(mg.SCENARIOS)
    for missing in mg.stage_names():
        partial = {k: v for k, v in stages.items() if k != missing}
        with pytest.raises(SystemExit, match="no manifest"):
            mg.assemble(partial)


def test_the_run_record_is_of_one_manifest_and_one_log(tmp_path: Path) -> None:
    for rel in (mg.MANIFEST_REL, mg.RUN_REL, mg.PROGRESS_REL):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    assert len(mg.run_record_problems(tmp_path)) == 3
    manifest = mg.render_json({"scenarios": []})
    child = {"event": "child", "stage": "untouched_copy", "phase": "steps", "name": "slow"}
    events = [
        {"utc": "2026-12-03T10:00:00Z", "event": "run_start"},
        {"utc": "2026-12-03T10:04:00Z", **child, "rc": mg.TIMEOUT_RC, "seconds": 9.0},
        {"utc": "2026-12-03T10:59:00Z", "event": "checkpoint_set_aside", "stage": "untouched_copy"},
        {"utc": "2026-12-03T10:05:00Z", "event": "run_stopped", "why": "interrupted"},
        {"utc": "2026-12-03T11:00:00Z", "event": "run_start"},
        {"utc": "2026-12-03T11:30:00Z", "event": "run_end", "complete": True},
    ]
    progress = "".join(json.dumps(e) + "\n" for e in events)
    checkpoints = {
        name: {
            "started_utc": "2026-12-03T10:00:00Z",
            "ended_utc": "2026-12-03T10:04:00Z",
            "seconds": 240.0,
            "resumed_from_a_checkpoint": i == 0,
        }
        for i, name in enumerate(mg.stage_names())
    }
    state = {"head": "c" * 40, "n_paths_differing_from_head": 0, "paths_differing_from_head": []}
    record = mg.run_record(manifest, KEY, checkpoints, progress, state)
    assert (record["n_invocations"], record["n_invocations_stopped_before_the_end"]) == (2, 1)
    assert [s["resumed_from_a_checkpoint"] for s in record["stages"]] == [True] + [False] * 5
    assert record["checkpoints_set_aside_and_stages_run_again"] == ["untouched_copy"]
    assert record["children_stopped_at_the_time_limit"] == [
        {"stage": "untouched_copy", "phase": "steps", "name": "slow"}
    ]
    (tmp_path / mg.MANIFEST_REL).write_text(manifest, encoding="utf-8")
    (tmp_path / mg.PROGRESS_REL).write_text(progress, encoding="utf-8")
    (tmp_path / mg.RUN_REL).write_text(mg.render_json(record), encoding="utf-8")
    assert mg.run_record_problems(tmp_path) == []
    (tmp_path / mg.PROGRESS_REL).write_text(progress + "\n", encoding="utf-8")
    assert len(mg.run_record_problems(tmp_path)) == 1
    (tmp_path / mg.MANIFEST_REL).write_text(manifest + "\n", encoding="utf-8")
    assert len(mg.run_record_problems(tmp_path)) == 2


def test_the_run_key_follows_every_file_and_the_work_directory_is_outside_a_repository(
    tmp_path: Path,
) -> None:
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    key = mg.run_key(["a.txt", "b.txt"], tmp_path)
    assert key == mg.run_key(["a.txt", "b.txt"], tmp_path) and len(key) == 64
    assert key != mg.run_key(["a.txt"], tmp_path)
    (tmp_path / "b.txt").write_text("B", encoding="utf-8")
    assert key != mg.run_key(["a.txt", "b.txt"], tmp_path)
    assert mg.default_work_dir(key).name.endswith(key[:16])
    # What a rehearsal writes is not in a copy, so writing it leaves the key and the copy.
    (tmp_path / "docs").mkdir()
    empty = f"text\n{mg.BEGIN}\n{mg.END}\ntail\n"
    (tmp_path / mg.DOC_REL).write_text(empty, encoding="utf-8")
    files = ["a.txt", mg.DOC_REL]
    with_doc = mg.run_key(files, tmp_path)
    filled = empty.replace(mg.END, "| a table |\n" + mg.END)
    (tmp_path / mg.DOC_REL).write_text(filled, encoding="utf-8")
    assert mg.run_key(files, tmp_path) == with_doc
    copy = mg.scratch_copy(tmp_path / "stage", files, tmp_path)
    assert (copy / mg.DOC_REL).read_text(encoding="utf-8") == empty
    (tmp_path / mg.DOC_REL).write_text(filled.replace("tail", "other"), encoding="utf-8")
    assert mg.run_key(files, tmp_path) != with_doc
    assert not set(mg.OWN_OUTPUTS) & set(files)
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    assert mg.work_dir_problem(tmp_path / "repo" / "work" / "deep")
    assert mg.work_dir_problem(tmp_path / "repo" / ".git" / "work")
    assert mg.work_dir_problem(tmp_path / "elsewhere") is None


def test_the_committed_dry_run_is_of_this_tree_and_every_planted_defect_was_noticed() -> None:
    """The dry run itself needs a git working tree and a minute; here its record is held to
    the files it depends on. `make strict-json-rehearsal-dry-run-check` reruns it."""
    assert mg.dry_run_stale(ROOT) == [], "run make strict-json-rehearsal-dry-run"
    report = json.loads((ROOT / mg.DRY_RUN_REL).read_text(encoding="utf-8"))
    assert report["n_preflight_held"] == report["n_preflight"] == len(report["preflight"])
    assert report["n_controls_held"] == report["n_controls"] == len(report["controls"])
    assert all(c["held"] for c in (*report["preflight"], *report["controls"]))
    names = [c["control"] for c in report["controls"]]
    assert len(names) == len(set(names))
    for scenario, _ in mg.SCENARIOS:
        (control,) = [c for c in report["controls"] if c["control"].startswith(f"{scenario}:")]
        assert not any(control["n_read_differently_from_the_packet_policy"].values())
        assert any(control["n_read_differently_from_the_tree_policy"].values())
    assert report["stages_a_rehearsal_runs"] == mg.stage_names()
    assert "a_checkpoint_of_another_tree_is_refused_and_kept" in names
    text = (ROOT / mg.DRY_RUN_REL).read_text(encoding="utf-8")
    assert "/tmp" not in text and str(ROOT) not in text


def test_the_makefile_runs_the_harness_through_its_targets() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for line in (
        "scripts/strict_json_migration.py rehearse --write $(ARGS)",
        "scripts/strict_json_migration.py dry-run --write",
        "scripts/strict_json_migration.py dry-run\n",
        "scripts/strict_json_migration.py check",
    ):
        assert line in makefile, line


def test_the_command_stops_resumes_and_writes_only_when_every_stage_has_a_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command itself with the copies replaced by planted results: no child process runs,
    and what is written goes to a temporary tree."""
    tree, work = tmp_path / "tree", tmp_path / "work"
    (tree / "docs").mkdir(parents=True)
    (tree / "data" / "manifests").mkdir(parents=True)
    (tree / mg.DOC_REL).write_text(f"text\n\n{mg.BEGIN}\n{mg.END}\n", encoding="utf-8")
    fake = _fake_stages()
    ran: list[str] = []
    stop_at = {"stage": mg.SCENARIOS[1][0]}

    def untouched(files: Any, stage_dir: Path, log: Any = None) -> dict[str, Any]:
        ran.append(mg.UNTOUCHED)
        return fake[mg.UNTOUCHED]

    def scenario(name: str, *rest: Any) -> dict[str, Any]:
        if name == stop_at["stage"]:
            raise KeyboardInterrupt
        ran.append(name)
        return fake[name]

    state = {"head": "c" * 40, "n_paths_differing_from_head": 0, "paths_differing_from_head": []}
    monkeypatch.setattr(mg, "ROOT", tree)
    monkeypatch.setattr(mg, "tree_files", lambda: ["Makefile"])
    monkeypatch.setattr(mg, "_texts", lambda: (None, {}))
    monkeypatch.setattr(mg, "_git_state", lambda: state)
    monkeypatch.setattr(mg, "bindings", lambda: {})
    monkeypatch.setattr(mg, "rehearse_untouched", untouched)
    monkeypatch.setattr(mg, "rehearse_scenario", scenario)
    command = ["rehearse", "--write", "--work-dir", str(work)]
    written = [tree / rel for rel in (mg.MANIFEST_REL, mg.RUN_REL, mg.PROGRESS_REL)]

    assert mg.main([*command, "--only", mg.UNTOUCHED]) == 3  # one stage of six
    assert mg.main(command) == 130  # stopped in the second scenario
    assert ran == [mg.UNTOUCHED, mg.SCENARIOS[0][0]]
    assert not any(path.exists() for path in written)
    with pytest.raises(SystemExit, match="no stage"):
        mg.main([*command, "--only", "not_a_stage"])
    with pytest.raises(SystemExit, match="--redo is for a run that writes"):
        mg.main(["rehearse", "--work-dir", str(work), "--redo", mg.UNTOUCHED])

    stop_at["stage"] = "none"
    assert mg.main(command) == 0
    names = mg.stage_names()
    assert ran == [*names[:2], *names[2:]]  # no finished stage ran twice
    assert all(path.exists() for path in written)
    assert mg.run_record_problems(tree) == []
    record = json.loads((tree / mg.RUN_REL).read_text(encoding="utf-8"))
    assert (record["n_invocations"], record["n_invocations_stopped_before_the_end"]) == (3, 1)
    assert [s["resumed_from_a_checkpoint"] for s in record["stages"]] == [True, True] + [False] * 4
    manifest_text = (tree / mg.MANIFEST_REL).read_text(encoding="utf-8")
    assert manifest_text == mg.render_json(mg.assemble(fake))
    assert mg.BEGIN in (tree / mg.DOC_REL).read_text(encoding="utf-8")
    assert "planted/added.txt" in (tree / mg.DOC_REL).read_text(encoding="utf-8")

    # A stage runs again only when its checkpoint is set aside, and the record names it.
    assert mg.main([*command, "--redo", names[3]]) == 0
    assert ran[-1] == names[3] and len(ran) == len(names) + 1
    record = json.loads((tree / mg.RUN_REL).read_text(encoding="utf-8"))
    assert record["checkpoints_set_aside_and_stages_run_again"] == [names[3]]
    assert (work / "stages" / f"{names[3]}.json.set_aside_1").exists()
    assert (tree / mg.MANIFEST_REL).read_text(encoding="utf-8") == manifest_text
    assert mg.run_record_problems(tree) == []
    events = [json.loads(ln) for ln in (tree / mg.PROGRESS_REL).read_text("utf-8").splitlines()]
    assert [e["event"] for e in events].count("run_start") == 4
    assert events[-1]["event"] == "run_end" and events[-1]["complete"] is True
    capsys.readouterr()

    # Another tree: the checkpoints are refused and kept.
    monkeypatch.setattr(mg, "tree_files", lambda: ["Makefile", "README.md"])
    with pytest.raises(SystemExit, match="another tree"):
        mg.main(command)
    assert len(list((work / "stages").glob("*.json"))) == len(names)
