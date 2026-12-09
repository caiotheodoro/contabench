"""Re-measurement protocol for the statute-mutant report, and the tools an operator needs for it.

The wave-20 report of the statute-mutant run records a control list that an independent
control-only rerun did not reproduce, and its measurement journal was kept outside the tree and
could not be inspected. This script writes the protocol under which the report is measured again
(`data/integration/statute_remeasure_protocol_wave21.json`, `docs/STATUTE_REMEASURE_PROTOCOL.md`)
and carries the observer tools that protocol names. Every number in the packet is read from the
committed reports and from git history; the only typed numbers are protocol parameters and the
verifier's uncommitted observation, both labelled as such.

It decides nothing and, as a builder, runs nothing: no mutant is planted and no pytest process is
started by `--write`, the comparison, `pin-preview`, `machine-preflight`, `watchdog`,
`verify-bundle` or `selftest`. `control-probe` is the one heavyweight command. It starts one
whole-suite pytest process in a copy of the target tree, through the target's own
`scripts/statute_mutants.py`, and refuses unless that script's own execution preconditions hold
(green exact validation receipt and heavyweight authorization of the target commit).

    python scripts/statute_remeasure_protocol.py --write          # rewrite packet and document
    python scripts/statute_remeasure_protocol.py                  # compare both byte for byte
    python scripts/statute_remeasure_protocol.py selftest         # classification controls
    python scripts/statute_remeasure_protocol.py pin-preview --candidate REPORT.json
    python scripts/statute_remeasure_protocol.py machine-preflight --target CLONE --bundle DIR
    python scripts/statute_remeasure_protocol.py watchdog --bundle DIR
    python scripts/statute_remeasure_protocol.py control-probe --target CLONE --bundle DIR --label pre-1
    python scripts/statute_remeasure_protocol.py verify-bundle --target CLONE --bundle DIR
"""

from __future__ import annotations

import argparse
import copy
import datetime
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT_REL = "data/integration/statute_remeasure_protocol_wave21.json"
DOC_REL = "docs/STATUTE_REMEASURE_PROTOCOL.md"
SCHEMA = "contabench.statute_remeasure_protocol.v1"
PROBE_SCHEMA = "contabench.statute_remeasure_control_probe.v1"
VERDICT_SCHEMA = "contabench.statute_remeasure_bundle_verdict.v1"
PREFLIGHT_SCHEMA = "contabench.statute_remeasure_machine_preflight.v1"
WATCHDOG_SCHEMA = "contabench.statute_remeasure_watchdog_sample.v1"
PIN_TEST = (
    "tests/test_statute_mutants_report.py::"
    "test_committed_adoption_history_is_what_the_branch_gives_and_nothing_was_refuted"
)
PIN_KEYS = (
    "tests_said_to_stand_and_on_a_later_control_list",
    "tests_said_to_stand_and_not_listed_by_the_later_run",
)
GATE = "issue-21-mutant-report-policy"

# Protocol parameters. These are choices of this protocol, not measurements.
PARAMETERS: dict[str, Any] = {
    "pytest_timeout_seconds_per_pytest_process": 14400,
    "pytest_processes_at_a_time": 1,
    "python_series": "3.12",
    "min_free_gib_on_each_filesystem": 30,
    "watchdog_interval_seconds": 30,
    "watchdog_gap_seconds_read_as_a_pause": 120,
    "max_one_minute_load_before_start": 1.0,
    "control_probes_before_the_run_at_least": 1,
    "control_probes_after_the_run_at_least": 1,
}

# Read from the verifier's report of wave 20, which is not a file of this tree.
EXTERNAL_OBSERVATION = {
    "source": "contabench wave-20 independent verifier report (session attachment, not in the tree)",
    "what": (
        "a control-only rerun on the files of the report's run commit, serial, Python 3.12.16, "
        "through the script's own _prepare and pytest command"
    ),
    "control_failures_observed": 38,
    "report_control_failures_that_did_not_occur": 434,
    "standing": (
        "one run on one machine, uncommitted: evidence against the report's control list, not a "
        "replacement measurement and not an acceptance threshold of this protocol"
    ),
}

CLASSES = (
    (
        "refused_before_start",
        "the runner or a probe refused on a precondition before any measurement pytest process",
        "not a measurement outcome and not incomplete evidence of one: nothing was measured",
        "fix the precondition lawfully; never set the authorization variable or fabricate a receipt to pass it",
    ),
    (
        "incomplete_interrupted",
        "a pytest timeout, a killed or dead runner, a machine stop, or no completed journal state",
        "incomplete evidence: no verdict for any row that has no journal row, and no report",
        "keep the bundle; resume only the same content key with --require-journal, or start a new attempt with --fresh; never delete the journal",
    ),
    (
        "invalid_tree_moved",
        "the runner found a tracked file changed between start and end and wrote no report",
        "not one measurement: the copies were made from different trees",
        "keep the bundle; start a new attempt on a clean clone",
    ),
    (
        "invalid_bundle_incoherent",
        "the report, the journal, the probes and the environment capture do not describe one run",
        "not adoptable: provenance of the report cannot be shown from the bundle",
        "keep everything; do not repair a file by hand; a new attempt is a new bundle",
    ),
    (
        "invalid_disturbed",
        "the watchdog saw a pause, a foreign pytest process, a missing sample interval or a disk floor breach while a phase ran",
        "completed but not adoptable: the wave-20 failure mode; rows may be wrong in either direction for the control and only towards missing tests for a mutant",
        "keep the bundle and name the disturbed phases; start a new attempt on a quiet machine",
    ),
    (
        "invalid_control_unstable",
        "the control list of the run differs from a control probe made before or after it",
        "completed but not adoptable: which tests are byte gates is not established on this machine",
        "keep the bundle; publish the differing tests by name; diagnose from the retained probe output before any new attempt",
    ),
    (
        "valid_measurement",
        "none of the above",
        "a full control-plus-every-mutant measurement of the exact target commit; survivors and control failures are outcomes to publish, not failures of the run",
        "adopt under the adoption boundary; owner acceptance stays a separate question",
    ),
)
CLASS_ORDER = tuple(row[0] for row in CLASSES)


# ---------------------------------------------------------------- loading the instrument


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_sm(target: Path = ROOT):
    """The statute-mutant runner of `target`: the instrument is the target's, never this checkout's."""
    return load_module(
        target / "scripts/statute_mutants.py",
        "statute_mutants_of_" + hashlib.sha256(str(target.resolve()).encode()).hexdigest()[:12],
    )


def load_adoption(target: Path = ROOT):
    return load_module(
        target / "scripts/statute_report_adoption.py",
        "statute_report_adoption_of_"
        + hashlib.sha256(str(target.resolve()).encode()).hexdigest()[:12],
    )


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def render_json(value: object) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def utc_now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


# ---------------------------------------------------------------- the pin, read from history


def pin_reading(ad, runs: list[dict]) -> dict:
    """What the adoption-history builder gives for an ordered list of carried reports."""
    saved = ad.carried_reports
    ad.carried_reports = lambda root=ad.ROOT: runs
    try:
        past = ad.history(ad.ROOT)
    finally:
        ad.carried_reports = saved
    summary = past["summary"]
    hits = []
    for t in past["transitions"]:
        if not t["read"]:
            continue
        found = t["the_later_run_found"]["tests_said_to_stand"]
        if found["on_the_later_control_list"] or found["not_listed"] or t["refuted"]:
            hits.append(
                {
                    "report_of": t["report_of"],
                    "read_against_the_run_of": t["read_against_the_run_of"],
                    "on_the_later_control_list": found["on_the_later_control_list"],
                    "not_listed": found["not_listed"],
                    "refuted": t["refuted"],
                }
            )
    return {
        "order_of_runs": [r["report"]["run_on"]["commit"] for r in runs],
        "transitions": summary["transitions"],
        "transitions_read": summary["read"],
        "refuted": summary["refuted"],
        **{key: summary[key] for key in PIN_KEYS},
        "pin_holds": summary["read"] == summary["transitions"]
        and summary["refuted"] == []
        and all(summary[key] == 0 for key in PIN_KEYS),
        "transitions_with_a_hit": hits,
    }


def _with_candidate(runs: list[dict], report: dict, sha: str, label: str) -> list[dict]:
    """The carried list after `report` is committed: last committed of its run commit, moved last."""
    commit = report["run_on"]["commit"]
    kept = [r for r in runs if r["report"]["run_on"]["commit"] != commit]
    return [*kept, {"committed_in": label, "report_sha256": sha, "report": report}]


def pin_preview(candidate: Path, root: Path = ROOT) -> dict:
    """The pin as it would read after committing `candidate` as the tree's report. Writes nothing."""
    ad = load_adoption(root)
    data = candidate.read_bytes()
    report = json.loads(data.decode("utf-8"))
    runs = ad.carried_reports(root)
    return {
        "what": "the adoption-history pin as it would read with the candidate committed; nothing is copied, committed or run",
        "candidate": str(candidate),
        "candidate_sha256": _sha(data),
        "candidate_run_on": report.get("run_on"),
        "now": pin_reading(ad, runs),
        "with_candidate": pin_reading(ad, _with_candidate(runs, report, _sha(data), "candidate")),
    }


def exits(root: Path = ROOT) -> dict:
    """What each way out of the red pin does to the pin, read from git history. No test run.

    The two rows that need a report nobody has made use a structural stand-in: the bytes of an
    existing report with only the commit and suite hashes of the stand-in's tree. A stand-in says
    how the builder orders and pairs reports, never what a measurement would find.
    """
    ad = load_adoption(root)
    sm = ad.sm
    runs = ad.carried_reports(root)
    head = sm.head_commit(root)
    last, previous = runs[-1], runs[-2]

    def stand_in(base: dict, commit: str) -> dict:
        report = copy.deepcopy(base["report"])
        report["run_on"] = {"commit": commit, "tracked_files_changed": []}
        report["suite_file_sha256"] = ad.CommitTree(root, commit).hashes()
        return report

    withdrawn = _with_candidate(runs, previous["report"], previous["report_sha256"], "withdrawal")
    later = stand_in(previous, head)
    return {
        "as_committed": pin_reading(ad, runs),
        "withdraw_to_the_previous_report": {
            "what": "the report of the previous run is committed again in place of the present one",
            "stand_in": False,
            **pin_reading(ad, withdrawn),
        },
        "measure_a_later_tree_and_commit_its_report": {
            "what": "a report of a later commit is committed after the present one",
            "stand_in": True,
            **pin_reading(ad, _with_candidate(runs, later, "stand-in", "stand-in")),
        },
        "withdraw_then_measure_a_later_tree": {
            "what": "both of the above, in that order",
            "stand_in": True,
            **pin_reading(ad, _with_candidate(withdrawn, later, "stand-in", "stand-in")),
        },
        "measure_the_report_commit_again_and_commit_that_report": {
            "what": (
                "a new report of the present report's own run commit replaces it; the builder keeps "
                "one report for each run commit, the last committed"
            ),
            "stand_in": None,
            "pin_holds": None,
            "depends_on": (
                "the measurement: the pin holds when every test the previous report credits to a "
                "mutant fails again on that mutant, or is absent from the new control list and the "
                "row stopped at an earlier stage"
            ),
            "transition_that_would_be_read_again": {
                "report_of": previous["report"]["run_on"]["commit"],
                "read_against_the_run_of": last["report"]["run_on"]["commit"],
            },
        },
    }


# ---------------------------------------------------------------- the packet


def designed_against(root: Path = ROOT) -> dict:
    ad = load_adoption(root)
    runs = ad.carried_reports(root)
    last, previous = runs[-1], runs[-2]
    report, old = last["report"], previous["report"]
    control = report["control_failures_not_counted_as_kills"]
    old_control = old["control_failures_not_counted_as_kills"]
    committed = json.loads((root / ad.HISTORY_REL).read_text(encoding="utf-8"))
    tree_report = (root / "data/manifests/statute_mutants_report.json").read_bytes()
    return {
        "report": {
            "path": "data/manifests/statute_mutants_report.json",
            "sha256": _sha(tree_report),
            "is_the_last_report_history_carries": _sha(tree_report) == last["report_sha256"],
            "run_on": report["run_on"],
            "python": report.get("python"),
            "pytest_processes_at_a_time": report.get("pytest_processes_at_a_time"),
            "pytest_timeout_seconds_per_pytest_process": report.get(
                "pytest_timeout_seconds_per_pytest_process"
            ),
            "measurement_journal_run_id": report.get("measurement_journal_run_id"),
            "journal_is_in_the_tree": False,
            "n_mutants": report["n_mutants"],
            "n_killed_by_behaviour_test": report["n_killed_by_behaviour_test"],
            "n_survived": report["n_survived"],
            "n_control_failures": len(control),
        },
        "previous_report": {
            "run_on": old["run_on"],
            "python": old.get("python"),
            "n_control_failures": len(old_control),
            "control_failures_also_on_the_present_list": len(set(old_control) & set(control)),
            "control_failures_absent_from_the_present_list": sorted(
                set(old_control) - set(control)
            ),
        },
        "control_failures_new_in_the_present_report": len(set(control) - set(old_control)),
        "committed_history_summary": {
            key: committed["summary"][key] for key in ("transitions", "read", "refuted", *PIN_KEYS)
        },
        "pin": PIN_TEST,
    }


def instrument_facts(root: Path = ROOT) -> dict:
    """Facts of the runner the protocol leans on, read from its source so they cannot drift."""
    sm = load_sm(root)
    source = (root / "scripts/statute_mutants.py").read_text(encoding="utf-8")
    return {
        "runner": "scripts/statute_mutants.py",
        "heavy_authorization_variable": sm.HEAVY_ENV,
        "journal_mirror_variable": sm.MIRROR_ENV,
        "has_require_validation_receipt": "--require-validation-receipt" in source,
        "has_require_heavy_authorization": "--require-heavy-authorization" in source,
        "has_require_journal": "--require-journal" in source,
        "content_key_includes_the_python_version": "platform.python_version()]" in source,
        "pytest_child_environment_is_fixed_to": sorted(["PYTHONPATH", "PATH", "HOME"])
        if 'env={"PYTHONPATH": str(tree / "src"), "PATH": "/usr/bin:/bin", "HOME": str(tree)}'
        in source
        else None,
        "pytest_output_is_kept_by_the_runner": "capture_output=True" not in source,
        "default_pytest_timeout_seconds": sm.PYTEST_TIMEOUT_S,
        "n_mutants": len(sm.MUTANTS),
        "mutated_files": list(sm.MUTATED_FILES),
        "tests_never_run": list(sm.TESTS_NOT_RUN),
    }


def bundle_layout() -> list[dict]:
    return [
        {
            "path": "context.txt",
            "written_by": "block open-bundle",
            "holds": "target commit, bundle path, tool commit",
        },
        {
            "path": "preflight.json",
            "written_by": "machine-preflight",
            "holds": "interpreter, lock hash, disk, load, foreign pytest processes, temp directories, runner preconditions",
        },
        {
            "path": "watchdog.jsonl",
            "written_by": "watchdog",
            "holds": "one sample each interval: wall and monotonic clocks, load, free disk, pytest processes and their working directories",
        },
        {
            "path": "probes/<label>/probe.json, stdout.txt, stderr.txt",
            "written_by": "control-probe",
            "holds": "one control-only run with the complete pytest output the runner discards",
        },
        {
            "path": "journals/<key16>/<run_id>.jsonl, latest.json",
            "written_by": "the runner, through its mirror variable",
            "holds": "every journal byte: lifecycle entries, the control row and every mutant row",
        },
        {
            "path": "tmp/",
            "written_by": "the runner, through TMPDIR",
            "holds": "the primary journal, journals moved aside by --fresh, and the tree copies while a pytest process runs",
        },
        {
            "path": "run/<stamp>-<fresh|resume>.console.log, .exit-code",
            "written_by": "blocks measure-fresh and measure-resume",
            "holds": "console output and exit code of each runner process",
        },
        {
            "path": "tree-artifacts/",
            "written_by": "block close-bundle",
            "holds": "the report and its followers as the run and the builders wrote them",
        },
        {
            "path": "verdict.json",
            "written_by": "verify-bundle",
            "holds": "the class of the attempt and every problem found",
        },
        {
            "path": "SHA256SUMS",
            "written_by": "block close-bundle",
            "holds": "a hash of every file above",
        },
    ]


def command_blocks() -> list[dict]:
    p = PARAMETERS
    timeout = p["pytest_timeout_seconds_per_pytest_process"]
    tool = 'python3 "$STATUTE_REMEASURE_TOOL/scripts/statute_remeasure_protocol.py"'
    runner = (
        "env PYTHONPATH=src .venv/bin/python scripts/statute_mutants.py {mode}--jobs "
        f"{p['pytest_processes_at_a_time']} --pytest-timeout-seconds {timeout} "
        "--require-validation-receipt --require-heavy-authorization{journal}"
    )

    def measure(kind: str, mode: str, journal: str) -> str:
        return "\n".join(
            [
                "# Not under `set -e`: the exit code is evidence and is written before the shell stops.",
                'cd "$STATUTE_REMEASURE_TARGET"',
                f'attempt="$STATUTE_REMEASURE_BUNDLE/run/$(date -u +%Y%m%dT%H%M%SZ)-{kind}"',
                "set +e",
                runner.format(mode=mode, journal=journal) + ' 2>&1 | tee "$attempt.console.log"',
                'rc="${PIPESTATUS[0]}"',
                'printf \'%s\\n\' "$rc" | tee "$attempt.exit-code"',
                "set -e",
                "# Zero means a report was written, not that every mutant was killed.",
                'test "$rc" -eq 0',
            ]
        )

    return [
        {
            "id": "open-bundle",
            "heavy": False,
            "when": "once for each attempt, in a clean clone of the target commit; STATUTE_REMEASURE_TOOL is a checkout that has this script",
            "bash": "\n".join(
                [
                    "set -euo pipefail",
                    'test -f "$STATUTE_REMEASURE_TOOL/scripts/statute_remeasure_protocol.py"',
                    'export STATUTE_REMEASURE_TARGET="$(git rev-parse --show-toplevel)"',
                    'export STATUTE_REMEASURE_COMMIT="$(git rev-parse HEAD)"',
                    'export STATUTE_REMEASURE_BUNDLE="$HOME/contabench-durable/statute-remeasure/$STATUTE_REMEASURE_COMMIT/attempt-$(date -u +%Y%m%dT%H%M%SZ)"',
                    'mkdir -p "$STATUTE_REMEASURE_BUNDLE"/{run,tmp,journals,probes}',
                    'export TMPDIR="$STATUTE_REMEASURE_BUNDLE/tmp"',
                    'export CONTABENCH_STATUTE_MUTANT_JOURNAL_MIRROR_DIR="$STATUTE_REMEASURE_BUNDLE/journals"',
                    'printf \'target_commit=%s\\nbundle=%s\\ntool_commit=%s\\n\' "$STATUTE_REMEASURE_COMMIT" "$STATUTE_REMEASURE_BUNDLE" "$(git -C "$STATUTE_REMEASURE_TOOL" rev-parse HEAD)" | tee "$STATUTE_REMEASURE_BUNDLE/context.txt"',
                    'test -z "$(git status --porcelain --untracked-files=no)"',
                    f'UV_PYTHON={p["python_series"]} uv sync --locked --extra dev 2>&1 | tee "$STATUTE_REMEASURE_BUNDLE/run/uv-sync.console.log"',
                ]
            ),
        },
        {
            "id": "reopen-bundle",
            "heavy": False,
            "when": "in a new shell that continues an attempt; the same bundle, never a new one",
            "bash": "\n".join(
                [
                    "set -euo pipefail",
                    'test -d "$STATUTE_REMEASURE_BUNDLE/journals"',
                    'export STATUTE_REMEASURE_TARGET="$(git rev-parse --show-toplevel)"',
                    'export STATUTE_REMEASURE_COMMIT="$(git rev-parse HEAD)"',
                    'grep -qx "target_commit=$STATUTE_REMEASURE_COMMIT" "$STATUTE_REMEASURE_BUNDLE/context.txt"',
                    'export TMPDIR="$STATUTE_REMEASURE_BUNDLE/tmp"',
                    'export CONTABENCH_STATUTE_MUTANT_JOURNAL_MIRROR_DIR="$STATUTE_REMEASURE_BUNDLE/journals"',
                ]
            ),
        },
        {
            "id": "machine-preflight",
            "heavy": False,
            "when": "after open-bundle, with the heavyweight-authorization variable already set by the authorized lane outside these blocks",
            "bash": "\n".join(
                [
                    "set -euo pipefail",
                    f'{tool} machine-preflight --target "$STATUTE_REMEASURE_TARGET" --bundle "$STATUTE_REMEASURE_BUNDLE"',
                ]
            ),
        },
        {
            "id": "watchdog-start",
            "heavy": False,
            "when": "before the first probe; it runs until watchdog-stop and never kills anything",
            "bash": "\n".join(
                [
                    "set -euo pipefail",
                    f'nohup {tool} watchdog --bundle "$STATUTE_REMEASURE_BUNDLE" >>"$STATUTE_REMEASURE_BUNDLE/run/watchdog.console.log" 2>&1 &',
                    'printf \'%s\\n\' "$!" | tee "$STATUTE_REMEASURE_BUNDLE/run/watchdog.pid"',
                ]
            ),
        },
        {
            "id": "control-probe-before",
            "heavy": True,
            "when": "before the measurement; one whole-suite pytest process",
            "bash": "\n".join(
                [
                    "set -euo pipefail",
                    f'{tool} control-probe --target "$STATUTE_REMEASURE_TARGET" --bundle "$STATUTE_REMEASURE_BUNDLE" --label "pre-$(date -u +%Y%m%dT%H%M%SZ)"',
                ]
            ),
        },
        {
            "id": "measure-fresh",
            "heavy": True,
            "when": "the first runner process of an attempt",
            "bash": measure("fresh", "--fresh ", ""),
        },
        {
            "id": "measure-resume",
            "heavy": True,
            "when": "only to continue an interrupted attempt of the same content key, after reopen-bundle; an alternative to measure-fresh, never a second half",
            "bash": measure("resume", "", " --require-journal"),
        },
        {
            "id": "control-probe-after",
            "heavy": True,
            "when": "after the runner exited zero and before any follower is rebuilt",
            "bash": "\n".join(
                [
                    "set -euo pipefail",
                    "test -z \"$(git -C \"$STATUTE_REMEASURE_TARGET\" status --porcelain --untracked-files=no -- . ':!data/manifests/statute_mutants_report.json' ':!data/manifests/statute_mutants_freshness.json' ':!data/manifests/statute_mutants_report_origin.json')\"",
                    f'{tool} control-probe --target "$STATUTE_REMEASURE_TARGET" --bundle "$STATUTE_REMEASURE_BUNDLE" --label "post-$(date -u +%Y%m%dT%H%M%SZ)" --after-run',
                ]
            ),
        },
        {
            "id": "watchdog-stop",
            "heavy": False,
            "when": "after the last probe",
            "bash": "\n".join(
                [
                    "set -euo pipefail",
                    'touch "$STATUTE_REMEASURE_BUNDLE/watchdog.stop"',
                    'while kill -0 "$(cat "$STATUTE_REMEASURE_BUNDLE/run/watchdog.pid")" 2>/dev/null; do sleep 1; done',
                ]
            ),
        },
        {
            "id": "close-bundle",
            "heavy": False,
            "when": "after watchdog-stop, whatever the outcome; an attempt that failed is closed and kept like one that did not",
            "bash": "\n".join(
                [
                    "set -euo pipefail",
                    'cd "$STATUTE_REMEASURE_TARGET"',
                    'for f in data/manifests/statute_mutants_report.json data/manifests/statute_mutants_freshness.json; do install -D "$f" "$STATUTE_REMEASURE_BUNDLE/tree-artifacts/$f"; done',
                    "set +e",
                    f'{tool} verify-bundle --target "$STATUTE_REMEASURE_TARGET" --bundle "$STATUTE_REMEASURE_BUNDLE"',
                    'printf \'%s\\n\' "$?" | tee "$STATUTE_REMEASURE_BUNDLE/run/verify-bundle.exit-code"',
                    "set -e",
                    '(cd "$STATUTE_REMEASURE_BUNDLE" && find . -type f ! -name SHA256SUMS ! -path "./tmp/statute-mutant-*" -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS)',
                    'tar -C "$(dirname "$STATUTE_REMEASURE_BUNDLE")" --exclude="tmp/statute-mutant-*" -czf "$STATUTE_REMEASURE_BUNDLE.tar.gz" "$(basename "$STATUTE_REMEASURE_BUNDLE")"',
                    'sha256sum "$STATUTE_REMEASURE_BUNDLE.tar.gz" | tee "$STATUTE_REMEASURE_BUNDLE.tar.gz.sha256"',
                ]
            ),
        },
        {
            "id": "pin-preview",
            "heavy": False,
            "when": "in the integration checkout, before the report of a valid attempt is committed there",
            "bash": "\n".join(
                [
                    "set -euo pipefail",
                    'python3 scripts/statute_remeasure_protocol.py pin-preview --candidate "$STATUTE_REMEASURE_BUNDLE/tree-artifacts/data/manifests/statute_mutants_report.json" | tee "$STATUTE_REMEASURE_BUNDLE/run/pin-preview.json"',
                ]
            ),
        },
    ]


def protocol(root: Path = ROOT) -> dict:
    against = designed_against(root)
    ways = exits(root)
    instrument = instrument_facts(root)
    report_commit = against["report"]["run_on"]["commit"]
    p = PARAMETERS
    return {
        "schema": SCHEMA,
        "what": (
            "the protocol under which the statute-mutant report is measured again after the "
            "wave-20 control list failed to reproduce: journal retention, control baseline "
            "reproduction, interpreter pinning, disk and timeouts, acceptance, the adoption "
            "boundary and the classification of every way an attempt can end"
        ),
        "what_it_is_not": [
            "a measurement: no mutant was planted and no pytest process was started to write it",
            "authorization to run: the heavyweight-authorization variable is set outside it, by an explicitly authorized lane",
            f"an owner decision: {GATE} stays open and no adoption class is chosen",
            "a reading of the two wave-20 kills: the pin is not edited, relaxed or explained away",
            "validation of any commit",
        ],
        "written_by": "scripts/statute_remeasure_protocol.py --write; reads the committed reports and git history",
        "state": "prepared_not_executed",
        "must_not_run_while": "the base is red: the runner's own precondition refuses a commit without a green exact validation receipt, and this protocol adds no way around it",
        "designed_against": against,
        "external_observation_not_in_the_tree": EXTERNAL_OBSERVATION,
        "instrument": instrument,
        "parameters_chosen_by_this_protocol": p,
        "pin_exits_read_from_history": ways,
        "what_the_exits_show": {
            "withdrawal_alone_clears_the_pin": ways["withdraw_to_the_previous_report"]["pin_holds"],
            "a_later_tree_measurement_alone_clears_the_pin": ways[
                "measure_a_later_tree_and_commit_its_report"
            ]["pin_holds"],
            "withdrawal_then_a_later_tree_measurement_clears_the_pin": ways[
                "withdraw_then_measure_a_later_tree"
            ]["pin_holds"],
            "why": (
                "the builder reads git history and keeps the last committed report of every run "
                "commit. The present report stays in history under its run commit whatever is "
                "committed after it, so the transition that carries the hits is read again on "
                "every later tree. Only a later committed report of that same run commit "
                "replaces it"
            ),
            "deadlock": (
                "the head cannot be measured while it is red (the runner requires a green exact "
                "validation receipt), and measuring the head would not clear the pin that makes "
                "it red. The current-tree measurement therefore cannot be the first step"
            ),
            "stand_in_caveat": "rows marked stand_in show how reports are ordered and paired, not what a measurement would find",
        },
        "phases": [
            {
                "id": "P0-hold",
                "who": "everyone",
                "does": "nothing is measured. The red pin, the report and the history stay as committed",
                "leaves_when": "integration or the owner names the lane authorized to run P1 and the machine it runs on",
            },
            {
                "id": "P1-baseline-reproduction",
                "who": "one explicitly authorized heavy lane on a quiet machine",
                "target": {
                    "commit": report_commit,
                    "why": "the run commit of the report whose control list did not reproduce; the only target whose report can replace it in history",
                },
                "does": "one attempt under the attempt procedure below, on a clean clone of the target",
                "precondition": "a green exact validation receipt of the target commit in the clone's receipt store, made or adopted through the receipt tooling; the runner checks it",
                "asks": "does the committed control list reproduce on a quiet machine with everything retained",
                "outcomes": {
                    "valid_and_control_equals_the_committed_list": "the committed report is reproduced; the disturbance hypothesis is refuted; the pin stays red on evidence and goes to the owner with both bundles",
                    "valid_and_control_differs_from_the_committed_list": "the committed report is not reproduced by a retained, stable measurement; the new report is the candidate that replaces it",
                    "any_other_class": "no conclusion; the committed report stays unreproduced and unreplaced",
                },
            },
            {
                "id": "P2-adopt-baseline",
                "who": "integration",
                "does": "pin-preview with the P1 report, then the adoption boundary below",
                "outcomes": {
                    "preview_pin_holds": "commit the report and the bundle record; rebuild followers through owning builders",
                    "preview_pin_does_not_hold": "do not edit the pin. Commit nothing as a fix; the result is a second, retained measurement that says the same thing, and it goes to the owner",
                },
            },
            {
                "id": "P3-green-base",
                "who": "integration",
                "does": "`make validate-receipt` of the head that carries the adopted baseline",
                "leaves_when": "the receipt is green. A red or interrupted receipt stops the protocol here; P4 is refused by the runner",
            },
            {
                "id": "P4-current-tree-measurement",
                "who": "one explicitly authorized heavy lane on a quiet machine",
                "target": {
                    "commit": None,
                    "why": "the green integration head of P3, named by integration; deliberately not written here",
                },
                "does": "one attempt under the same attempt procedure",
            },
            {
                "id": "P5-adopt-current-tree",
                "who": "integration",
                "does": "pin-preview, the adoption boundary, then the post-run blocks of docs/STATUTE_MUTANT_RERUN_READINESS.md (freshness, adoption, checks)",
                "leaves_open": f"owner acceptance ({GATE})",
            },
        ],
        "attempt_procedure": {
            "order": [
                "open-bundle",
                "machine-preflight",
                "watchdog-start",
                "control-probe-before",
                "measure-fresh",
                "control-probe-after",
                "watchdog-stop",
                "close-bundle",
            ],
            "on_interruption": "reopen-bundle, machine-preflight, then measure-resume in the same bundle; the attempt is then read as a whole by verify-bundle and a pause seen by the watchdog still makes it disturbed",
            "blocks": command_blocks(),
            "bundle_layout": bundle_layout(),
        },
        "journal_retention": [
            "the mirror variable points into the bundle, so every journal byte is in the bundle the moment it is written",
            "TMPDIR points into the bundle, so the primary journal and any journal moved aside by --fresh are not in a shared /tmp",
            "no file of a bundle is deleted, edited or overwritten; a second attempt is a second bundle",
            "the bundle of every attempt is closed, hashed and archived whatever its class",
            "the report names its journal by run id; verify-bundle refuses a report whose control list or rows are not the journal's",
            "what is committed with an adopted report: the journal file, verdict.json, preflight.json, the probe records, SHA256SUMS and the archive's hash, under data/integration/statute_remeasure/<run commit>/<attempt>/; the archive itself is attached to the integration report when its size does not suit the tree",
            "a report whose journal cannot be produced is not adopted. The wave-20 report is in that state",
        ],
        "control_baseline_reproduction": {
            "why": "the runner makes one control run and discards pytest's output, so an inflated control list can neither be seen nor explained afterwards",
            "probe": "control-probe calls the target runner's own _prepare and _pytest with no mutant, so the tree copy, command, deselections, environment and timeout are the runner's; it only keeps what the runner throws away",
            "retained_for_each_probe": [
                "the failing node ids as the runner parses them",
                "complete stdout and stderr",
                "exit code, command line and child environment",
                "start, end and interpreter",
            ],
            "rule": "the control list in the journal equals, as a set, the list of every completed probe before and after the run",
            "no_tolerance": "one differing test makes the attempt invalid_control_unstable; the test is named, not averaged away",
            "reference_comparisons_recorded_not_required": [
                "against the committed report's control list",
                "against the previous report's control list",
            ],
            "expected_and_not_asserted": "tests that need the git checkout the copy lacks, and byte gates of the mutated files, fail in any control; the count is whatever the stable probes give",
        },
        "interpreter_pinning": {
            "rule": "one interpreter for the probes, the run and any resume: the runner's content key includes the full Python version, so a patch-level change is a different content key and a resume with --require-journal refuses",
            "pin": f"`UV_PYTHON={p['python_series']} uv sync --locked --extra dev` in the target clone; `.venv/bin/python` runs the runner",
            "recorded_by_machine_preflight": [
                "python -VV and the resolved interpreter path with its sha256",
                "uv version",
                "uv.lock sha256",
                "sha256 of the installed distribution list",
                "/usr/bin/git version (the child PATH is /usr/bin:/bin)",
                "kernel and OS release",
            ],
            "reference": {
                "python_of_the_committed_report": against["report"]["python"],
                "python_of_the_previous_report": against["previous_report"]["python"],
            },
            "p1_rule": "P1 uses the patch version the committed report records when uv can provide it; another patch version is recorded as a deviation that limits what a difference from the committed list can be attributed to, and does not void the measurement of that interpreter",
            "not_claimed": "nothing about other interpreters; the hosted jobs' interpreters are not measured by this protocol",
        },
        "disk_and_timeouts": {
            "free_space_floor_gib": p["min_free_gib_on_each_filesystem"],
            "filesystems": [
                "the bundle",
                "/tmp (pytest's own base directory: the runner fixes the child environment and does not pass TMPDIR on)",
            ],
            "checked": "by machine-preflight before the start and by every watchdog sample; a sample below the floor while a phase runs makes the attempt disturbed",
            "per_pytest_timeout_seconds": p["pytest_timeout_seconds_per_pytest_process"],
            "timeout_reading": "interruption evidence, never a verdict and never a failed test",
            "no_overall_deadline": "the watchdog observes and never kills; an operator who stops the runner has made an interruption, recorded as one",
            "workers": p["pytest_processes_at_a_time"],
        },
        "quiet_machine": {
            "why": "the wave-20 measurement finished after a shared-worker pause, and the failures that did not reproduce cluster in tests that read the copied tree, git or generated files. The cause is unproven; the protocol removes the candidates instead of choosing one",
            "candidates_not_proven": [
                "another worker's pytest sessions sharing /tmp/pytest-of-<user> with the measurement",
                "a cleanup of /tmp while a phase ran",
                "a machine pause or snapshot while a phase ran",
                "disk exhaustion",
            ],
            "required": [
                "a machine no other worker, workflow agent or validation run uses for the whole attempt",
                "no cleanup job or manual cleanup of /tmp or of the bundle",
                "no pytest process other than the attempt's own, at preflight and in every watchdog sample",
                f"one-minute load at most {p['max_one_minute_load_before_start']} at preflight",
                "no suspend, snapshot or sleep: on a session machine the operator keeps the session awake or uses a machine that does not sleep",
            ],
            "detected_by": f"watchdog samples every {p['watchdog_interval_seconds']} s; two consecutive samples more than {p['watchdog_gap_seconds_read_as_a_pause']} s apart by wall clock, while a phase ran, are read as a pause",
        },
        "acceptance_criteria": [
            {
                "id": "A01",
                "holds_when": "the target clone is at the named commit with no tracked file changed, before and after",
                "checked_by": "runner, verify-bundle",
            },
            {
                "id": "A02",
                "holds_when": "a green exact validation receipt and heavyweight authorization of that commit existed before the first pytest process",
                "checked_by": "runner, control-probe, machine-preflight",
            },
            {
                "id": "A03",
                "holds_when": "the runner exited zero and the journal state is completed",
                "checked_by": "verify-bundle",
            },
            {
                "id": "A04",
                "holds_when": "the report names the target commit, the journal's run id, one worker and the protocol's timeout",
                "checked_by": "verify-bundle",
            },
            {
                "id": "A05",
                "holds_when": "the report's control list and rows are the journal's, and the rows are the script's mutants once each in script order",
                "checked_by": "verify-bundle",
            },
            {
                "id": "A06",
                "holds_when": "at least one completed control probe before the run and one after it are in the bundle",
                "checked_by": "verify-bundle",
            },
            {
                "id": "A07",
                "holds_when": "every completed probe gives the journal's control list as a set",
                "checked_by": "verify-bundle",
            },
            {
                "id": "A08",
                "holds_when": "the probes, the preflight and the report name one Python version",
                "checked_by": "verify-bundle",
            },
            {
                "id": "A09",
                "holds_when": "watchdog samples cover every phase from the first probe to the last with no gap read as a pause",
                "checked_by": "verify-bundle",
            },
            {
                "id": "A10",
                "holds_when": "no sample shows a foreign pytest process or free space below the floor",
                "checked_by": "verify-bundle",
            },
            {
                "id": "A11",
                "holds_when": "the bundle is closed: verdict.json, SHA256SUMS and the archive hash exist",
                "checked_by": "block close-bundle",
            },
            {
                "id": "A12",
                "holds_when": "no probe or runner process of the attempt timed out or was interrupted without that being in the journal or probe record",
                "checked_by": "verify-bundle",
            },
        ],
        "acceptance_is_not": [
            "a number of killed mutants: a survivor is a valid outcome",
            "a size of the control list: the list is whatever the stable probes give",
            "agreement with the committed report, the previous report or the verifier's rerun",
            "the pin holding: that is read after adoption and is not a property of the measurement",
            f"owner acceptance ({GATE})",
        ],
        "adoption_boundary": {
            "a_measuring_lane_may": [
                "run one attempt when explicitly authorized, close and archive its bundle",
                "push a branch that holds the report and the bundle record as produced",
                "report the class and every problem verify-bundle found",
            ],
            "a_measuring_lane_may_not": [
                "call its report current-tree evidence of any commit but the one it ran on",
                "edit the pin, the history, a row, a control list or a hash",
                "rebuild integration followers or claim validation",
            ],
            "integration_adopts_only_when": [
                "verify-bundle of the committed bundle record gives valid_measurement",
                "pin-preview output is kept in the bundle and read before the commit",
                "the report is committed byte for byte, with the origin file the adoption script describes when the run commit is not the adopting commit",
                "freshness, adoption, history and the readiness package are rebuilt by their builders, not typed",
                "the adopting head then gets its own `make validate-receipt`; the measurement does not validate it",
            ],
            "what_adoption_may_say": "a full control-plus-every-mutant measurement of the named commit, with its class, survivors and control failures; nothing about a later tree beyond what the adoption class of that tree says",
            "the_wave_20_report": "stays in history as committed. It is not deleted from history, not relabelled and not read around; it is superseded only by a retained valid measurement of the same run commit, or left standing with the pin red",
        },
        "failure_classification": [
            {"class": c, "when": when, "reading": reading, "then": then}
            for c, when, reading, then in CLASSES
        ],
        "classification_rules": [
            "classes are tested in the order listed and the first that applies is the class; every problem found is still listed",
            "an attempt that cannot be read (no journal, no exit code) is incomplete_interrupted, never valid and never a failure",
            "a disturbed or unstable attempt is not rerun into the same bundle and not averaged with another",
            "no class is a test failure, a mutant verdict or a validation outcome",
        ],
        "limits": [
            "prepared on a red base and never executed end to end: the heavy blocks were parsed and their refusals exercised, not run",
            "the quiet-machine checks see pytest processes and clock gaps; they cannot prove that nothing else touched /tmp",
            "pytest's base directory stays under /tmp because the runner fixes the child environment; isolating it needs a change to the runner, which changes the content key and is not made here",
            "the runner still discards pytest output for mutant rows; only control probes retain it",
            "scripts, data files and documents tests read remain outside the report's hash scope",
            "the cause of the wave-20 control list is unproven and this protocol does not establish it",
        ],
    }


# ---------------------------------------------------------------- the document


def _table(headers: list[str], rows: list[list[object]]) -> list[str]:
    def cell(value: object) -> str:
        return str(value).replace("|", "\\|").replace("\n", "<br>")

    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return out


def render_doc(doc: dict) -> str:
    a = doc["designed_against"]
    rep, old = a["report"], a["previous_report"]
    ext = doc["external_observation_not_in_the_tree"]
    ways = doc["pin_exits_read_from_history"]
    lines = [
        "# Statute-mutant re-measurement protocol",
        "",
        "Written by `scripts/statute_remeasure_protocol.py --write` from the committed reports and git history; "
        f"compared byte for byte by the same script without arguments. The data is `{OUT_REL}`. Do not edit by hand.",
        "",
        f"**State: {doc['state']}.** {doc['must_not_run_while'][0].upper()}{doc['must_not_run_while'][1:]}.",
        "",
        "This document is not:",
        "",
        *[f"- {line}" for line in doc["what_it_is_not"]],
        "",
        "## 1. What it answers",
        "",
        *_table(
            ["Quantity", "Value", "Read from"],
            [
                ["run commit of the committed report", f"`{rep['run_on']['commit']}`", rep["path"]],
                [
                    "mutants, killed, survivors",
                    f"{rep['n_mutants']}, {rep['n_killed_by_behaviour_test']}, {rep['n_survived']}",
                    rep["path"],
                ],
                [
                    "control failures in the committed report",
                    rep["n_control_failures"],
                    rep["path"],
                ],
                [
                    "control failures in the previous report",
                    old["n_control_failures"],
                    f"git history, run of `{old['run_on']['commit'][:7]}`",
                ],
                [
                    "of those, also on the present list",
                    old["control_failures_also_on_the_present_list"],
                    "both reports",
                ],
                [
                    "control failures new in the present report",
                    a["control_failures_new_in_the_present_report"],
                    "both reports",
                ],
                [
                    "journal run id; journal in the tree",
                    f"`{rep['measurement_journal_run_id']}`; {rep['journal_is_in_the_tree']}",
                    rep["path"],
                ],
                [
                    "tests said to stand and on a later control list (pinned at 0)",
                    a["committed_history_summary"][PIN_KEYS[0]],
                    "data/manifests/statute_report_adoption_history.json",
                ],
            ],
        ),
        "",
        f"Not in the tree: {ext['what']} gave {ext['control_failures_observed']} control failures; "
        f"{ext['report_control_failures_that_did_not_occur']} of the committed list did not occur. Source: {ext['source']}. {ext['standing'][0].upper()}{ext['standing'][1:]}.",
        "",
        f"Pin: `{a['pin']}`.",
        "",
        "## 2. What each way out does to the pin",
        "",
        "Read from git history by the adoption-history builder with the list of carried reports reordered; no test was run.",
        "",
        *_table(
            ["Way out", "Stand-in report?", "On a later control list", "Not listed", "Pin holds"],
            [
                [
                    "as committed",
                    "no",
                    ways["as_committed"][PIN_KEYS[0]],
                    ways["as_committed"][PIN_KEYS[1]],
                    ways["as_committed"]["pin_holds"],
                ],
                *[
                    [
                        w["what"],
                        "yes" if w["stand_in"] else "no",
                        w[PIN_KEYS[0]],
                        w[PIN_KEYS[1]],
                        w["pin_holds"],
                    ]
                    for key, w in ways.items()
                    if key != "as_committed" and w["stand_in"] is not None
                ],
                [
                    ways["measure_the_report_commit_again_and_commit_that_report"]["what"],
                    "not simulated",
                    "depends on the measurement",
                    "depends on the measurement",
                    "depends on the measurement",
                ],
            ],
        ),
        "",
        *[
            f"- **{key.replace('_', ' ')}:** {value}"
            for key, value in doc["what_the_exits_show"].items()
        ],
        "",
        f"The last row holds when: {ways['measure_the_report_commit_again_and_commit_that_report']['depends_on']}.",
        "",
        "## 3. Phases",
        "",
    ]
    for phase in doc["phases"]:
        lines.append(f"### {phase['id']} ({phase['who']})")
        lines.append("")
        for key in ("does", "precondition", "asks", "leaves_when", "leaves_open"):
            if key in phase:
                lines.append(f"- **{key.replace('_', ' ')}:** {phase[key]}")
        if "target" in phase:
            commit = phase["target"]["commit"]
            lines.append(
                f"- **target:** {'`' + commit + '`' if commit else 'not written here'} — {phase['target']['why']}"
            )
        for name, text in phase.get("outcomes", {}).items():
            lines.append(f"- **if {name.replace('_', ' ')}:** {text}")
        lines.append("")
    proc = doc["attempt_procedure"]
    lines += [
        "## 4. One attempt",
        "",
        "Order: " + " → ".join(f"`{b}`" for b in proc["order"]) + ".",
        "",
        f"On interruption: {proc['on_interruption']}.",
        "",
        "The blocks are parsed by `bash -n` in `selftest`. Blocks marked heavy start whole-suite pytest processes and are refused by the runner's own preconditions on a red base.",
        "",
    ]
    for block in proc["blocks"]:
        lines += [
            f"#### `{block['id']}`" + (" (heavy)" if block["heavy"] else ""),
            "",
            f"When: {block['when']}.",
            "",
            "```bash",
            block["bash"],
            "```",
            "",
        ]
    lines += [
        "Bundle layout:",
        "",
        *_table(
            ["Path", "Written by", "Holds"],
            [[f"`{r['path']}`", r["written_by"], r["holds"]] for r in proc["bundle_layout"]],
        ),
        "",
        "## 5. Journal retention",
        "",
        *[f"- {line}" for line in doc["journal_retention"]],
        "",
        "## 6. Control baseline reproduction",
        "",
    ]
    cb = doc["control_baseline_reproduction"]
    lines += [
        f"- **why:** {cb['why']}",
        f"- **probe:** {cb['probe']}",
        "- **retained for each probe:** " + "; ".join(cb["retained_for_each_probe"]),
        f"- **rule:** {cb['rule']}",
        f"- **no tolerance:** {cb['no_tolerance']}",
        "- **recorded, not required:** comparison "
        + " and ".join(cb["reference_comparisons_recorded_not_required"]),
        f"- **expected and not asserted:** {cb['expected_and_not_asserted']}",
        "",
        "## 7. Interpreter pinning",
        "",
    ]
    ip = doc["interpreter_pinning"]
    lines += [
        f"- **rule:** {ip['rule']}",
        f"- **pin:** {ip['pin']}",
        "- **recorded by machine-preflight:** " + "; ".join(ip["recorded_by_machine_preflight"]),
        f"- **reference:** the committed report records Python {ip['reference']['python_of_the_committed_report']}, the previous report {ip['reference']['python_of_the_previous_report']}",
        f"- **P1:** {ip['p1_rule']}",
        f"- **not claimed:** {ip['not_claimed']}",
        "",
        "## 8. Disk, timeouts and a quiet machine",
        "",
    ]
    dt, qm = doc["disk_and_timeouts"], doc["quiet_machine"]
    lines += [
        f"- **free space floor:** {dt['free_space_floor_gib']} GiB on each of: "
        + "; ".join(dt["filesystems"]),
        f"- **checked:** {dt['checked']}",
        f"- **timeout:** {dt['per_pytest_timeout_seconds']} s for each pytest process, {dt['workers']} process at a time; {dt['timeout_reading']}",
        f"- **no overall deadline:** {dt['no_overall_deadline']}",
        f"- **why a quiet machine:** {qm['why']}",
        "- **candidate causes, none proven:** " + "; ".join(qm["candidates_not_proven"]),
        *[f"- **required:** {line}" for line in qm["required"]],
        f"- **detected by:** {qm['detected_by']}",
        "",
        "## 9. Acceptance criteria",
        "",
        "An attempt is `valid_measurement` when all of these hold.",
        "",
        *_table(
            ["Id", "Holds when", "Checked by"],
            [[r["id"], r["holds_when"], r["checked_by"]] for r in doc["acceptance_criteria"]],
        ),
        "",
        "Acceptance is not:",
        "",
        *[f"- {line}" for line in doc["acceptance_is_not"]],
        "",
        "## 10. Adoption boundary",
        "",
    ]
    ab = doc["adoption_boundary"]
    lines += [
        *[f"- **a measuring lane may:** {line}" for line in ab["a_measuring_lane_may"]],
        *[f"- **a measuring lane may not:** {line}" for line in ab["a_measuring_lane_may_not"]],
        *[
            f"- **integration adopts only when:** {line}"
            for line in ab["integration_adopts_only_when"]
        ],
        f"- **what adoption may say:** {ab['what_adoption_may_say']}",
        f"- **the wave-20 report:** {ab['the_wave_20_report']}",
        "",
        "## 11. Failure classification",
        "",
        *_table(
            ["Class", "When", "Reading", "Then"],
            [
                [f"`{r['class']}`", r["when"], r["reading"], r["then"]]
                for r in doc["failure_classification"]
            ],
        ),
        "",
        *[f"- {line}" for line in doc["classification_rules"]],
        "",
        "## 12. Limits",
        "",
        *[f"- {line}" for line in doc["limits"]],
        "",
    ]
    return "\n".join(lines)


def write_outputs(root: Path = ROOT) -> None:
    doc = protocol(root)
    (root / OUT_REL).write_text(render_json(doc), encoding="utf-8")
    (root / DOC_REL).write_text(render_doc(doc), encoding="utf-8")
    print(f"{OUT_REL} and {DOC_REL} written")


def compare_outputs(root: Path = ROOT) -> list[str]:
    doc = protocol(root)
    problems = []
    for rel, text in ((OUT_REL, render_json(doc)), (DOC_REL, render_doc(doc))):
        path = root / rel
        if not path.exists():
            problems.append(
                f"{rel}: not in the tree: python scripts/statute_remeasure_protocol.py --write"
            )
        elif path.read_text(encoding="utf-8") != text:
            problems.append(
                f"{rel} is not what this tree gives: python scripts/statute_remeasure_protocol.py --write"
            )
    return problems


# ---------------------------------------------------------------- observer tools


def _run_text(cmd: list[str], cwd: Path | None = None) -> str | None:
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (proc.stdout + proc.stderr).strip() if proc.returncode == 0 else None


def pytest_processes() -> list[dict]:
    """Every process whose command line names pytest, with its working directory."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            argv = (entry / "cmdline").read_bytes().split(b"\0")
            cwd = os.readlink(entry / "cwd")
        except OSError:
            continue
        words = [a.decode("utf-8", "replace") for a in argv if a]
        if any(Path(w).name in ("pytest", "py.test") for w in words[:3]) or (
            "-m" in words and "pytest" in words[words.index("-m") + 1 : words.index("-m") + 2]
        ):
            found.append({"pid": int(entry.name), "cwd": cwd, "cmdline": " ".join(words)[:300]})
    return sorted(found, key=lambda row: row["pid"])


def foreign(processes: list[dict], bundle: Path) -> list[dict]:
    """Pytest processes that are not the attempt's own: theirs run in a tree copy under the bundle."""
    own = str((bundle / "tmp").resolve()) + os.sep
    return [p for p in processes if not (p["cwd"] + os.sep).startswith(own)]


def free_gib(path: Path) -> float:
    usage = shutil.disk_usage(path)
    return round(usage.free / 2**30, 2)


def sample(bundle: Path) -> dict:
    processes = pytest_processes()
    user_tmp = (
        Path("/tmp")
        / f"pytest-of-{os.environ.get('USER') or os.environ.get('LOGNAME') or 'unknown'}"
    )
    try:
        tmp_entries: int | None = len(list(user_tmp.iterdir()))
    except OSError:
        tmp_entries = None
    return {
        "schema": WATCHDOG_SCHEMA,
        "at": utc_now(),
        "wall": round(time.time(), 3),
        "monotonic": round(time.monotonic(), 3),
        "load_1m": os.getloadavg()[0],
        "free_gib_bundle": free_gib(bundle),
        "free_gib_tmp": free_gib(Path("/tmp")),
        "pytest_processes": len(processes),
        "foreign_pytest_processes": foreign(processes, bundle),
        "pytest_base_directory_entries": tmp_entries,
    }


def watchdog(bundle: Path, samples: int | None, interval: float) -> int:
    out = bundle / "watchdog.jsonl"
    stop = bundle / "watchdog.stop"
    taken = 0
    while True:
        with out.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(sample(bundle), ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        taken += 1
        if stop.exists() or (samples is not None and taken >= samples):
            return 0
        time.sleep(interval)


def machine_preflight(target: Path, bundle: Path) -> int:
    sm = load_sm(target)
    p = PARAMETERS
    venv = target / ".venv/bin/python"
    version = _run_text([str(venv), "-c", "import platform; print(platform.python_version())"])
    resolved = _run_text(
        [str(venv), "-c", "import sys, os; print(os.path.realpath(sys.executable))"]
    )
    freeze = _run_text(["uv", "pip", "freeze", "--python", str(venv)], cwd=target)
    head = sm.head_commit(target)
    key_dir = sm._mirror_key_dir(sm._tree_key())
    observed = {
        "target": str(target),
        "head": head,
        "tracked_status_lines": sm.tracked_status_lines(target),
        "venv_python": version,
        "venv_python_vv": _run_text([str(venv), "-VV"]),
        "interpreter_path": resolved,
        "interpreter_sha256": _sha(Path(resolved).read_bytes()) if resolved else None,
        "uv_version": _run_text(["uv", "--version"]),
        "uv_lock_sha256": _sha((target / "uv.lock").read_bytes()),
        "installed_distributions_sha256": _sha(freeze.encode()) if freeze else None,
        "git_version_on_the_child_path": _run_text(["/usr/bin/git", "--version"]),
        "kernel": platform.release(),
        "os": platform.platform(),
        "sample": sample(bundle),
        "tmpdir": tempfile.gettempdir(),
        "mirror_dir": os.environ.get(sm.MIRROR_ENV),
        "live_lock": sm._live_lock(key_dir / "active-lock.json"),
        "validation_receipt_refusal": sm.validation_receipt_refusal(head, target),
        "heavy_authorization_names_head": os.environ.get(sm.HEAVY_ENV) == head,
    }
    s = observed["sample"]
    inside = str(bundle.resolve())
    checks = {
        "tracked_tree_is_clean": not observed["tracked_status_lines"],
        "interpreter_is_the_pinned_series": bool(version)
        and version.startswith(p["python_series"] + "."),
        "environment_was_captured": all(
            observed[k]
            for k in (
                "interpreter_sha256",
                "installed_distributions_sha256",
                "uv_version",
                "git_version_on_the_child_path",
            )
        ),
        "tmpdir_is_in_the_bundle": str(Path(observed["tmpdir"]).resolve()).startswith(inside),
        "journal_mirror_is_in_the_bundle": bool(observed["mirror_dir"])
        and str(Path(observed["mirror_dir"]).resolve()).startswith(inside),
        "free_space_at_the_floor": min(s["free_gib_bundle"], s["free_gib_tmp"])
        >= p["min_free_gib_on_each_filesystem"],
        "machine_is_idle": s["load_1m"] <= p["max_one_minute_load_before_start"],
        "no_pytest_process_runs": s["pytest_processes"] == 0,
        "no_live_runner_holds_the_content_key": observed["live_lock"] is None,
        "exact_validation_receipt_is_green": observed["validation_receipt_refusal"] is None,
        "heavy_authorization_names_head": observed["heavy_authorization_names_head"],
    }
    report = {
        "schema": PREFLIGHT_SCHEMA,
        "at": utc_now(),
        "ready": all(checks.values()),
        "checks": checks,
        "observed": observed,
        "is_not": "authorization, validation or a measurement; it starts no pytest process",
    }
    bundle.mkdir(parents=True, exist_ok=True)
    stamp = utc_now().replace("-", "").replace(":", "")
    (bundle / f"preflight-{stamp}.json").write_text(render_json(report), encoding="utf-8")
    (bundle / "preflight.json").write_text(render_json(report), encoding="utf-8")
    for name, ok in checks.items():
        print(f"{'ok     ' if ok else 'REFUSED'} {name}")
    return 0 if report["ready"] else 2


class _KeepingSubprocess:
    """Stands where the runner's `subprocess` is, runs the same call and keeps what it returned."""

    def __init__(self, out: Path) -> None:
        self._out = out
        self.TimeoutExpired = subprocess.TimeoutExpired
        self.record: dict[str, Any] = {}

    def __getattr__(self, name: str):
        return getattr(subprocess, name)

    def run(self, cmd, **kwargs):
        self.record = {
            "command": [str(c) for c in cmd],
            "child_environment_keys": sorted(kwargs.get("env") or {}),
            "timeout_seconds": kwargs.get("timeout"),
        }
        proc = subprocess.run(cmd, **kwargs)
        (self._out / "stdout.txt").write_text(proc.stdout or "", encoding="utf-8")
        (self._out / "stderr.txt").write_text(proc.stderr or "", encoding="utf-8")
        self.record.update(
            {
                "exit_code": proc.returncode,
                "stdout_sha256": _sha((proc.stdout or "").encode("utf-8")),
                "stderr_sha256": _sha((proc.stderr or "").encode("utf-8")),
            }
        )
        return proc


def control_probe(target: Path, bundle: Path, label: str, after_run: bool) -> int:
    """One control-only run through the target runner's own functions, with the output kept."""
    sm = load_sm(target)
    head = sm.head_commit(target)
    tracked = sm.tracked_status_lines(target)
    if after_run:
        # The run wrote its report and freshness file (and may delete an origin file); nothing else may differ.
        allowed = {
            str(sm.REPORT.relative_to(sm.ROOT)),
            str(sm.FRESHNESS.relative_to(sm.ROOT)),
            str(sm.ORIGIN.relative_to(sm.ROOT)),
        }
        tracked = [line for line in tracked if line[3:].strip() not in allowed]
    problems = sm.execution_precondition_problems(
        head,
        os.environ.get(sm.HEAVY_ENV),
        sm.validation_receipt_refusal(head, target),
        require_validation=True,
        require_heavy=True,
        tracked_lines=tracked,
    )
    lock = sm._live_lock(sm._mirror_key_dir(sm._tree_key()) / "active-lock.json")
    if lock is not None:
        problems.append(f"a live runner holds this content key: {lock}")
    if not label or Path(label).name != label:
        problems.append("the label must be one path component")
    out = bundle / "probes" / label
    if out.exists():
        problems.append(f"{out} exists; a probe is never overwritten")
    if problems:
        for problem in problems:
            print(f"control probe refused: {problem}", file=sys.stderr)
        return 2
    out.mkdir(parents=True)
    timeout = PARAMETERS["pytest_timeout_seconds_per_pytest_process"]
    record: dict[str, Any] = {
        "schema": PROBE_SCHEMA,
        "label": label,
        "after_run": after_run,
        "target_commit": head,
        "content_key16": sm._tree_key()[:16],
        "python": platform.python_version(),
        "state": "running",
        "process_id": os.getpid(),
        "started_at": utc_now(),
        "started_wall": round(time.time(), 3),
        "is_not": "a mutant row, a report or a validation outcome",
    }
    path = out / "probe.json"
    path.write_text(render_json(record), encoding="utf-8")
    keeper = _KeepingSubprocess(out)
    sm.subprocess = keeper
    try:
        with tempfile.TemporaryDirectory(prefix="statute-mutant-") as tmp:
            tree = Path(tmp)
            sm._prepare(tree, None)
            try:
                failed = sm._pytest(tree, (), (), timeout)
            except sm.PytestTimeout:
                record.update({"state": "timeout", "is_a_verdict": False})
                failed = None
    finally:
        sm.subprocess = subprocess
    record.update(keeper.record)
    record.update({"ended_at": utc_now(), "ended_wall": round(time.time(), 3)})
    if failed is not None:
        record.update(
            {
                "state": "completed",
                "control_failures": failed,
                "n_control_failures": len(failed),
                "control_failures_sha256": _sha(json.dumps(failed).encode("utf-8")),
            }
        )
    path.write_text(render_json(record), encoding="utf-8")
    print(
        f"{path}: {record['state']}"
        + (f", {len(failed)} control failures" if failed is not None else "")
    )
    return 0 if failed is not None else 1


# ---------------------------------------------------------------- reading a bundle


def _epoch(stamp: object) -> float | None:
    if not isinstance(stamp, str):
        return None
    try:
        return datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def journal_lines(path: Path) -> list[dict]:
    """Every readable line of a journal, in order; a line cut short by a stop is skipped."""
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict) and "key" in entry:
            rows.append(entry)
    return rows


def gather(bundle: Path, report: dict | None, mutant_ids: list[str]) -> dict:
    """The facts of an attempt, read from its bundle. Reads only; runs nothing."""
    journals = (
        sorted(p for p in (bundle / "journals").glob("*/*.jsonl") if ".tmp-" not in p.name)
        if (bundle / "journals").is_dir()
        else []
    )
    run_id = (report or {}).get("measurement_journal_run_id")
    chosen = [p for p in journals if p.stem == run_id] if run_id else journals[-1:]
    lines = journal_lines(chosen[0]) if chosen else []
    latest: dict[str, Any] = {}
    intervals = []
    for entry in lines:
        latest[entry["key"]] = entry["value"]
        value = entry["value"]
        if (
            entry["key"].startswith("_attempt:")
            and isinstance(value, dict)
            and value.get("state") != "running"
        ):
            intervals.append(
                {
                    "phase": entry["key"].split(":", 1)[1],
                    "state": value.get("state"),
                    "start": _epoch(value.get("started_at")),
                    "end": _epoch(value.get("ended_at")),
                }
            )
    probes = []
    for path in (
        sorted((bundle / "probes").glob("*/probe.json")) if (bundle / "probes").is_dir() else []
    ):
        try:
            probe = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            probe = {"label": path.parent.name, "state": "unreadable"}
        probes.append(probe)
        if probe.get("state") in ("completed", "timeout"):
            intervals.append(
                {
                    "phase": f"probe:{probe.get('label')}",
                    "state": probe.get("state"),
                    "start": probe.get("started_wall"),
                    "end": probe.get("ended_wall"),
                }
            )
    samples = []
    watch = bundle / "watchdog.jsonl"
    if watch.is_file():
        for line in watch.read_text(encoding="utf-8").splitlines():
            try:
                samples.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    exit_codes = []
    for path in sorted((bundle / "run").glob("*-fresh.exit-code")) + sorted(
        (bundle / "run").glob("*-resume.exit-code")
    ):
        exit_codes.append(path.read_text(encoding="utf-8").strip())
    try:
        preflight = json.loads((bundle / "preflight.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        preflight = None
    return {
        "journal_files": [str(p.relative_to(bundle)) for p in journals],
        "journal_meta": latest.get("_run_meta"),
        "journal_control": latest.get("control"),
        "journal_rows": {
            k: v for k, v in latest.items() if not k.startswith("_") and k != "control"
        },
        "journal_last_interruption": latest.get("_last_interruption"),
        "attempts_left_running": sorted(
            k.split(":", 1)[1]
            for k, v in latest.items()
            if k.startswith("_attempt:") and isinstance(v, dict) and v.get("state") == "running"
        ),
        "intervals": intervals,
        "probes": probes,
        "samples": samples,
        "runner_exit_codes": exit_codes,
        "preflight": preflight,
        "report": report,
        "mutant_ids": mutant_ids,
    }


def classify_bundle(facts: dict, target_commit: str | None = None) -> dict:
    """The class of an attempt and every problem found. Pure: reads `facts` only."""
    p = PARAMETERS
    found: dict[str, list[str]] = {c: [] for c in CLASS_ORDER[:-1]}
    meta = facts["journal_meta"] if isinstance(facts["journal_meta"], dict) else None
    report = facts["report"]
    codes = facts["runner_exit_codes"]
    state = (meta or {}).get("measurement_state")
    measured = (
        facts["journal_control"] is not None
        or bool(facts["journal_rows"])
        or bool(facts["intervals"])
    )

    if not measured and codes and all(code == "2" for code in codes):
        found["refused_before_start"].append(
            "every runner process exited 2 and no journal row or pytest attempt exists"
        )
    if state == "interrupted_tree_changed":
        found["invalid_tree_moved"].append(
            "the journal records a tracked file changed during the run"
        )
    incomplete = found["incomplete_interrupted"]
    if not found["refused_before_start"] and not found["invalid_tree_moved"]:
        if meta is None:
            incomplete.append("no journal metadata in the bundle")
        elif state != "completed":
            incomplete.append(f"journal state is {state!r}, not 'completed'")
        if not codes:
            incomplete.append("no runner exit code in the bundle")
        elif codes[-1] != "0":
            incomplete.append(f"the last runner process exited {codes[-1]}")
        if facts["attempts_left_running"]:
            incomplete.append(
                f"pytest attempts left running in the journal: {facts['attempts_left_running']}"
            )
        if report is None:
            incomplete.append("no report in the bundle or the target tree")
    for probe in facts["probes"]:
        if probe.get("state") != "completed":
            incomplete.append(
                f"probe {probe.get('label')} is {probe.get('state')!r}, not completed"
            )

    incoherent = found["invalid_bundle_incoherent"]
    completed_probes = [pr for pr in facts["probes"] if pr.get("state") == "completed"]
    if report is not None and meta is not None:
        if report.get("measurement_journal_run_id") != meta.get("run_id"):
            incoherent.append("the report names another journal run id than the journal")
        if target_commit and (report.get("run_on") or {}).get("commit") != target_commit:
            incoherent.append("the report names another commit than the target")
        if (report.get("run_on") or {}).get("tracked_files_changed"):
            incoherent.append("the report was made with tracked files changed")
        if report.get("control_failures_not_counted_as_kills") != facts["journal_control"]:
            incoherent.append("the report's control list is not the journal's")
        rows = report.get("rows") or []
        if [r.get("id") for r in rows] != facts["mutant_ids"]:
            incoherent.append(
                "the report's rows are not the script's mutants once each in script order"
            )
        if any(facts["journal_rows"].get(r.get("id")) != r for r in rows):
            incoherent.append("a report row is not the journal's row")
        if report.get("pytest_processes_at_a_time") != p["pytest_processes_at_a_time"]:
            incoherent.append("the report records another worker count than the protocol's")
        if (
            report.get("pytest_timeout_seconds_per_pytest_process")
            != p["pytest_timeout_seconds_per_pytest_process"]
        ):
            incoherent.append("the report records another pytest timeout than the protocol's")
        versions = {report.get("python"), meta.get("python")} | {
            pr.get("python") for pr in completed_probes
        }
        if isinstance(facts["preflight"], dict):
            versions.add((facts["preflight"].get("observed") or {}).get("venv_python"))
        if len(versions) != 1:
            incoherent.append(
                f"more than one Python version in the bundle: {sorted(str(v) for v in versions)}"
            )
        for probe in completed_probes:
            if target_commit and probe.get("target_commit") != target_commit:
                incoherent.append(
                    f"probe {probe.get('label')} names another commit than the target"
                )
            if probe.get("content_key16") != meta.get("tree_key16"):
                incoherent.append(
                    f"probe {probe.get('label')} names another content key than the journal"
                )
        control_iv = [
            iv
            for iv in facts["intervals"]
            if iv["phase"] == "control" and iv["start"] and iv["end"]
        ]
        run_start = min((iv["start"] for iv in control_iv), default=None)
        run_end = _epoch(meta.get("completed_at"))
        before = [
            pr
            for pr in completed_probes
            if run_start and pr.get("ended_wall", float("inf")) <= run_start + 1
        ]
        after = [
            pr for pr in completed_probes if run_end and pr.get("started_wall", 0) >= run_end - 1
        ]
        if len(before) < p["control_probes_before_the_run_at_least"]:
            incoherent.append("no completed control probe before the run's own control")
        if len(after) < p["control_probes_after_the_run_at_least"]:
            incoherent.append("no completed control probe after the run completed")
        if not isinstance(facts["preflight"], dict) or not facts["preflight"].get("ready"):
            incoherent.append("no machine preflight that was ready")

    disturbed = found["invalid_disturbed"]
    samples = [s for s in facts["samples"] if isinstance(s.get("wall"), (int, float))]
    phases = [iv for iv in facts["intervals"] if iv["start"] and iv["end"]]
    if phases:
        if not samples:
            disturbed.append("no watchdog sample in the bundle")
        gap = p["watchdog_gap_seconds_read_as_a_pause"]
        walls = sorted(s["wall"] for s in samples)
        for iv in phases:
            inside = [w for w in walls if iv["start"] - gap <= w <= iv["end"] + gap]
            edges = [iv["start"], *[w for w in inside if iv["start"] <= w <= iv["end"]], iv["end"]]
            if samples and (
                not inside
                or min(inside) > iv["start"] + gap
                or max(inside) < iv["end"] - gap
                or any(b - a > gap for a, b in zip(edges, edges[1:], strict=False))
            ):
                disturbed.append(
                    f"phase {iv['phase']}: watchdog samples more than {gap} s apart or missing (pause, starvation or no watchdog)"
                )
        first, last = min(iv["start"] for iv in phases), max(iv["end"] for iv in phases)
        for s in samples:
            if not first <= s["wall"] <= last:
                continue
            if s.get("foreign_pytest_processes"):
                disturbed.append(
                    f"{s.get('at')}: foreign pytest process {s['foreign_pytest_processes'][0].get('cmdline', '')[:120]!r}"
                )
            low = min(s.get("free_gib_bundle", 0), s.get("free_gib_tmp", 0))
            if low < p["min_free_gib_on_each_filesystem"]:
                disturbed.append(f"{s.get('at')}: {low} GiB free, below the floor")

    unstable = found["invalid_control_unstable"]
    if facts["journal_control"] is not None:
        mine = set(facts["journal_control"])
        for probe in completed_probes:
            theirs = set(probe.get("control_failures") or [])
            if theirs != mine:
                unstable.append(
                    f"probe {probe.get('label')}: {len(theirs - mine)} tests fail only in the probe, "
                    f"{len(mine - theirs)} only in the run's control; first: {sorted(theirs ^ mine)[:5]}"
                )

    cls = next((c for c in CLASS_ORDER[:-1] if found[c]), "valid_measurement")
    reading = {row[0]: row[2] for row in CLASSES}[cls]
    outcome = None
    if cls == "valid_measurement":
        outcome = {
            "n_mutants": len(report["rows"]),
            "n_survived": sum(not r["killed_by_behaviour_test"] for r in report["rows"]),
            "survivors": [r["id"] for r in report["rows"] if not r["killed_by_behaviour_test"]],
            "n_control_failures": len(facts["journal_control"]),
            "reading": "outcomes of the measurement, published as they are; not acceptance",
        }
    return {
        "schema": VERDICT_SCHEMA,
        "class": cls,
        "reading": reading,
        "problems": {c: v for c, v in found.items() if v},
        "outcome": outcome,
        "is_not": "owner acceptance, validation of a commit, or a statement about any tree but the target",
    }


def reference_comparison(control: list[str] | None, root: Path) -> dict | None:
    """The attempt's control list beside the lists history carries. Recorded, never required."""
    if control is None:
        return None
    try:
        runs = load_adoption(root).carried_reports(root)
    except (OSError, subprocess.CalledProcessError, ValueError):
        return None
    mine = set(control)
    out = []
    for run in runs[-2:]:
        theirs = set(run["report"]["control_failures_not_counted_as_kills"])
        out.append(
            {
                "report_of": run["report"]["run_on"]["commit"],
                "report_sha256": run["report_sha256"],
                "n": len(theirs),
                "equal_as_a_set": theirs == mine,
                "only_in_that_report": len(theirs - mine),
                "only_in_this_attempt": len(mine - theirs),
            }
        )
    return {"this_attempt_n": len(mine), "against": out}


def verify_bundle(target: Path, bundle: Path, report_path: Path | None) -> int:
    sm = load_sm(target)
    path = report_path or bundle / "tree-artifacts" / sm.REPORT.relative_to(sm.ROOT)
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        report = None
    facts = gather(bundle, report, [m[0] for m in sm.MUTANTS])
    if report is not None and isinstance(facts["journal_meta"], dict):
        if report.get("measurement_journal_run_id") != facts["journal_meta"].get("run_id"):
            # The tree still holds a report of an earlier run: this attempt wrote none.
            pass
    verdict = classify_bundle(facts, sm.head_commit(target))
    verdict["target_commit"] = sm.head_commit(target)
    verdict["bundle"] = str(bundle)
    verdict["report_read"] = str(path) if report is not None else None
    verdict["report_sha256"] = _sha(path.read_bytes()) if report is not None else None
    verdict["journal_files"] = facts["journal_files"]
    verdict["control_against_carried_reports"] = reference_comparison(
        facts["journal_control"], target
    )
    verdict["written_at"] = utc_now()
    (bundle / "verdict.json").write_text(render_json(verdict), encoding="utf-8")
    print(f"{bundle / 'verdict.json'}: {verdict['class']}")
    for cls, problems in verdict["problems"].items():
        for problem in problems:
            print(f"  {cls}: {problem}", file=sys.stderr)
    return 0 if verdict["class"] == "valid_measurement" else 1


# ---------------------------------------------------------------- controls of the classification


def _synthetic(ids: list[str]) -> dict:
    """A coherent attempt, built in memory: every class control alters one thing of it."""
    control = ["tests/test_a.py::test_gate"]
    rows = {
        mid: {
            "id": mid,
            "killed_by_behaviour_test": True,
            "decided_at": "engine_tests",
            "behaviour_tests_failing": ["tests/test_b.py::test_rule"],
            "byte_gates_failing": control,
        }
        for mid in ids
    }
    t0 = 1_000_000.0

    def stamp(t):
        return (
            datetime.datetime.fromtimestamp(t, datetime.UTC)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )

    def probe(label, a, b):
        return {
            "label": label,
            "state": "completed",
            "python": "3.12.0",
            "target_commit": "c" * 40,
            "content_key16": "k" * 16,
            "started_wall": a,
            "ended_wall": b,
            "control_failures": list(control),
        }

    intervals = [
        {"phase": "probe:pre", "state": "completed", "start": t0, "end": t0 + 600},
        {"phase": "control", "state": "completed", "start": t0 + 700, "end": t0 + 1300},
    ]
    intervals += [
        {
            "phase": f"mutant:{mid}:engine_tests",
            "state": "completed",
            "start": t0 + 1400 + 100 * i,
            "end": t0 + 1480 + 100 * i,
        }
        for i, mid in enumerate(ids)
    ]
    done = t0 + 1500 + 100 * len(ids)
    intervals.append(
        {"phase": "probe:post", "state": "completed", "start": done + 60, "end": done + 660}
    )
    report = {
        "run_on": {"commit": "c" * 40, "tracked_files_changed": []},
        "measurement_journal_run_id": "run-x",
        "python": "3.12.0",
        "pytest_processes_at_a_time": PARAMETERS["pytest_processes_at_a_time"],
        "pytest_timeout_seconds_per_pytest_process": PARAMETERS[
            "pytest_timeout_seconds_per_pytest_process"
        ],
        "control_failures_not_counted_as_kills": list(control),
        "rows": [dict(rows[mid]) for mid in ids],
    }
    floor = PARAMETERS["min_free_gib_on_each_filesystem"]
    return {
        "journal_files": ["journals/kkkk/run-x.jsonl"],
        "journal_meta": {
            "run_id": "run-x",
            "tree_key16": "k" * 16,
            "python": "3.12.0",
            "measurement_state": "completed",
            "completed_at": stamp(done),
        },
        "journal_control": list(control),
        "journal_rows": rows,
        "journal_last_interruption": None,
        "attempts_left_running": [],
        "intervals": intervals,
        "probes": [probe("pre", t0, t0 + 600), probe("post", done + 60, done + 660)],
        "samples": [
            {
                "wall": t0 - 30 + 30 * i,
                "at": stamp(t0 - 30 + 30 * i),
                "foreign_pytest_processes": [],
                "free_gib_bundle": floor + 1,
                "free_gib_tmp": floor + 1,
            }
            for i in range(int((done + 720 - t0) // 30) + 2)
        ],
        "runner_exit_codes": ["0"],
        "preflight": {"ready": True, "observed": {"venv_python": "3.12.0"}},
        "report": report,
        "mutant_ids": ids,
    }


def selftest(root: Path = ROOT) -> int:
    ids = ["M01", "M02", "M03"]
    target = "c" * 40
    failures: list[str] = []

    def expect(name: str, facts: dict, cls: str) -> None:
        got = classify_bundle(facts, target)
        if got["class"] != cls:
            failures.append(f"{name}: expected {cls}, got {got['class']} {got['problems']}")
        else:
            print(f"ok {name}: {cls}")

    base = _synthetic(ids)
    expect("coherent attempt", base, "valid_measurement")

    f = copy.deepcopy(base)
    f["report"]["rows"][1]["killed_by_behaviour_test"] = False
    f["journal_rows"]["M02"]["killed_by_behaviour_test"] = False
    got = classify_bundle(f, target)
    if got["class"] != "valid_measurement" or got["outcome"]["survivors"] != ["M02"]:
        failures.append(f"a survivor must stay a valid outcome: {got}")
    else:
        print("ok a survivor is a valid outcome and is named")

    f = copy.deepcopy(base)
    f.update(
        {
            "journal_meta": None,
            "journal_control": None,
            "journal_rows": {},
            "intervals": [],
            "probes": [],
            "report": None,
            "runner_exit_codes": ["2"],
        }
    )
    expect("runner refused on a precondition", f, "refused_before_start")

    f = copy.deepcopy(base)
    f["journal_meta"]["measurement_state"] = "interrupted_timeout"
    f["runner_exit_codes"] = ["1"]
    expect("pytest timeout", f, "incomplete_interrupted")

    f = copy.deepcopy(base)
    f["journal_meta"]["measurement_state"] = "in_progress"
    f["runner_exit_codes"] = []
    f["attempts_left_running"] = ["mutant:M02:engine_tests"]
    expect("runner died mid-phase", f, "incomplete_interrupted")

    f = copy.deepcopy(base)
    f["probes"][1]["state"] = "timeout"
    expect("a probe timed out", f, "incomplete_interrupted")

    f = copy.deepcopy(base)
    f["journal_meta"]["measurement_state"] = "interrupted_tree_changed"
    f["runner_exit_codes"] = ["1"]
    expect("tree moved during the run", f, "invalid_tree_moved")

    f = copy.deepcopy(base)
    f["report"]["control_failures_not_counted_as_kills"].append("tests/test_c.py::typed_in")
    expect("report control list edited", f, "invalid_bundle_incoherent")

    f = copy.deepcopy(base)
    f["report"]["rows"][0]["behaviour_tests_failing"] = []
    expect("report row edited", f, "invalid_bundle_incoherent")

    f = copy.deepcopy(base)
    f["report"]["measurement_journal_run_id"] = "run-other"
    expect("journal of another run", f, "invalid_bundle_incoherent")

    f = copy.deepcopy(base)
    f["probes"] = f["probes"][:1]
    f["intervals"] = [iv for iv in f["intervals"] if iv["phase"] != "probe:post"]
    expect("no probe after the run", f, "invalid_bundle_incoherent")

    f = copy.deepcopy(base)
    f["probes"][0]["python"] = "3.12.1"
    expect("probe on another interpreter", f, "invalid_bundle_incoherent")

    f = copy.deepcopy(base)
    f["report"]["run_on"]["commit"] = "d" * 40
    expect("report of another commit", f, "invalid_bundle_incoherent")

    f = copy.deepcopy(base)
    lo, hi = f["intervals"][1]["start"] + 100, f["intervals"][1]["start"] + 400
    f["samples"] = [s for s in f["samples"] if not lo <= s["wall"] <= hi]
    expect("machine paused during the control", f, "invalid_disturbed")

    f = copy.deepcopy(base)
    f["samples"] = []
    expect("no watchdog", f, "invalid_disturbed")

    f = copy.deepcopy(base)
    f["samples"][40]["foreign_pytest_processes"] = [
        {"pid": 1, "cwd": "/elsewhere", "cmdline": "python -m pytest"}
    ]
    expect("another worker's pytest", f, "invalid_disturbed")

    f = copy.deepcopy(base)
    f["samples"][40]["free_gib_tmp"] = 1
    expect("disk below the floor", f, "invalid_disturbed")

    f = copy.deepcopy(base)
    f["probes"][1]["control_failures"] = []
    expect("control list differs from a probe", f, "invalid_control_unstable")

    f = copy.deepcopy(base)
    f["probes"][0]["control_failures"].append("tests/test_d.py::test_flaky")
    f["samples"] = []
    got = classify_bundle(f, target)
    if got["class"] != "invalid_disturbed" or "invalid_control_unstable" not in got["problems"]:
        failures.append(f"the first class in order wins and later problems stay listed: {got}")
    else:
        print("ok first class in order wins; later problems stay listed")

    for block in command_blocks():
        proc = subprocess.run(["bash", "-n"], input=block["bash"], capture_output=True, text=True)
        if proc.returncode != 0:
            failures.append(f"block {block['id']} does not parse: {proc.stderr.strip()}")
        heavy = "statute_mutants.py" in block["bash"] or "control-probe" in block["bash"]
        if heavy != block["heavy"]:
            failures.append(
                f"block {block['id']}: heavy flag is {block['heavy']}, the block says {heavy}"
            )
        if "statute_mutants.py" in block["bash"] and (
            "--require-validation-receipt" not in block["bash"]
            or "--require-heavy-authorization" not in block["bash"]
        ):
            failures.append(f"block {block['id']} starts the runner without its preconditions")
        if "HEAVY_COMMIT=" in block["bash"] or "rm " in block["bash"]:
            failures.append(
                f"block {block['id']} sets the authorization variable or deletes something"
            )
    print("ok command blocks parse; none sets the authorization variable or deletes a file")

    ids_order = [b["id"] for b in command_blocks()]
    if any(step not in ids_order for step in protocol_order()):
        failures.append("the attempt order names a block that does not exist")
    if CLASS_ORDER[-1] != "valid_measurement" or len(set(CLASS_ORDER)) != len(CLASS_ORDER):
        failures.append("class order is malformed")

    saved = os.environ.pop("CONTABENCH_STATUTE_MUTANTS_HEAVY_COMMIT", None)
    try:
        with tempfile.TemporaryDirectory(prefix="statute-remeasure-selftest-") as tmp:
            rc = control_probe(root, Path(tmp), "refusal", False)
            if rc != 2 or (Path(tmp) / "probes").exists():
                failures.append(
                    f"control-probe without heavyweight authorization must refuse and write nothing: rc {rc}"
                )
            else:
                print(
                    "ok control-probe refuses without heavyweight authorization and starts nothing"
                )
    finally:
        if saved is not None:
            os.environ["CONTABENCH_STATUTE_MUTANTS_HEAVY_COMMIT"] = saved

    for failure in failures:
        print(f"FAILED {failure}", file=sys.stderr)
    return 1 if failures else 0


def protocol_order() -> list[str]:
    return [
        "open-bundle",
        "machine-preflight",
        "watchdog-start",
        "control-probe-before",
        "measure-fresh",
        "control-probe-after",
        "watchdog-stop",
        "close-bundle",
    ]


# ---------------------------------------------------------------- command line


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="rewrite the packet and the document")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("selftest", help="controls of the classification; starts no pytest process")
    preview = sub.add_parser(
        "pin-preview", help="the pin with a candidate report committed; writes nothing"
    )
    preview.add_argument("--candidate", type=Path, required=True)
    pre = sub.add_parser(
        "machine-preflight", help="interpreter, disk, load, foreign pytest; starts no run"
    )
    watch = sub.add_parser(
        "watchdog", help="sample the machine until BUNDLE/watchdog.stop exists; kills nothing"
    )
    watch.add_argument("--samples", type=int, default=None)
    watch.add_argument("--interval", type=float, default=PARAMETERS["watchdog_interval_seconds"])
    probe = sub.add_parser(
        "control-probe", help="HEAVY: one control-only whole-suite pytest process, output kept"
    )
    probe.add_argument("--label", required=True)
    probe.add_argument(
        "--after-run",
        action="store_true",
        help="the run's own report and freshness file may differ",
    )
    verify = sub.add_parser(
        "verify-bundle", help="classify an attempt from its bundle; runs nothing"
    )
    verify.add_argument("--report", type=Path, default=None)
    for command in (pre, probe, verify):
        command.add_argument("--target", type=Path, required=True)
    for command in (pre, watch, probe, verify):
        command.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "selftest":
        return selftest()
    if args.command == "pin-preview":
        sys.stdout.write(render_json(pin_preview(args.candidate)))
        return 0
    if args.command == "machine-preflight":
        return machine_preflight(args.target.resolve(), args.bundle.resolve())
    if args.command == "watchdog":
        return watchdog(args.bundle.resolve(), args.samples, args.interval)
    if args.command == "control-probe":
        return control_probe(
            args.target.resolve(), args.bundle.resolve(), args.label, args.after_run
        )
    if args.command == "verify-bundle":
        return verify_bundle(args.target.resolve(), args.bundle.resolve(), args.report)
    if args.write:
        write_outputs()
        return 0
    problems = compare_outputs()
    for problem in problems:
        print(problem, file=sys.stderr)
    if not problems:
        print(f"{OUT_REL} and {DOC_REL} are what this tree gives")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
