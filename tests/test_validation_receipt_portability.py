"""Validation-receipt portability and independent-verifier consumption controls (D278).

These tests use committed legacy receipts and synthetic packages under temporary directories.
They rerun no validation, call no model, build no `test_frozen` item and treat artifact
integrity as distinct from a validation outcome.
"""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import io
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

needs_git_checkout = pytest.mark.skipif(
    not (ROOT / ".git").exists(),
    reason="a copy without .git cannot read HEAD or history",
)

_spec = importlib.util.spec_from_file_location(
    "_validation_receipt_portability", ROOT / "scripts" / "validation_receipt_portability.py"
)
assert _spec is not None and _spec.loader is not None
vp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vp)

MANIFEST = json.loads((ROOT / vp.OUT_REL).read_text(encoding="utf-8"))

# The committed inventory is part of the gate, not an input to it. D289 derived
# these sets from the directory after adopting the third portable red receipt; the wave-20
# repair restores exact pins at the inventory the integrated tree actually created. A future
# receipt adoption must edit these constants in the same commit and say so in its decision entry.
EXPECTED_RED_PORTABLE_RECEIPTS = frozenset(
    {
        "b9b113752ec3f391cca4606ac1b3cee5878f7154",
        "1c5b8b6ad1cfae6203830f5baa96769d9f368a78",
        "6bffc9105af64c696a1cf4166eca6e1a1bc82f2a",
        "3e9f46d5bd462be2919287d84b4edc544e29f253",
    }
)
EXPECTED_GREEN_PORTABLE_RECEIPTS = frozenset(
    {
        "1257559e6af5d17e06a54602ce47bcb8892dacba",
        "4d838d4d711ee9a00e29796560cbb2d049a25747",
    }
)
EXPECTED_PORTABLE_RECEIPTS = EXPECTED_RED_PORTABLE_RECEIPTS | EXPECTED_GREEN_PORTABLE_RECEIPTS
EXPECTED_LEGACY_RECEIPTS = frozenset(
    {
        "2320a6dffd7be64e7a3c562e557034a5428a214c",
        "293159ff7b1adf522d77c892d0d94e5b5759b7d6",
        "5d918c3496899aa0d475a1f4fc57a1747353a204",
        "98fff1a9e2720afa936178eb85386b2e40c16b3e",
    }
)
EXPECTED_RECEIPTS = EXPECTED_PORTABLE_RECEIPTS | EXPECTED_LEGACY_RECEIPTS
EXPECTED_RECEIPT_DIR_FILES = frozenset(
    {
        "1257559e6af5d17e06a54602ce47bcb8892dacba.attempt-1.log.gz",
        "1257559e6af5d17e06a54602ce47bcb8892dacba.json",
        "1257559e6af5d17e06a54602ce47bcb8892dacba.portable.json",
        "3e9f46d5bd462be2919287d84b4edc544e29f253.attempt-1.log.gz",
        "3e9f46d5bd462be2919287d84b4edc544e29f253.json",
        "3e9f46d5bd462be2919287d84b4edc544e29f253.portable.json",
        "4d838d4d711ee9a00e29796560cbb2d049a25747.attempt-1.log.gz",
        "4d838d4d711ee9a00e29796560cbb2d049a25747.json",
        "4d838d4d711ee9a00e29796560cbb2d049a25747.portable.json",
        "1c5b8b6ad1cfae6203830f5baa96769d9f368a78.attempt-1.log.gz",
        "1c5b8b6ad1cfae6203830f5baa96769d9f368a78.json",
        "1c5b8b6ad1cfae6203830f5baa96769d9f368a78.portable.json",
        "2320a6dffd7be64e7a3c562e557034a5428a214c.json",
        "293159ff7b1adf522d77c892d0d94e5b5759b7d6.json",
        "5d918c3496899aa0d475a1f4fc57a1747353a204.json",
        "6bffc9105af64c696a1cf4166eca6e1a1bc82f2a.attempt-1.log.gz",
        "6bffc9105af64c696a1cf4166eca6e1a1bc82f2a.json",
        "6bffc9105af64c696a1cf4166eca6e1a1bc82f2a.portable.json",
        "98fff1a9e2720afa936178eb85386b2e40c16b3e.json",
        "b9b113752ec3f391cca4606ac1b3cee5878f7154.attempt-2.log.gz",
        "b9b113752ec3f391cca4606ac1b3cee5878f7154.json",
        "b9b113752ec3f391cca4606ac1b3cee5878f7154.portable.json",
    }
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def _canonical_gzip(data: bytes) -> bytes:
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=out, compresslevel=9, mtime=0) as gz:
        gz.write(data)
    return out.getvalue()


def _write_synthetic_package(tmp_path: Path, *, rc: int = 0) -> Path:
    """Write a well-shaped synthetic revision-2 pair for HEAD in a temporary directory."""
    sha = _git("rev-parse", "HEAD")
    tree = _git("rev-parse", "HEAD^{tree}")
    template_sha = "6bffc9105af64c696a1cf4166eca6e1a1bc82f2a"
    receipt_dir = ROOT / "data" / "integration" / "validate_receipts"
    raw = json.loads((receipt_dir / f"{template_sha}.json").read_text(encoding="utf-8"))
    package = json.loads(
        (receipt_dir / f"{template_sha}.portable.json").read_text(encoding="utf-8")
    )

    environment = raw["environment"]
    environment["boundary"]["source"] = {
        "class": "scratch_clone_exact_git_tree",
        "exact_git_tree": True,
        "working_tree_might_contain_ignored_files": False,
    }
    environment["boundary"]["toolchain"] = {
        "class": "recorder_tools_injected_into_scratch_clone",
        "fresh_environment_constructed": False,
        "integrator_tool_environment_used": True,
    }
    raw.update(
        {
            "commit": sha,
            "tree": tree,
            "command": "make validate",
            "rc": rc,
            "mode": "scratch_clone",
            "clean_before": True,
            "clean_after": True,
        }
    )
    raw["progress"].update({"file": f"progress/{sha}.json", "attempt": 1})
    raw_text = json.dumps(raw, indent=2) + "\n"
    raw_path = tmp_path / f"{sha}.json"
    raw_path.write_text(raw_text, encoding="utf-8")

    log_bytes = b"validate output\ncomplete\n"
    compressed = _canonical_gzip(log_bytes)
    log_name = f"{sha}.attempt-1.log.gz"
    (tmp_path / log_name).write_bytes(compressed)

    package.update(
        {
            "commit": sha,
            "tree": tree,
            "command": "make validate",
            "rc": rc,
            "mode": "scratch_clone",
            "environment": environment,
        }
    )
    package["raw_receipt"].update(
        {
            "file_name": f"{sha}.json",
            "sha256": _sha256(raw_text.encode()),
            "bytes": len(raw_text.encode()),
            "sanitized_copy": json.loads(json.dumps(raw)),
        }
    )
    package["progress"].update({"attempt": 1, "interrupted_attempts_before_this_one": 0})
    package["log"].update(
        {
            "attempt": 1,
            "uncompressed_file_name": f"{sha}.attempt-1.log",
            "portable_file_name": log_name,
            "compressed_sha256": _sha256(compressed),
            "compressed_bytes": len(compressed),
            "uncompressed_sha256": _sha256(log_bytes),
            "uncompressed_bytes": len(log_bytes),
            "uncompressed_lines": len(log_bytes.splitlines()),
            "complete_output": True,
        }
    )
    path = tmp_path / f"{sha}.portable.json"
    path.write_text(json.dumps(package, indent=2) + "\n", encoding="utf-8")
    return path


@needs_git_checkout
def test_committed_manifest_is_byte_current() -> None:
    assert (ROOT / vp.OUT_REL).read_text(encoding="utf-8") == vp.render_json(vp.build(ROOT))


def test_committed_receipt_inventory_is_exactly_the_pinned_set() -> None:
    assert MANIFEST["schema"] == vp.SCHEMA
    assert MANIFEST["receipt_count"] == len(MANIFEST["receipts"]) == len(EXPECTED_RECEIPTS)
    assert MANIFEST["portable_receipt_count"] == len(EXPECTED_PORTABLE_RECEIPTS)
    assert MANIFEST["legacy_limited_receipt_count"] == len(EXPECTED_LEGACY_RECEIPTS) == 4
    rows = {row["commit"]: row for row in MANIFEST["receipts"]}
    assert set(rows) == EXPECTED_RECEIPTS
    portable = {sha for sha, row in rows.items() if row["portable_package"] is not None}
    assert portable == EXPECTED_PORTABLE_RECEIPTS
    assert set(rows) - portable == EXPECTED_LEGACY_RECEIPTS


def test_committed_receipt_directory_is_exactly_the_pinned_file_set() -> None:
    receipts_dir = ROOT / "data" / "integration" / "validate_receipts"
    assert {path.name for path in receipts_dir.iterdir() if path.is_file()} == (
        EXPECTED_RECEIPT_DIR_FILES
    )


def test_committed_receipt_inventory_keeps_legacy_and_portable_red_receipts_distinct() -> None:
    rows = {row["commit"]: row for row in MANIFEST["receipts"]}
    for sha in EXPECTED_RED_PORTABLE_RECEIPTS:
        row = rows[sha]
        assert row["rc"] == 2
        assert row["receipt_format_revision"] == 2
        assert row["environment_capture_present"] is True
        assert row["compressed_complete_log_present"] is True
        assert row["artifact_integrity"] == "valid"
        assert row["evidence_class"] == "portable_committed_local_receipt_noncryptographic"
        assert any("noncryptographic" in item for item in row["limitations"])
    green = rows["1257559e6af5d17e06a54602ce47bcb8892dacba"]
    assert green["rc"] == 0
    assert green["receipt_format_revision"] == 2
    assert green["environment_capture_present"] is True
    assert green["compressed_complete_log_present"] is True
    assert green["artifact_integrity"] == "valid"
    assert green["evidence_class"] == "portable_committed_local_receipt_noncryptographic"
    assert any("noncryptographic" in item for item in green["limitations"])
    for sha in EXPECTED_LEGACY_RECEIPTS:
        row = rows[sha]
        assert row["evidence_class"] == "legacy_committed_receipt_limited"
        assert row["environment_capture_present"] is False
        assert row["compressed_complete_log_present"] is False
        assert any("never hosted or sterile" in item for item in row["limitations"])
    controls = MANIFEST["consumer_controls"]
    assert "fresh clone" in controls["fresh_clone_rule"]
    assert "does not mean sterile" in controls["scratch_sterile_rule"]
    assert "hosted CI matrix evidence" in controls["never_accepted_as"]


@needs_git_checkout
def test_verify_file_validates_artifact_integrity_without_turning_it_into_a_pass(
    tmp_path: Path,
) -> None:
    package = _write_synthetic_package(tmp_path, rc=2)
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is True
    assert verdict["artifact_integrity"] == "valid"
    assert verdict["validation_rc"] == 2
    assert verdict["evidence_class"] == vp.EVIDENCE_CLASS
    assert "never hosted, cryptographic or sterile" in verdict["consumption_boundary"]


@needs_git_checkout
def test_verify_file_refuses_overclaiming_sterile_or_hosted_evidence(tmp_path: Path) -> None:
    package = _write_synthetic_package(tmp_path)
    doc = json.loads(package.read_text(encoding="utf-8"))
    doc["sterile_environment"] = True
    package.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is False
    assert any("self-promotion" in problem for problem in verdict["problems"])

    doc["sterile_environment"] = False
    doc["environment"]["boundary"]["scratch_is_not_sterile"] = False
    package.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is False
    assert any("scratch/sterile" in problem for problem in verdict["problems"])


@needs_git_checkout
def test_verify_file_refuses_command_or_environment_substitution(tmp_path: Path) -> None:
    package = _write_synthetic_package(tmp_path)
    doc = json.loads(package.read_text(encoding="utf-8"))
    doc["command"] = "make lint"
    package.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is False
    assert any(
        "required validate command" in problem or "disagree on command" in problem
        for problem in verdict["problems"]
    )

    package = _write_synthetic_package(tmp_path)
    doc = json.loads(package.read_text(encoding="utf-8"))
    doc["environment"] = json.loads(json.dumps(doc["environment"]))
    doc["environment"]["environment_control"]["kind"] = "controlled_allowlist_not_sterile"
    doc["environment"]["captured_utc"] = "another-time"
    package.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is False
    assert any(
        "not the raw receipt's environment capture" in problem for problem in verdict["problems"]
    )


@needs_git_checkout
def test_verify_file_refuses_an_unbound_or_pathlike_compressed_log_name(tmp_path: Path) -> None:
    package = _write_synthetic_package(tmp_path)
    doc = json.loads(package.read_text(encoding="utf-8"))
    doc["log"]["portable_file_name"] = "../outside.log.gz"
    package.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is False
    assert any("safely bind the commit and attempt" in problem for problem in verdict["problems"])

    doc["log"]["portable_file_name"] = doc["commit"] + ".attempt-2.log.gz"
    package.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is False
    assert any("safely bind the commit and attempt" in problem for problem in verdict["problems"])


@needs_git_checkout
def test_verify_file_refuses_digest_or_git_binding_substitution(tmp_path: Path) -> None:
    package = _write_synthetic_package(tmp_path)
    doc = json.loads(package.read_text(encoding="utf-8"))
    doc["tree"] = "0" * 40
    package.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is False
    assert any(
        "git tree" in problem or "disagree on tree" in problem for problem in verdict["problems"]
    )

    package = _write_synthetic_package(tmp_path)
    doc = json.loads(package.read_text(encoding="utf-8"))
    doc["raw_receipt"]["sanitized_copy"]["rc"] = 99
    package.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is False
    assert any(
        "not exactly the machine-independent raw receipt" in problem
        for problem in verdict["problems"]
    )

    package = _write_synthetic_package(tmp_path)
    compressed_name = json.loads(package.read_text(encoding="utf-8"))["log"]["portable_file_name"]
    (tmp_path / compressed_name).write_bytes(gzip.compress(b"other\n", compresslevel=9, mtime=0))
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is False
    assert any("compressed-log digest" in problem for problem in verdict["problems"])


def _rewrite_receipt_pair(package: Path, mutate) -> None:
    """Apply the same well-formed-looking mutation to a raw receipt and its package."""
    doc = json.loads(package.read_text(encoding="utf-8"))
    sha = doc["commit"]
    raw_path = package.with_name(f"{sha}.json")
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    mutate(raw, doc)
    raw_text = json.dumps(raw, indent=2) + "\n"
    raw_path.write_text(raw_text, encoding="utf-8")
    doc["raw_receipt"]["sha256"] = _sha256(raw_text.encode())
    doc["raw_receipt"]["bytes"] = len(raw_text.encode())
    doc["raw_receipt"]["sanitized_copy"] = raw
    package.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


@needs_git_checkout
def test_verify_file_refuses_a_consistently_malformed_raw_receipt(tmp_path: Path) -> None:
    cases = [
        ("rc", "2", "exit code as an integer"),
        ("mode", "synthetic_mode", "outside the controlled receipt modes"),
        ("clean_before", False, "clean tree before validation"),
        ("clean_after", False, "clean tree after validation"),
    ]
    for key, value, expected in cases:
        case_dir = tmp_path / key
        case_dir.mkdir()
        package = _write_synthetic_package(case_dir, rc=2)

        def mutate(raw: dict, doc: dict, key=key, value=value) -> None:
            raw[key] = value
            if key in doc:
                doc[key] = value

        _rewrite_receipt_pair(package, mutate)
        verdict = vp.verify_package(package, repo=ROOT)
        assert verdict["valid"] is False, key
        assert any(expected in problem for problem in verdict["problems"]), (
            key,
            verdict["problems"],
        )


@needs_git_checkout
def test_verify_file_refuses_wrong_scalar_types_in_a_consistent_pair(tmp_path: Path) -> None:
    cases = [
        (("python",), 1, "python is not a string"),
        (("started_utc",), 1, "started_utc is not a UTC second timestamp"),
        (("tail",), "not-a-list", "tail is not a list of strings"),
        (("environment", "host", "system"), 1, "host.system is not a string"),
        (
            ("environment", "tools", "python", "executable_bytes"),
            "1",
            "executable_bytes is not an integer",
        ),
        (
            ("environment", "boundary", "source", "exact_git_tree"),
            1,
            "exact_git_tree is not a boolean",
        ),
    ]
    for index, (path, value, expected) in enumerate(cases):
        case_dir = tmp_path / str(index)
        case_dir.mkdir()
        package = _write_synthetic_package(case_dir, rc=2)

        def mutate(raw: dict, doc: dict, path=path, value=value) -> None:
            node = raw
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value

        _rewrite_receipt_pair(package, mutate)
        verdict = vp.verify_package(package, repo=ROOT)
        assert verdict["valid"] is False, path
        assert any(expected in problem for problem in verdict["problems"]), (
            path,
            verdict["problems"],
        )


@needs_git_checkout
def test_verify_file_refuses_boolean_attempts_in_a_consistent_pair(tmp_path: Path) -> None:
    package = _write_synthetic_package(tmp_path)

    def mutate(raw: dict, doc: dict) -> None:
        raw["progress"]["attempt"] = True
        doc["progress"]["attempt"] = True
        doc["log"]["attempt"] = True

    _rewrite_receipt_pair(package, mutate)
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is False
    assert any("progress attempt" in problem for problem in verdict["problems"])


@needs_git_checkout
def test_verify_file_refuses_a_wrong_compressed_byte_count(tmp_path: Path) -> None:
    package = _write_synthetic_package(tmp_path)
    doc = json.loads(package.read_text(encoding="utf-8"))
    doc["log"]["compressed_bytes"] += 1
    package.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    verdict = vp.verify_package(package, repo=ROOT)
    assert verdict["valid"] is False
    assert any("compressed-log byte count" in problem for problem in verdict["problems"])
