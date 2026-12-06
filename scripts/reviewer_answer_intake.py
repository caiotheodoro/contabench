#!/usr/bin/env python3
"""The machine side of an answer of the tax professional: the record it is written as, the
refusals, and what each answer mechanically does to the policies and the acquisition plan
(DECISIONS.md D201).

D151 wrote the questions of merit (L2/L3/L4) and D170 the questions about the sources, in
Portuguese, as generated documents. Neither wrote the machine path an answer would travel if
it ever arrived: there was no schema, no validator, no consequence engine, and no answer sheet
laid out one-to-one with the record. This script is that path. It decides nothing and it holds
no answer: the committed ledger `data/legal_archive/answer_ledger.json` is empty, and the
controls plant answers in a scratch directory only.

Four things, none of them a decision:

1. A question index. Every question of the two evidence manifests, cross-checked against the
   generated Portuguese documents: each identifier must head exactly one section of the right
   document, and the counts must match. An index entry carries the letters the question
   offers; `outra` is always offered, because both documents print that line for every
   question.
2. An answer ledger and its reader. `validate_record` refuses a question the index does not
   hold, a letter the question does not offer, a missing or empty provision (the dispositivo
   or fonte the professional is asked to cite), a malformed date, a duplicate answer, an
   unknown field, a float, and any string that names the blind review channel
   (`review_pack`/`data/review`): the reviewer answering questions of law must never touch the
   blinded pack, and the two channels do not meet in one record. Nothing is repaired.
3. A consequence engine. For the questions of merit, a policy of a finding survives exactly
   when every answered question of that finding is answered with a letter the committed
   survivorship matrix lists for the policy. An `outra` answer eliminates every offered
   policy of the finding: the engineer's answer space cannot represent the professional's
   reading, and the owner's only honest moves are to extend the space or to reject the answer,
   never to reinterpret it into a letter. For the questions about the sources, each answer
   triggers the acquisition obligations its `follows` line names. With the ledger empty every
   policy stands and no obligation is triggered, which is the tree as committed.
4. An answer sheet in Portuguese, generated from the same index, one-to-one with the record
   schema, so that a filled sheet transcribes into ledger records without invention.

    reviewer_answer_intake.py           write the packet, the ledger, and the two documents
    reviewer_answer_intake.py --check   rebuild and compare, validate the ledger; exit 1

No model is called, no network is used, no `test_frozen` item is built, `src/contabench` is
not imported, no answer is written, and no finding, policy, prompt or source file is decided
or edited.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "data" / "manifests" / "legal_l234_review_evidence.json"
PLAN = ROOT / "data" / "legal_archive" / "acquisition_plan.json"
DOC_MERIT = ROOT / "docs" / "LEGAL_L234_PERGUNTAS_AO_REVISOR.md"
DOC_SRC = ROOT / "docs" / "LEGAL_L234_PERGUNTAS_SOBRE_FONTES.md"
LEDGER_REL = "data/legal_archive/answer_ledger.json"
LEDGER = ROOT / LEDGER_REL
OUT = ROOT / "data" / "manifests" / "reviewer_answer_intake.json"
DOC = ROOT / "docs" / "REVIEWER_ANSWER_INTAKE.md"
SHEET = ROOT / "docs" / "LEGAL_L234_FOLHA_DE_RESPOSTAS.md"
DECISION = "DECISIONS.md D201"
SCHEMA_VERSION = 1
FINDINGS = ("L2", "L3", "L4")

# Strings no field of an answer record may carry: the blind review channel. The professional
# answering questions of law is never the blind reviewer of benchmark items, and a record
# that mentions the pack is the two channels meeting in one place, which the protocol forbids.
CHANNEL_SEPARATION = ("review_pack", "data/review")


class Refused(ValueError):
    """A file or record that is not read at all."""


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise Refused(f"duplicate_json_key: {key}")
        out[key] = value
    return out


def _no_float(text: str) -> Any:
    raise Refused(f"non_integer_number: {text}")


def strict_json(text: str) -> Any:
    """JSON with no repeated key, no float and no NaN. Nothing is repaired."""
    try:
        return json.loads(
            text, object_pairs_hook=_no_duplicates, parse_float=_no_float, parse_constant=_no_float
        )
    except json.JSONDecodeError as exc:
        raise Refused(f"not_json: {exc.msg}") from exc


def _serialized(obj: dict[str, Any]) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


# ---- the question index -------------------------------------------------------------------------


def _letters(n: int) -> list[str]:
    return [chr(ord("a") + i) for i in range(n)]


def question_index() -> dict[str, Any]:
    """Every question of the two evidence manifests, with the letters it offers.

    `outra` is not listed per question because both generated documents print that line for
    every question; the index records that once, and the reader treats `outra` as offered on
    every question.
    """
    evidence = strict_json(EVIDENCE.read_text("utf-8"))
    plan = strict_json(PLAN.read_text("utf-8"))
    entries: dict[str, dict[str, Any]] = {}

    for q in evidence["questions"]["questions"]:
        letters = sorted(q["answers"])
        entries[q["id"]] = {
            "id": q["id"],
            "kind": "merit",
            "finding": q["finding"],
            "letters": letters,
            "text_pt": q["pt"],
            "alternatives_pt": {letter: q["answers"][letter]["pt"] for letter in letters},
            "document": DOC_MERIT.relative_to(ROOT).as_posix(),
        }

    sq = plan["questions"]
    for q in sq["general"]:
        entries[q["id"]] = {
            "id": q["id"],
            "kind": "source",
            "section": "general",
            "letters": _letters(len(q["answers"])),
            "text_pt": q["text"],
            "alternatives_pt": dict(zip(_letters(len(q["answers"])), q["answers"], strict=True)),
            "document": DOC_SRC.relative_to(ROOT).as_posix(),
        }
    for section in ("acts", "vetoed_lines", "delegated"):
        for group in sq[section]:
            for q in group["questions"]:
                entries[q["id"]] = {
                    "id": q["id"],
                    "kind": "source",
                    "section": section,
                    "target": group["target"],
                    "letters": _letters(len(q["answers"])),
                    "text_pt": q["text"],
                    "alternatives_pt": dict(
                        zip(_letters(len(q["answers"])), q["answers"], strict=True)
                    ),
                    "document": DOC_SRC.relative_to(ROOT).as_posix(),
                }

    if len(entries) != sum(1 for _ in entries):
        raise Refused("duplicate question id across the two manifests")
    return {
        "n_questions": len(entries),
        "n_merit": sum(e["kind"] == "merit" for e in entries.values()),
        "n_source": sum(e["kind"] == "source" for e in entries.values()),
        "outra_is_offered_on_every_question": True,
        "questions": entries,
    }


def doc_crosscheck(index: dict[str, Any]) -> dict[str, Any]:
    """Each question identifier heads exactly one section of the right generated document.

    A question the document does not print cannot be answered, and a section of the document
    the index does not hold would be a question with no machine consequence; either is a
    defect of the tree, reported here rather than repaired.
    """
    problems: list[str] = []
    per_doc: dict[str, Any] = {}
    for doc_path, kind in ((DOC_MERIT, "merit"), (DOC_SRC, "source")):
        text = doc_path.read_text("utf-8")
        headings = re.findall(r"(?m)^#{3,4} (`?)([A-Z][A-Za-z0-9-]+)\1\s*$", text)
        heading_ids = [h[1] for h in headings]
        ids = sorted(q["id"] for q in index["questions"].values() if q["kind"] == kind)
        missing_in_doc = [q for q in ids if q not in heading_ids]
        # Headings that are question identifiers of this index but in the wrong document.
        foreign = [q for q in ids if q in heading_ids and heading_ids.count(q) != 1]
        duplicated = [q for q in ids if heading_ids.count(q) > 1]
        for q in missing_in_doc:
            problems.append(f"{q}: the index holds it and {doc_path.name} does not print it")
        for q in duplicated:
            problems.append(f"{q}: printed more than once in {doc_path.name}")
        for q in foreign:
            problems.append(f"{q}: not headed exactly once in {doc_path.name}")
        rel = doc_path.relative_to(ROOT).as_posix()
        per_doc[rel] = {
            "n_questions_of_the_index": len(ids),
            "n_question_headings_printed": sum(heading_ids.count(q) for q in ids),
            "every_question_printed_exactly_once": not (missing_in_doc or duplicated or foreign),
        }
    return {"documents": per_doc, "problems": problems}


# ---- the answer ledger --------------------------------------------------------------------------

RECORD_FIELDS = (
    "question",
    "alternative",
    "other_text",
    "provision",
    "answered_on",
    "provenance",
    "decision",
)
REQUIRED_FIELDS = ("question", "alternative", "provision", "answered_on", "provenance", "decision")

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DECISION = re.compile(r"^D\d{3,}$")
_LETTER = re.compile(r"^[a-z]$")


def empty_ledger() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "what": "Answers of the tax professional to the questions of docs/LEGAL_L234_PERGUNTAS"
        "_AO_REVISOR.md and docs/LEGAL_L234_PERGUNTAS_SOBRE_FONTES.md, one record per answered "
        "question, written by the operator from the professional's filled sheet "
        "(docs/LEGAL_L234_FOLHA_DE_RESPOSTAS.md) under a dated decision entry. Read by "
        "scripts/reviewer_answer_intake.py. Empty: no professional has been asked, and an "
        "answer here is evidence for the owner's decision, never the decision itself.",
        "records": [],
    }


def _check_channel_separation(value: Any, where: str) -> None:
    if isinstance(value, str):
        for needle in CHANNEL_SEPARATION:
            if needle in value:
                raise Refused(f"{where}: names the blind review channel ({needle!r})")
    elif isinstance(value, dict):
        for key, val in value.items():
            _check_channel_separation(key, where)
            _check_channel_separation(val, where)
    elif isinstance(value, list):
        for val in value:
            _check_channel_separation(val, where)


def validate_record(rec: Any, index: dict[str, Any], where: str = "record") -> list[str]:
    """What one answer record must carry. Raises Refused; returns nothing on success."""
    if not isinstance(rec, dict):
        raise Refused(f"{where}: not an object")
    for key in rec:
        if key not in RECORD_FIELDS:
            raise Refused(f"{where}: unknown field {key!r}")
    for key in REQUIRED_FIELDS:
        if key not in rec:
            raise Refused(f"{where}: missing field {key!r}")
        if not isinstance(rec[key], str) or not rec[key].strip():
            raise Refused(f"{where}: field {key!r} empty or not a string")
    _check_channel_separation(rec, where)

    qid = rec["question"]
    entry = index["questions"].get(qid)
    if entry is None:
        raise Refused(f"{where}: question {qid!r} is not in the index")
    alt = rec["alternative"]
    if alt != "outra":
        if not _LETTER.match(alt):
            raise Refused(f"{where}: alternative {alt!r} is not a letter and not 'outra'")
        if alt not in entry["letters"]:
            raise Refused(f"{where}: question {qid} does not offer alternative {alt!r}")
        if "other_text" in rec:
            raise Refused(f"{where}: other_text with a lettered alternative")
    else:
        if not isinstance(rec.get("other_text"), str) or not rec.get("other_text", "").strip():
            raise Refused(f"{where}: 'outra' without the other text")

    if not _DATE.match(rec["answered_on"]):
        raise Refused(f"{where}: answered_on is not YYYY-MM-DD")
    try:
        date.fromisoformat(rec["answered_on"])
    except ValueError as exc:
        # The stdlib's detailed message is interpreter-version-dependent (Python 3.15 names
        # the exact day/month range; earlier interpreters use a generic wording). A generated
        # control manifest cannot carry that implementation detail without going stale on one
        # side of the hosted matrix, so the refusal itself is canonical.
        raise Refused(f"{where}: answered_on is not a date") from exc
    if not _DECISION.match(rec["decision"]):
        raise Refused(f"{where}: decision {rec['decision']!r} is not a decision identifier")
    return []


def read_ledger(root: Path) -> dict[str, Any]:
    path = root / LEDGER_REL
    if not path.exists():
        return empty_ledger()
    ledger = strict_json(path.read_text("utf-8"))
    if not isinstance(ledger, dict) or not isinstance(ledger.get("records"), list):
        raise Refused(f"{LEDGER_REL}: not a ledger object with a records list")
    return ledger


def validate_ledger(ledger: dict[str, Any], index: dict[str, Any]) -> list[str]:
    """Validate every record; a refused record is a problem string, never a repaired one."""
    problems: list[str] = []
    seen: set[str] = set()
    for i, rec in enumerate(ledger.get("records", [])):
        where = f"record {i}"
        try:
            validate_record(rec, index, where)
        except Refused as exc:
            problems.append(str(exc))
            continue
        if rec["question"] in seen:
            problems.append(
                f"record {i}: question {rec['question']} is answered twice; a correction "
                "protocol does not exist and is an open operator question"
            )
        seen.add(rec["question"])
    return problems


# ---- the consequence engine ---------------------------------------------------------------------


def consequences(ledger: dict[str, Any], index: dict[str, Any]) -> dict[str, Any]:
    """What the answers mechanically do. Empty ledger: every policy stands, nothing triggered.

    A policy of a finding survives exactly when every answered question of that finding is
    answered with a letter the committed survivorship matrix of D151 lists for it. The matrix
    is read from the committed evidence manifest; nothing here re-derives it. An `outra`
    answer matches no letter, so it eliminates every offered policy of the finding: the answer
    space cannot represent the professional's reading, and the packet says so rather than
    interpreting the answer into a letter.
    """
    evidence = strict_json(EVIDENCE.read_text("utf-8"))
    plan = strict_json(PLAN.read_text("utf-8"))
    standing = evidence["questions"]["answers_that_leave_a_policy_standing"]
    merit_by_id = {q["id"]: q for q in evidence["questions"]["questions"]}

    answers: dict[str, dict[str, Any]] = {}
    for rec in ledger.get("records", []):
        try:
            validate_record(rec, index)
        except Refused:
            continue
        answers[rec["question"]] = rec

    per_finding: dict[str, Any] = {}
    for finding in FINDINGS:
        answered = {
            q: r for q, r in answers.items() if merit_by_id.get(q, {}).get("finding") == finding
        }
        policies: dict[str, Any] = {}
        for policy, consistent in standing[finding].items():
            eliminated_by = []
            for qid, rec in answered.items():
                token = f"{qid}({rec['alternative']})"
                if token not in consistent:
                    eliminated_by.append(token)
            policies[policy] = {
                "stands": not eliminated_by,
                "eliminated_by": eliminated_by,
            }
        needs = sorted(
            {
                merit_by_id[q]["answers"][r["alternative"]]["needs"]
                for q, r in answered.items()
                if r["alternative"] in merit_by_id[q]["answers"]
            }
        )
        outra = sorted(q for q, r in answered.items() if r["alternative"] == "outra")
        per_finding[finding] = {
            "n_answered": len(answered),
            "policies": policies,
            "policies_standing": sorted(p for p, v in policies.items() if v["stands"]),
            "needs_the_answered_alternatives_carry": needs,
            "outra_answers_that_no_offered_policy_represents": outra,
        }

    # Source questions: obligations are the follows line of the answered alternative.
    source_follows: dict[str, dict[str, str]] = {}
    sq = plan["questions"]
    for q in sq["general"]:
        source_follows[q["id"]] = dict(zip(_letters(len(q["answers"])), q["follows"], strict=True))
    for section in ("acts", "vetoed_lines", "delegated"):
        for group in sq[section]:
            for q in group["questions"]:
                source_follows[q["id"]] = dict(
                    zip(_letters(len(q["answers"])), q["follows"], strict=True)
                )
    obligations: list[dict[str, str]] = []
    outra_source: list[str] = []
    for qid, rec in sorted(answers.items()):
        if qid not in source_follows:
            continue
        if rec["alternative"] == "outra":
            outra_source.append(qid)
            continue
        follows = source_follows[qid].get(rec["alternative"])
        if follows:
            obligations.append(
                {"question": qid, "alternative": rec["alternative"], "follows": follows}
            )

    return {
        "n_answers": len(answers),
        "merit": per_finding,
        "source": {
            "obligations_triggered": obligations,
            "outra_answers_with_no_mapped_follows": outra_source,
        },
        "reading": "with no answer recorded every policy of every finding stands and no "
        "acquisition obligation is triggered, which decides nothing: the professional has "
        "not been asked",
    }


# ---- controls -----------------------------------------------------------------------------------


def controls(index: dict[str, Any]) -> dict[str, Any]:
    """Answers planted in a scratch directory: one that stands, and ones the reader must refuse.

    Every record is synthetic and written by this script; none is an answer of a professional.
    """
    results: list[dict[str, Any]] = []

    def valid_merit() -> dict[str, Any]:
        return {
            "question": "L2-1",
            "alternative": "a",
            "provision": "art. planted, da Lei Complementar nº 000/0000 (planting, not law)",
            "answered_on": "2026-01-01",
            "provenance": "planted control written by scripts/reviewer_answer_intake.py",
            "decision": "D000",
        }

    def expect_refused(name: str, mutate: Any, expect: str) -> None:
        rec = valid_merit()
        if mutate is not None:
            mutate(rec)
        try:
            validate_record(rec, index, "planted")
            results.append({"control": name, "held": False, "problem": "accepted"})
        except Refused as exc:
            results.append({"control": name, "held": expect in str(exc), "problem": str(exc)})

    # A valid planted answer is accepted and moves the consequences as the matrix says.
    rec = valid_merit()
    try:
        validate_record(rec, index, "planted")
        ledger = empty_ledger()
        ledger["records"] = [rec]
        with tempfile.TemporaryDirectory():
            cons = consequences(ledger, index)
        l2 = cons["merit"]["L2"]
        held = (
            l2["policies_standing"] == ["is_only"]
            and cons["n_answers"] == 1
            and "the provision cited" in " ".join(l2["needs_the_answered_alternatives_carry"])
        )
        results.append(
            {
                "control": "valid_planted_answer_moves_consequences",
                "held": held,
                "problem": "" if held else json.dumps(l2["policies_standing"]),
            }
        )
    except Refused as exc:
        results.append(
            {
                "control": "valid_planted_answer_moves_consequences",
                "held": False,
                "problem": str(exc),
            }
        )

    # An 'outra' answer eliminates every offered policy of the finding.
    rec_outra = valid_merit()
    rec_outra["alternative"] = "outra"
    rec_outra["other_text"] = "planted reading the offered letters do not carry"
    try:
        validate_record(rec_outra, index, "planted")
        ledger = empty_ledger()
        ledger["records"] = [rec_outra]
        cons = consequences(ledger, index)
        held = cons["merit"]["L2"]["policies_standing"] == [] and cons["merit"]["L2"][
            "outra_answers_that_no_offered_policy_represents"
        ] == ["L2-1"]
        results.append(
            {
                "control": "outra_answer_eliminates_every_offered_policy",
                "held": held,
                "problem": "" if held else json.dumps(cons["merit"]["L2"]["policies_standing"]),
            }
        )
    except Refused as exc:
        results.append(
            {
                "control": "outra_answer_eliminates_every_offered_policy",
                "held": False,
                "problem": str(exc),
            }
        )

    expect_refused("unknown_question", lambda r: r.update(question="L9-9"), "not in the index")
    expect_refused("alternative_not_a_letter", lambda r: r.update(alternative="1"), "not a letter")
    expect_refused("letter_not_offered", lambda r: r.update(alternative="z"), "does not offer")
    expect_refused(
        "letter_the_question_does_not_offer",
        lambda r: (r.update(question="L2-3"), r.update(alternative="e")),
        "does not offer",
    )
    expect_refused("empty_provision", lambda r: r.update(provision=" "), "provision")
    expect_refused("bad_date", lambda r: r.update(answered_on="01/01/2026"), "YYYY-MM-DD")
    expect_refused("not_a_date", lambda r: r.update(answered_on="2026-02-30"), "not a date")
    expect_refused("unknown_field", lambda r: r.update(extra="x"), "unknown field")
    expect_refused("missing_field", lambda r: r.pop("provenance"), "missing field")
    expect_refused(
        "outra_without_text", lambda r: r.update(alternative="outra"), "without the other text"
    )
    expect_refused(
        "other_text_with_letter", lambda r: r.update(other_text="x"), "with a lettered alternative"
    )
    expect_refused(
        "names_the_review_pack",
        lambda r: r.update(provision="see data/manifests/review_pack/items.json"),
        "blind review channel",
    )
    expect_refused(
        "names_data_review",
        lambda r: r.update(provenance="transcribed beside data/review/intake"),
        "blind review channel",
    )
    expect_refused("decision_not_an_identifier", lambda r: r.update(decision="none"), "decision")

    # Duplicate answers are refused at the ledger level.
    ledger = empty_ledger()
    ledger["records"] = [valid_merit(), valid_merit()]
    dup = validate_ledger(ledger, index)
    results.append(
        {
            "control": "duplicate_answer_refused_at_the_ledger",
            "held": any("answered twice" in p for p in dup),
            "problem": json.dumps(dup) if not any("answered twice" in p for p in dup) else "",
        }
    )
    return {
        "every_answer_is_planted_and_synthetic": True,
        "n_controls": len(results),
        "expectations_held": sum(r["held"] for r in results),
        "results": results,
    }


# ---- the packet ---------------------------------------------------------------------------------


def build() -> dict[str, Any]:
    index = question_index()
    cross = doc_crosscheck(index)
    ledger = read_ledger(ROOT)
    problems = validate_ledger(ledger, index)
    cons = consequences(ledger, index) if not problems else None
    ctl = controls(index)
    return {
        "schema_version": str(SCHEMA_VERSION),
        "what": "The machine path an answer of the tax professional would travel: the question "
        "index of the two evidence manifests cross-checked against the generated Portuguese "
        "documents, the answer-ledger schema and its refusals, the consequence engine over "
        "the survivorship matrix of D151 and the follows lines of D170, and the answer sheet "
        "laid out one-to-one with the record. Written by scripts/reviewer_answer_intake.py.",
        "decision": DECISION,
        "issue": 32,
        "extends": ["DECISIONS.md D151", "DECISIONS.md D170", "DECISIONS.md D182"],
        "decides_nothing": True,
        "an_answer_is_in_the_tree": bool(ledger["records"]),
        "asks_no_professional": True,
        "fetches_nothing": True,
        "calls_no_model": True,
        "edits_no_source_file": True,
        "part_of_the_blind_review_pack": False,
        "reads": {
            "merit_questions": EVIDENCE.relative_to(ROOT).as_posix(),
            "source_questions": PLAN.relative_to(ROOT).as_posix(),
            "documents": [
                DOC_MERIT.relative_to(ROOT).as_posix(),
                DOC_SRC.relative_to(ROOT).as_posix(),
            ],
            "ledger": LEDGER_REL,
        },
        "index": {
            "n_questions": index["n_questions"],
            "n_merit": index["n_merit"],
            "n_source": index["n_source"],
            "outra_is_offered_on_every_question": True,
            "questions": index["questions"],
        },
        "document_crosscheck": cross,
        "schema": {
            "record_fields": list(RECORD_FIELDS),
            "required": list(REQUIRED_FIELDS),
            "alternative": "a letter the question offers, or 'outra' with other_text",
            "provision": "the dispositivo or fonte the professional cites; never empty",
            "answered_on": "YYYY-MM-DD; several source questions depend on acts that may be "
            "edited after the answer",
            "provenance": "how the answer reached the tree, e.g. operator transcription of "
            "the professional's filled sheet",
            "decision": "the dated decision entry that records the intake",
            "channel_separation": "no field may name " + " or ".join(CHANNEL_SEPARATION),
            "one_answer_per_question": "a duplicate is refused; a correction protocol does "
            "not exist and is an open operator question",
        },
        "ledger_problems": problems,
        "consequences": cons,
        "controls": ctl,
        "known_limits": [
            "The consequence engine is an engineer's mapping, read from the committed "
            "manifests; it is not a reading of the law, and a survivorship it computes is "
            "evidence for the owner's decision, never the decision.",
            "The letters of a source question are positional in the order the acquisition "
            "plan prints them; the generated sheet prints them in the same order.",
            "An answer does not fetch an act, edit a source file or change a policy by "
            "itself; every consequence waits on a dated decision entry of the owner.",
            "No professional has been asked and no answer exists; the only answers ever "
            "exercised here are the planted synthetic records of the controls.",
            "A correction of a recorded answer has no protocol; whether one is needed, and "
            "what it is, is an open operator question.",
        ],
    }


# ---- the documents ------------------------------------------------------------------------------


def render(packet: dict[str, Any]) -> str:
    cons = packet["consequences"]
    lines = [
        "# The intake path of a professional answer",
        "",
        "Generated by `scripts/reviewer_answer_intake.py` (`make reviewer-answer-intake`) from",
        "`data/manifests/reviewer_answer_intake.json`; do not edit by hand. Record:",
        f"`{packet['decision']}`, `ISSUES.md` issue {packet['issue']}.",
        "",
        "The questions of merit (D151) and the questions about the sources (D170) exist as",
        "generated Portuguese documents. This packet is the machine path an answer would",
        "travel if a tax professional ever answered them. **No professional has been asked,",
        "no answer exists, and nothing is decided.** The committed ledger",
        f"`{packet['reads']['ledger']}` is empty. Every answer exercised anywhere in this",
        "packet is a planted synthetic control.",
        "",
        "## The question index",
        "",
        f"- questions of merit (L2/L3/L4): **{packet['index']['n_merit']}**",
        f"- questions about the sources: **{packet['index']['n_source']}**",
        f"- total: **{packet['index']['n_questions']}**, each printed exactly once in its",
        "  generated document (the cross-check is in the manifest; a mismatch is a defect of",
        "  the tree, not something this packet repairs)",
        "- `outra` (other) is offered on every question, because both documents print that",
        "  line for every question",
        "",
        "## The record",
        "",
        "One record per answered question:",
        "",
        "```json",
        json.dumps(
            {
                "question": "L2-1",
                "alternative": "a letter the question offers, or 'outra'",
                "other_text": "required with 'outra', forbidden with a letter",
                "provision": "the dispositivo or fonte the professional cites (never empty)",
                "answered_on": "YYYY-MM-DD",
                "provenance": "how the answer reached the tree",
                "decision": "D0NN — the dated entry recording the intake",
            },
            indent=2,
            ensure_ascii=False,
        ),
        "```",
        "",
        "The reader refuses, and never repairs: a question the index does not hold, a letter",
        "the question does not offer, an empty provision, a malformed date, a duplicate",
        "answer, an unknown field, a float, and any string naming the blind review channel",
        "(`review_pack`, `data/review`). The professional answering questions of law is never",
        "the blind reviewer of benchmark items; the two channels do not meet in one record.",
        "A correction of a recorded answer has no protocol: whether one is needed, and what",
        "it is, is an open operator question.",
        "",
        "## What an answer mechanically does",
        "",
    ]
    if cons is not None:
        lines += [
            f"Answers recorded: **{cons['n_answers']}**.",
            "",
            "| finding | answered | policies standing |",
            "|---|---|---|",
        ]
        for finding in FINDINGS:
            f = cons["merit"][finding]
            standing = ", ".join(f["policies_standing"]) if f["policies_standing"] else "— none —"
            lines.append(f"| {finding} | {f['n_answered']} | {standing} |")
        lines += [
            "",
            "A policy survives exactly when every answered question of its finding is answered",
            "with a letter the survivorship matrix of D151 lists for it. An `outra` answer",
            "matches no letter, so it eliminates every offered policy of the finding: the",
            "answer space cannot represent the professional's reading, and the owner's only",
            "honest moves are to extend the space or to reject the answer — never to",
            "reinterpret it into a letter. For the questions about the sources, each answered",
            "alternative triggers the acquisition obligations its `follows` line names; with",
            f"the ledger empty, **{len(cons['source']['obligations_triggered'])}** obligations",
            "are triggered.",
            "",
            "With no answer recorded, every policy of every finding stands and no obligation",
            "is triggered. That is not a decision: it is the tree before the professional is",
            "asked.",
            "",
        ]
    lines += [
        "## The controls",
        "",
        f"{packet['controls']['expectations_held']} of {packet['controls']['n_controls']} "
        "planted expectations hold:",
        "",
        "| control | held |",
        "|---|---|",
    ]
    for r in packet["controls"]["results"]:
        lines.append(f"| `{r['control']}` | {'yes' if r['held'] else '**NO**'} |")
    lines += [
        "",
        "## What this packet is not",
        "",
    ]
    for limit in packet["known_limits"]:
        lines.append(f"- {limit}")
    lines += [
        "",
        "The answer sheet the professional fills is `docs/LEGAL_L234_FOLHA_DE_RESPOSTAS.md`,",
        "generated from the same index, one-to-one with the record. It is not part of the",
        "blind review pack, which is unchanged.",
        "",
    ]
    return "\n".join(lines)


def render_sheet(packet: dict[str, Any]) -> str:
    index = packet["index"]["questions"]
    merit = sorted((q for q in index.values() if q["kind"] == "merit"), key=lambda q: q["id"])
    source_general = sorted(
        (q for q in index.values() if q["kind"] == "source" and q["section"] == "general"),
        key=lambda q: q["id"],
    )
    source_other = sorted(
        (q for q in index.values() if q["kind"] == "source" and q["section"] != "general"),
        key=lambda q: q["id"],
    )
    lines = [
        "# Folha de respostas: achados L2, L3 e L4 e perguntas sobre as fontes",
        "",
        "Gerada por `scripts/reviewer_answer_intake.py` (`make reviewer-answer-intake`) a",
        "partir do mesmo índice de `data/manifests/reviewer_answer_intake.json`; não editar",
        f"à mão. Registro: `{packet['decision']}`, `ISSUES.md` item {packet['issue']}.",
        "",
        "Esta folha não afirma o que a lei determina. As perguntas foram redigidas por um",
        "engenheiro e ainda não foram lidas por um profissional. O texto de cada pergunta é",
        "o dos documentos gerados `docs/LEGAL_L234_PERGUNTAS_AO_REVISOR.md` e",
        "`docs/LEGAL_L234_PERGUNTAS_SOBRE_FONTES.md`, que trazem os trechos arquivados em",
        "que cada uma se apoia; esta folha não os repete e deve ser respondida com esses",
        "documentos à mão. Esta folha não faz parte do pacote de revisão cega",
        "(`data/manifests/review_pack/`), que não foi alterado.",
        "",
        "Como responder: marque uma alternativa por pergunta, indique o dispositivo (ato,",
        "artigo, parágrafo, inciso) ou a fonte que sustenta a resposta e, se nenhuma",
        "alternativa servir, escreva a sua na linha 'Outra resposta'. Informe a data da",
        "resposta: várias perguntas dependem de atos que podem ser editados depois. Uma",
        "resposta não altera o benchmark por si: a decisão é do responsável pelo projeto,",
        "em registro datado. Responda apenas as perguntas que preferir; uma pergunta sem",
        "resposta é simplesmente não respondida.",
        "",
        "Data da resposta:",
        "",
        "Nome ou identificação do respondente (como deve constar da proveniência do registro):",
        "",
        "## Parte 1. Perguntas de mérito (L2, L3, L4)",
        "",
    ]

    def emit(q: dict[str, Any]) -> None:
        lines.append(f"### {q['id']}")
        lines.append("")
        lines.append(q["text_pt"])
        lines.append("")
        for letter in q["letters"]:
            lines.append(f"- ( ) ({letter}) {q['alternatives_pt'][letter]}")
        lines.append("- ( ) Outra resposta:")
        lines.append("")
        lines.append("Dispositivo ou fonte:")
        lines.append("")

    for q in merit:
        emit(q)
    lines += [
        "## Parte 2. Perguntas gerais sobre as fontes",
        "",
    ]
    for q in source_general:
        emit(q)
    lines += [
        "## Parte 3. Perguntas sobre os atos, as mensagens de veto e as remissões",
        "",
        "Os endereços indicados nos documentos de perguntas foram extraídos de links das",
        "páginas arquivadas e não foram acessados; não se afirma que existam nem que",
        "contenham o ato.",
        "",
    ]
    for q in source_other:
        emit(q)
    return "\n".join(lines)


# ---- write and check ----------------------------------------------------------------------------


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")


def write_all() -> None:
    packet = build()
    _write(OUT, _serialized(packet))
    if not LEDGER.exists():
        _write(LEDGER, _serialized(empty_ledger()))
    _write(DOC, render(packet))
    _write(SHEET, render_sheet(packet))


def check() -> list[str]:
    problems: list[str] = []
    try:
        packet = build()
    except Refused as exc:
        return [f"refused: {exc}"]
    for path, text in (
        (OUT, _serialized(packet)),
        (DOC, render(packet)),
        (SHEET, render_sheet(packet)),
    ):
        if not path.exists():
            problems.append(
                f"{path.relative_to(ROOT)} does not exist; run make reviewer-answer-intake"
            )
        elif path.read_text("utf-8") != text:
            problems.append(
                f"{path.relative_to(ROOT)} is not what this tree gives; run make reviewer-answer-intake"
            )
    if not LEDGER.exists():
        problems.append(f"{LEDGER_REL} does not exist; run make reviewer-answer-intake")
    else:
        try:
            ledger = read_ledger(ROOT)
            problems.extend(validate_ledger(ledger, packet["index"]))
        except Refused as exc:
            problems.append(f"{LEDGER_REL} refused: {exc}")
    for r in packet["controls"]["results"]:
        if not r["held"]:
            problems.append(f"control {r['control']} does not hold: {r['problem']}")
    problems.extend(packet["document_crosscheck"]["problems"])
    problems.extend(packet["ledger_problems"])
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        problems = check()
        if problems:
            for p in problems:
                print(p, file=sys.stderr)
            return 1
        print("reviewer answer intake is current; no answer recorded; nothing decided")
        return 0
    write_all()
    print("wrote the packet, the ledger and the two documents; no answer recorded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
