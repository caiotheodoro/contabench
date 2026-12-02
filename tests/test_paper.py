"""Paper scaffold gate: it passes as committed and fails on each planted way of faking a figure."""

from __future__ import annotations

import json
import shutil
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import paper  # noqa: E402
from contabench.audit import claims_gate as gate  # noqa: E402

CLAIMS = gate.load_claims()
SPEC = json.loads((ROOT / paper.SPEC).read_text(encoding="utf-8"))


@pytest.fixture
def box(tmp_path: Path) -> Path:
    """A copy of what the gate reads: the paper, the registers and every claim artifact."""
    files = {paper.SPEC, paper.CLAIMS, paper.REGISTRY, paper.WITHDRAWAL, paper.FREEZE}
    files |= {ev["artifact"] for c in CLAIMS["claims"] for ev in c.get("evidence", [])}
    for rel in sorted(files):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    shutil.copytree(ROOT / paper.PAPER, tmp_path / paper.PAPER)
    assert paper.check(tmp_path) == []
    return tmp_path


def _edit(root: Path, rel: str, old: str, new: str) -> None:
    text = (root / rel).read_text(encoding="utf-8")
    assert old in text, f"{old!r} is not in {rel}"
    (root / rel).write_text(text.replace(old, new, 1), encoding="utf-8")


def _edit_json(root: Path, rel: str, change) -> None:
    doc = json.loads((root / rel).read_text(encoding="utf-8"))
    change(doc)
    (root / rel).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _fails(root: Path, needle: str) -> bool:
    return any(needle in p for p in paper.check(root))


def test_scaffold_passes_as_committed_and_its_artifacts_are_tracked() -> None:
    tracked = paper.tracked_files(ROOT)
    assert paper.check(ROOT, tracked) == []
    if tracked is not None:
        assert {e["artifact"] for e in SPEC["values"] + SPEC["tables"]} <= tracked


def test_every_floor_arm_has_a_row_in_every_floor_table() -> None:
    arms = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text(encoding="utf-8"))["arms"]
    assert len(arms) > 1
    tables = [t for t in SPEC["tables"] if t["claim"] == "C-FLOORS"]
    assert tables
    for table in tables:
        text = (ROOT / paper.GENERATED / f"{table['name']}.tex").read_text(encoding="utf-8")
        assert all(paper.tex_code(arm) in text for arm in arms), table["name"]
        assert f"generated/{table['name']}" in SPEC["required_inputs"]


def test_status_block_states_the_withdrawal_and_the_missing_tag() -> None:
    status = (ROOT / paper.GENERATED / "status.tex").read_text(encoding="utf-8")
    withdrawal = json.loads((ROOT / paper.WITHDRAWAL).read_text(encoding="utf-8"))
    freeze = json.loads((ROOT / paper.FREEZE).read_text(encoding="utf-8"))
    assert f"{withdrawal['status']} (decision {withdrawal['decision']}" in status
    assert f"ready to tag: {'yes' if freeze['ready_to_tag'] else 'no'}" in status
    for item in freeze["items"]:
        assert (paper.tex_id(item["id"]) in status) == (item["status"] != "pass")
    assert {"C-PILOT-WITHDRAWN", "C-NOT-FROZEN", "C-FLOORS"} <= set(SPEC["required_claims"])


def test_every_unsupported_claim_is_listed_and_no_value_rests_on_one() -> None:
    table = (ROOT / paper.GENERATED / "tab-open-claims.tex").read_text(encoding="utf-8")
    by_id = {c["id"]: c for c in CLAIMS["claims"]}
    for claim in CLAIMS["claims"]:
        assert (paper.tex_id(claim["id"]) + " &" in table) == (claim["status"] != "supported")
    for entry in SPEC["values"] + SPEC["tables"]:
        assert by_id[entry["claim"]]["status"] == "supported"
        assert by_id[entry["claim"]]["class"] not in paper.MODEL_ARM_CLASSES


def test_a_changed_artifact_or_an_edited_generated_value_is_stale(box: Path) -> None:
    for entry in SPEC["values"]:
        text = (box / paper.GENERATED / "values.tex").read_text(encoding="utf-8")
        line = next(ln for ln in text.splitlines() if ln.startswith(f"\\cbdef{{{entry['key']}}}"))
        (box / paper.GENERATED / "values.tex").write_text(
            text.replace(line, line.replace("}{", "}{x", 1)), encoding="utf-8"
        )
        assert _fails(box, "values.tex is not what the artifacts render"), entry["key"]
        (box / paper.GENERATED / "values.tex").write_text(text, encoding="utf-8")
    _edit(box, "paper/generated/tab-floors.tex", "0.4835", "0.4836")
    assert _fails(box, "tab-floors.tex is not what the artifacts render")
    paper.build(box)
    assert paper.check(box) == []
    _edit_json(box, "MEASUREMENT_CARD.json", lambda d: d["arms"]["stale_law"].update(deff=5.865))
    problems = paper.check(box)
    assert any("tab-floors.tex is not what" in p for p in problems)
    assert any("tab-provenance.tex is not what" in p for p in problems)
    (box / paper.GENERATED / "extra.tex").write_text("Accuracy.\n", encoding="utf-8")
    assert _fails(box, "extra.tex is not a file this builder writes")


@pytest.mark.parametrize(
    ("planted", "needle"),
    [
        ("Accuracy was 0.91 \\claim[C-FLOORS].", "number 0.91 is typed"),
        ("12 models were run.", "number 12 is typed"),
        ("It rose by 4\\%.", "number 4 is typed"),
        ("Agreement held on ninety percent of vectors.", "number word 'ninety'"),
        ("There were zero discrepancies.", "number word 'zero'"),
        ("Results: TBD.", "placeholder 'TBD'"),
        ("See Table~??.", "placeholder '??'"),
        ("\\todo{write this}", "placeholder"),
        ("The loss is \\cb{no-such-value} \\claim[C-FLOORS].", "is not a value of"),
        ("The fuzz drew \\cb{rfb-vectors} vectors.", "needs \\claim[C-RFB-AGREE] on its line"),
        (
            "The fuzz drew \\cb{rfb-vectors} vectors \\claim[C-FLOORS].",
            "needs \\claim[C-RFB-AGREE]",
        ),
        ("A new effect \\claim[C-NOT-REGISTERED].", "unknown claim"),
        ("See Table~\\ref{tab:model-results}.", "has no label"),
        ("As shown \\cite{arxiv:2599.99999}.", "is not a registered work"),
        ("\\includegraphics{curve}", "is not traceable"),
        ("\\num{0.5}", "is not traceable"),
        ("\\input{../results/table}", "is not a file under paper/"),
        ("The engine is bi-temporal.", "retired term"),
    ],
)
def test_planted_text_fails(box: Path, planted: str, needle: str) -> None:
    _edit(box, paper.MAIN, "\\section{Limitations}", f"\\section{{Limitations}}\n\n{planted}\n")
    assert _fails(box, needle), paper.check(box)


@pytest.mark.parametrize(
    "required",
    ["generated/status", "generated/tab-floors", "generated/tab-floors-selective"]
    + ["generated/tab-open-claims", "generated/tab-provenance"],
)
def test_dropping_or_commenting_out_a_mandatory_block_fails(box: Path, required: str) -> None:
    _edit(box, paper.MAIN, f"\\input{{{required}}}", f"% \\input{{{required}}}")
    assert _fails(box, f"required generated file {required} is not included")


def test_status_after_a_section_and_an_uncited_negative_claim_fail(box: Path) -> None:
    _edit(box, paper.MAIN, "\\input{generated/status}\n", "")
    _edit(box, paper.MAIN, "\\section{Floors}", "\\section{Floors}\n\\input{generated/status}")
    assert _fails(box, "the status block comes before the first section")
    text = (box / paper.MAIN).read_text(encoding="utf-8")
    (box / paper.MAIN).write_text(text.replace("\\claim[C-PILOT-NO-STALE]", ""), encoding="utf-8")
    assert _fails(box, "required claim C-PILOT-NO-STALE is cited by no hand-written source")


def _first_value(doc: dict, **changes: object) -> None:
    doc["values"][0].update(changes)


@pytest.mark.parametrize(
    ("changes", "needle"),
    [
        ({"claim": "C-TEMPORAL-FINDING"}, "is confirmatory"),
        ({"claim": "C-PILOT-NO-STALE"}, "is pilot"),
        ({"claim": "C-GOLD-REVIEW"}, "is open, not supported"),
        ({"claim": "C-RFB-AGREE"}, "is not an artifact of C-RFB-AGREE's evidence"),
        ({"claim": "C-INVENTED"}, "is not registered"),
        ({"artifact": "data/withdrawn/pilot_d043/llm_runs/x_summary.json"}, "is refused"),
        ({"artifact": "results/llm_runs/x_summary.json"}, "is refused"),
        ({"artifact": "results/test_frozen_summary.json"}, "names the held-out split"),
        ({"artifact": "data/manifests/not_there.json"}, "is not a JSON file in the tree"),
        ({"pointer": "/no_such_field"}, "does not resolve"),
        ({"format": {"kind": "int"}}, "is not an integer"),
        ({"key": "card-split2"}, "with no digit"),
        ({"key": "card-items"}, "duplicate key"),
        ({"equals": "test"}, "expected 'test'"),
    ],
)
def test_planted_specification_fails(box: Path, changes: dict, needle: str) -> None:
    _edit_json(box, paper.SPEC, lambda d: _first_value(d, **changes))
    assert _fails(box, needle), paper.check(box)


def test_untracked_artifact_held_out_result_and_typed_caption_fail(box: Path) -> None:
    assert any("is not tracked by git" in p for p in paper.check(box, tracked={"README.md"}))
    _edit_json(box, "MEASUREMENT_CARD.json", lambda d: d.update(split="test_frozen"))
    assert _fails(box, "is a result on the held-out split")
    shutil.copy(ROOT / "MEASUREMENT_CARD.json", box / "MEASUREMENT_CARD.json")
    _edit_json(box, paper.SPEC, lambda d: d["tables"][0].update(caption="Floors on 910 items."))
    assert _fails(box, "specification text: number 910 is typed")


def test_a_value_does_not_survive_the_pilot_being_withdrawn_or_a_null(box: Path) -> None:
    def to_null(doc: dict) -> None:
        doc["arms"]["stale_law"]["deff"] = None

    _edit_json(box, "MEASUREMENT_CARD.json", to_null)
    assert _fails(box, "is not a number")
    shutil.copy(ROOT / "MEASUREMENT_CARD.json", box / "MEASUREMENT_CARD.json")
    _edit_json(box, paper.WITHDRAWAL, lambda d: d.update(status="collected"))
    assert paper.check(box), "the withdrawn status is asserted, so a changed status stops the build"
    (box / paper.WITHDRAWAL).unlink()
    assert paper.check(box) == [f"{paper.WITHDRAWAL} is missing"]


def test_an_ungated_paper_source_fails(box: Path) -> None:
    (box / paper.PAPER / "appendix.tex").write_text("More text.\n", encoding="utf-8")
    assert _fails(box, "paper/appendix.tex: paper source is not in gated_documents")
    _edit(
        box, paper.MAIN, "\\appendix", "% <!-- BEGIN GENERATED: x -->\n% <!-- END GENERATED: x -->"
    )
    assert _fails(box, "may not declare a generated block")


def test_rendering_is_decimal_and_strict() -> None:
    dec = {"kind": "decimal", "places": 2}
    assert paper.render_value(Decimal("387.2172"), dec) == "387.22"
    assert paper.render_value(Decimal("0.125"), dec) == "0.12"  # half to even, on the literal
    assert paper.render_value(Decimal("0.135"), dec) == "0.14"
    assert paper.render_value("-3121.9657", {"kind": "decimal", "places": 4}) == "$-3{,}121.9657$"
    assert paper.render_value(10000, {"kind": "int"}) == "10{,}000"
    assert paper.render_value(Decimal("0.4835"), {"kind": "percent", "places": 1}) == "48.4\\%"
    assert paper.render_value(False, {"kind": "bool"}) == "no"
    card = paper.load_artifact(ROOT / "MEASUREMENT_CARD.json")
    assert isinstance(card["arms"]["stale_law"]["exact_accuracy"], Decimal)
    for value, fmt in (
        (True, {"kind": "int"}),
        (1.5, dec),
        (None, dec),
        ("n/a", dec),
        (Decimal("NaN"), dec),
        (Decimal("1.5"), {"kind": "int"}),
        (3, {"kind": "decimal", "places": 2.0}),
        ("", {"kind": "text"}),
        ("2026", {"kind": "date"}),
        (1, {"kind": "bool"}),
        (1, {"kind": "float"}),
    ):
        with pytest.raises(paper.PaperError):
            paper.render_value(value, fmt)
    assert paper.tex_escape("a_b & 5% {x}") == "a\\_b \\& 5\\% \\{x\\}"


def test_submission_is_refused_while_the_pilot_is_withdrawn_and_the_tag_is_absent() -> None:
    problems = paper.submission_problems(ROOT)
    withdrawal = json.loads((ROOT / paper.WITHDRAWAL).read_text(encoding="utf-8"))
    freeze = json.loads((ROOT / paper.FREEZE).read_text(encoding="utf-8"))
    assert any("pilot is withdrawn" in p for p in problems) == (withdrawal["status"] == "withdrawn")
    assert any("not ready for the tag" in p for p in problems) == (not freeze["ready_to_tag"])
    assert bool(problems) == (
        withdrawal["status"] == "withdrawn" or any(i["status"] != "pass" for i in freeze["items"])
    )


@pytest.mark.skipif(paper.engine() is None, reason="no LaTeX engine on PATH")
def test_it_compiles_and_an_undefined_value_or_reference_stops_the_compiler(box: Path) -> None:
    problems, pdf = paper.compile_pdf(box)
    assert problems == [] and pdf is not None and pdf.stat().st_size > 0
    _edit(box, paper.MAIN, "\\cb{rfb-vectors}", "\\cb{rfb-vectorz}")
    problems, pdf = paper.compile_pdf(box)
    assert pdf is None and any("rfb-vectorz is not defined" in p for p in problems)
    _edit(box, paper.MAIN, "\\cb{rfb-vectorz}", "\\cb{rfb-vectors}")
    _edit(box, paper.MAIN, "\\ref{tab:provenance}", "\\ref{tab:nowhere}")
    problems, pdf = paper.compile_pdf(box)
    assert pdf is None and any("Reference" in p for p in problems)
