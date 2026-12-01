# Recollection of the qwen pilot rows: blocked, nothing collected

Attempt of 2026-12-01 on `contabench-wave0/recollect-qwen`, based on `contabench-wave0-goldfix-base` at `13035a2`.

- **Plan.** `scripts/recollect_qwen.py --max-calls 30` restricts the plan of `data/manifests/recollection_inventory.json` (state `both`) to the runs whose model id contains `qwen`. The pending rows of those runs equal the planned ones: 10 in the `arm0_parametric` `val_cal` run and 20 in the `arm1b_oracle_statute` `val_cal` run (`dry_run.log`). There is no committed qwen run on `dev` other than T1-Real, which needs no call.
- **Attempt.** `--execute --workers 10` stopped in the first run with `HTTP Error 429: Too Many Requests` after the harness's six attempts (`execute_attempt1.log`).
- **Cause.** The provider answers `GoUsageLimitError`: the weekly usage limit of the OpenCode Go plan is reached, with `retry-after: 490958` seconds (`provider_probe_429.txt`). The key is present and accepted.
- **What was written.** No answer row, no usage row, no summary. The harness writes a row only for a response it received, and none was received; `git status` showed no change under `results/`. No manifest of a collection exists, because there was none.
- **What was not done.** No other model, provider or key was substituted, and no row was produced by an injected completion function.

To finish: once the limit resets or the operator enables extra usage, run on this branch

    uv run python scripts/recollect_qwen.py --max-calls 30 --workers 10 --execute

It repeats the check against the inventory, verifies that the answer file and the usage sidecar are appended to and not rewritten, refuses an appended row without provider provenance, rewrites the two summaries and writes `manifest.json` here. With `--resume` it accepts that some planned rows are already answered. `make replay`, `make manifests`, `make audit-provenance` and the README pilot rows are for the integrator after all three families are collected (`docs/RECOLLECTION.md`, step 4).
