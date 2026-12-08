# Merge-validation evidence backfill

This document is the protocol of `scripts/merge_validation_backfill.py`. It exists because the
wave-9 merge heads are present in history without exact validation receipts. The record is a
backfill design and a truthful account of the evidence already committed; it is not itself
validation.

## Exact receipt collection

The exact evidence unit for a merge head remains a receipt of `make validate` on that merge's
own commit and tree. `make validate-receipt SCRATCH=1 COMMIT=<merge>` runs that receipt in a
scratch clone without moving the integration checkout. The implementation is
`scripts/integration_gate.py record-validate --scratch --commit <merge>`; the command line of
the validation itself is still the historical commit's own `Makefile`, because the scratch
clone checks the historical commit out.

Collection is sequential: one validation process at a time. A non-zero exit code is not an
operational error of the collector. It is exact red evidence and the receipt is preserved. A
receipt file that already exists is never overwritten, edited or retried into a pass. If the
collector command ends before a receipt exists, the collector stops and reports an operational
failure; it does not call the missing receipt validation evidence. If the collector is
interrupted before a receipt exists, that absence remains absence; no partial unsegmented run
is promoted into a pass.

After exact receipts exist outside the tree, a descendant integration commit may adopt ancestor
receipts with `make integration-adopt-receipts`. The recursion rule is unchanged: a commit
never carries a receipt of itself.

`make merge-validation-backfill-collect NAME=wave9-integrated` is the sequential collector.
The Makefile accepts one optional `COMMIT=<sha>` selector; use the script directly when a
selected list is needed. `LIMIT` is diagnostic and leaves the backfill incomplete. This
collector is deliberately not part of `make validate`, and this worker lane does not run it:
the validations are the heavy integration phase.

## What is not merge-head evidence

A hosted run of an unmerged lane tip is evidence about that lane tip only. A green hosted or
local run of a later integration head is evidence about that later head only. Focused tests run
near a merge are the checks they were, not `make validate` of the merge. None is promoted into
merge-head validation here.

The lane observations in the generated table are preserved because their red history is part of
the ancestry being integrated. They are related to merged lane tips by git ancestry and labelled
with that scope. They do not make the merge heads red or green by themselves.

## The recursive generated-follower bar

The generated decision-scope index classifies a lane entry by the merge that brought it onto
the first-parent line. At an intermediate merge, the committed index was written on the lane
before the merge commit existed. It therefore cannot be the index rebuilt at the merge head:
the rebuilt form would have to name the merge commit inside content hashed into that same
commit. The generated table calls this the structural exact-green bar.

This is a static byte/schema fact about the recursive generated follower. It means an exact
green `make validate` receipt of such a merge head is not available under the rule as committed.
It does **not** mean the lane content is bad, and it does not clear any other defect. Whether
the decision-scope design, the integration order or the definition of strong bisectability
should change is an owner/operator question; this lane does not decide it. Exact failing
receipts remain worth collecting because they preserve the red result and its logs rather than
leaving the head unexamined.

## Segmented supplementary evidence

`make segmented-validate COMMIT=<merge>` can collect resumable segmented evidence on an exact
merge commit. Under D183 that artifact is supplementary only: segmentation changes pytest
process boundaries, the push gate refuses it as a validate receipt, and even a completed
artifact is not the exit condition. It may help a later integrator understand an exact red
receipt; it never replaces one.

## Generated record

<!-- BEGIN GENERATED: merge_validation_backfill -->
Record `wave9-integrated`: `98fff1a` to `5d14dc3`.

- merge heads: 11
- exact committed validate receipts: 0
- merge heads without an exact committed receipt: 11
- lane hosted observations related by ancestry: 10 (10 not green)
- rows where the recursive decision-scope follower makes exact green validation structurally unavailable: 11
- strongly bisectable under the merge-validation record: no
- exact-receipt backfill complete in the committed tree: no

| merge | merge-validation state | receipt | lane observations not green | structural exact-green bar | backfill command |
|---|---|---|---:|---|---|
| `702467a` | not_validated | absent | 1 | yes | `make validate-receipt SCRATCH=1 COMMIT=702467a3da77df33a5f12faa2d6174a81d08df7b` |
| `8105137` | not_validated | absent | 1 | yes | `make validate-receipt SCRATCH=1 COMMIT=810513756134b28dba88b113e54634bdb12598ce` |
| `383a442` | not_validated | absent | 1 | yes | `make validate-receipt SCRATCH=1 COMMIT=383a442183d09ab5bc2091cd787814e3678c5f59` |
| `06b89bd` | not_validated | absent | 1 | yes | `make validate-receipt SCRATCH=1 COMMIT=06b89bd0ad944d212b05bdcbf0a91440902e8244` |
| `dd8686d` | not_validated | absent | 1 | yes | `make validate-receipt SCRATCH=1 COMMIT=dd8686d32506018ead89aec77868c9c534281b87` |
| `7be874f` | not_validated | absent | 1 | yes | `make validate-receipt SCRATCH=1 COMMIT=7be874ff3779912ef0b6f1ea24faeb33f92e1b75` |
| `c6ac567` | not_validated | absent | 1 | yes | `make validate-receipt SCRATCH=1 COMMIT=c6ac5678e385b927aa439a6124722fc222df1f72` |
| `c2374a6` | not_validated | absent | 0 | yes | `make validate-receipt SCRATCH=1 COMMIT=c2374a6e8f8395dee82c8d44a64bb65807ba818e` |
| `7903925` | not_validated | absent | 1 | yes | `make validate-receipt SCRATCH=1 COMMIT=7903925cd73de313da3f9d5ac5cd7eb2922e0d32` |
| `4b385f6` | not_validated | absent | 1 | yes | `make validate-receipt SCRATCH=1 COMMIT=4b385f6ed1421b3c5d5be1cd3bfbb0d8be55f3be` |
| `527a899` | not_validated | absent | 1 | yes | `make validate-receipt SCRATCH=1 COMMIT=527a8990e856154bbdb9d73b44f1c194c3632369` |

Hosted observations of the later integration recording/repair line, preserved as context and not as merge-head validation:

| observed commit | run | conclusion | branch |
|---|---|---|---|
| `9c41d9b` | 47583249466 | failure | `contabench-wave9-integrated` |
| `00f6e37` | 47591023985 | failure | `contabench-wave9-integrated` |
| `8efb8f8` | 47593290498 | failure | `contabench-wave9-integrated` |
| `283c4b8` | 47600082415 | success | `contabench-wave9-integrated` |
| `290e8c6` | 47608665522 | failure | `contabench-wave9-integrated` |
| `c1687c5` | 47613230048 | cancelled | `contabench-wave10/adversarial-wave9-verifier-integration-audit` |
| `492125a` | 47613450827 | failure | `contabench-wave10/statute-mutant-freshness-adoption-path` |
| `3f92a44` | 47613945779 | cancelled | `contabench-wave10/generated-staleness-trace-debt-repair` |
| `21461c7` | 47614393313 | cancelled | `contabench-wave10/merge-validation-backfill-bisectability` |
| `a5104af` | 47614525247 | cancelled | `contabench-wave10/final-recording-ci-observation-chain` |
| `f3295e2` | 47614804551 | cancelled | `contabench-wave10/legal-professional-strict-operator-execution-consolidation` |
| `04ffeb2` | 47615772106 | failure | `contabench-wave10/harvest-resume-named-defect-matrix` |
| `93aa319` | 47616563230 | failure | `contabench-wave10/legal-professional-strict-operator-execution-consolidation` |
| `e8362bf` | 47617777742 | cancelled | `contabench-wave10/adversarial-wave9-verifier-integration-audit` |
| `e000440` | 47621689841 | cancelled | `contabench-wave10/signing-reader-parity-recording-repair` |
| `810ce96` | 47627726887 | failure | `contabench-wave11/named-defect-resume-completion` |
| `afb79b1` | 47628116644 | failure | `contabench-wave11/strict-json-hash-owner-completion` |
| `a37e8f2` | 47628410160 | failure | `contabench-wave11/signing-reader-finalhead-currency-repair` |
| `3b828ed` | 47629246310 | failure | `contabench-wave11/review-packet-decisions-currency-fixedpoint` |
| `cd20989` | 47629367166 | failure | `contabench-wave11/statute-mutant-adoption-rerun-policy` |
| `140991a` | 47629607907 | failure | `contabench-wave11/final-validation-ci-observation-chain` |
| `c7c6421` | 47629764812 | failure | `contabench-wave11/merge-validation-structural-barrier-policy` |
| `6c2e8aa` | 47630030417 | failure | `contabench-wave11/adversarial-wave10-verifier-integration-audit` |
| `d9770b8` | 47630458400 | cancelled | `contabench-wave11/professional-legal-external-evidence-packet-deepening` |
| `2ef5c32` | 47630573358 | failure | `contabench-wave11/paper-ci-derived-artifact-refresh-cascade` |
| `bd96d9b` | 47631699145 | failure | `contabench-wave11/professional-legal-external-evidence-packet-deepening` |
| `e84abfd` | 47633676368 | failure | `contabench-wave11-integrated` |
| `e84baf9` | 47641496560 | failure | `contabench-wave11-integrated` |
| `92c1db0` | 47647692771 | failure | `contabench-wave12/validation-interruption-resilience-repair` |
| `6060f4d` | 47648185281 | failure | `contabench-wave12/generated-staleness-18-debt-closure` |
| `29baead` | 47648984942 | failure | `contabench-wave12/provenance-reviewer-intake-issue-currency` |
| `3539a5c` | 47649135153 | failure | `contabench-wave12/pushgate-mergechain-policy-repair` |
| `bfdc8f7` | 47649406456 | failure | `contabench-wave12/red-ci-recording-chain-repair` |
| `32fc2f4` | 47649447951 | failure | `contabench-wave12/named-defect-rc3-harvest-analysis` |
| `0a68365` | 47649493015 | failure | `contabench-wave12/loss-profile-number-channel-evidence-deepening` |
| `d68ef23` | 47651296845 | failure | `contabench-wave12/adversarial-wave11-verifier-integration-audit` |
| `13efad2` | 47652423858 | failure | `contabench-wave12/hosted-315-failure-logical-repair` |
| `061c766` | 47656872124 | failure | `contabench-wave12-integrated` |
| `2320a6d` | 47666025729 | success | `contabench-wave12-integrated` |
| `9e8c3c5` | 47671726041 | failure | `contabench-wave13/generated-staleness-19-history-trace-debt` |
| `19c9e6c` | 47671871545 | failure | `contabench-wave13/pushgate-mergechain-professional-legal-packet` |
| `787204f` | 47672325215 | cancelled | `contabench-wave13/decision-date-issue16-currency-repair` |
| `a81cea0` | 47674027549 | failure | `contabench-wave13/adversarial-wave12-verifier-integration-audit` |
| `1ada3dd` | 47675292161 | cancelled | `contabench-wave13/validation-receipt-completion-resume` |
| `4697051` | 47679986516 | failure | `contabench-wave13/statute-mutant-resume-or-fresh-controlled` |
| `363b93d` | 47684497671 | failure | `contabench-wave13-integrated` |
| `8290b8d` | 47688612071 | failure | `contabench-wave14/statute-freshness-current-tree-measurement` |
| `0157a3f` | 47689901615 | failure | `contabench-wave14/loss-number-channel-scientific-deepening-continuation` |
| `3430832` | 47690584196 | failure | `contabench-wave14/recursive-ci-conversion-after-green-descendant` |
| `4699716` | 47691211810 | failure | `contabench-wave14/adversarial-wave13-verifier-integration-audit` |
| `c47a33f` | 47691602468 | failure | `contabench-wave14/generated-staleness-19-strict-debt-closure` |
| `8d27040` | 47692152008 | cancelled | `contabench-wave14/ci-ledger-freshness-postmerge-repair` |
| `8824fd9` | 47700441223 | failure | `contabench-wave14/named-defect-current-tree-matrix-completion` |
| `aadeeee` | 47706642379 | failure | `contabench-wave14-integrated` |
| `0c9986f` | 47712690157 | cancelled | `contabench-wave14-integrated` |
| `3619555` | 47713778590 | cancelled | `contabench-wave14-integrated` |
| `9dcd953` | 47718474278 | failure | `contabench-wave15/professional-review-minblind-decision-packet` |
| `eaa42b9` | 47718810530 | cancelled | `contabench-wave15/generated-staleness-history-controlgap-completion` |
| `4f7d348` | 47719236103 | failure | `contabench-wave15/legal-operator-evidence-agenda-deepening` |
| `57cc95e` | 47719728731 | failure | `contabench-wave15/recursive-ci-green-descendant-conversion-execution` |
| `6234813` | 47719807482 | failure | `contabench-wave15/hosted-finalrun-47713778590-observation-ledger` |
| `6b95c07` | 47720801662 | failure | `contabench-wave15/statute-freshness-timeout-resume-measurement` |
| `3babd27` | 47721819519 | failure | `contabench-wave15/rfb-leakprobe-reproducibility-boundary-hardening` |
| `5fccb12` | 47723682258 | cancelled | `contabench-wave15/validation-interruption-resilience-receipt-completion` |
| `8bf0f56` | 47730124607 | failure | `contabench-wave15/nameddefect-gatecheck-remeasure-fullmatrix` |
| `6a7a99e` | 47734172214 | cancelled | `contabench-wave15-integrated` |
| `54b0094` | 47734792995 | failure | `contabench-wave15-integrated` |
| `faeb972` | 47742091503 | failure | `contabench-wave16/hosted-lane-redcancel-justification-ledger` |
| `3961ef3` | 47742445436 | cancelled | `contabench-wave16/nameddefect-currenttree-fullmatrix-completion` |
| `f53a8a5` | 47742604010 | cancelled | `contabench-wave16/adversarial-wave15-verifier-integration-audit` |
| `c35b694` | 47742665896 | failure | `contabench-wave16/generated-staleness-coveragegap-closure` |
| `293159f` | 47742892901 | failure | `contabench-wave16/ci-ledger-freshness-finalrun-observation-repair` |
| `ad7577e` | 47742979919 | failure | `contabench-wave16/statute-fresh-currenttree-measurement` |
| `31621bc` | 47743655282 | failure | `contabench-wave16/professional-minblind-legal-strict-h4-evidence-completion` |
| `9245413` | 47746173541 | failure | `contabench-wave16/rfb-leakprobe-freeze-evidence-boundary-execution` |
| `09504a5` | 47754479990 | success | `contabench-wave16-integrated` |
<!-- END GENERATED: merge_validation_backfill -->
