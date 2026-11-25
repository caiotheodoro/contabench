"""contabench CLI: generate, leak-probe, diff-fuzz, cpa-pack, baselines, and measurement card."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Literal

import typer

from contabench.audit.contamination import run_leak_probe
from contabench.eval.loss import FISCAL_PROFILES, decompose_temporal_errors, score_predictions
from contabench.generators.suite import SPLIT_SEEDS, generate_full_split
from contabench.harness.floors import run_floor_arm
from contabench.validators.cpa_audit_pack import export_blinded_cpa_packet
from contabench.validators.rfb_diff_fuzz import run_diff_fuzz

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
    regular_url: str = typer.Option("http://localhost:8080"),
) -> None:
    """Run offline statutory invariant fuzzing or live RFB calculator differential fuzzing."""
    report = run_diff_fuzz(mode=mode, n=n, seed=seed, regular_url=regular_url)
    typer.echo(json.dumps(report, indent=2))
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
        results["arms"][arm] = {"profiles": profiles_out, "temporal_t7": temporal}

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
