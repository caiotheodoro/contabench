"""Pure-Python deterministic BM25 statute retriever for Arm 1a (Realistic Statute RAG)."""

from __future__ import annotations

import math
import re
from datetime import date

from contabench.rules.registry import DEFAULT_REGISTRY, RuleRegistry

_TOKEN_RE = re.compile(r"[a-zà-ÿ0-9_]+", re.IGNORECASE)


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text) if len(t) > 1]


class StatuteBM25:
    """Deterministic Okapi BM25 retriever over bi-temporal statutory rules."""

    def __init__(
        self,
        registry: RuleRegistry = DEFAULT_REGISTRY,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.registry = registry
        self.k1 = k1
        self.b = b
        self._docs: list[tuple[str, str, list[str]]] = []
        for rule in registry.all_rules():
            rendered = f"[{rule.rule_id}] ({rule.citation}) vigência {rule.valid_from}..{rule.valid_to or 'atual'}: {rule.summary}"
            self._docs.append((rule.rule_id, rendered, _tokenize(rendered)))
        self._n = len(self._docs)
        self._avgdl = sum(len(toks) for _, _, toks in self._docs) / max(1, self._n)
        self._df: dict[str, int] = {}
        for _, _, toks in self._docs:
            for term in set(toks):
                self._df[term] = self._df.get(term, 0) + 1

    def retrieve(
        self,
        query: str,
        top_k: int = 4,
        as_of: date | None = None,
    ) -> list[str]:
        """Retrieve top_k formatted statutory provisions (optionally filtered by as_of validity)."""
        q_tokens = _tokenize(query)
        scored: list[tuple[float, str, str]] = []
        for rule_id, rendered, doc_toks in self._docs:
            if as_of is not None and not self.registry.is_active(rule_id, as_of=as_of):
                continue
            dl = len(doc_toks)
            tf_map: dict[str, int] = {}
            for t in doc_toks:
                tf_map[t] = tf_map.get(t, 0) + 1
            score = 0.0
            for qt in q_tokens:
                tf = tf_map.get(qt, 0)
                if tf == 0:
                    continue
                df = self._df.get(qt, 0)
                idf = math.log(1.0 + (self._n - df + 0.5) / (df + 0.5))
                denom = tf + self.k1 * (1.0 - self.b + self.b * dl / max(1.0, self._avgdl))
                score += idf * (tf * (self.k1 + 1.0) / denom)
            scored.append((score, rule_id, rendered))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [rendered for _, _, rendered in scored[:top_k]]
