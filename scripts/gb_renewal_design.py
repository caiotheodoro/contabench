"""Renewal of the Guard G-b evidence: what a new measurement would rest on (ISSUES.md issue 22).

The evidence in `data/manifests/leak_probe.json` is adopted, unreproduced and stale. Only an
authorized probe renews it (`CONTRACTS.md` section 5, DECISIONS.md D058), and none is run
here. This script reads the tree and writes what the operator can know before spending the
access:

- **staleness**: what the ledger says moved, and what of it Guard G-b counts. The ledger binds
  `items_sha256`, which moves with a prompt or a citation. The two gated counts read the
  decision tuple and the signature only, so the reference splits are built again from the
  commit the evidence was written on and those two are compared item by item.
- **seed equivalence**: which split a seed's decision content belongs to. Read between `dev`
  and `val_cal` only.
- **stand-ins**: the two gated counts for splits the public generators draw at seeds that are
  no split's seed. A stand-in is not `test_frozen` and its counts are not evidence for G-b.
- **instrument controls**: edits of `dev` items the counter has to count, and edits it has to
  leave uncounted.
- **decision record**: the schema of `data/manifests/gb_renewal_record.json`, the record a
  renewal is decided in, with scripted records the validator has to refuse.

No item of `test_frozen` is built, at any seed or under any name: `stand_in` refuses every
split's seed before a generator is called. No model is called and nothing is fetched.

    PYTHONPATH=src python scripts/gb_renewal_design.py --write
    PYTHONPATH=src python scripts/gb_renewal_design.py --check
    PYTHONPATH=src python scripts/gb_renewal_design.py --record-check
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import inspect
import json
import subprocess
import sys
import tarfile
import tempfile
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any

from contabench import frozen
from contabench.audit import contamination
from contabench.audit import leak_protocol as lp
from contabench.audit.heldout import heldout_levels
from contabench.audit.provenance import engine_fingerprint_full
from contabench.generators import suite
from contabench.schema import TaskInstance

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_REL = "data/manifests/gb_renewal_design.json"
RECORD_REL = "data/manifests/gb_renewal_record.json"
DOC_REL = "docs/GB_RENEWAL_PROTOCOL.md"
BEGIN = "<!-- BEGIN GENERATED: gb-renewal -->"
END = "<!-- END GENERATED: gb-renewal -->"
SCHEMA_VERSION = 1
PUBLIC_SPLITS: tuple[str, ...] = lp.REFERENCE_SPLITS
N_PER_FAMILY = lp.N_PER_FAMILY
# Seeds of the stand-ins: a run of consecutive integers that holds no split's seed. The first
# one is a choice of this script and has no other meaning.
STAND_IN_FIRST_SEED = 20270201
STAND_IN_N_SEEDS = 64
PLANTED_PER_FAMILY = 2
T1 = "T1_ncm_rgi"
_DECIMAL_STRING = contamination._MONEY
_HAS_POINT = "."


class RenewalDesignError(RuntimeError):
    pass


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _digest(values: list[str]) -> str:
    return _sha("\n".join(values).encode("utf-8"))


def render(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _by_family(items: list[TaskInstance]) -> dict[str, list[TaskInstance]]:
    out: dict[str, list[TaskInstance]] = {}
    for it in items:
        out.setdefault(it.family, []).append(it)
    return dict(sorted(out.items()))


def public_split(split: str, seed: int | None = None) -> list[TaskInstance]:
    """Items of a public split's generator. Refuses every name but `dev` and `val_cal`."""
    if split not in PUBLIC_SPLITS:
        raise RenewalDesignError(f"only {PUBLIC_SPLITS} are generated here; got {split!r}")
    return suite.generate_full_split(split, seed=seed, n_per_family=N_PER_FAMILY)[0]


def stand_in(source: str, seed: int) -> list[TaskInstance]:
    """A split no decision names: a public generator at a seed that is no split's seed.

    The refusal comes before the generator is called. `seed_equivalence` shows why it has to:
    under another split's seed a public generator draws that split's decision content.
    """
    if seed in suite.SPLIT_SEEDS.values():
        raise RenewalDesignError(f"seed {seed} is a split's seed; a stand-in uses none of them")
    return public_split(source, seed)


# ---------------------------------------------------------------------------
# Staleness: what moved, and what of it the gate counts
# ---------------------------------------------------------------------------


def decision_content(items: list[TaskInstance]) -> dict[str, dict[str, Any]]:
    """Per family: the decision tuples and signatures Guard G-b reads, as digests."""
    out = {}
    for family, members in _by_family(items).items():
        tuples = [contamination._decision_tuple(it) for it in members]
        out[family] = {
            "n_items": len(members),
            "n_distinct_decision_tuples": len(set(tuples)),
            "decision_tuples_sha256": _digest(tuples),
            "signatures_sha256": _digest([it.signature_sha256 for it in members]),
        }
    return out


_HISTORY_DUMP = """
import json, sys
from contabench.audit.contamination import _decision_tuple
from contabench.audit.provenance import hash_split
from contabench.generators import suite
out = {"splits": {}, "constants": {}}
for split in ("dev", "val_cal"):
    items, trajs = suite.generate_full_split(split, n_per_family=%d)
    fams = {}
    for it in items:
        row = fams.setdefault(it.family, {"tuples": [], "signatures": []})
        row["tuples"].append(_decision_tuple(it))
        row["signatures"].append(it.signature_sha256)
    hashed = hash_split(items, trajs)["families"]
    for family, row in fams.items():
        row["items_sha256"] = hashed[family]["items_sha256"]
    out["splits"][split] = fams
for name in %r:
    out["constants"][name] = getattr(suite, name, None)
json.dump(out, sys.stdout, sort_keys=True, default=str)
"""
# Constants of the generator that are keyed by split. They are read, in both trees, as data;
# reading the `test_frozen` key of a table builds no item.
SPLIT_KEYED_CONSTANTS: tuple[str, ...] = (
    "SPLIT_SEEDS",
    "_T1_VALUE_RESIDUE",
    "SYNTH_COMPANY_PREFIXES",
    "SYNTH_ENTITY_SUFFIXES",
    "SPLIT_NARRATIVE_FRAMING",
)


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=False)


def history_dump(commit: str) -> dict[str, Any] | None:
    """`dev` and `val_cal` as the tree of `commit` builds them, or None without that commit.

    The old tree is exported to a temporary directory and run with this interpreter. The code
    asked for there names `dev` and `val_cal` and no other split.
    """
    if _git("cat-file", "-e", f"{commit}^{{commit}}").returncode != 0:
        return None
    archive = _git("archive", "--format=tar", commit, "src", "data")
    if archive.returncode != 0:
        return None
    with tempfile.TemporaryDirectory(prefix="gb_renewal_") as tmp:
        with tarfile.open(fileobj=BytesIO(archive.stdout)) as tar:
            tar.extractall(tmp, filter="data")
        code = _HISTORY_DUMP % (N_PER_FAMILY, SPLIT_KEYED_CONSTANTS)
        run = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=tmp,
            env={"PYTHONPATH": str(Path(tmp) / "src"), "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True,
            check=False,
        )
    if run.returncode != 0:
        raise RenewalDesignError(
            f"the tree of {commit} did not build dev and val_cal: {run.stderr.decode()[-400:]}"
        )
    return json.loads(run.stdout)


def _constant_digest(value: Any) -> str | None:
    if value is None:
        return None
    return _sha(json.dumps(value, sort_keys=True, default=str).encode("utf-8"))


def staleness(
    built: dict[str, list[TaskInstance]], committed: dict[str, Any] | None
) -> dict[str, Any]:
    log = json.loads((ROOT / lp.ACCESS_LOG_REL).read_text(encoding="utf-8"))
    evidence = json.loads((ROOT / lp.EVIDENCE_REL).read_bytes())
    decisions_text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    last = log["accesses"][-1]
    current = lp.current_binding(ROOT)
    moved = lp.moved_since(last["binding"], current)
    reading = frozen.read_decisions(decisions_text)
    revoked_by = reading.revocations.get((last.get("authorized_by"), "leak_probe"))
    fresh = lp.freshness(last, evidence, moved, revoked_by)
    cells = sum(len(v) for v in current["reference_items"].values())
    now = {split: decision_content(items) for split, items in built.items()}

    commit = last.get("evidence_commit")
    dump = history_dump(commit) if commit else None
    if dump is None and committed is not None:
        # A clone without the commit cannot rebuild the comparison; the committed one stands,
        # and the history section says it was not recomputed here.
        then = copy.deepcopy(committed["staleness"]["at_the_evidence_commit"])
        then["recomputed_in_this_run"] = False
    elif dump is None:
        raise RenewalDesignError(f"commit {commit} is not in this clone; --write needs it")
    else:
        families, faithful = {}, True
        totals = {"n_items": 0, "decision_tuples_moved": 0, "signatures_moved": 0, "cells": 0}
        for split in PUBLIC_SPLITS:
            members = _by_family(built[split])
            for family, old in sorted(dump["splits"][split].items()):
                new_t = [contamination._decision_tuple(it) for it in members[family]]
                new_s = [it.signature_sha256 for it in members[family]]
                recorded = last["binding"]["reference_items"][split][family]
                faithful = faithful and old["items_sha256"] == recorded
                row = {
                    "n_items_then": len(old["tuples"]),
                    "n_items_now": len(new_t),
                    "rebuilt_items_sha256_is_the_recorded_one": old["items_sha256"] == recorded,
                    "items_sha256_moved": recorded != current["reference_items"][split][family],
                    "decision_tuples_moved": sum(
                        a != b for a, b in zip(old["tuples"], new_t, strict=True)
                    ),
                    "signatures_moved": sum(
                        a != b for a, b in zip(old["signatures"], new_s, strict=True)
                    ),
                }
                families[f"{split}/{family}"] = row
                totals["n_items"] += row["n_items_now"]
                totals["decision_tuples_moved"] += row["decision_tuples_moved"]
                totals["signatures_moved"] += row["signatures_moved"]
                totals["cells"] += 1
        constants = {}
        for name in SPLIT_KEYED_CONSTANTS:
            then_v, now_v = dump["constants"].get(name), getattr(suite, name, None)
            now_v = json.loads(json.dumps(now_v, sort_keys=True, default=str))
            constants[name] = {
                "sha256_then": _constant_digest(then_v),
                "sha256_now": _constant_digest(now_v),
                "equal": then_v == now_v,
            }
        then = {
            "commit": commit,
            "recomputed_in_this_run": True,
            "method": "git archive of the commit's src and data, run with this interpreter; "
            "dev and val_cal only",
            "rebuild_is_the_recorded_one": faithful,
            "cells": families,
            "totals": totals,
            "counter_source_unchanged": "src/contabench/audit/contamination.py"
            not in moved["probe_sources"],
            "split_keyed_generator_constants": constants,
        }
    return {
        "evidence_sha256": _sha((ROOT / lp.EVIDENCE_REL).read_bytes()),
        "gated_counts_of_the_evidence": {k: evidence.get(k) for k in lp.GATE_KEYS},
        "n_test_of_the_evidence": evidence.get("n_test"),
        "last_access": {
            k: last.get(k) for k in ("n", "kind", "authorized_by", "asserted_by", "evidence_commit")
        },
        "n_accesses_recorded": len(log["accesses"]),
        "state": fresh["state"],
        "staleness_class": fresh["staleness"],
        "not_usable_because": fresh["reasons"],
        "usable_at_freeze": fresh["usable_at_freeze"],
        "moved_by_the_ledger": {
            "probe_sources": moved["probe_sources"],
            "reference_cells_moved": len(moved["reference_items"]),
            "reference_cells": cells,
            "reference_cells_unmoved": sorted(
                f"{s}/{f}"
                for s, fams in current["reference_items"].items()
                for f in fams
                if f"{s}/{f}" not in moved["reference_items"]
            ),
        },
        "standing_leak_probe_grants": sorted(
            d for d, purpose in frozen.standing_authorizations(decisions_text)
            if purpose == "leak_probe"
        ),
        "reference_decision_content_now": now,
        "at_the_evidence_commit": then,
    }


# ---------------------------------------------------------------------------
# Seed equivalence: whose decision content a seed draws
# ---------------------------------------------------------------------------


def seed_equivalence(built: dict[str, list[TaskInstance]]) -> dict[str, Any]:
    """A public generator at the other public split's seed, against that split.

    Read between `dev` and `val_cal` only. The seed of `test_frozen` is not used.
    """
    rows = {}
    for generator, target in (("dev", "val_cal"), ("val_cal", "dev")):
        drawn = _by_family(public_split(generator, seed=suite.SPLIT_SEEDS[target]))
        real = _by_family(built[target])
        fams = {}
        for family, members in real.items():
            pairs = list(zip(drawn[family], members, strict=True))
            fams[family] = {
                "n_items": len(members),
                "decision_tuples_reproduced": sum(
                    contamination._decision_tuple(a) == contamination._decision_tuple(b)
                    for a, b in pairs
                ),
                "signatures_reproduced": sum(
                    a.signature_sha256 == b.signature_sha256 for a, b in pairs
                ),
            }
        rows[f"{generator}_generator_at_the_seed_of_{target}"] = {
            "families": fams,
            "n_items": sum(f["n_items"] for f in fams.values()),
            "decision_tuples_reproduced": sum(
                f["decision_tuples_reproduced"] for f in fams.values()
            ),
            "families_reproduced_whole": sorted(
                f for f, r in fams.items() if r["decision_tuples_reproduced"] == r["n_items"]
            ),
            "families_not_reproduced": sorted(
                f for f, r in fams.items() if r["decision_tuples_reproduced"] == 0
            ),
        }
    guard_parameters = list(inspect.signature(frozen.require).parameters)
    return {
        "comparisons": rows,
        "guard": {
            "function": "contabench.frozen.require",
            "parameters": guard_parameters,
            "reads_the_seed": "seed" in guard_parameters,
            "generate_full_split_takes_a_seed": "seed"
            in inspect.signature(suite.generate_full_split).parameters,
        },
        "frozen_seed_used_here": False,
    }


# ---------------------------------------------------------------------------
# Stand-ins: the gated counts at seeds that are no split's seed
# ---------------------------------------------------------------------------


def stand_in_seeds() -> list[int]:
    seeds = list(range(STAND_IN_FIRST_SEED, STAND_IN_FIRST_SEED + STAND_IN_N_SEEDS))
    if set(seeds) & set(suite.SPLIT_SEEDS.values()):
        raise RenewalDesignError("the stand-in seeds hold a split's seed")
    return seeds


def stand_ins(built: dict[str, list[TaskInstance]]) -> dict[str, Any]:
    reference = [it for split in PUBLIC_SPLITS for it in built[split]]
    out: dict[str, Any] = {}
    outside: dict[str, list[dict[str, int]]] = {}
    for source in PUBLIC_SPLITS:
        other_grid = [it for s in PUBLIC_SPLITS if s != source for it in built[s]]
        per_seed = []
        for seed in stand_in_seeds():
            drawn = stand_in(source, seed)
            counts = lp.decision_overlap(reference, drawn)
            by_family = counts["decision_tuple_overlap_by_family"]
            t1_cross = lp.decision_overlap(
                [it for it in other_grid if it.family == T1],
                [it for it in drawn if it.family == T1],
            )["decision_tuple_overlap"]
            per_seed.append(
                {
                    "seed": seed,
                    "exact_sha256_overlap": counts["exact_sha256_overlap"],
                    "decision_tuple_overlap": counts["decision_tuple_overlap"],
                    "by_family": by_family,
                    "t1_repeats_of_the_other_grid": t1_cross,
                    "outside_t1": sum(n for f, n in by_family.items() if f != T1),
                }
            )
        outside[source] = [
            {f: n for f, n in r["by_family"].items() if f != T1} for r in per_seed
        ]
        families = sorted({f for row in per_seed for f in row["by_family"]})
        out[f"{source}_generator"] = {
            "n_seeds": len(per_seed),
            "n_items_per_stand_in": len(drawn),
            "seeds_with_a_signature_repeat": sum(r["exact_sha256_overlap"] > 0 for r in per_seed),
            "seeds_with_a_decision_tuple_repeat": sum(
                r["decision_tuple_overlap"] > 0 for r in per_seed
            ),
            "seeds_with_a_repeat_outside_t1": sum(r["outside_t1"] > 0 for r in per_seed),
            "seeds_with_a_t1_repeat_of_the_other_grid": sum(
                r["t1_repeats_of_the_other_grid"] > 0 for r in per_seed
            ),
            "seeds_with_a_repeat_by_family": {
                f: sum(r["by_family"].get(f, 0) > 0 for r in per_seed) for f in families
            },
            "repeats_by_family": {
                f: sum(r["by_family"].get(f, 0) for r in per_seed) for f in families
            },
            "per_seed": [
                {k: v for k, v in r.items() if k != "outside_t1"}
                for r in per_seed
                if r["decision_tuple_overlap"] or r["exact_sha256_overlap"]
            ],
        }
    return {
        "seeds": {"first": STAND_IN_FIRST_SEED, "n": STAND_IN_N_SEEDS, "step": 1},
        "reference": list(PUBLIC_SPLITS),
        "n_reference_items": len(reference),
        "sources": out,
        "outside_t1_the_two_generators_agree": outside[PUBLIC_SPLITS[0]]
        == outside[PUBLIC_SPLITS[1]],
        "measures_test_frozen": False,
    }


# ---------------------------------------------------------------------------
# Instrument controls: what the counter counts and what it does not
# ---------------------------------------------------------------------------


def _edit(item: TaskInstance, facts: dict[str, Any], **update: Any) -> TaskInstance:
    as_of = update.get("as_of", item.as_of)
    return item.model_copy(
        update={
            "facts": facts,
            "signature_sha256": suite._signature(item.family, as_of, facts),
            **update,
        }
    )


def _first_key(item: TaskInstance, want_point: bool) -> str | None:
    for key in sorted(item.facts):
        value = item.facts[key]
        if key in contamination._IDENTIFIER_KEYS or not isinstance(value, str):
            continue
        if _DECIMAL_STRING.match(value) and (_HAS_POINT in value) == want_point:
            return key
    return None


def _renamed(item: TaskInstance) -> TaskInstance | None:
    keys = [k for k in item.facts if k in contamination._IDENTIFIER_KEYS]
    if not keys:
        return None
    return _edit(item, {**item.facts, **{k: f"{item.facts[k]} (control)" for k in keys}})


def _one_centavo(item: TaskInstance) -> TaskInstance | None:
    key = _first_key(item, want_point=True)
    if key is None:
        return None
    value = item.facts[key]
    places = len(value.split(_HAS_POINT)[1])
    bumped = Decimal(value) + Decimal(1).scaleb(-places)
    return _edit(item, {**item.facts, key: str(bumped)})


def _rewritten(item: TaskInstance) -> TaskInstance | None:
    key = _first_key(item, want_point=True)
    if key is None:
        return None
    return _edit(item, {**item.facts, key: item.facts[key] + "0"})


def _code_changed(item: TaskInstance) -> TaskInstance | None:
    key = _first_key(item, want_point=False)
    if key is None:
        return None
    return _edit(item, {**item.facts, key: item.facts[key] + "9"})


def _next_day(item: TaskInstance) -> TaskInstance:
    return _edit(item, dict(item.facts), as_of=item.as_of + timedelta(days=1))


def _other_schedule(item: TaskInstance) -> TaskInstance | None:
    if item.rate_schedule is None:
        return None
    schedule = item.rate_schedule.model_copy(
        update={"schedule_id": item.rate_schedule.schedule_id + "_control"}
    )
    return item.model_copy(update={"rate_schedule": schedule})


# name, what is edited, the edit, does the gate have to count it as a decision-tuple repeat,
# as a signature repeat, and does the reported configuration still have to match.
CONTROLS: tuple[tuple[str, str, Any, bool, bool, bool], ...] = (
    ("copy", "nothing", lambda it: it, True, True, True),
    ("renamed", "every name and document identifier", _renamed, True, False, True),
    ("one_unit_in_the_last_place", "one amount or rate, by one unit of its last digit",
     _one_centavo, False, False, True),
    ("next_day", "the date, by one day", _next_day, False, False, False),
    ("other_schedule", "the rate schedule's id", _other_schedule, False, True, False),
    ("amount_written_with_one_more_zero", "one amount or rate, same value, one more digit",
     _rewritten, False, False, True),
    ("code_changed", "one fact written as digits with no decimal point (a code)",
     _code_changed, False, False, True),
)


def instrument_controls(dev: list[TaskInstance]) -> dict[str, Any]:
    rows, held = [], 0
    for family, members in _by_family(dev).items():
        configs = {contamination._decision_tuple(it, drop_amounts=True) for it in members}
        for name, what, edit, want_tuple, want_signature, want_config in CONTROLS:
            edited = [e for e in (edit(it) for it in members) if e is not None]
            counts = lp.decision_overlap(members, edited)
            tuples_counted = counts["decision_tuple_overlap"]
            signatures = {it.signature_sha256 for it in members}
            signatures_counted = sum(e.signature_sha256 in signatures for e in edited)
            config_counted = sum(
                contamination._decision_tuple(e, drop_amounts=True) in configs for e in edited
            )
            ok = (
                tuples_counted == (len(edited) if want_tuple else 0)
                and signatures_counted == (len(edited) if want_signature else 0)
                and config_counted == (len(edited) if want_config else 0)
            )
            held += ok
            rows.append(
                {
                    "family": family,
                    "control": name,
                    "edited": what,
                    "n_items_edited": len(edited),
                    "n_items_without_such_a_fact": len(members) - len(edited),
                    "decision_tuple_repeats_counted": tuples_counted,
                    "signature_repeats_counted": signatures_counted,
                    "configuration_matches_reported": config_counted,
                    "gate_has_to_count_it": want_tuple,
                    "as_expected": bool(ok),
                }
            )
    return {
        "on": "dev, every item, each family against itself",
        "controls": [
            {
                "control": name,
                "edited": what,
                "decision_tuple_repeat_expected": t,
                "signature_repeat_expected": s,
                "configuration_match_expected": c,
            }
            for name, what, _edit_fn, t, s, c in CONTROLS
        ],
        "rows": rows,
        "n_rows": len(rows),
        "n_as_expected": held,
    }


def planted_stand_in(built: dict[str, list[TaskInstance]]) -> dict[str, Any]:
    """Renamed copies of reference items added to a clean stand-in; and the refusals."""
    reference = [it for split in PUBLIC_SPLITS for it in built[split]]
    seed = next(
        s
        for s in stand_in_seeds()
        if lp.decision_overlap(reference, stand_in("dev", s))["decision_tuple_overlap"] == 0
    )
    clean = stand_in("dev", seed)
    planted = [
        _renamed(it)
        for split in PUBLIC_SPLITS
        for members in _by_family(built[split]).values()
        for it in members[:PLANTED_PER_FAMILY]
    ]
    copies = [it for it in built["dev"][:PLANTED_PER_FAMILY]]
    counts = lp.decision_overlap(reference, clean + planted + copies)

    calls: list[tuple[str, Any]] = []
    real = suite.generate_full_split

    def spy(split: str, *args: Any, **kwargs: Any) -> Any:
        calls.append((split, kwargs.get("seed")))
        return real(split, *args, **kwargs)

    refusals = []
    suite.generate_full_split = spy
    try:
        for label, call in (
            ("a stand-in at the seed of test_frozen",
             lambda: stand_in("dev", suite.SPLIT_SEEDS[frozen.FROZEN_SPLIT])),
            ("a stand-in at the seed of dev", lambda: stand_in("val_cal", suite.SPLIT_SEEDS["dev"])),
            ("a stand-in drawn by the test_frozen generator",
             lambda: stand_in(frozen.FROZEN_SPLIT, STAND_IN_FIRST_SEED)),
            ("the split test_frozen by name", lambda: public_split(frozen.FROZEN_SPLIT)),
        ):
            before = len(calls)
            try:
                call()
                refused = False
            except RenewalDesignError:
                refused = True
            refusals.append(
                {"attempt": label, "refused": refused, "generator_called": len(calls) > before}
            )
    finally:
        suite.generate_full_split = real
    return {
        "stand_in_seed": seed,
        "clean_stand_in_counts": {
            k: v for k, v in lp.decision_overlap(reference, clean).items()
            if k in lp.GATED_EVIDENCE_KEYS
        },
        "renamed_copies_planted": len(planted),
        "exact_copies_planted": len(copies),
        "decision_tuple_overlap_expected": len(planted) + len(copies),
        "decision_tuple_overlap_counted": counts["decision_tuple_overlap"],
        "exact_sha256_overlap_expected": len(copies),
        "exact_sha256_overlap_counted": counts["exact_sha256_overlap"],
        "families_with_a_planted_repeat_counted": sorted(counts["decision_tuple_overlap_by_family"]),
        "refusals": refusals,
        "refusals_held": sum(r["refused"] and not r["generator_called"] for r in refusals),
    }


# ---------------------------------------------------------------------------
# The reported configuration: which facts the pattern drops as amounts
# ---------------------------------------------------------------------------


def _config_keeping_codes(item: TaskInstance) -> str:
    """The configuration under another reading: digits with no decimal point are a code."""
    facts = {
        k: v
        for k, v in item.facts.items()
        if k not in contamination._IDENTIFIER_KEYS
        and not (isinstance(v, str) and _DECIMAL_STRING.match(v) and _HAS_POINT in v)
    }
    schedule = item.rate_schedule.schedule_id if item.rate_schedule else None
    payload = json.dumps(
        {"family": item.family, "as_of": item.as_of.isoformat(), "s": schedule, "f": facts},
        sort_keys=True,
        default=str,
    )
    return _sha(payload.encode("utf-8"))


def configuration_reading(built: dict[str, list[TaskInstance]]) -> dict[str, Any]:
    dev, cal = built["dev"], built["val_cal"]
    keys: dict[str, dict[str, dict[str, int]]] = {}
    for it in dev + cal:
        for key, value in it.facts.items():
            if key in contamination._IDENTIFIER_KEYS or not isinstance(value, str):
                continue
            if not _DECIMAL_STRING.match(value):
                continue
            row = keys.setdefault(it.family, {}).setdefault(
                key, {"n_values": 0, "n_without_decimal_point": 0}
            )
            row["n_values"] += 1
            row["n_without_decimal_point"] += _HAS_POINT not in value
    as_tree = heldout_levels(dev, cal)
    tuples = {contamination._decision_tuple(it) for it in dev}
    configs = {_config_keeping_codes(it) for it in dev}
    kept: dict[str, dict[str, int]] = {}
    for it in cal:
        level = (
            "repeat"
            if contamination._decision_tuple(it) in tuples
            else "new_amounts"
            if _config_keeping_codes(it) in configs
            else "new_configuration"
        )
        kept.setdefault(it.family, {"repeat": 0, "new_amounts": 0, "new_configuration": 0})[
            level
        ] += 1
    tree: dict[str, dict[str, int]] = {}
    for it in cal:
        tree.setdefault(it.family, {"repeat": 0, "new_amounts": 0, "new_configuration": 0})[
            as_tree[it.task_id]
        ] += 1
    return {
        "pattern": _DECIMAL_STRING.pattern,
        "facts_the_pattern_drops": {
            family: dict(sorted(rows.items())) for family, rows in sorted(keys.items())
        },
        "keys_dropped_that_never_hold_a_decimal_point": {
            family: sorted(k for k, r in rows.items() if r["n_without_decimal_point"] == r["n_values"])
            for family, rows in sorted(keys.items())
        },
        "val_cal_against_dev": {
            family: {
                "as_the_tree_reads_it": tree[family],
                "digits_without_a_point_kept_as_a_code": kept[family],
            }
            for family in sorted(tree)
        },
        "gated_counts_affected": False,
    }


# ---------------------------------------------------------------------------
# The decision record
# ---------------------------------------------------------------------------

RECORD_STATUSES: tuple[str, ...] = ("not_decided", "decided", "measured")
RECORD_CHOICES: dict[str, tuple[str, ...]] = {
    "accesses_before_d058": ("accepted_as_recorded", "split_declared_spent"),
    "seed": ("published_seed_kept", "private_seed_committed"),
    "generator_changes_before_the_tag": ("none_planned", "planned_and_named"),
    "if_the_probe_fails": ("validate_stays_red_until_a_later_probe", "repair_named_in_the_entry"),
    "one_entry_one_probe": ("kept", "reversed_by_entry"),
    "commit_and_clean_tree_in_the_record": ("not_required", "required"),
}
RECORD_KEYS: tuple[str, ...] = (
    "schema_version", "what", "issue", "status", "choices", "decision", "bound_to",
    "measured", "decided_on",
)
BOUND_KEYS: tuple[str, ...] = ("engine_sha256", "design_manifest_sha256")
MEASURED_KEYS: tuple[str, ...] = ("access_n", "evidence_sha256", "gate")
RECORD_WHAT = (
    "what the operator decided before the one probe that renews the Guard G-b evidence "
    "(ISSUES.md issue 22, docs/GB_RENEWAL_PROTOCOL.md); it grants nothing: the grant is the "
    "authorization line of the entry named, read by contabench.frozen"
)


def undecided_record() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "what": RECORD_WHAT,
        "issue": "ISSUES.md issue 22",
        "status": "not_decided",
        "choices": dict.fromkeys(RECORD_CHOICES),
        "decision": None,
        "bound_to": None,
        "measured": None,
        "decided_on": None,
    }


def record_problems(
    record: Any,
    *,
    decisions_text: str,
    engine_sha256: str,
    design_sha256: str,
    ledger: dict[str, Any],
    evidence_sha256: str,
) -> list[str]:
    """Why a renewal record does not stand. Pure: reads its arguments only."""
    if not isinstance(record, dict):
        return ["the record is not an object"]
    problems: list[str] = []
    if tuple(record) != RECORD_KEYS:
        problems.append(f"the keys are not {list(RECORD_KEYS)}, in that order")
        return problems
    if record["schema_version"] != SCHEMA_VERSION or record["what"] != RECORD_WHAT:
        problems.append("schema_version or what is not this script's")
    status = record["status"]
    if status not in RECORD_STATUSES:
        return [*problems, f"status {status!r} is not one of {list(RECORD_STATUSES)}"]
    choices = record["choices"]
    if not isinstance(choices, dict) or tuple(choices) != tuple(RECORD_CHOICES):
        return [*problems, f"choices are not {list(RECORD_CHOICES)}, in that order"]
    if status == "not_decided":
        if any(v is not None for v in choices.values()):
            problems.append("a choice is filled in a record that is not decided")
        for key in ("decision", "bound_to", "measured", "decided_on"):
            if record[key] is not None:
                problems.append(f"{key} is filled in a record that is not decided")
        return problems

    for key, allowed in RECORD_CHOICES.items():
        if choices[key] not in allowed:
            problems.append(f"choices.{key} is {choices[key]!r}, not one of {list(allowed)}")
    if choices["seed"] == "private_seed_committed":
        problems.append(
            "choices.seed is private_seed_committed: the probe reads SPLIT_SEEDS of the tree, "
            "and no code that reads a seed from outside it is written"
        )
    if choices["accesses_before_d058"] == "split_declared_spent" and choices["seed"] != (
        "private_seed_committed"
    ):
        problems.append("the split is declared spent and the seed that draws it is kept")
    if choices["generator_changes_before_the_tag"] == "planned_and_named":
        problems.append(
            "a generator change is still planned: the probe is run on the engine to be tagged, "
            "and a change after it makes the evidence stale again"
        )
    if choices["one_entry_one_probe"] == "reversed_by_entry":
        problems.append("one entry authorizes one probe in this tree (D076); the reversal is not written")
    if choices["commit_and_clean_tree_in_the_record"] == "required":
        problems.append("the access record holds no commit id; requiring one needs code not written")

    decision = record["decision"]
    reading = frozen.read_decisions(decisions_text)
    grant = (decision, "leak_probe")
    if not isinstance(decision, str) or decision not in frozen.decision_entries(decisions_text):
        problems.append(f"decision {decision!r} is not an entry of DECISIONS.md")
    elif grant in reading.revocations:
        problems.append(f"the grant of {decision} was withdrawn in {reading.revocations[grant]}")
    elif grant not in reading.grants:
        problems.append(f"entry {decision} holds no standing authorization line for leak_probe")
    if not isinstance(record["decided_on"], str):
        problems.append("decided_on is not a date")
    bound = record["bound_to"]
    if not isinstance(bound, dict) or tuple(bound) != BOUND_KEYS:
        problems.append(f"bound_to is not {list(BOUND_KEYS)}")
    else:
        if bound["engine_sha256"] != engine_sha256:
            problems.append("bound_to.engine_sha256 is not the engine of this tree")
        if bound["design_manifest_sha256"] != design_sha256:
            problems.append(f"bound_to.design_manifest_sha256 is not {MANIFEST_REL} of this tree")

    used = lp.spent_authorizations(ledger).get(decision) if isinstance(decision, str) else None
    measured = record["measured"]
    if status == "decided":
        if measured is not None:
            problems.append("measured is filled before the probe")
        if used is not None:
            problems.append(f"entry {decision} already authorized accesses[{used}]")
        return problems
    # status == "measured"
    if not isinstance(measured, dict) or tuple(measured) != MEASURED_KEYS:
        return [*problems, f"measured is not {list(MEASURED_KEYS)}"]
    last = ledger["accesses"][-1]
    if used is None or measured["access_n"] != used or used != last.get("n"):
        problems.append("measured.access_n is not the last record of the ledger under this entry")
    if measured["evidence_sha256"] != evidence_sha256 or evidence_sha256 != last.get(
        "evidence_sha256"
    ):
        problems.append("measured.evidence_sha256 is not the evidence file the ledger names")
    if measured["gate"] != last.get("gate"):
        problems.append("measured.gate is not the gate of that ledger record")
    elif isinstance(measured["gate"], dict) and set(measured["gate"]) != set(lp.GATE_KEYS):
        problems.append("measured.gate holds something other than the two counts and the verdict")
    return problems


_CONTROL_ENTRY = "D900"
_CONTROL_SHA = "0" * 64
_CONTROL_DATE = "2027-01-01"


def _control_decisions(line: str | None = None, extra: str = "") -> str:
    grant = line if line is not None else f"- **Access:** `{frozen.MARKER}: {_CONTROL_ENTRY} leak_probe`"
    return (
        f"# Scripted decisions\n\n## {_CONTROL_DATE} — {_CONTROL_ENTRY}: scripted entry\n\n"
        f"- **Decision:** scripted.\n{grant}\n\n{extra}"
    )


def _control_ledger(*authorized: str, gate: dict[str, Any] | None = None) -> dict[str, Any]:
    accesses: list[dict[str, Any]] = [{"n": 1, "kind": "adopted", "evidence_sha256": "1" * 64}]
    for entry in authorized:
        accesses.append(
            {
                "n": len(accesses) + 1,
                "kind": "authorized",
                "authorized_by": entry,
                "evidence_sha256": "2" * 64,
                "gate": gate
                or {"exact_sha256_overlap": 0, "decision_tuple_overlap": 0, "passed": True},
            }
        )
    return {"accesses": accesses}


def _decided(**choices: str) -> dict[str, Any]:
    record = undecided_record()
    record["status"] = "decided"
    record["choices"] = {key: allowed[0] for key, allowed in RECORD_CHOICES.items()} | choices
    record["decision"] = _CONTROL_ENTRY
    record["bound_to"] = {"engine_sha256": _CONTROL_SHA, "design_manifest_sha256": _CONTROL_SHA}
    record["decided_on"] = _CONTROL_DATE
    return record


def _measured(**gate: Any) -> dict[str, Any]:
    record = _decided()
    record["status"] = "measured"
    record["measured"] = {
        "access_n": 2,
        "evidence_sha256": "2" * 64,
        "gate": {"exact_sha256_overlap": 0, "decision_tuple_overlap": 0, "passed": True} | gate,
    }
    return record


def _with(record: dict[str, Any], **update: Any) -> dict[str, Any]:
    out = copy.deepcopy(record)
    for path, value in update.items():
        node, *rest = path.split("__")
        if rest:
            out[node][rest[0]] = value
        else:
            out[node] = value
    return out


def record_controls() -> dict[str, Any]:
    """Scripted records against scripted decisions. No file of the tree is read."""
    plain, used = _control_ledger(), _control_ledger(_CONTROL_ENTRY)
    revoked = _control_decisions(
        extra=f"## {_CONTROL_DATE} — D901: scripted withdrawal\n\n"
        f"- `{frozen.REVOKE_MARKER}: {_CONTROL_ENTRY} leak_probe`\n"
    )
    sentence = _control_decisions(
        line=f"- This entry does not hold `{frozen.MARKER}: {_CONTROL_ENTRY} leak_probe` as a grant."
    )
    undecided = undecided_record()
    # label, record, decisions text, ledger, evidence sha, a phrase of the reason expected
    # (None: the record has to stand).
    cases: list[tuple[str, Any, str, dict[str, Any], str, str | None]] = [
        ("the undecided record", undecided, _control_decisions(), plain, "1" * 64, None),
        ("a decided record under a standing grant", _decided(), _control_decisions(), plain,
         "1" * 64, None),
        ("a measured record that equals the ledger", _measured(), _control_decisions(), used,
         "2" * 64, None),
        ("a choice filled in an undecided record",
         _with(undecided, choices__seed="published_seed_kept"), _control_decisions(), plain,
         "1" * 64, "not decided"),
        ("an entry named in an undecided record", _with(undecided, decision=_CONTROL_ENTRY),
         _control_decisions(), plain, "1" * 64, "not decided"),
        ("decided with one choice left open", _with(_decided(), choices__if_the_probe_fails=None),
         _control_decisions(), plain, "1" * 64, "choices.if_the_probe_fails"),
        ("decided with a choice nobody offered",
         _with(_decided(), choices__if_the_probe_fails="raise_the_threshold"),
         _control_decisions(), plain, "1" * 64, "choices.if_the_probe_fails"),
        ("decided under an entry that does not exist", _with(_decided(), decision="D999"),
         _control_decisions(), plain, "1" * 64, "not an entry"),
        ("decided under an entry whose line is inside a sentence", _decided(), sentence, plain,
         "1" * 64, "no standing authorization"),
        ("decided under a grant withdrawn later", _decided(), revoked, plain, "1" * 64,
         "withdrawn"),
        ("decided under an entry already used", _decided(), _control_decisions(), used, "2" * 64,
         "already authorized"),
        ("decided for another engine", _with(_decided(), bound_to__engine_sha256="f" * 64),
         _control_decisions(), plain, "1" * 64, "engine of this tree"),
        ("decided on another design manifest",
         _with(_decided(), bound_to__design_manifest_sha256="f" * 64), _control_decisions(),
         plain, "1" * 64, "design_manifest_sha256"),
        ("decided with a private seed", _decided(seed="private_seed_committed"),
         _control_decisions(), plain, "1" * 64, "no code that reads a seed"),
        ("the split declared spent and its seed kept",
         _decided(accesses_before_d058="split_declared_spent"), _control_decisions(), plain,
         "1" * 64, "declared spent"),
        ("decided with a generator change still planned",
         _decided(generator_changes_before_the_tag="planned_and_named"), _control_decisions(),
         plain, "1" * 64, "stale again"),
        ("decided with counts already written",
         _with(_decided(), measured={"access_n": 2, "evidence_sha256": "2" * 64, "gate": None}),
         _control_decisions(), plain, "1" * 64, "before the probe"),
        ("measured with no record in the ledger", _measured(), _control_decisions(), plain,
         "1" * 64, "last record of the ledger"),
        ("measured with a gate the ledger does not hold", _measured(decision_tuple_overlap=1),
         _control_decisions(), used, "2" * 64, "gate of that ledger record"),
        ("measured against another evidence file", _measured(), _control_decisions(), used,
         "3" * 64, "evidence file the ledger names"),
        ("measured with an item beside the counts",
         _with(_measured(), measured__items=["scripted"]), _control_decisions(), used, "2" * 64,
         "measured is not"),
        ("a key nobody defined", {**undecided, "threshold": "0.9"}, _control_decisions(), plain,
         "1" * 64, "keys are not"),
    ]
    rows = []
    for label, record, text, ledger, evidence_sha, phrase in cases:
        problems = record_problems(
            record,
            decisions_text=text,
            engine_sha256=_CONTROL_SHA,
            design_sha256=_CONTROL_SHA,
            ledger=ledger,
            evidence_sha256=evidence_sha,
        )
        ok = not problems if phrase is None else any(phrase in p for p in problems)
        rows.append(
            {
                "record": label,
                "has_to_stand": phrase is None,
                "stands": not problems,
                "reason_expected": phrase,
                "reasons": problems,
                "as_expected": ok,
            }
        )
    return {
        "method": "scripted records, decisions and ledgers in memory; no file of the tree read",
        "rows": rows,
        "n_rows": len(rows),
        "n_have_to_stand": sum(r["has_to_stand"] for r in rows),
        "n_as_expected": sum(r["as_expected"] for r in rows),
    }


def record_schema() -> dict[str, Any]:
    return {
        "path": RECORD_REL,
        "keys": list(RECORD_KEYS),
        "statuses": list(RECORD_STATUSES),
        "choices": {key: list(allowed) for key, allowed in RECORD_CHOICES.items()},
        "bound_to": list(BOUND_KEYS),
        "measured": list(MEASURED_KEYS),
        "gate_keys": list(lp.GATE_KEYS),
        "evidence_keys_a_probe_writes": sorted(
            json.loads((ROOT / lp.EVIDENCE_REL).read_bytes())
        ),
    }


def tree_record_problems() -> list[str]:
    """The committed record against the committed decisions, engine, design and ledger."""
    path = ROOT / RECORD_REL
    if not path.exists():
        return [f"{RECORD_REL} is missing"]
    if path.read_text(encoding="utf-8") != render(json.loads(path.read_text(encoding="utf-8"))):
        return [f"{RECORD_REL} is not in the form this script writes"]
    return record_problems(
        json.loads(path.read_text(encoding="utf-8")),
        decisions_text=(ROOT / "DECISIONS.md").read_text(encoding="utf-8"),
        engine_sha256=engine_fingerprint_full(ROOT)["sha256"],
        design_sha256=_sha((ROOT / MANIFEST_REL).read_bytes()),
        ledger=json.loads((ROOT / lp.ACCESS_LOG_REL).read_text(encoding="utf-8")),
        evidence_sha256=_sha((ROOT / lp.EVIDENCE_REL).read_bytes()),
    )


# ---------------------------------------------------------------------------
# Manifest and document
# ---------------------------------------------------------------------------


def build(committed: dict[str, Any] | None = None) -> dict[str, Any]:
    built = {split: public_split(split) for split in PUBLIC_SPLITS}
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_by": "scripts/gb_renewal_design.py",
        "issue": "ISSUES.md issue 22",
        "statement": {
            "test_frozen_built": False,
            "frozen_seed_used": False,
            "probe_run": False,
            "model_calls": 0,
            "measures_guard_gb": False,
        },
        "inputs": {
            "evidence": lp.EVIDENCE_REL,
            "ledger": lp.ACCESS_LOG_REL,
            "reference_item_hashes": lp.GOLD_MANIFEST_REL,
            "counter": "src/contabench/audit/contamination.py",
            "generators": lp.PROBE_SOURCE_PREFIX,
            "n_per_family": N_PER_FAMILY,
            "reference_splits": list(PUBLIC_SPLITS),
        },
        "staleness": staleness(built, committed),
        "seed_equivalence": seed_equivalence(built),
        "stand_ins": stand_ins(built),
        "instrument_controls": instrument_controls(built["dev"]),
        "planted_stand_in": planted_stand_in(built),
        "configuration_reading": configuration_reading(built),
        "decision_record": {
            "schema": record_schema(),
            "controls": record_controls(),
        },
    }


def _yes(flag: bool) -> str:
    return "yes" if flag else "no"


def document_block(m: dict[str, Any]) -> str:
    st, then = m["staleness"], m["staleness"]["at_the_evidence_commit"]
    led, tot = st["moved_by_the_ledger"], then["totals"]
    lines = [
        BEGIN,
        "",
        f"Generated by `scripts/gb_renewal_design.py` from `{MANIFEST_REL}`. No item of "
        "`test_frozen` was built for any row, at any seed or under any name; no row is "
        "evidence for Guard G-b.",
        "",
        "### What moved since the evidence was written",
        "",
        "| | |",
        "|---|---|",
        f"| state printed by `make leak-probe-check` | `{st['state']}`, class `{st['staleness_class']}` |",
        f"| last record of the ledger | `{st['last_access']['n']}`, `{st['last_access']['kind']}`, "
        f"asserted by {st['last_access']['asserted_by']}, commit `{then['commit'][:7]}` |",
        "| reasons it is not usable at the freeze | "
        + ", ".join(f"`{r}`" for r in st["not_usable_because"]) + " |",
        f"| standing grants for a probe in `DECISIONS.md` | `{len(st['standing_leak_probe_grants'])}` |",
        f"| probe sources the ledger sees moved | {', '.join(f'`{p}`' for p in led['probe_sources']) or 'none'} |",
        f"| reference cells (split and family) whose `items_sha256` moved | `{led['reference_cells_moved']}` of `{led['reference_cells']}` |",
        f"| the counter's source (`contamination.py`) unchanged | {_yes(then['counter_source_unchanged'])} |",
        f"| `dev` and `val_cal` rebuilt from the tree of `{then['commit'][:7]}` give the `items_sha256` the ledger holds | {_yes(then['rebuild_is_the_recorded_one'])}, `{tot['cells']}` of `{tot['cells']}` cells |",
        f"| reference items whose decision tuple moved since | `{tot['decision_tuples_moved']}` of `{tot['n_items']}` |",
        f"| reference items whose signature moved since | `{tot['signatures_moved']}` of `{tot['n_items']}` |",
        "| split-keyed constants of the generator equal in both trees | "
        + ", ".join(
            f"`{name}` {_yes(row['equal'])}"
            for name, row in then["split_keyed_generator_constants"].items()
        ) + " |",
        "",
        "### Whose decision content a seed draws",
        "",
        "| Generator, seed | Items | Decision tuples of the seed's own split reproduced | Signatures reproduced | Families reproduced whole | Families with none |",
        "|---|---|---|---|---|---|",
    ]
    for name, row in m["seed_equivalence"]["comparisons"].items():
        lines.append(
            f"| `{name}` | `{row['n_items']}` | `{row['decision_tuples_reproduced']}` | "
            f"`{sum(f['signatures_reproduced'] for f in row['families'].values())}` | "
            f"`{len(row['families_reproduced_whole'])}` | "
            + (", ".join(f"`{f}`" for f in row["families_not_reproduced"]) or "none") + " |"
        )
    guard = m["seed_equivalence"]["guard"]
    lines += [
        "",
        f"- `{guard['function']}` takes ({', '.join(f'`{p}`' for p in guard['parameters'])}); "
        f"it reads the seed: {_yes(guard['reads_the_seed'])}. `generate_full_split` takes a seed: "
        f"{_yes(guard['generate_full_split_takes_a_seed'])}.",
        "",
        "### Stand-ins: the gated counts at seeds that are no split's seed",
        "",
        f"`{m['stand_ins']['seeds']['n']}` consecutive seeds from `{m['stand_ins']['seeds']['first']}`, "
        f"each against `dev` and `val_cal` together (`{m['stand_ins']['n_reference_items']}` items).",
        "",
        "| Stand-in drawn by | Seeds | With a signature repeat | With a decision-tuple repeat | With one outside T1 | With a T1 repeat of the other split's grid | Seeds with a repeat, by family |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, row in m["stand_ins"]["sources"].items():
        lines.append(
            f"| `{name}` | `{row['n_seeds']}` | `{row['seeds_with_a_signature_repeat']}` | "
            f"`{row['seeds_with_a_decision_tuple_repeat']}` | `{row['seeds_with_a_repeat_outside_t1']}` | "
            f"`{row['seeds_with_a_t1_repeat_of_the_other_grid']}` | "
            + ", ".join(f"`{f}` `{n}`" for f, n in row["seeds_with_a_repeat_by_family"].items())
            + " |"
        )
    pl, ic = m["planted_stand_in"], m["instrument_controls"]
    lines += [
        "",
        f"- Outside T1 the two generators give the same repeats at every seed: {_yes(m['stand_ins']['outside_t1_the_two_generators_agree'])}.",
        f"- Planted in the clean stand-in of seed `{pl['stand_in_seed']}`: `{pl['renamed_copies_planted']}` renamed copies and `{pl['exact_copies_planted']}` exact copies of reference items. "
        f"Decision-tuple repeats expected and counted: `{pl['decision_tuple_overlap_expected']}` and `{pl['decision_tuple_overlap_counted']}`; "
        f"signature repeats: `{pl['exact_sha256_overlap_expected']}` and `{pl['exact_sha256_overlap_counted']}`; families counted: `{len(pl['families_with_a_planted_repeat_counted'])}`.",
        f"- Refusals before a generator is called: `{pl['refusals_held']}` of `{len(pl['refusals'])}` ("
        + "; ".join(r["attempt"] for r in pl["refusals"]) + ").",
        "",
        "### What the counter counts",
        "",
        f"Every `dev` item, each family against itself. Rows as expected: `{ic['n_as_expected']}` of `{ic['n_rows']}`.",
        "",
        "| Edit of an item | Has to count as a decision-tuple repeat | Counted, of items edited | Signature repeats counted | Reported configuration still matches |",
        "|---|---|---|---|---|",
    ]
    for control in ic["controls"]:
        rows = [r for r in ic["rows"] if r["control"] == control["control"]]
        n = sum(r["n_items_edited"] for r in rows)
        lines.append(
            f"| {control['edited']} (`{control['control']}`) | {_yes(control['decision_tuple_repeat_expected'])} | "
            f"`{sum(r['decision_tuple_repeats_counted'] for r in rows)}` of `{n}` | "
            f"`{sum(r['signature_repeats_counted'] for r in rows)}` | "
            f"`{sum(r['configuration_matches_reported'] for r in rows)}` |"
        )
    cr = m["configuration_reading"]
    lines += [
        "",
        "### The reported configuration",
        "",
        f"The pattern `{cr['pattern']}` decides which facts are amounts. Keys it drops whose values never hold a decimal point:",
        "",
    ]
    for family, keys in cr["keys_dropped_that_never_hold_a_decimal_point"].items():
        if keys:
            lines.append(f"- `{family}`: " + ", ".join(f"`{k}`" for k in keys))
    lines += [
        "",
        "| `val_cal` against `dev` | `repeat` | `new_amounts`, as the tree reads it | `new_configuration`, as the tree reads it | `new_amounts`, digits without a point kept | `new_configuration`, digits without a point kept |",
        "|---|---|---|---|---|---|",
    ]
    for family, row in cr["val_cal_against_dev"].items():
        a, b = row["as_the_tree_reads_it"], row["digits_without_a_point_kept_as_a_code"]
        lines.append(
            f"| `{family}` | `{a['repeat']}` | `{a['new_amounts']}` | `{a['new_configuration']}` | "
            f"`{b['new_amounts']}` | `{b['new_configuration']}` |"
        )
    dr = m["decision_record"]
    lines += [
        "",
        f"- The gated counts read the whole tuple; this reading moves them: {_yes(cr['gated_counts_affected'])}.",
        "",
        "### The decision record",
        "",
        f"`{dr['schema']['path']}`. Statuses: "
        + ", ".join(f"`{s}`" for s in dr["schema"]["statuses"]) + ".",
        "",
        "| Choice | Values |",
        "|---|---|",
    ]
    for key, allowed in dr["schema"]["choices"].items():
        lines.append(f"| `{key}` | " + ", ".join(f"`{a}`" for a in allowed) + " |")
    ctl = dr["controls"]
    lines += [
        "",
        f"Scripted records: `{ctl['n_rows']}`; have to stand: `{ctl['n_have_to_stand']}`; as expected: `{ctl['n_as_expected']}`.",
        "",
        "| Scripted record | Has to stand | Stands | Reason expected |",
        "|---|---|---|---|",
    ]
    for row in ctl["rows"]:
        lines.append(
            f"| {row['record']} | {_yes(row['has_to_stand'])} | {_yes(row['stands'])} | "
            f"{row['reason_expected'] or ''} |"
        )
    lines += ["", END]
    return "\n".join(lines)


def spliced(text: str, block: str) -> str:
    if BEGIN not in text or END not in text:
        raise RenewalDesignError(f"{DOC_REL} lacks the generated block markers")
    head, rest = text.split(BEGIN, 1)
    return head + block + rest.split(END, 1)[1]


def expectation_problems(m: dict[str, Any]) -> list[str]:
    """What has to hold for the manifest to be written at all."""
    problems = []
    ic, pl, ctl = m["instrument_controls"], m["planted_stand_in"], m["decision_record"]["controls"]
    if ic["n_as_expected"] != ic["n_rows"]:
        problems.append("an instrument control is not as expected")
    if pl["decision_tuple_overlap_counted"] != pl["decision_tuple_overlap_expected"]:
        problems.append("planted decision-tuple repeats were not all counted")
    if pl["exact_sha256_overlap_counted"] != pl["exact_sha256_overlap_expected"]:
        problems.append("planted signature repeats were not all counted")
    if pl["refusals_held"] != len(pl["refusals"]):
        problems.append("a stand-in that had to be refused was not, or a generator was called")
    if ctl["n_as_expected"] != ctl["n_rows"]:
        problems.append("a scripted decision record was not read as expected")
    if any(m["statement"][k] for k in ("test_frozen_built", "frozen_seed_used", "probe_run")):
        problems.append("the statement says the split, its seed or the probe was used")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--record-check", action="store_true")
    args = parser.parse_args(argv)
    manifest_path, doc_path = ROOT / MANIFEST_REL, ROOT / DOC_REL

    if args.record_check:
        problems = tree_record_problems()
        status = json.loads((ROOT / RECORD_REL).read_text(encoding="utf-8")).get("status")
        print(json.dumps({"record": RECORD_REL, "status": status, "problems": problems}, indent=2))
        return 1 if problems else 0

    if args.write and not (ROOT / RECORD_REL).exists():
        (ROOT / RECORD_REL).write_text(render(undecided_record()), encoding="utf-8")
    committed = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else None
    manifest = build(committed if args.check else None)
    problems = expectation_problems(manifest)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    text = render(manifest)
    doc = spliced(doc_path.read_text(encoding="utf-8"), document_block(manifest))
    if args.write:
        manifest_path.write_text(text, encoding="utf-8")
        doc_path.write_text(doc, encoding="utf-8")
        print(f"wrote {MANIFEST_REL} and the generated block of {DOC_REL}")
        return 0
    stale = [
        rel
        for rel, want, path in ((MANIFEST_REL, text, manifest_path), (DOC_REL, doc, doc_path))
        if not path.exists() or path.read_text(encoding="utf-8") != want
    ]
    if not manifest["staleness"]["at_the_evidence_commit"]["recomputed_in_this_run"]:
        print("the evidence commit is not in this clone; that comparison was not recomputed",
              file=sys.stderr)
    if stale:
        print("not what this tree gives: " + ", ".join(stale) + "; run make gb-renewal-design",
              file=sys.stderr)
        return 1
    print(f"{MANIFEST_REL} and the generated block of {DOC_REL} are what this tree gives")
    return 0


if __name__ == "__main__":
    sys.exit(main())
