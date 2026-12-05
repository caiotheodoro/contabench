"""Statute-mutant M15 (the 2026 offset cap): the statutory basis, where the cap can bind, and the
options put to the operator and a tax professional (DECISIONS.md D165).

`build` writes `data/manifests/m15_offset_cap.json` and `docs/M15_OFFSET_CAP_PACKET.md`;
`--check` rebuilds both in memory and compares bytes. Every statute line is cut from
`data/statutes/corpus.json` (rule `LC214_ART348_2026_TEST_WAIVER`), never typed. Every count is
computed here: the `dev` and `val_cal` splits are generated in memory and each call of
`evaluate_transition` is recorded; a grid of small prices checks rounding. `test_frozen` is not
built. The M15 column of the out-of-domain table is the mutant's arithmetic (offset = amount
paid), derived from the engine's own fields, not a run of the mutated engine.

Decides nothing and applies no prototype: the patches under `data/m15_prototypes/` are read
by hash only. No model call, no network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "m15_offset_cap.json"
DOC = ROOT / "docs" / "M15_OFFSET_CAP_PACKET.md"
CORPUS = ROOT / "data" / "statutes" / "corpus.json"
PROTOTYPES = ROOT / "data" / "m15_prototypes"
MUTANT_REPORT = ROOT / "data" / "manifests" / "statute_mutants_report.json"
MUTANT_FRESHNESS = ROOT / "data" / "manifests" / "statute_mutants_freshness.json"
MUTANT_ADOPTION = ROOT / "data" / "manifests" / "statute_report_adoption.json"
RULE = "LC214_ART348_2026_TEST_WAIVER"
KILL_TEST = (
    "tests/test_statute_mutants.py::"
    "test_the_2026_offset_never_exceeds_the_pis_cofins_due_where_the_cap_binds"
)
DOMAIN_TEST = (
    "tests/test_statute_mutants.py::test_the_2026_offset_cap_cannot_bind_so_m15_is_not_a_test_gap"
)
AS_OF = date(2026, 6, 15)
# Inputs outside the domain the generators draw. Each is accepted by the engine without error.
OUT_OF_DOMAIN: tuple[tuple[str, dict[str, str]], ...] = (
    ("ICMS rate of 100%", {"legacy_icms_or_iss_rate": "1.00"}),
    ("ICMS rate typed as a percentage (18 for 18%)", {"legacy_icms_or_iss_rate": "18"}),
    ("reduction fraction below zero", {"lc214_reduction_pct": "-3.00"}),
    ("negative net price", {"net_price_ex_tax_brl": "-1000.00"}),
)
BASE_FACTS = {
    "operation_kind": "goods",
    "net_price_ex_tax_brl": "1000.00",
    "regime": "lucro_presumido",
    "legacy_icms_or_iss_rate": "0.18",
    "accessory_obligations_met": False,
    "prior_stage_tax_paid_brl": "0.00",
}
# Questions for a tax professional. They quote no statute text; the excerpts above them do.
QUESTIONS = (
    (
        "Q1",
        'O "valor devido" de PIS/COFINS do art. 348, I, da LC 214/2025 é o débito bruto do '
        "período ou o valor após o desconto dos créditos do regime não cumulativo?",
        "the engine caps at the PIS/COFINS computed on the item, before any credit",
    ),
    (
        "Q2",
        'A compensação do art. 348, I, é apurada por período ("no mesmo período de apuração") '
        "e por contribuinte; é aceitável, como convenção de um benchmark de um único documento, "
        "tratar o PIS/COFINS do documento como o devido no período?",
        "every item is one document, and the cap is applied per document",
    ),
    (
        "Q3",
        'O saldo do art. 348, II ("poderá ser" compensado com outro tributo federal ou '
        "ressarcido em até 60 dias) deve ficar no valor a recolher do documento, ou ser "
        "abatido como se a opção já tivesse sido exercida?",
        "the remainder stays in net_cash_payable_brl; the option is not exercised in the item",
    ),
    (
        "Q4",
        "Há leitura em que a compensação de 2026 possa ser negativa, ou superior ao recolhido?",
        "the engine never offsets more than paid; it gives a negative offset when the PIS/COFINS "
        "due is itself negative (option O3)",
    ),
)
OPTIONS = (
    {
        "id": "O1",
        "what": "keep the engine; one test states the cap where it binds (ICMS rate of 100%)",
        "applied": True,
        "touches": ["tests/test_statute_mutants.py", "tests/test_statute_mutants_report.py"],
        "moves_gold": False,
        "moves_engine_fingerprint": False,
        "invalidates_rfb_receipt": False,
        "m15_after": "killed at stage 1 by the test named under kill_test (spot check of D165)",
        "rollback": "delete the test and restore the report test's fixed expectation of M15",
    },
    {
        "id": "O2",
        "what": "the engine refuses an ICMS/ISS rate outside [0, 1), a reduction outside "
        "[0, 1] and a negative price",
        "applied": False,
        "patch": "data/m15_prototypes/O2_domain_guard.patch",
        "touches": ["src/contabench/rules/transition.py", "tests/test_statute_mutants.py"],
        "moves_gold": False,
        "moves_engine_fingerprint": True,
        "invalidates_rfb_receipt": True,
        "m15_after": "the cap binds on no accepted input again, so the O1 test raises and has to "
        "go; M15 becomes an equivalent mutant (or the cap is dead code)",
        "rollback": "git apply -R data/m15_prototypes/O2_domain_guard.patch",
    },
    {
        "id": "O3",
        "what": "the 2026 offset is floored at zero",
        "applied": False,
        "patch": "data/m15_prototypes/O3_offset_floor_zero.patch",
        "touches": ["src/contabench/rules/transition.py", "tests/test_statute_mutants.py"],
        "moves_gold": False,
        "moves_engine_fingerprint": True,
        "invalidates_rfb_receipt": True,
        "m15_after": "the M15 anchor of scripts/statute_mutants.py no longer occurs and has to be "
        "rewritten with the patch; the O1 test still holds",
        "rollback": "git apply -R data/m15_prototypes/O3_offset_floor_zero.patch",
    },
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _statute() -> list[dict[str, str]]:
    corpus = json.loads(CORPUS.read_text("utf-8"))
    out = []
    for ex in corpus["excerpts"][RULE]:
        keep = [
            line
            for line in ex["text"].split("\n")
            if "compensa" in line or "débitos suficientes" in line or "ressarcido" in line
        ]
        if keep:
            out.append({"locator": ex["locator"], "sha256": ex["sha256"], "lines": keep})
    return out


def _mutant_report_evidence() -> dict[str, Any]:
    """Read the committed mutant evidence without turning one state into the other.

    The report bytes are the measurement. The freshness and adoption records answer the
    separate question of how those bytes stand on the tree that commits them. Older reports
    are not read here; the packet's prose calls them superseded only when the committed
    report itself no longer lists M15.
    """
    report = json.loads(MUTANT_REPORT.read_text("utf-8"))
    freshness = json.loads(MUTANT_FRESHNESS.read_text("utf-8"))
    adoption = json.loads(MUTANT_ADOPTION.read_text("utf-8"))
    row = next((r for r in report["rows"] if r["id"] == "M15"), {})
    return {
        "report_path": str(MUTANT_REPORT.relative_to(ROOT)),
        "freshness_path": str(MUTANT_FRESHNESS.relative_to(ROOT)),
        "adoption_path": str(MUTANT_ADOPTION.relative_to(ROOT)),
        "run_on": report["run_on"],
        "n_mutants": report["n_mutants"],
        "n_killed_by_behaviour_test": report["n_killed_by_behaviour_test"],
        "n_survived": report["n_survived"],
        "survivors": report["survivors"],
        "n_control_failures_not_counted_as_kills": len(
            report["control_failures_not_counted_as_kills"]
        ),
        "m15_row": {
            "killed_by_behaviour_test": row.get("killed_by_behaviour_test"),
            "decided_at": row.get("decided_at"),
            "behaviour_tests_failing": row.get("behaviour_tests_failing", []),
        },
        "freshness_state": freshness.get("state"),
        "freshness_scope_limit": freshness.get("not_compared"),
        "adoption_evidence_class": adoption.get("evidence_class"),
        "adoption_hash_state": adoption.get("hash_state"),
    }


def _generated_calls() -> list[tuple[dict[str, Any], date, Any]]:
    from contabench.generators import suite

    calls: list[tuple[dict[str, Any], date, Any]] = []
    original = suite.evaluate_transition

    def record(facts, as_of, rate_schedule=None):  # type: ignore[no-untyped-def]
        calls.append((dict(facts), as_of, rate_schedule))
        return original(facts, as_of=as_of, rate_schedule=rate_schedule)

    suite.evaluate_transition = record
    try:
        for split in ("dev", "val_cal"):
            suite.generate_full_split(split)
    finally:
        suite.evaluate_transition = original
    return calls


def _paid_due(out: dict[str, Any]) -> tuple[Decimal, Decimal]:
    paid = Decimal(out["cbs_cash_brl"]) + Decimal(out["ibs_cash_brl"])
    return paid, Decimal(out["legacy_pis_cofins_brl"])


def build() -> dict[str, Any]:
    from contabench.rules.transition import evaluate_transition

    calls = _generated_calls()
    in_2026 = [c for c in calls if c[1].year == 2026]
    paying = 0
    binding = 0
    for facts, as_of, schedule in in_2026:
        out, _ = evaluate_transition(facts, as_of, schedule)
        paid, due = _paid_due(out)
        paying += paid > 0
        binding += paid > due
    grid = 0
    grid_binding = 0
    for cents in range(1, 2001):
        for regime in ("lucro_real", "lucro_presumido"):
            for kind, rate in (("goods", "0.18"), ("goods", "0.00"), ("service", "0.05")):
                for red in ("0.00", "0.30", "0.60", "1.00"):
                    facts = {
                        **BASE_FACTS,
                        "operation_kind": kind,
                        "regime": regime,
                        "legacy_icms_or_iss_rate": rate,
                        "lc214_reduction_pct": red,
                        "net_price_ex_tax_brl": str(Decimal(cents) / 100),
                    }
                    paid, due = _paid_due(evaluate_transition(facts, AS_OF)[0])
                    grid += 1
                    grid_binding += paid > due
    rows = []
    for label, change in OUT_OF_DOMAIN:
        facts = {**BASE_FACTS, **change}
        out, _ = evaluate_transition(facts, AS_OF)
        paid, due = _paid_due(out)
        comp = Decimal(out["pis_cofins_compensation_2026_brl"])
        net = Decimal(out["net_cash_payable_brl"])
        # Under M15 the offset is the amount paid, so it cancels it: what is left is the legacy
        # tax (these facts carry no input credit and no Imposto Seletivo in 2026), floored at zero.
        m15_net = max(Decimal("0.00"), Decimal(out["legacy_tax_brl"]))
        rows.append(
            {
                "input": label,
                "facts_changed": change,
                "cbs_ibs_paid_brl": str(paid),
                "pis_cofins_due_brl": str(due),
                "offset_brl": str(comp),
                "net_cash_payable_brl": str(net),
                "cap_binds": paid > due,
                "offset_negative": comp < 0,
                "m15_offset_brl": str(paid),
                "m15_net_cash_payable_brl": str(m15_net),
                "m15_changes_the_answer": str(paid) != str(comp),
            }
        )
    return {
        "decision": "DECISIONS.md D165",
        "prose_correction": "DECISIONS.md D176",
        "mutant": "M15",
        "decides_nothing": True,
        "builds_no_test_frozen_item": True,
        "calls_no_model": True,
        "statute_rule": RULE,
        "statute": _statute(),
        "kill_test": KILL_TEST,
        "domain_test": DOMAIN_TEST,
        "statute_mutant_report": _mutant_report_evidence(),
        "generated": {
            "splits": ["dev", "val_cal"],
            "evaluate_transition_calls": len(calls),
            "calls_in_2026": len(in_2026),
            "calls_in_2026_that_pay_cbs_ibs": paying,
            "calls_in_2026_where_the_cap_binds": binding,
        },
        "rounding_grid": {
            "prices_brl": "0.01 to 20.00 by 0.01",
            "combinations": grid,
            "combinations_where_the_cap_binds": grid_binding,
        },
        "why_it_cannot_bind_inside_the_domain": (
            "for goods the PIS/COFINS base after STF Tema 69 is V/(1-pc), whatever the ICMS rate "
            "below 100%; for services it is V/(1-iss-pc); CBS + IBS in 2026 is at most 1% of V. "
            "The lowest PIS/COFINS rate in the engine is above 1%, so the due exceeds the paid "
            "for every price, rate in [0, 1) and reduction in [0, 1]"
        ),
        "out_of_domain": rows,
        "arm3_reaches_the_engine_with_unbounded_facts": True,
        "arm3_where": "src/contabench/harness/api_runner.py invoke_neuro_symbolic_rule_api",
        "committed_model_rows_with_such_facts": "none: the pilot is withdrawn (D043)",
        "options": [
            {
                **o,
                **(
                    {"patch_sha256": _sha((ROOT / o["patch"]).read_bytes())} if "patch" in o else {}
                ),
            }
            for o in OPTIONS
        ],
        "questions": [{"id": q, "pt_br": text, "engine_today": now} for q, text, now in QUESTIONS],
    }


def _inline_codes(values: list[str]) -> str:
    return ", ".join(f"`{value}`" for value in values)


def mutant_report_status_lines(evidence: dict[str, Any]) -> list[str]:
    """Render the committed report's own state, with no hardcoded survivor direction."""
    survivors = evidence["survivors"]
    survivor_text = "empty" if not survivors else _inline_codes(survivors)
    row = evidence["m15_row"]
    killing_tests = row["behaviour_tests_failing"]
    lines = [
        f"- `{evidence['report_path']}` is a full run of `{evidence['run_on']['commit']}`. "
        f"Of its {evidence['n_mutants']} rows, "
        f"{evidence['n_killed_by_behaviour_test']} are killed by behaviour tests; "
        f"the survivor list is {survivor_text}. "
        f"{evidence['n_control_failures_not_counted_as_kills']} control failures are "
        "named separately and are not counted as kills.",
    ]
    if "M15" in survivors:
        lines += [
            "- This committed report itself lists M15 as a survivor. It is one of the older "
            "survivor reports until a full run replaces it; do not describe it as the "
            "all-killed report.",
        ]
    elif not survivors and row["killed_by_behaviour_test"] is True:
        lines += [
            "- M15 is not a survivor: its row is killed by behaviour test "
            f"{_inline_codes(killing_tests)}.",
            "- Earlier reports that listed M15 as a survivor are superseded by these report "
            "bytes. Their dated accounts remain in `ISSUES.md` and "
            "`docs/ADVERSARIAL_AUDIT.md` as history, not as descriptions of the committed "
            "report.",
        ]
    else:
        lines += [
            "- The survivor list and the M15 row do not match either rehearsed state "
            f"(M15 row killed_by_behaviour_test: {row['killed_by_behaviour_test']}); read "
            "the report itself before quoting it.",
        ]
    lines += [
        f"- `{evidence['freshness_path']}` reads state `{evidence['freshness_state']}`; "
        f"`{evidence['adoption_path']}` reads hash state `{evidence['adoption_hash_state']}` "
        f"and evidence class `{evidence['adoption_evidence_class']}`. Those records say how "
        "the report bytes stand on this tree; which adoption class is enough for a tag or "
        "paper remains the owner's open policy.",
        f"- Scope limit printed by the freshness record: {evidence['freshness_scope_limit']}.",
    ]
    return lines


def render(m: dict[str, Any]) -> str:
    g, r = m["generated"], m["rounding_grid"]
    out = [
        "# M15: the 2026 offset cap, its statutory basis, and what is left to decide",
        "",
        "Generated by `scripts/m15_offset_cap.py` (`make m15-offset-cap`) from",
        f"`data/manifests/m15_offset_cap.json`; do not edit by hand. Recorded by `{m['decision']}`; "
        f"report-status prose corrected under `{m['prose_correction']}`.",
        "**Nothing here is decided by this file, and no prototype patch is applied.**",
        "",
        "## What the committed mutant report says",
        "",
        *mutant_report_status_lines(m["statute_mutant_report"]),
        "",
        "## The statute, as the corpus holds it",
        "",
        f"Rule `{m['statute_rule']}`; lines cut from `data/statutes/corpus.json`.",
        "",
    ]
    for ex in m["statute"]:
        out += [f"**{ex['locator']}** (excerpt sha256 `{ex['sha256'][:16]}`)", ""]
        out += [f"> {line}" for line in ex["lines"]]
        out.append("")
    out += [
        "The offset is against the PIS/COFINS due; what that due cannot absorb goes to another",
        "federal tax or to a refund on request, neither of which an item models. The cap",
        "`min(paid, due)` in `src/contabench/rules/transition.py` is that structure; M15 removes it.",
        "",
        "## Where the cap binds",
        "",
        f"- Generated `dev` and `val_cal`: {g['evaluate_transition_calls']} engine calls, "
        f"{g['calls_in_2026']} in 2026, {g['calls_in_2026_that_pay_cbs_ibs']} of which pay CBS + "
        f"IBS; the cap binds on {g['calls_in_2026_where_the_cap_binds']}.",
        f"- Rounding grid ({r['prices_brl']}, every regime, kind and reduction the generators "
        f"draw): {r['combinations']} combinations; the cap binds on "
        f"{r['combinations_where_the_cap_binds']}.",
        f"- Why: {m['why_it_cannot_bind_inside_the_domain']}.",
        f"- `{m['domain_test']}` asserts this on a sample.",
        "",
        "Outside that domain the engine accepts the facts and the cap can bind. The Arm 3 bridge",
        f"(`{m['arm3_where']}`) runs the engine on model-extracted facts with no domain check;",
        f"committed model rows with such facts: {m['committed_model_rows_with_such_facts']}.",
        "",
        "| input | CBS+IBS paid | PIS/COFINS due | offset | net payable | cap binds | "
        "offset < 0 | M15 offset | M15 net payable |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in m["out_of_domain"]:
        out.append(
            f"| {row['input']} | {row['cbs_ibs_paid_brl']} | {row['pis_cofins_due_brl']} | "
            f"{row['offset_brl']} | {row['net_cash_payable_brl']} | "
            f"{'yes' if row['cap_binds'] else 'no'} | {'yes' if row['offset_negative'] else 'no'} | "
            f"{row['m15_offset_brl']} | {row['m15_net_cash_payable_brl']} |"
        )
    out += [
        "",
        "The M15 columns are the mutant's arithmetic on the engine's fields, not a run of the",
        "mutated engine. Every value is in BRL.",
        "",
        "## Options",
        "",
        "The options below are the decision package of D165. O1 is the only applied one. "
        "Their rollback lines describe undoing that option's engine or test change, not "
        "erasing later report evidence such as the committed report read above.",
        "",
    ]
    for o in m["options"]:
        out += [
            f"### {o['id']}: {o['what']}",
            "",
            f"- Applied in this tree: {'yes' if o['applied'] else 'no'}.",
        ]
        if "patch" in o:
            out.append(f"- Patch: `{o['patch']}` (sha256 `{o['patch_sha256'][:16]}`).")
        out += [
            f"- Touches: {', '.join(f'`{t}`' for t in o['touches'])}.",
            f"- Moves a `dev` or `val_cal` gold hash: {'yes' if o['moves_gold'] else 'no'}.",
            f"- Moves the engine fingerprint and so invalidates the RFB receipt: "
            f"{'yes' if o['invalidates_rfb_receipt'] else 'no'}.",
            f"- M15 afterwards: {o['m15_after']}.",
            f"- Rollback: {o['rollback']}.",
            "",
        ]
    out += ["## Perguntas ao revisor (tax professional)", ""]
    for q in m["questions"]:
        out += [f"- **{q['id']}.** {q['pt_br']}", f"  - Engine today: {q['engine_today']}."]
    out += [
        "",
        "## Limits",
        "",
        "- No professional has read the questions; none of the readings above is checked against "
        "a source outside the corpus.",
        "- The gold and fingerprint columns of O2 and O3 come from one scratch application each "
        "(D165), not from this script.",
        "- The report-status section is a read of committed artifacts, not a new mutant run; "
        "it does not close the owner's adoption-policy question or any professional question.",
        "",
    ]
    return "\n".join(out)


def _serialized(m: dict[str, Any]) -> str:
    return json.dumps(m, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    manifest = build()
    if args.check:
        bad = []
        if not OUT.is_file() or OUT.read_text("utf-8") != _serialized(manifest):
            bad.append(f"{OUT.relative_to(ROOT)} is not what this tree gives")
        if not DOC.is_file() or DOC.read_text("utf-8") != render(manifest):
            bad.append(f"{DOC.relative_to(ROOT)} is not what this tree gives")
        for line in bad:
            print(f"m15-offset-cap: {line}; run `make m15-offset-cap`", file=sys.stderr)
        return 1 if bad else 0
    OUT.write_text(_serialized(manifest), "utf-8")
    DOC.write_text(render(manifest), "utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} and {DOC.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
