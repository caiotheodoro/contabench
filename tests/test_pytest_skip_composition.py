"""The hosted/local pytest skip-composition boundary is exact and enforced.

No model call, no probe, no `test_frozen` item. The synthetic JUnit rows here are tiny files in
`tmp_path`; they are not validation evidence of the repository's suite.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location(
        "_pytest_skip_composition", ROOT / "scripts" / "pytest_skip_composition.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["_pytest_skip_composition"] = module
    spec.loader.exec_module(module)
    return module


sc = _load()
POLICY = json.loads((ROOT / sc.POLICY_REL).read_text(encoding="utf-8"))
PAPER_SKIP = (
    "tests/test_paper.py::test_it_compiles_and_an_undefined_value_or_reference_stops_the_compiler"
)


def test_policy_is_internally_exact_about_the_wave19_shapes() -> None:
    assert POLICY["schema"] == "contabench.pytest_skip_composition.v1"
    local = POLICY["reference_compositions"]["local_wave19_shape"]
    hosted = POLICY["reference_compositions"]["hosted_wave19_shape"]
    assert len(local["rows"]) == local["xunit_skipped_count"] == 10
    assert hosted["xunit_skipped_count"] == 11
    assert hosted["inherits_local_rows"] is True
    assert hosted["additional_rows_exactly"] == [PAPER_SKIP]
    extra = POLICY["extra_hosted_xunit_skip"]
    assert extra["nodeid"] == PAPER_SKIP
    assert extra["xunit_type"] == "pytest.skip"
    assert extra["reason"] == "no LaTeX engine on PATH"
    image = extra["runner_image_evidence"]
    assert image["image"] == "ubuntu-24.04" and image["version"] == "20261129.29.1"
    assert image["latex_terms_present_in_either_index"] == 0
    assert len(image["included_software_raw_sha256"]) == 64
    assert len(image["toolset_raw_sha256"]) == 64
    assert POLICY["base_context"]["wave19_integrated_commit"] == (
        "1257559e6af5d17e06a54602ce47bcb8892dacba"
    )
    assert len({row["nodeid"] for row in local["rows"]}) == 10
    assert sum(row["xunit_type"] == "pytest.xfail" for row in local["rows"]) == 2
    assert sum(row["xunit_type"] == "pytest.skip" for row in local["rows"]) == 8
    boundary = POLICY["counting_contract"]["segmented_collection_only_boundary"]
    assert "executes no tests" in boundary and "every executed segment" in boundary


def test_every_runtime_allowance_names_a_real_test_and_a_decidable_condition() -> None:
    ids = set()
    nodeids = set()
    for rule in POLICY["runtime_allowances"]:
        assert rule["id"] not in ids and rule["nodeid"] not in nodeids
        ids.add(rule["id"])
        nodeids.add(rule["nodeid"])
        re.compile(rule["reason_pattern"])
        assert rule["xunit_type"] in {"pytest.skip", "pytest.xfail"}
        assert rule["allowed_when"]
        rel, function_part = rule["nodeid"].split("::", 1)
        function = function_part.split("[", 1)[0]
        source = (ROOT / rel).read_text(encoding="utf-8")
        tree = ast.parse(source)
        assert any(
            isinstance(node, ast.FunctionDef) and node.name == function for node in ast.walk(tree)
        ), rule["nodeid"]
    conditions = {name for rule in POLICY["runtime_allowances"] for name in rule["allowed_when"]}
    facts = sc.environment(ROOT)
    assert conditions <= set(facts)
    for name in conditions:
        assert isinstance(facts[name], bool), name


def _files_with_xunit_skip_constructs() -> set[str]:
    found = set()
    for path in sorted((ROOT / "tests").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            direct = (
                isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id == "pytest"
                and func.attr in {"skip", "importorskip", "xfail"}
            )
            marked = isinstance(func, ast.Attribute) and func.attr in {"skipif", "xfail"}
            if direct or marked:
                found.add(path.relative_to(ROOT).as_posix())
                break
    return found


def test_file_level_xunit_skip_inventory_is_complete_and_only_paper_differs() -> None:
    inventory = POLICY["xunit_skip_source_inventory"]["files"]
    assert set(inventory) == _files_with_xunit_skip_constructs()
    differing = {
        path: row["wave19_local_hosted_reference"]
        for path, row in inventory.items()
        if row["wave19_local_hosted_reference"] != "same_in_wave19_reference"
    }
    assert differing == {
        "tests/test_paper.py": "differs_in_wave19_reference_pdflatex_present_local_absent_hosted"
    }
    assert inventory["tests/test_review_hostile.py"]["classes"] == ["strict_xfail_tree_state"]
    assert "raw_cache_availability" in inventory["tests/test_source_archive.py"]["classes"]


def test_reference_rows_are_exactly_the_runtime_allowance_rows() -> None:
    local_rows = POLICY["reference_compositions"]["local_wave19_shape"]["rows"]
    by_allowance = {rule["id"]: rule for rule in POLICY["runtime_allowances"]}
    assert {row["allowance"] for row in local_rows} == (
        set(by_allowance) - {"paper_compile_pdflatex_missing"}
    )
    for row in local_rows:
        rule = by_allowance[row["allowance"]]
        assert row["nodeid"] == rule["nodeid"]
        assert row["xunit_type"] == rule["xunit_type"]
    paper = by_allowance["paper_compile_pdflatex_missing"]
    assert paper["nodeid"] == PAPER_SKIP
    assert paper["allowed_when"] == ["pdflatex_missing"]


def _policy_root(tmp_path: Path) -> Path:
    root = tmp_path / "tree"
    (root / "scripts").mkdir(parents=True)
    shutil.copy(
        ROOT / "scripts" / "pytest_exact_coverage.py", root / "scripts" / "pytest_exact_coverage.py"
    )
    (root / "data/testing").mkdir(parents=True)
    shutil.copy(ROOT / sc.POLICY_REL, root / sc.POLICY_REL)
    (root / "tests").mkdir()
    (root / "tests" / "test_paper.py").write_text(
        "def test_it_compiles_and_an_undefined_value_or_reference_stops_the_compiler():\n"
        "    pass\n",
        encoding="utf-8",
    )
    return root


def _paper_junit(
    tmp_path: Path, xunit_type: str = "pytest.skip", reason: str = "no LaTeX engine on PATH"
) -> Path:
    xml = tmp_path / "report.xml"
    sc.write_toy_junit(
        xml,
        [
            (
                "tests.test_paper",
                "test_it_compiles_and_an_undefined_value_or_reference_stops_the_compiler",
                f'<skipped type="{xunit_type}" message="{reason}"/>',
            )
        ],
    )
    return xml


def test_audit_accepts_the_conditioned_paper_skip_and_refuses_wrong_states(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _policy_root(tmp_path)
    xml = _paper_junit(tmp_path)
    facts = {
        "always": True,
        "raw_caches_missing": False,
        "pdflatex_missing": True,
        "pdflatex_path": None,
        "recollection_engine_moved": False,
    }
    monkeypatch.setattr(sc, "environment", lambda _root=root: facts)
    result = sc.audit(xml, root)
    assert result["passed"] is True and result["accepted"] == 1

    facts["pdflatex_missing"] = False
    result = sc.audit(xml, root)
    assert result["passed"] is False
    assert result["problems"] == [f"skip_condition_not_met:{PAPER_SKIP}"]

    facts["pdflatex_missing"] = True
    wrong_type_dir = tmp_path / "wrong-type"
    wrong_type_dir.mkdir()
    wrong_type = _paper_junit(wrong_type_dir, xunit_type="pytest.xfail")
    result = sc.audit(wrong_type, root)
    assert result["passed"] is False
    assert result["problems"] == [f"skip_reason_mismatch:{PAPER_SKIP}"]


def test_audit_refuses_an_unlisted_skip_even_when_the_count_is_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _policy_root(tmp_path)
    (root / "tests" / "test_toy.py").write_text(
        "def test_unlisted():\n    pass\n", encoding="utf-8"
    )
    xml = tmp_path / "report.xml"
    sc.write_toy_junit(
        xml,
        [("tests.test_toy", "test_unlisted", '<skipped type="pytest.skip" message="quiet"/>')],
    )
    monkeypatch.setattr(sc, "environment", lambda _root=root: {"always": True})
    result = sc.audit(xml, root)
    assert result["passed"] is False
    assert result["problems"] == ["unexpected_skip:tests/test_toy.py::test_unlisted"]
    assert result["skipped"] == 1 and result["accepted"] == 0 and result["refused"] == 1


def test_makefile_and_workflow_make_the_boundary_machine_visible() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    exact = "scripts/pytest_exact_coverage.py audit"
    composition = "scripts/pytest_skip_composition.py audit"
    assert exact in makefile and composition in makefile
    assert "PYTEST_SKIP_AUDIT ?= 1" in makefile
    assert '[ "$(PYTEST_SKIP_AUDIT)" = "1" ]' in makefile
    assert makefile.index(exact) < makefile.index(composition)
    workflow = (ROOT / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
    assert "contabench-skip-environment" in workflow
    assert '"pdflatex_path": shutil.which("pdflatex")' in workflow
    assert '"schema": "contabench.hosted_skip_environment_observation.v1"' in workflow


def test_documentation_states_the_exact_boundary_without_promoting_it() -> None:
    doc = (ROOT / "docs" / "PYTEST_SKIP_COMPOSITION.md").read_text(encoding="utf-8")
    assert "data/testing/pytest_skip_composition.json" in doc
    assert PAPER_SKIP in doc
    assert "xunit skipped-element count" in doc
    assert "10 xunit-skipped elements" in doc
    assert "11" in doc and "3,687" in doc
    assert "8 ordinary skips and 2 strict xfails" in doc
    assert "9 ordinary skips and the same 2 strict xfails" in doc
    assert "not a fabricated direct log quotation" in re.sub(r"\s+", " ", doc)
    for promoted in (
        "production evidence",
        "paper evidence",
        "professional or legal approval",
    ):
        assert promoted in doc
