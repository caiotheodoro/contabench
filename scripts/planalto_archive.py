#!/usr/bin/env python3
"""The Planalto pages as committed bytes: token-stripped, compressed, held to the manifests.

`data/statutes/raw` and `data/tipi/raw` are not committed, so a clean checkout had no page to
compare a hash with (ISSUES.md 24). This script keeps, for every page of
data/manifests/planalto_source_hashes.json and data/manifests/planalto_tipi_source_hashes.json,
the bytes of the fetch without the F5 element: the bytes whose SHA-256 the manifest records as
`token_stripped`. The element holds a token that is new on every request; it is removed whole
and is in no archived file. Nothing else is touched, so the archive holds the markup, the
struck-through wording and the encoding exactly as served.

    planalto_archive.py --write            build the archive from the two raw caches
    planalto_archive.py --check            archive against its index and both manifests, then
                                           rebuild from the archived pages what the builders
                                           took from them, and compare (no network, no cache)
    planalto_archive.py --extract DIR      write the archived pages under DIR/corpus and
                                           DIR/tipi with the names the builders cache them by

`--write` takes a cached page only when its token-stripped hash is the manifest's, and says in
the index whether the cached bytes were the fetch whose raw hash is committed or a later one.
The compressed files are not rebuilt by `--check`: xz output can differ between liblzma
versions. What is pinned is the SHA-256 of each committed file and of what it decompresses to.

An archived page is not the raw fetch and cannot have its raw SHA-256: the token is gone.
Nothing here is read by `src/contabench`.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import lzma
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from statute_text import page_hashes, strip_f5, text_in_force  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data" / "planalto_archive"
INDEX = ROOT / "data" / "manifests" / "planalto_archive.json"
CORPUS = ROOT / "data" / "statutes" / "corpus.json"
TIPI_RATES = ROOT / "data" / "tipi" / "tipi_rates.json"
MANIFESTS = {
    "corpus": ROOT / "data" / "manifests" / "planalto_source_hashes.json",
    "tipi": ROOT / "data" / "manifests" / "planalto_tipi_source_hashes.json",
}
RAW = {"corpus": ROOT / "data" / "statutes" / "raw", "tipi": ROOT / "data" / "tipi" / "raw"}
# Any trace of the element or of a token of its alphabet and shape.
_F5_TRACE = re.compile(rb"f5_cspm|f5_p:")

DEFINITIONS = {
    "path": "The committed file, relative to the repository root: the page compressed as xz.",
    "xz": (
        "SHA-256 and size of the committed file. Pins the file; not rebuilt, because xz output "
        "is not promised to be the same under every liblzma."
    ),
    "page": (
        "SHA-256 and size of what the file decompresses to. Equal to the `token_stripped` row "
        "of the page in its manifest: the fetch without the F5 element and nothing else."
    ),
    "cached_bytes_were": (
        "`recorded_fetch` when the cached page the archive was written from had the raw "
        "SHA-256 that corpus.json or tipi_rates.json records; `later_fetch` when it was "
        "another fetch with the same token-stripped hash."
    ),
    "f5_blocks_removed": "Number of F5 elements removed from the cached page.",
}


def cache_name(set_name: str, key: str, row: dict) -> str:
    """The file name the builders cache a page under."""
    return f"{key}.htm" if set_name == "corpus" else row["cached_as"]


def manifest_pages() -> dict[str, tuple[str, str, dict]]:
    """`set/key` -> (set, key, manifest row) for every page of both manifests, in their order."""
    pages = {}
    for set_name, path in MANIFESTS.items():
        for key, row in json.loads(path.read_text("utf-8"))["sources"].items():
            pages[f"{set_name}/{key}"] = (set_name, key, row)
    return pages


def archive_path(set_name: str, key: str, row: dict) -> Path:
    return ARCHIVE / set_name / (cache_name(set_name, key, row) + ".xz")


def digest(data: bytes) -> dict:
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def render(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def build(raw_dirs: dict[str, Path]) -> tuple[dict, dict[Path, bytes]]:
    """The index and the files to write. Refuses a page the manifest does not describe."""
    rows, files = {}, {}
    for label, (set_name, key, row) in manifest_pages().items():
        cached = raw_dirs[set_name] / cache_name(set_name, key, row)
        if not cached.exists():
            raise SystemExit(f"{cached}: not cached; the archive is written from the raw cache")
        raw = cached.read_bytes()
        stripped, blocks = strip_f5(raw)
        if digest(stripped) != row["token_stripped"]:
            raise SystemExit(
                f"{label}: the cached page is not the page its manifest pins "
                f"({digest(stripped)['sha256'][:16]} against "
                f"{row['token_stripped']['sha256'][:16]}); nothing was written"
            )
        if _F5_TRACE.search(stripped):
            raise SystemExit(f"{label}: an F5 trace is left after stripping; nothing was written")
        packed = lzma.compress(stripped, format=lzma.FORMAT_XZ, preset=9 | lzma.PRESET_EXTREME)
        path = archive_path(set_name, key, row)
        files[path] = packed
        rows[label] = {
            "url": row["url"],
            "path": path.relative_to(ROOT).as_posix(),
            "xz": digest(packed),
            "page": digest(stripped),
            "cached_bytes_were": (
                "recorded_fetch"
                if hashlib.sha256(raw).hexdigest() == row["raw"]["sha256"]
                else "later_fetch"
            ),
            "f5_blocks_removed": len(blocks),
        }
    index = {
        "what": (
            "Index of data/planalto_archive: every Planalto HTML page of "
            "data/manifests/planalto_source_hashes.json and "
            "data/manifests/planalto_tipi_source_hashes.json, as fetched but without the F5 "
            "element and its per-request token, compressed as xz. Written by "
            "scripts/planalto_archive.py --write. An archived page is the bytes its manifest "
            "pins as `token_stripped`; it is not the raw fetch and does not have its raw "
            "SHA-256."
        ),
        "definitions": DEFINITIONS,
        "n_pages": len(rows),
        "n_pages_written_from_the_recorded_fetch": sum(
            r["cached_bytes_were"] == "recorded_fetch" for r in rows.values()
        ),
        "page_bytes": sum(r["page"]["bytes"] for r in rows.values()),
        "xz_bytes": sum(r["xz"]["bytes"] for r in rows.values()),
        "pages": rows,
    }
    return index, files


def read_archive() -> tuple[dict[str, bytes], list[str]]:
    """Every archived page that its index and manifest agree on, and what is wrong with the rest."""
    problems: list[str] = []
    if not INDEX.exists():
        return {}, [f"{INDEX.relative_to(ROOT)}: missing"]
    index = json.loads(INDEX.read_text("utf-8"))
    pages = manifest_pages()
    if list(index["pages"]) != list(pages):
        problems.append(f"pages differ: index {list(index['pages'])}, manifests {list(pages)}")
    if index["n_pages"] != len(index["pages"]):
        problems.append("n_pages is not the number of rows")
    listed = {ROOT / row["path"] for row in index["pages"].values()}
    on_disk = {p for p in ARCHIVE.rglob("*") if p.is_file()} if ARCHIVE.exists() else set()
    for stray in sorted(on_disk - listed):
        problems.append(f"{stray.relative_to(ROOT)}: in the archive and not in the index")
    good = {}
    for label, entry in index["pages"].items():
        if label not in pages:
            continue
        set_name, key, row = pages[label]
        path = ROOT / entry["path"]
        if path != archive_path(set_name, key, row):
            problems.append(f"{label}: path is not the one the script writes")
            continue
        if not path.exists():
            problems.append(f"{label}: {entry['path']} is missing")
            continue
        packed = path.read_bytes()
        if digest(packed) != entry["xz"]:
            problems.append(f"{label}: the committed file is not the one the index records")
            continue
        try:
            page = lzma.decompress(packed, format=lzma.FORMAT_XZ)
        except lzma.LZMAError as exc:
            problems.append(f"{label}: does not decompress ({exc})")
            continue
        before = len(problems)
        if digest(page) != entry["page"]:
            problems.append(f"{label}: decompressed bytes differ from the index")
        if entry["url"] != row["url"]:
            problems.append(f"{label}: url differs from the manifest")
        hashes = page_hashes(page)
        # The file's own bytes, not what stripping them again would give.
        if digest(page) != row["token_stripped"]:
            problems.append(f"{label}: token_stripped differs from the manifest")
        if hashes["text_in_force"] != row["text_in_force"]:
            problems.append(f"{label}: text_in_force differs from the manifest")
        if hashes["f5"]["blocks"] or _F5_TRACE.search(page):
            problems.append(f"{label}: the archived page carries an F5 element or token")
        if len(problems) == before:
            good[label] = page
    return good, problems


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _document_text(page: bytes) -> str:
    """The text `build_statute_corpus.fetch_document` hands on for an `htm` document."""
    text = text_in_force(page)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.replace("\x0c", "\n").split("\n")]
    return "\n".join(ln for ln in lines if ln)


def derive_corpus(pages: dict[str, bytes]) -> tuple[dict, list[str]]:
    """Cut every excerpt of corpus.json that comes from a Planalto page again and compare.

    The cut is `build_statute_corpus.excerpt` (and `document_excerpt` for the one Planalto page
    among the documents), on the archived bytes. Excerpts from PDF, Word and SIJUT sources are
    counted and not rebuilt: those sources are not archived.
    """
    builder = _load("build_statute_corpus")
    corpus = json.loads(CORPUS.read_text("utf-8"))
    texts = {
        key: text_in_force(pages[f"corpus/{key}"])
        for key in builder.SOURCES
        if f"corpus/{key}" in pages
    }
    problems: list[str] = []
    counts = {
        "excerpts_in_corpus": sum(
            len(v) for block in ("excerpts", "family_extras") for v in corpus[block].values()
        ),
        "excerpts_rebuilt_and_equal": 0,
        "excerpts_differing": 0,
        "excerpts_not_rebuilt": 0,
    }

    def compare(where: str, built: dict, committed: dict) -> None:
        if built == committed:
            counts["excerpts_rebuilt_and_equal"] += 1
        else:
            counts["excerpts_differing"] += 1
            problems.append(f"{where}: the excerpt cut from the archived page is not corpus.json's")

    def statute(where: str, loc: tuple, committed: dict) -> None:
        if loc[0] not in texts:
            counts["excerpts_not_rebuilt"] += 1
            problems.append(f"{where}: {loc[0]} is not in the archive")
            return
        try:
            compare(where, builder.excerpt(texts, *loc), committed)
        except (KeyError, ValueError, StopIteration) as exc:
            counts["excerpts_differing"] += 1
            problems.append(f"{where}: cannot be cut from the archived page ({exc})")

    for rule, committed in corpus["excerpts"].items():
        locs = builder.LOCATORS.get(rule, [])
        docs = builder.DOC_LOCATORS.get(rule, [])
        rebuilt = len(locs) + len(docs)
        if rule in builder.LOCATORS or rule in builder.DOC_LOCATORS:
            if rebuilt != len(committed):
                problems.append(f"{rule}: {len(committed)} excerpts, {rebuilt} locators")
                continue
        else:
            counts["excerpts_not_rebuilt"] += len(committed)
            continue
        for i, loc in enumerate(locs):
            statute(f"{rule}[{i}]", loc, committed[i])
        for j, (key, *rest) in enumerate(docs):
            i = len(locs) + j
            if builder.DOCUMENTS[key][2] != "htm" or f"corpus/{key}" not in pages:
                counts["excerpts_not_rebuilt"] += 1
                continue
            try:
                text = _document_text(pages[f"corpus/{key}"])
                compare(f"{rule}[{i}]", builder.document_excerpt(text, key, *rest), committed[i])
            except (KeyError, ValueError) as exc:
                counts["excerpts_differing"] += 1
                problems.append(f"{rule}[{i}]: cannot be cut from the archived page ({exc})")
    for fam, committed in corpus["family_extras"].items():
        locs = builder.FAMILY_EXTRAS.get(fam, [])
        if len(locs) != len(committed):
            problems.append(f"family_extras {fam}: {len(committed)} excerpts, {len(locs)} locators")
            continue
        for i, loc in enumerate(locs):
            statute(f"family_extras {fam}[{i}]", loc, committed[i])
    return counts, problems


def derive_tipi(pages: dict[str, bytes]) -> tuple[dict, list[str]]:
    """Read again what `scripts/verify_ipi_tipi.py` wrote into tipi_rates.json from each page.

    Every field of the three `sources` rows other than the raw-fetch record. The rates of
    `codes` also depend on the TIPI spreadsheet, which is not a Planalto page and is not
    archived; they are not rebuilt here.
    """
    try:
        tipi = _load("verify_ipi_tipi")
    except ImportError as exc:
        return {"tipi_fields_rebuilt_and_equal": 0, "tipi_fields_differing": 0}, [
            f"verify_ipi_tipi cannot be imported ({exc}); run with PYTHONPATH=src"
        ]
    committed = json.loads(TIPI_RATES.read_text("utf-8"))["sources"]
    problems: list[str] = []
    counts = {"tipi_fields_rebuilt_and_equal": 0, "tipi_fields_differing": 0}
    readers = {
        "decreto_12549_2025": lambda text: _d12549_fields(tipi, text),
        "decreto_12665_2025": lambda text: {
            "published_dou": tipi.dou_date(text).isoformat(),
            "benchmark_codes_mentioned": sorted(
                n for n in tipi.NCM_CLIFF_TABLE if tipi.dotted(n) in text
            ),
        },
        "lei_12546_2011": lambda text: {
            f"art_{n}": tipi.article_text(text, n) for n in ("14", "15", "17")
        },
    }
    for key, read in readers.items():
        if f"tipi/{key}" not in pages:
            problems.append(f"tipi {key}: not in the archive")
            continue
        try:
            built = read(text_in_force(pages[f"tipi/{key}"]))
        except (KeyError, ValueError, StopIteration) as exc:
            problems.append(f"tipi {key}: cannot be read from the archived page ({exc})")
            continue
        want = {k: v for k, v in committed[key].items() if k not in ("url", "sha256", "bytes")}
        if set(built) != set(want):
            problems.append(f"tipi {key}: fields {sorted(want)} committed, {sorted(built)} read")
        for field in sorted(set(built) & set(want)):
            if built[field] == want[field]:
                counts["tipi_fields_rebuilt_and_equal"] += 1
            else:
                counts["tipi_fields_differing"] += 1
                problems.append(f"tipi {key}.{field}: the archived page reads differently")
    return counts, problems


def _d12549_fields(tipi, text: str) -> dict:
    got = tipi.decree_12549(text)
    return {
        **{k: v for k, v in got.items() if k not in ("annex_i", "nc_87_13_codes")},
        "annex_i_benchmark_rows": {
            k: v
            for k, v in got["annex_i"].items()
            if k[:10].replace(".", "") in tipi.NCM_CLIFF_TABLE
        },
        "nc_87_13_benchmark_codes": [
            c for c in got["nc_87_13_codes"] if c.replace(".", "") in tipi.NCM_CLIFF_TABLE
        ],
    }


def check() -> dict:
    pages, problems = read_archive()
    corpus_counts, corpus_problems = derive_corpus(pages)
    tipi_counts, tipi_problems = derive_tipi(pages)
    return {
        "archived_pages_equal_to_their_manifest": len(pages),
        **corpus_counts,
        **tipi_counts,
        "problems": problems + corpus_problems + tipi_problems,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="Build the archive from the caches.")
    mode.add_argument("--check", action="store_true", help="Offline comparison; exit 1 on a diff.")
    mode.add_argument("--extract", type=Path, metavar="DIR", help="Decompress the pages into DIR.")
    ap.add_argument("--corpus-raw", type=Path, default=RAW["corpus"])
    ap.add_argument("--tipi-raw", type=Path, default=RAW["tipi"])
    args = ap.parse_args()
    if args.write:
        index, files = build({"corpus": args.corpus_raw, "tipi": args.tipi_raw})
        for path, packed in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(packed)
        INDEX.write_text(render(index), encoding="utf-8")
        print(json.dumps({k: v for k, v in index.items() if k.startswith(("n_", "page_", "xz_"))}))
    elif args.check:
        report = check()
        print(json.dumps(report, ensure_ascii=False, indent=1))
        raise SystemExit(1 if report["problems"] else 0)
    else:
        pages, problems = read_archive()
        if problems:
            raise SystemExit("\n".join(problems))
        for label, page in pages.items():
            set_name, key, row = manifest_pages()[label]
            out = args.extract / set_name / cache_name(set_name, key, row)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(page)
        print(f"extracted {len(pages)} pages under {args.extract}")


if __name__ == "__main__":
    main()
