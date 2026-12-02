# Arm harnesses: contracts for Arm 1a, Arm 2 and Arm 3

No model has run in any of these arms. This file states what each harness does; the counts it
refers to are in `data/manifests/arm_harness.json`, written by `make arm-harness` and checked
by `tests/test_arm_harnesses.py` and `tests/test_arm_harness_hardening.py`. Decision records:
`DECISIONS.md` D048, D067.

## Arm 1a: retrieval (`src/contabench/harness/retrieval.py`)

| | |
|---|---|
| Query | the item's `prompt_pt`, whole |
| Pool | every excerpt of `data/statutes/corpus.json`, all families, each once, cut into chunks of whole lines |
| Filter by date | none; repealed and future text is retrievable |
| Shown to the model | locator and text of the top chunks; no rule id |
| Scoring | Okapi BM25 in `Decimal`, fixed precision; ties by chunk id |
| Parameters | `RetrievalConfig`; none tuned |
| Identity | `config_sha256` over the config and the corpus hash |
| Log | `<run>.retrieval.jsonl`, one row per item; recomputed by `contabench replay` |

The retriever never reads `as_of`, the facts, the gold or the proof. Rule ids are used only by
`retrieval_diagnostics`, which counts, with no model, how often a retrieved chunk comes from an
excerpt the corpus lists under one of the item's gold rules. Those counts are low on T6 and T7
and are reported as they are.

## Arm 2: calculator conversation (`tool_loop.py`, `calc_tool.py`)

- User prompt: the Arm 1b prompt, unchanged. System prompt: `ARM2_SYSTEM_PROMPT`.
- Each assistant message is one JSON object: `{"tool": "calc", "expr": "..."}` or the final
  answer. The tool result goes back as a user message, `RESULTADO DA CALCULADORA: {...}`.
- The calculator reads the expression with its own tokenizer and parser (D072; no `ast`, no
  interpreter grammar): decimal literals, `+ - * /`, parentheses, `round_half_up`,
  `round_half_even`, `min`, `max`, `abs`. Nothing is executed. A refusal is
  `{"ok": false, "erro": "<code>"}`, and the order in which codes are decided is in the
  module docstring.
- Each turn records the provider's `reasoning_tokens`, if any, and the flags of
  `token_accounting.TOKEN_FLAGS`; they change no budget and no status.
- Limits: `MAX_TOOL_CALLS` requests per item; `max_tokens` is the completion budget of the
  whole conversation.
- End states (`STATUSES`): `answered`, `unparseable`, `bad_tool_request`,
  `tool_budget_exceeded`, `token_budget_exhausted`. All but the first are scored as unparsed.
- The harness never writes a tool result into the answer.
- The arm name `arm2_code_tool` is a label kept for cache keys and replay. There is no code
  tool and no sandbox (`DECISIONS.md` D059).
- Files: answer rows, `.usage.jsonl` (one row per turn), `.trace.jsonl` (every assistant
  message, the budget offered, tokens used, tool result). Replay re-runs each recorded
  conversation against the current calculator and compares.

## What a hostile pass changed (D067)

- **Parser, every arm.** A repeated key, `NaN` or an infinity, an amount such as `1_000.00`,
  `1e3` or one padded with spaces, a citation list that is not a list of strings and a
  `fields` that is not an object are unparsed. Before, the last of two values won and
  `Decimal` read the amount. In Arm 2 a request with two `expr` keys is not a request.
- **Calculator.** The refusal code no longer changes with the interpreter's warning filter,
  and nothing is printed. Literals are ASCII digits only.
- **Cache.** A cached row of another arm, model, seed or prompt variant stops the run
  (`CachedRowMismatch`). The prompt hash does not cover the model or the seed.
- **Replay.** The scored fields of Arm 0, Arm 1a and Arm 1b rows are re-derived from the
  stored text, as Arm 2 and Arm 3 rows already were. A run on a registered item subset is
  checked on the items of that subset. A sidecar that cannot be read is a replay error.
- **Cost.** When a provider call fails, queued calls are cancelled and answers already
  received are written. Turns of an Arm 2 conversation that raised are written to the usage
  sidecar with `"aborted": true`; `arm_accounting` counts them in `n_aborted_calls` and keeps
  their tokens out of the per-answer sums.
- **Retrieval.** One excerpt text under two locators is refused when the index is built.

Changed since by D072: the calculator has its own grammar and refuses a `#`. Still open: a
completion budget is enforced from the provider's own `completion_tokens`, now flagged where
the report is inconsistent and never recounted; a scripted row
under a real model name differs from a model's only by its null provenance; `list_cost_usd`
is a float sum. See `ISSUES.md` issue 25.

## Arm 3: rule API

`apply_rule_api` replaces the amount with the engine's on `fields.extracted_facts`. Statuses:
`engine_answer`, `not_parsed`, `abstained`, `no_extracted_facts`, `rule_api_error`. In the last
two the amount is empty. Replay recomputes the engine's answer from the stored model text.

## Scripted controls (`controls.py`)

| Policy | Writes | Must score |
|---|---|---|
| `oracle` | gold; in Arm 2 through one tool call; in Arm 3 with `DADOS` as facts | all correct, except Arm 3 on T1 |
| `copy_dados` | `DADOS` as facts, amount zero | Arm 3: gold wherever a rule API exists |
| `prose_wrapped` | gold after a sentence of prose | unparsed |
| `malformed` | not JSON | unparsed |
| `tool_spam` (Arm 2) | requests without end | `tool_budget_exceeded` |
| `tool_code` (Arm 2) | Python that is not arithmetic, then gold | every request refused, answer correct |

The policies read the gold. Their counts check the harness and are not results about a model.

## Run it

```bash
make arm-harness    # rewrite data/manifests/arm_harness.json; no model call
PYTHONPATH=src .venv/bin/pytest -q tests/test_arm_harnesses.py
```
