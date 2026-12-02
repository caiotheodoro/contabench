# Blinded professional review: protocol

**Status: designed, not run.** No reviewer is engaged, no answer exists, and nothing in this repository is evidence from a professional review. This file says what will be done so that the rule for the result is fixed before the result. The contract is `CONTRACTS.md` §10; the decision is the `DECISIONS.md` entry "Blinded Review Pack Rebuilt on the Hashed Dev Split".

Numbers are not written here. They are in `data/manifests/review_pack/manifest.json`, which `make review-pack` writes and `make review-pack-check` compares with a fresh build.

## What is asked

Whether the gold is right, for every field a score reads, outside the arithmetic the Receita Federal calculator already checks. Two professionals (CRC accountant or tax attorney) each answer every item without seeing the gold, the other reviewer, or any label that says what kind of item it is.

## Files

| File | Sent to a reviewer | What it is |
|---|---|---|
| `data/manifests/review_pack/items.jsonl` | yes, as the kit | `review_id`, date, the prompt a model is shown, the fields to answer |
| `data/manifests/review_pack/key.jsonl` | no | `review_id` → `task_id`, family, part, rules cited, hash of the item's gold |
| `data/manifests/review_pack/manifest.json` | no | population hashes, sample, gate, error-bound design, field formats, coverage, each reviewer's order |
| `data/manifests/review_pack/COVERAGE.md` | no | the coverage tables, rendered |
| `docs/review/INSTRUCOES_REVISOR.md` | yes | instructions, in Portuguese |
| `data/review/responses/*.json` | (does not exist) | one file per reviewer, when there is one |
| `data/review/adjudication.json` | (does not exist) | verdicts on open items |
| `data/review/report.json` | (does not exist) | what `make review-score` writes |

## Steps

1. **Build.** `make review-pack`. The population is `dev` as hashed in `data/manifests/gold_hashes.json`. Commit the pack.
2. **Kit.** `make review-kit REVIEWER=A OUT=<dir>` and the same for `B`, from that commit. Each kit has the instructions, `caderno.md` (items in that reviewer's order), `respostas.json` (the empty response file) and a small manifest of hashes. Send the kit directory and nothing else.
3. **Blind pass.** Each reviewer fills `respostas.json` alone. Questions about content are written into the item as an objection, not asked.
4. **Format check.** `contabench review-check <file>` reads no gold. It lists every format problem; the reviewer corrects the file. The operator does not edit a reviewer's file.
5. **Fix the answers.** Commit both files under `data/review/responses/`. From here they do not change: the next step shows the gold.
6. **Worksheet.** `make review-score RESPONSES="data/review/responses/A.json data/review/responses/B.json" TEMPLATE=data/review/adjudication.json` writes the open items with gold, proof rules and both answers, and the SHA-256 of each response file.
7. **Resolution.** For each open item the reviewers, now unblinded, record a verdict (`gold_right`, `gold_wrong` with the wrong fields, or `item_defective`), a rationale, a legal basis, and the number of a `DECISIONS.md` entry. One entry may cover many items; it must exist. An item left without a verdict stays a gold error. A convention a reviewer answered `discordo` is resolved the same way (`convention_stands` or `convention_changed`).
8. **Report.** `make review-score RESPONSES=... ADJUDICATION=data/review/adjudication.json OUT=data/review/report.json`. The command exits non-zero while the gate is closed.
9. **After.** A `gold_wrong` verdict is a gold fix under the usual rule (decision entry naming the families, `make manifests`). The fix changes the population hashes, so the pack is rebuilt; the first report stays committed and is reported beside any second review. It is never rescored against corrected gold.

## What counts as a gold error

An item counts as an error unless one of these holds:

- both reviewers examined it blind, answered every field in agreement with gold, and neither objected; or
- both reviewers examined it blind, it was open, and the adjudication says `gold_right` with a decision entry.

So these are errors: an item one reviewer skipped, whatever the other said; an open item nobody adjudicated; `gold_wrong`; `item_defective`. Agreement is within the scoring tolerance for amounts and exact for everything else, by the functions the model scorer uses.

Per-field counts: under `gold_wrong`, the fields the verdict names; for an unadjudicated item, the fields in dispute; for a defective or unreviewed item, all its fields.

## The bound

The gate is on the random part only. Let `n` be its size and `k` its errors. The reported bound is the one-sided Clopper–Pearson upper limit at the registered confidence: the smallest rate, on a grid of one millionth, at which seeing `k` or fewer errors in `n` has probability at most one minus the confidence. `validators/error_bound.py` computes it with integers and rounds up.

The random part is stratified by family in proportion to the population, without replacement. The quantity bounded is the mean of the per-family error rates weighted by each family's share of the sample; with proportional allocation it differs from the population rate only by rounding of the allocation. The pooled binomial bound is used for it. That is conservative for sampling without replacement (the hypergeometric count is less dispersed than the binomial), and for unequal per-family rates by Hoeffding (1956) whenever `k ≤ n × bound − 1`; the report states for each bound whether that condition holds (`mixture_reading_conservative`).

`manifest.json` → `error_bound_design` gives, before any answer: the bound at each small `k` for the pooled sample and for each family's share, the largest `k` under each target, and the sample a target needs at zero and at one error. Read it before engaging reviewers. It shows that the registered gate leaves no room for a single gold error in the random part, and that no family's share, T7's included, is large enough for a bound on that family alone to be under the registered value. A per-family gate is not registered; if the operator wants one for T7, the T7 sample has to grow first, and that is a decision entry made before any answer.

The coverage part gets counts and no bound: its items were chosen because they are rare.

## Coverage

`COVERAGE.md` and `manifest.json` → `coverage` list, for the population, the random part and the whole pack: items by family; by family and rule the proof cites (with the rule's status); by family and reviewed field (with how many distinct gold values and how many non-zero amounts); by family, field and gold class; by family and year, subtask and difficulty. `cells_below_minimum` must be empty. Two lists say what the review does not reach: rules `FAMILY_RULES` names for a family that no population item cites, and gold fields no score reads.

## Convention questions

Each reviewer is asked the two T6/T7 conventions of `CONTRACTS.md` §3 directly: whether CBS and IBS stay out of the ICMS and ISS base in 2026–2032, and whether any norm in force fixes the 2029–2032 IBS rate otherwise than the benchmark assumes. On items, a reviewer answers under the stated assumption and objects with `convention_contradicts_law`, so a disputed premise is not counted as arithmetic.

## What this cannot show

- Nothing about `test_frozen` directly; it is never generated for review.
- Nothing about rules or gold values that do not occur in `dev`.
- Not that the reviewers were blind to the repository; they are asked, and attest.
- Not independence of a shared misreading: two reviewers and the engine can agree and be wrong.
- Not correctness of prompts as measurement instruments beyond what a reviewer objects to.

## Tests

`tests/test_review_pack.py` checks the bound against exact binomial sums, rebuilds the pack and compares bytes, checks population hashes against `gold_hashes.json`, blinding, the permutations, coverage minimums, that every gold value fits its response format, strict parsing, the counting rules, and that no report is committed without answers. Its reviewer files are written by a scripted fixture in a temporary directory and are labelled so; a report from them says `not_a_professional_review`.
