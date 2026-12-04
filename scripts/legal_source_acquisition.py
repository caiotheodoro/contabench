#!/usr/bin/env python3
"""Acts and veto messages the L2/L3/L4 wording points at: where to get them, and what a
committed copy must carry (DECISIONS.md D170).

D151 counted the acts the quoted wording names with no archived page and found no veto message
archived. This script does not fetch one. It does three things and decides no finding:

1. A plan. For every such act it lists the addresses the archived Planalto pages themselves link
   under an anchor that names the act, and for every vetoed line the veto-message links of the
   page that holds it. An address is read from committed bytes; none was requested, so none is
   known to answer or to hold the act. A line that leaves a matter to an act it does not
   identify gets no address at all.
2. A provenance record. `validate_ledger` is the reader of
   `data/legal_archive/acquisition_ledger.json`: one record per fetched page, with the address
   and where it came from, the fetch, the raw and token-stripped hashes, the committed file and
   what the page says it is. It refuses an unknown field, an address the plan does not derive
   and no decision entry names, a file a record does not pin, a raw fetch, and a page that does
   not name the act. The ledger is empty. The controls plant records in a scratch directory.
3. Questions for a tax professional about the sources, in Portuguese.

    legal_source_acquisition.py              write the plan and the two documents
    legal_source_acquisition.py --check      rebuild and compare, validate the ledger; exit 1
    legal_source_acquisition.py ingest TARGET URL FILE --fetched-utc T [--decision D0NN]
                                             record a page already on disk (offline)
    legal_source_acquisition.py fetch TARGET [URL] [--decision D0NN]
                                             one request, then ingest (network; not run in D170)

No model is called and no `test_frozen` item is built; `src/contabench` is not imported.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import sys
import tempfile
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urldefrag, urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from statute_text import strip_f5, text_in_force  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "data" / "manifests" / "legal_l234_review_evidence.json"
PAIRS = ROOT / "data" / "manifests" / "selective_pair_decision_packages.json"
L4 = ROOT / "data" / "manifests" / "l4_credit_evidence.json"
INDEX = ROOT / "data" / "manifests" / "planalto_archive.json"
DECISIONS = ROOT / "DECISIONS.md"
LEDGER_REL = "data/legal_archive/acquisition_ledger.json"
PAGES_REL = "data/legal_archive/pages"
PLAN = ROOT / "data" / "legal_archive" / "acquisition_plan.json"
DOC = ROOT / "docs" / "LEGAL_L234_SOURCE_ACQUISITION_PLAN.md"
DOC_PT = ROOT / "docs" / "LEGAL_L234_PERGUNTAS_SOBRE_FONTES.md"
DECISION = "DECISIONS.md D170"
HOST = "www.planalto.gov.br"
SCHEMA_VERSION = 1
FORM = "token_stripped_html"

# The same pattern and prefixes scripts/legal_l234_review_evidence.py names acts with, so that
# a key here is a key of its manifest. Not imported: that module builds the splits on import
# paths this script has no use for.
_ACT = re.compile(
    r"(Lei Complementar|Emenda Constitucional|Medida Provisória|Decreto-Lei|Decreto|Lei)"
    r"\s+n[ºo°]\s*([\d\.]+\d)",
    re.IGNORECASE,
)
_PREFIX = {
    "lei complementar": "lc",
    "emenda constitucional": "ec",
    "medida provisória": "mpv",
    "decreto-lei": "del",
    "decreto": "d",
    "lei": "l",
}
_VETO_LINK = re.compile(r"/msg/|mensagem_veto", re.IGNORECASE)


def act_keys(text: str) -> list[str]:
    """Keys of the acts a text names, in order of appearance."""
    return [_PREFIX[kind.lower()] + number.replace(".", "") for kind, number in _ACT.findall(text)]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(data: bytes) -> dict[str, Any]:
    return {"sha256": _sha(data), "bytes": len(data)}


# ---- links of a page ----------------------------------------------------------------------------


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._open: list[str] | None = None

    def _close(self) -> None:
        if self._open is not None:
            self.links.append((self._open[0], self._open[1]))
            self._open = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._close()
            href = dict(attrs).get("href")
            if href:
                self._open = [href, ""]

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self._close()

    def handle_data(self, data: str) -> None:
        if self._open is not None:
            self._open[1] += data


def page_links(page: bytes, base_url: str) -> list[tuple[str, str]]:
    """(address without fragment, anchor text) of every link to another https page.

    The page is decoded as cp1252, as `statute_text` decodes it. A link to a place in the page
    itself and a link that is not https are left out.
    """
    parser = _Links()
    parser.feed(page.decode("cp1252", errors="replace"))
    parser.close()
    parser._close()
    out = []
    for href, text in parser.links:
        url = urldefrag(urljoin(base_url, href.strip()))[0]
        if url == base_url or urlsplit(url).scheme != "https":
            continue
        out.append((url, re.sub(r"\s+", " ", text).strip()))
    return out


def first_act_named(page: bytes) -> dict[str, Any]:
    """The first act the wording in force of a page names: what the page says it is.

    On the committed Planalto pages of acts of a kind `_PREFIX` has, this is the act of the page
    (`identity_rule_on_committed_pages` in the plan).
    """
    m = _ACT.search(text_in_force(page))
    if not m:
        return {"key": None, "as_printed": None}
    return {"key": act_keys(m.group(0))[0], "as_printed": re.sub(r"\s+", " ", m.group(0))}


# ---- strict reading -----------------------------------------------------------------------------


class Refused(ValueError):
    """A file that is not read at all."""


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise Refused(f"duplicate_json_key: {key}")
        out[key] = value
    return out


def _no_float(text: str) -> Any:
    raise Refused(f"non_integer_number: {text}")


def strict_json(text: str) -> Any:
    """JSON with no repeated key, no float and no NaN. Nothing is repaired."""
    try:
        return json.loads(
            text, object_pairs_hook=_no_duplicates, parse_float=_no_float, parse_constant=_no_float
        )
    except json.JSONDecodeError as exc:
        raise Refused(f"not_json: {exc.msg}") from exc


# ---- the targets --------------------------------------------------------------------------------


_PAGE_CACHE: dict[str, Any] = {}


def _archived_pages(root: Path) -> dict[str, dict[str, Any]]:
    """Every committed Planalto page: key, address, path, bytes.

    Kept for the process, keyed by the index's bytes and the resolved archive directory: the
    scratch roots of the controls link the same archive.
    """
    raw_index = (root / INDEX.relative_to(ROOT)).read_bytes()
    cache_key = _sha(raw_index) + str((root / "data" / "planalto_archive").resolve())
    if cache_key in _PAGE_CACHE:
        return _PAGE_CACHE[cache_key]
    index = json.loads(raw_index)["pages"]
    out = {}
    for key, row in sorted(index.items()):
        page = lzma.decompress((root / row["path"]).read_bytes())
        out[key] = {"url": row["url"], "path": row["path"], "page": page}
    _PAGE_CACHE[cache_key] = out
    return out


def _evidence_lines(root: Path) -> list[dict[str, str]]:
    """The lines the two packets quote, as scripts/legal_l234_review_evidence.py reads them."""
    rows = []
    pairs = json.loads((root / PAIRS.relative_to(ROOT)).read_text("utf-8"))["evidence"]["blocks"]
    for block, spec in pairs.items():
        for line in spec["lines"]:
            rows.append({"about": spec["about"], "from": block, "line": line})
    l4 = json.loads((root / L4.relative_to(ROOT)).read_text("utf-8"))["committed_text"]["lines"]
    for spec in l4:
        rows.append({"about": "L4", "from": spec["label"], "line": spec["line"]})
    return rows


def _slug(url: str) -> str:
    name = urlsplit(url).path.rsplit("/", 1)[-1]
    return re.sub(r"[^A-Za-z0-9]+", "-", name.rsplit(".", 1)[0]).strip("-").lower()


def _candidates(hits: dict[str, dict[str, int]], digits: str | None) -> list[dict[str, Any]]:
    rows = []
    for url, pages in hits.items():
        row: dict[str, Any] = {
            "url": url,
            "links": sum(pages.values()),
            "linked_from": dict(sorted(pages.items())),
            "host_is_planalto": urlsplit(url).hostname == HOST,
            "is_an_html_page": url.lower().endswith((".htm", ".html")),
        }
        if digits is not None:
            name = urlsplit(url).path.rsplit("/", 1)[-1]
            row["address_carries_the_number_of_the_act"] = digits in re.sub(r"\D", "", name)
        rows.append(row)
    return sorted(rows, key=lambda r: (-r["links"], r["url"]))


_LINK_CACHE: dict[int, dict[str, list[tuple[str, str]]]] = {}


def targets(root: Path = ROOT, ledger: dict[str, Any] | None = None) -> dict[str, Any]:
    """What is to be acquired, with every address committed bytes give for it."""
    gaps = json.loads((root / EVIDENCE.relative_to(ROOT)).read_text("utf-8"))["evidence_gaps"]
    pages = _archived_pages(root)
    lines = _evidence_lines(root)
    if id(pages) not in _LINK_CACHE:
        _LINK_CACHE[id(pages)] = {k: page_links(r["page"], r["url"]) for k, r in pages.items()}
    links = _LINK_CACHE[id(pages)]

    out: dict[str, Any] = {}
    # Acts named and not archived.
    for key in gaps["acts_named_and_not_archived"]:
        act = gaps["acts_named"][key]
        hits: dict[str, dict[str, int]] = {}
        for page_key, page_links_ in links.items():
            for url, text in page_links_:
                if key in act_keys(text):
                    hits.setdefault(url, {}).setdefault(page_key, 0)
                    hits[url][page_key] += 1
        digits = re.sub(r"\D", "", key)
        cands = _candidates(hits, digits)
        usable = [
            c
            for c in cands
            if c["address_carries_the_number_of_the_act"]
            and c["host_is_planalto"]
            and c["is_an_html_page"]
        ]
        out[f"act:{key}"] = {
            "kind": "act",
            "act": act["act"],
            "act_key": key,
            "named_under": act["named_under"],
            "named_in": act["named_in"],
            "only_in_an_editorial_note": act["only_in_an_editorial_note"],
            "lines_that_name_it": [
                {k: r[k] for k in ("about", "from", "line")}
                for r in lines
                if key in act_keys(r["line"])
            ],
            "candidate_addresses": [c["url"] for c in usable],
            "links_under_an_anchor_that_names_the_act": cands,
            "address_state": "linked_from_an_archived_page_and_not_requested"
            if usable
            else "no_address_in_the_archived_pages",
        }

    # Veto messages of the pages that hold a vetoed line the packets quote.
    block_page = {
        block: Path(spec["page"]).name.removesuffix(".htm.xz")
        for block, spec in json.loads((root / PAIRS.relative_to(ROOT)).read_text("utf-8"))[
            "evidence"
        ]["blocks"].items()
    }
    by_stem = {Path(row["path"]).name.removesuffix(".htm.xz"): key for key, row in pages.items()}
    vetoed_by_page: dict[str, list[dict[str, Any]]] = {}
    for row in gaps["vetoed_lines"]:
        page_key = by_stem[block_page[row["from"]]]
        article = re.search(r"ART(\d+)", row["from"])
        vetoed_by_page.setdefault(page_key, []).append(
            {**row, "article": article.group(1) if article else None}
        )
    other_veto_links: dict[str, Any] = {}
    for page_key, page_links_ in links.items():
        hits = {}
        texts: dict[str, set[str]] = {}
        for url, text in page_links_:
            if _VETO_LINK.search(url) or "veto" in text.lower():
                hits.setdefault(url, {}).setdefault(page_key, 0)
                hits[url][page_key] += 1
                texts.setdefault(url, set()).add(text)
        cands = _candidates(hits, None)
        for c in cands:
            c["anchor_texts"] = sorted(texts[c["url"]])
        if page_key not in vetoed_by_page:
            if cands:
                other_veto_links[page_key] = [
                    {k: c[k] for k in ("url", "links", "anchor_texts")} for c in cands
                ]
            continue
        vetoed_anchor_links = sum(
            1 for _url, text in page_links_ if text.upper().strip("(). ") == "VETADO"
        )
        for c in cands:
            usable_ = c["host_is_planalto"] and c["is_an_html_page"]
            out[f"veto_message:{by_stem_inverse(by_stem, page_key)}:{_slug(c['url'])}"] = {
                "kind": "veto_message",
                "linked_from_page": pages[page_key]["path"],
                "act_key_of_that_page": by_stem_inverse(by_stem, page_key),
                "vetoed_lines_of_that_page_the_packets_quote": vetoed_by_page[page_key],
                "anchor_texts": c["anchor_texts"],
                "links": c["links"],
                "vetoed_lines_of_that_page_that_are_themselves_a_link": vetoed_anchor_links,
                "candidate_addresses": [c["url"]] if usable_ else [],
                "address_state": "linked_from_an_archived_page_and_not_requested"
                if usable_
                else "linked_and_not_an_html_page_on_planalto",
                "not_known": [
                    "whether the address answers",
                    "whether the message it holds is the one that vetoed each line listed here: "
                    "the page is a consolidated one, and an act that amended it can carry a veto "
                    "and a message of its own",
                ],
            }
        if not cands:
            out[f"veto_message:{by_stem_inverse(by_stem, page_key)}:none"] = {
                "kind": "veto_message",
                "linked_from_page": pages[page_key]["path"],
                "act_key_of_that_page": by_stem_inverse(by_stem, page_key),
                "vetoed_lines_of_that_page_the_packets_quote": vetoed_by_page[page_key],
                "candidate_addresses": [],
                "address_state": "no_address_in_the_archived_pages",
            }

    # Lines that leave the matter to an act they do not identify.
    for n, row in enumerate(gaps["lines_that_leave_the_matter_to_another_act"], 1):
        named = sorted(set(act_keys(row["line"])))
        out[f"delegated:{n:02d}"] = {
            "kind": "delegated_act",
            "about": row["about"],
            "from": row["from"],
            "line": row["line"],
            "acts_the_line_names": named,
            "of_those_a_target_above": [k for k in named if f"act:{k}" in out],
            "candidate_addresses": [],
            "address_state": "none: the line identifies no act, and the tree records none",
        }

    # Second hop: veto-message links of pages the ledger holds. None while the ledger is empty.
    for rec in (ledger or {}).get("records", []):
        target = rec.get("target")
        if not isinstance(target, str) or not target.startswith("act:"):
            continue
        try:
            page = lzma.decompress((root / rec["path"]).read_bytes())
        except (OSError, lzma.LZMAError, KeyError, TypeError):
            continue
        base = rec["fetch"]["final_url"]
        for url, text in page_links(page, base):
            if not (_VETO_LINK.search(url) or "veto" in text.lower()):
                continue
            usable_ = urlsplit(url).hostname == HOST and url.lower().endswith((".htm", ".html"))
            out.setdefault(
                f"veto_message:{target.split(':', 1)[1]}:{_slug(url)}",
                {
                    "kind": "veto_message",
                    "second_hop": True,
                    "linked_from_page": rec["path"],
                    "act_key_of_that_page": target.split(":", 1)[1],
                    "vetoed_lines_of_that_page_the_packets_quote": [],
                    "candidate_addresses": [url] if usable_ else [],
                    "address_state": "linked_from_a_page_of_the_ledger_and_not_requested"
                    if usable_
                    else "linked_and_not_an_html_page_on_planalto",
                },
            )
    return {
        "targets": dict(sorted(out.items())),
        "veto_message_links_of_archived_pages_with_no_vetoed_line_the_packets_quote": dict(
            sorted(other_veto_links.items())
        ),
    }


def by_stem_inverse(by_stem: dict[str, str], page_key: str) -> str:
    return next(stem for stem, key in by_stem.items() if key == page_key).lower()


# ---- the provenance record ----------------------------------------------------------------------

RECORD_KEYS = (
    "target",
    "locator",
    "fetch",
    "raw",
    "f5_blocks_removed",
    "content",
    "form",
    "path",
    "xz",
    "identity",
)
LOCATOR_KEYS = ("url", "origin", "decision")
FETCH_KEYS = (
    "fetched_utc",
    "final_url",
    "http_status",
    "last_modified",
    "user_agent",
    "failed_attempts",
)
HASH_KEYS = ("sha256", "bytes")
LEDGER_KEYS = ("schema_version", "what", "records")
ORIGINS = ("link_in_an_archived_page", "decision_entry")
_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
_HEX = re.compile(r"[0-9a-f]{64}")
_ENTRY = re.compile(r"^## \d{4}-\d{2}-\d{2} — (D\d+):", re.MULTILINE)

SCHEMA = {
    "schema_version": SCHEMA_VERSION,
    "ledger": "data/legal_archive/acquisition_ledger.json",
    "ledger_keys": list(LEDGER_KEYS),
    "record": {
        "target": "A key of `targets` in the plan.",
        "locator": {
            "url": f"The address requested: https, host {HOST}.",
            "origin": "`link_in_an_archived_page`: the address is one of the target's "
            "`candidate_addresses`. `decision_entry`: it is not, and `decision` names the "
            "DECISIONS.md entry whose text holds the address.",
            "decision": "null, or `D` and digits.",
        },
        "fetch": {
            "fetched_utc": "When the response was read, as YYYY-MM-DDTHH:MM:SSZ.",
            "final_url": "The address after redirects; same host.",
            "http_status": "200. Any other response is not archived.",
            "last_modified": "The Last-Modified header, or null. No other header is kept.",
            "user_agent": "The User-Agent sent.",
            "failed_attempts": "Requests that failed before this one, as a count.",
        },
        "raw": "SHA-256 and size of the response body. Not reproducible when the page carries "
        "an F5 element; the body itself is never committed.",
        "f5_blocks_removed": "Number of F5 elements removed; 0 means raw and content are equal.",
        "content": "SHA-256 and size of what the committed file decompresses to: the body "
        "without the F5 element and nothing else (statute_text.strip_f5).",
        "form": f"`{FORM}`. A PDF or Word file has no form here (see D114 for those).",
        "path": f"`{PAGES_REL}/<target with `:` as `_`>.<fetched_utc digits>.htm.xz`.",
        "xz": "SHA-256 and size of the committed file.",
        "identity": {
            "first_act_named": "For an act: the first act the page's wording names, as a key "
            "and as printed. It must be the target's act.",
            "names_the_act_of_the_linking_page": "For a veto message: whether the text names "
            "the act of the page that linked it. Recorded, not required.",
            "articles_of_the_vetoed_lines_named": "For a veto message: for each article of a "
            "vetoed line listed under the target, whether the text holds `art. N`. Recorded, "
            "not required: a message that names none is evidence that another one is owed.",
        },
    },
    "a_record_is_not": [
        "a reading of the act, or of what a veto's reasons mean",
        "the wording in force at any date but that of the fetch: the page is a consolidated one",
        "the publication in the Diário Oficial da União",
        "a source of the corpus: no excerpt is cut from it and the engine reads none of it",
        "an answer to a question of docs/LEGAL_L234_PERGUNTAS_SOBRE_FONTES.md",
    ],
    "no_field_holds": "a summary, a conclusion or a reviewer's answer; an unknown field refuses "
    "the ledger",
}


def record_path(target: str, fetched_utc: str) -> str:
    return f"{PAGES_REL}/{target.replace(':', '_')}.{re.sub(r'[^0-9TZ]', '', fetched_utc)}.htm.xz"


def identity_of(target: str, spec: dict[str, Any], content: bytes) -> dict[str, Any]:
    """What the page says it is, computed from its bytes. The reader recomputes it."""
    if spec["kind"] == "veto_message":
        text = text_in_force(content)
        articles = sorted(
            {
                row["article"]
                for row in spec["vetoed_lines_of_that_page_the_packets_quote"]
                if row["article"]
            },
            key=int,
        )
        return {
            "names_the_act_of_the_linking_page": spec["act_key_of_that_page"] in act_keys(text),
            "articles_of_the_vetoed_lines_named": {
                a: re.search(rf"\bart\.\s*{a}\b", text, re.IGNORECASE) is not None for a in articles
            },
        }
    return {"first_act_named": first_act_named(content)}


def _decision_entries(root: Path) -> dict[str, str]:
    text = (root / "DECISIONS.md").read_text("utf-8") if (root / "DECISIONS.md").exists() else ""
    marks = list(_ENTRY.finditer(text))
    out = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.setdefault(m.group(1), text[m.start() : end])
    return out


def _shape(obj: Any, keys: tuple[str, ...], where: str) -> list[str]:
    if not isinstance(obj, dict):
        return [f"wrong_type: {where} is not an object"]
    problems = [f"unknown_key: {where}.{k}" for k in sorted(set(obj) - set(keys))]
    problems += [f"missing_key: {where}.{k}" for k in keys if k not in obj]
    return problems


def _hash_row(obj: Any, where: str) -> list[str]:
    problems = _shape(obj, HASH_KEYS, where)
    if problems:
        return problems
    if not (isinstance(obj["sha256"], str) and _HEX.fullmatch(obj["sha256"])):
        problems.append(f"bad_sha256: {where}")
    if type(obj["bytes"]) is not int or obj["bytes"] <= 0:
        problems.append(f"wrong_type: {where}.bytes")
    return problems


def _planalto(url: Any) -> bool:
    if not isinstance(url, str):
        return False
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.hostname == HOST and not parts.query


def validate_record(
    rec: Any, plan_targets: dict[str, Any], root: Path, entries: dict[str, str]
) -> list[str]:
    """Every reason one record is refused. An empty list is a record that stands."""
    problems = _shape(rec, RECORD_KEYS, "record")
    if problems:
        return problems
    problems += _shape(rec["locator"], LOCATOR_KEYS, "locator")
    problems += _shape(rec["fetch"], FETCH_KEYS, "fetch")
    for name in ("raw", "content", "xz"):
        problems += _hash_row(rec[name], name)
    if not isinstance(rec["identity"], dict):
        problems.append("wrong_type: identity is not an object")
    if not isinstance(rec["target"], str) or not isinstance(rec["path"], str):
        problems.append("wrong_type: target or path")
    if type(rec["f5_blocks_removed"]) is not int or rec["f5_blocks_removed"] < 0:
        problems.append("wrong_type: f5_blocks_removed")
    if problems:
        return problems

    spec = plan_targets.get(rec["target"])
    if spec is None:
        return [f"unknown_target: {rec['target']}"]
    loc, fetch = rec["locator"], rec["fetch"]
    if not _planalto(loc["url"]):
        problems.append("address_not_https_planalto: locator.url")
    if loc["origin"] not in ORIGINS:
        problems.append(f"unknown_origin: {loc['origin']}")
    elif loc["origin"] == "link_in_an_archived_page":
        if loc["url"] not in spec["candidate_addresses"]:
            problems.append("address_not_a_candidate_of_the_plan")
        if loc["decision"] is not None:
            problems.append("decision_given_for_a_linked_address")
    else:
        entry = entries.get(loc["decision"]) if isinstance(loc["decision"], str) else None
        if entry is None:
            problems.append("decision_entry_not_found")
        elif not isinstance(loc["url"], str) or loc["url"] not in entry:
            problems.append("decision_entry_does_not_hold_the_address")
        if loc["url"] in spec["candidate_addresses"]:
            problems.append("decision_given_for_a_linked_address")
    if not (isinstance(fetch["fetched_utc"], str) and _UTC.fullmatch(fetch["fetched_utc"])):
        problems.append("bad_timestamp: fetch.fetched_utc")
    else:
        try:
            datetime.strptime(fetch["fetched_utc"], "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            problems.append("bad_timestamp: fetch.fetched_utc")
    if fetch["http_status"] != 200 or type(fetch["http_status"]) is not int:
        problems.append("http_status_not_200")
    if not _planalto(fetch["final_url"]):
        problems.append("address_not_https_planalto: fetch.final_url")
    if not (fetch["last_modified"] is None or isinstance(fetch["last_modified"], str)):
        problems.append("wrong_type: fetch.last_modified")
    if not isinstance(fetch["user_agent"], str) or not fetch["user_agent"]:
        problems.append("wrong_type: fetch.user_agent")
    if type(fetch["failed_attempts"]) is not int or fetch["failed_attempts"] < 0:
        problems.append("wrong_type: fetch.failed_attempts")
    if rec["form"] != FORM:
        problems.append(f"form_not_supported: {rec['form']}")
    if problems:
        return problems

    if rec["path"] != record_path(rec["target"], fetch["fetched_utc"]):
        problems.append("path_not_of_the_record")
        return problems
    file = root / rec["path"]
    if not file.is_file():
        return ["file_missing"]
    packed = file.read_bytes()
    if digest(packed) != rec["xz"]:
        problems.append("xz_hash_mismatch")
    try:
        content = lzma.decompress(packed)
    except lzma.LZMAError:
        return problems + ["file_is_not_xz"]
    if digest(content) != rec["content"]:
        problems.append("content_hash_mismatch")
    if strip_f5(content)[1]:
        problems.append("f5_element_in_the_committed_page")
    if rec["f5_blocks_removed"] == 0 and rec["raw"] != rec["content"]:
        problems.append("raw_differs_with_no_f5_element_removed")
    if rec["f5_blocks_removed"] > 0 and rec["raw"]["bytes"] <= rec["content"]["bytes"]:
        problems.append("raw_not_larger_with_an_f5_element_removed")
    if b"<html" not in content[:4096].lower():
        problems.append("not_an_html_page")
    recomputed = identity_of(rec["target"], spec, content)
    if rec["identity"] != recomputed:
        problems.append("identity_is_not_what_the_page_gives")
    if spec["kind"] == "act" and recomputed["first_act_named"]["key"] != spec["act_key"]:
        problems.append("page_does_not_name_the_act")
    return problems


def read_ledger(root: Path) -> dict[str, Any]:
    return strict_json((root / LEDGER_REL).read_text("utf-8"))


def validate_ledger(ledger: Any, plan_targets: dict[str, Any], root: Path) -> list[str]:
    """Every reason the ledger is refused, each with the record it is about."""
    problems = _shape(ledger, LEDGER_KEYS, "ledger")
    if problems:
        return problems
    if ledger["schema_version"] != SCHEMA_VERSION or not isinstance(ledger["records"], list):
        return ["wrong_type: ledger.schema_version or ledger.records"]
    entries = _decision_entries(root)
    seen: set[tuple[str, str]] = set()
    named: set[str] = set()
    for n, rec in enumerate(ledger["records"]):
        mine = validate_record(rec, plan_targets, root, entries)
        if not mine:
            key = (rec["target"], rec["fetch"]["fetched_utc"])
            if key in seen:
                mine.append("duplicate_record")
            seen.add(key)
        if isinstance(rec, dict) and isinstance(rec.get("path"), str):
            named.add(rec["path"])
        problems += [f"record {n}: {p}" for p in mine]
    pages = root / PAGES_REL
    if pages.is_dir():
        for file in sorted(pages.rglob("*")):
            rel = file.relative_to(root).as_posix()
            if file.is_file() and rel not in named:
                problems.append(f"file_no_record_names: {rel}")
    return problems


def ingest(
    root: Path,
    target: str,
    url: str,
    raw: bytes,
    *,
    fetched_utc: str,
    final_url: str | None = None,
    http_status: int = 200,
    last_modified: str | None = None,
    user_agent: str = "none: read from a file on disk",
    failed_attempts: int = 0,
    decision: str | None = None,
) -> dict[str, Any]:
    """Write the page without its F5 element and add its record, or raise and write nothing."""
    ledger = read_ledger(root)
    plan_targets = targets(root, ledger)["targets"]
    spec = plan_targets.get(target)
    if spec is None:
        raise Refused(f"unknown_target: {target}")
    content, removed = strip_f5(raw)
    packed = lzma.compress(content, preset=9 | lzma.PRESET_EXTREME)
    rec = {
        "target": target,
        "locator": {
            "url": url,
            "origin": "decision_entry" if decision else "link_in_an_archived_page",
            "decision": decision,
        },
        "fetch": {
            "fetched_utc": fetched_utc,
            "final_url": final_url or url,
            "http_status": http_status,
            "last_modified": last_modified,
            "user_agent": user_agent,
            "failed_attempts": failed_attempts,
        },
        "raw": digest(raw),
        "f5_blocks_removed": len(removed),
        "content": digest(content),
        "form": FORM,
        "path": record_path(target, fetched_utc),
        "xz": digest(packed),
        "identity": identity_of(target, spec, content),
    }
    file = root / rec["path"]
    if file.exists():
        raise Refused("duplicate_record")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(packed)
    candidate = {**ledger, "records": [*ledger["records"], rec]}
    problems = validate_ledger(candidate, plan_targets, root)
    if problems:
        file.unlink()
        raise Refused("; ".join(problems))
    (root / LEDGER_REL).write_text(_serialized(candidate), "utf-8")
    return rec


def fetch_and_ingest(
    root: Path, target: str, url: str | None, decision: str | None, fetcher: Any = None
) -> dict[str, Any]:
    """One page requested and ingested. `fetcher` stands in for the network in the tests."""
    import planalto_source_hashes as live  # the request and the User-Agent of D061

    spec = targets(root, read_ledger(root))["targets"].get(target)
    if spec is None:
        raise Refused(f"unknown_target: {target}")
    if url is None:
        if len(spec["candidate_addresses"]) != 1:
            raise Refused("the target has no single candidate address; name one")
        url = spec["candidate_addresses"][0]
    if not _planalto(url):
        raise Refused("address_not_https_planalto: locator.url")
    got, failed = live.fetch_with_retries(url, 3, 5.0, 60.0, fetcher=fetcher, sleep=lambda _s: None)
    if got is None:
        raise Refused(f"no response after {len(failed)} requests: {failed[-1]}")
    return ingest(
        root,
        target,
        url,
        got["raw"],
        fetched_utc=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        final_url=got["final_url"],
        http_status=got["http_status"],
        last_modified=got["last_modified"],
        user_agent=live.USER_AGENT,
        failed_attempts=len(failed),
        decision=decision,
    )


# ---- controls -----------------------------------------------------------------------------------

_SYNTHETIC_F5 = b"<script id=\"f5_cspm\">(function(){f5_p:'ABCDEFGH'})();</script>"


def synthetic_page(heading: str, body: str = "") -> bytes:
    """A page made up for a control. It is not an act and no line of it is statute wording."""
    html = (
        "<html><head><title>controle</title></head><body>"
        "<p>P&aacute;gina sint&eacute;tica de controle; n&atilde;o &eacute; um ato.</p>"
        f"<p>{heading}</p>{body}</body></html>"
    )
    return html.encode("cp1252") + _SYNTHETIC_F5


def _scratch_root(parent: Path) -> Path:
    """A directory with the committed inputs linked in and an empty ledger of its own."""
    root = parent / "root"
    (root / "data" / "legal_archive").mkdir(parents=True)
    for rel in ("data/manifests", "data/planalto_archive"):
        (root / rel).symlink_to(ROOT / rel)
    (root / "DECISIONS.md").write_text(
        "## 2000-01-01 — D900: control entry\n\n"
        "- names https://www.planalto.gov.br/ccivil_03/controle/outro.htm\n",
        "utf-8",
    )
    (root / LEDGER_REL).write_text(_serialized(empty_ledger()), "utf-8")
    return root


def empty_ledger() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "what": "Provenance records of pages fetched as evidence for findings L2, L3 and L4 "
        "(DECISIONS.md D170). Written by scripts/legal_source_acquisition.py ingest or fetch, "
        "read by its --check; never edited by hand. Empty: no page has been fetched.",
        "records": [],
    }


def controls() -> dict[str, Any]:
    """Records planted in a scratch directory: one that stands, and ones the reader must refuse.

    Every page is synthetic and nothing is written under the tree.
    """
    plan_now = targets(ROOT, empty_ledger())["targets"]
    act_target = next(k for k, v in plan_now.items() if v["kind"] == "act")
    act_spec = plan_now[act_target]
    veto_target = next(
        k for k, v in plan_now.items() if v["kind"] == "veto_message" and v["candidate_addresses"]
    )
    veto_spec = plan_now[veto_target]
    when = "2000-01-01T00:00:00Z"
    heading = act_spec["act"].upper().replace("Nº", "N&ordm;")
    good_page = synthetic_page(
        f"{heading}, DE 1 DE JANEIRO DE 2000.",
        '<p><a href="../Msg/Vep/VEP-000-00.htm">Mensagem de veto</a></p>',
    )
    out: dict[str, Any] = {"pages_are_synthetic": True, "written_under_the_tree": False}
    rows: dict[str, Any] = {}

    def refused_by_reader(name: str, expect: str, mutate: Any) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _scratch_root(Path(tmp))
            ingest(
                root, act_target, act_spec["candidate_addresses"][0], good_page, fetched_utc=when
            )
            text = mutate(root)
            try:
                ledger = strict_json(text) if text is not None else read_ledger(root)
                problems = validate_ledger(ledger, targets(root, ledger)["targets"], root)
            except Refused as exc:
                problems = [str(exc)]
            codes = sorted({re.sub(r"^record \d+: ", "", p).split(":")[0] for p in problems})
            rows[name] = {"expected": expect, "refused_with": codes, "held": expect in codes}

    def edit(fn: Any) -> Any:
        def run(root: Path) -> None:
            ledger = read_ledger(root)
            fn(ledger["records"][0], root, ledger)
            (root / LEDGER_REL).write_text(_serialized(ledger), "utf-8")

        return run

    def set_(path: tuple[str, ...], value: Any) -> Any:
        def fn(rec: dict[str, Any], _root: Path, _ledger: dict[str, Any]) -> None:
            node = rec
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value

        return edit(fn)

    def repack(page: bytes, fix_hashes: bool) -> Any:
        def fn(rec: dict[str, Any], root: Path, _ledger: dict[str, Any]) -> None:
            packed = lzma.compress(page)
            (root / rec["path"]).write_bytes(packed)
            if fix_hashes:
                rec["xz"], rec["content"] = digest(packed), digest(page)

        return edit(fn)

    # The record that stands, and what the plan then adds.
    with tempfile.TemporaryDirectory() as tmp:
        root = _scratch_root(Path(tmp))
        rec = ingest(
            root, act_target, act_spec["candidate_addresses"][0], good_page, fetched_utc=when
        )
        ledger = read_ledger(root)
        after = targets(root, ledger)["targets"]
        out["a_record_that_stands"] = {
            "target": act_target,
            "problems": validate_ledger(ledger, after, root),
            "f5_blocks_removed": rec["f5_blocks_removed"],
            "raw_larger_than_content": rec["raw"]["bytes"] > rec["content"]["bytes"],
            "identity": rec["identity"],
            "second_hop_targets_the_plan_adds": sorted(set(after) - set(plan_now)),
        }
        vrec = ingest(
            root,
            veto_target,
            veto_spec["candidate_addresses"][0],
            synthetic_page("MENSAGEM DE CONTROLE", "<p>Texto que n&atilde;o cita artigo.</p>"),
            fetched_utc=when,
        )
        ledger = read_ledger(root)
        out["a_veto_message_that_names_no_article_stands"] = {
            "target": veto_target,
            "problems": validate_ledger(ledger, targets(root, ledger)["targets"], root),
            "identity": vrec["identity"],
        }

    other_act = strip_f5(synthetic_page("LEI N&ordm; 1, DE 1 DE JANEIRO DE 2000."))[0]
    refused_by_reader("unknown_field", "unknown_key", set_(("summary",), "what the act says"))
    refused_by_reader("unknown_fetch_field", "unknown_key", set_(("fetch", "cookie"), "x"))
    refused_by_reader(
        "missing_field",
        "missing_key",
        edit(lambda rec, _r, _l: rec.pop("identity")),
    )
    refused_by_reader("target_not_in_the_plan", "unknown_target", set_(("target",), "act:l1"))
    refused_by_reader(
        "address_the_plan_does_not_derive",
        "address_not_a_candidate_of_the_plan",
        set_(("locator", "url"), f"https://{HOST}/ccivil_03/controle/outro.htm"),
    )
    refused_by_reader(
        "address_on_another_host",
        "address_not_https_planalto",
        set_(("locator", "url"), "https://example.org/L.htm"),
    )
    refused_by_reader(
        "address_not_https",
        "address_not_https_planalto",
        set_(("locator", "url"), act_spec["candidate_addresses"][0].replace("https", "http")),
    )
    refused_by_reader(
        "decision_entry_that_does_not_exist",
        "decision_entry_not_found",
        edit(
            lambda rec, _r, _l: rec["locator"].update(
                url=f"https://{HOST}/ccivil_03/controle/outro.htm",
                origin="decision_entry",
                decision="D999",
            )
        ),
    )
    refused_by_reader(
        "decision_entry_that_does_not_hold_the_address",
        "decision_entry_does_not_hold_the_address",
        edit(
            lambda rec, _r, _l: rec["locator"].update(
                url=f"https://{HOST}/ccivil_03/controle/terceiro.htm",
                origin="decision_entry",
                decision="D900",
            )
        ),
    )
    refused_by_reader(
        "redirect_off_the_host",
        "address_not_https_planalto",
        set_(("fetch", "final_url"), "https://example.org/L.htm"),
    )
    refused_by_reader(
        "status_other_than_200", "http_status_not_200", set_(("fetch", "http_status"), 404)
    )
    refused_by_reader(
        "timestamp_not_utc", "bad_timestamp", set_(("fetch", "fetched_utc"), "2000-01-01 00:00")
    )
    refused_by_reader("hash_not_hex", "bad_sha256", set_(("raw", "sha256"), "abc"))
    refused_by_reader("another_form", "form_not_supported", set_(("form",), "extracted_text"))
    refused_by_reader(
        "path_outside_the_pages_directory",
        "path_not_of_the_record",
        set_(("path",), "data/planalto_archive/corpus/lc214.htm.xz"),
    )
    refused_by_reader(
        "file_removed", "file_missing", edit(lambda rec, root, _l: (root / rec["path"]).unlink())
    )
    refused_by_reader("file_replaced", "xz_hash_mismatch", repack(other_act, False))
    refused_by_reader(
        "content_hash_edited", "content_hash_mismatch", set_(("content", "sha256"), "0" * 64)
    )
    refused_by_reader(
        "raw_fetch_committed", "f5_element_in_the_committed_page", repack(good_page, True)
    )
    refused_by_reader(
        "raw_hash_edited_to_the_content_hash",
        "raw_not_larger_with_an_f5_element_removed",
        edit(lambda rec, _r, _l: rec.update(raw=dict(rec["content"]))),
    )
    refused_by_reader(
        "page_of_another_act_with_its_hashes_and_the_old_identity",
        "identity_is_not_what_the_page_gives",
        repack(other_act, True),
    )
    refused_by_reader(
        "page_of_another_act_with_its_hashes_and_its_identity",
        "page_does_not_name_the_act",
        edit(
            lambda rec, root, _l: (
                (root / rec["path"]).write_bytes(lzma.compress(other_act)),
                rec.update(
                    xz=digest((root / rec["path"]).read_bytes()),
                    content=digest(other_act),
                    raw=digest(other_act),
                    f5_blocks_removed=0,
                    identity={"first_act_named": first_act_named(other_act)},
                ),
            )
        ),
    )
    refused_by_reader(
        "error_page_that_is_not_html",
        "not_an_html_page",
        edit(
            lambda rec, root, _l: (
                (root / rec["path"]).write_bytes(lzma.compress(b"Service unavailable")),
                rec.update(
                    xz=digest((root / rec["path"]).read_bytes()),
                    content=digest(b"Service unavailable"),
                    raw=digest(b"Service unavailable"),
                    f5_blocks_removed=0,
                ),
            )
        ),
    )
    refused_by_reader(
        "same_record_twice",
        "duplicate_record",
        edit(lambda rec, _r, ledger: ledger["records"].append(json.loads(json.dumps(rec)))),
    )
    refused_by_reader(
        "file_with_no_record",
        "file_no_record_names",
        lambda root: (root / PAGES_REL / "extra.htm.xz").write_bytes(b"x") and None,
    )
    refused_by_reader(
        "ledger_with_an_unknown_field",
        "unknown_key",
        edit(lambda _rec, _r, ledger: ledger.update(reviewed_by="someone")),
    )
    refused_by_reader(
        "repeated_json_key",
        "duplicate_json_key",
        lambda root: (
            (root / LEDGER_REL)
            .read_text("utf-8")
            .replace('"records":', '"schema_version": 1,\n  "records":', 1)
        ),
    )
    refused_by_reader(
        "float_where_a_count_is",
        "non_integer_number",
        lambda root: (
            (root / LEDGER_REL)
            .read_text("utf-8")
            .replace('"failed_attempts": 0', '"failed_attempts": 0.0', 1)
        ),
    )

    # Ingest itself refuses and leaves nothing behind.
    ingest_rows: dict[str, Any] = {}
    for name, kwargs in (
        ("page_of_another_act", {"raw": other_act}),
        ("address_the_plan_does_not_derive", {"url": f"https://{HOST}/ccivil_03/x/y.htm"}),
        ("status_other_than_200", {"http_status": 503}),
    ):
        with tempfile.TemporaryDirectory() as tmp:
            root = _scratch_root(Path(tmp))
            args = {"url": act_spec["candidate_addresses"][0], "raw": good_page, **kwargs}
            status = kwargs.get("http_status", 200)
            try:
                ingest(
                    root,
                    act_target,
                    args["url"],
                    args["raw"],
                    fetched_utc=when,
                    http_status=status,
                )
                refused = False
            except Refused:
                refused = True
            left = (
                sorted(p.name for p in (root / PAGES_REL).glob("*"))
                if (root / PAGES_REL).is_dir()
                else []
            )
            ingest_rows[name] = {
                "refused": refused,
                "files_left": left,
                "records_left": len(read_ledger(root)["records"]),
            }
    out["refused_by_the_reader"] = rows
    out["refused_at_ingest"] = ingest_rows
    out["n_refusals_planted"] = len(rows) + len(ingest_rows)
    out["n_refusals_held"] = sum(r["held"] for r in rows.values()) + sum(
        r["refused"] and not r["files_left"] and r["records_left"] == 0
        for r in ingest_rows.values()
    )
    return out


def identity_rule_on_committed_pages() -> dict[str, Any]:
    """The rule `first_act_named`, run on the pages the tree already holds."""
    rows = {}
    for key, row in _archived_pages(ROOT).items():
        stem = Path(row["path"]).name.removesuffix(".htm.xz").lower()
        got = first_act_named(row["page"])
        kind_known = re.fullmatch(r"(lc|ec|mpv|del|d|l)\d+", stem) is not None
        rows[key] = {
            "path": row["path"],
            "act_of_the_page_as_its_file_is_named": stem if kind_known else None,
            "first_act_named": got,
            "rule_gives_the_act_of_the_page": got["key"] == stem if kind_known else None,
        }
    judged = [r for r in rows.values() if r["rule_gives_the_act_of_the_page"] is not None]
    return {
        "pages": rows,
        "pages_of_a_kind_the_rule_names": len(judged),
        "of_those_the_rule_gives_the_act_of_the_page": sum(
            r["rule_gives_the_act_of_the_page"] for r in judged
        ),
        "pages_of_another_kind": sorted(
            k for k, r in rows.items() if r["rule_gives_the_act_of_the_page"] is None
        ),
    }


# ---- the plan -----------------------------------------------------------------------------------

STEPS: tuple[dict[str, str], ...] = (
    {
        "id": "S1",
        "what": "Derive the addresses from the archived pages and write this plan.",
        "how": "make legal-source-acquisition",
        "state": "done_here",
        "whose": "this lane",
    },
    {
        "id": "S2",
        "what": "Say in a dated DECISIONS.md entry which targets are fetched, by whom and on "
        "which day. A fetch reads public pages of the host the corpus is built from, so it "
        "needs no authorization line; the entry is owed because the tree then holds text it "
        "did not hold.",
        "how": "a decision entry",
        "state": "not_done",
        "whose": "the owner, or a lane the owner gives it to",
    },
    {
        "id": "S3",
        "what": "Fetch the acts the wording itself names, then the acts named only in an "
        "editorial note, in the order of `acquisition_order`. One request at a time.",
        "how": "scripts/legal_source_acquisition.py fetch TARGET",
        "state": "not_run",
        "whose": "as S2",
    },
    {
        "id": "S4",
        "what": "Fetch the veto message each page with a vetoed line links. The record keeps "
        "whether the message names the act and the articles of the vetoed lines; a message "
        "that names none stands as a record and says another message is owed.",
        "how": "scripts/legal_source_acquisition.py fetch TARGET",
        "state": "not_run",
        "whose": "as S2",
    },
    {
        "id": "S5",
        "what": "Rebuild the plan. Veto-message links of the act pages the ledger now holds "
        "become targets of their own (an amending act can carry its own veto), and are "
        "fetched as in S4.",
        "how": "make legal-source-acquisition",
        "state": "not_run",
        "whose": "as S2",
    },
    {
        "id": "S6",
        "what": "Fetch every target again on another day and compare the token-stripped hash "
        "of the two records. A page that moved between the days was amended or re-edited; "
        "both records stay.",
        "how": "scripts/legal_source_acquisition.py fetch TARGET",
        "state": "not_run",
        "whose": "as S2",
    },
    {
        "id": "S7",
        "what": "Put the Portuguese sheet to the professional beside the sheet of D151. The "
        "tree has no import path for an answer to either sheet and no review has been run.",
        "how": "docs/LEGAL_L234_PERGUNTAS_SOBRE_FONTES.md",
        "state": "not_done",
        "whose": "the owner",
    },
    {
        "id": "S8",
        "what": "For a line that leaves a matter to an act it does not identify: when the "
        "professional or the owner names the act and its address, a decision entry holds the "
        "address and the record cites the entry (`origin: decision_entry`).",
        "how": "a decision entry, then ingest or fetch with --decision",
        "state": "waits_on_S7",
        "whose": "the owner",
    },
    {
        "id": "S9",
        "what": "Teach the gap count of D151 to read the ledger, in the entry that settles a "
        "finding or before it. Until then `legal_l234_review_evidence.json` counts pages "
        "under data/planalto_archive only and its count does not move when a record is added.",
        "how": "scripts/legal_l234_review_evidence.py, in a later entry",
        "state": "not_done",
        "whose": "a later lane",
    },
)


def build() -> dict[str, Any]:
    ledger = read_ledger(ROOT)
    plan = targets(ROOT, ledger)
    tgt = plan["targets"]
    problems = validate_ledger(ledger, tgt, ROOT)
    acts = {k: v for k, v in tgt.items() if v["kind"] == "act"}
    vetoes = {k: v for k, v in tgt.items() if v["kind"] == "veto_message"}
    delegated = {k: v for k, v in tgt.items() if v["kind"] == "delegated_act"}
    per_target: dict[str, list[dict[str, Any]]] = {}
    for rec in ledger["records"] if not problems else []:
        per_target.setdefault(rec["target"], []).append(rec)
    order = sorted(
        acts,
        key=lambda k: (acts[k]["only_in_an_editorial_note"], -len(acts[k]["named_in"]), k),
    ) + sorted(k for k, v in vetoes.items() if v["candidate_addresses"])
    gaps = json.loads(EVIDENCE.read_text("utf-8"))["evidence_gaps"]
    ctl = controls()
    return {
        "what": "Where the acts and veto messages the L2/L3/L4 wording points at can be fetched "
        "from, read from links of the archived Planalto pages, and the record a fetched page "
        "must carry. Written by scripts/legal_source_acquisition.py. No address was requested.",
        "decision": DECISION,
        "issue": 32,
        "findings": ["L2", "L3", "L4"],
        "decides_nothing": True,
        "fetches_nothing": True,
        "calls_no_model": True,
        "edits_no_source_file": True,
        "an_answer_is_in_the_tree": False,
        "reads": {
            "gaps": EVIDENCE.relative_to(ROOT).as_posix(),
            "archived_pages": INDEX.relative_to(ROOT).as_posix(),
            "ledger": LEDGER_REL,
        },
        "counts": {
            "acts_named_and_not_archived": len(acts),
            "acts_with_a_candidate_address": sum(
                bool(v["candidate_addresses"]) for v in acts.values()
            ),
            "acts_with_one_candidate_address": sum(
                len(v["candidate_addresses"]) == 1 for v in acts.values()
            ),
            "links_whose_anchor_names_a_target_act_and_whose_address_carries_another_number": sum(
                not c["address_carries_the_number_of_the_act"]
                for v in acts.values()
                for c in v["links_under_an_anchor_that_names_the_act"]
            ),
            "vetoed_lines_the_packets_quote": len(gaps["vetoed_lines"]),
            "veto_message_targets": len(vetoes),
            "veto_message_targets_with_a_candidate_address": sum(
                bool(v["candidate_addresses"]) for v in vetoes.values()
            ),
            "lines_that_leave_the_matter_to_another_act": len(delegated),
            "of_those_lines_with_a_candidate_address": sum(
                bool(v["candidate_addresses"]) for v in delegated.values()
            ),
            "addresses_requested": 0,
            "records_in_the_ledger": len(ledger["records"]),
            "targets_with_a_record": len(per_target),
            "targets_with_records_of_two_days": sum(
                len({r["fetch"]["fetched_utc"][:10] for r in recs}) > 1
                for recs in per_target.values()
            ),
            "targets_whose_records_differ_in_content": sum(
                len({r["content"]["sha256"] for r in recs}) > 1 for recs in per_target.values()
            ),
        },
        "ledger_problems": problems,
        "acquisition_order": order,
        "targets": tgt,
        "veto_message_links_of_archived_pages_with_no_vetoed_line_the_packets_quote": plan[
            "veto_message_links_of_archived_pages_with_no_vetoed_line_the_packets_quote"
        ],
        "steps": list(STEPS),
        "schema": SCHEMA,
        "identity_rule_on_committed_pages": identity_rule_on_committed_pages(),
        "controls": ctl,
        "questions": questions(tgt),
        "known_limits": [
            "An address is a link of a committed page. It was not requested, so whether it "
            "answers, redirects or holds the act is not known.",
            "A link is matched by its anchor text with the pattern D151 names acts with; a link "
            "worded another way is missed, and so is an act the pages do not link.",
            "The identity rule reads the first act a page names. It was checked on the pages "
            "the tree holds; a page laid out another way can fail it, and the record is then "
            "refused, not repaired.",
            "The fetch command was exercised with a stand-in for the network only.",
            "The questions were written by an engineer and no professional has read them.",
        ],
    }


# ---- the questions ------------------------------------------------------------------------------

# This project's wording, in Portuguese. `follows` is what the plan does with each answer; it is
# an engineer's mapping to an acquisition step and not a reading of the law.
GENERAL = (
    {
        "id": "G-1",
        "text": "A página compilada de um ato no portal de legislação do Planalto "
        "(www.planalto.gov.br/ccivil_03) é fonte suficiente para estabelecer a redação de um "
        "dispositivo vigente em uma data determinada?",
        "answers": [
            "Sim.",
            "Sim, desde que conferida com a publicação no Diário Oficial da União.",
            "Não; é necessária a publicação no Diário Oficial da União.",
            "Não; é necessária outra fonte (indique).",
        ],
        "follows": [
            "the records of S3 to S6 suffice as the source of wording",
            "a DOU copy is owed beside each record; the schema has no form for it yet",
            "as (b), and a record of the compiled page is context only",
            "the owner names the source in an entry (S8)",
        ],
    },
    {
        "id": "G-2",
        "text": "Quando uma nota editorial da página compilada informa que a redação foi dada, "
        "ou o dispositivo foi incluído, por outro ato, é necessário ler o ato alterador para "
        "saber desde quando essa redação produz efeitos?",
        "answers": [
            "Sim, sempre.",
            "Somente quando o ato alterador tem cláusula de vigência ou de produção de efeitos "
            "diferente da data de sua publicação.",
            "Não; a nota editorial basta.",
        ],
        "follows": [
            "every act named only in a note is fetched (S3)",
            "as (a): the clause is in the amending act, so it is fetched to be read",
            "the acts named only in a note need no record; the owner says so in an entry",
        ],
    },
)
_SOURCE_Q = {
    "text": "A fonte que o(a) senhor(a) usaria para consultar esse ato é a página abaixo? O "
    "endereço foi extraído de links das páginas arquivadas e não foi acessado.",
    "answers": ["Sim.", "Não; usaria (indique o endereço ou a publicação):"],
    "follows": ["fetch the candidate (S3)", "a decision entry holds the address named (S8)"],
}


def _act_questions(target: str, spec: dict[str, Any]) -> list[dict[str, Any]]:
    key, act = spec["act_key"], spec["act"]
    qs: list[dict[str, Any]] = []
    if not spec["only_in_an_editorial_note"]:
        qs.append(
            {
                "text": f"As linhas abaixo remetem à {act}. Para ler essas linhas é necessário "
                "o texto do ato citado? Indique o dispositivo do ato citado que deve ser lido.",
                "answers": [
                    "Sim. Dispositivo:",
                    "Sim, e também a regulamentação desse dispositivo (indique o ato):",
                    "Não; as linhas se leem sem o ato citado.",
                ],
                "follows": [
                    "fetch the act (S3)",
                    "fetch the act (S3); the regulation is a new target by entry (S8)",
                    "the act needs no record; the owner says so in an entry",
                ],
            }
        )
    else:
        qs.append(
            {
                "text": "As linhas abaixo trazem nota editorial que atribui a redação ou a "
                f"inclusão do dispositivo à {act}. Desde que data a redação anotada produz "
                "efeitos? Indique o dispositivo do ato alterador que fixa essa data.",
                "answers": [
                    "Desde a data de publicação do ato alterador. Data:",
                    "Desde outra data fixada no próprio ato alterador. Data e dispositivo:",
                    "A data varia conforme o dispositivo alterado (indique):",
                ],
                "follows": ["fetch the act (S3)"] * 3,
            }
        )
        qs.append(
            {
                "text": "A redação anterior a essa alteração continua aplicável a fatos "
                "geradores de algum período?",
                "answers": [
                    "Não.",
                    "Sim, aos fatos geradores anteriores à data indicada na pergunta anterior.",
                    "Sim, por outra razão (indique o dispositivo):",
                ],
                "follows": [
                    "nothing more is fetched",
                    "the earlier wording is owed; the compiled page may not hold it (G-1)",
                    "as (b)",
                ],
            }
        )
    if key.startswith("mpv"):
        qs.append(
            {
                "text": f"A {act} foi convertida em lei?",
                "answers": [
                    "Sim. Lei de conversão (número e data):",
                    "Não; perdeu a eficácia.",
                    "Não sei.",
                ],
                "follows": [
                    "the converting law is a new target by entry (S8)",
                    "the owner says in an entry what the note then rests on",
                    "nothing follows",
                ],
            }
        )
    qs.append(dict(_SOURCE_Q))
    return [{"id": f"A-{key}-{n}", **q} for n, q in enumerate(qs, 1)]


def _veto_questions(n: int, line: dict[str, Any], has_address: bool) -> list[dict[str, Any]]:
    first = (
        "A linha abaixo é um dispositivo vetado. As razões desse veto estão na mensagem de "
        "veto indicada no cabeçalho da página arquivada (endereço abaixo, extraído da página e "
        "não acessado)?"
        if has_address
        else "A linha abaixo é um dispositivo vetado, e a página arquivada não indica mensagem "
        "de veto. Em qual mensagem estão as razões desse veto?"
    )
    qs = [
        {
            "text": first,
            "answers": ["Sim.", "Não; estão em outra mensagem (indique):", "Não sei."]
            if has_address
            else ["Mensagem (número e data):", "Não sei."],
            "follows": [
                "fetch the linked message (S4)",
                "a decision entry holds the address named (S8)",
                "fetch the linked message (S4); its record says whether it names the article",
            ]
            if has_address
            else ["a decision entry holds the address named (S8)", "nothing follows"],
        },
        {
            "text": "Esse veto foi apreciado pelo Congresso Nacional?",
            "answers": [
                "Sim, e foi mantido.",
                "Sim, e foi rejeitado; o dispositivo foi promulgado (indique onde está o texto):",
                "Ainda não foi apreciado na data desta resposta.",
                "Não sei.",
            ],
            "follows": [
                "nothing more is fetched",
                "the promulgated text is a new target by entry (S8); the archived page prints "
                "the line as vetoed",
                "the answer is dated; the question is asked again before the tag",
                "nothing follows",
            ],
        },
        {
            "text": "O texto vetado ou as razões do veto alteram a leitura dos demais "
            f"dispositivos do mesmo artigo citados nas perguntas {line['about']} de "
            "`docs/LEGAL_L234_PERGUNTAS_AO_REVISOR.md`?",
            "answers": ["Não.", "Sim (explique e indique o dispositivo):"],
            "follows": [
                "the message is context and no finding waits on it",
                "the message is fetched before the finding is put to the owner (S4)",
            ],
        },
    ]
    return [{"id": f"V-{n}-{m}", **q} for m, q in enumerate(qs, 1)]


def _delegated_questions(n: int) -> list[dict[str, Any]]:
    qs = [
        {
            "text": "A linha abaixo remete a matéria a outro ato. Esse ato já foi editado?",
            "answers": [
                "Sim. Ato (espécie, número e data):",
                "Não, até a data desta resposta.",
                "A linha remete a dispositivo da própria lei em que está (indique):",
                "Não sei.",
            ],
            "follows": [
                "the act named is a new target by entry (S8)",
                "the answer is dated; the question is asked again before the tag",
                "the page is archived; the owner records the provision in an entry",
                "nothing follows",
            ],
        },
        {
            "text": "Enquanto esse ato não existir, o que se aplica à matéria?",
            "answers": [
                "A regra da linha não é aplicável até a edição do ato.",
                "Aplica-se regra transitória ou subsidiária (indique o dispositivo):",
                "Não se aplica: o ato já existe.",
            ],
            "follows": [
                "nothing is fetched; what the engine does meanwhile is the owner's (D128, D129)",
                "the provision named is read; if its act is not archived it is a target (S8)",
                "nothing follows",
            ],
        },
    ]
    return [{"id": f"R-{n:02d}-{m}", **q} for m, q in enumerate(qs, 1)]


def questions(tgt: dict[str, Any]) -> dict[str, Any]:
    acts = []
    for target, spec in tgt.items():
        if spec["kind"] == "act":
            acts.append({"target": target, "questions": _act_questions(target, spec)})
    vetoes = []
    seen: set[tuple[str, str]] = set()
    for target, spec in tgt.items():
        if spec["kind"] != "veto_message":
            continue
        for line in spec["vetoed_lines_of_that_page_the_packets_quote"]:
            ident = (line["from"], line["line"])
            if ident in seen:
                continue
            seen.add(ident)
            vetoes.append(
                {
                    "target": target,
                    "line": line,
                    "questions": _veto_questions(
                        len(vetoes) + 1, line, bool(spec["candidate_addresses"])
                    ),
                }
            )
    delegated = [
        {"target": target, "questions": _delegated_questions(int(target.split(":")[1]))}
        for target, spec in tgt.items()
        if spec["kind"] == "delegated_act"
    ]
    n = (
        len(GENERAL)
        + sum(len(g["questions"]) for g in acts)
        + sum(len(g["questions"]) for g in vetoes)
        + sum(len(g["questions"]) for g in delegated)
    )
    return {
        "language": "pt-BR",
        "written_by": "an engineer; no professional has read them",
        "asked_of_anyone": False,
        "an_answer_is_in_the_tree": False,
        "part_of_the_blind_review_pack": False,
        "n_questions": n,
        "general": list(GENERAL),
        "acts": acts,
        "vetoed_lines": vetoes,
        "delegated": delegated,
    }


# ---- rendering ----------------------------------------------------------------------------------


def _table(head: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return out


def _yn(value: Any) -> str:
    return "yes" if value else "no"


def render(m: dict[str, Any]) -> str:
    c, tgt = m["counts"], m["targets"]
    acts = {k: v for k, v in tgt.items() if v["kind"] == "act"}
    vetoes = {k: v for k, v in tgt.items() if v["kind"] == "veto_message"}
    delegated = {k: v for k, v in tgt.items() if v["kind"] == "delegated_act"}
    L = [
        "# Findings L2, L3 and L4: where the missing acts and veto messages can be fetched "
        "from, and what a fetched page must carry",
        "",
        "Generated by `scripts/legal_source_acquisition.py` (`make legal-source-acquisition`) from",
        "`data/legal_archive/acquisition_plan.json`; do not edit by hand. Recorded by",
        f"`{m['decision']}` under `ISSUES.md` issue {m['issue']}. It starts from the gap count of",
        "`docs/LEGAL_L234_REVIEW_EVIDENCE.md` (D151) and repeats none of it.",
        "",
        "**Nothing was fetched and nothing is decided.** Every address below is a link of a "
        "Planalto",
        "page the tree already holds. None was requested, so none is known to answer or to "
        "hold the",
        "act. No page was added to an archive, no excerpt, rule, citation, prompt, contract "
        "sentence",
        "or gold value changed, no model was called and `test_frozen` was not built. A fetched "
        "page",
        "would be evidence for a reader; it would not be a source of the corpus and would not say",
        "what the law is.",
        "",
        "The questions for the professional about these sources are in Portuguese in",
        "`docs/LEGAL_L234_PERGUNTAS_SOBRE_FONTES.md`, written from the same manifest.",
        "",
        "## 1. Acts the wording names and the tree does not hold",
        "",
        f"Acts named and not archived (D151): {c['acts_named_and_not_archived']}. With an "
        "address linked from an archived page under an anchor that names the act: "
        f"{c['acts_with_a_candidate_address']}; with exactly one such address: "
        f"{c['acts_with_one_candidate_address']}. Addresses requested: "
        f"{c['addresses_requested']}.",
        "",
    ]
    rows = []
    for k, v in acts.items():
        linked = v["links_under_an_anchor_that_names_the_act"]
        good = [x for x in linked if x["url"] in v["candidate_addresses"]]
        rows.append(
            [
                f"`{k}`",
                v["act"],
                ", ".join(v["named_under"]),
                _yn(v["only_in_an_editorial_note"]),
                "<br>".join(f"`{u}`" for u in v["candidate_addresses"]) or "**none**",
                sum(x["links"] for x in good),
                ", ".join(sorted({p for x in good for p in x["linked_from"]})),
            ]
        )
    L += _table(
        [
            "target",
            "act",
            "named under",
            "only in an editorial note",
            "address linked from the archived pages (not requested)",
            "links",
            "linked from",
        ],
        rows,
    )
    odd = [
        (k, x)
        for k, v in acts.items()
        for x in v["links_under_an_anchor_that_names_the_act"]
        if x["url"] not in v["candidate_addresses"]
    ]
    L += [""]
    if odd:
        L += [
            "Links whose anchor names a target act and whose address is not taken as a "
            "candidate (it carries another number, is on another host or is not an HTML "
            "page):",
            "",
        ]
        L += [
            f"- `{k}`: `{x['url']}` ({x['links']} link(s), from "
            f"{', '.join(sorted(x['linked_from']))})"
            for k, x in odd
        ]
        L += [""]
    L += [
        "## 2. Veto messages",
        "",
        f"Vetoed lines the packets quote: {c['vetoed_lines_the_packets_quote']}. Veto-message "
        f"targets: {c['veto_message_targets']}, with an address: "
        f"{c['veto_message_targets_with_a_candidate_address']}.",
        "",
    ]
    for k, v in vetoes.items():
        L += [f"### `{k}`", ""]
        L += [f"- Linked from: `{v['linked_from_page']}`"]
        L += [
            "- Address (not requested): "
            + (", ".join(f"`{u}`" for u in v["candidate_addresses"]) or "**none**")
        ]
        if "anchor_texts" in v:
            L += [f"- Anchor text: {', '.join(repr(t) for t in v['anchor_texts'])}"]
            L += [
                "- Vetoed lines of that page that are themselves a link: "
                f"{v['vetoed_lines_of_that_page_that_are_themselves_a_link']}"
            ]
        for row in v["vetoed_lines_of_that_page_the_packets_quote"]:
            L += [f"- {row['about']}, `{row['from']}` (art. {row['article']}): {row['line']}"]
        for item in v.get("not_known", []):
            L += [f"- Not known: {item}."]
        L += [""]
    other = m["veto_message_links_of_archived_pages_with_no_vetoed_line_the_packets_quote"]
    L += [
        "Archived pages with a veto-message link and no vetoed line the packets quote "
        f"(listed in the manifest, not targets): {len(other)}.",
        "",
        "## 3. Lines that leave the matter to an act they do not identify",
        "",
        f"Lines: {c['lines_that_leave_the_matter_to_another_act']}. No address can be read "
        "from committed bytes for an act a line does not identify; each is a question in the "
        "Portuguese sheet and a target only after a decision entry names an address (step S8).",
        "",
    ]
    for k, v in delegated.items():
        named = (
            "; names " + ", ".join(f"`act:{a}`" for a in v["of_those_a_target_above"])
            if v["of_those_a_target_above"]
            else ""
        )
        L += [f"- `{k}` ({v['about']}, `{v['from']}`{named})", f"  > {v['line']}"]
    L += [
        "",
        "## 4. Steps",
        "",
        "Order of the fetches (S3, S4): "
        + ", ".join(f"`{k}`" for k in m["acquisition_order"])
        + ".",
        "",
    ]
    L += _table(
        ["step", "what", "how", "state", "whose"],
        [[s["id"], s["what"], f"`{s['how']}`", s["state"], s["whose"]] for s in m["steps"]],
    )
    s = m["schema"]
    L += [
        "",
        "## 5. The record a fetched page carries",
        "",
        f"The ledger is `{s['ledger']}`. Records in it: {c['records_in_the_ledger']}. The "
        "reader (`--check`) refuses the whole ledger on any problem below; it repairs nothing.",
        "",
    ]
    rows = []
    for key, value in s["record"].items():
        if isinstance(value, dict):
            rows += [[f"`{key}.{sub}`", text] for sub, text in value.items()]
        else:
            rows.append([f"`{key}`", value])
    L += _table(["field", "what it holds"], rows)
    L += ["", "A record is not:", ""]
    L += [f"- {item};" for item in s["a_record_is_not"]]
    L += ["", f"No field holds {s['no_field_holds']}.", ""]
    rule = m["identity_rule_on_committed_pages"]
    L += [
        "The identity rule (the first act the page's wording names is the act) run on the "
        f"pages the tree holds: {rule['of_those_the_rule_gives_the_act_of_the_page']} of "
        f"{rule['pages_of_a_kind_the_rule_names']} pages of a kind the rule names; pages of "
        "another kind, which the rule cannot name: "
        + (", ".join(f"`{p}`" for p in rule["pages_of_another_kind"]) or "none")
        + ".",
        "",
        "## 6. Controls",
        "",
        "Records planted in a scratch directory with synthetic pages; nothing is written "
        "under the tree.",
        "",
    ]
    ctl = m["controls"]
    stands = ctl["a_record_that_stands"]
    L += [
        f"- A well-formed record of `{stands['target']}` stands: "
        f"{_yn(not stands['problems'])}; F5 elements removed: {stands['f5_blocks_removed']}; "
        "second-hop targets the plan then adds: "
        + (", ".join(f"`{t}`" for t in stands["second_hop_targets_the_plan_adds"]) or "none")
        + ".",
        "- A veto message that names no article of a vetoed line stands as a record: "
        f"{_yn(not ctl['a_veto_message_that_names_no_article_stands']['problems'])}.",
        f"- Refusals planted: {ctl['n_refusals_planted']}; held: {ctl['n_refusals_held']}.",
        "",
    ]
    L += _table(
        ["planted", "expected refusal", "held"],
        [
            [f"`{name}`", f"`{row['expected']}`", _yn(row["held"])]
            for name, row in ctl["refused_by_the_reader"].items()
        ]
        + [
            [
                f"`{name}` (at ingest)",
                "refused, no file and no record left",
                _yn(row["refused"] and not row["files_left"] and row["records_left"] == 0),
            ]
            for name, row in ctl["refused_at_ingest"].items()
        ],
    )
    q = m["questions"]
    L += [
        "",
        "## 7. What each answer of the Portuguese sheet would lead to",
        "",
        f"Questions: {q['n_questions']}. Asked of anyone: {_yn(q['asked_of_anyone'])}. The "
        "column on the right is an engineer's mapping of an answer to a step of section 4. It "
        "is not a reading of the law, and an answer chooses nothing until the owner writes an "
        "entry.",
        "",
    ]
    rows = []
    for group in (
        [{"questions": q["general"]}],
        q["acts"],
        q["vetoed_lines"],
        q["delegated"][:1],
    ):
        for block in group:
            for item in block["questions"]:
                for n, follows in enumerate(item["follows"]):
                    rows.append([item["id"], f"({'abcdefgh'[n]})", follows])
    L += _table(["question", "answer", "what follows"], rows)
    L += [
        "",
        "The questions of every other line of section 3 have the same answers and the same "
        "mapping as those of the first.",
        "",
        "## 8. Known limits",
        "",
    ]
    L += [f"- {item}" for item in m["known_limits"]]
    return "\n".join(L) + "\n"


def _pt_question(item: dict[str, Any]) -> list[str]:
    L = [f"### {item['id']}", "", item["text"], ""]
    return L


def _pt_answers(item: dict[str, Any]) -> list[str]:
    L = [f"- ( ) ({'abcdefgh'[n]}) {a}" for n, a in enumerate(item["answers"])]
    L += ["- ( ) Outra resposta:", "", "Dispositivo ou fonte:", ""]
    return L


def render_pt(m: dict[str, Any]) -> str:
    q, tgt = m["questions"], m["targets"]
    L = [
        "# Perguntas ao revisor tributário sobre as fontes: atos não arquivados, mensagens de "
        "veto e remissões (achados L2, L3 e L4)",
        "",
        "Gerado por `scripts/legal_source_acquisition.py` (`make legal-source-acquisition`) a "
        "partir de",
        "`data/legal_archive/acquisition_plan.json`; não editar à mão. Registro:",
        f"`{m['decision']}`, `ISSUES.md` item {m['issue']}.",
        "",
        "Este documento não afirma o que a lei determina. As perguntas foram redigidas por um",
        "engenheiro e ainda não foram lidas por um profissional. Elas tratam de quais textos",
        "precisam ser lidos e de onde obtê-los; as perguntas de mérito estão em",
        "`docs/LEGAL_L234_PERGUNTAS_AO_REVISOR.md` e não são repetidas aqui.",
        "",
        "Os trechos citados são linhas das páginas do Planalto arquivadas no repositório, como lá",
        "estão; nenhum foi digitado. Os endereços indicados foram extraídos de links dessas mesmas",
        "páginas. Nenhum endereço foi acessado: não se afirma que a página indicada exista nem que",
        "contenha o ato. As perguntas não fazem parte do pacote de revisão cega",
        "(`data/manifests/review_pack/`), que não foi alterado, e nenhuma resposta está no "
        "repositório.",
        "",
        "Como responder: marque uma alternativa por pergunta, indique o dispositivo (ato, artigo,",
        "parágrafo, inciso) ou a fonte que sustenta a resposta e, se nenhuma alternativa servir,",
        "escreva a sua. Informe a data da resposta: várias perguntas dependem de atos que podem",
        "ser editados depois. Uma resposta não altera o benchmark por si: a decisão é do",
        "responsável pelo projeto, em registro datado.",
        "",
        "Data da resposta:",
        "",
        "## G. Perguntas gerais sobre as fontes",
        "",
    ]
    for item in q["general"]:
        L += _pt_question(item) + _pt_answers(item)
    L += ["## A. Atos citados nos trechos e não arquivados", ""]
    for block in q["acts"]:
        spec = tgt[block["target"]]
        L += [f"### {spec['act']}", ""]
        L += ["Linhas arquivadas que citam o ato:", ""]
        for row in spec["lines_that_name_it"]:
            L += [f"- `{row['from']}` ({row['about']})", f"  > {row['line']}"]
        L += [""]
        if spec["candidate_addresses"]:
            L += ["Endereço extraído das páginas arquivadas (não acessado):", ""]
            L += [f"- `{u}`" for u in spec["candidate_addresses"]]
        else:
            L += ["As páginas arquivadas não trazem link para esse ato."]
        L += [""]
        for item in block["questions"]:
            L += ["#" + _pt_question(item)[0]] + _pt_question(item)[1:] + _pt_answers(item)
    L += ["## V. Dispositivos vetados", ""]
    for block in q["vetoed_lines"]:
        spec, line = tgt[block["target"]], block["line"]
        L += [
            f"### `{line['from']}`, art. {line['article']} ({line['about']})",
            "",
            "Linha arquivada:",
            "",
            f"> {line['line']}",
            "",
        ]
        if spec["candidate_addresses"]:
            L += ["Mensagem de veto indicada no cabeçalho da página arquivada (não acessada):", ""]
            L += [f"- `{u}`" for u in spec["candidate_addresses"]]
            L += [""]
        for item in block["questions"]:
            L += ["#" + _pt_question(item)[0]] + _pt_question(item)[1:] + _pt_answers(item)
    L += ["## R. Linhas que remetem a matéria a outro ato", ""]
    for block in q["delegated"]:
        spec = tgt[block["target"]]
        L += [
            f"### `{spec['from']}` ({spec['about']})",
            "",
            "Linha arquivada:",
            "",
            f"> {spec['line']}",
            "",
        ]
        for item in block["questions"]:
            L += ["#" + _pt_question(item)[0]] + _pt_question(item)[1:] + _pt_answers(item)
    return "\n".join(L).rstrip("\n") + "\n"


def _serialized(obj: dict[str, Any]) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def check() -> list[str]:
    try:
        m = build()
    except Refused as exc:
        return [f"ledger refused: {exc}"]
    problems = [f"ledger: {p}" for p in m["ledger_problems"]]
    for path, want in ((PLAN, _serialized(m)), (DOC, render(m)), (DOC_PT, render_pt(m))):
        if not path.exists() or path.read_text("utf-8") != want:
            problems.append(f"{path.relative_to(ROOT)} is not what the tree produces")
    ctl = m["controls"]
    if ctl["n_refusals_held"] != ctl["n_refusals_planted"]:
        problems.append("a planted record was not refused")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p_in = sub.add_parser("ingest", help="record a page already on disk; no network")
    p_in.add_argument("target")
    p_in.add_argument("url")
    p_in.add_argument("file", type=Path)
    p_in.add_argument("--fetched-utc", required=True)
    p_in.add_argument("--decision")
    p_f = sub.add_parser("fetch", help="one request to planalto.gov.br, then ingest")
    p_f.add_argument("target")
    p_f.add_argument("url", nargs="?")
    p_f.add_argument("--decision")
    args = ap.parse_args()
    try:
        if args.cmd == "ingest":
            rec = ingest(
                ROOT,
                args.target,
                args.url,
                args.file.read_bytes(),
                fetched_utc=args.fetched_utc,
                decision=args.decision,
            )
            print(f"recorded {rec['path']}; run make legal-source-acquisition")
            return 0
        if args.cmd == "fetch":
            rec = fetch_and_ingest(ROOT, args.target, args.url, args.decision)
            print(f"recorded {rec['path']}; run make legal-source-acquisition")
            return 0
    except Refused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    if args.check:
        problems = check()
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
        if not problems:
            m = json.loads(PLAN.read_text("utf-8"))
            print(
                "legal-source-acquisition: current; "
                f"{m['counts']['records_in_the_ledger']} records in the ledger, "
                f"{m['counts']['addresses_requested']} addresses requested, nothing decided"
            )
        return 1 if problems else 0
    m = build()
    PLAN.write_text(_serialized(m), "utf-8")
    DOC.write_text(render(m), "utf-8")
    DOC_PT.write_text(render_pt(m), "utf-8")
    print(f"wrote {PLAN.relative_to(ROOT)}, {DOC.relative_to(ROOT)}, {DOC_PT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
