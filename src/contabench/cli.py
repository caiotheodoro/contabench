"""contabench CLI: generate, leak-probe, leak-probe-preflight, leak-probe-check, diff-fuzz, review-pack, baselines, card, gold-hashes, replay."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import typer

from contabench.analysis.subset_width import build_item_subsets_manifest
from contabench.analysis.subset_width import render_manifest as render_item_subsets
from contabench.audit import leak_protocol
from contabench.audit.heldout import HeldoutError, build_heldout_manifest
from contabench.audit.heldout import render_manifest as render_heldout
from contabench.audit.provenance import (
    GOLD_MANIFEST_PATH,
    REGENERATE_HINT,
    build_gold_manifest,
    diff_manifests,
    hash_split,
    render_manifest,
)
from contabench.audit.replay import RECEIPT_PATH, render_receipt, replay_all
from contabench.frozen import FROZEN_SPLIT, FrozenAccess, FrozenSplitAccessError, authorize
from contabench.generators.item_subsets import POPULATION_N_PER_FAMILY, REPLICATE_IDS, SubsetError
from contabench.generators.suite import SPLIT_SEEDS, generate_full_split
from contabench.generators.t7_sampler import (
    DRAW_N_PER_FAMILY,
    STAGE1_K_PER_CELL,
    STAGE_N_ERA_HELD_NULL,
    balanced_t7_sample,
    build_design_manifest,
)
from contabench.harness.api_runner import ARMS, _call_openai_compat, resolve_provider
from contabench.harness.provenance import audit_results
from contabench.harness.summaries import (
    MissingApiKey,
    baseline_results,
    llm_cache_path,
    llm_run_summary,
    measurement_card,
    number_only_floor_results,
    render_json,
    summary_path_for,
    t1_real_cache_path,
    t1_real_summary,
)
from contabench.validators import review_dry_run, review_pack, review_score, review_workflow
from contabench.validators.rfb_diff_fuzz import run_diff_fuzz
from contabench.validators.rfb_sqlite_sync import (
    build_rfb_sqlite_from_flyway,
    export_verified_cclasstrib_snapshot,
)

app = typer.Typer(help="contabench: bi-temporal Brazilian tax benchmark CLI")


@app.command()
def generate(
    split: Literal["dev", "val_cal", "test_frozen"] = typer.Option("dev"),
    seed: int | None = typer.Option(None),
    n_per_family: int = typer.Option(60),
    out: Path = typer.Option(Path("/tmp/contabench_split")),
    frozen_access_decision: str | None = typer.Option(
        None,
        help="DECISIONS.md entry that authorizes generating test_frozen (purpose "
        "freeze_generation). Without it the split is refused.",
    ),
) -> None:
    """Generate a deterministic benchmark split (tasks.jsonl + trajectories.jsonl + manifest.json)."""
    access = _frozen_access(split, "freeze_generation", frozen_access_decision)
    items, trajectories = generate_full_split(
        split=split, seed=seed, n_per_family=n_per_family, frozen_access=access
    )
    out.mkdir(parents=True, exist_ok=True)
    with (out / "tasks.jsonl").open("w", encoding="utf-8") as fh:
        for it in items:
            fh.write(it.model_dump_json() + "\n")
    with (out / "trajectories.jsonl").open("w", encoding="utf-8") as fh:
        for tr in trajectories:
            fh.write(tr.model_dump_json() + "\n")
    manifest = {
        "split": split,
        "seed": SPLIT_SEEDS[split] if seed is None else seed,
        "n_tasks": len(items),
        "n_trajectories": len(trajectories),
        "families": sorted({it.family for it in items}),
        "n_per_family": n_per_family,
        "hashes": hash_split(items, trajectories),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    typer.echo(json.dumps(manifest, indent=2))


@app.command("t7-sample")
def t7_sample_cmd(
    split: Literal["dev", "val_cal"] = typer.Option("val_cal"),
    k_per_cell: int = typer.Option(STAGE1_K_PER_CELL, help="Treated trajectories per cell."),
    n_era_held_null: int = typer.Option(STAGE_N_ERA_HELD_NULL, help="Non-zero null controls."),
    n_export_null: int = typer.Option(0, help="Export controls (gold 0.00 at every date)."),
    n_per_family: int = typer.Option(DRAW_N_PER_FAMILY, help="Size of the draw sampled from."),
    out: Path = typer.Option(Path("/tmp/contabench_t7_sample")),
) -> None:
    """Write a balanced T7 sample (tasks.jsonl + trajectories.jsonl + manifest.json)."""
    try:
        sample = balanced_t7_sample(
            split=split,
            k_per_cell=k_per_cell,
            n_era_held_null=n_era_held_null,
            n_export_null=n_export_null,
            n_per_family=n_per_family,
        )
    except ValueError as exc:
        typer.echo(f"t7-sample: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    out.mkdir(parents=True, exist_ok=True)
    with (out / "tasks.jsonl").open("w", encoding="utf-8") as fh:
        for it in sample.items:
            fh.write(it.model_dump_json() + "\n")
    with (out / "trajectories.jsonl").open("w", encoding="utf-8") as fh:
        for tr in sample.trajectories:
            fh.write(tr.model_dump_json() + "\n")
    manifest = sample.manifest()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    typer.echo(json.dumps(manifest, indent=2))


@app.command("t7-design")
def t7_design_cmd(
    out: Path = typer.Option(Path("data/manifests/t7_balanced_design.json")),
) -> None:
    """Profile the dev and val_cal draws and the balanced samples they allow (no test_frozen)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(build_design_manifest(), indent=2) + "\n", encoding="utf-8")
    typer.echo(f"Wrote {out}")


def _frozen_access(split: str, purpose: str, decision: str | None) -> FrozenAccess | None:
    """An authorized access for `test_frozen`, `None` for any other split, or exit 2."""
    if split != FROZEN_SPLIT:
        return None
    try:
        return authorize(purpose, decision)
    except FrozenSplitAccessError as exc:
        typer.echo(f"Refusing {FROZEN_SPLIT}: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@app.command("leak-probe")
def leak_probe_cmd(
    frozen_access_decision: str | None = typer.Option(
        None,
        help="DECISIONS.md entry that authorizes this access to test_frozen (purpose "
        "leak_probe). Without it nothing is built and nothing is written.",
    ),
) -> None:
    """Guard G-b on test_frozen: builds the split in memory once and records the access (D058).

    Not a step of `make validate`; that step is `leak-probe-check`, which builds no test item.
    There is no mode that builds the split and writes no record (D076): to learn whether the
    probe would be refused, run `leak-probe-preflight`, which builds no test item.
    """
    access = _frozen_access(FROZEN_SPLIT, "leak_probe", frozen_access_decision)
    try:
        report = leak_protocol.run_authorized_probe(access)
    except FrozenSplitAccessError as exc:
        typer.echo(f"Refusing {FROZEN_SPLIT}: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(report, indent=2))
    if not report["passed"]:
        raise typer.Exit(code=1)


@app.command("leak-probe-preflight")
def leak_probe_preflight_cmd(
    frozen_access_decision: str | None = typer.Option(
        None,
        help="Also require that this DECISIONS.md entry holds a standing, unspent grant for a "
        "leak probe. Without it only the tree is checked.",
    ),
) -> None:
    """Why `leak-probe` would be refused on this tree, decided before test_frozen exists (D076).

    Builds dev and val_cal only, never test_frozen; writes nothing and records nothing.
    """
    problems = leak_protocol.preflight_problems(decision=frozen_access_decision)
    typer.echo(
        json.dumps(
            {
                "protocol": "DECISIONS.md D076",
                "test_frozen_built": False,
                "decision": frozen_access_decision,
                "problems": problems,
                "probe_would_be_refused": bool(problems),
            },
            indent=2,
        )
    )
    if problems:
        raise typer.Exit(code=1)


@app.command("leak-probe-check")
def leak_probe_check_cmd(
    require_current: bool = typer.Option(
        False, help="Also fail when the evidence was measured on another engine (the freeze)."
    ),
) -> None:
    """Guard G-b evidence is the recorded one and passed; dev against val_cal has no overlap.

    Never builds test_frozen and writes nothing.
    """
    report = leak_protocol.check(require_current=require_current)
    typer.echo(json.dumps(report, indent=2))
    if not report["passed"]:
        raise typer.Exit(code=1)


@app.command("diff-fuzz")
def diff_fuzz_cmd(
    mode: str = typer.Option("offline", help="offline | live"),
    n: int = typer.Option(1000),
    seed: int = typer.Option(11),
    regular_url: str = typer.Option("http://127.0.0.1:18080"),
    receipt: Path | None = typer.Option(None, help="Write the full report JSON here."),
) -> None:
    """Run offline statutory invariant fuzzing or live RFB calculator differential fuzzing."""
    report = run_diff_fuzz(mode=mode, n=n, seed=seed, regular_url=regular_url)
    typer.echo(json.dumps(report, indent=2, ensure_ascii=False))
    if receipt is not None:
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    if not report["passed"]:
        raise typer.Exit(code=1)


@app.command("review-pack")
def review_pack_cmd(
    out: Path = typer.Option(review_pack.PACK_DIR),
    check: bool = typer.Option(False, help="Compare the committed pack with a fresh build."),
) -> None:
    """Build the blinded professional-review pack from the hashed dev split (no reviewer data)."""
    pack = review_pack.build_review_pack()
    leaks = review_pack.blinding_problems(pack)
    if leaks:
        typer.echo("\n".join(leaks), err=True)
        raise typer.Exit(code=1)
    if check:
        problems = review_pack.check_review_pack(out, pack)
        if problems:
            typer.echo("\n".join(problems), err=True)
            raise typer.Exit(code=1)
        audit = pack.randomization_audit or {}
        if not audit.get("passed"):
            typer.echo(f"reviewer orders flagged: {audit.get('flags')}", err=True)
            raise typer.Exit(code=1)
        typer.echo("review-pack: the committed pack is what this tree builds")
        return
    review_pack.write_review_pack(out, pack)
    typer.echo(json.dumps(pack.manifest["sample"], indent=2))


@app.command("review-kit")
def review_kit_cmd(
    reviewer: str = typer.Option(..., help="Reviewer slot of the pack, for example A."),
    out: Path = typer.Option(..., help="Directory to write the reviewer's three files to."),
) -> None:
    """Write what one reviewer receives, with checksums, and the same files as one zip."""
    pack = review_pack.build_review_pack()
    try:
        files = review_pack.write_kit(pack, reviewer, out)
    except review_pack.ReviewPackError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    block = (pack.kits or {})["slots"][reviewer]
    typer.echo(
        json.dumps(
            {
                "out": str(out),
                "files": sorted(files),
                "archive": str(out.parent / block["archive_name"]),
                "archive_sha256": block["archive_sha256"],
            },
            indent=2,
        )
    )


@app.command("review-kit-verify")
def review_kit_verify_cmd(
    reviewer: str = typer.Option(..., help="Reviewer slot the kit was built for."),
    kit: Path = typer.Option(
        ..., help="Kit directory, or kit archive, to compare with this tree's."
    ),
) -> None:
    """Compare a kit directory or archive, byte for byte, with the kit this tree builds."""
    pack = review_pack.build_review_pack()
    try:
        problems = review_pack.kit_problems(pack, reviewer, kit)
    except review_pack.ReviewPackError as exc:
        problems = [str(exc)]
    if problems:
        typer.echo("\n".join(problems), err=True)
        raise typer.Exit(code=1)
    typer.echo(f"review-kit-verify: {kit} is kit {reviewer} of this tree")


@app.command("review-import")
def review_import_cmd(
    response: Path = typer.Argument(..., help="The respostas.json a reviewer returned."),
    review_dir: Path = typer.Option(review_workflow.REVIEW_DIR),
) -> None:
    """Take a reviewer's file into the tree unchanged. Reads no gold; never overwrites."""
    try:
        target = review_workflow.import_response(
            response, review_pack.build_review_pack(), review_dir
        )
    except review_score.ReviewInputError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"review-import: {target} written; {review_workflow.RECEIPT_NAME} rewritten")


@app.command("review-status")
def review_status_cmd(review_dir: Path = typer.Option(review_workflow.REVIEW_DIR)) -> None:
    """Which step the review is at, read from the files. Reads no gold and scores nothing."""
    status = review_workflow.review_status(review_dir, review_pack.build_review_pack())
    typer.echo(json.dumps(status, indent=2, ensure_ascii=False))
    if status["problems"]:
        raise typer.Exit(code=1)


@app.command("review-archive-round")
def review_archive_round_cmd(
    tree_commit: str = typer.Option(..., help="Commit whose tree rebuilds the round's report."),
    review_dir: Path = typer.Option(review_workflow.REVIEW_DIR),
    pack_dir: Path = typer.Option(review_pack.PACK_DIR),
) -> None:
    """Close a round before a gold fix: move it and its pack under rounds/<n>/ with checksums."""
    try:
        target = review_workflow.archive_round(review_dir, pack_dir, tree_commit)
    except review_score.ReviewInputError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"review-archive-round: {target}")


@app.command("review-dry-run")
def review_dry_run_cmd(
    out: Path = typer.Option(review_dry_run.DRY_RUN_PATH),
    check: bool = typer.Option(False, help="Compare the committed file with a fresh run."),
) -> None:
    """Negative controls of the review workflow on scripted files. Not a review."""
    population = review_pack.population_items()
    result = review_dry_run.run_controls(review_pack.build_review_pack(population), population)
    rendered = review_dry_run.render(result)
    if check:
        if not out.exists() or out.read_text(encoding="utf-8") != rendered:
            typer.echo(f"{out} is not what this tree gives; run `make review-dry-run`", err=True)
            raise typer.Exit(code=1)
    else:
        out.write_text(rendered, encoding="utf-8")
    typer.echo(f"review-dry-run: {result['n_held']} of {result['n_controls']} controls held")
    if not result["all_held"]:
        raise typer.Exit(code=1)


@app.command("review-check")
def review_check_cmd(response: Path = typer.Argument(...)) -> None:
    """Check one reviewer's file as `review-import` will. Reads no gold and repairs nothing."""
    parsed, problems = review_workflow.import_problems(
        response.read_bytes(), review_pack.build_review_pack(), response.name
    )
    if problems or parsed is None:
        typer.echo(f"{response.name}: {len(problems)} problem(s)\n" + "\n".join(problems), err=True)
        raise typer.Exit(code=1)
    left = sum(item["status"] == "not_reviewed" for item in parsed["items"])
    typer.echo(f"review-check: format accepted; {left} item(s) still marked not_reviewed")


@app.command("review-score")
def review_score_cmd(
    responses: list[Path] = typer.Argument(..., help="One response file per reviewer."),
    adjudication: Path | None = typer.Option(None),
    decisions: Path = typer.Option(Path("DECISIONS.md")),
    template_out: Path | None = typer.Option(
        None, help="Write the unblinded adjudication worksheet here. Fixes the answers."
    ),
    out: Path | None = typer.Option(None),
) -> None:
    """Compare committed reviewer answers with gold, bound the error rate, report the gate."""
    pack = review_pack.build_review_pack()
    population = review_pack.population_items()
    texts = {path.name: path.read_text(encoding="utf-8") for path in responses}
    try:
        if template_out is not None:
            parsed = {
                name: review_score.parse_response(text, pack, name) for name, text in texts.items()
            }
            by_slot = {resp["reviewer"]["slot"]: resp for resp in parsed.values()}
            hashes = {
                parsed[name]["reviewer"]["slot"]: review_score.sha256_text(text)
                for name, text in texts.items()
            }
            worksheet = review_score.adjudication_template(pack, population, by_slot, hashes)
            template_out.write_text(
                json.dumps(worksheet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        report = review_score.build_report(
            pack,
            population,
            texts,
            adjudication.read_text(encoding="utf-8") if adjudication else None,
            decisions.read_text(encoding="utf-8") if decisions.exists() else None,
        )
    except review_score.ReviewInputError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    rendered = review_score.render_report(report)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(rendered, encoding="utf-8")
    typer.echo(rendered)
    if not report["gate"]["passed"]:
        raise typer.Exit(code=1)


@app.command()
def baselines(
    split: Literal["dev", "val_cal", "test_frozen"] = typer.Option("dev"),
    seed: int | None = typer.Option(None),
    n_per_family: int = typer.Option(100),
    out: Path = typer.Option(Path("results/dev_baselines.json")),
) -> None:
    """Evaluate all deterministic floor arms and oracle ceiling across statutory cost profiles."""
    results = baseline_results(split, seed, n_per_family)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_json(results), encoding="utf-8")
    typer.echo(
        f"Wrote baseline results to {out} "
        f"({results['n_items']} items across {len(results['arms'])} arms)"
    )


@app.command("number-only-floor")
def number_only_floor_cmd(
    out: Path = typer.Option(Path("results/number_only_floor.json")),
    check: bool = typer.Option(False, help="Compare with the committed file instead of writing."),
) -> None:
    """Number-only floor and its controls on dev and val_cal (issue 26). No model, no test_frozen."""
    _write_or_check(render_json(number_only_floor_results()), out, check, "number-only-floor")


@app.command()
def card(
    results: Path = typer.Option(Path("results/dev_baselines.json")),
    out: Path = typer.Option(Path("MEASUREMENT_CARD.json")),
) -> None:
    """Build MEASUREMENT_CARD.json from committed result artifacts (zero transcribed numbers)."""
    raw = json.loads(results.read_text(encoding="utf-8"))
    out.write_text(render_json(measurement_card(raw, str(results))), encoding="utf-8")
    typer.echo(f"Wrote {out}")


@app.command("sync-rfb")
def sync_rfb_cmd(
    regular_repo: Path = typer.Option(
        Path("external/rfb-calculators/calculadora-rtc-regime-regular")
    ),
    out_db: Path = typer.Option(Path("external/rfb-calculators/calculadora-pro.db")),
    out_json: Path = typer.Option(Path("data/tables/rfb_cclasstrib_verified.json")),
) -> None:
    """Build official RFB SQLite DB from Flyway SQL and export verified cClassTrib snapshot."""
    db_info = build_rfb_sqlite_from_flyway(regular_repo, out_db)
    snap_info = export_verified_cclasstrib_snapshot(out_db, out_json)
    typer.echo(json.dumps({"db": db_info, "snapshot": snap_info}, indent=2))


@app.command("eval-llm")
def eval_llm_cmd(
    arm: str = typer.Option(
        "arm0_parametric",
        help="arm0_parametric | arm1a_rag | arm1b_oracle_statute | arm2_code_tool | arm3_neuro_symbolic",
    ),
    model_id: str = typer.Option(..., help="OpenAI-compatible model identifier"),
    split: Literal["dev", "val_cal", "test_frozen"] = typer.Option("dev"),
    seed: int = typer.Option(0),
    prompt_variant: int = typer.Option(0),
    n_per_family: int = typer.Option(100),
    confirm_single_use_test_999: bool = typer.Option(
        False,
        help="Required safety interlock to score frozen test split (seed 999) once.",
    ),
    out_dir: Path = typer.Option(Path("results/llm_runs")),
    limit_per_family: int = typer.Option(
        0, help="Pilot subset: first k items per family and first k T7 trajectories. 0 = all."
    ),
    workers: int = typer.Option(1),
    max_tokens: int = typer.Option(32000, help="Completion budget, reasoning tokens included."),
    item_subset: str | None = typer.Option(
        None,
        help="Registered replicate (r1..r5) of data/manifests/item_subsets.json; dev and val_cal "
        "only, not with --limit-per-family.",
    ),
    frozen_access_decision: str | None = typer.Option(
        None,
        help="DECISIONS.md entry that authorizes the confirmatory run on test_frozen (purpose "
        "confirmatory_run); required with --confirm-single-use-test-999.",
    ),
) -> None:
    """Run any arm of the 5-arm capability ladder against an OpenAI-compatible API with caching."""
    if arm not in ARMS:
        typer.echo(f"Unknown arm {arm!r}; one of: {', '.join(ARMS)}.", err=True)
        raise typer.Exit(code=2)
    if split == "test_frozen" and not confirm_single_use_test_999:
        typer.echo("Refusing to score test_frozen without --confirm-single-use-test-999.", err=True)
        raise typer.Exit(code=2)
    if item_subset is not None:
        # Refuse before any item is generated or any call is made.
        try:
            if split == "test_frozen":
                raise SubsetError("no item subset is defined on 'test_frozen'")
            if item_subset not in REPLICATE_IDS:
                raise SubsetError(f"unknown item subset {item_subset!r}; defined: {REPLICATE_IDS}")
            if limit_per_family != 0 or n_per_family != POPULATION_N_PER_FAMILY:
                raise SubsetError(
                    "--item-subset needs --limit-per-family 0 and "
                    f"--n-per-family {POPULATION_N_PER_FAMILY}"
                )
        except SubsetError as exc:
            typer.echo(f"Refusing --item-subset: {exc}", err=True)
            raise typer.Exit(code=2) from exc
    # After every other refusal and before any item exists or any call is made.
    access = _frozen_access(split, "confirmatory_run", frozen_access_decision)
    cache_path = llm_cache_path(
        out_dir, model_id, arm, split, seed, prompt_variant, limit_per_family, item_subset
    )
    score = llm_run_summary(
        arm=arm,
        model_id=model_id,
        split=split,
        seed=seed,
        prompt_variant=prompt_variant,
        limit_per_family=limit_per_family,
        max_tokens=max_tokens,
        cache_path=cache_path,
        n_per_family=n_per_family,
        workers=workers,
        item_subset=item_subset,
        frozen_access=access,
    )
    summary_path = summary_path_for(cache_path)
    summary_path.write_text(render_json(score), encoding="utf-8")
    typer.echo(json.dumps(score["audit_strict"], indent=2))


@app.command("arm-harness")
def arm_harness_cmd(
    out: Path = typer.Option(Path("data/manifests/arm_harness.json")),
    check: bool = typer.Option(False, help="Compare with the file instead of writing it."),
) -> None:
    """Arm 1a retrieval counts, the Arm 2 tool contract and the scripted controls. No model."""
    from contabench.harness.arm_manifest import build_manifest, render_manifest

    text = render_manifest(build_manifest())
    if check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            typer.echo(f"{out} differs from what this tree computes; run `make arm-harness`.")
            raise typer.Exit(code=1)
        typer.echo(f"{out}: matches")
        return
    out.write_text(text, encoding="utf-8")
    typer.echo(f"Wrote {out}")


def _write_or_check(text: str, out: Path, check: bool, name: str) -> None:
    if check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            typer.echo(f"{out} is not what this tree builds; run `make {name}`.", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"{out}: current")
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    typer.echo(f"wrote {out}")


@app.command("item-subsets")
def item_subsets_cmd(
    out: Path = typer.Option(Path("data/manifests/item_subsets.json")),
    check: bool = typer.Option(False, help="Compare with the committed file instead of writing."),
) -> None:
    """Registered item subsets of dev and val_cal and the floor arms on each. No model call."""
    _write_or_check(render_item_subsets(build_item_subsets_manifest()), out, check, "item-subsets")


@app.command("heldout")
def heldout_cmd(
    reference: str = typer.Option("dev"),
    target: str = typer.Option("val_cal"),
    out: Path = typer.Option(Path("data/manifests/heldout_dev_val_cal.json")),
    check: bool = typer.Option(False, help="Compare with the committed file instead of writing."),
) -> None:
    """Held-out levels and prompt similarity of one split against another. Never test_frozen."""
    try:
        payload = build_heldout_manifest(reference, target)
    except HeldoutError as exc:
        typer.echo(f"Refusing: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    _write_or_check(render_heldout(payload), out, check, "heldout")


@app.command("eval-t1-real")
def eval_t1_real_cmd(
    model_id: str = typer.Option(..., help="OpenAI-compatible model identifier"),
    split: Literal["dev", "val_cal", "test_frozen"] = typer.Option("dev"),
    n_per_stratum: int = typer.Option(60, help="Rulings per contamination stratum."),
    seed: int = typer.Option(0),
    confirm_single_use_test: bool = typer.Option(
        False, help="Required to score the test_frozen third of the rulings."
    ),
    out_dir: Path = typer.Option(Path("results/t1_real")),
    workers: int = typer.Option(1),
    max_tokens: int = typer.Option(32000, help="Completion budget, reasoning tokens included."),
) -> None:
    """T1-Real diagnostic: closed-book NCM classification of real Ceclam rulings."""
    if split == "test_frozen" and not confirm_single_use_test:
        typer.echo("Refusing to score test_frozen without --confirm-single-use-test.", err=True)
        raise typer.Exit(code=2)
    url, key, headers = resolve_provider(model_id, None, None)

    def complete(system_prompt: str, user_prompt: str) -> tuple[str, dict]:
        # Checked here, after the cache lookup: a run whose answers are all cached needs no key.
        if not key:
            raise MissingApiKey("No API key: set the provider key in .env or CONTABENCH_API_KEY.")
        return _call_openai_compat(
            url, key, model_id, user_prompt, seed, 0.0, max_tokens, headers, 6, system_prompt
        )

    cache_path = t1_real_cache_path(out_dir, model_id, split, seed, n_per_stratum)
    try:
        summary = t1_real_summary(
            model_id=model_id,
            split=split,
            seed=seed,
            n_per_stratum=n_per_stratum,
            cache_path=cache_path,
            completion_fn=complete,
            workers=workers,
        )
    except MissingApiKey as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    summary_path_for(cache_path).write_text(render_json(summary), encoding="utf-8")
    typer.echo(json.dumps(summary, indent=2))


@app.command("gold-hashes")
def gold_hashes_cmd(
    manifest: Path = typer.Option(GOLD_MANIFEST_PATH, help="Committed manifest to check or write."),
    write: bool = typer.Option(False, help="Rewrite the manifest instead of checking it."),
) -> None:
    """Check (default) or write the engine fingerprint and the per-split gold hashes."""
    current = build_gold_manifest()
    if write:
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(render_manifest(current), encoding="utf-8")
        typer.echo(f"Wrote {manifest} (engine {current['engine']['sha256'][:12]})")
        return
    if not manifest.exists():
        typer.echo(f"gold-hashes: {manifest} is missing; {REGENERATE_HINT}", err=True)
        raise typer.Exit(code=1)
    differences = diff_manifests(json.loads(manifest.read_text(encoding="utf-8")), current)
    if differences:
        for line in differences:
            typer.echo(f"gold-hashes: {line}", err=True)
        typer.echo(f"gold-hashes: {len(differences)} difference(s); {REGENERATE_HINT}", err=True)
        raise typer.Exit(code=1)
    typer.echo(
        f"gold-hashes: engine {current['engine']['sha256'][:12]} over "
        f"{current['engine']['n_files']} files and {len(current['splits'])} splits match {manifest}"
    )


@app.command("replay")
def replay_cmd(
    receipt: Path = typer.Option(RECEIPT_PATH, help="Committed receipt to check or write."),
    write_receipt: bool = typer.Option(False, help="Write the receipt instead of checking it."),
    rewrite_artifacts: bool = typer.Option(
        False,
        help="Overwrite artifacts that differ with the rebuilt text. Never fills a missing answer.",
    ),
) -> None:
    """Rebuild every committed result artifact from committed raw rows. No model call, no key."""
    report = replay_all(write=rewrite_artifacts)
    for entry in report["artifacts"]:
        if entry["status"] != "reproduced":
            detail = f" ({entry['detail']})" if "detail" in entry else ""
            typer.echo(f"replay: {entry['status']}: {entry['artifact']}{detail}", err=True)
    for line in report["unaccounted_files"]:
        typer.echo(f"replay: {line}", err=True)
    if rewrite_artifacts:
        n = sum(e["status"] == "rewritten" for e in report["artifacts"])
        typer.echo(f"replay: rewrote {n} artifact(s); run replay again to check them")
        raise typer.Exit(code=0 if n or report["passed"] else 1)
    if not report["passed"]:
        typer.echo(
            f"replay: FAILED, {report['n_reproduced']} of {report['n_artifacts']} reproduced",
            err=True,
        )
        raise typer.Exit(code=1)
    text = render_receipt(report)
    if write_receipt:
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(text, encoding="utf-8")
        typer.echo(f"Wrote {receipt}")
    elif not receipt.exists() or receipt.read_text(encoding="utf-8") != text:
        typer.echo(
            f"replay: all artifacts reproduce, but {receipt} is missing or stale; "
            "run `make manifests` and commit it",
            err=True,
        )
        raise typer.Exit(code=1)
    typer.echo(
        f"replay: {report['n_reproduced']} of {report['n_artifacts']} artifacts reproduced "
        f"byte for byte, {report['n_answers_refused']} answers requested from a model"
    )


@app.command("audit-provenance")
def audit_provenance_cmd(
    results: Path = typer.Option(Path("results"), help="Directory holding llm_runs/ and t1_real/."),
    out: Path | None = typer.Option(None, help="Write the audit JSON here as well as to stdout."),
    strict: bool = typer.Option(
        False, help="Also fail when any audited row has no provenance block (wave-5 gate 5a)."
    ),
    only: str = typer.Option(
        "", help="Audit only answer files whose path contains this text (e.g. `test_frozen`)."
    ),
) -> None:
    """Check the provider provenance stored in raw answer rows. Reads files; calls no model."""
    report = audit_results(results, only=only)
    text = json.dumps(report, indent=2) + "\n"
    if out is not None:
        out.write_text(text, encoding="utf-8")
    typer.echo(text, nl=False)
    if not (report["passed_strict"] if strict else report["passed"]):
        raise typer.Exit(code=1)
