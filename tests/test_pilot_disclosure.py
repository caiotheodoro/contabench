"""README statements about the pilot that no other gate holds (DECISIONS.md D037, D041, D043).

The 16 pilot summaries are withdrawn: the answers two gold fixes invalidated could not be
collected. The README says so with counts from `data/manifests/recollection_inventory.json` and
`data/manifests/pilot_withdrawal.json`; this file ties the sentences to those files, keeps
withdrawn figures out of the README, and keeps the wording about `test_frozen` literal.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from history import missing_history

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "data" / "manifests" / "recollection_inventory.json"
WITHDRAWAL = ROOT / "data" / "manifests" / "pilot_withdrawal.json"
PILOT_HEADING = "## Dev and Val-Cal Pilot"
GATES_HEADING = "## Remaining Pre-Freeze Gates"


def _section(heading: str, level: str = "\n## ") -> str:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    start = readme.index(heading)
    end = readme.find(level, start + len(heading))
    return readme[start:] if end == -1 else readme[start:end]


def _both() -> dict:
    return json.loads(INVENTORY.read_text(encoding="utf-8"))["totals"]["both"]


def _withdrawal() -> dict:
    return json.loads(WITHDRAWAL.read_text(encoding="utf-8"))


def test_readme_pilot_section_says_the_summaries_are_withdrawn_with_the_manifest_counts() -> None:
    both, manifest = _both(), _withdrawal()
    calls, runs = both["min_api_calls"], both["n_runs_needing_calls"]
    assert calls > 0 and runs == len(manifest["runs"])
    section = _section(PILOT_HEADING)
    assert "(Withdrawn — No Current Model Number)" in section.splitlines()[0]
    assert "**The pilot's model-arm summaries are withdrawn" in section
    assert f"`{calls}` committed answers in `{runs}` runs" in section
    assert f"`make replay` refused all `{runs}` summaries" in section
    stale = manifest["reason"]["mixed_gold"]["n_answers_scored_against_superseded_gold"]
    assert f"the count is `{stale}`" in section
    assert f"hold `{manifest['tree_effect']['n_usage_rows']}` calls" in section
    assert f"commit `{manifest['base_commit'][:7]}`" in section
    for needle in (
        "D039",
        "D040",
        "D042",
        "D043",
        "data/manifests/recollection_inventory.json",
        "data/manifests/pilot_withdrawal.json",
        manifest["tree_effect"]["withdrawn_dir"],
        "HTTP 429",
        "No model was called to withdraw the pilot",
    ):
        assert needle in section, needle


def test_readme_gates_list_the_withdrawal_with_the_inventory_counts() -> None:
    both = _both()
    section = _section(GATES_HEADING)
    # The inventory's count, then the rows later decisions added (D046: every T1 prompt; D055:
    # the statute context of every T3 prompt of the oracle-statute arm; D130: the statute
    # context of the oracle-statute arm wherever one of six rebuilt excerpts is printed; D131
    # narrowed citations printed in the same contexts and so adds no row of its own).
    register = json.loads(
        (ROOT / "data/manifests/pilot_pending_amendments.json").read_text(encoding="utf-8")
    )
    amended = register["totals"]
    added = {entry["decision"]: entry["n_rows"] for entry in register["amendments"]}
    assert set(added) == {"D046", "D055", "D130"}
    assert amended["n_pending_in_inventory"] == both["min_api_calls"]
    expected = (
        f"`{both['min_api_calls']}` pilot answers in `{both['n_runs_needing_calls']}` runs "
        "stopped matching a prompt the tree renders "
        "(`data/manifests/recollection_inventory.json`); the T1 change of D046 adds "
        f"`{added['D046']}`, the T3 statute context of D055 adds `{added['D055']}` and the "
        f"statute excerpts rebuilt by D130 add `{added['D130']}`, so "
        f"`{amended['n_pending']}` are pending on this tree "
        "(`data/manifests/pilot_pending_amendments.json`)"
    )
    assert expected in section, expected
    assert "`ISSUES.md` issue 14" in section
    assert "D043" in section
    assert "`prereg-v1` is not tagged before it has" in section


def withdrawn_figures_in(text: str, withdrawn_summaries: list[dict]) -> list[str]:
    """Headline figures of withdrawn summaries that `text` still prints, as `0.5182`-style cells.

    Four-decimal accuracies and two-decimal EFLs are specific enough to search for; a figure
    the floor table or the T1-Real table also prints is not counted against the pilot.
    """
    found = []
    for summary in withdrawn_summaries:
        strict = summary["audit_strict"]
        cells = [f"`{strict['exact_accuracy']:.4f}`", f"`{strict['efl_bps']['mean']:.2f}`"]
        if strict.get("citation_dag_f1") is not None:
            cells.append(f"`{strict['citation_dag_f1']:.4f}`")
        found += [cell for cell in cells if cell in text]
    return found


def _withdrawn_summaries_from_history() -> list[dict] | None:
    manifest = _withdrawal()
    out = []
    for run in manifest["runs"]:
        done = subprocess.run(
            ["git", "show", f"{manifest['base_commit']}:{run['summary']['original_path']}"],
            cwd=ROOT,
            capture_output=True,
        )
        if done.returncode != 0:
            return None
        out.append(json.loads(done.stdout))
    return out


def test_readme_pilot_section_prints_no_withdrawn_figure() -> None:
    """No accuracy, EFL or F1 of a withdrawn summary is left in the pilot section."""
    section = _section(PILOT_HEADING, level="\n### ")
    assert "| Model | Arm |" not in section, "the pilot table is back without summaries"
    assert not list((ROOT / "results").glob("llm_runs/*_summary.json")) or not WITHDRAWAL.exists()
    for word in ("Accuracy (±R$", "Adaptive ECE", "95% Cluster CI", "T7 SLP count |"):
        assert word not in section, word
    history = _withdrawn_summaries_from_history()
    if history is None:
        missing_history("the withdrawn summaries' commit is not in this clone (shallow clone)")
    assert withdrawn_figures_in(section, history) == []
    # Negative control: the figures are findable when they are there.
    planted = section + f" `{history[0]['audit_strict']['exact_accuracy']:.4f}`"
    assert withdrawn_figures_in(planted, history) != []


def test_readme_no_longer_describes_the_gold_fixes_as_unmerged() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "known_gold_defects" not in readme
    assert "unmerged branches" not in readme


def test_readme_reports_no_directional_coverage_while_no_summary_is_committed() -> None:
    """The coverage sentence of D037 (correction 3) was read from the summaries; it goes with
    them. It returns, from the new summaries, when the withdrawal is reversed (D043)."""
    assert not list((ROOT / "results" / "llm_runs").glob("*_summary.json"))
    section = _section(PILOT_HEADING)
    assert "stale-eligible answers in a run report a component" not in section
    assert "no directional quantity (D033) is reported" in section


def test_readme_does_not_say_test_frozen_was_never_generated() -> None:
    """The split was built in memory by `make validate` until D058; the README keeps saying so."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "`test_frozen` is.\n" not in readme
    assert "It is not true that it was never generated" in readme
    assert "built it in memory" in readme
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "--test-seed 999" not in makefile, "validate builds the split again; reword README"
    tracked = (ROOT / "data").rglob("*")
    assert not [p for p in tracked if "test_frozen" in p.name]


# Sentences that described the pilot as present after it was withdrawn (found in D044), as
# whitespace-normalised text. They may return only with summaries that replay.
STALE_PILOT_PROSE = {
    "docs/SURVEY.md": ("contabench has pilot runs only",),
    "docs/PAPER_OUTLINE_FALLBACK.md": ("Pilot rows are shown as a pipeline check",),
    "ISSUES.md": ("Abstention was never exercised and no SLP was observed",),
}


def stale_pilot_prose(texts: dict[str, str]) -> list[str]:
    found = []
    for name, phrases in STALE_PILOT_PROSE.items():
        flat = " ".join(texts[name].split())
        found += [f"{name}: {phrase}" for phrase in phrases if phrase in flat]
    return found


def test_documents_do_not_describe_the_withdrawn_pilot_as_present() -> None:
    assert WITHDRAWAL.exists(), "the withdrawal is reversed: delete this test with D043's checks"
    texts = {name: (ROOT / name).read_text(encoding="utf-8") for name in STALE_PILOT_PROSE}
    assert stale_pilot_prose(texts) == []
    for name in STALE_PILOT_PROSE:
        assert "D043" in texts[name], f"{name} no longer names the withdrawal"
    # Negative control: the phrase is found across a line break.
    planted = dict(texts)
    planted["docs/SURVEY.md"] += "\ncontabench has pilot\nruns only\n"
    assert stale_pilot_prose(planted) == ["docs/SURVEY.md: contabench has pilot runs only"]
