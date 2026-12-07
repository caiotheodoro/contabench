# Freeze checklist: seed, tag, run, re-score

**Status: not ready, and nothing here has been executed.** No tag exists, no private seed has
been drawn, `test_frozen` has not been scored. This file is the order of operations for the
freeze and the table below is read from the tree by `scripts/freeze_tools.py`; it changes when
the tree does (`make freeze-check`, `tests/test_freeze_tools.py`).

## What is open today

<!-- BEGIN GENERATED: freeze-readiness -->
| Item | Stage | Must hold | Read from | Today | Detail |
|---|---|---|---|---|---|
| `lockfile-and-ci` | before tag | Dependencies are locked and CI runs the exit condition. | CONTRACTS.md section 8 | pass | both files are present |
| `replay-receipt` | before tag | Every committed result is rebuilt from committed rows. | data/manifests/replay_receipt.json | pass | 6 of 6 artifacts reproduced |
| `rfb-receipt` | before tag | The live differential fuzz passed and its negative control was caught. | data/manifests/rfb_diff_fuzz_receipt.json | pass | passed=True, discrepancies=0, negative control discrepancies=11, receipt-bound files=unmoved, pin=matches, fresh_live_comparison_run=false |
| `temporal-endpoint-ignores-date-blind-policies` | before tag | The temporal endpoint is zero for every scripted policy that ignores the date. | data/claims/claims.json, C-ENDPOINT-DIRECTIONAL | fail | claim C-ENDPOINT-DIRECTIONAL is open |
| `interval-coverage` | before tag | The registered interval covers within the stated bounds in every planted coverage cell. | data/manifests/confirmatory_planted_effects.json | fail | 6 of 12 planted cells outside [0.93, 0.97]: coverage\|closed_book_rate\|n=144\|rate=0.02; coverage\|closed_book_rate\|n=144\|rate=0.05; coverage\|closed_book_rate\|n=72\|rate=0.02; coverage\|closed_book_rate\|n=72\|rate=0.05; coverage\|closed_book_rate\|n=72\|rate=0.1; coverage\|closed_minus_statute\|n=72\|delta=0.0 |
| `model-arm-summary-on-current-gold` | before tag | The pipeline has produced a committed val_cal model-arm summary on the current gold. | results/llm_runs; ISSUES.md issue 14 | fail | 0 val_cal model-arm summaries under results/llm_runs |
| `rehearsal-decision` | before tag | A rehearsal on val_cal with at least two frontier models ended in a decision entry in the wording fixed in advance. | DECISIONS.md D030; ISSUES.md issue 10 | manual | no machine check: needs the rehearsal summaries and the dated entry |
| `gold-review-bound` | before tag | Independent professional review bounds the gold error at or below a value stated first. | data/claims/claims.json, C-GOLD-REVIEW; ISSUES.md issue 1 | fail | claim C-GOLD-REVIEW is open |
| `prereg-not-a-draft` | before tag | PRE-REGISTRATION.md no longer calls itself a draft. | PRE-REGISTRATION.md, first line | fail | title line: contabench — Pre-Registration Protocol (v1 Draft — Freeze Prior to Confirmatory `seed 999` Runs) |
| `h4-reading-signed` | before tag | The operator signed the reading of H4: one level for each choice D068 left open and a disposition of the confidence control, consistent with the sensitivity matrix. | data/manifests/h4_signoff.json; docs/H4_SIGNOFF_PACKET.md; ISSUES.md issue 18 | fail | data/manifests/h4_signoff.json is unsigned: no level of D068 (a) to (d) is signed |
| `prereg-one-claim-both-outcomes` | before tag | The registration states one claim, the population, what is written under each outcome, and what held-out means given that all prompts share a template. | PRE-REGISTRATION.md; data/manifests/leak_probe.json | manual | no machine check: an outside reader confirms no hypothesis is true by construction |
| `seed-decision` | before tag | A dated entry says whether the confirmatory split keeps the seed published in the tree or takes a committed private one. | CONTRACTS.md section 5; src/contabench/generators/suite.py SPLIT_SEEDS | manual | no machine check: the operator's decision, recorded in DECISIONS.md |
| `seed-commitment` | before tag | If the seed is private, its commitment is in the tree and the seed is not. | data/manifests/frozen_seed_commitment.json | fail | no commitment record in the tree |
| `no-frozen-answer-in-tree` | before tag | No answer file or summary for test_frozen exists before the tag. | results/, data/ | pass | 0 files named for test_frozen under results/ and data/ |
| `claims-gate-catches-planted-numbers` | before tag | A wrong number planted in any gated document or claim value fails the claims gate. | data/manifests/claims_gate_mutation.json | pass | 21 claim values and 0 document numbers planted, 0 survived |
| `leak-evidence-current` | before tag | The Guard G-b counts in the tree were measured on the engine being tagged, by an access a decision entry authorized. | data/manifests/leak_probe_access.json; DECISIONS.md D058 | fail | access 1 (adopted from f0e8fd4) was authorized by no entry; it measured another engine |
| `frozen-split-hashed` | before run | Hashes of the confirmatory split are committed before any model is scored on it. | data/manifests/gold_hashes.json; DECISIONS.md D026 reversal clause | fail | test_frozen is listed under not_hashed |
| `replay-admits-frozen-split` | before run | Replay can rebuild a test_frozen summary, so a second party can re-score the run. | src/contabench/audit/replay.py REPLAYABLE_SPLITS | fail | replay rebuilds dev, val_cal |
| `outside-reproduction` | before paper | A party outside the project re-scored from raw rows on a clean export and the report is committed. | data/reproductions/ | fail | 0 reports, 0 passed and not a rehearsal |
| `paper-sources-gated` | before paper | Every paper source is a gated document of the claims gate. | data/claims/claims.json gated_documents | pass | 23 paper sources, 0 not gated |
<!-- END GENERATED: freeze-readiness -->

`pass` and `fail` are read from committed files. `manual` is an item no program can decide; it
needs a dated `DECISIONS.md` entry and never counts as passed. An item that passes says the
named file is in the stated condition, not that the work behind it is sufficient.

## The seed

The confirmatory seed in `CONTRACTS.md` section 5 is printed in the tree. Until
`DECISIONS.md` D058 `make leak-probe` and one test built the split in memory on every run of
`make validate`; since D058 the generator refuses the split without an entry that authorizes
the access, and each probe is recorded (`data/manifests/leak_probe_access.json`). That guard
stops an access nobody decided on. It is not secrecy: anyone with a clone can still produce
every confirmatory item and its gold before the run by calling the family generators. Whether that
is acceptable is the operator's decision (`seed-decision` above). Two ways to close it:

- **Keep the published seed.** Record it in `DECISIONS.md` with the consequence: the split is
  held out by rule and by the single-use interlock only, and the paper says so.
- **Take a private seed.** The commitment scheme below. It needs a change to
  `CONTRACTS.md` section 5, to the single-use interlock in `src/contabench/cli.py`, to
  `make leak-probe` (which must then read the seed from outside the tree), all in one dated
  entry before the tag.

Under a private seed:

1. `python scripts/freeze_tools.py seed-new --secret PATH` draws a seed and a key into a file
   outside every repository. The command refuses a path inside this one and never prints the
   seed. Keep one offline copy; a lost secret cannot be recovered and the split with it.
2. `python scripts/freeze_tools.py seed-commit --secret PATH --write` writes
   `data/manifests/frozen_seed_commitment.json`: a keyed digest of the seed. The record is
   committed before the tag and is never replaced. A seed already published in the tree, or one
   small enough to be found by search, is refused.
3. Hashes of the generated split are published before the run only as keyed digests
   (`files-commit`). A plain hash of a split whose fact space is small can be matched by
   enumeration; a keyed one cannot.
4. After the confirmatory run, the seed and the key are written into the record's `revealed`
   field in a new commit. `scripts/outside_rescore.py` then checks that the revealed values
   open the commitment made before the tag.

## Before the tag

Every `before tag` row above passes or has its entry. `leak-evidence-current` is among them:
the Guard G-b counts must have been measured on the engine being tagged. That takes one
authorized probe (`make leak-probe DECISION=D0NN`) on the final engine, in the entry that
authorizes it, and no engine change after it. Then, in one commit:

1. `PRE-REGISTRATION.md` loses the word draft and states one claim, the population, what is
   written under each outcome, and what held-out means given the measured prompt similarity
   [C-LEAK]. No claim about model behaviour exists before this [C-TEMPORAL-FINDING].
2. The seed decision and, if private, the commitment record.
3. `make validate` passes on a clean clone and `python scripts/freeze_tools.py check
   --require-ready before_tag` exits zero.

Then the tag is created on that commit, pushed, and `python scripts/freeze_tools.py check --git`
shows it on the remote. The tagged files are not edited afterwards; a change is a dated entry
and the affected analysis is exploratory.

## Between the tag and the run

1. The confirmatory split is generated once, outside `results/`, by the operator, under an
   entry that authorizes the purpose `freeze_generation`; the run itself needs one for
   `confirmatory_run`.
2. Its hashes go into `data/manifests/gold_hashes.json` (keyed digests if the seed is private),
   as the reversal clause of `DECISIONS.md` D026 requires, before any model sees an item.
3. Replay is extended to rebuild a `test_frozen` summary. Today it refuses the split
   (`replay-admits-frozen-split`), so a confirmatory summary could not be re-scored by anyone.
4. `python scripts/freeze_tools.py check --require-ready before_run` exits zero.

## The run and after

1. One run per model and arm, with the single-use interlock. Every row carries provider
   provenance; `contabench audit-provenance --only test_frozen --strict` passes.
2. A private seed is revealed in the commitment record.
3. A party outside the project runs `scripts/outside_rescore.py` on the commit
   (`docs/OUTSIDE_RESCORE.md`) and its report is committed [C-OUTSIDE-RESCORE].
4. Paper sources enter `gated_documents`; a planted wrong number fails the gate
   [C-GATE-PLANTED].

## What ends confirmatory status

A model scored on `test_frozen` before the tag; an answer file for the split in the tree before
the tag (`no-frozen-answer-in-tree`); a commitment record replaced; a tagged file edited. In
each case the split is spent and a new seed is needed.
