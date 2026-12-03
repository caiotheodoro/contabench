"""Residuals of the wave-3 verification, each held by a test (DECISIONS.md D101).

Three kinds of test are here. A gate on the named-defect accounting, so that a test which fails
on every planted defect cannot be counted as a test that states a rule. Limits written down as
limits: what the authorization reader of `contabench.frozen` still grants, pinned so that a
change to it is made on purpose and in an entry. And two readings of the loss that the public
splits do not reach, held so that a split which reaches them is noticed.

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
def test_two_forms_no_rendered_page_shows_as_a_grant_are_still_read_as_one(
    limit: str, body: str
) -> None:
    """Limits, not requirements (ISSUES.md issue 22). A Markdown renderer hides the first and
    shows the second as code; the reader grants on both. Nothing in `DECISIONS.md` has either
    form (next test). Whoever closes this changes `frozen.py`, this test and the entry."""
    assert frozen.standing_authorizations(HEAD + body) == [("D900", "leak_probe")], limit


def test_the_committed_decisions_hold_no_marker_line_in_either_form() -> None:
    text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    reading = frozen.read_decisions(text)
    assert reading.grants == () and reading.revocations == {}
    in_comment = False
    for line in text.splitlines():
        in_comment = (in_comment or "<!--" in line) and "-->" not in line
        own_line = frozen._OWN_LINE.fullmatch(line) is not None
        assert not (own_line and (in_comment or line[:1] in " \t")), line


# --- two readings of the loss the public splits do not reach --------------------------------


@pytest.mark.parametrize("split", ["dev", "val_cal"])
def test_no_public_item_has_a_base_on_which_a_loss_reads_as_zero(split: str) -> None:
    """`efl_bps_item` returns 0.0 for a transaction value that is zero or negative, whatever
    the loss. No item of the public splits has one, so no committed figure passes through
    that branch; on `test_frozen` this is not measured."""
    assert efl_bps_item(Decimal("175.00"), Decimal("0.00")) == 0.0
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
