# contabench — orientation for agents

**Bi-temporal executable Brazilian tax benchmark:** law-as-code oracles (`as_of` 2025–2033) whose CBS/IBS/Imposto Seletivo arithmetic is differential-fuzzed against Receita Federal's MIT-licensed `calculadora-rtc-regime-regular`, scored under statutory asymmetric fiscal penalties (Lei 9.430/1996 art. 44) and value-aware selective prediction.

Strictly complementary to sibling repo `../malha` (which owns 2025 static-law `lucro_real` SPED ECD/EFD-Contribuições auditing).

`README.md` is the argument. `CONTRACTS.md` is the frozen specification — schemas, bi-temporal DSL, statutory loss profiles, 5-arm ladder, splits, and guards. `PRE-REGISTRATION.md` (tagged `prereg-v1`) fixes the confirmatory hypotheses and decision rules; frozen text is never edited.

## Verify in 60 seconds (no GPU, no API key)

```bash
uv sync --extra dev && make validate
uv run contabench generate --split dev --seed 42 --out /tmp/cb_dev
uv run contabench baselines --split dev --seed 42
```

`make validate` = lint + tests + leak-probe (decision-content overlap) + gold-check + replay + privacy-gate + check-no-tbd + claims gate. It is the exit condition, and CI (`.github/workflows/validate.yml`) runs it on a clean checkout.

## Rules that bite

1. **Read `CONTRACTS.md` before editing.** Cross module boundaries only through shared Pydantic schemas in `src/contabench/schema.py`.
2. **Frozen text is never edited.** After `prereg-v1`, any change is a dated `DECISIONS.md` entry with a reversal clause; affected analyses are labeled exploratory.
3. **No transcribed numbers.** Every number in `README.md` or `paper/` comes from `MEASUREMENT_CARD.json` (generated from committed `results/*.json`), enforced by `tests/test_claims.py`.
4. **Report the floor.** `stale_law`, `majority_class`, `tfidf_nn`, `always_abstain`, `never_abstain`, `flag_everything`, and `schema_only` are first-class arms. Keep unflattering numbers in `README.md`.
5. **Provisional future rates are never hardcoded as law.** Post-2026 Senate reference rates are passed explicitly via versioned `RateSchedule` blocks (both official baseline estimates and synthetic counterfactual schedules).
6. **Money is `Decimal`, exact to centavos (`0.01`).** Never use binary floats inside statutory tax calculators. CBS/IBS/IS use `q_fiscal` / `q_aliq_pp` (RFB policy, D004); do not swap them for `q_brl`.
13. **Statute text is built, not typed.** `data/statutes/corpus.json` comes from `scripts/build_statute_corpus.py`; never edit an excerpt by hand. A new rule in the registry needs a locator there or an entry in `MISSING`, and a place in `FAMILY_RULES` (`tests/test_statute_corpus.py`). Changing a prompt or context invalidates cached answers by design.
12. **Prompt contract.** Every engine input is in the prompt's `DADOS` block and the scalar target is declared in `ALVO` (`tests/test_prompt_contract.py`). Never put the subtask or difficulty label in a prompt.
11. **Touching `schema.py`, `rules/transition.py`, `rules/tables.py` or `validators/rfb_diff_fuzz.py` invalidates the RFB receipt.** Run `scripts/run_rfb_regular.sh` then `make diff-fuzz-live` and commit the new receipt; `make validate` fails otherwise. `make diff-fuzz-offline` checks internal invariants only and is not evidence of agreement with RFB.
7. **Determinism.** Explicit `--seed` everywhere; identical seed yields byte-identical task JSONL and Proof-DAGs (`tests/test_determinism.py`).
8. **Clean room.** Public and synthetic data only. Synthetic CNPJs pass check-digit validation and sit in the reserved `99.xxx.xxx` block (matching `malha`). Never import private client invoices.
9. **Strict parsing.** Unparseable model outputs are scored as wrong/empty; never silently repair malformed JSON.
14. **Manifests follow the code.** Any change under `src/contabench`, to a data file it reads, or to `uv.lock` requires `make manifests` (`data/manifests/gold_hashes.json`, `data/manifests/replay_receipt.json`). A moved gold hash needs a `DECISIONS.md` entry naming the families. `make replay` never calls a model; a result file it cannot rebuild from committed rows is not committed (`CONTRACTS.md` §8, D026).
10. **Check `git ls-files`, not `ls`.** Author email is repo-local (`48462974+caiotheodoro@users.noreply.github.com`); no AI attribution lines.

## Where things are

| Question | File |
|---|---|
| Core Pydantic schemas & Proof-DAGs | `src/contabench/schema.py` |
| Bi-temporal law-as-code rule engine | `src/contabench/rules/` |
| RFB differential fuzzer & CPA audit pack | `src/contabench/validators/` |
| Seeded task generators (T1–T7; Anchor A suspended, D006) | `src/contabench/generators/` |
| Statutory asymmetric fiscal loss & selective prediction | `src/contabench/eval/loss.py` |
| Calibration (`val_cal`) & Chow escalation | `src/contabench/calibration/` |
| 5-arm runner & floor baselines | `src/contabench/harness/` |
| Leak probe (decision-content overlap; MinHash reported) | `src/contabench/audit/` |
| Frozen hypotheses & guards | `PRE-REGISTRATION.md` |
| Verified public data & RFB hashes | `DATA_SOURCES.md` |
