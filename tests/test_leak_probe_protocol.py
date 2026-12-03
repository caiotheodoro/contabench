"""Access to `test_frozen` and the Guard G-b evidence protocol (DECISIONS.md D058).

No test here builds an item of `test_frozen`. The authorized probe is exercised on a copy of
the manifests with the generator replaced, so the code path runs and the split does not exist.
"""

from __future__ import annotations

import ast
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from history import missing_history
from typer.testing import CliRunner

from contabench import frozen
from contabench.audit import leak_protocol as lp
from contabench.cli import app
from contabench.generators.suite import generate_full_split
from contabench.harness import summaries

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
LOG = json.loads((ROOT / lp.ACCESS_LOG_REL).read_text(encoding="utf-8"))
ENTRY = "## 2026-12-09 — D900: An Entry Written for a Test\n\n- **Decision:** none.\n"


def _decisions(tmp_path: Path, *lines: str) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "DECISIONS.md"
    path.write_text(ENTRY + "".join(f"- {line}\n" for line in lines), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# 1. The generator refuses the split
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("seed", [None, 999, 5])
def test_generator_refuses_test_frozen_at_any_seed_before_drawing(
    seed: int | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    import contabench.generators.suite as suite

    def no_draw(*args: object, **kwargs: object) -> None:
        raise AssertionError("an item was about to be drawn")

    monkeypatch.setattr(suite, "generate_t1_ncm", no_draw)
    with pytest.raises(frozen.FrozenSplitAccessError):
        generate_full_split("test_frozen", seed=seed, n_per_family=1)
    with pytest.raises(frozen.FrozenSplitAccessError):
        generate_full_split("test_frozen", n_per_family=1, frozen_access="leak_probe")  # type: ignore[arg-type]


def test_an_access_cannot_be_constructed_only_issued() -> None:
    with pytest.raises(frozen.FrozenSplitAccessError):
        frozen.FrozenAccess(purpose="leak_probe", decision="D058")
    with pytest.raises(frozen.FrozenSplitAccessError):
        frozen.FrozenAccess(purpose="leak_probe", decision="D058", _token=object())
    frozen.require("dev", None)
    frozen.require("val_cal", None)


def test_other_splits_are_unchanged_by_the_guard() -> None:
    a, _ = generate_full_split("dev", n_per_family=5)
    b, _ = generate_full_split("dev", n_per_family=5, frozen_access=None)
    assert [it.model_dump_json() for it in a] == [it.model_dump_json() for it in b]


# ---------------------------------------------------------------------------
# 2. Only a decision entry authorizes, and only for the purpose it names
# ---------------------------------------------------------------------------


def test_authorization_needs_the_line_inside_the_entry_it_names(tmp_path: Path) -> None:
    line = f"{frozen.MARKER}: D900 leak_probe"
    granted = frozen.authorize("leak_probe", "D900", _decisions(tmp_path, f"**Access:** `{line}`"))
    assert (granted.purpose, granted.decision) == ("leak_probe", "D900")

    refused = [
        ("leak_probe", None, [line]),  # no entry named
        ("leak_probe", "D901", [line]),  # no such entry
        ("leak_probe", "d900", [line]),  # not an id
        ("leak_probe", "D900", []),  # entry without the line
        ("leak_probe", "D900", [f"{frozen.MARKER}: D901 leak_probe"]),  # line names another
        ("leak_probe", "D900", [f"{frozen.MARKER}: <id> leak_probe"]),  # a description
        ("leak_probe", "D900", [f"{frozen.MARKER}: D900 leak_probe_and_more"]),
        ("confirmatory_run", "D900", [line]),  # another purpose
        ("freeze_generation", "D900", [line]),
        ("anything", "D900", [line]),
    ]
    for purpose, decision, lines in refused:
        with pytest.raises(frozen.FrozenSplitAccessError):
            frozen.authorize(purpose, decision, _decisions(tmp_path, *lines))


def test_no_committed_entry_authorizes_an_access_the_log_does_not_record() -> None:
    """D058 describes the line and grants nothing. A grant shows up here and in the log."""
    granted = frozen.authorizations(DECISIONS)
    recorded = {
        (rec["authorized_by"], rec["purpose"]) for rec in LOG["accesses"] if rec["authorized_by"]
    }
    assert {g for g in granted if g[1] == "leak_probe"} >= recorded
    assert ("D058", "leak_probe") not in granted
    for purpose in frozen.PURPOSES:
        with pytest.raises(frozen.FrozenSplitAccessError):
            frozen.authorize(purpose, "D058")
        with pytest.raises(frozen.FrozenSplitAccessError):
            frozen.authorize(purpose, "D057")


# ---------------------------------------------------------------------------
# 3. Commands refuse, and leave no file behind
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        ["generate", "--split", "test_frozen"],
        ["generate", "--split", "test_frozen", "--seed", "5"],
        ["generate", "--split", "test_frozen", "--frozen-access-decision", "D058"],
        ["leak-probe"],
        ["leak-probe", "--frozen-access-decision", "D057"],
        ["eval-llm", "--model-id", "m", "--split", "test_frozen", "--confirm-single-use-test-999"],
        [
            "eval-llm",
            "--model-id",
            "m",
            "--split",
            "test_frozen",
            "--confirm-single-use-test-999",
            "--frozen-access-decision",
            "D058",
        ],
    ],
)
def test_commands_refuse_test_frozen_and_write_nothing(
    args: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import contabench.generators.suite as suite

    def no_draw(*a: object, **k: object) -> None:
        raise AssertionError("an item was about to be drawn")

    monkeypatch.setattr(suite, "generate_t1_ncm", no_draw)
    out = tmp_path / "out"
    extra = ["--out", str(out)] if args[0] == "generate" else []
    extra = ["--out-dir", str(out)] if args[0] == "eval-llm" else extra
    before = {p: (ROOT / p).read_bytes() for p in (lp.EVIDENCE_REL, lp.ACCESS_LOG_REL)}
    result = CliRunner().invoke(app, [*args, *extra])
    assert result.exit_code == 2, result.output
    assert "test_frozen" in result.output
    assert not out.exists()
    assert before == {p: (ROOT / p).read_bytes() for p in before}


def test_a_run_summary_on_test_frozen_needs_a_confirmatory_access(tmp_path: Path) -> None:
    with pytest.raises(frozen.FrozenSplitAccessError):
        summaries.llm_run_summary(
            arm="arm0_parametric",
            model_id="m",
            split="test_frozen",
            seed=0,
            prompt_variant=0,
            limit_per_family=0,
            max_tokens=10,
            cache_path=tmp_path / "x.jsonl",
            completion_fn=lambda prompt: "{}",
        )
    assert not list(tmp_path.iterdir())


# ---------------------------------------------------------------------------
# 4. `make validate` has no step that builds the split
# ---------------------------------------------------------------------------


def _validate_steps() -> list[str]:
    lines = (ROOT / "Makefile").read_text(encoding="utf-8").splitlines()
    start = lines.index("validate: ## Exit condition.")
    steps = []
    for line in lines[start + 1 :]:
        if not line.startswith("\t$(MAKE) "):
            break
        steps.append(line.removeprefix("\t$(MAKE) "))
    return steps


def test_validate_runs_the_check_and_not_the_probe() -> None:
    steps = _validate_steps()
    assert "leak-probe-check" in steps
    assert "leak-probe" not in steps
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "--test-seed" not in makefile
    recipe = makefile[makefile.index("\nleak-probe: ##") :].split("\n\n")[0]
    assert "$(DECISION)" in recipe and "exit 2" in recipe
    assert "> data/manifests/leak_probe.json" not in makefile


_GENERATORS = ("generate_full_split", "generate_t", "balanced_t7_sample", "run_item_subset")
# Calls that name the split on purpose, each one a refusal or an amount grid, none an item:
# file -> the functions that may be handed the literal.
_ALLOWED_LITERAL_CALLS = {
    "tests/test_leak_probe_protocol.py": {"generate_full_split"},
    "tests/test_item_subsets.py": {"run_item_subset"},
    "tests/test_t7_nulls_and_sampler.py": {"balanced_t7_sample"},
}


# The one script that hands an access to a generator: the negative controls of D095, where
# every access is issued from a scripted file and every call is a refusal
# (`tests/test_generator_guards.py` holds its manifest to that).
_REFUSAL_CONTROLS = "scripts/frozen_guard_controls.py"


def _called_name(node: ast.Call) -> str:
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")


def test_no_code_names_test_frozen_in_a_generator_call_or_builds_an_access() -> None:
    """Static, so it sees a literal only. A split passed in a variable is caught by the guard."""
    found: list[str] = []
    files = [
        p
        for top in ("src", "scripts", "tests")
        for p in sorted((ROOT / top).rglob("*.py"))
        if ".venv" not in p.parts
    ]
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = _called_name(node)
            values = [*node.args, *(kw.value for kw in node.keywords)]
            literal = any(
                isinstance(v, ast.Constant) and v.value == frozen.FROZEN_SPLIT for v in values
            )
            if literal and name.startswith(_GENERATORS):
                if name not in _ALLOWED_LITERAL_CALLS.get(rel, set()):
                    found.append(f"{rel}:{node.lineno}: {name}('test_frozen')")
            if name == "FrozenAccess" and rel not in (
                "src/contabench/frozen.py",
                "tests/test_leak_probe_protocol.py",
            ):
                found.append(f"{rel}:{node.lineno}: constructs a FrozenAccess")
            if (
                any(kw.arg == "frozen_access" for kw in node.keywords)
                and rel.startswith("scripts")
                and rel != _REFUSAL_CONTROLS
            ):
                found.append(f"{rel}:{node.lineno}: a script passes frozen_access")
    assert not found, found


# ---------------------------------------------------------------------------
# 5. The check: evidence is the recorded file; stale is said, not hidden
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def committed_check() -> dict:
    return lp.check()


def test_committed_check_passes_without_building_the_split(committed_check: dict) -> None:
    assert committed_check["passed"] is True, committed_check["problems"]
    assert committed_check["test_frozen_built"] is False
    proxy = committed_check["dev_val_cal"]
    assert proxy["measures_test_frozen"] is False
    assert proxy["exact_sha256_overlap"] == 0 and proxy["decision_tuple_overlap"] == 0
    evidence = committed_check["evidence"]
    assert evidence["sha256"] == LOG["accesses"][-1]["evidence_sha256"]
    assert evidence["n_accesses_recorded"] == len(LOG["accesses"])


def test_state_is_stale_exactly_when_the_engine_moved(committed_check: dict) -> None:
    evidence = committed_check["evidence"]
    recorded = LOG["accesses"][-1]["binding"]
    moved = lp.moved_since(recorded, lp.current_binding())
    assert evidence["moved_since_measured"] == moved
    assert evidence["state"] == ("stale" if moved["engine"] else "current")
    # A moved source or reference item implies a moved engine or a stale gold manifest.
    if moved["probe_sources"]:
        assert moved["engine"]
    strict = lp.check(require_current=True)
    assert strict["passed"] is evidence["usable_at_freeze"]
    assert evidence["usable_at_freeze"] is False  # the last record is adopted (D076)
    assert lp.moved_since(recorded, recorded) == {
        "engine": False,
        "probe_sources": [],
        "reference_items": [],
    }


def _copy_tree(tmp_path: Path) -> Path:
    """The files `check` reads, in a directory it may be pointed at."""
    for rel in (lp.EVIDENCE_REL, lp.ACCESS_LOG_REL, lp.GOLD_MANIFEST_REL, "DECISIONS.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    for rel in lp.engine_fingerprint_full()["files"]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    return tmp_path


def _edit(path: Path, change) -> None:  # noqa: ANN001
    payload = json.loads(path.read_text(encoding="utf-8"))
    change(payload)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def test_check_fails_on_edited_evidence_a_failed_gate_or_a_forged_record(tmp_path: Path) -> None:
    root = _copy_tree(tmp_path)
    assert lp.check(root)["passed"] is True

    evidence = root / lp.EVIDENCE_REL
    original = evidence.read_bytes()
    _edit(evidence, lambda d: d.update(structural_config_overlap_rate=0.1))
    assert any("authorized probe" in p for p in lp.check(root)["problems"])
    evidence.write_bytes(original)

    log = root / lp.ACCESS_LOG_REL
    kept = log.read_bytes()
    for key in lp.GATED_EVIDENCE_KEYS:
        _edit(evidence, lambda d, key=key: d.update({key: 1}))
        sha = lp.sha256_bytes(evidence.read_bytes())
        _edit(log, lambda d, sha=sha: d["accesses"][-1].update(evidence_sha256=sha))
        assert any(f"{key} is 1" in p for p in lp.check(root)["problems"])
        evidence.write_bytes(original)
        log.write_bytes(kept)

    forged = {
        "n": len(LOG["accesses"]) + 1,
        "kind": "authorized",
        "purpose": "leak_probe",
        "authorized_by": "D058",
        "evidence_sha256": lp.sha256_bytes(original),
        "binding": lp.current_binding(root),
    }
    _edit(log, lambda d: d["accesses"].append(forged))
    assert any("does not authorize" in p for p in lp.check(root)["problems"])
    log.write_bytes(kept)

    _edit(log, lambda d: d["accesses"].append({**forged, "kind": "adopted", "authorized_by": None}))
    assert any("only the first record" in p for p in lp.check(root)["problems"])
    log.write_bytes(kept)

    _edit(log, lambda d: d.update(accesses=[]))
    assert any("no recorded origin" in p for p in lp.check(root)["problems"])
    log.write_bytes(kept)
    assert lp.check(root)["passed"] is True


def test_check_fails_when_dev_and_val_cal_share_decision_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dev, _ = generate_full_split("dev", n_per_family=5)
    twin = dev[0].model_copy(
        update={"task_id": "val_cal_planted", "facts": {**dev[0].facts, "entity": "Outra Ltda"}}
    )
    counts = lp.decision_overlap(dev, [twin])
    assert counts["decision_tuple_overlap"] == 1
    assert counts["decision_tuple_overlap_by_family"] == {twin.family: 1}
    monkeypatch.setattr(lp, "reference_proxy", lambda: {**counts, "measures_test_frozen": False})
    report = lp.check()
    assert report["passed"] is False
    assert any("val_cal against dev" in p for p in report["problems"])


def test_a_sentence_that_mentions_the_authorization_line_grants_nothing(tmp_path: Path) -> None:
    """D075: before it, each of these issued an access; the natural way to deny one granted it."""
    line = f"{frozen.MARKER}: D900 leak_probe"
    mentions = [
        f"This entry does not carry {line} and grants nothing.",
        f"**Reversal clause:** to grant the probe, add the line `{line}`.",
        f"> {line}",
        f"{line}-not-yet",
        f"{line} once the operator signs",
        f"`{line}",
        f"NOT {line}",
    ]
    for text in mentions:
        with pytest.raises(frozen.FrozenSplitAccessError):
            frozen.authorize("leak_probe", "D900", _decisions(tmp_path, text))
        assert frozen.authorizations(f"{ENTRY}{text}\n") == []
    # `_decisions` writes each as a list item; the bare line is checked beside it. Since D094
    # the bare line stands after a blank line: straight under a list item it continues that
    # item's sentence on the page, and grants nothing.
    for text in (line, f"`{line}`", f"**Access:** `{line}`", f"{line}  "):
        assert frozen.authorize("leak_probe", "D900", _decisions(tmp_path, text)).decision == "D900"
        assert frozen.authorizations(f"{ENTRY}\n{text}\n") == [("D900", "leak_probe")]
        assert frozen.authorizations(f"{ENTRY}{text}\n") == []


def test_no_committed_entry_grants_an_access() -> None:
    text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert frozen.authorizations(text) == []


# ---------------------------------------------------------------------------
# 6. The authorized probe records its access; it is not run on the real split here
# ---------------------------------------------------------------------------


def test_probe_refuses_without_a_leak_probe_access_and_touches_nothing(tmp_path: Path) -> None:
    root = _copy_tree(tmp_path)
    before = {p: (root / p).read_bytes() for p in (lp.EVIDENCE_REL, lp.ACCESS_LOG_REL)}
    line = f"{frozen.MARKER}: D900 confirmatory_run"
    other = frozen.authorize("confirmatory_run", "D900", _decisions(tmp_path / "d", line))
    for access in (None, "D058", other):
        with pytest.raises(frozen.FrozenSplitAccessError):
            lp.run_authorized_probe(access, root=root)  # type: ignore[arg-type]
    assert before == {p: (root / p).read_bytes() for p in before}


def test_authorized_probe_appends_one_record_and_binds_the_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The split is replaced by a stand-in made of `val_cal` items; the references are small
    and the copy of the gold manifest is rewritten to name them, as the probe requires (D076)."""
    root = _copy_tree(tmp_path)
    decisions = root / "DECISIONS.md"
    decisions.write_text(
        decisions.read_text(encoding="utf-8")
        + "\n"
        + ENTRY
        + f"- **Access:** `{frozen.MARKER}: D900 leak_probe`\n",
        encoding="utf-8",
    )
    access = frozen.authorize("leak_probe", "D900", decisions)
    asked: list[tuple[str, object]] = []

    def stand_in(split: str, seed=None, n_per_family: int = 100, *, frozen_access=None):  # noqa: ANN001, ANN202
        asked.append((split, frozen_access))
        frozen.require(split, frozen_access)
        source = "val_cal" if split == frozen.FROZEN_SPLIT else split
        return generate_full_split(source, n_per_family=6 if split == "dev" else 3)

    monkeypatch.setattr(lp, "generate_full_split", stand_in)
    hashes = lp.reference_item_hashes(lp.build_references())

    def name_small_references(gold: dict) -> None:
        for split, families in hashes.items():
            for family, sha in families.items():
                gold["splits"][split]["families"][family]["items_sha256"] = sha

    _edit(root / lp.GOLD_MANIFEST_REL, name_small_references)
    asked.clear()

    report = lp.run_authorized_probe(access, root=root)
    assert [split for split, _ in asked].count(frozen.FROZEN_SPLIT) == 1
    assert all(acc is access for split, acc in asked if split == frozen.FROZEN_SPLIT)
    log = json.loads((root / lp.ACCESS_LOG_REL).read_text(encoding="utf-8"))
    assert log["accesses"][:-1] == LOG["accesses"]
    assert not lp.ledger_extends(LOG, log)
    record = log["accesses"][-1]
    assert record["n"] == len(LOG["accesses"]) + 1
    assert (record["kind"], record["authorized_by"]) == ("authorized", "D900")
    written = (root / lp.EVIDENCE_REL).read_bytes()
    assert record["evidence_sha256"] == lp.sha256_bytes(written)
    assert json.loads(written) == report
    assert record["binding"] == lp.current_binding(root)
    assert record["gate"] == {key: report[key] for key in lp.GATE_KEYS}
    # The stand-in repeats val_cal, so the gate fails and the check reports the failed evidence.
    assert report["passed"] is False
    checked = lp.check(root)
    problems = checked["problems"]
    assert any("passed is not true" in p for p in problems)
    assert not any("authorized probe" in p or "does not authorize" in p for p in problems)
    assert checked["evidence"]["usable_at_freeze"] is False
    # No item reached the disk, and no temporary file is left.
    assert not [p for p in root.rglob("*") if p.is_file() and "test_frozen" in p.name]
    assert not list(root.rglob("*.tmp"))
    # One entry authorizes one probe: the second call is refused before the stand-in is built.
    asked.clear()
    with pytest.raises(frozen.FrozenSplitAccessError, match="already authorized"):
        lp.run_authorized_probe(access, root=root)
    assert frozen.FROZEN_SPLIT not in [split for split, _ in asked]
    assert json.loads((root / lp.ACCESS_LOG_REL).read_text(encoding="utf-8")) == log


# ---------------------------------------------------------------------------
# 7. The adopted record is what git holds, and the documents say what the tree does
# ---------------------------------------------------------------------------


def test_adopted_record_is_bound_to_the_commit_it_names() -> None:
    first = LOG["accesses"][0]
    assert first["kind"] == "adopted" and first["authorized_by"] is None
    assert first["reproduced_since"] is False
    assert LOG["before_protocol"]["accesses_counted"] is False
    assert not lp.access_log_problems(LOG, DECISIONS)
    for ident in (first["asserted_by"], first["recorded_by"]):
        assert "test_frozen" in frozen.decision_entries(DECISIONS)[ident]
    commit = first["evidence_commit"]
    if (
        subprocess.run(
            ["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=ROOT, capture_output=True
        ).returncode
        != 0
    ):
        missing_history(f"commit {commit[:7]} is not in this clone")

    def show(rel: str) -> bytes:
        return subprocess.run(
            ["git", "show", f"{commit}:{rel}"], cwd=ROOT, check=True, capture_output=True
        ).stdout

    assert lp.sha256_bytes(show(lp.EVIDENCE_REL)) == first["evidence_sha256"]
    gold = json.loads(show(lp.GOLD_MANIFEST_REL))
    assert first["binding"] == lp.binding_from(gold["engine"], gold)
    assert LOG["before_protocol"]["commits_that_wrote_the_evidence_file"][0] == commit


def test_documents_describe_the_check_and_not_a_standing_access() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    contracts = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    freeze = (ROOT / "docs" / "FREEZE.md").read_text(encoding="utf-8")
    for text in (readme, agents):
        assert "`leak-probe-check`" in text
        assert "D058" in text
    assert "builds it in memory" not in readme
    assert "builds the split in memory on every run" not in freeze
    assert lp.ACCESS_LOG_REL in contracts and "D058" in contracts
    assert frozen.MARKER in contracts
