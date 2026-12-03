"""What the professional review still owes, counted from the tree, and what the workflow lets through.

No reviewer has answered. This script writes no answer and reads none: it counts, from the
committed pack, what two reviewers would have to hand in before `make review-score` can give a
report, and sets beside it the other count of "pending answers" in the tree, the model answers
of the withdrawn pilot (`data/manifests/recollection_plan.json`), so that the two are not read
as one. A model answer is not a review answer and none is used as one here.

It also runs hostile cases on scripted files, in memory: files that copy the gold from the
tree, relabelled `professional`, with one thing made wrong. Each row records what the scorer
did. They are evidence about the workflow and none about the gold.

    PYTHONPATH=src python scripts/review_evidence_gaps.py            # write record and document
    PYTHONPATH=src python scripts/review_evidence_gaps.py --check    # compare with a fresh run

It calls no model and builds no `test_frozen` item (the pack population is `dev`).
"""

from __future__ import annotations

import json
import re
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from contabench.validators import error_bound as eb
from contabench.validators import review_pack as rp
from contabench.validators import review_score as rs
from contabench.validators import review_workflow as rw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "review_evidence_gaps.json"
DOC = ROOT / "docs" / "REVIEW_EVIDENCE_GAPS.md"
PLAN = ROOT / "data" / "manifests" / "recollection_plan.json"
DECISIONS = ROOT / "DECISIONS.md"


def _text(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def scripted(pack: rp.ReviewPack, population: list, slot: str) -> dict[str, Any]:
    """A file that copies the gold of the tree and declares `professional`. Not a person."""
    gold = {it.task_id: it for it in population}
    by_id = {row["review_id"]: gold[row["task_id"]] for row in pack.key_rows}
    data = rp.response_template(pack, slot)
    data["reviewer"].update(
        reviewer_kind="professional",
        credential_kind="other",
        pseudonym=f"scripted-{slot}",
        attests_blind_and_independent=True,
        date_completed="2026-12-02",
    )
    for conv in data["conventions"]:
        conv["answer"] = "sem_opiniao"
    for item in data["items"]:
        item["status"] = "answered"
        for name in item["answers"]:
            item["answers"][name] = by_id[item["review_id"]].ground_truth[name]
    return data


def resolve_all(
    pack: rp.ReviewPack,
    population: list,
    files: dict[str, dict],
    adjudicators: list[str],
    ref: str,
) -> str:
    """The worksheet with every open item cleared, both positions `gold_right`."""
    texts = {slot: _text(data) for slot, data in files.items()}
    parsed = {slot: rs.parse_response(text, pack) for slot, text in texts.items()}
    sheet = rs.adjudication_template(
        pack, population, parsed, {slot: rs.sha256_text(text) for slot, text in texts.items()}
    )
    sheet["adjudicators"] = adjudicators
    for entry in sheet["items"]:
        entry.update(
            verdict="gold_right",
            reviewer_positions=dict.fromkeys(sorted(files), "gold_right"),
            rationale_pt="scripted",
            legal_basis_pt="scripted",
            decision_ref=ref,
        )
    return _text(sheet)


def _report(pack, population, files, sheet=None) -> dict[str, Any]:
    texts = {f"{slot}.json": _text(data) for slot, data in files.items()}
    return rs.build_report(pack, population, texts, sheet, DECISIONS.read_text(encoding="utf-8"))


def _summary(report: dict[str, Any]) -> dict[str, Any]:
    random_part = report["random_part"]
    return {
        "evidence_status": report["evidence_status"],
        "gate_passed": report["gate"]["passed"],
        "checks_not_held": sorted(k for k, v in report["gate"]["checks"].items() if not v),
        "random_errors": random_part["pooled"]["errors"],
        "random_upper_bound": random_part["pooled"]["upper_bound"],
        "random_errors_before_resolution": random_part["pooled_before_resolution"]["errors"],
        "random_upper_bound_before_resolution": random_part["pooled_before_resolution"][
            "upper_bound"
        ],
    }


def oldest_decision(text: str) -> str:
    return re.findall(r"^## \d{4}-\d{2}-\d{2} — (D\d{3}):", text, flags=re.MULTILINE)[0]


def _refused(action) -> bool:
    try:
        action()
    except rs.ReviewInputError:
        return True
    return False


DATE_FORMS: tuple[str, ...] = (
    "2026-12-02",
    "20261202",
    "2026-W49-3",
    "1900-01-01",
    "2999-12-31",
    "2026-12-02T00:00:00",
    " 2026-12-02",
    "02/12/2026",
)


def hostile_cases(pack: rp.ReviewPack, population: list) -> list[dict[str, Any]]:
    decisions = DECISIONS.read_text(encoding="utf-8")
    ref = oldest_decision(decisions)
    random_ids = [row["review_id"] for row in pack.key_rows if row["part"] == "random"]
    cases: list[dict[str, Any]] = []

    def clean() -> dict[str, dict]:
        return {slot: scripted(pack, population, slot) for slot in rp.REVIEWER_SLOTS}

    def blank(item: dict, kind: str) -> None:
        item["status"] = "cannot_determine"
        item["answers"] = dict.fromkeys(item["answers"])
        item["objection"] = {"kind": kind, "text_pt": "scripted"}

    files = clean()
    for data in files.values():
        for item in data["items"]:
            blank(item, "other")
    sheet = resolve_all(pack, population, files, ["scripted-third-person"], ref)
    cases.append(
        {
            "case": "no_blind_answer_at_all_then_everything_cleared_with_the_gold_in_view",
            "what": (
                "both files mark every item cannot_determine with an objection; the worksheet "
                "clears every item with both positions gold_right, names one adjudicator who "
                f"is neither reviewer, and cites {ref}, the oldest entry of DECISIONS.md"
            ),
            "kind": "limit_observed",
            "observed": {
                **_summary(_report(pack, population, files, sheet)),
                "field_answers_given_blind": 0,
                "decision_entry_cited": ref,
                "adjudicator_is_a_reviewer": False,
            },
            "reading": (
                "The registered gate reads the bound after resolution. It registers no "
                "smallest share of blind agreement, does not ask that an entry cited be about "
                "the item or be written after the answers, and does not ask that an "
                "adjudicator be one of the reviewers. The bound before resolution is in the "
                "report beside it and shows the whole result came from the unblinded step. "
                "Whether any of the three should close the gate is not registered and is the "
                "operator's (ISSUES.md issue 1)."
            ),
        }
    )

    files = clean()
    blank(next(i for i in files["A"]["items"] if i["review_id"] == random_ids[0]), "other")
    before = _summary(_report(pack, population, files))
    sheet = resolve_all(pack, population, files, ["scripted-A", "scripted-B"], ref)
    cases.append(
        {
            "case": "one_random_item_left_open_by_one_reviewer",
            "what": "reviewer A marks one random-part item cannot_determine; B copies the gold",
            "kind": "rule_held",
            "observed": {
                "without_a_resolution": before,
                "with_a_unanimous_gold_right": _summary(_report(pack, population, files, sheet)),
            },
            "reading": (
                "One open item of the random part closes the gate until it is resolved: the "
                "registered sample leaves room for no error."
            ),
        }
    )

    files = clean()
    skipped = next(i for i in files["B"]["items"] if i["review_id"] == random_ids[0])
    skipped["status"] = "not_reviewed"
    skipped["answers"] = dict.fromkeys(skipped["answers"])
    sheet = resolve_all(pack, population, files, ["scripted-A", "scripted-B"], ref)
    cases.append(
        {
            "case": "one_random_item_not_reviewed_by_one_reviewer",
            "what": (
                "reviewer B leaves one random-part item not_reviewed; the worksheet clears it "
                "with both positions gold_right"
            ),
            "kind": "rule_held",
            "observed": _summary(_report(pack, population, files, sheet)),
            "reading": (
                "An item fewer than the required reviewers examined blind is an error whatever "
                "its verdict, so one skipped item of the random part cannot be made up later."
            ),
        }
    )

    one = {"A": scripted(pack, population, "A")}
    cases.append(
        {
            "case": "files_handed_to_the_scorer_by_number",
            "what": "no file, one file, two files that copy the gold",
            "kind": "rule_held",
            "observed": {
                "0": "refused"
                if _refused(lambda: rs.build_report(pack, population, {}))
                else "scored",
                "1": _summary(_report(pack, population, one)),
                "2": _summary(_report(pack, population, clean())),
            },
            "reading": (
                "Fewer files than the minimum never open the gate. That one file is scored at "
                "all, and not refused, is left to the operator (ISSUES.md issue 1). Two files "
                "that copy the gold open it: a file that declares professional is believed."
            ),
        }
    )

    accepted = {}
    for form in DATE_FORMS:
        data = scripted(pack, population, "A")
        data["reviewer"]["date_completed"] = form
        accepted[form] = not _refused(lambda data=data: rs.parse_response(_text(data), pack))
    cases.append(
        {
            "case": "date_completed_in_other_forms_and_other_centuries",
            "what": "one file with reviewer.date_completed written in each form listed",
            "kind": "defect_observed",
            "observed": {"accepted_by_the_parser": accepted},
            "reading": (
                "The parser says the date must be written YYYY-MM-DD and takes what "
                "date.fromisoformat takes, which on the interpreters CI runs includes the "
                "basic form and the week form. It compares the date with nothing, so a date "
                "before the pack existed or far in the future passes. No count depends on the "
                "date. The strict form is a change to validators/review_score.py and is not "
                "made here (tests/test_review_hostile.py holds it as an expected failure)."
            ),
        }
    )
    return cases


def owed(pack: rp.ReviewPack) -> dict[str, Any]:
    """What the reviewers have to hand in, counted from the pack."""
    family = {row["review_id"]: row["family"] for row in pack.key_rows}
    part = {row["review_id"]: row["part"] for row in pack.key_rows}
    by_family: dict[str, dict[str, int]] = {}
    by_kind: dict[str, int] = {}
    fields_total = 0
    for line in pack.items_jsonl.splitlines():
        row = json.loads(line)
        block = by_family.setdefault(
            family[row["review_id"]], {"items": 0, "random": 0, "coverage": 0, "field_answers": 0}
        )
        block["items"] += 1
        block[part[row["review_id"]]] += 1
        block["field_answers"] += len(row["fields"])
        fields_total += len(row["fields"])
        for name in row["fields"]:
            kind = rp.FIELD_SPECS[name].kind
            by_kind[kind] = by_kind.get(kind, 0) + 1
    slots = len(pack.manifest["reviewers"])
    n_items = pack.manifest["sample"]["n_pack"]
    design = pack.manifest["error_bound_design"]
    target = pack.manifest["gate"]["upper_bound_below"]
    return {
        "reviewers_required": rp.MIN_PROFESSIONAL_REVIEWERS,
        "reviewer_slots": sorted(pack.manifest["reviewers"]),
        "per_reviewer": {
            "item_entries": n_items,
            "field_answers": fields_total,
            "field_answers_by_kind": dict(sorted(by_kind.items())),
            "convention_answers": len(rp.CONVENTION_QUESTIONS),
            "attestation": 1,
            "by_family": dict(sorted(by_family.items())),
        },
        "all_reviewers": {
            "item_entries": n_items * slots,
            "field_answers": fields_total * slots,
            "convention_answers": len(rp.CONVENTION_QUESTIONS) * slots,
        },
        "item_entries_received": 0 if not rw.response_paths(rw.REVIEW_DIR) else None,
        "then_owed": [
            "an adjudication file with a verdict, each reviewer's position, a rationale, a "
            "legal basis and a DECISIONS.md entry for every open item and disputed convention",
            "the report make review-score writes from them, committed under data/review/",
        ],
        "room_in_the_gate": {
            "random_part_items": pack.manifest["sample"]["n_random"],
            "registered_value": target,
            "largest_error_count_that_passes": design["samples"]["pooled_random"][
                "max_errors_below_target"
            ][target],
            "upper_bound_by_errors": design["samples"]["pooled_random"]["upper_bound_by_errors"],
            "random_part_needed_to_pass_with_one_error": design["min_sample_size_for_target"][
                target
            ]["one_error"],
        },
    }


def pilot_ledger(pack: rp.ReviewPack) -> dict[str, Any]:
    """The other pending count of the tree: model answers of the withdrawn pilot."""
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    ledger = plan["ledger"]
    rows = ledger["rows"]
    part = {row["task_id"]: row["part"] for row in pack.key_rows}
    items = sorted({row["key"] for row in rows})
    in_pack = [key for key in items if key in part]
    return {
        "source": "data/manifests/recollection_plan.json",
        "what_it_counts": (
            "rows of the withdrawn model pilot whose prompt changed and that a recollection "
            "would send to a model again (docs/RECOLLECTION.md)"
        ),
        "n_pending_model_answers": ledger["n_pending"],
        "by_split": ledger["by_split"],
        "by_family": ledger["by_family"],
        "distinct_items": len(items),
        "distinct_items_in_the_review_population_split": sum(
            key.startswith(f"{rp.PACK_SPLIT}_") for key in items
        ),
        "distinct_items_that_are_review_pack_items": len(in_pack),
        "of_those_in_the_random_part": sum(part[key] == "random" for key in in_pack),
        "is_a_review_answer": False,
        "reading": (
            "None of these is owed by a reviewer and none can stand for one. They are model "
            "answers, most of them on val_cal, which the review never draws from. Collecting "
            "them is a model run and needs the operator; the review needs two professionals. "
            "The two counts close different gaps and neither closes the other."
        ),
    }


def build() -> dict[str, Any]:
    population = rp.population_items()
    pack = rp.build_review_pack(population)
    problems = rp.check_review_pack(pack=pack)
    if problems:
        raise SystemExit("the committed pack is not this tree's:\n" + "\n".join(problems))
    status = rw.review_status(rw.REVIEW_DIR, pack)
    return {
        "what_this_is": (
            "What the professional review owes before it can be scored, counted from the "
            "committed pack; the pending model answers of the withdrawn pilot, set beside it "
            "so the two are not confused; and hostile cases run on scripted files in memory. "
            "No reviewer has answered. Nothing here is evidence about the gold."
        ),
        "evidence_status": "no_review_scripted_cases_only",
        "written_by": "scripts/review_evidence_gaps.py",
        "pack_items_sha256": pack.manifest["files"]["items.jsonl"]["sha256"],
        "review_status": {
            "stage": status["stage"],
            "responses": status["responses"],
            "problems": status["problems"],
            "data_review_exists": rw.REVIEW_DIR.exists(),
        },
        "review_answers_owed": owed(pack),
        "pilot_model_answers_pending": pilot_ledger(pack),
        "hostile_cases": hostile_cases(pack, population),
        "small_amounts": {
            "what": (
                "reviewed gold amounts of the pack that are not zero and not above the "
                "tolerance, where an answer of 0.00 would agree with a gold that is not zero"
            ),
            "tolerance_brl": str(rs.ACCURACY_TOLERANCE_BRL),
            "count": sum(
                Decimal("0") < Decimal(str(it.ground_truth[name])) <= rs.ACCURACY_TOLERANCE_BRL
                for it in pack.selected
                for name in rp.review_fields(it.family)
                if rp.FIELD_SPECS[name].kind == "money"
            ),
        },
        "bound_at_the_registered_sample": {
            str(k): str(eb.upper_bound(k, pack.manifest["sample"]["n_random"], rp.GATE_CONFIDENCE))
            for k in (0, 1)
        },
    }


def render_doc(record: dict[str, Any]) -> str:
    owe = record["review_answers_owed"]
    per, both, room = owe["per_reviewer"], owe["all_reviewers"], owe["room_in_the_gate"]
    pilot = record["pilot_model_answers_pending"]
    lines = [
        "# Professional review: what is owed, and what the workflow lets through",
        "",
        "Generated by `make review-evidence-gaps` from `data/manifests/review_evidence_gaps.json`. "
        "Do not edit. **No reviewer has answered.** Every case below was run on scripted files "
        "in memory; none is evidence about the gold (`DECISIONS.md` D119).",
        "",
        "## Two counts of pending answers that are not the same thing",
        "",
        f"- **Review answers owed: {both['item_entries']} item entries** "
        f"({per['item_entries']} items for each of {len(owe['reviewer_slots'])} reviewers), "
        f"holding {both['field_answers']} field answers, plus {both['convention_answers']} "
        f"convention answers and one attestation per reviewer. Received: "
        f"{owe['item_entries_received']}. Stage: `{record['review_status']['stage']}`.",
        f"- **Model answers pending: {pilot['n_pending_model_answers']}** "
        f"(`{pilot['source']}`). These are rows of the withdrawn pilot. They cover "
        f"{pilot['distinct_items']} distinct items, {pilot['distinct_items_in_the_review_population_split']} "
        f"of them in `dev`; {pilot['distinct_items_that_are_review_pack_items']} are review-pack "
        f"items ({pilot['of_those_in_the_random_part']} in the random part). "
        "None is a review answer.",
        "",
        pilot["reading"],
        "",
        "## Owed by each reviewer",
        "",
        "| family | items | random | coverage | field answers |",
        "|---|---|---|---|---|",
        *[
            f"| {fam} | {b['items']} | {b['random']} | {b['coverage']} | {b['field_answers']} |"
            for fam, b in per["by_family"].items()
        ],
        "",
        "Field answers by kind: "
        + ", ".join(f"{kind} {n}" for kind, n in per["field_answers_by_kind"].items())
        + ".",
        "",
        "Then: " + "; ".join(owe["then_owed"]) + ".",
        "",
        "## Room in the gate",
        "",
        f"The random part has {room['random_part_items']} items and the registered value is "
        f"{room['registered_value']}. The largest error count that passes is "
        f"{room['largest_error_count_that_passes']}. Bound by errors: "
        + ", ".join(f"{k} → {v}" for k, v in room["upper_bound_by_errors"].items())
        + f". A random part of {room['random_part_needed_to_pass_with_one_error']} items would "
        "be needed to pass with one error; changing the sample is a decision entry made before "
        "any answer.",
        "",
        f"Reviewed gold amounts of the pack that are not zero and at most the tolerance of "
        f"R$ {record['small_amounts']['tolerance_brl']}: {record['small_amounts']['count']}.",
        "",
        "## Hostile cases",
        "",
    ]
    for case in record["hostile_cases"]:
        lines += [
            f"### `{case['case']}` ({case['kind']})",
            "",
            case["what"][0].upper() + case["what"][1:] + ".",
            "",
            "```json",
            json.dumps(case["observed"], indent=2, ensure_ascii=False),
            "```",
            "",
            case["reading"],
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
            print(f"{name} is not what this tree gives; run `make review-evidence-gaps`")
        return 1 if stale else 0
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
