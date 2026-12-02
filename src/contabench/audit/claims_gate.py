"""Claims gate: every claim in a positioning document is registered, typed and evidenced.

`data/claims/claims.json` is the register. `docs/CLAIMS.md` states the taxonomy and the rules.
The gate reads committed files only; it never calls a model and never scores anything.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from contabench.audit.positioning import BLOCK, REGISTRY_PATH, ROOT, load_json, strip_generated

CLAIMS_PATH = ROOT / "data" / "claims" / "claims.json"

# Class -> what a claim of that class must carry before it may be marked `supported`.
CLASSES: dict[str, str] = {
    "artifact": "evidence",
    "validation": "evidence",
    "construct": "evidence",
    "negative": "evidence",
    "limitation": "evidence",
    "pilot": "evidence",
    "confirmatory": "evidence",
    "delta": "absence",
    "extension": "prior_art",
    "retired": "reason",
}
STATUSES = ("supported", "pilot_only", "open", "retired")

CLAIM_REF = re.compile(r"\[(C-[A-Z0-9-]+)\]")
# A single digit counts when a full stop or comma after it ends a clause ("is 0.") and not
# when it continues a number or a numbered reference ("0.5", "3.2").
NUMBER = re.compile(
    r"(?<![\w.,/:#§-])\d[\d.,]*\d%?(?![\w/-])|(?<![\w.,/:#§-])\d%?(?![\w/-]|[.,]\d)"
)
# Text that carries digits without being a measurement.
NOT_A_NUMBER = (
    re.compile(r"https?://\S+"),
    re.compile(r"`[^`]*`"),
    re.compile(r"arXiv:\d{4}\.\d{5}(v\d+)?"),
    re.compile(r"\b10\.\d{4,9}/\S+"),
    re.compile(r"\b(?:LC|EC|Lei|NT|Res\. CGSN|ADCT)\s+(?:n[ºo.]\s*)?[\d.]+(?:/\d{4})?"),
    re.compile(
        r"\b(?:arts?\.|§+|section|Section|sections|item|items|wave|Wave|waves|gate|Gate)\s+\d+[\w.º°-]*"
    ),
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b\d{4}[–-]\d{4}\b"),
    re.compile(r"(?<![\w.,])(?:19|20)\d{2}(?![\w%]|[.,]\d|-\d)"),
    re.compile(r"^\s*(?:#+\s*)?\d+(?:\.\d+)*[.)]?\s", re.MULTILINE),
)


def load_claims(path: Path = CLAIMS_PATH) -> dict[str, Any]:
    return load_json(path)


def resolve_pointer(doc: Any, pointer: str) -> Any:
    """RFC 6901 JSON pointer."""
    node = doc
    for raw in pointer.split("/")[1:]:
        token = raw.replace("~1", "/").replace("~0", "~")
        node = node[int(token)] if isinstance(node, list) else node[token]
    return node


def render_evidence(ev: dict[str, Any], root: Path = ROOT) -> str:
    """The value an evidence entry points at, as the string a document must carry."""
    path = root / ev["artifact"]
    if "pointer" not in ev:
        if not path.exists():
            raise FileNotFoundError(ev["artifact"])
        return ""
    value = resolve_pointer(json.loads(path.read_text(encoding="utf-8")), ev["pointer"])
    if "equals" in ev and value != ev["equals"]:
        raise ValueError(f"{ev['artifact']}{ev['pointer']} is {value!r}, expected {ev['equals']!r}")
    return ev.get("format", "{}").format(value)


def claim_values(claim: dict[str, Any], root: Path = ROOT) -> list[str]:
    return [v for v in (render_evidence(ev, root) for ev in claim.get("evidence", [])) if v]


def register_problems(
    claims: dict[str, Any], registry: dict[str, Any] | None = None, root: Path = ROOT
) -> list[str]:
    """The register is well-formed and every `supported` claim resolves today."""
    registry = load_json(REGISTRY_PATH) if registry is None else registry
    works = registry.get("works", {})
    absence = {q["query"]: q["total_results"] for q in registry.get("absence_queries", [])}
    problems: list[str] = []
    seen: set[str] = set()
    for claim in claims["claims"]:
        cid = claim.get("id", "?")
        if not CLAIM_REF.fullmatch(f"[{cid}]"):
            problems.append(f"{cid}: id must look like C-NAME")
        if cid in seen:
            problems.append(f"{cid}: duplicate id")
        seen.add(cid)
        cls, status = claim.get("class"), claim.get("status")
        if cls not in CLASSES:
            problems.append(f"{cid}: unknown class {cls!r}")
            continue
        if status not in STATUSES:
            problems.append(f"{cid}: unknown status {status!r}")
            continue
        if not claim.get("statement") or not claim.get("scope"):
            problems.append(f"{cid}: needs a statement and a scope")
        if (cls == "retired") != (status == "retired"):
            problems.append(f"{cid}: class retired and status retired go together")
        if cls == "confirmatory" and status != "open":
            problems.append(f"{cid}: no confirmatory claim can be closed before a tagged freeze")
        if cls == "pilot" and status not in ("pilot_only", "open"):
            problems.append(f"{cid}: a pilot claim is pilot_only or open")
        if status == "open" and not claim.get("blocked_on"):
            problems.append(f"{cid}: an open claim names what it is blocked on")
        if status == "retired" and not (claim.get("reason") and claim.get("forbidden_terms")):
            problems.append(f"{cid}: a retired claim needs a reason and the terms it retires")
        for key in claim.get("prior_art", []):
            if key not in works:
                problems.append(f"{cid}: prior art {key} is not in the prior-art registry")
        for query in claim.get("absence_queries", []):
            if absence.get(query) != 0:
                problems.append(f"{cid}: absence query is not recorded with zero hits: {query}")
        for ev in claim.get("evidence", []):
            try:
                render_evidence(ev, root)
            except (OSError, KeyError, IndexError, ValueError, TypeError) as exc:
                problems.append(f"{cid}: evidence does not resolve: {type(exc).__name__}: {exc}")
        if status in ("supported", "pilot_only"):
            need = CLASSES[cls]
            if need == "evidence" and not claim.get("evidence"):
                problems.append(f"{cid}: {status} without evidence")
            if need == "prior_art" and not (claim.get("prior_art") and claim.get("evidence")):
                problems.append(
                    f"{cid}: an extension names the work it extends and its own evidence"
                )
            if need == "absence" and not (claim.get("absence_queries") and claim.get("evidence")):
                problems.append(
                    f"{cid}: a delta needs recorded zero-hit queries and its own evidence"
                )
            if need == "absence" and "searched" not in claim.get("scope", ""):
                problems.append(f"{cid}: a delta's scope says what was searched")
    return problems


def _mask(line: str) -> str:
    for pattern in NOT_A_NUMBER:
        # A code span can cross lines; keep the line breaks so line numbers stay aligned.
        line = pattern.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), line)
    return line


def document_problems(
    text: str, claims: dict[str, Any], *, label: str, root: Path = ROOT
) -> list[str]:
    """Claim references resolve, every number is bound to a claim's evidence, retired terms stay retired."""
    by_id = {c["id"]: c for c in claims["claims"]}
    problems: list[str] = []
    hand = BLOCK.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    masked_lines = _mask(hand).splitlines()
    for n, line in enumerate(hand.splitlines(), 1):
        refs = CLAIM_REF.findall(line)
        allowed: set[str] = set()
        for ref in refs:
            if ref not in by_id:
                problems.append(f"{label}:{n}: unknown claim [{ref}]")
                continue
            try:
                allowed.update(claim_values(by_id[ref], root))
            except (OSError, KeyError, IndexError, ValueError, TypeError):
                problems.append(f"{label}:{n}: evidence of [{ref}] does not resolve")
        masked = CLAIM_REF.sub(lambda m: " " * len(m.group(0)), masked_lines[n - 1])
        for number in NUMBER.findall(masked):
            if number not in allowed:
                problems.append(
                    f"{label}:{n}: number {number} is not the rendered evidence of a claim cited on its line"
                )
        lowered = line.lower()
        for claim in claims["claims"]:
            if claim["status"] != "retired" or claim["id"] in refs:
                continue
            for term in claim["forbidden_terms"]:
                if term.lower() in lowered:
                    problems.append(
                        f"{label}:{n}: retired term {term!r} used without citing [{claim['id']}]"
                    )
    return problems


def render_claim_table(claims: dict[str, Any], root: Path = ROOT) -> str:
    """The register as a table; values are read from the artifacts at render time."""
    out = [
        "| Claim | Class | Status | Statement | Scope | Evidence (value read from the artifact) | Blocked on |",
        "|---|---|---|---|---|---|---|",
    ]
    for claim in claims["claims"]:
        cells = []
        for ev in claim.get("evidence", []):
            value = render_evidence(ev, root)
            where = f"`{ev['artifact']}`" + (f" `{ev['pointer']}`" if "pointer" in ev else "")
            cells.append(f"{where} = {value}" if value else where)
        cells += [f"prior art `{k}`" for k in claim.get("prior_art", [])]
        cells += [f"zero-hit query `{q}`" for q in claim.get("absence_queries", [])]
        blocked = claim.get("blocked_on") or claim.get("reason") or "nothing"
        out.append(
            f"| {claim['id']} | {claim['class']} | {claim['status']} | {claim['statement']} "
            f"| {claim['scope']} | {'; '.join(cells) or 'none'} | {blocked} |"
        )
    return "\n".join(out) + "\n"


def gate_problems(root: Path = ROOT) -> list[str]:
    """The whole gate over the register and every gated document."""
    claims = load_claims(root / "data" / "claims" / "claims.json")
    problems = register_problems(claims, root=root)
    if problems:
        return problems
    table = render_claim_table(claims, root)
    for rel in claims["gated_documents"]:
        text = (root / rel).read_text(encoding="utf-8")
        problems += document_problems(text, claims, label=rel, root=root)
        for match in BLOCK.finditer(text):
            if match.group("name") == "claim-register" and match.group("body") != table:
                problems.append(
                    f"{rel}: claim register block is stale; run scripts/check_claims.py --write"
                )
    used = set()
    for rel in claims["gated_documents"]:
        used |= set(CLAIM_REF.findall(strip_generated((root / rel).read_text(encoding="utf-8"))))
    for claim in claims["claims"]:
        if claim["id"] not in used:
            problems.append(f"{claim['id']}: registered but cited by no gated document")
    return problems
