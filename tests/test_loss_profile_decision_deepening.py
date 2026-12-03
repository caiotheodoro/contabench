"""The loss-profile decision evidence read further (DECISIONS.md D139, ISSUES.md issue 31).

It keeps the arms, levels and arithmetic of D127 and decides nothing. These tests hold the
committed manifest and document to the tree, the bootstrap to the scorer's, the reversal list
to D127's, and the adoption table to the files it names.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from contabench.eval.loss import CPA_COST_GRID, FISCAL_PROFILES, cluster_bootstrap_mean
from contabench.generators.suite import generate_full_split

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def script():
    name = "loss_profile_decision_deepening"
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def built(script):
    before = {name: profile.model_dump() for name, profile in FISCAL_PROFILES.items()}
    manifest = script.build()
    after = {name: profile.model_dump() for name, profile in FISCAL_PROFILES.items()}
    assert before == after, "the build changed a registered profile"
    return manifest


@pytest.fixture(scope="module")
def committed(script):
    return json.loads(script.MANIFEST.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def dev_arms(script):
    dev = generate_full_split("dev", seed=42)[0]
    val = generate_full_split("val_cal", seed=137)[0]
    return script.sens.build_arms(dev, val)


def test_committed_manifest_and_document_are_what_the_tree_builds(script, built):
    assert script.MANIFEST.read_text(encoding="utf-8") == script.render(built)
    assert script.DOC.read_text(encoding="utf-8") == script.document(built)


def test_it_decides_and_recommends_nothing(script, committed):
    assert committed["decides"] == [] and committed["recommends"] == []
    assert committed["calls_no_model"] is True
    assert committed["builds_no_test_frozen_item"] is True
    assert committed["changes_no_profile"] is True
    assert set(committed["by_split"]) == {"dev", "val_cal"}
    source = (ROOT / "scripts" / "loss_profile_decision_deepening.py").read_text(encoding="utf-8")
    code = source.split('"""', 2)[2]
    for word in ("openrouter", "run_arm", "authorize", "requests", "httpx", "urllib"):
        assert word not in code
    assert '"test_frozen"' not in code
    assert "write_text" not in code.replace("path.write_text(text", "")
    text = script.DOC.read_text(encoding="utf-8")
    assert "**It decides nothing, recommends no level and changes no profile.**" in text
    for line in ("SIGNS-CLOSURE-GATE", "SIGNS-H4", "RECORDS-PAPER-CHOICE"):
        assert line not in text
    for word in ("recommended", "should adopt", "we choose"):
        assert word not in text


def test_bootstrap_is_the_scorers(script, dev_arms):
    """Same seed and resamples: the interval of `Boot` is `cluster_bootstrap_mean`'s."""
    sens = script.sens
    pairs = script.Pairs(dev_arms)
    coef = (FISCAL_PROFILES["audit_strict"].c_under, FISCAL_PROFILES["audit_strict"].c_over)
    boot = script.Boot(pairs.clusters, sens.BOOTSTRAP_SEED, sens.BOOTSTRAP_RESAMPLES, False)
    for x, y in (("stale_law", "always_abstain"), ("schema_only", "flag_everything")):
        values = pairs.values(x, y, coef, sens.PRIMARY_FEE)
        mine = boot.interval(values)
        theirs = cluster_bootstrap_mean(
            values, pairs.clusters, n_resamples=sens.BOOTSTRAP_RESAMPLES, seed=sens.BOOTSTRAP_SEED
        )
        assert (mine["mean_bps"], mine["ci_low"], mine["ci_high"]) == (
            theirs["mean"],
            theirs["ci_low"],
            theirs["ci_high"],
        )
        assert mine == sens._paired_interval(dev_arms, x, y, coef)
        assert boot.n_clusters == theirs["n_clusters"]
    by_item = script.Boot(pairs.clusters, 1, 10, True)
    assert by_item.n_clusters == len(pairs.clusters)


def test_reversal_list_and_scorer_seed_reading_are_those_of_d127(script, committed):
    d127 = json.loads(script.sens.MANIFEST.read_text(encoding="utf-8"))
    for split, block in committed["by_split"].items():
        theirs = d127["by_split"][split]["h5_registered"]["reversed_pairs_with_intervals"]
        mine = block["bootstrap"]["reversals"]
        assert [(r["pair"], r["rungs"]) for r in mine] == [(r["pair"], r["rungs"]) for r in theirs]
        assert [r["both_exclude_zero_at_the_scorer_seed"] for r in mine] == [
            r["both_exclude_zero_with_opposite_signs"] for r in theirs
        ]
        first = block["bootstrap"]["settings"][0]
        assert block["bootstrap"]["n_significant_by_setting"][first]["both_exclude_zero"] == sum(
            r["both_exclude_zero_with_opposite_signs"] for r in theirs
        )
        ladders = block["h5_readings_at_the_registered_profiles"]["ladders"]
        for listed in ("left_out", "listed"):
            row = next(
                r
                for r in ladders
                if r["arms"] == "all_ten"
                and r["risk_adjusted"] == listed
                and r["fee_brl"] == committed["primary_fee_brl"]
            )
            ref = d127["by_split"][split]["h5_registered"][listed]
            assert row["tau_accuracy_efl"] == ref["tau_accuracy_efl"]
            assert row["n_reversals_between_rungs"] >= ref["n_pairs_reversed_between_rungs"]


def test_h5_reading_counts_add_up(committed):
    for block in committed["by_split"].values():
        h5 = block["h5_readings_at_the_registered_profiles"]
        rows = h5["readings"]
        assert h5["n_readings"] == len(rows)
        assert h5["n_supported"] == sum(r["h5_reads_supported"] for r in rows)
        for row in rows:
            assert row["h5_reads_supported"] == (
                row["monotone_holds"] and row["has_a_significant_reversal"]
            )
        for cells in h5["by_dimension"].values():
            assert sum(c["n"] for c in cells.values()) == len(rows)
            assert sum(c["supported"] for c in cells.values()) == h5["n_supported"]
        assert not any(r["monotone_holds"] for r in rows if r["monotone"] == "strictly") or any(
            ladder["strictly"] for ladder in h5["ladders"]
        )


def test_interactions_cover_every_reachable_pair(script, committed, dev_arms):
    sens = script.sens
    levels = sens.load_levels(json.loads(sens.DERIVATION.read_text(encoding="utf-8")))
    reachable: dict[str, set] = {name: set() for name in sens.PROFILE_ORDER}
    for scenario in sens.all_scenarios(levels):
        for name, coef in sens.coefficients(scenario, levels).items():
            reachable[name].add(coef)
    block = committed["by_split"]["dev"]["interactions"]
    for name in sens.PROFILE_ORDER:
        assert block[name]["n_coefficient_pairs"] == len(reachable[name])
        row = block[name]
        assert row["n_combinations_of_two_or_more_choices"] == (
            row["n_in_which_the_reversals_are_the_union_of_the_single_ones"]
            + len(row["combinations_that_are_not_the_union"])
        )
    assert block["symmetric_l1"]["choices_that_move_it"] == []
    # one listed combination, recomputed from the arms
    registered = sens.coefficients(sens.REGISTERED, levels)
    for name, row in block.items():
        for combo in row["combinations_that_are_not_the_union"][:1]:
            coef = sens.coefficients({**sens.REGISTERED, **combo["levels"]}, levels)[name]
            joint = {tuple(p) for p in sens.reversed_pairs(dev_arms, registered[name], coef)}
            singles = set()
            for choice, level in combo["levels"].items():
                one = sens.coefficients({**sens.REGISTERED, choice: level}, levels)[name]
                singles |= {tuple(p) for p in sens.reversed_pairs(dev_arms, registered[name], one)}
            assert sorted(joint - singles) == sorted(
                tuple(p) for p in combo["reversed_only_together"]
            )


def test_fee_grid_is_the_contracts_and_the_abstainer_moves_with_it(script, committed, dev_arms):
    assert committed["fees_brl"] == [str(f) for f in CPA_COST_GRID]
    assert committed["primary_fee_brl"] == "150.00"
    assert "R\\$ 50}, \\text{R\\$ 150}, \\text{R\\$ 300}" in script.CONTRACTS.read_text("utf-8")
    block = committed["by_split"]["dev"]["fee_and_the_abstainer"]["audit_strict"]
    coef = (FISCAL_PROFILES["audit_strict"].c_under, FISCAL_PROFILES["audit_strict"].c_over)
    for fee in CPA_COST_GRID:
        order = script.sens.order(dev_arms, coef, fee)
        assert block["rank_of_the_abstainer_by_fee"][str(fee)] == order.index("always_abstain") + 1
    for arm, fee in block["fee_brl_at_which_it_ties_each_arm"].items():
        low, high = Decimal(fee) - Decimal("0.02"), Decimal(fee) + Decimal("0.02")
        below = dev_arms[arm].efl(coef, low) - dev_arms["always_abstain"].efl(coef, low)
        above = dev_arms[arm].efl(coef, high) - dev_arms["always_abstain"].efl(coef, high)
        assert below > 0 > above


def test_adoption_table_reads_the_files_it_names(script, committed):
    ad = committed["adoption"]
    loss = script.LOSS_PY.read_text(encoding="utf-8").splitlines()
    contracts = script.CONTRACTS.read_text(encoding="utf-8").splitlines()
    prereg = script.PREREG.read_text(encoding="utf-8").splitlines()
    for name, profile in FISCAL_PROFILES.items():
        typed = ad["typed_profiles"][name]
        assert f'"{profile.c_under}"' in loss[typed["c_under"]["line"] - 1]
        assert f'"{profile.c_over}"' in loss[typed["c_over"]["line"] - 1]
        assert profile.citation in loss[typed["citation"]["line"] - 1]
        assert contracts[ad["contract_rows"][name]["line"] - 1].startswith(f"| `{name}`")
    assert prereg[ad["pre_registration"]["h5_line"] - 1].startswith("- **H5 ")
    fp = ad["fingerprints"]
    assert fp["in_the_gold_engine_fingerprint"] is True
    assert fp["in_the_rfb_receipt_fingerprint"] is False
    assert fp["generator_or_rule_files_importing_the_loss_module"] == []
    seen = set()
    for row in ad["levels"]:
        seen.add(row["choice"])
        assert row["rfb_receipt_invalidated"] is False and row["gold_hash_moves"] is False
        assert row["engine_fingerprint_moves"] == bool(row["profiles_moved"])
        assert row["primary_endpoint_moves"] == ("audit_strict" in row["profiles_moved"])
        for fig in row["committed_efl_means_that_move"]["figures"]:
            assert fig["profile"] in row["profiles_moved"]
            assert abs(
                Fraction(str(fig["committed"])) - Fraction(fig["recomputed_registered"])
            ) < Fraction(2, 10_000)
            assert fig["under_the_level"] != fig["recomputed_registered"]
    assert seen == set(script.sens.CHOICES)
    listing = next(r for r in ad["levels"] if r["choice"] == "h5_lists_risk_adjusted")
    assert listing["profiles_moved"] == [] and listing["commands_after_it"] == []
    assert listing["h5_asymmetries"]["changes"] is True
    principal = next(r for r in ad["levels"] if r["choice"] == "principal")
    assert "MEASUREMENT_CARD.json" in principal["committed_efl_means_that_move"]["by_file"]
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for row in ad["commands"]:
        if row["command"].startswith("make "):
            assert f"\n{row['command'].split()[1]}:" in makefile, row["command"]
        else:
            assert (ROOT / row["command"].split()[0]).is_file()
