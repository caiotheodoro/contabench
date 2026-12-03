"""The H4 signoff packet and the gate on the signature (DECISIONS.md D099, ISSUES.md issue 18).

Scripted answers only; no model is called and no `test_frozen` item is built. The signed
records below are built in a temporary copy of six files; the tree's record is unsigned and
its key file enrolls no key. The key that signs here is derived from a sentence in this file
(DECISIONS.md D109): it is a fixture, anybody can sign with it, and the anchor does not list it.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import freeze_tools as ft  # noqa: E402
import h4_attestation as att  # noqa: E402
import h4_sensitivity as h4s  # noqa: E402
import h4_signoff as sg  # noqa: E402

from contabench.analysis.selective import ANSWERED, SelectiveRow  # noqa: E402
from contabench.calibration.calibrator import CalibratedChowPolicy  # noqa: E402

FILES = (
    sg.RECORD_REL,
    sg.MATRIX_REL,
    sg.PACKET_REL,
    sg.PREREG_REL,
    sg.DECISIONS_REL,
    sg.KEY_REL,
)
FIXTURE_SEED = hashlib.sha256(b"tests/test_h4_signoff.py: the operator of a fixture").digest()
FIXTURE_KEY = att.PublicKey(att.ed25519_public(FIXTURE_SEED))
KEY_ENTRY_ID = "D996"
PACKET = json.loads((ROOT / sg.PACKET_REL).read_text(encoding="utf-8"))
MATRIX = json.loads((ROOT / sg.MATRIX_REL).read_text(encoding="utf-8"))
CONTROL_SENTENCE = (
    "A control whose stated confidence is uniform whatever the answer can support H4 under "
    "this reading; that is a stated limit."
)
ENTRY_ID = "D999"
ENTRY_DATE = "2030-01-01"


# --- the packet is what the tree produces, and it chooses nothing ---------------------------


@pytest.fixture(scope="module")
def built() -> dict[str, Any]:
    return sg.build()


def test_committed_packet_and_document_are_what_the_tree_produces(built: dict[str, Any]) -> None:
    assert (ROOT / sg.PACKET_REL).read_text(encoding="utf-8") == sg.render_packet(built), (
        "run make h4-signoff-packet"
    )
    doc = (ROOT / sg.DOC_REL).read_text(encoding="utf-8")
    assert sg.render_doc(doc, built) == doc, "run make h4-signoff-packet"


def test_packet_is_bound_to_the_committed_matrix_and_to_h4s_block() -> None:
    bound = PACKET["bound_to"]
    assert bound["matrix_sha256"] == sg.sha256_text((ROOT / sg.MATRIX_REL).read_text("utf-8"))
    block = sg.prereg_h4_block((ROOT / sg.PREREG_REL).read_text(encoding="utf-8"))
    assert bound["pre_registration_h4_sha256"] == sg.sha256_text(block)
    assert bound["draft_levels"] == h4s.DRAFT
    assert bound["draft_cell_equals_h4_reading_in_every_scenario"] is True
    assert all(bound["draft_wording_present_in_pre_registration"].values())


def test_packet_says_it_is_scripted_and_makes_no_choice() -> None:
    assert PACKET["every_row_is_mock"] is True
    assert PACKET["model_figures_exist"] is False
    rec = PACKET["recommendation"]
    assert rec["operator_choice_made"] is False
    assert rec["a_full_cell_is_recommended"] is False
    record = json.loads((ROOT / sg.RECORD_REL).read_text(encoding="utf-8"))
    assert record == sg.unsigned_record()


def test_every_cell_of_the_packet_is_the_matrixs() -> None:
    for name, scenario in MATRIX["scenarios"].items():
        cells = PACKET["scenarios"][name]["h4_supported_by_cell"]
        assert len(cells) == MATRIX["n_cells"]
        for cell in scenario["cells"]:
            assert cells[sg._cell_id(cell["choice"])] is cell["h4_supported"]
        draws = PACKET["scenarios"][name]["draws"]
        assert draws["n_draws"] == sg.N_DRAWS
        assert all(0 <= n <= sg.N_DRAWS for n in draws["draws_h4_supported_by_cell"].values())
        # Draw 0 is the committed matrix's stream, so a cell supported there is counted.
        for cell in scenario["cells"]:
            if cell["h4_supported"]:
                assert draws["draws_h4_supported_by_cell"][sg._cell_id(cell["choice"])] >= 1


# --- a conservative level is named only where the reading forces the order ------------------


def test_a_conservative_level_is_named_only_where_the_enumeration_orders_the_levels() -> None:
    for axis, rec in PACKET["recommendation"]["axes"].items():
        forced = PACKET["axes"][axis]["on_enumerated_outcomes"][
            "levels_never_supported_where_another_refuses"
        ]
        if rec["conservative_level"] is None:
            assert forced == [] and rec["basis"] == "none"
        else:
            assert forced == [rec["conservative_level"]] and rec["basis"] == "enumeration"


def test_enumeration_orders_scope_and_inclusion_and_not_the_other_two() -> None:
    # With two models `every` and `majority` are one rule, so the committed three are read;
    # the two-model enumeration is recomputed here and must not contradict them.
    never = {
        axis: a["on_enumerated_outcomes"]["levels_never_supported_where_another_refuses"]
        for axis, a in PACKET["axes"].items()
    }
    assert never == {
        "zero_shot_rule": [],
        "recalibrated_scope": ["every"],
        "nev_inclusion": ["high_end"],
        "reference_endpoint": [],
    }
    small = sg.enumerated_order(max_models=2)["axes"]
    for axis, levels in never.items():
        assert set(levels) <= set(small[axis]["levels_never_supported_where_another_refuses"])
    assert small["zero_shot_rule"]["levels_never_supported_where_another_refuses"] == []
    assert small["reference_endpoint"]["levels_never_supported_where_another_refuses"] == []
    # An order on the scripted matrix alone is not turned into a recommendation.
    rule = PACKET["axes"]["zero_shot_rule"]
    assert (
        "chow_unscaled"
        in rule["on_the_scripted_matrix"]["levels_never_supported_where_another_refuses"]
    )
    assert PACKET["recommendation"]["axes"]["zero_shot_rule"]["conservative_level"] is None


def test_recommendation_follows_the_rule_on_planted_orders() -> None:
    def order(never: dict[str, list[str]]) -> dict[str, Any]:
        return {a: {"levels_never_supported_where_another_refuses": never[a]} for a in never}

    none = {axis: [] for axis in h4s.AXIS_NAMES}
    all_draft = {axis: [h4s.DRAFT[axis]] for axis in h4s.AXIS_NAMES}
    for control_open in (True, False):
        rec = sg.recommendation(
            {"axes": order(all_draft)}, order(none), {"open_under_the_draft": control_open}
        )
        assert rec["a_full_cell_is_recommended"] is (not control_open)
        assert rec["operator_choice_made"] is False
    # An order seen on the matrix and not in the enumeration names nothing.
    rec = sg.recommendation(
        {"axes": order(none)}, order(all_draft), {"open_under_the_draft": False}
    )
    assert rec["axes_with_a_conservative_level"] == []
    assert rec["a_full_cell_is_recommended"] is False


def test_document_statements_match_the_packet() -> None:
    """What `docs/H4_SIGNOFF_PACKET.md` says in prose, held to the packet."""
    rec = PACKET["recommendation"]["axes"]
    assert (
        rec["recalibrated_scope"]["conservative_level"]
        == "every"
        == h4s.DRAFT["recalibrated_scope"]
    )
    assert rec["nev_inclusion"]["conservative_level"] == "high_end" == h4s.DRAFT["nev_inclusion"]
    assert rec["zero_shot_rule"]["conservative_level"] is None
    assert rec["reference_endpoint"]["conservative_level"] is None

    def refused_elsewhere(axis: str, level: str) -> int:
        table = PACKET["axes"][axis]["on_the_scripted_matrix"]
        return sum(table["supported_under_row_and_refused_under_column"][level].values())

    assert refused_elsewhere("zero_shot_rule", "chow_unscaled") == 0
    assert refused_elsewhere("reference_endpoint", "low") == 0

    case = PACKET["the_case_h4_describes"]
    assert case["h4_supported_under_the_draft"] is False
    assert case["models_passing_the_recalibrated_test"] == case["models"] - 1
    assert case["h4_supported_by_scope_with_the_other_axes_at_draft"]["majority"] is True
    assert 2 * case["draws"]["draws_h4_supported_under_the_draft"] > sg.N_DRAWS

    control = PACKET["confidence_control"]
    assert control["open_under_the_draft"] is True
    assert control["draws"]["draws_h4_supported_under_the_draft"] == sg.N_DRAWS
    assert control["levels_under_which_no_cell_supports"] == {
        "zero_shot_rule": ["chow_unscaled"],
        "recalibrated_scope": [],
        "nev_inclusion": [],
        "reference_endpoint": [],
    }
    assert control["refused_cells"] > 0
    assert (
        control["refused_cells_where_the_recalibrated_half_still_holds"] == control["refused_cells"]
    )
    assert control["refused_cells_where_the_zero_shot_half_fails"] == control["refused_cells"]
    by_level = control["draws"]["draws_h4_supported_by_level_with_the_other_axes_at_draft"]
    assert by_level["zero_shot_rule"]["chow_unscaled"] > 0

    beats = "draws_recalibrated_policy_beats_value_only_for_every_model"
    assert control["draws"][beats] == 0
    whole = PACKET["scenarios"]["confidence_on_the_whole_unit_interval"]["draws"]
    assert whole[beats] == sg.N_DRAWS
    assert 2 * PACKET["scenarios"][sg.H4_CASE_SCENARIO]["draws"][beats] < sg.N_DRAWS

    assert PACKET["nev_ranges_in_the_matrix"]["as_answered_range_straddles_zero"] > 0
    ref = PACKET["reference_endpoint_p_values_in_the_matrix"]
    assert ref["p_high_larger"] > 0 and ref["p_low_larger"] > 0


def test_hand_written_part_of_the_document_types_no_count() -> None:
    doc = (ROOT / sg.DOC_REL).read_text(encoding="utf-8")
    head, rest = doc.split(sg.DOC_BEGIN)
    _, tail = rest.split(sg.DOC_END)
    # Entry and issue numbers and the numbering of a list are not counts.
    prose = re.sub(r"(?m)issue \d+|\b[A-Za-z_][\w-]*|^\d+\. ", "", head + tail)
    typed = re.findall(r"\d+(?:\.\d+)?", prose)
    assert typed == [], f"numbers typed outside the generated block: {typed}"


# --- the value-only reference ---------------------------------------------------------------


def _row(i: int, confidence: float | None, value: str) -> SelectiveRow:
    return SelectiveRow(
        task_id=f"t{i}",
        cluster_id=f"c{i}",
        family="scripted",
        value_brl=Decimal(value),
        truth_brl=Decimal("100.00"),
        state=ANSWERED,
        signed_error_brl=Decimal("0.00"),
        confidence=confidence,
    )


def test_value_only_policy_reads_the_value_and_not_the_confidence() -> None:
    chow = CalibratedChowPolicy(
        temperature=1.0,
        error_loss_ratio=0.1,
        cpa_cost_brl=Decimal("150.00"),
        profile_name="audit_strict",
        n_fit=10,
        n_fit_errors=3,
    )
    policy = sg.value_only_policy(chow)
    # 0.3 * 0.1 * value against the fee of 150: the line is at a value of 5000.
    assert [policy(_row(i, c, "6000.00")) for i, c in enumerate((0.01, 0.5, 0.99))] == [True] * 3
    assert [policy(_row(i, c, "4000.00")) for i, c in enumerate((0.01, 0.5, 0.99))] == [False] * 3
    assert policy(_row(9, None, "1.00")) is True
    nothing_fitted = CalibratedChowPolicy(1.0, 0.1, Decimal("150.00"), "audit_strict")
    assert sg.value_only_policy(nothing_fitted)(_row(1, 0.5, "999999.00")) is False


def test_value_only_block_adjusts_across_models_and_fails_a_model_with_no_test() -> None:
    def reading(p: float | None, positive: bool = True) -> dict[str, Any]:
        return {"p_one_sided": p, "gain_positive": positive}

    block = sg.value_only_block({"a": reading(0.006), "b": reading(0.006), "c": reading(0.0)})
    # 0.006 passes alone at 0.01 and not after Holm across three.
    assert block["recalibrated_policy_beats_value_only"] == {"a": False, "b": False, "c": True}
    assert sg.value_only_block({"a": reading(None)})["it_does_for_every_model"] is False
    assert sg.value_only_block({"a": reading(0.0, False)})["it_does_for_every_model"] is False
    assert sg.value_only_block({"a": reading(0.0)})["it_does_for_every_model"] is True


# --- the gate on the record -----------------------------------------------------------------


def test_the_tree_is_unsigned_and_consistent() -> None:
    assert sg.check_tree(ROOT) == ("unsigned", [])
    signatures = sg.read_signatures((ROOT / sg.DECISIONS_REL).read_text(encoding="utf-8"))
    assert signatures["signed"] == [] and signatures["withdrawn"] == []
    passed, detail = ft._c_h4_signed(ROOT)
    assert passed is False and "unsigned" in detail
    readiness = json.loads(ft.READINESS.read_text(encoding="utf-8"))
    item = {i["id"]: i for i in readiness["items"]}["h4-reading-signed"]
    assert item["status"] == "fail" and item["stage"] == "before_tag"
    assert readiness["ready_to_tag"] is False


def _entry(line: str, ident: str = ENTRY_ID) -> str:
    return (
        f"\n## {ENTRY_DATE} — {ident}: The Operator Signs a Reading of H4 (test fixture)\n\n"
        f"- **Decision:** a fixture of tests/test_h4_signoff.py.\n\n{line}\n"
    )


def _attest(record: dict[str, Any], seed: bytes = FIXTURE_SEED) -> None:
    """Sign the record as it stands with a fixture key, as `ssh-keygen -Y sign` would."""
    payload = sg.signing_payload(record)
    record["attestation"] = {
        "namespace": att.NAMESPACE,
        "key_fingerprint": att.PublicKey(att.ed25519_public(seed)).fingerprint,
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "signature": att.sign(seed, payload),
    }


def _enroll(tmp: Path, key: att.PublicKey = FIXTURE_KEY) -> None:
    key_file = sg.unenrolled_key_file()
    key_file.update(
        status="enrolled",
        public_key=key.line,
        fingerprint=key.fingerprint,
        enrolled_in=KEY_ENTRY_ID,
    )
    (tmp / sg.KEY_REL).write_text(sg.render_record(key_file), encoding="utf-8")
    with (tmp / sg.DECISIONS_REL).open("a", encoding="utf-8") as fh:
        fh.write(
            f"\n## {ENTRY_DATE} — {KEY_ENTRY_ID}: A Fixture Enrolls a Key\n\n"
            f"- **Decision:** the key `{key.fingerprint}` is enrolled (test fixture).\n"
        )


def _signed_tree(
    tmp: Path,
    choice: dict[str, str] | None = None,
    disposition: str = sg.DISPOSITIONS[0],
    line: str | None = None,
) -> Path:
    """A copy of the six files in which the operator of a fixture signed `choice`."""
    choice = dict(choice or h4s.DRAFT)
    for rel in FILES:
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp / rel)
    prereg = (tmp / sg.PREREG_REL).read_text(encoding="utf-8")
    marker = "  - *If falsified:* report which half failed"
    assert prereg.count(marker) == 1
    prereg = prereg.replace(marker, f"  - *Control:* {CONTROL_SENTENCE}\n{marker}")
    (tmp / sg.PREREG_REL).write_text(prereg, encoding="utf-8")
    packet = json.loads((tmp / sg.PACKET_REL).read_text(encoding="utf-8"))
    packet["bound_to"]["pre_registration_h4_sha256"] = sg.sha256_text(sg.prereg_h4_block(prereg))
    (tmp / sg.PACKET_REL).write_text(sg.render_packet(packet), encoding="utf-8")
    record = sg.template(choice, disposition, root=tmp)
    record[sg.CONTROL_KEY]["wording_in_pre_registration"] = [CONTROL_SENTENCE]
    record.update(decision=ENTRY_ID, signed_by="the operator of a fixture", signed_on=ENTRY_DATE)
    _attest(record)
    (tmp / sg.RECORD_REL).write_text(sg.render_record(record), encoding="utf-8")
    _enroll(tmp)
    if line is None:
        line = sg.signing_line(choice, disposition, ENTRY_ID)
    with (tmp / sg.DECISIONS_REL).open("a", encoding="utf-8") as fh:
        fh.write(_entry(line))
    return tmp


def _edit_record(tmp: Path, fn: Any, attest: bool = True) -> None:
    """Edit the record and, unless told not to, sign it again with the fixture key: a defect
    planted this way is one the holder of the key signed, and the gate still has to refuse it."""
    record = json.loads((tmp / sg.RECORD_REL).read_text(encoding="utf-8"))
    fn(record)
    if attest and isinstance(record.get("attestation"), dict):
        _attest(record)
    (tmp / sg.RECORD_REL).write_text(sg.render_record(record), encoding="utf-8")


def _problems(tmp: Path) -> str:
    status, problems = sg.check_tree(tmp)
    assert problems, f"the gate passed a planted defect (status {status})"
    return " | ".join(problems)


def test_a_signature_for_the_draft_cell_with_the_control_stated_passes(tmp_path: Path) -> None:
    tmp = _signed_tree(tmp_path)
    assert sg.check_tree(tmp) == ("signed", [])
    passed, detail = ft._c_h4_signed(tmp)
    assert passed is True and ENTRY_ID in detail


def test_template_reads_the_committed_files_and_signs_nothing() -> None:
    before = {rel: (ROOT / rel).read_bytes() for rel in FILES}
    record = sg.template(dict(h4s.DRAFT), sg.DISPOSITIONS[0])
    assert {rel: (ROOT / rel).read_bytes() for rel in FILES} == before
    assert record["decision"] is None and record["signed_by"] is None
    assert record[sg.CONTROL_KEY]["wording_in_pre_registration"] is None
    for name, scenario in MATRIX["scenarios"].items():
        assert (
            record["consequences"]["h4_supported_by_scenario"][name]
            is (scenario["draft_reading"]["h4_supported"])
        )
    # Filled in as it stands it is not a signature: nobody signed and no entry is named.
    status, problems = sg.check_record(
        sg.render_record(record), *((ROOT / rel).read_text("utf-8") for rel in FILES[1:])
    )
    assert status == "signed" and problems


RECORD_DEFECTS = {
    "a consequence the matrix does not read": (
        lambda r: r["consequences"]["h4_supported_by_scenario"].update(overconfident=True),
        "not what the matrix reads",
    ),
    "a draw count the packet does not read": (
        lambda r: r["consequences"]["draws_h4_supported_by_scenario"].update(all_nearly_right=7),
        "not what the packet reads",
    ),
    "a hash of another matrix": (
        lambda r: r["bound_to"].update(matrix_sha256="0" * 64),
        "bound_to.matrix_sha256",
    ),
    "a hash of another packet": (
        lambda r: r["bound_to"].update(packet_sha256="0" * 64),
        "bound_to.packet_sha256",
    ),
    "a hash of another wording": (
        lambda r: r["bound_to"].update(pre_registration_h4_sha256="0" * 64),
        "bound_to.pre_registration_h4_sha256",
    ),
    "a level the matrix does not have": (
        lambda r: r["choices"].update(recalibrated_scope="most"),
        "has no level",
    ),
    "a level h4_reading does not implement": (
        lambda r: r["choices"].update(recalibrated_scope="majority"),
        "h4_reading implements every",
    ),
    "a sentence the pre-registration does not carry": (
        lambda r: r["wording_in_pre_registration"].update(
            recalibrated_scope=["The half holds when it holds for most tested models;"]
        ),
        "does not carry the signed sentence",
    ),
    "no sentence for an axis": (
        lambda r: r["wording_in_pre_registration"].update(nev_inclusion=[]),
        "non-empty list of sentences",
    ),
    "the control signed as refused against the matrix": (
        lambda r: r[sg.CONTROL_KEY].update(disposition="refused_by_the_signed_reading"),
        "signed as refused",
    ),
    "the control's verdict misstated": (
        lambda r: r[sg.CONTROL_KEY].update(h4_supported_in_the_control=False),
        "h4_supported_in_the_control is not what the matrix reads",
    ),
    "the control stated nowhere in the pre-registration": (
        lambda r: r[sg.CONTROL_KEY].update(wording_in_pre_registration=["Not in the block."]),
        "does not carry 'Not in the block.'",
    ),
    "an unknown disposition": (
        lambda r: r[sg.CONTROL_KEY].update(disposition="ignored"),
        "disposition is none of",
    ),
    "an entry that does not exist": (
        lambda r: r.update(decision="D998"),
        "names no entry",
    ),
    "another date than the entry's": (
        lambda r: r.update(signed_on="2030-01-02"),
        "signed_on is not the date",
    ),
    "nobody signing": (lambda r: r.update(signed_by="  "), "signed_by names nobody"),
    "a status that is neither": (lambda r: r.update(status="approved"), "neither unsigned nor"),
    "signed fields on an unsigned record": (
        lambda r: r.update(status="unsigned"),
        "an unsigned record names no level",
    ),
}


@pytest.mark.parametrize("name", sorted(RECORD_DEFECTS))
def test_gate_refuses_a_signed_record_with_a_planted_defect(tmp_path: Path, name: str) -> None:
    tmp = _signed_tree(tmp_path)
    edit, expected = RECORD_DEFECTS[name]
    _edit_record(tmp, edit)
    assert expected in _problems(tmp)
    assert ft._c_h4_signed(tmp)[0] is False


def test_gate_reads_the_record_strictly(tmp_path: Path) -> None:
    tmp = _signed_tree(tmp_path)
    path = tmp / sg.RECORD_REL
    good = path.read_text(encoding="utf-8")
    twice = good.replace('  "status": "signed",', '  "status": "unsigned",\n  "status": "signed",')
    assert twice != good
    path.write_text(twice, encoding="utf-8")
    assert sg.check_tree(tmp) == (
        "unreadable",
        [f"{sg.RECORD_REL} is not strict JSON: key written twice: 'status'"],
    )
    record = json.loads(good)
    path.write_text(sg.render_record({**record, "note": "approved by chat"}), encoding="utf-8")
    assert sg.check_tree(tmp)[0] == "unreadable"
    path.write_text(sg.render_record({k: record[k] for k in list(record)[:-1]}), encoding="utf-8")
    assert sg.check_tree(tmp)[0] == "unreadable"
    path.write_text(good.replace('"signed_by": "the operator of a fixture"', '"signed_by": NaN'))
    assert sg.check_tree(tmp)[0] == "unreadable"
    # The record of the schema before D109, with no attestation key, is not a record.
    path.write_text(sg.render_record({k: v for k, v in record.items() if k != "attestation"}))
    assert sg.check_tree(tmp)[0] == "unreadable"


def test_a_matrix_that_moved_after_the_signature_voids_it(tmp_path: Path) -> None:
    tmp = _signed_tree(tmp_path)
    matrix = json.loads((tmp / sg.MATRIX_REL).read_text(encoding="utf-8"))
    cell = matrix["scenarios"]["all_nearly_right"]["cells"][0]
    assert cell["is_draft_reading"] and cell["h4_supported"] is False
    cell["h4_supported"] = True
    (tmp / sg.MATRIX_REL).write_text(json.dumps(matrix, indent=2) + "\n", encoding="utf-8")
    problems = _problems(tmp)
    assert "built from another matrix" in problems
    assert "bound_to.matrix_sha256" in problems
    assert "disagree on the cell" in problems


def test_a_reworded_h4_voids_the_signature_and_the_unsigned_packet(tmp_path: Path) -> None:
    tmp = _signed_tree(tmp_path)
    prereg = (tmp / sg.PREREG_REL).read_text(encoding="utf-8")
    sentence = sg.REGISTERED_WORDING["recalibrated_scope"]["every"][0]
    reworded = prereg.replace(sentence, "The half holds when it holds for most tested models;")
    assert reworded != prereg
    (tmp / sg.PREREG_REL).write_text(reworded, encoding="utf-8")
    problems = _problems(tmp)
    assert "built from another wording of H4" in problems
    assert "no longer carries the wording of recalibrated_scope=every" in problems
    # The same edit on the unsigned tree: the draft cannot move without the packet noticing.
    status, unsigned = sg.check_record(
        (ROOT / sg.RECORD_REL).read_text(encoding="utf-8"),
        (ROOT / sg.MATRIX_REL).read_text(encoding="utf-8"),
        (ROOT / sg.PACKET_REL).read_text(encoding="utf-8"),
        (ROOT / sg.PREREG_REL).read_text(encoding="utf-8").replace(sentence, "The half holds;"),
        (ROOT / sg.DECISIONS_REL).read_text(encoding="utf-8"),
        (ROOT / sg.KEY_REL).read_text(encoding="utf-8"),
    )
    assert status == "unsigned" and len(unsigned) == 2


def test_a_replaced_level_must_take_its_old_wording_out(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """As if the operator replaced (b) and the code followed: the old sentence may not stay."""
    monkeypatch.setitem(h4s.DRAFT, "recalibrated_scope", "majority")
    tmp = _signed_tree(tmp_path, {**h4s.DRAFT})
    packet = json.loads((tmp / sg.PACKET_REL).read_text(encoding="utf-8"))
    packet["bound_to"]["draft_levels"] = dict(h4s.DRAFT)
    (tmp / sg.PACKET_REL).write_text(sg.render_packet(packet), encoding="utf-8")
    new = "The half holds when it holds for more than half of the tested models;"
    _edit_record(
        tmp,
        lambda r: (
            r["wording_in_pre_registration"].update(recalibrated_scope=[new]),
            r["bound_to"].update(
                packet_sha256=sg.sha256_text((tmp / sg.PACKET_REL).read_text("utf-8"))
            ),
        ),
    )
    problems = _problems(tmp)
    assert "still carries the wording of every" in problems
    assert "does not carry the signed sentence" in problems
    # With the sentence replaced in H4's block and the hashes taken again, it passes.
    prereg = (tmp / sg.PREREG_REL).read_text(encoding="utf-8")
    old = sg.REGISTERED_WORDING["recalibrated_scope"]["every"][0]
    (tmp / sg.PREREG_REL).write_text(prereg.replace(old, new), encoding="utf-8")
    block_hash = sg.sha256_text(sg.prereg_h4_block((tmp / sg.PREREG_REL).read_text("utf-8")))
    packet["bound_to"]["pre_registration_h4_sha256"] = block_hash
    (tmp / sg.PACKET_REL).write_text(sg.render_packet(packet), encoding="utf-8")
    _edit_record(
        tmp,
        lambda r: r["bound_to"].update(
            packet_sha256=sg.sha256_text((tmp / sg.PACKET_REL).read_text("utf-8")),
            pre_registration_h4_sha256=block_hash,
        ),
    )
    assert sg.check_tree(tmp) == ("signed", [])


LINE = sg.signing_line(h4s.DRAFT, sg.DISPOSITIONS[0], ENTRY_ID)
LINE_DEFECTS = {
    "no line": "- **Known limits:** none.",
    "quoted in a sentence": f"- The operator would write `{LINE}` here and has not.",
    "in a block quote": f"> {LINE}",
    "in a fenced block": f"```\n{LINE}\n```",
    "naming another entry": LINE.replace(ENTRY_ID, "D068"),
    "for another level": LINE.replace("recalibrated_scope=every", "recalibrated_scope=majority"),
    "for another disposition": LINE.replace(sg.DISPOSITIONS[0], sg.DISPOSITIONS[1]),
    "one choice missing": LINE.replace(" nev_inclusion=high_end", ""),
    "one choice twice": LINE + " nev_inclusion=low_end",
    "withdrawn": f"{LINE}\n\n{sg.WITHDRAW_MARKER}: {ENTRY_ID}",
    # D109: the page is read as contabench.frozen reads it for a grant (D094).
    "withdrawn inside a fence": f"{LINE}\n\n```\n{sg.WITHDRAW_MARKER}: {ENTRY_ID}\n```",
    "withdrawn inside an HTML comment": f"{LINE}\n\n<!-- {sg.WITHDRAW_MARKER}: {ENTRY_ID} -->",
    "withdrawn in a sentence": f"{LINE}\n\nOn reflection, `{sg.WITHDRAW_MARKER}: {ENTRY_ID}`.",
    "inside an HTML comment": f"<!--\n\n{LINE}\n\n-->",
    "inside an HTML comment on one line": f"<!-- {LINE} -->",
    "inside an open HTML element": f"<details>\n\n{LINE}",
    "indented as code": f"    {LINE}",
    "indented by two": f"  {LINE}",
    "inside a math block": f"$$\n\n{LINE}\n\n$$",
    "below a math delimiter left open in a sentence": f"A stray $$ here.\n\n{LINE}",
    "joined to the paragraph above": f"The operator has not decided.\n{LINE}",
    "joined to the paragraph below": f"{LINE}\nand that is a quotation.",
    "a lazy continuation of a list item": f"- **Known limits:** none.\n{LINE}",
    "split off by a line separator that is not a newline": f"Nothing here.\u2028{LINE}\u2028Nor here.",
    "split off by a form feed": f"Nothing here.\x0c{LINE}",
    "an entry id in other digits": LINE.replace(ENTRY_ID, "D\u0669\u0669\u0669"),
    "two spaces after the bullet": f"-  {LINE}",
}


@pytest.mark.parametrize("name", sorted(LINE_DEFECTS))
def test_gate_refuses_a_signature_whose_decision_line_does_not_stand(
    tmp_path: Path, name: str
) -> None:
    tmp = _signed_tree(tmp_path, line=LINE_DEFECTS[name])
    assert sg.SIGN_MARKER in _problems(tmp)


@pytest.mark.parametrize(
    "line",
    [f"- **Signature:** `{LINE}`", f"- {LINE}", f"* `{LINE}`", f"**Signature:** {LINE}", LINE],
)
def test_gate_accepts_the_line_with_a_bullet_a_label_and_backticks(
    tmp_path: Path, line: str
) -> None:
    tmp = _signed_tree(tmp_path, line=line)
    assert sg.check_tree(tmp) == ("signed", [])


def test_two_standing_lines_sign_nothing_and_a_line_without_a_record_fails(tmp_path: Path) -> None:
    tmp = _signed_tree(tmp_path)
    with (tmp / sg.DECISIONS_REL).open("a", encoding="utf-8") as fh:
        fh.write(_entry(LINE.replace(ENTRY_ID, "D997"), ident="D997"))
    assert "it carries 2" in _problems(tmp)
    # An unsigned record beside a standing line: the entry signed something the record lacks.
    (tmp / sg.RECORD_REL).write_text(sg.render_record(sg.unsigned_record()), encoding="utf-8")
    status, problems = sg.check_tree(tmp)
    assert status == "unsigned" and len(problems) == 2
    assert all("signs a reading" in p for p in problems)


def test_documents_that_describe_the_marker_sign_nothing() -> None:
    for rel in (sg.DECISIONS_REL, sg.DOC_REL, "ISSUES.md", "CONTRACTS.md"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert sg.read_signatures(text)["signed"] == [], rel
