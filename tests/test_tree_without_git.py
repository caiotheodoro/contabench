"""The suite's statements about a git working tree, run where there is no `.git` (D120).

`scripts/named_defects.py` and `scripts/statute_mutants.py` run the suite in a copy of the tree
that has no `.git`, and a `git archive` export is such a tree too. A test that states of the
tree it is in what holds only of a working tree fails in all of them without any defect
planted: until D120 one test of `tests/test_strict_json_migration.py` did, and
`make named-defects` stopped at its baseline.

These tests make the two kinds of copy from this working tree and run that file in each, with
the harness's own runner. They are skipped in a copy, where there is no working tree to copy
from and the file under test runs directly; so none of them can fail on a planted defect or on
a comment, and none is a byte-change gate. No model call, no `test_frozen` item.
"""

from __future__ import annotations

import importlib.util
import io
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PARSER_TESTS = "tests/test_strict_json_migration.py"
RULE_OF_BOTH_TREES = "test_scratch_is_for_a_copy_and_a_signature_is_needed_everywhere_else"
OF_THIS_TREE = "test_the_tree_needs_no_migration_and_a_parser_change_is_refused_without_a_signature"

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(),
    reason="this tree is a copy without .git; the tests these run in a copy run here directly",
)

# The statement as `tests/test_strict_json_migration.py` made it before D120: of the tree the
# file is in, true only when that tree is a git working tree.
STATEMENT_BEFORE_D119 = """\
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import strict_json_migration as mg  # noqa: E402


def test_scratch_is_refused_in_the_tree_this_file_is_in() -> None:
    choice = {"amount_type": "string_only", "t1_real_envelope": "one_object_bare_or_fenced"}
    with pytest.raises(SystemExit, match="copy without .git"):
        mg._authorize(choice, scratch=True, decision=None)
"""
PLANTED = "tests/test_statement_before_d119.py"


def _harness():  # noqa: ANN202
    spec = importlib.util.spec_from_file_location(
        "_without_git_named_defects", ROOT / "scripts" / "named_defects.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


nd = _harness()


def _git(args: list[str], env: dict[str, str]) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, env=env, capture_output=True, check=True).stdout


def _archive_of_the_working_tree(dest: Path, scratch: Path) -> None:
    """`git archive` of the tree as a commit of it would be, without touching the repository.

    The index and the new objects are written under `scratch`; the repository's own object
    store is only read. Tracked files as the working tree has them, and untracked files git
    does not ignore: the files `scripts/named_defects.py` copies.
    """
    objects = scratch / "objects"
    objects.mkdir(parents=True)
    real = _git(["rev-parse", "--git-path", "objects"], dict(os.environ)).decode().strip()
    env = {
        **os.environ,
        "GIT_INDEX_FILE": str(scratch / "index"),
        "GIT_OBJECT_DIRECTORY": str(objects),
        "GIT_ALTERNATE_OBJECT_DIRECTORIES": str((ROOT / real).resolve()),
    }
    _git(["add", "-A"], env)
    tree = _git(["write-tree"], env).decode().strip()
    with tarfile.open(fileobj=io.BytesIO(_git(["archive", "--format=tar", tree], env))) as tar:
        tar.extractall(dest, filter="data")  # noqa: S202


def _named_defect_copy(dest: Path, scratch: Path) -> None:
    nd._copy_tree(dest)


COPIES = {"named_defect_copy": _named_defect_copy, "git_archive": _archive_of_the_working_tree}


@pytest.fixture(scope="module", params=list(COPIES))
def copy(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Path:
    base = tmp_path_factory.mktemp(request.param)
    dest = base / "tree"
    dest.mkdir()
    COPIES[request.param](dest, base / "scratch")
    return dest


def test_the_copy_has_no_git_and_the_files_of_the_tree(copy: Path) -> None:
    assert not (copy / ".git").exists()
    for rel in (PARSER_TESTS, "scripts/strict_json_migration.py", "scripts/named_defects.py"):
        assert (copy / rel).read_bytes() == (ROOT / rel).read_bytes(), rel
    assert not list(copy.rglob("__pycache__"))


def test_the_parser_tests_pass_in_the_copy_and_the_earlier_statement_fails_there(
    copy: Path,
) -> None:
    """Run last on a copy: it plants a file, then makes the copy a working tree."""
    ok, failed = nd._pytest(copy, [PARSER_TESTS])
    assert ok and failed == [], failed
    # Negative control: the statement as it was fails in the copy, and the runner names it.
    (copy / PLANTED).write_text(STATEMENT_BEFORE_D119, encoding="utf-8")
    ok, failed = nd._pytest(copy, [PARSER_TESTS, PLANTED])
    assert not ok
    assert failed == [f"{PLANTED}::test_scratch_is_refused_in_the_tree_this_file_is_in"]
    # The same files in a working tree: the earlier statement holds, and so do the tests.
    (copy / ".git").mkdir()
    ok, failed = nd._pytest(copy, [PARSER_TESTS, PLANTED])
    assert ok and failed == [], failed


def test_a_rule_weakened_in_a_copy_is_caught_there(tmp_path: Path) -> None:
    """A copy whose script lets `--scratch` through anywhere: the copy's own tests fail.

    The defect is planted in the script, not in a test; the test of both kinds of tree
    reports it in a tree without `.git`, where the test of this tree alone cannot.
    """
    nd._copy_tree(tmp_path)
    script = tmp_path / "scripts" / "strict_json_migration.py"
    text = script.read_text(encoding="utf-8")
    guard = "        if not _is_scratch(root):\n"
    assert text.count(guard) == 1
    script.write_text(text.replace(guard, "        if False:\n"), encoding="utf-8")
    ok, failed = nd._pytest(tmp_path, [PARSER_TESTS])
    assert not ok
    assert f"{PARSER_TESTS}::{RULE_OF_BOTH_TREES}" in failed
    assert f"{PARSER_TESTS}::{OF_THIS_TREE}" not in failed
