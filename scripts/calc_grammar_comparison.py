"""Compare the Arm 2 calculator with the one it replaced, on generated expressions (D072).

The earlier calculator read an expression through the running interpreter's `ast`. It is kept,
byte for byte, as `tests/fixtures/calc_tool_v1.py` and is used by nothing but this comparison.
The generator writes only characters of the new calculator's alphabet, so what the comparison
can show is: an expression both accept with two values, an expression the earlier one accepted
and the new one refuses, the reverse, and refusals whose code differs. Text outside that
alphabet (a `#` comment, a backslash continuation) is covered by
`tests/test_strict_json_residuals.py`, case by case.

The `new` block of the output depends on this tree only. The `against_earlier` block depends on
the interpreter that ran the earlier module, which is the reason the module was replaced; the
block names the interpreter.

    python scripts/calc_grammar_comparison.py            # compare with the committed file
    python scripts/calc_grammar_comparison.py --write    # rewrite it
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contabench.harness import calc_tool  # noqa: E402

EARLIER = ROOT / "tests" / "fixtures" / "calc_tool_v1.py"
OUT = ROOT / "data" / "manifests" / "calc_grammar_comparison.json"
SEEDS: tuple[int, ...] = (1, 2)
N_PER_SEED = 20000

NUMBERS = (
    "0",
    "1",
    "2",
    "10",
    "100",
    "0.0925",
    "12.50",
    "1234.56",
    "3.14",
    "007",
    "1e3",
    "1_000",
    "1.",
    ".5",
    "0x10",
)
NAMES = ("round_half_up", "round_half_even", "min", "max", "abs", "x", "open", "True", "pow")
OPERATORS = (" + ", "-", " * ", "/", "+", " - ", " / ", "**", "//")
JOINS = (",", " ", ")", "(", "")
# A decimal literal with a leading zero, which the interpreter's grammar refuses.
_LEADING_ZERO = re.compile(r"(?<![0-9A-Za-z_.])0[0-9]")


def earlier_module() -> Any:
    spec = importlib.util.spec_from_file_location("calc_tool_v1", EARLIER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def expression(rng: random.Random, depth: int = 0) -> str:
    r = rng.random()
    if depth > 4 or r < 0.30:
        return rng.choice(NUMBERS)
    if r < 0.55:
        left = expression(rng, depth + 1)
        return left + rng.choice(OPERATORS) + expression(rng, depth + 1)
    if r < 0.65:
        return "(" + expression(rng, depth + 1) + ")"
    if r < 0.72:
        return rng.choice("+-") + expression(rng, depth + 1)
    if r < 0.92:
        name = rng.choice(NAMES)
        n_args = rng.choice((0, 1, 2, 2, 3))
        return name + "(" + ", ".join(expression(rng, depth + 1) for _ in range(n_args)) + ")"
    if r < 0.95:
        return rng.choice(NAMES)
    left = expression(rng, depth + 1)
    return left + rng.choice(JOINS) + expression(rng, depth + 1)


def expressions() -> list[str]:
    out: list[str] = []
    for seed in SEEDS:
        rng = random.Random(seed)
        out.extend(expression(rng) for _ in range(N_PER_SEED))
    return out


def new_block(texts: list[str]) -> dict[str, Any]:
    results = [calc_tool.tool_result(t) for t in texts]
    codes = Counter(str(r["erro"]) for r in results if not r["ok"])
    values = hashlib.sha256()
    for text, result in zip(texts, results, strict=True):
        values.update(json.dumps([text, result], sort_keys=True).encode("utf-8") + b"\n")
    return {
        "calc_version": calc_tool.CALC_VERSION,
        "n_expressions": len(texts),
        "n_accepted": sum(1 for r in results if r["ok"]),
        "refusal_codes": dict(sorted(codes.items())),
        "results_sha256": values.hexdigest(),
    }


def against_earlier(texts: list[str]) -> dict[str, Any]:
    earlier = earlier_module()
    counts: Counter[str] = Counter()
    pairs: Counter[str] = Counter()
    for text in texts:
        old, new = earlier.tool_result(text), calc_tool.tool_result(text)
        if old["ok"] and new["ok"]:
            counts["both_accept"] += 1
            counts["both_accept_values_differ"] += old["valor"] != new["valor"]
        elif old["ok"]:
            counts["earlier_accepts_new_refuses"] += 1
        elif new["ok"]:
            counts["new_accepts_earlier_refuses"] += 1
            counts["new_accepts_earlier_refuses_no_leading_zero"] += (
                _LEADING_ZERO.search(text) is None
            )
        elif old["erro"] == new["erro"]:
            counts["both_refuse_same_code"] += 1
        else:
            counts["both_refuse_other_code"] += 1
            pairs[f"{old['erro']} -> {new['erro']}"] += 1
    keys = (
        "both_accept",
        "both_accept_values_differ",
        "earlier_accepts_new_refuses",
        "new_accepts_earlier_refuses",
        "new_accepts_earlier_refuses_no_leading_zero",
        "both_refuse_same_code",
        "both_refuse_other_code",
    )
    return {
        "python": f"{sys.version_info.major}.{sys.version_info.minor}",
        **{key: int(counts[key]) for key in keys},
        "code_pairs_earlier_to_new": dict(sorted(pairs.items())),
    }


def build() -> dict[str, Any]:
    texts = expressions()
    return {
        "schema_version": "1.0.0",
        "decision": "D072",
        "earlier_module": {
            "path": EARLIER.relative_to(ROOT).as_posix(),
            "sha256": hashlib.sha256(EARLIER.read_bytes()).hexdigest(),
            "calc_version": earlier_module().CALC_VERSION,
        },
        "generator": {"seeds": list(SEEDS), "n_per_seed": N_PER_SEED},
        "new": new_block(texts),
        "against_earlier": against_earlier(texts),
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = build()
    if args.write:
        OUT.write_text(render(report), encoding="utf-8")
        print(f"calc-grammar-comparison: wrote {OUT.relative_to(ROOT)}")
        return 0
    committed = json.loads(OUT.read_text("utf-8"))
    same_python = committed["against_earlier"]["python"] == report["against_earlier"]["python"]
    for key in ("earlier_module", "generator", "new") + (
        ("against_earlier",) if same_python else ()
    ):
        if committed[key] != report[key]:
            print(
                f"calc-grammar-comparison: `{key}` differs from the committed file", file=sys.stderr
            )
            return 1
    for key in ("both_accept_values_differ", "earlier_accepts_new_refuses"):
        if report["against_earlier"][key] != 0:
            print(f"calc-grammar-comparison: {key} is not 0", file=sys.stderr)
            return 1
    note = (
        "" if same_python else " (earlier module ran on another interpreter: counts not compared)"
    )
    print(f"calc-grammar-comparison: matches the committed file{note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
