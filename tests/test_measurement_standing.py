"""Hostile tests of the standing of measurement files in the paper scaffold (DECISIONS.md D303).

The statute-mutant report committed with the wave-20 integration carries a control-failure list
that an independent control-only rerun did not reproduce. Each test plants one way of printing
from such a file all the same: reading it directly, reading a file that quotes its bytes,
resting a supported claim on it, deleting or emptying the standing record, misspelling a
standing, letting the row lapse by itself. The committed tree must hold the report and print no
count of it.

Adapted at the wave-21 integration: D301 withdrew that report and keeps its bytes under
`data/withdrawn`; the standing row follows the bytes there as `withdrawn`. `REPORT` is that kept
copy, `TREE_REPORT` the restored earlier report the paper reads again, and `QUOTING` the adoption
history, which quotes the withdrawn digest. No negative-result row of the committed roadmap reads
the withdrawn copy, so the withheld row is exercised on a planted row.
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
TREE_REPORT = "data/manifests/statute_mutants_report.json"
REPORT = "data/withdrawn/statute_mutants_report_1257559/statute_mutants_report.json"
ADOPTION = "data/manifests/statute_report_adoption.json"
QUOTING = "data/manifests/statute_report_adoption_history.json"
NEGATIVES = "paper/generated/tab-negative-results.tex"
RECORD = "statute-mutant-report-control-list"


@pytest.fixture
def box(tmp_path: Path) -> Path:
    """The files the gate reads, in a folder where they can be changed."""
    files = {paper.SPEC, paper.CLAIMS, paper.REGISTRY, paper.WITHDRAWAL, paper.FREEZE}
    files |= {paper.OUTLINE, paper.DECISIONS}
    files |= {ev["artifact"] for c in CLAIMS["claims"] for ev in c.get("evidence", [])}
    files |= set(roadmap.inputs(ROOT)) | {REPORT, QUOTING}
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


def test_the_withdrawn_report_is_held_by_its_exact_bytes() -> None:
    assert roadmap.problems(paper, ROOT, None) == []
    row = _row(standing.load(ROOT))
    assert row["artifact"] == REPORT and row["standing"] == "withdrawn"
    assert row["sha256"] == hashlib.sha256((ROOT / REPORT).read_bytes()).hexdigest()
    assert row["lapsed_by"] is None
    held = standing.held(ROOT, REPORT)
    assert held is not None and held.via is None and held.record == RECORD


def test_a_file_that_quotes_the_held_bytes_is_held_through_them() -> None:
    held = standing.held(ROOT, QUOTING)
    assert held is not None and held.via == REPORT and held.standing == "withdrawn"
    assert standing.held(ROOT, TREE_REPORT) is None and standing.held(ROOT, ADOPTION) is None
    assert standing.held(ROOT, paper.WITHDRAWAL) is None
    assert standing.held(ROOT, standing.STANDING) is None


def test_the_standing_record_carries_no_count() -> None:
    assert paper.text_problems("no digit here") == []
    doc = standing.load(ROOT)
    for text in (doc["what"], doc["what_it_is_not"], _row(doc)["what"]):
        assert paper.text_problems(text) == []


def test_every_report_kept_under_data_withdrawn_has_an_applying_row() -> None:
    kept = sorted((ROOT / "data/withdrawn").glob("*/statute_mutants_report.json"))
    assert kept, "the withdrawn report is kept, not deleted"
    applying = {r["artifact"]: r for r in standing.applying(ROOT)}
    for path in kept:
        row = applying[path.relative_to(ROOT).as_posix()]
        assert row["standing"] == "withdrawn" and row["lapsed_by"] is None


def test_no_generated_paper_file_reads_or_counts_the_withdrawn_report() -> None:
    count = _control_count()
    spec = json.loads((ROOT / roadmap.ROADMAP).read_text(encoding="utf-8"))
    assert REPORT not in json.dumps(spec) and QUOTING not in json.dumps(spec)
    values = json.loads((ROOT / paper.SPEC).read_text(encoding="utf-8"))
    assert REPORT not in values["artifact_kinds"] and QUOTING not in values["artifact_kinds"]
    rendered = paper.render_all(ROOT)
    assert rendered[NEGATIVES] == (ROOT / NEGATIVES).read_text(encoding="utf-8")
    for rel, tex in rendered.items():
        assert "held as" not in tex, rel
        for line in tex.splitlines():
            if "statute" in line and "mutants" in line:
                assert f"{count} entries" not in line, rel
                assert f": {count}" not in line, rel


def test_a_negative_result_row_read_from_the_withdrawn_report_is_printed_withheld(
    box: Path,
) -> None:
    def plant(doc: dict) -> None:
        for row in doc["negative_results"]:
            if row.get("artifact") == TREE_REPORT:
                row["artifact"] = REPORT

    spec = json.loads((ROOT / roadmap.ROADMAP).read_text(encoding="utf-8"))
    reading = [r for r in spec["negative_results"] if r.get("artifact") == TREE_REPORT]
    assert reading
    _edit_json(box, roadmap.ROADMAP, plant)
    _edit_json(box, paper.SPEC, lambda d: d["artifact_kinds"].__setitem__(REPORT, "planted"))
    tex = paper.render_all(box)[NEGATIVES]
    rows = [c for c in _cells(tex) if "withdrawn" in c[2] and "mutants" in c[2]]
    assert len(rows) == len(reading)
    for kind, text, said, recorded in rows:
        assert kind == "withheld"
        assert text.startswith("Withheld.") and "withdrawn measurement evidence" in text
        assert "not printed" in said and "entries" not in said
        assert _control_count() not in text + said
        assert "killed" not in text and "superseded" not in text
        assert "D303" in recorded
    assert f"{_control_count()} entries" not in tex


# --- reading a held file ---------------------------------------------------------------------


def test_a_paper_value_read_from_the_held_report_is_refused(box: Path) -> None:
    def plant(doc: dict) -> None:
        doc["artifact_kinds"][REPORT] = "withdrawn report, planted"
        doc["values"][0]["artifact"] = REPORT
        doc["values"][0]["pointer"] = "/control_failures_not_counted_as_kills"

    _edit_json(box, paper.SPEC, plant)
    found = paper.check(box)
    assert any("withdrawn measurement evidence" in p and REPORT in p for p in found)


def test_a_paper_value_read_from_a_file_quoting_the_held_bytes_is_refused(box: Path) -> None:
    def plant(doc: dict) -> None:
        doc["artifact_kinds"][QUOTING] = "adoption history, planted"
        doc["values"][0]["artifact"] = QUOTING
        doc["values"][0]["pointer"] = "/schema"

    _edit_json(box, paper.SPEC, plant)
    found = paper.check(box)
    assert any("quotes the bytes of " + REPORT in p and QUOTING in p for p in found)


def test_a_scope_row_read_from_the_held_report_is_refused(box: Path) -> None:
    def plant(doc: dict) -> None:
        doc["scope"][0]["artifact"] = REPORT
        doc["scope"][0]["pointer"] = "/base_commit"

    _edit_json(box, roadmap.ROADMAP, plant)
    # The kept copy is under data/withdrawn, which the scaffold gate already refuses by path.
    assert _fails(box, REPORT, "is refused")


def test_a_supported_claim_cannot_rest_on_the_held_report(box: Path) -> None:
    def plant(doc: dict) -> None:
        claim = next(c for c in doc["claims"] if c["status"] == "supported" and c.get("evidence"))
        claim["evidence"][0]["artifact"] = REPORT

    _edit_json(box, paper.CLAIMS, plant)
    assert _fails(box, "withdrawn measurement evidence", "a supported claim does not rest")


# --- the record fails closed -----------------------------------------------------------------


def test_a_missing_standing_record_fails_and_nothing_is_built(box: Path) -> None:
    (box / standing.STANDING).unlink()
    assert _fails(box, standing.STANDING, "is missing")
    with pytest.raises(paper.PaperError):
        paper.render_all(box)


def test_emptying_the_record_does_not_make_the_withdrawn_report_printable(box: Path) -> None:
    def plant(doc: dict) -> None:
        for row in doc["negative_results"]:
            if row.get("artifact") == TREE_REPORT:
                row["artifact"] = REPORT

    _edit_json(box, roadmap.ROADMAP, plant)
    _edit_json(box, paper.SPEC, lambda d: d["artifact_kinds"].__setitem__(REPORT, "planted"))
    withheld = paper.render_all(box)[NEGATIVES]
    (box / NEGATIVES).write_text(withheld, encoding="utf-8")
    _edit_json(box, standing.STANDING, lambda d: d.__setitem__("records", []))
    assert paper.render_all(box)[NEGATIVES] != withheld
    assert any(REPORT in p and "is refused" in p for p in paper.check(box))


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
        (lambda d: _row(d).__setitem__("lapsed_by", "D303"), "does not lapse over the same bytes"),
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
        text.replace('"standing": "withdrawn",', '"standing": "withdrawn",' * 2, 1),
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
