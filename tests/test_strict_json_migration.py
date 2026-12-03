"""The strict-parsing migration rehearsal and the signature gate (DECISIONS.md D113).

No model call, no `test_frozen` item. The rehearsal itself takes minutes and is not rerun here:
these tests hold the committed manifest to the files it depends on, the source variants to the
packet's policies, and the signature gate to its negative controls.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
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
    """Of the tree this file is in, which is a git working tree or a copy without `.git`.

    `scripts/named_defects.py`, `scripts/statute_mutants.py` and the rehearsal run this file in
    a copy, and a `git archive` export is one too. Until D120 the last statement below was
    made of a working tree only and failed in every copy, so the named-defect run stopped at
    its baseline. The rule itself is stated of both kinds of tree, whichever this one is, in
    the tests that follow.
    """
    assert all(run["n_rows_moved"] == 0 for run in mg.migrate_rows(ROOT, write=False).values())
    assert mg.readme_table(ROOT, write=False)["n_rows_changed"] == 0
    with pytest.raises(SystemExit, match="refused"):
        mg._authorize(CHOICE, scratch=False, decision=None)
    with pytest.raises(SystemExit, match="refused"):
        mg._authorize(CHOICE, scratch=False, decision="D113")
    if (ROOT / ".git").exists():
        assert not mg._is_scratch(ROOT)
        with pytest.raises(SystemExit, match="copy without .git"):
            mg._authorize(CHOICE, scratch=True, decision=None)
    else:
        # A copy: a scratch edit of a parser is what the rehearsal makes here.
        assert mg._is_scratch(ROOT)
        assert mg._authorize(CHOICE, scratch=True, decision=None) is None


# ---- a working tree and a copy, whichever this tree is (D120) ---------------------------------

# How a tree can carry `.git`: a directory (a clone), a file (a linked worktree, a submodule),
# or not at all (a copy, an export).
TREE_KINDS = ("git_directory", "git_file", "copy")


def _tree(tmp_path: Path, kind: str, decisions: str) -> Path:
    root = tmp_path / kind
    root.mkdir(parents=True)
    (root / mg.DECISIONS_REL).write_text(decisions, encoding="utf-8")
    if kind == "git_directory":
        (root / ".git").mkdir()
    elif kind == "git_file":
        (root / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    return root


def _outcome(authorize: Any, root: Path, scratch: bool, decision: str | None) -> str:
    try:
        authorize(CHOICE, scratch, decision, root)
    except SystemExit as stop:
        return "git_tree" if "copy without .git" in str(stop) else "refused"
    return "allowed"


def scratch_rule_problems(authorize: Any, tmp_path: Path) -> list[str]:
    """Where `authorize` departs from the rule, on trees built here; empty when it holds.

    The rule: `--scratch` is taken in a copy and refused in a git working tree; without it a
    parser changes only under an entry whose signing line is in force for exactly the policies
    asked, in a working tree and in a copy alike.
    """
    signed = DECISIONS + "\n" + ENTRY + LINE + "\n"
    other = DECISIONS + "\n" + ENTRY + LINE.replace("string_only", "number_plain") + "\n"
    problems = []
    for kind in TREE_KINDS:
        want_scratch = "allowed" if kind == "copy" else "git_tree"
        cases = (
            ("scratch", DECISIONS, True, None, want_scratch),
            ("scratch beside a signature", signed, True, "D900", want_scratch),
            ("no flag, no entry", DECISIONS, False, None, "refused"),
            ("an entry that signs nothing", DECISIONS, False, "D113", "refused"),
            ("an entry that signs other policies", other, False, "D900", "refused"),
            ("a signed entry, another named", signed, False, "D113", "refused"),
            ("a signed entry", signed, False, "D900", "allowed"),
        )
        for n, (name, decisions, scratch, decision, want) in enumerate(cases):
            root = _tree(tmp_path / f"{n}", kind, decisions)
            got = _outcome(authorize, root, scratch, decision)
            if got != want:
                problems.append(f"{kind}: {name}: {got}, not {want}")
    return problems


def test_scratch_is_for_a_copy_and_a_signature_is_needed_everywhere_else(tmp_path: Path) -> None:
    assert scratch_rule_problems(mg._authorize, tmp_path) == []
    for kind in TREE_KINDS:
        assert mg._is_scratch(_tree(tmp_path / "kinds", kind, "")) == (kind == "copy")


def _planted_rules() -> dict[str, Any]:
    """Rules that are not the rule; each must be reported by `scratch_rule_problems`."""

    def of_this_tree_only(choice: Any, scratch: bool, decision: str | None, root: Path) -> None:
        # The rule as it was before D120: about the tree the script is in, whatever is asked.
        mg._authorize(choice, scratch, decision)

    def scratch_anywhere(choice: Any, scratch: bool, decision: str | None, root: Path) -> None:
        if not scratch:
            mg._authorize(choice, scratch, decision, root)

    def scratch_nowhere(choice: Any, scratch: bool, decision: str | None, root: Path) -> None:
        if scratch:
            raise SystemExit("--scratch is for a copy without .git; this is a git working tree")
        mg._authorize(choice, scratch, decision, root)

    def git_directory_only(choice: Any, scratch: bool, decision: str | None, root: Path) -> None:
        if not (scratch and not (root / ".git").is_dir()):
            mg._authorize(choice, scratch, decision, root)

    def any_decision_named(choice: Any, scratch: bool, decision: str | None, root: Path) -> None:
        if scratch or decision is None:
            mg._authorize(choice, scratch, decision, root)

    def copy_needs_nothing(choice: Any, scratch: bool, decision: str | None, root: Path) -> None:
        if (root / ".git").exists():
            mg._authorize(choice, scratch, decision, root)

    def refuses_all(choice: Any, scratch: bool, decision: str | None, root: Path) -> None:
        raise SystemExit("refused")

    return {
        f.__name__: f
        for f in (
            of_this_tree_only,
            scratch_anywhere,
            scratch_nowhere,
            git_directory_only,
            any_decision_named,
            copy_needs_nothing,
            refuses_all,
        )
    }


@pytest.mark.parametrize("name", list(_planted_rules()))
def test_each_rule_that_is_not_the_scratch_rule_is_reported(name: str, tmp_path: Path) -> None:
    """Negative controls. The first is the defect D120 repairs, and it is reported in a working
    tree (it refuses the copy built here) and in a copy (it lets a working tree through)."""
    problems = scratch_rule_problems(_planted_rules()[name], tmp_path)
    assert problems, name
    if name == "of_this_tree_only":
        # It reads this tree's `.git` for every tree: wrong about the kind this tree is not.
        about_scratch = [p for p in problems if ": scratch" in p]
        wrong = "copy" if (ROOT / ".git").exists() else "git_"
        assert about_scratch and all(p.startswith(wrong) for p in about_scratch), problems


def _script_tree(tmp_path: Path, with_git: bool) -> Path:
    """What `set-policy` needs, copied: the scripts, the package, the decisions file."""
    root = tmp_path / ("work" if with_git else "copy")
    for top in ("scripts", "src/contabench"):
        shutil.copytree(ROOT / top, root / top, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(ROOT / mg.DECISIONS_REL, root / mg.DECISIONS_REL)
    if with_git:
        (root / ".git").mkdir()
    return root


def _set_policy(root: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(root / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run(
        [sys.executable, "scripts/strict_json_migration.py", "set-policy", *flags],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("with_git", [True, False])
def test_the_command_writes_a_parser_only_in_a_copy_without_git(
    with_git: bool, tmp_path: Path
) -> None:
    """The command itself, run in a tree of each kind built here: bytes written or not."""
    root = _script_tree(tmp_path, with_git)
    files = (mg.AMOUNT_FILE, mg.ENVELOPE_FILE)
    first = {rel: (root / rel).read_bytes() for rel in files}
    flags = [f"--{axis.replace('_', '-')}={CHOICE[axis]}" for axis in mg.AXES]

    def unchanged() -> bool:
        return all((root / rel).read_bytes() == first[rel] for rel in files)

    for refused in (flags, [*flags, "--decision", "D113"]):
        done = _set_policy(root, *refused)
        assert done.returncode != 0 and "refused" in done.stderr, done.stderr
        assert unchanged()
    done = _set_policy(root, "--scratch", *flags)
    if with_git:
        assert done.returncode != 0 and "copy without .git" in done.stderr, done.stderr
        assert unchanged()
        return
    assert done.returncode == 0, done.stderr
    assert not unchanged()
    assert {axis: mg.source_policy(root, axis) for axis in mg.AXES} == CHOICE
    back = [f"--{axis.replace('_', '-')}={mg.TREE_POLICY[axis]}" for axis in mg.AXES]
    assert _set_policy(root, "--scratch", *back).returncode == 0
    assert unchanged()
    # The same copy once it is a working tree: the flag is refused again.
    (root / ".git").mkdir()
    assert _set_policy(root, "--scratch", *flags).returncode != 0
    assert unchanged()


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
