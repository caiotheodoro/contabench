"""Leakage probe (Guard G-b): decision-content overlap across splits; rendered MinHash is reported."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence

from contabench.schema import TaskInstance

_LARGE_PRIME = (1 << 61) - 1


def _shingles(text: str, k: int = 3) -> set[str]:
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    if len(tokens) < k:
        return {" ".join(tokens)} if tokens else set()
    return {" ".join(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def _hash_shingle(shingle: str, seed: int) -> int:
    digest = hashlib.blake2b(f"{seed}:{shingle}".encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big") % _LARGE_PRIME


def minhash_signature(text: str, num_perm: int = 64) -> tuple[int, ...]:
    """Deterministic MinHash signature over 3-word shingles."""
    sh = _shingles(text)
    if not sh:
        return (0,) * num_perm
    return tuple(min(_hash_shingle(s, p) for s in sh) for p in range(num_perm))


def approx_jaccard(sig_a: tuple[int, ...], sig_b: tuple[int, ...]) -> float:
    matches = sum(1 for a, b in zip(sig_a, sig_b, strict=True) if a == b)
    return matches / len(sig_a)


def exact_jaccard(text_a: str, text_b: str) -> float:
    sa, sb = _shingles(text_a), _shingles(text_b)
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


_IDENTIFIER_KEYS = frozenset({"entity", "cnpj", "cnpj_prestador", "lot_code", "pair_id", "variant"})
_MONEY = re.compile(r"^-?\d+(\.\d+)?$")


def _decision_tuple(item: TaskInstance, drop_amounts: bool = False) -> str:
    """Everything that determines the gold answer, without names and document identifiers."""
    facts = {k: v for k, v in item.facts.items() if k not in _IDENTIFIER_KEYS}
    if drop_amounts:
        facts = {k: v for k, v in facts.items() if not (isinstance(v, str) and _MONEY.match(v))}
    schedule = item.rate_schedule.schedule_id if item.rate_schedule else None
    payload = json.dumps(
        {"family": item.family, "as_of": item.as_of.isoformat(), "s": schedule, "f": facts},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def run_leak_probe(
    train_or_dev: Sequence[TaskInstance],
    test_items: Sequence[TaskInstance],
    max_jaccard_threshold: float = 0.50,
    num_perm: int = 64,
) -> dict[str, float | int | bool | dict[str, int]]:
    """Guard G-b: no test item repeats the decision-relevant content of a dev/calibration item.

    Gated: zero signature overlap and zero overlap of the decision tuple (family, date, rate
    schedule, every fact except names and document identifiers).
    Reported, not gated: the share of test items whose non-monetary configuration also occurs
    in dev/calibration, and MinHash similarity of the rendered prompts. Prompts share one
    template, so rendered-text similarity is high by construction and says nothing about leakage.
    """
    dev_hashes = {it.signature_sha256 for it in train_or_dev}
    exact_overlap = len(dev_hashes & {it.signature_sha256 for it in test_items})

    dev_tuples = {_decision_tuple(it) for it in train_or_dev}
    dev_configs = {_decision_tuple(it, drop_amounts=True) for it in train_or_dev}
    tuple_hits: dict[str, int] = {}
    config_hits = 0
    for it in test_items:
        if _decision_tuple(it) in dev_tuples:
            tuple_hits[it.family] = tuple_hits.get(it.family, 0) + 1
        if _decision_tuple(it, drop_amounts=True) in dev_configs:
            config_hits += 1

    by_fam_dev: dict[str, list[tuple[int, ...]]] = {}
    for it in train_or_dev:
        by_fam_dev.setdefault(it.family, []).append(minhash_signature(it.prompt_pt, num_perm))
    max_minhash = 0.0
    rendered_near = 0
    for it in test_items:
        candidates = by_fam_dev.get(it.family, [])
        if not candidates:
            continue
        t_sig = minhash_signature(it.prompt_pt, num_perm)
        best = max(approx_jaccard(t_sig, c_sig) for c_sig in candidates)
        max_minhash = max(max_minhash, best)
        if best >= max_jaccard_threshold:
            rendered_near += 1

    violations = sum(tuple_hits.values())
    n_test = len(test_items)
    return {
        "n_dev": len(train_or_dev),
        "n_test": n_test,
        "exact_sha256_overlap": exact_overlap,
        "decision_tuple_overlap": violations,
        "decision_tuple_overlap_by_family": dict(sorted(tuple_hits.items())),
        "violations": violations,
        "structural_config_overlap_rate": round(config_hits / n_test, 4) if n_test else 0.0,
        "rendered_minhash_max": round(max_minhash, 4),
        "rendered_minhash_share_at_or_above_threshold": round(rendered_near / n_test, 4)
        if n_test
        else 0.0,
        "threshold": max_jaccard_threshold,
        "passed": (exact_overlap == 0) and (violations == 0),
    }
