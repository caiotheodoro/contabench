"""Controls of the exact coverage audit used when validate runs pytest in parallel.

The fixtures are tiny pytest/JUnit inputs under `tmp_path`; they never run this repository's
suite, never build `test_frozen`, and never treat parallel execution as a reason to drop a node.
"""

from __future__ import annotations

import importlib.util
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location(
        "_pytest_exact_coverage", ROOT / "scripts" / "pytest_exact_coverage.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pec = _load()


def _load_ci_receipt():
    spec = importlib.util.spec_from_file_location(
        "_ci_receipt_for_xdist_output", ROOT / "scripts" / "ci_receipt.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ci_receipt = _load_ci_receipt()


def _load_segmented_validate():
    spec = importlib.util.spec_from_file_location(
        "_segmented_validate_for_exact_coverage", ROOT / "scripts" / "segmented_validate.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


segmented_validate = _load_segmented_validate()


def _write_junit(path: Path, rows: list[tuple[str, str, str]]) -> None:
    cases = "".join(
        f'<testcase classname="{classname}" name="{name}">{inner}</testcase>'
        for classname, name, inner in rows
    )
    path.write_text(f'<testsuite tests="{len(rows)}">{cases}</testsuite>', encoding="utf-8")


def _toy_root(tmp_path: Path) -> Path:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_toy.py").write_text(
        "def test_one():\n    assert True\n\ndef test_two():\n    assert True\n",
        encoding="utf-8",
    )
    return tmp_path


def test_parallel_repair_is_explicit_and_the_hosted_matrix_is_unchanged() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert "PYTEST_WORKERS ?= 1" in makefile
    assert "-n $(PYTEST_WORKERS) --dist loadfile" in makefile
    assert "pytest-execution: workers=$(PYTEST_WORKERS)" in makefile
    assert "pytest_exact_coverage.py audit" in makefile
    assert "PYTEST_WORKERS: auto" in workflow
    assert 'python: ["3.12", "3.15"]' in workflow
    assert "timeout-minutes: 45" in workflow
    assert '"pytest-xdist>=3.8"' in pyproject


def test_collection_of_a_toy_tree_returns_exact_nodeids(tmp_path: Path) -> None:
    root = _toy_root(tmp_path)
    pytest_bin = Path(sys.executable).with_name("pytest")
    if not pytest_bin.exists():
        pytest.skip("the test environment has no pytest executable beside python")

    expected = [
        "tests/test_toy.py::test_one",
        "tests/test_toy.py::test_two",
    ]
    assert pec.collect_nodeids(str(pytest_bin), root) == expected
    assert pec.collect_nodeids(f"{sys.executable} -m pytest", root) == expected


def test_exact_junit_multiset_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _toy_root(tmp_path)
    xml = tmp_path / "report.xml"
    _write_junit(
        xml,
        [
            ("tests.test_toy", "test_one", ""),
            ("tests.test_toy", "test_two", '<skipped type="pytest.skip" message="why"/>'),
        ],
    )
    monkeypatch.setattr(
        pec,
        "collect_nodeids",
        lambda _pytest, _root: [
            "tests/test_toy.py::test_one",
            "tests/test_toy.py::test_two",
        ],
    )

    result = pec.audit("pytest", xml, root)

    assert result["passed"] is True
    assert result["collected"] == result["reported"] == 2
    assert result["skipped"] == 1
    rows = pec.read_junit(xml, root)["skipped_rows"]
    assert rows == [
        {
            "nodeid": "tests/test_toy.py::test_two",
            "failed": False,
            "error": False,
            "skipped": True,
            "skip_reason": "why",
            "skip_type": "pytest.skip",
        }
    ]


def test_missing_unexpected_duplicate_failure_and_error_rows_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _toy_root(tmp_path)
    xml = tmp_path / "report.xml"
    _write_junit(
        xml,
        [
            ("tests.test_toy", "test_one", "<failure>no</failure>"),
            ("tests.test_toy", "test_one", ""),
            ("tests.test_toy", "test_three", "<error>no</error>"),
        ],
    )
    monkeypatch.setattr(
        pec,
        "collect_nodeids",
        lambda _pytest, _root: [
            "tests/test_toy.py::test_one",
            "tests/test_toy.py::test_two",
        ],
    )

    result = pec.audit("pytest", xml, root)

    assert result["passed"] is False
    assert "missing=1" in result["problems"]
    assert "unexpected=2" in result["problems"]
    assert "duplicates=1" in result["problems"]
    assert "junit_failures=1" in result["problems"]
    assert "junit_errors=1" in result["problems"]
    assert result["missing_examples"] == ["tests/test_toy.py::test_two"]
    assert result["unexpected_examples"] == [
        "tests/test_toy.py::test_one",
        "tests/test_toy.py::test_three",
    ]


def test_class_qualifier_is_reconstructed_and_unreadable_rows_raise(tmp_path: Path) -> None:
    root = _toy_root(tmp_path)
    case = ET.Element("testcase", {"classname": "tests.test_toy.TestToy", "name": "test_method[p]"})
    assert pec.junit_nodeid(case, root) == "tests/test_toy.py::TestToy::test_method[p]"

    with pytest.raises(pec.CoverageError):
        pec.junit_nodeid(ET.Element("testcase", {"classname": "other.test_x", "name": "t"}), root)
    with pytest.raises(pec.CoverageError):
        pec.read_junit(tmp_path / "absent.xml", root)


def test_ci_receipt_log_reader_still_sees_pytest_progress_inside_the_test_subtarget() -> None:
    body = [
        "make test",
        "pytest-execution: workers=auto dist=loadfile exact_coverage_audit=1",
        "bringing up nodes...",
        "......                                                                   [100%]",
        "pytest-exact-coverage: collected=6 reported=6 distinct=6 skipped=0 exact=yes",
        "make[1]: Leaving directory '/work/contabench'",
    ]

    read = ci_receipt.read_validate_body(body)

    assert read["subtargets_entered"] == ["test"]
    assert read["subtargets_left"] == ["test"]
    assert read["pytest_progress"]["."] == 6
    assert read["pytest_progress"]["F"] == 0
    assert read["pytest_progress"]["E"] == 0


def test_segmented_validate_still_controls_the_same_overridable_pytest_invocation() -> None:
    plan = segmented_validate.validate_plan(ROOT)
    cmd = segmented_validate.make_cmd(
        "test",
        segmented_validate.Tools(sys.executable, "pytest", "ruff"),
        "/tmp/segmented-pytest-wrapper",
    )

    assert plan["test_recipe"] == "PYTHONPATH=src $(PYTEST) -q"
    assert plan["steps"].count("test") == 1
    assert "PYTEST=/tmp/segmented-pytest-wrapper" in cmd
    assert "PYTEST_EXACT_AUDIT=0" in cmd
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert '[ "$(PYTEST_EXACT_AUDIT)" = "1" ]' in makefile


def test_segmented_validate_refuses_a_different_shell_wrapper(tmp_path: Path) -> None:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    text = text.replace('rm -f "$$xml_file"; \\', 'rm -f "$$xml_file"; echo extra; \\', 1)
    (tmp_path / "Makefile").write_text(text, encoding="utf-8")

    with pytest.raises(segmented_validate.SegmentedError, match="overridden pytest"):
        segmented_validate.validate_plan(tmp_path)
