#!/usr/bin/env python3
"""Findings L2, L3 and L4 of the legal audit, one level below their packets (DECISIONS.md D151).

D128 put L2 and L3 to the operator as decision packages and D129 put L4 to a reviewer. This
script adds four things and decides none of the three findings:

1. Evidence gaps, counted from committed text: every act the quoted wording names, with whether
   a page of it is archived; every line that hands the matter to another act; every article of
   LC 214/2025 the wording refers to, with whether a packet read it; every vetoed line.
2. Prototypes. Each policy that edits a source file is a patch under `data/legal_prototypes/`.
   The patch is applied to a scratch copy of `src/`, `dev` and `val_cal` are generated there,
   every moved item is listed with its old and new values, the fingerprints are compared, and
   the patch is reversed and the scratch bytes compared with the tree's. The tree is not edited.
3. Questions for a tax professional, in Portuguese, with the committed wording each one rests on.
4. For each answer, the policies it would leave standing. The table is an engineer's mapping of
   answers to code paths; it is not a reading of the law and an answer chooses nothing by itself.

No model is called, nothing is fetched and no `test_frozen` item is built. Every statute wording
in the output is read from a committed manifest that read it from the committed archive.

    legal_l234_review_evidence.py            write the manifest and the two documents
    legal_l234_review_evidence.py --check    rebuild and compare; exit 1 on a difference
"""

from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from statute_text import articles, text_in_force  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / "data" / "legal_prototypes"
OUT = ROOT / "data" / "manifests" / "legal_l234_review_evidence.json"
DOC = ROOT / "docs" / "LEGAL_L234_REVIEW_EVIDENCE.md"
DOC_PT = ROOT / "docs" / "LEGAL_L234_PERGUNTAS_AO_REVISOR.md"
PAIRS = ROOT / "data" / "manifests" / "selective_pair_decision_packages.json"
L4 = ROOT / "data" / "manifests" / "l4_credit_evidence.json"
CORPUS = ROOT / "data" / "statutes" / "corpus.json"
ARCHIVE = ROOT / "data" / "planalto_archive"
DECISION = "DECISIONS.md D151"
SPLITS = ("dev", "val_cal")  # `test_frozen` is never built here (DECISIONS.md D058)
# Files whose change invalidates the RFB receipt (AGENTS.md rule 11).
RECEIPT_FILES = (
    "src/contabench/schema.py",
    "src/contabench/rules/transition.py",
    "src/contabench/rules/tables.py",
    "src/contabench/validators/rfb_diff_fuzz.py",
)
# What a scratch copy needs beside `src/`: the files the package reads, linked and never written.
LINKED = ("data", "uv.lock", "DECISIONS.md", "CONTRACTS.md")

# ---- the prototypes -----------------------------------------------------------------------------

# finding, policy name as its packet has it, patch file. `checks` names the committed figures the
# patched engine is compared with.
PROTOTYPES: tuple[dict[str, str], ...] = (
    {"finding": "L2", "policy": "refuse_pair", "patch": "L2_refuse_pair.patch"},
    {"finding": "L2", "policy": "is_only", "patch": "L2_is_only.patch"},
    {"finding": "L2", "policy": "ipi_only", "patch": "L2_ipi_only.patch"},
    {"finding": "L3", "policy": "refuse_pair", "patch": "L3_refuse_pair.patch"},
    {
        "finding": "L3",
        "policy": "charge_on_sale_value",
        "patch": "L3_charge_on_sale_value.patch",
    },
    {"finding": "L4", "policy": "C", "patch": "L4_C_engine_reads_flag_from_2027.patch"},
    {
        "finding": "L4",
        "policy": "D",
        "patch": "L4_D_generator_keeps_flag_false_through_2026.patch",
    },
)
NOT_PROTOTYPED: tuple[dict[str, str], ...] = (
    {
        "finding": "L2",
        "policy": "tree",
        "why": "it is the engine as it is; the choice is a decision entry and no patch",
    },
    {
        "finding": "L2",
        "policy": "out_of_scope",
        "why": "it is a sentence of CONTRACTS.md section 3, which is the owner's to word; "
        "it edits no source file and returns what the tree returns",
    },
    {
        "finding": "L3",
        "policy": "tree",
        "why": "it is the engine as it is; the choice is a decision entry and no patch",
    },
    {
        "finding": "L3",
        "policy": "out_of_scope",
        "why": "it is a sentence of CONTRACTS.md section 3, which is the owner's to word; "
        "it edits no source file and returns what the tree returns",
    },
    {
        "finding": "L4",
        "policy": "A",
        "why": "it is a sentence of CONTRACTS.md section 3 and a question of the review pack, "
        "both the owner's to word; it edits no source file and moves no gold",
    },
    {
        "finding": "L4",
        "policy": "B",
        "why": "it needs a registry rule with a citation and a locator for each legacy tax, and "
        "which provision that is is question L4-2; writing one here would be a legal reading "
        "made by an engineer. The items a proof step would be added to are the flagged items "
        "of the L4 packet",
    },
)

# Run inside a scratch copy (PYTHONPATH is the copy's `src`). Prints one JSON object.
_DUMP = r"""
import hashlib, json, sys
from datetime import date
from decimal import Decimal
from contabench.audit.provenance import engine_fingerprint_full, hash_split
from contabench.generators.suite import generate_full_split
from contabench.rules.transition import evaluate_transition, transition_component_violations
from contabench.schema import OFFICIAL_BASELINE_SCHEDULE as S
from contabench.validators.rfb_diff_fuzz import engine_fingerprint

def sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()

def run(facts, year):
    as_of = date(year, 6, 15)
    try:
        answer, steps = evaluate_transition(facts, as_of, S)
    except ValueError as exc:
        return {"status": "refused", "reason": str(exc)}
    return {
        "status": "priced",
        "answer": answer,
        "rule_ids": [s.rule_id for s in steps],
        "component_check_violations": transition_component_violations(answer, as_of, facts),
    }

BASE = {"operation_kind": "goods", "net_price_ex_tax_brl": "1000.00", "regime": "lucro_real"}
cats = [c for c, r in S.selective_tax_rates.items() if r > 0]
out = {"engine": engine_fingerprint_full(), "rfb_engine_sha256": engine_fingerprint(),
       "splits": {}, "probes": {}}
for split in sys.argv[1:]:
    items, trajectories = generate_full_split(split=split, n_per_family=100)
    out["splits"][split] = {
        "hashes": hash_split(items, trajectories),
        "items": {
            it.task_id: {
                "family": it.family,
                "as_of": it.as_of.isoformat(),
                "ground_truth": it.ground_truth,
                "facts": it.facts,
                "prompt_sha256": hashlib.sha256(it.prompt_pt.encode()).hexdigest(),
                "proof_rule_ids": [s.rule_id for s in it.proof_dag],
                "proof_sha256": sha([s.model_dump(mode="json") for s in it.proof_dag]),
            }
            for it in items
        },
    }
out["probes"]["l2"] = {
    f"icms_{icms}": {
        str(year): {
            cat: run({**BASE, "legacy_icms_or_iss_rate": icms, "legacy_ipi_rate": "0.0975",
                      "is_zfm_protected_ipi": True, "selective_tax_category": cat}, year)
            for cat in cats
        }
        for year in range(2025, 2034)
    }
    for icms in ("0.18", "0.00")
}
out["probes"]["l3"] = {
    str(year): run({**BASE, "legacy_icms_or_iss_rate": "0.18", "is_export": True,
                    "selective_tax_category": "mineral_extraction"}, year)
    for year in range(2025, 2034)
}
out["probes"]["l4"] = {
    str(year): run({**BASE, "legacy_icms_or_iss_rate": "0.18",
                    "prior_stage_tax_paid_brl": "100.00", "is_personal_consumption": True}, year)
    for year in range(2025, 2034)
}
json.dump(out, sys.stdout, sort_keys=True, default=str)
"""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _tree_hashes(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): _sha(p.read_bytes())
        for p in sorted((root / "src").rglob("*.py"))
    }


def _scratch(parent: Path, name: str) -> Path:
    """A copy of `src/` with the files the package reads linked beside it."""
    root = parent / name
    shutil.copytree(
        ROOT / "src", root / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info")
    )
    for rel in LINKED:
        os.symlink(ROOT / rel, root / rel)
    return root


def _dump(root: Path) -> dict[str, Any]:
    res = subprocess.run(  # noqa: S603 - fixed argv
        [sys.executable, "-B", "-c", _DUMP, *SPLITS],
        cwd=root,
        env={"PYTHONPATH": str(root / "src"), "PYTHONHASHSEED": "0", "PATH": os.environ["PATH"]},
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(res.stdout)


def _git_apply(root: Path, patch: Path, *flags: str) -> None:
    subprocess.run(  # noqa: S603 - fixed argv
        ["git", "apply", *flags, str(patch)],  # noqa: S607
        cwd=root,
        check=True,
        capture_output=True,
        env={"PATH": os.environ["PATH"], "GIT_CEILING_DIRECTORIES": str(root.parent)},
    )


def _l2_class(outcome: dict[str, Any]) -> str:
    if outcome["status"] == "refused":
        return "refused"
    a = outcome["answer"]
    ipi, is_ = float(a["legacy_ipi_brl"]) > 0, float(a["is_brl"]) > 0
    return {
        (True, True): "ipi_and_is_charged",
        (True, False): "ipi_only",
        (False, True): "is_only",
        (False, False): "neither",
    }[(ipi, is_)]


def _one(classes: list[str]) -> Any:
    seen = sorted(set(classes))
    return seen[0] if len(seen) == 1 else {c: classes.count(c) for c in seen}


def _moved_items(base: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Every item of a split whose facts, prompt, proof or gold differ, with the values."""
    rows = []
    counts = {"gold": 0, "facts": 0, "prompt": 0, "proof": 0}
    by_family: dict[str, dict[str, int]] = {}
    for task_id in sorted(set(base) | set(new)):
        old, cur = base.get(task_id), new.get(task_id)
        if old is None or cur is None:
            raise SystemExit(f"prototype changed the item set at {task_id}")
        moved = {
            "gold": old["ground_truth"] != cur["ground_truth"],
            "facts": old["facts"] != cur["facts"],
            "prompt": old["prompt_sha256"] != cur["prompt_sha256"],
            "proof": old["proof_sha256"] != cur["proof_sha256"],
        }
        if not any(moved.values()):
            continue
        fam = by_family.setdefault(old["family"], dict.fromkeys(counts, 0))
        for key, hit in moved.items():
            counts[key] += hit
            fam[key] += hit
        if not (moved["gold"] or moved["facts"] or moved["proof"]):
            continue  # a prompt-only move is counted and not listed item by item
        row: dict[str, Any] = {"task_id": task_id, "as_of": old["as_of"], "moved": moved}
        if moved["gold"]:
            row["gold_fields"] = _field_moves(old["ground_truth"], cur["ground_truth"])
        if moved["facts"]:
            row["fact_fields"] = _field_moves(old["facts"], cur["facts"])
        if moved["proof"]:
            row["proof_rule_ids"] = {
                "tree": old["proof_rule_ids"],
                "prototype": cur["proof_rule_ids"],
            }
        rows.append(row)
    return {"n_items_moved": counts, "by_family": by_family, "items": rows}


def _field_moves(old: Any, cur: Any, prefix: str = "") -> dict[str, dict[str, Any]]:
    if isinstance(old, dict) and isinstance(cur, dict):
        out: dict[str, dict[str, Any]] = {}
        for key in sorted(set(old) | set(cur)):
            out.update(_field_moves(old.get(key), cur.get(key), f"{prefix}{key}."))
        return out
    if old == cur:
        return {}
    return {prefix.rstrip("."): {"tree": old, "prototype": cur}}


def _compare_with_packets(proto: dict[str, str], dump: dict[str, Any]) -> dict[str, Any]:
    """Does the patched engine return what the packet of D128 or D129 printed for the policy?"""
    if proto["finding"] == "L2":
        want = json.loads(PAIRS.read_text("utf-8"))["L2"]
        grid = want["outcome_by_policy_icms_and_year"][proto["policy"]]
        got = {
            icms: {y: _one([_l2_class(o) for o in cats.values()]) for y, cats in years.items()}
            for icms, years in dump["probes"]["l2"].items()
        }
        examples = {}
        for label, ex in want["examples"].items():
            icms = f"icms_{ex['facts']['legacy_icms_or_iss_rate']}"
            mine = dump["probes"]["l2"][icms][ex["as_of"][:4]][
                ex["facts"]["selective_tax_category"]
            ]
            theirs = ex["policies"][proto["policy"]]
            examples[label] = _same_shown(mine, theirs)
        return {
            "compared_with": "data/manifests/selective_pair_decision_packages.json /L2",
            "grid_cells": sum(len(v) for v in got.values()),
            "grid_equals_the_packet": got == grid,
            "examples_equal_the_packet": examples,
        }
    if proto["finding"] == "L3":
        want = json.loads(PAIRS.read_text("utf-8"))["L3"]
        by_year = want["is_brl_of_the_export_by_policy_and_year"][proto["policy"]]
        got = {
            y: "refused" if o["status"] == "refused" else o["answer"]["is_brl"]
            for y, o in dump["probes"]["l3"].items()
        }
        ex = want["example_2030"]
        mine = dump["probes"]["l3"][ex["as_of"][:4]]
        theirs = ex["policies"][proto["policy"]]
        return {
            "compared_with": "data/manifests/selective_pair_decision_packages.json /L3",
            "is_by_year_equals_the_packet": got == by_year,
            "example_2030_equals_the_packet": _same_shown(mine, theirs),
            "component_check_in_the_packet": (
                None
                if theirs["status"] == "refused"
                else ("holds" if not theirs["component_check_violations"] else "fails")
            ),
            "component_check_in_the_prototype": (
                None
                if mine["status"] == "refused"
                else ("holds" if not mine["component_check_violations"] else "fails")
            ),
        }
    want = json.loads(L4.read_text("utf-8"))["affected_items"]
    rows = {}
    for split in SPLITS:
        expected = {r["task_id"]: r for r in want[split]["items"] if r["gold_moves_with_the_flag"]}
        moved = {r["task_id"]: r for r in dump["moved"][split]["items"] if r["moved"]["gold"]}
        values = all(
            moved[t]["gold_fields"]["recoverable_credit_brl"]["prototype"]
            == r["credit_with_the_flag_false_brl"]
            for t, r in expected.items()
            if t in moved
        )
        rows[split] = {
            "items_the_packet_lists_as_moving": sorted(expected),
            "items_whose_gold_the_prototype_moves": sorted(moved),
            "the_same_items": sorted(expected) == sorted(moved),
            "credit_equals_the_packet_value_with_the_flag_false": values,
        }
    return {"compared_with": "data/manifests/l4_credit_evidence.json /affected_items", **rows}


def _same_shown(mine: dict[str, Any], theirs: dict[str, Any]) -> bool:
    if theirs["status"] == "refused" or mine["status"] == "refused":
        return theirs["status"] == mine["status"]
    return all(mine["answer"][k] == v for k, v in theirs.items() if k in mine["answer"])


def prototypes() -> dict[str, Any]:
    tree_hashes = _tree_hashes(ROOT)
    rows: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="legal_l234_") as tmp:
        parent = Path(tmp)
        base = _dump(_scratch(parent, "tree"))
        for proto in PROTOTYPES:
            patch = PATCHES / proto["patch"]
            root = _scratch(parent, patch.stem)
            _git_apply(root, patch)
            patched = _tree_hashes(root)
            files = sorted(f for f in tree_hashes if patched[f] != tree_hashes[f])
            dump = _dump(root)
            _git_apply(root, patch, "-R")
            restored = _tree_hashes(root) == tree_hashes
            dump["moved"] = {
                s: _moved_items(base["splits"][s]["items"], dump["splits"][s]["items"])
                for s in SPLITS
            }
            hashes = {}
            for split in SPLITS:
                old, new = (d["splits"][split]["hashes"]["families"] for d in (base, dump))
                hashes[split] = {
                    kind: sorted(f for f in old if old[f][kind] != new[f][kind])
                    for kind in ("gold_sha256", "inputs_sha256", "items_sha256")
                }
            probe_moves = {
                name: sum(
                    a != b
                    for a, b in zip(_leaves(base["probes"][name]), _leaves(probe), strict=True)
                )
                for name, probe in dump["probes"].items()
            }
            rows[f"{proto['finding']}/{proto['policy']}"] = {
                "finding": proto["finding"],
                "policy": proto["policy"],
                "patch": f"data/legal_prototypes/{proto['patch']}",
                "patch_sha256": _sha(patch.read_bytes()),
                "files_the_patch_edits": files,
                "lines_added": sum(
                    ln.startswith("+") and not ln.startswith("+++")
                    for ln in patch.read_text("utf-8").split("\n")
                ),
                "lines_removed": sum(
                    ln.startswith("-") and not ln.startswith("---")
                    for ln in patch.read_text("utf-8").split("\n")
                ),
                "applies_to_the_tree": True,
                "reversed_patch_restores_every_byte": restored,
                "engine_fingerprint_moves": dump["engine"]["sha256"] != base["engine"]["sha256"],
                "rfb_receipt_fingerprint_moves": dump["rfb_engine_sha256"]
                != base["rfb_engine_sha256"],
                "edits_a_file_of_the_rfb_receipt_rule": sorted(set(files) & set(RECEIPT_FILES)),
                "family_hashes_that_move": hashes,
                "items_moved": dump["moved"],
                "probe_cells_that_differ_from_the_tree": probe_moves,
                "l4_probe_credit_by_year": {
                    y: o["answer"]["recoverable_credit_brl"]
                    for y, o in dump["probes"]["l4"].items()
                },
                "agreement_with_the_packet": _compare_with_packets(proto, dump),
            }
    return {
        "tree": {
            # The fingerprints themselves are in gold_hashes.json and the RFB receipt; a copy
            # here would be one more file to rebuild whenever the engine moves.
            "items": {s: len(base["splits"][s]["items"]) for s in SPLITS},
            "l4_probe_credit_by_year": {
                y: o["answer"]["recoverable_credit_brl"] for y, o in base["probes"]["l4"].items()
            },
        },
        "prototypes": rows,
        "not_prototyped": list(NOT_PROTOTYPED),
    }


def _leaves(probe: Any) -> list[Any]:
    """The outcomes of a probe, in a fixed order."""
    if isinstance(probe, dict) and "status" in probe:
        return [{k: v for k, v in probe.items() if k != "reason"}]
    return [leaf for key in sorted(probe) for leaf in _leaves(probe[key])]


# ---- evidence gaps ------------------------------------------------------------------------------

_ACT = re.compile(
    r"(Lei Complementar|Emenda Constitucional|Medida Provisória|Decreto-Lei|Decreto|Lei)"
    r"\s+n[ºo°]\s*([\d\.]+\d)"
)
_PREFIX = {
    "Lei Complementar": "lc",
    "Emenda Constitucional": "ec",
    "Medida Provisória": "mpv",
    "Decreto-Lei": "del",
    "Decreto": "d",
    "Lei": "l",
}
# Wording that leaves the matter to an act the line does not identify.
_DELEGATION = re.compile(
    r"Ato do chefe do Poder Executivo|previstas em lei ordinária|fixadas em lei ordinária|"
    r"Lei ordinária poderá|especificadas em lei complementar|estabelecidos em lei complementar|"
    r"conforme regulamentação|Poder Executivo da União divulgará|definidos em lei ordinária",
)
_OWN_ARTICLE = re.compile(
    r"arts?\. (\d+)(?:º|o)?(?: e (\d+))?[^.;]{0,80}?(?:desta Lei Complementar|desta Lei\b)"
)
_ANNEX = re.compile(r"Anexo ([IVXL]+)\b")


def _evidence_lines() -> list[dict[str, str]]:
    """Every committed line the two packets quote, with the finding and the page it is from."""
    rows = []
    pairs = json.loads(PAIRS.read_text("utf-8"))["evidence"]["blocks"]
    for block, spec in pairs.items():
        page = Path(spec["page"]).name.removesuffix(".htm.xz")
        for line in spec["lines"]:
            rows.append({"about": spec["about"], "from": block, "page": page, "line": line})
    for spec in json.loads(L4.read_text("utf-8"))["committed_text"]["lines"]:
        page = Path(spec["archived_page"]).name.removesuffix(".htm.xz")
        rows.append({"about": "L4", "from": spec["label"], "page": page, "line": spec["line"]})
    return rows


def evidence_gaps() -> dict[str, Any]:
    lines = _evidence_lines()
    archived = {
        p.name.removesuffix(".htm.xz").lower(): p.relative_to(ROOT).as_posix()
        for p in sorted(ARCHIVE.glob("*/*.htm.xz"))
    }
    acts: dict[str, dict[str, Any]] = {}
    delegations = []
    vetoed = []
    own: dict[str, dict[str, Any]] = {}
    annexes: dict[str, dict[str, Any]] = {}
    for row in lines:
        for kind, number in _ACT.findall(row["line"]):
            key = _PREFIX[kind] + number.replace(".", "")
            act = acts.setdefault(
                key,
                {
                    "act": f"{kind} nº {number}",
                    "archived_page": archived.get(key),
                    "named_under": set(),
                    "named_in": set(),
                    "only_in_an_editorial_note": True,
                },
            )
            act["named_under"].update(row["about"].split(", "))
            act["named_in"].add(row["from"])
            note = re.search(r"\((?:Redação dada|Incluíd[oa]|Vide|Regulamento)[^)]*\)", row["line"])
            outside = _ACT.findall(re.sub(r"\([^)]*\)", "", row["line"]))
            if (kind, number) in outside or not note:
                act["only_in_an_editorial_note"] = False
        if _DELEGATION.search(row["line"]):
            delegations.append({k: row[k] for k in ("about", "from", "line")})
        if "(VETADO)" in row["line"]:
            vetoed.append({k: row[k] for k in ("about", "from", "line")})
        if row["page"] == "lc214":
            for m in _OWN_ARTICLE.finditer(row["line"]):
                for number in filter(None, m.groups()):
                    own.setdefault(number, {"referred_to_in": set(), "about": set()})
                    own[number]["referred_to_in"].add(row["from"])
                    own[number]["about"].update(row["about"].split(", "))
            for m in _ANNEX.finditer(row["line"]):
                annexes.setdefault(m.group(1), {"referred_to_in": set()})
                annexes[m.group(1)]["referred_to_in"].add(row["from"])

    text = text_in_force(lzma.decompress((ARCHIVE / "corpus" / "lc214.htm.xz").read_bytes()))
    spans: dict[str, tuple[int, int]] = {}
    for label, start, end in articles(text):
        spans.setdefault(label, (start, end))  # the act's own article, not one it amends
    corpus = json.loads(CORPUS.read_text("utf-8"))
    printed: dict[str, set[str]] = {}
    for rule, excerpts in corpus["excerpts"].items():
        for ex in excerpts:
            for ln in ex["text"].split("\n"):
                printed.setdefault(ln.strip(), set()).add(rule)
    read_blocks = {
        m.group(1)
        for block in json.loads(PAIRS.read_text("utf-8"))["evidence"]["blocks"]
        if (m := re.fullmatch(r"LC214_ART(\d+)", block))
    }
    for number, row in own.items():
        span = spans.get(number)
        body = (
            [ln.strip() for ln in text[span[0] : span[1]].split("\n") if ln.strip()] if span else []
        )
        rules = sorted(printed.get(body[0], ())) if body else []
        row.update(
            {
                "article_is_in_the_archived_page": span is not None,
                "lines_of_the_article": len(body),
                "first_line": body[0] if body else None,
                "corpus_rules_that_print_its_first_line": rules,
                "read_as_a_block_by_the_packet_of_d128": number in read_blocks,
            }
        )
    for numeral, row in annexes.items():
        hits = [ln.strip() for ln in text.split("\n") if ln.strip().upper() == f"ANEXO {numeral}"]
        row["heading_lines_in_the_archived_page"] = len(hits)

    def _listed(value: Any) -> Any:
        if isinstance(value, set):
            return sorted(value)
        if isinstance(value, dict):
            return {k: _listed(v) for k, v in value.items()}
        return value

    acts_out = {k: _listed(v) for k, v in sorted(acts.items())}
    own_out = {k: _listed(v) for k, v in sorted(own.items(), key=lambda kv: int(kv[0]))}
    l4 = json.loads(L4.read_text("utf-8"))
    return {
        "lines_read": len(lines),
        "lines_read_by_finding": {
            f: sum(f in r["about"].split(", ") for r in lines) for f in ("L2", "L3", "L4")
        },
        "acts_named": acts_out,
        "acts_named_and_not_archived": sorted(
            k for k, v in acts_out.items() if v["archived_page"] is None
        ),
        "acts_named_in_the_wording_itself_and_not_archived": sorted(
            k
            for k, v in acts_out.items()
            if v["archived_page"] is None and not v["only_in_an_editorial_note"]
        ),
        "lines_that_leave_the_matter_to_another_act": delegations,
        "vetoed_lines": vetoed,
        "a_veto_message_is_archived": any("msg" in k or "vep" in k for k in archived),
        "lc214_articles_the_wording_refers_to": own_out,
        "of_those_not_read_by_a_packet": sorted(
            (k for k, v in own_out.items() if not v["read_as_a_block_by_the_packet_of_d128"]),
            key=int,
        ),
        "lc214_annexes_the_wording_refers_to": {k: _listed(v) for k, v in sorted(annexes.items())},
        "review_pack": {
            "convention_questions": l4["declared"]["review_pack_convention_questions"],
            "questions_on_the_pre_2027_credit": l4["declared"][
                "review_pack_questions_on_the_credit"
            ],
            "population_split": l4["declared"]["review_pack_population_split"],
            "items_of_the_l2_or_l3_pair_in_dev_or_val_cal": sum(
                json.loads(PAIRS.read_text("utf-8"))["reach_in_splits"][s][k]
                for s in SPLITS
                for k in ("l2_pair", "l3_pair")
            ),
        },
        "archived_pages": sorted(archived.values()),
    }


# ---- the questions ------------------------------------------------------------------------------

# The questions are this project's wording, in Portuguese, for a tax professional. `rests_on`
# names lines of the committed packets; the documents print them from the manifests. For each
# answer, `leaves` lists the policies of the finding that the answer would leave standing and
# `needs` what the tree would have to hold before the policy could be implemented with a cited
# text. The mapping is an engineer's and is not a reading of the law.
QUESTIONS: tuple[dict[str, Any], ...] = (
    {
        "id": "L2-1",
        "finding": "L2",
        "rests_on": ["ipi_not_cumulative_with_is", "ipi_zero_except_zfm", "zfm_positive_ipi_rate"],
        "pt": "A partir de 2027, em uma operação com produto de industrialização incentivada na "
        "Zona Franca de Manaus que mantenha alíquota positiva de IPI e que também esteja no "
        "campo de incidência do Imposto Seletivo, qual tributo é cobrado? Indique o dispositivo.",
        "answers": {
            "a": {
                "pt": "Somente o Imposto Seletivo.",
                "leaves": ["is_only"],
                "needs": "the provision cited, in an archived page, saying that the IPI yields",
            },
            "b": {
                "pt": "Somente o IPI.",
                "leaves": ["ipi_only"],
                "needs": "the provision cited, in an archived page, saying that the Imposto "
                "Seletivo yields",
            },
            "c": {
                "pt": "Os dois; a vedação de incidência cumulativa não alcança essa operação.",
                "leaves": ["tree"],
                "needs": "the reading of 'de forma cumulativa' (L2-2) and, for the years in "
                "which ICMS is charged and the tree refuses, the bases of L2-4",
            },
            "d": {
                "pt": "A hipótese não ocorre: nenhum produto reúne as duas condições.",
                "leaves": ["out_of_scope", "refuse_pair"],
                "needs": "the answers of L2-3, category by category",
            },
            "e": {
                "pt": "Não é determinável com o texto vigente; depende de regulamentação.",
                "leaves": ["out_of_scope", "refuse_pair"],
                "needs": "nothing the tree can hold today; the act named in the answer, once "
                "published, reopens the question",
            },
        },
    },
    {
        "id": "L2-2",
        "finding": "L2",
        "rests_on": ["ipi_not_cumulative_with_is", "is_same_taxable_event_as_other_taxes"],
        "pt": "A expressão 'não incidirá de forma cumulativa' refere-se à mesma operação, ao "
        "mesmo produto ao longo da cadeia, ou a outra relação entre os dois impostos? Como se "
        "concilia com a regra de que o Imposto Seletivo pode ter o mesmo fato gerador e a mesma "
        "base de cálculo de outros tributos?",
        "answers": {
            "a": {
                "pt": "À mesma operação.",
                "leaves": ["is_only", "ipi_only", "refuse_pair", "out_of_scope"],
                "needs": "L2-1 then says which tax yields",
            },
            "b": {
                "pt": "Ao mesmo produto ao longo da cadeia.",
                "leaves": ["is_only", "ipi_only", "refuse_pair", "out_of_scope"],
                "needs": "an item states one operation and not the chain; a policy that prices "
                "the pair would need a fact the items do not carry",
            },
            "c": {
                "pt": "A outra relação (descreva).",
                "leaves": ["tree", "out_of_scope", "refuse_pair", "is_only", "ipi_only"],
                "needs": "the description, read by the owner",
            },
        },
    },
    {
        "id": "L2-3",
        "finding": "L2",
        "rests_on": ["zfm_regime_leaves_out", "ipi_zero_except_zfm"],
        "pt": "Para cada categoria de Imposto Seletivo do benchmark (bebidas açucaradas, bebidas "
        "alcoólicas, produtos fumígenos, veículos poluentes, bens minerais extraídos): um bem "
        "dessa categoria pode ter industrialização incentivada na Zona Franca de Manaus com "
        "alíquota positiva de IPI mantida a partir de 2027? Responda sim, não ou 'depende da "
        "classificação fiscal', com o dispositivo.",
        "answers": {
            "a": {
                "pt": "Não, para todas as categorias.",
                "leaves": ["out_of_scope", "refuse_pair"],
                "needs": "the provisions cited for each category",
            },
            "b": {
                "pt": "Sim ou 'depende', para ao menos uma categoria.",
                "leaves": ["tree", "is_only", "ipi_only", "refuse_pair"],
                "needs": "L2-1 for the categories answered yes; no item carries an NCM beside "
                "the flag, so 'depende' cannot be priced by the engine as it is",
            },
        },
    },
    {
        "id": "L2-4",
        "finding": "L2",
        "rests_on": ["ipi_not_cumulative_with_is"],
        "pt": "Se os dois impostos forem cobrados na mesma operação entre 2027 e 2032, enquanto "
        "o ICMS ainda é devido: o Imposto Seletivo integra a base de cálculo do IPI? Indique o "
        "dispositivo.",
        "answers": {
            "a": {
                "pt": "Sim.",
                "leaves": ["tree"],
                "needs": "the provision; the tree refuses these years because the corpus does "
                "not say, so pricing them is a further change of the engine not prototyped here",
            },
            "b": {
                "pt": "Não.",
                "leaves": ["tree"],
                "needs": "the provision; as in the answer above",
            },
            "c": {
                "pt": "A pergunta não se põe, porque os dois não são cobrados juntos.",
                "leaves": ["is_only", "ipi_only", "refuse_pair", "out_of_scope"],
                "needs": "L2-1",
            },
        },
    },
    {
        "id": "L3-1",
        "finding": "L3",
        "rests_on": [
            "is_not_on_exports",
            "is_on_extraction_whatever_destination",
            "lc214_export_non_incidence_vetoed",
        ],
        "pt": "Na extração de bem mineral cujo produto é exportado pelo próprio extrativista, o "
        "Imposto Seletivo é devido? Indique o dispositivo e diga como lê o veto ao inciso I do "
        "art. 413 da LC 214/2025.",
        "answers": {
            "a": {
                "pt": "Sim, é devido.",
                "leaves": ["charge_on_sale_value", "refuse_pair", "out_of_scope"],
                "needs": "L3-2 and L3-3 decide between charging on the sale value and refusing",
            },
            "b": {
                "pt": "Não é devido.",
                "leaves": ["tree"],
                "needs": "the provision cited, excerpted for the export rule; the lines of the "
                "Constitution quoted here are in no corpus excerpt",
            },
            "c": {
                "pt": "Não é determinável com o texto vigente.",
                "leaves": ["refuse_pair", "out_of_scope"],
                "needs": "nothing the tree can hold today",
            },
        },
    },
    {
        "id": "L3-2",
        "finding": "L3",
        "rests_on": ["taxable_event_is_the_extraction", "taxpayer_is_the_extractor"],
        "pt": "Se devido: o imposto pertence à operação de venda que o item descreve (deve "
        "constar do total do documento e do valor a recolher dessa venda) ou a um evento "
        "anterior, a extração, fora da operação descrita? A resposta é a mesma para a venda no "
        "mercado interno do mesmo bem?",
        "answers": {
            "a": {
                "pt": "Pertence à venda descrita, na exportação e no mercado interno.",
                "leaves": ["charge_on_sale_value", "refuse_pair"],
                "needs": "L3-3 for the base",
            },
            "b": {
                "pt": "Pertence à extração, evento anterior, nos dois casos.",
                "leaves": ["tree", "out_of_scope"],
                "needs": "a second change the packets do not price: the tree charges the "
                "category on the same sale at home, which this answer would also put in question",
            },
            "c": {
                "pt": "A resposta difere entre exportação e mercado interno (explique).",
                "leaves": ["tree", "charge_on_sale_value", "refuse_pair", "out_of_scope"],
                "needs": "the explanation, read by the owner",
            },
        },
    },
    {
        "id": "L3-3",
        "finding": "L3",
        "rests_on": ["base_is_a_reference_value", "ceiling_for_extracted_minerals"],
        "pt": "A base de cálculo na extração é o valor de referência, cuja metodologia cabe a "
        "ato do chefe do Poder Executivo da União. Esse ato foi publicado? Na sua falta, o valor "
        "da venda pode ser usado como base em um item de benchmark? A alíquota de 0,25% é a "
        "alíquota fixada em lei ordinária ou apenas o teto?",
        "answers": {
            "a": {
                "pt": "O valor da venda é aceitável como base.",
                "leaves": ["charge_on_sale_value"],
                "needs": "a convention in CONTRACTS.md section 3 saying that the sale value "
                "stands in for the reference value, and the change of the component check that "
                "the prototype carries",
            },
            "b": {
                "pt": "O valor da venda não é aceitável; é preciso o valor de referência.",
                "leaves": ["refuse_pair", "out_of_scope"],
                "needs": "a reference value among the facts of an item, which none has, before "
                "the pair could be priced",
            },
        },
    },
    {
        "id": "L3-4",
        "finding": "L3",
        "rests_on": ["trading_company_supply"],
        "pt": "A não incidência no fornecimento com fim específico de exportação a empresa "
        "comercial exportadora alcança o bem mineral extraído? Um item que diz apenas 'exportação "
        "direta' pode ser tratado da mesma forma?",
        "answers": {
            "a": {
                "pt": "Alcança, e a exportação direta recebe o mesmo tratamento.",
                "leaves": ["tree"],
                "needs": "the provision cited; art. 82 of LC 214/2025, which the line refers "
                "to, was not read by the packet of D128",
            },
            "b": {
                "pt": "Não alcança, ou a exportação direta é tratada de outra forma.",
                "leaves": ["tree", "charge_on_sale_value", "refuse_pair", "out_of_scope"],
                "needs": "L3-1",
            },
        },
    },
    {
        "id": "L4-1",
        "finding": "L4",
        "rests_on": [
            "icms_no_credit_outside_the_activity",
            "icms_use_or_consumption_from_2033",
            "pis_credit_list_caput",
            "cofins_credit_list_caput",
        ],
        "pt": "Nos itens de transição datados de 2025 e 2026, o enunciado declara como hipótese "
        "do benchmark que o crédito da etapa anterior é nulo em aquisição de uso ou consumo "
        "pessoal. Essa hipótese contraria norma vigente nesses anos para o ICMS, o PIS/Pasep, a "
        "COFINS ou o IPI? Indique o dispositivo.",
        "answers": {
            "a": {
                "pt": "Não contraria.",
                "leaves": ["A", "B"],
                "needs": "L4-2 decides between declaring it (A) and citing it (B)",
            },
            "b": {
                "pt": "Contraria, para ao menos um tributo.",
                "leaves": ["C", "D"],
                "needs": "the provision; the gold of the items listed in the answer sheet moves "
                "to the value 'sem o indicador'",
            },
            "c": {
                "pt": "Depende de qual tributo é o valor da etapa anterior.",
                "leaves": ["A", "C", "D"],
                "needs": "L4-3; the item does not say which tax the amount is",
            },
        },
    },
    {
        "id": "L4-2",
        "finding": "L4",
        "rests_on": [
            "icms_credit_right",
            "icms_no_credit_outside_the_activity",
            "icms_presumed_outside_the_activity",
            "icms_use_or_consumption_from_2033",
            "pis_credit_inputs",
            "cofins_credit_inputs",
            "pis_no_credit_caput",
            "cofins_no_credit_caput",
        ],
        "pt": "Se a hipótese está correta, qual dispositivo a sustenta para cada tributo (ICMS, "
        "PIS/Pasep, COFINS, IPI)? Uma 'aquisição de uso ou consumo pessoal' é sempre 'alheia à "
        "atividade do estabelecimento'?",
        "answers": {
            "a": {
                "pt": "Há dispositivo para cada tributo que o item pode conter.",
                "leaves": ["B", "A"],
                "needs": "each provision in an archived page with a locator; the IPI law is not "
                "among the corpus sources",
            },
            "b": {
                "pt": "Não há dispositivo que se possa citar para ao menos um tributo.",
                "leaves": ["A", "C", "D"],
                "needs": "the convention worded by the owner (A), or the effect removed (C, D)",
            },
        },
    },
    {
        "id": "L4-3",
        "finding": "L4",
        "rests_on": [],
        "pt": "Nos itens de serviço, em que o tributo legado é o ISS, há algum crédito a negar? "
        "O enunciado deveria dizer a que tributo se refere o valor da etapa anterior "
        "(`prior_stage_tax_paid_brl`)?",
        "answers": {
            "a": {
                "pt": "Não há crédito de ISS; o enunciado deveria nomear o tributo.",
                "leaves": ["A", "B", "C", "D"],
                "needs": "a change of the prompt glossary, which none of the four options "
                "includes; it moves every T6 and T7 prompt",
            },
            "b": {
                "pt": "O enunciado é suficiente como está.",
                "leaves": ["A", "B", "C", "D"],
                "needs": "nothing",
            },
        },
    },
    {
        "id": "L4-4",
        "finding": "L4",
        "rests_on": [],
        "pt": "Para cada item da folha de respostas cujo gabarito muda com o indicador: o valor "
        "do gabarito está certo, o valor sem o indicador está certo, ou o item não é determinável?",
        "answers": {
            "a": {
                "pt": "O gabarito está certo em todos.",
                "leaves": ["A", "B"],
                "needs": "L4-2",
            },
            "b": {
                "pt": "O valor sem o indicador está certo em ao menos um.",
                "leaves": ["C", "D"],
                "needs": "the items named",
            },
            "c": {
                "pt": "Ao menos um item não é determinável.",
                "leaves": ["D"],
                "needs": "the items named; D is the only option that takes the flag off an item "
                "without changing what the engine does with it",
            },
        },
    },
)
POLICIES = {
    "L2": ("tree", "out_of_scope", "refuse_pair", "is_only", "ipi_only"),
    "L3": ("tree", "out_of_scope", "refuse_pair", "charge_on_sale_value"),
    "L4": ("A", "B", "C", "D"),
}


def questions() -> dict[str, Any]:
    pairs = json.loads(PAIRS.read_text("utf-8"))["evidence"]["quoted_lines"]
    l4 = {r["label"]: r for r in json.loads(L4.read_text("utf-8"))["committed_text"]["lines"]}
    rows = []
    for q in QUESTIONS:
        quoted = []
        for label in q["rests_on"]:
            if q["finding"] == "L4":
                quoted.append(
                    {"label": label, "line": l4[label]["line"], "page": l4[label]["archived_page"]}
                )
            else:
                blocks = json.loads(PAIRS.read_text("utf-8"))["evidence"]["blocks"]
                quoted.append(
                    {
                        "label": label,
                        "line": pairs[label]["line"],
                        "page": blocks[pairs[label]["block"]]["page"],
                    }
                )
        rows.append(
            {
                "id": q["id"],
                "finding": q["finding"],
                "pt": q["pt"],
                "rests_on": quoted,
                "answers": q["answers"],
            }
        )
    left: dict[str, dict[str, list[str]]] = {}
    for finding, names in POLICIES.items():
        left[finding] = {
            name: [
                f"{q['id']}({key})"
                for q in QUESTIONS
                if q["finding"] == finding
                for key, ans in q["answers"].items()
                if name in ans["leaves"]
            ]
            for name in names
        }
    excluded = {
        finding: {
            name: [
                f"{q['id']}({key})"
                for q in QUESTIONS
                if q["finding"] == finding
                for key, ans in q["answers"].items()
                if name not in ans["leaves"]
            ]
            for name in names
        }
        for finding, names in POLICIES.items()
    }
    sheet = {
        split: [
            {
                k: r[k]
                for k in (
                    "task_id",
                    "as_of",
                    "regime",
                    "operation_kind",
                    "prior_stage_tax_paid_brl",
                    "gold_recoverable_credit_brl",
                    "credit_with_the_flag_false_brl",
                    "gold_primary_tax_brl",
                    "primary_tax_with_the_flag_false_brl",
                )
            }
            for r in json.loads(L4.read_text("utf-8"))["affected_items"][split]["items"]
            if r["gold_moves_with_the_flag"]
        ]
        for split in SPLITS
    }
    return {
        "language": "pt-BR",
        "n_questions": len(rows),
        "n_questions_by_finding": {f: sum(q["finding"] == f for q in QUESTIONS) for f in POLICIES},
        "questions": rows,
        "answers_that_leave_a_policy_standing": left,
        "answers_that_exclude_a_policy": excluded,
        "l4_answer_sheet": sheet,
        "an_answer_is_in_the_tree": False,
        "the_review_pack_is_unchanged": True,
    }


def build() -> dict[str, Any]:
    return {
        "decision": DECISION,
        "issue": 32,
        "findings": ["L2", "L3", "L4"],
        "generated": list(SPLITS),
        "not_generated": ["test_frozen"],
        "calls_no_model": True,
        "fetches_nothing": True,
        "edits_no_source_file": True,
        "decides_nothing": True,
        "evidence_gaps": evidence_gaps(),
        "prototypes": prototypes(),
        "questions": questions(),
    }


# ---- rendering ----------------------------------------------------------------------------------


def _table(head: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return out


def _yn(value: Any) -> str:
    return "yes" if value else "no"


def _code(names: list[str]) -> str:
    return ", ".join(f"`{n}`" for n in names) if names else "none"


def render(m: dict[str, Any]) -> str:
    g, p, q = m["evidence_gaps"], m["prototypes"], m["questions"]
    out = [
        "# Findings L2, L3 and L4: evidence gaps, prototypes, and what an answer would decide",
        "",
        "Generated by `scripts/legal_l234_review_evidence.py` (`make legal-l234-evidence`) from",
        "`data/manifests/legal_l234_review_evidence.json`; do not edit by hand. Recorded by",
        f"`{DECISION}`; the findings are L2, L3 and L4 of `docs/STATUTE_LEGAL_AUDIT.md`",
        "(`ISSUES.md` issue 32). It goes one level below `docs/SELECTIVE_PAIRS_OPERATOR_PACKET.md`",
        "(D128) and `docs/L4_REVIEW_PACKET.md` (D129) and repeats neither.",
        "",
        "**Nothing is decided and no source file is edited.** No excerpt, rule, citation, prompt,",
        "contract sentence or gold value changed. Every prototype ran in a scratch copy that was",
        "thrown away. The mapping of answers to policies in section 4 is an engineer's; it is not",
        "a reading of the law, and an answer chooses nothing until the owner writes a decision",
        "entry. No model was called, nothing was fetched and `test_frozen` was not built, so its",
        "items are not known.",
        "",
        "The questions for the professional are in Portuguese in",
        "`docs/LEGAL_L234_PERGUNTAS_AO_REVISOR.md`, written from the same manifest.",
        "",
        "## 1. Evidence gaps in the committed text",
        "",
        f"Read: the {g['lines_read']} lines the two packets quote from the archived Planalto pages "
        f"(L2 {g['lines_read_by_finding']['L2']}, L3 {g['lines_read_by_finding']['L3']}, "
        f"L4 {g['lines_read_by_finding']['L4']}; a block about both L2 and L3 is counted in each). "
        "A gap here is a text the committed wording points at and the tree does not hold. "
        "Nothing was fetched to fill one.",
        "",
        "### Acts the wording names",
        "",
    ]
    out += _table(
        ["act", "archived page", "only in an editorial note", "named under", "named in"],
        [
            [
                a["act"],
                f"`{a['archived_page']}`" if a["archived_page"] else "**not archived**",
                _yn(a["only_in_an_editorial_note"]),
                ", ".join(a["named_under"]),
                _code(a["named_in"]),
            ]
            for a in g["acts_named"].values()
        ],
    )
    out += [
        "",
        f"Named and not archived: {len(g['acts_named_and_not_archived'])}; of those, named in the "
        "wording itself and not only in an editorial note: "
        f"{len(g['acts_named_in_the_wording_itself_and_not_archived'])}. "
        "An amending act named in a note is in the archive only as the consolidated wording of "
        "the page it amended.",
        "",
        "### Lines that leave the matter to another act",
        "",
        "Which act that is, and whether it exists yet, is not resolved here. Where the line",
        "means LC 214/2025 itself the page is archived; for the others the tree records no act.",
        "",
    ]
    for row in g["lines_that_leave_the_matter_to_another_act"]:
        out += [f"- {row['about']}, `{row['from']}`", f"  > {row['line']}"]
    out += ["", "### Vetoed lines", ""]
    for row in g["vetoed_lines"]:
        out.append(f"- {row['about']}, `{row['from']}`: {row['line']}")
    out += [
        "",
        f"A veto message is among the archived pages: {_yn(g['a_veto_message_is_archived'])}. "
        "The reasons of a veto are therefore not committed text.",
        "",
        "### Articles of LC 214/2025 the wording refers to",
        "",
    ]
    out += _table(
        [
            "article",
            "referred to in",
            "in the archived page",
            "read by the D128 packet",
            "corpus rules that print its first line",
        ],
        [
            [
                k,
                _code(v["referred_to_in"]),
                _yn(v["article_is_in_the_archived_page"]),
                _yn(v["read_as_a_block_by_the_packet_of_d128"]),
                _code(v["corpus_rules_that_print_its_first_line"]),
            ]
            for k, v in g["lc214_articles_the_wording_refers_to"].items()
        ],
    )
    out += ["", "First line of each article not read by a packet, as the archived page has it:", ""]
    for k in g["of_those_not_read_by_a_packet"]:
        v = g["lc214_articles_the_wording_refers_to"][k]
        out += [f"- art. {k}", f"  > {v['first_line']}"]
    out += [
        "",
        "Annexes referred to: "
        + "; ".join(
            f"Anexo {k} (in {_code(v['referred_to_in'])}; heading lines in the archived page: "
            f"{v['heading_lines_in_the_archived_page']})"
            for k, v in g["lc214_annexes_the_wording_refers_to"].items()
        )
        + ".",
        "",
        "### The review pack",
        "",
        f"- Convention questions it asks: {_code(g['review_pack']['convention_questions'])}.",
        f"- Questions on the pre-2027 credit: {_code(g['review_pack']['questions_on_the_pre_2027_credit'])}.",
        f"- Items of the L2 or L3 pair in `dev` or `val_cal`: "
        f"{g['review_pack']['items_of_the_l2_or_l3_pair_in_dev_or_val_cal']}. "
        "A reviewer who reads only the pack is therefore asked about none of the three findings "
        "as a convention.",
        "",
        "## 2. Prototypes",
        "",
        "Each policy that edits a source file is a patch under `data/legal_prototypes/`. For each "
        "one the script copies `src/` to a scratch directory, applies the patch, generates "
        f"`dev` ({p['tree']['items']['dev']} items) and `val_cal` ({p['tree']['items']['val_cal']} items) there, compares every item with the tree's, "
        "compares what the patched engine returns with the figures the packet printed for the "
        "policy, reverses the patch and compares the scratch bytes with the tree's. A patch is a "
        "prototype: it has no test of its own, no registry rule and no decision entry, and "
        "applying one to the tree is the owner's choice.",
        "",
    ]
    rows = []
    for name, r in p["prototypes"].items():
        moved = {s: r["items_moved"][s]["n_items_moved"] for s in SPLITS}
        rows.append(
            [
                f"`{name}`",
                _code([Path(f).name for f in r["files_the_patch_edits"]]),
                f"+{r['lines_added']} −{r['lines_removed']}",
                _yn(r["engine_fingerprint_moves"]),
                _yn(r["rfb_receipt_fingerprint_moves"]),
                " / ".join(str(moved[s]["gold"]) for s in SPLITS),
                " / ".join(str(moved[s]["facts"]) for s in SPLITS),
                " / ".join(str(moved[s]["prompt"]) for s in SPLITS),
                " / ".join(str(moved[s]["proof"]) for s in SPLITS),
                _yn(r["reversed_patch_restores_every_byte"]),
            ]
        )
    out += _table(
        [
            "prototype",
            "files",
            "lines",
            "engine fingerprint moves",
            "RFB receipt fingerprint moves",
            "gold moved (dev / val_cal)",
            "facts moved",
            "prompts moved",
            "proofs moved",
            "reversal restores every byte",
        ],
        rows,
    )
    out += [
        "",
        "A moved engine fingerprint means `make manifests`; a moved RFB receipt fingerprint means "
        "`scripts/run_rfb_regular.sh` and `make diff-fuzz-live` before `make validate` can pass "
        "(`AGENTS.md` rules 11 and 14). Neither was run here: no patch is applied to the tree.",
        "",
        "Family hashes of `data/manifests/gold_hashes.json` each prototype would move:",
        "",
    ]
    out += _table(
        ["prototype", "split", "gold_sha256", "inputs_sha256", "items_sha256"],
        [
            [f"`{name}`", f"`{s}`"]
            + [
                _code(r["family_hashes_that_move"][s][k])
                for k in ("gold_sha256", "inputs_sha256", "items_sha256")
            ]
            for name, r in p["prototypes"].items()
            for s in SPLITS
        ],
    )
    out += ["", "### Does the patch do what the packet said the policy does", ""]
    for name, r in p["prototypes"].items():
        a = r["agreement_with_the_packet"]
        if r["finding"] == "L2":
            out.append(
                f"- `{name}`: the {a['grid_cells']} year-by-ICMS cells equal the packet's: "
                f"{_yn(a['grid_equals_the_packet'])}; the three examples equal the packet's: "
                f"{_yn(all(a['examples_equal_the_packet'].values()))}. Probe cells that differ "
                f"from the tree: L2 {r['probe_cells_that_differ_from_the_tree']['l2']}, "
                f"L3 {r['probe_cells_that_differ_from_the_tree']['l3']}, "
                f"L4 {r['probe_cells_that_differ_from_the_tree']['l4']}."
            )
        elif r["finding"] == "L3":
            out.append(
                f"- `{name}`: the Imposto Seletivo of the export by year equals the packet's: "
                f"{_yn(a['is_by_year_equals_the_packet'])}; the 2030 example equals the packet's: "
                f"{_yn(a['example_2030_equals_the_packet'])}; component check in the packet: "
                f"{a['component_check_in_the_packet'] or 'refused'}; in the prototype: "
                f"{a['component_check_in_the_prototype'] or 'refused'}. Probe cells that differ "
                f"from the tree: L2 {r['probe_cells_that_differ_from_the_tree']['l2']}, "
                f"L3 {r['probe_cells_that_differ_from_the_tree']['l3']}, "
                f"L4 {r['probe_cells_that_differ_from_the_tree']['l4']}."
            )
        else:
            out.append(
                f"- `{name}`: "
                + "; ".join(
                    f"`{s}`: moves the gold of the items the L4 packet lists as moving and no "
                    f"other: {_yn(a[s]['the_same_items'])}, to the packet's value with the flag "
                    f"false: {_yn(a[s]['credit_equals_the_packet_value_with_the_flag_false'])}"
                    for s in SPLITS
                )
                + ". Credit of the probe (flag true, `lucro_real`, prior-stage tax 100.00) by "
                "year: "
                + ", ".join(f"{y}: {v}" for y, v in r["l4_probe_credit_by_year"].items())
                + "."
            )
    out += [
        "",
        "The same probe on the tree: "
        + ", ".join(f"{y}: {v}" for y, v in p["tree"]["l4_probe_credit_by_year"].items())
        + ".",
        "",
        "Where the packet's component check fails and the prototype's holds, the patch also "
        "changes `transition_component_violations`, the check the packet said the policy would "
        "need changed.",
        "",
        "### Items a prototype moves",
        "",
        "An item is listed when its gold, facts or proof differ; an item whose prompt alone "
        "moves is counted in the table above and not listed.",
        "",
    ]
    listed = False
    for name, r in p["prototypes"].items():
        for s in SPLITS:
            for row in r["items_moved"][s]["items"]:
                listed = True
                parts = []
                for kind in ("gold_fields", "fact_fields"):
                    for field, mv in row.get(kind, {}).items():
                        parts.append(f"`{field}` {mv['tree']} → {mv['prototype']}")
                if "proof_rule_ids" in row:
                    parts.append("proof steps differ")
                out.append(f"- `{name}`, `{row['task_id']}` ({row['as_of']}): " + "; ".join(parts))
    if not listed:
        out.append("None.")
    out += ["", "### Not prototyped", ""]
    out += _table(
        ["finding", "policy", "why"],
        [[r["finding"], f"`{r['policy']}`", r["why"]] for r in p["not_prototyped"]],
    )
    out += [
        "",
        "## 3. The questions",
        "",
        f"{q['n_questions']} questions in Portuguese "
        f"(L2 {q['n_questions_by_finding']['L2']}, L3 {q['n_questions_by_finding']['L3']}, "
        f"L4 {q['n_questions_by_finding']['L4']}), each with closed answers and the committed "
        "lines it rests on: `docs/LEGAL_L234_PERGUNTAS_AO_REVISOR.md`. The four L4 questions "
        "keep the sense of the draft in `docs/L4_REVIEW_PACKET.md` section 5. They are not part "
        "of the review pack, which is unchanged (`data/manifests/review_pack/`), and no answer "
        "is in the tree.",
        "",
        "## 4. What an answer would leave standing",
        "",
        "For each closed answer, the policies of the finding it leaves standing and what the "
        "tree would need before a policy could carry a cited text. An answer that leaves one "
        "policy does not choose it: the owner does, in a decision entry, and a provision a "
        "reviewer cites enters the corpus only through an archived page and a locator "
        "(`AGENTS.md` rule 13).",
        "",
    ]
    out += _table(
        ["question", "answer", "leaves standing", "the tree would need"],
        [
            [row["id"], f"({key}) {ans['pt']}", _code(ans["leaves"]), ans["needs"]]
            for row in q["questions"]
            for key, ans in row["answers"].items()
        ],
    )
    out += ["", "Read the other way, the answers that exclude each policy:", ""]
    out += _table(
        ["finding", "policy", "excluded by", "left standing by"],
        [
            [
                f,
                f"`{name}`",
                ", ".join(q["answers_that_exclude_a_policy"][f][name]) or "none",
                ", ".join(q["answers_that_leave_a_policy_standing"][f][name]) or "none",
            ]
            for f in POLICIES
            for name in POLICIES[f]
        ],
    )
    out += [
        "",
        "## 5. Limits",
        "",
        "- The gap audit reads only the lines the two packets quote. A text neither packet "
        "found is not counted as a gap.",
        "- The patterns that find an act, a delegation or an article reference are fixed strings "
        "of the wording read; a reference phrased another way is missed.",
        "- A prototype is compared with the packets on their probes and on `dev` and `val_cal`. "
        "This script runs no test against a patched copy. One run of a fixed list of test files "
        "against each patch is recorded in `docs/LEGAL_L234_PROTOTYPE_TESTS.md`; the full suite "
        "was not run against any.",
        "- `test_frozen` was not built. What a patch moves there is not known; for L2 and L3 the "
        "source reach of D128 says no generator emits the pairs on any split.",
        "- The questions were written by an engineer and read by no professional.",
        "",
        "## 6. Reversal",
        "",
        "To remove this: delete `scripts/legal_l234_review_evidence.py`,",
        "`tests/test_legal_l234_review_evidence.py`, `data/legal_prototypes/`,",
        "`data/manifests/legal_l234_review_evidence.json`, this file,",
        "`docs/LEGAL_L234_PERGUNTAS_AO_REVISOR.md`, `scripts/legal_l234_prototype_tests.py` with",
        "its test, manifest and document, the four `Makefile` targets, the row in `AGENTS.md`,",
        "the line under issue 32 and D151. Nothing else reads them.",
        "",
    ]
    return "\n".join(out)


def render_pt(m: dict[str, Any]) -> str:
    q = m["questions"]
    titles = {
        "L2": "L2. IPI mantido para produto da Zona Franca de Manaus e Imposto Seletivo na mesma operação",
        "L3": "L3. Exportação de bem mineral extraído e Imposto Seletivo",
        "L4": "L4. Crédito da etapa anterior negado em aquisição de uso ou consumo pessoal, até 2026",
    }
    out = [
        "# Perguntas ao revisor tributário: achados L2, L3 e L4",
        "",
        "Gerado por `scripts/legal_l234_review_evidence.py` (`make legal-l234-evidence`) a partir de",
        "`data/manifests/legal_l234_review_evidence.json`; não editar à mão. Registro:",
        f"`{DECISION}`, `ISSUES.md` item 32.",
        "",
        "Este documento não afirma o que a lei determina. As perguntas foram redigidas por um",
        "engenheiro e ainda não foram lidas por um profissional. Os trechos citados são as linhas",
        "das páginas do Planalto arquivadas no repositório, como lá estão; nenhum foi digitado.",
        "As perguntas não fazem parte do pacote de revisão cega (`data/manifests/review_pack/`),",
        "que não foi alterado, e nenhuma resposta está no repositório.",
        "",
        "Como responder: marque uma alternativa por pergunta, indique o dispositivo (ato, artigo,",
        "parágrafo, inciso) que sustenta a resposta e, se nenhuma alternativa servir, escreva a",
        "sua. Uma resposta não altera o benchmark por si: a decisão é do responsável pelo projeto,",
        "em registro datado.",
        "",
    ]
    for finding, title in titles.items():
        out += [f"## {title}", ""]
        for row in q["questions"]:
            if row["finding"] != finding:
                continue
            out += [f"### {row['id']}", "", row["pt"], ""]
            if row["rests_on"]:
                out += ["Texto arquivado:", ""]
                for line in row["rests_on"]:
                    out += [f"- `{line['label']}` (`{line['page']}`)", f"  > {line['line']}"]
                out.append("")
            for key, ans in row["answers"].items():
                out.append(f"- ( ) ({key}) {ans['pt']}")
            out += ["- ( ) Outra resposta:", "", "Dispositivo:", ""]
    out += [
        "## Folha de respostas da pergunta L4-4",
        "",
        "Itens de `dev` e `val_cal` cujo gabarito muda com o indicador `is_personal_consumption`. "
        "Os itens de `test_frozen` não foram gerados e não são conhecidos.",
        "",
    ]
    out += _table(
        [
            "Item",
            "Data",
            "Regime",
            "Tipo",
            "Tributo da etapa anterior",
            "Crédito no gabarito",
            "Crédito sem o indicador",
            "Tributo principal no gabarito",
            "Tributo principal sem o indicador",
            "Certo: gabarito / sem o indicador / indeterminável",
        ],
        [
            [
                f"`{r['task_id']}`",
                r["as_of"],
                f"`{r['regime']}`",
                f"`{r['operation_kind']}`",
                r["prior_stage_tax_paid_brl"],
                r["gold_recoverable_credit_brl"],
                r["credit_with_the_flag_false_brl"],
                r["gold_primary_tax_brl"],
                r["primary_tax_with_the_flag_false_brl"],
                "",
            ]
            for s in SPLITS
            for r in q["l4_answer_sheet"][s]
        ],
    )
    out.append("")
    return "\n".join(out)


def _serialized(m: dict[str, Any]) -> str:
    return json.dumps(m, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    manifest = build()
    wanted = {OUT: _serialized(manifest), DOC: render(manifest), DOC_PT: render_pt(manifest)}
    if args.check:
        stale = [
            str(p.relative_to(ROOT))
            for p, text in wanted.items()
            if not p.is_file() or p.read_text("utf-8") != text
        ]
        for name in stale:
            print(f"legal-l234-evidence: {name} is not what the tree produces", file=sys.stderr)
        if stale:
            print("legal-l234-evidence: run `make legal-l234-evidence`", file=sys.stderr)
            return 1
        print(f"legal-l234-evidence: {len(wanted)} files are of this tree; nothing decided")
        return 0
    for path, text in wanted.items():
        path.write_text(text, "utf-8")
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
