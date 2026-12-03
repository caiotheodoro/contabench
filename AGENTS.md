# contabench — orientation for agents

**Bi-temporal executable Brazilian tax benchmark:** law-as-code oracles (`as_of` 2025–2033) whose CBS/IBS/Imposto Seletivo arithmetic is differential-fuzzed against Receita Federal's MIT-licensed `calculadora-rtc-regime-regular`, scored under statutory asymmetric fiscal penalties (Lei 9.430/1996 art. 44) and value-aware selective prediction.

Strictly complementary to sibling repo `../malha` (which owns 2025 static-law `lucro_real` SPED ECD/EFD-Contribuições auditing).

`README.md` is the argument. `CONTRACTS.md` is the specification — schemas, bi-temporal DSL, statutory loss profiles, 5-arm ladder, splits, and guards; a change to it is a dated `DECISIONS.md` entry. `PRE-REGISTRATION.md` is a draft and is not tagged: the tag `prereg-v1` does not exist, and no committed result is on `test_frozen`. It states the confirmatory hypotheses and decision rules that the tag will freeze; once tagged, frozen text is never edited.

## Verify in 60 seconds (no GPU, no API key)

```bash
uv sync --extra dev && make validate
uv run contabench generate --split dev --seed 42 --out /tmp/cb_dev
uv run contabench baselines --split dev --seed 42
```

`make validate` = `lint` + `test` + `leak-probe-check` + `gold-check` + `review-pack-check` + `replay` + `diff-fuzz-offline` + `privacy-gate` + `check-no-tbd`. It is the exit condition, and CI (`.github/workflows/validate.yml`) runs it on a clean checkout. There is no separate claims target: the claims gate is `tests/test_claims.py` and runs inside `test`. `leak-probe-check` builds no `test_frozen` item (`DECISIONS.md` D058): it holds `data/manifests/leak_probe.json` to the access recorded in `data/manifests/leak_probe_access.json`, prints whether that evidence is `current` or `stale`, and gates decision-content overlap between `dev` and `val_cal`. `gold-check` compares the engine fingerprint and the dev/val_cal gold hashes with `data/manifests/gold_hashes.json`. `review-pack-check` rebuilds the blinded review pack and compares bytes (it holds no reviewer answer). `replay` rebuilds every committed result artifact from committed raw rows without calling a model. `diff-fuzz-offline` checks internal invariants only.

## Rules that bite

1. **Read `CONTRACTS.md` before editing.** Cross module boundaries only through shared Pydantic schemas in `src/contabench/schema.py`.
2. **Frozen text is never edited.** Nothing is tagged yet. Until `prereg-v1` exists, a change to `PRE-REGISTRATION.md` or `CONTRACTS.md` still gets a dated `DECISIONS.md` entry with a reversal clause. After the tag, the pre-registration is not edited at all, and affected analyses are labeled exploratory.
3. **No transcribed numbers.** A number in `README.md` comes from a committed artifact. `tests/test_claims.py` gates four blocks: the floor table against `MEASUREMENT_CARD.json` (built from `results/dev_baselines.json`), the RFB fuzz section against `data/manifests/rfb_diff_fuzz_receipt.json`, and the pilot and T1-Real rows against the summaries under `results/`. The model-arm pilot is withdrawn (D043, `data/manifests/pilot_withdrawal.json`): no model-run summary is under results, so the README carries no model-arm row, and the gate fails if one appears without a summary. The floor and T1-Real tables are compared cell by cell in both directions, and `tests/test_readme_figures.py` ties the sentences that quote a manifest count to that manifest and fails if any gated number changed by one digit goes unnoticed (D044). The Number-Only Floor block is written by `scripts/number_only_readme.py` from `results/number_only_floor.json` and held by `tests/test_number_only_floor.py` (D078). README numbers outside those spans (statute and decision numbers, dates, the token budget) are not gated. `paper/` is a scaffold, not a paper (`docs/PAPER.md`, D084): a hand-written source there carries no number, a value is printed with a macro that `scripts/paper.py` renders from an artifact named in `data/paper/paper_values.json`, and `tests/test_paper.py` fails on a typed number, a placeholder, a stale generated file, a value read from the withdrawn pilot or the held-out split, or a missing floor table or status block. That check is the scaffold gate; the submission gate (`make paper-submission-check`, D100) is separate, is not a step of `validate`, and fails today. After a change to an artifact the paper reads, run `make paper-infra`.
4. **Report the floor.** `oracle_engine`, `stale_law`, `schema_only`, `flag_everything`, `always_abstain`, and `zero_tax_floor` are the arms `src/contabench/harness/floors.py` implements, and all are first-class. `majority_class` and `never_abstain` are named in `CONTRACTS.md` and not implemented as arms. The number-only floor and its controls (`src/contabench/harness/number_only.py`, `results/number_only_floor.json`, D078) price the item number a prompt prints (issue 26); they need a second split and are reported beside the card, not in it. Keep unflattering numbers in `README.md`.
5. **Provisional future rates are never hardcoded as law.** Post-2026 Senate reference rates are passed explicitly via versioned `RateSchedule` blocks (both official baseline estimates and synthetic counterfactual schedules). One number is outside the schedule: the 2029–2032 IBS factor is fixed in `src/contabench/rules/transition.py` and is declared in `CONTRACTS.md` "Conventions That Are Not Law", with the assumption that CBS and IBS stay out of the ICMS and ISS base. Do not describe either as law.
6. **Money is `Decimal`, exact to centavos (`0.01`).** Never use binary floats inside statutory tax calculators. CBS/IBS/IS use `q_fiscal` / `q_aliq_pp` (RFB policy, D004); do not swap them for `q_brl`.
7. **Determinism.** Explicit `--seed` everywhere; identical seed yields byte-identical serialized task items, Proof-DAGs included, and trajectories (`tests/test_determinism_and_leakage.py`).
8. **Clean room.** Public and synthetic data only. Synthetic CNPJs pass check-digit validation and sit in the reserved `99.xxx.xxx` block (matching `malha`). Never import private client invoices.
9. **Strict parsing.** Unparseable model outputs are scored as wrong/empty; never silently repair malformed JSON.
10. **Check `git ls-files`, not `ls`.** Set the author email repo-locally (`48462974+caiotheodoro@users.noreply.github.com`); no AI attribution lines.
11. **Touching `schema.py`, `rules/transition.py`, `rules/tables.py` or `validators/rfb_diff_fuzz.py` invalidates the RFB receipt.** Run `scripts/run_rfb_regular.sh` then `make diff-fuzz-live` and commit the new receipt; `make validate` fails otherwise. `make diff-fuzz-offline` checks internal invariants only and is not evidence of agreement with RFB.
12. **Prompt contract.** Every engine input is in the prompt's `DADOS` block and the scalar target is declared in `ALVO` (`tests/test_prompt_contract.py`). Never put the subtask or difficulty label in a prompt.
13. **Statute text is built, not typed.** `data/statutes/corpus.json` comes from `scripts/build_statute_corpus.py`; never edit an excerpt by hand. The raw SHA-256 of a Planalto page never repeats (per-request F5 token); compare a fetch with `data/manifests/planalto_source_hashes.json`, or with `data/manifests/planalto_tipi_source_hashes.json` for the pages `scripts/verify_ipi_tipi.py` reads (`make planalto-hash-check`, D061, D080). The pages are committed without the token under `data/planalto_archive/`; after a page or the corpus is rebuilt, run `make planalto-archive` from the raw caches, and never put a raw fetch there (D097). The sources that are not Planalto pages are under `data/source_archive/` in the form `data/manifests/source_archive.json` states for each (the SIJUT acts as fetched; the text extracted from a PDF or Word file; the rows of the TIPI spreadsheet); after one of them or the corpus is rebuilt, run `make source-archive` from the raw caches, and never commit the PDF, Word or spreadsheet file itself (D103). A new rule in the registry needs a locator there or an entry in `MISSING`, and a place in `FAMILY_RULES` (`tests/test_statute_corpus.py`). Changing a prompt or context invalidates cached answers by design.
14. **Manifests follow the code.** Any change under `src/contabench`, to a data file it reads, or to `uv.lock` requires `make manifests` (`data/manifests/gold_hashes.json`, `data/manifests/replay_receipt.json`). A moved gold hash needs a `DECISIONS.md` entry naming the families. `make replay` never calls a model; a result file it cannot rebuild from committed rows is not committed (`CONTRACTS.md` §8, D026).
15. **`test_frozen` is not built without a decision entry.** `generate_full_split` refuses the split unless `contabench.frozen.authorize` finds an authorization line in the `DECISIONS.md` entry named (D058). `make leak-probe DECISION=D0NN` is the only probe of the split and appends an access record; never edit `data/manifests/leak_probe.json` or the access log by hand, and never run the probe to refresh stale evidence on your own. The line grants only as a line of its own, can be withdrawn, and authorizes one probe; `make leak-probe-preflight` says why a probe would be refused without building the split (D076, `docs/LEAK_PROBE_OPERATOR_PACKET.md`). A grant is also read on the page: a comment, an indented line, a label other than `**Access:**` or a line joined to the text around it grants nothing, and a withdrawal withdraws in all of them (D094). Every family generator in `generators/suite.py` refuses the split as its first statement and passes `frozen_access` down; a new generator, or a new file that hands an access to one, goes on the lists of `src/contabench/audit/frozen_guards.py` in a decision entry, and `make frozen-guard-controls` is rerun (D095).

## Where things are

| Question | File |
|---|---|
| Core Pydantic schemas & Proof-DAGs | `src/contabench/schema.py` |
| Bi-temporal law-as-code rule engine | `src/contabench/rules/` |
| RFB differential fuzzer; blinded review pack, scorer & error bound | `src/contabench/validators/`, `docs/REVIEW_PROTOCOL.md` |
| Seeded task generators (T1–T7; Anchor A suspended, D006) | `src/contabench/generators/` |
| Statutory asymmetric fiscal loss & selective prediction | `src/contabench/eval/loss.py` |
| Calibration (`val_cal`) & Chow escalation | `src/contabench/calibration/` |
| 5-arm runner & floor baselines | `src/contabench/harness/` |
| Arm 1a retrieval, Arm 2 calculator conversation, scripted controls | `docs/ARMS.md`, `data/manifests/arm_harness.json` |
| Benchmark conventions that are not law | `CONTRACTS.md` §3 |
| Leak probe (decision-content overlap; MinHash reported) | `src/contabench/audit/` |
| Draft hypotheses & guards (untagged) | `PRE-REGISTRATION.md` |
| Public data sources, hashes, and downloads still pending | `DATA_SOURCES.md` |
| Hosted CI runs observed, per commit, with their logs | `data/manifests/ci_receipt.json`, `scripts/ci_receipt.py` |
| Paper scaffold, its value specification and its gate | `paper/`, `data/paper/paper_values.json`, `scripts/paper.py`, `docs/PAPER.md` |
| Named defects: gate lists, the neutral-edit check and the full-rerun protocol (D090) | `scripts/named_defects.py`, `docs/NAMED_DEFECTS_RERUN.md`, `tests/test_named_defect_gates.py` |
| Decisions and their reversal clauses | `DECISIONS.md` |
| Candidate prompt frames compared with the tree's, no prompt changed (D082) | `docs/PROMPT_FRAME_SHADOW.md`, `scripts/prompt_frame_shadow.py` |
| The two strict-parsing choices left to the operator, under every policy (D096) | `docs/STRICT_JSON_OPERATOR_PACKET.md`, `scripts/strict_json_decision_packages.py` |
| What the number-only floor supports for issue 26, options and what a registration must fix; decides nothing (D098) | `docs/NUMBER_ONLY_POSITIONING.md`, `scripts/number_only_positioning.py` |
| H4 reading choices: the matrix, the signoff packet, the unsigned record and its gate (D081, D099) | `data/manifests/h4_sensitivity_matrix.json`, `docs/H4_SIGNOFF_PACKET.md`, `data/manifests/h4_signoff.json`, `scripts/h4_signoff.py` |
| Sources that are not Planalto pages, as committed bytes, and one live comparison | `data/source_archive/`, `data/manifests/source_archive.json`, `scripts/source_archive.py` |
| Open issues and what closes each | `ISSUES.md` |
