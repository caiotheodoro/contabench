"""Paper scaffold: every printed value is rendered from a committed artifact, and the gate says so.

`data/paper/paper_values.json` is the specification: each value and each table names a
registered claim (`data/claims/claims.json`) and an artifact that claim's evidence names.
`build` writes `paper/generated/*.tex` from it. `check` fails when a generated file is not what
the tree renders, when a hand-written source carries a number, a number word or a placeholder,
when a value is read from the withdrawn pilot, a model-run summary or the held-out split, or
when the floors, the withdrawn-pilot status or the list of open claims is not included.
`pdf` compiles a copy outside the tree and fails on any LaTeX error or unresolved reference.

Arithmetic is `Decimal` on the literal the artifact carries; no value is computed here beyond
rounding to the stated places. No model is called and nothing is scored.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contabench.audit import claims_gate as gate  # noqa: E402
from contabench.audit.positioning import BLOCK  # noqa: E402

SPEC = "data/paper/paper_values.json"
CLAIMS = "data/claims/claims.json"
REGISTRY = "data/prior_art/registry.json"
WITHDRAWAL = "data/manifests/pilot_withdrawal.json"
FREEZE = "data/manifests/freeze_readiness.json"
PAPER = "paper"
GENERATED = "paper/generated"
MAIN = "paper/main.tex"
SOURCE_SUFFIXES = (".md", ".tex", ".txt", ".bib")

KEY = re.compile(r"[a-z]+(?:-[a-z]+)*")
CB = re.compile(r"\\cb\{([^}]*)\}")
CLAIM = re.compile(r"\\claim\[([^\]#]*)\]")
INPUT = re.compile(r"\\(?:input|include)\{([^}]*)\}")
LABEL = re.compile(r"\\label\{([^}]*)\}")
REF = re.compile(r"\\(?:ref|pageref|autoref)\{([^}]*)\}")
CITE = re.compile(r"\\cite[a-z]*\{([^}]*)\}")
BIBITEM = re.compile(r"\\bibitem\{([^}]*)\}")
COMMENT = re.compile(r"(?<!\\)%.*")
# Markers that stand for text not yet written. A scaffold section that cannot be written is
# left out and listed in the generated table of open claims instead.
PLACEHOLDER = re.compile(
    r"\b(?:TBD|TODO|FIXME|XXX|TK|TBA)\b|\?\?|lorem ipsum|\\todo\b|\\missingfigure\b"
    r"|\bplaceholder\b|\bto be (?:added|written|determined|filled|decided)\b|\bcoming soon\b",
    re.IGNORECASE,
)
# A quantity spelled as a word is still a transcribed number. "one", "first" and "second" are
# left out because they are mostly not quantities; docs/PAPER.md says so.
NUMBER_WORD = re.compile(
    r"\b(?:zero|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen|dozens|twenty"
    r"|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|hundreds|thousand|thousands"
    r"|million|millions|percent|twice|thrice|half|halves)\b",
    re.IGNORECASE,
)
# Ways of typesetting a value or pulling in content that this gate cannot trace to an artifact.
FORBIDDEN_COMMAND = re.compile(
    r"\\(?:num|SI|qty|numrange|includegraphics|pgfmathparse|write18|immediate|csname"
    r"|input@path|verbatiminput|lstinputlisting|pgfplotstableread|DTLloaddb)\b"
)
# (prefix, reason, refused only while the pilot is withdrawn): where no value may be read from.
REFUSED_PATHS = (
    ("data/withdrawn/", "withdrawn rows are kept as history and are not a result", False),
    ("results/llm_runs/", "a model-arm run, and the pilot is withdrawn", True),
)
MACROS = "paper/contabench.tex"
MODEL_ARM_CLASSES = ("pilot", "confirmatory")
ENGINES = ("pdflatex",)


class PaperError(ValueError):
    """A value the specification names cannot be rendered as stated."""


# --------------------------------------------------------------------------- reading


def _reject_constant(token: str) -> Any:
    raise PaperError(f"non-finite number {token} in an artifact")


def load_artifact(path: Path) -> Any:
    """JSON with every non-integer number kept as the Decimal of its literal."""
    return json.loads(
        path.read_text(encoding="utf-8"), parse_float=Decimal, parse_constant=_reject_constant
    )


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tracked_files(root: Path) -> set[str] | None:
    """Files git tracks, or None when `root` is not a work tree (an export or a test sandbox)."""
    if not (root / ".git").exists():
        return None
    out = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, check=False)
    return set(out.stdout.split("\n")) - {""} if out.returncode == 0 else None


# --------------------------------------------------------------------------- rendering

_TEX = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    "<": r"\textless{}",
    ">": r"\textgreater{}",
    "|": r"\textbar{}",
    "—": "---",
    "–": "--",
    "“": "``",
    "”": "''",
    "‘": "`",
    "’": "'",
    '"': "''",
    "≥": r"$\geq$",
    "≤": r"$\leq$",
    "×": r"$\times$",
    "→": r"$\rightarrow$",
    "§": r"\S{}",
    "º": r"\textordmasculine{}",
    "ª": r"\textordfeminine{}",
}
_CODE = re.compile(r"`([^`]*)`")


def tex_escape(text: str) -> str:
    return "".join(_TEX.get(ch, ch) for ch in text)


def tex_text(text: str) -> str:
    """Artifact prose as TeX: escaped, with backtick spans set as breakable code."""

    def code(match: re.Match[str]) -> str:
        return r"\cbcode{" + tex_escape(match.group(1)).replace("/", r"/\allowbreak{}") + "}"

    parts, last = [], 0
    for match in _CODE.finditer(text):
        parts.append(tex_escape(text[last : match.start()]))
        parts.append(code(match))
        last = match.end()
    parts.append(tex_escape(text[last:]))
    return "".join(parts)


def tex_id(text: str) -> str:
    """An identifier that may break after a hyphen in a narrow column."""
    return tex_escape(text).replace("-", "-\\allowbreak{}")


def tex_code(text: str) -> str:
    return r"\cbcode{" + tex_escape(text).replace("/", r"/\allowbreak{}") + "}"


def _decimal(value: Any, what: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise PaperError(f"{what}: {value!r} is not a number")
    if isinstance(value, (int, Decimal)):
        number = Decimal(value)
    elif isinstance(value, str):
        try:
            number = Decimal(value)
        except InvalidOperation as exc:
            raise PaperError(f"{what}: {value!r} is not a decimal literal") from exc
    else:
        raise PaperError(f"{what}: {value!r} is not a number")
    if not number.is_finite():
        raise PaperError(f"{what}: {value!r} is not finite")
    return number


def _grouped(digits: str) -> str:
    sign = "-" if digits.startswith("-") else ""
    digits = digits.lstrip("-")
    whole, _, frac = digits.partition(".")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    body = "{,}".join(groups) + (f".{frac}" if frac else "")
    return f"${sign}{body}$" if sign else body


def render_value(value: Any, fmt: dict[str, Any], what: str = "value") -> str:
    """The TeX a value prints as. Strict: a value of the wrong type is an error, never a default."""
    kind = fmt.get("kind")
    if kind == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise PaperError(f"{what}: {value!r} is not an integer")
        return _grouped(str(value))
    if kind in ("decimal", "percent"):
        places = fmt.get("places")
        if isinstance(places, bool) or not isinstance(places, int) or not 0 <= places <= 8:
            raise PaperError(f"{what}: places must be an integer from 0 to 8")
        number = _decimal(value, what)
        if kind == "percent":
            number *= 100
        quantum = Decimal(1).scaleb(-places)
        text = _grouped(format(number.quantize(quantum, rounding=ROUND_HALF_EVEN), "f"))
        return text + (r"\%" if kind == "percent" else "")
    if kind == "text":
        if not isinstance(value, str) or not value:
            raise PaperError(f"{what}: {value!r} is not a non-empty string")
        return tex_escape(value)
    if kind == "date":
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise PaperError(f"{what}: {value!r} is not an ISO date")
        return value
    if kind == "bool":
        if not isinstance(value, bool):
            raise PaperError(f"{what}: {value!r} is not a boolean")
        return "yes" if value else "no"
    raise PaperError(f"{what}: unknown format kind {kind!r}")


def read_value(root: Path, entry: dict[str, Any], suffix: str = "") -> Any:
    doc = load_artifact(root / entry["artifact"])
    pointer = entry.get("pointer", "") + suffix
    try:
        return gate.resolve_pointer(doc, pointer)
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise PaperError(f"{entry['artifact']}{pointer} does not resolve") from exc


def value_tex(root: Path, entry: dict[str, Any]) -> str:
    what = f"{entry['key']} ({entry['artifact']}{entry['pointer']})"
    value = read_value(root, entry)
    if "equals" in entry and value != entry["equals"]:
        raise PaperError(f"{what} is {value!r}, expected {entry['equals']!r}")
    return render_value(value, entry["format"], what)


def _wrap(name: str, body: str) -> str:
    """A generated file is one generated block, so the claims gate treats it as rebuilt text."""
    return (
        f"% <!-- BEGIN GENERATED: {name} -->\n"
        f"% Written by scripts/paper.py build from {SPEC}. Do not edit.\n"
        f"{body}"
        f"% <!-- END GENERATED: {name} -->\n"
    )


def render_values(root: Path, spec: dict[str, Any]) -> str:
    lines = [
        f"\\cbdef{{{entry['key']}}}{{{value_tex(root, entry)}}}% {entry['claim']} "
        f"{entry['artifact']} {entry['pointer']}\n"
        for entry in spec["values"]
    ]
    return "".join(lines)


def render_table(root: Path, table: dict[str, Any]) -> str:
    rows = read_value(root, {"artifact": table["artifact"], "pointer": table["rows_pointer"]})
    if not isinstance(rows, dict) or not rows:
        raise PaperError(f"{table['name']}: {table['rows_pointer']} is not a non-empty object")
    columns = table["columns"]
    out = [
        "\\begin{table}[htbp]\n\\centering\\footnotesize\\setlength{\\tabcolsep}{4pt}\n",
        f"\\caption{{{table['caption']} Source: {tex_code(table['artifact'])}, "
        f"{tex_code(table['rows_pointer'])}. \\claim[{table['claim']}]}}\n",
        f"\\label{{{table['label']}}}\n",
        "\\begin{tabular}{l" + "r" * len(columns) + "}\n\\toprule\n",
        " & ".join([tex_escape(table["row_header"])] + [tex_escape(c["header"]) for c in columns])
        + " \\\\\n\\midrule\n",
    ]
    for name, row in rows.items():
        cells = [tex_code(name)]
        for column in columns:
            what = f"{table['name']} {name}{column['pointer']}"
            try:
                value = gate.resolve_pointer(row, column["pointer"])
            except (KeyError, IndexError, ValueError, TypeError) as exc:
                raise PaperError(f"{what} does not resolve") from exc
            if value is None and "null_text" in column:
                cells.append(tex_escape(column["null_text"]))
            else:
                cells.append(render_value(value, column["format"], what))
        out.append(" & ".join(cells) + " \\\\\n")
    out.append("\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    return "".join(out)


def render_status(root: Path) -> str:
    """What this document is not, read from the withdrawal manifest and the freeze checklist."""
    withdrawal = load_artifact(root / WITHDRAWAL)
    freeze = load_artifact(root / FREEZE)
    out = ["\\begin{cbstatus}\n"]
    out.append(
        "\\textbf{Status of this document.} A scaffold built from committed artifacts. "
        "It is not a paper and reports no model result.\n\n"
    )
    out.append(
        f"\\textbf{{Model-arm pilot:}} {tex_escape(str(withdrawal['status']))} "
        f"(decision {tex_escape(str(withdrawal['decision']))}, "
        f"{tex_escape(str(withdrawal['withdrawn_on']))}). "
        f"{tex_text(str(withdrawal['what_is_withdrawn']))} "
        f"Source: {tex_code(WITHDRAWAL)}. \\claim[C-PILOT-WITHDRAWN]\n\n"
    )
    ready = render_value(freeze["ready_to_tag"], {"kind": "bool"}, "ready_to_tag")
    stages = "; ".join(
        f"{tex_escape(stage.replace('_', ' '))}: "
        + ", ".join(
            f"{render_value(counts[k], {'kind': 'int'}, f'{stage}/{k}')} {k}"
            for k in ("pass", "fail", "manual")
        )
        for stage, counts in freeze["by_stage"].items()
    )
    out.append(
        f"\\textbf{{Pre-registration:}} tag {tex_code(str(freeze['tag']))}, ready to tag: {ready}. "
        f"Checklist items by stage: {stages}. Source: {tex_code(FREEZE)}. \\claim[C-NOT-FROZEN]\n"
    )
    out.append("\\end{cbstatus}\n\n")
    open_items = [i for i in freeze["items"] if i["status"] != "pass"]
    out.append(
        "\\begin{longtable}{@{}p{0.27\\linewidth}p{0.1\\linewidth}p{0.08\\linewidth}"
        "p{0.47\\linewidth}@{}}\n"
        "\\caption{Freeze checklist items that do not pass, as the checklist states them. "
        f"Source: {tex_code(FREEZE)}. \\claim[C-NOT-FROZEN]}}\\label{{tab:freeze-open}}\\\\\n"
        "\\toprule\nItem & Stage & Status & Detail \\\\\n\\midrule\n\\endfirsthead\n"
        "\\toprule\nItem & Stage & Status & Detail \\\\\n\\midrule\n\\endhead\n"
    )
    for item in open_items:
        out.append(
            f"{tex_id(item['id'])} & "
            f"{tex_escape(item['stage'].replace('_', ' '))} & {tex_escape(item['status'])} & "
            f"{tex_text(item['detail'])} \\\\\n"
        )
    if not open_items:
        out.append("\\multicolumn{4}{@{}l}{every item passes} \\\\\n")
    out.append("\\bottomrule\n\\end{longtable}\n")
    return "".join(out)


def render_open_claims(root: Path) -> str:
    """Every claim that is not supported, with what it waits for. Nothing here is a finding."""
    claims = load_artifact(root / CLAIMS)["claims"]
    out = [
        "\\begin{longtable}{@{}p{0.22\\linewidth}p{0.1\\linewidth}p{0.3\\linewidth}"
        "p{0.3\\linewidth}@{}}\n"
        "\\caption{Registered claims this document does not make: open claims with what each "
        "waits for, and retired labels with the reason. "
        f"Source: {tex_code(CLAIMS)}.}}\\label{{tab:open-claims}}\\\\\n"
        "\\toprule\nClaim & Status & Statement & Waits for, or reason retired \\\\\n\\midrule\n\\endfirsthead\n"
        "\\toprule\nClaim & Status & Statement & Waits for, or reason retired \\\\\n\\midrule\n\\endhead\n"
    ]
    rows = [c for c in claims if c["status"] != "supported"]
    for claim in rows:
        why = claim.get("blocked_on") or claim.get("reason")
        if not why:
            raise PaperError(f"{claim['id']}: not supported and names neither blocker nor reason")
        out.append(
            f"{tex_id(claim['id'])} & "
            f"{tex_escape(claim['status'].replace('_', ' '))} & {tex_text(claim['statement'])} & "
            f"{tex_text(why)} \\\\\n"
        )
    if not rows:
        out.append("\\multicolumn{4}{@{}l}{every registered claim is supported} \\\\\n")
    out.append("\\bottomrule\n\\end{longtable}\n")
    return "".join(out)


def render_provenance(root: Path, spec: dict[str, Any]) -> str:
    out = [
        "\\begin{longtable}{@{}p{0.2\\linewidth}p{0.17\\linewidth}p{0.37\\linewidth}"
        "p{0.16\\linewidth}@{}}\n"
        "\\caption{Where every printed value comes from: the claim it is bound to, the artifact "
        "and pointer it is read from, and the leading characters of the SHA-256 of that "
        "artifact when this file was built.}\\label{tab:provenance}\\\\\n"
        "\\toprule\nValue or table & Claim & Artifact and pointer & SHA-256 \\\\\n\\midrule\n\\endfirsthead\n"
        "\\toprule\nValue or table & Claim & Artifact and pointer & SHA-256 \\\\\n\\midrule\n\\endhead\n"
    ]
    entries = [(e["key"], e["claim"], e["artifact"], e["pointer"]) for e in spec["values"]]
    entries += [(t["name"], t["claim"], t["artifact"], t["rows_pointer"]) for t in spec["tables"]]
    fixed = (
        ("status", "C-PILOT-WITHDRAWN", WITHDRAWAL, ""),
        ("status", "C-NOT-FROZEN", FREEZE, ""),
        ("tab-open-claims", "", CLAIMS, "/claims"),
        ("references", "", REGISTRY, "/works"),
    )
    for key, claim, artifact, pointer in (*entries, *fixed):
        out.append(
            f"{tex_id(key)} & "
            f"{tex_id(claim)} & "
            f"{tex_code(artifact)} {tex_code(pointer) if pointer else ''} & "
            f"{tex_code(sha256_file(root / artifact)[:12])} \\\\\n"
        )
    out.append("\\bottomrule\n\\end{longtable}\n")
    return "".join(out)


def render_references(root: Path) -> str:
    """The works the registered claims name, from the fetched registry. No venue is asserted."""
    works = load_artifact(root / REGISTRY)["works"]
    claims = load_artifact(root / CLAIMS)["claims"]
    keys = sorted({k for c in claims for k in c.get("prior_art", [])})
    out = ["\\begin{thebibliography}{99}\n"]
    for key in keys:
        work = works[key]
        kind, _, ident = key.partition(":")
        where = f"arXiv:{work.get('version') or ident}" if kind == "arxiv" else f"doi:{ident}"
        posted = f", first posted {work['published']}" if work.get("published") else ""
        out.append(
            f"\\bibitem{{{key}}} {tex_escape(', '.join(work['authors']))}. "
            f"\\emph{{{tex_escape(work['title'])}}}. {tex_code(where)}{posted}.\n"
        )
    out.append("\\end{thebibliography}\n")
    return "".join(out)


def render_all(root: Path = ROOT) -> dict[str, str]:
    """Relative path -> bytes of every generated file."""
    spec = load_artifact(root / SPEC)
    files = {
        "values": render_values(root, spec),
        "status": render_status(root),
        **{t["name"]: render_table(root, t) for t in spec["tables"]},
        "tab-open-claims": render_open_claims(root),
        "tab-provenance": render_provenance(root, spec),
        "references": render_references(root),
    }
    return {f"{GENERATED}/{name}.tex": _wrap(name, body) for name, body in files.items()}


# --------------------------------------------------------------------------- the gate


def spec_problems(
    spec: dict[str, Any], claims: dict[str, Any], root: Path, tracked: set[str] | None
) -> list[str]:
    """Each value and table is bound to a supported claim and to an artifact that claim names."""
    by_id = {c["id"]: c for c in claims["claims"]}
    try:
        withdrawn = load_artifact(root / WITHDRAWAL).get("status") == "withdrawn"
    except OSError:
        return [f"{WITHDRAWAL} is missing: the pilot status cannot be read"]
    problems: list[str] = []
    if spec.get("rounding") != "ROUND_HALF_EVEN":
        problems.append(f"{SPEC}: rounding must be stated as ROUND_HALF_EVEN")
    seen: set[str] = set()
    entries = [(e.get("key", "?"), e) for e in spec.get("values", [])]
    entries += [(t.get("name", "?"), t) for t in spec.get("tables", [])]
    for key, entry in entries:
        if not KEY.fullmatch(key):
            problems.append(f"{key}: a key is lower-case words joined by hyphens, with no digit")
        if key in seen:
            problems.append(f"{key}: duplicate key")
        seen.add(key)
        claim = by_id.get(entry.get("claim", ""))
        artifact = entry.get("artifact", "")
        if claim is None:
            problems.append(f"{key}: claim {entry.get('claim')!r} is not registered")
            continue
        if claim["class"] in MODEL_ARM_CLASSES:
            problems.append(
                f"{key}: claim {claim['id']} is {claim['class']}; a pilot or confirmatory value "
                "enters the paper by a dated DECISIONS.md entry, not by this specification"
            )
        if claim["status"] != "supported":
            problems.append(f"{key}: claim {claim['id']} is {claim['status']}, not supported")
        if artifact not in {ev["artifact"] for ev in claim.get("evidence", [])}:
            problems.append(f"{key}: {artifact} is not an artifact of {claim['id']}'s evidence")
        for prefix, reason, only_while_withdrawn in REFUSED_PATHS:
            if artifact.startswith(prefix) and (withdrawn or not only_while_withdrawn):
                problems.append(f"{key}: {artifact} is refused: {reason}")
        if "test_frozen" in artifact:
            problems.append(f"{key}: {artifact} names the held-out split")
        if not artifact.endswith(".json") or not (root / artifact).is_file():
            problems.append(f"{key}: {artifact} is not a JSON file in the tree")
            continue
        if tracked is not None and artifact not in tracked:
            problems.append(f"{key}: {artifact} is not tracked by git")
        doc = load_artifact(root / artifact)
        if isinstance(doc, dict) and doc.get("split") == "test_frozen":
            problems.append(f"{key}: {artifact} is a result on the held-out split")
        for text in [entry.get("caption", ""), entry.get("row_header", "")] + [
            c.get("header", "") + " " + c.get("null_text", "") for c in entry.get("columns", [])
        ]:
            problems += [f"{key}: specification text: {p}" for p in text_problems(text)]
    for name, text in _try_render(root):
        problems.append(f"{name}: {text}")
    return problems


def _try_render(root: Path) -> list[tuple[str, str]]:
    try:
        render_all(root)
    except (PaperError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        return [("render", f"{type(exc).__name__}: {exc}")]
    return []


def _masked(text: str) -> str:
    """Text with identifiers the claims gate does not count as numbers blanked, length kept."""
    for pattern in (gate.CLAIM_REF, *gate.NOT_A_NUMBER):
        if pattern.pattern.startswith(("`", "^")):
            continue  # in TeX a backtick opens a quotation, and no list is numbered by hand
        text = pattern.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    return text


def text_problems(text: str) -> list[str]:
    """A number, a number word or a placeholder in text a person typed."""
    problems = []
    for match in gate.NUMBER.finditer(_masked(text)):
        problems.append(f"number {match.group(0)} is typed; print it with \\cb{{key}} from {SPEC}")
    for match in NUMBER_WORD.finditer(text):
        problems.append(
            f"number word {match.group(0)!r} is typed; a quantity is printed with \\cb{{key}}"
        )
    for match in PLACEHOLDER.finditer(text):
        problems.append(f"placeholder {match.group(0)!r}")
    return problems


def hand_sources(root: Path) -> list[str]:
    paper = root / PAPER
    return sorted(
        p.relative_to(root).as_posix()
        for p in paper.rglob("*")
        if p.is_file() and p.suffix in SOURCE_SUFFIXES and GENERATED not in p.as_posix()
    )


def source_problems(root: Path, spec: dict[str, Any], claims: dict[str, Any]) -> list[str]:
    """Hand-written sources: no typed number, every macro resolves and cites its claim."""
    by_id = {c["id"]: c for c in claims["claims"]}
    value_claim = {e["key"]: e["claim"] for e in spec["values"]}
    generated = render_all(root)
    labels: set[str] = set()
    bibkeys: set[str] = set()
    used_keys: set[str] = set()
    for text in generated.values():
        labels.update(LABEL.findall(text))
        bibkeys.update(BIBITEM.findall(text))
        body = "".join(line for line in text.splitlines(True) if not line.startswith("\\cbdef"))
        used_keys.update(CB.findall(body))
    problems: list[str] = []
    cited: set[str] = set()
    refs: list[tuple[str, int, str]] = []
    sources = hand_sources(root)
    for rel in sources:
        text = (root / rel).read_text(encoding="utf-8")
        labels.update(LABEL.findall(COMMENT.sub("", text)))
        problems += gate.document_problems(text, claims, label=rel, root=root)
        if BLOCK.search(text):
            problems.append(f"{rel}: a hand-written source may not declare a generated block")
        for n, raw in enumerate(text.splitlines(), 1):
            problems += [f"{rel}:{n}: {p}" for p in text_problems(raw)]
            line = COMMENT.sub("", raw)
            for match in FORBIDDEN_COMMAND.finditer(line) if rel != MACROS else ():
                problems.append(f"{rel}:{n}: command {match.group(0)} is not traceable")
            line_claims = set(CLAIM.findall(line))
            cited |= line_claims
            for cid in sorted(line_claims - set(by_id)):
                problems.append(f"{rel}:{n}: unknown claim {cid}")
            for key in CB.findall(line):
                used_keys.add(key)
                if key not in value_claim:
                    problems.append(f"{rel}:{n}: \\cb{{{key}}} is not a value of {SPEC}")
                elif value_claim[key] not in line_claims:
                    problems.append(
                        f"{rel}:{n}: \\cb{{{key}}} needs \\claim[{value_claim[key]}] on its line"
                    )
            for target in INPUT.findall(line):
                path = (root / PAPER / target).with_suffix(".tex")
                if ".." in target or target.startswith("/") or not path.is_file():
                    problems.append(f"{rel}:{n}: \\input{{{target}}} is not a file under paper/")
            refs += [(rel, n, r) for r in REF.findall(line)]
            for group in CITE.findall(line):
                for key in (k.strip() for k in group.split(",")):
                    if key not in bibkeys:
                        problems.append(f"{rel}:{n}: \\cite{{{key}}} is not a registered work")
    for rel, n, target in refs:
        if target not in labels:
            problems.append(f"{rel}:{n}: \\ref{{{target}}} has no label")
    for key in sorted(set(value_claim) - used_keys):
        problems.append(f"{SPEC}: value {key} is printed nowhere; remove it or use it")
    main = root / MAIN
    if not main.is_file():
        return problems + [f"{MAIN} is missing"]
    body = COMMENT.sub("", main.read_text(encoding="utf-8"))
    inputs = INPUT.findall(body)
    for required in spec["required_inputs"]:
        if required not in inputs:
            problems.append(f"{MAIN}: required generated file {required} is not included")
    first_section = body.find("\\section")
    status = body.find("\\input{generated/status}")
    if status == -1 or (first_section != -1 and status > first_section):
        problems.append(f"{MAIN}: the status block comes before the first section")
    for cid in spec["required_claims"]:
        if cid not in cited:
            problems.append(f"{MAIN}: required claim {cid} is cited by no hand-written source")
    return problems


def generated_problems(root: Path, claims: dict[str, Any]) -> list[str]:
    """The committed generated files are what the tree renders, and nothing else is there."""
    problems: list[str] = []
    expected = render_all(root)
    for rel, text in expected.items():
        path = root / rel
        if not path.is_file():
            problems.append(f"{rel} is missing; run scripts/paper.py build")
        elif path.read_text(encoding="utf-8") != text:
            problems.append(f"{rel} is not what the artifacts render; run scripts/paper.py build")
    folder = root / GENERATED
    for path in sorted(folder.glob("*")) if folder.is_dir() else []:
        rel = path.relative_to(root).as_posix()
        if rel not in expected:
            problems.append(f"{rel} is not a file this builder writes")
    gated = set(claims["gated_documents"])
    for rel in [*hand_sources(root), *expected]:
        if rel not in gated:
            problems.append(f"{rel}: paper source is not in gated_documents of {CLAIMS}")
    return problems


def check(root: Path = ROOT, tracked: set[str] | None = None) -> list[str]:
    """The whole gate. Empty when the scaffold may be compiled."""
    for rel in (SPEC, CLAIMS, REGISTRY, WITHDRAWAL, FREEZE):
        if not (root / rel).is_file():
            return [f"{rel} is missing"]
    spec = load_artifact(root / SPEC)
    claims = gate.load_claims(root / CLAIMS)
    problems = gate.register_problems(claims, root=root)
    tracked = tracked_files(root) if tracked is None else tracked
    problems += spec_problems(spec, claims, root, tracked)
    if problems:
        return problems
    return generated_problems(root, claims) + source_problems(root, spec, claims)


def submission_problems(root: Path = ROOT) -> list[str]:
    """Why this tree cannot produce a paper for submission. Not a step of validate."""
    problems = check(root)
    withdrawal = load_artifact(root / WITHDRAWAL)
    if withdrawal.get("status") == "withdrawn":
        problems.append(f"the model-arm pilot is withdrawn ({withdrawal.get('decision')})")
    freeze = load_artifact(root / FREEZE)
    if freeze.get("ready_to_tag") is not True:
        problems.append(f"the tree is not ready for the tag {freeze.get('tag')}")
    for item in freeze["items"]:
        if item["status"] != "pass":
            problems.append(f"freeze item {item['id']} ({item['stage']}) is {item['status']}")
    return problems


def build(root: Path = ROOT) -> list[str]:
    files = render_all(root)
    folder = root / GENERATED
    folder.mkdir(parents=True, exist_ok=True)
    for path in folder.glob("*.tex"):
        if path.relative_to(root).as_posix() not in files:
            path.unlink()
    for rel, text in files.items():
        (root / rel).write_text(text, encoding="utf-8")
    return sorted(files)


# --------------------------------------------------------------------------- compiling

LOG_FAILURES = (
    re.compile(r"^! .*", re.MULTILINE),
    re.compile(r"LaTeX Warning: (?:Reference|Citation|Label\(s\) may have changed).*"),
    re.compile(r"LaTeX Warning: There were (?:undefined|multiply-defined).*"),
    re.compile(r"LaTeX Warning: Label .* multiply defined.*"),
)


def engine() -> str | None:
    return next((e for e in ENGINES if shutil.which(e)), None)


def compile_pdf(root: Path = ROOT, out: Path | None = None) -> tuple[list[str], Path | None]:
    """Compile a copy of paper/ outside the tree. Any error or unresolved reference is a failure."""
    tex = engine()
    if tex is None:
        return [f"no LaTeX engine on PATH (looked for {', '.join(ENGINES)})"], None
    work = Path(tempfile.mkdtemp(prefix="contabench_paper_"))
    shutil.copytree(root / PAPER, work / PAPER)
    cwd = work / PAPER
    command = [tex, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "main.tex"]
    problems: list[str] = []
    for _ in range(3):
        run = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
        log = (cwd / "main.log").read_text(encoding="utf-8", errors="replace")
        if run.returncode != 0:
            errors = LOG_FAILURES[0].findall(log) or [run.stdout[-400:]]
            return [f"{tex} failed: {e}" for e in errors[:5]], None
        if "Rerun to get" not in log and "may have changed" not in log:
            break
    for pattern in LOG_FAILURES:
        problems += [f"{tex} log: {m}" for m in pattern.findall(log)]
    pdf = cwd / "main.pdf"
    if not pdf.is_file():
        problems.append(f"{tex} wrote no PDF")
    if problems:
        return problems, None
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        shutil.copy(pdf, out / "contabench_scaffold.pdf")
        pdf = out / "contabench_scaffold.pdf"
    return [], pdf


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build", help="write paper/generated from the artifacts, then run the gate")
    checker = sub.add_parser("check", help="run the gate; writes nothing")
    checker.add_argument("--submission", action="store_true")
    pdf = sub.add_parser("pdf", help="run the gate, then compile a copy outside the tree")
    pdf.add_argument("--out", type=Path, default=Path("/tmp/contabench_paper"))
    args = parser.parse_args()
    if args.command == "build":
        try:
            written = build()
        except PaperError as exc:
            print(f"paper: {exc}", file=sys.stderr)
            return 1
        print(f"paper: wrote {len(written)} generated files")
    if args.command == "check" and args.submission:
        problems = submission_problems()
    else:
        problems = check()
    if problems:
        print("\n".join(problems), file=sys.stderr)
        print(f"paper: {len(problems)} problems", file=sys.stderr)
        return 1
    spec = load_artifact(ROOT / SPEC)
    print(
        f"paper-check: clean; {len(spec['values'])} values and {len(spec['tables'])} tables "
        "rendered from artifacts, no typed number, pilot status and floors included"
    )
    if args.command == "pdf":
        problems, path = compile_pdf(out=args.out)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
        print(f"paper-pdf: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
