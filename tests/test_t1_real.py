"""T1-Real sampling is deterministic and leak-free; scoring is prefix agreement."""

from __future__ import annotations

from contabench.eval import t1_real


def test_items_never_state_a_code_and_strata_are_disjoint_clusters() -> None:
    items = t1_real.sample_items("dev", 40, seed=0)
    assert items == t1_real.sample_items("dev", 40, seed=0)
    assert {it["contamination_tag"] for it in items} == {"public_pre_cutoff", "post_cutoff_real"}
    assert all(it["ruling_year"] >= t1_real.MIN_YEAR for it in items)
    assert all(not t1_real._GIVES_ANSWER.search(it["ementa"]) for it in items)
    clusters = [t1_real.cluster_of(it) for it in items]
    assert len(clusters) == len(set(clusters))


def test_splits_partition_the_rulings() -> None:
    rows = t1_real.load_rulings()
    seen = {s: {r["sha256"] for r in rows if t1_real.split_of(r) == s} for s in t1_real.SPLITS}
    assert sum(len(v) for v in seen.values()) == len({r["sha256"] for r in rows})
    assert all(seen[s] for s in t1_real.SPLITS)


def test_parse_and_score_levels() -> None:
    assert t1_real.parse_ncm('{"ncm_8": "0402.21.10", "abstain": false}') == ("04022110", False)
    assert t1_real.parse_ncm("sem json") == (None, False)
    assert t1_real.parse_ncm('{"ncm_8": "0402", "abstain": true}') == (None, True)
    items = [
        {"sha256": "a", "ncm_8": "04022110", "ementa": "Leite", "contamination_tag": "x"},
        {"sha256": "b", "ncm_8": "84713012", "ementa": "Máquina", "contamination_tag": "x"},
    ]
    answers = [
        {"sha256": "a", "predicted_ncm_8": "04022190", "abstained": False},
        {"sha256": "b", "predicted_ncm_8": None, "abstained": False},
    ]
    block = t1_real.score(items, answers)["all"]
    assert block["subheading_6"]["mean"] == 0.5
    assert block["ncm_8"]["mean"] == 0.0
    assert block["n_unparseable"] == 1


def test_run_reuses_cache_only_for_the_same_prompt(tmp_path) -> None:
    items = t1_real.sample_items("dev", 2, seed=0)
    calls: list[str] = []

    def fake(system_prompt: str, user_prompt: str) -> tuple[str, dict]:
        calls.append(user_prompt)
        return '{"ncm_8": "00000000", "abstain": false}', {"finish_reason": "stop"}

    path = tmp_path / "cache.jsonl"
    first = t1_real.run(items, path, fake)
    second = t1_real.run(items, path, fake)
    assert len(calls) == len(items) and first == second
