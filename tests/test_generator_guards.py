"""Guards on `test_frozen` beyond `generate_full_split` (DECISIONS.md D095).

No test here builds an item of `test_frozen`. Every call that names the split is a refusal, and
the generators are called for it only with a random generator that raises on its first draw.
"""

from __future__ import annotations

import importlib.util
import json
import random
import sys
from pathlib import Path

import pytest

import contabench.generators.suite as suite
from contabench import frozen
from contabench.audit import frozen_guards as guards
from contabench.audit import leak_protocol as lp

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "data/manifests/frozen_guard_controls.json").read_text("utf-8"))
ENTRY = "## 2026-12-09 — D900: An Entry Written for a Test\n\n- **Decision:** none.\n"
SPLIT = frozen.FROZEN_SPLIT


def _script():  # noqa: ANN202
    name = "frozen_guard_controls"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


class _NoDraw(random.Random):
    def random(self) -> float:
        raise AssertionError("a draw was made")

    def getrandbits(self, k: int) -> int:
        raise AssertionError("a draw was made")


def _access(tmp_path: Path, purpose: str) -> frozen.FrozenAccess:
    path = tmp_path / purpose / "DECISIONS.md"
    path.parent.mkdir(parents=True)
    path.write_text(ENTRY + f"- `{frozen.MARKER}: D900 {purpose}`\n", encoding="utf-8")
    return frozen.authorize(purpose, "D900", path)


FAMILY_GENERATORS = [
    name
    for name in guards.EXPECTED_GUARDED
    if name not in ("generate_full_split", "_t7_trajectory")
]


# ---------------------------------------------------------------------------
# 1. The family generators refuse the split by themselves
# ---------------------------------------------------------------------------


def test_the_audit_passes_on_this_tree_and_names_every_generator() -> None:
    report = guards.audit(ROOT)
    assert report["passed"], report["problems"]
    assert report["test_frozen_built"] is False
    assert report["guarded_generators"] == sorted(guards.EXPECTED_GUARDED)
    assert len(FAMILY_GENERATORS) == 8  # T1 to T7 and the anchor scaffold
    assert {n for n in FAMILY_GENERATORS if n.startswith("generate_t")} == {
        n for n in dir(suite) if n.startswith("generate_t")
    }


@pytest.mark.parametrize("name", FAMILY_GENERATORS)
def test_a_family_generator_refuses_the_split_before_a_draw(name: str, tmp_path: Path) -> None:
    fn = getattr(suite, name)
    with pytest.raises(frozen.FrozenSplitAccessError, match="without an authorized access"):
        fn(_NoDraw(), SPLIT, 1)
    with pytest.raises(frozen.FrozenSplitAccessError, match="without an authorized access"):
        fn(_NoDraw(), SPLIT, 1, frozen_access="leak_probe")
    # An access for the probe, used outside the probe, would leave no record.
    probe = _access(tmp_path, "leak_probe")
    with pytest.raises(frozen.FrozenSplitAccessError, match="only inside the probe"):
        fn(_NoDraw(), SPLIT, 1, frozen_access=probe)
    # An access issued from a file that is not this tree's DECISIONS.md.
    for purpose in ("freeze_generation", "confirmatory_run"):
        with pytest.raises(frozen.FrozenSplitAccessError, match="not issued from"):
            fn(_NoDraw(), SPLIT, 1, frozen_access=_access(tmp_path, purpose))
    with (
        frozen.probe_session(probe),
        pytest.raises(frozen.FrozenSplitAccessError, match="not issued from"),
    ):
        fn(_NoDraw(), SPLIT, 1, frozen_access=probe)


def test_the_guard_leaves_the_public_splits_alone() -> None:
    for name in FAMILY_GENERATORS:
        fn = getattr(suite, name)
        a = fn(random.Random(3), "dev", 2)
        b = fn(random.Random(3), "dev", 2, frozen_access=None)
        assert [x.model_dump_json() for x in a] == [x.model_dump_json() for x in b]
        assert a


def test_an_access_records_where_it_was_issued_and_opens_one_session(tmp_path: Path) -> None:
    access = _access(tmp_path, "leak_probe")
    assert access.issued_from == str((tmp_path / "leak_probe" / "DECISIONS.md").resolve())
    assert access.issued_from != str(frozen.DECISIONS_PATH.resolve())
    with pytest.raises(frozen.FrozenSplitAccessError, match="only inside the probe"):
        frozen.require(SPLIT, access)
    with frozen.probe_session(access):
        frozen.require(SPLIT, access)  # the rehearsal's stand-in is reached this way
        with pytest.raises(frozen.FrozenSplitAccessError, match="already opened"):
            with frozen.probe_session(access):
                pass
    with pytest.raises(frozen.FrozenSplitAccessError, match="only inside the probe"):
        frozen.require(SPLIT, access)
    with pytest.raises(frozen.FrozenSplitAccessError, match="already opened"):
        with frozen.probe_session(access):
            pass
    with pytest.raises(frozen.FrozenSplitAccessError, match="issued for 'leak_probe'"):
        with frozen.probe_session(_access(tmp_path, "confirmatory_run")):
            pass
    # A session that ends in an error is closed all the same.
    other = _access(tmp_path / "b", "leak_probe")
    with pytest.raises(RuntimeError):
        with frozen.probe_session(other):
            raise RuntimeError
    with pytest.raises(frozen.FrozenSplitAccessError):
        frozen.require(SPLIT, other)


# ---------------------------------------------------------------------------
# 2. The static audit notices a guard that is gone
# ---------------------------------------------------------------------------


def test_every_planted_defect_is_named_by_the_audit() -> None:
    script = _script()
    source = (ROOT / guards.SUITE_REL).read_text(encoding="utf-8")
    assert guards.audit_suite_source(source)["problems"] == []
    for ident, _, names, plant in script.PLANTS:
        changed = plant(source)
        assert changed != source, ident
        found = guards.audit_suite_source(changed)["problems"]
        assert any(names in p for p in found), (ident, found)


def test_a_file_that_hands_over_an_access_must_be_listed(tmp_path: Path) -> None:
    (tmp_path / "src/contabench").mkdir(parents=True)
    (tmp_path / "scripts").mkdir()
    new = tmp_path / "src/contabench/elsewhere.py"
    for body in (
        "def f(g, a):\n    return g('dev', frozen_access=a)\n",
        "def f(frozen):\n    return frozen.authorize('leak_probe', 'D900')\n",
        "def f(m, a):\n    return m.probe_session(a)\n",
    ):
        new.write_text(body, encoding="utf-8")
        report = guards.audit_access_sites(tmp_path)
        assert [p for p in report["problems"] if "elsewhere.py" in p], body
    new.write_text("def f(g):\n    return g('dev', frozen_access=None)\n", encoding="utf-8")
    assert guards.audit_access_sites(tmp_path)["problems"] == []
    # Every listed site exists and does hand one over, so the list holds no dead entry.
    live = guards.audit_access_sites(ROOT)
    assert live["problems"] == []
    assert set(live["sites"]) == set(guards.ACCESS_SITES)


# ---------------------------------------------------------------------------
# 3. Authorization lines that grant nothing
# ---------------------------------------------------------------------------


def test_a_line_in_a_comment_or_indented_as_code_grants_nothing(tmp_path: Path) -> None:
    script = _script()
    for ident, _, text, grants in script.AUTHORIZATION_TEXTS:
        reading = frozen.read_decisions(text)
        assert (("D900", "leak_probe") in reading.standing) is grants, ident
        path = tmp_path / ident / "DECISIONS.md"
        path.parent.mkdir()
        path.write_text(text, encoding="utf-8")
        if grants:
            assert frozen.authorize("leak_probe", "D900", path).decision == "D900"
        else:
            with pytest.raises(frozen.FrozenSplitAccessError, match="not counted"):
                frozen.authorize("leak_probe", "D900", path)


def test_the_committed_decisions_hold_no_marker_line_the_new_reading_changes() -> None:
    reading = frozen.read_decisions((ROOT / "DECISIONS.md").read_text(encoding="utf-8"))
    assert reading.grants == ()
    assert reading.revocations == {}
    assert not [why for _, _, why in reading.ignored if "comment" in why or "indented" in why]


# ---------------------------------------------------------------------------
# 4. What makes evidence usable
# ---------------------------------------------------------------------------


def test_only_current_authorized_passed_evidence_is_usable() -> None:
    script = _script()
    usable = []
    for ident, _, args, expected in script.FRESHNESS_CASES:
        got = lp.freshness(*args)
        assert {key: got[key] for key in expected} == expected, ident
        assert got["usable_at_freeze"] is (got["reasons"] == [])
        assert (got["needs"] is None) is got["usable_at_freeze"]
        assert got["staleness"] in (None, *lp.STALENESS_CLASSES)
        assert set(got["reasons"]) <= set(lp.FRESHNESS_REASONS)
        if got["usable_at_freeze"]:
            usable.append(ident)
    assert usable == ["authorized_current_passed"]


def test_the_check_reports_why_the_committed_evidence_is_not_usable() -> None:
    report = lp.check()
    evidence = report["evidence"]
    assert report["test_frozen_built"] is False
    assert report["generator_guards"]["passed"] is True
    assert evidence["usable_at_freeze"] is False
    assert evidence["needs"]
    # The committed record is adopted and was never reproduced, whatever else has moved.
    assert {"adopted_not_measured", "not_reproduced"} <= set(evidence["not_usable_because"])
    moved = evidence["moved_since_measured"]
    assert ("engine_moved" in evidence["not_usable_because"]) is moved["engine"]
    assert ("item_sources_moved" in evidence["not_usable_because"]) is bool(moved["probe_sources"])
    if evidence["state"] == "stale":
        assert evidence["staleness"] in lp.STALENESS_CLASSES
    strict = lp.check(require_current=True)
    assert strict["passed"] is False


# ---------------------------------------------------------------------------
# 5. The committed controls are what this tree gives
# ---------------------------------------------------------------------------


def test_committed_controls_are_current_and_all_held() -> None:
    script = _script()
    report = script.build()
    assert script.render(report) == (ROOT / "data/manifests/frozen_guard_controls.json").read_text(
        encoding="utf-8"
    ), "run `make frozen-guard-controls` and commit"
    assert MANIFEST["all_held"] is True
    assert MANIFEST["n_held"] == MANIFEST["n_controls"] == len(MANIFEST["controls"])
    assert MANIFEST["test_frozen_built"] is False
    assert MANIFEST["says_about_test_frozen"] == "nothing"
    assert MANIFEST["accesses_issued_from_the_tree"] == 0
    ids = [c["id"] for c in MANIFEST["controls"]]
    assert len(ids) == len(set(ids))
    for name in guards.EXPECTED_GUARDED:
        assert f"refuses/{name}" in ids


def test_the_probe_is_refused_on_a_tree_with_an_unguarded_generator() -> None:
    by_id = {c["id"]: c for c in MANIFEST["controls"]}
    for ident in ("tree/unguarded_generator", "tree/unlisted_access_site"):
        observed = by_id[ident]["observed"]
        assert observed["probe"] == "refused before the split is built"
        assert observed["generator_asked_for_the_split"] is False
        assert observed["evidence_and_ledger_untouched"] is True
        assert observed["preflight"] and observed["check"]
