"""The number-channel loss-profile sensitivity artifact decides nothing and types no figure (D219).

The full rebuild is `make number-channel-loss-sensitivity-check` (not part of validate). These
tests hold the manifest to the artifacts it reads, the document block to the manifest, the exact
linear loss arithmetic to the stored sign totals, and the hand-written prose to the no-typed-
figures rule. They do not generate a split, call a model or touch `test_frozen`.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "number_channel_loss_sensitivity.py"


def _load():
    spec = importlib.util.spec_from_file_location("number_channel_loss_sensitivity", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["number_channel_loss_sensitivity"] = module
    spec.loader.exec_module(module)
    return module


sens = _load()
red = sens.red
lps = sens.lps
MANIFEST = json.loads((ROOT / sens.MANIFEST_REL).read_text(encoding="utf-8"))
ROWS = sens.expand_comparison_rows(MANIFEST)
DOC = (ROOT / sens.DOC_REL).read_text(encoding="utf-8")


def test_manifest_names_the_bytes_of_the_artifacts_and_scripts_it_reads():
    inputs = MANIFEST["inputs"]
    for rel in (
        sens.DERIVATION_REL,
        sens.REDESIGN_REL,
        sens.FLOOR_REL,
        "data/statutes/corpus.json",
        "data/tables/simples_annexes_2027.json",
        "data/tipi/tipi_rates.json",
        "scripts/number_channel_loss_sensitivity.py",
        "scripts/number_channel_redesign.py",
        "scripts/number_only_positioning.py",
        "scripts/loss_profile_sensitivity.py",
    ):
        assert inputs[rel] == hashlib.sha256((ROOT / rel).read_bytes()).hexdigest(), (
            f"{rel} changed; run make number-channel-loss-sensitivity"
        )
    gold = json.loads((ROOT / sens.GOLD_REL).read_text(encoding="utf-8"))
    assert inputs["tasks_jsonl_sha256"] == {
        split: gold["splits"][split]["tasks_jsonl_sha256"] for split in sens.PUBLIC_SPLITS
    }, "dev or val_cal moved; run make number-channel-loss-sensitivity"


def test_document_block_is_what_the_manifest_renders():
    assert sens.doc_with_block(DOC, sens.render_block(MANIFEST)) == DOC
    assert sens.render_manifest(MANIFEST) == (ROOT / sens.MANIFEST_REL).read_text(encoding="utf-8")
    assert "placeholder" not in DOC


def test_it_decides_nothing_and_no_frozen_text_names_it():
    assert MANIFEST["decides_nothing"] is True
    assert MANIFEST["calls_no_model"] is True
    assert MANIFEST["builds_no_test_frozen_item"] is True
    assert MANIFEST["changes_no_prompt_generator_gold_or_profile"] is True
    assert {"test_frozen", "models", "probabilities", "operator_choices"} <= set(
        MANIFEST["not_measured"]
    )
    for rel in ("PRE-REGISTRATION.md", "CONTRACTS.md"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "number_channel_loss_sensitivity" not in text
        assert "NUMBER_CHANNEL_LOSS_SENSITIVITY" not in text
    assert "This document decides nothing" in DOC
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert "## 2026-12-06 — D219:" in decisions
    assert "## 2026-12-06 — D228:" in decisions
    assert "## 2026-12-06 — D234:" in decisions
    assert MANIFEST["schema"] == "contabench.number_channel_loss_sensitivity.v3"
    assert MANIFEST["decision"].endswith("D234")


def test_the_script_generates_and_prices_public_splits_only():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            values = [*node.args, *(k.value for k in node.keywords)]
            assert not any(
                isinstance(v, ast.Constant) and v.value == "test_frozen" for v in values
            ), "no call in the script names the frozen split"
            assert getattr(node.func, "id", "") != "generate_full_split"
    assert set(MANIFEST["variants"]) == set(red.VARIANTS)
    assert {d["target_split"] for d in MANIFEST["directions"]} == set(sens.PUBLIC_SPLITS)
    assert {d["reference_split"] for d in MANIFEST["directions"]} == set(sens.PUBLIC_SPLITS)


def test_the_coefficient_enumeration_is_unique_unweighted_and_matches_the_derivation():
    derivation = json.loads((ROOT / sens.DERIVATION_REL).read_text(encoding="utf-8"))
    levels = lps.load_levels(derivation)
    pairs, metadata = sens.coefficient_pairs()
    assert sens.strip_working_values(pairs) == MANIFEST["coefficient_pairs"]
    assert metadata == MANIFEST["enumeration_metadata"]
    ids = [row["id"] for row in MANIFEST["coefficient_pairs"]]
    assert len(ids) == len(set(ids))
    assert metadata["counting_rule"].startswith("Rows count unique coefficient pairs")
    assert "not probabilities" in metadata["counting_rule"]
    registered = lps.coefficients(lps.REGISTERED, levels)
    for profile in lps.PROFILE_ORDER:
        registered_rows = [
            row
            for row in MANIFEST["coefficient_pairs"]
            if row["profile"] == profile and row["is_the_registered_pair"]
        ]
        assert len(registered_rows) == 1
        assert (
            registered_rows[0]["c_under"],
            registered_rows[0]["c_over"],
        ) == tuple(format(value, "f") for value in registered[profile])


def test_the_comparison_grid_is_rectangular_and_cross_checks_are_clean():
    expected = (
        len(MANIFEST["variants"])
        * len(MANIFEST["carriers"])
        * len(MANIFEST["directions"])
        * len(MANIFEST["fees_brl"])
        * len(MANIFEST["coefficient_pairs"])
    )
    rows = ROWS
    assert len(rows) == expected == MANIFEST["summary"]["n_comparison_rows"]
    assert (
        len(
            {
                (r["variant"], r["carrier"], r["target_split"], r["fee_brl"], r["coefficient_pair"])
                for r in rows
            }
        )
        == expected
    )
    assert MANIFEST["cross_checks"]["problems"] == []
    assert MANIFEST["cross_checks"]["grid_is_rectangular"] is True
    assert MANIFEST["comparison_row_derivation"]["stored"] is False
    assert MANIFEST["cross_checks"]["n_primary_cells_compared_with_number_channel_redesign"] > 0


def test_the_gamma_geometry_is_rectangular_exactly_cross_checked_and_not_a_new_level_set():
    geometry = MANIFEST["gamma_geometry"]
    cells = geometry["cells"]
    c_overs = {row["c_over"] for row in MANIFEST["coefficient_pairs"]}
    expected = (
        len(MANIFEST["variants"])
        * len(MANIFEST["carriers"])
        * len(MANIFEST["directions"])
        * len(MANIFEST["fees_brl"])
        * len(c_overs)
    )
    assert len(cells) == expected == geometry["summary"]["n_scan_cells"]
    assert (
        len(
            {
                (r["variant"], r["carrier"], r["target_split"], r["fee_brl"], r["c_over"])
                for r in cells
            }
        )
        == expected
    )
    assert geometry["continuous_values_are_sensitivity_geometry_not_substantive_levels"] is True
    assert "not additional substantive loss-profile levels" in geometry["summary"]["reading_rule"]
    validation = MANIFEST["cross_checks"]["gamma_scan_validation"]
    assert validation["n_comparison_rows_checked_against_gamma_scans"] == len(ROWS)
    assert validation["mismatches"] == []
    assert geometry["summary"]["n_cells_relation_changes_over_gamma"] == sum(
        row["relation_changes_over_gamma"] for row in cells
    )
    assert geometry["summary"]["n_relation_transitions"] == sum(
        row["n_relation_transitions"] for row in cells
    )


def test_a_scan_transition_is_exact_and_reproduces_the_open_interval_sides():
    row = next(
        cell for cell in MANIFEST["gamma_geometry"]["cells"] if cell["relation_changes_over_gamma"]
    )
    assert row["n_relation_transitions"] == len(row["transition_gammas"])
    assert row["n_open_interval_relation_runs"] == row["n_relation_transitions"] + 1
    for left, right in zip(row["transition_gammas"], row["transition_gammas"][1:], strict=False):
        assert Fraction(left["gamma_exact"]) < Fraction(right["gamma_exact"])
    for transition in row["transition_gammas"]:
        assert Fraction(transition["gamma_exact"]) > 0
        assert transition["from_open_interval_relation"] != transition["to_open_interval_relation"]
        assert "ties the copy" in transition["at_the_boundary"]


def test_leave_one_out_min_max_is_exact_under_unique_extrema_and_ties():
    values = [Fraction(1), Fraction(2), Fraction(2), Fraction(5), Fraction(5), Fraction(4)]
    assert sens.leave_one_out_min_max(values) == [
        (Fraction(2), Fraction(5)),
        (Fraction(1), Fraction(5)),
        (Fraction(1), Fraction(5)),
        (Fraction(1), Fraction(5)),
        (Fraction(1), Fraction(5)),
        (Fraction(1), Fraction(5)),
    ]
    tied_low = [Fraction(1), Fraction(1), Fraction(3)]
    assert sens.leave_one_out_min_max(tied_low) == [
        (Fraction(1), Fraction(3)),
        (Fraction(1), Fraction(3)),
        (Fraction(1), Fraction(1)),
    ]


def test_leave_one_out_control_sensitivity_is_rectangular_and_not_a_bootstrap():
    control = MANIFEST["control_calibration_sensitivity"]
    n_cells = len(ROWS)
    assert control["n_comparison_cells"] == n_cells
    assert control["n_omissions"] == n_cells * MANIFEST["n_control_draws"]
    assert "not a bootstrap" in control["reading_rule"]
    assert len(control["by_variant_carrier"]) == len(MANIFEST["variants"]) * len(
        MANIFEST["carriers"]
    )
    for row in control["by_variant_carrier"]:
        expected = (
            len(MANIFEST["directions"])
            * len(MANIFEST["fees_brl"])
            * len(MANIFEST["coefficient_pairs"])
        )
        assert row["n_comparison_cells"] == expected
        assert row["n_omissions"] == expected * MANIFEST["n_control_draws"]
        assert (
            0 <= row["max_omissions_changing_relation_in_one_cell"] <= MANIFEST["n_control_draws"]
        )
    assert sum(row["n_comparison_cells"] for row in control["by_target_split"]) == n_cells


def test_calibration_concordance_is_rectangular_and_recomputed_from_the_rows():
    calibration = MANIFEST["calibration_direction_concordance"]
    assert calibration == sens.calibration_concordance(ROWS, MANIFEST["gamma_geometry"]["cells"])
    assert calibration["n_direction_pairs"] == len(ROWS) // len(MANIFEST["directions"])
    assert (
        sum(row["n_direction_pairs"] for row in calibration["loss_relation_pair_counts"])
        == calibration["n_direction_pairs"]
    )
    assert (
        calibration["n_same_loss_relation"] + calibration["n_loss_relation_differs"]
        == calibration["n_direction_pairs"]
    )
    assert (
        calibration["n_strict_sign_reversals_below_in_one_direction_above_in_the_other"]
        <= calibration["n_loss_relation_differs"]
    )
    for rules in calibration["rules"].values():
        assert (
            rules["both_hold"]
            + rules["neither_holds"]
            + rules["dev_only_holds"]
            + rules["val_cal_only_holds"]
            == calibration["n_direction_pairs"]
        )
        assert (
            rules["n_direction_pairs_disagreeing"]
            == rules["dev_only_holds"] + rules["val_cal_only_holds"]
        )
    scan = calibration["gamma_scan_transfer"]
    assert scan["n_scan_direction_pairs"] == len(MANIFEST["gamma_geometry"]["cells"]) // len(
        MANIFEST["directions"]
    )
    assert (
        scan["n_identical_exact_geometry"] <= scan["n_identical_open_interval_relation_sequences"]
    )
    assert scan["n_identical_exact_geometry"] <= scan["n_identical_transition_gamma_sequences"]
    assert (
        scan["n_both_change_over_gamma"]
        + scan["n_exactly_one_changes_over_gamma"]
        + scan["n_neither_changes_over_gamma"]
        == scan["n_scan_direction_pairs"]
    )
    assert len(scan["by_variant_carrier"]) == len(MANIFEST["variants"]) * len(MANIFEST["carriers"])
    assert "not independent replications" in calibration["reading_rule"]


def test_prototype_carrier_robustness_is_rectangular_and_recomputed_from_the_rows():
    prototype = MANIFEST["prototype_carrier_robustness"]
    assert prototype == sens.prototype_robustness(ROWS)
    carrier_choice = prototype["carrier_choice"]
    assert carrier_choice["n_cells"] == len(ROWS) // len(MANIFEST["carriers"])
    assert (
        carrier_choice["n_cells_with_one_loss_relation_across_carriers"]
        + carrier_choice["n_cells_with_more_than_one_loss_relation_across_carriers"]
        == carrier_choice["n_cells"]
    )
    assert (
        sum(carrier_choice["loss_relation_diversity_counts"].values()) == carrier_choice["n_cells"]
    )
    assert (
        sum(carrier_choice["unanimous_loss_relation_counts"].values())
        == carrier_choice["n_cells_with_one_loss_relation_across_carriers"]
    )
    for rules in carrier_choice["rules"].values():
        assert rules["all_hold"] + rules["none_hold"] + rules["mixed"] == carrier_choice["n_cells"]
        assert rules["n_cells_uniform"] == rules["all_hold"] + rules["none_hold"]
    assert len(prototype["carrier_pair_discordance"]) == len(MANIFEST["variants"]) * (
        len(MANIFEST["carriers"]) * (len(MANIFEST["carriers"]) - 1) // 2
    )
    expected_cells = (
        len(MANIFEST["directions"]) * len(MANIFEST["fees_brl"]) * len(MANIFEST["coefficient_pairs"])
    )
    assert {row["n_comparison_cells"] for row in prototype["carrier_pair_discordance"]} == {
        expected_cells
    }
    candidate = prototype["candidate_prototype_comparison"]
    assert candidate["n_matched_cells"] == len(ROWS) // len(MANIFEST["variants"])
    assert (
        candidate["n_same_loss_relation"] + candidate["n_loss_relation_differs"]
        == candidate["n_matched_cells"]
    )
    assert (
        sum(row["n_matched_cells"] for row in candidate["loss_relation_pair_counts"])
        == candidate["n_matched_cells"]
    )
    assert len(candidate["by_carrier"]) == len(MANIFEST["carriers"])
    assert "not evidence of correctness" in prototype["reading_rule"]


def test_redesign_numeric_cross_checks_are_rectangular_exact_and_clean():
    numeric = MANIFEST["cross_checks"]["redesign_numeric_cross_checks"]
    expected_copies = (
        len(MANIFEST["variants"]) * len(MANIFEST["carriers"]) * len(MANIFEST["directions"])
    )
    expected_controls = len(MANIFEST["variants"]) * len(MANIFEST["directions"])
    assert numeric["n_copy_cells_compared_with_number_channel_redesign"] == expected_copies
    assert numeric["n_control_envelopes_compared_with_number_channel_redesign"] == expected_controls
    assert numeric["copy_value_mismatches"] == []
    assert numeric["copy_count_mismatches"] == []
    assert numeric["control_value_mismatches"] == []
    assert numeric["control_count_mismatches"] == []
    assert numeric["n_copy_field_counts_compared"] > 0
    assert numeric["n_control_field_count_ranges_compared"] > 0
    assert "rounded to four decimal places" in numeric["rounding_rule"]


def _efl(signs: dict, c_under: str, c_over: str, fee: str) -> Fraction:
    total = (
        Fraction(c_under) * Fraction(signs["under_over_value_exact"])
        + Fraction(c_over) * Fraction(signs["over_over_value_exact"])
        + Fraction(fee) * Fraction(signs["abstained_inverse_value_exact"])
    )
    return total * sens.BPS / signs["n_items"]


def test_stored_exact_efl_and_loss_relation_follow_from_the_stored_sign_totals():
    pairs = {row["id"]: row for row in MANIFEST["coefficient_pairs"]}
    samples = []
    wanted_profiles = sorted({row["profile"] for row in MANIFEST["coefficient_pairs"]})
    for profile in wanted_profiles:
        row = next(r for r in ROWS if r["profile"] == profile)
        samples.append(row)
    samples.append(next(r for r in ROWS if r["loss_relation"] != "within_the_draws"))
    for row in samples:
        direction = MANIFEST["answer_sign_totals"][row["variant"]]["directions"][
            row["target_split"]
        ]
        copy_signs = direction["copies"][row["carrier"]]
        pair = pairs[row["coefficient_pair"]]
        mine = _efl(copy_signs, pair["c_under"], pair["c_over"], row["fee_brl"])
        assert Fraction(row["copy_efl_bps_exact"]) == mine
        control_values = [
            _efl(draw, pair["c_under"], pair["c_over"], row["fee_brl"])
            for draw in direction["control"]["draws"]
        ]
        assert len(control_values) == MANIFEST["n_control_draws"]
        assert sens.relation(mine, min(control_values), max(control_values)) == row["loss_relation"]
        assert Fraction(row["copy_minus_control_draw_0_bps_exact"]) == mine - control_values[0]


def test_static_count_rules_and_aggregate_counts_are_internally_consistent():
    rows = ROWS
    for row in rows[::997]:
        direction = MANIFEST["answer_sign_totals"][row["variant"]]["directions"][
            row["target_split"]
        ]
        copy_signs = direction["copies"][row["carrier"]]
        ranges = direction["control"]["count_ranges"]
        rules = sens.count_rules(
            sens.AnswerSigns(
                n_items=copy_signs["n_items"],
                n_answered=copy_signs["n_answered"],
                n_exact=copy_signs["n_exact"],
                n_under=copy_signs["n_under"],
                n_over=copy_signs["n_over"],
                n_self_abstained=copy_signs["n_self_abstained"],
                amount_hits=copy_signs["amount_hits"],
                fields=tuple(sorted(copy_signs["fields"].items())),
                under_over_value=Fraction(copy_signs["under_over_value_exact"]),
                over_over_value=Fraction(copy_signs["over_over_value_exact"]),
                abstained_inverse_value=Fraction(copy_signs["abstained_inverse_value_exact"]),
            ),
            ranges,
        )
        assert row["fields_above_every_draw"] == rules["fields_above_every_draw"]
        assert row["fields_below_every_draw"] == rules["fields_below_every_draw"]
        assert row["rule_f_counts_only_holds"] == rules["rule_f_counts_only_holds"]
    for block in MANIFEST["summary"]["loss_enumeration_groups"]:
        subset = [
            row
            for row in rows
            if (row["variant"], row["carrier"], row["target_split"], row["fee_brl"])
            == (block["variant"], block["carrier"], block["target_split"], block["fee_brl"])
        ]
        assert len(subset) == block["n_coefficient_pairs"]
        assert sum(r["rule_s_two_sided_holds"] for r in subset) == block["n_rule_s_two_sided_holds"]


_ALLOWED = re.compile(
    r"D0\d\d|D1\d\d|D2\d\d|\bT[1-7]\b|\b[BEF]\d{1,2}\b|issues? \d+|section \d+|sha256|(?m:^\d+\. )"
)


def test_hand_written_text_carries_no_figure():
    start = DOC.index(sens.BLOCK_BEGIN)
    end = DOC.index(sens.BLOCK_END) + len(sens.BLOCK_END)
    hand = DOC[:start] + DOC[end:]
    left = re.findall(r"[^\n]*\d[^\n]*", _ALLOWED.sub("", hand))
    assert not left, f"a figure typed outside the generated block: {left[:3]}"
    assert re.search(r"\d", _ALLOWED.sub("", hand + "\nthe rule held on 9 keys\n"))
