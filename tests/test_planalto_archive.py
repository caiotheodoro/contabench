"""The Planalto pages are committed without their per-request token, and read again (D097).

`data/planalto_archive` holds each page of the two Planalto manifests as the bytes the manifest
pins as `token_stripped`, compressed. A clean checkout therefore has the real pages: these tests
hash them against the manifests, cut every Planalto excerpt of `data/statutes/corpus.json` from
them again with the builder's own function, and read again what `scripts/verify_ipi_tipi.py`
took from its three pages. The raw fetch is not archived and its SHA-256 stays unreproducible.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import lzma
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    sys.path.insert(0, str(ROOT / "scripts"))  # the scripts import statute_text by name
    try:
        spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(ROOT / "scripts"))
    return module


ARCHIVE = _load("planalto_archive")
TEXT = _load("statute_text")
INDEX = json.loads(ARCHIVE.INDEX.read_text("utf-8"))
CORPUS = json.loads((ROOT / "data/statutes/corpus.json").read_text("utf-8"))

F5 = (
    b"<script id=\"f5_cspm\">(function(){var f5_cspm={f5_p:'ABCDEFGHIJKLMNOP',"
    b"go:function(){}}\nf5_cspm.go();}());</script>"
)


@pytest.fixture(scope="module")
def archived() -> dict[str, bytes]:
    pages, problems = ARCHIVE.read_archive()
    assert problems == []
    return pages


def test_every_page_of_both_manifests_is_archived_as_the_bytes_its_manifest_pins(
    archived: dict[str, bytes],
) -> None:
    pages = ARCHIVE.manifest_pages()
    assert list(archived) == list(pages) == list(INDEX["pages"])
    assert INDEX["n_pages"] == len(pages)
    assert INDEX["definitions"] == ARCHIVE.DEFINITIONS
    for label, (_, _, row) in pages.items():
        entry, page = INDEX["pages"][label], archived[label]
        assert entry["page"] == row["token_stripped"]
        assert hashlib.sha256(page).hexdigest() == row["token_stripped"]["sha256"]
        assert TEXT.page_hashes(page)["text_in_force"] == row["text_in_force"]
        # The archive is not the raw fetch and must not be mistaken for it.
        assert entry["page"]["sha256"] != row["raw"]["sha256"]
        assert entry["page"]["bytes"] == row["raw"]["bytes"] - row["f5"]["block_bytes"]
        assert entry["f5_blocks_removed"] == row["f5"]["blocks"]
        assert entry["cached_bytes_were"] in ("recorded_fetch", "later_fetch")
    assert INDEX["page_bytes"] == sum(len(page) for page in archived.values())
    assert INDEX["xz_bytes"] == sum(e["xz"]["bytes"] for e in INDEX["pages"].values())
    assert INDEX["n_pages_written_from_the_recorded_fetch"] == sum(
        e["cached_bytes_were"] == "recorded_fetch" for e in INDEX["pages"].values()
    )


def test_no_archived_page_and_no_archive_file_carries_the_f5_element_or_a_token(
    archived: dict[str, bytes],
) -> None:
    for label, page in archived.items():
        assert b"f5_cspm" not in page and b"f5_p:" not in page, label
        assert TEXT.strip_f5(page) == (page, [])
    tracked = {ROOT / e["path"] for e in INDEX["pages"].values()}
    assert {p for p in ARCHIVE.ARCHIVE.rglob("*") if p.is_file()} == tracked


def test_the_planalto_excerpts_of_the_corpus_are_cut_again_from_the_archived_pages(
    archived: dict[str, bytes],
) -> None:
    counts, problems = ARCHIVE.derive_corpus(archived)
    assert problems == []
    assert counts["excerpts_differing"] == 0
    total = sum(len(v) for block in ("excerpts", "family_extras") for v in CORPUS[block].values())
    assert counts["excerpts_in_corpus"] == total
    assert counts["excerpts_rebuilt_and_equal"] + counts["excerpts_not_rebuilt"] == total
    from_planalto = sum(
        e["source"] in {label.split("/")[1] for label in archived if label.startswith("corpus/")}
        for block in ("excerpts", "family_extras")
        for v in CORPUS[block].values()
        for e in v
    )
    assert counts["excerpts_rebuilt_and_equal"] == from_planalto, (
        "every excerpt whose source is an archived page is rebuilt, and no other"
    )


def test_a_changed_word_in_an_archived_page_is_seen_by_the_excerpt_comparison(
    archived: dict[str, bytes],
) -> None:
    key = "corpus/lc123"
    word = "microempresa".encode("cp1252")
    assert word in archived[key]
    moved = {**archived, key: archived[key].replace(word, b"microempresX")}
    counts, problems = ARCHIVE.derive_corpus(moved)
    assert counts["excerpts_differing"] > 0
    assert any(p.startswith("LC123_") for p in problems)
    without = {k: v for k, v in archived.items() if k != key}
    _, problems = ARCHIVE.derive_corpus(without)
    assert any("lc123 is not in the archive" in p for p in problems)


def test_what_the_tipi_script_took_from_its_pages_is_read_again_from_the_archive(
    archived: dict[str, bytes],
) -> None:
    counts, problems = ARCHIVE.derive_tipi(archived)
    assert problems == []
    sources = json.loads((ROOT / "data/tipi/tipi_rates.json").read_text("utf-8"))["sources"]
    fields = sum(
        len(set(sources[label.split("/")[1]]) - {"url", "sha256", "bytes"})
        for label in archived
        if label.startswith("tipi/")
    )
    assert counts == {"tipi_fields_rebuilt_and_equal": fields, "tipi_fields_differing": 0}
    assert fields > 0
    key = "tipi/decreto_12549_2025"
    row = next(iter(sources["decreto_12549_2025"]["annex_i_benchmark_rows"]))
    assert row.encode() in archived[key]
    moved = {**archived, key: archived[key].replace(row.encode(), b"0000.00.00")}
    counts, problems = ARCHIVE.derive_tipi(moved)
    assert problems and all(p.startswith("tipi decreto_12549_2025") for p in problems)


def test_check_reports_no_problem_on_the_committed_archive() -> None:
    report = ARCHIVE.check()
    assert report["problems"] == []
    assert report["archived_pages_equal_to_their_manifest"] == INDEX["n_pages"]


def test_index_is_what_the_raw_caches_build() -> None:
    """Only where both raw caches are on disk (they are not committed)."""
    missing = [
        label
        for label, (set_name, key, row) in ARCHIVE.manifest_pages().items()
        if not (ARCHIVE.RAW[set_name] / ARCHIVE.cache_name(set_name, key, row)).exists()
    ]
    if missing:
        pytest.skip(f"raw pages not cached: {missing}")
    try:
        built, files = ARCHIVE.build(ARCHIVE.RAW)
    except SystemExit as exc:
        pytest.skip(f"the cache holds a page its manifest does not pin: {exc}")
    for label, entry in built["pages"].items():
        committed = INDEX["pages"][label]
        # The compressed bytes may differ under another liblzma; the page may not.
        assert {k: v for k, v in entry.items() if k not in ("xz", "cached_bytes_were")} == {
            k: v for k, v in committed.items() if k not in ("xz", "cached_bytes_were")
        }
        assert lzma.decompress(files[ROOT / entry["path"]]) == lzma.decompress(
            (ROOT / committed["path"]).read_bytes()
        )


# --- Synthetic archive: what the writer refuses and what the reader names ----------------------

BODY = (
    b"<html><head><title>L1</title></head>\r\n<body>"
    b"<p>Art. 1\xba A al\xedquota \xe9 de 4% (quatro por cento).</p>\r\n</body>\r\n</html>\r\n"
)


def _fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """Two synthetic pages, one per set, with manifests, caches and a written archive."""
    raw = {"corpus": tmp_path / "raw_corpus", "tipi": tmp_path / "raw_tipi"}
    manifests = {}
    for set_name, key, name in (("corpus", "l1", "l1.htm"), ("tipi", "decreto_1", "D1.htm")):
        raw[set_name].mkdir()
        fetched = BODY + F5
        (raw[set_name] / name).write_bytes(fetched)
        hashes = TEXT.page_hashes(fetched)
        row = {
            "url": f"https://www.planalto.gov.br/ccivil_03/{name}",
            "raw": hashes["raw"],
            "f5": hashes["f5"],
            "token_stripped": hashes["token_stripped"],
            "text_in_force": hashes["text_in_force"],
        }
        if set_name == "tipi":
            row["cached_as"] = name
        manifests[set_name] = tmp_path / f"{set_name}_manifest.json"
        manifests[set_name].write_text(json.dumps({"sources": {key: row}}), encoding="utf-8")
    monkeypatch.setattr(ARCHIVE, "ROOT", tmp_path)
    monkeypatch.setattr(ARCHIVE, "ARCHIVE", tmp_path / "data" / "planalto_archive")
    monkeypatch.setattr(ARCHIVE, "INDEX", tmp_path / "index.json")
    monkeypatch.setattr(ARCHIVE, "MANIFESTS", manifests)
    _write(raw)
    return raw


def _write(raw: dict[str, Path]) -> dict:
    index, files = ARCHIVE.build(raw)
    for path, packed in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(packed)
    ARCHIVE.INDEX.write_text(ARCHIVE.render(index), encoding="utf-8")
    return index


def test_writer_strips_the_element_and_refuses_a_page_the_manifest_does_not_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = _fixture(tmp_path, monkeypatch)
    pages, problems = ARCHIVE.read_archive()
    assert problems == [] and pages == {"corpus/l1": BODY, "tipi/decreto_1": BODY}
    index = json.loads(ARCHIVE.INDEX.read_text("utf-8"))
    assert index["n_pages_written_from_the_recorded_fetch"] == 2
    assert [e["path"] for e in index["pages"].values()] == [
        "data/planalto_archive/corpus/l1.htm.xz",
        "data/planalto_archive/tipi/D1.htm.xz",
    ]
    # A later fetch of the same page: another token, the same archived bytes, and said so.
    (raw["corpus"] / "l1.htm").write_bytes(BODY + F5.replace(b"ABCD", b"PONM"))
    again, files = ARCHIVE.build(raw)
    assert again["pages"]["corpus/l1"]["cached_bytes_were"] == "later_fetch"
    assert again["pages"]["corpus/l1"]["page"] == index["pages"]["corpus/l1"]["page"]
    assert all(b"f5_" not in lzma.decompress(packed) for packed in files.values())
    # A page whose wording moved is not the page the manifest pins.
    (raw["corpus"] / "l1.htm").write_bytes(BODY.replace(b"4%", b"5%") + F5)
    with pytest.raises(SystemExit, match="not the page its manifest pins"):
        ARCHIVE.build(raw)
    (raw["corpus"] / "l1.htm").unlink()
    with pytest.raises(SystemExit, match="not cached"):
        ARCHIVE.build(raw)


def _repack(label: str, page: bytes) -> None:
    """Replace an archived page and make the index agree with the new file."""
    index = json.loads(ARCHIVE.INDEX.read_text("utf-8"))
    packed = lzma.compress(page, format=lzma.FORMAT_XZ)
    (ARCHIVE.ROOT / index["pages"][label]["path"]).write_bytes(packed)
    index["pages"][label]["xz"] = ARCHIVE.digest(packed)
    index["pages"][label]["page"] = ARCHIVE.digest(page)
    ARCHIVE.INDEX.write_text(ARCHIVE.render(index), encoding="utf-8")


def test_reader_names_every_way_an_archived_page_can_stop_being_the_pinned_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = _fixture(tmp_path, monkeypatch)
    path = ARCHIVE.ARCHIVE / "corpus" / "l1.htm.xz"
    good = path.read_bytes()

    def problems() -> list[str]:
        pages, found = ARCHIVE.read_archive()
        assert ("corpus/l1" in pages) is not any(p.startswith("corpus/l1") for p in found)
        return found

    path.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
    assert problems() == ["corpus/l1: the committed file is not the one the index records"]
    path.unlink()
    assert problems() == ["corpus/l1: data/planalto_archive/corpus/l1.htm.xz is missing"]
    path.write_bytes(good)
    assert problems() == []

    # The index and the file agree with each other and not with the manifest.
    _repack("corpus/l1", BODY.replace(b"4%", b"5%"))
    assert problems() == [
        "corpus/l1: token_stripped differs from the manifest",
        "corpus/l1: text_in_force differs from the manifest",
    ]
    # The raw fetch, token and all, put where the stripped page belongs.
    _repack("corpus/l1", BODY + F5)
    assert problems() == [
        "corpus/l1: token_stripped differs from the manifest",
        "corpus/l1: the archived page carries an F5 element or token",
    ]
    _write(raw)
    assert problems() == []

    stray = ARCHIVE.ARCHIVE / "corpus" / "l2.htm.xz"
    stray.write_bytes(good)
    assert problems() == [
        "data/planalto_archive/corpus/l2.htm.xz: in the archive and not in the index"
    ]
    stray.unlink()

    index = json.loads(ARCHIVE.INDEX.read_text("utf-8"))
    del index["pages"]["tipi/decreto_1"]
    ARCHIVE.INDEX.write_text(ARCHIVE.render(index), encoding="utf-8")
    found = problems()
    assert found[0].startswith("pages differ") and found[1].startswith("n_pages")
    assert any("D1.htm.xz: in the archive and not in the index" in p for p in found)
    ARCHIVE.INDEX.unlink()
    assert ARCHIVE.read_archive() == ({}, ["index.json: missing"])
