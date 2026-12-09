"""Hostile tests of the standing of measurement files in the paper scaffold (DECISIONS.md D301).

The statute-mutant report committed with the wave-20 integration carries a control-failure list
that an independent control-only rerun did not reproduce. Each test plants one way of printing
from such a file all the same: reading it directly, reading a file that quotes its bytes,
resting a supported claim on it, deleting or emptying the standing record, misspelling a
standing, letting the row lapse by itself. The committed tree must hold the report and print no
count of it.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import measurement_standing as standing  # noqa: E402

import paper  # noqa: E402
from contabench.audit import claims_gate as gate  # noqa: E402

roadmap = paper.paper_roadmap
CLAIMS = gate.load_claims()
REPORT = "data/manifests/statute_mutants_report.json"
ADOPTION = "data/manifests/statute_report_adoption.json"
NEGATIVES = "paper/generated/tab-negative-results.tex"
RECORD = "statute-mutant-report-control-list"


@pytest.fixture
def box(tmp_path: Path) -> Path:
    """The files the gate reads, in a folder where they can be changed."""
    files = {paper.SPEC, paper.CLAIMS, paper.REGISTRY, paper.WITHDRAWAL, paper.FREEZE}
    files |= {paper.OUTLINE, paper.DECISIONS}
    files |= {ev["artifact"] for c in CLAIMS["claims"] for ev in c.get("evidence", [])}
    files |= set(roadmap.inputs(ROOT))
    for rel in sorted(files):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    shutil.copytree(ROOT / paper.PAPER, tmp_path / paper.PAPER)
    return tmp_path


def _edit_json(root: Path, rel: str, change) -> None:
    doc = json.loads((root / rel).read_text(encoding="utf-8"))
    change(doc)
    (root / rel).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _row(doc: dict) -> dict:
    return next(r for r in doc["records"] if r["id"] == RECORD)


def _fails(root: Path, *needles: str) -> bool:
    return any(all(n in p for n in needles) for p in roadmap.problems(paper, root, None))


def _control_count() -> str:
    """The length of the held report's control list, read from the report, never typed."""
    doc = json.loads((ROOT / REPORT).read_text(encoding="utf-8"))
    return str(len(doc["control_failures_not_counted_as_kills"]))


def _cells(tex: str) -> list[list[str]]:
    return [line.split(" & ") for line in tex.splitlines() if line.count(" & ") == 3]


# --- the committed tree ----------------------------------------------------------------------


def test_the_committed_report_is_held_as_unreproduced_by_its_exact_bytes() -> None:
    assert roadmap.problems(paper, ROOT, None) == []
    row = _row(standing.load(ROOT))
    assert row["artifact"] == REPORT and row["standing"] == "unreproduced"
    assert row["sha256"] == hashlib.sha256((ROOT / REPORT).read_bytes()).hexdigest()
    assert row["lapsed_by"] is None
    held = standing.held(ROOT, REPORT)
    assert held is not None and held.via is None and held.record == RECORD


def test_a_file_that_quotes_the_held_bytes_is_held_through_them() -> None:
    held = standing.held(ROOT, ADOPTION)
    assert held is not None and held.via == REPORT and held.standing == "unreproduced"
    assert standing.held(ROOT, paper.WITHDRAWAL) is None
    assert standing.held(ROOT, standing.STANDING) is None


def test_the_standing_record_carries_no_count() -> None:
    assert paper.text_problems("no digit here") == []
    doc = standing.load(ROOT)
    for text in (doc["what"], doc["what_it_is_not"], _row(doc)["what"]):
        assert paper.text_problems(text) == []


def test_the_generated_negative_results_print_no_count_or_verdict_of_the_held_report() -> None:
    tex = (ROOT / NEGATIVES).read_text(encoding="utf-8")
    assert paper.render_all(ROOT)[NEGATIVES] == tex
    spec = json.loads((ROOT / roadmap.ROADMAP).read_text(encoding="utf-8"))
    reading = [r for r in spec["negative_results"] if r.get("artifact") == REPORT]
    assert reading, "the rows are kept, not dropped"
    rows = [c for c in _cells(tex) if "statute\\_" in c[2] and "mutants" in c[2]]
    assert len(rows) == len(reading)
    for kind, text, said, recorded in rows:
        assert kind == "withheld"
        assert text.startswith("Withheld.") and "unreproduced measurement evidence" in text
        assert "not printed" in said and "entries" not in said
        assert _control_count() not in text + said
        assert "killed" not in text and "superseded" not in text
        assert "D301" in recorded
    assert f"{_control_count()} entries" not in tex


def test_no_generated_paper_file_prints_the_held_control_count_beside_the_report() -> None:
    count = _control_count()
    for rel, tex in paper.render_all(ROOT).items():
        for line in tex.splitlines():
            if "statute" in line and "mutants" in line:
                assert f"{count} entries" not in line, rel
                assert f": {count}" not in line, rel


def test_the_files_table_marks_the_held_files() -> None:
    tex = paper.render_all(ROOT)["paper/generated/tab-provenance.tex"]
    marked = [line for line in tex.splitlines() if "held as unreproduced, not printed" in line]
    assert len(marked) == 2
    assert any("mutants" in line for line in marked) and any("adoption" in line for line in marked)


# --- reading a held file ---------------------------------------------------------------------


def test_a_paper_value_read_from_the_held_report_is_refused(box: Path) -> None:
    def plant(doc: dict) -> None:
        doc["values"][0]["artifact"] = REPORT
        doc["values"][0]["pointer"] = "/control_failures_not_counted_as_kills"

    _edit_json(box, paper.SPEC, plant)
    found = paper.check(box)
    assert any("unreproduced measurement evidence" in p and REPORT in p for p in found)


def test_a_paper_value_read_from_a_file_quoting_the_held_bytes_is_refused(box: Path) -> None:
    def plant(doc: dict) -> None:
        doc["values"][0]["artifact"] = ADOPTION
        doc["values"][0]["pointer"] = "/class"

    _edit_json(box, paper.SPEC, plant)
    found = paper.check(box)
    assert any("quotes the bytes of " + REPORT in p and ADOPTION in p for p in found)


def test_a_scope_row_read_from_the_held_report_is_refused(box: Path) -> None:
    def plant(doc: dict) -> None:
        doc["scope"][0]["artifact"] = REPORT
        doc["scope"][0]["pointer"] = "/base_commit"

    _edit_json(box, roadmap.ROADMAP, plant)
    assert _fails(box, "unreproduced measurement evidence", "a scope row prints no value of it")


def test_a_supported_claim_cannot_rest_on_the_held_report(box: Path) -> None:
    def plant(doc: dict) -> None:
        claim = next(c for c in doc["claims"] if c["status"] == "supported" and c.get("evidence"))
        claim["evidence"][0]["artifact"] = REPORT

    _edit_json(box, paper.CLAIMS, plant)
    assert _fails(box, "unreproduced measurement evidence", "a supported claim does not rest")


# --- the record fails closed -----------------------------------------------------------------


def test_a_missing_standing_record_fails_and_nothing_is_built(box: Path) -> None:
    (box / standing.STANDING).unlink()
    assert _fails(box, standing.STANDING, "is missing")
    with pytest.raises(paper.PaperError):
        paper.render_all(box)


def test_emptying_the_record_does_not_return_the_count_to_the_table(box: Path) -> None:
    _edit_json(box, standing.STANDING, lambda d: d.__setitem__("records", []))
    assert paper.render_all(box)[NEGATIVES] != (box / NEGATIVES).read_text(encoding="utf-8")
    assert any(NEGATIVES in p for p in paper.check(box))


@pytest.mark.parametrize(
    ("change", "needle"),
    [
        (lambda d: d.__setitem__("schema", "contabench.other.v1"), "schema is"),
        (lambda d: d.__setitem__("note", "x"), "top-level keys"),
        (lambda d: d.__setitem__("records", {}), "/records is a list"),
        (lambda d: _row(d).__setitem__("standing", "reproduced"), "standing is one of"),
        (lambda d: _row(d).__setitem__("standing", "Unreproduced"), "standing is one of"),
        (lambda d: _row(d).pop("lapsed_by"), "keys are exactly"),
        (lambda d: _row(d).__setitem__("note", "x"), "keys are exactly"),
        (lambda d: _row(d).__setitem__("sha256", "F" * 64), "sha256 is"),
        (lambda d: _row(d).__setitem__("issue", "21"), "issue is an integer"),
        (lambda d: _row(d).__setitem__("issue", True), "issue is an integer"),
        (lambda d: _row(d).__setitem__("artifact", "../x.json"), "another file of the tree"),
        (lambda d: _row(d).__setitem__("decision", "D9999"), "is not an entry of DECISIONS.md"),
        (lambda d: _row(d).__setitem__("issue", 9999), "is not a heading of ISSUES.md"),
        (lambda d: _row(d).__setitem__("what", "It gave 38 failures."), "number 38 is typed"),
        (lambda d: _row(d).__setitem__("lapsed_by", "D301"), "does not lapse over the same bytes"),
        (lambda d: d["records"].append(dict(_row(d))), "unique"),
    ],
)
def test_a_malformed_or_unanchored_record_is_refused(box: Path, change, needle: str) -> None:
    _edit_json(box, standing.STANDING, change)
    found = roadmap.problems(paper, box, None)
    assert found and all(standing.STANDING in p for p in found)
    assert any(needle in p for p in found)


def test_a_repeated_key_in_the_record_is_refused(box: Path) -> None:
    path = box / standing.STANDING
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace('"standing": "unreproduced",', '"standing": "unreproduced",' * 2, 1),
        encoding="utf-8",
    )
    assert _fails(box, "repeated key standing")


@pytest.mark.parametrize("gone", [True, False])
def test_the_standing_does_not_lapse_because_the_file_moved(box: Path, gone: bool) -> None:
    if gone:
        (box / REPORT).unlink()
    else:
        _edit_json(box, REPORT, lambda d: d.__setitem__("survivors", []))
    assert _fails(box, RECORD, "lapses by a dated DECISIONS.md entry")


def test_a_lapse_names_an_entry_that_exists(box: Path) -> None:
    _edit_json(box, REPORT, lambda d: d.__setitem__("survivors", []))
    _edit_json(box, standing.STANDING, lambda d: _row(d).__setitem__("lapsed_by", "D9999"))
    assert _fails(box, RECORD, "lapsed_by 'D9999' is not an entry")
