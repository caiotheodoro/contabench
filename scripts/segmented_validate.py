#!/usr/bin/env python3
"""A resumable, segmented validation receipt.

The wave-8 verifier could not finish one local pytest process before reporting. This runner is
the conservative answer to that operational problem: it reads the `validate` recipe of the
Makefile, runs every non-test step in the same order, and runs the test step as contiguous
segments of the pytest collection. Every segment is recorded before it starts, after it ends,
and again if a later resume finds it unfinished. A passing segment is never rerun inside the
same run; a failed segment is never laundered by retrying it. An interrupted attempt is marked
as interrupted and only that unfinished segment is retried. An explicit per-step/segment timeout
is incomplete evidence, never a validation failure; a dead runner can be harvested without
starting any validation process.

The receipt is deliberately **not** a `make validate` receipt and is not accepted by the push
gate. Segmentation changes process boundaries: interaction effects across segment boundaries are
not measured. The artifact is supplementary local evidence that every collected test node was
attempted with zero failed pytest processes. It does not weaken the exit condition.

Layout of a run directory:

- `run.json`: the durable receipt and resume state, atomically replaced after every recorded
  event. If the machine stops between segments, this file is already on disk and says exactly
  how far the run got.
- `collection.json`: the collected pytest node ids and their digest.
- `segments/NNNNNN.*`: node ids, wrapper, pytest output log, reporter events and state.
- `steps/<name>.log` for every non-test validation step.

Standard library only. No model call, no network, no `test_frozen` item beyond what the tree's
own committed validation steps already define; this runner does not add one.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "contabench.segmented_validate_receipt.v1"
DEFAULT_SEGMENT_SIZE = 25
TAIL_LINES = 20
RECEIPTS_ENV = "CONTABENCH_SEGMENTED_VALIDATE_RUNS"


class SegmentedError(RuntimeError):
    """An operational refusal; not a validation failure."""


class RunnerInterrupted(RuntimeError):
    """The runner itself was interrupted; the partial state is evidence, not a failure of pytest."""

    def __init__(self, signal_name: str) -> None:
        super().__init__(signal_name)
        self.signal_name = signal_name


class StepTimeout(RuntimeError):
    """The caller's explicit bound stopped a step or segment; not a validation failure."""

    def __init__(self, seconds: int) -> None:
        super().__init__(f"timeout after {seconds} seconds")
        self.seconds = seconds


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def render_json(doc: Any) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def write_json_atomic(path: Path, doc: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(render_json(doc))
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
        try:
            dirfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        except OSError:
            dirfd = None
        if dirfd is not None:
            try:
                os.fsync(dirfd)
            finally:
                os.close(dirfd)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_json(value: Any) -> str:
    return sha256_text(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def _git_env() -> dict[str, str]:
    return {
        k: v
        for k, v in os.environ.items()
        if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX")
    }


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
        env=_git_env(),
    )
    if out.returncode != 0:
        raise SegmentedError(f"git {' '.join(args)}: {out.stderr.strip()}")
    return out.stdout


def porcelain(repo: Path) -> str:
    return _git(repo, "status", "--porcelain", "--untracked-files=all")


def tool_path(given: str | None, name: str, python: str | None = None) -> str:
    if given:
        return str(Path(given).absolute()) if os.sep in given else (shutil.which(given) or given)
    if python:
        beside = Path(python).parent / name
        if beside.exists():
            return str(beside)
    local = ROOT / ".venv" / "bin" / name
    if local.exists():
        return str(local)
    return shutil.which(name) or name


class Tools:
    def __init__(
        self, python: str | None = None, pytest: str | None = None, ruff: str | None = None
    ) -> None:
        self.python = tool_path(python, "python3") if python else sys.executable
        self.pytest = tool_path(pytest, "pytest", self.python)
        self.ruff = tool_path(ruff, "ruff", self.python)

    def versions(self) -> dict[str, str]:
        def first_line(cmd: list[str]) -> str:
            try:
                out = subprocess.run(cmd, capture_output=True, text=True, check=False)
            except OSError as exc:
                return f"not runnable: {exc.__class__.__name__}"
            text = (out.stdout + out.stderr).strip()
            return text.splitlines()[0] if text else ""

        return {
            "python": first_line([self.python, "-V"]),
            "pytest": first_line([self.pytest, "--version"]),
            "ruff": first_line([self.ruff, "--version"]),
        }

    def paths(self) -> dict[str, str]:
        return {"python": self.python, "pytest": self.pytest, "ruff": self.ruff}


def require_make_compatible_paths(tools: Tools, run_dir: Path) -> None:
    """Make expands variables unquoted, so paths with whitespace cannot be passed safely."""
    bad = [
        str(p)
        for p in (tools.python, tools.pytest, tools.ruff, run_dir)
        if any(ch.isspace() for ch in str(p))
    ]
    if bad:
        raise SegmentedError(
            "paths passed through make must not contain whitespace: " + ", ".join(sorted(bad))
        )
    unsafe = [
        str(p)
        for p in (tools.python, tools.pytest, tools.ruff, run_dir)
        if not re.fullmatch(r"[A-Za-z0-9_./+@%=-]+", str(p))
    ]
    if unsafe:
        raise SegmentedError(
            "paths passed through make contain shell-sensitive characters: "
            + ", ".join(sorted(unsafe))
        )
    if len((tools.python + "\n").encode("utf-8")) > 127:
        raise SegmentedError("the Python path is too long for a generated-script shebang")


def target_recipe_text(makefile_text: str, target: str) -> list[str]:
    lines = makefile_text.splitlines()
    found = False
    recipe: list[str] = []
    for line in lines:
        if re.match(rf"^{re.escape(target)}:(?!=)", line):
            found = True
            continue
        if found:
            if line.startswith("\t"):
                recipe.append(line.strip())
            elif line.strip() == "":
                continue
            else:
                break
    if not found:
        raise SegmentedError(f"Makefile has no target `{target}`")
    return recipe


def target_recipe(makefile: Path, target: str) -> list[str]:
    return target_recipe_text(makefile.read_text(encoding="utf-8", errors="replace"), target)

EXACT_COVERAGE_TEST_RECIPE = [
    '@echo "pytest-execution: workers=$(PYTEST_WORKERS) dist=$(if $(filter-out 1,$(PYTEST_WORKERS)),loadfile,serial) exact_coverage_audit=$(PYTEST_EXACT_AUDIT) skip_composition_audit=$(PYTEST_SKIP_AUDIT)"; \\',
    'xml_file="$$(mktemp)"; \\',
    'pytest_rc=0; \\',
    'PYTHONPATH=src $(PYTEST) -q $(PYTEST_PARALLEL_ARGS) --junitxml="$$xml_file" || pytest_rc=$$?; \\',
    'audit_rc=0; \\',
    'if [ "$$pytest_rc" -eq 0 ] && [ "$(PYTEST_EXACT_AUDIT)" = "1" ]; then \\',
    '$(PYTHON) scripts/pytest_exact_coverage.py audit --pytest "$(PYTEST)" --junit "$$xml_file" || audit_rc=$$?; \\',
    'fi; \\',
    'if [ "$$pytest_rc" -eq 0 ] && [ "$(PYTEST_SKIP_AUDIT)" = "1" ]; then \\',
    'PYTHONPATH=src $(PYTHON) scripts/pytest_skip_composition.py audit --junit "$$xml_file" || audit_rc=$$?; \\',
    'fi; \\',
    'rm -f "$$xml_file"; \\',
    'if [ "$$pytest_rc" -ne 0 ]; then exit "$$pytest_rc"; fi; \\',
    'exit "$$audit_rc"',
]


def validate_plan(repo: Path, commit: str | None = None) -> dict[str, Any]:
    """The validate recipe of the recorded commit, refusing a shape this runner cannot reproduce."""
    if commit is None:
        text = (repo / "Makefile").read_text(encoding="utf-8", errors="replace")
    else:
        text = _git(repo, "show", f"{commit}:Makefile")
    recipe = target_recipe_text(text, "validate")
    steps: list[str] = []
    unsupported = []
    for line in recipe:
        m = re.fullmatch(r"\$\(MAKE\)\s+([A-Za-z0-9_-]+)", line)
        if m:
            steps.append(m.group(1))
        else:
            unsupported.append(line)
    if unsupported:
        raise SegmentedError(
            "the validate recipe is not a simple sequence of recursive make steps: "
            + "; ".join(unsupported)
        )
    if steps.count("test") != 1:
        raise SegmentedError("the validate recipe does not contain exactly one `$(MAKE) test` step")
    test_recipe = target_recipe_text(text, "test")
    if test_recipe == ["PYTHONPATH=src $(PYTEST) -q"]:
        canonical_test_recipe = test_recipe[0]
    elif test_recipe == EXACT_COVERAGE_TEST_RECIPE:
        # The hosted-throughput recipe wraps the same overridable pytest invocation in JUnit
        # exact-coverage accounting. The segmented runner disables that outer audit because
        # its passive reporter performs stricter per-segment node accounting already. The
        # comparison is exact: another shell shape is refused rather than reinterpreted.
        canonical_test_recipe = "PYTHONPATH=src $(PYTEST) -q"
    else:
        raise SegmentedError(
            "the test recipe is neither exactly `PYTHONPATH=src $(PYTEST) -q` nor the "
            "recognized exact-coverage wrapper; segmentation would not be the same invocation "
            "with an overridden pytest"
        )
    return {
        "steps": steps,
        "test_index": steps.index("test"),
        "test_recipe": canonical_test_recipe,
        "makefile_sha256": sha256_text(text),
    }


def clean_environment() -> dict[str, str]:
    env = {
        k: v
        for k, v in _git_env().items()
        if not k.startswith(("CONTABENCH_", "OPENCODE_", "PYTEST_"))
    }
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0", LC_ALL="C.UTF-8")
    for name in ("PYTHONPATH", "MAKEFLAGS", "MFLAGS", "MAKELEVEL"):
        env.pop(name, None)
    return env


def run_logged(
    argv: list[str],
    cwd: Path,
    log_path: Path,
    echo: bool = False,
    timeout_seconds: int | None = None,
) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        argv,
        cwd=cwd,
        env=clean_environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        start_new_session=True,
    )
    assert proc.stdout is not None
    lines: queue.Queue[tuple[str, str | None]] = queue.Queue()

    def pump() -> None:
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                lines.put(("line", line))
        except Exception as exc:  # defensive: output capture must not disappear silently
            lines.put(("pump_error", str(exc)))
        finally:
            lines.put(("end", None))

    threading.Thread(target=pump, daemon=True).start()
    deadline = time.monotonic() + timeout_seconds if timeout_seconds else None
    saw_end = False
    try:
        with open(log_path, "w", encoding="utf-8", buffering=1) as log:
            while not saw_end:
                try:
                    kind, value = lines.get(timeout=0.1)
                except queue.Empty:
                    kind, value = "tick", None
                if kind == "line" and value is not None:
                    log.write(value)
                    log.flush()
                    if echo:
                        sys.stdout.write(value)
                        sys.stdout.flush()
                elif kind == "pump_error":
                    raise SegmentedError(f"could not read child output: {value}")
                elif kind == "end":
                    saw_end = True
                if deadline is not None and time.monotonic() >= deadline and proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                    except (ProcessLookupError, PermissionError):
                        pass
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(proc.pid, signal.SIGKILL)
                        except (ProcessLookupError, PermissionError):
                            pass
                        proc.wait()
                    raise StepTimeout(int(timeout_seconds or 0))
            return proc.wait()
    except BaseException:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                proc.wait()
        raise


def make_cmd(
    target: str,
    tools: Tools,
    extra_pytest: str | None = None,
    *,
    skip_audit: bool = True,
) -> list[str]:
    pytest_value = extra_pytest if extra_pytest is not None else tools.pytest
    cmd = [
        "make",
        target,
        f"PYTHON={tools.python}",
        f"PYTEST={pytest_value}",
        f"RUFF={tools.ruff}",
    ]
    if extra_pytest is not None:
        # A segmented pytest report covers only that segment by design. The outer exact-coverage
        # audit would wrongly compare it with the whole collection; the segment reporter performs
        # exact per-segment node accounting instead. The skip-composition audit compares no
        # collection, so the Makefile still runs it against each executed segment report. A
        # collection-only preflight writes no testcase rows at all, so only that non-execution
        # invocation disables the composition audit explicitly.
        cmd.append("PYTEST_EXACT_AUDIT=0")
        if not skip_audit:
            cmd.append("PYTEST_SKIP_AUDIT=0")
    return cmd


def write_collector_wrapper(path: Path, python: str, nodes_path: Path) -> None:
    """A collection-only pytest entry that records the exact item node ids it collected."""
    text = f"""#!{python}
# Generated by scripts/segmented_validate.py. Passive collection recorder.
import json
import os
import sys
import tempfile
import pytest

NODES_PATH = {str(nodes_path)!r}

class Collector:
    def pytest_collection_modifyitems(self, session, config, items):
        nodeids = [item.nodeid for item in items]
        fd, tmp = tempfile.mkstemp(prefix="nodes.", dir=os.path.dirname(NODES_PATH))
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(nodeids, out, ensure_ascii=False, indent=2)
            out.write("\\n")
        os.replace(tmp, NODES_PATH)

raise SystemExit(pytest.main(
    ["-p", "no:cacheprovider", "--collect-only", *sys.argv[1:]],
    plugins=[Collector()],
))
"""
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


def collect_tests(
    cwd: Path,
    tools: Tools,
    log_path: Path,
    run_dir: Path,
    timeout_seconds: int | None = None,
) -> dict[str, Any]:
    nodes_path = run_dir / "collected_nodeids.json"
    wrapper = run_dir / "collection.wrapper.py"
    nodes_path.unlink(missing_ok=True)
    write_collector_wrapper(wrapper, tools.python, nodes_path)
    argv = make_cmd("test", tools, str(wrapper), skip_audit=False)
    rc = run_logged(argv, cwd, log_path, timeout_seconds=timeout_seconds)
    try:
        nodeids = json.loads(nodes_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        nodeids = []
    duplicates = sorted({n for n in nodeids if nodeids.count(n) > 1})
    unique = list(dict.fromkeys(nodeids))
    return {
        "rc": rc,
        "nodeids": unique,
        "count": len(unique),
        "duplicates": duplicates,
        "sha256": sha256_json(unique),
        "log": str(log_path.name),
        "wrapper": wrapper.name,
        "recorder": nodes_path.name,
    }


class Scratch:
    def __init__(self, repo: Path, base: Path, commit: str) -> None:
        self.repo = repo
        self.base = base
        self.tree = base / "tree"
        if self.tree.exists():
            subprocess.run(
                ["git", "-C", str(self.tree), "checkout", "-q", "-f", "--detach", commit],
                check=True,
                env=_git_env(),
            )
            subprocess.run(
                ["git", "-C", str(self.tree), "clean", "-q", "-fdx"],
                check=True,
                env=_git_env(),
            )
            return
        self.base.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "-q", "--shared", "--no-checkout", str(repo), str(self.tree)],
            check=True,
            env=_git_env(),
        )
        subprocess.run(
            ["git", "-C", str(self.tree), "checkout", "-q", "-f", "--detach", commit],
            check=True,
            env=_git_env(),
        )

    def close(self) -> None:
        # The workspace is kept between resume invocations only inside the run directory during
        # execution. Remove it at every process exit so an interrupted child cannot be mistaken
        # for a current clean checkout. The exact commit can always be cloned again.
        shutil.rmtree(self.base, ignore_errors=True)


def pid_start_time(pid: int) -> str | None:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    try:
        after_comm = stat.rsplit(")", 1)[1].split()
        return after_comm[19]
    except (IndexError, ValueError):
        return None


class RunLock:
    def __init__(self, run_dir: Path, run_id: str) -> None:
        self.path = run_dir / "runner.lock"
        self.run_id = run_id
        self.token = uuid.uuid4().hex

    @staticmethod
    def _stale(doc: dict[str, Any]) -> bool:
        try:
            pid = int(doc.get("pid", -1))
        except (TypeError, ValueError):
            return True
        if pid <= 0:
            return True
        start = pid_start_time(pid)
        if start is None:
            return True
        return bool(doc.get("pid_start_time")) and start != str(doc.get("pid_start_time"))

    def __enter__(self) -> RunLock:
        if self.path.exists():
            try:
                old = read_json(self.path)
            except (OSError, ValueError):
                old = {}
            if not self._stale(old):
                raise SegmentedError(f"another runner holds {self.path}")
            self.path.unlink()
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(
                render_json(
                    {
                        "run_id": self.run_id,
                        "token": self.token,
                        "pid": os.getpid(),
                        "pid_start_time": pid_start_time(os.getpid()),
                        "acquired_utc": _now(),
                    }
                )
            )
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            doc = read_json(self.path)
        except (OSError, ValueError):
            return
        if doc.get("token") == self.token:
            self.path.unlink(missing_ok=True)


def runner_lock_state(run_dir: Path) -> str:
    """Whether the lock file currently evidences an active runner process."""
    path = run_dir / "runner.lock"
    if not path.exists():
        return "absent"
    try:
        doc = read_json(path)
    except (OSError, ValueError):
        return "unreadable"
    return "active" if not RunLock._stale(doc) else "stale"


def harvest_interrupted_run(run_dir: Path) -> tuple[dict[str, Any], bool]:
    """Mark a dead runner's unfinished durable rows interrupted without rerunning anything.

    This is harvesting, not validation: no test process is started, no pass or failure is
    inferred, and the exact signal or termination source remains unknown unless the runner
    itself recorded one before dying.
    """
    receipt = load_receipt(run_dir)
    if receipt.get("finished"):
        return receipt, False
    lock_state = runner_lock_state(run_dir)
    if lock_state == "active":
        raise SegmentedError("the runner lock names a live process; wait or stop the runner, never harvest underneath it")
    reason = (
        "harvest found no active runner; the exact signal, cancellation source or machine "
        "stop is unknown"
    )
    changed = False
    for row in receipt.get("steps", {}).values():
        for attempt in reversed(row.get("attempts", [])):
            if attempt.get("state") == "running":
                attempt["state"] = "interrupted"
                attempt["ended_utc"] = _now()
                attempt["interruption"] = reason
                changed = True
                break
        if row.get("state") == "running":
            row["state"] = "pending"
            changed = True
    collection_path = run_dir / "collection.json"
    if collection_path.exists():
        collection = read_json(collection_path)
        nodeids = collection.get("nodeids", [])
        size = int(receipt["segmentation"]["segment_size"])
        segments = [nodeids[i : i + size] for i in range(0, len(nodeids), size)]
        states, segments_marked = mark_interrupted_segments(run_dir, segments, reason)
        changed = changed or segments_marked
        refresh_progress(receipt, states)
    # Dead running rows must be harvested whether the receipt still says `running` (the runner
    # died unobserved) or already says `incomplete` (an earlier interruption was recorded and a
    # later resumed runner died unobserved). Only when neither is the case is there nothing to
    # harvest.
    if not changed and receipt.get("state") != "running":
        return receipt, False
    changed = True
    receipt["state"] = "incomplete"
    receipt["finished"] = False
    receipt["run_complete"] = False
    receipt["proof_of_no_failure"] = False
    prior: dict[str, Any] = {}
    for key in ("incomplete_reason", "interrupted_by", "timeout", "harvested_interruption"):
        if key in receipt:
            prior[key] = receipt.pop(key)
    if prior:
        prior["superseded_by_harvest_utc"] = _now()
        receipt.setdefault("interruption_events", []).append(prior)
    receipt["incomplete_reason"] = "unobserved interruption harvested before validation completed"
    receipt["harvested_interruption"] = {
        "harvested_utc": _now(),
        "lock_state": lock_state,
        "signal": None,
        "detail": reason,
        "rerun_started": False,
        "validation_failure": False,
    }
    save_receipt(run_dir, receipt)
    return receipt, True


def default_runs_base(repo: Path) -> str:
    if os.environ.get(RECEIPTS_ENV):
        return os.environ[RECEIPTS_ENV]
    common = _git(repo, "rev-parse", "--git-common-dir").strip()
    common_path = (repo / common).resolve() if not os.path.isabs(common) else Path(common)
    return str(common_path / "contabench" / "segmented_validate_runs")


def initial_receipt(
    repo: Path,
    commit: str,
    tools: Tools,
    mode: str,
    segment_size: int,
    run_id: str,
) -> dict[str, Any]:
    sha = _git(repo, "rev-parse", f"{commit}^{{commit}}").strip()
    tree = _git(repo, "rev-parse", f"{sha}^{{tree}}").strip()
    plan = validate_plan(repo, sha)
    now = _now()
    return {
        "schema": SCHEMA,
        "what": (
            "A resumable segmented local validation receipt. The test step is split into "
            "contiguous segments of one pytest collection; every other validate step is run "
            "in recipe order. This is supplementary evidence and is not a `make validate` "
            "receipt accepted by the push gate."
        ),
        "run_id": run_id,
        "repo": str(repo.resolve()),
        "commit": sha,
        "tree": tree,
        "mode": mode,
        "state": "running",
        "finished": False,
        "run_complete": False,
        "proof_of_no_failure": False,
        "created_utc": now,
        "updated_utc": now,
        "environment": tools.versions(),
        "tool_paths": tools.paths(),
        "validation": {
            **plan,
            "test_step_replaced_by": "contiguous pytest segments through the same Makefile test recipe",
        },
        "segmentation": {
            "segment_size": segment_size,
            "method": "contiguous nodeids in collection order; one pytest process per segment",
            "collection_sha256": None,
            "collection_count": 0,
            "segments_total": 0,
        },
        "steps": {name: {"state": "pending", "attempts": []} for name in plan["steps"]},
        "progress": {
            "steps_passed": 0,
            "steps_total": len(plan["steps"]),
            "segments_passed": 0,
            "segments_failed": 0,
            "segments_pending": 0,
            "test_nodes_collected": 0,
            "test_nodes_passing_segments": 0,
            "failed_test_nodes": [],
        },
        "coverage": {
            "collection_sha256": None,
            "allocated_nodeids_sha256": None,
            "allocated_count": 0,
            "duplicate_allocations": [],
            "complete_allocation": False,
        },
        "gate_semantics": {
            "accepted_as_make_validate_receipt": False,
            "accepted_by_push_gate": False,
            "reason": (
                "segmentation changes pytest process boundaries; this receipt supplements, "
                "never replaces, the unsegmented exit condition"
            ),
        },
        "limits": [
            "one machine and one interpreter",
            "pytest interaction effects across segment boundaries are not measured",
            "passed segments are not rerun on resume, so the receipt is of a segmented run rather than one continuous pytest process",
            "pytest is entered through pytest.main in a generated wrapper with a passive outcome-reporter plugin, not through the console script alone",
            "PYTEST_EXACT_AUDIT=0 disables the whole-collection exact-coverage audit in the Makefile test recipe; the skip-composition audit still runs against each executed segment report because it compares no collection, while the collection-only preflight sets PYTEST_SKIP_AUDIT=0 because it writes no testcase rows",
            "the pytest cache provider is disabled in every collection and segment process",
            "collection is run as a preflight before the validate steps and again on every resume; the segmented artifact is therefore not a bit-for-bit rehearsal of validate ordering",
            "a process killed in a way that cannot write state is discovered only when resume or harvest finds a segment still marked running",
            "an explicit timeout is a runner bound and incomplete evidence, never evidence that a test failed",
            "tool versions are recorded, but mutable tool installations are not themselves hashed",
            "the receipt is a file a person can edit by hand; it is provenance, not cryptographic authenticity",
            "a scratch run resumed after its source clone is moved or deleted may be unable to recreate the checkout",
        ],
    }


def save_receipt(run_dir: Path, receipt: dict[str, Any]) -> None:
    receipt["updated_utc"] = _now()
    write_json_atomic(run_dir / "run.json", receipt)


def load_receipt(run_dir: Path) -> dict[str, Any]:
    path = run_dir / "run.json"
    if not path.exists():
        raise SegmentedError(f"{path} does not exist")
    doc = read_json(path)
    if doc.get("schema") != SCHEMA:
        raise SegmentedError(f"{path} is not a segmented validation receipt")
    return doc


def segment_paths(run_dir: Path, index: int) -> dict[str, Path]:
    stem = f"{index:06d}"
    base = run_dir / "segments"
    return {
        "nodes": base / f"{stem}.nodes.json",
        "wrapper": base / f"{stem}.wrapper.py",
        "log": base / f"{stem}.log",
        "state": base / f"{stem}.state.json",
    }


def write_wrapper(path: Path, python: str, nodes_path: Path, report_path: Path) -> None:
    text = f"""#!{python}
# Generated by scripts/segmented_validate.py. Passive pytest outcome reporter.
import json
import sys
import pytest

NODES = json.load(open({str(nodes_path)!r}, encoding="utf-8"))
REPORT_PATH = {str(report_path)!r}

class Reporter:
    def __init__(self):
        self.out = open(REPORT_PATH, "a", encoding="utf-8", buffering=1)

    def write(self, row):
        self.out.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\\n")

    def pytest_runtest_logreport(self, report):
        row = {{
            "kind": "testreport",
            "nodeid": report.nodeid,
            "when": report.when,
            "outcome": report.outcome,
            "duration": getattr(report, "duration", None),
        }}
        if hasattr(report, "wasxfail"):
            row["wasxfail"] = True
        self.write(row)

    def pytest_collectreport(self, report):
        if report.failed:
            self.write({{"kind": "collectreport", "nodeid": str(report.nodeid), "outcome": "failed"}})

    def pytest_sessionfinish(self, session, exitstatus):
        self.write({{"kind": "sessionfinish", "exitstatus": int(exitstatus)}})
        self.out.flush()

raise SystemExit(pytest.main(
    ["-p", "no:cacheprovider", "-rfE", *sys.argv[1:], *NODES],
    plugins=[Reporter()],
))
"""
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


def analyze_reports(report_path: Path, nodeids: list[str]) -> dict[str, Any]:
    rows = []
    malformed = 0
    if report_path.exists():
        for line in report_path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                malformed += 1
    test_rows = [r for r in rows if r.get("kind") == "testreport"]
    observed = sorted({str(r.get("nodeid")) for r in test_rows})
    expected = sorted(nodeids)
    failed_nodes = sorted({str(r.get("nodeid")) for r in test_rows if r.get("outcome") == "failed"})
    outcome_counts: dict[str, int] = {}
    for row in test_rows:
        key = f"{row.get('when')}:{row.get('outcome')}"
        outcome_counts[key] = outcome_counts.get(key, 0) + 1
    collect_failures = [
        r for r in rows if r.get("kind") == "collectreport" and r.get("outcome") == "failed"
    ]
    sessionfinish = [r for r in rows if r.get("kind") == "sessionfinish"]
    return {
        "report_rows": len(rows),
        "test_report_rows": len(test_rows),
        "malformed_report_rows": malformed,
        "observed_count": len(observed),
        "missing_nodeids": sorted(set(expected) - set(observed)),
        "unexpected_nodeids": sorted(set(observed) - set(expected)),
        "failed_nodes": failed_nodes,
        "collect_failures": len(collect_failures),
        "sessionfinish": sessionfinish[-1] if sessionfinish else None,
        "outcome_counts": outcome_counts,
    }


def write_segment_state(run_dir: Path, index: int, state: dict[str, Any]) -> None:
    write_json_atomic(segment_paths(run_dir, index)["state"], state)


def load_segment_state(run_dir: Path, index: int, nodeids: list[str]) -> dict[str, Any]:
    path = segment_paths(run_dir, index)["state"]
    if path.exists():
        return read_json(path)
    return {
        "schema": "contabench.segmented_validate_segment.v1",
        "segment": index,
        "nodeids": nodeids,
        "node_count": len(nodeids),
        "nodeids_sha256": sha256_json(nodeids),
        "state": "pending",
        "attempts": [],
    }


def refresh_progress(receipt: dict[str, Any], segment_states: list[dict[str, Any]]) -> None:
    steps = receipt["steps"]
    receipt["progress"].update(
        {
            "steps_passed": len([s for s in steps.values() if s.get("state") == "passed"]),
            "segments_passed": len([s for s in segment_states if s.get("state") == "passed"]),
            "segments_failed": len([s for s in segment_states if s.get("state") == "failed"]),
            "segments_pending": len(
                [s for s in segment_states if s.get("state") in ("pending", "running")]
            ),
            "test_nodes_collected": receipt["segmentation"]["collection_count"],
            "test_nodes_passing_segments": sum(
                int(s.get("node_count", 0)) for s in segment_states if s.get("state") == "passed"
            ),
            "failed_test_nodes": sorted(
                {
                    node
                    for state in segment_states
                    for attempt in state.get("attempts", [])
                    for node in attempt.get("analysis", {}).get("failed_nodes", [])
                }
            ),
        }
    )


def mark_interrupted_segments(
    run_dir: Path, segments: list[list[str]], reason: str
) -> tuple[list[dict[str, Any]], bool]:
    states = []
    changed = False
    for index, nodeids in enumerate(segments):
        state = load_segment_state(run_dir, index, nodeids)
        if state.get("state") == "running":
            for attempt in reversed(state.get("attempts", [])):
                if attempt.get("state") == "running":
                    attempt["state"] = "interrupted"
                    attempt["ended_utc"] = _now()
                    attempt["interruption"] = reason
                    break
            state["state"] = "pending"
            changed = True
            write_segment_state(run_dir, index, state)
        states.append(state)
    if changed:
        for state in states:
            write_segment_state(run_dir, int(state["segment"]), state)
    return states, changed


def passing_segment_attempt(rc: int | None, analysis: dict[str, Any]) -> bool:
    return (
        rc == 0
        and not analysis.get("missing_nodeids")
        and not analysis.get("unexpected_nodeids")
        and not analysis.get("failed_nodes")
        and not analysis.get("malformed_report_rows")
        and not analysis.get("collect_failures")
    )


def run_test_segments(
    run_dir: Path,
    cwd: Path,
    tools: Tools,
    receipt: dict[str, Any],
    segments: list[list[str]],
    max_segments: int | None,
    echo: bool,
    timeout_seconds: int | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    states, _marked = mark_interrupted_segments(run_dir, segments, "resume found the segment marked running")
    ran_this_invocation = 0
    current_index: int | None = None
    try:
        for index, nodeids in enumerate(segments):
            state = states[index]
            if state.get("state") in ("passed", "failed"):
                continue
            if max_segments is not None and ran_this_invocation >= max_segments:
                break
            current_index = index
            paths = segment_paths(run_dir, index)
            attempt_number = len(state.get("attempts", [])) + 1
            report_path = paths["log"].with_suffix(f".attempt{attempt_number}.jsonl")
            attempt_log = paths["log"].with_suffix(f".attempt{attempt_number}.log")
            write_json_atomic(paths["nodes"], nodeids)
            write_wrapper(paths["wrapper"], tools.python, paths["nodes"], report_path)
            attempt = {
                "attempt": attempt_number,
                "state": "running",
                "started_utc": _now(),
                "log": attempt_log.name,
                "report": report_path.name,
                "wrapper": paths["wrapper"].name,
            }
            state.setdefault("attempts", []).append(attempt)
            state["state"] = "running"
            write_segment_state(run_dir, index, state)
            refresh_progress(receipt, states)
            save_receipt(run_dir, receipt)
            rc = run_logged(
                make_cmd("test", tools, str(paths["wrapper"])),
                cwd,
                attempt_log,
                echo=echo,
                timeout_seconds=timeout_seconds,
            )
            analysis = analyze_reports(report_path, nodeids)
            attempt.update(
                {
                    "state": "finished",
                    "ended_utc": _now(),
                    "rc": rc,
                    "analysis": analysis,
                }
            )
            coverage_ok = passing_segment_attempt(rc, analysis)
            state["state"] = "passed" if coverage_ok else "failed"
            write_segment_state(run_dir, index, state)
            states[index] = state
            ran_this_invocation += 1
            current_index = None
            refresh_progress(receipt, states)
            save_receipt(run_dir, receipt)
            print(
                f"segmented-validate: segment {index + 1}/{len(segments)} "
                f"{state['state']} ({len(nodeids)} nodes, pytest rc {rc})",
                flush=True,
            )
    except (KeyboardInterrupt, RunnerInterrupted, StepTimeout) as exc:
        reason = (
            exc.signal_name
            if isinstance(exc, RunnerInterrupted)
            else f"timeout after {exc.seconds} seconds"
            if isinstance(exc, StepTimeout)
            else "SIGINT"
        )
        if current_index is not None:
            state = load_segment_state(run_dir, current_index, segments[current_index])
            for attempt in reversed(state.get("attempts", [])):
                if attempt.get("state") == "running":
                    attempt["state"] = "interrupted"
                    attempt["ended_utc"] = _now()
                    attempt["interruption"] = reason
                    if isinstance(exc, StepTimeout):
                        attempt["timeout"] = {"seconds": exc.seconds, "validation_failure": False}
                    break
            state["state"] = "pending"
            write_segment_state(run_dir, current_index, state)
            states[current_index] = state
        refresh_progress(receipt, states)
        save_receipt(run_dir, receipt)
        if isinstance(exc, StepTimeout):
            raise exc
        raise RunnerInterrupted(reason) from exc

    failed = [s for s in states if s.get("state") == "failed"]
    pending = [s for s in states if s.get("state") in ("pending", "running")]
    refresh_progress(receipt, states)
    if failed:
        return "failed", states
    if pending:
        return "incomplete", states
    return "passed", states


def run_make_step(
    run_dir: Path,
    cwd: Path,
    tools: Tools,
    receipt: dict[str, Any],
    step: str,
    echo: bool,
    timeout_seconds: int | None = None,
) -> str:
    row = receipt["steps"][step]
    # A process that died while a non-test step was running is honest partial state; rerun it.
    for attempt in reversed(row.get("attempts", [])):
        if attempt.get("state") == "running":
            attempt["state"] = "interrupted"
            attempt["ended_utc"] = _now()
            attempt["interruption"] = "resume found the step marked running"
            break
    if row.get("state") == "running":
        row["state"] = "pending"
    attempt_number = len(row.get("attempts", [])) + 1
    attempt = {
        "attempt": attempt_number,
        "state": "running",
        "started_utc": _now(),
        "log": f"{step}.attempt{attempt_number}.log",
    }
    row.setdefault("attempts", []).append(attempt)
    row["state"] = "running"
    save_receipt(run_dir, receipt)
    log_path = run_dir / "steps" / f"{step}.attempt{attempt_number}.log"
    try:
        rc = run_logged(
            make_cmd(step, tools), cwd, log_path, echo=echo, timeout_seconds=timeout_seconds
        )
    except (KeyboardInterrupt, RunnerInterrupted, StepTimeout) as exc:
        attempt["state"] = "interrupted"
        attempt["ended_utc"] = _now()
        attempt["interruption"] = (
            exc.signal_name
            if isinstance(exc, RunnerInterrupted)
            else f"timeout after {exc.seconds} seconds"
            if isinstance(exc, StepTimeout)
            else "SIGINT"
        )
        if isinstance(exc, StepTimeout):
            attempt["timeout"] = {"seconds": exc.seconds, "validation_failure": False}
        row["state"] = "pending"
        save_receipt(run_dir, receipt)
        raise
    attempt.update({"state": "finished", "ended_utc": _now(), "rc": rc})
    row["state"] = "passed" if rc == 0 else "failed"
    if rc != 0:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        attempt["tail"] = lines[-TAIL_LINES:]
    save_receipt(run_dir, receipt)
    return row["state"]


def allocated_coverage(segments: list[list[str]]) -> dict[str, Any]:
    flat = [n for seg in segments for n in seg]
    duplicates = sorted({n for n in flat if flat.count(n) > 1})
    return {
        "allocated_nodeids_sha256": sha256_json(flat),
        "allocated_count": len(flat),
        "duplicate_allocations": duplicates,
    }


def execute_run(
    repo: Path,
    run_dir: Path,
    tools: Tools,
    scratch_mode: bool,
    max_segments: int | None = None,
    echo: bool = False,
    timeout_seconds: int | None = None,
) -> dict[str, Any]:
    receipt = load_receipt(run_dir)
    if receipt.get("finished"):
        return receipt
    if timeout_seconds is not None and timeout_seconds <= 0:
        raise SegmentedError("timeout seconds must be positive when given")
    require_make_compatible_paths(tools, run_dir)
    scratch = None
    interrupted: str | None = None
    timed_out: int | None = None

    def term_handler(signum, frame) -> None:  # noqa: ARG001
        raise RunnerInterrupted(signal.Signals(signum).name)

    old_term = signal.signal(signal.SIGTERM, term_handler)
    try:
        with RunLock(run_dir, receipt["run_id"]):
            current_env = tools.versions()
            not_runnable = [k for k, v in current_env.items() if v.startswith("not runnable")]
            if not_runnable:
                raise SegmentedError(
                    "required validation tools are not runnable: " + ", ".join(sorted(not_runnable))
                )
            env_mismatch = {
                key: {"recorded": receipt.get("environment", {}).get(key), "current": value}
                for key, value in current_env.items()
                if receipt.get("environment", {}).get(key) != value
            }
            if env_mismatch:
                raise SegmentedError(
                    "the tool versions of this run differ; refusing to blend environments: "
                    + json.dumps(env_mismatch, sort_keys=True)
                )
            if receipt.get("state") != "running":
                # A runner is active again. The receipt must say so while work is in flight:
                # otherwise an unobserved death of a resumed run is indistinguishable from a
                # recorded interruption, and harvest cannot tell dead running work is present.
                # The interrupted attempts themselves stay durable in the step and segment
                # rows; the superseded receipt-level exit summary is moved, never erased.
                prior: dict[str, Any] = {}
                for key in ("incomplete_reason", "interrupted_by", "timeout", "harvested_interruption"):
                    if key in receipt:
                        prior[key] = receipt.pop(key)
                if prior:
                    prior["superseded_by_resume_utc"] = _now()
                    receipt.setdefault("interruption_events", []).append(prior)
                receipt["state"] = "running"
                save_receipt(run_dir, receipt)
            cwd = repo
            if scratch_mode:
                scratch = Scratch(repo, run_dir / "workspace", receipt["commit"])
                cwd = scratch.tree
            clean_before = porcelain(cwd) == ""
            receipt["clean_before"] = clean_before
            if not scratch_mode and _git(cwd, "rev-parse", "HEAD").strip() != receipt["commit"]:
                receipt["state"] = "incomplete"
                receipt["incomplete_reason"] = "HEAD moved away from the commit of the run"
                save_receipt(run_dir, receipt)
                raise SegmentedError("HEAD moved away from the commit of the run; use --scratch")
            if not scratch_mode and not clean_before:
                receipt["state"] = "incomplete"
                receipt["incomplete_reason"] = "the working tree was not clean at resume/start"
                save_receipt(run_dir, receipt)
                raise SegmentedError("the working tree is not clean; use --scratch or clean it")

            # Recollect on every invocation. A changed collection cannot be blended into the
            # same run: the coverage digest is part of the claim.
            collection = collect_tests(
                cwd, tools, run_dir / "collection.log", run_dir, timeout_seconds
            )
            old_hash = receipt["segmentation"].get("collection_sha256")
            if old_hash not in (None, collection["sha256"]):
                receipt["state"] = "incomplete"
                receipt["incomplete_reason"] = "pytest collection changed between invocations"
                receipt["collection_changed"] = {"before": old_hash, "after": collection["sha256"]}
                save_receipt(run_dir, receipt)
                return finish_incomplete(receipt, run_dir, scratch, repo)
            write_json_atomic(run_dir / "collection.json", collection)
            receipt["segmentation"].update(
                {
                    "collection_sha256": collection["sha256"],
                    "collection_count": collection["count"],
                }
            )
            receipt["coverage"]["collection_sha256"] = collection["sha256"]
            if collection["rc"] != 0:
                # pytest collection is part of the test step. A collection error is not partial
                # success, but it is a terminal validation failure rather than hidden incomplete
                # work: the unsegmented test step would fail before running the suite too.
                test_row = receipt["steps"]["test"]
                test_row["state"] = "failed"
                test_row["segmented"] = True
                test_row["failed_before_segmentation"] = True
                test_row["collection"] = {k: v for k, v in collection.items() if k != "nodeids"}
                receipt["state"] = "failed"
                receipt["finished"] = True
                receipt["run_complete"] = False
                receipt["proof_of_no_failure"] = False
                receipt["failed_steps"] = ["test"]
                receipt["failure_scope"] = "pytest_collection"
                save_receipt(run_dir, receipt)
                return receipt
            if collection["duplicates"] or collection["count"] == 0:
                receipt["state"] = "incomplete"
                receipt["incomplete_reason"] = "pytest collection was empty or duplicated nodeids"
                receipt["collection"] = {k: v for k, v in collection.items() if k != "nodeids"}
                save_receipt(run_dir, receipt)
                return finish_incomplete(receipt, run_dir, scratch, repo)

            nodeids = collection["nodeids"]
            size = int(receipt["segmentation"]["segment_size"])
            segments = [nodeids[i : i + size] for i in range(0, len(nodeids), size)]
            receipt["segmentation"]["segments_total"] = len(segments)
            receipt["coverage"].update(allocated_coverage(segments))
            receipt["coverage"]["complete_allocation"] = (
                receipt["coverage"]["allocated_nodeids_sha256"] == collection["sha256"]
                and not receipt["coverage"]["duplicate_allocations"]
            )
            for index, segment_nodes in enumerate(segments):
                state_path = segment_paths(run_dir, index)["state"]
                if not state_path.exists():
                    write_segment_state(
                        run_dir, index, load_segment_state(run_dir, index, segment_nodes)
                    )
            save_receipt(run_dir, receipt)

            test_index = int(receipt["validation"]["test_index"])
            step_names = receipt["validation"]["steps"]
            segment_states: list[dict[str, Any]] = []
            stop = False
            for pos, step in enumerate(step_names):
                row = receipt["steps"][step]
                if row.get("state") == "passed":
                    continue
                if row.get("state") == "failed":
                    stop = True
                    break
                if pos == test_index:
                    try:
                        result, segment_states = run_test_segments(
                            run_dir, cwd, tools, receipt, segments, max_segments, echo, timeout_seconds
                        )
                    except RunnerInterrupted as exc:
                        interrupted = exc.signal_name
                        break
                    except StepTimeout as exc:
                        timed_out = exc.seconds
                        break
                    row["state"] = result
                    row["segmented"] = True
                    save_receipt(run_dir, receipt)
                    if result != "passed":
                        stop = True
                        break
                else:
                    try:
                        result = run_make_step(run_dir, cwd, tools, receipt, step, echo, timeout_seconds)
                    except (KeyboardInterrupt, RunnerInterrupted, StepTimeout) as exc:
                        if isinstance(exc, StepTimeout):
                            timed_out = exc.seconds
                        else:
                            interrupted = (
                                exc.signal_name if isinstance(exc, RunnerInterrupted) else "SIGINT"
                            )
                        break
                    if result != "passed":
                        stop = True
                        break
            if timed_out is not None:
                receipt["state"] = "incomplete"
                receipt["incomplete_reason"] = (
                    f"explicit runner timeout after {timed_out} seconds"
                )
                receipt["timeout"] = {"seconds": timed_out, "validation_failure": False}
                save_receipt(run_dir, receipt)
                return finish_incomplete(receipt, run_dir, scratch, repo)
            if interrupted is not None:
                receipt["state"] = "incomplete"
                receipt["incomplete_reason"] = f"runner interrupted by {interrupted}"
                save_receipt(run_dir, receipt)
                return finish_incomplete(receipt, run_dir, scratch, repo, interrupted)
            if max_segments is not None and any(
                load_segment_state(run_dir, i, seg).get("state") in ("pending", "running")
                for i, seg in enumerate(segments)
            ):
                receipt["state"] = "incomplete"
                receipt["incomplete_reason"] = (
                    "diagnostic segment limit reached; resume to continue"
                )
                save_receipt(run_dir, receipt)
                return finish_incomplete(receipt, run_dir, scratch, repo)

            states = [load_segment_state(run_dir, i, seg) for i, seg in enumerate(segments)]
            refresh_progress(receipt, states)
            test_row = receipt["steps"]["test"]
            failed_steps = [
                name for name, row in receipt["steps"].items() if row.get("state") == "failed"
            ]
            pending_steps = [
                name for name, row in receipt["steps"].items() if row.get("state") != "passed"
            ]
            if failed_steps:
                receipt["state"] = "failed"
                receipt["finished"] = True
                receipt["run_complete"] = False
                receipt["failed_steps"] = failed_steps
            elif pending_steps or stop:
                receipt["state"] = "incomplete"
                receipt["incomplete_reason"] = "validation steps remain pending"
                save_receipt(run_dir, receipt)
                return finish_incomplete(receipt, run_dir, scratch, repo)
            elif test_row.get("state") == "passed" and receipt["coverage"]["complete_allocation"]:
                receipt["state"] = "passed"
                receipt["finished"] = True
                receipt["run_complete"] = True
                receipt["proof_of_no_failure"] = True
            else:
                receipt["state"] = "incomplete"
                receipt["incomplete_reason"] = "coverage or test state is internally inconsistent"
                save_receipt(run_dir, receipt)
                return finish_incomplete(receipt, run_dir, scratch, repo)
            if scratch_mode:
                receipt["clean_after"] = porcelain(cwd) == "" if (cwd / ".git").exists() else None
                head_after = (
                    _git(cwd, "rev-parse", "HEAD").strip() if (cwd / ".git").exists() else None
                )
                receipt["head_unchanged"] = head_after == receipt["commit"]
            else:
                receipt["clean_after"] = porcelain(repo) == ""
                receipt["head_unchanged"] = (
                    _git(repo, "rev-parse", "HEAD").strip() == receipt["commit"]
                )
            if receipt["clean_after"] is not True or receipt["head_unchanged"] is not True:
                receipt["proof_of_no_failure"] = False
                if receipt["state"] == "passed":
                    receipt["state"] = "incomplete"
                    receipt["finished"] = False
                    receipt["run_complete"] = False
                    receipt["incomplete_reason"] = (
                        "the validation left the tree changed or moved HEAD"
                    )
            save_receipt(run_dir, receipt)
            return receipt
    except RunnerInterrupted as exc:
        receipt["state"] = "incomplete"
        receipt["incomplete_reason"] = f"runner interrupted by {exc.signal_name}"
        try:
            save_receipt(run_dir, receipt)
        finally:
            if scratch is not None:
                scratch.close()
        raise
    except StepTimeout as exc:
        receipt["state"] = "incomplete"
        receipt["incomplete_reason"] = f"explicit timeout after {exc.seconds} seconds"
        receipt["timeout"] = {"seconds": exc.seconds, "validation_failure": False}
        save_receipt(run_dir, receipt)
        return finish_incomplete(receipt, run_dir, scratch, repo)
    finally:
        signal.signal(signal.SIGTERM, old_term)
        if scratch is not None:
            scratch.close()


def finish_incomplete(receipt, run_dir, scratch, repo, interrupted=None):
    # finish_incomplete is called from inside the scratch lifetime; the finally in execute_run
    # performs the actual close. This helper exists so every partial exit has one shape.
    receipt["finished"] = False
    receipt["run_complete"] = False
    receipt["proof_of_no_failure"] = False
    if interrupted:
        receipt["interrupted_by"] = interrupted
    save_receipt(run_dir, receipt)
    return receipt


def start_run(
    repo: Path,
    commit: str,
    tools: Tools,
    scratch_mode: bool,
    segment_size: int,
    run_dir: Path | None,
    max_segments: int | None,
    echo: bool,
    timeout_seconds: int | None = None,
) -> tuple[dict[str, Any], Path]:
    if segment_size <= 0:
        raise SegmentedError("segment size must be positive")
    run_id = uuid.uuid4().hex
    if run_dir is None:
        sha = _git(repo, "rev-parse", f"{commit}^{{commit}}").strip()
        stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
        run_dir = Path(default_runs_base(repo)) / sha / f"{stamp}-{run_id[:8]}"
    run_dir = run_dir.resolve()
    mode = "scratch_clone" if scratch_mode else "in_place"
    if not scratch_mode and run_dir.is_relative_to(repo.resolve()):
        raise SegmentedError(
            "an in-place run directory outside the tracked tree is required; use --scratch"
        )
    if not scratch_mode and porcelain(repo) != "":
        raise SegmentedError("the working tree is not clean; use --scratch or clean it")
    if run_dir.exists() and any(run_dir.iterdir()):
        raise SegmentedError(f"{run_dir} is not empty; use `resume` for an existing run")
    run_dir.mkdir(parents=True, exist_ok=True)
    receipt = initial_receipt(repo, commit, tools, mode, segment_size, run_id)
    save_receipt(run_dir, receipt)
    result = execute_run(repo, run_dir, tools, scratch_mode, max_segments, echo, timeout_seconds)
    return result, run_dir


def resume_run(
    run_dir: Path,
    tools: Tools,
    max_segments: int | None,
    echo: bool,
    timeout_seconds: int | None = None,
) -> dict[str, Any]:
    receipt = load_receipt(run_dir)
    repo = Path(receipt.get("repo") or ROOT)
    return execute_run(
        repo,
        run_dir,
        tools,
        receipt["mode"] == "scratch_clone",
        max_segments,
        echo,
        timeout_seconds,
    )


def receipt_problems(receipt: dict[str, Any]) -> list[str]:
    """Internal consistency problems. A passing receipt with any problem is not evidence."""
    problems = []
    if receipt.get("schema") != SCHEMA:
        problems.append("schema")
    if receipt.get("proof_of_no_failure") is True:
        if receipt.get("state") != "passed":
            problems.append("proof without passed state")
        if receipt.get("run_complete") is not True or receipt.get("finished") is not True:
            problems.append("proof without a complete finished run")
        if receipt.get("coverage", {}).get("complete_allocation") is not True:
            problems.append("proof without complete allocation")
        progress = receipt.get("progress", {})
        if progress.get("failed_test_nodes"):
            problems.append("proof despite failed test nodes")
        if progress.get("segments_failed") != 0:
            problems.append("proof despite a failed segment")
        if progress.get("segments_pending") != 0:
            problems.append("proof despite a pending segment")
    return problems


def check_run(run_dir: Path) -> list[str]:
    """Consistency of the receipt with the durable files it names. This catches corruption and
    simple forgery; it cannot make a file written by hand cryptographic evidence."""
    problems = []
    try:
        receipt = load_receipt(run_dir)
    except (SegmentedError, OSError, ValueError) as exc:
        return [f"run.json is not readable as a receipt: {exc}"]
    problems += receipt_problems(receipt)

    collection_path = run_dir / "collection.json"
    nodeids: list[str] = []
    segments: list[list[str]] = []
    if receipt["segmentation"].get("collection_sha256") is not None:
        if not collection_path.exists():
            problems.append("collection.json is missing")
        else:
            try:
                collection = read_json(collection_path)
                nodeids = collection.get("nodeids", [])
                if sha256_json(nodeids) != receipt["segmentation"]["collection_sha256"]:
                    problems.append("collection.json nodeids do not match the receipt digest")
                if collection.get("count") != len(nodeids):
                    problems.append("collection.json count does not match its nodeids")
            except (OSError, ValueError) as exc:
                problems.append(f"collection.json is not readable: {exc}")
        if receipt["coverage"].get("allocated_nodeids_sha256") is not None:
            size = int(receipt["segmentation"]["segment_size"])
            segments = [nodeids[i : i + size] for i in range(0, len(nodeids), size)]
            flat = [n for segment in segments for n in segment]
            if sha256_json(flat) != receipt["coverage"].get("allocated_nodeids_sha256"):
                problems.append(
                    "the receipt allocation digest is not the collection segmented by its own rule"
                )
            if len(segments) != receipt["segmentation"].get("segments_total"):
                problems.append("segments_total does not match the collection and segment size")

    if (
        receipt.get("failure_scope") == "pytest_collection"
        and not (run_dir / "collection.log").exists()
    ):
        problems.append("collection.log is missing for a pytest collection failure")

    states: list[dict[str, Any]] = []
    for index, expected_nodes in enumerate(segments):
        paths = segment_paths(run_dir, index)
        label = f"segment {index:06d}"
        if not paths["state"].exists():
            problems.append(f"{label}: state file is missing")
            continue
        try:
            state = read_json(paths["state"])
        except (OSError, ValueError) as exc:
            problems.append(f"{label}: state file is not readable: {exc}")
            continue
        states.append(state)
        if state.get("schema") != "contabench.segmented_validate_segment.v1":
            problems.append(f"{label}: wrong schema")
        if state.get("segment") != index:
            problems.append(f"{label}: state names another segment")
        if state.get("nodeids") != expected_nodes:
            problems.append(f"{label}: nodeids differ from the collection allocation")
        if state.get("nodeids_sha256") != sha256_json(expected_nodes):
            problems.append(f"{label}: nodeid digest differs from its nodeids")
        if paths["nodes"].exists():
            try:
                if read_json(paths["nodes"]) != expected_nodes:
                    problems.append(f"{label}: nodes file differs from the collection allocation")
            except (OSError, ValueError):
                problems.append(f"{label}: nodes file is not readable")
        attempts = state.get("attempts", [])
        if state.get("state") in ("passed", "failed") and not attempts:
            problems.append(f"{label}: terminal state has no attempt")
        for attempt in attempts:
            an = attempt.get("attempt", "?")
            if attempt.get("state") == "finished":
                for key in ("log", "report"):
                    if key in attempt and not (run_dir / "segments" / attempt[key]).exists():
                        problems.append(f"{label} attempt {an}: {key} file is missing")
                report_name = attempt.get("report")
                if report_name and (run_dir / "segments" / report_name).exists():
                    recomputed = analyze_reports(run_dir / "segments" / report_name, expected_nodes)
                    if recomputed != attempt.get("analysis"):
                        problems.append(
                            f"{label} attempt {an}: stored analysis is not what the report rows give"
                        )
        finished = [a for a in attempts if a.get("state") == "finished"]
        if state.get("state") == "passed":
            if not finished or not passing_segment_attempt(
                finished[-1].get("rc"), finished[-1].get("analysis", {})
            ):
                problems.append(f"{label}: marked passed without a passing finished attempt")
        if state.get("state") == "failed" and not finished:
            problems.append(f"{label}: marked failed without a finished attempt")
        if receipt.get("finished") and state.get("state") == "running":
            problems.append(f"{label}: running although the receipt is finished")

    if segments and len(states) != len(segments):
        problems.append("not every segment has a readable state")
    if states:
        expected_progress = dict(receipt["progress"])
        probe = json.loads(json.dumps(receipt))
        refresh_progress(probe, states)
        for key in (
            "segments_passed",
            "segments_failed",
            "segments_pending",
            "test_nodes_passing_segments",
            "failed_test_nodes",
        ):
            if expected_progress.get(key) != probe["progress"].get(key):
                problems.append(f"progress.{key} is not what the segment states give")

    for step, row in receipt.get("steps", {}).items():
        if row.get("segmented") is True:
            # The durable evidence of the test step is the segment files checked above, not a
            # single make-level attempt: segmentation is exactly what this receipt records.
            continue
        for attempt in row.get("attempts", []):
            if attempt.get("state") == "finished":
                log = attempt.get("log")
                if log and not (run_dir / "steps" / log).exists():
                    problems.append(f"step {step} attempt {attempt.get('attempt')}: log is missing")
        finished = [a for a in row.get("attempts", []) if a.get("state") == "finished"]
        if row.get("state") == "passed" and (not finished or finished[-1].get("rc") != 0):
            problems.append(f"step {step}: marked passed without a zero-exit finished attempt")
        if row.get("state") == "failed" and (not finished or finished[-1].get("rc") == 0):
            problems.append(f"step {step}: marked failed without a nonzero-exit finished attempt")
    if receipt["gate_semantics"].get("accepted_as_make_validate_receipt") is not False:
        problems.append("the receipt claims to be a validate receipt")
    if receipt["gate_semantics"].get("accepted_by_push_gate") is not False:
        problems.append("the receipt claims push-gate acceptance")
    return problems


def print_status(run_dir: Path) -> int:
    receipt = load_receipt(run_dir)
    p = receipt["progress"]
    print(
        f"{run_dir}: {receipt['state']}; steps {p['steps_passed']}/{p['steps_total']}, "
        f"segments {p['segments_passed']}/{receipt['segmentation']['segments_total']} passed, "
        f"{p['segments_failed']} failed, {p['segments_pending']} pending"
    )
    if receipt.get("incomplete_reason"):
        print(f"incomplete: {receipt['incomplete_reason']}")
    print(f"proof_of_no_failure: {'yes' if receipt.get('proof_of_no_failure') else 'no'}")
    if receipt.get("state") == "running":
        lock_state = runner_lock_state(run_dir)
        print(f"runner lock: {lock_state}")
        if lock_state != "active":
            print("the receipt still says running but no active runner is evidenced; use harvest, not a restart, to preserve the interrupted attempt")
    problems = check_run(run_dir)
    for problem in problems:
        print(f"receipt problem: {problem}", file=sys.stderr)
    if problems:
        return 2
    return 0 if receipt.get("proof_of_no_failure") is True else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--python", default=None)
    ap.add_argument("--pytest", default=None)
    ap.add_argument("--ruff", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("run", help="start a resumable segmented validation run")
    p.add_argument("--commit", default="HEAD")
    p.add_argument("--scratch", action="store_true", help="read the commit in a scratch clone")
    p.add_argument("--segment-size", type=int, default=DEFAULT_SEGMENT_SIZE)
    p.add_argument("--run-dir", default=None)
    p.add_argument(
        "--max-segments",
        type=int,
        default=None,
        help="diagnostic partial run; the receipt remains incomplete",
    )
    p.add_argument("--echo", action="store_true")
    p.add_argument(
        "--timeout-seconds",
        type=int,
        default=None,
        help="optional bound for each step/segment process; reaching it is incomplete evidence, never a validation failure",
    )

    p = sub.add_parser("resume", help="resume a run directory")
    p.add_argument("run_dir")
    p.add_argument("--max-segments", type=int, default=None)
    p.add_argument("--echo", action="store_true")
    p.add_argument("--timeout-seconds", type=int, default=None)

    p = sub.add_parser(
        "harvest", help="mark a dead runner's partial state interrupted without rerunning anything"
    )
    p.add_argument("run_dir")

    p = sub.add_parser("status", help="print the honest state of a run directory")
    p.add_argument("run_dir")
    p = sub.add_parser(
        "check", help="check the durable files of a run directory against each other"
    )
    p.add_argument("run_dir")

    args = ap.parse_args(argv)
    tools = Tools(args.python, args.pytest, args.ruff)
    try:
        if args.cmd == "run":
            receipt, run_dir = start_run(
                ROOT,
                args.commit,
                tools,
                args.scratch,
                args.segment_size,
                Path(args.run_dir) if args.run_dir else None,
                args.max_segments,
                args.echo,
                args.timeout_seconds,
            )
            print(f"segmented-validate: receipt: {run_dir / 'run.json'}")
        elif args.cmd == "resume":
            run_dir = Path(args.run_dir).resolve()
            receipt = resume_run(run_dir, tools, args.max_segments, args.echo, args.timeout_seconds)
            print(f"segmented-validate: receipt: {run_dir / 'run.json'}")
        elif args.cmd == "harvest":
            run_dir = Path(args.run_dir).resolve()
            receipt, changed = harvest_interrupted_run(run_dir)
            print(
                f"segmented-validate: harvest: {receipt['state']}"
                + ("; dead running work marked interrupted" if changed else "; nothing to harvest")
            )
            print("nothing was rerun; this is incomplete evidence, never a validation failure or pass")
            return 0 if receipt.get("state") != "running" else 1
        elif args.cmd == "check":
            problems = check_run(Path(args.run_dir).resolve())
            if problems:
                for problem in problems:
                    print(f"segmented-validate-check: {problem}", file=sys.stderr)
                return 2
            print("segmented-validate-check: the durable files are consistent; nothing was rerun")
            return 0
        else:
            return print_status(Path(args.run_dir).resolve())
    except RunnerInterrupted as exc:
        print(
            f"segmented-validate: interrupted by {exc.signal_name}; partial receipt is in run.json",
            file=sys.stderr,
        )
        return 130
    except (SegmentedError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"segmented-validate: {exc}", file=sys.stderr)
        return 2
    problems = check_run(run_dir)
    if problems:
        print(
            "segmented-validate: internally inconsistent receipt: " + "; ".join(problems),
            file=sys.stderr,
        )
        return 2
    if receipt.get("proof_of_no_failure") is True:
        print(
            "segmented-validate: complete segmented evidence: every collected node was in a passing segment"
        )
        return 0
    if receipt.get("state") == "failed":
        print("segmented-validate: validation failed; see run.json and the step/segment logs")
        return 1
    print("segmented-validate: incomplete; resume the same run directory to continue")
    return 1


if __name__ == "__main__":
    sys.exit(main())
