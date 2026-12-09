"""A recording commit that also moves a digest of the receipt printed elsewhere.

DECISIONS.md D144. Since D133 the paper's provenance table prints the first characters of the
SHA-256 of every file a generated part is read from, the CI receipt among them, so a commit that
records a run and leaves that table alone fails the gate that rebuilds it, and one that rebuilds
it differs from the green commit outside the recording paths (D138). `head_status` now reads
such a file in both trees. When the receipt's digest on the line that names the receipt is all
that moved in the paper table, the receipt and ledger input digests are all that moved in the
run-displacement packet, or only the input digests of the ledger, receipt, justification rows,
typed prose claims and displacement packet moved in the recursive readiness inventory, each the
digest of the input file the commit holds, the state is `recording_and_derived_since_green`. It is a state of its own, weaker than
`recording_only_since_green`, and the gate does not accept it unless told to.

What is planted here: each way that file can differ without being that, the orders in which a
chain can be recorded, and the gate. What is read from this tree: which committed files print
the receipt's digest, the commit that recorded a run under this rule, and the commit of D138
under its own receipt. The second way a recording moved a file outside the recording paths
(the strict-parsing consequences manifest, through the engine fingerprint a job log prints) is
held to its cause and is not repaired.

No test here fixes which observation is the latest (D092).
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest
import test_ci_chronology as chrono
import test_ci_receipt as base
from history import missing_history

ROOT = base.ROOT
ci = base.ci
_commit = base._commit
_obs = chrono._obs

HOLDER = "paper/generated/tab-provenance.tex"
STATE = "recording_and_derived_since_green"
# The commit that recorded the hosted run of the commit of D138, made before the reader of
# this file existed: the files `fetch` wrote and the provenance table, nothing else.
RECORDED_UNDER_THE_RULE = "f6411a2204db254b20ec549ae20e3bdea0e85e3f"
# The commit of D138: it recorded two runs, rebuilt the table, and carried a decision entry.
D138_COMMIT = "5986e38267214dfac3cc9a6a537e1fd9e2d9bc5a"
CONSEQUENCES = "data/manifests/strict_json_policy_consequences.json"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    base._git(path, "init", "-q", "-b", "main")
    return path


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[: ci.DIGEST_LENGTH]


def _receipt_row() -> str:
    """The row of the committed provenance table that names the receipt, as the paper wrote it."""
    rows = [
        line
        for line in (ROOT / HOLDER).read_text(encoding="utf-8").splitlines()
        if ci._names_the_receipt(line)
    ]
    assert len(rows) == 1, rows
    return rows[0]


def _table(receipt_text: str, *, makefile_digest: str = "5341fe916701") -> str:
    """A provenance table of three rows; the middle one is the committed receipt row with the
    digest of `receipt_text` in the place of the committed one."""
    committed = (ROOT / ci.RECEIPT).read_bytes()
    row = _receipt_row()
    was = ci.sha256_bytes(committed)[: ci.DIGEST_LENGTH]
    assert row.count(was) == 1
    return (
        f"l & \\cbcode{{Makefile}} & build commands & \\cbcode{{{makefile_digest}}} \\\\\n"
        + row.replace(was, _digest(receipt_text))
        + "\n"
        + "o & \\cbcode{README.md} & hand-written & \\cbcode{bba3069516c7} \\\\\n"
    )


def _recording(observations: list[dict], *, table: str | None | bool = True) -> tuple[dict, dict]:
    """The files of a recording commit and its receipt. `table` True rebuilds the provenance
    table from the receipt; False leaves the file as it is; a string is written as given."""
    receipt = {"observations": list(observations)}
    text = ci.dump(receipt)
    files: dict[str, str | None] = {ci.RECEIPT: text}
    files.update({f"{ci.EVIDENCE}/{o['commit']}/run.json": "{}\n" for o in observations})
    if table is True:
        files[HOLDER] = _table(text)
    elif table is not False:
        files[HOLDER] = table
    return files, receipt


def _content(repo: Path, n: int = 1) -> str:
    """A content commit whose table prints the digest of the receipt it holds."""
    held = repo / ci.RECEIPT
    text = held.read_text(encoding="utf-8") if held.is_file() else ci.dump({"observations": []})
    return _commit(
        repo, {"src/a.py": f"{n}\n", ci.RECEIPT: text, HOLDER: _table(text)}, f"content {n}"
    )


# ---------------------------------------------------------------------------------------------
# The state, and that it is not the strongest one
# ---------------------------------------------------------------------------------------------


def test_a_recording_that_rebuilds_the_table_has_a_state_of_its_own(repo: Path) -> None:
    c = _content(repo)
    files, receipt = _recording([_obs(c, True, 1)])
    r = _commit(repo, files, "record the green run of c; the table follows the receipt")
    status = ci.head_status(repo, receipt, r)
    assert status["state"] == STATE
    since = status["since_the_observed_ancestor"]
    assert since["paths_changed_outside_recording_paths"] == [HOLDER]
    assert since["n_paths_changed_outside_recording_paths"] == 1
    assert since["n_paths_changed_that_are_neither"] == 0
    assert since["receipt_digest_holders_changed"] == [
        {"path": HOLDER, "only_recording_input_digests_moved": True, "why_not": None}
    ]
    # Still no observation of the commit, and the report says so in the same words.
    assert status["has_an_observation_in_this_receipt"] is False
    assert status["not_an_observation"]
    assert status["commit_holds_the_receipt_read"] is True
    assert status["receipt_digest_printed_in_this_commit"] == [
        {
            "path": HOLDER,
            "lines_naming_the_receipt": 1,
            "prints_the_digest_of_this_commits_receipt": True,
        }
    ]


def _full_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _displacement_packet(
    receipt_text: str, ledger_text: str, *, script_digest: str = "0" * 64
) -> str:
    """A small input-provenance packet in the shape D273 writes: one input and digest a line."""
    return (
        "{\n"
        '  "inputs": {\n'
        f'    "ledger": "{ci.LEDGER}#sha256:{_full_digest(ledger_text)}",\n'
        f'    "receipt": "{ci.RECEIPT}#sha256:{_full_digest(receipt_text)}",\n'
        f'    "script": "scripts/ci_run_displacement.py#sha256:{script_digest}"\n'
        "  }\n"
        "}\n"
    )


def _recursive_readiness(
    receipt_text: str,
    ledger_text: str,
    justifications_text: str,
    claims_text: str,
    packet_text: str,
) -> str:
    """A small recursive-readiness input block in the shape the wave-20 artifact writes."""
    return (
        "{\n"
        '  "schema": "contabench.ci_recursive_conversion_readiness.v3",\n'
        '  "input_files": {\n'
        f'    "ledger": "{ci.LEDGER}#sha256:{_full_digest(ledger_text)}",\n'
        f'    "receipt": "{ci.RECEIPT}#sha256:{_full_digest(receipt_text)}",\n'
        f'    "justifications": "{ci.MERGED_RUN_JUSTIFICATIONS}#sha256:{_full_digest(justifications_text)}",\n'
        f'    "prose_claims": "{ci.PROSE_CLAIMS}#sha256:{_full_digest(claims_text)}",\n'
        f'    "run_displacement_operator_packet": "{ci.RUN_DISPLACEMENT_OPERATOR_PACKET}#sha256:{_full_digest(packet_text)}"\n'
        "  }\n"
        "}\n"
    )


def test_the_displacement_packet_may_move_only_the_receipt_and_ledger_input_digests(
    repo: Path,
) -> None:
    """D273's packet is an exact input-provenance follower. A recording may move its receipt
    and ledger hashes together; a change to any other input line is content."""
    receipt_0 = ci.dump({"observations": []})
    ledger_0 = '{"runs": []}\n'
    c = _commit(
        repo,
        {
            "src/a.py": "1\n",
            ci.RECEIPT: receipt_0,
            ci.LEDGER: ledger_0,
            ci.RUN_DISPLACEMENT_OPERATOR_PACKET: _displacement_packet(receipt_0, ledger_0),
        },
        "content",
    )
    receipt_1 = {"observations": [_obs(c, True, 1)]}
    receipt_text = ci.dump(receipt_1)
    ledger_1 = '{"runs": [{"id": 1}]}\n'
    files = {
        ci.RECEIPT: receipt_text,
        ci.LEDGER: ledger_1,
        f"{ci.EVIDENCE}/{c}/run.json": "{}\n",
        ci.RUN_DISPLACEMENT_OPERATOR_PACKET: _displacement_packet(receipt_text, ledger_1),
    }
    r = _commit(repo, files, "record; the packet input hashes follow")
    status = ci.head_status(repo, receipt_1, r)
    assert status["state"] == STATE
    holders = status["since_the_observed_ancestor"]["receipt_digest_holders_changed"]
    assert holders == [
        {
            "path": ci.RUN_DISPLACEMENT_OPERATOR_PACKET,
            "only_recording_input_digests_moved": True,
            "why_not": None,
        }
    ]

    c2 = _commit(repo, {"src/a.py": "2\n"}, "more content")
    receipt_2 = {"observations": [*receipt_1["observations"], _obs(c2, True, 2)]}
    receipt_text_2 = ci.dump(receipt_2)
    ledger_2 = '{"runs": [{"id": 1}, {"id": 2}]}\n'
    bad_packet = _displacement_packet(receipt_text_2, ledger_2, script_digest="1" + "0" * 63)
    r2 = _commit(
        repo,
        {
            ci.RECEIPT: receipt_text_2,
            ci.LEDGER: ledger_2,
            f"{ci.EVIDENCE}/{c2}/run.json": "{}\n",
            ci.RUN_DISPLACEMENT_OPERATOR_PACKET: bad_packet,
        },
        "record; the script input moved too",
    )
    status = ci.head_status(repo, receipt_2, r2)
    assert status["state"] == "content_since_green"
    holder = status["since_the_observed_ancestor"]["receipt_digest_holders_changed"][0]
    assert holder["only_recording_input_digests_moved"] is False
    assert "neither the receipt nor the run ledger" in holder["why_not"]


def test_the_recursive_inventory_may_move_only_the_recording_input_digests(repo: Path) -> None:
    receipt_0 = ci.dump({"observations": []})
    ledger_0 = '{"runs": []}\n'
    justifications = '{"justifications": []}\n'
    claims = '{"claims": []}\n'
    packet_0 = _displacement_packet(receipt_0, ledger_0)
    readiness_0 = _recursive_readiness(receipt_0, ledger_0, justifications, claims, packet_0)
    c = _commit(
        repo,
        {
            "src/a.py": "1\n",
            ci.RECEIPT: receipt_0,
            ci.LEDGER: ledger_0,
            ci.MERGED_RUN_JUSTIFICATIONS: justifications,
            ci.PROSE_CLAIMS: claims,
            ci.RUN_DISPLACEMENT_OPERATOR_PACKET: packet_0,
            ci.RECURSIVE_CONVERSION_READINESS: readiness_0,
        },
        "content",
    )
    receipt_1 = {"observations": [_obs(c, True, 1)]}
    receipt_text = ci.dump(receipt_1)
    ledger_1 = '{"runs": [{"id": 1}]}\n'
    packet_1 = _displacement_packet(receipt_text, ledger_1)
    readiness_1 = _recursive_readiness(receipt_text, ledger_1, justifications, claims, packet_1)
    files = {
        ci.RECEIPT: receipt_text,
        ci.LEDGER: ledger_1,
        f"{ci.EVIDENCE}/{c}/run.json": "{}\n",
        ci.RUN_DISPLACEMENT_OPERATOR_PACKET: packet_1,
        ci.RECURSIVE_CONVERSION_READINESS: readiness_1,
    }
    r = _commit(repo, files, "record; recursive input hashes follow")
    assert ci.receipt_digest_only(repo, c, r, ci.RECURSIVE_CONVERSION_READINESS) == {
        "path": ci.RECURSIVE_CONVERSION_READINESS,
        "only_recording_input_digests_moved": True,
        "why_not": None,
    }

    bad = _commit(
        repo,
        {ci.RECURSIVE_CONVERSION_READINESS: readiness_1.replace("v3", "v4")},
        "change readiness content",
    )
    holder = ci.receipt_digest_only(repo, c, bad, ci.RECURSIVE_CONVERSION_READINESS)
    assert holder["only_recording_input_digests_moved"] is False
    assert "names neither the receipt nor the run ledger" in holder["why_not"]


def test_the_state_is_not_accepted_unless_the_gate_is_told_to() -> None:
    assert STATE in ci.HEAD_STATES
    assert STATE not in ci.HEAD_STATES_ACCEPTED
    assert "Not accepted by default" in ci.HEAD_STATES[STATE]
    # The file is not made a recording path: a change to it is content unless it is read.
    assert not any(ci.is_recording_path(p) for p in ci.RECEIPT_DIGEST_HOLDERS)


def test_the_gate_refuses_the_state_by_default_and_passes_it_only_by_name(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    c = _content(repo)
    files, receipt = _recording([_obs(c, True, 1)])
    _commit(repo, files, "record")
    monkeypatch.setattr(ci, "ROOT", repo)
    monkeypatch.setattr(ci, "build_receipt", lambda _root: receipt)
    monkeypatch.setattr(ci, "render_observations_doc", lambda _receipt: "")
    assert ci.main(["head-status"]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == STATE
    assert ci.main(["head-check"]) == 1
    assert STATE in capsys.readouterr().err
    assert ci.main(["head-check", "--accept", "recording_only_since_green"]) == 1
    capsys.readouterr()
    assert ci.main(["head-check", "--accept", STATE]) == 0


def test_a_recording_that_leaves_the_table_alone_is_recording_only_and_is_shown_stale(
    repo: Path,
) -> None:
    """What step 3 of the chain asked for before D138: commit what `fetch` wrote and nothing
    else. The state is the strongest a head can have and the table prints the digest of the
    receipt of the commit before; the gate that rebuilds the table fails on such a commit."""
    c = _content(repo)
    files, receipt = _recording([_obs(c, True, 1)], table=False)
    r = _commit(repo, files, "record and rebuild nothing")
    status = ci.head_status(repo, receipt, r)
    assert status["state"] == "recording_only_since_green"
    (printed,) = status["receipt_digest_printed_in_this_commit"]
    assert printed["prints_the_digest_of_this_commits_receipt"] is False
    # The content commit before it printed its own.
    (before,) = ci.head_status(repo, {"observations": []}, c)[
        "receipt_digest_printed_in_this_commit"
    ]
    assert before["prints_the_digest_of_this_commits_receipt"] is True


# ---------------------------------------------------------------------------------------------
# Negative controls: each is a change to the same file that is not the receipt's digest moving
# ---------------------------------------------------------------------------------------------


def _planted(repo: Path, change, *, also: dict[str, str | None] | None = None) -> dict:
    """Record the green run of a content commit with the table `change` gives."""
    c = _content(repo)
    receipt = {"observations": [_obs(c, True, 1)]}
    text = ci.dump(receipt)
    files, _ = _recording(receipt["observations"], table=change(_table(text), text))
    files.update(also or {})
    r = _commit(repo, files, "record, with a planted table")
    return ci.head_status(repo, receipt, r)


def _refused(status: dict, why: str) -> None:
    assert status["state"] == "content_since_green", status["state"]
    assert status["state"] not in ci.HEAD_STATES_ACCEPTED
    since = status["since_the_observed_ancestor"]
    assert since["n_paths_changed_that_are_neither"] >= 1
    (holder,) = since["receipt_digest_holders_changed"]
    assert holder["only_recording_input_digests_moved"] is False
    assert why in holder["why_not"], holder["why_not"]


def test_a_digest_that_is_not_the_receipts_is_content(repo: Path) -> None:
    status = _planted(repo, lambda table, text: table.replace(_digest(text), "0" * 12))
    _refused(status, "more than the digest, or prints another digest")


def test_a_second_line_that_moved_is_content(repo: Path) -> None:
    status = _planted(repo, lambda table, _text: table.replace("5341fe916701", "5341fe916702"))
    _refused(status, "2 lines differ")


def test_a_line_added_or_removed_is_content(repo: Path) -> None:
    status = _planted(repo, lambda table, _text: table + "p & new row \\\\\n")
    _refused(status, "a line was added or removed")
    # (a second repository would be needed for the removal; the same branch of the reader)


def test_the_kind_changed_on_the_receipt_line_is_content(repo: Path) -> None:
    row = _receipt_row()
    kind = row.split(" & ")[2]
    status = _planted(repo, lambda table, _text: table.replace(kind, kind + " and typed"))
    _refused(status, "more than the digest")


def test_the_new_digest_on_a_line_that_does_not_name_the_receipt_is_content(repo: Path) -> None:
    """The receipt row is left stale and the right digest is put on the Makefile row: one line
    differs and it holds the receipt's digest, and it is not the receipt's line."""
    c = _content(repo)
    was = (repo / HOLDER).read_text(encoding="utf-8")
    receipt = {"observations": [_obs(c, True, 1)]}
    text = ci.dump(receipt)
    planted = was.replace("5341fe916701", _digest(text))
    files, _ = _recording(receipt["observations"], table=planted)
    r = _commit(repo, files, "record; the digest is on another row")
    _refused(ci.head_status(repo, receipt, r), "does not name the receipt")


def test_the_table_moved_and_the_receipt_did_not_is_content(repo: Path) -> None:
    c = _content(repo)
    receipt = {"observations": []}
    table = (repo / HOLDER).read_text(encoding="utf-8")
    row = _receipt_row().split(" & ")[2]
    r = _commit(repo, {HOLDER: table.replace(row, row + "!")}, "the table alone")
    status = ci.head_status(repo, {"observations": [_obs(c, True, 1)]}, r)
    _refused(status, "the receipt did not move")
    assert receipt["observations"] == []


def test_the_table_deleted_or_first_added_is_content(repo: Path) -> None:
    c = _content(repo)
    files, receipt = _recording([_obs(c, True, 1)], table=None)
    r = _commit(repo, files, "record and delete the table")
    _refused(ci.head_status(repo, receipt, r), "one of the two trees only")


def test_a_right_table_beside_any_other_change_is_content(repo: Path) -> None:
    """The table moved exactly as a recording moves it and a source file moved too."""
    c = _content(repo)
    files, receipt = _recording([_obs(c, True, 1)])
    files["src/a.py"] = "2\n"
    r = _commit(repo, files, "record, and change a source file")
    status = ci.head_status(repo, receipt, r)
    assert status["state"] == "content_since_green"
    since = status["since_the_observed_ancestor"]
    assert since["receipt_digest_holders_changed"][0]["only_recording_input_digests_moved"] is True
    assert since["n_paths_changed_that_are_neither"] == 1


def test_another_generated_file_is_not_read_as_derived(repo: Path) -> None:
    """Only the listed file is read. A file beside it that a decision entry moves (the evidence
    matrix prints the digest of ISSUES.md) is content, whatever moved it."""
    c = _content(repo)
    files, receipt = _recording([_obs(c, True, 1)])
    files["paper/generated/tab-evidence-matrix.tex"] = "x\n"
    r = _commit(repo, files, "record; another generated file moves")
    status = ci.head_status(repo, receipt, r)
    assert status["state"] == "content_since_green"
    assert status["since_the_observed_ancestor"]["n_paths_changed_that_are_neither"] == 1


# ---------------------------------------------------------------------------------------------
# Order
# ---------------------------------------------------------------------------------------------


def test_the_state_does_not_depend_on_how_the_recording_was_split_into_commits(
    repo: Path,
) -> None:
    """One commit, or the files `fetch` wrote in one and the table in the next: the head is
    compared with the green commit, not with its parent. The commit in between is the stale
    one."""
    c = _content(repo)
    files, receipt = _recording([_obs(c, True, 1)], table=False)
    first = _commit(repo, files, "what fetch wrote")
    second = _commit(repo, {HOLDER: _table(ci.dump(receipt))}, "the table")
    assert ci.head_status(repo, receipt, first)["state"] == "recording_only_since_green"
    assert ci.head_status(repo, receipt, second)["state"] == STATE


def test_a_chain_of_such_commits_is_extended_one_link_at_a_time_and_never_closes(
    repo: Path,
) -> None:
    c = _content(repo)
    seen = [_obs(c, True, 1)]
    files, receipt_1 = _recording(seen)
    r1 = _commit(repo, files, "record c")
    seen = [*seen, _obs(r1, True, 2)]
    files, receipt_2 = _recording(seen)
    r2 = _commit(repo, files, "record r1")
    for sha, receipt in ((r1, receipt_1), (r2, receipt_2)):
        status = ci.head_status(repo, receipt, sha)
        assert status["state"] == STATE
        assert status["has_an_observation_in_this_receipt"] is False
        assert sha not in {o["commit"] for o in receipt["observations"]}
    # Read with the later receipt the first link is observed; the last one never is.
    assert ci.head_status(repo, receipt_2, r1)["state"] == "observed_green"
    assert (
        ci.head_status(repo, receipt_2, r2)["since_the_observed_ancestor"]["observed_commit"] == r1
    )


def test_two_recordings_with_no_run_of_the_first_are_compared_with_the_green_commit(
    repo: Path,
) -> None:
    """The first recording commit is never run; a second records another commit's run. The
    table went through two digests and the comparison is of the two ends."""
    c = _content(repo)
    side = _obs("f" * 40, True, 9)
    files, _ = _recording([_obs(c, True, 1)])
    _commit(repo, files, "record c")
    files, receipt = _recording([_obs(c, True, 1), side])
    r2 = _commit(repo, files, "record a run of a commit that is not in this history")
    real = ci._is_ancestor
    try:
        ci._is_ancestor = lambda root, older, newer: older != "f" * 40 and real(root, older, newer)
        status = ci.head_status(repo, receipt, r2)
    finally:
        ci._is_ancestor = real
    assert status["state"] == STATE
    assert status["since_the_observed_ancestor"]["observed_commit"] == c
    assert status["since_the_observed_ancestor"]["n_commits_since"] == 2


def test_a_recording_commit_observed_red_is_not_stepped_over_by_a_right_table(
    repo: Path,
) -> None:
    c = _content(repo)
    seen = [_obs(c, True, 1)]
    files, _ = _recording(seen)
    r1 = _commit(repo, files, "record c")
    seen = [*seen, _obs(r1, False, 2)]
    files, receipt = _recording(seen)
    r2 = _commit(repo, files, "record the red run of r1")
    status = ci.head_status(repo, receipt, r2)
    assert status["state"] == "last_observed_ancestor_not_green"


def test_a_merge_of_two_green_commits_is_content_whatever_the_table_prints(repo: Path) -> None:
    c = _content(repo)
    base._git(repo, "checkout", "-q", "-b", "side")
    side = _commit(repo, {"src/b.py": "1\n"}, "side content")
    base._git(repo, "checkout", "-q", "main")
    main = _commit(repo, {"src/c.py": "1\n"}, "main content")
    base._git(repo, "merge", "-q", "--no-ff", "-m", "merge", "side")
    files, receipt = _recording([_obs(side, True, 1), _obs(main, True, 2)])
    r = _commit(repo, files, "record both")
    status = ci.head_status(repo, receipt, r)
    assert status["state"] == "content_since_green"
    assert status["since_the_observed_ancestor"] is None
    assert c not in {o["commit"] for o in receipt["observations"]}


# ---------------------------------------------------------------------------------------------
# This tree
# ---------------------------------------------------------------------------------------------

_TEXT_SUFFIXES = {".md", ".json", ".jsonl", ".tex", ".py", ".txt", ".yml", ".yaml", ".toml", ".csv"}
_NOT_SEARCHED = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache"}


def _files_printing(needle: str) -> set[str]:
    found = set()
    for path in ROOT.rglob("*"):
        rel = path.relative_to(ROOT)
        if _NOT_SEARCHED & set(rel.parts) or path.suffix not in _TEXT_SUFFIXES:
            continue
        if not path.is_file() or ci.is_recording_path(rel.as_posix()):
            continue
        try:
            if needle in path.read_text(encoding="utf-8"):
                found.add(rel.as_posix())
        except UnicodeDecodeError:
            continue
    return found


def test_the_listed_files_are_the_only_ones_that_print_the_receipts_digest() -> None:
    """D138 was found by the integrator and by no lane: two lanes had each added a file that
    follows the receipt, and the lane that made a recording commit had neither. A file added
    later that prints the receipt's digest fails here, in the lane that adds it."""
    digest = ci.sha256_bytes((ROOT / ci.RECEIPT).read_bytes())
    found = _files_printing(digest[: ci.DIGEST_LENGTH])
    assert found == set(ci.RECEIPT_DIGEST_HOLDERS), sorted(found)
    row = _receipt_row()
    assert row.count(digest[: ci.DIGEST_LENGTH]) == 1
    # No file prints a digest of the table or of a listed holder except the deliberate
    # follower chain: the displacement packet and recursive readiness inventory print the
    # ledger digest as an input hash, and the readiness inventory prints the displacement
    # packet digest because the undecided owner packet is one of its inputs. Nothing else does.
    for rel in (ci.OBSERVATIONS_DOC, ci.LEDGER, *ci.RECEIPT_DIGEST_HOLDERS):
        other = ci.sha256_bytes((ROOT / rel).read_bytes())[: ci.DIGEST_LENGTH]
        if rel == ci.LEDGER:
            expected = {
                ci.RUN_DISPLACEMENT_OPERATOR_PACKET,
                ci.RECURSIVE_CONVERSION_READINESS,
                ci.TEMPORARY_ROWS_DECISION_PACKET,
            }
        elif rel == ci.RUN_DISPLACEMENT_OPERATOR_PACKET:
            expected = {ci.RECURSIVE_CONVERSION_READINESS, ci.TEMPORARY_ROWS_DECISION_PACKET}
        elif rel == ci.RECURSIVE_CONVERSION_READINESS:
            expected = {ci.TEMPORARY_ROWS_DECISION_PACKET}
        else:
            expected = set()
        assert _files_printing(other) == expected, rel


def _in_this_clone(sha: str) -> None:
    present = subprocess.run(
        ["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=ROOT, capture_output=True
    )
    if present.returncode != 0:
        missing_history(f"commit {sha[:12]} is not in this clone")


def test_the_commit_that_recorded_under_the_rule_has_the_state_and_no_run_of_its_own_then() -> None:
    """Read from git and the receipt that commit holds. It was made with the files `fetch` wrote
    and the rebuilt table; under its own receipt it is not observed, and the state it has is the
    one the default gate refuses."""
    if not (ROOT / ".git").exists():
        return
    _in_this_clone(RECORDED_UNDER_THE_RULE)
    held = chrono._receipt_committed_at(RECORDED_UNDER_THE_RULE)
    assert held is not None
    status = ci.head_status(ROOT, held, RECORDED_UNDER_THE_RULE)
    assert status["state"] == STATE
    assert status["commit_holds_the_receipt_read"] is True
    assert status["has_an_observation_in_this_receipt"] is False
    since = status["since_the_observed_ancestor"]
    assert since["observed_commit"] == D138_COMMIT
    assert since["paths_changed_outside_recording_paths"] == [HOLDER]
    assert RECORDED_UNDER_THE_RULE not in {o["commit"] for o in held["observations"]}
    (printed,) = status["receipt_digest_printed_in_this_commit"]
    assert printed["prints_the_digest_of_this_commits_receipt"] is True


def test_the_commit_of_d138_is_content_under_the_rule_too() -> None:
    """D138's commit carried a decision entry, so its table moved in three rows (the issue log
    and the closure matrix with the receipt). The reader does not pass it: a recording that
    needs a sentence is a content commit, as before."""
    if not (ROOT / ".git").exists():
        return
    _in_this_clone(D138_COMMIT)
    held = chrono._receipt_committed_at(D138_COMMIT)
    assert held is not None
    status = ci.head_status(ROOT, held, D138_COMMIT)
    assert status["state"] == "content_since_green"
    since = status["since_the_observed_ancestor"]
    (holder,) = since["receipt_digest_holders_changed"]
    assert holder["path"] == HOLDER
    assert holder["only_recording_input_digests_moved"] is False
    assert "lines differ" in holder["why_not"]
    assert CONSEQUENCES in since["paths_changed_outside_recording_paths"]
    assert "DECISIONS.md" in since["paths_changed_outside_recording_paths"]


def test_the_consequences_manifest_follows_the_receipt_through_a_log_line_and_not_a_digest() -> (
    None
):
    """The second file D138 rebuilt holds no digest of the receipt. It lists the files that
    print the engine fingerprint, and the receipt prints it wherever a stored job log's
    `gold-check` line does. So the manifest moves at the first recording of a run on a new
    engine and not at the next one; D144 leaves it as it is, and this holds the cause."""
    manifest = json.loads((ROOT / CONSEQUENCES).read_text(encoding="utf-8"))
    files = manifest["reversal"]["hash_holders"]["files"]
    engine = json.loads((ROOT / "data/manifests/gold_hashes.json").read_text(encoding="utf-8"))[
        "engine"
    ]["sha256"]
    receipt = (ROOT / ci.RECEIPT).read_text(encoding="utf-8")
    lines = [ln for ln in receipt.splitlines() if engine[:12] in ln]
    assert all(ln.lstrip().startswith('"gold_check_line"') for ln in lines)
    assert engine not in receipt
    # Listed exactly when a stored run was of this engine.
    assert (ci.RECEIPT in files) == bool(lines)
    if ci.RECEIPT in files:
        assert files[ci.RECEIPT]["follows"] == ["engine_fingerprint"]
        assert files[ci.RECEIPT]["through"] == "the hash itself"
    digest = ci.sha256_bytes((ROOT / ci.RECEIPT).read_bytes())
    assert digest[: ci.DIGEST_LENGTH] not in (ROOT / CONSEQUENCES).read_text(encoding="utf-8")
    assert CONSEQUENCES not in ci.RECEIPT_DIGEST_HOLDERS


def test_the_protocol_and_issue_16_say_what_the_state_is_and_what_it_is_not() -> None:
    protocol = (ROOT / "docs/CI_RECEIPT.md").read_text(encoding="utf-8")
    section = base._issue_16()
    for rel in ci.RECEIPT_DIGEST_HOLDERS:
        assert f"`{rel}`" in protocol, rel
    assert f"`{STATE}`" in protocol
    assert f"`{STATE}`" in section
    assert "D144" in section and "D144" in protocol
    assert "tests/test_ci_recording_derived.py" in section
    assert f"`{CONSEQUENCES}`" in protocol
    assert "gold_check_line" in protocol
    # Neither says the new state is accepted: the default set is the one of D103.
    assert set(ci.HEAD_STATES_ACCEPTED) == {"observed_green", "recording_only_since_green"}
    accepted_line = re.search(r"exits 0 on ([^.]*)\.", protocol)
    assert accepted_line and STATE not in accepted_line.group(1)
