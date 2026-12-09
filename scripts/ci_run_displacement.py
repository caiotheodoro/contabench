#!/usr/bin/env python3
"""A later run of a commit that is already an observation: what kind it is, and what each
candidate rule would say of it (DECISIONS.md D163; ISSUES.md issue 16).

The rule in force is in `scripts/ci_receipt.py` and is not changed here: `fetch` stores the
latest run GitHub lists for a commit, whatever it concluded, and `make ci-receipt-check` fails
when the ledger lists a run of an observed commit that is later than the stored one (D103,
D122), unless every such run concluded nothing on another branch and was superseded there
(D161, `concluded_nothing_on_another_branch`; a sibling entry of this one, set beside it at
integration, D172). D144 met the case that rule was not written for: a branch pushed with an observed
commit as its head starts a new run of that commit, the workflow cancels it when the branch is
pushed again, and the cancelled run is then the latest one listed. Whether such a run
displaces the stored one is the operator's question. This file answers nothing; it reads the
ledger and the receipt and says, for every observed commit with a later listed run, which
kind the later run is and whether the observation would be displaced under each rule of
`RULES`. `--ledger` reads a ledger that is not the committed one, for instance one a fetch
wrote and nobody committed.

    python scripts/ci_run_displacement.py report [--ledger PATH] [--rev REV]
    python scripts/ci_run_displacement.py check  [--ledger PATH] [--rule RULE]
    python scripts/ci_run_displacement.py packet [--write]

`report` prints JSON and exits 0. `check` exits 1 when an observation is displaced under
`--rule`, 2 when a file cannot be read. Its default is the rule in force, under which it
agrees with the ledger check of the receipt. Naming another rule is a statement by whoever
runs it: it moves no gate, and `make ci-receipt-check` and `fetch` go on applying the rule in
force. `packet` compares or writes the machine-readable operator packet and the generated
owner-readable document beside it; the packet's `decision` field is null by construction.
Offline; reads git only for the `head` part of `report`; fetches and writes nothing but the
two packet files when `--write` is explicit. No answer here is an observation, and a kind is
read from ledger rows whose logs are not stored.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LEDGER = "data/manifests/ci_evidence/runs_ledger.json"
RECEIPT = "data/manifests/ci_receipt.json"
OPERATOR_PACKET = "data/integration/ci_run_displacement_operator_packet.json"
OWNER_PACKET_DOC = "docs/CI_RUN_DISPLACEMENT_OWNER_PACKET.md"
LATEST_CHECK = "every_observed_run_is_the_latest_listed_run_of_its_commit_that_concluded_something"
DEFER_RECORDING = "leave_the_head_unrecorded"

# What a later run of an observed commit can be, read from its ledger row.
KINDS = {
    "not_concluded": "The ledger lists the run with no conclusion: it had not ended at fetched_at.",
    "cancelled_in_every_job_with_no_failed_evidence_read": (
        "The run concluded `cancelled`, every job of it concluded `cancelled`, and no failed "
        "test was read from a job's log. The log is not stored, and a job cancelled inside "
        "`make test` prints no test name, so this is not evidence that no test had failed."
    ),
    "cancelled_with_failed_or_unknown_evidence_read": (
        "The run concluded `cancelled` and a failed test was read from a job's log, a job "
        "concluded `failure`, or the row's jobs are absent, empty or otherwise not enough to "
        "read the cancellation as either whole or partly successful."
    ),
    "cancelled_with_a_job_success_and_no_failed_evidence_read": (
        "The run concluded `cancelled`; every listed job concluded `success` or `cancelled`, "
        "at least one concluded `success`, and no failed test was read. The successful job is "
        "partial matrix evidence only: the run did not complete the matrix, and the logs are "
        "not stored in the ledger row."
    ),
    "failure": "The run concluded `failure`.",
    "success": "The run concluded `success`.",
    "other_conclusion": "The run concluded something else (`timed_out`, `skipped`, ...).",
}

BEFORE_D161 = "latest_listed_run"
IN_FORCE = "latest_listed_run_that_concluded_something"
# The rules. Only `IN_FORCE` is what `make ci-receipt-check` applies; `fetch` still stores the
# latest listed run whatever it concluded. `displaces` names the kinds of later run under which
# the stored observation no longer stands; `also_requires_same_branch` narrows them to runs on
# the observed run's branch; `spares_a_run_that_concluded_nothing_on_another_branch` takes out
# the one case of D161, read by the receipt's own function.
RULES: dict[str, dict[str, Any]] = {
    IN_FORCE: {
        "what": (
            "Any later listed run of the commit displaces the stored one, but one that "
            "concluded `cancelled` in every job with no failed test read, on another branch "
            "than the stored run, with a later run of that branch listed. The rule in force "
            "in the ledger check since D161; `fetch` does not apply it."
        ),
        "displaces": tuple(KINDS),
        "also_requires_same_branch": False,
        "spares_a_run_that_concluded_nothing_on_another_branch": True,
        "costs": (
            "The stored run stands on the word of a ledger row for the spared run, whose logs "
            "are not stored; a fetch of the commit still replaces the stored run with the "
            "spared one. It was put in force by an entry (D161) written beside the entry "
            "that left the rule to the operator (D163); whether it stays is the operator's."
        ),
    },
    BEFORE_D161: {
        "what": (
            "Any later listed run of the commit displaces the stored one, whatever it "
            "concluded and whichever branch started it. The rule in force from D103 and D122 "
            "until D161."
        ),
        "displaces": tuple(KINDS),
        "also_requires_same_branch": False,
        "costs": (
            "A branch pushed with an observed commit as its head, and pushed again, turns "
            "`make ci-receipt-check` red for every later recording until the commit is "
            "fetched again, and that fetch replaces a stored green run with one that "
            "concluded nothing (D144)."
        ),
    },
    "latest_run_that_was_not_cancelled_whole": {
        "what": (
            "A later run of kind `cancelled_in_every_job_with_no_failed_evidence_read` displaces nothing; every "
            "other later run displaces the stored one."
        ),
        "displaces": tuple(
            k for k in KINDS if k != "cancelled_in_every_job_with_no_failed_evidence_read"
        ),
        "also_requires_same_branch": False,
        "costs": (
            "The stored run stands on the word of a ledger row: the cancelled run's logs are "
            "not stored, and a job cancelled after a test had failed and before pytest "
            "printed its name is read as this kind. `fetch` and the ledger check would "
            "have to choose the run by its jobs and not by its date."
        ),
    },
    "latest_concluded_run_unless_inconclusive_cancellation": {
        "what": (
            "A later concluded run displaces the stored one unless it is an inconclusive "
            "cancellation: cancelled in every job with no failed evidence read, or cancelled "
            "after a job succeeded with no failed evidence read. A cancelled run with failed "
            "or unknown evidence displaces; a run not yet concluded displaces nothing."
        ),
        "displaces": (
            "cancelled_with_failed_or_unknown_evidence_read",
            "failure",
            "success",
            "other_conclusion",
        ),
        "also_requires_same_branch": False,
        "costs": (
            "A cancellation can hide a failure before pytest prints a test name, and the "
            "ledger row is thinner than the logs. A successful job in a cancelled run is not "
            "a completed matrix outcome, while treating it as displacement evidence also "
            "treats no adverse evidence as adverse. `fetch` and the ledger check would have "
            "to apply this job-evidence reading rather than date alone."
        ),
    },
    "latest_run_on_the_observed_branch": {
        "what": (
            "Only a later run started by the branch of the stored run displaces it; a run "
            "of the same commit started by another branch is named and displaces nothing."
        ),
        "displaces": tuple(KINDS),
        "also_requires_same_branch": True,
        "costs": (
            "A later run of the same commit that failed on another branch would not "
            "displace a stored green run. The commit and its tree are the same on both "
            "branches, so that failure is evidence about the commit, and this rule sets it "
            "aside."
        ),
    },
}

# Owner-facing implementation and rollback facts. These do not change the rule in force: they
# make the cost of adopting or reversing each candidate exact before an owner/operator answer.
IMPLEMENTATION_SURFACES: dict[str, dict[str, Any]] = {
    IN_FORCE: {
        "rule_semantics": (
            "No rule-code edit is needed to confirm the D161 ledger-check semantics already in "
            "`scripts/ci_receipt.py::ledger_row_of` and `ledger_checks`; the dated decision entry "
            "must still say that confirmation in words."
        ),
        "fetch_semantics": (
            "`scripts/ci_receipt.py::fetch` still stores the latest listed run whatever it "
            "concluded. The same decision must say explicitly whether that mismatch remains or "
            "whether `_latest_listed_run`, `_check_latest_listed` and `fetch` are changed to the "
            "confirmed displacement reading."
        ),
        "tests": [
            "tests/test_ci_run_displacement.py",
            "tests/test_ci_receipt.py",
            "tests/test_ci_recording_order.py",
        ],
    },
    BEFORE_D161: {
        "rule_semantics": (
            "Remove the narrow D161 spare case from `scripts/ci_receipt.py::ledger_row_of` and "
            "`ledger_checks`, or make those functions encode the pre-D161 latest-listed reading; "
            "the tests that pin D161 must change in the same decision commit."
        ),
        "fetch_semantics": (
            "No fetch-policy widening is needed for consistency: `fetch` already stores the "
            "latest listed run whatever it concluded. Consequences for green observations that "
            "would be replaced by concluded-nothing runs must be named in the decision entry."
        ),
        "tests": [
            "tests/test_ci_run_displacement.py",
            "tests/test_ci_receipt.py",
            "tests/test_ci_recording_order.py",
        ],
    },
    "latest_run_that_was_not_cancelled_whole": {
        "rule_semantics": (
            "Change the ledger-check reading in `scripts/ci_receipt.py::ledger_row_of` and "
            "`ledger_checks` so exactly the whole-cancelled kind is spared, with no pytest "
            "progress marker, failed job or missing job evidence recolored."
        ),
        "fetch_semantics": (
            "Change `_latest_listed_run`, `_check_latest_listed` and `fetch` together if fetch "
            "is to follow the rule; otherwise the decision must explicitly preserve the present "
            "date-order fetch/ledger-check mismatch."
        ),
        "tests": [
            "tests/test_ci_run_displacement.py",
            "tests/test_ci_receipt.py",
            "tests/test_ci_recording_order.py",
        ],
    },
    "latest_concluded_run_unless_inconclusive_cancellation": {
        "rule_semantics": (
            "Change `scripts/ci_receipt.py::ledger_row_of` and `ledger_checks` to distinguish "
            "inconclusive cancellation from failed/unknown cancellation exactly as the rule "
            "states; a successful job in an incomplete matrix must remain partial evidence only."
        ),
        "fetch_semantics": (
            "Change `_latest_listed_run`, `_check_latest_listed` and `fetch` together if fetch "
            "is to choose by the same job-evidence reading; otherwise the decision must "
            "explicitly preserve the present date-order fetch/ledger-check mismatch."
        ),
        "tests": [
            "tests/test_ci_run_displacement.py",
            "tests/test_ci_receipt.py",
            "tests/test_ci_recording_order.py",
        ],
    },
    "latest_run_on_the_observed_branch": {
        "rule_semantics": (
            "Change `scripts/ci_receipt.py::ledger_row_of` and `ledger_checks` to compare each "
            "later run's branch with the stored observation's branch, and state in the decision "
            "entry that same-commit adverse evidence on another branch is set aside by this rule."
        ),
        "fetch_semantics": (
            "A fetch implementation would need a branch-aware selection rule tied to the stored "
            "observation, not merely a date ordering; `_latest_listed_run`, "
            "`_check_latest_listed` and `fetch` must change together if fetch is aligned."
        ),
        "tests": [
            "tests/test_ci_run_displacement.py",
            "tests/test_ci_receipt.py",
            "tests/test_ci_recording_order.py",
        ],
    },
}

ROLLBACK_SEMANTICS: dict[str, str] = {
    IN_FORCE: (
        "Rollback of a confirmation removes the confirmation entry and any fetch-alignment "
        "change made with it, restores the prior generated followers through their owning "
        "builders, and leaves D161's implementation as the unconfirmed rule in force. It does "
        "not erase public run history or turn the red receipt check green."
    ),
    BEFORE_D161: (
        "Rollback restores the D161 spare-case implementation and its exact test expectations, "
        "regenerates the receipt, packet and downstream followers, and leaves any already "
        "committed observation files in place even when the restored rule again lets their "
        "stored runs stand or fall differently."
    ),
    "latest_run_that_was_not_cancelled_whole": (
        "Rollback removes the whole-cancellation carve-out from both ledger check and any "
        "aligned fetch selection, restores the D161 spare case and date-order fetch semantics, "
        "and reruns the full validation cascade. It never rewrites cancelled jobs as successful, "
        "failed or timed out."
    ),
    "latest_concluded_run_unless_inconclusive_cancellation": (
        "Rollback removes the job-evidence displacement reading from both ledger check and any "
        "aligned fetch selection, restores the prior rule and test pins, and preserves the "
        "distinction between partial matrix success, cancellation, failure and unknown state."
    ),
    "latest_run_on_the_observed_branch": (
        "Rollback removes branch-aware displacement and any branch-aware fetch selection, "
        "restores branch-independent evidence treatment and the prior test pins, and does not "
        "delete or demote same-commit evidence merely because it arrived on another branch."
    ),
}

COMMON_ROLLBACK_INVARIANTS = [
    "never delete, rewrite or rebase exact run records, job records, logs, ledger rows, prose claims or stored observations as part of rollback",
    "never recolour cancellation, failure, success, timeout, interruption or unknown state to make a rollback coherent",
    "restore implementation and test pins together; never roll back only the gate or only its tests",
    "rebuild generated followers through their owning builders and rerun the validation cascade after rollback",
    "a rollback is a new recorded state, not proof that either the adopted or restored policy is correct",
]

GENERATED_FOLLOWER_COMMANDS = [
    "make ci-run-displacement-packet",
    "make ci-recording-followers",
    "make operator-decisions",
    "make operator-decision-agenda",
    "make operator-execution-runbook",
    "make operator-evidence-endgame",
    "make owner-operator-prerequisites",
    "make closure-matrix",
    "make decision-scope",
]


class DisplacementError(RuntimeError):
    """The ledger or the receipt cannot be read."""


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DisplacementError(f"{path}: {exc}") from exc


def _key(run: dict[str, Any]) -> tuple[str, int]:
    return (run.get("created_at") or "", run["id"])


def matrix_facts(run: dict[str, Any]) -> dict[str, Any]:
    """The exact job facts of a ledger row, without calling cancellation a failure.

    `failed_steps` and `failed_subtarget` are not read as test failure here: a job cancelled
    inside `make validate` carries them because that was the step in progress. Failure means a
    job conclusion of `failure` or a failed test name read from a log.
    """
    jobs = run.get("jobs") or []
    conclusions = sorted({str(j.get("conclusion")) for j in jobs})
    failed_tests = any(bool(j.get("failed_tests")) for j in jobs)
    failed_job = any(j.get("conclusion") == "failure" for j in jobs)
    successful_job = any(j.get("conclusion") == "success" for j in jobs)
    every_cancelled = bool(jobs) and all(j.get("conclusion") == "cancelled" for j in jobs)
    success_or_cancelled = bool(jobs) and all(
        j.get("conclusion") in {"success", "cancelled"} for j in jobs
    )
    return {
        "n_jobs": len(jobs),
        "job_conclusions": conclusions,
        "a_job_concluded_success": successful_job,
        "a_job_concluded_failure": failed_job,
        "a_failed_test_is_read": failed_tests,
        "every_job_concluded_cancelled": every_cancelled,
        "every_job_concluded_success_or_cancelled": success_or_cancelled,
        "no_failed_evidence_is_read": bool(jobs) and not failed_job and not failed_tests,
    }


def kind_of(run: dict[str, Any]) -> str:
    """The kind of a ledger row, as a later run of a commit that has an observation."""
    conclusion = run.get("conclusion")
    if conclusion is None:
        return "not_concluded"
    if conclusion == "cancelled":
        facts = matrix_facts(run)
        if facts["every_job_concluded_cancelled"] and not facts["a_failed_test_is_read"]:
            return "cancelled_in_every_job_with_no_failed_evidence_read"
        if (
            facts["a_job_concluded_success"]
            and facts["every_job_concluded_success_or_cancelled"]
            and not facts["a_failed_test_is_read"]
        ):
            return "cancelled_with_a_job_success_and_no_failed_evidence_read"
        return "cancelled_with_failed_or_unknown_evidence_read"
    if conclusion in ("failure", "success"):
        return str(conclusion)
    return "other_conclusion"


def displaces(
    rule: str, later: dict[str, Any], observed: dict[str, Any], runs: list[dict[str, Any]]
) -> bool:
    """Whether `later`, a run listed after the ledger row `observed` of the same commit,
    displaces it under `rule`. `runs` is the whole ledger: D161's case needs the other rows."""
    spec = RULES[rule]
    if spec["also_requires_same_branch"] and later.get("head_branch") != observed.get(
        "head_branch"
    ):
        return False
    if spec.get(
        "spares_a_run_that_concluded_nothing_on_another_branch"
    ) and _ci_receipt().concluded_nothing_on_another_branch(later, observed, runs):
        return False
    return kind_of(later) in spec["displaces"]


def read(ledger: dict[str, Any], receipt: dict[str, Any]) -> dict[str, Any]:
    """Pure. One row per observation whose commit has a later listed run than the stored one.

    An observation whose run the ledger does not list is not a row: there is nothing to place
    the other runs after, and the ledger check of the receipt already fails on it.
    """
    runs = ledger["runs"]
    rows = []
    for obs in receipt["observations"]:
        stored = [r for r in runs if r["id"] == obs["run"]["id"]]
        if len(stored) != 1:
            continue
        mine = stored[0]
        later = sorted(
            (
                r
                for r in runs
                if r["head_sha"] == obs["commit"] and r["id"] != mine["id"] and _key(r) > _key(mine)
            ),
            key=_key,
        )
        if not later:
            continue
        rows.append(
            {
                "commit": obs["commit"],
                "observed_run_id": mine["id"],
                "observed_run_branch": mine.get("head_branch"),
                "observed_green": obs["green_on_every_matrix_interpreter"],
                "later_listed_runs": [
                    {
                        "run_id": r["id"],
                        "created_at": r.get("created_at"),
                        "head_branch": r.get("head_branch"),
                        "started_by_the_observed_branch": r.get("head_branch")
                        == mine.get("head_branch"),
                        "conclusion": r.get("conclusion"),
                        "kind": kind_of(r),
                        "matrix_facts": matrix_facts(r),
                        # The push that cancelled it, when it is listed. D143's condition for
                        # justifying a cancelled run in merged history; reported, not required.
                        "a_later_run_on_its_branch_is_listed": any(
                            x.get("head_branch") == r.get("head_branch") and _key(x) > _key(r)
                            for x in runs
                        ),
                        "displaces_under": {rule: displaces(rule, r, mine, runs) for rule in RULES},
                    }
                    for r in later
                ],
                "displaced_under": {
                    rule: any(displaces(rule, r, mine, runs) for r in later) for rule in RULES
                },
            }
        )
    return {
        "rule_in_force": IN_FORCE,
        "ledger_fetched_at": ledger.get("fetched_at"),
        "observations_with_a_later_listed_run": rows,
        "n_displaced_under": {
            rule: sum(row["displaced_under"][rule] for row in rows) for rule in RULES
        },
        "not_established": (
            "What a cancelled run would have concluded; that a run cancelled whole had no "
            "failed test; anything about a run created after ledger_fetched_at. No rule but "
            f"{IN_FORCE} is applied by make ci-receipt-check, and fetch stores the latest "
            "listed run whatever it concluded."
        ),
    }


def _ci_receipt() -> Any:
    name = "ci_receipt"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts/ci_receipt.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def head(root: Path, receipt: dict[str, Any], result: dict[str, Any], rev: str) -> dict[str, Any]:
    """The state `head-status` gives `rev`, beside whether what it rests on is displaced.

    `head-status` and `head-check` read git and the observations and no ledger check, so a
    state of theirs can rest on an observation that `make ci-receipt-check` no longer lets
    stand. This sets the two side by side and changes neither.
    """
    status = _ci_receipt().head_status(root, receipt, rev)
    rests_on = [o["commit"] for o in status["most_recent_observed_ancestors"]]
    if status["has_an_observation_in_this_receipt"]:
        rests_on = [status["commit"]]
    by_commit = {r["commit"]: r for r in result["observations_with_a_later_listed_run"]}
    return {
        "commit": status["commit"],
        "state": status["state"],
        "rests_on_the_observation_of": rests_on,
        "an_observation_it_rests_on_is_displaced_under": {
            rule: any(c in by_commit and by_commit[c]["displaced_under"][rule] for c in rests_on)
            for rule in RULES
        },
        "read_by_head_check": False,
    }


def _sha256(rel: str, root: Path | None = None) -> str:
    root = ROOT if root is None else root
    return hashlib.sha256((root / rel).read_bytes()).hexdigest()


def flattened_affected_runs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One owner-facing row per later listed run that affects a stored observation."""
    return [
        {
            "commit": row["commit"],
            "observed_run_id": row["observed_run_id"],
            "observed_run_branch": row["observed_run_branch"],
            "observed_green": row["observed_green"],
            "later_run_id": later["run_id"],
            "later_run_created_at": later["created_at"],
            "later_run_branch": later["head_branch"],
            "started_by_the_observed_branch": later["started_by_the_observed_branch"],
            "conclusion": later["conclusion"],
            "kind": later["kind"],
            "job_conclusions": later["matrix_facts"]["job_conclusions"],
            "a_failed_test_is_read": later["matrix_facts"]["a_failed_test_is_read"],
            "a_later_run_on_its_branch_is_listed": later["a_later_run_on_its_branch_is_listed"],
            "displaces_under_rule_in_force": later["displaces_under"][IN_FORCE],
        }
        for row in rows
        for later in row["later_listed_runs"]
    ]


def projected_receipt_effect(
    rule: str, rows: list[dict[str, Any]], red_checks: list[str]
) -> dict[str, Any]:
    """The narrow projection of one policy onto the committed rows; never a validation claim."""
    failing = [
        {
            "commit": row["commit"],
            "observed_run_id": row["observed_run_id"],
            "later_run_ids": [x["run_id"] for x in row["later_listed_runs"]],
        }
        for row in rows
        if row["displaced_under"][rule]
    ]
    other_red = [name for name in red_checks if name != LATEST_CHECK]
    return {
        "projection_condition": (
            "only if the policy is implemented exactly, every generated follower is rebuilt, "
            "and no evidence changes meanwhile"
        ),
        "rows_failing_latest_run_check_on_current_committed_rows": failing,
        "latest_run_check_would_pass_on_current_committed_rows": not failing,
        "other_committed_receipt_red_checks": other_red,
        "would_clear_the_only_committed_red_receipt_check_on_current_rows": (
            not failing and red_checks == [LATEST_CHECK]
        ),
        "does_not_make_the_receipt_green_before_implementation": True,
        "does_not_convert_temporary_debt_or_create_exact_evidence": True,
        "does_not_establish_what_a_cancelled_run_would_have_concluded": True,
    }


def validation_cascade(red_checks: list[str]) -> list[dict[str, Any]]:
    """The ordered cascade a lawful adoption or rollback must survive; it performs nothing."""
    receipt_state = (
        "currently red only on " + LATEST_CHECK
        if red_checks == [LATEST_CHECK]
        else "currently red checks: " + (", ".join(red_checks) if red_checks else "none")
    )
    return [
        {
            "order": 1,
            "stage": "pre-decision packet integrity",
            "actor": "implementer",
            "commands": [
                "make ci-run-displacement-packet-check",
                "uv run pytest tests/test_ci_run_displacement.py -q",
            ],
            "required_reading": (
                "the packet and owner document are byte-current, `decision` is null, every "
                "affected run is priced under every candidate rule, and no semantic test asserts "
                "the undecided answer away"
            ),
        },
        {
            "order": 2,
            "stage": "record the owner/operator answer before implementation",
            "actor": "owner/operator named by the register, not this packet",
            "commands": [],
            "required_reading": (
                "one dated DECISIONS.md entry names the selected rule or the deferral "
                "disposition, explicitly answers the fetch-alignment subquestion, names rollback, "
                "and does not erase or recolour any run state; no command in this packet grants "
                "that authority"
            ),
        },
        {
            "order": 3,
            "stage": "implement exactly the recorded semantics",
            "actor": "implementer",
            "commands": [],
            "required_reading": (
                "rule semantics, fetch semantics, tests and generated followers move in one "
                "coherent decision commit; deferral moves no rule or fetch code; no red check is "
                "edited green by hand"
            ),
        },
        {
            "order": 4,
            "stage": "focused semantic checks",
            "actor": "implementer",
            "commands": [
                "uv run pytest tests/test_ci_run_displacement.py tests/test_ci_receipt.py tests/test_ci_recording_order.py tests/test_ci_merged_runs.py -q",
            ],
            "required_reading": (
                "displacement, receipt, recording-order and merged-history semantics agree; a "
                "focused pass is not a validate receipt"
            ),
        },
        {
            "order": 5,
            "stage": "generated-follower fixed point",
            "actor": "implementer",
            "commands": GENERATED_FOLLOWER_COMMANDS,
            "required_reading": (
                "each generated file is rewritten by its owning builder until no byte moves; "
                "hand-editing a generated output is failure, not repair"
            ),
        },
        {
            "order": 6,
            "stage": "CI receipt and conversion boundaries",
            "actor": "implementer",
            "commands": [
                "make ci-receipt-check",
                "make ci-merged-runs-check",
                "make ci-conversion-execution-check",
                "make ci-recursive-conversion-readiness-check",
            ],
            "required_reading": (
                "the latest-run check projection is tested against real receipt bytes; "
                + receipt_state
                + "; temporary debt remains unconverted unless its independent exact "
                "green-descendant/evidence preconditions hold"
            ),
        },
        {
            "order": 7,
            "stage": "full local validation",
            "actor": "implementer",
            "commands": ["make validate"],
            "required_reading": (
                "a complete green validate is separate evidence about the implementation commit; "
                "focused passes and packet checks never substitute for it"
            ),
        },
        {
            "order": 8,
            "stage": "exact validation receipt where the integration discipline requires one",
            "actor": "implementer",
            "commands": ["make validate-receipt", "make validate-receipt-status"],
            "required_reading": (
                "the receipt must be of the exact commit and green; interrupted, timeout, red "
                "and missing receipt states remain distinct and are never completion evidence"
            ),
        },
        {
            "order": 9,
            "stage": "post-push hosted observation and recursive-CI consequence",
            "actor": "separate later recording process",
            "commands": [],
            "required_reading": (
                "a hosted run of the decision commit cannot be recorded by that commit itself; "
                "any later success, failure or cancellation is new run history, and no recursive "
                "conversion follows from the policy decision alone"
            ),
        },
    ]


def machine_checks(red_checks: list[str]) -> list[dict[str, Any]]:
    """Machine checks named for the owner, with exact proof boundaries."""
    return [
        {
            "id": "packet-byte-current",
            "command": "make ci-run-displacement-packet-check",
            "proves": "the JSON packet and owner document are exactly what committed evidence and this builder produce",
            "does_not_prove": "that any candidate policy is correct or decided",
        },
        {
            "id": "displacement-semantics",
            "command": "uv run pytest tests/test_ci_run_displacement.py -q",
            "proves": "run-kind classification, candidate-rule outcomes, packet currency, null decision state and non-erasure controls",
            "does_not_prove": "hosted correctness of any run or what cancellation would have become",
        },
        {
            "id": "receipt-consistency",
            "command": "make ci-receipt-check",
            "proves": "the committed receipt is byte-current and its ledger checks are applied as implemented",
            "does_not_prove": "that the policy behind a green ledger check is the owner/operator's chosen policy",
            "current_committed_red_checks": red_checks,
        },
        {
            "id": "merged-history-inventory",
            "command": "make ci-merged-runs-check",
            "proves": "non-success merged-history rows are observed or justified under their separate inventory rules",
            "does_not_prove": "that any temporary row can be converted",
        },
        {
            "id": "full-validation",
            "command": "make validate",
            "proves": "the full validation suite of the implementation commit when actually run green",
            "does_not_prove": "anything before it is run; this packet neither runs nor claims it",
        },
        {
            "id": "exact-validation-receipt",
            "command": "make validate-receipt",
            "proves": "a controlled exact-commit local validation receipt when it completes green",
            "does_not_prove": "hosted matrix success, cryptographic provenance or correctness of an owner/operator policy",
        },
    ]


def decision_recording_contract() -> dict[str, Any]:
    """What recording an answer would require; no answer is written here."""
    return {
        "decision_surface": "/decision",
        "current_value": None,
        "authorized_actor": "the owner/operator named by the operator decision register, never this packet",
        "allowed_rule_values": sorted(RULES),
        "non_rule_deferral_value": DEFER_RECORDING,
        "a_lawful_record_requires": [
            "a dated DECISIONS.md entry naming `ci-run-displacement-policy` and the selected rule or deferral in words",
            "an explicit answer to whether fetch continues date-order latest-run selection or is aligned with the selected displacement rule",
            "implementation, tests, the operator-register row and this packet's undecided-state machinery changed coherently in the same commit so no artifact still asserts a decided question is open",
            "a rollback clause naming the prior rule, the fetch semantics being restored, generated followers and validation cascade",
            "no edit that merely suppresses the red receipt check or rewrites evidence to agree with it",
        ],
        "a_lawful_record_must_not": [
            "choose a policy inside this generated packet before the dated entry exists",
            "erase exact run records, logs, ledger rows, prose claims or green observations",
            "treat cancellation, partial matrix success, interruption, timeout or missing evidence as a completed pass or failure",
            "claim recursive-CI conversion eligibility without the independent green-descendant and exact-evidence preconditions",
        ],
        "deferral_disposition": {
            "id": DEFER_RECORDING,
            "what": (
                "leave the head unrecorded and the receipt red while lawful exact evidence or a "
                "later explicit policy changes the facts; no rule or fetch implementation moves"
            ),
            "consequence": (
                "the latest-run receipt check remains red on the wave-16 row under the rule in "
                "force; temporary recursive-CI debt remains unconverted; no evidence is erased"
            ),
            "rollback": (
                "remove the deferral record and return the question to undecided, or supersede "
                "it with a dated policy decision; because deferral changes no implementation, "
                "there is no code rollback beyond generated bookkeeping"
            ),
        },
    }


def operator_packet(
    ledger: dict[str, Any], receipt: dict[str, Any], root: Path | None = None
) -> dict[str, Any]:
    """The machine-readable operator packet for the displacement question.

    It is derived from the committed ledger and receipt. `decision` is null by construction:
    the packet prices what each candidate rule would do and neither recommends nor applies it.
    """
    root = ROOT if root is None else root
    result = read(ledger, receipt)
    rows = result["observations_with_a_later_listed_run"]
    affected = flattened_affected_runs(rows)
    blocked = [r for r in rows if r["displaced_under"][IN_FORCE]]
    red_checks = sorted(name for name, ok in receipt["ledger"]["checks"].items() if not ok)
    return {
        "schema_version": "contabench.ci_run_displacement_operator_packet.v3",
        "what": (
            "Machine-readable owner/operator decision packet for whether a later hosted run "
            "displaces an exact stored observation of the same commit. It names every affected "
            "run in the committed displacement scope, exact job facts, policy consequences, "
            "validation cascade, rollback semantics and machine checks. It is not evidence of a "
            "new run, not a receipt, not a validation result and not a decision."
        ),
        "decision": None,
        "decides": [],
        "recommends": [],
        "question": {
            "id": "ci-run-displacement-policy",
            "owner": "operator",
            "owner_packet": True,
            "text": (
                "When a hosted run of a commit is listed after an exact stored observation "
                "of that commit, which kinds of later run displace the stored observation?"
            ),
            "recording_surface": "a dated DECISIONS.md entry plus the code/test change it names",
        },
        "decision_recording_contract": decision_recording_contract(),
        "affected_run_scope": {
            "exhaustive_over": (
                "every stored receipt observation whose commit has a later listed run in the "
                "committed ledger at ledger_fetched_at"
            ),
            "n_observation_rows": len(rows),
            "n_later_listed_runs": len(affected),
            "excluded_and_why": {
                "temporary_recursive_ci_rows": (
                    "not displacement rows unless the same commit also has a stored receipt "
                    "observation with a later listed run; their conversion preconditions are separate"
                ),
                "runs_of_unobserved_commits": "no stored observation exists for the policy to displace",
                "runs_created_after_ledger_fetched_at": "outside the committed ledger snapshot",
            },
        },
        "affected_runs": affected,
        "exact_evidence_preserved": {
            "stored_observations_are_not_erased": True,
            "the_packet_writes_no_observation": True,
            "green_observations_in_blocking_rows": [
                {
                    "commit": r["commit"],
                    "observed_run_id": r["observed_run_id"],
                    "observed_green": r["observed_green"],
                }
                for r in blocked
            ],
        },
        "in_force_semantics": {
            "rule": IN_FORCE,
            "receipt_check": LATEST_CHECK,
            "exact_reading": (
                "A later listed run displaces unless it is the narrow D161 case: cancelled, "
                "every job cancelled with no failed test read, started by another branch, and "
                "superseded by a later run of that branch. A cancelled run with one successful "
                "job and one cancelled job is outside that spare case even though no failed "
                "test or failed job is read."
            ),
            "committed_receipt_red_checks": red_checks,
        },
        "job_fact_semantics": {
            "failed_steps_is_not_test_failure": True,
            "failed_subtarget_is_not_test_failure": True,
            "a_successful_job_is_not_a_completed_matrix": True,
            "a_successful_job_is_not_a_failed_job": True,
        },
        "options": [
            {
                "id": rule,
                "in_force": rule == IN_FORCE,
                "what": spec["what"],
                "displaces_kinds": list(spec["displaces"]),
                "also_requires_same_branch": spec["also_requires_same_branch"],
                "spares_a_run_that_concluded_nothing_on_another_branch": bool(
                    spec.get("spares_a_run_that_concluded_nothing_on_another_branch")
                ),
                "costs": spec["costs"],
                "n_committed_observations_displaced": result["n_displaced_under"][rule],
                "committed_rows_priced": [
                    {
                        "commit": r["commit"],
                        "observed_run_id": r["observed_run_id"],
                        "later_run_ids": [x["run_id"] for x in r["later_listed_runs"]],
                        "displaces": r["displaced_under"][rule],
                    }
                    for r in rows
                ],
                "projected_receipt_effect": projected_receipt_effect(rule, rows, red_checks),
                "implementation_surfaces": IMPLEMENTATION_SURFACES[rule],
                "rollback_semantics": ROLLBACK_SEMANTICS[rule],
                "ci_conversion_closure_effect": (
                    "At most this removes or preserves the displacement blocker of the receipt "
                    "latest-run check. It converts no temporary row, fetches no run, creates no "
                    "green strict descendant and closes no recursive-CI or closure gate."
                ),
            }
            for rule, spec in RULES.items()
        ],
        "committed_rows": rows,
        "validation_cascade": validation_cascade(red_checks),
        "machine_checks": machine_checks(red_checks),
        "rollback_semantics": {
            "common_invariants": COMMON_ROLLBACK_INVARIANTS,
            "by_rule": ROLLBACK_SEMANTICS,
            "deferral": decision_recording_contract()["deferral_disposition"]["rollback"],
        },
        "machine_self_checks": {
            "decision_is_null": True,
            "exactly_one_option_is_in_force": sum(rule == IN_FORCE for rule in RULES) == 1,
            "every_candidate_rule_prices_every_committed_row": len(
                {(rule, row["commit"], row["observed_run_id"]) for rule in RULES for row in rows}
            )
            == len(RULES) * len(rows),
            "flattened_affected_rows_match_committed_rows": len(affected)
            == sum(len(r["later_listed_runs"]) for r in rows),
            "per_later_displacement_rows_are_exact": all(
                row["displaced_under"][rule]
                == any(later["displaces_under"][rule] for later in row["later_listed_runs"])
                for row in rows
                for rule in RULES
            ),
            "committed_red_checks_are_carried_exactly": red_checks
            == sorted(name for name, ok in receipt["ledger"]["checks"].items() if not ok),
            "no_successful_job_is_called_a_completed_matrix": True,
            "no_failed_step_is_called_a_failed_test": True,
        },
        "not_established": result["not_established"],
        "non_deciding_repair": {
            "made": (
                "The reader separates a cancellation with a successful job and no failed "
                "evidence read from a cancellation with failed or unknown evidence; tests "
                "state the committed red receipt exactly instead of asserting the undecided "
                "policy away."
            ),
            "not_made": (
                "No candidate rule is put in force, fetch is unchanged, the stored green "
                "observation and its files are unchanged, and make ci-receipt-check is not "
                "declared green."
            ),
        },
        "inputs": {
            # One line an input: the recording reader can tell a digest that moved with the
            # evidence from any other edit, and the receipt-digest scan can see which file the
            # digest belongs to.
            "ledger": f"{LEDGER}#sha256:{_sha256(LEDGER, root)}",
            "receipt": f"{RECEIPT}#sha256:{_sha256(RECEIPT, root)}",
            "script": (
                "scripts/ci_run_displacement.py#sha256:"
                + _sha256("scripts/ci_run_displacement.py", root)
            ),
            "receipt_script": "scripts/ci_receipt.py#sha256:"
            + _sha256("scripts/ci_receipt.py", root),
        },
        "calls_no_model": True,
        "fetches_nothing": True,
        "builds_no_test_frozen_item": True,
    }


def packet_text(ledger: dict[str, Any], receipt: dict[str, Any], root: Path | None = None) -> str:
    return json.dumps(operator_packet(ledger, receipt, root), indent=2, ensure_ascii=False) + "\n"


def _md(value: Any) -> str:
    """One table cell of generated markdown, with no formatting interpreted as syntax."""
    text = (
        json.dumps(value, ensure_ascii=False)
        if isinstance(value, bool) or value is None
        else str(value)
    )
    return text.replace("|", "\\|").replace("\n", " ")


def owner_document_text(packet: dict[str, Any]) -> str:
    """Render the owner-readable packet from the machine packet, without volatile input hashes."""
    lines = [
        "# Cancelled-run displacement owner packet",
        "",
        "Generated by `scripts/ci_run_displacement.py packet --write` alongside `data/integration/ci_run_displacement_operator_packet.json`. Do not edit this file by hand; edit neither generated file to make a policy fact agree with a gate.",
        "",
        "**Decision:** `null`. **Recommended rule:** none. **Authority:** the owner/operator named by `docs/OPERATOR_DECISION_REGISTER.md`; this packet is evidence layout only.",
        "",
        "This packet is not a run observation, not a validation receipt, not hosted evidence, not recursive-CI conversion evidence, and not permission to fetch, convert, tag or close anything. No stored green observation is erased by it.",
        "",
        '## Scope of "all affected runs"',
        "",
        packet["affected_run_scope"]["exhaustive_over"][:1].upper()
        + packet["affected_run_scope"]["exhaustive_over"][1:]
        + ". The scope is deliberately narrower than all cancelled or failed hosted history: temporary recursive-CI rows, runs of unobserved commits and runs created after `ledger_fetched_at` are excluded for the reasons in the machine packet.",
        "",
        "| Observed commit | Stored run | Stored green | Later run | Later conclusion | Kind | Jobs | Failed test read | Later branch | Same branch | Superseded on its branch | Displaces under rule in force |",
        "|---|---:|---|---:|---|---|---|---|---|---|---|---|",
    ]
    for row in packet["affected_runs"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{row['commit']}`",
                    str(row["observed_run_id"]),
                    _md(row["observed_green"]),
                    str(row["later_run_id"]),
                    _md(row["conclusion"]),
                    f"`{row['kind']}`",
                    ", ".join(row["job_conclusions"]),
                    _md(row["a_failed_test_is_read"]),
                    f"`{row['later_run_branch']}`",
                    _md(row["started_by_the_observed_branch"]),
                    _md(row["a_later_run_on_its_branch_is_listed"]),
                    _md(row["displaces_under_rule_in_force"]),
                ]
            )
            + " |"
        )
    lines += [
        "",
        "## Policy consequences on the committed rows",
        "",
        "These are conditional projections, not validation results. `would clear the only committed red receipt check` means only the narrow latest-run check on the rows above, only if the implementation is exact and no evidence changes. It does not mean `make ci-receipt-check` is green now, recursive conversion is eligible, or temporary debt is evidence.",
        "",
        "| Policy | In force | Rows displaced here | Would clear the only committed red receipt check | Immediate consequence and cost |",
        "|---|---|---:|---|---|",
    ]
    for option in packet["options"]:
        effect = option["projected_receipt_effect"]
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{option['id']}`",
                    _md(option["in_force"]),
                    str(option["n_committed_observations_displaced"]),
                    _md(effect["would_clear_the_only_committed_red_receipt_check_on_current_rows"]),
                    _md(option["costs"]),
                ]
            )
            + " |"
        )
    deferral = packet["decision_recording_contract"]["deferral_disposition"]
    lines += [
        "",
        "### Non-rule disposition: `leave_the_head_unrecorded`",
        "",
        "**What it does:** " + deferral["what"] + ".",
        "",
        "**Consequence:** " + deferral["consequence"] + ".",
        "",
        "**Rollback:** " + deferral["rollback"] + ".",
        "",
        "## Implementation surfaces and rollback, policy by policy",
    ]
    for option in packet["options"]:
        surfaces = option["implementation_surfaces"]
        lines += [
            "",
            f"### `{option['id']}`",
            "",
            "- **Rule semantics:** " + surfaces["rule_semantics"],
            "- **Fetch semantics:** " + surfaces["fetch_semantics"],
            "- **Tests that must move coherently:** "
            + ", ".join(f"`{x}`" for x in surfaces["tests"]),
            "- **Rollback:** " + option["rollback_semantics"],
            "- **CI-conversion boundary:** " + option["ci_conversion_closure_effect"],
        ]
    lines += [
        "",
        "## Validation cascade for adoption or rollback",
        "",
        "The cascade is ordered. A later green step never repairs an earlier red one retroactively, and no step grants owner/operator authority.",
    ]
    for stage in packet["validation_cascade"]:
        commands = (
            " Commands: " + "; ".join(f"`{command}`" for command in stage["commands"])
            if stage["commands"]
            else " No command is part of this stage."
        )
        lines += [
            "",
            f"{stage['order']}. **{stage['stage']}** ({stage['actor']}): "
            + stage["required_reading"]
            + commands,
        ]
    lines += [
        "",
        "## Machine checks and their proof boundaries",
        "",
        "| Check | Command | Proves | Does not prove |",
        "|---|---|---|---|",
    ]
    for check in packet["machine_checks"]:
        lines.append(
            "| `{}` | `{}` | {} | {} |".format(
                check["id"], check["command"], _md(check["proves"]), _md(check["does_not_prove"])
            )
        )
    lines += [
        "",
        "## Rollback invariants",
        "",
    ]
    lines += ["- " + item for item in packet["rollback_semantics"]["common_invariants"]]
    lines += [
        "",
        "## What is not established",
        "",
        packet["not_established"],
        "",
        "The packet's `decision` remains `null` until a dated owner/operator entry and coherent implementation change say otherwise. Nothing here chooses that entry.",
        "",
    ]
    return "\n".join(lines)


def write_packet(root: Path | None = None) -> None:
    """Write the machine and owner-readable packets of `root` through the owning builder."""
    root = ROOT if root is None else root
    ledger = _load(root / LEDGER)
    receipt = _load(root / RECEIPT)
    packet = operator_packet(ledger, receipt, root)
    path = root / OPERATOR_PACKET
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    doc_path = root / OWNER_PACKET_DOC
    doc_path.parent.mkdir(parents=True, exist_ok=True)
    doc_path.write_text(owner_document_text(packet), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("report", "check", "packet"):
        p = sub.add_parser(name)
        if name != "packet":
            p.add_argument("--ledger", default=None, help="a ledger other than the committed one")
        if name == "report":
            p.add_argument("--rev", default="HEAD")
        elif name == "packet":
            p.add_argument("--write", action="store_true", help="write the committed packet")
        else:
            p.add_argument("--rule", default=IN_FORCE, choices=sorted(RULES))
    args = parser.parse_args(argv)
    try:
        ledger_arg = getattr(args, "ledger", None)
        ledger = _load(Path(ledger_arg) if ledger_arg else ROOT / LEDGER)
        receipt = _load(ROOT / RECEIPT)
        result = read(ledger, receipt)
        if args.command == "report":
            result["rules"] = {
                rule: {"what": spec["what"], "costs": spec["costs"]} for rule, spec in RULES.items()
            }
            try:
                result["head"] = head(ROOT, receipt, result, args.rev)
            except Exception as exc:  # no git, or a commit the clone lacks
                result["head"] = {"not_read": str(exc)}
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if args.command == "packet":
            packet = operator_packet(ledger, receipt, ROOT)
            text = json.dumps(packet, indent=2, ensure_ascii=False) + "\n"
            doc_text = owner_document_text(packet)
            path = ROOT / OPERATOR_PACKET
            doc_path = ROOT / OWNER_PACKET_DOC
            if args.write:
                write_packet(ROOT)
                print(f"ci-run-displacement: wrote {OPERATOR_PACKET} and {OWNER_PACKET_DOC}")
                return 0
            stale = []
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                stale.append(OPERATOR_PACKET)
            if not doc_path.is_file() or doc_path.read_text(encoding="utf-8") != doc_text:
                stale.append(OWNER_PACKET_DOC)
            if stale:
                print(
                    "ci-run-displacement: "
                    + " and ".join(stale)
                    + " is not what the evidence gives; run packet --write",
                    file=sys.stderr,
                )
                return 1
            print(f"ci-run-displacement: {OPERATOR_PACKET} and {OWNER_PACKET_DOC} are current")
            return 0
    except (DisplacementError, KeyError, TypeError) as exc:
        print(f"ci-run-displacement: {exc!r}", file=sys.stderr)
        return 2
    rows = result["observations_with_a_later_listed_run"]
    hit = [r for r in rows if r["displaced_under"][args.rule]]
    note = "" if args.rule == IN_FORCE else "; not the rule in force, and no gate reads this"
    print(
        f"ci-run-displacement: {len(rows)} observed commits have a later listed run; "
        f"{len(hit)} displaced under {args.rule}{note}"
    )
    for row in hit:
        kinds = ", ".join(f"{r['run_id']} {r['kind']}" for r in row["later_listed_runs"])
        print(
            f"ci-run-displacement: {row['commit'][:12]} run {row['observed_run_id']}: {kinds}",
            file=sys.stderr,
        )
    return 1 if hit else 0


if __name__ == "__main__":
    raise SystemExit(main())
