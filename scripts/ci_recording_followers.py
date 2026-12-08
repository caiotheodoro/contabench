#!/usr/bin/env python3
"""Rebuild the CI receipt, the reproducibility boundary and the paper files, in dependency order.

`paper/generated/tab-provenance.tex` pins the digest of `data/manifests/ci_receipt.json`.
After CI evidence is fetched, the receipt must therefore be rebuilt before the paper files.
The reproducibility boundary of `scripts/reproducibility_boundary.py` binds the SHA-256 of
`DECISIONS.md` as a hashed input, because Guard G-b grant, withdrawal and renewal states are
parsed from the decision text; a recording commit carries a decision entry, so the boundary is
a follower of every recording commit and is rebuilt between the receipt and the paper files
(DECISIONS.md D271). The boundary depends on neither the receipt nor the paper files, and
nothing in this pass depends on the boundary, so the pass stays acyclic. This runner makes that
order executable and then repeats the complete regeneration pass until the bytes of every
output stop moving. One pass is enough on the present acyclic dependency graph; the second pass
is the proof that the fixed point was reached. If a later change makes the outputs oscillate,
the command fails instead of calling the last write a fixed point.

The runner writes only through the owning builders: `scripts/ci_receipt.py` for the receipt
and observations table, `scripts/reproducibility_boundary.py` for the static boundary, and
`scripts/paper.py` for `paper/generated`. The boundary rebuild runs no live RFB comparison, no
probe, no model and builds no `test_frozen` item. This runner fetches nothing, calls no model,
builds no split, and decides nothing about whether a recording state is acceptable
(DECISIONS.md D144).
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import ci_receipt  # noqa: E402
import reproducibility_boundary  # noqa: E402

import paper  # noqa: E402

MAX_PASSES = 4


class FixedPointError(RuntimeError):
    """The regeneration outputs did not reach a byte-stable fixed point."""


def snapshot(root: Path, outputs: list[str]) -> dict[str, str | None]:
    """SHA-256 of every output path, with `None` for a missing file."""
    out: dict[str, str | None] = {}
    for rel in outputs:
        path = root / rel
        out[rel] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    return out


def run_to_fixed_point(
    root: Path,
    regenerate: Callable[[Path], None],
    outputs: list[str],
    *,
    max_passes: int = MAX_PASSES,
) -> dict[str, Any]:
    """Run complete regeneration passes until one pass moves no output byte.

    The returned pass count is therefore one when the committed outputs were already current
    and two when the first pass repaired a stale output and the second proved stability.
    """
    if max_passes < 2:
        raise FixedPointError("a fixed point needs at least one pass and one stability pass")
    before = snapshot(root, outputs)
    for pass_number in range(1, max_passes + 1):
        regenerate(root)
        after = snapshot(root, outputs)
        if after == before:
            return {"passes": pass_number, "outputs": outputs, "fixed_point": True}
        before = after
    raise FixedPointError(
        f"no fixed point after {max_passes} complete regeneration passes; "
        "the outputs still moved, so the dependency graph is cyclic or a builder is not deterministic"
    )


def regenerate_once(root: Path) -> None:
    """One complete pass in dependency order: receipt first, boundary second, paper files last."""
    ci_receipt.write_build(root, ci_receipt.build_receipt(root))
    reproducibility_boundary.write_outputs(root)
    paper.build(root)


def follower_outputs(root: Path) -> list[str]:
    """Every file the complete pass owns, whether or not it exists yet."""
    paper_outputs = {p.relative_to(root).as_posix() for p in (root / paper.GENERATED).glob("*.tex")}
    paper_outputs |= set(paper.render_all(root))
    return sorted(
        {
            ci_receipt.RECEIPT,
            ci_receipt.OBSERVATIONS_DOC,
            reproducibility_boundary.MANIFEST_REL,
            reproducibility_boundary.DOC_REL,
            *paper_outputs,
        }
    )


def build(root: Path = ROOT) -> dict[str, Any]:
    """Rebuild the followers to a byte-stable fixed point, then run the paper gate."""
    outputs = follower_outputs(root)
    report = run_to_fixed_point(root, regenerate_once, outputs)
    problems = paper.check(root)
    if problems:
        raise paper.PaperError("; ".join(problems))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser(
        "build", help="rebuild the receipt, the boundary, then the paper files, to a fixed point"
    )
    args = parser.parse_args()
    try:
        if args.command == "build":
            report = build()
    except (FixedPointError, ci_receipt.EvidenceError, paper.PaperError) as exc:
        print(f"ci-recording-followers: {exc}", file=sys.stderr)
        return 1
    print(
        f"ci-recording-followers: fixed point after {report['passes']} complete pass"
        f"{'es' if report['passes'] != 1 else ''}; {len(report['outputs'])} outputs "
        "are byte-stable (receipt first, boundary second, paper last); paper gate clean"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
