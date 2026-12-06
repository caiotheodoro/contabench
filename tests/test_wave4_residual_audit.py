"""Residuals of the wave-4 verification, each held by a test (DECISIONS.md D104).

Five things. The lane heads of wave 4 that failed hosted CI and are in this branch's history
are observations of the receipt, not ledger rows only. The two contexts in which the wave-4
verifier reported that an authorization line grants although hidden are compared with what
GitHub returned for them: the line is a paragraph of its own there, and the reader and the page
agree. The three reviewer-rule plantings that only a byte gate caught get a test that states
the rule. Every line of a Planalto excerpt of the corpus is looked for in its archived page
by a reading that shares no code with the builder. And the sentences of D095 and D101 that
D102 says do not describe the merged tree are held to the tree.

No test here builds an item of `test_frozen`, calls a model, reads a key or uses the network.
"""

from __future__ import annotations

import html
import importlib.util
import json
import lzma
import re
import subprocess
import unicodedata
from pathlib import Path

import pytest
from history import missing_history

from contabench import frozen
from contabench.validators import review_pack as review_pack_module
from contabench.validators import review_score

ROOT = Path(__file__).resolve().parents[1]
WAVE3_HEAD = "d929806ebb10a781f1799f63fdb3f5179aeae43e"
WAVE4_HEAD = "21ce3d14e60b5e60b2d529826eebd690cefdba5e"
# Heads of wave-4 lanes whose hosted run failed and which the wave-4 branch merged.
# D102 limit (2) names the first by its lane's account; the other two it does not name.
RED_IN_WAVE4_HISTORY = {
    "4a70e81eb6fefd5935f0dfccbc0b166ed41e1677",
    "806a69ed44ef1c3924bb0dbdc26edc1700682327",
    "c2f5532d988145f720b4869f448d02f7d97bcd05",
}


def _script(name: str, folder: str = "scripts"):
    spec = importlib.util.spec_from_file_location(f"_w4r_{name}", ROOT / folder / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


# --- red lane heads in the merged history ---------------------------------------------------


def test_every_failed_run_of_a_commit_merged_in_wave_4_is_an_observation() -> None:
    """A ledger row is a conclusion with nothing stored behind it (docs/CI_RECEIPT.md). The
    wave-4 branch merged two lane heads whose hosted run had failed and left them as rows; its
    entry named two other red commits as the red ones of its history. Read from the ledger and
    from git: every run of a commit between the wave-3 head and the wave-4 head that did not
    conclude `success` is of one of three commits, and each is an observation with its logs."""
    if _git("cat-file", "-e", f"{WAVE4_HEAD}^{{commit}}").returncode != 0:
        missing_history(f"{WAVE4_HEAD[:7]} is not in this clone")
    merged = set(_git("rev-list", f"{WAVE3_HEAD}..{WAVE4_HEAD}").stdout.split())
    assert merged, "no commit between the wave-3 and the wave-4 head"
    ledger = json.loads(
        (ROOT / "data/manifests/ci_evidence/runs_ledger.json").read_text(encoding="utf-8")
    )
    not_success = {
        run["head_sha"]
        for run in ledger["runs"]
        if run["head_sha"] in merged and run["conclusion"] not in ("success", None)
    }
    assert not_success == RED_IN_WAVE4_HISTORY
    receipt = json.loads((ROOT / "data/manifests/ci_receipt.json").read_text(encoding="utf-8"))
    observed = {obs["commit"]: obs for obs in receipt["observations"]}
    for sha in sorted(RED_IN_WAVE4_HISTORY):
        assert sha in observed, f"{sha[:7]} failed hosted CI and is a ledger row only"
        assert observed[sha]["green_on_every_matrix_interpreter"] is False
    assert observed[WAVE4_HEAD]["green_on_every_matrix_interpreter"] is True
    assert receipt["all_observations_green"] is False


# --- the authorization line and the page -----------------------------------------------------


def test_the_reader_and_the_rendered_page_agree_on_the_two_contexts_reported_as_hidden() -> None:
    """The wave-4 verifier reported that a line after an unclosed code span and a line between
    two `$$` lines grant although neither is a plain line on GitHub. A code span does not cross
    a blank line and neither does a `$$` block: the stored answer of GitHub's renderer holds
    the line as a paragraph of its own in both, and typesets it as math only when no blank line
    separates it, where the reader refuses it. D104 changed nothing in `contabench.frozen` on
    that evidence. D107, merged beside it, refuses a grant in both contexts all the same: the
    stored answer is of one renderer at one time, and a refusal costs a rewritten entry while a
    grant the page hides builds the split. So the reader now refuses two lines this renderer
    shows; it grants nothing the renderer hides, and that direction is what is held here."""
    evidence = _script("authorization_render_evidence")
    stored = json.loads(evidence.OUT.read_text(encoding="utf-8"))
    assert {name: row["text"] for name, row in stored["cases"].items()} == evidence.CASES
    refused_though_shown: dict[str, bool] = {}
    for name, row in stored["cases"].items():
        shown = evidence.paragraph_of_its_own(row["html"])
        assert row["line_is_a_paragraph_of_its_own"] is shown, name
        reading = frozen.read_decisions(row["text"])
        granted = reading.grants == (("D900", "leak_probe"),)
        assert granted or reading.grants == (), name
        assert not granted or shown, name  # nothing hidden grants
        assert bool(reading.ignored) is not granted, name
        refused_though_shown[name] = shown and not granted
    # Refused by D107 although the stored page shows the line: stricter than this renderer.
    assert refused_though_shown == {
        "plain_line_of_its_own": False,
        "after_an_unclosed_code_span_and_a_blank_line": True,
        "between_dollar_lines_with_blank_lines": True,
        "between_dollar_lines_without_blank_lines": False,
    }
    shown_as = {n: r["line_is_a_paragraph_of_its_own"] for n, r in stored["cases"].items()}
    assert shown_as == {
        "plain_line_of_its_own": True,
        "after_an_unclosed_code_span_and_a_blank_line": True,
        "between_dollar_lines_with_blank_lines": True,
        "between_dollar_lines_without_blank_lines": False,
    }
    assert "math-renderer" in stored["cases"]["between_dollar_lines_without_blank_lines"]["html"]


# --- the reviewer rule, stated ---------------------------------------------------------------

_review_tests = _script("test_review_pack", "tests")


@pytest.fixture(scope="module")
def review_population():
    return review_pack_module.population_items()


@pytest.fixture(scope="module")
def review_pack(review_population):
    return review_pack_module.build_review_pack(review_population)


def _report(pack, population, reviewers: dict[str, dict]):
    answers = {}
    for slot, fields in reviewers.items():
        data = _review_tests._scripted(pack, population, slot)
        data["reviewer"].update(reviewer_kind="professional", attests_blind_and_independent=True)
        data["reviewer"].update(fields)
        answers[slot] = _review_tests._text(data)
    return review_score.build_report(pack, population, answers, None, "")


def _is_professional_review(report) -> bool:
    return (
        report["evidence_status"] == "professional_review"
        and report["gate"]["checks"]["professional_reviewers_attesting_blind"]
    )


def test_two_attesting_professionals_are_the_only_reading_that_counts(
    review_pack, review_population
) -> None:
    """The control: with both fixtures relabelled, the rule is met, so each refusal below is
    of the one thing changed. On fixture answers relabelled in memory; not a review."""
    assert _is_professional_review(_report(review_pack, review_population, {"A": {}, "B": {}}))


@pytest.mark.parametrize(
    "fields",
    [
        {"reviewer_kind": "professional_in_training"},
        {"reviewer_kind": "professionals"},
        {"reviewer_kind": "Professional"},
        {"attests_blind_and_independent": "true"},
        {"attests_blind_and_independent": 1},
        {"attests_blind_and_independent": "yes"},
    ],
    ids=lambda fields: "-".join(f"{k}={v!r}" for k, v in fields.items()),
)
def test_a_kind_that_only_begins_like_professional_or_a_truthy_attestation_never_arrives(
    review_pack, review_population, fields
) -> None:
    """Two plantings the wave-4 verifier found killed by a byte gate alone: the kind compared
    with `startswith`, and the attestation read as truthy instead of `is True`. Neither can be
    told from the rule by an answer file: the intake refuses every kind outside its two values
    and every attestation that is not a JSON boolean, so no such response reaches
    `build_report`. That refusal is the behaviour, and it is what is stated here; with the
    intake as it is, the two plantings change no result."""
    for slots in (("A",), ("B",), ("A", "B")):
        reviewers = {slot: (fields if slot in slots else {}) for slot in ("A", "B")}
        with pytest.raises(review_score.ReviewInputError):
            _report(review_pack, review_population, reviewers)


def test_one_attesting_professional_alone_is_not_a_professional_review(
    review_pack, review_population
) -> None:
    """The third planting: the minimum number of reviewers dropped from `evidence_status`.
    Planted and removed while this test was written: it fails without the minimum."""
    assert review_score.MIN_PROFESSIONAL_REVIEWERS == 2
    for slot in ("A", "B"):
        report = _report(review_pack, review_population, {slot: {}})
        assert report["evidence_status"] == "not_a_professional_review", slot
        assert not report["gate"]["passed"], slot


# --- corpus excerpts in the archived pages, by an unrelated reading --------------------------

# Lines the unrelated reading does not find, each because the page strikes through an ordinal
# sign inside a sentence that is in force and the builder's reading drops struck text: the
# excerpt has "Art. 8" and "§ 1" where the page prints the sign struck. Named, not excused.
STRUCK_ORDINAL_LINES = {
    ("LC123_ART13A_SUBLIMITE_3600K", 1): 1,
    ("LC123_ART18_ANEXO_IV_CPP", 0): 1,
    ("LEI9718_9715_PIS_COFINS_CUM", 1): 1,
}


def _squeeze(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def _page_text(raw: bytes) -> str:
    """Tags removed by pattern, entities decoded. Not `scripts/statute_text.py`."""
    text = raw.decode("cp1252", "replace")
    text = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", "", text)
    text = re.sub(r"(?s)<!--.*?-->", "", text)
    return _squeeze(html.unescape(re.sub(r"(?s)<[^>]*>", "", text)))


def test_every_line_of_a_planalto_excerpt_is_in_its_archived_page() -> None:
    """`make planalto-archive-check` cuts each excerpt again with the builder's own functions.
    This reading shares none of them: it removes tags by pattern, keeps struck text and looks
    for each line of the excerpt with all white space removed. It says the words are on the
    page. It does not say they are in force or under the article the locator names, and an
    excerpt whose source is not a Planalto page (a PDF, a Word file, SIJUT) is not read."""
    corpus = json.loads((ROOT / "data/statutes/corpus.json").read_text(encoding="utf-8"))
    pages = {
        path.name.split(".")[0]: _page_text(lzma.decompress(path.read_bytes()))
        for path in sorted((ROOT / "data/planalto_archive/corpus").glob("*.htm.xz"))
    }
    missing: dict[tuple[str, int], int] = {}
    read = not_archived = 0
    for block in ("excerpts", "family_extras"):
        for rule, excerpts in corpus[block].items():
            for i, excerpt in enumerate(excerpts):
                if excerpt["source"] not in pages:
                    not_archived += 1
                    continue
                read += 1
                lines = [ln for ln in excerpt["text"].split("\n") if ln.strip()]
                assert lines, (rule, i)
                absent = sum(_squeeze(ln) not in pages[excerpt["source"]] for ln in lines)
                if absent:
                    missing[(rule, i)] = absent
    assert missing == STRUCK_ORDINAL_LINES
    assert read > not_archived > 0
    archive = _script("planalto_archive")
    pages_read, problems = archive.read_archive()
    counts, problems_corpus = archive.derive_corpus(pages_read)
    assert problems == [] and problems_corpus == []
    assert counts["excerpts_rebuilt_and_equal"] == read
    assert counts["excerpts_not_rebuilt"] == not_archived


# --- D095 and D101 on the merged tree --------------------------------------------------------

HEAD = "## 2026-12-09 — D900: An Entry Written for a Test\n\n- **Decision:** none.\n"
LINE = f"{frozen.MARKER}: D900 leak_probe"


def test_what_d102_says_of_d095_and_d101_holds_on_this_tree() -> None:
    """D095 and D101 are not edited, and each says things of its lane that the merged tree does
    not do; D102 says which. A reader of either entry alone is misled, and D104 lists the
    sentences. This holds the tree to D102's account, so the list is checked and not typed."""
    source = (ROOT / "src/contabench/frozen.py").read_text(encoding="utf-8")
    assert "_CODE_INDENT" not in source and "_comment_open_after" not in source
    # D095: "a bullet nested two columns still grants". Not on the merged tree.
    nested = f"{HEAD}- outer\n  - {LINE}\n"
    assert frozen.read_decisions(nested).grants == ()
    # D095: a marker line in a comment "withdraws nothing". On the merged tree it withdraws.
    granted = f"{HEAD}\n{LINE}\n"
    assert frozen.read_decisions(granted).grants == (("D900", "leak_probe"),)
    later = "\n## 2026-12-10 — D901: A Later Entry\n\n"
    hidden = f"<!--\n{frozen.REVOKE_MARKER}: D900 leak_probe\n-->\n"
    assert frozen.read_decisions(granted + later + hidden).revocations != {}
    # D101: "all four are added to BYTE_CHANGE_GATES". Three are; the fourth is a gate of one
    # file (D090).
    named = _script("named_defects")
    rehearsal = (
        "tests/test_leak_probe_rehearsal.py::"
        "test_rehearsal_manifest_is_of_this_tree_and_every_expectation_held"
    )
    assert rehearsal not in named.BYTE_CHANGE_GATES
    # D235 later applied the archived `98fff1a` correction, so the rehearsal is no longer the
    # only file-specific gate. The residual fact remains exact: it is the first gate of the
    # contamination file, not a global gate; the corrected file-gate shape is pinned, overlaps
    # included, and the named-defect tests enumerate the rows that evidence it.
    assert rehearsal == named.FILE_BYTE_CHANGE_GATES[named.LEAK][0]
    assert len(named.FILE_BYTE_CHANGE_GATES[named.LEAK]) == 2
    assert len([t for gates in named.FILE_BYTE_CHANGE_GATES.values() for t in gates]) == 71
    # D101: the reviewer-kind test "in tests/test_review_pack.py". It is in the wave-3 file.
    name = "test_an_attesting_reviewer_who_is_not_a_professional_does_not_open_the_gate"
    assert name not in (ROOT / "tests/test_review_pack.py").read_text(encoding="utf-8")
    assert name in (ROOT / "tests/test_wave3_residual_audit.py").read_text(encoding="utf-8")
    # D101 (5): the regeneration-only manifest "records a run". D089 deleted it, and the full
    # report lists no mutant for it.
    assert not (ROOT / "data/manifests/statute_mutants_regeneration_only.json").exists()
    report = json.loads(
        (ROOT / "data/manifests/statute_mutants_report.json").read_text(encoding="utf-8")
    )
    assert report["killed_only_by_regeneration_gate"] == []
