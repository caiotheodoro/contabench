"""Five-arm capability ladder runner over an OpenAI-compatible API.

Arm 0 and Arm 1b are one call per item. Arm 1a adds the retrieval of `harness/retrieval.py`.
Arm 2 is the bounded calculator conversation of `harness/tool_loop.py`. Arm 3 hands the facts
the model extracted to the rule engine. Every arm can be driven without a model by a scripted
`completion_fn` or `chat_fn` (`harness/controls.py`); a scripted row carries no provenance.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from collections.abc import Callable, Sequence
from concurrent.futures import CancelledError, ThreadPoolExecutor
from contextlib import nullcontext
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from contabench.harness import strict_json, tool_loop
from contabench.harness.provenance import RawModelRow, build_provenance, utc_now_iso
from contabench.harness.retrieval import StatuteRetriever, default_retriever, write_retrieval_log
from contabench.harness.token_accounting import read_provider_usage
from contabench.rules.fiscal_coding import audit_nfse_document, evaluate_fiscal_coding
from contabench.rules.iss import evaluate_iss
from contabench.rules.simples import evaluate_simples
from contabench.rules.statute_corpus import oracle_context
from contabench.rules.transition import evaluate_transition
from contabench.schema import ModelPrediction, TaskInstance

SYSTEM_PROMPT = (
    "Você é um auditor fiscal brasileiro rigoroso. Responda EXCLUSIVAMENTE em JSON válido com as chaves: "
    "`primary_tax_brl` (string decimal com 2 casas), `cited_rule_ids` (lista de strings), "
    "`confidence` (float 0..1), `abstain` (bool) e `fields` (objeto opcional)."
)

PROMPT_PARAPHRASES: tuple[str, ...] = (
    "",
    "Nota: aplique estritamente a legislação vigente na data `as_of` informada, sem presumir normas revogadas ou futuras.",
    "Atenção: verifique regimes especiais, reduções de alíquota, retenções e regras de transição válidas exatamente em `as_of`.",
)


def invoke_neuro_symbolic_rule_api(
    item: TaskInstance, extracted_facts: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """Arm 3 typed rule-API bridge: executes the deterministic bi-temporal engine on model-extracted facts."""
    if item.family == "T3_simples_nacional":
        out, steps = evaluate_simples(
            extracted_facts, as_of=item.as_of, rate_schedule=item.rate_schedule
        )
        out["primary_tax_brl"] = out["total_tax_brl"]
    elif item.family == "T4_iss_lc116":
        out, steps = evaluate_iss(extracted_facts, as_of=item.as_of)
        out["primary_tax_brl"] = out["iss_brl"]
    elif item.family == "T2_fiscal_coding":
        out, steps = evaluate_fiscal_coding(extracted_facts, as_of=item.as_of)
        out["primary_tax_brl"] = out["reference_tax_brl"]
    elif item.family == "T5_nfse_audit":
        out, steps = audit_nfse_document(extracted_facts, as_of=item.as_of)
        out["primary_tax_brl"] = out["tax_exposure_brl"]
    elif item.family in ("T6_transition_calc", "T7_temporal_trajectories"):
        out, steps = evaluate_transition(
            extracted_facts, as_of=item.as_of, rate_schedule=item.rate_schedule
        )
        out["primary_tax_brl"] = out["net_cash_payable_brl"]
    else:
        raise ValueError(f"Arm 3 rule API unsupported for family {item.family}")
    return out, [s.rule_id for s in steps]


ORACLE_HEADER = (
    "BASE LEGAL (texto compilado do Planalto; inclui dispositivos que podem não se aplicar ao caso "
    "ou à data de referência). Em `cited_rule_ids` use os identificadores entre colchetes dos "
    "dispositivos que fundamentam a resposta:"
)


ARMS: tuple[str, ...] = (
    "arm0_parametric",
    "arm1a_rag",
    "arm1b_oracle_statute",
    "arm2_code_tool",
    "arm3_neuro_symbolic",
)
TRACED_ARMS: tuple[str, ...] = ("arm2_code_tool", "arm3_neuro_symbolic")
ARM3_STATUSES: tuple[str, ...] = (
    "engine_answer",
    "not_parsed",
    "abstained",
    "no_extracted_facts",
    "rule_api_error",
)


def prompt_sha256(prompt: str) -> str:
    """Identity of one model call's text: system prompt plus user prompt."""
    return hashlib.sha256(f"{SYSTEM_PROMPT}\x00{prompt}".encode()).hexdigest()


def arm_prompt_sha256(arm: str, prompt: str) -> str:
    """Identity of what one item is asked under an arm; a cached answer counts only for it.

    Arm 2 has its own system prompt and a tool, so its identity also covers the tool contract.
    Arm 1a needs nothing more: the retrieved text is part of the user prompt.
    """
    if arm == "arm2_code_tool":
        return tool_loop.conversation_sha256(prompt)
    return prompt_sha256(prompt)


def build_arm_prompt(
    item: TaskInstance,
    arm: str,
    prompt_variant: int = 0,
    retriever: StatuteRetriever | None = None,
) -> str:
    """User prompt of one item under an arm. Arm 0 and Arm 1b text is unchanged since the pilot.

    Arm 1a: the chunks BM25 returns for the item's own prompt, with no rule id and no validity
    filter. Arm 2: the Arm 1b prompt, word for word, so the two arms differ only in the system
    prompt and the calculator.
    """
    extra = PROMPT_PARAPHRASES[prompt_variant % len(PROMPT_PARAPHRASES)]
    suffix = f"\n{extra}" if extra else ""
    if arm == "arm0_parametric":
        return f"{item.prompt_pt}{suffix}"
    if arm in ("arm1b_oracle_statute", "arm2_code_tool"):
        return f"{ORACLE_HEADER}\n{oracle_context(item.family)}\n\nCASO:\n{item.prompt_pt}{suffix}"
    if arm == "arm1a_rag":
        got = (retriever or default_retriever()).for_item(item)
        return f"{got.context}\n\nCASO:\n{item.prompt_pt}{suffix}"
    if arm == "arm3_neuro_symbolic":
        ctx = oracle_context(item.family)
        return (
            f"MODO NEURO-SIMBÓLICO: extraia os predicados tipados em `fields.extracted_facts` "
            f"para invocação determinística da API legal em {item.as_of.isoformat()}.\n"
            f"BASE LEGAL:\n{ctx}\n\nCASO:\n{item.prompt_pt}{suffix}"
        )
    raise ValueError(f"Unknown arm: {arm}")


def strict_confidence(value: Any) -> float | None:
    """Read `confidence` as written: a JSON number from 0 to 1, or nothing.

    An absent key and `null` give None. Anything else that is not a finite number in [0, 1]
    raises, which makes the whole answer unparseable: a string ("0.9", "alta"), a boolean, NaN,
    an infinity, a percentage such as 95, a negative number. Nothing is coerced or clamped
    (DECISIONS.md D050).
    """
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError("confidence must be a JSON number")
    if not 0 <= value <= 1:  # False for NaN as well
        raise ValueError("confidence must lie in [0, 1]")
    return float(value)


def parse_strict_json_prediction(
    raw_text: str,
    task_id: str,
    arm: str,
    model_id: str,
    seed: int = 0,
    prompt_variant: int = 0,
) -> ModelPrediction:
    """Strictly parse model JSON without heuristic repair (`proctor` discipline).

    Unparsed: text that is not one JSON object (bare or in one ```json fence), a key written
    twice at any depth, `NaN` or an infinity, an amount that is not a plain decimal string or a
    finite JSON number, `abstain` that is not a boolean, `confidence` outside what
    `strict_confidence` reads, `cited_rule_ids` that is not a list of strings, `fields` that
    is not an object. `null` for `cited_rule_ids` or `fields` reads as absent.
    """
    cleaned = raw_text.strip()
    m = re.fullmatch(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    candidate = m.group(1) if m else cleaned
    try:
        obj = strict_json.loads(candidate)
        if not isinstance(obj, dict) or "primary_tax_brl" not in obj:
            raise ValueError("Missing primary_tax_brl")
        abstained = obj.get("abstain", False)
        if not isinstance(abstained, bool):
            # `bool("false")` is True: coercing would turn a refusal to abstain into an abstention.
            raise ValueError("abstain must be a JSON boolean")
        raw_tax = obj["primary_tax_brl"]
        # A JSON number is read from its own text, never through a binary float (D072).
        if isinstance(raw_tax, float) and math.isfinite(raw_tax):
            raw_tax = strict_json.loads(candidate, exact_numbers=True)["primary_tax_brl"]
            if not isinstance(raw_tax, Decimal):
                # The text has no `Decimal` (an exponent of some twenty digits): not an amount.
                raise ValueError("amount cannot be read from its text")
        tax_val = None if (abstained or raw_tax is None) else strict_json.amount(raw_tax)
        # A citation list or a `fields` value of the wrong type is not dropped or coerced: the
        # answer is unparsed (DECISIONS.md D067).
        cited = strict_json.string_list(obj.get("cited_rule_ids"))
        fields = strict_json.object_or_empty(obj.get("fields"))
        conf = strict_confidence(obj.get("confidence"))
        return ModelPrediction(
            task_id=task_id,
            arm=arm,
            model_id=model_id,
            seed=seed,
            prompt_variant=prompt_variant,
            parsed_ok=True,
            abstained=abstained,
            predicted_tax_brl=tax_val,
            predicted_fields=fields,
            cited_rule_ids=cited,
            confidence=conf,
            raw_text=raw_text,
        )
    except (json.JSONDecodeError, ValueError, InvalidOperation, TypeError, RecursionError):
        return ModelPrediction(
            task_id=task_id,
            arm=arm,
            model_id=model_id,
            seed=seed,
            prompt_variant=prompt_variant,
            parsed_ok=False,
            abstained=False,
            predicted_tax_brl=None,
            raw_text=raw_text,
        )


def _unparsed(
    raw_text: str, task_id: str, arm: str, model_id: str, seed: int, prompt_variant: int
) -> ModelPrediction:
    return ModelPrediction(
        task_id=task_id,
        arm=arm,
        model_id=model_id,
        seed=seed,
        prompt_variant=prompt_variant,
        parsed_ok=False,
        abstained=False,
        predicted_tax_brl=None,
        raw_text=raw_text,
    )


def apply_rule_api(item: TaskInstance, pred: ModelPrediction) -> str:
    """Arm 3: replace the model's amount by the engine's on the facts the model extracted.

    Returns a status from `ARM3_STATUSES`. The answer of Arm 3 is the engine's or it is empty:
    when the model sent no facts, or the engine refuses them, the amount is cleared and the
    answer is scored as empty. The model's own number is never used as a fallback, since that
    would score a closed-form guess under the name of the rule API.
    """
    if not pred.parsed_ok:
        return "not_parsed"
    if pred.abstained:
        return "abstained"
    pred.predicted_tax_brl = None
    pred.cited_rule_ids = []
    facts = pred.predicted_fields.get("extracted_facts")
    if not isinstance(facts, dict):
        return "no_extracted_facts"
    try:
        api_out, rule_ids = invoke_neuro_symbolic_rule_api(item, facts)
        amount = Decimal(str(api_out["primary_tax_brl"]))
    except Exception:  # noqa: BLE001 - facts are model output; any engine refusal is the outcome
        return "rule_api_error"
    pred.predicted_tax_brl = amount
    pred.cited_rule_ids = rule_ids
    return "engine_answer"


def derive_prediction(
    item: TaskInstance,
    arm: str,
    model_id: str,
    seed: int,
    prompt_variant: int,
    raw_text: str,
    conversation: tool_loop.Conversation | None = None,
) -> tuple[ModelPrediction, dict[str, Any] | None]:
    """The scored prediction and, for Arm 2 and Arm 3, the trace row body. Pure: no call.

    `raw_text` is the model's last message. Replay recomputes this from committed text, so an
    engine or calculator that changed since collection cannot hide behind a cached row.
    """
    ident = {
        "task_id": item.task_id,
        "arm": arm,
        "model_id": model_id,
        "seed": seed,
        "prompt_variant": prompt_variant,
    }
    if arm == "arm2_code_tool":
        if conversation is None:
            raise ValueError("arm2_code_tool needs the conversation")
        pred = (
            parse_strict_json_prediction(raw_text, **ident)
            if conversation.status == "answered"
            else _unparsed(raw_text, **ident)
        )
        return pred, conversation.record()
    pred = parse_strict_json_prediction(raw_text, **ident)
    if arm == "arm3_neuro_symbolic":
        return pred, {"status": apply_rule_api(item, pred)}
    return pred, None


def trace_path_for(cache_path: Path) -> Path:
    return cache_path.with_suffix(".trace.jsonl")


def retrieval_log_path_for(cache_path: Path) -> Path:
    return cache_path.with_suffix(".retrieval.jsonl")


PROVIDERS: dict[str, dict[str, Any]] = {
    # OpenCode Go: models carry the `opencode-go/` prefix and the gateway rejects requests
    # without an x-opencode-session header.
    "opencode-go/": {
        "base_url": "https://opencode.ai/zen/v1",
        "env_key": "OPENCODE_API_KEY",
        "headers": {"x-opencode-session": "contabench-eval"},
    },
}
RETRYABLE_HTTP = frozenset({408, 409, 425, 429, 500, 502, 503, 504, 529})


def load_dotenv(path: Path = Path(".env")) -> None:
    """Minimal KEY=VALUE loader; existing environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def resolve_provider(
    model_id: str, base_url: str | None, api_key: str | None
) -> tuple[str, str, dict[str, str]]:
    load_dotenv()
    for prefix, cfg in PROVIDERS.items():
        if model_id.startswith(prefix):
            return (
                base_url or cfg["base_url"],
                api_key or os.environ.get(cfg["env_key"], ""),
                dict(cfg["headers"]),
            )
    return (
        base_url or os.environ.get("CONTABENCH_API_BASE_URL", "https://api.openai.com/v1"),
        api_key or os.environ.get("CONTABENCH_API_KEY", ""),
        {},
    )


def _call_openai_compat(
    base_url: str,
    api_key: str,
    model_id: str,
    user_prompt: str,
    seed: int,
    temperature: float,
    max_tokens: int,
    extra_headers: dict[str, str] | None = None,
    max_retries: int = 6,
    system_prompt: str | None = None,
    messages: list[dict[str, str]] | None = None,
) -> tuple[str, dict[str, Any]]:
    """One chat completion. Returns (content, call metadata). Transport errors raise.

    The metadata carries a `provenance` block (`harness/provenance.py`): the model string and
    response id the provider returned, client timestamps, request parameters and hashes of the
    response body and of the answer text. A field the provider omits is stored as null.

    A transport failure is never turned into a model answer: after the retries it propagates and
    the run stops, so an outage cannot be scored as a parse failure.
    """
    payload = {
        "model": model_id,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "seed": seed,
        # `messages`, when given, is the whole conversation (Arm 2) and replaces the pair below.
        "messages": messages
        or [
            {"role": "system", "content": system_prompt or SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "contabench/0.1",
        **(extra_headers or {}),
    }
    last_error: Exception | None = None
    for attempt in range(max_retries):
        req = Request(
            f"{base_url.rstrip('/')}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            # Reasoning models can take longer than five minutes on one item.
            started_utc = utc_now_iso()
            with urlopen(req, timeout=900) as resp:
                body_bytes = resp.read()
            received_utc = utc_now_iso()
            body = json.loads(body_bytes.decode("utf-8"))
            choice = body["choices"][0]
            usage = read_provider_usage(body)
            content = str(choice["message"].get("content") or "")
            provenance = build_provenance(
                body=body,
                body_bytes=body_bytes,
                raw_text=content,
                requested_model=model_id,
                base_url=base_url,
                request_seed=seed,
                temperature=temperature,
                max_tokens=max_tokens,
                request_started_utc=started_utc,
                response_received_utc=received_utc,
                attempts=attempt + 1,
            )
            meta = {
                "finish_reason": choice.get("finish_reason"),
                # Each is the provider's own figure or null; nothing is inferred or coerced
                # (`harness/token_accounting.py`).
                **usage,
                "attempts": attempt + 1,
                "provenance": provenance.model_dump(mode="json"),
            }
            return content, meta
        except HTTPError as exc:
            if exc.code not in RETRYABLE_HTTP:
                raise
            last_error = exc
        except (URLError, TimeoutError, json.JSONDecodeError, KeyError) as exc:
            last_error = exc
        time.sleep(min(120, 5 * 2**attempt))
    raise RuntimeError(f"API call failed after {max_retries} attempts: {last_error}")


class CachedRowMismatch(ValueError):
    """An answer file holds a row of another run: another arm, model, seed or prompt variant."""


class _AbortedConversation(Exception):
    """An Arm 2 conversation that raised, with the metadata of the calls already answered."""

    def __init__(self, metas: list[dict[str, Any]]) -> None:
        super().__init__("conversation aborted")
        self.metas = metas


_USAGE_KEYS = (
    "finish_reason",
    "prompt_tokens",
    "completion_tokens",
    "reasoning_tokens",
    "list_cost_usd",
    "attempts",
)


def run_api_arm(
    items: Sequence[TaskInstance],
    arm: str,
    model_id: str,
    cache_path: Path,
    seed: int = 0,
    prompt_variant: int = 0,
    temperature: float = 0.0,
    max_tokens: int = 8192,
    base_url: str | None = None,
    api_key: str | None = None,
    completion_fn: Callable[[str], str] | None = None,
    workers: int = 1,
    chat_fn: tool_loop.ChatFn | None = None,
) -> list[ModelPrediction]:
    """Execute any of Arms 0–3 with append-only JSONL caching and matched budgets.

    Each answer row is a `RawModelRow`: the prediction plus the provenance of the call that
    produced it. The same block goes to the usage sidecar, which also keeps superseded calls.
    Rows from `completion_fn` carry `provenance: null`, since no provider answered.

    Sidecars beside the answer file: `.usage.jsonl` (one row per call; Arm 2 logs one per turn,
    numbered in `turn`), `.trace.jsonl` (Arm 2: the conversation; Arm 3: what the rule API did),
    `.retrieval.jsonl` (Arm 1a: what was retrieved per item, rewritten whole on every run since
    it is a function of the items and the corpus). Arm 2 is scripted through `chat_fn`, the
    other arms through `completion_fn`. `max_tokens` is per item: in Arm 2 it is the budget of
    the whole conversation.

    A cached row counts only for this run: a row with the prompt hash of an item but another
    arm, model, seed or prompt variant raises `CachedRowMismatch` before any call, since the
    prompt hash does not cover the model or the seed.

    When a call fails, the run still stops with that error, but first: calls not yet started
    are cancelled, so a stopped run asks nothing more; answers that had already arrived are
    written; and the turns an Arm 2 conversation completed before it failed go to the usage
    sidecar marked `"aborted": true`, so what was paid for is on file. Aborted turns belong to
    no answer and are left out of the per-answer counts (`arm_checks.arm_accounting`).
    """
    if arm not in ARMS:
        raise ValueError(f"Unknown arm: {arm}")
    if arm == "arm2_code_tool" and completion_fn is not None:
        raise ValueError("arm2_code_tool is a conversation: script it with chat_fn")
    if arm != "arm2_code_tool" and chat_fn is not None:
        raise ValueError(f"chat_fn is for arm2_code_tool, not {arm}")
    cached: dict[str, ModelPrediction] = {}
    if cache_path.exists():
        with cache_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    p = RawModelRow.model_validate_json(line)
                    cached[p.task_id] = p

    resolved_url, resolved_key, extra_headers = resolve_provider(model_id, base_url, api_key)
    retriever = default_retriever() if arm == "arm1a_rag" else None
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    usage_path = cache_path.with_suffix(".usage.jsonl")
    results: list[ModelPrediction] = []

    # A cached answer counts only for the exact prompt it answered: a gold or prompt fix that
    # changes the text sends the item back to the model.
    prompts = {
        it.task_id: build_arm_prompt(
            it, arm=arm, prompt_variant=prompt_variant, retriever=retriever
        )
        for it in items
    }
    hashes = {tid: arm_prompt_sha256(arm, text) for tid, text in prompts.items()}
    cached = {tid: p for tid, p in cached.items() if p.prompt_sha256 == hashes.get(tid)}
    for tid, p in cached.items():
        found = (p.arm, p.model_id, p.seed, p.prompt_variant)
        if found != (arm, model_id, seed, prompt_variant):
            raise CachedRowMismatch(
                f"{cache_path.name}: the row of {tid} is of run {found}, not of "
                f"{(arm, model_id, seed, prompt_variant)}"
            )
    pending = [it for it in items if it.task_id not in cached]
    scripted = completion_fn is not None or chat_fn is not None
    if pending and not scripted and not resolved_key:
        raise RuntimeError("No API key: set the provider key in .env or CONTABENCH_API_KEY.")
    if retriever is not None:
        write_retrieval_log(retrieval_log_path_for(cache_path), retriever, items)

    def _provider_chat(messages: list[dict[str, str]], budget: int) -> tuple[str, dict[str, Any]]:
        return _call_openai_compat(
            base_url=resolved_url,
            api_key=resolved_key,
            model_id=model_id,
            user_prompt="",
            seed=seed,
            temperature=temperature,
            max_tokens=budget,
            extra_headers=extra_headers,
            messages=messages,
        )

    def _complete(
        task_id: str,
    ) -> tuple[str, list[dict[str, Any]], tool_loop.Conversation | None]:
        if arm == "arm2_code_tool":
            answered: list[dict[str, Any]] = []
            inner = chat_fn or _provider_chat

            def chat(messages: list[dict[str, str]], budget: int) -> tuple[str, dict[str, Any]]:
                text, meta = inner(messages, budget)
                answered.append(meta)
                return text, meta

            try:
                conv = tool_loop.run_conversation(
                    prompts[task_id],
                    chat,
                    max_tokens,
                    lambda text: (
                        parse_strict_json_prediction(text, task_id, arm, model_id).parsed_ok
                    ),
                )
            except Exception as exc:
                raise _AbortedConversation(answered) from exc
            return conv.final_text, list(conv.metas), conv
        if completion_fn is not None:
            return completion_fn(prompts[task_id]), [], None
        raw, meta = _call_openai_compat(
            base_url=resolved_url,
            api_key=resolved_key,
            model_id=model_id,
            user_prompt=prompts[task_id],
            seed=seed,
            temperature=temperature,
            max_tokens=max_tokens,
            extra_headers=extra_headers,
        )
        return raw, [meta], None

    traced = arm in TRACED_ARMS
    with (
        cache_path.open("a", encoding="utf-8") as out_fh,
        usage_path.open("a", encoding="utf-8") as usage_fh,
        (
            trace_path_for(cache_path).open("a", encoding="utf-8") if traced else nullcontext()
        ) as trace_fh,
        ThreadPoolExecutor(max_workers=max(1, workers)) as pool,
    ):
        futures = {it.task_id: pool.submit(_complete, it.task_id) for it in pending}
        failure: BaseException | None = None

        def _log_usage(task_id: str, metas: list[dict[str, Any]], aborted: bool) -> None:
            for turn, meta in enumerate(metas):
                row: dict[str, Any] = {"task_id": task_id, "prompt_sha256": hashes[task_id]}
                if arm == "arm2_code_tool":
                    row["turn"] = turn
                    row.update(dict.fromkeys(_USAGE_KEYS))
                if aborted:
                    row["aborted"] = True
                usage_fh.write(json.dumps({**row, **meta}) + "\n")
                usage_fh.flush()

        for it in items:
            if it.task_id in cached:
                results.append(cached[it.task_id])
                continue
            try:
                raw, metas, conv = futures[it.task_id].result()
            except CancelledError:
                continue
            except Exception as exc:  # noqa: BLE001 - re-raised after the loop
                if isinstance(exc, _AbortedConversation):
                    _log_usage(it.task_id, exc.metas, aborted=True)
                    exc = exc.__cause__ or exc
                if failure is None:
                    failure = exc
                    # Stop asking a provider: what has not started is not sent. What is running
                    # finishes and is written below, so an answer that was paid for is not thrown
                    # away. A scripted run costs nothing and is left to finish, so replay's count
                    # of the answers it refused does not depend on thread timing.
                    if not scripted:
                        for future in futures.values():
                            future.cancel()
                continue
            _log_usage(it.task_id, metas, aborted=False)
            parsed, trace = derive_prediction(
                it, arm, model_id, seed, prompt_variant, raw, conversation=conv
            )
            # Arm 2 rows carry the provenance of the turn that ended the conversation; every
            # turn's block is in the usage sidecar.
            provenance = metas[-1].get("provenance") if metas else None
            pred = RawModelRow(**parsed.model_dump(), provenance=provenance)
            pred.prompt_sha256 = hashes[it.task_id]
            if trace_fh is not None and trace is not None:
                head = {"task_id": it.task_id, "prompt_sha256": hashes[it.task_id]}
                trace_fh.write(json.dumps({**head, **trace}, ensure_ascii=False) + "\n")
                trace_fh.flush()
            out_fh.write(pred.model_dump_json() + "\n")
            out_fh.flush()
            results.append(pred)
        if failure is not None:
            raise failure
    return results
