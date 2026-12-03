"""Residuals of the wave-3 verification, each held by a test (DECISIONS.md D101).

Three kinds of test are here. A gate on the named-defect accounting, so that a test which fails
on every planted defect cannot be counted as a test that states a rule. Limits written down as
limits: what the authorization reader of `contabench.frozen` still grants, pinned so that a
change to it is made on purpose and in an entry. And two readings of the loss that the public
splits do not reach, held so that a split which reaches them is noticed (the first of them
is refused since D110).

No test here builds an item of `test_frozen`, calls a model or reads a key.
"""

from __future__ import annotations

import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import pytest

from contabench import frozen
from contabench.eval.loss import FISCAL_PROFILES, efl_bps_item
from contabench.generators.suite import generate_full_split
from contabench.validators import review_pack as review_pack_module
from contabench.validators import review_score

ROOT = Path(__file__).resolve().parents[1]
HEAD = "## 2026-12-09 — D900: An Entry Written for a Test\n\n- **Decision:** none.\n"
LINE = f"{frozen.MARKER}: D900 leak_probe"


def _named_defects():
    spec = importlib.util.spec_from_file_location(
        "_w3r_named_defects", ROOT / "scripts" / "named_defects.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- named-defect accounting ---------------------------------------------------------------


def test_a_test_that_fails_on_every_named_defect_is_listed_as_a_gate() -> None:
    """The defects sit in five files and break unrelated rules. A prior test that fails on all
    of them reads the bytes of the tree, not a rule, and a report that counts it as behaviour
    overstates what the suite states. A rerun that adds such a test fails here until the test
    is listed in `BYTE_CHANGE_GATES`."""
    module = _named_defects()
    report = json.loads(module.REPORT.read_text(encoding="utf-8"))
    rows = report["defects"]
    assert len({row["file"] for row in rows}) >= 5
    on_every_row = set.intersection(*(set(row["prior_suite_failing_tests"]) for row in rows))
    assert on_every_row <= set(module.BYTE_CHANGE_GATES), sorted(
        on_every_row - set(module.BYTE_CHANGE_GATES)
    )
    assert len(set(module.BYTE_CHANGE_GATES)) == len(module.BYTE_CHANGE_GATES)


def test_every_listed_gate_is_a_test_of_the_tree() -> None:
    """A gate renamed or deleted would stop being discounted without anyone noticing."""
    for node in _named_defects().BYTE_CHANGE_GATES:
        rel, name = node.split("::")
        assert f"def {name}(" in (ROOT / rel).read_text(encoding="utf-8"), node


# --- the authorization reader: what it refuses, and two limits ------------------------------


@pytest.mark.parametrize(
    "body",
    [
        f"- The line `{LINE}` would grant; this sentence does not.\n",
        f"> - **Access:** `{LINE}`\n",
        f"```\n{LINE}\n```\n",
        f"<!-- {LINE} -->\n",
    ],
)
def test_text_that_only_holds_the_line_grants_nothing(body: str) -> None:
    assert frozen.standing_authorizations(HEAD + body) == []


@pytest.mark.parametrize(
    ("limit", "body"),
    [
        ("a line of its own between the delimiters of an HTML comment", f"<!--\n{LINE}\n-->\n"),
        ("a line indented as a code block", f"\n    {LINE}\n"),
    ],
)
def test_two_forms_no_rendered_page_shows_as_a_grant_grant_nothing(limit: str, body: str) -> None:
    """The lane of D101 pinned both as limits the reader still granted on. The reader of D094,
    merged before it, refuses both, so the pin is turned round here (DECISIONS.md D102)."""
    assert frozen.standing_authorizations(HEAD + body) == [], limit


def test_the_committed_decisions_hold_no_marker_line_in_either_form() -> None:
    text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    reading = frozen.read_decisions(text)
    assert reading.grants == () and reading.revocations == {}
    in_comment = False
    for line in text.splitlines():
        in_comment = (in_comment or "<!--" in line) and "-->" not in line
        own_line = frozen._OWN_LINE.fullmatch(line) is not None
        assert not (own_line and (in_comment or line[:1] in " \t")), line


# --- the reviewer kind ---------------------------------------------------------------------


def _load_review_tests():
    spec = importlib.util.spec_from_file_location(
        "_w3r_review_pack_tests", ROOT / "tests" / "test_review_pack.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_review_tests = _load_review_tests()


@pytest.fixture(scope="module")
def review_population():
    return review_pack_module.population_items()


@pytest.fixture(scope="module")
def review_pack(review_population):
    return review_pack_module.build_review_pack(review_population)


def test_an_attesting_reviewer_who_is_not_a_professional_does_not_open_the_gate(
    review_pack, review_population
) -> None:
    """The kind is read, not only the attestation (DECISIONS.md D101). Dropping the comparison
    with `professional` in `build_report` left every review test passing: no fixture attested
    blind work under another kind. On fixture answers relabelled in memory; not a review.

    The lane wrote this test in `tests/test_review_pack.py`. It is here since D102, so that the
    three older review files stay the ones the planting record of D088 was made with."""
    relabelled = {}
    for slot in ("A", "B"):
        data = _review_tests._scripted(review_pack, review_population, slot)
        data["reviewer"].update(reviewer_kind="professional", attests_blind_and_independent=True)
        relabelled[slot] = data
    for slots in (("A",), ("B",), ("A", "B")):
        for slot in ("A", "B"):
            kind = "scripted_test_fixture" if slot in slots else "professional"
            relabelled[slot]["reviewer"]["reviewer_kind"] = kind
        report = review_score.build_report(
            review_pack,
            review_population,
            {s: _review_tests._text(d) for s, d in relabelled.items()},
            None,
            "",
        )
        assert not report["gate"]["checks"]["professional_reviewers_attesting_blind"], slots
        assert not report["gate"]["passed"], slots
        assert report["evidence_status"] == "not_a_professional_review", slots


# --- two readings of the loss the public splits do not reach --------------------------------


@pytest.mark.parametrize("split", ["dev", "val_cal"])
def test_no_public_item_has_a_base_on_which_a_loss_is_refused(split: str) -> None:
    """Until D110 `efl_bps_item` returned 0.0 for a transaction value that is zero or negative,
    whatever the loss; it raises now, and so does the row builder of the selective readings.
    No item of the public splits has such a value, so no committed figure moved; on
    `test_frozen` an item that has one stops the scoring instead of costing nothing."""
    with pytest.raises(ValueError, match="positive base"):
        efl_bps_item(Decimal("175.00"), Decimal("0.00"))
    items, _trajectories = generate_full_split(split, n_per_family=100)
    assert [it.task_id for it in items if it.transaction_value_brl <= 0] == []


def test_the_two_profiles_that_name_24_months_of_selic_do_not_price_it_alike() -> None:
    """Recorded, not corrected (ISSUES.md issue 31). `audit_strict_selic` adds 0.30 of the tax
    to `audit_strict` for 24 months of interest. `risk_adjusted` is cited as an audit
    probability of 0.30 with the same interest, and 0.30 of 2.05 is 0.615, not its 0.60. No
    committed text derives either figure; the values are the registered ones and stay."""
    strict = FISCAL_PROFILES["audit_strict"].c_under
    with_interest = FISCAL_PROFILES["audit_strict_selic"].c_under
    risk = FISCAL_PROFILES["risk_adjusted"]
    assert "24m SELIC" in FISCAL_PROFILES["audit_strict_selic"].citation
    assert "p_audit=0.30 + 24m SELIC" in risk.citation
    assert with_interest - strict == Decimal("0.30")
    assert Decimal("0.30") * with_interest == Decimal("0.6150")
    assert risk.c_under == Decimal("0.60")
