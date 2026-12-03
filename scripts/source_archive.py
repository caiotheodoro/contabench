#!/usr/bin/env python3
"""The sources that are not Planalto HTML pages, as committed bytes a clean checkout can read.

`scripts/planalto_archive.py` (D097) holds the Planalto pages. The other sources of
`data/statutes/corpus.json` are PDF and Word files and acts served as JSON by RFB's normas API
(SIJUT), and `data/tipi/tipi_rates.json` also reads RFB's TIPI spreadsheet. None of them was in
the tree, so the excerpts cut from them were rebuilt nowhere but on the machine with the cache.
This script keeps each of them in one of three forms and says which:

- `raw_bytes`: the file as fetched; its SHA-256 is the one `corpus.json` records. Used for the
  SIJUT acts: they are JSON, and the text is read from them by `build_statute_corpus.sijut_text`
  with the standard library, so a clean checkout goes from the recorded bytes to the excerpt.
- `extracted_text`: the line-normalised UTF-8 text that `build_statute_corpus.fetch_document`
  hands to the excerpt cutter, written by `pdftotext -layout` (PDF) or `catdoc -w -d utf-8`
  (Word 97). The file itself is NOT committed. The text is tied to the file only by the run of
  `--write`, which refuses a cached file whose SHA-256 is not the recorded one; a clean checkout
  cannot repeat that step.
- `sheet_rows`: every row of the first sheet of the spreadsheet as `verify_ipi_tipi.sheet_rows`
  returns it. The spreadsheet itself is NOT committed, with the same limit.

    source_archive.py --write    build the archive from the two raw caches (needs pdftotext
                                 and catdoc on PATH)
    source_archive.py --check    archive against its index, corpus.json and tipi_rates.json;
                                 cut again every excerpt that is not from a Planalto page and
                                 build tipi_rates.json again; compare (no network, no cache,
                                 no pdftotext, no catdoc)
    source_archive.py --live     fetch every source once and compare its SHA-256 with the
                                 recorded one; writes a receipt and appends to a log (network)

The compressed files are not rebuilt by `--check`: xz output can differ between liblzma
versions. What is pinned is the SHA-256 of each committed file and of what it decompresses to.
Nothing here is read by `src/contabench`.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import lzma
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data" / "source_archive"
INDEX = ROOT / "data" / "manifests" / "source_archive.json"
LIVE = ROOT / "data" / "manifests" / "source_archive_live_recheck.json"
LIVE_LOG = ROOT / "data" / "manifests" / "source_archive_live_log.json"
CORPUS = ROOT / "data" / "statutes" / "corpus.json"
TIPI_RATES = ROOT / "data" / "tipi" / "tipi_rates.json"
TIPI_CHECK = ROOT / "data" / "manifests" / "tipi_ipi_check.json"
RAW = {"corpus": ROOT / "data" / "statutes" / "raw", "tipi": ROOT / "data" / "tipi" / "raw"}
XLSX = "tipi_xlsx"

# kind in build_statute_corpus.DOCUMENTS -> the form the source is kept in.
FORM_OF_KIND = {"sijut": "raw_bytes", "pdf": "extracted_text", "doc": "extracted_text"}
SUFFIX = {"raw_bytes": "", "extracted_text": ".txt", "sheet_rows": ".rows.json"}
# The commands of build_statute_corpus.fetch_document, without the file argument.
EXTRACTOR = {"pdf": ["pdftotext", "-layout"], "doc": ["catdoc", "-w", "-d", "utf-8"]}
TOOL_VERSION_ARGV = {"pdftotext": ["pdftotext", "-v"], "catdoc": ["catdoc", "-V"]}

DEFINITIONS = {
    "form": (
        "`raw_bytes`: the committed file decompresses to the fetch itself. `extracted_text`: "
        "it decompresses to the line-normalised text the builder cuts excerpts from, and the "
        "fetched file is not in the tree. `sheet_rows`: it decompresses to the rows of the "
        "first sheet as verify_ipi_tipi.sheet_rows returns them, one JSON array per line, and "
        "the spreadsheet is not in the tree."
    ),
    "raw": (
        "SHA-256 and size of the fetched file, copied from the `sources` row of corpus.json "
        "or tipi_rates.json. For `raw_bytes` the committed content has this hash. For the "
        "other forms nothing in a clean checkout has it."
    ),
    "content": "SHA-256 and size of what the committed file decompresses to.",
    "xz": (
        "SHA-256 and size of the committed file. Pins the file; not rebuilt, because xz "
        "output is not promised to be the same under every liblzma."
    ),
    "extractor": (
        "For `extracted_text`, the command whose output was normalised, and the version the "
        "tool printed on the machine of `--write`. Another version may lay a page out "
        "differently; the committed text is that one run's."
    ),
    "raw_file_names_a_person_in_metadata": (
        "Whether the fetched file carries a personal name in its document properties (PDF "
        "Author, spreadsheet creator or lastModifiedBy). Read at `--write`; the name is not "
        "recorded. null when the properties were not read (Word 97 files, JSON)."
    ),
    "tier": {
        "from_recorded_bytes": (
            "Excerpts cut in a clean checkout from committed bytes whose SHA-256 is the one "
            "corpus.json records (SIJUT acts)."
        ),
        "from_committed_extraction": (
            "Excerpts cut in a clean checkout from the committed text of a PDF or Word file "
            "that is itself not committed. Shows the excerpt is what the builder cuts from "
            "that text; does not show the text is what the file holds."
        ),
        "from_committed_table": (
            "The cClassTrib excerpt, rendered from data/tables/rfb_cclasstrib_verified.json."
        ),
    },
}


def _load(name: str):
    scripts = str(Path(__file__).resolve().parent)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(data: bytes) -> dict:
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def render(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def normalise(text: str) -> str:
    """The line normalisation of `build_statute_corpus.fetch_document`."""
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.replace("\x0c", "\n").split("\n")]
    return "\n".join(ln for ln in lines if ln)


def rows_bytes(rows: list[list[str]]) -> bytes:
    """One JSON array per line, so a changed cell is one changed line."""
    body = ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows)
    return ("[\n" + body + "\n]\n").encode("utf-8")


def recorded_sources(builder) -> dict[str, dict]:
    """`set/key` -> what is known of every source this archive covers, in a fixed order."""
    corpus = json.loads(CORPUS.read_text("utf-8"))["sources"]
    out = {}
    for key, (name, url, kind) in builder.DOCUMENTS.items():
        if kind == "htm":
            continue  # a Planalto page; scripts/planalto_archive.py holds it
        row = corpus[key]
        out[f"corpus/{key}"] = {
            "name": name,
            "url": url,
            "kind": kind,
            "form": FORM_OF_KIND[kind],
            "cached_as": f"{key}.{kind}",
            "recorded_in": "data/statutes/corpus.json",
            "raw": {"sha256": row["sha256"], "bytes": row["bytes"]},
        }
    tipi = json.loads(TIPI_RATES.read_text("utf-8"))["sources"][XLSX]
    out[f"tipi/{XLSX}"] = {
        "name": "RFB, TIPI compiled with later changes (tipi.xlsx)",
        "url": tipi["url"],
        "kind": "xlsx",
        "form": "sheet_rows",
        "cached_as": "tipi.xlsx",
        "recorded_in": "data/tipi/tipi_rates.json",
        "raw": {"sha256": tipi["sha256"], "bytes": tipi["bytes"]},
    }
    return out


def archive_path(label: str, src: dict) -> Path:
    set_name = label.split("/")[0]
    return ARCHIVE / set_name / (src["cached_as"] + SUFFIX[src["form"]] + ".xz")


def tool_version(tool: str) -> str:
    done = subprocess.run(  # noqa: S603 - fixed argv
        TOOL_VERSION_ARGV[tool], check=False, capture_output=True
    )
    lines = (done.stdout + done.stderr).decode("utf-8", "replace").strip().split("\n")
    return lines[0].strip()


def extract_text(path: Path, kind: str) -> str:
    done = subprocess.run(  # noqa: S603 - fixed argv, local file
        [*EXTRACTOR[kind], str(path)] + (["-"] if kind == "pdf" else []),
        check=True,
        capture_output=True,
    )
    return normalise(done.stdout.decode("utf-8"))


def names_a_person(raw: bytes, kind: str, path: Path) -> bool | None:
    if kind == "pdf":
        if shutil.which("pdfinfo") is None:
            return None
        info = subprocess.run(  # noqa: S603, S607 - fixed argv, local file
            ["pdfinfo", str(path)], check=True, capture_output=True
        ).stdout.decode("utf-8", "replace")
        return bool(re.search(r"^Author:\s*\S", info, re.MULTILINE))
    if kind == "xlsx":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            core = z.read("docProps/core.xml").decode("utf-8", "replace")
        return bool(re.search(r"<(dc:creator|cp:lastModifiedBy)>[^<]+<", core))
    return None


def content_of(src: dict, cached: Path, tipi_module) -> bytes:
    """What `--write` commits for one cached file."""
    if src["form"] == "raw_bytes":
        return cached.read_bytes()
    if src["form"] == "extracted_text":
        return extract_text(cached, src["kind"]).encode("utf-8")
    with _patched(tipi_module, RAW=cached.parent):
        return rows_bytes(tipi_module.sheet_rows())


@contextlib.contextmanager
def _patched(module, **values):
    before = {k: getattr(module, k) for k in values}
    for k, v in values.items():
        setattr(module, k, v)
    try:
        yield
    finally:
        for k, v in before.items():
            setattr(module, k, v)


def build(raw_dirs: dict[str, Path]) -> tuple[dict, dict[Path, bytes]]:
    """The index and the files to write. Refuses a cached file that is not the recorded one."""
    builder, tipi_module = _load("build_statute_corpus"), _load("verify_ipi_tipi")
    rows, files = {}, {}
    tools = {}
    for label, src in recorded_sources(builder).items():
        cached = raw_dirs[label.split("/")[0]] / src["cached_as"]
        if not cached.exists():
            raise SystemExit(f"{cached}: not cached; the archive is written from the raw cache")
        raw = cached.read_bytes()
        if digest(raw) != src["raw"]:
            raise SystemExit(
                f"{label}: the cached file is not the fetch {src['recorded_in']} records "
                f"({digest(raw)['sha256'][:16]} against {src['raw']['sha256'][:16]}); "
                "nothing was written"
            )
        content = content_of(src, cached, tipi_module)
        packed = lzma.compress(content, format=lzma.FORMAT_XZ, preset=9 | lzma.PRESET_EXTREME)
        path = archive_path(label, src)
        files[path] = packed
        extractor = None
        if src["form"] == "extracted_text":
            tool = EXTRACTOR[src["kind"]][0]
            tools.setdefault(tool, tool_version(tool))
            extractor = {"argv": EXTRACTOR[src["kind"]], "version": tools[tool]}
        rows[label] = {
            "name": src["name"],
            "url": src["url"],
            "kind": src["kind"],
            "form": src["form"],
            "recorded_in": src["recorded_in"],
            "raw": src["raw"],
            "raw_file_committed": src["form"] == "raw_bytes",
            "raw_file_names_a_person_in_metadata": names_a_person(raw, src["kind"], cached),
            "extractor": extractor,
            "path": path.relative_to(ROOT).as_posix(),
            "content": digest(content),
            "xz": digest(packed),
        }
    by_form = {form: sum(r["form"] == form for r in rows.values()) for form in sorted(SUFFIX)}
    index = {
        "schema_version": 1,
        "built_by": "scripts/source_archive.py --write",
        "what": (
            "The sources of data/statutes/corpus.json that are not Planalto HTML pages, and "
            "the TIPI spreadsheet of data/tipi/tipi_rates.json. A source is kept as its "
            "fetched bytes, as the text extracted from it, or as the rows read from it; "
            "`form` says which. A PDF, Word or spreadsheet file is not committed."
        ),
        "definitions": DEFINITIONS,
        "n_sources": len(rows),
        "n_sources_by_form": by_form,
        "n_raw_files_committed": sum(r["raw_file_committed"] for r in rows.values()),
        "n_raw_files_not_committed": sum(not r["raw_file_committed"] for r in rows.values()),
        "raw_bytes_not_committed": sum(
            r["raw"]["bytes"] for r in rows.values() if not r["raw_file_committed"]
        ),
        "n_raw_files_naming_a_person_in_metadata": sum(
            r["raw_file_names_a_person_in_metadata"] is True for r in rows.values()
        ),
        "content_bytes": sum(r["content"]["bytes"] for r in rows.values()),
        "xz_bytes": sum(r["xz"]["bytes"] for r in rows.values()),
        "sources": rows,
    }
    return index, files


def read_archive() -> tuple[dict[str, bytes], list[str]]:
    """Every archived source its index and record agree on, and what is wrong with the rest."""
    problems: list[str] = []
    if not INDEX.exists():
        return {}, [f"{INDEX.relative_to(ROOT)}: missing"]
    index = json.loads(INDEX.read_text("utf-8"))
    recorded = recorded_sources(_load("build_statute_corpus"))
    if list(index["sources"]) != list(recorded):
        problems.append(f"sources differ: index {list(index['sources'])}, {list(recorded)}")
    if index["n_sources"] != len(index["sources"]):
        problems.append("n_sources is not the number of rows")
    listed = {ROOT / row["path"] for row in index["sources"].values()}
    on_disk = {p for p in ARCHIVE.rglob("*") if p.is_file()} if ARCHIVE.exists() else set()
    for stray in sorted(on_disk - listed):
        problems.append(f"{stray.relative_to(ROOT)}: in the archive and not in the index")
    good = {}
    for label, entry in index["sources"].items():
        if label not in recorded:
            continue
        src = recorded[label]
        path = ROOT / entry["path"]
        if path != archive_path(label, src):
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
            content = lzma.decompress(packed, format=lzma.FORMAT_XZ)
        except lzma.LZMAError as exc:
            problems.append(f"{label}: does not decompress ({exc})")
            continue
        before = len(problems)
        if digest(content) != entry["content"]:
            problems.append(f"{label}: decompressed bytes differ from the index")
        for field in ("url", "kind", "form", "recorded_in", "raw"):
            if entry[field] != src[field]:
                problems.append(f"{label}: {field} differs from {src['recorded_in']}")
        if entry["raw_file_committed"] != (entry["form"] == "raw_bytes"):
            problems.append(f"{label}: raw_file_committed does not follow from the form")
        if entry["form"] == "raw_bytes" and digest(content) != src["raw"]:
            problems.append(f"{label}: the archived bytes are not the recorded fetch")
        if entry["form"] != "raw_bytes" and digest(content) == src["raw"]:
            problems.append(f"{label}: a fetched file is archived under form {entry['form']}")
        if len(problems) == before:
            good[label] = content
    return good, problems


def document_texts(contents: dict[str, bytes]) -> dict[str, str]:
    """key -> the text the builder cuts from, for every archived document of the corpus."""
    builder = _load("build_statute_corpus")
    out = {}
    for label, content in contents.items():
        set_name, key = label.split("/")
        if set_name != "corpus":
            continue
        kind = builder.DOCUMENTS[key][2]
        out[key] = (
            normalise(builder.sijut_text(content)) if kind == "sijut" else content.decode("utf-8")
        )
    return out


def derive_corpus(contents: dict[str, bytes]) -> tuple[dict, list[str]]:
    """Cut again every excerpt of corpus.json that does not come from a Planalto page."""
    builder = _load("build_statute_corpus")
    corpus = json.loads(CORPUS.read_text("utf-8"))
    texts = document_texts(contents)
    problems: list[str] = []
    counts = {
        "excerpts_in_corpus": sum(
            len(v) for block in ("excerpts", "family_extras") for v in corpus[block].values()
        ),
        "excerpts_not_from_a_planalto_page": 0,
        "rebuilt_from_recorded_bytes": 0,
        "rebuilt_from_committed_extraction": 0,
        "rebuilt_from_committed_table": 0,
        "excerpts_differing": 0,
        "excerpts_not_rebuilt": 0,
    }

    def compare(where: str, tier: str, built: dict, committed: dict) -> None:
        if built == committed:
            counts[tier] += 1
        else:
            counts["excerpts_differing"] += 1
            problems.append(f"{where}: the excerpt cut from the archive is not corpus.json's")

    planalto = set(builder.SOURCES) | {
        k for k, (_, _, kind) in builder.DOCUMENTS.items() if kind == "htm"
    }
    for rule, committed in corpus["excerpts"].items():
        locs = builder.LOCATORS.get(rule, [])
        docs = builder.DOC_LOCATORS.get(rule, [])
        outside = [i for i, e in enumerate(committed) if e["source"] not in planalto]
        counts["excerpts_not_from_a_planalto_page"] += len(outside)
        if rule == "NT2025_002_CST_CCLASSTRIB":
            if len(committed) != 1:
                problems.append(f"{rule}: {len(committed)} excerpts, one expected")
                counts["excerpts_not_rebuilt"] += len(outside)
                continue
            compare(
                rule, "rebuilt_from_committed_table", builder.cclasstrib_excerpt(), committed[0]
            )
            continue
        if len(locs) + len(docs) != len(committed):
            problems.append(f"{rule}: {len(committed)} excerpts, {len(locs) + len(docs)} locators")
            counts["excerpts_not_rebuilt"] += len(outside)
            continue
        for j, (key, *rest) in enumerate(docs):
            i = len(locs) + j
            kind = builder.DOCUMENTS[key][2]
            if kind == "htm":
                continue
            if key not in texts:
                counts["excerpts_not_rebuilt"] += 1
                problems.append(f"{rule}[{i}]: {key} is not in the archive")
                continue
            tier = (
                "rebuilt_from_recorded_bytes"
                if FORM_OF_KIND[kind] == "raw_bytes"
                else "rebuilt_from_committed_extraction"
            )
            try:
                built = builder.document_excerpt(texts[key], key, *rest)
            except (KeyError, ValueError) as exc:
                counts["excerpts_differing"] += 1
                problems.append(f"{rule}[{i}]: cannot be cut from the archive ({exc})")
                continue
            compare(f"{rule}[{i}]", tier, built, committed[i])
    for fam, committed in corpus["family_extras"].items():
        outside = [e for e in committed if e["source"] not in planalto]
        counts["excerpts_not_from_a_planalto_page"] += len(outside)
        counts["excerpts_not_rebuilt"] += len(outside)
        for e in outside:
            problems.append(f"family_extras {fam}: an excerpt of {e['source']} has no rebuild")
    rebuilt = sum(v for k, v in counts.items() if k.startswith("rebuilt_"))
    done = rebuilt + counts["excerpts_differing"] + counts["excerpts_not_rebuilt"]
    if done != counts["excerpts_not_from_a_planalto_page"]:
        problems.append(
            f"{counts['excerpts_not_from_a_planalto_page']} excerpts are not from a Planalto "
            f"page and {done} were accounted for"
        )
    return counts, problems


def derive_tipi(contents: dict[str, bytes]) -> tuple[dict, list[str]]:
    """Run `scripts/verify_ipi_tipi.py` on the archived rows and the archived Planalto pages.

    The raw-fetch records (SHA-256 and size of each source) cannot be recomputed from an
    archive that does not hold the fetches; they are copied from the committed file. Everything
    else of tipi_rates.json and of tipi_ipi_check.json is built again and compared as bytes.
    """
    counts = {
        "tipi_rates_json_rebuilt_and_equal": False,
        "tipi_ipi_check_json_rebuilt_and_equal": False,
        "tipi_code_rows_rebuilt": 0,
    }
    label = f"tipi/{XLSX}"
    if label not in contents:
        return counts, [f"{label}: not in the archive"]
    try:
        tipi = _load("verify_ipi_tipi")
    except ImportError as exc:
        return counts, [f"verify_ipi_tipi cannot be imported ({exc}); run with PYTHONPATH=src"]
    planalto = _load("planalto_archive")
    pages, page_problems = planalto.read_archive()
    if page_problems:
        return counts, [f"planalto archive: {p}" for p in page_problems]
    rows = json.loads(contents[label].decode("utf-8"))
    committed_rates = json.loads(TIPI_RATES.read_text("utf-8"))
    committed_check = json.loads(TIPI_CHECK.read_text("utf-8"))
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "raw"
        raw.mkdir()
        for key, (name, _url) in tipi.SOURCES.items():
            if key == XLSX:
                continue
            if f"tipi/{key}" not in pages:
                return counts, [f"tipi/{key}: not in the Planalto archive"]
            (raw / name).write_bytes(pages[f"tipi/{key}"])
        out_rates, out_check = Path(tmp) / "rates.json", Path(tmp) / "check.json"
        argv = ["verify_ipi_tipi.py", "--rates", str(out_rates), "--out", str(out_check)]
        with (
            _patched(tipi, RAW=raw, sheet_rows=lambda: rows, fetch=lambda key, refresh: b""),
            _patched(sys, argv=argv),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            try:
                tipi.main()
            except (KeyError, ValueError, StopIteration, IndexError) as exc:
                return counts, [f"tipi: cannot be built from the archive ({exc!r})"]
        built_rates = json.loads(out_rates.read_text("utf-8"))
        built_check = json.loads(out_check.read_text("utf-8"))
    if set(built_rates["sources"]) != set(committed_rates["sources"]):
        problems.append("tipi_rates.json: the sources differ")
    for key, row in built_rates["sources"].items():
        for field in ("sha256", "bytes"):  # the raw-fetch record, copied
            row[field] = committed_rates["sources"].get(key, {}).get(field)
    rates_text = json.dumps(built_rates, indent=2, ensure_ascii=False) + "\n"
    if rates_text.encode("utf-8") == TIPI_RATES.read_bytes():
        counts["tipi_rates_json_rebuilt_and_equal"] = True
        counts["tipi_code_rows_rebuilt"] = sum(
            len(code["rows"]) for code in built_rates["codes"].values()
        )
    else:
        problems.append("tipi_rates.json: the file built from the archive is not the committed one")
    built_check["rates_sha256"] = hashlib.sha256(rates_text.encode("utf-8")).hexdigest()
    for field in ("source_sha256", "source_bytes"):
        built_check[field] = committed_check[field]
    check_text = json.dumps(built_check, indent=2, ensure_ascii=False) + "\n"
    if check_text.encode("utf-8") == TIPI_CHECK.read_bytes():
        counts["tipi_ipi_check_json_rebuilt_and_equal"] = True
    else:
        problems.append(
            "tipi_ipi_check.json: the file built from the archive is not the committed one"
        )
    return counts, problems


def coverage(corpus_counts: dict) -> tuple[dict, list[str]]:
    """Together with the Planalto archive: is any excerpt of the corpus left unrebuilt?"""
    planalto = _load("planalto_archive")
    pages, problems = planalto.read_archive()
    theirs, more = planalto.derive_corpus(pages)
    here = sum(v for k, v in corpus_counts.items() if k.startswith("rebuilt_"))
    total = corpus_counts["excerpts_in_corpus"]
    out = {
        "rebuilt_from_the_planalto_archive": theirs["excerpts_rebuilt_and_equal"],
        "rebuilt_from_this_archive": here,
        "excerpts_rebuilt_by_neither": total - theirs["excerpts_rebuilt_and_equal"] - here,
    }
    problems = [f"planalto archive: {p}" for p in problems + more]
    if theirs["excerpts_not_rebuilt"] != corpus_counts["excerpts_not_from_a_planalto_page"]:
        problems.append(
            "the excerpts the Planalto archive leaves are not the ones this archive counts"
        )
    if out["excerpts_rebuilt_by_neither"]:
        problems.append(f"{out['excerpts_rebuilt_by_neither']} excerpts are rebuilt by neither")
    return out, problems


def check() -> dict:
    contents, problems = read_archive()
    corpus_counts, corpus_problems = derive_corpus(contents)
    tipi_counts, tipi_problems = derive_tipi(contents)
    both, both_problems = coverage(corpus_counts)
    return {
        "archived_sources_equal_to_their_index": len(contents),
        **corpus_counts,
        **both,
        **tipi_counts,
        "problems": problems + corpus_problems + tipi_problems + both_problems,
    }


def fetch_once(url: str, sijut_host: str, timeout: float) -> dict:
    headers = {"User-Agent": "Mozilla/5.0 (research client)"}
    if url.startswith(sijut_host):
        headers.update({"Accept": "application/json, text/plain, */*", "Referer": sijut_host})
    try:
        with urlopen(Request(url, headers=headers), timeout=timeout) as resp:  # noqa: S310
            body = resp.read()
            return {
                "fetched": True,
                "http_status": resp.status,
                "last_modified": resp.headers.get("Last-Modified"),
                **digest(body),
            }
    except HTTPError as exc:
        return {"fetched": False, "error": type(exc).__name__, "http_status": exc.code}
    except Exception as exc:  # noqa: BLE001 - every failure is a row of the receipt
        line = str(exc).split("\n")[0][:200]
        return {"fetched": False, "error": type(exc).__name__, "message": line}


def live(attempts: int, pause: float, timeout: float) -> tuple[dict, int]:
    """One fetch of every source, compared with the recorded SHA-256. Writes nothing itself."""
    builder = _load("build_statute_corpus")
    rows = {}
    for label, src in recorded_sources(builder).items():
        failures = []
        got: dict = {"fetched": False}
        for n in range(attempts):
            got = fetch_once(src["url"], builder.SIJUT_HOST, timeout)
            if got["fetched"]:
                break
            failures.append(got)
            if n + 1 < attempts:
                time.sleep(pause)
        row = {"url": src["url"], "recorded": src["raw"], "failed_requests": failures}
        if got["fetched"]:
            row.update(got)
            row["equal_to_recorded"] = (
                got["sha256"] == src["raw"]["sha256"] and got["bytes"] == src["raw"]["bytes"]
            )
        else:
            row.update({"fetched": False, "equal_to_recorded": None})
        rows[label] = row
    answered = [r for r in rows.values() if r["fetched"]]
    receipt = {
        "schema_version": 1,
        "built_by": "scripts/source_archive.py --live",
        "what": (
            "One run on one machine: each source fetched once and its SHA-256 compared with "
            "the one corpus.json or tipi_rates.json records. A record of that moment; a "
            "compiled view changes when the act is amended."
        ),
        "checked_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "python": platform.python_version(),
        "attempts_allowed": attempts,
        "n_sources": len(rows),
        "n_answered": len(answered),
        "n_not_answered": len(rows) - len(answered),
        "n_equal_to_recorded": sum(r["equal_to_recorded"] is True for r in rows.values()),
        "n_differing_from_recorded": sum(r["equal_to_recorded"] is False for r in rows.values()),
        "complete": len(answered) == len(rows),
        "sources": rows,
    }
    code = 3 if not receipt["complete"] else (1 if receipt["n_differing_from_recorded"] else 0)
    return receipt, code


def record_live(receipt: dict) -> None:
    """A complete run replaces the receipt; every run is appended to the log."""
    if receipt["complete"]:
        LIVE.write_text(render(receipt), encoding="utf-8")
    log = (
        json.loads(LIVE_LOG.read_text("utf-8"))
        if LIVE_LOG.exists()
        else {
            "schema_version": 1,
            "what": (
                "One row for every run of scripts/source_archive.py --live, complete or "
                "not. Appended by the script and not edited."
            ),
            "runs": [],
        }
    )
    summary = {k: v for k, v in receipt.items() if k not in ("sources", "what", "built_by")}
    summary["not_equal_or_not_answered"] = {
        label: {k: v for k, v in row.items() if k != "recorded"}
        for label, row in receipt["sources"].items()
        if row["equal_to_recorded"] is not True
    }
    summary["requests_failed_before_an_answer"] = {
        label: row["failed_requests"]
        for label, row in receipt["sources"].items()
        if row["fetched"] and row["failed_requests"]
    }
    log["runs"].append(summary)
    LIVE_LOG.write_text(render(log), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="Build the archive from the caches.")
    mode.add_argument("--check", action="store_true", help="Offline comparison; exit 1 on a diff.")
    mode.add_argument("--live", action="store_true", help="Fetch each source and compare hashes.")
    ap.add_argument("--corpus-raw", type=Path, default=RAW["corpus"])
    ap.add_argument("--tipi-raw", type=Path, default=RAW["tipi"])
    ap.add_argument("--attempts", type=int, default=3)
    ap.add_argument("--pause", type=float, default=5.0)
    ap.add_argument("--timeout", type=float, default=180.0)
    args = ap.parse_args()
    if args.write:
        index, files = build({"corpus": args.corpus_raw, "tipi": args.tipi_raw})
        if ARCHIVE.exists():
            for stale in sorted(p for p in ARCHIVE.rglob("*") if p.is_file() and p not in files):
                stale.unlink()
        for path, packed in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(packed)
        INDEX.write_text(render(index), encoding="utf-8")
        print(json.dumps({k: v for k, v in index.items() if k.startswith(("n_", "xz_"))}))
    elif args.check:
        report = check()
        print(json.dumps(report, ensure_ascii=False, indent=1))
        raise SystemExit(1 if report["problems"] else 0)
    else:
        receipt, code = live(args.attempts, args.pause, args.timeout)
        record_live(receipt)
        print(json.dumps({k: v for k, v in receipt.items() if k != "sources"}, indent=1))
        raise SystemExit(code)


if __name__ == "__main__":
    main()
