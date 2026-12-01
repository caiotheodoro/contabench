"""Provenance of one model call, stored in the raw answer row it produced.

The scorer needs only `raw_text` and the item. An auditor of a rescoring needs more: which model
the provider says answered, the provider's id for that response, when it was asked and received,
with what request parameters, and a hash tying the stored text to the response. Values the
provider did not return are stored as null; nothing is inferred or filled in.

These models live outside `contabench.schema` on purpose: that file is part of the engine
fingerprint behind the live RFB receipt, and a model-call record is not engine code
(`DECISIONS.md` D028).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, ValidationError

from contabench.schema import ModelPrediction

PROVENANCE_SCHEMA_VERSION = 1

# Fields the provider must have returned for a row to count as auditable (gate 5a).
REQUIRED_PROVIDER_FIELDS: tuple[str, ...] = ("provider_model", "response_id")


class CallProvenance(BaseModel):
    """What was sent, what came back and when, for the one response behind a raw row."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = PROVENANCE_SCHEMA_VERSION
    # Returned by the provider. Null when the response did not carry the field.
    provider_model: str | None
    response_id: str | None
    provider_created_unix: int | None
    system_fingerprint: str | None
    finish_reason: str | None
    # Sent by this harness.
    requested_model: str
    endpoint: str
    request_seed: int
    temperature: float
    max_tokens: int
    # Client clock, UTC, ISO-8601 with a `Z`. For the attempt that returned the response.
    request_started_utc: str
    response_received_utc: str
    attempts: int
    # SHA-256 of the response body bytes as received, and of the answer text taken from it.
    response_body_sha256: str
    raw_text_sha256: str


class RawModelRow(ModelPrediction):
    """One line of an answer file: the scored prediction plus the provenance of its call.

    `provenance` is null for rows written before D028 and for rows produced by an injected
    completion function (tests, offline replays): no provider was called, so there is none.
    """

    provenance: CallProvenance | None = None


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def endpoint_of(base_url: str) -> str:
    """Scheme, host and path of the API base URL. Credentials, query and fragment are dropped."""
    parts = urlsplit(base_url)
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path.rstrip("/"), "", ""))


def _str_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _int_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def build_provenance(
    *,
    body: dict[str, Any],
    body_bytes: bytes,
    raw_text: str,
    requested_model: str,
    base_url: str,
    request_seed: int,
    temperature: float,
    max_tokens: int,
    request_started_utc: str,
    response_received_utc: str,
    attempts: int,
) -> CallProvenance:
    """Read the provider's own fields from a chat-completion body. No coercion, no defaults."""
    choices = body.get("choices")
    choice = choices[0] if isinstance(choices, list) and choices else {}
    return CallProvenance(
        provider_model=_str_or_none(body.get("model")),
        response_id=_str_or_none(body.get("id")),
        provider_created_unix=_int_or_none(body.get("created")),
        system_fingerprint=_str_or_none(body.get("system_fingerprint")),
        finish_reason=_str_or_none(choice.get("finish_reason"))
        if isinstance(choice, dict)
        else None,
        requested_model=requested_model,
        endpoint=endpoint_of(base_url),
        request_seed=request_seed,
        temperature=temperature,
        max_tokens=max_tokens,
        request_started_utc=request_started_utc,
        response_received_utc=response_received_utc,
        attempts=attempts,
        response_body_sha256=hashlib.sha256(body_bytes).hexdigest(),
        raw_text_sha256=text_sha256(raw_text),
    )


# --------------------------------------------------------------------------------------------
# Audit of committed answer files
# --------------------------------------------------------------------------------------------


def _parse_utc(stamp: str) -> datetime | None:
    if not stamp.endswith("Z"):
        return None
    try:
        return datetime.fromisoformat(stamp[:-1] + "+00:00")
    except ValueError:
        return None


def provenance_defects(row: dict[str, Any], model_key: str = "model_id") -> list[str]:
    """Defect codes for one raw row that carries a provenance block. Empty list = auditable."""
    try:
        prov = CallProvenance.model_validate(row["provenance"])
    except ValidationError:
        return ["provenance_malformed"]
    out: list[str] = []
    if prov.schema_version != PROVENANCE_SCHEMA_VERSION:
        out.append("schema_version_unknown")
    for name in REQUIRED_PROVIDER_FIELDS:
        if getattr(prov, name) is None:
            out.append(f"{name}_missing")
    if prov.raw_text_sha256 != text_sha256(str(row.get("raw_text", ""))):
        out.append("raw_text_hash_mismatch")
    if model_key in row and prov.requested_model != row[model_key]:
        out.append("requested_model_mismatch")
    if "seed" in row and prov.request_seed != row["seed"]:
        out.append("request_seed_mismatch")
    started = _parse_utc(prov.request_started_utc)
    received = _parse_utc(prov.response_received_utc)
    if started is None or received is None:
        out.append("timestamp_malformed")
    elif received < started:
        out.append("timestamp_order")
    return out


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]


def audit_answer_file(path: Path, key_field: str, usage_path: Path | None = None) -> dict[str, Any]:
    """Provenance status of every row in one answer file.

    The file is append-only: when a prompt changes, the item is asked again and both rows stay.
    Every row is audited, current or superseded. With a usage sidecar, each row that has a
    response id must match exactly one sidecar row with the same item, prompt hash and id.
    """
    rows = _read_jsonl(path)
    with_prov = [r for r in rows if r.get("provenance") is not None]
    defects: dict[str, int] = {}
    n_defective = 0
    for row in with_prov:
        codes = provenance_defects(row)
        n_defective += bool(codes)
        for code in codes:
            defects[code] = defects.get(code, 0) + 1

    ids = [r["provenance"].get("response_id") for r in with_prov]
    ids = [i for i in ids if isinstance(i, str)]
    n_duplicate_ids = len(ids) - len(set(ids))
    if n_duplicate_ids:
        defects["response_id_duplicated"] = n_duplicate_ids

    if usage_path is not None and usage_path.exists():
        usage: dict[tuple[Any, Any, Any], int] = {}
        for u in _read_jsonl(usage_path):
            rid = (u.get("provenance") or {}).get("response_id")
            triple = (u.get(key_field), u.get("prompt_sha256"), rid)
            usage[triple] = usage.get(triple, 0) + 1
        unmatched = sum(
            1
            for r in with_prov
            if isinstance(r["provenance"].get("response_id"), str)
            and usage.get(
                (r.get(key_field), r.get("prompt_sha256"), r["provenance"]["response_id"])
            )
            != 1
        )
        if unmatched:
            defects["usage_row_unmatched"] = unmatched

    def _sorted_set(values: Iterable[Any]) -> list[str]:
        return sorted({v for v in values if isinstance(v, str)})

    stamps = _sorted_set(r["provenance"].get("response_received_utc") for r in with_prov)
    return {
        "n_rows": len(rows),
        "n_items": len({r.get(key_field) for r in rows}),
        "n_rows_with_provenance": len(with_prov),
        "n_rows_without_provenance": len(rows) - len(with_prov),
        "n_rows_with_defects": n_defective,
        "defects": dict(sorted(defects.items())),
        "provider_models": _sorted_set(r["provenance"].get("provider_model") for r in with_prov),
        "first_response_received_utc": stamps[0] if stamps else None,
        "last_response_received_utc": stamps[-1] if stamps else None,
    }


# (directory under results/, field that identifies the item in a row)
ANSWER_DIRS: tuple[tuple[str, str], ...] = (("llm_runs", "task_id"), ("t1_real", "sha256"))


def audit_results(results_dir: Path, only: str = "") -> dict[str, Any]:
    """Audit every answer file under `results/`. Deterministic: sorted paths, no clock.

    `only` keeps the files whose reported path contains that text. An audit that matches no
    file does not pass: an empty selection is not evidence.
    """
    files: dict[str, Any] = {}
    for sub, key_field in ANSWER_DIRS:
        for path in sorted((results_dir / sub).glob("*.jsonl")):
            if path.name.endswith(".usage.jsonl"):
                continue
            name = f"{results_dir.name}/{sub}/{path.name}"
            if only in name:
                files[name] = audit_answer_file(path, key_field, path.with_suffix(".usage.jsonl"))
    totals = {
        key: sum(f[key] for f in files.values())
        for key in (
            "n_rows",
            "n_rows_with_provenance",
            "n_rows_without_provenance",
            "n_rows_with_defects",
        )
    }
    n_structural = sum(1 for f in files.values() if f["defects"])
    return {
        "provenance_schema_version": PROVENANCE_SCHEMA_VERSION,
        "required_provider_fields": list(REQUIRED_PROVIDER_FIELDS),
        "only": only,
        "n_files": len(files),
        **totals,
        "n_files_with_defects": n_structural,
        # Default gate: no row that claims provenance may be defective. Rows without provenance
        # predate D028 and are counted, not excused: the strict gate fails on them.
        "passed": bool(files) and n_structural == 0,
        "passed_strict": bool(files)
        and n_structural == 0
        and totals["n_rows_without_provenance"] == 0,
        "files": files,
    }
