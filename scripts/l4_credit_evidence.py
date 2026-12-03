#!/usr/bin/env python3
"""Evidence and review packet for finding L4 of the legal audit (DECISIONS.md D116, D129).

L4: through 2026 the engine gives no legacy credit when `is_personal_consumption` is true and
cites no rule for it; `LC214_ART57_PERSONAL_CONSUMPTION` is valid from 2027-01-01.

Reads the committed corpus, the committed Planalto archive, the registry, the engine, the
contract and the review pack; generates `dev` and `val_cal` only. Writes
data/manifests/l4_credit_evidence.json and docs/L4_REVIEW_PACKET.md. It never generates
`test_frozen`, calls no model and uses no network. Nothing here changes an excerpt, a rule, a
citation, a prompt or a gold value. Every statute wording in the output is read from a
committed file; the needles below only find lines.

    l4_credit_evidence.py            write the manifest and the packet
    l4_credit_evidence.py --check    rebuild and compare; exit 1 on a difference
"""

from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from statute_text import text_in_force  # noqa: E402

from contabench.generators.suite import generate_full_split  # noqa: E402
from contabench.rules.registry import DEFAULT_REGISTRY  # noqa: E402
from contabench.rules.statute_corpus import FAMILY_RULES  # noqa: E402
from contabench.rules.transition import evaluate_transition  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "statutes" / "corpus.json"
ARCHIVE = ROOT / "data" / "planalto_archive" / "corpus"
PACK = ROOT / "data" / "manifests" / "review_pack"
OUT = ROOT / "data" / "manifests" / "l4_credit_evidence.json"
DOC = ROOT / "docs" / "L4_REVIEW_PACKET.md"
SPLITS = ("dev", "val_cal")  # test_frozen is never generated here
RULE57 = "LC214_ART57_PERSONAL_CONSUMPTION"
LAST_LEGACY_CREDIT_YEAR = 2026  # the engine's `year >= 2027` branch starts the IBS/CBS credit

# The sentence of the prompt glossary that states the denial as a hypothesis of the benchmark.
PROMPT_HYPOTHESIS = "nulo no `lucro_presumido` ou em aquisição de uso ou consumo pessoal"
PERSONAL = re.compile(r"uso (?:ou|e) consumo pessoal", re.IGNORECASE)
# The IPI law and its regulation; the TIPI (a rate table, Decreto 11.158/2022) is neither.
_IPI_STATUTE = re.compile(r"4\.502|7\.212|\bRIPI\b")
_TAX_NAME = re.compile(r"ICMS|ISS|PIS|COFINS|IPI|CBS|IBS")
_PRIOR_CLAUSE = re.compile(r"`prior_stage_tax_paid_brl` = ([^;]*);")

# (label, archived page, line prefix or fragment that finds the line). The line is printed as the
# page has it; nothing is typed.
ARCHIVE_LINES = (
    ("icms_credit_right", "lc87", "Art. 20. Para a compensação a que se refere o artigo anterior"),
    ("icms_no_credit_outside_the_activity", "lc87", "§ 1º Não dão direito a crédito as entradas"),
    ("icms_presumed_outside_the_activity", "lc87", "§ 2º Salvo prova em contrário, presumem-se"),
    (
        "icms_use_or_consumption_from_2033",
        "lc87",
        "darão direito de crédito as mercadorias destinadas ao uso ou consumo",
    ),
    ("pis_credit_list_caput", "l10637", "Art. 3o Do valor apurado na forma do art. 2o"),
    ("pis_credit_resale", "l10637", "I - bens adquiridos para revenda"),
    ("pis_credit_inputs", "l10637", "II - bens e serviços, utilizados como insumo"),
    ("pis_no_credit_caput", "l10637", "§ 2o Não dará direito a crédito o valor"),
    ("cofins_credit_list_caput", "l10833", "Art. 3o Do valor apurado na forma do art. 2o"),
    ("cofins_credit_resale", "l10833", "I - bens adquiridos para revenda"),
    ("cofins_credit_inputs", "l10833", "II - bens e serviços, utilizados como insumo"),
    ("cofins_no_credit_caput", "l10833", "§ 2o Não dará direito a crédito o valor"),
    ("ibs_non_cumulative_except_personal", "ec132", "VIII - será não cumulativo"),
    (
        "ibs_cbs_credit_except_personal",
        "lc214",
        "Art. 47. O contribuinte sujeito ao regime regular",
    ),
    ("personal_defined", "lc214", "Art. 57. Consideram-se de uso ou consumo pessoal"),
    (
        "personal_not_when_used_in_the_activity",
        "lc214",
        "§ 3º Não se consideram bens e serviços de",
    ),
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _pages() -> dict[str, dict]:
    out = {}
    for path in sorted(ARCHIVE.glob("*.htm.xz")):
        raw = path.read_bytes()
        out[path.name.removesuffix(".htm.xz")] = {
            "file": str(path.relative_to(ROOT)),
            "file_sha256": _sha(raw),
            "lines": text_in_force(lzma.decompress(raw)).split("\n"),
        }
    return out


def committed_text(corpus: dict, pages: dict[str, dict]) -> dict:
    """What the committed sources say on a credit and on personal use, tax by tax."""
    excerpt_text = {
        rule: "\n".join(e["text"] for e in rows) for rule, rows in corpus["excerpts"].items()
    }
    rows = []
    for label, key, needle in ARCHIVE_LINES:
        hits = [ln for ln in pages[key]["lines"] if needle in ln]
        line = hits[0] if hits else None
        rows.append(
            {
                "label": label,
                "archived_page": pages[key]["file"],
                "found": line is not None,
                "lines_matching": len(hits),
                "line": line,
                "names_personal_use_or_consumption": bool(line and PERSONAL.search(line)),
                "in_the_excerpt_of_rules": sorted(
                    r for r, t in excerpt_text.items() if line and line in t
                ),
            }
        )
    by_page = {
        key: {
            "file_sha256": p["file_sha256"],
            "lines_naming_personal_use_or_consumption": sum(
                bool(PERSONAL.search(ln)) for ln in p["lines"]
            ),
        }
        for key, p in pages.items()
    }
    rules_naming = sorted(r for r, t in excerpt_text.items() if PERSONAL.search(t))
    rule_dates = {r: DEFAULT_REGISTRY.get(r).valid_from.isoformat() for r in rules_naming}
    in_force_through_2026 = [
        r
        for r in rules_naming
        if DEFAULT_REGISTRY.get(r).valid_from.year <= LAST_LEGACY_CREDIT_YEAR
    ]
    credit_word = re.compile(r"creditar|descontar créditos|direito (?:a|de) crédito", re.IGNORECASE)
    return {
        "lines": rows,
        "every_line_found": all(r["found"] for r in rows),
        "archived_pages": by_page,
        "archived_pages_that_name_personal_use_or_consumption": sorted(
            k for k, v in by_page.items() if v["lines_naming_personal_use_or_consumption"]
        ),
        "corpus_rules_whose_excerpt_names_it": rule_dates,
        "of_those_valid_through_2026": in_force_through_2026,
        "no_committed_text_in_force_through_2026_names_it": not in_force_through_2026
        and not any(
            r["names_personal_use_or_consumption"]
            for r in rows
            if r["archived_page"].endswith(("lc87.htm.xz", "l10637.htm.xz", "l10833.htm.xz"))
        ),
        "archived_iss_page_lines_on_a_credit_of_the_tax": sum(
            bool(credit_word.search(ln)) for ln in pages["lc116"]["lines"]
        ),
        "archived_corpus_pages": sorted(pages),
        "corpus_sources_named_as_an_ipi_statute": sorted(
            k for k, src in corpus["sources"].items() if _IPI_STATUTE.search(src["name"])
        ),
        "legacy_credit_lines_in_any_corpus_excerpt": sorted(
            r["label"]
            for r in rows
            if r["in_the_excerpt_of_rules"]
            and r["archived_page"].endswith(("lc87.htm.xz", "l10637.htm.xz", "l10833.htm.xz"))
        ),
    }


def what_is_declared() -> dict:
    """Where the denial is stated as a choice of the benchmark, and where it is not."""
    contracts = (ROOT / "CONTRACTS.md").read_text("utf-8")
    start = contracts.index("### Conventions That Are Not Law")
    section = contracts[start : contracts.index("\n## ", start)]
    pack = json.loads((PACK / "manifest.json").read_text("utf-8"))
    questions = [q["question_id"] for q in pack["convention_questions"]]
    asked = [
        q["question_id"]
        for q in pack["convention_questions"]
        if PERSONAL.search(q["question_pt"]) or "crédito" in q["question_pt"]
    ]
    rule = DEFAULT_REGISTRY.get(RULE57)
    return {
        "rule": RULE57,
        "rule_citation": rule.citation,
        "rule_valid_from": rule.valid_from.isoformat(),
        "rule_is_in_the_t6_statute_context": RULE57 in FAMILY_RULES["T6_transition_calc"],
        "contract_conventions_section_names_personal_consumption": bool(
            PERSONAL.search(section) or "personal" in section.lower()
        ),
        "contract_conventions_section_names_the_pre_2027_credit": "credit" in section.lower(),
        "review_pack_convention_questions": questions,
        "review_pack_questions_on_the_credit": asked,
        "review_pack_population_split": pack["population"]["split"],
    }


def _pack_rows() -> dict[str, dict]:
    rows = {}
    for line in (PACK / "key.jsonl").read_text("utf-8").splitlines():
        row = json.loads(line)
        rows[row["task_id"]] = row
    return rows


def affected_items() -> dict:
    pack = _pack_rows()
    out: dict[str, dict] = {}
    for split in SPLITS:
        items, trajectories = generate_full_split(split)  # type: ignore[arg-type]
        rows = []
        cited_from_2027 = flagged_from_2027 = 0
        for it in items:
            f = it.facts
            if it.family != "T6_transition_calc" or not f.get("is_personal_consumption"):
                continue
            cited = sorted({s.rule_id for s in it.proof_dag})
            if it.as_of.year > LAST_LEGACY_CREDIT_YEAR:
                flagged_from_2027 += 1
                cited_from_2027 += RULE57 in cited
                continue
            other, _ = evaluate_transition(
                {**f, "is_personal_consumption": False}, it.as_of, it.rate_schedule
            )
            gold = it.ground_truth
            moves = other["recoverable_credit_brl"] != gold["recoverable_credit_brl"]
            if moves:
                why = None
            elif Decimal(str(f["prior_stage_tax_paid_brl"])) <= 0:
                why = "no prior-stage tax on the item"
            elif f["regime"] != "lucro_real":
                why = "regime gets no legacy credit in the engine"
            else:
                why = "other"
            in_pack = pack.get(it.task_id)
            clause = _PRIOR_CLAUSE.search(it.prompt_pt)
            rows.append(
                {
                    "task_id": it.task_id,
                    "as_of": it.as_of.isoformat(),
                    "subtask": it.subtask,
                    "regime": f["regime"],
                    "operation_kind": f["operation_kind"],
                    "prior_stage_tax_paid_brl": str(f["prior_stage_tax_paid_brl"]),
                    "gold_recoverable_credit_brl": gold["recoverable_credit_brl"],
                    "credit_with_the_flag_false_brl": other["recoverable_credit_brl"],
                    "gold_primary_tax_brl": gold["primary_tax_brl"],
                    "primary_tax_with_the_flag_false_brl": other["net_cash_payable_brl"],
                    "gold_moves_with_the_flag": moves,
                    "primary_tax_moves_with_the_flag": other["net_cash_payable_brl"]
                    != gold["primary_tax_brl"],
                    "why_the_flag_is_inert": why,
                    "proof_rules": cited,
                    "a_proof_step_cites_a_rule_for_the_denial": RULE57 in cited,
                    "prompt_states_the_denial_as_a_benchmark_hypothesis": PROMPT_HYPOTHESIS
                    in it.prompt_pt,
                    "prompt_clause_on_the_prior_stage_amount": clause.group(1) if clause else None,
                    "prompt_names_the_tax_of_the_prior_stage_amount": bool(
                        clause and _TAX_NAME.search(clause.group(1))
                    ),
                    "in_review_pack": in_pack is not None,
                    "review_pack_part": in_pack["part"] if in_pack else None,
                    "review_id": in_pack["review_id"] if in_pack else None,
                }
            )
        t7_flagged = sum(
            bool(step.facts.get("is_personal_consumption"))
            for tr in trajectories
            for step in tr.items
            if step.as_of.year <= LAST_LEGACY_CREDIT_YEAR
        )
        moving = [r for r in rows if r["gold_moves_with_the_flag"]]
        out[split] = {
            "t6_items_with_the_flag_through_2026": len(rows),
            "of_those_gold_credit_moves_with_the_flag": len(moving),
            "of_those_primary_tax_moves_with_the_flag": sum(
                r["primary_tax_moves_with_the_flag"] for r in rows
            ),
            "moving_items_with_no_cited_rule": sum(
                not r["a_proof_step_cites_a_rule_for_the_denial"] for r in moving
            ),
            "moving_items_whose_prompt_states_the_hypothesis": sum(
                r["prompt_states_the_denial_as_a_benchmark_hypothesis"] for r in moving
            ),
            "moving_items_in_review_pack": sum(r["in_review_pack"] for r in moving),
            "moving_items_by_operation_kind": {
                k: sum(r["operation_kind"] == k for r in moving) for k in ("goods", "service")
            },
            "t6_items_with_the_flag_from_2027": flagged_from_2027,
            "of_those_citing_the_rule": cited_from_2027,
            "t7_steps_with_the_flag_through_2026": t7_flagged,
            "items": rows,
        }
    return out


def build() -> dict:
    corpus = json.loads(CORPUS.read_text("utf-8"))
    text = committed_text(corpus, _pages())
    declared = what_is_declared()
    items = affected_items()
    moving = [r for s in SPLITS for r in items[s]["items"] if r["gold_moves_with_the_flag"]]
    return {
        "finding": "L4 of docs/STATUTE_LEGAL_AUDIT.md (DECISIONS.md D116; ISSUES.md issue 32)",
        "generated": list(SPLITS),
        "not_generated": ["test_frozen"],
        "calls_no_model": True,
        "changes_no_excerpt_rule_citation_prompt_or_gold": True,
        "correction_made": False,
        "why_no_correction": {
            "a_committed_text_in_force_through_2026_names_personal_use_or_consumption": not text[
                "no_committed_text_in_force_through_2026_names_it"
            ],
            "a_legacy_credit_line_is_in_a_corpus_excerpt": bool(
                text["legacy_credit_lines_in_any_corpus_excerpt"]
            ),
            "an_ipi_statute_is_among_the_corpus_sources": bool(
                text["corpus_sources_named_as_an_ipi_statute"]
            ),
            "a_moving_item_prompt_says_which_tax_the_prior_stage_amount_is": any(
                r["prompt_names_the_tax_of_the_prior_stage_amount"] for r in moving
            ),
            "every_moving_item_prompt_states_the_denial_as_a_hypothesis": all(
                r["prompt_states_the_denial_as_a_benchmark_hypothesis"] for r in moving
            ),
            "the_contract_lists_it_as_a_convention": declared[
                "contract_conventions_section_names_personal_consumption"
            ],
        },
        "declared": declared,
        "committed_text": text,
        "affected_items": items,
    }


# ---------------------------------------------------------------------------- the packet

_HEAD = """# L4 review packet: the credit denied on personal consumption through 2026 (T6)

Generated by `scripts/l4_credit_evidence.py` (`make l4-credit-evidence`) from
`data/manifests/l4_credit_evidence.json`; do not edit by hand. Recorded by `DECISIONS.md` D129;
the finding is L4 of `docs/STATUTE_LEGAL_AUDIT.md` (D116, `ISSUES.md` issue 32).

**Nothing was corrected.** No excerpt, rule, citation, prompt or gold value changed. This is an
engineer's reading of committed text, written for the owner and for a tax professional
(`ISSUES.md` issue 1). It does not say what the law charges. Every statute line below is printed
as the committed page has it.

## 1. What the engine does

In `src/contabench/rules/transition.py`, `evaluate_transition` sets `recoverable_credit_brl` to
zero whenever `is_personal_consumption` is true, in every year. From 2027 it adds a proof step
citing `{rule}` ({citation}, valid from {valid_from}). Through 2026 it adds no step. Without
the flag, the engine's credit through 2026 is the whole `prior_stage_tax_paid_brl` under
`lucro_real` and zero under `lucro_presumido`; that rule is itself cited by no proof step and is
stated in the prompt as a hypothesis of the benchmark. The item does not say which tax
`prior_stage_tax_paid_brl` is: the glossary calls it the tax printed on the purchase document.
"""

_TEXT_NOTE = """
## 4. What the committed text supports, and what it does not

Read against the lines of section 3. Each point is a reading, not a ruling.

- **ICMS.** The archived LC 87/1996 denies the credit on goods or services foreign to the
  activity of the establishment (`icms_no_credit_outside_the_activity`) and, separately, defers
  the credit on goods for the establishment's own use or consumption
  (`icms_use_or_consumption_from_2033`). Neither line uses the words of LC 214/2025 art. 57.
  Whether an "aquisição de uso ou consumo pessoal" of the prompt is always "alheia à atividade
  do estabelecimento" is a reading the page does not make; LC 214 art. 57 § 3º
  (`personal_not_when_used_in_the_activity`) defines its own category by use in the activity,
  which points the same way and is a text of the new taxes.
- **PIS/COFINS.** The archived art. 3º of each law is a list of what gives a credit (resale,
  inputs and the incisos that follow). A purchase for personal use is not named in the list
  and is not named among the denials of § 2º. The denial follows only if the list is read as
  closed and the purchase as outside it.
- **ISS.** The archived LC 116/2003 has no line that gives a credit of the tax (count in the
  manifest), so on a service item the engine's full credit under `lucro_real` is the
  hypothesis, before the flag is read.
- **IPI.** Neither the IPI law nor its regulation is among the corpus sources (section 1).
- **The words themselves.** The pages that name personal use or consumption are listed in
  section 3; the corpus rules whose excerpt names it are all valid from 2027.

So the committed text does not contradict the direction of the gold (no credit), and for ICMS
and PIS/COFINS it gives lines a professional may accept as the source. It does not give one
rule that can be cited for the denial as the item states it, because the item's amount is not
tied to a tax and the legacy texts use other categories. A citation added here would be a
legal reading made by an engineer. That is why none was added.

## 5. Questions for the reviewer

Draft wording for a professional; not part of the review pack, which is unchanged
(`data/manifests/review_pack/`).

1. Nos itens de transição datados de 2025 e 2026, o enunciado declara como hipótese do
   benchmark que o crédito da etapa anterior é nulo em aquisição de uso ou consumo pessoal.
   Essa hipótese contraria norma vigente nesses anos para o ICMS, o PIS/Pasep, a COFINS ou o
   IPI? Indique o dispositivo.
2. Se a hipótese está correta, qual dispositivo a sustenta para cada tributo: LC 87/1996
   art. 20, § 1º (alheio à atividade do estabelecimento) ou art. 33, I (uso ou consumo do
   estabelecimento) para o ICMS; o rol do art. 3º das Leis 10.637/2002 e 10.833/2003 para
   PIS/COFINS; outro?
3. Nos itens de serviço, em que o tributo legado é o ISS, há algum crédito a negar? O
   enunciado deveria dizer a que tributo se refere `prior_stage_tax_paid_brl`?
4. Para cada item da seção 2 cujo gabarito muda com o indicador: o valor do gabarito está
   certo, o valor sem o indicador está certo, ou o item não é determinável?

## 6. Options for the owner, and what each one moves

None is chosen here.

- **A. Declare it.** List the pre-2027 credit rule (by regime, and nil on personal
  consumption) in `CONTRACTS.md` §3 "Conventions That Are Not Law" under a dated entry, and
  add a convention question to the review pack. Moves: the contract text and its tests, the
  review pack files and their hashes. Moves no gold, no prompt, no engine file.
- **B. Cite the legacy texts.** After a professional answers question 2: a registry rule per
  tax with a locator in `scripts/build_statute_corpus.py`, a proof step through 2026 in
  `rules/transition.py`, the rule in `FAMILY_RULES`. Moves: the corpus and the T6/T7 statute
  contexts (cached statute-arm answers are void), the proof DAG and gold hashes of the items of
  section 2 whose gold moves, the engine fingerprint, the RFB receipt (`scripts/run_rfb_regular.sh`,
  `make diff-fuzz-live`), `make manifests`, the Citation-DAG floor figures.
- **C. Drop the effect before 2027.** The engine reads the flag from 2027 only and the glossary
  sentence loses the clause. Moves: every T6 and T7 prompt (the glossary is in each), the gold
  of the items of section 2 whose gold moves, to the values in the columns "with the flag
  false", the engine fingerprint, the RFB receipt, `make manifests`.
- **D. Keep the flag false through 2026 in the generator.** Moves: the facts and gold of every
  item of section 2 (the same values as C for those that move), `make manifests`; no engine
  file.

Under any of B, C or D a `DECISIONS.md` entry names the families and the moved hashes
(`AGENTS.md` rule 14), and the review pack is rebuilt if a `dev` item in it moved.

## 7. Reversal

This packet decides nothing. To remove it: delete `scripts/l4_credit_evidence.py`,
`tests/test_l4_credit_evidence.py`, `data/manifests/l4_credit_evidence.json`, this file, the two
`Makefile` targets, the line under issue 32 and D129. Nothing else reads them. When L4 is
settled, the change reruns `make l4-credit-evidence`; the test that pins "no correction made"
then fails and is rewritten with the entry that settles it.
"""


def _yn(value: object) -> str:
    return "yes" if value else "no"


def render(doc: dict) -> str:
    d = doc["declared"]
    out = [
        _HEAD.format(rule=d["rule"], citation=d["rule_citation"], valid_from=d["rule_valid_from"])
    ]
    why = doc["why_no_correction"]
    out.append("What is declared, read from the tree:\n")
    out.append("| Check | Value |\n|---|---|")
    checks = (
        (
            "Prompt of every item whose gold moves states the denial as a hypothesis",
            why["every_moving_item_prompt_states_the_denial_as_a_hypothesis"],
        ),
        (
            "`CONTRACTS.md` §3 names personal consumption",
            d["contract_conventions_section_names_personal_consumption"],
        ),
        (
            "`CONTRACTS.md` §3 names the pre-2027 credit",
            d["contract_conventions_section_names_the_pre_2027_credit"],
        ),
        (
            "A review-pack convention question asks about the credit",
            bool(d["review_pack_questions_on_the_credit"]),
        ),
        (
            "A committed text in force through 2026 names personal use or consumption",
            why["a_committed_text_in_force_through_2026_names_personal_use_or_consumption"],
        ),
        (
            "A legacy credit line is in a corpus excerpt",
            why["a_legacy_credit_line_is_in_a_corpus_excerpt"],
        ),
        (
            "The IPI law or its regulation is among the corpus sources",
            why["an_ipi_statute_is_among_the_corpus_sources"],
        ),
        (
            "The prompt of a moving item says which tax the prior-stage amount is",
            why["a_moving_item_prompt_says_which_tax_the_prior_stage_amount_is"],
        ),
    )
    out.extend(f"| {name} | {_yn(v)} |" for name, v in checks)

    out.append("\n## 2. Affected items\n")
    out.append(
        "Every T6 item of `dev` and `val_cal` dated through 2026 with `is_personal_consumption` "
        "true. `test_frozen` was not built; its items are not known. The review pack samples "
        f"`{d['review_pack_population_split']}` only.\n"
    )
    out.append(
        "| Split | Flag true through 2026 | Gold credit moves | Primary tax moves | "
        "Moving, no cited rule | Moving, in review pack | T7 steps with the flag through 2026 |"
    )
    out.append("|---|---:|---:|---:|---:|---:|---:|")
    for split in SPLITS:
        s = doc["affected_items"][split]
        out.append(
            f"| `{split}` | {s['t6_items_with_the_flag_through_2026']} | "
            f"{s['of_those_gold_credit_moves_with_the_flag']} | "
            f"{s['of_those_primary_tax_moves_with_the_flag']} | "
            f"{s['moving_items_with_no_cited_rule']} | {s['moving_items_in_review_pack']} | "
            f"{s['t7_steps_with_the_flag_through_2026']} |"
        )
    out.append(
        "\n| Item | Date | Regime | Kind | Prior-stage tax | Gold credit | Credit, flag false | "
        "Gold primary tax | Primary tax, flag false | Gold moves | In review pack |"
    )
    out.append("|---|---|---|---|---:|---:|---:|---:|---:|---|---|")
    for split in SPLITS:
        for r in doc["affected_items"][split]["items"]:
            moves = "yes" if r["gold_moves_with_the_flag"] else f"no ({r['why_the_flag_is_inert']})"
            pack = f"yes ({r['review_pack_part']})" if r["in_review_pack"] else "no"
            out.append(
                f"| `{r['task_id']}` | {r['as_of']} | `{r['regime']}` | {r['operation_kind']} | "
                f"{r['prior_stage_tax_paid_brl']} | {r['gold_recoverable_credit_brl']} | "
                f"{r['credit_with_the_flag_false_brl']} | {r['gold_primary_tax_brl']} | "
                f"{r['primary_tax_with_the_flag_false_brl']} | {moves} | {pack} |"
            )
    out.append(
        "\nA `dev` item in the review pack is read by the reviewer with the hypothesis in its "
        "prompt, as one of the sampled items; the pack asks no convention question on the credit "
        "(section 1), and no `val_cal` item is in it."
    )
    out.append(
        "\nAn item whose gold does not move carries the flag with no effect on any value; it is "
        "listed because option D of section 6 changes its facts."
    )

    t = doc["committed_text"]
    out.append("\n## 3. Committed text\n")
    out.append(
        "Lines of the archived Planalto pages (`data/planalto_archive/corpus/`, text in force as "
        "`scripts/statute_text.py` reads it), with the corpus rules whose excerpt prints the "
        "line. A line in no excerpt is not shown to any arm.\n"
    )
    for row in t["lines"]:
        rules = ", ".join(f"`{r}`" for r in row["in_the_excerpt_of_rules"]) or "none"
        out.append(f"- `{row['label']}` (`{row['archived_page']}`; in the excerpt of: {rules})")
        out.append(f"  > {row['line']}")
    out.append("\n| Archived page | Lines naming personal use or consumption |\n|---|---:|")
    out.extend(
        f"| `{k}` | {v['lines_naming_personal_use_or_consumption']} |"
        for k, v in t["archived_pages"].items()
    )
    out.append("\n| Corpus rule whose excerpt names it | Valid from |\n|---|---|")
    out.extend(f"| `{r}` | {dt} |" for r, dt in t["corpus_rules_whose_excerpt_names_it"].items())
    out.append(
        "\nLines of the archived LC 116/2003 on a credit of the tax: "
        f"{t['archived_iss_page_lines_on_a_credit_of_the_tax']}."
    )
    out.append(_TEXT_NOTE.rstrip("\n"))
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    doc = build()
    files = {OUT: json.dumps(doc, ensure_ascii=False, indent=1) + "\n", DOC: render(doc)}
    if args.check:
        stale = [p for p, text in files.items() if not p.exists() or p.read_text("utf-8") != text]
        for p in stale:
            print(f"{p.relative_to(ROOT)} is stale; run scripts/l4_credit_evidence.py")
        if not stale:
            print("the L4 manifest and packet are current")
        return 1 if stale else 0
    for p, text in files.items():
        p.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} and {DOC.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
