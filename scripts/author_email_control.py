#!/usr/bin/env python3
"""The author e-mail of a commit: what the next commit would carry, and what history carries.

AGENTS.md rule 10 names one repo-local author e-mail. A fresh clone does not hold that setting,
so an integrator who commits in one silently uses the machine's identity. This script is the
control against that, in three parts.

1. `identity` reads what git would write now (`git var GIT_AUTHOR_IDENT`,
   `git var GIT_COMMITTER_IDENT`) and exits 2 when either e-mail is not the required one. It
   changes no setting.
2. `install-hooks` writes `pre-commit` and `pre-merge-commit` hooks that run `identity`, so
   `git commit` and a `git merge` that makes a commit are refused before the commit exists.
3. `check` reads every commit reachable from HEAD and exits 2 when one carries another author
   or committer e-mail and is not a row of `data/integration/author_email_exceptions.json`.
   That file is closed: a row must be an ancestor of (or be) its `closed_at` commit, so a commit
   made after it cannot be excused by adding a row. `make test` runs this check.

Exit codes: 0 held, 2 a named problem, 3 cannot decide (no git checkout, a shallow clone, or a
recorded commit that is not in the clone). 3 is never a pass.

Limits, stated once. A hook is local, is not cloned, and `--no-verify` goes past it; `git
cherry-pick`, `git rebase`, `git am` and a commit made on the hosting site run neither hook.
The history check is what holds those, after the fact: it cannot stop a push, it makes the
exit condition fail on the tree that descends from it. No commit is rewritten by this script.
The required e-mail is read from AGENTS.md, not typed here. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_REL = "scripts/author_email_control.py"
AGENTS_REL = "AGENTS.md"
LEDGER_REL = "data/integration/author_email_exceptions.json"
LEDGER_SCHEMA = "contabench.author_email_exceptions.v1"
RESULT_SCHEMA = "contabench.author_email_control.v1"
RULE = re.compile(r"Set the author email repo-locally \(`([^`\s]+@[^`\s]+)`\)")
IDENT = re.compile(r"^.*<([^<>]*)> \d+ [+-]\d{4}$")
SHA = re.compile(r"^[0-9a-f]{40}$")
HOOK_NAMES = ("pre-commit", "pre-merge-commit")
HOOK_MARK = "# contabench author e-mail control"
HOOK_TEXT = f"""#!/bin/sh
{HOOK_MARK}, written by `{SCRIPT_REL} install-hooks`.
# Refuses a commit whose author or committer e-mail is not the one AGENTS.md rule 10 names.
top="$(git rev-parse --show-toplevel)" || exit 1
if [ ! -f "$top/{SCRIPT_REL}" ]; then
    echo "author e-mail control: the tree checked out has no {SCRIPT_REL}; nothing is held" >&2
    exit 0
fi
exec python3 "$top/{SCRIPT_REL}" --repo "$top" identity
"""

HELD, PROBLEM, CANNOT_DECIDE = 0, 2, 3


class CannotDecide(RuntimeError):
    """The clone or the committed inputs do not let the control answer."""


def _git_env(env: dict[str, str] | None = None) -> dict[str, str]:
    # a hook is started with GIT_DIR and friends set; every call here names its repository
    base = dict(os.environ if env is None else env)
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX"):
        base.pop(name, None)
    return base


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, env=_git_env(env)
    )


def _git_out(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    done = _git(repo, *args, env=env)
    if done.returncode != 0:
        raise CannotDecide(f"git {' '.join(args)}: {done.stderr.strip() or done.returncode}")
    return done.stdout.strip()


def required_email(root: Path) -> str:
    path = root / AGENTS_REL
    if not path.is_file():
        raise CannotDecide(f"{AGENTS_REL} is absent")
    found = RULE.findall(path.read_text(encoding="utf-8"))
    if len(found) != 1:
        raise CannotDecide(
            f"{AGENTS_REL} names the repo-local author e-mail {len(found)} times, not once"
        )
    return found[0]


def load_ledger(root: Path) -> dict:
    path = root / LEDGER_REL
    if not path.is_file():
        raise CannotDecide(f"{LEDGER_REL} is absent")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CannotDecide(f"{LEDGER_REL} is not JSON: {exc}") from exc
    return doc


def ledger_shape_problems(doc: object) -> list[str]:
    if not isinstance(doc, dict):
        return ["the ledger is not an object"]
    problems = []
    if doc.get("schema") != LEDGER_SCHEMA:
        problems.append(f"the ledger schema is not {LEDGER_SCHEMA}")
    if not isinstance(doc.get("closed_at"), str) or not SHA.match(doc["closed_at"]):
        problems.append("closed_at is not a full commit id")
    classes = doc.get("classes")
    if not isinstance(classes, dict) or not all(
        isinstance(k, str) and isinstance(v, str) and v for k, v in classes.items()
    ):
        problems.append("classes is not a map of class name to its disclosure")
        classes = {}
    rows = doc.get("rows")
    if not isinstance(rows, list):
        return [*problems, "rows is not a list"]
    seen: set[str] = set()
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) != {
            "commit",
            "author_email",
            "committer_email",
            "class",
        }:
            problems.append(f"row {i} does not have exactly the four fields")
            continue
        if not all(isinstance(v, str) for v in row.values()) or not SHA.match(row["commit"]):
            problems.append(f"row {i} does not name a full commit id and three strings")
            continue
        if row["commit"] in seen:
            problems.append(f"{row['commit']} is recorded twice")
        seen.add(row["commit"])
        if row["class"] not in classes:
            problems.append(f"{row['commit']} is of class {row['class']!r}, which is not disclosed")
    return problems


def history_state(repo: Path) -> str | None:
    """None when history can be read whole, else why it cannot."""
    inside = _git(repo, "rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return "no_git_checkout"
    top = _git(repo, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != repo.resolve():
        # a copy of the tree placed inside another repository is not a checkout of this one
        return "no_git_checkout"
    if _git(repo, "rev-parse", "--verify", "-q", "HEAD^{commit}").returncode != 0:
        return "no_commit"
    if _git_out(repo, "rev-parse", "--is-shallow-repository") == "true":
        return "shallow_clone"
    return None


def heads_to_read(repo: Path, env: dict[str, str]) -> list[str]:
    """HEAD, except in a hosted pull_request run, where HEAD is the hosting site's own merge of
    the request and not a commit of the repository: there its parents are read instead."""
    head = _git_out(repo, "rev-parse", "HEAD")
    if env.get("GITHUB_EVENT_NAME") == "pull_request":
        parents = _git_out(repo, "rev-list", "--parents", "-n", "1", head).split()[1:]
        if len(parents) == 2:
            return parents
    return [head]


def commits(repo: Path, heads: list[str]) -> dict[str, tuple[str, str]]:
    out = _git_out(repo, "log", "--format=%H%x09%ae%x09%ce", *heads, "--")
    rows = {}
    for line in out.splitlines():
        sha, author, committer = line.split("\t")
        rows[sha] = (author, committer)
    return rows


def check(root: Path, env: dict[str, str] | None = None) -> tuple[int, dict]:
    env = dict(os.environ) if env is None else env
    result: dict = {"schema": RESULT_SCHEMA, "command": "check"}
    try:
        required = required_email(root)
        result["required_email"] = required
        ledger = load_ledger(root)
        problems = ledger_shape_problems(ledger)
        if problems:
            return PROBLEM, {**result, "state": "problems", "problems": problems}
        why = history_state(root)
        if why is not None:
            raise CannotDecide(why)
        heads = heads_to_read(root, env)
        history = commits(root, heads)
        closed_at = ledger["closed_at"]
        rows = {row["commit"]: row for row in ledger["rows"]}
        for sha in [closed_at, *rows]:
            if _git(root, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
                raise CannotDecide(f"recorded commit {sha} is not in this clone")
        for sha, row in rows.items():
            if _git(root, "merge-base", "--is-ancestor", sha, closed_at).returncode != 0:
                problems.append(
                    f"{sha} is recorded as an exception and is not an ancestor of closed_at "
                    f"{closed_at}: the ledger is closed and excuses no later commit"
                )
            actual = commits(root, [sha, "-n", "1"])[sha]
            if actual != (row["author_email"], row["committer_email"]):
                problems.append(f"{sha} is recorded with e-mails git does not give: {actual}")
            if actual == (required, required):
                problems.append(
                    f"{sha} carries the required e-mail and is recorded as an exception"
                )
        unrecorded = [
            sha
            for sha, emails in history.items()
            if emails != (required, required) and sha not in rows
        ]
        for sha in unrecorded:
            author, committer = history[sha]
            problems.append(
                f"{sha} carries author <{author}> committer <{committer}>, not <{required}>, "
                "and is not a recorded exception"
            )
        result.update(
            heads=heads,
            commits_read=len(history),
            closed_at=closed_at,
            recorded_exceptions=len(rows),
            recorded_exceptions_in_this_history=sum(1 for sha in rows if sha in history),
            unrecorded=unrecorded,
        )
    except CannotDecide as exc:
        return CANNOT_DECIDE, {**result, "state": "cannot_decide", "why": str(exc)}
    if problems:
        return PROBLEM, {**result, "state": "problems", "problems": problems}
    return HELD, {**result, "state": "held"}


def identity(root: Path, env: dict[str, str] | None = None) -> tuple[int, dict]:
    result: dict = {"schema": RESULT_SCHEMA, "command": "identity"}
    try:
        required = required_email(root)
        result["required_email"] = required
        problems = []
        for role, var in (("author", "GIT_AUTHOR_IDENT"), ("committer", "GIT_COMMITTER_IDENT")):
            done = _git(root, "var", var, env=env)
            match = IDENT.match(done.stdout.strip()) if done.returncode == 0 else None
            if match is None:
                problems.append(f"git gives no {role} identity: {done.stderr.strip()}")
                continue
            result[f"{role}_email"] = match.group(1)
            if match.group(1) != required:
                problems.append(
                    f"the next commit would carry {role} <{match.group(1)}>, not <{required}>"
                )
    except CannotDecide as exc:
        return CANNOT_DECIDE, {**result, "state": "cannot_decide", "why": str(exc)}
    if problems:
        remedy = (
            f"set it for this clone only: git config --local user.email {required} "
            "(or GIT_AUTHOR_EMAIL and GIT_COMMITTER_EMAIL for one command); "
            "this script changes no setting"
        )
        return PROBLEM, {**result, "state": "problems", "problems": problems, "remedy": remedy}
    return HELD, {**result, "state": "held"}


def hooks_dir(repo: Path) -> Path:
    path = Path(_git_out(repo, "rev-parse", "--git-path", "hooks"))
    return path if path.is_absolute() else repo / path


def hook_states(repo: Path) -> dict[str, str]:
    states = {}
    for name in HOOK_NAMES:
        path = hooks_dir(repo) / name
        if not path.exists():
            states[name] = "not_installed"
        elif path.read_text(encoding="utf-8", errors="replace") == HOOK_TEXT:
            states[name] = "installed" if os.access(path, os.X_OK) else "not_executable"
        elif HOOK_MARK in path.read_text(encoding="utf-8", errors="replace"):
            states[name] = "older_version"
        else:
            states[name] = "another_hook"
    return states


def install_hooks(repo: Path) -> tuple[int, dict]:
    result: dict = {"schema": RESULT_SCHEMA, "command": "install-hooks"}
    try:
        before = hook_states(repo)
        others = sorted(name for name, state in before.items() if state == "another_hook")
        if others:
            return PROBLEM, {
                **result,
                "state": "problems",
                "before": before,
                "problems": [
                    f"{hooks_dir(repo) / name} exists and is not this hook; it is left as it "
                    f"is. Call `python3 {SCRIPT_REL} identity` from it."
                    for name in others
                ],
            }
        hooks_dir(repo).mkdir(parents=True, exist_ok=True)
        for name in HOOK_NAMES:
            path = hooks_dir(repo) / name
            path.write_text(HOOK_TEXT, encoding="utf-8")
            path.chmod(0o755)
        return HELD, {**result, "state": "held", "before": before, "after": hook_states(repo)}
    except CannotDecide as exc:
        return CANNOT_DECIDE, {**result, "state": "cannot_decide", "why": str(exc)}


def hook_status(repo: Path) -> tuple[int, dict]:
    result: dict = {"schema": RESULT_SCHEMA, "command": "hook-status"}
    try:
        states = hook_states(repo)
    except CannotDecide as exc:
        return CANNOT_DECIDE, {**result, "state": "cannot_decide", "why": str(exc)}
    held = all(state == "installed" for state in states.values())
    return (HELD if held else PROBLEM), {
        **result,
        "state": "held" if held else "problems",
        "hooks": states,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", type=Path, default=ROOT)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("check").set_defaults(fn=check)
    sub.add_parser("identity").set_defaults(fn=identity)
    sub.add_parser("install-hooks").set_defaults(fn=install_hooks)
    sub.add_parser("hook-status").set_defaults(fn=hook_status)
    args = ap.parse_args(argv)
    code, result = args.fn(args.repo.resolve())
    stream = sys.stdout if code == HELD else sys.stderr
    print(json.dumps(result, indent=2), file=stream)
    if code != HELD:
        print(f"author e-mail control: exit {code}: {result['state']}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
