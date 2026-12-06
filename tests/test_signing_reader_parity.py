"""The four signing readers on hostile text, held by name (DECISIONS.md D167).

The manifest and its document block are what the script gives on this tree, and each finding of
D167 is asserted directly on the readers, so a repair of a reader fails the named test and the
entry that makes the repair rewrites it. No line is written to any committed file.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def srp():
    spec = importlib.util.spec_from_file_location(
        "_srp", ROOT / "scripts" / "signing_reader_parity.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def report(srp):
    return srp.build()


def test_the_committed_manifest_and_block_are_what_the_tree_gives(srp, report) -> None:
    assert (ROOT / srp.OUT_REL).read_text(encoding="utf-8") == srp.render(report)
    doc = (ROOT / srp.DOC_REL).read_text(encoding="utf-8")
    assert srp.doc_with_block(doc, srp.render_block(report)) == doc


def test_the_manifest_holds_no_sha256(srp) -> None:
    text = (ROOT / srp.OUT_REL).read_text(encoding="utf-8")
    assert not re.search(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", text)


def test_no_reader_reads_decisions_other_than_with_read_text(report) -> None:
    for reader, calls in report["how_each_reader_file_reads_files"].items():
        assert calls["n_read_text_calls"] >= 1, reader
        assert not any("DECISIONS" in c.upper() for c in calls["read_bytes_or_open_calls"]), reader


def test_carriage_returns_differ_in_memory_and_not_at_the_file(report) -> None:
    rows = report["contexts"]
    for name in ("crlf_file", "cr_on_the_line_only", "lone_cr_file", "lone_cr_neighbours"):
        for reader, cell in rows[name].items():
            assert cell["at_the_file"] and cell["page"], (name, reader)
    assert not rows["crlf_file"]["closure"]["in_memory"]
    assert not any(cell["in_memory"] for cell in rows["lone_cr_file"].values())


def test_known_hazard_an_empty_list_marker_below_lets_two_readers_stand(report) -> None:
    """The H4 side was repaired in D181. The authorization reader's shared bullet pattern is
    still unrepaired, and the strict-parsing reader uses that page; when repaired, this test
    fails and is rewritten as a refusal."""
    hazards = set(report["hazards"]["signing_stands_where_the_page_shows_no_line"])
    contexts = (
        "dash_and_space_below",
        "dash_and_two_spaces_below",
        "star_and_space_below",
        "dash_space_crlf_below",
    )
    expected = {f"{c}:{r}" for c in contexts for r in ("authorization", "strict_parsing")}
    assert hazards == expected


def test_known_limit_withdrawals_that_fail_across_a_visible_gap(report) -> None:
    w = report["withdrawals_at_the_file"]
    assert all(w[g]["closure"] for g in ("space", "two_spaces", "tab", "nbsp", "em_space"))
    assert all(w[g]["h4"] for g in ("space", "two_spaces", "tab", "nbsp", "em_space"))
    assert not w["none"]["h4"] and not w["zero_width_space"]["h4"]
    assert w["tab"]["strict_parsing"] and not w["nbsp"]["strict_parsing"]
    assert (
        w["space"]["authorization"]
        and not w["two_spaces"]["authorization"]
        and not w["tab"]["authorization"]
    )


def test_each_candidate_closes_its_hazards_and_opens_none(report) -> None:
    cands = report["candidate_repairs_in_memory"]
    for name, c in cands.items():
        assert not any(c["hazards_opened"].values()), name
        assert c["plain_context_still_stands_in_every_reader"], name
    key = "signing_stands_where_the_page_shows_no_line"
    closed = cands["bullet_needs_text"]["hazards_closed"][key]
    assert sorted(report["hazards"][key]) == sorted(closed)
    withdrawal_key = "withdrawal_fails_across_a_visible_gap"
    assert cands["authorization_withdrawal_any_white_space"]["hazards_closed"][withdrawal_key] == [
        "em_space:authorization",
        "narrow_nbsp:authorization",
        "nbsp:authorization",
        "tab:authorization",
        "two_spaces:authorization",
    ]
    assert "grant" not in cands["authorization_withdrawal_any_white_space"]["direction"]
    assert cands["authorization_withdrawal_any_white_space"]["rollback"]
    assert report["unknown_policy_strict_reader"]["the_reader_puts_it_in_force"]
    assert report["unknown_policy_strict_reader"]["the_gate_on_the_unsigned_record_refuses"]
    assert not cands["strict_line_names_a_packet_policy"]["unknown_policy_line_in_force_after"]


def test_what_each_edit_moves(report) -> None:
    moves = report["what_an_edit_moves"]
    applied = report["repairs_applied"]["h4_withdrawal_and_empty_bullet"]["what_the_edit_moved"]
    assert applied["files_holding_a_moved_hash"] == {}
    assert applied["in_the_engine_fingerprint"] == []
    assert applied["in_the_rfb_receipt_files"] == []
    strict = moves["strict_withdrawal_any_white_space"]["files_holding_a_moved_hash"]
    assert "data/manifests/strict_json_migration_rehearsal.json" in strict
    for name in ("bullet_needs_text", "authorization_withdrawal_any_white_space"):
        moved = moves[name]
        assert moved["in_the_engine_fingerprint"] == ["src/contabench/frozen.py"]
        assert moved["in_the_rfb_receipt_files"] == []
        assert "data/manifests/gold_hashes.json" in moved["files_holding_a_moved_hash"]


def test_operator_runbook_is_a_hash_follower_of_frozen_reader_repairs(report) -> None:
    """Regression for the wave-10 final-head defect: the operator runbook binds hashes of
    statute artifacts downstream of the engine fingerprint, so both frozen.py repair
    scenarios must name it. It is generated dependency state, not a CI recording, and must
    not be excluded with the recording paths."""
    expected = {
        "data/manifests/operator_execution_runbook.json",
        "docs/OPERATOR_EXECUTION_RUNBOOK.md",
    }
    for name in ("bullet_needs_text", "authorization_withdrawal_any_white_space"):
        holders = report["what_an_edit_moves"][name]["files_holding_a_moved_hash"]
        assert expected <= set(holders), name


def test_ci_recording_paths_are_not_hash_followers(tmp_path, monkeypatch, srp) -> None:
    """A stored run log can print the digest of a reader file or of the engine without being
    a file a reader repair rebuilds. The hash search excludes every CI recording path, while
    an ordinary manifest beside it is still found."""
    reader = "scripts/fake_reader.py"
    follower = "data/manifests/fake_follower.json"
    evidence = "data/manifests/ci_evidence/" + "0" * 40 + "/job_1.log"
    files = [reader, follower, evidence, srp.ci.RECEIPT, srp.ci.OBSERVATIONS_DOC]
    for rel in files:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    digest = hashlib.sha256((tmp_path / reader).read_bytes()).hexdigest()
    needle = json.dumps({"digest": digest}) + "\n"
    for rel in (follower, evidence, srp.ci.RECEIPT, srp.ci.OBSERVATIONS_DOC):
        (tmp_path / rel).write_text(needle, encoding="utf-8")
    monkeypatch.setattr(srp, "ROOT", tmp_path)
    monkeypatch.setattr(srp, "_tracked", lambda: files)
    moved = srp.holders([reader])
    holders = moved["files_holding_a_moved_hash"]
    assert follower in holders
    assert evidence not in holders
    assert srp.ci.RECEIPT not in holders
    assert srp.ci.OBSERVATIONS_DOC not in holders
    assert moved["excluded_from_the_hash_search"]["recording_paths"] == list(srp.ci.RECORDING_PATHS)


def test_the_committed_decisions_sign_nothing_in_any_reader(report) -> None:
    assert report["committed_decisions_signs_nothing_in_any_reader"]
