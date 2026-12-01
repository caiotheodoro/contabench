# glm recollection: blocked by the provider's usage limit; no answer collected

Date: 2026-12-01. Branch `contabench-wave0/recollect-glm`, on `contabench-wave0-goldfix-base` at `13035a2`.

- **Planned** (`01_dry_run.log`; `data/manifests/recollection_inventory.json`, state `both`): the two committed glm runs with pending rows, both on `val_cal`. glm has no model-arm run on `dev`, and its T1-Real `dev` run has no pending row.
- **Attempted** (`02_execute.log`): `collect_glm.py --max-calls 30 --execute --workers 4`, with `OPENCODE_API_KEY` present in the environment. The first run stopped with `API call failed after 6 attempts: HTTP Error 429: Too Many Requests` and appended no row. The second run was failing the same way when the process was interrupted by hand (the `KeyboardInterrupt` in the log); it appended no row either. No `collection_manifest.json` was written because the process did not reach that line.
- **Cause** (`03_provider_probe.log`): one request outside the harness returned HTTP 429 with `GoUsageLimitError`, weekly limit; the reset time the provider stated is in the log. The same request was made once before, during the run, with the same answer and was not saved. Neither is a pilot call and neither produced an answer. The workspace id is redacted in the log.
- **State of the tree:** nothing under `results/` changed against the base (`git diff --stat` is empty there). No row, usage row or summary was written, substituted or re-scored. `make replay` still fails on the glm summaries as D041 describes.
- **To finish:** when the limit resets or the operator enables more usage, run the two commands of `01_dry_run.log` through `collect_glm.py --max-calls 30 --execute` (or `scripts/recollection.py collect` for all families), then steps 4 and 5 of `docs/RECOLLECTION.md`.

`collect_glm.py` is the exact driver used. It applies the rules of `scripts/recollection.py collect` to the runs of one model family and has no test of its own.
