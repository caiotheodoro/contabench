"""The renewal design of the Guard G-b evidence (ISSUES.md issue 22, DECISIONS.md D152).

No test here builds an item of `test_frozen` or uses its seed under another split's name. The
design manifest is rebuilt once and compared whole; the comparison with the evidence commit
is recomputed where that commit is in the clone; in a tree without it (a named-defect copy has
no `.git`) the rebuild is held to the committed design with the one flag that says so.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest
from history import missing_history

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import gb_renewal_design as design  # noqa: E402

from contabench import frozen  # noqa: E402
from contabench.audit import leak_protocol as lp  # noqa: E402
from contabench.generators import suite  # noqa: E402

COMMITTED_TEXT = (ROOT / design.MANIFEST_REL).read_text(encoding="utf-8")
COMMITTED = json.loads(COMMITTED_TEXT)


@pytest.fixture(scope="module")
def rebuilt() -> dict:
    return design.build(COMMITTED)


def _as_a_tree_without_the_commit_gives_it(committed: dict) -> str:
    """The committed design as a rebuild gives it where the evidence commit cannot be read.

    A shallow clone, a `git archive` export and the copies `scripts/named_defects.py` and
    `scripts/statute_mutants.py` make have no such commit. The script carries the committed
    comparison there and says it did not recompute it (`staleness`), so one flag differs and
    nothing else may (D120, D160).
    """
    stated = copy.deepcopy(committed)
    stated["staleness"]["at_the_evidence_commit"]["recomputed_in_this_run"] = False
    return design.render(stated)


def test_the_committed_design_is_what_the_tree_gives(rebuilt: dict) -> None:
    expected = COMMITTED_TEXT
    if not rebuilt["staleness"]["at_the_evidence_commit"]["recomputed_in_this_run"]:
        # The next test skips here, and fails in CI, where full history is checked out.
        expected = _as_a_tree_without_the_commit_gives_it(COMMITTED)
        assert expected != COMMITTED_TEXT
    assert design.render(rebuilt) == expected, "run make gb-renewal-design"
    doc = (ROOT / design.DOC_REL).read_text(encoding="utf-8")
    assert design.spliced(doc, design.document_block(rebuilt)) == doc
    assert design.expectation_problems(rebuilt) == []


def test_the_comparison_with_the_evidence_commit_was_recomputed(rebuilt: dict) -> None:
    then = rebuilt["staleness"]["at_the_evidence_commit"]
    if not then["recomputed_in_this_run"]:
        missing_history(f"commit {then['commit']} is not in this clone")
    assert COMMITTED["staleness"]["at_the_evidence_commit"]["recomputed_in_this_run"] is True
    assert then["rebuild_is_the_recorded_one"] is True


def test_the_design_says_what_it_is_not() -> None:
    assert COMMITTED["statement"] == {
        "test_frozen_built": False,
        "frozen_seed_used": False,
        "probe_run": False,
        "model_calls": 0,
        "measures_guard_gb": False,
    }
    assert COMMITTED["stand_ins"]["measures_test_frozen"] is False
    assert COMMITTED["staleness"]["usable_at_freeze"] is False


def test_no_stand_in_uses_a_split_seed_and_the_refusal_precedes_the_generator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert not set(design.stand_in_seeds()) & set(suite.SPLIT_SEEDS.values())
    calls: list[str] = []
    monkeypatch.setattr(
        suite, "generate_full_split", lambda *a, **k: calls.append("called") or ([], [])
    )
    for split, seed in (
        ("dev", suite.SPLIT_SEEDS[frozen.FROZEN_SPLIT]),
        ("val_cal", suite.SPLIT_SEEDS["dev"]),
        (frozen.FROZEN_SPLIT, design.STAND_IN_FIRST_SEED),
    ):
        with pytest.raises(design.RenewalDesignError):
            design.stand_in(split, seed)
    with pytest.raises(design.RenewalDesignError):
        design.public_split(frozen.FROZEN_SPLIT)
    assert calls == []


def test_the_script_names_the_frozen_split_only_through_the_guard() -> None:
    source = (ROOT / "scripts" / "gb_renewal_design.py").read_text(encoding="utf-8")
    code = "\n".join(line for line in source.splitlines() if not line.lstrip().startswith("#"))
    assert '"test_frozen"' not in code and "'test_frozen'" not in code
    assert "frozen_access" not in code and "authorize(" not in code
    assert "run_authorized_probe" not in code and "run_leak_probe" not in code


def test_seed_equivalence_is_read_between_public_splits_only() -> None:
    eq = COMMITTED["seed_equivalence"]
    assert eq["frozen_seed_used_here"] is False
    assert set(eq["comparisons"]) == {
        "dev_generator_at_the_seed_of_val_cal",
        "val_cal_generator_at_the_seed_of_dev",
    }


def test_planted_repeats_and_instrument_rows_are_as_expected() -> None:
    planted, rows = COMMITTED["planted_stand_in"], COMMITTED["instrument_controls"]
    assert planted["decision_tuple_overlap_counted"] == planted["decision_tuple_overlap_expected"]
    assert planted["exact_sha256_overlap_counted"] == planted["exact_sha256_overlap_expected"]
    assert planted["clean_stand_in_counts"] == dict.fromkeys(lp.GATED_EVIDENCE_KEYS, 0)
    assert all(r["refused"] and not r["generator_called"] for r in planted["refusals"])
    assert rows["n_as_expected"] == rows["n_rows"] == 7 * len(design.CONTROLS)
    counted = [r for r in rows["rows"] if r["gate_has_to_count_it"]]
    assert counted and all(
        r["decision_tuple_repeats_counted"] == r["n_items_edited"] > 0 for r in counted
    )


def test_the_committed_record_is_undecided_and_stands() -> None:
    record = json.loads((ROOT / design.RECORD_REL).read_text(encoding="utf-8"))
    assert record == design.undecided_record()
    assert design.tree_record_problems() == []
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert [g for g in frozen.standing_authorizations(decisions) if g[1] == "leak_probe"] == []


def test_record_controls_hold_and_each_refusal_names_its_reason() -> None:
    controls = design.record_controls()
    assert controls == COMMITTED["decision_record"]["controls"]
    assert controls["n_as_expected"] == controls["n_rows"]
    for row in controls["rows"]:
        assert row["stands"] is row["has_to_stand"], row["record"]


def test_a_decided_record_does_not_stand_on_this_tree() -> None:
    """Filling the record is not enough: the entry it names must hold a standing grant."""
    record = design.undecided_record()
    record["status"] = "decided"
    record["choices"] = {key: allowed[0] for key, allowed in design.RECORD_CHOICES.items()}
    record["decision"] = "D058"
    record["bound_to"] = dict.fromkeys(design.BOUND_KEYS, "0" * 64)
    record["decided_on"] = "2027-01-01"
    problems = design.record_problems(
        record,
        decisions_text=(ROOT / "DECISIONS.md").read_text(encoding="utf-8"),
        engine_sha256="0" * 64,
        design_sha256="0" * 64,
        ledger=json.loads((ROOT / lp.ACCESS_LOG_REL).read_text(encoding="utf-8")),
        evidence_sha256="0" * 64,
    )
    assert any("no standing authorization" in p for p in problems)


def test_the_targets_exist_and_are_not_steps_of_validate() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ("gb-renewal-design", "gb-renewal-design-check", "gb-renewal-record-check"):
        assert f"\n{target}:" in makefile
    validate = next(line for line in makefile.splitlines() if line.startswith("validate:"))
    assert "gb-renewal" not in validate
