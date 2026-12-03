"""The consequences of each strict-parsing policy, rebuilt and held (DECISIONS.md D126).

No model call, no `test_frozen` item, no parser changed. The tests that pin a reading of the
tree fail when a parser is changed, which is the point: a change is the operator's choice and
comes with a decision entry (`docs/STRICT_JSON_POLICY_CONSEQUENCES.md`). Nothing here needs a
`.git` directory.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import strict_json_decision_packages as pk  # noqa: E402
import strict_json_policy_consequences as pc  # noqa: E402

from contabench.eval import t1_real  # noqa: E402
from contabench.harness.api_runner import parse_strict_json_prediction  # noqa: E402

COMMITTED = json.loads(pc.OUT.read_text(encoding="utf-8"))
PACKET = json.loads(pk.OUT.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def built() -> dict[str, Any]:
    return pc.build()


def test_manifest_and_document_are_what_the_tree_produces(built: dict[str, Any]) -> None:
    assert pc.render(built) == pc.OUT.read_text(encoding="utf-8")
    doc = pc.DOC.read_text(encoding="utf-8")
    assert pc.doc_with_block(doc, pc.render_block(built)) == doc


def test_nothing_is_chosen_and_nothing_withdrawn_is_scored() -> None:
    assert COMMITTED["tree_policies"] == {
        "amount_type": pk.AMOUNT_TREE,
        "t1_real_envelope": pk.T1_TREE,
    }
    for flag in ("no_model_call", "no_test_frozen_item", "no_parser_changed"):
        assert COMMITTED[flag] is True
    assert COMMITTED["reversal"]["signing_state"] == {
        "signoff_record_status": "unsigned",
        "choices_recorded": {"amount_type": None, "t1_real_envelope": None},
    }
    text = pc.OUT.read_text(encoding="utf-8")
    for word in ("efl_bps", "exact_accuracy", "test_frozen/"):
        assert word not in text
    # The pilot block holds written forms and envelopes, summed over models and arms.
    pilot = COMMITTED["interaction"]["written_forms"]["pilot"]
    assert "model" not in json.dumps(pilot)


def test_moved_rows_are_the_packet_s_and_only_ever_stop_being_read() -> None:
    by_model = {run["model_id"]: run for run in PACKET["t1_real_envelope"]["runs"]}
    for run in COMMITTED["row_level"]["runs"]:
        packet_run = by_model[run["model_id"]]
        listed = run["rows_that_move_under_some_policy"]
        for policy, block in run["per_policy"].items():
            packet_policy = packet_run["policies"][policy]
            ids = sorted(r["ruling_id"] for r in listed if policy in r["moves_under"])
            assert ids == packet_policy["ruling_ids_moved"]
            assert block["n_rows_moved"] == len(ids)
            assert block["moves_by_kind"] in ({}, {"code_to_unparsed": len(ids)})
            assert (
                block["n_rows_still_read"] + block["n_rows_moved"]
                == (run["n_rows_the_tree_reads_a_code_in"])
            )
            for level in pc.LEVELS:
                kept = block["agreements_kept_by_level"][level]
                lost = block["agreements_lost_by_level"][level]
                tree = run["per_policy"][pk.T1_TREE]["agreements_kept_by_level"][level]
                assert kept + lost == tree
                mean = packet_policy["strata"]["all"][level]["mean"]
                assert round(kept / run["n_rows"], 4) == mean
        for row in listed:
            assert row["code_read_by_the_tree"] is not None
            assert row["digits_agreeing_as_read_by_the_tree"] in (0, *pc.LEVELS.values())


def test_agreement_digits_and_codes_after_the_object() -> None:
    assert pc._agreement_digits("84713012", "84713012") == 8
    assert pc._agreement_digits("84713019", "84713012") == 6
    assert pc._agreement_digits("84719000", "84713012") == 4
    assert pc._agreement_digits("84000000", "84713012") == 2
    assert pc._agreement_digits("94713012", "84713012") == 0
    assert pc._agreement_digits(None, "84713012") == 0
    text = '{"ncm_8": "84713012"}\nFinal: 8471.30.19, não 84713012 nem 123456789 nem 1.2.3.'
    assert pc._other_codes_after(text, "84713012") == ["84713019"]
    assert pc._other_codes_after('8471.30.19 {"ncm_8": "84713012"}', "84713012") == []


def test_stored_fields_come_back_and_replay_would_refuse_a_parser_moved_alone() -> None:
    trip = COMMITTED["reversal"]["stored_fields_round_trip"]
    assert list(trip) == list(pk.T1_POLICIES)
    for policy, files in trip.items():
        moved = PACKET["t1_real_envelope"]["totals"]["per_policy"][policy]
        assert (
            sum(f["n_rows_replay_refuses_if_only_the_parser_moves"] for f in files)
            == (moved["n_rows_whose_stored_reading_moves"])
        )
        for f in files:
            assert f["committed_bytes_are_the_writer_s"] is True
            assert f["bytes_restored_by_the_tree_s_reading"] is True
            assert f["n_rows_without_their_text"] == 0
            assert f["bytes_differ_after_the_policy"] is bool(
                f["n_rows_replay_refuses_if_only_the_parser_moves"]
            )


def test_every_file_holding_a_moved_hash_is_named_with_what_writes_it() -> None:
    holders = COMMITTED["reversal"]["hash_holders"]["files"]
    assert set(holders) <= set(pc.WRITTEN_BY)
    for name, block in holders.items():
        assert (pc.ROOT / name).is_file()
        assert block["written_by"] == pc.WRITTEN_BY[name]
        assert block["follows"]
    # The fingerprint of the receipt reads no parser file; the gold fingerprint reads all three.
    assert COMMITTED["documents"]["rfb_receipt"]["parser_files_among_them"] == []
    assert set(holders["data/manifests/gold_hashes.json"]["follows"]) >= {
        "engine_fingerprint",
        "amount_parser_file",
        "envelope_parser_file",
    }
    assert pc.OUT.relative_to(pc.ROOT).as_posix() not in holders


def test_a_hash_holder_nobody_named_fails_the_build(monkeypatch: pytest.MonkeyPatch) -> None:
    known = dict(pc.WRITTEN_BY)
    known.pop("data/manifests/gold_hashes.json")
    monkeypatch.setattr(pc, "WRITTEN_BY", known)
    with pytest.raises(SystemExit, match="gold_hashes.json"):
        pc._hash_holders()


def test_a_reworded_sentence_fails_the_build(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pc, "WORDINGS", (("CONTRACTS.md", "words that are not there", ()),))
    with pytest.raises(SystemExit, match="no longer says"):
        pc._documents(PACKET, COMMITTED["row_level"], COMMITTED["reversal"]["hash_holders"])


def test_pairs_are_the_union_of_their_two_policies() -> None:
    pairs = COMMITTED["interaction"]["pairs"]
    assert len(pairs) == len(pk.AMOUNT_POLICIES) * len(pk.T1_POLICIES)
    assert sum(p["is_the_tree"] for p in pairs) == 1
    by_key = {(p["amount_type"], p["t1_real_envelope"]): p for p in pairs}
    for (a, b), pair in by_key.items():
        alone_a, alone_b = by_key[(a, pk.T1_TREE)], by_key[(pk.AMOUNT_TREE, b)]
        assert set(pair["files_holding_a_hash_that_moves"]) == set(
            alone_a["files_holding_a_hash_that_moves"]
        ) | set(alone_b["files_holding_a_hash_that_moves"])
        assert (
            pair["t1_real_rows_whose_stored_reading_moves"]
            == (alone_b["t1_real_rows_whose_stored_reading_moves"])
        )
        assert pair["pilot_rows_read_differently"] == alone_a["pilot_rows_read_differently"]
        assert pair["engine_fingerprint_moves"] is (not pair["is_the_tree"])
        assert pair["rfb_receipt_fingerprint_moves"] is False
        if pair["is_the_tree"]:
            assert pair["files_holding_a_hash_that_moves"] == []


def test_readme_rows_of_the_tree_s_policy_are_the_readme_s() -> None:
    readme = COMMITTED["documents"]["readme"]["per_policy"]
    assert readme[pk.T1_TREE] == {"n_rows_changed": 0, "n_cells_changed": 0, "rows_changed": []}
    lines = (pc.ROOT / "README.md").read_text(encoding="utf-8").split("\n")
    for policy, block in readme.items():
        packet = PACKET["t1_real_envelope"]["totals"]["per_policy"][policy]
        assert bool(block["n_rows_changed"]) is bool(packet["n_summary_values_changed"])
        for row in block["rows_changed"]:
            assert row["was"] in lines and row["becomes"] not in lines


def test_the_loader_is_shared_and_the_amount_reader_is_not() -> None:
    sites = COMMITTED["interaction"]["call_sites"]
    assert sites["strict_json.amount"] == [
        "src/contabench/harness/api_runner.py::parse_strict_json_prediction"
    ]
    loader_files = {site.split("::")[0] for site in sites["strict_json.loads"]}
    assert {pc.ENVELOPE_FILE, "src/contabench/harness/api_runner.py"} < loader_files


# Readings of the tree no policy of either package changes. A change here is a change of a
# parser and needs its decision entry.
@pytest.mark.parametrize(
    ("probe_id", "parsed", "amount"),
    [
        ("amount_negative_string", True, "-100.00"),
        ("amount_sub_centavo", True, "100.004"),
        ("abstain_with_unreadable_amount", True, None),
        ("key_escaped", True, "100.00"),
        ("key_twice_through_an_escape", False, None),
        ("amount_comma_decimal", False, None),
        ("amount_integer_5000_digits", False, None),
        ("fence_capital_tag", False, None),
        ("fence_then_text", False, None),
        ("byte_order_mark", False, None),
        ("deeply_nested_fields", False, None),
    ],
)
def test_arm_probes_pin_the_tree(probe_id: str, parsed: bool, amount: str | None) -> None:
    text = {p[0]: p[1] for p in pc.ARM_PROBES}[probe_id]
    pred = parse_strict_json_prediction(text, "probe", "arm0_parametric", "scripted")
    assert pred.parsed_ok is parsed
    assert (None if pred.predicted_tax_brl is None else str(pred.predicted_tax_brl)) == amount


@pytest.mark.parametrize(
    ("probe_id", "reading"),
    [
        ("ncm_dotted", ("84713012", False)),
        ("ncm_spaced_out", ("84713012", False)),
        ("ncm_dots_only_around", ("84713012", False)),
        ("abstain_with_code", ("84713012", True)),
        ("other_code_after", ("84713012", False)),
        ("ncm_number", (None, False)),
        ("latex_after", (None, False)),
        ("think_block_with_object", (None, False)),
        ("open_braces_only", (None, False)),
        ("deeply_nested", (None, False)),
    ],
)
def test_t1_real_probes_pin_the_tree(probe_id: str, reading: tuple[str | None, bool]) -> None:
    text = {p[0]: p[1] for p in pc.T1_PROBES}[probe_id]
    assert t1_real.parse_ncm(text) == reading


def test_probe_tallies_and_ids() -> None:
    for side, probes in (("arms", pc.ARM_PROBES), ("t1_real", pc.T1_PROBES)):
        block = COMMITTED["probes"][side]
        ids = [p[0] for p in probes]
        assert len(set(ids)) == len(ids) == block["tally"]["n_probes"]
        assert [row["id"] for row in block["probes"]] == ids
        read = block["tally"]["read_by_every_policy"]
        refused = block["tally"]["read_by_the_tree_and_refused_by_some_policy"]
        assert len(read) + len(refused) == block["tally"]["n_read_by_the_tree"]
        assert not set(read) & set(refused)
    # A refusal can only take a reading away: no policy reads what the tree does not.
    for side, tree in (("arms", pk.AMOUNT_TREE), ("t1_real", pk.T1_TREE)):
        for row in COMMITTED["probes"][side]["probes"]:
            for reading in row["read_as"].values():
                assert reading in (row["read_as"][tree], "unparsed")
