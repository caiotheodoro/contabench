"""Negative controls added after D065 (DECISIONS.md D072): identity, order, resolution, archives, bound.

No reviewer has answered. Every response here is written by `review_dry_run.scripted_response`
in memory or in a temporary directory. Nothing in this file is evidence about the gold. The
dry run itself is run once, by `tests/test_review_hardening.py`, which holds the committed
`data/manifests/review_dry_run.json` to a fresh run; this file reads the committed record and
tests the rules behind it directly.
"""

from __future__ import annotations

import copy
import dataclasses
import io
import json
import re
import warnings
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest

from contabench.validators import error_bound as eb
from contabench.validators import review_dry_run as dr
from contabench.validators import review_pack as rp
from contabench.validators import review_packaging as pk
from contabench.validators import review_randomization as rr
from contabench.validators import review_score as rs
from contabench.validators import review_workflow as rw

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = "## 2000-01-01 — D000: Entry of the scripted tests\n"
GATE_CHECK = "every_response_is_in_kit_order_and_carries_no_identifier"

NEW_CONTROLS = (
    "personal_identifiers_refused_at_import",
    "scorer_holds_a_file_that_skipped_the_import_to_the_import_rules",
    "reviewer_text_names_other_labels_of_the_key",
    "reviewer_order_manipulations",
    "inconsistent_resolution_files_are_refused",
    "verdict_that_no_reviewer_holds",
    "clearance_after_both_reviewers_gave_the_same_other_answer",
    "split_is_an_error_under_every_verdict",
    "kit_archive_checked_as_bytes",
    "error_bound_misuse",
)
NEW_LIMITS = (
    "gate_passes_with_a_gold_fix_owed_in_the_coverage_part",
    "gate_passes_with_a_split_in_the_coverage_part",
    "a_name_written_as_a_pseudonym_is_not_detected",
    "response_and_receipt_rewritten_together_before_the_worksheet",
    "items_print_a_reference_that_tells_trajectory_items_apart",
    "a_short_shared_opening_is_below_the_order_audit",
)


@pytest.fixture(scope="module")
def population():
    return rp.population_items()


@pytest.fixture(scope="module")
def pack(population):
    return rp.build_review_pack(population)


@pytest.fixture(scope="module")
def committed():
    return json.loads(dr.DRY_RUN_PATH.read_text(encoding="utf-8"))


def _text(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _report(pack, population, a, b, sheet=None, decisions=DECISIONS):
    texts = {"A.json": _text(a), "B.json": _text(b)}
    return rs.build_report(pack, population, texts, _text(sheet) if sheet else None, decisions)


def _worksheet(pack, population, a, b):
    hashes = {"A": rs.sha256_text(_text(a)), "B": rs.sha256_text(_text(b))}
    return rs.adjudication_template(pack, population, {"A": a, "B": b}, hashes)


def _resolve(sheet, positions, verdict="gold_right"):
    filled = copy.deepcopy(sheet)
    filled["adjudicators"] = ["fixture-A", "fixture-B"]
    for entry in filled["items"]:
        entry.update(
            verdict=verdict,
            reviewer_positions=dict(positions),
            rationale_pt="fixture",
            legal_basis_pt="fixture",
            decision_ref="D000",
            fields_wrong=[rp.PRIMARY_FIELD] if verdict == "gold_wrong" else [],
        )
    return filled


def _random_ids(pack):
    return [row["review_id"] for row in pack.key_rows if row["part"] == "random"]


# --- the committed record ------------------------------------------------------------------


def test_committed_dry_run_carries_the_added_controls_and_limits(committed) -> None:
    controls = {c["control"]: c for c in committed["controls"]}
    assert set(NEW_CONTROLS) <= set(controls)
    assert all(controls[name]["held"] is True for name in NEW_CONTROLS)
    assert committed["n_controls"] == len(committed["controls"]) == committed["n_held"]
    limits = {entry["limit"]: entry for entry in committed["limits_demonstrated"]}
    assert set(NEW_LIMITS) <= set(limits)
    assert committed["evidence_status"] == "scripted_negative_controls_not_a_review"
    # a limit is a thing the workflow was seen not to catch; none is recorded as caught
    assert limits["a_name_written_as_a_pseudonym_is_not_detected"]["observed"] == {
        "import_refused": False
    }
    assert limits["a_short_shared_opening_is_below_the_order_audit"]["observed"] == {
        "flagged": False
    }
    for name in NEW_LIMITS[:2]:
        assert limits[name]["observed"]["gate_passed"] is True
        assert limits[name]["observed"]["errors_in_the_coverage_part"] >= 1


def test_no_added_control_holds_by_a_missing_case(pack, population) -> None:
    """The dry run lets two controls pass when the pack has nothing to plant them on."""
    assert rs._TASK_ID_SHAPED.search(pack.items_jsonl) is not None
    truth = {it.task_id: it.ground_truth for it in population}
    assert any(
        isinstance(value, bool)
        for row in pack.key_rows
        if row["part"] == "random"
        for value in truth[row["task_id"]].values()
    )


# --- identity ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "identifies"),
    [
        ("revisor-1", False),
        ("Revisor 2", False),
        ("coruja azul", False),
        ("fulano@example.org", True),
        ("fulano＠example.org", True),  # full-width at sign
        ("123.456.789-09", True),
        ("１２３４５６７８９０９", True),  # full-width digits
        ("(11) 91234-5678", True),
        ("CRC-SP 1SP1234", True),
        ("oab 12", True),
        ("Fulano de Tal", False),  # a name is not detected; recorded as a limit
    ],
)
def test_pseudonym_screen(value: str, identifies: bool) -> None:
    assert rs.pseudonym_identifies(value) is identifies


def test_pseudonyms_are_compared_without_case_width_or_spacing() -> None:
    assert rs.pseudonym_key("Fixture-A") == rs.pseudonym_key("  fixture-a ")
    assert rs.pseudonym_key("ＡＢ  c") == rs.pseudonym_key("ab c")
    assert rs.pseudonym_key("fixture-A") != rs.pseudonym_key("fixture-B")


@pytest.mark.parametrize(
    ("text", "flagged"),
    [
        ("perguntar a fulano@example.org", True),
        ("Fulano, CRC-SP 1SP123456/O-7", True),
        ("CRC 1SP123456/O-7", True),
        ("CRC-SP 123456/O-7", True),
        ("OAB/SP 123.456", True),
        ("CPF 123.456.789-09", True),
        ("LC 116/2003 art. 8º-A § 1º; Lei 8.906/1994 (Estatuto da OAB)", False),
        ("OAB, Lei 8.906/1994", False),
        ("Res. CFC 1.330/2011 do CRC", False),
        ("IN RFB 2.121/2022; Lei 10.637/2002, art. 3º", False),
        ("base de cálculo 1.234.567,89", False),
    ],
)
def test_identifier_screen_of_free_text(text: str, flagged: bool) -> None:
    assert bool(rs.identifier_flags([("x", text)])) is flagged


def test_import_refuses_an_identifier_in_every_free_text(pack, population) -> None:
    clean = dr.scripted_response(pack, population, "A", professional=True)
    assert rw.import_problems(_text(clean).encode(), pack)[1] == []
    address = "fulano@example.org"
    planted = []
    for key in ("legal_basis_pt", "notes_pt"):
        data = copy.deepcopy(clean)
        data["items"][-1][key] = address
        planted.append(data)
    data = copy.deepcopy(clean)
    data["items"][3]["objection"] = {"kind": "prompt_ambiguous", "text_pt": address}
    planted.append(data)
    for index in range(len(clean["conventions"])):
        data = copy.deepcopy(clean)
        data["conventions"][index]["basis_pt"] = address
        planted.append(data)
    data = copy.deepcopy(clean)
    data["reviewer"]["pseudonym"] = address
    planted.append(data)
    assert len(planted) == 4 + len(clean["conventions"])
    for data in planted:
        assert rw.import_problems(_text(data).encode(), pack)[1], data["reviewer"]


def test_import_refuses_one_pseudonym_for_two_slots_in_another_case(
    pack, population, tmp_path
) -> None:
    review_dir = tmp_path / "review"
    source = tmp_path / "respostas.json"
    source.write_text(_text(dr.scripted_response(pack, population, "A", professional=True)))
    rw.import_response(source, pack, review_dir)
    twin = dr.scripted_response(pack, population, "B", professional=True)
    twin["reviewer"]["pseudonym"] = "Fixture-A "
    source.write_text(_text(twin), encoding="utf-8")
    with pytest.raises(rs.ReviewInputError, match="same pseudonym"):
        rw.import_response(source, pack, review_dir)
    assert not (review_dir / "responses" / "B.json").exists()


def test_scorer_reads_the_import_rules_again_and_closes_the_gate(pack, population) -> None:
    a = dr.scripted_response(pack, population, "A", professional=True)
    b = dr.scripted_response(pack, population, "B", professional=True)
    clean = _report(pack, population, a, b)
    assert clean["gate"]["checks"][GATE_CHECK] is True and clean["gate"]["passed"] is True
    assert clean["intake"]["problems"] == {"A": [], "B": []}

    reordered = copy.deepcopy(a)
    reordered["items"] = reordered["items"][::-1]
    twin = copy.deepcopy(b)
    twin["reviewer"]["pseudonym"] = "FIXTURE-A"
    named = copy.deepcopy(a)
    named["items"][0]["notes_pt"] = "CRC-SP 123456/O-7"
    for left, right, slot in ((reordered, b, "A"), (a, twin, None), (named, b, "A")):
        out = _report(pack, population, left, right)
        assert out["gate"]["checks"][GATE_CHECK] is False and out["gate"]["passed"] is False
        if slot is None:
            assert out["intake"]["pseudonyms_differ"] is False
        else:
            assert out["intake"]["problems"][slot] and out["intake"]["pseudonyms_differ"]
        # the count is not touched: the files still copy the gold
        assert out["random_part"]["pooled"] == clean["random_part"]["pooled"]


# --- labels of the key ---------------------------------------------------------------------


def test_hidden_labels_are_not_in_any_kit_and_each_is_flagged(pack, population) -> None:
    labels = rs.hidden_labels(pack)
    families = {row["family"] for row in pack.key_rows if "_" in row["family"]}
    rules = {rule for row in pack.key_rows for rule in row["rules"]}
    assert families and families <= labels
    assert rules - labels == {r for r in rules if "_" not in r or rs._names(r, pack.items_jsonl)}
    for slot in pack.manifest["reviewers"]:
        for name, text in rp.render_kit(pack, slot).items():
            assert not [label for label in labels if rs._names(label, text)], name
    clean = dr.scripted_response(pack, population, "A")
    assert rs.hidden_material_flags(clean, pack) == []
    for label in sorted(labels):
        data = copy.deepcopy(clean)
        data["items"][0]["notes_pt"] = f"isto é {label.upper()}, creio"
        assert rs.hidden_material_flags(data, pack), label


def test_a_quotation_of_the_booklet_is_not_flagged_and_an_unprinted_task_id_is(
    pack, population
) -> None:
    clean = dr.scripted_response(pack, population, "A")
    printed = rs._TASK_ID_SHAPED.search(pack.items_jsonl).group(0)
    quoted = copy.deepcopy(clean)
    quoted["items"][0]["notes_pt"] = f"o documento {printed} não traz a data"
    assert rs.hidden_material_flags(quoted, pack) == []
    unprinted = next(
        row["task_id"] for row in pack.key_rows if row["task_id"] not in pack.items_jsonl
    )
    named = copy.deepcopy(clean)
    named["items"][0]["notes_pt"] = f"ver {unprinted}"
    assert rs.hidden_material_flags(named, pack)
    frozen = copy.deepcopy(clean)
    frozen["items"][0]["notes_pt"] = "como em test_frozen"
    assert rs.hidden_material_flags(frozen, pack)
    out = _report(pack, population, named, dr.scripted_response(pack, population, "B"))
    assert out["gate"]["checks"]["no_reviewer_text_names_material_outside_the_kit"] is False


# --- orders --------------------------------------------------------------------------------


def test_orders_derived_from_a_registered_one_are_flagged(pack) -> None:
    ids = sorted(row["review_id"] for row in pack.key_rows)
    items = {row["review_id"]: it for row, it in zip(pack.key_rows, pack.selected, strict=True)}
    labels = rp.audit_labels(pack.key_rows, items)
    seed = pack.manifest["sample"]["seed"]
    order_a = pack.manifest["reviewers"]["A"]["order"]
    order_b = pack.manifest["reviewers"]["B"]["order"]

    def flags(a, b):
        audit = rr.audit_orders(seed, ids, {"A": a, "B": b}, labels)
        return [*audit["structure_problems"], *audit["flags"]]

    assert flags(order_a, order_b) == []
    assert flags(order_a, order_a[::-1])
    assert flags(order_a, order_a)
    assert flags(order_a[1:], order_b)  # an item left out
    assert flags([order_a[0], *order_a[:-1]], order_b)  # an item twice


def test_shared_opening_record_states_which_lengths_the_audit_misses(committed) -> None:
    control = next(
        c for c in committed["controls"] if c["control"] == "reviewer_order_manipulations"
    )
    by_length = control["observed"]["shared_opening_flagged_by_length"]
    assert by_length["40"] is True
    missed = [length for length, flagged in by_length.items() if not flagged]
    limit = next(
        entry
        for entry in committed["limits_demonstrated"]
        if entry["limit"] == "a_short_shared_opening_is_below_the_order_audit"
    )
    # the limit is stated exactly when the control shows a length that is missed
    assert missed and limit["observed"]["flagged"] is False


# --- resolution ----------------------------------------------------------------------------


def test_worksheet_comparison_does_not_let_a_number_stand_for_a_flag() -> None:
    assert rs._same_json({"a": [True, "1.00", None]}, {"a": [True, "1.00", None]})
    assert not rs._same_json(True, 1)
    assert not rs._same_json(1, 1.0)
    assert not rs._same_json({"a": False}, {"a": 0})
    assert not rs._same_json([1, 2], [1, 2, 3])
    assert not rs._same_json({"a": 1}, {"b": 1})
    assert not rs._same_json("0", 0)


def test_decision_reference_must_be_an_entrys_own_heading(pack, population) -> None:
    rnd = _random_ids(pack)
    a = dr.scripted_response(pack, population, "A", shift={rnd[0]: Decimal("10.00")})
    b = dr.scripted_response(pack, population, "B")
    good = _resolve(_worksheet(pack, population, a, b), {"A": "gold_right", "B": "gold_right"})
    assert _report(pack, population, a, b, good)["random_part"]["pooled"]["errors"] == 0
    for decisions in (
        "## 2000-01-01 — D001: An entry that mentions D000 in its title\n",
        "## D000\n",
        "text\n## 2000-01-01 — D0000: Another number\n",
        "- **Decision:** see D000.\n",
    ):
        with pytest.raises(rs.ReviewInputError):
            _report(pack, population, a, b, good, decisions)


def test_every_real_decision_heading_has_the_shape_the_scorer_reads() -> None:
    text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    assert headings
    for line in headings:
        assert re.match(r"^## \d{4}-\d{2}-\d{2} — D\d{3}:", line), line


def test_resolution_file_carries_no_identifier_and_no_repeated_adjudicator(
    pack, population
) -> None:
    rnd = _random_ids(pack)
    a = dr.scripted_response(pack, population, "A", shift={rnd[0]: Decimal("10.00")})
    b = dr.scripted_response(pack, population, "B")
    good = _resolve(_worksheet(pack, population, a, b), {"A": "gold_right", "B": "gold_right"})

    def refused(mutate) -> bool:
        bad = copy.deepcopy(good)
        mutate(bad)
        try:
            _report(pack, population, a, b, bad)
        except rs.ReviewInputError:
            return True
        return False

    assert not refused(lambda d: None)
    assert refused(lambda d: d.update(adjudicators=["fulano@example.org", "fixture-B"]))
    assert refused(lambda d: d.update(adjudicators=["fixture-A", " FIXTURE-A"]))
    assert refused(lambda d: d.update(adjudicators=["CRC-SP 123456", "fixture-B"]))
    assert refused(lambda d: d["items"][0].update(rationale_pt="OAB/SP 123.456 decidiu"))
    assert refused(lambda d: d["items"][0].update(legal_basis_pt="CPF 123.456.789-09"))
    assert not refused(
        lambda d: d["items"][0].update(legal_basis_pt="LC 214/2025 art. 12 § 2º; Lei 8.906/1994")
    )


def test_a_split_costs_an_error_whatever_the_verdict_and_is_listed(pack, population) -> None:
    rnd = _random_ids(pack)
    a = dr.scripted_response(pack, population, "A", shift={rnd[0]: Decimal("10.00")})
    b = dr.scripted_response(pack, population, "B")
    sheet = _worksheet(pack, population, a, b)
    for verdict in rs.VERDICTS:
        for positions in (
            {"A": "gold_wrong", "B": "gold_right"},
            {"A": "gold_right", "B": "item_defective"},
        ):
            out = _report(pack, population, a, b, _resolve(sheet, positions, verdict))
            assert out["random_part"]["pooled"]["errors"] == 1, (verdict, positions)
            assert out["resolution"]["reviewers_split_after_unblinding"] == [rnd[0]]
            assert out["gate"]["not_gated"]["items_with_reviewers_split_after_unblinding"] == 1
            assert out["gate"]["passed"] is False
    unanimous = _report(
        pack, population, a, b, _resolve(sheet, {"A": "gold_right", "B": "gold_right"})
    )
    assert unanimous["resolution"]["reviewers_split_after_unblinding"] == []
    assert unanimous["random_part"]["pooled"]["errors"] == 0
    assert unanimous["random_part"]["pooled_before_resolution"]["errors"] == 1


def test_a_verdict_no_reviewer_holds_is_listed_and_never_clears(pack, population) -> None:
    rnd = _random_ids(pack)
    a = dr.scripted_response(pack, population, "A", shift={rnd[0]: Decimal("10.00")})
    b = dr.scripted_response(pack, population, "B")
    sheet = _worksheet(pack, population, a, b)
    out = _report(
        pack,
        population,
        a,
        b,
        _resolve(sheet, {"A": "gold_wrong", "B": "gold_wrong"}, "gold_right"),
    )
    assert out["resolution"]["verdict_no_reviewer_holds"] == [rnd[0]]
    assert out["random_part"]["pooled"]["errors"] == 1


def test_the_readings_beside_the_gate_do_not_enter_it(pack, population) -> None:
    """`not_gated` and `resolution` are reported; `passed` is a function of `checks` alone."""
    cov = [row["review_id"] for row in pack.key_rows if row["part"] == "coverage"]
    a = dr.scripted_response(
        pack, population, "A", shift={cov[0]: Decimal("10.00")}, professional=True
    )
    b = dr.scripted_response(pack, population, "B", professional=True)
    sheet = _worksheet(pack, population, a, b)
    out = _report(
        pack,
        population,
        a,
        b,
        _resolve(sheet, {"A": "gold_wrong", "B": "gold_wrong"}, "gold_wrong"),
    )
    assert out["gate"]["passed"] is all(out["gate"]["checks"].values())
    assert out["gate"]["not_gated"]["gold_fixes_owed"] == 1 == len(out["gold_fixes_owed"])
    assert out["gate"]["not_gated"]["errors_in_the_coverage_part"] == 1
    assert "ISSUES.md issue 1" in out["gate"]["not_gated"]["note"]
    assert "upper_bound" not in out["coverage_part"]
    assert "Not the gate" in out["random_part"]["by_family_note"]


# --- archives ------------------------------------------------------------------------------


def test_kit_archive_is_compared_as_bytes(pack, tmp_path) -> None:
    files = rp.render_kit(pack, "A")
    folder = rp.kit_folder("A")
    archive = rp.kit_archive(pack, "A")
    assert pk.archive_problems(files, folder, archive) == []
    path = tmp_path / f"{folder}.zip"
    path.write_bytes(archive)
    assert rp.kit_problems(pack, "A", path) == []
    assert rp.kit_problems(pack, "B", path)

    def rebuilt(mutate, mode="a") -> bytes:
        buffer = io.BytesIO(archive if mode == "a" else b"")
        with zipfile.ZipFile(buffer, mode) as handle:
            mutate(handle)
        return buffer.getvalue()

    def same_files(handle, date=(1980, 1, 1, 0, 0, 0), compress=zipfile.ZIP_STORED) -> None:
        for name in sorted(files):
            info = zipfile.ZipInfo(f"{folder}/{name}", date_time=date)
            info.compress_type = compress
            handle.writestr(info, files[name])

    def commented(handle) -> None:
        same_files(handle)
        handle.comment = b"gabarito em anexo"

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        twice = rebuilt(
            lambda h: h.writestr(
                zipfile.ZipInfo(f"{folder}/caderno.md", date_time=(1980, 1, 1, 0, 0, 0)), "x"
            )
        )
    cases = {
        "byte appended": archive + b"\x00",
        "truncated": archive[:-1],
        "file added": rebuilt(lambda h: h.writestr(f"{folder}/gabarito.md", "x")),
        "file outside the folder": rebuilt(lambda h: h.writestr("../x", "x")),
        "booklet twice": twice,
        "another date": rebuilt(lambda h: same_files(h, date=(2001, 1, 1, 0, 0, 0)), "w"),
        "deflated": rebuilt(lambda h: same_files(h, compress=zipfile.ZIP_DEFLATED), "w"),
        "comment": rebuilt(commented, "w"),
        "not an archive": b"not a zip",
        "empty": b"",
    }
    for name, data in cases.items():
        problems = pk.archive_problems(files, folder, data)
        assert problems and all(isinstance(p, str) and p for p in problems), name
    assert any("more than once" in p for p in pk.archive_problems(files, folder, twice))
    with pytest.raises(ValueError, match="repeated"):
        pk.read_zip(twice)
    # a second copy read last-wins would have shown another booklet under the kit's name
    assert pk.read_zip(archive) == files


def test_checksum_list_of_a_kit_covers_every_file_and_tampering_shows(pack, tmp_path) -> None:
    kit = tmp_path / "kit"
    rp.write_kit(pack, "A", kit)
    assert rp.kit_problems(pack, "A", kit) == []
    listed = {
        line.split("  ", 1)[1]
        for line in (kit / pk.SUMS_NAME).read_text(encoding="utf-8").splitlines()
    }
    on_disk = {p.name for p in kit.iterdir()}
    assert listed == on_disk - {pk.SUMS_NAME}
    booklet = kit / "caderno.md"
    booklet.write_bytes(booklet.read_bytes() + b"\n")
    assert rp.kit_problems(pack, "A", kit)
    (kit / "gabarito.md").write_text("x", encoding="utf-8")
    assert any("gabarito.md" in p for p in rp.kit_problems(pack, "A", kit))


# --- the bound -----------------------------------------------------------------------------


def test_bound_functions_refuse_what_is_not_the_registered_arithmetic() -> None:
    bad_rates = (0.02, "0.02", 2, Decimal("0"), Decimal("1.5"), Decimal("NaN"), Decimal("Infinity"))
    for value in bad_rates:
        with pytest.raises(eb.BoundInputError):
            eb.max_errors_allowed(149, value)  # type: ignore[arg-type]
        with pytest.raises(eb.BoundInputError):
            eb.min_sample_size(value)  # type: ignore[arg-type]
        with pytest.raises(eb.BoundInputError):
            eb.mixture_bound_is_conservative(0, 149, value)  # type: ignore[arg-type]
    for confidence in (0.95, "0.95", 1, Decimal("0"), Decimal("1"), Decimal("NaN"), Decimal("95")):
        with pytest.raises(eb.BoundInputError):
            eb.upper_bound(0, 149, confidence)  # type: ignore[arg-type]
    for errors, n in ((-1, 10), (11, 10), (0, 0), (True, 10), (1.0, 10), (0, 10.0)):
        with pytest.raises(eb.BoundInputError):
            eb.upper_bound(errors, n)  # type: ignore[arg-type]
    assert eb.max_errors_allowed(10, Decimal("1")) is not None  # the closed end is a value


def test_the_gate_reads_the_registered_confidence_sample_and_value(pack, population) -> None:
    n = pack.manifest["sample"]["n_random"]
    rnd = _random_ids(pack)
    assert len(rnd) == n
    a = dr.scripted_response(pack, population, "A", shift={rnd[0]: Decimal("10.00")})
    b = dr.scripted_response(pack, population, "B")
    out = _report(pack, population, a, b)
    pooled = out["random_part"]["pooled"]
    assert (pooled["n"], pooled["errors"]) == (n, 1)
    assert pooled["confidence_one_sided"] == str(rp.GATE_CONFIDENCE)
    assert Decimal(pooled["upper_bound"]) == eb.upper_bound(1, n, rp.GATE_CONFIDENCE)
    assert out["gate"]["checks"]["pooled_upper_bound_below_registered_value"] is (
        eb.upper_bound(1, n, rp.GATE_CONFIDENCE) < rp.GATE_UPPER_BOUND_BELOW
    )
    # an item called defective is counted, not dropped from the sample
    sheet = _worksheet(pack, population, a, b)
    defective = _resolve(sheet, {"A": "item_defective", "B": "item_defective"}, "item_defective")
    after = _report(pack, population, a, b, defective)["random_part"]["pooled"]
    assert (after["n"], after["errors"]) == (n, 1)


def test_the_bound_has_no_other_sample_size_than_the_registered_one(pack, population) -> None:
    manifest = copy.deepcopy(pack.manifest)
    manifest["sample"]["n_random"] += 1
    other = dataclasses.replace(pack, manifest=manifest)
    a = dr.scripted_response(pack, population, "A")
    b = dr.scripted_response(pack, population, "B")
    with pytest.raises((rs.ReviewInputError, rp.ReviewPackError)):
        _report(other, population, a, b)


def test_the_error_bound_control_records_the_reading_it_refuses(committed, pack) -> None:
    control = next(c for c in committed["controls"] if c["control"] == "error_bound_misuse")
    n = pack.manifest["sample"]["n_random"]
    observed = control["observed"]
    assert Decimal(observed["upper_bound_one_error_registered_confidence"]) == eb.upper_bound(
        1, n, rp.GATE_CONFIDENCE
    )
    assert Decimal(observed["upper_bound_one_error_at_0_90"]) == eb.upper_bound(
        1, n, Decimal("0.90")
    )
    assert observed["one_error_closes_the_bound_check"] is True


# --- documents -----------------------------------------------------------------------------


def test_protocol_contract_and_issue_name_the_added_rules() -> None:
    protocol = (ROOT / "docs" / "REVIEW_PROTOCOL.md").read_text(encoding="utf-8")
    contracts = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    issues = (ROOT / "ISSUES.md").read_text(encoding="utf-8")
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert "D072" in contracts and re.search(r"^## \d{4}-\d{2}-\d{2} — D072:", decisions, re.M)
    for word in ("not_gated", "intake", "verdict_no_reviewer_holds", GATE_CHECK):
        assert word in protocol, word
    assert "tests/test_review_negative_controls.py" in protocol
    assert "not_gated" in issues
