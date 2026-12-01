"""Build the prior-art registry and refresh the generated blocks of docs/SURVEY.md.

    python scripts/build_prior_art.py            # offline: check the registry, rewrite the blocks
    python scripts/build_prior_art.py --check    # offline: fail if anything is stale, write nothing
    python scripts/build_prior_art.py --fetch    # network: refetch every identifier and query

`data/prior_art/sources.json` is the hand-kept list of identifiers, areas, short names and
verbatim abstract quotes. Titles, authors, dates, comments and abstracts are never typed: they
come from the arXiv API (metadata under CC0) and the Crossref REST API. A fetch that cannot
resolve an identifier stops without writing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contabench.audit import positioning as pos  # noqa: E402

ARXIV_API = "https://export.arxiv.org/api/query"
CROSSREF_API = "https://api.crossref.org/works"
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "x": "http://arxiv.org/schemas/atom",
    "o": "http://a9.com/-/spec/opensearch/1.1/",
}
PAUSE_S = 3.2


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "contabench-prior-art/1"})
    last: Exception | None = None
    for _ in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except Exception as exc:  # noqa: BLE001 - retried, then raised
            last = exc
            time.sleep(5)
    raise RuntimeError(f"fetch failed: {url}: {last}")


def _entries(xml: bytes) -> tuple[int, list[dict]]:
    feed = ET.fromstring(xml)
    total = int(feed.find("o:totalResults", NS).text)
    rows = []
    for entry in feed.findall("a:entry", NS):
        versioned = entry.find("a:id", NS).text.split("/abs/")[-1]
        comment = entry.find("x:comment", NS)
        abstract = pos.squash(entry.find("a:summary", NS).text)
        rows.append(
            {
                "id": versioned.rsplit("v", 1)[0],
                "version": versioned,
                "published": entry.find("a:published", NS).text[:10],
                "title": pos.squash(entry.find("a:title", NS).text),
                "authors": [a.find("a:name", NS).text for a in entry.findall("a:author", NS)],
                "comment": pos.squash(comment.text)
                if comment is not None and comment.text
                else None,
                "abstract": abstract,
                "abstract_sha256": pos.sha256_text(abstract),
            }
        )
    return total, rows


def fetch_arxiv(ids: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for start in range(0, len(ids), 16):
        chunk = ids[start : start + 16]
        _, rows = _entries(_get(f"{ARXIV_API}?max_results=50&id_list={','.join(chunk)}"))
        for row in rows:
            ident = row.pop("id")
            out[ident] = {"source": "arxiv_api", **row}
        time.sleep(PAUSE_S)
    missing = [i for i in ids if i not in out]
    if missing:
        raise RuntimeError(f"arXiv did not return: {missing}")
    return out


def fetch_crossref(doi: str) -> dict:
    msg = json.loads(_get(f"{CROSSREF_API}/{urllib.parse.quote(doi)}"))["message"]
    parts = (msg.get("issued") or {}).get("date-parts") or [[None]]
    return {
        "source": "crossref_api",
        "title": pos.squash(" ".join(msg.get("title") or [])),
        "authors": [
            pos.squash(f"{a.get('given', '')} {a.get('family', '')}") for a in msg.get("author", [])
        ],
        "published": "-".join(f"{p:02d}" if i else str(p) for i, p in enumerate(parts[0]) if p),
        "container": pos.squash(" ".join(msg.get("container-title") or [])) or None,
        "comment": None,
        "abstract": None,
        "abstract_sha256": None,
    }


def fetch_absence(queries: list[str]) -> list[dict]:
    out = []
    for query in queries:
        url = f"{ARXIV_API}?{urllib.parse.urlencode({'search_query': query, 'max_results': 10})}"
        total, rows = _entries(_get(url))
        out.append({"query": query, "total_results": total, "ids": sorted(r["id"] for r in rows)})
        time.sleep(PAUSE_S)
    return out


def fetch(sources: dict) -> dict:
    arxiv = fetch_arxiv([s["id"] for s in sources["works"] if s["kind"] == "arxiv"])
    works = {f"arxiv:{ident}": row for ident, row in arxiv.items()}
    for src in sources["works"]:
        if src["kind"] == "doi":
            works[f"doi:{src['id']}"] = fetch_crossref(src["id"])
    return {
        "schema_version": "1.0.0",
        "retrieved_on": dt.datetime.now(dt.UTC).date().isoformat(),
        "arxiv_api": ARXIV_API,
        "crossref_api": CROSSREF_API,
        "works": dict(sorted(works.items())),
        "absence_queries": fetch_absence(sources["absence_queries"]),
        "positive_control_queries": fetch_absence(sources["positive_control_queries"]),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fetch", action="store_true", help="refetch metadata (network)")
    parser.add_argument("--check", action="store_true", help="verify only; write nothing")
    args = parser.parse_args()
    sources = pos.load_json(pos.SOURCES_PATH)
    if args.fetch:
        registry = fetch(sources)
        problems = pos.registry_problems(sources, registry)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
        pos.REGISTRY_PATH.write_text(
            json.dumps(registry, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    registry = pos.load_json(pos.REGISTRY_PATH)
    if not args.check:
        problems = pos.registry_problems(sources, registry)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
        survey = pos.SURVEY_PATH.read_text(encoding="utf-8")
        pos.SURVEY_PATH.write_text(
            pos.replace_blocks(survey, pos.generated_blocks(sources, registry)), encoding="utf-8"
        )
    problems = pos.survey_problems()
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print(f"prior-art: {len(registry['works'])} works, survey in sync")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
