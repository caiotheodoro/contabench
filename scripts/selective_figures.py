"""Every selective-prediction figure in the tree: its definition, its status, where it is carried.

Offline; reads committed JSON and calls no model. `--write` writes
`data/manifests/selective_figures.json`; without it the committed file is compared byte for byte
(`tests/test_selective_figures.py`). DECISIONS.md D068.

Status of a figure:

- `registered`: a hypothesis or guard of PRE-REGISTRATION.md reads it.
- `secondary`: reported in full beside the registered ones; no decision rule reads it.
- `diagnostic`: a sensitivity reading or a bound; never quoted as an endpoint.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "selective_figures.json"
MODULE = "src/contabench/analysis/selective.py"

# (key as written in an artifact, function that computes it, status, what reads it)
FIGURES: tuple[tuple[str, str, str, str], ...] = (
    ("nev_low_brl", "evaluate_policy", "registered", "H4: NEV above zero is read on the low end"),
    ("nev_high_brl", "evaluate_policy", "registered", "H4: NEV not above zero is read on the high end"),
    ("nev_identified", "evaluate_policy", "registered", "H4: says whether the range is one value"),
    ("nev_positive", "evaluate_policy", "registered", "H4: intersection-union cluster-t test"),
    ("el_policy_brl", "evaluate_policy", "secondary", "expected loss of the policy"),
    ("el_never_abstain_low_brl", "evaluate_policy", "secondary", "never-abstain reference, low"),
    ("el_never_abstain_high_brl", "evaluate_policy", "secondary", "never-abstain reference, high"),
    ("el_always_abstain_brl", "evaluate_policy", "secondary", "the review fee"),
    ("review_rate", "evaluate_policy", "secondary", "share of items reviewed"),
    ("aurc", "risk_coverage", "secondary", "selective-prediction frontier (PRE-REGISTRATION.md §2)"),
    ("oracle_aurc", "risk_coverage", "secondary", "lower bound of the area"),
    ("random_aurc", "risk_coverage", "secondary", "area of an uninformative confidence"),
    ("e_aurc", "risk_coverage", "secondary", "area above the lower bound"),
    ("brier", "calibration_of_reported", "secondary", "calibration of stated confidences"),
    ("adaptive_ece_15", "calibration_of_reported", "secondary", "calibration of stated confidences"),
    ("slp_rate", "eval.loss.decompose_temporal_errors", "registered", "H1, H2 and the primary endpoint; an abstention is not stale"),
    ("slp_rate_low", "slp_under_abstention", "diagnostic", "range over abstained, unparseable and missing answers"),
    ("slp_rate_high", "slp_under_abstention", "diagnostic", "range over abstained, unparseable and missing answers"),
    ("slp_rate_answered", "slp_under_abstention", "diagnostic", "rate over answered shifted points"),
    ("slp_minus_rfl", "slp_under_abstention", "diagnostic", "total-level direction; the registered one is component-level (D033)"),
    ("hindsight", "hindsight_policy", "diagnostic", "uses gold; a bound, never an arm"),
    ("confidence_below_*", "confidence_threshold", "diagnostic", "a grid, not a selection; no threshold is registered"),
    ("critical_gamma", "critical_gamma", "diagnostic", "asymmetry at which two arms swap rank; H5 reads Kendall's tau"),
)  # fmt: skip

# Keys written by the scorer functions deleted in D068. None may occur in a result artifact.
LEGACY_KEYS = ("nev_brl", "floor_mean_brl", "policy_mean_brl", "never_abstain_mean_brl")

# Committed files that carry a selective-prediction figure, and what the answers behind it are.
CARRIERS: tuple[tuple[str, str, str], ...] = (
    ("results/dev_baselines.json", "floor arms and the oracle on dev", "make baselines"),
    ("MEASUREMENT_CARD.json", "the same, audit_strict only", "make card"),
    (
        "data/manifests/selective_planted_effects.json",
        "simulated answers with planted effects; no benchmark item, no model",
        "make selective-planted",
    ),
    (
        "data/manifests/h4_sensitivity_matrix.json",
        "scripted answers to dev and val_cal items, read under every H4 reading choice; no model",
        "make h4-sensitivity",
    ),
)


def _keys(node: Any, found: set[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            found.add(key)
            _keys(value, found)
    elif isinstance(node, list):
        for value in node:
            _keys(value, found)


def result_json_files(root: Path = ROOT) -> list[Path]:
    return [root / "MEASUREMENT_CARD.json", *sorted((root / "results").rglob("*.json"))]


def build(root: Path = ROOT) -> dict[str, Any]:
    names = [f[0] for f in FIGURES]
    carriers = []
    for rel, answers, rebuilt_by in CARRIERS:
        found: set[str] = set()
        _keys(json.loads((root / rel).read_text(encoding="utf-8")), found)
        carriers.append(
            {
                "path": rel,
                "answers": answers,
                "rebuilt_by": rebuilt_by,
                "figures_present": [n for n in names if n in found],
                "legacy_keys_present": [k for k in LEGACY_KEYS if k in found],
            }
        )
    legacy_anywhere = {}
    for path in result_json_files(root):
        found = set()
        _keys(json.loads(path.read_text(encoding="utf-8")), found)
        hits = [k for k in LEGACY_KEYS if k in found]
        if hits:
            legacy_anywhere[str(path.relative_to(root))] = hits
    summaries = sorted(
        str(p.relative_to(root)) for p in (root / "results").rglob("llm_runs/*_summary.json")
    )
    return {
        "what": "every selective-prediction figure in the tree, its one definition and its status",
        "decision": "DECISIONS.md D068",
        "definition_module": MODULE,
        "figures": [
            {"figure": name, "function": function, "status": status, "read_by": read_by}
            for name, function, status, read_by in FIGURES
        ],
        "legacy_keys": list(LEGACY_KEYS),
        "carriers": carriers,
        "result_files_with_legacy_keys": legacy_anywhere,
        "model_run_summaries": summaries,
        "model_figures_exist": bool(summaries),
        "withdrawn": {
            "note": (
                "the pilot summaries removed by D043 were written by the deleted scorer "
                "functions; they are in history only and no figure of them is quoted"
            ),
            "rows_kept_under": "data/withdrawn/pilot_d043/llm_runs",
        },
    }


def render(root: Path = ROOT) -> str:
    return json.dumps(build(root), indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    text = render()
    if args.write:
        OUT.write_text(text, encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)}")
        return 0
    if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
        print(f"{OUT.relative_to(ROOT)} is stale: run make selective-figures", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
