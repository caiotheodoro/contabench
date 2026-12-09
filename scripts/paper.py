"""Paper scaffold: every printed value is rendered from a committed artifact, and the gate says so.

`data/paper/paper_values.json` is the specification: each value and each table names a
registered claim (`data/claims/claims.json`) and an artifact that claim's evidence names.
`build` writes `paper/generated/*.tex` from it. `check` fails when a generated file is not what
the tree renders, when a hand-written source carries a number, a number word or a placeholder,
when a value is read from the withdrawn pilot, a model-run summary or the held-out split, or
when the floors, the withdrawn-pilot status or the list of open claims is not included.
The roadmap tables (`scripts/paper_roadmap.py`, DECISIONS.md D133) are built and gated here too:
the evidence matrix, the negative results, the operator's open records, the open closure gates,
the missing experiments, the reproduction commands and the scope.
`pdf` compiles a copy outside the tree and fails on any LaTeX error, unresolved reference or
line that overflows its box.

Two gates, kept apart. `check` is the scaffold gate: it is a step of `make validate` and says
only that the scaffold prints nothing the artifacts do not carry. `check --submission` is the
submission gate: it is not a step of `validate`, it fails today, and it lists by stage what
stands between the scaffold and a paper (`submission_conditions`). The scaffold gate never
reads a submission condition, and passing it says nothing about readiness to submit.

One thing both gates read: the choice of paper. `/submission/paper_choice` is null, or it names
a choice together with the `DECISIONS.md` entry that makes it, and `scripts/paper_choice.py`
reads that entry: it carries the recording line for that choice, nothing withdraws it and no
other entry records a choice that stands (DECISIONS.md D108). `choice` prints the reading.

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
import unicodedata
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import measurement_standing  # noqa: E402
import paper_choice  # noqa: E402
import paper_roadmap  # noqa: E402

from contabench.audit import claims_gate as gate  # noqa: E402
from contabench.audit.positioning import BLOCK  # noqa: E402

SPEC = "data/paper/paper_values.json"
CLAIMS = "data/claims/claims.json"
REGISTRY = "data/prior_art/registry.json"
WITHDRAWAL = "data/manifests/pilot_withdrawal.json"
FREEZE = "data/manifests/freeze_readiness.json"
OUTLINE = "data/paper/fallback_outline.json"
DECISIONS = "DECISIONS.md"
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
    r"|million|millions|percent|twice|thrice|half|halves|third|thirds|quarter|quarters"
    r"|fifth|fifths|tenth|tenths|twofold|threefold|tenfold|double|doubled|triple|tripled"
    r"|per cent|several|couple)\b",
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
# Commands that define a macro or step a counter. With them a source could set a value macro
# by hand or print a quantity without typing a digit. Only the macro file may define.
DEFINING_COMMAND = re.compile(
    r"\\(?:cbdef|def|gdef|edef|xdef|let|futurelet|newcommand|renewcommand|providecommand"
    r"|DeclareRobustCommand|newenvironment|renewenvironment|catcode|newcounter|setcounter"
    r"|addtocounter|stepcounter|refstepcounter|arabic|roman|Roman|alph|Alph|value|number"
    r"|romannumeral|numexpr|dimexpr|char|symbol|loop|foreach|expandafter|usebox|savebox)\b"
)
CBDEF_CALL = re.compile(r"\\cbdef\{")
PACKAGE = re.compile(r"\\(?:usepackage|RequirePackage|documentclass)(?:\[[^\]]*\])?\{([^}]*)\}")
ALLOWED_PACKAGES = frozenset({"article", "fontenc", "fullpage", "booktabs", "longtable", "array"})
# Pointers of the withdrawal manifest that lead into the withdrawn runs themselves.
REFUSED_POINTERS = ((WITHDRAWAL, "/runs"), (WITHDRAWAL, "/reason/mixed_gold/by_arm"))
MODEL_RUN_KEYS = ("model_id", "model", "provider")
SPLIT_KEYS = ("split", "target_split", "reference_split")
HELD_OUT = "test_frozen"
PAPER_CHOICES = paper_choice.PAPER_CHOICES
DECISION_ID = paper_choice.DECISION_ID
OVERFULL = re.compile(r"Overfull \\hbox \(([0-9.]+)pt too wide\)")
OVERFULL_LIMIT_PT = Decimal("1")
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
        return r"\cbcode{" + _breakable(match.group(1)) + "}"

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


def _breakable(text: str) -> str:
    return tex_escape(text).replace("/", r"/\allowbreak{}").replace(r"\_", r"\_\allowbreak{}")


def tex_code(text: str) -> str:
    return r"\cbcode{" + _breakable(text) + "}"


def _longtable(widths: tuple[str, ...], caption: str, label: str, header: str) -> str:
    """A ragged-right longtable: narrow justified columns leave rivers and overflow."""
    cols = "".join(f">{{\\raggedright\\arraybackslash}}p{{{w}\\linewidth}}" for w in widths)
    head = f"\\toprule\n{header} \\\\\n\\midrule\n"
    return (
        f"\\begin{{longtable}}{{@{{}}{cols}@{{}}}}\n"
        f"\\caption{{{caption}}}\\label{{{label}}}\\\\\n"
        f"{head}\\endfirsthead\n{head}\\endhead\n"
    )


_LONGTABLE_END = "\\bottomrule\n\\end{longtable}\n"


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
    if kind == "code":
        # An identifier set in type, breakable after a separator and inside a long run.
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._/-]+", value):
            raise PaperError(f"{what}: {value!r} is not an identifier")
        runs = re.sub(r"([A-Za-z0-9]{10})(?=[A-Za-z0-9])", r"\1\\allowbreak{}", value)
        return (
            r"\cbcode{" + runs.replace("/", r"/\allowbreak{}").replace("-", r"-\allowbreak{}") + "}"
        )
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
    spec = load_artifact(root / SPEC)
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
        f"Checklist items by stage: {stages}. Source: {tex_code(FREEZE)}. \\claim[C-NOT-FROZEN]\n\n"
    )
    choice = spec["submission"]["paper_choice"]
    chosen = (
        "not decided; the decision is the operator's"
        if choice is None
        else f"{tex_escape(choice)} (decision {tex_escape(str(spec['submission']['decision']))})"
    )
    out.append(
        f"\\textbf{{Which paper is written:}} {chosen}. Source: {tex_code(SPEC)}, "
        f"{tex_code('/submission')}.\n\n"
    )
    out.append(
        "\\textbf{Gates.} The scaffold gate holds for the tree these files were built from "
        "and says only that nothing printed here is typed by hand. The submission gate is a "
        "separate check, is not passed, and is not a step of the exit condition; "
        "Table~\\ref{tab:gates} lists its conditions and Table~\\ref{tab:freeze-open} the "
        "checklist items that do not pass. \\claim[C-NOT-FROZEN]\n"
    )
    out.append("\\end{cbstatus}\n")
    return "".join(out)


def render_freeze_open(root: Path) -> str:
    """Freeze checklist items that do not pass, in the checklist's own words."""
    freeze = load_artifact(root / FREEZE)
    out = [
        _longtable(
            ("0.27", "0.1", "0.08", "0.47"),
            "Freeze checklist items that do not pass, as the checklist states them. "
            f"Source: {tex_code(FREEZE)}. \\claim[C-NOT-FROZEN]",
            "tab:freeze-open",
            "Item & Stage & Status & Detail",
        )
    ]
    open_items = [i for i in freeze["items"] if i["status"] != "pass"]
    for item in open_items:
        out.append(
            f"{tex_id(item['id'])} & "
            f"{tex_escape(item['stage'].replace('_', ' '))} & {tex_escape(item['status'])} & "
            f"{tex_text(item['detail'])} \\\\\n"
        )
    if not open_items:
        out.append("\\multicolumn{4}{@{}l}{every item passes} \\\\\n")
    out.append(_LONGTABLE_END)
    return "".join(out)


def _claim_rows(root: Path, statuses: tuple[str, ...], invert: bool = False) -> list[dict]:
    claims = load_artifact(root / CLAIMS)["claims"]
    rows = [c for c in claims if (c["status"] in statuses) != invert]
    for claim in rows:
        if claim["status"] != "supported" and not (claim.get("blocked_on") or claim.get("reason")):
            raise PaperError(f"{claim['id']}: not supported and names neither blocker nor reason")
    return rows


def render_open_claims(root: Path) -> str:
    """Every claim that is neither supported nor retired, with what it waits for."""
    out = [
        _longtable(
            ("0.22", "0.1", "0.3", "0.3"),
            "Registered claims this document does not make, with what each waits for. "
            f"Nothing in this table is a finding. Source: {tex_code(CLAIMS)}.",
            "tab:open-claims",
            "Claim & Status & Statement & Waits for",
        )
    ]
    rows = _claim_rows(root, ("supported", "retired"), invert=True)
    for claim in rows:
        out.append(
            f"{tex_id(claim['id'])} & "
            f"{tex_escape(claim['status'].replace('_', ' '))} & {tex_text(claim['statement'])} & "
            f"{tex_text(claim.get('blocked_on') or claim['reason'])} \\\\\n"
        )
    if not rows:
        out.append("\\multicolumn{4}{@{}l}{no registered claim is open} \\\\\n")
    out.append(_LONGTABLE_END)
    return "".join(out)


def render_retired_claims(root: Path) -> str:
    """Labels the project used and took back, each with the reason. A negative result each."""
    out = [
        _longtable(
            ("0.24", "0.34", "0.34"),
            "Labels the project used for itself and retired, with the reason each was taken "
            "back. A hand-written source that uses a retired term fails the gate. "
            f"Source: {tex_code(CLAIMS)}.",
            "tab:retired-claims",
            "Claim & Statement as it was made & Reason retired",
        )
    ]
    rows = _claim_rows(root, ("retired",))
    for claim in rows:
        out.append(
            f"{tex_id(claim['id'])} & {tex_text(claim['statement'])} & "
            f"{tex_text(claim['reason'])} \\\\\n"
        )
    if not rows:
        out.append("\\multicolumn{3}{@{}l}{no label has been retired} \\\\\n")
    out.append(_LONGTABLE_END)
    return "".join(out)


def argument_rows(root: Path, spec: dict[str, Any]) -> list[tuple[dict[str, Any], list[str]]]:
    """Each step of the argument with the claims it rests on that are not supported today."""
    status = {c["id"]: c["status"] for c in load_artifact(root / CLAIMS)["claims"]}
    rows = []
    for step in spec["argument"]:
        unknown = [c for c in step["claims"] if c not in status]
        if unknown or not step["claims"]:
            raise PaperError(f"argument step {step['id']}: claims {unknown or 'missing'}")
        rows.append((step, [c for c in step["claims"] if status[c] != "supported"]))
    return rows


def render_argument(root: Path, spec: dict[str, Any]) -> str:
    """The argument a paper would make, step by step, and whether each step stands today.

    Whether a step stands is read from the register: it stands when every claim it rests on is
    `supported`. The step text is the specification's; the state is never typed.
    """
    out = [
        _longtable(
            ("0.12", "0.36", "0.24", "0.2"),
            "The steps of the argument and the registered claims each rests on. A step stands "
            "when every claim it names is supported in the register; otherwise the claims that "
            "are not supported are listed, and Table~\\ref{tab:open-claims} says what each "
            f"waits for. Sources: {tex_code(SPEC)}, {tex_code('/argument')}; {tex_code(CLAIMS)}.",
            "tab:argument",
            "Needed by & Step & Rests on & State",
        )
    ]
    for step, missing in argument_rows(root, spec):
        state = (
            "stands" if not missing else "does not stand: " + ", ".join(tex_id(c) for c in missing)
        )
        out.append(
            f"{tex_escape(step['paper'])} & {tex_text(step['step'])} & "
            f"{', '.join(tex_id(c) for c in step['claims'])} & {state} \\\\\n"
        )
    out.append(_LONGTABLE_END)
    return "".join(out)


# --------------------------------------------------------------------------- submission gate


def outline_missing(root: Path) -> list[tuple[str, str, list[str]]]:
    """(section, slot, what is missing) for every slot of the fallback outline not met today."""
    outline = load_artifact(root / OUTLINE)
    status = {c["id"]: c["status"] for c in load_artifact(root / CLAIMS)["claims"]}
    rows = []
    for section in outline["sections"]:
        for slot in section["slots"]:
            missing = []
            for need in slot["needs"]:
                if "not_built" in need:
                    missing.append(str(need["not_built"]))
                elif "claim_supported" in need:
                    if status.get(need["claim_supported"]) != "supported":
                        missing.append(
                            f"{need['claim_supported']} is {status.get(need['claim_supported'])}"
                        )
                elif "path" in need:
                    # File needs are checked by scripts/build_evidence_matrix.py against the
                    # whole tree; here only a pointer into a JSON artifact is re-read.
                    target = root / need["path"]
                    if "pointer" in need and target.is_file():
                        try:
                            value = gate.resolve_pointer(load_artifact(target), need["pointer"])
                        except (KeyError, IndexError, ValueError, TypeError):
                            missing.append(f"`{need['path']}` has no `{need['pointer']}`")
                            continue
                        if "equals" in need and value != need["equals"]:
                            missing.append(f"`{need['path']}` `{need['pointer']}` differs")
                else:
                    raise PaperError(f"outline slot {slot['slot']!r}: unknown need {need!r}")
            if missing:
                rows.append((section["id"], slot["slot"], missing))
    return rows


def submission_conditions(root: Path = ROOT) -> list[dict[str, Any]]:
    """What a submission needs beyond the scaffold gate, read from committed artifacts only.

    Each row: id, stage, holds (True, False, or None when no file can say), detail, source.
    Nothing here reads the clone or the LaTeX installation, so the rows are the same on every
    machine and can be printed in the document. `runtime_problems` adds the checks that are not.
    """
    spec = load_artifact(root / SPEC)
    withdrawal = load_artifact(root / WITHDRAWAL)
    freeze = load_artifact(root / FREEZE)
    claims = {c["id"]: c for c in load_artifact(root / CLAIMS)["claims"]}
    sub = spec["submission"]
    rows: list[dict[str, Any]] = []

    def add(cid: str, stage: str, holds: bool | None, detail: str, source: str) -> None:
        rows.append({"id": cid, "stage": stage, "holds": holds, "detail": detail, "source": source})

    choice = sub["paper_choice"]
    # Read again here, and not taken from the scaffold gate: a caller that asks only for the
    # conditions must not be told a choice is recorded that no entry makes (D108).
    unmade = choice_problems(root, sub)
    add(
        "paper-choice-recorded",
        "operator decision",
        choice is not None and not unmade,
        "no choice is recorded; the decision is the operator's and is a dated entry"
        if choice is None and not unmade
        else f"{choice}, by decision {sub['decision']}"
        if not unmade
        else f"the choice does not stand: {'; '.join(unmade)}",
        f"{SPEC} /submission",
    )
    status = str(withdrawal.get("status"))
    add(
        "pilot-not-withdrawn",
        "before tag",
        status != "withdrawn",
        f"the model-arm pilot is {status} (decision {withdrawal.get('decision')})",
        WITHDRAWAL,
    )
    add(
        "ready-to-tag",
        "before tag",
        freeze.get("ready_to_tag") is True,
        f"the checklist reads ready to tag {freeze['tag']}: "
        + ("yes" if freeze.get("ready_to_tag") is True else "no"),
        f"{FREEZE} /ready_to_tag",
    )
    for stage in freeze["by_stage"]:
        failing = [i for i in freeze["items"] if i["stage"] == stage and i["status"] != "pass"]
        add(
            f"freeze-items-{stage.replace('_', '-')}",
            stage.replace("_", " "),
            not failing,
            "every item passes"
            if not failing
            else "not passing: " + ", ".join(f"{i['id']} ({i['status']})" for i in failing),
            f"{FREEZE} /items",
        )
    for name in PAPER_CHOICES:
        needed = sub["choices"][name]
        open_claims = [c for c in needed["claims"] if claims[c]["status"] != "supported"]
        slots = outline_missing(root) if needed.get("outline") else []
        parts = []
        if open_claims:
            parts.append("claims not supported: " + ", ".join(open_claims))
        if slots:
            parts.append(
                "outline slots not met: " + "; ".join(f"{sec}: {slot}" for sec, slot, _ in slots)
            )
        add(
            f"claims-of-the-{name}-paper",
            "before paper",
            not parts,
            ("; ".join(parts) or "every claim and slot it needs is met")
            + ("" if choice == name else " (this paper is not the recorded choice)"),
            CLAIMS if not needed.get("outline") else f"{CLAIMS}; {needed['outline']}",
        )
    return rows


RUNTIME_CONDITIONS = (
    (
        "tag-exists-in-clone",
        "the registration tag exists in the clone the paper is built from",
    ),
    (
        "artifacts-committed-unmodified",
        "every file the paper reads is tracked by git and unmodified in the work tree",
    ),
    (
        "compiles-without-warning",
        "the document compiles with no error, unresolved reference or overflowing line; a "
        "missing LaTeX engine fails this gate, where the scaffold gate skips the compilation",
    ),
)


def render_gates(root: Path) -> str:
    """The two gates side by side: what the scaffold gate holds, what submission still needs."""
    out = [
        _longtable(
            ("0.25", "0.13", "0.12", "0.42"),
            "The submission gate, which this document does not pass. Each condition is read "
            "from a committed file; a condition marked run time is decided in the clone and "
            "cannot be printed here. The scaffold gate is a different check: it is a step of "
            "the exit condition, it holds, and it reads none of these conditions. "
            f"Sources: {tex_code(SPEC)}, {tex_code(WITHDRAWAL)}, {tex_code(FREEZE)}, "
            f"{tex_code(CLAIMS)}, {tex_code(OUTLINE)}. \\claim[C-NOT-FROZEN]",
            "tab:gates",
            "Condition & Stage & State & Detail",
        )
    ]
    words = {True: "holds", False: "does not hold", None: "not machine-checked"}
    for row in submission_conditions(root):
        out.append(
            f"{tex_id(row['id'])} & {tex_escape(row['stage'])} & {words[row['holds']]} & "
            f"{tex_text(row['detail'])} \\\\\n"
        )
    for cid, text in RUNTIME_CONDITIONS:
        out.append(f"{tex_id(cid)} & run time & decided in the clone & {tex_text(text)} \\\\\n")
    out.append(_LONGTABLE_END)
    return "".join(out)


def read_artifacts(root: Path, spec: dict[str, Any]) -> list[str]:
    """Every file a generated file is rendered from, in first-use order."""
    seen: list[str] = []
    for rel in [e["artifact"] for e in spec["values"] + spec["tables"]] + [
        SPEC, WITHDRAWAL, FREEZE, CLAIMS, OUTLINE, REGISTRY,
    ]:  # fmt: skip
        if rel not in seen:
            seen.append(rel)
    return seen + [rel for rel in paper_roadmap.inputs(root) if rel not in seen]


def render_provenance(root: Path, spec: dict[str, Any]) -> str:
    """Two tables: the files read, with a digest of each, and where each printed value sits."""
    letters = {}
    out = [
        _longtable(
            ("0.06", "0.5", "0.18", "0.16"),
            "Every file a generated part of this document is read from, with the leading "
            "characters of its SHA-256 when the generated files were built. The specification "
            "is listed with the rest; its own digest is the one of the file as committed.",
            "tab:artifacts",
            "Key & File & Kind & SHA-256",
        )
    ]
    kinds = spec["artifact_kinds"]
    for n, rel in enumerate(read_artifacts(root, spec)):
        alphabet = "abcdefghijklmnopqrstuvwxyz"
        letters[rel] = alphabet[n] if n < 26 else alphabet[n // 26 - 1] + alphabet[n % 26]
        if rel not in kinds:
            raise PaperError(f"{rel}: the specification states no kind under /artifact_kinds")
        try:
            held = measurement_standing.held(root, rel)
        except measurement_standing.StandingError as exc:
            raise PaperError(str(exc)) from exc
        kind = kinds[rel] if held is None else f"{kinds[rel]}; held as {held.standing}, not printed"
        out.append(
            f"{letters[rel]} & {tex_code(rel)} & {tex_escape(kind)} & "
            f"{tex_code(sha256_file(root / rel)[:12])} \\\\\n"
        )
    out.append(_LONGTABLE_END)
    out.append(
        _longtable(
            ("0.3", "0.2", "0.06", "0.36"),
            "Where every printed value and generated table comes from: the claim it is bound "
            "to, the file by its key in Table~\\ref{tab:artifacts}, and the pointer read.",
            "tab:provenance",
            "Value or table & Claim & File & Pointer",
        )
    )
    entries = [(e["key"], e["claim"], e["artifact"], e["pointer"]) for e in spec["values"]]
    entries += [(t["name"], t["claim"], t["artifact"], t["rows_pointer"]) for t in spec["tables"]]
    fixed = (
        ("status", "C-PILOT-WITHDRAWN", WITHDRAWAL, ""),
        ("status", "C-NOT-FROZEN", FREEZE, ""),
        ("status", "", SPEC, "/submission"),
        ("tab-freeze-open", "C-NOT-FROZEN", FREEZE, "/items"),
        ("tab-argument", "", SPEC, "/argument"),
        ("tab-argument", "", CLAIMS, "/claims"),
        ("tab-gates", "C-NOT-FROZEN", SPEC, "/submission"),
        ("tab-gates", "C-NOT-FROZEN", WITHDRAWAL, "/status"),
        ("tab-gates", "C-NOT-FROZEN", FREEZE, "/items"),
        ("tab-gates", "C-NOT-FROZEN", CLAIMS, "/claims"),
        ("tab-gates", "C-NOT-FROZEN", OUTLINE, "/sections"),
        ("tab-open-claims", "", CLAIMS, "/claims"),
        ("tab-retired-claims", "", CLAIMS, "/claims"),
        ("references", "", REGISTRY, "/works"),
    )
    for key, claim, artifact, pointer in (*entries, *fixed):
        out.append(
            f"{tex_id(key)} & {tex_id(claim)} & {letters[artifact]} & "
            f"{tex_code(pointer) if pointer else 'whole file'} \\\\\n"
        )
    out.append(_LONGTABLE_END)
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
        "tab-argument": render_argument(root, spec),
        **{t["name"]: render_table(root, t) for t in spec["tables"]},
        "tab-gates": render_gates(root),
        "tab-freeze-open": render_freeze_open(root),
        "tab-open-claims": render_open_claims(root),
        "tab-retired-claims": render_retired_claims(root),
        "tab-provenance": render_provenance(root, spec),
        "references": render_references(root),
        **paper_roadmap.render(sys.modules[__name__], root),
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
        try:
            held = measurement_standing.held(root, artifact)
        except measurement_standing.StandingError as exc:
            return [str(exc)]
        if held is not None:
            source = f", which quotes the bytes of {held.via}" if held.via else ""
            problems.append(
                f"{key}: {artifact}{source} is {held.standing} measurement evidence "
                f"({measurement_standing.STANDING} {held.record}, {held.decision}); no value "
                "or table is printed from it"
            )
        if tracked is not None and artifact not in tracked:
            problems.append(f"{key}: {artifact} is not tracked by git")
        if (root / artifact).is_symlink() or root.resolve() not in (
            root / artifact
        ).resolve().parents:
            problems.append(f"{key}: {artifact} is a link or leaves the tree")
        doc = load_artifact(root / artifact)
        if isinstance(doc, dict) and doc.get("split") == HELD_OUT:
            problems.append(f"{key}: {artifact} is a result on the held-out split")
        elif _names_held_out(doc):
            problems.append(f"{key}: {artifact} carries a result on the held-out split")
        if isinstance(doc, dict) and any(k in doc for k in MODEL_RUN_KEYS):
            problems.append(
                f"{key}: {artifact} is the summary of a model run; a model-arm value enters "
                "the paper by a dated DECISIONS.md entry, not by this specification"
            )
        pointers = [entry.get("pointer", entry.get("rows_pointer", ""))]
        for rel, prefix in REFUSED_POINTERS:
            if artifact == rel and any(q == prefix or q.startswith(prefix + "/") for q in pointers):
                problems.append(f"{key}: {artifact}{prefix} describes the withdrawn runs; refused")
        for text in [entry.get("caption", ""), entry.get("row_header", "")] + [
            c.get("header", "") + " " + c.get("null_text", "") for c in entry.get("columns", [])
        ]:
            problems += [f"{key}: specification text: {p}" for p in text_problems(text)]
    problems += structure_problems(spec, claims, root)
    problems += paper_roadmap.null_text_problems(spec)
    problems += paper_roadmap.problems(sys.modules[__name__], root, tracked)
    if problems:
        return problems
    for name, text in _try_render(root):
        problems.append(f"{name}: {text}")
    return problems


def _names_held_out(doc: Any) -> bool:
    """A split field anywhere in the artifact that names the held-out split."""
    if isinstance(doc, dict):
        return any(
            (k in SPLIT_KEYS and v == HELD_OUT) or _names_held_out(v) for k, v in doc.items()
        )
    if isinstance(doc, list):
        return any(_names_held_out(v) for v in doc)
    return False


def structure_problems(spec: dict[str, Any], claims: dict[str, Any], root: Path) -> list[str]:
    """The argument steps, the artifact kinds and the submission block are well-formed."""
    by_id = {c["id"]: c for c in claims["claims"]}
    problems: list[str] = []
    steps = spec.get("argument")
    if not isinstance(steps, list) or not steps:
        return [f"{SPEC}: /argument is a non-empty list of steps"]
    seen: set[str] = set()
    for step in steps:
        sid = str(step.get("id", "?"))
        if not KEY.fullmatch(sid) or sid in seen:
            problems.append(f"argument step {sid}: an id is unique lower-case words, no digit")
        seen.add(sid)
        if step.get("paper") not in ("both", *PAPER_CHOICES):
            problems.append(f"argument step {sid}: paper is both, temporal or fallback")
        cited = step.get("claims") or []
        if not cited:
            problems.append(f"argument step {sid}: a step names the claims it rests on")
        problems += [f"argument step {sid}: unknown claim {c}" for c in cited if c not in by_id]
        text = str(step.get("step", ""))
        if not text:
            problems.append(f"argument step {sid}: no text")
        problems += [f"argument step {sid}: {p}" for p in text_problems(text)]
        problems += gate.document_problems(text, claims, label=f"argument step {sid}", root=root)
    kinds = spec.get("artifact_kinds")
    if not isinstance(kinds, dict):
        return problems + [f"{SPEC}: /artifact_kinds is an object"]
    for rel, kind in kinds.items():
        problems += [f"{SPEC}: kind of {rel}: {p}" for p in text_problems(str(kind))]
    sub = spec.get("submission")
    if not isinstance(sub, dict) or set(sub.get("choices", {})) != set(PAPER_CHOICES):
        return problems + [f"{SPEC}: /submission names the choices {', '.join(PAPER_CHOICES)}"]
    for name, needed in sub["choices"].items():
        for cid in needed.get("claims", []):
            if cid not in by_id:
                problems.append(f"{SPEC}: /submission/choices/{name}: unknown claim {cid}")
        if needed.get("outline") not in (None, OUTLINE):
            problems.append(f"{SPEC}: /submission/choices/{name}: the outline is {OUTLINE}")
    return problems + choice_problems(root, sub)


def choice_problems(root: Path, sub: dict[str, Any]) -> list[str]:
    """The choice of paper is null, or the entry named makes it and nothing unmakes it.

    The reading of `DECISIONS.md` is `scripts/paper_choice.py` (DECISIONS.md D108): the entry
    carries a recording line for the choice, no line withdraws it, and no other entry records a
    choice that stands. A choice the file records while the specification is null fails too.
    """
    problems = [
        f"{SPEC}: {p}"
        for p in paper_choice.duplicate_keys((root / SPEC).read_text(encoding="utf-8"))
    ]
    choice, decision = sub.get("paper_choice"), sub.get("decision")
    log = root / DECISIONS
    reading = paper_choice.read_choices(log.read_text(encoding="utf-8")) if log.is_file() else None
    if choice is None:
        if decision is not None:
            problems.append(f"{SPEC}: /submission names a decision and no choice")
        if reading is not None:
            problems += [f"{SPEC}: {p}" for p in paper_choice.unrecorded_problems(reading)]
    elif not isinstance(choice, str) or choice not in PAPER_CHOICES:
        problems.append(f"{SPEC}: /submission/paper_choice is null or one of {PAPER_CHOICES}")
    elif not isinstance(decision, str) or not DECISION_ID.fullmatch(decision):
        problems.append(
            f"{SPEC}: the choice of paper is the operator's and is recorded by a dated "
            f"{DECISIONS} entry; /submission/decision names none"
        )
    elif reading is None:
        problems.append(f"{SPEC}: /submission/decision {decision} is not an entry of {DECISIONS}")
    else:
        problems += [
            f"{SPEC}: /submission/decision {p}"
            for p in paper_choice.standing_problems(reading, choice, decision)
        ]
    return problems


def withdrawn_identifiers(root: Path) -> list[str]:
    """Run names and model identifiers of the withdrawn pilot, from its manifest."""
    runs = load_artifact(root / WITHDRAWAL).get("runs", [])
    names = {str(r[k]) for r in runs for k in ("run", "model_id") if r.get(k)}
    names |= {n.rsplit("/", 1)[-1] for n in names}
    return sorted(n for n in names if len(n) > 3)


def contamination_problems(text: str, identifiers: list[str]) -> list[str]:
    """A withdrawn run or its model named in paper text, or a numeral that is not ASCII."""
    problems = [
        f"names {i!r}, a run or model of the withdrawn pilot" for i in identifiers if i in text
    ]
    for ch in sorted(set(text)):
        if ord(ch) > 127 and unicodedata.category(ch).startswith("N"):
            problems.append(f"numeral {ch!r} ({unicodedata.name(ch, 'unnamed')}) is typed")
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


def unread_files(root: Path) -> list[str]:
    """Files under paper/ that are neither a source this gate reads nor a generated file."""
    paper = root / PAPER
    return sorted(
        p.relative_to(root).as_posix()
        for p in paper.rglob("*")
        if (p.is_file() or p.is_symlink()) and (p.suffix not in SOURCE_SUFFIXES or p.is_symlink())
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
    identifiers = withdrawn_identifiers(root)
    for rel in unread_files(root):
        problems.append(
            f"{rel}: not a file this gate reads; a style, class, data or image file could "
            "carry a figure unseen"
        )
    for rel, text in generated.items():
        problems += [f"{rel}: {p}" for p in contamination_problems(text, identifiers)]
    for rel in sources:
        text = (root / rel).read_text(encoding="utf-8")
        problems += [f"{rel}: {p}" for p in contamination_problems(text, identifiers)]
        if rel == MACROS and CBDEF_CALL.search(COMMENT.sub("", text)):
            problems.append(f"{rel}: a value is defined only in generated/values.tex")
        labels.update(LABEL.findall(COMMENT.sub("", text)))
        problems += gate.document_problems(text, claims, label=rel, root=root)
        if BLOCK.search(text):
            problems.append(f"{rel}: a hand-written source may not declare a generated block")
        for n, raw in enumerate(text.splitlines(), 1):
            problems += [f"{rel}:{n}: {p}" for p in text_problems(raw)]
            line = COMMENT.sub("", raw)
            for match in FORBIDDEN_COMMAND.finditer(line) if rel != MACROS else ():
                problems.append(f"{rel}:{n}: command {match.group(0)} is not traceable")
            for match in DEFINING_COMMAND.finditer(line) if rel != MACROS else ():
                problems.append(
                    f"{rel}:{n}: command {match.group(0)} defines or counts; only {MACROS} "
                    "defines a macro and only generated/values.tex defines a value"
                )
            for group in PACKAGE.findall(line):
                for name in (g.strip() for g in group.split(",")):
                    if name not in ALLOWED_PACKAGES:
                        problems.append(f"{rel}:{n}: package or class {name} is not on the list")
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
    if inputs.count("generated/values") != 1 or inputs.index("generated/values") > min(
        (inputs.index(i) for i in inputs if i.startswith("generated/") and i != "generated/values"),
        default=len(inputs),
    ):
        problems.append(f"{MAIN}: generated/values is included once, before every generated file")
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
    for rel in (
        SPEC, CLAIMS, REGISTRY, WITHDRAWAL, FREEZE, OUTLINE, paper_roadmap.ROADMAP,
        measurement_standing.STANDING,
    ):  # fmt: skip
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


def runtime_problems(root: Path = ROOT) -> list[str]:
    """Submission conditions decided in the clone: the tag, a clean tree, a clean compilation."""
    problems: list[str] = []
    tag = str(load_artifact(root / FREEZE).get("tag"))

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)

    if not (root / ".git").exists():
        problems.append("tag-exists-in-clone: not a git clone, so no tag can be read")
        problems.append("artifacts-committed-unmodified: not a git clone")
    else:
        if git("rev-parse", "-q", "--verify", f"refs/tags/{tag}").returncode != 0:
            problems.append(f"tag-exists-in-clone: the tag {tag} does not exist in this clone")
        spec = load_artifact(root / SPEC)
        read = read_artifacts(root, spec) + hand_sources(root) + sorted(render_all(root))
        dirty = git("status", "--porcelain", "--", *read).stdout.splitlines()
        tracked = tracked_files(root) or set()
        dirty += [f"?? {rel}" for rel in read if rel not in tracked]
        for line in sorted(set(dirty)):
            problems.append(f"artifacts-committed-unmodified: {line.strip()}")
    compile_problems, _ = compile_pdf(root)
    problems += [f"compiles-without-warning: {p}" for p in compile_problems]
    return problems


def submission_problems(root: Path = ROOT, runtime: bool = True) -> list[str]:
    """Why this tree cannot produce a paper for submission. Not a step of validate.

    The scaffold gate is the first condition and is reported under its own name; the rest are
    the rows of `submission_conditions` that do not hold and, unless `runtime` is false, the
    conditions decided in the clone. A manual item counts as not holding: no file says it does.
    """
    problems = [f"scaffold gate: {p}" for p in check(root)]
    if problems:
        return problems
    for row in submission_conditions(root):
        if row["holds"] is not True:
            problems.append(f"submission gate, {row['stage']}: {row['id']}: {row['detail']}")
    if runtime:
        problems += [f"submission gate, run time: {p}" for p in runtime_problems(root)]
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
    for width in OVERFULL.findall(log):
        if Decimal(width) > OVERFULL_LIMIT_PT:
            problems.append(f"{tex} log: a line overflows its box by {width}pt")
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


def choice_report(root: Path = ROOT) -> int:
    """What the log records about the choice of paper, beside what the specification says."""
    sub = load_artifact(root / SPEC)["submission"]
    log = root / DECISIONS
    text = log.read_text(encoding="utf-8") if log.is_file() else ""
    said = {k: sub.get(k) for k in ("paper_choice", "decision")}
    print(f"{SPEC} /submission: {json.dumps(said, default=str)}")
    for line in paper_choice.describe(paper_choice.read_choices(text)):
        print(f"{DECISIONS}: {line}")
    problems = choice_problems(root, sub)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        print(f"paper-choice-check: {len(problems)} problems; no choice stands", file=sys.stderr)
        return 1
    if sub.get("paper_choice") is None:
        print(
            "paper-choice-check: no choice is recorded and no entry makes one; the decision is "
            "the operator's (docs/PAPER.md, Recording the choice of paper)"
        )
    else:
        print(
            f"paper-choice-check: the choice {sub['paper_choice']} stands by entry "
            f"{sub['decision']}; this says the entry carries the line, not that it is right"
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build", help="write paper/generated from the artifacts, then run the gate")
    checker = sub.add_parser("check", help="run the gate; writes nothing")
    checker.add_argument("--submission", action="store_true")
    sub.add_parser(
        "choice",
        help="print what DECISIONS.md records about the choice of paper and whether the "
        "specification says the same; writes nothing and makes no choice",
    )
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
    if args.command == "choice":
        return choice_report()
    if args.command == "check" and args.submission:
        problems = submission_problems()
        if problems and not problems[0].startswith("scaffold gate"):
            print("scaffold gate: clean (this is the gate make validate runs)")
        if problems:
            print("\n".join(problems), file=sys.stderr)
            print(
                f"paper: not ready for submission, {len(problems)} conditions do not hold; "
                "the scaffold gate does not read them",
                file=sys.stderr,
            )
            return 1
        print("paper-submission-check: every condition holds")
        return 0
    problems = check()
    if problems:
        print("\n".join(problems), file=sys.stderr)
        print(f"paper: {len(problems)} problems", file=sys.stderr)
        return 1
    spec = load_artifact(ROOT / SPEC)
    print(
        f"paper-check: clean; {len(spec['values'])} values and {len(spec['tables'])} tables "
        "rendered from artifacts, no typed number, pilot status and floors included; "
        f"{len(paper_roadmap.TABLES)} roadmap tables read from {paper_roadmap.ROADMAP}. "
        "This is the scaffold gate; it does not say the tree is ready for submission "
        "(make paper-submission-check)"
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
