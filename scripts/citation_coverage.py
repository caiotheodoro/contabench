#!/usr/bin/env python3
"""Does a registry citation name only text the corpus prints under the rule? (ISSUES.md 32, L5)

A citation is the string a proof step carries and the heading a statute-arm context prints above
the excerpts of a rule (`contabench.rules.statute_corpus.oracle_context`). This module reads a
citation into (act, article), (act, annex) and (act alone) references and compares each with the
locators of the excerpts in `data/statutes/corpus.json`. It reads locators, not wording: it says
whether the article a citation names is among the excerpts, not whether the excerpt says what
the rule does.

What it counts as covered, and what it does not check:

- an article is covered when an excerpt of the same rule has a locator that names the act and
  the article; when the locator lists the paragraphs it holds, a paragraph the citation names
  has to be in the list;
- an article cited without a paragraph is covered by an excerpt that holds part of the article
  (these are listed, not refused);
- an article no excerpt of the rule holds is `in_context_only` when, in every family context the
  rule is printed in, another rule printed there holds it; otherwise it is `uncovered`;
- an act cited with no article is `uncovered` unless an excerpt of the rule is of that act;
- an act named in parentheses with no article (the origin of a wording) is not checked;
- a part of a citation with no act this module knows (a court ruling, a technical note, a table)
  is listed under `not_read` and not checked.

Imported by scripts/statute_legal_audit.py and tests/test_citation_coverage.py. No network, no
model, no generated item.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence

ROMAN = (
    "I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX XXI XXII XXIII".split()
)
_KIND = {
    "LC": "LC",
    "EC": "EC",
    "Lei": "Lei",
    "Decreto": "Decreto",
    "Res. CGSN": "Res. CGSN",
    "Resolução CGSN": "Res. CGSN",
    "Res. Senado": "Res. Senado",
    "Resolução do Senado Federal": "Res. Senado",
    "Ato Conjunto RFB/CGIBS": "Ato Conjunto",
    "Ato Conjunto": "Ato Conjunto",
}
_ACT = re.compile(
    r"(?<![\w.])("
    + "|".join(re.escape(k) for k in sorted(_KIND, key=len, reverse=True))
    + r")\s+(?:n\s+)?(\d[\d.]*)/(\d{4})"
)
_NUM = r"\d+(?:-[A-Z]\b)?"
_ARTS = re.compile(rf"\barts?\.\s*({_NUM}(?:\s*(?:,|&|e|–)\s*{_NUM})*)")
_PARAS = re.compile(rf"\s*§§?\s*({_NUM}(?:\s*(?:,|&|e)\s*{_NUM})*)")
_ANNEX = re.compile(r"\bAnexos?\s+([IVX]+)\b(?:\s*(?:–|a)\s*([IVX]+)\b)?")
_PARTS = re.compile(r"\s*\(((?:caput|§\d+(?:-[A-Z])?)(?:,\s*(?:caput|§\d+(?:-[A-Z])?))*)\)")
_PAREN = re.compile(r"\(([^()]*)\)")


def _norm(text: str) -> str:
    return text.replace("º", "").replace("°", "").replace("\u00a0", " ")


def _act_name(match: re.Match[str]) -> str:
    return f"{_KIND[match.group(1)]} {match.group(2)}/{match.group(3)}"


def _expand_numbers(spec: str) -> list[str]:
    """`125–128` is every article from 125 to 128; `14, 17, 25 e 28` is four articles."""
    out: list[str] = []
    for piece in re.split(r"\s*(?:,|&|\be\b)\s*", spec):
        if "–" in piece:
            lo, hi = (p.strip() for p in piece.split("–"))
            if not (lo.isdigit() and hi.isdigit() and int(lo) <= int(hi)):
                raise ValueError(f"cannot read the article range {piece!r}")
            out.extend(str(n) for n in range(int(lo), int(hi) + 1))
        elif piece.strip():
            out.append(piece.strip())
    return out


def _expand_annexes(first: str, last: str | None) -> list[str]:
    if first not in ROMAN or (last is not None and last not in ROMAN):
        raise ValueError(f"cannot read the annex span {first!r} to {last!r}")
    if last is None:
        return [first]
    lo, hi = ROMAN.index(first), ROMAN.index(last)
    if lo > hi:
        raise ValueError(f"annex span {first}–{last} runs backwards")
    return ROMAN[lo : hi + 1]


def _read_part(part: str, inherited: str | None) -> tuple[list[dict], str | None]:
    """References of one `;`-separated part, in the order written; and the act to inherit."""
    events: list[tuple[int, str, re.Match[str]]] = []
    for kind, rx in (("act", _ACT), ("arts", _ARTS), ("annex", _ANNEX)):
        events.extend((m.start(), kind, m) for m in rx.finditer(part))
    events.sort(key=lambda ev: ev[0])
    refs: list[dict] = []
    act = inherited
    act_used = True
    for _, kind, m in events:
        if kind == "act":
            if not act_used and act is not None:
                refs.append({"act": act, "kind": "act"})
            act, act_used = _act_name(m), False
            continue
        if act is None:
            return [], inherited
        act_used = True
        if kind == "arts":
            articles = _expand_numbers(m.group(1))
            paras: list[str] = []
            pm = _PARAS.match(part, m.end())
            if pm and len(articles) == 1:
                paras = _expand_numbers(pm.group(1))
            for art in articles:
                refs.append({"act": act, "kind": "article", "article": art, "paragraphs": paras})
        else:
            for annex in _expand_annexes(m.group(1), m.group(2)):
                refs.append({"act": act, "kind": "annex", "annex": annex})
    if not act_used and act is not None:
        refs.append({"act": act, "kind": "act"})
    return refs, act


def read_citation(citation: str) -> dict:
    """References a citation makes: outside parentheses, inside them, and the parts not read."""
    text = _norm(citation)
    notes = _PAREN.findall(text)
    main = _PAREN.sub(" ", text)
    refs: list[dict] = []
    not_read: list[str] = []
    act: str | None = None
    for raw in main.split(";"):
        part = raw.strip()
        if not part:
            continue
        starts_bare = re.match(r"(?:arts?\.|Anexos?\b)", part) is not None
        got, new_act = _read_part(part, act if starts_bare else None)
        if not got:
            not_read.append(part)
            continue
        refs.extend(got)
        act = new_act
    note_refs: list[dict] = []
    for note in notes:
        for raw in note.split(";"):
            got, _ = _read_part(raw.strip(), None)
            # An act named alone in parentheses is where a wording came from, not a reference.
            note_refs.extend(r for r in got if r["kind"] != "act")
    return {"references": refs, "in_parentheses": note_refs, "not_read": not_read}


def read_locator(locator: str) -> dict:
    """Acts, articles (with the paragraphs listed, when listed) and annexes a locator names."""
    text = _norm(locator)
    acts = sorted({_act_name(m) for m in _ACT.finditer(text)})
    articles: dict[str, list[str] | None] = {}
    for m in _ARTS.finditer(text):
        numbers = _expand_numbers(m.group(1))
        pm = _PARTS.match(text, m.end())
        parts = [p.strip() for p in pm.group(1).split(",")] if pm and len(numbers) == 1 else None
        for number in numbers:
            articles[number] = parts
    annexes = sorted({m.group(1) for m in _ANNEX.finditer(text)}, key=ROMAN.index)
    return {"acts": acts, "articles": articles, "annexes": annexes}


def _holds(ref: Mapping, locators: Iterable[str]) -> str | None:
    """`whole`, `part` or None: how the locators hold what `ref` names."""
    best: str | None = None
    for locator in locators:
        loc = read_locator(locator)
        if ref["act"] not in loc["acts"]:
            continue
        if ref["kind"] == "act":
            return "part"
        if ref["kind"] == "annex":
            if ref["annex"] in loc["annexes"]:
                return "whole"
            continue
        if ref["article"] not in loc["articles"]:
            continue
        parts = loc["articles"][ref["article"]]
        if parts is None:
            return "whole"
        if all(f"§{p}" in parts for p in ref["paragraphs"]):
            best = "part"
    return best


def _label(ref: Mapping) -> str:
    if ref["kind"] == "act":
        return f"{ref['act']} (no article)"
    if ref["kind"] == "annex":
        return f"{ref['act']} Anexo {ref['annex']}"
    paras = "".join(f" §{p}" for p in ref["paragraphs"])
    return f"{ref['act']} art. {ref['article']}{paras}"


def coverage(
    rule_id: str,
    citation: str,
    excerpts: Mapping[str, Sequence[Mapping]],
    family_rules: Mapping[str, Sequence[str]],
    family_extras: Mapping[str, Sequence[Mapping]],
) -> dict:
    """Where each reference of `citation` is held, for the rule `rule_id`."""
    read = read_citation(citation)
    own = [e["locator"] for e in excerpts.get(rule_id, [])]
    families = [fam for fam, rules in family_rules.items() if rule_id in rules]

    def context(fam: str) -> list[str]:
        out = [e["locator"] for e in family_extras.get(fam, [])]
        for other in family_rules[fam]:
            if other != rule_id:
                out.extend(e["locator"] for e in excerpts.get(other, []))
        return out

    whole: list[str] = []
    part: list[str] = []
    in_context_only: list[str] = []
    uncovered: list[str] = []
    for ref in [*read["references"], *read["in_parentheses"]]:
        held = _holds(ref, own)
        if held == "whole":
            whole.append(_label(ref))
        elif held == "part":
            part.append(_label(ref))
        elif families and all(_holds(ref, context(fam)) for fam in families):
            in_context_only.append(_label(ref))
        else:
            uncovered.append(_label(ref))
    return {
        "citation": citation,
        "excerpt_locators": own,
        "held_by_an_excerpt_of_the_rule": whole,
        "held_in_part_by_an_excerpt_of_the_rule": part,
        "in_context_only": in_context_only,
        "uncovered": uncovered,
        "not_read": read["not_read"],
    }


def coverage_of_registry(
    rules: Iterable,
    corpus: Mapping,
    family_rules: Mapping[str, Sequence[str]],
) -> dict[str, dict]:
    return {
        r.rule_id: coverage(
            r.rule_id, r.citation, corpus["excerpts"], family_rules, corpus["family_extras"]
        )
        for r in rules
    }
