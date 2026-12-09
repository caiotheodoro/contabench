"""Roadmap tables of the paper scaffold: what is supported, what failed, what is undecided.

`data/paper/paper_roadmap.json` is the specification, hand-written and free of numbers. The
state of every row is read from a committed file when the tables are built, never typed:

- `tab-evidence-matrix`: every registered claim with its class, status and evidence files.
- `tab-negative-results`: results against the project's own work, each held to the artifact
  that carries it. A row whose artifact stops saying so fails the gate; it does not fade.
- `tab-operator-open`: every record an operator's decision would be written in, with the open
  value it holds. A record that is no longer open is printed only with the entry that decides it.
- `tab-closure-open`: every gate of the closure matrix that is not closed.
- `tab-missing-experiments`: the experiments no file of the tree carries, with the claims and
  gates each would move and what each needs. An open claim or an open evidence gate that no
  experiment names fails the gate, and so does an experiment whose product exists.
- `tab-reproducibility`: Makefile targets, whether each is a step of the exit condition (read
  from the Makefile), what each needs and whether a file of the tree makes it fail today.
- `tab-scope`: what the artifacts cover, each row printing a value read from one.

`scripts/paper.py` calls `render` and `problems` and passes itself, so the rules for text,
artifacts and rendering are the paper gate's own. Nothing here calls a model, scores anything,
builds a split or decides a question left to the operator (DECISIONS.md D133).
"""

from __future__ import annotations

import glob as globbing
import json
import re
import subprocess
from pathlib import Path
from typing import Any

import measurement_standing as standing

ROADMAP = "data/paper/paper_roadmap.json"
CLOSURE = "data/manifests/closure_matrix.json"
MAKEFILE = "Makefile"
ISSUES = "ISSUES.md"
TABLES = (
    "tab-evidence-matrix",
    "tab-negative-results",
    "tab-operator-open",
    "tab-closure-open",
    "tab-missing-experiments",
    "tab-reproducibility",
    "tab-scope",
)
NEGATIVE_KINDS = (
    "withdrawn",
    "negative",
    "survivor",
    "superseded",
    "not run",
    "uncorrected",
    "not derived",
)
# A negative row whose evidence is an adopted statute-mutant run carries this machine-checked
# provenance schema. It is deliberately narrower than the adoption record: the byte-identity
# classes alone may be rendered as byte identity, and anything weaker must use another schema
# rather than respell those words.
PROVENANCE_SCHEMA = "contabench.paper_negative_provenance.v1"
PROVENANCE_SCHEMA_KILLS_SUPPORTED = "contabench.paper_negative_provenance_kills_supported.v1"
PROVENANCE_KIND = "adopted_statute_mutant_run"
PROVENANCE_KEYS = {
    "schema",
    "kind",
    "artifact",
    "report_path_pointer",
    "report_sha256_pointer",
    "run_commit_pointer",
    "run_in_clone_pointer",
    "tracked_files_changed_pointer",
    "evidence_class_pointer",
    "evidence_class_equals",
    "differing_files_pointer",
    "differing_files",
    "run_commit_relation_to_head",
    "claim_limit",
}
PROVENANCE_POINTERS = {
    "report_path_pointer": "report_path",
    "report_sha256_pointer": "report_sha256",
    "run_commit_pointer": "run_commit",
    "run_in_clone_pointer": "run_in_clone",
    "tracked_files_changed_pointer": "tracked_files_changed",
    "evidence_class_pointer": "evidence_class",
    "differing_files_pointer": "differing_files",
}
PROVENANCE_POINTER_VALUES = {
    "report_path_pointer": "/report/path",
    "report_sha256_pointer": "/report/sha256",
    "run_commit_pointer": "/report/run_on/commit",
    "run_in_clone_pointer": "/bytes_of_the_run/commit_is_in_this_clone",
    "tracked_files_changed_pointer": "/report/run_on/tracked_files_changed",
    "evidence_class_pointer": "/evidence_class",
    "differing_files_pointer": "/files_that_differ",
}
PROVENANCE_DIFFERING = {
    "identical": "no_differing_hashed_files",
    "identical_but_for_files_never_run": "only_files_never_run",
}
PROVENANCE_DIFFERING_KILLS_SUPPORTED = {"kills_supported": "not_byte_identity"}
PROVENANCE_CLAIM_LIMIT = "planted_mutant_rows_only"
PROVENANCE_RELATION = "ancestor_not_head"
NEVER_RUN_EFFECT = "none"
NEVER_RUN_WHY = "no test of the file is run on a mutant (D105)"
# In a row with machine-checked provenance, the place of the run and the byte-identity class
# are generated from the adoption record. Hand-written text that asserts either is refused:
# even a correct-looking negation belongs in the generated sentence, where it cannot drift.
BLURRED_PROVENANCE_TEXT = re.compile(
    r"\b(?:run|made|executed)\s+(?:of|on)\s+(?:the\s+)?(?:[\w-]+\s+){0,3}"
    r"(?:head|tree|checkout)\b|\bbyte[- ]identical\b",
    re.IGNORECASE,
)
EXPERIMENT_NEEDS = (
    "model calls",
    "the held-out split",
    "an operator decision",
    "professional reviewers",
    "an outside party",
    "a long local run",
    "a later commit",
)
REPRODUCTION_NEEDS = ("nothing beyond the lockfile", "network", "a LaTeX engine", "a long run")
PAPERS = ("both", "temporal", "fallback", "neither")
# Top-level `status` values that mean a record waits for the operator. A committed JSON file
# under these folders that carries one must be a row of `operator_records`.
OPEN_STATUSES = ("unsigned", "not_enrolled")
RECORD_GLOBS = ("data/manifests/*.json", "data/paper/*.json", "data/closure/*.json")
# Gates of these kinds wait for evidence somebody has to produce; each open one must be named
# by a row of `experiments`, so missing evidence cannot be left off the map.
EVIDENCE_KINDS = ("evidence", "external")
# A null or an open state is printed in words. These do not say that something is undecided.
BLANK_TEXT = re.compile(r"^\W*$|^\s*(?:n/?a|nil|null|none|tbd|0+|-+)\s*$", re.IGNORECASE)
ISSUE_HEADING = re.compile(r"^## (\d+)\. ", re.MULTILINE)
TARGET = re.compile(r"^([A-Za-z0-9_.-]+):(?!=)", re.MULTILINE)
MAKE_STEP = re.compile(r"^\t\$\(MAKE\) ([A-Za-z0-9_.-]+)\s*$", re.MULTILINE)
SHA_PREFIX = 12


def inputs(root: Path) -> list[str]:
    """Every file the roadmap reads, so a test sandbox can copy them."""
    spec = json.loads((root / ROADMAP).read_text(encoding="utf-8"))
    files = {ROADMAP, CLOSURE, MAKEFILE, ISSUES}
    for section in ("operator_records", "negative_results", "scope"):
        files |= {row["artifact"] for row in spec.get(section, []) if row.get("artifact")}
    for row in spec.get("negative_results", []):
        provenance = row.get("provenance") or {}
        if isinstance(provenance, dict) and provenance.get("artifact"):
            files.add(provenance["artifact"])
    for row in spec.get("reproduction", []):
        probe = row.get("fails_today_while") or {}
        files |= {probe["artifact"]} if probe.get("artifact") else set()
    for rel in open_status_records(root):
        files.add(rel)
    files.add(standing.STANDING)
    return sorted(f for f in files if (root / f).is_file())


def open_status_records(root: Path) -> dict[str, str]:
    """Committed JSON records whose top-level status says they wait for the operator."""
    found: dict[str, str] = {}
    for pattern in RECORD_GLOBS:
        for name in sorted(globbing.glob(str(root / pattern))):
            try:
                doc = json.loads(Path(name).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(doc, dict) and doc.get("status") in OPEN_STATUSES:
                found[Path(name).relative_to(root).as_posix()] = str(doc["status"])
    return found


def makefile_targets(root: Path) -> tuple[set[str], set[str]]:
    """(every target, the targets `validate` runs), read from the Makefile."""
    text = (root / MAKEFILE).read_text(encoding="utf-8")
    targets = set(TARGET.findall(text))
    match = re.search(r"^validate:.*\n((?:\t.*\n)*)", text, re.MULTILINE)
    return targets, set(MAKE_STEP.findall(match.group(1))) if match else set()


def _resolve(P: Any, root: Path, artifact: str, pointer: str) -> Any:
    return P.gate.resolve_pointer(P.load_artifact(root / artifact), pointer)


def _probe(P: Any, root: Path, row: dict[str, Any]) -> tuple[bool, str]:
    """(the state the row names still holds, what the file says) for a row with a `state`."""
    state = row["state"]
    if "absent" in state:
        hits = sorted(globbing.glob(str(root / state["absent"])))
        return not hits, "no such file" if not hits else f"{len(hits)} files match"
    value = _resolve(P, root, row["artifact"], row["pointer"])
    if "equals" in state:
        return value == state["equals"], _show(value)
    if state.get("nonempty") is True:
        return isinstance(value, (list, dict)) and bool(value), _show(value)
    raise P.PaperError(f"{row.get('id')}: a state is absent, equals or nonempty")


def _show(value: Any) -> str:
    """An artifact value as short text: a scalar as JSON, a short list of strings by member."""
    if isinstance(value, list) and value and all(isinstance(v, str) for v in value):
        return ", ".join(value) if len(value) <= 6 else f"{len(value)} entries"
    if isinstance(value, (list, dict)):
        return f"{len(value)} entries"
    return value if isinstance(value, str) else json.dumps(value, default=str)


def git_commit_relation(root: Path, commit: Any) -> str | None:
    """`head`, `ancestor_not_head`, `not_ancestor`, `not_in_clone` or `malformed`.

    `None` means this copy has no usable git history, so the paper gate cannot read the
    relation here; a rendering still names the run commit and never calls it this tree.
    """
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        return "malformed"
    if not (root / ".git").exists():
        return None

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=10)

    if git("cat-file", "-e", f"{commit}^{{commit}}").returncode != 0:
        return "not_in_clone"
    head = git("rev-parse", "HEAD")
    if head.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", head.stdout.strip()):
        return None
    if commit == head.stdout.strip():
        return "head"
    ancestor = git("merge-base", "--is-ancestor", commit, "HEAD")
    if ancestor.returncode == 0:
        return "ancestor_not_head"
    if ancestor.returncode == 1:
        return "not_ancestor"
    return None


def _provenance_values(P: Any, root: Path, row: dict[str, Any]) -> dict[str, Any]:
    """The values a provenance schema points at in its adoption record."""
    prov = row["provenance"]
    artifact = prov["artifact"]
    return {
        name: _resolve(P, root, artifact, prov[key]) for key, name in PROVENANCE_POINTERS.items()
    }


def _provenance_problems(
    P: Any, root: Path, where: str, row: dict[str, Any], tracked: set[str] | None
) -> list[str]:
    """Refusals of the adopted-statute-mutant-run provenance schema.

    The schema is intentionally strict: an unknown key is not ignored, a byte-identity class
    must carry its matching differing-file rule, the adoption record must name the same report
    bytes the row reads, and the run commit must be an ancestor of the head commit of this checkout
    rather than that head commit whenever git can answer that here.
    """
    found: list[str] = []
    prov = row.get("provenance")
    if prov is None:
        if row.get("kind") == "superseded":
            return [
                f"{where}: a superseded row carries provenance; the tree the replacement "
                "evidence ran on is not left to the wording"
            ]
        return []
    if not isinstance(prov, dict):
        return [f"{where}: provenance is an object"]
    if BLURRED_PROVENANCE_TEXT.search(str(row.get("what", ""))):
        found.append(
            f"{where}: the row text asserts the place of the run or byte identity; those "
            "are generated from the adoption record and cannot be blurred"
        )
    missing = sorted(PROVENANCE_KEYS - set(prov))
    unknown = sorted(set(prov) - PROVENANCE_KEYS)
    if missing or unknown:
        found.append(
            f"{where}: provenance keys are exactly the schema; missing {missing or 'none'}, "
            f"unknown {unknown or 'none'}"
        )
        return found
    wrong_pointers = sorted(
        key for key, pointer in PROVENANCE_POINTER_VALUES.items() if prov[key] != pointer
    )
    if wrong_pointers:
        found.append(
            f"{where}: provenance pointers are fixed by the schema; wrong: "
            f"{', '.join(wrong_pointers)}"
        )
    if prov["schema"] not in {PROVENANCE_SCHEMA, PROVENANCE_SCHEMA_KILLS_SUPPORTED}:
        found.append(
            f"{where}: provenance schema is {PROVENANCE_SCHEMA} or "
            f"{PROVENANCE_SCHEMA_KILLS_SUPPORTED}"
        )
    kills_supported_schema = prov["schema"] == PROVENANCE_SCHEMA_KILLS_SUPPORTED
    if prov["kind"] != PROVENANCE_KIND:
        found.append(f"{where}: provenance kind is {PROVENANCE_KIND}")
    if prov["claim_limit"] != PROVENANCE_CLAIM_LIMIT:
        found.append(
            f"{where}: claim_limit is {PROVENANCE_CLAIM_LIMIT}; no wider claim is rendered"
        )
    if prov["run_commit_relation_to_head"] != PROVENANCE_RELATION:
        found.append(
            f"{where}: an adopted run names its commit as {PROVENANCE_RELATION}; it is never "
            "respelled as a run of this tree"
        )
    allowed_differing = (
        PROVENANCE_DIFFERING_KILLS_SUPPORTED if kills_supported_schema else PROVENANCE_DIFFERING
    )
    if prov["evidence_class_equals"] not in allowed_differing:
        if kills_supported_schema:
            found.append(
                f"{where}: evidence_class_equals is kills_supported under the weaker schema; "
                "byte identity is never claimed"
            )
        else:
            found.append(
                f"{where}: evidence_class_equals is one of "
                f"{', '.join(PROVENANCE_DIFFERING)}; a weaker adoption is not byte identity"
            )
    elif prov["differing_files"] != allowed_differing[prov["evidence_class_equals"]]:
        found.append(
            f"{where}: differing_files does not match evidence_class_equals; byte identity, "
            "its exception and its absence cannot be blurred"
        )
    bad = _artifact(P, root, where, prov.get("artifact"), tracked)
    if bad:
        found.extend(bad)
        return found
    try:
        values = _provenance_values(P, root, row)
    except (KeyError, IndexError, ValueError, TypeError):
        found.append(f"{where}: a provenance pointer does not resolve")
        return found

    if values["report_path"] != row.get("artifact"):
        found.append(
            f"{where}: the adoption record names {values['report_path']!r}, not the report "
            f"artifact the row reads ({row.get('artifact')!r})"
        )
    report_path = root / str(row.get("artifact"))
    if report_path.is_file():
        digest = P.sha256_file(report_path)
        if values["report_sha256"] != digest:
            found.append(
                f"{where}: the adoption record names another SHA-256 for the report; the "
                "same report bytes are required"
            )
    if values["run_in_clone"] is not True:
        found.append(f"{where}: the bytes of the run commit are not recorded as in this clone")
    if values["tracked_files_changed"] != []:
        found.append(f"{where}: the run was not clean: tracked files changed")
    if values["evidence_class"] != prov["evidence_class_equals"]:
        found.append(
            f"{where}: the adoption class is {values['evidence_class']!r}, not "
            f"{prov['evidence_class_equals']!r}; update the row or do not quote byte identity"
        )

    files = values["differing_files"]
    if prov["differing_files"] == "no_differing_hashed_files":
        if files != []:
            found.append(
                f"{where}: hashed suite files differ; 'identical' cannot be read as bytes "
                "of an unchanged suite"
            )
    elif prov["differing_files"] == "not_byte_identity":
        if not isinstance(files, list) or not files:
            found.append(
                f"{where}: the weaker schema requires the differing hashed files that defeat "
                "byte identity"
            )
    elif prov["differing_files"] == "only_files_never_run":
        if not isinstance(files, list) or not files:
            found.append(f"{where}: no differing file is listed for the never-run exception")
        else:
            never_run = set()
            if report_path.is_file():
                report_doc = P.load_artifact(report_path)
                never_run = {
                    entry for entry in report_doc.get("tests_not_run", {}) if "::" not in entry
                }
            bad_files = [
                f.get("path", "?")
                for f in files
                if not isinstance(f, dict)
                or f.get("effect") != NEVER_RUN_EFFECT
                or f.get("why") != NEVER_RUN_WHY
                or f.get("path") not in never_run
            ]
            if bad_files:
                found.append(
                    f"{where}: differing hashed files are not only files the report says "
                    f"were never run on a mutant: {', '.join(map(str, bad_files))}"
                )
    relation = git_commit_relation(root, values["run_commit"])
    if relation is not None and relation != prov["run_commit_relation_to_head"]:
        found.append(
            f"{where}: the run commit is {relation.replace('_', ' ')} here, not "
            f"{prov['run_commit_relation_to_head'].replace('_', ' ')}"
        )
    return found


def _provenance_note(P: Any, root: Path, row: dict[str, Any]) -> str:
    """The generated provenance sentence of a negative-result row.

    The sentence is generated rather than trusted to the row's hand-written text. It names the
    run commit, the adoption class and the exact byte-identity exception, and it states the
    narrow claim the evidence supports.
    """
    if not row.get("provenance"):
        return ""
    values = _provenance_values(P, root, row)
    cls = values["evidence_class"]
    files = values["differing_files"]
    if cls == "identical":
        byte_text = P.tex_text("no hashed suite file differs")
    elif cls == "identical_but_for_files_never_run":
        paths = ", ".join(_code(P, f["path"]) for f in files)
        byte_text = (
            P.tex_text(
                "the differing hashed suite files are only files whose tests the run left out "
                "as a whole: "
            )
            + paths
        )
    elif cls == "kills_supported":
        byte_text = P.tex_text(
            "byte identity does not hold; the record supports every killed row whose named "
            "behaviour test still stands and does not reverify survivors on this tree"
        )
    else:
        byte_text = P.tex_text("the byte-identity class required by this row does not hold")
    commit = _code(P, values["run_commit"][:SHA_PREFIX])
    return (
        f" {P.tex_text('Provenance: the run was clean on commit')} {commit}"
        f"{P.tex_text('; that commit is required to be an ancestor of the head commit of this checkout and not that head commit. The adoption record names the same report bytes and classes it ')}"
        f"{_code(P, cls)}{P.tex_text(': ')}{byte_text}"
        f"{P.tex_text('. Scope of support: adopted evidence for the planted mutant rows of that run only; it is a measurement of the suite bytes named by the adoption record, not proof that no statutory defect remains, and not the missing named-defect matrix.')}"
    )


def _said(P: Any, text: str) -> str:
    """What a file says, set as breakable code when it is one long identifier."""
    return _code(P, text) if re.fullmatch(r"[A-Za-z0-9._/-]{16,}", text) else P.tex_text(text)


def _code(P: Any, text: str) -> str:
    """Code that may break inside a long run and after a hyphen, where the text allows it."""
    if re.fullmatch(r"[A-Za-z0-9./-]+", text):
        return P.render_value(text, {"kind": "code"})
    return P.tex_code(text).replace("-", "-\\allowbreak{}")


def _gates(P: Any, root: Path) -> dict[str, dict[str, Any]]:
    return {g["id"]: g for g in P.load_artifact(root / CLOSURE)["gates"]}


# --------------------------------------------------------------------------- rendering


def render(P: Any, root: Path) -> dict[str, str]:
    spec = P.load_artifact(root / ROADMAP)
    claims = P.load_artifact(root / P.CLAIMS)["claims"]
    return {
        "tab-evidence-matrix": _evidence(P, root, claims),
        "tab-negative-results": _negatives(P, root, spec),
        "tab-operator-open": _operator(P, root, spec),
        "tab-closure-open": _closure(P, root),
        "tab-missing-experiments": _experiments(P, root, spec, claims),
        "tab-reproducibility": _reproduction(P, root, spec),
        "tab-scope": _scope(P, root, spec),
    }


def _evidence(P: Any, root: Path, claims: list[dict[str, Any]]) -> str:
    out = [
        P._longtable(
            ("0.2", "0.12", "0.1", "0.2", "0.24"),
            "Every registered claim with the files its evidence names and the first characters "
            "of the SHA-256 of each as committed. A claim with no file is not supported and "
            "says so. The table says which files a claim rests on; it is not evidence that the "
            f"claim is true. Source: {P.tex_code(P.CLAIMS)}.",
            "tab:evidence-matrix",
            "Claim & Class & Status & Evidence files & Scope",
        )
    ]
    for claim in claims:
        files = sorted({ev["artifact"] for ev in claim.get("evidence", [])})
        cells = [
            f"{_code(P, rel)} {_code(P, P.sha256_file(root / rel)[:SHA_PREFIX])}" for rel in files
        ]
        out.append(
            f"{P.tex_id(claim['id'])} & {P.tex_escape(claim['class'])} & "
            f"{P.tex_escape(claim['status'].replace('_', ' '))} & "
            f"{'; '.join(cells) or 'no file'} & {P.tex_text(claim.get('scope', ''))} \\\\\n"
        )
    out.append(P._LONGTABLE_END)
    return "".join(out)


def row_held(P: Any, root: Path, row: dict[str, Any]) -> standing.Held | None:
    """The standing that holds a negative-result row: its own file's, else its provenance's.

    An unreadable standing record is a `PaperError`: nothing is printed on a guess.
    """
    provenance = row.get("provenance")
    files = [row.get("artifact")]
    if isinstance(provenance, dict):
        files.append(provenance.get("artifact"))
    try:
        for rel in files:
            if isinstance(rel, str):
                found = standing.held(root, rel)
                if found is not None:
                    return found
    except standing.StandingError as exc:
        raise P.PaperError(str(exc)) from exc
    return None


def _withheld(P: Any, row: dict[str, Any], held: standing.Held) -> tuple[str, str, str, str]:
    """The four cells of a negative-result row whose file is held.

    Generated, never the row's own wording: the kind is `withheld`, the standing is in the text, and no count, list,
    verdict or run commit of the held file is printed. The digest names which bytes are held.
    """
    reads = (
        f"The file this row reads quotes the digest of {P.tex_code(held.via)}, which is"
        if held.via
        else "The file this row reads is"
    )
    text = (
        f"{P.tex_text('Withheld.')} {reads} "
        f"{P.tex_text('recorded as ' + held.standing + ' measurement evidence by row')} "
        f"{_code(P, held.record)} {P.tex_text('of')} {P.tex_code(standing.STANDING)}"
        f"{P.tex_text(': no count, list or verdict of that file is printed here, and no statement of this document rests on it. The row is kept so that the measurement is not hidden. Its wording returns only when the record says, by a dated entry, that those bytes left the tree.')}"
    )
    said = (
        f"{_code(P, row['artifact'] + ' ' + row['pointer'])}: "
        f"{P.tex_text('not printed; the held bytes are')} "
        f"{_code(P, held.sha256[:SHA_PREFIX])}"
    )
    recorded = f"{row['decision']}" + (f", issue {row['issue']}" if row.get("issue") else "")
    return "withheld", text, said, f"{recorded}; held by {held.decision}"


def _negatives(P: Any, root: Path, spec: dict[str, Any]) -> str:
    out = [
        P._longtable(
            ("0.12", "0.31", "0.3", "0.13"),
            "Results against the project's own work, each read from the file that carries it "
            "when the document is built. A row whose file stops saying so fails the scaffold "
            "gate, so a negative result leaves this table only by a change the gate sees. "
            f"Source: {P.tex_code(ROADMAP)}, {P.tex_code('/negative_results')}.",
            "tab:negative-results",
            "Kind & Result & What the file says & Recorded in",
        )
    ]
    for row in spec["negative_results"]:
        held = row_held(P, root, row)
        if held is not None:
            kind, text, said, recorded = _withheld(P, row, held)
            out.append(f"{P.tex_escape(kind)} & {text} & {said} & {P.tex_escape(recorded)} \\\\\n")
            continue
        _, said = _probe(P, root, row)
        where = row["state"].get("absent") or f"{row['artifact']} {row['pointer']}"
        recorded = f"{row['decision']}" + (f", issue {row['issue']}" if row.get("issue") else "")
        out.append(
            f"{P.tex_escape(row['kind'])} & {P.tex_text(row['what'])}"
            f"{_provenance_note(P, root, row)} & "
            f"{_code(P, where)}: {P.tex_text(said)} & {P.tex_escape(recorded)} \\\\\n"
        )
    out.append(P._LONGTABLE_END)
    return "".join(out)


def decided_by(P: Any, root: Path, row: dict[str, Any]) -> Any:
    """The entry a row names as deciding its record: typed, or read from the record itself."""
    if row.get("decided_by_pointer"):
        try:
            return _resolve(P, root, row["artifact"], row["decided_by_pointer"])
        except (KeyError, IndexError, ValueError, TypeError):
            return None
    return row.get("decided_by")


def operator_rows(P: Any, root: Path, spec: dict[str, Any]) -> list[tuple[dict[str, Any], bool]]:
    """Each operator record with whether the file still holds its open value."""
    rows = []
    for row in spec["operator_records"]:
        value = _resolve(P, root, row["artifact"], row["pointer"])
        rows.append((row, value == row["open_value"]))
    return rows


def _operator(P: Any, root: Path, spec: dict[str, Any]) -> str:
    out = [
        P._longtable(
            ("0.3", "0.28", "0.18", "0.1"),
            "Records in which a decision of the operator would be written, and what each "
            "holds. A record is printed as open while its file holds the open value, and "
            "nothing in this document reads an open record as a decision either way. "
            f"Source: {P.tex_code(ROADMAP)}, {P.tex_code('/operator_records')}.",
            "tab:operator-open",
            "Decision & Record & State & Tracked in",
        )
    ]
    for row, is_open in operator_rows(P, root, spec):
        state = (
            f"open: the file holds {P.tex_text(_show(row['open_value']))}"
            if is_open
            else f"decided by {P.tex_escape(str(decided_by(P, root, row)))}"
        )
        out.append(
            f"{P.tex_text(row['what'])} & {_code(P, row['artifact'])} "
            f"{_code(P, row['pointer'])} & {state} & issue {P.tex_escape(str(row['issue']))} "
            "\\\\\n"
        )
    out.append(P._LONGTABLE_END)
    return "".join(out)


def open_gates(P: Any, root: Path) -> list[dict[str, Any]]:
    return [g for g in P.load_artifact(root / CLOSURE)["gates"] if g["state"] != "closed"]


def _closure(P: Any, root: Path) -> str:
    out = [
        P._longtable(
            ("0.21", "0.1", "0.1", "0.07", "0.37"),
            "Every gate of the closure matrix that is not closed, with its owner, its stage and "
            "its state as the matrix records them. No gate is closed, signed or waived by "
            f"being listed. Source: {P.tex_code(CLOSURE)}, {P.tex_code('/gates')}.",
            "tab:closure-open",
            "Gate & Owner & Stage & State & What it asks for",
        )
    ]
    rows = open_gates(P, root)
    for gate in rows:
        out.append(
            f"{P.tex_id(gate['id'])} & {P.tex_escape(gate['owner'].replace('_', ' '))} & "
            f"{P.tex_escape(gate['stage'].replace('_', ' '))} & {P.tex_escape(gate['state'])} & "
            f"{P.tex_text(gate['title'])} \\\\\n"
        )
    if not rows:
        out.append("\\multicolumn{5}{@{}l}{every gate is closed} \\\\\n")
    out.append(P._LONGTABLE_END)
    return "".join(out)


def _experiments(P: Any, root: Path, spec: dict[str, Any], claims: list[dict[str, Any]]) -> str:
    status = {c["id"]: c["status"] for c in claims}
    gates = _gates(P, root)
    out = [
        P._longtable(
            ("0.09", "0.24", "0.22", "0.17", "0.13"),
            "Experiments and evidence that no file of the tree carries. Each row names the "
            "claims and gates it would move, with the state of each read from the register and "
            "the closure matrix, and what it needs. None was run for this document, and a row "
            "that needs model calls or the held-out split is not authorized in this tree. "
            f"Source: {P.tex_code(ROADMAP)}, {P.tex_code('/experiments')}.",
            "tab:missing-experiments",
            "Needed by & Experiment & Claims and gates it would move & Would produce & Needs",
        )
    ]
    for row in spec["experiments"]:
        moved = [f"{P.tex_id(c)} ({P.tex_escape(status[c])})" for c in row.get("claims", [])]
        moved += [
            f"{P.tex_id(g)} ({P.tex_escape(gates[g]['state'])})" for g in row.get("gates", [])
        ]
        produce = row.get("produces")
        out.append(
            f"{P.tex_escape(row['paper'])} & {P.tex_text(row['what'])} & {', '.join(moved)} & "
            f"{_code(P, produce) + ', absent' if produce else 'no path fixed'} & "
            f"{P.tex_escape('; '.join(row['needs']))} \\\\\n"
        )
    out.append(P._LONGTABLE_END)
    return "".join(out)


def reproduction_rows(P: Any, root: Path, spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Each target with what the tree says about it: a step of validate, failing today or not."""
    _, steps = makefile_targets(root)
    rows = []
    for row in spec["reproduction"]:
        probe = row.get("fails_today_while")
        fails, said = (False, "")
        if probe:
            fails, said = _probe(P, root, {"id": row["target"], "state": probe, **probe})
        rows.append({**row, "in_validate": row["target"] in steps, "fails": fails, "said": said})
    return rows


def _reproduction(P: Any, root: Path, spec: dict[str, Any]) -> str:
    out = [
        P._longtable(
            ("0.17", "0.27", "0.1", "0.13", "0.18"),
            "Commands that rebuild or check what this document reads. Whether a command is a "
            "step of the exit condition is read from the Makefile; whether it fails today is "
            "read from the file named, and no command was run to fill this table. "
            f"Sources: {P.tex_code(ROADMAP)}, {P.tex_code('/reproduction')}; "
            f"{P.tex_code(MAKEFILE)}.",
            "tab:reproducibility",
            "Command & What it rebuilds or checks & Exit condition & Needs & State today",
        )
    ]
    for row in reproduction_rows(P, root, spec):
        probe = row.get("fails_today_while") or {}
        where = probe.get("absent") or f"{probe.get('artifact')} {probe.get('pointer')}"
        state = (
            f"fails: {_code(P, where)}: {P.tex_text(row['said'])}"
            if row["fails"]
            else "no file of the tree says it fails"
        )
        out.append(
            f"{_code(P, 'make')} {_code(P, row['target'])} & {P.tex_text(row['what'])} & "
            f"{'a step' if row['in_validate'] else 'not a step'} & "
            f"{P.tex_escape('; '.join(row['needs']))} & {state} \\\\\n"
        )
    out.append(P._LONGTABLE_END)
    return "".join(out)


def _scope(P: Any, root: Path, spec: dict[str, Any]) -> str:
    out = [
        P._longtable(
            ("0.12", "0.26", "0.26", "0.24"),
            "What the artifacts cover and what they leave out. Each row prints a value read "
            "from the file named; the statements of what is left out are the limits the "
            f"registered claims carry. Source: {P.tex_code(ROADMAP)}, {P.tex_code('/scope')}.",
            "tab:scope",
            "Dimension & Covered & Not covered & Read from",
        )
    ]
    for row in spec["scope"]:
        value = _resolve(P, root, row["artifact"], row["pointer"])
        if "equals" in row and value != row["equals"]:
            raise P.PaperError(f"scope {row['id']}: the file holds {value!r}")
        out.append(
            f"{P.tex_text(row['dimension'])} & {P.tex_text(row['covered'])} "
            f"\\claim[{row['claim']}] & {P.tex_text(row['not_covered'])} & "
            f"{_code(P, row['artifact'])} {_code(P, row['pointer'])}: "
            f"{_said(P, _show(value))} \\\\\n"
        )
    out.append(P._LONGTABLE_END)
    return "".join(out)


# --------------------------------------------------------------------------- the gate


def _text(P: Any, where: str, text: Any) -> list[str]:
    if not isinstance(text, str) or BLANK_TEXT.match(text):
        return [f"{where}: text is missing or says nothing"]
    return [f"{where}: {p}" for p in P.text_problems(text)]


def _artifact(P: Any, root: Path, where: str, artifact: Any, tracked: set[str] | None) -> list[str]:
    """The paper gate's refusals, for an artifact a roadmap row reads."""
    if not isinstance(artifact, str) or not artifact.endswith(".json"):
        return [f"{where}: {artifact!r} is not a JSON file"]
    path = root / artifact
    if not path.is_file():
        return [f"{where}: {artifact} is not a file in the tree"]
    problems = []
    if tracked is not None and artifact not in tracked:
        problems.append(f"{where}: {artifact} is not tracked by git")
    if path.is_symlink() or root.resolve() not in path.resolve().parents:
        problems.append(f"{where}: {artifact} is a link or leaves the tree")
    for prefix, reason, _ in P.REFUSED_PATHS:
        if artifact.startswith(prefix):
            problems.append(f"{where}: {artifact} is refused: {reason}")
    if P.HELD_OUT in artifact:
        problems.append(f"{where}: {artifact} names the held-out split")
    doc = P.load_artifact(path)
    if (isinstance(doc, dict) and doc.get("split") == P.HELD_OUT) or P._names_held_out(doc):
        problems.append(f"{where}: {artifact} carries a result on the held-out split")
    if isinstance(doc, dict) and any(k in doc for k in P.MODEL_RUN_KEYS):
        problems.append(f"{where}: {artifact} is the summary of a model run")
    return problems


def _decisions(P: Any, root: Path) -> set[str] | None:
    """Entry ids of the decision log; None in a copy that does not carry the log."""
    log = root / P.DECISIONS
    if not log.is_file():
        return None
    text = log.read_text(encoding="utf-8")
    return set(re.findall(r"^## \d{4}-\d{2}-\d{2} — (D\d+):", text, re.MULTILINE))


def _issues(root: Path) -> set[int]:
    path = root / ISSUES
    return {int(n) for n in ISSUE_HEADING.findall(path.read_text(encoding="utf-8"))}


def problems(P: Any, root: Path, tracked: set[str] | None) -> list[str]:
    """Why the roadmap tables cannot be printed as specified. Empty when they can."""
    for rel in (ROADMAP, CLOSURE, MAKEFILE, ISSUES):
        if not (root / rel).is_file():
            return [f"{rel} is missing"]
    text = (root / ROADMAP).read_text(encoding="utf-8")
    found = [f"{ROADMAP}: {p}" for p in P.paper_choice.duplicate_keys(text)]
    spec = P.load_artifact(root / ROADMAP)
    for section in ("operator_records", "negative_results", "experiments", "reproduction", "scope"):
        if not isinstance(spec.get(section), list) or not spec[section]:
            found.append(f"{ROADMAP}: /{section} is a non-empty list")
    if found:
        return found
    claims = {c["id"]: c for c in P.load_artifact(root / P.CLAIMS)["claims"]}
    log, issues, gates = _decisions(P, root), _issues(root), _gates(P, root)
    # Measurement files that are unreproduced or withdrawn. An unreadable record stops here:
    # which file is held cannot be guessed, so nothing below is reported as printable.
    try:
        standing.load(root)
    except standing.StandingError as exc:
        return [str(exc)]
    found += standing.problems(root, tracked, log, issues, P.text_problems)

    def unheld(where: str, artifact: Any, use: str) -> None:
        held = standing.held(root, artifact) if isinstance(artifact, str) else None
        if held is not None:
            source = f", which quotes the bytes of {held.via}" if held.via else ""
            found.append(
                f"{where}: {artifact}{source} is {held.standing} measurement evidence "
                f"({standing.STANDING} {held.record}, {held.decision}); {use}"
            )

    for cid, claim in claims.items():
        if claim["status"] == "supported":
            for ev in claim.get("evidence", []):
                unheld(
                    f"{P.CLAIMS} {cid}",
                    ev.get("artifact"),
                    "a supported claim does not rest on it",
                )
    # Without the log no record can be shown decided; a row's entry cannot be looked up either.
    decisions = log or set()
    seen: set[str] = set()

    def ident(section: str, row: dict[str, Any], key: str = "id") -> str:
        name = str(row.get(key, "?"))
        where = f"{ROADMAP} /{section} {name}"
        if not re.fullmatch(r"[a-z]+(?:-[a-z]+)*", name) or (section, name) in seen:
            found.append(f"{where}: an id is unique lower-case words joined by hyphens")
        seen.add((section, name))
        return where

    def recorded(where: str, row: dict[str, Any]) -> None:
        if row.get("issue") is not None and row["issue"] not in issues:
            found.append(f"{where}: issue {row['issue']} is not a heading of {ISSUES}")

    def probed(where: str, row: dict[str, Any], state: dict[str, Any]) -> tuple[bool, str] | None:
        if not isinstance(state, dict) or len(set(state) & {"absent", "equals", "nonempty"}) != 1:
            found.append(f"{where}: a state names exactly one of absent, equals, nonempty")
            return None
        if "absent" in state:
            if ".." in str(state["absent"]) or str(state["absent"]).startswith("/"):
                found.append(f"{where}: the absent path leaves the tree")
                return None
        else:
            bad = _artifact(P, root, where, row.get("artifact"), tracked)
            if bad:
                found.extend(bad)
                return None
        try:
            return _probe(P, root, {**row, "state": state})
        except (KeyError, IndexError, ValueError, TypeError):
            found.append(f"{where}: {row.get('artifact')}{row.get('pointer')} does not resolve")
            return None

    # Operator records: open while the file holds the open value, decided only by an entry.
    listed: set[tuple[str, str]] = set()
    for row in spec["operator_records"]:
        where = ident("operator_records", row)
        found.extend(_text(P, where, row.get("what")))
        recorded(where, row)
        if row.get("issue") is None:
            found.append(f"{where}: an operator record names the issue that tracks it")
        bad = _artifact(P, root, where, row.get("artifact"), tracked)
        if bad:
            found.extend(bad)
            continue
        listed.add((row["artifact"], str(row.get("pointer"))))
        unheld(where, row["artifact"], "an operator record is not printed from it")
        if "open_value" not in row:
            found.append(f"{where}: no open_value; a record is open by a value the file holds")
            continue
        if row["open_value"] is not None and row["open_value"] not in OPEN_STATUSES:
            found.append(
                f"{where}: an open value is null or one of {', '.join(OPEN_STATUSES)}; a "
                "decided value is not respelled as open"
            )
        try:
            value = _resolve(P, root, row["artifact"], str(row.get("pointer")))
        except (KeyError, IndexError, ValueError, TypeError):
            found.append(f"{where}: {row['artifact']}{row.get('pointer')} does not resolve")
            continue
        decided = decided_by(P, root, row)
        if row.get("decided_by") is not None and row.get("decided_by_pointer"):
            found.append(f"{where}: the deciding entry is typed or read, not both")
        if value == row["open_value"] and decided is not None:
            found.append(f"{where}: names a deciding entry while the record is open")
        if value != row["open_value"] and not (isinstance(decided, str) and decided in decisions):
            found.append(
                f"{where}: {row['artifact']}{row['pointer']} no longer holds its open value; an "
                f"operator's decision is printed only with the dated {P.DECISIONS} entry that "
                "makes it (decided_by), and no entry is named"
            )
    if (P.SPEC, "/submission/paper_choice") not in listed:
        found.append(f"{ROADMAP}: /operator_records lists {P.SPEC} /submission/paper_choice")
    for rel, status in open_status_records(root).items():
        if (rel, "/status") not in listed:
            found.append(
                f"{ROADMAP}: {rel} has status {status} and is not a row of /operator_records; "
                "a record that waits for the operator is printed as open"
            )

    # Negative results: each held to the file that carries it.
    for row in spec["negative_results"]:
        where = ident("negative_results", row)
        found.extend(_text(P, where, row.get("what")))
        recorded(where, row)
        if row.get("kind") not in NEGATIVE_KINDS:
            found.append(f"{where}: kind is one of {', '.join(NEGATIVE_KINDS)}")
        if not isinstance(row.get("decision"), str) or (
            log is not None and row["decision"] not in decisions
        ):
            found.append(f"{where}: {row.get('decision')!r} is not an entry of {P.DECISIONS}")
        result = probed(where, row, row.get("state"))
        if result is not None and not result[0]:
            found.append(
                f"{where}: the file no longer says so ({result[1]}); a negative result is "
                "changed or removed in the open, with the entry that says what changed"
            )
        found.extend(_provenance_problems(P, root, where, row, tracked))
    if not any(r.get("artifact") == P.WITHDRAWAL for r in spec["negative_results"]):
        if P.load_artifact(root / P.WITHDRAWAL).get("status") == "withdrawn":
            found.append(f"{ROADMAP}: /negative_results has no row read from {P.WITHDRAWAL}")

    # Experiments: missing means missing, and nothing open is left off the map.
    named_claims: set[str] = set()
    named_gates: set[str] = set()
    for row in spec["experiments"]:
        where = ident("experiments", row)
        found.extend(_text(P, where, row.get("what")))
        if row.get("paper") not in PAPERS:
            found.append(f"{where}: paper is one of {', '.join(PAPERS)}")
        needs = row.get("needs") or []
        if not needs or any(n not in EXPERIMENT_NEEDS for n in needs):
            found.append(f"{where}: needs are drawn from: {', '.join(EXPERIMENT_NEEDS)}")
        if not (row.get("claims") or row.get("gates")):
            found.append(f"{where}: an experiment names a claim or a gate it would move")
        for cid in row.get("claims", []):
            named_claims.add(cid)
            if cid not in claims:
                found.append(f"{where}: unknown claim {cid}")
            elif claims[cid]["status"] in ("supported", "retired"):
                found.append(
                    f"{where}: claim {cid} is {claims[cid]['status']}; the experiment is not "
                    "missing for it"
                )
        for gid in row.get("gates", []):
            named_gates.add(gid)
            if gid not in gates:
                found.append(f"{where}: unknown gate {gid} of {CLOSURE}")
            elif gates[gid]["state"] == "closed":
                found.append(f"{where}: gate {gid} is closed; the experiment is not missing for it")
        produce = row.get("produces")
        if produce is not None:
            if not isinstance(produce, str) or ".." in produce or produce.startswith("/"):
                found.append(f"{where}: produces is a path inside the tree")
            elif globbing.glob(str(root / produce)):
                found.append(
                    f"{where}: {produce} exists; the experiment is no longer missing, and its "
                    "result enters through a registered claim, not through this map"
                )
    for cid, claim in claims.items():
        if claim["status"] not in ("supported", "retired") and cid not in named_claims:
            found.append(f"{ROADMAP}: open claim {cid} is named by no row of /experiments")
    for gid, gate in gates.items():
        if gate["state"] != "closed" and gate["kind"] in EVIDENCE_KINDS and gid not in named_gates:
            found.append(
                f"{ROADMAP}: open {gate['kind']} gate {gid} is named by no row of /experiments"
            )

    # Reproduction: a command exists, and every step of the exit condition has a row.
    targets, steps = makefile_targets(root)
    rows = set()
    for row in spec["reproduction"]:
        where = f"{ROADMAP} /reproduction {row.get('target')}"
        rows.add(row.get("target"))
        found.extend(_text(P, where, row.get("what")))
        if row.get("target") not in targets:
            found.append(f"{where}: not a target of {MAKEFILE}")
        needs = row.get("needs") or []
        if not needs or any(n not in REPRODUCTION_NEEDS for n in needs):
            found.append(f"{where}: needs are drawn from: {', '.join(REPRODUCTION_NEEDS)}")
        if any(k in row for k in ("in_validate", "fails", "state")):
            found.append(f"{where}: whether a command is a step or fails is read, not typed")
        if row.get("fails_today_while") is not None:
            probe = row["fails_today_while"]
            result = probed(where, probe if isinstance(probe, dict) else {}, probe)
            if result is not None and not result[0]:
                found.append(
                    f"{where}: the file no longer makes it fail ({result[1]}); drop the clause"
                )
            if isinstance(probe, dict):
                unheld(where, probe.get("artifact"), "a failing clause is not read from it")
    if not steps:
        found.append(f"{MAKEFILE}: the steps of validate cannot be read")
    for step in sorted(steps - rows):
        found.append(f"{ROADMAP}: step {step} of the exit condition has no row of /reproduction")

    # Scope: a value read from a file, under a supported claim that is not a model result.
    for row in spec["scope"]:
        where = ident("scope", row)
        for key in ("dimension", "covered", "not_covered"):
            found.extend(_text(P, f"{where} {key}", row.get(key)))
        claim = claims.get(row.get("claim", ""))
        if claim is None or claim["status"] != "supported":
            found.append(f"{where}: claim {row.get('claim')!r} is not a supported claim")
        elif claim["class"] in P.MODEL_ARM_CLASSES:
            found.append(f"{where}: claim {claim['id']} is {claim['class']}")
        bad = _artifact(P, root, where, row.get("artifact"), tracked)
        if bad:
            found.extend(bad)
            continue
        unheld(where, row["artifact"], "a scope row prints no value of it")
        try:
            value = _resolve(P, root, row["artifact"], str(row.get("pointer")))
        except (KeyError, IndexError, ValueError, TypeError):
            found.append(f"{where}: {row['artifact']}{row.get('pointer')} does not resolve")
            continue
        if value is None:
            found.append(f"{where}: the file holds null; a scope row prints a value")
        if "equals" in row and value != row["equals"]:
            found.append(f"{where}: the file holds {value!r}, not {row['equals']!r}")
    return found


def null_text_problems(spec: dict[str, Any]) -> list[str]:
    """A null of an artifact is printed in words that say it is a null."""
    found = []
    for table in spec.get("tables", []):
        for column in table.get("columns", []):
            if "null_text" in column and BLANK_TEXT.match(str(column["null_text"])):
                found.append(
                    f"{table.get('name')}: null_text {column['null_text']!r} hides a null; say "
                    "in words what is not defined"
                )
    return found
