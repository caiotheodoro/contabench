"""Hostile tests of the roadmap tables of the paper scaffold (DECISIONS.md D133).

Each test plants one way of making the tables say more than the tree does: a typed number, an
operator's record that is no longer open with no entry deciding it, an open record left off the
table, a negative result whose file changed, an experiment that is not missing, an open claim
or gate left off the map, a command the Makefile does not have. The committed tree must pass,
and every operator record must be open in it.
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

import paper  # noqa: E402
from contabench.audit import claims_gate as gate  # noqa: E402

roadmap = paper.paper_roadmap
CLAIMS = gate.load_claims()
SPEC = json.loads((ROOT / roadmap.ROADMAP).read_text(encoding="utf-8"))
VALUES = json.loads((ROOT / paper.SPEC).read_text(encoding="utf-8"))
H4 = "data/manifests/h4_signoff.json"
STRICT = "data/manifests/strict_json_signoff.json"
MUTANTS = "data/manifests/statute_mutants_report.json"


def _survivors_against_the_row(doc: dict) -> None:
    """Make the planted statute report contradict the mutant-survivor row as the row stands.

    The row can name the old survivor (a non-empty list) or its supersession by a full report
    with no survivor (an empty list). The control is the contradiction, not one typed direction,
    so adopting a later full report does not require another change to this file.
    """
    row = next(r for r in SPEC["negative_results"] if r["id"] == "mutant-survivor")
    state = row.get("state", {})
    doc["survivors"] = ["M15"] if state.get("equals") == [] else []


@pytest.fixture
def box(tmp_path: Path) -> Path:
    """The files the gate reads, in a folder where they can be changed."""
    files = {paper.SPEC, paper.CLAIMS, paper.REGISTRY, paper.WITHDRAWAL, paper.FREEZE}
    files |= {paper.OUTLINE, paper.DECISIONS}
    files |= {ev["artifact"] for c in CLAIMS["claims"] for ev in c.get("evidence", [])}
    files |= set(roadmap.inputs(ROOT))
    files |= {row["artifact"] for row in standing.load(ROOT)["records"]}
    for rel in sorted(files):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    shutil.copytree(ROOT / paper.PAPER, tmp_path / paper.PAPER)
    return tmp_path


def _edit_json(root: Path, rel: str, change) -> None:
    doc = json.loads((root / rel).read_text(encoding="utf-8"))
    change(doc)
    (root / rel).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _problems(root: Path) -> list[str]:
    return roadmap.problems(paper, root, None)


def _fails(root: Path, needle: str) -> bool:
    return any(needle in p for p in _problems(root))


def _row(doc: dict, section: str, ident: str, key: str = "id") -> dict:
    return next(r for r in doc[section] if r[key] == ident)


# ------------------------------------------------------------------ the committed tree


def test_the_committed_roadmap_passes_and_its_tables_are_included_and_gated() -> None:
    assert roadmap.problems(paper, ROOT, paper.tracked_files(ROOT)) == []
    main = (ROOT / paper.MAIN).read_text(encoding="utf-8")
    for name in roadmap.TABLES:
        assert f"generated/{name}" in VALUES["required_inputs"], name
        assert f"\\input{{generated/{name}}}" in main, name
        assert f"{paper.GENERATED}/{name}.tex" in CLAIMS["gated_documents"], name
    assert set(roadmap.inputs(ROOT)) <= set(VALUES["artifact_kinds"])


def test_the_roadmap_specification_carries_no_number_and_no_typed_state() -> None:
    def strings(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key not in ("artifact", "pointer", "absent", "produces", "decided_by_pointer"):
                    yield from strings(value)
        elif isinstance(node, list):
            for value in node:
                yield from strings(value)
        elif isinstance(node, str):
            yield node

    for section in ("operator_records", "negative_results", "experiments", "reproduction", "scope"):
        for row in SPEC[section]:
            for text in strings(
                {
                    k: v
                    for k, v in row.items()
                    if k in ("what", "dimension", "covered", "not_covered")
                }
            ):
                assert paper.text_problems(text) == [], text
            assert not any(
                isinstance(v, (int, float)) and not isinstance(v, bool)
                for k, v in row.items()
                if k != "issue"
            )


def test_every_operator_record_is_open_in_the_committed_tree_and_printed_so() -> None:
    """This tree decides nothing for the operator: every record holds its open value."""
    table = (ROOT / paper.GENERATED / "tab-operator-open.tex").read_text(encoding="utf-8")
    rows = roadmap.operator_rows(paper, ROOT, SPEC)
    assert len(rows) > 1 and all(is_open for _, is_open in rows)
    assert all(row.get("decided_by") is None for row, _ in rows)
    assert table.count("open: the file holds") == len(rows) and "decided by" not in table
    assert VALUES["submission"]["paper_choice"] is None and VALUES["submission"]["decision"] is None
    listed = {(row["artifact"], row["pointer"]) for row, _ in rows}
    assert (paper.SPEC, "/submission/paper_choice") in listed
    for rel in roadmap.open_status_records(ROOT):
        assert (rel, "/status") in listed
    # The choices of the two sign-off records are rows or are covered by the record's status.
    for rel in (H4, STRICT):
        assert (rel, "/status") in listed


def test_every_claim_is_a_row_of_the_evidence_matrix_with_the_digest_of_each_file() -> None:
    table = (ROOT / paper.GENERATED / "tab-evidence-matrix.tex").read_text(encoding="utf-8")
    lines = table.splitlines()
    for claim in CLAIMS["claims"]:
        line = next(ln for ln in lines if ln.startswith(paper.tex_id(claim["id"]) + " &"))
        files = {ev["artifact"] for ev in claim.get("evidence", [])}
        assert ("no file" in line) == (not files), claim["id"]
        for rel in files:
            digest = paper.sha256_file(ROOT / rel)[: roadmap.SHA_PREFIX]
            assert roadmap._code(paper, digest) in line, (claim["id"], rel)
        assert f"& {claim['status'].replace('_', ' ')} &" in line


def test_every_open_gate_is_a_row_and_no_closed_gate_is() -> None:
    table = (ROOT / paper.GENERATED / "tab-closure-open.tex").read_text(encoding="utf-8")
    gates = json.loads((ROOT / roadmap.CLOSURE).read_text(encoding="utf-8"))["gates"]
    assert any(g["state"] != "closed" for g in gates)
    for g in gates:
        assert (paper.tex_id(g["id"]) + " &" in table) == (g["state"] != "closed"), g["id"]


def test_every_open_claim_and_open_evidence_gate_is_on_the_map() -> None:
    named = {c for row in SPEC["experiments"] for c in row.get("claims", [])}
    for claim in CLAIMS["claims"]:
        if claim["status"] not in ("supported", "retired"):
            assert claim["id"] in named
        else:
            assert claim["id"] not in named
    table = (ROOT / paper.GENERATED / "tab-missing-experiments.tex").read_text(encoding="utf-8")
    assert "(supported)" not in table and "(closed)" not in table


def test_the_exit_condition_column_is_what_the_makefile_says() -> None:
    _, steps = roadmap.makefile_targets(ROOT)
    assert {"lint", "test", "replay"} <= steps
    rows = {r["target"]: r for r in roadmap.reproduction_rows(paper, ROOT, SPEC)}
    assert steps <= set(rows)
    for target, row in rows.items():
        assert row["in_validate"] == (target in steps)
    assert not rows["paper-submission-check"]["in_validate"]
    assert rows["paper-submission-check"]["fails"]


# ------------------------------------------------------------------ typed numbers


@pytest.mark.parametrize(
    ("section", "ident", "field", "text"),
    [
        ("negative_results", "mutant-survivor", "what", "One of 51 planted errors survives."),
        ("negative_results", "pilot-withdrawn", "what", "Four hundred and eighty answers pend."),
        ("experiments", "confirmatory-run", "what", "A run on 3 frontier models."),
        ("operator_records", "paper-choice", "what", "Paper 2 or paper 1."),
        ("scope", "items", "covered", "62 trajectories."),
        ("scope", "items", "not_covered", "About ten percent of real filings."),
        ("scope", "items", "dimension", "Items (910)"),
    ],
)
def test_a_typed_number_in_a_roadmap_row_is_refused(
    box: Path, section: str, ident: str, field: str, text: str
) -> None:
    _edit_json(box, roadmap.ROADMAP, lambda d: _row(d, section, ident).update({field: text}))
    assert _fails(box, f"/{section} {ident}"), text
    assert any("number" in p for p in _problems(box))


def test_a_typed_number_in_a_reproduction_row_is_refused(box: Path) -> None:
    _edit_json(
        box,
        roadmap.ROADMAP,
        lambda d: _row(d, "reproduction", "test", "target").update(what="Runs 2354 tests."),
    )
    assert _fails(box, "/reproduction test")


def test_a_typed_state_of_a_command_is_refused(box: Path) -> None:
    for key, value in (("in_validate", True), ("fails", False), ("state", "passes")):
        _edit_json(
            box,
            roadmap.ROADMAP,
            lambda d, k=key, v=value: _row(d, "reproduction", "named-defects", "target").update(
                {k: v}
            ),
        )
        assert _fails(box, "is read, not typed"), key
        shutil.copy(ROOT / roadmap.ROADMAP, box / roadmap.ROADMAP)


def test_an_edited_roadmap_table_is_stale(box: Path) -> None:
    rel = f"{paper.GENERATED}/tab-operator-open.tex"
    text = (box / rel).read_text(encoding="utf-8")
    (box / rel).write_text(
        text.replace("open: the file holds", "decided: the file holds", 1), encoding="utf-8"
    )
    assert any(
        "tab-operator-open.tex is not what the artifacts render" in p for p in paper.check(box)
    )


# ------------------------------------------------------------------ operator nulls


@pytest.mark.parametrize(
    ("rel", "change", "ident"),
    [
        (H4, lambda d: d.update(status="signed"), "h-four-reading"),
        (H4, lambda d: d.update(status="signed", signed_by="the operator"), "h-four-reading"),
        (
            "data/manifests/h4_operator_key.json",
            lambda d: d.update(status="enrolled"),
            "h-four-key",
        ),
        (STRICT, lambda d: d.update(status="signed"), "strict-parsing-signoff"),
        (
            STRICT,
            lambda d: d["choices"].update(amount_type="decimal_string"),
            "strict-parsing-amount",
        ),
        (STRICT, lambda d: d["choices"].update(t1_real_envelope="bare"), "strict-parsing-envelope"),
        (paper.SPEC, lambda d: d["submission"].update(paper_choice="fallback"), "paper-choice"),
        (paper.SPEC, lambda d: d["submission"].update(paper_choice="temporal"), "paper-choice"),
    ],
)
def test_a_record_that_is_no_longer_open_is_refused_without_a_deciding_entry(
    box: Path, rel: str, change, ident: str
) -> None:
    _edit_json(box, rel, change)
    assert _fails(box, f"/operator_records {ident}: {rel}")
    assert _fails(box, "no longer holds its open value")


def test_naming_an_entry_that_does_not_exist_or_typing_one_over_an_open_record_is_refused(
    box: Path,
) -> None:
    _edit_json(box, H4, lambda d: d.update(status="signed"))
    _edit_json(
        box,
        roadmap.ROADMAP,
        lambda d: _row(d, "operator_records", "h-four-reading").update(decided_by="D900"),
    )
    assert _fails(box, "no longer holds its open value")
    shutil.copy(ROOT / H4, box / H4)
    _edit_json(
        box,
        roadmap.ROADMAP,
        lambda d: _row(d, "operator_records", "h-four-reading").update(decided_by="D068"),
    )
    assert _fails(box, "names a deciding entry while the record is open")


@pytest.mark.parametrize(
    "ident",
    [
        r["id"]
        for r in SPEC["operator_records"]
        if r["pointer"] in ("/status", "/submission/paper_choice")
    ],
)
def test_an_open_record_cannot_be_left_off_the_table(box: Path, ident: str) -> None:
    def drop(doc: dict) -> None:
        doc["operator_records"] = [r for r in doc["operator_records"] if r["id"] != ident]

    _edit_json(box, roadmap.ROADMAP, drop)
    assert _fails(box, "/operator_records")


def test_a_new_unsigned_record_is_found_though_no_row_names_it(box: Path) -> None:
    (box / "data/manifests/seed_signoff.json").write_text(
        json.dumps({"status": "unsigned", "decision": None}) + "\n", encoding="utf-8"
    )
    assert _fails(box, "data/manifests/seed_signoff.json has status unsigned")


def test_an_open_value_cannot_be_respelled_to_match_a_decided_record(box: Path) -> None:
    _edit_json(box, H4, lambda d: d.update(status="signed"))
    _edit_json(
        box,
        roadmap.ROADMAP,
        lambda d: _row(d, "operator_records", "h-four-reading").update(open_value="signed"),
    )
    assert _fails(box, "an open value is null or one of")
    shutil.copy(ROOT / H4, box / H4)
    _edit_json(box, STRICT, lambda d: d["choices"].update(amount_type="decimal_string"))
    _edit_json(
        box,
        roadmap.ROADMAP,
        lambda d: _row(d, "operator_records", "strict-parsing-amount").update(
            open_value="decimal_string"
        ),
    )
    assert _fails(box, "an open value is null or one of")


@pytest.mark.parametrize("text", ["", "-", "n/a", "0", "---", "null", "none", "TBD"])
def test_a_null_cannot_be_printed_as_a_blank_or_a_zero(box: Path, text: str) -> None:
    def change(doc: dict) -> None:
        column = next(c for t in doc["tables"] for c in t["columns"] if "null_text" in c)
        column["null_text"] = text

    _edit_json(box, paper.SPEC, change)
    spec = json.loads((box / paper.SPEC).read_text(encoding="utf-8"))
    assert any("hides a null" in p for p in roadmap.null_text_problems(spec))
    assert any("hides a null" in p or "TBD" in p or "placeholder" in p for p in paper.check(box))


def test_a_scope_row_cannot_print_a_null(box: Path) -> None:
    _edit_json(
        box,
        roadmap.ROADMAP,
        lambda d: _row(d, "scope", "registration").update(
            artifact=H4, pointer="/decision", equals=None
        ),
    )
    assert _fails(box, "the file holds null")


# ------------------------------------------------------------------ negative results


@pytest.mark.parametrize(
    ("rel", "change", "ident"),
    [
        (paper.WITHDRAWAL, lambda d: d.update(status="reinstated"), "pilot-withdrawn"),
        (paper.FREEZE, lambda d: d.update(ready_to_tag=True), "not-ready-to-tag"),
        (MUTANTS, _survivors_against_the_row, "mutant-survivor"),
        (
            MUTANTS,
            lambda d: d.update(control_failures_not_counted_as_kills=[]),
            "suite-in-a-copy-without-git",
        ),
        (
            "data/manifests/named_defects_report.json",
            lambda d: d.update(gate_list_held_by_neutral_edits=True),
            "named-defect-gate-lists",
        ),
        (
            "data/manifests/statute_legal_audit.json",
            lambda d: d.update(changes_no_excerpt_rule_or_gold=False),
            "legal-findings",
        ),
        (
            "data/manifests/loss_profile_derivation.json",
            lambda d: d["profiles"]["risk_adjusted"].update(status="derived"),
            "loss-profile-not-derived",
        ),
        (
            "data/manifests/ci_receipt.json",
            lambda d: d.update(all_observations_green=True),
            "hosted-runs-not-all-green",
        ),
    ],
)
def test_a_negative_result_whose_file_changed_fails_and_does_not_fade(
    box: Path, rel: str, change, ident: str
) -> None:
    _edit_json(box, rel, change)
    assert _fails(box, f"/negative_results {ident}: the file no longer says so")


def test_a_file_that_appears_ends_a_not_run_row_in_the_open(box: Path) -> None:
    """The rows this test planted against until D135 said the strict-parsing rehearsal had not
    run; the rehearsal then ran and the rows were changed in the open, which is what the gate
    asks for. The rows are put back here as they stood, in a copy that lacks the manifest, and
    the manifest then appears. The row of the tree that is still `not run` (no review file) is
    held the same way."""
    manifest = "data/manifests/strict_json_migration_rehearsal.json"
    (box / manifest).unlink(missing_ok=True)

    def put_back(doc: dict) -> None:
        doc["negative_results"].append(
            {
                "id": "strict-parsing-rehearsal",
                "kind": "not run",
                "what": "The rehearsal of the strict-parsing migrations never completed.",
                "state": {"absent": manifest},
                "decision": "D113",
                "issue": 25,
            }
        )
        doc["experiments"].append(
            {
                "id": "strict-parsing-rehearsal",
                "paper": "neither",
                "what": "The rehearsal of the strict-parsing migrations, run to its end.",
                "claims": [],
                "gates": ["issue-25-strict-json-rehearsal"],
                "produces": manifest,
                "needs": ["a long local run"],
            }
        )
        row = _row(doc, "reproduction", "strict-json-rehearsal-check", "target")
        row["fails_today_while"] = {"absent": manifest}

    _edit_json(box, roadmap.ROADMAP, put_back)
    needles = (
        "/negative_results strict-parsing-rehearsal: the file no longer says so",
        "/experiments strict-parsing-rehearsal: data/manifests/strict_json_",
        "/reproduction strict-json-rehearsal-check: the file no longer makes it",
    )
    for needle in needles:
        assert not _fails(box, needle), needle
    (box / manifest).write_text("{}\n", "utf-8")
    for needle in needles:
        assert _fails(box, needle), needle
    # The tree's own row: a response file that appears ends it and the experiment that owes it.
    assert not _fails(box, "/negative_results no-review-file: the file no longer says so")
    (box / "data/review").mkdir(parents=True, exist_ok=True)
    (box / "data/review/reviewer_a.json").write_text("{}\n", "utf-8")
    assert _fails(box, "/negative_results no-review-file: the file no longer says so")
    assert _fails(box, "/experiments professional-review: data/review/")


def test_the_withdrawal_cannot_be_dropped_from_the_negative_results(box: Path) -> None:
    def drop(doc: dict) -> None:
        doc["negative_results"] = [
            r for r in doc["negative_results"] if r.get("artifact") != paper.WITHDRAWAL
        ]

    _edit_json(box, roadmap.ROADMAP, drop)
    assert _fails(box, f"/negative_results has no row read from {paper.WITHDRAWAL}")


def test_a_negative_result_names_a_real_entry_a_real_issue_and_a_known_kind(box: Path) -> None:
    for change, needle in (
        ({"decision": "D900"}, "is not an entry of"),
        ({"issue": 900}, "is not a heading of"),
        ({"kind": "minor"}, "kind is one of"),
        ({"state": {"equals": ["M15"], "nonempty": True}}, "exactly one of"),
        ({"pointer": "/no_such_key", "state": {"equals": True}}, "does not resolve"),
    ):
        _edit_json(
            box,
            roadmap.ROADMAP,
            lambda d, c=change: _row(d, "negative_results", "mutant-survivor").update(c),
        )
        assert _fails(box, needle), change
        shutil.copy(ROOT / roadmap.ROADMAP, box / roadmap.ROADMAP)


@pytest.mark.parametrize(
    "artifact",
    ["results/llm_runs/x/summary.json", "data/manifests/pilot_pending_amendments.jsonl"],
)
def test_a_roadmap_row_cannot_read_a_refused_or_missing_file(box: Path, artifact: str) -> None:
    _edit_json(
        box,
        roadmap.ROADMAP,
        lambda d: _row(d, "negative_results", "not-ready-to-tag").update(artifact=artifact),
    )
    assert _fails(box, "/negative_results not-ready-to-tag")


def test_a_roadmap_row_cannot_read_a_model_run_or_the_held_out_split(box: Path) -> None:
    key = (
        paper.MODEL_RUN_KEYS[0]
        if not isinstance(paper.MODEL_RUN_KEYS, (set, frozenset))
        else sorted(paper.MODEL_RUN_KEYS)[0]
    )
    for name, doc, needle in (
        ("data/manifests/a_run.json", {key: "x", "ready": False}, "summary of a model run"),
        ("data/manifests/held.json", {"split": paper.HELD_OUT, "ready": False}, "held-out split"),
    ):
        (box / name).write_text(json.dumps(doc) + "\n", encoding="utf-8")
        _edit_json(
            box,
            roadmap.ROADMAP,
            lambda d, n=name: _row(d, "scope", "registration").update(artifact=n, pointer="/ready"),
        )
        assert _fails(box, needle), name
        shutil.copy(ROOT / roadmap.ROADMAP, box / roadmap.ROADMAP)


# ------------------------------------------------------------------ missing experiments


def test_an_experiment_for_a_supported_or_retired_claim_is_not_missing(box: Path) -> None:
    by_status = {c["status"]: c["id"] for c in CLAIMS["claims"]}
    for status in ("supported", "retired"):
        _edit_json(
            box,
            roadmap.ROADMAP,
            lambda d, s=status: _row(d, "experiments", "registration")["claims"].append(
                by_status[s]
            ),
        )
        assert _fails(box, f"claim {by_status[status]} is {status}"), status
        shutil.copy(ROOT / roadmap.ROADMAP, box / roadmap.ROADMAP)


def test_an_open_claim_left_off_the_map_is_refused(box: Path) -> None:
    for claim in CLAIMS["claims"]:
        if claim["status"] in ("supported", "retired"):
            continue

        def drop(doc: dict, cid: str = claim["id"]) -> None:
            for row in doc["experiments"]:
                row["claims"] = [c for c in row.get("claims", []) if c != cid]

        _edit_json(box, roadmap.ROADMAP, drop)
        assert _fails(box, f"open claim {claim['id']} is named by no row"), claim["id"]
        shutil.copy(ROOT / roadmap.ROADMAP, box / roadmap.ROADMAP)


def test_an_open_evidence_gate_left_off_the_map_is_refused(box: Path) -> None:
    def drop(doc: dict) -> None:
        doc["experiments"] = [r for r in doc["experiments"] if r["id"] != "named-defect-full-run"]

    _edit_json(box, roadmap.ROADMAP, drop)
    assert _fails(box, "gate issue-25-named-defects-full-run is named by no row")


def test_a_gate_that_closes_or_a_claim_that_becomes_supported_makes_the_map_stale(
    box: Path,
) -> None:
    def close(doc: dict) -> None:
        next(g for g in doc["gates"] if g["id"] == "freeze:outside-reproduction")["state"] = (
            "closed"
        )

    _edit_json(box, roadmap.CLOSURE, close)
    assert _fails(box, "gate freeze:outside-reproduction is closed")


def test_an_experiment_whose_product_exists_is_refused(box: Path) -> None:
    target = box / "data/review/answers.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("{}\n", encoding="utf-8")
    assert _fails(box, "/experiments professional-review: data/review/*.json exists")
    assert _fails(box, "/negative_results no-review-file: the file no longer says so")


def test_an_experiment_names_what_it_needs_from_the_fixed_list(box: Path) -> None:
    for change, needle in (
        ({"needs": []}, "needs are drawn from"),
        ({"needs": ["nothing"]}, "needs are drawn from"),
        ({"paper": "ours"}, "paper is one of"),
        ({"claims": [], "gates": []}, "names a claim or a gate"),
        ({"gates": ["freeze:no-such-gate"]}, "unknown gate"),
        ({"claims": ["C-NO-SUCH"]}, "unknown claim"),
        ({"produces": "../outside.json"}, "produces is a path inside the tree"),
    ):
        _edit_json(
            box,
            roadmap.ROADMAP,
            lambda d, c=change: _row(d, "experiments", "outside-reproduction").update(c),
        )
        assert _fails(box, needle), change
        shutil.copy(ROOT / roadmap.ROADMAP, box / roadmap.ROADMAP)


def test_every_row_that_needs_a_model_or_the_held_out_split_is_refused_by_the_tree_today() -> None:
    """The map lists such rows; the closure matrix is what refuses to run them."""
    actions = json.loads((ROOT / roadmap.CLOSURE).read_text(encoding="utf-8"))["actions"]
    assert all(
        a["refused"] is True for a in (actions.values() if isinstance(actions, dict) else actions)
    )
    assert any("model calls" in r["needs"] for r in SPEC["experiments"])


# ------------------------------------------------------------------ reproduction and scope


def test_a_command_the_makefile_does_not_have_is_refused(box: Path) -> None:
    _edit_json(
        box,
        roadmap.ROADMAP,
        lambda d: _row(d, "reproduction", "replay", "target").update(target="reproduce-all"),
    )
    assert _fails(box, "/reproduction reproduce-all: not a target of Makefile")
    assert _fails(box, "step replay of the exit condition has no row")


def test_a_step_added_to_the_exit_condition_needs_a_row(box: Path) -> None:
    text = (box / roadmap.MAKEFILE).read_text(encoding="utf-8")
    assert "\t$(MAKE) check-no-tbd\n" in text
    (box / roadmap.MAKEFILE).write_text(
        text.replace(
            "\t$(MAKE) check-no-tbd\n", "\t$(MAKE) check-no-tbd\n\t$(MAKE) claims-gate\n", 1
        ),
        encoding="utf-8",
    )
    assert _fails(box, "step claims-gate of the exit condition has no row")


def test_a_failure_clause_the_tree_no_longer_supports_is_refused(box: Path) -> None:
    _edit_json(box, paper.WITHDRAWAL, lambda d: d.update(status="reinstated"))
    assert _fails(box, "/reproduction paper-submission-check: the file no longer makes it fail")


def test_a_scope_row_rests_on_a_supported_claim_and_on_what_its_file_holds(box: Path) -> None:
    open_claim = next(c["id"] for c in CLAIMS["claims"] if c["status"] == "open")
    for change, needle in (
        ({"claim": open_claim}, "is not a supported claim"),
        ({"claim": "C-NO-SUCH"}, "is not a supported claim"),
        ({"equals": "val_cal"}, "the file holds 'dev'"),
        ({"pointer": "/no_such"}, "does not resolve"),
    ):
        _edit_json(
            box,
            roadmap.ROADMAP,
            lambda d, c=change: _row(d, "scope", "split-scored").update(c),
        )
        assert _fails(box, needle), change
        shutil.copy(ROOT / roadmap.ROADMAP, box / roadmap.ROADMAP)


def test_a_duplicate_key_or_an_empty_section_in_the_roadmap_is_refused(box: Path) -> None:
    text = (box / roadmap.ROADMAP).read_text(encoding="utf-8")
    (box / roadmap.ROADMAP).write_text(
        text.replace('"operator_records": [', '"scope": [],\n "operator_records": [', 1),
        encoding="utf-8",
    )
    assert _problems(box)
    shutil.copy(ROOT / roadmap.ROADMAP, box / roadmap.ROADMAP)
    _edit_json(box, roadmap.ROADMAP, lambda d: d.update(experiments=[]))
    assert _fails(box, "/experiments is a non-empty list")


def test_the_whole_gate_reports_a_roadmap_problem_and_passes_when_it_is_undone(box: Path) -> None:
    assert paper.check(box) == []
    _edit_json(box, H4, lambda d: d.update(status="signed"))
    assert any("no longer holds its open value" in p for p in paper.check(box))
    shutil.copy(ROOT / H4, box / H4)
    assert paper.check(box) == []


def test_without_the_decision_log_nothing_is_shown_decided(box: Path) -> None:
    """A copy without the log (D108 lets it pass) still cannot print a record as decided."""
    (box / paper.DECISIONS).unlink()
    assert _problems(box) == []
    _edit_json(box, H4, lambda d: d.update(status="signed"))
    _edit_json(
        box,
        roadmap.ROADMAP,
        lambda d: _row(d, "operator_records", "h-four-reading").update(decided_by="D068"),
    )
    assert _fails(box, "no longer holds its open value")
    _edit_json(
        box,
        roadmap.ROADMAP,
        lambda d: _row(d, "negative_results", "pilot-withdrawn").update(decision=None),
    )
    assert _fails(box, "is not an entry of")
