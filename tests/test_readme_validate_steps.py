"""README statements about `make validate` that are read from the tree (DECISIONS.md D060).

Which tests build `test_frozen` items in memory (none since D058), and which targets the
`validate` recipe runs.
D057 and the README counted "two tests" and named one that is not in the tree; the README line
left out `review-pack-check`. Nothing here generates a split or calls a model.

This file is not among the README test files of `scripts/claims_mutation.py`: it reads the
other test sources, which that script's sandbox does not copy.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _tests_that_build_test_frozen() -> set[str]:
    """Test ids whose body calls a `generate_*` function with the literal `"test_frozen"`.

    Static, so it sees a literal argument only: a test that reaches the split through a loop
    variable or a helper is not found. `test_item_subsets.py`, `test_heldout.py`,
    `test_provenance.py` and `test_replay.py` hold the tests that make any generation of the
    split fail inside the code they cover.
    """
    found: set[str] = set()
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
                continue
            refused = {
                id(inner)
                for block in ast.walk(node)
                if isinstance(block, ast.With)
                and any("raises" in ast.unparse(item.context_expr) for item in block.items)
                for inner in ast.walk(block)
            }
            for call in ast.walk(node):
                # A call inside `pytest.raises` asserts the refusal of D058; it builds nothing.
                if not isinstance(call, ast.Call) or id(call) in refused:
                    continue
                func = call.func
                name = getattr(func, "id", None) or getattr(func, "attr", "")
                values = [*call.args, *(kw.value for kw in call.keywords)]
                if name.startswith("generate_") and any(
                    isinstance(v, ast.Constant) and v.value == "test_frozen" for v in values
                ):
                    found.add(f"tests/{path.name}::{node.name}")
    return found


def _validate_steps() -> list[str]:
    """The targets `make validate` runs, in order, from the recipe in the Makefile."""
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    recipe = makefile.split("\nvalidate:", 1)[1].split("\n\n", 1)[0]
    return re.findall(r"\$\(MAKE\) ([a-z0-9-]+)", recipe)


def test_no_test_builds_test_frozen_and_the_readme_says_it_is_past() -> None:
    """D057 and the README counted "two tests" and D057 named one that is not in the tree
    (DECISIONS.md D060). Since D058 no test builds the split, so the scan finds none, and every
    README sentence about a build in memory says it ended with D058 and counts no "two tests".

    Integration note (D060 was written on a tree without D058): the lane's version of this test
    required the README to name the one test that built the split. That test no longer builds
    it, so the requirement here is the reverse.
    """
    assert _tests_that_build_test_frozen() == set()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    sentences = [
        ln
        for ln in readme.splitlines()
        if re.search(r"buil(ds?|t) (`test_frozen` items|it) in memory", ln)
    ]
    assert len(sentences) == 3
    for sentence in sentences:
        assert "D058" in sentence
        assert not re.search(r"\btwo tests\b", sentence)
        assert not re.search(r"`make validate` (does build|builds) it in memory", sentence)
    for test_id in re.findall(r"tests/test_\w+\.py::test_\w+", readme):
        path, name = test_id.split("::")
        assert f"def {name}(" in (ROOT / path).read_text(encoding="utf-8"), test_id


def test_readme_lists_the_steps_of_make_validate_as_the_makefile_runs_them() -> None:
    """The audit line names every target of the `validate` recipe, in its order (D060)."""
    steps = _validate_steps()
    assert "review-pack-check" in steps and len(steps) == len(set(steps))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = next(ln for ln in readme.splitlines() if ln.startswith("- **Quick offline audit:**"))
    listed = line.split("with zero API keys", 1)[0]
    targets = {t for t in re.findall(r"`([a-z0-9-]+)`", listed) if t not in ("ruff", "pytest")}
    assert [t for t in re.findall(r"`([a-z0-9-]+)`", listed) if t in targets] == steps
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    line = next(ln for ln in agents.splitlines() if ln.startswith("`make validate` = "))
    assert re.findall(r"`([a-z0-9-]+)`", line.split(". ", 1)[0]) == steps
