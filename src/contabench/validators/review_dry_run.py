"""Negative controls for the review workflow, run on scripted files. Not a review.

Each control plants one thing a real review could get wrong (a wrong answer, a skipped item, an
edited file, a swapped kit, a blocked order) and records whether the workflow did what
`docs/REVIEW_PROTOCOL.md` says it does. The "reviewers" are a function that copies the gold and
is told where to deviate; every file it writes says `scripted_test_fixture`. No control is
evidence about the gold, and the controls that relabel a scripted file as a professional's do
so in memory to show what the workflow cannot detect.

`run_controls` is a pure function of the pack and the population. Its output is committed as
`data/manifests/review_dry_run.json` and compared with a fresh run.
"""

from __future__ import annotations

import copy
import json
import tempfile
from collections.abc import Callable, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from contabench.eval.loss import ACCURACY_TOLERANCE_BRL
from contabench.schema import TaskInstance
from contabench.validators import review_pack as rp
from contabench.validators import review_score as rs
from contabench.validators import review_workflow as rw
from contabench.validators.error_bound import upper_bound
from contabench.validators.review_randomization import audit_orders

DRY_RUN_PATH = rp.REPO_ROOT / "data" / "manifests" / "review_dry_run.json"
_DECISIONS = "## 2000-01-01 — D000: Entry of the scripted dry run\n"
_CENT = Decimal("0.01")


def scripted_response(
    pack: rp.ReviewPack,
    population: Sequence[TaskInstance],
    slot: str,
    shift: dict[str, Decimal] | None = None,
    skip: Sequence[str] = (),
    object_to: Sequence[str] = (),
    professional: bool = False,
) -> dict[str, Any]:
    """A response that copies gold, moved by `shift` on `primary_tax_brl` where told. No person."""
    gold = {it.task_id: it for it in population}
    by_id = {row["review_id"]: gold[row["task_id"]] for row in pack.key_rows}
    data = rp.response_template(pack, slot)
    data["reviewer"].update(
        reviewer_kind="professional" if professional else "scripted_test_fixture",
        credential_kind="other",
        pseudonym=f"fixture-{slot}",
        attests_blind_and_independent=professional,
        date_completed="2000-01-01",
    )
    for conv in data["conventions"]:
        conv["answer"] = "sem_opiniao"
    for item in data["items"]:
        rid = item["review_id"]
        if rid in skip:
            continue
        item["status"] = "answered"
        for name in item["answers"]:
            item["answers"][name] = by_id[rid].ground_truth[name]
        if shift and rid in shift:
            moved = Decimal(item["answers"][rp.PRIMARY_FIELD]) + shift[rid]
            item["answers"][rp.PRIMARY_FIELD] = f"{moved:.2f}"
        if rid in object_to:
            item["objection"] = {"kind": "prompt_ambiguous", "text_pt": "fixture"}
    return data


def _text(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _refused(action: Callable[[], Any]) -> bool:
    try:
        action()
    except (rs.ReviewInputError, rp.ReviewPackError):
        return True
    return False


def run_controls(pack: rp.ReviewPack, population: Sequence[TaskInstance]) -> dict[str, Any]:
    n = pack.manifest["sample"]["n_random"]
    rnd = [row["review_id"] for row in pack.key_rows if row["part"] == "random"]
    cov = [row["review_id"] for row in pack.key_rows if row["part"] == "coverage"]
    ten = Decimal("10.00")
    controls: list[dict[str, Any]] = []

    def record(name: str, planted: str, expected: str, held: bool, **observed: Any) -> None:
        controls.append(
            {
                "control": name,
                "planted": planted,
                "expected": expected,
                "observed": observed,
                "held": bool(held),
            }
        )

    def report(a: dict, b: dict | None = None, sheet: dict | None = None) -> dict[str, Any]:
        texts = {"A.json": _text(a)} | ({"B.json": _text(b)} if b is not None else {})
        return rs.build_report(pack, population, texts, _text(sheet) if sheet else None, _DECISIONS)

    def worksheet(a: dict, b: dict) -> dict[str, Any]:
        hashes = {"A": rs.sha256_text(_text(a)), "B": rs.sha256_text(_text(b))}
        return rs.adjudication_template(pack, population, {"A": a, "B": b}, hashes)

    def resolve(sheet: dict, positions: dict[str, str], verdict: str = "gold_right") -> dict:
        filled = copy.deepcopy(sheet)
        filled["adjudicators"] = ["fixture-A", "fixture-B"]
        for entry in filled["items"]:
            entry.update(
                verdict=verdict,
                reviewer_positions=dict(positions),
                rationale_pt="fixture",
                legal_basis_pt="fixture",
                decision_ref="D000",
            )
        return filled

    clean_a = scripted_response(pack, population, "A")
    clean_b = scripted_response(pack, population, "B")

    # --- counting --------------------------------------------------------------------------
    out = report(clean_a, clean_b)
    pooled = out["random_part"]["pooled"]
    record(
        "scripted_files_copying_gold",
        "nothing; both scripted files equal the gold",
        "zero errors, the bound of zero errors, and a closed gate because no professional answered",
        pooled["errors"] == 0
        and pooled["upper_bound"] == str(upper_bound(0, n))
        and not out["gate"]["passed"]
        and out["evidence_status"] == "not_a_professional_review",
        errors=pooled["errors"],
        upper_bound=pooled["upper_bound"],
        gate_passed=out["gate"]["passed"],
        evidence_status=out["evidence_status"],
    )
    out = report(clean_a)
    record(
        "one_reviewer_only",
        "the second reviewer's file is absent",
        "every item is an error: one reviewer clears nothing",
        out["random_part"]["pooled"]["errors"] == n and not out["gate"]["passed"],
        errors=out["random_part"]["pooled"]["errors"],
        gate_passed=out["gate"]["passed"],
    )
    for k in (1, 2, 3):
        out = report(
            scripted_response(pack, population, "A", shift=dict.fromkeys(rnd[:k], ten)), clean_b
        )
        pooled = out["random_part"]["pooled"]
        record(
            f"planted_wrong_answers_random_part_{k}",
            f"reviewer A differs from gold on {k} item(s) of the random part",
            "that many errors, their exact bound, and the bound check as the design table has it",
            pooled["errors"] == k
            and pooled["upper_bound"] == str(upper_bound(k, n))
            and out["gate"]["checks"]["pooled_upper_bound_below_registered_value"]
            == (upper_bound(k, n) < rp.GATE_UPPER_BOUND_BELOW),
            errors=pooled["errors"],
            upper_bound=pooled["upper_bound"],
            bound_check=out["gate"]["checks"]["pooled_upper_bound_below_registered_value"],
        )
    out = report(scripted_response(pack, population, "A", shift={cov[0]: ten}), clean_b)
    record(
        "planted_wrong_answer_coverage_part",
        "reviewer A differs from gold on one item of the coverage part",
        "no error in the random part, one counted in the coverage part, which has no bound",
        out["random_part"]["pooled"]["errors"] == 0
        and out["coverage_part"]["errors"] == 1
        and "upper_bound" not in out["coverage_part"],
        random_errors=out["random_part"]["pooled"]["errors"],
        coverage_errors=out["coverage_part"]["errors"],
    )
    both = {rnd[0]: ten}
    out = report(
        scripted_response(pack, population, "A", shift=both),
        scripted_response(pack, population, "B", shift=both),
    )
    record(
        "both_reviewers_differ_from_gold_the_same_way",
        "both reviewers give the same answer, which is not the gold's",
        "an open item and an error: agreement between reviewers does not clear a difference",
        out["random_part"]["pooled"]["errors"] == 1
        and out["open_items"][0]["reasons"] == ["reviewer_differs_from_gold"],
        errors=out["random_part"]["pooled"]["errors"],
        reasons=out["open_items"][0]["reasons"],
    )
    inside = report(
        scripted_response(pack, population, "A", shift={rnd[0]: ACCURACY_TOLERANCE_BRL}), clean_b
    )
    outside = report(
        scripted_response(pack, population, "A", shift={rnd[0]: ACCURACY_TOLERANCE_BRL + _CENT}),
        clean_b,
    )
    record(
        "amount_at_and_beyond_the_tolerance",
        "an amount off by the scoring tolerance, then by one cent more",
        "no error at the tolerance, one error beyond it",
        inside["random_part"]["pooled"]["errors"] == 0
        and outside["random_part"]["pooled"]["errors"] == 1,
        errors_at_tolerance=inside["random_part"]["pooled"]["errors"],
        errors_one_cent_beyond=outside["random_part"]["pooled"]["errors"],
    )

    # --- resolution ------------------------------------------------------------------------
    a = scripted_response(
        pack, population, "A", shift={rnd[0]: ten}, skip=[rnd[1]], object_to=[rnd[2]]
    )
    sheet = worksheet(a, clean_b)
    agreed = {"A": "gold_right", "B": "gold_right"}
    out = report(a, clean_b, resolve(sheet, agreed))
    outcome = {row["review_id"]: row["outcome"] for row in out["open_items"]}
    before = out["random_part"]["pooled_before_resolution"]
    record(
        "unanimous_resolution_clears_and_is_shown",
        "three open items (a difference, a skipped item, an objection), all resolved gold_right "
        "by both reviewers with a decision entry",
        "the difference and the objection are cleared, the skipped item stays an error, and "
        "the bound before resolution still counts all three",
        outcome[rnd[0]] == outcome[rnd[2]] == "adjudicated_gold_right"
        and outcome[rnd[1]] == "fewer_blind_reviews_than_required"
        and out["random_part"]["pooled"]["errors"] == 1
        and before["errors"] == 3
        and before["items_cleared_by_resolution"] == 2,
        outcomes=[outcome[rnd[0]], outcome[rnd[1]], outcome[rnd[2]]],
        errors=out["random_part"]["pooled"]["errors"],
        errors_before_resolution=before["errors"],
    )
    out = report(a, clean_b, resolve(sheet, {"A": "gold_wrong", "B": "gold_right"}))
    outcome = {row["review_id"]: row["outcome"] for row in out["open_items"]}
    record(
        "reviewers_split_after_seeing_the_gold",
        "the verdict says gold_right while reviewer A's own position is gold_wrong",
        "the item stays an error: no rule is registered for a split",
        outcome[rnd[0]] == "reviewers_split_after_unblinding"
        and out["random_part"]["pooled"]["errors"] == 3,
        outcome=outcome[rnd[0]],
        errors=out["random_part"]["pooled"]["errors"],
    )
    wrong = resolve(sheet, {"A": "gold_wrong", "B": "gold_wrong"}, "gold_wrong")
    for entry in wrong["items"]:
        entry["fields_wrong"] = [rp.PRIMARY_FIELD]
    out = report(a, clean_b, wrong)
    record(
        "gold_wrong_verdict_is_an_error_and_a_fix_owed",
        "every open item resolved gold_wrong",
        "all three are errors; the two that both reviewers examined are listed as gold fixes "
        "owed, and the skipped one is not, because nobody can say its gold is wrong",
        out["random_part"]["pooled"]["errors"] == 3
        and sorted(out["gold_fixes_owed"]) == sorted([rnd[0], rnd[2]]),
        errors=out["random_part"]["pooled"]["errors"],
        gold_fixes_owed=len(out["gold_fixes_owed"]),
    )
    good = resolve(sheet, agreed)

    def broken(mutate: Callable[[dict], Any], a: dict = a) -> bool:
        bad = copy.deepcopy(good)
        mutate(bad)
        return _refused(lambda: report(a, clean_b, bad))

    edited = scripted_response(pack, population, "A", skip=[rnd[1]], object_to=[rnd[2]])
    refusals = {
        "decision_entry_that_does_not_exist": broken(
            lambda d: d["items"][0].update(decision_ref="D999")
        ),
        "verdict_without_rationale": broken(lambda d: d["items"][0].update(rationale_pt=" ")),
        "verdict_without_a_reviewer_position": broken(
            lambda d: d["items"][0]["reviewer_positions"].update(A=None)
        ),
        "verdict_with_no_adjudicator_named": broken(lambda d: d.update(adjudicators=[])),
        "gold_shown_on_the_worksheet_edited": broken(
            lambda d: d["items"][0]["gold"].update({rp.PRIMARY_FIELD: "0.00"})
        ),
        "reviewer_answer_on_the_worksheet_edited": broken(
            lambda d: d["items"][0]["reviewers"]["A"].update(notes_pt="edited")
        ),
        "open_item_removed_from_the_worksheet": broken(lambda d: d["items"].pop()),
        "response_edited_after_the_worksheet": broken(lambda d: None, a=edited),
    }
    record(
        "resolution_files_that_are_refused",
        "one defect at a time in a resolved worksheet, or in a response after it",
        "each is refused with a list of problems; none yields a report",
        all(refusals.values()),
        **refusals,
    )

    # --- import ----------------------------------------------------------------------------
    pro = scripted_response(pack, population, "A", professional=True)
    pro_bytes = _text(pro).encode("utf-8")

    def cannot_import(data: bytes) -> bool:
        return bool(rw.import_problems(data, pack)[1])

    swapped = copy.deepcopy(pro)
    swapped["items"] = sorted(swapped["items"], key=lambda item: item["review_id"])
    other_slot = copy.deepcopy(pro)
    other_slot["reviewer"]["slot"] = "B"
    named = copy.deepcopy(pro)
    named["reviewer"]["pseudonym"] = "fulano@example.org"

    def with_answer(value: Any) -> bytes:
        bad = copy.deepcopy(pro)
        bad["items"][0]["answers"][rp.PRIMARY_FIELD] = value
        return _text(bad).encode("utf-8")

    other_pack = rp.build_review_pack(population, seed=pack.manifest["sample"]["seed"] + 1)
    with tempfile.TemporaryDirectory() as tmp:
        review_dir = Path(tmp) / "review"
        source = Path(tmp) / "respostas.json"
        source.write_bytes(pro_bytes)
        first = rw.import_response(source, pack, review_dir)
        byte_equal = first.read_bytes() == pro_bytes
        receipt_current = (review_dir / rw.RECEIPT_NAME).read_text(
            encoding="utf-8"
        ) == rw.render_receipt(rw.import_receipt(review_dir, pack))
        source.write_bytes(with_answer("1.00"))
        no_overwrite = _refused(lambda: rw.import_response(source, pack, review_dir))
        first.write_bytes(with_answer("1.00"))
        tamper_seen = bool(rw.review_status(review_dir, pack)["problems"])
    imports = {
        "accepted_file_is_copied_byte_for_byte": byte_equal,
        "receipt_is_rebuilt_from_the_files": receipt_current,
        "second_file_for_the_same_slot": no_overwrite,
        "response_changed_after_import_is_reported": tamper_seen,
        "scripted_file": cannot_import(_text(clean_a).encode("utf-8")),
        "items_in_another_order_than_the_kit": cannot_import(_text(swapped).encode("utf-8")),
        "slot_relabelled": cannot_import(_text(other_slot).encode("utf-8")),
        "answers_to_another_pack": bool(rw.import_problems(pro_bytes, other_pack)[1]),
        "byte_order_mark": cannot_import(b"\xef\xbb\xbf" + pro_bytes),
        "utf_16": cannot_import(_text(pro).encode("utf-16")),
        "comma_decimal": cannot_import(with_answer("1.234,56")),
        "amount_as_a_number": cannot_import(with_answer(12.5)),
        "amount_in_non_ascii_digits": cannot_import(with_answer("١٢.٣٤")),
        "duplicate_key": cannot_import(pro_bytes.replace(b'"items"', b'"items": [], "items"', 1)),
        "untouched_template": cannot_import(_text(rp.response_template(pack, "A")).encode("utf-8")),
        "pseudonym_that_identifies": cannot_import(_text(named).encode("utf-8")),
    }
    record(
        "import_of_a_returned_file",
        "a file as a reviewer would return it, then one defect at a time",
        "the clean file is copied unchanged; every defect is refused or reported; nothing is "
        "repaired",
        all(imports.values()),
        **imports,
    )
    leaked = scripted_response(pack, population, "A")
    leaked["items"][0]["notes_pt"] = f"conforme {pack.key_rows[0]['rules'][0]}"
    out = report(leaked, clean_b)
    record(
        "reviewer_text_names_a_rule_id_of_the_key",
        "a note that names a rule id only the key and the repository contain",
        "the place is listed and the gate check on material outside the kit fails",
        not out["gate"]["checks"]["no_reviewer_text_names_material_outside_the_kit"]
        and len(out["reviewer_text"]["names_material_outside_the_kit"]["A"]) == 1,
        flags=len(out["reviewer_text"]["names_material_outside_the_kit"]["A"]),
    )
    moved = [
        it.model_copy(update={"ground_truth": {**it.ground_truth, rp.PRIMARY_FIELD: "1.23"}})
        if it.task_id == pack.key_rows[0]["task_id"]
        else it
        for it in population
    ]
    record(
        "gold_moved_after_the_pack_was_built",
        "one pack item's gold differs from the hash in the key",
        "no report: the pack is stale",
        _refused(
            lambda: rs.build_report(
                pack, moved, {"A.json": _text(clean_a), "B.json": _text(clean_b)}
            )
        ),
    )

    # --- kit and order ---------------------------------------------------------------------
    with tempfile.TemporaryDirectory() as tmp:
        kit_dir = Path(tmp) / "kit"
        rp.write_kit(pack, "A", kit_dir)
        archive = (Path(tmp) / f"{rp.kit_folder('A')}.zip").read_bytes()
        intact = rp.kit_problems(pack, "A", kit_dir) == []
        wrong_slot = bool(rp.kit_problems(pack, "B", kit_dir))
        with (kit_dir / "caderno.md").open("a", encoding="utf-8") as handle:
            handle.write("x")
        tampered = bool(rp.kit_problems(pack, "A", kit_dir))
    record(
        "kit_checksums",
        "a kit as written, the same kit read as the other reviewer's, and one byte appended",
        "the written kit and its archive match the committed checksums; the other two do not",
        intact
        and wrong_slot
        and tampered
        and pack.kits is not None
        and pack.kits["slots"]["A"]["archive_bytes"] == len(archive),
        written_kit_matches=intact,
        other_slot_differs=wrong_slot,
        appended_byte_seen=tampered,
    )
    ids = sorted(row["review_id"] for row in pack.key_rows)
    items = {row["review_id"]: it for row, it in zip(pack.key_rows, pack.selected, strict=True)}
    labels = rp.audit_labels(pack.key_rows, items)
    registered = {slot: block["order"] for slot, block in pack.manifest["reviewers"].items()}
    seed = pack.manifest["sample"]["seed"]

    def flags(orders: dict[str, list[str]]) -> list[str]:
        audit = audit_orders(seed, ids, orders, labels)
        return [*audit["structure_problems"], *audit["flags"]]

    by_family = sorted(registered["A"], key=lambda rid: labels["family"][rid])
    by_part = sorted(registered["A"], key=lambda rid: labels["part"][rid], reverse=True)
    shifted = registered["A"][1:] + registered["A"][:1]
    order_controls = {
        "registered_orders_not_flagged": flags(registered) == [],
        "order_grouped_by_family_flagged": any(
            "family" in f for f in flags({"A": by_family, "B": registered["B"]})
        ),
        "random_part_before_coverage_part_flagged": any(
            "part" in f for f in flags({"A": by_part, "B": registered["B"]})
        ),
        "same_order_for_both_reviewers_flagged": bool(
            flags({"A": registered["A"], "B": registered["A"]})
        ),
        "order_moved_by_one_position_flagged": any(
            "A_B" in f for f in flags({"A": registered["A"], "B": shifted})
        ),
        "items_file_order_given_to_a_reviewer_flagged": bool(
            flags({"A": ids, "B": registered["B"]})
        ),
        "order_missing_an_item_flagged": bool(
            flags({"A": registered["A"][1:], "B": registered["B"]})
        ),
    }
    record(
        "reviewer_order_audit",
        "the registered orders, then orders with structure planted",
        "the registered orders pass and every planted order is flagged",
        all(order_controls.values()),
        **order_controls,
    )

    # --- what the workflow cannot detect ---------------------------------------------------
    out = report(pro, scripted_response(pack, population, "B", professional=True))
    limits = [
        {
            "limit": "a_file_that_declares_a_professional_is_believed",
            "demonstration": (
                "two scripted files relabelled professional and attesting, in memory, with "
                "no difference from gold"
            ),
            "observed": {
                "gate_passed": out["gate"]["passed"],
                "evidence_status": out["evidence_status"],
            },
            "reading": (
                "The gate opens. Who a reviewer is and whether they worked blind is the "
                "operator's record outside the repository; the scorer cannot check it."
            ),
        }
    ]
    return {
        "what_this_is": (
            "Negative controls of the review workflow on scripted files. Not a review and not "
            "evidence about the gold: no reviewer has answered."
        ),
        "evidence_status": "scripted_negative_controls_not_a_review",
        "pack_items_sha256": pack.manifest["files"]["items.jsonl"]["sha256"],
        "n_controls": len(controls),
        "n_held": sum(c["held"] for c in controls),
        "all_held": all(c["held"] for c in controls),
        "controls": controls,
        "limits_demonstrated": limits,
    }


def render(result: dict[str, Any]) -> str:
    return json.dumps(result, indent=2, ensure_ascii=False) + "\n"
