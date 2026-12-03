"""The note of a struck-through wording is left out with the wording (DECISIONS.md D119).

The pages are synthetic markup written for the test; no statute text is typed here. The archived
Planalto pages are read only to count and to compare, never to assert wording.
"""

from __future__ import annotations

import importlib.util
import json
import lzma
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data" / "planalto_archive"
# The parser as it was before D119, read from history where history is available.
BEFORE = "4bd99c1:scripts/statute_text.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TEXT = _load(ROOT / "scripts" / "statute_text.py", "statute_text_d119")


def _text(html: str) -> list[str]:
    return TEXT.text_in_force(html.encode("cp1252")).split("\n")


def _pages() -> list[Path]:
    return sorted(ARCHIVE.glob("*/*.htm.xz"))


def test_a_struck_paragraph_takes_its_linked_note_with_it() -> None:
    html = (
        "<p>Art. 1 kept wording</p>"
        "<p><strike>I - struck wording</strike> <a href='x.htm'>Note of the struck one</a></p>"
        "<p>II - wording kept (<a href='y.htm'>note of the kept one</a>)</p>"
    )
    assert _text(html) == ["Art. 1 kept wording", "II - wording kept (note of the kept one)"]
    assert TEXT.dropped_notes(html.encode()) == [
        {
            "line": 1,
            "note": "Note of the struck one",
            "next_line_kept": "II - wording kept (note of the kept one)",
        }
    ]


@pytest.mark.parametrize(
    "struck",
    [
        "<strike>struck</strike>",
        "<s>struck</s>",
        "<del>struck</del>",
        "<span style='text-decoration: line-through'>struck</span>",
    ],
)
def test_every_struck_markup_counts(struck: str) -> None:
    assert _text(f"<p>kept</p><p>{struck}(<a href='x'>Note</a>)</p>") == ["kept"]


def test_punctuation_around_the_note_does_not_keep_the_line() -> None:
    assert _text(
        "<p>kept</p><p><strike>struck</strike>.(<a href='x'>Note</a>) (<a href='y'>N2</a>)</p>"
    ) == ["kept"]


def test_a_note_with_no_struck_wording_on_its_line_is_kept() -> None:
    # Nothing was struck on the line: the rule cannot tell whose note it is, and keeps it.
    assert _text("<p>kept</p><p><a href='x'>(Note alone)</a></p>") == ["kept", "(Note alone)"]


def test_wording_left_beside_struck_wording_is_kept_with_its_note() -> None:
    html = "<p><strike>old</strike> new wording <a href='x'>(Note)</a></p>"
    assert _text(html) == ["new wording (Note)"]


def test_an_unlinked_remainder_is_wording_and_is_kept() -> None:
    # Text outside a link is never taken for a note, whatever it says; an anchor with no href
    # (a place marker) is not a link.
    assert _text("<p><strike>old</strike> (Note typed without a link)</p>") == [
        "(Note typed without a link)"
    ]
    assert _text("<p><strike>old</strike> <a name='art1'>Art. 1</a></p>") == ["Art. 1"]


def test_blank_struck_markup_drops_nothing() -> None:
    assert _text("<p><strike> &nbsp;</strike><a href='x'>Note</a></p>") == ["Note"]


def test_script_and_style_are_not_struck_wording() -> None:
    assert _text("<p><script>var a = 1;</script><a href='x'>Note</a></p>") == ["Note"]


def test_the_struck_wording_of_one_line_does_not_drop_the_next() -> None:
    html = "<p><strike>old</strike></p><p><a href='x'>(Note on its own line)</a></p><p>kept</p>"
    assert _text(html) == ["(Note on its own line)", "kept"]


def test_dropped_lines_of_the_archived_pages_are_notes_and_nothing_else_moves() -> None:
    """On every archived page: the text is the earlier text less the dropped lines, in order, and
    a dropped line holds no article, paragraph, item or annex heading."""
    assert _pages()
    total = 0
    for path in _pages():
        raw = lzma.decompress(path.read_bytes())
        lines = TEXT._lines(raw)
        kept = [ln for ln, gone in lines if not gone]
        assert TEXT.text_in_force(raw).split("\n") == kept
        notes = TEXT.dropped_notes(raw)
        assert [n["note"] for n in notes] == [ln for ln, gone in lines if gone]
        total += len(notes)
        for note in notes:
            assert not re.match(
                r"\W{0,3}(Art\.|§|Parágrafo único|ANEXO|[IVXLC]+ ?[-–]|[a-z]\))", note["note"]
            ), (
                path.name,
                note,
            )
        # The article boundaries the excerpt cutter reads are the same with and without them.
        heads = lambda rows: [m.group(0) for ln in rows for m in [TEXT._ART.match(ln)] if m]  # noqa: E731
        assert heads(kept) == heads([ln for ln, _ in lines])
    audit = json.loads((ROOT / "data/manifests/statute_legal_audit.json").read_text("utf-8"))
    assert audit["note_only_lines"]["dropped_by_the_builder"]["lines"] == total


def test_the_earlier_parser_gives_the_same_lines_before_any_is_dropped() -> None:
    """Needs git history: the parser of 4bd99c1 gives exactly the lines this one lists."""
    shown = subprocess.run(
        ["git", "show", BEFORE], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if shown.returncode != 0:
        pytest.skip("the commit before D119 is not in this copy")
    scope: dict = {}
    exec(compile(shown.stdout, BEFORE, "exec"), scope)  # noqa: S102 - committed code of this repo
    for path in _pages():
        raw = lzma.decompress(path.read_bytes())
        assert scope["text_in_force"](raw).split("\n") == [ln for ln, _ in TEXT._lines(raw)]
