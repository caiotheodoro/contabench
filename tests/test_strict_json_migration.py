"""The strict-parsing migration rehearsal and the signature gate (DECISIONS.md D113).

No model call, no `test_frozen` item. The rehearsal itself takes minutes and is not rerun here:
these tests hold the committed manifest to the files it depends on, the source variants to the
packet's policies, and the signature gate to its negative controls.
"""

from __future__ import annotations

import json
import shutil
import sys
import types
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import strict_json_decision_packages as pk  # noqa: E402
import strict_json_migration as mg  # noqa: E402

_MANIFEST_PATH = ROOT / mg.MANIFEST_REL
MANIFEST = (
    json.loads(_MANIFEST_PATH.read_text(encoding="utf-8")) if _MANIFEST_PATH.exists() else None
)
needs_rehearsal = pytest.mark.skipif(
    MANIFEST is None,
    reason="no completed rehearsal is committed (DECISIONS.md D113); make strict-json-rehearsal",
)
PACKET = json.loads((ROOT / mg.PACKET_REL).read_text(encoding="utf-8"))
DECISIONS = (ROOT / mg.DECISIONS_REL).read_text(encoding="utf-8")


def _module_with(axis: str, policy: str) -> types.ModuleType:
    """The parser's module with `policy` written into its region, executed in memory."""
    rel, variants = mg.REGIONS[axis]
    source = (ROOT / rel).read_text(encoding="utf-8")
    assert source.count(variants[mg.TREE_POLICY[axis]]) == 1
    module = types.ModuleType(f"edited_{axis}_{policy}")
    module.__file__ = str(ROOT / rel)
    edited = source.replace(variants[mg.TREE_POLICY[axis]], variants[policy])
    exec(compile(edited, str(ROOT / rel), "exec"), module.__dict__)  # noqa: S102
    return module


def test_the_tree_implements_the_policies_the_packet_calls_the_trees() -> None:
    status = mg.tree_status(ROOT)
    for axis in mg.AXES:
        assert status[axis] == {
            "by_source": mg.TREE_POLICY[axis],
            "by_behaviour_on_the_packet_probes": [mg.TREE_POLICY[axis]],
            "agree": True,
        }
    assert mg.TREE_POLICY == {"amount_type": pk.AMOUNT_TREE, "t1_real_envelope": pk.T1_TREE}
    assert list(mg.AMOUNT_VARIANTS) == list(pk.AMOUNT_POLICIES)
    assert list(mg.ENVELOPE_VARIANTS) == list(pk.T1_POLICIES)


@pytest.mark.parametrize("policy", list(mg.ENVELOPE_VARIANTS))
def test_each_envelope_variant_reads_as_the_packets_policy(policy: str) -> None:
    """Source text against refusal-on-top, on the probes and on every committed answer."""
    module = _module_with("t1_real_envelope", policy)
    texts = [text for text, _ in pk.T1_PROBES]
    for path in sorted((ROOT / mg.T1_DIR_REL).glob("*.jsonl")):
        texts += [row["raw_text"] for row in mg._jsonl(path)]
    for text in texts:
        assert module.parse_ncm(text) == pk.read_ncm(text, policy), text


@pytest.mark.parametrize("policy", list(mg.AMOUNT_VARIANTS))
def test_each_amount_variant_reads_as_the_packets_policy(policy: str) -> None:
    module = _module_with("amount_type", policy)
    for written, _ in pk.AMOUNT_PROBES:
        for abstain in ("false", "true"):
            text = f'{{"primary_tax_brl": {written}, "abstain": {abstain}}}'
            got = module.parse_strict_json_prediction(text, "probe", "arm0_parametric", "scripted")
            want = pk.read_amount(text, policy)
            assert (got.parsed_ok, got.abstained, got.predicted_tax_brl) == (
                want.parsed_ok,
                want.abstained,
                want.predicted_tax_brl,
            ), text


def test_set_policy_round_trips_a_copy_and_a_foreign_region_is_refused(tmp_path: Path) -> None:
    for rel in (mg.AMOUNT_FILE, mg.ENVELOPE_FILE):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    for axis in mg.AXES:
        rel, variants = mg.REGIONS[axis]
        first = (tmp_path / rel).read_bytes()
        for policy in variants:
            mg.set_policy(tmp_path, axis, policy)
            assert mg.source_policy(tmp_path, axis) == policy
        assert mg.set_policy(tmp_path, axis, mg.TREE_POLICY[axis])
        assert (tmp_path / rel).read_bytes() == first
        (tmp_path / rel).write_text("nothing of the parser\n", encoding="utf-8")
        assert mg.source_policy(tmp_path, axis) is None
        with pytest.raises(SystemExit):
            mg.set_policy(tmp_path, axis, mg.TREE_POLICY[axis])


def test_the_tree_needs_no_migration_and_a_parser_change_is_refused_without_a_signature() -> None:
    assert all(run["n_rows_moved"] == 0 for run in mg.migrate_rows(ROOT, write=False).values())
    assert mg.readme_table(ROOT, write=False)["n_rows_changed"] == 0
    choice = {"amount_type": "string_only", "t1_real_envelope": "one_object_bare_or_fenced"}
    with pytest.raises(SystemExit, match="refused"):
        mg._authorize(choice, scratch=False, decision=None)
    with pytest.raises(SystemExit, match="refused"):
        mg._authorize(choice, scratch=False, decision="D113")
    with pytest.raises(SystemExit, match="copy without .git"):
        mg._authorize(choice, scratch=True, decision=None)


# ---- the committed rehearsal ------------------------------------------------------------------


@needs_rehearsal
def test_the_rehearsal_is_of_this_tree_and_the_document_block_is_its_rendering() -> None:
    assert mg.stale_bindings(ROOT) == [], "run make strict-json-rehearsal (minutes)"
    doc = (ROOT / mg.DOC_REL).read_text(encoding="utf-8")
    assert mg.doc_with_block(doc, mg.render_block(MANIFEST)) == doc
    assert [s["scenario"] for s in MANIFEST["scenarios"]] == [name for name, _ in mg.SCENARIOS]
    assert MANIFEST["tree_policies"] == mg.TREE_POLICY


@needs_rehearsal
def test_an_untouched_copy_is_clean_and_every_scenario_held() -> None:
    base = MANIFEST["untouched_copy"]
    assert base["gates_failing"] == [] and base["focused_tests_failing"] == []
    assert base["steps_leave_every_byte"] and all(step["rc"] == 0 for step in base["steps"])
    for scenario in MANIFEST["scenarios"]:
        assert mg._scenario_held(scenario), scenario["scenario"]
        assert scenario["edited_source_is_lint_clean"]
        assert scenario["reversal"]["files_not_restored"] == []


@needs_rehearsal
def test_what_moved_in_a_copy_is_what_the_packet_said_would_move() -> None:
    """The packet counted rows and summary values with a refusal on top; the copies moved them."""
    per_policy = PACKET["t1_real_envelope"]["totals"]["per_policy"]
    for scenario in MANIFEST["scenarios"]:
        policy = scenario["policies"].get("t1_real_envelope", mg.TREE_POLICY["t1_real_envelope"])
        moved = {m["path"]: m for m in scenario["files_moved"]}
        rows = [m for p, m in moved.items() if p.startswith("results/") and m["kind"] == "rows"]
        summaries = [m for p, m in moved.items() if p.endswith("_summary.json")]
        assert (
            sum(m["n_rows_changed"] for m in rows)
            == (per_policy[policy]["n_rows_whose_stored_reading_moves"])
        )
        assert (
            sum(m["n_values_changed"] for m in summaries)
            == (per_policy[policy]["n_summary_values_changed"])
        )
        assert len(summaries) == per_policy[policy]["n_runs_with_a_changed_summary"]
        assert (mg.README_REL in moved) == bool(summaries)
        # The source file of each policy written, and nothing else under src.
        sources = {p for p in moved if p.startswith("src/")}
        assert sources == {mg.REGIONS[axis][0] for axis in scenario["policies"]}
        # Every scenario moves the engine fingerprint and what carries it.
        assert {"data/manifests/gold_hashes.json", "data/manifests/replay_receipt.json"} <= set(
            moved
        )
        # No gold moved: outside results/, a manifest moved in its digests only.
        for path, m in moved.items():
            if m["kind"] == "json" and not path.startswith("results/"):
                assert path.startswith(("data/manifests/", "paper/generated/")), path
        assert not any(p.startswith(("data/withdrawn/", "data/statutes/")) for p in moved)


@needs_rehearsal
def test_the_signature_gate_fails_in_a_copy_whose_parser_changed_unsigned() -> None:
    for scenario in MANIFEST["scenarios"]:
        for key in (
            "gates_failing_after_the_source_edit_alone",
            "gates_failing_after_the_migration",
        ):
            assert "strict-json-signoff-check" in scenario[key]
        assert "replay" not in scenario["gates_failing_after_the_migration"]
        assert "gold-check" not in scenario["gates_failing_after_the_migration"]


# ---- the signature gate -----------------------------------------------------------------------

CHOICE = {"amount_type": "string_only", "t1_real_envelope": "one_object_bare_or_fenced"}
LINE = mg.signing_line(CHOICE, "D900")
ENTRY = "## 2027-01-05 — D900: A Signature\n\n- **Decision:** signed.\n\n"


def _status(choice: dict[str, str]) -> dict[str, Any]:
    return {
        axis: {
            "by_source": choice[axis],
            "by_behaviour_on_the_packet_probes": [choice[axis]],
            "agree": True,
        }
        for axis in mg.AXES
    }


def _signed() -> dict[str, Any]:
    record = mg.unsigned_record()
    record.update(
        status="signed",
        choices=dict(CHOICE),
        consequences=mg.consequences(CHOICE, PACKET),
        bound_to={"packet_sha256": "p", "rehearsal_sha256": "r"},
        decision="D900",
        signed_on="2027-01-05",
    )
    return record


def _check(record: Any, decisions: str, status: dict[str, Any] | None = None) -> list[str]:
    return mg.check_record(
        record,
        status=status or _status(CHOICE),
        packet=PACKET,
        packet_sha256="p",
        rehearsal=MANIFEST,
        rehearsal_sha256="r",
        decisions_text=decisions,
    )


def test_the_committed_record_is_unsigned_and_holds() -> None:
    record = json.loads((ROOT / mg.RECORD_REL).read_text(encoding="utf-8"))
    assert record == mg.unsigned_record()
    assert mg.check_tree(ROOT) == ("unsigned", [])
    assert mg.read_signatures(DECISIONS)["in_force"] == {}


@needs_rehearsal
def test_a_consistent_signature_holds_and_each_defect_fails() -> None:
    good = DECISIONS + "\n" + ENTRY + LINE + "\n"
    assert _check(_signed(), good) == []
    # The parser is not the one signed; the parser moved and nobody signed.
    assert _check(_signed(), good, _status(mg.TREE_POLICY))
    assert _check(mg.unsigned_record(), DECISIONS, _status(CHOICE))
    assert _check(mg.unsigned_record(), DECISIONS, _status(mg.TREE_POLICY)) == []
    # A signing line with no record.
    assert _check(mg.unsigned_record(), good, _status(mg.TREE_POLICY))
    # Source and behaviour disagree.
    split = _status(CHOICE)
    split["amount_type"]["by_behaviour_on_the_packet_probes"] = ["number_any"]
    split["amount_type"]["agree"] = False
    assert _check(_signed(), good, split)
    # Lines that sign nothing.
    for bad in (
        DECISIONS + "\n" + ENTRY,
        DECISIONS + "\n" + ENTRY + f"The line would be `{LINE}`.\n",
        DECISIONS + "\n" + ENTRY + f"> {LINE}\n",
        DECISIONS + "\n" + ENTRY + f"    {LINE}\n",
        DECISIONS + "\n" + ENTRY + f"- {LINE}\n",
        DECISIONS + "\n" + ENTRY + f"```\n{LINE}\n```\n",
        DECISIONS + "\n" + ENTRY + f"{LINE} and more\n",
        DECISIONS + "\n" + LINE + "\n" + ENTRY,  # in the entry before
        DECISIONS + "\n" + ENTRY + LINE.replace("string_only", "number_plain") + "\n",
        good + f"\n{mg.WITHDRAW_MARKER}: D900\n",
    ):
        assert _check(_signed(), bad), bad[-200:]
    # A withdrawal that is quoted withdraws nothing.
    assert _check(_signed(), good + f"\nSee `{mg.WITHDRAW_MARKER}: D900`.\n") == []
    # Record fields.
    for key, value in (
        ("signed_on", "2027-01-06"),
        ("decision", "D901"),
        ("consequences", {**mg.consequences(CHOICE, PACKET), "t1_real_summary_values_changed": 0}),
        ("bound_to", {"packet_sha256": "other", "rehearsal_sha256": "r"}),
        ("bound_to", {"packet_sha256": "p", "rehearsal_sha256": "other"}),
        ("status", "approved"),
    ):
        assert _check({**_signed(), key: value}, good), key
    extra = {**_signed(), "note": "x"}
    assert _check(extra, good)


@needs_rehearsal
def test_a_pair_no_scenario_walked_cannot_be_signed_and_keeping_the_tree_can() -> None:
    unwalked = {"amount_type": "number_plain", "t1_real_envelope": "one_bare_object"}
    record = _signed()
    record.update(choices=unwalked, consequences=mg.consequences(unwalked, PACKET))
    decisions = DECISIONS + "\n" + ENTRY + mg.signing_line(unwalked, "D900") + "\n"
    assert any("no scenario" in p for p in _check(record, decisions, _status(unwalked)))
    kept = dict(mg.TREE_POLICY)
    record.update(choices=kept, consequences=mg.consequences(kept, PACKET))
    decisions = DECISIONS + "\n" + ENTRY + mg.signing_line(kept, "D900") + "\n"
    assert _check(record, decisions, _status(kept)) == []
    assert all(v == 0 for v in record["consequences"].values())


def test_the_template_is_a_record_the_gate_would_take_once_the_entry_exists() -> None:
    record = mg.template(CHOICE, ROOT)
    assert tuple(record) == mg.RECORD_KEYS and record["status"] == "signed"
    assert record["consequences"] == mg.consequences(CHOICE, PACKET)
    with pytest.raises(SystemExit):
        mg.template({**CHOICE, "amount_type": "anything"}, ROOT)


def test_without_a_rehearsal_a_pair_that_moves_a_parser_cannot_be_signed() -> None:
    decisions = DECISIONS + "\n" + ENTRY + LINE + "\n"
    problems = mg.check_record(
        _signed(),
        status=_status(CHOICE),
        packet=PACKET,
        packet_sha256="p",
        rehearsal=None,
        rehearsal_sha256="r",
        decisions_text=decisions,
    )
    assert any("no rehearsal manifest" in p for p in problems)
