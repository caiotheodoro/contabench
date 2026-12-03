"""The sources that are not Planalto pages are committed in a stated form and read again.

`data/source_archive` holds the three SIJUT acts as the bytes `corpus.json` records, the text
extracted from each PDF and Word source, and the rows read from the TIPI spreadsheet. These
tests hold the files to their index and to the recorded hashes, cut every excerpt of
`data/statutes/corpus.json` that is not from a Planalto page again with the builder's own
functions, and build `data/tipi/tipi_rates.json` again. The PDF, Word and spreadsheet files are
not in the tree: what ties the committed text to them is checked only where the cache is.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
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


ARCHIVE = _load("source_archive")
BUILDER = _load("build_statute_corpus")
INDEX = json.loads(ARCHIVE.INDEX.read_text("utf-8"))
CORPUS = json.loads((ROOT / "data/statutes/corpus.json").read_text("utf-8"))
TIPI_RATES = json.loads((ROOT / "data/tipi/tipi_rates.json").read_text("utf-8"))
PLANALTO = set(BUILDER.SOURCES) | {k for k, v in BUILDER.DOCUMENTS.items() if v[2] == "htm"}
# The first bytes of a PDF, a zip (xlsx) and an OLE2 file (Word 97).
BINARY_MAGIC = (b"%PDF", b"PK\x03\x04", b"\xd0\xcf\x11\xe0")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture(scope="module")
def archived() -> dict[str, bytes]:
    contents, problems = ARCHIVE.read_archive()
    assert problems == []
    return contents


def test_every_source_that_is_not_a_planalto_page_is_archived_and_indexed(
    archived: dict[str, bytes],
) -> None:
    want = [f"corpus/{k}" for k, v in BUILDER.DOCUMENTS.items() if v[2] != "htm"]
    want.append("tipi/tipi_xlsx")
    assert list(archived) == list(INDEX["sources"]) == want
    assert set(CORPUS["sources"]) - PLANALTO == {label.split("/")[1] for label in want[:-1]}
    assert INDEX["definitions"] == ARCHIVE.DEFINITIONS
    assert INDEX["n_sources"] == len(want)
    for label, entry in INDEX["sources"].items():
        set_name, key = label.split("/")
        recorded = (CORPUS if set_name == "corpus" else TIPI_RATES)["sources"][key]
        assert entry["raw"] == {"sha256": recorded["sha256"], "bytes": recorded["bytes"]}
        assert entry["url"] == recorded["url"]
        assert entry["content"] == {"sha256": _sha(archived[label]), "bytes": len(archived[label])}
        assert _sha((ROOT / entry["path"]).read_bytes()) == entry["xz"]["sha256"]
    rows = INDEX["sources"].values()
    assert INDEX["n_sources_by_form"] == {
        form: sum(r["form"] == form for r in rows) for form in sorted(ARCHIVE.SUFFIX)
    }
    assert INDEX["n_raw_files_committed"] == sum(r["raw_file_committed"] for r in rows)
    assert INDEX["n_raw_files_not_committed"] == sum(not r["raw_file_committed"] for r in rows)
    assert INDEX["raw_bytes_not_committed"] == sum(
        r["raw"]["bytes"] for r in rows if not r["raw_file_committed"]
    )
    assert INDEX["n_raw_files_naming_a_person_in_metadata"] == sum(
        r["raw_file_names_a_person_in_metadata"] is True for r in rows
    )
    assert INDEX["xz_bytes"] == sum(r["xz"]["bytes"] for r in rows)
    assert INDEX["content_bytes"] == sum(len(c) for c in archived.values())
    tracked = {ROOT / r["path"] for r in rows}
    assert {p for p in ARCHIVE.ARCHIVE.rglob("*") if p.is_file()} == tracked


def test_the_form_of_each_source_is_what_the_index_says_and_no_fetched_binary_is_committed(
    archived: dict[str, bytes],
) -> None:
    for label, entry in INDEX["sources"].items():
        content = archived[label]
        is_recorded_fetch = _sha(content) == entry["raw"]["sha256"]
        assert entry["raw_file_committed"] == is_recorded_fetch == (entry["form"] == "raw_bytes")
        assert not content.startswith(BINARY_MAGIC), label
        content.decode("utf-8")  # every committed form is text
        if entry["form"] == "raw_bytes":
            assert entry["kind"] == "sijut" and entry["extractor"] is None
            assert "outrosSegmentos" in json.loads(content)
        elif entry["form"] == "extracted_text":
            assert entry["kind"] in ("pdf", "doc")
            assert entry["extractor"]["argv"] == ARCHIVE.EXTRACTOR[entry["kind"]]
            assert entry["extractor"]["version"]
            text = content.decode("utf-8")
            assert ARCHIVE.normalise(text) == text, "the committed text is already normalised"
        else:
            assert label == "tipi/tipi_xlsx" and entry["extractor"] is None
            rows = json.loads(content)
            assert ARCHIVE.rows_bytes(rows) == content
            assert all(isinstance(c, str) for r in rows for c in r)


def test_no_personal_name_from_a_file_property_is_written_anywhere() -> None:
    for entry in INDEX["sources"].values():
        assert entry["raw_file_names_a_person_in_metadata"] in (True, False, None)
        assert not {"author", "creator", "lastModifiedBy"} & set(entry)


def test_every_excerpt_not_from_a_planalto_page_is_cut_again(archived: dict[str, bytes]) -> None:
    counts, problems = ARCHIVE.derive_corpus(archived)
    assert problems == []
    outside = [
        e
        for block in ("excerpts", "family_extras")
        for v in CORPUS[block].values()
        for e in v
        if e["source"] not in PLANALTO
    ]
    assert counts["excerpts_not_from_a_planalto_page"] == len(outside) > 0
    assert counts["excerpts_differing"] == counts["excerpts_not_rebuilt"] == 0
    kinds = {k: v[2] for k, v in BUILDER.DOCUMENTS.items()}
    assert counts["rebuilt_from_recorded_bytes"] == sum(
        kinds.get(e["source"]) == "sijut" for e in outside
    )
    assert counts["rebuilt_from_committed_extraction"] == sum(
        kinds.get(e["source"]) in ("pdf", "doc") for e in outside
    )
    assert counts["rebuilt_from_committed_table"] == sum(
        e["source"] == "rfb_cclasstrib" for e in outside
    )


def test_with_the_planalto_archive_no_excerpt_of_the_corpus_is_left_unrebuilt(
    archived: dict[str, bytes],
) -> None:
    counts, _ = ARCHIVE.derive_corpus(archived)
    both, problems = ARCHIVE.coverage(counts)
    assert problems == []
    assert both["excerpts_rebuilt_by_neither"] == 0
    assert (
        both["rebuilt_from_the_planalto_archive"] + both["rebuilt_from_this_archive"]
        == counts["excerpts_in_corpus"]
    )


@pytest.mark.parametrize(
    ("label", "old", "new"),
    [
        ("corpus/cgsn190", "Art. 22-A.", "Art. 22-B."),
        ("corpus/efd_contrib_pr", "102) Qual o CST a ser informado", "102) Qual o CSX"),
        ("corpus/tipi", "REGRAS GERAIS PARA INTERPRETAÇÃO", "REGRAS GERAIS DE INTERPRETAÇÃO"),
    ],
)
def test_a_changed_word_in_an_archived_source_is_seen(
    archived: dict[str, bytes], label: str, old: str, new: str
) -> None:
    assert old.encode("utf-8") in archived[label]
    planted = dict(archived)
    planted[label] = archived[label].replace(old.encode("utf-8"), new.encode("utf-8"))
    counts, problems = ARCHIVE.derive_corpus(planted)
    assert problems and counts["excerpts_differing"] > 0


def test_a_source_missing_from_the_archive_is_a_problem_not_a_smaller_count(
    archived: dict[str, bytes],
) -> None:
    without = {k: v for k, v in archived.items() if k != "corpus/ato7"}
    counts, problems = ARCHIVE.derive_corpus(without)
    assert counts["excerpts_not_rebuilt"] == 1
    assert any("ato7 is not in the archive" in p for p in problems)


def test_the_sijut_text_is_the_one_the_builder_reads_from_the_same_bytes(
    archived: dict[str, bytes], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`normalise` is a copy of two lines of the builder; this holds the copy to it."""
    texts = ARCHIVE.document_texts(archived)
    monkeypatch.setattr(BUILDER, "RAW", tmp_path)
    for key in ("cgsn140", "cgsn190", "cgsn196"):
        (tmp_path / f"{key}.sijut").write_bytes(archived[f"corpus/{key}"])
        raw, text = BUILDER.fetch_document(key, refresh=False)
        assert _sha(raw) == CORPUS["sources"][key]["sha256"]
        assert text == texts[key]


def test_tipi_rates_and_its_check_are_built_again_from_the_archived_rows_and_pages(
    archived: dict[str, bytes],
) -> None:
    counts, problems = ARCHIVE.derive_tipi(archived)
    assert problems == []
    assert counts["tipi_rates_json_rebuilt_and_equal"] is True
    assert counts["tipi_ipi_check_json_rebuilt_and_equal"] is True
    assert counts["tipi_code_rows_rebuilt"] == sum(
        len(c["rows"]) for c in TIPI_RATES["codes"].values()
    )


def test_a_changed_rate_cell_in_the_archived_rows_is_seen(archived: dict[str, bytes]) -> None:
    rows = json.loads(archived["tipi/tipi_xlsx"])
    code = next(iter(TIPI_RATES["codes"]))
    dotted = f"{code[:4]}.{code[4:6]}.{code[6:]}"
    at = next(i for i, r in enumerate(rows) if len(r) >= 4 and r[0] == dotted)
    rows[at][3] = "99" if rows[at][3] != "99" else "98"
    planted = dict(archived, **{"tipi/tipi_xlsx": ARCHIVE.rows_bytes(rows)})
    counts, problems = ARCHIVE.derive_tipi(planted)
    assert counts["tipi_rates_json_rebuilt_and_equal"] is False
    assert any("tipi_rates.json" in p for p in problems)


def test_the_committed_report_has_no_problem() -> None:
    report = ARCHIVE.check()
    assert report["problems"] == []
    assert report["archived_sources_equal_to_their_index"] == INDEX["n_sources"]


def test_a_tampered_archive_file_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = tmp_path / "source_archive"
    shutil.copytree(ARCHIVE.ARCHIVE, copy)
    victim = copy / "corpus" / "ato4.pdf.txt.xz"
    victim.write_bytes(victim.read_bytes() + b"\0")
    (copy / "corpus" / "stray.xz").write_bytes(b"x")
    monkeypatch.setattr(ARCHIVE, "ARCHIVE", copy)
    monkeypatch.setattr(
        ARCHIVE, "ROOT", tmp_path.parent
    )  # paths in the index are relative to the root; re-anchor below
    index = json.loads(ARCHIVE.INDEX.read_text("utf-8"))
    for row in index["sources"].values():
        row["path"] = (
            (copy / Path(row["path"]).relative_to("data/source_archive"))
            .relative_to(tmp_path.parent)
            .as_posix()
        )
    planted = tmp_path / "index.json"
    planted.write_text(json.dumps(index), encoding="utf-8")
    monkeypatch.setattr(ARCHIVE, "INDEX", planted)
    contents, problems = ARCHIVE.read_archive()
    assert "corpus/ato4" not in contents
    assert any(
        "corpus/ato4: the committed file is not the one the index records" in p for p in problems
    )
    assert any("stray.xz: in the archive and not in the index" in p for p in problems)


def test_write_refuses_a_cached_file_that_is_not_the_recorded_fetch(tmp_path: Path) -> None:
    (tmp_path / "ato4.pdf").write_bytes(b"%PDF-1.4 not the act")
    with pytest.raises(SystemExit, match="corpus/ato4: the cached file is not the fetch"):
        ARCHIVE.build({"corpus": tmp_path, "tipi": tmp_path})
    with pytest.raises(SystemExit, match="not cached"):
        ARCHIVE.build({"corpus": tmp_path / "none", "tipi": tmp_path})


def test_the_archive_is_what_the_raw_caches_build_with_the_recorded_tools() -> None:
    """The step a clean checkout cannot repeat: from the fetched files to the committed text."""
    if not all((d / "x").parent.exists() for d in ARCHIVE.RAW.values()):
        pytest.skip("the raw caches are not on disk (they are not committed)")
    tools = {
        e["extractor"]["argv"][0]: e["extractor"]["version"]
        for e in INDEX["sources"].values()
        if e["extractor"]
    }
    for tool, version in tools.items():
        if shutil.which(tool) is None or ARCHIVE.tool_version(tool) != version:
            pytest.skip(f"{tool} is absent or is not the recorded version ({version})")
    try:
        index, files = ARCHIVE.build(ARCHIVE.RAW)
    except SystemExit as exc:
        if "not cached" in str(exc):
            pytest.skip(str(exc))
        raise
    import lzma

    for label, entry in index["sources"].items():
        assert entry["content"] == INDEX["sources"][label]["content"], label
        packed = files[ROOT / entry["path"]]
        assert _sha(lzma.decompress(packed)) == entry["content"]["sha256"]
    for key in ("n_sources", "n_sources_by_form", "raw_bytes_not_committed", "content_bytes"):
        assert index[key] == INDEX[key]


# --- the live receipt ---------------------------------------------------------------------


def test_the_live_receipt_is_of_these_sources_and_its_counts_follow_from_its_rows() -> None:
    receipt = json.loads(ARCHIVE.LIVE.read_text("utf-8"))
    assert list(receipt["sources"]) == list(INDEX["sources"])
    rows = receipt["sources"].values()
    for label, row in receipt["sources"].items():
        assert row["recorded"] == INDEX["sources"][label]["raw"]
        assert row["url"] == INDEX["sources"][label]["url"]
        if row["fetched"]:
            assert row["equal_to_recorded"] == (
                {"sha256": row["sha256"], "bytes": row["bytes"]} == row["recorded"]
            )
        else:
            assert row["equal_to_recorded"] is None and "sha256" not in row
    assert receipt["complete"] is True, "an incomplete run does not replace the receipt"
    assert receipt["n_sources"] == len(receipt["sources"])
    assert receipt["n_answered"] == sum(r["fetched"] for r in rows)
    assert receipt["n_not_answered"] == receipt["n_sources"] - receipt["n_answered"]
    assert receipt["n_equal_to_recorded"] == sum(r["equal_to_recorded"] is True for r in rows)
    assert receipt["n_differing_from_recorded"] == sum(
        r["equal_to_recorded"] is False for r in rows
    )
    log = json.loads(ARCHIVE.LIVE_LOG.read_text("utf-8"))
    run = next(r for r in log["runs"] if r["checked_at_utc"] == receipt["checked_at_utc"])
    for key in ("n_sources", "n_answered", "n_equal_to_recorded", "n_differing_from_recorded"):
        assert run[key] == receipt[key]


def _live_with(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, answer) -> tuple[dict, int]:
    monkeypatch.setattr(ARCHIVE, "fetch_once", answer)
    monkeypatch.setattr(ARCHIVE, "LIVE", tmp_path / "receipt.json")
    monkeypatch.setattr(ARCHIVE, "LIVE_LOG", tmp_path / "log.json")
    receipt, code = ARCHIVE.live(attempts=2, pause=0, timeout=1)
    ARCHIVE.record_live(receipt)
    return receipt, code


def test_a_live_run_with_an_unanswered_source_exits_3_is_logged_and_leaves_the_receipt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    raw = {s["url"]: s["raw"] for s in INDEX["sources"].values()}
    down = INDEX["sources"]["corpus/ato7"]["url"]

    def answer(url: str, host: str, timeout: float) -> dict:
        if url == down:
            return {"fetched": False, "error": "URLError", "message": "refused"}
        return {"fetched": True, "http_status": 200, "last_modified": None, **raw[url]}

    receipt, code = _live_with(monkeypatch, tmp_path, answer)
    assert code == 3 and receipt["complete"] is False
    row = receipt["sources"]["corpus/ato7"]
    assert row["fetched"] is False and row["equal_to_recorded"] is None
    assert len(row["failed_requests"]) == 2 and "sha256" not in row
    assert receipt["n_not_answered"] == 1 and receipt["n_differing_from_recorded"] == 0
    assert not (tmp_path / "receipt.json").exists()
    log = json.loads((tmp_path / "log.json").read_text("utf-8"))
    assert list(log["runs"][0]["not_equal_or_not_answered"]) == ["corpus/ato7"]


def test_a_live_run_with_a_changed_source_exits_1_and_says_which(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    raw = {s["url"]: s["raw"] for s in INDEX["sources"].values()}
    moved = INDEX["sources"]["corpus/cgsn140"]["url"]

    def answer(url: str, host: str, timeout: float) -> dict:
        got = dict(raw[url], sha256="0" * 64) if url == moved else raw[url]
        return {"fetched": True, "http_status": 200, "last_modified": None, **got}

    receipt, code = _live_with(monkeypatch, tmp_path, answer)
    assert code == 1 and receipt["complete"] is True
    assert receipt["sources"]["corpus/cgsn140"]["equal_to_recorded"] is False
    assert receipt["n_differing_from_recorded"] == 1
    assert receipt["n_equal_to_recorded"] == receipt["n_sources"] - 1
    assert (tmp_path / "receipt.json").exists()
