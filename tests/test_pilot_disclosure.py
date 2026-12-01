"""README statements about the pilot that no other gate holds (DECISIONS.md D037, D041).

Both gold fixes are merged and the pilot answers they invalidate are not collected again. The
README says so with counts from `data/manifests/recollection_inventory.json`; this file ties the
sentences to that inventory, keeps the directional coverage figures on the committed summaries,
and keeps the wording about `test_frozen` literal.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "data" / "manifests" / "recollection_inventory.json"
PILOT_HEADING = "## Dev and Val-Cal Pilot"
GATES_HEADING = "## Remaining Pre-Freeze Gates"


def _section(heading: str, level: str = "\n## ") -> str:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    start = readme.index(heading)
    end = readme.find(level, start + len(heading))
    return readme[start:] if end == -1 else readme[start:end]


def _both() -> dict:
    return json.loads(INVENTORY.read_text(encoding="utf-8"))["totals"]["both"]


def test_readme_pilot_section_says_the_rows_are_stale_with_the_inventory_counts() -> None:
    both = _both()
    calls, runs = both["min_api_calls"], both["n_runs_needing_calls"]
    assert calls > 0 and runs > 0
    section = _section(PILOT_HEADING)
    assert "**Every pilot row above is stale and does not replay.**" in section
    assert f"`{calls}` committed answers in `{runs}` runs" in section
    assert f"`make replay` fails on all `{runs}` pilot summaries" in section
    for needle in ("D039", "D040", "D041", "data/manifests/recollection_inventory.json"):
        assert needle in section, needle


def test_readme_gates_list_the_recollection_with_the_inventory_counts() -> None:
    both = _both()
    section = _section(GATES_HEADING)
    expected = (
        f"`{both['min_api_calls']}` pilot answers in `{both['n_runs_needing_calls']}` runs "
        "no longer match a prompt this tree renders"
    )
    assert expected in section, expected
    assert "`ISSUES.md` issue 14" in section


def test_readme_no_longer_describes_the_gold_fixes_as_unmerged() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "known_gold_defects" not in readme
    assert "unmerged branches" not in readme


def test_readme_directional_coverage_matches_the_pilot_summaries() -> None:
    """Say how little of the directional quantity was observed (D037, correction 3)."""
    blocks = []
    for path in sorted((ROOT / "results" / "llm_runs").glob("*_summary.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        blocks.append((summary, summary["temporal_t7"]))
    assert blocks
    stale_n = {t["stale_component_n"] for _, t in blocks}
    ant_n = {t["anticipation_component_n"] for _, t in blocks}
    assert len(stale_n) == 1 and len(ant_n) == 1
    reported = [t["stale_component_reported"] for _, t in blocks]
    ant_reported = [t["anticipation_component_reported"] for _, t in blocks]
    nonzero = [(s, t) for s, t in blocks if t["stale_minus_anticipation"] != 0]
    assert len(nonzero) == 1, "the README sentence speaks of one non-zero run"
    summary, t = nonzero[0]
    assert len(set(ant_reported)) == 1
    expected = (
        f"Over the `{len(blocks)}` pilot runs, between `{min(reported)}` and `{max(reported)}` "
        f"of the `{stale_n.pop()}` stale-eligible answers in a run report a component, and "
        f"`{ant_reported[0]}` of the `{ant_n.pop()}` anticipation-eligible answers do in any run. "
        f"The one non-zero stale rate (`{t['stale_component_rate']:.4f}`, "
        f"`{summary['model_id']}` `{summary['arm']}`) is `{t['stale_component_count']}` answer."
    )
    assert expected in _section(PILOT_HEADING), expected


def test_readme_does_not_say_test_frozen_was_never_generated() -> None:
    """`make validate` builds the split in memory; only writing, hashing and scoring are absent."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "`test_frozen` is.\n" not in readme
    assert "builds it in memory" in readme
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "--test-seed 999" in makefile, "leak-probe no longer builds the split; reword README"
    tracked = (ROOT / "data").rglob("*")
    assert not [p for p in tracked if "test_frozen" in p.name]
