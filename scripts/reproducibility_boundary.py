#!/usr/bin/env python3
"""Machine-visible freshness and evidence boundaries for Guards G-a and G-b.

The two boundaries are easy to blur:

- the RFB receipt can be correctly bound to the bytes of this tree while remaining the record
  of one historical live comparison, not a comparison run now;
- the Guard G-b counts can be well-formed recorded evidence while remaining adopted,
  unreproduced, stale and unusable at the freeze.

This script reads those states and writes `data/manifests/reproducibility_boundary.json` plus
the generated block of `docs/REPRODUCIBILITY_BOUNDARY.md`. It is static evidence accounting:
it starts no calculator, uses no network or Docker, runs no probe, builds no `test_frozen`
item and calls no model. The RFB receipt file itself is never edited except by the live fuzz
command named in the operator runbook; the leak-probe evidence and ledger are never edited
except by the authorized probe.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contabench import frozen  # noqa: E402
from contabench.audit import leak_protocol as lp  # noqa: E402
from contabench.audit.provenance import sha256_bytes  # noqa: E402
from contabench.validators.rfb_diff_fuzz import ENGINE_FILES  # noqa: E402

MANIFEST_REL = "data/manifests/reproducibility_boundary.json"
DOC_REL = "docs/REPRODUCIBILITY_BOUNDARY.md"
BEGIN = "<!-- BEGIN GENERATED: reproducibility-boundary -->"
END = "<!-- END GENERATED: reproducibility-boundary -->"
RFB_RECEIPT_REL = "data/manifests/rfb_diff_fuzz_receipt.json"
RFB_REPOS_REL = "data/manifests/rfb_repos_manifest.json"
SCHEMA = "contabench.reproducibility_boundary.v1"


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def render_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def load_json(root: Path, rel: str) -> dict[str, Any]:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def rfb_engine_fingerprint_at(root: Path) -> str:
    """The digest of `validators.rfb_diff_fuzz.engine_fingerprint`, parameterized by root."""
    digest = hashlib.sha256()
    for rel in ENGINE_FILES:
        digest.update(rel.encode("utf-8"))
        digest.update((root / "src" / "contabench" / rel).read_bytes())
    return digest.hexdigest()


def _step_control(
    *,
    sequence_role: str,
    measurement_effect: str,
    permission_required: str,
    agent_unilateral_execution: str,
    writes_committed_measurement_evidence: bool = False,
    builds_test_frozen: bool = False,
    requires_standing_test_frozen_grant: bool = False,
    operator_decision_step: bool = False,
) -> dict[str, Any]:
    """Machine-readable authority metadata for one runbook step.

    `agent_unilateral_execution == "allowed_static_check"` means only that the isolated step cannot
    create measurement evidence or a `test_frozen` access. It does not make an end-to-end evidence
    refresh agent-authorized; that authority remains with the operator trigger named by the runbook.
    """
    return {
        "sequence_role": sequence_role,
        "measurement_effect": measurement_effect,
        "permission_required": permission_required,
        "agent_unilateral_execution": agent_unilateral_execution,
        "writes_committed_measurement_evidence": writes_committed_measurement_evidence,
        "builds_test_frozen": builds_test_frozen,
        "requires_standing_test_frozen_grant": requires_standing_test_frozen_grant,
        "operator_decision_step": operator_decision_step,
    }


def _with_controls(
    steps: list[dict[str, str]], controls: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    if sorted(controls, key=int) != [str(n) for n in range(1, len(steps) + 1)]:
        raise ValueError("runbook control metadata does not cover every step exactly once")
    return [{**step, "control": controls[step["step"]]} for step in steps]


def _rfb_controls() -> dict[str, dict[str, Any]]:
    def control(step: str, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        return step, _step_control(**kwargs)

    return dict(
        [
            control(
                "1",
                sequence_role="static_boundary_check",
                measurement_effect="none",
                permission_required="none_static_check",
                agent_unilateral_execution="allowed_static_check",
            ),
            control(
                "2",
                sequence_role="external_clone_preparation",
                measurement_effect="external_environment_only",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "3",
                sequence_role="pinned_commit_checkout",
                measurement_effect="external_environment_only",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "4",
                sequence_role="calculator_start",
                measurement_effect="external_service_start_no_comparison",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "5",
                sequence_role="live_measurement",
                measurement_effect="live_rfb_comparison_and_receipt_write",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
                writes_committed_measurement_evidence=True,
            ),
            control(
                "6",
                sequence_role="service_cleanup",
                measurement_effect="external_environment_only",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "7",
                sequence_role="dependent_generated_records",
                measurement_effect="none",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "8",
                sequence_role="inspect_and_commit",
                measurement_effect="none",
                permission_required="operator_refresh_decision",
                agent_unilateral_execution="forbidden",
            ),
        ]
    )


def _gb_controls() -> dict[str, dict[str, Any]]:
    def control(step: str, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        return step, _step_control(**kwargs)

    return dict(
        [
            control(
                "1",
                sequence_role="ordinary_manifest_preparation",
                measurement_effect="none",
                permission_required="none_public_split_generation",
                agent_unilateral_execution="allowed_static_check",
            ),
            control(
                "2",
                sequence_role="renewal_design_refresh",
                measurement_effect="none",
                permission_required="none_public_split_generation",
                agent_unilateral_execution="allowed_static_check",
            ),
            control(
                "3",
                sequence_role="operator_decision_and_grant_composition",
                measurement_effect="none",
                permission_required="operator_renewal_decision",
                agent_unilateral_execution="forbidden",
                operator_decision_step=True,
            ),
            control(
                "4",
                sequence_role="operator_record_static_check",
                measurement_effect="none",
                permission_required="none_static_check",
                agent_unilateral_execution="allowed_static_check",
            ),
            control(
                "5",
                sequence_role="probe_preflight_without_access",
                measurement_effect="none",
                permission_required="none_static_check",
                agent_unilateral_execution="allowed_static_check",
            ),
            control(
                "6",
                sequence_role="single_authorized_probe",
                measurement_effect="test_frozen_access_probe_and_evidence_write",
                permission_required="operator_renewal_record_and_standing_grant",
                agent_unilateral_execution="forbidden",
                writes_committed_measurement_evidence=True,
                builds_test_frozen=True,
                requires_standing_test_frozen_grant=True,
            ),
            control(
                "7",
                sequence_role="evidence_commit_and_measured_record",
                measurement_effect="none",
                permission_required="operator_renewal_decision",
                agent_unilateral_execution="forbidden",
            ),
            control(
                "8",
                sequence_role="post_measurement_static_checks",
                measurement_effect="none",
                permission_required="none_static_check",
                agent_unilateral_execution="allowed_static_check",
            ),
        ]
    )


def _rfb_runbook(pinned_sha: str) -> list[dict[str, Any]]:
    clone = "external/rfb-calculators/calculadora-rtc-regime-regular"
    steps = [
        {
            "step": "1",
            "action": "Confirm that refresh is lawful and necessary",
            "command": "PYTHONPATH=src .venv/bin/python scripts/reproducibility_boundary.py --check",
            "writes": "nothing",
            "boundary": (
                "a static read only; time passing is not by itself a reason to spend a live "
                "comparison, and this command starts none"
            ),
        },
        {
            "step": "2",
            "action": "If the pinned clone is absent, clone the public RFB repository",
            "command": (
                "mkdir -p external/rfb-calculators && "
                f"git clone https://github.com/ReceitaFederal/calculadora-rtc-regime-regular.git {clone}"
            ),
            "writes": "the external clone only, outside the tracked tree",
            "boundary": "network use is explicit; no tracked receipt or manifest is edited",
        },
        {
            "step": "3",
            "action": "Check out the exact pinned RFB commit",
            "command": f"git -C {clone} checkout --detach {pinned_sha}",
            "writes": "the external clone only, outside the tracked tree",
            "boundary": (
                "changing the pin is a separate dated decision and manifest change, not an "
                "implicit part of a receipt refresh"
            ),
        },
        {
            "step": "4",
            "action": "Build and start the pinned calculator",
            "command": "PORT=18080 scripts/run_rfb_regular.sh",
            "writes": "the external clone build products, its SQLite database and a Docker container",
            "boundary": "the only service endpoint used by the next step is 127.0.0.1:18080",
        },
        {
            "step": "5",
            "action": "Run the live differential fuzz once",
            "command": "make diff-fuzz-live",
            "writes": RFB_RECEIPT_REL,
            "boundary": (
                "the receipt is written by the fuzzer and is never hand-edited; a failing or "
                "interrupted run is not silently replaced"
            ),
        },
        {
            "step": "6",
            "action": "Stop the calculator container",
            "command": "docker rm -f cb-rfb-regular",
            "writes": "no tracked file",
            "boundary": "cleanup only; omitting it does not make the receipt fresher or older",
        },
        {
            "step": "7",
            "action": "Rebuild dependent generated records",
            "command": (
                "make manifests && PYTHONPATH=src .venv/bin/python "
                "scripts/reproducibility_boundary.py --write"
            ),
            "writes": (
                "data/manifests/gold_hashes.json, data/manifests/replay_receipt.json, "
                "their generated followers and " + MANIFEST_REL
            ),
            "boundary": "a receipt-bound source edit also moves the wider engine fingerprint",
        },
        {
            "step": "8",
            "action": "Inspect and commit the complete delta with a dated decision entry",
            "command": (
                "git diff --check && git status --short && git diff -- "
                "data/manifests/rfb_diff_fuzz_receipt.json data/manifests/rfb_repos_manifest.json"
            ),
            "writes": "nothing",
            "boundary": (
                "the commit names whether the pin changed; no green validation is claimed "
                "unless validation actually completed"
            ),
        },
    ]
    return _with_controls(steps, _rfb_controls())


def rfb_boundary(root: Path) -> dict[str, Any]:
    receipt = load_json(root, RFB_RECEIPT_REL)
    repos = load_json(root, RFB_REPOS_REL)
    files = []
    for rel in ENGINE_FILES:
        path = "src/contabench/" + rel
        files.append({"path": path, "sha256": sha256_file(root / path)})
    current_engine = rfb_engine_fingerprint_at(root)
    pinned = repos["repos"]["calculadora-rtc-regime-regular"]["commit_sha"]
    engine_matches = current_engine == receipt.get("engine_sha256")
    pin_matches = pinned == receipt.get("rfb_commit_sha")
    passed_shape = (
        receipt.get("mode") == "live_rfb"
        and receipt.get("passed") is True
        and receipt.get("discrepancies") == 0
        and receipt.get("negative_control", {}).get("discrepancies", 0) > 0
    )
    if engine_matches and pin_matches and passed_shape:
        evidence_class = "file_bound_historical_live_receipt"
        usable_as = (
            "the committed Guard G-a receipt for the exact receipt-bound bytes and pinned "
            "RFB commit it names"
        )
    else:
        evidence_class = "not_a_current_valid_rfb_receipt"
        usable_as = "nothing: the live receipt path in the runbook is required before reliance"
    return {
        "receipt_path": RFB_RECEIPT_REL,
        "receipt_sha256": sha256_file(root / RFB_RECEIPT_REL),
        "receipt_result": {
            key: receipt.get(key)
            for key in (
                "mode",
                "engine_sha256",
                "rfb_commit_sha",
                "seed",
                "n_vectors",
                "n_compared",
                "compared_by_stratum",
                "fields_compared",
                "tolerance_brl",
                "vector_stream_sha256",
                "discrepancies",
                "passed",
                "not_covered",
                "excluded_not_implemented_by_rfb",
            )
        },
        "negative_control": receipt.get("negative_control"),
        "bound_files": files,
        "file_binding": {
            "current_engine_sha256": current_engine,
            "receipt_engine_sha256": receipt.get("engine_sha256"),
            "matches": engine_matches,
            "individual_file_hashes_are_boundary_metadata_not_receipt_schema": True,
            "what_match_means": (
                "the exact files the live comparison exercises have not moved since the "
                "receipt was written"
            ),
            "what_match_does_not_mean": (
                "that a comparison was run now, at this commit, by this script, or against "
                "any newer upstream calculator"
            ),
        },
        "upstream_pin": {
            "manifest_path": RFB_REPOS_REL,
            "manifest_pinned_commit": pinned,
            "receipt_commit": receipt.get("rfb_commit_sha"),
            "matches": pin_matches,
            "rfb_db_version": receipt.get("rfb_db_version"),
            "upstream_availability_or_later_movement_checked": False,
        },
        "time_freshness": {
            "receipt_has_measurement_timestamp": isinstance(receipt.get("measured_at"), str),
            "state": "unknown_by_design_no_timestamp_in_receipt_schema",
            "fresh_live_comparison_run_by_this_artifact": False,
        },
        "evidence_class": evidence_class,
        "usable_as": usable_as,
        "not_evidence_of": [
            "a live comparison run during generation of this boundary artifact",
            "continued availability or immutability of the upstream repository after pinning",
            "correctness of legacy ICMS, ISS, PIS, COFINS, IPI, Simples Nacional DAS, credit appropriation, the art. 348 cash waiver, or ISS situs and withholding",
            "agreement with any RFB commit other than the pinned commit named in the receipt",
        ],
        "operator_runbook": {
            "lawful_trigger": (
                "a deliberate change to a receipt-bound file or pinned calculator, or an "
                "explicit operator choice to measure again; never a unilateral freshness "
                "refresh by an agent"
            ),
            "forbidden_shortcuts": [
                "editing data/manifests/rfb_diff_fuzz_receipt.json by hand",
                "copying fields from an old receipt into a new engine",
                "treating make diff-fuzz-offline as agreement with RFB",
                "treating a matching file binding as a newly run comparison",
            ],
            "steps": _rfb_runbook(pinned),
        },
    }


def _gb_runbook() -> list[dict[str, Any]]:
    steps = [
        {
            "step": "1",
            "action": "Finish every generator change planned before the tag and rebuild the ordinary manifests",
            "command": "make manifests",
            "writes": "data/manifests/gold_hashes.json and replay-facing manifests",
            "boundary": "a probe authorized before the final engine is final buys no durable evidence",
        },
        {
            "step": "2",
            "action": "Refresh the renewal design on that exact engine",
            "command": "make gb-renewal-design",
            "writes": "data/manifests/gb_renewal_design.json and docs/GB_RENEWAL_PROTOCOL.md",
            "boundary": "builds dev and val_cal only; never test_frozen",
        },
        {
            "step": "3",
            "action": "The operator records the six renewal choices and writes the dated grant entry",
            "command": "edit data/manifests/gb_renewal_record.json and DECISIONS.md as a human/operator decision; commit",
            "writes": "the operator record and decision entry",
            "boundary": (
                "an agent never writes the grant on its own; the line must be exactly the "
                "line-standing rule in docs/LEAK_PROBE_OPERATOR_PACKET.md"
            ),
        },
        {
            "step": "4",
            "action": "Check the operator record",
            "command": "make gb-renewal-record-check",
            "writes": "nothing",
            "boundary": "refuses undecided, inconsistent, spent, withdrawn or wrong-engine records",
        },
        {
            "step": "5",
            "action": "Preflight the one authorized probe, substituting the entry id for D0NN",
            "command": "make leak-probe-preflight DECISION=D0NN",
            "writes": "nothing",
            "boundary": "builds dev and val_cal only; a refusal here costs no test_frozen access",
        },
        {
            "step": "6",
            "action": "Run the probe exactly once under that entry",
            "command": "make leak-probe DECISION=D0NN",
            "writes": "data/manifests/leak_probe.json and data/manifests/leak_probe_access.json",
            "boundary": (
                "this is the sole step that builds test_frozen in memory; it writes counts "
                "and one ledger record, never an item"
            ),
        },
        {
            "step": "7",
            "action": "Commit evidence and ledger whatever the gate result is, then mark the renewal record measured",
            "command": "edit data/manifests/gb_renewal_record.json to the measured state; commit all three files",
            "writes": "the renewal record plus the two probe artifacts",
            "boundary": "a failed probe is recorded evidence and is not hidden or retried under the same entry",
        },
        {
            "step": "8",
            "action": "Rebuild this static boundary and inspect the freeze state",
            "command": (
                "PYTHONPATH=src .venv/bin/python scripts/reproducibility_boundary.py --write && "
                "make leak-probe-check && make freeze-check"
            ),
            "writes": MANIFEST_REL + " and docs/REPRODUCIBILITY_BOUNDARY.md only",
            "boundary": "the checks build no test_frozen item and do not authorize another access",
        },
    ]
    return _with_controls(steps, _gb_controls())


def gb_boundary(root: Path) -> dict[str, Any]:
    evidence_bytes = (root / lp.EVIDENCE_REL).read_bytes()
    evidence = json.loads(evidence_bytes)
    log = load_json(root, lp.ACCESS_LOG_REL)
    decisions_text = (root / "DECISIONS.md").read_text(encoding="utf-8")
    structural_problems = lp.access_log_problems(log, decisions_text)
    last = log["accesses"][-1] if log.get("accesses") else {}
    readable = isinstance(last.get("binding"), dict) and set(last["binding"]) == lp.BINDING_KEYS
    moved = lp.moved_since(last["binding"], lp.current_binding(root)) if readable else None
    reading = frozen.read_decisions(decisions_text)
    revoked_by = reading.revocations.get((last.get("authorized_by"), "leak_probe"))
    fresh = lp.freshness(last, evidence, moved, revoked_by)
    grants = sorted(entry for entry, purpose in reading.grants if purpose == "leak_probe")
    evidence_class = (
        ("authorized" if last.get("kind") == "authorized" else "adopted")
        + f"_{fresh['state']}"
        + ("_usable_at_freeze" if fresh["usable_at_freeze"] else "_unusable_at_freeze")
    )
    return {
        "evidence_path": lp.EVIDENCE_REL,
        "evidence_sha256": sha256_bytes(evidence_bytes),
        "access_log_path": lp.ACCESS_LOG_REL,
        "access_log_sha256": sha256_file(root / lp.ACCESS_LOG_REL),
        "structural_problems": structural_problems,
        "last_access": {
            key: last.get(key)
            for key in (
                "n",
                "kind",
                "authorized_by",
                "asserted_by",
                "recorded_by",
                "evidence_commit",
                "reproduced_since",
                "n_per_family",
                "evidence_sha256",
            )
        },
        "n_accesses_recorded": len(log.get("accesses") or []),
        "standing_leak_probe_grants": grants,
        "evidence_result": {
            key: evidence.get(key)
            for key in (
                "n_test",
                "exact_sha256_overlap",
                "decision_tuple_overlap",
                "structural_config_overlap_rate",
                "mean_max_minhash_jaccard",
                "passed",
            )
        },
        "freshness": fresh,
        "revoked_by": revoked_by,
        "moved_since_measured": moved,
        "test_frozen_items_built_by_this_artifact": False,
        "evidence_class": evidence_class,
        "usable_as": (
            "current Guard G-b evidence at the freeze"
            if fresh["usable_at_freeze"]
            else "a negative boundary only: recorded or adopted counts that cannot close leak-evidence-current"
        ),
        "not_evidence_of": [
            "a probe run during generation of this boundary artifact",
            "the content, count, gold or hashes of any test_frozen item",
            "reproduction of adopted pre-protocol evidence unless the ledger explicitly says so",
            "sufficiency of dev-against-val_cal overlap as a measurement of test_frozen",
        ],
        "operator_runbook": {
            "lawful_trigger": (
                "only a standing DECISIONS.md entry carrying exactly one leak_probe grant, "
                "after the operator decides the renewal record choices; never an agent's "
                "unilateral freshness refresh"
            ),
            "forbidden_shortcuts": [
                "running make leak-probe without a standing entry-named grant",
                "editing data/manifests/leak_probe.json or data/manifests/leak_probe_access.json by hand",
                "using dev/val_cal overlap as if it measured test_frozen",
                "discarding or renumbering a recorded access after a failed or unwanted probe",
                "running a probe merely to make stale evidence look fresh before the engine to be tagged is final",
            ],
            "steps": _gb_runbook(),
        },
    }


CONTROL_KEYS = {
    "sequence_role",
    "measurement_effect",
    "permission_required",
    "agent_unilateral_execution",
    "writes_committed_measurement_evidence",
    "builds_test_frozen",
    "requires_standing_test_frozen_grant",
    "operator_decision_step",
}
CONTROL_VALIDATION_SCHEMA = "contabench.reproducibility_boundary_controls.v1"


def _target_block(makefile_text: str, target: str) -> list[str]:
    """Recipe lines of one simple Makefile target, without interpreting make."""
    block: list[str] = []
    inside = False
    target_start = re.compile(rf"^{re.escape(target)}\s*:")
    another_target = re.compile(r"^[A-Za-z0-9_.-]+\s*:")
    for line in makefile_text.splitlines():
        if target_start.match(line):
            inside = True
            continue
        if inside and another_target.match(line):
            break
        if inside:
            block.append(line)
    return block


_TARGET_HEADER = re.compile(
    r"^(?P<names>[A-Za-z0-9_.-]+(?:[ \t]+[A-Za-z0-9_.-]+)*)\s*:(?P<deps>[^#]*)"
)


def _target_entries(makefile_text: str) -> dict[str, dict[str, Any]]:
    """A conservative target-oriented reading of a Makefile, without interpreting make.

    It exists for a negative control only: whether one simple target puts the two sides of a
    measurement sequence together, either as dependencies or in separate recipe lines. It is
    not a Make parser; variables and included files remain outside what the scan can prove.
    """
    entries: dict[str, dict[str, Any]] = {}
    current: list[str] = []
    for line in makefile_text.splitlines():
        if line.startswith("\t"):
            for name in current:
                entries[name]["recipe"].append(line)
            continue
        header = _TARGET_HEADER.match(line)
        if header and not line.startswith("."):
            current = header["names"].split()
            for name in current:
                entries.setdefault(name, {"deps": "", "recipe": []})
                entries[name]["deps"] += " " + header["deps"].strip()
        elif line.strip():
            current = []
    return entries


_TARGET_WORD = r"[A-Za-z0-9_.-]"
_PROBE_TOKEN = rf"(?<!{_TARGET_WORD})leak-probe(?!{_TARGET_WORD})"
_PROBE_PREFLIGHT_TOKEN = rf"(?<!{_TARGET_WORD})leak-probe-preflight(?!{_TARGET_WORD})"
_LIVE_FUZZ_TOKEN = rf"(?<!{_TARGET_WORD})diff-fuzz-live(?!{_TARGET_WORD})"


def _target_text_closure(
    entries: dict[str, dict[str, Any]],
    name: str,
    depth: int = 4,
    seen: frozenset[str] = frozenset(),
) -> str:
    """The text of one target plus its simple target dependencies, for a negative scan only."""
    if name not in entries or name in seen or depth < 0:
        return ""
    entry = entries[name]
    parts = [entry["deps"], *entry["recipe"]]
    for dep in entry["deps"].split():
        if dep in entries:
            parts.append(_target_text_closure(entries, dep, depth - 1, seen | {name}))
    return "\n".join(parts)


def _probe_invocation(line: str) -> bool:
    return (
        re.search(rf"(?:\$\(MAKE\)\s+|\bmake\s+|\brun\s+){_PROBE_TOKEN}", line) is not None
        or re.search(rf"^\s*{_PROBE_TOKEN}(?=\s|$)", line) is not None
    )


def _live_rfb_invocation(line: str) -> bool:
    return re.search(_LIVE_FUZZ_TOKEN, line) is not None or "--mode live" in line


def _script_execution_problems(source: str) -> list[str]:
    """AST-visible measurement/network execution seams of the boundary script itself."""
    tree = ast.parse(source)
    forbidden_imports = {"subprocess", "urllib", "requests", "docker", "socket"}
    forbidden_calls = {
        "urlopen",
        "run_authorized_probe",
        "generate_full_split",
        "run_diff_fuzz",
        "probe_session",
        "Popen",
    }
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in forbidden_imports:
                    problems.append(f"imports {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module.split(".")[0] in forbidden_imports:
                problems.append(f"imports from {module}")
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            else:
                name = ""
            if name in forbidden_calls:
                problems.append(f"calls {name}")
    return sorted(set(problems))


def validate_static_controls(root: Path, boundary: dict[str, Any]) -> dict[str, Any]:
    """Validate the non-automation and authority boundaries without executing any runbook step."""
    checks: list[dict[str, Any]] = []

    def add(check_id: str, passed: bool, detail: str) -> None:
        checks.append({"id": check_id, "passed": bool(passed), "detail": detail})

    rfb_steps = boundary["rfb_guard_g_a"]["operator_runbook"]["steps"]
    gb_steps = boundary["leak_guard_g_b"]["operator_runbook"]["steps"]
    metadata_problems = []
    for label, steps in (("rfb", rfb_steps), ("gb", gb_steps)):
        for step in steps:
            control = step.get("control")
            if not isinstance(control, dict):
                metadata_problems.append(f"{label} step {step.get('step')}: no control")
            elif set(control) != CONTROL_KEYS:
                metadata_problems.append(
                    f"{label} step {step.get('step')}: control keys are not the registered set"
                )
    add(
        "runbook_steps_have_exact_control_metadata",
        not metadata_problems,
        "; ".join(metadata_problems)
        or "every runbook step has exactly the registered control keys",
    )

    rfb_receipt_steps = [
        step
        for step in rfb_steps
        if step.get("control", {}).get("writes_committed_measurement_evidence") is True
    ]
    add(
        "rfb_exactly_one_live_receipt_step",
        len(rfb_receipt_steps) == 1
        and rfb_receipt_steps[0].get("command") == "make diff-fuzz-live"
        and rfb_receipt_steps[0].get("control", {}).get("measurement_effect")
        == "live_rfb_comparison_and_receipt_write",
        "exactly one runbook step writes the RFB receipt: make diff-fuzz-live",
    )
    rfb_live_control = (
        rfb_receipt_steps[0].get("control", {}) if len(rfb_receipt_steps) == 1 else {}
    )
    add(
        "rfb_live_step_is_operator_controlled",
        rfb_live_control.get("permission_required") == "operator_refresh_decision"
        and rfb_live_control.get("agent_unilateral_execution") == "forbidden"
        and rfb_live_control.get("builds_test_frozen") is False,
        "the live RFB step requires an operator refresh decision and is forbidden as a unilateral agent action",
    )
    add(
        "rfb_runbook_has_no_probe_or_frozen_step",
        not any(
            step.get("control", {}).get("builds_test_frozen") is True
            or _probe_invocation(step.get("command", ""))
            for step in rfb_steps
        ),
        "no RFB refresh step invokes the leak probe or builds test_frozen",
    )

    gb_probe_steps = [
        step
        for step in gb_steps
        if step.get("control", {}).get("writes_committed_measurement_evidence") is True
    ]
    add(
        "gb_exactly_one_probe_step",
        len(gb_probe_steps) == 1
        and gb_probe_steps[0].get("command") == "make leak-probe DECISION=D0NN"
        and gb_probe_steps[0].get("control", {}).get("measurement_effect")
        == "test_frozen_access_probe_and_evidence_write",
        "exactly one renewal step writes Guard G-b evidence: make leak-probe DECISION=D0NN",
    )
    gb_probe_control = gb_probe_steps[0].get("control", {}) if len(gb_probe_steps) == 1 else {}
    add(
        "gb_probe_step_is_grant_and_operator_controlled",
        gb_probe_control.get("permission_required") == "operator_renewal_record_and_standing_grant"
        and gb_probe_control.get("agent_unilateral_execution") == "forbidden"
        and gb_probe_control.get("requires_standing_test_frozen_grant") is True
        and gb_probe_control.get("builds_test_frozen") is True,
        "the probe step requires the operator renewal record and a standing grant, and is forbidden as a unilateral agent action",
    )
    decision_steps = [
        step for step in gb_steps if step.get("control", {}).get("operator_decision_step") is True
    ]
    add(
        "gb_operator_decision_precedes_probe",
        len(decision_steps) == 1
        and len(gb_probe_steps) == 1
        and int(decision_steps[0].get("step", "0")) < int(gb_probe_steps[0].get("step", "0"))
        and decision_steps[0].get("control", {}).get("permission_required")
        == "operator_renewal_decision",
        "the operator decision and grant-composition step is unique and precedes the probe step",
    )
    add(
        "gb_runbook_has_no_live_rfb_step",
        not any(
            step.get("control", {}).get("measurement_effect")
            == "live_rfb_comparison_and_receipt_write"
            or _live_rfb_invocation(step.get("command", ""))
            for step in gb_steps
        ),
        "no Guard G-b renewal step invokes the live RFB comparison",
    )

    makefile_path = root / "Makefile"
    if not makefile_path.exists():
        add("validate_excludes_live_rfb", False, "Makefile is missing")
        add("validate_excludes_test_frozen_probe", False, "Makefile is missing")
        add("probe_target_requires_decision", False, "Makefile is missing")
        add("static_boundary_targets_are_separate", False, "Makefile is missing")
        add("no_composite_rfb_refresh_target", False, "Makefile is missing")
        add("no_composite_probe_renewal_target", False, "Makefile is missing")
    else:
        makefile_text = makefile_path.read_text(encoding="utf-8")
        validate_recipe = _target_block(makefile_text, "validate")
        live_in_validate = [line for line in validate_recipe if _live_rfb_invocation(line)]
        probe_in_validate = [line for line in validate_recipe if _probe_invocation(line)]
        add(
            "validate_excludes_live_rfb",
            bool(validate_recipe) and not live_in_validate,
            "make validate has no live RFB invocation"
            if not live_in_validate
            else "; ".join(live_in_validate),
        )
        add(
            "validate_excludes_test_frozen_probe",
            bool(validate_recipe) and not probe_in_validate,
            "make validate has leak-probe-check but no probe invocation"
            if not probe_in_validate
            else "; ".join(probe_in_validate),
        )
        probe_recipe_text = "\n".join(_target_block(makefile_text, "leak-probe"))
        add(
            "probe_target_requires_decision",
            '[ -z "$(DECISION)" ]' in probe_recipe_text
            and "exit 2" in probe_recipe_text
            and "--frozen-access-decision $(DECISION)" in probe_recipe_text,
            "the leak-probe target refuses without DECISION and passes that decision to the guard",
        )
        boundary_write_text = "\n".join(_target_block(makefile_text, "reproducibility-boundary"))
        boundary_check_text = "\n".join(
            _target_block(makefile_text, "reproducibility-boundary-check")
        )
        add(
            "static_boundary_targets_are_separate",
            "scripts/reproducibility_boundary.py --write" in boundary_write_text
            and "scripts/reproducibility_boundary.py --check" in boundary_check_text
            and "--write" not in boundary_check_text
            and not any(
                _live_rfb_invocation(line) or _probe_invocation(line)
                for line in boundary_write_text.splitlines()
            )
            and not any(
                _live_rfb_invocation(line) or _probe_invocation(line)
                for line in boundary_check_text.splitlines()
            ),
            "the boundary writer and checker are separate Makefile targets and neither invokes a measurement",
        )
        recipes = [line for line in makefile_text.splitlines() if line.startswith("\t")]
        composite_rfb_lines = [
            line.strip()
            for line in recipes
            if "run_rfb_regular.sh" in line and _live_rfb_invocation(line)
        ]
        composite_probe_lines = [
            line.strip()
            for line in recipes
            if re.search(_PROBE_PREFLIGHT_TOKEN, line) and _probe_invocation(line)
        ]
        target_entries = _target_entries(makefile_text)
        composite_rfb_targets = []
        composite_probe_targets = []
        for name in sorted(target_entries):
            target_text = _target_text_closure(target_entries, name)
            if "run_rfb_regular.sh" in target_text and _live_rfb_invocation(target_text):
                composite_rfb_targets.append(name)
            if re.search(_PROBE_PREFLIGHT_TOKEN, target_text) and re.search(
                _PROBE_TOKEN, target_text
            ):
                composite_probe_targets.append(name)
        composite_rfb = [*composite_rfb_lines, *composite_rfb_targets]
        composite_probe = [*composite_probe_lines, *composite_probe_targets]
        add(
            "no_composite_rfb_refresh_target",
            not composite_rfb,
            "no Makefile recipe chains calculator startup into the live fuzz, on one line, "
            "across recipe lines or through target dependencies"
            if not composite_rfb
            else "; ".join(composite_rfb),
        )
        add(
            "no_composite_probe_renewal_target",
            not composite_probe,
            "no Makefile recipe chains preflight into the probe, on one line, across recipe "
            "lines or through target dependencies"
            if not composite_probe
            else "; ".join(composite_probe),
        )

    script_path = root / "scripts" / "reproducibility_boundary.py"
    if not script_path.exists():
        add("script_has_no_measurement_execution_path", False, "script is missing")
    else:
        execution_problems = _script_execution_problems(script_path.read_text(encoding="utf-8"))
        add(
            "script_has_no_measurement_execution_path",
            not execution_problems,
            "the static boundary script has no AST-visible subprocess, network, probe, split-generation or fuzz call"
            if not execution_problems
            else "; ".join(execution_problems),
        )
    add(
        "boundary_writes_are_allowlisted",
        boundary["generation"].get("writes_only_when_invoked_with_write")
        == [MANIFEST_REL, DOC_REL],
        "generation is declared to write only the boundary manifest and document",
    )

    return {
        "schema": CONTROL_VALIDATION_SCHEMA,
        "all_passed": all(check["passed"] for check in checks),
        "reading": (
            "A pass is a static non-automation boundary only: it does not execute, authorize, "
            "refresh or validate either measurement."
        ),
        "checks": checks,
    }


def build_boundary(root: Path = ROOT) -> dict[str, Any]:
    boundary = {
        "schema": SCHEMA,
        "what_this_is": (
            "A static machine-readable boundary between file-bound historical evidence, fresh "
            "measurement, operator authorization and mere validation. It refreshes no evidence "
            "and performs no measurement."
        ),
        "generation": {
            "deterministic_no_timestamp": True,
            "network": False,
            "docker": False,
            "live_rfb_comparison_run": False,
            "leak_probe_run": False,
            "test_frozen_items_built": False,
            "model_calls": False,
            "writes_only_when_invoked_with_write": [MANIFEST_REL, DOC_REL],
        },
        "input_sha256": {
            rel: sha256_file(root / rel)
            for rel in (
                RFB_RECEIPT_REL,
                RFB_REPOS_REL,
                lp.EVIDENCE_REL,
                lp.ACCESS_LOG_REL,
                lp.GOLD_MANIFEST_REL,
                "DECISIONS.md",
                "Makefile",
                "scripts/reproducibility_boundary.py",
            )
        },
        "rfb_guard_g_a": rfb_boundary(root),
        "leak_guard_g_b": gb_boundary(root),
        "combined_rules": [
            "a passing static check is evidence that committed bytes are internally bound, never evidence that a measurement just ran",
            "offline differential fuzzing is an internal invariant check and is never agreement with RFB",
            "dev-against-val_cal leakage counts are a public-split control and are never a test_frozen measurement",
            "staleness does not license an agent to run a live RFB comparison or a test_frozen probe",
            "an operator runbook step that writes evidence must be followed by an honest commit of failure as well as success",
            "the Makefile scan is a negative control over simple targets only: variables, included files and shell indirection remain outside what it can prove",
        ],
    }
    boundary["static_control_validation"] = validate_static_controls(root, boundary)
    return boundary


def _money(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if value is None:
        return "none"
    if isinstance(value, (dict, list)):
        return "`" + json.dumps(value, ensure_ascii=False, sort_keys=True) + "`"
    return f"`{value}`"


def render_generated_block(boundary: dict[str, Any]) -> str:
    rfb = boundary["rfb_guard_g_a"]
    gb = boundary["leak_guard_g_b"]
    moved = gb["moved_since_measured"] or {}
    lines = [
        BEGIN,
        "",
        f"Generated by `scripts/reproducibility_boundary.py` from `{MANIFEST_REL}`. Generation runs no live RFB comparison, no probe and no model, and builds no `test_frozen` item.",
        "",
        "### Machine-visible RFB boundary",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| evidence class | `{rfb['evidence_class']}` |",
        f"| receipt mode and verdict | `{rfb['receipt_result']['mode']}`, passed `{str(rfb['receipt_result']['passed']).lower()}` |",
        f"| receipt-bound engine matches this tree | {str(rfb['file_binding']['matches']).lower()} |",
        f"| pinned RFB commit matches receipt | {str(rfb['upstream_pin']['matches']).lower()} |",
        "| live comparison run by this artifact | no |",
        f"| receipt timestamp | {rfb['time_freshness']['state']} |",
        "",
        "Receipt-bound files, with the hashes this boundary reads now:",
        "",
        "| File | SHA-256 |",
        "|---|---|",
    ]
    lines += [f"| `{row['path']}` | `{row['sha256']}` |" for row in rfb["bound_files"]]
    lines += [
        "",
        "### Machine-visible Guard G-b boundary",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| evidence class | `{gb['evidence_class']}` |",
        f"| last access | {_money({k: gb['last_access'].get(k) for k in ('n', 'kind', 'authorized_by', 'evidence_commit', 'reproduced_since')})} |",
        f"| state | `{gb['freshness']['state']}` |",
        f"| staleness class | `{gb['freshness']['staleness']}` |",
        f"| usable at freeze | {str(gb['freshness']['usable_at_freeze']).lower()} |",
        f"| not usable because | {_money(gb['freshness']['reasons'])} |",
        f"| standing leak-probe grants | {_money(gb['standing_leak_probe_grants'])} |",
        f"| probe sources moved | {_money(moved.get('probe_sources'))} |",
        f"| reference item cells moved | `{len(moved.get('reference_items') or [])}` |",
        f"| engine moved since measurement | {_money(moved.get('engine'))} |",
        "| test_frozen items built by this artifact | no |",
        "",
        "### Static control validation",
        "",
        f"| all controls pass | {str(boundary['static_control_validation']['all_passed']).lower()} |",
        "",
        "| Control | Pass | Reading |",
        "|---|---|---|",
    ]
    lines += [
        f"| `{check['id']}` | {str(check['passed']).lower()} | {check['detail']} |"
        for check in boundary["static_control_validation"]["checks"]
    ]
    lines += [
        "",
        "### Exact operator command sequence index",
        "",
        "The machine-readable runbooks are in the manifest under `rfb_guard_g_a.operator_runbook.steps` and `leak_guard_g_b.operator_runbook.steps`. The human-readable versions below expand the same steps. The generated tables are state and permission boundaries, not evidence refreshed by their generation.",
        "",
        END,
    ]
    return "\n".join(lines) + "\n"


def replace_block(text: str, block: str) -> str:
    start = text.index(BEGIN)
    end = text.index(END, start) + len(END)
    return text[:start] + block.rstrip("\n") + text[end:]


def write_outputs(root: Path = ROOT) -> dict[str, Any]:
    boundary = build_boundary(root)
    (root / MANIFEST_REL).write_text(render_json(boundary), encoding="utf-8")
    doc = root / DOC_REL
    doc.write_text(
        replace_block(doc.read_text(encoding="utf-8"), render_generated_block(boundary)),
        encoding="utf-8",
    )
    return boundary


def problems(root: Path = ROOT) -> list[str]:
    expected = build_boundary(root)
    found: list[str] = []
    path = root / MANIFEST_REL
    if not path.exists():
        found.append(f"{MANIFEST_REL}: missing; run scripts/reproducibility_boundary.py --write")
    elif path.read_text(encoding="utf-8") != render_json(expected):
        found.append(
            f"{MANIFEST_REL}: not what this tree gives; run scripts/reproducibility_boundary.py --write"
        )
    doc = root / DOC_REL
    if not doc.exists():
        found.append(f"{DOC_REL}: missing")
    else:
        try:
            expected_doc = replace_block(
                doc.read_text(encoding="utf-8"), render_generated_block(expected)
            )
        except ValueError:
            found.append(f"{DOC_REL}: generated block markers are missing")
        else:
            if doc.read_text(encoding="utf-8") != expected_doc:
                found.append(
                    f"{DOC_REL}: generated block is stale; run scripts/reproducibility_boundary.py --write"
                )
    for check in expected["static_control_validation"]["checks"]:
        if not check["passed"]:
            found.append(f"static control {check['id']}: {check['detail']}")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="write the manifest and document block")
    mode.add_argument("--check", action="store_true", help="compare without writing")
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.write:
        boundary = write_outputs(root)
        print(
            "wrote "
            f"{MANIFEST_REL} and {DOC_REL}: RFB {boundary['rfb_guard_g_a']['evidence_class']}; "
            f"G-b {boundary['leak_guard_g_b']['evidence_class']}; no measurement run"
        )
        return 0
    found = problems(root)
    if found:
        for problem in found:
            print(problem, file=sys.stderr)
        return 1
    boundary = build_boundary(root)
    print(
        "reproducibility-boundary: current static boundary; no measurement run; "
        f"RFB {boundary['rfb_guard_g_a']['evidence_class']}; "
        f"G-b {boundary['leak_guard_g_b']['evidence_class']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
