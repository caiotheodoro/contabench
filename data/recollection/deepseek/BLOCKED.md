# Recollection of the deepseek pilot rows: blocked, nothing collected

Status on 2026-12-01: **blocked by the provider's weekly usage limit. No answer was collected, no row was appended, no summary was rewritten.** `results/` is byte-identical to `13035a2` (`contabench-wave0-goldfix-base`).

## What was to be collected

`opencode-go/deepseek-v4.1-flash`, `dev` and `val_cal`, the rows `data/manifests/recollection_inventory.json` lists as `recollect` in state `both`: 180 calls in 12 runs (the T2 rows of every run, and the T6 rows of the `arm1b_oracle_statute` runs). The per-run commands and the pending task ids of the first run are in `execution.log` and `manifest.json`. `test_frozen` and seed 999 were not touched; the driver refuses them.

## What happened

1. `make recollection-check STATE=both` passed on this tree: 240 pending rows, equal to the inventory's, engine `11df9cb50c10`.
2. `OPENCODE_API_KEY` was present in the environment (tested for presence, never printed). `GET https://opencode.ai/zen/v1/models` with it returned 200 and lists `deepseek-v4.1-flash`.
3. `collect_family.py --family deepseek --max-calls 180` (dry run) printed the 12 commands; then the same with `--execute --workers 20`.
4. The first run (`arm0_parametric`, `dev`, 10 pending) ended after the harness's six transport attempts with `HTTP Error 429: Too Many Requests`. Rows appended: 0. The answer file and the usage sidecar have the same SHA-256 before and after (`manifest.json`).
5. One diagnostic request (`max_tokens` 1, content `ping`, not a benchmark item) was sent to read the error body the harness does not keep. The provider answered 429 with `GoUsageLimitError`, `limitName: weekly`, `retry-after: 490724` seconds, message "OpenCode Go usage limit reached (weekly, resets in 5d 16h)". The response is in `provider_429.json` with the workspace id redacted. An earlier diagnostic request with the model name written without the `opencode-go/` prefix was routed to pay-as-you-go and returned 402 "Insufficient balance"; that route is not the one the pilot used and was not pursued.
6. The driver was then stopped by hand while the second run was in its retries. That run has no entry with an end time in `manifest.json` and appended nothing (`git status` shows no change under `results/`).

## What was not done, on purpose

- No other model, alias, provider route or key was substituted. `deepseek-v4.1-flash-free` and the pay-as-you-go route are different routes from the one the committed pilot rows came from.
- No row, sidecar row or summary was written by hand.
- `scripts/recollection.py`, the inventory, `README.md`, `DECISIONS.md` and every gate are unchanged.

## To resume

When the weekly limit has reset (about 2026-12-07, from the `retry-after` above) or the operator enables extra usage on the workspace:

    PYTHONPATH=src:scripts python data/recollection/deepseek/collect_family.py \
        --family deepseek --max-calls 180 --execute --workers 20

The driver appends a new pass to `manifest.json` and lines to `execution.log`. It writes each run's summary as the harness computes it; the README pilot rows and `make manifests` are the integrator's step 4 in `docs/RECOLLECTION.md`. With 20 workers the provider may also rate-limit; a lower `--workers` is safer, and `--resume` continues a run that was cut.

The driver has only been exercised here up to the first provider refusal. Its checks after a successful run (append-only, appended rows equal the pending rows, provenance present on each) have not run against real answers.
