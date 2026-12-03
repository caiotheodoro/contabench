"""Which file counts as a professional's, and which file is a response at all (DECISIONS.md D088).

No reviewer has answered. Every response here is written by `review_dry_run.scripted_response`
in memory or in a temporary directory, and the ones labelled `professional` are scripted files
relabelled to exercise the gate. Nothing in this file is evidence about the gold, and a label
is all the scorer can read: it cannot tell who wrote a file (`docs/REVIEW_PROTOCOL.md`).

The cases the three older review test files left out: a file that attests and does not declare
`professional`; one such file beside a professional's; a kind or an attestation of another
JSON type; and a file of the workflow handed in where another is read.

Since D103 it also reads the gate one layer down. The parser admits two kinds and a JSON
boolean, so a gate that took a kind by its first letters, or any truthy attestation, could not
be told from the gate of the tree on any file; only the byte anchors of the planting record
noticed. Three groups of tests state those rules: a third kind registered for the test, a
parsed attestation changed after the parse, and one professional file scored alone.
"""

from __future__ import annotations

import copy
import json
import sys
from itertools import product
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import review_kind_plantings as plantings  # noqa: E402

from contabench.validators import review_dry_run as dr  # noqa: E402
from contabench.validators import review_pack as rp  # noqa: E402
from contabench.validators import review_score as rs  # noqa: E402
from contabench.validators import review_workflow as rw  # noqa: E402

DECISIONS = "## 2000-01-01 — D000: Entry of the scripted tests\n"
REVIEWER_CHECK = "professional_reviewers_attesting_blind"
KINDS = rp.REVIEWER_KINDS
FIXTURE_KIND = "scripted_test_fixture"


@pytest.fixture(scope="module")
def population():
    return rp.population_items()


@pytest.fixture(scope="module")
def pack(population):
    return rp.build_review_pack(population)


@pytest.fixture(scope="module")
def clean(pack, population):
    """Two scripted files that copy the gold, labelled professional and attesting. No person."""
    return {
        slot: dr.scripted_response(pack, population, slot, professional=True) for slot in ("A", "B")
    }


def _text(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _labelled(clean, slot, kind, attests):
    data = copy.deepcopy(clean[slot])
    data["reviewer"].update(reviewer_kind=kind, attests_blind_and_independent=attests)
    return data


def _report(pack, population, a, b):
    texts = {"A.json": _text(a), "B.json": _text(b)}
    return rs.build_report(pack, population, texts, None, DECISIONS)


def _refused(action) -> bool:
    try:
        action()
    except rs.ReviewInputError:
        return True
    return False


# --- the reviewer check --------------------------------------------------------------------


def test_the_kinds_are_the_two_the_contract_names() -> None:
    assert KINDS == ("professional", FIXTURE_KIND)
    assert rp.MIN_PROFESSIONAL_REVIEWERS == 2 and rp.REVIEWER_SLOTS == ("A", "B")


@pytest.mark.parametrize(
    ("kind_a", "attests_a", "kind_b", "attests_b"),
    list(product(KINDS, (True, False), KINDS, (True, False))),
)
def test_gate_opens_only_when_both_files_declare_professional_and_attest(
    pack, population, clean, kind_a, attests_a, kind_b, attests_b
) -> None:
    """Every combination of kind and attestation on two files that are otherwise clean."""
    out = _report(
        pack,
        population,
        _labelled(clean, "A", kind_a, attests_a),
        _labelled(clean, "B", kind_b, attests_b),
    )
    wanted = (kind_a, attests_a, kind_b, attests_b) == ("professional", True, "professional", True)
    checks = out["gate"]["checks"]
    assert checks[REVIEWER_CHECK] is wanted
    assert out["gate"]["passed"] is wanted
    assert out["evidence_status"] == (
        "professional_review" if wanted else "not_a_professional_review"
    )
    # the files copy the gold, so no other check closes the gate: the label alone decides
    assert all(held for name, held in checks.items() if name != REVIEWER_CHECK)
    # the report prints the label as the file wrote it
    for slot, kind, attests in (("A", kind_a, attests_a), ("B", kind_b, attests_b)):
        assert out["reviewers"][slot]["reviewer_kind"] == kind
        assert out["reviewers"][slot]["attests_blind_and_independent"] is attests


def test_an_attesting_fixture_file_is_not_a_professional_whatever_else_it_says(
    pack, population, clean
) -> None:
    """The case no older test held: `scripted_test_fixture` with the attestation set to true."""
    fixtures = {slot: _labelled(clean, slot, FIXTURE_KIND, True) for slot in ("A", "B")}
    for data in fixtures.values():
        data["reviewer"]["credential_kind"] = "CRC"  # a credential kind is not a reviewer kind
    both = _report(pack, population, fixtures["A"], fixtures["B"])
    assert both["gate"]["checks"][REVIEWER_CHECK] is False and both["gate"]["passed"] is False
    assert both["evidence_status"] == "not_a_professional_review"
    for fixture_slot, a, b in (("B", clean["A"], fixtures["B"]), ("A", fixtures["A"], clean["B"])):
        mixed = _report(pack, population, a, b)
        assert mixed["gate"]["checks"][REVIEWER_CHECK] is False, fixture_slot
        assert mixed["gate"]["passed"] is False
        assert mixed["evidence_status"] == "not_a_professional_review"
    # the count is the same under every label: the label closes the gate and moves no number
    reference = _report(pack, population, clean["A"], clean["B"])
    assert reference["gate"]["passed"] is True
    assert both["random_part"] == reference["random_part"]
    assert both["coverage_part"] == reference["coverage_part"]


BAD_KINDS = (
    "Professional",
    "PROFESSIONAL",
    "professional ",
    " professional",
    "profissional",
    "ｐrofessional",  # full-width first letter
    "professional\u200b",  # zero-width space
    "expert",
    "",
    None,
    True,
    1,
    ["professional"],
    {"professional": True},
)
BAD_ATTESTATIONS = ("true", "True", "sim", 1, 0, None, [True], {"value": True})


@pytest.mark.parametrize("kind", BAD_KINDS, ids=repr)
def test_a_kind_that_is_not_one_of_the_two_words_is_refused_everywhere(
    pack, population, clean, kind
) -> None:
    data = _labelled(clean, "A", kind, True)
    with pytest.raises(rs.ReviewInputError, match="reviewer_kind"):
        rs.parse_response(_text(data), pack)
    assert _refused(lambda: _report(pack, population, data, clean["B"]))
    parsed, problems = rw.import_problems(_text(data).encode(), pack)
    assert parsed is None and any("reviewer_kind" in p for p in problems)


@pytest.mark.parametrize("attests", BAD_ATTESTATIONS, ids=repr)
def test_an_attestation_that_is_not_a_json_boolean_is_refused_everywhere(
    pack, population, clean, attests
) -> None:
    """`1` equals `True` in Python and is not an attestation; nothing is read as one."""
    data = _labelled(clean, "A", "professional", attests)
    with pytest.raises(rs.ReviewInputError, match="attests_blind_and_independent"):
        rs.parse_response(_text(data), pack)
    assert _refused(lambda: _report(pack, population, data, clean["B"]))
    parsed, problems = rw.import_problems(_text(data).encode(), pack)
    assert parsed is None and any("attests_blind_and_independent" in p for p in problems)


def test_a_missing_or_added_reviewer_key_is_refused(pack, clean) -> None:
    for key in ("reviewer_kind", "attests_blind_and_independent"):
        data = copy.deepcopy(clean["A"])
        del data["reviewer"][key]
        assert _refused(lambda data=data: rs.parse_response(_text(data), pack)), key
    extra = copy.deepcopy(clean["A"])
    extra["reviewer"]["kind"] = "professional"
    assert _refused(lambda: rs.parse_response(_text(extra), pack))
    # a repeated key is not resolved in favour of either value
    text = _text(_labelled(clean, "A", FIXTURE_KIND, True))
    twice = text.replace(
        f'"reviewer_kind": "{FIXTURE_KIND}"',
        f'"reviewer_kind": "{FIXTURE_KIND}", "reviewer_kind": "professional"',
        1,
    )
    assert twice != text
    assert _refused(lambda: rs.parse_response(twice, pack))


# --- import and score ----------------------------------------------------------------------


def test_import_refuses_a_fixture_file_even_when_it_attests(
    pack, population, clean, tmp_path
) -> None:
    review_dir = tmp_path / "review"
    source = tmp_path / "respostas.json"
    for attests in (True, False):
        data = _text(_labelled(clean, "A", FIXTURE_KIND, attests)).encode()
        parsed, problems = rw.import_problems(data, pack)
        assert parsed is not None, "the file is well formed; it is refused for its kind"
        assert problems == [
            "reviewer_kind is not 'professional': a scripted file is never taken into the tree"
        ]
        source.write_bytes(data)
        with pytest.raises(rs.ReviewInputError, match="reviewer_kind"):
            rw.import_response(source, pack, review_dir)
        assert not review_dir.exists()


def test_a_fixture_file_placed_beside_an_imported_one_is_a_problem_of_the_status(
    pack, clean, tmp_path
) -> None:
    """A file that skipped the import is found by the status and by the receipt."""
    review_dir = tmp_path / "review"
    source = tmp_path / "respostas.json"
    source.write_text(_text(clean["A"]), encoding="utf-8")
    rw.import_response(source, pack, review_dir)
    assert rw.review_status(review_dir, pack)["problems"] == []
    (review_dir / "responses" / "B.json").write_text(
        _text(_labelled(clean, "B", FIXTURE_KIND, True)), encoding="utf-8"
    )
    with pytest.raises(rs.ReviewInputError, match="reviewer_kind"):
        rw.import_receipt(review_dir, pack)
    status = rw.review_status(review_dir, pack)
    assert any("B.json" in p and "reviewer_kind" in p for p in status["problems"])


def test_import_and_score_disagree_only_on_the_attestation(pack, population, clean) -> None:
    """What the import takes and what opens the gate, side by side, on files that copy the gold.

    The import reads the kind and not the attestation (`CONTRACTS.md` §10, row Import); the
    gate reads both (row Reviewers). So a file that declares `professional` and does not attest
    enters the tree and keeps the gate closed. This holds the two readings as they are; it does
    not say the import should refuse such a file, which is the operator's to decide.
    """
    for kind, attests in product(KINDS, (True, False)):
        data = _labelled(clean, "A", kind, attests)
        _, problems = rw.import_problems(_text(data).encode(), pack)
        assert (problems == []) is (kind == "professional"), (kind, attests)
        out = _report(pack, population, data, clean["B"])
        assert out["gate"]["passed"] is (kind == "professional" and attests), (kind, attests)
        if problems:  # nothing the import refuses for its kind can open the gate
            assert out["gate"]["passed"] is False
            assert out["evidence_status"] == "not_a_professional_review"


# --- one file handed in where another is read ----------------------------------------------


def test_no_other_file_of_the_workflow_is_read_as_a_response(pack, population, clean) -> None:
    report = _report(pack, population, clean["A"], clean["B"])
    assert report["gate"]["passed"] is True
    hashes = {slot: rs.sha256_text(_text(clean[slot])) for slot in ("A", "B")}
    worksheet = rs.adjudication_template(pack, population, clean, hashes)
    others = {
        "report": rs.render_report(report),
        "worksheet": _text(worksheet),
        "dry_run": dr.DRY_RUN_PATH.read_text(encoding="utf-8"),
        "pack_manifest": _text(pack.manifest),
        "items": pack.items_jsonl,
        **{
            f"kit_{slot}_{name}": text
            for slot in ("A", "B")
            for name, text in rp.render_kit(pack, slot).items()
        },
    }
    for name, text in others.items():
        assert _refused(lambda text=text: rs.parse_response(text, pack)), name
        assert _refused(
            lambda text=text: rs.build_report(
                pack, population, {"A.json": text, "B.json": _text(clean["B"])}, None, DECISIONS
            )
        ), name
        parsed, problems = rw.import_problems(text.encode(), pack)
        assert parsed is None and problems, name


def test_the_unanswered_kit_file_declares_no_kind_and_is_refused_for_it(pack) -> None:
    """A kit's `respostas.json` is a response only after the reviewer fills the header."""
    for slot in rp.REVIEWER_SLOTS:
        template = rp.response_template(pack, slot)
        assert template["reviewer"]["reviewer_kind"] is None
        assert template["reviewer"]["attests_blind_and_independent"] is None
        text = rp.render_kit(pack, slot)["respostas.json"]
        with pytest.raises(rs.ReviewInputError) as caught:
            rs.parse_response(text, pack)
        assert any("reviewer_kind" in p for p in caught.value.problems)
        assert any("attests_blind_and_independent" in p for p in caught.value.problems)
        # no half-filled header is enough: the kind without the attestation, or the reverse
        for key, value in (
            ("reviewer_kind", "professional"),
            ("attests_blind_and_independent", True),
        ):
            half = copy.deepcopy(template)
            half["reviewer"][key] = value
            assert _refused(lambda half=half: rs.parse_response(_text(half), pack)), key


def test_a_response_or_a_report_is_not_read_as_a_resolution(pack, population, clean) -> None:
    texts = {"A.json": _text(clean["A"]), "B.json": _text(clean["B"])}
    report = rs.build_report(pack, population, texts, None, DECISIONS)
    for name, text in (
        ("response", texts["A.json"]),
        ("report", rs.render_report(report)),
        ("dry_run", dr.DRY_RUN_PATH.read_text(encoding="utf-8")),
        ("kit_response", rp.render_kit(pack, "A")["respostas.json"]),
    ):
        assert _refused(
            lambda text=text: rs.build_report(pack, population, texts, text, DECISIONS)
        ), name


def test_one_slots_file_under_the_other_slots_name_or_label(pack, population, clean) -> None:
    """Slot A's answers relabelled as slot B's are in the wrong kit order; two files of one slot are refused."""
    crossed = copy.deepcopy(clean["A"])
    crossed["reviewer"]["slot"] = "B"
    crossed["reviewer"]["pseudonym"] = "fixture-B"
    _, problems = rw.import_problems(_text(crossed).encode(), pack)
    assert problems, "slot A's order is not slot B's"
    out = _report(pack, population, clean["A"], crossed)
    assert out["gate"]["passed"] is False and out["intake"]["problems"]["B"]
    assert out["gate"]["checks"][REVIEWER_CHECK] is True  # closed by the order, not by the label
    with pytest.raises(rs.ReviewInputError, match="two response files"):
        rs.build_report(
            pack,
            population,
            {"A.json": _text(clean["A"]), "B.json": _text(clean["A"])},
            None,
            DECISIONS,
        )


def test_the_dry_run_record_cannot_be_taken_for_a_review_report(pack, population, clean) -> None:
    """Three status words, one per kind of file; only a scored report can say `professional_review`."""
    record = json.loads(dr.DRY_RUN_PATH.read_text(encoding="utf-8"))
    assert record["evidence_status"] == "scripted_negative_controls_not_a_review"
    assert "gate" not in record and "reviewers" not in record and "random_part" not in record
    report = _report(pack, population, clean["A"], clean["B"])
    statuses = {
        _report(pack, population, _labelled(clean, "A", kind, True), clean["B"])["evidence_status"]
        for kind in KINDS
    } | {report["evidence_status"]}
    assert statuses == {"professional_review", "not_a_professional_review"}
    assert record["evidence_status"] not in statuses


# --- the rule one layer down: what the gate does with a value the parser let through --------
#
# The parser admits two kinds and a JSON boolean, so on a file it admits a gate that reads
# `startswith("professional")`, or any truthy attestation, answers as the gate of the tree
# does. The tests below take the parser's refusal away on purpose (a third kind registered, a
# parsed file changed after the parse) and read the gate alone. They are controls of the
# scorer and of the import, not cases a reviewer's file can reach in this tree (D103).

LOOKALIKE_KINDS = (
    "professional_in_training",
    "professional2",
    "professionals",
    "professional ",
    "professional/scripted_test_fixture",
    "unprofessional",
    "semi_professional",
    "Professional",
    "PROFESSIONAL",
)
# Not JSON `true`, and each one true to `if value:`. `1` and `1.0` also equal `True`.
TRUTHY_NOT_TRUE = (1, 1.0, "true", "True", "sim", "false", [True], {"value": True}, 2)
FALSY_NOT_FALSE = (0, "", None, [], {})


def _closed_on_the_reviewer_check_alone(out) -> None:
    checks = out["gate"]["checks"]
    assert checks[REVIEWER_CHECK] is False
    assert out["gate"]["passed"] is False
    assert out["evidence_status"] == "not_a_professional_review"
    # the answers copy the gold: no other check closes the gate, so this one did
    assert all(held for name, held in checks.items() if name != REVIEWER_CHECK)


@pytest.mark.parametrize("kind", LOOKALIKE_KINDS, ids=repr)
def test_a_registered_kind_that_only_resembles_the_word_is_not_a_professional(
    pack, population, clean, monkeypatch, kind
) -> None:
    """Were a third kind ever registered, the gate and the import still want the one word."""
    data = _labelled(clean, "A", kind, True)
    # as the tree is, the parser refuses it and nothing reaches the gate
    with pytest.raises(rs.ReviewInputError, match="reviewer_kind"):
        rs.parse_response(_text(data), pack)
    monkeypatch.setattr(rs, "REVIEWER_KINDS", (*KINDS, kind))
    assert rs.parse_response(_text(data), pack)["reviewer"]["reviewer_kind"] == kind
    # the scorer: beside a professional's file, and on both files
    mixed = _report(pack, population, data, clean["B"])
    _closed_on_the_reviewer_check_alone(mixed)
    assert mixed["reviewers"]["A"]["reviewer_kind"] == kind
    both = _report(pack, population, data, _labelled(clean, "B", kind, True))
    _closed_on_the_reviewer_check_alone(both)
    # the import: the file is well formed under the widened parser and refused for its kind
    parsed, problems = rw.import_problems(_text(data).encode(), pack)
    assert parsed is not None
    assert problems == [
        "reviewer_kind is not 'professional': a scripted file is never taken into the tree"
    ]
    # the control of the control: under the same widened parser the word itself still opens
    assert _report(pack, population, clean["A"], clean["B"])["gate"]["passed"] is True
    assert rw.import_problems(_text(clean["A"]).encode(), pack)[1] == []


def _parse_then_set_attestation(monkeypatch, slot, value) -> None:
    """The parser of the tree, with one slot's attestation replaced after it has parsed."""
    real = rs.parse_response

    def parse(text, pack, source="response"):
        parsed = real(text, pack, source)
        if parsed["reviewer"]["slot"] == slot:
            parsed["reviewer"]["attests_blind_and_independent"] = value
        return parsed

    monkeypatch.setattr(rs, "parse_response", parse)


@pytest.mark.parametrize("value", TRUTHY_NOT_TRUE, ids=repr)
def test_an_attestation_that_is_truthy_and_not_true_does_not_open_the_gate(
    pack, population, clean, monkeypatch, value
) -> None:
    """Only JSON `true` attests. A value that is merely truthy, or equal to `True`, does not."""
    assert value and value is not True
    # as the tree is, the parser refuses the value written in a file
    with pytest.raises(rs.ReviewInputError, match="attests_blind_and_independent"):
        rs.parse_response(_text(_labelled(clean, "A", "professional", value)), pack)
    assert _report(pack, population, clean["A"], clean["B"])["gate"]["passed"] is True
    for slot in ("A", "B"):
        with monkeypatch.context() as patch:
            _parse_then_set_attestation(patch, slot, value)
            out = _report(pack, population, clean["A"], clean["B"])
        _closed_on_the_reviewer_check_alone(out)
        # the report prints the value as it was, not a boolean made of it
        printed = out["reviewers"][slot]["attests_blind_and_independent"]
        assert printed == value and type(printed) is type(value)


@pytest.mark.parametrize("value", FALSY_NOT_FALSE, ids=repr)
def test_an_attestation_that_is_falsy_and_not_false_does_not_open_the_gate(
    pack, population, clean, monkeypatch, value
) -> None:
    _parse_then_set_attestation(monkeypatch, "A", value)
    _closed_on_the_reviewer_check_alone(_report(pack, population, clean["A"], clean["B"]))


# --- fewer files than the minimum ------------------------------------------------------------


@pytest.mark.parametrize("slot", ("A", "B"))
def test_one_professional_file_alone_is_not_a_professional_review(
    pack, population, clean, slot
) -> None:
    """One attesting professional is every file there is, and is still fewer than the minimum.

    The scorer takes a single file (a report can be read while the second reviewer is at
    work); it must not call the result a professional review, clear an item, or count a
    resolution that never happened.
    """
    assert rp.MIN_PROFESSIONAL_REVIEWERS > 1
    out = rs.build_report(pack, population, {f"{slot}.json": _text(clean[slot])}, None, DECISIONS)
    assert list(out["reviewers"]) == [slot] and out["reviewer_pairs"] == {}
    assert out["reviewers"][slot]["reviewer_kind"] == "professional"
    assert out["reviewers"][slot]["attests_blind_and_independent"] is True
    assert out["evidence_status"] == "not_a_professional_review"
    checks = out["gate"]["checks"]
    assert out["gate"]["passed"] is False
    assert checks[REVIEWER_CHECK] is False
    assert checks["every_item_examined_blind_by_the_required_reviewers"] is False
    assert checks["pooled_upper_bound_below_registered_value"] is False
    # the file copies the gold and no item is cleared by it: every item of both parts is an
    # error for the one reason, before and after a resolution that does not exist
    n_random = pack.manifest["sample"]["n_random"]
    pooled = out["random_part"]["pooled"]
    assert pooled["n"] == pooled["errors"] == n_random
    assert pooled["outcomes"] == {"fewer_blind_reviews_than_required": n_random}
    before = out["random_part"]["pooled_before_resolution"]
    assert before["n"] == before["errors"] == n_random
    assert before["items_cleared_by_resolution"] == 0
    assert out["open_items"] == []  # nothing differs from the gold; the count is what is short
    assert (
        out["gate"]["not_gated"]["errors_in_the_coverage_part"]
        == len(pack.manifest["reviewers"][slot]["order"]) - n_random
    )


def test_no_file_is_refused_and_two_professionals_are_the_fewest_that_open(
    pack, population, clean
) -> None:
    with pytest.raises(rs.ReviewInputError, match="no response file"):
        rs.build_report(pack, population, {}, None, DECISIONS)
    two = _report(pack, population, clean["A"], clean["B"])
    assert two["evidence_status"] == "professional_review" and two["gate"]["passed"] is True
    assert len(two["reviewers"]) == rp.MIN_PROFESSIONAL_REVIEWERS == len(rp.REVIEWER_SLOTS)


# --- the record of the plantings and the documents -----------------------------------------


def test_planting_record_is_of_these_plantings_and_these_test_files() -> None:
    """The committed record is read, not rebuilt: `make review-kind-plantings` takes minutes."""
    record = json.loads(plantings.OUT.read_text(encoding="utf-8"))
    assert plantings.stale_reasons(record) == [], "run make review-kind-plantings"
    rows = {row["id"]: row for row in record["plantings"]}
    assert list(rows) == [p[0] for p in plantings.PLANTINGS]
    assert record["n_plantings"] == len(rows) == len(plantings.PLANTINGS)
    assert record["copy_passes_before_any_planting"] is True
    # the verifier's planting: missed by the three older files, caught here
    assert rows["K01"]["older_review_tests_fail"] is False
    assert rows["K01"]["reviewer_kind_tests_fail"] is True
    # every list of the record is the rows counted again
    caught_here = [pid for pid, row in rows.items() if row["reviewer_kind_tests_fail"]]
    caught_before = [pid for pid, row in rows.items() if row["older_review_tests_fail"]]
    neither = [pid for pid in rows if pid not in caught_here and pid not in caught_before]
    assert record["caught_by_reviewer_kind_tests"] == caught_here
    assert record["caught_by_older_review_tests"] == caught_before
    assert record["caught_by_neither"] == neither
    # a planting no test catches is in the record with the reason it changes no behaviour
    assert record["caught_by_neither_and_not_declared_equivalent"] == []
    assert record["declared_equivalent_and_caught"] == []
    for pid in neither:
        assert rows[pid]["declared_equivalent_because"]
    # D103: the three plantings of the wave-4 verifier fail a test that states their rule. The
    # runs of the record deselect this test, so none of these rows is the anchors failing.
    assert plantings.rule_test_problems(record) == []
    assert record["behind_the_parser"] == list(plantings.BEHIND_THE_PARSER)
    assert set(record["verifier_wave4_plantings"]) == set(plantings.VERIFIER_WAVE4)
    for pid, name in plantings.VERIFIER_WAVE4.items():
        assert callable(globals()[name]), name
        assert rows[pid]["older_review_tests_fail"] is False
        block = record["verifier_wave4_plantings"][pid]
        assert block["rule_test"] == name and block["failing_tests_of_that_name"] >= 1
        assert block["failing_tests_of_that_name"] == sum(
            t.split("::")[-1].split("[")[0] == name
            for t in rows[pid]["reviewer_kind_tests_failing"]
        )
    for pid in plantings.BEHIND_THE_PARSER:
        assert rows[pid]["reviewer_kind_tests_fail"] is True, pid
        assert rows[pid]["declared_equivalent_because"] is None, pid
    for row in rows.values():
        assert row["reviewer_kind_tests_fail"] is bool(row["reviewer_kind_tests_failing"])
        assert row["older_review_tests_fail"] is bool(row["older_review_tests_failing"])
        assert not any(
            name in t for t in row["reviewer_kind_tests_failing"] for name in plantings.SELF_TESTS
        )


def test_contract_protocol_issue_and_makefile_name_the_rule_this_file_checks() -> None:
    contracts = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    protocol = (ROOT / "docs" / "REVIEW_PROTOCOL.md").read_text(encoding="utf-8")
    issues = (ROOT / "ISSUES.md").read_text(encoding="utf-8")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "each declaring `reviewer_kind: professional` and attesting" in contracts
    assert "`not_a_professional_review` whose gate is closed" in contracts
    assert "tests/test_review_reviewer_kind.py" in protocol
    assert "data/manifests/review_kind_plantings.json" in protocol
    assert "is believed" in protocol  # the limit stays stated: a label is not an identity
    assert "review_kind_plantings.json" in issues
    # D103: the documents say what the tests behind the parser are, and what they are not
    assert "no reviewer's file can reach them in this tree" in protocol
    assert "`behind_the_parser`" in protocol and "`behind_the_parser`" in issues
    assert "the scorer writes a report for one response file" in issues
    assert "No reviewer is engaged and no answer exists" in issues
    for target in ("review-kind-plantings", "review-kind-plantings-check"):
        assert f"\n{target}:" in makefile
