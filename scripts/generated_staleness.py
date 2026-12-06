#!/usr/bin/env python3
"""Which generated file is behind its inputs, at which commit, and which merge first made it so.

The wave-6 integration merged fifteen lanes; several merge commits carried generated files that
were no longer what their inputs give (DECISIONS.md D134 limit 1, wave-6 verifier finding N7).
Nothing gated a merge commit, so the commits are in history as they are. This script does not
rewrite them. It reads them, and it gives the next integration a check to run after each merge.

The map, `data/staleness/generated_file_map.json`, is written by hand. Each entry names the
files one generator writes (`outputs`), the Makefile target that says whether they are what the
tree gives (`check`), and the tracked files the check reads (`inputs`, patterns). Every tracked
file under the directories the map calls generated is an output of an entry or is listed under
`outputs_not_mapped` with a reason, and every Makefile target ending in `-check` is the check
of an entry or is listed under `checks_not_mapped` with a reason; `map-check` fails otherwise.

A commit is read in a scratch clone outside the tree, checked out at that commit, by running
the check target the Makefile *of that commit* defines. Exit 0 is `current`; any other exit is
`fails` and the last lines printed are kept: a check can fail for a reason that is not
staleness, and the record does not decide which. A check is not run again when nothing it reads
moved: the key of an entry at a commit is the recipe of its target and the blob ids of every
tracked file matching its inputs and outputs, and a commit with a key already run takes that
run's state (`inherited_from`). That is only sound if `inputs` names everything the check
reads, so every run is traced (a `sys.addaudithook` in each Python process the recipe starts)
and the tracked files it opened that no pattern covers are recorded as `undeclared_reads`.

    generated_staleness.py map-check                    the map against the tree and the Makefile
    generated_staleness.py audit [--commit C] [--since P] [--only ID ...]
                                                        run the checks on one commit; exit 2
                                                        when one fails. With --since, only the
                                                        entries whose key moved since P (after a
                                                        merge: its first parent)
    generated_staleness.py trace [--write]              every entry on HEAD, traced, and each
                                                        output altered in turn: the check has
                                                        to notice
    generated_staleness.py history --base A [--head B] [--write]
                                                        the first-parent chain from A to B
    generated_staleness.py history-check                is the committed history record of the
                                                        committed map; reruns nothing
    generated_staleness.py debt [--write]               the frozen missing-coverage scope;
                                                        disclosure only, never coverage
    generated_staleness.py debt-check                   that scope is exact and regenerated;
                                                        reruns nothing and does not weaken
                                                        history-check
    generated_staleness.py controls [--write]           planted cases on a scripted repository

No model call, no network, no `test_frozen` item: no entry of the map names a target that builds
the split, and `map-check` refuses one that does.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAP_REL = "data/staleness/generated_file_map.json"
TRACE_REL = "data/manifests/generated_file_trace.json"
HISTORY_REL = "data/manifests/generated_staleness_history.json"
CONTROLS_REL = "data/manifests/generated_staleness_controls.json"
DEBT_REL = "data/manifests/generated_staleness_debt.json"
DOC_REL = "docs/GENERATED_STALENESS.md"
BEGIN = "<!-- BEGIN GENERATED: generated_staleness {name} -->"
END = "<!-- END GENERATED: generated_staleness {name} -->"
# Targets a map entry may never name: they build or probe the held-out split, or need network.
FORBIDDEN_CHECKS = ("leak-probe", "diff-fuzz-live", "h4-signoff-anchor-check")
DEFAULT_TIMEOUT = 1800
TAIL_LINES = 6

HOOK = r'''
import os, sys
_out = os.environ.get("CB_STALENESS_TRACE_OUT")
_root = os.environ.get("CB_STALENESS_TRACE_ROOT")
if _out and _root:
    _seen = set()
    _fd = os.open(_out, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    _wr = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC

    def _rec(kind, path):
        try:
            if isinstance(path, int):
                return
            p = os.path.abspath(os.fsdecode(path))
            if p == _root:
                rel = "."
            elif p.startswith(_root + os.sep):
                rel = p[len(_root) + 1:]
            else:
                return
            if (kind, rel) in _seen:
                return
            _seen.add((kind, rel))
            os.write(_fd, (kind + "\t" + rel + "\n").encode("utf-8", "surrogateescape"))
        except Exception:
            pass

    def _hook(event, args):
        if event == "open":
            flags = args[2] if len(args) > 2 else 0
            mode = args[1] if len(args) > 1 else None
            write = (isinstance(flags, int) and flags & _wr) or (
                isinstance(mode, str) and any(c in mode for c in "wax+")
            )
            _rec("w" if write else "r", args[0])
        elif event in ("os.listdir", "os.scandir"):
            _rec("d", args[0] if args and args[0] is not None else ".")
        elif event == "subprocess.Popen":
            try:
                argv = args[1]
                if isinstance(argv, (list, tuple)) and argv and os.path.basename(
                    os.fsdecode(argv[0])
                ) == "git":
                    word = " ".join(os.fsdecode(a) for a in argv[1:3])
                    if ("g", word) not in _seen:
                        _seen.add(("g", word))
                        os.write(_fd, ("g\t" + word + "\n").encode())
            except Exception:
                pass

    sys.addaudithook(_hook)
'''


class MapError(Exception):
    pass


# ---------------------------------------------------------------- small helpers


def _git(repo: Path, *args: str, check: bool = True) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
    )
    if check and out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr.strip()}")
    return out.stdout


def matches(path: str, pattern: str) -> bool:
    """`dir/**` is everything under dir, `**` everything; otherwise fnmatch on the whole path
    (so `*` also crosses a slash)."""
    if pattern == "**":
        return True
    if pattern.endswith("/**"):
        return path.startswith(pattern[:-2])
    return fnmatch.fnmatchcase(path, pattern)


def covered(path: str, patterns: list[str]) -> bool:
    return any(matches(path, p) for p in patterns)


def tree_blobs(repo: Path, commit: str) -> dict[str, str]:
    out = _git(repo, "ls-tree", "-r", "-z", commit)
    blobs = {}
    for row in out.split("\0"):
        if not row:
            continue
        meta, path = row.split("\t", 1)
        blobs[path] = meta.split()[2]
    return blobs


def makefile_targets(text: str) -> dict[str, str]:
    """Target name to its rule (the line and its recipe lines), for every lower-case target."""
    targets: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        m = re.match(r"^([a-z0-9][a-z0-9-]*):(?!=)", line)
        if m:
            current = m.group(1)
            # the comment after `##` is prose and not part of what runs
            targets[current] = [line.split("##", 1)[0].rstrip()]
        elif line.startswith("\t") and current:
            targets[current].append(line)
        elif line.strip() == "" or line.startswith("#"):
            continue
        else:
            current = None
    return {name: "\n".join(lines) for name, lines in targets.items()}


def load_map(repo: Path, rel: str = MAP_REL, commit: str | None = None) -> dict:
    if commit is None:
        text = (repo / rel).read_text(encoding="utf-8")
    else:
        text = _git(repo, "show", f"{commit}:{rel}")
    return json.loads(text)


def map_sha(repo: Path, rel: str = MAP_REL) -> str:
    return hashlib.sha256((repo / rel).read_bytes()).hexdigest()


# ---------------------------------------------------------------- the map against the tree


def map_problems(repo: Path, gmap: dict, tracked: list[str], makefile: str) -> list[str]:
    problems: list[str] = []
    targets = makefile_targets(makefile)
    ids: set[str] = set()
    checks: dict[str, str] = {}
    claimed: dict[str, str] = {}
    for e in gmap.get("entries", []):
        ident = e.get("id", "<no id>")
        if ident in ids:
            problems.append(f"entry {ident}: id used twice")
        ids.add(ident)
        for field in ("id", "check", "outputs", "inputs"):
            if not e.get(field):
                problems.append(f"entry {ident}: no `{field}`")
        check = e.get("check", "")
        if check and check not in targets:
            problems.append(f"entry {ident}: `{check}` is not a target of the Makefile")
        if any(check == f or check.startswith(f + " ") for f in FORBIDDEN_CHECKS):
            problems.append(f"entry {ident}: `{check}` may not be run by this audit")
        rule = targets.get(check, "")
        if re.search(r"test_frozen|leak-probe\b(?!-check|-rehearsal)", rule.split("\n", 1)[-1]):
            problems.append(f"entry {ident}: the recipe of `{check}` names the held-out split")
        if check in checks:
            problems.append(f"entry {ident}: `{check}` is also the check of {checks[check]}")
        checks[check] = ident
        build = e.get("build")
        if build and build not in targets:
            problems.append(f"entry {ident}: build `{build}` is not a target of the Makefile")
        for out in e.get("outputs", []):
            if out not in tracked:
                problems.append(f"entry {ident}: output {out} is not a tracked file")
            if out in claimed:
                problems.append(f"entry {ident}: output {out} is also an output of {claimed[out]}")
            claimed[out] = ident
        for pat in e.get("inputs", []):
            if not any(matches(p, pat) for p in tracked):
                problems.append(f"entry {ident}: input pattern {pat} matches no tracked file")
    # every `-check` target is an entry's check or is set aside with a reason
    aside = {row["target"]: row.get("reason", "") for row in gmap.get("checks_not_mapped", [])}
    for name in sorted(targets):
        if not name.endswith("-check"):
            continue
        if name in checks and name in aside:
            problems.append(f"target {name}: an entry's check and also under checks_not_mapped")
        if name not in checks and name not in aside:
            problems.append(
                f"target {name}: a check target that is neither an entry's check nor under "
                "checks_not_mapped"
            )
    for name, reason in aside.items():
        if name not in targets:
            problems.append(f"checks_not_mapped: {name} is not a target of the Makefile")
        if len(reason.strip()) < 12:
            problems.append(f"checks_not_mapped: {name} carries no reason")
    # every tracked file under a generated directory is claimed or set aside with a reason
    unmapped = gmap.get("outputs_not_mapped", [])
    for row in unmapped:
        if len(row.get("reason", "").strip()) < 12:
            problems.append(f"outputs_not_mapped: {row.get('pattern')} carries no reason")
        if not any(matches(p, row.get("pattern", "")) for p in tracked):
            problems.append(f"outputs_not_mapped: {row.get('pattern')} matches no tracked file")
    aside_patterns = [row.get("pattern", "") for row in unmapped]
    for p in tracked:
        if not covered(p, gmap.get("generated_directories", [])):
            continue
        if p in claimed and covered(p, aside_patterns):
            problems.append(f"{p}: an entry's output and also under outputs_not_mapped")
        if p not in claimed and not covered(p, aside_patterns):
            problems.append(
                f"{p}: under a generated directory, the output of no entry and not under "
                "outputs_not_mapped"
            )
    return problems


# ---------------------------------------------------------------- reading one commit


class Scratch:
    """A clone outside the tree, checked out at one commit at a time, with the tracing wrapper."""

    def __init__(self, repo: Path, python: str) -> None:
        self.repo = repo
        self.base = Path(tempfile.mkdtemp(prefix="cb_staleness_")).resolve()
        self.tree = self.base / "tree"
        subprocess.run(
            ["git", "clone", "-q", "--shared", "--no-checkout", str(repo), str(self.tree)],
            check=True,
        )
        hook = self.base / "hook"
        hook.mkdir()
        (hook / "sitecustomize.py").write_text(HOOK, encoding="utf-8")
        self.python = self.base / "tracepy"
        self.python.write_text(
            "#!/bin/sh\n"
            f'PYTHONPATH="{hook}${{PYTHONPATH:+:$PYTHONPATH}}" exec "{python}" "$@"\n',
            encoding="utf-8",
        )
        self.python.chmod(0o755)
        self.at: str | None = None

    def checkout(self, commit: str) -> None:
        if self.at != commit:
            _git(self.tree, "checkout", "-q", "-f", "--detach", commit)
            _git(self.tree, "clean", "-q", "-fdx")
            self.at = commit

    def restore(self) -> None:
        _git(self.tree, "checkout", "-q", "-f", "--", ".")
        _git(self.tree, "clean", "-q", "-fdx")

    def run(self, target: str, timeout: int) -> dict:
        trace = self.base / "trace.tsv"
        trace.unlink(missing_ok=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CONTABENCH_", "OPENCODE_"))}
        env.update(
            CB_STALENESS_TRACE_OUT=str(trace),
            CB_STALENESS_TRACE_ROOT=str(self.tree),
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONHASHSEED="0",
            LC_ALL="C.UTF-8",
        )
        env.pop("PYTHONPATH", None)
        env.pop("MAKEFLAGS", None)
        started = time.monotonic()
        try:
            done = subprocess.run(
                ["make", "-s", "--no-print-directory", target, f"PYTHON={self.python}"],
                cwd=self.tree,
                env=env,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout,
                check=False,
            )
            rc, text = done.returncode, done.stdout + done.stderr
        except subprocess.TimeoutExpired as exc:
            rc = 124
            text = f"timed out after {timeout} s\n" + (
                exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else ""
            )
        seconds = time.monotonic() - started
        reads, writes, listed, git_calls = set(), set(), set(), set()
        if trace.exists():
            for line in trace.read_text(encoding="utf-8", errors="replace").splitlines():
                kind, _, rel = line.partition("\t")
                m = re.match(r"^(.*)/__pycache__/([^/]+?)\.[^./]+\.pyc$", rel)
                if m:
                    rel = f"{m.group(1)}/{m.group(2)}.py"
                {"r": reads, "w": writes, "d": listed, "g": git_calls}.get(kind, set()).add(rel)
        tail = [
            ln.replace(str(self.tree), "<scratch>").replace(str(self.base), "<scratch-base>")
            for ln in text.strip().splitlines()[-TAIL_LINES:]
        ]
        return {
            "rc": rc,
            "seconds": round(seconds, 1),
            "tail": tail,
            "reads": reads,
            "writes": writes,
            "listed": listed,
            "git_calls": git_calls,
        }

    def close(self) -> None:
        shutil.rmtree(self.base, ignore_errors=True)


def entry_key(entry: dict, blobs: dict[str, str], rule: str, commit: str) -> str:
    pats = list(entry["inputs"]) + list(entry["outputs"])
    rows = sorted((p, b) for p, b in blobs.items() if covered(p, pats))
    payload = {"rule": rule, "files": rows}
    if entry.get("reads_history"):
        payload["commit"] = commit
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class Auditor:
    """States of map entries at commits, running a check once per key."""

    def __init__(self, repo: Path, gmap: dict, python: str, timeout: int, log=None,
                 include_long: bool = False) -> None:
        self.repo, self.gmap, self.timeout = repo, gmap, timeout
        self.include_long = include_long
        self.python = python
        self.scratch: Scratch | None = None
        self.by_key: dict[tuple[str, str], dict] = {}
        self.cache: dict[tuple[str, str], dict] = {}
        self._blobs: dict[str, dict[str, str]] = {}
        self._rules: dict[str, dict[str, str]] = {}
        self.runs = 0
        self.log = log or (lambda msg: None)

    def blobs(self, commit: str) -> dict[str, str]:
        if commit not in self._blobs:
            self._blobs[commit] = tree_blobs(self.repo, commit)
        return self._blobs[commit]

    def rules(self, commit: str) -> dict[str, str]:
        if commit not in self._rules:
            text = _git(self.repo, "show", f"{commit}:Makefile", check=False)
            self._rules[commit] = makefile_targets(text)
        return self._rules[commit]

    def key(self, commit: str, entry: dict) -> str | None:
        rule = self.rules(commit).get(entry["check"])
        if rule is None:
            return None
        return entry_key(entry, self.blobs(commit), rule, commit)

    def state(self, commit: str, entry: dict, inherit: bool = True) -> dict:
        ident = entry["id"]
        if (commit, ident) in self.cache:
            return self.cache[(commit, ident)]
        blobs = self.blobs(commit)
        key = self.key(commit, entry)
        if key is None:
            res = {"state": "no_check_target"}
        elif not any(o in blobs for o in entry["outputs"]):
            res = {"state": "no_output"}
        elif entry.get("long") and not self.include_long:
            res = {"state": "not_run_long"}
        elif inherit and (ident, key) in self.by_key:
            first = self.by_key[(ident, key)]
            res = {"state": first["state"], "inherited_from": first["ran_at"]}
        else:
            if self.scratch is None:
                self.scratch = Scratch(self.repo, self.python)
            self.scratch.checkout(commit)
            self.log(f"  run {entry['check']} at {commit[:7]}")
            run = self.scratch.run(entry["check"], entry.get("timeout", self.timeout))
            self.scratch.restore()
            self.runs += 1
            pats = list(entry["inputs"]) + list(entry["outputs"])
            undeclared = sorted(p for p in run["reads"] if p in blobs and not covered(p, pats))
            res = {
                "state": "current" if run["rc"] == 0 else "fails",
                "ran_at": commit,
                "rc": run["rc"],
                "seconds": run["seconds"],
                "undeclared_reads": undeclared,
                "wrote_in_tree": sorted(p for p in run["writes"] if p in blobs),
                "git_calls": sorted(run["git_calls"]),
                "tracked_files_read": len([p for p in run["reads"] if p in blobs]),
            }
            if run["rc"] != 0:
                res["tail"] = run["tail"]
            self.by_key.setdefault((ident, key), res)
            self.log(f"    {res['state']} rc={run['rc']} {run['seconds']} s")
        self.cache[(commit, ident)] = res
        return res

    def moved(self, entry: dict, a: str, b: str) -> dict:
        """Tracked files of the entry whose blob differs between commits a and b."""
        ba, bb = self.blobs(a), self.blobs(b)
        ins = sorted(
            p
            for p in set(ba) | set(bb)
            if covered(p, entry["inputs"]) and p not in entry["outputs"] and ba.get(p) != bb.get(p)
        )
        outs = sorted(p for p in entry["outputs"] if ba.get(p) != bb.get(p))
        return {"inputs": ins, "outputs": outs}

    def close(self) -> None:
        if self.scratch is not None:
            self.scratch.close()
            self.scratch = None


def _short(items: list[str], n: int = 12) -> dict:
    return {"count": len(items), "first": items[:n]}


def _public(res: dict, short: dict[str, str] | None = None) -> dict:
    out = {k: v for k, v in res.items() if k not in ("seconds",)}
    for field in ("ran_at", "inherited_from"):
        if field in out:
            out[field] = out[field][:12]
    return out


# ---------------------------------------------------------------- history


def history(repo: Path, gmap: dict, base: str, head: str, python: str, timeout: int,
            only: list[str] | None = None, log=None, include_long: bool = False) -> dict:
    base_sha = _git(repo, "rev-parse", base).strip()
    head_sha = _git(repo, "rev-parse", head).strip()
    chain = [base_sha] + _git(
        repo, "rev-list", "--first-parent", "--reverse", f"{base_sha}..{head_sha}"
    ).split()
    if subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", base_sha, head_sha], check=False
    ).returncode:
        raise RuntimeError("base is not an ancestor of head")
    parents = {
        c: _git(repo, "rev-list", "--parents", "-n", "1", c).split()[1:] for c in chain
    }
    subject = {c: _git(repo, "log", "-1", "--format=%s", c).strip() for c in chain}
    entries = [e for e in gmap["entries"] if not only or e["id"] in only]
    aud = Auditor(repo, gmap, python, timeout, log, include_long)
    rows = []
    try:
        for i, c in enumerate(chain):
            if log:
                log(f"[{i + 1}/{len(chain)}] {c[:7]} {subject[c][:70]}")
            for e in entries:
                aud.state(c, e)
        for e in entries:
            states = [aud.state(c, e) for c in chain]
            events = []
            prev = None
            for c, st in zip(chain, states, strict=True):
                now = st["state"]
                if prev is None:
                    if now == "fails":
                        events.append({"kind": "fails_at_base", "commit": c})
                elif now != prev["state"] and now in ("fails", "current") and (
                    prev["state"] != "not_run_long"
                ):
                    was = prev["state"]
                    kind = (
                        "went_stale" if now == "fails" and was == "current"
                        else "repaired" if now == "current" and was == "fails"
                        else "arrived_failing" if now == "fails"
                        else "arrived_current"
                    )
                    ev = {"kind": kind, "commit": c, "merge": len(parents[c]) > 1,
                          "subject": subject[c]}
                    p1 = parents[c][0]
                    ev["moved_since_first_parent"] = aud.moved(e, p1, c)
                    if now == "fails":
                        ev["tail"] = (
                            st.get("tail")
                            or aud.by_key.get((e["id"], aud.key(c, e)), {}).get("tail", [])
                        )
                        if len(parents[c]) > 1:
                            p2 = parents[c][1]
                            lane = aud.state(p2, e)
                            ev["second_parent"] = {"commit": p2, **_public(lane)}
                            ev["second_parent"].pop("tail", None)
                            ev["moved_since_second_parent"] = aud.moved(e, p2, c)
                            if lane["state"] == "fails":
                                ev["how"] = "the_merged_lane_tip_already_fails"
                            elif lane["state"] == "current":
                                ev["how"] = "both_parents_current_the_merge_is_not"
                            else:
                                ev["how"] = "the_lane_has_no_such_file_or_check"
                            regenerated = bool(ev["moved_since_first_parent"]["outputs"]) and bool(
                                ev["moved_since_second_parent"]["outputs"]
                            )
                            ev["outputs_differ_from_both_parents"] = regenerated
                    events.append(ev)
                prev = st
            stale_commits = [c for c, st in zip(chain, states, strict=True) if st["state"] == "fails"]
            rows.append(
                {
                    "id": e["id"],
                    "check": e["check"],
                    "outputs": e["outputs"],
                    "state_at_base": states[0]["state"],
                    "state_at_head": states[-1]["state"],
                    "commits_failing": len(stale_commits),
                    "merge_commits_failing": len([c for c in stale_commits if len(parents[c]) > 1]),
                    "first_failing_commit": next(
                        (ev["commit"] for ev in events
                         if ev["kind"] in ("went_stale", "arrived_failing", "fails_at_base")), None),
                    "events": events,
                    "states": [
                        {"commit": c[:12], **_public(st)} for c, st in zip(chain, states, strict=True)
                    ],
                }
            )
        runs = aud.runs
    finally:
        aud.close()
    undeclared = sorted(
        {(r["id"], p) for r in rows for st in r["states"] for p in st.get("undeclared_reads", [])}
    )
    merges = [c for c in chain[1:] if len(parents[c]) > 1]
    per_commit = []
    for i, c in enumerate(chain):
        failing = [r["id"] for r in rows if r["states"][i]["state"] == "fails"]
        first_here = [
            r["id"] for r in rows
            for ev in r["events"]
            if ev["commit"] == c and ev["kind"] in ("went_stale", "arrived_failing")
        ]
        per_commit.append(
            {"commit": c, "merge": len(parents[c]) > 1, "subject": subject[c],
             "failing": failing, "first_failing_here": first_here}
        )
    return {
        "schema": "contabench.generated_staleness_history.v1",
        "what_this_is": (
            "The check target of each map entry, as the Makefile of each commit defines it, read "
            "on the first-parent chain from base to head in a scratch clone. `fails` is a "
            "nonzero exit, with the last lines printed; it is not decided here whether the "
            "cause is a stale file. One run per key, on one interpreter, on one machine; a state "
            "with `inherited_from` was not run at that commit."
        ),
        "base": base_sha,
        "head": head_sha,
        "map": {"path": MAP_REL, "sha256": map_sha(repo) if (repo / MAP_REL).exists() else None},
        "interpreter": subprocess.run(
            [python, "-c", "import platform;print(platform.python_version())"],
            capture_output=True, text=True, check=False).stdout.strip(),
        "commits": len(chain),
        "merge_commits": len(merges),
        "entries_read": len(rows),
        "entries_not_run_because_long": [
            r["id"] for r in rows if any(st["state"] == "not_run_long" for st in r["states"])],
        "long_checks_included": include_long,
        "check_runs": runs,
        "states_inherited": sum(
            1 for r in rows for st in r["states"] if "inherited_from" in st
        ),
        "merge_commits_with_a_failing_check": len(
            [row for row in per_commit if row["merge"] and row["failing"]]),
        "entries_failing_at_head": [r["id"] for r in rows if r["state_at_head"] == "fails"],
        "undeclared_reads": [{"id": i, "path": p} for i, p in undeclared],
        "per_commit": per_commit,
        "entries": rows,
    }


# ---------------------------------------------------------------- one commit


def audit_commit(repo: Path, gmap: dict, commit: str, since: str | None, python: str,
                 timeout: int, only: list[str] | None = None, log=None,
                 include_long: bool = False) -> dict:
    sha = _git(repo, "rev-parse", commit).strip()
    since_sha = _git(repo, "rev-parse", since).strip() if since else None
    aud = Auditor(repo, gmap, python, timeout, log, include_long)
    rows = []
    try:
        for e in gmap["entries"]:
            if only and e["id"] not in only:
                continue
            row = {"id": e["id"], "check": e["check"]}
            if since_sha and aud.key(sha, e) == aud.key(since_sha, e):
                row.update(state="not_run", reason="nothing the check reads moved since " + since_sha[:12])
            else:
                res = aud.state(sha, e)
                row.update(_public(res))
                if since_sha:
                    row["moved"] = aud.moved(e, since_sha, sha)
            rows.append(row)
    finally:
        aud.close()
    return {
        "commit": sha,
        "since": since_sha,
        "failing": [r["id"] for r in rows if r.get("state") == "fails"],
        "undeclared_reads": [
            {"id": r["id"], "path": p} for r in rows for p in r.get("undeclared_reads", [])
        ],
        "rows": rows,
    }


# ---------------------------------------------------------------- trace of HEAD with altered outputs


def trace(repo: Path, gmap: dict, commit: str, python: str, timeout: int,
          only: list[str] | None = None, log=None, include_long: bool = False) -> dict:
    sha = _git(repo, "rev-parse", commit).strip()
    aud = Auditor(repo, gmap, python, timeout, log, include_long)
    rows = []
    try:
        blobs = aud.blobs(sha)
        for e in gmap["entries"]:
            if only and e["id"] not in only:
                continue
            res = aud.state(sha, e)
            row = {"id": e["id"], "check": e["check"], **_public(res)}
            row.pop("ran_at", None)
            if res["state"] in ("current", "fails"):
                row["seconds_at_this_run"] = res["seconds"]
            controls = []
            if res["state"] == "current" and not e.get("no_output_control"):
                assert aud.scratch is not None
                for out in e["outputs"]:
                    if out not in blobs:
                        continue
                    path = aud.scratch.tree / out
                    data = path.read_bytes()
                    # one byte changed in place: a digit moves by one, any other byte becomes
                    # a space or an `x`. The length and the line structure stay.
                    pos = next((i for i, b in enumerate(data) if 48 <= b <= 57), len(data) // 2)
                    b = data[pos]
                    new = (48 + (b - 48 + 1) % 10) if 48 <= b <= 57 else (120 if b == 32 else 32)
                    path.write_bytes(data[:pos] + bytes([new]) + data[pos + 1:])
                    if log:
                        log(f"  altered {out}")
                    run = aud.scratch.run(e["check"], e.get("timeout", timeout))
                    aud.scratch.restore()
                    aud.runs += 1
                    controls.append({"output": out, "byte_altered_at": pos,
                                     "rc": run["rc"], "noticed": run["rc"] != 0})
            row["output_altered"] = controls
            rows.append(row)
        runs = aud.runs
    finally:
        aud.close()
    altered = [c for r in rows for c in r["output_altered"]]
    run_records = {e["id"] for e in gmap["entries"] if e.get("run_record")}
    return {
        "schema": "contabench.generated_file_trace.v1",
        "what_this_is": (
            "Each check of the map run once on one commit in a scratch clone with every Python "
            "process traced, then once more per output with one byte of that output changed. "
            "`undeclared_reads` are tracked files a check opened that no input pattern of its "
            "entry covers. `noticed: false` is an output the check does not hold; for an entry "
            "the map marks `run_record` (the file records a run the check cannot repeat, and "
            "the check compares the hashes it names) that is listed apart. One run, one "
            "interpreter; a file read by a process that is not Python is not seen."
        ),
        "commit": sha,
        "map": {"path": MAP_REL, "sha256": map_sha(repo) if (repo / MAP_REL).exists() else None},
        "entries": len(rows),
        "entries_not_run_because_long": [r["id"] for r in rows if r["state"] == "not_run_long"],
        "check_runs": runs,
        "entries_current": len([r for r in rows if r["state"] == "current"]),
        "entries_failing": [r["id"] for r in rows if r["state"] == "fails"],
        "entries_with_undeclared_reads": [r["id"] for r in rows if r.get("undeclared_reads")],
        "entries_that_wrote_in_the_tree": [r["id"] for r in rows if r.get("wrote_in_tree")],
        "outputs_altered": len(altered),
        "outputs_altered_and_noticed": len([c for c in altered if c["noticed"]]),
        "outputs_altered_and_not_noticed": [
            f"{r['id']}: {c['output']}" for r in rows for c in r["output_altered"]
            if not c["noticed"] and r["id"] not in run_records
        ],
        "run_record_outputs_altered_and_not_noticed": [
            f"{r['id']}: {c['output']}" for r in rows for c in r["output_altered"]
            if not c["noticed"] and r["id"] in run_records
        ],
        "rows": rows,
    }


# ---------------------------------------------------------------- planted cases on a scripted repository

TOY_MAKEFILE = """PYTHON ?= python3
sum-check:
\t$(PYTHON) gen.py --check
sum:
\t$(PYTHON) gen.py
other-check:
\t$(PYTHON) other.py --check
"""
TOY_GEN = """import sys, pathlib
total = sum(int(pathlib.Path(n).read_text()) for n in ("a.txt", "b.txt"))
out = pathlib.Path("out/sum.json")
text = '{"sum": %d}\\n' % total
if "--check" in sys.argv:
    sys.exit(0 if out.exists() and out.read_text() == text else 1)
out.write_text(text)
"""
TOY_MAP = {
    "generated_directories": ["out/**"],
    "entries": [
        {"id": "sum", "check": "sum-check", "build": "sum", "outputs": ["out/sum.json"],
         "inputs": ["gen.py", "a.txt", "b.txt"]}
    ],
    "checks_not_mapped": [{"target": "other-check", "reason": "a check of no generated file"}],
    "outputs_not_mapped": [],
}
_TOY_ENV = {
    "GIT_AUTHOR_NAME": "control", "GIT_AUTHOR_EMAIL": "control@example.invalid",
    "GIT_COMMITTER_NAME": "control", "GIT_COMMITTER_EMAIL": "control@example.invalid",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
}


class Toy:
    """A scripted repository: one generator summing two inputs, commits named by label."""

    def __init__(self, python: str) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="cb_staleness_toy_")).resolve()
        self.python = python
        self.label: dict[str, str] = {}
        self._g("init", "-q", "-b", "main")
        self.write("Makefile", TOY_MAKEFILE)
        self.write("gen.py", TOY_GEN)
        self.write("other.py", "import sys\nsys.exit(0)\n")
        self.write("a.txt", "1\n")
        self.write("b.txt", "1\n")
        self.write("notes.md", "nothing reads this\n")
        (self.dir / "out").mkdir()
        self.build()
        self.commit("base")

    def _g(self, *args: str) -> str:
        done = subprocess.run(["git", "-C", str(self.dir), *args], capture_output=True, text=True,
                              env={**os.environ, **_TOY_ENV}, check=False)
        if done.returncode != 0 and args[0] != "merge":
            raise RuntimeError(f"toy git {' '.join(args)}: {done.stderr}")
        return done.stdout

    def write(self, rel: str, text: str) -> None:
        (self.dir / rel).write_text(text, encoding="utf-8")

    def build(self) -> None:
        subprocess.run([self.python, "gen.py"], cwd=self.dir, check=True)

    def commit(self, label: str) -> str:
        self._g("add", "-A")
        self._g("commit", "-q", "--allow-empty", "-m", label)
        self.label[label] = self._g("rev-parse", "HEAD").strip()
        return self.label[label]

    def branch(self, name: str, at: str) -> None:
        self._g("checkout", "-q", "-B", name, self.label[at])

    def merge(self, name: str, label: str, rebuild: bool = False) -> str:
        self._g("merge", "-q", "--no-ff", "--no-commit", name)
        if rebuild:
            self.build()
        return self.commit(label)

    def name(self, sha: str | None) -> str | None:
        return next((k for k, v in self.label.items() if v == sha), sha)

    def close(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)


def _toy_history(toy: Toy, base: str, head: str, gmap: dict | None = None) -> dict:
    doc = history(toy.dir, gmap or TOY_MAP, toy.label[base], toy.label[head], toy.python, 120)
    row = doc["entries"][0]
    return {
        "states": [f"{toy.name(c['commit'])}={row['states'][i]['state']}"
                   for i, c in enumerate(doc["per_commit"])],
        "events": [
            {k: (toy.name(v) if k == "commit" else v) for k, v in ev.items()
             if k in ("kind", "commit", "merge", "how", "outputs_differ_from_both_parents")}
            for ev in row["events"]
        ],
        "first_failing_commit": toy.name(row["first_failing_commit"]),
        "undeclared_reads": doc["undeclared_reads"],
        "check_runs": doc["check_runs"],
        "states_inherited": doc["states_inherited"],
    }


def controls(python: str) -> dict:
    """Each scenario plants one thing in a fresh scripted repository and states what the audit
    has to say about it. `held` compares what it said with that."""
    out = []

    def scenario(name: str, what: str, expect: dict, got: dict) -> None:
        held = all(got.get(k) == v for k, v in expect.items())
        out.append({"name": name, "what": what, "expected": expect,
                    "observed": {k: got.get(k) for k in expect}, "held": held})

    # 1. two lanes, each current alone; the merge takes both inputs and neither lane's output is right
    toy = Toy(python)
    try:
        toy.branch("lane-a", "base"); toy.write("a.txt", "5\n"); toy.build(); toy.commit("lane-a")
        toy.branch("lane-b", "base"); toy.write("b.txt", "7\n"); toy.build(); toy.commit("lane-b")
        toy.branch("main", "base")
        toy.merge("lane-a", "merge-a")
        toy._g("merge", "-q", "--no-ff", "--no-commit", "-X", "ours", "lane-b")
        toy._g("checkout", "main", "--", "out/sum.json")
        toy.commit("merge-b")
        toy.build(); toy.commit("rebuild")
        got = _toy_history(toy, "base", "rebuild")
        scenario(
            "merge_of_two_current_lanes_is_stale",
            "lane A changes one input, lane B the other, each rebuilds; the second merge keeps "
            "the first lane's output; a later commit rebuilds",
            {"states": ["base=current", "merge-a=current", "merge-b=fails", "rebuild=current"],
             "first_failing_commit": "merge-b",
             "events": [
                 {"kind": "went_stale", "commit": "merge-b", "merge": True,
                  "how": "both_parents_current_the_merge_is_not",
                  "outputs_differ_from_both_parents": False},
                 {"kind": "repaired", "commit": "rebuild", "merge": False}]},
            got,
        )
        one = audit_commit(toy.dir, TOY_MAP, toy.label["merge-b"], toy.label["merge-a"], python, 120)
        scenario("audit_after_that_merge_refuses",
                 "the audit of the second merge against its first parent",
                 {"failing": ["sum"], "moved_inputs": ["b.txt"], "moved_outputs": []},
                 {"failing": one["failing"],
                  "moved_inputs": one["rows"][0].get("moved", {}).get("inputs"),
                  "moved_outputs": one["rows"][0].get("moved", {}).get("outputs")})
        two = audit_commit(toy.dir, TOY_MAP, toy.label["rebuild"], toy.label["merge-b"], python, 120)
        scenario("audit_after_the_rebuild_passes", "the audit of the rebuilding commit",
                 {"failing": [], "state": "current"},
                 {"failing": two["failing"], "state": two["rows"][0]["state"]})
    finally:
        toy.close()

    # 2. the same merges, with the output rebuilt inside the merge commit: nothing to report
    toy = Toy(python)
    try:
        toy.branch("lane-a", "base"); toy.write("a.txt", "5\n"); toy.build(); toy.commit("lane-a")
        toy.branch("lane-b", "base"); toy.write("b.txt", "7\n"); toy.build(); toy.commit("lane-b")
        toy.branch("main", "base")
        toy.merge("lane-a", "merge-a")
        toy._g("merge", "-q", "--no-ff", "--no-commit", "-X", "ours", "lane-b")
        toy.build(); toy.commit("merge-b")
        got = _toy_history(toy, "base", "merge-b")
        scenario("merge_that_rebuilds_is_not_reported",
                 "the same two lanes; the second merge commit carries the rebuilt output",
                 {"states": ["base=current", "merge-a=current", "merge-b=current"],
                  "first_failing_commit": None, "events": []}, got)
    finally:
        toy.close()

    # 3. a lane whose own tip is stale; the merge inherits it and is named, with the lane blamed
    toy = Toy(python)
    try:
        toy.branch("lane-a", "base"); toy.write("a.txt", "5\n"); toy.commit("lane-a")
        toy.branch("main", "base"); toy.merge("lane-a", "merge-a")
        got = _toy_history(toy, "base", "merge-a")
        scenario("merge_of_a_lane_already_stale_names_the_lane",
                 "a lane changes an input and does not rebuild; it is merged as it is",
                 {"first_failing_commit": "merge-a",
                  "events": [{"kind": "went_stale", "commit": "merge-a", "merge": True,
                              "how": "the_merged_lane_tip_already_fails",
                              "outputs_differ_from_both_parents": False}]}, got)
    finally:
        toy.close()

    # 4. an ordinary commit changes an input; a later merge is not the first failing commit
    toy = Toy(python)
    try:
        toy.branch("lane-n", "base"); toy.write("notes.md", "a lane that touches no input\n")
        toy.commit("lane-n")
        toy.branch("main", "base"); toy.write("b.txt", "9\n"); toy.commit("edit")
        toy.merge("lane-n", "merge-n")
        got = _toy_history(toy, "base", "merge-n")
        scenario("a_later_merge_is_not_blamed_for_an_earlier_commit",
                 "an ordinary commit changes an input without rebuilding; a merge of an "
                 "unrelated lane follows",
                 {"states": ["base=current", "edit=fails", "merge-n=fails"],
                  "first_failing_commit": "edit",
                  "events": [{"kind": "went_stale", "commit": "edit", "merge": False}],
                  "check_runs": 2, "states_inherited": 1}, got)
    finally:
        toy.close()

    # 5. a file nothing reads changes: no check is run again and nothing is reported
    toy = Toy(python)
    try:
        toy.write("notes.md", "changed\n"); toy.commit("notes")
        got = _toy_history(toy, "base", "notes")
        scenario("a_change_outside_the_inputs_runs_nothing",
                 "a commit changes a file no entry reads",
                 {"states": ["base=current", "notes=current"], "events": [],
                  "check_runs": 1, "states_inherited": 1}, got)
    finally:
        toy.close()

    # 6. the output edited by hand
    toy = Toy(python)
    try:
        toy.write("out/sum.json", '{"sum": 3}\n'); toy.commit("hand")
        got = _toy_history(toy, "base", "hand")
        scenario("an_output_edited_by_hand_fails",
                 "a commit changes the generated file and no input",
                 {"states": ["base=current", "hand=fails"], "first_failing_commit": "hand"}, got)
    finally:
        toy.close()

    # 7. a map that leaves an input out: the run names the file it read and the map did not
    toy = Toy(python)
    try:
        thin = json.loads(json.dumps(TOY_MAP))
        thin["entries"][0]["inputs"] = ["gen.py", "a.txt"]
        toy.write("b.txt", "9\n"); toy.commit("edit")
        got = _toy_history(toy, "base", "edit", thin)
        scenario("an_input_missing_from_the_map_is_named_and_shown_to_matter",
                 "the map omits b.txt; a commit changes b.txt without rebuilding. The state is "
                 "inherited and wrong, and the run at base names the read the map lacks",
                 {"states": ["base=current", "edit=current"],
                  "undeclared_reads": [{"id": "sum", "path": "b.txt"}]}, got)
    finally:
        toy.close()

    # 8. the map against the tree: each defect of the map is refused
    toy = Toy(python)
    try:
        tracked = toy._g("ls-files").split()
        mk = (toy.dir / "Makefile").read_text()

        def refused(change, needle: str) -> bool:
            m = json.loads(json.dumps(TOY_MAP))
            extra_tracked, extra_mk = change(m) or ([], "")
            found = map_problems(toy.dir, m, tracked + extra_tracked, mk + extra_mk)
            return any(needle in p for p in found)

        cases = {
            "a_new_check_target_on_no_list": refused(
                lambda m: ([], "new-check:\n\t$(PYTHON) gen.py --check\n"),
                "new-check: a check target that is neither"),
            "a_new_generated_file_on_no_list": refused(
                lambda m: (["out/new.json"], ""), "out/new.json: under a generated directory"),
            "an_output_that_is_not_tracked": refused(
                lambda m: m["entries"][0]["outputs"].append("out/gone.json"),
                "out/gone.json is not a tracked file"),
            "an_input_pattern_matching_nothing": refused(
                lambda m: m["entries"][0]["inputs"].append("c.txt"), "c.txt matches no tracked"),
            "a_check_that_is_not_a_target": refused(
                lambda m: m["entries"][0].update(check="sums-check"), "is not a target"),
            "a_check_set_aside_without_a_reason": refused(
                lambda m: m["checks_not_mapped"][0].update(reason=""), "carries no reason"),
            "a_check_that_builds_the_held_out_split": refused(
                lambda m: (m["entries"][0].update(check="leak-probe"),
                           ([], "leak-probe:\n\t$(PYTHON) gen.py\n"))[1],
                "may not be run by this audit"),
            "the_map_as_it_is": not map_problems(toy.dir, TOY_MAP, tracked, mk),
        }
        scenario("map_defects_are_refused",
                 "seven defects planted in the map or the tree, one at a time, and the map as "
                 "it is", {k: True for k in cases}, cases)
    finally:
        toy.close()

    return {
        "schema": "contabench.generated_staleness_controls.v1",
        "what_this_is": (
            "Planted cases on a scripted repository of one generator and two inputs, built "
            "under a temporary directory and read by the functions that read this repository. "
            "They show what the audit says of a case made to be stale, current or unmapped. "
            "They are not a reading of this repository's history."
        ),
        "scenarios": len(out),
        "held": len([s for s in out if s["held"]]),
        "all_held": all(s["held"] for s in out),
        "rows": out,
    }


# ---------------------------------------------------------------- rendering


def render_json(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=1) + "\n"


def history_block(doc: dict) -> str:
    lines = [
        f"Read on the first-parent chain `{doc['base'][:7]}` to `{doc['head'][:7]}`: "
        f"{doc['commits']} commits, {doc['merge_commits']} of them merges, "
        f"{doc['entries_read']} entries"
        + (f" ({len(doc['entries_not_run_because_long'])} of them marked long in the map and "
           "not run)" if doc["entries_not_run_because_long"] else "")
        + f", {doc['check_runs']} check runs, "
        f"{doc['states_inherited']} states taken from a run at another commit. "
        f"Merge commits on which at least one check fails: "
        f"{doc['merge_commits_with_a_failing_check']}.",
        "",
        "| commit | merge | checks failing | first failing here |",
        "|---|---|---|---|",
    ]
    for row in doc["per_commit"]:
        lines.append(
            f"| `{row['commit'][:7]}` | {'yes' if row['merge'] else 'no'} | "
            f"{len(row['failing'])} | {', '.join(row['first_failing_here']) or '-'} |"
        )
    lines += ["", "| entry | first failing commit | merge | how | repaired at | at head |",
              "|---|---|---|---|---|---|"]
    for r in doc["entries"]:
        first = next((ev for ev in r["events"]
                      if ev["kind"] in ("went_stale", "arrived_failing", "fails_at_base")), None)
        if first is None:
            continue
        fixed = next((ev for ev in r["events"] if ev["kind"] == "repaired"), None)
        lines.append(
            f"| `{r['id']}` | `{first['commit'][:7]}` | "
            f"{'yes' if first.get('merge') else 'no'} | "
            f"{first.get('how', first['kind']).replace('_', ' ')} | "
            f"{('`' + fixed['commit'][:7] + '`') if fixed else '-'} | {r['state_at_head']} |"
        )
    never = [r["id"] for r in doc["entries"] if not r["events"] and r["state_at_base"] != "fails"]
    lines += ["", f"Entries with no failing commit on the chain: {len(never)}."]
    if doc["undeclared_reads"]:
        lines += ["", "Tracked files a run opened that its entry does not name: "
                  + ", ".join(f"`{u['id']}`: `{u['path']}`" for u in doc["undeclared_reads"]) + "."]
    else:
        lines += ["", "No run opened a tracked file its entry does not name."]
    return "\n".join(lines) + "\n"


def debt_block(doc: dict) -> str:
    boundary = doc.get("coverage_boundary", {})
    fixed = boundary.get("fixed_interval") or {}
    lines = [
        f"The frozen missing-coverage scope holds {len(doc.get('entries', []))} entries. "
        "The strict record check still fails: the rows below bound the repair workload and "
        "are not history, trace, current, failing or repaired evidence.",
    ]
    if fixed:
        lines += [
            "",
            f"On the immutable first-parent interval `{fixed['start'][:7]}` to "
            f"`{fixed['end'][:7]}`: {fixed['commits']} commits, "
            f"{fixed['entry_commit_rows']} entry/commit rows, "
            f"{fixed['complete_entry_commit_rows']} with entry, target and every output "
            f"present, and {fixed['distinct_key_check_executions']} distinct entry keys "
            "under the audit's inheritance key. Of those distinct keys, "
            f"{fixed['long_entry_distinct_key_check_executions']} belong to entries marked "
            f"long and {fixed['non_long_distinct_key_check_executions']} do not. At the "
            f"fixed interval end {fixed['output_files_present_at_fixed_interval_end']} "
            f"scoped output files are present, so one-output-at-a-time trace controls are "
            f"at most {fixed['output_alteration_controls_at_most']} alteration runs under "
            "the existing trace discipline.",
            "",
            "| entry | complete rows | runnable rows | key executions | long | outputs at end |",
            "|---|---:|---:|---:|---|---:|",
        ]
        by_id = {row["id"]: row for row in boundary.get("entries", [])}
        for row in doc.get("entries", []):
            ident = row["id"]
            fixed_row = by_id.get(ident, {}).get("fixed_interval") or {}
            lines.append(
                f"| `{ident}` | {fixed_row.get('complete_commits')} | "
                f"{fixed_row.get('audit_runnable_commits')} | "
                f"{fixed_row.get('check_executions_under_key_inheritance')} | "
                f"{'yes' if fixed_row.get('long') else 'no'} | "
                f"{fixed_row.get('output_files_present_at_fixed_interval_end')} |"
            )
        lines += [
            "",
            "A distinct key is not a passed check. It is the unit that the audit would have "
            "to execute once before inheritance; no execution happened for this boundary.",
        ]
    else:
        lines += ["", "No fixed-interval workload bound is present in the debt artifact."]
    return "\n".join(lines) + "\n"


def trace_block(doc: dict) -> str:
    lines = [
        f"Read on `{doc['commit'][:7]}`: {doc['entries']} entries"
        + (f", {len(doc['entries_not_run_because_long'])} marked long and not run"
           if doc["entries_not_run_because_long"] else "")
        + f", {doc['entries_current']} "
        f"current, {len(doc['entries_failing'])} failing"
        + (f" ({', '.join('`' + i + '`' for i in doc['entries_failing'])})"
           if doc["entries_failing"] else "")
        + f". Outputs altered by one byte: {doc['outputs_altered']}; noticed by the check: "
        f"{doc['outputs_altered_and_noticed']}.",
    ]
    if doc["outputs_altered_and_not_noticed"]:
        lines += ["", "Not noticed:"] + [f"- `{x}`" for x in doc["outputs_altered_and_not_noticed"]]
    if doc.get("run_record_outputs_altered_and_not_noticed"):
        lines += ["", "Not noticed, in a record of a run the check cannot repeat:"] + [
            f"- `{x}`" for x in doc["run_record_outputs_altered_and_not_noticed"]]
    if doc["entries_with_undeclared_reads"]:
        lines += ["", "Entries whose check opened a tracked file the map does not name: "
                  + ", ".join(f"`{i}`" for i in doc["entries_with_undeclared_reads"]) + "."]
    else:
        lines += ["", "No check opened a tracked file its entry does not name."]
    return "\n".join(lines) + "\n"


def replace_block(text: str, name: str, body: str) -> str:
    b, e = BEGIN.format(name=name), END.format(name=name)
    if b not in text or e not in text:
        raise RuntimeError(f"{DOC_REL} has no block {name}")
    head, rest = text.split(b, 1)
    _, tail = rest.split(e, 1)
    return f"{head}{b}\n{body}{e}{tail}"


def doc_with_blocks(repo: Path) -> str:
    text = (repo / DOC_REL).read_text(encoding="utf-8")
    for name, rel, fn in (
        ("history", HISTORY_REL, history_block),
        ("trace", TRACE_REL, trace_block),
        ("debt", DEBT_REL, debt_block),
    ):
        path = repo / rel
        body = fn(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else (
            f"No record: `{rel}` is not in the tree.\n")
        text = replace_block(text, name, body)
    return text


# ---------------------------------------------------------------- commands


def _tracked(repo: Path) -> list[str]:
    return [p for p in _git(repo, "ls-files", "-z").split("\0") if p]


def cmd_map_check(args) -> int:
    gmap = load_map(ROOT)
    problems = map_problems(ROOT, gmap, _tracked(ROOT), (ROOT / "Makefile").read_text("utf-8"))
    for p in problems:
        print(p)
    if not problems:
        print(f"{MAP_REL}: {len(gmap['entries'])} entries, "
              f"{sum(len(e['outputs']) for e in gmap['entries'])} outputs, "
              f"{len(gmap.get('checks_not_mapped', []))} check targets and "
              f"{len(gmap.get('outputs_not_mapped', []))} output patterns set aside with a reason")
    return 1 if problems else 0


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def cmd_audit(args) -> int:
    gmap = load_map(ROOT)
    doc = audit_commit(ROOT, gmap, args.commit, args.since, args.python, args.timeout,
                       args.only, _log, args.long)
    if args.json:
        print(render_json(doc), end="")
    else:
        for r in doc["rows"]:
            line = f"{r['state']:<16} {r['id']}"
            if r.get("inherited_from"):
                line += f" (as at {r['inherited_from'][:7]})"
            print(line)
            for t in r.get("tail", []):
                print(f"      | {t}")
            if r.get("state") == "fails" and r.get("moved"):
                print(f"      inputs moved: {r['moved']['inputs'][:8]}")
        for u in doc["undeclared_reads"]:
            print(f"undeclared read: {u['id']}: {u['path']}")
        print(f"{doc['commit'][:12]}: {len(doc['failing'])} failing of {len(doc['rows'])}")
    return 2 if doc["failing"] else 0


def cmd_trace(args) -> int:
    gmap = load_map(ROOT)
    doc = trace(ROOT, gmap, args.commit, args.python, args.timeout, args.only, _log, args.long)
    if args.write:
        (ROOT / TRACE_REL).write_text(render_json(doc), encoding="utf-8")
        (ROOT / DOC_REL).write_text(doc_with_blocks(ROOT), encoding="utf-8")
        print(f"wrote {TRACE_REL} and its block of {DOC_REL}")
    else:
        print(render_json(doc), end="")
    bad = doc["outputs_altered_and_not_noticed"] or doc["entries_with_undeclared_reads"]
    return 2 if bad else 0


def cmd_history(args) -> int:
    gmap = load_map(ROOT)
    doc = history(ROOT, gmap, args.base, args.head, args.python, args.timeout, args.only, _log,
                  args.long)
    if args.write:
        (ROOT / HISTORY_REL).write_text(render_json(doc), encoding="utf-8")
        (ROOT / DOC_REL).write_text(doc_with_blocks(ROOT), encoding="utf-8")
        print(f"wrote {HISTORY_REL} and its block of {DOC_REL}")
    else:
        print(render_json(doc), end="")
    return 0


def record_consistency_problems(repo: Path) -> list[str]:
    """What the committed records say against themselves and the document; reads no map."""
    problems = []
    if (repo / DOC_REL).read_text("utf-8") != doc_with_blocks(repo):
        problems.append(f"{DOC_REL}: its generated blocks are not what the records give")
    path = repo / HISTORY_REL
    if path.exists():
        doc = json.loads(path.read_text(encoding="utf-8"))
        for r in doc["entries"]:
            if len(r["states"]) != doc["commits"]:
                problems.append(f"{HISTORY_REL}: {r['id']} has a state for not every commit")
            fails = len([s for s in r["states"] if s["state"] == "fails"])
            if fails != r["commits_failing"]:
                problems.append(f"{HISTORY_REL}: {r['id']} counts {r['commits_failing']} failing "
                                f"commits and lists {fails}")
    return problems


def record_problems(repo: Path) -> list[str]:
    """The same, and whether each record was read with the map as it is now. A record read with
    an earlier map is not wrong; it says nothing of the entries added since."""
    problems = record_consistency_problems(repo)
    gmap = load_map(repo)
    sha = map_sha(repo)
    ids = [e["id"] for e in gmap["entries"]]
    for rel, field in ((HISTORY_REL, "entries"), (TRACE_REL, "rows")):
        path = repo / rel
        if not path.exists():
            problems.append(f"{rel}: not in the tree")
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc["map"]["sha256"] != sha:
            have = {r["id"] for r in doc[field]}
            missing = [i for i in ids if i not in have]
            problems.append(
                f"{rel}: read with another map than {MAP_REL} as it is; entries of the map it "
                f"does not hold: {', '.join(missing) or 'none'}"
            )
    return problems


# ---------------------------------------------------------------- bounded debt left by records read with an older map


def debt_scope_entries(gmap: dict) -> list[str]:
    """The entries the hand-written map explicitly sets aside as missing record coverage."""
    scope = gmap.get("record_debt_scope") or {}
    entries = scope.get("entries") or []
    return list(entries)


def record_coverage(repo: Path, gmap: dict) -> dict[str, dict]:
    """Which entries of the current map each committed record does not hold.

    This is a coverage question only. It runs no check and infers no current or failing state.
    """
    ids = [e["id"] for e in gmap["entries"]]
    scoped = debt_scope_entries(gmap)
    rows = {}
    for rel, field, kind in (
        (HISTORY_REL, "entries", "history"),
        (TRACE_REL, "rows", "trace"),
    ):
        path = repo / rel
        row = {"path": rel, "kind": kind, "exists": path.exists()}
        if path.exists():
            doc = json.loads(path.read_text(encoding="utf-8"))
            have = {r["id"] for r in doc[field]}
            row.update(
                map_sha256=doc.get("map", {}).get("sha256"),
                entries_read=len(doc[field]),
                missing_entries=[i for i in ids if i not in have],
                missing_scoped_entries=[i for i in scoped if i not in have],
            )
            if kind == "history":
                row["base"] = doc.get("base")
                row["head"] = doc.get("head")
            else:
                row["commit"] = doc.get("commit")
        rows[rel] = row
    return rows


def _show_at_commit(repo: Path, commit: str, path: str) -> str | None:
    done = subprocess.run(
        ["git", "-C", str(repo), "show", f"{commit}:{path}"],
        capture_output=True, text=True, check=False,
    )
    return done.stdout if done.returncode == 0 else None


def _files_at_commit(repo: Path, commit: str) -> set[str]:
    return set(_git(repo, "ls-tree", "-r", "--name-only", commit).splitlines())


def fixed_interval_measurement(
    gmap: dict,
    start: str,
    end: str,
    commit_rows: list[dict],
    scoped: list[str],
    by_id: dict[str, dict],
) -> tuple[dict, dict[str, dict]]:
    """Git-only workload bounds of the missing coverage on one immutable interval.

    `commit_rows` is the inclusive first-parent chain from `start` to `end`, with each row's
    blob ids, Makefile rules and map text already read. The key is exactly the audit's key:
    the check recipe and the blob ids matching the entry's input and output patterns. No check
    is executed here, so a distinct key count is a cost of the audit discipline, never a state.
    """
    spec = gmap.get("record_debt_fixed_interval") or {}
    per: dict[str, dict] = {}
    complete_total = 0
    key_execution_total = 0
    long_key_execution_total = 0
    outputs_present_at_end = 0
    end_blobs = commit_rows[-1]["blobs"] if commit_rows else {}
    for ident in scoped:
        entry = by_id[ident]
        complete_keys: set[str] = set()
        runnable_keys: set[str] = set()
        complete_commits: list[str] = []
        runnable_commits: list[str] = []
        map_present = target_present = outputs_present = 0
        for row in commit_rows:
            in_map = f'"id": "{ident}"' in row["map_text"]
            rule = row["rules"].get(entry["check"])
            all_outputs = all(out in row["blobs"] for out in entry["outputs"])
            any_output = any(out in row["blobs"] for out in entry["outputs"])
            map_present += in_map
            target_present += rule is not None
            outputs_present += all_outputs
            if in_map and rule is not None and all_outputs:
                complete_commits.append(row["commit"])
                complete_keys.add(entry_key(entry, row["blobs"], rule, row["commit"]))
            # Auditor.state applies the current map retrospectively and refuses a run only
            # when no output at all is present. Partially present output sets are therefore
            # runnable failing states, not coverage gaps the audit would skip.
            if rule is not None and any_output:
                runnable_commits.append(row["commit"])
                runnable_keys.add(entry_key(entry, row["blobs"], rule, row["commit"]))
        executions = len(runnable_keys)
        runnable = len(runnable_commits)
        complete = len(complete_commits)
        complete_total += complete
        key_execution_total += executions
        if entry.get("long"):
            long_key_execution_total += executions
        present_at_end = len([out for out in entry["outputs"] if out in end_blobs])
        outputs_present_at_end += present_at_end
        per[ident] = {
            "complete_commits": complete,
            "incomplete_commits": len(commit_rows) - complete,
            "map_entry_present_commits": map_present,
            "check_target_present_commits": target_present,
            "all_outputs_present_commits": outputs_present,
            "first_complete_commit_in_interval": complete_commits[0] if complete_commits else None,
            "last_complete_commit_in_interval": complete_commits[-1] if complete_commits else None,
            "complete_at_fixed_interval_end": bool(
                complete_commits and complete_commits[-1] == end
            ),
            "audit_runnable_commits": runnable,
            "distinct_entry_keys_on_complete_commits": len(complete_keys),
            "distinct_entry_keys_on_audit_runnable_commits": executions,
            "check_executions_under_key_inheritance": executions,
            "audit_runnable_states_key_inheritance_would_not_rerun": runnable - executions,
            "long": bool(entry.get("long")),
            "reads_history": bool(entry.get("reads_history")),
            "output_files": len(entry["outputs"]),
            "output_files_present_at_fixed_interval_end": present_at_end,
            "not_evidence": (
                "these counts are presence and key facts only; no check was run, no output "
                "was altered, and no current, failing or repaired state is inferred"
            ),
        }
    rows_total = len(commit_rows) * len(scoped)
    output_files = sum(len(by_id[ident]["outputs"]) for ident in scoped)
    summary = {
        "schema": "contabench.generated_record_debt_fixed_interval.v1",
        "what_this_is": (
            "A git-only measurement of how much unaudited entry/commit and distinct-key work "
            "the frozen missing coverage represented on one immutable first-parent interval. "
            "Strictly complete rows need the map entry, target and every output; audit-runnable "
            "rows follow the audit itself, which applies the current map retrospectively and "
            "runs when a target and at least one output are present. Keys are computed exactly "
            "as the audit computes them on the audit-runnable rows. These are workload bounds "
            "of a supplementary repair under that discipline, never coverage: no check is "
            "executed and no output is altered."
        ),
        "start": start,
        "end": end,
        "end_configured_in": MAP_REL,
        "end_basis": spec.get("basis"),
        "commits": len(commit_rows),
        "scoped_entries": len(scoped),
        "entry_commit_rows": rows_total,
        "complete_entry_commit_rows": complete_total,
        "incomplete_entry_commit_rows": rows_total - complete_total,
        "audit_runnable_entry_commit_rows": sum(
            per[ident]["audit_runnable_commits"] for ident in scoped
        ),
        "distinct_key_check_executions": key_execution_total,
        "long_entry_distinct_key_check_executions": long_key_execution_total,
        "non_long_distinct_key_check_executions": key_execution_total - long_key_execution_total,
        "output_files_across_scoped_entries": output_files,
        "output_files_present_at_fixed_interval_end": outputs_present_at_end,
        "output_alteration_controls_at_most": outputs_present_at_end,
        "bounds_not_coverage": True,
    }
    return summary, per


def coverage_boundary(repo: Path, scoped: list[str], by_id: dict[str, dict]) -> dict:
    """Where the missing coverage begins, commit by commit, without running a check.

    The old records end at a commit before the scoped entries entered the first-parent
    history.  This boundary says which later commits actually carried the check target and
    every output of each entry.  It deliberately does not say whether the entry was current
    there: answering that is the later history/trace repair, not this disclosure.
    """
    if not (repo / ".git").exists():
        committed = repo / DEBT_REL
        if committed.exists():
            try:
                return json.loads(committed.read_text(encoding="utf-8"))["coverage_boundary"]
            except (KeyError, json.JSONDecodeError):
                pass
        return {
            "state": "not_computed_no_git_metadata",
            "entries": [
                {"id": ident, "coverage": "none_no_check_run"} for ident in scoped
            ],
        }
    head = _git(repo, "rev-parse", "HEAD").strip()
    hist_path, trace_path = repo / HISTORY_REL, repo / TRACE_REL
    hist = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.exists() else {}
    traced = json.loads(trace_path.read_text(encoding="utf-8")) if trace_path.exists() else {}
    endpoints = sorted({x for x in (hist.get("head"), traced.get("commit")) if x})
    if len(endpoints) != 1:
        return {
            "state": "not_computed",
            "reason": "the history head and trace commit are absent or differ",
            "history_head": hist.get("head"),
            "trace_commit": traced.get("commit"),
        }
    start = endpoints[0]
    chain = [start] + _git(repo, "rev-list", "--first-parent", "--reverse", f"{start}..{head}").split()
    gmap = load_map(repo)
    fixed_spec = gmap.get("record_debt_fixed_interval") or {}
    configured_end = fixed_spec.get("end")
    if not isinstance(configured_end, str) or not re.fullmatch(r"[0-9a-f]{40}", configured_end):
        raise MapError(f"{MAP_REL}: record_debt_fixed_interval.end is not a full commit id")
    fixed_end = _git(repo, "rev-parse", configured_end).strip()
    if fixed_end not in chain:
        raise MapError(
            f"{MAP_REL}: record_debt_fixed_interval.end is not on the first-parent chain "
            "after the record endpoint"
        )
    commit_rows = []
    for commit in chain:
        makefile = _show_at_commit(repo, commit, "Makefile") or ""
        commit_rows.append({
            "commit": commit,
            "blobs": tree_blobs(repo, commit),
            "makefile": makefile,
            "rules": makefile_targets(makefile),
            "map_text": _show_at_commit(repo, commit, MAP_REL) or "",
        })
    fixed_rows = commit_rows[: chain.index(fixed_end) + 1]
    fixed_interval, per_fixed_interval = fixed_interval_measurement(
        gmap, start, fixed_end, fixed_rows, scoped, by_id
    )
    rows = []
    for ident in scoped:
        entry = by_id[ident]
        present = []
        map_present = []
        target_present = []
        for row in commit_rows:
            commit = row["commit"]
            in_map = f'"id": "{ident}"' in row["map_text"]
            has_target = entry["check"] in row["rules"]
            has_outputs = all(out in row["blobs"] for out in entry["outputs"])
            if in_map:
                map_present.append(commit)
            if has_target:
                target_present.append(commit)
            if in_map and has_target and has_outputs:
                present.append(commit)
        first = present[0] if present else None
        after_endpoint = False
        if first:
            after_endpoint = subprocess.run(
                ["git", "-C", str(repo), "merge-base", "--is-ancestor", start, first],
                check=False,
            ).returncode == 0 and first != start
        rows.append({
            "id": ident,
            "coverage": "none_no_check_run",
            "first_commit_with_entry_target_and_outputs": first,
            "first_complete_appearance_is_after_the_record_endpoint": after_endpoint,
            "map_entry_first_seen_on_first_parent": map_present[0] if map_present else None,
            "check_target_first_seen_on_first_parent": target_present[0] if target_present else None,
            "fixed_interval": per_fixed_interval[ident],
            "absent_from_original_records_because": (
                "the original record endpoint is before this entry's first complete appearance "
                "on the first-parent chain" if after_endpoint else
                "no complete first appearance after the record endpoint was found"
            ),
            "not_evidence": (
                "presence of files and a target is not a current/failing/repaired state; "
                "no check was run and no output was altered for this boundary"
            ),
        })
    return {
        "state": "computed_without_running_checks",
        "history_head": hist.get("head"),
        "trace_commit": traced.get("commit"),
        "fixed_interval": fixed_interval,
        "fixed_point_note": (
            "no current HEAD or count of later commits is recorded: first-appearance facts do "
            "not move when later commits are added, and the workload interval ends at the fixed "
            "commit named in the hand-written map rather than at HEAD; in a copy without git "
            "metadata the committed boundary is carried rather than recomputed"
        ),
        "entries": rows,
    }


def scoped_debt_document(repo: Path) -> dict:
    """The machine-readable bounded disclosure of the coverage the two records lack.

    The scope is deliberately read from the hand-written map rather than computed afresh:
    a future missing entry cannot retire into debt silently. It is a mismatch outside this
    file until a dated decision widens the scope, and a real record repair retires the scope.
    """
    gmap = load_map(repo)
    scope = gmap.get("record_debt_scope") or {}
    scoped = debt_scope_entries(gmap)
    by_id = {e["id"]: e for e in gmap["entries"]}
    missing_ids = [i for i in scoped if i not in by_id]
    if missing_ids:
        raise MapError("record debt scope names no entry of the map: " + ", ".join(missing_ids))
    entries = []
    for ident in scoped:
        entry = by_id[ident]
        entries.append(
            {
                "id": ident,
                "check": entry["check"],
                "outputs": entry["outputs"],
                "run_record": bool(entry.get("run_record")),
                "reads_history": bool(entry.get("reads_history")),
                "absent_from": [HISTORY_REL, TRACE_REL],
                "state_in_committed_records": "not_read",
                "not_evidence": (
                    "the committed history and trace say nothing about whether this entry is "
                    "current, failing or repaired; this row discloses missing coverage only"
                ),
            }
        )
    coverage = record_coverage(repo, gmap)
    return {
        "schema": "contabench.generated_record_debt.v1",
        "what_this_is": (
            "A machine-controlled boundary around generated-file history/trace coverage that "
            "is missing because the committed records were read with an older map. It is not "
            "a substitute record: it runs no check, alters no output, reads no commit chain and "
            "infers no state. The strict generated-staleness-records-check continues to fail "
            "while this debt exists."
        ),
        "map": {"path": MAP_REL, "sha256": map_sha(repo)},
        "scope": scope,
        "entries": entries,
        "records": [coverage[HISTORY_REL], coverage[TRACE_REL]],
        "coverage_boundary": coverage_boundary(repo, scoped, by_id),
        "controls": {
            "scope_is_frozen_in_the_hand_written_map": True,
            "an_extra_missing_entry_is_outside_this_file": True,
            "a_scoped_entry_present_in_a_record_is_a_defect_of_this_file": True,
            "no_check_is_run_by_writing_or_checking_this_file": True,
            "the_commit_boundary_checks_file_and_target_presence_only": True,
            "the_commit_boundary_infers_no_current_failing_or_repaired_state": True,
            "the_fixed_interval_is_immutable_and_git_only": True,
            "the_fixed_interval_bounds_workload_under_the_audit_key_discipline_only": True,
            "long_entries_remain_unread_unless_explicitly_included": True,
            "strict_records_check_remains_strict": True,
        },
        "eventual_repair": [
            "read the history and trace again with a map carrying every scoped entry and commit those records",
            "or commit a supplementary record with a control at least as strict",
            "retire this scope and artifact in the same open change as either repair; rewrite no history",
        ],
    }


def scoped_debt_problems(repo: Path) -> list[str]:
    """Whether the bounded debt artifact is exact and the debt has not silently moved."""
    problems: list[str] = []
    gmap = load_map(repo)
    scope = gmap.get("record_debt_scope")
    if not isinstance(scope, dict):
        return [f"{MAP_REL}: no record_debt_scope object"]
    if scope.get("schema") != "contabench.generated_record_debt_scope.v1":
        problems.append(f"{MAP_REL}: record_debt_scope has a schema this control does not know")
    scoped = scope.get("entries")
    if not isinstance(scoped, list) or not scoped or not all(isinstance(i, str) for i in scoped):
        problems.append(f"{MAP_REL}: record_debt_scope.entries is not a nonempty list of ids")
        scoped = []
    if len(set(scoped)) != len(scoped):
        problems.append(f"{MAP_REL}: record_debt_scope names an entry twice")
    fixed = gmap.get("record_debt_fixed_interval")
    if not isinstance(fixed, dict):
        problems.append(f"{MAP_REL}: no record_debt_fixed_interval object")
    else:
        if fixed.get("schema") != "contabench.generated_record_debt_fixed_interval_spec.v1":
            problems.append(f"{MAP_REL}: record_debt_fixed_interval has a schema this control does not know")
        end = fixed.get("end")
        if not isinstance(end, str) or not re.fullmatch(r"[0-9a-f]{40}", end):
            problems.append(f"{MAP_REL}: record_debt_fixed_interval.end is not a full commit id")
        if fixed.get("not_coverage") is not True:
            problems.append(f"{MAP_REL}: record_debt_fixed_interval does not say it is not coverage")
        if len((fixed.get("basis") or "").strip()) < 12:
            problems.append(f"{MAP_REL}: record_debt_fixed_interval carries no basis")
    known = {e["id"] for e in gmap["entries"]}
    unknown = [i for i in scoped if i not in known]
    if unknown:
        problems.append(f"{MAP_REL}: record_debt_scope names no entry of the map: {', '.join(unknown)}")
    coverage = record_coverage(repo, gmap)
    current_sha = map_sha(repo)
    for rel in (HISTORY_REL, TRACE_REL):
        row = coverage[rel]
        if not row["exists"]:
            problems.append(f"{rel}: not in the tree")
            continue
        missing = row["missing_entries"]
        if missing != scoped:
            problems.append(
                f"{rel}: the entries it does not hold are not exactly the frozen debt scope; "
                f"missing: {', '.join(missing) or 'none'}"
            )
        if scoped and row.get("map_sha256") == current_sha:
            problems.append(
                f"{rel}: it was read with the current map and still does not hold the scoped entries"
            )
    try:
        expected = render_json(scoped_debt_document(repo))
    except MapError as exc:
        problems.append(str(exc))
    else:
        path = repo / DEBT_REL
        if not path.exists():
            problems.append(f"{DEBT_REL}: not in the tree; run make generated-staleness-debt")
        elif path.read_text(encoding="utf-8") != expected:
            problems.append(f"{DEBT_REL}: not what this tree gives; run make generated-staleness-debt")
    return problems


def cmd_debt(args) -> int:
    try:
        doc = scoped_debt_document(ROOT)
    except MapError as exc:
        print(exc)
        return 1
    text = render_json(doc)
    if args.write:
        (ROOT / DEBT_REL).write_text(text, encoding="utf-8")
        (ROOT / DOC_REL).write_text(doc_with_blocks(ROOT), encoding="utf-8")
        print(f"wrote {DEBT_REL} and its block of {DOC_REL}: "
              f"{len(doc['entries'])} bounded missing-coverage rows; no check run")
    else:
        print(text, end="")
    return 0


def cmd_debt_check(args) -> int:
    problems = scoped_debt_problems(ROOT)
    for p in problems:
        print(p)
    if not problems:
        count = len(debt_scope_entries(load_map(ROOT)))
        print(
            f"{DEBT_REL}: exactly {count} frozen entries are bounded as missing record coverage; "
            "no check was run and no coverage is claimed"
        )
    return 1 if problems else 0


def cmd_history_check(args) -> int:
    problems = record_problems(ROOT)
    for p in problems:
        print(p)
    if problems and not scoped_debt_problems(ROOT):
        print(f"the missing coverage is exactly the frozen scope of {DEBT_REL}; disclosure only, "
              "so this strict check still fails")
        print("the same artifact machine-bounds each entry's first complete first-parent "
              "appearance; those presence facts are not coverage")
    if not problems:
        print("the history record and the trace were read with the committed map, and the "
              "document blocks are what they give; no check was run again")
    return 1 if problems else 0


def cmd_controls(args) -> int:
    doc = controls(args.python)
    text = render_json(doc)
    path = ROOT / CONTROLS_REL
    if args.write:
        path.write_text(text, encoding="utf-8")
        print(f"wrote {CONTROLS_REL}: {doc['held']} of {doc['scenarios']} held")
        return 0 if doc["all_held"] else 1
    same = path.exists() and path.read_text(encoding="utf-8") == text
    for s in doc["rows"]:
        print(f"{'held' if s['held'] else 'NOT HELD':<9} {s['name']}")
    if not same:
        print(f"{CONTROLS_REL} is not what this tree gives; run with --write")
    return 0 if doc["all_held"] and same else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--python", default=sys.executable,
                    help="interpreter the checks run under (the Makefile's PYTHON)")
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--long", action="store_true",
                    help="also run the checks the map marks `long` (minutes each)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("map-check").set_defaults(fn=cmd_map_check)
    a = sub.add_parser("audit")
    a.add_argument("--commit", default="HEAD")
    a.add_argument("--since")
    a.add_argument("--only", nargs="*")
    a.add_argument("--json", action="store_true")
    a.set_defaults(fn=cmd_audit)
    t = sub.add_parser("trace")
    t.add_argument("--commit", default="HEAD")
    t.add_argument("--only", nargs="*")
    t.add_argument("--write", action="store_true")
    t.set_defaults(fn=cmd_trace)
    h = sub.add_parser("history")
    h.add_argument("--base", required=True)
    h.add_argument("--head", default="HEAD")
    h.add_argument("--only", nargs="*")
    h.add_argument("--write", action="store_true")
    h.set_defaults(fn=cmd_history)
    sub.add_parser("history-check").set_defaults(fn=cmd_history_check)
    d = sub.add_parser("debt")
    d.add_argument("--write", action="store_true")
    d.set_defaults(fn=cmd_debt)
    sub.add_parser("debt-check").set_defaults(fn=cmd_debt_check)
    c = sub.add_parser("controls")
    c.add_argument("--write", action="store_true")
    c.set_defaults(fn=cmd_controls)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
