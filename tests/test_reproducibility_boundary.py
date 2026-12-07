"""Machine-visible reproducibility boundaries for the RFB receipt and Guard G-b.

These tests never run the live RFB comparison, never run a probe and never build `test_frozen`.
They hold the committed static boundary to exactly what the tree gives, and exercise a file-move
classification on copied receipt-bound sources only.
"""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "_reproducibility_boundary", ROOT / "scripts" / "reproducibility_boundary.py"
)
assert _spec is not None and _spec.loader is not None
rb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rb)


@pytest.fixture(scope="module")
def boundary() -> dict:
    return rb.build_boundary(ROOT)


def test_committed_manifest_and_document_block_are_what_the_tree_gives(boundary: dict) -> None:
    assert (ROOT / rb.MANIFEST_REL).read_text(encoding="utf-8") == rb.render_json(boundary), (
        f"run {rb.MANIFEST_REL}'s generator: scripts/reproducibility_boundary.py --write"
    )
    doc = (ROOT / rb.DOC_REL).read_text(encoding="utf-8")
    assert rb.replace_block(doc, rb.render_generated_block(boundary)) == doc, (
        f"{rb.DOC_REL}: run scripts/reproducibility_boundary.py --write"
    )
    assert rb.problems(ROOT) == []


def test_generation_is_explicitly_not_a_measurement(boundary: dict) -> None:
    generation = boundary["generation"]
    assert generation["deterministic_no_timestamp"] is True
    assert generation["network"] is False
    assert generation["docker"] is False
    assert generation["live_rfb_comparison_run"] is False
    assert generation["leak_probe_run"] is False
    assert generation["test_frozen_items_built"] is False
    assert generation["model_calls"] is False


def test_rfb_boundary_is_file_bound_historical_not_fresh(boundary: dict) -> None:
    rfb = boundary["rfb_guard_g_a"]
    assert rfb["evidence_class"] == "file_bound_historical_live_receipt"
    assert rfb["file_binding"]["matches"] is True
    assert rfb["upstream_pin"]["matches"] is True
    assert rfb["receipt_result"]["mode"] == "live_rfb"
    assert rfb["receipt_result"]["passed"] is True
    assert rfb["negative_control"]["discrepancies"] > 0
    assert rfb["time_freshness"] == {
        "receipt_has_measurement_timestamp": False,
        "state": "unknown_by_design_no_timestamp_in_receipt_schema",
        "fresh_live_comparison_run_by_this_artifact": False,
    }
    assert {row["path"] for row in rfb["bound_files"]} == {
        "src/contabench/schema.py",
        "src/contabench/rules/transition.py",
        "src/contabench/rules/tables.py",
        "src/contabench/validators/rfb_diff_fuzz.py",
    }
    assert "a live comparison run during generation" in rfb["not_evidence_of"][0]


def test_gb_boundary_is_adopted_stale_and_unusable_at_freeze(boundary: dict) -> None:
    gb = boundary["leak_guard_g_b"]
    assert gb["evidence_class"] == "adopted_stale_unusable_at_freeze"
    assert gb["last_access"]["kind"] == "adopted"
    assert gb["last_access"]["authorized_by"] is None
    assert gb["last_access"]["reproduced_since"] is False
    assert gb["freshness"]["state"] == "stale"
    assert gb["freshness"]["staleness"] == "reference_items"
    assert gb["freshness"]["usable_at_freeze"] is False
    assert gb["freshness"]["reasons"] == [
        "reference_items_moved",
        "item_sources_moved",
        "engine_moved",
        "adopted_not_measured",
        "not_reproduced",
    ]
    assert gb["standing_leak_probe_grants"] == []
    assert gb["test_frozen_items_built_by_this_artifact"] is False
    assert gb["moved_since_measured"]["engine"] is True
    assert gb["moved_since_measured"]["probe_sources"] == ["src/contabench/generators/suite.py"]
    assert len(gb["moved_since_measured"]["reference_items"]) == 12


def _copy_rfb_boundary_inputs(tmp_path: Path) -> Path:
    root = tmp_path / "tree"
    for rel in (rb.RFB_RECEIPT_REL, rb.RFB_REPOS_REL):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, root / rel)
    for row in rb.build_boundary(ROOT)["rfb_guard_g_a"]["bound_files"]:
        rel = row["path"]
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, root / rel)
    return root


def test_a_receipt_bound_file_move_is_classified_as_receipt_invalidating(tmp_path: Path) -> None:
    copied = _copy_rfb_boundary_inputs(tmp_path)
    before = rb.rfb_boundary(copied)
    assert before["evidence_class"] == "file_bound_historical_live_receipt"
    target = copied / "src/contabench/rules/transition.py"
    target.write_text(target.read_text(encoding="utf-8") + "\n# boundary test comment\n", "utf-8")
    after = rb.rfb_boundary(copied)
    assert after["file_binding"]["matches"] is False
    assert after["evidence_class"] == "not_a_current_valid_rfb_receipt"
    assert after["usable_as"].startswith("nothing:")
    before_hashes = {row["path"]: row["sha256"] for row in before["bound_files"]}
    after_hashes = {row["path"]: row["sha256"] for row in after["bound_files"]}
    moved = [path for path in before_hashes if before_hashes[path] != after_hashes[path]]
    assert moved == ["src/contabench/rules/transition.py"]


def test_runbooks_are_exact_boundaries_not_permissions(boundary: dict) -> None:
    rfb_steps = boundary["rfb_guard_g_a"]["operator_runbook"]["steps"]
    gb_steps = boundary["leak_guard_g_b"]["operator_runbook"]["steps"]
    assert [step["command"] for step in rfb_steps][3:6] == [
        "PORT=18080 scripts/run_rfb_regular.sh",
        "make diff-fuzz-live",
        "docker rm -f cb-rfb-regular",
    ]
    assert [step["command"] for step in gb_steps][3:6] == [
        "make gb-renewal-record-check",
        "make leak-probe-preflight DECISION=D0NN",
        "make leak-probe DECISION=D0NN",
    ]
    rfb_forbidden = boundary["rfb_guard_g_a"]["operator_runbook"]["forbidden_shortcuts"]
    gb_forbidden = boundary["leak_guard_g_b"]["operator_runbook"]["forbidden_shortcuts"]
    assert any("never hand-edited" in step["boundary"] for step in rfb_steps)
    assert any(
        "editing data/manifests/rfb_diff_fuzz_receipt.json by hand" in x for x in rfb_forbidden
    )
    assert any("without a standing entry-named grant" in x for x in gb_forbidden)
    assert any("dev/val_cal overlap" in x for x in gb_forbidden)
    assert gb_steps[5]["writes"] == (
        "data/manifests/leak_probe.json and data/manifests/leak_probe_access.json"
    )
    assert "never an item" in gb_steps[5]["boundary"]


def test_the_script_has_no_measurement_or_network_execution_path() -> None:
    source = (ROOT / "scripts" / "reproducibility_boundary.py").read_text(encoding="utf-8")
    assert "import subprocess" not in source
    assert "urlopen(" not in source
    assert "run_authorized_probe(" not in source
    assert "generate_full_split(" not in source
    assert "run_diff_fuzz(" not in source
    assert "probe_session(" not in source


def test_document_states_the_hard_boundaries() -> None:
    doc = (ROOT / rb.DOC_REL).read_text(encoding="utf-8")
    normalized = " ".join(doc.split())
    for needle in (
        "not new evidence",
        "file-bound",
        "freshly measured",
        "never edit that file by hand",
        "An agent must never write that grant",
        "staleness does not license an agent",
        "does not close issue 22",
    ):
        assert needle in normalized
    generated = doc[doc.index(rb.BEGIN) : doc.index(rb.END) + len(rb.END)]
    assert "live comparison run by this artifact | no" in generated
    assert "test_frozen items built by this artifact | no" in generated
