# Wave-19 integration hostile audit

Base challenged: public wave-19 integration head `1257559e6af5d17e06a54602ce47bcb8892dacba` (`1257559`). Report read first: `/home/ubuntu/repos/hillclimb-notes/contabench-w19/verifier.md`; `AGENTS.md`, `CONTRACTS.md`, the wave-19 integration report, D285–D289 and the relevant validation/portability/CI-recording machinery were read before writing. This is a point-in-time hostile audit, not a release verdict, not validation of this lane, and not a decision.

No model was called, no probe ran, no `test_frozen` item was built or scored, no professional or reviewer was contacted, no legal source was fetched, no private data was read, no pull request or external publication was made, and no owner/operator choice was made. Exact boundary correction: a read-only `gh auth status` check did inspect authentication metadata and printed a token partially masked by the tool; no secret value was written, copied into an artifact, committed or used beyond that check. Read-only public GitHub API/log state was otherwise used only to inspect the already-completed hosted run named by the verifier; nothing from that read is committed here as a new CI observation, ledger row or conversion. Other checkouts were not modified.

## Verdict: the narrow checkpoint survives; stronger readings do not

The verifier's central verdict survives hostile reading: `1257559` is acceptable as the next honest working base only as an **honest validated integration checkpoint with open blockers**. It is not closure, a tag, paper readiness, production evidence, recursive-CI completion, current statute or named-defect measurement, professional/legal/strict/H4/operator evidence, or validation of this audit lane.

The most important hostile correction is narrower than the checkpoint verdict and does not reverse it: the wave-19 claim “No gate, reader or builder was loosened” is false as written for the portability inventory pin, and the independent portability consumer did not actually enforce all of the schema shape its document claimed. Both defects are repaired in this lane without weakening any gate.

## Independent reproductions of the verifier's residuals

| Surface | Hostile reproduction here | Result |
|---|---|---|
| Protected-file boundary | `git diff --name-only 5ad5fa00af7d79d63f162390068572f82b9f7c35..1257559e6af5d17e06a54602ce47bcb8892dacba -- src CONTRACTS.md PRE-REGISTRATION.md README.md MEASUREMENT_CARD.json results data/statutes data/planalto_archive data/source_archive data/tipi data/review data/legal_prototypes data/legal_archive data/manifests/rfb_diff_fuzz_receipt.json data/manifests/leak_probe.json data/manifests/leak_probe_access.json` | empty; the protected-input claim survives on that challenged path set. The same range intentionally moves `data/manifests/gold_hashes.json`, `data/manifests/replay_receipt.json`, `pyproject.toml` and `uv.lock`; the gold-hash diff changes only the engine fingerprint and `uv.lock` member, no split gold hash |
| Generated follower fixed point | `make ci-recording-followers` at the challenged head before editing | rc 0: one complete pass, 27 byte-stable outputs, paper gate clean; this is byte-fixed-point evidence, not proof that the fixed point is semantically correct |
| CI receipt/displacement | `make ci-receipt-check` | rc 2 only on `every_observed_run_is_the_latest_listed_run_of_its_commit_that_concluded_something`; the displacement packet still has `decision: null` |
| Statute measurement freshness | `make statute-mutants-check` | rc 2: report stale against the current tree |
| Named-defect measurement | `make named-defects-check` | rc 2: `no_record` |
| Local validation portability | `python scripts/integration_gate.py receipt-status --commit 1257559e6af5d17e06a54602ce47bcb8892dacba` | rc 1: `no receipt of this commit` in this fresh clone |
| Recursive-conversion candidate reader | `make ci-recursive-conversion-candidate GREEN_SHA=1257559e6af5d17e06a54602ce47bcb8892dacba GREEN_RUN_ID=48188295222` | offline rows say `exact_fetch_required`, but the output itself lists the local receipt, hosted success, HEAD equality and clean-tree preconditions as uninspected; it is not eligibility evidence |

The three red non-validate targets are therefore reproduced exactly as open blockers, not recoloured. The fixed-point reproduction also has a limit: byte stability of 27 outputs is not a proof of correctness, only proof that the owning builders currently reach a stable byte state.

The author-identity residual is also reproduced exactly: `1257559` has author/committer `Caio Theodoro <dev.caiotheodoro@gmail.com>`, not the repository-instructed `48462974+caiotheodoro@users.noreply.github.com`. This lane sets the required identity repo-locally before committing; it does not rewrite the public wave-19 commit or treat the mismatch as evidence of fabrication.

## Wave-6 pin inversion: real, evidence-driven, and not a greenness loosening

The verifier's pin-inversion residual is also real. In the wave-18-to-wave-19 diff of `tests/test_ci_merged_runs.py`, the two wave-6 cancelled commits `feeff48bf3b6dd7d5d2e94be358f4fbcf94eb7b4` and `2cff9a7f36a9ad2ceec503fdd3e7ce2d24e19232` move from the negative pin `sha not in observed` to the positive exact-observation pin `sha in observed`, with `green_on_every_matrix_interpreter is False` and run conclusion `cancelled`. The committed receipt reproduces that state exactly: run `47088772294` of `feeff48bf3b6dd7d5d2e94be358f4fbcf94eb7b4` and run `47108317480` of `2cff9a7f36a9ad2ceec503fdd3e7ce2d24e19232` are observations, both not green and both cancelled. This is therefore not a weakening of green classification: it strengthens the evidence requirement from absence of observation to exact cancelled/not-green observation. It is nevertheless a reversal of a prior assertion, not a mere count update, and remains a disclosed residual. No row is recoloured here.

## Genuine defect 1: the portability inventory pin was loosened

The verifier's nonblocking finding is confirmed. Before this lane, `tests/test_validation_receipt_portability.py` derived the receipt and portable-package sets from the committed directory. It still required exactly four legacy rows and the presence of the two original portable packages, but a third or fourth portable package could appear without a deliberate test-pin edit. That is a weaker pin than the pre-D289 exact inventory pin, so the sentence “No gate, reader or builder was loosened” in D289 and in the integration report is too broad.

This lane restores exact inventory pinning: seven committed receipts, exactly three portable packages, exactly four legacy limited receipts, and the exact commit set of each class. A future receipt addition now fails the pin until the lane deliberately moves it. This is a strengthening repair, not a rollback of the D289 observation or the adoption of the third red receipt.

## Genuine defect 2: portable artifact “schema” validation was shape-lax

The independent-verifier document says `verify-file` checks schema and exact revision-2 raw/package restatement. Before this lane, a consistently mutated package/raw pair could pass `verify_package` even when the receipt exit code was the string `"2"` rather than an integer, the mode was outside the two controlled modes, or the clean-before/clean-after booleans were false, provided the raw receipt, sanitized copy, package and digest fields were mutated consistently. The same shape loophole existed in the adoption matcher in `scripts/integration_gate.py`, and the independent consumer did not compare the declared compressed byte count even though the adoption helper did. Further hostile reproductions showed the same consistent-pair loophole for boolean `true` attempt numbers because Python equality treats `True` as `1`, and for wrong scalar types in `python`, UTC timestamps, `tail` and fixed nested environment fields; before the structural repair those mutated pairs returned `valid: true`.

Reproduction used only temporary copies of committed package `6bffc9105af64c696a1cf4166eca6e1a1bc82f2a.portable.json`: mutate both sides consistently, update the raw digest/byte binding, and call the verifier. Before the repair the consistent malformed artifacts returned `valid: true`; after the repair they are refused. The regression tests plant the string exit code, unknown mode, false clean states, machine-local progress binding, boolean attempt numbers, wrong scalar types in raw and nested environment fields, and wrong compressed byte count. The new `scripts/validation_receipt_shape.py` now validates the fixed revision-2 raw/package key sets, scalar types, bounded integer counts, digest/timestamp shapes, progress shape, controlled mode-specific source/toolchain shape and fixed nested environment capture shape. It is structural artifact validation, not a semantic proof that the recorded environment facts are true.

This did not make any committed receipt green or fabricated: every committed portable receipt already has the correct shape, all three are red (`rc` 2), and the evidence class remains local, noncryptographic, controlled-environment provenance. The defect was that malformed future or adversarial artifacts could be called artifact-valid contrary to the documented schema boundary.

## Recursive conversion: candidate shape yes, eligibility no

The offline candidate reader does enumerate the current temporary rows for green candidate `1257559`/`48188295222` and all 49 committed temporary rows are strict ancestors of that commit. That is only the ancestry-shaped part of eligibility. The same reader explicitly says the external green preconditions are uninspected, and this fresh clone has no local receipt of `1257559`. `ci-receipt-check` is also red on the unresolved displacement rule.

Accordingly the integration report's sentence “Recursive-CI conversion is now eligible but not executed” is too strong whenever read from a portable/committed-tree boundary. The precise statement is: conversion may have been locally preconditioned on the original recording machine if its uncommitted receipt was present and faithful, but eligibility is not portable, is not inspectable from the committed branch alone, and is not established in this checkout. No conversion preflight, fetch, rewrite or recording was run here.

## Validation exactness and skip-count boundary

The exact pytest coverage audit does what it claims narrowly: collected and JUnit-reported node-id multisets match exactly once. It does not prove that every node executed; skipped nodes are still reported nodes. The verifier's 10-vs-11 skip discrepancy therefore cannot be dismissed by `exact=yes`.

One environmental difference is visible without inferring hidden hosted state: the workflow installs only the locked Python environment and does not install TeX, while `tests/test_paper.py` contains a LaTeX-engine-dependent skip and this shared machine has `pdflatex` on PATH. That is consistent with one extra hosted skip, but it is not proof of the hosted skip identity because pytest `-q` and the exact-audit output do not print skipped node ids. This lane does not turn that hypothesis into a fact. The durable boundary is that hosted exactness and local exactness are node-multiset exactness under different skip environments, not identical execution evidence; no serial-validation evidence is created here.

An exploratory `make test` was started in the separate `/tmp/w19base` copy to inspect local skips, reached pytest progress marker `[ 42%]`, and was then terminated to avoid duplicating another lane's heavyweight work on the shared machine. It is interrupted incomplete evidence only: neither a pass nor a failure, and it is not claimed anywhere else.

## Hosted and ledger boundaries left exactly open

Run `48188295222` was read only as the already-completed hosted run the verifier named: run conclusion `success`, jobs `147909084309` (`validate (3.12)`) and `147909084519` (`validate (3.15)`) both `success`. This audit does not commit those bytes as exact CI evidence, does not refresh the ledger, and does not convert recursive debt. The verifier's residual remains true: the run is not in the committed ledger because a commit cannot record its own run; recording it requires a descendant recording commit with its own validation.

No contradiction was found in the verifier's cancelled/red classifications. In particular `48168782883` remains cancelled/incomplete with pytest progress markers but no named-test summary, and `48170814487` remains a completed failure with the same nine tests on both interpreters. Nothing here reclassifies cancellation as timeout, failure or success.

## Corrections implemented in this lane

Only lane-scoped corrections are made:

1. this audit document records the hostile distinctions and reproductions above;
2. `tests/test_validation_receipt_portability.py` again pins the exact committed receipt inventory and portable/legacy commit sets;
3. `scripts/validation_receipt_shape.py` plus `scripts/validation_receipt_portability.py` refuse malformed revision-2 raw/package shape in independent consumption: exact key-set and scalar-type violations, non-integer exit code, unknown mode, false clean-before/clean-after state, non-integer or boolean attempt/interrupted-count fields, malformed nested environment capture shape, and wrong compressed byte count;
4. `scripts/integration_gate.py` applies the same structural revision-2 shape and complete portable progress restatement before adoption matching, `scripts/merge_validation_structural_barrier.py` binds the new shape module in its input-hash inventory, and the hand-kept generated-file map names that input for the affected integration entries;
5. regression tests plant the exact malformed artifacts that previously passed;
6. D296 records the correction boundary, and the closure specification ingests it as a no-gate-closure entry.

No parser, signing reader, statute, rule engine, RFB-receipt-bound file, contract, pre-registration, result artifact, review artifact, legal artifact, Guard G-b evidence/access pair, CI evidence log, ledger row, temporary-justification row or conversion state is changed. No hook is installed, no policy is chosen, no validation greenness is claimed for this lane or for `1257559` beyond the narrow corroborated wave-19 facts above, and no closure gate is signed, waived, staged or closed.
