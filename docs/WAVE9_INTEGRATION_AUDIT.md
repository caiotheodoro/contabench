# Hostile audit of the wave-9 integration tip and its verifier report

Base challenged: recording tip `290e8c68a14e8d3f36355654008c4100c3cbdd24` (`290e8c6`). Green
content head challenged beside it: `283c4b886121021da4f0e6e84bcacd34258c4e68` (`283c4b8`).
Reports read first: `/home/ubuntu/repos/hillclimb-notes/contabench-w8/verifier.md` and the wave-9
verifier's `/home/ubuntu/repos/contabench-wave9-work/verifier/WAVE9_VERIFIER_REPORT.md`. Recorded
in `DECISIONS.md` D198. This is a point-in-time audit, not a release verdict and not a decision of
any operator or owner question.

No model was called, no probe ran, no `test_frozen` item was built, no legal source was fetched,
no reviewer evidence was invented, no secret was used, and no full local `make validate` was run on
this shared machine. The wave-9 verifier tree and the wave-9 integrator's uncommitted local validate
receipt were read only; no other lane was edited.

## Verdict: the verifier's needs-fix verdict is confirmed

The central verifier verdict survives hostile reading. The green evidence of `283c4b8` is real and
exact, and the branch is not ready at recording tip `290e8c6`. No fabricated statute, citation,
human-review, model-result, frozen-split or RFB evidence was found. The verifier's blocking finding
is reproduced here: before repair, `make signing-reader-parity-check` failed because D190 committed
new CI logs whose bytes hold the engine fingerprint but did not regenerate
`data/signing_readers/reader_parity.json` or `docs/SIGNING_READER_PARITY.md`. That follower is read
by a test in the normal suite, so the recording tip could not have been green in unvalidated form.

The verifier's statute-adoption finding is also reproduced. Before repair,
`make statute-report-adoption-check` failed: `tests/test_ci_chronology.py` had changed after the
freshness file was written, the freshness typed claim was stale even though its one-word state
happened still to be `behind`, and the adoption artifact was not what the tree gave. The substantive
reading remains the conservative one already disclosed: the committed mutant report is behind and
its adoption class is `kills_supported`, not a fresh mutant run of this tree.

## Corrections implemented in D198

- regenerated `data/manifests/statute_mutants_freshness.json` and
  `data/manifests/statute_report_adoption.json` without planting a mutant or running a test;
- regenerated `data/signing_readers/reader_parity.json` and `docs/SIGNING_READER_PARITY.md` so the
  parity scan names the newly committed CI logs that hold the moved engine fingerprint;
- rebuilt `paper/generated/tab-provenance.tex`, whose adoption-artifact digest moved once the
  adoption record was made current;
- corrected issue 16 and the closure-matrix source rows for D187-D189 so their red-run and
  lane-run statements are explicitly time-scoped: those rows were temporary typed debt when written
  and were discharged as debt by D190's exact observations, while the permanent recording,
  reattempt and displacement rules remain operator questions.

The first three corrections are generated-artifact repairs only. They do not strengthen the mutant
evidence, do not repair a signing reader, do not validate the recording tip and do not close a gate.

## Green content head versus unvalidated recording tip

Checked here. `data/manifests/ci_evidence/283c4b886121021da4f0e6e84bcacd34258c4e68/` records run
`47600082415` of `283c4b8`, with the tree hash in `tree.json`, job records in `jobs.json` and logs
of the observed attempt. The wave-9 integrator's local validate receipt for the same commit, read
outside the tree at `.git/contabench/validate_receipts/283c4b886121021da4f0e6e84bcacd34258c4e68.json`,
records exit code zero for `make validate` on one machine and interpreter. Those are evidence about
`283c4b8` only.

`make ci-head-status` on `290e8c6` reports `content_since_green`, not `observed_green` or
`recording_only_since_green`: files outside the recording paths differ from the green observed
ancestor. `make ci-head-check` therefore refuses the recording tip. This distinction is healthy and
is not a defect. The defect was that the tip's own content also left required generated followers
stale.

One verifier sentence is imprecise, though not evidence fabrication: the report says `jobs.json`
and logs show the first-attempt cancellation. Under `docs/CI_RECEIPT.md`, logs of another attempt
are not stored. The first attempt's cancelled job is shown by the job records in `jobs.json`; the
committed logs are of the observed attempt. D190's cancellation disclosure is accurate at that
level, and the unknown cancellation cause is not invented.

## Red and cancelled-run disclosure

Checked here. `make ci-receipt-check` and `make ci-merged-runs-check` pass on the repaired tree.
Every red integration head and wave-9 lane-branch run named by D190 is an ancestor of green observed
`283c4b8`; the observations do not become passes, and the cancelled lane run remains not green.
The expired temporary rows are absent because their own condition was discharged.

The defect the verifier did not foreground was prose consistency after that conversion: issue 16
and the closure rows for D187-D189 still read as though observation debt were outstanding and as
though no committed logs answered what the lane failures were. D190 itself had converted exactly
that debt. The correction is time-scoping, not deletion: the old statements remain visible as the
state when written, and the exact observations remain the evidence.

## Signing blocker

Checked here. The regenerated parity artifact still says the committed decisions sign nothing in
any reader. It also still records the two residual hazard families for the authorization and
strict-parsing readers: a signing line can stand where the rendered page shows no line, and some
withdrawals fail across visible white-space gaps. D181's H4 repair is present, but the strict and
authorization repairs remain prototypes. This audit does not apply them: the strict files are bound
by rehearsal consequences and the authorization repair moves the engine fingerprint, so both are
operator-decision and evidence-renewal work rather than bookkeeping.

The signing-parity staleness repaired here is separate from those hazards. It was generated-follower
debt, not a change in reader semantics and not evidence that a signature exists.

## Named-defect loss

Checked here. No completed full named-defect matrix or neutral-control matrix is committed for the
wave-8 head, and no incomplete scratch journal is treated as a verdict. The wave-9 verifier's
in-memory reading of the scratch journal is consistent with the lane evidence: completed rows may
be useful incomplete evidence, but the run had no complete report or adoption when verified. D190's
phrase “in progress” was explicitly time-scoped to its writing; it must not be read as a standing
status. This audit neither resumes nor duplicates that run.

## Statute adoption and M15

Checked here. The committed statute-mutant report bytes still record the planted list killed on the
run commit they name, with no survivor; M15's kill is behavioural under the project's own report.
The regenerated freshness file says the report is behind on this tree, and the regenerated adoption
record says `kills_supported`. That class is narrower than a fresh run of this tree and narrower
than byte identity. The paper roadmap's `kills_supported` provenance schema is therefore the right
shape of claim: planted mutant rows only, ancestor run, no byte-identity claim.

The hash rule still does not compare scripts, data files or documents tests read. No full mutant
run is claimed or owed less because of this repair. The owner's adoption-policy question remains
open.

## Generated-staleness and merge-chain debt

Checked here. `make generated-staleness-records-check` still fails because the committed history
and trace were read with an older generated-file map and do not hold the wave-8/wave-9 entries.
That is disclosed debt, not hidden green evidence, and it is not repaired here because honest repair
requires the project's long staleness machinery rather than prose.

`data/integration/merge_validation/wave9-integrated.json` still records the wave-9 merge heads as
`not_validated`. The final green content head does not retroactively validate those intermediate
merges, so strong bisectability remains absent. The verifier's observation that the record's head is
`5d14dc307e2e5c2682575c7f617bccaf3cccec58` needs one precision: that is the last first-parent lane
merge of the integration chain, while the later repair and recording commits are not additional
merge heads. The debt is the unvalidated rows, not the mere fact that the scoped record ends at the
last merge.

## Professional, legal, strict-parsing and operator evidence

Checked here. `data/review` remains empty; professional-review packets and paths are controls, not
production evidence. `data/legal_archive/acquisition_ledger.json` remains empty. The strict-pair
readiness artifact remains blocked with every pair unselected and not run, and the strict-parsing
signoff remains unsigned. The operator agenda remains an agenda with its rows undecided. No
fabrication of closure is present in those artifacts.

## Post-audit hosted-run disclosure (D199)

The audit above is a point-in-time record of the tree before its first recording commit was pushed.
After `c1687c5d7aa862498bca3ded7647655144580a53` was pushed, its hosted run `47613230048` completed
`cancelled`: the public records read after completion show `validate (3.15)` successful and
`validate (3.12)` cancelled inside `make validate`, with no failure or error printed in the public
pytest progress before cancellation and the page annotating the hosted 30-minute maximum execution
time. No run record, job record or log of that run is committed in this tree; this is a typed prose
claim, never an observation. It does not falsify the audit and it does not make the audit head
green. It adds exact recording debt once the ledger is refreshed, and it leaves the timeout,
segmentation, rerun, reattempt and displacement questions undecided.

## Residual blockers and debts after D199

- the recording commit carrying this audit is unvalidated locally as a whole and has no green
  hosted observation; its one hosted run is disclosed above as cancelled, not green;
- no completed full named-defect matrix or neutral-control matrix exists;
- the statute-mutant report remains behind with adoption only `kills_supported`;
- generated-staleness history/trace debt remains;
- wave-9 intermediate merge heads remain unvalidated;
- strict-parsing pairs remain blocked, unsigned and unwalked;
- authorization and strict signing-reader hazards remain unrepaired;
- professional review, legal-source acquisition and answers to the legal questions remain absent;
- every operator and owner decision remains open;
- full local `make validate` was not run in this worker lane by instruction and shared-machine
  constraint.
