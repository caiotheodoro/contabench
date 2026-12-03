"""Residuals of the wave-5 verification, each held by a test (DECISIONS.md D121).

Three things. The lane head of wave 5 that failed hosted CI and is in this branch's history
is an observation of the receipt, not a ledger row only, and the wave-5 branch head is
observed. The signature reader of the strict-parsing gate (D113) reads a signing line on the
page, as the reader of the authorization line does, and a withdrawal withdraws wherever it is
written. The signing reader of the closure matrix (D117) refuses a line hidden by text opened
in an entry above its own.

No test here builds an item of `test_frozen`, calls a model, reads a key or uses the network.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
from history import missing_history

ROOT = Path(__file__).resolve().parents[1]
WAVE4_HEAD = "21ce3d14e60b5e60b2d529826eebd690cefdba5e"
WAVE5_HEAD = "4bd99c13986844de93c5f55ecf54e6214fbd3313"
# The head of a wave-5 lane whose hosted run failed and which the wave-5 branch merged.
RED_IN_WAVE5_HISTORY = {"60d2bcda5befdcb55fea36d2e8d2b495e07caf5b"}


def _script(name: str):
    spec = importlib.util.spec_from_file_location(f"_w5r_{name}", ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


# --- the red lane head in the merged history -------------------------------------------------


def test_every_failed_run_of_a_commit_merged_in_wave_5_is_an_observation() -> None:
    """D104 made the failed runs of the wave-4 range observations and its test reads that
    range only. Wave 5 merged a lane head whose run had failed and left it a ledger row, the
    same pattern one wave later. Read from the ledger and from git: every run of a commit
    between the wave-4 head and the wave-5 head that did not conclude `success` is of one
    commit, it is an observation with its logs, and the wave-5 head is observed green."""
    if _git("cat-file", "-e", f"{WAVE5_HEAD}^{{commit}}").returncode != 0:
        missing_history(f"{WAVE5_HEAD[:7]} is not in this clone")
    merged = set(_git("rev-list", f"{WAVE4_HEAD}..{WAVE5_HEAD}").stdout.split())
    assert merged, "no commit between the wave-4 and the wave-5 head"
    ledger = json.loads(
        (ROOT / "data/manifests/ci_evidence/runs_ledger.json").read_text(encoding="utf-8")
    )
    not_success = {
        run["head_sha"]
        for run in ledger["runs"]
        if run["head_sha"] in merged and run["conclusion"] not in ("success", None)
    }
    assert not_success == RED_IN_WAVE5_HISTORY
    receipt = json.loads((ROOT / "data/manifests/ci_receipt.json").read_text(encoding="utf-8"))
    observed = {obs["commit"]: obs for obs in receipt["observations"]}
    for sha in sorted(RED_IN_WAVE5_HISTORY):
        assert sha in observed, f"{sha[:7]} failed hosted CI and is a ledger row only"
        assert observed[sha]["green_on_every_matrix_interpreter"] is False
        answered = [
            other
            for other, obs in observed.items()
            if obs["green_on_every_matrix_interpreter"]
            and _git("merge-base", "--is-ancestor", sha, other).returncode == 0
        ]
        assert answered, f"{sha[:7]} has no green observed descendant"
    assert observed[WAVE5_HEAD]["green_on_every_matrix_interpreter"] is True
    assert receipt["all_observations_green"] is False


# --- the strict-parsing signature, read on the page ------------------------------------------

_HEAD = "## 2026-12-04 — D900: an entry made up for this test\n\n- **Context:** nothing.\n"


@pytest.fixture(scope="module")
def migration():
    return _script("strict_json_migration")


def _sign(mg, entry: str = "D900") -> str:
    choice = dict(mg.TREE_POLICY)
    return mg.signing_line(choice, entry)


def test_a_plain_signing_line_signs_and_the_committed_file_carries_none(migration) -> None:
    mg = migration
    line = _sign(mg)
    for text in (
        f"{_HEAD}\n{line}\n",
        f"{_HEAD}\n{line}\n\n- **Reversal clause:** none.\n",
        f"{_HEAD}\n{line}\n".replace("\n", "\r\n"),
    ):
        reading = mg.read_signatures(text)
        assert reading["in_force"] == {"D900": dict(mg.TREE_POLICY)}, text
        assert reading["ignored"] == [] and reading["withdrawn"] == []
    committed = mg.read_signatures((ROOT / "DECISIONS.md").read_text(encoding="utf-8"))
    assert committed["in_force"] == {} and committed["withdrawn"] == []


@pytest.mark.parametrize(
    "name",
    [
        "html_comment",
        "html_element",
        "math_block",
        "below_an_unclosed_code_span",
        "continues_the_text_above",
        "continued_by_the_line_below",
        "fenced",
        "indented",
        "names_another_entry",
        "under_an_id_that_heads_two_entries",
    ],
)
def test_a_signing_line_the_page_does_not_show_as_its_own_signs_nothing(migration, name) -> None:
    """Before D121 the first six and the last signed: the reader of D113 knew fences and
    column 0 and nothing else of the page."""
    mg = migration
    line = _sign(mg)
    texts = {
        "html_comment": f"{_HEAD}\n<!--\n{line}\n-->\n",
        "html_element": f"{_HEAD}\n<details>\n{line}\n</details>\n",
        "math_block": f"{_HEAD}\n$$\n{line}\n$$\n",
        "below_an_unclosed_code_span": f"{_HEAD}- a span left `open\n\n{line}\n",
        "continues_the_text_above": f"{_HEAD}a sentence that runs on\n{line}\n",
        "continued_by_the_line_below": f"{_HEAD}\n{line}\nand a sentence below it\n",
        "fenced": f"{_HEAD}\n```\n{line}\n```\n",
        "indented": f"{_HEAD}\n    {line}\n",
        "names_another_entry": f"{_HEAD}\n{_sign(mg, 'D901')}\n",
        "under_an_id_that_heads_two_entries": f"{_HEAD}\n{line}\n\n{_HEAD}",
    }
    reading = mg.read_signatures(texts[name])
    assert reading["in_force"] == {}
    assert len(reading["ignored"]) == 1


@pytest.mark.parametrize(
    "written",
    [
        "{w}",
        "- {w}",
        "This entry is withdrawn: `{w}`.",
        "<!-- {w} -->",
        "    {w}",
    ],
)
@pytest.mark.parametrize("before", [False, True])
def test_a_withdrawal_withdraws_wherever_it_is_written(migration, written, before) -> None:
    """Before D121 only a whole line at column 0 withdrew; in the other four forms the
    signature stayed in force. A refusal costs a rewritten entry; a signature that outlives
    its withdrawal moves a parser."""
    mg = migration
    gone = written.format(w=f"{mg.WITHDRAW_MARKER}: D900")
    later = f"## 2026-12-05 — D901: a later entry\n\n{gone}\n"
    signing = f"{_HEAD}\n{_sign(mg)}\n\n"
    text = later + "\n" + signing if before else signing + later
    reading = mg.read_signatures(text)
    assert reading["in_force"] == {}
    assert reading["withdrawn"] == ["D900"]
    # A withdrawal of another entry leaves this one standing.
    other = mg.read_signatures(
        text.replace(f"{mg.WITHDRAW_MARKER}: D900", f"{mg.WITHDRAW_MARKER}: D902")
    )
    assert other["in_force"] == {"D900": dict(mg.TREE_POLICY)}


def test_a_withdrawing_marker_that_names_no_entry_withdraws_nothing_and_is_listed(
    migration,
) -> None:
    mg = migration
    text = f"{_HEAD}\n{_sign(mg)}\n\nA line `{mg.WITHDRAW_MARKER}: <entry id>` withdraws.\n"
    reading = mg.read_signatures(text)
    assert reading["in_force"] == {"D900": dict(mg.TREE_POLICY)}
    assert len(reading["ignored"]) == 1


# --- the closure signature and text opened above its entry -----------------------------------


@pytest.fixture(scope="module")
def closure():
    cm = _script("closure_matrix")
    gates = cm.all_gates(cm.load_spec(), ROOT)
    gate = next(g for g in gates if g.get("options"))
    return cm, gates, f"{cm.SIGN}: D901 {gate['id']}={gate['options'][0]['id']}"


def _entry(number: int, body: str) -> str:
    return f"## 2026-12-04 — D{number}: an entry made up for this test\n\n{body}\n\n"


def test_a_closure_signing_line_in_a_plain_entry_below_plain_entries_stands(closure) -> None:
    cm, gates, line = closure
    text = _entry(900, "- text") + _entry(901, f"Text.\n\n{line}\n\nMore.") + _entry(902, "- text")
    reading = cm.read_signatures(text, gates)
    assert len(reading["standing"]) == 1 and reading["ignored"] == []
    committed = cm.read_signatures((ROOT / "DECISIONS.md").read_text(encoding="utf-8"), gates)
    assert not committed["standing"]


@pytest.mark.parametrize(
    ("opens", "closes"),
    [
        ("<!--", "-->"),
        ("```", "```"),
        ("<details>", "</details>"),
        ("$$", "$$"),
        ("a span left `open", ""),
    ],
)
def test_a_closure_signing_line_hidden_from_an_entry_above_signs_nothing(
    closure, opens, closes
) -> None:
    """The entry that holds the line is plain; what hides it was opened in the entry above
    and is closed, if at all, in the entry below. Before D121 each of these stood."""
    cm, gates, line = closure
    text = (
        _entry(900, f"- text\n\n{opens}")
        + _entry(901, f"Text.\n\n{line}\n\nMore.")
        + _entry(902, f"{closes}\n\n- text")
    )
    reading = cm.read_signatures(text, gates)
    assert not reading["standing"]
    assert [row["entry"] for row in reading["ignored"]] == ["D901"]
