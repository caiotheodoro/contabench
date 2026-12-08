#!/usr/bin/env python3
"""Exact validation-evidence backfill for first-parent merge heads.

The wave-9 integration merges were pushed before each merge head had its own receipt of
``make validate``. This script separates three things that are easy to blur:

* a committed, machine-readable account of the merge heads, their lane tips, the hosted lane
  runs now in the tree, and the recursive generated-follower defect that makes an exact green
  merge-head validation structurally unavailable under the current decision-scope rule;
* the exact command that backfills one missing receipt without moving the integration
  checkout (``record-validate --scratch --commit``), kept as heavy work for the integrator;
* a sequential collector that writes only local receipts outside the tracked tree, never
  edits a receipt that exists, treats a non-zero validation result as evidence rather than as
  an operational error, and never claims that a lane-tip hosted run validated a merge head.

The committed artifact is derived from git and committed evidence. Building or checking it
reruns no validation. ``collect`` is the only command that runs validation, and it is
deliberately sequential. Standard library only. No model call, no network, no probe, and no
``test_frozen`` item beyond what a validation run of the historical tree itself already defines.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "contabench.merge_validation_backfill.v1"
OUT_DIR_REL = "data/integration/merge_validation_backfill"
MERGE_VALIDATION_DIR_REL = "data/integration/merge_validation"
RECEIPT_DIR_REL = "data/integration/validate_receipts"
CI_EVIDENCE_REL = "data/manifests/ci_evidence"
DOC_REL = "docs/MERGE_VALIDATION_BACKFILL.md"
BEGIN = "<!-- BEGIN GENERATED: merge_validation_backfill -->"
END = "<!-- END GENERATED: merge_validation_backfill -->"
DECISION_HEADING = re.compile(r"(?m)^## \d{4}-\d{2}-\d{2} — (D\d+):")
RECEIPTS_ENV = "CONTABENCH_VALIDATE_RECEIPTS"
HEX40 = re.compile(r"^[0-9a-f]{40}$")


def _git_env() -> dict[str, str]:
    return {
        k: v
        for k, v in os.environ.items()
        if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX")
    }


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    out = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
        env=_git_env(),
    )
    if check and out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr.strip()}")
    return out


def git_text(repo: Path, *args: str) -> str:
    return git(repo, *args).stdout


def render_json(doc: Any) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def now_utc() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def committed_file(repo: Path, commit: str, rel: str) -> str | None:
    out = git(repo, "show", f"{commit}:{rel}", check=False)
    return out.stdout if out.returncode == 0 else None


def decision_entries(text: str | None) -> set[str]:
    return set(DECISION_HEADING.findall(text or ""))


def is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    return (
        git(repo, "merge-base", "--is-ancestor", ancestor, descendant, check=False).returncode == 0
    )


def ci_observations(repo: Path) -> list[dict[str, Any]]:
    """Committed hosted-run observations, run.json only. Logs stay where they are; the artifact
    names their directory but does not copy or summarize them into evidence they are not."""
    base = repo / CI_EVIDENCE_REL
    out: list[dict[str, Any]] = []
    if not base.is_dir():
        return out
    for directory in sorted(p for p in base.iterdir() if p.is_dir() and HEX40.match(p.name)):
        path = directory / "run.json"
        if not path.exists():
            continue
        try:
            run = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sha = run.get("head_sha")
        if not isinstance(sha, str) or not HEX40.match(sha):
            continue
        out.append(
            {
                "observed_commit": sha,
                "run_id": run.get("id"),
                "status": run.get("status"),
                "conclusion": run.get("conclusion"),
                "head_branch": run.get("head_branch"),
                "run_attempt": run.get("run_attempt"),
                "evidence_path": f"{CI_EVIDENCE_REL}/{sha}/run.json",
                "html_url": run.get("html_url"),
            }
        )
    return sorted(out, key=lambda r: (str(r["run_id"]), r["observed_commit"]))


def load_merge_validation(repo: Path, name: str) -> dict[str, Any] | None:
    path = repo / MERGE_VALIDATION_DIR_REL / f"{name}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def scope_facts(
    repo: Path, merge: str, first_parent: str, lane_tip: str, entries: list[str]
) -> dict[str, Any]:
    """Static facts about the recursive decision-scope follower at one merge.

    No old test is run. The comparison is exact: when the merge is the first commit on the
    first-parent line carrying an entry, a rebuilt decision scope at that head must classify it
    as a lane arrival and name this merge commit. The merge commit cannot have been known when
    its own content was written. In the wave-9 trees the committed scope still has the lane's
    line-local form, so the generated-file test cannot be byte-current.
    """
    parent_decisions = committed_file(repo, first_parent, "DECISIONS.md")
    merge_decisions = committed_file(repo, merge, "DECISIONS.md")
    parent_entries = decision_entries(parent_decisions)
    merge_entries = decision_entries(merge_decisions)
    introduced = [d for d in entries if d in merge_entries and d not in parent_entries]
    scope_text = committed_file(repo, merge, "data/manifests/decision_scope.json")
    scope: dict[str, Any] | None = None
    if scope_text is not None:
        try:
            scope = json.loads(scope_text)
        except ValueError:
            scope = None
    committed_arrivals: dict[str, Any] = {}
    if scope is not None:
        by_id = {row.get("id"): row for row in scope.get("entries", [])}
        for entry in introduced:
            row = by_id.get(entry)
            if row is None:
                committed_arrivals[entry] = {"present": False}
            else:
                arrival = row.get("arrival", {})
                committed_arrivals[entry] = {
                    "present": True,
                    "kind": arrival.get("kind"),
                    "merge": arrival.get("merge"),
                    "tip": arrival.get("tip"),
                }
    required = {d: {"kind": "lane", "merge": merge, "tip": lane_tip} for d in introduced}
    mismatches = {}
    for entry, want in required.items():
        got = committed_arrivals.get(entry, {"present": False})
        actual = {
            "kind": got.get("kind"),
            "merge": got.get("merge"),
            "tip": got.get("tip"),
        }
        if got.get("present") is not True or actual != want:
            mismatches[entry] = {"required": want, "committed": got}
    makefile = committed_file(repo, merge, "Makefile") or ""
    test_file_present = committed_file(repo, merge, "tests/test_decision_scope.py") is not None
    validate_lines = []
    in_validate = False
    for line in makefile.splitlines():
        if re.match(r"^validate:(?!=)", line):
            in_validate = True
            continue
        if in_validate and line and not line.startswith(("\t", " ", "#")):
            break
        if in_validate:
            validate_lines.append(line)
    validate_invokes_test = any(
        re.search(r"(?:^|\s)(?:\$\(MAKE\)\s+)?test(?:\s|$)", line) for line in validate_lines
    )
    scope_present = scope_text is not None
    mismatch_certain = bool(introduced) and scope_present and bool(mismatches)
    exact_green_impossible = bool(mismatch_certain and test_file_present and validate_invokes_test)
    return {
        "entries_arriving_on_the_first_parent_line_at_this_merge": introduced,
        "required_decision_scope_arrival": required,
        "committed_decision_scope_arrival": committed_arrivals,
        "decision_scope_mismatches": mismatches,
        "decision_scope_manifest_present": scope_present,
        "decision_scope_test_present": test_file_present,
        "validate_recipe_invokes_test": validate_invokes_test,
        "committed_decision_scope_is_certainly_not_the_rebuilt_form": mismatch_certain,
        "exact_green_validate_is_structurally_unavailable": exact_green_impossible,
        "reading": (
            "a static byte/schema comparison of the committed merge tree, not a validation run; "
            "it does not clear any other defect and does not make a red merge green"
        ),
    }


def lane_observations(
    repo: Path, lane_tip: str, first_parent: str, observations: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    rows = []
    side_commits = set(git_text(repo, "rev-list", f"{first_parent}..{lane_tip}").split())
    for obs in observations:
        sha = obs["observed_commit"]
        if sha not in side_commits:
            continue
        # Only the side branch introduced by this merge. Every hosted commit already
        # ancestor of the first parent is outside first_parent..lane_tip and is integration-line
        # history, not evidence of this lane.
        relation = "same_commit" if sha == lane_tip else "ancestor_of_merged_lane_tip"
        rows.append(
            {
                **obs,
                "relationship_to_merged_lane_tip": relation,
                "scope": (
                    "hosted evidence of the lane before integration; not a local validate "
                    "receipt and not validation of the merge head"
                ),
            }
        )
    return rows


def merge_rows(repo: Path, base: str, head: str, name: str) -> list[dict[str, Any]]:
    base_sha = git_text(repo, "rev-parse", f"{base}^{{commit}}").strip()
    head_sha = git_text(repo, "rev-parse", f"{head}^{{commit}}").strip()
    shas = git_text(
        repo,
        "rev-list",
        "--first-parent",
        "--merges",
        "--reverse",
        f"{base_sha}..{head_sha}",
    ).split()
    merge_validation = load_merge_validation(repo, name)
    mv_by_commit = {row["commit"]: row for row in (merge_validation or {}).get("rows", [])}
    observations = ci_observations(repo)
    rows: list[dict[str, Any]] = []
    for sha in shas:
        parents = git_text(repo, "rev-list", "--parents", "-n", "1", sha).split()[1:]
        first_parent = parents[0]
        lane_tip = parents[1] if len(parents) > 1 else None
        subject = git_text(repo, "log", "-1", "--format=%s", sha).rstrip("\n")
        entries = sorted(set(re.findall(r"\bD\d+\b", subject)))
        mv = mv_by_commit.get(sha, {})
        receipt = mv.get("receipt") or {"kind": "absent", "receipt": None, "rc": None}
        lane_obs = lane_observations(repo, lane_tip, first_parent, observations) if lane_tip else []
        scope = scope_facts(repo, sha, first_parent, lane_tip or "", entries)
        rows.append(
            {
                "commit": sha,
                "tree": git_text(repo, "rev-parse", f"{sha}^{{tree}}").strip(),
                "parents": parents,
                "subject": subject,
                "first_parent": first_parent,
                "merged_lane_tip": lane_tip,
                "merged_lane_tip_subject": (
                    git_text(repo, "log", "-1", "--format=%s", lane_tip).rstrip("\n")
                    if lane_tip
                    else None
                ),
                "merge_validation": {
                    "state": mv.get("state", "not_recorded"),
                    "collection": mv.get("collection", "not_recorded"),
                    "receipt": receipt,
                },
                "lane_hosted_observations_merged_by_ancestry": lane_obs,
                "recursive_generated_follower": scope,
                "backfill": {
                    "state_in_committed_tree": {
                        "green": "exact_green_receipt_recorded",
                        "failed": "exact_failed_receipt_recorded",
                        "receipt_invalid": "invalid_receipt_present",
                    }.get(receipt.get("kind"), "exact_receipt_absent"),
                    "exact_command": f"make validate-receipt SCRATCH=1 COMMIT={sha}",
                    "local_receipt_json": f"<receipts-dir>/{sha}.json",
                    "local_receipt_log": f"<receipts-dir>/{sha}.attempt-<attempt>.log",
                    "local_portable_companion": f"<receipts-dir>/{sha}.portable.json",
                    "local_compressed_log": f"<receipts-dir>/{sha}.attempt-<attempt>.log.gz",
                    "committed_receipt_json_after_adoption": f"{RECEIPT_DIR_REL}/{sha}.json",
                },
            }
        )
    return rows


def integration_line_observations(
    repo: Path, head: str, observations: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    rows = []
    for obs in observations:
        sha = obs["observed_commit"]
        if sha != head and is_ancestor(repo, head, sha):
            rows.append(
                {
                    **obs,
                    "relationship_to_merge_chain_head": "descendant",
                    "scope": (
                        "hosted evidence of the later recording/repair line; not validation of "
                        "any intermediate merge head"
                    ),
                }
            )
    return rows


def build_backfill(repo: Path, base: str, head: str, name: str) -> dict[str, Any]:
    base_sha = git_text(repo, "rev-parse", f"{base}^{{commit}}").strip()
    head_sha = git_text(repo, "rev-parse", f"{head}^{{commit}}").strip()
    rows = merge_rows(repo, base_sha, head_sha, name)
    observations = ci_observations(repo)
    state_counts: dict[str, int] = {}
    receipt_kinds: dict[str, int] = {}
    for row in rows:
        state = row["merge_validation"]["state"]
        kind = row["merge_validation"]["receipt"].get("kind", "absent")
        state_counts[state] = state_counts.get(state, 0) + 1
        receipt_kinds[kind] = receipt_kinds.get(kind, 0) + 1
    lane_run_count = sum(len(r["lane_hosted_observations_merged_by_ancestry"]) for r in rows)
    lane_not_green = sum(
        1
        for r in rows
        for obs in r["lane_hosted_observations_merged_by_ancestry"]
        if obs.get("conclusion") != "success"
    )
    structural_red = sum(
        1
        for r in rows
        if r["recursive_generated_follower"]["exact_green_validate_is_structurally_unavailable"]
    )
    doc = {
        "schema": SCHEMA,
        "what": (
            "A derived backfill record for the first-parent merge heads of one integration "
            "chain. It binds exact merge identities to the validation evidence committed for "
            "them, to hosted lane-run observations related by ancestry, and to static facts "
            "about recursive generated followers. Building it reruns no validation. A lane-tip "
            "run is never merge-head validation; a green final descendant never backfills a "
            "merge; a non-zero exact receipt is preserved as a failure rather than hidden."
        ),
        "name": name,
        "base": base_sha,
        "head": head_sha,
        "required_command": "make validate",
        "derivation": {
            "reads": [
                "git first-parent history and committed trees",
                f"{MERGE_VALIDATION_DIR_REL}/<name>.json",
                f"{CI_EVIDENCE_REL}/<commit>/run.json",
                "data/manifests/decision_scope.json and tests/test_decision_scope.py as committed at each merge",
            ],
            "does_not_read": [
                "local uncommitted validation receipts",
                "hosted-run job logs beyond the committed run.json identity fields",
                "lane validation claims as merge-head evidence",
            ],
            "reruns_validation": False,
        },
        "collection_design": {
            "exact_validate_receipt": {
                "command_template": "make validate-receipt SCRATCH=1 COMMIT=<merge-commit>",
                "implementation": "scripts/integration_gate.py record-validate --scratch --commit <merge-commit>",
                "writes_outside_tree": (
                    ".git/contabench/validate_receipts/<merge-commit>.json, "
                    "<merge-commit>.portable.json and create-only attempt-specific "
                    ".log/.log.gz files"
                ),
                "attempt_log_rule": (
                    "the exact validate attempt number is allocated in the progress document; "
                    "the runner opens that path create-only, and a pre-repair <merge-commit>.log "
                    "is historical evidence it never truncates"
                ),
                "ordering": "sequential, one validation process at a time",
                "failure_rule": (
                    "a non-zero receipt is exact evidence of failure and is never edited, "
                    "deleted or retried into the same file; an operational refusal before a "
                    "receipt exists is not validation evidence"
                ),
                "adoption_rule": (
                    "a descendant may copy ancestor receipts and exact portable companions with make integration-adopt-receipts; "
                    "a commit never carries a receipt of itself"
                ),
            },
            "segmented_supplement": {
                "command_template": "make segmented-validate COMMIT=<merge-commit>",
                "standing": (
                    "supplementary evidence only under D183; never a make validate receipt and "
                    "never accepted by the push gate"
                ),
            },
            "not_evidence": [
                "focused tests run near a merge",
                "a hosted run of the unmerged lane tip",
                "a green hosted or local run of a later integration head",
                "this derived record itself",
            ],
        },
        "rows": rows,
        "integration_line_observations_after_chain_head": integration_line_observations(
            repo, head_sha, observations
        ),
        "summary": {
            "merge_heads": len(rows),
            "merge_validation_states": state_counts,
            "receipt_kinds": receipt_kinds,
            "exact_receipts_committed": sum(
                1
                for r in rows
                if r["merge_validation"]["receipt"].get("kind") in ("green", "failed")
            ),
            "merge_heads_without_an_exact_committed_receipt": sum(
                1
                for r in rows
                if r["merge_validation"]["receipt"].get("kind") not in ("green", "failed")
            ),
            "lane_hosted_observations_merged_by_ancestry": lane_run_count,
            "lane_hosted_observations_not_green": lane_not_green,
            "rows_where_exact_green_validate_is_structurally_unavailable": structural_red,
            "strongly_bisectable_under_merge_validation": bool(rows)
            and all(r["merge_validation"]["state"] == "validated" for r in rows),
            "backfill_complete_as_exact_committed_receipts": bool(rows)
            and all(
                r["merge_validation"]["receipt"].get("kind") in ("green", "failed") for r in rows
            ),
        },
    }
    return doc


def markdown_block(doc: dict[str, Any]) -> str:
    s = doc["summary"]
    lines = [
        f"Record `{doc['name']}`: `{doc['base'][:7]}` to `{doc['head'][:7]}`.",
        "",
        f"- merge heads: {s['merge_heads']}",
        f"- exact committed validate receipts: {s['exact_receipts_committed']}",
        f"- merge heads without an exact committed receipt: {s['merge_heads_without_an_exact_committed_receipt']}",
        f"- lane hosted observations related by ancestry: {s['lane_hosted_observations_merged_by_ancestry']} ({s['lane_hosted_observations_not_green']} not green)",
        f"- rows where the recursive decision-scope follower makes exact green validation structurally unavailable: {s['rows_where_exact_green_validate_is_structurally_unavailable']}",
        f"- strongly bisectable under the merge-validation record: {'yes' if s['strongly_bisectable_under_merge_validation'] else 'no'}",
        f"- exact-receipt backfill complete in the committed tree: {'yes' if s['backfill_complete_as_exact_committed_receipts'] else 'no'}",
        "",
        "| merge | merge-validation state | receipt | lane observations not green | structural exact-green bar | backfill command |",
        "|---|---|---|---:|---|---|",
    ]
    for row in doc["rows"]:
        not_green = sum(
            1
            for obs in row["lane_hosted_observations_merged_by_ancestry"]
            if obs.get("conclusion") != "success"
        )
        receipt = row["merge_validation"]["receipt"]
        receipt_text = receipt.get("kind", "absent")
        if receipt.get("rc") is not None:
            receipt_text += f" rc {receipt['rc']}"
        structural = (
            "yes"
            if row["recursive_generated_follower"][
                "exact_green_validate_is_structurally_unavailable"
            ]
            else "no"
        )
        lines.append(
            f"| `{row['commit'][:7]}` | {row['merge_validation']['state']} | {receipt_text} | "
            f"{not_green} | {structural} | `make validate-receipt SCRATCH=1 COMMIT={row['commit']}` |"
        )
    after = doc["integration_line_observations_after_chain_head"]
    if after:
        lines += [
            "",
            "Hosted observations of the later integration recording/repair line, preserved as context and not as merge-head validation:",
            "",
            "| observed commit | run | conclusion | branch |",
            "|---|---|---|---|",
        ]
        for obs in after:
            lines.append(
                f"| `{obs['observed_commit'][:7]}` | {obs['run_id']} | {obs['conclusion']} | `{obs['head_branch']}` |"
            )
    return "\n".join(lines)


def replace_block(text: str, body: str) -> str:
    if BEGIN not in text or END not in text:
        raise RuntimeError(f"{DOC_REL}: generated block markers are absent")
    head, rest = text.split(BEGIN, 1)
    _, tail = rest.split(END, 1)
    return f"{head}{BEGIN}\n{body}\n{END}{tail}"


def document_text(repo: Path, docs: list[dict[str, Any]]) -> str:
    path = repo / DOC_REL
    text = path.read_text(encoding="utf-8")
    body = "\n\n".join(markdown_block(doc) for doc in docs)
    return replace_block(text, body)


def write_backfill(repo: Path, doc: dict[str, Any]) -> None:
    directory = repo / OUT_DIR_REL
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{doc['name']}.json").write_text(render_json(doc), encoding="utf-8")
    docs = load_backfills(repo)
    (repo / DOC_REL).write_text(document_text(repo, docs), encoding="utf-8")


def load_backfills(repo: Path) -> list[dict[str, Any]]:
    directory = repo / OUT_DIR_REL
    return (
        [json.loads(path.read_text(encoding="utf-8")) for path in sorted(directory.glob("*.json"))]
        if directory.is_dir()
        else []
    )


def backfill_problems(repo: Path) -> list[str]:
    problems: list[str] = []
    directory = repo / OUT_DIR_REL
    docs = []
    for path in sorted(directory.glob("*.json")) if directory.is_dir() else []:
        rel = f"{OUT_DIR_REL}/{path.name}"
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            problems.append(f"{rel}: not readable JSON")
            continue
        docs.append(doc)
        if doc.get("schema") != SCHEMA:
            problems.append(f"{rel}: schema is not {SCHEMA}")
            continue
        if doc.get("name") != path.stem:
            problems.append(f"{rel}: the record name is not the file name")
        try:
            want = build_backfill(repo, doc["base"], doc["head"], doc["name"])
        except (RuntimeError, KeyError, ValueError) as exc:
            problems.append(f"{rel}: cannot be rebuilt from the history it names: {exc}")
            continue
        if doc != want:
            problems.append(f"{rel}: not what git and the committed evidence give")
        if path.read_text(encoding="utf-8") != render_json(doc):
            problems.append(f"{rel}: not in the form the script writes")
    if not docs:
        problems.append(f"{OUT_DIR_REL}: no backfill record is committed")
    try:
        if (repo / DOC_REL).read_text(encoding="utf-8") != document_text(repo, docs):
            problems.append(f"{DOC_REL}: its generated block is not what the records give")
    except (OSError, RuntimeError) as exc:
        problems.append(f"{DOC_REL}: {exc}")
    return problems


def receipts_dir(repo: Path) -> Path:
    given = os.environ.get(RECEIPTS_ENV)
    if given:
        return Path(given)
    common = git_text(repo, "rev-parse", "--git-common-dir").strip()
    return (repo / common).resolve() / "contabench" / "validate_receipts"


def collect(
    repo: Path,
    name: str,
    commits: list[str] | None,
    limit: int | None,
    tools: dict[str, str | None],
) -> int:
    path = repo / OUT_DIR_REL / f"{name}.json"
    if not path.exists():
        raise RuntimeError(f"{path}: no backfill record; build it first")
    doc = json.loads(path.read_text(encoding="utf-8"))
    selected = []
    wanted = set(commits or [])
    for row in doc["rows"]:
        if wanted and row["commit"] not in wanted and row["commit"][:7] not in wanted:
            continue
        selected.append(row)
    if limit is not None:
        selected = selected[:limit]
    if not selected:
        raise RuntimeError("no merge head selected")
    out_dir = receipts_dir(repo)
    out_dir.mkdir(parents=True, exist_ok=True)
    lock = out_dir / "merge_validation_backfill.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise RuntimeError(
            f"{lock} exists; refuse concurrent collection. If a crashed collector left it, inspect and remove it by hand."
        ) from exc
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(f"pid={os.getpid()} started={now_utc()}\n")
    operational_failures = []
    try:
        for row in selected:
            sha = row["commit"]
            receipt_path = out_dir / f"{sha}.json"
            if receipt_path.exists():
                try:
                    existing = json.loads(receipt_path.read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    raise RuntimeError(
                        f"{receipt_path} exists but is not readable; it is preserved and nothing is overwritten"
                    ) from exc
                if (
                    existing.get("schema") != "contabench.validate_receipt.v1"
                    or existing.get("commit") != sha
                ):
                    raise RuntimeError(
                        f"{receipt_path} exists but is not a validate receipt of {sha}; it is preserved and nothing is overwritten"
                    )
                print(
                    f"{sha[:12]}: a local receipt file already exists; preserved, not overwritten"
                )
                continue
            cmd = [sys.executable, str(repo / "scripts/integration_gate.py")]
            for key in ("python", "pytest", "ruff"):
                if tools.get(key):
                    cmd += [f"--{key}", str(tools[key])]
            cmd += ["record-validate", "--scratch", "--commit", sha]
            print(f"{sha[:12]}: exact validate receipt collection starts (one process)")
            env = dict(os.environ)
            env[RECEIPTS_ENV] = str(out_dir)
            done = subprocess.run(cmd, cwd=repo, env=env, check=False)
            if done.returncode == 2 or not receipt_path.exists():
                operational_failures.append(sha)
                print(
                    f"{sha[:12]}: operational failure or refusal and no exact receipt exists; stopping",
                    file=sys.stderr,
                )
                break
            print(
                f"{sha[:12]}: collector command exited {done.returncode}; the receipt written is preserved"
            )
    finally:
        lock.unlink(missing_ok=True)
    if operational_failures:
        return 2
    return 0


def print_status(repo: Path, name: str) -> int:
    path = repo / OUT_DIR_REL / f"{name}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    out_dir = receipts_dir(repo)
    missing = []
    for row in doc["rows"]:
        sha = row["commit"]
        local = out_dir / f"{sha}.json"
        committed = repo / RECEIPT_DIR_REL / f"{sha}.json"
        state = row["merge_validation"]["state"]
        print(
            f"{sha[:12]}: {state}; local receipt {'present' if local.exists() else 'absent'}; "
            f"committed receipt {'present' if committed.exists() else 'absent'}"
        )
        if not local.exists() and not committed.exists():
            missing.append(sha)
    print(
        f"{len(missing)} of {len(doc['rows'])} merge heads have neither a local nor a committed exact receipt"
    )
    return 1 if missing else 0


def cmd_build(args: argparse.Namespace) -> int:
    doc = build_backfill(ROOT, args.base, args.head, args.name)
    if args.write:
        write_backfill(ROOT, doc)
        print(f"{OUT_DIR_REL}/{args.name}.json: written; no validation was run")
    else:
        print(render_json(doc), end="")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    problems = backfill_problems(ROOT)
    for problem in problems:
        print(problem)
    if not problems:
        print(
            "merge-validation backfill records are what git and the committed evidence give; nothing was rerun"
        )
    return 1 if problems else 0


def cmd_collect(args: argparse.Namespace) -> int:
    tools = {"python": args.python, "pytest": args.pytest, "ruff": args.ruff}
    try:
        return collect(ROOT, args.name, args.commit, args.limit, tools)
    except RuntimeError as exc:
        print(f"merge-validation-backfill collect: {exc}", file=sys.stderr)
        return 2


def cmd_status(args: argparse.Namespace) -> int:
    return print_status(ROOT, args.name)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("build", help="derive a backfill record; reruns no validation")
    p.add_argument("--base", required=True)
    p.add_argument("--head", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--write", action="store_true")
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("check", help="hold committed records to git and committed evidence")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser(
        "collect", help="sequentially run exact validate receipts for selected merge heads"
    )
    p.add_argument("--name", required=True)
    p.add_argument("--commit", action="append", default=[])
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--python", default=None)
    p.add_argument("--pytest", default=None)
    p.add_argument("--ruff", default=None)
    p.set_defaults(fn=cmd_collect)

    p = sub.add_parser("status", help="print local and committed receipt presence; runs nothing")
    p.add_argument("--name", required=True)
    p.set_defaults(fn=cmd_status)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
