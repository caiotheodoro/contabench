#!/usr/bin/env python3
"""Reproducible hashes of the Planalto pages behind data/statutes/corpus.json.

`corpus.json` records the SHA-256 of each page as fetched. planalto.gov.br appends an F5 element
with a per-request token to every HTML page, so that hash cannot be reproduced by a later fetch
(`scripts/statute_text.py`). This script writes, beside the raw-fetch record, two hashes that
leave the token out, and it can fetch the pages again and compare.

    planalto_source_hashes.py --write      rebuild the manifest from data/statutes/raw
    planalto_source_hashes.py --check      manifest against corpus.json, and against the raw
                                           cache when the cache is there (no network)
    planalto_source_hashes.py --live       fetch every page again, compare, write the receipt
    planalto_source_hashes.py --table      print the table DATA_SOURCES.md carries

`--write` refuses a cached page whose raw SHA-256 is not the one in `corpus.json`: the manifest
describes the bytes whose raw hash is committed, not a later fetch. Nothing here is read by
`src/contabench`, so the engine fingerprint does not depend on these files.
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from statute_text import page_hashes  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "statutes" / "raw"
CORPUS = ROOT / "data" / "statutes" / "corpus.json"
MANIFEST = ROOT / "data" / "manifests" / "planalto_source_hashes.json"
RECEIPT = ROOT / "data" / "manifests" / "planalto_live_recheck.json"
HOST = "https://www.planalto.gov.br/"
# The last commit whose corpus.json holds the first fetch of these pages (2026-11-25). Some of
# those fetches were served without the F5 element, which the manifest shows by comparison.
EARLIER_COMMIT = "83c2998bb5b0baa26ef98a8671db6ac9a6386808"
USER_AGENT = "Mozilla/5.0 (research client)"  # the one scripts/build_statute_corpus.py sends

DEFINITIONS = {
    "raw": (
        "SHA-256 and size of the page as fetched, copied from data/statutes/corpus.json. Not "
        "reproducible: the page carries an F5 element with a per-request token."
    ),
    "token_stripped": (
        "SHA-256 and size of the same bytes after removing every "
        '<script id="f5_cspm">...</script> element and nothing else. Pins markup, struck-through '
        "wording and encoding; depends on no parser."
    ),
    "text_in_force": (
        "SHA-256, size and line count of the UTF-8 text scripts/statute_text.py::text_in_force "
        "returns: decoded as cp1252, script, style, head and struck-through elements dropped, "
        "whitespace collapsed, one paragraph per line. This is the text the corpus builder cuts "
        "every excerpt from. Depends on that module and on Python's html.parser."
    ),
    "f5": (
        "Number of F5 elements found in the fetch, their total size, and the length of the "
        "token. The token itself is not stored."
    ),
    "earlier_fetch": (
        "The raw-fetch record of the same key in data/statutes/corpus.json at `earlier_commit`, "
        "or null when the key was not a source then. `same_size_as_token_stripped` and "
        "`equals_token_stripped` compare it with this manifest's token_stripped row: both true "
        "means that fetch came without an F5 element and the page bytes have not changed since."
    ),
}


def planalto_html_sources(corpus_sources: dict) -> dict:
    """The corpus sources that are HTML pages on planalto.gov.br, in corpus order."""
    return {
        key: src
        for key, src in corpus_sources.items()
        if src["url"].startswith(HOST) and src["url"].lower().endswith((".htm", ".html"))
    }


def corpus_sources() -> dict:
    return planalto_html_sources(json.loads(CORPUS.read_text("utf-8"))["sources"])


def earlier_sources() -> dict:
    """`sources` of corpus.json at EARLIER_COMMIT (needs the git history)."""
    shown = subprocess.run(  # noqa: S603, S607 - fixed argv
        ["git", "-C", str(ROOT), "show", f"{EARLIER_COMMIT}:data/statutes/corpus.json"],
        check=True,
        capture_output=True,
    ).stdout
    return json.loads(shown.decode("utf-8"))["sources"]


def earlier_fetch(old: dict | None, hashes: dict) -> dict | None:
    if old is None:
        return None
    return {
        "sha256": old["sha256"],
        "bytes": old["bytes"],
        "fetched_on": old["fetched_on"],
        "same_size_as_token_stripped": old["bytes"] == hashes["token_stripped"]["bytes"],
        "equals_token_stripped": old["sha256"] == hashes["token_stripped"]["sha256"],
    }


def entry(src: dict, hashes: dict, old: dict | None) -> dict:
    """One manifest row: the committed raw-fetch record, then what was computed from the bytes."""
    return {
        "name": src["name"],
        "url": src["url"],
        "raw": {
            "sha256": src["sha256"],
            "bytes": src["bytes"],
            "fetched_on": src["fetched_on"],
            "reproducible": False,
        },
        "f5": hashes["f5"],
        "token_stripped": hashes["token_stripped"],
        "text_in_force": hashes["text_in_force"],
        "earlier_fetch": earlier_fetch(old, hashes),
    }


def build(raw_dir: Path) -> dict:
    sources = {}
    earlier = earlier_sources()
    for key, src in corpus_sources().items():
        path = raw_dir / f"{key}.htm"
        if not path.exists():
            raise SystemExit(f"{path}: not cached; the raw pages are not committed")
        hashes = page_hashes(path.read_bytes())
        if hashes["raw"] != {"sha256": src["sha256"], "bytes": src["bytes"]}:
            raise SystemExit(
                f"{key}: the cached page is not the fetch corpus.json records "
                f"({hashes['raw']['sha256'][:16]} against {src['sha256'][:16]}); "
                "run `--check` to compare a later fetch"
            )
        if hashes["f5"]["blocks"] != 1:
            raise SystemExit(f"{key}: expected one F5 element, found {hashes['f5']['blocks']}")
        sources[key] = entry(src, hashes, earlier.get(key))
    with_earlier = [row["earlier_fetch"] for row in sources.values() if row["earlier_fetch"]]
    return {
        "what": (
            "Hashes of the Planalto HTML pages data/statutes/corpus.json is built from. Written "
            "by scripts/planalto_source_hashes.py --write from the cached fetches whose raw "
            "SHA-256 corpus.json records."
        ),
        "definitions": DEFINITIONS,
        "n_sources": len(sources),
        "earlier_commit": EARLIER_COMMIT,
        "n_with_earlier_fetch": len(with_earlier),
        "n_earlier_fetch_equal_to_token_stripped": sum(
            e["equals_token_stripped"] for e in with_earlier
        ),
        "sources": sources,
    }


def table(manifest: dict) -> str:
    """The Markdown table DATA_SOURCES.md carries (tests/test_planalto_source_hashes.py)."""
    head = (
        "| Key | Act | Path under `planalto.gov.br/ccivil_03/` | Fetched | "
        "Raw SHA-256 (first 16, not reproducible) | Token-stripped SHA-256 (first 16) | "
        "Text-in-force SHA-256 (first 16) |\n|---|---|---|---|---|---|---|\n"
    )
    rows = [
        f"| `{key}` | {row['name']} | `{row['url'].split('/ccivil_03/')[1]}` | "
        f"{row['raw']['fetched_on']} | `{row['raw']['sha256'][:16]}` | "
        f"`{row['token_stripped']['sha256'][:16]}` | `{row['text_in_force']['sha256'][:16]}` |\n"
        for key, row in manifest["sources"].items()
    ]
    return head + "".join(rows)


def render(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def check(raw_dir: Path) -> list[str]:
    """Problems found offline. The raw cache is compared only when it exists."""
    problems = []
    manifest = json.loads(MANIFEST.read_text("utf-8"))
    corpus = corpus_sources()
    if list(manifest["sources"]) != list(corpus):
        problems.append(f"keys differ: manifest {list(manifest['sources'])}, corpus {list(corpus)}")
    if manifest["n_sources"] != len(manifest["sources"]):
        problems.append("n_sources is not the number of rows")
    for key, row in manifest["sources"].items():
        src = corpus.get(key)
        if src is None:
            continue
        committed = {k: src[k] for k in ("sha256", "bytes", "fetched_on")}
        if {k: row["raw"][k] for k in committed} != committed or row["url"] != src["url"]:
            problems.append(f"{key}: raw-fetch record differs from corpus.json")
        path = raw_dir / f"{key}.htm"
        if not path.exists():
            continue
        hashes = page_hashes(path.read_bytes())
        for field in ("token_stripped", "text_in_force"):
            if hashes[field] != row[field]:
                problems.append(f"{key}: {field} of the cached page differs from the manifest")
    return problems


def fetch(url: str) -> tuple[bytes, str]:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=180) as resp:  # noqa: S310 - fixed https URLs from corpus.json
        return resp.read(), resp.geturl()


def live(fetches: int) -> dict:
    """Fetch every page `fetches` times and compare each fetch with the manifest."""
    manifest = json.loads(MANIFEST.read_text("utf-8"))
    rows = {}
    for key, row in manifest["sources"].items():
        got = []
        for _ in range(fetches):
            raw, final_url = fetch(row["url"])
            hashes = page_hashes(raw)
            got.append(
                {
                    "final_url": final_url,
                    "raw_sha256": hashes["raw"]["sha256"],
                    "raw_bytes": hashes["raw"]["bytes"],
                    "f5_blocks": hashes["f5"]["blocks"],
                    "token_stripped_sha256": hashes["token_stripped"]["sha256"],
                    "text_in_force_sha256": hashes["text_in_force"]["sha256"],
                    "raw_equals_committed": hashes["raw"]["sha256"] == row["raw"]["sha256"],
                    "token_stripped_equals_manifest": hashes["token_stripped"]
                    == row["token_stripped"],
                    "text_in_force_equals_manifest": hashes["text_in_force"]
                    == row["text_in_force"],
                }
            )
        rows[key] = {
            "url": row["url"],
            "fetches": got,
            "distinct_raw_sha256": len({g["raw_sha256"] for g in got}),
            "distinct_token_stripped_sha256": len({g["token_stripped_sha256"] for g in got}),
            "distinct_text_in_force_sha256": len({g["text_in_force_sha256"] for g in got}),
        }

    def count(flag: str) -> int:
        return sum(all(g[flag] for g in r["fetches"]) for r in rows.values())

    return {
        "what": (
            "One run of scripts/planalto_source_hashes.py --live: every Planalto page fetched "
            "again and compared with data/manifests/planalto_source_hashes.json. A record of "
            "that day; a later run can differ because a compiled page changes when the law is "
            "amended."
        ),
        "checked_on": date.today().isoformat(),
        "python": platform.python_version(),
        "fetches_per_source": fetches,
        "n_sources": len(rows),
        "sources_where_every_fetch_has_the_committed_raw_sha256": count("raw_equals_committed"),
        "sources_where_every_fetch_has_the_manifest_token_stripped_sha256": count(
            "token_stripped_equals_manifest"
        ),
        "sources_where_every_fetch_has_the_manifest_text_in_force_sha256": count(
            "text_in_force_equals_manifest"
        ),
        "sources_whose_fetches_all_differ_in_raw_sha256": sum(
            r["distinct_raw_sha256"] == fetches for r in rows.values()
        ),
        "sources": rows,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="Rebuild the manifest from the cache.")
    mode.add_argument("--check", action="store_true", help="Offline comparison; exit 1 on a diff.")
    mode.add_argument("--live", action="store_true", help="Fetch again, compare, write a receipt.")
    mode.add_argument("--table", action="store_true", help="Print the DATA_SOURCES.md table.")
    ap.add_argument("--raw", type=Path, default=RAW, help="Directory of cached pages.")
    ap.add_argument("--fetches", type=int, default=2, help="Fetches per page with --live.")
    ap.add_argument("--receipt", type=Path, default=RECEIPT, help="Where --live writes.")
    args = ap.parse_args()

    if args.write:
        MANIFEST.write_text(render(build(args.raw)), encoding="utf-8")
        print(f"wrote {MANIFEST.relative_to(ROOT)}")
    elif args.table:
        print(table(json.loads(MANIFEST.read_text("utf-8"))), end="")
    elif args.check:
        problems = check(args.raw)
        cached = sum((args.raw / f"{k}.htm").exists() for k in corpus_sources())
        print(json.dumps({"cached_pages_compared": cached, "problems": problems}, indent=1))
        raise SystemExit(1 if problems else 0)
    else:
        if args.fetches < 2:
            raise SystemExit("--fetches must be at least 2: one fetch cannot show the token moves")
        report = live(args.fetches)
        args.receipt.write_text(render(report), encoding="utf-8")
        n = report["n_sources"]
        stable = report["sources_where_every_fetch_has_the_manifest_text_in_force_sha256"]
        print(json.dumps({k: v for k, v in report.items() if k != "sources"}, indent=1))
        raise SystemExit(0 if stable == n else 1)


if __name__ == "__main__":
    main()
