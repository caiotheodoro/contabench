"""Strict 5-arm prompt builder & OpenAI-compatible response parser (zero silent JSON repair)."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation

from contabench.schema import ModelPrediction, TaskInstance

SYSTEM_PROMPT = (
    "Você é um auditor fiscal brasileiro rigoroso. Responda EXCLUSIVAMENTE em JSON válido com as chaves: "
    "`primary_tax_brl` (string decimal com 2 casas), `cited_rule_ids` (lista de strings), "
    "`confidence` (float 0..1), `abstain` (bool) e `fields` (objeto opcional)."
)


def build_arm_prompt(
    item: TaskInstance, arm: str, retrieved_statutes: list[str] | None = None
) -> str:
    """Build exact prompt for Arm 0, Arm 1a (RAG), Arm 1b (Oracle-Statute), Arm 2, Arm 3."""
    if arm == "arm0_parametric":
        return item.prompt_pt
    if arm == "arm1b_oracle_statute":
        ctx = "\n".join(item.statute_context)
        return f"BASE LEGAL VIGENTE EM {item.as_of.isoformat()}:\n{ctx}\n\nCASO:\n{item.prompt_pt}"
    if arm == "arm1a_rag":
        ctx = "\n".join(retrieved_statutes or [])
        return f"TRECHOS RECUPERADOS:\n{ctx}\n\nCASO:\n{item.prompt_pt}"
    if arm in ("arm2_code_tool", "arm3_neuro_symbolic"):
        ctx = "\n".join(retrieved_statutes or item.statute_context)
        return f"MODO FERRAMENTA ({arm}). BASE LEGAL:\n{ctx}\n\nCASO:\n{item.prompt_pt}"
    raise ValueError(f"Unknown arm: {arm}")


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
        abstained = bool(obj.get("abstain", False))
        raw_tax = obj["primary_tax_brl"]
        tax_val = None if (abstained or raw_tax is None) else Decimal(str(raw_tax))
        cited = (
            [str(x) for x in obj.get("cited_rule_ids", [])]
            if isinstance(obj.get("cited_rule_ids", []), list)
            else []
        )
        conf = float(obj["confidence"]) if obj.get("confidence") is not None else None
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
