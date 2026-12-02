"""The hardened leak-probe path and its rehearsal on a stand-in split (DECISIONS.md D072).

No test here builds an item of `test_frozen`. The rehearsal manifest is held to the files that
decide it; its authorization section is re-run here, the rest by `make leak-probe-rehearsal-check`.
"""

from __future__ import annotations

import inspect
import json
import subprocess
import sys
from pathlib import Path

import pytest
from history import missing_history
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import freeze_tools as ft  # noqa: E402
import leak_probe_rehearsal as rehearsal  # noqa: E402

from contabench import frozen  # noqa: E402
from contabench.audit import leak_protocol as lp  # noqa: E402
from contabench.cli import app  # noqa: E402

MANIFEST = json.loads(rehearsal.OUT.read_text(encoding="utf-8"))
LOG = json.loads((ROOT / lp.ACCESS_LOG_REL).read_text(encoding="utf-8"))
DECISIONS = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")


def test_rehearsal_manifest_is_of_this_tree_and_every_expectation_held() -> None:
    assert MANIFEST["inputs"] == rehearsal.inputs(), "run `make leak-probe-rehearsal`"
    assert MANIFEST["test_frozen_built"] is False and MANIFEST["model_calls"] == 0
    assert MANIFEST["real_generator_was_asked_for"] == ["dev", "val_cal"]
    assert MANIFEST["all_held"] is True and all(MANIFEST["expectations"].values())
    assert MANIFEST["expectations"] == rehearsal._expectations(MANIFEST)
    assert MANIFEST["stand_in"]["says_about_test_frozen"] == "nothing"
    packet = rehearsal.PACKET.read_text(encoding="utf-8")
    assert rehearsal.with_block(packet, rehearsal.packet_block(MANIFEST)) == packet


def test_authorization_cases_of_the_manifest_are_what_the_parser_does(tmp_path: Path) -> None:
    rows = rehearsal.rehearse_authorization(tmp_path)
    assert rows == MANIFEST["authorization_cases"]
    assert all(row["held"] for row in rows)
    by_case = {row["case"]: row for row in rows}
    # The reading before D072 granted on a sentence that says the entry grants nothing.
    quoted = by_case["sentence that says the entry does not grant"]
    assert (quoted["outcome_under_the_d058_reading"], quoted["outcome"]) == ("granted", "refused")
    assert not [r for r in rows if r["outcome"] == "granted" and r["expected"] == "refused"]


def test_the_committed_decisions_grant_and_withdraw_nothing_unrecorded() -> None:
    reading = frozen.read_decisions(DECISIONS)
    assert not reading.duplicate_ids and not reading.stray_headings
    recorded = {rec["authorized_by"] for rec in LOG["accesses"] if rec["authorized_by"]}
    assert {ident for ident, purpose in reading.grants if purpose == "leak_probe"} == recorded
    # D072 describes both lines with placeholders; neither grants nor withdraws.
    assert not [g for g in reading.grants if g[0] in ("D058", "D072")]
    assert not reading.revocations


def test_the_probe_has_no_mode_that_leaves_no_record() -> None:
    assert "write" not in inspect.signature(lp.run_authorized_probe).parameters
    before = {p: (ROOT / p).read_bytes() for p in (lp.EVIDENCE_REL, lp.ACCESS_LOG_REL)}
    result = CliRunner().invoke(app, ["leak-probe", "--no-write"])
    assert result.exit_code == 2 and "No such option" in result.output
    assert before == {p: (ROOT / p).read_bytes() for p in before}


def test_preflight_on_the_committed_tree_builds_no_test_item(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []
    real = lp.generate_full_split

    def spy(split: str, *args: object, **kwargs: object):  # noqa: ANN202
        asked.append(split)
        return real(split, *args, **kwargs)

    monkeypatch.setattr(lp, "generate_full_split", spy)
    tree = CliRunner().invoke(app, ["leak-probe-preflight"])
    assert tree.exit_code == 0, tree.output
    assert json.loads(tree.output)["probe_would_be_refused"] is False
    refused = CliRunner().invoke(app, ["leak-probe-preflight", "--frozen-access-decision", "D058"])
    assert refused.exit_code == 1
    assert any("does not authorize" in p for p in json.loads(refused.output)["problems"])
    assert set(asked) == {"dev", "val_cal"}


def test_ledger_extends_notices_a_removed_or_edited_record() -> None:
    assert lp.ledger_extends(LOG, LOG) == []
    longer = {**LOG, "accesses": [*LOG["accesses"], {**LOG["accesses"][0], "n": 2}]}
    assert lp.ledger_extends(LOG, longer) == []
    assert any("removed" in p for p in lp.ledger_extends(longer, LOG))
    edited = {**LOG, "accesses": [{**LOG["accesses"][0], "reproduced_since": True}]}
    assert lp.ledger_extends(LOG, edited) == ["accesses[1] was edited"]
    restated = {**LOG, "before_protocol": {**LOG["before_protocol"], "accesses_counted": True}}
    assert lp.ledger_extends(LOG, restated) == ["before_protocol was changed"]


def test_the_ledger_extends_every_version_of_it_in_this_clone() -> None:
    """A record removed in a commit would pass `leak-probe-check`; it does not pass here."""
    revs = subprocess.run(
        ["git", "log", "--format=%H", "--", lp.ACCESS_LOG_REL],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    commits = revs.stdout.split() if revs.returncode == 0 else []
    if not commits:
        missing_history("no commit of the access ledger is in this clone")
    for commit in commits:
        shown = subprocess.run(
            ["git", "show", f"{commit}:{lp.ACCESS_LOG_REL}"], cwd=ROOT, capture_output=True
        )
        if shown.returncode != 0:
            missing_history(f"commit {commit[:7]} is not readable in this clone")
        assert lp.ledger_extends(json.loads(shown.stdout), LOG) == [], commit


def test_a_withdrawn_or_failed_last_record_fails_the_freeze_item(tmp_path: Path) -> None:
    """On a copy: a forged authorized record under an entry written for the test."""
    root = rehearsal.copy_tree(tmp_path)
    rehearsal.add_entry(root, "D900", f"- {frozen.MARKER}: D900 leak_probe")
    log = json.loads((root / lp.ACCESS_LOG_REL).read_text(encoding="utf-8"))
    record = {
        "n": 2,
        "kind": "authorized",
        "purpose": "leak_probe",
        "authorized_by": "D900",
        "n_per_family": lp.N_PER_FAMILY,
        "evidence_sha256": log["accesses"][0]["evidence_sha256"],
        "binding": lp.current_binding(root),
    }
    log["accesses"].append(record)
    (root / lp.ACCESS_LOG_REL).write_text(lp.render(log), encoding="utf-8")
    assert not lp.access_log_problems(log, (root / "DECISIONS.md").read_text(encoding="utf-8"))
    assert ft._c_leak_evidence(root)[0] is True

    rehearsal.add_entry(root, "D901", f"- {frozen.REVOKE_MARKER}: D900 leak_probe")
    ok, detail = ft._c_leak_evidence(root)
    assert ok is False and "withdrawn in D901" in detail
    text = (root / "DECISIONS.md").read_text(encoding="utf-8")
    assert not lp.access_log_problems(log, text)  # the record stays a record
    with pytest.raises(frozen.FrozenSplitAccessError, match="withdrawn"):
        frozen.authorize("leak_probe", "D900", root / "DECISIONS.md")
    assert ("D900", "leak_probe") in frozen.authorizations(text)
    assert ("D900", "leak_probe") not in frozen.standing_authorizations(text)

    (root / "DECISIONS.md").write_text(text.replace(frozen.REVOKE_MARKER, "x"), encoding="utf-8")
    evidence = json.loads((root / lp.EVIDENCE_REL).read_text(encoding="utf-8"))
    evidence.update(decision_tuple_overlap=1, passed=False)
    (root / lp.EVIDENCE_REL).write_text(lp.render_evidence(evidence), encoding="utf-8")
    ok, detail = ft._c_leak_evidence(root)
    assert ok is False and "gate did not pass" in detail

    twice = {**log, "accesses": [*log["accesses"], {**record, "n": 3}]}
    assert any("one entry authorizes one probe" in p for p in lp.access_log_problems(twice, text))


def test_documents_state_the_rules_the_code_enforces() -> None:
    contracts = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    issues = (ROOT / "ISSUES.md").read_text(encoding="utf-8")
    packet = rehearsal.PACKET.read_text(encoding="utf-8")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert frozen.REVOKE_MARKER in contracts and "D072" in contracts
    assert "leak-probe-preflight" in makefile and "leak-probe-rehearsal-check" in makefile
    assert "docs/LEAK_PROBE_OPERATOR_PACKET.md" in issues
    for text in (contracts, issues, packet, DECISIONS):
        assert not frozen.read_decisions("## 2026-12-02 — D072: x\n" + text).grants
