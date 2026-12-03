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
| `data/manifests/review_pack/randomization_audit.json` | no | each reviewer's order against 1000 reference permutations; how the random part falls into clusters |
| `data/manifests/review_pack/kits.json` | no | SHA-256 of every file of each reviewer's kit and of the kit archive |
| `data/manifests/review_dry_run.json` | no | negative controls of the workflow on scripted files; not a review |
| `docs/review/INSTRUCOES_REVISOR.md` | yes | instructions, in Portuguese |
| `data/review/responses/*.json` | (does not exist) | one file per reviewer, when there is one |
| `data/review/adjudication.json` | (does not exist) | verdicts on open items |
| `data/review/import_receipt.json` | (does not exist) | hashes of the response files as taken in; rebuilt from them |
| `data/review/report.json` | (does not exist) | what `make review-score` writes |
| `data/review/rounds/<n>/` | (does not exist) | a finished round and the pack it answered, with a checksum list, kept after a gold fix |

## Steps

1. **Build.** `make review-pack`. The population is `dev` as hashed in `data/manifests/gold_hashes.json`. Commit the pack.
2. **Kit.** `make review-kit REVIEWER=A OUT=<new dir>` and the same for `B`, from that commit. Each kit has the instructions, `caderno.md` (items in that reviewer's order), `respostas.json` (the empty response file), `kit_manifest.json` and `SHA256SUMS`. The command also writes `kit_revisor_<slot>.zip` beside the directory: the same files, stored, with one fixed date, so its bytes depend on the files only. Its SHA-256 is in `kits.json`. Send the archive and nothing else, and record which commit it came from. `make review-kit-verify REVIEWER=A KIT=<dir>` compares any kit directory with the kit the current tree builds, byte for byte; given the archive instead (`KIT=<file>.zip`), it compares the archive's bytes, so the same files under another date, compressed, with a comment or with an entry stored twice are not the kit (D079). A reviewer can run `sha256sum -c SHA256SUMS`.
3. **Blind pass.** Each reviewer fills `respostas.json` alone. Questions about content are written into the item as an objection, not asked.
4. **Format check.** `contabench review-check <file>` reads no gold. It runs the checks of the next step and lists every problem; the reviewer corrects the file. The operator does not edit a reviewer's file.
5. **Fix the answers.** `make review-import RESPONSE=<file>` for each reviewer, then commit `data/review/`. The command reads no gold. It refuses a file that is not UTF-8 without BOM, fails the strict format, lists the items in another order than that slot's kit, declares anything but `professional`, carries a pseudonym shaped like an e-mail address or a registration number, repeats another slot's pseudonym, or arrives after the worksheet or the report exists. Since D079 pseudonyms are compared without case, character width or spacing; a pseudonym that is a long number once its separators are removed (a formatted CPF, a telephone number) is refused; and so is a file in which any free text (an objection, a legal basis, a note, the basis of a convention answer) carries an e-mail address, a CRC or OAB registration number or a number written as a CPF. A statute citation with numbers is not one of these. A name written out as a pseudonym is not detected; the operator reads the pseudonym before committing the file. It copies the accepted bytes unchanged to `data/review/responses/<slot>.json`, never over an existing file, and rewrites `import_receipt.json`. From here the answers do not change: the next step shows the gold. `make review-status` says which step the files are at and reports a response that no longer matches the receipt.
6. **Worksheet.** `make review-score RESPONSES="data/review/responses/A.json data/review/responses/B.json" TEMPLATE=data/review/adjudication.json` writes the open items with gold, proof rules and both answers, and the SHA-256 of each response file. Each item also has an empty `reviewer_positions` entry per reviewer.
7. **Resolution.** For each open item the reviewers, now unblinded, record a verdict (`gold_right`, `gold_wrong` with the wrong fields, or `item_defective`), each reviewer's own position in `reviewer_positions` (one of the same three words), a rationale, a legal basis, and the number of a `DECISIONS.md` entry. One entry may cover many items; it must exist. `adjudicators` names, by pseudonym, who gave the verdicts. Only those keys are filled in: the scorer rebuilds the worksheet from the response files and refuses a file in which the gold shown, a reviewer's answer, the proof rules or the list of items differ from what it wrote. An item left without a verdict stays a gold error. A `gold_right` verdict clears an item only when every reviewer's position is `gold_right`; otherwise the outcome is `reviewers_split_after_unblinding` and the item stays a gold error, because who decides a split is not registered (`ISSUES.md` issue 1). A convention a reviewer answered `discordo` is resolved the same way (`convention_stands` or `convention_changed`). The `DECISIONS.md` entry must be named by the number in its own heading; a heading that only mentions the number is another entry. An adjudicator's pseudonym and the rationale and legal basis are held to the identifier rules of step 5, and one adjudicator named twice in another case or spacing is refused (D079).
8. **Report.** `make review-score RESPONSES=... ADJUDICATION=data/review/adjudication.json OUT=data/review/report.json`. The command exits non-zero while the gate is closed. The scorer reads the content rules of step 5 again on the files it is given (`intake` in the report; gate check `every_response_is_in_kit_order_and_carries_no_identifier`), so a file that reached it by another road than the import is held to the same rules: the report is still written, with the gate closed.
9. **After.** A `gold_wrong` or `item_defective` verdict is listed in the report under `gold_fixes_owed` and is a gold fix under the usual rule (decision entry naming the families, `make manifests`). The fix changes the population hashes, so the pack is rebuilt. Before the fix, in its own commit, `contabench review-archive-round --tree-commit <commit of the report>` moves the responses, receipt, adjudication, report and the pack they answered to `data/review/rounds/<n>/` with a `SHA256SUMS`; `make review-status` checks every archived round against its list. The first report is reported beside any second review. It is never rescored against corrected gold.

## What counts as a gold error

An item counts as an error unless one of these holds:

- both reviewers examined it blind, answered every field in agreement with gold, and neither objected; or
- both reviewers examined it blind, it was open, and the adjudication says `gold_right` with a decision entry.

So these are errors: an item one reviewer skipped, whatever the other said; an open item nobody adjudicated; `gold_wrong`; `item_defective`. Agreement is within the scoring tolerance for amounts and exact for everything else, by the functions the model scorer uses.

Per-field counts: under `gold_wrong`, the fields the verdict names; for an unadjudicated item, the fields in dispute; for a defective or unreviewed item, all its fields.

The report gives a second count that is not the gate: `random_part.pooled_before_resolution` is the bound when no resolution clears anything, every item not concordant in the blind pass counting as an error. The resolution is done with the gold in view, so the distance between the two bounds is how much of the result rests on the unblinded step.

The report also screens the reviewers' free text without reading gold (`reviewer_text`). A text that names a rule id of the key, a subtask label, a task id or a repository file names something no kit contains, and closes the gate until the operator has dealt with it. Long texts two reviewers wrote identically are listed and gate nothing. Since D079 the screen also reads the family, difficulty and cluster labels of the key, ignores letter case, and leaves out any label or reference the items themselves print, because a reviewer may quote the booklet.

Three blocks of the report are readings beside the count (D079). None changes an outcome.

- `resolution` lists the items whose reviewers' positions differ after unblinding (`reviewers_split_after_unblinding`), the items whose verdict is no reviewer's own position (`verdict_no_reviewer_holds`), and the items cleared although every reviewer had answered unlike the gold and like each other in the blind pass. The last kind is cleared as registered; it is listed because two people who gave the same other answer and then accepted the gold with it in view is the case the unblinded step is weakest on, and `pooled_before_resolution` counts it.
- `gate.not_gated` counts what the gate does not read: gold fixes owed, errors in the coverage part, items with a split. The registered gate reads the random part's bound and whether every open item has a verdict and an entry, so a gold shown wrong in the coverage part, or a split there, leaves `passed` true. Whether such a report may be called passed is not registered and is the operator's to decide (`ISSUES.md` issue 1). Until then `passed` is read with this block beside it.
- `random_part.by_family_note` says in the report what this document says below: the per-family bounds are not the gate.

## The bound

The gate is on the random part only. Let `n` be its size and `k` its errors. The reported bound is the one-sided Clopper–Pearson upper limit at the registered confidence: the smallest rate, on a grid of one millionth, at which seeing `k` or fewer errors in `n` has probability at most one minus the confidence. `validators/error_bound.py` computes it with integers and rounds up. Its functions take the confidence, a target and a bound as finite `Decimal` values and counts as integers, and refuse anything else: a float `0.02` is not the registered value (D079). The scorer refuses a pack whose random part is not the registered size, and an item adjudicated defective stays in the sample as an error; it is not dropped from the denominator.

The random part is stratified by family in proportion to the population, without replacement. The quantity bounded is the mean of the per-family error rates weighted by each family's share of the sample; with proportional allocation it differs from the population rate only by rounding of the allocation. The pooled binomial bound is used for it. That is conservative for sampling without replacement (the hypergeometric count is less dispersed than the binomial), and for unequal per-family rates by Hoeffding (1956) whenever `k ≤ n × bound − 1`; the report states for each bound whether that condition holds (`mixture_reading_conservative`).

`manifest.json` → `error_bound_design` gives, before any answer: the bound at each small `k` for the pooled sample and for each family's share, the largest `k` under each target, and the sample a target needs at zero and at one error. Read it before engaging reviewers. It shows that the registered gate leaves no room for a single gold error in the random part, and that no family's share, T7's included, is large enough for a bound on that family alone to be under the registered value. A per-family gate is not registered; if the operator wants one for T7, the T7 sample has to grow first, and that is a decision entry made before any answer.

The coverage part gets counts and no bound: its items were chosen because they are rare.

`manifest.json` → `finite_population_reading` is not the gate either. It gives, for zero to three errors, the exact hypergeometric bound a simple random sample of the population would give, as a count of wrong items and a share, beside the binomial bound. The pack's sample is stratified, so this is a sensitivity reading; it shows the registered bound is not the tighter of the two.

## Reviewer orders

`randomization_audit.json` compares the two registered orders, and the order of `items.jsonl`, with 1000 reference permutations built from the same seed under key strings no pack order uses. For the labels family, part, subtask, year and cluster it reads the number of adjacent items with the same label, the longest run of one label, and the largest shift of a label's mean position from the centre; for the pair of reviewers, the distance between the orders, the adjacent pairs they share and the items at the same position. A statistic is flagged when it is beyond every reference draw on the side that means structure, which an unstructured order does with chance 1/1001 per statistic; the file gives the number of statistics read. `make review-pack-check` fails on a flag. The audit shows the orders are not grouped by a key label. It does not show an order has no effect on answers; that is why the two reviewers get different ones. It compares whole orders: `review_dry_run.json` records, for a second order rewritten to open with the first order's items, which opening lengths were flagged and which were not (`reviewer_order_manipulations`, `shared_opening_flagged_by_length`).

The same file counts the clusters of the random part. Items of one cluster share a rule path, so the number of independent rule paths the random part checks is at most the number of clusters, which is smaller than the number of items. The bound is on the share of wrong items and its chance comes from the draw, so it stands as stated.

## Coverage

`COVERAGE.md` and `manifest.json` → `coverage` list, for the population, the random part and the whole pack: items by family; by family and rule the proof cites (with the rule's status); by family and reviewed field (with how many distinct gold values and how many non-zero amounts); by family, field and gold class; by family and year, subtask and difficulty. `cells_below_minimum` must be empty. Two lists say what the review does not reach: rules `FAMILY_RULES` names for a family that no population item cites, and gold fields no score reads.

## Convention questions

Each reviewer is asked the two T6/T7 conventions of `CONTRACTS.md` §3 directly: whether CBS and IBS stay out of the ICMS and ISS base in 2026–2032, and whether any norm in force fixes the 2029–2032 IBS rate otherwise than the benchmark assumes. On items, a reviewer answers under the stated assumption and objects with `convention_contradicts_law`, so a disputed premise is not counted as arithmetic.

## What this cannot show

- Nothing about `test_frozen` directly; it is never generated for review.
- Nothing about rules or gold values that do not occur in `dev`.
- Not that the reviewers were blind to the repository; they are asked, and attest. The free-text screen catches a reviewer who writes a hidden label down, and nothing else.
- Not who a reviewer is. A file that declares `professional` and attests is believed; `data/manifests/review_dry_run.json` → `limits_demonstrated` shows two relabelled scripted files opening the gate. The operator's record of who was engaged is outside the repository.
- Not independence of a shared misreading: two reviewers and the engine can agree and be wrong.
- Not that a response was unchanged between its import and the worksheet, beyond what git shows: the receipt is rebuilt from the response files, so a response replaced together with its receipt reads as consistent. The commit that added the response is what fixes it; commit each import before the next step.
- Not that the items look alike to a reviewer: trajectory items print a reference of their trajectory, as a model is shown it (`ISSUES.md` issues 19 and 26).
- Not correctness of prompts as measurement instruments beyond what a reviewer objects to.

## Tests

`tests/test_review_pack.py` checks the bound against exact binomial sums, rebuilds the pack and compares bytes, checks population hashes against `gold_hashes.json`, blinding, the permutations, coverage minimums, that every gold value fits its response format, strict parsing, the counting rules, and that no report is committed without answers. Its reviewer files are written by a scripted fixture in a temporary directory and are labelled so; a report from them says `not_a_professional_review`.

`tests/test_review_hardening.py` (D065) checks the calculator against an independent exact search, its closed form at zero errors, coverage of the true rate, the Hoeffding condition by enumeration, the finite-population reading, the orders recomputed from the seed, the audit and its statistics, kit checksums and archive bytes, that the parser fails only with its own error under type mutation, the import, the status and the round archive in a temporary directory, and that every negative control holds.

`tests/test_review_negative_controls.py` (D079) checks the rules behind the controls added after D065 directly: the pseudonym and free-text identifier screens with statute citations that must pass, the import and the scorer's `intake` check, the key labels the text screen reads and the quotations it leaves alone, orders derived from a registered one, the type-strict worksheet comparison, the decision heading, splits under every verdict, `verdict_no_reviewer_holds`, that `not_gated` does not enter `passed`, kit archives as bytes, and the inputs the bound functions refuse. It reads the committed dry-run record and does not run it a second time.

`tests/test_review_reviewer_kind.py` (D088) checks which file counts as a professional's and which file is a response at all: every combination of `reviewer_kind` and attestation on two files that copy the gold, with the reviewer check, `gate.passed` and `evidence_status` read on each; a file that declares `scripted_test_fixture` and attests, alone and beside a file that declares `professional`; a kind or an attestation that is another spelling or another JSON type, refused by the parser, the scorer and the import; a repeated or missing reviewer key; the import and the status on a fixture file; and the other files of the workflow (a kit's unanswered `respostas.json`, the booklet, a report, a worksheet, the dry-run record, the pack manifest) handed in as a response or as a resolution. Its files labelled `professional` are scripted files relabelled in memory. `data/manifests/review_kind_plantings.json` (`make review-kind-plantings`, `scripts/review_kind_plantings.py`) records defects planted in that rule in a copy of the tree and the tests that failed on each, the three older files and this one apart; the test reads the record and does not repeat the runs. It is evidence about the tests and none about the gold.

## Negative controls

`make review-dry-run` writes `data/manifests/review_dry_run.json`; `make review-dry-run-check` compares it with a fresh run. Each control plants one fault in scripted files that copy the gold (wrong answers in either part, a shared wrong answer, an amount at and beyond the tolerance, a skipped item, a split or unanimous resolution, an edited worksheet, a response edited after the worksheet, a file in another kit's order, a scripted file offered for import, a second file for a slot, a stale pack, a hidden label in a note, a tampered kit, orders with structure; and since D079 personal identifiers in a pseudonym or a free text, files handed to the scorer past the import, other labels of the key, orders derived from a registered one, inconsistent resolution files, a verdict no reviewer holds, a clearance after a shared other answer, a split under each verdict, kit archives altered without changing a file, and calls or readings that would move the bound) and records whether the workflow did what this document says. `limits_demonstrated` in the same file lists what the controls showed the workflow does not catch, each with what was observed; a limit is not a control that held. The file is marked `scripted_negative_controls_not_a_review`. It is evidence about the workflow and none about the gold.
