"""What the committed statute-mutant report is still evidence of, read from content and not from a hash.

`scripts/statute_mutants.py --check` answers one question: are the hashed files of this tree the
bytes the run was made on? Any commit that adds a test answers it with no, and a new run takes
over an hour (`ISSUES.md` 21). Between "the same bytes" and "behind" this script reads what
differs and says, row by row, what the difference can do to the report:

- a Python file whose syntax tree is the one the run had (comments, blank lines, layout) is the
  kind of change the run's own control makes: bytes move and behaviour does not;
- a test file that was added cannot change what an existing test did on a mutant, so a kill still
  stands on the tests the row names; it can fail on a survivor, so a survivor is not reverified;
- a test file that was changed or removed takes the tests of that file out of every row, and a
  row with no test left is not supported;
- a change to an engine file, to `conftest.py` or to a data file under `tests/` can move any row.

The result is one of six classes, strongest first (`CLASSES`). The class is a reading of files,
not a run: no mutant is planted and no test is started. Which class a tag, a paper or a merge
may rest on is the owner's decision (closure gate `issue-21-mutant-report-policy`) and is not
made here: `--check` fails only when the committed record is not what the tree gives or a file
that states the report's state is behind the tree, and `--require CLASS` is for a caller who has
been told which class to hold.

A statement of the report's state that is written into a file (the freshness file, the origin
file, this script's record) is a typed claim: true of the commit it was written on, and silent
about every later one. `typed_claims` sets each against what the tree gives now.

The bytes the run was made on are read from the commit the report names and are used only when
their SHA-256 is the one the report recorded; a clone without that commit cannot call any change
a change of comments, and says so. `--history` reads every report the branch has carried, takes
each as if it had not been replaced, classifies it against the tree of the run that replaced it,
and sets what this script would have said against what that run found.

    python scripts/statute_report_adoption.py                 # write the record and the history
    python scripts/statute_report_adoption.py --check         # both are what the tree gives
    python scripts/statute_report_adoption.py --check --require kills_supported
    python scripts/statute_report_adoption.py --candidate PATH  # a report made elsewhere, read
                                                                # against this tree; writes nothing
    python scripts/statute_report_adoption.py --status

Limits, also written into the record: scripts, data files and documents that tests read are not
compared (as with `--check` of the mutant script); a test that reads another test file is found
by its imports and by the file's name in a string, and one that lists a directory is not found;
a syntax tree equal to the run's does not cover a test that reads source lines or line numbers.

No model is called and no network is used.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
RECORD_REL = "data/manifests/statute_report_adoption.json"
HISTORY_REL = "data/manifests/statute_report_adoption_history.json"
SCHEMA = "contabench.statute_report_adoption.v1"
HISTORY_SCHEMA = "contabench.statute_report_adoption_history.v1"
WITHDRAWN_GLOB = "data/withdrawn/statute_mutants_report_*/withdrawal.json"
WITHDRAWAL_SCHEMA = "contabench.statute_report_withdrawal.v1"
DECISIONS_REL = "DECISIONS.md"
GATE = "issue-21-mutant-report-policy"

CLASSES = (
    "identical",
    "identical_but_for_files_never_run",
    "equivalent",
    "kills_supported",
    "partly_supported",
    "not_supported",
)
CLASS_MEANS = {
    "identical": "every hashed file is the bytes the run was made on",
    "identical_but_for_files_never_run": (
        "the only files that differ are test files the run left out as a whole (D105)"
    ),
    "equivalent": (
        "every other file that differs has the syntax tree the run had, and every mutant of a "
        "mutated file gives the same syntax tree planted in either: no row is expected to move"
    ),
    "kills_supported": (
        "no engine or shared test file moved in behaviour; every killed row names a test of "
        "a file that did not move and reads no file that moved; survivors are not reverified "
        "when a test file was added or changed"
    ),
    "partly_supported": (
        "as kills_supported, but the rows listed under kills_not_supported name no test that "
        "still stands"
    ),
    "not_supported": "a difference that can move any row, or the bytes of the run are not at hand",
}
LIMITS = [
    "a reading of files: no mutant was planted and no test was run for this record",
    "scripts, data files and documents that tests read are not compared; a change there can "
    "move a row or put a test on the control list, and this record does not see it",
    "a test that reads another test file is found by an import of its module name or by its "
    "file name in a string; a test that lists a directory is not found",
    "a file the run left out as a whole (D105) is not followed to the files that name it",
    "an equal syntax tree does not cover a test that reads source lines, line numbers or "
    "comments; such a test is a byte gate of the run's control when the file is a mutated one, "
    "and is not covered when it is another file",
    "a kill that stands rests on the tests the row names; the control list of a new run can "
    "be longer than the report's, and a named test that entered it would no longer count",
    "an added test file is taken to change no existing test; a file that pytest cannot "
    "collect is refused, a plugin or fixture that reaches other files from a test module is not",
]


def _load_mutants_script(root: Path = ROOT):
    spec = importlib.util.spec_from_file_location(
        "statute_mutants_for_adoption", root / "scripts/statute_mutants.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sm = _load_mutants_script()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- trees


class MemoryTree:
    """Files given as bytes. The tests use it; so does a report whose bytes are in hand."""

    def __init__(self, files: dict[str, bytes]) -> None:
        self._files = dict(files)

    def hashes(self) -> dict[str, str]:
        return {rel: _sha(data) for rel, data in sorted(self._files.items())}

    def read(self, rel: str) -> bytes | None:
        return self._files.get(rel)


class WorkingTree:
    """The hashed files of a directory, as `scripts/statute_mutants.py` lists them."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._rels = sm.suite_files(root)

    def hashes(self) -> dict[str, str]:
        return {rel: _sha((self.root / rel).read_bytes()) for rel in self._rels}

    def read(self, rel: str) -> bytes | None:
        path = self.root / rel
        return path.read_bytes() if rel in self._rels and path.is_file() else None


class CommitTree:
    """The hashed files of a commit of a clone. Empty when the clone does not hold the commit."""

    def __init__(self, repo: Path, commit: str | None) -> None:
        self.repo, self.commit = repo, commit
        self._files: dict[str, bytes] | None = None

    def available(self) -> bool:
        if not self.commit or not (self.repo / ".git").exists():
            return False
        return (
            subprocess.run(
                ["git", "cat-file", "-e", f"{self.commit}^{{commit}}"],
                cwd=self.repo,
                capture_output=True,
            ).returncode
            == 0
        )

    def _load(self) -> dict[str, bytes]:
        if self._files is None:
            self._files = {}
            if self.available():
                listed = subprocess.run(
                    ["git", "ls-tree", "-r", "-z", self.commit, "--", *sm.SUITE_DIRS],
                    cwd=self.repo,
                    check=True,
                    capture_output=True,
                ).stdout.split(b"\0")
                for line in listed:
                    if not line:
                        continue
                    meta, name = line.split(b"\t", 1)
                    mode, kind, blob = meta.decode().split()
                    if kind != "blob" or mode == "120000":
                        continue
                    self._files[name.decode("utf-8")] = subprocess.run(
                        ["git", "cat-file", "blob", blob],
                        cwd=self.repo,
                        check=True,
                        capture_output=True,
                    ).stdout
        return self._files

    def hashes(self) -> dict[str, str]:
        return {rel: _sha(data) for rel, data in sorted(self._load().items())}

    def read(self, rel: str) -> bytes | None:
        return self._load().get(rel)


# ---------------------------------------------------------------- one file


def role_of(rel: str) -> str:
    """`source`, `test_module`, `test_helper` (a Python file tests import) or `test_shared`."""
    if not rel.startswith("tests/"):
        return "source"
    name = PurePosixPath(rel).name
    if not name.endswith(".py") or name in ("conftest.py", "__init__.py"):
        return "test_shared"
    if name.startswith("test_") or name.endswith("_test.py"):
        return "test_module"
    return "test_helper"


def _tree_of(data: bytes) -> str | None:
    try:
        return ast.dump(ast.parse(data))
    except (SyntaxError, ValueError):
        return None


def same_syntax_tree(old: bytes, new: bytes) -> bool:
    a, b = _tree_of(old), _tree_of(new)
    return a is not None and a == b


def mutants_agree(rel: str, old: bytes, new: bytes, mutants) -> str | None:
    """Why a mutated file is not the run's file under its mutants; None when it is."""
    try:
        old_text, new_text = old.decode("utf-8"), new.decode("utf-8")
    except UnicodeDecodeError:
        return "not UTF-8"
    for mid, mrel, _kind, _what, anchor, repl in mutants:
        if mrel != rel:
            continue
        if old_text.count(anchor) != 1 or new_text.count(anchor) != 1:
            return f"the anchor of {mid} does not occur exactly once in both"
        if not same_syntax_tree(
            old_text.replace(anchor, repl).encode("utf-8"),
            new_text.replace(anchor, repl).encode("utf-8"),
        ):
            return f"{mid} planted in the two files does not give one syntax tree"
    return None


def _references(data: bytes) -> tuple[set[str], list[str]]:
    """(module names a file imports, its string constants)."""
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError):
        return set(), []
    names: set[str] = set()
    strings: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.update(alias.name.split("."))
        elif isinstance(node, ast.ImportFrom):
            names.update((node.module or "").split("."))
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            strings.append(node.value)
    return names, strings


def readers_of(moved: set[str], new_tree, candidates: list[str]) -> dict[str, str]:
    """Test files that import or name a file of `moved`, followed until nothing is added."""
    found: dict[str, str] = {}
    parsed = {rel: _references(new_tree.read(rel) or b"") for rel in candidates}
    frontier = set(moved)
    while frontier:
        nxt: set[str] = set()
        for target in sorted(frontier):
            name = PurePosixPath(target).name
            stem = name[:-3] if name.endswith(".py") else None
            for rel, (names, strings) in parsed.items():
                if rel in found or rel in moved or rel == target:
                    continue
                if stem and stem in names:
                    found[rel] = f"imports {stem} ({target})"
                elif any(name in s for s in strings):
                    found[rel] = f"names {name} in a string ({target})"
                else:
                    continue
                nxt.add(rel)
        frontier = nxt
    return dict(sorted(found.items()))


# ---------------------------------------------------------------- the classification


def classify(
    report: dict | None,
    old_source,
    new_tree,
    *,
    mutants_sha256: str | None = None,
    mutants=None,
    never_run_files: tuple[str, ...] | None = None,
    regeneration_gates: tuple[str, ...] | None = None,
) -> dict:
    """What `report` is still evidence of on `new_tree`.

    `old_source` gives the bytes the run was made on (a tree, or None); a file is used only when
    its hash is the one the report recorded.
    """
    mutants = sm.MUTANTS if mutants is None else mutants
    mutants_sha256 = sm.mutants_sha256() if mutants_sha256 is None else mutants_sha256
    never_run_files = sm.NEVER_RUN_FILES if never_run_files is None else never_run_files
    gates = set(sm.REGENERATION_GATES if regeneration_gates is None else regeneration_gates)
    mutated = {m[1] for m in mutants}

    blocking: list[str] = []
    if not report:
        return _result("not_supported", ["no report file"], [], {}, {}, None)
    suite = report.get("suite_file_sha256")
    if not suite:
        return _result(
            "not_supported",
            ["the report records no hash of the source and test files it was run on"],
            [],
            {},
            {},
            report,
        )
    if report.get("mutants_sha256") != mutants_sha256:
        blocking.append("the mutant list changed")
    for rel, sha in sorted(report.get("mutated_file_sha256", {}).items()):
        if suite.get(rel) != sha:
            blocking.append(f"the report hashes {rel} twice and the two differ")
    now = new_tree.hashes()

    exempt = set()
    for rel in never_run_files:
        if rel not in report.get("tests_not_run", {}):
            continue
        data = new_tree.read(rel)
        if data is not None and _tree_of(data) is None:
            continue
        exempt.add(rel)

    files: list[dict] = []
    moved: set[str] = set()  # test files whose tests no row may rest on
    opened = False  # a test can now fail that the run did not have
    for rel in sorted(set(suite) | set(now)):
        if suite.get(rel) == now.get(rel):
            continue
        how = "added" if rel not in suite else "removed" if rel not in now else "changed"
        role = role_of(rel)
        row = {"path": rel, "how": how, "role": role}
        if rel in exempt:
            row.update(effect="none", why="no test of the file is run on a mutant (D105)")
            files.append(row)
            continue
        new = new_tree.read(rel)
        old = None
        if how != "added":
            data = old_source.read(rel) if old_source is not None else None
            old = data if data is not None and _sha(data) == suite[rel] else None
            row["bytes_of_the_run"] = (
                "at hand, hash as recorded" if old is not None else "not at hand"
            )
        if how == "changed" and rel.endswith(".py") and old is not None and new is not None:
            if not same_syntax_tree(old, new):
                row["syntax_tree"] = "differs"
            elif rel in mutated and mutants_agree(rel, old, new, mutants):
                row["syntax_tree"] = "same, but " + mutants_agree(rel, old, new, mutants)
            else:
                row["syntax_tree"] = "same"
                row.update(effect="none", why="the syntax tree is the one the run had")
                files.append(row)
                continue
        elif how == "changed":
            row["syntax_tree"] = "not compared"
        if role in ("source", "test_shared"):
            row.update(effect="every_row", why=f"a {role.replace('_', ' ')} file {how}")
            blocking.append(f"{rel} {how}")
        elif new is not None and _tree_of(new) is None:
            row.update(effect="every_row", why="pytest cannot collect a file that does not parse")
            blocking.append(f"{rel} does not parse")
        else:
            moved.add(rel)
            if how == "removed":
                row.update(effect="rows_resting_on_it", why="its tests are gone")
            elif role == "test_helper":
                row.update(effect="rows_resting_on_its_readers", why=f"a helper tests import {how}")
                opened = True
            elif how == "added":
                row.update(effect="survivors", why="its tests were run on no mutant")
                opened = True
            else:
                row.update(
                    effect="rows_resting_on_it_and_survivors",
                    why="its tests are not the ones the run had",
                )
                opened = True
        files.append(row)

    candidates = [
        r for r in now if r.startswith("tests/") and r.endswith(".py") and r not in exempt
    ]
    readers = readers_of(moved, new_tree, candidates) if moved and not blocking else {}
    fallen = moved | set(readers)

    rows = {
        "kills_supported": [],
        "kills_standing_only_on_a_regeneration_gate": [],
        "kills_not_supported": [],
        "survivors_holding": [],
        "survivors_not_reverified": [],
    }
    lost: dict[str, list[str]] = {}
    standing: dict[str, list[str]] = {}
    for r in report.get("rows", []):
        if not r["killed_by_behaviour_test"]:
            key = "survivors_not_reverified" if blocking or opened else "survivors_holding"
            rows[key].append(r["id"])
            continue
        stand = []
        for test in r["behaviour_tests_failing"]:
            rel = test.split("::", 1)[0]
            if "::" in test and not blocking and rel in now and rel not in fallen:
                stand.append(test)
        gone = [t for t in r["behaviour_tests_failing"] if t not in stand]
        if gone:
            lost[r["id"]] = gone
        standing[r["id"]] = stand
        if not stand:
            rows["kills_not_supported"].append(r["id"])
        elif all(t in gates for t in stand):
            rows["kills_standing_only_on_a_regeneration_gate"].append(r["id"])
        else:
            rows["kills_supported"].append(r["id"])

    if blocking:
        cls = "not_supported"
    elif not files:
        cls = "identical"
    elif all(f["path"] in exempt for f in files):
        cls = "identical_but_for_files_never_run"
    elif all(f["effect"] == "none" for f in files):
        cls = "equivalent"
    elif rows["kills_not_supported"]:
        cls = "partly_supported"
    else:
        cls = "kills_supported"
    out = _result(cls, blocking, files, rows, lost, report)
    out["test_files_reading_a_file_that_moved"] = readers
    out["standing_tests"] = standing
    return out


def _result(cls, blocking, files, rows, lost, report) -> dict:
    return {
        "evidence_class": cls,
        "not_supported_because": blocking,
        "files_that_differ": files,
        "test_files_reading_a_file_that_moved": {},
        "rows": rows,
        "tests_a_killed_row_no_longer_rests_on": dict(sorted(lost.items())),
        "standing_tests": {},
    }


def at_least(cls: str, required: str) -> bool:
    return CLASSES.index(cls) <= CLASSES.index(required)


# ---------------------------------------------------------------- the record of this tree


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def typed_claims(root: Path) -> list[dict]:
    """Files that state the report's state, each against what the tree gives now."""
    out = []
    fresh_path = root / sm.FRESHNESS.relative_to(sm.ROOT)
    committed = _read_json(fresh_path)
    gives = sm.freshness(root)
    out.append(
        {
            "file": str(sm.FRESHNESS.relative_to(sm.ROOT)),
            "claims": None if committed is None else committed.get("state"),
            "tree_gives": gives["state"],
            "stale": committed != gives,
            "rebuilt_by": "make statute-mutants-freshness",
        }
    )
    origin_path = root / sm.ORIGIN.relative_to(sm.ROOT)
    if origin_path.exists():
        problems = sm.origin_problems(root)
        out.append(
            {
                "file": str(sm.ORIGIN.relative_to(sm.ROOT)),
                "claims": "describes the committed report",
                "tree_gives": "; ".join(problems) or "it names the committed report by its hash",
                "stale": bool(problems),
                "rebuilt_by": "by hand, or deleted once the report is replaced",
            }
        )
    return out


def policy_options(cls: str) -> list[dict]:
    """The readings the owner can choose between. None is in force; none is recommended."""
    rows = [
        (
            "identical",
            "only the bytes of the run count (the rule of D089 and D105, as today)",
            "every merge that adds a test owes a full run before the report is quoted",
        ),
        (
            "equivalent",
            "a difference of comments and layout also counts",
            "nothing is owed for a formatting change; a test added still owes a full run",
        ),
        (
            "kills_supported",
            "kills count while a named test stands; survivors are quoted as not reverified",
            "a full run is owed before a tag or a paper quotes the survivors, and whenever a "
            "row loses its last test or an engine file moves",
        ),
    ]
    return [
        {
            "require": level,
            "means": means,
            "owes": owes,
            "met_on_this_tree": at_least(cls, level),
        }
        for level, means, owes in rows
    ]


def record(root: Path = ROOT) -> dict:
    report_path = root / sm.REPORT.relative_to(sm.ROOT)
    report = _read_json(report_path)
    commit = ((report or {}).get("run_on") or {}).get("commit")
    old = CommitTree(root, commit)
    result = classify(report, old if old.available() else None, WorkingTree(root))
    result.pop("standing_tests")
    return {
        "schema": SCHEMA,
        "what": (
            "what data/manifests/statute_mutants_report.json is still evidence of on the tree "
            "this file is committed with, read from the files that differ from the run"
        ),
        "written_by": "scripts/statute_report_adoption.py; no mutant planted, no test run",
        "holds_for": (
            "the tree this file is committed with; make statute-report-adoption-check exits 1 "
            "when it is not what the tree gives, and make validate does not run that check"
        ),
        "decides_nothing": (
            f"which class is enough is the owner's (closure gate {GATE}, open); no class is "
            "accepted or refused by this file"
        ),
        "report": {
            "path": str(sm.REPORT.relative_to(sm.ROOT)),
            "sha256": _sha(report_path.read_bytes()) if report_path.exists() else None,
            "run_on": (report or {}).get("run_on"),
            "n_mutants": (report or {}).get("n_mutants"),
            "survivors": (report or {}).get("survivors"),
        },
        "bytes_of_the_run": {
            "read_from_commit": commit,
            "commit_is_in_this_clone": old.available(),
        },
        "hash_state": sm.freshness(root)["state"],
        "classes_strongest_first": [{"class": c, "means": CLASS_MEANS[c]} for c in CLASSES],
        **result,
        "typed_claims": typed_claims(root),
        "policy_options_none_in_force": policy_options(result["evidence_class"]),
        "limits": LIMITS,
    }


def render(doc: dict) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------- reports the branch carried


def carried_reports(root: Path = ROOT) -> list[dict]:
    """Every run the branch committed a report of, oldest first, as last committed."""
    rel = str(sm.REPORT.relative_to(sm.ROOT))
    commits = subprocess.run(
        ["git", "log", "--reverse", "--format=%H", "--", rel],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    runs: dict[str, dict] = {}
    for commit in commits:
        shown = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=root, capture_output=True)
        if shown.returncode != 0:
            continue
        report = json.loads(shown.stdout.decode("utf-8"))
        run = (report.get("run_on") or {}).get("commit")
        if not run or not report.get("suite_file_sha256"):
            continue
        sha = _sha(shown.stdout)
        before = runs.pop(run, None)
        if before is not None and before["report_sha256"] == sha:
            # The same bytes committed again (a report restored after a withdrawal) are the
            # report of the commit that first carried them, not a new one.
            commit = before["committed_in"]
        runs[run] = {"committed_in": commit, "report_sha256": sha, "report": report}
    return list(runs.values())


def _decision_entry(root: Path, ident: str) -> str | None:
    """The text of one `DECISIONS.md` entry, heading to the next heading; None when absent."""
    path = root / DECISIONS_REL
    if not path.is_file():
        return None
    out: list[str] | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            if out is not None:
                break
            head = line.split(" — ", 1)[-1]
            if head.startswith(f"{ident}:"):
                out = [line]
        elif out is not None:
            out.append(line)
    return None if out is None else "\n".join(out)


def withdrawals(root: Path, runs: list[dict]) -> tuple[list[dict], list[str]]:
    """Withdrawal records that hold, and why each other one does not.

    A record that does not hold withdraws nothing: its report stays in the chain of runs and is
    read as a run that replaced the one before it. Each record is held to its own fields, to
    the bytes kept beside it, to the reports the branch carried, to the report the tree holds
    and to the `DECISIONS.md` entry it names.
    """
    held: list[dict] = []
    problems: list[str] = []
    committed = root / sm.REPORT.relative_to(sm.ROOT)
    committed_sha = _sha(committed.read_bytes()) if committed.is_file() else None
    by_sha = {r["report_sha256"]: r for r in runs}
    seen: set[str] = set()
    for path in sorted(root.glob(WITHDRAWN_GLOB)):
        rel = path.relative_to(root).as_posix()

        def refuse(why: str, rel: str = rel) -> None:
            problems.append(f"{rel}: {why}; nothing is withdrawn by it")

        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError):
            refuse("not JSON")
            continue
        gone = doc.get("withdrawn_report") if isinstance(doc, dict) else None
        back = doc.get("replaced_report") if isinstance(doc, dict) else None
        if not isinstance(gone, dict) or not isinstance(back, dict):
            refuse("no withdrawn_report or no replaced_report object")
            continue
        if doc.get("schema") != WITHDRAWAL_SCHEMA or doc.get("status") != "withdrawn":
            refuse(f"schema is not {WITHDRAWAL_SCHEMA} or status is not the word withdrawn")
            continue
        sha, run = gone.get("sha256"), gone.get("run_on_commit")
        kept = gone.get("preserved_at")
        expected = f"{PurePosixPath(rel).parent}/{committed.name}"
        if kept != expected:
            refuse(f"preserved_at is not {expected}")
            continue
        if not (root / kept).is_file() or _sha((root / kept).read_bytes()) != sha:
            refuse("the preserved bytes are missing or are not the SHA-256 the record gives")
            continue
        carried = by_sha.get(sha)
        if carried is None or carried["report"]["run_on"]["commit"] != run:
            refuse("no report the branch carried has that SHA-256 and that run commit")
            continue
        if carried["committed_in"] != gone.get("committed_in"):
            refuse("committed_in is not the commit that last carried the report")
            continue
        if sha in seen:
            refuse("another record already withdraws that report")
            continue
        if committed_sha == sha:
            refuse("the withdrawn report is still the report of the tree")
            continue
        before = by_sha.get(back.get("sha256"))
        if (
            before is None
            or before is carried
            or before["report"]["run_on"]["commit"] != back.get("run_on_commit")
        ):
            refuse("replaced_report is not another report the branch carried")
            continue
        ident = doc.get("decision")
        entry = _decision_entry(root, ident) if isinstance(ident, str) else None
        if entry is None or sha not in entry or "**Reversal clause:**" not in entry:
            refuse(
                f"no {DECISIONS_REL} entry of that number names the SHA-256 of the withdrawn "
                "report and carries a reversal clause"
            )
            continue
        if doc.get("cause") is not None and not isinstance(doc.get("cause"), str):
            refuse("cause is neither null nor a sentence")
            continue
        seen.add(sha)
        held.append(
            {
                "record": rel,
                "record_sha256": _sha(path.read_bytes()),
                "decision": ident,
                "withdrawn_on": doc.get("withdrawn_on"),
                "cause": doc.get("cause"),
                "preserved_at": kept,
                "carried": carried,
                "replaced": before,
            }
        )
    return held, problems


def _transition(root: Path, a: dict, b: dict) -> dict:
    ra, rb = a["report"], b["report"]
    old, new = CommitTree(root, ra["run_on"]["commit"]), CommitTree(root, rb["run_on"]["commit"])
    head = {
        "report_of": ra["run_on"]["commit"],
        "report_sha256": a["report_sha256"],
        "read_against_the_run_of": rb["run_on"]["commit"],
        "later_report_sha256": b["report_sha256"],
    }
    if not old.available() or not new.available():
        return {**head, "read": False, "why_not": "a run commit is not in this clone"}
    if new.hashes() != rb["suite_file_sha256"]:
        return {
            **head,
            "read": False,
            "why_not": "the later run was not made on its commit's files",
        }
    got = classify(ra, old, new, mutants_sha256=rb.get("mutants_sha256"))
    later = {r["id"]: r for r in rb["rows"]}
    control = set(rb.get("control_failures_not_counted_as_kills", []))
    earlier = {r["id"]: r for r in ra["rows"]}

    def killed(ids):
        return sorted(i for i in ids if i in later and later[i]["killed_by_behaviour_test"])

    def survived(ids):
        return sorted(i for i in ids if i in later and not later[i]["killed_by_behaviour_test"])

    tests = {
        "fails_again_on_the_mutant": 0,
        "on_the_later_control_list": [],
        "not_listed": [],
        "not_listed_and_the_later_row_stopped_at_an_earlier_stage": 0,
    }
    for mid, names in sorted(got["standing_tests"].items()):
        for name in names:
            if mid in later and name in later[mid]["behaviour_tests_failing"]:
                tests["fails_again_on_the_mutant"] += 1
            elif name in control:
                tests["on_the_later_control_list"].append(f"{mid}: {name}")
            elif mid in later and later[mid]["decided_at"] != earlier[mid]["decided_at"]:
                tests["not_listed_and_the_later_row_stopped_at_an_earlier_stage"] += 1
            else:
                tests["not_listed"].append(f"{mid}: {name}")
    rows = got["rows"]
    said_killed = rows.get("kills_supported", []) + rows.get(
        "kills_standing_only_on_a_regeneration_gate", []
    )
    refuted = [f"{i}: said killed, the later run has it surviving" for i in survived(said_killed)]
    refuted += [
        f"{i}: said still surviving, the later run has it killed"
        for i in killed(rows.get("survivors_holding", []))
    ]
    by_effect: dict[str, int] = {}
    for f in got["files_that_differ"]:
        key = f"{f['role']} {f['how']}: {f['effect']}"
        by_effect[key] = by_effect.get(key, 0) + 1
    return {
        **head,
        "read": True,
        "evidence_class": got["evidence_class"],
        "not_supported_because": got["not_supported_because"][:12],
        "n_not_supported_because": len(got["not_supported_because"]),
        "files_that_differ": dict(sorted(by_effect.items())),
        "test_files_reading_a_file_that_moved": sorted(got["test_files_reading_a_file_that_moved"]),
        "said": {key: len(value) for key, value in rows.items()},
        "the_later_run_found": {
            "kills_said_to_stand_killed_again": len(killed(said_killed)),
            "kills_said_to_stand_surviving": survived(said_killed),
            "kills_not_supported_killed_again": len(killed(rows.get("kills_not_supported", []))),
            "kills_not_supported_surviving": survived(rows.get("kills_not_supported", [])),
            "survivors_said_to_hold_surviving": survived(rows.get("survivors_holding", [])),
            "survivors_said_to_hold_killed": killed(rows.get("survivors_holding", [])),
            "survivors_not_reverified_surviving": survived(
                rows.get("survivors_not_reverified", [])
            ),
            "survivors_not_reverified_killed": killed(rows.get("survivors_not_reverified", [])),
            "tests_said_to_stand": tests,
        },
        "refuted": refuted,
    }


def _hits(transitions: list[dict], key: str) -> int:
    return sum(len(t["the_later_run_found"]["tests_said_to_stand"][key]) for t in transitions)


def history(root: Path = ROOT) -> dict:
    carried = carried_reports(root)
    held, withdrawal_problems = withdrawals(root, carried)
    gone = {w["carried"]["report_sha256"] for w in held}
    runs = [r for r in carried if r["report_sha256"] not in gone]
    transitions = [_transition(root, a, b) for a, b in zip(runs, runs[1:], strict=False)]
    read = [t for t in transitions if t["read"]]
    withdrawn = [
        {
            "run_on": w["carried"]["report"]["run_on"]["commit"],
            "committed_in": w["carried"]["committed_in"],
            "report_sha256": w["carried"]["report_sha256"],
            "preserved_at": w["preserved_at"],
            "withdrawal_record": w["record"],
            "withdrawal_record_sha256": w["record_sha256"],
            "decision": w["decision"],
            "withdrawn_on": w["withdrawn_on"],
            "cause": w["cause"],
            "read_as": (
                "kept, not accepted: the reading below is what the history said while this "
                "report stood as the run that replaced the one named; it is not counted in "
                "summary.refuted or the two summary test counts, and it is not erased"
            ),
            "as_read_while_it_stood": _transition(root, w["replaced"], w["carried"]),
        }
        for w in held
    ]
    withdrawn_read = [w["as_read_while_it_stood"] for w in withdrawn]
    withdrawn_read = [t for t in withdrawn_read if t["read"]]
    return {
        "schema": HISTORY_SCHEMA,
        "what": (
            "every statute-mutant report this branch committed that hashes its suite, read "
            "against the tree of the run that replaced it as if that run had not been made, "
            "and what the classification said set against what that run found"
        ),
        "written_by": "scripts/statute_report_adoption.py; reads git history, plants and runs nothing",
        "what_it_is_not": (
            "a test of the classification on a tree where a row moved: where every later run "
            "found the verdicts the earlier report had, nothing here could have refuted a "
            "weaker rule either. The transitions are the ones this branch happened to have"
        ),
        "reports_not_read": (
            "a committed report that names no commit or hashes no suite (the reports before "
            "D089) is left out: there is no tree to read it against"
        ),
        "withdrawn_reports": (
            f"a report with a withdrawal record ({WITHDRAWN_GLOB}) that holds is not a run of "
            "the chain: no earlier report is read against it and it is read against no later "
            "one. It is listed under withdrawn_runs with the reading it gave while it stood. "
            "A record that does not hold withdraws nothing and is named under "
            "withdrawal_problems. A withdrawal measures nothing and is no finding about a row"
        ),
        "runs": [
            {
                "run_on": r["report"]["run_on"]["commit"],
                "committed_in": r["committed_in"],
                "report_sha256": r["report_sha256"],
            }
            for r in runs
        ],
        "transitions": transitions,
        "withdrawn_runs": withdrawn,
        "withdrawal_problems": withdrawal_problems,
        "summary": {
            "transitions": len(transitions),
            "read": len(read),
            "by_class": {
                c: sum(t["evidence_class"] == c for t in read)
                for c in CLASSES
                if any(t["evidence_class"] == c for t in read)
            },
            "refuted": [f"{t['report_of'][:7]}: {line}" for t in read for line in t["refuted"]],
            "tests_said_to_stand_and_on_a_later_control_list": _hits(
                read, "on_the_later_control_list"
            ),
            "tests_said_to_stand_and_not_listed_by_the_later_run": _hits(read, "not_listed"),
            "withdrawn": {
                "reports": len(withdrawn),
                "read": len(withdrawn_read),
                "refuted_by_a_withdrawn_run": [
                    f"{t['report_of'][:7]}: {line}" for t in withdrawn_read for line in t["refuted"]
                ],
                "tests_said_to_stand_and_on_a_withdrawn_control_list": _hits(
                    withdrawn_read, "on_the_later_control_list"
                ),
                "tests_said_to_stand_and_not_listed_by_a_withdrawn_run": _hits(
                    withdrawn_read, "not_listed"
                ),
            },
        },
    }


# ---------------------------------------------------------------- a report made elsewhere


def candidate(path: Path, root: Path = ROOT) -> dict:
    """A report file from another place, read against this tree. Nothing is copied or written."""
    report = json.loads(path.read_text(encoding="utf-8"))
    commit = (report.get("run_on") or {}).get("commit")
    old = CommitTree(root, commit)
    got = classify(report, old if old.available() else None, WorkingTree(root))
    got.pop("standing_tests")
    committed = _read_json(root / sm.REPORT.relative_to(sm.ROOT)) or {}
    ours = {r["id"]: r for r in committed.get("rows", [])}
    theirs = {r["id"]: r for r in report.get("rows", [])}
    moved = sorted(
        i
        for i in set(ours) | set(theirs)
        if i not in ours
        or i not in theirs
        or ours[i]["killed_by_behaviour_test"] != theirs[i]["killed_by_behaviour_test"]
    )
    return {
        "candidate": str(path),
        "candidate_sha256": _sha(path.read_bytes()),
        "run_on": report.get("run_on"),
        "is_the_committed_report": _sha(path.read_bytes())
        == _sha((root / sm.REPORT.relative_to(sm.ROOT)).read_bytes()),
        "run_with_tracked_files_changed": bool(
            (report.get("run_on") or {}).get("tracked_files_changed")
        ),
        "bytes_of_the_run": {
            "read_from_commit": commit,
            "commit_is_in_this_clone": old.available(),
        },
        **got,
        "against_the_committed_report": {
            "rows_with_another_verdict_or_missing": moved,
            "same_tests_failing_in_every_row": all(
                i in ours
                and ours[i]["behaviour_tests_failing"] == theirs[i]["behaviour_tests_failing"]
                for i in theirs
            ),
        },
        "adoption": (
            "not performed. A report is adopted by copying the file byte for byte, writing the "
            "origin file by hand and running make statute-report-adoption; whether a class "
            f"below identical may be adopted is the owner's (closure gate {GATE})"
        ),
    }


# ---------------------------------------------------------------- command line


def check(root: Path = ROOT, require: str | None = None) -> int:
    rc = 0
    doc = record(root)
    for rel, gives in ((RECORD_REL, doc), (HISTORY_REL, None)):
        path = root / rel
        if not path.exists():
            print(f"{rel}: not in the tree: make statute-report-adoption", file=sys.stderr)
            rc = max(rc, 1)
            continue
        if gives is None:
            if not (root / ".git").exists():
                print(f"{rel}: not compared, this tree has no git history", file=sys.stderr)
                rc = max(rc, 3)
                continue
            gives = history(root)
            for problem in gives["withdrawal_problems"]:
                print(f"withdrawal refused: {problem}", file=sys.stderr)
                rc = max(rc, 1)
            if not all(
                t["read"]
                for t in gives["transitions"]
                + [w["as_read_while_it_stood"] for w in gives["withdrawn_runs"]]
            ):
                print(f"{rel}: not compared, a run commit is not in this clone", file=sys.stderr)
                rc = max(rc, 3)
                continue
        if path.read_text(encoding="utf-8") == render(gives):
            print(f"{rel} is what this tree gives")
        elif rel == RECORD_REL and not doc["bytes_of_the_run"]["commit_is_in_this_clone"]:
            print(
                f"{rel}: cannot be derived again here: the commit of the run is not in this "
                "clone, so no change can be read as a change of comments",
                file=sys.stderr,
            )
            rc = max(rc, 3)
        else:
            print(
                f"{rel} is not what this tree gives: make statute-report-adoption", file=sys.stderr
            )
            rc = max(rc, 1)
    for claim in doc["typed_claims"]:
        if claim["stale"]:
            print(
                f"stale typed claim: {claim['file']} says {claim['claims']!r}; the tree gives "
                f"{claim['tree_gives']!r} ({claim['rebuilt_by']})",
                file=sys.stderr,
            )
            rc = max(rc, 1)
    print(status_line(doc))
    if require and not at_least(doc["evidence_class"], require):
        print(
            f"required: {require}; the report is {doc['evidence_class']} on this tree",
            file=sys.stderr,
        )
        rc = max(rc, 2)
    # A class read from files says what moved since the run. It says nothing of whether the
    # run's control list can be derived again; a report whose list cannot is not adopted at
    # any class (scripts/statute_control_evidence.py).
    refusals = control_refusals(root)
    for refusal in refusals:
        print(f"control of the report: {refusal}", file=sys.stderr)
    if require and refusals:
        print(
            f"required: {require}; refused whatever the class, the control is not adoptable",
            file=sys.stderr,
        )
        rc = max(rc, 2)
    return rc


def control_refusals(root: Path = ROOT) -> list[str]:
    """Why the control list of the committed report cannot be adopted; empty when it can."""
    spec = importlib.util.spec_from_file_location(
        "statute_control_evidence_for_adoption", root / "scripts/statute_control_evidence.py"
    )
    if spec is None or spec.loader is None:
        return ["scripts/statute_control_evidence.py could not be loaded"]
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
        return module.adoption_refusals(root)
    except (OSError, ValueError, KeyError) as exc:
        return [f"the control evidence could not be read: {exc}"]


def status_line(doc: dict) -> str:
    rows = doc["rows"]
    parts = [f"{len(v)} {k}" for k, v in rows.items() if v]
    commit = ((doc["report"].get("run_on") or {}).get("commit") or "no commit")[:7]
    return (
        f"report of {commit} on this tree: {doc['evidence_class']} "
        f"(by hash: {doc['hash_state']}); {len(doc['files_that_differ'])} hashed files differ; "
        + ("; ".join(parts) or "no row read")
        + f". Decides nothing: {GATE} is the owner's"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="the record and the history are what the tree gives"
    )
    parser.add_argument(
        "--require", choices=CLASSES[:-1], help="with --check: exit 2 below this class"
    )
    parser.add_argument(
        "--candidate", type=Path, help="read a report file from elsewhere against this tree"
    )
    parser.add_argument("--status", action="store_true", help="one line; writes nothing")
    args = parser.parse_args()
    if args.candidate:
        print(render(candidate(args.candidate)), end="")
        return 0
    if args.status:
        print(status_line(record()))
        return 0
    if args.check:
        return check(ROOT, args.require)
    if args.require:
        parser.error("--require goes with --check")
    doc = record()
    (ROOT / RECORD_REL).write_text(render(doc), encoding="utf-8")
    print(f"{RECORD_REL}: {doc['evidence_class']}")
    past = history()
    (ROOT / HISTORY_REL).write_text(render(past), encoding="utf-8")
    print(
        f"{HISTORY_REL}: {past['summary']['read']} of {past['summary']['transitions']} transitions read"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
