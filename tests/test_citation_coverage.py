"""A registry citation names only text printed in the context it heads (ISSUES.md 32 L5, D131).

The citation is what a proof step carries and what `oracle_context` prints above the excerpts of
a rule. These tests read every citation against the locators of the corpus. The references no
excerpt holds are pinned by name: a new one fails here, and so does a pinned one that is fixed
without this list being shortened.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from contabench.generators.suite import generate_full_split
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.statute_corpus import FAMILY_RULES, load_corpus, oracle_context

ROOT = Path(__file__).resolve().parents[1]
DIFF = ROOT / "data" / "manifests" / "l5_citation_gold_diff.json"


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


cc = _load("citation_coverage")

# Wordings as they were before D131, and what each named beyond its excerpts.
BEFORE_D119 = {
    "EC132_2033_FULL_DUAL_VAT": ("EC 132/2023 ADCT art. 129; LC 214/2025", 1),
    "LC214_REDUCED_RATES_ANNEXES": ("LC 214/2025 arts. 125–148 & Anexos I–XV", 20 + 15),
    "LC214_ART47_SPLIT_PAYMENT_CREDIT": ("LC 214/2025 art. 47 & arts. 31–35", 5),
}
NARROWED = {
    "EC132_2033_FULL_DUAL_VAT": "EC 132/2023 ADCT art. 129",
    "LC214_REDUCED_RATES_ANNEXES": "LC 214/2025 arts. 125–128",
    "LC214_ART47_SPLIT_PAYMENT_CREDIT": "LC 214/2025 art. 47 & art. 27",
}
# Open (issue 32): cited, and held by no excerpt of any context the rule is printed in. None is
# an EC 132 or LC 214 rule of the transition; D131 did not read the Simples or T2 rules.
STILL_UNCOVERED = {
    "LC123_ART18_PROP_RBT12": ["Res. CGSN 140/2018 art. 21"],
    "LC123_ART13A_SUBLIMITE_3600K": ["Res. CGSN 140/2018 art. 24"],
    "CGSN196_ANEXOS_2027": ["LC 214/2025 art. 519"],
    "EC87_2015_DIFAL": ["EC 87/2015 (no article)", "LC 190/2022 (no article)"],
}
# Held by another rule of every family context that prints the rule, not by the rule itself.
IN_CONTEXT_ONLY = {"LC214_ART409_IMPOSTO_SELETIVO": ["LC 214/2025 art. 12 §1"]}
# Parts of a citation that name no act the reader knows; not checked.
NOT_READ = {
    "STF_TEMA69_ICMS_EX_PIS_COFINS",
    "NT2025_002_CST_CCLASSTRIB",
    "RFB_EFD_CONTRIB_CST_PIS_COFINS",
    "LEI13097_BEBIDAS_FRIAS_PIS_COFINS",
    "NCM_RGI_SH",
}


def _cover(rule_id: str, citation: str | None = None) -> dict:
    corpus = load_corpus()
    return cc.coverage(
        rule_id,
        citation or DEFAULT_REGISTRY.get(rule_id).citation,
        corpus["excerpts"],
        FAMILY_RULES,
        corpus["family_extras"],
    )


def test_reader_expands_ranges_lists_paragraphs_and_annexes() -> None:
    read = cc.read_citation("LC 214/2025 arts. 125–127 & Anexos I–III; art. 12 § 1º, V")
    assert [cc._label(r) for r in read["references"]] == [
        "LC 214/2025 art. 125",
        "LC 214/2025 art. 126",
        "LC 214/2025 art. 127",
        "LC 214/2025 Anexo I",
        "LC 214/2025 Anexo II",
        "LC 214/2025 Anexo III",
        "LC 214/2025 art. 12 §1",
    ]
    read = cc.read_citation("LC 123/2006 art. 13-A & art. 19; Res. CGSN 140/2018 art. 24")
    assert [cc._label(r) for r in read["references"]] == [
        "LC 123/2006 art. 13-A",
        "LC 123/2006 art. 19",
        "Res. CGSN 140/2018 art. 24",
    ]
    read = cc.read_citation("EC 132/2023 ADCT art. 129; LC 214/2025")
    assert [cc._label(r) for r in read["references"]] == [
        "EC 132/2023 art. 129",
        "LC 214/2025 (no article)",
    ]
    # An act alone in parentheses is the origin of a wording; with an article it is a reference.
    read = cc.read_citation("LC 116/2003 art. 8º-A (LC 157/2016) (redação da LC 214/2025 art. 9)")
    assert [cc._label(r) for r in read["references"]] == ["LC 116/2003 art. 8-A"]
    assert [cc._label(r) for r in read["in_parentheses"]] == ["LC 214/2025 art. 9"]
    with pytest.raises(ValueError):
        cc.read_citation("LC 214/2025 arts. 148–125")


def test_locator_reader_keeps_the_paragraphs_an_excerpt_holds() -> None:
    loc = cc.read_locator("LC 214/2025, art. 47 (caput, §1, §2, §3, §9)")
    assert loc == {
        "acts": ["LC 214/2025"],
        "articles": {"47": ["caput", "§1", "§2", "§3", "§9"]},
        "annexes": [],
    }
    assert cc.read_locator("ADCT, art. 129 (redação da EC 132/2023)") == {
        "acts": ["EC 132/2023"],
        "articles": {"129": None},
        "annexes": [],
    }
    held = cc.coverage(
        "R",
        "LC 214/2025 art. 47 § 4º",
        {"R": [{"locator": "LC 214/2025, art. 47 (caput, §1, §2, §3, §9)"}]},
        {"F": ("R",)},
        {},
    )
    assert held["uncovered"] == ["LC 214/2025 art. 47 §4"]


@pytest.mark.parametrize("rule_id", sorted(BEFORE_D119))
def test_the_wordings_before_d119_named_text_no_excerpt_holds(rule_id: str) -> None:
    citation, n_uncovered = BEFORE_D119[rule_id]
    assert len(_cover(rule_id, citation)["uncovered"]) == n_uncovered


@pytest.mark.parametrize("rule_id", sorted(NARROWED))
def test_narrowed_citation_names_only_articles_excerpted_under_the_rule(rule_id: str) -> None:
    rule = DEFAULT_REGISTRY.get(rule_id)
    assert rule.citation == NARROWED[rule_id]
    row = _cover(rule_id)
    assert row["uncovered"] == [] and row["in_context_only"] == [] and row["not_read"] == []
    cited = row["held_by_an_excerpt_of_the_rule"] + row["held_in_part_by_an_excerpt_of_the_rule"]
    assert cited, rule_id
    # Nothing printed under the rule is left out of the citation either: one article per excerpt.
    excerpted = {
        f"{act} art. {art}"
        for loc in map(cc.read_locator, row["excerpt_locators"])
        for act in loc["acts"]
        for art in loc["articles"]
    }
    assert set(cited) == excerpted


def test_reduction_citation_names_no_annex_and_its_articles_state_each_reduction() -> None:
    rule = DEFAULT_REGISTRY.get("LC214_REDUCED_RATES_ANNEXES")
    assert "Anexo" not in rule.citation
    # T6 and T7 print the rule and no annex, so a citation of annexes points at nothing there.
    corpus = load_corpus()
    printing = [f for f, rules in FAMILY_RULES.items() if rule.rule_id in rules]
    assert any(f not in corpus["family_extras"] for f in printing)
    text = "\n".join(e["text"] for e in corpus["excerpts"][rule.rule_id])
    for phrase in (
        "Ficam reduzidas a zero as alíquotas do IBS e da CBS",
        "Ficam reduzidas em 30% (trinta por cento) as alíquotas do IBS e da CBS",
        "ficam reduzidas em 60% (sessenta por cento) as alíquotas do IBS e da CBS",
    ):
        assert phrase in text


def test_adct_128_and_129_summaries_say_nothing_their_excerpt_does_not_name() -> None:
    corpus = load_corpus()
    for rule_id in ("EC132_ADCT128_STEPDOWN_2029_2032", "EC132_2033_FULL_DUAL_VAT"):
        rule = DEFAULT_REGISTRY.get(rule_id)
        text = "\n".join(e["text"] for e in corpus["excerpts"][rule_id])
        for tax in ("IBS", "CBS", "Imposto Seletivo", "IS apply", "dual VAT", "ramp"):
            if tax in rule.summary:
                assert tax in text, (rule_id, tax)
    summary = DEFAULT_REGISTRY.get("EC132_ADCT128_STEPDOWN_2029_2032").summary
    text = "\n".join(e["text"] for e in corpus["excerpts"]["EC132_ADCT128_STEPDOWN_2029_2032"])
    for fraction, year in re.findall(r"(\d/10) \((\d{4})\)", summary):
        assert re.search(rf"{fraction} \([^)]*\), em {year}", text), (fraction, year)
    assert len(re.findall(r"\d/10 \(\d{4}\)", summary)) == 4


def test_every_citation_of_the_registry_is_read_and_the_open_ones_are_the_pinned_ones() -> None:
    corpus = load_corpus()
    cover = cc.coverage_of_registry(DEFAULT_REGISTRY.all_rules(), corpus, FAMILY_RULES)
    assert {r: row["uncovered"] for r, row in cover.items() if row["uncovered"]} == STILL_UNCOVERED
    assert {
        r: row["in_context_only"] for r, row in cover.items() if row["in_context_only"]
    } == IN_CONTEXT_ONLY
    assert {r for r, row in cover.items() if row["not_read"]} == NOT_READ
    for rule_id, row in cover.items():
        read = (
            row["held_by_an_excerpt_of_the_rule"]
            + row["held_in_part_by_an_excerpt_of_the_rule"]
            + row["in_context_only"]
            + row["uncovered"]
            + row["not_read"]
        )
        assert read, f"{rule_id}: nothing was read from {row['citation']!r}"
    # No EC 132 or LC 214 article or annex is cited without an excerpt, except the pinned one.
    for rule_id, row in cover.items():
        for ref in row["uncovered"]:
            if ref.startswith(("EC 132/2023", "LC 214/2025")):
                assert (rule_id, ref) == ("CGSN196_ANEXOS_2027", "LC 214/2025 art. 519")


@pytest.mark.parametrize("family", sorted(FAMILY_RULES))
def test_context_heading_cites_only_articles_printed_in_that_context(family: str) -> None:
    context = oracle_context(family)
    printed = [cc.read_locator(loc) for loc in re.findall(r"^-- (.+) --$", context, re.M)]
    headings = dict(re.findall(r"^### \[([A-Z0-9_]+)\] (.+)$", context, re.M))
    assert set(headings) == set(FAMILY_RULES[family])
    for rule_id, citation in headings.items():
        assert citation == DEFAULT_REGISTRY.get(rule_id).citation
        read = cc.read_citation(citation)
        for ref in [*read["references"], *read["in_parentheses"]]:
            held = any(
                ref["act"] in loc["acts"]
                and (
                    ref["kind"] == "act"
                    or (ref["kind"] == "annex" and ref["annex"] in loc["annexes"])
                    or (ref["kind"] == "article" and ref["article"] in loc["articles"])
                )
                for loc in printed
            )
            if not held:
                assert cc._label(ref) in STILL_UNCOVERED.get(rule_id, []), (family, rule_id, ref)


def test_proof_steps_carry_the_registry_citation() -> None:
    seen: set[str] = set()
    for split in ("dev", "val_cal"):  # test_frozen is never generated here
        items, _ = generate_full_split(split=split, n_per_family=40)
        for item in items:
            for step in item.proof_dag:
                assert step.citation == DEFAULT_REGISTRY.get(step.rule_id).citation
                seen.add(step.rule_id)
    assert set(NARROWED) <= seen


def test_recorded_diff_moved_citation_strings_and_nothing_a_scorer_or_prompt_reads() -> None:
    diff = json.loads(DIFF.read_text("utf-8"))
    assert diff["not_generated"] == ["test_frozen"]
    assert diff["task_ids_added_or_removed"] == []
    assert diff["items_whose_ground_truth_moved"] == 0
    assert diff["items_whose_prompt_moved"] == 0
    assert diff["items_whose_facts_moved"] == 0
    assert diff["items_whose_proof_moved_beyond_a_citation_string"] == 0
    assert set(diff["items_with_a_field_moved"]) == {"proof_dag", "statute_context"}
    moved = diff["registry_rows_moved"]
    assert set(moved) == {*NARROWED, "EC132_ADCT128_STEPDOWN_2029_2032"}
    for rule_id, citation in NARROWED.items():
        assert moved[rule_id]["citation"] == {"before": BEFORE_D119[rule_id][0], "after": citation}
    assert set(moved["EC132_ADCT128_STEPDOWN_2029_2032"]) == {"summary"}
    cited = {k.split("|")[0] for k in diff["proof_steps_whose_citation_moved_by_rule_split_family"]}
    assert cited == set(NARROWED)
    # The recorded "after" is this tree's registry.
    for rule_id, row in moved.items():
        rule = DEFAULT_REGISTRY.get(rule_id)
        for key, change in row.items():
            assert getattr(rule, key) == change["after"]
