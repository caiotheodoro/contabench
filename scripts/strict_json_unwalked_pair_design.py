"""A protocol for the strict-parsing pairs no scenario walks, laid down before any is walked.

Offline; calls no model, builds no `test_frozen` item, changes no parser, edits no bound file of
the rehearsal, walks no migration and signs nothing (DECISIONS.md D169). `--write` writes
`data/manifests/strict_json_unwalked_pair_design.json` and the generated block of
`docs/STRICT_JSON_UNWALKED_PAIR_PROTOCOL.md`; without it both are compared byte for byte and
nothing is written (`tests/test_strict_json_unwalked_pair_design.py`).

The rehearsal of D137 walked five scenarios, and the signature gate of D113 refuses every pair
no scenario walks (D150). This script reads the committed rehearsal, its run record, the
consequences manifest (D126), the decision evidence (D150), the generated-file map (D147) and
the hosted workflow, and writes down, for each unwalked pair, the scenario a next rehearsal
would add, what it is predicted to move, and the conditions under which the evidence it
produces would let the gate accept a signature the operator writes, or would be rejected.
"Rejected" is said of evidence and never of a policy: a rejected pair stays unsignable, which
is the state it is in today. The script decides no pair.

It holds no SHA-256 and no hash prefix, so the consequences manifest does not follow it (D138).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / "src", ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import strict_json_migration as migration  # noqa: E402

OUT = ROOT / "data" / "manifests" / "strict_json_unwalked_pair_design.json"
DOC = ROOT / "docs" / "STRICT_JSON_UNWALKED_PAIR_PROTOCOL.md"
BEGIN = "<!-- BEGIN GENERATED: strict-json-unwalked-pair-design -->"
END = "<!-- END GENERATED: strict-json-unwalked-pair-design -->"
DECISION = "DECISIONS.md D169"
CONSEQUENCES_REL = "data/manifests/strict_json_policy_consequences.json"
EVIDENCE_REL = "data/manifests/strict_json_decision_evidence.json"
MAP_REL = "data/staleness/generated_file_map.json"
WORKFLOW_REL = ".github/workflows/validate.yml"
AXES = migration.AXES
TREE = dict(migration.TREE_POLICY)
POLICIES = {axis: tuple(migration.REGIONS[axis][1]) for axis in AXES}
PAIRS = [{AXES[0]: a, AXES[1]: e} for a in POLICIES[AXES[0]] for e in POLICIES[AXES[1]]]
SHORT = {"amount_type": "amount", "t1_real_envelope": "envelope"}
_HEX = re.compile(r"[0-9a-f]{12,}")


def _load(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def _pair_name(choice: dict[str, str]) -> str:
    return f"{choice[AXES[0]]} + {choice[AXES[1]]}"


def _moved_axes(choice: dict[str, str]) -> list[str]:
    return [axis for axis in AXES if choice[axis] != TREE[axis]]


def proposed_scenario(choice: dict[str, str]) -> tuple[str, dict[str, str]]:
    """The name and policies the rehearsal's own naming gives a scenario of this pair."""
    moved = _moved_axes(choice)
    if len(moved) == 1:
        axis = moved[0]
        return f"{SHORT[axis]}_{choice[axis]}", {axis: choice[axis]}
    return f"{choice[AXES[0]]}_and_{choice[AXES[1]]}", {axis: choice[axis] for axis in AXES}


def _scenario_of(rehearsal: dict[str, Any], choice: dict[str, str]) -> dict[str, Any] | None:
    for scenario in rehearsal["scenarios"]:
        if migration._full_choice(scenario["policies"]) == choice:
            return scenario
    return None


def matches(pattern: str, path: str) -> bool:
    """The generated-file map's patterns: `**`, `dir/**`, or a path."""
    if pattern == "**":
        return True
    if pattern.endswith("/**"):
        return path.startswith(pattern[:-2])
    return path == pattern


# ---- what the rehearsal rests on ------------------------------------------------------------------


def _rests_on(rehearsal: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    workflow = (ROOT / WORKFLOW_REL).read_text(encoding="utf-8")
    found = re.search(r"python:\s*\[([^\]]*)\]", workflow)
    hosted = [v.strip().strip("\"'") for v in found.group(1).split(",")] if found else []
    return {
        "rehearsal_manifest": migration.MANIFEST_REL,
        "bound_files_that_differ_from_the_tree": migration.stale_bindings(ROOT),
        "run_record_problems": migration.run_record_problems(ROOT),
        "commit_the_run_copied": run["tree_at_the_last_invocation"]["head"],
        "n_runs": 1,
        "interpreters_of_the_runs": [run["python"]],
        "n_machines_of_the_runs": 1,
        "interpreters_of_the_hosted_workflow": hosted,
        "hosted_interpreters_no_rehearsal_ran_under": sorted(
            v for v in hosted if not run["python"].startswith(v + ".") and run["python"] != v
        ),
        "signoff_status": _load(migration.RECORD_REL)["status"],
        "signatures_in_force_in_decisions_md": sorted(
            migration.read_signatures((ROOT / "DECISIONS.md").read_text("utf-8"))["in_force"]
        ),
    }


# ---- the pairs ------------------------------------------------------------------------------------


def _pairs(rehearsal: dict[str, Any], consequences: dict[str, Any]) -> list[dict[str, Any]]:
    predicted = {
        _pair_name({a: p[a] for a in AXES}): p for p in consequences["interaction"]["pairs"]
    }
    walked_names = {s["scenario"] for s in rehearsal["scenarios"]}
    out = []
    for choice in PAIRS:
        name = _pair_name(choice)
        scenario = _scenario_of(rehearsal, choice)
        p = predicted[name]
        row: dict[str, Any] = {
            "pair": name,
            "policies": dict(choice),
            "state": (
                "the_tree" if choice == TREE else ("walked" if scenario is not None else "unwalked")
            ),
            "walked_as": scenario["scenario"] if scenario else None,
            "predicted": {
                "parser_files_edited": list(p["parser_files_edited"]),
                "engine_fingerprint_moves": p["engine_fingerprint_moves"],
                "rfb_receipt_fingerprint_moves": p["rfb_receipt_fingerprint_moves"],
                "t1_real_rows_whose_stored_reading_moves": p[
                    "t1_real_rows_whose_stored_reading_moves"
                ],
                "t1_real_summary_values_changed": p["t1_real_summary_values_changed"],
                "readme_rows_changed": p["readme_rows_changed"],
                "pilot_rows_read_differently": p["pilot_rows_read_differently"],
                "n_files_holding_a_hash_that_moves": len(p["files_holding_a_hash_that_moves"]),
            },
        }
        if row["state"] == "unwalked":
            proposed, partial = proposed_scenario(choice)
            singles = []
            for axis in _moved_axes(choice):
                single = {**TREE, axis: choice[axis]}
                s = _scenario_of(rehearsal, single)
                singles.append(
                    {
                        "axis": axis,
                        "single_walk": s["scenario"] if s else None,
                        "is_this_pair": single == choice,
                    }
                )
            row["proposed_scenario"] = {
                "name": proposed,
                "policies": partial,
                "name_is_new": proposed not in walked_names,
                "single_walks_it_composes": singles,
                "composes_only_walked_single_walks": all(
                    s["single_walk"] is not None for s in singles
                ),
            }
        out.append(row)
    return out


# ---- the hash-search omission ---------------------------------------------------------------------


def _omission(rehearsal: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    gmap = _load(MAP_REL)
    t1 = set(rehearsal["bound_to"]["t1_real_files"])
    roots = sorted({*migration.PARSER_FILES, *t1, migration.README_REL})
    following = [
        e for e in gmap["entries"] if any(matches(pat, r) for pat in e["inputs"] for r in roots)
    ]
    widened = sorted({o for e in following for o in e["outputs"]})
    per_scenario = []
    omitted_all: set[str] = set()
    for row in evidence["prediction_against_walk"]:
        missed = [
            f["path"] for f in row["files"]["moved_and_not_predicted"] if f["path"] not in roots
        ]
        omitted_all.update(missed)
        per_scenario.append(
            {
                "scenario": row["scenario"],
                "moved_and_not_found_by_the_hash_search": missed,
                "of_them_outputs_of_a_map_entry_that_reads_a_root": [
                    m for m in missed if m in widened
                ],
            }
        )
    return {
        "what": (
            "files a walk moved that the hash search of D126 does not list, leaving out the "
            "roots themselves (the parser files, the T1-Real files and the README, which the "
            "consequences manifest predicts as rows, not as hashes); and whether the "
            "generated-file map of D147 names each as an output of an entry whose inputs "
            "include a root"
        ),
        "roots": roots,
        "map_entries_reading_a_root": sorted(e["id"] for e in following),
        "n_map_entries_reading_a_root": len(following),
        "n_outputs_of_those_entries": len(widened),
        "per_scenario": per_scenario,
        "omitted_files": sorted(omitted_all),
        "every_omitted_file_is_an_output_of_such_an_entry": omitted_all <= set(widened),
        "outputs_of_those_entries_no_walk_moved": sorted(
            set(widened) - {f["path"] for s in rehearsal["scenarios"] for f in s["files_moved"]}
        ),
        "reading": (
            "the map catches the omission because the paper entry reads the whole tree; it "
            "therefore also predicts every output of every entry that reads the whole tree, "
            "and most of those no walk moved. The widened list is an upper bound, not a "
            "prediction; a next rehearsal compares a walk with both lists"
        ),
    }


# ---- cost ----------------------------------------------------------------------------------------


def _cost(run: dict[str, Any], n_new: int) -> dict[str, Any]:
    seconds = {s["stage"]: s["seconds"] for s in run["stages"]}
    slow = seconds[migration.SLOW_SCENARIO]
    others = [
        v for k, v in seconds.items() if k not in (migration.SLOW_SCENARIO, migration.UNTOUCHED)
    ]
    mean_other = round(sum(others) / len(others), 1)
    n_old = len(migration.SCENARIOS)
    return {
        "what": (
            "seconds from the one committed run record, on a machine shared with other work; "
            "an order of size, not a promise"
        ),
        "seconds_untouched_copy": seconds[migration.UNTOUCHED],
        "seconds_mean_scenario_without_the_slow_step": mean_other,
        "seconds_scenario_with_the_slow_step": slow,
        "n_scenarios_now": n_old,
        "n_scenarios_to_add": n_new,
        "seconds_one_run_slow_step_in_one_scenario": round(
            seconds[migration.UNTOUCHED] + (n_old + n_new - 1) * mean_other + slow, 1
        ),
        "seconds_one_run_slow_step_in_every_scenario_that_moves_the_engine": round(
            seconds[migration.UNTOUCHED] + (n_old + n_new) * slow, 1
        ),
    }


# ---- the protocol ---------------------------------------------------------------------------------

RUNS = [
    {
        "run": "R1",
        "where": "machine A, a clean clone of the pushed commit, no untracked file",
        "interpreter": "the first interpreter of the hosted workflow",
        "environment": "LC_ALL=C.UTF-8, TZ=UTC, PYTHONHASHSEED=0",
        "why": "the reference run",
    },
    {
        "run": "R2",
        "where": "machine A, a second clean clone",
        "interpreter": "the second interpreter of the hosted workflow",
        "environment": "LC_ALL=C.UTF-8, TZ=UTC, PYTHONHASHSEED=0",
        "why": "the interpreter: the run key includes the interpreter version and the copies run "
        "under the interpreter that ran the script",
    },
    {
        "run": "R3",
        "where": "machine A, a third clean clone",
        "interpreter": "as R1",
        "environment": "LC_ALL=C, TZ=America/Sao_Paulo, PYTHONHASHSEED=random",
        "why": "the environment: `_child_env` passes the caller's locale, time zone and hash "
        "seed to every child, and none of the three is fixed by the script today",
    },
    {
        "run": "R4",
        "where": "machine B, not the machine of R1, a clean clone fetched from the remote",
        "interpreter": "as R1",
        "environment": "as R1",
        "why": "the machine: the copy is built from `git ls-files --others --exclude-standard` "
        "as well as tracked files, so an untracked file on one machine is in its copies",
    },
]

CONDITIONS = [
    (
        "scenario_held",
        "every step and every reversal step returned zero and the edited parser "
        "read the corpus as the packet's policy (`_scenario_held`)",
    ),
    (
        "restored_by_the_walk",
        "the reversal walk gave the first copy back byte for byte, no file added or removed",
    ),
    (
        "restored_from_history",
        "a copy restored by checking out the pushed commit, not by walking "
        "back, has the same bytes as the copy the walk restored",
    ),
    (
        "restored_through_a_neighbour",
        "from the pair to a walked pair one axis away, then to the "
        "tree's pair, gives the first copy back byte for byte",
    ),
    (
        "runs_agree",
        "the manifests of R1 to R4 are byte-identical; a run record and a progress "
        "log differ by design and are kept for each run",
    ),
    (
        "no_unexplained_move",
        "every file the walk moved is a root, is predicted by the hash "
        "search, or is an output of a map entry that reads a root; a file outside all three "
        "rejects the evidence until the search or the map names it",
    ),
    (
        "predicted_rows_walked",
        "the T1-Real rows, summary values and README rows the "
        "consequences manifest predicts are the ones the copy ended with",
    ),
    (
        "stale_after_named",
        "every file predicted stale and not moved is named with the target "
        "that rebuilds it, and the signing commit runs those targets or says which it leaves",
    ),
    (
        "no_timeout_no_redo",
        "no child stopped at the time limit and no stage was redone; a redo "
        "of a stage spoiled by the machine is allowed only with its log, and a step that failed on "
        "its merits is a finding and the evidence is rejected",
    ),
]

ROLLBACK = [
    "the operator writes, in a new dated entry, `WITHDRAWS-STRICT-JSON: <signing entry>` on a "
    "line of its own and the signing line of the pair walked back to (the tree's pair or "
    "another walked pair)",
    "`scripts/strict_json_migration.py apply --decision <new entry>` writes the parsers and "
    "walks the steps the forward walk walked, the slow step included where the forward walk "
    "had it",
    "`data/manifests/strict_json_signoff.json` names the new entry and its date; it does not "
    "return to the unsigned record",
    "every file predicted stale and not moved is rebuilt by its own target, or named as left "
    "stale in the entry, as after the forward walk",
    "the rollback is the rehearsal's reversal on the real tree: it is accepted when the "
    "condition `restored_by_the_walk` held for the pair, and when it did not the pair was "
    "never signable",
    "a hosted run of the rollback commit is recorded like any head (issue 16)",
]

OPERATOR_QUESTIONS = [
    "walk all unwalked pairs, or only those the operator wants to be able to sign",
    "walk the slow step (the recollection plan) in every scenario that moves the engine "
    "fingerprint, or in one scenario as today",
    "what counts as a second machine, and whether a hosted runner may be one",
    "whether R3's environment controls are fixed in `_child_env` (a change of a bound file) or "
    "only set by the caller",
    "whether the hash search of D126 is widened, the map is consulted beside it, or both are "
    "kept and compared as here",
    "whether the two looseness findings of D150 and the reader residuals of the wave-7 "
    "verifier (CRLF, a line under a heading, NBSP withdrawal) are repaired in the same change, "
    "since that change makes the rehearsal of D137 one of another tree in any case",
    "whether a rejected pair may be walked again after a repair, and under which entry",
]

MIGRATION_OF_THE_HARNESS = [
    "adding a scenario edits `scripts/strict_json_migration.py`, a bound file of the rehearsal: "
    "from that commit `make strict-json-rehearsal-check` and the tests that read the rehearsal "
    "fail until a new rehearsal is committed",
    "the edit, the runs and their outputs therefore land in one commit, or the edit lands on a "
    "lane whose head is red until the runs are committed; the decision entry says which",
    "`make strict-json-evidence`, `make strict-json-consequences` and this design follow the "
    "new rehearsal; their checks name what is stale",
    "the dry run (`make strict-json-rehearsal-dry-run-check`) is extended to plant a scenario "
    "of each new pair before any long run starts",
    "each run's record and log are kept under a name of the run (R1 to R4); today the script "
    "writes one record and one log and a second `--write` replaces them, so this needs a "
    "change of the script as well",
    "no parser of this tree changes: a rehearsal walks copies, and the tree keeps "
    f"{TREE[AXES[0]]} and {TREE[AXES[1]]} until a signature",
]

NOT_DONE = [
    "no rehearsal run, no scenario added, no bound file of the rehearsal edited",
    "no signature, no choice, no ranking of pairs",
    "no run on a second machine or a second interpreter",
    "the conditions are a design; none has been checked for an unwalked pair, and every "
    "unwalked pair is `not_run`",
    "no model call, no `test_frozen` item, no withdrawn row scored",
]


def build() -> dict[str, Any]:
    rehearsal = _load(migration.MANIFEST_REL)
    run = _load(migration.RUN_REL)
    consequences = _load(CONSEQUENCES_REL)
    evidence = _load(EVIDENCE_REL)
    pairs = _pairs(rehearsal, consequences)
    unwalked = [p for p in pairs if p["state"] == "unwalked"]
    walked = [p for p in pairs if p["state"] == "walked"]
    for p in unwalked:
        neighbours = [
            q["walked_as"]
            for q in walked
            if sum(q["policies"][a] != p["policies"][a] for a in AXES) == 1
        ]
        p["walked_neighbours_one_axis_away"] = sorted(neighbours)
        p["evidence_state"] = "not_run"
        p["conditions"] = {name: None for name, _ in CONDITIONS}
    return {
        "schema_version": 1,
        "decision": DECISION,
        "what_this_is": (
            "a protocol for the next strict-parsing rehearsal: the scenario each unwalked pair "
            "would add, what it is predicted to move, the runs and controls that would decide "
            "whether its evidence lets the gate accept a signature, restoration and rollback. "
            "It chooses no policy and runs nothing"
        ),
        "no_model_call": True,
        "no_test_frozen_item": True,
        "no_parser_changed": True,
        "no_bound_file_changed": True,
        "no_signature_written": True,
        "chooses_no_policy": True,
        "tree_policies": TREE,
        "rests_on": _rests_on(rehearsal, run),
        "n_pairs": len(pairs),
        "n_pairs_walked": len(walked),
        "n_pairs_unwalked": len(unwalked),
        "pairs": pairs,
        "hash_search_omission": _omission(rehearsal, evidence),
        "cost": _cost(run, len(unwalked)),
        "runs": RUNS,
        "conditions": [{"condition": n, "what": w} for n, w in CONDITIONS],
        "outcomes": {
            "not_run": "no run of the protocol; the gate refuses a signature of the pair (today)",
            "evidence_rejected": "a condition failed in some run; the gate keeps refusing the "
            "pair, the runs are kept, and nothing is said of the policy",
            "signable_evidence": "every condition held in every run; the gate may accept a "
            "signature the operator writes. It is not a recommendation",
        },
        "restoration_routes": [
            "tree -> pair -> tree, by the reversal walk (as D137)",
            "tree -> pair, then the pushed commit checked out, compared with the walked copy",
            "tree -> pair -> a walked pair one axis away -> tree",
        ],
        "rollback": ROLLBACK,
        "migration_of_the_harness": MIGRATION_OF_THE_HARNESS,
        "operator_questions": [{"question": q, "decided": None} for q in OPERATOR_QUESTIONS],
        "not_done": NOT_DONE,
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def _c(value: Any) -> str:
    return f"`{value}`" if value not in (None, "") else "none"


def _names(values: list[str]) -> str:
    return ", ".join(f"`{v}`" for v in values) if values else "none"


def render_block(report: dict[str, Any]) -> str:
    lines: list[str] = [BEGIN, ""]
    add = lines.append
    add(
        f"Generated by `scripts/strict_json_unwalked_pair_design.py` from `{OUT.relative_to(ROOT)}`."
        " Nothing here is a choice or a run."
    )
    add("")
    r = report["rests_on"]
    add("### 1. What the design rests on")
    add("")
    add(
        f"Rehearsal of commit `{r['commit_the_run_copied'][:7]}`: {r['n_runs']} run, "
        f"{r['n_machines_of_the_runs']} machine, interpreter {_names(r['interpreters_of_the_runs'])}. "
        f"Hosted workflow interpreters: {_names(r['interpreters_of_the_hosted_workflow'])}; of them "
        f"no rehearsal ran under {_names(r['hosted_interpreters_no_rehearsal_ran_under'])}. "
        f"Bound files that differ from this tree: {_names(r['bound_files_that_differ_from_the_tree'])}. "
        f"Run record problems: {len(r['run_record_problems'])}. Sign-off record: "
        f"`{r['signoff_status']}`; signatures in force: "
        f"{_names(r['signatures_in_force_in_decisions_md'])}."
    )
    add("")
    add(
        f"### 2. The pairs: {report['n_pairs']}, of them {report['n_pairs_walked']} walked and "
        f"{report['n_pairs_unwalked']} unwalked"
    )
    add("")
    add(
        "| Pair | State | Walked as / proposed scenario | Composes only walked single walks | "
        "Walked neighbours one axis away | T1-Real rows predicted to move | README rows "
        "predicted to change | Files holding a moved hash | Evidence |"
    )
    add("|---|---|---|---|---|---|---|---|---|")
    for p in report["pairs"]:
        pr = p["predicted"]
        prop = p.get("proposed_scenario")
        add(
            f"| `{p['pair']}` | {p['state']} | "
            f"{_c(p['walked_as']) if prop is None else _c(prop['name']) + ' (new)'} | "
            f"{'n/a' if prop is None else ('yes' if prop['composes_only_walked_single_walks'] else 'no')} | "
            f"{'n/a' if prop is None else _names(p['walked_neighbours_one_axis_away'])} | "
            f"{pr['t1_real_rows_whose_stored_reading_moves']} | {pr['readme_rows_changed']} | "
            f"{pr['n_files_holding_a_hash_that_moves']} | {p.get('evidence_state', 'n/a')} |"
        )
    add("")
    o = report["hash_search_omission"]
    add("### 3. The hash-search omission")
    add("")
    add(
        f"Files a walk moved that the hash search does not list (roots left out): "
        f"{_names(o['omitted_files'])}. Each is an output of a map entry that reads a root: "
        f"{'yes' if o['every_omitted_file_is_an_output_of_such_an_entry'] else 'no'}. Map entries "
        f"reading a root: {o['n_map_entries_reading_a_root']}, with "
        f"{o['n_outputs_of_those_entries']} outputs, of which "
        f"{len(o['outputs_of_those_entries_no_walk_moved'])} no walk moved. "
        f"{o['reading'][0].upper()}{o['reading'][1:]}."
    )
    add("")
    c = report["cost"]
    add("### 4. Cost, from the one run record")
    add("")
    add(
        f"Untouched copy {c['seconds_untouched_copy']} s; a scenario without the slow step "
        f"{c['seconds_mean_scenario_without_the_slow_step']} s on average; the scenario with it "
        f"{c['seconds_scenario_with_the_slow_step']} s. With {c['n_scenarios_to_add']} scenarios "
        f"added to {c['n_scenarios_now']}, one run is about "
        f"{c['seconds_one_run_slow_step_in_one_scenario']} s with the slow step in one scenario, "
        f"and at most {c['seconds_one_run_slow_step_in_every_scenario_that_moves_the_engine']} s "
        f"with it in every scenario. The protocol asks for {len(report['runs'])} runs. "
        f"{c['what'].capitalize()}."
    )
    add("")
    add("### 5. Runs")
    add("")
    add("| Run | Where | Interpreter | Environment | Why |")
    add("|---|---|---|---|---|")
    for run in report["runs"]:
        add(
            f"| {run['run']} | {run['where']} | {run['interpreter']} | `{run['environment']}` "
            f"| {run['why']} |"
        )
    add("")
    add("### 6. Conditions on each unwalked pair (every one is unchecked today)")
    add("")
    add("| Condition | What |")
    add("|---|---|")
    for cond in report["conditions"]:
        add(f"| `{cond['condition']}` | {cond['what']} |")
    add("")
    add("Outcomes:")
    add("")
    for name, what in report["outcomes"].items():
        add(f"- `{name}`: {what}")
    add("")
    add("### 7. Restoration routes")
    add("")
    for route in report["restoration_routes"]:
        add(f"- {route}")
    add("")
    add("### 8. Rollback after a signature")
    add("")
    for i, step in enumerate(report["rollback"], 1):
        add(f"{i}. {step}")
    add("")
    add("### 9. Changing the harness")
    add("")
    for item in report["migration_of_the_harness"]:
        add(f"- {item}")
    add("")
    add("### 10. The operator's questions (none decided)")
    add("")
    for q in report["operator_questions"]:
        add(f"- {q['question']}")
    add("")
    add("### 11. Not done")
    add("")
    for item in report["not_done"]:
        add(f"- {item}")
    add("")
    add(END)
    return "\n".join(lines)


def doc_with_block(doc_text: str, block: str) -> str:
    start, end = doc_text.index(BEGIN), doc_text.index(END) + len(END)
    return doc_text[:start] + block + doc_text[end:]


def holds_a_digest(text: str) -> bool:
    """A run of twelve or more hexadecimal characters other than a full commit id."""
    return any(len(m) not in (40,) for m in _HEX.findall(text))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = build()
    text = render(report)
    doc = doc_with_block(DOC.read_text(encoding="utf-8"), render_block(report))
    if args.write:
        OUT.write_text(text, encoding="utf-8")
        DOC.write_text(doc, encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)} and the block of {DOC.relative_to(ROOT)}")
        return 0
    stale = [
        p.relative_to(ROOT).as_posix()
        for p, want in ((OUT, text), (DOC, doc))
        if not p.exists() or p.read_text(encoding="utf-8") != want
    ]
    if stale:
        print("stale; run `make strict-json-unwalked-pair-design`: " + ", ".join(stale))
        return 1
    print("strict-parsing unwalked-pair design is what the tree produces")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
