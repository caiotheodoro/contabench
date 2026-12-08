"""The exact freshness/adoption/regeneration endgame of the statute-mutant report, decided nowhere.

`scripts/statute_mutant_rerun_readiness.py` (D207) already separates byte identity from
`kills_supported` and fixes the controlled full-run path. This package goes one level below it,
the way D151 went one level below the legal packets: it decomposes the present `behind`/
`kills_supported` state file by file and row by row, prices the regeneration boundary of a
report with zero regeneration-only rows, maps the precondition chain a fresh full run needs —
including where that chain is blocked outside statute machinery entirely — and prices the
endgame paths open to the owner without choosing any. It plants no mutant, starts no pytest
process, calls no model, uses no network, builds no `test_frozen` item and decides nothing:
`kills_supported` is never owner adoption, closure, validation or a measurement of this tree,
and every gate named here remains exactly as open as its own artifact says.

    python scripts/statute_freshness_endgame.py --write   # rewrite manifest and document
    python scripts/statute_freshness_endgame.py           # compare both byte for byte
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/manifests/statute_freshness_endgame.json"
DOC = ROOT / "docs/STATUTE_FRESHNESS_ENDGAME.md"
BEGIN = "<!-- BEGIN GENERATED: statute-freshness-endgame -->"
END = "<!-- END GENERATED: statute-freshness-endgame -->"
SCHEMA = "contabench.statute_freshness_endgame.v1"
REPORT_REL = "data/manifests/statute_mutants_report.json"
FRESHNESS_REL = "data/manifests/statute_mutants_freshness.json"
ADOPTION_REL = "data/manifests/statute_report_adoption.json"
READINESS_REL = "data/manifests/statute_mutant_rerun_readiness.json"
CLOSURE_REL = "data/manifests/closure_matrix.json"
ROADMAP_REL = "data/paper/paper_roadmap.json"
RECEIPTS_DIR_REL = "data/integration/validate_receipts"
GATE = "issue-21-mutant-report-policy"
MUTANT_GATES = (
    "verifier-statute-report-fresh",
    "issue-21-mutant-report-policy",
    "verifier-regeneration-only-selfreference",
    "verifier5-n8-regeneration-only-real-run",
)


def _load_mutants_script(root: Path = ROOT):
    spec = importlib.util.spec_from_file_location(
        "statute_mutants_for_freshness_endgame", root / "scripts/statute_mutants.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


sm = _load_mutants_script()


def render_json(value: Any) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def _json(rel: str) -> dict[str, Any]:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def doc_with_block(document: str, block: str) -> str:
    before, rest = document.split(BEGIN, 1)
    _old, after = rest.split(END, 1)
    return before + BEGIN + "\n\n" + block.rstrip() + "\n\n" + END + after


def _test_file(test_id: str) -> str:
    return test_id.split("::")[0]


def row_support_files(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Per test file the rows rest on: which rows, and whether through behaviour or byte gates.

    A kill is a behaviour-test kill; byte gates failing beside it are redundant there. A row
    resting only on a gate would be weaker, because gates read generated artifacts whose inputs
    are outside the report hash. This reading never runs a test.
    """
    out: dict[str, dict[str, Any]] = {}
    for row in report.get("rows", []):
        behaviour = {_test_file(t) for t in row.get("behaviour_tests_failing", [])}
        gates = {_test_file(t) for t in row.get("byte_gates_failing", [])}
        for rel in sorted(behaviour | gates):
            entry = out.setdefault(
                rel, {"rows_behaviour": [], "rows_byte_gate_only": [], "n_rows": 0}
            )
            if rel in behaviour:
                entry["rows_behaviour"].append(row["id"])
            else:
                entry["rows_byte_gate_only"].append(row["id"])
    for entry in out.values():
        entry["n_rows"] = len(set(entry["rows_behaviour"]) | set(entry["rows_byte_gate_only"]))
    return out


def gap_decomposition(
    report: dict[str, Any], freshness: dict[str, Any], adoption: dict[str, Any]
) -> dict[str, Any]:
    """Exactly why the state is behind/kills_supported, file by file. No test is run."""
    support = row_support_files(report)
    control_files = {_test_file(t) for t in report.get("control_failures_not_counted_as_kills", [])}
    never_run = set(freshness.get("never_run_on_a_mutant", {}))
    importers = adoption.get("test_files_reading_a_file_that_moved", {})
    importing: dict[str, list[str]] = {}
    for reader, why in importers.items():
        # why looks like "imports test_ci_receipt (tests/test_ci_receipt.py)"
        moved = why.rsplit("(", 1)[-1].rstrip(")")
        importing.setdefault(moved, []).append(reader)
    files = []
    n_row_bearing = 0
    n_control_bearing = 0
    n_never_run = 0
    n_executing_on_mutants = 0
    for entry in adoption.get("files_that_differ", []):
        rel = entry["path"]
        rows_behaviour = support.get(rel, {}).get("rows_behaviour", [])
        rows_gate_only = support.get(rel, {}).get("rows_byte_gate_only", [])
        row_bearing = bool(rows_behaviour or rows_gate_only)
        control_bearing = rel in control_files
        is_never_run = rel in never_run
        executes = rel.startswith("tests/") and not is_never_run
        n_row_bearing += row_bearing
        n_control_bearing += control_bearing
        n_never_run += is_never_run
        n_executing_on_mutants += executes
        if is_never_run:
            consequence = (
                "cannot move a row: the run deselected the file as a whole (D105); it still has "
                "to parse, and its movement is exactly the never-run exception, not a row movement"
            )
            classification = "never_run_on_a_mutant"
        elif row_bearing:
            consequence = (
                "row-bearing: rows of the report name tests of this file; its movement is what "
                "turns supported kills into kills_not_supported and breaks the content class itself"
            )
            classification = "row_bearing"
        elif control_bearing:
            consequence = (
                "control-bearing: the report's control failures name tests of this file; its "
                "movement can move the control list of a future run but no killed row rests on it"
            )
            classification = "control_bearing"
        elif executes:
            consequence = (
                "executes on mutants but no row and no control failure of the report rests on it; "
                "its movement breaks byte identity and can move a future control list, which is why "
                "byte identity cannot be restored without a fresh full run, yet no standing kill "
                "is unsupported by it"
            )
            classification = "executing_not_row_bearing"
        else:
            consequence = "outside the rows, the control list and the mutant-executed suite"
            classification = "other"
        files.append(
            {
                "path": rel,
                "how": entry.get("how"),
                "role": entry.get("role"),
                "classification": classification,
                "rows_of_the_report_naming_its_tests": sorted(set(rows_behaviour)),
                "rows_touching_it_only_through_byte_gates": sorted(set(rows_gate_only)),
                "in_the_report_control_failure_list": control_bearing,
                "would_execute_on_a_mutant": executes,
                "test_files_importing_or_naming_it": sorted(importing.get(rel, [])),
                "consequence": consequence,
            }
        )
    kills_not_supported = adoption.get("rows", {}).get("kills_not_supported", [])
    return {
        "files": files,
        "totals": {
            "differing": len(files),
            "row_bearing": n_row_bearing,
            "control_bearing": n_control_bearing,
            "never_run_on_a_mutant": n_never_run,
            "would_execute_on_a_mutant": n_executing_on_mutants,
        },
        "why_the_class_is_what_it_is": (
            f"{n_row_bearing} differing files are row-bearing and the adoption record lists "
            f"{len(kills_not_supported)} kills not supported: no moved file carries a standing "
            "kill, so every killed row still rests on tests that did not move, while the files "
            "that did move would execute on a mutant and therefore break byte identity. That "
            "combination is exactly kills_supported: weaker than byte identity, stronger than "
            "partly_supported, and never an owner decision."
            if n_row_bearing == 0 and not kills_not_supported
            else "at least one differing file is row-bearing or a kill lost support; read the rows "
            "of the adoption record before quoting any class"
        ),
    }


def support_blast_radius(report: dict[str, Any], adoption: dict[str, Any]) -> dict[str, Any]:
    """How much of the kills_supported state one unmoved test file carries.

    The content class erodes when ordinary development moves a file rows rest on. This table is
    the exact fragility map: which single file movement would cost how many standing kills.
    """
    support = row_support_files(report)
    moved = {entry["path"] for entry in adoption.get("files_that_differ", [])}
    rows = []
    for rel, entry in sorted(
        support.items(), key=lambda item: (-len(item[1]["rows_behaviour"]), item[0])
    ):
        rows.append(
            {
                "test_file": rel,
                "n_killed_rows_resting_on_its_behaviour_tests": len(entry["rows_behaviour"]),
                "rows": sorted(set(entry["rows_behaviour"])),
                "rows_touching_it_only_through_byte_gates": sorted(
                    set(entry["rows_byte_gate_only"])
                ),
                "has_moved_since_the_run": rel in moved,
                "if_it_moves": (
                    "the rows resting on it lose their still-standing behaviour tests and the "
                    "class falls toward partly_supported; survivors are not reverified either way"
                ),
            }
        )
    worst = rows[0] if rows else None
    return {
        "files": rows,
        "reading": (
            f"the largest single-file blast radius is {worst['test_file']} carrying "
            f"{worst['n_killed_rows_resting_on_its_behaviour_tests']} of the standing killed rows; "
            "ordinary engine-test development is exactly what erodes the content class, and no "
            "artifact edit can restore what such a movement costs"
            if worst
            else "no row of the report rests on any test file"
        ),
    }


def regeneration_boundary(report: dict[str, Any], closure: dict[str, Any]) -> dict[str, Any]:
    """The exact regeneration edge of a report whose regeneration-only row list is empty."""
    rows = report.get("rows", [])
    n_gate_alongside = sum(
        1 for row in rows if row.get("byte_gates_failing") and row.get("killed_by_behaviour_test")
    )
    only_gate = report.get("killed_only_by_regeneration_gate", [])
    gates = report.get("regeneration_gates", [])
    gate_rows = {g["id"]: g for g in closure.get("gates", []) if g["id"] in MUTANT_GATES}
    real_run = gate_rows.get("verifier5-n8-regeneration-only-real-run", {})
    selfref = gate_rows.get("verifier-regeneration-only-selfreference", {})
    return {
        "regeneration_gates_in_the_report": gates,
        "n_regeneration_gates": len(gates),
        "n_rows_killed_by_behaviour_with_byte_gates_also_failing": n_gate_alongside,
        "rows_killed_only_by_a_regeneration_gate": only_gate,
        "why_a_gate_only_kill_would_be_weaker": (
            "a regeneration gate compares a generated artifact with what the tree regenerates; "
            "the artifact's inputs include data files, scripts and documents outside the report "
            "hash, so a gate-only kill can be moved by bytes the hash never recorded, while a "
            "behaviour kill states a rule of the engine itself"
        ),
        "the_mode_has_never_run_for_real": (
            "make statute-mutants-regeneration-only plants again only the rows the report lists "
            "as killed only by a regeneration gate; the list is empty, so the hardened mode has "
            "never run on a real mutant (verifier5-n8-regeneration-only-real-run, open)"
        ),
        "open_gates_of_this_edge": {
            "verifier5-n8-regeneration-only-real-run": {
                "kind": real_run.get("kind"),
                "stage": real_run.get("stage"),
                "title": real_run.get("title"),
            },
            "verifier-regeneration-only-selfreference": {
                "kind": selfref.get("kind"),
                "stage": selfref.get("stage"),
                "title": selfref.get("title"),
            },
        },
        "owner_readings_none_decided": [
            {
                "reading": "vacuous satisfaction",
                "means": "with zero regeneration-only rows there is nothing the mode could plant, so the evidence obligation is empty for this report",
                "cost_or_consequence": "the gate closes with no measurement, but a future report listing such rows reopens the question with no practiced path",
                "leaves_open": "whether closure of an evidence gate by emptiness is acceptable to the owner at all",
            },
            {
                "reading": "standing obligation",
                "means": "the mode must run for real at least once before the tag regardless of the empty list, even though it plants nothing",
                "cost_or_consequence": "minutes of measurement cost for a run whose only outcome is that zero rows exist; proves the harness rather than any mutant",
                "leaves_open": "what a zero-row real run is evidence of",
            },
            {
                "reading": "defer to the first non-empty report",
                "means": "the obligation binds only when a future report lists a regeneration-only row",
                "cost_or_consequence": "the gate stays open as recurring engineering debt tied to the mutation report's state",
                "leaves_open": "who watches the row list and when the obligation triggers",
            },
        ],
        "decided": None,
    }


def precondition_chain(report: dict[str, Any], adoption: dict[str, Any]) -> dict[str, Any]:
    """The ordered chain to byte identity, with each link's state as committed artifacts give it.

    The endgame fact this package exists to state: the chain is blocked upstream of every
    statute control, in the validation-receipt link, and no statute-lane action can repair that.
    """
    receipts_dir = ROOT / RECEIPTS_DIR_REL
    committed = (
        sorted(p.stem for p in receipts_dir.glob("*.json") if not p.name.endswith(".portable.json"))
        if receipts_dir.is_dir()
        else []
    )
    head = report.get("run_on", {}).get("commit")
    links = [
        {
            "n": 1,
            "link": "target commit selection",
            "actor": "integration or owner context",
            "state": "open: no target for a fresh measurement is chosen anywhere in the committed tree",
            "machine_reading": "no committed artifact names a measurement target; the readiness package deliberately hardcodes none",
        },
        {
            "n": 2,
            "link": "faithful green exact validation receipt of the target commit",
            "actor": "operator or authorized lane, outside statute machinery",
            "state": (
                "blocked upstream: the wave-17 final head carries no receipt, its focused red "
                "blockers are disclosed in DECISIONS.md D270 and the verifier report, and a commit "
                "cannot hold a receipt of itself — the receipt is local evidence adopted into the "
                "tree only for ancestors"
            ),
            "machine_reading": {
                "committed_validate_receipts_of_commits": committed,
                "report_run_commit_has_a_committed_receipt": head in committed,
                "note": (
                    "committed receipts exist only for ancestors by design; the local receipt "
                    "store that a preflight actually reads is operator-held and is not a "
                    "committed artifact, so this chain link cannot be evidenced inside the tree "
                    "that needs it"
                ),
            },
        },
        {
            "n": 3,
            "link": f"explicit heavyweight authorization naming the same commit ({sm.HEAVY_ENV})",
            "actor": "operator only",
            "state": "not present anywhere by design: the variable is operator-local, is never committed and is not evidence",
            "machine_reading": "no committed artifact may carry it; its absence from the tree is correct, not a gap to repair",
        },
        {
            "n": 4,
            "link": "clean-tree preflight: environment, anchors, mutant list, live lock, journal state",
            "actor": "the controlled runner",
            "state": "machinery committed (make statute-mutant-rerun-preflight); passing it is a precondition of a run, not evidence",
            "machine_reading": "the readiness package carries the exact blocks; nothing here ran them",
        },
        {
            "n": 5,
            "link": "one full control-plus-every-mutant measurement of the target",
            "actor": "the controlled runner, over an hour, one pytest process at a time",
            "state": (
                "not started on any post-wave-16 tree; the committed report measures "
                f"{head} exactly and no descendant"
            ),
            "machine_reading": "the report's run_on commit is the exact measurement scope; quoting it for a later tree is forbidden by the readiness boundary",
        },
        {
            "n": 6,
            "link": "post-run reading order: completion, outcome, regenerated freshness/adoption, comparison checks",
            "actor": "the operator or lane that ran the measurement",
            "state": "machinery committed; nothing to read before a run exists",
            "machine_reading": "the readiness package fixes the order; it is not applied retroactively to the present report",
        },
        {
            "n": 7,
            "link": "owner adoption decision",
            "actor": "the owner",
            "state": f"open gate {GATE}; a byte-fresh report would not close it, because acceptance is a policy, not a measurement",
            "machine_reading": "the adoption record decides nothing and no class is accepted or refused by it",
        },
    ]
    return {
        "links": links,
        "endgame_fact": (
            "the statute freshness gap cannot be closed inside statute machinery: link 2 is a "
            "validation-receipt obligation of the exact target commit, the wave-17 head is "
            "disclosed red and unreceipted, and validation repair is upstream of every statute "
            "control. Even a perfectly executed statute lane cannot refresh the report until "
            "that chain exists, and treating kills_supported as a substitute for the chain is "
            "exactly the adoption/closure confusion this package refuses."
        ),
        "recurrence_is_structural": (
            "even a byte-fresh full run goes behind the moment any ordinary hashed test file "
            "moves; the adoption floor, cadence and enforcement are therefore a policy question "
            f"({GATE}), not a one-off repair, and deferring the policy does not freeze the decay"
        ),
    }


def owner_facing_consequences(closure: dict[str, Any], roadmap: dict[str, Any]) -> dict[str, Any]:
    """Every committed surface that consumes the report, what it may say, and what deferral costs."""
    gates = {g["id"]: g for g in closure.get("gates", [])}
    surfaces = []
    for gate_id in MUTANT_GATES:
        gate = gates.get(gate_id, {})
        surfaces.append(
            {
                "surface": f"closure gate {gate_id}",
                "kind": gate.get("kind"),
                "stage": gate.get("stage"),
                "may_say_now": (
                    "the gate is open, the report is behind byte identity with the exact class "
                    "the adoption record carries, and no owner policy is selected"
                ),
                "may_never_say_while_kills_supported": (
                    "that the gate is satisfied, closed or signed; that the evidence is of this "
                    "tree; that any class was accepted"
                ),
                "deferral_consequence": (
                    "the gate stays open and unstaged; nothing machine-checked degrades, but no "
                    "closure path that needs it can complete"
                ),
            }
        )
    negatives = {row["id"]: row for row in roadmap.get("negative_results", []) if "artifact" in row}
    mutant_row = negatives.get("mutant-survivor", {})
    experiments = {row["id"]: row for row in roadmap.get("experiments", [])}
    experiment = experiments.get("mutant-report-of-the-tagged-tree", {})
    surfaces.append(
        {
            "surface": "paper roadmap negative-results row mutant-survivor",
            "kind": mutant_row.get("kind"),
            "stage": "paper scaffold, not a paper",
            "may_say_now": (
                "the superseded survivor row exactly as scoped: the empty survivor list is "
                "scoped evidence of the planted rows of the named report, downgraded to the "
                "adoption class the artifact carries"
            ),
            "may_never_say_while_kills_supported": (
                "unscoped current mutation robustness, byte identity, or owner approval; the "
                "provenance schema itself refuses a kills_supported row as byte identity"
            ),
            "deferral_consequence": (
                "the paper scaffold carries the weaker provenance class forever; the negative "
                "result remains honest but bounded"
            ),
        }
    )
    surfaces.append(
        {
            "surface": "paper roadmap experiment mutant-report-of-the-tagged-tree",
            "kind": "missing experiment",
            "stage": experiment.get("paper"),
            "may_say_now": "the experiment is missing and needs a long local run of the tagged tree",
            "may_never_say_while_kills_supported": "that the committed report substitutes for a report of the tree to be tagged",
            "deferral_consequence": (
                "the tag target cannot be evidenced by the present report even under the most "
                "permissive floor, because the tag tree does not exist yet"
            ),
        }
    )
    return {
        "surfaces": surfaces,
        "never_owner_adoption_or_closure": [
            "kills_supported is a content reading, not a measurement of this tree: no mutant was planted and no pytest process ran for it",
            "kills_supported is not owner adoption: the adoption record itself decides nothing and names the open gate",
            "kills_supported is not closure: no closure gate is satisfied by a reading of artifacts",
            "kills_supported is not validation: the mutation measurement is outside make validate in both directions",
            "kills_supported does not reverify survivors or the control list: an added or changed test can move both and the reading does not run it",
            "kills_supported does not cover scripts, data files or documents: those inputs are outside the report hash by design",
        ],
    }


def endgame_paths() -> list[dict[str, Any]]:
    """The realistically available endgame paths, priced; none chosen, none recommended."""
    return [
        {
            "path": "full_chain_to_byte_identity",
            "means": "repair validation, receipt the exact target, authorize the heavyweight run, measure, read post-run",
            "cost": "validation repair upstream, an hour-plus locked measurement, operator authorization, and recurrence after every later engine-test movement",
            "buys": "byte identity of a new report on one exact target commit, until the next hashed movement",
            "can_never_buy": "owner acceptance, coverage of scripts/data/documents, or freedom from recurrence",
        },
        {
            "path": "adopt_a_weaker_floor_for_named_uses",
            "means": f"the owner selects a floor such as kills_supported for a named use under {GATE}",
            "cost": "survivor drift, control-list drift and added-test drift are accepted as disclosed risk for that use",
            "buys": "cheaper bounded quotation without any run",
            "can_never_buy": "byte identity, survivor reverification, or closure of the evidence gates the floor does not cover",
        },
        {
            "path": "limitations_only_permanently",
            "means": "integration and the paper quote only the historical report and the gap, forever",
            "cost": "a permanent prominent evidence gap beside every mutant claim",
            "buys": "the least risk of overclaiming at zero measurement cost",
            "can_never_buy": "any positive current-tree mutation evidence",
        },
        {
            "path": "redesign_incremental_measurement",
            "means": "a cheaper or incremental mutation measurement design is evaluated before any cadence is chosen",
            "cost": "the correctness of the design is unproven, comparability with the committed report is invalidated, and the policy gate stays open meanwhile",
            "buys": "possibly a sustainable cadence the full matrix cannot afford",
            "can_never_buy": "retroactive evidence: no design makes the present behind report fresh",
        },
        {
            "path": "decide_the_regeneration_vacuity_reading",
            "means": "the owner picks one reading of the empty regeneration-only row list",
            "cost": "whichever reading is not picked remains a disclosed road-not-taken",
            "buys": "a disposition of verifier5-n8-regeneration-only-real-run",
            "can_never_buy": "any mutant evidence: the reading is about an empty set of rows",
        },
    ]


def build() -> dict[str, Any]:
    report = _json(REPORT_REL)
    freshness = _json(FRESHNESS_REL)
    adoption = _json(ADOPTION_REL)
    closure = _json(CLOSURE_REL)
    roadmap = _json(ROADMAP_REL)
    gap = gap_decomposition(report, freshness, adoption)
    radius = support_blast_radius(report, adoption)
    regen = regeneration_boundary(report, closure)
    chain = precondition_chain(report, adoption)
    surfaces = owner_facing_consequences(closure, roadmap)
    return {
        "schema": SCHEMA,
        "what": (
            "the exact freshness/adoption/regeneration endgame of the committed statute-mutant "
            "report: per-file gap decomposition, blast radius of the support rows rest on, the "
            "regeneration boundary of an empty regeneration-only row list, the precondition "
            "chain to byte identity and where it is blocked, owner-facing consequences and "
            "priced endgame paths"
        ),
        "written_by": "scripts/statute_freshness_endgame.py --write; no mutant planted, no test run",
        "holds_for": "the tree this file is committed with; the check compares it byte for byte",
        "decides_nothing": (
            f"every gate stays exactly as open as its own artifact says; {GATE} is open; no "
            "endgame path, vacuity reading, adoption floor or cadence is recommended, selected "
            "or in force; kills_supported is never owner adoption or closure"
        ),
        "inputs": {
            "report": {
                "path": REPORT_REL,
                "sha256": _sha(REPORT_REL),
                "run_on": report.get("run_on"),
                "n_mutants": report.get("n_mutants"),
                "survivors": report.get("survivors"),
                "n_control_failures": len(report.get("control_failures_not_counted_as_kills", [])),
            },
            "freshness": {"path": FRESHNESS_REL, "state": freshness.get("state")},
            "adoption": {
                "path": ADOPTION_REL,
                "hash_state": adoption.get("hash_state"),
                "evidence_class": adoption.get("evidence_class"),
            },
            "readiness": {"path": READINESS_REL, "sha256": _sha(READINESS_REL)},
            "closure_matrix": {"path": CLOSURE_REL},
            "paper_roadmap": {"path": ROADMAP_REL},
        },
        "state_on_this_tree": {
            "hash_state": adoption.get("hash_state"),
            "evidence_class": adoption.get("evidence_class"),
            "n_kills_supported": len(adoption.get("rows", {}).get("kills_supported", [])),
            "n_kills_not_supported": len(adoption.get("rows", {}).get("kills_not_supported", [])),
            "n_survivors_in_report": len(report.get("survivors", [])),
            "survivors_not_reverified": adoption.get("rows", {}).get(
                "survivors_not_reverified", []
            ),
        },
        "exact_gap_decomposition": gap,
        "support_blast_radius": radius,
        "regeneration_boundary": regen,
        "precondition_chain_to_byte_identity": chain,
        "owner_facing_consequences": surfaces,
        "endgame_paths_priced_none_chosen": endgame_paths(),
        "refusals": [
            "do not quote kills_supported as adoption, closure, validation, byte identity or a measurement of this tree",
            "do not edit the report, freshness, adoption, readiness or this artifact to change what the tree gives",
            "do not treat the empty regeneration-only row list as a decided closure of the real-run gate",
            "do not treat any priced endgame path as chosen; the owner decides or the gate stays open",
            "do not start the full measurement without the whole precondition chain of the same commit",
            "do not read a machine-checked artifact as proof the owner's question is answered",
        ],
        "limits": [
            "a reading of committed artifacts only: no mutant was planted, no test ran, no network was used",
            "scripts, data files and documents are outside the report hash and outside every class here",
            "the local validation-receipt store is operator-held; this artifact reads only what is committed",
            "blast radius is a static count of rows resting on a file, not a prediction of any test outcome",
            "a fresh full run supersedes the state rows here and decides no owner policy either",
        ],
    }


def render_block(built: dict[str, Any]) -> str:
    state = built["state_on_this_tree"]
    gap = built["exact_gap_decomposition"]
    radius = built["support_blast_radius"]
    regen = built["regeneration_boundary"]
    chain = built["precondition_chain_to_byte_identity"]
    surfaces = built["owner_facing_consequences"]
    lines = [
        "Generated by `scripts/statute_freshness_endgame.py` from the committed report, freshness,",
        "adoption, readiness, closure-matrix and paper-roadmap artifacts. Nothing here is a mutation",
        "run, a test run, an owner policy or permission to execute.",
        "",
        "### 1. State on this tree",
        "",
        "| Quantity | Value |",
        "|---|---|",
        f"| hash state | `{state['hash_state']}` |",
        f"| evidence class | `{state['evidence_class']}` |",
        f"| killed rows still supported | {state['n_kills_supported']} |",
        f"| killed rows not supported | {state['n_kills_not_supported']} |",
        f"| survivors in report | {state['n_survivors_in_report']} |",
        f"| differing files | {gap['totals']['differing']} |",
        f"| differing row-bearing files | {gap['totals']['row_bearing']} |",
        "",
        "### 2. Exact gap decomposition, file by file",
        "",
        "| File | How | Class | Executes on a mutant | Rows resting on it | In control failures |",
        "|---|---|---|---|---|---|",
    ]
    for entry in gap["files"]:
        rows = ",".join(entry["rows_of_the_report_naming_its_tests"]) or "—"
        lines.append(
            f"| `{entry['path']}` | {entry['how']} | {entry['classification']} | "
            f"{entry['would_execute_on_a_mutant']} | {rows} | {entry['in_the_report_control_failure_list']} |"
        )
    lines += [
        "",
        gap["why_the_class_is_what_it_is"],
        "",
        "### 3. Blast radius of the support the rows rest on",
        "",
        "| Test file | Standing killed rows resting on it | Moved since the run |",
        "|---|---|---|",
    ]
    for entry in radius["files"]:
        lines.append(
            f"| `{entry['test_file']}` | {entry['n_killed_rows_resting_on_its_behaviour_tests']} | "
            f"{entry['has_moved_since_the_run']} |"
        )
    lines += [
        "",
        radius["reading"],
        "",
        "### 4. The regeneration boundary",
        "",
        "| Quantity | Value |",
        "|---|---|",
        f"| regeneration gates in the report | {regen['n_regeneration_gates']} |",
        f"| rows killed by behaviour with byte gates also failing | {regen['n_rows_killed_by_behaviour_with_byte_gates_also_failing']} |",
        f"| rows killed only by a regeneration gate | {len(regen['rows_killed_only_by_a_regeneration_gate'])} |",
        "",
        regen["the_mode_has_never_run_for_real"],
        "",
        "Owner readings of the empty list; none decided:",
        "",
        "| Reading | Means | Cost or consequence | Leaves open |",
        "|---|---|---|---|",
    ]
    for reading in regen["owner_readings_none_decided"]:
        lines.append(
            f"| {reading['reading']} | {reading['means']} | {reading['cost_or_consequence']} | {reading['leaves_open']} |"
        )
    lines += [
        "",
        "### 5. The precondition chain to byte identity, and where it is blocked",
        "",
        "| # | Link | State |",
        "|---|---|---|",
    ]
    for link in chain["links"]:
        state_text = link["state"] if isinstance(link["state"], str) else json.dumps(link["state"])
        lines.append(f"| {link['n']} | {link['link']} | {state_text} |")
    lines += [
        "",
        chain["endgame_fact"],
        "",
        chain["recurrence_is_structural"],
        "",
        "### 6. Owner-facing consequences per surface",
        "",
        "| Surface | May say now | May never say while kills_supported | Deferral consequence |",
        "|---|---|---|---|",
    ]
    for surface in surfaces["surfaces"]:
        lines.append(
            f"| {surface['surface']} | {surface['may_say_now']} | "
            f"{surface['may_never_say_while_kills_supported']} | {surface['deferral_consequence']} |"
        )
    lines += [
        "",
        "`kills_supported` is never owner adoption or closure:",
        "",
    ]
    lines += [f"- {item}" for item in surfaces["never_owner_adoption_or_closure"]]
    lines += [
        "",
        "### 7. Endgame paths, priced; none chosen",
        "",
        "| Path | Means | Cost | Buys | Can never buy |",
        "|---|---|---|---|---|",
    ]
    for path in built["endgame_paths_priced_none_chosen"]:
        lines.append(
            f"| {path['path']} | {path['means']} | {path['cost']} | {path['buys']} | {path['can_never_buy']} |"
        )
    lines += [
        "",
        "### 8. Refusals",
        "",
    ]
    lines += [f"- {item}" for item in built["refusals"]]
    lines += [
        "",
        "### 9. Limits",
        "",
    ]
    lines += [f"- {item}" for item in built["limits"]]
    return "\n".join(lines)


def write_outputs() -> None:
    built = build()
    OUT.write_text(render_json(built), encoding="utf-8")
    document = DOC.read_text(encoding="utf-8")
    DOC.write_text(doc_with_block(document, render_block(built)), encoding="utf-8")


def compare_outputs() -> list[str]:
    problems = []
    built = build()
    want_json = render_json(built)
    if not OUT.exists():
        problems.append(f"{OUT.relative_to(ROOT)} is missing")
    elif OUT.read_text(encoding="utf-8") != want_json:
        problems.append(
            f"{OUT.relative_to(ROOT)} is not what this tree gives; run make statute-freshness-endgame"
        )
    if not DOC.exists():
        problems.append(f"{DOC.relative_to(ROOT)} is missing")
    elif DOC.read_text(encoding="utf-8") != doc_with_block(
        DOC.read_text(encoding="utf-8"), render_block(built)
    ):
        problems.append(
            f"{DOC.relative_to(ROOT)} is not what this tree gives; run make statute-freshness-endgame"
        )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="rewrite the manifest and document")
    args = parser.parse_args()
    if args.write:
        write_outputs()
        return 0
    problems = compare_outputs()
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
