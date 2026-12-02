# Arm harnesses: contracts for Arm 1a, Arm 2 and Arm 3

No model has run in any of these arms. This file states what each harness does; the counts it
refers to are in `data/manifests/arm_harness.json`, written by `make arm-harness` and checked
by `tests/test_arm_harnesses.py`. Decision record: `DECISIONS.md` D048.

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
- The calculator parses the expression with `ast` and walks it by hand: decimal literals,
  `+ - * /`, parentheses, `round_half_up`, `round_half_even`, `min`, `max`, `abs`. Nothing is
  executed. A refusal is `{"ok": false, "erro": "<code>"}`.
- Limits: `MAX_TOOL_CALLS` requests per item; `max_tokens` is the completion budget of the
  whole conversation.
- End states (`STATUSES`): `answered`, `unparseable`, `bad_tool_request`,
  `tool_budget_exceeded`, `token_budget_exhausted`. All but the first are scored as unparsed.
- The harness never writes a tool result into the answer.
- The arm name `arm2_code_tool` is a label kept for cache keys and replay. There is no code
  tool and no sandbox (`DECISIONS.md` D058).
- Files: answer rows, `.usage.jsonl` (one row per turn), `.trace.jsonl` (every assistant
  message, the budget offered, tokens used, tool result). Replay re-runs each recorded
  conversation against the current calculator and compares.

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
