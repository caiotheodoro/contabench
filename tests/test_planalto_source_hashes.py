"""Planalto pages are pinned by hashes that a per-request F5 token cannot move (D061).

`data/statutes/corpus.json` records the SHA-256 of each page as fetched. The page carries an F5
element whose token is new on every request, so that hash never repeats. The manifest keeps it
and adds a token-stripped hash and a hash of the text in force. The pages here are synthetic and
have the shape of the real ones; the raw pages are not committed, so the comparison with them
runs only where `data/statutes/raw` is on disk.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "data/manifests/planalto_source_hashes.json").read_text("utf-8"))
RECEIPT = json.loads((ROOT / "data/manifests/planalto_live_recheck.json").read_text("utf-8"))
CORPUS_SOURCES = json.loads((ROOT / "data/statutes/corpus.json").read_text("utf-8"))["sources"]
RAW = ROOT / "data/statutes/raw"


def _load(name: str):
    sys.path.insert(0, str(ROOT / "scripts"))  # the scripts import statute_text by name
    try:
        spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(ROOT / "scripts"))
    return module


TEXT = _load("statute_text")
HASHES = _load("planalto_source_hashes")
BUILDER = _load("build_statute_corpus")

BODY = (
    '<html><head><title>L1</title><style>p {margin: 0}</style></head>\r\n<body bgcolor="#FFFFFF">'
    '<p align="justify"><font face="Arial">Art. 1º A alíquota é de 4% (quatro por cento).</font>'
    "</p>\r\n<p><strike>Art. 2º Redação revogada.</strike></p>\r\n"
    "<p>Art. 2º Esta Lei entra em vigor na data de sua publicação.</p>\r\n</body>\r\n</html>\r\n"
)


def _token(seed: int, length: int = 128) -> str:
    """A token of the alphabet and length F5 serves (A to P)."""
    rng = random.Random(seed)
    return "".join(rng.choice("ABCDEFGHIJKLMNOP") for _ in range(length))


def _f5(token: str) -> str:
    return (
        '<script id="f5_cspm">(function(){var f5_cspm={f5_p:\'' + token + "',"
        "setCharAt:function(str,index,chr){return str.substr(0,index)+chr;},"
        "go:function(){var chunk=window.document.cookie.split(/\\s*;\\s*/);}}\n"
        "f5_cspm.go();}());</script>"
    )


def _page(token: str | None, body: str = BODY) -> bytes:
    """A page as planalto.gov.br serves it: cp1252, the F5 element after `</html>`."""
    return (body + (_f5(token) if token is not None else "")).encode("cp1252")


def test_a_new_f5_token_moves_the_raw_hash_and_neither_normalised_hash() -> None:
    pages = [_page(_token(seed)) for seed in range(25)]
    hashed = [TEXT.page_hashes(page) for page in pages]
    assert len({len(page) for page in pages}) == 1, "the token has a fixed length"
    assert len({h["raw"]["sha256"] for h in hashed}) == len(pages)
    assert len({json.dumps(h["token_stripped"]) for h in hashed}) == 1
    assert len({json.dumps(h["text_in_force"]) for h in hashed}) == 1
    assert all(h["f5"] == hashed[0]["f5"] for h in hashed)
    assert hashed[0]["f5"]["blocks"] == 1 and hashed[0]["f5"]["token_chars"] == 128


def test_token_length_does_not_reach_the_normalised_hashes_either() -> None:
    short, long = TEXT.page_hashes(_page(_token(1, 64))), TEXT.page_hashes(_page(_token(2, 256)))
    assert short["raw"] != long["raw"]
    assert short["token_stripped"] == long["token_stripped"]
    assert short["text_in_force"] == long["text_in_force"]


def test_a_page_served_without_the_element_hashes_like_its_token_stripped_bytes() -> None:
    bare, served = _page(None), _page(_token(3))
    assert TEXT.strip_f5(bare) == (bare, [])
    assert TEXT.strip_f5(served)[0] == bare
    assert TEXT.page_hashes(bare)["raw"] == TEXT.page_hashes(served)["token_stripped"]
    assert TEXT.page_hashes(bare)["text_in_force"] == TEXT.page_hashes(served)["text_in_force"]


def test_the_normalised_text_is_the_text_the_builder_reads() -> None:
    text = TEXT.text_in_force(_page(_token(4)))
    assert text == (
        "Art. 1º A alíquota é de 4% (quatro por cento).\n"
        "Art. 2º Esta Lei entra em vigor na data de sua publicação."
    )
    for needle in ("f5_cspm", _token(4), "revogada", "margin"):
        assert needle not in text
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert TEXT.page_hashes(_page(_token(5)))["text_in_force"]["sha256"] == digest


def test_planalto_text_reads_a_file_as_text_in_force_reads_its_bytes(tmp_path: Path) -> None:
    path = tmp_path / "page.htm"
    path.write_bytes(_page(_token(6)))
    assert TEXT.planalto_text(path) == TEXT.text_in_force(path.read_bytes())


@pytest.mark.parametrize(
    ("old", "new", "moves_text"),
    [
        ("4% (quatro por cento)", "5% (cinco por cento)", True),  # wording in force
        ("Redação revogada.", "Redação revogada pela Lei 2.", False),  # struck-through wording
        ('bgcolor="#FFFFFF"', 'bgcolor="#FFFFF0"', False),  # markup only
        ("</body>", "<script>var x = 1;</script></body>", False),  # a script that is not F5's
    ],
)
def test_what_each_normalised_hash_is_sensitive_to(old: str, new: str, moves_text: bool) -> None:
    assert old in BODY
    before = TEXT.page_hashes(_page(_token(7)))
    after = TEXT.page_hashes(_page(_token(8), BODY.replace(old, new)))
    assert after["token_stripped"] != before["token_stripped"], "any byte of the page counts"
    assert (after["text_in_force"] != before["text_in_force"]) is moves_text


def test_only_the_f5_element_is_removed() -> None:
    body = BODY.replace("</body>", "<script>var x = 1;</script></body>")
    stripped, blocks = TEXT.strip_f5(_page(_token(9), body))
    assert stripped == body.encode("cp1252")
    assert len(blocks) == 1 and blocks[0].startswith(b'<script id="f5_cspm">')


def test_manifest_rows_are_the_planalto_pages_of_the_corpus_and_carry_its_raw_record() -> None:
    planalto_pages = [
        *BUILDER.SOURCES,
        *[
            key
            for key, (_, url, kind) in BUILDER.DOCUMENTS.items()
            if kind == "htm" and url.startswith(HASHES.HOST)
        ],
    ]
    assert list(MANIFEST["sources"]) == planalto_pages
    assert list(HASHES.corpus_sources()) == planalto_pages
    assert MANIFEST["n_sources"] == len(planalto_pages)
    for key, row in MANIFEST["sources"].items():
        src = CORPUS_SOURCES[key]
        assert row["url"] == src["url"] and row["name"] == src["name"]
        assert row["raw"] == {
            "sha256": src["sha256"],
            "bytes": src["bytes"],
            "fetched_on": src["fetched_on"],
            "reproducible": False,
        }
        # Removing the element is the whole difference between the two byte counts.
        assert row["f5"]["blocks"] == 1
        assert row["raw"]["bytes"] - row["f5"]["block_bytes"] == row["token_stripped"]["bytes"]
        assert row["token_stripped"]["sha256"] != row["raw"]["sha256"]
        assert len(row["text_in_force"]["sha256"]) == 64
    assert HASHES.check(RAW) == []


def test_manifest_definitions_and_earlier_fetch_counts_are_what_the_script_writes() -> None:
    assert MANIFEST["definitions"] == HASHES.DEFINITIONS
    assert MANIFEST["earlier_commit"] == HASHES.EARLIER_COMMIT
    earlier = [r["earlier_fetch"] for r in MANIFEST["sources"].values() if r["earlier_fetch"]]
    assert MANIFEST["n_with_earlier_fetch"] == len(earlier)
    assert MANIFEST["n_earlier_fetch_equal_to_token_stripped"] == sum(
        e["equals_token_stripped"] for e in earlier
    )
    for row in MANIFEST["sources"].values():
        old = row["earlier_fetch"]
        if old is None:
            continue
        stripped = row["token_stripped"]
        assert old["equals_token_stripped"] is (old["sha256"] == stripped["sha256"])
        assert old["same_size_as_token_stripped"] is (old["bytes"] == stripped["bytes"])
        # An equal hash is a fetch without the element; it cannot have the size of one with it.
        assert not (old["equals_token_stripped"] and not old["same_size_as_token_stripped"])


def test_manifest_is_what_the_cached_pages_build() -> None:
    """Only where the raw pages are on disk (they are not committed) and the history is there."""
    missing = [key for key in MANIFEST["sources"] if not (RAW / f"{key}.htm").exists()]
    if missing:
        pytest.skip(f"raw pages not cached: {missing}")
    raw_now = {
        key: hashlib.sha256((RAW / f"{key}.htm").read_bytes()).hexdigest()
        for key in MANIFEST["sources"]
    }
    refetched = [k for k, digest in raw_now.items() if digest != CORPUS_SOURCES[k]["sha256"]]
    if refetched:
        pytest.skip(f"the cache holds a later fetch of {refetched}; `--check` compares those")
    try:
        built = HASHES.build(RAW)
    except Exception as exc:  # noqa: BLE001 - a shallow clone has no EARLIER_COMMIT
        pytest.skip(f"cannot rebuild: {exc}")
    assert built == MANIFEST, "run `make planalto-hashes`"


def test_live_receipt_is_consistent_and_agrees_with_the_manifest() -> None:
    """The committed record of one day's refetch: no raw hash repeats, both normalised ones do."""
    assert list(RECEIPT["sources"]) == list(MANIFEST["sources"])
    assert RECEIPT["n_sources"] == MANIFEST["n_sources"]
    n = RECEIPT["fetches_per_source"]
    assert n >= 2
    every = {"raw": 0, "token_stripped": 0, "text_in_force": 0}
    all_differ = 0
    for key, got in RECEIPT["sources"].items():
        row = MANIFEST["sources"][key]
        assert got["url"] == row["url"] and len(got["fetches"]) == n
        for fetch in got["fetches"]:
            assert fetch["raw_equals_committed"] is (fetch["raw_sha256"] == row["raw"]["sha256"])
            assert fetch["token_stripped_equals_manifest"] is (
                fetch["token_stripped_sha256"] == row["token_stripped"]["sha256"]
                and fetch["raw_bytes"] - row["f5"]["block_bytes"] * fetch["f5_blocks"]
                == row["token_stripped"]["bytes"]
            )
            assert fetch["text_in_force_equals_manifest"] is (
                fetch["text_in_force_sha256"] == row["text_in_force"]["sha256"]
            )
        assert got["distinct_raw_sha256"] == len({f["raw_sha256"] for f in got["fetches"]})
        every["raw"] += all(f["raw_equals_committed"] for f in got["fetches"])
        every["token_stripped"] += all(f["token_stripped_equals_manifest"] for f in got["fetches"])
        every["text_in_force"] += all(f["text_in_force_equals_manifest"] for f in got["fetches"])
        all_differ += got["distinct_raw_sha256"] == n
    assert RECEIPT["sources_where_every_fetch_has_the_committed_raw_sha256"] == every["raw"]
    assert (
        RECEIPT["sources_where_every_fetch_has_the_manifest_token_stripped_sha256"]
        == every["token_stripped"]
    )
    assert (
        RECEIPT["sources_where_every_fetch_has_the_manifest_text_in_force_sha256"]
        == every["text_in_force"]
    )
    assert RECEIPT["sources_whose_fetches_all_differ_in_raw_sha256"] == all_differ
    # What the receipt is evidence of. If a later run breaks either line, a page changed (or F5
    # stopped serving the token): rebuild the corpus and the manifest, do not edit the receipt.
    assert every["raw"] == 0 and all_differ == RECEIPT["n_sources"]
    assert every["token_stripped"] == every["text_in_force"] == RECEIPT["n_sources"]


def test_builder_keeps_the_recorded_fetch_when_only_the_token_differs() -> None:
    first, again = _page(_token(10)), _page(_token(11))
    changed = _page(_token(12), BODY.replace("4%", "5%"))
    name, url = "Lei 1", HASHES.HOST + "ccivil_03/leis/l1.htm"
    recorded = BUILDER.source_record("l1", name, url, first, {}, {}, today="2026-01-01")
    assert recorded["sha256"] == hashlib.sha256(first).hexdigest()
    previous = {"l1": recorded}
    pinned = {"l1": HASHES.entry(recorded, TEXT.page_hashes(first), None)}

    def later(raw: bytes, pins: dict) -> dict:
        return BUILDER.source_record("l1", name, url, raw, previous, pins, today="2026-02-02")

    assert later(first, pinned) == recorded
    assert later(again, pinned) == recorded, "same page, new token: the row must not move"
    moved = later(changed, pinned)
    assert moved["sha256"] == hashlib.sha256(changed).hexdigest()
    assert moved["fetched_on"] == "2026-02-02"
    # Without a pin, or with a pin of another fetch, a new token is a new row as before.
    assert later(again, {})["fetched_on"] == "2026-02-02"
    stale_pin = {
        "l1": HASHES.entry({**recorded, "sha256": "0" * 64}, TEXT.page_hashes(first), None)
    }
    assert later(again, stale_pin)["fetched_on"] == "2026-02-02"


def test_data_sources_table_is_the_manifest() -> None:
    text = (ROOT / "DATA_SOURCES.md").read_text(encoding="utf-8")
    assert HASHES.table(MANIFEST) in text, "paste `scripts/planalto_source_hashes.py --table`"
    for key in MANIFEST["sources"]:
        assert text.count(f"\n| `{key}` |") == 1, f"{key} has a second, ungated row"
