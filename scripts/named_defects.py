"""Plant named defects one at a time and record which tests notice.

Each defect is one textual replacement in a copy of the tree. For every defect the script runs
(a) the suite without `tests/test_adversarial_validation.py` and (b) that file alone, and writes
which of the two fails to `data/manifests/named_defects_report.json`. The unmodified copy is run
first and must pass both. Nothing here calls a model or the RFB calculator.

    PYTHONPATH=src python scripts/named_defects.py [--workers 4] [--only S01,P02]

`tests/test_adversarial_validation.py::test_named_defects_still_apply` checks that every anchor
below still occurs exactly once, so the list cannot rot silently when the code moves.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data" / "manifests" / "named_defects_report.json"
NEW_TESTS = "tests/test_adversarial_validation.py"
SELF_TESTS = (
    "test_named_defect_report_is_for_the_current_list",
    "test_named_defects_still_apply",
)

LOSS = "src/contabench/eval/loss.py"
RUNNER = "src/contabench/harness/api_runner.py"
SELECTIVE = "src/contabench/analysis/selective.py"
LEAK = "src/contabench/audit/contamination.py"
SUITE = "src/contabench/generators/suite.py"

# (id, file, what the defect does, text to find, replacement)
DEFECTS: tuple[tuple[str, str, str, str, str], ...] = (
    ("S01", LOSS, "abstention is free", "        return cpa_cost_brl\n", '        return Decimal("0.00")\n'),
    ("S02", LOSS, "unparseable output is scored as the right answer", '        pred = Decimal("0.00")\n', "        pred = truth\n"),
    ("S03", LOSS, "accuracy tolerance R$ 0.05 becomes R$ 5.00", 'ACCURACY_TOLERANCE_BRL = Decimal("0.05")', 'ACCURACY_TOLERANCE_BRL = Decimal("5.00")'),
    ("S04", LOSS, "bootstrap treats every item as its own cluster", "        grouped[cid].append(v)\n", "        grouped[str(len(grouped))].append(v)\n"),
    ("S05", LOSS, "an abstained answer can count as accurate", "            and (not pred.abstained)\n            and pred.predicted_tax_brl is not None\n", "            and pred.predicted_tax_brl is not None\n"),
    ("S06", LOSS, "basis points scaled by 1,000 instead of 10,000", '* Decimal("10000"))', '* Decimal("1000"))'),
    ("S07", SELECTIVE, "risk-coverage curve keeps the riskiest answers first", "    for conf in sorted(groups, reverse=True):\n", "    for conf in sorted(groups):\n"),
    ("S08", SELECTIVE, "NEV floor is the dearer trivial policy", "    nev_low = min(el_never_low, el_always) - el_policy\n", "    nev_low = max(el_never_low, el_always) - el_policy\n"),
    ("S09", LOSS, "audit_strict underpayment cost 1.75 becomes 1.50", '        c_under=Decimal("1.75"),\n', '        c_under=Decimal("1.50"),\n'),
    ("S10", LOSS, "overpayment is charged at the underpayment rate", "        return profile.c_over * (pred - truth)\n", "        return profile.c_under * (pred - truth)\n"),
    ("S11", LOSS, "an unparsed answer can count as accurate", "            pred.parsed_ok\n            and (not pred.abstained)\n", "            (not pred.abstained)\n"),
    ("S12", LOSS, "a missing prediction is skipped instead of raising", "            raise MissingPredictionError(\n                it.task_id, sum(i.task_id not in pred_map for i in items), len(items)\n            )\n", "            continue\n"),
    ("P01", RUNNER, "parser pulls a JSON object out of surrounding prose", "    candidate = m.group(1) if m else cleaned\n", '    candidate = m.group(1) if m else cleaned\n    found = re.search(r"\\{.*\\}", candidate, flags=re.DOTALL)\n    candidate = found.group(0) if found else candidate\n'),
    ("P02", RUNNER, 'parser coerces `abstain` with bool(), so "false" abstains', '        abstained = obj.get("abstain", False)\n', '        abstained = bool(obj.get("abstain", False))\n'),
    ("P03", RUNNER, "parser repairs comma decimals", "strict_json.amount(raw_tax)", 'strict_json.amount(str(raw_tax).replace(",", "."))'),
    ("P04", RUNNER, "unparseable output is recorded as an abstention", "            parsed_ok=False,\n            abstained=False,\n", "            parsed_ok=False,\n            abstained=True,\n"),
    ("P05", RUNNER, "parser accepts a JSON list holding the answer", "        obj = strict_json.loads(candidate)\n", "        obj = strict_json.loads(candidate)\n        if isinstance(obj, list) and obj:\n            obj = obj[0]\n"),
    ("L01", LEAK, "leak probe keeps company names in the decision tuple", "if k not in _IDENTIFIER_KEYS}", "if True}"),
    ("L02", LEAK, "leak probe passes on decision-tuple overlap", '"passed": (exact_overlap == 0) and (violations == 0),', '"passed": exact_overlap == 0,'),
    ("L03", LEAK, "leak probe ignores the date", '"as_of": item.as_of.isoformat(), ', '"as_of": "", '),
    ("L04", LEAK, "leak probe ignores monetary amounts when gating", "        if _decision_tuple(it) in dev_tuples:\n", "        if _decision_tuple(it, drop_amounts=True) in dev_configs:\n"),
    ("G01", SUITE, "generator seed depends on the process hash seed", "    rng = random.Random(actual_seed)\n", '    rng = random.Random(actual_seed + hash("contabench") % 1000)\n'),
    ("G02", SUITE, "generator ignores the seed argument", "    actual_seed = SPLIT_SEEDS[split] if seed is None else seed\n", "    actual_seed = SPLIT_SEEDS[split]\n"),
)  # fmt: skip


def anchors_apply(root: Path = ROOT) -> list[str]:
    """Ids of defects whose anchor does not occur exactly once, or whose replacement is a no-op."""
    bad = []
    for defect_id, rel, _what, old, new in DEFECTS:
        if (root / rel).read_text(encoding="utf-8").count(old) != 1 or old == new:
            bad.append(defect_id)
    return bad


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
    failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", proc.stdout, flags=re.MULTILINE)))
    if proc.returncode != 0 and not failed:
        failed = ["<collection or import error>"]
    # A parametrized test is one name however many of its cases fail.
    return proc.returncode == 0, sorted({re.sub(r"\[.*\]$", "", f) for f in failed})


# The tests below compare committed bytes that hold the engine fingerprint with the tree, so they
# fail on any edit to a fingerprinted file, a correct one included. A defect that only they
# report was noticed as a change, not as a wrong result; the report counts those separately.
# The last two were added to the list in DECISIONS.md D071: the pending-amendments register and
# the rendered replay receipt both carry `engine_sha256`. The replay test also fails when a
# result file no longer rebuilds, and a row cannot tell the two reasons apart, so a defect it
# alone reports is counted as a change only.
BYTE_CHANGE_GATES: tuple[str, ...] = (
    "tests/test_provenance.py::test_committed_manifest_is_what_this_tree_produces",
    "tests/test_replay.py::test_committed_receipt_covers_every_committed_artifact_as_it_is_now",
    "tests/test_pilot_withdrawal.py::test_amendments_add_only_rows_the_manifest_does_not_name_and_match_the_tree",
    "tests/test_replay.py::test_committed_tree_replays_with_the_pilot_withdrawn",
    # Added in DECISIONS.md D101. The first three were written in wave 3 and fail on every
    # defect of the list whatever it does: the probe and its preflight refuse a tree whose
    # gold manifest is of another engine, and the recollection plan carries `engine_sha256`.
    # The fourth compares `leak_probe_rehearsal.json` with the hashes of five files, among them
    # the leak-probe source, so it fails on any edit to that file before it reads a count.
    "tests/test_leak_probe_protocol.py::test_authorized_probe_appends_one_record_and_binds_the_evidence",
    "tests/test_leak_probe_rehearsal.py::test_preflight_on_the_committed_tree_builds_no_test_item",
    "tests/test_recollection_plan.py::test_committed_plan_and_doc_block_are_what_the_tree_produces",
    "tests/test_leak_probe_rehearsal.py::test_rehearsal_manifest_is_of_this_tree_and_every_expectation_held",
)


def prior_suite_fails_on_behaviour(row: dict) -> bool:
    """True when a prior test other than the byte-change gates fails for this defect."""
    return any(t not in BYTE_CHANGE_GATES for t in row["prior_suite_failing_tests"])


def summarise(rows: list[dict]) -> dict:
    return {
        "what": "one textual defect at a time; which tests fail",
        "prior_suite": f"tests/ without {NEW_TESTS}",
        "new_tests": NEW_TESTS,
        "new_tests_left_out": list(SELF_TESTS),
        "unmodified_tree_passes_both": True,
        "n_defects": len(rows),
        "caught_by_prior_suite": sum(r["prior_suite_fails"] for r in rows),
        "byte_change_gates": list(BYTE_CHANGE_GATES),
        "caught_by_prior_suite_besides_byte_change_gates": sum(
            prior_suite_fails_on_behaviour(r) for r in rows
        ),
        "caught_by_new_tests": sum(r["new_tests_fail"] for r in rows),
        "caught_by_neither": [
            r["id"] for r in rows if not (r["prior_suite_fails"] or r["new_tests_fail"])
        ],
        "defects": rows,
    }


def _run_one(defect: tuple[str, str, str, str, str] | None) -> dict:
    with tempfile.TemporaryDirectory(prefix="cb-named-") as tmp:
        tree = Path(tmp)
        _copy_tree(tree)
        if defect is not None:
            _id, rel, _what, old, new = defect
            target = tree / rel
            text = target.read_text(encoding="utf-8")
            if text.count(old) != 1:
                raise RuntimeError(f"{_id}: anchor occurs {text.count(old)} times in {rel}")
            target.write_text(text.replace(old, new), encoding="utf-8")
        prior_ok, prior_failed = _pytest(tree, ["tests", f"--ignore={NEW_TESTS}"])
        # Left out: the test that reads this script's own report, and the test that checks the
        # anchors, which a planted defect removes by construction.
        skip = [f"--deselect={NEW_TESTS}::{name}" for name in SELF_TESTS]
        new_ok, new_failed = _pytest(tree, [NEW_TESTS, *skip])
    return {
        "prior_suite_fails": not prior_ok,
        "prior_suite_failing_tests": prior_failed,
        "new_tests_fail": not new_ok,
        "new_failing_tests": sorted(set(new_failed)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--resummarise",
        action="store_true",
        help="recompute the report's totals from its committed per-defect rows; runs no test",
    )
    parser.add_argument("--only", default="", help="comma-separated defect ids; no report written")
    args = parser.parse_args()

    if args.resummarise:
        rows = json.loads(REPORT.read_text(encoding="utf-8"))["defects"]
        REPORT.write_text(
            json.dumps(summarise(rows), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"rewrote the totals of {REPORT.relative_to(ROOT)}")
        return 0

    bad = anchors_apply()
    if bad:
        print(f"anchors no longer apply: {bad}", file=sys.stderr)
        return 2
    wanted = {x for x in args.only.split(",") if x}
    defects = [d for d in DEFECTS if not wanted or d[0] in wanted]

    baseline = _run_one(None)
    if baseline["prior_suite_fails"] or baseline["new_tests_fail"]:
        print(f"unmodified tree does not pass: {baseline}", file=sys.stderr)
        return 1

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(_run_one, defects))

    rows = [
        {"id": d[0], "file": d[1], "defect": d[2], **res}
        for d, res in zip(defects, results, strict=True)
    ]
    report = summarise(rows)
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if wanted:
        sys.stdout.write(text)
    else:
        REPORT.write_text(text, encoding="utf-8")
        print(f"wrote {REPORT.relative_to(ROOT)}")
        print(
            f"{report['n_defects']} defects: prior suite {report['caught_by_prior_suite']} "
            f"({report['caught_by_prior_suite_besides_byte_change_gates']} besides the "
            "byte-change gates), "
            f"new tests {report['caught_by_new_tests']}, neither {report['caught_by_neither']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
