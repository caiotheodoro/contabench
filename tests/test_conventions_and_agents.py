"""Declared conventions match the engine and the corpus; AGENTS.md names things that exist."""

from __future__ import annotations

import inspect
import json
import re
import shutil
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from contabench.generators.suite import TARGETS_PT, _schedule_block
from contabench.harness.floors import run_floor_arm
from contabench.rules.transition import (
    _ibs_ramp_factor,
    evaluate_transition,
    reform_nominal_rates_pp,
)
from contabench.schema import (
    COUNTERFACTUAL_SENATE_HIGH,
    COUNTERFACTUAL_SENATE_LOW,
    OFFICIAL_BASELINE_SCHEDULE,
    q_aliq_pp,
)

ROOT = Path(__file__).resolve().parents[1]
SCHEDULES = (OFFICIAL_BASELINE_SCHEDULE, COUNTERFACTUAL_SENATE_HIGH, COUNTERFACTUAL_SENATE_LOW)
RAMP_YEARS = (2029, 2030, 2031, 2032)
DUAL_YEARS = tuple(range(2026, 2033))
NEW_TAX = re.compile(
    r"\bIBS\b|\bCBS\b|Imposto sobre Bens e Servi|Contribuição Social sobre Bens e Servi"
)


def _conventions_section() -> str:
    text = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    return text.split("### Conventions That Are Not Law")[1].split("\n## ")[0]


def _corpus_texts(rule_id: str) -> list[str]:
    corpus = json.loads((ROOT / "data/statutes/corpus.json").read_text(encoding="utf-8"))
    excerpts = corpus["excerpts"][rule_id]
    assert excerpts, f"no excerpt under {rule_id}"
    return [e["text"] for e in excerpts]


# --- Convention: IBS factor, 2029-2032 -------------------------------------------------------


def test_contracts_states_the_ibs_factor_the_engine_uses() -> None:
    section = _conventions_section()
    for year in RAMP_YEARS:
        claim = f"`{_ibs_ramp_factor(year)}` in {year}"
        assert claim in section, f"CONTRACTS.md conventions do not carry {claim}"


@pytest.mark.parametrize("year", RAMP_YEARS)
def test_ibs_2029_2032_is_reference_times_factor_and_cbs_is_full(year: int) -> None:
    hundred = Decimal("100")
    for schedule in SCHEDULES:
        nominal = reform_nominal_rates_pp(year, schedule)
        factor = _ibs_ramp_factor(year)
        assert nominal["ibs_uf"] == q_aliq_pp(schedule.ibs_uf_reference_rate * factor * hundred)
        assert nominal["ibs_mun"] == q_aliq_pp(schedule.ibs_mun_reference_rate * factor * hundred)
        assert nominal["cbs"] == q_aliq_pp(schedule.cbs_reference_rate * hundred)


def test_ibs_factor_is_printed_in_the_prompt_as_an_assumption() -> None:
    block = _schedule_block(OFFICIAL_BASELINE_SCHEDULE)
    assert block["ibs_fator_transicao"] == {str(y): str(_ibs_ramp_factor(y)) for y in RAMP_YEARS}
    for family in ("T6_transition_calc", "T7_temporal_trajectories"):
        target = TARGETS_PT[family]
        assert "`ibs_fator_transicao`" in target
        assert "hipótese deste benchmark" in target


def test_no_committed_excerpt_on_2029_2032_rates_mentions_ibs() -> None:
    """CONTRACTS says the factor has no statute text. If a source is added, update CONTRACTS."""
    for text in _corpus_texts("EC132_ADCT128_STEPDOWN_2029_2032"):
        assert not NEW_TAX.search(text)


# --- Convention: CBS and IBS outside the ICMS / ISS base -------------------------------------


def _facts(kind: str, reduction: str) -> dict:
    return {
        "operation_kind": kind,
        "net_price_ex_tax_brl": Decimal("1000.00"),
        "regime": "lucro_real",
        "legacy_icms_or_iss_rate": Decimal("0.18") if kind == "goods" else Decimal("0.05"),
        "legacy_ipi_rate": Decimal("0.0975") if kind == "goods" else Decimal("0.00"),
        "lc214_reduction_pct": Decimal(reduction),
        "selective_tax_category": "none",
        "accessory_obligations_met": False,
    }


@pytest.mark.parametrize("kind", ["goods", "service"])
@pytest.mark.parametrize("year", DUAL_YEARS)
def test_legacy_tax_does_not_move_with_cbs_or_ibs(kind: str, year: int) -> None:
    """The engine keeps CBS and IBS out of every legacy base while both systems are charged."""
    as_of = date(year, 6, 15)
    legacy: set[str] = set()
    new_tax: set[tuple[str, str]] = set()
    for schedule in SCHEDULES:
        for reduction in ("0.00", "0.60", "1.00"):
            out, _ = evaluate_transition(_facts(kind, reduction), as_of, schedule)
            legacy.add(out["legacy_tax_brl"])
            new_tax.add((out["cbs_highlighted_brl"], out["ibs_highlighted_brl"]))
    assert len(legacy) == 1, f"legacy tax varies with CBS/IBS in {year}: {sorted(legacy)}"
    assert Decimal(next(iter(legacy))) > 0
    # Not vacuous: the CBS and IBS amounts did change across the same calls.
    assert len(new_tax) > 1


def test_no_committed_icms_or_iss_base_excerpt_names_cbs_or_ibs() -> None:
    """CONTRACTS says the corpus does not settle the question. If it does, update CONTRACTS."""
    for rule_id in ("LC87_ART13_ICMS_POR_DENTRO", "LC116_ART7_ISS_BASE"):
        for text in _corpus_texts(rule_id):
            assert not NEW_TAX.search(text), f"{rule_id} now names CBS or IBS"
    assert any(NEW_TAX.search(t) for t in _corpus_texts("LC214_ART12_POR_FORA"))


def test_contracts_declares_both_conventions() -> None:
    section = _conventions_section()
    for needle in (
        "IBS rate in 2029–2032",
        "CBS and IBS stay out of the ICMS and ISS base",
        "`_ibs_ramp_factor`",
        "`EC132_ADCT128_STEPDOWN_2029_2032`",
        "`LC214_ART12_POR_FORA`",
        "`LC87_ART13_ICMS_POR_DENTRO`",
        "`LC116_ART7_ISS_BASE`",
    ):
        assert needle in section, f"CONTRACTS.md conventions are missing {needle}"


# --- AGENTS.md against the tree ---------------------------------------------------------------

_PATH_LIKE = re.compile(r"^[\w.\-]+(/[\w.\-*]+)*/?$")
_FILE_SUFFIXES = (".md", ".py", ".json", ".jsonl", ".sh", ".toml", ".lock", ".yml")
_NOT_IN_TREE = ("../", "/tmp/")


def _agents() -> str:
    return (ROOT / "AGENTS.md").read_text(encoding="utf-8")


def _named_paths(text: str) -> list[str]:
    out = []
    for token in re.findall(r"`([^`\n]+)`", text):
        if token.startswith(_NOT_IN_TREE) or " " in token or not _PATH_LIKE.match(token):
            continue
        if "/" in token or token.endswith(_FILE_SUFFIXES):
            out.append(token)
    return out


def _tracked() -> set[str] | None:
    """Tracked files and their directories (`git ls-files`, not `ls`); None outside a checkout."""
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        return None
    files = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split("\n")
    known = {f for f in files if f}
    for f in list(known):
        known.update(str(parent) for parent in Path(f).parents)
    return known


def _exists(token: str, tracked: set[str] | None) -> bool:
    if tracked is None:
        return (ROOT / token).exists()
    return token.rstrip("/") in tracked


def test_every_path_named_in_agents_exists() -> None:
    paths = _named_paths(_agents())
    assert "tests/test_determinism_and_leakage.py" in paths
    assert _named_paths("`paper/` `tests/test_determinism.py` `x y.md` `../malha`") == [
        "paper/",
        "tests/test_determinism.py",
    ]
    tracked = _tracked()
    # The day a paper directory is tracked, the sentence saying there is none must go.
    assert ("There is no paper directory in the tree" in _agents()) != _exists("paper", tracked)
    # Rule 11 names engine files relative to the package.
    missing = [
        token
        for token in paths
        if not (_exists(token, tracked) or _exists(f"src/contabench/{token}", tracked))
    ]
    assert not missing, f"AGENTS.md names paths that are not in the tree: {missing}"


def test_agents_validate_line_matches_the_makefile() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    recipe = makefile.split("\nvalidate:")[1].split("\n\n")[0]
    targets = re.findall(r"\$\(MAKE\) ([a-z0-9-]+)", recipe)
    assert targets, "could not read the validate recipe"
    line = next(ln for ln in _agents().splitlines() if ln.startswith("`make validate` = "))
    stated = re.findall(r"`([a-z0-9-]+)`", line.split(". ")[0].split(" = ")[1])
    assert stated == targets


def test_agents_floor_arms_are_the_implemented_ones() -> None:
    implemented = set(re.findall(r'arm == "([a-z_0-9]+)"', inspect.getsource(run_floor_arm)))
    assert implemented
    rule = next(ln for ln in _agents().splitlines() if ln.startswith("4. **Report the floor.**"))
    listed_as_implemented = set(re.findall(r"`([a-z_0-9]+)`", rule.split(" are the arms ")[0]))
    assert listed_as_implemented == implemented
    for name in re.findall(r"`([a-z_0-9]+)`", rule.split("implements")[1].split("Keep")[0]):
        assert name not in implemented, f"AGENTS.md calls {name} unimplemented"
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text(encoding="utf-8"))
    assert set(card["arms"]) == implemented


def test_agents_rules_are_numbered_in_order() -> None:
    numbers = [int(m) for m in re.findall(r"^(\d+)\. \*\*", _agents(), flags=re.MULTILINE)]
    assert numbers == list(range(1, len(numbers) + 1))


def test_agents_tag_claim_matches_the_repository() -> None:
    """AGENTS.md says `prereg-v1` does not exist. The day it is tagged, that sentence must go."""
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    tags = subprocess.run(
        ["git", "tag", "--list", "prereg-v1"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split()
    says_untagged = "the tag `prereg-v1` does not exist" in _agents()
    assert says_untagged != bool(tags)
    assert "tagged `prereg-v1`" not in _agents()
