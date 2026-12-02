"""Write the first `data/manifests/leak_probe_access.json` (DECISIONS.md D058).

Run once. It adopts the Guard G-b evidence that was committed before the access protocol
existed and binds it to the tree it was measured on. Every value is read from git: the evidence
file and `data/manifests/gold_hashes.json` at the commit named, and the list of commits that
wrote the evidence file. `test_frozen` is not generated and nothing is measured.

    PYTHONPATH=src python scripts/leak_probe_adopt.py --commit <sha> --asserted-by D057 \
        --recorded-by D058 [--check]

The script refuses when the evidence file in the working tree is not the one of that commit, and
when the log already holds an access it would overwrite.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contabench.audit import leak_protocol as lp  # noqa: E402


def _git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout


def build(commit: str, asserted_by: str, recorded_by: str) -> dict:
    full = _git("rev-parse", f"{commit}^{{commit}}").decode().strip()
    evidence = _git("show", f"{full}:{lp.EVIDENCE_REL}")
    gold = json.loads(_git("show", f"{full}:{lp.GOLD_MANIFEST_REL}"))
    wrote = _git("log", "--format=%H", full, "--", lp.EVIDENCE_REL).decode().split()
    return lp.adopted_log(
        evidence_bytes=evidence,
        gold_manifest_at_commit=gold,
        evidence_commit=full,
        commits_that_wrote_evidence=wrote,
        asserted_by=asserted_by,
        recorded_by=recorded_by,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--commit", required=True)
    ap.add_argument("--asserted-by", required=True)
    ap.add_argument("--recorded-by", required=True)
    ap.add_argument("--check", action="store_true", help="compare the first record; write nothing")
    args = ap.parse_args()
    log = build(args.commit, args.asserted_by, args.recorded_by)
    path = ROOT / lp.ACCESS_LOG_REL
    if args.check:
        committed = json.loads(path.read_text(encoding="utf-8"))
        same = {**committed, "accesses": committed["accesses"][:1]} == log
        print(f"{lp.ACCESS_LOG_REL}: first record {'matches' if same else 'differs from'} git")
        return 0 if same else 1
    working = (ROOT / lp.EVIDENCE_REL).read_bytes()
    if lp.sha256_bytes(working) != log["accesses"][0]["evidence_sha256"]:
        print(f"{lp.EVIDENCE_REL} in the working tree is not the file of {args.commit}")
        return 1
    if path.exists() and len(json.loads(path.read_text(encoding="utf-8"))["accesses"]) > 1:
        print(f"{lp.ACCESS_LOG_REL} already records a later access; it is not rewritten")
        return 1
    path.write_text(lp.render(log), encoding="utf-8")
    print(f"wrote {lp.ACCESS_LOG_REL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
