"""Contamination and near-duplicate leakage probes (Guard G-b: SHA-256 + MinHash < 0.50)."""

from __future__ import annotations

import hashlib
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


def _canonical_fact_text(item: TaskInstance) -> str:
    """Serialize rendered prompt + entity/value tokens for surface-form leakage checks."""
    val_tokens = " ".join(str(v) for _, v in sorted(item.facts.items()))
    return f"{item.prompt_pt} {val_tokens}"


def run_leak_probe(
    train_or_dev: Sequence[TaskInstance],
    test_items: Sequence[TaskInstance],
    max_jaccard_threshold: float = 0.50,
    num_perm: int = 64,
) -> dict[str, float | int | bool]:
    """Verify Guard G-b: 0 exact SHA-256 overlaps and max MinHash Jaccard < threshold."""
    dev_hashes = {it.signature_sha256 for it in train_or_dev}
    test_hashes = {it.signature_sha256 for it in test_items}
    exact_overlap = len(dev_hashes & test_hashes)

    # Compare within same family for fast O(N_f^2) worst-case bound
    by_fam_dev: dict[str, list[tuple[str, tuple[int, ...]]]] = {}
    for it in train_or_dev:
        txt = _canonical_fact_text(it)
        by_fam_dev.setdefault(it.family, []).append((txt, minhash_signature(txt, num_perm)))

    max_minhash = 0.0
    max_exact_j = 0.0
    violations = 0
    for it in test_items:
        candidates = by_fam_dev.get(it.family, [])
        if not candidates:
            continue
        t_txt = _canonical_fact_text(it)
        t_sig = minhash_signature(t_txt, num_perm)
        best_mh = max(approx_jaccard(t_sig, c_sig) for _, c_sig in candidates)
        if best_mh > max_minhash:
            max_minhash = best_mh
        if best_mh >= max_jaccard_threshold:
            # Verify with exact Jaccard to avoid MinHash hash collision false positives
            best_ex = max(exact_jaccard(t_txt, c_txt) for c_txt, _ in candidates)
            if best_ex > max_exact_j:
                max_exact_j = best_ex
            if best_ex >= max_jaccard_threshold:
                violations += 1

    passed = (exact_overlap == 0) and (violations == 0)
    return {
        "n_dev": len(train_or_dev),
        "n_test": len(test_items),
        "exact_sha256_overlap": exact_overlap,
        "max_minhash_jaccard": round(max_minhash, 4),
        "max_verified_exact_jaccard": round(max_exact_j, 4),
        "threshold": max_jaccard_threshold,
        "violations": violations,
        "passed": passed,
    }
