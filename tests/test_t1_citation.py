"""The committed record of the T1 citation fix (D044) describes this tree.

`data/manifests/t1_citation_gold_diff.json` is written by `scripts/gold_snapshot_diff.py`. The
entry in `DECISIONS.md` quotes it, so it has to stay true: the items it names are the T1 items
dated before the LC 214 reductions take effect, no amount and no prompt moved, and the rule counts
are the ones the generator produces now.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from contabench.generators.suite import generate_full_split
from contabench.rules.registry import DEFAULT_REGISTRY

ARTIFACT = Path(__file__).resolve().parents[1] / "data" / "manifests" / "t1_citation_gold_diff.json"
REMOVED = "LC214_REDUCED_RATES_ANNEXES"


def test_t1_citation_diff_matches_the_generator() -> None:
    diff = json.loads(ARTIFACT.read_text("utf-8"))
    assert diff["splits"] == ["dev", "val_cal"]
    starts = DEFAULT_REGISTRY.get(REMOVED).valid_from
    early = [
        it
        for split in diff["splits"]
        for it in generate_full_split(split=split, n_per_family=diff["n_per_family"])[0]
        if it.family == "T1_ncm_rgi" and it.as_of < starts
    ]
    assert early, "no T1 item is dated before the reductions; the record would be vacuous"
    assert diff["gold_changed_task_ids"] == sorted(it.task_id for it in early)
    assert diff["gold_changed"]["n"] == len(early)
    by_cell = Counter(f"{it.split}|{it.family}|{it.as_of.isoformat()}" for it in early)
    assert diff["gold_changed"]["by_split_family_date"] == dict(sorted(by_cell.items()))

    assert diff["primary_tax_changed"]["n"] == 0
    assert diff["prompt_changed"]["n"] == 0
    assert diff["statute_context_changed"] == []
    assert diff["task_ids_added_or_removed"] == []

    removed = Counter(f"{it.family}|{it.as_of.isoformat()}|{REMOVED}" for it in early)
    assert diff["rules_removed_from_proofs"] == dict(removed)
    # A rule counts as added only where the item did not cite it before; NCM_RGI_SH was step one.
    added = Counter(
        rule for it in early for rule in {s.rule_id for s in it.proof_dag} - {"NCM_RGI_SH", REMOVED}
    )
    assert diff["rules_added_to_proofs"] == dict(sorted(added.items()))
    assert all(REMOVED not in {s.rule_id for s in it.proof_dag} for it in early)
