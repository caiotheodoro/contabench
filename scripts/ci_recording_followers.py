#!/usr/bin/env python3
"""Rebuild the CI receipt, the exact CI input-provenance followers, the paper files and the reproducibility boundary, in dependency order.

`paper/generated/tab-provenance.tex` pins the digest of `data/manifests/ci_receipt.json`.
`data/integration/ci_run_displacement_operator_packet.json` pins the receipt and ledger hashes
it reads, `docs/CI_RUN_DISPLACEMENT_OWNER_PACKET.md` is rendered from the same packet without
those volatile hashes, and `data/integration/ci_recursive_conversion_readiness.json` pins its
four CI recording inputs in one-line references. After CI evidence is fetched, the receipt
must therefore be rebuilt before either follower.
`data/integration/ci_temporary_rows_displacement_decision_packet.json` joins those two
followers and pins their hashes, so it is rebuilt after both; its document prints no hash.
A CI-recording commit also carries a dated `DECISIONS.md` entry, and
`data/manifests/reproducibility_boundary.json` pins the hash of `DECISIONS.md` among its inputs:
the wave-17 final recording commit left that boundary stale because this fixed point did not own
it. The boundary reads neither the receipt nor the paper files, so it is rebuilt last in the same
pass. This runner makes that order executable and then repeats the complete regeneration pass until
the bytes of every output stop moving. One pass is enough on the present acyclic dependency
graph; the second pass is the proof that the fixed point was reached. If a later change makes
the outputs oscillate, the command fails instead of calling the last write a fixed point.

The runner writes only through the owning builders: `scripts/ci_receipt.py` for the receipt
and observations table, `scripts/paper.py` for `paper/generated`, and
`scripts/reproducibility_boundary.py` for the boundary manifest and document block. It fetches
nothing, calls no model, builds no split, runs no live RFB comparison and no probe, and decides
nothing about whether a recording state is acceptable (DECISIONS.md D144). Entries of
`DECISIONS.md` written outside a CI-recording commit can still stale the boundary; the fixed
point does not remove that obligation, it makes the recording path unable to forget it. The
displacement packet remains an undecided operator packet: rebuilding it records no run and
chooses no displacement policy.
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
import ci_recursive_conversion_readiness  # noqa: E402
import ci_run_displacement  # noqa: E402
import ci_temporary_rows_decision_packet  # noqa: E402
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
    """One complete pass in dependency order: receipt, CI input followers, paper, boundary."""
    ci_receipt.write_build(root, ci_receipt.build_receipt(root))
    ci_run_displacement.write_packet(root)
    ci_recursive_conversion_readiness.write_inventory(root)
    ci_temporary_rows_decision_packet.write_packet(root)
    paper.build(root)
    reproducibility_boundary.write_outputs(root)


def follower_outputs(root: Path) -> list[str]:
    """Every file the complete pass owns, whether or not it exists yet."""
    paper_outputs = {p.relative_to(root).as_posix() for p in (root / paper.GENERATED).glob("*.tex")}
    paper_outputs |= set(paper.render_all(root))
    return sorted(
        {
            ci_receipt.RECEIPT,
            ci_receipt.OBSERVATIONS_DOC,
            ci_run_displacement.OPERATOR_PACKET,
            ci_run_displacement.OWNER_PACKET_DOC,
            ci_recursive_conversion_readiness.OUT,
            ci_temporary_rows_decision_packet.OUT,
            ci_temporary_rows_decision_packet.DOC,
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
    sub.add_parser("build", help="rebuild the receipt, then the paper files, to a fixed point")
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
        "are byte-stable (receipt first, CI input-digest followers second, paper third, "
        "reproducibility boundary last); paper gate clean"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
