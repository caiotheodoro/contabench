"""The blinded professional-review pack and its scorer (DECISIONS.md D049).

No reviewer has answered. Every response in this file is written by a scripted fixture in a
temporary directory, is labelled as one, and produces a report that says it is not a
professional review. Nothing here is evidence about the gold.
"""

from __future__ import annotations

import copy
import dataclasses
import json
from decimal import Decimal
from fractions import Fraction
from math import comb
from pathlib import Path

import pytest

from contabench.eval.loss import TEMPORAL_COMPONENT_FIELDS
from contabench.generators.suite import TARGET_FIELDS
from contabench.validators import error_bound as eb
from contabench.validators import review_pack as rp
from contabench.validators import review_score as rs

ROOT = Path(__file__).resolve().parents[1]
REVIEW_DIR = ROOT / "data" / "review"


@pytest.fixture(scope="module")
def population():
    return rp.population_items()


@pytest.fixture(scope="module")
def pack(population):
    return rp.build_review_pack(population)


def _scripted(pack, population, slot, wrong=(), skip=(), object_to=()):
    """A fixture reviewer who copies gold, except where told otherwise. Not a person."""
    gold = {it.task_id: it for it in population}
    by_id = {row["review_id"]: gold[row["task_id"]] for row in pack.key_rows}
    data = rp.response_template(pack, slot)
    data["reviewer"].update(
        reviewer_kind="scripted_test_fixture",
        credential_kind="other",
        pseudonym=f"fixture-{slot}",
        attests_blind_and_independent=False,
        date_completed="2026-12-02",
    )
    for conv in data["conventions"]:
        conv["answer"] = "sem_opiniao"
    for item in data["items"]:
        rid = item["review_id"]
        if rid in skip:
            continue
        item["status"] = "answered"
        for name in item["answers"]:
            item["answers"][name] = by_id[rid].ground_truth[name]
        if rid in wrong:
            value = Decimal(item["answers"]["primary_tax_brl"]) + Decimal("10.00")
            item["answers"]["primary_tax_brl"] = f"{value:.2f}"
        if rid in object_to:
            item["objection"] = {"kind": "prompt_ambiguous", "text_pt": "fixture"}
    return data


def _text(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _ids(pack, part):
    return [row["review_id"] for row in pack.key_rows if row["part"] == part]


# --- error bound ---------------------------------------------------------------------------


def test_upper_bound_is_the_exact_clopper_pearson_bound_rounded_up() -> None:
    for errors, n in ((0, 20), (0, 200), (1, 200), (3, 68), (5, 22)):
        bound = Fraction(eb.upper_bound(errors, n))
        step = Fraction(1, eb.GRID)

        def cdf(p: Fraction, errors: int = errors, n: int = n) -> Fraction:
            return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(errors + 1))

        assert cdf(bound) <= Fraction(1, 20) < cdf(bound - step)
    closed_form = 1 - Fraction(1, 20) ** Fraction(1, 1)  # n = 1, zero errors: bound is 0.95
    assert eb.upper_bound(0, 1) == Decimal(closed_form.numerator) / closed_form.denominator


def test_bound_is_monotone_and_its_edges_are_exact() -> None:
    assert eb.upper_bound(5, 5) == Decimal("1.000000")
    assert eb.lower_bound(0, 50) == Decimal("0.000000")
    bounds = [eb.upper_bound(k, 60) for k in range(6)]
    assert bounds == sorted(bounds) and len(set(bounds)) == 6
    assert eb.upper_bound(0, 400) < eb.upper_bound(0, 200) < eb.upper_bound(0, 100)
    assert eb.lower_bound(4, 60) < Decimal(4) / Decimal(60) < eb.upper_bound(4, 60)
    assert eb.upper_bound(2, 80, Decimal("0.99")) > eb.upper_bound(2, 80, Decimal("0.95"))


def test_sample_size_and_allowed_errors_invert_the_bound() -> None:
    target = Decimal("0.05")
    n = eb.min_sample_size(target)
    assert eb.upper_bound(0, n) < target <= eb.upper_bound(0, n - 1)
    allowed = eb.max_errors_allowed(200, target)
    assert eb.upper_bound(allowed, 200) < target <= eb.upper_bound(allowed + 1, 200)
    assert eb.max_errors_allowed(10, Decimal("0.02")) is None
    assert eb.mixture_bound_is_conservative(0, 200, eb.upper_bound(0, 200))


@pytest.mark.parametrize(
    ("errors", "n", "confidence"),
    [(-1, 10, Decimal("0.95")), (11, 10, Decimal("0.95")), (0, 0, Decimal("0.95")),
     (True, 10, Decimal("0.95")), (0, 10, 0.95), (0, 10, Decimal("1")), (1.0, 10, Decimal("0.9"))],
)  # fmt: skip
def test_bound_refuses_inputs_that_have_no_bound(errors, n, confidence) -> None:
    with pytest.raises(eb.BoundInputError):
        eb.upper_bound(errors, n, confidence)


# --- pack ----------------------------------------------------------------------------------


def test_committed_pack_is_what_this_tree_builds(pack) -> None:
    assert rp.check_review_pack(rp.PACK_DIR, pack) == []


def test_pack_is_deterministic_and_changes_with_the_seed(population, pack) -> None:
    again = rp.build_review_pack(population)
    assert again.files() == pack.files()
    other = rp.build_review_pack(population, seed=rp.PACK_SEED + 1)
    assert other.items_jsonl != pack.items_jsonl


def test_population_is_the_hashed_dev_split(pack) -> None:
    hashed = json.loads((ROOT / "data/manifests/gold_hashes.json").read_text(encoding="utf-8"))
    dev = hashed["splits"]["dev"]
    block = pack.manifest["population"]
    assert block["split"] == "dev" and block["n_items"] == dev["n_tasks"]
    assert block["tasks_jsonl_sha256"] == dev["tasks_jsonl_sha256"]
    for fam, entry in block["families"].items():
        assert entry["gold_sha256"] == dev["families"][fam]["gold_sha256"]
        assert entry["inputs_sha256"] == dev["families"][fam]["inputs_sha256"]


def test_random_part_is_proportional_and_only_it_feeds_the_bound(pack) -> None:
    sample = pack.manifest["sample"]
    assert sample["n_random"] == rp.N_RANDOM == len(_ids(pack, "random"))
    assert sample["n_pack"] == sample["n_random"] + sample["n_coverage"] == len(pack.key_rows)
    total = pack.manifest["population"]["n_items"]
    for entry in sample["by_family"].values():
        exact = Fraction(rp.N_RANDOM * entry["population"], total)
        assert abs(entry["random"] - exact) < 1
    design = pack.manifest["error_bound_design"]["samples"]["pooled_random"]
    assert design["n"] == rp.N_RANDOM
    assert design["upper_bound_by_errors"]["0"] == str(eb.upper_bound(0, rp.N_RANDOM))


def test_every_population_cell_is_in_the_pack_at_the_minimum(pack) -> None:
    cov = pack.manifest["coverage"]
    assert cov["cells_below_minimum"] == []
    for table in ("by_family_rule", "by_family_year", "by_family_subtask",
                  "by_family_difficulty", "by_family_field_gold_class"):  # fmt: skip
        assert cov[table]
        for row in cov[table]:
            assert row["pack"] >= min(rp.MIN_PER_CELL, row["population"]), row


def test_every_scored_field_is_reviewed_and_the_rest_is_listed(population, pack) -> None:
    for fam, wanted in pack.manifest["review_fields_by_family"].items():
        assert "primary_tax_brl" in wanted
        assert set(TARGET_FIELDS[fam]) <= set(wanted)
        if fam in rp.COMPONENT_FAMILIES:
            assert set(TEMPORAL_COMPONENT_FIELDS) <= set(wanted)
        gold_keys = {key for it in population if it.family == fam for key in it.ground_truth}
        listed = set(pack.manifest["coverage"]["gold_fields_not_reviewed"][fam])
        assert gold_keys == set(wanted) | listed and not set(wanted) & listed
    for it in population:  # every gold value is a value a reviewer could write
        for name in rp.review_fields(it.family):
            assert rs.field_value_problem(name, it.ground_truth[name]) is None, (it.task_id, name)


def test_nothing_a_reviewer_receives_names_gold_key_or_hidden_label(pack) -> None:
    assert rp.blinding_problems(pack) == []
    for line in pack.items_jsonl.splitlines():
        assert set(json.loads(line)) == {"review_id", "as_of", "prompt_pt", "fields"}
    lines = pack.items_jsonl.splitlines()
    row = json.loads(lines[0])
    row["subtask"] = "x"
    leaky = dataclasses.replace(pack, items_jsonl="\n".join([json.dumps(row), *lines[1:]]) + "\n")
    assert rp.blinding_problems(leaky)


def test_each_reviewer_gets_a_different_permutation_of_the_same_items(pack) -> None:
    orders = {slot: block["order"] for slot, block in pack.manifest["reviewers"].items()}
    ids = sorted(row["review_id"] for row in pack.key_rows)
    assert set(orders) == set(rp.REVIEWER_SLOTS) and len(orders) >= rp.MIN_PROFESSIONAL_REVIEWERS
    for order in orders.values():
        assert sorted(order) == ids and order != ids
    assert orders["A"] != orders["B"]
    families = {row["review_id"]: row["family"] for row in pack.key_rows}
    runs = sum(
        families[a] != families[b] for a, b in zip(orders["A"], orders["A"][1:], strict=False)
    )
    assert runs > len(set(families.values())) * 5  # families are interleaved, not blocked


def test_kit_is_deterministic_and_the_template_is_all_unanswered(pack) -> None:
    kit = rp.render_kit(pack, "A")
    assert kit == rp.render_kit(pack, "A")
    assert set(kit) == {
        "INSTRUCOES_REVISOR.md",
        "caderno.md",
        "respostas.json",
        "kit_manifest.json",
        "SHA256SUMS",
    }
    template = json.loads(kit["respostas.json"])
    assert all(item["status"] == "not_reviewed" for item in template["items"])
    assert all(v is None for item in template["items"] for v in item["answers"].values())
    assert [item["review_id"] for item in template["items"]] == pack.manifest["reviewers"]["A"][
        "order"
    ]
    with pytest.raises(rs.ReviewInputError):  # an untouched template is not a response
        rs.parse_response(kit["respostas.json"], pack)


def test_convention_questions_are_the_contract_conventions_and_are_in_the_instructions() -> None:
    contracts = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    section = contracts[contracts.index("### Conventions That Are Not Law") :]
    instructions = rp.INSTRUCTIONS_PATH.read_text(encoding="utf-8")
    for question in rp.CONVENTION_QUESTIONS:
        assert question.contracts_heading in section
        assert f"`{question.question_id}`" in instructions
    for word in (
        *rp.ITEM_STATUSES,
        *rp.OBJECTION_KINDS,
        *rp.CONVENTION_ANSWERS,
        *rp.CREDENTIAL_KINDS,
    ):
        assert f'"{word}"' in instructions, word


def test_test_frozen_cannot_enter_a_pack(population) -> None:
    frozen = population[0].model_copy(update={"split": "test_frozen"})
    with pytest.raises(rp.ReviewPackError):
        rp.build_review_pack([frozen, *population[1:]])


# --- scoring -------------------------------------------------------------------------------


def test_fixture_reviewers_who_copy_gold_give_zero_errors_and_a_closed_gate(
    pack, population
) -> None:
    texts = {s: _text(_scripted(pack, population, s)) for s in ("A", "B")}
    report = rs.build_report(pack, population, texts)
    pooled = report["random_part"]["pooled"]
    assert pooled["errors"] == 0 and pooled["n"] == rp.N_RANDOM
    assert pooled["upper_bound"] == str(eb.upper_bound(0, rp.N_RANDOM))
    assert report["open_items"] == []
    assert report["evidence_status"] == "not_a_professional_review"
    assert report["gate"]["checks"]["pooled_upper_bound_below_registered_value"]
    assert not report["gate"]["checks"]["professional_reviewers_attesting_blind"]
    assert not report["gate"]["passed"]
    assert rs.render_report(report) == rs.render_report(rs.build_report(pack, population, texts))


def test_planted_disagreements_are_found_counted_and_kept_apart_by_part(pack, population) -> None:
    rnd, cov = _ids(pack, "random"), _ids(pack, "coverage")
    a = _scripted(pack, population, "A", wrong={rnd[0], cov[0]}, skip={rnd[1]}, object_to={rnd[2]})
    b = _scripted(pack, population, "B", wrong={rnd[0], rnd[3]})
    report = rs.build_report(pack, population, {"a": _text(a), "b": _text(b)})
    reasons = {row["review_id"]: row["reasons"] for row in report["open_items"]}
    assert set(reasons) == {rnd[0], rnd[1], rnd[2], rnd[3], cov[0]}
    assert reasons[rnd[0]] == ["reviewer_differs_from_gold"]  # both moved the same way
    assert "reviewers_differ_from_each_other" in reasons[rnd[3]]
    assert reasons[rnd[1]] == ["not_reviewed"] and reasons[rnd[2]] == ["objection"]
    assert report["random_part"]["pooled"]["errors"] == 4
    assert report["random_part"]["pooled"]["upper_bound"] == str(eb.upper_bound(4, rp.N_RANDOM))
    assert report["coverage_part"]["errors"] == 1 and "upper_bound" not in report["coverage_part"]
    assert sum(b["errors"] for b in report["random_part"]["by_family"].values()) == 4
    assert not report["gate"]["checks"]["pooled_upper_bound_below_registered_value"]


def test_adjudication_clears_only_with_a_verdict_a_decision_entry_and_two_blind_reviews(
    pack, population
) -> None:
    rnd = _ids(pack, "random")
    a = _scripted(pack, population, "A", wrong={rnd[0]}, skip={rnd[1]}, object_to={rnd[2]})
    b = _scripted(pack, population, "B", wrong={rnd[3]})
    a["conventions"][0].update(answer="discordo", basis_pt="fixture")
    texts = {"a": _text(a), "b": _text(b)}
    hashes = {"A": rs.sha256_text(texts["a"]), "B": rs.sha256_text(texts["b"])}
    sheet = rs.adjudication_template(pack, population, {"A": a, "B": b}, hashes)
    assert [c["question_id"] for c in sheet["conventions"]] == [
        rp.CONVENTION_QUESTIONS[0].question_id
    ]
    assert {e["review_id"] for e in sheet["items"]} == {rnd[0], rnd[1], rnd[2], rnd[3]}
    decisions = "## 2026-12-02 — D049: Review protocol\n"
    filled = copy.deepcopy(sheet)
    filled["adjudicators"] = ["fixture-A", "fixture-B"]
    for entry in filled["items"]:
        entry.update(
            verdict="gold_right",
            reviewer_positions={"A": "gold_right", "B": "gold_right"},
            rationale_pt="x",
            legal_basis_pt="y",
            decision_ref="D049",
        )
    by_id = {entry["review_id"]: entry for entry in filled["items"]}
    by_id[rnd[3]].update(verdict="gold_wrong", fields_wrong=["primary_tax_brl"])
    by_id[rnd[3]]["reviewer_positions"] = {"A": "gold_wrong", "B": "gold_wrong"}
    by_id[rnd[2]].update(verdict="item_defective")
    filled["conventions"][0].update(
        verdict="convention_stands", rationale_pt="x", decision_ref="D049"
    )
    report = rs.build_report(pack, population, texts, _text(filled), decisions)
    outcome = {row["review_id"]: row["outcome"] for row in report["open_items"]}
    assert outcome[rnd[0]] == "adjudicated_gold_right"
    assert (
        outcome[rnd[1]] == "fewer_blind_reviews_than_required"
    )  # a verdict cannot replace a review
    assert outcome[rnd[2]] == "adjudicated_item_defective"
    assert outcome[rnd[3]] == "adjudicated_gold_wrong"
    assert report["random_part"]["pooled"]["errors"] == 3
    checks = report["gate"]["checks"]
    assert checks["every_open_item_adjudicated_with_a_decision_entry"]
    assert checks["every_disputed_convention_resolved_with_a_decision_entry"]
    assert not checks["every_item_examined_blind_by_the_required_reviewers"]
    assert not report["gate"]["passed"]

    def refused(mutate, texts=texts, decisions=decisions) -> None:
        bad = copy.deepcopy(filled)
        mutate(bad)
        with pytest.raises(rs.ReviewInputError):
            rs.build_report(pack, population, texts, _text(bad), decisions)

    refused(lambda d: d["items"][0].update(decision_ref="D999"))  # no such entry
    refused(lambda d: d["items"][0].update(decision_ref=None))
    refused(lambda d: d["items"][0].update(rationale_pt=" "))
    refused(lambda d: d["items"][0].update(verdict="fine"))
    refused(lambda d: d["items"][0].update(verdict="gold_right", fields_wrong=["primary_tax_brl"]))
    refused(
        lambda d: d["items"].append({"review_id": rnd[10], "verdict": "gold_right"})
    )  # concordant
    changed = _scripted(pack, population, "A", skip={rnd[1]}, object_to={rnd[2]})  # answer edited
    changed["conventions"][0].update(answer="discordo", basis_pt="fixture")
    refused(lambda d: None, texts={"a": _text(changed), "b": texts["b"]})
    partial = copy.deepcopy(filled)
    by_id = {entry["review_id"]: entry for entry in partial["items"]}
    by_id[rnd[0]].update(verdict=None)
    open_report = rs.build_report(pack, population, texts, _text(partial), decisions)
    assert open_report["random_part"]["pooled"]["errors"] == 4
    assert not open_report["gate"]["checks"]["every_open_item_adjudicated_with_a_decision_entry"]


def test_only_attesting_professionals_can_open_the_gate(pack, population) -> None:
    """The gate logic, on fixture answers relabelled in memory. Not a review: no file is written."""
    relabelled = {}
    for slot in ("A", "B"):
        data = _scripted(pack, population, slot)
        data["reviewer"].update(reviewer_kind="professional", attests_blind_and_independent=True)
        relabelled[slot] = data
    report = rs.build_report(
        pack, population, {s: _text(d) for s, d in relabelled.items()}, None, ""
    )
    assert report["gate"]["passed"] and report["evidence_status"] == "professional_review"
    relabelled["B"]["reviewer"]["attests_blind_and_independent"] = False
    report = rs.build_report(
        pack, population, {s: _text(d) for s, d in relabelled.items()}, None, ""
    )
    assert not report["gate"]["passed"] and report["evidence_status"] == "not_a_professional_review"
    one = rs.build_report(pack, population, {"A": _text(relabelled["A"])}, None, "")
    assert not one["gate"]["passed"]
    assert one["random_part"]["pooled"]["errors"] == rp.N_RANDOM  # one reviewer clears nothing


def test_an_attesting_reviewer_who_is_not_a_professional_does_not_open_the_gate(
    pack, population
) -> None:
    """The kind is read, not only the attestation (DECISIONS.md D101). Dropping the comparison
    with `professional` in `build_report` left every review test passing: no fixture attested
    blind work under another kind. On fixture answers relabelled in memory; not a review."""
    relabelled = {}
    for slot in ("A", "B"):
        data = _scripted(pack, population, slot)
        data["reviewer"].update(reviewer_kind="professional", attests_blind_and_independent=True)
        relabelled[slot] = data
    for slots in (("A",), ("B",), ("A", "B")):
        for slot in ("A", "B"):
            kind = "scripted_test_fixture" if slot in slots else "professional"
            relabelled[slot]["reviewer"]["reviewer_kind"] = kind
        report = rs.build_report(
            pack, population, {s: _text(d) for s, d in relabelled.items()}, None, ""
        )
        assert not report["gate"]["checks"]["professional_reviewers_attesting_blind"], slots
        assert not report["gate"]["passed"], slots
        assert report["evidence_status"] == "not_a_professional_review", slots


def test_response_parsing_is_strict_and_repairs_nothing(pack, population) -> None:
    good = _scripted(pack, population, "A")
    rs.parse_response(_text(good), pack)
    first = good["items"][0]["review_id"]
    t2 = next(i for i, it in enumerate(good["items"]) if "cst_pis_cofins" in it["answers"])

    def refused(mutate) -> list[str]:
        bad = copy.deepcopy(good)
        mutate(bad)
        with pytest.raises(rs.ReviewInputError) as info:
            rs.parse_response(_text(bad), pack)
        return info.value.problems

    assert (
        first in refused(lambda d: d["items"][0]["answers"].update(primary_tax_brl="1.234,56"))[0]
    )
    refused(lambda d: d["items"][0]["answers"].update(primary_tax_brl=12.5))
    refused(lambda d: d["items"][0]["answers"].update(primary_tax_brl="R$ 10.00"))
    refused(lambda d: d["items"][0]["answers"].update(primary_tax_brl="10.0"))
    refused(lambda d: d["items"][t2]["answers"].update(cst_pis_cofins="4"))  # lost leading zero
    refused(lambda d: d["items"][t2]["answers"].update(cfop=5102))
    refused(lambda d: d["items"][0]["answers"].update(extra="1"))
    refused(lambda d: d["items"][0].update(status="done"))
    refused(lambda d: d["items"][0].update(status="not_reviewed"))  # with answers filled in
    refused(lambda d: d["items"][0].update(status="cannot_determine"))
    refused(lambda d: d["items"][0].update(objection={"kind": "other", "text_pt": ""}))
    refused(lambda d: d["items"].pop())
    refused(lambda d: d["items"].append(copy.deepcopy(d["items"][0])))
    refused(lambda d: d["items"][0].update(review_id="R0000000000"))
    refused(lambda d: d.update(pack_items_sha256="0" * 64))
    refused(lambda d: d["reviewer"].update(reviewer_kind="expert"))
    refused(lambda d: d["reviewer"].update(pseudonym=""))
    refused(lambda d: d["conventions"][0].update(answer="discordo", basis_pt=None))
    refused(lambda d: d["conventions"].pop())
    with pytest.raises(rs.ReviewInputError):
        rs.parse_response(_text(good).replace('"items"', '"items": [], "items"', 1), pack)
    with pytest.raises(rs.ReviewInputError):
        rs.parse_response("{", pack)
    assert (
        len(refused(lambda d: [it["answers"].update(primary_tax_brl="x") for it in d["items"][:3]]))
        == 3
    )


def test_amounts_agree_within_the_scoring_tolerance_and_codes_exactly() -> None:
    assert rs.field_agrees("primary_tax_brl", "100.05", "100.00")
    assert not rs.field_agrees("primary_tax_brl", "100.06", "100.00")
    assert not rs.field_agrees("primary_tax_brl", None, "0.00")
    assert rs.field_agrees("defect_codes", ["B", "A"], ["A", "B"])
    assert not rs.field_agrees("cfop", "5102", "6102")
    assert rs.field_agrees("withholding_required", True, True)
    assert not rs.field_agrees("faixa", 2, 3)


def test_a_report_refuses_a_pack_whose_gold_moved(pack, population) -> None:
    key = pack.key_rows[0]
    moved = [
        it.model_copy(update={"ground_truth": {**it.ground_truth, "primary_tax_brl": "1.23"}})
        if it.task_id == key["task_id"]
        else it
        for it in population
    ]
    texts = {s: _text(_scripted(pack, population, s)) for s in ("A", "B")}
    with pytest.raises(rs.ReviewInputError, match="gold changed"):
        rs.build_report(pack, moved, texts)


# --- the committed tree --------------------------------------------------------------------


def test_no_reviewer_answer_is_committed_without_a_report_that_replays() -> None:
    """Today the directory holds no answer. When it does, the report must rebuild from it."""
    responses = sorted((REVIEW_DIR / "responses").glob("*.json")) if REVIEW_DIR.exists() else []
    report_path = REVIEW_DIR / "report.json"
    if not responses:
        assert not report_path.exists(), "a review report with no committed reviewer answer"
        assert not (REVIEW_DIR / "adjudication.json").exists()
        issues = (ROOT / "ISSUES.md").read_text(encoding="utf-8")
        assert "No reviewer is engaged and no answer exists" in issues
        return
    pack, population = rp.build_review_pack(), rp.population_items()
    adjudication = REVIEW_DIR / "adjudication.json"
    report = rs.build_report(
        pack,
        population,
        {path.name: path.read_text(encoding="utf-8") for path in responses},
        adjudication.read_text(encoding="utf-8") if adjudication.exists() else None,
        (ROOT / "DECISIONS.md").read_text(encoding="utf-8"),
    )
    assert report["evidence_status"] == "professional_review", "a fixture file is committed"
    assert report_path.read_text(encoding="utf-8") == rs.render_report(report)
