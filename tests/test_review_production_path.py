"""The production-evidence path of the professional review (DECISIONS.md D168).

Holds `data/manifests/review_production_path.json` and `docs/REVIEW_PRODUCTION_PATH.md` to a
fresh run, and states the intake-line reader's rules directly on text written for the test. No
file here is a reviewer's; nothing here is evidence about the gold.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "_review_production_path_test", ROOT / "scripts" / "review_production_path.py"
)
rpp = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = rpp
_spec.loader.exec_module(rpp)

RECORD = json.loads((ROOT / rpp.OUT_REL).read_text(encoding="utf-8"))
KIT = "a" * 64
RESPONSE = "b" * 64
COMMIT = "c" * 40
LINE = rpp.intake_line_text("D901", "A", KIT, COMMIT, RESPONSE)
HEAD = "# Log\n\n## 2000-01-02 — D901: Scripted Entry\n\n"


def _read(body: str) -> dict:
    return rpp.read_intake(HEAD + body + "\n")


@pytest.mark.skipif(shutil.which("git") is None, reason="the controls need git")
def test_record_and_document_are_what_this_tree_gives() -> None:
    files = rpp.outputs()
    for rel, text in files.items():
        assert (ROOT / rel).read_text(encoding="utf-8") == text, (
            f"{rel}: run make review-production-path"
        )


def test_every_control_held_and_the_record_registers_nothing() -> None:
    assert RECORD["all_held"] is True
    assert RECORD["n_held"] == RECORD["n_controls"] == len(RECORD["controls"])
    assert RECORD["decided"] is None and RECORD["registered"] is False
    assert RECORD["evidence_status"] == "no_review_scripted_controls_only"
    for row in RECORD["controls"]:
        assert row["verdict"] == rpp.VERDICT_REFUSED
        assert row["observed_reasons"] == row["expected_reasons"]


def test_the_tree_today_is_refused_and_no_review_exists() -> None:
    today = RECORD["tree_today"]
    assert today["verdict"] == rpp.VERDICT_REFUSED
    assert today["stage"] == "designed_not_run"
    codes = {r["code"] for r in today["reasons"]}
    assert "no_response" in codes and "operator_decision_open" in codes
    assert not (ROOT / "data" / "review").exists()


def test_open_operator_decisions_are_read_not_typed() -> None:
    ids = {row["id"] for row in RECORD["operator_decisions_open"]}
    assert ids == {row["id"] for row in rpp.operator_open(ROOT)}
    assert {"review-adjudicator", "review-t7-bound"} <= ids
    assert {f"blind-minimum-Q{n}" for n in range(1, 7)} <= ids


def test_the_limits_shown_are_stated_and_not_controls() -> None:
    by = {row["limit"]: row["observed"] for row in RECORD["limits_demonstrated"]}
    assert by["scripted_files_with_the_operator_decisions_taken_as_answered"]["verdict"] == (
        rpp.VERDICT_COMPLETE
    )
    assert by["the_same_scripted_files_with_the_decisions_as_they_are"]["reasons"] == [
        "operator_decision_open"
    ]
    assert by["a_closed_registered_gate_is_still_complete"]["registered_gate"]["passed"] is False


def test_packet_hashes_are_the_committed_kits() -> None:
    kits = json.loads((ROOT / rpp.KITS_REL).read_text(encoding="utf-8"))
    for slot, row in RECORD["packet"]["slots"].items():
        assert row["archive_sha256"] == kits["slots"][slot]["archive_sha256"]
    assert "data/manifests/review_pack/key.jsonl" in RECORD["packet"]["never_sent"]


def test_a_plain_line_stands() -> None:
    got = _read(LINE + "\n")
    assert got["standing"]["A"]["response_sha256"] == RESPONSE
    assert got["refused"] == []


@pytest.mark.parametrize(
    "body",
    [
        "```\n" + LINE + "\n```",
        "<!--\n\n" + LINE + "\n\n-->",
        "    " + LINE,
        "> " + LINE,
        "- " + LINE,
        "`" + LINE + "`",
        "Text.\n" + LINE,
        LINE + "\nText.",
        LINE + " ",
        LINE + "\u00a0",
        "\ufeff" + LINE,
        "\u200b" + LINE,
        LINE.replace(" ", "\u00a0", 1),
        LINE.replace(rpp.MARK, rpp.MARK.lower()),
        LINE.replace("D901", "D900"),
        LINE[:-64] + RESPONSE.upper(),
        "An open ` span.\n\n" + LINE,
    ],
)
def test_a_line_in_another_context_stands_for_nothing(body: str) -> None:
    got = _read(body + "\n")
    assert got["standing"] == {}


def test_crlf_refuses_every_line() -> None:
    text = (HEAD + LINE + "\n\n").replace("\n", "\r\n")
    assert rpp.read_intake(text)["standing"] == {}


@pytest.mark.parametrize(
    "mark",
    [
        "REVIEW-INTAKE-WITHDRAWN: D902 slot=A",
        "REVIEW-INTAKE-WITHDRAWN:\u00a0D902\u00a0slot=A",
        "REVIEW-INTAKE-WITHDRAWN:\u2003D902\u2003slot=A",
        "- review-intake-withdrawn: D902 slot=A",
        "REVIEW-INTAKE-WITHDRAWN: D902",
    ],
)
def test_a_withdrawal_withdraws_across_white_space_and_context(mark: str) -> None:
    text = HEAD + LINE + "\n\n## 2000-01-03 — D902: Withdrawal\n\n" + mark + "\n"
    assert rpp.read_intake(text)["standing"] == {}


def test_a_withdrawal_of_the_other_slot_leaves_the_line() -> None:
    text = (
        HEAD
        + LINE
        + "\n\n## 2000-01-03 — D902: Withdrawal\n\nREVIEW-INTAKE-WITHDRAWN: D902 slot=B\n"
    )
    assert "A" in rpp.read_intake(text)["standing"]


def test_two_lines_for_a_slot_are_ambiguous() -> None:
    other = rpp.intake_line_text("D902", "A", KIT, COMMIT, "d" * 64)
    text = HEAD + LINE + "\n\n## 2000-01-03 — D902: Second\n\n" + other + "\n"
    got = rpp.read_intake(text)
    assert got["standing"] == {} and got["ambiguous"] == ["A"]


def test_intake_line_text_refuses_a_malformed_part() -> None:
    with pytest.raises(ValueError):
        rpp.intake_line_text("D901", "A", KIT, COMMIT[:12], RESPONSE)
    with pytest.raises(ValueError):
        rpp.intake_line_text("D901", "a", KIT, COMMIT, RESPONSE)
