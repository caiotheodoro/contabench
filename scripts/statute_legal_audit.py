#!/usr/bin/env python3
"""Recount the findings of the wave-5 legal and source audit (DECISIONS.md D116, ISSUES.md 32).

Reads the committed corpus, the committed Planalto archive, the rule registry and the engine,
generates `dev` and `val_cal` only, and writes data/manifests/statute_legal_audit.json. It never
generates `test_frozen`, calls no model and uses no network. Nothing here changes an excerpt, a
rule or a gold value: each block is a count, with the text it was compared with. The registry
wordings of finding L5 were narrowed by a later entry (DECISIONS.md D131); the block
`registry_against_excerpts` reads the registry as it is and every citation against its excerpts.

    statute_legal_audit.py            write the manifest
    statute_legal_audit.py --check    rebuild and compare; exit 1 on a difference
"""

from __future__ import annotations

import argparse
import json
import lzma
import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from citation_coverage import coverage_of_registry  # noqa: E402
from statute_text import dropped_notes, text_in_force  # noqa: E402

from contabench.generators.suite import generate_full_split  # noqa: E402
from contabench.rules.registry import DEFAULT_REGISTRY  # noqa: E402
from contabench.rules.statute_corpus import FAMILY_RULES  # noqa: E402
from contabench.rules.transition import evaluate_transition  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "statutes" / "corpus.json"
ARCHIVE = ROOT / "data" / "planalto_archive" / "corpus"
TIPI_ARCHIVE = ROOT / "data" / "planalto_archive" / "tipi"
OUT = ROOT / "data" / "manifests" / "statute_legal_audit.json"
SPLITS = ("dev", "val_cal")  # test_frozen is never generated here

# A line of an excerpt that is only an editorial note of the compiled page: no wording of the law.
_ENDED = re.compile(r"^Vigência encerrada$")
_REVOKED = re.compile(r"^\.?\(Revogad[oa] [^)]*\)(\s*\([^)]*\))*\.?$")
# In the page: the note "Vigência encerrada" as a link right after struck-through wording.
_ENDED_AFTER_STRUCK = re.compile(
    r"</strike>(?:\s|&nbsp;|<[^>]+>)*<a [^>]*>\s*Vig[êe]ncia encerrada", re.IGNORECASE
)
_BASE = {
    "operation_kind": "goods",
    "net_price_ex_tax_brl": "1000.00",
    "regime": "lucro_real",
    "legacy_icms_or_iss_rate": "0.18",
}


def _page(key: str) -> bytes:
    return lzma.decompress((ARCHIVE / f"{key}.htm.xz").read_bytes())


def _line_with(text: str, needle: str) -> str | None:
    return next((ln for ln in text.split("\n") if needle in ln), None)


def note_only_lines(corpus: dict) -> dict:
    """Lines of the excerpts that carry a note and no wording, and where they sit."""
    rows, ended_by_source = [], {}
    for rule, excerpts in corpus["excerpts"].items():
        for ex in excerpts:
            lines = [ln.strip() for ln in ex["text"].split("\n")]
            ended = [i for i, ln in enumerate(lines) if _ENDED.match(ln)]
            revoked = [i for i, ln in enumerate(lines) if _REVOKED.match(ln)]
            if not ended and not revoked:
                continue
            ended_by_source[ex["source"]] = ended_by_source.get(ex["source"], 0) + len(ended)
            rows.append(
                {
                    "rule_id": rule,
                    "locator": ex["locator"],
                    "vigencia_encerrada_lines": len(ended),
                    "revogado_only_lines": len(revoked),
                    # The wording in force printed right under a "Vigência encerrada" line.
                    "line_after_each_vigencia_encerrada": [
                        lines[i + 1] for i in ended if i + 1 < len(lines)
                    ],
                    "families_shown": sorted(f for f, r in FAMILY_RULES.items() if rule in r),
                }
            )
    in_page = {
        src: len(_ENDED_AFTER_STRUCK.findall(_page(src).decode("cp1252", errors="replace")))
        for src in sorted(ended_by_source)
    }
    return {
        "what": (
            "The compiled page prints a struck-through wording (for instance of Medida "
            "Provisória 1.159/2023, which lapsed) followed by a linked note such as 'Vigência "
            "encerrada' or '(Revogado pela ...)'. Since DECISIONS.md D130 the builder leaves "
            "out a paragraph whose wording is struck and whose remainder is only that note "
            "(`dropped_by_the_builder`). `excerpts` lists the note-only lines the excerpts "
            "still carry: each is a note with no struck wording on its own line of the page, "
            "which the rule does not touch."
        ),
        "excerpts": rows,
        "vigencia_encerrada_lines_by_source": dict(sorted(ended_by_source.items())),
        "archived_page_notes_right_after_struck_wording": in_page,
        "every_such_line_has_a_struck_origin_in_the_page": all(
            in_page[s] >= n for s, n in ended_by_source.items()
        ),
        "dropped_by_the_builder": dropped_by_the_builder(corpus),
    }


def dropped_by_the_builder(corpus: dict) -> dict:
    """What scripts/statute_text.py leaves out of each archived page, and of which excerpts.

    The lines are found by the markup (struck wording on the line, nothing but links left); the
    words of a note are not read to drop it. `distinct_notes` prints every dropped text so the
    reader can see that each is an editorial note.
    """
    pages = {f"corpus/{p.name[:-7]}": p for p in sorted(ARCHIVE.glob("*.htm.xz"))}
    pages |= {f"tipi/{p.name[:-7]}": p for p in sorted(TIPI_ARCHIVE.glob("*.htm.xz"))}
    by_page, distinct, bare_ended_followed = {}, {}, 0
    dropped_of = {}
    for key, path in pages.items():
        notes = dropped_notes(lzma.decompress(path.read_bytes()))
        by_page[key] = len(notes)
        dropped_of[key] = notes
        for note in notes:
            distinct[note["note"]] = distinct.get(note["note"], 0) + 1
            bare_ended_followed += bool(_ENDED.match(note["note"]) and note["next_line_kept"])
    return {
        "rule": (
            "a line of the page is left out when struck-through wording was removed from it "
            "and no letter or digit is left outside a link"
        ),
        "lines_by_archived_page": by_page,
        "lines": sum(by_page.values()),
        "distinct_notes": dict(sorted(distinct.items())),
        "vigencia_encerrada_alone_dropped_above_a_kept_line": bare_ended_followed,
        "note_only_lines_left_in_the_excerpts": sum(
            1
            for excerpts in corpus["excerpts"].values()
            for ex in excerpts
            for ln in ex["text"].split("\n")
            if _ENDED.match(ln.strip()) or _REVOKED.match(ln.strip())
        ),
    }


def _generated_counts() -> dict:
    out = {}
    for split in SPLITS:
        items, _ = generate_full_split(split)  # type: ignore[arg-type]
        zfm_is = export_is = personal = moved = uncited = 0
        for it in items:
            f = it.facts
            if "selective_tax_category" not in f:
                continue
            selective = f.get("selective_tax_category", "none") != "none"
            zfm_is += bool(f.get("is_zfm_protected_ipi")) and selective
            export_is += bool(f.get("is_export")) and selective
            if it.as_of.year > 2026 or not f.get("is_personal_consumption"):
                continue
            personal += 1
            other, _ = evaluate_transition(
                {**f, "is_personal_consumption": False}, it.as_of, it.rate_schedule
            )
            if other["recoverable_credit_brl"] != it.ground_truth["recoverable_credit_brl"]:
                moved += 1
                cited = {s.rule_id for s in it.proof_dag}
                uncited += "LC214_ART57_PERSONAL_CONSUMPTION" not in cited
        out[split] = {
            "items_zfm_ipi_with_selective_category": zfm_is,
            "items_export_with_selective_category": export_is,
            "items_personal_consumption_through_2026": personal,
            "of_those_gold_credit_moves_with_the_flag": moved,
            "of_those_no_proof_step_cites_a_rule_for_the_denial": uncited,
        }
    return out


def engine_against_text(corpus: dict) -> dict:
    """Engine behaviours on fact combinations, beside the committed wording on the same point."""
    ec132 = text_in_force(_page("ec132"))
    in_corpus = "\n".join(e["text"] for ex in corpus["excerpts"].values() for e in ex)
    zfm, _ = evaluate_transition(
        {
            **_BASE,
            "legacy_ipi_rate": "0.0975",
            "is_zfm_protected_ipi": True,
            "selective_tax_category": "sugary_beverage",
        },
        date(2033, 6, 15),
    )
    exp, _ = evaluate_transition(
        {**_BASE, "is_export": True, "selective_tax_category": "mineral_extraction"},
        date(2030, 6, 15),
    )
    not_cumulative = "não incidirá de forma cumulativa com o imposto previsto no art. 153, VIII"
    extraction = "na extração, o imposto será cobrado independentemente da destinação"
    rule57 = DEFAULT_REGISTRY.get("LC214_ART57_PERSONAL_CONSUMPTION")
    return {
        "ipi_and_imposto_seletivo_together_2033": {
            "engine": {"legacy_ipi_brl": zfm["legacy_ipi_brl"], "is_brl": zfm["is_brl"]},
            "both_charged": Decimal(zfm["legacy_ipi_brl"]) > 0 and Decimal(zfm["is_brl"]) > 0,
            "wording": _line_with(ec132, not_cumulative),
            "wording_is_in_corpus": not_cumulative in in_corpus,
            "note": "In 2027-2032 with ICMS due the engine refuses this pair; with no ICMS "
            "(2033 on) it charges both.",
        },
        "imposto_seletivo_on_exported_extraction": {
            "engine": {"is_brl": exp["is_brl"], "regime_era": exp["regime_era"]},
            "wording": _line_with(ec132, extraction),
            "wording_is_in_archived_ec132": extraction in ec132,
            "wording_is_in_corpus": extraction in in_corpus,
            "note": "`mineral_extraction` is a category of the default RateSchedule; the export "
            "branch returns zero for every tax before the category is read.",
        },
        "personal_consumption_before_art57_is_in_force": {
            "rule_valid_from": rule57.valid_from.isoformat(),
            "note": "Through 2026 the engine also gives no legacy credit when "
            "`is_personal_consumption` is true, and adds no proof step for it.",
        },
        "generated_items": _generated_counts(),
    }


def registry_against_excerpts(corpus: dict) -> dict:
    """Registry wording against the excerpt printed under the rule (finding L5).

    The three wordings D116 recorded are read again here, so the block says what they are now;
    `citation_coverage` reads every citation of the registry against the locators of its
    excerpts (scripts/citation_coverage.py says what that does and does not check).
    """
    adct128 = "\n".join(e["text"] for e in corpus["excerpts"]["EC132_ADCT128_STEPDOWN_2029_2032"])
    adct129 = "\n".join(e["text"] for e in corpus["excerpts"]["EC132_2033_FULL_DUAL_VAT"])
    r128 = DEFAULT_REGISTRY.get("EC132_ADCT128_STEPDOWN_2029_2032")
    r2033 = DEFAULT_REGISTRY.get("EC132_2033_FULL_DUAL_VAT")
    red = DEFAULT_REGISTRY.get("LC214_REDUCED_RATES_ANNEXES")
    cover = coverage_of_registry(DEFAULT_REGISTRY.all_rules(), corpus, FAMILY_RULES)
    families_with_annexes = sorted(
        fam
        for fam, extras in corpus["family_extras"].items()
        if any("Anexo" in e["locator"] for e in extras)
    )
    return {
        "EC132_ADCT128_STEPDOWN_2029_2032": {
            "summary": r128.summary,
            "summary_names_ibs": "IBS" in r128.summary,
            "excerpt_names_ibs_or_art_156A": "156-A" in adct128 or "IBS" in adct128,
            "note": "The 2029-2032 IBS factor is a declared convention (CONTRACTS.md §3) and "
            "no excerpt states it; the summary of this rule is held to what ADCT art. 128 says.",
        },
        "EC132_2033_FULL_DUAL_VAT": {
            "citation": r2033.citation,
            "citation_names_a_law_without_an_article": bool(
                cover["EC132_2033_FULL_DUAL_VAT"]["uncovered"]
            ),
            "summary": r2033.summary,
            "summary_names_ibs_or_cbs": "IBS" in r2033.summary or "CBS" in r2033.summary,
            "excerpt_names_ibs_or_cbs": "IBS" in adct129 or "CBS" in adct129,
            "note": "Still open: in a T6 or T7 item dated 2033 or later the step that carries "
            "this citation outputs the CBS and IBS amounts, and the excerpt states the "
            "extinction of ICMS and ISS only. The step is in rules/transition.py.",
        },
        "LC214_REDUCED_RATES_ANNEXES": {
            "citation": red.citation,
            "citation_names_an_annex": "Anexo" in red.citation,
            "articles_in_corpus": [
                e["locator"] for e in corpus["excerpts"]["LC214_REDUCED_RATES_ANNEXES"]
            ],
            "cited_and_not_in_corpus": cover["LC214_REDUCED_RATES_ANNEXES"]["uncovered"],
            "families_whose_context_prints_annexes": families_with_annexes,
            "families_whose_context_prints_the_rule": sorted(
                fam for fam, rules in FAMILY_RULES.items() if "LC214_REDUCED_RATES_ANNEXES" in rules
            ),
        },
        "citation_coverage": {
            "rules_read": len(cover),
            "rules_citing_text_no_excerpt_of_their_context_holds": {
                rid: row["uncovered"] for rid, row in cover.items() if row["uncovered"]
            },
            "rules_citing_text_only_another_rule_of_the_context_holds": {
                rid: row["in_context_only"] for rid, row in cover.items() if row["in_context_only"]
            },
            "citation_parts_not_read": {
                rid: row["not_read"] for rid, row in cover.items() if row["not_read"]
            },
            "per_rule": cover,
        },
    }


def constants_against_excerpts(corpus: dict) -> dict:
    """Transition figures the engine fixes, each beside the phrase of the excerpt that states it."""

    def has(rule: str, phrase: str) -> bool:
        return any(phrase in e["text"] for e in corpus["excerpts"][rule])

    checks = {
        "2026 IBS 0,1% estadual": ("LC214_ART348_2026_TEST_WAIVER", "alíquota estadual de 0,1%"),
        "2026 CBS 0,9%": ("LC214_ART348_2026_TEST_WAIVER", "alíquota de 0,9%"),
        "2026 dispensa do recolhimento": (
            "LC214_ART348_2026_TEST_WAIVER",
            "Fica dispensado o recolhimento do IBS e da CBS",
        ),
        "2027-2028 IBS 0,05% + 0,05%": (
            "LC214_2027_CBS_FULL_PIS_EXTINCT",
            "alíquota estadual de 0,05% (cinco centésimos por cento) e à alíquota municipal de 0,05%",
        ),
        "2027-2028 CBS menos 0,1 p.p.": (
            "LC214_2027_CBS_FULL_PIS_EXTINCT",
            "reduzida em 0,1 (um décimo) ponto percentual",
        ),
        "2029 9/10": ("EC132_ADCT128_STEPDOWN_2029_2032", "I - 9/10 (nove décimos), em 2029"),
        "2030 8/10": ("EC132_ADCT128_STEPDOWN_2029_2032", "II - 8/10 (oito décimos), em 2030"),
        "2031 7/10": ("EC132_ADCT128_STEPDOWN_2029_2032", "III - 7/10 (sete décimos), em 2031"),
        "2032 6/10": ("EC132_ADCT128_STEPDOWN_2029_2032", "IV - 6/10 (seis décimos), em 2032"),
        "2033 extinção ICMS/ISS": ("EC132_2033_FULL_DUAL_VAT", "Ficam extintos, a partir de 2033"),
        "IS na base do ICMS a partir de 2027": (
            "LC87_ART13_IS_IN_ICMS_BASE_2027",
            "a partir de 1º de janeiro de 2027, o valor correspondente ao Imposto Seletivo",
        ),
        "ICMS fora da base do IS até 2032": (
            "LC87_ART13_IS_IN_ICMS_BASE_2027",
            "Até 31 de dezembro de 2032, não integra a base de cálculo do Imposto Seletivo",
        ),
        "ICMS/ISS/PIS/COFINS fora da base do IBS/CBS 2026-2032": (
            "LC214_ART12_POR_FORA",
            "de 1º de janeiro de 2026 a 31 de dezembro de 2032",
        ),
        "IPI fora da base do IBS/CBS": (
            "LC214_ART12_POR_FORA",
            "II - o montante do Imposto sobre Produtos Industrializados (IPI)",
        ),
        "PIS 1,65%": ("LEI10637_10833_PIS_COFINS_NC", "alíquota de 1,65%"),
        "COFINS 7,6%": ("LEI10637_10833_PIS_COFINS_NC", "alíquota de 7,6%"),
        "ICMS fora da base de PIS/COFINS": (
            "STF_TEMA69_ICMS_EX_PIS_COFINS",
            "relativas ao valor do ICMS que tenha incidido sobre a operação",
        ),
    }
    found = {name: has(rule, phrase) for name, (rule, phrase) in checks.items()}
    return {"phrase_found_in_the_rule_excerpt": found, "all_found": all(found.values())}


def build() -> dict:
    corpus = json.loads(CORPUS.read_text("utf-8"))
    return {
        "generated": list(SPLITS),
        "not_generated": ["test_frozen"],
        "calls_no_model": True,
        "changes_no_excerpt_rule_or_gold": True,
        "note_only_lines": note_only_lines(corpus),
        "engine_against_text": engine_against_text(corpus),
        "registry_against_excerpts": registry_against_excerpts(corpus),
        "constants_against_excerpts": constants_against_excerpts(corpus),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text("utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale; run scripts/statute_legal_audit.py")
            return 1
        print(f"{OUT.relative_to(ROOT)} is current")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
