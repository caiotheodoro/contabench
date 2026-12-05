"""The operator decision register: every question the tree leaves to the operator across
D148 to D152 and issues 16, 21, 22, 25, 31 and 32, in one file, each with the committed state
that says it is undecided, what it waits on, what an answer touches, and how an answer is
recorded (DECISIONS.md D171).

Reads committed files only. Calls no model, fetches nothing, builds no `test_frozen` item,
signs nothing and decides nothing: the hand-kept specification
(`data/operator/decision_register.json`) carries `decision: null` in every row, and this
script refuses the tree when a row and the tree disagree.

    build [--write]   compare (or rewrite) data/manifests/operator_decision_register.json and
                      the generated block of docs/OPERATOR_DECISION_REGISTER.md; exit 1 on a
                      difference or on a refusal
    status            one line per row and per refusal; exit 2 when anything is refused

What is refused:
  - a row that says decided with no dated entry, with an entry `DECISIONS.md` does not have,
    with nothing in the tree that moved, or while a row it waits on is undecided;
  - a row that says undecided while a state it names has moved, a signing line stands on one
    of its gates, or the sentence it rests on is gone;
  - a choice of a committed record, a question of a packet or an operator decision gate of
    the closure matrix under the issues in scope that no row names;
  - a sentence of the tracked prose that says the operator or owner decided, signed,
    chose, approved or authorized something and is not on the hand-kept list of such sentences with a reason.

The prose reader is a list of patterns, not a reader of meaning. What it misses is listed in
the manifest under `limits`.
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SPEC_REL = "data/operator/decision_register.json"
OUT_REL = "data/manifests/operator_decision_register.json"
DOC_REL = "docs/OPERATOR_DECISION_REGISTER.md"
MATRIX_REL = "data/manifests/closure_matrix.json"
ROADMAP_REL = "data/paper/paper_roadmap.json"
DECISIONS_REL = "DECISIONS.md"
ISSUES_REL = "ISSUES.md"
BEGIN = "<!-- BEGIN GENERATED: operator-decision-register -->"
END = "<!-- END GENERATED: operator-decision-register -->"
ENTRY = "D171"
OWNERS = ("operator", "owner")
INPUTS = ("professional", "reviewers", "outside_party")
RECORDED_BY = {
    "closure_signing_line": "a dated entry of DECISIONS.md carrying the signing line of the "
    "closure matrix for the gate (docs/CLOSURE_SIGNOFF_PACKETS.md)",
    "strict_json_signoff": "a dated entry carrying the strict-parsing signing line, and "
    "data/manifests/strict_json_signoff.json filled in by its own tool "
    "(docs/STRICT_JSON_MIGRATION.md)",
    "gb_renewal_record": "a dated entry, and data/manifests/gb_renewal_record.json filled in "
    "and held by make gb-renewal-record-check (docs/GB_RENEWAL_PROTOCOL.md); the record "
    "grants nothing",
    "authorization_line": "a dated entry carrying the authorization line read by "
    "contabench.frozen (docs/LEAK_PROBE_OPERATOR_PACKET.md)",
    "decision_entry": "a dated entry of DECISIONS.md that states the answer in words, with "
    "the edit it names made under that entry",
}

_HEADING = re.compile(r"^## \d{4}-\d{2}-\d{2} — (D\d{3}):", re.MULTILINE)
_ISSUE = re.compile(r"^## (\d+)\. ", re.MULTILINE)
_SENTENCE = re.compile(r"(?<=[.;:!?])\s+")

# A sentence that says a decision of the operator or owner exists. Each pattern needs the
# operator or owner as the one who acted; a passive with no agent ("X was decided") is not
# read (see limits).
_VERBS = (
    "decided|chose|chosen|signed|adopted|ruled|answered|approved|accepted|authorized|"
    "authorised|granted|picked|selected|settled|confirmed|waived|registered|enrolled"
)
_ROLE = r"(?:operator|owner)"
PROSE_PATTERNS = (
    rf"\bthe {_ROLE} (?:has |have |had )?(?:now |since |already )?(?:{_VERBS})\b",
    rf"\b(?:is|was|are|were|been|stands?) (?:now |already )?(?:{_VERBS}) by the {_ROLE}\b",
    rf"\bthe {_ROLE}'?s (?:decision|choice|signature|ruling|answer|sign-?off|approval|"
    r"authorization|grant) (?:is|was|stands|has been|have been|in D\d{3}|of D\d{3})\b",
    rf"\bsigned off by the {_ROLE}\b",
    rf"\b{_ROLE}-(?:decided|signed|approved|chosen|authorized)\b",
    r"\bo operador (?:já )?(?:decidiu|assinou|escolheu|autorizou|aprovou|adotou)\b",
)
# Words that make the sentence a statement about a decision not made, or not yet made.
PROSE_OPEN_WORDS = (
    "not|no|never|none|nothing|neither|nor|until|unless|if|when|whether|once|would|will|"
    "may|must|should|could|cannot|has to|have to|to be|open|owed|null|unsigned|stays?|"
    "remains?|waits?|pending|undecided|não|nenhum|nenhuma|se|quando|ainda"
)
_DECIDED = [re.compile(p, re.IGNORECASE) for p in PROSE_PATTERNS]
_OPEN = re.compile(rf"\b(?:{PROSE_OPEN_WORDS})\b", re.IGNORECASE)
PROSE_GLOBS = ("*.md", "docs/**/*.md", "paper/**/*.tex", "paper/**/*.md")

LIMITS = [
    "The register is a hand-kept list. That every question the tree leaves to the operator is "
    "in it is checked only where a committed file lists the questions: the choices of the "
    "two records, the questions of the review packet, the choices of the loss-profile "
    "packet, the findings of the legal evidence, and the operator decision gates of the "
    "closure matrix under the issues in scope. A question stated only in a sentence of an "
    "issue or an entry is in the register because someone read it.",
    "The prose reader is a list of patterns. It does not read a passive with no agent, a "
    "decision attributed to the owner, the author or a pronoun, a claim spread over two "
    "sentences, a table cell, a commit message, or a file that is not Markdown or a paper "
    "source. Any word of the open list anywhere in a sentence exempts the sentence, so a "
    "sentence that says one thing is decided and another is not is not flagged.",
    "A row counts as undecided on the committed states it names. A state that would move "
    "with a decision and is not named by its row is not watched by this file.",
    "The gate states are read from the committed closure matrix, which its own check holds to "
    "the tree; the signing lines are read from DECISIONS.md with the closure matrix's reader. "
    "The strict-parsing signing line and the authorization line are read by their own tools "
    "and are watched here through the records those tools hold.",
    "What an answer touches is given as pointers into the packets; this file computes none of "
    "it, and a packet that is wrong is wrong here too.",
    "A dependency is either read from the closure matrix or typed with the committed sentence "
    "it rests on; that the sentence means a dependency is a reading.",
    "The refusal of a decided row was exercised on scripted trees in memory only; no row has "
    "ever been decided, so no real decision has passed through this check.",
]


class RegisterError(Exception):
    pass


def _load(name: str) -> Any:
    path = ROOT / "scripts" / f"{name}.py"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class Tree:
    """The committed files, with an overlay in memory for the scripted refusal controls."""

    def __init__(self, root: Path = ROOT, overlay: dict[str, str] | None = None) -> None:
        self.root = root
        self.overlay = dict(overlay or {})
        self._names: list[str] | None = None

    def with_files(self, files: dict[str, str]) -> Tree:
        other = Tree(self.root, {**self.overlay, **files})
        other._names = self._names
        return other

    def read(self, rel: str) -> str | None:
        if rel in self.overlay:
            return self.overlay[rel]
        path = self.root / rel
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def json(self, rel: str) -> Any:
        text = self.read(rel)
        if text is None:
            raise RegisterError(f"{rel} is not in the tree")
        return json.loads(text)

    def prose_files(self) -> list[str]:
        if self._names is None:
            names: set[str] = set()
            tracked: list[str] | None = None
            if (self.root / ".git").exists():
                done = subprocess.run(
                    ["git", "ls-files", "-z"], cwd=self.root, capture_output=True, check=False
                )
                if done.returncode == 0:
                    tracked = done.stdout.decode("utf-8").split("\0")
            for pattern in PROSE_GLOBS:
                for path in self.root.glob(pattern):
                    rel = path.relative_to(self.root).as_posix()
                    if path.is_file() and (tracked is None or rel in tracked):
                        names.add(rel)
            self._names = sorted(names)
        return sorted(set(self._names) | {n for n in self.overlay if n.endswith((".md", ".tex"))})


def pointer(doc: Any, path: str) -> Any:
    for part in [p for p in path.strip("/").split("/") if p]:
        doc = doc[int(part)] if isinstance(doc, list) else doc[part]
    return doc


def load_spec(root: Path = ROOT) -> dict[str, Any]:
    return json.loads((root / SPEC_REL).read_text(encoding="utf-8"))


# --- reading the tree --------------------------------------------------------------------------


def _quote_held(tree: Tree, basis: dict[str, str]) -> bool:
    text = tree.read(basis["path"])
    return text is not None and basis["quote"] in text


def read_state(tree: Tree, state: dict[str, Any]) -> dict[str, Any]:
    """One committed fact a row rests on, and whether it still says undecided."""
    if state.get("absent"):
        try:
            pointer(tree.json(state["artifact"]), state["pointer"])
        except (KeyError, IndexError, TypeError):
            return {**state, "observed": "absent", "open": True}
        except (ValueError, RegisterError) as exc:
            return {**state, "observed": None, "open": False, "problem": f"unreadable: {exc!r}"}
        return {**state, "observed": "present", "open": False}
    if "pointer" in state:
        try:
            seen = pointer(tree.json(state["artifact"]), state["pointer"])
        except (KeyError, IndexError, TypeError, ValueError, RegisterError) as exc:
            return {**state, "observed": None, "open": False, "problem": f"unreadable: {exc!r}"}
        return {**state, "observed": seen, "open": seen == state["open_value"]}
    held = _quote_held(tree, state)
    return {**state, "observed": "sentence present" if held else "sentence absent", "open": held}


def read_options(tree: Tree, source: dict[str, Any], gates: dict[str, Any]) -> list[str]:
    if "gate" in source:
        return [o["id"] for o in gates[source["gate"]]["options"]]
    if "quotes" in source:
        missing = [
            q
            for q in source["quotes"]
            if not _quote_held(tree, {"path": source["path"], "quote": q})
        ]
        if missing:
            raise RegisterError(f"{source['path']} no longer holds {missing[0]!r}")
        return list(source["quotes"])
    seen = pointer(tree.json(source["artifact"]), source["pointer"])
    take = source.get("take", "values")
    if take == "keys":
        return list(seen)
    if take.startswith("field:"):
        return [row[take.split(":", 1)[1]] for row in seen]
    return [str(v) for v in seen]


def signatures(tree: Tree, gate_rows: list[dict[str, Any]]) -> dict[str, Any]:
    closure = _load("closure_matrix")
    return closure.read_signatures(tree.read(DECISIONS_REL) or "", gate_rows)["standing"]


def _closure_ancestors(gates: dict[str, Any], gid: str) -> set[str]:
    seen: set[str] = set()
    todo = list(gates[gid]["depends_on"]) if gid in gates else []
    while todo:
        g = todo.pop()
        if g in seen or g not in gates:
            continue
        seen.add(g)
        todo += gates[g]["depends_on"]
    return seen


def dependencies(spec: dict[str, Any], gates: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """For each row, the rows that come first: read from the closure matrix, or typed with a basis."""
    by_gate: dict[str, list[str]] = {}
    for row in spec["rows"]:
        for g in row["closure_gates"]:
            by_gate.setdefault(g, []).append(row["id"])
    out: dict[str, list[dict[str, Any]]] = {}
    for row in spec["rows"]:
        found: dict[str, dict[str, Any]] = {}
        for g in row["closure_gates"]:
            for up in sorted(_closure_ancestors(gates, g)):
                for other in by_gate.get(up, []):
                    if other != row["id"] and other not in found:
                        found[other] = {"row": other, "from": "closure_matrix", "through": [g, up]}
        for typed in row.get("depends_on", []):
            found.setdefault(
                typed["row"], {"row": typed["row"], "from": "typed", "basis": typed["basis"]}
            )
        out[row["id"]] = [found[k] for k in sorted(found)]
    return out


def layers(deps: dict[str, list[dict[str, Any]]]) -> dict[str, int] | None:
    level: dict[str, int] = {}
    left = dict(deps)
    while left:
        ready = [r for r, d in left.items() if all(x["row"] in level for x in d)]
        if not ready:
            return None
        for r in ready:
            level[r] = max((level[x["row"]] + 1 for x in left[r]), default=0)
            del left[r]
    return level


# --- prose ---------------------------------------------------------------------------------------


def _sentences(text: str, rel: str) -> list[tuple[int, str]]:
    if rel == DOC_REL and BEGIN in text and END in text:
        head, rest = text.split(BEGIN, 1)
        text = head + "\n" * rest.split(END, 1)[0].count("\n") + rest.split(END, 1)[1]
    out = []
    for n, line in enumerate(text.split("\n"), 1):
        for s in _SENTENCE.split(line):
            if s.strip():
                out.append((n, s.strip()))
    return out


def implies_a_decision(sentence: str) -> bool:
    return any(p.search(sentence) for p in _DECIDED) and not _OPEN.search(sentence)


def prose_flags(tree: Tree) -> list[dict[str, Any]]:
    flags = []
    for rel in tree.prose_files():
        text = tree.read(rel)
        if text is None or "perator" not in text and "perador" not in text:
            continue
        for line, sentence in _sentences(text, rel):
            if implies_a_decision(sentence):
                flags.append({"path": rel, "line": line, "sentence": sentence})
    return flags


# --- the check -----------------------------------------------------------------------------------


def problems(spec: dict[str, Any], tree: Tree) -> list[str]:
    out: list[str] = []
    matrix = tree.json(MATRIX_REL)
    gates = {g["id"]: g for g in matrix["gates"]}
    decisions = tree.read(DECISIONS_REL) or ""
    heads = set(_HEADING.findall(decisions))
    issues = {int(n) for n in _ISSUE.findall(tree.read(ISSUES_REL) or "")}
    rows = spec["rows"]
    ids = [r["id"] for r in rows]
    out += [f"row {i} appears twice" for i in sorted({i for i in ids if ids.count(i) > 1})]
    known = set(ids)
    standing = signatures(tree, matrix["gates"])
    deps = dependencies(spec, gates)

    for row in rows:
        rid = row["id"]
        if row["owner"] not in OWNERS:
            out.append(f"{rid}: owner {row['owner']!r} is not one of {OWNERS}")
        out += [
            f"{rid}: unknown input {i!r}"
            for i in row.get("needs_input_from", [])
            if i not in INPUTS
        ]
        if row["issue"] not in issues:
            out.append(f"{rid}: ISSUES.md has no issue {row['issue']}")
        out += [f"{rid}: DECISIONS.md has no entry {e}" for e in row["entries"] if e not in heads]
        if row["recorded_by"] not in RECORDED_BY:
            out.append(f"{rid}: unknown way of recording {row['recorded_by']!r}")
        if row.get("packet") and tree.read(row["packet"]) is None:
            out.append(f"{rid}: packet {row['packet']} is not in the tree")
        for g in row["closure_gates"]:
            if g not in gates:
                out.append(f"{rid}: no closure gate {g}")
            elif gates[g]["owner"] not in OWNERS:
                out.append(f"{rid}: closure gate {g} is not a gate of the operator or owner")
        if not row["closure_gates"] and not row.get("no_gate_because"):
            out.append(f"{rid}: neither a closure gate nor a reason there is none")
        if not row["null_states"]:
            out.append(f"{rid}: no committed state says it is undecided")
        for typed in row.get("depends_on", []):
            if typed["row"] not in known:
                out.append(f"{rid}: depends on unknown row {typed['row']}")
            if not _quote_held(tree, typed["basis"]):
                out.append(
                    f"{rid}: the sentence its dependency on {typed['row']} rests on is not in {typed['basis']['path']}"
                )
        for c in row["consequences"]:
            try:
                if "pointer" in c:
                    pointer(tree.json(c["path"]), c["pointer"])
                elif "quote" in c and not _quote_held(tree, c):
                    out.append(f"{rid}: consequence sentence is not in {c['path']}")
                elif tree.read(c["path"]) is None:
                    out.append(f"{rid}: consequence file {c['path']} is not in the tree")
            except (KeyError, IndexError, TypeError, ValueError, RegisterError):
                out.append(
                    f"{rid}: consequence pointer {c['path']}#{c.get('pointer')} does not resolve"
                )
        if not row["consequences"]:
            out.append(f"{rid}: no consequence is named")
        try:
            options = read_options(tree, row["options"], gates)
            if not options:
                out.append(f"{rid}: no option is listed where the row points")
        except (KeyError, IndexError, TypeError, ValueError, RegisterError) as exc:
            out.append(f"{rid}: options do not resolve: {exc}")
            options = []

        states = [read_state(tree, s) for s in row["null_states"]]
        signed = {
            g: standing[g]["choice"]
            for g in row["closure_gates"]
            if "choice" in standing.get(g, {})
        }
        moved = [s for s in states if not s["open"]]
        if row["decision"] is None:
            if row.get("decided_by") is not None:
                out.append(f"{rid}: undecided and names the entry {row['decided_by']}")
            for s in moved:
                where = s["artifact"] + "#" + s["pointer"] if "pointer" in s else s["path"]
                out.append(
                    f"{rid}: the register says undecided and {where} no longer says so "
                    f"(observed {s['observed']!r}); a decision is recorded in the register by a dated entry, or the state is put back"
                )
            for g, sig in signed.items():
                out.append(
                    f"{rid}: the register says undecided and a signing line of {sig['entry']} stands on {g}"
                )
            for g in row["closure_gates"]:
                if g in gates and gates[g]["state"] != "open":
                    out.append(
                        f"{rid}: the register says undecided and the closure matrix has {g} {gates[g]['state']}"
                    )
        else:
            by = row.get("decided_by")
            if not isinstance(by, str) or not re.fullmatch(r"D\d{3}", by):
                out.append(f"{rid}: decided, and no entry of DECISIONS.md is named")
            elif by not in heads:
                out.append(f"{rid}: decided by {by}, and DECISIONS.md has no entry {by}")
            elif int(by[1:]) <= int(ENTRY[1:]):
                out.append(
                    f"{rid}: decided by {by}, which is not after {ENTRY}, when every row was undecided"
                )
            if options and row["decision"] not in options and row["decision"] != "stated_in_entry":
                out.append(f"{rid}: {row['decision']!r} is not an option the row lists")
            by_entry = [g for g, sig in signed.items() if sig["entry"] == by]
            if not moved and not by_entry:
                out.append(
                    f"{rid}: decided, and nothing in the tree moved: every state it names still says undecided and no signing line of {by} stands on a gate of the row"
                )
            for d in deps[rid]:
                other = next((r for r in rows if r["id"] == d["row"]), None)
                if other is not None and other["decision"] is None:
                    out.append(f"{rid}: decided while {d['row']}, which comes first, is undecided")

    for joint in spec.get("decided_together", []):
        out += [f"decided_together: unknown row {r}" for r in joint["rows"] if r not in known]
        if not _quote_held(tree, joint["basis"]):
            out.append(
                f"decided_together {joint['rows']}: its sentence is not in {joint['basis']['path']}"
            )
        said = {r["decision"] is None for r in rows if r["id"] in joint["rows"]}
        if len(said) > 1:
            out.append(f"decided_together {joint['rows']}: some are decided and some are not")
    if layers(deps) is None:
        out.append("the dependencies between rows form a cycle")

    out += coverage_problems(spec, tree, gates)
    out += prose_problems(spec, tree)
    return out


def coverage(spec: dict[str, Any], tree: Tree, gates: dict[str, Any]) -> dict[str, Any]:
    """What committed files list as open questions, and which row names each."""
    rows = spec["rows"]
    lists = []
    for src in spec["question_lists"]:
        names = read_options(tree, src, gates)
        named = {r["question_key"]: r["id"] for r in rows if r.get("question_list") == src["id"]}
        lists.append({
            "id": src["id"],
            "read_from": src["artifact"] + "#" + src["pointer"],
            "questions": {n: named.get(n) for n in names},
            "rows_naming_a_question_not_listed": sorted(
                r for k, r in named.items() if k not in names
            ),
        })  # fmt: skip
    in_rows = {g for r in rows for g in r["closure_gates"]}
    scope = set(spec["issues_in_scope"])
    decision_gates = [g for g in gates.values() if g["kind"] == "decision" and g["owner"] in OWNERS]
    return {
        "question_lists": lists,
        "closure_gates_in_scope_without_a_row": sorted(
            g["id"] for g in decision_gates if g.get("issue") in scope and g["id"] not in in_rows
        ),
        "operator_decision_gates_outside_the_scope": [
            {"gate": g["id"], "issue": g.get("issue"), "state": g["state"],
             "binding_stage": g["binding_stage"], "title": g["title"]}
            for g in decision_gates if g.get("issue") not in scope and g["id"] not in in_rows
        ],
    }  # fmt: skip


def coverage_problems(spec: dict[str, Any], tree: Tree, gates: dict[str, Any]) -> list[str]:
    out = []
    try:
        cov = coverage(spec, tree, gates)
    except (KeyError, IndexError, TypeError, ValueError, RegisterError) as exc:
        return [f"a list of questions does not resolve: {exc!r}"]
    for lst in cov["question_lists"]:
        out += [
            f"{lst['read_from']} lists {q!r} and no row of the register names it"
            for q, row in lst["questions"].items() if row is None
        ]  # fmt: skip
        out += [
            f"{r}: names a question {lst['read_from']} does not list"
            for r in lst["rows_naming_a_question_not_listed"]
        ]
    out += [
        f"closure gate {g} is an operator decision under an issue in scope and no row names it"
        for g in cov["closure_gates_in_scope_without_a_row"]
    ]
    return out


def roadmap_records(spec: dict[str, Any], tree: Tree) -> list[dict[str, Any]]:
    """The operator records of the paper roadmap, each with the row that watches the same state."""
    watched = {
        (s["artifact"], s["pointer"]): r["id"]
        for r in spec["rows"] for s in r["null_states"] if "pointer" in s
    }  # fmt: skip
    out = []
    for rec in tree.json(ROADMAP_REL)["operator_records"]:
        seen = pointer(tree.json(rec["artifact"]), rec["pointer"])
        out.append({
            "id": rec["id"], "issue": rec["issue"], "artifact": rec["artifact"],
            "pointer": rec["pointer"], "open": seen == rec["open_value"],
            "row": watched.get((rec["artifact"], rec["pointer"])),
        })  # fmt: skip
    return out


def prose_problems(spec: dict[str, Any], tree: Tree) -> list[str]:
    out = []
    flags = prose_flags(tree)
    waived = {(w["path"], w["sentence"]) for w in spec["prose_waivers"]}
    for f in flags:
        if (f["path"], f["sentence"]) not in waived:
            out.append(
                f"{f['path']}:{f['line']}: the sentence says the operator or owner decided something, and every row of the register is undecided or the sentence is not on the list: {f['sentence'][:160]!r}"
            )
    seen = {(f["path"], f["sentence"]) for f in flags}
    out += [
        f"prose_waivers: {w['path']} no longer holds the sentence {w['sentence'][:80]!r}"
        for w in spec["prose_waivers"] if (w["path"], w["sentence"]) not in seen
    ]  # fmt: skip
    out += [
        f"prose_waivers: no reason for {w['sentence'][:80]!r}"
        for w in spec["prose_waivers"]
        if not w.get("reason")
    ]
    return out


# --- scripted refusals ---------------------------------------------------------------------------

_SCRIPTED_ENTRY = "\n## 2099-01-01 — D9{n:02d}: A scripted entry of the controls\n\n{body}\n"


def _first(spec: dict[str, Any], test: Any) -> dict[str, Any]:
    return next(r for r in spec["rows"] if test(r))


def controls(spec: dict[str, Any], tree: Tree) -> list[dict[str, Any]]:
    """Scripted trees and registers, in memory. Each has to be refused for the reason named, or stand."""
    closure = _load("closure_matrix")
    base = problems(spec, tree)
    decisions = tree.read(DECISIONS_REL) or ""
    pointed = _first(
        spec,
        lambda r: any("pointer" in s and s.get("open_value", 0) is None for s in r["null_states"]),
    )
    state = next(
        s for s in pointed["null_states"] if "pointer" in s and s.get("open_value", 0) is None
    )
    gated = _first(spec, lambda r: r["closure_gates"] and r["options"].get("gate"))
    gate = gated["closure_gates"][0]
    option = tree.json(MATRIX_REL)["gates"]
    option = next(g for g in option if g["id"] == gate)["options"][0]["id"]
    quoted = _first(spec, lambda r: any("quote" in s for s in r["null_states"]))
    quote = next(s for s in quoted["null_states"] if "quote" in s)
    listed = _first(spec, lambda r: r.get("question_list"))
    dependent = next(
        (
            r
            for r, d in dependencies(
                spec, {g["id"]: g for g in tree.json(MATRIX_REL)["gates"]}
            ).items()
            if d
        ),
        None,
    )

    def edited(change: Any) -> dict[str, Any]:
        other = copy.deepcopy(spec)
        change(other)
        return other

    def row_of(s: dict[str, Any], rid: str) -> dict[str, Any]:
        return next(r for r in s["rows"] if r["id"] == rid)

    def moved_json() -> Tree:
        doc = tree.json(state["artifact"])
        parts = [p for p in state["pointer"].strip("/").split("/") if p]
        at = doc
        for p in parts[:-1]:
            at = at[p]
        at[parts[-1]] = "a_value_nobody_chose"
        return tree.with_files({state["artifact"]: json.dumps(doc)})

    signed_text = decisions + _SCRIPTED_ENTRY.format(
        n=1, body=f"{closure.SIGN}: D901 {gate}={option}"
    )
    signed = tree.with_files({DECISIONS_REL: signed_text})
    plain = tree.with_files(
        {DECISIONS_REL: decisions + _SCRIPTED_ENTRY.format(n=1, body="Nothing is signed here.")}
    )

    def decide(rid: str, by: str | None, value: str = "stated_in_entry") -> Any:
        def change(s: dict[str, Any]) -> None:
            r = row_of(s, rid)
            r["decision"], r["decided_by"] = value, by
            for j in s.get("decided_together", []):
                if rid in j["rows"]:
                    j["rows"] = [rid]

        return change

    def dropped_quote() -> Tree:
        text = tree.read(quote["path"]) or ""
        return tree.with_files(
            {quote["path"]: text.replace(quote["quote"], "The matter is settled.")}
        )

    def planted(sentence: str, rel: str = "README.md") -> Tree:
        return tree.with_files({rel: (tree.read(rel) or "") + "\n\n" + sentence + "\n"})

    def more_questions() -> Tree:
        src = next(q for q in spec["question_lists"] if q["id"] == listed["question_list"])
        doc = tree.json(src["artifact"])
        at = pointer(doc, src["pointer"])
        if isinstance(at, dict):
            at["a_question_added_later"] = None
        else:
            at.append({**at[0], src["take"].split(":", 1)[1]: "a_question_added_later"})
        return tree.with_files({src["artifact"]: json.dumps(doc)})

    def cycle(s: dict[str, Any]) -> None:
        a, b = s["rows"][0], s["rows"][1]
        basis = {"path": DECISIONS_REL, "quote": "# contabench — Decisions Log"}
        a.setdefault("depends_on", []).append({"row": b["id"], "basis": basis})
        b.setdefault("depends_on", []).append({"row": a["id"], "basis": basis})

    cases: list[tuple[str, dict[str, Any], Tree, str | None]] = [
        ("the tree and the register as committed", spec, tree, None),
        ("a row decided with no entry named", edited(decide(pointed["id"], None)), tree, "no entry of DECISIONS.md is named"),
        ("a row decided by an entry DECISIONS.md does not have", edited(decide(pointed["id"], "D901")), tree, "has no entry D901"),
        ("a row decided by an entry written before the register", edited(decide(pointed["id"], "D148")), tree, "is not after"),
        ("a row decided by an entry that exists while nothing in the tree moved", edited(decide(pointed["id"], "D901")), plain, "nothing in the tree moved"),
        ("a row decided for an option nobody offered", edited(decide(gated["id"], "D901", "an_option_nobody_offered")), signed, "is not an option the row lists"),
        ("a record filled in while the register says undecided", spec, moved_json(), "no longer says so"),
        ("a signing line standing on a gate while the register says undecided", spec, signed, "a signing line of D901 stands on"),
        ("the sentence a row rests on is gone", spec, dropped_quote(), "no longer says so"),
        ("a record gains a choice no row names", spec, more_questions(), "no row of the register names it"),
        ("a row names a gate the closure matrix does not have", edited(lambda s: row_of(s, gated["id"])["closure_gates"].append("no-such-gate")), tree, "no closure gate no-such-gate"),
        ("a row is removed and its gate is left with no row", edited(lambda s: s["rows"].remove(row_of(s, quoted["id"])) if False else s["rows"].__setitem__(slice(None), [r for r in s["rows"] if gate not in r["closure_gates"]])), tree, "no row names it"),
        ("two rows wait on each other", edited(cycle), tree, "form a cycle"),
        ("a row with no consequence named", edited(lambda s: row_of(s, pointed["id"]).__setitem__("consequences", [])), tree, "no consequence is named"),
        ("a row with no state that says undecided", edited(lambda s: row_of(s, pointed["id"]).__setitem__("null_states", [])), tree, "no committed state says it is undecided"),
        ("prose: the operator decided", spec, planted("The operator decided the type of an amount in D901."), "says the operator or owner decided something"),
        ("prose: the owner decided", spec, planted("The owner decided the mutation-report policy in D901."), "says the operator or owner decided something"),
        ("prose: signed by the operator", spec, planted("The loss profiles were signed by the operator.", "docs/LOSS_PROFILES.md"), "says the operator or owner decided something"),
        ("prose: the operator's decision is", spec, planted("The operator's decision is recorded in D901.", "ISSUES.md"), "says the operator or owner decided something"),
        ("prose: in Portuguese", spec, planted("O operador decidiu a política do par.", "docs/LEGAL_L234_PERGUNTAS_AO_REVISOR.md"), "says the operator or owner decided something"),
        ("prose: a sentence that says nothing is decided", spec, planted("The operator has not decided the type of an amount, and no entry signs it."), None),
        ("prose: a waiver whose sentence is gone", edited(lambda s: s["prose_waivers"].append({"path": "README.md", "sentence": "The operator approved a thing nobody wrote.", "reason": "scripted"})), tree, "no longer holds the sentence"),
    ]  # fmt: skip
    absent = next((st for r in spec["rows"] for st in r["null_states"] if st.get("absent")), None)
    if absent is not None:
        doc = tree.json(absent["artifact"])
        parts = [p for p in absent["pointer"].strip("/").split("/") if p]
        at = pointer(doc, "/" + "/".join(parts[:-1]))
        if isinstance(at, list):
            at.append({"n": "a_record_nobody_wrote"})
        else:
            at[parts[-1]] = "a_record_nobody_wrote"
        cases.append((
            "a record appears where the register says none is while undecided",
            spec,
            tree.with_files({absent["artifact"]: json.dumps(doc)}),
            "no longer says so",
        ))  # fmt: skip
    if dependent is not None:
        cases.append((
            "a row decided while a row that comes first is undecided",
            edited(decide(dependent, "D901")),
            tree.with_files({DECISIONS_REL: signed_text}),
            "which comes first, is undecided",
        ))  # fmt: skip
    out = []
    for name, s, t, expected in cases:
        new = [p for p in problems(s, t) if p not in base]
        hit = [p for p in new if expected and expected in p]
        ok = (not new) if expected is None else bool(hit)
        out.append({
            "control": name, "has_to_be_refused": expected is not None,
            "refused": bool(new), "reason_expected": expected,
            "reason_given": (hit or new or [None])[0], "as_expected": ok,
        })  # fmt: skip
    return out


# --- output --------------------------------------------------------------------------------------


def evaluate(spec: dict[str, Any], tree: Tree) -> dict[str, Any]:
    matrix = tree.json(MATRIX_REL)
    gates = {g["id"]: g for g in matrix["gates"]}
    standing = signatures(tree, matrix["gates"])
    deps = dependencies(spec, gates)
    level = layers(deps) or {}
    refusals = problems(spec, tree)
    rows = []
    for row in spec["rows"]:
        try:
            options = read_options(tree, row["options"], gates)
        except (KeyError, IndexError, TypeError, ValueError, RegisterError):
            options = []
        rows.append({
            "id": row["id"], "group": row["group"], "issue": row["issue"],
            "entries": row["entries"], "question": row["question"], "owner": row["owner"],
            "question_list": row.get("question_list"), "question_key": row.get("question_key"),
            "needs_input_from": row.get("needs_input_from", []),
            "decision": row["decision"], "decided_by": row.get("decided_by"),
            "options": options, "options_read_from": row["options"],
            "null_states": [read_state(tree, s) for s in row["null_states"]],
            "closure_gates": [
                {"gate": g, "state": gates[g]["state"], "stage": gates[g]["binding_stage"],
                 "signature": standing.get(g), "waits_on": gates[g]["open_dependencies"],
                 "blocks": gates[g]["blocks"]}
                for g in row["closure_gates"] if g in gates
            ],
            "no_gate_because": row.get("no_gate_because"),
            "comes_after": deps[row["id"]],
            "layer": level.get(row["id"]),
            "consequences": row["consequences"],
            "recorded_by": row["recorded_by"], "packet": row.get("packet"),
        })  # fmt: skip
    ctl = controls(spec, tree)
    flags = prose_flags(tree)
    return {
        "what": "Every question the tree leaves to the operator across D148 to D152 and issues "
        + ", ".join(str(i) for i in spec["issues_in_scope"])
        + ": the committed state that says each is undecided, what it waits on, what an "
        "answer touches and how it is recorded. Written by scripts/operator_decisions.py "
        "from data/operator/decision_register.json and committed files. It decides nothing.",
        "decision": f"DECISIONS.md {ENTRY}",
        "calls_no_model": True,
        "builds_no_test_frozen_item": True,
        "decides": [r["id"] for r in rows if r["decision"] is not None],
        "recommends": [],
        "n_rows": len(rows),
        "n_undecided": sum(r["decision"] is None for r in rows),
        "n_decided": sum(r["decision"] is not None for r in rows),
        "refused": bool(refusals),
        "refusals": refusals,
        "issues_in_scope": spec["issues_in_scope"],
        "entries_in_scope": spec["entries_in_scope"],
        "ways_of_recording": RECORDED_BY,
        "rows": rows,
        "decided_together": spec.get("decided_together", []),
        "order": [
            {"layer": n, "rows": sorted(r for r, v in level.items() if v == n)}
            for n in sorted(set(level.values()))
        ],
        "coverage": coverage(spec, tree, gates),
        "paper_roadmap_operator_records": roadmap_records(spec, tree),
        "prose": {
            "globs": list(PROSE_GLOBS),
            "patterns": list(PROSE_PATTERNS),
            "words_that_exempt_a_sentence": PROSE_OPEN_WORDS.split("|"),
            "sentences_flagged": len(flags),
            "sentences_flagged_and_not_listed": sum(
                (f["path"], f["sentence"]) not in {(w["path"], w["sentence"]) for w in spec["prose_waivers"]}
                for f in flags
            ),
            "listed": spec["prose_waivers"],
        },
        "controls": ctl,
        "n_controls": len(ctl),
        "n_controls_as_expected": sum(c["as_expected"] for c in ctl),
        "limits": LIMITS,
    }  # fmt: skip


def render(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _option(text: str) -> str:
    return f"`{_cell(text)}`" if "`" not in text else f"“{_cell(text)}”"


def _state_cell(s: dict[str, Any]) -> str:
    if "pointer" in s:
        if s.get("absent"):
            return f"`{s['artifact']}` has no `{s['pointer']}`"
        return f"`{s['artifact']}` `{s['pointer']}` is `{json.dumps(s['observed'])}`"
    return f'`{s["path"]}` still says: "{s["quote"]}"'


def block(m: dict[str, Any]) -> str:
    out = [
        f"**{m['n_rows']} questions, {m['n_undecided']} undecided, {m['n_decided']} decided.** "
        + ("Nothing is refused on this tree." if not m["refused"] else f"REFUSED on {len(m['refusals'])} points, listed below."),
        "",
    ]  # fmt: skip
    out += [f"- REFUSED: {_cell(r)}" for r in m["refusals"]]
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in m["rows"]:
        groups.setdefault(r["group"], []).append(r)
    for group, rows in groups.items():
        out += ["", f"### {group}", ""]
        for r in rows:
            who = r["owner"] + (
                ", with an answer from: " + ", ".join(r["needs_input_from"])
                if r["needs_input_from"]
                else ""
            )
            out += [
                f"#### `{r['id']}`",
                "",
                f"- **Question:** {r['question']} (issue {r['issue']}; {', '.join(r['entries'])})",
                f"- **Decision:** `{json.dumps(r['decision'])}`; decided by `{json.dumps(r['decided_by'])}`. Whose: {who}.",
                "- **Options the tree lists:** " + ", ".join(_option(o) for o in r["options"]),
                "- **What says it is undecided:** " + "; ".join(_state_cell(s) for s in r["null_states"]),
            ]  # fmt: skip
            if r["closure_gates"]:
                out.append("- **Closure gates:** " + "; ".join(
                    f"`{g['gate']}` is {g['state']}, stage `{g['stage']}`"
                    + (", waits on " + ", ".join(f"`{w}`" for w in g["waits_on"]) if g["waits_on"] else "")
                    + (", blocks " + ", ".join(f"`{b}`" for b in g["blocks"]) if g["blocks"] else "")
                    for g in r["closure_gates"]
                ))  # fmt: skip
            else:
                out.append(f"- **No closure gate:** {r['no_gate_because']}")
            if r["comes_after"]:
                out.append("- **Comes after:** " + "; ".join(
                    f"`{d['row']}` (" + ("closure matrix, " + " after ".join(f"`{g}`" for g in d["through"]) if d["from"] == "closure_matrix" else f"`{d['basis']['path']}`: \"{d['basis']['quote']}\"") + ")"
                    for d in r["comes_after"]
                ))  # fmt: skip
            out.append("- **What an answer touches:** " + "; ".join(
                _cell(c["what"]) + " (`" + c["path"] + (f"` `{c['pointer']}`" if "pointer" in c else "`") + ")"
                for c in r["consequences"]
            ))  # fmt: skip
            out.append(
                f"- **Recorded by:** {m['ways_of_recording'][r['recorded_by']]}."
                + (f" Packet: `{r['packet']}`." if r["packet"] else "")
            )
            out.append("")
    out += ["### Answered in one entry", ""]
    out += [
        "- " + ", ".join(f"`{r}`" for r in j["rows"]) + f": `{j['basis']['path']}` says \"{_cell(j['basis']['quote'])}\""
        for j in m["decided_together"]
    ]  # fmt: skip
    out += ["", "### Order", ""]
    out += [f"- Layer {o['layer']}: " + ", ".join(f"`{r}`" for r in o["rows"]) for o in m["order"]]
    cov = m["coverage"]
    out += ["", "### What the committed lists of questions hold, and the row for each", ""]
    for lst in cov["question_lists"]:
        out.append(
            f"- `{lst['read_from']}`: "
            + ", ".join(f"`{q}` → `{r}`" for q, r in lst["questions"].items())
        )
    out += ["", "### Operator decision gates of the closure matrix outside the issues in scope", "",
            "Read from the closure matrix and not detailed here; `docs/CLOSURE_SIGNOFF_PACKETS.md` has each.", "",
            "| Gate | Issue | State | Stage |", "|---|---|---|---|"]  # fmt: skip
    out += [
        f"| `{g['gate']}` | {g['issue']} | {g['state']} | `{g['stage'] if 'stage' in g else g['binding_stage']}` |"
        for g in cov["operator_decision_gates_outside_the_scope"]
    ]
    out += [
        "",
        "### Operator records of the paper roadmap",
        "",
        "| Record | Issue | Still open | Row here |",
        "|---|---|---|---|",
    ]
    out += [
        f"| `{r['id']}` | {r['issue']} | {'yes' if r['open'] else 'NO'} | {'`' + r['row'] + '`' if r['row'] else 'none; outside the scope'} |"
        for r in m["paper_roadmap_operator_records"]
    ]
    p = m["prose"]
    out += ["", "### Sentences that say the operator acted", "",
            f"{p['sentences_flagged']} flagged, {p['sentences_flagged_and_not_listed']} not on the list. The listed ones, each with why it is not a decision of a row:", ""]  # fmt: skip
    out += [
        f'- `{w["path"]}`: "{_cell(w["sentence"])}" — {_cell(w["reason"])}' for w in p["listed"]
    ]
    out += ["", "### Refusals tried on scripted trees", "",
            f"{m['n_controls_as_expected']} of {m['n_controls']} behaved as expected.", "",
            "| Scripted case | Has to be refused | Refused | As expected |", "|---|---|---|---|"]  # fmt: skip
    out += [
        f"| {_cell(c['control'])} | {'yes' if c['has_to_be_refused'] else 'no'} | {'yes' if c['refused'] else 'no'} | {'yes' if c['as_expected'] else 'NO'} |"
        for c in m["controls"]
    ]
    out += ["", "### Limits", ""]
    out += [f"{n}. {_cell(text)}" for n, text in enumerate(m["limits"], 1)]
    return "\n".join(out) + "\n"


def outputs(root: Path = ROOT) -> tuple[dict[str, str], dict[str, Any]]:
    tree = Tree(root)
    m = evaluate(load_spec(root), tree)
    doc = tree.read(DOC_REL) or ""
    if BEGIN not in doc or END not in doc:
        raise RegisterError(f"{DOC_REL} has no generated block")
    head, rest = doc.split(BEGIN, 1)
    return {
        OUT_REL: render(m),
        DOC_REL: head + BEGIN + "\n" + block(m) + END + rest.split(END, 1)[1],
    }, m


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").add_argument("--write", action="store_true")
    sub.add_parser("status")
    args = parser.parse_args(argv)
    try:
        files, m = outputs()
    except RegisterError as exc:
        print(f"operator-decisions: {exc}", file=sys.stderr)
        return 1
    bad_controls = [c["control"] for c in m["controls"] if not c["as_expected"]]
    if args.cmd == "status":
        for r in m["rows"]:
            print(
                f"operator-decisions: {r['id']}: decision {json.dumps(r['decision'])}, layer {r['layer']}"
            )
        for line in m["refusals"]:
            print(f"operator-decisions: REFUSED: {line}")
        print(
            f"operator-decisions: {m['n_rows']} rows, {m['n_undecided']} undecided, {m['n_decided']} decided; this command decides nothing"
        )
        return 2 if m["refused"] or bad_controls else 0
    stale = (
        [rel for rel, text in files.items() if (ROOT / rel).read_text(encoding="utf-8") != text]
        if all((ROOT / rel).exists() for rel in files)
        else list(files)
    )
    if args.write:
        for rel in stale:
            (ROOT / rel).write_text(files[rel], encoding="utf-8")
        stale = []
    for rel in stale:
        print(f"operator-decisions: {rel} is stale; run make operator-decisions", file=sys.stderr)
    for line in m["refusals"]:
        print(f"operator-decisions: REFUSED: {line}", file=sys.stderr)
    for name in bad_controls:
        print(
            f"operator-decisions: a scripted case did not behave as expected: {name}",
            file=sys.stderr,
        )
    print(
        f"operator-decisions: {m['n_rows']} rows, {m['n_undecided']} undecided, {m['n_decided']} decided, {len(m['refusals'])} refusals, {m['n_controls_as_expected']} of {m['n_controls']} scripted cases as expected"
    )
    return 1 if stale or m["refused"] or bad_controls else 0


if __name__ == "__main__":
    raise SystemExit(main())
