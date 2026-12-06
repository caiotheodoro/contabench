# Wave-10 verifier and integration audit

This is the hostile audit of the public wave-10 integration head `810ce96b5e45ed9538c154b4147c4f473870d6c7` and of the independent report in `/home/ubuntu/repos/hillclimb-notes/contabench-w10/verifier.md`. The verifier's verdict is **confirmed: needs-fix, not reject**. The audit below treats the verifier itself as suspect: it asks whether the four exact blockers are real, whether the generated-artifact “fixed point” story is sound, whether recursive CI evidence proves more than it can, whether the incomplete named-defect journal can be misused, and whether statute, validation and no-fabrication claims are stronger than their artifacts.

This document is not a release verdict and does not validate this audit lane. It decides no owner or operator question.

## Independent confirmation of the four blockers

The four blocking findings are real, exact-head defects, not verifier overstatement.

1. **Signing-reader parity is stale.** `make signing-reader-parity-check` reports that `data/signing_readers/reader_parity.json` and `docs/SIGNING_READER_PARITY.md` are not what the tree gives. In-memory recomputation agrees with the verifier: the operator-runbook outputs are omitted from hash-follower rows for the two edit scenarios the verifier names. The wave-9 semantic repair — excluding immutable CI recording paths from follower scanning — remains right, but it did not make the final head current.
2. **Strict-parsing ownership is incomplete.** `make strict-json-consequences-check` and `make strict-json-evidence-check` both refuse because `data/manifests/operator_execution_runbook.json` and `docs/OPERATOR_EXECUTION_RUNBOOK.md` hold moved hashes while `WRITTEN_BY` in `scripts/strict_json_policy_consequences.py` does not name them. This is not merely a stale output. The scan is doing its job: it refuses an unowned generated holder.
3. **The paper scaffold is stale.** `make paper-check` reports the two generated tables the verifier names. The stale digests include the issue digest, CI receipt digest and statute-adoption digest described in the report. Because CI-recording controls read the paper provenance table, this one generated staleness failure cascades into many recording tests. That cascade is a consequence of artifact coupling, not evidence that red hosted runs were hidden.
4. **The review/operator packet is stale.** `make review-operator-packet-check` reports both packet outputs stale. In-memory recomputation confirms that the committed packet binds a different `DECISIONS.md` byte count and hash from the final head. This is ordinary final-follower debt.

The consequence is exactly the verifier's: D200 is honest that no final validation is claimed, but the pushed head is red in ordinary validation. Statements about intermediate focused passes are not exact-head evidence.

**Additional hostile finding missed by the verifier:** `make operator-decisions-check` is also stale at the audited head. This is independent of this lane's new decision entry. The base artifact's scripted control says the planted sentence would be at `ISSUES.md:390`, while appending the same scripted sentence to the base head's `ISSUES.md` puts it at line 391; this lane changes no `ISSUES.md` byte. `tests/test_operator_decisions.py` holds the committed register and document byte-for-byte, so this is another ordinary-validation follower failure. It is narrower than the four named blockers but confirms that the final-head regeneration miss was broader than the verifier's sample. This lane regenerates the register mechanically; `data/manifests/operator_decision_register.json` still reports every row undecided and no refusal, so no operator or owner question is decided.

## Generated-artifact fixed point: the design problem underneath the four failures

The verifier correctly says the repair is to regenerate followers “in dependency order to a fixed point.” The hostile finding is that this phrase is under-specified by the tree itself.

There is no machine-readable regeneration order strong enough to express the real ordering. `data/staleness/generated_file_map.json` intentionally describes broad scans and `outputs_not_mapped`, but several relevant inputs are the whole tree or broad scan classes. The signing-reader parity scan intentionally propagates hash holders. The strict-json scan also propagates hash holders. The operator runbook then binds hashes of generated artifacts in `scripts/operator_execution_runbook.py`. The result is not a simple Makefile dependency chain; it is a multi-pass byte recurrence.

This is not proof that no fixed point exists. Two important records are deliberately self-acquitting: `data/signing_readers/reader_parity.json` and `data/manifests/strict_json_decision_evidence.json` are designed not to carry SHA-256 values that would make them direct hash followers of themselves. The fixed-point design is therefore coherent in principle. But the current process is not a demonstrated fixed-point computation. “Rebuild the outputs once” is insufficient when one generated output scans or binds another generated output.

The smallest correct direction is not to weaken the scans, exclude the runbook, or accept stale bytes. It is to name ownership in the strict scan and then rebuild in explicit passes until checks are clean at the same head. This audit lane does not implement that cross-cutting repair because wave-11 has separate scoped lanes for the signing parity, strict-json ownership, generated paper/CI cascade and review/operator packet. Duplicating those edits here would create integration conflicts rather than evidence.

**Non-monotonic masking is observable in this lane.** After only the mechanical decision/closure/statute/operator-register followers were regenerated here, `make signing-reader-parity-check` and `make strict-json-consequences-check` reported their committed outputs current. That is not a repair of B1 or B2. The operator runbook is now stale and therefore no longer contains the current hashes of the regenerated followers; the byte-propagating scans stop seeing it as a holder. Once the runbook is regenerated to bind those current follower hashes, the missing-ownership and missing-parity rows return unless the semantic ownership/fixed-point repair is made. A green scan at an intermediate stale state is thus weaker evidence than a green scan at a demonstrated final fixed point. The paper and review/operator packet checks remain red in this lane, so no fixed point is claimed.

## Recursive CI evidence: honest, but weaker than a green chain

The recursive CI recording design is materially honest. On the audited head, `make ci-head-status` reports `content_since_green`, not green. The nearest green observed ancestor is `283c4b886121021da4f0e6e84bcacd34258c4e68`, and the receipt does not include the final integration commit. `make ci-receipt-check` passes as a receipt of what has been observed; it does not prove the content head.

The red and cancelled runs are prose claims rather than observations. That is the right short-term disclosure mechanism under `docs/CI_RECEIPT.md`, but it is weaker evidence by design. The typed claim cannot be converted into an observation before the required green observed descendant exists without violating the recording protocol. The recursion is therefore not fake: it is debt.

The hostile residual is that the system is structurally self-inflating. Recording CI changes content; content changes paper provenance; paper provenance is tested by CI-recording-derived tests; a fresh commit again requires validation. D195 bounds generated-staleness history debt, and D196 explains why exact merge-head receipts are unavailable when merges introduce the records that would validate them. Those explanations are coherent, but they are not green validation. The owner still owes the policy decision about how much recursive recording is enough and when a green chain can be considered complete.

## Named defects: incomplete evidence is now machine-labelled, never a matrix

The verifier's journal facts are confirmed. The committed journal is `data/manifests/named_defects_98fff1a_wave9_incomplete.journal.jsonl`, SHA-256 `0e3f1dcb55870588282fdc71da68eb17a3df536b3cf06d7cceffbb313bff60d1`. Its artifact-backed state is: 79 lines, four headers, rows for 22 copies, starts without rows for `P05`, `L01` and `L02`, no starts for `L03`, `L04`, `G01` and `G02`, and no end event. The last committed event is a start of the unmodified copy. The journal does not record process liveness; this audit does not invent an exit code.

The verifier's nonblocking concern was correct: raw prose was careful, but the tree had no machine-readable provenance label preventing future misuse. This lane implements that smallest correction in `scripts/evidence_provenance.py` and `tests/test_evidence_provenance.py`:

- a dedicated `incomplete_run_journal` class says durable rows are evidence only about which copies started or returned, never a completed matrix, report, verdict or adoption;
- the journal record is derived from committed bytes using the journal helpers in `scripts/named_defects_logged_run.py`;
- the record pins SHA-256, bytes, line count, malformed lines, headers, resume headers, header identity, copy coverage, missing starts, reused rows, end state, first/last event state, and whether a run-adoption record exists;
- production-evidence refusal is explicit, and planted tests verify that adding an end event makes the incomplete-journal label stale;
- `data/manifests/evidence_provenance.json` and `docs/EVIDENCE_PROVENANCE.md` are regenerated, and the manifest carries the negative claim `named_defect_matrix_adopted_from_the_completed_wave9_journal` as false.

This does not finish the run, resume it, harvest it or decide whether the partial rows are useful. Those belong to the named-defect lane and the owner.

## Statute adoption: precise, but not byte identity and not fresh mutant evidence

The verifier is correct that the adoption/freshness bookkeeping is much better and still substantively limited. Before this lane's own test edit, the base artifacts already reported `behind` and `kills_supported`, not `identical`. Because this lane changes `tests/test_evidence_provenance.py`, the statute freshness, adoption and rerun-readiness artifacts are regenerated here so they remain current readings of this tree rather than stale typed claims.

That regeneration does **not** strengthen the evidence. The claim remains the weaker class: a committed report whose kills are still supported is not byte-identical evidence of this tree. The owner policy in issue 21 remains open, no mutant is planted here, and no full statute-mutant run is claimed. Any prose or integration result that renders `kills_supported` as `identical` would be a fabrication; the artifacts here do not do so.

## Validation incompleteness and protected evidence

The protected-discipline finding is confirmed for the integration range. No protected source, statute, frozen, review, result, leak-probe or RFB-receipt-bound input moved. `data/review` remains empty. No reviewer answer, legal source acquisition, model result, probe access or `test_frozen` evidence is invented.

This audit lane also runs no full `make validate`, under the wave-11 shared-machine instruction. It uses focused checks and static artifact reads only. The fact that many base checks pass does not rescue the red final head. Conversely, the four red generated/ownership defects do not falsify the passing evidence that does exist: gold hashes, replay, offline differential invariants, review-pack construction, leak-probe rehearsal gates, privacy and placeholder gates, statute archive checks, evidence provenance, CI receipt checks, closure controls, decision scope, merge-validation backfill and strict-pair readiness are separate scoped checks.

## Challenge to the verifier

The verifier is substantively accurate, and this audit confirms its verdict. Three precision points matter for integration:

1. “Regenerate in dependency order” is necessary but not operational enough. The tree lacks an explicit executable fixed-point schedule for the coupled followers; integration must not mistake one pass over `make paper-infra` or a hand-picked order for proof of a fixed point.
2. The strict-json blocker is stronger than “stale generated artifact.” It is a scan-owner registry refusal. Repairing bytes without ownership would leave the scan correctly red.
3. The incomplete named-defect journal was not merely unaesthetic raw data. It was a misuse hazard because future readers could treat durable partial rows as a matrix. This lane closes only the machine-labelling part of that hazard.

No evidence was found that the verifier fabricated its failures or that the integration fabricated human, legal, model, probe, frozen, statute, RFB, mutant or named-defect completion evidence. The dominant defect is recursive generated/provenance debt, not fabricated evidence.

## Lane boundary and remaining repair ownership

This lane intentionally does not decide or implement the owner/operator questions, does not repair all four blockers itself, and does not start or duplicate the heavy named-defect run. The smallest corrections made here are the machine-readable incomplete-journal label, its generated provenance outputs, mechanical operator-decision-register regeneration for the additional stale artifact named above, and mechanical statute freshness/adoption/readiness regeneration required because the label tests move a statute-hashed file. Closure and decision-scope followers of this entry are rebuilt; none of those artifacts closes a gate.

The exact final-head blockers still require the wave-11 scoped repairs:

- signing-reader parity regenerated at a demonstrated fixed point;
- strict-json `WRITTEN_BY` ownership or a principled ownership redesign, followed by regenerated strict artifacts;
- generated paper/CI provenance regenerated at the final content head and validation tests rerun;
- review/operator packet regenerated after the final decision/closure bytes it binds;
- operator-decision register and agenda kept current after any issue/prose/decision movement, without deciding a row;
- exact local validation of the repaired head, then push and hosted observation/recording under the CI protocol.

Until those exist at one commit, the correct verdict remains **needs-fix**.
