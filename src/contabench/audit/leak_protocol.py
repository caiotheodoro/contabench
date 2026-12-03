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

Since DECISIONS.md D076: the probe has no mode that builds the split and leaves no record; it
refuses before the split is built when the ledger, the manifests or the authorization are not
in order (`preflight_problems`); one entry authorizes one probe; a probe whose authorization
was withdrawn afterwards keeps its record and its evidence reads `revoked`; and the ledger of a
tree must extend the ledger of every earlier tree (`ledger_extends`).

Since DECISIONS.md D088: the check and the preflight also read the generators' source for a
function that would build the split without asking (`audit.frozen_guards`); the build happens
inside a `frozen.probe_session`, outside which an access for `leak_probe` builds nothing; and
the check says why the evidence is not usable (`freshness`), naming what moved. No reason for
staleness is milder than another at the freeze: only `current`, measured by an authorized
access, with a passed gate, is usable.

The `dev` against `val_cal` count is not a measurement of `test_frozen`. It shows that the
generator separates the two splits anyone may build; it says nothing about the third.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from contabench.audit import frozen_guards
from contabench.audit.contamination import _decision_tuple, run_leak_probe
from contabench.audit.provenance import (
    MANIFEST_N_PER_FAMILY,
    REPO_ROOT,
    engine_fingerprint_full,
    hash_split,
    sha256_bytes,
)
from contabench.frozen import (
    FROZEN_SPLIT,
    FrozenAccess,
    FrozenSplitAccessError,
    probe_session,
    read_decisions,
)
from contabench.generators.suite import generate_full_split
from contabench.schema import TaskInstance, TemporalTrajectory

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
GATE_KEYS: tuple[str, ...] = (*GATED_EVIDENCE_KEYS, "passed")
# `current`: measured on this engine. `stale`: measured on another. `revoked`: the entry that
# authorized the measurement was withdrawn after it; the record stays, the evidence is not
# evidence. `revoked` is reported before `stale`.
STATES: tuple[str, ...] = ("current", "stale", "revoked")
# The parts of the ledger a later tree may not change (`ledger_extends`).
LEDGER_HEADER_KEYS: tuple[str, ...] = (
    "schema_version",
    "protocol",
    "evidence_path",
    "parameters",
    "before_protocol",
)
BINDING_KEYS = frozenset({"engine_sha256", "probe_sources", "reference_items"})
# Why evidence is not usable at the freeze (DECISIONS.md D088), in the order reported. Each is
# sufficient by itself; none is milder than another.
FRESHNESS_REASONS: dict[str, str] = {
    "authorization_withdrawn": "the entry that authorized the measurement was withdrawn",
    "binding_unreadable": "the record does not say which engine and items were measured",
    "reference_items_moved": "dev or val_cal items are not the ones the split was counted against",
    "item_sources_moved": "a file that decides which items a seed yields, or how overlap is "
    "counted, changed since the measurement",
    "engine_moved": "the engine fingerprint is not the one measured on",
    "adopted_not_measured": "the evidence was adopted from before D058, not measured by an "
    "access an entry authorized",
    "not_reproduced": "nobody has reproduced the adopted evidence",
    "gate_not_passed": "the evidence does not show a passed gate",
}
# What moved, for evidence whose state is `stale`; the widest class that applies is reported.
# `engine_only`: neither the reference items nor a probe source moved. That is a reason to
# expect the same counts from a new probe. It is not a measurement and is not usable.
# `unknown`: the record has no readable binding, so what moved cannot be said.
STALENESS_CLASSES: tuple[str, ...] = ("unknown", "reference_items", "item_sources", "engine_only")


def ledger_parameters() -> dict[str, Any]:
    """The `parameters` block of the ledger: what every recorded probe measured."""
    return {
        "reference_splits": list(REFERENCE_SPLITS),
        "target_split": FROZEN_SPLIT,
        "n_per_family": N_PER_FAMILY,
        "threshold": THRESHOLD,
        "seeds": "SPLIT_SEEDS of src/contabench/generators/suite.py",
    }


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


def freshness(
    last: dict[str, Any],
    evidence: dict[str, Any],
    moved: dict[str, Any] | None,
    revoked_by: str | None,
) -> dict[str, Any]:
    """Why the evidence is or is not usable at the freeze. Pure: reads its arguments only.

    `moved` is `moved_since(record binding, tree binding)`, or `None` when the record carries
    no readable binding. `usable_at_freeze` is true only with no reason at all.
    """
    reasons: list[str] = []
    if revoked_by:
        reasons.append("authorization_withdrawn")
    if moved is None:
        reasons.append("binding_unreadable")
    else:
        if moved["reference_items"]:
            reasons.append("reference_items_moved")
        if moved["probe_sources"]:
            reasons.append("item_sources_moved")
        if moved["engine"]:
            reasons.append("engine_moved")
    if last.get("kind") != "authorized":
        reasons.append("adopted_not_measured")
        if last.get("reproduced_since") is not True:
            reasons.append("not_reproduced")
    if evidence.get("passed") is not True or any(
        evidence.get(key) != 0 for key in GATED_EVIDENCE_KEYS
    ):
        reasons.append("gate_not_passed")
    engine_moved = moved is None or moved["engine"]
    state = "revoked" if revoked_by else "stale" if engine_moved else "current"
    staleness = None
    if state == "stale":
        staleness = (
            "unknown"
            if moved is None
            else "reference_items"
            if moved["reference_items"]
            else "item_sources"
            if moved["probe_sources"]
            else "engine_only"
        )
    return {
        "state": state,
        "staleness": staleness,
        "reasons": [key for key in FRESHNESS_REASONS if key in reasons],
        "usable_at_freeze": not reasons,
        "needs": None
        if not reasons
        else "one authorized probe on the engine to be tagged (make leak-probe DECISION=<id>)",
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
    if log.get("parameters") != ledger_parameters():
        problems.append("parameters are not the ones the probe measures with")
    accesses = log.get("accesses")
    if not isinstance(accesses, list) or not accesses:
        return [*problems, "accesses is empty: the evidence has no recorded origin"]
    granted = set(read_decisions(decisions_text).grants)
    spent: dict[str, int] = {}
    for i, rec in enumerate(accesses, start=1):
        where = f"accesses[{i}]"
        if not isinstance(rec, dict):
            problems.append(f"{where}: not a record")
            continue
        if rec.get("n") != i:
            problems.append(f"{where}: n is {rec.get('n')!r}; records are numbered from 1 in order")
        if rec.get("purpose") != "leak_probe":
            problems.append(f"{where}: purpose is not leak_probe")
        if rec.get("n_per_family") != N_PER_FAMILY:
            problems.append(f"{where}: n_per_family is not {N_PER_FAMILY}")
        kind = rec.get("kind")
        if kind not in KINDS:
            problems.append(f"{where}: kind {kind!r} is not one of {KINDS}")
        if kind == "adopted" and i != 1:
            problems.append(f"{where}: only the first record may adopt evidence that predates D058")
        if kind == "adopted" and rec.get("authorized_by") is not None:
            problems.append(f"{where}: an adopted record was authorized by no entry")
        if kind == "authorized":
            entry = rec.get("authorized_by")
            if (entry, "leak_probe") not in granted:
                problems.append(f"{where}: entry {entry!r} does not authorize a leak probe")
            elif entry in spent:
                problems.append(
                    f"{where}: entry {entry} already authorized accesses[{spent[entry]}]; one "
                    "entry authorizes one probe (DECISIONS.md D076)"
                )
            else:
                spent[entry] = i
        if not isinstance(rec.get("evidence_sha256"), str) or len(rec["evidence_sha256"]) != 64:
            problems.append(f"{where}: evidence_sha256 is not a SHA-256")
        bound = rec.get("binding")
        if not isinstance(bound, dict) or set(bound) != BINDING_KEYS:
            problems.append(
                f"{where}: binding lacks the engine, the sources or the reference items"
            )
        elif not isinstance(bound["reference_items"], dict) or set(bound["reference_items"]) != set(
            REFERENCE_SPLITS
        ):
            problems.append(f"{where}: binding does not name the items of {REFERENCE_SPLITS}")
        gate = rec.get("gate")
        if gate is not None and (not isinstance(gate, dict) or set(gate) != set(GATE_KEYS)):
            problems.append(f"{where}: gate is not the two gated counts and the verdict")
    return problems


def ledger_extends(earlier: dict[str, Any], later: dict[str, Any]) -> list[str]:
    """Problems that make `later` something other than `earlier` with records appended.

    A record is never edited or removed: the access it names took place. A probe that should
    not count is withdrawn in `DECISIONS.md` (`REVOKES-TEST-FROZEN-ACCESS`), not in the ledger.
    """
    problems = [
        f"{key} was changed" for key in LEDGER_HEADER_KEYS if earlier.get(key) != later.get(key)
    ]
    old, new = earlier.get("accesses") or [], later.get("accesses") or []
    if len(new) < len(old):
        problems.append(f"{len(old) - len(new)} recorded accesses were removed")
    for i, (a, b) in enumerate(zip(old, new, strict=False), start=1):
        if a != b:
            problems.append(f"accesses[{i}] was edited")
    return problems


def spent_authorizations(log: dict[str, Any]) -> dict[str, int]:
    """Entry id -> the number of the record made under it."""
    return {
        rec["authorized_by"]: rec["n"]
        for rec in log.get("accesses") or []
        if isinstance(rec, dict) and rec.get("kind") == "authorized"
    }


def reference_item_hashes(
    built: dict[str, tuple[list[TaskInstance], list[TemporalTrajectory]]],
) -> dict[str, dict[str, str]]:
    """Per-family `items_sha256` of reference splits that were just built."""
    return {
        split: {
            family: entry["items_sha256"]
            for family, entry in sorted(hash_split(items, trajs)["families"].items())
        }
        for split, (items, trajs) in built.items()
    }


def build_references() -> dict[str, tuple[list[TaskInstance], list[TemporalTrajectory]]]:
    """`dev` and `val_cal` at the size the manifests hash. Never `test_frozen`."""
    return {
        split: generate_full_split(split, n_per_family=N_PER_FAMILY) for split in REFERENCE_SPLITS
    }


def preflight_problems(
    root: Path = REPO_ROOT,
    decision: str | None = None,
    built: dict[str, tuple[list[TaskInstance], list[TemporalTrajectory]]] | None = None,
) -> list[str]:
    """Why a probe on this tree would be refused. Builds `dev` and `val_cal` only.

    Everything here is decided before an item of `test_frozen` exists, so a refusal costs no
    access. With `decision`, the entry must also hold a standing, unspent grant for a leak probe.
    The generators' source is read first (`frozen_guards`): a probe is not run on a tree where
    a generator would build the split without asking.
    """
    problems: list[str] = [f"guards: {p}" for p in frozen_guards.problems(root)]
    evidence_bytes = (root / EVIDENCE_REL).read_bytes()
    log = json.loads((root / ACCESS_LOG_REL).read_text(encoding="utf-8"))
    decisions_text = (root / "DECISIONS.md").read_text(encoding="utf-8")
    problems += [f"ledger: {p}" for p in access_log_problems(log, decisions_text)]
    last = (log.get("accesses") or [{}])[-1]
    if isinstance(last, dict) and sha256_bytes(evidence_bytes) != last.get("evidence_sha256"):
        problems.append(f"{EVIDENCE_REL} is not the file the last recorded access wrote")

    if decision is not None:
        reading = read_decisions(decisions_text)
        grant = (decision, "leak_probe")
        if decision in reading.duplicate_ids:
            problems.append(f"{decision} heads more than one entry")
        elif grant in reading.revocations:
            problems.append(
                f"the authorization by {decision} was withdrawn in entry "
                f"{reading.revocations[grant]}"
            )
        elif grant not in reading.grants:
            problems.append(f"entry {decision} of this tree does not authorize a leak probe")
        used = spent_authorizations(log).get(decision)
        if used is not None:
            problems.append(
                f"entry {decision} already authorized accesses[{used}]; a second probe needs a "
                "second entry (DECISIONS.md D076)"
            )

    gold = json.loads((root / GOLD_MANIFEST_REL).read_text(encoding="utf-8"))
    if gold["engine"]["sha256"] != engine_fingerprint_full(root)["sha256"]:
        problems.append(
            f"{GOLD_MANIFEST_REL} was written for another engine; run `make manifests` and "
            "commit before the probe, or the record binds the evidence to the wrong items"
        )
    rebuilt = reference_item_hashes(build_references() if built is None else built)
    committed = binding_from({"sha256": "", "files": {}}, gold)["reference_items"]
    for split in REFERENCE_SPLITS:
        moved = sorted(
            family
            for family in set(rebuilt.get(split, {})) | set(committed[split])
            if rebuilt.get(split, {}).get(family) != committed[split].get(family)
        )
        if moved:
            problems.append(
                f"{split} as generated is not the {split} of {GOLD_MANIFEST_REL} "
                f"({', '.join(moved)})"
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
    guards = frozen_guards.audit(root)
    problems += [f"guards: {p}" for p in guards["problems"]]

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
    gate = last.get("gate")
    if isinstance(gate, dict) and gate != {key: evidence.get(key) for key in GATE_KEYS}:
        problems.append(f"{EVIDENCE_REL}: the gated counts are not the ones the record holds")

    readable = isinstance(last.get("binding"), dict) and set(last["binding"]) == BINDING_KEYS
    moved = (
        moved_since(last["binding"], current_binding(root))
        if readable
        else {"engine": True, "probe_sources": [], "reference_items": []}
    )
    revoked_by = read_decisions(decisions_text).revocations.get(
        (last.get("authorized_by"), "leak_probe")
    )
    fresh = freshness(last, evidence, moved if readable else None, revoked_by)
    state, usable = fresh["state"], fresh["usable_at_freeze"]
    if require_current and state == "revoked":
        problems.append(
            f"the entry that authorized the Guard G-b measurement was withdrawn in {revoked_by}; "
            "the freeze needs a measurement under a standing entry (DECISIONS.md D076)"
        )
    elif require_current and state == "stale":
        problems.append(
            "the Guard G-b evidence was measured on another engine; a current measurement needs "
            "an authorized probe (DECISIONS.md D058)"
        )
    elif require_current and last.get("kind") != "authorized":
        problems.append(
            "the Guard G-b evidence was adopted, not measured by an access an entry authorized; "
            "the freeze needs an authorized probe (DECISIONS.md D058)"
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
            "usable_at_freeze": usable,
            "staleness": fresh["staleness"],
            "not_usable_because": fresh["reasons"],
            "needs": fresh["needs"],
            "revoked_by": revoked_by,
            "moved_since_measured": moved,
            "last_access": {
                key: last.get(key)
                for key in ("n", "kind", "authorized_by", "asserted_by", "evidence_commit")
            },
            "n_accesses_recorded": len(log.get("accesses") or []),
        },
        "dev_val_cal": proxy,
        "generator_guards": {
            key: guards[key]
            for key in ("method", "guarded_generators", "exempt", "access_sites", "passed")
        },
        "problems": problems,
        "passed": not problems,
    }


def _replace(path: Path, text: str) -> None:
    """Write beside the file, then swap: a reader never sees half a file."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def run_authorized_probe(access: FrozenAccess | None, root: Path = REPO_ROOT) -> dict[str, Any]:
    """Build `test_frozen` in memory once, count overlap, record the access. Returns the counts.

    The access record is appended whether or not the gate passes: a failed probe was still an
    access, and its counts are the evidence. There is no mode that builds the split and writes
    no record (DECISIONS.md D076). Every refusal comes before the split is built.

    The evidence file is replaced first and the ledger second. If the process dies between the
    two, `check` fails on an evidence file no record names, which is the state to notice: an
    access took place and the ledger does not hold it.
    """
    if not isinstance(access, FrozenAccess) or access.purpose != "leak_probe":
        raise FrozenSplitAccessError(
            f"the leak probe builds {FROZEN_SPLIT}; it needs an access authorized for 'leak_probe'"
        )
    built = build_references()
    problems = preflight_problems(root, decision=access.decision, built=built)
    if problems:
        raise FrozenSplitAccessError(
            f"the leak probe is refused before {FROZEN_SPLIT} is built: " + "; ".join(problems)
        )
    log_path = root / ACCESS_LOG_REL
    log = json.loads(log_path.read_text(encoding="utf-8"))
    binding = current_binding(root)
    reference = [it for split in REFERENCE_SPLITS for it in built[split][0]]
    with probe_session(access):
        frozen, _ = generate_full_split(
            FROZEN_SPLIT, n_per_family=N_PER_FAMILY, frozen_access=access
        )
    report = run_leak_probe(reference, frozen, max_jaccard_threshold=THRESHOLD)
    del frozen
    text = render_evidence(report)
    log["accesses"].append(
        {
            "n": len(log["accesses"]) + 1,
            "kind": "authorized",
            "purpose": "leak_probe",
            "authorized_by": access.decision,
            "n_per_family": N_PER_FAMILY,
            "evidence_sha256": sha256_bytes(text.encode("utf-8")),
            "gate": {key: report[key] for key in GATE_KEYS},
            "binding": binding,
        }
    )
    _replace(root / EVIDENCE_REL, text)
    _replace(log_path, render(log))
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
        "parameters": ledger_parameters(),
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
