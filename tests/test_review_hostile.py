"""Hostile cases of the professional-review workflow, and what the review still owes (D119).

No reviewer has answered. Every response here is a scripted file that copies the gold of the
tree, built in memory and relabelled; a report from one is evidence about the workflow and none
about the gold. No model output is read as a review answer: the tests below show the workflow
refuses the model rows the tree holds.
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
from decimal import Decimal, localcontext
from pathlib import Path

import pytest

from contabench.eval.loss import ACCURACY_TOLERANCE_BRL
from contabench.validators import error_bound as eb
from contabench.validators import review_pack as rp
from contabench.validators import review_score as rs
from contabench.validators import review_workflow as rw

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "data" / "manifests" / "review_evidence_gaps.json"
DOC = ROOT / "docs" / "REVIEW_EVIDENCE_GAPS.md"

_spec = importlib.util.spec_from_file_location(
    "_review_evidence_gaps", ROOT / "scripts" / "review_evidence_gaps.py"
)
gaps = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gaps)


@pytest.fixture(scope="module")
def population():
    return rp.population_items()


@pytest.fixture(scope="module")
def pack(population):
    return rp.build_review_pack(population)


@pytest.fixture(scope="module")
def record():
    return json.loads(RECORD.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def fresh(pack, population):
    return gaps.build()


def _text(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _case(rec, name):
    return next(c for c in rec["hostile_cases"] if c["case"] == name)


# --- the record -----------------------------------------------------------------------------


def test_committed_record_and_document_are_what_this_tree_gives(fresh) -> None:
    assert RECORD.read_text(encoding="utf-8") == _text(fresh)
    assert DOC.read_text(encoding="utf-8") == gaps.render_doc(fresh)
    assert fresh["evidence_status"] == "no_review_scripted_cases_only"


def test_nothing_was_received_and_the_counts_owed_are_the_packs(record, pack) -> None:
    owed = record["review_answers_owed"]
    assert record["review_status"] == {
        "stage": "designed_not_run",
        "responses": [],
        "problems": [],
        "data_review_exists": False,
    }
    assert owed["item_entries_received"] == 0
    rows = [json.loads(line) for line in pack.items_jsonl.splitlines()]
    assert owed["per_reviewer"]["item_entries"] == len(rows) == len(pack.key_rows)
    assert owed["per_reviewer"]["field_answers"] == sum(len(r["fields"]) for r in rows)
    assert owed["all_reviewers"]["item_entries"] == len(rows) * len(rp.REVIEWER_SLOTS)
    assert (
        sum(owed["per_reviewer"]["field_answers_by_kind"].values())
        == owed["per_reviewer"]["field_answers"]
    )
    assert sum(b["items"] for b in owed["per_reviewer"]["by_family"].values()) == len(rows)
    # the template a reviewer is sent holds exactly that many empty answers and no other
    template = rp.response_template(pack, "A")
    blanks = [v for item in template["items"] for v in item["answers"].values()]
    assert blanks == [None] * owed["per_reviewer"]["field_answers"]


def test_pending_model_answers_are_another_count_and_not_a_review(record, pack) -> None:
    pilot = record["pilot_model_answers_pending"]
    plan = json.loads((ROOT / "data/manifests/recollection_plan.json").read_text("utf-8"))
    register = json.loads(
        (ROOT / "data/manifests/pilot_pending_amendments.json").read_text("utf-8")
    )
    assert pilot["n_pending_model_answers"] == plan["ledger"]["n_pending"]
    assert pilot["n_pending_model_answers"] == register["totals"]["n_pending"]
    assert pilot["is_a_review_answer"] is False
    assert (
        pilot["n_pending_model_answers"]
        != record["review_answers_owed"]["all_reviewers"]["item_entries"]
    )
    keys = {row["key"] for row in plan["ledger"]["rows"]}
    in_pack = keys & {row["task_id"] for row in pack.key_rows}
    assert pilot["distinct_items_that_are_review_pack_items"] == len(in_pack)
    assert len(in_pack) < len(keys)  # most pending rows are of items no reviewer is sent


# --- model output is not a review -------------------------------------------------------------


def _tracked(prefix: str) -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", prefix], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout.split()
    return [ROOT / name for name in out] or sorted(
        p for p in (ROOT / prefix).rglob("*") if p.is_file()
    )


def test_no_model_row_or_result_file_of_the_tree_is_taken_as_a_response(pack, tmp_path) -> None:
    files = [p for p in _tracked("data/withdrawn") + _tracked("results") if p.suffix != ".md"]
    assert any("llm_runs" in str(p) for p in files)
    candidates: list[bytes] = []
    for path in files:
        data = path.read_bytes()
        candidates.append(data)
        if path.suffix == ".jsonl":
            candidates += data.splitlines()[:3]  # single rows as well as the whole file
    assert len(candidates) > len(files)
    for data in candidates:
        parsed, problems = rw.import_problems(data, pack)
        assert parsed is None and problems
        with pytest.raises(rs.ReviewInputError):
            rs.build_report(pack, [], {"m.json": data.decode("utf-8", "replace")})
    assert not (tmp_path / "responses").exists()


@pytest.mark.parametrize(
    "kind", ("model", "llm", "ai_assistant", "oracle_engine", "professional_assisted_by_model")
)
def test_a_file_that_says_a_program_answered_is_refused(pack, population, kind) -> None:
    data = gaps.scripted(pack, population, "A")
    data["reviewer"]["reviewer_kind"] = kind
    with pytest.raises(rs.ReviewInputError):
        rs.parse_response(_text(data), pack)
    assert rw.import_problems(_text(data).encode(), pack)[0] is None


def test_the_instructions_forbid_assistants_and_the_repository() -> None:
    text = rp.INSTRUCTIONS_PATH.read_text(encoding="utf-8")
    assert "Não use assistentes de inteligência artificial" in text
    assert "Não abra o repositório do projeto" in text
    assert "Trabalhe sozinho(a)" in text


# --- instructions against the code --------------------------------------------------------------


def test_instructions_name_every_word_the_parser_takes_and_no_other(pack) -> None:
    text = rp.INSTRUCTIONS_PATH.read_text(encoding="utf-8")
    quoted = set(re.findall(r'`"([A-Za-z_]+)"`', text))
    wanted = (
        set(rp.ITEM_STATUSES)
        | set(rp.OBJECTION_KINDS)
        | set(rp.CONVENTION_ANSWERS)
        | set(rp.CREDENTIAL_KINDS)
        | {"professional"}
    )
    examples = {"NA_PRE_2026"}
    assert quoted - examples == wanted
    assert "scripted_test_fixture" not in text  # a reviewer is never offered the fixture kind
    for name in rs._REVIEWER_KEYS - {"slot"} | rs._ITEM_KEYS - {"review_id"}:
        assert f"`{name}`" in text
    assert [q.question_id for q in rp.CONVENTION_QUESTIONS] == re.findall(
        r"`(CONV_[A-Z0-9_]+)`", text
    )
    # every example value the instructions give is one the parser takes for some field
    for name, value in (
        ("primary_tax_brl", "1234.56"),
        ("primary_tax_brl", "0.00"),
        ("cfop", "5102"),
        ("cst_pis_cofins", "04"),
        ("cst_ibs_cbs", "NA_PRE_2026"),
        ("defect_codes", ["WRONG_SITUS_LC116_ART3"]),
        ("defect_codes", []),
    ):
        assert json.dumps(value, ensure_ascii=False).strip("[]") in text or value == []
        assert rs.field_value_problem(name, value) is None
    assert "cinco centavos" in text and Decimal("0.05") == ACCURACY_TOLERANCE_BRL
    assert "inteiro de 1 a 6" in text and list(rp.FAIXA_RANGE) == [1, 2, 3, 4, 5, 6]
    assert "AAAA-MM-DD" in text


def test_instructions_print_no_label_of_the_key_and_no_gold(pack) -> None:
    text = rp.INSTRUCTIONS_PATH.read_text(encoding="utf-8")
    labels = {row["family"] for row in pack.key_rows} | {row["subtask"] for row in pack.key_rows}
    labels |= {rule for row in pack.key_rows for rule in row["rules"]}
    labels |= {it.cluster_id for it in pack.selected} | {row["task_id"] for row in pack.key_rows}
    labels |= {row["review_id"] for row in pack.key_rows} | {"random", "coverage"}
    for label in labels:
        assert re.search(rf"(?<![\w.]){re.escape(label)}(?![\w.])", text) is None, label


# --- packet construction ------------------------------------------------------------------------


def test_nothing_sent_tells_the_random_part_from_the_coverage_part(pack) -> None:
    part = {row["review_id"]: row["part"] for row in pack.key_rows}
    family = {row["review_id"]: row["family"] for row in pack.key_rows}
    rows = [json.loads(line) for line in pack.items_jsonl.splitlines()]
    assert [r["review_id"] for r in rows] == sorted(part)  # file order is the id's, not the key's
    assert all(re.fullmatch(r"R[0-9A-F]{10}", r["review_id"]) for r in rows)
    shapes: dict[str, set] = {}
    for r in rows:
        shapes.setdefault(family[r["review_id"]], set()).add(tuple(r["fields"]))
    assert all(len(s) == 1 for s in shapes.values())  # one field list per family, both parts
    for slot in rp.REVIEWER_SLOTS:
        kit = rp.render_kit(pack, slot)
        for name, text in kit.items():
            assert not re.search(
                r"(?<![\w.])(random|coverage|part|is_null_flip_control)(?![\w.])", text
            ), name
    # a reviewer's position of an item says nothing of its part: both parts reach both halves
    for slot in rp.REVIEWER_SLOTS:
        order = pack.manifest["reviewers"][slot]["order"]
        half = len(order) // 2
        for chunk in (order[:half], order[half:]):
            assert {part[rid] for rid in chunk} == {"random", "coverage"}


def test_both_kits_hold_the_same_items_word_for_word_under_another_order(pack) -> None:
    def blocks(slot: str) -> dict[str, str]:
        out = {}
        for block in rp.render_booklet(pack, slot).split("\n## Item ")[1:]:
            head, body = block.split("\n", 1)
            out[head.split("`")[1]] = body
        return out

    a, b = blocks("A"), blocks("B")
    assert a == b and len(a) == pack.manifest["sample"]["n_pack"]
    ta, tb = (rp.response_template(pack, s) for s in ("A", "B"))
    assert sorted(ta["items"], key=lambda i: i["review_id"]) == sorted(
        tb["items"], key=lambda i: i["review_id"]
    )
    assert [i["review_id"] for i in ta["items"]] != [i["review_id"] for i in tb["items"]]


# --- minimum counts and the gate ------------------------------------------------------------------


def test_gate_arithmetic_at_the_registered_sample_leaves_no_room_and_is_strict(
    record, pack
) -> None:
    n = pack.manifest["sample"]["n_random"]
    zero, one = eb.upper_bound(0, n, rp.GATE_CONFIDENCE), eb.upper_bound(1, n, rp.GATE_CONFIDENCE)
    assert zero < rp.GATE_UPPER_BOUND_BELOW <= one
    assert record["bound_at_the_registered_sample"] == {"0": str(zero), "1": str(one)}
    with localcontext() as ctx:  # closed form at zero errors, by another arithmetic
        ctx.prec = 60
        exact = 1 - (1 - rp.GATE_CONFIDENCE) ** (Decimal(1) / Decimal(n))
    assert Decimal(0) <= zero - exact < eb.BOUND_Q
    room = record["review_answers_owed"]["room_in_the_gate"]
    assert room["largest_error_count_that_passes"] == 0
    needed = room["random_part_needed_to_pass_with_one_error"]
    assert eb.upper_bound(1, needed, rp.GATE_CONFIDENCE) < rp.GATE_UPPER_BOUND_BELOW
    assert eb.upper_bound(1, needed - 1, rp.GATE_CONFIDENCE) >= rp.GATE_UPPER_BOUND_BELOW
    # a bound equal to the registered value does not pass: the comparison is strict
    edge = eb.min_sample_size(Decimal("0.5"), 0, Decimal("0.5"))
    assert eb.upper_bound(0, edge - 1, Decimal("0.5")) >= Decimal("0.5")


def test_one_open_or_skipped_random_item_closes_the_gate(fresh) -> None:
    left_open = _case(fresh, "one_random_item_left_open_by_one_reviewer")["observed"]
    assert left_open["without_a_resolution"]["gate_passed"] is False
    assert left_open["without_a_resolution"]["random_errors"] == 1
    assert (
        "pooled_upper_bound_below_registered_value"
        in left_open["without_a_resolution"]["checks_not_held"]
    )
    assert left_open["with_a_unanimous_gold_right"]["random_errors_before_resolution"] == 1
    skipped = _case(fresh, "one_random_item_not_reviewed_by_one_reviewer")["observed"]
    assert skipped["gate_passed"] is False and skipped["random_errors"] == 1
    assert "every_item_examined_blind_by_the_required_reviewers" in skipped["checks_not_held"]


def test_fewer_files_than_the_minimum_never_open_the_gate(fresh) -> None:
    seen = _case(fresh, "files_handed_to_the_scorer_by_number")["observed"]
    assert seen["0"] == "refused"
    assert seen["1"]["gate_passed"] is False
    assert seen["1"]["evidence_status"] == "not_a_professional_review"
    assert seen["1"]["random_upper_bound"] == "1.000000"
    assert "professional_reviewers_attesting_blind" in seen["1"]["checks_not_held"]
    assert len(rp.REVIEWER_SLOTS) == rp.MIN_PROFESSIONAL_REVIEWERS  # no third slot to add one


def test_a_review_with_no_blind_answer_is_shown_for_what_it_is(fresh) -> None:
    """A limit, recorded and not decided: the gate passes; the report says where it came from."""
    seen = _case(fresh, "no_blind_answer_at_all_then_everything_cleared_with_the_gold_in_view")
    assert seen["kind"] == "limit_observed"
    out = seen["observed"]
    assert out["field_answers_given_blind"] == 0 and out["adjudicator_is_a_reviewer"] is False
    # whatever the gate does with it, the reading beside the gate must expose it in full
    assert out["random_errors_before_resolution"] == 200
    assert out["random_upper_bound_before_resolution"] == "1.000000"
    assert out["gate_passed"] is True  # the registered rule as it stands; ISSUES.md issue 1


@pytest.mark.xfail(strict=True, reason="D119: the parser takes dates not written YYYY-MM-DD")
@pytest.mark.parametrize("form", ("20261202", "2026-W49-3"))
def test_a_date_not_written_as_the_parser_says_is_refused(pack, population, form) -> None:
    data = gaps.scripted(pack, population, "A")
    data["reviewer"]["date_completed"] = form
    with pytest.raises(rs.ReviewInputError):
        rs.parse_response(_text(data), pack)


def test_documents_name_this_file_and_say_no_review_exists() -> None:
    for name in ("docs/REVIEW_PROTOCOL.md", "ISSUES.md", "DECISIONS.md", "Makefile"):
        assert "review_evidence_gaps" in (ROOT / name).read_text(encoding="utf-8"), name
    assert "tests/test_review_hostile.py" in (ROOT / "docs/REVIEW_PROTOCOL.md").read_text("utf-8")
    assert "**No reviewer has answered.**" in DOC.read_text(encoding="utf-8")
    assert not (ROOT / "data" / "review").exists()
