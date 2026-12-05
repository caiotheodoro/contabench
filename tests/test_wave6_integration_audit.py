"""Findings of a hostile pass over `5986e38` and the wave-6 verifier's report (DECISIONS.md D154).

Four things, each read from committed files or from the engine and none from a typed count.

1. The statute-mutant report counts M07 (the IBS factor of 2031) as killed by a behaviour test.
   The one test that fails on it besides a listed regeneration gate compares the wording of
   `CONTRACTS.md` with the engine's own constant; the test beside it that charges the rate takes
   the factor from the function the mutant changes. The rate is charged here from the factor as
   `CONTRACTS.md` prints it.
2. The failed hosted runs of merged commits that are ledger rows and neither observations nor
   justified in the closed justification file are not four commits of wave 6: read over the
   whole history they are the commits listed below, and one run listed as `cancelled` had a
   failed job. The tests of D104 and D121 read one wave each.
3. D138 says two generated files "each hold a hash of" the CI receipt. One does. The other
   lists the receipt because the receipt holds the engine fingerprint.
4. Rows of the committed mutant report that rest on a single test are named by the report, not
   by this file: the test only holds that a killed row has a test that is not a listed gate.

No test here builds an item of `test_frozen`, calls a model, reads a key or uses the network.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from decimal import Decimal
from pathlib import Path

import pytest
from history import missing_history

from contabench.rules.transition import reform_nominal_rates_pp
from contabench.schema import (
    COUNTERFACTUAL_SENATE_HIGH,
    COUNTERFACTUAL_SENATE_LOW,
    OFFICIAL_BASELINE_SCHEDULE,
    q_aliq_pp,
)

ROOT = Path(__file__).resolve().parents[1]
WAVE6_HEAD = "5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a"
RECEIPT = ROOT / "data/manifests/ci_receipt.json"
LEDGER = ROOT / "data/manifests/ci_evidence/runs_ledger.json"
JUSTIFICATIONS = ROOT / "data/manifests/ci_merged_run_justifications.json"

# Every commit of the history of `5986e38` whose hosted run did not conclude `success` and
# which the receipt of `5986e38` does not hold as an observation. A commit leaves this set by
# becoming an observation; none may join it.
LEDGER_ONLY_NOT_SUCCESS = {
    "23ad399a4f6214640626816762acd79d4a77b373",  # wave 0, merge-is-gold: failure
    "13035a234a049173f0fd46e5c86161949108e17e",  # wave 0, goldfix-base: failure
    "18dcf85d3263d0e402738213c2fd45bb88233631",  # wave 0, recollect-qwen: failure
    "2d8238d62cd210a646feaf79abda2804df597ac4",  # wave 0, recollect-deepseek: failure
    "d44017261bbedf219052e893e7610b6c11556190",  # wave 0, recollect-glm: failure
    "95465d75e513bd833f378b6e0b5985589a9d890c",  # wave 0, closure: failure
    "b43c7cb037b1f61fb2f6f6c91bbfa94ef30e7a75",  # wave 1, reviewer-pack-infrastructure: failure
    "2eaf977866ce1d18198c2b92896f2592b573609b",  # wave 1, cst-official-source-audit: failure
    "856f7060551d217c5e34213843176cb04f32bcbe",  # wave 1, simples-resolution-corpus: failure
    "a5b547e1eda5d19b259d6bef46a732befa144056",  # wave 2, wave-1 audit: cancelled
    "857c5bd66c57be8f591f006b1a6ac4359634dbf4",  # wave 6, legal-l1: failure
    "d29e8819ea34e80ffcad686921f5c31c282183df",  # wave 6, named-defect-run-record: failure
    "44249aff2553638a7f6e20ee867cb7c3d3552b88",  # wave 6, legal-l1: cancelled, one job failed
    "feeff48bf3b6dd7d5d2e94be358f4fbcf94eb7b4",  # wave 6, legal-l5: cancelled
    "2bb1537a2052b6ac1e834b201e628b3fee695cc7",  # wave 6, legal-l1: failure
    "ceb923ca8605576b509e3aca500e06e582cc9ccb",  # wave 6, legal-l5: failure
    "2cff9a7f36a9ad2ceec503fdd3e7ce2d24e19232",  # wave 6, integrated: cancelled (D136)
}
# The four the wave-6 verifier's report names (its finding N2).
NAMED_BY_THE_WAVE6_VERIFIER = {
    "d29e8819ea34e80ffcad686921f5c31c282183df",
    "2bb1537a2052b6ac1e834b201e628b3fee695cc7",
    "ceb923ca8605576b509e3aca500e06e582cc9ccb",
    "857c5bd66c57be8f591f006b1a6ac4359634dbf4",
}
CANCELLED_WITH_A_FAILED_JOB = "44249aff2553638a7f6e20ee867cb7c3d3552b88"


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# --- 1. M07: the IBS factor charged from the contract's own figures --------------------------

_FACTOR = re.compile(r"`(0\.\d+)` in (20\d\d)")


def _factors_printed_in_contracts() -> dict[int, Decimal]:
    text = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    start = text.index("### Conventions That Are Not Law")
    section = text[start : text.index("\n## ", start)]
    item = next(line for line in section.splitlines() if "_ibs_ramp_factor" in line)
    return {int(year): Decimal(value) for value, year in _FACTOR.findall(item)}


def test_contracts_prints_one_ibs_factor_for_each_year_of_2029_to_2032() -> None:
    factors = _factors_printed_in_contracts()
    assert sorted(factors) == [2029, 2030, 2031, 2032]
    assert all(Decimal("0") < f < Decimal("1") for f in factors.values())
    assert sorted(factors.values()) == [factors[y] for y in sorted(factors)], "not increasing"


@pytest.mark.parametrize("year", [2029, 2030, 2031, 2032])
def test_ibs_is_charged_at_the_reference_rate_times_the_factor_contracts_prints(year: int) -> None:
    """`tests/test_conventions_and_agents.py` checks the same product with the factor taken
    from `_ibs_ramp_factor`, the function a wrong factor is planted in, so it cannot fail on
    one. Here the factor is the one `CONTRACTS.md` prints and the rate is the engine's."""
    factor = _factors_printed_in_contracts()[year]
    hundred = Decimal("100")
    for schedule in (
        OFFICIAL_BASELINE_SCHEDULE,
        COUNTERFACTUAL_SENATE_HIGH,
        COUNTERFACTUAL_SENATE_LOW,
    ):
        nominal = reform_nominal_rates_pp(year, schedule)
        assert nominal["ibs_uf"] == q_aliq_pp(schedule.ibs_uf_reference_rate * factor * hundred)
        assert nominal["ibs_mun"] == q_aliq_pp(schedule.ibs_mun_reference_rate * factor * hundred)
        assert nominal["cbs"] == q_aliq_pp(schedule.cbs_reference_rate * hundred)


def test_every_killed_row_of_the_mutant_report_names_a_test_that_is_not_a_listed_gate() -> None:
    """What `killed_by_behaviour_test` means in the committed report, held to its rows: a test
    outside `regeneration_gates` failed. It does not mean a test of the arithmetic failed; for
    M07 at `5986e38` the one such test reads `CONTRACTS.md` (D154)."""
    report = _json(ROOT / "data/manifests/statute_mutants_report.json")
    gates = set(report["regeneration_gates"])
    for row in report["rows"]:
        besides = set(row["behaviour_tests_failing"]) - gates
        assert bool(besides) == row["killed_by_behaviour_test"], row["id"]
    assert [r["id"] for r in report["rows"] if not r["killed_by_behaviour_test"]] == report[
        "survivors"
    ]


# --- 2. failed runs of merged commits, over the whole history --------------------------------


def _not_success_and_not_observed() -> tuple[set[str], dict[str, list[dict]]]:
    if _git("cat-file", "-e", f"{WAVE6_HEAD}^{{commit}}").returncode != 0:
        missing_history(f"{WAVE6_HEAD[:7]} is not in this clone")
    if _git("merge-base", "--is-ancestor", WAVE6_HEAD, "HEAD").returncode != 0:
        missing_history(f"HEAD does not descend from {WAVE6_HEAD[:7]}")
    ancestors = set(_git("rev-list", "HEAD").stdout.split())
    observed = {obs["commit"] for obs in _json(RECEIPT)["observations"]}
    runs: dict[str, list[dict]] = {}
    for run in _json(LEDGER)["runs"]:
        if run["conclusion"] in ("success", None) or run["head_sha"] not in ancestors:
            continue
        runs.setdefault(run["head_sha"], []).append(run)
    return {sha for sha in runs if sha not in observed}, runs


def test_no_commit_joins_the_failed_runs_of_this_history_that_are_ledger_rows_only() -> None:
    """One test per wave (D104, D121) let the pattern return a wave later each time. This one
    reads the whole history: a merged commit whose run did not conclude `success` is an
    observation, is justified in the closed justification file, or is one of the commits listed
    above, and the list can only shrink. A justification is not evidence: it is the closed-form
    reason a run with no usable log is not one, and a failed job is not covered by one."""
    ledger_only, _ = _not_success_and_not_observed()
    justified = {row["head_sha"] for row in _json(JUSTIFICATIONS)["justifications"]}
    ledger_only -= justified
    assert ledger_only <= LEDGER_ONLY_NOT_SUCCESS, sorted(ledger_only - LEDGER_ONLY_NOT_SUCCESS)


def test_the_wave6_range_holds_more_such_commits_than_the_verifier_named() -> None:
    """The report's N2 names four commits, each with a run that concluded `failure`. The same
    range holds three runs that concluded `cancelled`, and in one of them a job had failed
    before the cancellation: a red result the conclusion of the run does not show."""
    wave5_head = "4bd99c13986844de93c5f55ecf54e6214fbd3313"
    in_wave6 = set(_git("rev-list", f"{wave5_head}..{WAVE6_HEAD}").stdout.split())
    if not in_wave6:
        missing_history("the wave-6 range is not in this clone")
    _, runs = _not_success_and_not_observed()
    listed = LEDGER_ONLY_NOT_SUCCESS & in_wave6
    assert NAMED_BY_THE_WAVE6_VERIFIER < listed
    failed = {sha for sha in listed if any(r["conclusion"] == "failure" for r in runs[sha])}
    assert failed == NAMED_BY_THE_WAVE6_VERIFIER
    with_a_failed_job = {
        sha
        for sha in listed - failed
        if any(j["conclusion"] == "failure" for r in runs[sha] for j in r["jobs"])
    }
    assert with_a_failed_job == {CANCELLED_WITH_A_FAILED_JOB}


# --- 3. what holds a hash of the receipt ------------------------------------------------------


def test_the_consequences_manifest_holds_no_hash_of_the_receipt() -> None:
    """D138: "each hold a hash of `data/manifests/ci_receipt.json`". The strict-parsing
    consequences manifest does not: it lists the receipt among the files that hold the engine
    fingerprint, which the receipt holds once a run of that engine is recorded. A recording
    commit under an unchanged engine therefore does not move it."""
    receipt_bytes = RECEIPT.read_bytes()
    digest = hashlib.sha256(receipt_bytes).hexdigest()
    for rel in (
        "data/manifests/strict_json_policy_consequences.json",
        "docs/STRICT_JSON_POLICY_CONSEQUENCES.md",
    ):
        assert digest[:12] not in (ROOT / rel).read_text(encoding="utf-8"), rel
    manifest = (ROOT / "data/manifests/strict_json_policy_consequences.json").read_text(
        encoding="utf-8"
    )
    if '"data/manifests/ci_receipt.json": {' in manifest:
        engine = _json(ROOT / "data/manifests/replay_receipt.json")["engine_sha256"]
        assert engine[:12] in receipt_bytes.decode("utf-8")


def test_only_the_provenance_table_of_the_paper_can_hold_a_hash_of_the_receipt() -> None:
    digest = hashlib.sha256(RECEIPT.read_bytes()).hexdigest()
    holders = {
        p.name
        for p in (ROOT / "paper/generated").glob("*.tex")
        if digest[:12] in p.read_text(encoding="utf-8")
    }
    assert holders <= {"tab-provenance.tex"}


# --- 4. a roadmap sentence that names a control failure ---------------------------------------


def test_the_roadmap_row_on_control_failures_names_one_the_report_holds() -> None:
    """The paper gate holds this row to a non-empty list and not to its words. The row says a
    test of the strict-parsing migration is among the control failures. That is true of the
    committed report and not of the run the wave-6 verifier made on `5986e38`, where D120 had
    repaired that test and a test of the policy consequences failed in its place. Adopting a
    later report fails here until the sentence is changed in the open."""
    roadmap = _json(ROOT / "data/paper/paper_roadmap.json")
    rows = [
        row
        for group in roadmap.values()
        if isinstance(group, list)
        for row in group
        if isinstance(row, dict) and row.get("id") == "suite-in-a-copy-without-git"
    ]
    assert len(rows) == 1
    report = _json(ROOT / "data/manifests/statute_mutants_report.json")
    failures = report["control_failures_not_counted_as_kills"]
    if "a test of the strict-parsing migration among them" in rows[0]["what"]:
        assert any(t.startswith("tests/test_strict_json_migration.py::") for t in failures)
