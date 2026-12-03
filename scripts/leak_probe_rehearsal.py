"""Rehearse the authorized leak probe on a stand-in split; writes what happened (D076).

`make leak-probe DECISION=<id>` has never run on `test_frozen` under the protocol of
`DECISIONS.md` D058, and it may run only once an operator entry authorizes it (`ISSUES.md`
issue 22). This script walks the same code on a copy of the manifests in a temporary directory,
with the generator replaced where it would build the split:

- `dev` and `val_cal` are the real ones, at the size the manifests hash;
- the target is a **stand-in**: items drawn by the `dev` generator at another seed, with every
  item that repeats a signature or a decision tuple of `dev` or `val_cal` removed, so the gate
  must pass on it; and the same list with a known number of repeats planted, so the gate must
  fail by exactly that number.

No item of `test_frozen` is built: the real generator is spied on and the splits it was asked
for are written to the manifest. The stand-in says nothing about `test_frozen`. The entries
`D9xx` exist only in the temporary copy of `DECISIONS.md`. No model is called.

    PYTHONPATH=src python scripts/leak_probe_rehearsal.py --write   # manifest and packet block
    PYTHONPATH=src python scripts/leak_probe_rehearsal.py --check   # fail if either differs
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import freeze_tools  # noqa: E402

import contabench.audit.contamination as contamination  # noqa: E402
import contabench.generators.suite as suite  # noqa: E402
from contabench import frozen  # noqa: E402
from contabench.audit import leak_protocol as lp  # noqa: E402
from contabench.audit.provenance import engine_fingerprint_full, sha256_file  # noqa: E402

OUT = ROOT / "data/manifests/leak_probe_rehearsal.json"
PACKET = ROOT / "docs/LEAK_PROBE_OPERATOR_PACKET.md"
BEGIN, END = "<!-- BEGIN GENERATED: rehearsal -->", "<!-- END GENERATED: rehearsal -->"
SCHEMA_VERSION = "1.0.0"
STAND_IN_SOURCE, STAND_IN_SEED, STAND_IN_N = "dev", 20261202, 20
# Planted repeats of `val_cal` items: verbatim (signature and decision tuple) and under another
# name and signature (decision tuple only), by family.
PLANT_VERBATIM = {"T1_ncm_rgi": 2, "T6_transition_calc": 1}
PLANT_RENAMED = {"T2_fiscal_coding": 3, "T4_iss_lc116": 1}
# The files whose text decides what this script reports. A test holds the manifest to them.
INPUT_FILES = (
    "scripts/leak_probe_rehearsal.py",
    "scripts/freeze_tools.py",
    "src/contabench/frozen.py",
    "src/contabench/audit/leak_protocol.py",
    "src/contabench/audit/contamination.py",
)
OTHER_ENGINE_FILE = "src/contabench/eval/loss.py"  # fingerprinted, not a probe source
PROBE_SOURCE_FILE = "src/contabench/generators/suite.py"
HEAD = "## 2026-12-09 — {ident}: An Entry Written for the Rehearsal\n\n- **Decision:** none.\n"
GRANT = f"{frozen.MARKER}: {{ident}} {{purpose}}"
REVOKE = f"{frozen.REVOKE_MARKER}: {{ident}} {{purpose}}"


def render(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------
# The sandbox and the stand-in
# ---------------------------------------------------------------------------


def copy_tree(dest: Path) -> Path:
    """The files the protocol reads, in a directory it may write to."""
    rels = [lp.EVIDENCE_REL, lp.ACCESS_LOG_REL, lp.GOLD_MANIFEST_REL, "DECISIONS.md"]
    for rel in [*rels, *engine_fingerprint_full(ROOT)["files"]]:
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, dest / rel)
    return dest


def add_entry(root: Path, ident: str, *lines: str) -> None:
    path = root / "DECISIONS.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text + "\n" + HEAD.format(ident=ident) + "".join(f"{line}\n" for line in lines),
        encoding="utf-8",
    )


def make_manifests(root: Path) -> None:
    """What `make manifests` does to the engine block, on the sandbox."""
    path = root / lp.GOLD_MANIFEST_REL
    gold = json.loads(path.read_text(encoding="utf-8"))
    gold["engine"] = engine_fingerprint_full(root)
    path.write_text(render(gold), encoding="utf-8")


class Spy:
    """Replaces `leak_protocol.generate_full_split`. Hands out the stand-in for the split and
    the real, cached `dev` and `val_cal`; records every split the real generator was asked for."""

    def __init__(self) -> None:
        self.real_calls: list[str] = []
        self.target_builds = 0
        self.target: list[Any] = []
        self._real = suite.generate_full_split
        self._cache: dict[tuple[Any, ...], Any] = {}

    def real(self, split: str, seed: int | None = None, n_per_family: int = 100) -> Any:
        if split == frozen.FROZEN_SPLIT:
            raise AssertionError("the rehearsal never builds the split")
        key = (split, seed, n_per_family)
        if key not in self._cache:
            self.real_calls.append(split)
            self._cache[key] = self._real(split, seed=seed, n_per_family=n_per_family)
        return self._cache[key]

    def __call__(
        self, split: str, seed: int | None = None, n_per_family: int = 100, *, frozen_access=None
    ) -> Any:
        frozen.require(split, frozen_access)
        if split == frozen.FROZEN_SPLIT:
            self.target_builds += 1
            return list(self.target), []
        return self.real(split, seed=seed, n_per_family=n_per_family)


def build_stand_ins(spy: Spy) -> tuple[list[Any], list[Any], dict[str, Any]]:
    """(a list the gate must pass, the same with repeats planted, what was done)."""
    reference = [it for split in lp.REFERENCE_SPLITS for it in spy.real(split)[0]]
    signatures = {it.signature_sha256 for it in reference}
    tuples = {contamination._decision_tuple(it) for it in reference}
    drawn, _ = spy.real(STAND_IN_SOURCE, seed=STAND_IN_SEED, n_per_family=STAND_IN_N)
    clean = [
        it
        for it in drawn
        if it.signature_sha256 not in signatures and contamination._decision_tuple(it) not in tuples
    ]
    cal = spy.real("val_cal")[0]
    planted = list(clean)
    for family, k in PLANT_VERBATIM.items():
        planted += [it for it in cal if it.family == family][:k]
    for family, k in PLANT_RENAMED.items():
        for it in [it for it in cal if it.family == family][-k:]:
            name = f"stand_in_{it.task_id}"
            planted.append(
                it.model_copy(
                    update={
                        "task_id": name,
                        "facts": {**it.facts, "entity": "Empresa de Ensaio Ltda"},
                        "signature_sha256": hashlib.sha256(name.encode()).hexdigest(),
                    }
                )
            )
    by_family = dict(PLANT_VERBATIM)
    for family, k in PLANT_RENAMED.items():
        by_family[family] = by_family.get(family, 0) + k
    described = {
        "source": f"{STAND_IN_SOURCE} generator, seed {STAND_IN_SEED}, {STAND_IN_N} per family",
        "n_drawn": len(drawn),
        "n_removed_for_repeating_dev_or_val_cal": len(drawn) - len(clean),
        "n_clean": len(clean),
        "planted": {
            "verbatim_by_family": PLANT_VERBATIM,
            "renamed_by_family": PLANT_RENAMED,
            "expected_exact_sha256_overlap": sum(PLANT_VERBATIM.values()),
            "expected_decision_tuple_overlap": sum(by_family.values()),
            "expected_decision_tuple_overlap_by_family": dict(sorted(by_family.items())),
            "n_items": len(planted),
        },
        "says_about_test_frozen": "nothing",
    }
    return clean, planted, described


# ---------------------------------------------------------------------------
# 1. Authorization parsing
# ---------------------------------------------------------------------------


def _d058_reading(text: str, ident: str, purpose: str) -> bool:
    """The reading of `frozen.py` before D076, kept here to show which texts changed outcome."""
    marks = list(frozen._HEADING.finditer(text))
    entries: dict[str, str] = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        entries.setdefault(m.group(1), text[m.start() : end])
    body = entries.get(ident)
    return body is not None and bool(
        re.search(rf"^.*{frozen.MARKER}: {ident} {purpose}\b", body, re.MULTILINE)
    )


def _auth_cases() -> list[dict[str, Any]]:
    g = GRANT.format(ident="D900", purpose="leak_probe")
    r = REVOKE.format(ident="D900", purpose="leak_probe")
    e900, e901 = HEAD.format(ident="D900"), HEAD.format(ident="D901")

    def case(name: str, text: str, expect: bool, ask: str | None = "D900", purpose="leak_probe"):
        return {"case": name, "text": text, "ask": ask, "purpose": purpose, "expect": expect}

    return [
        case("bullet, bold label, backticks", f"{e900}- **Access:** `{g}`\n", True),
        case("bullet only", f"{e900}- {g}\n", True),
        case("bare line", f"{e900}\n{g}\n", True),
        case("backticks only, trailing spaces", f"{e900}\n`{g}`   \n", True),
        case("CRLF line endings", (e900 + f"- {g}\n").replace("\n", "\r\n"), True),
        case(
            "two purposes on two lines, asked for the second",
            f"{e900}- {g}\n- {GRANT.format(ident='D900', purpose='freeze_generation')}\n",
            True,
            purpose="freeze_generation",
        ),
        case(
            "withdrawal of another purpose",
            f"{e900}- {g}\n\n{e901}- {REVOKE.format(ident='D900', purpose='confirmatory_run')}\n",
            True,
        ),
        case(
            "withdrawal only quoted in a sentence",
            f"{e900}- {g}\n\n{e901}- A line `{r}` would withdraw it; this entry does not.\n",
            True,
        ),
        case("no entry named", f"{e900}- {g}\n", False, ask=None),
        case("entry not in the file", f"{e900}- {g}\n", False, ask="D905"),
        case("id in lower case", f"{e900}- {g}\n", False, ask="d900"),
        case("entry without the line", e900, False),
        case("placeholder for the id", f"{e900}- {frozen.MARKER}: <id> leak_probe\n", False),
        case("line names another entry", f"{e900}- {frozen.MARKER}: D901 leak_probe\n", False),
        case("line sits in another entry", f"{e900}\n{e901}- {g}\n", False),
        case("purpose with a suffix", f"{e900}- {g}_and_more\n", False),
        case("another purpose asked", f"{e900}- {g}\n", False, purpose="confirmatory_run"),
        case("two spaces after the colon", f"{e900}- {frozen.MARKER}:  D900 leak_probe\n", False),
        case(
            "sentence that says the entry does not grant",
            f"{e900}- This entry does not carry `{g}` and grants nothing.\n",
            False,
        ),
        case("words after the line", f"{e900}- {g} once the engine is final\n", False),
        case("block quote", f"{e900}> {g}\n", False),
        case("fenced block", f"{e900}```\n{g}\n```\n", False),
        # Read on the page since D094; each of these granted under D076.
        case("HTML comment over several lines", f"{e900}\n<!--\n{g}\n-->\n", False),
        case("indented line", f"{e900}\n    {g}\n", False),
        case("bare line straight under a list item", f"{e900}{g}\n", False),
        case("line continued by the line below", f"{e900}- {g}\nis not granted.\n", False),
        case("bold label that is not the label", f"{e900}- **Not granted:** {g}\n", False),
        case("collapsed HTML element", f"{e900}\n<details>\n\n- {g}\n\n</details>\n", False),
        case(
            "entry that exists only inside a fence of another",
            f"{e901}\n```\n{e900}\n{g}\n\n```\n",
            False,
        ),
        # Refused since D103; each of these granted under D094.
        case(
            "inline code span left open above, across a blank line",
            f"{e900}\nThe line is `not\n\n{g}\n",
            False,
        ),
        case("block of two dollar signs around the line", f"{e900}\n$$\n\n{g}\n\n$$\n", False),
        case(
            "two dollar signs in a code span and single dollar signs above",
            f"{e900}- A `$$` block; R$ 0.05.\n- {g}\n",
            True,
        ),
        case("id heads two entries", f"{e900}- {g}\n\n{e900}- **Decision:** other.\n", False),
        case("a `## ` line inside the entry", f"{e900}- {g}\n## Notes\n", False),
        case("withdrawn in a later entry", f"{e900}- {g}\n\n{e901}- {r}\n", False),
        case("withdrawn in the same entry", f"{e900}- {g}\n- {r}\n", False),
        case("withdrawn before the first entry", f"{r}\n\n{e900}- {g}\n", False),
    ]


def rehearse_authorization(tmp: Path) -> list[dict[str, Any]]:
    rows = []
    path = tmp / "DECISIONS.md"
    for c in _auth_cases():
        path.write_bytes(c["text"].encode("utf-8"))
        try:
            access = frozen.authorize(c["purpose"], c["ask"], path)
            granted, refusal = (access.decision, access.purpose) == (c["ask"], c["purpose"]), None
        except frozen.FrozenSplitAccessError as exc:
            granted, refusal = False, str(exc)
        before = c["ask"] is not None and _d058_reading(c["text"], c["ask"], c["purpose"])
        rows.append(
            {
                "case": c["case"],
                "expected": "granted" if c["expect"] else "refused",
                "outcome": "granted" if granted else "refused",
                "outcome_under_the_d058_reading": "granted" if before else "refused",
                "refusal": refusal,
                "held": granted is c["expect"],
            }
        )
    return rows


# ---------------------------------------------------------------------------
# 2-5. The walk on the sandbox
# ---------------------------------------------------------------------------


def _files(root: Path) -> dict[str, bytes]:
    return {rel: (root / rel).read_bytes() for rel in (lp.EVIDENCE_REL, lp.ACCESS_LOG_REL)}


def _log(root: Path) -> dict[str, Any]:
    return json.loads((root / lp.ACCESS_LOG_REL).read_text(encoding="utf-8"))


def _state(root: Path) -> dict[str, Any]:
    """What `make leak-probe-check`, its strict form and the freeze item say of the sandbox."""
    loose, strict = lp.check(root), lp.check(root, require_current=True)
    ev = loose["evidence"]
    item_ok, item_detail = freeze_tools._c_leak_evidence(root)
    return {
        "validate_step_passes": loose["passed"],
        "validate_step_problems": loose["problems"],
        "state": ev["state"],
        "usable_at_freeze": ev["usable_at_freeze"],
        "require_current_passes": strict["passed"],
        "freeze_item_passes": item_ok,
        "freeze_item_detail": re.sub(r"adopted from [0-9a-f]{7}", "adopted", item_detail),
        "moved_since_measured": {
            "engine": ev["moved_since_measured"]["engine"],
            "probe_sources": ev["moved_since_measured"]["probe_sources"],
            "n_reference_families": len(ev["moved_since_measured"]["reference_items"]),
        },
        "n_records": ev["n_accesses_recorded"],
        "last_record": {k: ev["last_access"][k] for k in ("n", "kind", "authorized_by")},
    }


def _probe(spy: Spy, root: Path, access: Any) -> dict[str, Any]:
    """One call of the probe: refused or run, what was built, what changed on disk."""
    before, builds, log_before = _files(root), spy.target_builds, _log(root)
    try:
        report = lp.run_authorized_probe(access, root=root)
        refusal = None
    except frozen.FrozenSplitAccessError as exc:
        report, refusal = None, str(exc)
    after = _files(root)
    out: dict[str, Any] = {
        "ran": report is not None,
        "refusal": refusal,
        "stand_in_built": spy.target_builds - builds,
        "evidence_file_changed": before[lp.EVIDENCE_REL] != after[lp.EVIDENCE_REL],
        "records_appended": len(_log(root)["accesses"]) - len(log_before["accesses"]),
        "ledger_extends_the_one_before": not lp.ledger_extends(log_before, _log(root)),
    }
    if report is not None:
        out["counts"] = {
            key: report[key]
            for key in ("n_dev", "n_test", *lp.GATE_KEYS, "decision_tuple_overlap_by_family")
        }
        record = _log(root)["accesses"][-1]
        out["record"] = {
            "n": record["n"],
            "kind": record["kind"],
            "authorized_by": record["authorized_by"],
            "gate": record["gate"],
            "evidence_sha256_is_of_the_file": record["evidence_sha256"]
            == lp.sha256_bytes(after[lp.EVIDENCE_REL]),
            "binding_is_of_the_sandbox": record["binding"] == lp.current_binding(root),
        }
    return out


def _touch(root: Path, rel: str) -> bytes:
    path = root / rel
    kept = path.read_bytes()
    path.write_bytes(kept + b"\n# a line added for the rehearsal\n")
    return kept


def rehearse_refusals(spy: Spy, base: Path, tmp: Path, clean: list[Any]) -> list[dict[str, Any]]:
    """Each refusal on a fresh copy of the sandbox; none may build the stand-in or write."""
    spy.target = clean
    rows = []

    def run(name: str, prepare, purpose: str = "leak_probe", issue_from: Path | None = None):
        root = tmp / f"refusal_{len(rows)}"
        shutil.copytree(base, root)
        add_entry(root, "D900", "- " + GRANT.format(ident="D900", purpose=purpose))
        access = prepare(root)
        if access is ...:
            access = frozen.authorize(purpose, "D900", issue_from or root / "DECISIONS.md")
        result = _probe(spy, root, access)
        rows.append(
            {
                "case": name,
                "refusal": result["refusal"],
                "stand_in_built": result["stand_in_built"],
                "files_written": result["evidence_file_changed"] or result["records_appended"] != 0,
                "held": not result["ran"]
                and result["stand_in_built"] == 0
                and not result["evidence_file_changed"]
                and result["records_appended"] == 0,
            }
        )

    def edit_log(change):
        def prepare(root: Path):
            log = _log(root)
            change(log)
            (root / lp.ACCESS_LOG_REL).write_text(lp.render(log), encoding="utf-8")
            return ...

        return prepare

    def edit_evidence(root: Path):
        path = root / lp.EVIDENCE_REL
        evidence = json.loads(path.read_text(encoding="utf-8"))
        evidence["rendered_minhash_max"] = 0.1
        path.write_text(lp.render_evidence(evidence), encoding="utf-8")
        return ...

    def move_reference(root: Path):
        path = root / lp.GOLD_MANIFEST_REL
        gold = json.loads(path.read_text(encoding="utf-8"))
        gold["splits"]["val_cal"]["families"]["T3_simples_nacional"]["items_sha256"] = "0" * 64
        path.write_text(render(gold), encoding="utf-8")
        return ...

    def revoke_after_issue(root: Path):
        access = frozen.authorize("leak_probe", "D900", root / "DECISIONS.md")
        add_entry(root, "D901", "- " + REVOKE.format(ident="D900", purpose="leak_probe"))
        return access

    def spend(root: Path):
        log = _log(root)
        log["accesses"].append(
            {**log["accesses"][-1], "n": 2, "kind": "authorized", "authorized_by": "D900"}
        )
        for key in ("asserted_by", "recorded_by", "evidence_commit", "reproduced_since"):
            log["accesses"][-1].pop(key, None)
        (root / lp.ACCESS_LOG_REL).write_text(lp.render(log), encoding="utf-8")
        return ...

    elsewhere = tmp / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "DECISIONS.md").write_text(
        HEAD.format(ident="D907") + "- " + GRANT.format(ident="D907", purpose="leak_probe") + "\n",
        encoding="utf-8",
    )

    run("no access", lambda root: None)
    run("the entry id as a string", lambda root: "D900")
    run("an access for another purpose", lambda root: ..., purpose="confirmatory_run")
    run(
        "an access issued from a file whose entry this tree does not have",
        lambda root: frozen.authorize("leak_probe", "D907", elsewhere / "DECISIONS.md"),
    )
    run("authorization withdrawn after the access was issued", revoke_after_issue)
    run("the entry already authorized a recorded probe", spend)
    run("ledger records out of order", edit_log(lambda log: log["accesses"][0].update(n=7)))
    run("ledger parameters edited", edit_log(lambda log: log["parameters"].update(threshold=0.9)))
    run("evidence file edited by hand", edit_evidence)
    run(
        "engine changed and `make manifests` not run",
        lambda root: (_touch(root, OTHER_ENGINE_FILE), ...)[1],
    )
    run("gold manifest names other reference items", move_reference)
    return rows


def rehearse_walk(spy: Spy, root: Path, clean: list[Any], planted: list[Any]) -> list[dict]:
    """One ledger from the committed state through append, stale, withdrawal and a failed gate."""
    steps: list[dict[str, Any]] = []

    def step(name: str, probe: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
        row = {"step": name, **({"probe": probe} if probe else {}), **extra, "after": _state(root)}
        steps.append(row)
        return row

    def grant(ident: str) -> Any:
        add_entry(
            root, ident, "- **Access:** `" + GRANT.format(ident=ident, purpose="leak_probe") + "`"
        )
        return frozen.authorize("leak_probe", ident, root / "DECISIONS.md")

    committed_engine_is_recorded = not lp.moved_since(
        _log(root)["accesses"][-1]["binding"], lp.current_binding(root)
    )["engine"]
    step("the committed files, copied", committed_engine_is_recorded=committed_engine_is_recorded)

    spy.target = clean
    first = grant("D900")
    step("entry D900 grants; probe on the clean stand-in", _probe(spy, root, first))
    step("the same access used a second time", _probe(spy, root, first))

    kept = _touch(root, OTHER_ENGINE_FILE)
    step("an engine file that is not a probe source changes")
    (root / OTHER_ENGINE_FILE).write_bytes(kept)
    step("that file is restored byte for byte")
    _touch(root, PROBE_SOURCE_FILE)
    step("a generator source changes")
    make_manifests(root)
    step("`make manifests` on the changed engine")

    second = grant("D901")
    step("entry D901 grants; probe on the clean stand-in", _probe(spy, root, second))

    add_entry(root, "D902", "- " + REVOKE.format(ident="D901", purpose="leak_probe"))
    step("entry D902 withdraws D901 after its probe")
    step("a probe under the withdrawn D901", _probe(spy, root, second))

    spy.target = planted
    third = grant("D903")
    step("entry D903 grants; probe on the stand-in with planted repeats", _probe(spy, root, third))

    spy.target = clean
    fourth = grant("D904")
    step("entry D904 grants; probe on the clean stand-in", _probe(spy, root, fourth))
    return steps


def rehearse_reversals(spy: Spy, root: Path, tmp: Path, clean: list[Any]) -> list[dict[str, Any]]:
    """Ways a recorded access could be made to disappear, and what notices each."""
    rows = []
    spy.target = clean
    honest_log, honest_files = _log(root), _files(root)

    def attempt(name: str, change) -> None:
        trial = tmp / f"reversal_{len(rows)}"
        shutil.copytree(root, trial)
        change(trial)
        check = lp.check(trial)
        rows.append(
            {
                "attempt": name,
                "validate_step_notices": not check["passed"],
                "validate_step_problems": check["problems"],
                "ledger_extends_notices": bool(lp.ledger_extends(honest_log, _log(trial))),
                "ledger_extends_problems": lp.ledger_extends(honest_log, _log(trial)),
                "a_new_probe_is_refused": bool(lp.preflight_problems(trial)),
            }
        )

    def drop_the_failed_probe_and_the_one_after(trial: Path) -> None:
        # The record left on top was made on the clean stand-in, like the one removed, so the
        # evidence file already on disk is byte for byte the one that record names.
        log = _log(trial)
        del log["accesses"][-2:]
        (trial / lp.ACCESS_LOG_REL).write_text(lp.render(log), encoding="utf-8")
        on_disk = lp.sha256_bytes(honest_files[lp.EVIDENCE_REL])
        assert on_disk == log["accesses"][-1]["evidence_sha256"]

    def drop_a_middle_record(trial: Path) -> None:
        log = _log(trial)
        del log["accesses"][1]
        for i, rec in enumerate(log["accesses"], start=1):
            rec["n"] = i
        (trial / lp.ACCESS_LOG_REL).write_text(lp.render(log), encoding="utf-8")

    def edit_a_record(trial: Path) -> None:
        log = _log(trial)
        log["accesses"][-2]["gate"] = {
            "exact_sha256_overlap": 0,
            "decision_tuple_overlap": 0,
            "passed": True,
        }
        (trial / lp.ACCESS_LOG_REL).write_text(lp.render(log), encoding="utf-8")

    def edit_the_statement(trial: Path) -> None:
        log = _log(trial)
        log["before_protocol"]["accesses_counted"] = True
        (trial / lp.ACCESS_LOG_REL).write_text(lp.render(log), encoding="utf-8")

    def die_between_the_two_writes(trial: Path) -> None:
        add_entry(trial, "D905", "- " + GRANT.format(ident="D905", purpose="leak_probe"))
        access = frozen.authorize("leak_probe", "D905", trial / "DECISIONS.md")
        real_replace, calls = lp._replace, []

        def dies_on_the_ledger(path: Path, text: str) -> None:
            calls.append(path.name)
            if len(calls) == 2:
                raise OSError("the process died here")
            real_replace(path, text)

        # The planted stand-in, so the evidence written is not the bytes already on file.
        spy.target = planted_for_crash
        lp._replace = dies_on_the_ledger
        try:
            lp.run_authorized_probe(access, root=trial)
        except OSError:
            pass
        finally:
            lp._replace = real_replace
            spy.target = clean

    planted_for_crash = [*clean, *spy.real("val_cal")[0][:1]]
    attempt(
        "the failed probe and the probe after it removed, the evidence file left as it is",
        drop_the_failed_probe_and_the_one_after,
    )
    attempt("a middle record removed and the rest renumbered", drop_a_middle_record)
    attempt("the gate of an earlier failed record rewritten as passed", edit_a_record)
    attempt("the statement on unlogged runs before D058 rewritten", edit_the_statement)
    attempt(
        "the process dies after the evidence is written and before the ledger",
        die_between_the_two_writes,
    )
    return rows


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------


def reference_items_sha256() -> str:
    gold = json.loads((ROOT / lp.GOLD_MANIFEST_REL).read_text(encoding="utf-8"))
    refs = lp.binding_from({"sha256": "", "files": {}}, gold)["reference_items"]
    return lp.sha256_bytes(json.dumps(refs, sort_keys=True).encode("utf-8"))


def inputs() -> dict[str, Any]:
    return {
        "files": {rel: sha256_file(ROOT / rel) for rel in INPUT_FILES},
        "dev_and_val_cal_items_sha256": reference_items_sha256(),
    }


def _expectations(report: dict[str, Any]) -> dict[str, bool]:
    """What the walk must show. Each is read from the rows above it, none is assumed."""
    walk = {row["step"]: row for row in report["ledger_walk"]}
    names = list(walk)
    planted = report["stand_in"]["planted"]
    failed = walk[names[10]]["probe"]["counts"]
    rev = {row["attempt"]: row for row in report["reversal_attempts"]}
    rev_names = list(rev)
    return {
        "every authorization case came out as expected": all(
            r["held"] for r in report["authorization_cases"]
        ),
        "every refusal came before the stand-in was built and wrote nothing": all(
            r["held"] for r in report["refusals_before_the_split_is_built"]
        ),
        "the committed files pass the validate step and are not usable at the freeze": walk[
            names[0]
        ]["after"]["validate_step_passes"]
        and not walk[names[0]]["after"]["usable_at_freeze"],
        "an authorized probe appends one record and its evidence reads current": walk[names[1]][
            "probe"
        ]["records_appended"]
        == 1
        and walk[names[1]]["after"]["state"] == "current"
        and walk[names[1]]["after"]["freeze_item_passes"]
        and walk[names[1]]["after"]["require_current_passes"],
        "one entry authorizes one probe": not walk[names[2]]["probe"]["ran"]
        and walk[names[2]]["probe"]["stand_in_built"] == 0,
        "any engine change reads stale and keeps the validate step passing": all(
            walk[names[i]]["after"]["state"] == "stale"
            and walk[names[i]]["after"]["validate_step_passes"]
            and not walk[names[i]]["after"]["freeze_item_passes"]
            for i in (3, 5, 6)
        ),
        "restoring the bytes reads current again": walk[names[4]]["after"]["state"] == "current",
        "only a generator change is listed as a moved probe source": walk[names[3]]["after"][
            "moved_since_measured"
        ]["probe_sources"]
        == []
        and walk[names[5]]["after"]["moved_since_measured"]["probe_sources"] == [PROBE_SOURCE_FILE],
        "a withdrawal after the probe reads revoked, keeps the record and fails the freeze item": walk[
            names[8]
        ]["after"]["state"]
        == "revoked"
        and walk[names[8]]["after"]["validate_step_passes"]
        and not walk[names[8]]["after"]["freeze_item_passes"]
        and not walk[names[8]]["after"]["require_current_passes"]
        and walk[names[8]]["after"]["n_records"] == walk[names[7]]["after"]["n_records"]
        and not walk[names[9]]["probe"]["ran"],
        "the planted repeats are counted exactly and the failed probe is recorded": failed[
            "exact_sha256_overlap"
        ]
        == planted["expected_exact_sha256_overlap"]
        and failed["decision_tuple_overlap"] == planted["expected_decision_tuple_overlap"]
        and failed["decision_tuple_overlap_by_family"]
        == planted["expected_decision_tuple_overlap_by_family"]
        and failed["passed"] is False
        and walk[names[10]]["probe"]["records_appended"] == 1
        and not walk[names[10]]["after"]["validate_step_passes"]
        and not walk[names[10]]["after"]["freeze_item_passes"]
        and not walk[names[10]]["after"]["usable_at_freeze"],
        "a later passing probe restores the validate step": walk[names[11]]["after"][
            "validate_step_passes"
        ]
        and walk[names[11]]["after"]["state"] == "current",
        "every probe that ran extended the ledger": all(
            row["probe"]["ledger_extends_the_one_before"]
            for row in report["ledger_walk"]
            if "probe" in row
        ),
        "every removal or edit of the ledger is noticed by ledger_extends": all(
            rev[name]["ledger_extends_notices"] for name in rev_names[:4]
        ),
        "an interrupted probe is noticed by the validate step and blocks the next probe": rev[
            rev_names[4]
        ]["validate_step_notices"]
        and rev[rev_names[4]]["a_new_probe_is_refused"],
        "the real generator was never asked for the split": frozen.FROZEN_SPLIT
        not in report["real_generator_was_asked_for"],
    }


def build() -> dict[str, Any]:
    spy = Spy()
    cached = functools.lru_cache(maxsize=None)(contamination.minhash_signature)
    kept = (lp.generate_full_split, contamination.minhash_signature)
    lp.generate_full_split, contamination.minhash_signature = spy, cached  # type: ignore[assignment]
    try:
        with tempfile.TemporaryDirectory(prefix="contabench_leak_rehearsal_") as name:
            tmp = Path(name)
            clean, planted, stand_in = build_stand_ins(spy)
            base = copy_tree(tmp / "base")
            (tmp / "auth").mkdir()
            report: dict[str, Any] = {
                "schema_version": SCHEMA_VERSION,
                "protocol": "DECISIONS.md D076",
                "what": (
                    "the authorized leak probe of DECISIONS.md D058 walked on a temporary copy "
                    "of the manifests with a stand-in in place of the split; not a measurement "
                    "of test_frozen, not evidence for Guard G-b"
                ),
                "test_frozen_built": False,
                "model_calls": 0,
                "inputs": inputs(),
                "stand_in": stand_in,
                "authorization_cases": rehearse_authorization(tmp / "auth"),
                "refusals_before_the_split_is_built": rehearse_refusals(spy, base, tmp, clean),
            }
            walk_root = tmp / "walk"
            shutil.copytree(base, walk_root)
            report["ledger_walk"] = rehearse_walk(spy, walk_root, clean, planted)
            report["reversal_attempts"] = rehearse_reversals(spy, walk_root, tmp, clean)
            report["real_generator_was_asked_for"] = sorted(set(spy.real_calls))
            report["stand_in_builds"] = spy.target_builds
    finally:
        lp.generate_full_split, contamination.minhash_signature = kept
    report["not_rehearsed"] = [
        "the probe on test_frozen: its counts, its duration and whether its gate passes",
        "the purposes freeze_generation and confirmatory_run, which have no ledger",
        "a run of `make leak-probe` through make and the command line on a real entry",
        "a ledger that differs between two branches at a merge",
    ]
    report["expectations"] = _expectations(report)
    report["all_held"] = all(report["expectations"].values())
    return report


def packet_block(report: dict[str, Any]) -> str:
    walk = report["ledger_walk"]
    lines = [
        BEGIN,
        "",
        f"Generated by `scripts/leak_probe_rehearsal.py` from `{OUT.relative_to(ROOT).as_posix()}`. "
        "Every row is of the stand-in, on a temporary copy; none is of `test_frozen`.",
        "",
        "| Step | Probe | Records | State | `make validate` step | Freeze item |",
        "|---|---|---|---|---|---|",
    ]
    for row in walk:
        probe = row.get("probe")
        did = "none" if probe is None else "ran" if probe["ran"] else "refused before the build"
        after = row["after"]
        lines.append(
            f"| {row['step']} | {did} | {after['n_records']} | `{after['state']}` | "
            f"{'passes' if after['validate_step_passes'] else 'fails'} | "
            f"{'passes' if after['freeze_item_passes'] else 'fails'} |"
        )
    auth = report["authorization_cases"]
    changed = [r["case"] for r in auth if r["outcome"] != r["outcome_under_the_d058_reading"]]
    refusals = report["refusals_before_the_split_is_built"]
    lines += [
        "",
        f"- Authorization texts tried: {len(auth)}; granted: "
        f"{sum(r['outcome'] == 'granted' for r in auth)}; as expected: "
        f"{sum(r['held'] for r in auth)}. Texts the reading before D076 granted and this one "
        f"refuses: {len(changed)} ({'; '.join(changed)}).",
        f"- Refusals tried before the build: {len(refusals)}; the stand-in was built in "
        f"{sum(r['stand_in_built'] for r in refusals)} of them and a file was written in "
        f"{sum(r['files_written'] for r in refusals)}.",
        "- Planted repeats, expected and counted: signature "
        f"{report['stand_in']['planted']['expected_exact_sha256_overlap']} and "
        f"{walk[10]['probe']['counts']['exact_sha256_overlap']}; decision tuple "
        f"{report['stand_in']['planted']['expected_decision_tuple_overlap']} and "
        f"{walk[10]['probe']['counts']['decision_tuple_overlap']}.",
        "",
        "| Attempt to undo a recorded access | `make validate` step notices | `ledger_extends` notices | Next probe refused |",
        "|---|---|---|---|",
    ]
    for row in report["reversal_attempts"]:
        lines.append(
            f"| {row['attempt']} | {'yes' if row['validate_step_notices'] else 'no'} | "
            f"{'yes' if row['ledger_extends_notices'] else 'no'} | "
            f"{'yes' if row['a_new_probe_is_refused'] else 'no'} |"
        )
    held = sum(report["expectations"].values())
    lines += [
        "",
        f"- Expectations held: {held} of {len(report['expectations'])}. "
        f"The real generator was asked for: {', '.join(report['real_generator_was_asked_for'])}.",
        "",
        END,
    ]
    return "\n".join(lines)


def with_block(text: str, block: str) -> str:
    start, end = text.index(BEGIN), text.index(END) + len(END)
    return text[:start] + block + text[end:]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = build()
    text = render(report)
    packet = with_block(PACKET.read_text(encoding="utf-8"), packet_block(report))
    if args.write:
        OUT.write_text(text, encoding="utf-8")
        PACKET.write_text(packet, encoding="utf-8")
    stale = [
        path.relative_to(ROOT).as_posix()
        for path, want in ((OUT, text), (PACKET, packet))
        if path.read_text(encoding="utf-8") != want
    ]
    failed = [name for name, ok in report["expectations"].items() if not ok]
    print(
        json.dumps(
            {
                "test_frozen_built": False,
                "all_held": report["all_held"],
                "expectations_not_held": failed,
                "files_that_differ": stale,
            },
            indent=2,
        )
    )
    return 1 if failed or stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
