"""Plant defects in the reviewer-kind rule of the review workflow and record which tests fail.

The wave-3 verifier removed the `== "professional"` comparison of `review_score.build_report`
and no test of the three review test files failed (DECISIONS.md D088). This script plants that
defect and its neighbours, one at a time, in a temporary copy of the tree, and runs two groups
of tests on each copy: the three older review test files, and `tests/test_review_reviewer_kind.py`.

The wave-4 verifier planted three more (a kind taken by `startswith`, a truthy attestation, the
minimum dropped from the status) and only the test of this script's record failed on them, by
the anchors. They are K15, K19 and K21 here, with neighbours, and the record names the test
that states the rule each one breaks (DECISIONS.md D103).

It calls no model, reads no reviewer answer (none exists) and builds no `test_frozen` item. One
pytest process runs at a time. It is not part of `make validate`; the record it writes is held
by a test to the plantings listed here and to the bytes of the test files it ran.

    PYTHONPATH=src python scripts/review_kind_plantings.py            # write the record
    PYTHONPATH=src python scripts/review_kind_plantings.py --check    # anchors and hashes only
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "review_kind_plantings.json"
SCORE = "src/contabench/validators/review_score.py"
WORKFLOW = "src/contabench/validators/review_workflow.py"
OLDER_TESTS = (
    "tests/test_review_pack.py",
    "tests/test_review_hardening.py",
    "tests/test_review_negative_controls.py",
)
NEW_TESTS = "tests/test_review_reviewer_kind.py"
# Left out of a planted run: the test that reads this script's record and checks the anchors,
# which a planting removes by construction.
SELF_TESTS = ("test_planting_record_is_of_these_plantings_and_these_test_files",)

_CHECK_LINE = (
    '"professional_reviewers_attesting_blind": len(professional) >= MIN_PROFESSIONAL_REVIEWERS'
)
_STATUS_LINE = "if len(professional) == len(slots) and len(slots) >= MIN_PROFESSIONAL_REVIEWERS"
_KIND_PARSE = 'if reviewer["reviewer_kind"] not in REVIEWER_KINDS:'
_ATTEST_PARSE = 'if not isinstance(reviewer["attests_blind_and_independent"], bool):'
_IMPORT_KIND = 'if parsed["reviewer"]["reviewer_kind"] != "professional":'
_GATE_KIND = 'if reviewers[slot]["reviewer_kind"] == "professional"\n'
_GATE_ATTEST = '["attests_blind_and_independent"] is True\n    ]'

# (id, file, what the planting does, text replaced, replacement, equivalent_because or None)
PLANTINGS: tuple[tuple[str, str, str, str, str, str | None], ...] = (
    (
        "K01",
        SCORE,
        "the verifier's planting: the comparison with 'professional' is removed, so any "
        "attesting file counts as a professional's",
        'if reviewers[slot]["reviewer_kind"] == "professional"\n        and',
        'if reviewers[slot]["reviewer_kind"]\n        and',
        None,
    ),
    (
        "K02",
        SCORE,
        "any registered kind counts as a professional's",
        'if reviewers[slot]["reviewer_kind"] == "professional"\n',
        'if reviewers[slot]["reviewer_kind"] in REVIEWER_KINDS\n',
        None,
    ),
    (
        "K03",
        SCORE,
        "the attestation is not read by the gate",
        '        and reviewers[slot]["attests_blind_and_independent"] is True\n',
        "",
        None,
    ),
    (
        "K04",
        SCORE,
        "one attesting professional is enough for the reviewer check",
        _CHECK_LINE,
        '"professional_reviewers_attesting_blind": len(professional) >= 1',
        None,
    ),
    (
        "K05",
        SCORE,
        "the reviewer check always holds",
        _CHECK_LINE,
        '"professional_reviewers_attesting_blind": True',
        None,
    ),
    (
        "K06",
        SCORE,
        "the report says professional_review when one file of two is a professional's",
        _STATUS_LINE,
        "if len(professional) >= 1 and len(slots) >= MIN_PROFESSIONAL_REVIEWERS",
        None,
    ),
    (
        "K07",
        SCORE,
        "the report says professional_review whatever the files declare",
        _STATUS_LINE,
        "if len(slots) >= MIN_PROFESSIONAL_REVIEWERS",
        None,
    ),
    (
        "K08",
        SCORE,
        "the parser accepts any reviewer_kind",
        _KIND_PARSE,
        "if False:",
        None,
    ),
    (
        "K09",
        SCORE,
        "the parser compares reviewer_kind after trimming and case folding (a repair)",
        _KIND_PARSE,
        'if str(reviewer["reviewer_kind"]).strip().casefold() not in REVIEWER_KINDS:',
        None,
    ),
    (
        "K10",
        SCORE,
        "the parser accepts any attestation value",
        _ATTEST_PARSE,
        "if False:",
        None,
    ),
    (
        "K11",
        SCORE,
        "the parser accepts a number as an attestation",
        _ATTEST_PARSE,
        'if not isinstance(reviewer["attests_blind_and_independent"], (bool, int)):',
        None,
    ),
    (
        "K12",
        SCORE,
        "the gate compares the attestation with == instead of is (1 equals True); declared "
        "equivalent in D088, since the parser admits only a JSON boolean, and caught since "
        "D103 by a test that changes the parsed attestation",
        _GATE_ATTEST,
        '["attests_blind_and_independent"] == True\n    ]',
        None,
    ),
    (
        "K13",
        WORKFLOW,
        "the import takes a file of any kind",
        _IMPORT_KIND,
        "if False:",
        None,
    ),
    (
        "K14",
        WORKFLOW,
        "the import refuses a fixture file only when it does not attest",
        _IMPORT_KIND,
        'if parsed["reviewer"]["reviewer_kind"] != "professional" and not parsed["reviewer"]'
        '["attests_blind_and_independent"]:',
        None,
    ),
    # K15 to K25 (D103). K15, K19 and K21 are the three plantings of the wave-4 verifier that
    # only the test of this script's record caught, by the anchors. The others are neighbours.
    (
        "K15",
        SCORE,
        "the wave-4 verifier's planting: the gate takes a kind that starts with 'professional'",
        _GATE_KIND,
        'if reviewers[slot]["reviewer_kind"].startswith("professional")\n',
        None,
    ),
    (
        "K16",
        SCORE,
        "the gate takes a kind that contains 'professional'",
        _GATE_KIND,
        'if "professional" in reviewers[slot]["reviewer_kind"]\n',
        None,
    ),
    (
        "K17",
        SCORE,
        "the gate compares the kind after trimming and case folding (a repair)",
        _GATE_KIND,
        'if reviewers[slot]["reviewer_kind"].strip().casefold() == "professional"\n',
        None,
    ),
    (
        "K18",
        WORKFLOW,
        "the import takes a kind that starts with 'professional'",
        _IMPORT_KIND,
        'if not str(parsed["reviewer"]["reviewer_kind"]).startswith("professional"):',
        None,
    ),
    (
        "K19",
        SCORE,
        "the wave-4 verifier's planting: the gate takes any truthy attestation",
        _GATE_ATTEST,
        '["attests_blind_and_independent"]\n    ]',
        None,
    ),
    (
        "K20",
        SCORE,
        "the gate takes any attestation that is not false",
        _GATE_ATTEST,
        '["attests_blind_and_independent"] is not False\n    ]',
        None,
    ),
    (
        "K21",
        SCORE,
        "the wave-4 verifier's planting: the minimum is dropped from the status, so one "
        "attesting professional file scored alone is called a professional_review",
        _STATUS_LINE,
        "if len(professional) == len(slots)",
        None,
    ),
    (
        "K22",
        SCORE,
        "an item one reviewer examined blind is not an error for the count",
        '    if row["blind_reviews"] < MIN_PROFESSIONAL_REVIEWERS:',
        '    if row["blind_reviews"] < 1:',
        None,
    ),
    (
        "K23",
        SCORE,
        "the check of blind examination holds when one reviewer examined each item",
        'row["blind_reviews"] >= MIN_PROFESSIONAL_REVIEWERS for row in rows',
        'row["blind_reviews"] >= 1 for row in rows',
        None,
    ),
    (
        "K24",
        SCORE,
        "the count before resolution leaves out an item one reviewer examined blind",
        'row["state"] == "open" or row["blind_reviews"] < MIN_PROFESSIONAL_REVIEWERS',
        'row["state"] == "open" or row["blind_reviews"] < 1',
        None,
    ),
    (
        "K25",
        WORKFLOW,
        "the status takes one response file as the required reviewers",
        "if len(responses) < MIN_PROFESSIONAL_REVIEWERS:",
        "if len(responses) < 1:",
        None,
    ),
)

# Plantings in the gate or the import that change no output on a file the parser admits: it
# admits two kinds and a JSON boolean. The tests that catch them register a third kind, or
# change a parsed file after the parse, and read the gate alone. Each must be caught by
# `NEW_TESTS`; none of them shows a defect a reviewer's file could have reached.
BEHIND_THE_PARSER = ("K12", "K15", "K16", "K17", "K18", "K19", "K20")
# The three the wave-4 verifier planted, and the test that states the rule each breaks.
VERIFIER_WAVE4 = {
    "K15": "test_a_registered_kind_that_only_resembles_the_word_is_not_a_professional",
    "K19": "test_an_attestation_that_is_truthy_and_not_true_does_not_open_the_gate",
    "K21": "test_one_professional_file_alone_is_not_a_professional_review",
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plantings_sha256() -> str:
    held = [PLANTINGS, BEHIND_THE_PARSER, sorted(VERIFIER_WAVE4.items())]
    return hashlib.sha256(json.dumps(held).encode("utf-8")).hexdigest()


def test_file_sha256(root: Path = ROOT) -> dict[str, str]:
    return {rel: _sha(root / rel) for rel in (*OLDER_TESTS, NEW_TESTS)}


def anchor_problems(root: Path = ROOT) -> list[str]:
    """A planting whose text is not in the source exactly once can no longer be planted."""
    problems = []
    for pid, rel, _what, old, new, _why in PLANTINGS:
        count = (root / rel).read_text(encoding="utf-8").count(old)
        if count != 1:
            problems.append(f"{pid}: the text to replace occurs {count} times in {rel}")
        if old == new:
            problems.append(f"{pid}: the planting changes nothing")
    return problems


def stale_reasons(record: dict, root: Path = ROOT) -> list[str]:
    why = anchor_problems(root)
    if record.get("plantings_sha256") != plantings_sha256():
        why.append("the plantings of the script are not the ones the record ran")
    recorded = record.get("test_file_sha256", {})
    why += [
        f"{rel} changed" for rel, sha in test_file_sha256(root).items() if recorded.get(rel) != sha
    ]
    return why


def rule_test_problems(record: dict) -> list[str]:
    """A planting the record does not show caught by a test of `NEW_TESTS` that states its rule.

    The test of the record is deselected in every planted run, so a row here is never the
    anchors or the hashes failing.
    """
    rows = {row["id"]: row for row in record.get("plantings", [])}
    problems = [
        f"{pid}: changes nothing the parser admits and no test of {NEW_TESTS} fails on it"
        for pid in BEHIND_THE_PARSER
        if not rows.get(pid, {}).get("reviewer_kind_tests_fail")
    ]
    for pid, name in VERIFIER_WAVE4.items():
        failing = rows.get(pid, {}).get("reviewer_kind_tests_failing", [])
        if not any(t.split("::")[-1].split("[")[0] == name for t in failing):
            problems.append(f"{pid}: {name} does not fail on it")
    return problems


def _copy_tree(dest: Path) -> None:
    files = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    for rel in files:
        src = ROOT / rel
        if src.is_file():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / rel)


def _pytest(tree: Path, args: list[str]) -> tuple[bool, list[str]]:
    env = {**os.environ, "PYTHONPATH": str(tree / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    where = subprocess.run(
        [sys.executable, "-c", "import contabench; print(contabench.__file__)"],
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if not Path(where).resolve().is_relative_to(tree.resolve()):
        raise RuntimeError(f"tests would import {where}, not the copy in {tree}")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", *args],
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
    )
    failed = sorted(
        {
            line.split(" ", 1)[1].split(" - ", 1)[0].strip()
            for line in proc.stdout.splitlines()
            if line.startswith(("FAILED ", "ERROR "))
        }
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"pytest exited {proc.returncode} in {tree}:\n{proc.stdout[-2000:]}")
    if (proc.returncode == 1) != bool(failed):
        raise RuntimeError(f"pytest exit code and its list of failures disagree in {tree}")
    return proc.returncode == 0, failed


def _run_groups(tree: Path) -> dict:
    older_ok, older_failed = _pytest(tree, list(OLDER_TESTS))
    skip = [f"--deselect={NEW_TESTS}::{name}" for name in SELF_TESTS]
    new_ok, new_failed = _pytest(tree, [NEW_TESTS, *skip])
    return {
        "older_review_tests_fail": not older_ok,
        "older_review_tests_failing": older_failed,
        "reviewer_kind_tests_fail": not new_ok,
        "reviewer_kind_tests_failing": new_failed,
    }


def build() -> dict:
    problems = anchor_problems()
    if problems:
        raise RuntimeError("\n".join(problems))
    rows = []
    with tempfile.TemporaryDirectory(prefix="cb-review-kind-") as tmp:
        tree = Path(tmp)
        _copy_tree(tree)
        baseline = _run_groups(tree)
        if baseline["older_review_tests_fail"] or baseline["reviewer_kind_tests_fail"]:
            raise RuntimeError(f"the copy fails before any planting: {baseline}")
        for pid, rel, what, old, new, equivalent in PLANTINGS:
            target = tree / rel
            original = target.read_text(encoding="utf-8")
            target.write_text(original.replace(old, new), encoding="utf-8")
            try:
                result = _run_groups(tree)
            finally:
                target.write_text(original, encoding="utf-8")
            rows.append(
                {
                    "id": pid,
                    "file": rel,
                    "what": what,
                    "declared_equivalent_because": equivalent,
                    **result,
                }
            )
            print(
                f"{pid}: older {'fail' if result['older_review_tests_fail'] else 'pass'}, "
                f"reviewer-kind {'fail' if result['reviewer_kind_tests_fail'] else 'pass'}",
                flush=True,
            )
    survivors = [
        r["id"] for r in rows if not (r["older_review_tests_fail"] or r["reviewer_kind_tests_fail"])
    ]
    return {
        "what_this_is": (
            "Defects planted one at a time in the reviewer-kind rule of the review workflow, in "
            "a temporary copy of the tree, and the tests that failed on each. Evidence about "
            "the tests and none about the gold: no reviewer has answered, and no planting was "
            "ever in the tree."
        ),
        "limits": [
            "The plantings are the ones listed; a defect not listed is not shown caught.",
            "The record is held to the plantings and to the bytes of the four test files, not "
            "to the bytes of the source. After a change to a review module the anchors are "
            "checked and the runs are not repeated until this script is run again.",
            "Only the four review test files were run on each copy, not the suite.",
            "A file that declares professional and attests is believed; no test can tell who "
            "wrote it (docs/REVIEW_PROTOCOL.md).",
            "The plantings under behind_the_parser change no output on a file the parser "
            "admits. They are caught by tests that register a third kind or change a parsed "
            "file after the parse; that a test fails on them says the gate states its own "
            "rule, not that a file could have reached the defect.",
        ],
        "behind_the_parser": list(BEHIND_THE_PARSER),
        "verifier_wave4_plantings": {
            pid: {
                "rule_test": name,
                "failing_tests_of_that_name": sum(
                    t.split("::")[-1].split("[")[0] == name
                    for r in rows
                    if r["id"] == pid
                    for t in r["reviewer_kind_tests_failing"]
                ),
            }
            for pid, name in VERIFIER_WAVE4.items()
        },
        "plantings_sha256": plantings_sha256(),
        "test_file_sha256": test_file_sha256(),
        "older_review_tests": list(OLDER_TESTS),
        "reviewer_kind_tests": NEW_TESTS,
        "deselected_in_planted_runs": list(SELF_TESTS),
        "copy_passes_before_any_planting": True,
        "n_plantings": len(rows),
        "caught_by_older_review_tests": [r["id"] for r in rows if r["older_review_tests_fail"]],
        "caught_by_reviewer_kind_tests": [r["id"] for r in rows if r["reviewer_kind_tests_fail"]],
        "caught_by_neither": survivors,
        "caught_by_neither_and_not_declared_equivalent": [
            r["id"]
            for r in rows
            if r["id"] in survivors and r["declared_equivalent_because"] is None
        ],
        "declared_equivalent_and_caught": [
            r["id"]
            for r in rows
            if r["id"] not in survivors and r["declared_equivalent_because"] is not None
        ],
        "plantings": rows,
    }


def render(record: dict) -> str:
    return json.dumps(record, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    if "--check" in sys.argv[1:]:
        if not OUT.exists():
            print(f"{OUT.relative_to(ROOT)} is missing", file=sys.stderr)
            return 1
        record = json.loads(OUT.read_text(encoding="utf-8"))
        why = stale_reasons(record)
        if record["caught_by_neither_and_not_declared_equivalent"]:
            why.append("a planting is caught by no test and is not declared equivalent")
        why += rule_test_problems(record)
        if why:
            print("\n".join(why), file=sys.stderr)
            return 1
        print(
            "review-kind-plantings: the record is of these plantings and these test files; "
            "the runs were not repeated"
        )
        return 0
    record = build()
    OUT.write_text(render(record), encoding="utf-8")
    print(
        f"review-kind-plantings: {record['n_plantings']} planted; older review tests caught "
        f"{len(record['caught_by_older_review_tests'])}, reviewer-kind tests "
        f"{len(record['caught_by_reviewer_kind_tests'])}, neither {record['caught_by_neither']}"
    )
    problems = rule_test_problems(record)
    if problems:
        print("\n".join(problems), file=sys.stderr)
    return 1 if record["caught_by_neither_and_not_declared_equivalent"] or problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
