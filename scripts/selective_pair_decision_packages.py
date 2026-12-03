#!/usr/bin/env python3
"""Two engine pairs of the legal audit, probed and priced under every policy (DECISIONS.md D128).

`ISSUES.md` issue 32 leaves two findings of `docs/STATUTE_LEGAL_AUDIT.md` to the operator:

- **L2.** A good with `is_zfm_protected_ipi` true, an IPI rate and a selective category: from
  2027 the engine refuses the pair while ICMS is charged and charges IPI and the Imposto
  Seletivo together when no ICMS is charged.
- **L3.** An export in the `mineral_extraction` category: the export branch returns zero for
  every tax before the category is read.

This script decides neither. It calls the tree's `evaluate_transition` as it is and builds every
other policy from calls of that same function on changed facts, so a policy cannot drift from
the engine and no arithmetic is written here. It generates `dev` and `val_cal` only, never
`test_frozen`, calls no model and uses no network. Every wording it prints is read from a page
under `data/planalto_archive/` or from `data/statutes/corpus.json`; none is typed.

    selective_pair_decision_packages.py            compare the manifest and the packet block
    selective_pair_decision_packages.py --write    write both
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import lzma
import re
import sys
from collections import Counter
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from statute_text import text_in_force  # noqa: E402

from contabench.generators.suite import generate_full_split  # noqa: E402
from contabench.rules.tables import NCM_CLIFF_TABLE  # noqa: E402
from contabench.rules.transition import (  # noqa: E402
    evaluate_transition,
    transition_component_violations,
)
from contabench.schema import (  # noqa: E402
    OFFICIAL_BASELINE_SCHEDULE,
    TRANSITION_COMPONENT_FIELDS,
    RateSchedule,
    q_brl,
)

OUT = ROOT / "data" / "manifests" / "selective_pair_decision_packages.json"
DOC = ROOT / "docs" / "SELECTIVE_PAIRS_OPERATOR_PACKET.md"
CORPUS = ROOT / "data" / "statutes" / "corpus.json"
ARCHIVE = ROOT / "data" / "planalto_archive" / "corpus"
SRC = ROOT / "src" / "contabench"
BEGIN = "<!-- BEGIN GENERATED: selective-pair-packages -->"
END = "<!-- END GENERATED: selective-pair-packages -->"
DECISION = "DECISIONS.md D128"
SPLITS = ("dev", "val_cal")  # `test_frozen` is never built here (DECISIONS.md D058)
TRANSITION_FAMILIES = ("T6_transition_calc", "T7_temporal_trajectories")
YEARS = tuple(range(2025, 2034))
EXTRACTION = "mineral_extraction"
ZERO = Decimal("0.00")

# The facts of the probes. Values the tree already uses: the T6 IPI rate and the T6 ICMS rate
# (`generators/suite.py`), and the base of `scripts/statute_legal_audit.py`.
PROBE_FACTS: dict[str, Any] = {
    "operation_kind": "goods",
    "net_price_ex_tax_brl": "1000.00",
    "regime": "lucro_real",
    "legacy_icms_or_iss_rate": "0.18",
}
T6_IPI_RATE = "0.0975"
ICMS_RATES = ("0.18", "0.00")
SHOWN = (
    "legacy_icms_iss_brl",
    "legacy_ipi_brl",
    "is_brl",
    "cbs_cash_brl",
    "ibs_cash_brl",
    "net_cash_payable_brl",
    "total_invoice_brl",
)

# ---- the committed wording ----------------------------------------------------------------------

# Each row: a page of the archive, the line a block starts at and what the block is about. The
# start is a prefix used to find the line; the text printed is the page's.
EVIDENCE: tuple[dict[str, str], ...] = (
    {
        "id": "CF_ART153_PAR6",
        "page": "ec132",
        "starts": "§ 6º O imposto previsto no inciso VIII do caput deste artigo:",
        "about": "L2, L3",
    },
    {"id": "ADCT_ART126", "page": "ec132", "starts": "Art. 126. A partir de 2027:", "about": "L2"},
    {"id": "ADCT_ART92B", "page": "ec132", "starts": "Art. 92-B.", "about": "L2"},
    {"id": "LC214_ART412", "page": "lc214", "starts": "Art. 412.", "about": "L3"},
    {"id": "LC214_ART413", "page": "lc214", "starts": "Art. 413.", "about": "L3"},
    {"id": "LC214_ART414", "page": "lc214", "starts": "Art. 414.", "about": "L3"},
    {"id": "LC214_ART422", "page": "lc214", "starts": "Art. 422.", "about": "L3"},
    {"id": "LC214_ART424", "page": "lc214", "starts": "Art. 424.", "about": "L3"},
    {"id": "LC214_ART426", "page": "lc214", "starts": "Art. 426.", "about": "L3"},
    {"id": "LC214_ART441", "page": "lc214", "starts": "Art. 441.", "about": "L2"},
    {"id": "LC214_ART454", "page": "lc214", "starts": "Art. 454.", "about": "L2"},
    {"id": "LC214_ART455", "page": "lc214", "starts": "Art. 455.", "about": "L2"},
)
# Lines of those blocks the packet quotes in full, by a phrase that finds them.
QUOTED: dict[str, tuple[str, str]] = {
    "ipi_not_cumulative_with_is": (
        "ADCT_ART126",
        "não incidirá de forma cumulativa com o imposto previsto no art. 153, VIII",
    ),
    "ipi_zero_except_zfm": ("ADCT_ART126", "terá suas alíquotas reduzidas a zero, exceto"),
    "is_same_taxable_event_as_other_taxes": (
        "CF_ART153_PAR6",
        "poderá ter o mesmo fato gerador e base de cálculo de outros tributos",
    ),
    "is_not_on_exports": ("CF_ART153_PAR6", "não incidirá sobre as exportações"),
    "is_on_extraction_whatever_destination": (
        "CF_ART153_PAR6",
        "na extração, o imposto será cobrado independentemente da destinação",
    ),
    "lc214_export_non_incidence_vetoed": ("LC214_ART413", "I - (VETADO)"),
    "taxable_event_is_the_extraction": ("LC214_ART412", "da extração de bem mineral"),
    "base_is_a_reference_value": ("LC214_ART414", "extração de bem mineral"),
    "ceiling_for_extracted_minerals": ("LC214_ART422", "bens minerais extraídos"),
    "taxpayer_is_the_extractor": ("LC214_ART424", "o produtor-extrativista"),
    "trading_company_supply": ("LC214_ART426", "com o fim específico de exportação"),
    "zfm_regime_leaves_out": ("LC214_ART441", "Não estão contemplados"),
    "zfm_positive_ipi_rate": ("LC214_ART455", "que possuam alíquota positiva de IPI"),
}
_NEXT_BLOCK = re.compile(r'^"?(Art\. \d|CAPÍTULO|TÍTULO|LIVRO|Seção|Subseção)')


def _bare(line: str) -> str:
    """A line without the quotation marks and the "(NR)" an amending act wraps around it."""
    return line.strip().strip('"“”').removesuffix('" (NR)').removesuffix("” (NR)").strip()


def _block(lines: list[str], starts: str) -> list[str]:
    """The lines from the first one that starts with `starts` to the next article or heading."""
    first = next(i for i, ln in enumerate(lines) if _bare(ln).startswith(starts))
    out = [_bare(lines[first])]
    for ln in lines[first + 1 :]:
        if _NEXT_BLOCK.match(ln.strip()) or set(ln.strip()) <= {"."}:
            break
        out.append(_bare(ln))
    return out


def evidence() -> dict[str, Any]:
    """Every wording the packet rests on, read from the archive, and where the corpus has it."""
    corpus = json.loads(CORPUS.read_text("utf-8"))
    printed: dict[str, list[str]] = {}
    for rule, excerpts in corpus["excerpts"].items():
        for ex in excerpts:
            for ln in ex["text"].split("\n"):
                printed.setdefault(ln.strip(), []).append(rule)
    pages: dict[str, dict[str, Any]] = {}
    for key in sorted({e["page"] for e in EVIDENCE}):
        packed = (ARCHIVE / f"{key}.htm.xz").read_bytes()
        pages[key] = {
            "file": f"data/planalto_archive/corpus/{key}.htm.xz",
            "sha256_of_the_file": hashlib.sha256(packed).hexdigest(),
            "lines": text_in_force(lzma.decompress(packed)).split("\n"),
        }
    blocks: dict[str, Any] = {}
    for row in EVIDENCE:
        lines = _block(pages[row["page"]]["lines"], row["starts"])
        in_corpus = [ln for ln in lines if ln in printed]
        blocks[row["id"]] = {
            "about": row["about"],
            "page": pages[row["page"]]["file"],
            "lines": lines,
            "lines_in_the_block": len(lines),
            "lines_printed_in_a_corpus_excerpt": len(in_corpus),
            "corpus_rules_that_print_a_line": sorted({r for ln in in_corpus for r in printed[ln]}),
        }
    quoted: dict[str, Any] = {}
    for name, (block_id, phrase) in QUOTED.items():
        line = next(ln for ln in blocks[block_id]["lines"] if phrase in ln)
        quoted[name] = {
            "block": block_id,
            "line": line,
            "printed_in_a_corpus_excerpt": line in printed,
            "corpus_rules": sorted(set(printed.get(line, []))),
        }
    return {
        "pages": {k: {f: v[f] for f in ("file", "sha256_of_the_file")} for k, v in pages.items()},
        "blocks": blocks,
        "quoted_lines": quoted,
    }


# ---- the policies -------------------------------------------------------------------------------

Outcome = dict[str, Any]
Policy = Callable[[dict[str, Any], date, RateSchedule], Outcome]


def tree(facts: dict[str, Any], as_of: date, schedule: RateSchedule) -> Outcome:
    """The engine as it is. A refusal is an outcome, not an error of the probe."""
    try:
        answer, steps = evaluate_transition(facts, as_of, schedule)
    except ValueError as exc:
        return {"status": "refused", "reason": str(exc)}
    return {"status": "priced", "answer": answer, "rule_ids": [s.rule_id for s in steps]}


def _is_rate(facts: dict[str, Any], as_of: date, schedule: RateSchedule) -> Decimal:
    if as_of.year < 2027:
        return ZERO
    return schedule.selective_tax_rates.get(str(facts.get("selective_tax_category", "none")), ZERO)


def is_l2_pair(facts: dict[str, Any], as_of: date, schedule: RateSchedule) -> bool:
    """IPI kept for a Zona Franca good and an Imposto Seletivo rate, on one operation."""
    return (
        not facts.get("is_export", False)
        and facts.get("operation_kind") == "goods"
        and bool(facts.get("is_zfm_protected_ipi", False))
        and Decimal(str(facts.get("legacy_ipi_rate", "0"))) > 0
        and _is_rate(facts, as_of, schedule) > 0
    )


def is_l3_pair(facts: dict[str, Any], as_of: date, schedule: RateSchedule) -> bool:
    """An export in the extraction category in a year the Imposto Seletivo is charged."""
    return (
        bool(facts.get("is_export", False))
        and facts.get("selective_tax_category") == EXTRACTION
        and _is_rate(facts, as_of, schedule) > 0
    )


def _refuse(pair: Callable[..., bool], reason: str) -> Policy:
    def policy(facts: dict[str, Any], as_of: date, schedule: RateSchedule) -> Outcome:
        if pair(facts, as_of, schedule):
            return {"status": "refused", "reason": reason}
        return tree(facts, as_of, schedule)

    return policy


def _l2_is_only(facts: dict[str, Any], as_of: date, schedule: RateSchedule) -> Outcome:
    if is_l2_pair(facts, as_of, schedule):
        return tree({**facts, "legacy_ipi_rate": "0.00"}, as_of, schedule)
    return tree(facts, as_of, schedule)


def _l2_ipi_only(facts: dict[str, Any], as_of: date, schedule: RateSchedule) -> Outcome:
    if is_l2_pair(facts, as_of, schedule):
        return tree({**facts, "selective_tax_category": "none"}, as_of, schedule)
    return tree(facts, as_of, schedule)


def _l3_charge(facts: dict[str, Any], as_of: date, schedule: RateSchedule) -> Outcome:
    """The export as the tree prices it, plus the Imposto Seletivo the tree computes at home.

    The amount is `is_brl` of the same sale with `is_export` false and no ICMS, IPI or credit:
    the engine's own figure, on the sale value. Art. 414, III, "b" names a reference value at
    the extraction, which no item carries; the sale value stands in for it here.
    """
    exported = tree(facts, as_of, schedule)
    if not is_l3_pair(facts, as_of, schedule) or exported["status"] != "priced":
        return exported
    home = tree(
        {
            "operation_kind": facts["operation_kind"],
            "net_price_ex_tax_brl": facts["net_price_ex_tax_brl"],
            "legacy_icms_or_iss_rate": "0.00",
            "selective_tax_category": EXTRACTION,
        },
        as_of,
        schedule,
    )
    is_brl = Decimal(home["answer"]["is_brl"])
    answer = dict(exported["answer"])
    for key in ("is_brl", "is_highlighted_brl", "highlighted_tax_brl", "net_cash_payable_brl"):
        answer[key] = str(is_brl)
    answer["total_invoice_brl"] = str(q_brl(Decimal(answer["total_invoice_brl"]) + is_brl))
    return {
        "status": "priced",
        "answer": answer,
        "rule_ids": [*exported["rule_ids"], "LC214_ART409_IMPOSTO_SELETIVO"],
    }


L2_POLICIES: dict[str, dict[str, Any]] = {
    "tree": {
        "means": "the engine as it is: the pair is refused while ICMS is charged and both taxes "
        "are charged when no ICMS is",
        "run": tree,
        "is_the_tree": True,
        "edits_engine": False,
        "needs": [
            "a decision entry that keeps the behaviour and says on which reading of ADCT art. "
            "126, III, 'b' both taxes are charged",
            "no code, no manifest",
        ],
    },
    "out_of_scope": {
        "means": "the engine as it is, and a declared convention: the pair is outside the "
        "benchmark, no generator emits it, and what the engine returns for it is not gold",
        "run": tree,
        "is_the_tree": False,
        "edits_engine": False,
        "needs": [
            "a decision entry and one bullet under 'Conventions That Are Not Law' in "
            "CONTRACTS.md section 3",
            "the reach checks of tests/test_selective_pair_decision_packages.py kept as the "
            "guard that no generator emits the pair",
            "no engine fingerprint, RFB receipt or gold hash moves",
        ],
    },
    "refuse_pair": {
        "means": "the pair is refused in every year from 2027, with or without ICMS",
        "run": _refuse(
            is_l2_pair, "IPI together with Imposto Seletivo (ZFM goods, from 2027) is not modelled"
        ),
        "is_the_tree": False,
        "edits_engine": True,
        "needs": [
            "rules/transition.py: the existing refusal no longer waits for ICMS",
            "the RFB receipt path of AGENTS.md rule 11 and make manifests (engine fingerprint)",
            "tests/test_is_in_icms_base.py and the L2 block of scripts/statute_legal_audit.py "
            "follow the new refusal",
        ],
    },
    "is_only": {
        "means": "on the pair the Imposto Seletivo is charged and IPI is not",
        "run": _l2_is_only,
        "is_the_tree": False,
        "edits_engine": True,
        "needs": [
            "a cited text that says which of the two taxes yields; none in the corpus does",
            "rules/transition.py: IPI zero on the pair, and the 2027-2032 refusal removed",
            "the RFB receipt path of AGENTS.md rule 11 and make manifests (engine fingerprint)",
            "tests/test_is_in_icms_base.py, tests/test_rate_consistency.py and the L2 block of "
            "scripts/statute_legal_audit.py follow",
        ],
    },
    "ipi_only": {
        "means": "on the pair IPI is charged and the Imposto Seletivo is not",
        "run": _l2_ipi_only,
        "is_the_tree": False,
        "edits_engine": True,
        "needs": [
            "a cited text that says which of the two taxes yields; none in the corpus does",
            "rules/transition.py: no Imposto Seletivo on the pair, and the 2027-2032 refusal "
            "removed",
            "the RFB receipt path of AGENTS.md rule 11 and make manifests (engine fingerprint)",
            "tests/test_is_in_icms_base.py, tests/test_rate_consistency.py and the L2 block of "
            "scripts/statute_legal_audit.py follow",
        ],
    },
}
L3_POLICIES: dict[str, dict[str, Any]] = {
    "tree": {
        "means": "the engine as it is: an export pays nothing, whatever its category",
        "run": tree,
        "is_the_tree": True,
        "edits_engine": False,
        "needs": [
            "a decision entry that keeps the behaviour and says why art. 153 § 6º, VII does "
            "not reach the modelled sale",
            "no code, no manifest",
        ],
    },
    "out_of_scope": {
        "means": "the engine as it is, and a declared convention: an export in the extraction "
        "category is outside the benchmark and what the engine returns for it is not gold",
        "run": tree,
        "is_the_tree": False,
        "edits_engine": False,
        "needs": [
            "a decision entry and one bullet under 'Conventions That Are Not Law' in "
            "CONTRACTS.md section 3",
            "the reach checks of tests/test_selective_pair_decision_packages.py kept as the "
            "guard that no generator emits the pair or the category",
            "no engine fingerprint, RFB receipt or gold hash moves",
        ],
    },
    "refuse_pair": {
        "means": "an export in the extraction category is refused from 2027",
        "run": _refuse(
            is_l3_pair, "Imposto Seletivo on an exported extraction (from 2027) is not modelled"
        ),
        "is_the_tree": False,
        "edits_engine": True,
        "needs": [
            "rules/transition.py: the export branch reads the category before it returns",
            "the RFB receipt path of AGENTS.md rule 11 and make manifests (engine fingerprint)",
            "the L3 block of scripts/statute_legal_audit.py follows",
        ],
    },
    "charge_on_sale_value": {
        "means": "the export pays the Imposto Seletivo of the same sale at home and no other "
        "tax; the sale value stands in for the reference value of art. 414, III, 'b'",
        "run": _l3_charge,
        "is_the_tree": False,
        "edits_engine": True,
        "needs": [
            "CF art. 153 § 6º and LC 214/2025 arts. 412 and 413 excerpted by "
            "scripts/build_statute_corpus.py, which needs the raw caches, and cited by the "
            "export step; the corpus has none of them",
            "rules/transition.py: the export branch charges the tax; "
            "transition_component_violations no longer holds every component at zero on an "
            "export; CONTRACTS.md wherever it words the export as zero",
            "the RFB receipt path of AGENTS.md rule 11 and make manifests (engine fingerprint)",
            "the T7 null-flip invariant (an export is 0.00 at every date) reworded for the "
            "category, and tests/test_transition_components.py with it",
        ],
    },
}
PACKAGES: dict[str, dict[str, Any]] = {
    "L2": {"pair": is_l2_pair, "policies": L2_POLICIES},
    "L3": {"pair": is_l3_pair, "policies": L3_POLICIES},
}


def _show(outcome: Outcome, facts: dict[str, Any], as_of: date) -> dict[str, Any]:
    if outcome["status"] == "refused":
        return {"status": "refused"}
    answer = outcome["answer"]
    return {
        "status": "priced",
        **{k: answer[k] for k in SHOWN},
        "component_check_violations": transition_component_violations(answer, as_of, facts),
    }


# ---- probes on fixed facts ----------------------------------------------------------------------


def _l2_class(outcome: Outcome) -> str:
    if outcome["status"] == "refused":
        return "refused"
    a = outcome["answer"]
    ipi, is_ = Decimal(a["legacy_ipi_brl"]) > 0, Decimal(a["is_brl"]) > 0
    return {
        (True, True): "ipi_and_is_charged",
        (True, False): "ipi_only",
        (False, True): "is_only",
        (False, False): "neither",
    }[(ipi, is_)]


def l2_probe() -> dict[str, Any]:
    cats = [c for c, r in OFFICIAL_BASELINE_SCHEDULE.selective_tax_rates.items() if r > 0]
    grid: dict[str, dict[str, dict[str, int]]] = {}
    cells = 0
    for name, spec in L2_POLICIES.items():
        per_icms: dict[str, dict[str, int]] = {}
        for icms in ICMS_RATES:
            for year in YEARS:
                seen: Counter[str] = Counter()
                for cat in cats:
                    facts = {
                        **PROBE_FACTS,
                        "legacy_icms_or_iss_rate": icms,
                        "legacy_ipi_rate": T6_IPI_RATE,
                        "is_zfm_protected_ipi": True,
                        "selective_tax_category": cat,
                    }
                    seen[
                        _l2_class(spec["run"](facts, date(year, 6, 15), OFFICIAL_BASELINE_SCHEDULE))
                    ] += 1
                    cells += name == "tree"
                per_icms.setdefault(f"icms_{icms}", {})[str(year)] = _one(seen)
        grid[name] = per_icms  # type: ignore[assignment]
    examples = {}
    for label, icms, year in (
        ("2030_icms_charged", "0.18", 2030),
        ("2030_no_icms", "0.00", 2030),
        ("2033", "0.18", 2033),
    ):
        facts = {
            **PROBE_FACTS,
            "legacy_icms_or_iss_rate": icms,
            "legacy_ipi_rate": T6_IPI_RATE,
            "is_zfm_protected_ipi": True,
            "selective_tax_category": "sugary_beverage",
        }
        as_of = date(year, 6, 15)
        examples[label] = {
            "facts": facts,
            "as_of": as_of.isoformat(),
            "policies": {
                n: _show(s["run"](facts, as_of, OFFICIAL_BASELINE_SCHEDULE), facts, as_of)
                for n, s in L2_POLICIES.items()
            },
        }
    return {
        "categories_with_a_rate": cats,
        "ipi_rate": T6_IPI_RATE,
        "cells_per_policy": cells,
        "outcome_by_policy_icms_and_year": grid,
        "examples": examples,
    }


def _one(seen: Counter[str]) -> Any:
    """One outcome when every category gives the same, else the count of each."""
    return next(iter(seen)) if len(seen) == 1 else dict(sorted(seen.items()))


def l3_probe() -> dict[str, Any]:
    rates = OFFICIAL_BASELINE_SCHEDULE.selective_tax_rates
    by_year: dict[str, dict[str, Any]] = {}
    for name, spec in L3_POLICIES.items():
        row = {}
        for year in YEARS:
            facts = {**PROBE_FACTS, "is_export": True, "selective_tax_category": EXTRACTION}
            out = spec["run"](facts, date(year, 6, 15), OFFICIAL_BASELINE_SCHEDULE)
            row[str(year)] = "refused" if out["status"] == "refused" else out["answer"]["is_brl"]
        by_year[name] = row
    as_of = date(2030, 6, 15)
    exported = {**PROBE_FACTS, "is_export": True, "selective_tax_category": EXTRACTION}
    home = {**PROBE_FACTS, "selective_tax_category": EXTRACTION}
    other = {}
    for cat, rate in rates.items():
        if rate > 0 and cat != EXTRACTION:
            facts = {**PROBE_FACTS, "is_export": True, "selective_tax_category": cat}
            shown = {
                n: s["run"](facts, as_of, OFFICIAL_BASELINE_SCHEDULE)
                for n, s in L3_POLICIES.items()
            }
            other[cat] = {
                n: o["status"] + ":" + str(o.get("answer", {}).get("is_brl", ""))
                for n, o in shown.items()
            }
    ceiling = evidence()["quoted_lines"]["ceiling_for_extracted_minerals"]["line"]
    return {
        "is_brl_of_the_export_by_policy_and_year": by_year,
        "example_2030": {
            "facts": exported,
            "as_of": as_of.isoformat(),
            "policies": {
                n: _show(s["run"](exported, as_of, OFFICIAL_BASELINE_SCHEDULE), exported, as_of)
                for n, s in L3_POLICIES.items()
            },
            "the_same_sale_not_exported_tree": _show(
                tree(home, as_of, OFFICIAL_BASELINE_SCHEDULE), home, as_of
            ),
        },
        "exports_in_the_other_categories_2030": other,
        "schedule_rate": {
            "official_baseline_rate": str(rates[EXTRACTION]),
            "as_percent": str((rates[EXTRACTION] * 100).normalize()),
            "the_lc214_line_names_a_ceiling_of_that_percent": (
                f"percentual máximo de {str((rates[EXTRACTION] * 100).normalize()).replace('.', ',')}%"
                in ceiling
            ),
        },
    }


# ---- reach: who can hand the engine either pair -------------------------------------------------


def _literal(node: ast.expr) -> str:
    return repr(node.value) if isinstance(node, ast.Constant) else ast.unparse(node)


def reach_in_source() -> dict[str, Any]:
    """Every dict literal under `src/contabench` that sets one of the three facts, read as text.

    This says what a generator can emit on any split, `test_frozen` included, without building
    an item: a fact written as the literal `False` is false on every split.
    """
    rows = []
    extraction_literals: Counter[str] = Counter()
    for path in sorted(SRC.rglob("*.py")):
        tree_ = ast.parse(path.read_text("utf-8"))
        rel = path.relative_to(ROOT).as_posix()
        for node in ast.walk(tree_):
            if isinstance(node, ast.Constant) and node.value == EXTRACTION:
                extraction_literals[rel] += 1
            if not isinstance(node, ast.Dict):
                continue
            keys = {
                k.value: v
                for k, v in zip(node.keys, node.values, strict=True)
                if isinstance(k, ast.Constant)
            }
            if "selective_tax_category" not in keys and "is_zfm_protected_ipi" not in keys:
                continue
            rows.append(
                {
                    "file": rel,
                    "line": node.lineno,
                    "is_zfm_protected_ipi": _literal(keys["is_zfm_protected_ipi"])
                    if "is_zfm_protected_ipi" in keys
                    else "absent",
                    "is_export": _literal(keys["is_export"]) if "is_export" in keys else "absent",
                    "selective_tax_category": _literal(keys["selective_tax_category"])
                    if "selective_tax_category" in keys
                    else "absent",
                }
            )
    rows.sort(key=lambda r: (r["file"], r["line"]))
    zfm_never_true = all(r["is_zfm_protected_ipi"] in ("False", "absent") for r in rows)
    export_only_without_category = all(
        r["is_export"] in ("False", "absent") or r["selective_tax_category"] == "'none'"
        for r in rows
    )
    return {
        "dict_literals_that_set_a_fact_of_the_pairs": rows,
        "is_zfm_protected_ipi_is_false_or_absent_in_every_one": zfm_never_true,
        "is_export_can_be_true_only_where_the_category_is_none": export_only_without_category,
        "files_with_the_literal_mineral_extraction": dict(sorted(extraction_literals.items())),
        "ncm_profiles_by_selective_category": dict(
            sorted(Counter(p.selective_tax_category for p in NCM_CLIFF_TABLE.values()).items())
        ),
        "not_covered": "facts a model extracts for Arm 3 (`harness/api_runner.py::apply_rule_api`)"
        " go to the engine as written; a refusal there is the status `rule_api_error` and the "
        "answer is scored as empty",
    }


def _money(value: Decimal) -> str:
    return str(q_brl(value))


def reach_in_splits() -> dict[str, Any]:
    """Items of `dev` and `val_cal`: the pairs, every policy against gold, and derived variants."""
    out: dict[str, Any] = {}
    for split in SPLITS:
        items, _ = generate_full_split(split)  # type: ignore[arg-type]
        mine = [it for it in items if it.family in TRANSITION_FAMILIES]
        counts = {
            "items": len(items),
            "transition_items": len(mine),
            "l2_pair": 0,
            "l3_pair": 0,
            "zfm_flag_true": 0,
            "export_with_any_selective_category": 0,
            "category_mineral_extraction": 0,
            "t2_exports_whose_ncm_profile_has_a_selective_category": sum(
                1
                for it in items
                if it.family == "T2_fiscal_coding"
                and it.facts.get("is_export")
                and NCM_CLIFF_TABLE[it.facts["ncm"]].selective_tax_category != "none"
            ),
        }
        moved = {p: {n: 0 for n in spec["policies"]} for p, spec in PACKAGES.items()}
        for it in mine:
            f, sched = it.facts, it.rate_schedule
            counts["l2_pair"] += is_l2_pair(f, it.as_of, sched)
            counts["l3_pair"] += is_l3_pair(f, it.as_of, sched)
            counts["zfm_flag_true"] += bool(f.get("is_zfm_protected_ipi"))
            counts["export_with_any_selective_category"] += bool(f.get("is_export")) and (
                f.get("selective_tax_category", "none") != "none"
            )
            counts["category_mineral_extraction"] += f.get("selective_tax_category") == EXTRACTION
            gold = {k: v for k, v in it.ground_truth.items() if k != "primary_tax_brl"}
            for package, spec in PACKAGES.items():
                for name, pol in spec["policies"].items():
                    got = pol["run"](f, it.as_of, sched)
                    moved[package][name] += got["status"] != "priced" or got["answer"] != gold
        out[split] = {
            **counts,
            "gold_answers_a_policy_would_move": moved,
            "derived": {"L2": _derived_l2(mine), "L3": _derived_l3(mine)},
        }
    return out


def _derived_l2(items: list[Any]) -> dict[str, Any]:
    """T6 goods items from 2027 with a selective category, with the flag and the T6 IPI rate set.

    Not items of a split and not gold: what the pair would be worth if a generator emitted it.
    """
    rows = []
    for it in items:
        f = it.facts
        if it.family != "T6_transition_calc" or f["operation_kind"] != "goods":
            continue
        variant = {**f, "is_zfm_protected_ipi": True, "legacy_ipi_rate": T6_IPI_RATE}
        if is_l2_pair(variant, it.as_of, it.rate_schedule):
            rows.append((variant, it.as_of, it.rate_schedule))
    return _derived(rows, L2_POLICIES, ("is_only", "ipi_only"))


def _derived_l3(items: list[Any]) -> dict[str, Any]:
    """T7 exported goods from 2027, with the extraction category set. Not items, not gold."""
    rows = []
    for it in items:
        f = it.facts
        if it.family != "T7_temporal_trajectories" or f["operation_kind"] != "goods":
            continue
        variant = {**f, "selective_tax_category": EXTRACTION}
        if is_l3_pair(variant, it.as_of, it.rate_schedule):
            rows.append((variant, it.as_of, it.rate_schedule))
    return _derived(rows, L3_POLICIES, ("tree", "charge_on_sale_value"))


def _derived(
    rows: list[tuple[dict[str, Any], date, RateSchedule]],
    policies: dict[str, dict[str, Any]],
    compared: tuple[str, str],
) -> dict[str, Any]:
    value = sum((Decimal(f["net_price_ex_tax_brl"]) for f, _, _ in rows), ZERO)
    per: dict[str, Any] = {}
    outs: dict[str, list[Outcome]] = {}
    for name, spec in policies.items():
        outs[name] = [spec["run"](f, d, s) for f, d, s in rows]
        priced = [o for o in outs[name] if o["status"] == "priced"]
        per[name] = {
            "priced": len(priced),
            "refused": len(outs[name]) - len(priced),
            "net_cash_payable_brl_of_the_priced": _money(
                sum((Decimal(o["answer"]["net_cash_payable_brl"]) for o in priced), ZERO)
            ),
        }
    a, b = compared
    both = [
        (x, y, Decimal(f["net_price_ex_tax_brl"]))
        for x, y, (f, _, _) in zip(outs[a], outs[b], rows, strict=True)
        if x["status"] == y["status"] == "priced"
    ]
    gap = sum(
        (
            abs(
                Decimal(x["answer"]["net_cash_payable_brl"])
                - Decimal(y["answer"]["net_cash_payable_brl"])
            )
            for x, y, _ in both
        ),
        ZERO,
    )
    base = sum((v for _, _, v in both), ZERO)
    return {
        "variants": len(rows),
        "by_year": dict(sorted(Counter(str(d.year) for _, d, _ in rows).items())),
        "net_price_brl": _money(value),
        "by_policy": per,
        "gap": {
            "between": list(compared),
            "variants_both_price": len(both),
            "sum_of_absolute_differences_in_net_cash_brl": _money(gap),
            "in_basis_points_of_their_net_price": (
                str((gap / base * 10000).quantize(Decimal("0.01"))) if base else None
            ),
        },
    }


# ---- observations beside the two findings -------------------------------------------------------


def side_observations() -> dict[str, Any]:
    as_of = date(2030, 6, 15)
    unknown = {**PROBE_FACTS, "selective_tax_category": "not_a_category"}
    got = tree(unknown, as_of, OFFICIAL_BASELINE_SCHEDULE)
    return {
        "unknown_category_is_priced_as_no_category": {
            "facts": unknown,
            "as_of": as_of.isoformat(),
            "status": got["status"],
            "is_brl": got.get("answer", {}).get("is_brl"),
            "note": "`RateSchedule.selective_tax_rates.get(category, 0)`: a category the "
            "schedule does not have is not refused. Dropping `mineral_extraction` from the "
            "schedule would therefore price an extraction as untaxed and refuse nothing.",
        },
        "component_fields_checked": list(TRANSITION_COMPONENT_FIELDS),
    }


# ---- build and render ---------------------------------------------------------------------------


def _options(policies: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {n: {k: v for k, v in spec.items() if k != "run"} for n, spec in policies.items()}


def build() -> dict[str, Any]:
    return {
        "decision": DECISION,
        "issue": 32,
        "generated": list(SPLITS),
        "not_generated": ["test_frozen"],
        "calls_no_model": True,
        "changes_no_engine_rule_or_gold": True,
        "decides_nothing": True,
        "evidence": evidence(),
        "options": {"L2": _options(L2_POLICIES), "L3": _options(L3_POLICIES)},
        "L2": l2_probe(),
        "L3": l3_probe(),
        "reach_in_source": reach_in_source(),
        "reach_in_splits": reach_in_splits(),
        "side_observations": side_observations(),
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=1) + "\n"


def _table(head: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out


def _cell(shown: dict[str, Any], key: str) -> str:
    return "refused" if shown["status"] == "refused" else shown[key]


def _example_table(policies: dict[str, Any]) -> list[str]:
    head = ["policy", *(k.removesuffix("_brl") for k in SHOWN), "component check"]
    rows = []
    for name, shown in policies.items():
        check = (
            "-"
            if shown["status"] == "refused"
            else ("holds" if not shown["component_check_violations"] else "fails")
        )
        rows.append([f"`{name}`", *(_cell(shown, k) for k in SHOWN), check])
    return _table(head, rows)


def render_block(m: dict[str, Any]) -> str:
    ev, l2, l3 = m["evidence"], m["L2"], m["L3"]
    out: list[str] = [BEGIN, ""]
    out += ["### The wording, as the archive has it", ""]
    out += [
        "Each line is read from the page named; `corpus` says whether an excerpt of "
        "`data/statutes/corpus.json` prints it, and so whether a statute-arm prompt can show it.",
        "",
    ]
    for name, q in ev["quoted_lines"].items():
        page = ev["blocks"][q["block"]]["page"]
        where = ", ".join(f"`{r}`" for r in q["corpus_rules"]) or "not in the corpus"
        out += [f"- **{name}** (`{q['block']}`, `{page}`; corpus: {where})", f"  > {q['line']}"]
    out += ["", "Blocks read, with the lines of each that a corpus excerpt prints:", ""]
    out += _table(
        ["block", "about", "lines", "printed in the corpus"],
        [
            [f"`{k}`", b["about"], b["lines_in_the_block"], b["lines_printed_in_a_corpus_excerpt"]]
            for k, b in ev["blocks"].items()
        ],
    )
    out += ["", "The full text of every block is in the manifest (`/evidence/blocks`).", ""]

    out += ["### L2: what each policy returns", ""]
    out += [
        f"A good with `is_zfm_protected_ipi` true, IPI at `{l2['ipi_rate']}` and each of the "
        f"{len(l2['categories_with_a_rate'])} categories of the official schedule that carry a "
        f"rate, at mid-year of every year from {YEARS[0]} to {YEARS[-1]}, with ICMS at each of "
        f"`{ICMS_RATES[0]}` and `{ICMS_RATES[1]}` ({l2['cells_per_policy']} cells per policy). "
        "A cell names the outcome every category gives.",
        "",
    ]
    for icms in ICMS_RATES:
        out += [f"ICMS `{icms}`:", ""]
        out += _table(
            ["policy", *(str(y) for y in YEARS)],
            [
                [f"`{n}`", *(_txt(g[f"icms_{icms}"][str(y)]) for y in YEARS)]
                for n, g in l2["outcome_by_policy_icms_and_year"].items()
            ],
        )
        out += [""]
    for label, ex in l2["examples"].items():
        f = ex["facts"]
        out += [
            f"Example `{label}`: `{f['selective_tax_category']}`, net price "
            f"`{f['net_price_ex_tax_brl']}`, ICMS `{f['legacy_icms_or_iss_rate']}`, as of "
            f"`{ex['as_of']}`.",
            "",
        ]
        out += _example_table(ex["policies"]) + [""]

    out += ["### L3: what each policy returns", ""]
    out += [
        "An exported good in `mineral_extraction`: the Imposto Seletivo of the export, by year.",
        "",
    ]
    out += _table(
        ["policy", *(str(y) for y in YEARS)],
        [
            [f"`{n}`", *(row[str(y)] for y in YEARS)]
            for n, row in l3["is_brl_of_the_export_by_policy_and_year"].items()
        ],
    )
    ex = l3["example_2030"]
    out += [
        "",
        f"Example, as of `{ex['as_of']}`, net price `{ex['facts']['net_price_ex_tax_brl']}`:",
        "",
    ]
    out += _example_table(
        {
            **ex["policies"],
            "the same sale not exported (tree)": ex["the_same_sale_not_exported_tree"],
        }
    )
    rate = l3["schedule_rate"]
    out += [
        "",
        f"The official schedule charges `{rate['official_baseline_rate']}` on the category. The "
        "line of LC 214/2025 art. 422 quoted above names that percentage as a ceiling: "
        f"`{str(rate['the_lc214_line_names_a_ceiling_of_that_percent']).lower()}`.",
        "",
        "Exports in the other categories, same date (`status:is_brl`); no policy of L3 touches them:",
        "",
    ]
    names = list(L3_POLICIES)
    out += _table(
        ["category", *(f"`{n}`" for n in names)],
        [
            [f"`{c}`", *(row[n] for n in names)]
            for c, row in l3["exports_in_the_other_categories_2030"].items()
        ],
    )

    src = m["reach_in_source"]
    out += ["", "### Reach: who can hand the engine either pair", ""]
    out += [
        "Dict literals under `src/contabench` that set a fact of the pairs, as written "
        "(this holds for every split, `test_frozen` included, and builds no item):",
        "",
    ]
    out += _table(
        ["file", "line", "is_zfm_protected_ipi", "is_export", "selective_tax_category"],
        [
            [
                f"`{r['file']}`",
                r["line"],
                f"`{r['is_zfm_protected_ipi']}`",
                f"`{r['is_export']}`",
                f"`{r['selective_tax_category']}`",
            ]
            for r in src["dict_literals_that_set_a_fact_of_the_pairs"]
        ],
    )
    out += [
        "",
        "- `is_zfm_protected_ipi` is `False` or absent in every one: "
        f"`{str(src['is_zfm_protected_ipi_is_false_or_absent_in_every_one']).lower()}`.",
        "- `is_export` can be true only where the category is `'none'`: "
        f"`{str(src['is_export_can_be_true_only_where_the_category_is_none']).lower()}`.",
        "- Files that hold the literal `mineral_extraction`: "
        + ", ".join(
            f"`{f}` ({n})" for f, n in src["files_with_the_literal_mineral_extraction"].items()
        )
        + ".",
        "- NCM profiles by selective category: "
        + ", ".join(f"`{c}` {n}" for c, n in src["ncm_profiles_by_selective_category"].items())
        + ".",
        f"- Not covered: {src['not_covered']}.",
        "",
        "Items of the two splits that are built here:",
        "",
    ]
    keys = [
        "items",
        "transition_items",
        "l2_pair",
        "l3_pair",
        "zfm_flag_true",
        "export_with_any_selective_category",
        "category_mineral_extraction",
        "t2_exports_whose_ncm_profile_has_a_selective_category",
    ]
    out += _table(
        ["count", *(f"`{s}`" for s in SPLITS)],
        [[k, *(m["reach_in_splits"][s][k] for s in SPLITS)] for k in keys],
    )
    out += ["", "Gold answers of T6 and T7 each policy would move (whole answer compared):", ""]
    out += _table(
        ["package", "policy", *(f"`{s}`" for s in SPLITS)],
        [
            [
                p,
                f"`{n}`",
                *(
                    m["reach_in_splits"][s]["gold_answers_a_policy_would_move"][p][n]
                    for s in SPLITS
                ),
            ]
            for p, spec in PACKAGES.items()
            for n in spec["policies"]
        ],
    )

    out += ["", "### What the pairs would be worth if a generator emitted them", ""]
    out += [
        "Variants derived in memory from items of the two splits: for L2, T6 goods from 2027 "
        f"with a selective category, the flag set and IPI at `{l2['ipi_rate']}`; for L3, T7 "
        "exported goods from 2027 with the category set to `mineral_extraction`. They are not "
        "items of any split and none is gold.",
        "",
    ]
    for package in PACKAGES:
        head = ["split", "variants", "by year", "net price"]
        pols = list(PACKAGES[package]["policies"])
        rows = []
        for s in SPLITS:
            d = m["reach_in_splits"][s]["derived"][package]
            rows.append(
                [
                    f"`{s}`",
                    d["variants"],
                    ", ".join(f"{y}: {n}" for y, n in d["by_year"].items()),
                    d["net_price_brl"],
                ]
            )
        out += [f"{package}:", ""] + _table(head, rows) + [""]
        out += _table(
            ["split", "policy", "priced", "refused", "net cash payable of the priced"],
            [
                [
                    f"`{s}`",
                    f"`{n}`",
                    m["reach_in_splits"][s]["derived"][package]["by_policy"][n]["priced"],
                    m["reach_in_splits"][s]["derived"][package]["by_policy"][n]["refused"],
                    m["reach_in_splits"][s]["derived"][package]["by_policy"][n][
                        "net_cash_payable_brl_of_the_priced"
                    ],
                ]
                for s in SPLITS
                for n in pols
            ],
        )
        out += [""]
        for s in SPLITS:
            g = m["reach_in_splits"][s]["derived"][package]["gap"]
            out += [
                f"- `{s}`: `{g['between'][0]}` against `{g['between'][1]}` on the "
                f"{g['variants_both_price']} variants both price: "
                f"{g['sum_of_absolute_differences_in_net_cash_brl']} BRL apart in net cash, "
                f"{g['in_basis_points_of_their_net_price']} basis points of their net price."
            ]
        out += [""]

    so = m["side_observations"]["unknown_category_is_priced_as_no_category"]
    out += [
        "### Beside the two findings",
        "",
        f"- A category the schedule does not have (`{so['facts']['selective_tax_category']}`, as "
        f"of `{so['as_of']}`) is `{so['status']}` with `is_brl` `{so['is_brl']}`. {so['note']}",
        "",
        END,
    ]
    return "\n".join(out)


def _txt(cell: Any) -> str:
    if isinstance(cell, str):
        return cell.replace("_", " ")
    return "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in cell.items())


def doc_with_block(doc: str, block: str) -> str:
    return doc[: doc.index(BEGIN)] + block + doc[doc.index(END) + len(END) :]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    report = build()
    text = render(report)
    doc = DOC.read_text("utf-8")
    new_doc = doc_with_block(doc, render_block(report))
    if args.write:
        OUT.write_text(text, encoding="utf-8")
        DOC.write_text(new_doc, encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)} and the block of {DOC.relative_to(ROOT)}")
        return 0
    stale = [
        str(p.relative_to(ROOT))
        for p, want in ((OUT, text), (DOC, new_doc))
        if not p.exists() or p.read_text("utf-8") != want
    ]
    if stale:
        print("stale: " + ", ".join(stale) + "; run make selective-pair-packages")
        return 1
    print(f"{OUT.relative_to(ROOT)} and the packet block are current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
