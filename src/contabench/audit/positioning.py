"""Prior-art register and citation gate for positioning documents.

Bibliographic text is fetched, not typed: `scripts/build_prior_art.py --fetch` asks the arXiv
and Crossref APIs for every identifier in `data/prior_art/sources.json` and writes
`data/prior_art/registry.json`. Everything here works offline on those two committed files.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
SOURCES_PATH = ROOT / "data" / "prior_art" / "sources.json"
REGISTRY_PATH = ROOT / "data" / "prior_art" / "registry.json"
SURVEY_PATH = ROOT / "docs" / "SURVEY.md"

ARXIV_ID = re.compile(r"(?<![\d.])(\d{4}\.\d{5})(?:v\d+)?(?![\d.])")
DOI = re.compile(r"\b(10\.\d{4,9}/[^\s|)\]>`,;]+)")
# Venue names may reach a document only through the generated register, where they are labelled
# as the arXiv comment field. Hand-written prose may not assert a venue.
VENUE = re.compile(
    r"\b(ICAIL|AAAI|ACL|EMNLP|NAACL|ICML|NeurIPS|ICLR|ICSE|ICTAI|BRACIS|JURIX|TACL|NLLP|KDD|IJCAI)\b"
)
BLOCK = re.compile(
    r"<!-- BEGIN GENERATED: (?P<name>[a-z0-9-]+) -->\n(?P<body>.*?)<!-- END GENERATED: (?P=name) -->",
    re.DOTALL,
)

READ_DEPTHS = ("abstract", "full_text")


def squash(text: str) -> str:
    return " ".join(text.split())


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def strip_generated(text: str) -> str:
    """The document with every generated block removed: the hand-written part."""
    return BLOCK.sub("", text)


def cited_ids(text: str) -> tuple[set[str], set[str]]:
    return set(ARXIV_ID.findall(text)), {d.rstrip(".") for d in DOI.findall(text)}


def registry_problems(sources: dict[str, Any], registry: dict[str, Any]) -> list[str]:
    """Every source resolves to fetched metadata; names and quotes are found in that metadata."""
    problems: list[str] = []
    works = registry.get("works", {})
    areas = set(sources["areas"])
    seen: set[str] = set()
    for src in sources["works"]:
        key = f"{src['kind']}:{src['id']}"
        if key in seen:
            problems.append(f"{key}: listed twice")
        seen.add(key)
        if src["area"] not in areas:
            problems.append(f"{key}: unknown area {src['area']}")
        if src.get("read_depth", "abstract") not in READ_DEPTHS:
            problems.append(f"{key}: unknown read_depth")
        work = works.get(key)
        if work is None:
            problems.append(f"{key}: not in registry.json; run scripts/build_prior_art.py --fetch")
            continue
        if not work.get("title") or not work.get("authors"):
            problems.append(f"{key}: registry entry lacks title or authors")
        abstract = work.get("abstract") or ""
        if work.get("abstract_sha256") != (sha256_text(abstract) if abstract else None):
            problems.append(f"{key}: abstract hash does not match its text")
        haystack = squash(f"{work.get('title', '')} {abstract}")
        name = src.get("short_name")
        if name and name.lower() not in haystack.lower():
            problems.append(f"{key}: short_name {name!r} is not in the fetched title or abstract")
        for quote in src.get("quotes", []):
            if squash(quote) not in haystack:
                problems.append(f"{key}: quote is not in the fetched abstract: {quote[:60]!r}")
        if src.get("quotes") and not abstract:
            problems.append(f"{key}: quotes given but no abstract was fetched")
    recorded = {q["query"]: q for q in registry.get("absence_queries", [])}
    for query in sources["absence_queries"]:
        if query not in recorded:
            problems.append(f"absence query not recorded in registry.json: {query}")
    controls = {q["query"]: q for q in registry.get("positive_control_queries", [])}
    for query in sources["positive_control_queries"]:
        # A search that cannot return a known work says nothing when it returns none.
        if controls.get(query, {}).get("total_results", 0) < 1:
            problems.append(f"positive control query returned nothing: {query}")
    for key in works:
        if key not in seen:
            problems.append(f"{key}: in registry.json but not in sources.json")
    return problems


def citation_problems(text: str, registry: dict[str, Any], *, label: str) -> list[str]:
    """Identifiers in a document resolve to the registry; prose names no venue."""
    problems: list[str] = []
    works = registry.get("works", {})
    # Generated blocks quote arXiv comment fields, which can carry other identifiers.
    arxiv_ids, dois = cited_ids(strip_generated(text))
    for ident in sorted(arxiv_ids):
        if f"arxiv:{ident}" not in works:
            problems.append(f"{label}: arXiv:{ident} is not in the prior-art registry")
    for doi in sorted(dois):
        if f"doi:{doi}" not in works:
            problems.append(f"{label}: DOI {doi} is not in the prior-art registry")
    for n, line in enumerate(strip_generated(text).splitlines(), 1):
        hit = VENUE.search(line)
        if hit:
            problems.append(
                f"{label}:{n}: venue {hit.group(1)!r} in hand-written text; venues are unverified"
            )
    return problems


def _cell(text: str) -> str:
    return squash(text).replace("|", "\\|")


def _authors(names: list[str]) -> str:
    return ", ".join(names) if len(names) <= 3 else f"{names[0]} and {len(names) - 1} others"


def _ref(src: dict[str, Any]) -> str:
    return f"arXiv:{src['id']}" if src["kind"] == "arxiv" else f"DOI {src['id']}"


def render_register(sources: dict[str, Any], registry: dict[str, Any]) -> str:
    """Per-area tables of the works, from fetched metadata only."""
    works = registry["works"]
    out: list[str] = []
    for area, title in sources["areas"].items():
        rows = [s for s in sources["works"] if s["area"] == area]
        if not rows:
            continue
        out += [
            f"#### {title}",
            "",
            "| Work | Authors | Title | First posted | Read | Venue note in the arXiv comment (unverified) |",
            "|---|---|---|---|---|---|",
        ]
        for src in sorted(rows, key=lambda s: (s["kind"], s["id"])):
            work = works[f"{src['kind']}:{src['id']}"]
            ref = _ref(src)
            if src.get("short_name"):
                ref = f"{src['short_name']} ({ref})"
            out.append(
                f"| {ref} | {_cell(_authors(work['authors']))} | {_cell(work['title'])} "
                f"| {work.get('published') or 'not given'} | {src.get('read_depth', 'abstract')} "
                f"| {_cell(work.get('comment') or work.get('container') or 'none')} |"
            )
        out.append("")
    return "\n".join(out)


def render_quotes(sources: dict[str, Any], registry: dict[str, Any]) -> str:
    """Verbatim abstract sentences the survey relies on, one bullet each."""
    out: list[str] = []
    for src in sources["works"]:
        for quote in src.get("quotes", []):
            name = src.get("short_name") or registry["works"][f"{src['kind']}:{src['id']}"]["title"]
            out.append(f'- {name} ({_ref(src)}), abstract: "{squash(quote)}"')
    return "\n".join(out) + "\n"


def render_absence(registry: dict[str, Any]) -> str:
    """The recorded arXiv queries behind every statement of absence."""
    out = [
        "| arXiv API query | Hits | Identifiers returned |",
        "|---|---:|---|",
    ]
    for row in registry["absence_queries"]:
        ids = ", ".join(f"arXiv:{i}" for i in row["ids"]) or "none"
        out.append(f"| `{row['query']}` | {row['total_results']} | {ids} |")
    for row in registry["positive_control_queries"]:
        out.append(f"| `{row['query']}` (positive control) | {row['total_results']} | not listed |")
    return "\n".join(out) + "\n"


def render_unverified(sources: dict[str, Any]) -> str:
    out = ["| Label | Why it is wanted |", "|---|---|"]
    for row in sources["unverified"]:
        out.append(f"| {_cell(row['label'])} | {_cell(row['needed_for'])} |")
    return "\n".join(out) + "\n"


def generated_blocks(sources: dict[str, Any], registry: dict[str, Any]) -> dict[str, str]:
    return {
        "prior-art-register": render_register(sources, registry),
        "abstract-quotes": render_quotes(sources, registry),
        "absence-queries": render_absence(registry),
        "unverified-references": render_unverified(sources),
        "retrieval-stamp": (
            f"Metadata retrieved {registry['retrieved_on']} from {registry['arxiv_api']} "
            f"and {registry['crossref_api']}.\n"
        ),
    }


def replace_blocks(text: str, blocks: dict[str, str]) -> str:
    """Rewrite each generated block that the document declares. Unknown block names are an error."""

    def swap(match: re.Match[str]) -> str:
        name = match.group("name")
        if name not in blocks:
            raise KeyError(f"unknown generated block {name!r}")
        body = blocks[name] if blocks[name].endswith("\n") else blocks[name] + "\n"
        return f"<!-- BEGIN GENERATED: {name} -->\n{body}<!-- END GENERATED: {name} -->"

    return BLOCK.sub(swap, text)


def survey_problems(
    survey: str | None = None,
    sources: dict[str, Any] | None = None,
    registry: dict[str, Any] | None = None,
) -> list[str]:
    """Everything the survey must satisfy; an empty list means it passes."""
    survey = SURVEY_PATH.read_text(encoding="utf-8") if survey is None else survey
    sources = load_json(SOURCES_PATH) if sources is None else sources
    registry = load_json(REGISTRY_PATH) if registry is None else registry
    problems = registry_problems(sources, registry)
    if problems:
        return problems
    problems += citation_problems(survey, registry, label="docs/SURVEY.md")
    blocks = generated_blocks(sources, registry)
    declared = {m.group("name") for m in BLOCK.finditer(survey)}
    for name in ("prior-art-register", "abstract-quotes", "absence-queries"):
        if name not in declared:
            problems.append(f"docs/SURVEY.md: generated block {name!r} is missing")
    if replace_blocks(survey, blocks) != survey:
        problems.append(
            "docs/SURVEY.md: a generated block is stale; run scripts/build_prior_art.py"
        )
    cited, cited_dois = cited_ids(survey)
    for src in sources["works"]:
        if src["id"] not in (cited if src["kind"] == "arxiv" else cited_dois):
            problems.append(f"docs/SURVEY.md: registered work {_ref(src)} is not listed")
    hand = strip_generated(survey)
    for row in sources["unverified"]:
        if row["label"] in hand:
            problems.append(
                f"docs/SURVEY.md: unverified reference {row['label']!r} is used in hand-written text"
            )
    return problems
