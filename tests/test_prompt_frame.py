"""One prompt frame for every split, its version and manifest, and split leakage (DECISIONS D058).

`test_frozen` is never generated here: what holds for it is shown from the code (the renderer
takes no split) and from the two splits that may be read.
"""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from contabench import cli
from contabench.audit import heldout, prompt_manifest
from contabench.audit.contamination import _decision_tuple
from contabench.cli import app
from contabench.generators import prompt_frame, suite
from contabench.generators.suite import generate_full_split
from contabench.schema import validate_cnpj

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / prompt_manifest.MANIFEST_PATH
HELDOUT = json.loads((ROOT / "data/manifests/heldout_dev_val_cal.json").read_text("utf-8"))
SPLITS = ("dev", "val_cal")


@pytest.fixture(scope="module")
def population():
    return {split: generate_full_split(split, n_per_family=100) for split in SPLITS}


def test_the_renderer_cannot_see_the_split() -> None:
    assert "split" not in inspect.signature(suite._render_prompt).parameters
    assert "split" not in inspect.signature(suite._company_name).parameters
    source = inspect.getsource(suite)
    for gone in ("SPLIT_NARRATIVE_FRAMING", "SYNTH_COMPANY_PREFIXES", "SYNTH_ENTITY_SUFFIXES"):
        assert gone not in source
    assert "split.upper()" not in source
    # The frame module holds no mapping keyed by split and no function of the frame takes one.
    frame_source = inspect.getsource(prompt_frame)
    for name, value in vars(prompt_frame).items():
        if name.startswith(("FRAME_", "COMPANY_", "ENTITY_")) and name != "FRAME_HISTORY":
            assert isinstance(value, str | tuple), name
    assert not re.search(r'"(dev|val_cal|test_frozen)":', frame_source)
    assert "split" not in inspect.signature(prompt_frame.frame_payload).parameters


def test_pool_sizes_that_fix_the_random_stream() -> None:
    # `random.choice` consumes draws by list length; another size would move the gold.
    assert len(prompt_frame.FRAME_CHANNELS) == 4
    assert len(prompt_frame.COMPANY_PREFIXES) == 8
    assert len(prompt_frame.ENTITY_SUFFIXES) == 4


def test_no_prompt_names_a_split_and_the_frame_is_the_same_text(population) -> None:
    opening = re.compile(
        rf"^{re.escape(prompt_frame.FRAME_CONTEXT)} \({prompt_frame.FRAME_DOC_REF}-[A-Z0-9-]+\) \| "
    )
    for items, _ in population.values():
        for it in items:
            assert not heldout.split_name_tokens(it.prompt_pt), it.task_id
            assert opening.match(it.prompt_pt), it.task_id
            assert it.prompt_pt.endswith("\n" + prompt_frame.FRAME_ASK), it.task_id
            assert it.task_id not in it.prompt_pt and it.cluster_id not in it.prompt_pt
    # The marker check is not vacuous: version 1's opening line and document prefix are caught.
    assert heldout.split_name_tokens("Revisão tributária de calibração (DOC-CAL-0001)")
    assert heldout.split_name_tokens("(amostra de desenvolvimento) (NF-DEV-0001)")
    assert heldout.split_name_tokens("(val_cal_TRAJ_0001)")
    assert not heldout.split_name_tokens("Análise e desenvolvimento de sistemas, NF-e")


def test_same_position_items_differ_only_in_content(population) -> None:
    """The first line of an item is the same in both splits; only the date may differ."""
    dev, val = population["dev"][0], population["val_cal"][0]
    assert len(dev) == len(val)
    strip_date = re.compile(r"\d{4}-\d{2}-\d{2}$")
    for a, b in zip(dev, val, strict=True):
        first_a, first_b = a.prompt_pt.split("\n", 1)[0], b.prompt_pt.split("\n", 1)[0]
        assert strip_date.sub("", first_a) == strip_date.sub("", first_b)


def test_identifiers_carry_no_block_per_split(population) -> None:
    seen: dict[str, set[str]] = {}
    for split, (items, _) in population.items():
        cnpjs = [it.facts.get("cnpj") or it.facts["cnpj_prestador"] for it in items]
        assert all(validate_cnpj(c) and c.startswith("99.") for c in cnpjs)
        units = {(it.cluster_id if it.family == heldout.T7_FAMILY else it.task_id) for it in items}
        assert len(set(cnpjs)) == len(units), split  # one-to-one inside a split
        seen[split] = set(cnpjs)
        lots = {it.facts["lot_code"].split("-")[0] for it in items if "lot_code" in it.facts}
        assert lots == {prompt_frame.FRAME_LOT_REF}
    # Version 1 put the split seed in digits 3 to 6. Now each split spreads over the whole range.
    for split in SPLITS:
        leading = {c[3] for c in seen[split]}
        assert len(leading) == 10, split
    with pytest.raises(ValueError, match="outside"):
        prompt_frame.cnpj_seed("dev", 10_000, 10_000)


def test_constant_text_is_equal_and_markers_are_zero_in_the_manifest() -> None:
    markers = HELDOUT["split_markers"]
    assert markers["prompt_frame_version"] == prompt_frame.PROMPT_FRAME_VERSION
    assert markers["prompt_frame_sha256"] == prompt_frame.frame_sha256()
    assert markers["n_prompts"] == 1820
    assert markers["n_prompts_with_a_split_name_token"] == 0
    assert markers["n_constant_shingles_in_one_split_only"] == 0
    for family, fam in HELDOUT["prompt_similarity"]["families"].items():
        assert fam["template_shingles_reference_only"] == 0, family
        assert fam["template_shingles_target_only"] == 0, family
    guess = markers["split_guess"]
    assert guess["n_right"] + guess["n_wrong"] + guess["n_undecided"] == markers["n_prompts"]


def test_split_guess_finds_a_planted_marker_and_is_blind_to_item_numbers(population) -> None:
    dev = [it for it in population["dev"][0] if it.family == "T2_fiscal_coding"]
    val = [it for it in population["val_cal"][0] if it.family == "T2_fiscal_coding"]
    # Forty marker words, so the planted side outvotes whatever the draws left by chance.
    mark = " " + " ".join(f"marcadorplantado{n}" for n in range(40))
    planted = [it.model_copy(update={"prompt_pt": it.prompt_pt + mark}) for it in val]
    guesses = heldout.guess_split(dev, planted)
    assert all(guesses[it.task_id] == "target" for it in planted)
    # A split compared with a copy of itself under other task ids: nothing to tell apart.
    twin = [it.model_copy(update={"task_id": f"twin_{it.task_id}"}) for it in dev]
    assert set(heldout.guess_split(dev, twin).values()) == {None}


def test_dev_against_val_cal_repeats_no_decision_tuple(population) -> None:
    """The gate D058 adds: G-b's zero-repeat rule, between the two splits that may be read."""
    dev, val = population["dev"][0], population["val_cal"][0]
    levels = heldout.heldout_levels(dev, val)
    assert [tid for tid, level in levels.items() if level == "repeat"] == []
    assert not {_decision_tuple(it) for it in dev} & {_decision_tuple(it) for it in val}
    assert not {it.signature_sha256 for it in dev} & {it.signature_sha256 for it in val}
    assert HELDOUT["heldout_levels"]["repeat"] == 0
    # Not vacuous: a copied item is a repeat.
    assert heldout.heldout_levels(dev, [dev[0]]) == {dev[0].task_id: "repeat"}


def test_prompt_manifest_is_current_versioned_and_holds_no_prompt() -> None:
    text = MANIFEST_PATH.read_text(encoding="utf-8")
    built = prompt_manifest.build_prompt_manifest()
    assert text == prompt_manifest.render_manifest(built), "run `make prompt-manifest`"
    manifest = json.loads(text)
    assert manifest["frame"]["version"] == prompt_frame.PROMPT_FRAME_VERSION
    assert manifest["frame"]["sha256"] == prompt_frame.frame_sha256()
    assert [h["version"] for h in manifest["frame_history"]][-1] == manifest["frame"]["version"]
    assert set(manifest["splits"]) == set(SPLITS)
    assert "test_frozen" in manifest["not_rendered"]
    for leaked in ("DADOS", "ALVO", "primary_tax_brl"):
        assert leaked not in text
    assert not re.search(r"\d{2}\.\d{3}\.\d{3}/\d{4}", text)


def test_a_changed_frame_needs_a_new_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """The committed manifest pins the hash of the frame text to the version number."""
    committed = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["frame"]
    monkeypatch.setattr(prompt_frame, "FRAME_ASK", "Outra pergunta.")
    assert prompt_frame.frame_sha256() != committed["sha256"]
    assert prompt_frame.frame_payload()["version"] == committed["version"]
    monkeypatch.setattr(prompt_manifest, "PROMPT_FRAME_VERSION", "3")
    with pytest.raises(prompt_manifest.PromptManifestError, match="FRAME_HISTORY"):
        prompt_manifest.build_prompt_manifest()


def test_the_confirmatory_split_is_refused_before_it_is_generated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(split: str, *args: object, **kwargs: object):
        raise AssertionError(f"generated {split}")

    for module in (suite, prompt_manifest, cli):
        monkeypatch.setattr(module, "generate_full_split", refuse)
    with pytest.raises(prompt_manifest.PromptManifestError, match="dev.*val_cal"):
        prompt_manifest.split_block("test_frozen")
    assert "test_frozen" not in prompt_manifest.MANIFEST_SPLITS


def test_cli_check_fails_on_a_stale_manifest(tmp_path: Path) -> None:
    stale = tmp_path / "prompt_manifest.json"
    stale.write_text("{}\n", encoding="utf-8")
    result = CliRunner().invoke(app, ["prompt-manifest", "--out", str(stale), "--check"])
    assert result.exit_code == 1


def test_gold_did_not_move_with_the_frame() -> None:
    """`data/manifests/prompt_frame_migration.json`: prompts moved, gold did not (D058)."""
    migration = json.loads(
        (ROOT / "data/manifests/prompt_frame_migration.json").read_text(encoding="utf-8")
    )
    current = json.loads((ROOT / "data/manifests/gold_hashes.json").read_text(encoding="utf-8"))
    assert (migration["from_version"], migration["to_version"]) == ("1", "2")
    assert set(migration["splits"]) == set(SPLITS)
    for split, block in migration["splits"].items():
        for family, row in block["families"].items():
            assert row["gold_sha256_before"] == row["gold_sha256_after"], (split, family)
            assert row["inputs_sha256_before"] != row["inputs_sha256_after"], (split, family)
            now = current["splits"][split]["families"][family]
            # The gold of version 1 is still the gold of this tree.
            assert now["gold_sha256"] == row["gold_sha256_before"], (split, family)
    assert migration["totals"]["n_families_gold_moved"] == 0
