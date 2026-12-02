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
import io
import json
import tempfile
import warnings
import zipfile
from collections.abc import Callable, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from contabench.eval.loss import ACCURACY_TOLERANCE_BRL
from contabench.schema import TaskInstance
from contabench.validators import review_pack as rp
from contabench.validators import review_packaging as pk
from contabench.validators import review_score as rs
from contabench.validators import review_workflow as rw
from contabench.validators.error_bound import (
    BoundInputError,
    max_errors_allowed,
    mixture_bound_is_conservative,
    upper_bound,
)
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

    _wave3_controls(pack, population, record, report, worksheet, resolve)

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
    limits += _wave3_limits(pack, population, report, worksheet, resolve)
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


def _bound_refused(action: Callable[[], Any]) -> bool:
    try:
        action()
    except BoundInputError:
        return True
    return False


def _wave3_controls(
    pack: rp.ReviewPack,
    population: Sequence[TaskInstance],
    record: Callable[..., None],
    report: Callable[..., dict[str, Any]],
    worksheet: Callable[[dict, dict], dict[str, Any]],
    resolve: Callable[..., dict],
) -> None:
    """Controls added after D065: identity, order, resolution files, archives, bound misuse."""
    n = pack.manifest["sample"]["n_random"]
    rnd = [row["review_id"] for row in pack.key_rows if row["part"] == "random"]
    ten = Decimal("10.00")
    pro = scripted_response(pack, population, "A", professional=True)
    clean_a = scripted_response(pack, population, "A")
    clean_b = scripted_response(pack, population, "B")

    def cannot_import(data: dict) -> bool:
        return bool(rw.import_problems(_text(data).encode("utf-8"), pack)[1])

    def check(out: dict, name: str) -> bool:
        return bool(out["gate"]["checks"][name])

    # --- identity --------------------------------------------------------------------------
    def with_pseudonym(value: str) -> dict:
        data = copy.deepcopy(pro)
        data["reviewer"]["pseudonym"] = value
        return data

    def with_item(**changes: Any) -> dict:
        data = copy.deepcopy(pro)
        data["items"][0].update(changes)
        return data

    basis = copy.deepcopy(pro)
    basis["conventions"][0]["basis_pt"] = "ver com fulano@example.org"
    identity = {
        "plain_pseudonym_accepted": not cannot_import(with_pseudonym("revisor-1")),
        "pseudonym_formatted_cpf": cannot_import(with_pseudonym("123.456.789-09")),
        "pseudonym_telephone": cannot_import(with_pseudonym("(11) 91234-5678")),
        "pseudonym_e_mail_full_width_at": cannot_import(with_pseudonym("fulano＠example.org")),
        "pseudonym_registration": cannot_import(with_pseudonym("CRC-SP 1SP1234")),
        "e_mail_in_an_objection": cannot_import(
            with_item(objection={"kind": "prompt_ambiguous", "text_pt": "fulano@example.org"})
        ),
        "e_mail_in_a_convention_basis": cannot_import(basis),
        "registration_number_in_a_note": cannot_import(
            with_item(notes_pt="Fulano, CRC-SP 1SP123456/O-7")
        ),
        "cpf_in_a_legal_basis": cannot_import(with_item(legal_basis_pt="CPF 123.456.789-09")),
        "statute_citation_with_numbers_accepted": not cannot_import(
            with_item(legal_basis_pt="LC 116/2003 art. 8º-A § 1º; Lei 8.906/1994 (Estatuto da OAB)")
        ),
    }
    record(
        "personal_identifiers_refused_at_import",
        "a pseudonym or a free text carrying an e-mail address, a registration number, a CPF "
        "or a telephone number, one at a time; and two files with none",
        "each is refused, in whichever free text it is; a plain pseudonym and a statute "
        "citation with numbers are taken",
        all(identity.values()),
        **identity,
    )
    reordered = copy.deepcopy(clean_a)
    reordered["items"] = sorted(reordered["items"], key=lambda item: item["review_id"])
    twin = copy.deepcopy(clean_b)
    twin["reviewer"]["pseudonym"] = " Fixture-A"
    named = copy.deepcopy(clean_a)
    named["items"][0]["notes_pt"] = "fulano@example.org"
    name = "every_response_is_in_kit_order_and_carries_no_identifier"
    scorer = {
        "clean_files_pass_the_check": check(report(clean_a, clean_b), name),
        "items_in_another_order": not check(report(reordered, clean_b), name),
        "one_pseudonym_in_another_case_for_both_slots": not check(report(clean_a, twin), name),
        "e_mail_in_a_note": not check(report(named, clean_b), name),
    }
    record(
        "scorer_holds_a_file_that_skipped_the_import_to_the_import_rules",
        "response files given to the scorer directly: out of kit order, both slots under one "
        "pseudonym written in another case, an e-mail address in a note",
        "the report is built, lists the problem under intake and its gate check fails",
        all(scorer.values()),
        **scorer,
    )
    key = pack.key_rows[0]
    first = pack.selected[0]
    printed = next(
        (m for m in rs._TASK_ID_SHAPED.findall(pack.items_jsonl)), None
    )  # a reference the booklet itself prints, if any

    def flagged(text: str) -> bool:
        data = copy.deepcopy(clean_a)
        data["items"][0]["notes_pt"] = f"ver {text}"
        return bool(rs.hidden_material_flags(data, pack))

    labels = {
        "family_name": flagged(key["family"]),
        "rule_id_in_lower_case": flagged(key["rules"][0].lower()),
        "difficulty_label": flagged(
            next(str(it.difficulty) for it in pack.selected if "_" in str(it.difficulty))
        ),
        "cluster_label_no_item_prints": flagged(
            next(
                it.cluster_id
                for it in pack.selected
                if "_" in it.cluster_id and it.cluster_id in rs.hidden_labels(pack)
            )
        ),
        "task_id_no_item_prints": flagged(key["task_id"]),
        "reference_the_booklet_prints_is_not_flagged": printed is None or not flagged(printed),
        "ordinary_note_is_not_flagged": not flagged(f"a data de referência é {first.as_of}"),
    }
    record(
        "reviewer_text_names_other_labels_of_the_key",
        "a note naming a family, a rule id in lower case, a difficulty label, a cluster "
        "label and a task id; then a reference the booklet prints and an ordinary note",
        "each label of the key is flagged; a quotation of the booklet and an ordinary note are not",
        all(labels.values()),
        **labels,
    )

    # --- order -----------------------------------------------------------------------------
    ids = sorted(row["review_id"] for row in pack.key_rows)
    items = {row["review_id"]: it for row, it in zip(pack.key_rows, pack.selected, strict=True)}
    audit_label = rp.audit_labels(pack.key_rows, items)
    registered = {slot: block["order"] for slot, block in pack.manifest["reviewers"].items()}
    seed = pack.manifest["sample"]["seed"]
    order_a, order_b = registered["A"], registered["B"]

    def flags(a: list[str], b: list[str]) -> list[str]:
        audit = audit_orders(seed, ids, {"A": a, "B": b}, audit_label)
        return [*audit["structure_problems"], *audit["flags"]]

    def with_prefix(k: int) -> list[str]:
        head = order_a[:k]
        return head + [rid for rid in order_b if rid not in set(head)]

    half = len(order_a) // 2
    prefix_flagged = {str(k): bool(flags(order_a, with_prefix(k))) for k in (5, 10, 20, 40)}
    orders = {
        "second_order_is_the_first_reversed": bool(flags(order_a, order_a[::-1])),
        "second_order_is_the_first_with_halves_swapped": bool(
            flags(order_a, order_a[half:] + order_a[:half])
        ),
        "order_grouped_by_year": any(
            "year" in f
            for f in flags(sorted(order_a, key=lambda rid: audit_label["year"][rid]), order_b)
        ),
        "order_grouped_by_cluster": any(
            "cluster" in f
            for f in flags(sorted(order_a, key=lambda rid: audit_label["cluster"][rid]), order_b)
        ),
        "order_with_an_item_twice": bool(flags([order_a[0], *order_a[:-1]], order_b)),
        "both_orders_share_their_first_40_items": prefix_flagged["40"],
    }
    record(
        "reviewer_order_manipulations",
        "orders derived from the registered ones: reversed, halves swapped, grouped by year "
        "or by cluster, one item twice, a shared opening of 40 items",
        "every one is flagged",
        all(orders.values()),
        **orders,
        shared_opening_flagged_by_length=prefix_flagged,
    )

    # --- resolution files ------------------------------------------------------------------
    a = scripted_response(pack, population, "A", shift={rnd[0]: ten})
    sheet = worksheet(a, clean_b)
    agreed = {"A": "gold_right", "B": "gold_right"}
    good = resolve(sheet, agreed)

    def refused(mutate: Callable[[dict], Any], decisions: str | None = None) -> bool:
        bad = copy.deepcopy(good)
        mutate(bad)
        texts = {"A.json": _text(a), "B.json": _text(clean_b)}
        return _refused(
            lambda: rs.build_report(pack, population, texts, _text(bad), decisions or _DECISIONS)
        )

    flag_sheet = worksheet(
        scripted_response(pack, population, "A", shift=dict.fromkeys(rnd, ten)), clean_b
    )
    flag_entry = next(
        (
            (i, name)
            for i, entry in enumerate(flag_sheet["items"])
            for name, value in entry["gold"].items()
            if isinstance(value, bool)
        ),
        None,
    )

    def flag_as_number() -> bool:
        if flag_entry is None:
            return True
        index, name = flag_entry
        shifted = scripted_response(pack, population, "A", shift=dict.fromkeys(rnd, ten))
        bad = resolve(flag_sheet, agreed)
        bad["items"][index]["gold"][name] = int(bad["items"][index]["gold"][name])
        return _refused(lambda: report(shifted, clean_b, bad))

    files = {
        "the_clean_resolution_is_taken": not refused(lambda d: None),
        "decision_number_only_mentioned_in_another_heading": refused(
            lambda d: d["items"][0].update(decision_ref="D998"),
            _DECISIONS + "\n## 2000-01-02 — D001: Entry that mentions D998\n",
        ),
        "adjudicator_named_by_e_mail": refused(lambda d: d.update(adjudicators=["x@example.org"])),
        "one_adjudicator_twice_in_another_case": refused(
            lambda d: d.update(adjudicators=["fixture-A", "Fixture-A "])
        ),
        "e_mail_in_a_rationale": refused(
            lambda d: d["items"][0].update(rationale_pt="perguntar a fulano@example.org")
        ),
        "gold_flag_on_the_worksheet_rewritten_as_a_number": flag_as_number(),
        "task_id_on_the_worksheet_edited": refused(lambda d: d["items"][0].update(task_id="x")),
        "response_hash_edited": refused(lambda d: d["response_sha256"].update(A="0" * 64)),
        "position_for_a_slot_that_does_not_exist": refused(
            lambda d: d["items"][0]["reviewer_positions"].update(C="gold_right")
        ),
        "position_that_is_not_a_verdict": refused(
            lambda d: d["items"][0]["reviewer_positions"].update(A="agree")
        ),
        "gold_wrong_without_a_field": refused(lambda d: d["items"][0].update(verdict="gold_wrong")),
        "gold_right_naming_a_wrong_field": refused(
            lambda d: d["items"][0].update(fields_wrong=[rp.PRIMARY_FIELD])
        ),
        "wrong_field_that_is_not_the_items": refused(
            lambda d: d["items"][0].update(verdict="gold_wrong", fields_wrong=["no_such_field"])
        ),
    }
    record(
        "inconsistent_resolution_files_are_refused",
        "one inconsistency at a time in a resolved worksheet",
        "the clean worksheet is taken and each inconsistent one is refused; none yields a report",
        all(files.values()),
        **files,
    )
    nobody = copy.deepcopy(resolve(sheet, agreed, "gold_wrong"))
    for entry in nobody["items"]:
        entry["fields_wrong"] = [rp.PRIMARY_FIELD]
    out = report(a, clean_b, nobody)
    record(
        "verdict_that_no_reviewer_holds",
        "the verdict says gold_wrong while both reviewers' own positions are gold_right",
        "the item is an error and is listed as a verdict no reviewer holds; it is not cleared",
        out["random_part"]["pooled"]["errors"] == 1
        and out["resolution"]["verdict_no_reviewer_holds"] == [rnd[0]],
        errors=out["random_part"]["pooled"]["errors"],
        listed=len(out["resolution"]["verdict_no_reviewer_holds"]),
    )
    both = {rnd[0]: ten}
    same_a = scripted_response(pack, population, "A", shift=both)
    same_b = scripted_response(pack, population, "B", shift=both)
    out = report(same_a, same_b, resolve(worksheet(same_a, same_b), agreed))
    record(
        "clearance_after_both_reviewers_gave_the_same_other_answer",
        "both reviewers answer alike and unlike the gold, then both say gold_right with the "
        "gold in view",
        "the item is cleared as registered, is listed for the reader, and the bound before "
        "resolution still counts it",
        out["random_part"]["pooled"]["errors"] == 0
        and out["random_part"]["pooled_before_resolution"]["errors"] == 1
        and out["resolution"][
            "cleared_where_every_reviewer_differed_from_gold_and_not_from_each_other"
        ]
        == [rnd[0]],
        errors=out["random_part"]["pooled"]["errors"],
        errors_before_resolution=out["random_part"]["pooled_before_resolution"]["errors"],
    )
    splits = {}
    for verdict in rs.VERDICTS:
        filled = resolve(sheet, {"A": "gold_wrong", "B": "gold_right"}, verdict)
        if verdict == "gold_wrong":
            for entry in filled["items"]:
                entry["fields_wrong"] = [rp.PRIMARY_FIELD]
        out = report(a, clean_b, filled)
        splits[verdict] = (
            out["random_part"]["pooled"]["errors"] == 1
            and out["resolution"]["reviewers_split_after_unblinding"] == [rnd[0]]
            and out["gate"]["not_gated"]["items_with_reviewers_split_after_unblinding"] == 1
        )
    record(
        "split_is_an_error_under_every_verdict",
        "reviewer A's position is gold_wrong and B's is gold_right, under each of the three "
        "verdicts",
        "an error each time, and the split is listed whatever the verdict says",
        all(splits.values()),
        **splits,
    )

    # --- archives --------------------------------------------------------------------------
    files_a = rp.render_kit(pack, "A")
    folder = rp.kit_folder("A")
    archive = rp.kit_archive(pack, "A")

    def rebuilt(mutate: Callable[[zipfile.ZipFile], Any], mode: str = "a") -> bytes:
        buffer = io.BytesIO(archive if mode == "a" else b"")
        with zipfile.ZipFile(buffer, mode) as handle:
            mutate(handle)
        return buffer.getvalue()

    def differs(data: bytes) -> bool:
        return bool(pk.archive_problems(files_a, folder, data))

    def same_files_other_date(handle: zipfile.ZipFile) -> None:
        for name in sorted(files_a):
            handle.writestr(
                zipfile.ZipInfo(f"{folder}/{name}", date_time=(2001, 1, 1, 0, 0, 0)), files_a[name]
            )

    def twice(handle: zipfile.ZipFile) -> None:
        info = zipfile.ZipInfo(f"{folder}/caderno.md", date_time=(1980, 1, 1, 0, 0, 0))
        handle.writestr(info, "x")

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"{folder}.zip"
        path.write_bytes(archive)
        as_file = rp.kit_problems(pack, "A", path) == []
        other_slot = bool(rp.kit_problems(pack, "B", path))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        stored_twice = rebuilt(twice)
    archives = {
        "archive_as_written_matches": not differs(archive) and as_file,
        "archive_read_as_the_other_slots": other_slot,
        "one_byte_appended": differs(archive + b"\x00"),
        "extra_file_added": differs(rebuilt(lambda h: h.writestr(f"{folder}/gabarito.md", "x"))),
        "file_outside_the_folder_added": differs(rebuilt(lambda h: h.writestr("../x", "x"))),
        "booklet_stored_a_second_time": differs(stored_twice),
        "same_files_under_another_date": differs(rebuilt(same_files_other_date, "w")),
        "not_an_archive": differs(b"not a zip"),
    }
    record(
        "kit_archive_checked_as_bytes",
        "the kit archive as written, then with a byte appended, a file added, a file outside "
        "the folder, the booklet stored twice, the same files under another date, and bytes "
        "that are no archive",
        "only the archive as written matches; a second copy of the booklet is not read as the kit",
        all(archives.values()),
        **archives,
    )

    # --- the bound -------------------------------------------------------------------------
    one_registered = upper_bound(1, n, rp.GATE_CONFIDENCE)
    one_at_ninety = upper_bound(1, n, Decimal("0.90"))
    finite_one = pack.manifest["finite_population_reading"]["by_errors"]["1"]
    out = report(scripted_response(pack, population, "A", shift={rnd[0]: ten}), clean_b)
    defective = resolve(sheet, {"A": "item_defective", "B": "item_defective"}, "item_defective")
    after = report(a, clean_b, defective)
    misuse = {
        "float_target_refused": _bound_refused(lambda: max_errors_allowed(n, 0.02)),  # type: ignore[arg-type]
        "float_bound_refused": _bound_refused(
            lambda: mixture_bound_is_conservative(0, n, 0.0149)  # type: ignore[arg-type]
        ),
        "float_confidence_refused": _bound_refused(lambda: upper_bound(0, n, 0.95)),  # type: ignore[arg-type]
        "not_a_number_confidence_refused": _bound_refused(
            lambda: upper_bound(0, n, Decimal("NaN"))
        ),
        "more_errors_than_items_refused": _bound_refused(lambda: upper_bound(n + 1, n)),
        "empty_sample_refused": _bound_refused(lambda: upper_bound(0, 0)),
        "gate_reads_the_registered_confidence": out["gate"]["confidence_one_sided"]
        == str(rp.GATE_CONFIDENCE)
        and out["random_part"]["pooled"]["confidence_one_sided"] == str(rp.GATE_CONFIDENCE),
        "one_error_closes_the_bound_check": not out["gate"]["checks"][
            "pooled_upper_bound_below_registered_value"
        ],
        "defective_item_stays_in_the_denominator": after["random_part"]["pooled"]["n"] == n
        and after["random_part"]["pooled"]["errors"] == 1,
        "coverage_part_has_no_bound": "upper_bound" not in out["coverage_part"],
        "per_family_bounds_are_labelled_not_the_gate": "by_family_note" in out["random_part"],
    }
    record(
        "error_bound_misuse",
        "calls and readings that would move the bound: a float where a Decimal is "
        "registered, an impossible count, one error read at a lower confidence, a defective "
        "item dropped from the sample",
        "each call is refused; the gate reads the registered confidence and sample size, and "
        "one error closes the bound check even though a lower confidence would not",
        all(misuse.values()),
        **misuse,
        upper_bound_one_error_registered_confidence=str(one_registered),
        upper_bound_one_error_at_0_90=str(one_at_ninety),
        lower_confidence_would_pass_one_error=one_at_ninety < rp.GATE_UPPER_BOUND_BELOW,
        finite_population_share_one_error_not_the_gate=finite_one["upper_share_of_population"],
    )


def _wave3_limits(
    pack: rp.ReviewPack,
    population: Sequence[TaskInstance],
    report: Callable[..., dict[str, Any]],
    worksheet: Callable[[dict, dict], dict[str, Any]],
    resolve: Callable[..., dict],
) -> list[dict[str, Any]]:
    """What the added controls found the workflow does not catch. Each is observed, not argued."""
    cov = [row["review_id"] for row in pack.key_rows if row["part"] == "coverage"]
    ten = Decimal("10.00")
    b = scripted_response(pack, population, "B", professional=True)
    a = scripted_response(pack, population, "A", shift={cov[0]: ten}, professional=True)
    sheet = worksheet(a, b)
    wrong = resolve(sheet, {"A": "gold_wrong", "B": "gold_wrong"}, "gold_wrong")
    for entry in wrong["items"]:
        entry["fields_wrong"] = [rp.PRIMARY_FIELD]
    owed = report(a, b, wrong)
    split = report(a, b, resolve(sheet, {"A": "gold_wrong", "B": "gold_right"}))
    named = scripted_response(pack, population, "A", professional=True)
    named["reviewer"]["pseudonym"] = "Fulano de Tal"
    with tempfile.TemporaryDirectory() as tmp:
        review_dir = Path(tmp) / "review"
        source = Path(tmp) / "respostas.json"
        source.write_text(_text(a), encoding="utf-8")
        target = rw.import_response(source, pack, review_dir)
        other = scripted_response(pack, population, "A", professional=True)
        target.write_text(_text(other), encoding="utf-8")
        (review_dir / rw.RECEIPT_NAME).write_text(
            rw.render_receipt(rw.import_receipt(review_dir, pack)), encoding="utf-8"
        )
        rewritten_unseen = rw.review_status(review_dir, pack)["problems"] == []
    printed = sorted(set(rs._TASK_ID_SHAPED.findall(pack.items_jsonl)))
    ids = sorted(row["review_id"] for row in pack.key_rows)
    items = {row["review_id"]: it for row, it in zip(pack.key_rows, pack.selected, strict=True)}
    registered = {slot: block["order"] for slot, block in pack.manifest["reviewers"].items()}
    head = registered["A"][:5]
    opening = head + [rid for rid in registered["B"] if rid not in set(head)]
    audit = audit_orders(
        pack.manifest["sample"]["seed"],
        ids,
        {"A": registered["A"], "B": opening},
        rp.audit_labels(pack.key_rows, items),
    )
    return [
        {
            "limit": "gate_passes_with_a_gold_fix_owed_in_the_coverage_part",
            "demonstration": (
                "two scripted files relabelled professional, in memory; reviewer A differs "
                "from gold on one coverage item and both then say gold_wrong"
            ),
            "observed": {
                "gate_passed": owed["gate"]["passed"],
                "gold_fixes_owed": owed["gate"]["not_gated"]["gold_fixes_owed"],
                "errors_in_the_coverage_part": owed["coverage_part"]["errors"],
            },
            "reading": (
                "The registered gate reads the random part and whether each open item has a "
                "verdict and an entry. A gold shown wrong in the coverage part does not "
                "close it; the report counts it under gate.not_gated. Whether that report "
                "may be called passed is the operator's to register."
            ),
        },
        {
            "limit": "gate_passes_with_a_split_in_the_coverage_part",
            "demonstration": (
                "the same two files; on the coverage item reviewer A's position is "
                "gold_wrong and B's is gold_right"
            ),
            "observed": {
                "gate_passed": split["gate"]["passed"],
                "items_with_reviewers_split_after_unblinding": split["gate"]["not_gated"][
                    "items_with_reviewers_split_after_unblinding"
                ],
                "errors_in_the_coverage_part": split["coverage_part"]["errors"],
            },
            "reading": (
                "A split costs an error where the item is, and the coverage part has no "
                "bound, so a split there costs the gate nothing."
            ),
        },
        {
            "limit": "a_name_written_as_a_pseudonym_is_not_detected",
            "demonstration": "a response whose pseudonym is a first name and two surnames",
            "observed": {
                "import_refused": bool(rw.import_problems(_text(named).encode("utf-8"), pack)[1])
            },
            "reading": (
                "The screen knows the shape of an address, a registration and a long number. "
                "It cannot tell a name from a nickname; the operator reads the pseudonym "
                "before the file is committed."
            ),
        },
        {
            "limit": "response_and_receipt_rewritten_together_before_the_worksheet",
            "demonstration": (
                "an imported response replaced by another valid file in a temporary "
                "directory and the receipt rebuilt from it"
            ),
            "observed": {"review_status_reports_no_problem": rewritten_unseen},
            "reading": (
                "The receipt is a function of the response files, so it follows them. "
                "Before the worksheet names the response hashes, only the commit that "
                "added the response fixes it."
            ),
        },
        {
            "limit": "items_print_a_reference_that_tells_trajectory_items_apart",
            "demonstration": "task-id-shaped references in the item text every reviewer is sent",
            "observed": {"distinct_references_printed": len(printed)},
            "reading": (
                "A reviewer can tell these items belong to a trajectory, and a note that "
                "quotes such a reference is not flagged. The prompt is shown as a model "
                "sees it; changing it is a prompt change (ISSUES.md issues 19 and 26)."
            ),
        },
        {
            "limit": "a_short_shared_opening_is_below_the_order_audit",
            "demonstration": "reviewer B's order rewritten to open with reviewer A's first 5 items",
            "observed": {"flagged": bool([*audit["structure_problems"], *audit["flags"]])},
            "reading": (
                "The audit compares whole orders with reference permutations. The control "
                "reviewer_order_manipulations gives the opening lengths tried and which "
                "were flagged."
            ),
        },
    ]


def render(result: dict[str, Any]) -> str:
    return json.dumps(result, indent=2, ensure_ascii=False) + "\n"
