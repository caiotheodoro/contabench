"""Determinism, and the gated counts of Guard G-b between `dev` and `val_cal`."""

from contabench.audit.contamination import run_leak_probe
from contabench.generators.suite import generate_full_split


def test_generator_byte_identical_determinism() -> None:
    items_a, traj_a = generate_full_split("dev", seed=42, n_per_family=25)
    items_b, traj_b = generate_full_split("dev", seed=42, n_per_family=25)
    assert [it.model_dump_json() for it in items_a] == [it.model_dump_json() for it in items_b]
    assert [tr.model_dump_json() for tr in traj_a] == [tr.model_dump_json() for tr in traj_b]


def test_guard_gb_counts_between_dev_and_val_cal_without_building_test_frozen() -> None:
    """The gated counts of G-b on the two splits anyone may build (DECISIONS.md D058).

    Until D058 this test built `test_frozen` at seed 999. It no longer does: the count against
    the confirmatory split is `make leak-probe`, which needs an authorizing entry and records
    the access. What is asserted here says nothing about `test_frozen`.
    """
    dev_items, _ = generate_full_split("dev", seed=42, n_per_family=40)
    cal_items, _ = generate_full_split("val_cal", seed=137, n_per_family=40)
    report = run_leak_probe(dev_items, cal_items, max_jaccard_threshold=0.50, num_perm=2)
    assert report["exact_sha256_overlap"] == 0
    assert report["violations"] == 0
    assert report["passed"] is True
