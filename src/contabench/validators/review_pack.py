"""Blinded professional-review pack: sample, randomised orders, coverage matrix, reviewer kits.

The pack answers one question: of the gold answers a model is scored against, what share is
wrong? Nobody outside the project has read the gold of the rules no government calculator
checks, so the answer has to come from tax professionals who work each item without seeing it.

What is built here, all of it a pure function of the tree and a seed:

- **Population.** The `dev` split at the size `data/manifests/gold_hashes.json` hashes, so the
  gold a reviewer is compared with is the gold the manifest binds. `test_frozen` is never
  generated.
- **Random part.** Items drawn at random within each family, the family's share of the sample
  equal to its share of the population (largest remainder). Only this part enters the error
  bound.
- **Coverage part.** Items added on purpose until every rule, year, subtask, difficulty and
  answer class a family has in the population is in the pack at least `MIN_PER_CELL` times.
  They are reviewed like the others and reported apart; a purposive item says nothing about a
  rate.
- **Blinding.** A pack item is the prompt a model is shown, the date and the names of the fields
  to answer. It carries no gold, proof, rule id, statute context, subtask, difficulty, cluster,
  control flag or task id. The key that maps a review id back is a separate file that is not
  sent.
- **Randomisation.** Selection and order come from SHA-256 over the seed and the task id, not
  from a generator whose stream could change between Python versions. Each reviewer gets a
  different order of the same items.

No function here reads a reviewer's answer; `review_score` does that.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from contabench.audit.provenance import (
    MANIFEST_N_PER_FAMILY,
    _canonical,
    _gold_view,
    hash_split,
)
from contabench.eval.loss import ACCURACY_TOLERANCE_BRL, TEMPORAL_COMPONENT_FIELDS
from contabench.generators.suite import (
    NFSE_DEFECT_CODES,
    SPLIT_SEEDS,
    TARGET_FIELDS,
    generate_full_split,
)
from contabench.rules.registry import DEFAULT_REGISTRY
from contabench.rules.statute_corpus import FAMILY_RULES
from contabench.schema import TaskInstance
from contabench.validators.error_bound import design_table, finite_population_report
from contabench.validators.review_packaging import (
    SUMS_NAME,
    archive_problems,
    deterministic_zip,
    directory_problems,
    sha256sums,
)
from contabench.validators.review_randomization import audit_orders

SCHEMA_VERSION = "1.0.0"
REPO_ROOT = Path(__file__).resolve().parents[3]
PACK_DIR = REPO_ROOT / "data" / "manifests" / "review_pack"
INSTRUCTIONS_PATH = REPO_ROOT / "docs" / "review" / "INSTRUCOES_REVISOR.md"

PACK_SPLIT = "dev"
PACK_SEED = 20261202
# The size Guard G-a names for the review (`CONTRACTS.md` section 7).
N_RANDOM = 200
MIN_PER_CELL = 2
# A field with more distinct gold values than this gets no per-value coverage cell.
MAX_VALUE_CELLS = 12
REVIEWER_SLOTS: tuple[str, ...] = ("A", "B")
# Guard G-a asks for an error rate under 2%. Read here as the one-sided upper bound, which is
# stricter than the point estimate (`DECISIONS.md`, "Blinded Review Pack Rebuilt on the Hashed Dev Split").
GATE_UPPER_BOUND_BELOW = Decimal("0.02")
GATE_CONFIDENCE = Decimal("0.95")
DESIGN_TARGETS: tuple[Decimal, ...] = (Decimal("0.02"), Decimal("0.05"), Decimal("0.10"))
MIN_PROFESSIONAL_REVIEWERS = 2

RANDOMIZATION_AUDIT_NAME = "randomization_audit.json"
KITS_NAME = "kits.json"
PRIMARY_FIELD = "primary_tax_brl"
# T6 and T7 gold carries the amount per tax and the temporal endpoint reads which of them is
# zero at a date from gold alone (`eval/loss.py`), so a reviewer answers them too.
COMPONENT_FAMILIES: tuple[str, ...] = ("T6_transition_calc", "T7_temporal_trajectories")


@dataclass(frozen=True)
class FieldSpec:
    """How one reviewed field is written, checked and compared."""

    name: str
    kind: str  # money | code | bool | int | code_list
    pattern: str | None
    vocabulary: tuple[str, ...] | None
    description_pt: str


_MONEY_PATTERN = r"\d+\.\d{2}"
_COMPONENT_NOTE = "antes da compensação de 2026 e de qualquer crédito; `0.00` se não é devido"

FIELD_SPECS: dict[str, FieldSpec] = {
    spec.name: spec
    for spec in (
        FieldSpec(
            PRIMARY_FIELD,
            "money",
            _MONEY_PATTERN,
            None,
            "O valor definido em ALVO, em reais, na data de referência do item.",
        ),
        FieldSpec(
            "legacy_icms_iss_brl",
            "money",
            _MONEY_PATTERN,
            None,
            f"ICMS (bens) ou ISS (serviços) devido na operação, {_COMPONENT_NOTE}.",
        ),
        FieldSpec(
            "legacy_pis_cofins_brl",
            "money",
            _MONEY_PATTERN,
            None,
            f"PIS/COFINS devido na operação, {_COMPONENT_NOTE}.",
        ),
        FieldSpec(
            "legacy_ipi_brl",
            "money",
            _MONEY_PATTERN,
            None,
            f"IPI devido na operação, {_COMPONENT_NOTE}.",
        ),
        FieldSpec(
            "cbs_cash_brl",
            "money",
            _MONEY_PATTERN,
            None,
            f"CBS efetivamente exigível na operação, {_COMPONENT_NOTE} ou se está dispensada.",
        ),
        FieldSpec(
            "ibs_cash_brl",
            "money",
            _MONEY_PATTERN,
            None,
            f"IBS efetivamente exigível na operação, {_COMPONENT_NOTE} ou se está dispensado.",
        ),
        FieldSpec(
            "is_brl",
            "money",
            _MONEY_PATTERN,
            None,
            f"Imposto Seletivo devido na operação, {_COMPONENT_NOTE}.",
        ),
        FieldSpec("ncm_8", "code", r"\d{8}", None, "NCM da mercadoria, 8 dígitos, sem pontos."),
        FieldSpec("cfop", "code", r"\d{4}", None, "CFOP da operação, 4 dígitos."),
        FieldSpec(
            "cst_icms_or_csosn",
            "code",
            r"\d{3}",
            None,
            "CST do ICMS (origem + tributação, 3 dígitos) ou CSOSN (3 dígitos) se o emitente é "
            "do Simples Nacional.",
        ),
        FieldSpec(
            "cst_pis_cofins",
            "code",
            r"\d{2}|NA_EXTINCT",
            None,
            "CST de PIS/COFINS, 2 dígitos; `NA_EXTINCT` a partir de 2027.",
        ),
        FieldSpec(
            "cst_ibs_cbs",
            "code",
            r"\d{3}|NA_PRE_2026",
            None,
            "CST de IBS/CBS, 3 dígitos; `NA_PRE_2026` antes de 2026.",
        ),
        FieldSpec(
            "c_class_trib",
            "code",
            r"\d{6}|NA_PRE_2026",
            None,
            "cClassTrib, 6 dígitos; `NA_PRE_2026` antes de 2026.",
        ),
        FieldSpec(
            "annex", "code", r"I|II|III|IV|V", None, "Anexo do Simples efetivamente aplicado."
        ),
        FieldSpec("faixa", "int", None, None, "Faixa do anexo aplicado, inteiro de 1 a 6."),
        FieldSpec(
            "situs_municipality",
            "code",
            r"\d{7}|EXEMPT_EXPORT|EXTINCT_IBS_DESTINATION",
            None,
            "Código IBGE (7 dígitos) do Município credor do ISS; `EXEMPT_EXPORT` se exportação "
            "isenta; `EXTINCT_IBS_DESTINATION` se o ISS está extinto na data.",
        ),
        FieldSpec(
            "withholding_required",
            "bool",
            None,
            None,
            "`true` se a retenção do ISS pelo tomador é obrigatória pela LC 116; senão `false`.",
        ),
        FieldSpec(
            "is_valid", "bool", None, None, "`true` se a nota não tem defeito; senão `false`."
        ),
        FieldSpec(
            "defect_codes",
            "code_list",
            None,
            NFSE_DEFECT_CODES,
            "Lista dos defeitos da nota, com zero ou mais dos códigos enumerados em ALVO.",
        ),
    )
}
FAIXA_RANGE = range(1, 7)


@dataclass(frozen=True)
class ConventionQuestion:
    """A modelling choice the gold rests on, put to the reviewer as a question of law."""

    question_id: str
    contracts_heading: str  # text that must be in CONTRACTS.md "Conventions That Are Not Law"
    question_pt: str


CONVENTION_QUESTIONS: tuple[ConventionQuestion, ...] = (
    ConventionQuestion(
        "CONV_CBS_IBS_OUT_OF_ICMS_ISS_BASE",
        "CBS and IBS stay out of the ICMS and ISS base, 2026–2032",
        "Nos itens de transição datados de 2026 a 2032, o gabarito calcula o ICMS e o ISS (por "
        "dentro) sem incluir a CBS nem o IBS na base de cálculo desses tributos. O(a) "
        "senhor(a) concorda que, nesses anos, a CBS e o IBS não integram a base de cálculo do "
        "ICMS nem a do ISS? Indique o dispositivo em que se apoia.",
    ),
    ConventionQuestion(
        "CONV_IBS_RATE_2029_2032",
        "IBS rate in 2029–2032",
        "Nos itens datados de 2029 a 2032, o enunciado manda aplicar ao IBS a alíquota de "
        "referência de 2033 multiplicada por um fator dado nos dados (`ibs_fator_transicao`), "
        "e cobrar a CBS pela alíquota de referência integral, e declara isso como hipótese do "
        "benchmark. O(a) senhor(a) conhece norma vigente que fixe outra regra para o IBS ou "
        "para a CBS nesses anos, de modo que a hipótese contrarie a lei? Responda `concordo` "
        "se a hipótese não contraria norma vigente.",
    ),
)
CONVENTION_ANSWERS: tuple[str, ...] = ("concordo", "discordo", "sem_opiniao")

ITEM_STATUSES: tuple[str, ...] = ("answered", "cannot_determine", "not_reviewed")
OBJECTION_KINDS: tuple[str, ...] = (
    "prompt_ambiguous",
    "facts_inconsistent",
    "convention_contradicts_law",
    "other",
)
REVIEWER_KINDS: tuple[str, ...] = ("professional", "scripted_test_fixture")
CREDENTIAL_KINDS: tuple[str, ...] = ("CRC", "OAB", "other")

# Keys of a task item that must never appear in a pack item.
BLINDED_KEYS: frozenset[str] = frozenset(
    {
        "task_id",
        "family",
        "subtask",
        "split",
        "cluster_id",
        "difficulty",
        "ground_truth",
        "proof_dag",
        "statute_context",
        "is_null_flip_control",
        "contamination_tag",
    }
)


class ReviewPackError(ValueError):
    """The pack cannot be built, or the committed pack is not what this tree builds."""


def review_fields(family: str) -> tuple[str, ...]:
    """Fields a reviewer answers for an item of this family: every field a score reads."""
    extra = TEMPORAL_COMPONENT_FIELDS if family in COMPONENT_FAMILIES else ()
    return (PRIMARY_FIELD, *TARGET_FIELDS.get(family, ()), *extra)


def _rank(seed: int, purpose: str, task_id: str) -> str:
    return hashlib.sha256(f"{seed}|{purpose}|{task_id}".encode()).hexdigest()


def review_id_for(seed: int, task_id: str) -> str:
    return "R" + _rank(seed, "id", task_id)[:10].upper()


def gold_item_sha256(item: TaskInstance) -> str:
    """Hash of what the scorer reads from the item, as `gold_hashes.json` hashes it."""
    return hashlib.sha256(_canonical(_gold_view(item))).hexdigest()


def _rules(item: TaskInstance) -> list[str]:
    return sorted({step.rule_id for step in item.proof_dag})


def _value_classes(spec: FieldSpec, value: Any) -> list[str]:
    if spec.kind == "money":
        return ["zero" if Decimal(str(value)) == 0 else "nonzero"]
    if spec.kind == "bool":
        return ["true" if value else "false"]
    if spec.kind == "code_list":
        return sorted(str(v) for v in value) or ["(empty)"]
    return [str(value)]


def coverage_cells(item: TaskInstance, value_fields: frozenset[tuple[str, str]]) -> list[tuple]:
    """Every coverage cell the item belongs to, as (dimension, family, name[, class])."""
    fam = item.family
    cells: list[tuple] = [("rule", fam, rule) for rule in _rules(item)]
    cells.append(("year", fam, str(item.as_of.year)))
    cells.append(("subtask", fam, item.subtask))
    cells.append(("difficulty", fam, item.difficulty))
    for name in review_fields(fam):
        if (fam, name) in value_fields:
            for cls in _value_classes(FIELD_SPECS[name], item.ground_truth[name]):
                cells.append(("value", fam, name, cls))
    return cells


def _value_fields(items: Sequence[TaskInstance]) -> frozenset[tuple[str, str]]:
    """(family, field) pairs whose gold takes few enough values to cover each one."""
    seen: dict[tuple[str, str], set[str]] = {}
    for it in items:
        for name in review_fields(it.family):
            classes = _value_classes(FIELD_SPECS[name], it.ground_truth[name])
            seen.setdefault((it.family, name), set()).update(classes)
    return frozenset(key for key, values in seen.items() if len(values) <= MAX_VALUE_CELLS)


def allocate(population: dict[str, int], n_random: int) -> dict[str, int]:
    """Largest-remainder allocation of `n_random` proportional to family size, exact."""
    total = sum(population.values())
    if not 0 < n_random <= total:
        raise ReviewPackError(f"cannot draw {n_random} items from a population of {total}")
    quota = {fam: Fraction(n_random * size, total) for fam, size in population.items()}
    alloc = {fam: int(q) for fam, q in quota.items()}  # floor: quotas are non-negative
    by_remainder = sorted(population, key=lambda fam: (-(quota[fam] - alloc[fam]), fam))
    for fam in by_remainder[: n_random - sum(alloc.values())]:
        alloc[fam] += 1
    return dict(sorted(alloc.items()))


@dataclass(frozen=True)
class ReviewPack:
    """Everything the builder writes, as text, plus the selected items in key order."""

    items_jsonl: str
    key_jsonl: str
    manifest: dict[str, Any]
    coverage_md: str
    selected: tuple[TaskInstance, ...]
    key_rows: tuple[dict[str, Any], ...]
    randomization_audit: dict[str, Any] | None = None
    kits: dict[str, Any] | None = None

    @property
    def manifest_json(self) -> str:
        return json.dumps(self.manifest, indent=2, ensure_ascii=False) + "\n"

    def files(self) -> dict[str, str]:
        out = {
            "items.jsonl": self.items_jsonl,
            "key.jsonl": self.key_jsonl,
            "manifest.json": self.manifest_json,
            "COVERAGE.md": self.coverage_md,
        }
        if self.randomization_audit is not None:
            out[RANDOMIZATION_AUDIT_NAME] = _json_text(self.randomization_audit)
        if self.kits is not None:
            out[KITS_NAME] = _json_text(self.kits)
        return out


def _json_text(payload: Any) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _jsonl(rows: Sequence[dict[str, Any]]) -> str:
    return "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)


def select(
    items: Sequence[TaskInstance], seed: int, n_random: int, min_per_cell: int
) -> tuple[dict[str, str], dict[str, int]]:
    """`task_id -> part` for the selected items, and the random allocation per family."""
    by_family: dict[str, list[TaskInstance]] = {}
    for it in items:
        by_family.setdefault(it.family, []).append(it)
    alloc = allocate({fam: len(members) for fam, members in by_family.items()}, n_random)
    part: dict[str, str] = {}
    for fam, members in sorted(by_family.items()):
        ranked = sorted(members, key=lambda it: _rank(seed, "random", it.task_id))
        for it in ranked[: alloc[fam]]:
            part[it.task_id] = "random"

    value_fields = _value_fields(items)
    members_of: dict[tuple, list[TaskInstance]] = {}
    for it in items:
        for cell in coverage_cells(it, value_fields):
            members_of.setdefault(cell, []).append(it)
    for cell in sorted(members_of):
        members = members_of[cell]
        have = sum(it.task_id in part for it in members)
        need = min(min_per_cell, len(members)) - have
        if need <= 0:
            continue
        spare = sorted(
            (it for it in members if it.task_id not in part),
            key=lambda it: _rank(seed, "coverage", it.task_id),
        )
        for it in spare[:need]:
            part[it.task_id] = "coverage"
    return part, alloc


def _count_table(
    items: Sequence[TaskInstance],
    part: dict[str, str],
    value_fields: frozenset[tuple[str, str]],
) -> dict[tuple, dict[str, int]]:
    table: dict[tuple, dict[str, int]] = {}
    for it in items:
        where = part.get(it.task_id)
        for cell in coverage_cells(it, value_fields):
            row = table.setdefault(cell, {"population": 0, "random": 0, "coverage": 0})
            row["population"] += 1
            if where is not None:
                row[where] += 1
    return table


def build_coverage(
    items: Sequence[TaskInstance], part: dict[str, str], min_per_cell: int
) -> dict[str, Any]:
    """Coverage of the population by the pack: family, rule, field, year, subtask, difficulty."""
    value_fields = _value_fields(items)
    table = _count_table(items, part, value_fields)
    families = sorted({it.family for it in items})

    def rows(dimension: str) -> list[dict[str, Any]]:
        out = []
        for cell in sorted(c for c in table if c[0] == dimension):
            counts = table[cell]
            row: dict[str, Any] = {"family": cell[1], dimension: cell[2]}
            if dimension == "value":
                row = {"family": cell[1], "field": cell[2], "gold_class": cell[3]}
            row.update(counts)
            row["pack"] = counts["random"] + counts["coverage"]
            out.append(row)
        return out

    by_family = []
    for fam in families:
        members = [it for it in items if it.family == fam]
        n_random = sum(part.get(it.task_id) == "random" for it in members)
        n_cov = sum(part.get(it.task_id) == "coverage" for it in members)
        by_family.append(
            {
                "family": fam,
                "population": len(members),
                "random": n_random,
                "coverage": n_cov,
                "pack": n_random + n_cov,
            }
        )

    rule_rows = rows("rule")
    cited = {(row["family"], row["rule"]) for row in rule_rows}
    for row in rule_rows:
        row["status"] = DEFAULT_REGISTRY.get(row["rule"]).status
        row["listed_for_family"] = row["rule"] in FAMILY_RULES[row["family"]]
    never_cited = [
        {"family": fam, "rule": rule, "status": DEFAULT_REGISTRY.get(rule).status}
        for fam in families
        for rule in FAMILY_RULES[fam]
        if (fam, rule) not in cited
    ]

    field_rows = []
    unreviewed = {}
    for fam in families:
        members = [it for it in items if it.family == fam]
        in_pack = [it for it in members if it.task_id in part]
        in_random = [it for it in members if part.get(it.task_id) == "random"]
        wanted = review_fields(fam)
        for name in wanted:
            spec = FIELD_SPECS[name]
            role = (
                "primary"
                if name == PRIMARY_FIELD
                else "target_field"
                if name in TARGET_FIELDS.get(fam, ())
                else "tax_component"
            )
            row = {
                "family": fam,
                "field": name,
                "role": role,
                "kind": spec.kind,
                "population": len(members),
                "random": len(in_random),
                "pack": len(in_pack),
                "distinct_gold_values_population": len(
                    {json.dumps(it.ground_truth[name], sort_keys=True) for it in members}
                ),
                "distinct_gold_values_pack": len(
                    {json.dumps(it.ground_truth[name], sort_keys=True) for it in in_pack}
                ),
                "per_value_cells": (fam, name) in value_fields,
            }
            if spec.kind == "money":
                row["nonzero_population"] = sum(
                    Decimal(str(it.ground_truth[name])) != 0 for it in members
                )
                row["nonzero_pack"] = sum(
                    Decimal(str(it.ground_truth[name])) != 0 for it in in_pack
                )
            field_rows.append(row)
        gold_keys = sorted({key for it in members for key in it.ground_truth})
        unreviewed[fam] = [key for key in gold_keys if key not in wanted]

    below = []
    for cell in sorted(table):
        counts = table[cell]
        if counts["random"] + counts["coverage"] < min(min_per_cell, counts["population"]):
            below.append(list(cell))
    return {
        "min_per_cell": min_per_cell,
        "by_family": by_family,
        "by_family_rule": rule_rows,
        "rules_listed_for_a_family_and_cited_by_no_population_item": never_cited,
        "by_family_field": field_rows,
        "by_family_field_gold_class": rows("value"),
        "by_family_year": rows("year"),
        "by_family_subtask": rows("subtask"),
        "by_family_difficulty": rows("difficulty"),
        "gold_fields_not_reviewed": unreviewed,
        "cells_below_minimum": below,
    }


def _md_table(header: Sequence[str], rows: Sequence[Sequence[Any]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out.extend("| " + " | ".join(str(v) for v in row) + " |" for row in rows)
    return out


def render_coverage_md(manifest: dict[str, Any]) -> str:
    """The coverage matrix as a table. Generated; `tests/test_review_pack.py` compares bytes."""
    cov = manifest["coverage"]
    sample = manifest["sample"]
    lines = [
        "# Review pack coverage",
        "",
        "Generated by `make review-pack` from `data/manifests/review_pack/manifest.json`. Do not "
        "edit. `population` is the `dev` split as `data/manifests/gold_hashes.json` hashes it; "
        "`random` is the part of the pack the error bound is computed on; `coverage` is the "
        "part added on purpose and reported apart; `pack` is both.",
        "",
        f"Pack: {sample['n_pack']} items = {sample['n_random']} random + "
        f"{sample['n_coverage']} coverage, seed {sample['seed']}, every cell at least "
        f"{cov['min_per_cell']} items or all the population has.",
        "",
        "## By family",
        "",
        *_md_table(
            ("family", "population", "random", "coverage", "pack"),
            [
                (r["family"], r["population"], r["random"], r["coverage"], r["pack"])
                for r in cov["by_family"]
            ],
        ),
        "",
        "## By family and rule",
        "",
        "A rule is counted for an item when the item's proof cites it. `status` is the registry's.",
        "",
        *_md_table(
            ("family", "rule", "status", "population", "random", "coverage", "pack"),
            [
                (
                    r["family"],
                    f"`{r['rule']}`",
                    r["status"],
                    r["population"],
                    r["random"],
                    r["coverage"],
                    r["pack"],
                )
                for r in cov["by_family_rule"]
            ],
        ),
        "",
        "Rules listed for a family in `FAMILY_RULES` that no population item cites. The pack "
        "cannot cover them:",
        "",
        *_md_table(
            ("family", "rule", "status"),
            [
                (r["family"], f"`{r['rule']}`", r["status"])
                for r in cov["rules_listed_for_a_family_and_cited_by_no_population_item"]
            ],
        ),
        "",
        "## By family and reviewed field",
        "",
        "Every field a score reads is reviewed on every item of its family. `nonzero` counts "
        "items whose gold amount is not zero.",
        "",
        *_md_table(
            (
                "family",
                "field",
                "role",
                "kind",
                "population",
                "random",
                "pack",
                "distinct gold values (population / pack)",
                "nonzero (population / pack)",
            ),
            [
                (
                    r["family"],
                    f"`{r['field']}`",
                    r["role"],
                    r["kind"],
                    r["population"],
                    r["random"],
                    r["pack"],
                    f"{r['distinct_gold_values_population']} / {r['distinct_gold_values_pack']}",
                    f"{r['nonzero_population']} / {r['nonzero_pack']}"
                    if "nonzero_population" in r
                    else "",
                )
                for r in cov["by_family_field"]
            ],
        ),
        "",
        "Gold fields that no score reads and no reviewer is asked for:",
        "",
        *_md_table(
            ("family", "fields"),
            [
                (fam, ", ".join(f"`{name}`" for name in names) or "none")
                for fam, names in cov["gold_fields_not_reviewed"].items()
            ],
        ),
        "",
        "## By family, field and gold class",
        "",
        f"Only fields with at most {manifest['protocol']['max_value_cells']} classes in the "
        "population. An amount has two classes, zero and nonzero.",
        "",
        *_md_table(
            ("family", "field", "gold class", "population", "random", "coverage", "pack"),
            [
                (
                    r["family"],
                    f"`{r['field']}`",
                    f"`{r['gold_class']}`",
                    r["population"],
                    r["random"],
                    r["coverage"],
                    r["pack"],
                )
                for r in cov["by_family_field_gold_class"]
            ],
        ),
    ]
    for dim, title in (("year", "year"), ("subtask", "subtask"), ("difficulty", "difficulty")):
        lines += [
            "",
            f"## By family and {title}",
            "",
            *_md_table(
                ("family", title, "population", "random", "coverage", "pack"),
                [
                    (
                        r["family"],
                        f"`{r[dim]}`",
                        r["population"],
                        r["random"],
                        r["coverage"],
                        r["pack"],
                    )
                    for r in cov[f"by_family_{dim}"]
                ],
            ),
        ]
    lines += ["", "## Cells below the minimum", ""]
    if cov["cells_below_minimum"]:
        lines += [f"- `{' / '.join(cell)}`" for cell in cov["cells_below_minimum"]]
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def reviewer_order(seed: int, slot: str, review_ids: Sequence[str]) -> list[str]:
    """The order in which one reviewer sees the items: a keyed-hash permutation."""
    return sorted(review_ids, key=lambda rid: _rank(seed, f"order|{slot}", rid))


def population_items() -> list[TaskInstance]:
    """The hashed `dev` population. Never `test_frozen`."""
    items, _ = generate_full_split(split=PACK_SPLIT, n_per_family=MANIFEST_N_PER_FAMILY)
    return items


def _population_block(items: Sequence[TaskInstance]) -> dict[str, Any]:
    hashed = hash_split(list(items), [])
    return {
        "split": PACK_SPLIT,
        "seed": SPLIT_SEEDS[PACK_SPLIT],
        "n_per_family": MANIFEST_N_PER_FAMILY,
        "n_items": len(items),
        "tasks_jsonl_sha256": hashed["tasks_jsonl_sha256"],
        "families": {
            fam: {key: block[key] for key in ("n_items", "gold_sha256", "inputs_sha256")}
            for fam, block in hashed["families"].items()
        },
    }


def build_review_pack(
    items: Sequence[TaskInstance] | None = None,
    seed: int = PACK_SEED,
    n_random: int = N_RANDOM,
    min_per_cell: int = MIN_PER_CELL,
    slots: Sequence[str] = REVIEWER_SLOTS,
) -> ReviewPack:
    """Build the pack from the population. Same tree and seed, same bytes."""
    pool = list(population_items() if items is None else items)
    if any(it.split == "test_frozen" for it in pool):
        raise ReviewPackError("test_frozen items cannot enter a review pack")
    part, alloc = select(pool, seed, n_random, min_per_cell)
    selected = [it for it in pool if it.task_id in part]
    rid = {it.task_id: review_id_for(seed, it.task_id) for it in selected}
    if len(set(rid.values())) != len(rid):
        raise ReviewPackError("review ids collide; change the seed")
    selected.sort(key=lambda it: rid[it.task_id])

    item_rows = [
        {
            "review_id": rid[it.task_id],
            "as_of": it.as_of.isoformat(),
            "prompt_pt": it.prompt_pt,
            "fields": list(review_fields(it.family)),
        }
        for it in selected
    ]
    key_rows = [
        {
            "review_id": rid[it.task_id],
            "task_id": it.task_id,
            "family": it.family,
            "subtask": it.subtask,
            "as_of": it.as_of.isoformat(),
            "part": part[it.task_id],
            "is_null_flip_control": it.is_null_flip_control,
            "rules": _rules(it),
            "gold_sha256": gold_item_sha256(it),
        }
        for it in selected
    ]
    items_jsonl, key_jsonl = _jsonl(item_rows), _jsonl(key_rows)

    population = _population_block(pool)
    n_cov = sum(where == "coverage" for where in part.values())
    families = sorted(alloc)
    sample = {
        "seed": seed,
        "n_random": n_random,
        "n_coverage": n_cov,
        "n_pack": len(selected),
        "by_family": {
            fam: {
                "population": population["families"][fam]["n_items"],
                "random": alloc[fam],
                "coverage": sum(
                    part[it.task_id] == "coverage" for it in selected if it.family == fam
                ),
                "weight_in_pooled_bound": f"{alloc[fam]}/{n_random}",
                "population_share": f"{population['families'][fam]['n_items']}/{len(pool)}",
            }
            for fam in families
        },
    }
    review_ids = [row["review_id"] for row in item_rows]
    orders = {slot: reviewer_order(seed, slot, review_ids) for slot in slots}
    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "what_this_is": (
            "Design of the blinded professional review of the gold. It holds no reviewer "
            "answer; none exists."
        ),
        "protocol": {
            "document": "docs/REVIEW_PROTOCOL.md",
            "reviewer_instructions": "docs/review/INSTRUCOES_REVISOR.md",
            "decision": "DECISIONS.md, entry titled 'Blinded Review Pack Rebuilt on the Hashed Dev Split'",
            "min_professional_reviewers": MIN_PROFESSIONAL_REVIEWERS,
            "money_tolerance_brl": str(ACCURACY_TOLERANCE_BRL),
            "max_value_cells": MAX_VALUE_CELLS,
            "item_statuses": list(ITEM_STATUSES),
            "objection_kinds": list(OBJECTION_KINDS),
            "convention_answers": list(CONVENTION_ANSWERS),
        },
        "population": population,
        "sample": sample,
        "gate": {
            "quantity": (
                "one-sided upper bound on the share of random-part items whose gold is wrong "
                "in any reviewed field, after adjudication"
            ),
            "upper_bound_below": str(GATE_UPPER_BOUND_BELOW),
            "confidence_one_sided": str(GATE_CONFIDENCE),
            "source": "CONTRACTS.md sections 7 (Guard G-a) and 10",
            "per_family_gate": None,
            "per_family_gate_note": (
                "No per-family value is registered. A bound for T7 alone is reported and not "
                "gated; registering one is the operator's decision."
            ),
        },
        "estimand": (
            "The mean of the per-family gold error rates on the population, each family "
            "weighted by its share of the random part (sample.by_family.*."
            "weight_in_pooled_bound). The allocation is proportional, so this differs from the "
            "population error rate only by the rounding of the allocation."
        ),
        "error_bound_design": design_table(
            {"pooled_random": n_random, **{fam: alloc[fam] for fam in families}},
            DESIGN_TARGETS,
            GATE_CONFIDENCE,
        ),
        "finite_population_reading": {
            "note": (
                "Not the gate. The exact bound a simple random sample of the population would "
                "give, drawn without replacement, beside the registered binomial bound. The "
                "random part is stratified by family, so this is a sensitivity reading: it "
                "shows how much of the registered bound is the binomial approximation."
            ),
            "by_errors": {
                str(k): finite_population_report(k, n_random, len(pool), GATE_CONFIDENCE)
                for k in range(min(3, n_random) + 1)
            },
        },
        "field_specs": {
            name: {
                "kind": spec.kind,
                "pattern": spec.pattern,
                "vocabulary": list(spec.vocabulary) if spec.vocabulary else None,
                "description_pt": spec.description_pt,
            }
            for name, spec in FIELD_SPECS.items()
        },
        "review_fields_by_family": {fam: list(review_fields(fam)) for fam in families},
        "convention_questions": [
            {"question_id": q.question_id, "question_pt": q.question_pt}
            for q in CONVENTION_QUESTIONS
        ],
        "coverage": build_coverage(pool, part, min_per_cell),
        "reviewers": {
            slot: {"order_sha256": _sha("\n".join(order) + "\n"), "order": order}
            for slot, order in orders.items()
        },
        "files": {
            "items.jsonl": {"sha256": _sha(items_jsonl), "rows": len(item_rows), "sent": True},
            "key.jsonl": {"sha256": _sha(key_jsonl), "rows": len(key_rows), "sent": False},
        },
        "limits": [
            "The population is dev. test_frozen is not generated, so the bound reaches it only "
            "through the generator being the same program with another seed.",
            "A bound holds for the gold hashed in population.families. A gold change makes the "
            "pack stale; it is rebuilt and reviewed again.",
            "Rule coverage counts the rules a proof cites. A proof can leave out a rule the "
            "amount depends on, so a covered rule list is not a covered computation.",
            "The six per-tax amounts of T6 and T7 are defined for the reviewer in the pack "
            "only; the prompt a model is shown does not define them.",
            "Blinding is of the answer, not of the item: the prompt keeps the document "
            "reference a model sees, and the repository that computes the gold is public. "
            "A reviewer is asked not to open it.",
            "Gold fields that no score reads are not reviewed (coverage.gold_fields_not_reviewed).",
        ],
    }
    coverage_md = render_coverage_md(manifest)
    manifest["files"]["COVERAGE.md"] = {"sha256": _sha(coverage_md), "sent": False}
    pack = ReviewPack(
        items_jsonl=items_jsonl,
        key_jsonl=key_jsonl,
        manifest=manifest,
        coverage_md=coverage_md,
        selected=tuple(selected),
        key_rows=tuple(key_rows),
        randomization_audit=randomization_audit(
            seed, review_ids, orders, key_rows, {rid[it.task_id]: it for it in selected}
        ),
    )
    return dataclasses.replace(pack, kits=kits_block(pack))


def audit_labels(
    key_rows: Sequence[dict[str, Any]], items: dict[str, TaskInstance]
) -> dict[str, dict[str, str]]:
    """Key labels by review id that an order must not group by. None of them is sent."""
    return {
        "family": {row["review_id"]: row["family"] for row in key_rows},
        "part": {row["review_id"]: row["part"] for row in key_rows},
        "subtask": {row["review_id"]: f"{row['family']}|{row['subtask']}" for row in key_rows},
        "year": {row["review_id"]: row["as_of"][:4] for row in key_rows},
        "cluster": {row["review_id"]: items[row["review_id"]].cluster_id for row in key_rows},
    }


def randomization_audit(
    seed: int,
    review_ids: Sequence[str],
    orders: dict[str, list[str]],
    key_rows: Sequence[dict[str, Any]],
    items: dict[str, TaskInstance],
) -> dict[str, Any]:
    """The reviewer orders against reference permutations, plus how the random part clusters."""
    audit = audit_orders(seed, review_ids, orders, audit_labels(key_rows, items))
    sizes: dict[str, int] = {}
    for row in key_rows:
        if row["part"] == "random":
            cluster = items[row["review_id"]].cluster_id
            sizes[cluster] = sizes.get(cluster, 0) + 1
    by_size: dict[int, int] = {}
    for size in sizes.values():
        by_size[size] = by_size.get(size, 0) + 1
    audit["random_part_clusters"] = {
        "note": (
            "Items of one cluster share a rule path, so a gold error can repeat inside a "
            "cluster. The bound is on the share of wrong items in the population, with the "
            "chance coming from the draw, so it holds as stated; what it does not give is a "
            "count of independent rule paths checked. That count is at most the number of "
            "clusters here."
        ),
        "items": sum(sizes.values()),
        "clusters": len(sizes),
        "clusters_by_items_drawn": {str(size): by_size[size] for size in sorted(by_size)},
    }
    return audit


def write_review_pack(out_dir: Path = PACK_DIR, pack: ReviewPack | None = None) -> ReviewPack:
    pack = pack or build_review_pack()
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, text in pack.files().items():
        (out_dir / name).write_text(text, encoding="utf-8")
    return pack


def check_review_pack(out_dir: Path = PACK_DIR, pack: ReviewPack | None = None) -> list[str]:
    """Differences between the committed pack and what this tree builds. Empty is a pass."""
    pack = pack or build_review_pack()
    problems = []
    for name, text in pack.files().items():
        path = out_dir / name
        if not path.exists():
            problems.append(f"{path} is missing")
        elif path.read_text(encoding="utf-8") != text:
            problems.append(
                f"{path} is not what this tree builds: the gold, the prompts or the pack code "
                "changed; run `make review-pack` (answers given to the old pack do not carry "
                "over)"
            )
    extra = sorted(p.name for p in out_dir.glob("*") if p.name not in pack.files())
    problems.extend(f"{out_dir / name} is not a pack file" for name in extra)
    return problems


# ---------------------------------------------------------------------------
# Reviewer kit: the booklet and the response template one reviewer receives
# ---------------------------------------------------------------------------

_DADOS = "DADOS: "


def _render_prompt_md(prompt: str) -> list[str]:
    """The prompt as the model sees it, with the DADOS line indented for reading."""
    out: list[str] = []
    for line in prompt.split("\n"):
        if line.startswith(_DADOS):
            try:
                data = json.loads(line[len(_DADOS) :])
            except json.JSONDecodeError:
                out += [line, ""]
                continue
            pretty = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
            out += ["DADOS:", "", "```json", pretty, "```", ""]
        else:
            out += [line, ""]
    return out


def _field_help(name: str) -> str:
    spec = FIELD_SPECS[name]
    form = {
        "money": 'texto com ponto decimal e duas casas, por exemplo `"1234.56"`',
        "code": f"texto, formato `{spec.pattern}`",
        "bool": "`true` ou `false`",
        "int": "número inteiro",
        "code_list": 'lista de textos, por exemplo `[]` ou `["CODIGO"]`',
    }[spec.kind]
    return f"`{name}` ({form}): {spec.description_pt}"


def render_booklet(pack: ReviewPack, slot: str) -> str:
    order = pack.manifest["reviewers"][slot]["order"]
    rows = {
        json.loads(line)["review_id"]: json.loads(line) for line in pack.items_jsonl.splitlines()
    }
    lines = [
        f"# Caderno de itens — revisor {slot}",
        "",
        f"{len(order)} itens, na ordem em que devem ser respondidos. Leia antes "
        "`INSTRUCOES_REVISOR.md`. As respostas vão em `respostas.json`, no item de mesmo "
        "identificador.",
        "",
    ]
    for position, review_id in enumerate(order, start=1):
        row = rows[review_id]
        lines += [
            f"## Item {position} de {len(order)} — `{review_id}`",
            "",
            f"Data de referência: {row['as_of']}",
            "",
            *_render_prompt_md(row["prompt_pt"]),
            "Campos a responder:",
            "",
            *[f"- {_field_help(name)}" for name in row["fields"]],
            "",
        ]
    return "\n".join(lines)


def response_template(pack: ReviewPack, slot: str) -> dict[str, Any]:
    order = pack.manifest["reviewers"][slot]["order"]
    fields = {
        json.loads(line)["review_id"]: json.loads(line)["fields"]
        for line in pack.items_jsonl.splitlines()
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "pack_items_sha256": pack.manifest["files"]["items.jsonl"]["sha256"],
        "reviewer": {
            "slot": slot,
            "reviewer_kind": None,
            "credential_kind": None,
            "pseudonym": None,
            "attests_blind_and_independent": None,
            "date_completed": None,
        },
        "conventions": [
            {"question_id": q.question_id, "answer": None, "basis_pt": None}
            for q in CONVENTION_QUESTIONS
        ],
        "items": [
            {
                "review_id": review_id,
                "status": "not_reviewed",
                "answers": dict.fromkeys(fields[review_id]),
                "objection": None,
                "legal_basis_pt": None,
                "notes_pt": None,
            }
            for review_id in order
        ],
    }


def render_kit(pack: ReviewPack, slot: str) -> dict[str, str]:
    """File name to text for one reviewer. Nothing in it comes from the key or from gold."""
    if slot not in pack.manifest["reviewers"]:
        raise ReviewPackError(f"no reviewer slot {slot!r} in this pack")
    files = {
        "INSTRUCOES_REVISOR.md": INSTRUCTIONS_PATH.read_text(encoding="utf-8"),
        "caderno.md": render_booklet(pack, slot),
        "respostas.json": json.dumps(response_template(pack, slot), indent=2, ensure_ascii=False)
        + "\n",
    }
    files["kit_manifest.json"] = (
        json.dumps(
            {
                "slot": slot,
                "pack_items_sha256": pack.manifest["files"]["items.jsonl"]["sha256"],
                "order_sha256": pack.manifest["reviewers"][slot]["order_sha256"],
                "files": {name: _sha(text) for name, text in sorted(files.items())},
            },
            indent=2,
        )
        + "\n"
    )
    files[SUMS_NAME] = sha256sums(files)
    return files


def kit_folder(slot: str) -> str:
    return f"kit_revisor_{slot}"


def kit_archive(pack: ReviewPack, slot: str) -> bytes:
    """The kit as one zip. Its bytes depend on the kit's files and nothing else."""
    return deterministic_zip(render_kit(pack, slot), kit_folder(slot))


def kits_block(pack: ReviewPack) -> dict[str, Any]:
    """Checksums of every reviewer's kit, committed with the pack so a sent kit can be traced."""
    slots = {}
    for slot in pack.manifest["reviewers"]:
        files = render_kit(pack, slot)
        archive = kit_archive(pack, slot)
        slots[slot] = {
            "archive_name": f"{kit_folder(slot)}.zip",
            "archive_sha256": hashlib.sha256(archive).hexdigest(),
            "archive_bytes": len(archive),
            "files": {name: _sha(text) for name, text in sorted(files.items())},
            "response_template_sha256": _sha(files["respostas.json"]),
        }
    return {
        "what_this_is": (
            "Checksums of what each reviewer is sent, as this tree builds it. No file here "
            "holds an answer. A kit whose checksums differ was built from another tree."
        ),
        "pack_items_sha256": pack.manifest["files"]["items.jsonl"]["sha256"],
        "instructions_sha256": _sha(INSTRUCTIONS_PATH.read_text(encoding="utf-8")),
        "archive_format": "zip, entries stored, sorted by name, dated 1980-01-01",
        "slots": slots,
    }


def write_kit(pack: ReviewPack, slot: str, out_dir: Path) -> dict[str, str]:
    """Write the kit's files into `out_dir` and the archive beside it. Refuses to overwrite."""
    files = render_kit(pack, slot)
    archive = out_dir.parent / f"{kit_folder(slot)}.zip"
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ReviewPackError(f"{out_dir} is not empty; a kit is written to a new directory")
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (out_dir / name).write_bytes(text.encode("utf-8"))
    archive.write_bytes(kit_archive(pack, slot))
    return files


def kit_problems(pack: ReviewPack, slot: str, directory: Path) -> list[str]:
    """How a kit directory, or a kit archive, differs from the kit this tree builds for `slot`."""
    if directory.is_file():
        return archive_problems(render_kit(pack, slot), kit_folder(slot), directory.read_bytes())
    return directory_problems(render_kit(pack, slot), directory)


# The prompt is printed as a model sees it, and a T7 prompt carries its trajectory reference.
_KEY_LEAK = re.compile(r"dev_T\d_\d{4}|val_cal_|test_frozen")


def blinding_problems(pack: ReviewPack) -> list[str]:
    """Anything in what a reviewer receives that names the key, the gold or a hidden label."""
    problems = []
    allowed = {"review_id", "as_of", "prompt_pt", "fields"}
    for line in pack.items_jsonl.splitlines():
        row = json.loads(line)
        if set(row) != allowed:
            problems.append(f"{row.get('review_id')}: keys {sorted(set(row) ^ allowed)}")
        if BLINDED_KEYS & set(row):
            problems.append(f"{row['review_id']}: blinded key present")
    hidden = {it.subtask for it in pack.selected}
    hidden |= {rule for row in pack.key_rows for rule in row["rules"]}
    hidden |= {row["family"] for row in pack.key_rows}
    hidden |= {str(it.difficulty) for it in pack.selected if "_" in str(it.difficulty)}
    for slot in pack.manifest["reviewers"]:
        for name, text in render_kit(pack, slot).items():
            if name == "INSTRUCOES_REVISOR.md":
                continue
            if _KEY_LEAK.search(text):
                problems.append(f"kit {slot}/{name}: a task id or split name is printed")
            for label in sorted(hidden):
                if re.search(rf"(?<![\w.]){re.escape(label)}(?![\w.])", text):
                    problems.append(f"kit {slot}/{name}: hidden label {label!r} is printed")
    return problems
