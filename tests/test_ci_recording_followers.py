"""Fixed-point regeneration of the CI receipt, its exact input-provenance followers and the paper files."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


followers = _load("ci_recording_followers")


def test_a_stale_output_is_repaired_and_the_next_pass_proves_stability(tmp_path: Path) -> None:
    target = tmp_path / "out.txt"
    target.write_text("stale\n", encoding="utf-8")

    def regenerate(root: Path) -> None:
        (root / "out.txt").write_text("current\n", encoding="utf-8")

    report = followers.run_to_fixed_point(tmp_path, regenerate, ["out.txt"])
    assert report["fixed_point"] is True
    assert report["passes"] == 2
    assert target.read_text(encoding="utf-8") == "current\n"


def test_a_current_output_needs_one_pass_to_show_it_does_not_move(tmp_path: Path) -> None:
    target = tmp_path / "out.txt"
    target.write_text("current\n", encoding="utf-8")

    def regenerate(root: Path) -> None:
        (root / "out.txt").write_text("current\n", encoding="utf-8")

    report = followers.run_to_fixed_point(tmp_path, regenerate, ["out.txt"])
    assert report["passes"] == 1


def test_an_alternating_output_is_refused_instead_of_called_stable(tmp_path: Path) -> None:
    target = tmp_path / "out.txt"
    target.write_text("a\n", encoding="utf-8")

    def regenerate(root: Path) -> None:
        path = root / "out.txt"
        path.write_text(
            "b\n" if path.read_text(encoding="utf-8") == "a\n" else "a\n", encoding="utf-8"
        )

    with pytest.raises(followers.FixedPointError, match="no fixed point after 3"):
        followers.run_to_fixed_point(tmp_path, regenerate, ["out.txt"], max_passes=3)


def test_the_production_pass_rebuilds_the_receipt_before_the_paper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        followers.ci_receipt,
        "build_receipt",
        lambda root: calls.append("build receipt") or {"observations": []},
    )
    monkeypatch.setattr(
        followers.ci_receipt,
        "write_build",
        lambda root, receipt: calls.append("write receipt"),
    )
    monkeypatch.setattr(
        followers.ci_run_displacement,
        "write_packet",
        lambda root: calls.append("displacement packet"),
    )
    monkeypatch.setattr(
        followers.ci_recursive_conversion_readiness,
        "write_inventory",
        lambda root: calls.append("recursive readiness"),
    )
    monkeypatch.setattr(
        followers.ci_temporary_rows_decision_packet,
        "write_packet",
        lambda root: calls.append("temporary rows decision packet"),
    )
    monkeypatch.setattr(followers.paper, "build", lambda root: calls.append("paper"))
    monkeypatch.setattr(
        followers.reproducibility_boundary,
        "write_outputs",
        lambda root: calls.append("reproducibility boundary"),
    )
    followers.regenerate_once(tmp_path)
    assert calls == [
        "build receipt",
        "write receipt",
        "displacement packet",
        "recursive readiness",
        "temporary rows decision packet",
        "paper",
        "reproducibility boundary",
    ]


def test_the_fixed_point_owns_the_displacement_packet_and_reproducibility_boundary_outputs() -> (
    None
):
    outputs = followers.follower_outputs(ROOT)
    assert followers.ci_run_displacement.OPERATOR_PACKET in outputs
    assert followers.ci_run_displacement.OWNER_PACKET_DOC in outputs
    assert followers.ci_recursive_conversion_readiness.OUT in outputs
    assert followers.ci_temporary_rows_decision_packet.OUT in outputs
    assert followers.ci_temporary_rows_decision_packet.DOC in outputs
    assert followers.reproducibility_boundary.MANIFEST_REL in outputs
    assert followers.reproducibility_boundary.DOC_REL in outputs


def test_the_boundary_step_runs_no_measurement() -> None:
    generation = followers.reproducibility_boundary.build_boundary(ROOT)["generation"]
    assert generation["live_rfb_comparison_run"] is False
    assert generation["leak_probe_run"] is False
    assert generation["test_frozen_items_built"] is False
    assert generation["model_calls"] is False


def test_the_makefile_and_the_protocol_wire_the_fixed_point_target() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    protocol = (ROOT / "docs/CI_RECEIPT.md").read_text(encoding="utf-8")
    assert "ci-recording-followers:" in makefile
    assert "scripts/ci_recording_followers.py build" in makefile
    assert "make ci-recording-followers" in protocol
    paper_target = makefile.split("\npaper:", 1)[1].split("\n\n", 1)[0]
    assert "scripts/ci_recording_followers.py build" in paper_target
    assert "scripts/paper.py build" not in paper_target
