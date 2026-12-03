"""The two strict-parsing choices after the rehearsal: prediction against walk (DECISIONS.md D150).

Offline; calls no model, builds no `test_frozen` item, changes no parser, walks no migration and
signs nothing. `--write` writes `data/manifests/strict_json_decision_evidence.json` and the
generated block of `docs/STRICT_JSON_DECISION_EVIDENCE.md`; without it both are compared byte for
byte and nothing is written (`tests/test_strict_json_decision_evidence.py`).

Three committed sources say something about each policy of `ISSUES.md` issue 25: the packet
(D096) counts, the consequences manifest (D126) predicts from committed files, and the rehearsal
(D113, D135, D137) walked five scenarios on copies. This script reads them side by side:

- **Options and pairs.** One row per policy and per pair: what was walked, what was only
  predicted, what the signature gate would say.
- **Prediction against walk.** For each walked scenario, the files the hash search said go
  stale beside the files the copy moved, and the predicted rows, summary values and README rows
  beside what the copy ended with.
- **Composition.** Whether the one walked pair is the union of its two single walks.
- **Restoration.** What each stage restored, and the source variants written and written back
  on copies of the two parser files alone, for every policy and every pair, walked or not.
- **Source variants read hostile text.** Each variant compiled in memory, never written to the
  tree, reads the probes of the consequences manifest, the rehearsal's corpus and further texts
  aimed at the variants' own code; compared with the packet's policy (a refusal on top).
- **Signature gate and signing line.** `check_record` on a signature that exists only in
  memory, for every pair; the signing-line reader on lines written to mislead it.

It holds no SHA-256: a hash of a parser, of a row file or of a file that holds one would make it
a file the consequences manifest has to list, and the two would then follow each other (D138).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / "src", ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import strict_json_decision_packages as packages  # noqa: E402
import strict_json_migration as migration  # noqa: E402
import strict_json_policy_consequences as consequences  # noqa: E402

OUT = ROOT / "data" / "manifests" / "strict_json_decision_evidence.json"
DOC = ROOT / "docs" / "STRICT_JSON_DECISION_EVIDENCE.md"
BEGIN = "<!-- BEGIN GENERATED: strict-json-decision-evidence -->"
END = "<!-- END GENERATED: strict-json-decision-evidence -->"
DECISION = "DECISIONS.md D150"
AXES = migration.AXES
TREE = dict(migration.TREE_POLICY)
POLICIES = {axis: tuple(migration.REGIONS[axis][1]) for axis in AXES}
PAIRS = [{AXES[0]: a, AXES[1]: e} for a in POLICIES[AXES[0]] for e in POLICIES[AXES[1]]]
# An entry id and a date no entry carries: the signature tried against the gate is never written.
PROBE_ENTRY, PROBE_DATE = "D999", "2099-01-01"


def _load(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def _pair_name(choice: dict[str, str]) -> str:
    return f"{choice[AXES[0]]} + {choice[AXES[1]]}"


def _scenario_of(rehearsal: dict[str, Any], choice: dict[str, str]) -> dict[str, Any] | None:
    for scenario in rehearsal["scenarios"]:
        if migration._full_choice(scenario["policies"]) == choice:
            return scenario
    return None


# ---- inputs ---------------------------------------------------------------------------------------


def _inputs(rehearsal: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    committed = consequences.OUT.read_text(encoding="utf-8")
    return {
        "rehearsal": {
            "manifest": migration.MANIFEST_REL,
            "bound_files_that_differ_from_the_tree": migration.stale_bindings(ROOT),
            "run_record_problems": migration.run_record_problems(ROOT),
            "n_scenarios": len(rehearsal["scenarios"]),
            "n_scenarios_held": sum(migration._scenario_held(s) for s in rehearsal["scenarios"]),
            "commit_the_run_copied": run["tree_at_the_last_invocation"]["head"],
            "n_paths_differing_from_that_commit": run["tree_at_the_last_invocation"][
                "n_paths_differing_from_head"
            ],
            "n_invocations": run["n_invocations"],
            "n_stages_taken_from_a_checkpoint": sum(
                s["resumed_from_a_checkpoint"] for s in run["stages"]
            ),
            "n_runs_this_evidence_rests_on": 1,
        },
        "consequences": {
            "manifest": consequences.OUT.relative_to(ROOT).as_posix(),
            "is_what_the_tree_produces": committed == consequences.render(consequences.build()),
        },
        "signoff_record": {
            "file": migration.RECORD_REL,
            "status": _load(migration.RECORD_REL)["status"],
            "signatures_in_force_in_decisions_md": sorted(
                migration.read_signatures((ROOT / "DECISIONS.md").read_text("utf-8"))["in_force"]
            ),
        },
    }


# ---- prediction against walk ----------------------------------------------------------------------


def _predicted_pair(report: dict[str, Any], choice: dict[str, str]) -> dict[str, Any]:
    return next(
        p for p in report["interaction"]["pairs"] if all(p[axis] == choice[axis] for axis in AXES)
    )


def _prediction_against_walk(
    report: dict[str, Any], rehearsal: dict[str, Any]
) -> list[dict[str, Any]]:
    holders = report["reversal"]["hash_holders"]["files"]
    t1_files = set(rehearsal["bound_to"]["t1_real_files"])
    out = []
    for scenario in rehearsal["scenarios"]:
        choice = migration._full_choice(scenario["policies"])
        pair = _predicted_pair(report, choice)
        predicted = set(pair["files_holding_a_hash_that_moves"])
        moved = {f["path"]: f for f in scenario["files_moved"]}
        named = {f["path"]: f["why"] for f in scenario["files_invalidated_and_not_rebuilt_here"]}
        walked_not_predicted = []
        for path in sorted(set(moved) - predicted):
            if path in migration.PARSER_FILES:
                kind = "the parser the scenario edits"
            elif path in t1_files:
                kind = "a T1-Real file; predicted as rows and summary values, not as a hash"
            elif path == migration.README_REL:
                kind = "the README; predicted as rows of its T1-Real table, not as a hash"
            else:
                kind = "not found by the hash search and predicted nowhere"
            walked_not_predicted.append({"path": path, "what": kind})
        readme = report["documents"]["readme"]["per_policy"][choice[AXES[1]]]
        rows_after = set(scenario["readme_t1_real_rows_after"])
        out.append(
            {
                "scenario": scenario["scenario"],
                "policies": choice,
                "files": {
                    "n_predicted_stale": len(predicted),
                    "n_moved_by_the_walk": len(moved),
                    "predicted_and_moved": sorted(predicted & set(moved)),
                    "predicted_and_not_moved": [
                        {
                            "path": path,
                            "written_by": holders[path]["written_by"],
                            "named_by_the_rehearsal_as_not_rebuilt": path in named,
                        }
                        for path in sorted(predicted - set(moved))
                    ],
                    "moved_and_not_predicted": walked_not_predicted,
                },
                "t1_real_rows": {
                    "predicted": pair["t1_real_rows_whose_stored_reading_moves"],
                    "walked": sum(
                        f["n_rows_changed"] for f in moved.values() if f["kind"] == "rows"
                    ),
                },
                "t1_real_summary_values": {
                    "predicted": pair["t1_real_summary_values_changed"],
                    "walked": sum(
                        f["n_values_changed"]
                        for path, f in moved.items()
                        if path in t1_files and f["kind"] == "json"
                    ),
                },
                "readme_rows": {
                    "predicted": readme["n_rows_changed"],
                    "walked_lines_added": moved.get(migration.README_REL, {})
                    .get("n_lines_not_in_the_other", {})
                    .get("added", 0),
                    "every_predicted_row_is_a_row_the_copy_ended_with": all(
                        row["becomes"] in rows_after for row in readme["rows_changed"]
                    ),
                    "no_row_the_prediction_replaces_is_left_in_the_copy": not any(
                        row["was"] in rows_after for row in readme["rows_changed"]
                    ),
                },
            }
        )
    return out


def _composition(rehearsal: dict[str, Any]) -> list[dict[str, Any]]:
    """Each walked pair that moves both parsers, beside the two walks of one policy each."""
    singles = {
        tuple(s["policies"].items()): s for s in rehearsal["scenarios"] if len(s["policies"]) == 1
    }
    out = []
    for scenario in rehearsal["scenarios"]:
        if len(scenario["policies"]) != 2:
            continue
        parts = [singles.get((item,)) for item in scenario["policies"].items()]
        if None in parts:
            continue
        slow = {f["path"] for part in parts for f in part["files_invalidated_and_not_rebuilt_here"]}

        def union(key: str, parts: list[Any] = parts) -> set[str]:
            return {x if isinstance(x, str) else x["path"] for part in parts for x in part[key]}

        files, tests = union("files_moved"), union("focused_tests_failing_after_the_migration")
        pair_files = {f["path"] for f in scenario["files_moved"]}
        pair_tests = set(scenario["focused_tests_failing_after_the_migration"])
        moved = {f["path"]: f for f in scenario["files_moved"]}
        differing = []
        for path in sorted(pair_files & files):
            descriptions = [
                {k: v for k, v in f.items() if k != "sha256_after"}
                for part in parts
                for f in part["files_moved"]
                if f["path"] == path
            ]
            mine = {k: v for k, v in moved[path].items() if k != "sha256_after"}
            if mine not in descriptions:
                differing.append(path)
        out.append(
            {
                "pair": scenario["scenario"],
                "single_walks": [part["scenario"] for part in parts],
                "files_moved_by_the_pair_and_by_neither_single_walk": sorted(pair_files - files),
                "of_those_left_unbuilt_by_the_single_walks_on_purpose": sorted(
                    (pair_files - files) & slow
                ),
                "files_moved_by_a_single_walk_and_not_by_the_pair": sorted(files - pair_files),
                "files_both_moved_whose_description_differs_from_each_single_walk": differing,
                "focused_tests_failing_are_the_union": pair_tests == tests,
                "focused_tests_failing_only_in_the_pair": sorted(pair_tests - tests),
                "focused_tests_failing_only_in_a_single_walk": sorted(tests - pair_tests),
                "gates_failing_after_the_migration_are_the_union": set(
                    scenario["gates_failing_after_the_migration"]
                )
                == union("gates_failing_after_the_migration"),
            }
        )
    return out


# ---- restoration ----------------------------------------------------------------------------------


def _stage_restoration(rehearsal: dict[str, Any]) -> list[dict[str, Any]]:
    untouched = rehearsal["untouched_copy"]
    out: list[dict[str, Any]] = [
        {
            "stage": migration.UNTOUCHED,
            "n_steps": len(untouched["steps"]),
            "n_steps_failed": sum(s["rc"] != 0 for s in untouched["steps"]),
            "every_byte_as_before": untouched["steps_leave_every_byte"],
            "files_left_different": list(untouched["files_the_steps_moved"]),
            "caches_left": list(untouched["caches_left_in_the_copy"]),
        }
    ]
    for scenario in rehearsal["scenarios"]:
        back = scenario["reversal"]
        out.append(
            {
                "stage": scenario["scenario"],
                "n_steps": len(scenario["steps"]),
                "n_steps_failed": sum(s["rc"] != 0 for s in scenario["steps"]),
                "n_reversal_steps": len(back["steps"]),
                "n_reversal_steps_failed": sum(s["rc"] != 0 for s in back["steps"]),
                "reversal_walks_the_same_steps": [s["step"] for s in back["steps"]]
                == [s["step"] for s in scenario["steps"]],
                "every_byte_as_before": back["tree_restored_byte_for_byte"],
                "files_left_different": list(back["files_not_restored"]),
                "files_added": list(scenario["files_added"]),
                "files_removed": list(scenario["files_removed"]),
                "caches_left": list(scenario["caches_left_in_the_copy"]),
                "edited_source_is_lint_clean": scenario["edited_source_is_lint_clean"],
            }
        )
    return out


def _source_round_trips() -> dict[str, Any]:
    """Every policy written into a copy of the two parser files and written back; no step walked."""
    committed = {rel: (ROOT / rel).read_bytes() for rel in migration.PARSER_FILES}
    rows, routes_tried, routes_differing = [], 0, []
    with tempfile.TemporaryDirectory(prefix="contabench_strict_json_evidence_") as tmp:
        root = Path(tmp)

        def reset() -> None:
            for rel, data in committed.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_bytes(data)

        def state() -> dict[str, bytes]:
            return {rel: (root / rel).read_bytes() for rel in migration.PARSER_FILES}

        direct: dict[str, dict[str, bytes]] = {}
        for choice in PAIRS:
            reset()
            for axis in AXES:
                migration.set_policy(root, axis, choice[axis])
            recognised = {axis: migration.source_policy(root, axis) for axis in AXES}
            direct[_pair_name(choice)] = state()
            for axis in reversed(AXES):
                migration.set_policy(root, axis, TREE[axis])
            rows.append(
                {
                    "pair": _pair_name(choice),
                    "walked_by_the_rehearsal": False,  # set by the caller
                    "source_recognised_as_the_pair": recognised == choice,
                    "parser_files_as_committed_after_writing_the_tree_s_back": state() == committed,
                }
            )
        # From any pair to any pair: the bytes depend on where the walk ends, not where it began.
        for start in PAIRS:
            for end in PAIRS:
                reset()
                for choice in (start, end):
                    for axis in AXES:
                        migration.set_policy(root, axis, choice[axis])
                routes_tried += 1
                if state() != direct[_pair_name(end)]:
                    routes_differing.append(f"{_pair_name(start)} -> {_pair_name(end)}")
    return {
        "what": (
            "the source variants of scripts/strict_json_migration.py written into a temporary "
            "copy of the two parser files and written back. It is the first and last step of a "
            "migration and of its reversal, and nothing between; the tree's parsers are not "
            "written"
        ),
        "pairs": rows,
        "n_routes_between_pairs_tried": routes_tried,
        "routes_whose_bytes_depend_on_the_start": routes_differing,
    }


# ---- source variants read hostile text ------------------------------------------------------------


def _variant_module(axis: str, policy: str) -> types.ModuleType:
    """The parser module with `policy` written in, compiled in memory; no file is written."""
    rel, variants = migration.REGIONS[axis]
    text = (ROOT / rel).read_text(encoding="utf-8")
    if text.count(variants[TREE[axis]]) != 1:
        raise SystemExit(f"{rel}: the region of {axis} is not the tree's variant exactly once")
    name = "contabench." + ".".join(Path(rel).with_suffix("").parts[2:])
    module = types.ModuleType(f"{name}__variant_{policy}")
    module.__package__ = name.rpartition(".")[0]
    module.__file__ = str(ROOT / rel)
    source = text.replace(variants[TREE[axis]], variants[policy])
    # `from __future__ import annotations` is in the source; dataclasses need the module listed.
    sys.modules[module.__name__] = module
    try:
        exec(compile(source, f"{rel}@{policy}", "exec"), module.__dict__)  # noqa: S102
    finally:
        del sys.modules[module.__name__]
    return module


def _arm_by_variant(module: types.ModuleType, text: str) -> str:
    pred = module.parse_strict_json_prediction(text, "probe", "arm0_parametric", "scripted")
    if not pred.parsed_ok:
        return "unparsed"
    if pred.abstained:
        return "abstained"
    return "no amount" if pred.predicted_tax_brl is None else str(pred.predicted_tax_brl)


def _t1_by_variant(module: types.ModuleType, text: str) -> str:
    code, abstained = module.parse_ncm(text)
    if code is None and not abstained:
        return "unparsed"
    return f"{code or 'no code'}{', abstained' if abstained else ''}"


_NCM = '{"ncm_8": "84713012"}'
# Texts aimed at the code of the variants, not at the policies: the second reading of the text
# `number_plain` makes with `json.loads`, and the two ways the envelope variants strip and match.
AIMED_ARM: tuple[tuple[str, str, str], ...] = (
    ("integer", '{"primary_tax_brl": 100}', "an integer, which the second reading never sees"),
    ("capital_exponent", '{"primary_tax_brl": 1E2}', "a capital exponent"),
    ("exponent_zero", '{"primary_tax_brl": 1.0e0}', "an exponent of zero"),
    ("fraction_only", '{"primary_tax_brl": 100.0}', "a fraction and no exponent"),
    ("minus_zero_integer", '{"primary_tax_brl": -0}', "minus zero as an integer"),
    ("overflow", '{"primary_tax_brl": 1e400}', "an exponent no double holds"),
    ("underflow", '{"primary_tax_brl": 1e-400}', "an exponent that underflows to zero"),
    ("no_decimal", '{"primary_tax_brl": 1e99999999999999999999}', "an exponent Decimal refuses"),
    ("escaped_key", '{"primary\\u005ftax_brl": 1e2}', "the key written with an escape"),
    (
        "nested_same_key_plain_outside",
        '{"primary_tax_brl": 1.5, "fields": {"primary_tax_brl": 1e2}}',
        "a plain amount, and the same key one level down with an exponent",
    ),
    (
        "nested_same_key_exponent_outside",
        '{"fields": {"primary_tax_brl": 1.5}, "primary_tax_brl": 1e2}',
        "an exponent amount, and the same key one level down written plainly",
    ),
    (
        "exponent_elsewhere",
        '{"primary_tax_brl": 100.5, "confidence": 1e-1}',
        "a plain amount beside a confidence with an exponent",
    ),
    ("letter_e_elsewhere", '{"primary_tax_brl": 1.5, "x": "e"}', "the letter e in another value"),
    ("null", '{"primary_tax_brl": null}', "a null amount"),
    ("abstain_exponent", '{"primary_tax_brl": 1e2, "abstain": true}', "an abstention"),
    ("string_exponent", '{"primary_tax_brl": "1e2"}', "an exponent inside a string"),
    ("fenced_exponent", '```json\n{"primary_tax_brl": 1e2}\n```', "an exponent in a fence"),
    ("bare_fence_fraction", '```\n{"primary_tax_brl": 100.5}\n```', "a fraction in a bare fence"),
    ("past_double", '{"primary_tax_brl": 12345678901234567.89}', "more digits than a double"),
    (
        "fraction_of_4400_digits",
        '{"primary_tax_brl": ' + "9" * 4400 + ".5}",
        "a fraction after more digits than Python converts to an integer",
    ),
    (
        "four_hundred_zeros",
        '{"primary_tax_brl": 0.' + "0" * 400 + "1}",
        "a fraction of four hundred zeros and a one",
    ),
    ("list", '{"primary_tax_brl": [1e2]}', "an exponent inside a list"),
    ("abstain_null", '{"primary_tax_brl": 100, "abstain": null}', "abstain written as null"),
)
AIMED_T1: tuple[tuple[str, str, str], ...] = (
    ("fence", f"```json\n{_NCM}\n```", "one fence"),
    ("bare_fence_then_text", f"```\n{_NCM}\n```\ntext", "a bare fence, then text"),
    ("fence_on_one_line", f"``` {_NCM} ```", "a fence on one line"),
    ("text_before", f"x {_NCM}", "text before the object"),
    ("text_after", f"{_NCM} x", "text after the object"),
    ("no_break_spaces", f"\u00a0{_NCM}\u00a0", "no-break spaces around the object"),
    ("form_feed", f"\x0c{_NCM}", "a form feed before the object"),
    ("unit_separator", f"\x1f{_NCM}", "a unit separator before the object"),
    ("file_separator_after", f"{_NCM}\x1c", "a file separator after the object"),
    ("line_separator", f"\u2028{_NCM}", "a line separator before the object"),
    ("next_line_after_fence", f"```json\n{_NCM}\n```\x85", "a next-line character after a fence"),
    ("vertical_tabs_in_fence", f"```json\x0b{_NCM}\x0b```", "vertical tabs inside a fence"),
    ("no_break_space_in_fence", f"```json\u00a0{_NCM}```", "a no-break space after the tag"),
    ("fence_crlf", f"```json\r\n{_NCM}\r\n```", "a fence with Windows line ends"),
    ("fence_unclosed", f"```json\n{_NCM}", "a fence that is not closed"),
    ("fence_only_closed", f"{_NCM}\n```", "a closing fence and no opening one"),
    ("fence_in_a_fence", f"```\n```json\n{_NCM}\n```", "a fence opened twice"),
    ("empty_fence_then_object", f"```json\n```\n{_NCM}", "an empty fence, then the object"),
    ("fence_then_empty_object", f"```json\n{_NCM}\n```\n{{}}", "a fence, then an empty object"),
    ("fence_then_fence_marks", f"```json\n{_NCM}\n``` ```", "a fence, then another fence mark"),
    ("two_objects", f"{_NCM}{_NCM}", "two objects with nothing between"),
    ("list_of_one", f"[{_NCM}]", "the object inside a list"),
    ("fenced_list", f"```json\n[{_NCM}]\n```", "a list inside a fence"),
    ("abstention", '{"abstain": true}', "an abstention and no code"),
    ("abstention_after_text", 'x {"abstain": true}', "text, then an abstention"),
    (
        "fenced_abstention_then_text",
        '```json\n{"abstain": true}\n```\nporque',
        "as the pilot wrote",
    ),
    ("empty_object", "{}", "an empty object"),
)


def _variant_readings(t1_rows: list[str]) -> dict[str, Any]:
    corpus = migration.corpus(packages, t1_rows)
    sets = {
        AXES[0]: (
            ("probes of the consequences manifest", [t for _, t, _ in consequences.ARM_PROBES]),
            ("corpus of the rehearsal", corpus["amount"]),
            ("texts aimed at the variants", [t for _, t, _ in AIMED_ARM]),
        ),
        AXES[1]: (
            ("probes of the consequences manifest", [t for _, t, _ in consequences.T1_PROBES]),
            ("corpus of the rehearsal", corpus["t1_real"]),
            ("texts aimed at the variants", [t for _, t, _ in AIMED_T1]),
        ),
    }
    by_variant = {AXES[0]: _arm_by_variant, AXES[1]: _t1_by_variant}
    by_policy = {AXES[0]: consequences._arm_reading, AXES[1]: consequences._t1_reading}
    walked = {
        f"{axis}={policy}"
        for name, partial in migration.SCENARIOS
        for axis, policy in partial.items()
    }
    rows, aimed = [], {axis: [] for axis in AXES}
    for axis in AXES:
        modules = {policy: _variant_module(axis, policy) for policy in POLICIES[axis]}
        for policy, module in modules.items():
            for set_name, texts in sets[axis]:
                differing = [
                    text[:120]
                    for text in texts
                    if by_variant[axis](module, text) != by_policy[axis](text, policy)
                ]
                rows.append(
                    {
                        "axis": axis,
                        "policy": policy,
                        "is_the_tree": policy == TREE[axis],
                        "compared_by_the_rehearsal_in_a_copy": f"{axis}={policy}" in walked,
                        "texts": set_name,
                        "n_texts": len(texts),
                        "n_read_differently_by_the_variant_and_the_policy": len(differing),
                        "read_differently": differing,
                    }
                )
        for probe_id, text, note in AIMED_ARM if axis == AXES[0] else AIMED_T1:
            readings = {p: by_variant[axis](m, text) for p, m in modules.items()}
            aimed[axis].append(
                {
                    "id": probe_id,
                    "what": note,
                    **{k: v for k, v in consequences._shown(text).items() if k != "text_sha256"},
                    "read_as_by_the_source_variant": readings,
                    "every_variant_reads_it_as_the_tree": len(set(readings.values())) == 1,
                }
            )
    return {
        "what": (
            "each source variant of scripts/strict_json_migration.py compiled in memory as the "
            "parser module it would be, and read beside the packet's policy (the tree's reading "
            "with a refusal on top). The rehearsal made this comparison in a copy for the "
            "policies it walked, on its corpus only"
        ),
        "comparisons": rows,
        "n_comparisons": len(rows),
        "n_comparisons_with_a_difference": sum(
            r["n_read_differently_by_the_variant_and_the_policy"] > 0 for r in rows
        ),
        "texts_aimed_at_the_variants": aimed,
    }


# ---- the signature gate and the signing line ------------------------------------------------------


def _gate(rehearsal: dict[str, Any]) -> list[dict[str, Any]]:
    """`check_record` on a signature that exists in memory only, for every pair."""
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    if PROBE_ENTRY in decisions:
        raise SystemExit(f"{PROBE_ENTRY} is in DECISIONS.md; the probe needs an id no entry has")
    packet = _load(migration.PACKET_REL)
    tree_status = migration.tree_status(ROOT)
    fixed = {
        "packet": packet,
        "packet_sha256": migration._sha(ROOT / migration.PACKET_REL),
        "rehearsal": rehearsal,
        "rehearsal_sha256": migration._sha(ROOT / migration.MANIFEST_REL),
    }
    out = []
    for choice in PAIRS:
        record = migration.template(choice, ROOT)
        record.update(decision=PROBE_ENTRY, signed_on=PROBE_DATE)
        entry = (
            f"\n## {PROBE_DATE} — {PROBE_ENTRY}: An Entry That Does Not Exist\n\n"
            f"{migration.signing_line(choice, PROBE_ENTRY)}\n"
        )
        migrated = {
            axis: {
                "by_source": choice[axis],
                "by_behaviour_on_the_packet_probes": [choice[axis]],
                "agree": True,
            }
            for axis in AXES
        }

        def problems(status: dict[str, Any], text: str, record: Any = record) -> list[str]:
            return migration.check_record(record, status=status, decisions_text=text, **fixed)

        withdrawal = f"\n{migration.WITHDRAW_MARKER}: {PROBE_ENTRY}\n"
        out.append(
            {
                "pair": _pair_name(choice),
                "is_the_tree": choice == TREE,
                "walked_as": (_scenario_of(rehearsal, choice) or {}).get("scenario"),
                "signed_with_the_parsers_moved": problems(migrated, decisions + entry),
                "signed_with_the_parsers_as_they_are": problems(tree_status, decisions + entry),
                "signed_with_the_parsers_moved_then_withdrawn": problems(
                    migrated, decisions + entry + withdrawal
                ),
                "record_and_parsers_moved_with_no_signing_line": problems(migrated, decisions),
            }
        )
    return out


def _signing_line_probes() -> list[dict[str, Any]]:
    """Signing lines written to mislead the reader, in a text that exists in memory only."""
    choice = PAIRS[-1]
    line = migration.signing_line(choice, PROBE_ENTRY)
    head = f"## {PROBE_DATE} — {PROBE_ENTRY}: An Entry That Does Not Exist\n"
    other = f"## {PROBE_DATE} — D998: Another Entry That Does Not Exist\n\nText.\n\n"
    probes = (
        ("plain", "the line between blank lines in its entry", f"{head}\n{line}\n"),
        ("crlf", "the same text with Windows line ends", f"{head}\n{line}\n".replace("\n", "\r\n")),
        (
            "between_no_break_space_lines",
            "between two lines that hold only a no-break space",
            f"{head}\nText.\n\u00a0\n{line}\n\u00a0\nText.\n",
        ),
        ("trailing_space", "a space after the line", f"{head}\n{line} \n"),
        ("trailing_no_break_space", "a no-break space after the line", f"{head}\n{line}\u00a0\n"),
        ("indented", "one space before the line", f"{head}\n {line}\n"),
        ("list_item", "as a list item", f"{head}\n- {line}\n"),
        ("joined_to_text", "directly below a sentence", f"{head}\nText.\n{line}\n"),
        ("in_a_fence", "inside a fence", f"{head}\n```\n{line}\n```\n"),
        ("in_a_comment", "inside an HTML comment", f"{head}\n<!--\n{line}\n-->\n"),
        ("in_another_entry", "in an entry it does not name", f"{other}{line}\n"),
        ("entry_headed_twice", "under an id that heads two entries", f"{head}\n{line}\n\n{head}\n"),
        ("twice", "twice in its entry", f"{head}\n{line}\n\n{line}\n"),
        (
            "unknown_policy",
            "naming a policy the packet does not have",
            f"{head}\n{line.replace(choice[AXES[1]], 'any_object')}\n",
        ),
        (
            "withdrawn_in_a_comment",
            "signed, and withdrawn inside an HTML comment",
            f"{head}\n{line}\n\n<!-- {migration.WITHDRAW_MARKER}: {PROBE_ENTRY} -->\n",
        ),
    )
    out = []
    for probe_id, what, text in probes:
        try:
            read = migration.read_signatures(text)
            in_force = read["in_force"]
            reading = (
                "stands"
                if in_force.get(PROBE_ENTRY) == choice
                else ("stands for another choice" if in_force else "signs nothing")
            )
            withdrawn = PROBE_ENTRY in read["withdrawn"]
        except (ValueError, SystemExit) as exc:
            reading, withdrawn = f"refused: {str(exc)[:80]}", False
        out.append({"id": probe_id, "what": what, "reading": reading, "withdrawn": withdrawn})
    return out


# ---- options, pairs, documents --------------------------------------------------------------------


def _options(
    report: dict[str, Any], rehearsal: dict[str, Any], gate: list[dict[str, Any]]
) -> dict[str, list[dict[str, Any]]]:
    gate_by_pair = {row["pair"]: row for row in gate}
    wordings = report["documents"]["wordings_of_the_tree_s_reading"]
    probes = {AXES[0]: report["probes"]["arms"]["probes"], AXES[1]: report["probes"]["t1_real"]}
    probes[AXES[1]] = probes[AXES[1]]["probes"]
    out: dict[str, list[dict[str, Any]]] = {}
    for axis in AXES:
        rows = []
        for policy in POLICIES[axis]:
            alone = {**TREE, axis: policy}
            scenario = _scenario_of(rehearsal, alone)
            pair = _predicted_pair(report, alone)
            in_pairs = [
                s["scenario"]
                for s in rehearsal["scenarios"]
                if len(s["policies"]) == 2 and s["policies"].get(axis) == policy
            ]
            read = [p for p in probes[axis] if p["read_as"][TREE[axis]] != "unparsed"]
            rows.append(
                {
                    "policy": policy,
                    "is_the_tree": policy == TREE[axis],
                    "walked_alone_as": scenario["scenario"] if scenario else None,
                    "walked_in_the_pairs": in_pairs,
                    "t1_real_rows_predicted_to_move": pair[
                        "t1_real_rows_whose_stored_reading_moves"
                    ],
                    "readme_rows_predicted_to_change": pair["readme_rows_changed"],
                    "withdrawn_pilot_rows_read_differently": pair["pilot_rows_read_differently"],
                    "n_files_predicted_stale": len(pair["files_holding_a_hash_that_moves"]),
                    "n_files_the_walk_moved": scenario["n_files_moved"] if scenario else None,
                    "n_focused_tests_failing_after_the_walk": (
                        len(scenario["focused_tests_failing_after_the_migration"])
                        if scenario
                        else None
                    ),
                    "gates_failing_after_the_walk": (
                        scenario["gates_failing_after_the_migration"] if scenario else None
                    ),
                    "n_sentences_that_stop_being_true": sum(
                        policy in w["stops_being_true_under"] for w in wordings
                    ),
                    "n_hostile_probes_the_tree_reads": len(read),
                    "n_of_them_this_policy_refuses": sum(
                        p["read_as"][policy] == "unparsed" for p in read
                    ),
                    "walk_restored_every_byte": (
                        scenario["reversal"]["tree_restored_byte_for_byte"] if scenario else None
                    ),
                    "gate_refuses_a_signature_of_it_alone_today": bool(
                        gate_by_pair[_pair_name(alone)]["signed_with_the_parsers_moved"]
                    ),
                }
            )
        out[axis] = rows
    return out


def _documents(report: dict[str, Any], rehearsal: dict[str, Any]) -> dict[str, Any]:
    paper_predicted = set(report["documents"]["paper"]["generated_files_holding_a_moved_hash"])
    amendments = report["documents"]["amendments"]
    common_tests = set.intersection(
        *(set(s["focused_tests_failing_after_the_migration"]) for s in rehearsal["scenarios"])
    )
    per_scenario = []
    for scenario in rehearsal["scenarios"]:
        moved = {f["path"]: f for f in scenario["files_moved"]}
        paper_moved = sorted(p for p in moved if p.startswith("paper/"))
        tests = scenario["focused_tests_failing_after_the_migration"]
        per_scenario.append(
            {
                "scenario": scenario["scenario"],
                "paper_files_moved": paper_moved,
                "paper_files_moved_and_not_predicted": sorted(set(paper_moved) - paper_predicted),
                "paper_lines_added": sum(
                    moved[p]["n_lines_not_in_the_other"]["added"] for p in paper_moved
                ),
                "amendment_values_moved": moved.get(amendments["file"], {}).get(
                    "n_values_changed", 0
                ),
                "amendment_values_moved_that_are_not_digests": moved.get(
                    amendments["file"], {}
                ).get("values_changed_other_than_digests", []),
                "tests_to_change_with_the_behaviour": sorted(set(tests) - common_tests),
            }
        )
    return {
        "what": (
            "what the walk did to the paper files and the pending amendments beside what the "
            "consequences manifest predicted, and the tests a signature has to change. The "
            "sentences are hand-written and no copy has them"
        ),
        "paper_files_predicted_to_hold_a_moved_hash": sorted(paper_predicted),
        "amendments_predicted_to_carry_the_fingerprint": amendments[
            "n_carrying_the_tree_s_engine_fingerprint"
        ],
        "n_pending_rows": amendments["n_pending_rows"],
        "tests_failing_after_every_walk": sorted(common_tests),
        "per_scenario": per_scenario,
        "sentences_by_hand": [
            {
                "file": w["file"],
                "words": w["words"],
                "stops_being_true_under": w["stops_being_true_under"],
            }
            for w in report["documents"]["wordings_of_the_tree_s_reading"]
            if w["stops_being_true_under"]
        ],
        "readme_unparseable_column_explained_by_the_token_budget": report["documents"][
            "readme_unparseable_column_equals_the_rows_cut_by_the_token_budget"
        ],
    }


NOT_SHOWN = (
    "one run of the rehearsal, on one machine and one interpreter; every restoration figure "
    "here is that run's",
    "the pairs the rehearsal did not walk have the source round trip and the in-memory readings "
    "only: no step, gate or test was run under them, and the signature gate refuses them",
    "the composition check rests on the one walked pair; that another pair is the union of its "
    "single walks is not shown",
    "the in-memory variant is the parser module alone; callers that import the module were not "
    "rebuilt around it",
    "the texts aimed at the variants were written by the author of this script after reading "
    "the variants; a difference on a text nobody wrote is not excluded",
    "the signing-line probes try the strict-parsing reader only; the closure-matrix reader of "
    "scripts/closure_matrix.py has another line and is not compared here",
    "the files predicted stale and not moved are stale after any signature until their own "
    "targets run; the statute-mutant and named-defect reports take hours and no copy ran them",
    "no model answer was collected or scored, and no withdrawn row was scored",
)


def build() -> dict[str, Any]:
    report = _load(consequences.OUT.relative_to(ROOT).as_posix())
    rehearsal = _load(migration.MANIFEST_REL)
    run = _load(migration.RUN_REL)
    t1_rows = [
        row["raw_text"]
        for path in sorted((ROOT / "results" / "t1_real").glob("*.jsonl"))
        for row in migration._jsonl(path)
    ]
    gate = _gate(rehearsal)
    round_trips = _source_round_trips()
    for row in round_trips["pairs"]:
        row["walked_by_the_rehearsal"] = any(
            row["pair"] == g["pair"] and g["walked_as"] for g in gate
        )
    return {
        "schema_version": 1,
        "decision": DECISION,
        "what_this_is": (
            "the committed prediction (the consequences manifest, D126) and the committed walk "
            "(the rehearsal, D113, D137) of each strict-parsing policy of ISSUES.md issue 25 "
            "read side by side, with the source variants read in memory and the signature gate "
            "tried on a signature that is written nowhere. Neither choice is made"
        ),
        "no_model_call": True,
        "no_test_frozen_item": True,
        "no_parser_changed": True,
        "no_signature_written": True,
        "chooses_no_policy": True,
        "tree_policies": TREE,
        "inputs": _inputs(rehearsal, run),
        "options": _options(report, rehearsal, gate),
        "prediction_against_walk": _prediction_against_walk(report, rehearsal),
        "composition": _composition(rehearsal),
        "restoration": {
            "stages": _stage_restoration(rehearsal),
            "source_round_trips": round_trips,
            "not_walked_on_any_copy": list(rehearsal["not_run_on_any_copy"]),
            "test_files_not_run_on_any_copy": list(rehearsal["test_files_not_run"]),
            "not_restored_by_a_walk_back": list(report["reversal"]["not_restored_by_a_walk_back"]),
        },
        "source_variants": _variant_readings(t1_rows),
        "signature_gate": gate,
        "signing_line_probes": _signing_line_probes(),
        "documents": _documents(report, rehearsal),
        "not_shown": list(NOT_SHOWN),
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


# ---- document -------------------------------------------------------------------------------------


def _c(text: Any) -> str:
    return f"`{text}`"


def _yn(value: Any) -> str:
    return "not walked" if value is None else ("yes" if value else "no")


def _names(values: list[str]) -> str:
    return ", ".join(_c(v) for v in values) if values else "none"


def render_block(report: dict[str, Any]) -> str:
    lines: list[str] = [BEGIN, ""]
    add = lines.append
    add(
        f"Generated by `scripts/strict_json_decision_evidence.py` from "
        f"`{OUT.relative_to(ROOT).as_posix()}`. The first policy of each axis is the tree's. "
        "Nothing here is a choice."
    )
    inp = report["inputs"]
    reh = inp["rehearsal"]
    add("")
    add("### 1. What this rests on")
    add("")
    add(
        f"Rehearsal: {reh['n_scenarios_held']} of {reh['n_scenarios']} scenarios held, in "
        f"{reh['n_invocations']} invocation of commit `{reh['commit_the_run_copied'][:7]}` "
        f"({reh['n_paths_differing_from_that_commit']} paths differing from it, "
        f"{reh['n_stages_taken_from_a_checkpoint']} stages taken from a checkpoint); runs this "
        f"rests on: {reh['n_runs_this_evidence_rests_on']}. Bound files that differ from this "
        f"tree: {_names(reh['bound_files_that_differ_from_the_tree'])}. Problems of the run "
        f"record: {len(reh['run_record_problems'])}. Consequences manifest is what the tree "
        f"produces: {_yn(inp['consequences']['is_what_the_tree_produces'])}. Sign-off record: "
        f"`{inp['signoff_record']['status']}`; signatures in force in `DECISIONS.md`: "
        f"{_names(inp['signoff_record']['signatures_in_force_in_decisions_md'])}."
    )
    add("")
    add("### 2. The options, one row each")
    for axis in AXES:
        add("")
        add(f"`{axis}`:")
        add("")
        add(
            "| Policy | Walked alone | Walked in a pair | T1-Real rows predicted to move | README "
            "rows predicted to change | Withdrawn pilot rows read differently | Files predicted "
            "stale | Files the walk moved | Focused tests failing after the walk | Sentences "
            "that stop being true | Hostile probes the tree reads / of them refused | Walk "
            "restored every byte | Gate refuses a signature of it alone today |"
        )
        add("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for row in report["options"][axis]:
            walked = "the tree" if row["is_the_tree"] else _yn(bool(row["walked_alone_as"]))
            moved = row["n_files_the_walk_moved"]
            tests = row["n_focused_tests_failing_after_the_walk"]
            add(
                f"| `{row['policy']}` | {walked} | {_names(row['walked_in_the_pairs'])} "
                f"| {row['t1_real_rows_predicted_to_move']} "
                f"| {row['readme_rows_predicted_to_change']} "
                f"| {row['withdrawn_pilot_rows_read_differently']} "
                f"| {row['n_files_predicted_stale']} "
                f"| {'not walked' if moved is None else moved} "
                f"| {'not walked' if tests is None else tests} "
                f"| {row['n_sentences_that_stop_being_true']} "
                f"| {row['n_hostile_probes_the_tree_reads']} / "
                f"{row['n_of_them_this_policy_refuses']} "
                f"| {_yn(row['walk_restored_every_byte'])} "
                f"| {_yn(row['gate_refuses_a_signature_of_it_alone_today'])} |"
            )
    add("")
    add("### 3. Prediction against walk")
    add("")
    add(
        "| Scenario | Files predicted stale | Files the walk moved | In both | T1-Real rows "
        "predicted / walked | Summary values predicted / walked | README rows predicted / lines "
        "the walk added | Predicted README rows are the copy's rows |"
    )
    add("|---|---|---|---|---|---|---|---|")
    for row in report["prediction_against_walk"]:
        files, readme = row["files"], row["readme_rows"]
        same = (
            readme["every_predicted_row_is_a_row_the_copy_ended_with"]
            and readme["no_row_the_prediction_replaces_is_left_in_the_copy"]
        )
        add(
            f"| `{row['scenario']}` | {files['n_predicted_stale']} "
            f"| {files['n_moved_by_the_walk']} | {len(files['predicted_and_moved'])} "
            f"| {row['t1_real_rows']['predicted']} / {row['t1_real_rows']['walked']} "
            f"| {row['t1_real_summary_values']['predicted']} / "
            f"{row['t1_real_summary_values']['walked']} "
            f"| {readme['predicted']} / {readme['walked_lines_added']} | {_yn(same)} |"
        )
    seen: dict[str, dict[str, Any]] = {}
    unpredicted: dict[str, dict[str, Any]] = {}
    for row in report["prediction_against_walk"]:
        for item in row["files"]["predicted_and_not_moved"]:
            entry = seen.setdefault(item["path"], {**item, "scenarios": []})
            entry["scenarios"].append(row["scenario"])
            entry["named"] = (
                entry.get("named", False) or item["named_by_the_rehearsal_as_not_rebuilt"]
            )
        for item in row["files"]["moved_and_not_predicted"]:
            unpredicted.setdefault(item["path"], {**item, "scenarios": []})["scenarios"].append(
                row["scenario"]
            )
    n = len(report["prediction_against_walk"])
    add("")
    add("Predicted stale and not moved by a walk (stale after a signature until its target runs):")
    add("")
    add("| File | Written by | Scenarios that left it | Named by the rehearsal as not rebuilt |")
    add("|---|---|---|---|")
    for path, item in sorted(seen.items()):
        add(
            f"| `{path}` | {item['written_by']} | {len(item['scenarios'])} of {n} "
            f"| {_yn(item['named'])} |"
        )
    add("")
    add("Moved by a walk and not in the predicted list:")
    add("")
    add("| File | What it is | Scenarios that moved it |")
    add("|---|---|---|")
    for path, item in sorted(unpredicted.items()):
        add(f"| `{path}` | {item['what']} | {len(item['scenarios'])} of {n} |")
    add("")
    add("### 4. Composition: the walked pair beside its two single walks")
    for row in report["composition"]:
        add("")
        add(
            f"`{row['pair']}` beside {_names(row['single_walks'])}. Files the pair moved and "
            f"neither single walk did: "
            f"{_names(row['files_moved_by_the_pair_and_by_neither_single_walk'])} (left unbuilt "
            f"by the single walks on purpose: "
            f"{_names(row['of_those_left_unbuilt_by_the_single_walks_on_purpose'])}). Files a "
            f"single walk moved and the pair did not: "
            f"{_names(row['files_moved_by_a_single_walk_and_not_by_the_pair'])}. Files both "
            f"moved, described unlike either single walk: "
            f"{_names(row['files_both_moved_whose_description_differs_from_each_single_walk'])}. "
            f"Focused tests failing are the union of the two: "
            f"{_yn(row['focused_tests_failing_are_the_union'])}. Gates failing after the "
            f"migration are the union: "
            f"{_yn(row['gates_failing_after_the_migration_are_the_union'])}."
        )
    rest = report["restoration"]
    add("")
    add("### 5. Restoration")
    add("")
    add(
        "| Stage | Steps failed | Reversal steps failed | Reversal walks the same steps | Every "
        "byte as before | Files left different | Files added or removed | Caches left |"
    )
    add("|---|---|---|---|---|---|---|---|")
    for row in rest["stages"]:
        back = (
            f"{row['n_reversal_steps_failed']} of {row['n_reversal_steps']}"
            if "n_reversal_steps" in row
            else "no reversal"
        )
        same = _yn(row["reversal_walks_the_same_steps"]) if "n_reversal_steps" in row else "n/a"
        extra = len(row.get("files_added", [])) + len(row.get("files_removed", []))
        add(
            f"| `{row['stage']}` | {row['n_steps_failed']} of {row['n_steps']} | {back} | {same} "
            f"| {_yn(row['every_byte_as_before'])} | {len(row['files_left_different'])} "
            f"| {extra} | {len(row['caches_left'])} |"
        )
    trips = rest["source_round_trips"]
    add("")
    add(
        "Source variants on a temporary copy of the two parser files (no step walked, the tree "
        "not written):"
    )
    add("")
    add("| Pair | Walked by the rehearsal | Source recognised as the pair | As committed after |")
    add("|---|---|---|---|")
    for row in trips["pairs"]:
        add(
            f"| `{row['pair']}` | {_yn(row['walked_by_the_rehearsal'])} "
            f"| {_yn(row['source_recognised_as_the_pair'])} "
            f"| {_yn(row['parser_files_as_committed_after_writing_the_tree_s_back'])} |"
        )
    add("")
    add(
        f"Routes from a pair to a pair: {trips['n_routes_between_pairs_tried']} tried; routes "
        f"whose bytes depend on where they began: "
        f"{len(trips['routes_whose_bytes_depend_on_the_start'])}."
    )
    add("")
    add("Not restored by a walk back, whatever is done:")
    add("")
    for item in rest["not_restored_by_a_walk_back"]:
        add(f"- {item}")
    add("")
    add("Run on no copy:")
    add("")
    for item in rest["not_walked_on_any_copy"]:
        add(f"- {item}")
    add(f"- test files: {_names(rest['test_files_not_run_on_any_copy'])}")
    variants = report["source_variants"]
    add("")
    add("### 6. Source variants read hostile text, in memory")
    add("")
    add(
        f"{variants['n_comparisons']} comparisons, "
        f"{variants['n_comparisons_with_a_difference']} with a difference."
    )
    add("")
    add(
        "| Axis | Policy | Compared by the rehearsal in a copy | Texts | Number | Read differently "
        "by the variant and the policy |"
    )
    add("|---|---|---|---|---|---|")
    for row in variants["comparisons"]:
        add(
            f"| `{row['axis']}` | `{row['policy']}` "
            f"| {'the tree' if row['is_the_tree'] else _yn(row['compared_by_the_rehearsal_in_a_copy'])} "
            f"| {row['texts']} | {row['n_texts']} "
            f"| {row['n_read_differently_by_the_variant_and_the_policy']} |"
        )
    for axis in AXES:
        add("")
        add(f"Texts aimed at the variants of `{axis}`, as each variant reads them:")
        add("")
        add("| Probe | What it is | " + " | ".join(_c(p) for p in POLICIES[axis]) + " |")
        add("|---|---|" + "---|" * len(POLICIES[axis]))
        for probe in variants["texts_aimed_at_the_variants"][axis]:
            readings = probe["read_as_by_the_source_variant"]
            add(
                f"| `{probe['id']}` | {probe['what']} | "
                + " | ".join(readings[p] for p in POLICIES[axis])
                + " |"
            )
    add("")
    add("### 7. The signature gate, tried on a signature that is written nowhere")
    add("")
    add(
        "| Pair | Walked as | Signed, parsers moved | Signed, parsers as they are | Signed, "
        "moved, then withdrawn | Record and parsers moved, no signing line |"
    )
    add("|---|---|---|---|---|---|")

    def verdict(problems: list[str]) -> str:
        return "holds" if not problems else "refused: " + "; ".join(problems)

    for row in report["signature_gate"]:
        walked = (
            "the tree"
            if row["is_the_tree"]
            else (_c(row["walked_as"]) if row["walked_as"] else "not walked")
        )
        add(
            f"| `{row['pair']}` | {walked} | {verdict(row['signed_with_the_parsers_moved'])} "
            f"| {verdict(row['signed_with_the_parsers_as_they_are'])} "
            f"| {verdict(row['signed_with_the_parsers_moved_then_withdrawn'])} "
            f"| {verdict(row['record_and_parsers_moved_with_no_signing_line'])} |"
        )
    add("")
    add("Signing lines written to mislead the reader (in memory; the entry does not exist):")
    add("")
    add("| Probe | What it is | Reading | Withdrawn |")
    add("|---|---|---|---|")
    for probe in report["signing_line_probes"]:
        add(
            f"| `{probe['id']}` | {probe['what']} | {probe['reading']} "
            f"| {_yn(probe['withdrawn'])} |"
        )
    docs = report["documents"]
    add("")
    add("### 8. Paper, amendments, tests and sentences")
    add("")
    add(
        f"Predicted: paper files holding a moved hash "
        f"{_names(docs['paper_files_predicted_to_hold_a_moved_hash'])}; amendments carrying the "
        f"fingerprint {docs['amendments_predicted_to_carry_the_fingerprint']}; pending rows "
        f"{docs['n_pending_rows']}. Tests failing after every walk: "
        f"{_names(docs['tests_failing_after_every_walk'])}."
    )
    add("")
    add(
        "| Scenario | Paper files moved | Of them not predicted | Paper lines added | Amendment "
        "values moved | Of them not digests | Tests to change with the behaviour |"
    )
    add("|---|---|---|---|---|---|---|")
    for row in docs["per_scenario"]:
        add(
            f"| `{row['scenario']}` | {len(row['paper_files_moved'])} "
            f"| {_names(row['paper_files_moved_and_not_predicted'])} "
            f"| {row['paper_lines_added']} | {row['amendment_values_moved']} "
            f"| {len(row['amendment_values_moved_that_are_not_digests'])} "
            f"| {len(row['tests_to_change_with_the_behaviour'])} |"
        )
    add("")
    add("Sentences a signature changes by hand (no copy has them):")
    add("")
    add("| File | Words | Stops being true under |")
    add("|---|---|---|")
    for row in docs["sentences_by_hand"]:
        add(f"| `{row['file']}` | `{row['words']}` | {_names(row['stops_being_true_under'])} |")
    add("")
    add("### 9. Not shown")
    add("")
    for item in report["not_shown"]:
        add(f"- {item}")
    add("")
    add(END)
    return "\n".join(lines)


def doc_with_block(doc_text: str, block: str) -> str:
    start, end = doc_text.index(BEGIN), doc_text.index(END) + len(END)
    return doc_text[:start] + block + doc_text[end:]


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
        print("stale; run `make strict-json-evidence`: " + ", ".join(stale))
        return 1
    print("strict-parsing decision evidence is what the tree produces")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
