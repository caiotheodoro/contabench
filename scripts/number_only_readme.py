"""The README block of the number-only floor, written from `results/number_only_floor.json`.

No number in the block is typed: the script renders it from the artifact and puts it between
the two markers in `README.md`. `tests/test_number_only_floor.py` fails when the block is stale.

    python scripts/number_only_readme.py            # rewrite the block
    python scripts/number_only_readme.py --check    # fail if it differs
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = "results/number_only_floor.json"
BEGIN = "<!-- BEGIN GENERATED: number-only-floor -->"
END = "<!-- END GENERATED: number-only-floor -->"


def _arm_row(target: str, arm: str, strict: dict[str, Any]) -> str:
    efl = strict["efl_bps"]
    fields = strict["fields_accuracy"]
    return (
        f"| `{target}` | `{arm}` | `{strict['exact_accuracy']:.4f}` | "
        f"`{'n/a' if fields is None else format(fields, '.4f')}` | `{efl['mean']:.2f}` | "
        f"`[{efl['ci_low']:.2f}, {efl['ci_high']:.2f}]` |"
    )


def render(payload: dict[str, Any]) -> str:
    """The generated block, markers included."""
    lines = [
        BEGIN,
        "",
        "| Target split | Arm | Exact Acc | Fields Acc | `audit_strict` EFL (bps) "
        "| 95% Cluster CI (bps) |",
        "|---|---|---:|---:|---:|---|",
    ]
    for direction in payload["directions"]:
        target = direction["target_split"]
        for arm, data in direction["arms"].items():
            lines.append(_arm_row(target, arm, data["profiles"]["audit_strict"]))
        for arm, strict in direction["other_floors_audit_strict"].items():
            lines.append(_arm_row(target, arm, strict))
    lines += [
        "",
        "Answers right out of the items of the family, by what is copied "
        "(`number_only` / `number_blind_copy`; in brackets the lowest and highest count of the "
        f"control over `{payload['directions'][0]['controls_over_draws']['n_draws']}` keyed "
        "draws):",
        "",
        "| Target split | Family | Items | Field | By number | Blind to it | Blind, range |",
        "|---|---|---:|---|---:|---:|---|",
    ]
    for direction in payload["directions"]:
        target = direction["target_split"]
        by_number = direction["arms"]["number_only"]["by_family"]
        blind = direction["arms"]["number_blind_copy"]["by_family"]
        draws = direction["controls_over_draws"]["arms"]["number_blind_copy"]["families"]
        for family, row in by_number.items():
            for field, hits in row["field_hits"].items():
                span = draws[family][field]
                lines.append(
                    f"| `{target}` | `{family}` | `{row['n_items']}` | `{field}` | `{hits}` | "
                    f"`{blind[family]['field_hits'][field]}` | `[{span['min']}, {span['max']}]` |"
                )
    lines.append("")
    for direction in payload["directions"]:
        span = direction["controls_over_draws"]["arms"]["number_blind_scaled"][
            "efl_bps_audit_strict_mean"
        ]
        lines.append(
            f"- `{direction['target_split']}` answered from `{direction['reference_split']}`: "
            f"`number_blind_scaled` mean EFL over the draws runs from `{span['min']:.2f}` to "
            f"`{span['max']:.2f}` bps; "
            f"`{direction['arms']['number_only']['n_abstained_no_reference_item']}` of "
            f"`{direction['n_items']}` items had no reference item of their number."
        )
    lines += ["", END]
    return "\n".join(lines)


def block_of(readme: str) -> str | None:
    """The block between the markers as the README has it, or `None` if a marker is missing."""
    if readme.count(BEGIN) != 1 or readme.count(END) != 1:
        return None
    return readme[readme.index(BEGIN) : readme.index(END) + len(END)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    readme_path = ROOT / "README.md"
    readme = readme_path.read_text("utf-8")
    block = render(json.loads((ROOT / ARTIFACT).read_text("utf-8")))
    current = block_of(readme)
    if current is None:
        print("README.md has no number-only-floor markers", file=sys.stderr)
        return 1
    if args.check:
        if current != block:
            print("README.md: the number-only floor block is stale", file=sys.stderr)
            return 1
        print("README.md: the number-only floor block is current")
        return 0
    readme_path.write_text(readme.replace(current, block), "utf-8")
    print("README.md: number-only floor block written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
