"""The choice of paper stands only when the entry named makes it (DECISIONS.md D108).

Every case here is hostile: an entry is named that exists and does not make the choice, makes
another one, makes it where the page does not show it, or made it and was withdrawn or
contradicted. The committed tree makes no choice, and these tests make none: each works on a
copy of the decision log in a temporary folder.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import measurement_standing as standing  # noqa: E402
import paper_choice  # noqa: E402

import paper  # noqa: E402
from contabench.audit import claims_gate as gate  # noqa: E402

CLAIMS = gate.load_claims()
LOG = (ROOT / paper.DECISIONS).read_text(encoding="utf-8")
# An id no committed entry has, so that a test entry is never confused with a real one.
NEW, OTHER = "D900", "D901"
RECORD = f"{paper_choice.MARKER}: {NEW} fallback"
WITHDRAW = f"{paper_choice.WITHDRAW_MARKER}: {NEW} fallback"


def entry(
    ident: str = NEW,
    body: str = RECORD,
    title: str = "The Fallback Paper Is the One Written",
    date: str = "2026-12-04",
) -> str:
    return (
        f"\n## {date} — {ident}: {title}\n\n"
        "- **Context:** a test entry; it is in no committed file.\n\n"
        f"{body}\n\n"
        "- **Reversal clause:** none; the entry exists only in a temporary folder.\n"
    )


@pytest.fixture
def box(tmp_path: Path) -> Path:
    """A copy of what the paper gate reads, as in tests/test_paper.py."""
    files = {paper.SPEC, paper.CLAIMS, paper.REGISTRY, paper.WITHDRAWAL, paper.FREEZE}
    files |= {paper.OUTLINE, paper.DECISIONS}
    files |= {ev["artifact"] for c in CLAIMS["claims"] for ev in c.get("evidence", [])}
    files |= set(paper.paper_roadmap.inputs(ROOT))
    files |= {row["artifact"] for row in standing.load(ROOT)["records"]}
    for rel in sorted(files):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    shutil.copytree(ROOT / paper.PAPER, tmp_path / paper.PAPER)
    assert paper.check(tmp_path) == []
    return tmp_path


def _choose(root: Path, choice: object, decision: object) -> None:
    doc = json.loads((root / paper.SPEC).read_text(encoding="utf-8"))
    doc["submission"].update(paper_choice=choice, decision=decision)
    (root / paper.SPEC).write_text(
        json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _log(root: Path, *added: str, text: str = LOG) -> None:
    (root / paper.DECISIONS).write_text(text + "".join(added), encoding="utf-8")


def _problems(*added: str, choice: str = "fallback", decision: str = NEW) -> list[str]:
    reading = paper_choice.read_choices(LOG + "".join(added))
    return paper_choice.standing_problems(reading, choice, decision)


# ------------------------------------------------------------------- the committed tree


def test_no_committed_entry_records_or_withdraws_a_choice_of_paper() -> None:
    reading = paper_choice.read_choices(LOG)
    assert reading.records == () and reading.standing == ()
    assert reading.withdrawals == {}
    spec = json.loads((ROOT / paper.SPEC).read_text(encoding="utf-8"))
    assert spec["submission"]["paper_choice"] is None
    assert spec["submission"]["decision"] is None
    # The entries that describe the two lines carry the markers and record nothing by them.
    assert any(paper_choice.MARKER in LOG.splitlines()[n - 1] for _, n, _ in reading.ignored)


def test_no_committed_entry_can_be_named_as_the_one_that_makes_the_choice() -> None:
    """The finding of the wave-4 verifier: any entry that exists could be named."""
    reading = paper_choice.read_choices(LOG)
    assert len(reading.headings) > 1
    for ident in reading.headings:
        for choice in paper_choice.PAPER_CHOICES:
            assert paper_choice.standing_problems(reading, choice, ident), (ident, choice)


@pytest.mark.parametrize("named", ["D084", "D100", "D043"])
def test_the_gate_refuses_an_existing_entry_that_does_not_make_the_choice(
    box: Path, named: str
) -> None:
    _choose(box, "fallback", named)
    problems = paper.check(box)
    assert any(f"entry {named} does not make the choice" in p for p in problems), problems
    row = next(r for r in paper.submission_conditions(box) if r["id"] == "paper-choice-recorded")
    assert row["holds"] is False and "does not stand" in row["detail"]
    left = paper.submission_problems(box, runtime=False)
    assert left and all(p.startswith("scaffold gate: ") for p in left)


# ------------------------------------------------------------------- a choice that stands


@pytest.mark.parametrize(
    "line",
    [
        RECORD,
        f"`{RECORD}`",
        f"- {RECORD}",
        f"- {paper_choice.LABEL} `{RECORD}`",
        f"{paper_choice.LABEL} {RECORD}",
    ],
)
def test_a_recording_line_of_its_own_makes_the_choice(line: str) -> None:
    assert _problems(entry(body=line)) == []
    assert _problems(entry(body=line), choice="temporal") != []


def test_the_gate_passes_with_an_entry_that_makes_the_choice_and_only_then(box: Path) -> None:
    _log(box, entry())
    # The log now makes a choice the specification does not carry.
    assert any("/submission/paper_choice is null" in p for p in paper.check(box))
    _choose(box, "fallback", NEW)
    paper.build(box)
    assert paper.check(box) == []
    left = paper.submission_problems(box, runtime=False)
    assert not any("paper-choice-recorded" in p for p in left)
    # The choice lifts nothing else: the fallback paper still lacks its claims.
    assert any("claims-of-the-fallback-paper" in p for p in left)
    assert any("pilot-not-withdrawn" in p for p in left)
    # The same entry does not make the other choice.
    _choose(box, "temporal", NEW)
    assert any(f"entry {NEW} records the choice fallback" in p for p in paper.check(box))


# ------------------------------------------------------------------- lines that record nothing

NOT_ON_THE_PAGE = {
    "in a sentence": f"The operator may write {RECORD} when the choice is made.",
    "quoted in a sentence": f"The line `{RECORD}` is what an entry would carry.",
    "followed by words": f"{RECORD} (provisionally)",
    "in a block quote": f"> {RECORD}",
    "in a fenced block": f"```\n{RECORD}\n```",
    "in a tilde fence": f"~~~text\n{RECORD}\n~~~",
    "in an HTML comment": f"<!--\n{RECORD}\n-->",
    "in a comment opened above": f"<!-- kept for later\n\n{RECORD}\n\n-->",
    "in an open element": f"<details>\n\n{RECORD}\n\n</details>",
    "indented as code": f"    {RECORD}",
    "indented by a space": f" {RECORD}",
    "continuing a paragraph": f"The choice was discussed at length and then\n{RECORD}",
    "continued by the next line": f"{RECORD}\nis what was proposed and not adopted.",
    "under another label": f"**Proposed:** {RECORD}",
    "under the access label": f"**Access:** {RECORD}",
    "naming another entry": f"{paper_choice.MARKER}: D084 fallback",
    "naming no choice": f"{paper_choice.MARKER}: {NEW} survey",
    "choice in capitals": f"{paper_choice.MARKER}: {NEW} Fallback",
    "choice with a hidden character": f"{paper_choice.MARKER}: {NEW} fall\u200bback",
    "id in other digits": f"{paper_choice.MARKER}: D\uff19\uff10\uff10 fallback",
    "marker in other letters": f"RECORDS-PAPER-CH\u041eICE: {NEW} fallback",
    "marker in lower case": f"{paper_choice.MARKER.lower()}: {NEW} fallback",
    "two spaces": f"{paper_choice.MARKER}:  {NEW} fallback",
    "after a line separator": f"Considered.\u2028{RECORD}",
    "both choices on a line": f"{paper_choice.MARKER}: {NEW} fallback temporal",
    "the withdrawing marker alone": WITHDRAW,
}


@pytest.mark.parametrize("case", sorted(NOT_ON_THE_PAGE))
def test_a_line_the_page_does_not_show_as_its_own_records_nothing(case: str) -> None:
    text = entry(body=NOT_ON_THE_PAGE[case])
    reading = paper_choice.read_choices(LOG + text)
    assert reading.records == (), case
    problems = paper_choice.standing_problems(reading, "fallback", NEW)
    assert problems, case
    assert paper_choice.unrecorded_problems(reading) == []


def test_a_line_before_the_first_entry_or_after_a_stray_fence_records_nothing() -> None:
    reading = paper_choice.read_choices(f"# Decisions\n\n{RECORD}\n" + entry(body="Nothing."))
    assert reading.records == ()
    assert any("before the first entry" in why for _, _, why in reading.ignored)
    stray = entry(OTHER, body="> ```\n> an example\n", title="An Entry With a Quoted Fence")
    assert _problems(stray, entry()) != []


def test_a_refused_line_is_named_with_its_line_number_and_reason(box: Path) -> None:
    _log(box, entry(body=f"<!--\n{RECORD}\n-->"))
    _choose(box, "fallback", NEW)
    problems = paper.check(box)
    line = (box / paper.DECISIONS).read_text(encoding="utf-8").split("\n").index(RECORD) + 1
    assert any(f"line {line}: inside an HTML comment" in p for p in problems), problems


# ------------------------------------------------------------------- the entry itself


def test_an_entry_that_records_both_choices_makes_none() -> None:
    both = entry(body=f"{RECORD}\n\n{paper_choice.MARKER}: {NEW} temporal")
    for choice in paper_choice.PAPER_CHOICES:
        assert any("more than one choice" in p for p in _problems(both, choice=choice))


def test_an_entry_that_records_the_other_choice_is_refused() -> None:
    problems = _problems(entry(), choice="temporal")
    assert any("records the choice fallback" in p and "not temporal" in p for p in problems)


@pytest.mark.parametrize(
    "title",
    [
        "A Paper Scaffold Is Extended; No Choice of Paper Made",
        "The Outline Is Revised; No Choice Is Made Here",
        "The Outline Is Revised; the Choice of Paper Stays With the Operator",
        "The Outline Is Revised; the Choice of Paper Is Not Made",
    ],
)
def test_a_heading_that_denies_the_choice_is_refused(title: str) -> None:
    assert any("says that no choice is made" in p for p in _problems(entry(title=title)))


def test_a_heading_about_another_open_question_is_not_read_as_a_denial() -> None:
    title = "The Fallback Paper Is the One Written; the Venue Is Not Decided"
    assert _problems(entry(title=title)) == []


def test_an_id_that_heads_two_entries_makes_no_choice() -> None:
    twice = entry() + entry(body="Nothing is recorded here.", title="A Second Entry, Same Id")
    assert any("heads more than one entry" in p for p in _problems(twice))
    # Whichever of the two carries the line.
    twice = entry(body="Nothing is recorded here.") + entry(title="A Second Entry, Same Id")
    assert any("heads more than one entry" in p for p in _problems(twice))
    # Neither of the two records anything, so the reading does not depend on which is read.
    reading = paper_choice.read_choices(LOG + entry() + entry(title="A Second Entry, Same Id"))
    assert reading.records == ()
    assert any("heads more than one entry" in why for _, _, why in reading.ignored)


def test_an_entry_whose_end_is_not_decidable_makes_no_choice() -> None:
    body = f"## Notes that are not an entry\n\n{RECORD}"
    assert any("where the entry ends is not decidable" in p for p in _problems(entry(body=body)))


@pytest.mark.parametrize("date", ["2026-13-40", "2026-02-30", "0000-00-00"])
def test_an_entry_dated_with_no_date_makes_no_choice(date: str) -> None:
    assert any("is not a date" in p for p in _problems(entry(date=date)))


def test_an_undated_heading_is_not_an_entry() -> None:
    text = f"\n## {NEW}: The Fallback Paper Is the One Written\n\n{RECORD}\n"
    assert any("is not an entry" in p for p in _problems(text))


# ------------------------------------------------------------------- withdrawn or contradicted

WITHDRAWALS = {
    "a line of its own, later": entry(OTHER, body=WITHDRAW, title="The Fallback Is Withdrawn"),
    "in the entry itself": entry(body=f"{RECORD}\n\n{WITHDRAW}"),
    "before the entry": entry(OTHER, body=WITHDRAW, title="Withdrawn in Advance"),
    "naming the other choice": entry(
        OTHER,
        body=f"{paper_choice.WITHDRAW_MARKER}: {NEW} temporal",
        title="Withdrawn, Miswritten",
    ),
    "in an HTML comment": entry(OTHER, body=f"<!--\n{WITHDRAW}\n-->", title="Hidden"),
    "in a fenced block": entry(OTHER, body=f"```\n{WITHDRAW}\n```", title="Fenced"),
    "in a block quote": entry(OTHER, body=f"> {WITHDRAW}", title="Quoted"),
    "indented": entry(OTHER, body=f"    {WITHDRAW}", title="Indented"),
    "in a sentence": entry(
        OTHER, body=f"The operator withdrew it: `{WITHDRAW}`, see above.", title="In Passing"
    ),
    "under a list bullet": entry(OTHER, body=f"- **Withdrawal:** `{WITHDRAW}`", title="Listed"),
}


@pytest.mark.parametrize("case", sorted(WITHDRAWALS))
def test_a_withdrawn_choice_does_not_stand_wherever_the_withdrawal_is_written(case: str) -> None:
    text = WITHDRAWALS[case]
    added = (text,) if NEW in paper_choice.read_choices(LOG + text).headings else (entry(), text)
    if case == "before the entry":
        added = (text, entry())
    problems = _problems(*added)
    assert any(paper_choice.WITHDRAW_MARKER in p for p in problems), (case, problems)
    reading = paper_choice.read_choices(LOG + "".join(added))
    assert reading.standing == ()


def test_a_withdrawn_choice_is_not_restored_by_writing_the_line_again(box: Path) -> None:
    withdrawal = entry(OTHER, body=WITHDRAW, title="The Fallback Is Withdrawn")
    again = entry("D902", body=f"{paper_choice.MARKER}: {NEW} fallback", title="Restored")
    _log(box, entry(), withdrawal, again)
    _choose(box, "fallback", NEW)
    assert any("a withdrawn choice is not restored" in p for p in paper.check(box))
    # With the choice withdrawn and the specification back to null, the scaffold is clean.
    _choose(box, None, None)
    assert paper.check(box) == []


def test_a_new_choice_is_a_new_entry_after_the_old_one_is_withdrawn(box: Path) -> None:
    new = entry(
        OTHER,
        body=f"{WITHDRAW}\n\n{paper_choice.MARKER}: {OTHER} temporal",
        title="The Temporal Paper Replaces the Fallback",
    )
    _log(box, entry(), new)
    _choose(box, "temporal", OTHER)
    paper.build(box)
    assert paper.check(box) == []
    _choose(box, "fallback", NEW)
    assert any("a withdrawn choice is not restored" in p for p in paper.check(box))


@pytest.mark.parametrize("other_choice", paper_choice.PAPER_CHOICES)
def test_a_second_entry_that_records_a_choice_contradicts_the_first(
    box: Path, other_choice: str
) -> None:
    second = entry(
        OTHER, body=f"{paper_choice.MARKER}: {OTHER} {other_choice}", title="A Second Choice"
    )
    _log(box, entry(), second)
    for choice, decision in (("fallback", NEW), (other_choice, OTHER)):
        _choose(box, choice, decision)
        problems = paper.check(box)
        assert any("it contradicts" in p for p in problems), (choice, decision, problems)
    # The order of the two entries does not matter.
    _log(box, second, entry())
    _choose(box, "fallback", NEW)
    assert any(f"entry {OTHER} records the choice" in p for p in paper.check(box))


def test_a_choice_the_log_makes_and_the_specification_does_not_carry_fails(box: Path) -> None:
    _log(box, entry())
    problems = paper.check(box)
    assert any(f"entry {NEW} of DECISIONS.md records the choice fallback" in p for p in problems)
    row = next(r for r in paper.submission_conditions(box) if r["id"] == "paper-choice-recorded")
    assert row["holds"] is False and "does not stand" in row["detail"]
    _log(box, entry(), entry(OTHER, body=WITHDRAW, title="The Fallback Is Withdrawn"))
    assert paper.check(box) == []


# ------------------------------------------------------------------- the specification


def test_a_key_of_the_specification_written_twice_is_refused(box: Path) -> None:
    _log(box, entry())
    text = (box / paper.SPEC).read_text(encoding="utf-8")
    old = ' "submission": {\n  "paper_choice": null,\n  "decision": null,'
    assert old in text
    for planted in (
        f' "submission": {{\n  "paper_choice": null,\n  "decision": null,\n'
        f'  "paper_choice": "fallback",\n  "decision": "{NEW}",',
        f' "submission": {{\n  "paper_choice": "fallback",\n  "decision": "{NEW}",\n'
        '  "paper_choice": null,\n  "decision": null,',
    ):
        (box / paper.SPEC).write_text(text.replace(old, planted, 1), encoding="utf-8")
        problems = paper.check(box)
        assert any("paper_choice is written more than once" in p for p in problems), problems


@pytest.mark.parametrize(
    ("choice", "decision", "needle"),
    [
        ("fallback", "D\uff19\uff10\uff10", "/submission/decision names none"),
        ("fallback", f" {NEW}", "/submission/decision names none"),
        ("fallback", [NEW], "/submission/decision names none"),
        ("fallback", f"{NEW} and D084", "/submission/decision names none"),
        (["fallback"], NEW, "is null or one of"),
        ("Fallback", NEW, "is null or one of"),
        (True, NEW, "is null or one of"),
        (None, NEW, "names a decision and no choice"),
    ],
)
def test_a_malformed_choice_or_entry_id_is_refused(
    box: Path, choice: object, decision: object, needle: str
) -> None:
    _log(box, entry())
    _choose(box, choice, decision)
    problems = paper.check(box)
    assert any(needle in p for p in problems), problems


def test_a_missing_decision_log_makes_no_choice(box: Path) -> None:
    (box / paper.DECISIONS).unlink()
    assert paper.check(box) == []
    _choose(box, "fallback", NEW)
    assert any("is not an entry of DECISIONS.md" in p for p in paper.check(box))


def test_the_reading_is_printed_for_the_operator() -> None:
    assert paper_choice.describe(paper_choice.read_choices(entry())) == [
        f"records: entry {NEW} line 6: fallback"
    ]
    lines = paper_choice.describe(
        paper_choice.read_choices(entry() + entry(OTHER, body=f"> {WITHDRAW}", title="Quoted"))
    )
    assert lines[0].endswith("fallback (withdrawn)")
    assert "not a line of its own; still stops the choice" in lines[1]
