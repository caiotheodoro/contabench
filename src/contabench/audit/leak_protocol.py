"""Guard G-b without a standing access to `test_frozen` (DECISIONS.md D058).

Two things used to be one step. They are separate here.

- **The probe** (`run_authorized_probe`) builds `test_frozen` in memory, counts its overlap with
  `dev` and `val_cal`, writes the counts to `data/manifests/leak_probe.json` and appends one
  record to `data/manifests/leak_probe_access.json`. It needs a `FrozenAccess` for the purpose
  `leak_probe`, which only a `DECISIONS.md` entry can grant. No item of the split is written.
- **The check** (`check`) is what `make validate` runs. It never builds `test_frozen`. It
  verifies that the committed evidence is the file the last recorded access wrote, that the
  evidence passed, says whether the tree has moved since (the evidence is then `stale`), and
  gates the same decision-content overlap between `dev` and `val_cal`.

`stale` does not fail the check: a changed engine does not license a new access. It fails
`check(require_current=True)`, which the freeze checklist reads.

The `dev` against `val_cal` count is not a measurement of `test_frozen`. It shows that the
generator separates the two splits anyone may build; it says nothing about the third.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from contabench.audit.contamination import _decision_tuple, run_leak_probe
from contabench.audit.provenance import (
    MANIFEST_N_PER_FAMILY,
    REPO_ROOT,
    engine_fingerprint_full,
    sha256_bytes,
)
from contabench.frozen import (
    FROZEN_SPLIT,
    FrozenAccess,
    FrozenSplitAccessError,
    authorizations,
)
from contabench.generators.suite import generate_full_split
from contabench.schema import TaskInstance

SCHEMA_VERSION = "1.0.0"
PROTOCOL = "DECISIONS.md D058"
EVIDENCE_REL = "data/manifests/leak_probe.json"
ACCESS_LOG_REL = "data/manifests/leak_probe_access.json"
GOLD_MANIFEST_REL = "data/manifests/gold_hashes.json"
REFERENCE_SPLITS: tuple[str, ...] = ("dev", "val_cal")
N_PER_FAMILY = MANIFEST_N_PER_FAMILY
THRESHOLD = 0.50
# The files whose text decides which items a seed yields and how overlap is counted. A change
# to any other fingerprinted file moves `engine_sha256` only.
PROBE_SOURCE_PREFIX = "src/contabench/generators/"
PROBE_SOURCE_FILES: tuple[str, ...] = ("src/contabench/audit/contamination.py",)
KINDS: tuple[str, ...] = ("adopted", "authorized")
GATED_EVIDENCE_KEYS: tuple[str, ...] = ("exact_sha256_overlap", "decision_tuple_overlap")


def render(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def render_evidence(report: dict[str, Any]) -> str:
    """The bytes of `leak_probe.json`, as the probe has always written them."""
    return json.dumps(report, indent=2) + "\n"


def is_probe_source(rel: str) -> bool:
    return rel.startswith(PROBE_SOURCE_PREFIX) or rel in PROBE_SOURCE_FILES


def binding_from(engine: dict[str, Any], gold_manifest: dict[str, Any]) -> dict[str, Any]:
    """What the evidence is evidence of: the engine, the probe's sources, the reference items."""
    return {
        "engine_sha256": engine["sha256"],
        "probe_sources": {
            rel: sha for rel, sha in sorted(engine["files"].items()) if is_probe_source(rel)
        },
        "reference_items": {
            split: {
                family: entry["items_sha256"]
                for family, entry in sorted(gold_manifest["splits"][split]["families"].items())
            }
            for split in REFERENCE_SPLITS
        },
    }


def current_binding(root: Path = REPO_ROOT) -> dict[str, Any]:
    """Binding of this tree. Engine and sources are hashed from the files; the reference item
    hashes are the committed ones, which `make gold-check` holds to the tree. Nothing is built."""
    gold = json.loads((root / GOLD_MANIFEST_REL).read_text(encoding="utf-8"))
    return binding_from(engine_fingerprint_full(root), gold)


def moved_since(recorded: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    old_src, new_src = recorded["probe_sources"], current["probe_sources"]
    old_ref, new_ref = recorded["reference_items"], current["reference_items"]
    families = sorted(
        f"{split}/{family}"
        for split in sorted(set(old_ref) | set(new_ref))
        for family in sorted(set(old_ref.get(split, {})) | set(new_ref.get(split, {})))
        if old_ref.get(split, {}).get(family) != new_ref.get(split, {}).get(family)
    )
    return {
        "engine": recorded["engine_sha256"] != current["engine_sha256"],
        "probe_sources": sorted(
            rel for rel in set(old_src) | set(new_src) if old_src.get(rel) != new_src.get(rel)
        ),
        "reference_items": families,
    }


def decision_overlap(reference: list[TaskInstance], target: list[TaskInstance]) -> dict[str, Any]:
    """The two gated counts of Guard G-b between any two item lists. No MinHash."""
    ref_tuples = {_decision_tuple(it) for it in reference}
    hits: dict[str, int] = {}
    for it in target:
        if _decision_tuple(it) in ref_tuples:
            hits[it.family] = hits.get(it.family, 0) + 1
    signatures = {it.signature_sha256 for it in reference}
    return {
        "exact_sha256_overlap": len(signatures & {it.signature_sha256 for it in target}),
        "decision_tuple_overlap": sum(hits.values()),
        "decision_tuple_overlap_by_family": dict(sorted(hits.items())),
    }


def reference_proxy() -> dict[str, Any]:
    """Decision-content overlap of `val_cal` against `dev`. Builds neither item of `test_frozen`."""
    dev, _ = generate_full_split("dev", n_per_family=N_PER_FAMILY)
    cal, _ = generate_full_split("val_cal", n_per_family=N_PER_FAMILY)
    return {
        "reference": "dev",
        "target": "val_cal",
        "n_reference": len(dev),
        "n_target": len(cal),
        **decision_overlap(dev, cal),
        "measures_test_frozen": False,
    }


def access_log_problems(log: dict[str, Any], decisions_text: str) -> list[str]:
    """Structural problems of the access log. Empty is well-formed."""
    problems: list[str] = []
    if log.get("schema_version") != SCHEMA_VERSION:
        problems.append(f"schema_version is not {SCHEMA_VERSION}")
    if log.get("evidence_path") != EVIDENCE_REL:
        problems.append(f"evidence_path is not {EVIDENCE_REL}")
    accesses = log.get("accesses")
    if not isinstance(accesses, list) or not accesses:
        return [*problems, "accesses is empty: the evidence has no recorded origin"]
    granted = set(authorizations(decisions_text))
    for i, rec in enumerate(accesses, start=1):
        where = f"accesses[{i}]"
        if rec.get("n") != i:
            problems.append(f"{where}: n is {rec.get('n')!r}; records are numbered from 1 in order")
        if rec.get("purpose") != "leak_probe":
            problems.append(f"{where}: purpose is not leak_probe")
        kind = rec.get("kind")
        if kind not in KINDS:
            problems.append(f"{where}: kind {kind!r} is not one of {KINDS}")
        if kind == "adopted" and i != 1:
            problems.append(f"{where}: only the first record may adopt evidence that predates D058")
        if kind == "adopted" and rec.get("authorized_by") is not None:
            problems.append(f"{where}: an adopted record was authorized by no entry")
        if kind == "authorized" and (rec.get("authorized_by"), "leak_probe") not in granted:
            problems.append(
                f"{where}: entry {rec.get('authorized_by')!r} does not authorize a leak probe"
            )
        if not isinstance(rec.get("evidence_sha256"), str) or len(rec["evidence_sha256"]) != 64:
            problems.append(f"{where}: evidence_sha256 is not a SHA-256")
        bound = rec.get("binding")
        if not isinstance(bound, dict) or set(bound) != {
            "engine_sha256",
            "probe_sources",
            "reference_items",
        }:
            problems.append(
                f"{where}: binding lacks the engine, the sources or the reference items"
            )
    return problems


def check(root: Path = REPO_ROOT, require_current: bool = False) -> dict[str, Any]:
    """The `make validate` step. Never builds `test_frozen`; writes nothing."""
    problems: list[str] = []
    evidence_bytes = (root / EVIDENCE_REL).read_bytes()
    evidence = json.loads(evidence_bytes)
    log = json.loads((root / ACCESS_LOG_REL).read_text(encoding="utf-8"))
    decisions_text = (root / "DECISIONS.md").read_text(encoding="utf-8")
    problems += access_log_problems(log, decisions_text)

    last = log["accesses"][-1] if log.get("accesses") else {}
    evidence_sha = sha256_bytes(evidence_bytes)
    if last and evidence_sha != last.get("evidence_sha256"):
        problems.append(
            f"{EVIDENCE_REL} is not the file the last recorded access wrote; it changes only "
            "through an authorized probe"
        )
    for key in GATED_EVIDENCE_KEYS:
        if evidence.get(key) != 0:
            problems.append(f"{EVIDENCE_REL}: {key} is {evidence.get(key)!r}, not 0")
    if evidence.get("passed") is not True:
        problems.append(f"{EVIDENCE_REL}: passed is not true")

    moved = (
        moved_since(last["binding"], current_binding(root))
        if isinstance(last.get("binding"), dict)
        else {"engine": True, "probe_sources": [], "reference_items": []}
    )
    state = "stale" if moved["engine"] else "current"
    if require_current and state != "current":
        problems.append(
            "the Guard G-b evidence was measured on another engine; a current measurement needs "
            "an authorized probe (DECISIONS.md D058)"
        )

    proxy = reference_proxy()
    for key in GATED_EVIDENCE_KEYS:
        if proxy[key] != 0:
            problems.append(f"val_cal against dev: {key} is {proxy[key]}, not 0")

    return {
        "protocol": PROTOCOL,
        "test_frozen_built": False,
        "evidence": {
            "path": EVIDENCE_REL,
            "sha256": evidence_sha,
            "n_test": evidence.get("n_test"),
            **{key: evidence.get(key) for key in GATED_EVIDENCE_KEYS},
            "passed": evidence.get("passed"),
            "state": state,
            "moved_since_measured": moved,
            "last_access": {
                key: last.get(key)
                for key in ("n", "kind", "authorized_by", "asserted_by", "evidence_commit")
            },
            "n_accesses_recorded": len(log.get("accesses") or []),
        },
        "dev_val_cal": proxy,
        "problems": problems,
        "passed": not problems,
    }


def run_authorized_probe(
    access: FrozenAccess | None, root: Path = REPO_ROOT, write: bool = True
) -> dict[str, Any]:
    """Build `test_frozen` in memory once, count overlap, record the access. Returns the counts.

    The access record is appended whether or not the gate passes: a failed probe was still an
    access, and its counts are the evidence.
    """
    if not isinstance(access, FrozenAccess) or access.purpose != "leak_probe":
        raise FrozenSplitAccessError(
            f"the leak probe builds {FROZEN_SPLIT}; it needs an access authorized for 'leak_probe'"
        )
    log_path = root / ACCESS_LOG_REL
    log = json.loads(log_path.read_text(encoding="utf-8"))
    dev, _ = generate_full_split("dev", n_per_family=N_PER_FAMILY)
    cal, _ = generate_full_split("val_cal", n_per_family=N_PER_FAMILY)
    frozen, _ = generate_full_split(FROZEN_SPLIT, n_per_family=N_PER_FAMILY, frozen_access=access)
    report = run_leak_probe(dev + cal, frozen, max_jaccard_threshold=THRESHOLD)
    del frozen
    if write:
        text = render_evidence(report)
        log["accesses"].append(
            {
                "n": len(log["accesses"]) + 1,
                "kind": "authorized",
                "purpose": "leak_probe",
                "authorized_by": access.decision,
                "n_per_family": N_PER_FAMILY,
                "evidence_sha256": sha256_bytes(text.encode("utf-8")),
                "binding": current_binding(root),
            }
        )
        (root / EVIDENCE_REL).write_text(text, encoding="utf-8")
        log_path.write_text(render(log), encoding="utf-8")
    return report


def adopted_log(
    *,
    evidence_bytes: bytes,
    gold_manifest_at_commit: dict[str, Any],
    evidence_commit: str,
    commits_that_wrote_evidence: list[str],
    asserted_by: str,
    recorded_by: str,
) -> dict[str, Any]:
    """The first access log: evidence that predates D058, bound to the tree it was measured on.

    Every value is read from a committed file at `evidence_commit`. Nothing is measured.
    """
    return {
        "schema_version": SCHEMA_VERSION,
        "protocol": PROTOCOL,
        "evidence_path": EVIDENCE_REL,
        "parameters": {
            "reference_splits": list(REFERENCE_SPLITS),
            "target_split": FROZEN_SPLIT,
            "n_per_family": N_PER_FAMILY,
            "threshold": THRESHOLD,
            "seeds": "SPLIT_SEEDS of src/contabench/generators/suite.py",
        },
        "before_protocol": {
            "accesses_counted": False,
            "statement": (
                "Until D058 every run of `make validate`, of `make leak-probe` and of the test "
                "suite built test_frozen in memory. Those runs were not logged and cannot be "
                "counted. The commits listed are the ones that wrote the evidence file; each "
                "implies at least one run."
            ),
            "commits_that_wrote_the_evidence_file": commits_that_wrote_evidence,
        },
        "accesses": [
            {
                "n": 1,
                "kind": "adopted",
                "purpose": "leak_probe",
                "authorized_by": None,
                "asserted_by": asserted_by,
                "recorded_by": recorded_by,
                "evidence_commit": evidence_commit,
                "reproduced_since": False,
                "n_per_family": N_PER_FAMILY,
                "evidence_sha256": sha256_bytes(evidence_bytes),
                "binding": binding_from(gold_manifest_at_commit["engine"], gold_manifest_at_commit),
            }
        ],
    }
