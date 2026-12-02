"""Score blind reviewer answers against gold, list what needs resolving, and bound the error.

Three steps, each a pure function of committed files:

1. `parse_response` reads one reviewer's file strictly. Nothing is repaired: a comma decimal, a
   code without its leading zero, an unknown key or a missing item is an error listed for the
   reviewer to correct.
2. `compare` puts every reviewer beside the gold. An item is `concordant` only if every reviewer
   answered every field as the gold has it and nobody objected. Every other item is `open`.
3. `build_report` reads an adjudication file, if there is one, and counts. An open item is a
   gold error unless it was adjudicated `gold_right`, by a verdict that cites a `DECISIONS.md`
   entry, and unless at least `MIN_PROFESSIONAL_REVIEWERS` reviewers examined it blind. The
   bound is computed on the random part only (`validators/error_bound.py`).

The report says whether its reviewers were professionals. A file written by a test fixture
produces a report that says it is not a professional review and whose gate is closed.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from functools import lru_cache
from itertools import combinations
from typing import Any

from contabench.eval.loss import ACCURACY_TOLERANCE_BRL, _norm_field
from contabench.schema import TaskInstance
from contabench.validators.error_bound import bound_report
from contabench.validators.review_pack import (
    CONVENTION_ANSWERS,
    CONVENTION_QUESTIONS,
    CREDENTIAL_KINDS,
    FAIXA_RANGE,
    FIELD_SPECS,
    GATE_CONFIDENCE,
    GATE_UPPER_BOUND_BELOW,
    ITEM_STATUSES,
    MIN_PROFESSIONAL_REVIEWERS,
    OBJECTION_KINDS,
    REVIEWER_KINDS,
    SCHEMA_VERSION,
    ReviewPack,
    gold_item_sha256,
)

VERDICTS: tuple[str, ...] = ("gold_right", "gold_wrong", "item_defective")
CONVENTION_VERDICTS: tuple[str, ...] = ("convention_stands", "convention_changed")
_DECISION_REF = re.compile(r"D\d{3}")
_RESPONSE_KEYS = {"schema_version", "pack_items_sha256", "reviewer", "conventions", "items"}
_REVIEWER_KEYS = {
    "slot",
    "reviewer_kind",
    "credential_kind",
    "pseudonym",
    "attests_blind_and_independent",
    "date_completed",
}
_ITEM_KEYS = {"review_id", "status", "answers", "objection", "legal_basis_pt", "notes_pt"}


class ReviewInputError(ValueError):
    """A response or adjudication file that cannot be scored. Carries every problem found."""

    def __init__(self, source: str, problems: Sequence[str]) -> None:
        self.source = source
        self.problems = list(problems)
        super().__init__(f"{source}: {len(self.problems)} problem(s)\n" + "\n".join(self.problems))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _loads(text: str, source: str) -> Any:
    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [key for key, _ in pairs]
        if len(set(keys)) != len(keys):
            raise ValueError(f"duplicate key among {sorted(keys)}")
        return dict(pairs)

    def no_constant(name: str) -> Any:
        raise ValueError(f"{name} is not a value")

    try:
        return json.loads(
            text, object_pairs_hook=no_duplicates, parse_float=Decimal, parse_constant=no_constant
        )
    except ValueError as exc:
        raise ReviewInputError(source, [f"not valid JSON: {exc}"]) from exc


def field_value_problem(name: str, value: Any) -> str | None:
    """Why `value` is not an acceptable answer for field `name`, or None. `None` is acceptable."""
    spec = FIELD_SPECS[name]
    if value is None:
        return None
    if spec.kind in ("money", "code"):
        if not isinstance(value, str) or re.fullmatch(spec.pattern or "", value, re.ASCII) is None:
            return f"expected text matching {spec.pattern}, got {value!r}"
    elif spec.kind == "bool":
        if not isinstance(value, bool):
            return f"expected true or false, got {value!r}"
    elif spec.kind == "int":
        if isinstance(value, bool) or not isinstance(value, int) or value not in FAIXA_RANGE:
            return f"expected an integer from {FAIXA_RANGE.start} to {FAIXA_RANGE.stop - 1}, got {value!r}"
    elif spec.kind == "code_list":
        if not isinstance(value, list) or any(
            not isinstance(v, str) or v not in (spec.vocabulary or ()) for v in value
        ):
            return f"expected a list of codes from the item's ALVO, got {value!r}"
        if len(set(value)) != len(value):
            return f"a code is repeated: {value!r}"
    return None


def field_agrees(name: str, answer: Any, gold: Any) -> bool:
    """Whether an answer equals gold as the scorer compares: R$ 0.05 on amounts, else exact."""
    if answer is None:
        return False
    if FIELD_SPECS[name].kind == "money":
        return abs(Decimal(answer) - Decimal(str(gold))) <= ACCURACY_TOLERANCE_BRL
    return _norm_field(answer) == _norm_field(gold)


def answers_agree(name: str, left: Any, right: Any) -> bool:
    if left is None or right is None:
        return False
    return field_agrees(name, left, right)


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_REGISTRATION_WORD = re.compile(r"\b(?:CRC|OAB|CPF|CNPJ)\b", re.IGNORECASE)
# "CRC-SP 123456/O-7", "CRC 1SP123456/O-7", "OAB/SP 123.456"; not "OAB, Lei 8.906/1994"
_REGISTRATION_NUMBER = re.compile(
    r"\b(?:CRC|OAB)\b[^\n\d]{0,12}(?:\d[A-Za-z]{2})?\d{3,}", re.IGNORECASE
)
_CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
_DIGIT_SEPARATORS = re.compile(r"[\s.\-/()]")


def _plain(text: str) -> str:
    """Compatibility forms folded, so a full-width `@` or digit reads as the ASCII one."""
    return unicodedata.normalize("NFKC", text)


def pseudonym_identifies(value: str) -> bool:
    """Whether a pseudonym is shaped like an e-mail address, a registration or a long number.

    Digits are counted with separators removed, so a formatted CPF or a telephone number is a
    long number. A name written out is not detected: no program can tell a name from a nickname.
    """
    text = _plain(value)
    return bool(
        _EMAIL.search(text)
        or _REGISTRATION_WORD.search(text)
        or re.search(r"\d{5,}", _DIGIT_SEPARATORS.sub("", text))
    )


def pseudonym_key(value: str) -> str:
    """What two pseudonyms are compared by: case, width and spacing do not make a second person."""
    return " ".join(_plain(value).casefold().split())


def identifier_flags(texts: Sequence[tuple[str, str]]) -> list[str]:
    """Places where a free text carries an e-mail address, a CRC or OAB number or a CPF."""
    flags = []
    for where, raw in texts:
        text = _plain(raw)
        if _EMAIL.search(text):
            flags.append(f"{where}: an e-mail address")
        if _REGISTRATION_NUMBER.search(text):
            flags.append(f"{where}: a CRC or OAB registration number")
        if _CPF.search(text):
            flags.append(f"{where}: a number written as a CPF")
    return flags


def _text_or_none(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() != "")


def parse_response(text: str, pack: ReviewPack, source: str = "response") -> dict[str, Any]:
    """One reviewer's file, checked against the pack. Raises with every problem, repairs none."""
    data = _loads(text, source)
    problems: list[str] = []
    if not isinstance(data, dict) or set(data) != _RESPONSE_KEYS:
        raise ReviewInputError(source, [f"top-level keys must be {sorted(_RESPONSE_KEYS)}"])
    if data["schema_version"] != SCHEMA_VERSION:
        problems.append(f"schema_version must be {SCHEMA_VERSION!r}")
    if data["pack_items_sha256"] != pack.manifest["files"]["items.jsonl"]["sha256"]:
        problems.append("pack_items_sha256 is not this pack's: the answers are to another pack")

    reviewer = data["reviewer"]
    if not isinstance(reviewer, dict) or set(reviewer) != _REVIEWER_KEYS:
        raise ReviewInputError(source, [f"reviewer keys must be {sorted(_REVIEWER_KEYS)}"])
    slot = reviewer["slot"]
    if not isinstance(slot, str) or slot not in pack.manifest["reviewers"]:
        raise ReviewInputError(source, [f"reviewer.slot {slot!r} is not a slot of this pack"])
    if reviewer["reviewer_kind"] not in REVIEWER_KINDS:
        problems.append(f"reviewer.reviewer_kind must be one of {list(REVIEWER_KINDS)}")
    if reviewer["credential_kind"] not in CREDENTIAL_KINDS:
        problems.append(f"reviewer.credential_kind must be one of {list(CREDENTIAL_KINDS)}")
    if not isinstance(reviewer["pseudonym"], str) or not reviewer["pseudonym"].strip():
        problems.append("reviewer.pseudonym must be a non-empty text")
    if not isinstance(reviewer["attests_blind_and_independent"], bool):
        problems.append("reviewer.attests_blind_and_independent must be true or false")
    try:
        date.fromisoformat(reviewer["date_completed"])
    except (TypeError, ValueError):
        problems.append("reviewer.date_completed must be a date written YYYY-MM-DD")

    wanted_q = [q.question_id for q in CONVENTION_QUESTIONS]
    conventions = data["conventions"]
    if (
        not isinstance(conventions, list)
        or [c.get("question_id") if isinstance(c, dict) else None for c in conventions] != wanted_q
    ):
        problems.append(f"conventions must hold exactly the questions {wanted_q}, in order")
        conventions = []
    for conv in conventions:
        where = f"conventions[{conv['question_id']}]"
        if set(conv) != {"question_id", "answer", "basis_pt"}:
            problems.append(f"{where}: keys must be question_id, answer, basis_pt")
            continue
        if not isinstance(conv["answer"], str) or conv["answer"] not in CONVENTION_ANSWERS:
            problems.append(f"{where}: answer must be one of {list(CONVENTION_ANSWERS)}")
        if not _text_or_none(conv["basis_pt"]):
            problems.append(f"{where}: basis_pt must be text or null")
        if conv["answer"] == "discordo" and conv["basis_pt"] is None:
            problems.append(f"{where}: basis_pt is required with 'discordo'")

    fields = {
        row["review_id"]: row["fields"] for row in map(json.loads, pack.items_jsonl.splitlines())
    }
    items = data["items"]
    if not isinstance(items, list) or any(not isinstance(it, dict) for it in items):
        raise ReviewInputError(source, [*problems, "items must be a list of objects"])
    ids = [it.get("review_id") for it in items]
    if any(not isinstance(i, str) for i in ids):
        raise ReviewInputError(source, [*problems, "every item needs a review_id that is text"])
    if sorted(ids) != sorted(fields):
        missing = sorted(set(fields) - set(ids))
        extra = sorted(set(ids) - set(fields))
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        problems.append(
            f"items must be this pack's items, each once: missing {missing[:5]}, "
            f"unknown {extra[:5]}, repeated {repeated[:5]}"
        )
        raise ReviewInputError(source, problems)
    for it in items:
        rid = it["review_id"]
        if set(it) != _ITEM_KEYS:
            problems.append(f"{rid}: keys must be {sorted(_ITEM_KEYS)}")
            continue
        status, answers, objection = it["status"], it["answers"], it["objection"]
        if not isinstance(status, str) or status not in ITEM_STATUSES:
            problems.append(f"{rid}: status must be one of {list(ITEM_STATUSES)}")
            continue
        if not isinstance(answers, dict) or list(answers) != fields[rid]:
            problems.append(f"{rid}: answers must hold exactly the fields {fields[rid]}")
            continue
        for name, value in answers.items():
            problem = field_value_problem(name, value)
            if problem:
                problems.append(f"{rid}.{name}: {problem}")
        given = [v is not None for v in answers.values()]
        if status == "answered" and not any(given):
            problems.append(f"{rid}: status 'answered' with no answer")
        if status in ("cannot_determine", "not_reviewed") and any(given):
            problems.append(f"{rid}: status {status!r} with an answer filled in")
        if objection is not None:
            if (
                not isinstance(objection, dict)
                or set(objection) != {"kind", "text_pt"}
                or not isinstance(objection["kind"], str)
                or objection["kind"] not in OBJECTION_KINDS
                or not isinstance(objection["text_pt"], str)
                or not objection["text_pt"].strip()
            ):
                problems.append(
                    f"{rid}: objection must be null or {{kind, text_pt}} with kind in "
                    f"{list(OBJECTION_KINDS)} and a non-empty text"
                )
            elif status == "not_reviewed":
                problems.append(f"{rid}: an objection on an item marked 'not_reviewed'")
        if status == "cannot_determine" and objection is None:
            problems.append(f"{rid}: 'cannot_determine' needs an objection saying why")
        for key in ("legal_basis_pt", "notes_pt"):
            if not _text_or_none(it[key]):
                problems.append(f"{rid}: {key} must be text or null")
    if problems:
        raise ReviewInputError(source, problems)
    return data


def _gold_by_review_id(
    pack: ReviewPack, population: Sequence[TaskInstance]
) -> dict[str, TaskInstance]:
    """Items of this tree behind each review id; fails if their gold is not the pack's."""
    by_task = {it.task_id: it for it in population}
    out: dict[str, TaskInstance] = {}
    stale = []
    for row in pack.key_rows:
        item = by_task.get(row["task_id"])
        if item is None or gold_item_sha256(item) != row["gold_sha256"]:
            stale.append(row["review_id"])
        else:
            out[row["review_id"]] = item
    if stale:
        raise ReviewInputError(
            "pack",
            [f"gold changed since the pack was built for {len(stale)} item(s): {stale[:5]}"],
        )
    return out


def compare(
    pack: ReviewPack, population: Sequence[TaskInstance], responses: Mapping[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """One row per pack item: what each reviewer did and why the item is open, if it is."""
    gold = _gold_by_review_id(pack, population)
    answers = {
        slot: {it["review_id"]: it for it in resp["items"]} for slot, resp in responses.items()
    }
    slots = sorted(responses)
    rows = []
    for key in pack.key_rows:
        rid = key["review_id"]
        item = gold[rid]
        fields = list(answers[slots[0]][rid]["answers"]) if slots else []
        per_reviewer = {}
        reasons: set[str] = set()
        suspect: set[str] = set()
        for slot in slots:
            entry = answers[slot][rid]
            marks = {}
            for name in fields:
                value = entry["answers"][name]
                if value is None:
                    marks[name] = "no_answer"
                elif field_agrees(name, value, item.ground_truth[name]):
                    marks[name] = "agrees"
                else:
                    marks[name] = "differs"
            per_reviewer[slot] = {
                "status": entry["status"],
                "fields": marks,
                "objection": entry["objection"]["kind"] if entry["objection"] else None,
            }
            if entry["status"] == "not_reviewed":
                reasons.add("not_reviewed")
            elif "no_answer" in marks.values():
                reasons.add("no_answer")
            if "differs" in marks.values():
                reasons.add("reviewer_differs_from_gold")
            if entry["objection"]:
                reasons.add("objection")
            suspect.update(name for name, mark in marks.items() if mark != "agrees")
        for left, right in combinations(slots, 2):
            for name in fields:
                a, b = answers[left][rid]["answers"][name], answers[right][rid]["answers"][name]
                if a is not None and b is not None and not answers_agree(name, a, b):
                    reasons.add("reviewers_differ_from_each_other")
                    suspect.add(name)
        blind = sum(per_reviewer[slot]["status"] != "not_reviewed" for slot in slots)
        rows.append(
            {
                "review_id": rid,
                "family": key["family"],
                "part": key["part"],
                "fields": fields,
                "blind_reviews": blind,
                "reviewers": per_reviewer,
                "state": "open" if reasons else "concordant",
                "reasons": sorted(reasons),
                "suspect_fields": [name for name in fields if name in suspect],
            }
        )
    return rows


def adjudication_template(
    pack: ReviewPack,
    population: Sequence[TaskInstance],
    responses: Mapping[str, dict[str, Any]],
    response_sha256: Mapping[str, str],
) -> dict[str, Any]:
    """The unblinded worksheet for the resolution meeting: open items with gold and answers.

    It names the hash of each response file. Answers are fixed from this point: a report built
    from response files with other hashes refuses this adjudication.
    """
    gold = _gold_by_review_id(pack, population)
    by_slot = {
        slot: {it["review_id"]: it for it in resp["items"]} for slot, resp in responses.items()
    }
    open_rows = [row for row in compare(pack, population, responses) if row["state"] == "open"]
    disputed = sorted(
        {
            conv["question_id"]
            for resp in responses.values()
            for conv in resp["conventions"]
            if conv["answer"] == "discordo"
        }
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "pack_items_sha256": pack.manifest["files"]["items.jsonl"]["sha256"],
        "response_sha256": dict(sorted(response_sha256.items())),
        "adjudicators": [],
        "conventions": [
            {
                "question_id": qid,
                "answers": {
                    slot: next(c for c in resp["conventions"] if c["question_id"] == qid)
                    for slot, resp in sorted(responses.items())
                },
                "verdict": None,
                "rationale_pt": None,
                "decision_ref": None,
            }
            for qid in disputed
        ],
        "items": [
            {
                "review_id": row["review_id"],
                "task_id": gold[row["review_id"]].task_id,
                "reasons": row["reasons"],
                "gold": {name: gold[row["review_id"]].ground_truth[name] for name in row["fields"]},
                "gold_rules": sorted({s.rule_id for s in gold[row["review_id"]].proof_dag}),
                "reviewers": {
                    slot: {
                        key: by_slot[slot][row["review_id"]][key]
                        for key in ("status", "answers", "objection", "legal_basis_pt", "notes_pt")
                    }
                    for slot in sorted(by_slot)
                },
                "reviewer_positions": dict.fromkeys(sorted(by_slot)),
                "verdict": None,
                "fields_wrong": [],
                "rationale_pt": None,
                "legal_basis_pt": None,
                "decision_ref": None,
            }
            for row in open_rows
        ],
    }


# What the people at the resolution meeting write. Every other key of the worksheet is what the
# program showed them, and a filled worksheet that differs there is refused.
_ITEM_EDITABLE = frozenset(
    {
        "reviewer_positions",
        "verdict",
        "fields_wrong",
        "rationale_pt",
        "legal_basis_pt",
        "decision_ref",
    }
)
_CONVENTION_EDITABLE = frozenset({"verdict", "rationale_pt", "decision_ref"})


def _same_json(left: Any, right: Any) -> bool:
    """Equality of two parsed JSON values that does not let `1` stand for `true` or `1.0`."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same_json(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(map(_same_json, left, right))
    return bool(left == right)


def worksheet_problems(data: Any, template: Mapping[str, Any]) -> list[str]:
    """Where a filled worksheet is not the template with only the editable keys changed."""
    template = _loads(json.dumps(template, ensure_ascii=False), "worksheet")  # as a file reads
    if not isinstance(data, dict) or set(data) != set(template):
        return [f"top-level keys must be {sorted(template)}"]
    problems = []
    if data["schema_version"] != template["schema_version"]:
        problems.append(f"schema_version must be {template['schema_version']!r}")
    for block, id_key, editable in (
        ("items", "review_id", _ITEM_EDITABLE),
        ("conventions", "question_id", _CONVENTION_EDITABLE),
    ):
        entries, wanted = data[block], template[block]
        if not isinstance(entries, list) or any(not isinstance(e, dict) for e in entries):
            problems.append(f"{block} must be a list of objects")
            continue
        if [e.get(id_key) for e in entries] != [w[id_key] for w in wanted]:
            problems.append(
                f"{block} must be the worksheet's entries, each once and in its order: an "
                "entry was removed, added, repeated or moved"
            )
            continue
        for entry, original in zip(entries, wanted, strict=True):
            if set(entry) != set(original):
                problems.append(f"{entry[id_key]}: keys must be {sorted(original)}")
                continue
            changed = sorted(
                key
                for key in original
                if key not in editable and not _same_json(entry[key], original[key])
            )
            if changed:
                problems.append(
                    f"{entry[id_key]}: {changed} was changed; the worksheet shows what the "
                    "program wrote there and only the verdict keys are filled in"
                )
    return problems


def parse_adjudication(
    text: str,
    rows: Sequence[dict[str, Any]],
    pack: ReviewPack,
    response_sha256: Mapping[str, str],
    disputed_conventions: Sequence[str],
    decisions_text: str | None,
    source: str = "adjudication",
    template: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Verdicts by review id and by convention. An item left without a verdict stays unresolved.

    With `template`, the worksheet the program wrote from the same responses, the file must be
    that worksheet with only the verdict keys filled in, and every verdict must carry each
    reviewer's own position after seeing the gold.
    """
    data = _loads(text, source)
    problems: list[str] = []
    if template is not None:
        problems = worksheet_problems(data, template)
        if problems:
            raise ReviewInputError(source, problems)
    slots = sorted(response_sha256)
    if not isinstance(data, dict) or not {
        "pack_items_sha256",
        "response_sha256",
        "adjudicators",
        "conventions",
        "items",
    } <= set(data):
        raise ReviewInputError(source, ["not an adjudication file written from the template"])
    if data["pack_items_sha256"] != pack.manifest["files"]["items.jsonl"]["sha256"]:
        problems.append("pack_items_sha256 is not this pack's")
    if data["response_sha256"] != dict(sorted(response_sha256.items())):
        problems.append(
            "response_sha256 differs from the response files given: an answer changed after "
            "the gold was shown, or a file was swapped"
        )
    if (
        not isinstance(data["adjudicators"], list)
        or not all(isinstance(a, str) and a.strip() for a in data["adjudicators"])
        or len(set(data["adjudicators"])) != len(data["adjudicators"])
    ):
        problems.append("adjudicators must be a list of distinct pseudonyms")
        data["adjudicators"] = []
    names = [pseudonym_key(a) for a in data["adjudicators"]]
    if len(set(names)) != len(names):
        problems.append("adjudicators names one pseudonym twice, in another case or spacing")
    if any(pseudonym_identifies(a) for a in data["adjudicators"]):
        problems.append(
            "an adjudicator's pseudonym looks like an e-mail address or a registration number; "
            "it must not identify the person"
        )
    if not isinstance(data["items"], list) or not isinstance(data["conventions"], list):
        raise ReviewInputError(source, [*problems, "items and conventions must be lists"])
    if any(not isinstance(e, dict) for e in (*data["items"], *data["conventions"])):
        raise ReviewInputError(source, [*problems, "every entry must be an object"])
    open_ids = {row["review_id"]: row for row in rows if row["state"] == "open"}

    def check_ref(where: str, ref: Any) -> None:
        if not isinstance(ref, str) or _DECISION_REF.fullmatch(ref) is None:
            problems.append(f"{where}: decision_ref must name a DECISIONS.md entry, like D012")
        elif decisions_text is not None and not re.search(
            rf"^## \d{{4}}-\d{{2}}-\d{{2}} — {ref}:", decisions_text, flags=re.MULTILINE
        ):
            # the entry's own heading: a heading that only mentions the number is another entry
            problems.append(f"{where}: {ref} is not the number of an entry in DECISIONS.md")

    verdicts: dict[str, dict[str, Any]] = {}
    for entry in data["items"]:
        rid = entry.get("review_id")
        if not isinstance(rid, str) or rid not in open_ids:
            problems.append(
                f"{rid}: not an open item of this review; only open items are adjudicated"
            )
            continue
        if rid in verdicts:
            problems.append(f"{rid}: adjudicated twice")
            continue
        verdict = entry.get("verdict")
        if verdict is None:
            continue
        if verdict not in VERDICTS:
            problems.append(f"{rid}: verdict must be one of {list(VERDICTS)} or null")
            continue
        wrong = entry.get("fields_wrong") or []
        fields = open_ids[rid]["fields"]
        if not isinstance(wrong, list) or any(name not in fields for name in wrong):
            problems.append(f"{rid}: fields_wrong must be a list of the item's fields")
            continue
        if (verdict == "gold_wrong") != bool(wrong):
            problems.append(
                f"{rid}: fields_wrong is filled in exactly when the verdict is gold_wrong"
            )
        for key in ("rationale_pt", "legal_basis_pt"):
            if not isinstance(entry.get(key), str) or not entry[key].strip():
                problems.append(f"{rid}: {key} is required with a verdict")
        check_ref(rid, entry.get("decision_ref"))
        problems += identifier_flags(
            [
                (f"{rid}.{key}", entry[key])
                for key in ("rationale_pt", "legal_basis_pt")
                if isinstance(entry.get(key), str)
            ]
        )
        positions = entry.get("reviewer_positions")
        if template is None and positions is None:
            positions = dict.fromkeys(slots)  # a caller that checks no worksheet: never unanimous
        if (
            not isinstance(positions, dict)
            or sorted(positions) != slots
            or any(p is not None and p not in VERDICTS for p in positions.values())
        ):
            problems.append(
                f"{rid}: reviewer_positions must give, for each of {slots}, one of {list(VERDICTS)}"
            )
            continue
        if template is not None and any(p is None for p in positions.values()):
            problems.append(
                f"{rid}: a verdict needs every reviewer's own position in reviewer_positions"
            )
        verdicts[rid] = {
            "verdict": verdict,
            "fields_wrong": [name for name in fields if name in wrong],
            "decision_ref": entry.get("decision_ref"),
            "reviewer_positions": dict(sorted(positions.items())),
            "unanimous": all(p == verdict for p in positions.values()),
        }
    conventions: dict[str, dict[str, Any]] = {}
    for entry in data["conventions"]:
        qid = entry.get("question_id")
        if not isinstance(qid, str) or qid not in disputed_conventions:
            problems.append(f"{qid}: not a convention a reviewer disagreed with")
            continue
        if entry.get("verdict") is None:
            continue
        if entry["verdict"] not in CONVENTION_VERDICTS:
            problems.append(f"{qid}: verdict must be one of {list(CONVENTION_VERDICTS)} or null")
            continue
        if not isinstance(entry.get("rationale_pt"), str) or not entry["rationale_pt"].strip():
            problems.append(f"{qid}: rationale_pt is required with a verdict")
        check_ref(str(qid), entry.get("decision_ref"))
        if isinstance(entry.get("rationale_pt"), str):
            problems += identifier_flags([(f"{qid}.rationale_pt", entry["rationale_pt"])])
        conventions[qid] = {
            "verdict": entry["verdict"],
            "decision_ref": entry.get("decision_ref"),
        }
    if (verdicts or conventions) and not data["adjudicators"]:
        problems.append("adjudicators is empty: a verdict needs the pseudonyms of who gave it")
    if problems:
        raise ReviewInputError(source, problems)
    return {"items": verdicts, "conventions": conventions, "adjudicators": data["adjudicators"]}


def _is_error(row: dict[str, Any], verdict: dict[str, Any] | None) -> tuple[bool, str]:
    if row["blind_reviews"] < MIN_PROFESSIONAL_REVIEWERS:
        return True, "fewer_blind_reviews_than_required"
    if row["state"] == "concordant":
        return False, "concordant"
    if verdict is None:
        return True, "open_not_adjudicated"
    if verdict["verdict"] == "gold_right" and not verdict["unanimous"]:
        # Who decides when the reviewers still differ after seeing the gold is not registered
        # (ISSUES.md issue 1). Until it is, a split is not a clearance.
        return True, "reviewers_split_after_unblinding"
    return verdict["verdict"] != "gold_right", f"adjudicated_{verdict['verdict']}"


_TASK_ID_SHAPED = re.compile(r"\b(?:dev|val_cal|test_frozen)_(?:T\d|TRAJ)_\d+|\btest_frozen\b")
_REPOSITORY_WORDS: tuple[str, ...] = ("ground_truth", "proof_dag", "key.jsonl", "gold_hashes")
SHARED_TEXT_MIN_CHARS = 40


def _free_texts(response: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Every text a reviewer wrote freely, with where it is."""
    out = [("reviewer.pseudonym", response["reviewer"]["pseudonym"])]
    out += [
        (f"conventions[{c['question_id']}].basis_pt", c["basis_pt"])
        for c in response["conventions"]
    ]
    for item in response["items"]:
        rid = item["review_id"]
        if item["objection"]:
            out.append((f"{rid}.objection", item["objection"]["text_pt"]))
        out += [(f"{rid}.{key}", item[key]) for key in ("legal_basis_pt", "notes_pt")]
    return [(where, text) for where, text in out if isinstance(text, str)]


def hidden_material_flags(response: Mapping[str, Any], pack: ReviewPack) -> list[str]:
    """Places where a reviewer's own text names something the kit does not contain.

    A task id, a rule id of the key, a family, subtask, difficulty or cluster label or a file
    of the repository in a reviewer's text means the reviewer read more than the kit. A label
    or an id the items themselves print is not flagged: it can be a quotation of the booklet
    (a trajectory item prints its trajectory reference). Reads no gold.
    """
    labels = hidden_labels(pack)
    printed = pack.items_jsonl
    flags = []
    for where, text in _free_texts(response):
        named = sorted(label for label in labels if _names(label, text))
        if any(match.group(0) not in printed for match in _TASK_ID_SHAPED.finditer(text)):
            named.append("a task id or split name")
        flags += [f"{where}: names {label}" for label in named]
    return flags


def _names(label: str, text: str) -> bool:
    return (
        re.search(rf"(?<![\w.]){re.escape(label)}(?![\w])", text, flags=re.IGNORECASE) is not None
    )


def hidden_labels(pack: ReviewPack) -> set[str]:
    """Labels of the key that no item text prints: rules, families, subtasks, difficulties, clusters.

    A label enters only with an underscore in it, so that no ordinary word is one, and only if
    the items a reviewer is shown do not print it: a reviewer may quote the booklet. The match
    ignores case.
    """
    labels = {rule for row in pack.key_rows for rule in row["rules"]}
    labels |= {row["family"] for row in pack.key_rows}
    labels |= {row["subtask"] for row in pack.key_rows}
    labels |= {str(item.difficulty) for item in pack.selected}
    labels |= {item.cluster_id for item in pack.selected}
    labels = {label for label in labels if "_" in label} | set(_REPOSITORY_WORDS)
    return set(_not_printed(frozenset(labels), pack.items_jsonl))


@lru_cache(maxsize=4)
def _not_printed(labels: frozenset[str], printed: str) -> frozenset[str]:
    """The labels `printed` does not name. Cached: the item text is long and read per report."""
    lowered = printed.lower()
    return frozenset(
        label for label in labels if label.lower() not in lowered or not _names(label, printed)
    )


def response_content_problems(response: Mapping[str, Any], pack: ReviewPack) -> list[str]:
    """What `review-import` refuses in a parsed response besides its format. Reads no gold.

    The scorer reads the same list, so a file that reached it by another road than the import
    is held to the same rules.
    """
    problems = []
    reviewer = response["reviewer"]
    slot = reviewer["slot"]
    if [item["review_id"] for item in response["items"]] != pack.manifest["reviewers"][slot][
        "order"
    ]:
        problems.append(
            f"the items are not in the order of kit {slot}: the file was not filled in from "
            f"that reviewer's respostas.json, or the slot was changed"
        )
    if pseudonym_identifies(reviewer["pseudonym"]):
        problems.append(
            "reviewer.pseudonym looks like an e-mail address or a registration number; it "
            "must not identify the reviewer"
        )
    found = identifier_flags(
        [(where, text) for where, text in _free_texts(response) if where != "reviewer.pseudonym"]
    )
    if found:
        problems.append(
            f"a personal identifier is written in {len(found)} place(s); remove it: {found[:5]}"
        )
    return problems


def shared_text_flags(responses: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Long free texts that two reviewers wrote identically. Reported; it proves nothing alone."""
    flags = []
    for left, right in combinations(sorted(responses), 2):
        theirs: dict[str, str] = {}
        for where, text in _free_texts(responses[right]):
            theirs.setdefault(" ".join(text.split()), where)
        for where, text in _free_texts(responses[left]):
            norm = " ".join(text.split())
            if len(norm) >= SHARED_TEXT_MIN_CHARS and norm in theirs:
                flags.append(f"{left} {where} and {right} {theirs[norm]}: the same text")
    return flags


def _counts(rows: Sequence[dict[str, Any]], outcomes: Mapping[str, tuple[bool, str]]) -> dict:
    tally: dict[str, int] = {}
    for row in rows:
        label = outcomes[row["review_id"]][1]
        tally[label] = tally.get(label, 0) + 1
    return dict(sorted(tally.items()))


def build_report(
    pack: ReviewPack,
    population: Sequence[TaskInstance],
    response_texts: Mapping[str, str],
    adjudication_text: str | None = None,
    decisions_text: str | None = None,
) -> dict[str, Any]:
    """The review result. `response_texts` maps a label (a file name) to a response file's text."""
    responses: dict[str, dict[str, Any]] = {}
    hashes: dict[str, str] = {}
    for label, text in sorted(response_texts.items()):
        parsed = parse_response(text, pack, source=label)
        slot = parsed["reviewer"]["slot"]
        if slot in responses:
            raise ReviewInputError(label, [f"slot {slot} has two response files"])
        responses[slot] = parsed
        hashes[slot] = sha256_text(text)
    if not responses:
        raise ReviewInputError("responses", ["no response file: there is nothing to report"])
    rows = compare(pack, population, responses)
    disputed = sorted(
        {
            conv["question_id"]
            for resp in responses.values()
            for conv in resp["conventions"]
            if conv["answer"] == "discordo"
        }
    )
    adjudication = (
        parse_adjudication(
            adjudication_text,
            rows,
            pack,
            hashes,
            disputed,
            decisions_text,
            template=adjudication_template(pack, population, responses, hashes),
        )
        if adjudication_text is not None
        else {"items": {}, "conventions": {}, "adjudicators": []}
    )
    outcomes = {
        row["review_id"]: _is_error(row, adjudication["items"].get(row["review_id"]))
        for row in rows
    }

    def wrong_fields(row: dict[str, Any]) -> list[str]:
        is_error, label = outcomes[row["review_id"]]
        if not is_error:
            return []
        if label == "adjudicated_gold_wrong":
            return adjudication["items"][row["review_id"]]["fields_wrong"]
        if label == "open_not_adjudicated" and row["suspect_fields"]:
            return row["suspect_fields"]
        return row["fields"]  # defective or unreviewed: no field of the item is shown right

    random_rows = [row for row in rows if row["part"] == "random"]
    coverage_rows = [row for row in rows if row["part"] == "coverage"]
    if len(random_rows) != pack.manifest["sample"]["n_random"]:
        raise ReviewInputError(
            "pack", ["the random part is not the registered size: the bound has no other n"]
        )

    def bound(subset: Sequence[dict[str, Any]]) -> dict[str, Any]:
        errors = sum(outcomes[row["review_id"]][0] for row in subset)
        return {
            **bound_report(errors, len(subset), GATE_CONFIDENCE),
            "outcomes": _counts(subset, outcomes),
        }

    families = sorted({row["family"] for row in rows})
    by_field: dict[str, dict[str, Any]] = {}
    for fam in families:
        fam_rows = [row for row in random_rows if row["family"] == fam]
        for name in fam_rows[0]["fields"] if fam_rows else []:
            errors = sum(name in wrong_fields(row) for row in fam_rows)
            by_field[f"{fam}.{name}"] = bound_report(errors, len(fam_rows), GATE_CONFIDENCE)

    slots = sorted(responses)
    reviewers = {
        slot: {
            **{
                k: responses[slot]["reviewer"][k]
                for k in (
                    "reviewer_kind",
                    "credential_kind",
                    "pseudonym",
                    "attests_blind_and_independent",
                    "date_completed",
                )
            },
            "response_sha256": hashes[slot],
            "items_not_reviewed": sum(
                r["reviewers"][slot]["status"] == "not_reviewed" for r in rows
            ),
            "items_cannot_determine": sum(
                r["reviewers"][slot]["status"] == "cannot_determine" for r in rows
            ),
            "items_with_objection": sum(
                r["reviewers"][slot]["objection"] is not None for r in rows
            ),
            "items_all_fields_agree_with_gold": sum(
                set(r["reviewers"][slot]["fields"].values()) == {"agrees"} for r in rows
            ),
        }
        for slot in slots
    }
    pairs = {}
    for left, right in combinations(slots, 2):
        both = [
            r
            for r in rows
            if "no_answer" not in r["reviewers"][left]["fields"].values()
            and "no_answer" not in r["reviewers"][right]["fields"].values()
        ]
        pairs[f"{left}_{right}"] = {
            "items_both_answered_in_full": len(both),
            "items_with_the_same_answers": sum(
                "reviewers_differ_from_each_other" not in r["reasons"] for r in both
            ),
        }
    professional = [
        slot
        for slot in slots
        if reviewers[slot]["reviewer_kind"] == "professional"
        and reviewers[slot]["attests_blind_and_independent"] is True
    ]
    open_ids = [row["review_id"] for row in rows if row["state"] == "open"]
    unresolved = [rid for rid in open_ids if rid not in adjudication["items"]]
    conv_unresolved = [qid for qid in disputed if qid not in adjudication["conventions"]]
    pooled = bound(random_rows)
    not_clear_blind = sum(
        row["state"] == "open" or row["blind_reviews"] < MIN_PROFESSIONAL_REVIEWERS
        for row in random_rows
    )
    hidden = {slot: hidden_material_flags(responses[slot], pack) for slot in slots}
    shared = shared_text_flags(responses)
    intake = {slot: response_content_problems(responses[slot], pack) for slot in slots}
    keys = [pseudonym_key(responses[slot]["reviewer"]["pseudonym"]) for slot in slots]
    pseudonyms_differ = len(set(keys)) == len(keys)
    verdict_rows = [
        (row, adjudication["items"][row["review_id"]])
        for row in rows
        if row["review_id"] in adjudication["items"]
    ]
    split_ids = [
        row["review_id"]
        for row, verdict in verdict_rows
        if len(set(verdict["reviewer_positions"].values())) > 1
    ]
    resolution = {
        "note": (
            "Readings of the resolution file beside the count. None is the gate and none "
            "changes an outcome; each lists items a reader should look at first."
        ),
        "reviewers_split_after_unblinding": split_ids,
        "verdict_no_reviewer_holds": [
            row["review_id"]
            for row, verdict in verdict_rows
            if verdict["verdict"] not in verdict["reviewer_positions"].values()
        ],
        "cleared_where_every_reviewer_differed_from_gold_and_not_from_each_other": [
            row["review_id"]
            for row, _ in verdict_rows
            if outcomes[row["review_id"]][1] == "adjudicated_gold_right"
            and "reviewers_differ_from_each_other" not in row["reasons"]
            and all("differs" in r["fields"].values() for r in row["reviewers"].values())
        ],
    }
    checks = {
        "professional_reviewers_attesting_blind": len(professional) >= MIN_PROFESSIONAL_REVIEWERS,
        "every_item_examined_blind_by_the_required_reviewers": all(
            row["blind_reviews"] >= MIN_PROFESSIONAL_REVIEWERS for row in rows
        ),
        "every_open_item_adjudicated_with_a_decision_entry": not unresolved,
        "every_disputed_convention_resolved_with_a_decision_entry": not conv_unresolved,
        "decision_entries_checked_against_decisions_md": decisions_text is not None,
        "no_reviewer_text_names_material_outside_the_kit": not any(hidden.values()),
        "every_response_is_in_kit_order_and_carries_no_identifier": not any(intake.values())
        and pseudonyms_differ,
        "pooled_upper_bound_below_registered_value": Decimal(pooled["upper_bound"])
        < GATE_UPPER_BOUND_BELOW,
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "evidence_status": (
            "professional_review"
            if len(professional) == len(slots) and len(slots) >= MIN_PROFESSIONAL_REVIEWERS
            else "not_a_professional_review"
        ),
        "pack_items_sha256": pack.manifest["files"]["items.jsonl"]["sha256"],
        "population_gold_sha256": {
            fam: block["gold_sha256"]
            for fam, block in pack.manifest["population"]["families"].items()
        },
        "reviewers": reviewers,
        "adjudicators": adjudication["adjudicators"],
        "reviewer_pairs": pairs,
        "conventions": {
            q.question_id: {
                "answers": {
                    slot: next(
                        c["answer"]
                        for c in responses[slot]["conventions"]
                        if c["question_id"] == q.question_id
                    )
                    for slot in slots
                },
                "resolution": adjudication["conventions"].get(q.question_id),
            }
            for q in CONVENTION_QUESTIONS
        },
        "random_part": {
            "note": "The only part a bound is computed on.",
            "pooled": pooled,
            "pooled_before_resolution": {
                "note": (
                    "Not the gate. The same bound when no resolution clears anything: every "
                    "item not concordant in the blind pass counts. The distance to `pooled` "
                    "is what the unblinded resolution contributed."
                ),
                **bound_report(not_clear_blind, len(random_rows), GATE_CONFIDENCE),
                "items_cleared_by_resolution": not_clear_blind - pooled["errors"],
            },
            "by_family_note": (
                "Not the gate. No per-family or per-field value is registered, and no "
                "family's share of the random part is large enough for one."
            ),
            "by_family": {
                fam: bound([row for row in random_rows if row["family"] == fam]) for fam in families
            },
            "by_family_field": by_field,
        },
        "coverage_part": {
            "note": "Chosen on purpose; counts only, no rate and no bound.",
            "n": len(coverage_rows),
            "errors": sum(outcomes[row["review_id"]][0] for row in coverage_rows),
            "outcomes": _counts(coverage_rows, outcomes),
        },
        "reviewer_text": {
            "note": (
                "Screens of the reviewers' own free text. They read no gold. Material outside "
                "the kit closes the gate; identical long texts are listed and gate nothing."
            ),
            "names_material_outside_the_kit": hidden,
            "identical_long_texts": shared,
        },
        "intake": {
            "note": (
                "What `review-import` refuses besides the format, read again by the scorer: "
                "items out of the kit's order, an identifying pseudonym, an e-mail address or "
                "a registration number in a free text, two slots under one pseudonym. Any of "
                "them closes the gate."
            ),
            "problems": intake,
            "pseudonyms_differ": pseudonyms_differ,
        },
        "resolution": resolution,
        "gold_fixes_owed": [
            row["review_id"]
            for row in rows
            if outcomes[row["review_id"]][1]
            in ("adjudicated_gold_wrong", "adjudicated_item_defective")
        ],
        "open_items": [
            {
                "review_id": row["review_id"],
                "part": row["part"],
                "family": row["family"],
                "reasons": row["reasons"],
                "outcome": outcomes[row["review_id"]][1],
                "fields_counted_wrong": wrong_fields(row),
                "decision_ref": adjudication["items"].get(row["review_id"], {}).get("decision_ref"),
                "reviewer_positions": adjudication["items"]
                .get(row["review_id"], {})
                .get("reviewer_positions"),
            }
            for row in rows
            if row["state"] == "open"
        ],
        "gate": {
            "upper_bound_below": str(GATE_UPPER_BOUND_BELOW),
            "confidence_one_sided": str(GATE_CONFIDENCE),
            "checks": checks,
            "passed": all(checks.values()),
            "not_gated": {
                "note": (
                    "Counts the gate does not read. Whether a report with a gold fix owed, an "
                    "error in the coverage part or a split may be called passed is not "
                    "registered (ISSUES.md issue 1); read these beside `passed`."
                ),
                "gold_fixes_owed": sum(
                    outcomes[row["review_id"]][1]
                    in ("adjudicated_gold_wrong", "adjudicated_item_defective")
                    for row in rows
                ),
                "errors_in_the_coverage_part": sum(
                    outcomes[row["review_id"]][0] for row in coverage_rows
                ),
                "items_with_reviewers_split_after_unblinding": len(split_ids),
            },
        },
    }


def render_report(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"
