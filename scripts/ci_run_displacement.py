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

`report` prints JSON and exits 0. `check` exits 1 when an observation is displaced under
`--rule`, 2 when a file cannot be read. Its default is the rule in force, under which it
agrees with the ledger check of the receipt. Naming another rule is a statement by whoever
runs it: it moves no gate, and `make ci-receipt-check` and `fetch` go on applying the rule in
force. Offline; reads git only for the `head` part of `report`; fetches and writes nothing.
No answer here is an observation, and a kind is read from ledger rows whose logs are not
stored.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LEDGER = "data/manifests/ci_evidence/runs_ledger.json"
RECEIPT = "data/manifests/ci_receipt.json"

# What a later run of an observed commit can be, read from its ledger row.
KINDS = {
    "not_concluded": "The ledger lists the run with no conclusion: it had not ended at fetched_at.",
    "cancelled_before_any_job_failed": (
        "The run concluded `cancelled`, every job of it concluded `cancelled`, and no failed "
        "test was read from a job's log. The log is not stored, and a job cancelled inside "
        "`make test` prints no test name, so this is not evidence that no test had failed."
    ),
    "cancelled_after_a_job_failed": (
        "The run concluded `cancelled` and a job of it concluded otherwise than `cancelled`, "
        "or a failed test was read from a job's log, or the row lists no job."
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
            "A later run of kind `cancelled_before_any_job_failed` displaces nothing; every "
            "other later run displaces the stored one."
        ),
        "displaces": tuple(k for k in KINDS if k != "cancelled_before_any_job_failed"),
        "also_requires_same_branch": False,
        "costs": (
            "The stored run stands on the word of a ledger row: the cancelled run's logs are "
            "not stored, and a job cancelled after a test had failed and before pytest "
            "printed its name is read as this kind. `fetch` and the ledger check would "
            "have to choose the run by its jobs and not by its date."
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


class DisplacementError(RuntimeError):
    """The ledger or the receipt cannot be read."""


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DisplacementError(f"{path}: {exc}") from exc


def _key(run: dict[str, Any]) -> tuple[str, int]:
    return (run.get("created_at") or "", run["id"])


def kind_of(run: dict[str, Any]) -> str:
    """The kind of a ledger row, as a later run of a commit that has an observation."""
    conclusion = run.get("conclusion")
    if conclusion is None:
        return "not_concluded"
    if conclusion == "cancelled":
        jobs = run.get("jobs") or []
        whole = bool(jobs) and all(
            j.get("conclusion") == "cancelled" and not j.get("failed_tests") for j in jobs
        )
        return "cancelled_before_any_job_failed" if whole else "cancelled_after_a_job_failed"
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
                        # The push that cancelled it, when it is listed. D143's condition for
                        # justifying a cancelled run in merged history; reported, not required.
                        "a_later_run_on_its_branch_is_listed": any(
                            x.get("head_branch") == r.get("head_branch") and _key(x) > _key(r)
                            for x in runs
                        ),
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("report", "check"):
        p = sub.add_parser(name)
        p.add_argument("--ledger", default=None, help="a ledger other than the committed one")
        if name == "report":
            p.add_argument("--rev", default="HEAD")
        else:
            p.add_argument("--rule", default=IN_FORCE, choices=sorted(RULES))
    args = parser.parse_args(argv)
    try:
        ledger = _load(Path(args.ledger) if args.ledger else ROOT / LEDGER)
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
