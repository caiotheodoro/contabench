"""What each strict-parsing policy does to committed rows, documents and hashes (DECISIONS.md D126).

Offline; calls no model, builds no `test_frozen` item, changes no parser and walks no migration.
`--write` writes `data/manifests/strict_json_policy_consequences.json` and the generated block of
`docs/STRICT_JSON_POLICY_CONSEQUENCES.md`; without it both are compared byte for byte and nothing
is written (`tests/test_strict_json_policy_consequences.py`).

`docs/STRICT_JSON_OPERATOR_PACKET.md` (D096) says how many rows and summary values each policy
of the two open choices of `ISSUES.md` issue 25 moves. This script reads the same committed
files one level down and decides neither choice:

- **Rows.** Each T1-Real row a stricter envelope stops reading: what the tree read in it, how
  far that agreed with the ruling, and what the text after the object says.
- **Interaction.** Where the two choices meet: the callers of the shared loader, the written
  form of every value in every collected answer, the answers to the arms that came in an
  envelope T1-Real reads and the arms refuse, and the twelve pairs of policies.
- **Reversal.** The stored fields of the rows set under a policy and set back, in memory; the
  files that hold a hash a parser change moves; what a walk back does not restore.
- **Documents.** The README rows that would change, the sentences that word the tree's
  reading, the paper values and the pending amendments that follow the engine fingerprint.
- **Probes.** Hostile answers read by the tree's two parsers under every policy, with the ones
  every policy reads although the prompt does not ask for them.

The policies are those of `scripts/strict_json_decision_packages.py`, imported and not copied:
a policy other than the tree's is the tree's reading with a refusal on top. The withdrawn pilot
rows are read for how they are written only; none is scored.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / "src", ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import strict_json_decision_packages as packages  # noqa: E402

from contabench.audit.provenance import engine_fingerprint_full  # noqa: E402
from contabench.eval import t1_real  # noqa: E402
from contabench.eval.loss import parse_component_amount  # noqa: E402
from contabench.validators.rfb_diff_fuzz import ENGINE_FILES  # noqa: E402

OUT = ROOT / "data" / "manifests" / "strict_json_policy_consequences.json"
DOC = ROOT / "docs" / "STRICT_JSON_POLICY_CONSEQUENCES.md"
BEGIN = "<!-- BEGIN GENERATED: strict-json-consequences -->"
END = "<!-- END GENERATED: strict-json-consequences -->"
DECISION = "DECISIONS.md D126"
PACKAGES = ROOT / "data" / "manifests" / "strict_json_decision_packages.json"

AMOUNT_POLICIES = tuple(packages.AMOUNT_POLICIES)
T1_POLICIES = tuple(packages.T1_POLICIES)
AMOUNT_TREE, T1_TREE = packages.AMOUNT_TREE, packages.T1_TREE
LEVELS = dict(t1_real.LEVELS)  # name -> number of digits

AMOUNT_FILES = ("src/contabench/harness/api_runner.py", "src/contabench/harness/strict_json.py")
ENVELOPE_FILE = "src/contabench/eval/t1_real.py"
PARSER_FILES = (*AMOUNT_FILES, ENVELOPE_FILE)

_NCM_IN_PROSE = re.compile(r"(?<![0-9.])(?:[0-9]{4}\.[0-9]{2}\.[0-9]{2}|[0-9]{8})(?![0-9.])")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dump_rows(rows: list[dict[str, Any]]) -> str:
    """One row a line, as `eval/t1_real.py::run` writes them."""
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def _committed_packages() -> dict[str, Any]:
    return json.loads(PACKAGES.read_text(encoding="utf-8"))


# ---- rows ---------------------------------------------------------------------------------------


def _agreement_digits(code: str | None, gold: str) -> int:
    """The longest registered prefix of the ruling's code the answer's code shares; 0 for none."""
    return max((w for w in LEVELS.values() if code and code[:w] == gold[:w]), default=0)


def _other_codes_after(raw_text: str, code: str | None) -> list[str]:
    """Eight-digit codes written after the last `}` that are not the object's code."""
    end = raw_text.rfind("}")
    found = {m.replace(".", "") for m in _NCM_IN_PROSE.findall(raw_text[end + 1 :])}
    return sorted(found - {code})


def _t1_runs() -> list[dict[str, Any]]:
    out = []
    for summary_path in sorted(packages.T1_REAL_DIR.glob("*_summary.json")):
        meta = json.loads(summary_path.read_text("utf-8"))
        raw = summary_path.with_name(summary_path.name.removesuffix("_summary.json") + ".jsonl")
        rows = packages._jsonl(raw)
        items = {
            it["sha256"]: it
            for it in t1_real.sample_items(meta["split"], meta["n_per_stratum"], seed=meta["seed"])
        }
        out.append(
            {"meta": meta, "raw": raw, "summary": summary_path, "rows": rows, "items": items}
        )
    return out


def _row_level(runs: list[dict[str, Any]], committed: dict[str, Any]) -> dict[str, Any]:
    by_model = {run["model_id"]: run for run in committed["t1_real_envelope"]["runs"]}
    out_runs = []
    for run in runs:
        meta, rows, items = run["meta"], run["rows"], run["items"]
        listed, per_policy = [], {}
        readings = {p: [packages.read_ncm(row["raw_text"], p) for row in rows] for p in T1_POLICIES}
        for i, row in enumerate(rows):
            stored = (row["predicted_ncm_8"], row["abstained"])
            if stored != readings[T1_TREE][i]:
                raise SystemExit(f"{run['raw'].name}: a stored row is not the tree's reading")
            moves = [p for p in T1_POLICIES if readings[p][i] != stored]
            if not moves:
                continue
            item = items[row["sha256"]]
            listed.append(
                {
                    "ruling_id": row["ruling_id"],
                    "stratum": item["contamination_tag"],
                    "envelope": packages.envelope(row["raw_text"]),
                    "finish_reason": row["finish_reason"],
                    "code_read_by_the_tree": stored[0],
                    "code_of_the_ruling": item["ncm_8"],
                    "digits_agreeing_as_read_by_the_tree": _agreement_digits(
                        stored[0], item["ncm_8"]
                    ),
                    "other_codes_named_after_the_object": _other_codes_after(
                        row["raw_text"], stored[0]
                    ),
                    "moves_under": moves,
                }
            )
        read_by_tree = [i for i, row in enumerate(rows) if row["predicted_ncm_8"] is not None]
        for policy in T1_POLICIES:
            moved = [i for i, row in enumerate(rows) if readings[policy][i] != readings[T1_TREE][i]]
            kinds = Counter(
                "code_to_unparsed"
                if readings[policy][i] == (None, False) and readings[T1_TREE][i][0] is not None
                else "other"
                for i in moved
            )
            depth = {
                i: _agreement_digits(rows[i]["predicted_ncm_8"], items[rows[i]["sha256"]]["ncm_8"])
                for i in read_by_tree
            }
            kept = [i for i in read_by_tree if i not in set(moved)]
            lost = {name: sum(depth[i] >= w for i in moved) for name, w in LEVELS.items()}
            kept_hits = {name: sum(depth[i] >= w for i in kept) for name, w in LEVELS.items()}
            # The hits a policy drops must be the fall of the packet's means, to four places.
            strata = by_model[meta["model_id"]]["policies"][policy]["strata"]["all"]
            for name in LEVELS:
                if round(kept_hits[name] / len(rows), 4) != strata[name]["mean"]:
                    raise SystemExit(f"{meta['model_id']}/{policy}/{name}: not the packet's mean")
            if strata["n_unparseable"] != len(rows) - len(kept):
                raise SystemExit(f"{meta['model_id']}/{policy}: not the packet's unparsed count")
            per_policy[policy] = {
                "n_rows_moved": len(moved),
                "moves_by_kind": dict(sorted(kinds.items())),
                "n_rows_moved_by_stratum": dict(
                    sorted(
                        Counter(
                            items[rows[i]["sha256"]]["contamination_tag"] for i in moved
                        ).items()
                    )
                ),
                "n_clusters_with_a_moved_row": len(
                    {t1_real.cluster_of(items[rows[i]["sha256"]]) for i in moved}
                ),
                "n_moved_rows_agreeing_at_no_level": sum(depth[i] == 0 for i in moved),
                "agreements_lost_by_level": lost,
                "n_rows_still_read": len(kept),
                "agreements_kept_by_level": kept_hits,
                "n_moved_rows_naming_another_code_after_the_object": sum(
                    bool(_other_codes_after(rows[i]["raw_text"], rows[i]["predicted_ncm_8"]))
                    for i in moved
                ),
                "n_unparseable": len(rows) - len(kept),
                "n_cut_by_token_budget": sum(r["finish_reason"] == "length" for r in rows),
            }
        out_runs.append(
            {
                "model_id": meta["model_id"],
                "rows": str(run["raw"].relative_to(ROOT)),
                "n_rows": len(rows),
                "n_rows_the_tree_reads_a_code_in": len(read_by_tree),
                "per_policy": per_policy,
                "rows_that_move_under_some_policy": sorted(listed, key=lambda r: r["ruling_id"]),
            }
        )
    return {
        "what": (
            "each committed T1-Real row whose stored reading a policy would change, with the "
            "agreement the tree's reading has with the ruling; counts, never a new summary"
        ),
        "levels": LEVELS,
        "runs": out_runs,
    }


# ---- interaction --------------------------------------------------------------------------------

CALLEES = (
    "strict_json.loads",
    "strict_json.amount",
    "parse_strict_json_prediction",
    "parse_ncm",
    "parse_component_amount",
)


def _call_sites() -> dict[str, list[str]]:
    """`file::function` of every call of a reader under `src/contabench`, by reader."""
    sites: dict[str, set[str]] = {name: set() for name in CALLEES}
    for path in sorted((ROOT / "src" / "contabench").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        rel = path.relative_to(ROOT).as_posix()

        def visit(node: ast.AST, scope: str, rel: str = rel) -> None:
            for child in ast.iter_child_nodes(node):
                inner = scope
                if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                    inner = f"{scope}.{child.name}" if scope else child.name
                if isinstance(child, ast.Call):
                    name = ast.unparse(child.func)
                    name = name.removeprefix("t1_real.")
                    if name in sites:
                        sites[name].add(f"{rel}::{scope or '<module>'}")
                visit(child, inner)

        visit(tree, "")
    return {name: sorted(found) for name, found in sites.items()}


def _forms(value: Any, path: str = "") -> Iterator[tuple[str, str]]:
    """(place, written form) of every scalar of an object loaded with numbers kept as text."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from _forms(inner, f"{path}/{key}")
    elif isinstance(value, list):
        for inner in value:
            yield from _forms(inner, f"{path}/[]")
    elif isinstance(value, packages._Number):
        yield path, ("number_exponent" if "e" in value.lower() else "number_plain")
    elif isinstance(value, bool):
        yield path, "boolean"
    elif value is None:
        yield path, "null"
    else:
        yield path, "string"


def _place(path: str) -> str:
    if path.startswith("/fields/"):
        return "/fields/*_brl" if path.endswith("_brl") else "/fields/(other)"
    return path


def _load_as_written(text: str) -> Any:
    return json.loads(text, parse_float=packages._Number, parse_int=packages._Number)


def _written_forms(runs: list[dict[str, Any]]) -> dict[str, Any]:
    pilot: Counter[tuple[str, str]] = Counter()
    unparsed_envelopes: Counter[str] = Counter()
    refused_amount_forms: Counter[str] = Counter()
    n_pilot = 0
    for path in packages._pilot_files():
        for row in packages._jsonl(path):
            n_pilot += 1
            text = row["raw_text"]
            if packages._tree_prediction(text).parsed_ok:
                for place, form in _forms(_load_as_written(packages._fence_candidate(text))):
                    pilot[(_place(place), form)] += 1
                continue
            shape = packages.envelope(text)
            unparsed_envelopes[shape] += 1
            if shape == "no_braces":
                continue
            # The object T1-Real's reader would take from the same text: its amount's form only.
            span = re.search(r"\{.*\}", text, re.S)
            try:
                obj = _load_as_written(span.group(0)) if span else None
            except ValueError:
                obj = None
            form = "not_an_object_with_an_amount"
            if isinstance(obj, dict) and "primary_tax_brl" in obj:
                form = dict(_forms(obj)).get("/primary_tax_brl", "other")
            refused_amount_forms[form] += 1
    t1: Counter[tuple[str, str]] = Counter()
    n_t1 = n_t1_with_amount_key = 0
    for run in runs:
        for row in run["rows"]:
            n_t1 += 1
            span = re.search(r"\{.*\}", row["raw_text"], re.S)
            if span is None:
                continue
            try:
                obj = _load_as_written(span.group(0))
            except ValueError:
                continue
            n_t1_with_amount_key += isinstance(obj, dict) and "primary_tax_brl" in obj
            for place, form in _forms(obj):
                t1[(place, form)] += 1

    def table(counter: Counter[tuple[str, str]]) -> list[dict[str, Any]]:
        return [{"place": p, "form": f, "n": n} for (p, f), n in sorted(counter.items())]

    return {
        "what": (
            "how every value is written in every collected answer the tree parses: the "
            "withdrawn pilot rows and the committed T1-Real rows. Written forms only; no row "
            "is scored"
        ),
        "pilot": {
            "n_rows": n_pilot,
            "values_by_place_and_form": table(pilot),
            "n_values_written_with_an_exponent": sum(
                n for (_, f), n in pilot.items() if f == "number_exponent"
            ),
            "n_component_amounts_written_as_a_number": sum(
                n for (p, f), n in pilot.items() if p == "/fields/*_brl" and f.startswith("number")
            ),
            "rows_unparsed_by_the_tree_by_envelope": dict(sorted(unparsed_envelopes.items())),
            "n_unparsed_in_an_envelope_t1_real_reads": sum(
                n for shape, n in unparsed_envelopes.items() if shape != "no_braces"
            ),
            "amount_form_inside_those": dict(sorted(refused_amount_forms.items())),
        },
        "t1_real": {
            "n_rows": n_t1,
            "values_by_place_and_form": table(t1),
            "n_values_written_with_an_exponent": sum(
                n for (_, f), n in t1.items() if f == "number_exponent"
            ),
            "n_rows_with_a_primary_tax_brl_key": n_t1_with_amount_key,
        },
    }


def _pairs(committed: dict[str, Any], readme: dict[str, Any], holders: dict[str, Any]) -> list:
    amount, t1 = committed["amount_type"], committed["t1_real_envelope"]
    out = []
    for a in AMOUNT_POLICIES:
        for b in T1_POLICIES:
            files = ([] if a == AMOUNT_TREE else ["one of " + " or ".join(AMOUNT_FILES)]) + (
                [] if b == T1_TREE else [ENVELOPE_FILE]
            )
            moved = t1["totals"]["per_policy"][b]
            roots = set()
            if a != AMOUNT_TREE or b != T1_TREE:
                roots.add("engine_fingerprint")
            if a != AMOUNT_TREE:
                roots.add("amount_parser_file")
            if b != T1_TREE:
                roots.add("envelope_parser_file")
            if moved["n_rows_whose_stored_reading_moves"]:
                roots |= {"t1_real_rows", "t1_real_summaries", "readme"}
            out.append(
                {
                    "amount_type": a,
                    "t1_real_envelope": b,
                    "is_the_tree": a == AMOUNT_TREE and b == T1_TREE,
                    "parser_files_edited": files,
                    "engine_fingerprint_moves": bool(files),
                    "rfb_receipt_fingerprint_moves": False,
                    "t1_real_rows_whose_stored_reading_moves": moved[
                        "n_rows_whose_stored_reading_moves"
                    ],
                    "t1_real_summary_values_changed": moved["n_summary_values_changed"],
                    "readme_rows_changed": readme["per_policy"][b]["n_rows_changed"],
                    "pilot_rows_read_differently": amount["collected_answers"][
                        "rows_read_differently_from_the_tree"
                    ][a],
                    "files_holding_a_hash_that_moves": sorted(
                        name
                        for name, block in holders["files"].items()
                        if roots & set(block["follows"])
                    ),
                }
            )
    return out


# ---- reversal -----------------------------------------------------------------------------------

# Files that may hold a hash of a file a migration moves. Named places only, so an untracked
# cache elsewhere cannot change the answer.
SCAN_GLOBS = (
    "*.md",
    "*.json",
    "data/manifests/*.json",
    "data/paper/*.json",
    "data/closure/*.json",
    "docs/*.md",
    "docs/*.json",
    "paper/*.tex",
    "paper/generated/*.tex",
    "results/*.json",
    "results/*/*.json",
)
# What writes each file found. A file found and not listed here fails the build: a new place
# a hash is kept is a new step of the migration and of its reversal.
WRITTEN_BY = {
    "data/manifests/gold_hashes.json": "make manifests",
    "data/manifests/replay_receipt.json": "make manifests",
    "data/manifests/pilot_pending_amendments.json": "scripts/recollection.py amend, per decision",
    "data/manifests/recollection_plan.json": "make recollection-plan",
    "data/manifests/recollection_inventory.json": "make recollection-inventory",
    "data/manifests/statute_mutants_report.json": "make statute-mutants (over an hour)",
    "data/manifests/statute_mutants_freshness.json": "make statute-mutants-freshness",
    "data/manifests/statute_control_reproducibility.json": "make statute-control-evidence",
    "data/manifests/statute_mutants_report_origin.json": (
        "written by hand when a report is imported from another session's run (D105); "
        "a full run deletes it"
    ),
    "data/manifests/regeneration_only_exercise.json": "make regeneration-only-exercise (about ten minutes)",
    "data/manifests/statute_report_adoption.json": "make statute-report-adoption",
    "data/manifests/statute_mutant_rerun_readiness.json": "make statute-mutant-rerun-readiness",
    "data/manifests/statute_freshness_endgame.json": "make statute-freshness-endgame",
    "data/manifests/operator_evidence_endgame.json": "make operator-evidence-endgame",
    "data/manifests/operator_evidence_reversal_atlas.json": "make operator-evidence-reversal-atlas",
    "data/manifests/owner_operator_prerequisites.json": "make owner-operator-prerequisites",
    "data/manifests/reproducibility_boundary.json": (
        "PYTHONPATH=src .venv/bin/python scripts/reproducibility_boundary.py --write"
    ),
    "docs/REPRODUCIBILITY_BOUNDARY.md": (
        "PYTHONPATH=src .venv/bin/python scripts/reproducibility_boundary.py --write"
    ),
    "data/manifests/operator_execution_runbook.json": "make operator-execution-runbook",
    "docs/OPERATOR_EXECUTION_RUNBOOK.md": "make operator-execution-runbook",
    "data/manifests/evidence_completion_matrix.json": "make evidence-completion-matrix",
    "docs/EVIDENCE_COMPLETION_MATRIX.md": "make evidence-completion-matrix",
    "data/manifests/operator_evidence_execution_matrix.json": "make operator-evidence-execution-matrix",
    "docs/OPERATOR_EVIDENCE_EXECUTION_MATRIX.md": "make operator-evidence-execution-matrix",
    "data/manifests/evidence_provenance.json": "make evidence-provenance",
    "docs/EVIDENCE_PROVENANCE.md": "make evidence-provenance",
    "data/manifests/statute_report_adoption_history.json": (
        "make statute-report-adoption; it names the trees of past runs"
    ),
    "data/manifests/strict_json_rehearsal_dry_run.json": "make strict-json-rehearsal-dry-run",
    "data/manifests/strict_json_migration_rehearsal.json": "make strict-json-rehearsal (one long process)",
    "data/manifests/strict_json_migration_rehearsal_run.json": "make strict-json-rehearsal (one long process)",
    "data/manifests/strict_json_decision_packages.json": "make strict-json-packages",
    "data/manifests/claims_gate_mutation.json": "make claims-mutation",
    "data/manifests/ci_receipt.json": "a record of hosted runs; not rebuilt, it names past trees",
    "paper/generated/tab-provenance.tex": "make paper-infra",
    "data/manifests/decision_scope.json": (
        "make decision-scope; it names the trees of past entries and follows the fingerprint "
        "when an entry is next written on the line"
    ),
    "docs/DECISION_SCOPE.md": (
        "make decision-scope; it names the trees of past entries and follows the fingerprint "
        "when an entry is next written on the line"
    ),
}


def _scan_files() -> list[Path]:
    own = {OUT, DOC}
    found = {p for pattern in SCAN_GLOBS for p in ROOT.glob(pattern) if p.is_file()}
    return sorted(found - own)


def _hash_holders() -> dict[str, Any]:
    fingerprint = engine_fingerprint_full()
    roots: dict[str, list[str]] = {
        "engine_fingerprint": [fingerprint["sha256"], fingerprint["sha256"][:12]],
        "amount_parser_file": [fingerprint["files"][rel] for rel in AMOUNT_FILES],
        "envelope_parser_file": [fingerprint["files"][ENVELOPE_FILE]],
        "t1_real_rows": [_sha(p) for p in sorted(packages.T1_REAL_DIR.glob("*.jsonl"))],
        "t1_real_summaries": [_sha(p) for p in sorted(packages.T1_REAL_DIR.glob("*_summary.json"))],
        "readme": [_sha(ROOT / "README.md")],
    }
    texts = {}
    for path in _scan_files():
        try:
            texts[path.relative_to(ROOT).as_posix()] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
    files: dict[str, dict[str, Any]] = {}
    needles = {root: list(values) for root, values in roots.items()}
    level = 1
    while True:
        new: dict[str, set[str]] = {}
        for name, text in texts.items():
            if name in files:
                continue
            hit = {root for root, values in needles.items() if any(v in text for v in values)}
            if hit:
                new[name] = hit
        if not new:
            break
        for name, hit in sorted(new.items()):
            files[name] = {
                "follows": sorted(hit),
                "through": "the hash itself" if level == 1 else "the hash of a file that holds it",
                "level": level,
                "written_by": WRITTEN_BY.get(name),
            }
        # A file that holds a moved hash moves too; whatever holds its hash follows the same roots.
        needles = {}
        for name, hit in new.items():
            digest = hashlib.sha256(texts[name].encode("utf-8")).hexdigest()
            for root in hit:
                needles.setdefault(root, []).extend([digest, digest[:12]])
        level += 1
    unknown = sorted(name for name, block in files.items() if block["written_by"] is None)
    if unknown:
        raise SystemExit(f"a file holds a moved hash and WRITTEN_BY does not name it: {unknown}")
    return {
        "what": (
            "committed files that hold the engine fingerprint or the SHA-256 (whole, or its "
            "first twelve characters) of a parser file, a T1-Real file or the README, and the "
            "files that hold the hash of one of those. Each goes stale when its root moves and "
            "is current again only when the root's bytes are"
        ),
        "places_searched": list(SCAN_GLOBS),
        "roots": sorted(roots),
        "files": dict(sorted(files.items())),
    }


def _round_trip(runs: list[dict[str, Any]]) -> dict[str, Any]:
    out = {}
    for policy in T1_POLICIES:
        files = []
        for run in runs:
            committed = run["raw"].read_text(encoding="utf-8")
            rows = run["rows"]
            forward = []
            for row in rows:
                code, abstained = packages.read_ncm(row["raw_text"], policy)
                forward.append({**row, "predicted_ncm_8": code, "abstained": abstained})
            back = []
            for row in forward:
                code, abstained = t1_real.parse_ncm(row["raw_text"])
                back.append({**row, "predicted_ncm_8": code, "abstained": abstained})
            files.append(
                {
                    "rows": str(run["raw"].relative_to(ROOT)),
                    "committed_bytes_are_the_writer_s": _dump_rows(rows) == committed,
                    "bytes_differ_after_the_policy": _dump_rows(forward) != committed,
                    "bytes_restored_by_the_tree_s_reading": _dump_rows(back) == committed,
                    # A parser moved without its rows, in either direction: what replay refuses.
                    "n_rows_replay_refuses_if_only_the_parser_moves": sum(
                        (f["predicted_ncm_8"], f["abstained"])
                        != (r["predicted_ncm_8"], r["abstained"])
                        for f, r in zip(forward, rows, strict=True)
                    ),
                    "n_rows_without_their_text": sum(
                        not isinstance(r.get("raw_text"), str) for r in rows
                    ),
                }
            )
        out[policy] = files
    return out


def _signing_state() -> dict[str, Any]:
    record = json.loads(
        (ROOT / "data" / "manifests" / "strict_json_signoff.json").read_text(encoding="utf-8")
    )
    return {
        "signoff_record_status": record["status"],
        "choices_recorded": record["choices"],
    }


NOT_RESTORED = (
    "DECISIONS.md: entries are never deleted, so a change that is signed and taken back leaves "
    "three entries (the signature, its withdrawal, the signature that walks back)",
    "data/manifests/strict_json_signoff.json: after a walk back it names the later entry and "
    "date, not the unsigned record it is today",
    "the history: the README table and the summaries under the other policy stay in the "
    "commits between, and a hosted run of each is recorded in data/manifests/ci_receipt.json",
    "a cache or clone made in between: eval/t1_real.py::run refuses a stored row that is not "
    "the tree's reading of its text, so rows written under one reader are not resumed under "
    "the other without setting their stored fields again",
    "data/manifests/statute_mutants_report.json: it holds the hash of each parser file; a "
    "report made in between is of the other parser and is stale after the walk back",
)


def _reversal(runs: list[dict[str, Any]], holders: dict[str, Any]) -> dict[str, Any]:
    return {
        "what": (
            "what a walk back restores and does not, as far as committed files show without "
            "walking it. The stored fields of the rows are set under each policy and set back "
            "in memory; no file is written. This is not the rehearsal of DECISIONS.md D113"
        ),
        "stored_fields_round_trip": _round_trip(runs),
        "hash_holders": holders,
        "signing_state": _signing_state(),
        "not_restored_by_a_walk_back": list(NOT_RESTORED),
    }


# ---- documents ----------------------------------------------------------------------------------


def _readme_row(model_id: str, split: str, stratum: str, block: dict[str, Any]) -> str:
    """One README T1-Real row, in the cells `tests/test_claims.py` compares."""
    cells = [
        f"`{model_id}`",
        f"`{split}`",
        f"`{stratum}`",
        f"`{block['n_items']}`",
        f"`{block['n_unparseable']}`",
    ]
    for level in LEVELS:
        cell = block[level]
        cells.append(f"`{cell['mean']:.4f}` [{cell['ci_low']:.2f}, {cell['ci_high']:.2f}]")
    return "| " + " | ".join(cells) + " |"


def _readme(committed: dict[str, Any]) -> dict[str, Any]:
    lines = (ROOT / "README.md").read_text(encoding="utf-8").split("\n")
    per_policy = {}
    for policy in T1_POLICIES:
        changed = []
        for run in committed["t1_real_envelope"]["runs"]:
            for stratum, block in run["policies"][policy]["strata"].items():
                becomes = _readme_row(run["model_id"], run["split"], stratum, block)
                tree_block = run["policies"][T1_TREE]["strata"][stratum]
                was = _readme_row(run["model_id"], run["split"], stratum, tree_block)
                if was not in lines:
                    raise SystemExit(f"README has no T1-Real row {run['model_id']}/{stratum}")
                if becomes != was:
                    n_cells = sum(
                        x != y for x, y in zip(was.split(" | "), becomes.split(" | "), strict=True)
                    )
                    changed.append(
                        {
                            "model_id": run["model_id"],
                            "stratum": stratum,
                            "n_cells_changed": n_cells,
                            "was": was,
                            "becomes": becomes,
                        }
                    )
        per_policy[policy] = {
            "n_rows_changed": len(changed),
            "n_cells_changed": sum(row["n_cells_changed"] for row in changed),
            "rows_changed": changed,
        }
    return {
        "what": (
            "the rows of the README T1-Real table as each envelope policy's summary would "
            "print them, beside the committed rows. Not in the README; not a result"
        ),
        "per_policy": per_policy,
    }


# (file, words that state the tree's reading, policies under which they stop being true).
WORDINGS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("CONTRACTS.md", "or a finite JSON number", ("number_plain", "string_only")),
    (
        "CONTRACTS.md",
        "from the first `{` to the last `}` of the text, with prose around it",
        ("object_first_then_text", "one_object_bare_or_fenced", "one_bare_object"),
    ),
    (
        "CONTRACTS.md",
        "still takes an object with prose around it",
        ("one_object_bare_or_fenced", "one_bare_object"),
    ),
    (
        "ISSUES.md",
        "the object is taken from inside surrounding prose",
        ("object_first_then_text", "one_object_bare_or_fenced", "one_bare_object"),
    ),
    (
        "src/contabench/harness/strict_json.py",
        "a plain decimal string or a finite JSON number",
        ("number_plain", "string_only"),
    ),
    (
        "src/contabench/harness/api_runner.py",
        "an amount that is not a plain decimal string or a",
        ("number_plain", "string_only"),
    ),
    (
        "src/contabench/eval/t1_real.py",
        "prose around it is passed over",
        ("object_first_then_text", "one_object_bare_or_fenced", "one_bare_object"),
    ),
    (
        "README.md",
        "hit the 32,000-token budget on 37 of 120 T1-Real rulings",
        (),
    ),
)


def _documents(committed: dict[str, Any], row_level: dict[str, Any], holders: dict) -> dict:
    wordings = []
    for rel, words, false_under in WORDINGS:
        text = (ROOT / rel).read_text(encoding="utf-8")
        if words not in text:
            raise SystemExit(f"{rel} no longer says {words!r}; update WORDINGS with the text")
        wordings.append({"file": rel, "words": words, "stops_being_true_under": list(false_under)})
    unparsed_is_cut = {}
    for policy in T1_POLICIES:
        unparsed_is_cut[policy] = all(
            run["per_policy"][policy]["n_unparseable"]
            == run["per_policy"][policy]["n_cut_by_token_budget"]
            for run in row_level["runs"]
        )
    spec = json.loads((ROOT / "data" / "paper" / "paper_values.json").read_text("utf-8"))
    paper_values = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            artifact = node.get("artifact")
            if isinstance(artifact, str) and (
                artifact in holders["files"] or artifact.startswith("results/t1_real/")
            ):
                paper_values.append({"artifact": artifact, "pointer": node.get("pointer")})
            for inner in node.values():
                walk(inner)
        elif isinstance(node, list):
            for inner in node:
                walk(inner)

    walk(spec)
    amendments = json.loads(
        (ROOT / "data" / "manifests" / "pilot_pending_amendments.json").read_text("utf-8")
    )
    fingerprint = engine_fingerprint_full()["sha256"]
    return {
        "readme": _readme(committed),
        "readme_unparseable_column_equals_the_rows_cut_by_the_token_budget": unparsed_is_cut,
        "wordings_of_the_tree_s_reading": wordings,
        "paper": {
            "what": (
                "values of data/paper/paper_values.json read from a T1-Real file or from a "
                "file that holds a moved hash, and the generated paper files that hold one"
            ),
            "values": sorted(paper_values, key=lambda v: (v["artifact"], str(v["pointer"]))),
            "n_values_read_from_a_t1_real_file": sum(
                v["artifact"].startswith("results/t1_real/") for v in paper_values
            ),
            "n_values_whose_pointer_is_the_engine_fingerprint": sum(
                "engine" in str(v["pointer"]) for v in paper_values
            ),
            "generated_files_holding_a_moved_hash": sorted(
                name for name in holders["files"] if name.startswith("paper/")
            ),
        },
        "amendments": {
            "file": "data/manifests/pilot_pending_amendments.json",
            "decisions": [a["decision"] for a in amendments["amendments"]],
            "n_amendments": len(amendments["amendments"]),
            "n_carrying_the_tree_s_engine_fingerprint": sum(
                a["engine_sha256"] == fingerprint for a in amendments["amendments"]
            ),
            "n_pending_rows": amendments["totals"]["n_pending"],
        },
        "rfb_receipt": {
            "files_its_fingerprint_reads": [f"src/contabench/{rel}" for rel in ENGINE_FILES],
            "parser_files_among_them": sorted(
                set(PARSER_FILES) & {f"src/contabench/{rel}" for rel in ENGINE_FILES}
            ),
        },
    }


# ---- probes -------------------------------------------------------------------------------------


def _arm(amount: str, rest: str = ', "abstain": false') -> str:
    return f'{{"primary_tax_brl": {amount}{rest}}}'


_OK = '{"primary_tax_brl": "100.00", "abstain": false}'
_NCM = '{"ncm_8": "84713012", "abstain": false}'

# (id, reader, text, what it is, whether a policy of either package could read it differently).
# `covered` is False where every policy reads the text as the tree does: the reading is the
# tree's whatever is signed, and is listed apart for that reason.
ARM_PROBES: tuple[tuple[str, str, str], ...] = (
    ("amount_negative_string", _arm('"-100.00"'), "a negative amount, as a string"),
    ("amount_negative_zero", _arm("-0.0"), "minus zero, as a number"),
    ("amount_sub_centavo", _arm('"100.004"'), "a third decimal place, as a string"),
    ("amount_forty_digits", _arm('"' + "9" * 40 + '"'), "forty digits, as a string"),
    ("amount_integer_5000_digits", _arm("9" * 5000), "a number of 5000 digits"),
    ("amount_comma_decimal", _arm('"100,00"'), "a comma decimal, as Brazilian forms write it"),
    ("amount_thousands_point", _arm('"1.234,56"'), "a thousands point and a comma decimal"),
    ("amount_currency_sign", _arm('"R$ 100.00"'), "a currency sign"),
    ("amount_underscore", _arm('"1_000"'), "a digit separator Python's Decimal accepts"),
    ("amount_padded", _arm('" 100.00"'), "a space inside the string"),
    ("amount_fullwidth_digits", _arm('"１００"'), "full-width digits"),
    ("amount_arabic_indic_digits", _arm('"١٠٠"'), "Arabic-Indic digits"),
    ("amount_unicode_minus", _arm('"−100.00"'), "a minus sign that is not ASCII"),
    ("amount_trailing_point", _arm('"100."'), "a point with no fraction"),
    ("amount_leading_point", _arm('".50"'), "a fraction with no integer part"),
    ("amount_true", _arm("true"), "a boolean as the amount"),
    ("amount_list", _arm('["100.00"]'), "the amount inside a list"),
    ("amount_object", _arm('{"value": "100.00"}'), "the amount inside an object"),
    ("amount_empty_string", _arm('""'), "an empty string"),
    (
        "abstain_with_unreadable_amount",
        _arm('"cem reais"', ', "abstain": true'),
        "an abstention beside an amount no policy reads",
    ),
    (
        "abstain_with_exponent_amount",
        _arm("1e2", ', "abstain": true'),
        "an abstention beside an exponent amount",
    ),
    (
        "key_escaped",
        '{"primary\\u005ftax_brl": "100.00", "abstain": false}',
        "the key written with an escape",
    ),
    (
        "key_twice_through_an_escape",
        '{"primary_tax_brl": "1.00", "primary\\u005ftax_brl": "100.00"}',
        "the key twice, once with an escape",
    ),
    ("key_capitalised", '{"Primary_tax_brl": "100.00"}', "the key with a capital letter"),
    ("byte_order_mark", "\ufeff" + _OK, "a byte order mark before the object"),
    ("zero_width_space", "\u200b" + _OK, "a zero-width space before the object"),
    ("no_break_space", "\u00a0" + _OK + "\u00a0", "no-break spaces around the object"),
    ("fence_capital_tag", "```JSON\n" + _OK + "\n```", "a fence tagged JSON in capitals"),
    ("fence_other_tag", "```javascript\n" + _OK + "\n```", "a fence with another tag"),
    ("fence_tildes", "~~~json\n" + _OK + "\n~~~", "a fence of tildes"),
    ("fence_four_backticks", "````json\n" + _OK + "\n````", "a fence of four backticks"),
    ("fence_crlf", "```json\r\n" + _OK + "\r\n```", "a fence with Windows line ends"),
    ("fence_no_newline", "```json" + _OK + "```", "a fence with no line break"),
    ("fence_twice", "```json\n" + _OK + "\n```\n```json\n" + _OK + "\n```", "two fences"),
    ("fence_unclosed", "```json\n" + _OK, "a fence that is not closed"),
    (
        "fence_then_text",
        "```json\n" + _OK + "\n```\n\nJustificativa: art. 44.",
        "a fence, then text",
    ),
    ("trailing_comma", '{"primary_tax_brl": "100.00",}', "a trailing comma"),
    ("single_quotes", "{'primary_tax_brl': '100.00'}", "single quotes"),
    ("comment", '{"primary_tax_brl": "100.00" /* total */}', "a comment"),
    ("python_literals", '{"primary_tax_brl": "100.00", "abstain": False}', "a Python boolean"),
    ("nul_after", _OK + "\x00", "a NUL character after the object"),
    (
        "deeply_nested_fields",
        '{"primary_tax_brl": "100.00", "fields": ' + "[" * 100000 + "]" * 100000 + "}",
        "fields nested a hundred thousand deep",
    ),
    (
        "other_number_out_of_range",
        '{"primary_tax_brl": 1e2, "fields": {"x": 1e999}}',
        "an exponent amount beside a number no double holds",
    ),
    (
        "component_past_double_precision",
        '{"primary_tax_brl": "1.00", "fields": {"cbs_brl": 12345678901234567.89}}',
        "a component amount with more digits than a double keeps",
    ),
    (
        "component_exponent",
        '{"primary_tax_brl": "1.00", "fields": {"cbs_brl": 1e2}}',
        "a component amount with an exponent",
    ),
    (
        "both_keys",
        '{"ncm_8": "84713012", "primary_tax_brl": 1e2, "abstain": false}',
        "one object with a code and an exponent amount",
    ),
)

T1_PROBES: tuple[tuple[str, str, str], ...] = (
    ("ncm_number", '{"ncm_8": 84713012}', "the code as a number"),
    ("ncm_dotted", '{"ncm_8": "8471.30.12"}', "the code with its dots"),
    ("ncm_spaced_out", '{"ncm_8": "8 4 7 1 3 0 1 2"}', "a space between every digit"),
    ("ncm_dots_only_around", '{"ncm_8": "..84713012.."}', "dots before and after the digits"),
    ("ncm_hyphens", '{"ncm_8": "8471-30-12"}', "hyphens in the code"),
    ("ncm_line_break", '{"ncm_8": "84713012\\n"}', "a line break inside the string"),
    ("ncm_fullwidth", '{"ncm_8": "８４７１３０１２"}', "full-width digits"),
    ("ncm_seven_digits", '{"ncm_8": "8471301"}', "seven digits"),
    ("ncm_nine_digits", '{"ncm_8": "847130123"}', "nine digits"),
    ("ncm_with_ex", '{"ncm_8": "84713012 Ex 01"}', "the code with a TIPI exception"),
    ("abstain_with_code", '{"ncm_8": "84713012", "abstain": true}', "an abstention with a code"),
    ("abstain_string", '{"ncm_8": "84713012", "abstain": "false"}', "abstain as a string"),
    ("key_twice", '{"ncm_8": "11111111", "ncm_8": "84713012"}', "the key twice"),
    (
        "key_twice_nested",
        '{"ncm_8": "84713012", "x": {"a": 1, "a": 2}}',
        "another key twice, one level down",
    ),
    (
        "brace_in_a_string",
        '{"ncm_8": "84713012", "nota": "ver } e {"}',
        "braces inside a string of the object",
    ),
    ("latex_after", _NCM + " Regra: \\text{RGI 1}", "text after the object with braces of its own"),
    ("emoji_brace_after", _NCM + " :-}", "a closing brace in the text after"),
    (
        "other_code_after",
        "```json\n" + _NCM + "\n```\n\nClassificação final: 8471.30.19.",
        "a fence, then text that names another code",
    ),
    (
        "two_fences",
        "```json\n" + _NCM + "\n```\n```json\n" + _NCM + "\n```",
        "the same fence twice",
    ),
    ("fence_capital_tag", "```JSON\n" + _NCM + "\n```", "a fence tagged JSON in capitals"),
    ("fence_tildes", "~~~json\n" + _NCM + "\n~~~", "a fence of tildes"),
    (
        "think_block_with_object",
        '<think>{"ncm_8": "11111111"}</think>' + _NCM,
        "an object in the reasoning and one in the answer",
    ),
    ("python_dict", "{'ncm_8': '84713012'}", "single quotes"),
    ("byte_order_mark", "\ufeff" + _NCM, "a byte order mark before the object"),
    (
        "exponent_confidence",
        '{"ncm_8": "84713012", "confidence": 6e-1}',
        "a confidence with an exponent",
    ),
    ("nan_confidence", '{"ncm_8": "84713012", "confidence": NaN}', "a confidence that is not JSON"),
    ("open_braces_only", "{" * 2000, "two thousand opening braces"),
    (
        "deeply_nested",
        "{" + '"a":{' * 100000 + "}" * 100000 + "}",
        "an object nested a hundred thousand deep",
    ),
    (
        "both_keys",
        '{"ncm_8": "84713012", "primary_tax_brl": 1e2, "abstain": false}',
        "one object with a code and an exponent amount",
    ),
)


def _shown(text: str) -> dict[str, Any]:
    """A probe's text, whole when short; its length, hash and two ends when long."""
    if len(text) <= 160:
        return {"text": text}
    return {
        "text_starts": text[:40],
        "text_ends": text[-20:],
        "n_characters": len(text),
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }


def _arm_reading(text: str, policy: str) -> str:
    pred = packages.read_amount(text, policy)
    if not pred.parsed_ok:
        return "unparsed"
    if pred.abstained:
        return "abstained"
    return "no amount" if pred.predicted_tax_brl is None else str(pred.predicted_tax_brl)


def _t1_reading(text: str, policy: str) -> str:
    code, abstained = packages.read_ncm(text, policy)
    if code is None and not abstained:
        return "unparsed"
    return f"{code or 'no code'}{', abstained' if abstained else ''}"


def _components(text: str) -> dict[str, str] | None:
    """How the scorer reads each `*_brl` of `fields` in an answer the tree parses."""
    pred = packages._tree_prediction(text)
    if not pred.parsed_ok:
        return None
    out = {}
    for key, value in pred.predicted_fields.items():
        if key.endswith("_brl"):
            amount = parse_component_amount(value)
            out[key] = "not reported" if amount is None else str(amount)
    return out or None


def _probes() -> dict[str, Any]:
    arms, t1 = [], []
    for probe_id, text, note in ARM_PROBES:
        readings = {p: _arm_reading(text, p) for p in AMOUNT_POLICIES}
        row = {
            "id": probe_id,
            "what": note,
            **_shown(text),
            "read_as": readings,
            "every_policy_reads_it_as_the_tree": len(set(readings.values())) == 1,
            "t1_real_reader_of_the_tree": _t1_reading(text, T1_TREE),
        }
        components = _components(text)
        if components:
            row["components_read_by_the_scorer"] = components
        arms.append(row)
    for probe_id, text, note in T1_PROBES:
        readings = {p: _t1_reading(text, p) for p in T1_POLICIES}
        t1.append(
            {
                "id": probe_id,
                "what": note,
                **_shown(text),
                "envelope": packages.envelope(text),
                "read_as": readings,
                "every_policy_reads_it_as_the_tree": len(set(readings.values())) == 1,
                "arms_reader_of_the_tree": _arm_reading(text, AMOUNT_TREE),
            }
        )

    def tally(rows: list[dict[str, Any]], tree: str) -> dict[str, Any]:
        read = [r for r in rows if r["read_as"][tree] != "unparsed"]
        return {
            "n_probes": len(rows),
            "n_read_by_the_tree": len(read),
            "n_read_by_the_tree_and_by_every_policy": sum(
                r["every_policy_reads_it_as_the_tree"] for r in read
            ),
            "read_by_every_policy": [
                r["id"] for r in read if r["every_policy_reads_it_as_the_tree"]
            ],
            "read_by_the_tree_and_refused_by_some_policy": [
                r["id"] for r in read if not r["every_policy_reads_it_as_the_tree"]
            ],
        }

    return {
        "what": (
            "hostile answers read by the tree's two parsers and under every policy of the "
            "packet. A probe every policy reads is outside both packages: no signature "
            "changes how it is read"
        ),
        "arms": {"tally": tally(arms, AMOUNT_TREE), "probes": arms},
        "t1_real": {"tally": tally(t1, T1_TREE), "probes": t1},
    }


# ---- manifest and document ----------------------------------------------------------------------


def build() -> dict[str, Any]:
    committed = _committed_packages()
    runs = _t1_runs()
    row_level = _row_level(runs, committed)
    holders = _hash_holders()
    documents = _documents(committed, row_level, holders)
    return {
        "schema_version": 1,
        "decision": DECISION,
        "what_this_is": (
            "the consequences of each policy of the two strict-parsing choices of ISSUES.md "
            "issue 25, read from committed files one level below the operator packet of "
            "DECISIONS.md D096. No policy is chosen, no parser is changed, no migration is "
            "walked; the policy marked as the tree's is what the tree does"
        ),
        "no_model_call": True,
        "no_test_frozen_item": True,
        "no_parser_changed": True,
        "no_withdrawn_row_scored": True,
        "reads": [
            "data/manifests/strict_json_decision_packages.json",
            "results/t1_real",
            "data/withdrawn/pilot_d043/llm_runs",
            "data/manifests/pilot_pending_amendments.json",
            "data/manifests/strict_json_signoff.json",
            "data/paper/paper_values.json",
            "README.md",
            "CONTRACTS.md",
            "ISSUES.md",
        ],
        "tree_policies": {"amount_type": AMOUNT_TREE, "t1_real_envelope": T1_TREE},
        "row_level": row_level,
        "interaction": {
            "what": (
                "where the two choices meet. Under the packet's definitions the amount policy "
                "looks at `primary_tax_brl` in the arms' parser and the envelope policy at "
                "where the object sits in a T1-Real answer; what they share is the loader, "
                "the engine fingerprint and the steps after it"
            ),
            "call_sites": _call_sites(),
            "written_forms": _written_forms(runs),
            "pairs": _pairs(committed, documents["readme"], holders),
        },
        "reversal": _reversal(runs, holders),
        "documents": documents,
        "probes": _probes(),
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def _code(text: str) -> str:
    shown = text.replace("\r", "␍").replace("\n", "⏎").replace("|", "\\|").replace("\x00", "␀")
    shown = shown.replace("\ufeff", "<BOM>").replace("\u200b", "<ZWSP>").replace("\u00a0", "<NBSP>")
    return f"`` {shown} ``" if "`" in shown else f"`{shown}`"


def _probe_text(row: dict[str, Any]) -> str:
    if "text" in row:
        return _code(row["text"])
    return f"{_code(row['text_starts'])} … ({row['n_characters']} characters)"


def render_block(report: dict[str, Any]) -> str:
    rl, inter, rev, docs, probes = (
        report[k] for k in ("row_level", "interaction", "reversal", "documents", "probes")
    )
    t_ids = list(T1_POLICIES)
    lines = [
        BEGIN,
        "",
        "Generated by `scripts/strict_json_policy_consequences.py` from "
        "`data/manifests/strict_json_policy_consequences.json`. The first policy of each list "
        "is the tree's. No other policy is applied anywhere.",
        "",
        "### 1. Rows: what a stricter envelope stops reading",
        "",
        "| Run | Policy | Rows moved | Code to unparsed | Strata (rows) | Clusters | "
        "Agreed at no level | Agreements lost at 2 / 4 / 6 / 8 digits | Rows still read | "
        "Agreements kept at 2 / 4 / 6 / 8 digits | Unparseable | Cut by the token budget |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for run in rl["runs"]:
        for p in t_ids:
            b = run["per_policy"][p]
            strata = ", ".join(f"`{k}` {v}" for k, v in b["n_rows_moved_by_stratum"].items())
            lost = " / ".join(str(b["agreements_lost_by_level"][k]) for k in LEVELS)
            kept = " / ".join(str(b["agreements_kept_by_level"][k]) for k in LEVELS)
            lines.append(
                f"| `{run['model_id']}` | `{p}` | {b['n_rows_moved']} | "
                f"{b['moves_by_kind'].get('code_to_unparsed', 0)} | {strata or 'none'} | "
                f"{b['n_clusters_with_a_moved_row']} | {b['n_moved_rows_agreeing_at_no_level']} | "
                f"{lost} | {b['n_rows_still_read']} | {kept} | {b['n_unparseable']} | "
                f"{b['n_cut_by_token_budget']} |"
            )
    lines += [
        "",
        "Every row that moves under some policy (the ruling, what the tree reads, the "
        "ruling's code, digits agreeing, other codes the text after the object names):",
        "",
        "| Run | Ruling | Stratum | Envelope | Tree reads | Ruling | Digits | "
        "Other codes after | Moves under |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for run in rl["runs"]:
        for row in run["rows_that_move_under_some_policy"]:
            others = ", ".join(row["other_codes_named_after_the_object"]) or "none"
            lines.append(
                f"| `{run['model_id']}` | {row['ruling_id']} | `{row['stratum']}` | "
                f"`{row['envelope']}` | {row['code_read_by_the_tree']} | "
                f"{row['code_of_the_ruling']} | {row['digits_agreeing_as_read_by_the_tree']} | "
                f"{others} | {', '.join(f'`{p}`' for p in row['moves_under'])} |"
            )
    wf = inter["written_forms"]
    lines += [
        "",
        "### 2. Interaction: where the two choices meet",
        "",
        "Callers of each reader under `src/contabench`:",
        "",
        "| Reader | Called from |",
        "|---|---|",
    ]
    for name, sites in inter["call_sites"].items():
        lines.append(f"| `{name}` | {', '.join(f'`{s}`' for s in sites) or 'nowhere'} |")
    lines += [
        "",
        "How values are written in the answers the tree parses (written forms only; no "
        "withdrawn row is scored):",
        "",
        "| Rows | Place | Form | Values |",
        "|---|---|---|---|",
    ]
    for label, block in (("withdrawn pilot", wf["pilot"]), ("T1-Real", wf["t1_real"])):
        for cell in block["values_by_place_and_form"]:
            lines.append(f"| {label} | `{cell['place']}` | `{cell['form']}` | {cell['n']} |")
    pilot = wf["pilot"]
    envelopes = ", ".join(
        f"{n} `{shape}`" for shape, n in pilot["rows_unparsed_by_the_tree_by_envelope"].items()
    )
    inside = ", ".join(f"{n} `{form}`" for form, n in pilot["amount_form_inside_those"].items())
    lines += [
        "",
        f"Values written with an exponent: {pilot['n_values_written_with_an_exponent']} in "
        f"the {pilot['n_rows']} withdrawn pilot rows, "
        f"{wf['t1_real']['n_values_written_with_an_exponent']} in the "
        f"{wf['t1_real']['n_rows']} T1-Real rows. Component amounts (`fields`, a key ending "
        f"`_brl`) written as a number: {pilot['n_component_amounts_written_as_a_number']}. "
        f"T1-Real rows whose object has a `primary_tax_brl` key: "
        f"{wf['t1_real']['n_rows_with_a_primary_tax_brl_key']}.",
        "",
        f"Pilot rows the arms' parser does not read, by envelope: {envelopes}. In an envelope "
        f"the T1-Real reader of the tree reads: "
        f"{pilot['n_unparsed_in_an_envelope_t1_real_reads']}; the amount inside those is "
        f"written as: {inside or 'none'}.",
        "",
        "The twelve pairs a signature could name:",
        "",
        "| Amount | Envelope | Parser files edited | Engine fingerprint moves | "
        "T1-Real rows moved | Summary values | README rows | Pilot rows read differently | "
        "Files holding a hash that moves |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for pair in inter["pairs"]:
        lines.append(
            f"| `{pair['amount_type']}` | `{pair['t1_real_envelope']}` | "
            f"{len(pair['parser_files_edited'])} | "
            f"{'yes' if pair['engine_fingerprint_moves'] else 'no'} | "
            f"{pair['t1_real_rows_whose_stored_reading_moves']} | "
            f"{pair['t1_real_summary_values_changed']} | {pair['readme_rows_changed']} | "
            f"{pair['pilot_rows_read_differently']} | "
            f"{len(pair['files_holding_a_hash_that_moves'])} |"
        )
    lines += [
        "",
        "### 3. Reversal",
        "",
        "Stored fields of the T1-Real rows set under each policy and set back by the tree's "
        "reader, in memory:",
        "",
        "| Policy | Row file | Committed bytes are the writer's | Bytes differ under the policy | "
        "Bytes restored | Rows replay refuses if only the parser moves | Rows without text |",
        "|---|---|---|---|---|---|---|",
    ]
    for p in t_ids:
        for f in rev["stored_fields_round_trip"][p]:
            lines.append(
                f"| `{p}` | `{f['rows']}` | "
                f"{'yes' if f['committed_bytes_are_the_writer_s'] else 'no'} | "
                f"{'yes' if f['bytes_differ_after_the_policy'] else 'no'} | "
                f"{'yes' if f['bytes_restored_by_the_tree_s_reading'] else 'no'} | "
                f"{f['n_rows_replay_refuses_if_only_the_parser_moves']} | "
                f"{f['n_rows_without_their_text']} |"
            )
    lines += [
        "",
        "Files that hold a hash a parser change moves (searched: "
        + ", ".join(f"`{g}`" for g in rev["hash_holders"]["places_searched"])
        + "):",
        "",
        "| File | Follows | Through | Written by |",
        "|---|---|---|---|",
    ]
    for name, block in rev["hash_holders"]["files"].items():
        lines.append(
            f"| `{name}` | {', '.join(f'`{r}`' for r in block['follows'])} | "
            f"{block['through']} | {block['written_by']} |"
        )
    state = rev["signing_state"]
    lines += [
        "",
        f"Signing state: record `{state['signoff_record_status']}`.",
        "",
        "Not restored by a walk back:",
        "",
        *[f"- {text}." for text in rev["not_restored_by_a_walk_back"]],
        "",
        "### 4. Documents",
        "",
        "README T1-Real rows as each policy's summary would print them (not in the README; "
        "not a result):",
        "",
    ]
    for p in t_ids:
        block = docs["readme"]["per_policy"][p]
        lines.append(f"- `{p}`: {block['n_rows_changed']} rows, {block['n_cells_changed']} cells.")
        for row in block["rows_changed"]:
            lines += [f"  - was: {row['was']}", f"  - becomes: {row['becomes']}"]
    same = docs["readme_unparseable_column_equals_the_rows_cut_by_the_token_budget"]
    lines += [
        "",
        "The README's Unparseable column equals the rows cut by the token budget in every "
        "run: " + ", ".join(f"`{p}` {'yes' if v else 'no'}" for p, v in same.items()) + ".",
        "",
        "Sentences that word the tree's reading, and the policies under which each stops "
        "being true:",
        "",
        "| File | Words | Stops being true under |",
        "|---|---|---|",
    ]
    for w in docs["wordings_of_the_tree_s_reading"]:
        under = ", ".join(f"`{p}`" for p in w["stops_being_true_under"]) or "none"
        lines.append(f"| `{w['file']}` | {_code(w['words'])} | {under} |")
    paper, am, rfb = docs["paper"], docs["amendments"], docs["rfb_receipt"]
    lines += [
        "",
        f"Paper: {paper['n_values_read_from_a_t1_real_file']} values of "
        "`data/paper/paper_values.json` are read from a T1-Real file; "
        f"{len(paper['values'])} from a file that holds a moved hash "
        + (
            "(" + ", ".join(f"`{v['artifact']}` at `{v['pointer']}`" for v in paper["values"]) + ")"
            if paper["values"]
            else ""
        )
        + f", of which {paper['n_values_whose_pointer_is_the_engine_fingerprint']} point at the "
        "fingerprint. Generated paper files that hold a moved hash: "
        + (", ".join(f"`{n}`" for n in paper["generated_files_holding_a_moved_hash"]) or "none")
        + ".",
        "",
        f"Amendments: `{am['file']}` has {am['n_amendments']} "
        f"({', '.join(am['decisions'])}); {am['n_carrying_the_tree_s_engine_fingerprint']} "
        f"carry the tree's engine fingerprint; {am['n_pending_rows']} pending rows.",
        "",
        "RFB receipt: its fingerprint reads "
        + ", ".join(f"`{f}`" for f in rfb["files_its_fingerprint_reads"])
        + f"; parser files among them: {len(rfb['parser_files_among_them'])}.",
        "",
        "### 5. Probes",
        "",
    ]
    for label, block, ids, other, other_label in (
        (
            "The arms' parser",
            probes["arms"],
            list(AMOUNT_POLICIES),
            "t1_real_reader_of_the_tree",
            "T1-Real reader of the tree",
        ),
        (
            "The T1-Real reader",
            probes["t1_real"],
            t_ids,
            "arms_reader_of_the_tree",
            "Arms' parser of the tree",
        ),
    ):
        tally = block["tally"]
        lines += [
            f"{label}: {tally['n_probes']} probes, {tally['n_read_by_the_tree']} read by the "
            f"tree, {tally['n_read_by_the_tree_and_by_every_policy']} of those read alike "
            "under every policy.",
            "",
            "| Probe | What it is | Text | "
            + " | ".join(f"`{p}`" for p in ids)
            + f" | {other_label} |",
            "|---|---|---|" + "---|" * (len(ids) + 1),
        ]
        for row in block["probes"]:
            cells = [row["read_as"][p] for p in ids]
            extra = row[other]
            if "components_read_by_the_scorer" in row:
                extra += "; components: " + ", ".join(
                    f"`{k}` {v}" for k, v in row["components_read_by_the_scorer"].items()
                )
            lines.append(
                f"| `{row['id']}` | {row['what']} | {_probe_text(row)} | "
                + " | ".join(cells)
                + f" | {extra} |"
            )
        lines.append("")
    lines.append(END)
    return "\n".join(lines)


def doc_with_block(doc_text: str, block: str) -> str:
    start, end = doc_text.index(BEGIN), doc_text.index(END) + len(END)
    return doc_text[:start] + block + doc_text[end:]


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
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
        str(path.relative_to(ROOT))
        for path, wanted in ((OUT, text), (DOC, doc))
        if not path.exists() or path.read_text(encoding="utf-8") != wanted
    ]
    if stale:
        print(f"stale: {', '.join(stale)}; run make strict-json-consequences", file=sys.stderr)
        return 1
    print(f"{OUT.relative_to(ROOT)} and {DOC.relative_to(ROOT)} are current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
