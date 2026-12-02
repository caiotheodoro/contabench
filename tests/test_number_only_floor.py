"""The number-only floor: what the printed item number is worth, and what it is not (issue 26).

`results/number_only_floor.json` is rebuilt here and compared; the README block is rendered from
it. Nothing in this file generates `test_frozen`: items of that split are refused by name, on
copies of public items relabelled for the test.
"""

from __future__ import annotations

import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import pytest

from contabench.audit import replay
from contabench.generators.suite import TARGET_FIELDS, generate_full_split
from contabench.harness import number_only as no
from contabench.harness.summaries import (
    FLOOR_ARMS,
    NUMBER_ONLY_DIRECTIONS,
    number_only_floor_results,
    render_json,
)

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "results/number_only_floor.json"
COMMITTED = json.loads(ARTIFACT.read_text("utf-8"))
AUDIT = json.loads((ROOT / "data/manifests/index_leak_audit.json").read_text("utf-8"))


def _load_script():
    path = ROOT / "scripts/number_only_readme.py"
    spec = importlib.util.spec_from_file_location("number_only_readme", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


README_BLOCK = _load_script()


@pytest.fixture(scope="module")
def dev() -> list:
    return generate_full_split("dev", n_per_family=100)[0]


@pytest.fixture(scope="module")
def val_cal() -> list:
    return generate_full_split("val_cal", n_per_family=100)[0]


def _direction(target: str) -> dict:
    return next(d for d in COMMITTED["directions"] if d["target_split"] == target)


def _strict(target: str, arm: str) -> dict:
    return _direction(target)["arms"][arm]["profiles"]["audit_strict"]


# ---- the artifact is what the tree builds ------------------------------------------------------


def test_the_committed_artifact_is_what_this_tree_builds() -> None:
    assert render_json(number_only_floor_results()) == ARTIFACT.read_text("utf-8")


def test_only_the_two_public_splits_are_built_and_nothing_is_claimed_for_test_frozen() -> None:
    assert set(NUMBER_ONLY_DIRECTIONS) == {("val_cal", "dev"), ("dev", "val_cal")}
    assert {d["target_split"] for d in COMMITTED["directions"]} == {"dev", "val_cal"}
    for direction in COMMITTED["directions"]:
        assert set(direction["seeds"]) == {"dev", "val_cal"}
    assert set(COMMITTED["not_measured"]) == {"test_frozen", "models"}


def test_the_card_and_the_floor_table_do_not_gain_an_arm() -> None:
    """The four arms need a second split; they are in their own artifact, not in the card."""
    assert not set(no.NUMBER_ARMS) & set(FLOOR_ARMS)
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text("utf-8"))
    assert not set(no.NUMBER_ARMS) & set(card["arms"])
    for direction in COMMITTED["directions"]:
        assert tuple(direction["arms"]) == no.NUMBER_ARMS
        assert tuple(direction["other_floors_audit_strict"]) == FLOOR_ARMS


def test_the_dev_floor_rows_are_those_of_the_committed_baselines() -> None:
    baselines = json.loads((ROOT / "results/dev_baselines.json").read_text("utf-8"))
    for arm, row in _direction("dev")["other_floors_audit_strict"].items():
        strict = baselines["arms"][arm]["profiles"]["audit_strict"]
        assert row == {key: strict[key] for key in row}, arm


# ---- what the arm reads ------------------------------------------------------------------------


def test_every_prompt_prints_the_number_of_its_task_id_on_the_first_line(dev, val_cal) -> None:
    for item in [*dev, *val_cal]:
        header = no.read_header(item)
        assert f"_{header.number:04d}" in item.task_id
        assert header.as_of == item.as_of
        assert header.family == item.family
    for direction in COMMITTED["directions"]:
        assert direction["n_target_prompts_printing_the_number"] == direction["n_items"]


def test_a_first_line_without_the_number_is_refused_and_not_repaired(dev) -> None:
    item = dev[0]
    for broken in (
        "Sem referência | data de referência (as_of): 2030-06-15\nDelta 0007 S.A.",
        "Auditoria (NF-DEV-12) | data de referência (as_of): 2030-06-15",
        "Auditoria (NF-DEV-0012) | data de referência (as_of): 15/06/2030",
        "Auditoria (NF-DEV-0012) | data de referência (as_of): 2030-06-15 ",
    ):
        with pytest.raises(no.NumberOnlyError):
            no.read_header(item.model_copy(update={"prompt_pt": broken}))


def _stripped(item):
    """The item with every fact, gold value and proof removed; only the first prompt line stays."""
    return item.model_copy(
        update={
            "prompt_pt": item.prompt_pt.split("\n", 1)[0],
            "facts": {},
            "ground_truth": {"primary_tax_brl": "0.00"},
            "proof_dag": [],
            "as_of": item.as_of.replace(year=2024),
        }
    )


@pytest.mark.parametrize("arm", no.NUMBER_ARMS)
def test_the_answers_do_not_change_when_the_facts_and_gold_of_the_target_are_removed(
    arm: str, dev, val_cal
) -> None:
    full = no.run_number_arm(arm, val_cal, dev)
    bare = no.run_number_arm(arm, [_stripped(it) for it in val_cal], dev)
    assert [p.model_dump() for p in full] == [p.model_dump() for p in bare]


def test_only_the_scaled_arms_read_the_transaction_value(dev, val_cal) -> None:
    doubled = [
        it.model_copy(update={"transaction_value_brl": it.transaction_value_brl * 2})
        for it in val_cal
    ]
    for arm in no.NUMBER_ARMS:
        before = [p.predicted_tax_brl for p in no.run_number_arm(arm, val_cal, dev)]
        after = [p.predicted_tax_brl for p in no.run_number_arm(arm, doubled, dev)]
        assert (before != after) == (arm in (no.SCALED_ARM, no.BLIND_SCALED_ARM)), arm


def test_number_only_copies_the_reference_item_of_the_same_number(dev, val_cal) -> None:
    by_local = {it.task_id.removeprefix("dev_"): it for it in dev}
    for item, pred in zip(val_cal, no.run_number_arm("number_only", val_cal, dev), strict=True):
        source = by_local[item.task_id.removeprefix("val_cal_")]
        assert not pred.abstained and pred.confidence is None
        assert pred.predicted_tax_brl == Decimal(source.ground_truth["primary_tax_brl"])
        assert pred.predicted_fields == {
            f: source.ground_truth[f] for f in TARGET_FIELDS[item.family]
        }
        assert pred.cited_rule_ids == [s.rule_id for s in source.proof_dag]


def test_a_number_the_reference_split_lacks_is_an_abstention_for_the_reading_arms_only(
    dev, val_cal
) -> None:
    target = [it for it in val_cal if it.family == "T1_ncm_rgi"][:5]
    reference = [it for it in dev if it.family == "T1_ncm_rgi"][5:]
    for arm in no.NUMBER_ARMS:
        abstained = [p.abstained for p in no.run_number_arm(arm, target, reference)]
        assert all(abstained) if arm in no.CONTROL_OF else not any(abstained), arm


def test_the_control_draws_differ_and_each_is_deterministic(dev, val_cal) -> None:
    def amounts(draw: int) -> list:
        return [
            p.predicted_tax_brl for p in no.run_number_arm(no.BLIND_COPY_ARM, val_cal, dev, draw)
        ]

    assert amounts(0) == amounts(0)
    assert amounts(0) != amounts(1)


def test_test_frozen_items_and_one_split_on_both_sides_are_refused(dev, val_cal) -> None:
    relabelled = [it.model_copy(update={"split": "test_frozen"}) for it in val_cal[:3]]
    for arm in no.NUMBER_ARMS:
        with pytest.raises(no.NumberOnlyError):
            no.run_number_arm(arm, relabelled, dev)
        with pytest.raises(no.NumberOnlyError):
            no.run_number_arm(arm, val_cal, relabelled)
        with pytest.raises(no.NumberOnlyError):
            no.run_number_arm(arm, dev, dev)
    with pytest.raises(ValueError):
        no.run_number_arm("stale_law", val_cal, dev)


# ---- the finding, pinned -----------------------------------------------------------------------


def test_the_field_counts_agree_with_the_index_leak_audit() -> None:
    """Two programs count the same copy; the audit compares text, this arm goes through the scorer."""
    for family, row in _direction("val_cal")["arms"]["number_only"]["by_family"].items():
        audit = AUDIT["families"][family]["copy_reference_item_of_same_number"]["hits"]
        for field, hits in row["field_hits"].items():
            assert hits == audit[field], (family, field)
        if row["all_fields_hits"] is not None:
            assert row["all_fields_hits"] == audit["all_fields"], family


@pytest.mark.parametrize("target", ["dev", "val_cal"])
def test_the_number_is_worth_fields_over_every_draw_of_the_control(target: str) -> None:
    direction = _direction(target)
    by_number = direction["arms"]["number_only"]["by_family"]
    draws = direction["controls_over_draws"]["arms"]["number_blind_copy"]["families"]
    above = {
        (family, field)
        for family, row in by_number.items()
        for field, hits in row["field_hits"].items()
        if hits > draws[family][field]["max"]
    }
    assert {
        ("T1_ncm_rgi", "ncm_8"),
        ("T3_simples_nacional", "annex"),
        ("T5_nfse_audit", "defect_codes"),
        ("T5_nfse_audit", "is_valid"),
    } <= above
    # Stated in the README: on these two T2 fields the copy by number is not above the control.
    assert not {("T2_fiscal_coding", "cfop"), ("T2_fiscal_coding", "cst_icms_or_csosn")} & above
    assert (
        _strict(target, "number_only")["fields_accuracy"]
        > 2 * (_strict(target, "number_blind_copy")["fields_accuracy"])
    )


@pytest.mark.parametrize("target", ["dev", "val_cal"])
def test_the_loss_readings_the_readme_states(target: str) -> None:
    direction = _direction(target)
    floors = {a: r["efl_bps"]["mean"] for a, r in direction["other_floors_audit_strict"].items()}
    copied = _strict(target, "number_only")["efl_bps"]["mean"]
    scaled = _strict(target, "number_only_scaled")["efl_bps"]["mean"]
    control = direction["controls_over_draws"]["arms"]["number_blind_scaled"]
    # A copied amount belongs to another transaction value: worse than every floor.
    assert copied > max(floors.values())
    assert scaled < control["efl_bps_audit_strict_mean"]["min"]
    for arm in ("schema_only", "flag_everything", "zero_tax_floor"):
        assert scaled < floors[arm], arm
    # The unflattering side for the channel as a loss channel, and it stays in the README.
    for arm in ("stale_law", "always_abstain"):
        assert scaled > floors[arm], arm
    for arm in no.NUMBER_ARMS:
        assert direction["arms"][arm]["n_abstained_no_reference_item"] == 0


# ---- README and replay -------------------------------------------------------------------------


def test_the_readme_block_is_rendered_from_the_artifact() -> None:
    readme = (ROOT / "README.md").read_text("utf-8")
    assert README_BLOCK.block_of(readme) == README_BLOCK.render(COMMITTED)
    tampered = json.loads(json.dumps(COMMITTED))
    tampered["directions"][0]["arms"]["number_only"]["by_family"]["T5_nfse_audit"]["field_hits"][
        "is_valid"
    ] += 1
    assert README_BLOCK.block_of(readme) != README_BLOCK.render(tampered)
    assert README_BLOCK.block_of(readme.replace(README_BLOCK.END, "")) is None


def test_replay_rebuilds_the_artifact_and_notices_a_changed_number(tmp_path: Path) -> None:
    out = tmp_path / "results" / "number_only_floor.json"
    out.parent.mkdir()
    out.write_text(ARTIFACT.read_text("utf-8"), "utf-8")
    report = replay.replay_all(tmp_path)
    assert [(e["kind"], e["status"]) for e in report["artifacts"]] == [
        ("number_only_floor", "reproduced")
    ]
    changed = json.loads(ARTIFACT.read_text("utf-8"))
    changed["directions"][0]["arms"]["number_only"]["n_copied"] -= 1
    out.write_text(render_json(changed), "utf-8")
    report = replay.replay_all(tmp_path)
    assert report["passed"] is False
    assert report["artifacts"][0]["status"] == "differs"


def test_replay_refuses_a_number_only_file_that_names_test_frozen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def never(*args, **kwargs):
        raise AssertionError("replay generated a split for a file it must refuse")

    monkeypatch.setattr(replay, "number_only_floor_results", never)
    changed = json.loads(ARTIFACT.read_text("utf-8"))
    changed["directions"][0]["target_split"] = "test_frozen"
    out = tmp_path / "results" / "number_only_floor.json"
    out.parent.mkdir()
    out.write_text(render_json(changed), "utf-8")
    report = replay.replay_all(tmp_path)
    assert report["passed"] is False
    assert report["artifacts"][0]["status"] == "error"
    assert "test_frozen" in report["artifacts"][0]["detail"]
