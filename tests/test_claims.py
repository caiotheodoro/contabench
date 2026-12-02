"""Number-provenance gate: every numeric claim in README.md must match MEASUREMENT_CARD.json."""

from __future__ import annotations

import json
from pathlib import Path

from contabench.harness.floors import STALE_DATE

ROOT = Path(__file__).resolve().parents[1]


FLOOR_HEADING = "## Verified Dev Floors"
T1_REAL_HEADING = "### T1-Real"
SELECTIVE_HEADING = "### Selective-Prediction Floors"
CEILING_ARM = "oracle_engine"


def _floor_labels(card: dict) -> dict[str, str]:
    """First cell of each floor row. The abstention cost is read from the source artifact."""
    raw = json.loads((ROOT / card["source_artifact"]).read_text(encoding="utf-8"))
    nev = raw["arms"]["always_abstain"]["profiles"]["audit_strict"]["nev"]
    cost = f"{float(nev['el_always_abstain_brl']):.0f}"
    labels = {arm: f"`{arm}`" for arm in card["arms"]}
    labels[CEILING_ARM] += " *(ceiling)*"
    labels["stale_law"] += f" *({STALE_DATE.year} law floor)*"
    labels["always_abstain"] += " *($c_{\\text{CPA}}=\\text{R\\$ " + cost + "}$)*"
    return labels


def _section(readme: str, heading: str) -> str:
    """From the heading line to the next heading of any level (or the next rule)."""
    start = readme.index(heading)
    ends = [readme.find(mark, start + len(heading)) for mark in ("\n## ", "\n### ", "\n---")]
    ends = [end for end in ends if end != -1]
    return readme[start : min(ends)] if ends else readme[start:]


def _table_rows(section: str) -> list[list[str]]:
    """Cells of every table row whose first cell starts with a backtick (data rows)."""
    rows = []
    for line in section.splitlines():
        if line.startswith("| `"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows


def _optional(value: float | None, digits: int) -> str:
    return "`n/a`" if value is None else f"`{value:.{digits}f}`"


def floor_table_problems(readme: str, card: dict) -> list[str]:
    """Why the README floor section is not `MEASUREMENT_CARD.json`; empty when it is.

    Every cell of every row is compared in its own column, the heading carries the split, seed
    and counts, the DEFF sentence carries the range over the floors, and the table has a row
    for each arm of the card and for nothing else.
    """
    problems = []
    section = _section(readme, FLOOR_HEADING)
    heading = (
        f"{FLOOR_HEADING} (`split={card['split']}`, `seed={card['seed']}`, "
        f"`n={card['n_items']}` items, `{card['n_trajectories']}` 5-date trajectories)"
    )
    if section.splitlines()[0] != heading:
        problems.append(f"floor heading is not: {heading}")
    rows = {row[0].split("`")[1]: row for row in _table_rows(section)}
    if len(rows) != len(_table_rows(section)):
        problems.append("an arm has more than one floor row")
    for arm in sorted(set(rows) - set(card["arms"])):
        problems.append(f"README floor row has no arm in the card: {arm}")
    labels = _floor_labels(card)
    for arm, metrics in card["arms"].items():
        if arm not in rows:
            problems.append(f"README has no row for arm {arm}")
            continue
        era = metrics["t7_era_held_null"]
        expected = [
            f"`{metrics['exact_accuracy']:.4f}`",
            f"`{metrics['citation_dag_f1']:.4f}`",
            f"`{metrics['efl_bps_audit_strict']:.2f}`",
            f"`[{metrics['efl_bps_ci_low']:.2f}, {metrics['efl_bps_ci_high']:.2f}]`",
            f"`{metrics['deff']:.3f}`",
            f"`{metrics['t7_slp_rate']:.4f}`",
            f"`{metrics['t7_ffo_rate']:.4f}`",
            _optional(era["flip_rate"], 4),
            f"`{era['item_accuracy']:.4f}`",
        ]
        expected.insert(0, labels[arm])
        if rows[arm] != expected:
            problems.append(f"README row for {arm} is {rows[arm]}, the card gives {expected}")
    deffs = [m["deff"] for arm, m in card["arms"].items() if arm != CEILING_ARM]
    sentence = f"(`DEFF = {min(deffs):.3f}` to `{max(deffs):.3f}`)"
    if sentence not in section:
        problems.append(f"DEFF range sentence is not: {sentence}")
    return problems


def _text_cell(value: str | None) -> str:
    return "`n/a`" if value is None else f"`{value}`"


def selective_table_problems(readme: str, card: dict) -> list[str]:
    """Why the README selective-prediction table is not the card's `selective` blocks.

    Every cell in its own column, the fee in the heading, a row for each arm of the card and
    for nothing else. The card is checked against its source artifact by
    `selective_card_problems`, so a figure here is traced to `results/dev_baselines.json`.
    """
    problems = []
    if SELECTIVE_HEADING not in readme:
        return ["README has no selective-prediction floor section"]
    section = _section(readme, SELECTIVE_HEADING)
    fees = {m["selective"]["cpa_cost_brl"] for m in card["arms"].values()}
    policies = {m["selective"]["policy"] for m in card["arms"].values()}
    if len(fees) != 1 or policies != {"as_answered"}:
        return [f"card arms differ in fee or policy: {sorted(fees)}, {sorted(policies)}"]
    heading = (
        f"{SELECTIVE_HEADING} (`audit_strict`, review fee R$ `{fees.pop()}`, answers as given)"
    )
    if section.splitlines()[0] != heading:
        problems.append(f"selective heading is not: {heading}")
    table = _table_rows(section)
    rows = {row[0].strip("`"): row for row in table}
    if len(rows) != len(table):
        problems.append("an arm has more than one selective row")
    for arm in sorted(set(rows) - set(card["arms"])):
        problems.append(f"README selective row has no arm in the card: {arm}")
    for arm, metrics in card["arms"].items():
        if arm not in rows:
            problems.append(f"README has no selective row for arm {arm}")
            continue
        block = metrics["selective"]
        expected = [
            f"`{arm}`",
            f"`{block['n_self_abstained']}`",
            f"`{block['nev_low_brl']}`",
            f"`{block['nev_high_brl']}`",
            "`yes`" if block["nev_identified"] else "`no`",
            f"`{block['n_answers_ranked']}`",
            _text_cell(block["aurc_bps"]),
            _text_cell(block["e_aurc_bps"]),
        ]
        if rows[arm] != expected:
            problems.append(f"selective row for {arm} is {rows[arm]}, the card gives {expected}")
    return problems


# Keys the scorer wrote before DECISIONS.md D068. One of them in a result artifact means the
# artifact was written by the deleted definition.
LEGACY_SELECTIVE_KEYS = frozenset(
    {"nev_brl", "floor_mean_brl", "policy_mean_brl", "never_abstain_mean_brl"}
)


def selective_card_problems(card: dict, raw: dict) -> list[str]:
    """Why the card's `selective` blocks are not the source artifact's; empty when they are.

    Also holds the source to the one definition: no key of the deleted scorer functions, a
    range that is a single value exactly when no answer abstained, and no arm above zero
    without the test saying so.
    """
    problems = []
    for arm, metrics in card["arms"].items():
        strict = raw["arms"][arm]["profiles"]["audit_strict"]
        nev, curve = strict["nev"], strict["selective"]
        expected = {
            "policy": nev["policy"],
            "cpa_cost_brl": nev["el_always_abstain_brl"],
            "n_self_abstained": nev["n_self_abstained"],
            "nev_low_brl": nev["nev_low_brl"],
            "nev_high_brl": nev["nev_high_brl"],
            "nev_identified": nev["nev_identified"],
            "n_answers_ranked": curve["n_answers"],
            "aurc_bps": curve["aurc"],
            "e_aurc_bps": curve["e_aurc"],
        }
        if metrics.get("selective") != expected:
            problems.append(f"card selective block of {arm} is not the source's")
        for name, block in raw["arms"][arm]["profiles"].items():
            legacy = sorted(LEGACY_SELECTIVE_KEYS & (set(block["nev"]) | set(block["selective"])))
            if legacy:
                problems.append(f"{arm}/{name} carries pre-D068 keys: {legacy}")
            one_value = block["nev"]["nev_low_brl"] == block["nev"]["nev_high_brl"]
            if block["nev"]["nev_identified"] != (block["nev"]["n_self_abstained"] == 0):
                problems.append(f"{arm}/{name}: nev_identified does not follow the abstentions")
            if block["nev"]["nev_identified"] and not one_value:
                problems.append(f"{arm}/{name}: an identified NEV has two values")
            if (
                block["selective"]["n_answers"] + block["nev"]["n_self_abstained"]
                != block["n_items"]
            ):
                problems.append(f"{arm}/{name}: ranked answers and abstentions do not add up")
    return problems


def t1_real_table_problems(readme: str, summaries: list[dict]) -> list[str]:
    """Why the README T1-Real table is not the committed summaries; empty when it is.

    Every cell in its own column, intervals included, and no row without a summary stratum.
    """
    problems = []
    rows = {
        tuple(c.strip("`") for c in row[:3]): row
        for row in _table_rows(_section(readme, T1_REAL_HEADING))
    }
    expected_keys = set()
    for summary in summaries:
        for stratum, block in summary["strata"].items():
            key = (summary["model_id"], summary["split"], stratum)
            expected_keys.add(key)
            if key not in rows:
                problems.append(f"README has no T1-Real row for {key}")
                continue
            expected = [f"`{block['n_items']}`", f"`{block['n_unparseable']}`"]
            for level in ("chapter_2", "heading_4", "subheading_6", "ncm_8"):
                cell = block[level]
                expected.append(
                    f"`{cell['mean']:.4f}` [{cell['ci_low']:.2f}, {cell['ci_high']:.2f}]"
                )
            if rows[key][3:] != expected:
                problems.append(f"T1-Real row {key} is {rows[key][3:]}, summaries give {expected}")
    for key in sorted(set(rows) - expected_keys):
        problems.append(f"README T1-Real row has no committed summary: {key}")
    return problems


def _card() -> dict:
    return json.loads((ROOT / "MEASUREMENT_CARD.json").read_text(encoding="utf-8"))


def _t1_real_summaries() -> list[dict]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((ROOT / "results" / "t1_real").glob("*_summary.json"))
    ]


def test_measurement_card_matches_results_and_readme() -> None:
    card = _card()  # a missing card is a failure: the README table is read from it
    source = ROOT / card["source_artifact"]
    assert source.exists(), f"Missing source artifact: {source}"
    raw = json.loads(source.read_text(encoding="utf-8"))
    assert card["n_items"] == raw["n_items"]
    assert card["split"] == raw["split"]
    for arm, metrics in card["arms"].items():
        expected_efl = raw["arms"][arm]["profiles"]["audit_strict"]["efl_bps"]["mean"]
        assert metrics["efl_bps_audit_strict"] == expected_efl
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert floor_table_problems(readme, card) == []
    assert selective_card_problems(card, raw) == []
    assert selective_table_problems(readme, card) == []


def test_selective_gate_catches_a_wrong_cell_a_missing_row_and_a_legacy_artifact() -> None:
    """Negative controls for the selective-prediction gate (DECISIONS.md D068), on planted data."""
    import copy

    card = _card()
    raw = json.loads((ROOT / card["source_artifact"]).read_text(encoding="utf-8"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = _section(readme, SELECTIVE_HEADING)
    row = next(ln for ln in section.splitlines() if ln.startswith("| `always_abstain`"))

    # The figure the scorer reported before D068: NEV of always_abstain as the single value 0.
    old_reading = row.replace("`-150.0000`", "`0.0000`").replace("`no`", "`yes`")
    assert old_reading != row
    assert selective_table_problems(readme.replace(row, old_reading), card)
    # Low and high swapped, a row removed, a row for an arm the card does not have.
    cells = row.split("|")
    cells[3], cells[4] = cells[4], cells[3]
    assert selective_table_problems(readme.replace(row, "|".join(cells)), card)
    assert any(
        "no selective row for arm always_abstain" in p
        for p in selective_table_problems(readme.replace(row + "\n", ""), card)
    )
    ghost = row.replace("`always_abstain`", "`some_model`")
    assert any(
        "no arm in the card" in p
        for p in selective_table_problems(readme.replace(row, row + "\n" + ghost), card)
    )
    assert selective_table_problems(readme.replace(section, ""), card)
    # Another fee in the heading.
    assert selective_table_problems(readme.replace("R$ `150.0000`", "R$ `300.0000`"), card)

    # The card against its source: a moved figure, and a source written by the old scorer.
    moved = copy.deepcopy(card)
    moved["arms"]["stale_law"]["selective"]["nev_high_brl"] = "0.0000"
    assert selective_card_problems(moved, raw) == [
        "card selective block of stale_law is not the source's"
    ]
    assert selective_table_problems(readme, moved)
    old = copy.deepcopy(raw)
    old["arms"]["always_abstain"]["profiles"]["audit_strict"]["nev"]["nev_brl"] = 0.0
    assert any("pre-D068 keys" in p for p in selective_card_problems(card, old))
    hidden = copy.deepcopy(raw)
    hidden["arms"]["always_abstain"]["profiles"]["audit_strict"]["nev"]["nev_identified"] = True
    assert any(
        "does not follow the abstentions" in p for p in selective_card_problems(card, hidden)
    )


def test_readme_rfb_fuzz_numbers_match_the_receipt() -> None:
    receipt = json.loads(
        (ROOT / "data/manifests/rfb_diff_fuzz_receipt.json").read_text(encoding="utf-8")
    )
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("## Live Differential Fuzz Against Receita Federal's Calculator")[1]
    section = section.split("\n## ")[0]
    control = receipt["negative_control"]
    expected = [
        f"`{receipt['rfb_commit_sha'][:7]}` / `{receipt['rfb_db_version']['version']}`",
        f"`{receipt['n_vectors']}` / `{receipt['n_compared']}`",
        f"| `{receipt['compared_by_stratum']['profile']}` |",
        f"{receipt['pairs_by_stratum']['table']} NCM",
        f"| `{receipt['compared_by_stratum']['table']}` |",
        f"| `{sum(receipt['rfb_rejected'].values())}` |",
        f"| `{receipt['discrepancies']}` |",
        f"`{control['discrepancies']}` of `{control['n_compared']}`",
        f"our {receipt['pairs_by_stratum']['profile']} hand-encoded",
    ]
    for text in expected:
        assert text in section, f"README fuzz section does not match receipt: {text}"


PILOT_ARMS = ("arm0_parametric", "arm1a_rag", "arm1b_oracle_statute", "arm2_code_tool", "arm3")


def pilot_row_problems(readme: str, summaries: list[dict]) -> list[str]:
    """Why the README's model-arm rows are not the given run summaries; empty when they are.

    Both directions: every summary has a row carrying its accuracy, EFL and citation F1, and
    every model-arm row in the README belongs to a summary. With no summary (the pilot is
    withdrawn, DECISIONS.md D043) any model-arm row is a problem.
    """
    problems = []
    keys = set()
    for summary in summaries:
        key = (
            f"| `{summary['model_id']}` | `{summary['arm']}` | `{summary['split']}` "
            f"| `{summary['seed']}` | `{summary['prompt_variant']}` |"
        )
        keys.add(key)
        row = next((ln for ln in readme.splitlines() if ln.startswith(key)), None)
        if row is None:
            problems.append(f"README has no pilot row starting with {key}")
            continue
        strict = summary["audit_strict"]
        for cell in (
            f"`{strict['exact_accuracy']:.4f}`",
            f"`{strict['efl_bps']['mean']:.2f}`",
            "`n/a`" if strict["citation_dag_f1"] is None else f"`{strict['citation_dag_f1']:.4f}`",
        ):
            if cell not in row:
                problems.append(f"pilot row {summary['arm']} is missing {cell}")
    for line in readme.splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 3 and cells[2].strip("`") in PILOT_ARMS and cells[1].startswith("`"):
            if not any(line.startswith(key) for key in keys):
                problems.append(f"README model-arm row has no committed summary: {line[:90]}")
    return problems


def _committed_llm_summaries() -> list[dict]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((ROOT / "results" / "llm_runs").glob("*_summary.json"))
    ]


def test_readme_pilot_rows_match_summaries() -> None:
    """The README carries a model-arm row for each committed run summary and for nothing else.

    While the pilot is withdrawn there is no summary, so there is no row.
    """
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    summaries = _committed_llm_summaries()
    withdrawn = (ROOT / "data/manifests/pilot_withdrawal.json").exists()
    assert summaries or withdrawn, "no model-run summary and no withdrawal manifest"
    assert pilot_row_problems(readme, summaries) == []


def test_pilot_row_gate_catches_a_row_without_a_summary_and_a_wrong_cell() -> None:
    """Negative controls for the gate above, on planted text."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    summary = {
        "model_id": "opencode-go/deepseek-v4.1-flash",
        "arm": "arm0_parametric",
        "split": "dev",
        "seed": 0,
        "prompt_variant": 0,
        "audit_strict": {
            "exact_accuracy": 0.5,
            "efl_bps": {"mean": 123.45},
            "citation_dag_f1": None,
        },
    }
    row = (
        "| `opencode-go/deepseek-v4.1-flash` | `arm0_parametric` | `dev` | `0` | `0` | `3` "
        "| `0.5000` | `0.4636` | `0.7520` | `123.45` | `[1.00, 2.00]` | `n/a` |"
    )
    # A withdrawn row put back into the README with no summary behind it.
    planted = pilot_row_problems(readme + "\n" + row + "\n", _committed_llm_summaries())
    assert any("no committed summary" in problem for problem in planted)
    # With its summary the same row passes; with another number in the summary it does not.
    current = _committed_llm_summaries()
    assert pilot_row_problems(readme + "\n" + row + "\n", [*current, summary]) == []
    summary["audit_strict"]["exact_accuracy"] = 0.6
    wrong = pilot_row_problems(readme + "\n" + row + "\n", [*current, summary])
    assert any("is missing `0.6000`" in problem for problem in wrong)
    # A summary with no row at all.
    assert any("has no pilot row" in p for p in pilot_row_problems(readme, [*current, summary]))


def test_readme_t1_real_rows_match_summaries() -> None:
    """The README T1-Real table is the committed summaries, cell for cell, and nothing else."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    summaries = _t1_real_summaries()
    assert summaries, "no T1-Real summary committed"
    assert t1_real_table_problems(readme, summaries) == []
