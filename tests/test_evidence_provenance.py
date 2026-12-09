"""Evidence provenance (DECISIONS.md D153): the labels of the stand-in exercise, the planting
record, the scripted controls, the offline Planalto check and the live rechecks are what the
tree gives, and the readings a label rules out are refused.

No test here starts a pytest process, fetches anything or builds a `test_frozen` item. The
refusals are shown on copies of the committed files under `tmp_path`.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", ROOT / f"scripts/{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


EP = _load("evidence_provenance")
HASHES = _load("planalto_source_hashes")
MANIFEST = json.loads((ROOT / EP.OUT_REL).read_text(encoding="utf-8"))

COPIED = (
    ".gitignore",
    "scripts/review_kind_plantings.py",
    "scripts/named_defects_logged_run.py",
    EP.NAMED_INCOMPLETE_REL,
    EP.REVIEWER_LEDGER_REL,
    EP.NAMED_RESUMED_JOURNAL_REL,
    EP.NAMED_W15_BASELINE_JOURNAL_REL,
    EP.NAMED_W15_BASELINE_LOG_REL,
    "src/contabench/validators/review_score.py",
    "src/contabench/validators/review_workflow.py",
    "tests/test_review_pack.py",
    "tests/test_review_hardening.py",
    "tests/test_review_negative_controls.py",
    "tests/test_review_reviewer_kind.py",
    EP.SPEC_REL,
    *EP.PAPER_FILES,
)


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """The files the build reads, copied; nothing in the tree is changed by a test."""
    for rel in COPIED:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, tmp_path / rel)
    (tmp_path / "data/manifests").mkdir(parents=True, exist_ok=True)
    for path in (ROOT / "data/manifests").glob("*.json"):
        shutil.copy2(path, tmp_path / "data/manifests" / path.name)
    for path in (ROOT / "data/withdrawn").glob("statute_mutants_report_*/*.json"):
        to = tmp_path / path.relative_to(ROOT)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, to)
    return tmp_path


def _edit(tree: Path, rel: str, change) -> None:
    data = json.loads((tree / rel).read_text(encoding="utf-8"))
    change(data)
    (tree / rel).write_text(json.dumps(data), encoding="utf-8")


def _problems(tree: Path) -> str:
    return "\n".join(EP.build(tree)["problems"])


# --- the committed files ------------------------------------------------------------------


def test_the_committed_manifest_and_block_are_what_the_tree_gives() -> None:
    assert EP.differences() == []
    assert MANIFEST == EP.build()


def test_the_copy_the_refusal_tests_use_builds_what_the_tree_builds(tree: Path) -> None:
    assert EP.build(tree) == EP.build()


def test_no_labelled_record_is_production_evidence_and_each_says_what_it_is_not() -> None:
    assert MANIFEST["n_records"] == len(MANIFEST["records"]) == len(EP.RECORDS)
    assert MANIFEST["n_records_that_are_production_evidence"] == 0
    assert MANIFEST["problems"] == []
    for name, record in MANIFEST["records"].items():
        assert record["class"] in EP.CLASSES, name
        assert record["production_evidence"] is False, name
        assert record["not_evidence_of"], name
        assert record["production_counterpart"]["command"], name
        for rel in record["labelled_files"]:
            assert (ROOT / rel).is_file(), rel


def test_the_facts_are_read_from_the_labelled_files_and_not_typed() -> None:
    exercise = json.loads((ROOT / EP.EXERCISE_REL).read_text(encoding="utf-8"))
    report = json.loads((ROOT / EP.REPORT_REL).read_text(encoding="utf-8"))
    regen = MANIFEST["records"]["regeneration_only_exercise"]["facts"]
    assert regen["scenarios"] == exercise["n_scenarios"]
    assert regen["scenarios_held"] == exercise["n_held"]
    assert (
        regen["mutants_the_committed_report_lists_as_killed_only_by_a_regeneration_gate"]
        == report["killed_only_by_regeneration_gate"]
    )
    assert regen["the_tree_holds_a_recheck_file"] is (ROOT / EP.RECHECK_REL).exists()
    plantings = json.loads((ROOT / EP.PLANTINGS_REL).read_text(encoding="utf-8"))
    kind = MANIFEST["records"]["review_kind_plantings"]["facts"]
    assert kind["plantings"] == plantings["n_plantings"]
    assert kind["reviewer_response_files_in_the_tree"] == len(list(ROOT.glob(EP.REVIEW_GLOB)))
    log = json.loads((ROOT / EP.SOURCE_LOG_REL).read_text(encoding="utf-8"))
    source = MANIFEST["records"]["source_archive_live_recheck"]["facts"]
    assert source["runs_logged"] == len(log["runs"])
    assert source["runs_complete"] == sum(run["complete"] for run in log["runs"])
    controls = json.loads((ROOT / EP.CONTROLS_REL).read_text(encoding="utf-8"))
    closure = MANIFEST["records"]["closure_controls"]["facts"]
    assert closure["controls"] == controls["n_controls"]
    assert closure["controls_held"] == controls["n_held"]
    journal_rows = [
        json.loads(line)
        for line in (ROOT / EP.NAMED_INCOMPLETE_REL).read_text(encoding="utf-8").splitlines()
    ]
    named = MANIFEST["records"]["named_defect_wave9_incomplete_journal"]["facts"]
    assert named["lines"] == len(journal_rows)
    assert named["headers"] == sum(row.get("event") == "header" for row in journal_rows)
    assert named["end_event"] is None
    assert named["run_adoption_record_in_the_tree"] is (ROOT / EP.NAMED_RUN_RECORD_REL).exists()
    intake_record = json.loads((ROOT / EP.REVIEWER_INTAKE_REL).read_text(encoding="utf-8"))
    intake = MANIFEST["records"]["reviewer_answer_intake"]["facts"]
    assert intake["questions"] == intake_record["index"]["n_questions"]
    assert intake["controls"] == intake_record["controls"]["n_controls"]
    assert intake["controls_held"] == intake_record["controls"]["expectations_held"]
    assert intake["answers_in_the_consequence_engine"] == intake_record["consequences"]["n_answers"]
    ledger = json.loads((ROOT / EP.REVIEWER_LEDGER_REL).read_text(encoding="utf-8"))
    assert intake["answer_ledger_records"] == len(ledger["records"])


def test_guard_gb_evidence_and_control_records_are_labelled_without_promotion() -> None:
    records = MANIFEST["records"]
    adopted = records["guard_gb_adopted_evidence"]
    assert adopted["class"] == "adopted_unreproduced_measurement_claim"
    assert adopted["labelled_files"] == [EP.LEAK_EVIDENCE_REL, EP.LEAK_ACCESS_REL]
    assert adopted["facts"]["last_access"]["kind"] == "adopted"
    assert adopted["facts"]["last_access"]["authorized_by"] is None
    assert adopted["facts"]["last_access"]["reproduced_since"] is False
    assert adopted["facts"]["evidence_sha256_matches_the_record"] is True
    assert adopted["production_evidence"] is False
    code, line = EP.require_production(EP.LEAK_EVIDENCE_REL)
    assert code == 2 and "adopted_unreproduced_measurement_claim" in line
    assert "operator-authorized" in line

    rehearsal = records["guard_gb_probe_rehearsal"]
    assert rehearsal["class"] == "stand_in_exercise"
    assert rehearsal["facts"]["test_frozen_built"] is False
    assert rehearsal["facts"]["stand_in_says_about_test_frozen"] == "nothing"
    assert (
        rehearsal["facts"]["authorization_cases"] == rehearsal["facts"]["authorization_cases_held"]
    )

    design = records["guard_gb_renewal_design"]
    assert design["class"] == "stand_in_exercise"
    assert design["facts"]["statement"]["measures_guard_gb"] is False
    assert design["facts"]["usable_at_freeze"] is False

    guards = records["frozen_guard_controls"]
    assert guards["class"] == "scripted_control"
    assert guards["facts"]["all_held"] is True
    assert guards["facts"]["accesses_issued_from_the_tree"] == 0

    boundary = records["reproducibility_boundary_controls"]
    assert boundary["class"] == "offline_check"
    assert boundary["facts"]["gb_evidence_class"] == "adopted_stale_unusable_at_freeze"
    assert boundary["facts"]["static_controls_all_passed"] is True


def test_the_adopted_guard_gb_label_goes_stale_if_authorization_or_reproduction_appears(
    tree: Path,
) -> None:
    def authorized(log: dict) -> None:
        log["accesses"][-1]["kind"] = "authorized"

    _edit(tree, EP.LEAK_ACCESS_REL, authorized)
    assert "no longer the adopted pre-D058 record" in _problems(tree)

    def reproduced(log: dict) -> None:
        log["accesses"][-1]["reproduced_since"] = True

    _edit(tree, EP.LEAK_ACCESS_REL, reproduced)
    assert "reproduction of the adopted evidence is claimed" in _problems(tree)


def test_paper_scaffold_may_cite_the_stale_leak_evidence_only_as_a_negative_status() -> None:
    rows = [
        row
        for row in MANIFEST["paper_files_that_name_a_labelled_file"]
        if row["reads"] == EP.LEAK_EVIDENCE_REL
    ]
    assert len(rows) == 2
    assert all(row["status_citation_only"] is True for row in rows)


def test_removing_the_stale_stigma_makes_a_paper_reference_a_refusal(tree: Path) -> None:
    def unstale(values: dict) -> None:
        values["artifact_kinds"][EP.LEAK_EVIDENCE_REL] = "overlap evidence"

    _edit(tree, "data/paper/paper_values.json", unstale)
    assert "data/paper/paper_values.json names data/manifests/leak_probe.json" in _problems(tree)


def test_the_committed_mutation_report_is_not_the_report_of_a_scratch_copy() -> None:
    report = json.loads((ROOT / EP.REPORT_REL).read_text(encoding="utf-8"))
    assert "stand_in" not in report
    exercise = _load("regeneration_only_exercise")
    assert "stand_in" in json.loads(exercise.stand_in_report(("M01",)))


def test_the_planting_record_binds_no_planted_file_and_the_label_says_so() -> None:
    kind = MANIFEST["records"]["review_kind_plantings"]["facts"]
    assert kind["a_planted_file_is_bound_by_hash"] is False
    assert kind["the_record_names_a_commit"] is False
    assert set(kind["files_a_planting_changes"]).isdisjoint(kind["files_the_record_binds_by_hash"])


def test_the_incomplete_named_defect_journal_is_immutable_and_manifestly_not_a_matrix() -> None:
    facts = MANIFEST["records"]["named_defect_wave9_incomplete_journal"]["facts"]
    raw = (ROOT / EP.NAMED_INCOMPLETE_REL).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == facts["sha256"]
    assert facts["sha256"] == "0e3f1dcb55870588282fdc71da68eb17a3df536b3cf06d7cceffbb313bff60d1"
    assert facts["copies_of_a_full_run"] == 29
    assert facts["n_copies_with_a_row"] == 22
    assert facts["copies_started_without_a_row"] == ["P05", "L01", "L02"]
    assert facts["copies_not_started"] == ["L03", "L04", "G01", "G02"]
    assert facts["last_event"] == {"event": "start", "id": "unmodified", "rc": None}
    code, line = EP.require_production(EP.NAMED_INCOMPLETE_REL)
    assert code == 2 and "incomplete_run_journal" in line
    assert "completed named-defect matrix" in line


def test_the_incomplete_journal_label_refuses_an_end_row(tree: Path) -> None:
    with (tree / EP.NAMED_INCOMPLETE_REL).open("a", encoding="utf-8") as handle:
        handle.write('{"at":"2099-01-01T00:00:00Z","event":"end","rc":3}\n')
    assert "incomplete-journal label is stale" in _problems(tree)


def test_the_reviewer_answer_intake_is_labelled_scripted_control_not_an_answer() -> None:
    record = MANIFEST["records"]["reviewer_answer_intake"]
    facts = record["facts"]
    assert record["class"] == "scripted_control"
    assert record["labelled_files"] == [EP.REVIEWER_INTAKE_REL]
    assert record["production_evidence"] is False
    assert facts["the_artifact_says_no_answer_is_in_the_tree"] is True
    assert facts["the_artifact_says_no_professional_was_asked"] is True
    assert facts["answer_ledger_records"] == 0
    assert facts["every_control_answer_is_planted_and_synthetic"] is True
    assert facts["controls"] == facts["controls_held"]
    assert facts["the_artifact_says_it_is_not_part_of_the_blind_review_pack"] is True
    code, line = EP.require_production(EP.REVIEWER_INTAKE_REL)
    assert code == 2 and "scripted_control" in line
    assert "no professional" in line or "none was" in line
    code, line = EP.require_claim("tax_professional_answer_recorded")
    assert code == 2 and "no professional has been asked" in line


def test_the_reviewer_answer_intake_label_goes_stale_when_an_answer_or_a_live_control_appears(
    tree: Path,
) -> None:
    def answer(ledger: dict) -> None:
        ledger["records"].append({"question": "L2-1", "alternative": "a"})
        ledger["what"] = ledger["what"].replace("Empty:", "Answers:")

    _edit(tree, EP.REVIEWER_LEDGER_REL, answer)
    assert "the label is stale" in _problems(tree)

    def control(intake: dict) -> None:
        intake["controls"]["expectations_held"] -= 1

    tree2 = tree
    _edit(tree2, EP.REVIEWER_INTAKE_REL, control)
    assert "no longer planted and synthetic" in _problems(tree2)


def test_every_claim_that_holds_has_no_reason_and_every_other_has_one() -> None:
    for name, claim in MANIFEST["claims"].items():
        assert (claim["if_not_because"] is None) is claim["holds"], name
    never = (
        "regeneration_only_recheck_of_the_committed_report_exists",
        "professional_review_response_exists",
        "tax_professional_answer_recorded",
        "planalto_pages_compared_with_a_raw_cache_in_a_clean_checkout",
        "source_archive_live_recheck_independent",
        "closure_gate_signed_by_the_operator",
        "named_defect_matrix_adopted_from_the_completed_wave9_journal",
    )
    for name in never:
        assert MANIFEST["claims"][name]["holds"] is False, name


# --- refusals -----------------------------------------------------------------------------


def test_a_stand_in_report_at_the_real_path_is_refused(tree: Path) -> None:
    exercise = _load("regeneration_only_exercise")
    (tree / EP.REPORT_REL).write_bytes(exercise.stand_in_report(exercise.SEVEN))
    assert "carries the key stand_in" in _problems(tree)
    assert EP.differences(tree)


def test_a_recheck_file_beside_a_report_that_lists_no_mutant_is_refused(tree: Path) -> None:
    (tree / EP.RECHECK_REL).write_text(json.dumps({"rows": [{"id": "M01"}]}), encoding="utf-8")
    assert "the committed report lists no mutant" in _problems(tree)
    code, _ = EP.require_claim("regeneration_only_recheck_of_the_committed_report_exists", tree)
    assert code == 2


def test_a_recheck_file_that_names_other_mutants_than_the_report_is_refused(tree: Path) -> None:
    _edit(tree, EP.REPORT_REL, lambda d: d.update(killed_only_by_regeneration_gate=["M01"]))
    (tree / EP.RECHECK_REL).write_text(json.dumps({"rows": [{"id": "M14"}]}), encoding="utf-8")
    assert "does not name the mutants the committed report lists" in _problems(tree)
    (tree / EP.RECHECK_REL).write_text(json.dumps({"rows": [{"id": "M01"}]}), encoding="utf-8")
    assert _problems(tree) == ""
    # A recheck that is of the report is still not what the exercise record is.
    code, line = EP.require_production(EP.EXERCISE_REL, tree)
    assert code == 2 and "stand_in_exercise" in line


def test_an_exercise_record_that_stops_saying_stand_in_is_refused(tree: Path) -> None:
    _edit(tree, EP.EXERCISE_REL, lambda d: d.pop("stand_in"))
    assert "no longer says its report is a stand-in" in _problems(tree)


@pytest.mark.parametrize(
    "rel",
    [
        EP.EXERCISE_REL,
        EP.GAPS_REL,
        EP.CONTROLS_REL,
        EP.SOURCE_LIVE_REL,
        EP.PLANTINGS_REL,
        EP.NAMED_INCOMPLETE_REL,
        EP.REVIEWER_INTAKE_REL,
        EP.NAMED_RESUMED_JOURNAL_REL,
    ],
)
def test_a_closure_gate_that_would_close_on_a_labelled_file_is_refused(
    tree: Path, rel: str
) -> None:
    def add(spec: dict) -> None:
        spec["gates"].append(
            {
                "id": "planted-gate",
                "kind": "evidence",
                "owner": "reviewers",
                "probe": {"type": "all", "of": [{"type": "json", "path": rel, "op": "nonempty"}]},
            }
        )

    _edit(tree, EP.SPEC_REL, add)
    built = EP.build(tree)
    assert f"closure gate planted-gate would close on {rel}" in "\n".join(built["problems"])
    row = next(
        r
        for r in built["closure_gates_whose_probe_reads_a_labelled_file"]
        if r["gate"] == "planted-gate"
    )
    assert row["allowed_because"] is None


def test_the_one_gate_allowed_is_the_one_the_tree_has_and_it_asks_nothing_of_a_review() -> None:
    rows = MANIFEST["closure_gates_whose_probe_reads_a_labelled_file"]
    assert [(r["gate"], r["reads"]) for r in rows] == [
        (gate, path) for path, gates in EP.GATES_ALLOWED.items() for gate in gates
    ]
    for row in rows:
        assert row["allowed_because"] and row["kind"] == "engineering"
        assert row["owner"] == "session"


@pytest.mark.parametrize("paper", EP.PAPER_FILES)
def test_a_paper_file_that_names_a_labelled_file_is_refused(tree: Path, paper: str) -> None:
    _edit(tree, paper, lambda d: d.update(planted={"artifact": EP.EXERCISE_REL}))
    assert f"{paper} names {EP.EXERCISE_REL}" in _problems(tree)


def test_require_production_refuses_a_labelled_file_and_a_file_it_does_not_label() -> None:
    for record in MANIFEST["records"].values():
        for rel in record["labelled_files"]:
            code, line = EP.require_production(rel)
            assert code == 2 and line.startswith("REFUSED") and record["class"] in line
    code, line = EP.require_production("data/manifests/rfb_diff_fuzz_receipt.json")
    assert code == 3 and "not a statement that it is production evidence" in line
    code, _ = EP.require_production(EP.OUT_REL)
    assert code == 3


def test_require_gives_each_claim_its_committed_value_and_refuses_one_not_stated() -> None:
    for name, claim in MANIFEST["claims"].items():
        code, line = EP.require_claim(name)
        assert code == (0 if claim["holds"] else 2), name
        assert line.startswith("REFUSED") is not claim["holds"]
    code, line = EP.require_claim("everything_is_fine")
    assert code == 3 and line.startswith("REFUSED")


def test_a_second_complete_live_run_is_counted_and_is_still_not_independent(tree: Path) -> None:
    def add(log: dict) -> None:
        log["runs"].append(dict(log["runs"][-1], checked_at_utc="2099-01-01T00:00:00Z"))

    _edit(tree, EP.SOURCE_LOG_REL, add)
    _edit(tree, EP.SOURCE_LIVE_REL, lambda d: d.update(checked_at_utc="2099-01-01T00:00:00Z"))
    built = EP.build(tree)
    assert built["problems"] == []
    facts = built["records"]["source_archive_live_recheck"]["facts"]
    committed = MANIFEST["records"]["source_archive_live_recheck"]["facts"]
    assert facts["runs_complete"] == committed["runs_complete"] + 1
    assert built["claims"]["source_archive_live_recheck_complete_twice"]["holds"] is True
    assert built["claims"]["source_archive_live_recheck_independent"]["holds"] is False
    assert built["records"]["source_archive_live_recheck"]["production_evidence"] is False


def test_a_receipt_that_is_not_the_last_complete_run_of_its_log_is_refused(tree: Path) -> None:
    _edit(tree, EP.SOURCE_LIVE_REL, lambda d: d.update(checked_at_utc="2099-01-01T00:00:00Z"))
    assert "is not the last complete run" in _problems(tree)


def test_an_incomplete_live_run_is_logged_and_not_counted_as_a_repeat(tree: Path) -> None:
    def add(log: dict) -> None:
        log["runs"].append(dict(log["runs"][-1], checked_at_utc="2099-01-01T00:00:00Z"))
        log["runs"][-1]["complete"] = False

    _edit(tree, EP.SOURCE_LOG_REL, add)
    built = EP.build(tree)
    facts = built["records"]["source_archive_live_recheck"]["facts"]
    committed = MANIFEST["records"]["source_archive_live_recheck"]["facts"]
    assert facts["runs_logged"] == committed["runs_logged"] + 1
    assert facts["runs_complete"] == committed["runs_complete"]
    assert built["problems"] == []


def test_a_new_record_that_calls_itself_a_stand_in_is_listed_as_not_labelled(tree: Path) -> None:
    (tree / "data/manifests/new_thing.json").write_text(
        json.dumps({"what": "a rehearsal in scratch copies"}), encoding="utf-8"
    )
    files = EP.build(tree)["not_labelled_here"]["files"]
    assert {"path": "data/manifests/new_thing.json", "markers": ["scratch", "rehears"]} in files
    assert EP.differences(tree), "the committed manifest no longer lists every such record"
    labelled = {p for r in MANIFEST["records"].values() for p in r["labelled_files"]}
    assert labelled.isdisjoint(row["path"] for row in MANIFEST["not_labelled_here"]["files"])


# --- the repeat of the reviewer-kind plantings ---------------------------------------------


def _again(record: dict) -> dict:
    return json.loads(json.dumps(record))


def test_a_repeat_with_the_same_rows_says_so_and_one_with_a_moved_row_names_it(tree: Path) -> None:
    committed = json.loads((ROOT / EP.PLANTINGS_REL).read_text(encoding="utf-8"))
    git = {"commit": "0" * 40, "tracked_files_changed": []}
    sha = EP._sha(tree / EP.PLANTINGS_REL)
    same = EP.repeat_record(committed, _again(committed), tree, git, sha)
    assert same["every_row_is_the_committed_record's"] is True and same["rows_that_differ"] == []
    assert sorted(same["source_file_sha256"]) == sorted({r["file"] for r in committed["plantings"]})
    (tree / EP.REPEAT_REL).write_text(EP.render(same), encoding="utf-8")
    built = EP.build(tree)
    assert built["problems"] == []
    assert built["claims"]["review_kind_plantings_repeated_with_the_same_rows"]["holds"] is True
    assert built["claims"]["review_kind_repeat_is_of_the_planted_files_as_they_are"]["holds"]
    assert built["records"]["review_kind_plantings"]["production_evidence"] is False
    assert built["claims"]["professional_review_response_exists"]["holds"] is False

    moved = _again(committed)
    moved["plantings"][0]["reviewer_kind_tests_fail"] = False
    moved["plantings"][0]["reviewer_kind_tests_failing"] = []
    other = EP.repeat_record(committed, moved, tree, git, sha)
    assert other["every_row_is_the_committed_record's"] is False
    assert other["rows_that_differ"] == [committed["plantings"][0]["id"]]
    (tree / EP.REPEAT_REL).write_text(EP.render(other), encoding="utf-8")
    assert "did not give the committed rows" in _problems(tree)


def test_a_repeat_goes_stale_in_the_claims_when_a_planted_file_or_the_record_moves(
    tree: Path,
) -> None:
    committed = json.loads((ROOT / EP.PLANTINGS_REL).read_text(encoding="utf-8"))
    git = {"commit": "0" * 40, "tracked_files_changed": []}
    same = EP.repeat_record(
        committed, _again(committed), tree, git, EP._sha(tree / EP.PLANTINGS_REL)
    )
    (tree / EP.REPEAT_REL).write_text(EP.render(same), encoding="utf-8")
    source = tree / "src/contabench/validators/review_score.py"
    source.write_text(source.read_text(encoding="utf-8") + "\n# moved\n", encoding="utf-8")
    claims = EP.build(tree)["claims"]
    assert claims["review_kind_repeat_is_of_the_planted_files_as_they_are"]["holds"] is False
    assert claims["review_kind_plantings_repeated_with_the_same_rows"]["holds"] is True
    _edit(tree, EP.PLANTINGS_REL, lambda d: d.update(n_plantings=d["n_plantings"]))
    claims = EP.build(tree)["claims"]
    assert claims["review_kind_plantings_repeated_with_the_same_rows"]["holds"] is False


def test_the_committed_repeat_if_any_is_of_the_committed_record() -> None:
    path = ROOT / EP.REPEAT_REL
    if not path.exists():
        assert MANIFEST["records"]["review_kind_plantings"]["facts"]["repeat"] is None
        return
    repeat = json.loads(path.read_text(encoding="utf-8"))
    committed = json.loads((ROOT / EP.PLANTINGS_REL).read_text(encoding="utf-8"))
    assert repeat["committed_record_sha256"] == EP._sha(ROOT / EP.PLANTINGS_REL)
    assert repeat["n_plantings"] == committed["n_plantings"]
    assert repeat["plantings_are_the_committed_record's"] is True
    assert repeat["every_row_is_the_committed_record's"] is (repeat["rows_that_differ"] == [])
    assert "no reviewer has answered" in repeat["what"]


# --- the offline Planalto check -----------------------------------------------------------


@pytest.mark.parametrize(("cached", "kind"), [(0, "none"), (2, "partial"), (5, "all")])
def test_the_offline_check_says_in_words_what_it_compared(cached: int, kind: str) -> None:
    report = HASHES.check_report("corpus", 5, cached, [])
    assert report["cache_evidence"] == kind
    assert report["what_that_covers"] == HASHES.CACHE_EVIDENCE[kind]
    assert report["cached_pages_compared"] == cached and report["pages_in_the_manifest"] == 5


@pytest.mark.parametrize("set_name", ["corpus", "tipi"])
def test_require_cache_refuses_a_check_that_compared_no_fetched_page(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    set_name: str,
) -> None:
    argv = ["planalto_source_hashes.py", "--check", "--set", set_name, "--raw", str(tmp_path)]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as plain:
        HASHES.main()
    assert plain.value.code == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["cache_evidence"] == "none" and printed["cached_pages_compared"] == 0
    assert "says nothing about a fetched page" in printed["what_that_covers"]
    monkeypatch.setattr(sys, "argv", [*argv, "--require-cache"])
    with pytest.raises(SystemExit) as required:
        HASHES.main()
    assert required.value.code == 4
    assert "REFUSED" in capsys.readouterr().err


def test_the_label_of_the_offline_check_follows_the_ignore_file(tree: Path) -> None:
    sets = MANIFEST["records"]["planalto_offline_check"]["facts"]["sets"]
    for name, row in sets.items():
        assert row["raw_cache_is_ignored_by_git"] is True, name
        assert row["cached_pages_a_clean_checkout_compares"] == 0
    ignore = tree / ".gitignore"
    ignore.write_text(
        ignore.read_text(encoding="utf-8").replace("data/tipi/raw/\n", ""), encoding="utf-8"
    )
    assert "data/tipi/raw/ is no longer ignored by git" in _problems(tree)


# --- where it is said ---------------------------------------------------------------------


def test_the_targets_and_the_entry_exist() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in (
        "evidence-provenance:",
        "evidence-provenance-check:",
        "evidence-provenance-status:",
        "review-kind-plantings-repeat:",
        "planalto-hash-check-cached:",
    ):
        assert f"\n{target} ## " in makefile, target
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert "scripts/evidence_provenance.py" in decisions
    doc = (ROOT / EP.DOC_REL).read_text(encoding="utf-8")
    assert doc.count(EP.BEGIN) == 1 and doc.count(EP.END) == 1


def test_the_wave15_baseline_failure_is_labelled_lane_tree_evidence_only() -> None:
    record = MANIFEST["records"]["named_defect_wave15_baseline_failure"]
    facts = record["facts"]
    assert record["class"] == "baseline_failure_run_journal"
    assert record["labelled_files"] == [
        EP.NAMED_W15_BASELINE_JOURNAL_REL,
        EP.NAMED_W15_BASELINE_LOG_REL,
    ]
    assert record["production_evidence"] is False
    assert (
        facts["journal_sha256"]
        == hashlib.sha256((ROOT / EP.NAMED_W15_BASELINE_JOURNAL_REL).read_bytes()).hexdigest()
    )
    assert (
        facts["log_sha256"]
        == hashlib.sha256((ROOT / EP.NAMED_W15_BASELINE_LOG_REL).read_bytes()).hexdigest()
    )
    assert facts["header_identity"]["clone_head"] == ["8bf0f56a6d0c558184679cbdb9839abe13d25389"]
    assert facts["copies_with_a_row"] == ["unmodified"]
    assert facts["copies_started_without_a_row"] == []
    assert facts["reused_rows"] == []
    assert facts["end_event"]["rc"] == 1
    assert facts["log_rc_lines"] == ["rc=1"]
    assert len(facts["baseline_prior_suite_failing_tests"]) == 10
    assert facts["baseline_new_tests_fail"] is False
    assert any(
        "never a matrix" in item or "neutral-control matrix" in item
        for item in record["not_evidence_of"]
    )
    code, line = EP.require_production(EP.NAMED_W15_BASELINE_JOURNAL_REL)
    assert code == 2 and "baseline_failure_run_journal" in line


def test_the_wave15_baseline_label_refuses_a_row_beyond_the_baseline(tree: Path) -> None:
    with (tree / EP.NAMED_W15_BASELINE_JOURNAL_REL).open("a", encoding="utf-8") as handle:
        handle.write(
            '{"at":"2099-01-01T00:00:00Z","event":"row","id":"N-loss","seconds":1,'
            '"result":{"prior_suite_fails":false,"prior_suite_failing_tests":[],'
            '"new_tests_fail":false,"new_failing_tests":[]}}\n'
        )
    assert "rows beyond the unmodified copy" in _problems(tree)


def test_operator_execution_matrix_is_labelled_as_an_offline_check_not_evidence() -> None:
    record = MANIFEST["records"]["operator_evidence_execution_matrix"]
    assert record["class"] == "offline_check"
    assert record["labelled_files"] == [EP.OPERATOR_EVIDENCE_EXECUTION_REL]
    assert record["production_evidence"] is False
    assert record["problems"] == []
    facts = record["facts"]
    assert facts["the_artifact_says_it_decides_nothing"] is True
    assert facts["the_artifact_says_it_authorizes_nothing"] is True
    assert facts["the_artifact_says_no_professional_was_contacted"] is True
    assert facts["complete"] is False
    assert facts["open_state_matrix"] is True
    assert facts["track_ids"] == [
        "professional_review_minimum_blind",
        "legal_l234_sources_and_answers",
        "strict_parsing_unwalked_pairs_and_signoff",
        "loss_profile_choices",
        "h4_reading_signoff",
    ]


def test_operator_execution_matrix_label_refuses_a_completed_or_promoted_recording(
    tree: Path,
) -> None:
    def complete(data):
        data["overall"]["complete"] = True

    _edit(tree, EP.OPERATOR_EVIDENCE_EXECUTION_REL, complete)
    assert "open-state label is stale" in _problems(tree)

    def promote(data):
        data["production_evidence"] = True

    _edit(tree, EP.OPERATOR_EVIDENCE_EXECUTION_REL, promote)
    assert "the_artifact_says_it_is_not_production_evidence no longer holds" in _problems(tree)


def test_operator_evidence_endgame_is_labelled_as_an_offline_check_not_evidence() -> None:
    record = MANIFEST["records"]["operator_evidence_endgame"]
    assert record["class"] == "offline_check"
    assert record["labelled_files"] == [EP.OPERATOR_EVIDENCE_ENDGAME_REL]
    assert record["production_evidence"] is False
    assert record["problems"] == []
    facts = record["facts"]
    assert facts["the_artifact_says_it_decides_nothing"] is True
    assert facts["the_artifact_says_it_authorizes_nothing"] is True
    assert facts["the_artifact_says_it_executes_no_packet"] is True
    assert facts["complete"] is False
    assert facts["endgame_ready"] is False
    assert facts["open_state_reader"] is True
    assert facts["counts"]["operator_register_rows_undecided"] == 37
    assert facts["counts"]["open_closure_gates_needed_before_tag"] == 50
    assert set(facts["current_absence_or_open_states"]) == {
        "before_tag_gates_open",
        "h4_unsigned_unattested",
        "legal_ledgers_empty",
        "operator_rows_undecided",
        "professional_review_absent",
        "strict_parsing_unsigned",
        "unwalked_pair_execution_blocked",
    }
    assert all(facts["current_absence_or_open_states"].values())


def test_operator_evidence_endgame_label_refuses_a_completed_or_promoted_recording(
    tree: Path,
) -> None:
    def complete(data):
        data["overall"]["endgame_ready"] = True

    _edit(tree, EP.OPERATOR_EVIDENCE_ENDGAME_REL, complete)
    assert "open-state label is stale" in _problems(tree)

    def promote(data):
        data["production_evidence"] = True

    _edit(tree, EP.OPERATOR_EVIDENCE_ENDGAME_REL, promote)
    assert "the_artifact_says_it_is_not_production_evidence no longer holds" in _problems(tree)


def test_validation_receipt_portability_is_labelled_as_an_offline_check_not_evidence() -> None:
    record = MANIFEST["records"]["validation_receipt_portability"]
    assert record["class"] == "offline_check"
    assert record["labelled_files"] == [EP.VALIDATION_RECEIPT_PORTABILITY_REL]
    assert record["production_evidence"] is False
    assert record["problems"] == []
    facts = record["facts"]
    assert facts["schema_bound"] is True
    assert facts["consumer_controls_present"] is True
    assert facts["scratch_sterile_rule_present"] is True
    assert facts["fresh_clone_rule_present"] is True
    assert facts["classes"] == [
        "legacy_committed_receipt_limited",
        "portable_committed_local_receipt_noncryptographic",
    ]
    assert "hosted CI matrix evidence" in record["not_evidence_of"]
    assert (
        "a sterile, clean-room or independently reconstructed toolchain"
        in record["not_evidence_of"]
    )


def test_validation_receipt_portability_label_refuses_a_promoted_or_problem_recording(
    tree: Path,
) -> None:
    def promote(data):
        data["receipts"][0]["evidence_class"] = "sterile_environment_evidence"

    _edit(tree, EP.VALIDATION_RECEIPT_PORTABILITY_REL, promote)
    assert "overstates the evidence" in _problems(tree)

    def broken(data):
        data["consumer_controls"]["scratch_sterile_rule"] = "scratch is sterile"

    _edit(tree, EP.VALIDATION_RECEIPT_PORTABILITY_REL, broken)
    assert "scratch_sterile_rule_present no longer holds" in _problems(tree)


def test_owner_operator_prerequisites_is_labelled_as_an_offline_check_not_evidence() -> None:
    record = MANIFEST["records"]["owner_operator_prerequisites"]
    assert record["class"] == "offline_check"
    assert record["labelled_files"] == [EP.OWNER_OPERATOR_PREREQUISITES_REL]
    assert record["production_evidence"] is False
    assert record["problems"] == []
    facts = record["facts"]
    assert facts["the_artifact_says_it_decides_nothing"] is True
    assert facts["the_artifact_says_it_authorizes_nothing"] is True
    assert facts["the_artifact_says_it_executes_no_packet"] is True
    assert facts["the_artifact_says_it_runs_no_live_rfb_comparison"] is True
    assert facts["the_artifact_says_it_runs_no_probe"] is True
    assert facts["complete"] is False
    assert facts["ready_for_evidence_execution"] is False
    assert facts["open_state_consolidation"] is True
    assert facts["counts"]["operator_register_rows_undecided"] == 37
    assert facts["counts"]["open_closure_gates_needed_before_tag"] == 50
    assert facts["measurement_evidence_steps"] == {
        "guard_gb_leak": ["6"],
        "rfb_guard_g_a": ["5"],
    }
    assert set(facts["current_absence_or_open_states"]) == {
        "before_tag_gates_open",
        "guard_gb_adopted_stale_unusable",
        "h4_unsigned_unattested_key_not_enrolled",
        "legal_ledgers_empty",
        "operator_rows_undecided",
        "paper_choice_absent",
        "professional_review_absent",
        "rfb_receipt_file_bound_historical",
        "strict_parsing_unsigned_and_blocked",
    }
    assert all(facts["current_absence_or_open_states"].values())


def test_owner_operator_prerequisites_label_refuses_ready_or_promoted_recording(
    tree: Path,
) -> None:
    def ready(data):
        data["overall"]["ready_for_evidence_execution"] = True

    _edit(tree, EP.OWNER_OPERATOR_PREREQUISITES_REL, ready)
    assert "open-state label is stale" in _problems(tree)

    def promote(data):
        data["production_evidence"] = True

    _edit(tree, EP.OWNER_OPERATOR_PREREQUISITES_REL, promote)
    assert "the_artifact_says_it_is_not_production_evidence no longer holds" in _problems(tree)


# --- a withdrawn statute-mutant report is kept and never the tree's report (D301) ---------

STATUTE_WITHDRAWAL = "data/withdrawn/statute_mutants_report_1257559/withdrawal.json"
STATUTE_WITHDRAWN_REPORT = (
    "data/withdrawn/statute_mutants_report_1257559/statute_mutants_report.json"
)


def test_the_withdrawn_statute_report_is_labelled_and_is_not_production_evidence() -> None:
    record = MANIFEST["records"]["statute_report_withdrawals"]
    assert record["class"] == "withdrawn_unreproduced_measurement_report"
    assert record["production_evidence"] is False
    assert set(record["labelled_files"]) == {STATUTE_WITHDRAWAL, STATUTE_WITHDRAWN_REPORT}
    (row,) = record["facts"]["withdrawals"]
    assert row["cause"] is None
    assert row["preserved_bytes_are_the_recorded_report"] is True
    assert row["is_the_report_of_the_tree"] is False
    assert row["is_a_run_of_the_adoption_chain"] is False
    assert row["listed_by_the_adoption_history_as_withdrawn"] is True


def test_a_withdrawn_statute_report_put_back_as_the_tree_report_is_refused(tree: Path) -> None:
    shutil.copy2(tree / STATUTE_WITHDRAWN_REPORT, tree / EP.STATUTE_REPORT_REL)
    assert "the withdrawn report is the report of the tree" in _problems(tree)


def test_a_withdrawn_statute_report_whose_kept_bytes_moved_is_refused(tree: Path) -> None:
    kept = tree / STATUTE_WITHDRAWN_REPORT
    kept.write_bytes(kept.read_bytes() + b"\n")
    assert "the preserved bytes are not the report the record names" in _problems(tree)


def test_a_withdrawal_the_adoption_history_does_not_list_or_still_runs_is_refused(
    tree: Path,
) -> None:
    def back_in_the_chain(history: dict) -> None:
        row = history["withdrawn_runs"].pop()
        history["runs"].append({"report_sha256": row["report_sha256"]})

    _edit(tree, EP.STATUTE_HISTORY_REL, back_in_the_chain)
    problems = _problems(tree)
    assert "still a run of the adoption chain" in problems
    assert "does not list this withdrawal" in problems


def test_a_withdrawal_problem_of_the_adoption_history_is_a_problem_here(tree: Path) -> None:
    _edit(tree, EP.STATUTE_HISTORY_REL, lambda h: h["withdrawal_problems"].append("x: refused"))
    assert "x: refused" in _problems(tree)
