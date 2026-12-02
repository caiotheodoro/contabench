"""Provider and model records for the wave-2 rehearsal. Strict: unknown keys are errors.

A record holds what is needed to send a call and to audit the row it returns: the alias asked
for, the endpoint without credentials, the *name* of the environment variable that holds the key
(never the key), the model strings the provider may return, the decoding parameters, and the
list price with the page and date it was read from. A price or a budget that nobody has looked
up is null. Nothing in this module fills one in.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from contabench.harness.provenance import endpoint_of

CONFIG_SCHEMA_VERSION = 1
REPEAT_SEEDS = (0, 1, 2)
MIN_FRONTIER_MODELS = 2
_ENV_NAME = re.compile(r"[A-Z][A-Z0-9_]*")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ProviderRecord(_Strict):
    provider_id: str
    base_url: str
    api_key_env: str
    extra_headers: dict[str, str] = {}

    @model_validator(mode="after")
    def _check(self) -> ProviderRecord:
        if not _ENV_NAME.fullmatch(self.api_key_env):
            raise ValueError("api_key_env is the name of an environment variable, not a key")
        if endpoint_of(self.base_url) != self.base_url.rstrip("/"):
            raise ValueError("base_url must carry no credentials, query or fragment")
        if any(k.lower() == "authorization" for k in self.extra_headers):
            raise ValueError("extra_headers must not carry an Authorization header")
        return self


class PriceRecord(_Strict):
    """List price in US dollars per million tokens, with where and when it was read."""

    input_usd_per_mtok: Decimal
    output_usd_per_mtok: Decimal
    source_url: str
    retrieved_on: str

    @model_validator(mode="after")
    def _check(self) -> PriceRecord:
        if self.input_usd_per_mtok < 0 or self.output_usd_per_mtok < 0:
            raise ValueError("prices are non-negative")
        if not self.source_url.startswith("https://") or not _DATE.fullmatch(self.retrieved_on):
            raise ValueError("a price needs an https source and the date it was read")
        return self


class ModelRecord(_Strict):
    model_id: str  # alias sent in the request
    provider_id: str
    role: Literal["frontier", "reported"]  # only frontier models enter a verdict
    provider_model_allowed: tuple[str, ...]  # exact strings the provider may return
    temperature: float = 0.0
    max_tokens: int
    seeds: tuple[int, ...] = REPEAT_SEEDS
    price: PriceRecord | None = None
    approved_by_operator: bool = False

    @model_validator(mode="after")
    def _check(self) -> ModelRecord:
        if not self.model_id or not self.provider_model_allowed:
            raise ValueError("model_id and at least one allowed provider model string are needed")
        if self.max_tokens < 1 or len(set(self.seeds)) != len(self.seeds) or not self.seeds:
            raise ValueError("max_tokens must be positive and seeds distinct and non-empty")
        return self


class Wave2Config(_Strict):
    schema_version: int
    split: Literal["val_cal"]  # the rehearsal split; test_frozen cannot be written here
    budget_usd: Decimal | None
    budget_source: str | None
    providers: tuple[ProviderRecord, ...]
    models: tuple[ModelRecord, ...]
    operator_decisions_pending: tuple[str, ...]

    @model_validator(mode="after")
    def _check(self) -> Wave2Config:
        if self.schema_version != CONFIG_SCHEMA_VERSION:
            raise ValueError(f"schema_version must be {CONFIG_SCHEMA_VERSION}")
        ids = [p.provider_id for p in self.providers]
        names = [m.model_id for m in self.models]
        if len(set(ids)) != len(ids) or len(set(names)) != len(names):
            raise ValueError("provider ids and model ids must be distinct")
        for m in self.models:
            if m.provider_id not in ids:
                raise ValueError(f"{m.model_id}: unknown provider {m.provider_id!r}")
        if (self.budget_usd is None) != (self.budget_source is None):
            raise ValueError("budget_usd and budget_source are given together or not at all")
        return self

    def provider_of(self, model: ModelRecord) -> ProviderRecord:
        return next(p for p in self.providers if p.provider_id == model.provider_id)

    def model(self, model_id: str) -> ModelRecord:
        return next(m for m in self.models if m.model_id == model_id)

    @property
    def frontier(self) -> tuple[ModelRecord, ...]:
        return tuple(m for m in self.models if m.role == "frontier")


def load_config(path: Path) -> Wave2Config:
    """Read a config file. Malformed JSON, an unknown key or a wrong type stops the read."""
    return Wave2Config.model_validate(json.loads(path.read_text(encoding="utf-8")), strict=False)


def readiness(config: Wave2Config) -> dict[str, object]:
    """What still blocks a live collection. An empty `blocking` list is necessary, not enough:
    the operator's approval of the collection itself is a `DECISIONS.md` entry."""
    blocking: list[str] = []
    if len(config.frontier) < MIN_FRONTIER_MODELS:
        blocking.append(
            f"{len(config.frontier)} frontier model(s) recorded; {MIN_FRONTIER_MODELS} needed"
        )
    for m in config.models:
        if not m.approved_by_operator:
            blocking.append(f"{m.model_id}: not approved by the operator")
        if m.price is None:
            blocking.append(f"{m.model_id}: no list price recorded")
    if config.budget_usd is None:
        blocking.append("no budget recorded")
    blocking += [f"operator decision pending: {d}" for d in config.operator_decisions_pending]
    return {"ready": not blocking, "blocking": blocking}
