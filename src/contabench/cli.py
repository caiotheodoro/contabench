"""contabench CLI: generate, leak-probe, diff-fuzz, cpa-pack, baselines, and measurement card."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Literal

import typer

from contabench.audit.contamination import run_leak_probe
from contabench.eval import t1_real
from contabench.eval.loss import (
    FISCAL_PROFILES,
    decompose_temporal_errors,
    null_control_flip_metrics,
    score_predictions,
)
from contabench.generators.suite import SPLIT_SEEDS, generate_full_split
from contabench.generators.t7_sampler import (
    DRAW_N_PER_FAMILY,
    STAGE1_K_PER_CELL,
    STAGE_N_ERA_HELD_NULL,
    balanced_t7_sample,
    build_design_manifest,
)
from contabench.harness.api_runner import _call_openai_compat, resolve_provider, run_api_arm
from contabench.harness.floors import run_floor_arm
from contabench.validators.cpa_audit_pack import export_blinded_cpa_packet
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
) -> None:
    """Generate a deterministic benchmark split (tasks.jsonl + trajectories.jsonl + manifest.json)."""
    items, trajectories = generate_full_split(split=split, seed=seed, n_per_family=n_per_family)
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


@app.command("leak-probe")
def leak_probe_cmd(
    dev_seed: int = typer.Option(42),
    cal_seed: int = typer.Option(137),
    test_seed: int = typer.Option(999),
    n_per_family: int = typer.Option(100),
    threshold: float = typer.Option(0.50),
) -> None:
    """Verify Guard G-b (0 exact SHA-256 overlaps & MinHash Jaccard < threshold across splits)."""
    dev_items, _ = generate_full_split("dev", seed=dev_seed, n_per_family=n_per_family)
    cal_items, _ = generate_full_split("val_cal", seed=cal_seed, n_per_family=n_per_family)
    test_items, _ = generate_full_split("test_frozen", seed=test_seed, n_per_family=n_per_family)
    report = run_leak_probe(dev_items + cal_items, test_items, max_jaccard_threshold=threshold)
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


@app.command("cpa-pack")
def cpa_pack_cmd(
    split: Literal["dev", "val_cal", "test_frozen"] = typer.Option("dev"),
    n: int = typer.Option(200),
    out: Path = typer.Option(Path("data/manifests/cpa_blinded_pack.jsonl")),
) -> None:
    """Export a blinded 200-item stratified sample for independent Brazilian CPA review."""
    items, _ = generate_full_split(split=split, n_per_family=max(40, n // 5))
    summary = export_blinded_cpa_packet(items, out_path=out, n_sample=n)
    typer.echo(json.dumps(summary, indent=2))


@app.command()
def baselines(
    split: Literal["dev", "val_cal", "test_frozen"] = typer.Option("dev"),
    seed: int | None = typer.Option(None),
    n_per_family: int = typer.Option(100),
    out: Path = typer.Option(Path("results/dev_baselines.json")),
) -> None:
    """Evaluate all deterministic floor arms and oracle ceiling across statutory cost profiles."""
    items, trajectories = generate_full_split(split=split, seed=seed, n_per_family=n_per_family)
    arms = [
        "oracle_engine",
        "stale_law",
        "schema_only",
        "flag_everything",
        "always_abstain",
        "zero_tax_floor",
    ]
    results: dict = {
        "split": split,
        "seed": SPLIT_SEEDS[split] if seed is None else seed,
        "n_items": len(items),
        "n_trajectories": len(trajectories),
        "arms": {},
    }
    for arm in arms:
        preds = run_floor_arm(arm, items)
        pred_map = {p.task_id: p for p in preds}
        profiles_out = {
            pname: score_predictions(
                items,
                preds,
                profile_name=pname,
                cpa_cost_brl=Decimal("150.00"),
                n_bootstrap=500,
            )
            for pname in ("audit_strict", "self_correction", "symmetric_l1")
        }
        temporal = decompose_temporal_errors(trajectories, pred_map)
        results["arms"][arm] = {
            "profiles": profiles_out,
            "temporal_t7": temporal,
            "null_controls_t7": null_control_flip_metrics(trajectories, pred_map),
        }

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    typer.echo(f"Wrote baseline results to {out} ({len(items)} items across {len(arms)} arms)")


@app.command()
def card(
    results: Path = typer.Option(Path("results/dev_baselines.json")),
    out: Path = typer.Option(Path("MEASUREMENT_CARD.json")),
) -> None:
    """Build MEASUREMENT_CARD.json from committed result artifacts (zero transcribed numbers)."""
    raw = json.loads(results.read_text(encoding="utf-8"))
    summary_arms = {}
    for arm, data in raw["arms"].items():
        strict = data["profiles"]["audit_strict"]
        t7 = data["temporal_t7"]
        summary_arms[arm] = {
            "exact_accuracy": strict["exact_accuracy"],
            "citation_dag_f1": strict["citation_dag_f1"],
            "efl_bps_audit_strict": strict["efl_bps"]["mean"],
            "efl_bps_ci_low": strict["efl_bps"]["ci_low"],
            "efl_bps_ci_high": strict["efl_bps"]["ci_high"],
            "deff": strict["efl_bps"]["deff"],
            "t7_slp_rate": t7["slp_rate"],
            "t7_ffo_rate": t7["ffo_rate"],
            "t7_era_held_null": {
                key: data["null_controls_t7"]["era_held_all"][key]
                for key in ("n_trajectories", "flipped", "flip_rate", "item_accuracy")
            },
        }
    measurement_card = {
        "schema_version": "1.0.0",
        "source_artifact": str(results),
        "split": raw["split"],
        "seed": raw["seed"],
        "n_items": raw["n_items"],
        "n_trajectories": raw["n_trajectories"],
        "profiles_defined": list(FISCAL_PROFILES.keys()),
        "arms": summary_arms,
        "status": "DEV_BASELINES_VERIFIED",
    }
    out.write_text(json.dumps(measurement_card, indent=2) + "\n", encoding="utf-8")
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
) -> None:
    """Run any arm of the 5-arm capability ladder against an OpenAI-compatible API with caching."""
    if split == "test_frozen" and not confirm_single_use_test_999:
        typer.echo("Refusing to score test_frozen without --confirm-single-use-test-999.", err=True)
        raise typer.Exit(code=2)
    items, trajectories = generate_full_split(split=split, n_per_family=n_per_family)
    if limit_per_family > 0:
        trajectories = trajectories[:limit_per_family]
        keep_traj = {it.task_id for tr in trajectories for it in tr.items}
        seen: dict[str, int] = {}
        subset = []
        for it in items:
            if it.family == "T7_temporal_trajectories":
                if it.task_id in keep_traj:
                    subset.append(it)
                continue
            seen[it.family] = seen.get(it.family, 0) + 1
            if seen[it.family] <= limit_per_family:
                subset.append(it)
        items = subset
    safe_model = model_id.replace("/", "_").replace(":", "_")
    tag = f"_k{limit_per_family}" if limit_per_family > 0 else ""
    cache_path = out_dir / f"{safe_model}_{arm}_{split}_s{seed}_p{prompt_variant}{tag}.jsonl"
    preds = run_api_arm(
        items=items,
        arm=arm,
        model_id=model_id,
        cache_path=cache_path,
        seed=seed,
        prompt_variant=prompt_variant,
        workers=workers,
        max_tokens=max_tokens,
    )
    usage_path = cache_path.with_suffix(".usage.jsonl")
    usage = (
        [json.loads(ln) for ln in usage_path.read_text("utf-8").splitlines() if ln.strip()]
        if usage_path.exists()
        else []
    )
    # Closed-book and retrieval arms never see the internal rule ids, so citation F1 is null there.
    cites = arm not in ("arm0_parametric", "arm1a_rag")
    current = {p.prompt_sha256 for p in preds}
    score = {
        "n_items": len(items),
        "n_unparseable": sum(1 for p in preds if not p.parsed_ok),
        # Cost covers every call logged in the usage sidecar, including answers later replaced;
        # the truncation count covers only the calls behind the answers scored here.
        "n_usage_rows": len(usage),
        "n_truncated_by_token_budget": sum(
            1 for u in usage if u["finish_reason"] == "length" and u.get("prompt_sha256") in current
        ),
        "list_cost_usd": round(sum(u["list_cost_usd"] or 0 for u in usage), 4),
        "max_tokens": max_tokens,
        "limit_per_family": limit_per_family,
        "model_id": model_id,
        "arm": arm,
        "split": split,
        "seed": seed,
        "prompt_variant": prompt_variant,
        "audit_strict": score_predictions(
            items, preds, "audit_strict", n_bootstrap=1000, score_citations=cites
        ),
        "self_correction": score_predictions(
            items, preds, "self_correction", n_bootstrap=1000, score_citations=cites
        ),
        "symmetric_l1": score_predictions(
            items, preds, "symmetric_l1", n_bootstrap=1000, score_citations=cites
        ),
        "temporal_t7": decompose_temporal_errors(trajectories, {p.task_id: p for p in preds}),
        "null_controls_t7": null_control_flip_metrics(trajectories, {p.task_id: p for p in preds}),
    }
    summary_path = cache_path.with_name(cache_path.stem + "_summary.json")
    summary_path.write_text(json.dumps(score, indent=2) + "\n", encoding="utf-8")
    typer.echo(json.dumps(score["audit_strict"], indent=2))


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
    items = t1_real.sample_items(split, n_per_stratum, seed=seed)
    url, key, headers = resolve_provider(model_id, None, None)
    if not key:
        typer.echo("No API key: set the provider key in .env or CONTABENCH_API_KEY.", err=True)
        raise typer.Exit(code=2)

    def complete(system_prompt: str, user_prompt: str) -> tuple[str, dict]:
        return _call_openai_compat(
            url, key, model_id, user_prompt, seed, 0.0, max_tokens, headers, 6, system_prompt
        )

    safe_model = model_id.replace("/", "_").replace(":", "_")
    cache_path = out_dir / f"{safe_model}_{split}_s{seed}_n{n_per_stratum}.jsonl"
    answers = t1_real.run(items, cache_path, complete, workers=workers)
    summary = {
        "model_id": model_id,
        "split": split,
        "seed": seed,
        "n_per_stratum": n_per_stratum,
        "min_ruling_year": t1_real.MIN_YEAR,
        "n_truncated_by_token_budget": sum(a["finish_reason"] == "length" for a in answers),
        "list_cost_usd": round(sum(a["list_cost_usd"] or 0 for a in answers), 4),
        "strata": t1_real.score(items, answers),
    }
    out_path = cache_path.with_name(cache_path.stem + "_summary.json")
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    typer.echo(json.dumps(summary, indent=2))
