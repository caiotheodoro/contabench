"""T1-Real: classify goods described in real RFB Ceclam rulings into the 8-digit NCM.

A diagnostic outside the EFL families: the rulings carry no tax amount, so the metric is
hierarchical code agreement (chapter, heading, subheading, full NCM) and nothing is priced.
Sampling, the split of each ruling and the prompt are deterministic; answers are cached by the
SHA-256 of the prompt, as in the main runner.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from contabench.eval.loss import cluster_bootstrap_mean
from contabench.harness import strict_json

RULINGS_PATH = Path(__file__).resolve().parents[3] / "data" / "cosit" / "ceclam_rulings.jsonl"
MIN_YEAR = 2023  # the NCM based on HS 2022 took effect in April 2022; earlier codes may be gone
LEVELS: dict[str, int] = {"chapter_2": 2, "heading_4": 4, "subheading_6": 6, "ncm_8": 8}
SPLITS = ("dev", "val_cal", "test_frozen")

SYSTEM_PROMPT = (
    "Você é um classificador fiscal de mercadorias. Responda EXCLUSIVAMENTE em JSON válido com "
    "as chaves: `ncm_8` (string com 8 dígitos, sem pontos), `confidence` (float 0..1) e "
    "`abstain` (bool)."
)
_GIVES_ANSWER = re.compile(
    r"\b\d{4}\.\d{2}(\.\d{2})?\b|\bNCM\b|\bposiç(ão|ões) \d{2}\.\d{2}|^(Anula|Reforma|Retifica)\b"
)


def split_of(row: dict[str, Any]) -> str:
    """Stable split from the ementa hash: 50% dev, 25% val_cal, 25% test_frozen."""
    bucket = int(row["sha256"][:8], 16) % 4
    return ("dev", "dev", "val_cal", "test_frozen")[bucket]


def cluster_of(row: dict[str, Any]) -> str:
    """Rulings for near-identical goods (same code, same opening words) share a cluster."""
    head = re.sub(r"\d+", "#", row["ementa"][:70]).lower()
    return f"{row['ncm_8']}|{head}"


def load_rulings(path: Path = RULINGS_PATH) -> list[dict[str, Any]]:
    """Rulings eligible as items: recent nomenclature, and an ementa that does not state a code."""
    rows = [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]
    return [
        r for r in rows if r["ruling_year"] >= MIN_YEAR and not _GIVES_ANSWER.search(r["ementa"])
    ]


def sample_items(
    split: str, n_per_stratum: int, seed: int = 0, path: Path = RULINGS_PATH
) -> list[dict[str, Any]]:
    """Up to `n_per_stratum` rulings per contamination stratum, one per cluster, seeded."""
    out: list[dict[str, Any]] = []
    pool = [r for r in load_rulings(path) if split_of(r) == split]
    for tag in ("public_pre_cutoff", "post_cutoff_real"):
        by_cluster: dict[str, dict[str, Any]] = {}
        for row in sorted((r for r in pool if r["contamination_tag"] == tag), key=_sort_key):
            by_cluster.setdefault(cluster_of(row), row)
        stratum = sorted(by_cluster.values(), key=_sort_key)
        random.Random(f"{seed}:{split}:{tag}").shuffle(stratum)
        out.extend(stratum[:n_per_stratum])
    return out


def _sort_key(row: dict[str, Any]) -> tuple[str, str]:
    return (row["sha256"], row["ruling_id"])


def build_prompt(row: dict[str, Any]) -> str:
    return (
        "Classifique a mercadoria abaixo na Nomenclatura Comum do Mercosul (NCM), aplicando as "
        "Regras Gerais para Interpretação do Sistema Harmonizado.\n"
        f"MERCADORIA: {row['ementa']}\n"
        "ALVO: `ncm_8` = código NCM de 8 dígitos."
    )


def prompt_sha256(prompt: str) -> str:
    return hashlib.sha256((SYSTEM_PROMPT + "\x00" + prompt).encode("utf-8")).hexdigest()


_NCM_8 = re.compile(r"[0-9]{8}", flags=re.ASCII)


class CachedAnswerMismatch(ValueError):
    """A stored row's code or abstention is not what `parse_ncm` reads in its own text."""


def parse_ncm(raw_text: str) -> tuple[str | None, bool]:
    """(8-digit code or None, abstained), read as written (`DECISIONS.md` D072).

    The object is the text from the first `{` to the last `}`; prose around it is passed over,
    which the main answer parser does not allow and this diagnostic still does. Inside it the
    reading is strict: a key written twice, `NaN` or an infinity, or an `abstain` that is not a
    JSON boolean make the answer unparsed, `(None, False)`. The code must be a string of eight
    ASCII digits once its dots and spaces are taken out, which is the only tolerance; a number,
    a letter or any other character in it gives no code.
    """
    match = re.search(r"\{.*\}", raw_text, re.S)
    if not match:
        return None, False
    try:
        obj = strict_json.loads(match.group(0))
    except (ValueError, RecursionError):  # JSONDecodeError is a ValueError
        return None, False
    if not isinstance(obj, dict):
        return None, False
    abstained = obj.get("abstain", False)
    if not isinstance(abstained, bool):
        # `bool("false")` is True: coercing would turn a refusal to abstain into an abstention.
        return None, False
    code = obj.get("ncm_8")
    digits = code.replace(".", "").replace(" ", "") if isinstance(code, str) else ""
    return (digits if _NCM_8.fullmatch(digits) else None), abstained


def run(
    items: Sequence[dict[str, Any]],
    cache_path: Path,
    completion_fn: Callable[[str, str], tuple[str, dict[str, Any]]],
    workers: int = 1,
) -> list[dict[str, Any]]:
    """Answer every item, reusing cached rows whose prompt hash still matches.

    A cached row is trusted for the model's text only: its code and abstention must be what
    `parse_ncm` reads in its `raw_text`, or `CachedAnswerMismatch` is raised before any call.
    """
    cached: dict[str, dict[str, Any]] = {}
    if cache_path.exists():
        for line in cache_path.read_text("utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                cached[row["sha256"]] = row
    prompts = {it["sha256"]: build_prompt(it) for it in items}
    hashes = {key: prompt_sha256(text) for key, text in prompts.items()}
    cached = {k: v for k, v in cached.items() if v["prompt_sha256"] == hashes.get(k)}
    for it in items:
        row = cached.get(it["sha256"])
        if row is not None and (row["predicted_ncm_8"], row["abstained"]) != parse_ncm(
            row["raw_text"]
        ):
            raise CachedAnswerMismatch(
                f"{cache_path.name}: the stored answer of {row['ruling_id']} differs from what "
                "this tree reads in the model's text"
            )
    pending = [it for it in items if it["sha256"] not in cached]
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    def answer(it: dict[str, Any]) -> dict[str, Any]:
        text, meta = completion_fn(SYSTEM_PROMPT, prompts[it["sha256"]])
        ncm, abstained = parse_ncm(text)
        return {
            "sha256": it["sha256"],
            "ruling_id": it["ruling_id"],
            "prompt_sha256": hashes[it["sha256"]],
            "predicted_ncm_8": ncm,
            "abstained": abstained,
            "raw_text": text,
            "finish_reason": meta.get("finish_reason"),
            "list_cost_usd": meta.get("list_cost_usd"),
            # Provider model string, response id, timestamps and hashes (harness/provenance.py);
            # null when the completion function reports none.
            "provenance": meta.get("provenance"),
        }

    with (
        cache_path.open("a", encoding="utf-8") as fh,
        ThreadPoolExecutor(max_workers=max(1, workers)) as pool,
    ):
        for row in pool.map(answer, pending):
            cached[row["sha256"]] = row
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
    return [cached[it["sha256"]] for it in items]


def score(items: Sequence[dict[str, Any]], answers: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Prefix agreement at each level, overall and per contamination stratum, clustered CIs."""
    by_key = {a["sha256"]: a for a in answers}
    groups: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    for it in items:
        ans = by_key[it["sha256"]]
        groups["all"].append((it, ans))
        groups[it["contamination_tag"]].append((it, ans))
    out: dict[str, Any] = {}
    for name, pairs in groups.items():
        clusters = [cluster_of(it) for it, _ in pairs]
        block: dict[str, Any] = {
            "n_items": len(pairs),
            "n_unparseable": sum(a["predicted_ncm_8"] is None for _, a in pairs),
            "abstain_rate": round(sum(a["abstained"] for _, a in pairs) / len(pairs), 4),
        }
        for level, width in LEVELS.items():
            hits = [
                float((a["predicted_ncm_8"] or "")[:width] == it["ncm_8"][:width])
                for it, a in pairs
            ]
            boot = cluster_bootstrap_mean(hits, clusters)
            block[level] = {k: round(boot[k], 4) for k in ("mean", "ci_low", "ci_high")}
        out[name] = block
    return out
