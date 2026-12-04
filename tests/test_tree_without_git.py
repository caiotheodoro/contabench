"""The suite's statements about a git working tree, run where there is no `.git` (D119, D120).

`scripts/named_defects.py` and `scripts/statute_mutants.py` run the suite in a copy of the tree
that has no `.git`, and a `git archive` export is such a tree too. A test that states of the
tree it is in what holds only of a working tree fails in all of them without any defect
planted: on the wave-5 head one test of `tests/test_strict_json_migration.py` did, and
`make named-defects` stopped at its baseline. D119 changed the rule the test states: a tree
without `.git` is a scratch copy only beside the marker the rehearsal writes, so `--scratch`
is refused in a working tree, in a source export and in a mutation copy alike.

These tests make the two kinds of copy from this working tree and run that file in each, with
the harness's own runner. They are skipped in a copy, where there is no working tree to copy
from and the file under test runs directly; so none of them can fail on a planted defect or on
a comment, and none is a byte-change gate. No model call, no `test_frozen` item.

The second such test was found by the baseline of the full run on `756faac` (D164):
`tests/test_gb_renewal_design.py` compared a rebuild that cannot read the evidence commit with
the committed design, which was built where it can. The test now holds such a rebuild to the
committed design with the one flag that says so, and is run here in both copies.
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
OF_THIS_TREE = "test_the_tree_needs_no_migration_and_a_parser_change_is_refused_without_a_signature"

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(),
    reason="this tree is a copy without .git; the tests these run in a copy run here directly",
)

# The scratch rule as the script had it on the wave-5 head: any tree without `.git`.
RULE_NOW = """    marker = root.parent / SCRATCH_MARKER
    return (
        not (root / ".git").exists()
        and marker.is_file()
        and marker.read_text(encoding="utf-8") == root.name + "\\n"
    )
"""
RULE_OF_THE_WAVE_5_HEAD = """    return not (root / ".git").exists()
"""
SCRIPT = "scripts/strict_json_migration.py"

# The renewal design of the Guard G-b evidence compares itself with a commit (D152, D164).
DESIGN_TESTS = "tests/test_gb_renewal_design.py"
DESIGN_OF_THIS_TREE = "test_the_committed_design_is_what_the_tree_gives"
DESIGN_ALLOWANCE = (
    '    if not rebuilt["staleness"]["at_the_evidence_commit"]["recomputed_in_this_run"]:\n'
)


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


def test_the_renewal_design_test_passes_in_the_copy_and_as_it_was_on_756faac_fails_there(
    copy: Path,
) -> None:
    """The baseline of the full run on `756faac` returned 1 on this one test (D164).

    The copy cannot read the evidence commit, so the rebuild says the comparison was not
    recomputed, and the test compared it with the committed design, which says it was. Run
    before the parser tests, which end by making the copy a working tree.
    """
    ok, failed = nd._pytest(copy, [f"{DESIGN_TESTS}::{DESIGN_OF_THIS_TREE}"])
    assert ok and failed == [], failed
    # Negative control: the comparison as the test made it on `756faac`, with the committed
    # text whatever the rebuild says of itself, fails in the copy and is named.
    path = copy / DESIGN_TESTS
    text = path.read_text(encoding="utf-8")
    assert text.count(DESIGN_ALLOWANCE) == 1
    path.write_text(text.replace(DESIGN_ALLOWANCE, "    if False:\n"), encoding="utf-8")
    ok, failed = nd._pytest(copy, [f"{DESIGN_TESTS}::{DESIGN_OF_THIS_TREE}"])
    assert not ok
    assert failed == [f"{DESIGN_TESTS}::{DESIGN_OF_THIS_TREE}"]
    path.write_text(text, encoding="utf-8")


def test_the_parser_tests_pass_in_the_copy_and_the_earlier_rule_fails_them_there(
    copy: Path,
) -> None:
    """Run last on a copy: it edits the copy's script, then makes the copy a working tree."""
    ok, failed = nd._pytest(copy, [PARSER_TESTS])
    assert ok and failed == [], failed
    # Negative control: with the rule of the wave-5 head (no `.git` is enough), the test of the
    # tree fails in the copy, as it did in the baseline of `make named-defects`, and is named.
    script = copy / SCRIPT
    text = script.read_text(encoding="utf-8")
    assert text.count(RULE_NOW) == 1
    script.write_text(text.replace(RULE_NOW, RULE_OF_THE_WAVE_5_HEAD), encoding="utf-8")
    ok, failed = nd._pytest(copy, [PARSER_TESTS])
    assert not ok
    assert f"{PARSER_TESTS}::{OF_THIS_TREE}" in failed
    # The same files in a working tree: the earlier rule refuses there, so that test passes.
    (copy / ".git").mkdir()
    ok, failed = nd._pytest(copy, [f"{PARSER_TESTS}::{OF_THIS_TREE}"])
    assert ok and failed == [], failed


def test_a_rule_weakened_in_a_copy_is_caught_there(tmp_path: Path) -> None:
    """A copy whose script lets `--scratch` through anywhere: the copy's own tests fail."""
    nd._copy_tree(tmp_path)
    script = tmp_path / SCRIPT
    text = script.read_text(encoding="utf-8")
    guard = "        if not _is_scratch(ROOT):\n"
    assert text.count(guard) == 1
    script.write_text(text.replace(guard, "        if False:\n"), encoding="utf-8")
    ok, failed = nd._pytest(tmp_path, [PARSER_TESTS])
    assert not ok
    assert f"{PARSER_TESTS}::{OF_THIS_TREE}" in failed
