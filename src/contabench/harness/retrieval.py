"""Arm 1a retrieval contract: BM25 over the committed statute text, blind to the item.

The retriever is a pure function of three things: the query text, the bytes of
`data/statutes/corpus.json` and `RetrievalConfig`. It does not read the item's `as_of`, family,
facts, gold or proof. It never filters by validity date: choosing which provision is in force is
the task, and a harness that drops repealed or future text has answered it. It prints no rule
id, so the model is not handed the identifiers the proof is scored on.

The pool is every excerpt of the corpus, for every family, each excerpt once. Excerpts are cut
into chunks of whole lines. Scores are computed in `Decimal` at a fixed precision, natural
logarithm included, so the ranking does not depend on the platform's `libm`; ties are broken by
chunk id. Rule ids appear in this module only in `retrieval_diagnostics`, which runs without a
model and reports how often the excerpts of an item's gold rules were retrieved.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from decimal import Context, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from contabench.rules.statute_corpus import CORPUS_PATH
from contabench.schema import TaskInstance

RETRIEVAL_CONTRACT_VERSION = 1

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_CTX = Context(prec=28)
_SCORE_Q = Decimal("0.000001")

CONTEXT_HEADER = (
    "TRECHOS RECUPERADOS (busca BM25 automática sobre texto compilado do Planalto; a busca não "
    "considera a data de referência, pode omitir dispositivos aplicáveis e pode trazer "
    "dispositivos revogados, futuros ou alheios ao caso):"
)


@dataclass(frozen=True)
class RetrievalConfig:
    """Every free parameter of Arm 1a. None was tuned on model output: no model has run."""

    contract_version: int = RETRIEVAL_CONTRACT_VERSION
    k1: str = "1.5"
    b: str = "0.75"
    top_k: int = 8
    chunk_max_chars: int = 1200
    min_token_chars: int = 2
    tokenizer: str = "nfkd_strip_accents_lower_alnum"
    query: str = "item.prompt_pt"
    validity_filter: str = "none"
    rule_ids_in_context: bool = False


DEFAULT_CONFIG = RetrievalConfig()


def tokenize(text: str, min_chars: int = DEFAULT_CONFIG.min_token_chars) -> list[str]:
    """Lower-case, strip accents, keep runs of letters and digits. No stemming, no stop list."""
    folded = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return [t for t in _TOKEN_RE.findall(plain) if len(t) >= min_chars]


@dataclass(frozen=True)
class Chunk:
    chunk_id: str  # first 12 hex of the excerpt's SHA-256, then the part number
    excerpt_sha256: str
    source: str
    locator: str
    part: int
    n_parts: int
    text: str

    def render(self) -> str:
        where = f" (parte {self.part} de {self.n_parts})" if self.n_parts > 1 else ""
        return f"-- {self.locator}{where} --\n{self.text}"


def _split_long_line(line: str, limit: int) -> list[str]:
    out: list[str] = []
    current = ""
    for word in line.split(" "):
        while len(word) > limit:
            if current:
                out.append(current)
                current = ""
            out.append(word[:limit])
            word = word[limit:]
        candidate = f"{current} {word}" if current else word
        if len(candidate) > limit:
            out.append(current)
            current = word
        else:
            current = candidate
    if current:
        out.append(current)
    return out


def chunk_text(text: str, limit: int) -> list[str]:
    """Pack whole lines into chunks of at most `limit` characters; split a longer line at spaces."""
    lines: list[str] = []
    for line in text.split("\n"):
        if not line.strip():
            continue
        lines.extend([line] if len(line) <= limit else _split_long_line(line, limit))
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for line in lines:
        extra = len(line) + (1 if current else 0)
        if current and size + extra > limit:
            chunks.append("\n".join(current))
            current, size = [line], len(line)
        else:
            current.append(line)
            size += extra
    if current:
        chunks.append("\n".join(current))
    return chunks


@dataclass(frozen=True)
class Retrieved:
    """What one query got: the chunks in rank order and the text that goes into the prompt."""

    query_sha256: str
    chunk_ids: tuple[str, ...]
    scores: tuple[str, ...]
    context: str

    @property
    def context_sha256(self) -> str:
        return hashlib.sha256(self.context.encode("utf-8")).hexdigest()

    def record(self) -> dict[str, Any]:
        return {
            "query_sha256": self.query_sha256,
            "chunk_ids": list(self.chunk_ids),
            "scores": list(self.scores),
            "context_sha256": self.context_sha256,
        }


class StatuteRetriever:
    """Deterministic Okapi BM25 over the chunks of one statute corpus."""

    def __init__(
        self, corpus: dict[str, Any] | None = None, config: RetrievalConfig = DEFAULT_CONFIG
    ) -> None:
        if corpus is None:
            raw = CORPUS_PATH.read_bytes()
            corpus = json.loads(raw.decode("utf-8"))
            self.corpus_sha256 = hashlib.sha256(raw).hexdigest()
        else:
            canonical = json.dumps(corpus, ensure_ascii=False, sort_keys=True).encode("utf-8")
            self.corpus_sha256 = hashlib.sha256(canonical).hexdigest()
        self.config = config
        # Diagnostic only: which rule ids (or family annex sets) list each excerpt.
        self.excerpt_owners: dict[str, set[str]] = {}
        excerpts: dict[str, dict[str, Any]] = {}

        def add(ex: dict[str, Any], owner: str) -> None:
            first = excerpts.setdefault(ex["sha256"], ex)
            # One text under two locators would make the heading shown to the model depend on
            # the order of the corpus keys, which `corpus_sha256` of a passed corpus ignores.
            if (first["source"], first["locator"]) != (ex["source"], ex["locator"]):
                raise ValueError(f"one excerpt text under two locators: {ex['locator']}")
            self.excerpt_owners.setdefault(ex["sha256"], set()).add(owner)

        for rule_id, listed in corpus["excerpts"].items():
            for ex in listed:
                add(ex, rule_id)
        for family, listed in corpus.get("family_extras", {}).items():
            for ex in listed:
                add(ex, f"extras:{family}")

        self.chunks: list[Chunk] = []
        for sha in sorted(excerpts):
            ex = excerpts[sha]
            if hashlib.sha256(ex["text"].encode("utf-8")).hexdigest() != sha:
                raise ValueError(f"excerpt text does not match its sha256: {ex['locator']}")
            parts = chunk_text(ex["text"], config.chunk_max_chars)
            for i, part in enumerate(parts, start=1):
                self.chunks.append(
                    Chunk(
                        f"{sha[:12]}:{i:03d}", sha, ex["source"], ex["locator"], i, len(parts), part
                    )
                )
        ids = [c.chunk_id for c in self.chunks]
        if len(set(ids)) != len(ids):
            raise ValueError("chunk ids collide")
        self.by_id = {c.chunk_id: c for c in self.chunks}
        self._index()

    def _index(self) -> None:
        cfg = self.config
        k1, b = Decimal(cfg.k1), Decimal(cfg.b)
        half = Decimal("0.5")
        docs = [tokenize(f"{c.locator}\n{c.text}", cfg.min_token_chars) for c in self.chunks]
        n = len(docs)
        total = sum(len(d) for d in docs)
        df: dict[str, int] = {}
        for toks in docs:
            for term in set(toks):
                df[term] = df.get(term, 0) + 1
        idf = {
            term: _CTX.ln(_CTX.add(1, _CTX.divide(n - Decimal(d) + half, Decimal(d) + half)))
            for term, d in df.items()
        }
        # weight[term] = [(chunk index, score contribution)], ascending by chunk index.
        self._weights: dict[str, list[tuple[int, Decimal]]] = {}
        for i, toks in enumerate(docs):
            tf: dict[str, int] = {}
            for t in toks:
                tf[t] = tf.get(t, 0) + 1
            # dl / avgdl = len * n / total
            norm = _CTX.add(
                1 - b, _CTX.divide(_CTX.multiply(b, Decimal(len(toks) * n)), Decimal(total))
            )
            for term in sorted(tf):
                f = Decimal(tf[term])
                part = _CTX.divide(_CTX.multiply(f, k1 + 1), _CTX.add(f, _CTX.multiply(k1, norm)))
                self._weights.setdefault(term, []).append((i, _CTX.multiply(idf[term], part)))

    @property
    def config_sha256(self) -> str:
        """Identity of everything a retrieval depends on besides the query."""
        payload = {"config": asdict(self.config), "corpus_sha256": self.corpus_sha256}
        blob = json.dumps(payload, sort_keys=True).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()

    def retrieve(self, query: str) -> Retrieved:
        """Top-k chunks for the query. Each distinct query term counts once."""
        scores: dict[int, Decimal] = {}
        for term in sorted(set(tokenize(query, self.config.min_token_chars))):
            for i, w in self._weights.get(term, ()):
                scores[i] = _CTX.add(scores.get(i, Decimal(0)), w)
        ranked = sorted(
            ((s.quantize(_SCORE_Q), self.chunks[i].chunk_id) for i, s in scores.items()),
            key=lambda pair: (-pair[0], pair[1]),
        )[: self.config.top_k]
        body = "\n\n".join(self.by_id[cid].render() for _, cid in ranked)
        return Retrieved(
            query_sha256=hashlib.sha256(query.encode("utf-8")).hexdigest(),
            chunk_ids=tuple(cid for _, cid in ranked),
            scores=tuple(str(s) for s, _ in ranked),
            context=f"{CONTEXT_HEADER}\n{body}" if ranked else f"{CONTEXT_HEADER}\n(nenhum trecho)",
        )

    def for_item(self, item: TaskInstance) -> Retrieved:
        """The only place an item meets the retriever: its prompt text is the query."""
        return self.retrieve(item.prompt_pt)


@lru_cache(maxsize=1)
def default_retriever() -> StatuteRetriever:
    return StatuteRetriever()


# --------------------------------------------------------------------------------------------
# Retrieval log: a cache that is checked, never trusted
# --------------------------------------------------------------------------------------------


class RetrievalLogMismatch(Exception):
    """A logged retrieval differs from what this tree retrieves for the same query."""


def retrieval_log_rows(
    retriever: StatuteRetriever, items: Sequence[TaskInstance]
) -> list[dict[str, Any]]:
    return [
        {
            "task_id": it.task_id,
            "config_sha256": retriever.config_sha256,
            **retriever.for_item(it).record(),
        }
        for it in items
    ]


def write_retrieval_log(
    path: Path, retriever: StatuteRetriever, items: Sequence[TaskInstance]
) -> str:
    """Write one JSON line per item, in item order; return the file's SHA-256."""
    text = "".join(
        json.dumps(row, sort_keys=True) + "\n" for row in retrieval_log_rows(retriever, items)
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_retrieval_log(
    path: Path, retriever: StatuteRetriever, items: Sequence[TaskInstance]
) -> int:
    """Recompute every logged retrieval; raise on the first difference. Returns rows checked."""
    logged = [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]
    current = retrieval_log_rows(retriever, items)
    if len(logged) != len(current):
        raise RetrievalLogMismatch(f"{path.name}: {len(logged)} rows logged, {len(current)} items")
    for old, new in zip(logged, current, strict=True):
        if old != new:
            raise RetrievalLogMismatch(
                f"{path.name}: retrieval for {new['task_id']} differs from the log"
            )
    return len(current)


# --------------------------------------------------------------------------------------------
# Diagnostics: computed with no model
# --------------------------------------------------------------------------------------------


def gold_rule_hits(retriever: StatuteRetriever, item: TaskInstance) -> tuple[int, int]:
    """(gold rules with text in the corpus, how many of them had an excerpt retrieved).

    A rule counts as hit when at least one retrieved chunk is cut from an excerpt the corpus
    lists under that rule. This is excerpt-level: the chunk retrieved need not be the paragraph
    the proof step applies.
    """
    got = retriever.for_item(item)
    owners: set[str] = set()
    for cid in got.chunk_ids:
        owners |= retriever.excerpt_owners[retriever.by_id[cid].excerpt_sha256]
    known = {o for group in retriever.excerpt_owners.values() for o in group}
    gold = sorted({s.rule_id for s in item.proof_dag} & known)
    return len(gold), sum(1 for rule_id in gold if rule_id in owners)


def retrieval_diagnostics(
    retriever: StatuteRetriever, items: Sequence[TaskInstance]
) -> dict[str, Any]:
    """Counts per family and per year. Integers only, so no rounding enters a committed file."""

    def empty() -> dict[str, int]:
        return {
            "n_items": 0,
            "gold_rules_with_text": 0,
            "gold_rules_retrieved": 0,
            "items_all_gold_rules_retrieved": 0,
            "items_no_gold_rule_retrieved": 0,
            "items_without_gold_rule_text": 0,
        }

    by_family: dict[str, dict[str, int]] = {}
    by_year: dict[str, dict[str, int]] = {}
    contexts: dict[str, set[str]] = {}
    chars: dict[str, list[int]] = {}
    for it in items:
        n_gold, n_hit = gold_rule_hits(retriever, it)
        got = retriever.for_item(it)
        contexts.setdefault(it.family, set()).add(got.context_sha256)
        chars.setdefault(it.family, []).append(len(got.context))
        for table, key in ((by_family, it.family), (by_year, str(it.as_of.year))):
            row = table.setdefault(key, empty())
            row["n_items"] += 1
            row["gold_rules_with_text"] += n_gold
            row["gold_rules_retrieved"] += n_hit
            if n_gold == 0:
                row["items_without_gold_rule_text"] += 1
            elif n_hit == n_gold:
                row["items_all_gold_rules_retrieved"] += 1
            elif n_hit == 0:
                row["items_no_gold_rule_retrieved"] += 1
    for family, row in by_family.items():
        row["n_distinct_contexts"] = len(contexts[family])
        row["context_chars_min"] = min(chars[family])
        row["context_chars_max"] = max(chars[family])
    return {
        "by_family": dict(sorted(by_family.items())),
        "by_as_of_year": dict(sorted(by_year.items())),
    }
