"""Determinism and Guard G-b leakage tests (SHA-256 + MinHash Jaccard < 0.50)."""

from contabench.audit.contamination import run_leak_probe
from contabench.generators.suite import generate_full_split


def test_generator_byte_identical_determinism() -> None:
    items_a, traj_a = generate_full_split("dev", seed=42, n_per_family=25)
    items_b, traj_b = generate_full_split("dev", seed=42, n_per_family=25)
    assert [it.model_dump_json() for it in items_a] == [it.model_dump_json() for it in items_b]
    assert [tr.model_dump_json() for tr in traj_a] == [tr.model_dump_json() for tr in traj_b]


def test_guard_gb_zero_overlap_and_minhash_below_half() -> None:
    dev_items, _ = generate_full_split("dev", seed=42, n_per_family=40)
    cal_items, _ = generate_full_split("val_cal", seed=137, n_per_family=40)
    test_items, _ = generate_full_split("test_frozen", seed=999, n_per_family=40)
    report = run_leak_probe(dev_items + cal_items, test_items, max_jaccard_threshold=0.50)
    assert report["exact_sha256_overlap"] == 0
    assert report["violations"] == 0
    assert report["passed"] is True
