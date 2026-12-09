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

import measurement_standing as standing  # noqa: E402

import paper  # noqa: E402
from contabench.audit import claims_gate as gate  # noqa: E402

CLAIMS = gate.load_claims()
SPEC = json.loads((ROOT / paper.SPEC).read_text(encoding="utf-8"))


@pytest.fixture
def box(tmp_path: Path) -> Path:
    """A copy of what the gate reads: the paper, the registers and every claim artifact."""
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
    table = (ROOT / paper.GENERATED / "tab-freeze-open.tex").read_text(encoding="utf-8")
    for item in freeze["items"]:
        assert (paper.tex_id(item["id"]) + " &" in table) == (item["status"] != "pass")
    assert "not decided" in status and "submission gate" in status
    assert {"C-PILOT-WITHDRAWN", "C-NOT-FROZEN", "C-FLOORS"} <= set(SPEC["required_claims"])


def test_every_unsupported_claim_is_listed_and_no_value_rests_on_one() -> None:
    table = (ROOT / paper.GENERATED / "tab-open-claims.tex").read_text(encoding="utf-8")
    by_id = {c["id"]: c for c in CLAIMS["claims"]}
    retired = (ROOT / paper.GENERATED / "tab-retired-claims.tex").read_text(encoding="utf-8")
    for claim in CLAIMS["claims"]:
        cell = paper.tex_id(claim["id"]) + " &"
        assert (cell in table) == (claim["status"] not in ("supported", "retired"))
        assert (cell in retired) == (claim["status"] == "retired")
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
    problems = paper.submission_problems(ROOT, runtime=False)
    withdrawal = json.loads((ROOT / paper.WITHDRAWAL).read_text(encoding="utf-8"))
    freeze = json.loads((ROOT / paper.FREEZE).read_text(encoding="utf-8"))
    assert any("pilot-not-withdrawn" in p for p in problems) == (
        withdrawal["status"] == "withdrawn"
    )
    assert any("ready-to-tag" in p for p in problems) == (not freeze["ready_to_tag"])
    assert SPEC["submission"]["paper_choice"] is None, "the choice of paper is the operator's"
    assert any("paper-choice-recorded" in p for p in problems)
    for stage in freeze["by_stage"]:
        failing = [i for i in freeze["items"] if i["stage"] == stage and i["status"] != "pass"]
        row = [p for p in problems if f"freeze-items-{stage.replace('_', '-')}:" in p]
        assert bool(row) == bool(failing)
        assert all(i["id"] in row[0] for i in failing)


def test_the_scaffold_gate_reads_no_submission_condition(box: Path) -> None:
    """Passing the scaffold gate is not readiness, and readiness is not needed to pass it."""
    assert paper.check(box) == []
    problems = paper.submission_problems(box, runtime=False)
    assert problems and all(p.startswith("submission gate, ") for p in problems)

    def all_pass(doc: dict) -> None:
        # ready_to_tag stays false: the register asserts it, so flipping it is a claim change.
        for item in doc["items"]:
            item["status"] = "pass"

    _edit_json(box, paper.FREEZE, all_pass)
    paper.build(box)
    assert paper.check(box) == []
    left = paper.submission_problems(box, runtime=False)
    assert not any("freeze-items" in p for p in left)
    assert any("ready-to-tag" in p for p in left)
    # A checklist that passes does not lift the withdrawal, the choice or the open claims.
    for needle in ("pilot-not-withdrawn", "paper-choice-recorded", "claims-of-the-temporal-paper"):
        assert any(needle in p for p in left), needle
    # A scaffold problem is reported under its own name and hides nothing behind it.
    _edit(box, paper.MAIN, "\\section{Limitations}", "\\section{Limitations}\n\nIt rose by 4\\%.\n")
    broken = paper.submission_problems(box, runtime=False)
    assert broken and all(p.startswith("scaffold gate: ") for p in broken)


def test_the_gate_table_is_the_submission_conditions_and_goes_stale_with_them(box: Path) -> None:
    table = (box / paper.GENERATED / "tab-gates.tex").read_text(encoding="utf-8")
    rows = paper.submission_conditions(box)
    assert {r["holds"] for r in rows} == {False}, (
        "nothing holds today; update the test with the tree"
    )
    for row in rows:
        assert paper.tex_id(row["id"]) + " &" in table
    for cid, _ in paper.RUNTIME_CONDITIONS:
        assert paper.tex_id(cid) + " & run time" in table
    _edit_json(
        box,
        paper.CLAIMS,
        lambda d: next(c for c in d["claims"] if c["id"] == "C-RFB-NEGCTRL").update(
            status="open", blocked_on="x"
        ),
    )
    problems = paper.check(box)
    assert any("is open, not supported" in p for p in problems)


def test_an_argument_step_stands_only_by_the_register(box: Path) -> None:
    by_id = {c["id"]: c["status"] for c in CLAIMS["claims"]}
    for step, missing in paper.argument_rows(ROOT, SPEC):
        assert missing == [c for c in step["claims"] if by_id[c] != "supported"]
    rows = {s["id"]: m for s, m in paper.argument_rows(ROOT, SPEC)}
    assert rows["finding"] and rows["gold-elsewhere"] and rows["reproduction"]
    table = (box / paper.GENERATED / "tab-argument.tex").read_text(encoding="utf-8")
    assert table.count("does not stand") == sum(bool(m) for m in rows.values())
    _edit(box, "paper/generated/tab-argument.tex", "does not stand: ", "stands; ")
    assert _fails(box, "tab-argument.tex is not what the artifacts render")
    paper.build(box)

    def step(**changes: object):
        return lambda d: d["argument"][0].update(changes)

    for changes, needle in (
        ({"claims": []}, "names the claims it rests on"),
        ({"claims": ["C-INVENTED"]}, "unknown claim C-INVENTED"),
        ({"step": "The engine covers 28 rules."}, "number 28 is typed"),
        ({"step": "The engine is bi-temporal."}, "retired term"),
        ({"paper": "survey"}, "paper is both, temporal or fallback"),
    ):
        original = (box / paper.SPEC).read_text(encoding="utf-8")
        _edit_json(box, paper.SPEC, step(**changes))
        assert _fails(box, needle), (changes, paper.check(box))
        (box / paper.SPEC).write_text(original, encoding="utf-8")


def test_the_choice_of_paper_is_recorded_only_with_its_decision_entry(box: Path) -> None:
    def choose(choice: object, decision: object):
        return lambda d: d["submission"].update(paper_choice=choice, decision=decision)

    for choice, decision, needle in (
        ("temporal", None, "/submission/decision names none"),
        ("fallback", "D999", "D999 is not an entry of DECISIONS.md"),
        ("survey", "D084", "is null or one of"),
        (None, "D084", "names a decision and no choice"),
    ):
        _edit_json(box, paper.SPEC, choose(choice, decision))
        assert _fails(box, needle), (choice, decision, paper.check(box))
    # An entry that exists and does not make the choice is refused as well (D108); the cases
    # of an entry that makes it, withdraws it or contradicts it are tests/test_paper_choice.py.
    _edit_json(box, paper.SPEC, choose("fallback", "D084"))
    assert _fails(box, "entry D084 does not make the choice"), paper.check(box)
    row = next(r for r in paper.submission_conditions(box) if r["id"] == "paper-choice-recorded")
    assert row["holds"] is False


@pytest.mark.parametrize(
    ("planted", "needle"),
    [
        ("\\cbdef{pilot-status}{collected}", "defines or counts"),
        ("\\def\\accuracy{high}", "defines or counts"),
        ("\\renewcommand{\\cb}{high}", "defines or counts"),
        ("\\newcounter{models}\\stepcounter{models}\\themodels", "defines or counts"),
        ("\\usepackage{results}", "package or class results is not on the list"),
        ("Accuracy was ０．９１.", "is typed"),
        ("It rose to ½ of the items.", "VULGAR FRACTION ONE HALF"),
        ("Coverage reached x².", "SUPERSCRIPT TWO"),
        ("It fell by a third.", "number word 'third'"),
        ("The loss doubled; several arms lost.", "number word"),
    ],
)
def test_planted_definitions_packages_and_numerals_fail(
    box: Path, planted: str, needle: str
) -> None:
    _edit(box, paper.MAIN, "\\section{Limitations}", f"\\section{{Limitations}}\n\n{planted}\n")
    assert _fails(box, needle), paper.check(box)


def test_a_withdrawn_run_or_model_named_in_the_paper_fails(box: Path) -> None:
    identifiers = paper.withdrawn_identifiers(box)
    runs = json.loads((ROOT / paper.WITHDRAWAL).read_text(encoding="utf-8"))["runs"]
    assert runs and {r["run"] for r in runs} | {r["model_id"] for r in runs} <= set(identifiers)
    for rel in [*paper.hand_sources(ROOT), *paper.render_all(ROOT)]:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert paper.contamination_problems(text, identifiers) == [], rel
    original = (box / paper.MAIN).read_text(encoding="utf-8")
    for name in (runs[0]["model_id"], runs[0]["model_id"].rsplit("/", 1)[-1], runs[0]["run"]):
        _edit(
            box,
            paper.MAIN,
            "\\section{Limitations}",
            f"\\section{{Limitations}}\n\nAs {name} shows.\n",
        )
        assert _fails(box, "a run or model of the withdrawn pilot"), name
        (box / paper.MAIN).write_text(original, encoding="utf-8")


def test_withdrawn_runs_model_summaries_and_nested_held_out_results_are_refused(box: Path) -> None:
    original = (box / paper.SPEC).read_text(encoding="utf-8")

    def pilot_runs(doc: dict) -> None:
        entry = next(e for e in doc["values"] if e["key"] == "pilot-runs")
        entry.update(pointer="/runs/0/n_items")

    _edit_json(box, paper.SPEC, pilot_runs)
    assert _fails(box, "describes the withdrawn runs; refused")
    (box / paper.SPEC).write_text(original, encoding="utf-8")
    # A withdrawn summary copied under a harmless name is still the summary of a model run.
    _edit_json(box, "MEASUREMENT_CARD.json", lambda d: d.update(model_id="any"))
    assert _fails(box, "is the summary of a model run")
    shutil.copy(ROOT / "MEASUREMENT_CARD.json", box / "MEASUREMENT_CARD.json")
    floor = "results/number_only_floor.json"
    _edit_json(box, floor, lambda d: d["directions"][0].update(target_split="test_frozen"))
    assert _fails(box, "carries a result on the held-out split")
    shutil.copy(ROOT / floor, box / floor)
    outside = box.parent / f"{box.name}_outside.json"
    shutil.copy(ROOT / "MEASUREMENT_CARD.json", outside)
    (box / "MEASUREMENT_CARD.json").unlink()
    (box / "MEASUREMENT_CARD.json").symlink_to(outside)
    assert _fails(box, "is a link or leaves the tree")


def test_a_file_the_gate_does_not_read_and_a_second_values_file_fail(box: Path) -> None:
    for name in ("numbers.sty", "results.csv", "curve.pdf", "article.cls"):
        (box / paper.PAPER / name).write_text("0.91\n", encoding="utf-8")
        assert _fails(box, f"paper/{name}: not a file this gate reads"), name
        (box / paper.PAPER / name).unlink()
    _edit(box, paper.MACROS, "\\makeatother", "\\makeatother\n\\cbdef{pilot-status}{collected}")
    assert _fails(box, "a value is defined only in generated/values.tex")
    shutil.copy(ROOT / paper.MACROS, box / paper.MACROS)
    _edit(box, paper.MAIN, "\\input{generated/values}\n", "")
    _edit(box, paper.MAIN, "\\appendix", "\\input{generated/values}\n\\appendix")
    assert _fails(box, "generated/values is included once, before every generated file")


def test_every_file_read_is_in_the_artifact_table_with_a_stated_kind(box: Path) -> None:
    read = paper.read_artifacts(ROOT, SPEC)
    assert {e["artifact"] for e in SPEC["values"] + SPEC["tables"]} <= set(read)
    assert set(read) == set(SPEC["artifact_kinds"])
    table = (ROOT / paper.GENERATED / "tab-provenance.tex").read_text(encoding="utf-8")
    for rel in read:
        assert paper.tex_code(rel) in table
        assert paper.tex_code(paper.sha256_file(ROOT / rel)[:12]) in table or rel == paper.SPEC
    _edit_json(box, paper.SPEC, lambda d: d["artifact_kinds"].pop("MEASUREMENT_CARD.json"))
    assert _fails(box, "states no kind under /artifact_kinds")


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
    _edit(box, paper.MAIN, "\\ref{tab:nowhere}", "\\ref{tab:provenance}")
    wide = "\\noindent\\cbcode{" + "x" * 150 + "}"
    _edit(box, paper.MAIN, "\\section{Limitations}", f"\\section{{Limitations}}\n\n{wide}\n")
    problems, pdf = paper.compile_pdf(box)
    assert pdf is None and any("overflows its box" in p for p in problems)
