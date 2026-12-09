#!/usr/bin/env python3
"""Shape controls for revision-2 local validation receipts and portable companions.

This is deliberately structural validation, not validation greenness: exact key sets, scalar
types and bounded counts of the artifacts `scripts/integration_gate.py` writes. It performs no
validation, network access, model call or probe.
"""

from __future__ import annotations

import re
from typing import Any

RECEIPT_SCHEMA = "contabench.validate_receipt.v1"
PORTABLE_SCHEMA = "contabench.validate_receipt_portable.v1"
ENVIRONMENT_SCHEMA = "contabench.validate_receipt_environment.v1"
PROGRESS_SCHEMA = "contabench.validate_receipt_progress.v1"
EVIDENCE_CLASS = "local_noncryptographic_controlled_environment"
RECEIPT_FORMAT_REVISION = 2

SHA40_RE = re.compile(r"[0-9a-f]{40}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
UTC_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")

RAW_KEYS = {
    "schema",
    "what",
    "receipt_format_revision",
    "evidence_class",
    "hosted_evidence",
    "cryptographic_authenticity",
    "sterile_environment",
    "commit",
    "tree",
    "command",
    "rc",
    "mode",
    "clean_before",
    "clean_after",
    "python",
    "environment",
    "started_utc",
    "ended_utc",
    "tail",
    "progress",
}
PROGRESS_KEYS = {
    "file",
    "machine_local_path_recorded",
    "attempt",
    "schema",
    "interrupted_attempts_before_this_one",
}
PACKAGE_KEYS = {
    "schema",
    "what",
    "created_utc",
    "commit",
    "tree",
    "command",
    "rc",
    "mode",
    "writer",
    "raw_receipt",
    "log",
    "progress",
    "environment",
    "usage_controls",
    "noncryptographic",
    "hosted_evidence",
    "sterile_environment",
}
WRITER_KEYS = {"script", "script_sha256", "receipt_format_revision"}
RAW_RECEIPT_KEYS = {"file_name", "sha256", "bytes", "sanitized_copy", "redactions"}
LOG_KEYS = {
    "attempt",
    "uncompressed_file_name",
    "portable_file_name",
    "compression",
    "uncompressed_sha256",
    "uncompressed_bytes",
    "uncompressed_lines",
    "compressed_sha256",
    "compressed_bytes",
    "complete_output",
}
PACKAGE_PROGRESS_KEYS = {
    "schema",
    "file_sha256",
    "attempt",
    "interrupted_attempts_before_this_one",
    "machine_local_path_recorded",
}
USAGE_CONTROL_KEYS = {
    "evidence_class",
    "may_be_used_for",
    "may_not_be_used_for",
    "independent_verifier_required_checks",
}
ENVIRONMENT_KEYS = {
    "schema",
    "captured_utc",
    "host",
    "tools",
    "python_distributions",
    "environment_control",
    "boundary",
}
HOST_KEYS = {
    "system",
    "release",
    "machine",
    "python_implementation",
    "hostname_recorded",
    "username_recorded",
}
TOOL_KEYS = {
    "name",
    "version_output_first_line",
    "executable_location_class",
    "executable_path_recorded",
    "executable_sha256",
    "executable_bytes",
    "executable_digest_error",
}
DISTRIBUTION_KEYS = {"sha256", "distribution_count", "error"}
CONTROL_KEYS = {
    "kind",
    "passed_variable_names",
    "fixed_values",
    "values_recorded",
    "inherited_variable_count",
    "inherited_variables_passed_count",
    "dropped_variable_count",
    "sensitive_named_dropped_count",
    "agent_or_test_prefixed_dropped_count",
    "dropped_variable_names_recorded",
    "meaning",
}
BOUNDARY_KEYS = {
    "source",
    "toolchain",
    "scratch_is_not_sterile",
    "sterile_environment",
    "not_sterile_because",
}
SOURCE_KEYS = {"class", "exact_git_tree", "working_tree_might_contain_ignored_files"}
TOOLCHAIN_KEYS = {"class", "fresh_environment_constructed", "integrator_tool_environment_used"}
TOOL_LOCATION_CLASSES = {
    "recorder_tree_virtualenv",
    "recorder_checkout",
    "system_tool",
    "outside_recorder_checkout",
    "unresolved",
}


def _is_int(value: Any) -> bool:
    return type(value) is int


def _is_bool(value: Any) -> bool:
    return type(value) is bool


def _keys(obj: Any, expected: set[str], label: str, problems: list[str]) -> bool:
    if not isinstance(obj, dict):
        problems.append(f"{label} is not an object")
        return False
    actual = set(obj)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        detail = []
        if missing:
            detail.append("missing " + ",".join(missing))
        if extra:
            detail.append("extra " + ",".join(extra))
        problems.append(f"{label} does not have the exact schema keys ({'; '.join(detail)})")
        return False
    return True


def _str_field(obj: dict, key: str, label: str, problems: list[str]) -> None:
    if not isinstance(obj.get(key), str):
        problems.append(f"{label}.{key} is not a string")


def _bool_field(obj: dict, key: str, label: str, problems: list[str]) -> None:
    if not _is_bool(obj.get(key)):
        problems.append(f"{label}.{key} is not a boolean")


def _int_field(
    obj: dict, key: str, label: str, problems: list[str], *, minimum: int | None = None
) -> None:
    if not _is_int(obj.get(key)):
        problems.append(f"{label}.{key} is not an integer")
    elif minimum is not None and obj[key] < minimum:
        problems.append(f"{label}.{key} is below {minimum}")


def _str_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def environment_shape_problems(
    environment: Any, mode: Any = None, *, label: str = "environment"
) -> list[str]:
    """Structural problems of the fixed revision-2 environment capture."""
    problems: list[str] = []
    if not _keys(environment, ENVIRONMENT_KEYS, label, problems):
        return problems
    env = environment
    if env.get("schema") != ENVIRONMENT_SCHEMA:
        problems.append(f"{label}.schema is not the environment schema")
    if (
        not isinstance(env.get("captured_utc"), str)
        or UTC_RE.fullmatch(env.get("captured_utc", "")) is None
    ):
        problems.append(f"{label}.captured_utc is not a UTC second timestamp")

    host = env.get("host")
    if _keys(host, HOST_KEYS, f"{label}.host", problems):
        for key in ("system", "release", "machine", "python_implementation"):
            _str_field(host, key, f"{label}.host", problems)
        for key in ("hostname_recorded", "username_recorded"):
            _bool_field(host, key, f"{label}.host", problems)

    tools = env.get("tools")
    if not isinstance(tools, dict) or set(tools) != {"python", "pytest", "ruff"}:
        problems.append(f"{label}.tools does not name exactly python, pytest and ruff")
    else:
        for tool_name, tool in tools.items():
            tool_label = f"{label}.tools.{tool_name}"
            if not _keys(tool, TOOL_KEYS, tool_label, problems):
                continue
            for key in ("name", "version_output_first_line", "executable_location_class"):
                _str_field(tool, key, tool_label, problems)
            if tool.get("name") != tool_name:
                problems.append(f"{tool_label}.name does not name its tool key")
            if tool.get("executable_location_class") not in TOOL_LOCATION_CLASSES:
                problems.append(
                    f"{tool_label}.executable_location_class is outside the controlled classes"
                )
            _bool_field(tool, "executable_path_recorded", tool_label, problems)
            error = tool.get("executable_digest_error")
            if error is None:
                if (
                    not isinstance(tool.get("executable_sha256"), str)
                    or SHA256_RE.fullmatch(tool.get("executable_sha256", "")) is None
                ):
                    problems.append(f"{tool_label}.executable_sha256 is not a sha256 hex digest")
                _int_field(tool, "executable_bytes", tool_label, problems, minimum=0)
            else:
                if not isinstance(error, str):
                    problems.append(
                        f"{tool_label}.executable_digest_error is neither null nor a string"
                    )
                if (
                    tool.get("executable_sha256") is not None
                    or tool.get("executable_bytes") is not None
                ):
                    problems.append(f"{tool_label} mixes a digest error with digest bytes")

    distributions = env.get("python_distributions")
    if _keys(distributions, DISTRIBUTION_KEYS, f"{label}.python_distributions", problems):
        error = distributions.get("error")
        if error is None:
            if (
                not isinstance(distributions.get("sha256"), str)
                or SHA256_RE.fullmatch(distributions.get("sha256", "")) is None
            ):
                problems.append(f"{label}.python_distributions.sha256 is not a sha256 hex digest")
            _int_field(
                distributions,
                "distribution_count",
                f"{label}.python_distributions",
                problems,
                minimum=0,
            )
        else:
            if not isinstance(error, str):
                problems.append(f"{label}.python_distributions.error is neither null nor a string")
            if (
                distributions.get("sha256") is not None
                or distributions.get("distribution_count") is not None
            ):
                problems.append(
                    f"{label}.python_distributions mixes an error with fingerprint values"
                )

    control = env.get("environment_control")
    if _keys(control, CONTROL_KEYS, f"{label}.environment_control", problems):
        for key in ("kind", "meaning"):
            _str_field(control, key, f"{label}.environment_control", problems)
        if not _str_list(control.get("passed_variable_names")):
            problems.append(
                f"{label}.environment_control.passed_variable_names is not a list of strings"
            )
        fixed = control.get("fixed_values")
        if not isinstance(fixed, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in fixed.items()
        ):
            problems.append(
                f"{label}.environment_control.fixed_values is not a string/string object"
            )
        for key in ("values_recorded", "dropped_variable_names_recorded"):
            _bool_field(control, key, f"{label}.environment_control", problems)
        for key in (
            "inherited_variable_count",
            "inherited_variables_passed_count",
            "dropped_variable_count",
            "sensitive_named_dropped_count",
            "agent_or_test_prefixed_dropped_count",
        ):
            _int_field(control, key, f"{label}.environment_control", problems, minimum=0)

    boundary = env.get("boundary")
    if _keys(boundary, BOUNDARY_KEYS, f"{label}.boundary", problems):
        source = boundary.get("source")
        if _keys(source, SOURCE_KEYS, f"{label}.boundary.source", problems):
            _str_field(source, "class", f"{label}.boundary.source", problems)
            for key in ("exact_git_tree", "working_tree_might_contain_ignored_files"):
                _bool_field(source, key, f"{label}.boundary.source", problems)
            if mode == "scratch_clone":
                if (
                    source.get("class") != "scratch_clone_exact_git_tree"
                    or source.get("working_tree_might_contain_ignored_files") is not False
                ):
                    problems.append(
                        f"{label}.boundary.source is not the scratch-clone source shape"
                    )
            elif mode == "in_place":
                if (
                    source.get("class") != "in_place_clean_worktree"
                    or source.get("working_tree_might_contain_ignored_files") is not True
                ):
                    problems.append(f"{label}.boundary.source is not the in-place source shape")
        toolchain = boundary.get("toolchain")
        if _keys(toolchain, TOOLCHAIN_KEYS, f"{label}.boundary.toolchain", problems):
            _str_field(toolchain, "class", f"{label}.boundary.toolchain", problems)
            for key in ("fresh_environment_constructed", "integrator_tool_environment_used"):
                _bool_field(toolchain, key, f"{label}.boundary.toolchain", problems)
            expected = (
                "recorder_tools_injected_into_scratch_clone"
                if mode == "scratch_clone"
                else "recorder_or_tree_tools_in_place"
            )
            if mode in {"scratch_clone", "in_place"} and toolchain.get("class") != expected:
                problems.append(
                    f"{label}.boundary.toolchain is not the controlled toolchain class of the receipt mode"
                )
        for key in ("scratch_is_not_sterile", "sterile_environment"):
            _bool_field(boundary, key, f"{label}.boundary", problems)
        if not _str_list(boundary.get("not_sterile_because")) or not boundary.get(
            "not_sterile_because"
        ):
            problems.append(
                f"{label}.boundary.not_sterile_because is not a non-empty list of strings"
            )
    return problems


def revision2_raw_shape_problems(raw: Any) -> list[str]:
    """Structural problems of one revision-2 raw validate receipt."""
    problems: list[str] = []
    if not _keys(raw, RAW_KEYS, "raw receipt", problems):
        return problems
    if raw.get("schema") != RECEIPT_SCHEMA:
        problems.append("raw receipt.schema is not the validate-receipt schema")
    if raw.get("receipt_format_revision") != RECEIPT_FORMAT_REVISION:
        problems.append("raw receipt.receipt_format_revision is not revision 2")
    if raw.get("evidence_class") != EVIDENCE_CLASS:
        problems.append("raw receipt.evidence_class is not the controlled local evidence class")
    for key in (
        "hosted_evidence",
        "cryptographic_authenticity",
        "sterile_environment",
        "clean_before",
        "clean_after",
    ):
        _bool_field(raw, key, "raw receipt", problems)
    for key in ("what", "command", "python"):
        _str_field(raw, key, "raw receipt", problems)
    for key in ("commit", "tree"):
        if not isinstance(raw.get(key), str) or SHA40_RE.fullmatch(raw.get(key, "")) is None:
            problems.append(f"raw receipt.{key} is not a lowercase 40-hex git object id")
    _int_field(raw, "rc", "raw receipt", problems)
    if raw.get("mode") not in {"scratch_clone", "in_place"}:
        problems.append("raw receipt.mode is outside the controlled receipt modes")
    for key in ("started_utc", "ended_utc"):
        if not isinstance(raw.get(key), str) or UTC_RE.fullmatch(raw.get(key, "")) is None:
            problems.append(f"raw receipt.{key} is not a UTC second timestamp")
    if not _str_list(raw.get("tail")):
        problems.append("raw receipt.tail is not a list of strings")
    progress = raw.get("progress")
    if _keys(progress, PROGRESS_KEYS, "raw receipt.progress", problems):
        if progress.get("schema") != PROGRESS_SCHEMA:
            problems.append("raw receipt.progress.schema is not the progress schema")
        _bool_field(progress, "machine_local_path_recorded", "raw receipt.progress", problems)
        _int_field(progress, "attempt", "raw receipt.progress", problems, minimum=1)
        _int_field(
            progress,
            "interrupted_attempts_before_this_one",
            "raw receipt.progress",
            problems,
            minimum=0,
        )
        if progress.get("file") != f"progress/{raw.get('commit')}.json":
            problems.append(
                "raw receipt.progress.file is not the portable receipt-directory-relative binding"
            )
    problems.extend(environment_shape_problems(raw.get("environment"), raw.get("mode")))
    return problems


def portable_package_shape_problems(package: Any) -> list[str]:
    """Structural problems of one portable validate-receipt companion."""
    problems: list[str] = []
    if not _keys(package, PACKAGE_KEYS, "portable package", problems):
        return problems
    if package.get("schema") != PORTABLE_SCHEMA:
        problems.append("portable package.schema is not the portable companion schema")
    for key in ("what", "command"):
        _str_field(package, key, "portable package", problems)
    if (
        not isinstance(package.get("created_utc"), str)
        or UTC_RE.fullmatch(package.get("created_utc", "")) is None
    ):
        problems.append("portable package.created_utc is not a UTC second timestamp")
    for key in ("commit", "tree"):
        if (
            not isinstance(package.get(key), str)
            or SHA40_RE.fullmatch(package.get(key, "")) is None
        ):
            problems.append(f"portable package.{key} is not a lowercase 40-hex git object id")
    _int_field(package, "rc", "portable package", problems)
    if package.get("mode") not in {"scratch_clone", "in_place"}:
        problems.append("portable package.mode is outside the controlled receipt modes")
    for key in ("noncryptographic", "hosted_evidence", "sterile_environment"):
        _bool_field(package, key, "portable package", problems)

    writer = package.get("writer")
    if _keys(writer, WRITER_KEYS, "portable package.writer", problems):
        _str_field(writer, "script", "portable package.writer", problems)
        if (
            not isinstance(writer.get("script_sha256"), str)
            or SHA256_RE.fullmatch(writer.get("script_sha256", "")) is None
        ):
            problems.append("portable package.writer.script_sha256 is not a sha256 hex digest")
        if writer.get("receipt_format_revision") != RECEIPT_FORMAT_REVISION:
            problems.append("portable package.writer.receipt_format_revision is not revision 2")

    raw_receipt = package.get("raw_receipt")
    if _keys(raw_receipt, RAW_RECEIPT_KEYS, "portable package.raw_receipt", problems):
        if raw_receipt.get("file_name") != f"{package.get('commit')}.json":
            problems.append(
                "portable package.raw_receipt.file_name does not bind the package commit"
            )
        if (
            not isinstance(raw_receipt.get("sha256"), str)
            or SHA256_RE.fullmatch(raw_receipt.get("sha256", "")) is None
        ):
            problems.append("portable package.raw_receipt.sha256 is not a sha256 hex digest")
        _int_field(raw_receipt, "bytes", "portable package.raw_receipt", problems, minimum=1)
        if not isinstance(raw_receipt.get("sanitized_copy"), dict):
            problems.append("portable package.raw_receipt.sanitized_copy is not an object")
        if not _str_list(raw_receipt.get("redactions")):
            problems.append("portable package.raw_receipt.redactions is not a list of strings")

    log = package.get("log")
    if _keys(log, LOG_KEYS, "portable package.log", problems):
        _int_field(log, "attempt", "portable package.log", problems, minimum=1)
        for key in ("uncompressed_file_name", "portable_file_name", "compression"):
            _str_field(log, key, "portable package.log", problems)
        for key in ("uncompressed_sha256", "compressed_sha256"):
            if not isinstance(log.get(key), str) or SHA256_RE.fullmatch(log.get(key, "")) is None:
                problems.append(f"portable package.log.{key} is not a sha256 hex digest")
        for key in ("uncompressed_bytes", "compressed_bytes"):
            _int_field(log, key, "portable package.log", problems, minimum=0)
        _int_field(log, "uncompressed_lines", "portable package.log", problems, minimum=0)
        _bool_field(log, "complete_output", "portable package.log", problems)

    progress = package.get("progress")
    if _keys(progress, PACKAGE_PROGRESS_KEYS, "portable package.progress", problems):
        if progress.get("schema") != PROGRESS_SCHEMA:
            problems.append("portable package.progress.schema is not the progress schema")
        if (
            not isinstance(progress.get("file_sha256"), str)
            or SHA256_RE.fullmatch(progress.get("file_sha256", "")) is None
        ):
            problems.append("portable package.progress.file_sha256 is not a sha256 hex digest")
        _int_field(progress, "attempt", "portable package.progress", problems, minimum=1)
        _int_field(
            progress,
            "interrupted_attempts_before_this_one",
            "portable package.progress",
            problems,
            minimum=0,
        )
        _bool_field(progress, "machine_local_path_recorded", "portable package.progress", problems)

    controls = package.get("usage_controls")
    if _keys(controls, USAGE_CONTROL_KEYS, "portable package.usage_controls", problems):
        if controls.get("evidence_class") != EVIDENCE_CLASS:
            problems.append(
                "portable package.usage_controls.evidence_class is not the controlled local evidence class"
            )
        for key in (
            "may_be_used_for",
            "may_not_be_used_for",
            "independent_verifier_required_checks",
        ):
            if not _str_list(controls.get(key)):
                problems.append(f"portable package.usage_controls.{key} is not a list of strings")
    problems.extend(
        environment_shape_problems(
            package.get("environment"), package.get("mode"), label="portable package.environment"
        )
    )
    return problems
