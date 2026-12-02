"""Full 5-arm capability ladder runner (OpenAI-compatible API, safe calculator, neuro-symbolic API)."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from contabench.harness.bm25 import StatuteBM25
from contabench.harness.provenance import RawModelRow, build_provenance, utc_now_iso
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

_SAFE_BINOPS: dict[type[ast.operator], Callable[[Decimal, Decimal], Decimal]] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
}


def safe_decimal_eval(expr: str) -> Decimal:
    """Safely evaluate pure arithmetic expressions in Decimal (for Arm 2 calculator tool)."""
    tree = ast.parse(expr.strip(), mode="eval")

    def _eval(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str)):
            return Decimal(str(node.value))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            v = _eval(node.operand)
            return v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
            return _SAFE_BINOPS[type(node.op)](_eval(node.left), _eval(node.right))
        raise ValueError(f"Unsupported arithmetic AST node: {type(node).__name__}")

    return _eval(tree)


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


def prompt_sha256(prompt: str) -> str:
    """Identity of one model call's text: system prompt plus user prompt."""
    return hashlib.sha256(f"{SYSTEM_PROMPT}\x00{prompt}".encode()).hexdigest()


def build_arm_prompt(
    item: TaskInstance,
    arm: str,
    retrieved_statutes: list[str] | None = None,
    prompt_variant: int = 0,
    bm25: StatuteBM25 | None = None,
) -> str:
    """Build exact prompt for Arm 0, Arm 1a (RAG), Arm 1b (Oracle-Statute), Arm 2, Arm 3."""
    extra = PROMPT_PARAPHRASES[prompt_variant % len(PROMPT_PARAPHRASES)]
    suffix = f"\n{extra}" if extra else ""
    if arm == "arm0_parametric":
        return f"{item.prompt_pt}{suffix}"
    if arm == "arm1b_oracle_statute":
        return f"{ORACLE_HEADER}\n{oracle_context(item.family)}\n\nCASO:\n{item.prompt_pt}{suffix}"
    if arm == "arm1a_rag":
        docs = retrieved_statutes
        if docs is None:
            retriever = bm25 or StatuteBM25()
            docs = retriever.retrieve(item.prompt_pt, top_k=4, as_of=item.as_of)
        ctx = "\n".join(docs)
        return f"TRECHOS RECUPERADOS (BM25):\n{ctx}\n\nCASO:\n{item.prompt_pt}{suffix}"
    if arm == "arm2_code_tool":
        ctx = (
            "\n".join(retrieved_statutes)
            if retrieved_statutes is not None
            else oracle_context(item.family)
        )
        return (
            f"MODO CALCULADORA DECIMAL (inclua opcionalmente `calc_expr` para verificação).\n"
            f"BASE LEGAL:\n{ctx}\n\nCASO:\n{item.prompt_pt}{suffix}"
        )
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
    """Strictly parse model JSON without heuristic repair (`proctor` discipline)."""
    cleaned = raw_text.strip()
    m = re.fullmatch(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    candidate = m.group(1) if m else cleaned
    try:
        obj = json.loads(candidate)
        if not isinstance(obj, dict) or "primary_tax_brl" not in obj:
            raise ValueError("Missing primary_tax_brl")
        abstained = obj.get("abstain", False)
        if not isinstance(abstained, bool):
            # `bool("false")` is True: coercing would turn a refusal to abstain into an abstention.
            raise ValueError("abstain must be a JSON boolean")
        raw_tax = obj["primary_tax_brl"]
        tax_val = None if (abstained or raw_tax is None) else Decimal(str(raw_tax))
        cited = (
            [str(x) for x in obj.get("cited_rule_ids", [])]
            if isinstance(obj.get("cited_rule_ids", []), list)
            else []
        )
        conf = strict_confidence(obj.get("confidence"))
        fields = obj.get("fields") if isinstance(obj.get("fields"), dict) else {}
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
    except (json.JSONDecodeError, ValueError, InvalidOperation, TypeError):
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
        "messages": [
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
            usage = body.get("usage") or {}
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
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get(
                    "reasoning_tokens"
                ),
                "list_cost_usd": (usage.get("opencode") or {}).get("list_cost"),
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
) -> list[ModelPrediction]:
    """Execute any of Arms 0–3 with append-only JSONL caching and matched budgets.

    Each answer row is a `RawModelRow`: the prediction plus the provenance of the call that
    produced it. The same block goes to the usage sidecar, which also keeps superseded calls.
    Rows from `completion_fn` carry `provenance: null`, since no provider answered.
    """
    cached: dict[str, ModelPrediction] = {}
    if cache_path.exists():
        with cache_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    p = RawModelRow.model_validate_json(line)
                    cached[p.task_id] = p

    resolved_url, resolved_key, extra_headers = resolve_provider(model_id, base_url, api_key)
    bm25 = StatuteBM25()
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    usage_path = cache_path.with_suffix(".usage.jsonl")
    results: list[ModelPrediction] = []

    # A cached answer counts only for the exact prompt it answered: a gold or prompt fix that
    # changes the text sends the item back to the model.
    prompts = {
        it.task_id: build_arm_prompt(it, arm=arm, prompt_variant=prompt_variant, bm25=bm25)
        for it in items
    }
    hashes = {tid: prompt_sha256(text) for tid, text in prompts.items()}
    cached = {tid: p for tid, p in cached.items() if p.prompt_sha256 == hashes.get(tid)}
    pending = [it for it in items if it.task_id not in cached]
    if pending and completion_fn is None and not resolved_key:
        raise RuntimeError("No API key: set the provider key in .env or CONTABENCH_API_KEY.")

    def _complete(task_id: str) -> tuple[str, dict[str, Any]]:
        if completion_fn is not None:
            return completion_fn(prompts[task_id]), {}
        return _call_openai_compat(
            base_url=resolved_url,
            api_key=resolved_key,
            model_id=model_id,
            user_prompt=prompts[task_id],
            seed=seed,
            temperature=temperature,
            max_tokens=max_tokens,
            extra_headers=extra_headers,
        )

    with (
        cache_path.open("a", encoding="utf-8") as out_fh,
        usage_path.open("a", encoding="utf-8") as usage_fh,
        ThreadPoolExecutor(max_workers=max(1, workers)) as pool,
    ):
        futures = {it.task_id: pool.submit(_complete, it.task_id) for it in pending}
        for it in items:
            if it.task_id in cached:
                results.append(cached[it.task_id])
                continue
            raw, meta = futures[it.task_id].result()
            if meta:
                row = {"task_id": it.task_id, "prompt_sha256": hashes[it.task_id], **meta}
                usage_fh.write(json.dumps(row) + "\n")
                usage_fh.flush()
            parsed = parse_strict_json_prediction(
                raw,
                task_id=it.task_id,
                arm=arm,
                model_id=model_id,
                seed=seed,
                prompt_variant=prompt_variant,
            )
            pred = RawModelRow(**parsed.model_dump(), provenance=meta.get("provenance"))
            pred.prompt_sha256 = hashes[it.task_id]
            # Arm 2 optional safe calculator execution if model supplied calc_expr
            if arm == "arm2_code_tool" and pred.parsed_ok and "calc_expr" in pred.predicted_fields:
                try:
                    calc_val = safe_decimal_eval(str(pred.predicted_fields["calc_expr"]))
                    pred.predicted_tax_brl = calc_val.quantize(Decimal("0.01"))
                except Exception:
                    pass
            # Arm 3 neuro-symbolic execution if model supplied extracted_facts
            if (
                arm == "arm3_neuro_symbolic"
                and pred.parsed_ok
                and isinstance(pred.predicted_fields.get("extracted_facts"), dict)
            ):
                try:
                    api_out, rule_ids = invoke_neuro_symbolic_rule_api(
                        it, pred.predicted_fields["extracted_facts"]
                    )
                    pred.predicted_tax_brl = Decimal(str(api_out["primary_tax_brl"]))
                    pred.cited_rule_ids = rule_ids
                except Exception:
                    pass
            out_fh.write(pred.model_dump_json() + "\n")
            out_fh.flush()
            results.append(pred)
    return results
