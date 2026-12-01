"""Raw model rows carry the provider model string, response id and timestamps (D028).

No test here reaches a model: the HTTP layer is replaced by a canned response.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from contabench.eval import t1_real
from contabench.generators.suite import generate_full_split
from contabench.harness import api_runner
from contabench.harness.provenance import (
    CallProvenance,
    RawModelRow,
    audit_answer_file,
    audit_results,
    endpoint_of,
    provenance_defects,
    text_sha256,
)
from contabench.schema import ModelPrediction

ROOT = Path(__file__).resolve().parents[1]
FAKE_KEY = "not-a-real-key"
ANSWER = json.dumps(
    {"primary_tax_brl": "10.00", "cited_rule_ids": [], "confidence": 0.5, "abstain": False}
)


class _Resp:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def __enter__(self) -> _Resp:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self) -> bytes:
        return self._payload


def _body(n: int, **override: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": f"chatcmpl-test-{n:04d}",
        "object": "chat.completion",
        "created": 1_800_000_000 + n,
        "model": "vendor/model-2026-01-01",
        "system_fingerprint": "fp_test",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"content": ANSWER}}],
        "usage": {"prompt_tokens": 7, "completion_tokens": 9},
    }
    body.update(override)
    return {k: v for k, v in body.items() if v is not ...}


@pytest.fixture
def canned(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Replace `urlopen` in the runner; each call returns the next canned body."""
    state: dict[str, Any] = {"n": 0, "override": {}, "requests": [], "bodies": []}

    def fake_urlopen(req: Any, timeout: float = 0) -> _Resp:
        state["n"] += 1
        state["requests"].append(req)
        raw = json.dumps(_body(state["n"], **state["override"])).encode("utf-8")
        state["bodies"].append(raw)
        return _Resp(raw)

    monkeypatch.setattr(api_runner, "urlopen", fake_urlopen)
    return state


def _call(**kwargs: Any) -> tuple[str, dict[str, Any]]:
    return api_runner._call_openai_compat(
        base_url="https://user:secret@gateway.invalid/v1/?token=abc",
        api_key=FAKE_KEY,
        model_id="alias/model-latest",
        user_prompt="p",
        seed=3,
        temperature=0.0,
        max_tokens=64,
        **kwargs,
    )


def test_call_records_what_the_provider_returned(canned: dict[str, Any]) -> None:
    text, meta = _call()
    prov = CallProvenance.model_validate(meta["provenance"])
    assert text == ANSWER
    # The provider's string, not the alias that was requested.
    assert prov.provider_model == "vendor/model-2026-01-01"
    assert prov.requested_model == "alias/model-latest"
    assert prov.response_id == "chatcmpl-test-0001"
    assert prov.provider_created_unix == 1_800_000_001
    assert prov.system_fingerprint == "fp_test"
    assert prov.finish_reason == "stop"
    assert (prov.request_seed, prov.temperature, prov.max_tokens, prov.attempts) == (3, 0.0, 64, 1)
    assert prov.response_body_sha256 == hashlib.sha256(canned["bodies"][0]).hexdigest()
    assert prov.raw_text_sha256 == text_sha256(ANSWER)
    assert prov.request_started_utc.endswith("Z") and prov.response_received_utc.endswith("Z")
    assert prov.request_started_utc <= prov.response_received_utc
    # The pre-existing flat keys the summaries read are still there.
    assert meta["finish_reason"] == "stop" and meta["attempts"] == 1


def test_no_credential_reaches_the_row(canned: dict[str, Any]) -> None:
    _, meta = _call()
    dumped = json.dumps(meta)
    assert meta["provenance"]["endpoint"] == "https://gateway.invalid/v1"
    for secret in (FAKE_KEY, "secret", "token=abc", "Bearer"):
        assert secret not in dumped
    assert endpoint_of("http://127.0.0.1:8080/v1/") == "http://127.0.0.1:8080/v1"


@pytest.mark.parametrize(
    ("override", "field"),
    [
        ({"id": ...}, "response_id"),
        ({"id": 12345}, "response_id"),
        ({"id": ""}, "response_id"),
        ({"model": ...}, "provider_model"),
        ({"model": None}, "provider_model"),
        ({"created": "1800000000"}, "provider_created_unix"),
        ({"created": True}, "provider_created_unix"),
        ({"system_fingerprint": ...}, "system_fingerprint"),
    ],
)
def test_a_field_the_provider_omits_is_null_never_filled_in(
    canned: dict[str, Any], override: dict[str, Any], field: str
) -> None:
    canned["override"] = override
    _, meta = _call()
    assert meta["provenance"][field] is None
    # In particular the requested alias is not copied into the provider's slot.
    assert meta["provenance"]["requested_model"] == "alias/model-latest"


def _items(n: int = 3) -> list[Any]:
    items, _ = generate_full_split("dev", seed=42, n_per_family=5)
    return [it for it in items if it.family == "T4_iss_lc116"][:n]


def _run(items: list[Any], cache: Path, **kwargs: Any) -> list[ModelPrediction]:
    return api_runner.run_api_arm(
        items,
        "arm0_parametric",
        "alias/model-latest",
        cache,
        seed=3,
        base_url="https://gateway.invalid/v1",
        api_key=FAKE_KEY,
        **kwargs,
    )


def _rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]


def test_answer_rows_and_usage_sidecar_carry_the_same_provenance(
    canned: dict[str, Any], tmp_path: Path
) -> None:
    items = _items()
    cache = tmp_path / "run.jsonl"
    preds = _run(items, cache)
    rows, usage = _rows(cache), _rows(cache.with_suffix(".usage.jsonl"))
    assert len(rows) == len(usage) == len(items) == canned["n"]
    for row, use, pred in zip(rows, usage, preds, strict=True):
        assert row["provenance"] == use["provenance"]
        assert row["provenance"]["provider_model"] == "vendor/model-2026-01-01"
        assert row["provenance"]["raw_text_sha256"] == text_sha256(row["raw_text"])
        assert row["model_id"] == row["provenance"]["requested_model"]
        assert isinstance(pred, RawModelRow) and pred.provenance is not None
        assert provenance_defects(row) == []
    assert len({r["provenance"]["response_id"] for r in rows}) == len(items)

    report = audit_answer_file(cache, "task_id", cache.with_suffix(".usage.jsonl"))
    assert report["defects"] == {} and report["n_rows_without_provenance"] == 0
    assert report["provider_models"] == ["vendor/model-2026-01-01"]

    # A resumed run reuses the rows, keeps their provenance and calls nothing.
    again = _run(items, cache)
    assert canned["n"] == len(items)
    assert [p.model_dump() for p in again] == [p.model_dump() for p in preds]
    assert _rows(cache) == rows


def test_provenance_does_not_change_what_is_scored(canned: dict[str, Any], tmp_path: Path) -> None:
    """The scored fields of a row equal the strict parse of its raw text: rescoring needs no more."""
    items = _items()
    cache = tmp_path / "run.jsonl"
    _run(items, cache)
    for row in _rows(cache):
        reparsed = api_runner.parse_strict_json_prediction(
            row["raw_text"], row["task_id"], row["arm"], row["model_id"], row["seed"]
        )
        reparsed.prompt_sha256 = row["prompt_sha256"]
        stored = ModelPrediction.model_validate({k: v for k, v in row.items() if k != "provenance"})
        assert stored == reparsed


def test_injected_completion_has_no_provenance_and_strict_audit_says_so(tmp_path: Path) -> None:
    items = _items(2)
    cache = tmp_path / "llm_runs" / "mock.jsonl"
    preds = api_runner.run_api_arm(
        items, "arm0_parametric", "mock-model", cache, completion_fn=lambda _p: ANSWER
    )
    assert all(isinstance(p, RawModelRow) and p.provenance is None for p in preds)
    assert all(row["provenance"] is None for row in _rows(cache))
    report = audit_results(tmp_path)
    assert report["passed"] is True and report["passed_strict"] is False
    assert report["n_rows_without_provenance"] == 2


def test_audit_catches_tampering_missing_ids_and_duplicates(
    canned: dict[str, Any], tmp_path: Path
) -> None:
    items = _items()
    cache = tmp_path / "llm_runs" / "run.jsonl"
    _run(items, cache)
    usage_path = cache.with_suffix(".usage.jsonl")
    assert audit_results(tmp_path)["passed_strict"] is True
    clean = _rows(cache)

    def audit(rows: list[dict[str, Any]]) -> dict[str, int]:
        cache.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        report = audit_results(tmp_path)
        defects = report["files"][f"{tmp_path.name}/llm_runs/run.jsonl"]["defects"]
        assert report["passed"] is (not defects)
        return defects

    def edited(index: int, **prov: Any) -> list[dict[str, Any]]:
        rows = json.loads(json.dumps(clean))
        rows[index]["provenance"].update(prov)
        return rows

    rows = json.loads(json.dumps(clean))
    rows[0]["raw_text"] = rows[0]["raw_text"].replace("10.00", "99.00")
    assert audit(rows) == {"raw_text_hash_mismatch": 1}
    assert audit(edited(1, response_id=None)) == {"response_id_missing": 1}
    assert audit(edited(1, provider_model=None)) == {"provider_model_missing": 1}
    assert audit(edited(1, requested_model="other/model")) == {"requested_model_mismatch": 1}
    assert audit(edited(1, request_seed=4)) == {"request_seed_mismatch": 1}
    assert audit(edited(1, response_received_utc="2020-01-01T00:00:00.000Z")) == {
        "timestamp_order": 1
    }
    assert audit(edited(1, request_started_utc="yesterday")) == {"timestamp_malformed": 1}
    assert audit(edited(1, unexpected="x")) == {"provenance_malformed": 1}
    # The same response id on two rows: one duplicate, and the copy has no usage row of its own.
    assert audit(edited(2, response_id=clean[1]["provenance"]["response_id"])) == {
        "response_id_duplicated": 1,
        "usage_row_unmatched": 1,
    }
    # A response id the usage sidecar never logged.
    assert audit(edited(2, response_id="chatcmpl-unknown")) == {"usage_row_unmatched": 1}
    usage_path.unlink()
    assert audit(clean) == {}


def test_empty_selection_does_not_pass(tmp_path: Path) -> None:
    report = audit_results(tmp_path, only="test_frozen")
    assert report["n_files"] == 0
    assert report["passed"] is False and report["passed_strict"] is False


def test_t1_real_rows_carry_provenance(tmp_path: Path) -> None:
    item = {"sha256": "a" * 64, "ruling_id": "r1", "ementa": "parafuso de aço"}
    prov = {"response_id": "chatcmpl-x", "provider_model": "vendor/model"}

    def complete(_system: str, _user: str) -> tuple[str, dict[str, Any]]:
        return '{"ncm_8": "73181500"}', {"finish_reason": "stop", "provenance": prov}

    cache = tmp_path / "t1.jsonl"
    answers = t1_real.run([item], cache, complete)
    assert answers[0]["provenance"] == prov
    assert _rows(cache)[0]["provenance"] == prov

    other = tmp_path / "t1_none.jsonl"
    assert t1_real.run([item], other, lambda _s, _u: ("{}", {}))[0]["provenance"] is None


def test_committed_rows_still_load_and_the_audit_manifest_is_current() -> None:
    """Pilot rows predate D028: they load with `provenance=None` and are counted as such.

    Their summaries are withdrawn and the rows sit outside results/ (DECISIONS.md D043)."""
    paths = [
        p
        for folder in ("results/llm_runs", "data/withdrawn/pilot_d043/llm_runs")
        for p in sorted((ROOT / folder).glob("*.jsonl"))
        if not p.name.endswith(".usage.jsonl")
    ]
    assert len(paths) >= 16, "committed answer files are missing"
    for path in paths:
        for line in path.read_text("utf-8").splitlines():
            row = RawModelRow.model_validate_json(line)
            assert row.provenance is None or provenance_defects(json.loads(line)) == []
    manifest = json.loads(
        (ROOT / "data/manifests/raw_row_provenance_audit.json").read_text("utf-8")
    )
    current = audit_results(ROOT / "results")
    assert manifest == current, "run `make audit-provenance` and commit the manifest"
    assert current["passed"] is True
    # The unflattering part stays visible: strict passes only if no row lacks provenance.
    assert current["passed_strict"] is (current["n_rows_without_provenance"] == 0)


def test_readme_provenance_sentence_matches_the_manifest() -> None:
    manifest = json.loads(
        (ROOT / "data/manifests/raw_row_provenance_audit.json").read_text("utf-8")
    )
    readme = (ROOT / "README.md").read_text("utf-8")
    line = next(ln for ln in readme.splitlines() if ln.startswith("- **Provenance:**"))
    expected = f"`{manifest['n_rows_with_provenance']}` of the `{manifest['n_rows']}` committed answer rows"
    assert expected in line, f"README provenance bullet does not match the manifest: {expected}"
    # The withdrawn pilot rows (DECISIONS.md D043) are outside results/ and audited where they are.
    withdrawn = audit_results(ROOT / "data/withdrawn/pilot_d043")
    assert withdrawn["passed"] is True and withdrawn["n_rows_with_provenance"] == 0
    assert f"none of the `{withdrawn['n_rows']}` withdrawn rows does" in line
