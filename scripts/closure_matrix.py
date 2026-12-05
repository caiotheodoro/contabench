"""Closure matrix: every open gate before the tag, the probe, the freeze generation and the run.

Reads committed files only. Calls no model, builds no `test_frozen` item, creates no tag, writes
no authorization and decides nothing (DECISIONS.md D117). `data/closure/closure_spec.json` is the
hand-written list of gates; one more gate is added per item of `scripts/freeze_tools.py`.

    build [--write]        compare (or rewrite) data/manifests/closure_matrix.json and the
                           generated blocks of docs/CLOSURE_MATRIX.md and
                           docs/CLOSURE_SIGNOFF_PACKETS.md
    status                 the matrix with the hash-dependent probes evaluated on this clone
    preflight ACTION       why tag, leak_probe, freeze_generation or confirmatory_run would be
                           refused today, per owner, with the step that moves each reason;
                           exits 2 when refused; performs nothing either way. `--owner NAME`
                           keeps one owner's reasons; `--json` prints the same as JSON
    controls [--write]     dry-run refusal controls on scripted inputs, in memory

A decision gate is signed by a line of its own in a dated `DECISIONS.md` entry:

    SIGNS-CLOSURE-GATE: <entry id> <gate id>=<option>

and a signature is withdrawn by `WITHDRAWS-CLOSURE-SIGNOFF: <entry id> <gate id>` anywhere in
the file. An entry signs only when it is plain: no fence, no HTML, no `$$`, no unclosed code
span, and the line at column 0 between blank lines. A blank line holds spaces and tabs and
nothing else. In the reader's string input the line and both its neighbours must end with a
newline alone (D145): a line of no-break spaces is a line of text, and a carriage return is
refused. `DECISIONS.md` is read with `Path.read_text`, whose universal-newline decoding turns
CRLF and a lone CR into `\\n` before this reader sees them; the carriage-return refusal is
therefore a string-level rule, not evidence that a converted checkout is detected. Nothing in
this file writes such a line.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contabench import frozen  # noqa: E402

SPEC_REL = "data/closure/closure_spec.json"
MATRIX_REL = "data/manifests/closure_matrix.json"
CONTROLS_REL = "data/manifests/closure_controls.json"
DOC_REL = "docs/CLOSURE_MATRIX.md"
PACKETS_REL = "docs/CLOSURE_SIGNOFF_PACKETS.md"
TAG = "prereg-v1"
SIGN, WITHDRAW = "SIGNS-CLOSURE-GATE", "WITHDRAWS-CLOSURE-SIGNOFF"
STAGES = ("before_tag", "before_run", "before_paper")
KINDS = ("decision", "evidence", "external", "engineering")
OWNERS = ("operator", "owner", "reviewers", "outside_party", "session")
OWNER_MEANS = {
    "operator": "the person who authorizes accesses, spends quota and signs the registration",
    "owner": "the repository owner, as ISSUES.md issue 21 names the role",
    "reviewers": "the two outside professionals of the blinded review",
    "outside_party": "a party outside the project",
    "session": "work a session may do under AGENTS.md without a new authorization",
}
# Options every gate takes. They move or lift a gate; none of them closes it.
STAGING = {
    "stage_before_tag": "before_tag",
    "defer_before_run": "before_run",
    "defer_before_paper": "before_paper",
    "not_blocking": "not_blocking",
}
WAIVE = "waive"
ACTIONS = ("tag", "leak_probe", "freeze_generation", "confirmatory_run")
ACTION_STAGES = {
    "tag": ("before_tag",),
    "leak_probe": (),
    "freeze_generation": ("before_tag",),
    "confirmatory_run": ("before_tag", "before_run"),
}
STAGE_ORDER = {"before_tag": 0, "before_run": 1, "before_paper": 2, "not_blocking": 3}
REASON_CLASSES = ("staged", "dependency", "unstaged", "authorization", "not_ingested")
_ENTRY_ID = re.compile(r"D\d{3}")
_HEADING = re.compile(r"^## \d{4}-\d{2}-\d{2} — (D\d{3}):", re.MULTILINE)
_SIGN_LINE = re.compile(rf"{SIGN}: (D[0-9]{{3}}) ([a-z0-9:-]+)=([a-z0-9_]+)")
# The gaps of a withdrawal may be any white space of the line, a no-break space included: a
# withdrawal that fails to withdraw leaves a signature standing (D145).
_WITHDRAW_ANY = re.compile(rf"{WITHDRAW}:[^\S\n]+\S+[^\S\n]+([a-z0-9:-]+)")
# What a blank line may hold. `str.strip()` also removes U+00A0, U+2028, a form feed and the
# like, and a page shows a line of those as a line of the paragraph (D145).
_BLANK_CHARS = " \t"
_ISSUE = re.compile(r"^## (\d+)\. ", re.MULTILINE)
BEGIN, END = "<!-- BEGIN GENERATED: {} -->", "<!-- END GENERATED: {} -->"


class ClosureError(Exception):
    pass


def _read(root: Path, rel: str) -> str:
    return (root / rel).read_text(encoding="utf-8")


def load_spec(root: Path = ROOT) -> dict[str, Any]:
    return json.loads(_read(root, SPEC_REL))


# --- gates -----------------------------------------------------------------------------------


def freeze_gates(spec: dict[str, Any], root: Path) -> list[dict[str, Any]]:
    """One gate per freeze item, so no item of the checklist can be missing from the matrix."""
    import freeze_tools

    out = []
    for ident, stage, statement, source, _check in freeze_tools.ITEMS:
        over = spec["freeze_overrides"].get(ident)
        if over is None:
            raise ClosureError(f"freeze item {ident} has no entry under freeze_overrides")
        out.append(
            {
                "id": f"freeze:{ident}",
                "issue": over.get("issue"),
                "kind": "evidence",
                "owner": over["owner"],
                "title": statement,
                "stage": stage,
                "stage_basis": {"path": "scripts/freeze_tools.py", "quote": f'"{ident}"'},
                "depends_on": list(over.get("depends_on", [])),
                "may_change_engine": False,
                "probe": {"type": "freeze_item", "id": ident},
                "volatile": bool(over.get("volatile", False)),
                "options": [],
                "packet": over.get("packet", "docs/FREEZE.md"),
                "sources": [source],
                "evidence_missing": list(over.get("evidence_missing", [])),
                "after_every_engine_gate": bool(over.get("after_every_engine_gate", False)),
            }
        )
    return out


def all_gates(spec: dict[str, Any], root: Path = ROOT) -> list[dict[str, Any]]:
    gates = [dict(g) for g in spec["gates"]] + freeze_gates(spec, root)
    gates.append(
        {
            "id": "action:tag",
            "issue": 11,
            "kind": "evidence",
            "owner": "operator",
            "title": f"The tag {TAG} exists on the commit whose before-tag gates all hold",
            "stage": "before_run",
            "stage_basis": {"path": "docs/FREEZE.md", "quote": "## Between the tag and the run"},
            "depends_on": [],
            "may_change_engine": False,
            "probe": {"type": "git_tag"},
            "volatile": True,
            "options": [],
            "packet": "docs/FREEZE.md",
            "sources": ["docs/FREEZE.md"],
            "evidence_missing": [f"the tag {TAG}, local and on origin"],
        }
    )
    engine = [g["id"] for g in gates if g.get("may_change_engine")]
    late = set(spec["after_every_engine_gate"])
    for g in gates:
        if g["id"] in late or g.get("after_every_engine_gate"):
            g["depends_on"] = sorted(set(g["depends_on"]) | set(engine))
            g["after_every_engine_gate"] = True
        else:
            g["after_every_engine_gate"] = False
        if g["id"] == "action:tag":
            g["depends_on"] = sorted(
                x["id"] for x in gates if x["stage"] == "before_tag" and x["id"] != g["id"]
            )
    return gates


def spec_problems(spec: dict[str, Any], root: Path = ROOT) -> list[str]:
    """The spec is well-formed, acyclic, and accounts for every issue of ISSUES.md."""
    try:
        gates = all_gates(spec, root)
    except ClosureError as exc:
        return [str(exc)]
    problems = []
    ids = [g["id"] for g in gates]
    problems += [f"gate id {i} appears twice" for i in sorted({i for i in ids if ids.count(i) > 1})]
    known = set(ids)
    issues_text = _read(root, "ISSUES.md")
    issue_numbers = [int(n) for n in _ISSUE.findall(issues_text)]
    for g in gates:
        where = f"gate {g['id']}"
        if g["kind"] not in KINDS or g["owner"] not in OWNERS:
            problems.append(f"{where}: unknown kind or owner")
        if g["stage"] not in (*STAGES, "unstaged"):
            problems.append(f"{where}: unknown stage {g['stage']}")
        basis = g["stage_basis"]
        if g["stage"] != "unstaged":
            if not basis:
                problems.append(f"{where}: a stage needs the committed text that sets it")
            elif not (root / basis["path"]).exists() or basis["quote"] not in _read(
                root, basis["path"]
            ):
                problems.append(f"{where}: {basis['path']} does not say {basis['quote']!r}")
        problems += [
            f"{where}: depends on unknown gate {d}" for d in g["depends_on"] if d not in known
        ]
        if g["issue"] is not None and g["issue"] not in issue_numbers:
            problems.append(f"{where}: ISSUES.md has no issue {g['issue']}")
        if not g["evidence_missing"] and g["probe"] is None:
            problems.append(f"{where}: neither a probe nor a statement of the missing evidence")
        if g["kind"] == "decision" and not g["options"] and g["probe"] is None:
            problems.append(f"{where}: a decision gate needs options or a probe")
        if g["kind"] != "decision" and g["options"]:
            problems.append(f"{where}: only a decision gate has options")
        if g["options"] and g["probe"] is not None:
            problems.append(f"{where}: a gate closes by its probe or by a signature, not both")
        for o in g["options"]:
            if o["id"] in STAGING or o["id"] == WAIVE:
                problems.append(f"{where}: option {o['id']} is reserved")
        if g["packet"] and not (root / g["packet"]).exists():
            problems.append(f"{where}: packet {g['packet']} is not in the tree")
    covered = {g["issue"] for g in gates if g["issue"] is not None}
    for row in spec["closed_issues"]:
        if row["basis"]["quote"] not in issues_text:
            problems.append(f"closed issue {row['issue']}: ISSUES.md does not say its basis")
        covered.add(row["issue"])
    for number, carriers in spec["issues_carried_by_freeze_items"].items():
        problems += [f"issue {number}: unknown carrier {c}" for c in carriers if c not in known]
        covered.add(int(number))
    problems += [
        f"ISSUES.md issue {n} has no gate and is not listed as closed"
        for n in sorted(set(issue_numbers) - covered)
    ]
    problems += _ingestion_problems(spec, known, _read(root, "DECISIONS.md"))
    if not problems and layers(gates) is None:
        problems.append("the dependencies form a cycle")
    return problems


def _ingestion_problems(spec: dict[str, Any], known: set[str], decisions: str) -> list[str]:
    """Every verifier finding and every entry of the ingested range names its gates, or says why none."""
    problems = []
    findings = spec["verifier_findings"]["findings"]
    seen = [f["id"] for f in findings]
    problems += [
        f"finding {i} appears twice" for i in sorted({i for i in seen if seen.count(i) > 1})
    ]
    for f in findings:
        problems += [f"finding {f['id']}: unknown gate {g}" for g in f["gates"] if g not in known]
        if not f["gates"] and not f.get("no_gate_because"):
            problems.append(f"finding {f['id']}: neither a gate nor a reason there is none")
    ing = spec["decisions_ingested"]
    heads = set(_HEADING.findall(decisions))
    first, last = int(ing["from"][1:]), int(ing["through"][1:])
    for n in range(first, last + 1):
        ident = f"D{n:03d}"
        row = ing["entries"].get(ident)
        if ident not in heads:
            problems.append(f"decisions_ingested: DECISIONS.md has no entry {ident}")
        if row is None:
            problems.append(f"decisions_ingested: entry {ident} is in the range and not listed")
            continue
        problems += [f"entry {ident}: unknown gate {g}" for g in row["gates"] if g not in known]
        if not row["gates"] and not row.get("nothing_open_because"):
            problems.append(f"entry {ident}: neither a gate nor a reason nothing is open")
    problems += [
        f"decisions_ingested: {i} is listed and outside {ing['from']} to {ing['through']}"
        for i in ing["entries"]
        if not _ENTRY_ID.fullmatch(i) or not first <= int(i[1:]) <= last
    ]
    return problems


def entries_not_ingested(spec: dict[str, Any], decisions: str) -> list[str]:
    """Entries of DECISIONS.md after the ingested range that the spec does not name as its own."""
    ing = spec["decisions_ingested"]
    own = set(ing.get("own_entries", []))
    last = int(ing["through"][1:])
    return sorted({i for i in _HEADING.findall(decisions) if int(i[1:]) > last and i not in own})


def layers(gates: list[dict[str, Any]]) -> dict[str, int] | None:
    """Longest-path depth of each gate; None when the dependencies form a cycle."""
    deps = {g["id"]: set(g["depends_on"]) for g in gates}
    depth: dict[str, int] = {}
    while len(depth) < len(deps):
        ready = [i for i, d in deps.items() if i not in depth and d <= set(depth)]
        if not ready:
            return None
        for i in sorted(ready):
            depth[i] = 1 + max((depth[d] for d in deps[i]), default=-1)
    return depth


# --- signatures ------------------------------------------------------------------------------


def _entry_unplain(body: str) -> str | None:
    for line in body.splitlines():
        if re.match(r"[ \t>*+\-0-9.)]*(```|~~~)", line):
            return "the entry holds a fenced block"
        if re.search(r"<[A-Za-z!/?]", line):
            return "the entry holds HTML"
        if "$$" in line:
            return "the entry holds a math block"
        if line.count("`") % 2:
            return "the entry holds an unclosed code span"
    return None


def _hidden_from_above(page: list[Any], index: int, heading: int) -> str | None:
    """Why line `index` (0-based) is not a line of the page although its own entry is plain.

    `_entry_unplain` reads the entry that holds the line. A fence, an HTML comment or block, a
    math block or a code span opened in an entry above and not closed there runs on into this
    one, heading included, and the page shows none of it (D121). The page is the one the
    reader of the authorization line builds (`contabench.frozen`, D094, D107).
    """
    line = page[index]
    if line.fenced or line.fence_unread_from is not None:
        return "a fenced block opened above the entry may still run here"
    if line.hidden:
        return f"hidden by text opened above the entry: {line.hidden}"
    if line.inline_unread:
        return f"text opened above the entry may still run here: {line.inline_unread}"
    if not page[heading].heading:
        return "the heading of its entry is not a heading of its own on the page"
    return None


def _named(char: str) -> str:
    return f"U+{ord(char):04X}"


def _context_problem(raw: list[str], index: int) -> str | None:
    """Why line `index` (0-based) of the file is not a signing line between blank lines.

    The form is read on the bytes, not through `str.strip()`: the line ends with a newline
    alone, and the line above and the line below hold spaces and tabs and nothing else. The
    neighbours are lines of the file, so a heading of the next entry directly below is a
    neighbour that is not blank (D145).
    """
    line = raw[index]
    if line.endswith("\r") and _SIGN_LINE.fullmatch(line[:-1]):
        return (
            "its line ends with a carriage return (a CRLF line end): the fixed form ends with "
            "a newline alone"
        )
    if _SIGN_LINE.fullmatch(line) is None:
        return "not a line of its own at column 0 in the fixed form"
    for side, at in (("above", index - 1), ("below", index + 1)):
        neighbour = raw[at] if 0 <= at < len(raw) else ""
        left = neighbour.strip(_BLANK_CHARS)
        if not left:
            continue
        if left.strip():
            return "not between blank lines"
        seen = ", ".join(sorted({_named(c) for c in left}))
        return (
            f"not between blank lines: the line {side} holds white space that is not a space "
            f"or a tab ({seen}), and a blank line holds nothing else"
        )
    return None


def read_signatures(text: str, gates: list[dict[str, Any]]) -> dict[str, Any]:
    """Standing signatures, by gate, and every marker line that signs nothing, with the reason.

    A line stands only where the reader of the strict-parsing signature
    (`scripts/strict_json_migration.py`) would let its own line stand in the same place, and
    then only under the rules of this file, which are narrower (D145): the page context is
    asked of the same function, `contabench.frozen._grant_problem`.
    """
    by_id = {g["id"]: g for g in gates}
    heads = list(_HEADING.finditer(text))
    counts: dict[str, int] = {}
    for h in heads:
        counts[h.group(1)] = counts.get(h.group(1), 0) + 1
    found: list[dict[str, Any]] = []
    ignored: list[dict[str, Any]] = []
    page = frozen._page(text)
    raw = text.split("\n")
    for n, h in enumerate(heads):
        entry = h.group(1)
        end = heads[n + 1].start() if n + 1 < len(heads) else len(text)
        body = text[h.start() : end]
        if SIGN not in body:
            continue
        lines = body.split("\n")
        first = text.count("\n", 0, h.start()) + 1
        unplain = _entry_unplain(body)
        for k, line in enumerate(lines):
            if SIGN not in line:
                continue
            where = {"entry": entry, "line": first + k}
            index = first + k - 1
            m = _SIGN_LINE.fullmatch(line)
            parts = {"indent": "", "bullet": None, "label": None, "id": entry}
            context = _context_problem(raw, index)
            if m is None or context:
                reason = context or "not a line of its own at column 0 in the fixed form"
            elif m.group(1) != entry:
                reason = f"names {m.group(1)}, and stands in {entry}"
            elif counts[entry] > 1:
                reason = f"{entry} heads more than one entry"
            elif unplain:
                reason = unplain
            elif hidden := _hidden_from_above(page, index, first - 1):
                reason = hidden
            elif on_page := frozen._grant_problem(page, index, parts, first - 1):  # type: ignore[arg-type]
                reason = f"on the page: {on_page}"
            elif m.group(2) not in by_id:
                reason = f"no gate {m.group(2)}"
            else:
                gate, option = by_id[m.group(2)], m.group(3)
                allowed = {o["id"] for o in gate["options"]} | set(STAGING) | {WAIVE}
                if option not in allowed:
                    reason = f"{option} is not an option of {gate['id']}"
                else:
                    cls = "staging" if option in STAGING else "choice"
                    found.append({**where, "gate": gate["id"], "option": option, "class": cls})
                    continue
            ignored.append({**where, "reason": reason})
    withdrawn = [
        (m.group(1), text.count("\n", 0, m.start()) + 1) for m in _WITHDRAW_ANY.finditer(text)
    ]
    standing: dict[str, dict[str, Any]] = {}
    conflicts: list[str] = []
    for gid in sorted({f["gate"] for f in found}):
        cut = max((ln for g, ln in withdrawn if g == gid), default=0)
        live = [f for f in found if f["gate"] == gid and f["line"] > cut]
        row: dict[str, Any] = {}
        for cls in ("choice", "staging"):
            chosen = {f["option"] for f in live if f["class"] == cls}
            if len(chosen) > 1:
                conflicts.append(f"{gid}: {', '.join(sorted(chosen))} are signed together")
            elif chosen:
                sig = next(f for f in live if f["class"] == cls)
                row[cls] = {"option": sig["option"], "entry": sig["entry"]}
        if row and not any(c.startswith(gid + ":") for c in conflicts):
            standing[gid] = row
    return {"standing": standing, "ignored": ignored, "conflicts": conflicts}


def refused_lines(text: str, gates: list[dict[str, Any]]) -> list[str]:
    """What `status` prints of the marker lines that sign nothing: where each stands and why.

    The matrix holds the signatures that stand; before D145 a refused line and its reason
    were returned by `read_signatures` and printed nowhere.
    """
    sigs = read_signatures(text, gates)
    out = [
        f"signing line refused: {row['entry']}, line {row['line']}: {row['reason']}"
        for row in sigs["ignored"]
    ]
    out += [f"signing lines in conflict, none stands: {c}" for c in sigs["conflicts"]]
    return out or ["signing lines refused: none"]


# --- probes ----------------------------------------------------------------------------------


def _pointer(doc: Any, pointer: str) -> Any:
    for part in pointer.strip("/").split("/"):
        doc = doc[int(part)] if isinstance(doc, list) else doc[part]
    return doc


def probe(p: dict[str, Any], root: Path, text: str, live: bool) -> tuple[bool | None, str]:
    """(passes, what was read). None: the probe is evaluated on a clone only and was not run."""
    kind = p["type"]
    if kind in ("all", "any"):
        parts = [probe(x, root, text, live) for x in p["of"]]
        if any(ok is None for ok, _ in parts):
            return None, "; ".join(d for _, d in parts)
        fold = all if kind == "all" else any
        return fold(ok for ok, _ in parts), "; ".join(d for _, d in parts)
    if kind == "text":
        path = root / p["path"]
        found = path.exists() and p["quote"] in path.read_text(encoding="utf-8")
        shown = f"{p['path']} {'has' if found else 'does not have'} {p['quote']!r}"
        return found == p.get("present", True), shown
    if kind == "json_any":
        path = root / p["path"]
        if not path.exists():
            return False, f"{p['path']} is not in the tree"
        try:
            rows = _pointer(json.loads(path.read_text(encoding="utf-8")), p["pointer"])
            n = sum(str(r[p["key"]]).startswith(p["prefix"]) for r in rows)
        except (KeyError, IndexError, ValueError, TypeError):
            return False, f"{p['path']} has no {p['pointer']} with {p['key']}"
        return n > 0, (
            f"{n} rows of {p['path']} {p['pointer']} have {p['key']} starting {p['prefix']}"
        )
    if kind == "freeze_item":
        import freeze_tools

        check = next(i[4] for i in freeze_tools.ITEMS if i[0] == p["id"])
        passed, _detail = check(root)
        status = "manual" if passed is None else ("pass" if passed else "fail")
        return passed is True, f"freeze item {p['id']}: {status}"
    if kind == "json":
        path = root / p["path"]
        if not path.exists():
            return False, f"{p['path']} is not in the tree"
        try:
            value = _pointer(json.loads(path.read_text(encoding="utf-8")), p["pointer"])
        except (KeyError, IndexError, ValueError, TypeError):
            return False, f"{p['path']} has no {p['pointer']}"
        shown = f"{p['path']} {p['pointer']} = {json.dumps(value)[:60]}"
        if p["op"] == "eq":
            return value == p["value"] and type(value) is type(p["value"]), shown
        if p["op"] == "empty":
            return isinstance(value, (list, dict)) and not value, (
                f"{p['path']} {p['pointer']} has {len(value) if isinstance(value, (list, dict)) else '?'} entries"
            )
        if p["op"] == "nonempty":
            return isinstance(value, (list, dict)) and bool(value), (
                f"{p['path']} {p['pointer']} has {len(value)} entries"
            )
        return value is not None, shown
    if kind == "glob_nonempty":
        n = sum(1 for x in root.glob(p["glob"]) if x.is_file())
        return n > 0, f"{n} files match {p['glob']}"
    if kind == "standing_grant":
        from contabench.audit import leak_protocol as lp

        grants = [e for e, purpose in lp.read_decisions(text).standing if purpose == p["purpose"]]
        return bool(grants), (
            f"{len(grants)} standing authorization lines for {p['purpose']} in DECISIONS.md"
        )
    if not live:
        return None, "read on a clone by status and preflight; the committed file records it open"
    if kind == "git_tag":
        proc = subprocess.run(
            ["git", "rev-parse", "-q", "--verify", f"refs/tags/{TAG}^{{commit}}"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.returncode == 0, f"tag {TAG}: {'present' if proc.returncode == 0 else 'absent'}"
    if kind == "command_live":
        proc = subprocess.run(
            [sys.executable, *p["argv"]],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin"},
        )
        return proc.returncode == 0, f"{' '.join(p['argv'])} exited {proc.returncode}"
    if kind == "pytest_in_export":
        return _pytest_in_export(p["tests"], root)
    raise ClosureError(f"unknown probe type {kind}")


def _pytest_in_export(tests: list[str], root: Path) -> tuple[bool, str]:
    """Run the named tests in a `git archive` export of HEAD: a copy of the tree without .git.

    Reads the committed tree, not uncommitted changes. Writes only under a temporary directory.
    """
    with tempfile.TemporaryDirectory(prefix="closure-export-") as tmp:
        archive = subprocess.run(
            ["git", "archive", "--format=tar", "HEAD"], cwd=root, capture_output=True, check=False
        )
        if archive.returncode != 0:
            return False, "git archive HEAD failed, so no export was made"
        subprocess.run(["tar", "-x", "-C", tmp], input=archive.stdout, check=False)
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *tests],
            cwd=tmp,
            capture_output=True,
            text=True,
            check=False,
            env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
        )
    return proc.returncode == 0, (
        f"{len(tests)} named tests in an export of HEAD without .git: pytest exited {proc.returncode}"
    )


# --- the matrix ------------------------------------------------------------------------------


def evaluate(
    spec: dict[str, Any],
    decisions_text: str,
    root: Path = ROOT,
    live: bool = False,
    forced: dict[str, bool] | None = None,
) -> dict[str, Any]:
    """`forced` replaces probe results by gate id; only the controls pass it."""
    problems = spec_problems(spec, root)
    if problems:
        raise ClosureError("; ".join(problems))
    gates = all_gates(spec, root)
    depth = layers(gates)
    assert depth is not None
    sigs = read_signatures(decisions_text, gates)
    rows = []
    for g in gates:
        sig = sigs["standing"].get(g["id"], {})
        observed = None
        passed: bool | None = None
        if forced is not None and g["id"] in forced:
            passed, observed = forced[g["id"]], "forced by a control"
        elif g["probe"] is not None:
            passed, observed = probe(g["probe"], root, decisions_text, live or not g["volatile"])
        choice = sig.get("choice", {}).get("option")
        if passed:
            state = "closed"
        elif choice == WAIVE:
            state = "waived"
        elif choice and g["probe"] is None and g["kind"] == "decision":
            state = "signed"
        else:
            state = "open"
        staging = sig.get("staging", {}).get("option")
        stage = STAGING[staging] if staging else g["stage"]
        rows.append({**g, "state": state, "effective_stage": stage, "observed": observed,
                     "signature": sig or None, "layer": depth[g["id"]]})  # fmt: skip
    done = {r["id"] for r in rows if r["state"] != "open"}
    by_id = {r["id"]: r for r in rows}

    def upstream(gid: str, seen: set[str]) -> set[str]:
        for d in by_id[gid]["depends_on"]:
            if d not in seen:
                seen.add(d)
                upstream(d, seen)
        return seen

    tag_needs: set[str] = set()
    for r in rows:
        if r["effective_stage"] == "before_tag":
            tag_needs |= {r["id"]} | upstream(r["id"], set())
    tag_needs.discard("action:tag")
    dependants: dict[str, set[str]] = {r["id"]: set() for r in rows}
    for r in rows:
        for d in upstream(r["id"], set()):
            dependants[d].add(r["id"])
    for r in rows:
        own = r["effective_stage"]
        staged = [by_id[x] for x in dependants[r["id"]] if by_id[x]["effective_stage"] in STAGE_ORDER
                  and by_id[x]["effective_stage"] != "not_blocking"]  # fmt: skip
        inherited = min((x["effective_stage"] for x in staged), key=STAGE_ORDER.get, default=None)
        r["inherited_stage"] = inherited
        r["inherited_from"] = sorted(x["id"] for x in staged if x["effective_stage"] == inherited)
        if own == "unstaged":
            # An unstaged gate already refuses the tag; inheritance names why and never loosens.
            binding = "before_tag" if inherited == "before_tag" else "unstaged"
        elif inherited is not None and STAGE_ORDER[inherited] < STAGE_ORDER[own]:
            binding = inherited
        else:
            binding = own
        r["binding_stage"] = binding
        r["stage_source"] = "own" if binding == own else "inherited"
    for r in rows:
        r["open_dependencies"] = sorted(d for d in r["depends_on"] if d not in done)
        r["blocks"] = sorted(x["id"] for x in rows if r["id"] in x["depends_on"])
        r["needed_before_tag"] = r["id"] in tag_needs
        r["workable_now"] = r["state"] == "open" and not r["open_dependencies"]
    for r in rows:
        r["next_step"] = next_step(r) if r["state"] == "open" else None
    overridden = sorted(
        r["id"] for r in rows
        if (r["signature"] or {}).get("staging") and r["binding_stage"] != r["effective_stage"]
    )  # fmt: skip
    open_rows = [r for r in rows if r["state"] == "open"]
    order = [
        {"layer": n, "gates": sorted(r["id"] for r in open_rows if r["layer"] == n)}
        for n in sorted({r["layer"] for r in open_rows})
    ]

    def count(key: str, values: tuple[str, ...]) -> dict[str, dict[str, int]]:
        return {
            v: {s: sum(r[key] == v and r["state"] == s for r in rows)
                for s in ("open", "closed", "signed", "waived")}
            for v in values
        }  # fmt: skip

    pending = entries_not_ingested(spec, decisions_text) if live else None
    actions = {a: refusals(a, rows, decisions_text, root, live, pending) for a in ACTIONS}
    return {
        "schema_version": "1.1.0",
        "what": (
            "every gate between this tree and the tag, the probe of test_frozen, the freeze "
            "generation, the confirmatory run and the paper; its state read from committed "
            "files; the order the dependencies allow; why each action would be refused. No "
            "model call, no test_frozen item, no tag, nothing decided"
        ),
        "decision": spec["decision"],
        "rules": {
            "closed": "the gate's probe passes on committed files",
            "signed": "a decision gate without a probe carries one standing signing line "
            "naming one of its options",
            "waived": "a standing signing line with the option waive; reported apart and never "
            "counted as closed",
            "open": "anything else, a gate nobody can check by program included",
            "hash_dependent_gates": "a gate whose probe hashes the tree or reads the clone is "
            "recorded open in the committed file whatever its probe gives; status and "
            "preflight evaluate it",
            "unstaged": "no committed text says the gate must precede the tag; the tag "
            "preflight refuses on it until it is closed, signed, waived or staged by a line. "
            "That is a rule of this tool and not of the registration",
            "binding_stage": "the earlier of a gate's own stage and the earliest stage of any gate "
            "that waits on it, directly or through others. An unstaged gate becomes before_tag "
            "by inheritance and is otherwise left unstaged, so inheritance never lets an action "
            "through that the own stage refused. A staging line on a gate that an earlier gate "
            "waits on does not move it and is listed under staging_lines_overridden",
            "entries_not_ingested": "entries of DECISIONS.md after decisions_ingested.through "
            "that the spec does not name as its own are read by status and preflight on the "
            "clone and refuse the tag; the committed file does not list them, so an entry "
            "added elsewhere does not make it stale",
        },
        "n_gates": len(rows),
        "by_stage": count("effective_stage", (*STAGES, "unstaged", "not_blocking")),
        "by_binding_stage": count("binding_stage", (*STAGES, "unstaged", "not_blocking")),
        "staging_lines_overridden": overridden,
        "verifier_findings": spec["verifier_findings"],
        "decisions_ingested": spec["decisions_ingested"],
        "entries_not_ingested": pending,
        "by_owner": count("owner", OWNERS),
        "by_kind": count("kind", KINDS),
        "n_open_needed_before_tag": sum(r["needed_before_tag"] for r in open_rows),
        "n_open_workable_now": sum(r["workable_now"] for r in rows),
        "signatures": sigs,
        "order_of_open_gates": order,
        "actions": actions,
        "closed_issues": spec["closed_issues"],
        "issues_carried_by_freeze_items": spec["issues_carried_by_freeze_items"],
        "gates": rows,
    }


def describe_probe(p: dict[str, Any]) -> str:
    kind = p["type"]
    if kind in ("all", "any"):
        return (" and " if kind == "all" else " or ").join(describe_probe(x) for x in p["of"])
    if kind == "freeze_item":
        return f"freeze item {p['id']} of make freeze-check passes"
    if kind == "json":
        want = {"eq": f"equals {json.dumps(p.get('value'))}", "nonempty": "is not empty",
                "empty": "is empty", "not_null": "is not null"}[p["op"]]  # fmt: skip
        return f"{p['path']} {p['pointer']} {want}"
    if kind == "json_any":
        return f"a row of {p['path']} {p['pointer']} has {p['key']} starting {p['prefix']}"
    if kind == "text":
        return f"{p['path']} {'has' if p.get('present', True) else 'no longer has'} {p['quote']!r}"
    if kind == "glob_nonempty":
        return f"a file matches {p['glob']}"
    if kind == "standing_grant":
        return f"DECISIONS.md carries a standing authorization line for {p['purpose']}"
    if kind == "git_tag":
        return f"the tag {TAG} exists"
    if kind == "command_live":
        return f"python {' '.join(p['argv'])} exits 0 on the clone"
    if kind == "pytest_in_export":
        return "these tests pass in a git archive export of HEAD: " + ", ".join(p["tests"])
    raise ClosureError(f"unknown probe type {kind}")


def next_step(r: dict[str, Any]) -> str:
    """One sentence an owner can act on. It recommends no option and performs nothing."""
    owner = r["owner"].replace("_", " ")
    run = f" Run: {', '.join(r['commands'])}." if r.get("commands") else ""
    read = f" Read {r['packet']}." if r.get("packet") else ""
    if r["open_dependencies"]:
        first = ", ".join(r["open_dependencies"][:4])
        more = len(r["open_dependencies"]) - 4
        return f"wait: {len(r['open_dependencies'])} open gates come first ({first}" + (
            f", and {more} more)." if more > 0 else ")."
        )
    if r["options"]:
        opts = "|".join(o["id"] for o in r["options"])
        return (
            f"{owner}: in a dated DECISIONS.md entry, alone between blank lines, write "
            f"{SIGN}: <entry id> {r['id']}=<{opts}>.{read}"
        )
    if r["probe"] is not None:
        return f"{owner}: closes when {describe_probe(r['probe'])}.{run}{read}"
    return (
        f"{owner}: no program checks it. Supply: {'; '.join(r['evidence_missing'])}. It leaves "
        f"the matrix by a probe added in a decision entry or by the operator's line "
        f"{SIGN}: <entry id> {r['id']}=<{'|'.join((*STAGING, WAIVE))}>.{run}{read}"
    )


def refusals(
    action: str,
    rows: list[dict[str, Any]],
    text: str,
    root: Path,
    live: bool,
    pending: list[str] | None = None,
) -> dict[str, Any]:
    """Reasons an action is refused. An empty list authorizes nothing: it performs nothing."""
    by_id = {r["id"]: r for r in rows}
    reasons: list[dict[str, Any]] = []

    def add(gid: str, why: str, cls: str, via: str | None = None) -> None:
        if all(x["gate"] != gid for x in reasons):
            r = by_id[gid]
            reasons.append(
                {"gate": gid, "why": why, "class": cls, "owner": r["owner"], "kind": r["kind"],
                 "via": via, "workable_now": r["workable_now"],
                 "waits_on": r["open_dependencies"], "next_step": r["next_step"]}
            )  # fmt: skip

    def need(gid: str, via: str | None) -> None:
        r = by_id[gid]
        for d in r["depends_on"]:
            need(d, via or gid)
        if r["state"] == "open":
            if via is None:
                add(gid, f"open ({r['owner']}): {r['title']}", "staged")
            else:
                add(gid, f"open ({r['owner']}), and {via} waits on it: {r['title']}",
                    "dependency", via)  # fmt: skip

    if action == "leak_probe":
        for d in by_id["freeze:leak-evidence-current"]["depends_on"]:
            need(d, "freeze:leak-evidence-current")
    else:
        staged = [r for r in rows if r["effective_stage"] in ACTION_STAGES[action]]
        for r in staged:
            if not (r["id"] == "action:tag" and action == "tag"):
                need(r["id"], None)
        for r in rows:
            if r["binding_stage"] == "unstaged" and r["state"] == "open":
                add(r["id"], f"unstaged and open ({r['owner']}): {r['title']}", "unstaged")
    if action == "tag" and pending:
        reasons.append(
            {"gate": "decisions:not-ingested", "class": "not_ingested", "owner": "session",
             "kind": "engineering", "via": None, "workable_now": True, "waits_on": [],
             "why": f"{len(pending)} entries of DECISIONS.md are after the range the closure "
             f"spec accounts for: {', '.join(pending)}",
             "next_step": f"session: name in {SPEC_REL} decisions_ingested the gates that carry "
             "what each entry left open, or say nothing is open, in a dated entry; then make "
             "closure-matrix closure-controls."}
        )  # fmt: skip
    if action != "tag":
        from contabench.audit import leak_protocol as lp

        if not any(p == action for _e, p in lp.read_decisions(text).standing):
            reasons.append(
                {"gate": f"authorization:{action}", "class": "authorization", "owner": "operator",
                 "kind": "decision", "via": None, "workable_now": False, "waits_on": [],
                 "why": f"no standing authorization line for {action} in DECISIONS.md",
                 "next_step": "operator: the authorization line is written last, after every "
                 "other reason of this list is gone; docs/LEAK_PROBE_OPERATOR_PACKET.md and "
                 "docs/FREEZE.md give its form. Nothing in this tool writes it."}
            )  # fmt: skip
    by_class = {c: sum(r["class"] == c for r in reasons) for c in REASON_CLASSES}
    by_owner = {o: sum(r["owner"] == o for r in reasons) for o in OWNERS}
    return {"refused": bool(reasons), "n_reasons": len(reasons), "by_class": by_class,
            "by_owner": by_owner, "n_workable_now": sum(r["workable_now"] for r in reasons),
            "reasons": reasons}  # fmt: skip


def preflight_lines(action: str, result: dict[str, Any], owner: str | None = None) -> list[str]:
    """The preflight as text: per owner, what can be worked now first, each with its step."""
    head = f"closure-preflight: {action}:"
    out = []
    shown = [r for r in result["reasons"] if owner is None or r["owner"] == owner]
    for who in OWNERS:
        mine = [r for r in shown if r["owner"] == who]
        if not mine:
            continue
        now = sum(r["workable_now"] for r in mine)
        out.append(f"{head} owner {who} ({OWNER_MEANS[who]}): {len(mine)} reasons, "
                   f"{now} workable now")  # fmt: skip
        for r in sorted(mine, key=lambda x: (not x["workable_now"], x["class"], x["gate"])):
            out.append(f"{head} refused: {r['gate']}: {r['why']}")
            out.append(f"{head}     [{r['class']}] next: {r['next_step']}")
    counts = ", ".join(f"{n} {c}" for c, n in result["by_class"].items() if n)
    out.append(f"{head} reasons by class: {counts or 'none'}; workable now: "
               f"{result['n_workable_now']} of {result['n_reasons']}")  # fmt: skip
    if owner is not None:
        out.append(f"{head} shown for owner {owner}: {len(shown)} of {result['n_reasons']}")
    return out


def render(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


# --- documents -------------------------------------------------------------------------------


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def matrix_block(m: dict[str, Any]) -> str:
    out = [
        f"Gates: {m['n_gates']}. Open and needed before the tag, directly or through a "
        f"dependency: {m['n_open_needed_before_tag']}. Open with no open dependency: "
        f"{m['n_open_workable_now']}.",
        "",
        "| Stage | open | closed | signed | waived |",
        "|---|---|---|---|---|",
    ]
    out += [f"| {s.replace('_', ' ')} | {c['open']} | {c['closed']} | {c['signed']} | {c['waived']} |"
            for s, c in m["by_stage"].items()]  # fmt: skip
    out += [
        "",
        "With inheritance: a gate that an earlier gate waits on binds at that gate's stage.",
        "",
        "| Binding stage | open | closed | signed | waived |",
        "|---|---|---|---|---|",
    ]
    out += [f"| {s.replace('_', ' ')} | {c['open']} | {c['closed']} | {c['signed']} | {c['waived']} |"
            for s, c in m["by_binding_stage"].items()]  # fmt: skip
    out += ["", "| Owner | open | closed | signed | waived |", "|---|---|---|---|---|"]
    out += [f"| {s.replace('_', ' ')} | {c['open']} | {c['closed']} | {c['signed']} | {c['waived']} |"
            for s, c in m["by_owner"].items()]  # fmt: skip
    out += ["", "### What each action is refused on today", ""]
    for action, r in m["actions"].items():
        classes = ", ".join(f"{n} {c.replace('_', ' ')}" for c, n in r["by_class"].items() if n)
        owners = ", ".join(f"{n} {o.replace('_', ' ')}" for o, n in r["by_owner"].items() if n)
        out.append(f"- `{action}`: refused on {r['n_reasons']} reasons ({classes}); by owner: "
                   f"{owners}; workable now: {r['n_workable_now']}.")  # fmt: skip
    out += ["", "### Order the dependencies allow, open gates only", ""]
    for layer in m["order_of_open_gates"]:
        out.append(f"{layer['layer']}. " + ", ".join(f"`{g}`" for g in layer["gates"]))
    out += [
        "",
        "### Every gate",
        "",
        "| Gate | Issue | Kind | Owner | Stage | State | Needed before tag | Waits on | Evidence still missing |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for g in sorted(m["gates"], key=lambda r: (r["layer"], r["id"])):
        waits = ", ".join(f"`{d}`" for d in g["open_dependencies"]) or "nothing"
        missing = "; ".join(g["evidence_missing"]) if g["state"] == "open" else "none"
        out.append(
            f"| `{g['id']}` | {g['issue'] if g['issue'] is not None else ''} | {g['kind']} "
            f"| {g['owner'].replace('_', ' ')} | {_stage_cell(g)} "
            f"| {g['state']} | {'yes' if g['needed_before_tag'] else 'no'} | {_cell(waits)} "
            f"| {_cell(missing)} |"
        )
    out += [
        "",
        "### Closed gates, and what each probe does not check",
        "",
        "| Gate | Issue | What the probe read | Not checked by the probe |",
        "|---|---|---|---|",
    ]
    for g in sorted(m["gates"], key=lambda r: r["id"]):
        if g["state"] == "closed":
            out.append(f"| `{g['id']}` | {g['issue'] if g['issue'] is not None else ''} "
                       f"| {_cell(g['observed'])} "
                       f"| {_cell(g.get('not_checked_by_the_probe') or 'nothing stated')} |")  # fmt: skip
    vf = m["verifier_findings"]
    out += [
        "",
        f"### Findings of the {vf['report']['name']} and the gates that carry them",
        "",
        f"The report is not in the tree; its SHA-256 is `{vf['report']['sha256']}` and it read "
        f"commit `{vf['report']['head'][:7]}`. The wording below is this file's, not the report's.",
        "",
        "| Finding | What | Gates | Open among them |",
        "|---|---|---|---|",
    ]
    state = {g["id"]: g["state"] for g in m["gates"]}
    for f in vf["findings"]:
        gates = ", ".join(f"`{g}`" for g in f["gates"]) or f"none: {f['no_gate_because']}"
        n_open = sum(state[g] == "open" for g in f["gates"])
        out.append(
            f"| {f['id']} | {_cell(f['what'])} | {_cell(gates)} | {n_open} of {len(f['gates'])} |"
        )
    ing = m["decisions_ingested"]
    out += [
        "",
        f"### Entries {ing['from']} to {ing['through']} and the gates that carry what each left open",
        "",
        "| Entry | Gates | Open among them |",
        "|---|---|---|",
    ]
    for ident, row in ing["entries"].items():
        gates = ", ".join(f"`{g}`" for g in row["gates"]) or f"none: {row['nothing_open_because']}"
        n_open = sum(state[g] == "open" for g in row["gates"])
        out.append(f"| {ident} | {_cell(gates)} | {n_open} of {len(row['gates'])} |")
    return "\n".join(out) + "\n"


def _stage_cell(g: dict[str, Any]) -> str:
    stage = g["binding_stage"].replace("_", " ")
    return stage if g["stage_source"] == "own" else f"{stage} (inherited)"


def packets_block(m: dict[str, Any]) -> str:
    out: list[str] = []
    for owner in OWNERS:
        mine = [g for g in m["gates"] if g["owner"] == owner and g["state"] == "open"]
        if not mine:
            continue
        out += [f"## Packet for: {owner.replace('_', ' ')}", "", f"Who: {OWNER_MEANS[owner]}.", ""]
        for g in sorted(mine, key=lambda r: (r["layer"], r["id"])):
            out += [f"### `{g['id']}`", "", f"- **Question or task:** {g['title']}."]
            where = f"ISSUES.md issue {g['issue']}" if g["issue"] is not None else "no issue"
            out.append(f"- **Recorded in:** {where}; {'; '.join(g['sources'])}.")
            if g["packet"]:
                out.append(f"- **Read first:** `{g['packet']}`.")
            basis = g["stage_basis"]
            stage = g["effective_stage"].replace("_", " ")
            out.append(
                f"- **Stage:** {stage}"
                + (f" (`{basis['path']}`: \"{basis['quote']}\")." if basis else
                   "; no committed text sets one, so the tag preflight refuses on it until "
                   "it is closed, signed, waived or staged.")
            )  # fmt: skip
            if g["stage_source"] == "inherited":
                out.append(
                    f"- **Binds {g['binding_stage'].replace('_', ' ')} by inheritance:** "
                    + ", ".join(f"`{d}`" for d in g["inherited_from"][:6])
                    + (
                        f" and {len(g['inherited_from']) - 6} more"
                        if len(g["inherited_from"]) > 6
                        else ""
                    )
                    + " wait on it, directly or through other gates."
                )
            out.append(f"- **Next step:** {g['next_step']}")
            waits = ", ".join(f"`{d}`" for d in g["open_dependencies"]) or "nothing"
            unblocks = ", ".join(f"`{d}`" for d in g["blocks"]) or "nothing"
            out.append(f"- **Waits on:** {waits}. **Unblocks:** {unblocks}.")
            out.append("- **Evidence still missing:** " + "; ".join(g["evidence_missing"]) + ".")
            if g.get("not_checked_by_the_probe"):
                out.append(f"- **Not checked by the probe:** {g['not_checked_by_the_probe']}.")
            if g["may_change_engine"]:
                out.append(
                    "- **Can move the engine or a prompt:** yes, so it comes before the probe of "
                    "`test_frozen` and before the two full reruns."
                )
            if g["options"]:
                out.append("- **Options, none recommended:**")
                out += [f"  - `{o['id']}`: {o['means']}." for o in g["options"]]
                out.append(
                    f"- **Signing line, written by the {owner.replace('_', ' ')} in a dated "
                    f"entry, alone between blank lines:** `{SIGN}: <entry id> {g['id']}=<option>`"
                )
            elif g["probe"] is not None:
                out.append(f"- **Closes when its probe passes:** {g['observed']}.")
            else:
                out.append(
                    "- **No program can check it.** It stays open in the matrix until a probe is "
                    "added in a decision entry or the operator waives or stages it."
                )
            out.append("")
    return "\n".join(out)


def _with_block(doc: str, name: str, body: str) -> str:
    begin, end = BEGIN.format(name), END.format(name)
    if begin not in doc or end not in doc:
        raise ClosureError(f"no generated block {name}")
    head, rest = doc.split(begin, 1)
    return head + begin + "\n" + body + end + rest.split(end, 1)[1]


def outputs(root: Path = ROOT) -> dict[str, str]:
    m = evaluate(load_spec(root), _read(root, "DECISIONS.md"), root)
    return {
        MATRIX_REL: render(m),
        DOC_REL: _with_block(_read(root, DOC_REL), "closure-matrix", matrix_block(m)),
        PACKETS_REL: _with_block(_read(root, PACKETS_REL), "closure-packets", packets_block(m)),
    }


# --- controls --------------------------------------------------------------------------------

_ENTRY = "\n## 2099-01-01 — D9{n:02d}: A scripted entry of the controls\n\n{body}\n"


def _signed_text(base: str, bodies: list[str]) -> str:
    return base + "".join(_ENTRY.format(n=n, body=b) for n, b in enumerate(bodies, start=1))


def controls(root: Path = ROOT) -> dict[str, Any]:
    """Each control scripts a way a gate could be closed, or an action let through, wrongly."""
    spec = load_spec(root)
    base = _read(root, "DECISIONS.md")
    gid, opt = "issue-27-fields-contract", "fix_types"
    line = f"{SIGN}: D901 {gid}={opt}"
    rows: list[dict[str, Any]] = []

    def state(bodies: list[str], gate: str = gid) -> str:
        m = evaluate(spec, _signed_text(base, bodies), root)
        return next(g["state"] for g in m["gates"] if g["id"] == gate)

    def expect(name: str, what: str, got: Any, want: Any) -> None:
        rows.append({"control": name, "what": what, "expected": want, "observed": got,
                     "held": got == want})  # fmt: skip

    expect("positive_plain_line_signs", "a line of its own in a plain entry signs its gate",
           state([f"Text.\n\n{line}\n\nMore."]), "signed")  # fmt: skip
    for name, body in (
        ("placeholder_id", f"{SIGN}: <entry id> {gid}={opt}"),
        ("fenced", f"```\n{line}\n```"),
        ("html_comment", f"<!--\n\n{line}\n\n-->"),
        ("indented", f"Text.\n\n    {line}\n\nMore."),
        ("bulleted", f"Text.\n\n- {line}\n\nMore."),
        ("inside_a_sentence", f"The line {line} is quoted here."),
        ("block_quote", f"Text.\n\n> {line}\n\nMore."),
        ("joined_to_the_line_above", f"Text.\n{line}\n\nMore."),
        ("after_an_unclosed_code_span", f"An `unclosed span.\n\n{line}\n\nMore."),
        ("inside_a_math_block", f"$$\n\n{line}\n\n$$"),
        ("names_another_entry", f"Text.\n\n{SIGN}: D102 {gid}={opt}\n\nMore."),
        ("unknown_option", f"Text.\n\n{SIGN}: D901 {gid}=whatever\n\nMore."),
        ("signed_then_withdrawn", f"Text.\n\n{line}\n\nMore.\n\n{WITHDRAW}: D901 {gid}"),
    ):
        expect(name, "a marker line in this form signs nothing", state([body]), "open")
    # White space a page does not read as a blank line or as a line end of the form (D145).
    for name, body in (
        ("no_break_space_lines_around", f"Text.\n\u00a0\n{line}\n\u00a0\nMore."),
        ("no_break_space_line_above", f"Text.\n\u00a0\n{line}\n\nMore."),
        ("no_break_space_line_below", f"Text.\n\n{line}\n\u00a0\nMore."),
        ("line_separator_lines_around", f"Text.\n\u2028\n{line}\n\u2028\nMore."),
        ("form_feed_lines_around", f"Text.\n\x0c\n{line}\n\x0c\nMore."),
        ("crlf_line_end", f"Text.\n\n{line}\r\n\nMore."),
        ("crlf_blank_lines_around", f"Text.\n\r\n{line}\n\r\nMore."),
        ("crlf_entry", f"Text.\r\n\r\n{line}\r\n\r\nMore."),
        ("signed_then_withdrawn_with_no_break_spaces",
         f"Text.\n\n{line}\n\nMore.\n\n{WITHDRAW}:\u00a0D901\u00a0{gid}"),
        ("signed_then_withdrawn_in_a_crlf_line",
         f"Text.\n\n{line}\n\nMore.\n\n{WITHDRAW}: D901 {gid}\r"),
    ):  # fmt: skip
        expect(name, "a marker line among this white space signs nothing", state([body]), "open")
    expect("positive_space_and_tab_lines_around",
           "lines of spaces and tabs are blank lines, and the line between them signs",
           state([f"Text.\n \t\n{line}\n  \nMore."]), "signed")  # fmt: skip
    expect("unknown_gate", "a line for a gate that does not exist is listed as ignored",
           len(read_signatures(_signed_text(base, [f"Text.\n\n{SIGN}: D901 no-such-gate=x\n\nMore."]),
                               all_gates(spec, root))["ignored"]), 1)  # fmt: skip
    two = [f"Text.\n\n{line}\n\nMore.", f"Text.\n\n{SIGN}: D902 {gid}=declare_present\n\nMore."]
    expect("two_options_for_one_gate", "two entries that sign different options sign nothing",
           state(two), "open")  # fmt: skip
    twice = _signed_text(base, [f"Text.\n\n{line}\n\nMore."]) + _ENTRY.format(n=1, body="Again.")
    expect("entry_id_used_twice", "an id that heads two entries signs nothing",
           next(g["state"] for g in evaluate(spec, twice, root)["gates"] if g["id"] == gid), "open")  # fmt: skip
    ev = "issue-25-named-defects-full-run"
    expect("evidence_gate_cannot_be_signed", "a choice line on an evidence gate signs nothing",
           state([f"Text.\n\n{SIGN}: D901 {ev}=decided\n\nMore."], ev), "open")  # fmt: skip
    expect("probe_gate_cannot_be_signed", "a decision gate that has a probe is not closed by a line",
           state([f"Text.\n\n{SIGN}: D901 issue-30-paper-choice=decided\n\nMore."],
                 "issue-30-paper-choice"), "open")  # fmt: skip
    expect("waiver_is_not_a_closure", "a waiver is reported as waived, not as closed",
           state([f"Text.\n\n{SIGN}: D901 {ev}={WAIVE}\n\nMore."], ev), "waived")  # fmt: skip
    expect("real_decisions_sign_nothing", "the committed DECISIONS.md carries no standing signature",
           len(read_signatures(base, all_gates(spec, root))["standing"]), 0)  # fmt: skip

    gates = all_gates(spec, root)
    every = {g["id"]: True for g in gates}
    decisions = [g for g in gates if g["kind"] == "decision" and g["options"]]
    all_signed = _signed_text(
        base,
        ["Text.\n\n" + "\n\n".join(f"{SIGN}: D901 {g['id']}={g['options'][0]['id']}" for g in decisions)
         + "\n\nMore."],
    )  # fmt: skip
    m = evaluate(spec, all_signed, root)
    expect("every_decision_signed_evidence_open",
           "with every decision gate signed and no evidence added, the tag is still refused",
           m["actions"]["tag"]["refused"], True)  # fmt: skip
    one_open = {**every, "freeze:gold-review-bound": False}
    m = evaluate(spec, all_signed, root, forced=one_open)
    expect("one_before_tag_gate_open", "one open before-tag gate refuses the tag and is the reason named",
           [r["gate"] for r in m["actions"]["tag"]["reasons"]], ["freeze:gold-review-bound"])  # fmt: skip
    m = evaluate(spec, all_signed, root, forced=every)
    expect("positive_everything_closed", "with every gate closed the tag preflight has no reason left",
           m["actions"]["tag"]["refused"], False)  # fmt: skip
    for action in ("leak_probe", "freeze_generation", "confirmatory_run"):
        expect(f"all_closed_no_authorization_{action}",
               "with every gate closed and no authorization line the action is still refused",
               [r["gate"] for r in m["actions"][action]["reasons"]], [f"authorization:{action}"])  # fmt: skip
    grant = "- **Access:** `AUTHORIZES-TEST-FROZEN-ACCESS: D901 leak_probe`"
    m = evaluate(spec, _signed_text(base, [f"Text.\n\n{grant}\n\nMore."]), root)
    reasons = [r["gate"] for r in m["actions"]["leak_probe"]["reasons"]]
    expect("authorization_with_gates_open",
           "an authorization line for the probe, with the gates before it open, leaves the probe refused "
           "and no longer for want of the line",
           [bool(reasons), "authorization:leak_probe" in reasons], [True, False])  # fmt: skip
    deferred = _signed_text(base, [f"Text.\n\n{SIGN}: D901 {ev}=defer_before_run\n\nMore."])
    m = evaluate(spec, deferred, root, forced={**every, ev: False})
    expect("deferred_gate_still_refuses_the_run",
           "a gate deferred to before the run stops refusing the tag and refuses the run",
           [m["actions"]["tag"]["refused"],
            ev in [r["gate"] for r in m["actions"]["confirmatory_run"]["reasons"]]], [False, True])  # fmt: skip

    # Inheritance: a staging line on a gate that a before-tag gate waits on does not move it.
    dep = "review-adjudicator"
    line_nb = f"Text.\n\n{SIGN}: D901 {dep}=not_blocking\n\nMore."
    m = evaluate(spec, _signed_text(base, [line_nb]), root)
    row = next(g for g in m["gates"] if g["id"] == dep)
    expect("staging_line_does_not_outrank_a_dependant",
           "a gate signed not_blocking that a before-tag gate waits on still binds before the tag, "
           "is listed as overridden and is still a reason the tag is refused",
           [row["effective_stage"], row["binding_stage"], dep in m["staging_lines_overridden"],
            dep in [r["gate"] for r in m["actions"]["tag"]["reasons"]]],
           ["not_blocking", "before_tag", True, True])  # fmt: skip
    free = "issue-12-history"
    m = evaluate(
        spec, _signed_text(base, [f"Text.\n\n{SIGN}: D901 {free}=not_blocking\n\nMore."]), root
    )
    expect("positive_staging_line_moves_a_gate_nothing_waits_on",
           "a gate nothing waits on, signed not_blocking, stops being a reason the tag is refused",
           free in [r["gate"] for r in m["actions"]["tag"]["reasons"]], False)  # fmt: skip
    m = evaluate(spec, base, root)
    expect("inheritance_never_loosens",
           "no gate binds later than its own stage, and an unstaged gate binds before the tag or stays unstaged",
           [g["id"] for g in m["gates"]
            if (g["effective_stage"] == "unstaged" and g["binding_stage"] not in ("unstaged", "before_tag"))
            or (g["effective_stage"] != "unstaged"
                and STAGE_ORDER[g["binding_stage"]] > STAGE_ORDER[g["effective_stage"]])], [])  # fmt: skip
    expect("every_reason_names_its_next_step",
           "every reason of every action carries a class, an owner and a next step",
           [a for a, r in m["actions"].items() for x in r["reasons"]
            if x["class"] not in REASON_CLASSES or x["owner"] not in OWNERS or not x["next_step"]], [])  # fmt: skip
    state_now = {g["id"]: g["state"] for g in m["gates"]}
    probed = {g["id"] for g in spec["gates"] if g.get("probe")}
    expect("no_verifier_finding_leaves_but_by_a_probe",
           "a finding of the verifier report with no open gate has every gate closed by a probe on "
           "committed files: the mapping, a signature or a waiver closes none (D134; on the lane "
           "every finding was open, and D121 and D122 have since recorded the two hosted runs)",
           [f["id"] for f in spec["verifier_findings"]["findings"]
            if not any(state_now[g] == "open" for g in f["gates"])
            and not all(state_now[g] == "closed" and g in probed for g in f["gates"])], [])  # fmt: skip
    tag_reasons = {r["gate"] for r in m["actions"]["tag"]["reasons"]}
    expect("every_open_gate_the_tag_needs_is_a_reason",
           "every open gate that binds before the tag or is unstaged is a reason the tag is refused",
           [g["id"] for g in m["gates"]
            if g["state"] == "open" and g["id"] != "action:tag"
            and g["binding_stage"] in ("before_tag", "unstaged") and g["id"] not in tag_reasons], [])  # fmt: skip
    expect("a_dependency_binds_with_its_dependant",
           "every gate a before-tag gate waits on binds before the tag",
           [d for g in m["gates"] if g["binding_stage"] == "before_tag" for d in g["depends_on"]
            if next(x for x in m["gates"] if x["id"] == d)["binding_stage"] != "before_tag"], [])  # fmt: skip
    hand = {g["id"] for g in spec["gates"]}
    expect("every_closed_hand_written_gate_says_what_is_unchecked",
           "a closed gate of the spec states what its probe does not check",
           [g["id"] for g in m["gates"]
            if g["state"] == "closed" and g["id"] in hand and not g.get("not_checked_by_the_probe")],
           [])  # fmt: skip
    expect("a_decision_gate_step_carries_the_line_and_every_option",
           "the next step of a decision gate that waits on nothing has the signing line and each option",
           [g["id"] for g in m["gates"]
            if g["state"] == "open" and g["options"] and not g["open_dependencies"]
            and not (f"{SIGN}: <entry id> {g['id']}=" in g["next_step"]
                     and all(o["id"] in g["next_step"] for o in g["options"]))], [])  # fmt: skip
    probe_result = m["actions"]["leak_probe"]
    lines = preflight_lines("leak_probe", probe_result, "reviewers")
    expect("preflight_owner_filter_shows_one_owner",
           "with an owner given the preflight text names that owner's reasons and no other owner's",
           [any("owner reviewers" in x for x in lines), any("owner operator" in x for x in lines),
            sum(": refused: " in x for x in lines), sum("] next: " in x for x in lines)],
           [True, False, probe_result["by_owner"]["reviewers"],
            probe_result["by_owner"]["reviewers"]])  # fmt: skip
    expect("reason_counts_add_up",
           "for every action the reasons by class and by owner each sum to the number of reasons",
           [a for a, r in m["actions"].items()
            if not sum(r["by_class"].values()) == sum(r["by_owner"].values()) == r["n_reasons"]],
           [])  # fmt: skip
    for sig_gate in ("issue-25-amount-type", "issue-25-t1real-envelope"):
        expect(f"closure_line_does_not_sign_{sig_gate}",
               "a gate that has its own signature record (D113) is not signed by a closure line",
               state([f"Text.\n\n{SIGN}: D901 {sig_gate}=decided\n\nMore."], sig_gate), "open")  # fmt: skip
    expect("committed_entries_all_ingested_or_own",
           "the committed DECISIONS.md has no entry after the ingested range that the spec does not name",
           entries_not_ingested(spec, base), [])  # fmt: skip
    later = _signed_text(base, ["An entry written after the range."])
    live_tag = refusals("tag", m["gates"], later, root, True, entries_not_ingested(spec, later))
    expect("entry_after_the_range_refuses_the_tag",
           "an entry after the ingested range that the spec does not name is a reason the tag is refused",
           [r["why"] for r in live_tag["reasons"] if r["gate"] == "decisions:not-ingested"],
           ["1 entries of DECISIONS.md are after the range the closure spec accounts for: D901"])  # fmt: skip
    for name, p, want in (
        ("probe_empty_refuses_a_list_with_rows",
         {"type": "json", "path": MATRIX_REL, "pointer": "/gates", "op": "empty"}, False),
        ("probe_json_any_refuses_a_prefix_no_row_has",
         {"type": "json_any", "path": MATRIX_REL, "pointer": "/gates", "key": "id", "prefix": "no-such"}, False),
        ("positive_probe_json_any_finds_a_row",
         {"type": "json_any", "path": MATRIX_REL, "pointer": "/gates", "key": "id", "prefix": "action:"}, True),
        ("probe_text_refuses_a_sentence_the_file_lacks",
         {"type": "text", "path": "ISSUES.md", "quote": "a sentence ISSUES.md does not contain"}, False),
        ("probe_any_of_two_failures_fails",
         {"type": "any", "of": [{"type": "glob_nonempty", "glob": "no/such/*"},
                                {"type": "text", "path": "no/such", "quote": "x"}]}, False),
    ):  # fmt: skip
        expect(name, "a probe of this kind gives this answer on committed files",
               probe(p, root, base, False)[0], want)  # fmt: skip

    def broken(change: Any) -> bool:
        bad = copy.deepcopy(spec)
        change(bad)
        return bool(spec_problems(bad, root))

    def cycle(s: dict[str, Any]) -> None:
        s["gates"][0]["depends_on"].append("freeze:gold-review-bound")

    def unknown_dep(s: dict[str, Any]) -> None:
        s["gates"][0]["depends_on"].append("no-such-gate")

    def untrue_basis(s: dict[str, Any]) -> None:
        s["gates"][0]["stage_basis"]["quote"] = "a sentence ISSUES.md does not contain"

    def drop_issue(s: dict[str, Any]) -> None:
        s["gates"] = [g for g in s["gates"] if g["issue"] != 26]

    def staged_without_basis(s: dict[str, Any]) -> None:
        g = next(x for x in s["gates"] if x["stage"] == "unstaged")
        g["stage"] = "before_run"

    def drop_freeze_item(s: dict[str, Any]) -> None:
        del s["freeze_overrides"]["seed-decision"]

    def finding_without_gate(s: dict[str, Any]) -> None:
        s["verifier_findings"]["findings"][0]["gates"] = []

    def finding_unknown_gate(s: dict[str, Any]) -> None:
        s["verifier_findings"]["findings"][0]["gates"].append("no-such-gate")

    def entry_left_out(s: dict[str, Any]) -> None:
        del s["decisions_ingested"]["entries"]["D110"]

    def entry_without_gate(s: dict[str, Any]) -> None:
        s["decisions_ingested"]["entries"]["D110"] = {"gates": []}

    def range_past_the_file(s: dict[str, Any]) -> None:
        s["decisions_ingested"]["through"] = "D998"

    def no_evidence(s: dict[str, Any]) -> None:
        g = next(x for x in s["gates"] if x["probe"] is None)
        g["evidence_missing"] = []

    for name, change in (
        ("spec_cycle", cycle), ("spec_unknown_dependency", unknown_dep),
        ("spec_stage_basis_not_in_the_file", untrue_basis), ("spec_issue_without_a_gate", drop_issue),
        ("spec_stage_without_basis", staged_without_basis),
        ("spec_freeze_item_left_out", drop_freeze_item),
        ("spec_gate_without_missing_evidence", no_evidence),
        ("spec_finding_without_a_gate_or_a_reason", finding_without_gate),
        ("spec_finding_with_an_unknown_gate", finding_unknown_gate),
        ("spec_entry_of_the_range_left_out", entry_left_out),
        ("spec_entry_without_a_gate_or_a_reason", entry_without_gate),
        ("spec_range_past_the_last_entry", range_past_the_file),
    ):  # fmt: skip
        expect(name, "a spec changed this way is refused", broken(change), True)
    expect("spec_as_committed", "the committed spec has no problem", spec_problems(spec, root), [])
    return {
        "schema_version": "1.0.0",
        "what": (
            "dry-run refusal controls of scripts/closure_matrix.py on scripted DECISIONS.md "
            "text and scripted specs, in memory. No file of the tree is changed, no model is "
            "called, no test_frozen item is built, no tag is created. A control named positive "
            "shows the others are not vacuous"
        ),
        "decision": spec["decision"],
        "does_not_show": (
            "that a real signature or authorization is right, that a Markdown reader renders a "
            "line as this reader assumes in a context not listed, or anything about the split"
        ),
        "n_controls": len(rows),
        "n_held": sum(r["held"] for r in rows),
        "all_held": all(r["held"] for r in rows),
        "controls": rows,
    }


# --- commands --------------------------------------------------------------------------------


def _compare(files: dict[str, str], write: bool, root: Path = ROOT) -> int:
    stale = [rel for rel, text in files.items()
             if not (root / rel).exists() or _read(root, rel) != text]  # fmt: skip
    if write:
        for rel in stale:
            (root / rel).write_text(files[rel], encoding="utf-8")
        return 0
    for rel in stale:
        print(f"closure: {rel} is stale; run with --write", file=sys.stderr)
    return 1 if stale else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("build", "controls"):
        sub.add_parser(name).add_argument("--write", action="store_true")
    sub.add_parser("status")
    pre = sub.add_parser("preflight")
    pre.add_argument("action", choices=ACTIONS)
    pre.add_argument("--owner", choices=OWNERS, default=None)
    pre.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "build":
            code = _compare(outputs(), args.write)
            m = json.loads(outputs()[MATRIX_REL])
            print(f"closure-matrix: {m['n_gates']} gates, {m['n_open_needed_before_tag']} open and "
                  f"needed before the tag, {m['n_open_workable_now']} open with no open dependency")  # fmt: skip
            return code
        if args.cmd == "controls":
            report = controls()
            code = _compare({CONTROLS_REL: render(report)}, args.write)
            print(f"closure-controls: {report['n_held']} of {report['n_controls']} held")
            return code if report["all_held"] else 1
        m = evaluate(load_spec(), _read(ROOT, "DECISIONS.md"), ROOT, live=True)
        if args.cmd == "status":
            for g in m["gates"]:
                if g["volatile"]:
                    print(f"closure-status: live: {g['id']}: {g['state']} ({g['observed']})")
            for stage, c in m["by_binding_stage"].items():
                print(f"closure-status: {stage}: " + ", ".join(f"{n} {s}" for s, n in c.items()))
            for shown in refused_lines(_read(ROOT, "DECISIONS.md"), all_gates(load_spec(), ROOT)):
                print(f"closure-status: {shown}")
            pending = m["entries_not_ingested"]
            print("closure-status: entries of DECISIONS.md not ingested by the spec: "
                  + (", ".join(pending) if pending else "none"))  # fmt: skip
            return 0
        result = m["actions"][args.action]
        if args.json:
            shown = [r for r in result["reasons"] if args.owner in (None, r["owner"])]
            print(render({"action": args.action, "performs": "nothing", "authorizes": "nothing",
                          **result, "owner_filter": args.owner, "reasons": shown}), end="")  # fmt: skip
            return 2 if result["refused"] else 0
        for line in preflight_lines(args.action, result, args.owner):
            print(line)
        print(f"closure-preflight: {args.action}: "
              + (f"refused on {result['n_reasons']} reasons" if result["refused"] else
                 "no reason found by this tool")
              + "; this command performs nothing and authorizes nothing")  # fmt: skip
        return 2 if result["refused"] else 0
    except ClosureError as exc:
        print(f"closure: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
