"""Lane-local statements of `DECISIONS.md` entries are not read as statements about the
integrated tree (D146).

The wave-6 verifier (N6) found the title of D130, "No Gold Hash Moves", true of its lane and
false of the merged tree, where D131 moved four families. Entries are not edited.
`scripts/decision_scope.py` generates the context instead: where each entry arrived from, and
what the committed gold manifests say moved between a lane's base and the next entry written
on the line.

Three kinds of test. The reading rules on text. A small git repository built here, with two
lanes of which one moves a gold hash and the other says none moved: the hazard is found, an
edited entry is refused, and the index of a commit is the index that commit can carry. And the
tree itself: the committed index is a rebuild, and D130 reads as the verifier read it.

No model call, no network, no `test_frozen` item.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from history import missing_history

ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location(
    "decision_scope", ROOT / "scripts" / "decision_scope.py"
)
ds = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ds)

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


# --------------------------------------------------------------------------- reading rules


def test_entries_are_cut_at_their_headings_and_keep_file_order():
    text = (
        "# Log\n\nintro\n\n## 2026-01-01 — D001: First; No Gold Moved\n\n- a\n\n"
        "### not an entry\n\n## 2026-01-02 — D002: Second\n\n- b\n"
    )
    entries = ds.parse_entries(text)
    assert [e["id"] for e in entries] == ["D001", "D002"]
    assert entries[0]["body"] == "- a\n\n### not an entry"
    assert entries[1]["title"] == "Second"


@pytest.mark.parametrize(
    ("title", "want"),
    [
        ("X; No Gold Hash Moves; Y", [("No Gold Hash Moves", "hash")]),
        ("X; no gold hashes moved", [("no gold hashes moved", "hash")]),
        ("X, No Gold Moved, No Model Call", [("No Gold Moved", "unqualified")]),
        ("X; No Gold Changed", [("No Gold Changed", "unqualified")]),
        ("X; No Gold Moves", [("No Gold Moves", "unqualified")]),
        # A value, a fact or a file is not a hash: the index reads hashes and says nothing.
        ("X; No Gold Value, Fact or Prompt Moves", [("No Gold Value", "other")]),
        ("X; No Gold File Changed", [("No Gold File Changed", "other")]),
        ("X; No Gold", [("No Gold", "other")]),
        ("Gold moved; Nothing Else", []),
        ("X; No Golden Rule", []),
    ],
)
def test_a_title_phrase_on_gold_is_classified_by_what_it_names(title, want):
    got = [(c["phrase"], c["kind"]) for c in ds.title_gold_claims(title)]
    assert got == want


def test_fingerprint_tokens_are_the_hex_after_the_word_and_nothing_else():
    text = (
        "engine fingerprint 2cf656f1994b → fba172913050 (`data/manifests/gold_hashes.json`). "
        "A hash elsewhere 0123456789abcdef is not one. Fingerprint abc is too short; "
        "the fingerprint moved to `aaaaaaaaaaaaaaaaaaaaaaaa`. commit 1234567 no."
    )
    assert ds.fingerprint_tokens(text) == [
        "2cf656f1994b",
        "fba172913050",
        "aaaaaaaaaaaaaaaaaaaaaaaa",
    ]


def test_the_lane_is_named_from_the_merge_subject():
    assert ds.lane_name("Merge contabench-wave6/legal-l1-struck-note-parser (renumbered D130)") == (
        "legal-l1-struck-note-parser"
    )
    assert ds.lane_name("Merge remote-tracking branch 'origin/contabench-wave0/docs' into x") == (
        "docs"
    )
    assert ds.lane_name("Merge infra-ci-replay: lockfile, CI") == "infra-ci-replay"
    assert ds.lane_name("An ordinary subject") is None


def _lane_row(**over):
    none = {k: {"dev": [], "val_cal": []} for k in ds.HASH_KINDS}
    some = {**none, "gold_sha256": {"dev": ["T6"], "val_cal": ["T6"]}}
    row = {
        "id": "D900",
        "arrival": {"kind": "lane", "next_line_entry": "D901"},
        "title_gold_claims": [{"phrase": "No Gold Hash Moves", "kind": "hash"}],
        "fingerprints_quoted": [],
        "gold_moved": {"on_the_lane": none, "base_to_next_line_entry": some},
    }
    row.update(over)
    return row, none, some


def test_a_hazard_needs_a_lane_a_claim_about_hashes_and_a_move():
    row, none, some = _lane_row()
    assert [h["kind"] for h in ds.hazards_for(row)] == [ds.HAZARD_TITLE_GOLD]
    # Nothing moved before the next line entry: the title is true of both trees.
    quiet, _, _ = _lane_row(gold_moved={"on_the_lane": none, "base_to_next_line_entry": none})
    assert ds.hazards_for(quiet) == []
    # The lane's own manifest moved: a different finding, about the lane itself.
    own, _, _ = _lane_row(gold_moved={"on_the_lane": some, "base_to_next_line_entry": some})
    assert [h["kind"] for h in ds.hazards_for(own)] == [ds.HAZARD_TITLE_GOLD_LANE]
    # A claim about gold values is not read against hashes.
    value, _, _ = _lane_row(title_gold_claims=[{"phrase": "No Gold Value", "kind": "other"}])
    assert ds.hazards_for(value) == []
    # A line entry speaks of its own tree.
    line, _, _ = _lane_row(arrival={"kind": "line"})
    assert ds.hazards_for(line) == []
    # A lane with no line entry after it: nothing to compare with, so nothing is said.
    open_, _, _ = _lane_row(
        arrival={"kind": "lane", "next_line_entry": None},
        gold_moved={"on_the_lane": none, "base_to_next_line_entry": None},
    )
    assert ds.hazards_for(open_) == []


def test_a_quoted_fingerprint_is_a_hazard_only_when_neither_the_base_nor_the_next_tree_has_it():
    def tok(base, tip, nxt):
        return {"token": "f" * 12, "at_base": base, "at_lane_tip": tip, "at_next_line_entry": nxt}

    for flags, want in [
        ((False, True, False), [ds.HAZARD_FINGERPRINT]),  # the lane's "after" value
        ((False, False, False), [ds.HAZARD_FINGERPRINT]),  # of no tree read
        ((True, False, False), []),  # the "before" value
        ((False, True, True), []),  # the lane's value survived the merge
    ]:
        _, none, _ = _lane_row()
        row, _, _ = _lane_row(
            title_gold_claims=[],
            fingerprints_quoted=[tok(*flags)],
            gold_moved={"on_the_lane": none, "base_to_next_line_entry": none},
        )
        assert [h["kind"] for h in ds.hazards_for(row)] == want, flags


# --------------------------------------------------------------------------- a built history


def _git(repo: Path, *args: str, check: bool = True) -> str:
    env = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
        "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_SYSTEM": "/dev/null",
        "PATH": "/usr/bin:/bin:/usr/local/bin",
        "HOME": str(repo),
    }
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args],
        capture_output=True,
        text=True,
        env=env,
        check=check,
    )
    return done.stdout.strip()


def _manifest(engine: str, t6: str) -> str:
    fam = {
        "T1": {"gold_sha256": "g1", "inputs_sha256": "i1", "items_sha256": "m1"},
        "T6": {"gold_sha256": t6, "inputs_sha256": "i6", "items_sha256": "m6"},
    }
    return json.dumps(
        {"engine": {"sha256": engine}, "splits": {"dev": {"families": fam}}}, sort_keys=True
    )


def _entry(n: int, title: str, body: str = "- **Decision:** x") -> str:
    return f"## 2026-01-0{n} — D00{n}: {title}\n\n{body}\n\n"


E_BASE = "a" * 64
E_QUIET = "b" * 64
E_MOVER = "c" * 64
E_MERGED = "d" * 64


def _write(repo: Path, decisions: str | None = None, manifest: str | None = None) -> None:
    if decisions is not None:
        (repo / "DECISIONS.md").write_text(decisions, encoding="utf-8")
    if manifest is not None:
        path = repo / ds.GOLD
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(manifest, encoding="utf-8")


@pytest.fixture
def history(tmp_path):
    """A line with one entry; a quiet lane and a lane that moves T6; both merged.

    The quiet lane's entry says "No Gold Hash Moves" and quotes its own fingerprint, as D130
    does. No line entry follows the merges yet.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "line")
    head = "# Log\n\n"
    d1 = _entry(1, "Start")
    _write(repo, head + d1, _manifest(E_BASE, "g6"))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "D001")

    d2 = _entry(
        2,
        "A Parser Fix; No Gold Hash Moves",
        f"- engine fingerprint {E_BASE[:12]} → {E_QUIET[:12]} (the manifest).",
    )
    _git(repo, "checkout", "-q", "-b", "wave/quiet")
    _write(repo, head + d1 + d2, _manifest(E_QUIET, "g6"))
    _git(repo, "commit", "-q", "-am", "quiet lane")

    d3 = _entry(3, "Citations Narrowed; T6 Gold Hash Moves")
    _git(repo, "checkout", "-q", "-b", "wave/mover", "line")
    _write(repo, head + d1 + d3, _manifest(E_MOVER, "g6-moved"))
    _git(repo, "commit", "-q", "-am", "mover lane")

    _git(repo, "checkout", "-q", "line")
    _git(repo, "merge", "-q", "--no-ff", "-m", "Merge contabench-wave9/quiet (D002)", "wave/quiet")
    # The second merge conflicts in both files, as lanes do; resolved as the union.
    # It is started with the identity of every other command here: on a machine with no
    # git identity (a hosted runner) a merge started without one stops before it begins,
    # and the commit below is then an ordinary commit with one parent (D157).
    _git(repo, "merge", "-q", "--no-ff", "--no-commit", "wave/mover", check=False)
    assert (repo / ".git" / "MERGE_HEAD").exists(), "the second merge did not begin"
    _write(repo, head + d1 + d2 + d3, _manifest(E_MERGED, "g6-moved"))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Merge contabench-wave9/mover (D003)")
    return repo, head + d1 + d2 + d3


@needs_git
def test_before_a_line_entry_follows_the_merges_nothing_is_said_about_the_lanes(history):
    repo, _ = history
    index = ds.build(repo)
    kinds = {r["id"]: r["arrival"]["kind"] for r in index["entries"]}
    assert kinds == {"D001": "line", "D002": "lane", "D003": "lane"}
    assert index["counts"]["lane_entries_with_no_line_entry_after_them"] == 2
    assert index["reading_hazards"] == []
    quiet = index["entries"][1]
    assert quiet["arrival"]["lane"] == "quiet"
    assert quiet["gold_moved"]["base_to_next_line_entry"] is None


@needs_git
def test_the_title_of_the_quiet_lane_is_a_hazard_once_the_line_has_the_other_lane(history):
    repo, text = history
    _write(repo, text + _entry(4, "Integration"))
    index = ds.build(repo)
    quiet, mover = index["entries"][1], index["entries"][2]

    # True of the lane, as written.
    assert not ds.any_moved(quiet["gold_moved"]["on_the_lane"])
    assert quiet["engine_fingerprint"]["lane_tip"] == E_QUIET
    # Not true of the tree the integration entry was written in.
    assert quiet["gold_moved"]["base_to_next_line_entry"]["gold_sha256"] == {"dev": ["T6"]}
    assert quiet["engine_fingerprint"]["next_line_entry"] == E_MERGED
    assert quiet["arrival"]["next_line_entry"] == "D004"

    assert index["reading_hazards"] == [
        {"id": "D002", "kind": ds.HAZARD_TITLE_GOLD, "phrase": "No Gold Hash Moves"},
        {"id": "D002", "kind": ds.HAZARD_FINGERPRINT, "token": E_QUIET[:12]},
    ]
    # The lane that moved the hash and said so is no hazard.
    assert ds.any_moved(mover["gold_moved"]["on_the_lane"])
    assert [h for h in index["reading_hazards"] if h["id"] == "D003"] == []
    # The base value the quiet entry quotes as "before" is recognised as the base's.
    before = quiet["fingerprints_quoted"][0]
    assert before["token"] == E_BASE[:12] and before["at_base"]

    page = ds.render(index)
    assert '| D002 | `quiet` | title says "No Gold Hash Moves" |' in page
    assert "`gold_sha256` moved for `T6` (every split)" in page


@needs_git
def test_the_index_written_before_a_commit_is_the_index_of_that_commit(history):
    """No recursion: the commit that carries a line entry can carry its own index."""
    repo, text = history
    _write(repo, text + _entry(4, "Integration"))
    before = ds.dumps(ds.build(repo))
    (repo / ds.OUT_JSON).write_text(before, encoding="utf-8")
    (repo / "docs").mkdir()
    (repo / ds.OUT_MD).write_text(ds.render(json.loads(before)), encoding="utf-8")
    assert ds.check(repo) == ([], "history")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "D004")
    assert ds.dumps(ds.build(repo)) == before
    assert ds.check(repo) == ([], "history")

    # A later commit on the line that moves the manifest again does not move the index: the
    # comparison is with the tree of the next line entry, not with the head.
    _write(repo, manifest=_manifest("e" * 64, "g6-again"))
    _git(repo, "commit", "-q", "-am", "later")
    assert ds.dumps(ds.build(repo)) == before


@needs_git
def test_an_entry_edited_after_it_arrived_is_refused_until_it_is_on_record(history, monkeypatch):
    repo, text = history
    _write(repo, text + _entry(4, "Integration"))
    _git(repo, "commit", "-q", "-am", "D004")
    edited = text.replace("No Gold Hash Moves", "No Gold Hash Moves on This Lane")
    assert edited != text
    _write(repo, edited + _entry(4, "Integration"))
    index = ds.build(repo)
    assert index["changed_since_arrival_not_on_record"] == {"D002": ["heading"]}
    # Rebuilding does not launder the edit: the files are current and the check still fails.
    (repo / ds.OUT_JSON).write_text(ds.dumps(index), encoding="utf-8")
    (repo / "docs").mkdir()
    (repo / ds.OUT_MD).write_text(ds.render(index), encoding="utf-8")
    problems, depth = ds.check(repo)
    assert depth == "history"
    assert len(problems) == 1 and "D002" in problems[0] and "CHANGED_ON_RECORD" in problems[0]
    # On record for the heading only: a body edit of the same entry is still refused.
    monkeypatch.setitem(ds.CHANGED_ON_RECORD, "D002", ("heading",))
    assert ds.build(repo)["changed_since_arrival_not_on_record"] == {}
    _write(repo, (edited + _entry(4, "Integration")).replace("(the manifest)", "(a manifest)"))
    assert ds.build(repo)["changed_since_arrival_not_on_record"] == {"D002": ["heading", "body"]}


@needs_git
def test_a_tree_without_history_is_checked_on_its_text_and_says_so(history, tmp_path):
    repo, text = history
    _write(repo, text + _entry(4, "Integration"))
    index = ds.build(repo)
    copy = tmp_path / "copy"
    (copy / "docs").mkdir(parents=True)
    (copy / "data" / "manifests").mkdir(parents=True)
    (copy / "DECISIONS.md").write_text(text + _entry(4, "Integration"), encoding="utf-8")
    (copy / ds.OUT_JSON).write_text(ds.dumps(index), encoding="utf-8")
    (copy / ds.OUT_MD).write_text(ds.render(index), encoding="utf-8")
    with pytest.raises(ds.HistoryUnavailable):
        ds.build(copy)
    assert ds.check(copy) == ([], "text_only")
    # An entry the index does not list is seen without history too.
    with (copy / "DECISIONS.md").open("a", encoding="utf-8") as fh:
        fh.write(_entry(5, "Later; No Gold Moved"))
    problems, depth = ds.check(copy)
    assert depth == "text_only" and len(problems) == 1
    # And a page that is not the rendering of the index.
    (copy / "DECISIONS.md").write_text(text + _entry(4, "Integration"), encoding="utf-8")
    (copy / ds.OUT_MD).write_text(ds.render(index).replace("D002", "D003"), encoding="utf-8")
    problems, _ = ds.check(copy)
    assert len(problems) == 1 and ds.OUT_MD in problems[0]


# --------------------------------------------------------------------------- this tree


@pytest.fixture(scope="module")
def tree_index():
    if not (ROOT / ".git").exists():
        pytest.skip("this tree is a copy without .git; the text-only check runs below")
    try:
        return ds.build(ROOT)
    except ds.HistoryUnavailable as exc:
        missing_history(f"decision scope needs the full history ({exc})")


def test_the_committed_index_and_page_are_of_this_tree(tree_index):
    assert (ROOT / ds.OUT_JSON).read_text(encoding="utf-8") == ds.dumps(tree_index), (
        "run make decision-scope"
    )
    assert (ROOT / ds.OUT_MD).read_text(encoding="utf-8") == ds.render(tree_index)
    assert ds.check(ROOT) == ([], "history")


def test_the_committed_index_lists_the_entries_as_they_read():
    """Runs in a copy without `.git` too: the part of the check that needs no history."""
    stored = json.loads((ROOT / ds.OUT_JSON).read_text(encoding="utf-8"))
    entries = ds.parse_entries((ROOT / "DECISIONS.md").read_text(encoding="utf-8"))
    assert [r["id"] for r in stored["entries"]] == [e["id"] for e in entries]
    for row, entry in zip(stored["entries"], entries, strict=True):
        want = ds.text_fields(entry)
        assert row["title_sha256"] == want["title_sha256"], row["id"]
        assert row["title_gold_claims"] == want["title_gold_claims"], row["id"]
        assert [t["token"] for t in row["fingerprints_quoted"]] == want["fingerprints_quoted"]
    assert (ROOT / ds.OUT_MD).read_text(encoding="utf-8") == ds.render(stored)


def test_no_entry_differs_from_its_arrival_but_those_on_record(tree_index):
    assert tree_index["changed_since_arrival_not_on_record"] == {}
    assert set(tree_index["changed_since_arrival"]) <= set(ds.CHANGED_ON_RECORD)


def test_d130_reads_as_the_wave6_verifier_read_it(tree_index):
    """N6: the title is the lane's; on the merged tree the families D131 moved had moved."""
    rows = {r["id"]: r for r in tree_index["entries"]}
    d130, d131, d134 = rows["D130"], rows["D131"], rows["D134"]
    assert d130["arrival"]["kind"] == d131["arrival"]["kind"] == "lane"
    assert d134["arrival"]["kind"] == "line"
    assert d130["arrival"]["next_line_entry"] == "D134"
    assert d130["arrival"]["base"] == d131["arrival"]["base"]
    assert [c["kind"] for c in d130["title_gold_claims"]] == ["hash"]

    assert not ds.any_moved(d130["gold_moved"]["on_the_lane"])
    merged = d130["gold_moved"]["base_to_next_line_entry"]["gold_sha256"]
    assert all(merged.values()), "a gold hash moved in every split before D134"
    # What moved is what the D131 lane moved, and D134 names each of those families.
    assert merged == d131["gold_moved"]["on_the_lane"]["gold_sha256"]
    d134_text = next(
        e
        for e in ds.parse_entries((ROOT / "DECISIONS.md").read_text(encoding="utf-8"))
        if e["id"] == "D134"
    )["body"]
    for families in merged.values():
        for family in families:
            assert f"`{family}`" in d134_text

    kinds = [h["kind"] for h in tree_index["reading_hazards"] if h["id"] == "D130"]
    assert kinds == [ds.HAZARD_TITLE_GOLD, ds.HAZARD_FINGERPRINT]
    # The fingerprint D130 states is its lane tip's and was never the merged tree's.
    quoted = {t["token"]: t for t in d130["fingerprints_quoted"]}
    after = next(t for t in quoted.values() if not t["at_base"])
    assert after["at_lane_tip"] and not after["at_next_line_entry"]
    assert d130["engine_fingerprint"]["lane_tip"].startswith(after["token"])
    # D131 said its hashes moved: no hazard.
    assert [h for h in tree_index["reading_hazards"] if h["id"] == "D131"] == []


def test_every_hazard_is_on_the_page_beside_what_the_trees_say(tree_index):
    page = (ROOT / ds.OUT_MD).read_text(encoding="utf-8")
    section = page.split("## Reading hazards")[1].split("## Entries changed")[0]
    for hazard in tree_index["reading_hazards"]:
        said = hazard.get("phrase") or hazard["token"]
        assert any(
            line.startswith(f"| {hazard['id']} |") and said in line for line in section.splitlines()
        ), hazard
    assert tree_index["counts"]["reading_hazards"] == len(tree_index["reading_hazards"])
