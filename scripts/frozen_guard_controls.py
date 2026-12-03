"""Negative controls of the guards on `test_frozen` (DECISIONS.md D095). Builds no item of it.

Issue 22 left three things open that this script exercises without an access:

1. **Generator guards.** Every function of `generators/suite.py` that the static audit
   (`contabench.audit.frozen_guards`) reports as guarded is called with the split's name and
   refused, under each kind of access that must not build: none, a string, an access for
   `leak_probe` outside a probe session, and accesses issued from a scripted file that is not
   this tree's `DECISIONS.md`. While those calls run, the suite's random generator is replaced
   by one that raises on its first draw, so a guard that failed would stop at the draw and the
   control would be reported as not held; no item could be built either way.
2. **The static audit itself.** Defects are planted in a copy of the suite's text (never
   imported, never run) and the audit must name each one. A copy of the tree with a planted
   defect must be refused by the probe's preflight and fail the check of `make validate`.
3. **What grants, and what evidence is usable.** Authorization lines in an HTML comment or
   indented as code grant nothing, and since D107 neither does one below an inline code span
   left open or below two dollar signs in a row, where a withdrawal still withdraws; `leak_protocol.freshness` is run on scripted records to
   show that only current, authorized, passed evidence is usable at the freeze.

Every access here is issued from a scripted `DECISIONS.md` in a temporary directory. None is
issued from the tree, and the tree's file is not edited. The manifest says nothing about
`test_frozen`: it records refusals.

    PYTHONPATH=src python scripts/frozen_guard_controls.py --write   # or --check
"""

from __future__ import annotations

import argparse
import contextlib
import inspect
import json
import random
import shutil
import sys
import tempfile
import types
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

import contabench.generators.suite as suite  # noqa: E402
from contabench import frozen  # noqa: E402
from contabench.audit import frozen_guards as guards  # noqa: E402
from contabench.audit import leak_protocol as lp  # noqa: E402
from contabench.audit.provenance import engine_fingerprint_full  # noqa: E402

OUT = ROOT / "data/manifests/frozen_guard_controls.json"
SPLIT = frozen.FROZEN_SPLIT
HEAD = "## 2026-12-09 — {ident}: An Entry Written for a Control\n\n- **Decision:** none.\n"
GRANT = f"{frozen.MARKER}: {{ident}} {{purpose}}"
REVOKE = f"{frozen.REVOKE_MARKER}: {{ident}} {{purpose}}"


def render(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def control(ident: str, what: str, expected: str, observed: Any, held: bool) -> dict[str, Any]:
    return {"id": ident, "what": what, "expected": expected, "observed": observed, "held": held}


# ---------------------------------------------------------------------------
# 1. Runtime refusals
# ---------------------------------------------------------------------------


class NoDraw(random.Random):
    """A generator that counts draws and raises on the first one."""

    draws = 0

    def random(self) -> float:
        type(self).draws += 1
        raise AssertionError("a draw was made")

    def getrandbits(self, k: int) -> int:
        type(self).draws += 1
        raise AssertionError("a draw was made")


@contextlib.contextmanager
def no_build() -> Iterator[None]:
    """Inside, every `random.Random` the suite makes raises on its first draw."""
    real = suite.random
    suite.random = types.SimpleNamespace(Random=NoDraw)  # type: ignore[assignment]
    NoDraw.draws = 0
    try:
        yield
    finally:
        suite.random = real  # type: ignore[assignment]


def scripted_access(tmp: Path, ident: str, purpose: str) -> frozen.FrozenAccess:
    """An access issued from a scripted file. The tree's DECISIONS.md is not read."""
    path = tmp / f"{ident}_{purpose}" / "DECISIONS.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    line = GRANT.format(ident=ident, purpose=purpose)
    path.write_text(HEAD.format(ident=ident) + f"- **Access:** `{line}`\n", encoding="utf-8")
    return frozen.authorize(purpose, ident, path)


def call_with(fn: Callable[..., Any], split: str, access: Any) -> Any:
    """Call a generator of the suite with the least it accepts."""
    params = inspect.signature(fn).parameters
    if fn.__name__ == "generate_full_split":
        return fn(split, n_per_family=1, frozen_access=access)
    rng = suite.random.Random(7)
    if fn.__name__ == "_t7_trajectory":
        return fn(
            rng,
            split,
            0,
            suite.TRAJECTORY_DATES,
            subtask="statutory_shift",
            is_export=False,
            is_null_flip=False,
            milestone_ids=True,
            frozen_access=access,
        )
    assert list(params)[:3] in (["rng", "split", "n"], ["rng", "split", "n_trajectories"]) or list(
        params
    )[:3] == ["rng", "split", "n_pairs"], fn.__name__
    return fn(rng, split, 1, frozen_access=access)


REFUSALS = {
    "no_access": "is not built without an authorized access",
    "outside_the_probe": "only inside the probe that records it",
    "not_this_trees_decisions": "was not issued from the DECISIONS.md of this tree",
}


def refusal_kind(exc: BaseException) -> str:
    if not isinstance(exc, frozen.FrozenSplitAccessError):
        return f"not refused: {type(exc).__name__}"
    return next((kind for kind, text in REFUSALS.items() if text in str(exc)), "other refusal")


def runtime_controls(tmp: Path, guarded: list[str]) -> list[dict[str, Any]]:
    cases: list[tuple[str, str, Callable[[], Any], bool]] = [
        ("no access", "no_access", lambda: None, False),
        ("a string naming a purpose", "no_access", lambda: "leak_probe", False),
        (
            "an access for leak_probe, outside a probe session",
            "outside_the_probe",
            lambda: scripted_access(tmp, "D901", "leak_probe"),
            False,
        ),
        (
            "an access for leak_probe from a scripted file, inside a probe session",
            "not_this_trees_decisions",
            lambda: scripted_access(tmp, "D902", "leak_probe"),
            True,
        ),
        (
            "an access for freeze_generation from a scripted file",
            "not_this_trees_decisions",
            lambda: scripted_access(tmp, "D903", "freeze_generation"),
            False,
        ),
        (
            "an access for confirmatory_run from a scripted file",
            "not_this_trees_decisions",
            lambda: scripted_access(tmp, "D904", "confirmatory_run"),
            False,
        ),
    ]
    out: list[dict[str, Any]] = []
    for name in guarded:
        fn = getattr(suite, name)
        observed: dict[str, str] = {}
        draws = 0
        for label, _, make, in_session in cases:
            access = make()
            with no_build():
                try:
                    if in_session:
                        with frozen.probe_session(access):
                            call_with(fn, SPLIT, access)
                    else:
                        call_with(fn, SPLIT, access)
                    observed[label] = "not refused: returned"
                except BaseException as exc:  # noqa: BLE001 - the kind of failure is the datum
                    observed[label] = refusal_kind(exc)
                draws += NoDraw.draws
        expected = {label: kind for label, kind, _, _ in cases}
        out.append(
            control(
                f"refuses/{name}",
                f"{name} called for {SPLIT} under each access that must not build",
                "every call refused for the reason named, before a draw",
                {"refusals": observed, "draws": draws},
                observed == expected and draws == 0,
            )
        )
    # The guard leaves the public splits alone: the same functions build `dev` with no access.
    built = {}
    for name in guarded:
        result = call_with(getattr(suite, name), "dev", None)
        built[name] = type(result).__name__
    out.append(
        control(
            "public_split_unaffected",
            "the same functions called for dev with no access",
            "each returns",
            built,
            len(built) == len(guarded),
        )
    )
    # One access opens one session.
    access = scripted_access(tmp, "D905", "leak_probe")
    with frozen.probe_session(access):
        pass
    try:
        with frozen.probe_session(access):
            pass
        second = "opened again"
    except frozen.FrozenSplitAccessError:
        second = "refused"
    try:
        with frozen.probe_session(scripted_access(tmp, "D906", "freeze_generation")):
            pass
        other = "opened"
    except frozen.FrozenSplitAccessError:
        other = "refused"
    out.append(
        control(
            "one_access_one_session",
            "a used leak_probe access opens a second session; a freeze_generation access opens one",
            "both refused",
            {"second_session": second, "other_purpose": other},
            (second, other) == ("refused", "refused"),
        )
    )
    return out


# ---------------------------------------------------------------------------
# 2. Defects planted in the text of the suite
# ---------------------------------------------------------------------------

GUARD_LINE = f"    {guards.GUARD_NAME}(split, {guards.ACCESS_PARAM})\n"


def _in_function(source: str, name: str, old: str, new: str) -> str:
    start = source.index(f"\ndef {name}(")
    end = source.find("\ndef ", start + 1)
    end = len(source) if end < 0 else end
    body = source[start:end]
    assert old in body, (name, old)
    return source[:start] + body.replace(old, new, 1) + source[end:]


def _after_guard(source: str, name: str, first: str) -> str:
    """Put one statement in front of the guard of `name`."""
    return _in_function(source, name, GUARD_LINE, f"    {first}\n{GUARD_LINE}")


ITEM_CALL = 'TaskInstance(task_id="x")'
PLANTS: list[tuple[str, str, str, Callable[[str], str]]] = [
    (
        "guard_removed",
        "the guard deleted from generate_t3_simples",
        "generate_t3_simples",
        lambda s: _in_function(s, "generate_t3_simples", GUARD_LINE, ""),
    ),
    (
        "guard_after_a_statement",
        "a statement placed before the guard of generate_t4_iss",
        "generate_t4_iss",
        lambda s: _after_guard(s, "generate_t4_iss", "first = rng.random()"),
    ),
    (
        "guard_under_a_condition",
        "the guard of generate_t1_ncm run only when n is positive",
        "generate_t1_ncm",
        lambda s: _in_function(s, "generate_t1_ncm", GUARD_LINE, f"    if n:\n    {GUARD_LINE}"),
    ),
    (
        "guard_handed_none",
        "the guard of generate_t6_transition handed None for the access",
        "generate_t6_transition",
        lambda s: _in_function(
            s, "generate_t6_transition", GUARD_LINE, f"    {guards.GUARD_NAME}(split, None)\n"
        ),
    ),
    (
        "guard_handed_another_split",
        "the guard of generate_t5_nfse_audit handed the literal dev",
        "generate_t5_nfse_audit",
        lambda s: _in_function(
            s,
            "generate_t5_nfse_audit",
            GUARD_LINE,
            f'    {guards.GUARD_NAME}("dev", {guards.ACCESS_PARAM})\n',
        ),
    ),
    (
        "weaker_guard_imported",
        "require_frozen_access imported as frozen.require, which does not ask where the "
        "access was issued",
        guards.GUARD_NAME,
        lambda s: s.replace("import require_build as", "import require as", 1),
    ),
    (
        "guard_rebound",
        "require_frozen_access reassigned to a function that does nothing",
        guards.GUARD_NAME,
        lambda s: s + f"\n\n{guards.GUARD_NAME} = lambda *a: None\n",
    ),
    (
        "new_generator_unguarded",
        "a new generator that takes a split and has no guard",
        "generate_t8_new",
        lambda s: (
            s
            + "\n\ndef generate_t8_new(rng, split, n):\n"
            + f"    return [{ITEM_CALL} for _ in range(n)]\n"
        ),
    ),
    (
        "item_built_without_a_split",
        "a new function that constructs an item and takes no split",
        "build_one",
        lambda s: s + f"\n\ndef build_one(rng):\n    return {ITEM_CALL}\n",
    ),
    (
        "access_dropped_in_a_call",
        "generate_full_split calls generate_t2_fiscal_coding without the access",
        "generate_full_split",
        lambda s: _in_function(
            s,
            "generate_full_split",
            "generate_t2_fiscal_coding(rng, split, n_per_family, frozen_access=frozen_access)",
            "generate_t2_fiscal_coding(rng, split, n_per_family)",
        ),
    ),
    (
        "exempt_function_builds",
        "the exempt _company_name made to construct an item",
        "_company_name",
        lambda s: _in_function(
            s, "_company_name", ") -> str:\n", f") -> str:\n    made = {ITEM_CALL}\n"
        ),
    ),
    (
        "generator_renamed",
        "generate_t7_trajectories renamed, guard kept",
        "generate_t7_trajectories",
        lambda s: s.replace("generate_t7_trajectories", "make_t7"),
    ),
]


def static_controls() -> list[dict[str, Any]]:
    source = (ROOT / guards.SUITE_REL).read_text(encoding="utf-8")
    out = []
    for ident, what, names, plant in PLANTS:
        changed = plant(source)
        found = guards.audit_suite_source(changed)["problems"] if changed != source else []
        out.append(
            control(
                f"static/{ident}",
                what,
                f"the audit reports a problem that names {names}",
                found,
                any(names in p for p in found),
            )
        )
    return out


def copy_tree(dest: Path) -> Path:
    """The files the check and the preflight read, in a directory that may be edited."""
    rels = [lp.EVIDENCE_REL, lp.ACCESS_LOG_REL, lp.GOLD_MANIFEST_REL, "DECISIONS.md"]
    for rel in [*rels, *engine_fingerprint_full(ROOT)["files"]]:
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, dest / rel)
    for path in sorted((ROOT / "scripts").glob("*.py")):
        (dest / "scripts").mkdir(exist_ok=True)
        shutil.copy(path, dest / "scripts" / path.name)
    return dest


def tree_controls(tmp: Path) -> list[dict[str, Any]]:
    """A tree with a planted defect is refused by the preflight and fails the check.

    The copy is text: its suite is never imported. The probe is then asked for, under an entry
    of the copy that grants it, and must refuse before the generator is asked for the split.
    """
    references = lp.build_references()
    asked: list[str] = []
    real = lp.generate_full_split

    def spy(split: str, *args: Any, **kwargs: Any) -> Any:
        asked.append(split)
        if split == SPLIT:
            raise AssertionError("the control never builds the split")
        return references[split]

    plants: list[tuple[str, str, Callable[[Path], None]]] = [
        (
            "unguarded_generator",
            "the guard deleted from generate_t3_simples in the copy",
            lambda root: (root / guards.SUITE_REL).write_text(
                _in_function(
                    (root / guards.SUITE_REL).read_text(encoding="utf-8"),
                    "generate_t3_simples",
                    GUARD_LINE,
                    "",
                ),
                encoding="utf-8",
            ),
        ),
        (
            "unlisted_access_site",
            "a new script in the copy that hands an access to generate_full_split",
            lambda root: (root / "scripts" / "build_it.py").write_text(
                "from contabench.generators.suite import generate_full_split\n\n\n"
                "def run(access):\n"
                '    return generate_full_split("dev", frozen_access=access)\n',
                encoding="utf-8",
            ),
        ),
    ]
    out = []
    lp.generate_full_split = spy  # type: ignore[assignment]
    try:
        for ident, what, plant in plants:
            root = copy_tree(tmp / ident)
            plant(root)
            decisions = root / "DECISIONS.md"
            line = GRANT.format(ident="D900", purpose="leak_probe")
            decisions.write_text(
                decisions.read_text(encoding="utf-8")
                + "\n"
                + HEAD.format(ident="D900")
                + f"- **Access:** `{line}`\n",
                encoding="utf-8",
            )
            before = {
                rel: (root / rel).read_bytes() for rel in (lp.EVIDENCE_REL, lp.ACCESS_LOG_REL)
            }
            asked.clear()
            preflight = [
                p
                for p in lp.preflight_problems(root, decision="D900", built=references)
                if p.startswith("guards: ")
            ]
            checked = [p for p in lp.check(root)["problems"] if p.startswith("guards: ")]
            try:
                lp.run_authorized_probe(frozen.authorize("leak_probe", "D900", decisions), root)
                probe = "ran"
            except frozen.FrozenSplitAccessError as exc:
                probe = "refused before the split is built" if "guards: " in str(exc) else "other"
            untouched = before == {rel: (root / rel).read_bytes() for rel in before}
            out.append(
                control(
                    f"tree/{ident}",
                    what,
                    "the preflight and the check each name it; the probe, under an entry of "
                    "the copy that grants it, refuses; the generator is not asked for the "
                    "split; evidence and ledger are untouched",
                    {
                        "preflight": preflight,
                        "check": checked,
                        "probe": probe,
                        "generator_asked_for_the_split": SPLIT in asked,
                        "evidence_and_ledger_untouched": untouched,
                    },
                    bool(preflight)
                    and bool(checked)
                    and probe == "refused before the split is built"
                    and SPLIT not in asked
                    and untouched,
                )
            )
    finally:
        lp.generate_full_split = real  # type: ignore[assignment]
    return out


# ---------------------------------------------------------------------------
# 3. What grants, and what evidence is usable
# ---------------------------------------------------------------------------

_G = GRANT.format(ident="D900", purpose="leak_probe")
_R = REVOKE.format(ident="D900", purpose="leak_probe")
_H = HEAD.format(ident="D900")
_H2 = HEAD.format(ident="D901")
AUTHORIZATION_TEXTS: list[tuple[str, str, str, bool]] = [
    ("own_line", "the line as a bullet of the entry (positive control)", _H + f"- `{_G}`\n", True),
    (
        "nested_bullet",
        "the line as a bullet indented two columns: a nested list item, not a code block; "
        "refused since the merge with D094, whose reading refuses any indented grant (D102)",
        _H + f"- Access:\n  - `{_G}`\n",
        False,
    ),
    (
        "html_comment",
        "the line inside an HTML comment that spans lines",
        _H + f"<!--\n{_G}\n-->\n",
        False,
    ),
    (
        "html_comment_one_line",
        "the comment and the line on one line",
        _H + f"<!-- {_G} -->\n",
        False,
    ),
    (
        "after_a_closed_comment",
        "the line after a comment that was closed and a blank line (positive control; D094 "
        "refuses the line directly under the comment as continuing it, D102)",
        _H + f"<!-- a note -->\n\n{_G}\n",
        True,
    ),
    (
        "comment_left_open_in_an_earlier_entry",
        "a comment opened in the entry before and never closed",
        _H2 + "<!-- a note\n\n" + _H + f"{_G}\n",
        False,
    ),
    (
        "comment_opener_inside_a_fence",
        "a comment opener inside a fenced block, the line after the fence and a blank line "
        "(positive control; D094 refuses the line directly under the fence, D102)",
        _H + f"```\n<!--\n```\n\n{_G}\n",
        True,
    ),
    ("indented_four", "the line indented four columns", _H + f"    {_G}\n", False),
    ("indented_tab", "the line indented with a tab", _H + f"\t{_G}\n", False),
    (
        "bullet_indented_four",
        "the line as a bullet indented four columns",
        _H + f"    - `{_G}`\n",
        False,
    ),
    # Since D107: the two contexts the wave-4 verifier found still granting under D094.
    (
        "after_an_unclosed_code_span",
        "the line after a blank line, below a sentence that opens an inline code span and "
        "does not close it (wave-4 verifier; granted under D094, refused since D107)",
        _H + f"\nThe line is `not\n\n{_G}\n",
        False,
    ),
    (
        "inside_a_math_block",
        "the line between blank lines inside a block opened and closed by two dollar signs "
        "(wave-4 verifier; granted under D094, refused since D107)",
        _H + f"\n$$\n\n{_G}\n\n$$\n",
        False,
    ),
    (
        "after_a_math_block_that_closed",
        "the line after such a block that was closed: refused as well, because the reader "
        "does not decide where a page ends a math block (D107)",
        _H + f"\n$$\nx\n$$\n\n- `{_G}`\n",
        False,
    ),
    (
        "after_closed_code_spans_and_single_dollar_signs",
        "the line after a list item that quotes two dollar signs in a code span and holds "
        "single dollar signs (positive control, D107)",
        _H + f"- A `$$` block; R$ 0.05 and $x$.\n- `{_G}`\n",
        True,
    ),
]


def authorization_controls() -> list[dict[str, Any]]:
    out = []
    for ident, what, text, grants in AUTHORIZATION_TEXTS:
        reading = frozen.read_decisions(text)
        granted = ("D900", "leak_probe") in reading.standing
        out.append(
            control(
                f"authorization/{ident}",
                what,
                "grants" if grants else "grants nothing",
                {
                    "grants": granted,
                    "not_counted_because": [why for _, _, why in reading.ignored],
                },
                granted is grants,
            )
        )
    for ident, what, tail in (
        (
            "withdrawal_after_an_unclosed_code_span",
            "a withdrawing line of a later entry below an inline code span left open",
            f"The operator wrote `this\n\n{_R}\n",
        ),
        (
            "withdrawal_inside_a_math_block",
            "a withdrawing line of a later entry inside a block of two dollar signs",
            f"\n$$\n\n{_R}\n\n$$\n",
        ),
    ):
        reading = frozen.read_decisions(_H + f"- `{_G}`\n\n" + _H2 + tail)
        out.append(
            control(
                f"authorization/{ident}",
                what,
                "withdraws: D107 refuses grants in this context and stops no withdrawal",
                {
                    "withdrawn": ("D900", "leak_probe") in reading.revocations,
                    "not_counted_because": [why for _, _, why in reading.ignored],
                },
                reading.revocations == {("D900", "leak_probe"): "D901"}
                and reading.grants == (("D900", "leak_probe"),)
                and reading.standing == (),
            )
        )
    text = _H + f"- `{_G}`\n\n" + _H2 + f"<!--\n{_R}\n-->\n"
    reading = frozen.read_decisions(text)
    out.append(
        control(
            "authorization/withdrawal_in_a_comment",
            "a withdrawing line inside an HTML comment of a later entry",
            "withdraws, as D094 reads a withdrawal in every context (the lane of D095 expected "
            "it to withdraw nothing; D102)",
            {
                "withdrawn": ("D900", "leak_probe") in reading.revocations,
                "not_counted_because": [why for _, _, why in reading.ignored],
            },
            reading.revocations == {("D900", "leak_probe"): "D901"} and reading.standing == (),
        )
    )
    return out


_STILL = {"engine": False, "probe_sources": [], "reference_items": []}
_PASSED = {"passed": True, "exact_sha256_overlap": 0, "decision_tuple_overlap": 0}
_AUTHORIZED = {"kind": "authorized", "authorized_by": "D900"}
_ADOPTED = {"kind": "adopted", "authorized_by": None, "reproduced_since": False}
_SUITE = [guards.SUITE_REL]
FRESHNESS_CASES: list[tuple[str, str, tuple[Any, ...], dict[str, Any]]] = [
    (
        "authorized_current_passed",
        "measured by an authorized access on this engine, gate passed (the only usable case)",
        (_AUTHORIZED, _PASSED, _STILL, None),
        {"state": "current", "staleness": None, "reasons": [], "usable_at_freeze": True},
    ),
    (
        "engine_moved_only",
        "authorized and passed; a fingerprinted file that is not a probe source changed",
        (_AUTHORIZED, _PASSED, {**_STILL, "engine": True}, None),
        {
            "state": "stale",
            "staleness": "engine_only",
            "reasons": ["engine_moved"],
            "usable_at_freeze": False,
        },
    ),
    (
        "generator_source_moved",
        "authorized and passed; the generator changed",
        (_AUTHORIZED, _PASSED, {**_STILL, "engine": True, "probe_sources": _SUITE}, None),
        {
            "state": "stale",
            "staleness": "item_sources",
            "reasons": ["item_sources_moved", "engine_moved"],
            "usable_at_freeze": False,
        },
    ),
    (
        "reference_items_moved",
        "authorized and passed; a dev family is not the one counted against",
        (
            _AUTHORIZED,
            _PASSED,
            {"engine": True, "probe_sources": _SUITE, "reference_items": ["dev/T1_ncm_rgi"]},
            None,
        ),
        {
            "state": "stale",
            "staleness": "reference_items",
            "reasons": ["reference_items_moved", "item_sources_moved", "engine_moved"],
            "usable_at_freeze": False,
        },
    ),
    (
        "authorization_withdrawn",
        "authorized, current and passed; the entry was withdrawn afterwards",
        (_AUTHORIZED, _PASSED, _STILL, "D901"),
        {
            "state": "revoked",
            "staleness": None,
            "reasons": ["authorization_withdrawn"],
            "usable_at_freeze": False,
        },
    ),
    (
        "adopted_on_the_same_engine",
        "adopted from before D058, engine unmoved, never reproduced",
        (_ADOPTED, _PASSED, _STILL, None),
        {
            "state": "current",
            "staleness": None,
            "reasons": ["adopted_not_measured", "not_reproduced"],
            "usable_at_freeze": False,
        },
    ),
    (
        "gate_failed",
        "authorized and current; the probe counted one repeat",
        (_AUTHORIZED, {**_PASSED, "passed": False, "decision_tuple_overlap": 1}, _STILL, None),
        {
            "state": "current",
            "staleness": None,
            "reasons": ["gate_not_passed"],
            "usable_at_freeze": False,
        },
    ),
    (
        "record_without_a_binding",
        "authorized and passed; the record does not say what was measured",
        (_AUTHORIZED, _PASSED, None, None),
        {
            "state": "stale",
            "staleness": "unknown",
            "reasons": ["binding_unreadable"],
            "usable_at_freeze": False,
        },
    ),
]


def freshness_controls() -> list[dict[str, Any]]:
    out = []
    for ident, what, args, expected in FRESHNESS_CASES:
        got = lp.freshness(*args)
        observed = {key: got[key] for key in expected}
        out.append(
            control(
                f"freshness/{ident}", what, json.dumps(expected), observed, observed == expected
            )
        )
    return out


def build() -> dict[str, Any]:
    audit = guards.audit(ROOT)
    if not audit["passed"]:
        # Nothing is called on a tree whose guards the audit does not vouch for.
        raise SystemExit("the static audit fails on this tree: " + "; ".join(audit["problems"]))
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        controls = [
            *runtime_controls(tmp, audit["guarded_generators"]),
            *static_controls(),
            *tree_controls(tmp),
            *authorization_controls(),
            *freshness_controls(),
        ]
    return {
        "schema_version": "1.0.0",
        "decision": "DECISIONS.md D095",
        "what": (
            "negative controls of the guards on test_frozen: refusals by the generators, "
            "defects planted in text, authorization lines that grant nothing, and what makes "
            "evidence usable. Not a measurement of test_frozen and not evidence for Guard G-b"
        ),
        "test_frozen_built": False,
        "says_about_test_frozen": "nothing",
        "accesses_issued_from_the_tree": 0,
        "static_audit": {
            key: audit[key] for key in ("method", "guarded_generators", "exempt", "passed")
        },
        "access_sites": {rel: site["why"] for rel, site in audit["access_sites"].items()},
        "controls": controls,
        "n_controls": len(controls),
        "n_held": sum(c["held"] for c in controls),
        "all_held": all(c["held"] for c in controls),
        "not_covered": [
            "code that patches contabench.frozen or the suite at run time; the guard is "
            "against an access nobody decided on, not against a caller who removes it",
            "the engine functions the generators call, which take facts and no split",
            "the T1-Real rulings of eval-t1-real --split test_frozen, which are read from a "
            "file and have their own interlock",
            "_sample_t1_value, _company_name and _render_prompt, which take the split's name "
            "and build no item",
            "an access for freeze_generation or confirmatory_run issued from this tree: it "
            "builds as often as it is used, and no ledger records it (issue 22, open)",
            "the authorized probe itself: no run of it exists, and nothing here stands in for one",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = build()
    text = render(report)
    if args.write:
        OUT.write_text(text, encoding="utf-8")
    stale = not OUT.exists() or OUT.read_text(encoding="utf-8") != text
    failed = [c["id"] for c in report["controls"] if not c["held"]]
    print(
        json.dumps(
            {
                "test_frozen_built": False,
                "n_controls": report["n_controls"],
                "controls_not_held": failed,
                "manifest_differs": stale,
            },
            indent=2,
        )
    )
    return 1 if failed or stale else 0


if __name__ == "__main__":
    sys.exit(main())
