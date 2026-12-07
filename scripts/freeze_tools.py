"""Freeze tooling: a seed commitment that keeps the seed out of the tree, and a readiness check.

Nothing here generates `test_frozen`, calls a model or creates a tag. `docs/FREEZE.md` is the
checklist these commands serve.

    seed-new --secret PATH        draw a seed and a key into a file outside the repository
    seed-commit --secret PATH     print the commitment record (`--write` commits it to the tree)
    seed-verify --secret PATH     the committed record opens to the secret
    files-commit --secret PATH F  keyed digests of files, for hashes published before the reveal
    check                         compare data/manifests/freeze_readiness.json with the tree
    check --write                 rewrite it
    check --require-ready         also fail unless every item of the stage passes
    check --git                   print the checks that depend on the clone (tag, remote)
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

MANIFESTS = ROOT / "data" / "manifests"
READINESS = MANIFESTS / "freeze_readiness.json"
COMMITMENT = MANIFESTS / "frozen_seed_commitment.json"
REPRODUCTIONS = ROOT / "data" / "reproductions"
TAG = "prereg-v1"

SCHEME = "hmac-sha256"
SEED_LABEL = "contabench/test_frozen/seed/v1"
FILE_LABEL = "contabench/test_frozen/file/v1"
SEED_BITS = 128
MIN_SEED = 1 << 64
KEY_BYTES = 32
# Bounds the roadmap sets for the registered interval at the planned size; README.md
# "Remaining Pre-Freeze Gates" item 6 and DECISIONS.md D030 state the lower one.
COVERAGE_LOW, COVERAGE_HIGH = 0.93, 0.97
STAGES = ("before_tag", "before_run", "before_paper")


class FreezeError(Exception):
    pass


# --- seed commitment -------------------------------------------------------------------------


def _mac(key: bytes, label: str, payload: bytes) -> str:
    return hmac.new(key, label.encode() + b"\x00" + payload, hashlib.sha256).hexdigest()


def seed_commitment(seed: int, key: bytes) -> str:
    return _mac(key, SEED_LABEL, str(seed).encode())


def file_commitment(data: bytes, key: bytes) -> str:
    """A digest of a file that cannot be matched by enumerating candidate files without the key."""
    return _mac(key, FILE_LABEL, data)


def check_seed(seed: int, public_seeds: tuple[int, ...]) -> None:
    if seed in public_seeds:
        raise FreezeError("the seed is one of the seeds published in the tree")
    if seed < MIN_SEED:
        raise FreezeError(
            "the seed is below 2**64: a published hash of the split would allow a search for it"
        )


def _public_seeds() -> tuple[int, ...]:
    from contabench.generators.suite import SPLIT_SEEDS

    return tuple(SPLIT_SEEDS.values())


def _inside_repo(path: Path, root: Path = ROOT) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def new_secret(path: Path, root: Path = ROOT) -> None:
    if _inside_repo(path, root):
        raise FreezeError("the secret file must be outside the repository")
    if path.exists():
        raise FreezeError(f"{path} exists; a secret is never overwritten")
    seed = MIN_SEED + secrets.randbits(SEED_BITS)
    body = json.dumps({"seed": str(seed), "key_hex": secrets.token_hex(KEY_BYTES)}) + "\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(body)


def load_secret(path: Path, root: Path = ROOT) -> tuple[int, bytes]:
    if _inside_repo(path, root):
        raise FreezeError("the secret file must be outside the repository")
    raw = json.loads(path.read_text(encoding="utf-8"))
    seed, key = int(raw["seed"]), bytes.fromhex(raw["key_hex"])
    if len(key) != KEY_BYTES:
        raise FreezeError("the key is not 32 bytes")
    return seed, key


def commitment_record(seed: int, key: bytes, public_seeds: tuple[int, ...]) -> dict[str, Any]:
    check_seed(seed, public_seeds)
    return {
        "schema_version": "1.0.0",
        "scheme": SCHEME,
        "label": SEED_LABEL,
        "message": "label, a zero byte, then the seed in decimal",
        "split": "test_frozen",
        "commitment": seed_commitment(seed, key),
        "revealed": None,
    }


def record_problems(record: Any) -> list[str]:
    """A committed record is well-formed; a revealed one opens."""
    if not isinstance(record, dict):
        return ["the commitment record is not an object"]
    problems = []
    if record.get("scheme") != SCHEME or record.get("label") != SEED_LABEL:
        problems.append("unknown commitment scheme or label")
    digest = record.get("commitment")
    if not (
        isinstance(digest, str) and len(digest) == 64 and set(digest) <= set("0123456789abcdef")
    ):
        problems.append("the commitment is not a SHA-256 hex digest")
    revealed = record.get("revealed")
    if revealed is not None and not problems:
        try:
            seed, key = int(revealed["seed"]), bytes.fromhex(revealed["key_hex"])
        except (KeyError, TypeError, ValueError):
            problems.append("the revealed seed or key does not parse")
        else:
            if not hmac.compare_digest(seed_commitment(seed, key), digest):
                problems.append("the revealed seed and key do not open the commitment")
    return problems


def opens(record: dict[str, Any], seed: int, key: bytes) -> bool:
    return not record_problems(record) and hmac.compare_digest(
        seed_commitment(seed, key), record["commitment"]
    )


# --- readiness -------------------------------------------------------------------------------


def _json(root: Path, rel: str) -> Any:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def _claim_status(root: Path, cid: str) -> str:
    claims = _json(root, "data/claims/claims.json")["claims"]
    return next((c["status"] for c in claims if c["id"] == cid), "not registered")


def _c_lock_ci(root: Path) -> tuple[bool, str]:
    missing = [p for p in ("uv.lock", ".github/workflows/validate.yml") if not (root / p).exists()]
    return not missing, f"missing: {', '.join(missing)}" if missing else "both files are present"


def _c_replay(root: Path) -> tuple[bool, str]:
    receipt = _json(root, "data/manifests/replay_receipt.json")
    ok = receipt["passed"] is True and receipt["n_answers_refused"] == 0
    return ok, f"{receipt['n_reproduced']} of {receipt['n_artifacts']} artifacts reproduced"


def _c_rfb(root: Path) -> tuple[bool, str]:
    receipt = _json(root, "data/manifests/rfb_diff_fuzz_receipt.json")
    repos = _json(root, "data/manifests/rfb_repos_manifest.json")
    from contabench.validators.rfb_diff_fuzz import ENGINE_FILES

    # Parameterized copy of the digest in validators.rfb_diff_fuzz.engine_fingerprint: the
    # freeze check must evaluate the root it was handed, including an exported copy. A test
    # compares this value with the authoritative function on this checkout.
    digest = hashlib.sha256()
    for rel in ENGINE_FILES:
        digest.update(rel.encode("utf-8"))
        digest.update((root / "src" / "contabench" / rel).read_bytes())
    current_engine = digest.hexdigest()
    binding = current_engine == receipt["engine_sha256"]
    pinned = repos["repos"]["calculadora-rtc-regime-regular"]["commit_sha"]
    pin_matches = pinned == receipt["rfb_commit_sha"]
    ok = (
        receipt["passed"] is True
        and receipt["discrepancies"] == 0
        and receipt["negative_control"]["discrepancies"] > 0
        and binding
        and pin_matches
    )
    return ok, (
        f"passed={receipt['passed']}, discrepancies={receipt['discrepancies']}, "
        f"negative control discrepancies={receipt['negative_control']['discrepancies']}, "
        f"receipt-bound files={'unmoved' if binding else 'moved'}, "
        f"pin={'matches' if pin_matches else 'differs'}, fresh_live_comparison_run=false"
    )


def _c_claim(cid: str) -> Callable[[Path], tuple[bool, str]]:
    def check(root: Path) -> tuple[bool, str]:
        status = _claim_status(root, cid)
        return status == "supported", f"claim {cid} is {status}"

    return check


def _c_coverage(root: Path) -> tuple[bool, str]:
    cells = _json(root, "data/manifests/confirmatory_planted_effects.json")["cells"]
    rows = {k: v["coverage"] for k, v in cells.items() if k.startswith("coverage|")}
    outside = sorted(k for k, v in rows.items() if not COVERAGE_LOW <= v <= COVERAGE_HIGH)
    return bool(rows) and not outside, (
        f"{len(outside)} of {len(rows)} planted cells outside "
        f"[{COVERAGE_LOW}, {COVERAGE_HIGH}]" + (f": {'; '.join(outside)}" if outside else "")
    )


def _c_model_summary(root: Path) -> tuple[bool, str]:
    folder = root / "results" / "llm_runs"
    found = (
        sorted(p.name for p in folder.glob("*_val_cal_*_summary.json")) if folder.is_dir() else []
    )
    return bool(found), f"{len(found)} val_cal model-arm summaries under results/llm_runs"


def _c_prereg_title(root: Path) -> tuple[bool, str]:
    title = (root / "PRE-REGISTRATION.md").read_text(encoding="utf-8").splitlines()[0]
    return "draft" not in title.lower(), f"title line: {title.strip('# ').strip()}"


def _c_h4_signed(root: Path) -> tuple[bool, str]:
    """Reads files only: the record against the matrix, the packet, H4's block and DECISIONS.md.

    Whether the matrix and the packet are what the tree produces is `make h4-signoff-check`
    and `tests/test_h4_signoff.py`; nothing is generated here.
    """
    scripts = str(Path(__file__).resolve().parent)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import h4_signoff

    status, problems = h4_signoff.check_tree(root)
    if problems:
        more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
        return False, f"{h4_signoff.RECORD_REL}: {problems[0]}{more}"
    if status != "signed":
        return False, f"{h4_signoff.RECORD_REL} is unsigned: no level of D068 (a) to (d) is signed"
    record = _json(root, h4_signoff.RECORD_REL)
    return True, f"signed in {record['decision']}"


def _c_commitment(root: Path) -> tuple[bool, str]:
    path = root / COMMITMENT.relative_to(ROOT)
    if not path.exists():
        return False, "no commitment record in the tree"
    problems = record_problems(json.loads(path.read_text(encoding="utf-8")))
    return not problems, "; ".join(problems) or "record is well-formed"


def _c_frozen_hashed(root: Path) -> tuple[bool, str]:
    manifest = _json(root, "data/manifests/gold_hashes.json")
    hashed = "test_frozen" in manifest["splits"] or "test_frozen" in manifest.get("committed", {})
    return hashed, "test_frozen is hashed" if hashed else "test_frozen is listed under not_hashed"


def _c_leak_evidence(root: Path) -> tuple[bool, str]:
    """Reads files only: the engine is hashed, nothing is generated."""
    from contabench.audit import leak_protocol as lp

    log = _json(root, lp.ACCESS_LOG_REL)
    last = log["accesses"][-1]
    moved = lp.moved_since(last["binding"], lp.current_binding(root))
    origin = last["authorized_by"] or f"adopted from {last['evidence_commit'][:7]}"
    if last["kind"] != "authorized":
        return False, (
            f"access {last['n']} ({origin}) was authorized by no entry"
            + ("; it measured another engine" if moved["engine"] else "")
        )
    revoked_by = lp.read_decisions(
        (root / "DECISIONS.md").read_text(encoding="utf-8")
    ).revocations.get((last["authorized_by"], "leak_probe"))
    if revoked_by:
        return (
            False,
            f"access {last['n']} ({origin}) had its authorization withdrawn in {revoked_by}",
        )
    evidence = _json(root, lp.EVIDENCE_REL)
    if evidence.get("passed") is not True or any(
        evidence.get(key) != 0 for key in lp.GATED_EVIDENCE_KEYS
    ):
        return False, f"access {last['n']} ({origin}) measured an overlap: the gate did not pass"
    if not moved["engine"]:
        return True, f"access {last['n']} ({origin}) measured this engine"
    return False, (
        f"access {last['n']} ({origin}) measured another engine; since then "
        f"{len(moved['probe_sources'])} probe source files and "
        f"{len(moved['reference_items'])} dev/val_cal families moved"
    )


def _c_replay_admits(root: Path) -> tuple[bool, str]:
    from contabench.audit.replay import REPLAYABLE_SPLITS

    return "test_frozen" in REPLAYABLE_SPLITS, f"replay rebuilds {', '.join(REPLAYABLE_SPLITS)}"


def _c_no_frozen_rows(root: Path) -> tuple[bool, str]:
    found = sorted(
        p.relative_to(root).as_posix()
        for top in ("results", "data")
        for p in (root / top).rglob("*test_frozen*")
        if p.is_file() and "/raw/" not in p.as_posix()
    )
    return not found, f"{len(found)} files named for test_frozen under results/ and data/"


def _c_planted(root: Path) -> tuple[bool, str]:
    path = root / "data" / "manifests" / "claims_gate_mutation.json"
    if not path.exists():
        return False, "no planted-number report in the tree"
    report = json.loads(path.read_text(encoding="utf-8"))
    return report["gated_scopes_have_no_survivor"] is True, (
        f"{report['claim_evidence']['n_values']} claim values and "
        f"{report['gated_documents']['n_numbers']} document numbers planted, "
        f"{report['claim_evidence']['n_survivors'] + report['gated_documents']['n_survivors']} survived"
    )


def _c_paper_gated(root: Path) -> tuple[bool, str]:
    paper = root / "paper"
    if not paper.is_dir():
        return False, "no paper directory in the tree"
    gated = set(_json(root, "data/claims/claims.json")["gated_documents"])
    sources = [
        p.relative_to(root).as_posix()
        for p in sorted(paper.rglob("*"))
        if p.is_file() and p.suffix in (".md", ".tex", ".txt", ".bib")
    ]
    loose = [s for s in sources if s not in gated]
    return bool(sources) and not loose, f"{len(sources)} paper sources, {len(loose)} not gated"


def reproduction_reports(root: Path = ROOT) -> list[dict[str, Any]]:
    folder = root / REPRODUCTIONS.relative_to(ROOT)
    if not folder.is_dir():
        return []
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]


def _c_outside(root: Path) -> tuple[bool, str]:
    reports = reproduction_reports(root)
    outside = [r for r in reports if r.get("rehearsal") is False and r.get("passed") is True]
    return bool(outside), f"{len(reports)} reports, {len(outside)} passed and not a rehearsal"


def _manual(note: str) -> Callable[[Path], tuple[None, str]]:
    return lambda root: (None, note)


# (id, stage, what must hold, where it comes from, check). A check returns True, False, or None
# for an item only a person can sign; None never counts as passed.
ITEMS: tuple[tuple[str, str, str, str, Callable[[Path], tuple[bool | None, str]]], ...] = (
    (
        "lockfile-and-ci",
        "before_tag",
        "Dependencies are locked and CI runs the exit condition.",
        "CONTRACTS.md section 8",
        _c_lock_ci,
    ),
    (
        "replay-receipt",
        "before_tag",
        "Every committed result is rebuilt from committed rows.",
        "data/manifests/replay_receipt.json",
        _c_replay,
    ),
    (
        "rfb-receipt",
        "before_tag",
        "The live differential fuzz passed and its negative control was caught.",
        "data/manifests/rfb_diff_fuzz_receipt.json",
        _c_rfb,
    ),
    (
        "temporal-endpoint-ignores-date-blind-policies",
        "before_tag",
        "The temporal endpoint is zero for every scripted policy that ignores the date.",
        "data/claims/claims.json, C-ENDPOINT-DIRECTIONAL",
        _c_claim("C-ENDPOINT-DIRECTIONAL"),
    ),
    (
        "interval-coverage",
        "before_tag",
        "The registered interval covers within the stated bounds in every planted coverage cell.",
        "data/manifests/confirmatory_planted_effects.json",
        _c_coverage,
    ),
    (
        "model-arm-summary-on-current-gold",
        "before_tag",
        "The pipeline has produced a committed val_cal model-arm summary on the current gold.",
        "results/llm_runs; ISSUES.md issue 14",
        _c_model_summary,
    ),
    (
        "rehearsal-decision",
        "before_tag",
        "A rehearsal on val_cal with at least two frontier models ended in a decision entry in "
        "the wording fixed in advance.",
        "DECISIONS.md D030; ISSUES.md issue 10",
        _manual("no machine check: needs the rehearsal summaries and the dated entry"),
    ),
    (
        "gold-review-bound",
        "before_tag",
        "Independent professional review bounds the gold error at or below a value stated first.",
        "data/claims/claims.json, C-GOLD-REVIEW; ISSUES.md issue 1",
        _c_claim("C-GOLD-REVIEW"),
    ),
    (
        "prereg-not-a-draft",
        "before_tag",
        "PRE-REGISTRATION.md no longer calls itself a draft.",
        "PRE-REGISTRATION.md, first line",
        _c_prereg_title,
    ),
    (
        "h4-reading-signed",
        "before_tag",
        "The operator signed the reading of H4: one level for each choice D068 left open and a "
        "disposition of the confidence control, consistent with the sensitivity matrix.",
        "data/manifests/h4_signoff.json; docs/H4_SIGNOFF_PACKET.md; ISSUES.md issue 18",
        _c_h4_signed,
    ),
    (
        "prereg-one-claim-both-outcomes",
        "before_tag",
        "The registration states one claim, the population, what is written under each outcome, "
        "and what held-out means given that all prompts share a template.",
        "PRE-REGISTRATION.md; data/manifests/leak_probe.json",
        _manual(
            "no machine check: an outside reader confirms no hypothesis is true by construction"
        ),
    ),
    (
        "seed-decision",
        "before_tag",
        "A dated entry says whether the confirmatory split keeps the seed published in the tree "
        "or takes a committed private one.",
        "CONTRACTS.md section 5; src/contabench/generators/suite.py SPLIT_SEEDS",
        _manual("no machine check: the operator's decision, recorded in DECISIONS.md"),
    ),
    (
        "seed-commitment",
        "before_tag",
        "If the seed is private, its commitment is in the tree and the seed is not.",
        "data/manifests/frozen_seed_commitment.json",
        _c_commitment,
    ),
    (
        "no-frozen-answer-in-tree",
        "before_tag",
        "No answer file or summary for test_frozen exists before the tag.",
        "results/, data/",
        _c_no_frozen_rows,
    ),
    (
        "claims-gate-catches-planted-numbers",
        "before_tag",
        "A wrong number planted in any gated document or claim value fails the claims gate.",
        "data/manifests/claims_gate_mutation.json",
        _c_planted,
    ),
    (
        "leak-evidence-current",
        "before_tag",
        "The Guard G-b counts in the tree were measured on the engine being tagged, by an "
        "access a decision entry authorized.",
        "data/manifests/leak_probe_access.json; DECISIONS.md D058",
        _c_leak_evidence,
    ),
    (
        "frozen-split-hashed",
        "before_run",
        "Hashes of the confirmatory split are committed before any model is scored on it.",
        "data/manifests/gold_hashes.json; DECISIONS.md D026 reversal clause",
        _c_frozen_hashed,
    ),
    (
        "replay-admits-frozen-split",
        "before_run",
        "Replay can rebuild a test_frozen summary, so a second party can re-score the run.",
        "src/contabench/audit/replay.py REPLAYABLE_SPLITS",
        _c_replay_admits,
    ),
    (
        "outside-reproduction",
        "before_paper",
        "A party outside the project re-scored from raw rows on a clean export and the report "
        "is committed.",
        "data/reproductions/",
        _c_outside,
    ),
    (
        "paper-sources-gated",
        "before_paper",
        "Every paper source is a gated document of the claims gate.",
        "data/claims/claims.json gated_documents",
        _c_paper_gated,
    ),
)


def readiness(root: Path = ROOT) -> dict[str, Any]:
    items = []
    for ident, stage, statement, source, check in ITEMS:
        passed, detail = check(root)
        status = "manual" if passed is None else ("pass" if passed else "fail")
        items.append(
            {
                "id": ident,
                "stage": stage,
                "statement": statement,
                "source": source,
                "status": status,
                "detail": detail,
            }
        )
    by_stage = {
        stage: {
            status: sum(i["stage"] == stage and i["status"] == status for i in items)
            for status in ("pass", "fail", "manual")
        }
        for stage in STAGES
    }
    return {
        "schema_version": "1.0.0",
        "what": "freeze readiness read from committed files; no model, no test_frozen, no tag",
        "tag": TAG,
        "ready_to_tag": all(i["status"] == "pass" for i in items if i["stage"] == "before_tag"),
        "by_stage": by_stage,
        "items": items,
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def render_table(report: dict[str, Any]) -> str:
    out = ["| Item | Stage | Must hold | Read from | Today | Detail |", "|---|---|---|---|---|---|"]
    for i in report["items"]:
        out.append(
            f"| `{i['id']}` | {i['stage'].replace('_', ' ')} | {i['statement']} | {i['source']} "
            f"| {i['status']} | {i['detail'].replace('|', '\\|')} |"
        )
    return "\n".join(out) + "\n"


def _git(*args: str) -> tuple[int, str]:
    proc = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    return proc.returncode, proc.stdout.strip()


def git_checks() -> list[tuple[str, bool, str]]:
    """Checks that depend on the clone. Printed, never written to the manifest."""
    code, sha = _git("rev-parse", "-q", "--verify", f"refs/tags/{TAG}^{{commit}}")
    local = code == 0
    rows = [(f"tag {TAG} exists in this clone", local, sha or "absent")]
    code, out = _git("ls-remote", "--tags", "origin", TAG)
    rows.append(
        (f"tag {TAG} is on origin", code == 0 and bool(out), out.split()[0] if out else "absent")
    )
    if local:
        code, _ = _git("merge-base", "--is-ancestor", sha, "HEAD")
        rows.append(("the tagged commit is an ancestor of HEAD", code == 0, sha))
        for path in ("PRE-REGISTRATION.md", "data/manifests/frozen_seed_commitment.json"):
            code, _ = _git("diff", "--quiet", TAG, "HEAD", "--", path)
            rows.append((f"{path} is unchanged since the tag", code == 0, path))
    code, out = _git("status", "--porcelain")
    rows.append(
        ("the working tree is clean", code == 0 and not out, f"{len(out.splitlines())} paths")
    )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("seed-new", "seed-commit", "seed-verify", "files-commit"):
        p = sub.add_parser(name)
        p.add_argument("--secret", type=Path, required=True)
        if name == "seed-commit":
            p.add_argument("--write", action="store_true")
        if name == "files-commit":
            p.add_argument("files", type=Path, nargs="+")
    p = sub.add_parser("check")
    p.add_argument("--write", action="store_true")
    p.add_argument("--require-ready", choices=STAGES)
    p.add_argument("--git", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "seed-new":
            new_secret(args.secret)
            print(f"wrote {args.secret} (mode 600); keep it outside every repository")
        elif args.cmd == "seed-commit":
            seed, key = load_secret(args.secret)
            text = render(commitment_record(seed, key, _public_seeds()))
            if args.write:
                if COMMITMENT.exists():
                    raise FreezeError(
                        f"{COMMITMENT.relative_to(ROOT)} exists; it is never replaced"
                    )
                COMMITMENT.write_text(text, encoding="utf-8")
            sys.stdout.write(text)
        elif args.cmd == "seed-verify":
            seed, key = load_secret(args.secret)
            record = json.loads(COMMITMENT.read_text(encoding="utf-8"))
            if not opens(record, seed, key):
                raise FreezeError("the secret does not open the committed record")
            print("seed-verify: the secret opens the committed record")
        elif args.cmd == "files-commit":
            _, key = load_secret(args.secret)
            digests = {p.name: file_commitment(p.read_bytes(), key) for p in args.files}
            sys.stdout.write(render({"scheme": SCHEME, "label": FILE_LABEL, "files": digests}))
        else:
            return _check(args)
    except (FreezeError, OSError, ValueError, KeyError) as exc:
        print(f"freeze: {exc}", file=sys.stderr)
        return 1
    return 0


def _check(args: argparse.Namespace) -> int:
    report = readiness()
    text = render(report)
    if args.write:
        READINESS.write_text(text, encoding="utf-8")
    elif not READINESS.exists() or READINESS.read_text(encoding="utf-8") != text:
        print(f"freeze: {READINESS.relative_to(ROOT)} is stale; run with --write", file=sys.stderr)
        return 1
    for stage, counts in report["by_stage"].items():
        print(f"freeze-check: {stage}: " + ", ".join(f"{n} {s}" for s, n in counts.items()))
    code = 0
    if args.git:
        for label, ok, detail in git_checks():
            print(f"freeze-check: git: {'pass' if ok else 'fail'}: {label} ({detail})")
    if args.require_ready:
        upto = STAGES[: STAGES.index(args.require_ready) + 1]
        open_items = [i for i in report["items"] if i["stage"] in upto and i["status"] != "pass"]
        for i in open_items:
            print(f"freeze: not ready: {i['id']}: {i['status']}: {i['detail']}", file=sys.stderr)
        code = 1 if open_items else 0
    return code


if __name__ == "__main__":
    raise SystemExit(main())
