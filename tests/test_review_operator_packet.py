"""The executable operator/reviewer packet for the professional review (DECISIONS.md D179).

The packet is a runbook generated from committed artifacts. These tests hold it to a fresh run
and state the safety properties directly: no answer or intake line is fabricated, the exact
hashes are the committed hashes, the blind-minimum questions remain open, and rollback names
the hard stops instead of inventing repairs.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "_review_operator_packet_test", ROOT / "scripts" / "review_operator_packet.py"
)
rop = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = rop
_spec.loader.exec_module(rop)

RECORD = json.loads((ROOT / rop.OUT_REL).read_text(encoding="utf-8"))
PRODUCTION = json.loads((ROOT / rop.PRODUCTION_REL).read_text(encoding="utf-8"))
BLIND = json.loads((ROOT / rop.BLIND_REL).read_text(encoding="utf-8"))


def test_record_and_document_are_what_this_tree_gives() -> None:
    for rel, text in rop.outputs().items():
        assert (ROOT / rel).read_text(encoding="utf-8") == text, (
            f"{rel}: run make review-operator-packet"
        )


def test_nothing_is_decided_or_passed_off_as_review_evidence() -> None:
    assert RECORD["decided"] is None
    assert RECORD["registered"] is False
    assert RECORD["evidence_status"] == "no_review_operator_packet_only"
    assert RECORD["tree_today"]["production_verdict"] == "refused"
    assert RECORD["blind_minimum_controls"]["decided"] is None
    assert not (ROOT / "data" / "review").exists()


def test_operator_file_hashes_are_exactly_the_committed_bytes() -> None:
    rows = RECORD["file_set"]["operator_files"]
    assert len(rows) == len(rop.OPERATOR_FILES)
    for row in rows:
        data = (ROOT / row["path"]).read_bytes()
        assert row["sha256"] == hashlib.sha256(data).hexdigest()
        assert row["bytes"] == len(data)
    assert rop.OUT_REL not in {row["path"] for row in rows}
    assert rop.DOC_REL not in {row["path"] for row in rows}


def test_reviewer_file_set_is_the_committed_kit_manifest() -> None:
    kits = json.loads((ROOT / rop.KITS_REL).read_text(encoding="utf-8"))
    slots = RECORD["file_set"]["reviewer_receives_exactly_one_archive_per_slot"]
    assert set(slots) == {"A", "B"}
    for slot, row in slots.items():
        assert row["archive_sha256"] == kits["slots"][slot]["archive_sha256"]
        assert row["files"] == kits["slots"][slot]["files"]
        assert row["response_template_sha256"] == (kits["slots"][slot]["response_template_sha256"])
    assert "data/manifests/review_pack/key.jsonl" in RECORD["file_set"]["never_sent"]


def test_intake_templates_are_not_valid_lines_and_fabricate_no_response_hash() -> None:
    for row in RECORD["intake_lines"]["slots"].values():
        template = row["intake_template_not_a_line"]
        assert row["archive_sha256"] in template
        assert "response=<64 lowercase hex" in template
        assert rop.rpp._LINE.fullmatch(template) is None
    document = (ROOT / rop.DOC_REL).read_text(encoding="utf-8")
    assert re.search(r"response=[0-9a-f]{64}(?![0-9a-f])", document) is None


def test_blind_minimum_controls_are_read_not_rewritten() -> None:
    controls = RECORD["blind_minimum_controls"]
    packet = BLIND["owner_professional_decision_packet"]
    assert controls["decision_packet"] == {
        "json_pointer": "/owner_professional_decision_packet",
        "schema": packet["schema"],
        "status": packet["status"],
        "decision": None,
        "contains": [
            "candidate_rules",
            "rule_set_consequences",
            "professional_consequences",
            "adoption_proof_obligations",
            "report_proof_obligations",
            "rollback_phases",
        ],
    }
    assert controls["questions"] == BLIND["questions"]
    assert controls["rules"] == BLIND["rules"]
    assert [row["scenario"] for row in controls["scenarios"]] == [
        row["scenario"] for row in BLIND["scenarios"]
    ]
    assert any(
        row["scenario"] == "no_blind_answer_cleared_by_both_reviewers_with_a_well_formed_entry"
        and row["registered_gate_passed"] is True
        for row in controls["scenarios"]
    )


def test_refusal_classes_partition_the_production_path_refusals() -> None:
    expected = {}
    for code, row in PRODUCTION["refusals"].items():
        expected.setdefault(row["class"], []).append(code)
    assert {cls: row["codes"] for cls, row in RECORD["refusal_classes"].items()} == expected


def test_rollback_names_implemented_routes_and_hard_stops_without_inventing_repairs() -> None:
    rows = {row["situation"]: row for row in RECORD["rollback"]}
    assert any(row["status"] == "implemented_in_protocol" for row in rows.values())
    hard = [row for row in rows.values() if row["status"].startswith("hard_stop")]
    assert len(hard) >= 4
    assert any("incomplete round" in row["implemented_route"] for row in hard)
    assert any("none registered" == row["implemented_route"] for row in hard)
    assert "rewritten git history" in RECORD["hard_stops"]


def test_reviewer_execution_is_an_index_back_to_the_archived_instructions() -> None:
    steps = {row["step"] for row in RECORD["reviewer_execution"]}
    assert steps == {
        "verify the archive contents",
        "answer the blind pass",
        "route questions",
        "return exactly one file",
    }
    assert all(
        row["authoritative_text"] == "INSTRUCOES_REVISOR.md inside the slot archive"
        for row in RECORD["reviewer_execution"]
    )


def test_execution_order_reaches_status_only_after_import_and_intake() -> None:
    phases = [row["phase"] for row in RECORD["execution"]]
    assert phases[0].startswith("0. Stop before engagement")
    assert phases[-1].startswith("6. Unblind, resolve, report")
    joined = "\n".join("\n".join(row["commands"]) for row in RECORD["execution"])
    assert "make review-import" in joined
    assert "make review-intake-line" in joined
    assert "make review-production-status" in joined


def _generated_output_owners() -> dict[str, str]:
    gmap = json.loads((ROOT / "data/staleness/generated_file_map.json").read_text(encoding="utf-8"))
    return {output: entry["id"] for entry in gmap["entries"] for output in entry["outputs"]}


def test_fixed_point_order_is_the_makefile_target_and_covers_exactly_the_generated_inputs() -> None:
    fixed = RECORD["regeneration_fixed_point"]
    assert fixed["build_order"] == rop.REGENERATION_ORDER
    assert fixed["direct_generated_inputs"] == rop.DIRECT_GENERATED_INPUTS

    lines = (ROOT / "Makefile").read_text(encoding="utf-8").splitlines()
    start = lines.index(
        "review-operator-packet-fixedpoint: ## Rebuild the direct generated inputs of the professional-review operator packet in dependency order, then the packet itself. Reads and rewrites committed generated files only; no review evidence, model call or test_frozen item (under a minute)."
    )
    recipe = []
    for line in lines[start + 1 :]:
        if not line.startswith("\t"):
            break
        recipe.append(line.strip())
    assert recipe == [
        *(f"$(MAKE) {target}" for target in rop.REGENERATION_ORDER),
        "$(MAKE) review-operator-packet-check",
    ]

    packet_inputs = {path for path, _role, _send in rop.OPERATOR_FILES} | {
        rop.PRODUCTION_REL,
        rop.BLIND_REL,
        rop.KITS_REL,
    }
    owners = _generated_output_owners()
    generated_inputs = {path: owners[path] for path in sorted(packet_inputs) if path in owners}
    declared = {
        path: owner for owner, paths in rop.DIRECT_GENERATED_INPUTS.items() for path in paths
    }
    assert generated_inputs == declared
    assert rop.REGENERATION_ORDER[-1] == "review-operator-packet"
    for owner in dict.fromkeys(generated_inputs.values()):
        assert rop.REGENERATION_ORDER.index(owner) < rop.REGENERATION_ORDER.index(
            "review-operator-packet"
        )


def test_fixed_point_has_no_self_reference_or_upstream_feedback() -> None:
    packet_inputs = {path for path, _role, _send in rop.OPERATOR_FILES} | {
        rop.PRODUCTION_REL,
        rop.BLIND_REL,
        rop.KITS_REL,
    }
    assert rop.OUT_REL not in packet_inputs
    assert rop.DOC_REL not in packet_inputs
    for rel in rop.UPSTREAM_GENERATOR_SCRIPTS:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert rop.OUT_REL not in text
        assert rop.DOC_REL not in text
    owners = _generated_output_owners()
    assert "DECISIONS.md" not in owners


def test_the_staleness_map_names_the_packets_scoped_inputs_instead_of_the_whole_tree() -> None:
    gmap = json.loads((ROOT / "data/staleness/generated_file_map.json").read_text(encoding="utf-8"))
    entry = next(row for row in gmap["entries"] if row["id"] == "review-operator-packet")
    assert "**" not in entry["inputs"]
    direct = {path for path, _role, _send in rop.OPERATOR_FILES} | {
        rop.PRODUCTION_REL,
        rop.BLIND_REL,
        rop.KITS_REL,
        "scripts/review_operator_packet.py",
        "scripts/review_production_path.py",
        "scripts/review_blind_minimum.py",
        "scripts/review_evidence_gaps.py",
    }
    import fnmatch

    def covered(path: str) -> bool:
        return any(
            pattern.endswith("/**")
            and path.startswith(pattern[:-2])
            or fnmatch.fnmatchcase(path, pattern)
            for pattern in entry["inputs"]
        )

    missing = sorted(path for path in direct if not covered(path))
    assert missing == []
