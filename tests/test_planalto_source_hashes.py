"""Planalto pages are pinned by hashes that a per-request F5 token cannot move (D061).

`data/statutes/corpus.json` records the SHA-256 of each page as fetched. The page carries an F5
element whose token is new on every request, so that hash never repeats. The manifest keeps it
and adds a token-stripped hash and a hash of the text in force. The pages here are synthetic and
have the shape of the real ones; the raw pages are not committed, so the comparison with them
runs only where `data/statutes/raw` is on disk.

The three Planalto pages `scripts/verify_ipi_tipi.py` reads (S19 to S21 of `DATA_SOURCES.md`)
have a manifest and a live receipt of their own, held here to `data/tipi/tipi_rates.json`, which
keeps their raw-fetch hashes and is not changed. The receipt of the interpreters the text hash
was computed under is checked for consistency only: it is one machine's run.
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
TIPI_MANIFEST = json.loads(
    (ROOT / "data/manifests/planalto_tipi_source_hashes.json").read_text("utf-8")
)
TIPI_RECEIPT = json.loads(
    (ROOT / "data/manifests/planalto_tipi_live_recheck.json").read_text("utf-8")
)
TIPI_RATES_SOURCES = json.loads((ROOT / "data/tipi/tipi_rates.json").read_text("utf-8"))["sources"]
TIPI_RAW = ROOT / "data/tipi/raw"
INTERPRETERS = json.loads(
    (ROOT / "data/manifests/planalto_text_hash_interpreters.json").read_text("utf-8")
)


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


@pytest.mark.parametrize(
    ("receipt", "manifest"),
    [(RECEIPT, MANIFEST), (TIPI_RECEIPT, TIPI_MANIFEST)],
    ids=["corpus", "tipi"],
)
def test_live_receipt_is_consistent_and_agrees_with_the_manifest(
    receipt: dict, manifest: dict
) -> None:
    """The committed record of one day's refetch: no raw hash repeats, both normalised ones do."""
    assert receipt["complete"] is True, "an incomplete run goes to the log, not to the receipt"
    assert receipt["fetches_failed"] == receipt["sources_with_a_failed_fetch"] == 0
    assert receipt["fetches_completed"] == receipt["n_sources"] * receipt["fetches_per_source"]
    assert receipt["requests_failed"] == sum(
        len(f["failed_attempts"]) for got in receipt["sources"].values() for f in got["fetches"]
    )
    assert all(f["fetched"] for got in receipt["sources"].values() for f in got["fetches"])
    assert receipt["sources_with_a_completed_fetch_that_differs_in_text_in_force"] == 0
    assert list(receipt["sources"]) == list(manifest["sources"])
    assert receipt["n_sources"] == manifest["n_sources"]
    n = receipt["fetches_per_source"]
    assert n >= 2
    every = {"raw": 0, "token_stripped": 0, "text_in_force": 0}
    all_differ = 0
    for key, got in receipt["sources"].items():
        row = manifest["sources"][key]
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
    assert receipt["sources_where_every_fetch_has_the_committed_raw_sha256"] == every["raw"]
    assert (
        receipt["sources_where_every_fetch_has_the_manifest_token_stripped_sha256"]
        == every["token_stripped"]
    )
    assert (
        receipt["sources_where_every_fetch_has_the_manifest_text_in_force_sha256"]
        == every["text_in_force"]
    )
    assert receipt["sources_whose_fetches_all_differ_in_raw_sha256"] == all_differ
    # What the receipt is evidence of. If a later run breaks either line, a page changed (or F5
    # stopped serving the token): rebuild the corpus and the manifest, do not edit the receipt.
    assert every["raw"] == 0 and all_differ == receipt["n_sources"]
    assert every["token_stripped"] == every["text_in_force"] == receipt["n_sources"]


# --- A live run on a day the site does not answer (D097) --------------------------------------


def _one_page_manifest(tmp_path: Path, keys: list[str]) -> Path:
    """A manifest of synthetic pages, one per key, each with the hashes of `_page(_token(40))`."""
    page = _page(_token(40))
    sources = {}
    for key in keys:
        recorded = {"name": key, "url": HASHES.HOST + f"ccivil_03/leis/{key}.htm"}
        recorded |= {"sha256": hashlib.sha256(page).hexdigest(), "bytes": len(page)}
        recorded |= {"fetched_on": "2026-01-01"}
        sources[key] = HASHES.entry(recorded, TEXT.page_hashes(page), None)
    path = tmp_path / "manifest.json"
    path.write_text(HASHES.render({"n_sources": len(sources), "sources": sources}), "utf-8")
    return path


def _site(plan: dict):
    """A fetcher whose answers per URL suffix are popped from `plan`: bytes, or an exception."""
    from urllib.error import HTTPError, URLError

    seed = iter(range(100, 10_000))

    def fetcher(url: str, timeout: float) -> dict:
        key = url.rsplit("/", 1)[1].removesuffix(".htm")
        answer = plan[key].pop(0) if len(plan[key]) > 1 else plan[key][0]
        if answer == "down":
            raise URLError(OSError(101, "Network is unreachable"))
        if answer == "503":
            raise HTTPError(url, 503, "Service Unavailable", None, None)
        if answer == "slow":
            raise TimeoutError("timed out")
        body = BODY if answer == "ok" else BODY.replace("4%", "5%")
        return {
            "raw": _page(_token(next(seed)), body),
            "final_url": url.lower(),
            "http_status": 200,
            "last_modified": None,
        }

    return fetcher


def test_live_records_a_failed_request_as_a_failure_and_gives_it_no_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(HASHES, "ROOT", tmp_path)
    manifest = _one_page_manifest(tmp_path, ["up", "flaky", "down", "refused"])
    plan = {"up": ["ok"], "flaky": ["slow", "ok"], "down": ["down"], "refused": ["503"]}
    slept = []
    report = HASHES.live(
        2, manifest, attempts=3, pause=7.0, timeout=1.0, fetcher=_site(plan), sleep=slept.append
    )
    assert report["complete"] is False
    assert report["fetches_completed"] == 4 and report["fetches_failed"] == 4
    assert report["sources_with_a_failed_fetch"] == 2
    assert report["requests_failed"] == 1 + 3 * 2 + 3 * 2
    assert slept == [7.0] * (1 + 2 * 2 + 2 * 2), "a pause after each failure but the last"
    # A page that answered after one failed request is a fetch like any other, failure kept.
    flaky = report["sources"]["flaky"]["fetches"]
    assert [f["fetched"] for f in flaky] == [True, True]
    assert flaky[0]["failed_attempts"] == [
        {"error_type": "TimeoutError", "http_status": None, "error": "timed out"}
    ]
    assert flaky[1]["failed_attempts"] == [] and flaky[0]["text_in_force_equals_manifest"]
    # A page that never answered has the failures and nothing that looks like a reading of it.
    for key, kind, status in (("down", "URLError", None), ("refused", "HTTPError", 503)):
        row = report["sources"][key]
        assert row["fetches_completed"] == 0 and row["distinct_raw_sha256"] == 0
        for fetch in row["fetches"]:
            assert set(fetch) == {"fetched", "failed_attempts"} and fetch["fetched"] is False
            assert len(fetch["failed_attempts"]) == 3
            assert {a["error_type"] for a in fetch["failed_attempts"]} == {kind}
            assert {a["http_status"] for a in fetch["failed_attempts"]} == {status}
        assert "sha256" not in json.dumps(row["fetches"])
    assert "unreachable" in report["sources"]["down"]["fetches"][0]["failed_attempts"][0]["error"]
    # An unread page is not counted as agreeing, and not as differing.
    assert report["sources_where_every_fetch_has_the_manifest_text_in_force_sha256"] == 2
    assert report["sources_where_every_fetch_has_the_manifest_token_stripped_sha256"] == 2
    assert report["sources_whose_fetches_all_differ_in_raw_sha256"] == 2
    assert report["sources_with_a_completed_fetch_that_differs_in_text_in_force"] == 0


def test_live_tells_a_changed_page_from_an_unreachable_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(HASHES, "ROOT", tmp_path)
    manifest = _one_page_manifest(tmp_path, ["same", "amended"])
    plan = {"same": ["ok"], "amended": ["changed"]}
    report = HASHES.live(2, manifest, fetcher=_site(plan), sleep=lambda _: None)
    assert report["complete"] is True and report["requests_failed"] == 0
    assert report["sources_where_every_fetch_has_the_manifest_text_in_force_sha256"] == 1
    assert report["sources_with_a_completed_fetch_that_differs_in_text_in_force"] == 1


@pytest.mark.parametrize(
    ("plan", "code", "receipt_written"),
    [
        ({"a": ["ok"], "b": ["ok"]}, 0, True),
        ({"a": ["ok"], "b": ["down"]}, 3, False),
        ({"a": ["changed"], "b": ["ok"]}, 1, True),
        ({"a": ["changed"], "b": ["down"]}, 1, False),
    ],
    ids=["all-answered", "one-unreachable", "one-changed", "changed-and-unreachable"],
)
def test_an_incomplete_live_run_is_logged_and_leaves_the_receipt_of_a_complete_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, plan: dict, code: int, receipt_written: bool
) -> None:
    monkeypatch.setattr(HASHES, "ROOT", tmp_path)
    monkeypatch.setattr(HASHES, "MANIFEST", _one_page_manifest(tmp_path, ["a", "b"]))
    monkeypatch.setattr(HASHES, "fetch", _site(plan))
    receipt, log = tmp_path / "receipt.json", tmp_path / "log.json"
    receipt.write_text('{"earlier": "complete run"}\n', encoding="utf-8")
    argv = ["x", "--live", "--receipt", str(receipt), "--log", str(log)]
    monkeypatch.setattr(sys, "argv", [*argv, "--attempts", "2", "--pause", "0"])
    with pytest.raises(SystemExit) as stop:
        HASHES.main()
    assert stop.value.code == code
    kept = json.loads(receipt.read_text("utf-8")) == {"earlier": "complete run"}
    assert kept is not receipt_written
    logged = json.loads(log.read_text("utf-8"))
    assert logged["what"] == HASHES.LOG_WHAT
    assert logged["n_runs"] == 1 and logged["n_runs_incomplete"] == (0 if receipt_written else 1)
    (run,) = logged["runs"]
    assert run["set"] == "corpus" and run["receipt_written"] is receipt_written
    assert run["complete"] is receipt_written
    if receipt_written:
        assert run["failed_requests"] == {}
    else:
        assert list(run["failed_requests"]) == ["b"] and len(run["failed_requests"]["b"]) == 4
    # A second run is appended; the first row is not rewritten.
    monkeypatch.setattr(HASHES, "fetch", _site({"a": ["ok"], "b": ["ok"]}))
    with pytest.raises(SystemExit):
        HASHES.main()
    again = json.loads(log.read_text("utf-8"))
    assert again["n_runs"] == 2 and again["runs"][0] == run


def test_the_committed_log_is_consistent_and_holds_the_run_of_each_receipt() -> None:
    log = json.loads((ROOT / "data/manifests/planalto_live_log.json").read_text("utf-8"))
    assert log["what"] == HASHES.LOG_WHAT
    assert log["n_runs"] == len(log["runs"])
    assert log["n_runs_incomplete"] == sum(not run["complete"] for run in log["runs"])
    starts = [run["started_utc"] for run in log["runs"]]
    assert starts == sorted(starts), "appended in order, never reordered"
    for run in log["runs"]:
        assert run["receipt_written"] is run["complete"]
        assert run["complete"] is (run["fetches_failed"] == 0)
        assert bool(run["failed_requests"]) is (run["requests_failed"] > 0)
        assert run["requests_failed"] == sum(len(v) for v in run["failed_requests"].values())
    for set_name, receipt in (("corpus", RECEIPT), ("tipi", TIPI_RECEIPT)):
        rows = [r for r in log["runs"] if r["set"] == set_name and r["receipt_written"]]
        assert rows, f"no complete run of {set_name} in the log"
        assert rows[-1] == HASHES.log_row(receipt, set_name, True), "the receipt is the last one"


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


# --- The Planalto pages of scripts/verify_ipi_tipi.py (S19 to S21) ---------------------------


def test_tipi_manifest_rows_are_the_planalto_pages_of_tipi_rates_and_carry_its_raw_record() -> None:
    planalto_pages = [
        key
        for key, src in TIPI_RATES_SOURCES.items()
        if src["url"].startswith(HASHES.HOST) and src["url"].lower().endswith(".htm")
    ]
    assert len(planalto_pages) == len(TIPI_RATES_SOURCES) - 1, "every source but the spreadsheet"
    assert list(TIPI_MANIFEST["sources"]) == planalto_pages == list(HASHES.tipi_sources())
    assert TIPI_MANIFEST["n_sources"] == len(planalto_pages)
    assert TIPI_MANIFEST["definitions"] == HASHES.TIPI_DEFINITIONS
    assert not set(TIPI_MANIFEST["sources"]) & set(MANIFEST["sources"]), "no page in both sets"
    for key, row in TIPI_MANIFEST["sources"].items():
        src = TIPI_RATES_SOURCES[key]
        assert row["url"] == src["url"]
        assert row["raw"] == {"sha256": src["sha256"], "bytes": src["bytes"], "reproducible": False}
        assert row["f5"]["blocks"] == 1
        assert row["raw"]["bytes"] - row["f5"]["block_bytes"] == row["token_stripped"]["bytes"]
        assert row["token_stripped"]["sha256"] != row["raw"]["sha256"]
        assert len(row["text_in_force"]["sha256"]) == 64
    assert HASHES.check_tipi(TIPI_RAW) == []


def test_tipi_manifest_names_the_files_the_tipi_script_caches_and_the_urls_it_fetches() -> None:
    tipi_script = _load("verify_ipi_tipi")
    for key, row in TIPI_MANIFEST["sources"].items():
        assert tipi_script.SOURCES[key] == (row["cached_as"], row["url"])
    in_script = [k for k, (_, url) in tipi_script.SOURCES.items() if url.startswith(HASHES.HOST)]
    assert in_script == list(TIPI_MANIFEST["sources"]), "a Planalto page of the script is unpinned"


def _tipi_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pages: dict) -> Path:
    """A synthetic tipi_rates.json and raw cache; `pages` maps key -> (file name, bytes)."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    sources = {"tipi_xlsx": {"url": "https://www.gov.br/x/tipi.xlsx", "sha256": "0", "bytes": 1}}
    for key, (name, raw) in pages.items():
        (raw_dir / name).write_bytes(raw)
        sources[key] = {
            "url": HASHES.HOST + "ccivil_03/decreto/" + name,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            "published_dou": "2025-07-10",
        }
    rates = tmp_path / "tipi_rates.json"
    rates.write_text(json.dumps({"sources": sources}), encoding="utf-8")
    monkeypatch.setattr(HASHES, "TIPI_RATES", rates)
    monkeypatch.setattr(HASHES, "TIPI_MANIFEST", tmp_path / "manifest.json")
    return raw_dir


def test_tipi_build_pins_the_recorded_fetch_and_refuses_any_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _page(_token(20))
    raw_dir = _tipi_fixture(tmp_path, monkeypatch, {"decreto_1": ("D1.htm", first)})
    built = HASHES.build_tipi(raw_dir)
    assert list(built["sources"]) == ["decreto_1"], "the spreadsheet is not a Planalto page"
    row = built["sources"]["decreto_1"]
    assert row["cached_as"] == "D1.htm"
    assert row["raw"]["sha256"] == hashlib.sha256(first).hexdigest()
    assert row["token_stripped"] == TEXT.page_hashes(_page(None))["raw"]
    assert row["text_in_force"] == TEXT.page_hashes(first)["text_in_force"]
    # A later fetch of the same page is not the fetch tipi_rates.json records.
    (raw_dir / "D1.htm").write_bytes(_page(_token(21)))
    with pytest.raises(SystemExit, match="not the fetch tipi_rates.json records"):
        HASHES.build_tipi(raw_dir)
    (raw_dir / "D1.htm").unlink()
    with pytest.raises(SystemExit, match="not cached"):
        HASHES.build_tipi(raw_dir)


def test_tipi_build_refuses_a_recorded_fetch_without_exactly_one_f5_element(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw_dir = _tipi_fixture(tmp_path, monkeypatch, {"decreto_1": ("D1.htm", _page(None))})
    with pytest.raises(SystemExit, match="expected one F5 element, found 0"):
        HASHES.build_tipi(raw_dir)


def test_tipi_check_passes_a_refetch_with_a_new_token_and_names_every_other_difference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _page(_token(22))
    raw_dir = _tipi_fixture(tmp_path, monkeypatch, {"decreto_1": ("D1.htm", first)})
    manifest = HASHES.build_tipi(raw_dir)
    HASHES.TIPI_MANIFEST.write_text(HASHES.render(manifest), encoding="utf-8")
    assert HASHES.check_tipi(raw_dir) == []
    assert HASHES.check_tipi(tmp_path / "no_cache") == [], "without a cache only the record"

    (raw_dir / "D1.htm").write_bytes(_page(_token(23)))
    assert HASHES.check_tipi(raw_dir) == [], "same page, new token"
    (raw_dir / "D1.htm").write_bytes(_page(_token(24), BODY.replace("4%", "5%")))
    assert HASHES.check_tipi(raw_dir) == [
        "decreto_1: token_stripped of the cached page differs from the manifest",
        "decreto_1: text_in_force of the cached page differs from the manifest",
    ]
    (raw_dir / "D1.htm").write_bytes(_page(_token(25), BODY.replace("#FFFFFF", "#FFFFF0")))
    assert HASHES.check_tipi(raw_dir) == [
        "decreto_1: token_stripped of the cached page differs from the manifest"
    ]
    (raw_dir / "D1.htm").write_bytes(first)

    moved = json.loads(HASHES.render(manifest))
    moved["sources"]["decreto_1"]["raw"]["sha256"] = "0" * 64
    HASHES.TIPI_MANIFEST.write_text(HASHES.render(moved), encoding="utf-8")
    assert HASHES.check_tipi(raw_dir) == [
        "decreto_1: raw-fetch record differs from tipi_rates.json"
    ]

    renamed = json.loads(HASHES.render(manifest))
    renamed["sources"]["decreto_2"] = renamed["sources"].pop("decreto_1")
    renamed["n_sources"] = 2
    HASHES.TIPI_MANIFEST.write_text(HASHES.render(renamed), encoding="utf-8")
    problems = HASHES.check_tipi(raw_dir)
    assert len(problems) == 2
    assert problems[0].startswith("keys differ") and problems[1].startswith("n_sources")


def test_tipi_manifest_is_what_the_cached_pages_build() -> None:
    """Only where the pages `scripts/verify_ipi_tipi.py` cached are on disk (not committed)."""
    paths = {key: TIPI_RAW / row["cached_as"] for key, row in TIPI_MANIFEST["sources"].items()}
    missing = [key for key, path in paths.items() if not path.exists()]
    if missing:
        pytest.skip(f"raw pages not cached: {missing}")
    refetched = [
        key
        for key, path in paths.items()
        if hashlib.sha256(path.read_bytes()).hexdigest() != TIPI_RATES_SOURCES[key]["sha256"]
    ]
    if refetched:
        pytest.skip(f"the cache holds a later fetch of {refetched}; `--check` compares those")
    assert HASHES.build_tipi(TIPI_RAW) == TIPI_MANIFEST, "run `make planalto-tipi-hashes`"


def test_data_sources_carries_the_tipi_table_and_its_s_rows_name_the_same_fetch() -> None:
    text = (ROOT / "DATA_SOURCES.md").read_text(encoding="utf-8")
    assert HASHES.tipi_table(TIPI_MANIFEST) in text, (
        "paste `scripts/planalto_source_hashes.py --table --set tipi`"
    )
    s_rows = [ln for ln in text.splitlines() if ln.startswith(("| S19 |", "| S20 |", "| S21 |"))]
    assert len(s_rows) == len(TIPI_MANIFEST["sources"])
    for line, (key, row) in zip(s_rows, TIPI_MANIFEST["sources"].items(), strict=True):
        assert f"`{row['url']}`" in line, f"{line[:6]} is not the row of {key}"
        assert f"`{row['raw']['sha256'][:16]}`" in line
        assert "not reproducible" in line
        assert text.count(f"\n| `{key}` |") == 1, f"{key} has a second, ungated row"


# --- The interpreters the text hash was computed under ----------------------------------------


def test_interpreter_receipt_is_consistent_and_covers_every_page_of_both_manifests() -> None:
    pages = [f"corpus/{k}" for k in MANIFEST["sources"]]
    pages += [f"tipi/{k}" for k in TIPI_MANIFEST["sources"]]
    assert INTERPRETERS["pages"] == pages and INTERPRETERS["n_pages"] == len(pages)
    runs = INTERPRETERS["interpreters"]
    assert INTERPRETERS["n_interpreters"] == len(runs) >= 1
    assert INTERPRETERS["n_distinct_versions"] == len(
        {(r["implementation"], r["version"]) for r in runs}
    )
    for field in ("text_in_force", "token_stripped"):
        assert INTERPRETERS[f"interpreters_where_every_{field}_hash_is_the_manifest"] == sum(
            not r[f"{field}_differs_from_manifest"] for r in runs
        )
        for run in runs:
            assert run["pages_hashed"] == len(pages)
            assert set(run[f"{field}_differs_from_manifest"]) <= set(pages)
    # What the receipt is evidence of. If a rerun breaks this line an interpreter reads a page
    # differently: record that run, do not edit this one.
    assert INTERPRETERS["interpreters_where_every_text_in_force_hash_is_the_manifest"] == len(runs)


def test_interpreter_run_compares_each_page_with_its_manifest_in_a_process_of_its_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _page(_token(30))
    tipi_raw = _tipi_fixture(tmp_path, monkeypatch, {"decreto_1": ("D1.htm", page)})
    tipi_manifest = HASHES.build_tipi(tipi_raw)
    HASHES.TIPI_MANIFEST.write_text(HASHES.render(tipi_manifest), encoding="utf-8")
    corpus_raw = tmp_path / "corpus_raw"
    corpus_raw.mkdir()
    (corpus_raw / "l1.htm").write_bytes(page)
    recorded = {"name": "Lei 1", "url": HASHES.HOST + "ccivil_03/leis/l1.htm", "bytes": len(page)}
    recorded |= {"sha256": hashlib.sha256(page).hexdigest(), "fetched_on": "2026-01-01"}
    row = HASHES.entry(recorded, TEXT.page_hashes(page), None)
    row["text_in_force"] = {**row["text_in_force"], "sha256": "0" * 64}  # a planted mismatch
    corpus_manifest = tmp_path / "corpus_manifest.json"
    corpus_manifest.write_text(HASHES.render({"sources": {"l1": row}}), encoding="utf-8")
    monkeypatch.setattr(HASHES, "MANIFEST", corpus_manifest)

    report = HASHES.interpreters([sys.executable], corpus_raw, tipi_raw)
    assert report["pages"] == ["corpus/l1", "tipi/decreto_1"]
    (run,) = report["interpreters"]
    assert run["version"] == ".".join(str(part) for part in sys.version_info[:3])
    assert run["pages_hashed"] == 2
    assert run["text_in_force_differs_from_manifest"] == ["corpus/l1"]
    assert run["token_stripped_differs_from_manifest"] == []
    assert report["interpreters_where_every_text_in_force_hash_is_the_manifest"] == 0
    assert report["interpreters_where_every_token_stripped_hash_is_the_manifest"] == 1
    (tipi_raw / "D1.htm").unlink()
    with pytest.raises(SystemExit, match="not cached"):
        HASHES.interpreters([sys.executable], corpus_raw, tipi_raw)
