# Hostile audit of the wave-8 integration head and its verifier report

Base: `98fff1a9e2720afa936178eb85386b2e40c16b3e` (`98fff1a`). Verifier report read:
`/home/ubuntu/repos/hillclimb-notes/contabench-w8/verifier.md`, dated 2026-12-05. Recorded in
`DECISIONS.md` D185. This is a point-in-time audit of that integration head and report, not a
release verdict and not a decision of any operator question.

No model was called, no `test_frozen` item was built, no leak probe was run, no legal source was
fetched, no professional evidence was invented, and no full local `make validate` was run on this
shared machine. The CI fetch was read-only GitHub Actions evidence already public for the pushed
integration head; the lane-run evidence was restored from the wave-8 integration commit that had
already fetched it, not refetched.

## Verdict challenged, not reversed

The verifier's central verdict survives hostile reading: `98fff1a` is usable as the next
integration base and is not ready for tag, probe, confirmatory scoring or a paper. No blocking
fabrication was found. Two statements were nevertheless too weak or imprecise and are corrected
here: the mutant-run provenance in the paper roadmap, and the stale M15 survivor prose. The
public-green CI observation was also only an observation of a web page until this lane committed
the Actions evidence; it is now receipt evidence of `98fff1a` and of nothing later.

## 1. Statute-mutant adoption provenance

Checked here. `git diff` from `f4a4fb8f9a5c6db3368025fccc7a14702b92be57` to `98fff1a` changes no
tracked file under `src/contabench` or `tests`. The adoption record's `identical` class is therefore
internally correct under the project's own hash rule (`data/manifests/statute_report_adoption.json`).
The M15 row is killed by the named behavioural test in the committed report
(`data/manifests/statute_mutants_report.json`), not merely by a byte gate.

That is still not a full mutant run of `98fff1a`. The run was made on ancestor `f4a4fb8`; the hash
rule compares source and test files only and expressly not scripts, data files or documents that
tests read. Calling the run "of the wave-8 integration head" overstates it. The roadmap now says
"run of ancestor `f4a4fb8`, adopted ... as `identical`". The M15 packet now derives the report
state from the committed report and adoption artifacts instead of carrying static survivor prose.

The statutory and professional questions are not closed by the mutant kill. The M15 packet still
says no professional has read its questions, and the mutant list is a planted list, not proof that
no statutory defect remains.

## 2. Public-green observation versus committed receipt

Checked here. Before this lane, the verifier had seen the public HTML for run `47565956269` but no
job records or logs were committed. That was honestly disclosed, but it was not receipt evidence.
The exact-head run is now fetched and committed under
`data/manifests/ci_evidence/98fff1a9e2720afa936178eb85386b2e40c16b3e/`; the rebuilt receipt reads
it green on both matrix interpreters, with `make validate` entered and left and the clean-tree step
successful. This is evidence of `98fff1a` only. The commit that carries the evidence has no hosted
observation in that same receipt.

The eight wave-8 lane-head evidence directories removed by D173 for recording-order reasons are
restored byte-for-byte from D172's commit. Their rows are not green observations: five concluded
`failure` and three concluded `cancelled` with one interpreter job successful and the other
cancelled before a test failed. The temporary `disclosed_until_first_green_descendant`
justifications are removed because a green observed descendant now exists. The two whole-cancelled
wave-8 rows remain justified rather than observed. The typed claims stay in
`data/manifests/ci_evidence/prose_claims.json` as historical claims compared with the record; a
corroborated typed claim is still not what made the evidence.

Not decided: the operator's permanent reattempt and head-recording rules. A green descendant does
not explain why a lane failed, does not validate every intermediate merge, and does not make a
cancelled job a success.

## 3. Generated-number and generated-prose discipline

Checked here. The paper remains a scaffold; this lane does not make it a paper. The imprecision was
in a hand-kept roadmap row, not in a typed numeric value: it compressed "run on an ancestor and
adopted as identical" into "run of the wave-8 integration head". That is exactly the kind of
provenance loss the scaffold is meant to prevent, and it is corrected in
`data/paper/paper_roadmap.json`.

The M15 packet had the same disease in prose: a static sentence true before D174 became false after
D174. The generator now reads the committed mutant report and adoption record when rendering that
limit, so a later report state changes the packet through the artifact rather than through memory.

## 4. Strict-JSON repair validity

Checked here. `make strict-json-unwalked-pair-design-check` passed on the base before edits. The
final wave-8 repair was only a follower repair: predictions about how many files hold a moving hash
changed after the statute-report adoption. It is not rehearsal evidence, not a parser migration,
not a signature and not a policy choice. Every unwalked pair remains `not_run` in
`data/manifests/strict_json_unwalked_pair_design.json`; the signoff remains unsigned. The verifier
was right not to close W7-6, and nothing here closes it.

## 5. Named-defect absence

Checked here. The committed named-defect report still says its gate lists are not held by neutral
edits (`data/manifests/named_defects_report.json`), and no current full named-defect matrix exists
for the wave-8 head. The statute-mutant success is different evidence and is not a substitute. This
remains a major negative/open result, preserved rather than softened.

## 6. Professional-review and legal-evidence gaps

Checked here. `data/manifests/review_blind_minimum.json` remains
`no_review_scripted_scenarios_only`; `data/manifests/evidence_provenance.json` still labels no
record as production evidence; `data/legal_archive/acquisition_plan.json` still records no requested
address, no ledger record and no answer in the tree. Scripted paths and packets are engineering
controls, not professional or legal evidence. Nothing here fills those gaps.

## 7. Integration-test completeness

Checked here. `data/integration/chains/` contains the wave-7 chain record and no wave-8 chain
record. D160's order says an integration chain is read after the push; that step remains owed for
wave 8. The exact-head green run validates the exact head in hosted CI, but it does not retroactively
make every intermediate merge independently testable or make the line strongly bisectable. The
verifier's incomplete local pytest is also not counted as a pass here; the committed exact-head
Actions evidence is the stronger evidence now available.

No audit test file was added. Because the statute-mutant freshness rule hashes test files, even a
test-only audit addition would move the adopted report away from the strongest `identical` state
and create the very evidence debt being audited. The findings are therefore recorded as prose and
decision-entry state, not as a new test gate.

## Corrections implemented in D185

- committed exact-head CI evidence for `98fff1a` and rebuilt the CI receipt/table;
- restored the eight wave-8 lane-head evidence directories from D172 and removed the expired
  temporary justification rows;
- corrected the paper roadmap's mutant provenance;
- made the M15 packet render its mutant-report limit from the committed artifacts;
- added issue prose that supersedes the stale M15 survivor bullet and records the CI conversion;
- preserved, rather than closed, the named-defect, strict-parsing, signing, professional-review,
  legal-evidence, chain-record and operator-decision negatives.

## Residual blockers and debts

- no completed full named-defect matrix or neutral-control matrix on the wave-8 head;
- no wave-8 first-parent integration-chain record;
- intermediate merge heads remain only partially validated;
- strict-parsing pairs remain unsigned and unwalked; signing-reader hazards remain;
- professional review, legal-source acquisition and answers to the legal questions remain absent;
- every operator decision remains open;
- the commit carrying this audit and receipt has no CI observation yet;
- full local validation of this lane was not run by instruction and by shared-machine constraint.
