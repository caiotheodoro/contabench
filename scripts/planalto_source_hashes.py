#!/usr/bin/env python3
"""Reproducible hashes of the Planalto pages behind data/statutes/corpus.json and tipi_rates.json.

`corpus.json` records the SHA-256 of each page as fetched. planalto.gov.br appends an F5 element
with a per-request token to every HTML page, so that hash cannot be reproduced by a later fetch
(`scripts/statute_text.py`). This script writes, beside the raw-fetch record, two hashes that
leave the token out, and it can fetch the pages again and compare.

    planalto_source_hashes.py --write      rebuild the manifest from data/statutes/raw
    planalto_source_hashes.py --check      manifest against corpus.json, and against the raw
                                           cache when the cache is there (no network)
    planalto_source_hashes.py --live       fetch every page again, compare, write the receipt
                                           and append the run to the log; a run in which a
                                           fetch got no response is logged, exits 3 and leaves
                                           the receipt of the last complete run as it was
    planalto_source_hashes.py --retext-from-archive
                                           after a change to scripts/statute_text.py: compute
                                           `text_in_force` of every row again from the page in
                                           data/planalto_archive and change no other field; it
                                           refuses a page that is not the row's `token_stripped`
                                           bytes (no cache, no network)
    planalto_source_hashes.py --table      print the table DATA_SOURCES.md carries
    planalto_source_hashes.py --interpreters PY [PY ...]
                                           hash the cached pages of both sets under each
                                           interpreter given, compare, write the receipt

`--set tipi` turns the first four on the three Planalto pages `scripts/verify_ipi_tipi.py` reads
(`data/tipi/tipi_rates.json`, cached in `data/tipi/raw`); the default, `--set corpus`, is the
pages of `data/statutes/corpus.json`. Each set has its own manifest and its own live receipt.

`--write` refuses a cached page whose raw SHA-256 is not the one the committed file records
(`corpus.json`, or `tipi_rates.json`): the manifest describes the bytes whose raw hash is
committed, not a later fetch. Nothing here is read by `src/contabench`, and nothing here writes
a file it reads, so the engine fingerprint does not depend on these files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import platform
import subprocess
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from statute_text import page_hashes  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "statutes" / "raw"
CORPUS = ROOT / "data" / "statutes" / "corpus.json"
MANIFEST = ROOT / "data" / "manifests" / "planalto_source_hashes.json"
RECEIPT = ROOT / "data" / "manifests" / "planalto_live_recheck.json"
TIPI_RAW = ROOT / "data" / "tipi" / "raw"
TIPI_RATES = ROOT / "data" / "tipi" / "tipi_rates.json"
TIPI_MANIFEST = ROOT / "data" / "manifests" / "planalto_tipi_source_hashes.json"
TIPI_RECEIPT = ROOT / "data" / "manifests" / "planalto_tipi_live_recheck.json"
LIVE_LOG = ROOT / "data" / "manifests" / "planalto_live_log.json"
INTERPRETERS = ROOT / "data" / "manifests" / "planalto_text_hash_interpreters.json"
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

TIPI_DEFINITIONS = {
    "raw": (
        "SHA-256 and size of the page as fetched, copied from the `sources` block of "
        "data/tipi/tipi_rates.json. Not reproducible: the page carries an F5 element with a "
        "per-request token. That file records no fetch date, so none is given here."
    ),
    "cached_as": (
        "The file name scripts/verify_ipi_tipi.py caches the page under in data/tipi/raw: the "
        "last segment of the URL."
    ),
    "token_stripped": DEFINITIONS["token_stripped"],
    "text_in_force": (
        "SHA-256, size and line count of the UTF-8 text scripts/statute_text.py::text_in_force "
        "returns: decoded as cp1252, script, style, head and struck-through elements dropped, "
        "whitespace collapsed, one paragraph per line. scripts/verify_ipi_tipi.py reads the "
        "page through that function and takes every date, annex row and excerpt from this "
        "text. Depends on that module and on Python's html.parser."
    ),
    "f5": DEFINITIONS["f5"],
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


def retext_from_archive(manifest: dict, set_name: str) -> dict:
    """The manifest with `text_in_force` of each row computed again from its archived page.

    The archived page is the fetch without the F5 element. The element is a script after the
    document and gives no text, so the text of the archived page is the text of the fetch. The
    page is used only when its SHA-256 and size are the row's `token_stripped`; every other
    field of the manifest stays as it is.
    """
    rows = {}
    for key, row in manifest["sources"].items():
        name = f"{key}.htm" if set_name == "corpus" else row["cached_as"]
        path = ROOT / "data" / "planalto_archive" / set_name / f"{name}.xz"
        if not path.exists():
            raise SystemExit(f"{path.relative_to(ROOT)}: not archived")
        page = lzma.decompress(path.read_bytes(), format=lzma.FORMAT_XZ)
        if {"sha256": hashlib.sha256(page).hexdigest(), "bytes": len(page)} != row[
            "token_stripped"
        ]:
            raise SystemExit(f"{key}: the archived page is not the row's token_stripped bytes")
        hashes = page_hashes(page)
        if hashes["f5"]["blocks"]:
            raise SystemExit(f"{key}: the archived page carries an F5 element")
        rows[key] = {**row, "text_in_force": hashes["text_in_force"]}
    return {**manifest, "sources": rows}


def tipi_sources() -> dict:
    """The Planalto HTML pages in the `sources` block of tipi_rates.json, in file order."""
    return planalto_html_sources(json.loads(TIPI_RATES.read_text("utf-8"))["sources"])


def tipi_cache_name(url: str) -> str:
    """The name scripts/verify_ipi_tipi.py caches a page under: the last segment of its URL."""
    return url.rsplit("/", 1)[1]


def tipi_entry(src: dict, hashes: dict) -> dict:
    """One row of the TIPI manifest: the committed raw record, then what the bytes give."""
    return {
        "url": src["url"],
        "cached_as": tipi_cache_name(src["url"]),
        "raw": {"sha256": src["sha256"], "bytes": src["bytes"], "reproducible": False},
        "f5": hashes["f5"],
        "token_stripped": hashes["token_stripped"],
        "text_in_force": hashes["text_in_force"],
    }


def build_tipi(raw_dir: Path) -> dict:
    sources = {}
    for key, src in tipi_sources().items():
        path = raw_dir / tipi_cache_name(src["url"])
        if not path.exists():
            raise SystemExit(f"{path}: not cached; the raw pages are not committed")
        hashes = page_hashes(path.read_bytes())
        if hashes["raw"] != {"sha256": src["sha256"], "bytes": src["bytes"]}:
            raise SystemExit(
                f"{key}: the cached page is not the fetch tipi_rates.json records "
                f"({hashes['raw']['sha256'][:16]} against {src['sha256'][:16]}); "
                "run `--check --set tipi` to compare a later fetch"
            )
        if hashes["f5"]["blocks"] != 1:
            raise SystemExit(f"{key}: expected one F5 element, found {hashes['f5']['blocks']}")
        sources[key] = tipi_entry(src, hashes)
    return {
        "what": (
            "Hashes of the Planalto HTML pages scripts/verify_ipi_tipi.py reads to build "
            "data/tipi/tipi_rates.json. Written by scripts/planalto_source_hashes.py --write "
            "--set tipi from the cached fetches whose raw SHA-256 tipi_rates.json records. "
            "tipi_rates.json is not changed by it."
        ),
        "definitions": TIPI_DEFINITIONS,
        "n_sources": len(sources),
        "sources": sources,
    }


def tipi_table(manifest: dict) -> str:
    """The Markdown table of the TIPI pages DATA_SOURCES.md carries."""
    head = (
        "| Key in `tipi_rates.json` | Path under `planalto.gov.br/ccivil_03/` | "
        "Raw SHA-256 (first 16, not reproducible) | Token-stripped SHA-256 (first 16) | "
        "Text-in-force SHA-256 (first 16) |\n|---|---|---|---|---|\n"
    )
    rows = [
        f"| `{key}` | `{row['url'].split('/ccivil_03/')[1]}` | `{row['raw']['sha256'][:16]}` | "
        f"`{row['token_stripped']['sha256'][:16]}` | `{row['text_in_force']['sha256'][:16]}` |\n"
        for key, row in manifest["sources"].items()
    ]
    return head + "".join(rows)


def check_tipi(raw_dir: Path) -> list[str]:
    """Problems found offline in the TIPI manifest. The cache is compared only when it exists."""
    problems = []
    manifest = json.loads(TIPI_MANIFEST.read_text("utf-8"))
    committed = tipi_sources()
    if list(manifest["sources"]) != list(committed):
        problems.append(
            f"keys differ: manifest {list(manifest['sources'])}, tipi_rates {list(committed)}"
        )
    if manifest["n_sources"] != len(manifest["sources"]):
        problems.append("n_sources is not the number of rows")
    for key, row in manifest["sources"].items():
        src = committed.get(key)
        if src is None:
            continue
        record = {"sha256": src["sha256"], "bytes": src["bytes"]}
        if {k: row["raw"][k] for k in record} != record or row["url"] != src["url"]:
            problems.append(f"{key}: raw-fetch record differs from tipi_rates.json")
        path = raw_dir / row["cached_as"]
        if not path.exists():
            continue
        hashes = page_hashes(path.read_bytes())
        for field in ("token_stripped", "text_in_force"):
            if hashes[field] != row[field]:
                problems.append(f"{key}: {field} of the cached page differs from the manifest")
    return problems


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


CACHE_EVIDENCE = {
    "none": (
        "no cached page was compared: the manifest was held to the committed files only, and "
        "this run says nothing about a fetched page"
    ),
    "partial": "some pages were compared with the raw cache and the others with nothing fetched",
    "all": "every page of the manifest was compared with the raw cache on this machine",
}


def check_report(set_name: str, n_pages: int, cached: int, problems: list[str]) -> dict:
    """What `--check` prints: how many cached pages it read, and in words what that covers."""
    kind = "none" if cached == 0 else ("all" if cached >= n_pages else "partial")
    return {
        "set": set_name,
        "pages_in_the_manifest": n_pages,
        "cached_pages_compared": cached,
        "cache_evidence": kind,
        "what_that_covers": CACHE_EVIDENCE[kind],
        "problems": problems,
    }


def fetch(url: str, timeout: float = 60.0) -> dict:
    """One request. What comes back is the body, the final URL, the status and Last-Modified.

    No other header is read: the response sets cookies, and a cookie is not evidence of a page.
    """
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https URLs from a manifest
        return {
            "raw": resp.read(),
            "final_url": resp.geturl(),
            "http_status": resp.status,
            "last_modified": resp.headers.get("Last-Modified"),
        }


def failure(exc: BaseException) -> dict:
    """What a failed request leaves: the kind of error, its status if it had one, its message.

    The message is the exception's own text cut to one line; no response body or header is kept.
    """
    reason = getattr(exc, "reason", None)
    text = str(reason if reason is not None else exc).splitlines()[0:1]
    return {
        "error_type": type(exc).__name__,
        "http_status": getattr(exc, "code", None),
        "error": (text[0] if text else "")[:200],
    }


def fetch_with_retries(
    url: str, attempts: int, pause: float, timeout: float, fetcher=None, sleep=time.sleep
) -> tuple[dict | None, list[dict]]:
    """The first response of up to `attempts` requests, and the failure of each one before it."""
    failed = []
    for n in range(attempts):
        try:
            return (fetcher or fetch)(url, timeout), failed
        except Exception as exc:  # noqa: BLE001 - every failure is recorded, none is hidden
            failed.append(failure(exc))
            if n + 1 < attempts:
                sleep(pause)
    return None, failed


def live(
    fetches: int,
    manifest_path: Path = MANIFEST,
    *,
    attempts: int = 3,
    pause: float = 5.0,
    timeout: float = 60.0,
    fetcher=None,
    sleep=time.sleep,
) -> dict:
    """Fetch every page `fetches` times and compare each fetch with the manifest.

    A fetch that gets no response after `attempts` requests is a row with `fetched: false` and
    the failures, and no hash: a page that was not read has none. Such a run is `complete:
    false`; `main` does not let it replace the receipt of a complete run and appends it to the
    log, so a day the site did not answer is kept as that and nothing else.
    """
    manifest = json.loads(manifest_path.read_text("utf-8"))
    started = utc_now()
    rows = {}
    for key, row in manifest["sources"].items():
        got = []
        for _ in range(fetches):
            page, failed = fetch_with_retries(row["url"], attempts, pause, timeout, fetcher, sleep)
            if page is None:
                got.append({"fetched": False, "failed_attempts": failed})
                continue
            hashes = page_hashes(page["raw"])
            got.append(
                {
                    "fetched": True,
                    "failed_attempts": failed,
                    "final_url": page["final_url"],
                    "http_status": page["http_status"],
                    "last_modified": page["last_modified"],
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
        done = [g for g in got if g["fetched"]]
        rows[key] = {
            "url": row["url"],
            "fetches": got,
            "fetches_completed": len(done),
            "distinct_raw_sha256": len({g["raw_sha256"] for g in done}),
            "distinct_token_stripped_sha256": len({g["token_stripped_sha256"] for g in done}),
            "distinct_text_in_force_sha256": len({g["text_in_force_sha256"] for g in done}),
        }

    def count(flag: str) -> int:
        """Sources where every fetch came back and has the flag. A failed fetch has no flag."""
        return sum(all(g.get(flag, False) for g in r["fetches"]) for r in rows.values())

    live_flag = "" if manifest_path == MANIFEST else " --set tipi"
    completed = sum(r["fetches_completed"] for r in rows.values())

    return {
        "what": (
            f"One run of scripts/planalto_source_hashes.py --live{live_flag}: every Planalto "
            "page fetched "
            f"again and compared with {manifest_path.relative_to(ROOT).as_posix()}. A record of "
            "that day; a later run can differ because a compiled page changes when the law is "
            "amended. A fetch that got no response is a row with `fetched: false` and no hash."
        ),
        "checked_on": started[:10],
        "started_utc": started,
        "finished_utc": utc_now(),
        "python": platform.python_version(),
        "user_agent": USER_AGENT,
        "fetches_per_source": fetches,
        "attempts_per_fetch": attempts,
        "timeout_seconds": timeout,
        "n_sources": len(rows),
        "fetches_completed": completed,
        "fetches_failed": len(rows) * fetches - completed,
        "requests_failed": sum(
            len(g["failed_attempts"]) for r in rows.values() for g in r["fetches"]
        ),
        "sources_with_a_failed_fetch": sum(r["fetches_completed"] < fetches for r in rows.values()),
        "complete": completed == len(rows) * fetches,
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
        "sources_with_a_completed_fetch_that_differs_in_text_in_force": sum(
            any(g["fetched"] and not g["text_in_force_equals_manifest"] for g in r["fetches"])
            for r in rows.values()
        ),
        "sources": rows,
    }


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


LOG_WHAT = (
    "Every run of scripts/planalto_source_hashes.py --live since this log began, appended by "
    "the script and never edited: when it ran, which set, how many fetches came back, how many "
    "requests failed and with what error, and how many pages had the manifest's hashes. A run "
    "in which a fetch got no response is recorded here and does not replace the receipt of a "
    "complete run. A run made before the log began, or by another tool, is not in it."
)


def log_row(report: dict, set_name: str, receipt_written: bool) -> dict:
    """One line of the log: the counts of a run, and every failed request by page."""
    keep = (
        "started_utc",
        "finished_utc",
        "python",
        "fetches_per_source",
        "attempts_per_fetch",
        "timeout_seconds",
        "n_sources",
        "fetches_completed",
        "fetches_failed",
        "requests_failed",
        "sources_with_a_failed_fetch",
        "complete",
        "sources_where_every_fetch_has_the_committed_raw_sha256",
        "sources_where_every_fetch_has_the_manifest_token_stripped_sha256",
        "sources_where_every_fetch_has_the_manifest_text_in_force_sha256",
        "sources_with_a_completed_fetch_that_differs_in_text_in_force",
    )
    failed = {
        key: [f for g in row["fetches"] for f in g["failed_attempts"]]
        for key, row in report["sources"].items()
    }
    return {
        "set": set_name,
        **{k: report[k] for k in keep},
        "receipt_written": receipt_written,
        "failed_requests": {k: v for k, v in failed.items() if v},
    }


def append_log(path: Path, row: dict) -> dict:
    log = json.loads(path.read_text("utf-8")) if path.exists() else {"what": LOG_WHAT, "runs": []}
    log["runs"].append(row)
    log["n_runs"] = len(log["runs"])
    log["n_runs_incomplete"] = sum(not r["complete"] for r in log["runs"])
    path.write_text(render(log), encoding="utf-8")
    return log


_PROBE = (
    "import json, platform, sys\n"
    "from pathlib import Path\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "from statute_text import page_hashes\n"
    "out = {}\n"
    "for item in sys.argv[2:]:\n"
    "    label, path = item.split('=', 1)\n"
    "    h = page_hashes(Path(path).read_bytes())\n"
    "    out[label] = {k: h[k] for k in ('token_stripped', 'text_in_force')}\n"
    "print(json.dumps({'implementation': platform.python_implementation(),\n"
    "                  'version': platform.python_version(), 'hashes': out}))\n"
)


def cached_pages(corpus_raw: Path, tipi_raw: Path) -> dict[str, tuple[Path, dict]]:
    """`set/key` -> (cached file, manifest row) for every page of both manifests."""
    pages = {}
    for key, row in json.loads(MANIFEST.read_text("utf-8"))["sources"].items():
        pages[f"corpus/{key}"] = (corpus_raw / f"{key}.htm", row)
    for key, row in json.loads(TIPI_MANIFEST.read_text("utf-8"))["sources"].items():
        pages[f"tipi/{key}"] = (tipi_raw / row["cached_as"], row)
    return pages


def interpreters(executables: list[str], corpus_raw: Path, tipi_raw: Path) -> dict:
    """Hash every cached page under each interpreter and compare with the two manifests.

    Each interpreter runs `scripts/statute_text.py` in its own process. The path of an
    executable is not recorded, only the version it reports.
    """
    pages = cached_pages(corpus_raw, tipi_raw)
    missing = [label for label, (path, _) in pages.items() if not path.exists()]
    if missing:
        raise SystemExit(f"not cached: {missing}; the raw pages are not committed")
    argv_pages = [f"{label}={path}" for label, (path, _) in pages.items()]
    runs = []
    for exe in executables:
        done = subprocess.run(  # noqa: S603 - executables named on the command line
            [exe, "-c", _PROBE, str(Path(__file__).resolve().parent), *argv_pages],
            check=True,
            capture_output=True,
        )
        got = json.loads(done.stdout.decode("utf-8"))
        differ = {
            field: [
                label
                for label, (_, row) in pages.items()
                if got["hashes"][label][field] != row[field]
            ]
            for field in ("token_stripped", "text_in_force")
        }
        runs.append(
            {
                "implementation": got["implementation"],
                "version": got["version"],
                "pages_hashed": len(got["hashes"]),
                "text_in_force_differs_from_manifest": differ["text_in_force"],
                "token_stripped_differs_from_manifest": differ["token_stripped"],
            }
        )
    runs.sort(key=lambda r: [int(p) if p.isdigit() else p for p in r["version"].split(".")])
    return {
        "what": (
            "One run of scripts/planalto_source_hashes.py --interpreters: the cached fetch of "
            "every page of data/manifests/planalto_source_hashes.json and "
            "data/manifests/planalto_tipi_source_hashes.json hashed by scripts/statute_text.py "
            "under each interpreter listed, each in its own process, and compared with the "
            "manifests. It covers the interpreters and the operating system of one machine "
            "and no others. The cached pages are not committed."
        ),
        "checked_on": date.today().isoformat(),
        "platform": platform.system(),
        "machine": platform.machine(),
        "pages": list(pages),
        "n_pages": len(pages),
        "n_interpreters": len(runs),
        "n_distinct_versions": len({(r["implementation"], r["version"]) for r in runs}),
        "interpreters_where_every_text_in_force_hash_is_the_manifest": sum(
            not r["text_in_force_differs_from_manifest"] for r in runs
        ),
        "interpreters_where_every_token_stripped_hash_is_the_manifest": sum(
            not r["token_stripped_differs_from_manifest"] for r in runs
        ),
        "interpreters": runs,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="Rebuild the manifest from the cache.")
    mode.add_argument("--check", action="store_true", help="Offline comparison; exit 1 on a diff.")
    mode.add_argument("--live", action="store_true", help="Fetch again, compare, write a receipt.")
    mode.add_argument("--table", action="store_true", help="Print the DATA_SOURCES.md table.")
    mode.add_argument(
        "--retext-from-archive",
        action="store_true",
        help="Recompute text_in_force of every row from data/planalto_archive; nothing else.",
    )
    mode.add_argument(
        "--interpreters",
        nargs="+",
        metavar="PYTHON",
        help="Hash the cached pages of both sets under each interpreter; write a receipt.",
    )
    ap.add_argument(
        "--set",
        choices=("corpus", "tipi"),
        default="corpus",
        help="corpus: the pages of corpus.json. tipi: the pages scripts/verify_ipi_tipi.py reads.",
    )
    ap.add_argument("--raw", type=Path, help="Directory of cached pages (default: by --set).")
    ap.add_argument(
        "--require-cache",
        action="store_true",
        help="With --check: exit 4 unless every page of the manifest is in the raw cache.",
    )
    ap.add_argument("--fetches", type=int, default=2, help="Fetches per page with --live.")
    ap.add_argument("--receipt", type=Path, help="Where --live writes (default: by --set).")
    ap.add_argument("--log", type=Path, help="The log --live appends to (default: the committed).")
    ap.add_argument("--attempts", type=int, default=3, help="Requests per fetch with --live.")
    ap.add_argument("--pause", type=float, default=5.0, help="Seconds between failed requests.")
    ap.add_argument("--timeout", type=float, default=60.0, help="Seconds a request may take.")
    args = ap.parse_args()
    tipi = args.set == "tipi"
    raw_dir = args.raw or (TIPI_RAW if tipi else RAW)
    manifest_path = TIPI_MANIFEST if tipi else MANIFEST

    if args.interpreters:
        report = interpreters(args.interpreters, RAW, TIPI_RAW)
        INTERPRETERS.write_text(render(report), encoding="utf-8")
        print(json.dumps({k: v for k, v in report.items() if k != "pages"}, indent=1))
        agree = report["interpreters_where_every_text_in_force_hash_is_the_manifest"]
        raise SystemExit(0 if agree == report["n_interpreters"] else 1)
    if args.write:
        built = build_tipi(raw_dir) if tipi else build(raw_dir)
        manifest_path.write_text(render(built), encoding="utf-8")
        print(f"wrote {manifest_path.relative_to(ROOT)}")
    elif args.retext_from_archive:
        before = json.loads(manifest_path.read_text("utf-8"))
        after = retext_from_archive(before, args.set)
        manifest_path.write_text(render(after), encoding="utf-8")
        moved = [k for k in after["sources"] if after["sources"][k] != before["sources"][k]]
        print(json.dumps({"set": args.set, "rows": len(after["sources"]), "moved": moved}))
    elif args.table:
        manifest = json.loads(manifest_path.read_text("utf-8"))
        print(tipi_table(manifest) if tipi else table(manifest), end="")
    elif args.check:
        if tipi:
            problems = check_tipi(raw_dir)
            names = [tipi_cache_name(src["url"]) for src in tipi_sources().values()]
        else:
            problems = check(raw_dir)
            names = [f"{k}.htm" for k in corpus_sources()]
        cached = sum((raw_dir / name).exists() for name in names)
        print(json.dumps(check_report(args.set, len(names), cached, problems), indent=1))
        if problems:
            raise SystemExit(1)
        # Without the cache the comparison is of committed files with each other. A caller that
        # needs the pages compared says so and is refused when they are not all there (D153).
        if args.require_cache and cached < len(names):
            print(
                f"REFUSED: --require-cache and {cached} of {len(names)} pages are in "
                f"{raw_dir}; no fetched page was compared with the manifest",
                file=sys.stderr,
            )
            raise SystemExit(4)
        raise SystemExit(0)
    else:
        if args.fetches < 2:
            raise SystemExit("--fetches must be at least 2: one fetch cannot show the token moves")
        if args.attempts < 1:
            raise SystemExit("--attempts must be at least 1")
        report = live(
            args.fetches,
            manifest_path,
            attempts=args.attempts,
            pause=args.pause,
            timeout=args.timeout,
        )
        receipt = args.receipt or (TIPI_RECEIPT if tipi else RECEIPT)
        # A run that could not read a page says nothing about that page; it goes to the log
        # and the receipt of the last complete run stays.
        if report["complete"]:
            receipt.write_text(render(report), encoding="utf-8")
        append_log(args.log or LIVE_LOG, log_row(report, args.set, report["complete"]))
        n = report["n_sources"]
        stable = report["sources_where_every_fetch_has_the_manifest_text_in_force_sha256"]
        print(json.dumps({k: v for k, v in report.items() if k != "sources"}, indent=1))
        if report["sources_with_a_completed_fetch_that_differs_in_text_in_force"]:
            raise SystemExit(1)
        if not report["complete"]:
            print("incomplete: the receipt was not written; the run is in the log", file=sys.stderr)
            raise SystemExit(3)
        raise SystemExit(0 if stable == n else 1)


if __name__ == "__main__":
    main()
