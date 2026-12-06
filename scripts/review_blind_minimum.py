"""Candidate rules for a smallest blind agreement, for who adjudicates and for what a cited entry
must show, read beside the registered review gate. A prototype: nothing here is registered.

No reviewer has answered. `CONTRACTS.md` section 10 registers a gate on the bound after the
unblinded resolution; `DECISIONS.md` D125 recorded that it passes when nobody answers blind and
every item is then cleared with the gold in view. This script does not change that gate. It
states candidate rules as functions of what the scorer already reads, evaluates each beside the
scorer's own report on scripted files in memory (files that copy the gold of the tree, relabelled
`professional`, with one thing made wrong), and counts, from the committed pack, what each
candidate would ask of a reviewer. The choice among them is the operator's, made in a
`DECISIONS.md` entry before any answer, and none is made here.

    PYTHONPATH=src python scripts/review_blind_minimum.py            # write record and packet
    PYTHONPATH=src python scripts/review_blind_minimum.py --check    # compare with a fresh run

It calls no model, reads no model output, writes no reviewer answer and builds no `test_frozen`
item (the pack population is `dev`). The entry `D999` a scenario cites exists in memory only.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from contabench import frozen
from contabench.validators import error_bound as eb
from contabench.validators import review_pack as rp
from contabench.validators import review_score as rs
from contabench.validators import review_workflow as rw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "review_blind_minimum.json"
DOC = ROOT / "docs" / "REVIEW_BLIND_MINIMUM_PACKET.md"
DECISIONS = ROOT / "DECISIONS.md"

_spec = importlib.util.spec_from_file_location(
    "_review_evidence_gaps_for_blind_minimum", ROOT / "scripts" / "review_evidence_gaps.py"
)
gaps = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gaps)

SCRIPTED_ENTRY = "D999"
SCRIPTED_ENTRY_DATE = "2026-12-03"
_STRICT_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_HEADING_DATE = re.compile(r"^## (\d{4}-\d{2}-\d{2}) — (D\d{3}):")
SCOPES: tuple[str, ...] = ("random", "pack")

SHARE_GRID: tuple[str, ...] = ("0.50", "0.80", "0.90", "0.95", "1.00")
NOT_CONCORDANT_GRID: tuple[int, ...] = (0, 1, 2, 4, 10, 20, 40, 100)


class RuleInputError(ValueError):
    """A candidate rule was given a parameter it does not take. Nothing is repaired."""


def _text(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


# --- what a rule reads -----------------------------------------------------------------------


def page_lines(entry_text: str) -> list[str]:
    """Lines of a decision entry that stand on the rendered page, as far as `frozen._page` can
    say: not in a fence, not in a comment or an open element, not below an unread fence or an
    inline span left open. The reader errs to the side of calling a visible line hidden."""
    return [
        line.body
        for line in frozen._page(entry_text)
        if not (line.fenced or line.hidden or line.fence_unread_from or line.inline_unread)
    ]


def entry_reading(decisions_text: str, ident: str) -> dict[str, Any] | None:
    """The date in the heading of entry `ident` and its page lines; `None` when the entry's own
    heading is not in the file, or is there more than once."""
    spans = [s for s in frozen._entry_spans(decisions_text) if s[0] == ident]
    if len(spans) != 1:
        return None
    text = decisions_text[spans[0][1] : spans[0][2]]
    head = _HEADING_DATE.match(text)
    if head is None:
        return None
    return {"date": head.group(1), "lines": page_lines(text)}


def _names(lines: Sequence[str], token: str) -> bool:
    """`token` stands on a page line and is not part of a longer word or hash."""
    pattern = re.compile(rf"(?<![0-9A-Za-z_]){re.escape(token)}(?![0-9A-Za-z_])")
    return any(pattern.search(line) for line in lines)


def facts(
    pack: rp.ReviewPack,
    population: Sequence[Any],
    files: Mapping[str, dict[str, Any]],
    sheet_text: str | None,
    decisions_text: str,
) -> dict[str, Any]:
    """The scorer's report and the readings the candidate rules are stated on.

    Every count comes from `review_score.compare` and `review_score.build_report`; this function
    recounts nothing the scorer counts and gives no item an outcome of its own."""
    texts = {f"{slot}.json": _text(data) for slot, data in files.items()}
    report = rs.build_report(pack, population, texts, sheet_text, decisions_text)
    parsed = {
        data["reviewer"]["slot"]: data
        for data in (rs.parse_response(text, pack, source=name) for name, text in texts.items())
    }
    rows = rs.compare(pack, population, parsed)
    slots = sorted(parsed)
    outcome = {entry["review_id"]: entry["outcome"] for entry in report["open_items"]}
    sheet = json.loads(sheet_text) if sheet_text is not None else {"items": [], "conventions": []}
    refs = {
        entry["review_id"]: entry["decision_ref"]
        for entry in sheet["items"]
        if entry.get("verdict") is not None
    }
    convention_refs = sorted(
        {e["decision_ref"] for e in sheet["conventions"] if e.get("verdict") is not None}
    )

    def in_scope(scope: str) -> list[dict[str, Any]]:
        return [row for row in rows if scope == "pack" or row["part"] == scope]

    def full(row: dict[str, Any], slot: str) -> bool:
        mine = row["reviewers"][slot]
        return mine["status"] == "answered" and "no_answer" not in mine["fields"].values()

    def agreeing(row: dict[str, Any]) -> int:
        return sum(
            full(row, slot) and set(row["reviewers"][slot]["fields"].values()) == {"agrees"}
            for slot in slots
        )

    by_scope = {}
    for scope in SCOPES:
        subset = in_scope(scope)
        cleared = [r for r in subset if outcome.get(r["review_id"]) == "adjudicated_gold_right"]
        by_scope[scope] = {
            "items": len(subset),
            "answered_in_full": {slot: sum(full(r, slot) for r in subset) for slot in slots},
            "not_concordant_blind": sum(
                r["state"] == "open" or r["blind_reviews"] < rp.MIN_PROFESSIONAL_REVIEWERS
                for r in subset
            ),
            "cleared_by_resolution": len(cleared),
            "cleared_by_blind_answers_agreeing_with_gold": {
                str(k): sum(agreeing(r) == k for r in cleared) for k in range(len(slots) + 1)
            },
        }
    return {
        "report": report,
        "slots": slots,
        "by_scope": by_scope,
        "reviewer_keys": {
            slot: rs.pseudonym_key(parsed[slot]["reviewer"]["pseudonym"]) for slot in slots
        },
        "adjudicator_keys": [rs.pseudonym_key(a) for a in report["adjudicators"]],
        "has_verdict": bool(refs or convention_refs),
        "item_refs": refs,
        "refs": sorted({*refs.values(), *convention_refs}),
        "entries": {
            ref: entry_reading(decisions_text, ref)
            for ref in sorted({*refs.values(), *convention_refs})
        },
        "response_sha256": {slot: report["reviewers"][slot]["response_sha256"] for slot in slots},
        "dates_completed": {slot: report["reviewers"][slot]["date_completed"] for slot in slots},
    }


# --- candidate rules -------------------------------------------------------------------------


def _share(value: Any) -> Fraction:
    """A share is a `Decimal` in (0, 1]. A float is refused, as the bound refuses one."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise RuleInputError(
            f"a share must be a finite Decimal, for example Decimal('0.90'): {value!r}"
        )
    if not Decimal("0") < value <= Decimal("1"):
        raise RuleInputError(f"a share must be in (0, 1]: {value!r}")
    return Fraction(value)


def _count(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RuleInputError(f"a count must be an int of zero or more: {value!r}")
    return value


def _scope(value: Any) -> str:
    if value not in SCOPES:
        raise RuleInputError(f"scope must be one of {list(SCOPES)}: {value!r}")
    return value


def _params(given: Mapping[str, Any], wanted: Sequence[str]) -> None:
    if sorted(given) != sorted(wanted):
        raise RuleInputError(f"parameters must be exactly {sorted(wanted)}: {sorted(given)}")


def min_items_for_share(share: Decimal, n: int) -> int:
    """Smallest count `k` with `k / n >= share`, in exact arithmetic."""
    need = _share(share) * n
    return int(need) if need.denominator == 1 else int(need) + 1


def rule_a1(f: dict[str, Any], p: Mapping[str, Any]) -> tuple[bool, dict[str, Any]]:
    _params(p, ("min_share", "scope"))
    block = f["by_scope"][_scope(p["scope"])]
    need = min_items_for_share(p["min_share"], block["items"])
    got = block["answered_in_full"]
    return all(n >= need for n in got.values()) and len(got) > 0, {
        "items_needed_per_reviewer": need,
        "items_answered_in_full": got,
    }


def rule_a2(f: dict[str, Any], p: Mapping[str, Any]) -> tuple[bool, dict[str, Any]]:
    _params(p, ("max_items", "scope"))
    block = f["by_scope"][_scope(p["scope"])]
    return block["not_concordant_blind"] <= _count(p["max_items"]), {
        "items_not_concordant_blind": block["not_concordant_blind"]
    }


def rule_a3(f: dict[str, Any], p: Mapping[str, Any]) -> tuple[bool, dict[str, Any]]:
    _params(p, ("min_reviewers", "scope"))
    need = _count(p["min_reviewers"])
    if not 1 <= need <= len(f["slots"]):
        raise RuleInputError(f"min_reviewers must be between 1 and the files given: {need}")
    by_k = f["by_scope"][_scope(p["scope"])]["cleared_by_blind_answers_agreeing_with_gold"]
    short = sum(n for k, n in by_k.items() if int(k) < need)
    return short == 0, {"items_cleared_on_fewer_agreeing_blind_answers": short}


def _no_verdict(f: dict[str, Any]) -> tuple[bool, dict[str, Any]] | None:
    if not f["has_verdict"]:
        return True, {"not_applicable": "no verdict was given, so nobody adjudicated"}
    return None


def rule_b1(f: dict[str, Any], p: Mapping[str, Any]) -> tuple[bool, dict[str, Any]]:
    _params(p, ())
    missing = sorted(s for s, key in f["reviewer_keys"].items() if key not in f["adjudicator_keys"])
    return _no_verdict(f) or (not missing, {"reviewers_not_among_the_adjudicators": missing})


def rule_b2(f: dict[str, Any], p: Mapping[str, Any]) -> tuple[bool, dict[str, Any]]:
    _params(p, ())
    outside = sum(key not in f["reviewer_keys"].values() for key in f["adjudicator_keys"])
    return _no_verdict(f) or (outside >= 1, {"adjudicators_who_are_no_reviewer": outside})


def rule_b3(f: dict[str, Any], p: Mapping[str, Any]) -> tuple[bool, dict[str, Any]]:
    _params(p, ())
    outside = sum(key not in f["reviewer_keys"].values() for key in f["adjudicator_keys"])
    return _no_verdict(f) or (outside == 0, {"adjudicators_who_are_no_reviewer": outside})


def rule_c1(f: dict[str, Any], p: Mapping[str, Any]) -> tuple[bool, dict[str, Any]]:
    _params(p, ())
    dates = f["dates_completed"]
    strict = all(isinstance(d, str) and _STRICT_DATE.fullmatch(d) for d in dates.values())
    last = max(dates.values()) if strict and dates else None
    early = sorted(
        ref
        for ref, entry in f["entries"].items()
        if entry is None or last is None or entry["date"] < last
    )
    return _no_verdict(f) or (
        not early,
        {"last_date_completed": last, "entries_dated_before_it_or_unreadable": early},
    )


def rule_c2(f: dict[str, Any], p: Mapping[str, Any]) -> tuple[bool, dict[str, Any]]:
    _params(p, ())
    unnamed = sorted(
        rid
        for rid, ref in f["item_refs"].items()
        if f["entries"][ref] is None or not _names(f["entries"][ref]["lines"], rid)
    )
    return _no_verdict(f) or (
        not unnamed,
        {"items_their_entry_does_not_name": len(unnamed), "first": unnamed[:3]},
    )


def rule_c3(f: dict[str, Any], p: Mapping[str, Any]) -> tuple[bool, dict[str, Any]]:
    _params(p, ())
    short = sorted(
        ref
        for ref, entry in f["entries"].items()
        if entry is None
        or not all(_names(entry["lines"], digest) for digest in f["response_sha256"].values())
    )
    return _no_verdict(f) or (
        not short,
        {"entries_that_do_not_name_every_response_hash": short},
    )


Rule = Callable[[dict[str, Any], Mapping[str, Any]], tuple[bool, dict[str, Any]]]

RULES: dict[str, dict[str, Any]] = {
    "A1_each_reviewer_answers_blind": {
        "fn": rule_a1,
        "question": "Q1",
        "statement": (
            "Each reviewer answers every field of at least `min_share` of the items of "
            "`scope` in the blind pass (status `answered`, no field left empty)."
        ),
    },
    "A2_items_not_concordant_blind_capped": {
        "fn": rule_a2,
        "question": "Q2",
        "statement": (
            "At most `max_items` items of `scope` are not concordant in the blind pass, so at "
            "most that many can owe their clearance to the unblinded resolution. On the random "
            "part this is a ceiling on the report's `pooled_before_resolution` bound."
        ),
    },
    "A3_clearance_needs_blind_agreement": {
        "fn": rule_a3,
        "question": "Q3",
        "statement": (
            "An item of `scope` is cleared by a resolution only when at least `min_reviewers` "
            "reviewers answered every field blind in agreement with the gold."
        ),
    },
    "B1_every_reviewer_adjudicates": {
        "fn": rule_b1,
        "question": "Q4",
        "statement": "When a verdict is given, `adjudicators` names every reviewer's pseudonym.",
    },
    "B2_an_adjudicator_outside_the_reviewers": {
        "fn": rule_b2,
        "question": "Q4",
        "statement": (
            "When a verdict is given, `adjudicators` names at least one pseudonym that is no "
            "reviewer's."
        ),
    },
    "B3_only_reviewers_adjudicate": {
        "fn": rule_b3,
        "question": "Q4",
        "statement": "When a verdict is given, `adjudicators` names reviewers' pseudonyms only.",
    },
    "C1_entry_dated_not_before_the_answers": {
        "fn": rule_c1,
        "question": "Q5",
        "statement": (
            "Every entry a verdict cites carries, in its heading, a date not before the latest "
            "`date_completed` of the responses, each written YYYY-MM-DD."
        ),
    },
    "C2_entry_names_its_items": {
        "fn": rule_c2,
        "question": "Q5",
        "statement": (
            "The entry an item's verdict cites names that item's `review_id` on a line that "
            "stands on the rendered page."
        ),
    },
    "C3_entry_names_the_response_hashes": {
        "fn": rule_c3,
        "question": "Q5",
        "statement": (
            "Every entry a verdict cites carries the SHA-256 of each response file on a line "
            "that stands on the rendered page. A hash of the answers cannot be written before "
            "the answers."
        ),
    },
}


def apply_rule(name: str, f: dict[str, Any], params: Mapping[str, Any]) -> dict[str, Any]:
    if name not in RULES:
        raise RuleInputError(f"not a candidate rule: {name!r}")
    held, observed = RULES[name]["fn"](f, params)
    if not isinstance(held, bool):
        raise RuleInputError(f"{name} gave no verdict")
    return {"held": held, "observed": observed}


def detail_status(f: dict[str, Any]) -> str:
    """A finer word for the report's `evidence_status`. Candidate wording (Q6), not registered."""
    if f["report"]["evidence_status"] != "professional_review":
        return f["report"]["evidence_status"]
    block = f["by_scope"]["pack"]
    if block["not_concordant_blind"] == block["items"]:
        return "professional_review_with_no_item_concordant_blind"
    if block["cleared_by_resolution"] == 0:
        return "professional_review_resting_on_blind_answers_only"
    return "professional_review_resting_in_part_on_the_unblinded_resolution"


def _d(text: str) -> Decimal:
    return Decimal(text)


# Named combinations, so that a scenario can be read under more than one rule at once. They are
# examples that span the choices; the thresholds in them are grid points and not proposals.
RULE_SETS: dict[str, list[tuple[str, dict[str, Any]]]] = {
    "registered_gate_only": [],
    "clearance_backed_blind_and_entry_after_answers": [
        ("A3_clearance_needs_blind_agreement", {"min_reviewers": 1, "scope": "pack"}),
        ("C3_entry_names_the_response_hashes", {}),
    ],
    "the_same_and_every_reviewer_adjudicates": [
        ("A3_clearance_needs_blind_agreement", {"min_reviewers": 1, "scope": "pack"}),
        ("C3_entry_names_the_response_hashes", {}),
        ("B1_every_reviewer_adjudicates", {}),
    ],
    "the_same_and_an_outside_adjudicator": [
        ("A3_clearance_needs_blind_agreement", {"min_reviewers": 1, "scope": "pack"}),
        ("C3_entry_names_the_response_hashes", {}),
        ("B2_an_adjudicator_outside_the_reviewers", {}),
    ],
    "shares_at_090_and_a_cap_of_20": [
        ("A1_each_reviewer_answers_blind", {"min_share": _d("0.90"), "scope": "pack"}),
        ("A2_items_not_concordant_blind_capped", {"max_items": 20, "scope": "random"}),
        ("C2_entry_names_its_items", {}),
        ("C3_entry_names_the_response_hashes", {}),
    ],
    "nothing_cleared_unblinded": [
        ("A1_each_reviewer_answers_blind", {"min_share": _d("1.00"), "scope": "pack"}),
        ("A2_items_not_concordant_blind_capped", {"max_items": 0, "scope": "pack"}),
    ],
}

# Every rule alone, at the grid points, for the per-rule columns of the scenario table.
SINGLE_RULES: list[tuple[str, str, dict[str, Any]]] = [
    (
        "A1 share 0.50 pack",
        "A1_each_reviewer_answers_blind",
        {"min_share": _d("0.50"), "scope": "pack"},
    ),
    (
        "A1 share 0.90 pack",
        "A1_each_reviewer_answers_blind",
        {"min_share": _d("0.90"), "scope": "pack"},
    ),
    (
        "A1 share 0.90 random",
        "A1_each_reviewer_answers_blind",
        {"min_share": _d("0.90"), "scope": "random"},
    ),
    (
        "A1 share 1.00 pack",
        "A1_each_reviewer_answers_blind",
        {"min_share": _d("1.00"), "scope": "pack"},
    ),
    (
        "A2 cap 0 random",
        "A2_items_not_concordant_blind_capped",
        {"max_items": 0, "scope": "random"},
    ),
    (
        "A2 cap 4 random",
        "A2_items_not_concordant_blind_capped",
        {"max_items": 4, "scope": "random"},
    ),
    (
        "A2 cap 20 random",
        "A2_items_not_concordant_blind_capped",
        {"max_items": 20, "scope": "random"},
    ),
    ("A2 cap 20 pack", "A2_items_not_concordant_blind_capped", {"max_items": 20, "scope": "pack"}),
    (
        "A3 one reviewer pack",
        "A3_clearance_needs_blind_agreement",
        {"min_reviewers": 1, "scope": "pack"},
    ),
    (
        "A3 one reviewer random",
        "A3_clearance_needs_blind_agreement",
        {"min_reviewers": 1, "scope": "random"},
    ),
    ("B1", "B1_every_reviewer_adjudicates", {}),
    ("B2", "B2_an_adjudicator_outside_the_reviewers", {}),
    ("B3", "B3_only_reviewers_adjudicate", {}),
    ("C1", "C1_entry_dated_not_before_the_answers", {}),
    ("C2", "C2_entry_names_its_items", {}),
    ("C3", "C3_entry_names_the_response_hashes", {}),
]


def _jsonable(params: Mapping[str, Any]) -> dict[str, Any]:
    return {k: str(v) if isinstance(v, Decimal) else v for k, v in params.items()}


# --- the owner/professional decision packet ----------------------------------------------------
#
# The scenario machinery above prices what candidate rules do. The object built here puts the
# decision problem itself in one machine-readable place: who may decide, what a professional
# would have to be told or do, what has to be proved before a rule can govern evidence, and
# what rollback can still mean after each irreversible step. It is deliberately not a policy
# recommendation. In this repository the deciding human role is named `operator`; `owner` in
# this packet is the lane-facing synonym, not a second authority.

CORE_ZERO_BLIND_SCENARIO = "no_blind_answer_cleared_by_both_reviewers_with_a_well_formed_entry"
CLEAN_COPY_SCENARIO = "two_files_copy_the_gold"

PARAMETER_SCHEMAS: dict[str, dict[str, Any]] = {
    "A1_each_reviewer_answers_blind": {
        "min_share": {
            "type": "Decimal",
            "encoding": "base-10 string",
            "domain": "0 < min_share <= 1",
            "refuses": ["binary float", "NaN", "zero", "a value above one"],
        },
        "scope": {"type": "string", "domain": list(SCOPES)},
    },
    "A2_items_not_concordant_blind_capped": {
        "max_items": {
            "type": "integer",
            "domain": "zero or more",
            "refuses": ["boolean", "float", "negative count"],
        },
        "scope": {"type": "string", "domain": list(SCOPES)},
    },
    "A3_clearance_needs_blind_agreement": {
        "min_reviewers": {
            "type": "integer",
            "domain": "1 through the number of response files scored",
        },
        "scope": {"type": "string", "domain": list(SCOPES)},
    },
    "B1_every_reviewer_adjudicates": {},
    "B2_an_adjudicator_outside_the_reviewers": {},
    "B3_only_reviewers_adjudicate": {},
    "C1_entry_dated_not_before_the_answers": {},
    "C2_entry_names_its_items": {},
    "C3_entry_names_the_response_hashes": {},
}

PROFESSIONAL_CONSEQUENCES_BY_QUESTION: dict[str, dict[str, Any]] = {
    "Q1": {
        "changes_blind_pass_instructions": True,
        "professional_visible_effect": (
            "The instructions would have to state, before engagement, the share, scope and "
            "count of items each reviewer is required to answer in full blind, and how an "
            "unanswered or cannot_determine item is counted. A reviewer cannot be held to a "
            "minimum first disclosed after the kit is sent."
        ),
        "resolution_effect": (
            "No resolution step can manufacture missing blind answers; an item outside the "
            "minimum remains a failure of the evidence rule even if later cleared."
        ),
    },
    "Q2": {
        "changes_blind_pass_instructions": False,
        "professional_visible_effect": (
            "The blind-pass task is unchanged, but the resolution instructions would have to "
            "say that at most the registered number of non-concordant blind items may be "
            "cleared for a passing report; a gold_right verdict does not override the cap."
        ),
        "resolution_effect": (
            "The cap binds the evidentiary value of clearance with gold in view and makes "
            "the pre-resolution bound a required part of the proof."
        ),
    },
    "Q3": {
        "changes_blind_pass_instructions": False,
        "professional_visible_effect": (
            "The blind-pass task is unchanged, but adjudicators would have to be told that "
            "they may not count an item as cleared unless the required number of blind "
            "answers already agreed with the gold on every reviewed field."
        ),
        "resolution_effect": (
            "A unanimous unblinded acceptance of the gold can no longer withdraw blind "
            "evidence that no blind answer supported the gold."
        ),
    },
    "Q4": {
        "changes_blind_pass_instructions": False,
        "professional_visible_effect": (
            "The resolution invitation would have to state whether reviewers are the only "
            "adjudicators, must all adjudicate, or whether an outside adjudicator is "
            "required. The current worksheet proves only pseudonym strings, not a person's "
            "independence or credential."
        ),
        "resolution_effect": (
            "The adjudicator composition becomes a scored fact of the resolution file rather "
            "than an unexamined list."
        ),
    },
    "Q5": {
        "changes_blind_pass_instructions": False,
        "professional_visible_effect": (
            "Reviewers would still supply rationale and legal basis; the owner/operator "
            "would carry the added duty to write a decision entry whose visible page lines "
            "satisfy the exact citation rule. Professionals should not be asked to copy "
            "response hashes they cannot verify against the repository."
        ),
        "resolution_effect": (
            "A verdict whose entry is too old, does not name the item, or does not name "
            "every required response hash would not satisfy the proof obligation."
        ),
    },
    "Q6": {
        "changes_blind_pass_instructions": False,
        "professional_visible_effect": (
            "None. The professional task and resolution are unchanged; only the evidence "
            "label printed beside the registered status would become more specific."
        ),
        "resolution_effect": (
            "None. The candidate status words gate nothing and cannot repair or aggravate "
            "the registered result."
        ),
    },
}

RULE_PROFESSIONAL_EFFECT: dict[str, str] = {
    "A1_each_reviewer_answers_blind": (
        "Each professional must answer every field of at least the adopted share of the "
        "adopted scope in the blind pass; cannot_determine and partially answered items do "
        "not count toward that minimum."
    ),
    "A2_items_not_concordant_blind_capped": (
        "The blind task is unchanged, but no more than the adopted cap of items in the "
        "adopted scope may be non-concordant blind for a passing report, however the "
        "unblinded resolution later decides them."
    ),
    "A3_clearance_needs_blind_agreement": (
        "In resolution, a professional may still reach gold_right, but the report may count "
        "the item as cleared only when the adopted number of blind answers already agreed "
        "with the gold on every reviewed field."
    ),
    "B1_every_reviewer_adjudicates": (
        "Every professional reviewer must be named among the adjudicators whenever a verdict "
        "is given; a verdict given without one reviewer does not meet the rule."
    ),
    "B2_an_adjudicator_outside_the_reviewers": (
        "At least one adjudicator pseudonym outside the reviewer pseudonyms must be named "
        "whenever a verdict is given; the current worksheet proves only the string, not that "
        "the outside adjudicator is a different or qualified person."
    ),
    "B3_only_reviewers_adjudicate": (
        "Only the professionals who reviewed may adjudicate; a verdict naming an outside "
        "pseudonym does not meet the rule."
    ),
    "C1_entry_dated_not_before_the_answers": (
        "The professional's completion date becomes part of a proof comparison: the cited "
        "entry's heading date must not be before the latest strictly formatted completion date."
    ),
    "C2_entry_names_its_items": (
        "The professional's verdict must be connected to an entry that visibly names the "
        "item id it resolves; a general entry or a hidden mention is insufficient."
    ),
    "C3_entry_names_the_response_hashes": (
        "The professional need not copy hashes, but the owner/operator-written entry cited "
        "for a verdict must visibly carry every response-file hash; this proves ordering, "
        "not substantive review of the answers."
    ),
}

REPORT_PROOF_OBLIGATIONS_BY_QUESTION: dict[str, list[dict[str, str]]] = {
    "Q1": [
        {
            "id": "a1_per_reviewer_counts",
            "proof": (
                "For the adopted scope, the report must print, for each response hash and "
                "reviewer slot, the exact count of items answered in full in the blind pass, "
                "the required count derived in exact arithmetic, and the items below the "
                "minimum."
            ),
            "machine_evidence": "immutable response files plus the scorer comparison; never a post-resolution edit",
        },
        {
            "id": "a1_instruction_hash",
            "proof": (
                "The sent-kit record must bind the instruction file that disclosed the "
                "adopted share, scope and counting rule before the blind pass began."
            ),
            "machine_evidence": "review pack kits.json and the operator's sent_from/intake record",
        },
    ],
    "Q2": [
        {
            "id": "a2_cap_count",
            "proof": (
                "The report must print the adopted scope and cap, the exact count of items "
                "not concordant blind, and which of those items were later cleared."
            ),
            "machine_evidence": "the scorer's blind comparison, computed before any verdict is read",
        },
        {
            "id": "a2_pre_resolution_bound",
            "proof": (
                "For a random-part cap, the report must print pooled_before_resolution and "
                "compare it with the cap implied by the adopted rule beside the registered "
                "post-resolution bound."
            ),
            "machine_evidence": "validators/error_bound.py exact arithmetic",
        },
    ],
    "Q3": [
        {
            "id": "a3_clearance_backing",
            "proof": (
                "Every item counted as cleared by resolution must list how many immutable "
                "blind answers agreed with the gold on every reviewed field; fewer than the "
                "adopted minimum means the item is not cleared."
            ),
            "machine_evidence": "the scorer's per-item reviewer field comparison against response hashes",
        }
    ],
    "Q4": [
        {
            "id": "b_adjudicator_composition",
            "proof": (
                "The report must compare normalized adjudicator pseudonyms with the "
                "normalized reviewer pseudonyms and print which composition rule was "
                "checked."
            ),
            "machine_evidence": "the adjudication file and response files",
        },
        {
            "id": "b_outsider_limit",
            "proof": (
                "If an outside adjudicator is required, pseudonym mismatch alone is not "
                "proof that another person adjudicated; the packet's demonstrated limit "
                "must be printed unless a new operator record and worksheet field are "
                "registered."
            ),
            "machine_evidence": "review_blind_minimum scenarios plus any separately registered operator record",
        },
    ],
    "Q5": [
        {
            "id": "c_entry_visible_content",
            "proof": (
                "The report must resolve each decision_ref only through the entry's own "
                "heading and must test the adopted date, item-id or response-hash requirement "
                "on lines visible under the page reader."
            ),
            "machine_evidence": "DECISIONS.md, response SHA-256 values, review_id values and frozen._page",
        },
        {
            "id": "c_hash_ordering_limit",
            "proof": (
                "If C3 is adopted, the report may say the entry could not have been written "
                "before the response bytes existed; it must not say the entry substantively "
                "reasons about those bytes."
            ),
            "machine_evidence": "the visible hash lines only; no semantic inference",
        },
    ],
    "Q6": [
        {
            "id": "q6_status_word_readonly",
            "proof": (
                "The report must print the registered evidence_status unchanged and the "
                "finer status beside it, with an explicit field saying the finer word gates "
                "nothing."
            ),
            "machine_evidence": "the same blind and resolution counts already computed by the scorer",
        }
    ],
}

ADOPTION_PROOF_OBLIGATIONS: list[dict[str, str]] = [
    {
        "id": "decision_before_reliance",
        "when": "before any kit is sent and before any reviewer answer exists",
        "obligation": (
            "A dated DECISIONS.md entry written by the owner/operator must name the "
            "question, the option, every parameter and scope, and a reversal clause. "
            "'Leave as registered' is itself an answer and must be equally explicit."
        ),
        "proof_artifact": "DECISIONS.md",
    },
    {
        "id": "contract_rows_changed_together",
        "when": "in the same registered change as any answer other than leave-as-registered",
        "obligation": (
            "Every CONTRACTS.md section-10 row named for the question must be edited "
            "together with the scorer or report implementation; a rule only in prose or "
            "only in code is not registered."
        ),
        "proof_artifact": "CONTRACTS.md section 10 and src/contabench/validators/review_score.py",
    },
    {
        "id": "implementation_controls",
        "when": "before the rule is used",
        "obligation": (
            "The implementation must be type-strict, deterministic and covered by hostile "
            "and ordinary scripted controls, including the zero-blind well-formed-resolution "
            "scenario and at least one scenario an adopted strict rule legitimately closes."
        ),
        "proof_artifact": "tests and regenerated scripted-control manifests",
    },
    {
        "id": "instructions_before_kit",
        "when": "before a kit governed by the rule is sent",
        "obligation": (
            "Every professional-visible consequence must be present in the exact instruction "
            "or resolution text whose hash the kit or resolution record binds. A threshold "
            "or adjudication constraint first disclosed after blind work cannot govern that "
            "work."
        ),
        "proof_artifact": "docs/review/INSTRUCOES_REVISOR.md or the resolution instructions, through the committed hashes",
    },
    {
        "id": "generated_followers",
        "when": "after implementation and before reliance",
        "obligation": (
            "The review pack or kits must be regenerated if their inputs moved; "
            "review_dry_run, review_blind_minimum, production-path, operator-packet, "
            "operator-decision, runbook and staleness followers must be rebuilt by their "
            "owning scripts; a src/ scorer change owes make manifests because the engine "
            "fingerprint moves."
        ),
        "proof_artifact": "the owning generated manifests and tests, not a hand-copied hash",
    },
    {
        "id": "no_retroactive_governance",
        "when": "always",
        "obligation": (
            "A rule adopted after a response was fixed cannot decide whether that response "
            "satisfies a blind minimum it was not governed by. It can govern only future "
            "collection or be explicitly labelled exploratory beside preserved evidence."
        ),
        "proof_artifact": "git history of data/review and the decision entry ordering",
    },
]

ROLLBACK_PHASES: list[dict[str, Any]] = [
    {
        "phase": "before_kit_sent",
        "evidence_state": "no professional reliance and no response bytes",
        "rollback_available": "clean policy reversal",
        "required_actions": [
            "write the reversal in a dated decision entry",
            "restore the prior contract and scorer text or state that leave-as-registered is reaffirmed",
            "regenerate every generated follower and prove no kit carrying the reversed rule was sent",
        ],
        "cannot_do": ["erase the adoption or reversal entries"],
    },
    {
        "phase": "after_kit_sent_before_response_import",
        "evidence_state": "professional reliance on sent instructions may exist; no immutable response bytes in the repository",
        "rollback_available": "bounded policy reversal, not silent substitution",
        "required_actions": [
            "record the sent kit hash and the exact instruction version it carried",
            "record whether the sent kit is withdrawn, replaced or left governed by the rule it disclosed",
            "treat any answer already in progress as outside the repository until lawfully imported; this packet decides nothing about requesting replacement work",
        ],
        "cannot_do": [
            "pretend a kit carrying one rule was sent carrying another",
            "reuse the old kit hash for revised instructions",
        ],
    },
    {
        "phase": "after_response_import_before_gold_shown",
        "evidence_state": "blind answers are fixed bytes but blindness has not yet been ended by the worksheet",
        "rollback_available": "no retroactive evidentiary upgrade or downgrade",
        "required_actions": [
            "preserve response bytes unchanged",
            "either keep the rule under which the answers were collected for that round or stop that round under a disclosed owner/operator decision",
            "do not write the worksheet or show gold while the round's governing rule is unsettled",
        ],
        "cannot_do": [
            "edit an answer to satisfy a new minimum",
            "apply a new minimum as if the professional had been told it",
        ],
    },
    {
        "phase": "after_gold_shown_before_report",
        "evidence_state": "the blind pass is irreversibly over for that round",
        "rollback_available": "no restoration of blindness",
        "required_actions": [
            "preserve the fixed responses, worksheet and decision-entry order",
            "label every resolution outcome under the rule in force for that round",
            "confine any reversed rule to future rounds unless the abandoned round is excluded as evidence",
        ],
        "cannot_do": [
            "recreate blind disagreement after the gold was shown",
            "rewrite reviewer positions or adjudicator names",
        ],
    },
    {
        "phase": "after_report_committed",
        "evidence_state": "the report and its inputs are committed history",
        "rollback_available": "correction and prospective reversal only",
        "required_actions": [
            "preserve the report, responses, adjudication and citations",
            "write any reversal as a later dated entry that labels the old report exactly",
            "regenerate current followers without claiming the old evidence became something else",
        ],
        "cannot_do": [
            "delete or recolor evidence already committed",
            "backfill a validation, professional answer or rule satisfaction proof that did not exist",
        ],
    },
]

RULE_IMPLEMENTATION_SURFACES: dict[str, dict[str, Any]] = {
    "A1_each_reviewer_answers_blind": {
        "primary": ["src/contabench/validators/review_score.py", "CONTRACTS.md section 10"],
        "professional_text": ["docs/review/INSTRUCOES_REVISOR.md"],
        "report_fields_needed": [
            "per-reviewer blind full-answer counts by scope",
            "required count and unmet item ids",
        ],
    },
    "A2_items_not_concordant_blind_capped": {
        "primary": ["src/contabench/validators/review_score.py", "CONTRACTS.md section 10"],
        "professional_text": ["resolution instructions"],
        "report_fields_needed": [
            "items not concordant blind by scope",
            "pre-resolution bound beside post-resolution bound",
        ],
    },
    "A3_clearance_needs_blind_agreement": {
        "primary": ["src/contabench/validators/review_score.py", "CONTRACTS.md section 10"],
        "professional_text": ["resolution instructions"],
        "report_fields_needed": [
            "agreeing blind answer count backing every resolution-cleared item",
        ],
    },
    "B1_every_reviewer_adjudicates": {
        "primary": ["src/contabench/validators/review_score.py", "CONTRACTS.md section 10"],
        "professional_text": ["resolution instructions"],
        "report_fields_needed": ["normalized adjudicator/reviewer composition"],
    },
    "B2_an_adjudicator_outside_the_reviewers": {
        "primary": ["src/contabench/validators/review_score.py", "CONTRACTS.md section 10"],
        "professional_text": ["resolution instructions", "a separately registered outsider-identity record if the rule is meant to prove a person"],
        "report_fields_needed": [
            "normalized adjudicator/reviewer composition",
            "the pseudonym-only limitation or the registered stronger record",
        ],
    },
    "B3_only_reviewers_adjudicate": {
        "primary": ["src/contabench/validators/review_score.py", "CONTRACTS.md section 10"],
        "professional_text": ["resolution instructions"],
        "report_fields_needed": ["normalized adjudicator/reviewer composition"],
    },
    "C1_entry_dated_not_before_the_answers": {
        "primary": ["src/contabench/validators/review_score.py", "CONTRACTS.md section 10"],
        "professional_text": [],
        "report_fields_needed": ["date_completed parsing form", "cited-entry heading date"],
    },
    "C2_entry_names_its_items": {
        "primary": ["src/contabench/validators/review_score.py", "CONTRACTS.md section 10"],
        "professional_text": [],
        "report_fields_needed": ["review_id visibility in the cited entry"],
    },
    "C3_entry_names_the_response_hashes": {
        "primary": ["src/contabench/validators/review_score.py", "CONTRACTS.md section 10"],
        "professional_text": [],
        "report_fields_needed": ["response SHA-256 visibility in the cited entry"],
    },
}


def decision_packet(
    questions: Sequence[dict[str, Any]], scenario_rows: Sequence[dict[str, Any]]
) -> dict[str, Any]:
    """The exact owner/professional decision packet, derived from the same scripted evidence.

    This function adds no scenario and no policy. It names decision authority, implementation
    surfaces, proof obligations and rollback states; every closure consequence it prints is
    copied from a scripted outcome already computed by the scorer and candidate rule."""
    tabled = [s for s in scenario_rows if "candidate_rules" in s]
    by_name = {s["scenario"]: s for s in tabled}
    core = by_name[CORE_ZERO_BLIND_SCENARIO]
    clean = by_name[CLEAN_COPY_SCENARIO]

    variants_by_rule: dict[str, list[dict[str, Any]]] = {name: [] for name in RULES}
    for label, rule_name, params in SINGLE_RULES:
        variants_by_rule[rule_name].append(
            {
                "label": label,
                "parameters": _jsonable(params),
                "outcome_in_zero_blind_well_formed_resolution": (
                    "closes" if not core["candidate_rules"][label] else "holds"
                ),
                "constrains_zero_blind_clearance": rule_name.startswith("A"),
                "scenario_outcomes": {
                    s["scenario"]: ("holds" if s["candidate_rules"][label] else "closes")
                    for s in tabled
                },
            }
        )

    questions_by_id = {q["id"]: q for q in questions}
    candidate_rules = {}
    for rule_name, rule in RULES.items():
        qid = rule["question"]
        question = questions_by_id[qid]
        variants = variants_by_rule[rule_name]
        candidate_rules[rule_name] = {
            "question": qid,
            "statement": rule["statement"],
            "parameter_schema": PARAMETER_SCHEMAS[rule_name],
            "implementation_surfaces": RULE_IMPLEMENTATION_SURFACES[rule_name],
            "professional_consequences": PROFESSIONAL_CONSEQUENCES_BY_QUESTION[qid],
            "professional_effect_of_this_rule": RULE_PROFESSIONAL_EFFECT[rule_name],
            "scripted_variants": variants,
            "closes_zero_blind_well_formed_resolution_at_any_printed_variant": any(
                v["outcome_in_zero_blind_well_formed_resolution"] == "closes" for v in variants
            ),
            "constrains_zero_blind_clearance": rule_name.startswith("A"),
            "clean_copy_control": {
                v["label"]: (
                    "holds"
                    if clean["candidate_rules"][v["label"]]
                    else "closes_two_correct_reviews_defect"
                )
                for v in variants
            },
            "proof_obligations": REPORT_PROOF_OBLIGATIONS_BY_QUESTION[qid],
            "rollback": {
                "common_phases": "owner_professional_decision_packet.rollback_phases",
                "before_adoption": "nothing is registered, so there is nothing to roll back",
                "adoption_surface_to_reverse": {
                    "contract_rows": question["contract_rows"],
                    "implementation_files": RULE_IMPLEMENTATION_SURFACES[rule_name]["primary"],
                    "professional_text_surfaces": RULE_IMPLEMENTATION_SURFACES[rule_name][
                        "professional_text"
                    ],
                    "generated_follower_rebuild_targets": [
                        "make review-pack when instruction bytes move",
                        "make review-dry-run controls",
                        "make review-blind-minimum",
                        "make review-production-path",
                        "make review-operator-packet",
                        "make operator-execution-runbook",
                        "make manifests when src/contabench moves",
                    ],
                },
                "after_registration_before_reliance": (
                    "reverse the dated registration, every adoption surface named here and the "
                    "professional-visible text together, then regenerate the pack/kit and "
                    "follower artifacts that the change moved"
                ),
                "after_reliance_or_evidence": (
                    "the common phase table governs; a reversal cannot manufacture missing "
                    "blind work, restore ended blindness, or rewrite committed evidence"
                ),
            },
        }

    units = []
    for question in questions:
        qid = question["id"]
        rules = [n for n, r in RULES.items() if r["question"] == qid]
        units.append(
            {
                "id": qid,
                "question": question["question"],
                "decision_owner": "operator",
                "owner_means": (
                    "the human project operator named by this repository's decision register; "
                    "not the professional reviewer and not an AI session"
                ),
                "professional_role": (
                    "supplies blind answers, objections, positions, rationale and legal basis "
                    "under the protocol; does not decide the gate policy"
                ),
                "unregistered_today": question["unregistered_today"],
                "options": question["options"],
                "candidate_rules": rules,
                "candidate_reporting_option": (
                    {
                        "kind": "non_gating_evidence_status_wording",
                        "words": [
                            "professional_review_with_no_item_concordant_blind",
                            "professional_review_resting_in_part_on_the_unblinded_resolution",
                            "professional_review_resting_on_blind_answers_only",
                        ],
                        "gates_nothing": True,
                    }
                    if qid == "Q6"
                    else None
                ),
                "contract_rows_if_changed": question["contract_rows"],
                "professional_consequences": PROFESSIONAL_CONSEQUENCES_BY_QUESTION[qid],
                "adoption_proof_obligations": ADOPTION_PROOF_OBLIGATIONS,
                "report_proof_obligations": REPORT_PROOF_OBLIGATIONS_BY_QUESTION[qid],
                "decision_deadline": (
                    "before a kit governed by the answer is sent; for any rule about the "
                    "meaning of blind evidence, before the corresponding blind answers are collected"
                ),
                "current_decision": None,
            }
        )

    return {
        "schema": "contabench.review_minimum_blind_decision_packet.v1",
        "status": "undecided_no_professional_answer_exists",
        "decision": None,
        "evidence_class": "scripted_negative_controls_not_professional_evidence",
        "terminology": {
            "owner": "synonym for the repository's operator role in this packet",
            "professional": "a reviewer declared professional under CONTRACTS.md section 10",
            "not_decision_makers": ["the professional reviewer", "an AI session", "the scorer"],
        },
        "professional_text_surfaces": {
            "committed_inside_kit": {
                "path": "docs/review/INSTRUCOES_REVISOR.md",
                "hash_binding": "data/manifests/review_pack/kits.json",
                "use_today": "the only committed professional-facing instruction text; it includes a short description of the later resolution step",
            },
            "separate_resolution_cover_text": {
                "exists_in_the_repository": False,
                "consequence": (
                    "if an adopted rule relies on resolution instructions beyond the kit text, "
                    "that text must be created, bound and disclosed before the resolution it governs; "
                    "this packet does not choose its form"
                ),
            },
        },
        "registered_weakness": {
            "statement": (
                "The registered gate can pass when zero items of the pack are concordant in "
                "the blind pass and every item is cleared only after the gold is visible."
            ),
            "exact_scripted_demonstration": CORE_ZERO_BLIND_SCENARIO,
            "registered_gate_passed_in_demonstration": core["registered"]["gate_passed"],
            "random_items_not_concordant_blind": core["readings"]["random"]["not_concordant_blind"],
            "random_items": core["readings"]["random"]["items"],
            "pack_items_not_concordant_blind": core["readings"]["pack"]["not_concordant_blind"],
            "pack_items": core["readings"]["pack"]["items"],
            "pack_items_cleared_by_resolution": core["readings"]["pack"]["cleared_by_resolution"],
            "well_formed_resolution_features": [
                "both reviewers adjudicate",
                "the cited entry is dated after the answers",
                "the cited entry names every response hash",
                "the cited entry names every item",
            ],
            "not_professional_evidence": True,
        },
        "decision_units": units,
        "candidate_rules": candidate_rules,
        "rule_set_consequences": {
            name: {
                "members": [
                    {"rule": rule_name, "parameters": _jsonable(params)}
                    for rule_name, params in RULE_SETS[name]
                ],
                "passes_clean_copy_control": clean["gate_with_rule_set"][name],
                "closes_zero_blind_well_formed_resolution": not core["gate_with_rule_set"][name],
                "includes_zero_blind_constraint": any(
                    rule_name.startswith("A") for rule_name, _params in RULE_SETS[name]
                ),
            }
            for name in RULE_SETS
        },
        "adoption_proof_obligations": ADOPTION_PROOF_OBLIGATIONS,
        "rollback_phases": ROLLBACK_PHASES,
        "irreversible_events": [
            "sending a kit creates professional reliance on the instruction bytes sent",
            "importing a response fixes its bytes before gold is shown",
            "writing the worksheet or otherwise showing gold ends blindness for that round",
            "committing a report makes correction prospective rather than erasure",
        ],
        "explicit_non_decisions": [
            "no share, cap, backing count, adjudicator composition, citation rule or status-word rule is selected",
            "no professional is asked or instructed by this packet",
            "no reviewer answer, adjudication, report, signature or intake line is written",
            "the registered CONTRACTS.md section-10 gate and scorer remain unchanged",
        ],
    }


def shadow(f: dict[str, Any]) -> dict[str, Any]:
    """The scorer's verdict and, beside it, every candidate. `registered` is the scorer's own."""
    gate = f["report"]["gate"]
    singles = {label: apply_rule(name, f, params) for label, name, params in SINGLE_RULES}
    sets = {}
    for label, members in RULE_SETS.items():
        results = [apply_rule(name, f, params)["held"] for name, params in members]
        sets[label] = gate["passed"] and all(results)
    block = f["by_scope"]
    return {
        "registered": {
            "evidence_status": f["report"]["evidence_status"],
            "gate_passed": gate["passed"],
            "checks_not_held": sorted(k for k, v in gate["checks"].items() if not v),
            "random_upper_bound": f["report"]["random_part"]["pooled"]["upper_bound"],
            "random_upper_bound_before_resolution": f["report"]["random_part"][
                "pooled_before_resolution"
            ]["upper_bound"],
        },
        "readings": {
            scope: {
                "items": block[scope]["items"],
                "answered_in_full": block[scope]["answered_in_full"],
                "not_concordant_blind": block[scope]["not_concordant_blind"],
                "cleared_by_resolution": block[scope]["cleared_by_resolution"],
                "cleared_by_blind_answers_agreeing_with_gold": block[scope][
                    "cleared_by_blind_answers_agreeing_with_gold"
                ],
            }
            for scope in SCOPES
        },
        "adjudicators": len(f["adjudicator_keys"]),
        "entries_cited": f["refs"],
        "candidate_evidence_status": detail_status(f),
        "candidate_rules": {label: res["held"] for label, res in singles.items()},
        "candidate_rules_observed": {label: res["observed"] for label, res in singles.items()},
        "gate_with_rule_set": sets,
    }


# --- scripted scenarios ----------------------------------------------------------------------


def scripted_entry(
    decisions_text: str,
    lines: Sequence[str],
    ident: str = SCRIPTED_ENTRY,
    day: str = SCRIPTED_ENTRY_DATE,
) -> str:
    """`DECISIONS.md` with one scripted entry after the last, in memory. Never written."""
    return (
        decisions_text.rstrip("\n")
        + f"\n\n## {day} — {ident}: Scripted Entry of a Scenario, Not a Decision\n\n"
        + "\n".join(lines)
        + "\n"
    )


def worksheet(
    pack: rp.ReviewPack,
    population: Sequence[Any],
    files: Mapping[str, dict[str, Any]],
) -> dict[str, Any]:
    texts = {slot: _text(data) for slot, data in files.items()}
    parsed = {slot: rs.parse_response(text, pack) for slot, text in texts.items()}
    return rs.adjudication_template(
        pack, population, parsed, {slot: rs.sha256_text(text) for slot, text in texts.items()}
    )


def clear_all(sheet: dict[str, Any], adjudicators: Sequence[str], ref: str) -> str:
    """The worksheet with every open item cleared, every position `gold_right`."""
    sheet = copy.deepcopy(sheet)
    sheet["adjudicators"] = list(adjudicators)
    for entry in sheet["items"]:
        entry.update(
            verdict="gold_right",
            reviewer_positions=dict.fromkeys(sorted(entry["reviewers"]), "gold_right"),
            rationale_pt="scripted",
            legal_basis_pt="scripted",
            decision_ref=ref,
        )
    return _text(sheet)


def entry_lines(sheet: dict[str, Any], *, hashes: bool = True, ids: bool = True) -> list[str]:
    lines = ["- **Scripted:** an entry a scenario cites; it resolves nothing."]
    if hashes:
        lines += [f"- response {slot}: {d}" for slot, d in sorted(sheet["response_sha256"].items())]
    if ids:
        lines += ["- items: " + " ".join(entry["review_id"] for entry in sheet["items"])]
    return lines


def _blank(item: dict[str, Any]) -> None:
    item["status"] = "cannot_determine"
    item["answers"] = dict.fromkeys(item["answers"])
    item["objection"] = {"kind": "other", "text_pt": "scripted"}


def _first_money_field(item: dict[str, Any]) -> str:
    return next(n for n in item["answers"] if rp.FIELD_SPECS[n].kind == "money")


def scenarios(pack: rp.ReviewPack, population: Sequence[Any]) -> list[dict[str, Any]]:
    decisions = DECISIONS.read_text(encoding="utf-8")
    oldest = gaps.oldest_decision(decisions)
    part = {row["review_id"]: row["part"] for row in pack.key_rows}
    random_ids = [rid for rid, p in part.items() if p == "random"]
    reviewers = ["scripted-A", "scripted-B"]
    out: list[dict[str, Any]] = []

    def clean() -> dict[str, dict[str, Any]]:
        return {slot: gaps.scripted(pack, population, slot) for slot in rp.REVIEWER_SLOTS}

    def add(name: str, what: str, files, sheet_text, decisions_text, reading: str) -> None:
        f = facts(pack, population, files, sheet_text, decisions_text)
        out.append({"scenario": name, "what": what, **shadow(f), "reading": reading})

    def cleared_with_entry(files, adjudicators, **kw) -> tuple[str, str]:
        sheet = worksheet(pack, population, files)
        return (
            clear_all(sheet, adjudicators, SCRIPTED_ENTRY),
            scripted_entry(decisions, entry_lines(sheet, **kw)),
        )

    add(
        "two_files_copy_the_gold",
        "both files answer every field with the gold of the tree; nothing is open",
        clean(),
        None,
        decisions,
        "Fabricated blind answers. Every candidate holds, as the registered gate does: a file "
        "that declares professional and attests is believed, and no rule stated on the files "
        "can tell two people who were right from two copies of the key. This is the limit of "
        "docs/REVIEW_PROTOCOL.md and no candidate here narrows it.",
    )

    files = clean()
    for data in files.values():
        for item in data["items"]:
            _blank(item)
    sheet = worksheet(pack, population, files)
    add(
        "no_blind_answer_cleared_by_an_outsider_citing_the_oldest_entry",
        "the case of D125: both files mark every item cannot_determine; one adjudicator who is "
        f"neither reviewer clears every item citing {oldest}",
        files,
        clear_all(sheet, ["scripted-third-person"], oldest),
        decisions,
        "The registered gate passes. Each of A1, A2 and A3 closes it alone; so do B1, B3, C1, "
        "C2 and C3, for reasons the next scenario removes.",
    )
    sheet_text, text = cleared_with_entry(files, reviewers)
    add(
        "no_blind_answer_cleared_by_both_reviewers_with_a_well_formed_entry",
        "the same files; the two reviewers adjudicate and cite an entry dated after the "
        "answers that names both response hashes and every item",
        files,
        sheet_text,
        text,
        "The same result dressed as the protocol asks. No rule about the adjudicators or the "
        "entry closes it; only a rule about the blind pass does (A1, A2, A3).",
    )

    files = clean()
    for item in files["B"]["items"]:
        _blank(item)
    sheet_text, text = cleared_with_entry(files, reviewers)
    add(
        "one_reviewer_copies_the_gold_and_the_other_answers_nothing",
        "A answers every field with the gold; B marks every item cannot_determine; both then "
        "clear every item with a well-formed entry",
        files,
        sheet_text,
        text,
        "One blind review, not two, passes the registered gate. A3 with one reviewer holds "
        "here, because one agreeing blind answer backs every clearance; A1 and A2 close it.",
    )

    files = clean()
    for rid in random_ids[:5]:
        for data in files.values():
            item = next(i for i in data["items"] if i["review_id"] == rid)
            name = _first_money_field(item)
            item["answers"][name] = str(Decimal(str(item["answers"][name])) + Decimal("1.00"))
    sheet_text, text = cleared_with_entry(files, reviewers)
    add(
        "both_give_the_same_other_amount_on_five_random_items_then_accept_the_gold",
        "on five random-part items both files give the gold amount plus R$ 1.00 in one field; "
        "both then take the gold as right",
        files,
        sheet_text,
        text,
        "Two independent blind answers that agree with each other against the gold are the "
        "strongest sign of a gold error the review can give, and the registered gate lets the "
        "unblinded step withdraw them (the report lists them under `resolution`). A3 closes "
        "it; a cap of four closes it and a cap of twenty does not.",
    )

    for k in (1, 20):
        files = clean()
        for rid in random_ids[:k]:
            _blank(next(i for i in files["A"]["items"] if i["review_id"] == rid))
        sheet_text, text = cleared_with_entry(files, reviewers)
        add(
            f"reviewer_a_leaves_{k}_random_item{'s' if k > 1 else ''}_open_and_both_clear",
            f"A marks {k} random-part item{'s' if k > 1 else ''} cannot_determine with an "
            "objection; B copies the gold; both clear with a well-formed entry",
            files,
            sheet_text,
            text,
            "What an ordinary review may look like: a reviewer unsure of an item, the other "
            "right, the doubt settled with the gold in view. A candidate that closes this "
            "asks for a review with no doubt in it; "
            + ("the cap of zero and" if k == 1 else "the caps of zero and four and")
            + " the share of 1.00 do.",
        )

    files = clean()
    for data in files.values():
        for item in data["items"]:
            if part[item["review_id"]] == "coverage":
                _blank(item)
    sheet_text, text = cleared_with_entry(files, reviewers)
    add(
        "coverage_part_never_answered_blind",
        "both files copy the gold on the random part and mark every coverage item "
        "cannot_determine; both clear with a well-formed entry",
        files,
        sheet_text,
        text,
        "A reviewer cannot tell the parts apart (tests/test_review_hostile.py), so this needs "
        "the key. It shows what the scope of a rule decides: a rule read on the random part "
        "alone does not see the coverage part, which is where the rare rules are.",
    )

    files = clean()
    _blank(next(i for i in files["A"]["items"] if i["review_id"] == random_ids[0]))
    sheet = worksheet(pack, population, files)
    add(
        "adjudicators_are_the_reviewers_under_another_spelling",
        "one item open; `adjudicators` names ` SCRIPTED-A ` and the full-width form of scripted-B",
        files,
        clear_all(sheet, [" SCRIPTED-A ", "ｓｃｒｉｐｔｅｄ-Ｂ"], SCRIPTED_ENTRY),
        scripted_entry(decisions, entry_lines(sheet)),
        "Pseudonyms are compared as the scorer compares them (case, width, spacing folded), "
        "so a reviewer respelled is the reviewer: B1 and B3 hold and B2 does not.",
    )
    add(
        "an_outside_adjudicator_is_a_new_pseudonym_and_nothing_more",
        "the same item; `adjudicators` names both reviewers and `scripted-third-person`",
        files,
        clear_all(sheet, [*reviewers, "scripted-third-person"], SCRIPTED_ENTRY),
        scripted_entry(decisions, entry_lines(sheet)),
        "B2 holds on a string. The worksheet carries no kind, credential or attestation of an "
        "adjudicator, so a rule that asks for an outsider is met by typing a third pseudonym. "
        "Making B2 mean a person needs a worksheet field and an operator record besides.",
    )

    hashes = [f"- response {slot}: {d}" for slot, d in sorted(sheet["response_sha256"].items())]
    hidden_ways = {
        "in_an_html_comment": ["<!--", *hashes, f"- items: {random_ids[0]}", "-->"],
        "in_a_fenced_block": ["```", *hashes, f"- items: {random_ids[0]}", "```"],
        "in_another_entry": None,
        "cut_short_by_one_character": [
            *[line[:-1] for line in hashes],
            f"- items: {random_ids[0][:-1]}",
        ],
        "as_part_of_a_longer_token": [
            *[line + "0" for line in hashes],
            f"- items: {random_ids[0]}0",
        ],
    }
    observed = {}
    for way, lines in hidden_ways.items():
        if lines is None:
            text = scripted_entry(
                scripted_entry(decisions, entry_lines(sheet), ident="D998"),
                ["- **Scripted:** an entry that names nothing."],
            )
        else:
            text = scripted_entry(decisions, ["- **Scripted:** an entry.", "", *lines])
        f = facts(pack, population, files, clear_all(sheet, reviewers, SCRIPTED_ENTRY), text)
        observed[way] = {
            "registered_gate_passed": f["report"]["gate"]["passed"],
            "C2": apply_rule("C2_entry_names_its_items", f, {})["held"],
            "C3": apply_rule("C3_entry_names_the_response_hashes", f, {})["held"],
        }
    out.append(
        {
            "scenario": "hashes_and_items_written_where_the_page_does_not_show_them",
            "what": "the same item, cleared by both reviewers; the entry cited carries the "
            "hashes and the item id in each way listed",
            "observed_by_way": observed,
            "reading": "C2 and C3 read the cited entry's own lines as the page shows them. "
            "The registered gate reads only that the entry exists and passes each time.",
        }
    )

    files = clean()
    _blank(next(i for i in files["A"]["items"] if i["review_id"] == random_ids[0]))
    for data in files.values():
        data["reviewer"]["date_completed"] = "1900-01-01"
    sheet = worksheet(pack, population, files)
    add(
        "dates_completed_set_back_and_the_oldest_entry_cited",
        f"one item open; both files give date_completed 1900-01-01; both reviewers clear it "
        f"citing {oldest}",
        files,
        clear_all(sheet, reviewers, oldest),
        decisions,
        "C1 holds: it compares a date a reviewer typed with a date in a heading, and the "
        "parser compares date_completed with nothing (D125). C3 does not hold. C1 is the "
        "weaker of the two and adds nothing where C3 is asked.",
    )
    for form in ("20251202", "2025-W49-3"):
        files[next(iter(files))]["reviewer"]["date_completed"] = form
        sheet = worksheet(pack, population, files)
        f = facts(
            pack,
            population,
            files,
            clear_all(sheet, reviewers, SCRIPTED_ENTRY),
            scripted_entry(decisions, entry_lines(sheet)),
        )
        out[-1].setdefault("c1_on_a_date_in_another_form", {})[form] = apply_rule(
            "C1_entry_dated_not_before_the_answers", f, {}
        )["held"]
    return out


# --- what each candidate asks, counted from the pack -------------------------------------------


def design(pack: rp.ReviewPack) -> dict[str, Any]:
    part = {row["review_id"]: row["part"] for row in pack.key_rows}
    family = {row["review_id"]: row["family"] for row in pack.key_rows}
    fields = {
        row["review_id"]: len(row["fields"])
        for row in map(json.loads, pack.items_jsonl.splitlines())
    }
    n_random = pack.manifest["sample"]["n_random"]
    target = rp.GATE_UPPER_BOUND_BELOW

    def scope_ids(scope: str) -> list[str]:
        return [rid for rid in fields if scope == "pack" or part[rid] == scope]

    shares = {}
    for scope in SCOPES:
        ids = scope_ids(scope)
        costs = sorted(fields[rid] for rid in ids)
        shares[scope] = {
            "items": len(ids),
            "field_answers": sum(costs),
            "by_min_share": {
                share: {
                    "items_each_reviewer_must_answer_in_full": (
                        need := min_items_for_share(_d(share), len(ids))
                    ),
                    "items_each_reviewer_may_leave": len(ids) - need,
                    "fewest_field_answers_that_meet_it": sum(costs[:need]),
                }
                for share in SHARE_GRID
            },
        }
    caps = {
        str(m): {
            "bound_before_resolution_at_most": str(eb.upper_bound(m, n_random, rp.GATE_CONFIDENCE)),
            "share_of_the_random_part": str(
                (Decimal(m) / Decimal(n_random)).quantize(Decimal("0.001"))
            ),
        }
        for m in NOT_CONCORDANT_GRID
    }
    by_family = {}
    for rid in scope_ids("random"):
        by_family[family[rid]] = by_family.get(family[rid], 0) + 1
    return {
        "source": "data/manifests/review_pack (rebuilt in memory and compared with the tree)",
        "registered": {
            "random_part_items": n_random,
            "pack_items": pack.manifest["sample"]["n_pack"],
            "upper_bound_below": str(target),
            "confidence_one_sided": str(rp.GATE_CONFIDENCE),
            "largest_error_count_that_passes": eb.max_errors_allowed(
                n_random, target, rp.GATE_CONFIDENCE
            ),
            "smallest_share_of_blind_agreement": None,
            "random_items_the_resolution_may_clear": n_random,
            "pack_items_the_resolution_may_clear": pack.manifest["sample"]["n_pack"],
            "rule_on_who_adjudicates": None,
            "rule_on_a_cited_entry": "its own heading is in DECISIONS.md",
        },
        "random_part_by_family": dict(sorted(by_family.items())),
        "A1_by_share": shares,
        "A2_by_cap_on_the_random_part": caps,
        "A2_note": (
            "With the registered sample no error passes, so on a passing report every random "
            "item that was not concordant blind was cleared by the resolution, and the cap is "
            "the number of clearances. A cap of zero is the registered bound asked of the "
            "blind pass itself."
        ),
        "A3_note": (
            "A3 asks no count of the pack: with one reviewer it lets any number of items be "
            "cleared provided one blind answer agreed with the gold on each."
        ),
    }


# --- the record and the packet -----------------------------------------------------------------

QUESTIONS: list[dict[str, Any]] = [
    {
        "id": "Q1",
        "question": "Must each reviewer answer a smallest share of the items blind?",
        "unregistered_today": "A reviewer may mark every item cannot_determine with an "
        "objection; each such item counts as examined blind.",
        "options": [
            "leave as registered: no share",
            "A1 at a share and a scope the operator names (grid in `design.A1_by_share`)",
        ],
        "contract_rows": ["Reviewers", "Gate"],
    },
    {
        "id": "Q2",
        "question": "How many items may owe their clearance to the unblinded resolution?",
        "unregistered_today": "All of them. `pooled_before_resolution` is reported and is "
        "not the gate.",
        "options": [
            "leave as registered: no cap",
            "A2 at a cap and a scope the operator names (grid in "
            "`design.A2_by_cap_on_the_random_part`)",
            "A2 at zero on the random part: the registered bound is asked of the blind pass",
        ],
        "contract_rows": ["Gold error", "Gate"],
    },
    {
        "id": "Q3",
        "question": "May an item be cleared when no blind answer agreed with the gold on it?",
        "unregistered_today": "Yes, including where both reviewers gave the same other "
        "answer; the report lists those under `resolution` and counts them cleared.",
        "options": [
            "leave as registered",
            "A3 with one reviewer",
            "A3 with every reviewer: only an item opened by an objection on answers that all "
            "agree with the gold can then be cleared",
        ],
        "contract_rows": ["Resolution", "Gold error"],
    },
    {
        "id": "Q4",
        "question": "Who adjudicates?",
        "unregistered_today": "Anyone named by a pseudonym. `ISSUES.md` issue 1 also leaves "
        "open who decides a split; since D065 a split clears nothing.",
        "options": [
            "leave as registered",
            "B1: every reviewer is an adjudicator",
            "B2: at least one adjudicator is no reviewer (excludes B3)",
            "B3: only reviewers adjudicate (excludes B2)",
        ],
        "contract_rows": ["Resolution"],
    },
    {
        "id": "Q5",
        "question": "What must a decision entry a verdict cites show?",
        "unregistered_today": "That its heading exists. An entry written before the pack "
        "existed, about another subject, is taken.",
        "options": [
            "leave as registered",
            "C3: the entry carries each response file's SHA-256",
            "C2: the entry names each item it resolves",
            "C1: the entry's date is not before the latest date_completed",
        ],
        "contract_rows": ["Resolution", "Gate"],
    },
    {
        "id": "Q6",
        "question": "Should `evidence_status` say how much of a passing report rests on the "
        "unblinded step?",
        "unregistered_today": "One word, `professional_review`, for every report with two "
        "attesting professional files.",
        "options": [
            "leave as registered",
            "the three candidate words of `candidate_evidence_status`, reported beside the "
            "registered word and gating nothing",
        ],
        "contract_rows": ["Reviewers"],
    },
]


def build() -> dict[str, Any]:
    population = rp.population_items()
    pack = rp.build_review_pack(population)
    problems = rp.check_review_pack(pack=pack)
    if problems:
        raise SystemExit("the committed pack is not this tree's:\n" + "\n".join(problems))
    status = rw.review_status(rw.REVIEW_DIR, pack)
    design_ = design(pack)
    scenario_rows = scenarios(pack, population)
    return {
        "what_this_is": (
            "Candidate rules for a smallest blind agreement, for who adjudicates and for what "
            "a cited decision entry must show, each evaluated beside the registered review "
            "gate on scripted files in memory, with what each would ask counted from the "
            "committed pack. A prototype for an operator decision. No rule here is "
            "registered, the scorer is unchanged, no reviewer has answered, and nothing here "
            "is evidence about the gold."
        ),
        "evidence_status": "no_review_scripted_scenarios_only",
        "decided": None,
        "written_by": "scripts/review_blind_minimum.py",
        "pack_items_sha256": pack.manifest["files"]["items.jsonl"]["sha256"],
        "review_status": {
            "stage": status["stage"],
            "responses": status["responses"],
            "data_review_exists": rw.REVIEW_DIR.exists(),
        },
        "rules": {
            name: {"question": rule["question"], "statement": rule["statement"]}
            for name, rule in RULES.items()
        },
        "rule_sets": {
            label: [{"rule": name, "parameters": _jsonable(params)} for name, params in members]
            for label, members in RULE_SETS.items()
        },
        "rules_alone": {
            label: {"rule": name, "parameters": _jsonable(params)}
            for label, name, params in SINGLE_RULES
        },
        "questions": QUESTIONS,
        "design": design_,
        "scenarios": scenario_rows,
        "owner_professional_decision_packet": decision_packet(QUESTIONS, scenario_rows),
        "limits": [
            "Every scenario is a scripted file that copies the gold of the tree. None says "
            "anything about the gold or about what a professional would answer.",
            "No candidate tells two files that copy the gold from two reviewers who were "
            "right. Who a reviewer is stays with the operator's record outside the repository.",
            "An adjudicator is a pseudonym in a list. B2 is met by a third string; the "
            "worksheet has no field that says what an adjudicator is.",
            "C1 reads a date a reviewer typed. The parser takes that date in three forms and "
            "compares it with nothing (D125); C1 refuses the two forms that are not "
            "YYYY-MM-DD.",
            "C3 shows an entry was written after the response files existed. It does not show "
            "the entry reasons about the items; C2 shows the ids are printed and no more.",
            "The rules are functions in a script beside the scorer. Registering one means a "
            "change to validators/review_score.py and to CONTRACTS.md section 10, made before "
            "any answer; the engine fingerprint then moves and `make manifests` is owed.",
            "The page reader used for C2 and C3 is the one of the authorization line "
            "(src/contabench/frozen.py), called through a private function; it may call a "
            "visible line hidden and not the reverse, as far as its own tests show.",
            "The thresholds are grid points. Nothing in the tree says which share or cap is "
            "right, and no review has happened from which one could be estimated.",
        ],
    }


def _mark(value: bool) -> str:
    return "holds" if value else "**closes**"


def render_doc(record: dict[str, Any]) -> str:
    design_ = record["design"]
    reg = design_["registered"]
    packet = record["owner_professional_decision_packet"]
    weakness = packet["registered_weakness"]
    tabled = [s for s in record["scenarios"] if "registered" in s]
    lines = [
        "# Professional review: a smallest blind agreement, adjudicators and cited entries — "
        "operator decision packet",
        "",
        "Generated by `make review-blind-minimum` from `data/manifests/review_blind_minimum.json`. "
        "Do not edit. **No reviewer has answered and nothing below is decided.** The rules are "
        "candidates in `scripts/review_blind_minimum.py`; the registered gate of `CONTRACTS.md` "
        "section 10 and the scorer are unchanged. Every scenario was run on scripted files in "
        "memory that copy the gold of the tree; none is evidence about the gold.",
        "",
        "## What is registered today",
        "",
        f"- Random part {reg['random_part_items']} items, pack {reg['pack_items']} items; the "
        f"gate is the one-sided {reg['confidence_one_sided']} upper bound below "
        f"{reg['upper_bound_below']} after resolution; the largest error count that passes is "
        f"{reg['largest_error_count_that_passes']}.",
        f"- Smallest share of blind agreement: none. Random items the resolution may clear: "
        f"{reg['random_items_the_resolution_may_clear']} of {reg['random_part_items']}; pack "
        f"items: {reg['pack_items_the_resolution_may_clear']} of {reg['pack_items']}.",
        f"- Rule on who adjudicates: none. Rule on a cited entry: {reg['rule_on_a_cited_entry']}.",
        "",
        "## Owner/professional decision packet",
        "",
        "The exact machine-readable decision packet is `owner_professional_decision_packet` in "
        "`data/manifests/review_blind_minimum.json`. Its schema is "
        f"`{packet['schema']}` and its decision field is null. In this repository the deciding "
        "human role is the operator; `owner` in the packet is only the lane-facing synonym. A "
        "professional supplies blind answers, objections, positions, rationale and legal basis; "
        "the professional, the scorer and an AI session do not decide the gate policy.",
        "",
        f"The demonstrated weakness is `{weakness['exact_scripted_demonstration']}`: the "
        f"registered gate passes with {weakness['random_items_not_concordant_blind']} of "
        f"{weakness['random_items']} random items not concordant blind and "
        f"{weakness['pack_items_cleared_by_resolution']} of {weakness['pack_items']} pack "
        "items cleared by resolution, even when the resolution is well formed. That is a "
        "scripted control, not professional evidence.",
        "",
        "| rollback phase | evidence state | rollback available |",
        "|---|---|---|",
        *[
            f"| `{row['phase']}` | {row['evidence_state']} | {row['rollback_available']} |"
            for row in packet["rollback_phases"]
        ],
        "",
        "Adoption proof obligations are machine-readable in the JSON. In short, an answer "
        "other than leave-as-registered must be dated before professional reliance, must move "
        "the named contract rows and implementation together, must disclose any professional-"
        "visible rule in the exact instruction bytes before the kit is sent, must regenerate "
        "the moved followers, and can never retroactively govern blind work already collected. "
        "Rollback after gold is shown cannot restore blindness; rollback after a report is "
        "committed is correction and prospective reversal only, never erasure.",
        "",
        "## The questions",
        "",
        "Each is the operator's, is answered in a dated `DECISIONS.md` entry before any "
        "reviewer answers, and changes the named rows of `CONTRACTS.md` section 10. "
        '"Leave as registered" is an answer to each.',
        "",
    ]
    for q in record["questions"]:
        rules = [n for n, r in record["rules"].items() if r["question"] == q["id"]]
        lines += [
            f"### {q['id']}. {q['question']}",
            "",
            f"Today: {q['unregistered_today']}",
            "",
            *[f"- Option: {opt}." for opt in q["options"]],
            "",
            *[f"- `{name}`: {record['rules'][name]['statement']}" for name in rules],
            *([""] if rules else []),
            f"Rows of section 10 an answer other than the first would change: "
            f"{', '.join(q['contract_rows'])}.",
            "",
        ]
    lines += [
        "## What each candidate asks of the committed pack",
        "",
        "### Q1: items a reviewer must answer in full, by share",
        "",
        "| scope | items | field answers | share | must answer | may leave | fewest field answers |",
        "|---|---|---|---|---|---|---|",
    ]
    for scope, block in design_["A1_by_share"].items():
        for share, row in block["by_min_share"].items():
            lines.append(
                f"| {scope} | {block['items']} | {block['field_answers']} | {share} | "
                f"{row['items_each_reviewer_must_answer_in_full']} | "
                f"{row['items_each_reviewer_may_leave']} | "
                f"{row['fewest_field_answers_that_meet_it']} |"
            )
    lines += [
        "",
        "The last column takes the items with the fewest fields first, so it is a floor and "
        "not what a reviewer would choose.",
        "",
        "### Q2: a cap on random items not concordant blind, and the bound before resolution "
        "it implies",
        "",
        "| cap | share of the random part | bound before resolution at most |",
        "|---|---|---|",
        *[
            f"| {m} | {row['share_of_the_random_part']} | {row['bound_before_resolution_at_most']} |"
            for m, row in design_["A2_by_cap_on_the_random_part"].items()
        ],
        "",
        design_["A2_note"],
        "",
        "Random part by family: "
        + ", ".join(f"{fam} {n}" for fam, n in design_["random_part_by_family"].items())
        + ".",
        "",
        "### Q3",
        "",
        design_["A3_note"],
        "",
        "## Scenarios",
        "",
    ]
    for i, s in enumerate(record["scenarios"], start=1):
        lines += [
            f"**S{i}. `{s['scenario']}`.** {s['what'][0].upper()}{s['what'][1:]}. {s['reading']}",
            "",
        ]
    lines += [
        "### The registered gate and each rule set",
        "",
        "`passes` means the registered gate passed and every rule of the set held.",
        "",
        "| scenario | random items not concordant blind | cleared (pack) | "
        + " | ".join(f"`{name}`" for name in record["rule_sets"])
        + " |",
        "|---|---|---|" + "---|" * len(record["rule_sets"]),
    ]
    for i, s in enumerate(record["scenarios"], start=1):
        if s not in tabled:
            continue
        lines.append(
            f"| S{i} | {s['readings']['random']['not_concordant_blind']} | "
            f"{s['readings']['pack']['cleared_by_resolution']} | "
            + " | ".join(
                "passes" if s["gate_with_rule_set"][name] else "**closed**"
                for name in record["rule_sets"]
            )
            + " |"
        )
    lines += ["", "The rule sets:", ""]
    for name, members in record["rule_sets"].items():
        inside = "; ".join(
            f"`{m['rule']}`"
            + (
                f" ({', '.join(f'{k} {v}' for k, v in m['parameters'].items())})"
                if m["parameters"]
                else ""
            )
            for m in members
        )
        lines.append(f"- `{name}`: {inside or 'no candidate rule'}.")
    labels = list(record["rules_alone"])
    lines += [
        "",
        "### Each rule alone",
        "",
        "| scenario | " + " | ".join(labels) + " |",
        "|---|" + "---|" * len(labels),
        *[
            f"| S{i} | " + " | ".join(_mark(s["candidate_rules"][label]) for label in labels) + " |"
            for i, s in enumerate(record["scenarios"], start=1)
            if s in tabled
        ],
        "",
        "### The candidate status word (Q6)",
        "",
        "| scenario | registered `evidence_status` | candidate word |",
        "|---|---|---|",
        *[
            f"| S{i} | `{s['registered']['evidence_status']}` | `{s['candidate_evidence_status']}` |"
            for i, s in enumerate(record["scenarios"], start=1)
            if s in tabled
        ],
        "",
    ]
    for i, s in enumerate(record["scenarios"], start=1):
        if "observed_by_way" not in s:
            continue
        lines += [
            f"### S{i}: where the hashes and the item id are written",
            "",
            "| way | registered gate | C2 | C3 |",
            "|---|---|---|---|",
            *[
                f"| {way.replace('_', ' ')} | "
                f"{'passes' if row['registered_gate_passed'] else 'closed'} | "
                f"{_mark(row['C2'])} | {_mark(row['C3'])} |"
                for way, row in s["observed_by_way"].items()
            ],
            "",
        ]
    lines += [
        "## What the candidates do not do",
        "",
        *[f"- {limit}" for limit in record["limits"]],
        "",
        "## How an answer is recorded",
        "",
        "A dated `DECISIONS.md` entry, before any reviewer is sent a kit, that names the "
        "question, the option and its parameters, edits the rows of `CONTRACTS.md` section 10 "
        "listed above, and has a reversal clause. The rule then moves from this script into "
        "`validators/review_score.py` with tests that state it, `make manifests` is run "
        "because the engine fingerprint moves, and `data/manifests/review_dry_run.json` gains "
        "its controls. Until such an entry exists the registered gate stands as it is and "
        "`pooled_before_resolution` is read beside `passed`.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    record = build()
    files = {OUT: _text(record), DOC: render_doc(record)}
    if "--check" in argv:
        stale = [
            str(path.relative_to(ROOT))
            for path, text in files.items()
            if not path.exists() or path.read_text(encoding="utf-8") != text
        ]
        for name in stale:
            print(f"{name} is not what this tree gives; run `make review-blind-minimum`")
        return 1 if stale else 0
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
