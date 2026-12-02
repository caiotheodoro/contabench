"""README figures outside the result tables, each tied to the artifact that produces it, and
the mutation check of the whole claims gate (DECISIONS.md D044).

`tests/test_claims.py` holds the floor table, the T1-Real table and the RFB fuzz table. This
file holds the sentences that quote a count from a manifest, and then changes every number the
gate covers, one at a time, and requires the gate to notice each change. A number in the README
that these tests do not cover is listed in D044 as ungated.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from test_claims import (
    FLOOR_HEADING,
    SELECTIVE_HEADING,
    T1_REAL_HEADING,
    _card,
    _section,
    _t1_real_summaries,
    floor_table_problems,
    selective_table_problems,
    t1_real_table_problems,
)

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = ROOT / "data" / "manifests"
NUMBER = re.compile(r"\d+(?:\.\d+)?")
PLANTED_COVERAGE_FLOOR = 0.93
PLANTED_N = 72


def _json(name: str) -> dict:
    return json.loads((MANIFESTS / name).read_text(encoding="utf-8"))


def gated_sentences() -> list[tuple[str, str]]:
    """(text the README must contain, artifact the numbers in it come from)."""
    out: list[tuple[str, str]] = []

    repos = _json("rfb_repos_manifest.json")["repos"]
    for name, repo in repos.items():
        out.append((f"`{name}@{repo['commit_sha'][:7]}`", "rfb_repos_manifest.json"))
    sqlite = _json("rfb_sqlite_manifest.json")
    counts = sqlite["official_table_counts"]
    out.append(
        (
            f"RFB's baseline and `{sqlite['n_versioned_migrations']}` versioned Flyway migrations "
            f"(`{sqlite['n_migrations']}` files, through `{sqlite['last_migration']}`) build in "
            f"pure Python `sqlite3` (`{sqlite['n_tables']}` tables, "
            f"`{sqlite['fk_check_issues']}` FK issues; `{counts['NCM']}` NCMs, "
            f"`{counts['MUNICIPIO']}` municipalities, `{counts['LISTA_SERVICOS_LC_116']}` "
            f"LC 116 items, `{sqlite['n_cclasstrib']}` official `cClassTrib` codes",
            "rfb_sqlite_manifest.json",
        )
    )

    withdrawal = _json("pilot_withdrawal.json")
    runs = withdrawal["runs"]
    sizes = {run["n_items"] for run in runs}
    assert len(sizes) == 1, "withdrawn runs differ in size; reword the README sentence"
    pending = withdrawal["reason"]["pending_answers"]["n_pending"]
    for text in (
        f"`{len(runs)}` runs of `{sizes.pop()}` items each in two arms",
        f"usage sidecars of the `{len(runs)}` runs are unchanged",
        f"It names the `{len(runs)}` summaries, the `{pending}` pending answers by run",
        f"so the `{len(runs)}` summaries and the README rows read from them were withdrawn",
    ):
        out.append((text, "pilot_withdrawal.json"))

    ceclam = _json("ceclam_rulings.json")
    out.append(
        (
            f"holds `{ceclam['n_records']}` real classification rulings from RFB's Ceclam "
            f"compendium (`{ceclam['n_post_cutoff_real']}` numbered {ceclam['post_cutoff_year']}",
            "ceclam_rulings.json",
        )
    )

    tipi = _json("tipi_ipi_check.json")
    assert (tipi["n_assumed"], tipi["n_unexplained"]) == (1, 0), "reword the README TIPI sentence"
    out.append((f"the one code of `{tipi['n_codes']}` that does not match", "tipi_ipi_check.json"))

    design = _json("t7_balanced_design.json")
    stage1 = design["splits"]["val_cal"]["samples"]["stage1"]
    assert design["splits"]["dev"]["samples"]["stage1"]["k_per_cell"] == stage1["k_per_cell"]
    extension = design["splits"]["val_cal"]["samples"]["extension"]
    out.append(
        (
            f"({stage1['k_per_cell']} treated trajectories in each of the {design['n_cells']} "
            f"fact patterns plus {stage1['n_era_held_null']} era-held controls, from a draw of "
            f"{design['draw_n_per_family']} items per family)",
            "t7_balanced_design.json",
        )
    )
    out.append(
        (
            f"the extension to {extension['k_per_cell']} per fact pattern exists for `val_cal`",
            "t7_balanced_design.json",
        )
    )

    for summary in _t1_real_summaries():
        lost = summary["n_truncated_by_token_budget"]
        if lost:
            n_items = summary["strata"]["all"]["n_items"]
            out.append(
                (
                    f"`{summary['model_id']}` hit the 32,000-token budget on {lost} of {n_items} "
                    "T1-Real rulings",
                    "results/t1_real",
                )
            )

    per_stratum = {summary["n_per_stratum"] for summary in _t1_real_summaries()}
    assert len(per_stratum) == 1, "T1-Real runs differ in size; reword the README sentence"
    out.append((f"`dev` third, {per_stratum.pop()} rulings per stratum", "results/t1_real"))
    fuzz = _json("rfb_diff_fuzz_receipt.json")
    out.append((f"tolerance R$ {fuzz['tolerance_brl']}) |", "rfb_diff_fuzz_receipt.json"))

    planted = _json("confirmatory_planted_effects.json")["cells"]
    at_n = [
        cell["coverage"]
        for key, cell in planted.items()
        if key.startswith(f"coverage|closed_book_rate|n={PLANTED_N}|")
    ]
    assert at_n and max(at_n) < PLANTED_COVERAGE_FLOOR, "reword the README coverage sentence"
    out.append(
        (
            f"covers less than the {PLANTED_COVERAGE_FLOOR} the roadmap asks for at {PLANTED_N} "
            "trajectories",
            "confirmatory_planted_effects.json",
        )
    )
    return out


def sentence_problems(readme: str) -> list[str]:
    return [
        f"README does not say, from {source}: {text}"
        for text, source in gated_sentences()
        if text not in readme
    ]


def claims_gate_problems(readme: str) -> list[str]:
    """Everything the README claims gate reports on `readme`, tables and sentences."""
    return (
        floor_table_problems(readme, _card())
        + selective_table_problems(readme, _card())
        + t1_real_table_problems(readme, _t1_real_summaries())
        + sentence_problems(readme)
    )


def _readme() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def test_readme_sentences_carry_the_counts_of_their_artifacts() -> None:
    assert sentence_problems(_readme()) == []


def test_issue_10_quotes_the_t1_real_budget_loss_of_the_summary() -> None:
    issues = (ROOT / "ISSUES.md").read_text(encoding="utf-8")
    for summary in _t1_real_summaries():
        lost = summary["n_truncated_by_token_budget"]
        if lost:
            n_items = summary["strata"]["all"]["n_items"]
            assert f"`{summary['model_id']}` lost {lost} of {n_items} T1-Real rulings" in issues


def _bump(token: str) -> str:
    return token[:-1] + str((int(token[-1]) + 1) % 10)


def _gated_spans(readme: str) -> list[tuple[int, int]]:
    """Character spans of the README the gate is meant to hold, number by number."""
    spans = []
    floor = _section(readme, FLOOR_HEADING)
    start = readme.index(floor)
    offset = start
    for line in floor.splitlines(keepends=True):
        if line.startswith(("## ", "| `")) or "`DEFF = " in line:
            spans.append((offset, offset + len(line)))
        offset += len(line)
    selective = _section(readme, SELECTIVE_HEADING)
    offset = readme.index(selective)
    for line in selective.splitlines(keepends=True):
        if line.startswith(("### ", "| `")):
            spans.append((offset, offset + len(line)))
        offset += len(line)
    t1 = _section(readme, T1_REAL_HEADING)
    offset = readme.index(t1)
    for line in t1.splitlines(keepends=True):
        if line.startswith("| `"):
            spans.append((offset, offset + len(line)))
        offset += len(line)
    for text, _source in gated_sentences():
        at = readme.index(text)
        spans.append((at, at + len(text)))
    return spans


def surviving_mutants(readme: str) -> tuple[int, list[str]]:
    """Bump the last digit of every number in the gated spans; return those nobody notices."""
    n_mutants, survivors = 0, []
    for lo, hi in _gated_spans(readme):
        if "`DEFF = " in readme[lo:hi] and not readme[lo:hi].startswith("|"):
            hi = lo + readme[lo:hi].index(")")  # the range only, not the prose after it
        for match in NUMBER.finditer(readme, lo, hi):
            n_mutants += 1
            mutated = readme[: match.start()] + _bump(match.group(0)) + readme[match.end() :]
            if not claims_gate_problems(mutated):
                line = readme.count("\n", 0, match.start()) + 1
                survivors.append(f"line {line}: {match.group(0)}")
    return n_mutants, survivors


def test_every_gated_number_changed_by_one_digit_is_caught() -> None:
    """Mutation check: the gate is exact, not a substring search that a neighbour satisfies."""
    readme = _readme()
    assert claims_gate_problems(readme) == []
    n_mutants, survivors = surviving_mutants(readme)
    # 6 floor rows and 9 T1-Real rows of more than 10 numbers each, plus the sentences.
    assert n_mutants > 200, f"only {n_mutants} numbers mutated: the gated spans shrank"
    assert survivors == []


def test_rows_and_cells_out_of_place_are_caught() -> None:
    """What the gate before D044 let through: a cell in the wrong column, an extra row."""
    readme = _readme()
    card, summaries = _card(), _t1_real_summaries()

    floor = next(ln for ln in readme.splitlines() if ln.startswith("| `stale_law`"))
    cells = floor.split("|")
    cells[2], cells[3] = cells[3], cells[2]  # accuracy and citation F1 swapped
    assert floor_table_problems(readme.replace(floor, "|".join(cells)), card)
    extra = floor.replace("`stale_law`", "`majority_class`")
    assert any(
        "no arm in the card" in problem
        for problem in floor_table_problems(readme.replace(floor, floor + "\n" + extra), card)
    )
    assert any(
        "no row for arm stale_law" in problem
        for problem in floor_table_problems(readme.replace(floor + "\n", ""), card)
    )

    t1 = next(ln for ln in readme.splitlines() if ln.startswith(f"| `{summaries[0]['model_id']}`"))
    cells = t1.split("|")
    cells[6], cells[9] = cells[9], cells[6]  # 2-digit and 8-digit agreement swapped
    assert t1_real_table_problems(readme.replace(t1, "|".join(cells)), summaries)
    ghost = t1.replace(summaries[0]["model_id"], "some/other-model")
    assert any(
        "no committed summary" in problem
        for problem in t1_real_table_problems(readme.replace(t1, t1 + "\n" + ghost), summaries)
    )
    assert any(
        "no T1-Real row" in problem
        for problem in t1_real_table_problems(readme.replace(t1 + "\n", ""), summaries)
    )
