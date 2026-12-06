"""The machine path of a professional answer (DECISIONS.md D201).

The committed packet, ledger and documents are rebuilt and compared. The other tests pin
what the lane may not do: ask a professional, record an answer, decide a finding, or let a
record stand that names the blind review channel. Every answer exercised anywhere is a
planted synthetic control of the script itself.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "reviewer_answer_intake.py"


def _load():
    spec = importlib.util.spec_from_file_location("reviewer_answer_intake", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


mod = _load()


@pytest.fixture(scope="module")
def built() -> dict:
    return mod.build()


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(mod.OUT.read_text("utf-8"))


def test_committed_files_are_what_the_tree_produces(built: dict) -> None:
    assert mod.OUT.read_text("utf-8") == mod._serialized(built)
    assert mod.DOC.read_text("utf-8") == mod.render(built)
    assert mod.SHEET.read_text("utf-8") == mod.render_sheet(built)


def test_nothing_is_asked_recorded_or_decided(built: dict) -> None:
    for key in (
        "decides_nothing",
        "asks_no_professional",
        "fetches_nothing",
        "calls_no_model",
        "edits_no_source_file",
    ):
        assert built[key] is True, key
    assert built["an_answer_is_in_the_tree"] is False
    assert built["part_of_the_blind_review_pack"] is False
    assert built["ledger_problems"] == []
    source = SCRIPT.read_text("utf-8")
    assert '"test_frozen"' not in source and "split=" not in source
    assert "import contabench" not in source and "from contabench" not in source


def test_the_ledger_is_empty() -> None:
    ledger = mod.read_ledger(ROOT)
    assert ledger == mod.empty_ledger()


def test_empty_ledger_leaves_every_policy_standing(built: dict) -> None:
    cons = built["consequences"]
    assert cons["n_answers"] == 0
    standing = json.loads(mod.EVIDENCE.read_text("utf-8"))["questions"][
        "answers_that_leave_a_policy_standing"
    ]
    for finding in mod.FINDINGS:
        f = cons["merit"][finding]
        assert f["n_answered"] == 0
        assert sorted(f["policies_standing"]) == sorted(standing[finding])
    assert cons["source"]["obligations_triggered"] == []


def test_the_index_matches_the_manifests_and_the_documents(built: dict) -> None:
    index = built["index"]
    evidence = json.loads(mod.EVIDENCE.read_text("utf-8"))
    plan = json.loads(mod.PLAN.read_text("utf-8"))
    assert index["n_merit"] == evidence["questions"]["n_questions"]
    assert index["n_source"] == plan["questions"]["n_questions"]
    assert index["n_questions"] == index["n_merit"] + index["n_source"]
    assert len(index["questions"]) == index["n_questions"]
    cross = built["document_crosscheck"]
    assert cross["problems"] == []
    for doc in cross["documents"].values():
        assert doc["every_question_printed_exactly_once"] is True
        assert doc["n_questions_of_the_index"] == doc["n_question_headings_printed"]


def test_every_control_expectation_holds(built: dict) -> None:
    ctl = built["controls"]
    assert ctl["every_answer_is_planted_and_synthetic"] is True
    assert ctl["expectations_held"] == ctl["n_controls"]
    for r in ctl["results"]:
        assert r["held"] is True, r["control"]


def test_refusals_are_strict(built: dict) -> None:
    index = built["index"] and mod.question_index()
    base = {
        "question": "L2-1",
        "alternative": "a",
        "provision": "art. planted (not law)",
        "answered_on": "2026-01-01",
        "provenance": "planted in the test",
        "decision": "D000",
    }
    mod.validate_record(dict(base), index)
    for mutate in (
        lambda r: r.update(question="XX-1"),
        lambda r: r.update(alternative="z"),
        lambda r: r.update(provision=""),
        lambda r: r.update(answered_on="2026-13-01"),
        lambda r: r.update(provenance="copied into data/review/x"),
        lambda r: r.update(provision="see data/manifests/review_pack/key.json"),
        lambda r: r.update(decision="none"),
        lambda r: r.update(unknown="x"),
    ):
        rec = dict(base)
        mutate(rec)
        with pytest.raises(mod.Refused):
            mod.validate_record(rec, index)


def test_not_a_date_refusal_is_interpreter_independent() -> None:
    """The control manifest may not embed a stdlib message that changed in Python 3.15."""
    rec = {
        "question": "L2-1",
        "alternative": "a",
        "provision": "art. planted (not law)",
        "answered_on": "2026-02-30",
        "provenance": "planted in the test",
        "decision": "D000",
    }
    with pytest.raises(mod.Refused) as caught:
        mod.validate_record(rec, mod.question_index())
    assert str(caught.value) == "record: answered_on is not a date"


def test_outra_eliminates_every_offered_policy(built: dict) -> None:
    index = mod.question_index()
    rec = {
        "question": "L3-1",
        "alternative": "outra",
        "other_text": "planted reading no offered letter carries",
        "provision": "art. planted (not law)",
        "answered_on": "2026-01-01",
        "provenance": "planted in the test",
        "decision": "D000",
    }
    ledger = mod.empty_ledger()
    ledger["records"] = [rec]
    cons = mod.consequences(ledger, index)
    assert cons["merit"]["L3"]["policies_standing"] == []
    assert cons["merit"]["L3"]["outra_answers_that_no_offered_policy_represents"] == ["L3-1"]
    # A question of L3 says nothing about L2.
    standing = json.loads(mod.EVIDENCE.read_text("utf-8"))["questions"][
        "answers_that_leave_a_policy_standing"
    ]
    assert sorted(cons["merit"]["L2"]["policies_standing"]) == sorted(standing["L2"])


def test_the_sheet_prints_every_question_once(built: dict) -> None:
    sheet = mod.SHEET.read_text("utf-8")
    ids = sorted(built["index"]["questions"])
    for qid in ids:
        assert sheet.count(f"### {qid}\n") == 1, qid
    assert "review_pack" in sheet  # the channel separation is stated, not violated


def test_check_passes_on_this_tree() -> None:
    assert mod.check() == []
