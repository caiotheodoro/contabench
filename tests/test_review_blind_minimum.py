"""Candidate rules beside the registered review gate, and the operator packet (D148).

No reviewer has answered and no rule here is registered. Every response is a scripted file that
copies the gold of the tree, built in memory and relabelled; a report from one is evidence about
the workflow and none about the gold. The tests hold the committed record to a fresh run, hold
each sentence of the packet that says what a rule does to what the rule did, and plant inputs a
rule must refuse.
"""

from __future__ import annotations

import importlib.util
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from contabench.validators import review_pack as rp
from contabench.validators import review_score as rs

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "data" / "manifests" / "review_blind_minimum.json"
DOC = ROOT / "docs" / "REVIEW_BLIND_MINIMUM_PACKET.md"
SCRIPT = ROOT / "scripts" / "review_blind_minimum.py"

_spec = importlib.util.spec_from_file_location("_review_blind_minimum", SCRIPT)
bm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bm)

REVIEWERS = ["scripted-A", "scripted-B"]


@pytest.fixture(scope="module")
def population():
    return rp.population_items()


@pytest.fixture(scope="module")
def pack(population):
    return rp.build_review_pack(population)


@pytest.fixture(scope="module")
def fresh():
    return bm.build()


@pytest.fixture(scope="module")
def decisions():
    return bm.DECISIONS.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def by_name(fresh):
    return {s["scenario"]: s for s in fresh["scenarios"]}


def _clean(pack, population):
    return {slot: bm.gaps.scripted(pack, population, slot) for slot in rp.REVIEWER_SLOTS}


def _item(data, rid):
    return next(i for i in data["items"] if i["review_id"] == rid)


def _random_ids(pack):
    return [row["review_id"] for row in pack.key_rows if row["part"] == "random"]


def _cleared(pack, population, files, decisions, adjudicators=REVIEWERS):
    """Facts of `files` with every open item cleared by a well-formed scripted entry."""
    sheet = bm.worksheet(pack, population, files)
    return bm.facts(
        pack,
        population,
        files,
        bm.clear_all(sheet, adjudicators, bm.SCRIPTED_ENTRY),
        bm.scripted_entry(decisions, bm.entry_lines(sheet)),
    )


# --- the record ------------------------------------------------------------------------------


def test_committed_record_and_packet_are_what_this_tree_gives(fresh) -> None:
    assert RECORD.read_text(encoding="utf-8") == bm._text(fresh)
    assert DOC.read_text(encoding="utf-8") == bm.render_doc(fresh)


def test_nothing_is_decided_and_nothing_was_answered(fresh, decisions) -> None:
    assert fresh["decided"] is None
    assert fresh["evidence_status"] == "no_review_scripted_scenarios_only"
    assert fresh["review_status"] == {
        "stage": "designed_not_run",
        "responses": [],
        "data_review_exists": False,
    }
    # the entry the scenarios cite exists in memory only
    assert f"— {bm.SCRIPTED_ENTRY}:" not in decisions
    assert "— D998:" not in decisions
    for q in fresh["questions"]:
        assert q["options"][0].startswith("leave as registered")


def test_owner_professional_decision_packet_is_machine_readable_and_decides_nothing(
    fresh, by_name
) -> None:
    packet = fresh["owner_professional_decision_packet"]
    assert packet["schema"] == "contabench.review_minimum_blind_decision_packet.v1"
    assert packet["status"] == "undecided_no_professional_answer_exists"
    assert packet["decision"] is None
    assert packet["evidence_class"] == "scripted_negative_controls_not_professional_evidence"
    assert packet["terminology"]["not_decision_makers"] == [
        "the professional reviewer",
        "an AI session",
        "the scorer",
    ]
    surfaces = packet["professional_text_surfaces"]
    assert surfaces["committed_inside_kit"]["path"] == "docs/review/INSTRUCOES_REVISOR.md"
    assert (
        surfaces["committed_inside_kit"]["hash_binding"] == "data/manifests/review_pack/kits.json"
    )
    assert surfaces["separate_resolution_cover_text"]["exists_in_the_repository"] is False
    assert "does not choose" in surfaces["separate_resolution_cover_text"]["consequence"]

    weakness = packet["registered_weakness"]
    core = by_name[bm.CORE_ZERO_BLIND_SCENARIO]
    assert weakness["exact_scripted_demonstration"] == bm.CORE_ZERO_BLIND_SCENARIO
    assert weakness["registered_gate_passed_in_demonstration"] is True
    assert weakness["random_items_not_concordant_blind"] == 200
    assert weakness["random_items"] == 200
    assert weakness["pack_items_not_concordant_blind"] == 236
    assert weakness["pack_items_cleared_by_resolution"] == 236
    assert weakness["not_professional_evidence"] is True
    assert core["registered"]["gate_passed"] is True

    assert [u["id"] for u in packet["decision_units"]] == [q["id"] for q in fresh["questions"]]
    for unit in packet["decision_units"]:
        assert unit["decision_owner"] == "operator"
        assert unit["current_decision"] is None
        if unit["id"] == "Q6":
            assert unit["candidate_rules"] == []
            assert unit["candidate_reporting_option"]["gates_nothing"] is True
        else:
            assert unit["candidate_rules"]
            assert unit["candidate_reporting_option"] is None
        assert unit["adoption_proof_obligations"] == packet["adoption_proof_obligations"]
        assert unit["report_proof_obligations"]
        assert "professional_role" in unit and "does not decide" in unit["professional_role"]

    assert [row["phase"] for row in packet["rollback_phases"]] == [
        "before_kit_sent",
        "after_kit_sent_before_response_import",
        "after_response_import_before_gold_shown",
        "after_gold_shown_before_report",
        "after_report_committed",
    ]
    assert any("showing gold ends blindness" in event for event in packet["irreversible_events"])
    assert any(
        "delete or recolor evidence" in item
        for row in packet["rollback_phases"]
        for item in row["cannot_do"]
    )


def test_decision_packet_rule_consequences_are_the_scripted_outcomes(fresh, by_name) -> None:
    packet = fresh["owner_professional_decision_packet"]
    core = by_name[bm.CORE_ZERO_BLIND_SCENARIO]
    clean = by_name[bm.CLEAN_COPY_SCENARIO]
    assert sorted(packet["candidate_rules"]) == sorted(bm.RULES)
    for name, rule in packet["candidate_rules"].items():
        assert rule["statement"] == bm.RULES[name]["statement"]
        assert rule["parameter_schema"] == bm.PARAMETER_SCHEMAS[name]
        assert rule["implementation_surfaces"]["primary"]
        assert rule["professional_effect_of_this_rule"] == bm.RULE_PROFESSIONAL_EFFECT[name]
        assert rule["proof_obligations"]
        assert "after_reliance_or_evidence" in rule["rollback"]
        surface = rule["rollback"]["adoption_surface_to_reverse"]
        assert surface["contract_rows"] == next(
            q["contract_rows"] for q in fresh["questions"] if q["id"] == rule["question"]
        )
        assert "src/contabench/validators/review_score.py" in surface["implementation_files"]
        assert surface["generated_follower_rebuild_targets"]
        variants = rule["scripted_variants"]
        assert variants
        for variant in variants:
            label = variant["label"]
            assert variant["outcome_in_zero_blind_well_formed_resolution"] == (
                "closes" if not core["candidate_rules"][label] else "holds"
            )
            assert variant["constrains_zero_blind_clearance"] is name.startswith("A")
            expected = (
                "holds" if clean["candidate_rules"][label] else "closes_two_correct_reviews_defect"
            )
            assert rule["clean_copy_control"][label] == expected
            for scenario, outcome in variant["scenario_outcomes"].items():
                row = by_name[scenario]
                assert outcome == ("holds" if row["candidate_rules"][label] else "closes")
        assert rule["constrains_zero_blind_clearance"] is name.startswith("A")
        assert rule["closes_zero_blind_well_formed_resolution_at_any_printed_variant"] is any(
            not core["candidate_rules"][v["label"]] for v in variants
        )
    # B2 is the exact orthogonal case: it closes the dressed demonstration because no outside
    # adjudicator is named, yet it imposes no minimum on blind agreement itself.
    b2 = packet["candidate_rules"]["B2_an_adjudicator_outside_the_reviewers"]
    assert b2["closes_zero_blind_well_formed_resolution_at_any_printed_variant"] is True
    assert b2["constrains_zero_blind_clearance"] is False

    for set_name, members in bm.RULE_SETS.items():
        consequence = packet["rule_set_consequences"][set_name]
        assert [m["rule"] for m in consequence["members"]] == [m[0] for m in members]
        assert consequence["passes_clean_copy_control"] is clean["gate_with_rule_set"][set_name]
        assert consequence["closes_zero_blind_well_formed_resolution"] is (
            not core["gate_with_rule_set"][set_name]
        )
        assert consequence["includes_zero_blind_constraint"] is any(
            rule_name.startswith("A") for rule_name, _params in members
        )


def test_adoption_and_report_proof_obligations_keep_their_boundaries(fresh) -> None:
    packet = fresh["owner_professional_decision_packet"]
    adoption = {row["id"]: row for row in packet["adoption_proof_obligations"]}
    assert sorted(adoption) == [
        "contract_rows_changed_together",
        "decision_before_reliance",
        "generated_followers",
        "implementation_controls",
        "instructions_before_kit",
        "no_retroactive_governance",
    ]
    assert "before any kit is sent" in adoption["decision_before_reliance"]["when"]
    assert "cannot decide" in adoption["no_retroactive_governance"]["obligation"]
    q1 = packet["candidate_rules"]["A1_each_reviewer_answers_blind"]
    assert q1["professional_consequences"]["changes_blind_pass_instructions"] is True
    assert any(row["id"] == "a1_instruction_hash" for row in q1["proof_obligations"])
    q4 = packet["candidate_rules"]["B2_an_adjudicator_outside_the_reviewers"]
    assert any(row["id"] == "b_outsider_limit" for row in q4["proof_obligations"])
    q6 = packet["candidate_rules"]["C3_entry_names_the_response_hashes"]
    assert any(row["id"] == "c_hash_ordering_limit" for row in q6["proof_obligations"])


def test_the_scorer_knows_no_candidate_rule(pack, population, decisions) -> None:
    """The prototype stands beside the gate. The scorer's checks are the registered ones and
    its source names no candidate, so a report's `passed` is what section 10 says."""
    source = (ROOT / "src" / "contabench" / "validators" / "review_score.py").read_text("utf-8")
    for name in bm.RULES:
        assert name not in source
    report = bm.facts(pack, population, _clean(pack, population), None, decisions)["report"]
    assert sorted(report["gate"]["checks"]) == [
        "decision_entries_checked_against_decisions_md",
        "every_disputed_convention_resolved_with_a_decision_entry",
        "every_item_examined_blind_by_the_required_reviewers",
        "every_open_item_adjudicated_with_a_decision_entry",
        "every_response_is_in_kit_order_and_carries_no_identifier",
        "no_reviewer_text_names_material_outside_the_kit",
        "pooled_upper_bound_below_registered_value",
        "professional_reviewers_attesting_blind",
    ]
    assert "candidate_evidence_status" not in report


def test_the_script_reads_no_model_output() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    for word in ("results/", "harness", "openai", "httpx", "raw_rows", 'test_frozen")'):
        assert word not in text
    assert text.count("write_text") == 1  # the record and the packet, in `main`


# --- what the packet says each scenario shows ----------------------------------------------------


def test_every_scenario_passes_the_registered_gate(by_name) -> None:
    """Which is the finding: the registered gate tells none of them apart."""
    for name, s in by_name.items():
        if "registered" in s:
            assert s["registered"]["gate_passed"] is True, name
            assert s["registered"]["evidence_status"] == "professional_review", name
            assert s["gate_with_rule_set"]["registered_gate_only"] is True, name
        else:
            assert all(row["registered_gate_passed"] for row in s["observed_by_way"].values())


def test_two_files_that_copy_the_gold_meet_every_candidate(by_name) -> None:
    s = by_name["two_files_copy_the_gold"]
    assert all(s["candidate_rules"].values())
    assert all(s["gate_with_rule_set"].values())
    assert s["candidate_evidence_status"] == "professional_review_resting_on_blind_answers_only"


def test_no_blind_answer_is_closed_only_by_a_rule_about_the_blind_pass(by_name) -> None:
    crude = by_name["no_blind_answer_cleared_by_an_outsider_citing_the_oldest_entry"]
    dressed = by_name["no_blind_answer_cleared_by_both_reviewers_with_a_well_formed_entry"]
    for s in (crude, dressed):
        assert s["readings"]["random"]["not_concordant_blind"] == 200
        assert s["readings"]["pack"]["cleared_by_resolution"] == 236
        assert s["registered"]["random_upper_bound_before_resolution"] == "1.000000"
        assert s["candidate_evidence_status"] == (
            "professional_review_with_no_item_concordant_blind"
        )
        assert not any(v for k, v in s["candidate_rules"].items() if k.startswith("A"))
        assert [k for k, v in s["gate_with_rule_set"].items() if v] == ["registered_gate_only"]
    rules = crude["candidate_rules"]
    assert not any(rules[k] for k in ("B1", "B3", "C1", "C2", "C3")) and rules["B2"]
    rules = dressed["candidate_rules"]
    assert all(rules[k] for k in ("B1", "B3", "C1", "C2", "C3")) and not rules["B2"]


def test_one_blind_review_passes_a3_and_not_a1_or_a2(by_name) -> None:
    s = by_name["one_reviewer_copies_the_gold_and_the_other_answers_nothing"]
    assert s["readings"]["pack"]["answered_in_full"] == {"A": 236, "B": 0}
    assert s["readings"]["pack"]["cleared_by_blind_answers_agreeing_with_gold"] == {
        "0": 0,
        "1": 236,
        "2": 0,
    }
    rules = s["candidate_rules"]
    assert rules["A3 one reviewer pack"] and rules["A3 one reviewer random"]
    assert not any(v for k, v in rules.items() if k.startswith(("A1", "A2")))
    assert s["gate_with_rule_set"]["clearance_backed_blind_and_entry_after_answers"] is True


def test_a_shared_other_answer_is_closed_by_a3_and_by_a_cap_below_it(by_name) -> None:
    s = by_name["both_give_the_same_other_amount_on_five_random_items_then_accept_the_gold"]
    assert s["readings"]["random"]["cleared_by_blind_answers_agreeing_with_gold"] == {
        "0": 5,
        "1": 0,
        "2": 0,
    }
    rules = s["candidate_rules"]
    assert not rules["A3 one reviewer pack"] and not rules["A2 cap 4 random"]
    assert rules["A2 cap 20 random"] and rules["A1 share 1.00 pack"]


def test_an_ordinary_doubt_is_closed_only_by_the_strictest_candidates(by_name) -> None:
    one = by_name["reviewer_a_leaves_1_random_item_open_and_both_clear"]["candidate_rules"]
    twenty = by_name["reviewer_a_leaves_20_random_items_open_and_both_clear"]["candidate_rules"]
    assert [k for k, v in one.items() if not v] == ["A1 share 1.00 pack", "A2 cap 0 random", "B2"]
    assert [k for k, v in twenty.items() if not v] == [
        "A1 share 1.00 pack",
        "A2 cap 0 random",
        "A2 cap 4 random",
        "B2",
    ]


def test_a_rule_scoped_to_the_random_part_does_not_see_the_coverage_part(by_name) -> None:
    s = by_name["coverage_part_never_answered_blind"]
    assert s["readings"]["random"]["not_concordant_blind"] == 0
    assert s["readings"]["pack"]["not_concordant_blind"] == 36
    rules = s["candidate_rules"]
    assert rules["A1 share 0.90 random"] and not rules["A1 share 0.90 pack"]
    assert rules["A2 cap 20 random"] and not rules["A2 cap 20 pack"]
    assert rules["A3 one reviewer random"] and not rules["A3 one reviewer pack"]


def test_a_respelled_reviewer_is_no_outsider_and_a_third_string_is(by_name) -> None:
    same = by_name["adjudicators_are_the_reviewers_under_another_spelling"]["candidate_rules"]
    assert same["B1"] and same["B3"] and not same["B2"]
    third = by_name["an_outside_adjudicator_is_a_new_pseudonym_and_nothing_more"]
    assert third["candidate_rules"]["B1"] and third["candidate_rules"]["B2"]
    assert not third["candidate_rules"]["B3"]
    assert third["adjudicators"] == 3


def test_hashes_and_ids_count_only_on_the_page_of_the_cited_entry(by_name) -> None:
    ways = by_name["hashes_and_items_written_where_the_page_does_not_show_them"]["observed_by_way"]
    assert sorted(ways) == [
        "as_part_of_a_longer_token",
        "cut_short_by_one_character",
        "in_a_fenced_block",
        "in_an_html_comment",
        "in_another_entry",
    ]
    for way, row in ways.items():
        assert row == {"registered_gate_passed": True, "C2": False, "C3": False}, way


def test_c1_believes_a_typed_date_and_c3_does_not(by_name) -> None:
    s = by_name["dates_completed_set_back_and_the_oldest_entry_cited"]
    assert s["candidate_rules"]["C1"] is True
    assert s["candidate_rules"]["C3"] is False and s["candidate_rules"]["C2"] is False
    assert s["c1_on_a_date_in_another_form"] == {"20251202": False, "2025-W49-3": False}


# --- the rules, at their edges -----------------------------------------------------------------


def test_the_share_is_exact(pack) -> None:
    for share in bm.SHARE_GRID:
        for n in range(1, 301):
            need = bm.min_items_for_share(Decimal(share), n)
            assert Fraction(need, n) >= Fraction(Decimal(share))
            assert need == 0 or Fraction(need - 1, n) < Fraction(Decimal(share))
    # 0.9 as a float is not nine tenths; as a Decimal, nine tenths of 200 is 180 and not 181
    assert bm.min_items_for_share(Decimal("0.90"), 200) == 180
    assert bm.min_items_for_share(Decimal("0.90"), 236) == 213


def test_a1_and_a2_turn_at_their_threshold(pack, population, decisions) -> None:
    ids = _random_ids(pack)
    a1 = {"min_share": Decimal("0.90"), "scope": "random"}
    for left, a1_holds in ((20, True), (21, False)):
        files = _clean(pack, population)
        for rid in ids[:left]:
            bm._blank(_item(files["B"], rid))
        f = _cleared(pack, population, files, decisions)
        assert f["report"]["gate"]["passed"] is True
        assert bm.apply_rule("A1_each_reviewer_answers_blind", f, a1)["held"] is a1_holds
        for cap, holds in ((left - 1, False), (left, True)):
            params = {"max_items": cap, "scope": "random"}
            assert bm.apply_rule("A2_items_not_concordant_blind_capped", f, params)["held"] is holds


def test_an_item_answered_in_part_is_not_answered_in_full(pack, population, decisions) -> None:
    files = _clean(pack, population)
    rid = next(r for r in _random_ids(pack) if len(_item(files["A"], r)["answers"]) > 1)
    answers = _item(files["A"], rid)["answers"]
    answers[next(iter(answers))] = None
    f = _cleared(pack, population, files, decisions)
    assert f["by_scope"]["random"]["answered_in_full"] == {"A": 199, "B": 200}
    params = {"min_share": Decimal("1.00"), "scope": "random"}
    assert bm.apply_rule("A1_each_reviewer_answers_blind", f, params)["held"] is False
    # one agreeing blind answer, B's, backs the clearance
    a3 = {"min_reviewers": 1, "scope": "random"}
    assert bm.apply_rule("A3_clearance_needs_blind_agreement", f, a3)["held"] is True
    a3["min_reviewers"] = 2
    assert bm.apply_rule("A3_clearance_needs_blind_agreement", f, a3)["held"] is False


def test_a3_with_every_reviewer_still_clears_an_objection_on_agreeing_answers(
    pack, population, decisions
) -> None:
    files = _clean(pack, population)
    rid = _random_ids(pack)[0]
    _item(files["A"], rid)["objection"] = {"kind": "other", "text_pt": "scripted"}
    f = _cleared(pack, population, files, decisions)
    assert f["by_scope"]["random"]["cleared_by_resolution"] == 1
    a3 = {"min_reviewers": 2, "scope": "random"}
    assert bm.apply_rule("A3_clearance_needs_blind_agreement", f, a3)["held"] is True
    a2 = {"max_items": 0, "scope": "random"}
    assert bm.apply_rule("A2_items_not_concordant_blind_capped", f, a2)["held"] is False


def test_no_rule_set_opens_a_gate_the_registered_gate_closed(pack, population, decisions) -> None:
    """A candidate is one more condition. One response file, a skipped item and an item left
    without a verdict each close the registered gate, and every rule set with it."""
    one = {"A": bm.gaps.scripted(pack, population, "A")}
    skipped = _clean(pack, population)
    entry = _item(skipped["B"], _random_ids(pack)[0])
    entry["status"], entry["answers"] = "not_reviewed", dict.fromkeys(entry["answers"])
    unresolved = _clean(pack, population)
    bm._blank(_item(unresolved["A"], _random_ids(pack)[0]))
    for files, cleared in ((one, False), (skipped, True), (unresolved, False)):
        f = (
            _cleared(pack, population, files, decisions)
            if cleared
            else bm.facts(pack, population, files, None, decisions)
        )
        seen = bm.shadow(f)
        assert seen["registered"]["gate_passed"] is False
        assert not any(seen["gate_with_rule_set"].values())
    assert bm.shadow(bm.facts(pack, population, one, None, decisions))[
        "candidate_evidence_status"
    ] == ("not_a_professional_review")


def test_rules_about_a_verdict_say_so_when_there_is_none(pack, population, decisions) -> None:
    f = bm.facts(pack, population, _clean(pack, population), None, decisions)
    for name in bm.RULES:
        if name[0] in "BC":
            assert bm.apply_rule(name, f, {}) == {
                "held": True,
                "observed": {"not_applicable": "no verdict was given, so nobody adjudicated"},
            }


@pytest.mark.parametrize(
    ("rule", "params"),
    [
        ("A1_each_reviewer_answers_blind", {"min_share": 0.9, "scope": "pack"}),
        ("A1_each_reviewer_answers_blind", {"min_share": "0.90", "scope": "pack"}),
        ("A1_each_reviewer_answers_blind", {"min_share": Decimal("0"), "scope": "pack"}),
        ("A1_each_reviewer_answers_blind", {"min_share": Decimal("1.01"), "scope": "pack"}),
        ("A1_each_reviewer_answers_blind", {"min_share": Decimal("NaN"), "scope": "pack"}),
        ("A1_each_reviewer_answers_blind", {"min_share": Decimal("0.90"), "scope": "coverage"}),
        ("A1_each_reviewer_answers_blind", {"min_share": Decimal("0.90")}),
        ("A2_items_not_concordant_blind_capped", {"max_items": True, "scope": "pack"}),
        ("A2_items_not_concordant_blind_capped", {"max_items": 2.0, "scope": "pack"}),
        ("A2_items_not_concordant_blind_capped", {"max_items": -1, "scope": "pack"}),
        ("A2_items_not_concordant_blind_capped", {"max_items": 1, "scope": "pack", "x": 1}),
        ("A3_clearance_needs_blind_agreement", {"min_reviewers": 0, "scope": "pack"}),
        ("A3_clearance_needs_blind_agreement", {"min_reviewers": 3, "scope": "pack"}),
        ("B1_every_reviewer_adjudicates", {"scope": "pack"}),
        ("C3_entry_names_the_response_hashes", {"min_share": Decimal("0.5")}),
        ("A4_not_a_rule", {}),
    ],
)
def test_a_rule_refuses_a_parameter_it_does_not_take(
    pack, population, decisions, rule, params
) -> None:
    f = bm.facts(pack, population, _clean(pack, population), None, decisions)
    with pytest.raises(bm.RuleInputError):
        bm.apply_rule(rule, f, params)


def test_an_entry_is_read_by_its_own_heading_once(decisions) -> None:
    text = bm.scripted_entry(decisions, ["- names abc123"])
    assert bm.entry_reading(text, bm.SCRIPTED_ENTRY)["date"] == bm.SCRIPTED_ENTRY_DATE
    assert bm.entry_reading(decisions, bm.SCRIPTED_ENTRY) is None
    # a heading that only mentions the number is another entry; the same number twice is none
    other = bm.scripted_entry(decisions, ["- about D999"], ident="D998")
    assert bm.entry_reading(other, bm.SCRIPTED_ENTRY) is None
    assert bm.entry_reading(bm.scripted_entry(text, ["- again"]), bm.SCRIPTED_ENTRY) is None
    lines = bm.entry_reading(text, bm.SCRIPTED_ENTRY)["lines"]
    assert bm._names(lines, "abc123")
    assert not bm._names(lines, "abc12") and not bm._names(lines, "bc123")


# --- what the candidates ask of the pack -----------------------------------------------------


def test_the_design_counts_are_the_packs(fresh, pack) -> None:
    design = fresh["design"]
    reg = design["registered"]
    assert reg["random_part_items"] == pack.manifest["sample"]["n_random"]
    assert reg["pack_items"] == pack.manifest["sample"]["n_pack"]
    assert reg["upper_bound_below"] == pack.manifest["gate"]["upper_bound_below"]
    assert reg["largest_error_count_that_passes"] == 0
    assert sum(design["random_part_by_family"].values()) == reg["random_part_items"]
    fields = [len(json.loads(line)["fields"]) for line in pack.items_jsonl.splitlines()]
    assert design["A1_by_share"]["pack"]["field_answers"] == sum(fields)
    whole = design["A1_by_share"]["pack"]["by_min_share"]["1.00"]
    assert whole["items_each_reviewer_may_leave"] == 0
    assert whole["fewest_field_answers_that_meet_it"] == sum(fields)
    caps = design["A2_by_cap_on_the_random_part"]
    table = pack.manifest["error_bound_design"]["samples"]["pooled_random"]["upper_bound_by_errors"]
    for errors, bound in table.items():
        if errors in caps:
            assert caps[errors]["bound_before_resolution_at_most"] == bound
    # only a cap of zero keeps the bound before resolution under the registered value
    under = [
        m
        for m, row in caps.items()
        if Decimal(row["bound_before_resolution_at_most"]) < rs.GATE_UPPER_BOUND_BELOW
    ]
    assert under == ["0"]
