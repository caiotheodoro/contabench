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
    generated_staleness.py history-check                the strict reader over the primary
                                                        records, supplementary trace and open
                                                        retirement; reruns nothing
    generated_staleness.py supplementary-trace --commit C [--write]
                                                        the ordinary traced audit, only for the
                                                        hand-written retired scope at its fixed
                                                        endpoint; never a commit-chain history
    generated_staleness.py targeted-block-controls [--write]
                                                        the scoped measured alteration of one
                                                        generated-content byte for each probe
                                                        first measured outside generated blocks
    generated_staleness.py retirement [--write]         the open retirement of the exact unread
                                                        history scope; disclosure, not coverage
    generated_staleness.py coverage-boundary [--write]  scoped current-tree prose byte surveillance
                                                        and the permanent unread-history limitation
    generated_staleness.py coverage-boundary-check      that boundary is exact and stays narrow
    generated_staleness.py retirement-check             that retirement and supplement are exact;
                                                        reruns nothing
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
SUPP_TRACE_REL = "data/manifests/generated_file_trace_supplementary_wave14.json"
RETIREMENT_REL = "data/manifests/generated_staleness_retirement.json"
TARGETED_BLOCK_REL = "data/manifests/generated_staleness_targeted_block_controls.json"
COVERAGE_BOUNDARY_REL = "data/manifests/generated_staleness_coverage_boundary.json"
COVERAGE_DECISION_ID = "D264"
PROSE_COVERAGE_DECLARATION = (
    "generated-staleness-coverage-boundary "
    "handwritten-prose=scoped-current-tree-byte-surveillance-closed"
)
UNREAD_LIMITATION_DECLARATION = (
    "generated-staleness-coverage-boundary "
    "retired-unread-history=permanently-unread-not-coverage"
)
COVERAGE_REVERSAL_REQUIRED_PHRASES = (
    "must not erase or recolor the measured fact",
    "must not treat scoped byte surveillance as semantic review",
    "must not describe the retired interval as executed or as coverage",
    "must not count workload as outcomes",
    "must state how prose surveillance and the missing-history limitation are otherwise bounded",
)
_RETIREMENT_DOCUMENT_CACHE: dict[tuple[str, ...], dict] = {}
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
          only: list[str] | None = None, log=None, include_long: bool = False,
          map_sha256: str | None = None) -> dict:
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
        "map": {
            "path": MAP_REL,
            "sha256": map_sha256 if map_sha256 is not None else (
                map_sha(repo) if (repo / MAP_REL).exists() else None
            ),
        },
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


def supplementary_trace_block(doc: dict) -> str:
    inner = doc.get("trace") or {}
    lines = [
        f"Supplementary scoped trace at the fixed endpoint `{doc.get('endpoint', '')[:7]}`. "
        "It is produced by the same traced-check and one-byte-output-control machinery as the "
        "primary trace, covers exactly the retirement scope, and is not history.",
        "",
    ]
    return "\n".join(lines) + trace_block(inner)


def retirement_block(doc: dict) -> str:
    ret = doc.get("retirement", {})
    interval = ret.get("history_interval") or {}
    summary = doc.get("supplementary_trace_summary") or {}
    lines = [
        f"The openly retired missing-history scope holds {len(ret.get('entries', []))} entries "
        f"on the immutable first-parent interval `{interval.get('start', '')[:7]}` to "
        f"`{interval.get('end', '')[:7]}`. That interval was not executed as a history and "
        "remains labelled unread; this is a scoped retirement, not coverage reconstructed "
        "after the fact.",
        "",
        "The supplementary endpoint trace is real trace coverage only at its commit: "
        f"{summary.get('entries')} entries, {summary.get('check_runs')} check/control runs, "
        f"{summary.get('entries_current')} current, "
        f"{len(summary.get('entries_failing') or [])} failing, "
        f"{summary.get('outputs_altered')} outputs altered and "
        f"{summary.get('outputs_altered_and_noticed')} noticed. "
        "It says nothing about earlier commits.",
        "",
        "| entry | endpoint trace state | output controls | retired history |",
        "|---|---|---:|---|",
    ]
    for row in doc.get("entries", []):
        tr = row.get("supplementary_trace_at_endpoint")
        if isinstance(tr, dict):
            state, controls = tr.get("state"), tr.get("output_controls")
        else:
            state, controls = "absent", 0
        lines.append(
            f"| `{row['id']}` | {state} | {controls} | unread, retired openly |"
        )
    measurement = doc.get("workload_measurement") or {}
    retired = measurement.get("retired_interval") or {}
    if retired:
        lines += [
            "",
            f"The git-only workload bound of the retired interval is {retired.get('commits')} "
            f"commits, {retired.get('entry_commit_rows')} entry/commit rows and "
            f"{retired.get('distinct_key_check_executions')} distinct keys under the audit's "
            "inheritance discipline. These counts measure the work not done; they are not "
            "states and are not evidence that any check passed.",
        ]
    disp = doc.get("measured_control_gap_disposition") or {}
    dsum = disp.get("documentation_output_summary") or {}
    gaps = disp.get("documentation_output_alterations_not_noticed") or []
    if gaps:
        lines += [
            "",
            "The unnoticed documentation-output controls are bounded byte for byte, not erased: "
            f"{dsum.get('documentation_outputs_not_noticed')} measured documentation probes were "
            f"not noticed, {dsum.get('probes_inside_generated_blocks')} altered a byte inside a "
            f"generated block and {dsum.get('probes_outside_generated_blocks')} altered bytes "
            "outside every generated block. Every outside-block probe remains a historical "
            "whole-file prose-surveillance miss at that endpoint; standing alone, it was not "
            "evidence either way about whether the generated block itself was held. D264 does "
            "not reverse those probes: it scopes current-tree prose byte surveillance separately.",
            "",
            "| entry | output | byte | line | measured position |",
            "|---|---|---:|---:|---|",
        ]
        for gap in gaps:
            lines.append(
                f"| `{gap.get('entry')}` | `{gap.get('output')}` | "
                f"{gap.get('byte_altered_at')} | {gap.get('line_at_endpoint')} | "
                f"{str(gap.get('position_relative_to_generated_blocks')).replace('_', ' ')} |"
            )
        targeted = doc.get("targeted_generated_block_control_summary")
        if targeted:
            lines += [
                "",
                "The scoped generated-content follow-up measurement is "
                f"`{targeted.get('path')}`: at the same immutable endpoint it altered one byte "
                "inside generated content for each of those documentation outputs and the "
                f"owning check noticed {targeted.get('controls_noticed')} of "
                f"{targeted.get('controls')} controls. This closes only the prior ambiguity "
                "about generated-content byte sensitivity for those scoped probes. It does not "
                "close whole-file prose surveillance by itself: hand-written prose outside the "
                "generated blocks remains undigested by the owning checks. The separate D264 "
                "coverage-boundary artifact is the scoped current-tree byte-surveillance control; "
                "this measurement is not a regenerated supplementary trace, not history, and not "
                "a current-head validation measurement.",
            ]
        else:
            lines += [
                "",
                "Closure of such a probe requires a future traced alteration inside a generated "
                "block or an owning check that digests the hand-written prose. This record performs "
                "neither and passes none of the gaps by assertion.",
            ]
    long_rows = disp.get("long_entries_not_run") or []
    if long_rows:
        lines += ["", "Long entries remain explicitly unmeasured at the endpoint:"]
        for row in long_rows:
            lines.append(
                f"- `{row.get('entry')}` is `{row.get('endpoint_trace_state')}`, with "
                f"{row.get('output_alteration_controls_at_endpoint')} endpoint output controls. "
                f"The fixed/retired workload counts of "
                f"{row.get('fixed_interval_key_executions_under_inheritance')} and "
                f"{row.get('retired_interval_key_executions_under_inheritance')} key executions "
                "are work not done, not executions or outcomes."
            )
    unread = disp.get("unread_history_disposition") or {}
    if unread:
        lines += [
            "",
            "The retired interval itself remains "
            f"`{unread.get('state')}`: {unread.get('commits')} commits and "
            f"{unread.get('distinct_key_check_executions')} distinct keys bound the omitted "
            "workload, while no commit-chain state is inferred. D264 makes that exact missing "
            "interval a machine-explicit permanent limitation of the evidence base: it is not "
            "coverage closure, erasure, reconstruction, or a state of any commit.",
        ]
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
        ("supplementary_trace", SUPP_TRACE_REL, supplementary_trace_block),
        ("retirement", RETIREMENT_REL, retirement_block),
        ("coverage_boundary", COVERAGE_BOUNDARY_REL, coverage_boundary_block),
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
    """Coverage of the committed records, including a controlled supplement/retirement.

    The primary records remain historical records of their own endpoints.  The strict question is
    no longer the coarse map hash alone: every current map entry must be in the primary trace or
    the controlled supplementary trace, and must be in the primary history or the explicit,
    immutable retirement scope.  Retirement is labelled unread history, never coverage of that
    history.  Without a retirement specification the old map-hash reading remains in force.
    """
    problems = record_consistency_problems(repo)
    gmap = load_map(repo)
    sha = map_sha(repo)
    ids = [e["id"] for e in gmap["entries"]]
    spec = retirement_spec(gmap)
    if not spec:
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

    primary_history: set[str] = set()
    primary_trace: set[str] = set()
    path = repo / HISTORY_REL
    if path.exists():
        primary_history = {r["id"] for r in json.loads(path.read_text(encoding="utf-8"))["entries"]}
    else:
        problems.append(f"{HISTORY_REL}: not in the tree")
    path = repo / TRACE_REL
    if path.exists():
        primary_trace = {r["id"] for r in json.loads(path.read_text(encoding="utf-8"))["rows"]}
    else:
        problems.append(f"{TRACE_REL}: not in the tree")
    supplementary: set[str] = set()
    spath = repo / SUPP_TRACE_REL
    if spath.exists():
        try:
            supplementary = {
                r["id"] for r in json.loads(spath.read_text(encoding="utf-8"))["trace"]["rows"]
            }
        except (KeyError, json.JSONDecodeError):
            problems.append(f"{SUPP_TRACE_REL}: cannot read its trace rows")
    retired = set(retirement_entries(gmap))
    for ident in ids:
        if ident not in primary_trace and ident not in supplementary:
            problems.append(f"{ident}: in neither the primary trace nor the supplementary trace")
        if ident not in primary_history and ident not in retired:
            problems.append(f"{ident}: in neither the primary history nor the retired scope")
    for ident in sorted(primary_trace & supplementary):
        problems.append(f"{ident}: in both the primary trace and the supplementary trace")
    for ident in sorted(retired & primary_history):
        problems.append(f"{ident}: retired as unread although the primary history holds it")
    problems.extend(retirement_problems(repo))
    return problems


# ---------------------------------------------------------------- scoped supplementary trace and open retirement


def retirement_spec(gmap: dict) -> dict:
    """The hand-written, explicit retirement specification; never computed from absence."""
    return gmap.get("record_retirement") or {}


def retirement_entries(gmap: dict) -> list[str]:
    return list((retirement_spec(gmap).get("entries") or []))


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def map_sha_at_commit(repo: Path, commit: str) -> str | None:
    text = _show_at_commit(repo, commit, MAP_REL)
    return _sha256_text(text) if text is not None else None


def supplementary_trace_document(repo: Path, gmap: dict, commit: str, python: str,
                                 timeout: int, log=None, include_long: bool = False) -> dict:
    """Run the ordinary traced audit for exactly the hand-written retirement scope.

    This is deliberately the same `trace` machinery, including one-byte output controls.  The
    wrapper adds scope and endpoint controls; it does not weaken the inner record.
    """
    scoped = retirement_entries(gmap)
    if not scoped:
        raise MapError(f"{MAP_REL}: no record_retirement entries for the supplementary trace")
    spec = retirement_spec(gmap)
    interval = spec.get("history_interval") or {}
    expected = interval.get("end")
    sha = _git(repo, "rev-parse", commit).strip()
    if expected and sha != expected:
        raise MapError(
            f"supplementary trace commit {sha} is not the retired interval end {expected}"
        )
    endpoint_map = load_map(repo, commit=sha)
    endpoint_ids = {e["id"] for e in endpoint_map["entries"]}
    absent = [i for i in scoped if i not in endpoint_ids]
    if absent:
        raise MapError(
            "the retirement scope is not present in the endpoint map: " + ", ".join(absent)
        )
    endpoint_sha = map_sha_at_commit(repo, sha)
    inner = trace(
        repo, endpoint_map, sha, python, timeout, scoped, log, include_long,
        map_sha256=endpoint_sha,
    )
    return {
        "schema": "contabench.generated_file_trace_supplementary.v1",
        "what_this_is": (
            "A supplementary traced reading of exactly the entries whose first records were "
            "missing after the wave-7 history/trace reading. The inner record is produced by "
            "the same traced check and one-byte output-control machinery as the primary trace. "
            "It covers only the named entries at the fixed endpoint; it is not a commit-chain "
            "history and does not infer any state between the primary record endpoint and this "
            "commit."
        ),
        "scope": scoped,
        "endpoint": sha,
        "map_sha256_at_endpoint": map_sha_at_commit(repo, sha),
        "not_history": True,
        "trace": inner,
    }


def _interval_commit_rows(repo: Path, start: str, end: str) -> list[dict]:
    start_sha = _git(repo, "rev-parse", start).strip()
    end_sha = _git(repo, "rev-parse", end).strip()
    if subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", start_sha, end_sha], check=False
    ).returncode:
        raise MapError(f"retirement interval start {start_sha} is not an ancestor of {end_sha}")
    chain = [start_sha] + _git(
        repo, "rev-list", "--first-parent", "--reverse", f"{start_sha}..{end_sha}"
    ).split()
    rows = []
    for commit in chain:
        makefile = _show_at_commit(repo, commit, "Makefile") or ""
        rows.append({
            "commit": commit,
            "blobs": tree_blobs(repo, commit),
            "makefile": makefile,
            "rules": makefile_targets(makefile),
            "map_text": _show_at_commit(repo, commit, MAP_REL) or "",
        })
    return rows


def _interval_measurement(repo: Path, start: str, end: str, scoped: list[str],
                          by_id: dict[str, dict], basis: str,
                          commit_rows: list[dict] | None = None) -> tuple[dict, dict[str, dict]]:
    rows = _interval_commit_rows(repo, start, end) if commit_rows is None else commit_rows
    summary, per = fixed_interval_measurement({}, start, end, rows, scoped, by_id)
    summary["schema"] = "contabench.generated_record_retirement_interval.v1"
    summary["end_basis"] = basis
    summary["what_this_is"] = (
        "A git-only measurement of how much unaudited entry/commit and distinct-key work the "
        "named scoped entries represented on one immutable first-parent interval. Strictly "
        "complete rows need the map entry, target and every output; audit-runnable rows follow "
        "the audit itself, which applies the current map retrospectively and runs when a target "
        "and at least one output are present. Keys are computed exactly as the audit computes "
        "them on the audit-runnable rows. These are workload bounds under that discipline, never "
        "coverage: no check is executed and no output is altered."
    )
    return summary, per


def _bytes_at_commit(repo: Path, commit: str, path: str) -> bytes | None:
    done = subprocess.run(
        ["git", "-C", str(repo), "show", f"{commit}:{path}"],
        capture_output=True, check=False,
    )
    return done.stdout if done.returncode == 0 else None


def generated_block_spans(data: bytes) -> list[dict]:
    """Byte spans of the generated blocks of a markdown document.

    The end offset is exclusive.  A missing end marker is retained as `None` rather than
    silently treated as a span: the disposition is a measurement of the committed bytes, not
    a repair of them.
    """
    spans = []
    for match in re.finditer(rb"<!-- BEGIN GENERATED: ([^>]+?) -->", data):
        name = match.group(1).decode("utf-8", "replace")
        end_marker = b"<!-- END GENERATED: " + match.group(1) + b" -->"
        end = data.find(end_marker, match.end())
        spans.append({
            "name": name,
            "begin_byte": match.start(),
            "end_byte": end + len(end_marker) if end != -1 else None,
        })
    return spans


def byte_position_in_generated_spans(data: bytes, position: int, spans: list[dict]) -> tuple[str, str | None]:
    """Where one byte falls relative to generated blocks.

    The answer is deliberately positional.  It does not infer that a check ought to compare
    hand-written prose, nor that it ought not to; it says what the measured alteration touched.
    """
    for span in spans:
        end = span.get("end_byte")
        if end is not None and span["begin_byte"] <= position < end:
            return "inside_generated_block", span["name"]
    if not spans:
        return "no_generated_block", None
    first = spans[0]
    if position < first["begin_byte"]:
        return "before_first_generated_block", None
    complete = [s for s in spans if s.get("end_byte") is not None]
    if complete and position >= complete[-1]["end_byte"]:
        return "after_last_generated_block", None
    return "between_generated_blocks_or_inside_an_unterminated_block", None


def _altered_byte(original: int) -> int:
    """The same length-preserving one-byte alteration the trace machinery uses."""
    return 48 + (original - 48 + 1) % 10 if 48 <= original <= 57 else (
        120 if original == 32 else 32
    )


def _generated_content_spans(data: bytes) -> list[tuple[str, int, int, int, int]]:
    """Complete generated blocks as (name, block begin, content begin, content end, block end)."""
    rows = []
    for span in generated_block_spans(data):
        if span.get("end_byte") is None:
            continue
        begin = int(span["begin_byte"])
        content_begin = data.find(b"-->", begin) + 3
        marker = b"<!-- END GENERATED: " + str(span["name"]).encode() + b" -->"
        content_end = data.find(marker, content_begin)
        if content_begin >= 3 and content_end != -1:
            rows.append((str(span["name"]), begin, content_begin, content_end, int(span["end_byte"])))
    return rows


def _byte_inside_generated_content(data: bytes) -> tuple[int, str]:
    """A byte inside generated content, preferring a digit so the edit preserves line shape."""
    spans = _generated_content_spans(data)
    if not spans:
        raise MapError("the documentation output has no complete generated block")
    name, _begin, start, end, _block_end = spans[0]
    if end <= start:
        raise MapError("the first generated block has no content bytes")
    for pos in range(start, end):
        if 48 <= data[pos] <= 57:
            return pos, name
    for pos in range(start, end):
        if data[pos] not in b"\r\n\t":
            return pos, name
    raise MapError("the first generated block has no alterable content byte")


def targeted_generated_block_controls(repo: Path, python: str, timeout: int, log=None) -> dict:
    """Measure the nine outside-block probes' unanswered generated-block question.

    This is a scoped follow-up measurement at the immutable supplementary endpoint, not a
    regeneration of the supplementary trace.  For each documentation output whose original
    one-byte probe was outside every generated block and was not noticed, it alters one byte
    inside generated content in a scratch clone and runs exactly that entry's owning check.
    The paired unaltered evidence is the already committed supplementary endpoint trace.  It
    does not digest hand-written prose, run the long entry, or read the retired interval.
    """
    log = log or (lambda msg: None)
    retirement_path = repo / RETIREMENT_REL
    supp_path = repo / SUPP_TRACE_REL
    if not retirement_path.exists() or not supp_path.exists():
        raise MapError("the retirement and supplementary trace records must be committed first")
    retirement = json.loads(retirement_path.read_text(encoding="utf-8"))
    supp = json.loads(supp_path.read_text(encoding="utf-8"))
    endpoint = (
        ((retirement.get("retirement") or {}).get("history_interval") or {}).get("end")
        or supp.get("endpoint")
    )
    if not re.fullmatch(r"[0-9a-f]{40}", str(endpoint or "")):
        raise MapError("the targeted control has no immutable full-commit endpoint")
    endpoint = _git(repo, "rev-parse", endpoint).strip()
    disp = retirement.get("measured_control_gap_disposition") or {}
    gaps = [
        row for row in disp.get("documentation_output_alterations_not_noticed", [])
        if row.get("gap_class") == "whole_file_probe_outside_generated_spans"
    ]
    if not gaps:
        raise MapError("the retirement record names no outside-generated-block probes")
    endpoint_map = load_map(repo, commit=endpoint)
    entries = {e["id"]: e for e in endpoint_map["entries"]}
    supp_rows = {r.get("id"): r for r in (supp.get("trace") or {}).get("rows", [])}
    blobs = tree_blobs(repo, endpoint)
    scratch = Scratch(repo, python)
    rows = []
    try:
        scratch.checkout(endpoint)
        for gap in gaps:
            ident, out = gap.get("entry"), gap.get("output")
            entry = entries.get(ident)
            if entry is None:
                raise MapError(f"{ident}: not an entry of the endpoint map")
            if out not in entry.get("outputs", []):
                raise MapError(f"{ident}: {out} is not an output of its endpoint map entry")
            base_row = supp_rows.get(ident) or {}
            if base_row.get("state") != "current":
                raise MapError(f"{ident}: the paired supplementary endpoint state is not current")
            path = scratch.tree / out
            data = path.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            if sha != gap.get("output_sha256_at_endpoint"):
                raise MapError(f"{out}: endpoint bytes are not those bound in the retirement record")
            pos, block_name = _byte_inside_generated_content(data)
            original = data[pos]
            altered = _altered_byte(original)
            line = data.count(b"\n", 0, pos) + 1
            line_start = data.rfind(b"\n", 0, pos) + 1
            path.write_bytes(data[:pos] + bytes([altered]) + data[pos + 1:])
            log(f"  targeted {ident}: {out} byte {pos}")
            run = scratch.run(entry["check"], entry.get("timeout", timeout))
            scratch.restore()
            patterns = list(entry["inputs"]) + list(entry["outputs"])
            undeclared = sorted(
                p for p in run["reads"] if p in blobs and not covered(p, patterns)
            )
            rows.append({
                "entry": ident,
                "check": entry["check"],
                "output": out,
                "paired_unaltered_endpoint_state": base_row.get("state"),
                "original_outside_block_probe": {
                    "byte_altered_at": gap.get("byte_altered_at"),
                    "noticed": False,
                    "position_relative_to_generated_blocks": gap.get(
                        "position_relative_to_generated_blocks"
                    ),
                },
                "output_sha256_at_endpoint": sha,
                "generated_block_name": block_name,
                "byte_altered_at": pos,
                "line_at_endpoint": line,
                "column_at_endpoint": pos - line_start + 1,
                "original_byte_ascii": chr(original) if 32 <= original <= 126 else None,
                "altered_byte_ascii": chr(altered) if 32 <= altered <= 126 else None,
                "inside_generated_content": True,
                "rc": run["rc"],
                "noticed": run["rc"] != 0,
                "seconds": run["seconds"],
                "tail": run["tail"],
                "undeclared_reads": undeclared,
                "wrote_in_tree": sorted(p for p in run["writes"] if p in blobs),
                "git_calls": sorted(run["git_calls"]),
            })
    finally:
        scratch.close()
    noticed = len([r for r in rows if r["noticed"]])
    return {
        "schema": "contabench.generated_staleness_targeted_block_controls.v1",
        "what_this_is": (
            "A scoped traced follow-up measurement at the immutable supplementary endpoint. "
            "For each documentation output whose original one-byte probe lay in hand-written "
            "prose outside every generated block and was not noticed, one byte inside generated "
            "content was altered in a scratch clone and the owning check was run once. The "
            "paired unaltered endpoint evidence is the committed supplementary trace. This "
            "measures generated-content byte sensitivity only. It does not digest or surveil "
            "hand-written prose, does not rerun the whole supplementary trace, does not run "
            "the long number-channel entry, does not read the retired interval, and is not a "
            "current-head validation measurement."
        ),
        "endpoint": endpoint,
        "endpoint_map_sha256": hashlib.sha256(
            _git(repo, "show", f"{endpoint}:{MAP_REL}").encode()
        ).hexdigest(),
        "supplementary_trace_reference": {
            "path": SUPP_TRACE_REL,
            "sha256": hashlib.sha256(supp_path.read_bytes()).hexdigest(),
            "endpoint": supp.get("endpoint"),
            "paired_unaltered_checks": "the row state of each entry in that trace",
        },
        "controls": len(rows),
        "controls_noticed": noticed,
        "all_controls_noticed": noticed == len(rows),
        "entries_with_undeclared_reads": sorted({r["entry"] for r in rows if r["undeclared_reads"]}),
        "entries_that_wrote_in_the_tree": sorted({r["entry"] for r in rows if r["wrote_in_tree"]}),
        "whole_file_prose_surveillance_closed": False,
        "residual_boundary": (
            "hand-written prose outside generated blocks remains undigested by the owning "
            "checks; the original outside-block probes remain unclosed whole-file prose-"
            "surveillance gaps even when generated-content bytes are noticed"
        ),
        "rows": rows,
    }


def targeted_block_control_problems(repo: Path) -> list[str]:
    """Structural controls of the committed targeted generated-content measurement."""
    path = repo / TARGETED_BLOCK_REL
    if not path.exists():
        return [f"{TARGETED_BLOCK_REL}: not in the tree; run scripts/generated_staleness.py targeted-block-controls --write"]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"{TARGETED_BLOCK_REL}: not JSON: {exc}"]
    problems: list[str] = []
    if doc.get("schema") != "contabench.generated_staleness_targeted_block_controls.v1":
        problems.append(f"{TARGETED_BLOCK_REL}: schema is not the targeted-control schema")
    retirement_path = repo / RETIREMENT_REL
    supp_path = repo / SUPP_TRACE_REL
    if not retirement_path.exists() or not supp_path.exists():
        problems.append(f"{TARGETED_BLOCK_REL}: retirement or supplementary trace input is absent")
        return problems
    retirement = json.loads(retirement_path.read_text(encoding="utf-8"))
    supp = json.loads(supp_path.read_text(encoding="utf-8"))
    endpoint = ((retirement.get("retirement") or {}).get("history_interval") or {}).get("end")
    if doc.get("endpoint") != endpoint:
        problems.append(f"{TARGETED_BLOCK_REL}: endpoint is not the fixed retired-interval end")
    if isinstance(endpoint, str) and re.fullmatch(r"[0-9a-f]{40}", endpoint):
        try:
            endpoint_map_bytes = _git(repo, "show", f"{endpoint}:{MAP_REL}").encode()
        except RuntimeError as exc:
            problems.append(f"{TARGETED_BLOCK_REL}: endpoint map cannot be read: {exc}")
        else:
            if doc.get("endpoint_map_sha256") != hashlib.sha256(endpoint_map_bytes).hexdigest():
                problems.append(f"{TARGETED_BLOCK_REL}: endpoint map hash is not the map at the endpoint")
    else:
        problems.append(f"{TARGETED_BLOCK_REL}: the retirement record has no immutable full-commit endpoint")
    supplement_reference = doc.get("supplementary_trace_reference") or {}
    if supplement_reference.get("path") != SUPP_TRACE_REL:
        problems.append(f"{TARGETED_BLOCK_REL}: supplementary reference path is not the controlled trace")
    if supplement_reference.get("sha256") != hashlib.sha256(supp_path.read_bytes()).hexdigest():
        problems.append(f"{TARGETED_BLOCK_REL}: supplementary reference hash is not the committed trace")
    if supplement_reference.get("endpoint") != supp.get("endpoint"):
        problems.append(f"{TARGETED_BLOCK_REL}: supplementary reference endpoint is not the trace endpoint")
    disp = retirement.get("measured_control_gap_disposition") or {}
    gaps = [
        row for row in disp.get("documentation_output_alterations_not_noticed", [])
        if row.get("gap_class") == "whole_file_probe_outside_generated_spans"
    ]
    expected = [(r.get("entry"), r.get("output")) for r in gaps]
    rows = doc.get("rows") or []
    found = [(r.get("entry"), r.get("output")) for r in rows]
    if found != expected:
        problems.append(f"{TARGETED_BLOCK_REL}: rows are not exactly the outside-block probe scope")
    if doc.get("controls") != len(rows) or doc.get("controls_noticed") != len([
        r for r in rows if r.get("noticed")
    ]):
        problems.append(f"{TARGETED_BLOCK_REL}: control counts do not match their rows")
    if doc.get("all_controls_noticed") is not (len(rows) == len([r for r in rows if r.get("noticed")])):
        problems.append(f"{TARGETED_BLOCK_REL}: all-noticed summary does not match its rows")
    if doc.get("whole_file_prose_surveillance_closed") is not False:
        problems.append(f"{TARGETED_BLOCK_REL}: does not preserve the hand-written-prose boundary")
    supp_rows = {r.get("id"): r for r in (supp.get("trace") or {}).get("rows", [])}
    gap_by_key = {(r.get("entry"), r.get("output")): r for r in gaps}
    for row in rows:
        key = (row.get("entry"), row.get("output"))
        gap = gap_by_key.get(key, {})
        label = f"{key[0]}: {key[1]}"
        if row.get("inside_generated_content") is not True:
            problems.append(f"{TARGETED_BLOCK_REL}: {label} does not say its byte is inside generated content")
        if row.get("output_sha256_at_endpoint") != gap.get("output_sha256_at_endpoint"):
            problems.append(f"{TARGETED_BLOCK_REL}: {label} output hash is not the endpoint hash bound in retirement")
        original_probe = row.get("original_outside_block_probe") or {}
        if original_probe.get("byte_altered_at") != gap.get("byte_altered_at"):
            problems.append(f"{TARGETED_BLOCK_REL}: {label} original probe byte is not the retirement row's")
        if original_probe.get("noticed") is not False:
            problems.append(f"{TARGETED_BLOCK_REL}: {label} does not preserve the original unnoticed result")
        if original_probe.get("position_relative_to_generated_blocks") != gap.get(
            "position_relative_to_generated_blocks"
        ):
            problems.append(f"{TARGETED_BLOCK_REL}: {label} original probe position is not the retirement row's")
        try:
            endpoint_bytes = _git(repo, "show", f"{endpoint}:{key[1]}").encode()
        except RuntimeError as exc:
            endpoint_bytes = b""
            problems.append(f"{TARGETED_BLOCK_REL}: {label} endpoint output cannot be read: {exc}")
        if endpoint_bytes:
            if hashlib.sha256(endpoint_bytes).hexdigest() != row.get("output_sha256_at_endpoint"):
                problems.append(f"{TARGETED_BLOCK_REL}: {label} output hash is not the endpoint bytes")
            pos = row.get("byte_altered_at")
            spans = _generated_content_spans(endpoint_bytes)
            if not isinstance(pos, int) or not any(
                name == row.get("generated_block_name") and start <= pos < end
                for name, _begin, start, end, _block_end in spans
            ):
                problems.append(f"{TARGETED_BLOCK_REL}: {label} altered byte is not inside the named generated content")
            elif 0 <= pos < len(endpoint_bytes):
                original = endpoint_bytes[pos]
                altered = _altered_byte(original)
                printable = lambda byte: chr(byte) if 32 <= byte <= 126 else None
                if row.get("original_byte_ascii") != printable(original):
                    problems.append(f"{TARGETED_BLOCK_REL}: {label} original byte is not the endpoint byte")
                if row.get("altered_byte_ascii") != printable(altered):
                    problems.append(f"{TARGETED_BLOCK_REL}: {label} altered byte is not the trace alteration")
                line = endpoint_bytes.count(b"\n", 0, pos) + 1
                line_start = endpoint_bytes.rfind(b"\n", 0, pos) + 1
                if row.get("line_at_endpoint") != line or row.get("column_at_endpoint") != pos - line_start + 1:
                    problems.append(f"{TARGETED_BLOCK_REL}: {label} line or column is not the endpoint byte's")
        if row.get("noticed") is not True or not row.get("rc") or row.get("rc") == 124:
            problems.append(f"{TARGETED_BLOCK_REL}: {label} generated-content alteration was not noticed")
        if row.get("undeclared_reads"):
            problems.append(f"{TARGETED_BLOCK_REL}: {label} has undeclared reads")
        if row.get("wrote_in_tree"):
            problems.append(f"{TARGETED_BLOCK_REL}: {label} wrote tracked files in the scratch tree")
        if row.get("paired_unaltered_endpoint_state") != (supp_rows.get(key[0]) or {}).get("state"):
            problems.append(f"{TARGETED_BLOCK_REL}: {label} paired baseline is not the supplementary row state")
        if row.get("paired_unaltered_endpoint_state") != "current":
            problems.append(f"{TARGETED_BLOCK_REL}: {label} paired unaltered endpoint state is not current")
    return problems


# ---------------------------------------------------- scoped coverage boundary and permanent limitation


def _decision_entry(repo: Path, decision_id: str) -> tuple[str, str]:
    """The heading and body of one DECISIONS.md entry, or a control error."""
    text = (repo / "DECISIONS.md").read_text(encoding="utf-8")
    match = re.search(rf"^## .+ — {re.escape(decision_id)}: .+$", text, re.MULTILINE)
    if not match:
        raise MapError(f"DECISIONS.md: no entry {decision_id} with a titled heading")
    rest = text[match.end():]
    following = re.search(r"^## ", rest, re.MULTILINE)
    body = rest[: following.start()] if following else rest
    return match.group(0), body


def coverage_boundary_decision(repo: Path) -> dict:
    """The machine-readable declarations of D264 as lines of the entry itself.

    This is deliberately narrow: the control reads exact declaration lines, not the intent of
    surrounding prose.  The lines make the two dispositions explicit to a machine; they are not
    signatures, evidence, or permission for any other action.
    """
    heading, body = _decision_entry(repo, COVERAGE_DECISION_ID)
    lines = [line.strip() for line in body.splitlines()]
    prefix = "- **Machine declaration:** "
    prose_lines = [
        line for line in lines if line == prefix + PROSE_COVERAGE_DECLARATION + "."
    ]
    unread_lines = [
        line for line in lines if line == prefix + UNREAD_LIMITATION_DECLARATION + "."
    ]
    if len(prose_lines) != 1 or len(unread_lines) != 1:
        raise MapError(
            f"DECISIONS.md {COVERAGE_DECISION_ID}: exactly one prose-coverage declaration line "
            "and exactly one retired-unread-history declaration line are required"
        )
    reversal_lines = [line for line in lines if line.startswith("- **Reversal clause:**")]
    if len(reversal_lines) != 1:
        raise MapError(
            f"DECISIONS.md {COVERAGE_DECISION_ID}: exactly one reversal-clause line is required"
        )
    missing_reversal_phrases = [
        phrase for phrase in COVERAGE_REVERSAL_REQUIRED_PHRASES if phrase not in reversal_lines[0]
    ]
    if missing_reversal_phrases:
        raise MapError(
            f"DECISIONS.md {COVERAGE_DECISION_ID}: reversal clause lacks: "
            + "; ".join(missing_reversal_phrases)
        )
    canonical = "\n".join([PROSE_COVERAGE_DECLARATION, UNREAD_LIMITATION_DECLARATION])
    return {
        "id": COVERAGE_DECISION_ID,
        "heading": heading,
        "declarations": {
            "handwritten_prose": PROSE_COVERAGE_DECLARATION,
            "retired_unread_history": UNREAD_LIMITATION_DECLARATION,
        },
        "declaration_lines": [prose_lines[0], unread_lines[0]],
        "declarations_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "reversal_clause_sha256": hashlib.sha256(reversal_lines[0].encode("utf-8")).hexdigest(),
        "reversal_clause_required_phrases": list(COVERAGE_REVERSAL_REQUIRED_PHRASES),
        "machine_meaning_only": True,
    }


def prose_segments_outside_generated_blocks(data: bytes, label: str) -> list[dict]:
    """Byte hashes of the document segments outside complete generated blocks.

    The rows are keyed by position relative to neighbouring block names rather than absolute
    offsets.  Generated content can therefore move inside its own blocks without making this
    surveillance stale, while deletion, insertion or alteration of bytes outside every block is
    byte-visible.  This is surveillance only: it says nothing about whether the prose is true.
    """
    spans = generated_block_spans(data)
    if not spans:
        raise MapError(f"{label}: no generated block; prose surveillance scope is ambiguous")
    incomplete = [s["name"] for s in spans if s.get("end_byte") is None]
    if incomplete:
        raise MapError(f"{label}: generated block has no end marker: {', '.join(incomplete)}")
    rows = []
    cursor = 0
    previous_name = None
    for index, span in enumerate(spans):
        begin, end = int(span["begin_byte"]), int(span["end_byte"])
        if cursor < begin:
            if previous_name is None:
                relation = "before_first_generated_block"
            else:
                relation = "between_generated_blocks"
            segment = data[cursor:begin]
            rows.append({
                "sequence": len(rows),
                "relation": relation,
                "preceding_block": previous_name,
                "following_block": span["name"],
                "byte_length": len(segment),
                "sha256": hashlib.sha256(segment).hexdigest(),
            })
        if begin < cursor:
            raise MapError(f"{label}: generated blocks overlap; surveillance is ambiguous")
        cursor = end
        previous_name = span["name"]
    if cursor < len(data):
        segment = data[cursor:]
        rows.append({
            "sequence": len(rows),
            "relation": "after_last_generated_block",
            "preceding_block": previous_name,
            "following_block": None,
            "byte_length": len(segment),
            "sha256": hashlib.sha256(segment).hexdigest(),
        })
    if not rows:
        raise MapError(f"{label}: no bytes outside generated blocks to surveil")
    return rows


def _retirement_json(repo: Path) -> dict:
    path = repo / RETIREMENT_REL
    if not path.exists():
        raise MapError(f"{RETIREMENT_REL}: not in the tree")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise MapError(f"{RETIREMENT_REL}: not JSON: {exc}") from exc


def coverage_boundary_document(repo: Path) -> dict:
    """The scoped prose-byte surveillance closure plus the permanent unread-history limitation.

    The first part closes only a narrow surveillance question on the current tree: for exactly
    the documentation outputs whose fixed-endpoint probes fell outside generated blocks, every
    byte outside complete generated blocks is hashed by position relative to block names.  The
    second part does not close history.  It makes the existing retirement a permanent project
    limitation while preserving every count as work not done.
    """
    retirement = _retirement_json(repo)
    decision = coverage_boundary_decision(repo)
    disp = retirement.get("measured_control_gap_disposition") or {}
    gaps = [
        row for row in disp.get("documentation_output_alterations_not_noticed", [])
        if row.get("gap_class") == "whole_file_probe_outside_generated_spans"
    ]
    if not gaps:
        raise MapError(f"{RETIREMENT_REL}: no outside-generated-block documentation probes are bound")
    rows = []
    for gap in gaps:
        out = gap.get("output")
        label = f"{gap.get('entry')}: {out}"
        path = repo / str(out)
        if not path.exists():
            raise MapError(f"{label}: current-tree output is missing")
        data = path.read_bytes()
        segments = prose_segments_outside_generated_blocks(data, label)
        rows.append({
            "entry": gap.get("entry"),
            "output": out,
            "fixed_endpoint_probe": {
                "byte_altered_at": gap.get("byte_altered_at"),
                "line_at_endpoint": gap.get("line_at_endpoint"),
                "output_sha256_at_endpoint": gap.get("output_sha256_at_endpoint"),
                "position_relative_to_generated_blocks": gap.get(
                    "position_relative_to_generated_blocks"
                ),
                "noticed": False,
                "historical_fact_not_reversed": True,
            },
            "current_tree_surveillance": {
                "generated_block_names": [s["name"] for s in generated_block_spans(data)],
                "prose_segments": segments,
                "prose_segment_bytes": sum(row["byte_length"] for row in segments),
                "byte_identity_required_outside_generated_blocks": True,
                "semantic_review": False,
                "owning_check_rewritten": False,
            },
        })
    unread = disp.get("unread_history_disposition") or {}
    interval = ((retirement.get("retirement") or {}).get("history_interval") or {})
    entries = (retirement.get("retirement") or {}).get("entries") or []
    workload = (retirement.get("workload_measurement") or {}).get("retired_interval") or {}
    long_entries = disp.get("long_entries_not_run") or []
    return {
        "schema": "contabench.generated_staleness_coverage_boundary.v1",
        "what_this_is": (
            "A machine-readable coverage-boundary record for the generated-staleness audit. "
            "It closes hand-written-prose surveillance only in a scoped, reversible, current-tree "
            "byte-identity sense for exactly the measured documentation outputs, and it makes the "
            "retired commit-chain interval a permanent limitation rather than evidence. It runs no "
            "owning check, alters no output, reconstructs no history, reviews no prose semantically, "
            "and validates no current head."
        ),
        "decision": decision,
        "handwritten_prose_surveillance": {
            "disposition": "scoped_current_tree_byte_surveillance_closed_reversibly",
            "documents": len(rows),
            "scope": rows,
            "scope_is_exactly_the_measured_outside_block_probe_outputs": True,
            "byte_surveillance_closed_for_current_tree": True,
            "semantic_correctness_closed": False,
            "fixed_endpoint_probe_results_reversed": False,
            "owning_generated_output_checks_now_digest_prose": False,
            "retroactive_endpoint_coverage": False,
            "meaning": (
                "an unaccompanied change to bytes outside complete generated blocks makes this "
                "artifact stale; regeneration is the explicit acknowledgement control. This is a "
                "tripwire over bytes, not a judgment that the prose is correct"
            ),
        },
        "retired_unread_history": {
            "disposition": "permanently_unread_not_coverage",
            "permanent_limitation": True,
            "entries": entries,
            "history_interval": interval,
            "commits": workload.get("commits"),
            "entry_commit_rows": workload.get("entry_commit_rows"),
            "distinct_key_check_executions": workload.get("distinct_key_check_executions"),
            "long_entry_distinct_key_check_executions": workload.get(
                "long_entry_distinct_key_check_executions"
            ),
            "non_long_distinct_key_check_executions": workload.get(
                "non_long_distinct_key_check_executions"
            ),
            "prior_disposition": unread.get("state"),
            "rows_remain_labelled": "retired_unread_not_evidence",
            "missingness_preserved": True,
            "interval_was_executed_as_history": False,
            "commit_chain_state_inferred": False,
            "workload_counts_are_outcomes": False,
            "erased_or_rewritten": False,
            "meaning": (
                "the project permanently accepts this exact missing interval as a disclosed "
                "limitation of the generated-staleness evidence base; no pass, failure, current "
                "state or repair is inferred for it"
            ),
        },
        "residual_boundaries_not_closed": {
            "long_endpoint_entries_remain_unmeasured": [
                row.get("entry") for row in long_entries
            ],
            "supplementary_trace_remains_endpoint_only_not_history": True,
            "targeted_generated_content_controls_remain_fixed_endpoint_measurements": True,
            "merge_staleness_audit_is_not_enforced_on_a_branch": True,
            "integration_recording_unit_remains_an_operator_question": True,
            "semantic_truth_of_handwritten_prose": False,
        },
        "controls": {
            "scope_is_derived_from_the_committed_retirement_record": True,
            "the_exact_decision_declaration_lines_are_required": True,
            "prose_closure_is_byte_identity_not_semantic_validation": True,
            "prose_closure_is_current_tree_and_reversible_not_retroactive": True,
            "original_unnoticed_endpoint_probes_remain_historical_facts": True,
            "retired_interval_is_permanently_limited_not_closed_as_coverage": True,
            "unread_interval_counts_remain_work_not_done": True,
            "no_long_entry_is_driven_by_this_control": True,
            "no_check_is_run_by_writing_or_checking_this_file": True,
            "no_test_frozen_item_model_probe_network_or_secret_is_involved": True,
        },
    }


def coverage_boundary_block(doc: dict) -> str:
    prose = doc.get("handwritten_prose_surveillance") or {}
    unread = doc.get("retired_unread_history") or {}
    residual = doc.get("residual_boundaries_not_closed") or {}
    lines = [
        "D264 adds a scoped coverage boundary, not new measurement evidence. Hand-written prose "
        f"surveillance is closed only as current-tree byte identity for {prose.get('documents')} "
        "documentation outputs whose fixed-endpoint probes lay outside generated blocks. The "
        "control hashes prose segments by their neighbouring generated-block names; it does not "
        "review the prose semantically, rewrite the owning checks, reverse the unnoticed endpoint "
        "probes, or reach back to the fixed endpoint.",
        "",
        "The retired first-parent interval is now a machine-explicit permanent limitation: "
        f"{len(unread.get('entries') or [])} entries, {unread.get('commits')} commits, "
        f"{unread.get('entry_commit_rows')} entry/commit rows and "
        f"{unread.get('distinct_key_check_executions')} distinct keys remain workload not done. "
        "The interval was not executed as a history, no state is inferred, and this is not "
        "coverage closure.",
    ]
    long_entries = residual.get("long_endpoint_entries_remain_unmeasured") or []
    if long_entries:
        lines += [
            "",
            "Still not closed: " + ", ".join(f"`{x}`" for x in long_entries)
            + " remains unmeasured at the endpoint; the merge audit is not self-enforcing on a "
            "branch; and the integration recording unit remains an operator question.",
        ]
    return "\n".join(lines) + "\n"


def coverage_boundary_problems(repo: Path) -> list[str]:
    """Whether the coverage-boundary artifact is exact and its claims remain narrow."""
    path = repo / COVERAGE_BOUNDARY_REL
    problems: list[str] = []
    if not path.exists():
        return [
            f"{COVERAGE_BOUNDARY_REL}: not in the tree; run make generated-staleness-coverage-boundary"
        ]
    try:
        committed = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"{COVERAGE_BOUNDARY_REL}: not JSON: {exc}"]
    try:
        expected_doc = coverage_boundary_document(repo)
    except MapError as exc:
        problems.append(str(exc))
    else:
        if committed.get("schema") != "contabench.generated_staleness_coverage_boundary.v1":
            problems.append(f"{COVERAGE_BOUNDARY_REL}: schema is not the coverage-boundary schema")
        prose = committed.get("handwritten_prose_surveillance") or {}
        unread = committed.get("retired_unread_history") or {}
        if prose.get("disposition") != "scoped_current_tree_byte_surveillance_closed_reversibly":
            problems.append(f"{COVERAGE_BOUNDARY_REL}: prose disposition is not the scoped reversible byte control")
        if prose.get("byte_surveillance_closed_for_current_tree") is not True:
            problems.append(f"{COVERAGE_BOUNDARY_REL}: does not carry the scoped current-tree byte closure")
        if prose.get("semantic_correctness_closed") is not False:
            problems.append(f"{COVERAGE_BOUNDARY_REL}: claims semantic prose closure")
        if prose.get("retroactive_endpoint_coverage") is not False:
            problems.append(f"{COVERAGE_BOUNDARY_REL}: claims retroactive endpoint coverage")
        if prose.get("owning_generated_output_checks_now_digest_prose") is not False:
            problems.append(f"{COVERAGE_BOUNDARY_REL}: claims the owning checks were rewritten")
        if unread.get("disposition") != "permanently_unread_not_coverage":
            problems.append(f"{COVERAGE_BOUNDARY_REL}: unread-history disposition is not the permanent limitation")
        for field, wanted in (
            ("permanent_limitation", True),
            ("missingness_preserved", True),
            ("interval_was_executed_as_history", False),
            ("commit_chain_state_inferred", False),
            ("workload_counts_are_outcomes", False),
            ("erased_or_rewritten", False),
        ):
            if unread.get(field) is not wanted:
                problems.append(f"{COVERAGE_BOUNDARY_REL}: unread-history field {field} is not {wanted}")
        if unread.get("rows_remain_labelled") != "retired_unread_not_evidence":
            problems.append(f"{COVERAGE_BOUNDARY_REL}: unread rows are not kept under their retired label")
        rows = prose.get("scope") or []
        for row in rows:
            label = f"{row.get('entry')}: {row.get('output')}"
            surveillance = row.get("current_tree_surveillance") or {}
            if surveillance.get("byte_identity_required_outside_generated_blocks") is not True:
                problems.append(f"{COVERAGE_BOUNDARY_REL}: {label} lacks byte-identity surveillance")
            if surveillance.get("semantic_review") is not False:
                problems.append(f"{COVERAGE_BOUNDARY_REL}: {label} claims semantic review")
            segments = surveillance.get("prose_segments") or []
            if not segments or any(
                not re.fullmatch(r"[0-9a-f]{64}", str(segment.get("sha256", "")))
                for segment in segments
            ):
                problems.append(f"{COVERAGE_BOUNDARY_REL}: {label} has no complete prose-segment hashes")
            probe = row.get("fixed_endpoint_probe") or {}
            if probe.get("noticed") is not False or probe.get("historical_fact_not_reversed") is not True:
                problems.append(f"{COVERAGE_BOUNDARY_REL}: {label} does not preserve the endpoint probe fact")
        if path.read_text(encoding="utf-8") != render_json(expected_doc):
            problems.append(
                f"{COVERAGE_BOUNDARY_REL}: not what this tree gives; run make generated-staleness-coverage-boundary"
            )
    return problems


def measured_control_gap_disposition(
    repo: Path,
    supp: dict | None,
    endpoint: str,
    scoped: list[str],
    per_workload: dict[str, dict],
    per_retired: dict[str, dict],
) -> dict | None:
    """Bind the measured control gaps of the supplementary trace without rerunning a check.

    The supplementary trace already measured whether one altered byte was noticed.  This
    disposition adds only positional and accounting facts: where that byte lay in the endpoint
    file, which entries were not run because they are long, and what the git-only workload
    counts of the retired interval mean.  It does not turn a miss into a pass, a pass into
    coverage of generated bytes, or workload into a state.
    """
    if not supp:
        return None
    rows_out = []
    for row in (supp.get("trace") or {}).get("rows", []):
        for control in row.get("output_altered", []):
            if control.get("noticed"):
                continue
            out = control.get("output")
            position = control.get("byte_altered_at")
            data = _bytes_at_commit(repo, endpoint, out) if isinstance(out, str) else None
            detail = {
                "entry": row.get("id"),
                "output": out,
                "byte_altered_at": position,
                "rc": control.get("rc"),
                "noticed": False,
                "output_kind": "markdown_document" if isinstance(out, str) and out.endswith(".md") else "other_output",
            }
            if data is not None and isinstance(position, int) and 0 <= position < len(data):
                spans = generated_block_spans(data)
                relation, span_name = byte_position_in_generated_spans(data, position, spans)
                line = data.count(b"\n", 0, position) + 1
                line_start = data.rfind(b"\n", 0, position) + 1
                original = data[position]
                altered = (
                    48 + (original - 48 + 1) % 10
                    if 48 <= original <= 57
                    else (120 if original == 32 else 32)
                )
                detail.update({
                    "output_sha256_at_endpoint": hashlib.sha256(data).hexdigest(),
                    "output_bytes_at_endpoint": len(data),
                    "line_at_endpoint": line,
                    "column_at_endpoint": position - line_start + 1,
                    "original_byte_ascii": chr(original) if 32 <= original <= 126 else None,
                    "altered_byte_ascii": chr(altered) if 32 <= altered <= 126 else None,
                    "generated_block_spans": spans,
                    "position_relative_to_generated_blocks": relation,
                    "generated_block_name": span_name,
                    "inside_a_generated_block": relation == "inside_generated_block",
                })
                if detail["output_kind"] == "markdown_document" and relation != "inside_generated_block":
                    detail["gap_class"] = "whole_file_probe_outside_generated_spans"
                    detail["bounded_meaning"] = (
                        "the measured alteration touched bytes outside every generated block of "
                        "the document; standing alone, the unnoticed result is evidence about "
                        "whole-file prose surveillance only, not evidence either way about "
                        "whether generated-block bytes are held"
                    )
                    detail["residual_gap"] = (
                        "hand-written prose in a file the map calls an output can move without "
                        "the owning generated-output check noticing, and the probe did not test "
                        "a byte inside the generated block"
                    )
                    detail["closure_condition"] = (
                        "prose surveillance can be closed only by an explicit byte-digest or "
                        "owning-check control, or accepted as out of scope by a dated decision; "
                        "D264 chooses scoped current-tree byte surveillance. Generated-content "
                        "byte sensitivity is a separate measurement and neither reverses nor "
                        "performs that prose control"
                    )
                elif detail["output_kind"] == "markdown_document":
                    detail["gap_class"] = "generated_span_probe_not_noticed"
                    detail["bounded_meaning"] = (
                        "the measured alteration touched a generated block and was not noticed; "
                        "this is a direct generated-output control failure"
                    )
                    detail["residual_gap"] = "the generated block is not held against this alteration"
                    detail["closure_condition"] = (
                        "repair the owning check or narrow the declared output; this disposition "
                        "changes neither"
                    )
                else:
                    detail["gap_class"] = "non_documentation_probe_not_noticed"
                    detail["bounded_meaning"] = (
                        "the output is not a markdown document, so generated-block position does "
                        "not bound the miss"
                    )
                    detail["residual_gap"] = "the owning check did not notice the altered output byte"
                    detail["closure_condition"] = (
                        "inspect the owning check and output contract; this disposition changes neither"
                    )
            else:
                detail.update({
                    "position_relative_to_generated_blocks": "output_unreadable_or_position_outside_file",
                    "inside_a_generated_block": None,
                    "gap_class": "unclassifiable_probe_not_noticed",
                    "bounded_meaning": "the endpoint bytes or alteration position cannot be read exactly",
                    "residual_gap": "the owning check did not notice the altered output byte",
                    "closure_condition": "inspect the endpoint bytes and owning check; nothing is closed here",
                })
            rows_out.append(detail)
    documentation_rows = [r for r in rows_out if r["output_kind"] == "markdown_document"]
    inside = [r for r in documentation_rows if r.get("inside_a_generated_block") is True]
    outside = [r for r in documentation_rows if r.get("inside_a_generated_block") is False]
    long_rows = []
    trace_rows = {r.get("id"): r for r in (supp.get("trace") or {}).get("rows", [])}
    for ident in (supp.get("trace") or {}).get("entries_not_run_because_long", []):
        row = trace_rows.get(ident, {})
        long_rows.append({
            "entry": ident,
            "endpoint_trace_state": row.get("state"),
            "output_alteration_controls_at_endpoint": len(row.get("output_altered", [])),
            "fixed_interval_key_executions_under_inheritance": (
                per_workload.get(ident, {}).get("check_executions_under_key_inheritance")
            ),
            "retired_interval_key_executions_under_inheritance": (
                per_retired.get(ident, {}).get("check_executions_under_key_inheritance")
            ),
            "bounded_meaning": (
                "no endpoint check state and no output-alteration control exists for this entry; "
                "the key counts are workload units an audit would have had to execute, not "
                "executions and not outcomes"
            ),
            "closure_condition": (
                "only the scoped supplementary trace run with --long at the fixed endpoint, or "
                "an explicitly authorized heavy-evidence pass measuring that same endpoint, can "
                "close the endpoint-trace gap; running the owning long generated check on a "
                "later tree is not that measurement, static consistency of the committed "
                "artifact is not either measurement, and neither one reads the retired interval"
            ),
        })
    return {
        "schema": "contabench.generated_staleness_control_gap_disposition.v1",
        "what_this_is": (
            "A positional and accounting disposition of control gaps already measured by the "
            "supplementary endpoint trace and the git-only retirement workload measurement. It "
            "runs no check, alters no output and reads no additional commit chain. It bounds what "
            "the gaps mean; it does not erase them, pass them or convert them into coverage."
        ),
        "endpoint": endpoint,
        "documentation_output_alterations_not_noticed": rows_out,
        "documentation_output_summary": {
            "documentation_outputs_not_noticed": len(documentation_rows),
            "probes_inside_generated_blocks": len(inside),
            "probes_outside_generated_blocks": len(outside),
            "probes_before_first_generated_block": len([
                r for r in documentation_rows
                if r.get("position_relative_to_generated_blocks") == "before_first_generated_block"
            ]),
            "whole_file_prose_surveillance_endpoint_misses": len([
                r for r in documentation_rows if r.get("gap_class") == "whole_file_probe_outside_generated_spans"
            ]),
            "current_tree_prose_byte_surveillance": (
                "scoped separately by the D264 coverage boundary; this disposition remains a "
                "fixed-endpoint positional measurement and does not itself close or keep open that control"
            ),
            "generated_block_control_failures": len(inside),
            "no_gap_is_erased_or_passed": True,
        },
        "long_entries_not_run": long_rows,
        "unread_history_disposition": {
            "state": "bounded_unread_by_open_retirement_not_closed_as_coverage",
            "entries": len(scoped),
            "commits": None,
            "entry_commit_rows": None,
            "distinct_key_check_executions": None,
            "bounded_meaning": (
                "the retired interval was not executed as a history; the workload counts measure "
                "work not done under key inheritance and are not states"
            ),
            "closure_condition": (
                "D264 replaces the open retirement boundary with a machine-explicit permanent "
                "limitation for project closure; only a later dated reversal or replacement can "
                "move that boundary, and any actual post hoc history would still be new measurement "
                "rather than something this disposition performed"
            ),
        },
    }


def retirement_document(repo: Path) -> dict:
    """The open retirement record: exact missing history scope, actual supplementary trace
    coverage at the endpoint, and the immutable git-only workload facts. It never says the
    unread history was read."""
    gmap = load_map(repo)
    spec = retirement_spec(gmap)
    scoped = retirement_entries(gmap)
    cache_key = tuple(
        hashlib.sha256((repo / rel).read_bytes()).hexdigest() if (repo / rel).exists() else "-"
        for rel in (MAP_REL, HISTORY_REL, TRACE_REL, SUPP_TRACE_REL, TARGETED_BLOCK_REL, "DECISIONS.md")
    )
    if cache_key in _RETIREMENT_DOCUMENT_CACHE:
        return _RETIREMENT_DOCUMENT_CACHE[cache_key]
    by_id = {e["id"]: e for e in gmap["entries"]}
    missing_ids = [i for i in scoped if i not in by_id]
    if missing_ids:
        raise MapError("record retirement scope names no entry of the map: " + ", ".join(missing_ids))
    interval = spec.get("history_interval") or {}
    start, end = interval.get("start"), interval.get("end")
    workload_end = spec.get("workload_interval_end")
    if not (start and end and workload_end):
        raise MapError(f"{MAP_REL}: record_retirement lacks start, end or workload_interval_end")
    coverage = record_coverage(repo, gmap)
    supp_path = repo / SUPP_TRACE_REL
    supp = json.loads(supp_path.read_text(encoding="utf-8")) if supp_path.exists() else None
    trace_rows = {r["id"]: r for r in ((supp or {}).get("trace") or {}).get("rows", [])}
    full_rows = _interval_commit_rows(repo, start, end)
    full_index = {row["commit"]: i for i, row in enumerate(full_rows)}
    workload_sha = _git(repo, "rev-parse", workload_end).strip()
    if workload_sha not in full_index:
        raise MapError("record_retirement.workload_interval_end is not inside the retired interval")
    workload_rows = full_rows[: full_index[workload_sha] + 1]
    workload_summary, per_workload = _interval_measurement(
        repo, start, workload_sha, scoped, by_id,
        spec.get("workload_interval_basis") or "immutable workload measurement endpoint",
        workload_rows,
    )
    retired_summary, per_retired = _interval_measurement(
        repo, start, end, scoped, by_id,
        spec.get("history_interval", {}).get("basis") or "immutable retired-history endpoint",
        full_rows,
    )
    rows = []
    for ident in scoped:
        entry = by_id[ident]
        tr = trace_rows.get(ident)
        rows.append({
            "id": ident,
            "check": entry["check"],
            "outputs": entry["outputs"],
            "run_record": bool(entry.get("run_record")),
            "reads_history": bool(entry.get("reads_history")),
            "long": bool(entry.get("long")),
            "history_coverage_on_retired_interval": "retired_unread_not_evidence",
            "original_history_record": "absent",
            "original_trace_record": "absent",
            "supplementary_trace_at_endpoint": (
                {"state": tr.get("state"), "output_controls": len(tr.get("output_altered", []))}
                if tr else "absent"
            ),
            "fixed_interval": per_workload[ident],
            "retired_interval": per_retired[ident],
            "not_evidence": (
                "the retired interval was not executed as a history; the endpoint trace says "
                "only what it measured there and nothing about earlier commits"
            ),
        })
    supp_sha = hashlib.sha256(supp_path.read_bytes()).hexdigest() if supp_path.exists() else None
    targeted_path = repo / TARGETED_BLOCK_REL
    targeted = (
        json.loads(targeted_path.read_text(encoding="utf-8")) if targeted_path.exists() else None
    )
    targeted_sha = hashlib.sha256(targeted_path.read_bytes()).hexdigest() if targeted else None
    gap_disposition = measured_control_gap_disposition(
        repo, supp, end, scoped, per_workload, per_retired
    )
    if gap_disposition is not None:
        unread = gap_disposition["unread_history_disposition"]
        unread.update({
            "commits": retired_summary.get("commits"),
            "entry_commit_rows": retired_summary.get("entry_commit_rows"),
            "distinct_key_check_executions": retired_summary.get("distinct_key_check_executions"),
            "long_entry_distinct_key_check_executions": retired_summary.get(
                "long_entry_distinct_key_check_executions"
            ),
            "non_long_distinct_key_check_executions": retired_summary.get(
                "non_long_distinct_key_check_executions"
            ),
        })
    boundary_decision = coverage_boundary_decision(repo)
    doc = {
        "schema": "contabench.generated_record_retirement.v1",
        "what_this_is": (
            "An openly scoped retirement of commit-chain history coverage for exactly the "
            "entries named in the hand-written map, together with supplementary endpoint trace "
            "coverage produced by the ordinary traced audit. The unread interval remains "
            "explicitly unread: this artifact preserves the missing coverage as a limitation "
            "rather than erasing it or converting presence into a state. Prospectively the "
            "unchanged merge audit remains part of integration-step, and the strict record "
            "reader requires primary or supplementary trace coverage for every map entry."
        ),
        "map": {"path": MAP_REL, "sha256": map_sha(repo)},
        "retirement": {
            "entries": scoped,
            "history_interval": interval,
            "workload_interval_end": workload_end,
            "supplementary_trace": {
                "path": SUPP_TRACE_REL,
                "sha256": supp_sha,
                "endpoint": end,
                "not_history": True,
            },
            "reason": spec.get("reason"),
        },
        "entries": rows,
        "records": [coverage[HISTORY_REL], coverage[TRACE_REL]],
        "workload_measurement": {
            "fixed_interval": workload_summary,
            "retired_interval": retired_summary,
        },
        "supplementary_trace_summary": (
            {
                "entries": supp["trace"]["entries"],
                "check_runs": supp["trace"]["check_runs"],
                "entries_current": supp["trace"]["entries_current"],
                "entries_failing": supp["trace"]["entries_failing"],
                "entries_not_run_because_long": supp["trace"]["entries_not_run_because_long"],
                "outputs_altered": supp["trace"]["outputs_altered"],
                "outputs_altered_and_noticed": supp["trace"]["outputs_altered_and_noticed"],
                "outputs_altered_and_not_noticed": supp["trace"]["outputs_altered_and_not_noticed"],
                "entries_with_undeclared_reads": supp["trace"]["entries_with_undeclared_reads"],
            }
            if supp else None
        ),
        "measured_control_gap_disposition": gap_disposition,
        "coverage_boundary_decision": boundary_decision,
        "permanent_limitations": {
            "handwritten_prose_surveillance": {
                "disposition": "scoped_current_tree_byte_surveillance_closed_reversibly",
                "artifact": COVERAGE_BOUNDARY_REL,
                "semantic_correctness_closed": False,
                "retroactive_endpoint_coverage": False,
                "owning_checks_rewritten": False,
            },
            "retired_unread_history": {
                "disposition": "permanently_unread_not_coverage",
                "artifact": COVERAGE_BOUNDARY_REL,
                "missingness_preserved": True,
                "interval_was_executed_as_history": False,
                "commit_chain_state_inferred": False,
            },
        },
        "targeted_generated_block_control_summary": (
            {
                "path": TARGETED_BLOCK_REL,
                "sha256": targeted_sha,
                "endpoint": targeted.get("endpoint"),
                "controls": targeted.get("controls"),
                "controls_noticed": targeted.get("controls_noticed"),
                "all_controls_noticed": targeted.get("all_controls_noticed"),
                "whole_file_prose_surveillance_closed": targeted.get(
                    "whole_file_prose_surveillance_closed"
                ),
                "entries_with_undeclared_reads": targeted.get("entries_with_undeclared_reads"),
                "entries_that_wrote_in_the_tree": targeted.get("entries_that_wrote_in_the_tree"),
            }
            if targeted else None
        ),
        "controls": {
            "scope_is_frozen_in_the_hand_written_map": True,
            "scope_is_anchored_in_tests": True,
            "original_records_must_still_lack_the_scoped_entries": True,
            "supplementary_trace_must_cover_exactly_the_scope_at_the_fixed_endpoint": True,
            "supplementary_trace_uses_the_same_traced_check_and_output_alteration_machinery": True,
            "supplementary_trace_is_not_accepted_as_history": True,
            "retired_history_remains_labelled_unread_not_evidence": True,
            "a_future_entry_cannot_join_the_retirement_silently": True,
            "integration_step_keeps_the_merge_staleness_audit_by_default": True,
            "long_entries_remain_explicitly_unrun_unless_the_trace_is_run_with_long": True,
            "measured_control_gaps_are_positionally_bounded_not_erased": True,
            "documentation_probe_positions_are_measured_against_generated_blocks": True,
            "targeted_generated_content_controls_do_not_close_prose_surveillance": True,
            "handwritten_prose_byte_surveillance_is_scoped_current_tree_not_semantic": True,
            "retired_unread_history_is_permanent_limitation_not_coverage": True,
            "long_entry_key_counts_are_workload_not_executions": True,
            "no_current_failing_or_repaired_state_is_inferred_for_the_retired_interval": True,
        },
    }
    _RETIREMENT_DOCUMENT_CACHE[cache_key] = doc
    return doc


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
    scoped = debt_scope_entries(gmap) or retirement_entries(gmap)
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


def supplementary_trace_problems(repo: Path, gmap: dict) -> list[str]:
    """Structural controls of the scoped supplementary trace; reruns no check."""
    problems: list[str] = []
    scoped = retirement_entries(gmap)
    spec = retirement_spec(gmap)
    end = (spec.get("history_interval") or {}).get("end")
    path = repo / SUPP_TRACE_REL
    if not path.exists():
        return [f"{SUPP_TRACE_REL}: not in the tree; the scoped endpoint trace is missing"]
    try:
        outer = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"{SUPP_TRACE_REL}: not JSON: {exc}"]
    if outer.get("schema") != "contabench.generated_file_trace_supplementary.v1":
        problems.append(f"{SUPP_TRACE_REL}: schema is not the supplementary trace schema")
    if outer.get("not_history") is not True:
        problems.append(f"{SUPP_TRACE_REL}: does not say that it is not history")
    if outer.get("scope") != scoped:
        problems.append(f"{SUPP_TRACE_REL}: scope is not exactly the hand-written retirement scope")
    if end and outer.get("endpoint") != end:
        problems.append(f"{SUPP_TRACE_REL}: endpoint is not the fixed retired-interval end")
    inner = outer.get("trace") or {}
    if inner.get("schema") != "contabench.generated_file_trace.v1":
        problems.append(f"{SUPP_TRACE_REL}: inner record is not the ordinary trace schema")
    rows = inner.get("rows") or []
    ids = [r.get("id") for r in rows]
    if ids != scoped:
        problems.append(
            f"{SUPP_TRACE_REL}: rows are not exactly the retirement scope in scope order"
        )
    if inner.get("entries") != len(scoped):
        problems.append(f"{SUPP_TRACE_REL}: inner entry count is not the scope size")
    if end:
        if inner.get("commit") != end:
            problems.append(f"{SUPP_TRACE_REL}: inner trace commit is not the fixed endpoint")
        at_commit = map_sha_at_commit(repo, end)
        recorded = (inner.get("map") or {}).get("sha256")
        if at_commit and recorded != at_commit:
            problems.append(
                f"{SUPP_TRACE_REL}: inner trace was not read with the map bytes of its endpoint"
            )
        if outer.get("map_sha256_at_endpoint") != at_commit:
            problems.append(f"{SUPP_TRACE_REL}: outer endpoint map hash is wrong")
    if inner.get("entries_with_undeclared_reads"):
        problems.append(
            f"{SUPP_TRACE_REL}: undeclared reads are present: "
            + ", ".join(inner["entries_with_undeclared_reads"])
        )
    # The primary trace records one-byte output controls but does not make an unnoticed
    # control a coverage failure. The supplementary control keeps that discipline exactly:
    # unnoticed controls remain disclosed in the artifact and the retirement summary, while
    # the added coverage controls above (exact scope, endpoint, reads, writes and state) are
    # not weakened. Treating them as passed would launder a measured control gap; refusing
    # them here would be stricter than the primary record but is not what this lane claims.
    altered = [c for r in rows for c in r.get("output_altered", [])]
    if inner.get("outputs_altered") != len(altered):
        problems.append(f"{SUPP_TRACE_REL}: output-alteration count does not match its rows")
    noticed = len([c for c in altered if c.get("noticed")])
    if inner.get("outputs_altered_and_noticed") != noticed:
        problems.append(f"{SUPP_TRACE_REL}: noticed-output count does not match its rows")
    listed = [
        f"{r.get('id')}: {c.get('output')}" for r in rows for c in r.get("output_altered", [])
        if not c.get("noticed")
    ]
    if inner.get("outputs_altered_and_not_noticed") != listed:
        problems.append(f"{SUPP_TRACE_REL}: unnoticed-output list does not match its rows")
    by_id = {e["id"]: e for e in gmap["entries"]}
    blobs = tree_blobs(repo, end) if re.fullmatch(r"[0-9a-f]{40}", str(end or "")) else {}
    for row in rows:
        ident = row.get("id")
        entry = by_id.get(ident)
        if not entry:
            continue
        if row.get("wrote_in_tree"):
            problems.append(f"{SUPP_TRACE_REL}: {ident} wrote tracked files in the scratch tree")
        if entry.get("long") and row.get("state") == "not_run_long":
            continue
        if row.get("state") != "current":
            problems.append(
                f"{SUPP_TRACE_REL}: {ident} is {row.get('state')} at the endpoint; the "
                "retirement accepts only a current non-long entry or an explicitly unrun long entry"
            )
            continue
        controls = {c.get("output"): c for c in row.get("output_altered", [])}
        for out in entry["outputs"]:
            if out not in blobs:
                continue
            control = controls.get(out)
            if control is None:
                problems.append(f"{SUPP_TRACE_REL}: {ident} has no alteration control for {out}")
    return problems


def retirement_problems(repo: Path) -> list[str]:
    """Whether the open retirement is exact, scoped and not laundering missing history."""
    problems: list[str] = []
    gmap = load_map(repo)
    spec = retirement_spec(gmap)
    if not isinstance(spec, dict) or not spec:
        return [f"{MAP_REL}: no record_retirement object"]
    if spec.get("schema") != "contabench.generated_record_retirement_spec.v1":
        problems.append(f"{MAP_REL}: record_retirement has a schema this control does not know")
    scoped = retirement_entries(gmap)
    if not scoped or not all(isinstance(i, str) for i in scoped):
        problems.append(f"{MAP_REL}: record_retirement.entries is not a nonempty list of ids")
    if len(set(scoped)) != len(scoped):
        problems.append(f"{MAP_REL}: record_retirement names an entry twice")
    known = {e["id"] for e in gmap["entries"]}
    unknown = [i for i in scoped if i not in known]
    if unknown:
        problems.append(f"{MAP_REL}: record_retirement names no entry of the map: {', '.join(unknown)}")
    interval = spec.get("history_interval") or {}
    for field in ("start", "end"):
        if not re.fullmatch(r"[0-9a-f]{40}", str(interval.get(field, ""))):
            problems.append(f"{MAP_REL}: record_retirement history_interval.{field} is not a full commit id")
    if not re.fullmatch(r"[0-9a-f]{40}", str(spec.get("workload_interval_end", ""))):
        problems.append(f"{MAP_REL}: record_retirement.workload_interval_end is not a full commit id")
    if len((spec.get("reason") or "").strip()) < 12:
        problems.append(f"{MAP_REL}: record_retirement carries no reason")
    if spec.get("missing_history_is_coverage") is not False:
        problems.append(f"{MAP_REL}: record_retirement does not deny that missing history is coverage")
    supp_spec = spec.get("supplementary_trace") or {}
    if supp_spec.get("path") != SUPP_TRACE_REL:
        problems.append(f"{MAP_REL}: record_retirement supplementary path is not {SUPP_TRACE_REL}")
    if supp_spec.get("commit") != interval.get("end"):
        problems.append(f"{MAP_REL}: record_retirement supplementary commit is not the interval end")
    coverage = record_coverage(repo, gmap)
    for rel in (HISTORY_REL, TRACE_REL):
        row = coverage[rel]
        if not row["exists"]:
            problems.append(f"{rel}: not in the tree")
        elif row["missing_entries"] != scoped:
            problems.append(
                f"{rel}: original missing entries are not exactly the retirement scope; "
                f"missing: {', '.join(row['missing_entries']) or 'none'}"
            )
    problems.extend(supplementary_trace_problems(repo, gmap))
    problems.extend(targeted_block_control_problems(repo))
    problems.extend(coverage_boundary_problems(repo))
    rules = makefile_targets((repo / "Makefile").read_text(encoding="utf-8"))
    step = rules.get("integration-step", "")
    if not step:
        problems.append("Makefile: integration-step is missing")
    elif "--no-staleness" in step:
        problems.append("Makefile: integration-step disables the generated-staleness audit")
    gate_text = (repo / "scripts" / "integration_gate.py").read_text(encoding="utf-8")
    if "--no-staleness" in gate_text:
        problems.append("scripts/integration_gate.py: step still offers a staleness bypass")
    try:
        expected = render_json(retirement_document(repo))
    except (MapError, RuntimeError) as exc:
        problems.append(str(exc))
    else:
        path = repo / RETIREMENT_REL
        if not path.exists():
            problems.append(f"{RETIREMENT_REL}: not in the tree; run make generated-staleness-retirement")
        elif path.read_text(encoding="utf-8") != expected:
            problems.append(
                f"{RETIREMENT_REL}: not what this tree gives; run make generated-staleness-retirement"
            )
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
    if not problems:
        print("the primary records, the controlled supplementary trace and the open retirement "
              "cover every map entry under the strict reader; retired history remains labelled "
              "unread, and no check was run again")
    return 1 if problems else 0


def cmd_supplementary_trace(args) -> int:
    gmap = load_map(ROOT)
    try:
        doc = supplementary_trace_document(
            ROOT, gmap, args.commit, args.python, args.timeout, _log, args.long
        )
    except MapError as exc:
        print(exc)
        return 1
    text = render_json(doc)
    if args.write:
        (ROOT / SUPP_TRACE_REL).write_text(text, encoding="utf-8")
        print(f"wrote {SUPP_TRACE_REL}: {len(doc['scope'])} scoped entries at "
              f"{doc['endpoint'][:12]}; not history")
    else:
        print(text, end="")
    inner = doc["trace"]
    bad = inner["outputs_altered_and_not_noticed"] or inner["entries_with_undeclared_reads"]
    return 2 if bad else 0


def cmd_targeted_block_controls(args) -> int:
    try:
        doc = targeted_generated_block_controls(ROOT, args.python, args.timeout, _log)
    except (MapError, RuntimeError) as exc:
        print(exc)
        return 1
    text = render_json(doc)
    if args.write:
        (ROOT / TARGETED_BLOCK_REL).write_text(text, encoding="utf-8")
        print(
            f"wrote {TARGETED_BLOCK_REL}: {doc['controls_noticed']} of {doc['controls']} "
            "targeted generated-content controls noticed; prose surveillance is outside this measurement"
        )
    else:
        print(text, end="")
    bad = (
        not doc["all_controls_noticed"]
        or doc["entries_with_undeclared_reads"]
        or doc["entries_that_wrote_in_the_tree"]
    )
    return 2 if bad else 0


def cmd_targeted_block_controls_check(args) -> int:
    problems = targeted_block_control_problems(ROOT)
    for p in problems:
        print(p)
    if not problems:
        print(
            f"{TARGETED_BLOCK_REL}: targeted generated-content controls are exactly scoped, "
            "noticed, and do not themselves close hand-written-prose surveillance"
        )
    return 1 if problems else 0


def cmd_coverage_boundary(args) -> int:
    try:
        doc = coverage_boundary_document(ROOT)
    except MapError as exc:
        print(exc)
        return 1
    text = render_json(doc)
    if args.write:
        (ROOT / COVERAGE_BOUNDARY_REL).write_text(text, encoding="utf-8")
        (ROOT / DOC_REL).write_text(doc_with_blocks(ROOT), encoding="utf-8")
        print(
            f"wrote {COVERAGE_BOUNDARY_REL} and its block of {DOC_REL}: scoped prose byte "
            "surveillance plus permanent unread-history limitation; no check run"
        )
    else:
        print(text, end="")
    return 0


def cmd_coverage_boundary_check(args) -> int:
    problems = coverage_boundary_problems(ROOT)
    for p in problems:
        print(p)
    if not problems:
        print(
            f"{COVERAGE_BOUNDARY_REL}: scoped current-tree prose byte surveillance is exact; "
            "the retired interval is a permanent unread limitation, not coverage"
        )
    return 1 if problems else 0


def cmd_retirement(args) -> int:
    try:
        doc = retirement_document(ROOT)
    except MapError as exc:
        print(exc)
        return 1
    if args.write:
        (ROOT / RETIREMENT_REL).write_text(render_json(doc), encoding="utf-8")
        (ROOT / DOC_REL).write_text(doc_with_blocks(ROOT), encoding="utf-8")
        print(f"wrote {RETIREMENT_REL} and its block of {DOC_REL}: missing history remains "
              "labelled unread; no history check run")
    else:
        print(render_json(doc), end="")
    return 0


def cmd_retirement_check(args) -> int:
    problems = retirement_problems(ROOT)
    for p in problems:
        print(p)
    if not problems:
        print(f"{RETIREMENT_REL}: the open retirement is exact; missing history remains "
              "labelled unread and the supplementary endpoint trace is controlled")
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
    st = sub.add_parser("supplementary-trace")
    st.add_argument("--commit", required=True)
    st.add_argument("--write", action="store_true")
    st.set_defaults(fn=cmd_supplementary_trace)
    tb = sub.add_parser("targeted-block-controls")
    tb.add_argument("--write", action="store_true")
    tb.set_defaults(fn=cmd_targeted_block_controls)
    sub.add_parser("targeted-block-controls-check").set_defaults(fn=cmd_targeted_block_controls_check)
    cb = sub.add_parser("coverage-boundary")
    cb.add_argument("--write", action="store_true")
    cb.set_defaults(fn=cmd_coverage_boundary)
    sub.add_parser("coverage-boundary-check").set_defaults(fn=cmd_coverage_boundary_check)
    r = sub.add_parser("retirement")
    r.add_argument("--write", action="store_true")
    r.set_defaults(fn=cmd_retirement)
    sub.add_parser("retirement-check").set_defaults(fn=cmd_retirement_check)
    c = sub.add_parser("controls")
    c.add_argument("--write", action="store_true")
    c.set_defaults(fn=cmd_controls)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
